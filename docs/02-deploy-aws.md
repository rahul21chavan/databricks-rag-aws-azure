# 2. Deploy on AWS

![Architecture on AWS](diagrams/02-architecture-aws.png)

This guide takes you from an empty AWS account and a Databricks on AWS workspace to a working endpoint in **staging**. Production is the same with `environment = "prod"`, and is normally done by the release pipeline ([04-production-release.md](04-production-release.md)).

Time: about 45 minutes, most of it waiting for endpoints.

## What gets created

| Where | Resource | Purpose |
|---|---|---|
| AWS | S3 bucket `rag-staging-<account-id>` | `raw_docs/` for your documents, `managed/` for Delta tables. Private, versioned, encrypted, old versions expire after 30 days |
| AWS | IAM role `rag-staging-uc-access` + policy | The only identity that can read/write the bucket. Trusted by the Databricks Unity Catalog role with your external ID |
| Databricks | Storage credential `rag-staging-s3` | Unity Catalog's handle on the IAM role |
| Databricks | External location `rag-staging` (`s3://bucket/`) | Allows Unity Catalog to use the credential on this bucket only |
| Databricks | Catalog `rag_staging`, schema `rag`, external volume `raw_docs` | Where tables, the index and the model live |
| Databricks | AI Search endpoint `rag-ai-search` | Hosts the index |
| Databricks | Service principal `rag-staging-deployer` + grants | Runs jobs and deployments. People never deploy to prod as themselves |
| Optional | Bedrock IAM user, secret scope, external model endpoint `rag-bedrock-chat-staging` | Answer with a Bedrock model |

## Step 1: Authenticate

```bash
aws sts get-caller-identity                       # the right AWS account?
databricks auth login --host https://dbc-xxxxxxxx-xxxx.cloud.databricks.com
export DATABRICKS_CONFIG_PROFILE=<profile name the login printed>   # Terraform and the CLI use it
```

## Step 2: Terraform the connection

```bash
cd infra/aws
cp terraform.tfvars.example staging.tfvars
# edit staging.tfvars: aws_region, databricks_host, environment = "staging"

terraform init
terraform plan  -var-file=staging.tfvars -out=staging.tfplan
terraform apply staging.tfplan
```

For a team, uncomment the `backend "s3"` block in [`versions.tf`](../infra/aws/versions.tf) first so the state is shared, encrypted and locked. Use one state key per environment.

### What happens with the IAM trust policy (the part people usually get wrong)

Databricks must assume your role, and AWS must be sure it is *your* Databricks account asking. That is what the external ID does:

1. Terraform creates the storage credential with the role ARN it is about to create. Databricks returns an **external ID** for it.
2. Terraform asks the Databricks provider for the correct trust policy (`databricks_aws_unity_catalog_assume_role_policy`): it trusts the Unity Catalog master role **with that external ID**, and trusts the role itself (self-assume is required).
3. It asks for the correct permissions policy (`databricks_aws_unity_catalog_policy`): read/write on this bucket, plus the SNS/SQS actions for file events on `csms-*` resources.
4. It waits 30 seconds for IAM to propagate, then creates the external location, which validates the whole chain.

If you ever do this by hand, follow the same order. The Databricks docs walk through it: [Create a storage credential for S3](https://docs.databricks.com/aws/en/connect/unity-catalog/cloud-storage/s3/s3-external-location-manual).

### Check it

```bash
terraform output
databricks external-locations get rag-staging   # then in the UI: Catalog > External locations > rag-staging > Test connection
```

Note `deployer_application_id`: CI/CD needs it.

## Step 3: (Optional) Use Amazon Bedrock as the LLM

1. In the Bedrock console, request access to the model you want, in `bedrock_region`.
2. In `staging.tfvars` set `enable_bedrock = true` and `bedrock_model_id` to the model or inference profile ID shown in the console.
3. `terraform apply` again, then put the `bedrock_endpoint_name` output into `llm_endpoint` in [`conf/rag_config.yaml`](../conf/rag_config.yaml) and `conf/agent_config.yaml`.

The endpoint speaks the same OpenAI-compatible API as Databricks-hosted models, so the agent code does not change. The IAM user can only call `bedrock:InvokeModel*`; narrow `Resource` to your model ARN in [`bedrock.tf`](../infra/aws/bedrock.tf) and rotate its key regularly.

## Step 4: Deploy the bundle

```bash
cd ../..                                     # repo root
databricks bundle validate -t staging --var service_principal_id=<deployer_application_id>
databricks bundle deploy   -t staging --var service_principal_id=<deployer_application_id>
```

This uploads the code, builds the `rag_app` wheel and creates two jobs (`rag-refresh-staging`, `rag-release-staging`) and an MLflow experiment, all running as the service principal.

> To deploy as the service principal from your laptop you need permission to use it (**Service principal: User** role). In CI this is automatic.

## Step 5: Upload documents

Anything that can write to S3 works. The pipeline reads `raw_docs/` (and subfolders).

```bash
aws s3 cp ./my-documents s3://$(terraform -chdir=infra/aws output -raw bucket)/raw_docs/ --recursive
# or try the samples first:
aws s3 cp ./sample_docs s3://$(terraform -chdir=infra/aws output -raw bucket)/raw_docs/ --recursive
```

Supported: PDF (text layer), TXT, Markdown, HTML. Scanned PDFs need OCR, see [operations](05-operations.md#scanned-pdfs).

## Step 6: Run the release

```bash
databricks bundle run -t staging rag_release
```

The tasks, in order: `setup` → `ingest` → `sync_index` → `log_register_agent` → `evaluate_gate` → `deploy` → `smoke_test`. The first run creates the index and the serving endpoint, so it takes longest. If the evaluation gate fails, the run stops before `deploy` and the endpoint keeps serving the previous version.

Change [`conf/eval_set.jsonl`](../conf/eval_set.jsonl) to questions about **your** documents before you rely on the gate; the shipped questions only match `sample_docs`.

## Step 7: Ask questions

```bash
export DATABRICKS_HOST=https://dbc-xxxxxxxx-xxxx.cloud.databricks.com
python scripts/query_endpoint.py --endpoint rag-agent-staging "What is the hotel limit in London?"
```

Or in the workspace: **Serving > rag-agent-staging > Use > Query**, or the **Review App** link that `agents.deploy` prints, where colleagues can chat with the agent and leave feedback.

### Calling it from AWS (Lambda, ECS, API Gateway)

1. Create a service principal for the app and an OAuth secret for it (workspace **Settings > Identity and access**).
2. Grant it **Can Query** on the endpoint (**Serving > endpoint > Permissions**).
3. Store `DATABRICKS_HOST`, `DATABRICKS_CLIENT_ID`, `DATABRICKS_CLIENT_SECRET` in AWS Secrets Manager and load them in the function.
4. Call the endpoint exactly like [`scripts/query_endpoint.py`](../scripts/query_endpoint.py) does. The Databricks SDK handles OAuth token refresh.

For private connectivity (no traffic over the internet), set up AWS PrivateLink for the workspace front end; see [operations](05-operations.md#network-isolation).

## Step 8: Keep the index fresh

`rag-refresh-staging` has a **file arrival trigger** on the volume: when files land in `raw_docs/`, it ingests them and syncs the index within minutes, without redeploying the agent. With `enable_file_events = true` (default), Databricks sets up S3 event notifications so it does not have to list the bucket.

## Tear down (dev / staging only)

```bash
databricks bundle destroy -t staging
cd infra/aws && terraform destroy -var-file=staging.tfvars   # needs force_destroy = true if not empty
```

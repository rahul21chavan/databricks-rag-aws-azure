# 3. Deploy on Azure

![Architecture on Azure](diagrams/03-architecture-azure.png)

This guide takes you from an Azure subscription and an Azure Databricks workspace to a working endpoint in **staging**. Production is the same with `environment = "prod"`, normally run by the release pipeline ([04-production-release.md](04-production-release.md)).

Time: about 45 minutes, most of it waiting for endpoints.

## What gets created

| Where | Resource | Purpose |
|---|---|---|
| Azure | Resource group `rg-rag-staging` | Holds everything below |
| Azure | Storage account (ADLS Gen2, hierarchical namespace), container `rag` | `raw_docs/` for documents, `managed/` for Delta tables. Shared keys disabled, TLS 1.2, soft delete 14 days, ZRS in prod |
| Azure | Access Connector for Azure Databricks `ac-rag-staging` | System-assigned managed identity: the credential, with no secret to rotate |
| Azure | Role assignments on the storage account | `Storage Blob Data Contributor`, plus queue / Event Grid roles for file events |
| Databricks | Storage credential `rag-staging-adls` | Unity Catalog's handle on the managed identity |
| Databricks | External location, catalog `rag_staging`, schema `rag`, external volume `raw_docs` | Same as on AWS (shared module) |
| Databricks | AI Search endpoint, deployer service principal, grants | Same as on AWS |
| Optional | Azure OpenAI account + deployment, secret scope, external model endpoint `rag-azure-openai-chat-staging` | Answer with your Azure OpenAI deployment |

## Step 1: Authenticate

```bash
az login
az account set --subscription <subscription-id>
databricks auth login --host https://adb-1234567890123456.7.azuredatabricks.net
export DATABRICKS_CONFIG_PROFILE=<profile name the login printed>
```

The Databricks Terraform provider can also use your `az login` session directly (azure-cli auth) if you prefer.

## Step 2: Terraform the connection

```bash
cd infra/azure
cp terraform.tfvars.example staging.tfvars
# edit: subscription_id, location (same region as the workspace), databricks_host, environment = "staging"

terraform init
terraform plan  -var-file=staging.tfvars -out=staging.tfplan
terraform apply staging.tfplan
```

For a team, uncomment the `backend "azurerm"` block in [`versions.tf`](../infra/azure/versions.tf) first.

### How the connection works

There are no keys or secrets in the storage path:

1. The **Access Connector** gets a system-assigned managed identity.
2. That identity gets **Storage Blob Data Contributor** on the storage account (Terraform waits 60 seconds for Entra ID to propagate the role).
3. The Unity Catalog **storage credential** points at the access connector's resource ID.
4. The **external location** says "this credential may be used for `abfss://rag@<account>.dfs.core.windows.net/`", and every table, volume and checkpoint under it is governed by Unity Catalog grants.

Microsoft's walkthrough of the same steps: [Use Azure managed identities in Unity Catalog](https://learn.microsoft.com/azure/databricks/connect/unity-catalog/cloud-storage/azure-managed-identities).

### If the storage account has a firewall

Terraform leaves public network access on so the first deployment works everywhere. To lock it down:

1. Add the access connector as a **resource instance** rule on the storage account (**Networking > Resource instances**, type `Microsoft.Databricks/accessConnectors`).
2. Allow your workspace's VNet subnets (VNet-injected workspaces) through a private endpoint or service endpoint.
3. Allow **serverless compute**: create a network connectivity configuration (NCC) in the account console and add its private endpoint or subnets to the storage firewall. Serverless jobs and AI Search run in Databricks' serverless plane, so without this step they cannot read the volume.

### Check it

```bash
terraform output
databricks external-locations get rag-staging   # then in the UI: Catalog > External locations > rag-staging > Test connection
```

Note `deployer_application_id`: CI/CD needs it.

## Step 3: (Optional) Use Azure OpenAI as the LLM

1. Check quota for the model in Azure AI Foundry (**Quotas**) in `azure_openai_location`.
2. In `staging.tfvars` set `enable_azure_openai = true`, `azure_openai_model_name`, `azure_openai_model_version` and `azure_openai_api_version` (an API version that supports the model).
3. `terraform apply`, then put the `azure_openai_endpoint_name` output into `llm_endpoint` in [`conf/rag_config.yaml`](../conf/rag_config.yaml) and `conf/agent_config.yaml`.

The key is stored in a Databricks secret scope and referenced as `{{secrets/rag-staging-llm/azure-openai-api-key}}`; the external model endpoint adds AI Gateway rate limits and usage tracking.

## Step 4: Deploy the bundle

```bash
cd ../..
databricks bundle validate -t staging --var service_principal_id=<deployer_application_id>
databricks bundle deploy   -t staging --var service_principal_id=<deployer_application_id>
```

## Step 5: Upload documents

```bash
SA=$(terraform -chdir=infra/azure output -raw storage_account)
az storage blob upload-batch --auth-mode login \
  --account-name "$SA" --destination rag --destination-path raw_docs --source ./sample_docs
# or: azcopy copy "./my-documents/*" "https://$SA.dfs.core.windows.net/rag/raw_docs/" --recursive
```

Your own account needs `Storage Blob Data Contributor` on the account (or container) for `--auth-mode login` to work, because shared keys are disabled.

## Step 6: Run the release

```bash
databricks bundle run -t staging rag_release
```

Same task chain as on AWS: `setup` → `ingest` → `sync_index` → `log_register_agent` → `evaluate_gate` → `deploy` → `smoke_test`. Replace [`conf/eval_set.jsonl`](../conf/eval_set.jsonl) with questions about your documents before trusting the gate.

## Step 7: Ask questions

```bash
export DATABRICKS_HOST=https://adb-1234567890123456.7.azuredatabricks.net
python scripts/query_endpoint.py --endpoint rag-agent-staging "What is the hotel limit in London?"
```

### Calling it from Azure (Functions, App Service, API Management)

1. Create a service principal for the app. On Azure you can use an Entra ID managed identity or app registration added to the workspace, or a Databricks-managed service principal with an OAuth secret.
2. Grant it **Can Query** on the endpoint.
3. Keep `DATABRICKS_HOST`, `DATABRICKS_CLIENT_ID` and the secret in Key Vault (referenced from app settings).
4. Call the endpoint like [`scripts/query_endpoint.py`](../scripts/query_endpoint.py). To publish it to other teams, put API Management in front of the Function.

For private connectivity use Azure Private Link for the workspace front end; see [operations](05-operations.md#network-isolation).

## Step 8: Keep the index fresh

`rag-refresh-staging` runs when files arrive in `raw_docs/`. With `enable_file_events = true`, the access connector has the roles Databricks needs to create the Event Grid subscription and storage queue for you.

## Tear down (dev / staging only)

```bash
databricks bundle destroy -t staging
cd infra/azure && terraform destroy -var-file=staging.tfvars
```

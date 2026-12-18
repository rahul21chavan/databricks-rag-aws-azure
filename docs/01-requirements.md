# 1. Requirements

![What you need before you start](diagrams/01-requirements-whiteboard.png)

*Editable version: open [`diagrams/01-requirements-whiteboard.excalidraw`](diagrams/01-requirements-whiteboard.excalidraw) on [excalidraw.com](https://excalidraw.com) (File > Open).*

Work through this page once before you deploy. Most failed first deployments come from a missing permission, not from code.

## Pick your cloud

Databricks runs in one cloud per workspace. Use the AWS guide if your workspace URL ends in `cloud.databricks.com`, and the Azure guide if it ends in `azuredatabricks.net`. The application code, bundle and CI/CD are identical; only `infra/aws` or `infra/azure` changes.

## Databricks workspace

| Requirement | Why | How to check |
|---|---|---|
| Premium (or Enterprise) tier with **Unity Catalog** enabled and a metastore attached | Storage credentials, external locations, volumes and model registry all live in Unity Catalog | Workspace UI: **Catalog** shows catalogs other than `hive_metastore` |
| **Serverless compute** for jobs | Every job task runs on serverless, so there are no clusters to size | **Settings > Feature enablement**, or create a job and see "Serverless" as compute |
| **Model Serving** and **Mosaic AI Agent Framework** | Hosts the agent endpoint | **Serving** page is available |
| **AI Search** (formerly Vector Search) in your region | Hosts the index | **Compute > AI Search** (or Vector Search) tab exists |
| **Foundation Model APIs** pay-per-token in your region, or an external model | Embeddings (`databricks-gte-large-en`) and generation | **Serving** lists `databricks-gte-large-en` and at least one chat model |
| You are **workspace admin**, and have `CREATE CATALOG`, `CREATE STORAGE CREDENTIAL` and `CREATE EXTERNAL LOCATION` on the metastore | Terraform creates these objects as you | Ask your metastore admin, or run `SHOW GRANTS ON METASTORE` |
| An **account admin** for 10 minutes | Creates the GitHub OIDC federation policy for the deployer service principal | Account console access |

## AWS (Databricks on AWS)

| Requirement | Notes |
|---|---|
| AWS account in the **same region** as the workspace | Cross-region reads are slower and cost egress |
| Permission to create an S3 bucket, an IAM role and an IAM policy | Terraform creates the bucket `rag-<env>-<account-id>` and role `rag-<env>-uc-access` |
| Understanding of the trust relationship | The role trusts the Databricks Unity Catalog master role with **your** external ID and also trusts itself. Terraform reads the right policy from the Databricks provider, so you never paste ARNs by hand |
| Optional: **Amazon Bedrock** model access | Request access to the model in the Bedrock console first, in the region you will call |
| Terraform state backend | An S3 bucket for state (with `use_lockfile = true`) |
| For the infrastructure workflow: an IAM role GitHub can assume via OIDC | Only if you run Terraform from GitHub Actions |

## Azure (Azure Databricks)

| Requirement | Notes |
|---|---|
| Subscription in the **same region** as the workspace | |
| **Contributor** on the resource group | Creates storage, access connector, optional Azure OpenAI |
| **Owner** or **User Access Administrator** on the storage account scope | Needed to assign `Storage Blob Data Contributor` to the access connector's managed identity |
| ADLS Gen2 (hierarchical namespace) | Terraform creates it with shared keys disabled |
| Optional: **Azure OpenAI** quota for your model in some region | Check quota in Azure AI Foundry before you enable it |
| Terraform state backend | A storage account container, with Entra ID auth |
| For the infrastructure workflow: an Entra app with a federated credential for this repo | Only if you run Terraform from GitHub Actions |

## Tools

| Tool | Version | Install |
|---|---|---|
| Databricks CLI | recent (bundles were renamed Declarative Automation Bundles; the `bundle` commands are unchanged) | [Install guide](https://docs.databricks.com/aws/en/dev-tools/cli/install) |
| Terraform | 1.6 or newer | [terraform.io](https://developer.hashicorp.com/terraform/install) |
| Python | 3.10+ (CI uses 3.12) | |
| `aws` CLI or `az` CLI | logged in to the right account / subscription | |
| GitHub | a repo with Actions enabled and the environments listed in [04-production-release.md](04-production-release.md) | |

## Decisions to make with your team

1. **Who uploads documents**, and how (manually, an app, a sync job)? Put those people in a group and pass it as `uploader_groups`.
2. **Who may ask questions**? Readers need `CAN_QUERY` on the endpoint. For apps, create a service principal per app.
3. **Which LLM**: a Databricks-hosted model (simplest), or your own Bedrock / Azure OpenAI deployment (keeps traffic and billing in your cloud account)?
4. **Is the data allowed to be read by an LLM?** Check the classification of the documents with your security team, especially for Restricted or personal data.
5. **Who approves production releases?** They become required reviewers on the `prod-*` GitHub environments.
6. **Budget**: the AI Search endpoint runs 24/7 and the production serving endpoint stays warm. See [cost](05-operations.md#cost).

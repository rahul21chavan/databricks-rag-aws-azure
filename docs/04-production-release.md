# 4. Production release, end to end

![Release flow](diagrams/04-release-flow.png)

The goal: nobody deploys to production from a laptop, every release is tested and evaluated in staging first, a person approves production, and rolling back is one command.

## The flow

| Event | What runs | Where |
|---|---|---|
| Pull request | [`ci.yml`](../.github/workflows/ci.yml): ruff, 43 unit tests, Spark + Delta test of the ingest `MERGE`, `terraform validate` for AWS and Azure | GitHub runners |
| Merge to `main` | [`release.yml`](../.github/workflows/release.yml): CI again, then for each cloud in `DEPLOY_CLOUDS`: `bundle validate`, `bundle deploy -t staging`, `bundle run rag_release` | `staging-<cloud>` environment |
| Tag `v1.2.3` | Same as above, then **waits for approval**, then the same steps with `-t prod` | `prod-<cloud>` environment |
| Manual | `release.yml` "Run workflow" with target staging or prod (e.g. to redeploy) | |
| Manual | [`infra.yml`](../.github/workflows/infra.yml): Terraform plan, and apply when ticked | per environment |

Inside Databricks, the `rag_release` job is the release:

1. **setup**: tables and volumes (idempotent).
2. **ingest**: new or changed documents only.
3. **sync_index**: AI Search catches up with the chunks table.
4. **log_register_agent**: logs the agent from the exact commit (`git_sha` tag), pins the serving dependencies, declares the index and LLM endpoints as resources (so serving gets short-lived credentials, no tokens), registers a new version in Unity Catalog and gives it the alias **`@challenger`**.
5. **evaluate_gate**: runs [`conf/eval_set.jsonl`](../conf/eval_set.jsonl) through `@challenger` and scores it with MLflow LLM judges (`correctness`, `retrieval_groundedness`, `relevance_to_query`, `safety`). If any mean score is below [`conf/eval_gate.yaml`](../conf/eval_gate.yaml), **the job fails here and nothing is deployed**.
6. **deploy**: moves `@previous` to the current champion, `agents.deploy` updates the endpoint (the old version keeps serving until the new one is ready), sets **`@champion`**, waits until the endpoint is ready.
7. **smoke_test**: sends a real question to the endpoint and checks that an answer and sources come back.

Because prod runs the same job as staging, a release that passed staging has already been through every step once.

## One-time setup

### 1. Terraform each environment

Run [02-deploy-aws.md](02-deploy-aws.md) or [03-deploy-azure.md](03-deploy-azure.md) step 2 with `environment = "staging"` and again with `environment = "prod"` (separate state files). You can use one workspace for both, or separate workspaces (recommended for prod). If both share one workspace, set `create_ai_search_endpoint = false` for the second one, since the endpoint is shared.

Each apply prints `deployer_application_id`, the service principal that will deploy that environment.

### 2. Let GitHub log in as the service principal, without secrets

Databricks supports workload identity federation for GitHub Actions: GitHub issues a short-lived OIDC token for the workflow run and Databricks exchanges it for a token of the service principal. Nothing to store or rotate.

An account admin creates one federation policy per environment:

```bash
# numeric ID of the service principal (account console > User management > Service principals)
databricks account service-principal-federation-policy create <sp-numeric-id> --json '{
  "oidc_policy": {
    "issuer":    "https://token.actions.githubusercontent.com",
    "audiences": ["<your-databricks-account-id>"],
    "subject":   "repo:rahul21chavan@85356569/databricks-rag-aws-azure@1502134953:environment:prod-aws"
  }
}'
```

The `subject` pins the policy to this repository **and** to one GitHub environment, so a workflow on a random branch cannot deploy to prod. Repositories created after mid-July 2026 use the numeric `owner@id/repo@id` form shown above; older repositories use `repo:owner/repo:environment:prod-aws`. If the login fails, compare the `sub` claim GitHub sends with your policy. Details: [Enable workload identity federation for GitHub Actions](https://docs.databricks.com/aws/en/dev-tools/auth/provider-github).

*Fallback:* create an OAuth secret for the service principal and store it as the environment secret `DATABRICKS_CLIENT_SECRET`. The workflows switch to `oauth-m2m` automatically when that secret exists.

### 3. Create the GitHub environments

**Settings > Environments**, one per cloud and stage you use:

| Environment | Variables | Protection rules |
|---|---|---|
| `staging-aws` / `staging-azure` | `DATABRICKS_HOST`, `DATABRICKS_CLIENT_ID` (= `deployer_application_id` of staging) | Deployment branches: `main` |
| `prod-aws` / `prod-azure` | same, for prod | **Required reviewers**; deployment branches and tags: `v*` |

Then the repository variable (**Settings > Secrets and variables > Actions > Variables**):

```
DEPLOY_CLOUDS = ["aws"]          # or ["azure"], or ["aws","azure"] to release to both
```

Until `DEPLOY_CLOUDS` is set, `release.yml` only runs CI, so the repository is safe to fork.

For [`infra.yml`](../.github/workflows/infra.yml) also add `AWS_ROLE_ARN` (+ optional `AWS_REGION`) or `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` to the same environments, and configure the Terraform backend.

### 4. Protect `main`

Require the CI checks (**Lint and unit tests**, **Ingest MERGE on local Spark + Delta**, **Terraform aws**, **Terraform azure**) and one review before merging.

## Releasing

```bash
# normal change: open a PR, get it reviewed, merge -> staging deploys automatically
git tag v1.2.0 && git push origin v1.2.0   # -> staging again, then waits for approval -> prod
```

Approve in **Actions > Release > Review deployments**. The run summary shows the commit, endpoint and model alias per environment.

## Rolling back

Production misbehaving after a release? Put the previous version back (zero downtime):

```bash
pip install databricks-agents mlflow
export DATABRICKS_HOST=... DATABRICKS_CLIENT_ID=... DATABRICKS_CLIENT_SECRET=...   # or a CLI profile
python scripts/rollback.py --target prod --catalog rag_prod             # back to @previous
python scripts/rollback.py --target prod --catalog rag_prod --version 7 # or any version
```

Then fix forward with a normal PR. Data problems (a bad document) are fixed by removing or replacing the file in `raw_docs/`: the refresh job deletes or replaces its chunks.

## Versioning cheat sheet

| Thing | Version lives in |
|---|---|
| Code | git commit, and the `git_sha` tag on every model version |
| Agent | Unity Catalog model version; `@challenger` = candidate, `@champion` = serving, `@previous` = last champion |
| Prompt and retrieval settings | logged as the model config and MLflow params of each version |
| Serving dependencies | pinned in the logged model (exact versions the job ran with) |
| Infrastructure | Terraform state per environment |
| Evaluation results | MLflow experiment `rag-agent-experiment` under the bundle root |

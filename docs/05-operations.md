# 5. Operations

## Monitoring

| What | Where |
|---|---|
| Every request and response | AI Gateway **inference table** of the endpoint (a Delta table in Unity Catalog). Query it with SQL for volumes, latency and failures |
| Step-by-step traces (retrieval, prompt, LLM call) | MLflow experiment, **Traces** tab. Each trace shows which chunks were retrieved and what the model answered |
| Quality over time | Re-run `evaluate_agent.py` on a sample of real questions, or turn on production monitoring scorers on the experiment |
| User feedback | Review App, or `mlflow.log_feedback` from your app |
| Job failures | Job run history. Add `email_notifications` (or a webhook) in [`resources/rag_jobs.yml`](../resources/rag_jobs.yml) |
| Files that failed to parse | `SELECT * FROM rag_<env>.rag.ingest_errors ORDER BY seen_at DESC` |
| Index health | **Compute > AI Search > rag-ai-search > index**: status, row count, last sync |
| LLM usage and cost per caller | AI Gateway usage tracking on the endpoints (enabled by Terraform for Bedrock / Azure OpenAI) |

A first dashboard query:

```sql
-- Find the table name under Serving > rag-agent-prod > AI Gateway > Inference tables
SELECT date_trunc('hour', request_time) AS hour,
       count(*)                          AS requests,
       avg(execution_duration_ms)        AS avg_ms,
       sum(CASE WHEN status_code <> 200 THEN 1 ELSE 0 END) AS errors
FROM   rag_prod.rag.`rag-agent-prod_payload`
GROUP  BY 1 ORDER BY 1 DESC;
```

## Cost

| Item | Billed | How to keep it down |
|---|---|---|
| AI Search endpoint | per hour, always on | One endpoint per workspace for all environments; delete dev endpoints when idle |
| Serving endpoint | per hour while running | dev/staging use scale-to-zero (already set). Prod stays warm to avoid cold starts; use `workload_size="Small"` until traffic says otherwise |
| Embeddings | per token, at ingest and per query | Only changed chunks are re-embedded (the `MERGE` leaves identical chunks untouched) |
| LLM | per token | Lower `top_k`, `max_tokens`, `chunk_size`; pick a smaller model for simple Q&A |
| Jobs | serverless DBUs while running | File arrival trigger instead of a schedule; `availableNow` streams stop when done |
| Storage | S3 / ADLS | Lifecycle rules expire old versions (AWS) / soft delete 14 days (Azure) |

Set a budget policy and tag everything (`project=databricks-rag` is already on the cloud resources, and the endpoint gets `app` / `env` tags).

## Security checklist

- [ ] No personal access tokens anywhere: CI uses GitHub OIDC federation, serving uses declared resources, apps use OAuth M2M.
- [ ] Storage reachable only through the Unity Catalog credential (AWS: role trusted by external ID; Azure: managed identity, shared keys disabled).
- [ ] Least-privilege grants from [`infra/modules/uc_rag`](../infra/modules/uc_rag/main.tf); readers cannot write, uploaders cannot read tables.
- [ ] Prod jobs run as the service principal (`run_as` in `databricks.yml`).
- [ ] Required reviewers on `prod-*` environments.
- [ ] Terraform state in an encrypted backend with restricted access (it contains the Bedrock / Azure OpenAI keys if you enable them).
- [ ] Documents classified and approved for LLM processing; Restricted data kept out or filtered.
- [ ] AI Gateway guardrails (PII detection, safety filters) considered for the endpoint if users are external.
- [ ] Inference tables have a retention policy that matches your data policy.

### Network isolation

For traffic that never crosses the public internet:

- **AWS**: PrivateLink for the workspace front end (users and apps to the workspace) and back end; S3 gateway endpoint in the workspace VPC; for serverless, a network connectivity configuration with private endpoints to your S3 bucket.
- **Azure**: Private Link for the workspace; private endpoint for the storage account (`dfs` and `blob`); a network connectivity configuration so serverless compute and AI Search reach the storage account through private endpoints.

These are workspace-level settings that usually belong to your platform team's workspace Terraform, so they are not in this repo.

## Day-to-day tasks

| Task | How |
|---|---|
| Add documents | Upload to `raw_docs/`. The refresh job runs within minutes |
| Update a document | Overwrite the file. Its chunks are replaced |
| Remove a document | Delete the file. The next refresh removes its chunks |
| Re-process everything (e.g. new chunk size) | Release the config change, then in **Jobs > rag-refresh-prod > Run now with different parameters**, add `--full-refresh true` to the **ingest** task's parameters. It clears checkpoints and rebuilds the tables from the files in the volume |
| Change the LLM or prompt | Edit `conf/rag_config.yaml` or `src/rag_app/prompts.py`, open a PR. The gate decides if it ships |
| Change the embedding model | Needs a new index: change `embedding_endpoint` and `index_suffix` together, release, then remove the old index |
| Grow the eval set | Add lines to `conf/eval_set.jsonl` from real questions in the inference table, with the facts the answer must contain |

### Scanned PDFs

The built-in parser reads the PDF text layer. For scanned documents or complex layouts (tables, multi-column), use Databricks' `ai_parse_document` SQL function in the ingest step instead of `parse_document`, for example by parsing `content` with `ai_parse_document(content)` before chunking. Keep the output's page numbers so citations stay exact.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| External location test fails on AWS with `AssumeRole` errors | Trust policy external ID or self-assume missing, or IAM not propagated yet | Re-run `terraform apply` (it recomputes the policy); wait a minute and retest |
| External location test fails on Azure with 403 | Role assignment not propagated, or storage firewall | Wait a few minutes; check **Networking** on the storage account and the serverless NCC |
| `setup` fails: catalog not found | Terraform not applied for this environment, or catalog name differs | `terraform output catalog` must match `catalog` in the bundle target |
| `ingest` writes rows to `ingest_errors` with "no extractable text" | Scanned PDF | See [Scanned PDFs](#scanned-pdfs) |
| `sync_index` fails: Change Data Feed not enabled | Table created by hand | `ALTER TABLE ... SET TBLPROPERTIES (delta.enableChangeDataFeed = true)` (the setup task does this) |
| `sync_index` fails: endpoint not found or permission denied | Endpoint name differs, or the deployer has no `CAN_MANAGE` on it | Match `ai_search_endpoint` in `conf/rag_config.yaml`; Terraform grants `CAN_MANAGE` when it creates the endpoint |
| `evaluate_gate` fails | Scores below thresholds | Open the MLflow run: look at the per-question judge rationales. Fix retrieval (chunking, `top_k`), the prompt, or the eval set, not the threshold |
| `deploy` times out | Endpoint build failed | **Serving > endpoint > Events / Logs**. Usually a dependency or permission problem on a declared resource |
| Answers say "I could not find this" for things that are in the docs | Retrieval miss | Check the trace's retrieved chunks; try `query_type: HYBRID`, a larger `top_k`, smaller chunks |
| 403 when an app calls the endpoint | Missing `CAN_QUERY` | Grant it on the endpoint to the app's service principal |

# Databricks RAG on AWS and Azure

**A production-ready retrieval-augmented generation (RAG) system on Databricks, connected to your own cloud storage on AWS (S3) or Azure (ADLS Gen2), with infrastructure as code, an evaluation gate and a CI/CD release pipeline.**

Drop documents into a bucket or container. A serverless job parses and chunks them, Databricks AI Search (formerly Vector Search) indexes them, and a Mosaic AI agent answers questions with numbered citations from a Model Serving endpoint. Every release is evaluated by LLM judges before it reaches users, and rolls back with one command.

[![CI](https://github.com/rahul21chavan/databricks-rag-aws-azure/actions/workflows/ci.yml/badge.svg)](https://github.com/rahul21chavan/databricks-rag-aws-azure/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-3776ab)
![Terraform](https://img.shields.io/badge/terraform-AWS%20%7C%20Azure-7b42bc)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

## Who this is for

Data and ML engineers who want to take RAG on Databricks from a notebook demo to something a company can run: governed by Unity Catalog, reading documents from the company's own cloud account, deployed the same way to staging and production, on either cloud.

## What you get

| Layer | What is in the repo | Where |
|---|---|---|
| Cloud connection | S3 bucket + IAM role trusted by Unity Catalog (AWS), or ADLS Gen2 + Access Connector managed identity (Azure). Storage credential, external location, catalog, schema, external volume, grants, AI Search endpoint, deployer service principal | [`infra/aws`](infra/aws), [`infra/azure`](infra/azure), [`infra/modules/uc_rag`](infra/modules/uc_rag) |
| External LLMs (optional) | Amazon Bedrock or Azure OpenAI behind a Databricks external model endpoint, with AI Gateway rate limits and usage tracking | [`infra/aws/bedrock.tf`](infra/aws/bedrock.tf), [`infra/azure/azure_openai.tf`](infra/azure/azure_openai.tf) |
| Ingestion | Auto Loader (incremental, exactly once) into a bronze table, parse PDF / TXT / Markdown / HTML, chunk with overlap, one atomic `MERGE` per batch into a silver table with Change Data Feed. Edited files replace their old chunks, deleted files disappear, broken files go to a quarantine table | [`jobs/ingest_documents.py`](jobs/ingest_documents.py), [`src/rag_app`](src/rag_app) |
| Retrieval | AI Search Delta Sync index with Databricks-computed embeddings (`databricks-gte-large-en`), hybrid (vector + keyword) search | [`jobs/sync_index.py`](jobs/sync_index.py), [`src/rag_app/retriever.py`](src/rag_app/retriever.py) |
| Agent | MLflow `ResponsesAgent`: retrieve, build a grounded prompt with numbered sources, call any chat endpoint, return the answer with `[n]` citations and a source list. Streaming supported, MLflow tracing on every step | [`src/rag_app/agent.py`](src/rag_app/agent.py) |
| Release gate | MLflow GenAI evaluation (correctness, groundedness, relevance, safety) against thresholds. Below threshold, nothing is deployed | [`jobs/evaluate_agent.py`](jobs/evaluate_agent.py), [`conf/eval_gate.yaml`](conf/eval_gate.yaml) |
| Serving | Unity Catalog model with `@challenger` / `@champion` / `@previous` aliases, `agents.deploy` to Model Serving with zero-downtime updates, inference tables, smoke test, one-command rollback | [`jobs/deploy_agent.py`](jobs/deploy_agent.py), [`scripts/rollback.py`](scripts/rollback.py) |
| Orchestration | Declarative Automation Bundle (formerly Databricks Asset Bundles) with `dev`, `staging` and `prod` targets, a file-arrival refresh job and a release job, all on serverless | [`databricks.yml`](databricks.yml), [`resources/rag_jobs.yml`](resources/rag_jobs.yml) |
| CI/CD | GitHub Actions: lint, unit tests, a Spark + Delta test of the ingest `MERGE`, `terraform validate` for both clouds, then staging on every merge and production on a version tag after a manual approval. Keyless auth with GitHub OIDC | [`.github/workflows`](.github/workflows) |
| Docs | Requirements checklist, step-by-step AWS and Azure guides, release and operations guides, whiteboard diagrams (PNG + editable Excalidraw) | [`docs`](docs) |

## Architecture

![Databricks RAG on AWS](docs/diagrams/02-architecture-aws.png)

The Azure version is the same picture with an ADLS Gen2 container, an Access Connector managed identity and optional Azure OpenAI: [docs/diagrams/03-architecture-azure.png](docs/diagrams/03-architecture-azure.png).

**How one question is answered**

1. Your app sends `POST /serving-endpoints/rag-agent-prod/invocations` with OAuth machine-to-machine credentials.
2. The agent runs a hybrid search on the AI Search index and takes the top 5 chunks.
3. It sends the chunks as numbered sources plus the question to the LLM endpoint (a Databricks-hosted model, or Bedrock / Azure OpenAI through an external model endpoint).
4. It returns the answer with `[1]`-style citations and, in `custom_outputs.sources`, the file, page and score of every source. The request and answer are logged to an inference table and traced in MLflow.

If nothing relevant is found, the agent says so instead of guessing, and the LLM is not called.

## Start here

| Step | Guide |
|---|---|
| 1. Check you have everything | [docs/01-requirements.md](docs/01-requirements.md) (with the [whiteboard checklist](docs/diagrams/01-requirements-whiteboard.png)) |
| 2. Deploy on your cloud | [docs/02-deploy-aws.md](docs/02-deploy-aws.md) **or** [docs/03-deploy-azure.md](docs/03-deploy-azure.md) |
| 3. Automate releases | [docs/04-production-release.md](docs/04-production-release.md) |
| 4. Run it day to day | [docs/05-operations.md](docs/05-operations.md): monitoring, cost, security, troubleshooting |

### Quick start in a dev workspace (about 30 minutes)

You can try the whole pipeline in an existing Unity Catalog workspace before you set up any cloud storage. The setup task creates a managed volume when Terraform has not created an external one.

```bash
git clone https://github.com/rahul21chavan/databricks-rag-aws-azure.git
cd databricks-rag-aws-azure

# 1. Authenticate the Databricks CLI (opens a browser)
databricks auth login --host https://<your-workspace-url>

# 2. Create a catalog you own (Terraform does this in staging/prod).
#    If your metastore has no default storage, add --storage-root s3://... or abfss://...
databricks catalogs create rag_dev

# 3. Deploy the bundle to your personal dev target
databricks bundle deploy -t dev

# 4. Upload the sample documents into the volume
databricks fs mkdirs dbfs:/Volumes/rag_dev/rag/raw_docs   # the setup task also creates it
databricks fs cp -r sample_docs dbfs:/Volumes/rag_dev/rag/raw_docs/

# 5. Run the full release: ingest, index, log, evaluate, deploy, smoke test
databricks bundle run -t dev rag_release

# 6. Ask a question
pip install databricks-sdk
python scripts/query_endpoint.py --endpoint rag-agent-dev "How many days of annual leave do I get?"
```

The first run takes longer because the AI Search endpoint and the serving endpoint are created (roughly 10 to 30 minutes in total). Later runs only process changed files.

> If step 4 fails because the volume does not exist yet, run `databricks bundle run -t dev rag_refresh` once (it creates it), then upload and continue.

## Repository map

```
.
├── databricks.yml               # bundle: dev / staging / prod targets
├── resources/rag_jobs.yml       # rag_refresh (file arrival) and rag_release jobs
├── conf/
│   ├── rag_config.yaml          # all tunables: models, chunking, top_k, names
│   ├── agent_config.yaml        # local dev config for the agent
│   ├── eval_set.jsonl           # questions + expected facts for the release gate
│   └── eval_gate.yaml           # minimum scores to promote a model
├── src/rag_app/                 # pure-Python package (unit-tested)
│   ├── parsing.py  chunking.py  pipeline.py  prompts.py  retriever.py
│   ├── agent.py                 # MLflow ResponsesAgent (models from code)
│   └── config.py
├── jobs/                        # one file per job task
├── scripts/                     # query_endpoint.py, rollback.py
├── infra/
│   ├── modules/uc_rag/          # Unity Catalog objects, identical on both clouds
│   ├── aws/                     # S3, IAM role, storage credential, optional Bedrock
│   └── azure/                   # ADLS Gen2, Access Connector, optional Azure OpenAI
├── tests/                       # unit tests + Spark/Delta integration test
├── sample_docs/                 # fictional handbook to try the pipeline
├── docs/                        # guides and whiteboard diagrams
└── .github/workflows/           # ci, release, deploy-target, infra
```

## Configuration

Everything you would tune lives in [`conf/rag_config.yaml`](conf/rag_config.yaml):

| Setting | Default | Notes |
|---|---|---|
| `llm_endpoint` | `databricks-meta-llama-3-3-70b-instruct` | Any chat endpoint in your workspace: another Foundation Model API (for example a Claude, GPT or Gemini model listed on your workspace's Serving page) or the Bedrock / Azure OpenAI endpoint from Terraform |
| `embedding_endpoint` | `databricks-gte-large-en` | Used by the index. Changing it means recreating the index |
| `query_type` | `HYBRID` | `ANN` (vector only), `HYBRID` or `FULL_TEXT` |
| `top_k` | `5` | Chunks sent to the LLM |
| `chunk_size` / `chunk_overlap` | `1200` / `150` characters | About 300 tokens per chunk |

Model availability differs by cloud and region. Check **Serving** in your workspace for the exact endpoint names you can use.

## Testing

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest -q --ignore=tests/integration      # 43 unit tests, no Databricks needed

# Integration test of the ingest MERGE on a real local Delta table (needs Java 17)
pip install "pyspark==4.0.*" "delta-spark==4.0.*"
pytest -q tests/integration
```

What is not tested here: anything that needs a live workspace (bundle deploy, AI Search, Model Serving, Terraform apply). The release job's evaluation gate and smoke test are the checks for those, and they run on every deployment.

## Cost, roughly

The always-on parts are the AI Search endpoint (one per workspace, shared by all indexes) and, in prod, the serving endpoint (dev and staging scale to zero). Jobs are serverless and only bill while they run. LLM and embedding calls are billed per token. Use the Databricks pricing calculator for your region, and see [docs/05-operations.md](docs/05-operations.md#cost) for ways to keep the bill down.

## License

MIT, see [LICENSE](LICENSE). The sample documents describe a fictional company.

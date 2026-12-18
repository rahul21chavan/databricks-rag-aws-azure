# Changelog

## v1.0.0

First release.

- Ingestion: Auto Loader from a Unity Catalog volume on S3 or ADLS Gen2, PDF / TXT / Markdown / HTML parsing, recursive chunking with overlap and page-exact citations, atomic `MERGE` with replace-on-edit and delete-on-remove, quarantine table for unparseable files.
- Retrieval: Databricks AI Search Delta Sync index with managed embeddings and hybrid search.
- Agent: MLflow `ResponsesAgent` with streaming, tracing, numbered citations and a source list; refuses to answer without sources.
- Release gate: MLflow GenAI LLM judges with configurable thresholds.
- Serving: Unity Catalog aliases (`@challenger`, `@champion`, `@previous`), `agents.deploy`, smoke test, one-command rollback.
- Infrastructure: Terraform for AWS (S3, IAM role with external ID) and Azure (ADLS Gen2, Access Connector), shared Unity Catalog module, optional Bedrock and Azure OpenAI external model endpoints.
- CI/CD: GitHub Actions with OIDC federation, staging on merge, approved production on tags, per-cloud environments.

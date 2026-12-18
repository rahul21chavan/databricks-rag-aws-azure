"""Task 3: create the AI Search endpoint and Delta Sync index on first run, sync it afterwards.

The index reads the chunks table through Change Data Feed and Databricks computes the
embeddings with `embedding_endpoint`, so there is no embedding code to maintain.
TRIGGERED mode syncs only when this task runs (cheaper than CONTINUOUS).
"""

import argparse
import time

from databricks.ai_search.client import AISearchClient

from rag_app.config import load_config

parser = argparse.ArgumentParser()
parser.add_argument("--config", required=True)
parser.add_argument("--catalog", required=True)
parser.add_argument("--schema", required=True)
args, _ = parser.parse_known_args()
cfg = load_config(args.config, catalog=args.catalog, schema=args.schema)

client = AISearchClient(disable_notice=True)

endpoint_names = {e["name"] for e in client.list_endpoints().get("endpoints", [])}
if cfg.ai_search_endpoint not in endpoint_names:
    # Normally created by Terraform; created here so a fresh dev workspace also works.
    print(f"Creating AI Search endpoint {cfg.ai_search_endpoint} (takes several minutes)")
    client.create_endpoint_and_wait(name=cfg.ai_search_endpoint, endpoint_type="STANDARD")
else:
    client.wait_for_endpoint(cfg.ai_search_endpoint)

if not client.index_exists(endpoint_name=cfg.ai_search_endpoint, index_name=cfg.index_name):
    print(f"Creating Delta Sync index {cfg.index_name}")
    client.create_delta_sync_index_and_wait(
        endpoint_name=cfg.ai_search_endpoint,
        index_name=cfg.index_name,
        source_table_name=cfg.chunks_table_fq,
        primary_key="chunk_id",
        pipeline_type="TRIGGERED",
        embedding_source_column="text",
        embedding_model_endpoint_name=cfg.embedding_endpoint,
        columns_to_sync=["chunk_id", "doc_path", "doc_title", "page", "chunk_index", "text"],
    )
else:
    index = client.get_index(endpoint_name=cfg.ai_search_endpoint, index_name=cfg.index_name)
    print(f"Syncing {cfg.index_name}")
    index.sync()
    # Wait for the triggered sync to finish so the next task (evaluation) sees fresh data
    deadline = time.time() + 60 * 60
    while time.time() < deadline:
        status = index.describe().get("status", {})
        if status.get("ready") and "ONLINE_NO_PENDING_UPDATE" in status.get("detailed_state", ""):
            break
        print("  ", status.get("detailed_state"), status.get("message", "")[:120])
        time.sleep(30)
    else:
        raise TimeoutError("Index sync did not finish within 60 minutes")

desc = client.get_index(endpoint_name=cfg.ai_search_endpoint, index_name=cfg.index_name).describe()
print(
    "Index status:",
    desc.get("status", {}).get("detailed_state"),
    "| rows indexed:",
    desc.get("status", {}).get("indexed_row_count"),
)

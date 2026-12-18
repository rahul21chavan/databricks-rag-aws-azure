"""Task 1: create the schema objects the pipeline needs (idempotent).

Terraform creates the catalog, schema and the external volume on S3 / ADLS.
This task adds what belongs to the application: tables and the checkpoint volume.
In a dev workspace without Terraform it also creates the schema and a managed volume,
so you can try everything before wiring up cloud storage.
"""

import argparse

from rag_app.config import load_config
from rag_app.pipeline import CHUNK_FIELDS

parser = argparse.ArgumentParser()
parser.add_argument("--config", required=True)
parser.add_argument("--catalog", required=True)
parser.add_argument("--schema", required=True)
args, _ = parser.parse_known_args()
cfg = load_config(args.config, catalog=args.catalog, schema=args.schema)

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {cfg.fq_schema}")
# No-op when Terraform already created it as an EXTERNAL volume on S3 / ADLS
spark.sql(f"CREATE VOLUME IF NOT EXISTS {cfg.fq_schema}.{cfg.source_volume}")
spark.sql(f"CREATE VOLUME IF NOT EXISTS {cfg.fq_schema}.{cfg.checkpoint_volume}")

spark.sql(
    f"""
    CREATE TABLE IF NOT EXISTS {cfg.raw_table_fq} (
      path STRING NOT NULL,
      modification_time TIMESTAMP,
      length BIGINT,
      content BINARY,
      ingested_at TIMESTAMP
    )
    COMMENT 'Bronze: raw files loaded by Auto Loader from the source volume'
    """
)

columns = ",\n      ".join(f"{name} {dtype}" for name, dtype in CHUNK_FIELDS)
spark.sql(
    f"""
    CREATE TABLE IF NOT EXISTS {cfg.chunks_table_fq} (
      {columns},
      updated_at TIMESTAMP,
      CONSTRAINT chunks_pk PRIMARY KEY (chunk_id)
    )
    COMMENT 'Silver: parsed, chunked text. Source table of the AI Search index'
    TBLPROPERTIES (delta.enableChangeDataFeed = true)
    """
)
# AI Search Delta Sync needs Change Data Feed. Enforce it even on pre-existing tables.
spark.sql(f"ALTER TABLE {cfg.chunks_table_fq} SET TBLPROPERTIES (delta.enableChangeDataFeed = true)")

spark.sql(
    f"""
    CREATE TABLE IF NOT EXISTS {cfg.fq_schema}.ingest_errors (
      doc_path STRING, error STRING, seen_at TIMESTAMP
    )
    COMMENT 'Quarantine: files that could not be parsed'
    """
)
print(f"Ready: {cfg.fq_schema} (volume {cfg.volume_path})")

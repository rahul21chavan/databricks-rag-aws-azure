"""Task 2: incremental ingestion. Volume (S3 / ADLS) -> bronze -> silver chunks.

* Auto Loader picks up only new or changed files (exactly-once via checkpoints).
* Each changed document has its old chunks replaced, so edits never leave stale text.
* Files that fail to parse go to `ingest_errors` instead of failing the run.
"""

import argparse

from pyspark.sql import functions as F
from pyspark.sql import types as T
from pyspark.sql.window import Window

from rag_app.config import load_config
from rag_app.pipeline import CHUNK_FIELDS, merge_chunks_sql, parse_and_chunk

parser = argparse.ArgumentParser()
parser.add_argument("--config", required=True)
parser.add_argument("--catalog", required=True)
parser.add_argument("--schema", required=True)
parser.add_argument("--full-refresh", default="false")
args, _ = parser.parse_known_args()
cfg = load_config(args.config, catalog=args.catalog, schema=args.schema)

bronze_ckpt = f"{cfg.checkpoint_path}/bronze"
silver_ckpt = f"{cfg.checkpoint_path}/silver"

if args.full_refresh.lower() == "true":
    # Rebuild everything from the files currently in the volume
    dbutils.fs.rm(bronze_ckpt, True)
    dbutils.fs.rm(silver_ckpt, True)
    spark.sql(f"TRUNCATE TABLE {cfg.raw_table_fq}")
    spark.sql(f"TRUNCATE TABLE {cfg.chunks_table_fq}")

# ---------------------------------------------------------------- bronze
glob = "{" + ",".join(f"*{ext}" for ext in cfg.allowed_extensions) + "}"
raw = (
    spark.readStream.format("cloudFiles")
    .option("cloudFiles.format", "binaryFile")
    .option("pathGlobFilter", glob)
    .option("cloudFiles.allowOverwrites", "true")  # re-ingest a file when it is replaced
    # With file events enabled on the external location, uncomment for cheaper listing:
    # .option("cloudFiles.useManagedFileEvents", "true")
    .load(cfg.volume_path)
    .select(
        F.col("path"),
        F.col("modificationTime").alias("modification_time"),
        F.col("length"),
        F.col("content"),
        F.current_timestamp().alias("ingested_at"),
    )
)
(
    raw.writeStream.option("checkpointLocation", bronze_ckpt)
    .trigger(availableNow=True)
    .toTable(cfg.raw_table_fq)
    .awaitTermination()
)

# ---------------------------------------------------------------- silver
_spark_type = {"STRING": T.StringType(), "INT": T.IntegerType()}
chunk_struct = T.StructType([T.StructField(name, _spark_type[dtype]) for name, dtype in CHUNK_FIELDS])
result_type = T.StructType(
    [T.StructField("chunks", T.ArrayType(chunk_struct)), T.StructField("error", T.StringType())]
)
size, overlap, allowed = cfg.chunk_size, cfg.chunk_overlap, cfg.allowed_extensions
staging = f"{cfg.fq_schema}._staging_parsed"


@F.udf(result_type)
def parse_udf(path, content):
    return parse_and_chunk(path, content, size, overlap, allowed)


def upsert_batch(batch_df, batch_id):
    sess = batch_df.sparkSession
    latest_first = Window.partitionBy("path").orderBy(F.col("modification_time").desc())
    # Parse once and materialise (serverless compute does not support .cache()).
    (
        batch_df.withColumn("rn", F.row_number().over(latest_first))
        .filter("rn = 1")  # only the newest version of a file within this micro-batch
        .select(
            F.regexp_replace("path", "^dbfs:", "").alias("doc_path"),
            parse_udf("path", "content").alias("parsed"),
        )
        .write.mode("overwrite")
        .saveAsTable(staging)
    )
    parsed = sess.table(staging)
    parsed.select("doc_path").distinct().createOrReplaceTempView("changed_docs")
    (
        parsed.select(F.explode("parsed.chunks").alias("c"))
        .select("c.*")
        .withColumn("updated_at", F.current_timestamp())
        .createOrReplaceTempView("new_chunks")
    )

    # One atomic MERGE per batch (see rag_app.pipeline.merge_chunks_sql)
    sess.sql(merge_chunks_sql(cfg.chunks_table_fq))
    (
        parsed.filter("parsed.error IS NOT NULL")
        .select("doc_path", F.col("parsed.error").alias("error"), F.current_timestamp().alias("seen_at"))
        .write.mode("append")
        .saveAsTable(f"{cfg.fq_schema}.ingest_errors")
    )


(
    spark.readStream.table(cfg.raw_table_fq)
    .writeStream.foreachBatch(upsert_batch)
    .option("checkpointLocation", silver_ckpt)
    .trigger(availableNow=True)
    .start()
    .awaitTermination()
)

total = spark.table(cfg.chunks_table_fq).count()
errs = spark.table(f"{cfg.fq_schema}.ingest_errors").count()
spark.sql(f"DROP TABLE IF EXISTS {staging}")

# ---------------------------------------------------------------- deletions
# A file removed from S3 / ADLS must disappear from answers too. List what is in the volume
# now (binaryFile prunes the content column, so this only lists) and drop orphaned chunks.
(
    spark.read.format("binaryFile")
    .option("pathGlobFilter", glob)
    .option("recursiveFileLookup", "true")
    .load(cfg.volume_path)
    .select(F.regexp_replace("path", "^dbfs:", "").alias("doc_path"))
    .createOrReplaceTempView("present_docs")
)
spark.sql(
    f"""
    DELETE FROM {cfg.chunks_table_fq}
    WHERE doc_path NOT IN (SELECT doc_path FROM present_docs)
    """
)
print(f"Chunks table now holds {total} chunks. Files in quarantine so far: {errs}")

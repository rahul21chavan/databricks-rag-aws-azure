"""Runs the chunk MERGE against a real local Spark + Delta Lake.

    pip install "pyspark==4.0.*" "delta-spark==4.0.*"
    pytest tests/integration

Skipped automatically when pyspark / delta-spark are not installed.
"""

import datetime as dt

import pytest

pyspark = pytest.importorskip("pyspark")
delta = pytest.importorskip("delta")

from rag_app.chunking import chunk_pages  # noqa: E402
from rag_app.parsing import Page  # noqa: E402
from rag_app.pipeline import CHUNK_FIELDS, merge_chunks_sql  # noqa: E402

TABLE = "chunks"


@pytest.fixture(scope="module")
def spark(tmp_path_factory):
    import os

    from delta import configure_spark_with_delta_pip
    from pyspark.sql import SparkSession

    warehouse = tmp_path_factory.mktemp("warehouse")
    builder = (
        SparkSession.builder.master("local[2]")
        .appName("rag-merge-test")
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog")
        .config("spark.sql.warehouse.dir", str(warehouse))
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", "2")
    )
    # Offline / proxied machines: point DELTA_JARS at pre-downloaded delta-spark + delta-storage jars
    jars = os.environ.get("DELTA_JARS")
    session = (
        builder.config("spark.jars", jars) if jars else configure_spark_with_delta_pip(builder)
    ).getOrCreate()
    cols = ", ".join(f"{n} {t}" for n, t in CHUNK_FIELDS)
    session.sql(
        f"CREATE TABLE {TABLE} ({cols}, updated_at TIMESTAMP) USING DELTA "
        "TBLPROPERTIES (delta.enableChangeDataFeed = true)"
    )
    yield session
    session.stop()


def apply(spark, docs: dict[str, list[str]]):
    """Simulate one micro-batch: docs maps path -> list of page texts."""
    rows = []
    for path, pages in docs.items():
        rows += chunk_pages(path, [Page(i + 1, t) for i, t in enumerate(pages)], 200, 20)
    now = dt.datetime.now()
    schema = ", ".join(f"{n} {t}" for n, t in CHUNK_FIELDS) + ", updated_at TIMESTAMP"
    spark.createDataFrame([{**r, "updated_at": now} for r in rows], schema).createOrReplaceTempView(
        "new_chunks"
    )
    spark.createDataFrame([(p,) for p in docs], "doc_path STRING").createOrReplaceTempView("changed_docs")
    spark.sql(merge_chunks_sql(TABLE))


def table(spark):
    return {r.chunk_id: r for r in spark.table(TABLE).collect()}


def test_insert_update_shrink_and_isolation(spark):
    a, b = "/Volumes/c/s/v/a.md", "/Volumes/c/s/v/b.md"
    apply(spark, {a: ["alpha " * 60, "beta " * 60, "gamma " * 60], b: ["other doc"]})
    first = table(spark)
    assert {r.page for r in first.values() if r.doc_path == a} == {1, 2, 3}
    version_after_insert = spark.sql(f"DESCRIBE HISTORY {TABLE}").first().version

    # Same content again: MERGE must not rewrite anything (no needless re-embedding)
    apply(spark, {a: ["alpha " * 60, "beta " * 60, "gamma " * 60]})
    cdf = (
        spark.read.format("delta")
        .option("readChangeFeed", "true")
        .option("startingVersion", version_after_insert + 1)
        .table(TABLE)
    )
    assert cdf.count() == 0

    # Doc a edited: page 2 changed, page 3 removed. Doc b untouched.
    apply(spark, {a: ["alpha " * 60, "BETA CHANGED " * 30]})
    after = table(spark)
    pages_a = {r.page for r in after.values() if r.doc_path == a}
    assert pages_a == {1, 2}
    assert all("CHANGED" in r.text for r in after.values() if r.doc_path == a and r.page == 2)
    assert [r for r in after.values() if r.doc_path == b] == [r for r in first.values() if r.doc_path == b]
    assert len(after) == len(set(after))

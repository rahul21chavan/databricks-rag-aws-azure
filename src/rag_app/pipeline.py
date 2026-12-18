"""Spark-free functions used by the ingestion job (and unit-tested locally)."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Any

from rag_app.chunking import chunk_pages
from rag_app.parsing import UnsupportedFileType, parse_document

# Schema of the chunks table, shared by the job (as a Spark DDL string) and the tests
CHUNK_FIELDS = [
    ("chunk_id", "STRING"),
    ("doc_path", "STRING"),
    ("doc_title", "STRING"),
    ("page", "INT"),
    ("chunk_index", "INT"),
    ("text", "STRING"),
    ("char_count", "INT"),
]


def to_volume_path(path: str) -> str:
    """Auto Loader reports `dbfs:/Volumes/...`; store the readable `/Volumes/...` form."""
    return path[len("dbfs:") :] if path.startswith("dbfs:") else path


def parse_and_chunk(
    path: str,
    content: bytes,
    chunk_size: int,
    chunk_overlap: int,
    allowed_extensions: tuple[str, ...] = (".pdf", ".txt", ".md", ".html", ".htm"),
) -> dict[str, Any]:
    """Parse one file and split it into chunk rows.

    Never raises: a bad file must not fail the whole batch. Errors are returned and the
    job writes them to a quarantine table for someone to look at.
    """
    doc_path = to_volume_path(path)
    if PurePosixPath(doc_path).suffix.lower() not in allowed_extensions:
        return {"chunks": [], "error": f"skipped: extension not allowed ({doc_path})"}
    try:
        pages = parse_document(doc_path, bytes(content))
    except UnsupportedFileType as exc:
        return {"chunks": [], "error": str(exc)}
    except Exception as exc:  # corrupt PDF, encrypted file, ...
        return {"chunks": [], "error": f"parse failed: {type(exc).__name__}: {exc}"}
    if not pages:
        return {"chunks": [], "error": "no extractable text (scanned PDF? see ai_parse_document)"}
    return {"chunks": chunk_pages(doc_path, pages, chunk_size, chunk_overlap), "error": None}


def merge_chunks_sql(chunks_table: str, new_view: str = "new_chunks", docs_view: str = "changed_docs") -> str:
    """One atomic MERGE that makes `chunks_table` match the newly parsed documents.

    * new chunks are inserted, changed chunks updated, identical chunks left alone
      (so the AI Search index re-embeds only what really changed);
    * chunks of a changed document that no longer exist (the file got shorter) are deleted.
    """
    cols = ", ".join(name for name, _ in CHUNK_FIELDS)
    old_cols = ", ".join(f"o.{name}" for name, _ in CHUNK_FIELDS)
    updates = ", ".join(f"t.{name} = s.{name}" for name, _ in CHUNK_FIELDS if name != "chunk_id")
    return f"""
MERGE INTO {chunks_table} AS t
USING (
  SELECT {cols}, updated_at, false AS _delete FROM {new_view}
  UNION ALL
  SELECT {old_cols}, o.updated_at, true AS _delete
  FROM {chunks_table} o
  JOIN {docs_view} d ON o.doc_path = d.doc_path
  LEFT ANTI JOIN {new_view} n ON o.chunk_id = n.chunk_id
) AS s
ON t.chunk_id = s.chunk_id
WHEN MATCHED AND s._delete THEN DELETE
WHEN MATCHED AND NOT s._delete AND t.text <> s.text THEN UPDATE SET {updates}, t.updated_at = s.updated_at
WHEN NOT MATCHED AND NOT s._delete THEN INSERT ({cols}, updated_at)
  VALUES ({", ".join("s." + name for name, _ in CHUNK_FIELDS)}, s.updated_at)
"""

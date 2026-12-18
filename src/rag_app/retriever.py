"""Retriever over a Databricks AI Search (formerly Vector Search) Delta Sync index."""

from __future__ import annotations

from typing import Any

# Columns synced into the index from the chunks table
COLUMNS = ["chunk_id", "doc_path", "doc_title", "page", "text"]


def rows_to_documents(result: dict[str, Any]) -> list[dict[str, Any]]:
    """Convert a similarity_search response into MLflow retriever-span documents.

    The response holds `manifest.columns` (names, with the score appended last)
    and `result.data_array` (rows).
    """
    names = [c["name"] for c in result.get("manifest", {}).get("columns", [])]
    docs = []
    for row in result.get("result", {}).get("data_array", []) or []:
        rec = dict(zip(names, row, strict=False))
        page = rec.get("page")
        docs.append(
            {
                "id": rec.get("chunk_id"),
                "page_content": rec.get("text", ""),
                "metadata": {
                    "doc_path": rec.get("doc_path"),
                    "doc_title": rec.get("doc_title"),
                    "page": int(page) if page is not None else None,
                    "score": rec.get("score"),
                },
            }
        )
    return docs


class AISearchRetriever:
    """Thin wrapper so the agent can be tested with a fake retriever."""

    def __init__(self, index_name: str, query_type: str = "HYBRID", top_k: int = 5):
        from databricks.ai_search.client import AISearchClient  # lazy: not needed in unit tests

        self.index_name = index_name
        self.query_type = query_type
        self.top_k = top_k
        # On Model Serving, credentials come from the resources declared when the model was logged
        self._index = AISearchClient(disable_notice=True).get_index(index_name=index_name)

    def __call__(self, query: str, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        result = self._index.similarity_search(
            query_text=query,
            columns=COLUMNS,
            num_results=self.top_k,
            query_type=self.query_type,
            filters=filters,
        )
        return rows_to_documents(result)

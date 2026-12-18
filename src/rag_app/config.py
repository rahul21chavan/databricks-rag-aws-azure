"""Single source of configuration for jobs and the agent.

`conf/rag_config.yaml` holds the defaults. Every job receives `--catalog` and `--schema`
from the bundle target (dev, staging, prod), so the same code runs in every environment
and every cloud. Only names change between environments, never code.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class RagConfig:
    # Unity Catalog location (overridden per bundle target)
    catalog: str = "rag_dev"
    schema: str = "rag"
    source_volume: str = "raw_docs"
    checkpoint_volume: str = "checkpoints"

    # Tables and objects, created inside catalog.schema
    raw_table: str = "raw_documents"
    chunks_table: str = "document_chunks"
    index_suffix: str = "document_chunks_index"
    model_suffix: str = "rag_agent"

    # AI Search (formerly Vector Search)
    ai_search_endpoint: str = "rag-ai-search"
    embedding_endpoint: str = "databricks-gte-large-en"
    query_type: str = "HYBRID"  # ANN, HYBRID or FULL_TEXT
    top_k: int = 5

    # Generation
    llm_endpoint: str = "databricks-meta-llama-3-3-70b-instruct"
    temperature: float = 0.1
    max_tokens: int = 800

    # Chunking
    chunk_size: int = 1200  # characters, about 300 tokens
    chunk_overlap: int = 150
    allowed_extensions: tuple[str, ...] = field(default=(".pdf", ".txt", ".md", ".html", ".htm"))

    # Serving
    endpoint_name: str = "rag-agent"

    # --- derived names -------------------------------------------------
    @property
    def fq_schema(self) -> str:
        return f"{self.catalog}.{self.schema}"

    @property
    def volume_path(self) -> str:
        return f"/Volumes/{self.catalog}/{self.schema}/{self.source_volume}"

    @property
    def checkpoint_path(self) -> str:
        # Streaming checkpoints get their own managed volume, so Auto Loader never sees them
        return f"/Volumes/{self.catalog}/{self.schema}/{self.checkpoint_volume}"

    @property
    def raw_table_fq(self) -> str:
        return f"{self.fq_schema}.{self.raw_table}"

    @property
    def chunks_table_fq(self) -> str:
        return f"{self.fq_schema}.{self.chunks_table}"

    @property
    def index_name(self) -> str:
        return f"{self.fq_schema}.{self.index_suffix}"

    @property
    def model_name(self) -> str:
        return f"{self.fq_schema}.{self.model_suffix}"

    def agent_config(self) -> dict[str, Any]:
        """The subset of settings the serving container needs (logged as the MLflow model config)."""
        return {
            "index_name": self.index_name,
            "llm_endpoint": self.llm_endpoint,
            "query_type": self.query_type,
            "top_k": self.top_k,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_config(path: str | Path | None = None, **overrides: Any) -> RagConfig:
    """Load YAML defaults, then apply non-empty overrides (for example from job parameters)."""
    data: dict[str, Any] = {}
    if path:
        with open(path, encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
    known = {f.name for f in fields(RagConfig)}
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"Unknown keys in {path}: {sorted(unknown)}")
    if "allowed_extensions" in data:
        data["allowed_extensions"] = tuple(data["allowed_extensions"])
    cfg = RagConfig(**data)
    clean = {k: v for k, v in overrides.items() if v not in (None, "") and k in known}
    cfg = replace(cfg, **clean)
    _validate(cfg)
    return cfg


def _validate(cfg: RagConfig) -> None:
    if cfg.chunk_overlap >= cfg.chunk_size:
        raise ValueError("chunk_overlap must be smaller than chunk_size")
    if cfg.query_type.upper() not in {"ANN", "HYBRID", "FULL_TEXT"}:
        raise ValueError("query_type must be ANN, HYBRID or FULL_TEXT")
    if not 1 <= cfg.top_k <= 50:
        raise ValueError("top_k must be between 1 and 50")
    for name in (cfg.catalog, cfg.schema, cfg.source_volume, cfg.checkpoint_volume):
        if not name.replace("_", "").isalnum():
            raise ValueError(f"Unity Catalog names should be letters, digits and underscores: {name!r}")

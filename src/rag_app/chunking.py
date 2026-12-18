"""Recursive character splitter with overlap.

Prefers to break on paragraphs, then lines, then sentences, then words, so chunks
stay readable. Chunks never cross a page boundary, which keeps citations exact.
Chunk ids are deterministic (hash of path, page and position), so re-ingesting the
same file produces the same ids and the AI Search index updates rows in place.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable
from pathlib import PurePosixPath

from rag_app.parsing import Page

_SEPARATORS = ("\n\n", "\n", ". ", "? ", "! ", "; ", ", ", " ")


def _split(text: str, size: int, separators: tuple[str, ...]) -> list[str]:
    """Split text into pieces no longer than `size`, using the coarsest separator that works."""
    if len(text) <= size:
        return [text]
    for i, sep in enumerate(separators):
        if sep not in text:
            continue
        pieces: list[str] = []
        parts = text.split(sep)
        for j, part in enumerate(parts):
            # keep the separator attached so sentences keep their punctuation
            piece = part + (sep if j < len(parts) - 1 else "")
            if len(piece) > size:
                pieces.extend(_split(piece, size, separators[i + 1 :]))
            elif piece:
                pieces.append(piece)
        return pieces
    # No separator left (for example a very long token): hard cut.
    return [text[k : k + size] for k in range(0, len(text), size)]


def _merge(pieces: list[str], size: int, overlap: int) -> list[str]:
    """Greedily pack pieces into chunks of at most `size` chars, carrying `overlap` chars forward."""
    chunks: list[str] = []
    current = ""
    for piece in pieces:
        if current and len(current) + len(piece) > size:
            chunks.append(current.strip())
            tail = current[-overlap:] if overlap else ""
            # start the overlap on a word boundary
            if tail and " " in tail:
                tail = tail[tail.index(" ") + 1 :]
            current = tail if len(tail) + len(piece) <= size else ""
        current += piece
    if current.strip():
        chunks.append(current.strip())
    return chunks


def split_text(text: str, chunk_size: int = 1200, chunk_overlap: int = 150) -> list[str]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if not 0 <= chunk_overlap < chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and smaller than chunk_size")
    text = text.strip()
    if not text:
        return []
    return _merge(_split(text, chunk_size, _SEPARATORS), chunk_size, chunk_overlap)


def chunk_id(doc_path: str, page: int, index: int) -> str:
    return hashlib.sha256(f"{doc_path}|{page}|{index}".encode()).hexdigest()[:32]


_TITLE = re.compile(r"[_\-]+")


def doc_title(doc_path: str) -> str:
    """`/Volumes/.../hr_leave-policy.pdf` -> `hr leave policy`"""
    return _TITLE.sub(" ", PurePosixPath(doc_path).stem).strip()


def chunk_pages(
    doc_path: str, pages: Iterable[Page], chunk_size: int = 1200, chunk_overlap: int = 150
) -> list[dict]:
    """Rows for the chunks table. Column names match the Delta table and the AI Search index."""
    rows: list[dict] = []
    title = doc_title(doc_path)
    for page in pages:
        for i, text in enumerate(split_text(page.text, chunk_size, chunk_overlap)):
            rows.append(
                {
                    "chunk_id": chunk_id(doc_path, page.number, i),
                    "doc_path": doc_path,
                    "doc_title": title,
                    "page": page.number,
                    "chunk_index": i,
                    "text": text,
                    "char_count": len(text),
                }
            )
    return rows

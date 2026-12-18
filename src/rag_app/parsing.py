"""Turn raw file bytes into text pages.

Pages are kept separate so every chunk can cite an exact page number.
For scanned PDFs or complex layouts, swap `parse_document` for the
`ai_parse_document` SQL function (see docs/05-operations.md).
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import PurePosixPath


@dataclass(frozen=True)
class Page:
    number: int  # 1-based
    text: str


class UnsupportedFileType(ValueError):
    pass


_WS = re.compile(r"[ \t\f\v]+")
_BLANKS = re.compile(r"\n{3,}")


def normalize_text(text: str) -> str:
    """Collapse runs of spaces, strip trailing spaces, keep paragraph breaks."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    lines = [_WS.sub(" ", line).strip() for line in text.split("\n")]
    return _BLANKS.sub("\n\n", "\n".join(lines)).strip()


class _HTMLText(HTMLParser):
    _SKIP = {"script", "style", "noscript", "head"}
    _BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "article"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in self._SKIP:
            self._skip_depth += 1
        elif tag in self._BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self._SKIP and self._skip_depth:
            self._skip_depth -= 1
        elif tag in self._BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip_depth:
            self.parts.append(data)


def _decode(content: bytes) -> str:
    if content.startswith((b"\xff\xfe", b"\xfe\xff")):
        return content.decode("utf-16")
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return content.decode("latin-1")


def parse_document(path: str, content: bytes) -> list[Page]:
    """Return the non-empty pages of a document. Raises UnsupportedFileType for other formats."""
    suffix = PurePosixPath(path).suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader  # imported lazily: only PDFs need it

        reader = PdfReader(io.BytesIO(content))
        pages = [Page(i + 1, normalize_text(p.extract_text() or "")) for i, p in enumerate(reader.pages)]
    elif suffix in {".txt", ".md", ".markdown", ".csv", ".json"}:
        pages = [Page(1, normalize_text(_decode(content)))]
    elif suffix in {".html", ".htm"}:
        parser = _HTMLText()
        parser.feed(_decode(content))
        pages = [Page(1, normalize_text("".join(parser.parts)))]
    else:
        raise UnsupportedFileType(f"Unsupported file type: {suffix or '(none)'}")
    return [p for p in pages if p.text]

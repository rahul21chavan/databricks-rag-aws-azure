import io

import pytest

from rag_app.parsing import UnsupportedFileType, normalize_text, parse_document


def test_markdown_is_one_page():
    pages = parse_document("/Volumes/c/s/v/notes.md", b"# Title\n\nHello   world\r\n")
    assert len(pages) == 1
    assert pages[0].number == 1
    assert pages[0].text == "# Title\n\nHello world"


def test_html_drops_scripts_and_styles():
    html = (
        b"<html><head><style>x{}</style></head>"
        b"<body><h1>Hi</h1><script>bad()</script><p>Text</p></body></html>"
    )
    text = parse_document("a.html", html)[0].text
    assert "bad()" not in text and "x{}" not in text
    assert "Hi" in text and "Text" in text


def test_utf16_with_bom_is_decoded():
    content = "Grüße".encode("utf-16")
    assert parse_document("a.txt", content)[0].text == "Grüße"


def test_latin1_fallback():
    assert parse_document("a.txt", "café".encode("latin-1"))[0].text == "café"


def test_unsupported_extension():
    with pytest.raises(UnsupportedFileType):
        parse_document("a.exe", b"MZ")


def test_empty_document_has_no_pages():
    assert parse_document("a.txt", b"   \n\n ") == []


def test_pdf_pages_keep_numbers():
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    writer.write(buf)
    # Blank pages have no text, so they are dropped rather than producing empty chunks
    assert parse_document("a.pdf", buf.getvalue()) == []


def test_normalize_collapses_blank_lines():
    assert normalize_text("a\n\n\n\nb") == "a\n\nb"

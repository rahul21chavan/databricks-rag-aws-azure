from pathlib import Path

from rag_app.pipeline import CHUNK_FIELDS, parse_and_chunk, to_volume_path

SAMPLES = Path(__file__).resolve().parents[1] / "sample_docs"


def test_dbfs_prefix_is_removed():
    assert to_volume_path("dbfs:/Volumes/c/s/v/a.pdf") == "/Volumes/c/s/v/a.pdf"
    assert to_volume_path("/Volumes/c/s/v/a.pdf") == "/Volumes/c/s/v/a.pdf"


def test_sample_docs_chunk_cleanly():
    for path in SAMPLES.iterdir():
        out = parse_and_chunk(f"dbfs:/Volumes/c/s/raw_docs/{path.name}", path.read_bytes(), 600, 80)
        assert out["error"] is None, path.name
        assert out["chunks"], path.name
        for row in out["chunks"]:
            assert set(row) == {name for name, _ in CHUNK_FIELDS}
            assert row["doc_path"].startswith("/Volumes/")


def test_bad_pdf_is_quarantined_not_raised():
    out = parse_and_chunk("/Volumes/c/s/v/broken.pdf", b"%PDF-1.7 not really", 600, 80)
    assert out["chunks"] == []
    assert out["error"].startswith("parse failed")


def test_disallowed_extension_is_skipped():
    out = parse_and_chunk("/Volumes/c/s/v/image.png", b"\x89PNG", 600, 80, (".pdf",))
    assert out["chunks"] == [] and "skipped" in out["error"]

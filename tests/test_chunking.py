import pytest

from rag_app.chunking import chunk_id, chunk_pages, doc_title, split_text
from rag_app.parsing import Page

LONG = " ".join(f"Sentence number {i} talks about topic {i % 7}." for i in range(300))


def test_short_text_is_one_chunk():
    assert split_text("Just one line.", 100, 10) == ["Just one line."]


def test_chunks_respect_size():
    chunks = split_text(LONG, 500, 50)
    assert len(chunks) > 5
    assert all(len(c) <= 500 for c in chunks)


def test_no_text_is_lost():
    chunks = split_text(LONG, 400, 0)
    words = set(LONG.split())
    assert words == set(" ".join(chunks).split())


def test_overlap_repeats_context():
    chunks = split_text(LONG, 400, 120)
    # the start of each chunk should appear at the end of the previous one
    shared = [c2[:30] in c1 for c1, c2 in zip(chunks, chunks[1:], strict=False)]
    assert sum(shared) >= len(shared) * 0.8


def test_prefers_paragraph_breaks():
    text = ("A" * 300) + "\n\n" + ("B" * 300)
    assert split_text(text, 400, 0) == ["A" * 300, "B" * 300]


def test_very_long_token_is_hard_cut():
    chunks = split_text("x" * 1000, 300, 0)
    assert [len(c) for c in chunks] == [300, 300, 300, 100]


@pytest.mark.parametrize("size,overlap", [(0, 0), (100, 100), (100, -1)])
def test_invalid_sizes(size, overlap):
    with pytest.raises(ValueError):
        split_text("abc", size, overlap)


def test_chunk_ids_are_stable_and_unique():
    rows = chunk_pages("/Volumes/c/s/v/Leave_Policy-2026.pdf", [Page(1, LONG), Page(2, LONG)], 500, 50)
    again = chunk_pages("/Volumes/c/s/v/Leave_Policy-2026.pdf", [Page(1, LONG), Page(2, LONG)], 500, 50)
    assert [r["chunk_id"] for r in rows] == [r["chunk_id"] for r in again]
    assert len({r["chunk_id"] for r in rows}) == len(rows)
    assert {r["page"] for r in rows} == {1, 2}
    assert rows[0]["doc_title"] == "Leave Policy 2026"
    assert rows[0]["chunk_id"] == chunk_id("/Volumes/c/s/v/Leave_Policy-2026.pdf", 1, 0)


def test_doc_title():
    assert doc_title("/Volumes/a/b/c/hr_leave-policy.pdf") == "hr leave policy"

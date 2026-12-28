import pytest

from app.services.ingestion_service import chunk_text, chunk_with_hashes


def test_chunk_text_long_no_separators_yields_three_chunks_with_overlap() -> None:
    chunks = chunk_text("a" * 2500, chunk_size=1000, overlap=200)
    assert len(chunks) == 3
    assert all(len(c) <= 1000 for c in chunks)
    assert chunks[0][-200:] == chunks[1][:200]
    assert chunks[1][-200:] == chunks[2][:200]


def test_chunk_text_short_input_returns_one_chunk() -> None:
    assert chunk_text("hello world", chunk_size=1000, overlap=200) == ["hello world"]


def test_chunk_text_empty_input_returns_empty_list() -> None:
    assert chunk_text("", chunk_size=1000, overlap=200) == []
    assert chunk_text("   \n\n  ", chunk_size=1000, overlap=200) == []


def test_chunk_text_breaks_at_paragraph_separator() -> None:
    # Two paragraphs, each ~600 chars. With chunk_size=1000 the splitter should
    # cut at the \n\n rather than mid-word.
    para1 = "x" * 600
    para2 = "y" * 600
    text = f"{para1}\n\n{para2}"
    chunks = chunk_text(text, chunk_size=1000, overlap=100)
    assert chunks[0].rstrip().endswith("x")
    assert chunks[0].endswith("\n\n") or chunks[0].endswith("x")


def test_chunk_with_hashes_one_per_chunk_and_deterministic() -> None:
    text = "a" * 2500
    pairs = chunk_with_hashes(text, chunk_size=1000, overlap=200)
    assert len(pairs) == 3
    # One (content, hash) per chunk, hash format is correct
    for c, h in pairs:
        assert isinstance(c, str)
        assert h.startswith("sha256:") and len(h) == len("sha256:") + 64
    # Determinism: same input → same hashes
    pairs2 = chunk_with_hashes(text, chunk_size=1000, overlap=200)
    assert [h for _, h in pairs] == [h for _, h in pairs2]


def test_chunk_text_early_paragraph_break_does_not_flood_chunks() -> None:
    # A short paragraph before a long one used to advance the cursor by one
    # character at a time, producing hundreds of near-identical chunks.
    text = "Short heading.\n\n" + "word " * 1000
    chunks = chunk_text(text, chunk_size=1000, overlap=200)
    assert len(chunks) <= 8
    assert all(500 <= len(c) <= 1000 for c in chunks[:-1])


def test_chunk_text_covers_all_text_with_exact_overlap() -> None:
    text = "\n\n".join(f"Paragraph {i}. " + "abc " * (i * 13 % 90) for i in range(60)).strip()
    chunks = chunk_text(text, chunk_size=1000, overlap=200)
    assert chunks[0] + "".join(c[200:] for c in chunks[1:]) == text


def test_chunk_text_rejects_overlap_that_cannot_advance() -> None:
    with pytest.raises(ValueError):
        chunk_text("a" * 50, chunk_size=10, overlap=5)

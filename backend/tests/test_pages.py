"""PDF chunks carry the pages they were read from; nothing else gets a page."""

from types import SimpleNamespace

from app.services import parsing_service
from app.services.ingestion_service import chunk_pages, chunk_text
from app.services.parsing_service import extract_with_pages, page_range


def _parse_pdf(monkeypatch, pages: list[str]) -> tuple[str, list[int]]:
    reader = SimpleNamespace(
        is_encrypted=False,
        pages=[SimpleNamespace(extract_text=lambda text=text: text) for text in pages],
    )
    monkeypatch.setattr(parsing_service, "PdfReader", lambda _: reader)
    return extract_with_pages("a.pdf", b"")


def test_every_chunk_gets_its_true_pages(monkeypatch) -> None:
    # Each word names its page, so the expected range can be read from the text.
    source = [" ".join([f"page{n}"] * 40) for n in range(1, 8)]
    text, starts = _parse_pdf(monkeypatch, source)
    chunks = chunk_text(text, chunk_size=300, overlap=40)
    for chunk, columns in zip(
        chunks, chunk_pages(chunks, overlap=40, page_starts=starts), strict=True
    ):
        named = [int(w[4:]) for w in chunk.split() if w.startswith("page") and w[4:]]
        assert columns["page_end"] == max(named)
        assert columns["page_start"] in (min(named), min(named) - 1)
        if chunk.startswith("page"):
            assert columns["page_start"] == min(named)


def test_blank_first_page_does_not_shift_numbers(monkeypatch) -> None:
    text, starts = _parse_pdf(monkeypatch, ["", "Second page", "Third page"])
    assert "\f" not in text
    assert page_range(starts, 0, 6) == (2, 2)
    begin = text.index("Third")
    assert page_range(starts, begin, len(text)) == (3, 3)


def test_files_without_pages_have_none() -> None:
    text, starts = extract_with_pages("a.md", b"one\ftwo")
    assert "\f" in text and starts == []
    assert chunk_pages(["one"], overlap=0, page_starts=[]) == [
        {"page_start": None, "page_end": None}
    ]

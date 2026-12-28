from io import BytesIO

import pytest
from docx import Document
from pypdf import PdfReader, PdfWriter

from app.services import parsing_service
from app.services.parsing_service import extract_text


def _pdf(text: str) -> bytes:
    """A minimal one-page PDF."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R"
        b" /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (i, obj)
    xref = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n"
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % xref


def _encrypted(user_password: str) -> bytes:
    writer = PdfWriter(clone_from=PdfReader(BytesIO(_pdf("Late fee"))))
    writer.encrypt(user_password=user_password, owner_password="owner", algorithm="RC4-128")
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def test_plain_text_drops_byte_order_mark() -> None:
    assert extract_text("a/b/notes.TXT", b"\xef\xbb\xbfhello") == "hello"


def test_pdf_text_and_empty_password() -> None:
    assert "Late fee" in extract_text("a.pdf", _pdf("Late fee"))
    assert "Late fee" in extract_text("a.pdf", _encrypted(""))


@pytest.mark.parametrize(
    ("name", "data", "message"),
    [
        ("a.pdf", _encrypted("secret"), "password-protected"),
        ("a.pdf", _pdf(""), "OCR"),
        ("a.pdf", b"not a pdf", "damaged"),
        ("a.docx", b"not a docx", "damaged"),
        ("a.exe", b"x", "unsupported"),
    ],
)
def test_unreadable_files_give_a_clear_reason(name: str, data: bytes, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        extract_text(name, data)


def test_docx_keeps_headings_lists_and_tables_in_order() -> None:
    doc = Document()
    doc.add_heading("Billing", level=2)
    doc.add_paragraph("Pay monthly.")
    doc.add_paragraph("By card", style="List Bullet")
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text, table.rows[0].cells[1].text = "SMS", "$5"
    doc.add_paragraph("End.")
    out = BytesIO()
    doc.save(out)
    assert extract_text("a.docx", out.getvalue()) == (
        "## Billing\n\nPay monthly.\n\n- By card\n\nSMS | $5\n\nEnd."
    )


def test_docx_that_unpacks_too_large_is_rejected(monkeypatch) -> None:
    out = BytesIO()
    Document().save(out)
    monkeypatch.setattr(parsing_service, "_MAX_DOCX_UNPACKED_BYTES", 10)
    with pytest.raises(ValueError, match="too large"):
        extract_text("a.docx", out.getvalue())


def test_html_keeps_structure_and_drops_code() -> None:
    html = b"""<!doctype html><html><head><title>Plan</title><style>x{}</style></head>
    <body><!-- hidden --><h2>Fees</h2><p>Late
    fee is <b>$25</b>.<br>Due now</p><ul><li>One</li></ul>
    <table><tr><th>Item</th><th>Cost</th></tr><tr><td>SMS</td><td>$5</td></tr></table>
    <script>alert(1)</script></body></html>"""
    assert extract_text("a.html", html) == (
        "# Plan\n\n## Fees\n\nLate fee is $25.\nDue now\n\n- One\n\nItem | Cost\nSMS | $5"
    )


def test_characters_postgres_rejects_are_removed() -> None:
    assert extract_text("a.txt", b"a\x00b") == "ab"


def test_overlong_text_is_rejected(monkeypatch) -> None:
    monkeypatch.setattr(parsing_service, "_MAX_TEXT_CHARS", 3)
    with pytest.raises(ValueError, match="too long"):
        extract_text("a.txt", b"abcd")


def test_words_split_across_pdf_lines_are_rejoined() -> None:
    join = parsing_service._join_split_words
    assert join("see para-\ngraph (a)") == "see paragraph (a)"
    assert join("an opt-out list; to opt- \nout") == "an opt-out list; to opt-out"
    assert join("the do-not-call list; a do-not-\ncall request") == (
        "the do-not-call list; a do-not-call request"
    )
    assert join("pages 10-\n12") == "pages 10-\n12"

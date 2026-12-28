"""Turn an uploaded file into plain text for chunking.

ValueError messages are shown to the user as the reason a document failed.
"""

import logging
import re
import zipfile
from io import BytesIO
from pathlib import PurePosixPath

from bs4 import BeautifulSoup, NavigableString
from docx import Document as open_docx
from docx.table import Table
from pypdf import PdfReader

# pypdf logs a long warning for every unusual font, even when text reads fine.
logging.getLogger("pypdf").setLevel(logging.ERROR)

_MAX_PDF_PAGES = 500
_MAX_DOCX_UNPACKED_BYTES = 100 * 1024 * 1024
_MAX_TEXT_CHARS = 2_000_000

_HTML_DROP = ["script", "style", "noscript", "template", "svg", "head"]
_HTML_BLOCKS = [
    "address", "article", "aside", "blockquote", "dd", "div", "dl", "dt", "figure",
    "footer", "form", "header", "li", "main", "nav", "ol", "p", "pre", "section",
    "table", "ul",
]  # fmt: skip


def extract_text(filename: str, data: bytes) -> str:
    extension = PurePosixPath(filename).suffix.lower()
    parser = _PARSERS.get(extension)
    if parser is None:
        raise ValueError(f"unsupported file type {extension!r}")
    try:
        text = parser(data)
    except ValueError:
        raise
    except Exception as e:
        raise ValueError(f"could not read this {extension} file; it may be damaged") from e

    # Postgres rejects NUL and lone surrogates, which PDFs can contain.
    text = text.replace("\x00", "").encode("utf-8", "ignore").decode("utf-8").strip()
    if len(text) > _MAX_TEXT_CHARS:
        raise ValueError("document is too long; split it into smaller files")
    return text


def _plain(data: bytes) -> str:
    return data.decode("utf-8-sig", errors="replace")


def _pdf(data: bytes) -> str:
    reader = PdfReader(BytesIO(data))
    # Many PDFs are encrypted with an empty password and open normally.
    if reader.is_encrypted and not reader.decrypt(""):
        raise ValueError("this PDF is password-protected; remove the password first")
    if len(reader.pages) > _MAX_PDF_PAGES:
        raise ValueError(f"this PDF has more than {_MAX_PDF_PAGES} pages; split it first")
    text = "\n\n".join(page.extract_text() for page in reader.pages)
    if not text.strip():
        raise ValueError("no text found; scanned PDFs need text recognition (OCR) first")
    return _join_split_words(text)


def _join_split_words(text: str) -> str:
    """Rejoin words hyphenated at a line end: "para-\ngraph" -> "paragraph".

    A real hyphen can also fall at a line end ("opt-\nout"). If the document uses
    the hyphenated form elsewhere and never the joined one, the hyphen stays.
    """
    words = set(re.findall(r"[a-z]+(?:-[a-z]+)*", text.lower()))

    def join(match: re.Match[str]) -> str:
        left, right = match[1], match[2]
        joined, hyphenated = f"{left}{right}", f"{left}-{right}"
        keep = joined.lower() not in words and hyphenated.lower() in words
        return hyphenated if keep else joined

    return re.sub(r"([A-Za-z]+(?:-[A-Za-z]+)*)-[ \t]*\n[ \t]*([a-z]+(?:-[a-z]+)*)", join, text)


def _docx(data: bytes) -> str:
    with zipfile.ZipFile(BytesIO(data)) as archive:
        if sum(f.file_size for f in archive.infolist()) > _MAX_DOCX_UNPACKED_BYTES:
            raise ValueError("this Word file is too large when unpacked")

    blocks = []
    for item in open_docx(BytesIO(data)).iter_inner_content():
        if isinstance(item, Table):
            rows = [" | ".join(_squash(c.text) for c in row.cells) for row in item.rows]
            blocks.append("\n".join(rows))
        elif text := item.text.strip():
            style = (item.style.name or "") if item.style else ""
            if heading := re.fullmatch(r"Heading ([1-6])", style):
                text = f"{'#' * int(heading[1])} {text}"
            elif style == "Title":
                text = f"# {text}"
            elif style.startswith("List"):
                text = f"- {text}"
            blocks.append(text)
    return "\n\n".join(blocks)


def _html(data: bytes) -> str:
    soup = BeautifulSoup(data, "html.parser")
    title = _squash(soup.title.get_text()) if soup.title else ""
    for tag in soup(_HTML_DROP):
        tag.decompose()

    # Line breaks in the source mean nothing in HTML; only tags create new lines.
    # type() rather than isinstance: comments and doctypes are subclasses.
    for node in soup.find_all(string=True):
        if type(node) is NavigableString and not node.find_parent("pre"):
            node.replace_with(re.sub(r"\s+", " ", node))
    for tag in soup("br"):
        tag.replace_with("\n")
    for tag in soup(["td", "th"]):
        if tag.find_next_sibling(["td", "th"]):
            tag.append(" | ")
    for tag in soup("tr"):
        tag.append("\n")
    for tag in soup("li"):
        tag.insert(0, "- ")
    for tag in soup(["h1", "h2", "h3", "h4", "h5", "h6"]):
        tag.insert(0, f"\n\n{'#' * int(tag.name[1])} ")
        tag.append("\n\n")
    for tag in soup(_HTML_BLOCKS):
        tag.insert(0, "\n\n")
        tag.append("\n\n")

    lines = [line.strip() for line in soup.get_text().splitlines()]
    body = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    has_heading = body.startswith("# ")
    return f"# {title}\n\n{body}" if title and body and not has_heading else body


def _squash(text: str) -> str:
    return " ".join(text.split())


_PARSERS = {
    ".md": _plain,
    ".txt": _plain,
    ".pdf": _pdf,
    ".docx": _docx,
    ".html": _html,
    ".htm": _html,
}

"""PDF parsing with PyMuPDF plus text cleanup (whitespace, hyphenation, headers/footers)."""

import re
from collections import Counter
from pathlib import Path

import pymupdf

from app.core.logging import get_logger
from app.core.schemas import Page

logger = get_logger(__name__)

MIN_PAGES_FOR_HEADER_REMOVAL = 3
HEADER_FOOTER_LINES = 6
HEADER_FOOTER_THRESHOLD = 0.5

_INLINE_SPACE_RE = re.compile(r"[ \t ]+")
_BLANK_RUN_RE = re.compile(r"\n{3,}")
_HYPHEN_BREAK_RE = re.compile(r"(\w)-\n(\w)")
_DIGITS_RE = re.compile(r"\d+")


class PDFParseError(Exception):
    """Raised when a PDF file is missing or cannot be parsed."""


def normalize_whitespace(text: str) -> str:
    """Collapse runs of spaces/tabs/NBSP, strip line edges, and cap blank lines at one."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _INLINE_SPACE_RE.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    text = _BLANK_RUN_RE.sub("\n\n", text)
    return text.strip()


def join_hyphenated(text: str) -> str:
    """Join words split by an end-of-line hyphen when the next line starts lowercase.

    ``"adminis-\\ntração"`` becomes ``"administração"``; legitimate hyphens such as
    ``"pós-fixado"`` (no line break, or a break before an uppercase/digit) are kept.
    """

    def _join(match: re.Match[str]) -> str:
        before, after = match.group(1), match.group(2)
        if after.islower():
            return before + after
        return match.group(0)

    return _HYPHEN_BREAK_RE.sub(_join, text)


def _line_key(line: str) -> str:
    """Key used to compare header/footer candidates: digits collapsed to ``#``."""
    return _DIGITS_RE.sub("#", line.strip())


def _non_empty_lines(text: str) -> list[str]:
    return [line for line in text.split("\n") if line.strip()]


def _edge_indices(lines: list[str]) -> set[int]:
    """Indices of the header/footer candidate lines of one page.

    The window is the first and last ``HEADER_FOOTER_LINES`` lines, shrunk to a third of the
    page so short pages keep their body. Lines made only of digits (``#`` after
    normalization) are candidates only as the very first or last line: there they are page
    numbers, deeper inside the window they are usually table values.
    """
    n = len(lines)
    window = min(HEADER_FOOTER_LINES, max(1, n // 3))
    candidates = set(range(min(window, n))) | set(range(max(0, n - window), n))
    return {i for i in candidates if i in (0, n - 1) or _line_key(lines[i]) != "#"}


def remove_repeated_headers_footers(texts: list[str]) -> list[str]:
    """Drop lines repeated near the top/bottom (see ``_edge_indices``) of over 50% of pages.

    Digits are normalized so "Página 3 de 10" matches "Página 4 de 10". Does nothing for
    documents with fewer than 3 pages. Blank lines are kept, so paragraph breaks survive for
    the chunker; the edge window is still counted in non-empty lines.
    """
    if len(texts) < MIN_PAGES_FOR_HEADER_REMOVAL:
        return list(texts)

    all_lines = [t.split("\n") for t in texts]
    # For each page, the indices (into all its lines) of the header/footer candidates.
    all_edges: list[set[int]] = []
    for lines in all_lines:
        content = [i for i, line in enumerate(lines) if line.strip()]
        edges = _edge_indices([lines[i] for i in content])
        all_edges.append({content[j] for j in edges})

    counts: Counter[str] = Counter()
    for lines, edges in zip(all_lines, all_edges, strict=True):
        counts.update({_line_key(lines[i]) for i in edges})
    repeated = {k for k, n in counts.items() if n / len(texts) > HEADER_FOOTER_THRESHOLD}
    if not repeated:
        return list(texts)

    cleaned: list[str] = []
    for lines, edges in zip(all_lines, all_edges, strict=True):
        kept = [
            line for i, line in enumerate(lines) if not (i in edges and _line_key(line) in repeated)
        ]
        cleaned.append("\n".join(kept).strip("\n"))
    return cleaned


def clean_pages(raw_texts: list[str]) -> list[str]:
    """Run the full cleanup pipeline over per-page texts (same length and order)."""
    normalized = [normalize_whitespace(t) for t in raw_texts]
    without_headers = remove_repeated_headers_footers(normalized)
    return [normalize_whitespace(join_hyphenated(t)) for t in without_headers]


def parse_pdf(path: str | Path) -> list[Page]:
    """Extract and clean the text of each page of a PDF.

    Page numbers are 1-based and follow the original document; pages without text after
    cleanup are dropped (a warning lists them, as they may be scanned images).

    Raises:
        PDFParseError: if the file does not exist or is not a readable PDF.
    """
    pdf_path = Path(path)
    if not pdf_path.is_file():
        raise PDFParseError(f"PDF file not found: {pdf_path}")

    try:
        with pymupdf.open(pdf_path) as doc:
            if not doc.is_pdf:
                raise PDFParseError(f"Not a valid PDF file: {pdf_path}")
            raw_texts = [page.get_text("text") for page in doc]
    except PDFParseError:
        raise
    except Exception as exc:
        raise PDFParseError(f"Could not parse PDF {pdf_path}: {exc}") from exc

    cleaned = clean_pages(raw_texts)
    pages = [Page(page_number=i, text=t) for i, t in enumerate(cleaned, start=1) if t]
    empty = [i for i, t in enumerate(cleaned, start=1) if not t]
    if empty:
        logger.warning(
            "pdf_pages_without_text",
            path=str(pdf_path),
            pages=empty,
            hint="possibly a scanned PDF; OCR is out of scope",
        )
    return pages

"""Build small synthetic PDFs for tests."""

from pathlib import Path

import pymupdf


def make_pdf(path: Path, pages: list[list[str]]) -> Path:
    """Write a PDF with one page per list of lines (Helvetica 11pt)."""
    doc = pymupdf.open()
    for lines in pages:
        page = doc.new_page()
        y = 72.0
        for line in lines:
            page.insert_text((72, y), line, fontname="helv", fontsize=11)
            y += 16
    doc.save(path)
    doc.close()
    return path

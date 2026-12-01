"""Split extracted PDF pages into token-bounded chunks with overlap.

Chunks never cross page boundaries. Inside a page the text is split preferably at
paragraphs, then at sentences, and finally into token windows. Consecutive chunks of
the same page share about ``overlap`` tokens of context; the first chunk of a page
starts without any overlap.
"""

import re
from functools import lru_cache
from typing import NamedTuple, Protocol

import tiktoken

from app.core.schemas import Chunk, Page

_ENCODING_NAME = "cl100k_base"

# A sentence ends at ". ", "? " or "! " when the next word starts with an uppercase letter
# or the text ends. Numbers such as "0,80%" never match because they have no space after
# the punctuation.
_SENTENCE_BOUNDARY_RE = re.compile(r"(?<=[.?!])\s+(?=[A-ZÀ-ÖØ-Þ]|\Z)")

# Lowercased abbreviations whose trailing period does not end a sentence.
_ABBREVIATIONS = frozenset(
    {
        "sr",
        "sra",
        "srta",
        "dr",
        "dra",
        "prof",
        "profa",
        "art",
        "arts",
        "nº",
        "no",
        "nos",
        "ex",
        "cf",
        "vs",
        "pág",
        "pag",
        "fls",
        "ltda",
        "s.a",
        "aprox",
    }
)


class Tokenizer(Protocol):
    """Minimal tokenizer interface used by the chunker."""

    def encode(self, text: str) -> list[int]:
        """Return the token ids of ``text``."""

    def decode(self, tokens: list[int]) -> str:
        """Return the text represented by ``tokens``."""


class _TiktokenTokenizer:
    """Adapts a tiktoken encoding to the Tokenizer protocol."""

    def __init__(self, encoding: tiktoken.Encoding) -> None:
        self._encoding = encoding

    def encode(self, text: str) -> list[int]:
        # Strings such as "<|endoftext|>" found in PDF text must be counted as plain text.
        return self._encoding.encode(text, disallowed_special=())

    def decode(self, tokens: list[int]) -> str:
        return self._encoding.decode(tokens)


@lru_cache(maxsize=1)
def _default_tokenizer() -> Tokenizer:
    """Load the cl100k_base encoding once per process."""
    return _TiktokenTokenizer(tiktoken.get_encoding(_ENCODING_NAME))


class _Unit(NamedTuple):
    """Smallest piece packed into a chunk."""

    text: str
    # Separator placed before this unit when it continues a chunk.
    sep: str


def chunk_pages(
    doc_id: str,
    pages: list[Page],
    max_tokens: int = 500,
    overlap: int = 80,
    tokenizer: Tokenizer | None = None,
) -> list[Chunk]:
    """Split the pages of a document into chunks of at most ``max_tokens`` tokens.

    Args:
        doc_id: Identifier of the document, used in ``chunk_id``.
        pages: Pages in document order; pages with blank text produce no chunks.
        max_tokens: Upper bound on the token count of every chunk.
        overlap: Approximate number of tokens each chunk (except the first of a page)
            repeats from the end of the previous chunk of the same page.
        tokenizer: Tokenizer used for counting; defaults to tiktoken ``cl100k_base``.

    Returns:
        Chunks with sequential ``chunk_index`` across the whole document and
        deterministic ids ``{doc_id}:{page_number}:{chunk_index}``.

    Raises:
        ValueError: If ``max_tokens`` is below 1 or ``overlap`` is not in
            ``[0, max_tokens)``.
    """
    if max_tokens < 1:
        raise ValueError("max_tokens must be at least 1")
    if not 0 <= overlap < max_tokens:
        raise ValueError("overlap must satisfy 0 <= overlap < max_tokens")
    tok = tokenizer if tokenizer is not None else _default_tokenizer()

    chunks: list[Chunk] = []
    for page in pages:
        for text in _chunk_page(page.text, max_tokens, overlap, tok):
            index = len(chunks)
            chunks.append(
                Chunk(
                    chunk_id=f"{doc_id}:{page.page_number}:{index}",
                    doc_id=doc_id,
                    page_number=page.page_number,
                    chunk_index=index,
                    text=text,
                    token_count=_count(tok, text),
                )
            )
    return chunks


def _chunk_page(text: str, max_tokens: int, overlap: int, tok: Tokenizer) -> list[str]:
    """Pack the units of one page into chunk texts, adding overlap between them."""
    units = _split_units(text, max_tokens, overlap, tok)
    if not units:
        return []

    chunks: list[str] = []
    current = units[0].text
    for unit in units[1:]:
        candidate = current + unit.sep + unit.text
        if _count(tok, candidate) <= max_tokens:
            current = candidate
        else:
            chunks.append(current)
            current = _start_chunk(current, unit, max_tokens, overlap, tok)
    chunks.append(current)

    return [chunk.strip() for chunk in chunks if chunk.strip()]


def _start_chunk(previous: str, unit: _Unit, max_tokens: int, overlap: int, tok: Tokenizer) -> str:
    """Begin a new chunk with the longest tail of ``previous`` that still fits."""
    if overlap:
        tokens = tok.encode(previous)
        for size in range(min(overlap, len(tokens)), 0, -1):
            tail = tok.decode(tokens[-size:]).strip()
            if not tail:
                continue
            candidate = tail + unit.sep + unit.text
            if _count(tok, candidate) <= max_tokens:
                return candidate
    return unit.text


def _split_units(text: str, max_tokens: int, overlap: int, tok: Tokenizer) -> list[_Unit]:
    """Break page text into units that each fit within ``max_tokens`` on their own.

    Paragraphs are used when they fit; oversized paragraphs are split into sentences and
    oversized sentences into token windows of ``max_tokens - overlap`` tokens, so that a
    chunk built from a window still has room for the overlap prefix.
    """
    window = max_tokens - overlap
    units: list[_Unit] = []
    for paragraph in text.split("\n\n"):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        if _count(tok, paragraph) <= max_tokens:
            units.append(_Unit(paragraph, "\n\n"))
            continue

        for position, sentence in enumerate(_split_sentences(paragraph)):
            sentence_sep = "\n\n" if position == 0 else " "
            if _count(tok, sentence) <= max_tokens:
                units.append(_Unit(sentence, sentence_sep))
                continue
            pieces = _split_by_tokens(sentence, window, max_tokens, tok)
            # Only the first window starts after a separator; the others continue it.
            units.append(_Unit(pieces[0].strip(), sentence_sep))
            units.extend(_Unit(piece, "") for piece in pieces[1:])
    return units


def _split_sentences(paragraph: str) -> list[str]:
    """Split a paragraph into sentences, keeping abbreviations and decimals intact."""
    sentences: list[str] = []
    start = 0
    for match in _SENTENCE_BOUNDARY_RE.finditer(paragraph):
        segment = paragraph[start : match.start()]
        if _ends_with_abbreviation(segment):
            continue
        sentences.append(segment.strip())
        start = match.end()
    sentences.append(paragraph[start:].strip())
    return [sentence for sentence in sentences if sentence]


def _ends_with_abbreviation(segment: str) -> bool:
    words = segment.split()
    return bool(words) and words[-1].rstrip(".?!").lower() in _ABBREVIATIONS


def _split_by_tokens(text: str, window: int, max_tokens: int, tok: Tokenizer) -> list[str]:
    """Cut text into consecutive token windows, each counting at most ``max_tokens``.

    Pieces are returned raw (no stripping) so that concatenating consecutive pieces
    reproduces the original token sequence exactly.
    """
    tokens = tok.encode(text)
    pieces: list[str] = []
    start = 0
    while start < len(tokens):
        end = min(start + window, len(tokens))
        piece = tok.decode(tokens[start:end])
        # Re-encoding decoded text can occasionally yield more tokens; shrink if so.
        while end - start > 1 and _count(tok, piece) > max_tokens:
            end -= 1
            piece = tok.decode(tokens[start:end])
        pieces.append(piece)
        start = end
    return pieces


def _count(tok: Tokenizer, text: str) -> int:
    return len(tok.encode(text))

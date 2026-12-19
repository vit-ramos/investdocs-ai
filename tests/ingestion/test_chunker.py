import pytest
import tiktoken

from app.core.schemas import Chunk, Page
from app.ingestion.chunker import _split_sentences, chunk_pages


class WordTokenizer:
    """One token per word. Tokens carry a leading space, like BPE tokens do."""

    def __init__(self) -> None:
        self._ids: dict[str, int] = {}
        self._pieces: list[str] = []

    def encode(self, text: str) -> list[int]:
        ids = []
        for word in text.split():
            piece = " " + word
            if piece not in self._ids:
                self._ids[piece] = len(self._pieces)
                self._pieces.append(piece)
            ids.append(self._ids[piece])
        return ids

    def decode(self, tokens: list[int]) -> str:
        return "".join(self._pieces[token] for token in tokens)


def _words(prefix: str, count: int) -> str:
    return " ".join(f"{prefix}{i}" for i in range(1, count + 1))


def _page(number: int, text: str) -> Page:
    return Page(page_number=number, text=text)


def test_invalid_parameters_raise_value_error():
    tok = WordTokenizer()
    with pytest.raises(ValueError):
        chunk_pages("d", [_page(1, "a b")], max_tokens=10, overlap=10, tokenizer=tok)
    with pytest.raises(ValueError):
        chunk_pages("d", [_page(1, "a b")], max_tokens=10, overlap=-1, tokenizer=tok)
    with pytest.raises(ValueError):
        chunk_pages("d", [_page(1, "a b")], max_tokens=0, overlap=0, tokenizer=tok)


def test_paragraphs_are_packed_up_to_max_tokens():
    tok = WordTokenizer()
    text = "a1 a2\n\nb1 b2\n\nc1 c2 c3"

    chunks = chunk_pages("d", [_page(1, text)], max_tokens=4, overlap=0, tokenizer=tok)

    assert [c.text for c in chunks] == ["a1 a2\n\nb1 b2", "c1 c2 c3"]


def test_oversized_paragraph_splits_on_sentences_keeping_them_whole():
    tok = WordTokenizer()
    text = "Uma frase curta aqui. Esta segunda frase tem seis palavras. Terceira."

    chunks = chunk_pages("d", [_page(1, text)], max_tokens=6, overlap=0, tokenizer=tok)

    assert [c.text for c in chunks] == [
        "Uma frase curta aqui.",
        "Esta segunda frase tem seis palavras.",
        "Terceira.",
    ]


def test_oversized_sentence_splits_by_token_windows():
    tok = WordTokenizer()
    text = _words("w", 10)

    chunks = chunk_pages("d", [_page(1, text)], max_tokens=4, overlap=0, tokenizer=tok)

    assert [c.text for c in chunks] == ["w1 w2 w3 w4", "w5 w6 w7 w8", "w9 w10"]


def test_overlap_repeats_tail_of_previous_chunk_in_same_page():
    tok = WordTokenizer()
    text = _words("w", 12)

    chunks = chunk_pages("d", [_page(1, text)], max_tokens=5, overlap=2, tokenizer=tok)

    assert [c.text for c in chunks] == [
        "w1 w2 w3",
        "w2 w3 w4 w5 w6",
        "w5 w6 w7 w8 w9",
        "w8 w9 w10 w11 w12",
    ]
    assert all(c.token_count <= 5 for c in chunks)


def test_no_overlap_between_pages_and_first_chunk_has_none():
    tok = WordTokenizer()
    pages = [_page(1, _words("a", 12)), _page(2, _words("b", 12))]

    chunks = chunk_pages("d", pages, max_tokens=5, overlap=2, tokenizer=tok)
    page_two = [c for c in chunks if c.page_number == 2]

    assert page_two[0].text.startswith("b1 b2 b3")
    assert all(not word.startswith("a") for c in page_two for word in c.text.split())


def test_page_numbers_and_sequential_indexes_are_preserved():
    tok = WordTokenizer()
    pages = [_page(3, _words("x", 6)), _page(7, _words("y", 6))]

    chunks = chunk_pages("doc", pages, max_tokens=4, overlap=0, tokenizer=tok)

    assert [c.page_number for c in chunks] == [3, 3, 7, 7]
    assert [c.chunk_index for c in chunks] == [0, 1, 2, 3]
    assert [c.chunk_id for c in chunks] == ["doc:3:0", "doc:3:1", "doc:7:2", "doc:7:3"]
    assert all(c.doc_id == "doc" for c in chunks)


def test_blank_pages_produce_no_chunks():
    tok = WordTokenizer()
    pages = [_page(1, ""), _page(2, "   \n\n  \n"), _page(3, "alpha beta")]

    chunks = chunk_pages("d", pages, max_tokens=4, overlap=0, tokenizer=tok)

    assert [c.page_number for c in chunks] == [3]
    assert chunks[0].chunk_index == 0


def test_token_count_matches_final_text():
    tok = WordTokenizer()

    chunks = chunk_pages("d", [_page(1, _words("t", 9))], max_tokens=4, overlap=1, tokenizer=tok)

    assert [c.token_count for c in chunks] == [len(tok.encode(c.text)) for c in chunks]


def test_sentence_split_ignores_abbreviations_and_decimals():
    assert _split_sentences("Sr. Silva assinou. Ele recebeu.") == [
        "Sr. Silva assinou.",
        "Ele recebeu.",
    ]
    assert _split_sentences("A taxa é 0,80% ao mês. Fim.") == [
        "A taxa é 0,80% ao mês.",
        "Fim.",
    ]


def test_default_tokenizer_is_loaded_once():
    from app.ingestion.chunker import _default_tokenizer

    assert _default_tokenizer() is _default_tokenizer()


def _long_pages() -> list[Page]:
    paragraphs = []
    for index in range(40):
        sentences = [
            f"Frase {index} do documento com o termo n{sub} em destaque." for sub in range(6)
        ]
        paragraphs.append(" ".join(sentences))
    # A paragraph longer than the limit, split by sentences.
    giant_paragraph = " ".join(f"Termo {i} aparece aqui." for i in range(300))
    # A single sentence longer than the limit, split by token windows.
    giant_sentence = " ".join(f"palavra{i}" for i in range(1200))
    page_one = "\n\n".join(paragraphs + [giant_paragraph])
    page_two = "\n\n".join(paragraphs[:10] + [giant_sentence])
    return [_page(1, page_one), _page(2, page_two)]


def test_real_tokenizer_respects_limits_and_overlap():
    enc = tiktoken.get_encoding("cl100k_base")
    pages = _long_pages()

    chunks = chunk_pages("doc", pages, max_tokens=500, overlap=80)

    assert len(chunks) > 10
    for chunk in chunks:
        assert chunk.token_count <= 500
        assert chunk.token_count == len(enc.encode(chunk.text))

    for previous, current in zip(chunks, chunks[1:], strict=False):
        if previous.page_number != current.page_number:
            continue
        prev_tokens = enc.encode(previous.text)
        tails = [enc.decode(prev_tokens[-k:]).strip() for k in range(1, 81)]
        assert any(tail and current.text.startswith(tail) for tail in tails), (
            previous.chunk_id,
            current.chunk_id,
        )


def test_real_tokenizer_ids_are_deterministic_across_runs():
    pages = _long_pages()

    first = chunk_pages("doc", pages, max_tokens=500, overlap=80)
    second = chunk_pages("doc", pages, max_tokens=500, overlap=80)

    assert first == second
    assert all(isinstance(c, Chunk) for c in first)
    assert [c.chunk_id for c in first] == [f"doc:{c.page_number}:{c.chunk_index}" for c in first]

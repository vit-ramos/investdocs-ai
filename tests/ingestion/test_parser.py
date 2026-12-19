from pathlib import Path

import pytest

from app.ingestion.parser import (
    PDFParseError,
    clean_pages,
    join_hyphenated,
    normalize_whitespace,
    parse_pdf,
    remove_repeated_headers_footers,
)
from tests.ingestion.pdf_factory import make_pdf

HEADER = "Fundo Exemplo - Regulamento"


@pytest.fixture
def sample_pdf(tmp_path: Path) -> Path:
    bodies = [
        ["A taxa de adminis-", "tração é de 2% ao ano."],
        [],  # only header/footer remain -> page dropped
        ["O fundo investe em ativos pós-fixado", "e títulos públicos."],
        ["Ação, não, coração: acentuação preservada."],
    ]
    pages = [[HEADER, *body, f"Página {i} de 4"] for i, body in enumerate(bodies, start=1)]
    return make_pdf(tmp_path / "sample.pdf", pages)


def test_parse_pdf_end_to_end(sample_pdf: Path) -> None:
    pages = parse_pdf(sample_pdf)
    assert [p.page_number for p in pages] == [1, 3, 4]
    assert "administração" in pages[0].text
    assert "pós-fixado" in pages[1].text
    assert "Ação, não, coração: acentuação preservada." in pages[2].text
    for p in pages:
        assert HEADER not in p.text
        assert "Página" not in p.text


def test_parse_pdf_logs_empty_pages(sample_pdf: Path, capsys: pytest.CaptureFixture[str]) -> None:
    parse_pdf(sample_pdf)
    out = capsys.readouterr().out
    assert "pdf_pages_without_text" in out


def test_parse_pdf_blank_page_keeps_numbering(tmp_path: Path) -> None:
    pdf = make_pdf(tmp_path / "b.pdf", [["Texto da primeira página."], [], ["Terceira."]])
    pages = parse_pdf(pdf)
    assert [p.page_number for p in pages] == [1, 3]


def test_parse_pdf_missing_file(tmp_path: Path) -> None:
    with pytest.raises(PDFParseError, match="not found"):
        parse_pdf(tmp_path / "nope.pdf")


def test_parse_pdf_invalid_file(tmp_path: Path) -> None:
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"this is not a pdf")
    with pytest.raises(PDFParseError):
        parse_pdf(bad)


def test_normalize_whitespace() -> None:
    raw = "a  b\t\tc d   \n\n\n\n  e  \r\nf"
    assert normalize_whitespace(raw) == "a b c d\n\ne\nf"


def test_join_hyphenated() -> None:
    assert join_hyphenated("adminis-\ntração") == "administração"
    assert join_hyphenated("pós-fixado") == "pós-fixado"
    assert join_hyphenated("item-\nDois") == "item-\nDois"
    assert join_hyphenated("faixa 1-\n2") == "faixa 1-\n2"


def test_remove_headers_footers_with_digit_normalization() -> None:
    bodies = ["um\ndois\ntres", "quatro\ncinco\nseis", "sete\noito\nnove"]
    texts = [f"Cabeçalho\n{b}\nPágina {i} de 3" for i, b in enumerate(bodies, start=1)]
    expected = bodies
    assert remove_repeated_headers_footers(texts) == expected


def test_remove_headers_footers_needs_three_pages() -> None:
    texts = ["Cabeçalho\ncorpo 1", "Cabeçalho\ncorpo 2"]
    assert remove_repeated_headers_footers(texts) == texts


def test_remove_headers_footers_requires_majority() -> None:
    texts = ["Topo\nA", "Topo\nB", "C", "D"]  # 2 of 4 pages = 50%, not "more than"
    assert remove_repeated_headers_footers(texts) == texts


def test_middle_lines_are_not_removed() -> None:
    texts = [f"a{i}\nb{i}\nrepetida\nc{i}\nd{i}" for i in "xyz"]
    assert remove_repeated_headers_footers(texts) == texts


def test_multi_line_header_block_is_removed() -> None:
    header = "FUNDO XPTO\nCNPJ 00.000.000/0001-00\nRegulamento\nEm vigor desde 2025"
    words = "alfa beta gama delta épsilon zeta eta teta iota capa lambda mi".split()
    bodies = [[f"{w} {'x' * p}" for w in words] for p in range(1, 5)]
    texts = [header + "\n" + "\n".join(b) + f"\n{p} de 4" for p, b in enumerate(bodies, 1)]
    assert remove_repeated_headers_footers(texts) == ["\n".join(b) for b in bodies]


def test_header_removal_keeps_paragraph_breaks() -> None:
    # The chunker splits on blank lines, so removing a header must not erase them.
    body = "Título {p}\n\nparágrafo um {p}\n\nparágrafo dois {p}"
    texts = ["Corporativo | Externo\n\n" + body.format(p=p) for p in "abc"]
    out = remove_repeated_headers_footers(texts)
    assert out == [body.format(p=p) for p in "abc"]


def test_clean_pages_keeps_paragraph_breaks_with_header() -> None:
    raw = [f" \nCorporativo | Externo\nSeção {p}\n \nTexto da seção {p}.\n" for p in "abc"]
    assert clean_pages(raw) == [f"Seção {p}\n\nTexto da seção {p}." for p in "abc"]


def test_number_only_lines_inside_window_are_kept() -> None:
    # Table values near the bottom of the page must survive; the page number (last line) goes.
    texts = [f"Título {p}\ncorpo\nmais\ntexto\naqui\n100\n200\n{p}" for p in range(1, 5)]
    out = remove_repeated_headers_footers(texts)
    assert all(t.endswith("\n100\n200") for t in out)

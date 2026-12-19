import pytest
from pydantic import ValidationError

from app.core.schemas import (
    AskRequest,
    AskResponse,
    Chunk,
    Citation,
    DocType,
    DocumentMeta,
    GoldenItem,
    Page,
    RetrievedChunk,
    SourceRef,
)

SHA = "a" * 64

REQUEST_JSON = (
    '{ "question": "Qual a taxa de administração do fundo X?", "fund_ids": ["opcional"] }'
)
RESPONSE_JSON = """
{
  "answer": "A taxa de administração é 0,80% a.a.",
  "citations": [{"doc": "regulamento_fundo_x.pdf", "page": 12, "snippet": "..."}],
  "refused": false,
  "trace_id": "langfuse-trace-id"
}
"""


def meta(**kw):
    base = {
        "doc_id": "d1",
        "fund_id": "f1",
        "fund_name": "Fundo X",
        "doc_type": "regulamento",
        "source_url": "https://example.com/a.pdf",
        "filename": "a.pdf",
        "sha256": SHA,
    }
    return DocumentMeta(**{**base, **kw})


def chunk(**kw):
    base = {
        "chunk_id": "c1",
        "doc_id": "d1",
        "page_number": 1,
        "chunk_index": 0,
        "text": "x",
        "token_count": 1,
    }
    return Chunk(**{**base, **kw})


def test_spec_request_example():
    req = AskRequest.model_validate_json(REQUEST_JSON)
    assert req.fund_ids == ["opcional"]


def test_spec_response_example():
    resp = AskResponse.model_validate_json(RESPONSE_JSON)
    assert resp.citations[0] == Citation(doc="regulamento_fundo_x.pdf", page=12, snippet="...")
    assert resp.refused is False
    assert resp.trace_id == "langfuse-trace-id"


def test_response_defaults():
    resp = AskResponse(answer="x")
    assert resp.citations == []
    assert resp.refused is False
    assert resp.trace_id is None


@pytest.mark.parametrize(
    ("question", "ok"),
    [("", False), ("   ", False), ("a" * 1000, True), ("a" * 1001, False), ("  oi  ", True)],
)
def test_question_limits(question, ok):
    if ok:
        assert AskRequest(question=question).question == question.strip()
    else:
        with pytest.raises(ValidationError):
            AskRequest(question=question)


def test_ask_request_forbids_extra_and_defaults():
    assert AskRequest(question="q").fund_ids is None
    with pytest.raises(ValidationError):
        AskRequest.model_validate({"question": "q", "other": 1})


@pytest.mark.parametrize("n", [0, -1])
def test_page_number_must_be_positive(n):
    with pytest.raises(ValidationError):
        Page(page_number=n, text="x")
    with pytest.raises(ValidationError):
        Citation(doc="a", page=n, snippet="s")
    with pytest.raises(ValidationError):
        chunk(page_number=n)


def test_chunk_limits():
    with pytest.raises(ValidationError):
        chunk(text="")
    with pytest.raises(ValidationError):
        chunk(chunk_index=-1)
    with pytest.raises(ValidationError):
        chunk(token_count=-1)
    assert chunk(chunk_index=0, token_count=0).token_count == 0


def test_chunk_is_frozen():
    with pytest.raises(ValidationError):
        chunk().text = "y"


@pytest.mark.parametrize("sha", ["a" * 63, "a" * 65, "A" * 64, "g" * 64, ""])
def test_sha256_invalid(sha):
    with pytest.raises(ValidationError):
        meta(sha256=sha)


def test_document_meta_ok_and_roundtrip():
    m = meta(reference_date="2024-05-31", doc_type=DocType.lamina)
    assert m.reference_date.isoformat() == "2024-05-31"
    assert DocumentMeta.model_validate_json(m.model_dump_json()) == m
    assert meta().reference_date is None


def test_source_url_must_be_http():
    with pytest.raises(ValidationError):
        meta(source_url="ftp://x/y.pdf")
    with pytest.raises(ValidationError):
        meta(source_url="not a url")


def test_invalid_doc_type():
    with pytest.raises(ValidationError):
        meta(doc_type="outro_tipo")


def test_retrieved_chunk_from_chunk():
    c = chunk()
    extra = {"score": 0.5, "filename": "a.pdf", "fund_id": "f1"}
    rc = RetrievedChunk(**c.model_dump(), retriever="hybrid", **extra)
    assert isinstance(rc, Chunk)
    assert rc.chunk_id == c.chunk_id
    assert RetrievedChunk.model_validate_json(rc.model_dump_json()) == rc
    with pytest.raises(ValidationError):
        RetrievedChunk(**c.model_dump(), retriever="x", **extra)


def test_golden_factual_requires_doc_and_pages():
    ok = GoldenItem(
        id="1", question="q", expected_answer="a", fund_id="f", doc="a.pdf", pages=[3], kind="calc"
    )
    assert ok.pages == [3]
    assert ok.sources == [SourceRef(doc="a.pdf", pages=[3])]
    with pytest.raises(ValidationError):
        GoldenItem(id="1", question="q", expected_answer="a", doc="a.pdf", kind="factual")
    with pytest.raises(ValidationError):
        GoldenItem(id="1", question="q", expected_answer="a", pages=[1], kind="comparison")


def test_golden_adversarial_without_source():
    g = GoldenItem(id="9", question="q", expected_answer="n/a", kind="adversarial")
    assert g.doc is None
    assert g.fund_id is None
    assert g.pages == []
    assert g.sources == []
    with pytest.raises(ValidationError):
        GoldenItem(id="9", question="q", expected_answer="a", pages=[0], kind="adversarial")


def test_golden_accepts_multiple_sources_and_consistent_legacy_fields():
    sources = [SourceRef(doc="a.pdf", pages=[1, 2]), SourceRef(doc="b.pdf", pages=[3])]
    fields = dict(id="1", question="q", expected_answer="a", kind="comparison", sources=sources)
    item = GoldenItem.model_validate(fields)
    assert item.sources == sources
    assert GoldenItem.model_validate_json(item.model_dump_json()) == item
    item = GoldenItem.model_validate({**fields, "doc": "a.pdf", "pages": [2, 1]})
    assert item.sources == sources
    with pytest.raises(ValidationError, match="must match the first source"):
        GoldenItem.model_validate({**fields, "doc": "b.pdf", "pages": [3]})
    with pytest.raises(ValidationError, match="must match the first source"):
        GoldenItem.model_validate({**fields, "doc": "a.pdf", "pages": [1]})
    with pytest.raises(ValidationError):
        GoldenItem.model_validate({**fields, "sources": [{"doc": "a.pdf", "pages": []}]})


def test_json_roundtrips():
    resp = AskResponse.model_validate_json(RESPONSE_JSON)
    assert AskResponse.model_validate_json(resp.model_dump_json()) == resp
    g = GoldenItem(id="1", question="q", expected_answer="a", doc="d", pages=[1], kind="factual")
    assert GoldenItem.model_validate_json(g.model_dump_json()) == g

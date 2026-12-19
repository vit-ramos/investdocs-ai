from app.agent.base import Answerer
from app.agent.prompts import REFUSAL_MESSAGE
from app.agent.simple_rag import RAGAnswer, SimpleRAG, build_citations, make_snippet
from app.core.fakes import FakeLLMClient
from app.core.schemas import RetrievedChunk


def chunk(cid: str, text: str = "A taxa de administração é de 0,5% a.a.", page: int = 2):
    return RetrievedChunk(
        chunk_id=cid,
        doc_id="doc",
        page_number=page,
        chunk_index=0,
        text=text,
        token_count=10,
        score=0.9,
        retriever="hybrid",
        filename="fundo_lamina.pdf",
        fund_id="fundo",
    )


class FakeRetriever:
    def __init__(self, chunks):
        self.chunks = chunks
        self.calls = []

    async def search(self, query, k, fund_ids=None):
        self.calls.append((query, k, fund_ids))
        return self.chunks[:k]


async def test_answer_with_citations_from_real_chunks():
    chunks = [chunk("c1"), chunk("c2", "Outro trecho.", page=5)]
    llm = FakeLLMClient([RAGAnswer(answer="É 0,5% ao ano.", cited_chunk_ids=["c1"])])
    rag = SimpleRAG(FakeRetriever(chunks), llm, k=8)

    resp = await rag.answer("Qual a taxa de administração?", ["fundo"])

    assert not resp.refused
    assert resp.answer == "É 0,5% ao ano."
    assert [(c.doc, c.page) for c in resp.citations] == [("fundo_lamina.pdf", 2)]
    assert resp.citations[0].snippet == chunks[0].text
    messages = llm.calls[0]["messages"]
    assert "id: c1" in messages[1].content and "página: 5" in messages[1].content
    assert llm.calls[0]["response_model"] is RAGAnswer


async def test_passes_k_and_fund_filter():
    retriever = FakeRetriever([chunk("c1")])
    llm = FakeLLMClient([RAGAnswer(answer="x", cited_chunk_ids=["c1"])])
    await SimpleRAG(retriever, llm, k=3).answer("q", ["a", "b"])
    assert retriever.calls == [("q", 3, ["a", "b"])]


async def test_no_chunks_refuses_without_calling_llm():
    llm = FakeLLMClient([])
    resp = await SimpleRAG(FakeRetriever([]), llm).answer("q")
    assert resp.refused and resp.answer == REFUSAL_MESSAGE and resp.citations == []
    assert llm.calls == []


async def test_llm_refusal_is_standardized():
    llm = FakeLLMClient([RAGAnswer(answer="não sei", cited_chunk_ids=["c1"], refused=True)])
    resp = await SimpleRAG(FakeRetriever([chunk("c1")]), llm).answer("q")
    assert resp.refused and resp.answer == REFUSAL_MESSAGE and resp.citations == []


async def test_invented_citation_ids_become_refusal():
    llm = FakeLLMClient([RAGAnswer(answer="Resposta.", cited_chunk_ids=["inventado"])])
    resp = await SimpleRAG(FakeRetriever([chunk("c1")]), llm).answer("q")
    assert resp.refused


async def test_unparsed_output_refuses():
    llm = FakeLLMClient(["texto livre sem estrutura"])
    resp = await SimpleRAG(FakeRetriever([chunk("c1")]), llm).answer("q")
    assert resp.refused


def test_build_citations_dedupes_and_drops_unknown():
    chunks = [chunk("c1"), chunk("c2", page=7)]
    cits = build_citations(["c2", "x", "c2", "c1"], chunks)
    assert [c.page for c in cits] == [7, 2]


def test_make_snippet_cuts_on_word_boundary():
    text = "palavra " * 100
    snip = make_snippet(text, limit=30)
    assert snip.endswith("…") and len(snip) <= 31 and "  " not in snip
    assert make_snippet("curto\n texto") == "curto texto"


def test_simple_rag_is_an_answerer():
    assert isinstance(SimpleRAG(FakeRetriever([]), FakeLLMClient([])), Answerer)

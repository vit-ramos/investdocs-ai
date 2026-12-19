import pytest

from app.agent.graph import GraphAgent
from app.agent.simple_rag import SimpleRAG
from app.api.deps import Container
from app.core.config import Settings
from app.core.fakes import FakeLLMClient


class FakeRetriever:
    async def search(self, query, k, fund_ids=None):
        return []


def container(**settings) -> Container:
    return Container(
        settings=Settings(**settings),
        engine=None,  # type: ignore[arg-type]
        session_factory=None,  # type: ignore[arg-type]
        _llm=FakeLLMClient([]),
        _retriever=FakeRetriever(),
    )


@pytest.mark.parametrize(("mode", "expected"), [("graph", GraphAgent), ("simple", SimpleRAG)])
def test_agent_mode_selects_answerer(mode, expected):
    answerer = container(agent_mode=mode).answerer().inner
    assert type(answerer) is expected


def test_default_agent_mode_is_graph(monkeypatch):
    monkeypatch.delenv("AGENT_MODE", raising=False)
    c = Container(
        settings=Settings(_env_file=None),
        engine=None,  # type: ignore[arg-type]
        session_factory=None,  # type: ignore[arg-type]
        _llm=FakeLLMClient([]),
        _retriever=FakeRetriever(),
    )
    assert isinstance(c.answerer().inner, GraphAgent)


def test_graph_agent_uses_configured_max_steps():
    answerer = container(agent_mode="graph", agent_max_steps=2).answerer().inner
    assert isinstance(answerer, GraphAgent)
    assert answerer._max_steps == 2

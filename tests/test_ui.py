"""Tests for the pure helpers in app.ui (no Gradio, no network)."""

import httpx

from app import ui


def _client(handler) -> httpx.Client:
    return httpx.Client(base_url="http://api", transport=httpx.MockTransport(handler))


def test_fetch_funds_ok():
    c = _client(lambda r: httpx.Response(200, json=[{"fund_id": "a", "fund_name": "Fundo A"}]))
    assert ui.fetch_funds(c) == ([("Fundo A", "a")], None)


def test_fetch_funds_api_down():
    def handler(request):
        raise httpx.ConnectError("down")

    choices, warning = ui.fetch_funds(_client(handler))
    assert choices == []
    assert warning and "indisponível" in warning


def test_fetch_funds_error_response():
    err = {"error": {"code": "x", "message": "falhou", "request_id": "r1"}}
    choices, warning = ui.fetch_funds(_client(lambda r: httpx.Response(500, json=err)))
    assert choices == [] and "falhou" in warning


def test_ask_sends_payload():
    seen = {}

    def handler(request):
        seen["body"] = request.read().replace(b" ", b"")
        return httpx.Response(200, json={"answer": "ok", "citations": [], "refused": False})

    resp, err = ui.ask(_client(handler), "  Qual a taxa?  ", ["a"])
    assert err is None and resp["answer"] == "ok"
    assert b'"question":"Qualataxa?"' in seen["body"]
    assert b'"fund_ids":["a"]' in seen["body"]


def test_ask_empty_fund_ids_become_null():
    seen = {}

    def handler(request):
        seen["body"] = request.read()
        return httpx.Response(200, json={"answer": "ok"})

    ui.ask(_client(handler), "q", [])
    assert b"null" in seen["body"]


def test_ask_empty_question():
    resp, err = ui.ask(_client(lambda r: httpx.Response(200, json={})), "   ", None)
    assert resp is None and err


def test_ask_api_error_shows_message():
    body = {"error": {"code": "bad", "message": "Pergunta inválida", "request_id": "r9"}}
    resp, err = ui.ask(_client(lambda r: httpx.Response(422, json=body)), "q", None)
    assert resp is None and "Pergunta inválida" in err and "r9" in err


def test_ask_non_json_error():
    resp, err = ui.ask(_client(lambda r: httpx.Response(502, text="bad gateway")), "q", None)
    assert resp is None and "502" in err


def test_format_answer_refused_is_distinct():
    normal = ui.format_answer({"answer": "texto", "refused": False})
    refused = ui.format_answer({"answer": "não sei", "refused": True})
    assert normal == "texto"
    assert "não sei" in refused and ui.REFUSED_NOTICE in refused


def test_format_citations():
    out = ui.format_citations([{"doc": "a.pdf", "page": 3, "snippet": "<b>x</b>"}])
    assert "<details>" in out and "a.pdf" in out and "página 3" in out
    assert "&lt;b&gt;" in out
    assert "Sem citações" in ui.format_citations([])


def test_run_question_error_and_success():
    ok = _client(
        lambda r: httpx.Response(
            200, json={"answer": "A", "citations": [{"doc": "d", "page": 1, "snippet": "s"}]}
        )
    )
    answer, cites = ui.run_question(ok, "q", None)
    assert answer == "A" and "d" in cites
    bad = _client(lambda r: httpx.Response(500, json={"error": {"message": "boom"}}))
    answer, cites = ui.run_question(bad, "q", None)
    assert "boom" in answer and cites == ""


def test_disclaimer_present():
    assert "Não é recomendação de investimento" in ui.DISCLAIMER


def test_get_api_url(monkeypatch):
    monkeypatch.delenv("API_URL", raising=False)
    assert ui.get_api_url() == "http://localhost:8000"
    monkeypatch.setenv("API_URL", "http://api:8000/")
    assert ui.get_api_url() == "http://api:8000"

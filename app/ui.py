"""Single-file Gradio UI for InvestDocs AI. Run with `python -m app.ui`.

Talks to the API over HTTP at the URL given by the ``API_URL`` environment variable
(default ``http://localhost:8000``). Gradio is imported lazily so the pure helpers below
can be tested without it (install with ``uv sync --extra ui``).
"""

from __future__ import annotations

import html
import os
from typing import Any

import httpx

DEFAULT_API_URL = "http://localhost:8000"
TIMEOUT_SECONDS = 60.0

DISCLAIMER = (
    "**Não é recomendação de investimento.** As respostas são geradas automaticamente a partir "
    "de documentos de fundos e podem conter erros. Confira sempre as fontes citadas e consulte "
    "um profissional habilitado antes de decidir."
)
REFUSED_NOTICE = (
    "**Não foi possível responder com segurança.** Os documentos disponíveis não sustentam "
    "uma resposta para esta pergunta."
)


def get_api_url() -> str:
    """Return the API base URL from the environment."""
    return os.environ.get("API_URL", DEFAULT_API_URL).rstrip("/")


def _error_message(resp: httpx.Response) -> str:
    """Extract a user-facing message from an error response."""
    try:
        err = resp.json().get("error", {})
        message = err.get("message")
        if message:
            request_id = err.get("request_id")
            return f"{message} (id: {request_id})" if request_id else str(message)
    except (ValueError, AttributeError):
        pass
    return f"Erro {resp.status_code} ao consultar a API."


def fetch_funds(client: httpx.Client) -> tuple[list[tuple[str, str]], str | None]:
    """Fetch `(label, fund_id)` choices from GET /funds.

    Returns `(choices, warning)`; on failure the choices are empty and a Portuguese warning
    is returned instead of raising.
    """
    try:
        resp = client.get("/funds")
    except httpx.HTTPError:
        return [], "API indisponível: não foi possível carregar a lista de fundos."
    if resp.is_error:
        return [], f"Não foi possível carregar os fundos: {_error_message(resp)}"
    try:
        return [(f["fund_name"], f["fund_id"]) for f in resp.json()], None
    except (ValueError, KeyError, TypeError):
        return [], "Resposta inválida da API ao carregar os fundos."


def ask(
    client: httpx.Client, question: str, fund_ids: list[str] | None
) -> tuple[dict[str, Any] | None, str | None]:
    """Call POST /ask. Returns `(response_json, error_message)`; exactly one is not None."""
    question = (question or "").strip()
    if not question:
        return None, "Digite uma pergunta."
    try:
        resp = client.post("/ask", json={"question": question, "fund_ids": fund_ids or None})
    except httpx.HTTPError:
        return None, "API indisponível. Tente novamente em instantes."
    if resp.is_error:
        return None, _error_message(resp)
    try:
        return resp.json(), None
    except ValueError:
        return None, "Resposta inválida da API."


def format_answer(resp: dict[str, Any]) -> str:
    """Render the answer as markdown, with a distinct notice when the API refused."""
    answer = resp.get("answer", "")
    if resp.get("refused"):
        return f"> ⚠️ {REFUSED_NOTICE}\n\n{answer}"
    return answer


def format_citations(citations: list[dict[str, Any]]) -> str:
    """Render citations as expandable `<details>` blocks (document, page, snippet)."""
    if not citations:
        return "_Sem citações._"
    blocks = []
    for i, c in enumerate(citations, start=1):
        doc = html.escape(str(c.get("doc", "")))
        page = html.escape(str(c.get("page", "?")))
        snippet = html.escape(str(c.get("snippet", "")))
        blocks.append(
            f"<details><summary><b>[{i}]</b> {doc} — página {page}</summary>"
            f"<blockquote>{snippet}</blockquote></details>"
        )
    return "\n".join(blocks)


def run_question(
    client: httpx.Client, question: str, fund_ids: list[str] | None
) -> tuple[str, str]:
    """Ask and return `(answer_markdown, citations_markdown)` ready for display."""
    resp, error = ask(client, question, fund_ids)
    if resp is None:
        return f"❌ {error}", ""
    return format_answer(resp), format_citations(resp.get("citations", []))


def build_app(client: httpx.Client):
    """Build the Gradio Blocks app (gradio is imported lazily)."""
    import gradio as gr

    choices, warning = fetch_funds(client)

    with gr.Blocks(title="InvestDocs AI") as demo:
        gr.Markdown("# InvestDocs AI\nPergunte sobre documentos de fundos de investimento.")
        gr.Markdown(f"⚠️ {DISCLAIMER}")
        if warning:
            gr.Markdown(f"🔌 {warning}")
        question = gr.Textbox(label="Pergunta", lines=3, placeholder="Ex.: Qual a taxa de gestão?")
        funds = gr.Dropdown(
            choices=choices, multiselect=True, label="Fundos (opcional; vazio = todos)"
        )
        button = gr.Button("Perguntar", variant="primary")
        answer = gr.Markdown()
        gr.Markdown("### Fontes")
        citations = gr.Markdown()

        def _submit(q: str, ids: list[str] | None) -> tuple[str, str]:
            return run_question(client, q, ids)

        button.click(_submit, [question, funds], [answer, citations])
        question.submit(_submit, [question, funds], [answer, citations])
    return demo


def main() -> None:
    """Launch the UI."""
    with httpx.Client(base_url=get_api_url(), timeout=TIMEOUT_SECONDS) as client:
        build_app(client).launch(
            server_name=os.environ.get("UI_HOST", "0.0.0.0"),  # noqa: S104
            server_port=int(os.environ.get("UI_PORT", "7860")),
        )


if __name__ == "__main__":
    main()

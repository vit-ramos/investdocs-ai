"""Validate request headers without including their values in validation errors."""

import re
from dataclasses import dataclass

from fastapi import HTTPException, Request
from pydantic import SecretStr

from app.core.config import ChatProvider, Settings

LLM_PROVIDER_HEADER = "X-LLM-Provider"
LLM_API_KEY_HEADER = "X-LLM-Api-Key"
LLM_MODEL_HEADER = "X-LLM-Model"
LLM_HEADERS = (LLM_PROVIDER_HEADER, LLM_API_KEY_HEADER, LLM_MODEL_HEADER)

_KEY_FORMATS: dict[ChatProvider, re.Pattern[str]] = {
    "openai": re.compile(r"sk-(?!or-)[A-Za-z0-9_-]{16,}"),
    "openrouter": re.compile(r"sk-or-v1-[A-Za-z0-9_-]{16,}"),
    "gemini": re.compile(r"(?:AIza|AQ\.)[A-Za-z0-9_.-]{16,}"),
}
_MAX_KEY_LENGTH = 512


class AskError(HTTPException):
    def __init__(
        self, status: int, code: str, message: str, retry_after: str | None = None
    ) -> None:
        super().__init__(status, message, {"Retry-After": retry_after} if retry_after else None)
        self.code = code


@dataclass(frozen=True)
class ByokCredentials:
    provider: ChatProvider
    model: str
    key: SecretStr


def read_byok(request: Request, settings: Settings) -> ByokCredentials | None:
    headers = [request.headers.getlist(name) for name in LLM_HEADERS]
    if not any(headers):
        return None
    if any(len(values) > 1 for values in headers):
        raise AskError(400, "bad_request", "Envie cada cabeçalho da chave uma única vez.")
    provider_header, key, model = [values[0] if values else None for values in headers]
    for provider, models in settings.byok_allowed_models.items():
        if provider == provider_header and models:
            if not key or len(key) > _MAX_KEY_LENGTH or not _KEY_FORMATS[provider].fullmatch(key):
                raise AskError(
                    400, "bad_request", "Informe uma chave de API válida para o provedor escolhido."
                )
            selected_model = models[0] if model is None else model
            if selected_model not in models:
                raise AskError(
                    400, "bad_request", "Escolha um modelo permitido para esse provedor."
                )
            return ByokCredentials(provider, selected_model, SecretStr(key))
    raise AskError(400, "bad_request", "Informe um provedor habilitado para usar sua chave.")

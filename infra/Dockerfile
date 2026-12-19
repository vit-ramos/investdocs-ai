# syntax=docker/dockerfile:1
# Imagem da API InvestDocs AI. Build a partir da raiz do repo:
#   docker build -f infra/Dockerfile .

ARG PYTHON_VERSION=3.12
ARG UV_VERSION=0.13.10
# Optional extras to install, e.g. "--extra ui" (empty by default).
ARG EXTRAS=""

FROM ghcr.io/astral-sh/uv:${UV_VERSION} AS uv

# ---- builder: resolve e instala dependências num venv em /app/.venv ----
FROM python:${PYTHON_VERSION}-slim AS builder

ARG EXTRAS

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv

COPY --from=uv /uv /usr/local/bin/uv

WORKDIR /app

# Camada cacheável: só dependências (muda apenas quando pyproject.toml/uv.lock mudam).
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project ${EXTRAS}

# Código do projeto e instalação do pacote "app" no venv.
COPY README.md ./
COPY app ./app
RUN uv sync --frozen --no-dev ${EXTRAS}

# ---- runtime: imagem enxuta, sem uv, usuário não-root ----
FROM python:${PYTHON_VERSION}-slim AS runtime

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN groupadd --system app \
    && useradd --system --gid app --home-dir /app --shell /usr/sbin/nologin app

WORKDIR /app

COPY --from=builder --chown=app:app /app /app

USER app

EXPOSE 8000

# O módulo app.api.main só existe a partir da T12.
CMD ["uvicorn", "app.api.main:app", "--host", "0.0.0.0", "--port", "8000"]

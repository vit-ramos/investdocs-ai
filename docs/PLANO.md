# InvestDocs AI — Plano de desenvolvimento

Plano derivado do [SPEC.md](../SPEC.md), quebrado em tasks pequenas e autocontidas para que agentes menores (Sonnet/Haiku) possam executar cada uma sem precisar do contexto completo do projeto.

---

## 0. Como usar este plano (leia antes de qualquer task)

### Regras para o agente executor
1. **Uma task = um branch = um PR.** Nome do branch: `task/TXX-slug` (ex.: `task/T05-schemas`).
2. Leia o **SPEC.md**, a seção **1. Decisões fixas** deste arquivo e a task inteira antes de começar.
3. **Não altere contratos** (`app/core/schemas.py`, `app/core/interfaces.py`, schema do banco) fora da task dona deles. Se precisar, pare e descreva a mudança no PR.
4. Só toque nos arquivos listados em "Arquivos". Se precisar de outro, justifique no PR.
5. Toda task termina com: `make lint` e `make test` verdes, testes novos para o código novo e os critérios de aceite marcados no PR.
6. Testes unitários **nunca** chamam OpenAI, Cohere ou Langfuse de verdade: use os fakes de `app/core/fakes.py` (T04).
7. Código, nomes e docstrings em inglês; README, docs e mensagens ao usuário final em português.

### Legenda
- **Modelo sugerido:** `haiku` (mecânico, bem especificado) · `sonnet` (lógica moderada) · `opus` (design ou integração delicada)
- **👤 Humano:** a task exige decisão, conta ou trabalho manual seu.
- **Depende de:** tasks que precisam estar mergeadas antes.

---

## 1. Decisões fixas (para os agentes não divergirem)

| Tema | Decisão |
|---|---|
| Gerência de pacotes | `uv` + `pyproject.toml`, Python 3.12 |
| Lint/format | `ruff` (lint + format), linha de 100 |
| Testes | `pytest`, `pytest-asyncio` (modo auto); marcador `integration` para testes que precisam do Postgres |
| Config | `pydantic-settings`, lida de `.env`; todo valor novo vai também em `.env.example` |
| Banco | PostgreSQL 16 + pgvector; SQLAlchemy 2.0 async + `asyncpg`; migrações com Alembic |
| Embeddings | OpenAI `text-embedding-3-small`, dimensão **1536** (configurável, mas fixa no schema) |
| Full-text | coluna `tsvector` gerada com configuração `portuguese`, índice GIN |
| Índice vetorial | HNSW, `vector_cosine_ops` |
| Chunking | ~500 tokens, overlap de ~80, contados com `tiktoken` (`cl100k_base`); chunk nunca cruza página |
| LLM | OpenAI, modelo "mini" definido por `OPENAI_MODEL` no `.env`; acesso sempre via a interface `LLMClient` |
| Logs | `structlog` em JSON, com `request_id` |
| Tracing | Langfuse Cloud (free tier) via `LANGFUSE_*` no `.env`; desligável com `LANGFUSE_ENABLED=false` |
| UI | Gradio (um arquivo só) |
| Deploy | Railway (Postgres com pgvector + container da API); alternativa: Cloud Run + Neon |

---

## 2. Visão geral e ondas de paralelismo

Tasks na mesma onda podem rodar em paralelo, em agentes diferentes.

| Onda | Tasks | Marco |
|---|---|---|
| 1 | T01 | Projeto roda `make test` |
| 2 | T02, T03, T04, T05, T07 👤 | Contratos e infra prontos |
| 3 | T06, T08, T09 | Banco + parsing + chunking |
| 4 | T10, T11 | Ingestão ponta a ponta e busca vetorial |
| 5 | T12, T14 👤, T15 | **Fim da semana 1:** `/ask` com citações |
| 6 | T13, T16, T17, T18, T20 | Eval baseline + peças do retrieval híbrido |
| 7 | T19, T22, T25 | **Fim da semana 2:** hit@5 com/sem rerank |
| 8 | T23, T24 | Agente + guardrail |
| 9 | T21, T26 👤, T29 | **Fim da semana 3:** agente, recusas, tracing |
| 10 | T27, T28 | **Fim da semana 4:** deploy, carga, README |
| v2 | T30, T31 | Só se sobrar tempo |

```mermaid
graph LR
  T01 --> T02 & T03 & T04 & T05
  T05 --> T06 & T09 & T08
  T02 --> T06
  T07 --> T10
  T04 & T06 & T08 & T09 --> T10
  T06 & T04 --> T11
  T10 & T11 --> T12
  T05 --> T15
  T12 --> T13
  T14 & T15 & T12 --> T16
  T14 & T12 --> T17
  T06 --> T18
  T11 & T18 --> T19
  T05 --> T20
  T19 & T20 & T16 --> T21
  T11 --> T22
  T22 & T12 --> T23
  T23 --> T24
  T12 --> T25
  T24 & T25 & T13 --> T26
  T26 --> T27
  T16 & T17 --> T29
  T21 & T27 & T29 --> T28
```

---

## 3. Tasks

### Fase 0 — Fundação

#### T01 · Bootstrap do projeto Python
- **Modelo:** haiku · **Depende de:** —
- **Objetivo:** projeto instalável com lint e testes rodando.
- **Arquivos:** `pyproject.toml`, `Makefile`, `.env.example`, `app/__init__.py` (e `__init__.py` em cada subpasta de `app/`), `app/core/config.py`, `tests/conftest.py`, `tests/test_config.py`
- **Passos:**
  1. `pyproject.toml` com `uv`, Python 3.12, deps base: `fastapi`, `uvicorn[standard]`, `pydantic>=2`, `pydantic-settings`, `structlog`, `httpx`; dev: `pytest`, `pytest-asyncio`, `ruff`.
  2. Configuração do ruff (regras `E,F,I,B,UP,ASYNC`) e do pytest (`asyncio_mode=auto`, marcador `integration`).
  3. `Makefile` com `install`, `lint`, `format`, `test`, `test-integration`, `up`, `down`.
  4. `Settings` em `app/core/config.py` com: `database_url`, `openai_api_key`, `openai_model`, `embedding_model`, `embedding_dim=1536`, `langfuse_enabled`, `langfuse_public_key`, `langfuse_secret_key`, `langfuse_host`, `admin_api_key`, `log_level`. Função `get_settings()` com `lru_cache`.
- **Aceite:** `make install && make lint && make test` passa; `.env.example` lista todas as variáveis.

#### T02 · Docker Compose e Dockerfile
- **Modelo:** haiku · **Depende de:** T01
- **Arquivos:** `infra/docker-compose.yml`, `infra/Dockerfile`, `.dockerignore`, `Makefile` (alvos `up`/`down`)
- **Passos:** serviço `db` com `pgvector/pgvector:pg16`, volume nomeado e healthcheck; serviço `api` buildando `infra/Dockerfile` (multi-stage com `uv`, usuário não-root, `uvicorn app.api.main:app`); `api` espera o `db` ficar saudável.
- **Aceite:** `make up` sobe o Postgres; `psql ... -c "CREATE EXTENSION vector"` funciona. (A API só sobe de fato depois da T12; aceitável o container falhar antes disso.)

#### T03 · CI no GitHub Actions
- **Modelo:** haiku · **Depende de:** T01
- **Arquivos:** `.github/workflows/ci.yml`
- **Passos:** job com `astral-sh/setup-uv`, cache, `make lint`, `make test`; job separado `integration` com service container `pgvector/pgvector:pg16` rodando `pytest -m integration`. Disparar em push e PR para `main`.
- **Aceite:** workflow válido (`actionlint` se disponível) e verde no PR.

#### T04 · Core: logging, interfaces de LLM/embeddings e fakes
- **Modelo:** sonnet · **Depende de:** T01
- **Objetivo:** todo o resto do projeto fala com LLM e embeddings **só** por estas interfaces.
- **Arquivos:** `app/core/logging.py`, `app/core/interfaces.py`, `app/core/llm_openai.py`, `app/core/fakes.py`, `tests/core/test_fakes.py`, `tests/core/test_logging.py`
- **Passos:**
  1. `configure_logging()` com structlog em JSON e um contextvar `request_id`.
  2. Em `interfaces.py`, `Protocol`s:
     - `EmbeddingClient.embed(texts: list[str]) -> list[list[float]]` (async, faz batching interno)
     - `LLMClient.complete(messages, *, response_model: type[BaseModel] | None, tools=None) -> LLMResult` (async), em que `LLMResult` traz `content`, `parsed`, `tool_calls`, `usage` (tokens de entrada/saída) e `model`.
  3. Implementações OpenAI (`AsyncOpenAI`, structured output via `response_format` com o modelo Pydantic, retry com backoff em 429/5xx).
  4. `FakeEmbeddingClient` (determinístico: hash do texto → vetor normalizado de 1536 dimensões) e `FakeLLMClient` (respostas pré-programadas em fila).
- **Aceite:** fakes determinísticos testados; nenhum teste chama a rede; a implementação OpenAI tem pelo menos um teste com `respx` ou mock do client.

#### T05 · Schemas de domínio (contrato central)
- **Modelo:** sonnet · **Depende de:** T01
- **Arquivos:** `app/core/schemas.py`, `tests/core/test_schemas.py`
- **Definir (Pydantic v2):**
  - `DocType` (enum): `lamina`, `regulamento`, `informe_mensal`, `outro`
  - `DocumentMeta`: `doc_id`, `fund_id`, `fund_name`, `doc_type`, `source_url`, `filename`, `reference_date` (opcional), `sha256`
  - `Page`: `page_number` (começa em 1), `text`
  - `Chunk`: `chunk_id`, `doc_id`, `page_number`, `chunk_index`, `text`, `token_count`
  - `RetrievedChunk`: `Chunk` + `score`, `retriever` (`vector` | `bm25` | `hybrid` | `rerank`) + metadados do documento (`filename`, `fund_id`)
  - `Citation`: `doc`, `page`, `snippet` (exatamente como no SPEC §4)
  - `AskRequest`: `question` (1–1000 caracteres), `fund_ids: list[str] | None`
  - `AskResponse`: `answer`, `citations`, `refused`, `trace_id | None`
  - `GoldenItem`: `id`, `question`, `expected_answer`, `fund_id`, `doc`, `pages: list[int]`, `kind` (`factual` | `comparison` | `calc` | `adversarial`)
- **Aceite:** exemplos JSON do SPEC §4 validam nos modelos; testes cobrem validação de limites.

#### T06 · Schema do banco, migrações e repositório
- **Modelo:** sonnet · **Depende de:** T02, T05
- **Arquivos:** `alembic.ini`, `app/core/db.py`, `app/core/migrations/**`, `app/core/repository.py`, `tests/integration/test_repository.py`, `tests/conftest.py` (fixture de banco)
- **Passos:**
  1. Engine/sessão async a partir de `Settings.database_url`.
  2. Migração inicial: `CREATE EXTENSION vector`; tabela `documents` (campos de `DocumentMeta`, `sha256` único); tabela `chunks` (`id`, `doc_id` FK com cascade, `page_number`, `chunk_index`, `text`, `token_count`, `embedding vector(1536)`, `tsv tsvector GENERATED ALWAYS AS (to_tsvector('portuguese', text)) STORED`); índice HNSW cosine em `embedding`, GIN em `tsv`, btree em `doc_id`.
  3. `Repository` com: `upsert_document`, `get_document_by_sha`, `delete_chunks(doc_id)`, `insert_chunks(chunks, embeddings)`, `list_documents()`, `get_chunks_by_ids()`.
  4. Fixture pytest que aplica as migrações num banco de teste limpo.
- **Aceite:** `alembic upgrade head` funciona no compose; testes `integration` de inserção/leitura passam no CI.

### Fase 1 — Ingestão

#### T07 · Seleção e download dos PDFs 👤
- **Modelo:** sonnet (com você revisando) · **Depende de:** T01
- **Arquivos:** `data/manifest.yaml`, `scripts/download_docs.py`, `tests/test_manifest.py`
- **Passos:**
  1. 👤 **Você escolhe 5–8 fundos** (de gestoras e tipos diferentes: RF, multimercado, ações, FII).
  2. O agente monta o `manifest.yaml` com 10–20 documentos públicos (lâmina, regulamento e informe mensal de cada fundo; fontes: CVM/RCVM e sites das gestoras): `doc_id`, `fund_id`, `fund_name`, `doc_type`, `source_url`, `reference_date`.
  3. Script idempotente que baixa para `data/raw/` e grava o `sha256` no manifest (ou num `manifest.lock`).
- **Aceite:** manifest valida contra `DocumentMeta` (teste); script baixa todos os documentos e pula os já existentes. 👤 Você confere que os links são públicos e os documentos estão corretos.

#### T08 · Parser de PDF
- **Modelo:** sonnet · **Depende de:** T05
- **Arquivos:** `app/ingestion/parser.py`, `tests/ingestion/test_parser.py`, `tests/fixtures/sample.pdf` (gerado no teste ou um PDF pequeno criado por script)
- **Passos:** `parse_pdf(path) -> list[Page]` com PyMuPDF; normalizar espaços, hifenização no fim de linha e cabeçalho/rodapé repetidos (linhas iguais em mais de 50% das páginas); páginas vazias são descartadas, mas a numeração original é preservada. Logar páginas sem texto (possível PDF escaneado; OCR fica fora do escopo).
- **Aceite:** testes com PDF sintético de 3 páginas (cabeçalho repetido, hifenização); número de página correto.

#### T09 · Chunker
- **Modelo:** haiku · **Depende de:** T05
- **Arquivos:** `app/ingestion/chunker.py`, `tests/ingestion/test_chunker.py`
- **Passos:** `chunk_pages(doc_id, pages, max_tokens=500, overlap=80) -> list[Chunk]`; quebra preferencialmente em parágrafo, depois em frase, depois em token; nunca cruza página; `chunk_id` determinístico (`{doc_id}:{page}:{index}`).
- **Aceite:** nenhum chunk acima de `max_tokens`; overlap verificado; página preservada; IDs estáveis entre execuções.

#### T10 · Pipeline e CLI de ingestão
- **Modelo:** sonnet · **Depende de:** T04, T06, T07, T08, T09
- **Arquivos:** `app/ingestion/pipeline.py`, `app/ingestion/__main__.py`, `tests/ingestion/test_pipeline.py`
- **Passos:** `ingest_file(path, meta)` faz parse → chunk → embed (lotes de 100) → grava numa transação. Idempotente: mesmo `sha256` é pulado; `sha256` novo para o mesmo `doc_id` substitui os chunks. CLI: `python -m app.ingestion --manifest data/manifest.yaml`, com resumo (docs, páginas, chunks, tokens, custo estimado de embeddings).
- **Aceite:** teste de integração com `FakeEmbeddingClient` e PDF sintético; rodar duas vezes não duplica nada; 👤 rodar uma vez com a chave real e anotar o custo.

### Fase 2 — Retrieval básico e API (semana 1)

#### T11 · Busca vetorial
- **Modelo:** haiku · **Depende de:** T04, T06
- **Arquivos:** `app/retrieval/base.py`, `app/retrieval/vector.py`, `tests/integration/test_vector_search.py`
- **Passos:** `Protocol Retriever.search(query, k, fund_ids=None) -> list[RetrievedChunk]`; `VectorRetriever` embeda a query e faz `ORDER BY embedding <=> :q LIMIT k`, com filtro opcional por `fund_id` (join com `documents`). Score = `1 - distância`.
- **Aceite:** com o fake de embeddings, a busca pelo texto exato de um chunk retorna esse chunk em 1º lugar; o filtro por fundo funciona.

#### T12 · API FastAPI com `/ask` simples
- **Modelo:** sonnet · **Depende de:** T10, T11
- **Arquivos:** `app/api/main.py`, `app/api/routes.py`, `app/api/deps.py`, `app/agent/simple_rag.py`, `app/agent/prompts.py`, `tests/api/test_routes.py`
- **Passos:**
  1. `GET /health` (verifica o banco).
  2. `POST /ask`: retrieve top-k (k=8) → prompt com os chunks numerados `[1]..[k]` (documento, página) → LLM com `response_model` contendo `answer`, `cited_chunk_ids` e `refused` → montar `Citation`s **a partir dos chunks reais** (o snippet vem do banco, nunca do LLM).
  3. `POST /ingest` protegido por header `X-API-Key` (= `admin_api_key`), aceitando upload de PDF ou `{url, fund_id, ...}`.
  4. Middleware de `request_id`, tratamento de erro padronizado e injeção de dependências (permite trocar `LLMClient`/`Retriever` por fakes nos testes).
  5. O prompt de sistema (em `prompts.py`) instrui: responder em português, só com base nos trechos, e marcar `refused=true` se os trechos não sustentarem a resposta.
- **Aceite:** testes da API com fakes cobrem resposta com citações, recusa e 401 no `/ingest`; o contrato do JSON bate com o SPEC §4; `make up` + `curl /ask` funciona com chave real.

#### T13 · UI Gradio
- **Modelo:** haiku · **Depende de:** T12
- **Arquivos:** `app/ui.py`, `infra/docker-compose.yml` (serviço opcional `ui`)
- **Passos:** caixa de pergunta, filtro de fundo (lista vinda de um `GET /funds`, a ser criado aqui em `routes.py`), resposta e citações clicáveis (documento + página + trecho); aviso visível de "não é recomendação de investimento".
- **Aceite:** roda com `python -m app.ui` apontando para `API_URL`.

### Fase 3 — Avaliação (semana 2)

#### T14 · Golden set 👤 (o principal trabalho manual do projeto)
- **Modelo:** você + agente auxiliar · **Depende de:** T05, T07
- **Arquivos:** `eval/datasets/golden.jsonl`, `eval/datasets/adversarial.jsonl`, `eval/validate_dataset.py`, `eval/datasets/README.md`
- **Passos:**
  1. Agente (haiku): `validate_dataset.py` valida cada linha contra `GoldenItem`, confere se o `doc` existe no manifest e se as páginas existem no PDF; também escreve o README com o guia de redação.
  2. 👤 **Você escreve 50–100 perguntas à mão** lendo os PDFs: ~60% `factual`, ~20% `comparison`, ~20% `calc`, com resposta esperada e página. O agente pode **sugerir** rascunhos, mas cada item precisa ser conferido por você no PDF (é isso que dá credibilidade, conforme o SPEC).
  3. 👤 20–30 perguntas `adversarial`: plausíveis, mas sem resposta nos documentos (fundo inexistente, período não coberto, pedido de recomendação de compra).
- **Aceite:** o validador passa; há pelo menos 50 itens no golden e 20 no adversarial.

#### T15 · Eval de retrieval (hit@k, MRR)
- **Modelo:** haiku · **Depende de:** T05 (pode ser feito antes do golden, com dados sintéticos)
- **Arquivos:** `eval/retrieval_eval.py`, `eval/metrics.py`, `tests/eval/test_metrics.py`
- **Passos:** métricas puras `hit_at_k` e `mrr` (acerto = chunk recuperado do `doc` esperado numa das `pages` esperadas); runner que recebe qualquer `Retriever`, roda o golden e salva JSON + tabela markdown em `eval/results/`.
- **Aceite:** métricas testadas com casos feitos à mão; runner funciona com retriever fake.

#### T16 · Runner Ragas
- **Modelo:** sonnet · **Depende de:** T12, T14, T15
- **Arquivos:** `eval/ragas_eval.py`, `eval/report.py`, `eval/results/.gitkeep`
- **Passos:** para cada item do golden, chama o pipeline `/ask` in-process e roda Ragas (`faithfulness`, `answer_relevancy`, `context_precision`); opções `--subset N` (para o CI) e `--config` (nome do experimento). `report.py` agrega os resultados em `eval/results/<data>_<config>.md` e atualiza `eval/results/latest.json`.
- **Aceite:** 👤 primeira medição real registrada (baseline: só vetor, sem rerank).

#### T17 · Eval de recusas (LLM-as-judge)
- **Modelo:** sonnet · **Depende de:** T12, T14
- **Arquivos:** `eval/refusal_eval.py`, `eval/judge_prompts.py`
- **Passos:** roda o adversarial e uma amostra do golden; mede a % de recusas corretas (adversarial → `refused=true`) e a % de recusas indevidas (golden → `refused=true`); um juiz LLM confere ainda se respostas não recusadas estão sustentadas pelas citações.
- **Aceite:** relatório com as duas taxas e uma matriz de confusão; juiz testado com `FakeLLMClient`.

### Fase 4 — Retrieval híbrido (semana 2)

#### T18 · BM25 / full-text
- **Modelo:** haiku · **Depende de:** T06
- **Arquivos:** `app/retrieval/bm25.py`, `tests/integration/test_bm25.py`
- **Passos:** `BM25Retriever` com `websearch_to_tsquery('portuguese', :q)` e `ts_rank_cd`, mesmo filtro por fundo e mesmo `Protocol` da T11.
- **Aceite:** busca por termo exato ("taxa de performance") encontra o chunk; stemming em português funciona ("taxas" encontra "taxa").

#### T19 · Fusão RRF
- **Modelo:** haiku · **Depende de:** T11, T18
- **Arquivos:** `app/retrieval/hybrid.py`, `tests/retrieval/test_hybrid.py`
- **Passos:** `HybridRetriever(retrievers, k_rrf=60)` roda os retrievers em paralelo (`asyncio.gather`) e funde por Reciprocal Rank Fusion; deduplica por `chunk_id`.
- **Aceite:** testes com retrievers fake verificam a ordem do RRF calculada à mão.

#### T20 · Reranker
- **Modelo:** sonnet · **Depende de:** T05
- **Arquivos:** `app/retrieval/rerank.py`, `tests/retrieval/test_rerank.py`
- **Passos:** `Protocol Reranker.rerank(query, chunks, top_n)`; `CrossEncoderReranker` (`BAAI/bge-reranker-base` via `sentence-transformers`, modelo carregado uma vez, inferência em `run_in_executor`); `CohereReranker` como alternativa; `NoopReranker`. A escolha vem de `RERANKER=none|bge|cohere` no `.env`. As deps pesadas (torch) ficam num extra opcional `[rerank]`.
- **Aceite:** testes com reranker fake; teste marcado `slow` com o modelo real, que não roda no CI padrão.

#### T21 · Experimento hit@5 com e sem rerank
- **Modelo:** sonnet · **Depende de:** T16, T19, T20
- **Arquivos:** `app/retrieval/factory.py`, `eval/experiments.yaml`, `eval/results/*`
- **Passos:** `build_retriever(settings)` monta vetor | bm25 | híbrido (+ rerank opcional) por configuração; `experiments.yaml` define 4 configs (vector, bm25, hybrid, hybrid+rerank); rodar T15 e T16 em todas e gerar a tabela comparativa. A melhor config vira o padrão.
- **Aceite:** tabela com hit@5, MRR e faithfulness por config commitada em `eval/results/`; números prontos para a linha "hit@5 de [a] para [b]".

### Fase 5 — Agente e observabilidade (semana 3)

#### T22 · Tools do agente
- **Modelo:** sonnet · **Depende de:** T11
- **Arquivos:** `app/agent/tools.py`, `app/agent/finance.py`, `tests/agent/test_tools.py`, `tests/agent/test_finance.py`
- **Passos:**
  1. `search_docs(query, fund_ids?, k?)` → `RetrievedChunk`s via o retriever da factory.
  2. `compare_funds(fund_ids, aspect)` → busca o mesmo aspecto (ex.: "taxa de administração") em cada fundo e devolve os chunks agrupados por fundo.
  3. `calc`: **funções financeiras puras e determinísticas** em `finance.py` (rentabilidade líquida de taxa de administração e performance, conversão mensal↔anual, IR regressivo por prazo) e um avaliador seguro de expressões aritméticas (**sem `eval`**; usar `ast` com whitelist de operações).
  4. Schemas Pydantic de entrada/saída de cada tool (viram as tool definitions do LLM).
- **Aceite:** `finance.py` com 100% de cobertura e casos conferidos à mão; tentativa de injeção no `calc` (`__import__`, atributos) é rejeitada.

#### T23 · Grafo LangGraph
- **Modelo:** opus · **Depende de:** T12, T22
- **Arquivos:** `app/agent/graph.py`, `app/agent/state.py`, `app/agent/prompts.py`, `tests/agent/test_graph.py`
- **Passos:** estado com pergunta, mensagens, chunks coletados e passos; nós `plan/act` (LLM com tools) → `tools` → `answer` (structured output `AgentAnswer` com `answer`, `cited_chunk_ids`, `refused`); limite de 5 iterações; todos os chunks vistos pelas tools ficam acumulados no estado para as citações. `/ask` passa a usar o grafo, com `AGENT_MODE=graph|simple` (o `simple_rag` da T12 é o fallback, que também é o plano de corte do SPEC).
- **Aceite:** testes com `FakeLLMClient` roteirizado cobrem: 1 tool call → resposta; comparação com 2 fundos; atingir o limite de passos → recusa.

#### T24 · Guardrail de recusa e validação de citações
- **Modelo:** sonnet · **Depende de:** T23
- **Arquivos:** `app/agent/guardrails.py`, `tests/agent/test_guardrails.py`
- **Passos:** pós-processamento obrigatório de toda resposta:
  1. Toda `cited_chunk_id` precisa existir nos chunks recuperados; IDs inválidos são descartados.
  2. Resposta não recusada **sem nenhuma citação válida** vira recusa.
  3. Se o melhor score de retrieval/rerank ficar abaixo de `MIN_EVIDENCE_SCORE` (configurável, calibrado com T17), a resposta é recusada antes de chamar o LLM.
  4. Pedidos de recomendação personalizada ("devo investir?") recebem uma recusa com mensagem padrão.
  5. Mensagem de recusa padronizada em português.
- **Aceite:** testes de cada regra; rodar a T17 de novo e registrar a melhora na taxa de recusas corretas.

#### T25 · Tracing com Langfuse
- **Modelo:** sonnet · **Depende de:** T12
- **Arquivos:** `app/core/tracing.py`, ajustes em `app/api/routes.py` e `app/core/llm_openai.py`, `tests/core/test_tracing.py`
- **Passos:** um trace por request com spans de retrieval, rerank, cada chamada LLM (com tokens e custo) e tools; `trace_id` devolvido no `AskResponse`; no-op quando `LANGFUSE_ENABLED=false` (usado nos testes). Logs estruturados incluem o `trace_id`.
- **Aceite:** 👤 uma request real aparece no Langfuse com latência, tokens e custo; os testes passam com o tracing desligado.

### Fase 6 — Deploy, carga e entrega (semana 4)

#### T26 · Deploy público 👤
- **Modelo:** sonnet · **Depende de:** T13, T24, T25
- **Arquivos:** `infra/railway.toml` (ou equivalente), `.github/workflows/deploy.yml`, `docs/deploy.md`
- **Passos:** 👤 você cria a conta e o projeto (Railway ou Cloud Run + Neon) e cadastra os secrets. O agente prepara: o config de deploy, as migrações rodando no start, o job de ingestão inicial, o workflow de deploy na `main` após CI verde, um rate limit simples no `/ask` (ex.: `slowapi`, por IP) para proteger a chave da OpenAI, e o `docs/deploy.md` com o passo a passo.
- **Aceite:** URL pública responde `/health` e `/ask`; a UI está no ar.

#### T27 · Teste de carga (p95 e custo)
- **Modelo:** haiku · **Depende de:** T26
- **Arquivos:** `eval/load/locustfile.py`, `eval/load/report.py`
- **Passos:** Locust com ~200 requisições usando perguntas do golden (concorrência baixa, ex.: 5 usuários); `report.py` puxa p50/p95 de latência e custo médio por consulta da API do Langfuse para os trace_ids do teste.
- **Aceite:** resultado em `eval/results/load_<data>.md` com p95 e US$/consulta.

#### T28 · README final, diagrama e ADRs
- **Modelo:** sonnet · **Depende de:** T21, T27, T29
- **Arquivos:** `README.md`, `docs/architecture.md`, `docs/adr/0001-*.md` …
- **Passos:** README com problema, diagrama (mermaid), como rodar local, **tabela de resultados** (lida de `eval/results/`), link da demo, limitações honestas; ADRs curtos: pgvector vs. banco vetorial dedicado, RRF, guardrail por citação, LangGraph vs. loop simples.
- **Aceite:** 👤 você grava o vídeo de 2 min e atualiza o CV com os números.

#### T29 · Eval de fumaça no CI
- **Modelo:** haiku · **Depende de:** T16, T17
- **Arquivos:** `.github/workflows/eval.yml`
- **Passos:** workflow manual (`workflow_dispatch`) + semanal que sobe o Postgres, ingere os PDFs (cache), roda `--subset 10` do Ragas e do adversarial, falha se faithfulness ou a taxa de recusas corretas caírem abaixo dos limiares em `eval/thresholds.yaml`. Usa o secret `OPENAI_API_KEY`.
- **Aceite:** execução verde no Actions.

### v2 (só se sobrar tempo; primeiro corte do SPEC)

#### T30 · Baseline Qwen2.5-7B-Instruct
- **Modelo:** sonnet · **Depende de:** T21, T24
- `LLMClient` compatível com OpenAI apontando para vLLM/Ollama (`LLM_PROVIDER=openai|local`); rodar o golden e gerar a linha "[z] pontos abaixo, custo [w]x menor".

#### T31 · Ingestão assíncrona com RabbitMQ
- **Modelo:** sonnet · **Depende de:** T10, T12
- `/ingest` publica uma mensagem; `workers/ingest_worker.py` consome e chama o `ingest_file`; RabbitMQ no compose; endpoint `GET /ingest/{job_id}` para status.

---

## 4. Pontos que dependem de você (👤)

| Quando | O quê |
|---|---|
| Onda 2 | Escolher os fundos (T07) e conferir os links |
| Ondas 2–5 | Chaves: OpenAI, Langfuse Cloud (e Cohere, se usar) no `.env` |
| Ondas 5–6 | **Escrever o golden set e o adversarial à mão (T14)**: é o caminho crítico da semana 2 |
| Onda 9 | Conta e secrets de deploy (T26) |
| Fim | Vídeo da demo, CV, post no LinkedIn |

## 5. Riscos e cortes (do SPEC)
- Atrasou? Cortar nesta ordem: **T30 (Qwen) → T23 (usar `simple_rag` com tool calling) → T18/T19 (BM25)**.
- Nunca cortar: citações (T12/T24), eval (T14–T17), Langfuse (T25), deploy (T26), README com resultados (T28).
- PDFs escaneados sem texto: registrar como limitação no README em vez de implementar OCR.
- Custo: embeddings dos 20 PDFs custam centavos; o maior custo está no Ragas e no teste de carga. Rodar com `--subset` enquanto itera.

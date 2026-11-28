# InvestDocs AI — Especificação

Assistente com RAG e agente que responde perguntas sobre documentos de fundos de investimento brasileiros (lâminas, regulamentos, informes mensais), **sempre citando a fonte**, e que recusa responder quando não encontra evidência.

> Objetivo de carreira: projeto de portfólio para vagas de AI Engineer. Cada linha do currículo precisa virar algo **verificável** neste repositório: código, número no README ou demo no ar.

---

## 1. Escopo

### Dentro (MVP, ~3–4 semanas)
- Ingestão de PDFs públicos de fundos (CVM / sites das gestoras), com chunking e embeddings em pgvector
- API FastAPI assíncrona: `POST /ask` responde com a resposta + citações (documento, página, trecho)
- Busca híbrida (vetorial + BM25/full-text do Postgres) com reranking
- Agente LangGraph com tools: `search_docs`, `compare_funds`, `calc` (ex.: rentabilidade líquida de taxa)
- Structured outputs com Pydantic, mais um guardrail que recusa responder quando não há fonte
- Tracing com Langfuse: latência, tokens e custo por requisição
- Avaliação offline com Ragas e um conjunto de referência de 50–100 perguntas
- Testes com pytest, Docker, CI no GitHub Actions e deploy público, com URL e vídeo da demo

### Fora (v2)
- Ingestão assíncrona via fila (RabbitMQ), feita só se sobrar tempo; é um bom diferencial de engenharia
- Baseline open-source Qwen2.5-7B-Instruct, que é **o primeiro corte** se faltar tempo
- Frontend elaborado (no MVP basta um Streamlit ou Gradio simples)
- Autenticação, multi-tenant, fine-tuning

**Ordem de corte se atrasar:** Qwen → LangGraph (trocar por um loop simples de tool calling) → BM25.
**Não pode cortar:** citações, conjunto de eval, Langfuse, deploy público, README com resultados.

---

## 2. Arquitetura

```
PDFs ──► ingestion (parse → chunk → embed) ──► PostgreSQL + pgvector
                                                   │
Cliente ─► FastAPI /ask ─► Agente LangGraph ──► retrieval (vetor + BM25 → rerank)
                │               │  tools: search_docs, compare_funds, calc
                │               └─► LLM (OpenAI API) → resposta estruturada + citações
                └─► Langfuse (traces, custo, latência)

eval/ (Ragas) ── roda offline e no CI (subconjunto) ──► relatório no README
```

### Stack
| Camada | Escolha |
|---|---|
| API | Python 3.12, FastAPI, Pydantic v2, asyncio |
| Orquestração | LangGraph |
| LLM | OpenAI API (ex.: modelo "mini" para custo), interface abstrata para trocar de provedor |
| Embeddings | OpenAI `text-embedding-3-small` (ou bge-m3 local) |
| Banco | PostgreSQL 16 + pgvector + `tsvector` (BM25 aproximado) |
| Rerank | Cross-encoder (`bge-reranker-base`) ou Cohere Rerank |
| Observabilidade | Langfuse, mais logs estruturados (structlog / JSON) |
| Eval | Ragas, mais LLM-as-judge customizado para recusas |
| Infra | Docker Compose (local), GitHub Actions, deploy em Cloud Run / Railway / AWS ECS |

---

## 3. Estrutura de pastas

```
investdocs-ai/
├── app/
│   ├── api/          # rotas FastAPI, schemas de request/response
│   ├── ingestion/    # parsers de PDF, chunking, embeddings
│   ├── retrieval/    # busca vetorial, BM25, fusão (RRF), reranking
│   ├── agent/        # grafo LangGraph, tools, prompts, guardrails
│   └── core/         # config, logging, cliente LLM, tracing
├── workers/          # (v2) consumidor de fila para ingestão assíncrona
├── eval/
│   └── datasets/     # perguntas de referência (golden set) + adversariais
├── tests/            # pytest: unitários e integração
├── data/raw/         # PDFs baixados (gitignored)
├── infra/            # Dockerfile, docker-compose, deploy
└── docs/             # diagrama de arquitetura, decisões (ADRs)
```

---

## 4. Contratos da API

`POST /ask`
```json
{ "question": "Qual a taxa de administração do fundo X?", "fund_ids": ["opcional"] }
```
Resposta:
```json
{
  "answer": "A taxa de administração é 0,80% a.a.",
  "citations": [{"doc": "regulamento_fundo_x.pdf", "page": 12, "snippet": "..."}],
  "refused": false,
  "trace_id": "langfuse-trace-id"
}
```
`POST /ingest` (admin) recebe um PDF ou URL. `GET /health` serve de health check.

---

## 5. Avaliação: o que vira número no currículo

| Métrica | Como medir | Linha do CV |
|---|---|---|
| Faithfulness, answer relevancy | Ragas no golden set (50–100 perguntas) | "faithfulness [x]" |
| hit@5 com e sem rerank | retrieval eval no golden set | "hit@5 de [a] para [b]" |
| % de recusas corretas | conjunto adversarial (perguntas sem resposta nos docs) | "[x]% de recusas corretas" |
| p95 de latência, custo/consulta | Langfuse, com carga de ~200 requisições | "p95 de [x] s, US$[y]/consulta" |
| Qwen vs. API (v2) | mesmo golden set | "[z] pontos abaixo, custo [w]x menor" |

Golden set: escreva as perguntas **à mão**, a partir de 10–20 documentos reais, com a resposta esperada e a página. Isso é o que dá credibilidade ao projeto.

---

## 6. Cronograma

| Semana | Entregas |
|---|---|
| 1 | Setup (repo, Docker Compose, CI), ingestão de 10–20 PDFs, busca vetorial, `/ask` simples com citações |
| 2 | Golden set + Ragas (primeira medição), BM25 + RRF + rerank, comparação do hit@5 |
| 3 | Agente LangGraph + tools, structured outputs, guardrail de recusa + conjunto adversarial, Langfuse |
| 4 | Deploy público, teste de carga (p95/custo), README com diagrama, resultados e vídeo da demo; atualizar o CV |

---

## 7. Definição de pronto
- [ ] Repositório público, fixado no GitHub, com README: problema, diagrama, como rodar, **tabela de resultados**, limitações
- [ ] Demo no ar (URL) + vídeo de 2 min
- [ ] CI verde: lint (ruff), testes, eval de fumaça
- [ ] Todos os placeholders do currículo preenchidos com números deste repositório
- [ ] Post no LinkedIn contando o que aprendeu (opcional, mas ajuda muito)

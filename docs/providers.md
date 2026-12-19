# Provedores de LLM e embeddings (inclusive gratuitos)

O InvestDocs roda com OpenAI (padrão) ou apenas com chaves **gratuitas** de OpenRouter e/ou
Google AI Studio (Gemini). Os dois serviços expõem APIs compatíveis com a da OpenAI, então o
código reaproveita `OpenAILLMClient`/`OpenAIEmbeddingClient` trocando `base_url`, chave, modelo
e headers (`app/core/providers.py`).

```text
LLM_PROVIDER=openai | openrouter | gemini        # chat, /ask, agente, eval
EMBEDDING_PROVIDER=openai | gemini | local       # ingestão e busca vetorial
```

Os dois são independentes (ex.: chat no OpenRouter + embeddings no Gemini). Se o provedor
escolhido não tiver chave, a API (e a ingestão) falha na inicialização dizendo qual variável falta.

## Como obter as chaves grátis

| Provedor | Onde | Variáveis |
|---|---|---|
| OpenRouter | <https://openrouter.ai/keys> | `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` (padrão `openai/gpt-oss-120b:free`) |
| Google AI Studio | <https://aistudio.google.com/apikey> | `GEMINI_API_KEY`, `GEMINI_MODEL` (padrão `gemini-2.5-flash-lite`), `GEMINI_EMBEDDING_MODEL` (padrão `gemini-embedding-001`) |

Headers opcionais do OpenRouter: `OPENROUTER_HTTP_REFERER` e `OPENROUTER_APP_TITLE` (enviados como
`HTTP-Referer` e `X-Title`). Nunca comite chaves: use `.env` (ignorado pelo git).

## Limites do free tier (verifique os valores atuais)

- **OpenRouter** (modelos `:free`): 20 req/min; 50 req/dia com menos de US$ 10 em créditos
  comprados e 1000 req/dia com ≥ US$ 10 ([docs](https://openrouter.ai/docs/api-reference/limits)).
  A lista de modelos gratuitos muda com frequência: confira em <https://openrouter.ai/models>
  (filtro *free* + *tools*) e ajuste `OPENROUTER_MODEL` se o padrão sair do ar.
- **Gemini**: o Google não publica números fixos; eles variam por modelo/projeto e aparecem no
  painel do AI Studio ([docs](https://ai.google.dev/gemini-api/docs/rate-limits)). Relatos de
  terceiros indicam cotas diárias baixas (dezenas a centenas de req/dia no chat; ~1000/dia em
  embeddings). Ingerir muitos PDFs pode estourar a cota diária de embeddings: reexecute no dia
  seguinte (a ingestão é idempotente por `sha256`).
- Respostas `429` são tratadas com retry/backoff exponencial respeitando o header `Retry-After`
  (limitado a 60 s). Se a cota **diária** acabar, o retry não ajuda: troque de modelo/provedor.

## O que cada API suporta (confirmado na documentação)

| Recurso | OpenRouter | Gemini (endpoint OpenAI-compat) |
|---|---|---|
| Base URL | `https://openrouter.ai/api/v1` | `https://generativelanguage.googleapis.com/v1beta/openai/` |
| Tool calling | Sim, **por modelo** (`supported_parameters=tools`) | Sim |
| `response_format` (`json_schema`) | Sim, **por modelo** (`structured_outputs`) | Sim (`chat.completions.parse` com Pydantic) |
| Embeddings | Existe `/api/v1/embeddings`, mas não é usado aqui | `gemini-embedding-001` (texto) / `gemini-embedding-2` |
| Parâmetro `dimensions` nos embeddings | — | Não documentado na página de compatibilidade; o cliente envia `dimensions` e, por segurança, trunca + renormaliza se vier mais que `EMBEDDING_DIM` |

Fontes: [OpenRouter API](https://openrouter.ai/docs/api-reference/overview),
[Gemini OpenAI compatibility](https://aistudio.google.com/docs/openai),
[Gemini embeddings](https://aistudio.google.com/docs/embeddings).

## Embeddings e dimensão (`vector(1536)`)

O schema usa `vector(1536)` e **não muda**. Cada provedor é ajustado a `EMBEDDING_DIM`:

- **OpenAI**: `dimensions=1536` (comportamento anterior).
- **Gemini**: `gemini-embedding-001` aceita saída reduzida (128–3072; recomendados 768/1536/3072),
  mas **só o vetor de 3072 dimensões vem normalizado**. O cliente pede 1536 e aplica normalização
  L2 nos vetores.
- **local** (`fastembed`, extra opcional): `uv sync --extra local-embed`. Modelo padrão
  `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (384 dims, multilíngue; troque em
  `LOCAL_EMBEDDING_MODEL`). Vetores menores que 1536 são completados com **zeros**, o que preserva
  exatamente a similaridade de cosseno (o produto interno e as normas não mudam). Os vetores
  também são normalizados.

OpenRouter é usado só para chat. Com `LLM_PROVIDER=openrouter`, configure
`EMBEDDING_PROVIDER=gemini` ou `local` (o padrão `openai` exige `OPENAI_API_KEY`).

> ⚠️ **Trocar de provedor/modelo de embeddings exige reingerir todos os documentos.** Vetores de
> modelos diferentes não são comparáveis. O schema não guarda o modelo de embedding; ele é apenas
> logado (`embedding_client_ready`) e impresso no resumo da ingestão. Para reingerir, limpe as
> tabelas `chunks`/`documents` (ou use um banco novo) e rode `python -m app.ingestion` de novo.

## Robustez com modelos gratuitos

- **Sem suporte a tools**: se o provedor rejeitar `tools` (ex.: OpenRouter 404 *No endpoints
  found that support tool use*), o agente de grafo faz fallback **automático** para `simple`
  (RAG de uma chamada), com log `agent_mode_fallback_simple`. Para evitar a tentativa, use
  `AGENT_MODE=simple`. O fallback só é montado para provedores diferentes de `openai`.
- **Sem JSON estrito** (`response_format` rejeitado): o cliente pede JSON no prompt, valida com
  Pydantic e tenta 1 vez mais em caso de JSON inválido.
- Modelos free podem ter qualidade inferior em tool calling; confira a taxa de recusa no eval.

## Custo e tracing

Modelos `:free` e Gemini (free tier) têm custo 0 no Langfuse. Para um plano pago ou outros modelos
use `LLM_PRICES` (JSON, USD por 1M tokens, casamento por prefixo mais longo):
`LLM_PRICES={"gemini-2.5-flash": [0.30, 2.50]}`. O provedor vai como metadata (`provider`) no span.

## Combinações recomendadas

| Cenário | Configuração |
|---|---|
| Padrão | `LLM_PROVIDER=openai`, `EMBEDDING_PROVIDER=openai` |
| 100% grátis, simples | `LLM_PROVIDER=gemini`, `EMBEDDING_PROVIDER=gemini` (uma chave só) |
| Chat com mais opções de modelo | `LLM_PROVIDER=openrouter`, `EMBEDDING_PROVIDER=gemini` |
| Offline para embeddings | `LLM_PROVIDER=openrouter` ou `gemini`, `EMBEDDING_PROVIDER=local` |

## CORS (frontend web)

`CORS_ORIGINS` (separadas por vírgula, padrão `http://localhost:3000`). A API aceita `GET` e
`POST`, sem credenciais.

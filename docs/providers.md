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
| OpenRouter | <https://openrouter.ai/keys> | `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` (padrão `nvidia/nemotron-3.5-super-vl:free`) |
| Google AI Studio | <https://aistudio.google.com/apikey> | `GEMINI_API_KEY`, `GEMINI_MODEL` (padrão `gemini-3.5-flash-lite`), `GEMINI_EMBEDDING_MODEL` (padrão `gemini-embedding-001`) |

Headers opcionais do OpenRouter: `OPENROUTER_HTTP_REFERER` e `OPENROUTER_APP_TITLE` (enviados como
`HTTP-Referer` e `X-Title`). Nunca comite chaves: use `.env` (ignorado pelo git).

## Limites do free tier (verifique os valores atuais)

- **OpenRouter** (modelos `:free`): 20 req/min; 50 req/dia com menos de US$ 10 em créditos
  comprados e 1000 req/dia com ≥ US$ 10 ([docs](https://openrouter.ai/docs/api-reference/limits)).
  Uma variante `:free` pode perder todos os endpoints mesmo quando a página do modelo
  continua no ar. Se isso acontecer, escolha um modelo ativo com suporte a tools e ajuste
  `OPENROUTER_MODEL` e `BYOK_ALLOWED_MODELS`. [Catálogo OpenRouter filtrado por tools](https://openrouter.ai/api/v1/models?supported_parameters=tools)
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
`POST`, sem credenciais de sessão. O preflight permite `X-LLM-Provider`, `X-LLM-Api-Key`
e `X-LLM-Model`.

## Modo demo e BYOK

- **Demo.** Envie `POST /ask` sem os cabeçalhos `X-LLM-*` para usar o modelo e a chave de chat
  configurados no servidor. `ASK_RATE_LIMIT` tem padrão de 10 perguntas por minuto por IP.
  `DEMO_DAILY_LIMIT` tem padrão de 200 perguntas por dia UTC, somando todos os IPs e instâncias
  que usam o mesmo PostgreSQL. Cada pergunta válida admitida consome uma vaga, inclusive se a
  resposta falhar ou for recusada. Defina o limite como 0 para desativar o demo.
- **BYOK (usar sua chave).** Envie `X-LLM-Provider` (`openai`, `openrouter` ou `gemini`) e
  `X-LLM-Api-Key`. `X-LLM-Model` é opcional. `BYOK_RATE_LIMIT` tem padrão de 30 perguntas por
  minuto por IP, com cota separada do demo. O provedor escolhido pode aplicar seus próprios limites.
  O cliente de chat é criado para a pergunta e fechado ao terminar. Uma chave recusada ou sem
  cota retorna um erro, sem transferir a consulta para a chave do servidor.

`GET /config/public` informa se o demo está habilitado, a estimativa de vagas restantes
(`null` se indisponível) e os modelos BYOK. `BYOK_ALLOWED_MODELS` é um JSON que substitui a lista
padrão por inteiro. O primeiro modelo de cada lista é usado quando o cabeçalho de modelo é omitido.
Para desativar um provedor BYOK, omita-o ou configure uma lista vazia.

| Provedor | Modelos aceitos por padrão (na ordem) |
|---|---|
| OpenAI | `gpt-4o-mini`, `gpt-4.1-mini` |
| OpenRouter | `nvidia/nemotron-3.5-super-vl:free`, `openai/gpt-oss-120b` |
| Gemini | `gemini-3.5-flash-lite`, `gemini-3.8-flash` |

As fichas oficiais da OpenAI e os endpoints ativos do OpenRouter indicam suporte a tool calling
para os modelos acima. [GPT-4o mini](https://developers.openai.com/api/docs/models/gpt-4o-mini) ·
[GPT-4.1 mini](https://developers.openai.com/api/docs/models/gpt-4.1-mini) ·
[Nemotron 3.5 Super VL (gratuito)](https://openrouter.ai/api/v1/models/nvidia/nemotron-3.5-super-vl:free/endpoints) ·
[gpt-oss-120b (pago)](https://openrouter.ai/api/v1/models/openai/gpt-oss-120b/endpoints)

Os dois modelos Gemini oferecem function calling pela camada compatível com OpenAI e têm
entrada e saída de texto no nível gratuito. A disponibilidade e as cotas dependem do projeto.
[Gemini 3.5 Flash-Lite](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite) ·
[Gemini 3.8 Flash](https://aistudio.google.com/docs/models/gemini-3.8-flash) ·
[Preços e free tier](https://aistudio.google.com/docs/pricing) ·
[Compatibilidade com OpenAI](https://aistudio.google.com/docs/openai#function-calling)

A chave BYOK é usada somente para autenticar o chat no endpoint oficial do provedor.
O frontend mantém a chave em memória por padrão. A opção de lembrar usa o armazenamento de
sessão da aba. O servidor não persiste a chave nem a inclui em logs, respostas ou traces.
O Langfuse recebe `mode`, `provider` e `model`, além dos dados de tracing já existentes.

As perguntas continuam sendo vetorizadas pelo modelo de embeddings configurado no servidor.
O índice guarda vetores gerados por esse mesmo modelo. Usar outro modelo para a pergunta mudaria
o espaço vetorial e tornaria a comparação com os documentos inválida, mesmo com a mesma dimensão.

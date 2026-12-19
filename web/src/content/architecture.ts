export const GITHUB_REPO_BLOB_BASE =
  "https://github.com/vit-ramos/investdocs-ai/blob/main";

export function githubFileUrl(path: string): string {
  return `${GITHUB_REPO_BLOB_BASE}/${path.replace(/^\/+/, "")}`;
}

export interface ArchitectureSectionMeta {
  id: string;
  number: string;
  title: string;
  shortTitle: string;
}

export const ARCHITECTURE_SECTIONS: ArchitectureSectionMeta[] = [
  {
    id: "visao-geral",
    number: "01",
    title: "Visão geral e garantias",
    shortTitle: "Visão geral",
  },
  {
    id: "ingestao",
    number: "02",
    title: "Pipeline de ingestão",
    shortTitle: "Ingestão",
  },
  {
    id: "busca-hibrida",
    number: "03",
    title: "Busca híbrida e reranking",
    shortTitle: "Busca híbrida",
  },
  {
    id: "agente",
    number: "04",
    title: "Agente LangGraph e tools",
    shortTitle: "Agente",
  },
  {
    id: "guardrail-citacoes",
    number: "05",
    title: "Guardrail e validação de citações",
    shortTitle: "Guardrail e citações",
  },
  {
    id: "observabilidade",
    number: "06",
    title: "Observabilidade com Langfuse",
    shortTitle: "Observabilidade",
  },
  {
    id: "avaliacao",
    number: "07",
    title: "Avaliação e resultados",
    shortTitle: "Avaliação",
  },
  {
    id: "infra-deploy",
    number: "08",
    title: "Infraestrutura, deploy e provedores",
    shortTitle: "Infra e deploy",
  },
  {
    id: "decisoes-tradeoffs",
    number: "09",
    title: "Decisões de arquitetura e trade-offs",
    shortTitle: "Decisões e trade-offs",
  },
  {
    id: "limitacoes",
    number: "10",
    title: "Limitações conhecidas",
    shortTitle: "Limitações",
  },
  {
    id: "modos-de-uso",
    number: "11",
    title: "Modos de uso (demo e BYOK)",
    shortTitle: "Modos de uso",
  },
];

export interface FlowStageDetail {
  id: string;
  step: string;
  label: string;
  shortLabel: string;
  layer: string;
  summary: string;
  mechanism: string;
  files: { label: string; path: string }[];
}

export const FLOW_STAGES: FlowStageDetail[] = [
  {
    id: "ingest",
    step: "1",
    label: "Ingestão e corpus",
    shortLabel: "Ingestão",
    layer: "Offline / Admin",
    summary:
      "17 PDFs públicos da release corpus-2026-12 são extraídos página a página (PyMuPDF), limpos, quebrados em chunks de até 500 tokens (overlap ~80) sem cruzar página e gravados no PostgreSQL com vetores de 1536 dims e tsvector.",
    mechanism:
      "Idempotência por SHA-256 em uma transação atômica: embeddings são calculados antes de abrir a transação no banco.",
    files: [
      { label: "app/ingestion/parser.py", path: "app/ingestion/parser.py" },
      { label: "app/ingestion/chunker.py", path: "app/ingestion/chunker.py" },
      { label: "app/ingestion/pipeline.py", path: "app/ingestion/pipeline.py" },
      { label: "scripts/download_docs.py", path: "scripts/download_docs.py" },
    ],
  },
  {
    id: "proxy",
    step: "2",
    label: "Proxy e API (/ask)",
    shortLabel: "Proxy + API",
    layer: "Vercel → Railway",
    summary:
      "O frontend Next.js envia POST /api/ask para seu próprio servidor, que encaminha ao FastAPI no Railway com X-Request-ID. A API aplica rate limit por IP (padrão 10/minute) e abre um trace raiz no Langfuse.",
    mechanism:
      "O proxy evita expor API_URL ao navegador e elimina CORS no modo padrão; USE_MOCK=1 atende sem backend.",
    files: [
      { label: "web/src/app/api/ask/route.ts", path: "web/src/app/api/ask/route.ts" },
      { label: "app/api/routes.py", path: "app/api/routes.py" },
      { label: "app/api/rate_limit.py", path: "app/api/rate_limit.py" },
    ],
  },
  {
    id: "pre-guardrail",
    step: "3",
    label: "Guardrail pré-busca",
    shortLabel: "Pré-guardrail",
    layer: "guardrails.py",
    summary:
      "GuardedAnswerer normaliza a pergunta sem acentos e aplica expressões regulares para detectar pedidos de recomendação financeira personalizada ('devo investir?', 'qual o melhor fundo?').",
    mechanism:
      "Quando detectado, responde imediatamente com recusa padrão antes de gastar retrieval ou chamada ao LLM.",
    files: [{ label: "app/agent/guardrails.py", path: "app/agent/guardrails.py" }],
  },
  {
    id: "agent",
    step: "4",
    label: "Agente LangGraph",
    shortLabel: "Agente",
    layer: "LangGraph (max 5)",
    summary:
      "O nó act consulta o LLM com as 3 tools (search_docs, compare_funds, calc). O roteador alterna entre tools e act até o modelo decidir responder, ou interrompe no nó limit ao atingir AGENT_MAX_STEPS=5.",
    mechanism:
      "Se o provedor gratuito rejeitar tools, ToolFallbackAnswerer degrada automaticamente para SimpleRAG (1 chamada).",
    files: [
      { label: "app/agent/graph.py", path: "app/agent/graph.py" },
      { label: "app/agent/tools.py", path: "app/agent/tools.py" },
      { label: "app/agent/fallback.py", path: "app/agent/fallback.py" },
    ],
  },
  {
    id: "retrieval",
    step: "5",
    label: "Busca híbrida + RRF",
    shortLabel: "Retrieval",
    layer: "pgvector + tsvector",
    summary:
      "VectorRetriever (HNSW cosine) e BM25Retriever (GIN portuguese + ts_rank_cd) rodam em paralelo buscando max(k*3, 20) candidatos cada. rrf_fuse combina os rankings via 1/(60 + rank) e um reranker opcional (bge ou cohere) reordena para o top-k (padrão 8).",
    mechanism:
      "Filtro opcional por fund_ids é aplicado dentro do SQL nas duas buscas antes da fusão.",
    files: [
      { label: "app/retrieval/vector.py", path: "app/retrieval/vector.py" },
      { label: "app/retrieval/bm25.py", path: "app/retrieval/bm25.py" },
      { label: "app/retrieval/hybrid.py", path: "app/retrieval/hybrid.py" },
      { label: "app/retrieval/rerank.py", path: "app/retrieval/rerank.py" },
    ],
  },
  {
    id: "citations",
    step: "6",
    label: "Validação e citações",
    shortLabel: "Citações",
    layer: "Pydantic + Guardrail",
    summary:
      "O nó answer pede AgentAnswer em JSON estruturado (answer, cited_chunk_ids, refused). finalize_answer descarta qualquer chunk_id não recuperado na execução e constrói doc, page e snippet (até 300 caracteres) direto dos chunks do Postgres.",
    mechanism:
      "Se nenhuma citação válida sobrar ou se o melhor score ficar abaixo de MIN_EVIDENCE_SCORE, a resposta vira recusa.",
    files: [
      { label: "app/agent/guardrails.py", path: "app/agent/guardrails.py" },
      { label: "app/agent/prompts.py", path: "app/agent/prompts.py" },
    ],
  },
  {
    id: "tracing",
    step: "7",
    label: "Tracing Langfuse",
    shortLabel: "Langfuse",
    layer: "Observabilidade",
    summary:
      "Cada passo relevante abre spans filhos (retriever, rerank, tool, generation) vinculados ao trace_id da requisição via ContextVar, registrando tokens, modelo e custo estimado em USD.",
    mechanism:
      "O trace_id retorna no JSON de POST /ask e erros de telemetria são isolados para nunca quebrar a resposta.",
    files: [{ label: "app/core/tracing.py", path: "app/core/tracing.py" }],
  },
];

export interface AgentToolExample {
  name: string;
  signature: string;
  purpose: string;
  exampleQuestion: string;
  details: string;
}

export const AGENT_TOOLS: AgentToolExample[] = [
  {
    name: "search_docs",
    signature: "search_docs(query: str, fund_ids: list[str] | None, k: int = 8)",
    purpose:
      "Busca trechos relevantes nos documentos de um fundo específico ou de todo o corpus. Se o LLM omitir fund_ids quando o usuário filtrou na interface, o grafo injeta o filtro automaticamente.",
    exampleQuestion:
      "Qual é a taxa de administração e o prazo de cotização de resgate do Trend DI?",
    details: "k configurável pela tool entre 1 e 20 (padrão 8).",
  },
  {
    name: "compare_funds",
    signature:
      "compare_funds(fund_ids: list[str] [2..5], aspect: str, k_per_fund: int = 3)",
    purpose:
      "Dispara uma busca filtrada concorrente por fundo via asyncio.gather sobre o mesmo aspecto e devolve os trechos agrupados por fund_id.",
    exampleQuestion:
      "Compare a taxa de administração e o público-alvo entre Trend DI e Itaú Privilège DI.",
    details: "Aceita de 2 a 5 fundos distintos; k_per_fund entre 1 e 10.",
  },
  {
    name: "calc",
    signature: "calc(operation: CalcOperation, ...)",
    purpose:
      "Executa cálculos financeiros determinísticos no servidor sem risco de erro aritmético do LLM. As taxas entram em fração decimal (ex.: 12% = 0.12) e o modelo plano evita oneOf no JSON Schema.",
    exampleQuestion:
      "Com rentabilidade bruta de 10% em 400 dias corridos, qual é o retorno líquido após o IR regressivo?",
    details:
      "8 operações: annual_to_monthly, monthly_to_annual, annual_to_daily (252 d.u.), net_return_after_admin_fee, performance_fee, ir_regressive_rate, net_return_after_tax e expression (AST seguro sem eval).",
  },
];

export interface TradeOffItem {
  title: string;
  choice: string;
  alternative: string;
  rationale: string;
  sourcePath: string;
}

export const ARCHITECTURE_TRADEOFFS: TradeOffItem[] = [
  {
    title: "pgvector vs. banco vetorial dedicado",
    choice: "PostgreSQL 16 + pgvector + tsvector",
    alternative: "Qdrant / Pinecone / Weaviate separado",
    rationale:
      "Mantém metadados relacionais (documents), vetores HNSW e índice textual GIN no mesmo banco com transações ACID na ingestão, eliminando sincronização distribuída entre dois serviços no deploy.",
    sourcePath: "app/core/migrations/versions/0001_initial.py",
  },
  {
    title: "RRF vs. combinação linear de scores",
    choice: "Reciprocal Rank Fusion (k_rrf = 60)",
    alternative: "Soma ponderada min-max de cosseno + ts_rank_cd",
    rationale:
      "Similaridade de cosseno e cobertura lexical (ts_rank_cd) têm distribuições e escalas incompatíveis. RRF depende apenas da posição no ranking (1 / (60 + rank)), evitando calibração frágil entre consultas.",
    sourcePath: "app/retrieval/hybrid.py",
  },
  {
    title: "Guardrail por citação verificada vs. confiança no prompt",
    choice: "Resolução determinística por chunk_id",
    alternative: "Pedir ao LLM para escrever nome do PDF e página",
    rationale:
      "O modelo devolve apenas IDs de chunks. Documento, página e trecho de até 300 caracteres são extraídos do chunk recuperado no Postgres; IDs inexistentes são descartados e ausência de citações força recusa.",
    sourcePath: "app/agent/guardrails.py",
  },
  {
    title: "LangGraph vs. loop manual de tool calling",
    choice: "StateGraph explícito com fallback para SimpleRAG",
    alternative: "While loop ad-hoc ou RAG fixo sem ferramentas",
    rationale:
      "Modela de forma declarativa o ciclo act → tools, acumula evidências deduplicadas por chunk_id, impõe parada determinística em AGENT_MAX_STEPS=5 e isola a redação final estruturada; modelos free sem tools caem para SimpleRAG.",
    sourcePath: "app/agent/graph.py",
  },
  {
    title: "Release fixa do corpus vs. URLs de origem",
    choice: "Tag corpus-2026-12 + manifest.lock.json (SHA-256)",
    alternative: "Baixar sempre direto das gestoras",
    rationale:
      "Várias lâminas usam URLs rolling que mudam todo mês. Fixar os 17 PDFs em uma release do GitHub e validar o hash SHA-256 preserva a correspondência exata de páginas do golden set e da avaliação.",
    sourcePath: "scripts/download_docs.py",
  },
];

export interface LimitationItem {
  title: string;
  impact: string;
  codeReference: string;
}

export const KNOWN_LIMITATIONS: LimitationItem[] = [
  {
    title: "Ausência de OCR para PDFs escaneados",
    impact:
      "parse_pdf extrai apenas texto embutido via PyMuPDF. Páginas exclusivamente em imagem resultam em texto vazio, são descartadas com log pdf_pages_without_text e ficam invisíveis para busca.",
    codeReference: "app/ingestion/parser.py",
  },
  {
    title: "Tabelas financeiras extraídas de forma linear",
    impact:
      "A extração usa page.get_text('text'), sem reconstrução estrutural de colunas. Em lâminas com tabelas densas de rentabilidade mensal ou composição da carteira, células podem perder o alinhamento visual.",
    codeReference: "app/ingestion/parser.py",
  },
  {
    title: "Cobertura restrita aos 17 documentos do manifesto",
    impact:
      "Perguntas sobre fundos ausentes do corpus ou competências posteriores a corpus-2026-12 devem resultar em recusa. Informes mensais de FIIs existem apenas como XML no Fundos.NET e não compõem o manifesto.",
    codeReference: "data/manifest.yaml",
  },
  {
    title: "Degradação funcional em modelos gratuitos sem tool calling",
    impact:
      "Quando o provedor rejeita tools, ToolFallbackAnswerer cai para SimpleRAG (uma única busca vetorial/híbrida sem compare_funds nem calc), reduzindo a capacidade em perguntas multi-fundo e de cálculo.",
    codeReference: "app/agent/fallback.py",
  },
  {
    title: "Aproximações nos cálculos financeiros e rate limit em memória",
    impact:
      "net_return_after_admin_fee aproxima desconto anual composto em vez de provisão diária em 252 d.u.; performance_fee não modela linha d'água (high-water mark); e AskRateLimiter armazena contadores na memória de cada processo.",
    codeReference: "app/agent/finance.py",
  },
];

export const CODE_SNIPPETS = {
  chunker: `def chunk_pages(
    doc_id: str,
    pages: list[Page],
    max_tokens: int = 500,
    overlap: int = 80,
    tokenizer: Tokenizer | None = None,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for page in pages:
        # Cada página é processada isoladamente; o chunk nunca cruza fronteira
        for text in _chunk_page(page.text, max_tokens, overlap, tok):
            index = len(chunks)
            chunks.append(
                Chunk(
                    chunk_id=f"{doc_id}:{page.page_number}:{index}",
                    doc_id=doc_id,
                    page_number=page.page_number,
                    chunk_index=index,
                    text=text,
                    token_count=_count(tok, text),
                )
            )
    return chunks`,
  rrf: `def rrf_fuse(
    result_lists: list[list[RetrievedChunk]],
    k_rrf: int = 60,
    weights: list[float] | None = None,
) -> list[RetrievedChunk]:
    for weight, results in zip(weights, result_lists, strict=True):
        seen_in_list: set[str] = set()
        for rank, chunk in enumerate(results, start=1):
            if chunk.chunk_id in seen_in_list:
                continue
            seen_in_list.add(chunk.chunk_id)
            scores[chunk.chunk_id] = (
                scores.get(chunk.chunk_id, 0.0) + weight / (k_rrf + rank)
            )`,
  guardrail: `def finalize_answer(
    answer: str | None,
    cited_ids: Sequence[str],
    refused: bool,
    chunks: Sequence[RetrievedChunk],
) -> AskResponse:
    if answer is None or refused:
        return refusal()
    # Documento, página e snippet (300 chars) sempre vêm dos chunks reais
    citations = build_citations(cited_ids, chunks)
    if not citations:
        return refusal()
    return AskResponse(answer=answer, citations=citations, refused=False)`,
};

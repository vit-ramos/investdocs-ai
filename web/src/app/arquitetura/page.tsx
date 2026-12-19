import type { Metadata } from "next";
import Link from "next/link";
import { ArrowLeft, KeyRound, ShieldAlert, ShieldCheck } from "lucide-react";
import { PageSection } from "@/components/PageSection";
import { AgentGraphDiagram } from "@/components/architecture/AgentGraphDiagram";
import { ArchitectureToc } from "@/components/architecture/ArchitectureToc";
import { CodeBlock } from "@/components/architecture/CodeBlock";
import { FlowDiagram } from "@/components/architecture/FlowDiagram";
import { GithubFileLink } from "@/components/architecture/GithubFileLink";
import { HybridRetrievalDiagram } from "@/components/architecture/HybridRetrievalDiagram";
import { InfraDiagram } from "@/components/architecture/InfraDiagram";
import { IngestionDiagram } from "@/components/architecture/IngestionDiagram";
import { ResultsTable } from "@/components/architecture/ResultsTable";
import {
  AGENT_TOOLS,
  ARCHITECTURE_SECTIONS,
  ARCHITECTURE_TRADEOFFS,
  CODE_SNIPPETS,
  KNOWN_LIMITATIONS,
} from "@/content/architecture";

export const metadata: Metadata = {
  title: "Arquitetura",
  description:
    "Detalhamento técnico ponta a ponta do sistema RAG do InvestDocs AI: ingestão, busca híbrida com RRF, agente LangGraph, guardrails, observabilidade, avaliação e deploy.",
};

function KeyValueGrid({
  items,
}: {
  items: { label: string; value: string; note?: string }[];
}) {
  return (
    <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {items.map((item) => (
        <div
          key={item.label}
          className="rounded-xl border border-line bg-surface p-3.5"
        >
          <dt className="text-[11px] font-semibold tracking-wider text-ink-muted uppercase">
            {item.label}
          </dt>
          <dd className="mt-1 font-mono text-sm font-semibold text-ink">
            {item.value}
          </dd>
          {item.note && (
            <p className="mt-1 text-xs leading-relaxed text-ink-muted">
              {item.note}
            </p>
          )}
        </div>
      ))}
    </dl>
  );
}

export default function ArquiteturaPage() {
  return (
    <div className="space-y-10">
      <PageSection
        id="arquitetura-topo"
        eyebrow="Engenharia de RAG · Código em produção"
        title="Arquitetura do InvestDocs AI"
        description="Como o sistema ingere documentos públicos de fundos de investimento brasileiros, recupera trechos com busca híbrida, orquestra ferramentas com LangGraph e impõe citações verificáveis — fiel à implementação real."
        headingLevel="h1"
      >
        <div className="flex flex-wrap items-center gap-3 text-xs text-ink-muted">
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface px-3 py-1.5 font-medium text-ink transition-colors hover:border-line-strong hover:text-accent-text"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Testar consulta ao vivo</span>
          </Link>
          <GithubFileLink path="app/core/config.py" label="app/core/config.py" />
          <GithubFileLink path=".env.example" label=".env.example" />
          <GithubFileLink path="SPEC.md" label="SPEC.md" />
        </div>
      </PageSection>

      <div className="mx-auto w-full max-w-5xl px-4 sm:px-6 lg:grid lg:grid-cols-[216px_minmax(0,1fr)] lg:items-start lg:gap-8">
        <ArchitectureToc sections={ARCHITECTURE_SECTIONS} />

        <div className="min-w-0 space-y-14">
          {/* 01. Visão geral */}
          <PageSection
            id="visao-geral"
            contained={false}
            eyebrow="01 · Visão geral"
            title="O problema e as garantias do sistema"
            description="Lâminas, regulamentos e informes mensais concentram regras críticas em PDFs densos, com siglas, CNPJs, prazos de cotização e tabelas numéricas. Um LLM sem ancoragem alucina taxas ou inventa referências bibliográficas."
          >
            <div className="space-y-6">
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="rounded-2xl border border-line bg-surface p-4">
                  <div className="flex items-center gap-2 text-sm font-semibold text-ink">
                    <ShieldCheck
                      className="h-4 w-4 text-accent-text"
                      aria-hidden="true"
                    />
                    <span>Sempre cita fonte verificável</span>
                  </div>
                  <p className="mt-2 text-xs leading-relaxed text-ink-muted sm:text-sm">
                    O modelo nunca escreve o nome do arquivo nem o número da
                    página: ele retorna apenas{" "}
                    <code className="font-mono text-xs text-ink">
                      cited_chunk_ids
                    </code>
                    . O backend resolve documento, página física (1-based) e
                    trecho de até 300 caracteres direto dos chunks reais do
                    PostgreSQL.
                  </p>
                </div>

                <div className="rounded-2xl border border-line bg-surface p-4">
                  <div className="flex items-center gap-2 text-sm font-semibold text-ink">
                    <ShieldAlert
                      className="h-4 w-4 text-warn-text"
                      aria-hidden="true"
                    />
                    <span>Recusa sem evidência ou conselho pessoal</span>
                  </div>
                  <p className="mt-2 text-xs leading-relaxed text-ink-muted sm:text-sm">
                    Pedidos de recomendação pessoal são bloqueados antes do
                    retrieval. Se nenhum chunk passar do corte ou se sobrarem
                    zero citações válidas após a filtragem, a resposta vira
                    recusa padrão em português.
                  </p>
                </div>
              </div>

              <FlowDiagram />
            </div>
          </PageSection>

          {/* 02. Ingestão */}
          <PageSection
            id="ingestao"
            contained={false}
            eyebrow="02 · Ingestão"
            title="PDF → páginas → limpeza → chunks → embeddings → Postgres"
            description="A ingestão garante reprodutibilidade do corpus e rastreabilidade exata até a página física do PDF."
          >
            <div className="space-y-6">
              <IngestionDiagram />

              <KeyValueGrid
                items={[
                  {
                    label: "Corpus fixado",
                    value: "17 PDFs · corpus-2026-12",
                    note: "Baixados via scripts/download_docs.py e validados por SHA-256 em data/manifest.lock.json.",
                  },
                  {
                    label: "Tamanho e overlap",
                    value: "500 tokens · overlap 80",
                    note: "Contados com tiktoken (cl100k_base); parâmetros configuráveis na chamada de ingestão.",
                  },
                  {
                    label: "Dimensão do vetor",
                    value: "vector(1536) fixo",
                    note: "Padrão text-embedding-3-small (EMBEDDING_DIM=1536, configurável, fixado na migration).",
                  },
                ]}
              />

              <div className="space-y-3 rounded-2xl border border-line bg-surface p-4 sm:p-5">
                <h3 className="text-sm font-semibold text-ink">
                  Por que o chunk nunca cruza fronteira de página?
                </h3>
                <p className="text-sm leading-relaxed text-ink-muted">
                  Em{" "}
                  <code className="font-mono text-xs text-ink">
                    app/ingestion/chunker.py
                  </code>
                  , cada página extraída pelo PyMuPDF (
                  <code className="font-mono text-xs text-ink">
                    parse_pdf
                  </code>
                  ) é fatiada de forma isolada. Se um chunk cruzasse duas
                  páginas, uma citação apontaria para uma página onde parte da
                  evidência não está. Mantendo cada chunk dentro de uma única
                  página e atribuindo ID determinístico{" "}
                  <code className="font-mono text-xs text-ink">
                    {"{doc_id}:{page_number}:{chunk_index}"}
                  </code>
                  , qualquer número citado pode ser auditado no PDF original.
                </p>
                <ul className="list-disc space-y-1.5 pl-5 text-xs leading-relaxed text-ink-muted sm:text-sm">
                  <li>
                    <strong className="text-ink">Limpeza antes do split:</strong>{" "}
                    normaliza espaços, remove linhas repetidas nas 6 primeiras ou
                    6 últimas linhas quando aparecem em mais de 50% das páginas
                    (documentos com &ge; 3 páginas, normalizando dígitos como{" "}
                    <em>&ldquo;Página 3 de 10&rdquo;</em>) e religa palavras
                    hifenizadas em quebra de linha.
                  </li>
                  <li>
                    <strong className="text-ink">Hierarquia de quebra:</strong>{" "}
                    tenta preservar parágrafos (<code className="font-mono text-xs">\n\n</code>
                    ), depois sentenças (respeitando abreviações como{" "}
                    <code className="font-mono text-xs">art.</code>,{" "}
                    <code className="font-mono text-xs">nº</code>,{" "}
                    <code className="font-mono text-xs">s.a.</code> e decimais
                    como <code className="font-mono text-xs">0,80%</code>) e só
                    então aplica janela de{" "}
                    <code className="font-mono text-xs">max_tokens - overlap</code>{" "}
                    tokens.
                  </li>
                  <li>
                    <strong className="text-ink">Atomicidade e idempotência:</strong>{" "}
                    <code className="font-mono text-xs">ingest_file</code> calcula
                    todos os embeddings antes de abrir a transação no banco; se o
                    mesmo <code className="font-mono text-xs">sha256</code> já
                    estiver gravado para aquele{" "}
                    <code className="font-mono text-xs">doc_id</code>, o arquivo
                    é ignorado.
                  </li>
                </ul>
              </div>

              <CodeBlock
                title="Chunking isolado por página"
                filePath="app/ingestion/chunker.py"
                language="python"
                code={CODE_SNIPPETS.chunker}
              />

              <div className="flex flex-wrap gap-2">
                <GithubFileLink path="app/ingestion/parser.py" />
                <GithubFileLink path="app/ingestion/pipeline.py" />
                <GithubFileLink path="scripts/download_docs.py" />
                <GithubFileLink path="data/manifest.yaml" />
              </div>
            </div>
          </PageSection>

          {/* 03. Busca híbrida */}
          <PageSection
            id="busca-hibrida"
            contained={false}
            eyebrow="03 · Retrieval"
            title="Busca híbrida (pgvector + lexical) com fusão RRF e rerank"
            description="Documentos financeiros misturam linguagem natural com identificadores exatos. Combinar busca densa e busca lexical no mesmo PostgreSQL evita perder termos literais como CNPJ, CDI, RCVM 175 ou códigos de FIIs."
          >
            <div className="space-y-6">
              <HybridRetrievalDiagram />

              <KeyValueGrid
                items={[
                  {
                    label: "Índice vetorial",
                    value: "HNSW · vector_cosine_ops",
                    note: "Score = 1 - cosine_distance sobre Vector(1536).",
                  },
                  {
                    label: "Índice lexical",
                    value: "GIN · tsvector portuguese",
                    note: "websearch_to_tsquery('portuguese') + ts_rank_cd (chamado de BM25Retriever por convenção).",
                  },
                  {
                    label: "Fusão e top-k",
                    value: "RRF k=60 · top_k=8",
                    note: "Candidatos por retriever: max(k * 3, 20). RETRIEVAL_TOP_K configurável (1–50).",
                  },
                ]}
              />

              <div className="grid gap-4 sm:grid-cols-2">
                <div className="rounded-2xl border border-line bg-surface p-4">
                  <h3 className="text-sm font-semibold text-ink">
                    Fórmula da fusão RRF
                  </h3>
                  <p className="mt-2 rounded-lg bg-surface-muted px-3 py-2 font-mono text-xs text-accent-text">
                    score(c) = Σ weight_i / (k_rrf + rank_i)
                  </p>
                  <p className="mt-2 text-xs leading-relaxed text-ink-muted sm:text-sm">
                    Com <code className="font-mono text-xs">k_rrf = 60</code> e
                    pesos padrão iguais (<code className="font-mono text-xs">1.0</code>),
                    um chunk bem posicionado nos dois rankings soma contribuições
                    dos dois lados, enquanto empates são resolvidos pelo melhor
                    rank individual e por{" "}
                    <code className="font-mono text-xs">chunk_id</code>.
                  </p>
                </div>

                <div className="rounded-2xl border border-line bg-surface p-4">
                  <h3 className="text-sm font-semibold text-ink">
                    Reranking opcional
                  </h3>
                  <p className="mt-2 text-xs leading-relaxed text-ink-muted sm:text-sm">
                    Controlado por{" "}
                    <code className="font-mono text-xs text-ink">RERANKER</code>{" "}
                    (padrão{" "}
                    <code className="font-mono text-xs text-ink">none</code>;
                    configurável para{" "}
                    <code className="font-mono text-xs text-ink">bge</code> ou{" "}
                    <code className="font-mono text-xs text-ink">cohere</code>).
                    O modo <code className="font-mono text-xs">bge</code> usa{" "}
                    <code className="font-mono text-xs">
                      BAAI/bge-reranker-base
                    </code>{" "}
                    local em executor de thread; o modo{" "}
                    <code className="font-mono text-xs">cohere</code> usa{" "}
                    <code className="font-mono text-xs">
                      rerank-multilingual-v3.0
                    </code>
                    .
                  </p>
                </div>
              </div>

              <CodeBlock
                title="Reciprocal Rank Fusion (RRF)"
                filePath="app/retrieval/hybrid.py"
                language="python"
                code={CODE_SNIPPETS.rrf}
              />

              <div className="flex flex-wrap gap-2">
                <GithubFileLink path="app/core/migrations/versions/0001_initial.py" />
                <GithubFileLink path="app/retrieval/vector.py" />
                <GithubFileLink path="app/retrieval/bm25.py" />
                <GithubFileLink path="app/retrieval/rerank.py" />
                <GithubFileLink path="app/retrieval/factory.py" />
              </div>
            </div>
          </PageSection>

          {/* 04. Agente */}
          <PageSection
            id="agente"
            contained={false}
            eyebrow="04 · Agente"
            title="Grafo LangGraph, tools e fallback para SimpleRAG"
            description="No modo padrão (AGENT_MODE=graph, configurável para simple), um StateGraph decide quantas buscas ou cálculos realizar antes de redigir a resposta estruturada."
          >
            <div className="space-y-6">
              <AgentGraphDiagram />

              <div className="space-y-3">
                <h3 className="text-sm font-semibold text-ink">
                  As três tools disponíveis para o nó{" "}
                  <code className="font-mono text-xs">act</code>
                </h3>
                <div className="grid gap-4">
                  {AGENT_TOOLS.map((tool) => (
                    <div
                      key={tool.name}
                      className="rounded-2xl border border-line bg-surface p-4"
                    >
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <h4 className="font-mono text-sm font-bold text-accent-text">
                          {tool.name}
                        </h4>
                        <code className="font-mono text-[11px] text-ink-muted">
                          {tool.signature}
                        </code>
                      </div>
                      <p className="mt-2 text-xs leading-relaxed text-ink-muted sm:text-sm">
                        {tool.purpose}
                      </p>
                      <div className="mt-3 rounded-lg border border-line bg-surface-muted/60 px-3 py-2 text-xs">
                        <span className="font-semibold text-ink">
                          Exemplo de pergunta:
                        </span>{" "}
                        <span className="text-ink-muted italic">
                          &ldquo;{tool.exampleQuestion}&rdquo;
                        </span>
                      </div>
                      <p className="mt-2 font-mono text-[11px] text-ink-muted">
                        {tool.details}
                      </p>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-2xl border border-line bg-surface p-4 sm:p-5">
                <h3 className="text-sm font-semibold text-ink">
                  Limite de passos e fallback automático
                </h3>
                <p className="mt-2 text-xs leading-relaxed text-ink-muted sm:text-sm">
                  O grafo limita a execução em{" "}
                  <code className="font-mono text-xs text-ink">
                    AGENT_MAX_STEPS=5
                  </code>{" "}
                  (configurável entre 1 e 20, com{" "}
                  <code className="font-mono text-xs text-ink">
                    recursion_limit = 2 * max_steps + 5
                  </code>
                  ). Se o modelo continuar chamando ferramentas ao atingir o
                  limite, o roteador desvia para{" "}
                  <code className="font-mono text-xs">limit</code> e devolve a
                  recusa padrão. Quando{" "}
                  <code className="font-mono text-xs">LLM_PROVIDER</code> não é{" "}
                  <code className="font-mono text-xs">openai</code>, o{" "}
                  <code className="font-mono text-xs">
                    ToolFallbackAnswerer
                  </code>{" "}
                  envolve o grafo: se o provedor rejeitar{" "}
                  <code className="font-mono text-xs">tools</code> (
                  <code className="font-mono text-xs">
                    ToolsNotSupportedError
                  </code>
                  ), degrada para{" "}
                  <code className="font-mono text-xs">SimpleRAG</code> (uma única
                  busca + uma chamada estruturada) nas requisições seguintes.
                </p>
              </div>

              <div className="flex flex-wrap gap-2">
                <GithubFileLink path="app/agent/graph.py" />
                <GithubFileLink path="app/agent/tools.py" />
                <GithubFileLink path="app/agent/finance.py" />
                <GithubFileLink path="app/agent/simple_rag.py" />
                <GithubFileLink path="app/agent/fallback.py" />
              </div>
            </div>
          </PageSection>

          {/* 05. Guardrail e citações */}
          <PageSection
            id="guardrail-citacoes"
            contained={false}
            eyebrow="05 · Confiabilidade"
            title="Guardrail de recusa e validação determinística de citações"
            description="As cinco regras de app/agent/guardrails.py valem igualmente para o GraphAgent e para o SimpleRAG."
          >
            <div className="space-y-6">
              <ol className="grid gap-3 sm:grid-cols-2">
                <li className="rounded-xl border border-line bg-surface p-4">
                  <span className="font-mono text-xs font-bold text-accent-text">
                    Regra 1 · Filtro pré-retrieval
                  </span>
                  <p className="mt-1.5 text-xs leading-relaxed text-ink-muted sm:text-sm">
                    <code className="font-mono text-xs text-ink">
                      GuardedAnswerer
                    </code>{" "}
                    normaliza a pergunta (NFKD sem acentos) e detecta pedidos de
                    recomendação pessoal (&ldquo;devo investir?&rdquo;,
                    &ldquo;qual o melhor fundo?&rdquo;) antes de consultar o
                    banco.
                  </p>
                </li>
                <li className="rounded-xl border border-line bg-surface p-4">
                  <span className="font-mono text-xs font-bold text-accent-text">
                    Regra 2 · Corte de evidência
                  </span>
                  <p className="mt-1.5 text-xs leading-relaxed text-ink-muted sm:text-sm">
                    <code className="font-mono text-xs text-ink">
                      has_enough_evidence
                    </code>{" "}
                    exige ao menos 1 chunk recuperado e score máximo &ge;{" "}
                    <code className="font-mono text-xs text-ink">
                      MIN_EVIDENCE_SCORE
                    </code>{" "}
                    (padrão{" "}
                    <code className="font-mono text-xs text-ink">0.0</code>,
                    desabilitado até calibração).
                  </p>
                </li>
                <li className="rounded-xl border border-line bg-surface p-4">
                  <span className="font-mono text-xs font-bold text-accent-text">
                    Regra 3 · Whitelist de chunk_id
                  </span>
                  <p className="mt-1.5 text-xs leading-relaxed text-ink-muted sm:text-sm">
                    <code className="font-mono text-xs text-ink">
                      build_citations
                    </code>{" "}
                    aceita apenas IDs presentes em{" "}
                    <code className="font-mono text-xs text-ink">
                      AgentState.chunks
                    </code>{" "}
                    (ou no resultado do retriever). IDs inventados pelo LLM são
                    descartados e logados em{" "}
                    <code className="font-mono text-xs">
                      guardrail_dropped_citations
                    </code>
                    .
                  </p>
                </li>
                <li className="rounded-xl border border-line bg-surface p-4">
                  <span className="font-mono text-xs font-bold text-accent-text">
                    Regra 4 · Zero citações = recusa
                  </span>
                  <p className="mt-1.5 text-xs leading-relaxed text-ink-muted sm:text-sm">
                    Se o parse estruturado falhar, o modelo marcar{" "}
                    <code className="font-mono text-xs text-ink">
                      refused=true
                    </code>{" "}
                    ou nenhuma citação válida sobrar,{" "}
                    <code className="font-mono text-xs text-ink">
                      finalize_answer
                    </code>{" "}
                    devolve a mensagem fixa{" "}
                    <code className="font-mono text-xs">REFUSAL_MESSAGE</code>.
                  </p>
                </li>
              </ol>

              <CodeBlock
                title="Validação final e construção de citações"
                filePath="app/agent/guardrails.py"
                language="python"
                code={CODE_SNIPPETS.guardrail}
              />
            </div>
          </PageSection>

          {/* 06. Observabilidade */}
          <PageSection
            id="observabilidade"
            contained={false}
            eyebrow="06 · Observabilidade"
            title="Estrutura de um trace no Langfuse e logs JSON"
            description="A telemetria usa wrappers transparentes (TracedLLMClient, TracedRetriever, TracedReranker) e ContextVar; falhas no backend de tracing são capturadas e nunca quebram /ask."
          >
            <div className="space-y-4">
              <div className="overflow-hidden rounded-2xl border border-line bg-surface">
                <table className="w-full border-collapse text-left text-xs sm:text-sm">
                  <thead>
                    <tr className="border-b border-line bg-surface-muted/50 text-[11px] font-semibold tracking-wider text-ink-muted uppercase">
                      <th className="px-4 py-2.5">Observação</th>
                      <th className="px-4 py-2.5">Tipo</th>
                      <th className="px-4 py-2.5">Campos registrados</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    <tr>
                      <td className="px-4 py-3 font-mono text-xs font-semibold text-ink">
                        ask (raiz)
                      </td>
                      <td className="px-4 py-3 font-mono text-xs text-accent-text">
                        span
                      </td>
                      <td className="px-4 py-3 text-xs text-ink-muted">
                        <code className="font-mono">question</code>,{" "}
                        <code className="font-mono">fund_ids</code>,{" "}
                        <code className="font-mono">request_id</code>,{" "}
                        <code className="font-mono">refused</code>, contagem de
                        citações e <code className="font-mono">trace_id</code>{" "}
                        devolvido no JSON de resposta.
                      </td>
                    </tr>
                    <tr>
                      <td className="px-4 py-3 font-mono text-xs font-semibold text-ink">
                        retrieval / Vector / BM25
                      </td>
                      <td className="px-4 py-3 font-mono text-xs text-accent-text">
                        retriever
                      </td>
                      <td className="px-4 py-3 text-xs text-ink-muted">
                        <code className="font-mono">query</code>,{" "}
                        <code className="font-mono">k</code>,{" "}
                        <code className="font-mono">fund_ids</code>, total de
                        chunks e <code className="font-mono">top_scores</code>{" "}
                        dos 5 primeiros.
                      </td>
                    </tr>
                    <tr>
                      <td className="px-4 py-3 font-mono text-xs font-semibold text-ink">
                        rerank
                      </td>
                      <td className="px-4 py-3 font-mono text-xs text-accent-text">
                        span
                      </td>
                      <td className="px-4 py-3 text-xs text-ink-muted">
                        Quantidade de candidatos,{" "}
                        <code className="font-mono">top_n</code> e novos{" "}
                        <code className="font-mono">top_scores</code>.
                      </td>
                    </tr>
                    <tr>
                      <td className="px-4 py-3 font-mono text-xs font-semibold text-ink">
                        tool:&lt;nome&gt;
                      </td>
                      <td className="px-4 py-3 font-mono text-xs text-accent-text">
                        tool
                      </td>
                      <td className="px-4 py-3 text-xs text-ink-muted">
                        Argumentos e saída serializada da tool (
                        <code className="font-mono">search_docs</code>,{" "}
                        <code className="font-mono">compare_funds</code> ou{" "}
                        <code className="font-mono">calc</code>).
                      </td>
                    </tr>
                    <tr>
                      <td className="px-4 py-3 font-mono text-xs font-semibold text-ink">
                        llm.complete
                      </td>
                      <td className="px-4 py-3 font-mono text-xs text-accent-text">
                        generation
                      </td>
                      <td className="px-4 py-3 text-xs text-ink-muted">
                        <code className="font-mono">provider</code>,{" "}
                        <code className="font-mono">model</code>,{" "}
                        <code className="font-mono">usage_details</code>{" "}
                        (input/output tokens) e{" "}
                        <code className="font-mono">cost_details</code> em USD
                        via tabela embutida +{" "}
                        <code className="font-mono">LLM_PRICES</code> (modelos{" "}
                        <code className="font-mono">:free</code> e Gemini free
                        tier = 0).
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>

              <div className="flex flex-wrap gap-2">
                <GithubFileLink path="app/core/tracing.py" />
                <GithubFileLink path="app/core/logging.py" />
                <GithubFileLink path="app/api/main.py" />
              </div>
            </div>
          </PageSection>

          {/* 07. Avaliação */}
          <PageSection
            id="avaliacao"
            contained={false}
            eyebrow="07 · Avaliação"
            title="Conjuntos de teste, métricas e tabela de resultados"
            description="A qualidade do retrieval, da geração e do guardrail de recusa é medida separadamente com conjuntos anotados por página física do PDF."
          >
            <div className="space-y-6">
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="rounded-2xl border border-line bg-surface p-4">
                  <h3 className="text-sm font-semibold text-ink">
                    Conjuntos de dados
                  </h3>
                  <ul className="mt-2 list-disc space-y-1.5 pl-4 text-xs leading-relaxed text-ink-muted sm:text-sm">
                    <li>
                      <strong className="text-ink">Golden set:</strong> 50–100
                      perguntas manuais (~60%{" "}
                      <code className="font-mono text-xs">factual</code>, ~20%{" "}
                      <code className="font-mono text-xs">comparison</code>, ~20%{" "}
                      <code className="font-mono text-xs">calc</code>) com{" "}
                      <code className="font-mono text-xs">sources</code>{" "}
                      apontando para arquivo e páginas exatas.
                    </li>
                    <li>
                      <strong className="text-ink">Adversarial:</strong> 20–30
                      perguntas sem resposta no corpus (fundos ausentes,
                      períodos fora da cobertura) ou recomendações pessoais.
                    </li>
                  </ul>
                </div>

                <div className="rounded-2xl border border-line bg-surface p-4">
                  <h3 className="text-sm font-semibold text-ink">
                    Como as métricas são calculadas
                  </h3>
                  <ul className="mt-2 list-disc space-y-1.5 pl-4 text-xs leading-relaxed text-ink-muted sm:text-sm">
                    <li>
                      <strong className="text-ink">
                        hit@k / source_recall@k / MRR:
                      </strong>{" "}
                      calculados em{" "}
                      <code className="font-mono text-xs">eval/metrics.py</code>{" "}
                      conferindo se <code className="font-mono text-xs">filename</code>{" "}
                      e <code className="font-mono text-xs">page_number</code>{" "}
                      cobrem as fontes esperadas.
                    </li>
                    <li>
                      <strong className="text-ink">Ragas + Juiz LLM:</strong>{" "}
                      <code className="font-mono text-xs">ragas_eval.py</code>{" "}
                      mede fidelidade/relevância/precisão;{" "}
                      <code className="font-mono text-xs">refusal_eval.py</code>{" "}
                      computa matriz de confusão e audita se respostas não
                      recusadas são sustentadas pelas citações.
                    </li>
                  </ul>
                </div>
              </div>

              <ResultsTable />

              <div className="flex flex-wrap gap-2">
                <GithubFileLink path="eval/datasets/README.md" />
                <GithubFileLink path="eval/metrics.py" />
                <GithubFileLink path="eval/run_experiments.py" />
                <GithubFileLink path="eval/ragas_eval.py" />
                <GithubFileLink path="eval/refusal_eval.py" />
                <GithubFileLink path="eval/thresholds.yaml" />
                <GithubFileLink path="eval/load/locustfile.py" />
              </div>
            </div>
          </PageSection>

          {/* 08. Infra e deploy */}
          <PageSection
            id="infra-deploy"
            contained={false}
            eyebrow="08 · Infraestrutura e deploy"
            title="Vercel (proxy) → API no Railway → Postgres pgvector e provedores"
            description="O frontend separa o tráfego público da URL interna da API via Route Handlers Next.js, enquanto os provedores de LLM e embedding podem ser combinados livremente."
          >
            <div className="space-y-6">
              <InfraDiagram />

              <div className="grid gap-4 sm:grid-cols-2">
                <div className="rounded-2xl border border-line bg-surface p-4">
                  <h3 className="text-sm font-semibold text-ink">
                    Segurança e operação da API
                  </h3>
                  <ul className="mt-2 list-disc space-y-1.5 pl-4 text-xs leading-relaxed text-ink-muted sm:text-sm">
                    <li>
                      <strong className="text-ink">Docker multi-stage:</strong>{" "}
                      <code className="font-mono text-xs">python:3.12-slim</code>{" "}
                      + <code className="font-mono text-xs">uv</code>, rodando
                      como usuário não-root{" "}
                      <code className="font-mono text-xs">app</code> e
                      executando <code className="font-mono text-xs">alembic upgrade head</code>{" "}
                      antes do Uvicorn.
                    </li>
                    <li>
                      <strong className="text-ink">Rate limit por IP:</strong>{" "}
                      <code className="font-mono text-xs">
                        ASK_RATE_LIMIT=10/minute
                      </code>{" "}
                      lendo cabeçalhos do Railway quando{" "}
                      <code className="font-mono text-xs">
                        TRUST_RAILWAY_PROXY=true
                      </code>
                      .
                    </li>
                    <li>
                      <strong className="text-ink">Proteção SSRF no /ingest:</strong>{" "}
                      <code className="font-mono text-xs">
                        PublicPDFTransport
                      </code>{" "}
                      resolve DNS antes da conexão (inclusive após redirects) e
                      bloqueia IPs privados/reservados.
                    </li>
                  </ul>
                </div>

                <div className="rounded-2xl border border-line bg-surface p-4">
                  <h3 className="text-sm font-semibold text-ink">
                    Provedores independentes de LLM e embeddings
                  </h3>
                  <ul className="mt-2 list-disc space-y-1.5 pl-4 text-xs leading-relaxed text-ink-muted sm:text-sm">
                    <li>
                      <strong className="text-ink">LLM_PROVIDER:</strong>{" "}
                      <code className="font-mono text-xs">openai</code> (padrão{" "}
                      <code className="font-mono text-xs">gpt-4o-mini</code>),{" "}
                      <code className="font-mono text-xs">openrouter</code> (
                      <code className="font-mono text-xs">
                        openai/gpt-oss-120b:free
                      </code>
                      ) ou <code className="font-mono text-xs">gemini</code> (
                      <code className="font-mono text-xs">
                        gemini-2.5-flash-lite
                      </code>
                      ).
                    </li>
                    <li>
                      <strong className="text-ink">EMBEDDING_PROVIDER:</strong>{" "}
                      <code className="font-mono text-xs">openai</code> (
                      <code className="font-mono text-xs">
                        text-embedding-3-small
                      </code>
                      ), <code className="font-mono text-xs">gemini</code> (
                      <code className="font-mono text-xs">
                        gemini-embedding-001
                      </code>{" "}
                      normalizado para 1536) ou{" "}
                      <code className="font-mono text-xs">local</code> (
                      <code className="font-mono text-xs">fastembed</code> 384
                      dims com zero-padding para 1536).
                    </li>
                    <li>
                      <strong className="text-ink">Regra de ouro:</strong>{" "}
                      trocar de provedor de embedding exige reingerir todos os
                      documentos.
                    </li>
                  </ul>
                </div>
              </div>

              <div className="flex flex-wrap gap-2">
                <GithubFileLink path="docs/deploy.md" />
                <GithubFileLink path="docs/providers.md" />
                <GithubFileLink path="app/core/providers.py" />
                <GithubFileLink path="app/api/rate_limit.py" />
                <GithubFileLink path="app/api/ssrf.py" />
                <GithubFileLink path="infra/Dockerfile" />
                <GithubFileLink path="infra/railway.toml" />
              </div>
            </div>
          </PageSection>

          {/* 09. Decisões e trade-offs */}
          <PageSection
            id="decisoes-tradeoffs"
            contained={false}
            eyebrow="09 · Decisões e trade-offs"
            title="Escolhas técnicas e o que foi descartado"
          >
            <div className="grid gap-4">
              {ARCHITECTURE_TRADEOFFS.map((item) => (
                <article
                  key={item.title}
                  className="rounded-2xl border border-line bg-surface p-4 sm:p-5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold text-ink">
                      {item.title}
                    </h3>
                    <GithubFileLink path={item.sourcePath} />
                  </div>
                  <div className="mt-2 flex flex-wrap gap-2 text-xs">
                    <span className="rounded-md bg-accent-soft px-2 py-0.5 font-medium text-accent-text">
                      Escolha: {item.choice}
                    </span>
                    <span className="rounded-md bg-surface-muted px-2 py-0.5 text-ink-muted">
                      Alternativa: {item.alternative}
                    </span>
                  </div>
                  <p className="mt-2.5 text-xs leading-relaxed text-ink-muted sm:text-sm">
                    {item.rationale}
                  </p>
                </article>
              ))}
            </div>
          </PageSection>

          {/* 10. Limitações conhecidas */}
          <PageSection
            id="limitacoes"
            contained={false}
            eyebrow="10 · Limitações conhecidas"
            title="O que o sistema ainda não resolve"
            description="Transparência sobre restrições reais verificadas no código."
          >
            <div className="grid gap-3 sm:grid-cols-2">
              {KNOWN_LIMITATIONS.map((limitation) => (
                <div
                  key={limitation.title}
                  className="rounded-2xl border border-line bg-surface p-4"
                >
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="text-sm font-semibold text-ink">
                      {limitation.title}
                    </h3>
                  </div>
                  <p className="mt-2 text-xs leading-relaxed text-ink-muted sm:text-sm">
                    {limitation.impact}
                  </p>
                  <div className="mt-3">
                    <GithubFileLink path={limitation.codeReference} />
                  </div>
                </div>
              ))}
            </div>
          </PageSection>

          {/* 11. Modos de uso (demo e BYOK) */}
          <PageSection
            id="modos-de-uso"
            contained={false}
            eyebrow="11 · Modos de uso (demo e BYOK)"
            title="Demo sem chave ou com a sua própria chave"
          >
            <div className="rounded-2xl border border-line-strong bg-surface p-5 sm:p-6">
              <div className="flex items-center gap-2.5">
                <span className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-accent-soft text-accent-text">
                  <KeyRound className="h-4 w-4" aria-hidden="true" />
                </span>
                <h3 className="text-sm font-semibold text-ink">
                  Dois modos no mesmo <code className="font-mono">/ask</code>
                </h3>
              </div>
              <ul className="mt-3 list-disc space-y-2 pl-5 text-xs leading-relaxed text-ink-muted sm:text-sm">
                <li>
                  <strong className="text-ink">Demo (padrão):</strong> usa a chave
                  do servidor, sem pedir nada ao visitante. Tem limite por IP e uma
                  cota diária global (<code className="font-mono">DEMO_DAILY_LIMIT</code>),
                  contada de forma atômica no Postgres para valer entre réplicas.
                </li>
                <li>
                  <strong className="text-ink">BYOK (Bring Your Own Key):</strong> o
                  visitante informa provedor (OpenAI, OpenRouter ou Gemini), chave e
                  um modelo de uma lista permitida que suporta tool calling. A chave
                  vale só para o LLM daquela requisição e não é logada, enviada ao
                  Langfuse, persistida nem devolvida; no navegador fica em memória
                  (ou em <code className="font-mono">sessionStorage</code>, se o
                  visitante pedir).
                </li>
                <li>
                  <strong className="text-ink">Embeddings sempre do servidor:</strong>{" "}
                  o corpus foi indexado com um modelo de embedding específico, e a
                  pergunta precisa ser embedada com o mesmo modelo para a busca
                  vetorial fazer sentido. Por isso o BYOK troca apenas o modelo de
                  chat.
                </li>
                <li>
                  <strong className="text-ink">Resultados publicados</strong> medem o
                  modelo padrão; com outro modelo via BYOK, a qualidade pode variar.
                </li>
              </ul>
            </div>
          </PageSection>
        </div>
      </div>
    </div>
  );
}

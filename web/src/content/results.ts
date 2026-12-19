/**
 * Resultados de avaliação e carga exibidos na página `/arquitetura`.
 *
 * Como atualizar após rodar a suíte em `eval/`:
 * 1. Substitua `status: "pending"` por `status: "measured"` em cada bloco medido.
 * 2. Preencha os campos `value` com os números gerados em `eval/results/`
 *    (ex.: `0.86`, `89%`, `1,9 s`, `US$ 0,0014`).
 * 3. Atualize `updatedAt` com a data da medição (YYYY-MM-DD).
 */

export type MeasurementStatus = "pending" | "measured";

export interface RetrievalExperimentRow {
  config: string;
  retrieval: string;
  reranker: string;
  hitAt5: string;
  sourceRecallAt5: string;
  mrr: string;
  faithfulness: string;
  status: MeasurementStatus;
}

export interface EvalSummaryMetric {
  id: string;
  metric: string;
  dataset: string;
  target: string;
  measured: string;
  status: MeasurementStatus;
  sourceCommand: string;
}

export interface ResultsMetadata {
  updatedAt: string | null;
  corpusTag: string;
  goldenSizeTarget: string;
  adversarialSizeTarget: string;
}

export const RESULTS_METADATA: ResultsMetadata = {
  updatedAt: null,
  corpusTag: "corpus-2026-12",
  goldenSizeTarget: "50–100 perguntas",
  adversarialSizeTarget: "20–30 perguntas",
};

/**
 * Matriz alinhada com `eval/experiments.yaml` e `eval/run_experiments.py`.
 */
export const RETRIEVAL_EXPERIMENTS: RetrievalExperimentRow[] = [
  {
    config: "vector",
    retrieval: "vector (pgvector HNSW)",
    reranker: "none",
    hitAt5: "Em medição",
    sourceRecallAt5: "Em medição",
    mrr: "Em medição",
    faithfulness: "Em medição",
    status: "pending",
  },
  {
    config: "bm25",
    retrieval: "bm25 (tsvector + ts_rank_cd)",
    reranker: "none",
    hitAt5: "Em medição",
    sourceRecallAt5: "Em medição",
    mrr: "Em medição",
    faithfulness: "Em medição",
    status: "pending",
  },
  {
    config: "hybrid",
    retrieval: "hybrid (RRF k=60)",
    reranker: "none",
    hitAt5: "Em medição",
    sourceRecallAt5: "Em medição",
    mrr: "Em medição",
    faithfulness: "Em medição",
    status: "pending",
  },
  {
    config: "hybrid+rerank",
    retrieval: "hybrid (RRF k=60)",
    reranker: "bge (BAAI/bge-reranker-base)",
    hitAt5: "Em medição",
    sourceRecallAt5: "Em medição",
    mrr: "Em medição",
    faithfulness: "Em medição",
    status: "pending",
  },
];

/**
 * Métricas de geração (Ragas), recusas (LLM-as-judge) e carga (Locust + Langfuse).
 * Metas de CI vêm de `eval/thresholds.yaml`.
 */
export const PIPELINE_METRICS: EvalSummaryMetric[] = [
  {
    id: "faithfulness",
    metric: "Faithfulness (Ragas)",
    dataset: "Golden set (factual, comparison, calc)",
    target: ">= 0,80 (CI)",
    measured: "Em medição",
    status: "pending",
    sourceCommand: "make eval-ragas ARGS='--pipeline api'",
  },
  {
    id: "answer-relevancy",
    metric: "Answer Relevancy (Ragas)",
    dataset: "Golden set (itens não recusados)",
    target: "Referência qualitativa",
    measured: "Em medição",
    status: "pending",
    sourceCommand: "make eval-ragas ARGS='--pipeline api'",
  },
  {
    id: "context-precision",
    metric: "Context Precision (Ragas)",
    dataset: "Golden set (inclui recusas)",
    target: "Referência de retrieval",
    measured: "Em medição",
    status: "pending",
    sourceCommand: "make eval-ragas ARGS='--pipeline api'",
  },
  {
    id: "correct-refusal",
    metric: "Taxa de recusa correta",
    dataset: "Adversarial (20–30 perguntas)",
    target: ">= 0,80 (CI)",
    measured: "Em medição",
    status: "pending",
    sourceCommand: "make eval-refusal",
  },
  {
    id: "incorrect-refusal",
    metric: "Taxa de recusa indevida",
    dataset: "Amostra do golden set (até 20 itens)",
    target: "Menor possível",
    measured: "Em medição",
    status: "pending",
    sourceCommand: "make eval-refusal",
  },
  {
    id: "latency-p95",
    metric: "Latência p95 (/ask)",
    dataset: "Teste de carga (~200 requisições)",
    target: "Medição em produção",
    measured: "Em medição",
    status: "pending",
    sourceCommand: "eval/load/locustfile.py + eval/load/report.py",
  },
  {
    id: "cost-per-query",
    metric: "Custo médio por consulta",
    dataset: "Traces Langfuse durante carga",
    target: "Monitorado via Langfuse",
    measured: "Em medição",
    status: "pending",
    sourceCommand: "eval/load/report.py",
  },
];

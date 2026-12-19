import {
  PIPELINE_METRICS,
  RESULTS_METADATA,
  RETRIEVAL_EXPERIMENTS,
  type MeasurementStatus,
} from "@/content/results";

function StatusPill({
  value,
  status,
}: {
  value: string;
  status: MeasurementStatus;
}) {
  if (status === "measured") {
    return (
      <span className="inline-flex items-center rounded-md bg-accent-soft px-2 py-0.5 font-mono text-xs font-semibold text-accent-text">
        {value}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center rounded-md border border-warn-border bg-warn-soft px-2 py-0.5 font-mono text-xs font-medium text-warn-text">
      {value}
    </span>
  );
}

export function ResultsTable() {
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line bg-surface-muted/60 px-4 py-2.5 text-xs text-ink-muted">
        <span>
          Corpus de referência:{" "}
          <code className="font-mono font-semibold text-ink">
            {RESULTS_METADATA.corpusTag}
          </code>{" "}
          · Golden set alvo: {RESULTS_METADATA.goldenSizeTarget} · Adversarial:{" "}
          {RESULTS_METADATA.adversarialSizeTarget}
        </span>
        <span>
          {RESULTS_METADATA.updatedAt
            ? `Atualizado em ${RESULTS_METADATA.updatedAt}`
            : "Status: placeholders aguardando execução da bateria completa"}
        </span>
      </div>

      {/* Tabela 1: Matriz de experimentos de retrieval */}
      <div className="overflow-hidden rounded-2xl border border-line bg-surface">
        <div className="border-b border-line bg-surface-muted/50 px-4 py-3">
          <h3 className="text-sm font-semibold text-ink">
            Comparativo de retrieval (matriz{" "}
            <code className="font-mono text-xs">eval/experiments.yaml</code>)
          </h3>
          <p className="mt-0.5 text-xs text-ink-muted">
            Os valores serão preenchidos em{" "}
            <code className="font-mono">web/src/content/results.ts</code> após a
            execução de <code className="font-mono">eval/run_experiments.py</code>{" "}
            sobre o golden set completo.
          </p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[600px] border-collapse text-left text-xs sm:text-sm">
            <thead>
              <tr className="border-b border-line text-[11px] font-semibold tracking-wider text-ink-muted uppercase">
                <th className="px-4 py-2.5">Configuração</th>
                <th className="px-4 py-2.5">Retrieval</th>
                <th className="px-4 py-2.5">Reranker</th>
                <th className="px-4 py-2.5 text-right">hit@5</th>
                <th className="px-4 py-2.5 text-right">source_recall@5</th>
                <th className="px-4 py-2.5 text-right">MRR</th>
                <th className="px-4 py-2.5 text-right">Faithfulness</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {RETRIEVAL_EXPERIMENTS.map((row) => (
                <tr key={row.config} className="hover:bg-surface-muted/30">
                  <td className="px-4 py-3 font-mono text-xs font-semibold text-ink">
                    {row.config}
                  </td>
                  <td className="px-4 py-3 text-xs text-ink-muted">
                    {row.retrieval}
                  </td>
                  <td className="px-4 py-3 text-xs text-ink-muted">
                    {row.reranker}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <StatusPill value={row.hitAt5} status={row.status} />
                  </td>
                  <td className="px-4 py-3 text-right">
                    <StatusPill
                      value={row.sourceRecallAt5}
                      status={row.status}
                    />
                  </td>
                  <td className="px-4 py-3 text-right">
                    <StatusPill value={row.mrr} status={row.status} />
                  </td>
                  <td className="px-4 py-3 text-right">
                    <StatusPill value={row.faithfulness} status={row.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Tabela 2: Ragas, Recusas e Carga */}
      <div className="overflow-hidden rounded-2xl border border-line bg-surface">
        <div className="border-b border-line bg-surface-muted/50 px-4 py-3">
          <h3 className="text-sm font-semibold text-ink">
            Geração (Ragas), recusas e carga em produção
          </h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[580px] border-collapse text-left text-xs sm:text-sm">
            <thead>
              <tr className="border-b border-line text-[11px] font-semibold tracking-wider text-ink-muted uppercase">
                <th className="px-4 py-2.5">Métrica</th>
                <th className="px-4 py-2.5">Conjunto / origem</th>
                <th className="px-4 py-2.5">Meta / referência</th>
                <th className="px-4 py-2.5 text-right">Resultado</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {PIPELINE_METRICS.map((item) => (
                <tr key={item.id} className="hover:bg-surface-muted/30">
                  <td className="px-4 py-3 font-medium text-ink">
                    {item.metric}
                    <div className="mt-0.5 font-mono text-[11px] text-ink-muted">
                      {item.sourceCommand}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs text-ink-muted">
                    {item.dataset}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-ink-muted">
                    {item.target}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <StatusPill value={item.measured} status={item.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

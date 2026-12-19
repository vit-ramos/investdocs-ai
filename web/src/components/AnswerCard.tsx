"use client";

import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Clock,
  Copy,
  FileSearch,
  Hourglass,
  RotateCw,
  ShieldAlert,
  WifiOff,
} from "lucide-react";
import { useEffect, useState } from "react";
import type { ApiClientError } from "@/lib/api-client";
import type { AskResponse } from "@/lib/types";
import { CitationList } from "./CitationList";

export type QueryViewState =
  | { status: "idle" }
  | { status: "loading"; startedAt: number }
  | { status: "error"; error: ApiClientError }
  | {
      status: "success";
      question: string;
      response: AskResponse;
      latencyMs: number;
    };

interface AnswerCardProps {
  state: QueryViewState;
  onRetry: () => void;
  coldStartThresholdMs?: number;
}

export function formatLatency(latencyMs: number): string {
  if (latencyMs < 1000) {
    return `${Math.round(latencyMs)} ms`;
  }
  return `${(latencyMs / 1000).toFixed(2).replace(".", ",")} s`;
}

export function AnswerCard({
  state,
  onRetry,
  coldStartThresholdMs = 4000,
}: AnswerCardProps) {
  const [slowStartedAt, setSlowStartedAt] = useState<number | null>(null);
  const [copiedTrace, setCopiedTrace] = useState<string | null>(null);

  const loadingStartedAt = state.status === "loading" ? state.startedAt : null;

  useEffect(() => {
    if (loadingStartedAt === null) {
      return;
    }

    const timer = setTimeout(() => {
      setSlowStartedAt(loadingStartedAt);
    }, coldStartThresholdMs);

    return () => clearTimeout(timer);
  }, [loadingStartedAt, coldStartThresholdMs]);

  const isSlowRequest =
    loadingStartedAt !== null && slowStartedAt === loadingStartedAt;
  const copiedTraceId =
    state.status === "success" &&
    state.response.trace_id !== null &&
    copiedTrace === state.response.trace_id;

  async function handleCopyTraceId(traceId: string) {
    try {
      await navigator.clipboard.writeText(traceId);
      setCopiedTrace(traceId);
      setTimeout(() => {
        setCopiedTrace((prev) => (prev === traceId ? null : prev));
      }, 2000);
    } catch {
      // Clipboard API unavailable
    }
  }

  return (
    <div aria-live="polite" aria-atomic="false">
      {state.status === "idle" && (
        <div className="rounded-2xl border border-dashed border-line-strong bg-surface/60 p-6 text-center sm:p-8">
          <div className="mx-auto mb-3 inline-flex h-11 w-11 items-center justify-center rounded-xl bg-surface-muted text-ink-muted">
            <FileSearch className="h-5 w-5" aria-hidden="true" />
          </div>
          <h2 className="text-base font-semibold text-ink">
            Pronto para consultar os documentos
          </h2>
          <p className="mx-auto mt-1.5 max-w-lg text-sm leading-relaxed text-ink-muted">
            Envie uma pergunta acima ou clique em um dos exemplos para ver a resposta fundamentada com citações clicáveis ou o guardrail de recusa em ação.
          </p>
        </div>
      )}

      {state.status === "loading" && (
        <div
          role="status"
          aria-label="Consultando documentos dos fundos"
          className="space-y-4 rounded-2xl border border-line bg-surface p-5 shadow-sm sm:p-6"
        >
          <div className="flex items-center justify-between gap-3">
            <div className="h-6 w-40 animate-pulse rounded-full bg-surface-muted" />
            <div className="h-5 w-28 animate-pulse rounded-md bg-surface-muted" />
          </div>

          <div className="space-y-2.5">
            <div className="h-4 w-full animate-pulse rounded bg-surface-muted" />
            <div className="h-4 w-11/12 animate-pulse rounded bg-surface-muted" />
            <div className="h-4 w-3/4 animate-pulse rounded bg-surface-muted" />
          </div>

          <div className="space-y-2 border-t border-line pt-4">
            <div className="h-4 w-32 animate-pulse rounded bg-surface-muted" />
            <div className="h-11 w-full animate-pulse rounded-xl bg-surface-muted" />
          </div>

          {isSlowRequest && (
            <div
              role="note"
              className="flex items-start gap-2.5 rounded-xl border border-warn-border bg-warn-soft px-3.5 py-3 text-xs leading-relaxed text-warn-text sm:text-sm"
            >
              <Hourglass className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <p>
                A API está demorando um pouco mais para responder — se o servidor gratuito no Railway estava hibernando, a primeira requisição pode levar alguns segundos para acordar.
              </p>
            </div>
          )}
        </div>
      )}

      {state.status === "error" && (
        <div
          role="alert"
          className={`rounded-2xl border p-5 sm:p-6 ${
            state.error.status === 429
              ? "border-warn-border bg-warn-soft"
              : "border-danger-border bg-danger-soft"
          }`}
        >
          <div className="flex items-start gap-3">
            {state.error.status === 429 ? (
              <AlertTriangle
                className="mt-0.5 h-5 w-5 shrink-0 text-warn-text"
                aria-hidden="true"
              />
            ) : (
              <WifiOff
                className="mt-0.5 h-5 w-5 shrink-0 text-danger-text"
                aria-hidden="true"
              />
            )}

            <div className="flex-1 space-y-2">
              <h2
                className={`text-sm font-semibold sm:text-base ${
                  state.error.status === 429
                    ? "text-warn-text"
                    : "text-danger-text"
                }`}
              >
                {state.error.status === 429
                  ? "Limite temporário de consultas atingido (429)"
                  : "Não foi possível concluir a consulta"}
              </h2>

              <p className="text-sm leading-relaxed text-ink">
                {state.error.status === 429
                  ? state.error.retryAfterSeconds
                    ? `A demonstração pública limita o número de perguntas por minuto. Aguarde cerca de ${state.error.retryAfterSeconds} segundos antes de tentar novamente.`
                    : "A demonstração pública limita o número de perguntas por minuto. Aguarde alguns instantes e tente novamente."
                  : state.error.message}
              </p>

              <div className="pt-1">
                <button
                  type="button"
                  onClick={onRetry}
                  className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-line-strong bg-surface px-3.5 py-2 text-xs font-semibold text-ink transition-colors hover:bg-surface-muted sm:text-sm"
                >
                  <RotateCw className="h-3.5 w-3.5" aria-hidden="true" />
                  Tentar novamente
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {state.status === "success" && (
        <article className="space-y-4 rounded-2xl border border-line bg-surface p-5 shadow-sm sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3.5">
            {state.response.refused ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-warn-border bg-warn-soft px-3 py-1 text-xs font-semibold text-warn-text">
                <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                Recusado
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-accent-soft px-3 py-1 text-xs font-semibold text-accent-text">
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                Respondido com fontes
              </span>
            )}

            <div className="flex flex-wrap items-center gap-3 text-xs text-ink-muted">
              <span
                className="inline-flex items-center gap-1 font-mono"
                title="Latência medida no navegador"
              >
                <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                {formatLatency(state.latencyMs)}
              </span>

              {state.response.trace_id && (
                <div className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-bg px-2 py-1">
                  <span className="text-[11px] text-ink-muted">trace_id:</span>
                  <code className="max-w-36 truncate font-mono text-[11px] text-ink sm:max-w-52">
                    {state.response.trace_id}
                  </code>
                  <button
                    type="button"
                    onClick={() =>
                      void handleCopyTraceId(state.response.trace_id!)
                    }
                    aria-label={
                      copiedTraceId
                        ? "Trace ID copiado"
                        : "Copiar trace ID"
                    }
                    title={copiedTraceId ? "Copiado!" : "Copiar trace ID"}
                    className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium text-accent-text transition-colors hover:bg-surface-muted"
                  >
                    {copiedTraceId ? (
                      <>
                        <Check className="h-3 w-3" aria-hidden="true" />
                        <span>Copiado</span>
                      </>
                    ) : (
                      <>
                        <Copy className="h-3 w-3" aria-hidden="true" />
                        <span>Copiar</span>
                      </>
                    )}
                  </button>
                </div>
              )}
            </div>
          </div>

          {state.response.refused && (
            <div className="rounded-xl border border-warn-border bg-warn-soft px-4 py-3 text-xs leading-relaxed text-warn-text sm:text-sm">
              <strong>Guardrail de evidência:</strong> o sistema recusou formular uma resposta conclusiva porque os documentos disponíveis não sustentam a afirmação solicitada (ou trata-se de recomendação personalizada).
            </div>
          )}

          <div className="space-y-3 text-sm leading-relaxed whitespace-pre-line text-ink sm:text-base">
            {state.response.answer}
          </div>

          {state.response.citations.length > 0 ? (
            <CitationList citations={state.response.citations} />
          ) : (
            !state.response.refused && (
              <p className="border-t border-line pt-3 text-xs text-ink-muted">
                Nenhuma citação detalhada retornada nesta resposta.
              </p>
            )
          )}

          <p className="border-t border-line pt-3 text-[11px] leading-relaxed text-ink-muted">
            Não é recomendação de investimento. Confira sempre os documentos originais citados antes de tomar decisões financeiras.
          </p>
        </article>
      )}
    </div>
  );
}

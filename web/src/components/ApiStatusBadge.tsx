"use client";

import { RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { fetchHealth } from "@/lib/api-client";
import type { HealthResponse } from "@/lib/types";

type StatusState =
  | { kind: "checking" }
  | { kind: "ready"; health: HealthResponse };

export function ApiStatusBadge() {
  const [state, setState] = useState<StatusState>({ kind: "checking" });

  const refreshHealth = useCallback(async () => {
    setState({ kind: "checking" });
    const health = await fetchHealth();
    setState({ kind: "ready", health });
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void fetchHealth(controller.signal).then((health) => {
      if (!controller.signal.aborted) {
        setState({ kind: "ready", health });
      }
    });
    return () => controller.abort();
  }, []);

  let dotClass = "bg-ink-muted animate-pulse";
  let text = "Verificando API";
  let pillClass = "border-line bg-surface text-ink-muted";

  if (state.kind === "ready") {
    const { status, mode } = state.health;
    if (status === "ok") {
      dotClass = "bg-accent-text";
      text = mode === "mock" ? "API online (mock)" : "API online";
      pillClass = "border-line bg-surface text-ink";
    } else if (status === "degraded") {
      dotClass = "bg-warn-text";
      text = "API degradada";
      pillClass = "border-warn-border bg-warn-soft text-warn-text";
    } else {
      dotClass = "bg-danger-text";
      text = "API offline";
      pillClass = "border-danger-border bg-danger-soft text-danger-text";
    }
  }

  return (
    <div className="inline-flex items-center gap-1.5">
      <span
        role="status"
        aria-live="polite"
        aria-label={`Status da API: ${text}`}
        className={`inline-flex items-center gap-2 rounded-full border px-2.5 py-1 text-xs font-medium ${pillClass}`}
      >
        <span
          className={`h-2 w-2 rounded-full ${dotClass}`}
          aria-hidden="true"
        />
        <span>{text}</span>
      </span>
      <button
        type="button"
        onClick={() => void refreshHealth()}
        aria-label="Verificar status da API novamente"
        title="Verificar status da API novamente"
        className="inline-flex h-7 w-7 items-center justify-center rounded-full border border-transparent text-ink-muted transition-colors hover:border-line hover:bg-surface hover:text-ink"
      >
        <RefreshCw
          className={`h-3.5 w-3.5 ${state.kind === "checking" ? "animate-spin" : ""}`}
          aria-hidden="true"
        />
      </button>
    </div>
  );
}

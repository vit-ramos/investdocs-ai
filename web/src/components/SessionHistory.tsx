"use client";

import { History, Trash2 } from "lucide-react";
import type { HistoryItem } from "@/lib/types";
import { formatLatency } from "./AnswerCard";

interface SessionHistoryProps {
  items: HistoryItem[];
  onSelect: (item: HistoryItem) => void;
  onClear: () => void;
}

export function SessionHistory({
  items,
  onSelect,
  onClear,
}: SessionHistoryProps) {
  if (items.length === 0) {
    return null;
  }

  return (
    <div className="rounded-2xl border border-line bg-surface p-4 sm:p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <History className="h-4 w-4 text-accent-text" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-ink">
            Histórico desta sessão ({items.length})
          </h2>
        </div>
        <button
          type="button"
          onClick={onClear}
          className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-medium text-ink-muted transition-colors hover:bg-surface-muted hover:text-danger-text"
        >
          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
          Limpar histórico
        </button>
      </div>

      <ul className="space-y-2">
        {items.map((item) => (
          <li key={item.id}>
            <button
              type="button"
              onClick={() => onSelect(item)}
              className="flex w-full flex-col gap-1.5 rounded-xl border border-line bg-bg px-3.5 py-2.5 text-left transition-colors hover:border-line-strong hover:bg-surface-muted sm:flex-row sm:items-center sm:justify-between sm:gap-4"
            >
              <span className="line-clamp-2 text-xs font-medium text-ink sm:text-sm">
                {item.question}
              </span>
              <span className="flex shrink-0 items-center gap-2 text-[11px] text-ink-muted">
                <span
                  className={`rounded-full px-2 py-0.5 font-semibold ${
                    item.response.refused
                      ? "bg-warn-soft text-warn-text"
                      : "bg-accent-soft text-accent-text"
                  }`}
                >
                  {item.response.refused
                    ? "Recusado"
                    : `${item.response.citations.length} fonte(s)`}
                </span>
                <span className="font-mono">
                  {formatLatency(item.latencyMs)}
                </span>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

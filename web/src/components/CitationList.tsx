"use client";

import { ChevronDown, FileText } from "lucide-react";
import { useId, useState } from "react";
import type { Citation } from "@/lib/types";

interface CitationListProps {
  citations: Citation[];
}

export function CitationList({ citations }: CitationListProps) {
  const [expandedIndices, setExpandedIndices] = useState<number[]>([]);
  const baseId = useId();

  if (citations.length === 0) {
    return null;
  }

  const allExpanded = expandedIndices.length === citations.length;

  function toggleIndex(index: number) {
    setExpandedIndices((prev) =>
      prev.includes(index)
        ? prev.filter((item) => item !== index)
        : [...prev, index],
    );
  }

  function toggleAll() {
    if (allExpanded) {
      setExpandedIndices([]);
    } else {
      setExpandedIndices(citations.map((_, idx) => idx));
    }
  }

  return (
    <div className="space-y-3 border-t border-line pt-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-ink">
          Fontes citadas ({citations.length})
        </h2>
        {citations.length > 1 && (
          <button
            type="button"
            onClick={toggleAll}
            className="text-xs font-medium text-accent-text hover:underline"
          >
            {allExpanded ? "Recolher todas" : "Expandir todas"}
          </button>
        )}
      </div>

      <ul className="space-y-2">
        {citations.map((citation, index) => {
          const isExpanded = expandedIndices.includes(index);
          const snippetId = `${baseId}-citation-${index}`;

          return (
            <li
              key={`${citation.doc}-${citation.page}-${index}`}
              className="overflow-hidden rounded-xl border border-line bg-bg"
            >
              <button
                type="button"
                aria-expanded={isExpanded}
                aria-controls={snippetId}
                onClick={() => toggleIndex(index)}
                className="flex min-h-11 w-full items-center justify-between gap-3 px-3.5 py-2.5 text-left transition-colors hover:bg-surface-muted"
              >
                <span className="flex min-w-0 flex-wrap items-center gap-2">
                  <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-md bg-accent-soft px-1.5 font-mono text-xs font-semibold text-accent-text">
                    {index + 1}
                  </span>
                  <FileText
                    className="h-4 w-4 shrink-0 text-ink-muted"
                    aria-hidden="true"
                  />
                  <span className="truncate font-mono text-xs font-medium text-ink sm:text-sm">
                    {citation.doc}
                  </span>
                  <span className="rounded-full border border-line bg-surface px-2 py-0.5 text-[11px] font-medium text-ink-muted">
                    Página {citation.page}
                  </span>
                </span>

                <span className="inline-flex shrink-0 items-center gap-1 text-xs font-medium text-ink-muted">
                  <span>{isExpanded ? "Ocultar trecho" : "Ver trecho"}</span>
                  <ChevronDown
                    className={`h-4 w-4 transition-transform ${
                      isExpanded ? "rotate-180" : ""
                    }`}
                    aria-hidden="true"
                  />
                </span>
              </button>

              {isExpanded && (
                <div
                  id={snippetId}
                  className="border-t border-line bg-surface/70 px-4 py-3"
                >
                  <blockquote className="border-l-2 border-accent pl-3 text-xs leading-relaxed text-ink sm:text-sm">
                    {citation.snippet}
                  </blockquote>
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

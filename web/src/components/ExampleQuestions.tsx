"use client";

import { Sparkles } from "lucide-react";
import { EXAMPLE_QUESTIONS, type ExampleQuestion } from "@/lib/examples";

interface ExampleQuestionsProps {
  onSelect: (example: ExampleQuestion) => void;
  disabled?: boolean;
}

const BADGE_STYLE: Record<ExampleQuestion["kind"], string> = {
  factual: "bg-accent-soft text-accent-text",
  comparison: "bg-surface-muted text-ink",
  calc: "bg-surface-muted text-ink",
  adversarial: "bg-warn-soft text-warn-text",
};

export function ExampleQuestions({
  onSelect,
  disabled = false,
}: ExampleQuestionsProps) {
  return (
    <div className="space-y-2.5">
      <div className="flex items-center gap-2 text-xs font-semibold tracking-wide text-ink-muted uppercase">
        <Sparkles className="h-3.5 w-3.5 text-accent-text" aria-hidden="true" />
        <span>Perguntas de exemplo</span>
      </div>

      <div className="grid gap-2.5 sm:grid-cols-2">
        {EXAMPLE_QUESTIONS.map((example) => (
          <button
            key={example.id}
            type="button"
            disabled={disabled}
            onClick={() => onSelect(example)}
            className="group flex flex-col items-start gap-2 rounded-xl border border-line bg-surface p-3.5 text-left transition-colors hover:border-line-strong hover:bg-surface-muted disabled:cursor-not-allowed disabled:opacity-60"
          >
            <span
              className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold ${BADGE_STYLE[example.kind]}`}
            >
              {example.category}
            </span>
            <span className="text-xs leading-relaxed font-medium text-ink sm:text-sm">
              {example.question}
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}

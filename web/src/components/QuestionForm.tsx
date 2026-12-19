"use client";

import { Loader2, Send } from "lucide-react";
import type { FormEvent, KeyboardEvent } from "react";
import { useId } from "react";
import type { Fund } from "@/lib/types";
import { FundSelector } from "./FundSelector";

interface QuestionFormProps {
  question: string;
  onQuestionChange: (value: string) => void;
  selectedFundIds: string[];
  onFundIdsChange: (nextIds: string[]) => void;
  funds: Fund[];
  fundsLoading: boolean;
  fundsError: string | null;
  onRetryFunds: () => void;
  onSubmit: () => void;
  isSubmitting: boolean;
  validationError: string | null;
}

const MAX_QUESTION_LENGTH = 1000;

export function QuestionForm({
  question,
  onQuestionChange,
  selectedFundIds,
  onFundIdsChange,
  funds,
  fundsLoading,
  fundsError,
  onRetryFunds,
  onSubmit,
  isSubmitting,
  validationError,
}: QuestionFormProps) {
  const textareaId = useId();
  const hintId = useId();
  const errorId = useId();

  function handleFormSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onSubmit();
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
      event.preventDefault();
      onSubmit();
    }
  }

  const remaining = MAX_QUESTION_LENGTH - question.length;

  return (
    <form
      onSubmit={handleFormSubmit}
      className="rounded-2xl border border-line bg-surface p-4 shadow-sm sm:p-6"
      noValidate
    >
      <div className="space-y-4">
        <div>
          <div className="flex items-baseline justify-between gap-2">
            <label
              htmlFor={textareaId}
              className="text-sm font-semibold text-ink"
            >
              Sua pergunta sobre os fundos
            </label>
            <span
              className={`font-mono text-xs ${
                remaining < 80 ? "text-warn-text" : "text-ink-muted"
              }`}
            >
              {question.length}/{MAX_QUESTION_LENGTH}
            </span>
          </div>

          <textarea
            id={textareaId}
            value={question}
            onChange={(e) => onQuestionChange(e.target.value)}
            onKeyDown={handleKeyDown}
            rows={3}
            maxLength={MAX_QUESTION_LENGTH}
            placeholder="Ex.: Qual é a taxa de administração e o prazo de resgate do fundo?"
            aria-invalid={validationError ? "true" : undefined}
            aria-describedby={
              validationError ? `${errorId} ${hintId}` : hintId
            }
            disabled={isSubmitting}
            className="mt-2 w-full resize-y rounded-xl border border-line bg-bg px-3.5 py-3 text-sm leading-relaxed text-ink placeholder:text-ink-muted transition-colors focus:border-accent-text disabled:cursor-not-allowed disabled:opacity-60 sm:text-base"
          />

          <p id={hintId} className="mt-1.5 text-xs text-ink-muted">
            Pressione Ctrl+Enter (ou Cmd+Enter no Mac) para enviar rapidamente.
          </p>

          {validationError && (
            <p
              id={errorId}
              role="alert"
              className="mt-2 text-xs font-medium text-danger-text"
            >
              {validationError}
            </p>
          )}
        </div>

        <FundSelector
          funds={funds}
          selectedFundIds={selectedFundIds}
          onChange={onFundIdsChange}
          loading={fundsLoading}
          error={fundsError}
          onRetry={onRetryFunds}
          disabled={isSubmitting}
        />

        <div className="flex flex-col gap-3 pt-1 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-xs text-ink-muted">
            Respostas sempre baseadas em lâminas, regulamentos e informes indexados.
          </p>
          <button
            type="submit"
            disabled={isSubmitting}
            className="inline-flex min-h-11 shrink-0 items-center justify-center gap-2 rounded-xl bg-accent px-5 py-2.5 text-sm font-semibold text-accent-ink transition-colors hover:bg-accent-hover disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isSubmitting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                <span>Consultando...</span>
              </>
            ) : (
              <>
                <Send className="h-4 w-4" aria-hidden="true" />
                <span>Consultar documentos</span>
              </>
            )}
          </button>
        </div>
      </div>
    </form>
  );
}

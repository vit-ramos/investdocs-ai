"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import {
  ApiClientError,
  askQuestion,
  fetchFunds,
  fetchPublicConfig,
} from "@/lib/api-client";
import type { PublicConfig } from "@/lib/byok";
import type { ExampleQuestion } from "@/lib/examples";
import {
  clearHistory,
  getServerHistorySnapshot,
  loadHistory,
  saveHistoryItem,
  subscribeHistory,
} from "@/lib/history";
import type { Fund, HistoryItem } from "@/lib/types";
import { AnswerCard, type QueryViewState } from "./AnswerCard";
import { ByokDialog, ModeIndicator, useByokCredentials } from "./ByokSettings";
import { ExampleQuestions } from "./ExampleQuestions";
import { QuestionForm } from "./QuestionForm";
import { SessionHistory } from "./SessionHistory";

interface RagExplorerProps {
  coldStartThresholdMs?: number;
}

export function RagExplorer({ coldStartThresholdMs }: RagExplorerProps) {
  const [question, setQuestion] = useState("");
  const [selectedFundIds, setSelectedFundIds] = useState<string[]>([]);
  const [funds, setFunds] = useState<Fund[]>([]);
  const [fundsLoading, setFundsLoading] = useState(true);
  const [fundsError, setFundsError] = useState<string | null>(null);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [publicConfig, setPublicConfig] = useState<PublicConfig | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const { credentials, remembered, updateKey, storageError } = useByokCredentials();
  const [queryState, setQueryState] = useState<QueryViewState>({
    status: "idle",
  });

  const history = useSyncExternalStore(
    subscribeHistory,
    loadHistory,
    getServerHistorySnapshot,
  );

  const activeRequestRef = useRef<AbortController | null>(null);
  const configRequestRef = useRef<AbortController | null>(null);
  const settingsButtonRef = useRef<HTMLButtonElement | null>(null);
  const lastSubmittedRef = useRef<{
    question: string;
    fundIds: string[];
  } | null>(null);

  const refreshPublicConfig = useCallback(async () => {
    configRequestRef.current?.abort();
    const controller = new AbortController();
    configRequestRef.current = controller;
    try {
      const config = await fetchPublicConfig(controller.signal);
      if (!controller.signal.aborted) setPublicConfig(config);
    } catch {
      // A failed config request should not stop the question form from working.
    }
  }, []);

  const handleRetryFunds = useCallback(async () => {
    setFundsLoading(true);
    setFundsError(null);
    try {
      const items = await fetchFunds();
      setFunds(items);
    } catch {
      setFundsError(
        "Não foi possível carregar os fundos agora; você ainda pode perguntar sobre todos os documentos.",
      );
    } finally {
      setFundsLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void fetchPublicConfig(controller.signal).then((config) => {
      if (!controller.signal.aborted) setPublicConfig(config);
    }).catch(() => undefined);

    void fetchFunds(controller.signal)
      .then((items) => {
        if (!controller.signal.aborted) {
          setFunds(items);
          setFundsError(null);
        }
      })
      .catch((error) => {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        if (!controller.signal.aborted) {
          setFundsError(
            "Não foi possível carregar os fundos agora; você ainda pode perguntar sobre todos os documentos.",
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setFundsLoading(false);
        }
      });

    return () => {
      controller.abort();
      activeRequestRef.current?.abort();
      configRequestRef.current?.abort();
    };
  }, []);

  const executeQuery = useCallback(
    async (rawQuestion: string, fundIds: string[]) => {
      const trimmed = credentials
        ? rawQuestion.trim().replaceAll(credentials.apiKey, "[redacted]")
        : rawQuestion.trim();
      if (!trimmed) {
        setValidationError("Digite uma pergunta antes de consultar.");
        return;
      }

      setValidationError(null);
      activeRequestRef.current?.abort();
      const controller = new AbortController();
      activeRequestRef.current = controller;
      lastSubmittedRef.current = { question: trimmed, fundIds };

      setQueryState({ status: "loading", startedAt: Date.now() });

      try {
        const result = await askQuestion(
          {
            question: trimmed,
            fund_ids: fundIds.length > 0 ? fundIds : null,
          },
          controller.signal,
          credentials,
        );

        if (controller.signal.aborted) {
          return;
        }

        setQueryState({
          status: "success",
          question: trimmed,
          response: result.response,
          latencyMs: result.latencyMs,
        });

        saveHistoryItem({
          id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
          question: trimmed,
          fundIds,
          response: result.response,
          latencyMs: result.latencyMs,
          createdAt: new Date().toISOString(),
        });
      } catch (err) {
        if (controller.signal.aborted) {
          return;
        }
        const apiError =
          err instanceof ApiClientError
            ? err
            : new ApiClientError({
                message: "Erro inesperado ao consultar a API.",
                status: 500,
              });
        setQueryState({ status: "error", error: apiError });
      } finally {
        if (!credentials && !controller.signal.aborted) void refreshPublicConfig();
      }
    },
    [credentials, refreshPublicConfig],
  );

  function handleExampleSelect(example: ExampleQuestion) {
    const validSuggested =
      example.suggestedFundId &&
      funds.some((f) => f.fund_id === example.suggestedFundId)
        ? [example.suggestedFundId]
        : [];

    setQuestion(example.question);
    setSelectedFundIds(validSuggested);
    void executeQuery(example.question, validSuggested);
  }

  function handleRetry() {
    if (lastSubmittedRef.current) {
      void executeQuery(
        lastSubmittedRef.current.question,
        lastSubmittedRef.current.fundIds,
      );
    }
  }

  function handleSelectHistory(item: HistoryItem) {
    setValidationError(null);
    setQuestion(item.question);
    setSelectedFundIds(item.fundIds);
    setQueryState({
      status: "success",
      question: item.question,
      response: item.response,
      latencyMs: item.latencyMs,
    });
  }

  function handleClearHistory() {
    clearHistory();
  }

  const canConfigureKey = publicConfig && Object.values(publicConfig.byok_models).some(
    (models) => models.length > 0,
  );
  const error = queryState.status === "error" ? queryState.error : null;
  const modeError = error && (error.code.startsWith("byok_") || error.code.startsWith("demo_"));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <ModeIndicator config={publicConfig} credentials={credentials} />
        {canConfigureKey && (
          <button
            ref={settingsButtonRef}
            type="button"
            aria-haspopup="dialog"
            className="min-h-10 rounded-lg border border-line-strong px-3 py-2 text-sm font-semibold text-accent-text"
            onClick={() => setDialogOpen(true)}
          >
            {credentials ? "Gerenciar minha chave" : "Usar minha chave"}
          </button>
        )}
        {!canConfigureKey && credentials && (
          <button type="button" className="min-h-10 px-3 text-sm" onClick={() => updateKey(null)}>
            Remover chave
          </button>
        )}
        {storageError && <p role="status" className="w-full text-sm text-ink-muted">{storageError}</p>}
      </div>
      {dialogOpen && canConfigureKey && publicConfig && (
        <ByokDialog
          config={publicConfig}
          credentials={credentials}
          remembered={remembered}
          onSave={updateKey}
          onClose={() => {
            setDialogOpen(false);
            settingsButtonRef.current?.focus();
          }}
        />
      )}

      <QuestionForm
        question={question}
        onQuestionChange={(value) => {
          setQuestion(value);
          if (validationError && value.trim()) {
            setValidationError(null);
          }
        }}
        selectedFundIds={selectedFundIds}
        onFundIdsChange={setSelectedFundIds}
        funds={funds}
        fundsLoading={fundsLoading}
        fundsError={fundsError}
        onRetryFunds={() => void handleRetryFunds()}
        onSubmit={() => void executeQuery(question, selectedFundIds)}
        isSubmitting={queryState.status === "loading"}
        validationError={validationError}
      />

      <ExampleQuestions
        onSelect={handleExampleSelect}
        disabled={queryState.status === "loading"}
      />

      {modeError && error ? (
        <div role="alert" className="space-y-3 rounded-2xl border border-warn-border bg-warn-soft p-5 text-sm text-warn-text">
          <p>{error.message}</p>
          {!!error.retryAfterSeconds && <p>Tente novamente em {error.retryAfterSeconds} s.</p>}
          {canConfigureKey && (
            <button type="button" aria-haspopup="dialog" className="min-h-10 font-semibold underline" onClick={() => setDialogOpen(true)}>
              {error.code.startsWith("demo_") ? "Continuar com minha chave" : "Revisar minha chave"}
            </button>
          )}
          {error.status === 429 && error.code !== "demo_exhausted" && (
            <button type="button" className="ml-4 min-h-10 font-semibold underline" onClick={handleRetry}>
              Tentar novamente
            </button>
          )}
        </div>
      ) : (
        <AnswerCard state={queryState} onRetry={handleRetry} coldStartThresholdMs={coldStartThresholdMs} />
      )}

      <SessionHistory
        items={history}
        onSelect={handleSelectHistory}
        onClear={handleClearHistory}
      />
    </div>
  );
}

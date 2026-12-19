"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import {
  ApiClientError,
  askQuestion,
  fetchFunds,
} from "@/lib/api-client";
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
  const [queryState, setQueryState] = useState<QueryViewState>({
    status: "idle",
  });

  const history = useSyncExternalStore(
    subscribeHistory,
    loadHistory,
    getServerHistorySnapshot,
  );

  const activeRequestRef = useRef<AbortController | null>(null);
  const lastSubmittedRef = useRef<{
    question: string;
    fundIds: string[];
  } | null>(null);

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
    };
  }, []);

  const executeQuery = useCallback(
    async (rawQuestion: string, fundIds: string[]) => {
      const trimmed = rawQuestion.trim();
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
      }
    },
    [],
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

  return (
    <div className="space-y-6">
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

      <AnswerCard
        state={queryState}
        onRetry={handleRetry}
        coldStartThresholdMs={coldStartThresholdMs}
      />

      <SessionHistory
        items={history}
        onSelect={handleSelectHistory}
        onClear={handleClearHistory}
      />
    </div>
  );
}

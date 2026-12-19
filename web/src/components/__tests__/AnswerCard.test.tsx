import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiClientError } from "@/lib/api-client";
import { AnswerCard } from "../AnswerCard";

describe("AnswerCard", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("shows idle guidance before any query", () => {
    render(<AnswerCard state={{ status: "idle" }} onRetry={vi.fn()} />);

    expect(
      screen.getByText("Pronto para consultar os documentos"),
    ).toBeInTheDocument();
  });

  it("renders skeleton and cold-start warning when loading exceeds threshold", () => {
    vi.useFakeTimers();
    render(
      <AnswerCard
        state={{ status: "loading", startedAt: Date.now() }}
        onRetry={vi.fn()}
        coldStartThresholdMs={4000}
      />,
    );

    expect(
      screen.getByRole("status", { name: /Consultando documentos/i }),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Railway/i)).not.toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(4100);
    });

    expect(screen.getByText(/hibernando/i)).toBeInTheDocument();
  });

  it("renders answer, latency, copyable trace_id and citations", async () => {
    const user = userEvent.setup();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    });

    render(
      <AnswerCard
        state={{
          status: "success",
          question: "Qual a taxa?",
          latencyMs: 1240,
          response: {
            answer: "A taxa de administração é 0,20% a.a.",
            citations: [
              {
                doc: "trend-di_lamina_2026-11.pdf",
                page: 1,
                snippet: "Taxa de administração: 0,20% ao ano.",
              },
            ],
            refused: false,
            trace_id: "trace-abc-123",
          },
        }}
        onRetry={vi.fn()}
      />,
    );

    expect(screen.getByText("Respondido com fontes")).toBeInTheDocument();
    expect(
      screen.getByText("A taxa de administração é 0,20% a.a."),
    ).toBeInTheDocument();
    expect(screen.getByText("1,24 s")).toBeInTheDocument();
    expect(screen.getByText("trace-abc-123")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Copiar trace ID/i }));
    expect(writeText).toHaveBeenCalledWith("trace-abc-123");
    expect(screen.getByText("Copiado")).toBeInTheDocument();
  });

  it("renders refusal badge and guardrail banner when refused is true", () => {
    render(
      <AnswerCard
        state={{
          status: "success",
          question: "Qual a taxa do Aurora?",
          latencyMs: 320,
          response: {
            answer: "Não há evidências nos documentos.",
            citations: [],
            refused: true,
            trace_id: "trace-refuse-1",
          },
        }}
        onRetry={vi.fn()}
      />,
    );

    expect(screen.getByText("Recusado")).toBeInTheDocument();
    expect(screen.getByText(/Guardrail de evidência/i)).toBeInTheDocument();
    expect(screen.getByText("320 ms")).toBeInTheDocument();
  });

  it("renders friendly rate-limit notice for 429 and retries on click", async () => {
    const user = userEvent.setup();
    const onRetry = vi.fn();

    render(
      <AnswerCard
        state={{
          status: "error",
          error: new ApiClientError({
            message: "Limite excedido",
            status: 429,
            retryAfterSeconds: 45,
          }),
        }}
        onRetry={onRetry}
      />,
    );

    expect(
      screen.getByText(/Limite temporário de consultas atingido \(429\)/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/45 segundos/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Tentar novamente/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("renders network error message", () => {
    render(
      <AnswerCard
        state={{
          status: "error",
          error: new ApiClientError({
            message: "Falha de rede ao consultar a API.",
            status: 0,
            isNetworkError: true,
          }),
        }}
        onRetry={vi.fn()}
      />,
    );

    expect(
      screen.getByText("Não foi possível concluir a consulta"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Falha de rede ao consultar a API."),
    ).toBeInTheDocument();
  });
});

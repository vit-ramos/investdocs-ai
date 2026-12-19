import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { RagExplorer } from "../RagExplorer";

describe("RagExplorer", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("validates empty submit, runs example query, renders answer and persists history", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(
      async (input) => {
        const url = typeof input === "string" ? input : input.toString();
        if (url.endsWith("/funds")) {
          return new Response(
            JSON.stringify([
              { fund_id: "trend-di", fund_name: "Trend DI Simples FIRF" },
            ]),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        if (url.endsWith("/ask")) {
          return new Response(
            JSON.stringify({
              answer: "A taxa de administração é 0,20% a.a.",
              citations: [
                {
                  doc: "trend-di_lamina_2026-11.pdf",
                  page: 1,
                  snippet: "Taxa de Administração: 0,20% ao ano.",
                },
              ],
              refused: false,
              trace_id: "trace-demo-01",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        return new Response("{}", { status: 404 });
      },
    );

    render(<RagExplorer />);

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/funds",
        expect.any(Object),
      );
    });

    await user.click(
      screen.getByRole("button", { name: /Consultar documentos/i }),
    );
    expect(
      screen.getByText("Digite uma pergunta antes de consultar."),
    ).toBeInTheDocument();

    await user.click(
      screen.getByRole("button", {
        name: /Qual é a taxa de administração anual informada na lâmina do Trend DI/i,
      }),
    );

    await waitFor(() => {
      expect(
        screen.getByText("A taxa de administração é 0,20% a.a."),
      ).toBeInTheDocument();
    });

    expect(screen.getByText("trace-demo-01")).toBeInTheDocument();
    expect(screen.getByText("Histórico desta sessão (1)")).toBeInTheDocument();
  });
});

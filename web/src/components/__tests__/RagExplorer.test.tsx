import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { RagExplorer } from "../RagExplorer";

describe("RagExplorer", () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.sessionStorage.clear();
    Object.defineProperties(HTMLDialogElement.prototype, {
      showModal: {
        configurable: true,
        value(this: HTMLDialogElement) { this.open = true; },
      },
      close: {
        configurable: true,
        value(this: HTMLDialogElement) {
          if (this.open) {
            this.open = false;
            this.dispatchEvent(new Event("close"));
          }
        },
      },
    });
  });

  const key = "AIzaExampleVisitorKey";

  function mockModeApi(error?: { status: number; code: string; message: string }) {
    return vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = input.toString();
      if (url.endsWith("/config/public")) {
        return Response.json({
          demo_enabled: true,
          demo_remaining_today: 12,
          byok_models: {
            gemini: ["gemini-3.5-flash-lite", "gemini-3.8-flash"],
            openrouter: ["openai/gpt-oss-120b:free"],
          },
        });
      }
      if (url.endsWith("/funds")) return Response.json([]);
      if (error) {
        return Response.json({
          error: { code: error.code, message: error.message },
        }, { status: error.status });
      }
      return Response.json({ answer: "Resposta BYOK", citations: [], refused: false });
    });
  }

  async function openPanel(user: ReturnType<typeof userEvent.setup>) {
    await user.click(await screen.findByRole("button", { name: "Usar minha chave" }));
    return within(screen.getByRole("dialog", { name: "Usar minha chave" }));
  }

  it("loads the allowlist, remembers the key in memory by default and sends it only in headers", async () => {
    const fetchMock = mockModeApi();
    const user = userEvent.setup();
    const { unmount } = render(<RagExplorer />);

    expect(await screen.findByText("Demo · 12 perguntas restantes hoje")).toBeInTheDocument();
    const dialog = await openPanel(user);
    expect(dialog.queryByRole("option", { name: "OpenAI" })).not.toBeInTheDocument();
    await user.selectOptions(dialog.getByLabelText("Provedor"), "gemini");
    expect(dialog.getByLabelText("Chave de API")).toHaveAttribute("type", "password");
    expect(dialog.getByRole("checkbox")).not.toBeChecked();
    await user.type(dialog.getByLabelText("Chave de API"), key);
    await user.selectOptions(dialog.getByLabelText("Modelo"), "gemini-3.8-flash");
    await user.click(dialog.getByRole("button", { name: "Usar chave" }));
    expect(await screen.findByText("Sua chave · Gemini / gemini-3.8-flash")).toBeInTheDocument();

    await user.click(screen.getByRole("button", {
      name: /Qual é a taxa de administração anual informada na lâmina do Trend DI/i,
    }));
    expect(await screen.findByText("Resposta BYOK")).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([url]) => url === "/api/ask");
    expect(call?.[1]?.headers).toEqual({
      "Content-Type": "application/json",
      "X-LLM-Provider": "gemini",
      "X-LLM-Api-Key": key,
      "X-LLM-Model": "gemini-3.8-flash",
    });
    expect(call?.[1]?.body).not.toContain(key);
    expect(window.sessionStorage.length).toBe(0);
    expect(JSON.stringify(window.localStorage)).not.toContain(key);

    unmount();
    render(<RagExplorer />);
    expect(await screen.findByText("Demo · 12 perguntas restantes hoje")).toBeInTheDocument();
  });

  it("restores an opted-in key from sessionStorage and removes it on request", async () => {
    const fetchMock = mockModeApi();
    const user = userEvent.setup();
    const { unmount } = render(<RagExplorer />);
    const dialog = await openPanel(user);
    await user.selectOptions(dialog.getByLabelText("Provedor"), "gemini");
    await user.type(dialog.getByLabelText("Chave de API"), key);
    await user.click(dialog.getByRole("checkbox"));
    await user.click(dialog.getByRole("button", { name: "Usar chave" }));
    expect(JSON.stringify(window.sessionStorage)).toContain(key);
    expect(JSON.stringify(window.localStorage)).not.toContain(key);
    unmount();
    render(<RagExplorer />);
    await user.click(await screen.findByRole("button", { name: "Gerenciar minha chave" }));
    const restoredDialog = within(screen.getByRole("dialog"));
    expect(restoredDialog.getByRole("checkbox")).toBeChecked();
    await user.click(restoredDialog.getByRole("button", { name: "Remover chave" }));
    expect(window.sessionStorage.length).toBe(0);
    expect(screen.getByText("Demo · 12 perguntas restantes hoje")).toBeInTheDocument();

    await user.click(screen.getByRole("button", {
      name: /Qual é a taxa de administração anual informada na lâmina do Trend DI/i,
    }));
    const call = fetchMock.mock.calls.find(([url]) => url === "/api/ask");
    expect(call?.[1]?.headers).toEqual({ "Content-Type": "application/json" });
  });

  it("offers the key panel when the demo is exhausted", async () => {
    mockModeApi({
      status: 429,
      code: "demo_exhausted",
      message: "O demo atingiu o limite de hoje. Use sua chave para continuar.",
    });
    const user = userEvent.setup();
    render(<RagExplorer />);
    await screen.findByText("Demo · 12 perguntas restantes hoje");
    await user.click(screen.getByRole("button", {
      name: /Qual é a taxa de administração anual informada na lâmina do Trend DI/i,
    }));
    const alert = within(await screen.findByRole("alert"));
    expect(alert.getByText(/O demo atingiu o limite de hoje/)).toBeInTheDocument();
    await user.click(alert.getByRole("button", { name: "Continuar com minha chave" }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it.each([
    [401, "byok_invalid_key", "O provedor recusou sua chave."],
    [402, "byok_quota", "Os créditos ou a cota da sua chave acabaram."],
    [429, "byok_rate_limited", "O provedor limitou as requisições da sua chave."],
  ])("shows the provider-specific message for BYOK status %s", async (status, code, message) => {
    mockModeApi({ status, code, message });
    const user = userEvent.setup();
    render(<RagExplorer />);
    const dialog = await openPanel(user);
    await user.selectOptions(dialog.getByLabelText("Provedor"), "gemini");
    await user.type(dialog.getByLabelText("Chave de API"), key);
    await user.click(dialog.getByRole("button", { name: "Usar chave" }));
    await user.click(screen.getByRole("button", {
      name: /Qual é a taxa de administração anual informada na lâmina do Trend DI/i,
    }));
    const alert = within(await screen.findByRole("alert"));
    expect(alert.getByText(message)).toBeInTheDocument();
    expect(alert.getByRole("button", { name: "Revisar minha chave" })).toBeInTheDocument();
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

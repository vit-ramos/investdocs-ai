import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { HistoryItem } from "@/lib/types";
import { SessionHistory } from "../SessionHistory";

describe("SessionHistory", () => {
  const items: HistoryItem[] = [
    {
      id: "h1",
      question: "Qual a taxa do Trend DI?",
      fundIds: ["trend-di"],
      latencyMs: 410,
      createdAt: "2026-12-19T18:00:00.000Z",
      response: {
        answer: "0,20% a.a.",
        citations: [{ doc: "trend.pdf", page: 1, snippet: "0,20%" }],
        refused: false,
        trace_id: "t1",
      },
    },
    {
      id: "h2",
      question: "Qual a taxa do fundo Aurora?",
      fundIds: [],
      latencyMs: 280,
      createdAt: "2026-12-19T18:01:00.000Z",
      response: {
        answer: "Recusado.",
        citations: [],
        refused: true,
        trace_id: "t2",
      },
    },
  ];

  it("lists items, calls onSelect and clears history", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    const onClear = vi.fn();

    render(
      <SessionHistory items={items} onSelect={onSelect} onClear={onClear} />,
    );

    expect(screen.getByText("Histórico desta sessão (2)")).toBeInTheDocument();
    expect(screen.getByText("1 fonte(s)")).toBeInTheDocument();
    expect(screen.getByText("Recusado")).toBeInTheDocument();

    await user.click(
      screen.getByRole("button", { name: /Qual a taxa do Trend DI\?/i }),
    );
    expect(onSelect).toHaveBeenCalledWith(items[0]);

    await user.click(screen.getByRole("button", { name: /Limpar histórico/i }));
    expect(onClear).toHaveBeenCalledTimes(1);
  });
});

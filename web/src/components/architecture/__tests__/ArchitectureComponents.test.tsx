import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { ARCHITECTURE_SECTIONS } from "@/content/architecture";
import { AgentGraphDiagram } from "../AgentGraphDiagram";
import { ArchitectureToc } from "../ArchitectureToc";
import { FlowDiagram } from "../FlowDiagram";
import { HybridRetrievalDiagram } from "../HybridRetrievalDiagram";
import { InfraDiagram } from "../InfraDiagram";
import { IngestionDiagram } from "../IngestionDiagram";
import { ResultsTable } from "../ResultsTable";

describe("Architecture diagrams and navigation", () => {
  it("renders interactive FlowDiagram and updates active stage on click and keyboard", async () => {
    const user = userEvent.setup();
    render(<FlowDiagram />);

    expect(
      screen.getByRole("region", {
        name: /Detalhes da etapa 1: Ingestão e corpus/i,
      }),
    ).toBeInTheDocument();

    const retrievalButtons = screen.getAllByRole("button", {
      name: /Etapa 5: Busca híbrida \+ RRF/i,
    });
    await user.click(retrievalButtons[0]);

    expect(
      screen.getByRole("region", {
        name: /Detalhes da etapa 5: Busca híbrida \+ RRF/i,
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/VectorRetriever \(HNSW cosine\)/i),
    ).toBeInTheDocument();

    const agentButtons = screen.getAllByRole("button", {
      name: /Etapa 4: Agente LangGraph/i,
    });
    act(() => {
      agentButtons[0].focus();
    });
    await user.keyboard("{Enter}");

    expect(
      screen.getByRole("region", {
        name: /Detalhes da etapa 4: Agente LangGraph/i,
      }),
    ).toBeInTheDocument();
  });

  it("renders all architecture SVG diagrams with accessible labels", () => {
    render(
      <div>
        <IngestionDiagram />
        <HybridRetrievalDiagram />
        <AgentGraphDiagram />
        <InfraDiagram />
      </div>,
    );

    expect(
      screen.getByRole("img", {
        name: /Diagrama do pipeline de ingestão de PDFs/i,
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("img", {
        name: /Diagrama da busca híbrida com RRF e reranking opcional/i,
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("img", {
        name: /Diagrama de estados do agente LangGraph/i,
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("img", {
        name: /Diagrama de infraestrutura e deploy Vercel e Railway/i,
      }),
    ).toBeInTheDocument();
  });

  it("renders desktop sticky TOC and toggles mobile collapsible TOC", async () => {
    const user = userEvent.setup();
    render(<ArchitectureToc sections={ARCHITECTURE_SECTIONS} />);

    const desktopNav = screen.getByRole("navigation", {
      name: "Índice das seções",
    });
    expect(desktopNav).toBeInTheDocument();
    expect(desktopNav.querySelectorAll("a")).toHaveLength(
      ARCHITECTURE_SECTIONS.length,
    );

    const toggleButton = screen.getByRole("button", {
      name: /Índice da arquitetura/i,
    });
    expect(toggleButton).toHaveAttribute("aria-expanded", "false");

    await user.click(toggleButton);
    expect(toggleButton).toHaveAttribute("aria-expanded", "true");
    expect(
      screen.getByRole("navigation", {
        name: "Índice das seções (mobile)",
      }),
    ).toBeInTheDocument();

    const mobileLink = screen
      .getByRole("navigation", { name: "Índice das seções (mobile)" })
      .querySelector('a[href="#busca-hibrida"]');
    expect(mobileLink).not.toBeNull();
    await user.click(mobileLink!);
    expect(toggleButton).toHaveAttribute("aria-expanded", "false");
  });

  it("renders ResultsTable with placeholder measurements from results.ts", () => {
    render(<ResultsTable />);

    expect(screen.getByText("vector")).toBeInTheDocument();
    expect(screen.getByText("bm25")).toBeInTheDocument();
    expect(screen.getByText("hybrid")).toBeInTheDocument();
    expect(screen.getByText("hybrid+rerank")).toBeInTheDocument();
    expect(screen.getAllByText("Em medição").length).toBeGreaterThanOrEqual(10);
  });
});

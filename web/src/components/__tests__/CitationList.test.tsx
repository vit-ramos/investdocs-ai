import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { CitationList } from "../CitationList";

describe("CitationList", () => {
  const citations = [
    {
      doc: "trend-di_lamina_2026-11.pdf",
      page: 1,
      snippet: "Taxa de Administração: 0,20% ao ano sobre o patrimônio líquido.",
    },
    {
      doc: "trend-di_regulamento_2026.pdf",
      page: 14,
      snippet: "Art. 18. Remuneração fixa equivalente a 0,20% a.a.",
    },
  ];

  it("renders document names, pages and toggles snippets on click", async () => {
    const user = userEvent.setup();
    render(<CitationList citations={citations} />);

    expect(screen.getByText("Fontes citadas (2)")).toBeInTheDocument();
    expect(screen.getByText("trend-di_lamina_2026-11.pdf")).toBeInTheDocument();
    expect(screen.getByText("Página 1")).toBeInTheDocument();
    expect(
      screen.queryByText(/Taxa de Administração: 0,20%/),
    ).not.toBeInTheDocument();

    const firstTrigger = screen.getByRole("button", {
      name: /trend-di_lamina_2026-11\.pdf/i,
    });
    expect(firstTrigger).toHaveAttribute("aria-expanded", "false");

    await user.click(firstTrigger);
    expect(firstTrigger).toHaveAttribute("aria-expanded", "true");
    expect(
      screen.getByText(/Taxa de Administração: 0,20%/),
    ).toBeInTheDocument();

    await user.click(firstTrigger);
    expect(firstTrigger).toHaveAttribute("aria-expanded", "false");
    expect(
      screen.queryByText(/Taxa de Administração: 0,20%/),
    ).not.toBeInTheDocument();
  });

  it("expands and collapses all citations at once", async () => {
    const user = userEvent.setup();
    render(<CitationList citations={citations} />);

    await user.click(screen.getByRole("button", { name: "Expandir todas" }));
    expect(
      screen.getByText(/Taxa de Administração: 0,20%/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Art\. 18\. Remuneração fixa/),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Recolher todas" }));
    expect(
      screen.queryByText(/Art\. 18\. Remuneração fixa/),
    ).not.toBeInTheDocument();
  });
});

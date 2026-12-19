import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { FundSelector } from "../FundSelector";

const FUNDS = [
  { fund_id: "trend-di", fund_name: "Trend DI Simples FIRF" },
  { fund_id: "itau-privilege-di", fund_name: "Itaú Privilège DI FIC FI" },
  { fund_id: "brasil-soberano", fund_name: "Brasil Soberano RF LP" },
  { fund_id: "vertice-mm-cp", fund_name: "Vértice Multimercado Crédito Privado" },
  { fund_id: "alfa-renda-fixa", fund_name: "Alfa Renda Fixa Referenciado" },
];

function Harness() {
  const [selected, setSelected] = useState<string[]>([]);
  return (
    <FundSelector
      funds={FUNDS}
      selectedFundIds={selected}
      onChange={setSelected}
    />
  );
}

describe("FundSelector", () => {
  it("selects multiple funds, filters by search, and clears selection", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    const trigger = screen.getByRole("button", {
      name: /Todos os fundos disponíveis/i,
    });
    await user.click(trigger);

    const search = screen.getByPlaceholderText("Buscar fundo...");
    await user.type(search, "Trend");
    expect(screen.getByText("Trend DI Simples FIRF")).toBeInTheDocument();
    expect(
      screen.queryByText("Brasil Soberano RF LP"),
    ).not.toBeInTheDocument();

    await user.click(screen.getByLabelText(/Trend DI Simples FIRF/i));
    await user.clear(search);
    await user.click(screen.getByLabelText(/Brasil Soberano RF LP/i));

    expect(screen.getByText("2 fundos selecionados")).toBeInTheDocument();
    expect(
      screen.getByRole("button", {
        name: "Remover filtro Trend DI Simples FIRF",
      }),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Limpar seleção" }));
    expect(screen.getByText("Todos os fundos disponíveis")).toBeInTheDocument();
  });

  it("renders warning and retry action when loading funds fails", async () => {
    const user = userEvent.setup();
    const onRetry = vi.fn();

    render(
      <FundSelector
        funds={[]}
        selectedFundIds={[]}
        onChange={vi.fn()}
        error="Erro ao carregar fundos."
        onRetry={onRetry}
      />,
    );

    expect(screen.getByText("Erro ao carregar fundos.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Tentar novamente/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });
});

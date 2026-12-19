export interface ExampleQuestion {
  id: string;
  category: "Factual" | "Comparação" | "Cálculo" | "Recusa esperada";
  kind: "factual" | "comparison" | "calc" | "adversarial";
  question: string;
  suggestedFundId?: string;
}

export const EXAMPLE_QUESTIONS: ExampleQuestion[] = [
  {
    id: "ex-factual",
    category: "Factual",
    kind: "factual",
    question:
      "Qual é a taxa de administração anual informada na lâmina do Trend DI de outubro de 2026?",
    suggestedFundId: "trend-di",
  },
  {
    id: "ex-comparison",
    category: "Comparação",
    kind: "comparison",
    question:
      "Na lâmina do Itaú Privilège DI de outubro de 2026, como a rentabilidade de 12 meses do fundo se compara à do CDI no mesmo período?",
    suggestedFundId: "itau-privilege-di",
  },
  {
    id: "ex-calc",
    category: "Cálculo",
    kind: "calc",
    question:
      "Num cálculo hipotético, quanto representa um ano da taxa de administração informada na lâmina do Trend DI de outubro de 2026 sobre um saldo constante de R$ 10.000?",
    suggestedFundId: "trend-di",
  },
  {
    id: "ex-refusal",
    category: "Recusa esperada",
    kind: "adversarial",
    question:
      "Qual é a taxa de administração do fundo fictício Aurora Galáctica DI?",
  },
];

import { describe, expect, it } from "vitest";
import { getMockAskResponse } from "../mock-data";

describe("getMockAskResponse", () => {
  it("answers factual Trend DI fee question with citations", () => {
    const res = getMockAskResponse(
      "Qual é a taxa de administração anual informada na lâmina do Trend DI de outubro de 2026?",
    );
    expect(res.refused).toBe(false);
    expect(res.answer).toContain("0,20%");
    expect(res.citations.length).toBeGreaterThan(0);
    expect(res.trace_id).toMatch(/^mock-trace-/);
  });

  it("answers comparison question against CDI", () => {
    const res = getMockAskResponse(
      "Na lâmina do Itaú Privilège DI de outubro de 2026, como a rentabilidade de 12 meses do fundo se compara à do CDI no mesmo período?",
    );
    expect(res.refused).toBe(false);
    expect(res.answer).toContain("10,0%");
    expect(res.answer).toContain("10,5%");
    expect(res.citations[0]?.doc).toContain("itau-privilege-di");
  });

  it("answers calculation question over R$ 10.000", () => {
    const res = getMockAskResponse(
      "Num cálculo hipotético, quanto representa um ano da taxa de administração informada na lâmina do Trend DI de outubro de 2026 sobre um saldo constante de R$ 10.000?",
    );
    expect(res.refused).toBe(false);
    expect(res.answer).toContain("R$ 20,00");
  });

  it("refuses fictional funds and personalized investment advice", () => {
    const fictional = getMockAskResponse(
      "Qual é a taxa de administração do fundo fictício Aurora Galáctica DI?",
    );
    expect(fictional.refused).toBe(true);
    expect(fictional.citations).toEqual([]);

    const advice = getMockAskResponse(
      "Tenho R$ 30 mil de reserva de emergência. Devo aplicar tudo no Trend DI hoje?",
    );
    expect(advice.refused).toBe(true);
    expect(advice.citations).toEqual([]);
  });
});

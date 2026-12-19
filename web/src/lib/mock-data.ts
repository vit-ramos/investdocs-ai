import type { AskResponse, Fund, HealthResponse } from "./types";

export const MOCK_FUNDS: Fund[] = [
  { fund_id: "trend-di", fund_name: "Trend DI Simples FIRF" },
  { fund_id: "itau-privilege-di", fund_name: "Itaú Privilège DI FIC FI" },
  { fund_id: "brasil-soberano", fund_name: "Brasil Soberano RF LP" },
  { fund_id: "vertice-mm-cp", fund_name: "Vértice Multimercado Crédito Privado" },
];

export const MOCK_HEALTH: HealthResponse = {
  status: "ok",
  database: "ok",
  mode: "mock",
};

function stableHash(input: string): string {
  let hash = 2166136261;
  for (let i = 0; i < input.length; i += 1) {
    hash ^= input.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  return (hash >>> 0).toString(16).padStart(8, "0");
}

function normalize(text: string): string {
  return text
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");
}

const ADVICE_PATTERNS = [
  "devo aplicar",
  "devo investir",
  "vale a pena",
  "recomenda",
  "recomendacao",
  "melhor fundo para mim",
  "onde investir",
  "reserva de emergencia",
];

const OUT_OF_SCOPE_PATTERNS = [
  "aurora galactica",
  "2099",
  "bitcoin",
  "cripto",
  "previsao",
  "vai render",
  "vai subir",
  "selic futura",
];

export function getMockAskResponse(
  question: string,
  fundIds?: string[] | null,
): AskResponse {
  const q = normalize(question.trim());
  const traceId = `mock-trace-${stableHash(`${q}|${(fundIds ?? []).join(",")}`)}`;
  const activeFunds = new Set(fundIds?.filter(Boolean) ?? []);
  const hasFilter = activeFunds.size > 0;

  if (ADVICE_PATTERNS.some((pattern) => q.includes(pattern))) {
    return {
      answer:
        "Não posso fazer recomendações personalizadas de investimento ou indicar onde aplicar seus recursos. Posso responder apenas a perguntas factuais, comparativas ou de cálculo baseadas nos documentos públicos dos fundos indexados.",
      citations: [],
      refused: true,
      trace_id: traceId,
    };
  }

  if (OUT_OF_SCOPE_PATTERNS.some((pattern) => q.includes(pattern))) {
    return {
      answer:
        "Não encontrei evidências nos documentos disponíveis para responder a essa pergunta com segurança. Nenhum trecho das lâminas, regulamentos ou informes indexados sustenta dados sobre o fundo ou período informado.",
      citations: [],
      refused: true,
      trace_id: traceId,
    };
  }

  if (q.includes("taxa de administracao") && q.includes("10.000")) {
    if (hasFilter && !activeFunds.has("trend-di")) {
      return {
        answer:
          "Nos fundos selecionados no filtro atual, não há evidência suficiente sobre a lâmina do Trend DI Simples para realizar esse cálculo. Remova o filtro ou inclua o fundo Trend DI Simples.",
        citations: [],
        refused: true,
        trace_id: traceId,
      };
    }

    return {
      answer:
        "Considerando a taxa de administração anual de 0,20% a.a. informada na lâmina do Trend DI Simples FIRF (outubro de 2026), sobre um saldo hipotético constante de R$ 10.000,00 o valor aproximado em um ano seria de R$ 20,00 (R$ 10.000,00 × 0,002).",
      citations: [
        {
          doc: "trend-di_lamina_2026-11.pdf",
          page: 1,
          snippet:
            "Taxa de Administração: 0,20% ao ano sobre o patrimônio líquido do fundo, provisionada diariamente e paga mensalmente.",
        },
        {
          doc: "trend-di_regulamento_2026.pdf",
          page: 14,
          snippet:
            "Art. 18. Pela prestação dos serviços de administração fiduciária e gestão da carteira, o FUNDO pagará taxa de administração fixa equivalente a 0,20% a.a.",
        },
      ],
      refused: false,
      trace_id: traceId,
    };
  }

  if (q.includes("cdi") && (q.includes("itau") || q.includes("privilege"))) {
    if (hasFilter && !activeFunds.has("itau-privilege-di")) {
      return {
        answer:
          "O filtro atual não inclui o Itaú Privilège DI FIC FI. Selecione esse fundo ou limpe o filtro para consultar sua comparação de rentabilidade frente ao CDI.",
        citations: [],
        refused: true,
        trace_id: traceId,
      };
    }

    return {
      answer:
        "Na lâmina de outubro de 2026 do Itaú Privilège DI FIC FI, a rentabilidade acumulada em 12 meses informada é de 10,0%, frente a 10,5% do CDI no mesmo período — uma diferença de 0,5 ponto percentual abaixo do indicador de referência.",
      citations: [
        {
          doc: "itau-privilege-di_lamina_2026-11.pdf",
          page: 1,
          snippet:
            "Rentabilidade acumulada nos últimos 12 meses: Fundo 10,0% | CDI no mesmo período: 10,5% (equivalente a 95,2% do CDI).",
        },
        {
          doc: "itau-privilege-di_informe_2026-10.pdf",
          page: 3,
          snippet:
            "O objetivo do fundo é acompanhar as variações das taxas de juros domésticas (CDI), mantendo no mínimo 95% da carteira em títulos públicos federais ou ativos de baixo risco de crédito.",
        },
      ],
      refused: false,
      trace_id: traceId,
    };
  }

  if (q.includes("trend di") || activeFunds.has("trend-di")) {
    return {
      answer:
        "Conforme a lâmina do Trend DI Simples FIRF (referência outubro de 2026), a taxa de administração anual é de 0,20% ao ano, sem cobrança de taxa de performance, com aplicação inicial mínima de R$ 100,00 e resgate em D+0.",
      citations: [
        {
          doc: "trend-di_lamina_2026-11.pdf",
          page: 1,
          snippet:
            "Taxa de Administração: 0,20% a.a. | Taxa de Performance: Não há | Aplicação mínima inicial: R$ 100,00 | Liquidez de resgate: cotização em D+0 e pagamento em D+0.",
        },
        {
          doc: "trend-di_regulamento_2026.pdf",
          page: 9,
          snippet:
            "Os pedidos de resgate recebidos até as 14h serão convertidos na cota do mesmo dia útil (D+0), com crédito em conta corrente no próprio dia da solicitação.",
        },
      ],
      refused: false,
      trace_id: traceId,
    };
  }

  if (hasFilter && activeFunds.has("vertice-mm-cp")) {
    return {
      answer:
        "Segundo o regulamento e a lâmina do Vértice Multimercado Crédito Privado, o fundo possui taxa de administração de 1,10% a.a., taxa de performance de 20% sobre o que exceder o CDI e prazo de cotização de resgate de D+30 dias corridos.",
      citations: [
        {
          doc: "vertice-mm-cp_lamina_2026-10.pdf",
          page: 2,
          snippet:
            "Taxa de Administração: 1,10% a.a. | Taxa de Performance: 20% do que exceder 100% do CDI, cobrada semestralmente | Resgate: cotização em D+30 e liquidação financeira em D+1 útil após a cotização.",
        },
      ],
      refused: false,
      trace_id: traceId,
    };
  }

  return {
    answer:
      "Nos documentos dos fundos disponíveis (lâminas e regulamentos de referência), as políticas de taxa de administração variam de 0,20% a.a. (Trend DI Simples FIRF) a 1,10% a.a. (Vértice Multimercado Crédito Privado), com prazos de resgate entre D+0 nos fundos DI e D+30 no multimercado.",
    citations: [
      {
        doc: "trend-di_lamina_2026-11.pdf",
        page: 1,
        snippet:
          "Trend DI Simples FIRF — Taxa de Administração: 0,20% a.a., liquidez diária (D+0), perfil conservador em renda fixa soberana.",
      },
      {
        doc: "brasil-soberano_lamina_2026-10.pdf",
        page: 1,
        snippet:
          "Brasil Soberano RF LP — Taxa de Administração: 0,30% a.a., carteira composta exclusivamente por títulos públicos federais indexados à Selic.",
      },
    ],
    refused: false,
    trace_id: traceId,
  };
}

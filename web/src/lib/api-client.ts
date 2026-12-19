import { getMockAskResponse, MOCK_FUNDS, MOCK_HEALTH } from "./mock-data";
import { LLM_HEADERS, MOCK_PUBLIC_CONFIG, type ByokCredentials, type PublicConfig } from "./byok";
import type {
  ApiErrorBody,
  AskRequest,
  AskResponse,
  Fund,
  HealthResponse,
} from "./types";

export class ApiClientError extends Error {
  status: number;
  code: string;
  retryAfterSeconds?: number;
  isNetworkError: boolean;
  requestId?: string;

  constructor(params: {
    message: string;
    status: number;
    code?: string;
    retryAfterSeconds?: number;
    isNetworkError?: boolean;
    requestId?: string;
  }) {
    super(params.message);
    this.name = "ApiClientError";
    this.status = params.status;
    this.code = params.code ?? "api_error";
    this.retryAfterSeconds = params.retryAfterSeconds;
    this.isNetworkError = params.isNetworkError ?? false;
    this.requestId = params.requestId;
  }
}

export function isDirectApiMode(): boolean {
  return (
    process.env.NEXT_PUBLIC_API_DIRECT === "1" &&
    Boolean(process.env.NEXT_PUBLIC_API_URL?.trim())
  );
}

export function isClientMockMode(): boolean {
  return process.env.NEXT_PUBLIC_USE_MOCK === "1";
}

function getEndpointUrl(resource: "health" | "funds" | "ask" | "config/public"): string {
  if (isDirectApiMode()) {
    const base = process.env.NEXT_PUBLIC_API_URL!.trim().replace(/\/+$/, "");
    return `${base}/${resource}`;
  }
  return `/api/${resource}`;
}

export async function fetchPublicConfig(signal?: AbortSignal): Promise<PublicConfig> {
  if (isDirectApiMode() && isClientMockMode()) {
    return MOCK_PUBLIC_CONFIG;
  }

  const resp = await fetch(getEndpointUrl("config/public"), { cache: "no-store", signal });
  if (!resp.ok) {
    throw await parseErrorResponse(resp);
  }
  return resp.json() as Promise<PublicConfig>;
}

async function parseErrorResponse(resp: Response): Promise<ApiClientError> {
  const retryHeader = resp.headers.get("retry-after");
  const retryAfter = retryHeader ? Number.parseInt(retryHeader, 10) : undefined;

  let body: ApiErrorBody | null = null;
  try {
    body = (await resp.json()) as ApiErrorBody;
  } catch {
    body = null;
  }

  const message =
    body?.error?.message ||
    body?.detail ||
    (resp.status === 429
      ? "Limite de perguntas atingido no momento. Aguarde alguns instantes."
      : `Erro ${resp.status} ao consultar a API.`);

  return new ApiClientError({
    message,
    status: resp.status,
    code: body?.error?.code ?? (resp.status === 429 ? "rate_limited" : "http_error"),
    retryAfterSeconds: Number.isFinite(retryAfter) ? retryAfter : undefined,
    requestId: body?.error?.request_id,
  });
}

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  if (isDirectApiMode() && isClientMockMode()) {
    return MOCK_HEALTH;
  }

  try {
    const resp = await fetch(getEndpointUrl("health"), {
      method: "GET",
      cache: "no-store",
      signal,
    });

    if (resp.status === 503) {
      return { status: "degraded", database: "error" };
    }
    if (!resp.ok) {
      return { status: "offline" };
    }

    const data = (await resp.json()) as HealthResponse;
    return {
      status: data.status ?? "ok",
      database: data.database,
      mode: data.mode ?? (isDirectApiMode() ? "direct" : "proxy"),
    };
  } catch {
    return { status: "offline" };
  }
}

export async function fetchFunds(signal?: AbortSignal): Promise<Fund[]> {
  if (isDirectApiMode() && isClientMockMode()) {
    return MOCK_FUNDS;
  }

  let resp: Response;
  try {
    resp = await fetch(getEndpointUrl("funds"), {
      method: "GET",
      cache: "no-store",
      signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new ApiClientError({
      message: "Não foi possível carregar a lista de fundos.",
      status: 0,
      code: "network_error",
      isNetworkError: true,
    });
  }

  if (!resp.ok) {
    throw await parseErrorResponse(resp);
  }

  const data = (await resp.json()) as unknown;
  if (!Array.isArray(data)) {
    throw new ApiClientError({
      message: "Resposta inesperada ao listar os fundos.",
      status: 500,
      code: "invalid_payload",
    });
  }

  return data.filter(
    (item): item is Fund =>
      Boolean(item) &&
      typeof item === "object" &&
      typeof (item as Fund).fund_id === "string" &&
      typeof (item as Fund).fund_name === "string",
  );
}

export interface AskResult {
  response: AskResponse;
  latencyMs: number;
}

export async function askQuestion(
  payload: AskRequest,
  signal?: AbortSignal,
  credentials?: ByokCredentials | null,
): Promise<AskResult> {
  const startedAt = performance.now();

  if (isDirectApiMode() && isClientMockMode()) {
    await new Promise((resolve) => setTimeout(resolve, 350));
    return {
      response: getMockAskResponse(payload.question, payload.fund_ids),
      latencyMs: Math.round(performance.now() - startedAt),
    };
  }

  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (credentials) {
    headers[LLM_HEADERS.provider] = credentials.provider;
    headers[LLM_HEADERS.apiKey] = credentials.apiKey;
    if (credentials.model) {
      headers[LLM_HEADERS.model] = credentials.model;
    }
  }

  let resp: Response;
  try {
    resp = await fetch(getEndpointUrl("ask"), {
      method: "POST",
      headers,
      redirect: credentials ? "error" : "follow",
      body: JSON.stringify({
        question: payload.question,
        fund_ids:
          payload.fund_ids && payload.fund_ids.length > 0
            ? payload.fund_ids
            : null,
      }),
      signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new ApiClientError({
      message:
        "Falha de rede ao consultar a API. Verifique sua conexão ou se o servidor está ativo.",
      status: 0,
      code: "network_error",
      isNetworkError: true,
    });
  }

  if (!resp.ok) {
    throw await parseErrorResponse(resp);
  }

  const data = (await resp.json()) as AskResponse;
  return {
    response: {
      answer: data.answer ?? "",
      citations: Array.isArray(data.citations) ? data.citations : [],
      refused: Boolean(data.refused),
      trace_id: data.trace_id ?? null,
    },
    latencyMs: Math.round(performance.now() - startedAt),
  };
}

export interface Fund {
  fund_id: string;
  fund_name: string;
}

export interface Citation {
  doc: string;
  page: number;
  snippet: string;
}

export interface AskRequest {
  question: string;
  fund_ids?: string[] | null;
}

export interface AskResponse {
  answer: string;
  citations: Citation[];
  refused: boolean;
  trace_id: string | null;
}

export interface HealthResponse {
  status: "ok" | "degraded" | "offline" | "mock";
  database?: string;
  mode?: "mock" | "proxy" | "direct";
}

export interface ApiErrorBody {
  error?: {
    code?: string;
    message?: string;
    request_id?: string;
  };
  detail?: string;
}

export interface HistoryItem {
  id: string;
  question: string;
  fundIds: string[];
  response: AskResponse;
  latencyMs: number;
  createdAt: string;
}

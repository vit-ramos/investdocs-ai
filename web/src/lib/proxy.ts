import { NextResponse } from "next/server";
import { LLM_HEADERS } from "./byok";

const DEFAULT_API_URL = "http://localhost:8000";

export function isServerMockMode(): boolean {
  return (
    process.env.USE_MOCK === "1" ||
    process.env.NEXT_PUBLIC_USE_MOCK === "1"
  );
}

export function getUpstreamBaseUrl(): string {
  const raw =
    process.env.API_URL?.trim() ||
    process.env.NEXT_PUBLIC_API_URL?.trim() ||
    DEFAULT_API_URL;
  return raw.replace(/\/+$/, "");
}

interface ForwardOptions {
  method?: "GET" | "POST";
  body?: string;
  timeoutMs?: number;
  requestId?: string | null;
  llmHeaders?: Headers;
}

export async function forwardToApi(
  path: string,
  options: ForwardOptions = {},
): Promise<NextResponse> {
  const { method = "GET", body, timeoutMs = 15_000, requestId, llmHeaders } = options;
  const targetUrl = `${getUpstreamBaseUrl()}${path}`;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  const headers: Record<string, string> = {
    Accept: "application/json",
  };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (requestId) {
    headers["X-Request-ID"] = requestId;
  }
  for (const name of Object.values(LLM_HEADERS)) {
    const value = llmHeaders?.get(name);
    if (value != null) {
      headers[name] = value;
    }
  }

  try {
    const upstream = await fetch(targetUrl, {
      method,
      headers,
      body,
      cache: "no-store",
      // Fetch forwards custom headers on redirects, including to different origins.
      redirect: llmHeaders?.has(LLM_HEADERS.apiKey) ? "error" : "follow",
      signal: controller.signal,
    });

    const text = await upstream.text();
    const responseHeaders = new Headers({
      "Cache-Control": "no-store",
      "Content-Type": upstream.headers.get("content-type") || "application/json",
    });

    const retryAfter = upstream.headers.get("retry-after");
    if (retryAfter) {
      responseHeaders.set("Retry-After", retryAfter);
    }
    const upstreamReqId = upstream.headers.get("x-request-id");
    if (upstreamReqId) {
      responseHeaders.set("X-Request-ID", upstreamReqId);
    }

    return new NextResponse(text, {
      status: upstream.status,
      headers: responseHeaders,
    });
  } catch (error) {
    const isTimeout = error instanceof Error && error.name === "AbortError";
    return NextResponse.json(
      {
        error: {
          code: isTimeout ? "gateway_timeout" : "unavailable",
          message: isTimeout
            ? "A API demorou mais do que o esperado para responder."
            : "Não foi possível conectar à API do InvestDocs AI.",
        },
      },
      {
        status: isTimeout ? 504 : 503,
        headers: { "Cache-Control": "no-store" },
      },
    );
  } finally {
    clearTimeout(timer);
  }
}

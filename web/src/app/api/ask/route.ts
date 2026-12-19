import { type NextRequest, NextResponse } from "next/server";
import { getMockAskResponse } from "@/lib/mock-data";
import { forwardToApi, isServerMockMode } from "@/lib/proxy";

export const dynamic = "force-dynamic";

interface AskPayload {
  question?: unknown;
  fund_ids?: unknown;
}

export async function POST(request: NextRequest): Promise<NextResponse> {
  let rawBody: string;
  let parsed: AskPayload;

  try {
    rawBody = await request.text();
    parsed = JSON.parse(rawBody) as AskPayload;
  } catch {
    return NextResponse.json(
      {
        error: {
          code: "bad_request",
          message: "Corpo da requisição JSON inválido.",
        },
      },
      { status: 400, headers: { "Cache-Control": "no-store" } },
    );
  }

  if (isServerMockMode()) {
    const question =
      typeof parsed?.question === "string" ? parsed.question.trim() : "";
    if (!question || question.length > 1000) {
      return NextResponse.json(
        {
          error: {
            code: "validation_error",
            message: "A pergunta deve ter entre 1 e 1000 caracteres.",
          },
        },
        { status: 422, headers: { "Cache-Control": "no-store" } },
      );
    }

    const fundIds = Array.isArray(parsed?.fund_ids)
      ? parsed.fund_ids.filter((id): id is string => typeof id === "string")
      : null;

    await new Promise((resolve) => setTimeout(resolve, 350));

    return NextResponse.json(getMockAskResponse(question, fundIds), {
      status: 200,
      headers: { "Cache-Control": "no-store" },
    });
  }

  return forwardToApi("/ask", {
    method: "POST",
    body: rawBody,
    timeoutMs: 90_000,
    requestId: request.headers.get("x-request-id"),
    llmHeaders: request.headers,
  });
}

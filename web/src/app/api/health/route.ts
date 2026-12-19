import { NextResponse } from "next/server";
import { MOCK_HEALTH } from "@/lib/mock-data";
import { forwardToApi, isServerMockMode } from "@/lib/proxy";

export const dynamic = "force-dynamic";

export async function GET(): Promise<NextResponse> {
  if (isServerMockMode()) {
    return NextResponse.json(MOCK_HEALTH, {
      status: 200,
      headers: { "Cache-Control": "no-store" },
    });
  }

  return forwardToApi("/health", { method: "GET", timeoutMs: 8_000 });
}

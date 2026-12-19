import { NextResponse } from "next/server";
import { MOCK_FUNDS } from "@/lib/mock-data";
import { forwardToApi, isServerMockMode } from "@/lib/proxy";

export const dynamic = "force-dynamic";

export async function GET(): Promise<NextResponse> {
  if (isServerMockMode()) {
    return NextResponse.json(MOCK_FUNDS, {
      status: 200,
      headers: { "Cache-Control": "no-store" },
    });
  }

  return forwardToApi("/funds", { method: "GET", timeoutMs: 15_000 });
}

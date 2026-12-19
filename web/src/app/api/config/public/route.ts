import { NextResponse } from "next/server";
import { MOCK_PUBLIC_CONFIG } from "@/lib/byok";
import { forwardToApi, isServerMockMode } from "@/lib/proxy";

export const dynamic = "force-dynamic";

export async function GET(): Promise<NextResponse> {
  if (isServerMockMode()) {
    return NextResponse.json(MOCK_PUBLIC_CONFIG, {
      headers: { "Cache-Control": "no-store" },
    });
  }
  return forwardToApi("/config/public");
}

import { NextRequest } from "next/server";
import { afterEach, expect, it, vi } from "vitest";
import { POST } from "@/app/api/ask/route";
import { GET } from "@/app/api/config/public/route";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
});

it("forwards only the allowed LLM headers and blocks redirects with a key", async () => {
  vi.stubEnv("USE_MOCK", "0");
  vi.stubEnv("NEXT_PUBLIC_USE_MOCK", "0");
  vi.stubEnv("API_URL", "https://api.test");
  const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(Response.json({ answer: "ok" }));
  const request = new NextRequest("https://site.test/api/ask", {
    method: "POST",
    headers: {
      "X-LLM-Provider": "gemini",
      "X-LLM-Api-Key": "AIzaExampleVisitorKey",
      "X-LLM-Model": "gemini-3.8-flash",
      "X-LLM-Unknown": "ignored",
      "X-Request-ID": "request-1",
      Cookie: "ignored",
      Authorization: "ignored",
    },
    body: JSON.stringify({ question: "Prazo?" }),
  });
  expect((await POST(request)).status).toBe(200);
  expect(fetchMock).toHaveBeenCalledWith("https://api.test/ask", expect.objectContaining({
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
      "X-Request-ID": "request-1",
      "X-LLM-Provider": "gemini",
      "X-LLM-Api-Key": "AIzaExampleVisitorKey",
      "X-LLM-Model": "gemini-3.8-flash",
    },
    redirect: "error",
  }));
});

it("preserves mock mode without contacting an upstream or advertising BYOK", async () => {
  vi.stubEnv("USE_MOCK", "1");
  const fetchMock = vi.spyOn(globalThis, "fetch");
  const config = await GET();
  expect(await config.json()).toEqual({
    demo_enabled: true, demo_remaining_today: null, byok_models: {},
  });
  expect((await POST(new NextRequest("https://site.test/api/ask", {
    method: "POST",
    headers: { "X-LLM-Api-Key": "discarded" },
    body: JSON.stringify({ question: "Prazo?" }),
  }))).status).toBe(200);
  expect(fetchMock).not.toHaveBeenCalled();
});

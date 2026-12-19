import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiStatusBadge } from "../ApiStatusBadge";

describe("ApiStatusBadge", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("displays API online when health returns ok", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ status: "ok", database: "ok" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    render(<ApiStatusBadge />);

    await waitFor(() => {
      expect(screen.getByText("API online")).toBeInTheDocument();
    });
  });

  it("displays API degradada when health returns 503", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ status: "degraded", database: "error" }), {
        status: 503,
        headers: { "Content-Type": "application/json" },
      }),
    );

    render(<ApiStatusBadge />);

    await waitFor(() => {
      expect(screen.getByText("API degradada")).toBeInTheDocument();
    });
  });

  it("displays API offline when fetch rejects", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("Network error"));

    render(<ApiStatusBadge />);

    await waitFor(() => {
      expect(screen.getByText("API offline")).toBeInTheDocument();
    });
  });
});

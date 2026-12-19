import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ARCHITECTURE_SECTIONS } from "@/content/architecture";
import ArquiteturaPage from "../page";

describe("ArquiteturaPage", () => {
  it("renders all 11 required sections with matching anchor ids and GitHub links", () => {
    const { container } = render(<ArquiteturaPage />);

    expect(
      screen.getByRole("heading", {
        level: 1,
        name: /Arquitetura do InvestDocs AI/i,
      }),
    ).toBeInTheDocument();

    for (const section of ARCHITECTURE_SECTIONS) {
      const el = container.querySelector(`#${section.id}`);
      expect(el).not.toBeNull();
    }

    expect(screen.getAllByText(/corpus-2026-12/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/500 tokens · overlap 80/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/1 \/ \(60 \+ rank\)/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/AGENT_MAX_STEPS=5/i).length).toBeGreaterThan(0);
    expect(
      screen.getByText(/Modo BYOK \(Bring Your Own Key\)/i),
    ).toBeInTheDocument();

    const githubLinks = Array.from(container.querySelectorAll("a")).filter(
      (link) =>
        link.href.startsWith(
          "https://github.com/vit-ramos/investdocs-ai/blob/main/",
        ),
    );
    expect(githubLinks.length).toBeGreaterThan(15);
  });
});

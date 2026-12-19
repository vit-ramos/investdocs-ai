"use client";

import { useEffect, useState } from "react";
import { ChevronDown, List } from "lucide-react";
import type { ArchitectureSectionMeta } from "@/content/architecture";

interface ArchitectureTocProps {
  sections: ArchitectureSectionMeta[];
}

export function ArchitectureToc({ sections }: ArchitectureTocProps) {
  const [activeId, setActiveId] = useState<string>(sections[0]?.id ?? "");
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    if (typeof IntersectionObserver === "undefined") {
      return;
    }

    const elements = sections
      .map((section) => document.getElementById(section.id))
      .filter((el): el is HTMLElement => el !== null);

    if (elements.length === 0) {
      return;
    }

    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((entry) => entry.isIntersecting)
          .sort(
            (a, b) => a.boundingClientRect.top - b.boundingClientRect.top,
          );
        if (visible[0]?.target.id) {
          setActiveId(visible[0].target.id);
        }
      },
      {
        rootMargin: "-15% 0px -70% 0px",
        threshold: 0,
      },
    );

    for (const element of elements) {
      observer.observe(element);
    }

    return () => observer.disconnect();
  }, [sections]);

  return (
    <>
      {/* Mobile collapsible index */}
      <div className="mb-6 lg:hidden">
        <div className="rounded-xl border border-line bg-surface">
          <button
            type="button"
            aria-expanded={mobileOpen}
            aria-controls="arquitetura-toc-mobile"
            onClick={() => setMobileOpen((prev) => !prev)}
            className="flex min-h-11 w-full items-center justify-between gap-2 px-4 py-2.5 text-left text-sm font-semibold text-ink"
          >
            <span className="inline-flex items-center gap-2">
              <List className="h-4 w-4 text-accent-text" aria-hidden="true" />
              <span>Índice da arquitetura</span>
            </span>
            <ChevronDown
              className={`h-4 w-4 text-ink-muted transition-transform ${
                mobileOpen ? "rotate-180" : ""
              }`}
              aria-hidden="true"
            />
          </button>
          {mobileOpen && (
            <nav
              id="arquitetura-toc-mobile"
              aria-label="Índice das seções (mobile)"
              className="border-t border-line px-3 py-2.5"
            >
              <ol className="grid gap-1 sm:grid-cols-2">
                {sections.map((section) => {
                  const isActive = activeId === section.id;
                  return (
                    <li key={section.id}>
                      <a
                        href={`#${section.id}`}
                        onClick={() => {
                          setActiveId(section.id);
                          setMobileOpen(false);
                        }}
                        aria-current={isActive ? "location" : undefined}
                        className={`flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors ${
                          isActive
                            ? "bg-accent-soft text-accent-text"
                            : "text-ink-muted hover:bg-surface-muted hover:text-ink"
                        }`}
                      >
                        <span className="font-mono text-[11px] opacity-75">
                          {section.number}
                        </span>
                        <span>{section.shortTitle}</span>
                      </a>
                    </li>
                  );
                })}
              </ol>
            </nav>
          )}
        </div>
      </div>

      {/* Desktop sticky sidebar */}
      <aside className="hidden lg:block">
        <nav
          aria-label="Índice das seções"
          className="sticky top-24 rounded-2xl border border-line bg-surface p-4"
        >
          <p className="mb-3 flex items-center gap-2 text-xs font-semibold tracking-wider text-ink-muted uppercase">
            <List className="h-3.5 w-3.5 text-accent-text" aria-hidden="true" />
            <span>Nesta página</span>
          </p>
          <ol className="space-y-1">
            {sections.map((section) => {
              const isActive = activeId === section.id;
              return (
                <li key={section.id}>
                  <a
                    href={`#${section.id}`}
                    onClick={() => setActiveId(section.id)}
                    aria-current={isActive ? "location" : undefined}
                    className={`flex items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors ${
                      isActive
                        ? "bg-accent-soft text-accent-text"
                        : "text-ink-muted hover:bg-surface-muted hover:text-ink"
                    }`}
                  >
                    <span className="font-mono text-[11px] opacity-75">
                      {section.number}
                    </span>
                    <span className="truncate">{section.shortTitle}</span>
                  </a>
                </li>
              );
            })}
          </ol>
        </nav>
      </aside>
    </>
  );
}

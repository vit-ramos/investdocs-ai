"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ApiStatusBadge } from "./ApiStatusBadge";
import { ThemeToggle } from "./ThemeToggle";

const NAV_ITEMS = [
  { href: "/", label: "Consulta" },
  { href: "/arquitetura", label: "Arquitetura" },
];

export function SiteHeader() {
  const pathname = usePathname();

  return (
    <header className="sticky top-0 z-30 border-b border-line bg-bg/90 backdrop-blur-md">
      <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-6">
          <Link
            href="/"
            className="inline-flex items-center gap-2.5 text-sm font-semibold tracking-tight text-ink sm:text-base"
          >
            <span
              className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-accent text-accent-ink"
              aria-hidden="true"
            >
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="h-4 w-4"
              >
                <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                <path d="M14 2v6h6" />
                <path d="M9 15l2 2 4-4" />
              </svg>
            </span>
            <span>InvestDocs AI</span>
          </Link>

          <nav aria-label="Principal" className="flex items-center gap-1">
            {NAV_ITEMS.map((item) => {
              const isCurrent =
                item.href === "/"
                  ? pathname === "/"
                  : pathname?.startsWith(item.href);

              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={isCurrent ? "page" : undefined}
                  className={`rounded-lg px-3 py-1.5 text-sm font-medium transition-colors ${
                    isCurrent
                      ? "bg-accent-soft text-accent-text underline decoration-2 underline-offset-4"
                      : "text-ink-muted hover:bg-surface-muted hover:text-ink"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="flex items-center gap-2.5">
          <ApiStatusBadge />
          <ThemeToggle />
        </div>
      </div>
    </header>
  );
}

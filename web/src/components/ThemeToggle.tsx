"use client";

import { Moon, Sun } from "lucide-react";
import { useSyncExternalStore } from "react";

type Scheme = "light" | "dark" | "system";

const schemeListeners = new Set<() => void>();

function notifySchemeChange() {
  for (const listener of schemeListeners) {
    listener();
  }
}

function subscribeScheme(listener: () => void): () => void {
  schemeListeners.add(listener);
  if (typeof window === "undefined") {
    return () => schemeListeners.delete(listener);
  }
  const onStorage = (event: StorageEvent) => {
    if (event.key === "color-scheme") {
      applySchemeToMeta(getStoredSchemeSnapshot());
      listener();
    }
  };
  window.addEventListener("storage", onStorage);
  return () => {
    schemeListeners.delete(listener);
    window.removeEventListener("storage", onStorage);
  };
}

function getStoredSchemeSnapshot(): Scheme {
  if (typeof window === "undefined") {
    return "system";
  }
  try {
    const val = window.localStorage.getItem("color-scheme");
    if (val === "light" || val === "dark") {
      return val;
    }
  } catch {
    // ignore storage errors
  }
  return "system";
}

function subscribeSystemScheme(listener: () => void): () => void {
  if (typeof window === "undefined" || !window.matchMedia) {
    return () => {};
  }
  const media = window.matchMedia("(prefers-color-scheme: dark)");
  media.addEventListener("change", listener);
  return () => media.removeEventListener("change", listener);
}

function getSystemSchemeSnapshot(): "light" | "dark" {
  if (typeof window === "undefined" || !window.matchMedia) {
    return "light";
  }
  return window.matchMedia("(prefers-color-scheme: dark)").matches
    ? "dark"
    : "light";
}

function applySchemeToMeta(scheme: Scheme): void {
  if (typeof document === "undefined") {
    return;
  }
  const meta = document.querySelector('meta[name="color-scheme"]');
  if (meta) {
    meta.setAttribute("content", scheme === "system" ? "light dark" : scheme);
  }
}

export function ThemeToggle() {
  const scheme = useSyncExternalStore(
    subscribeScheme,
    getStoredSchemeSnapshot,
    () => "system" as Scheme,
  );
  const systemScheme = useSyncExternalStore(
    subscribeSystemScheme,
    getSystemSchemeSnapshot,
    () => "light" as const,
  );

  const effectiveScheme = scheme === "system" ? systemScheme : scheme;

  function handleToggle() {
    const target: "light" | "dark" =
      effectiveScheme === "dark" ? "light" : "dark";
    const nextScheme: Scheme = target === systemScheme ? "system" : target;

    try {
      if (nextScheme === "system") {
        window.localStorage.removeItem("color-scheme");
      } else {
        window.localStorage.setItem("color-scheme", nextScheme);
      }
    } catch {
      // ignore storage errors
    }

    applySchemeToMeta(nextScheme);
    notifySchemeChange();
  }

  const label =
    effectiveScheme === "dark" ? "Ativar tema claro" : "Ativar tema escuro";

  return (
    <button
      type="button"
      onClick={handleToggle}
      aria-label={label}
      title={label}
      className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-line bg-surface text-ink-muted transition-colors hover:border-line-strong hover:text-ink"
    >
      {effectiveScheme === "dark" ? (
        <Sun className="h-4 w-4" aria-hidden="true" />
      ) : (
        <Moon className="h-4 w-4" aria-hidden="true" />
      )}
    </button>
  );
}

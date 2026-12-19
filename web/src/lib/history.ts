import type { HistoryItem } from "./types";

const STORAGE_KEY = "investdocs:session-history:v1";
export const MAX_HISTORY_ITEMS = 10;

const EMPTY_HISTORY: HistoryItem[] = [];
const listeners = new Set<() => void>();
let cachedRaw: string | null | undefined;
let cachedParsed: HistoryItem[] = EMPTY_HISTORY;

function notifyListeners(): void {
  cachedRaw = undefined;
  for (const listener of listeners) {
    listener();
  }
}

export function subscribeHistory(listener: () => void): () => void {
  listeners.add(listener);
  if (typeof window === "undefined") {
    return () => listeners.delete(listener);
  }
  const onStorage = (event: StorageEvent) => {
    if (event.key === STORAGE_KEY) {
      cachedRaw = undefined;
      listener();
    }
  };
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", onStorage);
  };
}

export function getServerHistorySnapshot(): HistoryItem[] {
  return EMPTY_HISTORY;
}

export function loadHistory(): HistoryItem[] {
  if (typeof window === "undefined") {
    return EMPTY_HISTORY;
  }
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (raw === cachedRaw) {
      return cachedParsed;
    }
    cachedRaw = raw;
    if (!raw) {
      cachedParsed = EMPTY_HISTORY;
      return cachedParsed;
    }
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) {
      cachedParsed = EMPTY_HISTORY;
      return cachedParsed;
    }
    cachedParsed = parsed.filter(
      (item): item is HistoryItem =>
        Boolean(item) &&
        typeof item === "object" &&
        typeof (item as HistoryItem).id === "string" &&
        typeof (item as HistoryItem).question === "string" &&
        Boolean((item as HistoryItem).response),
    );
    return cachedParsed;
  } catch {
    return EMPTY_HISTORY;
  }
}

export function saveHistoryItem(item: HistoryItem): HistoryItem[] {
  const current = loadHistory();
  const deduped = current.filter(
    (entry) =>
      entry.question !== item.question ||
      entry.fundIds.join(",") !== item.fundIds.join(","),
  );
  const next = [item, ...deduped].slice(0, MAX_HISTORY_ITEMS);
  if (typeof window !== "undefined") {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
      notifyListeners();
    } catch {
      // Ignore quota / storage access errors
    }
  }
  return next;
}

export function clearHistory(): void {
  if (typeof window === "undefined") {
    return;
  }
  try {
    window.localStorage.removeItem(STORAGE_KEY);
    notifyListeners();
  } catch {
    // Ignore storage access errors
  }
}

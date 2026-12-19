"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { isDirectApiMode } from "@/lib/api-client";
import {
  PROVIDER_LABELS,
  type ByokCredentials,
  type LlmProvider,
  type PublicConfig,
} from "@/lib/byok";

const STORAGE_KEY = "investdocs-byok";
const fieldClass = "w-full rounded-lg border border-line-strong bg-surface px-3 py-2 text-ink";
const buttonClass = "min-h-10 rounded-lg border border-line-strong px-3 py-2 text-sm font-semibold";

function subscribeStorage(onChange: () => void) {
  window.addEventListener("storage", onChange);
  return () => window.removeEventListener("storage", onChange);
}

function readStoredKey(): string | null {
  try {
    return window.sessionStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

function parseStoredKey(value: string | null): ByokCredentials | null {
  if (!value) return null;
  try {
    const saved = JSON.parse(value) as ByokCredentials;
    if (
      Object.hasOwn(PROVIDER_LABELS, saved.provider) &&
      typeof saved.apiKey === "string" &&
      saved.apiKey.length > 0 && saved.apiKey.length <= 512 &&
      (saved.model === undefined || typeof saved.model === "string")
    ) {
      return saved;
    }
  } catch {
    // A blocked or malformed storage entry should not prevent using the demo.
  }
  return null;
}

export function useByokCredentials() {
  const saved = useSyncExternalStore(subscribeStorage, readStoredKey, () => null);
  const [selection, setSelection] = useState<{
    credentials: ByokCredentials | null;
    remembered: boolean;
  }>();
  const [storageError, setStorageError] = useState<string | null>(null);
  const storedCredentials = parseStoredKey(saved);

  function updateKey(credentials: ByokCredentials | null, remember = false) {
    try {
      if (credentials && remember) {
        window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(credentials));
      } else {
        window.sessionStorage.removeItem(STORAGE_KEY);
      }
      setStorageError(null);
    } catch {
      setStorageError(remember
        ? "O navegador bloqueou o armazenamento da chave. Ela ficará apenas nesta página."
        : "Não foi possível limpar a chave na sessão. Feche a aba para encerrar a sessão.");
      remember = false;
    }
    setSelection({ credentials, remembered: Boolean(credentials && remember) });
  }

  return {
    credentials: selection === undefined ? storedCredentials : selection.credentials,
    remembered: selection?.remembered ?? Boolean(storedCredentials),
    storageError,
    updateKey,
  };
}

export function ModeIndicator({
  config,
  credentials,
}: {
  config: PublicConfig | null;
  credentials: ByokCredentials | null;
}) {
  const model = credentials &&
    (credentials.model || config?.byok_models[credentials.provider]?.[0]);
  const mode = credentials
    ? `Sua chave · ${PROVIDER_LABELS[credentials.provider]}${model ? ` / ${model}` : ""}`
    : config?.demo_enabled === false
      ? "Demo indisponível"
      : config?.demo_remaining_today != null
        ? `Demo · ${config.demo_remaining_today} ${config.demo_remaining_today === 1 ? "pergunta restante" : "perguntas restantes"} hoje`
        : "Demo";

  return <p aria-live="polite" className="text-sm font-medium text-ink">{mode}</p>;
}

export function ByokDialog({
  config,
  credentials,
  remembered,
  onSave,
  onClose,
}: {
  config: PublicConfig;
  credentials: ByokCredentials | null;
  remembered: boolean;
  onSave: (credentials: ByokCredentials | null, remember?: boolean) => void;
  onClose: () => void;
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const providers = (Object.keys(PROVIDER_LABELS) as LlmProvider[])
    .filter((provider) => config.byok_models[provider]?.length);
  const [provider, setProvider] = useState(
    credentials && providers.includes(credentials.provider) ? credentials.provider : providers[0],
  );
  const models = config.byok_models[provider] ?? [];
  const [model, setModel] = useState(
    credentials?.provider === provider ? credentials.model ?? "" : "",
  );
  const alternateModels = models.slice(1);
  const selectedModel = alternateModels.includes(model) ? model : "";
  const [remember, setRemember] = useState(remembered);
  const canKeepKey = credentials?.provider === provider;

  useEffect(() => {
    const dialog = dialogRef.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);

  return (
    <dialog
      ref={dialogRef}
      onClose={(event) => { if (!event.currentTarget.open) onClose(); }}
      aria-labelledby="byok-title"
      className="m-auto w-[min(32rem,calc(100%-2rem))] max-h-[90dvh] overflow-y-auto rounded-2xl border border-line bg-surface p-5 text-ink shadow-xl backdrop:bg-black/50 sm:p-6"
    >
      <form
        autoComplete="off"
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          const value = new FormData(event.currentTarget).get("apiKey");
          const apiKey = (typeof value === "string" ? value.trim() : "") ||
            (canKeepKey ? credentials.apiKey : "");
          if (!apiKey) return;
          onSave({ provider, apiKey, model: selectedModel || undefined }, remember);
          dialogRef.current?.close();
        }}
      >
        <h2 id="byok-title" className="text-lg font-semibold">Usar minha chave</h2>
        <p className="text-sm leading-relaxed text-ink-muted">
          {isDirectApiMode()
            ? "A chave segue do navegador para a API do InvestDocs AI apenas para responder à sua pergunta."
            : "A chave passa pelo proxy do site até a API do InvestDocs AI apenas para responder à sua pergunta."}{" "}
          O servidor não armazena nem registra a chave. Crie uma chave com limite de gastos no seu provedor.
        </p>
        <p className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-accent-text">
          <a className="underline" href="https://aistudio.google.com/apikey" target="_blank" rel="noreferrer">Criar chave grátis no Google AI Studio</a>
          <a className="underline" href="https://openrouter.ai/keys" target="_blank" rel="noreferrer">Criar chave grátis no OpenRouter</a>
        </p>
        <label className="block space-y-1 text-sm font-medium">
          <span>Provedor</span>
          <select
            className={fieldClass}
            value={provider}
            onChange={(event) => {
              setProvider(event.target.value as LlmProvider);
              setModel("");
            }}
          >
            {providers.map((item) => <option key={item} value={item}>{PROVIDER_LABELS[item]}</option>)}
          </select>
        </label>
        <label className="block space-y-1 text-sm font-medium">
          <span>Chave de API</span>
          <input
            key={provider}
            className={fieldClass}
            name="apiKey"
            type="password"
            maxLength={512}
            required={!canKeepKey}
            autoComplete="off"
            placeholder={canKeepKey ? "Deixe em branco para manter a chave" : undefined}
          />
        </label>
        <label className="block space-y-1 text-sm font-medium">
          <span>Modelo</span>
          <select
            className={fieldClass}
            value={selectedModel}
            onChange={(event) => setModel(event.target.value)}
          >
            <option value="">Padrão ({models[0]})</option>
            {alternateModels.map((item) => <option key={item}>{item}</option>)}
          </select>
        </label>
        <label className="block text-sm">
          <input
            className="mr-2"
            type="checkbox"
            checked={remember}
            onChange={(event) => setRemember(event.target.checked)}
          />
          Lembrar neste navegador até fechar a aba
        </label>
        <div className="flex flex-wrap items-center gap-2">
          <button className={`${buttonClass} bg-accent-soft text-accent-text`} type="submit">Usar chave</button>
          <button className={buttonClass} type="button" onClick={() => dialogRef.current?.close()}>Cancelar</button>
          {credentials && (
            <button
              className={`${buttonClass} text-danger-text`}
              type="button"
              onClick={() => {
                onSave(null);
                dialogRef.current?.close();
              }}
            >
              Remover chave
            </button>
          )}
        </div>
      </form>
    </dialog>
  );
}

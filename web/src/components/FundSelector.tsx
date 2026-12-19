"use client";

import { ChevronDown, Filter, RotateCw, X } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import type { Fund } from "@/lib/types";

interface FundSelectorProps {
  funds: Fund[];
  selectedFundIds: string[];
  onChange: (nextIds: string[]) => void;
  loading?: boolean;
  error?: string | null;
  onRetry?: () => void;
  disabled?: boolean;
}

export function FundSelector({
  funds,
  selectedFundIds,
  onChange,
  loading = false,
  error = null,
  onRetry,
  disabled = false,
}: FundSelectorProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [search, setSearch] = useState("");
  const containerRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const panelId = useId();
  const searchId = useId();

  useEffect(() => {
    if (!isOpen) {
      return;
    }

    function handlePointerDown(event: MouseEvent) {
      if (
        containerRef.current &&
        !containerRef.current.contains(event.target as Node)
      ) {
        setIsOpen(false);
      }
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setIsOpen(false);
        buttonRef.current?.focus();
      }
    }

    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [isOpen]);

  const selectedSet = useMemo(
    () => new Set(selectedFundIds),
    [selectedFundIds],
  );

  const selectedFunds = useMemo(
    () => funds.filter((fund) => selectedSet.has(fund.fund_id)),
    [funds, selectedSet],
  );

  const filteredFunds = useMemo(() => {
    const query = search.trim().toLowerCase();
    if (!query) {
      return funds;
    }
    return funds.filter(
      (fund) =>
        fund.fund_name.toLowerCase().includes(query) ||
        fund.fund_id.toLowerCase().includes(query),
    );
  }, [funds, search]);

  function toggleFund(fundId: string) {
    if (selectedSet.has(fundId)) {
      onChange(selectedFundIds.filter((id) => id !== fundId));
    } else {
      onChange([...selectedFundIds, fundId]);
    }
  }

  function removeFund(fundId: string) {
    onChange(selectedFundIds.filter((id) => id !== fundId));
  }

  const summaryLabel = (() => {
    if (loading) {
      return "Carregando fundos...";
    }
    if (selectedFunds.length === 0) {
      return "Todos os fundos disponíveis";
    }
    if (selectedFunds.length === 1) {
      return selectedFunds[0].fund_name;
    }
    return `${selectedFunds.length} fundos selecionados`;
  })();

  return (
    <div ref={containerRef} className="relative">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm font-medium text-ink" id={`${panelId}-label`}>
          Filtro de fundos{" "}
          <span className="font-normal text-ink-muted">(opcional)</span>
        </span>
        {selectedFundIds.length > 0 && (
          <button
            type="button"
            onClick={() => onChange([])}
            disabled={disabled}
            className="text-xs font-medium text-accent-text hover:underline disabled:opacity-50"
          >
            Limpar seleção
          </button>
        )}
      </div>

      <div className="mt-1.5">
        <button
          ref={buttonRef}
          type="button"
          id={`${panelId}-trigger`}
          aria-labelledby={`${panelId}-label ${panelId}-trigger`}
          aria-expanded={isOpen}
          aria-controls={panelId}
          disabled={disabled || loading}
          onClick={() => setIsOpen((prev) => !prev)}
          className="flex min-h-11 w-full items-center justify-between gap-3 rounded-xl border border-line bg-bg px-3.5 py-2.5 text-left text-sm text-ink transition-colors hover:border-line-strong disabled:cursor-not-allowed disabled:opacity-60"
        >
          <span className="flex min-w-0 items-center gap-2">
            <Filter
              className="h-4 w-4 shrink-0 text-ink-muted"
              aria-hidden="true"
            />
            <span className="truncate">{summaryLabel}</span>
          </span>
          <ChevronDown
            className={`h-4 w-4 shrink-0 text-ink-muted transition-transform ${
              isOpen ? "rotate-180" : ""
            }`}
            aria-hidden="true"
          />
        </button>
      </div>

      {isOpen && (
        <div
          id={panelId}
          role="region"
          aria-label="Selecionar fundos"
          className="absolute z-20 mt-2 w-full rounded-xl border border-line-strong bg-surface p-3 shadow-lg"
        >
          {funds.length > 4 && (
            <div className="mb-2.5">
              <label htmlFor={searchId} className="visually-hidden">
                Buscar fundo pelo nome ou identificador
              </label>
              <input
                id={searchId}
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Buscar fundo..."
                className="w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm text-ink placeholder:text-ink-muted"
              />
            </div>
          )}

          {filteredFunds.length === 0 ? (
            <p className="py-3 text-center text-xs text-ink-muted">
              {funds.length === 0
                ? "Nenhum fundo listado pela API."
                : "Nenhum fundo corresponde à busca."}
            </p>
          ) : (
            <div className="max-h-56 space-y-1 overflow-y-auto pr-1">
              {filteredFunds.map((fund) => {
                const checked = selectedSet.has(fund.fund_id);
                return (
                  <label
                    key={fund.fund_id}
                    className={`flex cursor-pointer items-start gap-3 rounded-lg px-2.5 py-2 text-sm transition-colors ${
                      checked
                        ? "bg-accent-soft text-ink"
                        : "hover:bg-surface-muted text-ink"
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleFund(fund.fund_id)}
                      className="mt-0.5 h-4 w-4 rounded border-line-strong accent-accent"
                    />
                    <span className="flex min-w-0 flex-1 flex-col">
                      <span className="font-medium leading-snug">
                        {fund.fund_name}
                      </span>
                      <span className="font-mono text-xs text-ink-muted">
                        {fund.fund_id}
                      </span>
                    </span>
                  </label>
                );
              })}
            </div>
          )}
        </div>
      )}

      {selectedFunds.length > 0 && (
        <div
          className="mt-2.5 flex flex-wrap gap-1.5"
          aria-label="Fundos selecionados"
        >
          {selectedFunds.map((fund) => (
            <span
              key={fund.fund_id}
              className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface-muted px-2.5 py-1 text-xs font-medium text-ink"
            >
              <span>{fund.fund_name}</span>
              <button
                type="button"
                onClick={() => removeFund(fund.fund_id)}
                aria-label={`Remover filtro ${fund.fund_name}`}
                className="inline-flex h-4 w-4 items-center justify-center rounded-full text-ink-muted transition-colors hover:bg-line hover:text-ink"
              >
                <X className="h-3 w-3" aria-hidden="true" />
              </button>
            </span>
          ))}
        </div>
      )}

      {error && (
        <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-warn-text">
          <span>{error}</span>
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="inline-flex items-center gap-1 font-medium underline hover:no-underline"
            >
              <RotateCw className="h-3 w-3" aria-hidden="true" />
              Tentar novamente
            </button>
          )}
        </div>
      )}
    </div>
  );
}

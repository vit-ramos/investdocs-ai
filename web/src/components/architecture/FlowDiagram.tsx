"use client";

import { useState, type KeyboardEvent } from "react";
import { FLOW_STAGES } from "@/content/architecture";
import { GithubFileLink } from "./GithubFileLink";

interface NodeBox {
  id: string;
  x: number;
  y: number;
  w: number;
  h: number;
}

const DESKTOP_BOXES: NodeBox[] = [
  { id: "ingest", x: 16, y: 20, w: 158, h: 66 },
  { id: "proxy", x: 200, y: 20, w: 158, h: 66 },
  { id: "pre-guardrail", x: 384, y: 20, w: 158, h: 66 },
  { id: "agent", x: 568, y: 20, w: 158, h: 66 },
  { id: "retrieval", x: 476, y: 136, w: 168, h: 66 },
  { id: "citations", x: 256, y: 136, w: 168, h: 66 },
  { id: "tracing", x: 36, y: 136, w: 168, h: 66 },
];

export function FlowDiagram() {
  const [activeId, setActiveId] = useState<string>(FLOW_STAGES[0].id);
  const activeStage =
    FLOW_STAGES.find((stage) => stage.id === activeId) ?? FLOW_STAGES[0];

  const handleKeyDown = (
    event: KeyboardEvent<SVGGElement>,
    stageId: string,
  ) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      setActiveId(stageId);
    }
  };

  return (
    <div className="rounded-2xl border border-line bg-surface p-4 sm:p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-ink">
            Fluxo ponta a ponta do InvestDocs AI
          </h3>
          <p className="text-xs text-ink-muted">
            Passe o mouse ou toque em qualquer etapa para inspecionar o
            mecanismo real e os arquivos no repositório.
          </p>
        </div>
        <span className="rounded-md bg-surface-muted px-2 py-1 font-mono text-[11px] text-ink-muted">
          Etapa {activeStage.step} de {FLOW_STAGES.length}
        </span>
      </div>

      {/* Desktop interactive SVG (serpentine 2-row flow) */}
      <div className="hidden sm:block">
        <svg
          viewBox="0 0 742 224"
          className="h-auto w-full select-none"
          role="img"
          aria-labelledby="flow-diagram-title flow-diagram-desc"
        >
          <title id="flow-diagram-title">
            Diagrama interativo do fluxo ponta a ponta do InvestDocs AI
          </title>
          <desc id="flow-diagram-desc">
            Fluxo em sete etapas: 1 Ingestão e corpus, 2 Proxy e API /ask, 3
            Guardrail pré-busca, 4 Agente LangGraph, 5 Busca híbrida e RRF, 6
            Validação e citações, 7 Tracing Langfuse.
          </desc>
          <defs>
            <marker
              id="flow-arrow"
              viewBox="0 0 10 10"
              refX="8"
              refY="5"
              markerWidth="6"
              markerHeight="6"
              orient="auto-start-reverse"
            >
              <path
                d="M 1 1 L 9 5 L 1 9 z"
                fill="var(--line-strong)"
              />
            </marker>
          </defs>

          {/* Row 1 connectors */}
          <path
            d="M 174 53 L 196 53"
            stroke="var(--line-strong)"
            strokeWidth="2"
            markerEnd="url(#flow-arrow)"
            fill="none"
          />
          <path
            d="M 358 53 L 380 53"
            stroke="var(--line-strong)"
            strokeWidth="2"
            markerEnd="url(#flow-arrow)"
            fill="none"
          />
          <path
            d="M 542 53 L 564 53"
            stroke="var(--line-strong)"
            strokeWidth="2"
            markerEnd="url(#flow-arrow)"
            fill="none"
          />
          {/* Turn down from stage 4 (agent) to stage 5 (retrieval) */}
          <path
            d="M 647 86 L 647 110 Q 647 118 639 118 L 568 118 Q 560 118 560 126 L 560 132"
            stroke="var(--line-strong)"
            strokeWidth="2"
            markerEnd="url(#flow-arrow)"
            fill="none"
          />
          {/* Row 2 connectors (right to left) */}
          <path
            d="M 476 169 L 428 169"
            stroke="var(--line-strong)"
            strokeWidth="2"
            markerEnd="url(#flow-arrow)"
            fill="none"
          />
          <path
            d="M 256 169 L 208 169"
            stroke="var(--line-strong)"
            strokeWidth="2"
            markerEnd="url(#flow-arrow)"
            fill="none"
          />

          {DESKTOP_BOXES.map((box) => {
            const stage = FLOW_STAGES.find((s) => s.id === box.id)!;
            const isSelected = stage.id === activeId;
            return (
              <g
                key={stage.id}
                role="button"
                tabIndex={0}
                aria-pressed={isSelected}
                aria-label={`Etapa ${stage.step}: ${stage.label}`}
                onClick={() => setActiveId(stage.id)}
                onMouseEnter={() => setActiveId(stage.id)}
                onFocus={() => setActiveId(stage.id)}
                onKeyDown={(e) => handleKeyDown(e, stage.id)}
                className="cursor-pointer focus:outline-none"
              >
                <rect
                  x={box.x}
                  y={box.y}
                  width={box.w}
                  height={box.h}
                  rx="12"
                  fill={
                    isSelected ? "var(--accent-soft)" : "var(--surface-muted)"
                  }
                  stroke={isSelected ? "var(--accent)" : "var(--line-strong)"}
                  strokeWidth={isSelected ? "2" : "1.25"}
                />
                <circle
                  cx={box.x + 20}
                  cy={box.y + 22}
                  r="10"
                  fill={isSelected ? "var(--accent)" : "var(--surface)"}
                  stroke={isSelected ? "var(--accent)" : "var(--line-strong)"}
                  strokeWidth="1"
                />
                <text
                  x={box.x + 20}
                  y={box.y + 26}
                  textAnchor="middle"
                  fontSize="11"
                  fontWeight="700"
                  fill={isSelected ? "var(--accent-ink)" : "var(--ink)"}
                  style={{ fontFamily: "var(--font-mono)" }}
                >
                  {stage.step}
                </text>
                <text
                  x={box.x + 38}
                  y={box.y + 26}
                  fontSize="12"
                  fontWeight="700"
                  fill="var(--ink)"
                  style={{ fontFamily: "var(--font-sans)" }}
                >
                  {stage.shortLabel}
                </text>
                <text
                  x={box.x + 14}
                  y={box.y + 48}
                  fontSize="10.5"
                  fill={isSelected ? "var(--accent-text)" : "var(--ink-muted)"}
                  style={{ fontFamily: "var(--font-mono)" }}
                >
                  {stage.layer}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {/* Mobile vertical SVG (1:1 readable scale) */}
      <div className="sm:hidden">
        <svg
          viewBox="0 0 340 434"
          className="mx-auto h-auto w-full max-w-[340px] select-none"
          role="img"
          aria-labelledby="flow-diagram-mobile-title"
        >
          <title id="flow-diagram-mobile-title">
            Fluxo ponta a ponta em sete etapas (versão compacta)
          </title>
          <defs>
            <marker
              id="flow-arrow-mobile"
              viewBox="0 0 10 10"
              refX="8"
              refY="5"
              markerWidth="6"
              markerHeight="6"
              orient="auto"
            >
              <path d="M 1 1 L 9 5 L 1 9 z" fill="var(--line-strong)" />
            </marker>
          </defs>
          {FLOW_STAGES.map((stage, idx) => {
            const y = 8 + idx * 60;
            const isSelected = stage.id === activeId;
            return (
              <g key={stage.id}>
                {idx > 0 && (
                  <line
                    x1="170"
                    y1={y - 12}
                    x2="170"
                    y2={y - 2}
                    stroke="var(--line-strong)"
                    strokeWidth="1.75"
                    markerEnd="url(#flow-arrow-mobile)"
                  />
                )}
                <g
                  role="button"
                  tabIndex={0}
                  aria-pressed={isSelected}
                  aria-label={`Etapa ${stage.step}: ${stage.label}`}
                  onClick={() => setActiveId(stage.id)}
                  onKeyDown={(e) => handleKeyDown(e, stage.id)}
                  className="cursor-pointer focus:outline-none"
                >
                  <rect
                    x="8"
                    y={y}
                    width="324"
                    height="48"
                    rx="10"
                    fill={
                      isSelected ? "var(--accent-soft)" : "var(--surface-muted)"
                    }
                    stroke={isSelected ? "var(--accent)" : "var(--line-strong)"}
                    strokeWidth={isSelected ? "2" : "1.2"}
                  />
                  <circle
                    cx="30"
                    cy={y + 24}
                    r="11"
                    fill={isSelected ? "var(--accent)" : "var(--surface)"}
                    stroke={isSelected ? "var(--accent)" : "var(--line-strong)"}
                    strokeWidth="1"
                  />
                  <text
                    x="30"
                    y={y + 28}
                    textAnchor="middle"
                    fontSize="11"
                    fontWeight="700"
                    fill={isSelected ? "var(--accent-ink)" : "var(--ink)"}
                    style={{ fontFamily: "var(--font-mono)" }}
                  >
                    {stage.step}
                  </text>
                  <text
                    x="50"
                    y={y + 21}
                    fontSize="12.5"
                    fontWeight="700"
                    fill="var(--ink)"
                    style={{ fontFamily: "var(--font-sans)" }}
                  >
                    {stage.label}
                  </text>
                  <text
                    x="50"
                    y={y + 37}
                    fontSize="10.5"
                    fill={
                      isSelected ? "var(--accent-text)" : "var(--ink-muted)"
                    }
                    style={{ fontFamily: "var(--font-mono)" }}
                  >
                    {stage.layer}
                  </text>
                </g>
              </g>
            );
          })}
        </svg>
      </div>

      {/* Synchronized accessible detail panel */}
      <div
        role="region"
        aria-live="polite"
        aria-label={`Detalhes da etapa ${activeStage.step}: ${activeStage.label}`}
        className="mt-4 rounded-xl border border-line bg-surface-muted/60 p-4"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="inline-flex h-6 w-6 items-center justify-center rounded-md bg-accent font-mono text-xs font-bold text-accent-ink">
              {activeStage.step}
            </span>
            <h4 className="text-sm font-semibold text-ink">
              {activeStage.label}
            </h4>
          </div>
          <span className="font-mono text-xs text-accent-text">
            {activeStage.layer}
          </span>
        </div>
        <p className="mt-2 text-sm leading-relaxed text-ink-muted">
          {activeStage.summary}
        </p>
        <p className="mt-2 text-xs leading-relaxed text-ink">
          <strong className="font-semibold">Ponto-chave:</strong>{" "}
          {activeStage.mechanism}
        </p>
        <div className="mt-3 flex flex-wrap gap-1.5">
          {activeStage.files.map((file) => (
            <GithubFileLink
              key={file.path}
              path={file.path}
              label={file.label}
            />
          ))}
        </div>
      </div>
    </div>
  );
}

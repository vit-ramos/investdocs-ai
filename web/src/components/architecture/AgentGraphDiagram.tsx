export function AgentGraphDiagram() {
  return (
    <figure className="rounded-2xl border border-line bg-surface p-4 sm:p-5">
      <figcaption className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm font-semibold text-ink">
          Grafo LangGraph (<code className="font-mono text-xs">GraphAgent</code>)
        </span>
        <span className="rounded-md bg-surface-muted px-2 py-0.5 font-mono text-[11px] text-ink-muted">
          AGENT_MAX_STEPS = 5 · fallback: SimpleRAG
        </span>
      </figcaption>

      {/* Desktop SVG */}
      <div className="hidden sm:block">
        <svg
          viewBox="0 0 740 246"
          className="h-auto w-full select-none"
          role="img"
          aria-labelledby="agent-svg-title agent-svg-desc"
        >
          <title id="agent-svg-title">
            Diagrama de estados do agente LangGraph
          </title>
          <desc id="agent-svg-desc">
            Fluxo do StateGraph: START entra em act, que decide via _route
            entre chamar tools (search_docs, compare_funds, calc) e voltar a
            act enquanto steps menor que max_steps, seguir para answer ao
            finalizar tool calls, ou encerrar em limit com recusa quando atingir
            max_steps igual a 5.
          </desc>
          <defs>
            <marker
              id="agent-arrow"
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

          {/* START -> act */}
          <line
            x1="84"
            y1="104"
            x2="122"
            y2="104"
            stroke="var(--line-strong)"
            strokeWidth="2"
            markerEnd="url(#agent-arrow)"
          />
          {/* act -> _route */}
          <line
            x1="264"
            y1="104"
            x2="306"
            y2="104"
            stroke="var(--line-strong)"
            strokeWidth="2"
            markerEnd="url(#agent-arrow)"
          />
          {/* _route -> tools (top) */}
          <path
            d="M 358 72 L 358 46 L 432 46"
            stroke="var(--line-strong)"
            strokeWidth="2"
            fill="none"
            markerEnd="url(#agent-arrow)"
          />
          {/* tools -> act (return loop) */}
          <path
            d="M 560 16 L 560 8 L 194 8 L 194 68"
            stroke="var(--accent)"
            strokeWidth="1.75"
            strokeDasharray="5 3"
            fill="none"
            markerEnd="url(#agent-arrow)"
          />
          {/* _route -> answer (middle) */}
          <line
            x1="412"
            y1="104"
            x2="432"
            y2="104"
            stroke="var(--line-strong)"
            strokeWidth="2"
            markerEnd="url(#agent-arrow)"
          />
          {/* _route -> limit (bottom) */}
          <path
            d="M 358 136 L 358 196 L 432 196"
            stroke="var(--line-strong)"
            strokeWidth="2"
            fill="none"
            markerEnd="url(#agent-arrow)"
          />
          {/* answer -> END */}
          <line
            x1="628"
            y1="104"
            x2="660"
            y2="104"
            stroke="var(--line-strong)"
            strokeWidth="2"
            markerEnd="url(#agent-arrow)"
          />
          {/* limit -> END */}
          <path
            d="M 628 196 L 694 196 L 694 128"
            stroke="var(--line-strong)"
            strokeWidth="2"
            fill="none"
            markerEnd="url(#agent-arrow)"
          />

          {/* START */}
          <rect
            x="16"
            y="84"
            width="68"
            height="40"
            rx="20"
            fill="var(--surface-muted)"
            stroke="var(--line-strong)"
            strokeWidth="1.25"
          />
          <text
            x="50"
            y="108"
            textAnchor="middle"
            fontSize="11.5"
            fontWeight="700"
            fill="var(--ink)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            START
          </text>

          {/* act */}
          <rect
            x="126"
            y="72"
            width="138"
            height="64"
            rx="12"
            fill="var(--accent-soft)"
            stroke="var(--accent)"
            strokeWidth="1.75"
          />
          <text
            x="195"
            y="98"
            textAnchor="middle"
            fontSize="13"
            fontWeight="700"
            fill="var(--ink)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            act
          </text>
          <text
            x="195"
            y="118"
            textAnchor="middle"
            fontSize="10.5"
            fill="var(--accent-text)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            LLM + TOOL_SPECS
          </text>

          {/* _route diamond-like pill */}
          <rect
            x="310"
            y="72"
            width="102"
            height="64"
            rx="12"
            fill="var(--surface-muted)"
            stroke="var(--line-strong)"
            strokeWidth="1.25"
          />
          <text
            x="361"
            y="98"
            textAnchor="middle"
            fontSize="12"
            fontWeight="700"
            fill="var(--ink)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            _route
          </text>
          <text
            x="361"
            y="118"
            textAnchor="middle"
            fontSize="10"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            steps &lt; 5?
          </text>

          {/* tools node */}
          <rect
            x="436"
            y="16"
            width="248"
            height="58"
            rx="12"
            fill="var(--surface-muted)"
            stroke="var(--line-strong)"
            strokeWidth="1.25"
          />
          <text
            x="560"
            y="38"
            textAnchor="middle"
            fontSize="12"
            fontWeight="700"
            fill="var(--ink)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            tools (executa e acumula)
          </text>
          <text
            x="560"
            y="58"
            textAnchor="middle"
            fontSize="10"
            fill="var(--accent-text)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            search_docs · compare_funds · calc
          </text>

          {/* Loop label */}
          <text
            x="375"
            y="22"
            textAnchor="middle"
            fontSize="10"
            fill="var(--accent-text)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            retorna tool results → act
          </text>

          {/* answer node */}
          <rect
            x="436"
            y="84"
            width="192"
            height="62"
            rx="12"
            fill="var(--accent-soft)"
            stroke="var(--accent)"
            strokeWidth="1.5"
          />
          <text
            x="532"
            y="109"
            textAnchor="middle"
            fontSize="12.5"
            fontWeight="700"
            fill="var(--ink)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            answer
          </text>
          <text
            x="532"
            y="128"
            textAnchor="middle"
            fontSize="10"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            AgentAnswer + guardrail
          </text>

          {/* limit node */}
          <rect
            x="436"
            y="166"
            width="192"
            height="58"
            rx="12"
            fill="var(--danger-soft)"
            stroke="var(--danger-border)"
            strokeWidth="1.25"
          />
          <text
            x="532"
            y="190"
            textAnchor="middle"
            fontSize="12.5"
            fontWeight="700"
            fill="var(--danger-text)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            limit (steps == 5)
          </text>
          <text
            x="532"
            y="209"
            textAnchor="middle"
            fontSize="10"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            recusa determinística
          </text>

          {/* END */}
          <rect
            x="664"
            y="84"
            width="60"
            height="40"
            rx="20"
            fill="var(--surface-muted)"
            stroke="var(--line-strong)"
            strokeWidth="1.25"
          />
          <text
            x="694"
            y="108"
            textAnchor="middle"
            fontSize="11.5"
            fontWeight="700"
            fill="var(--ink)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            END
          </text>

          {/* Edge labels */}
          <text
            x="364"
            y="42"
            fontSize="9.5"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            tool_calls &lt; max
          </text>
          <text
            x="426"
            y="97"
            textAnchor="middle"
            fontSize="9.5"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            ok
          </text>
          <text
            x="364"
            y="186"
            fontSize="9.5"
            fill="var(--danger-text)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            steps == 5
          </text>
        </svg>
      </div>

      {/* Mobile SVG */}
      <div className="sm:hidden">
        <svg
          viewBox="0 0 340 310"
          className="mx-auto h-auto w-full max-w-[340px] select-none"
          role="img"
          aria-labelledby="agent-svg-mobile-title"
        >
          <title id="agent-svg-mobile-title">
            Grafo do agente LangGraph (versão compacta)
          </title>
          <defs>
            <marker
              id="agent-arrow-m"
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

          <rect
            x="55"
            y="10"
            width="230"
            height="48"
            rx="10"
            fill="var(--accent-soft)"
            stroke="var(--accent)"
            strokeWidth="1.5"
          />
          <text
            x="170"
            y="31"
            textAnchor="middle"
            fontSize="12.5"
            fontWeight="700"
            fill="var(--ink)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            START → act (LLM)
          </text>
          <text
            x="170"
            y="47"
            textAnchor="middle"
            fontSize="10"
            fill="var(--accent-text)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            decide se chama tools
          </text>

          <line
            x1="170"
            y1="58"
            x2="170"
            y2="78"
            stroke="var(--line-strong)"
            strokeWidth="1.75"
            markerEnd="url(#agent-arrow-m)"
          />

          <rect
            x="20"
            y="82"
            width="300"
            height="56"
            rx="10"
            fill="var(--surface-muted)"
            stroke="var(--line-strong)"
            strokeWidth="1.2"
          />
          <text
            x="170"
            y="105"
            textAnchor="middle"
            fontSize="12"
            fontWeight="700"
            fill="var(--ink)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            tools (steps &lt; 5) ↔ act
          </text>
          <text
            x="170"
            y="124"
            textAnchor="middle"
            fontSize="10"
            fill="var(--accent-text)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            search_docs · compare_funds · calc
          </text>

          <path
            d="M 110 138 L 88 172"
            stroke="var(--line-strong)"
            strokeWidth="1.75"
            markerEnd="url(#agent-arrow-m)"
          />
          <path
            d="M 230 138 L 252 172"
            stroke="var(--line-strong)"
            strokeWidth="1.75"
            markerEnd="url(#agent-arrow-m)"
          />

          <rect
            x="8"
            y="176"
            width="156"
            height="62"
            rx="10"
            fill="var(--accent-soft)"
            stroke="var(--accent)"
            strokeWidth="1.5"
          />
          <text
            x="86"
            y="201"
            textAnchor="middle"
            fontSize="12"
            fontWeight="700"
            fill="var(--ink)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            answer
          </text>
          <text
            x="86"
            y="220"
            textAnchor="middle"
            fontSize="9.5"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            citações validadas
          </text>

          <rect
            x="176"
            y="176"
            width="156"
            height="62"
            rx="10"
            fill="var(--danger-soft)"
            stroke="var(--danger-border)"
            strokeWidth="1.2"
          />
          <text
            x="254"
            y="201"
            textAnchor="middle"
            fontSize="12"
            fontWeight="700"
            fill="var(--danger-text)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            limit (steps == 5)
          </text>
          <text
            x="254"
            y="220"
            textAnchor="middle"
            fontSize="9.5"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            recusa segura
          </text>

          <line
            x1="86"
            y1="238"
            x2="150"
            y2="266"
            stroke="var(--line-strong)"
            strokeWidth="1.75"
            markerEnd="url(#agent-arrow-m)"
          />
          <line
            x1="254"
            y1="238"
            x2="190"
            y2="266"
            stroke="var(--line-strong)"
            strokeWidth="1.75"
            markerEnd="url(#agent-arrow-m)"
          />

          <rect
            x="125"
            y="268"
            width="90"
            height="32"
            rx="16"
            fill="var(--surface-muted)"
            stroke="var(--line-strong)"
            strokeWidth="1.2"
          />
          <text
            x="170"
            y="288"
            textAnchor="middle"
            fontSize="11.5"
            fontWeight="700"
            fill="var(--ink)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            END
          </text>
        </svg>
      </div>
    </figure>
  );
}

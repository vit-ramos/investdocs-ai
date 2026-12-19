const STEPS = [
  {
    title: "1. PDF (17 docs)",
    detail: "corpus-2026-12 + SHA-256",
  },
  {
    title: "2. PyMuPDF / página",
    detail: "Page 1..N (1-based)",
  },
  {
    title: "3. Limpeza",
    detail: "headers >50% + hífens",
  },
  {
    title: "4. Chunker (500 tok)",
    detail: "overlap ~80 · intrapágina",
  },
  {
    title: "5. Embeddings",
    detail: "batch 100 · vector(1536)",
  },
  {
    title: "6. PostgreSQL",
    detail: "transação única + GIN/HNSW",
  },
];

export function IngestionDiagram() {
  return (
    <figure className="rounded-2xl border border-line bg-surface p-4 sm:p-5">
      <figcaption className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm font-semibold text-ink">
          Pipeline de ingestão idempotente (PDF → chunks intrapágina → Postgres)
        </span>
        <span className="rounded-md bg-accent-soft px-2 py-0.5 font-mono text-[11px] font-medium text-accent-text">
          Chunk nunca cruza página
        </span>
      </figcaption>

      {/* Desktop 2x3 grid SVG */}
      <div className="hidden sm:block">
        <svg
          viewBox="0 0 740 194"
          className="h-auto w-full select-none"
          role="img"
          aria-labelledby="ingest-svg-title ingest-svg-desc"
        >
          <title id="ingest-svg-title">
            Diagrama do pipeline de ingestão de PDFs
          </title>
          <desc id="ingest-svg-desc">
            Seis etapas em sequência: download da release corpus-2026-12 com
            SHA-256, extração página a página com PyMuPDF, remoção de
            cabeçalhos e rodapés repetidos, chunking de até 500 tokens com 80 de
            overlap sem cruzar fronteira de página, geração de embeddings em
            1536 dimensões e gravação atômica no PostgreSQL.
          </desc>
          <defs>
            <marker
              id="ingest-arrow"
              viewBox="0 0 10 10"
              refX="8"
              refY="5"
              markerWidth="6"
              markerHeight="6"
              orient="auto-start-reverse"
            >
              <path d="M 1 1 L 9 5 L 1 9 z" fill="var(--line-strong)" />
            </marker>
          </defs>

          {/* Top row arrows */}
          <line
            x1="230"
            y1="48"
            x2="254"
            y2="48"
            stroke="var(--line-strong)"
            strokeWidth="2"
            markerEnd="url(#ingest-arrow)"
          />
          <line
            x1="478"
            y1="48"
            x2="502"
            y2="48"
            stroke="var(--line-strong)"
            strokeWidth="2"
            markerEnd="url(#ingest-arrow)"
          />
          {/* Step 3 -> Step 4 curve */}
          <path
            d="M 616 82 L 616 96 Q 616 102 608 102 L 130 102 Q 122 102 122 108 L 122 114"
            stroke="var(--line-strong)"
            strokeWidth="2"
            fill="none"
            markerEnd="url(#ingest-arrow)"
          />
          {/* Bottom row arrows */}
          <line
            x1="230"
            y1="150"
            x2="254"
            y2="150"
            stroke="var(--line-strong)"
            strokeWidth="2"
            markerEnd="url(#ingest-arrow)"
          />
          <line
            x1="478"
            y1="150"
            x2="502"
            y2="150"
            stroke="var(--line-strong)"
            strokeWidth="2"
            markerEnd="url(#ingest-arrow)"
          />

          {STEPS.map((step, index) => {
            const col = index % 3;
            const row = Math.floor(index / 3);
            const x = 14 + col * 248;
            const y = 14 + row * 102;
            const isBoundaryHighlight = index === 3;
            return (
              <g key={step.title}>
                <rect
                  x={x}
                  y={y}
                  width="216"
                  height="68"
                  rx="12"
                  fill={
                    isBoundaryHighlight
                      ? "var(--accent-soft)"
                      : "var(--surface-muted)"
                  }
                  stroke={
                    isBoundaryHighlight
                      ? "var(--accent)"
                      : "var(--line-strong)"
                  }
                  strokeWidth={isBoundaryHighlight ? "1.75" : "1.25"}
                />
                <text
                  x={x + 14}
                  y={y + 28}
                  fontSize="13"
                  fontWeight="700"
                  fill="var(--ink)"
                  style={{ fontFamily: "var(--font-sans)" }}
                >
                  {step.title}
                </text>
                <text
                  x={x + 14}
                  y={y + 50}
                  fontSize="11.5"
                  fill={
                    isBoundaryHighlight
                      ? "var(--accent-text)"
                      : "var(--ink-muted)"
                  }
                  style={{ fontFamily: "var(--font-mono)" }}
                >
                  {step.detail}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {/* Mobile vertical SVG */}
      <div className="sm:hidden">
        <svg
          viewBox="0 0 340 368"
          className="mx-auto h-auto w-full max-w-[340px] select-none"
          role="img"
          aria-labelledby="ingest-svg-mobile-title"
        >
          <title id="ingest-svg-mobile-title">
            Pipeline de ingestão (versão compacta)
          </title>
          <defs>
            <marker
              id="ingest-arrow-mobile"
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
          {STEPS.map((step, index) => {
            const y = 8 + index * 60;
            const isBoundaryHighlight = index === 3;
            return (
              <g key={step.title}>
                {index > 0 && (
                  <line
                    x1="170"
                    y1={y - 12}
                    x2="170"
                    y2={y - 2}
                    stroke="var(--line-strong)"
                    strokeWidth="1.75"
                    markerEnd="url(#ingest-arrow-mobile)"
                  />
                )}
                <rect
                  x="8"
                  y={y}
                  width="324"
                  height="48"
                  rx="10"
                  fill={
                    isBoundaryHighlight
                      ? "var(--accent-soft)"
                      : "var(--surface-muted)"
                  }
                  stroke={
                    isBoundaryHighlight
                      ? "var(--accent)"
                      : "var(--line-strong)"
                  }
                  strokeWidth={isBoundaryHighlight ? "1.75" : "1.2"}
                />
                <text
                  x="22"
                  y={y + 21}
                  fontSize="12.5"
                  fontWeight="700"
                  fill="var(--ink)"
                  style={{ fontFamily: "var(--font-sans)" }}
                >
                  {step.title}
                </text>
                <text
                  x="22"
                  y={y + 37}
                  fontSize="11"
                  fill={
                    isBoundaryHighlight
                      ? "var(--accent-text)"
                      : "var(--ink-muted)"
                  }
                  style={{ fontFamily: "var(--font-mono)" }}
                >
                  {step.detail}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </figure>
  );
}

export function HybridRetrievalDiagram() {
  return (
    <figure className="rounded-2xl border border-line bg-surface p-4 sm:p-5">
      <figcaption className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm font-semibold text-ink">
          Busca híbrida paralela + Reciprocal Rank Fusion (RRF) + Reranking
        </span>
        <span className="rounded-md bg-surface-muted px-2 py-0.5 font-mono text-[11px] text-ink-muted">
          k_rrf = 60 · RETRIEVAL_TOP_K = 8
        </span>
      </figcaption>

      {/* Desktop SVG */}
      <div className="hidden sm:block">
        <svg
          viewBox="0 0 740 198"
          className="h-auto w-full select-none"
          role="img"
          aria-labelledby="hybrid-svg-title hybrid-svg-desc"
        >
          <title id="hybrid-svg-title">
            Diagrama da busca híbrida com RRF e reranking opcional
          </title>
          <desc id="hybrid-svg-desc">
            A query segue em paralelo para o VectorRetriever (pgvector HNSW
            cosine) e o BM25Retriever (tsvector portuguese GIN), cada um
            retornando max(k*3, 20) candidatos. Os rankings são fundidos com RRF
            1/(60 + rank), passam por reranking opcional (BGE ou Cohere) e
            entregam os k=8 melhores chunks.
          </desc>
          <defs>
            <marker
              id="hybrid-arrow"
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

          {/* Query -> two branches */}
          <path
            d="M 118 99 L 146 99 L 146 46 L 172 46"
            stroke="var(--line-strong)"
            strokeWidth="2"
            fill="none"
            markerEnd="url(#hybrid-arrow)"
          />
          <path
            d="M 118 99 L 146 99 L 146 152 L 172 152"
            stroke="var(--line-strong)"
            strokeWidth="2"
            fill="none"
            markerEnd="url(#hybrid-arrow)"
          />
          {/* Branches -> RRF */}
          <path
            d="M 358 46 L 386 46 L 386 99 L 412 99"
            stroke="var(--line-strong)"
            strokeWidth="2"
            fill="none"
            markerEnd="url(#hybrid-arrow)"
          />
          <path
            d="M 358 152 L 386 152 L 386 99 L 412 99"
            stroke="var(--line-strong)"
            strokeWidth="2"
            fill="none"
            markerEnd="url(#hybrid-arrow)"
          />
          {/* RRF -> Rerank -> Top-k */}
          <line
            x1="544"
            y1="99"
            x2="566"
            y2="99"
            stroke="var(--line-strong)"
            strokeWidth="2"
            markerEnd="url(#hybrid-arrow)"
          />

          {/* Query box */}
          <rect
            x="12"
            y="67"
            width="106"
            height="64"
            rx="12"
            fill="var(--surface-muted)"
            stroke="var(--line-strong)"
            strokeWidth="1.25"
          />
          <text
            x="65"
            y="94"
            textAnchor="middle"
            fontSize="12.5"
            fontWeight="700"
            fill="var(--ink)"
            style={{ fontFamily: "var(--font-sans)" }}
          >
            Query
          </text>
          <text
            x="65"
            y="113"
            textAnchor="middle"
            fontSize="10.5"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            + fund_ids?
          </text>

          {/* Vector branch */}
          <rect
            x="176"
            y="14"
            width="182"
            height="64"
            rx="12"
            fill="var(--surface-muted)"
            stroke="var(--line-strong)"
            strokeWidth="1.25"
          />
          <text
            x="190"
            y="40"
            fontSize="12.5"
            fontWeight="700"
            fill="var(--ink)"
            style={{ fontFamily: "var(--font-sans)" }}
          >
            VectorRetriever
          </text>
          <text
            x="190"
            y="60"
            fontSize="10.5"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            pgvector HNSW · cand ≥ 24
          </text>

          {/* BM25 branch */}
          <rect
            x="176"
            y="120"
            width="182"
            height="64"
            rx="12"
            fill="var(--surface-muted)"
            stroke="var(--line-strong)"
            strokeWidth="1.25"
          />
          <text
            x="190"
            y="146"
            fontSize="12.5"
            fontWeight="700"
            fill="var(--ink)"
            style={{ fontFamily: "var(--font-sans)" }}
          >
            BM25Retriever
          </text>
          <text
            x="190"
            y="166"
            fontSize="10.5"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            tsvector GIN · ts_rank_cd
          </text>

          {/* RRF box */}
          <rect
            x="416"
            y="60"
            width="128"
            height="78"
            rx="12"
            fill="var(--accent-soft)"
            stroke="var(--accent)"
            strokeWidth="1.75"
          />
          <text
            x="480"
            y="88"
            textAnchor="middle"
            fontSize="13"
            fontWeight="700"
            fill="var(--ink)"
            style={{ fontFamily: "var(--font-sans)" }}
          >
            Fusão RRF
          </text>
          <text
            x="480"
            y="107"
            textAnchor="middle"
            fontSize="11"
            fill="var(--accent-text)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            Σ 1 / (60 + rank)
          </text>
          <text
            x="480"
            y="124"
            textAnchor="middle"
            fontSize="10"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            dedup chunk_id
          </text>

          {/* Rerank + top_k */}
          <rect
            x="570"
            y="60"
            width="156"
            height="78"
            rx="12"
            fill="var(--surface-muted)"
            stroke="var(--line-strong)"
            strokeWidth="1.25"
            strokeDasharray="5 3"
          />
          <text
            x="648"
            y="88"
            textAnchor="middle"
            fontSize="12.5"
            fontWeight="700"
            fill="var(--ink)"
            style={{ fontFamily: "var(--font-sans)" }}
          >
            Rerank (opcional)
          </text>
          <text
            x="648"
            y="107"
            textAnchor="middle"
            fontSize="10.5"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            none | bge | cohere
          </text>
          <text
            x="648"
            y="124"
            textAnchor="middle"
            fontSize="10.5"
            fill="var(--accent-text)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            saída: top_k = 8
          </text>
        </svg>
      </div>

      {/* Mobile SVG */}
      <div className="sm:hidden">
        <svg
          viewBox="0 0 340 318"
          className="mx-auto h-auto w-full max-w-[340px] select-none"
          role="img"
          aria-labelledby="hybrid-svg-mobile-title"
        >
          <title id="hybrid-svg-mobile-title">
            Busca híbrida paralela e fusão RRF (versão compacta)
          </title>
          <defs>
            <marker
              id="hybrid-arrow-m"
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
            x="70"
            y="8"
            width="200"
            height="46"
            rx="10"
            fill="var(--surface-muted)"
            stroke="var(--line-strong)"
            strokeWidth="1.2"
          />
          <text
            x="170"
            y="29"
            textAnchor="middle"
            fontSize="12.5"
            fontWeight="700"
            fill="var(--ink)"
          >
            Query (+ fund_ids opcional)
          </text>
          <text
            x="170"
            y="45"
            textAnchor="middle"
            fontSize="10.5"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            asyncio.gather paralelo
          </text>

          <path
            d="M 120 54 L 84 82"
            stroke="var(--line-strong)"
            strokeWidth="1.75"
            markerEnd="url(#hybrid-arrow-m)"
          />
          <path
            d="M 220 54 L 256 82"
            stroke="var(--line-strong)"
            strokeWidth="1.75"
            markerEnd="url(#hybrid-arrow-m)"
          />

          <rect
            x="8"
            y="86"
            width="154"
            height="58"
            rx="10"
            fill="var(--surface-muted)"
            stroke="var(--line-strong)"
            strokeWidth="1.2"
          />
          <text x="85" y="110" textAnchor="middle" fontSize="12" fontWeight="700" fill="var(--ink)">
            VectorRetriever
          </text>
          <text
            x="85"
            y="129"
            textAnchor="middle"
            fontSize="10"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            pgvector HNSW
          </text>

          <rect
            x="178"
            y="86"
            width="154"
            height="58"
            rx="10"
            fill="var(--surface-muted)"
            stroke="var(--line-strong)"
            strokeWidth="1.2"
          />
          <text x="255" y="110" textAnchor="middle" fontSize="12" fontWeight="700" fill="var(--ink)">
            BM25Retriever
          </text>
          <text
            x="255"
            y="129"
            textAnchor="middle"
            fontSize="10"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            tsvector GIN
          </text>

          <path
            d="M 84 144 L 130 176"
            stroke="var(--line-strong)"
            strokeWidth="1.75"
            markerEnd="url(#hybrid-arrow-m)"
          />
          <path
            d="M 256 144 L 210 176"
            stroke="var(--line-strong)"
            strokeWidth="1.75"
            markerEnd="url(#hybrid-arrow-m)"
          />

          <rect
            x="30"
            y="180"
            width="280"
            height="56"
            rx="10"
            fill="var(--accent-soft)"
            stroke="var(--accent)"
            strokeWidth="1.75"
          />
          <text x="170" y="203" textAnchor="middle" fontSize="12.5" fontWeight="700" fill="var(--ink)">
            Fusão RRF · Σ 1 / (60 + rank)
          </text>
          <text
            x="170"
            y="222"
            textAnchor="middle"
            fontSize="10.5"
            fill="var(--accent-text)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            dedup por chunk_id
          </text>

          <line
            x1="170"
            y1="236"
            x2="170"
            y2="256"
            stroke="var(--line-strong)"
            strokeWidth="1.75"
            markerEnd="url(#hybrid-arrow-m)"
          />

          <rect
            x="30"
            y="260"
            width="280"
            height="50"
            rx="10"
            fill="var(--surface-muted)"
            stroke="var(--line-strong)"
            strokeWidth="1.2"
            strokeDasharray="5 3"
          />
          <text x="170" y="282" textAnchor="middle" fontSize="12" fontWeight="700" fill="var(--ink)">
            Rerank opcional (none | bge | cohere)
          </text>
          <text
            x="170"
            y="299"
            textAnchor="middle"
            fontSize="10.5"
            fill="var(--accent-text)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            Top-k final (padrão 8)
          </text>
        </svg>
      </div>
    </figure>
  );
}

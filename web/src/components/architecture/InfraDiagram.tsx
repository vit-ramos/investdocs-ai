export function InfraDiagram() {
  return (
    <figure className="rounded-2xl border border-line bg-surface p-4 sm:p-5">
      <figcaption className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm font-semibold text-ink">
          Topologia de produção: Vercel (proxy) → Railway (API) → PostgreSQL +
          Provedores
        </span>
        <span className="rounded-md bg-surface-muted px-2 py-0.5 font-mono text-[11px] text-ink-muted">
          API_URL privada no servidor Next.js
        </span>
      </figcaption>

      {/* Desktop SVG */}
      <div className="hidden sm:block">
        <svg
          viewBox="0 0 740 210"
          className="h-auto w-full select-none"
          role="img"
          aria-labelledby="infra-svg-title infra-svg-desc"
        >
          <title id="infra-svg-title">
            Diagrama de infraestrutura e deploy Vercel e Railway
          </title>
          <desc id="infra-svg-desc">
            O navegador acessa o frontend Next.js na Vercel, cujo Route Handler
            /api/* encaminha chamadas para a API FastAPI no Railway. A API se
            comunica em rede privada com PostgreSQL 16 + pgvector e chama
            provedores externos de LLM/Embeddings e Langfuse.
          </desc>
          <defs>
            <marker
              id="infra-arrow"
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

          {/* Browser -> Vercel */}
          <line
            x1="126"
            y1="104"
            x2="150"
            y2="104"
            stroke="var(--line-strong)"
            strokeWidth="2"
            markerEnd="url(#infra-arrow)"
          />
          {/* Vercel -> Railway API */}
          <line
            x1="316"
            y1="104"
            x2="340"
            y2="104"
            stroke="var(--line-strong)"
            strokeWidth="2"
            markerEnd="url(#infra-arrow)"
          />
          {/* Railway API -> Postgres */}
          <path
            d="M 526 78 L 548 78 L 548 48 L 566 48"
            stroke="var(--line-strong)"
            strokeWidth="2"
            fill="none"
            markerEnd="url(#infra-arrow)"
          />
          {/* Railway API -> External providers */}
          <path
            d="M 526 130 L 548 130 L 548 162 L 566 162"
            stroke="var(--line-strong)"
            strokeWidth="2"
            fill="none"
            markerEnd="url(#infra-arrow)"
          />

          {/* Browser */}
          <rect
            x="10"
            y="68"
            width="116"
            height="72"
            rx="12"
            fill="var(--surface-muted)"
            stroke="var(--line-strong)"
            strokeWidth="1.25"
          />
          <text
            x="68"
            y="98"
            textAnchor="middle"
            fontSize="12.5"
            fontWeight="700"
            fill="var(--ink)"
          >
            Navegador
          </text>
          <text
            x="68"
            y="118"
            textAnchor="middle"
            fontSize="10"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            mesma origem
          </text>

          {/* Vercel */}
          <rect
            x="154"
            y="58"
            width="162"
            height="92"
            rx="12"
            fill="var(--surface-muted)"
            stroke="var(--line-strong)"
            strokeWidth="1.25"
          />
          <text
            x="235"
            y="84"
            textAnchor="middle"
            fontSize="12.5"
            fontWeight="700"
            fill="var(--ink)"
          >
            Vercel (Next.js 16)
          </text>
          <text
            x="235"
            y="104"
            textAnchor="middle"
            fontSize="10"
            fill="var(--accent-text)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            /api/* (proxy SSR)
          </text>
          <text
            x="235"
            y="124"
            textAnchor="middle"
            fontSize="10"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            ou USE_MOCK=1
          </text>

          {/* Railway API */}
          <rect
            x="344"
            y="52"
            width="182"
            height="104"
            rx="12"
            fill="var(--accent-soft)"
            stroke="var(--accent)"
            strokeWidth="1.75"
          />
          <text
            x="435"
            y="78"
            textAnchor="middle"
            fontSize="12.5"
            fontWeight="700"
            fill="var(--ink)"
          >
            Railway · API FastAPI
          </text>
          <text
            x="435"
            y="98"
            textAnchor="middle"
            fontSize="10"
            fill="var(--accent-text)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            Docker non-root + Alembic
          </text>
          <text
            x="435"
            y="117"
            textAnchor="middle"
            fontSize="10"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            rate limit 10/min · SSRF
          </text>
          <text
            x="435"
            y="136"
            textAnchor="middle"
            fontSize="10"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            X-Request-ID + structlog
          </text>

          {/* Postgres */}
          <rect
            x="570"
            y="14"
            width="160"
            height="72"
            rx="12"
            fill="var(--surface-muted)"
            stroke="var(--line-strong)"
            strokeWidth="1.25"
          />
          <text
            x="650"
            y="40"
            textAnchor="middle"
            fontSize="12"
            fontWeight="700"
            fill="var(--ink)"
          >
            Postgres + pgvector
          </text>
          <text
            x="650"
            y="60"
            textAnchor="middle"
            fontSize="10"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            rede privada · HNSW + GIN
          </text>

          {/* External Providers */}
          <rect
            x="570"
            y="124"
            width="160"
            height="72"
            rx="12"
            fill="var(--surface-muted)"
            stroke="var(--line-strong)"
            strokeWidth="1.25"
          />
          <text
            x="650"
            y="150"
            textAnchor="middle"
            fontSize="12"
            fontWeight="700"
            fill="var(--ink)"
          >
            LLM / Embed / Langfuse
          </text>
          <text
            x="650"
            y="170"
            textAnchor="middle"
            fontSize="9.5"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            OpenAI · OpenRouter · Gemini
          </text>
        </svg>
      </div>

      {/* Mobile SVG */}
      <div className="sm:hidden">
        <svg
          viewBox="0 0 340 318"
          className="mx-auto h-auto w-full max-w-[340px] select-none"
          role="img"
          aria-labelledby="infra-svg-mobile-title"
        >
          <title id="infra-svg-mobile-title">
            Infraestrutura Vercel e Railway (versão compacta)
          </title>
          <defs>
            <marker
              id="infra-arrow-m"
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
            x="24"
            y="8"
            width="292"
            height="46"
            rx="10"
            fill="var(--surface-muted)"
            stroke="var(--line-strong)"
            strokeWidth="1.2"
          />
          <text x="170" y="29" textAnchor="middle" fontSize="12" fontWeight="700" fill="var(--ink)">
            Navegador → Vercel Next.js
          </text>
          <text
            x="170"
            y="45"
            textAnchor="middle"
            fontSize="10"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            proxy /api/* sem expor API_URL
          </text>

          <line
            x1="170"
            y1="54"
            x2="170"
            y2="78"
            stroke="var(--line-strong)"
            strokeWidth="1.75"
            markerEnd="url(#infra-arrow-m)"
          />

          <rect
            x="24"
            y="82"
            width="292"
            height="68"
            rx="10"
            fill="var(--accent-soft)"
            stroke="var(--accent)"
            strokeWidth="1.5"
          />
          <text x="170" y="106" textAnchor="middle" fontSize="12.5" fontWeight="700" fill="var(--ink)">
            Railway · API FastAPI
          </text>
          <text
            x="170"
            y="124"
            textAnchor="middle"
            fontSize="10"
            fill="var(--accent-text)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            Docker non-root · Alembic head
          </text>
          <text
            x="170"
            y="140"
            textAnchor="middle"
            fontSize="10"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            rate limit 10/min · SSRF guard
          </text>

          <path
            d="M 110 150 L 85 184"
            stroke="var(--line-strong)"
            strokeWidth="1.75"
            markerEnd="url(#infra-arrow-m)"
          />
          <path
            d="M 230 150 L 255 184"
            stroke="var(--line-strong)"
            strokeWidth="1.75"
            markerEnd="url(#infra-arrow-m)"
          />

          <rect
            x="8"
            y="188"
            width="156"
            height="64"
            rx="10"
            fill="var(--surface-muted)"
            stroke="var(--line-strong)"
            strokeWidth="1.2"
          />
          <text x="86" y="213" textAnchor="middle" fontSize="11.5" fontWeight="700" fill="var(--ink)">
            Postgres 16
          </text>
          <text
            x="86"
            y="232"
            textAnchor="middle"
            fontSize="9.5"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            pgvector + GIN privado
          </text>

          <rect
            x="176"
            y="188"
            width="156"
            height="64"
            rx="10"
            fill="var(--surface-muted)"
            stroke="var(--line-strong)"
            strokeWidth="1.2"
          />
          <text x="254" y="213" textAnchor="middle" fontSize="11.5" fontWeight="700" fill="var(--ink)">
            Provedores
          </text>
          <text
            x="254"
            y="232"
            textAnchor="middle"
            fontSize="9.5"
            fill="var(--ink-muted)"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            LLM · Embed · Langfuse
          </text>
        </svg>
      </div>
    </figure>
  );
}

import type { Metadata } from "next";
import { JetBrains_Mono, Plus_Jakarta_Sans } from "next/font/google";
import { SiteHeader } from "@/components/SiteHeader";
import "./globals.css";

const plusJakarta = Plus_Jakarta_Sans({
  subsets: ["latin"],
  variable: "--font-plus-jakarta",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-jetbrains-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: {
    default: "InvestDocs AI — RAG sobre fundos de investimento",
    template: "%s | InvestDocs AI",
  },
  description:
    "Assistente com RAG que responde perguntas sobre lâminas, regulamentos e informes de fundos brasileiros, sempre citando a fonte e recusando sem evidência.",
};

const COLOR_SCHEME_INIT_SCRIPT = `
try {
  var saved = localStorage.getItem("color-scheme");
  if (saved === "light" || saved === "dark") {
    var meta = document.querySelector('meta[name="color-scheme"]');
    if (meta) meta.setAttribute("content", saved);
  }
} catch (e) {}
`.trim();

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="pt-BR"
      className={`${plusJakarta.variable} ${jetbrainsMono.variable}`}
      suppressHydrationWarning
    >
      <head>
        <meta name="color-scheme" content="light dark" />
        <script
          dangerouslySetInnerHTML={{ __html: COLOR_SCHEME_INIT_SCRIPT }}
        />
      </head>
      <body className="flex min-h-dvh flex-col bg-bg text-ink antialiased">
        <a
          href="#conteudo-principal"
          className="visually-hidden focus-visible:fixed focus-visible:top-3 focus-visible:left-3 focus-visible:z-50 focus-visible:rounded-lg focus-visible:bg-accent focus-visible:px-4 focus-visible:py-2 focus-visible:text-sm focus-visible:font-semibold focus-visible:text-accent-ink focus-visible:shadow-lg"
        >
          Pular para o conteúdo principal
        </a>

        <SiteHeader />

        <main id="conteudo-principal" className="flex-1 py-8 sm:py-10">
          {children}
        </main>

        <footer className="border-t border-line bg-surface/60 py-6 text-xs text-ink-muted">
          <div className="mx-auto flex max-w-5xl flex-col gap-2 px-4 sm:flex-row sm:items-center sm:justify-between sm:px-6">
            <p>
              InvestDocs AI — Demonstração pública de RAG com citações verificáveis e recusa por falta de evidência.
            </p>
            <p>Conteúdo meramente informativo; não constitui recomendação de investimento.</p>
          </div>
        </footer>
      </body>
    </html>
  );
}

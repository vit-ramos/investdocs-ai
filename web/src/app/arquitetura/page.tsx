import type { Metadata } from "next";
import Link from "next/link";
import { ArrowLeft, Layers } from "lucide-react";
import { PageSection } from "@/components/PageSection";

export const metadata: Metadata = {
  title: "Arquitetura",
  description:
    "Visão técnica da arquitetura do InvestDocs AI — página em preparação.",
};

export default function ArquiteturaPage() {
  return (
    <div className="space-y-8">
      <PageSection
        id="arquitetura-intro"
        eyebrow="Engenharia de RAG"
        title="Arquitetura do InvestDocs AI"
        description="Esta página apresentará em breve o detalhamento técnico completo do pipeline de ingestão, busca híbrida, reranking, agente e observabilidade."
        headingLevel="h1"
      >
        <div className="rounded-2xl border border-dashed border-line-strong bg-surface p-8 text-center sm:p-12">
          <div className="mx-auto mb-4 inline-flex h-12 w-12 items-center justify-center rounded-xl bg-accent-soft text-accent-text">
            <Layers className="h-6 w-6" aria-hidden="true" />
          </div>
          <h2 className="text-lg font-semibold text-ink">Em breve</h2>
          <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-ink-muted">
            O conteúdo detalhado da arquitetura está reservado para a próxima etapa do projeto. Enquanto isso, experimente o sistema em funcionamento na página de consulta.
          </p>
          <div className="mt-6">
            <Link
              href="/"
              className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-accent-ink transition-colors hover:bg-accent-hover"
            >
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              Voltar para a consulta
            </Link>
          </div>
        </div>
      </PageSection>
    </div>
  );
}

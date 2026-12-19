import { PageSection } from "@/components/PageSection";
import { RagExplorer } from "@/components/RagExplorer";

export default function HomePage() {
  return (
    <div className="space-y-8">
      <PageSection
        id="hero"
        eyebrow="RAG para Fundos Brasileiros"
        title="Respostas fundamentadas em lâminas, regulamentos e informes"
        description="Faça perguntas sobre taxas, regras de resgate ou rentabilidade histórica. Cada resposta traz citações clicáveis com documento, página e trecho — e recusa responder quando não há evidência suficiente."
        headingLevel="h1"
      >
        <RagExplorer />
      </PageSection>
    </div>
  );
}

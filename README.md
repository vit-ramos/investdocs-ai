# InvestDocs AI

Assistente com RAG e agente que responde perguntas sobre documentos de fundos de investimento brasileiros (lâminas, regulamentos, informes mensais), sempre citando a fonte e recusando responder quando não há evidência.

> Status: estrutura inicial. Veja a especificação completa em [SPEC.md](SPEC.md).

## Estrutura

```
app/        api, ingestion, retrieval, agent, core
workers/    (v2) ingestão assíncrona
eval/       golden set e avaliação
tests/      pytest
data/raw/   PDFs baixados (gitignored)
infra/      Docker e deploy
docs/       arquitetura e decisões
```

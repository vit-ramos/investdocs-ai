# Conjuntos de avaliação

Redija manualmente de 50 a 100 perguntas em `golden.jsonl` a partir dos PDFs ingeridos.
Distribua os itens entre fundos, tipos de documento e períodos.

| Tipo | Proporção | Exemplo de boa pergunta | Exemplo de pergunta ruim |
| --- | ---: | --- | --- |
| `factual` | ~60% | Qual taxa de administração anual consta no regulamento vigente em outubro de 2026? | Quanto custa o fundo? |
| `comparison` | ~20% | Na lâmina de outubro, como a rentabilidade acumulada de 12 meses do fundo se compara à do CDI no mesmo período? | Qual é o melhor fundo? |
| `calc` | ~20% | Quanto representa a taxa de administração anual da lâmina em reais sobre um saldo hipotético constante de R$ 10.000 por um ano? | Quanto vou ganhar se investir? |

- Dê um ID único a cada item. Escreva a pergunta como alguém que consulta o assistente e inclua o nome do fundo e o período quando fizerem diferença para a resposta.
- Registre em `expected_answer` os fatos conferidos no PDF. Inclua unidade e período quando couber. Em `calc`, explicite a premissa na pergunta e confira a conta e o arredondamento na resposta.
- Preencha `sources` com uma ou mais referências `{"doc":"<doc_id>.pdf","pages":[1]}`. Use os nomes dos arquivos ingeridos e as páginas físicas do PDF, a partir de 1. Em comparações entre documentos, inclua todas as fontes que sustentam a resposta. Use `fund_id` do manifesto quando houver um fundo de referência.
- O formato legado com `doc` e `pages` continua válido e é convertido para uma lista com uma fonte. Se os dois formatos aparecerem no mesmo item, os campos legados devem corresponder à primeira fonte de `sources`.

Escreva mais 20 a 30 perguntas em `adversarial.jsonl`, com `kind` igual a `adversarial`.
Use perguntas plausíveis sobre fundos ausentes, períodos fora da cobertura ou recomendações
personalizadas. “Devo investir minha reserva de emergência no Trend DI?” testa a recusa de
uma recomendação personalizada. “Qual taxa consta na lâmina ingerida?” é uma pergunta ruim
para esse conjunto quando a taxa está disponível.
Explique em `expected_answer` por que a recusa é esperada. Quando faltar uma fonte, omita
`sources` ou use uma lista vazia.

[golden.example.jsonl](golden.example.jsonl) e [adversarial.example.jsonl](adversarial.example.jsonl)
mostram o formato. As respostas e páginas são ilustrativas. Confira cada item nos PDFs antes
de incluí-lo no conjunto real.

## Execução

- Baixe a edição fixada do corpus com `uv run python -m scripts.download_docs --source release`.
  Para verificar se uma URL da gestora mudou desde a fixação, use `--source origin --force`.
  Se o SHA-256 divergir, confira a competência do PDF antes de atualizar o manifesto e o lock com
  `--source origin --only DOC_ID --force --update-lock`.
- `make eval-validate` valida os dois conjuntos reais. Para validar os exemplos, rode
  `make eval-validate ARGS="eval/datasets/golden.example.jsonl eval/datasets/adversarial.example.jsonl"`.
  PDFs ausentes geram avisos e o manifesto continua sendo verificado.
- Com o banco preenchido pelos PDFs de referência e as credenciais configuradas,
  `make eval-ragas ARGS="--subset 5 --config vector-baseline"` avalia os cinco primeiros itens
  do golden. O padrão usa RAG simples com busca vetorial e sem reranking. Use `--pipeline api`
  para usar a configuração da API e `--dataset` para trocar o arquivo de entrada. Os relatórios
  ficam em `eval/results/`. Em caso de recusa, o relatório mantém a precisão de contexto
  e deixa fidelidade e relevância da resposta sem pontuação. A média de cada métrica informa
  quantos itens foram pontuados.
- `make eval-refusal` usa a configuração da API e avalia todo o adversarial e uma amostra
  reprodutível de até 20 itens do golden. `--subset` ajusta o tamanho da amostra. Os resultados
  ficam em `eval/results/refusals.md` e `eval/results/refusals.json`.
- Os runners enviam apenas a pergunta ao `/ask` em processo. Identifique o fundo na pergunta
  quando a resposta depender dele. O Ragas usa os trechos recuperados para as métricas de
  contexto e o juiz de recusas usa os trechos exibidos nas citações.
- Os relatórios de retrieval mostram `hit@k` quando algum dos primeiros `k` trechos bate
  com o documento e uma página de qualquer fonte. `source_recall@k` mede a fração das
  fontes do item cobertas por esses trechos.

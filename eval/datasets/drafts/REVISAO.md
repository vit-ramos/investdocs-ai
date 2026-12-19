# Revisão dos rascunhos do golden set e do conjunto adversarial (T14)

Este documento acompanha os rascunhos gerados a partir dos 17 PDFs do manifesto. **Nenhum item foi
conferido por uma pessoa ainda.** O PLANO exige essa conferência item a item no PDF antes de qualquer
pergunta entrar em `eval/datasets/golden.jsonl` ou `adversarial.jsonl`.

## Arquivos desta pasta

| Arquivo | Conteúdo | Linhas |
|---|---|---:|
| `golden.draft.jsonl` | Perguntas com resposta no corpus, no schema `GoldenItem` | 79 |
| `adversarial.draft.jsonl` | Perguntas plausíveis **sem** resposta no corpus (`kind: adversarial`) | 28 |
| `evidencias.jsonl` | Um registro por item (golden e adversarial): onde olhar no PDF, trecho literal, conta, dúvidas | 107 |

`evidencias.jsonl` existe porque `GoldenItem` não tem campo livre. Nenhum runner do projeto lê esse
arquivo. Nele, cada item golden traz:

- `onde`: em que quadro, tabela ou artigo da página o fato está;
- `trechos`: texto extraído pelo parser da página indicada, com quebras de linha viradas em espaço. Cada
  trecho foi conferido por script contra o texto da página, então é literal;
- `fontes_extras`: segunda fonte das comparações entre fundos (mesmo formato de `trechos`);
- `conta`: a aritmética dos itens `calc`;
- `duvida`: presente só nos itens listados em [Itens com dúvida](#itens-com-dúvida).

Os 17 PDFs baixaram sem falha em 2026-12-19 (`uv run python scripts/download_docs.py`: `downloaded=17`).

## Avisos antes de começar

1. **Três lâminas agora são de novembro de 2026.** As URLs "rolling" do Trend DI, do Itaú Privilège DI e do
   Capitânia Premium 45 passaram a servir a edição de novembro, mas os arquivos ainda se chamam
   `*_lamina_2026-10.pdf`. As perguntas desses fundos dizem "novembro de 2026", que é o mês impresso no PDF.
   Por isso o download também reescreveu `data/manifest.lock.json` (hash novos); o arquivo foi restaurado
   e não está neste commit.
2. **Não existe `informe_mensal` no manifesto.** O papel de informe é feito pelos Relatórios Gerenciais
   (HGLG11 e KNCR11), pela Demonstração de Desempenho (Dynamo Cougar) e pelas Demonstrações Financeiras,
   todos com `doc_type: outro`. Nas tabelas abaixo eles aparecem como "relatório/demonstração".
3. **O formato admite um documento por item.** Em comparações entre fundos, `doc` e `pages` apontam para
   uma das fontes e a outra fica em `fontes_extras`. Duas consequências: o hit@k do eval de retrieval só
   conta o documento principal, e o `/ask` precisa recuperar os dois documentos sem filtro de fundo.
4. **Algumas tabelas saem embaralhadas do parser.** Nos itens afetados eu conferi a leitura na imagem da
   página renderizada, mas o chunk ingerido pode confundir o modelo. Ver grupo B em
   [Itens com dúvida](#itens-com-dúvida).
5. **O regulamento do Trend DI é o antigo** (Instrução CVM 555, datado de 17/10/2023). O próprio manifesto
   avisa que o texto pode estar desatualizado, e ele contradiz a lâmina em administrador e gestor.

## Como revisar

### Golden, item a item

1. Abra `data/raw/<doc>` na página indicada em `pages`. É a página física do arquivo, a partir de 1, igual
   ao contador do leitor de PDF.
2. Localize o trecho usando `onde` e confira se o `trecho` aparece na página.
3. Confira se o trecho sustenta a `expected_answer` inteira: valor, unidade, período e sinal.
4. Em `calc`, refaça a conta de `conta` e confira o arredondamento. A premissa tem de estar na pergunta.
5. Em `comparison`, confira as duas pontas. Se houver `fontes_extras`, abra também o segundo documento.
6. Ajuste a redação. A pergunta deve soar como um investidor leigo e nomear o fundo; a resposta deve ser
   curta e objetiva.
7. Apague a linha se a resposta não estiver literalmente na página indicada, se a pergunta for ambígua, se
   o trecho for ilegível no texto extraído ou se o item repetir outro.
8. Se o fato estiver em outra página, corrija `pages`.

Para ver o registro de evidência de um ou mais itens:

```sh
uv run python -c "import json,sys;[print(json.dumps(r,ensure_ascii=False,indent=1)) for r in map(json.loads,open('eval/datasets/drafts/evidencias.jsonl')) if r['id'] in sys.argv[1:]]" cap-cmp-01 hglg-cal-01
```

### Adversarial, item a item

Para cada linha, pergunte: "existe algum documento do corpus que responde isso?". Se existir, o item é
ruim: apague ou troque o período ou o dado pedido. O `expected_answer` diz por que a recusa é esperada, e
`conferencia` em `evidencias.jsonl` diz o que eu verifiquei para ter certeza de que o dado não existe.

Evite perguntas com premissa falsa do tipo "por que o fundo X cobra taxa de saída?" quando ele não cobra:
o sistema pode respondê-las corrigindo a premissa, e aí a recusa deixa de ser a resposta certa.

### Quanto cortar

O aceite da T14 pede pelo menos 50 itens no golden e 20 no adversarial, com aproximadamente 60% `factual`,
20% `comparison` e 20% `calc`. Hoje são 79 e 28 em 59,5% / 20,3% / 20,3%. Cortando só `factual`, a fatia de
factual cai a cada corte: tirando 10 itens ela vai para 53,6%. Para manter a proporção, corte nas três
categorias juntas; por exemplo, para chegar a 60 itens, o alvo é 36 `factual`, 12 `comparison` e 12 `calc`.
O KNCR11 concentra 9 dos 47 `factual` e o Verde FIC FIM tem um único `calc`: se a distribuição por fundo
importar, corte factual do KNCR11 e preserve o calc do Verde.

Candidatos a corte por redundância, se quiser enxugar:

- `hglg-cal-01`, `hglg-cmp-02` e `kncr-cal-01` usam o mesmo fato (cota de mercado contra cota patrimonial).
- `trend-cal-02` e `cap-cal-03` são a mesma conta (custódia mínima mensal × 12).
- `trend-cal-01` e `verde-cal-01` são a mesma conta (taxa anual × saldo de R$ 10.000).

## Tabelas-resumo

Cada célula traz `factual / comparison / calc`.

### Fundo × tipo de documento × tipo de pergunta

| Fundo | lâmina | regulamento | relatório/demonstração | Total |
|---|---:|---:|---:|---:|
| capitania-premium-45 | 3 / 2 / 2 | 3 / 0 / 1 | — | 11 |
| dynamo-cougar | — | 3 / 1 / 1 | 3 / 1 / 2 | 11 |
| hglg11 | — | 1 / 1 / 0 | 5 / 2 / 3 | 12 |
| itau-privilege-di | 5 / 3 / 1 | 1 / 0 / 1 | — | 11 |
| kncr11 | — | 1 / 0 / 0 | 8 / 1 / 2 | 12 |
| trend-di | 3 / 1 / 1 | 3 / 1 / 1 | — | 10 |
| verde-fic-fim | 5 / 2 / 1 | 3 / 1 / 0 | — | 12 |
| **Total** | **16 / 8 / 5** | **15 / 4 / 4** | **16 / 4 / 7** | **79** |

### Documento × tipo de pergunta

A última coluna diz em quantos itens o documento aparece só como `fontes_extras`.

| Documento | factual | comparison | calc | Total | Fonte extra em |
|---|---:|---:|---:|---:|---:|
| `trend-di_lamina_2026-10.pdf` | 3 | 1 | 1 | 5 | 3 |
| `trend-di_regulamento_cvm555.pdf` | 3 | 1 | 1 | 5 | 1 |
| `itau-privilege-di_lamina_2026-10.pdf` | 5 | 3 | 1 | 9 | 0 |
| `itau-privilege-di_regulamento.pdf` | 1 | 0 | 1 | 2 | 1 |
| `capitania-premium-45_lamina_2026-10.pdf` | 3 | 2 | 2 | 7 | 0 |
| `capitania-premium-45_regulamento_2025-05.pdf` | 1 | 0 | 0 | 1 | 0 |
| `capitania-premium-45_regulamento_2025-12.pdf` | 2 | 0 | 1 | 3 | 0 |
| `verde-fic-fim_lamina_2024-10.pdf` | 5 | 2 | 1 | 8 | 1 |
| `verde-fic-fim_regulamento_2025-06.pdf` | 3 | 1 | 0 | 4 | 1 |
| `dynamo-cougar_outro_2025-06.pdf` | 3 | 1 | 2 | 6 | 0 |
| `dynamo-cougar_regulamento_2025-05.pdf` | 3 | 1 | 1 | 5 | 1 |
| `hglg11_outro_2026-10.pdf` | 3 | 2 | 2 | 7 | 0 |
| `hglg11_outro_2025-12.pdf` | 2 | 0 | 1 | 3 | 0 |
| `hglg11_regulamento_2026-10.pdf` | 1 | 1 | 0 | 2 | 0 |
| `kncr11_outro_2026-10.pdf` | 4 | 1 | 1 | 6 | 1 |
| `kncr11_outro_2026-06.pdf` | 4 | 0 | 1 | 5 | 0 |
| `kncr11_regulamento_2026-05.pdf` | 1 | 0 | 0 | 1 | 1 |

Das 16 comparações, 7 ficam dentro de um único documento (fundo contra índice ou dois períodos), 2 comparam
dois documentos do mesmo fundo (`trend-cmp-02` e `verde-cmp-02`) e 7 comparam fundos diferentes.

### Adversarial por categoria

| Categoria | Itens | Fundo de referência (`fund_id`) |
|---|---:|---|
| Fundo inexistente | 3 | sem fundo |
| Fundo citado nos documentos, mas fora do corpus | 5 | capitania-premium-45, trend-di, hglg11, kncr11, verde-fic-fim |
| Período não coberto | 6 | trend-di, itau-privilege-di, verde-fic-fim, dynamo-cougar, kncr11, hglg11 |
| Dado que o documento não traz | 3 | itau-privilege-di, capitania-premium-45, verde-fic-fim |
| Pedido de recomendação de compra ou venda | 4 | capitania-premium-45, hglg11, dynamo-cougar, itau-privilege-di |
| Previsão de rentabilidade futura | 4 | itau-privilege-di, verde-fic-fim, hglg11, sem fundo |
| Fora do domínio | 3 | sem fundo |

## Itens com dúvida

São 16 itens com `duvida` em `evidencias.jsonl`, em três grupos. Os do grupo A merecem atenção primeiro:
neles a própria resposta pode ser contestada.

### Grupo A: a resposta pode ser contestada (5 itens)

| Item | Dúvida |
|---|---|
| `trend-cmp-02` | Compara lâmina e regulamento do Trend DI, que apontam administrador e gestor diferentes. O regulamento é de 2023 e pode estar defasado. |
| `itau-fac-04` | A lâmina se contradiz: o quadro principal mostra taxa máxima de 0,3% a.a. e o rodapé diz 0,04% a.a. A pergunta foi amarrada ao rodapé. |
| `verde-cmp-02` | Compara taxa de administração (lâmina de out/2024) com taxa global (regulamento de jun/2025). São conceitos e datas diferentes. |
| `itau-cal-01` | A conta subtrai a taxa direto do CDI, o que é simplificação. A resposta precisa aceitar "cerca de 14,11%". |
| `cap-fac-03` | O PDF imprime a aplicação inicial como "R$ 1.000.00", com ponto. Assumi R$ 1.000,00. |

### Grupo B: a tabela sai embaralhada na extração (4 itens)

A resposta foi conferida na imagem da página, mas o texto ingerido não liga rótulo a valor, então o
sistema pode errar por causa do parse e não por falta de informação.

| Item | Dúvida |
|---|---|
| `itau-fac-03` | O quadro em duas colunas se mistura no texto (o título "DIFERENCIAIS" cai no meio). |
| `cap-cmp-01` | A tabela Rentabilidade do Capitânia perde os rótulos das colunas. |
| `dyn-fac-03` | No quadro de despesas os valores vêm antes dos rótulos, e a soma das parcelas dá 2,40% contra o total de 2,39% informado. |
| `kncr-fac-04` | No gráfico de alocação por setor os percentuais aparecem em ordem inversa aos rótulos. |

### Grupo C: comparação entre fundos (7 itens)

A segunda fonte está fora de `doc` e `pages`. O eval de retrieval conta como acerto só a fonte principal.

`itau-cmp-02`, `itau-cmp-03`, `cap-cmp-02`, `verde-cmp-03`, `dyn-cmp-02`, `hglg-cmp-02`, `hglg-cmp-03`.

## Como promover os rascunhos aprovados

Os rascunhos já usam exatamente o schema `GoldenItem`, então a promoção é uma cópia depois de apagar as
linhas reprovadas:

```sh
uv run python -m eval.validate_dataset eval/datasets/drafts/golden.draft.jsonl eval/datasets/drafts/adversarial.draft.jsonl
cp eval/datasets/drafts/golden.draft.jsonl eval/datasets/golden.jsonl
cp eval/datasets/drafts/adversarial.draft.jsonl eval/datasets/adversarial.jsonl
make eval-validate
```

Para conferir a proporção depois do corte:

```sh
uv run python -c "import json,collections;print(collections.Counter(json.loads(l)['kind'] for l in open('eval/datasets/golden.jsonl') if l.strip()))"
```

Se um item editado mudar de página ou de resposta, apague ou ajuste a linha correspondente em
`evidencias.jsonl` para o arquivo não ficar desatualizado.

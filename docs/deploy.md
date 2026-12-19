# Deploy no Railway

## 1. Crie o projeto e o banco

1. Crie um projeto vazio no Railway com o ambiente `production`. Anote o ID do projeto.
2. Adicione um serviço Docker Image chamado `postgres` com a imagem
   `ghcr.io/railwayapp-templates/postgres-ssl:16`, que inclui pgvector. Monte um volume
   persistente em `/var/lib/postgresql/data`. Use somente a rede privada para o banco.
3. Na aba **Variables** do `postgres`, preencha `POSTGRES_USER=investdocs`,
   `POSTGRES_DB=investdocs`, `PGDATA=/var/lib/postgresql/data/pgdata` e `POSTGRES_PASSWORD`
   com uma senha aleatória longa. `openssl rand -hex 32` gera uma senha que pode ser
   usada diretamente na URL. Aplique as mudanças e aguarde o banco iniciar.
   A migração da API cria a extensão `vector` e as tabelas. [Imagem do Postgres](https://github.com/railwayapp-templates/postgres-ssl#extensions)

## 2. Configure API e UI

Crie dois serviços vazios chamados `api` e `ui`, com uma réplica cada e o diretório raiz do
repositório (`/`). Ambos usam `infra/Dockerfile`. A UI instala o extra `ui` no build da mesma
receita. O comando da API aplica as migrações Alembic antes de iniciar o Uvicorn. Os dois
processos escutam na porta `PORT` do serviço.

Em **Settings**, configure o builder **Dockerfile**, o healthcheck `/health` e o timeout
de 180 segundos. Cole o valor de `startCommand` do [arquivo de referência](../infra/railway.toml)
nos dois serviços, incluindo `/bin/sh -ec` e suas aspas simples, e excluindo os delimitadores
TOML `'''`. O Railway encerrou a adesão de serviços novos ao mecanismo que lê esse arquivo
automaticamente. [Configuração do Railway](https://docs.railway.com/config-as-code)

Na aba **Variables**, configure estes valores. O caminho do Dockerfile é relativo à raiz.

| Serviço | Variável | Valor |
|---|---|---|
| API e UI | `RAILWAY_DOCKERFILE_PATH` | `infra/Dockerfile` |
| API | `PORT` | `8000` |
| API | `DATABASE_URL` | `postgresql+asyncpg://${{postgres.POSTGRES_USER}}:${{postgres.POSTGRES_PASSWORD}}@${{postgres.RAILWAY_PRIVATE_DOMAIN}}:5432/${{postgres.POSTGRES_DB}}` |
| API | `OPENAI_API_KEY` | Chave de um projeto OpenAI para a demo |
| API | `LLM_PROVIDER` / `EMBEDDING_PROVIDER` | Opcional; use provedores gratuitos conforme [providers.md](providers.md) |
| API | `CORS_ORIGINS` | Origem(ns) do frontend web, separadas por vírgula (padrão `http://localhost:3000`) |
| API | `ADMIN_API_KEY` | Segredo novo, independente da senha do banco, para `X-API-Key` no `/ingest` |
| API | `ASK_RATE_LIMIT` | `10/minute`, ajustável no formato `N/minute` |
| API | `TRUST_RAILWAY_PROXY` | `true` para o domínio HTTP público do Railway |
| UI | `PORT` | `7860` |
| UI | `EXTRAS` | `--extra ui` |
| UI | `API_URL` | `https://${{api.RAILWAY_PUBLIC_DOMAIN}}` |

Gere os domínios HTTPS de `api` e `ui` em **Networking → Public Networking** e aplique as
mudanças. Use a entrada HTTP do Railway para a API e mantenha apenas serviços confiáveis no
ambiente privado. A borda pública reescreve os cabeçalhos de IP. A rede privada permite que
outros serviços escolham seus próprios cabeçalhos. O limite reside na memória da API e
reinicia com o processo. As perguntas da UI saem do servidor Gradio e compartilham a cota
do IP dele. [Domínios públicos](https://docs.railway.com/networking/public-networking) · [Cabeçalhos do Railway](https://station.railway.com/questions/railway-http-ingress-and-trusted-client-a25955eb)

Para habilitar tracing, configure `LANGFUSE_ENABLED=true`, `LANGFUSE_PUBLIC_KEY`,
`LANGFUSE_SECRET_KEY` e `LANGFUSE_HOST` na API. Os demais padrões estão em
[`.env.example`](../.env.example).

### Modo demo e BYOK

Configure a chave de chat do provedor escolhido por `LLM_PROVIDER` no serviço da API.
`DEMO_DAILY_LIMIT=200` limita o total de perguntas do demo até a próxima meia-noite UTC.
`DEMO_DAILY_LIMIT=0` ou a ausência da chave de chat desativa o demo. O provedor de
embeddings do corpus continua configurado no servidor, inclusive em instalações que usam só BYOK.
O modelo Gemini padrão para chat é `gemini-3.5-flash-lite`, disponível no nível gratuito
conforme as cotas do projeto. [Preços e free tier do Gemini](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite)

A migração Alembic `0002` cria `investdocs_demo_usage`, que guarda o dia UTC e o número de
perguntas admitidas. Aplique `alembic upgrade head` antes de servir o demo. Se a API usar
uma role separada da role de migração, conceda a ela `SELECT`, `INSERT` e `UPDATE` na tabela.
O contador é compartilhado entre réplicas e permanece após reinício. Os limites por IP
(`ASK_RATE_LIMIT=10/minute` e `BYOK_RATE_LIMIT=30/minute`) continuam na memória de cada processo.
No modo proxy, a API aplica esses limites ao IP que a borda vê na chamada do proxy. No modo
direto, a borda vê o IP da conexão do visitante.

No deploy do Next.js com proxy, aponte `API_URL` para a URL HTTPS da API e deixe `USE_MOCK=0`.
Mantenha a captura de cabeçalhos de requisição desativada também na infraestrutura do proxy e da API.
Confira `GET /config/public` e os modelos permitidos antes de abrir o acesso público.
[Configuração dos provedores](providers.md#modo-demo-e-byok)

## 3. Configure o GitHub Actions

1. No Railway, abra **Project Settings → Tokens** e crie um token para `production`.
2. No GitHub, abra **Settings → Secrets and variables → Actions**. Em **Secrets**, cadastre
   `RAILWAY_TOKEN`. Em **Variables**, cadastre `RAILWAY_PROJECT_ID` com o ID anotado.
3. Mantenha os serviços `api` e `ui` sem uma integração GitHub com deploy automático. O
   workflow `Deploy Railway` usa `railway up` após o `CI` concluir com sucesso em um push
   para `main`. Ele usa o SHA aprovado, desde que ainda esteja na ponta de `main`, e
   pula o job de publicação quando o token está ausente. [Tokens de deploy](https://docs.railway.com/cli/deploying#using-project-tokens)

## 4. Execute a ingestão inicial

Depois de a API passar no `/health`, rode a partir da raiz do repositório numa máquina com
`uv`, Railway CLI e OpenSSH. Baixe os PDFs da release do corpus para `data/raw/`. O comando
valida cada SHA-256 contra `data/manifest.lock.json`. Registre
sua chave pública com `railway ssh keys add --key CAMINHO_DA_CHAVE_PUBLICA` após o login.
O comando envia o manifesto, seu lock e os PDFs pelo SSH para um diretório temporário da API.
A ingestão usa as credenciais e a rede privada do serviço. [SSH no Railway](https://docs.railway.com/cli/ssh)

```sh
make install
uv run python -m scripts.download_docs --source release --release-tag corpus-2026-12
railway login

# Use o domínio gerado para o serviço api, sem https://.
API_DOMAIN=seu-servico.up.railway.app

tar -cf - data/manifest.yaml data/manifest.lock.json data/raw |
  ssh -T "$API_DOMAIN@ssh.railway.com" '
    set -eu
    work_dir=$(mktemp -d)
    trap "rm -rf -- \"$work_dir\"" EXIT
    tar -xf - -C "$work_dir"
    cd /app
    /app/.venv/bin/python -m app.ingestion \
      --manifest "$work_dir/data/manifest.yaml" --raw-dir "$work_dir/data/raw"
  '
```

Confira o resumo e os documentos com falha. A CLI pula PDFs já ingeridos com o mesmo
SHA-256. Reinicie a UI após a carga para atualizar a lista de fundos, que é montada no
start do Gradio. O `/ingest` pode receber cargas pontuais de PDF ou URL com o cabeçalho
`X-API-Key`. URLs são limitadas a destinos públicos, inclusive após redirecionamentos.

## 5. Confira a publicação e os custos

```sh
curl --fail "https://$API_DOMAIN/health"
curl --fail "https://$API_DOMAIN/funds"
curl --fail "https://$API_DOMAIN/ask" \
  -H 'Content-Type: application/json' \
  --data '{"question":"Qual é a taxa de administração do Trend DI?","fund_ids":["trend-di"]}'
```

Abra o domínio da UI e pergunte pelo nome de um fundo carregado. Confira as fontes e o número
da página em uma resposta fundamentada. Tanto a API quanto a UI expõem `/health`.

O Hobby custa a partir de **US$ 5/mês**, com US$ 5 de uso incluídos e cobrança do excedente.
Como referência, se os três serviços somarem em média 1 GB de RAM, 0,1 vCPU, 1 GB de volume
e 2 GB de tráfego de saída no mês, o total será cerca de **US$ 12,25/mês** no Railway. O
consumo da OpenAI é cobrado à parte. Acompanhe a estimativa de uso no painel depois de alguns
dias. [Preços do Railway](https://docs.railway.com/pricing/plans)

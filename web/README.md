# InvestDocs AI — Frontend Web

Interface pública em **Next.js (App Router) + TypeScript + Tailwind CSS** para demonstrar o sistema RAG do InvestDocs AI em funcionamento: consulta sobre fundos de investimento brasileiros com filtro por fundo, citações clicáveis (documento, página e trecho), guardrail de recusa quando não há evidência, medição de latência, `trace_id` copiável e histórico da sessão.

## Gerenciador de pacotes e stack

- **Gerenciador:** `npm` (Node.js >= 20; testado com Node 24 e npm 11)
- **Framework:** Next.js 16 (App Router) + React 19 + TypeScript
- **Estilização:** Tailwind CSS v4 com suporte automático a tema claro/escuro (`color-scheme`)
- **Testes e qualidade:** Vitest + Testing Library, ESLint e `tsc --noEmit`

## Como rodar localmente

```bash
cd web
npm install
cp .env.example .env.local
```

### 1. Modo demonstração (sem backend)

Ideal para testar a interface antes de subir a API FastAPI/Postgres:

```bash
USE_MOCK=1 npm run dev
```

Ou defina `USE_MOCK=1` (e opcionalmente `NEXT_PUBLIC_USE_MOCK=1`) em `web/.env.local`. Nesse modo, `/api/health`, `/api/funds` e `/api/ask` retornam respostas fictícias realistas, incluindo cenários factual, comparativo, cálculo e recusa.

### 2. Conectado à API FastAPI local ou no Railway

Com a API FastAPI rodando (por padrão em `http://localhost:8000`):

```bash
API_URL=http://localhost:8000 npm run dev
```

Acesse [http://localhost:3000](http://localhost:3000).

## Variáveis de ambiente e modos de conexão (Proxy vs. CORS)

| Variável | Onde roda | Padrão | Descrição |
|---|---|---|---|
| `API_URL` | Servidor Next.js | `http://localhost:8000` | URL base da API FastAPI usada pelos Route Handlers `/api/*`. Não é exposta ao navegador. |
| `NEXT_PUBLIC_API_URL` | Navegador / fallback | `http://localhost:8000` | URL pública da API. Usada no navegador apenas quando `NEXT_PUBLIC_API_DIRECT=1` (ou como fallback no proxy se `API_URL` não estiver definida). |
| `NEXT_PUBLIC_API_DIRECT` | Navegador | `0` | `0` (padrão): usa proxy `/api/*`. `1`: navegador chama `NEXT_PUBLIC_API_URL` diretamente (requer `CORS_ORIGINS` configurado na API). |
| `USE_MOCK` | Servidor Next.js | `0` | Quando `1`, os Route Handlers `/api/*` respondem com dados mockados realistas. |
| `NEXT_PUBLIC_USE_MOCK` | Navegador e servidor | `0` | Quando `1`, ativa respostas mockadas também no modo direto no navegador e no proxy. |

### Por que o modo Proxy é o padrão?

- **Sem CORS:** o navegador conversa apenas com a mesma origem (`/api/health`, `/api/funds`, `/api/ask`).
- **URL privada no servidor:** `API_URL` fica apenas nas variáveis de servidor da plataforma (Vercel/Netlify), sem vazar o endpoint interno no bundle do cliente.
- **Compatível com CORS direto:** caso prefira chamadas diretas do navegador para o Railway (ex.: hospedagem puramente estática), defina `NEXT_PUBLIC_API_DIRECT=1`, `NEXT_PUBLIC_API_URL=https://sua-api.up.railway.app` e configure `CORS_ORIGINS` na API FastAPI.

## Comandos disponíveis

Execute dentro de `web/`:

```bash
npm run lint       # ESLint
npm run typecheck  # tsc --noEmit
npm test           # Vitest + Testing Library
USE_MOCK=1 npm run build  # Build de produção Next.js
```

## Deploy

### Vercel (recomendado)

1. Importe este repositório na Vercel.
2. Em **Root Directory**, selecione `web`.
3. Configure as variáveis de ambiente no projeto da Vercel:
   - Modo padrão (proxy): `API_URL=https://sua-api.up.railway.app` (e `USE_MOCK=0`).
   - Modo demo sem backend: `USE_MOCK=1` e `NEXT_PUBLIC_USE_MOCK=1`.
4. O arquivo [`vercel.json`](vercel.json) já explicita o framework `nextjs`. Faça o deploy.

### Alternativa: Netlify

1. Conecte o repositório no Netlify com **Base directory** = `web` e **Build command** = `npm run build`.
2. O runtime Next.js do Netlify (`@netlify/plugin-nextjs`, detectado automaticamente) executa os Route Handlers `/api/*` em serverless/edge functions.
3. Defina `API_URL=https://sua-api.up.railway.app` nas variáveis de ambiente do site.

### Alternativa: Cloudflare Pages

1. Conecte o repositório com **Root directory** = `web`.
2. Para manter o proxy SSR (`/api/*`), utilize o adaptador `@opennextjs/cloudflare` (ou `@cloudflare/next-on-pages`) e configure `API_URL` nas variáveis de ambiente do Pages.
3. Caso prefira publicar sem SSR/Functions, configure `NEXT_PUBLIC_API_DIRECT=1` e `NEXT_PUBLIC_API_URL=https://sua-api.up.railway.app` (com `CORS_ORIGINS` liberado na API).

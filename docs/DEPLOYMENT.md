# Deployment and operations

NeuroRoute runs as one Docker image: FastAPI serves the OpenAI-compatible API, and the same container serves the built React website and console. The image can run behind any HTTPS reverse proxy.

The current hosted setup separates static delivery from inference:

- [Web app](https://neuroroute-navy.vercel.app) is served by Vercel.
- The API runs on an OCI VM behind Caddy with HTTPS at [129.146.16.224.nip.io](https://129.146.16.224.nip.io).
- Vercel rewrites API paths to the OCI origin. The browser remains on the Vercel origin.

The hosted API uses free-tier cloud providers (Groq, Gemini, and NVIDIA) configured via the VM's runtime environment. Health checks, authentication, console traces, and chat completions run against the OCI backend.

## Production configuration

Production startup is deliberately fail-closed:

- Development API keys are always rejected.
- Account signup defaults to closed. Set **NR_ALLOW_SIGNUP=true** only when an active admin already exists and public signup is intended.
- A new production database must have **NR_ADMIN_EMAIL** and an **NR_ADMIN_PASSWORD** of at least eight characters. Otherwise startup requires an existing active admin and exits with a configuration error.
- Bundled Acme Cloud example policies load in development only. Set **NR_LOAD_SAMPLE_DOCS=true** only for a demo. A custom **DOCS_DIR** is indexed in any environment.

Create .env from [.env.example](../.env.example). Keep provider credentials and admin passwords in the host's secret store; never commit them.

| Variable | Purpose |
|---|---|
| NR_ENV | Set to production on public deployments. |
| NR_ADMIN_EMAIL, NR_ADMIN_PASSWORD | Bootstrap the owner account on first start. The password is reapplied on each start. |
| NR_ALLOW_SIGNUP | Optional override. Defaults to open in development and closed in production. |
| NR_MODELS_FILE | Model registry: models.yaml for cloud providers, models.local.yaml for Ollama, or models.hybrid.yaml. |
| GROQ_API_KEY, GEMINI_API_KEY, NVIDIA_API_KEY | Optional provider credentials. A registry entry is available only when its provider is configured. |
| NR_EMBEDDER | auto, fastembed, or hashing. Use hashing on small-memory hosts. |
| DATABASE_URL | Postgres is recommended for persistent accounts, sessions, traces, keys, and learned experience. SQLite is suitable for local use or a single VM with a persistent volume. |
| DOCS_DIR | Directory for Markdown knowledge documents. Mount persistent storage here in production so admin uploads survive container replacement. |
| NR_LOAD_SAMPLE_DOCS | Opt in to bundled demo policies. Defaults to false in production and true in development. |
| NR_REDIS_URL | Optional Redis Pub/Sub for event fan-out and per-key memory invalidation across replicas. |
| FORWARDED_ALLOW_IPS | Trusted reverse-proxy addresses or CIDRs. Defaults to local/private networks; set the exact proxy range when it runs elsewhere. Never use * on a publicly reachable container. |
| NR_TRUST_VERCEL_HEADERS, NR_PROXY_SHARED_SECRET | Controls trusting `X-Vercel-Forwarded-For` from edge proxies. When `NR_PROXY_SHARED_SECRET` is set, callers must present matching `X-NR-Proxy-Secret`; otherwise an unspoofable raw-peer rate limiter backs up `DemoLimiter`. |
| NR_MAX_CONCURRENT_INFERENCE, NR_MAX_SSE_CONNECTIONS | Admission-control limits (`64` concurrent model executions, `200` concurrent SSE trace streams) returning `503 Retry-After` under traffic saturation instead of memory exhaustion. |
| ADMIN_TOKEN | Optional headless token for POST /admin/keys (must be >= 12 chars in production). The console uses the owner session instead. |
| PUBLIC_DEMO_KEY | Optional shared key for the public demo. It enables unauthenticated usage and should be paired with conservative demo limits. |
| CORS_ORIGINS | Comma-separated origins for browser clients hosted on a different origin. Same-origin console calls do not require CORS. |

## Local development

Requirements: Python 3.11+, uv, Node.js 24+, and (for local model inference) Ollama.

    cp .env.example .env
    cd backend
    uv sync --group dev
    cd ../website
    npm ci
    npm run build
    cd ../backend
    uv run uvicorn app.main:app --reload --port 8000

Open http://localhost:8000. The development profile defaults to Ollama. Pull the models listed in backend/config/models.local.yaml and keep Ollama running to use local inference. The API and console can also start without model credentials for health checks and UI work.

To use cloud providers, add the relevant keys to .env, set NR_MODELS_FILE=models.yaml (or models.hybrid.yaml), then run uv run python ../scripts/check_providers.py from backend/.

## Build and test

Run the same core checks as CI:

    cd backend
    uv run --group dev ruff check app tests ../bench ../scripts
    uv run --group dev pytest -q
    cd ../website
    npm ci
    npm run build
    cd ..
    docker build -t neuroroute:local .

The GitHub Actions workflow also builds the Docker image and smoke-tests health, the static site, a client-side route, session behavior, and unknown API paths. A successful website build alone does not verify API rewrites or container startup.

## Docker deployment

Build the image and provide production secrets through the runtime environment. For a single-node SQLite setup,
set NR_ENV=production, owner credentials, DATABASE_URL=sqlite+aiosqlite:////app/backend/data/neuroroute.db, and
DOCS_DIR=/app/backend/data/docs in .env:

    docker build -t neuroroute .
    docker volume create neuroroute-data
    docker run -d --name neuroroute -p 7860:7860 --env-file .env -v neuroroute-data:/app/backend/data neuroroute

The reverse proxy should terminate TLS and forward the original scheme and client address. Keep port 7860 private where possible. The container trusts forwarded headers only from configured proxy CIDRs. Avoid exposing the API directly with an unrestricted proxy-header trust setting.

For local development with Postgres, run docker compose up --build. The Compose service includes a named database volume. Production deployments should back up the database and knowledge directory independently.

## Vercel and OCI

The Vercel project uses website/ as its Root Directory and website/vercel.json to proxy API paths to the OCI origin. The root .vercelignore keeps the upload allowlisted to website sources and excludes local environment files, databases, dependencies, and build output.

For a direct CLI deployment, run from the repository root:

    vercel --cwd "$PWD" --prod --yes --project neuroroute --scope <vercel-workspace>

OCI hosts the backend in an isolated VM and network, with Caddy handling HTTPS. Keep the API container on an internal Docker network behind Caddy; only ports 80 and 443 should be reachable publicly. The current VM uses a single instance and SQLite on a block volume. It is a small single-node deployment, not a highly available or horizontally scaled setup. Use Postgres, persistent document storage, backups, and shared rate-limit/quota state before serving production customer workloads.

After each API deployment, verify both the direct origin and the Vercel proxy:

    curl -fsS https://129.146.16.224.nip.io/healthz
    curl -fsS https://neuroroute-navy.vercel.app/healthz
    curl -fsS https://neuroroute-navy.vercel.app/auth/session
    curl -fsS https://neuroroute-navy.vercel.app/app/traces >/dev/null

The health response reports configured providers, active tiers, embedder, and indexed document chunks. An empty provider list means model calls are not ready.

## Data and scaling

- Traces include a PII-masked prompt preview, routing decisions, model/provider names, timings, token counts, and estimated cost. Set retention and access policies appropriate to your users.
- SQLite, provider quotas, circuit breakers, rate limits, the answer cache, and event queues are process-local. Redis shares only live events and invalidates per-key memory snapshots; it does not coordinate provider quotas or rate limits.
- In production (`NR_ENV=production`), non-admin accounts and demo visitors are capped at 5 hosted API calls (`NR_FREE_CALLS_LIMIT=5`, persisted per user in SQLite/Postgres and tracked per IP for public demo requests) before prompting for BYOK (`X-BYOK-Groq`, `X-BYOK-Gemini`, `X-BYOK-Nvidia`), which bypasses host credits and host circuit breakers completely.
- A single worker is intentional because several routing components are process-local. Before adding replicas, move state that must be consistent across workers to shared services.
- Back up Postgres and the configured knowledge directory. The image filesystem is not a durable data store.
- Free-tier provider quotas and hosting plans change. Verify current limits with each provider and host before relying on them.

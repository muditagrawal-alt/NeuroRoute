# Deploying NeuroRoute

NeuroRoute ships as **one Docker image**: the OpenAI-compatible gateway and the web app (website at `/`, sign-in at
`/login`, console at `/app`, built from `website/` in a Node build stage) run in one process. A deployment needs three free API keys and, optionally, a free Postgres database.

```
                ┌──────────────── one container (Dockerfile at repo root) ────────────────┐
 browser ─────► │  / website · /app console · /v1/* OpenAI-compatible API · /healthz     │
 OpenAI SDK ──► │  routing · tools · verifier · cache · experience memory (in-process)    │──► Groq / Gemini / NVIDIA
                └───────────────────────────────┬─────────────────────────────────────────┘
                                                │ DATABASE_URL (optional)
                                                ▼
                               Postgres (Neon free tier): traces, API keys, learned experience
```

## 1. What you need

| Item | Where | Notes |
|---|---|---|
| `GROQ_API_KEY` | console.groq.com/keys | Primary generator for every tier (fastest). Free tier: per model, 1,000 requests/day and 8,000 tokens/minute. |
| `GEMINI_API_KEY` | aistudio.google.com/apikey | Independent verifier (different model family) and fallback. |
| `NVIDIA_API_KEY` | build.nvidia.com | Failover capacity, vision, reasoning, Nemotron Safety Guard model. |
| `ADMIN_TOKEN` | any long random string | Required in production to create API keys (`POST /admin/keys`). |
| `PUBLIC_DEMO_KEY` *(optional)* | any string, e.g. `nr_demo_2026` | Turns on the "Try it now" box on the home page: visitors send a real request without an account. Rate-limited per IP and per day. |
| `DATABASE_URL` *(optional)* | neon.tech (free) | Without it the app uses SQLite on the container disk, which free hosts wipe on restart. |

The model IDs in `backend/config/models.yaml` were checked against the providers' live catalogues with free keys.
Catalogues change. If a model disappears, the quota manager fails over to the next model in that tier, and
`uv run python ../scripts/check_providers.py` shows which entries to update.

## 2. Environment variables

| Variable | Production value | Meaning |
|---|---|---|
| `NR_ENV` | `production` (image default) | Disables the well-known dev key `nr_dev_local`, and disables admin endpoints until `ADMIN_TOKEN` is set |
| `NR_MODELS_FILE` | `models.yaml` (image default) | Cloud profile. `models.hybrid.yaml` adds local Ollama tiers (needs `OLLAMA_BASE_URL`). |
| `NR_EMBEDDER` | `fastembed` (image default) | Local CPU embeddings (bge-small), baked into the image |
| `GROQ_API_KEY`, `GEMINI_API_KEY`, `NVIDIA_API_KEY` | your keys | Mark as secrets on the host |
| `ADMIN_TOKEN` | random string | `x-admin-token` header for `/admin/keys` |
| `PUBLIC_DEMO_KEY` | optional | Enables the no-account live demo on the home page |
| `DEMO_RPM_PER_IP`, `DEMO_DAILY_CAP`, `DEMO_MAX_TOKENS` | `8`, `300`, `1024` | Limits for the demo key |
| `DATABASE_URL` | `postgresql://…?sslmode=require` | Neon/Supabase URLs work as-is (SSL params are translated for asyncpg) |
| `NR_REDIS_URL` | empty by default | Optional Redis Pub/Sub for live event fan-out and per-key memory invalidation across replicas. It does not share provider quotas, rate limits, or answer-cache entries. |
| `CORS_ORIGINS` | `*` or your site | Only matters if another site calls the API from a browser |
| `PORT` | set by the host | Defaults to 7860 |

## 3. Option A: Hugging Face Spaces (recommended free host)

The free CPU tier has enough memory for the embedding model. The Space sleeps after a period of inactivity
and wakes on the next visit.

1. huggingface.co → **New Space** → SDK **Docker** → blank template → create (e.g. `you/neuroroute`).
2. Space → **Settings → Variables and secrets**: add `GROQ_API_KEY`, `GEMINI_API_KEY`, `NVIDIA_API_KEY`,
   `ADMIN_TOKEN` (secrets), and optionally `PUBLIC_DEMO_KEY` and `DATABASE_URL`.
3. Push the code, either way:
   - **From GitHub (once the repo exists):** add repository secret `HF_TOKEN` (a write token from
     huggingface.co/settings/tokens) and repository variable `HF_SPACE=you/neuroroute`, then run the
     **deploy-hf-space** workflow (Actions tab → Run workflow). It pushes a clean snapshot with the Space
     README from `deploy/huggingface/README.md`.
   - **By hand:** `git clone https://huggingface.co/spaces/you/neuroroute`, copy the project in, replace its
     `README.md` with `deploy/huggingface/README.md`, commit and push.
4. Add `NR_ADMIN_EMAIL` and `NR_ADMIN_PASSWORD` as Space secrets: that owner account is created as the admin on
   start, so nobody can claim the deployment by signing up first. (Without them, the first account created
   becomes the admin.) Sign in at `https://you-neuroroute.hf.space/login`; close sign-ups from the console's
   Admin page if nobody else should join.

## 4. Option B: Render

`render.yaml` is a Blueprint. render.com → **New → Blueprint** → pick the repo. Render generates `ADMIN_TOKEN`
and asks for the keys and `DATABASE_URL`. The health check is `/healthz`. The free instance has little memory.
If it runs out while loading the embedding model, use a larger instance or Hugging Face Spaces.

## 5. Option C: any Docker host (Railway, Fly.io, Cloud Run, a VPS)

```bash
docker build -t neuroroute .
docker run -p 7860:7860 --env-file .env -e NR_ENV=production neuroroute
```

Production-like stack locally (gateway + Postgres):

```bash
docker compose up --build          # → http://localhost:8000
```

`docker-compose.yml` forces the cloud profile inside the container. To use the hybrid profile with Ollama on
your machine, set `NR_MODELS_FILE_DOCKER=models.hybrid.yaml`. The container reaches the host's Ollama at
`host.docker.internal:11434`.

## 6. Database (Neon, free)

1. neon.tech → create a project → copy the connection string (`postgresql://…?sslmode=require&channel_binding=require`).
2. Set it as `DATABASE_URL`. Tables are created on first start.

It stores accounts and sessions, traces, API keys, and the **experience learned online**. Without a
database, a restart wipes everything the router learned since deploy.

## 7. After deploying

```bash
curl https://<host>/healthz                                   # providers, tiers, embedder, memory size
# API keys: sign in and create them under Console → API keys. Or, without an account:
curl -X POST https://<host>/admin/keys -H "x-admin-token: $ADMIN_TOKEN" \
     -H "content-type: application/json" -d '{"name": "team"}'   # → {"key": "nr_live_…"}
NR_API_KEY=nr_live_… uv run python scripts/demo.py https://<host>/v1   # 7 very different requests
```

Before a live demo:
- open the site a few minutes early so a sleeping Space wakes up;
- check **Console → Providers**: every tier should show "available".

## 8. Seeding the cloud router's memory (optional)

The experience memory shipped in `backend/artifacts/` was measured on the **local** Ollama ladder. It doesn't
transfer to Groq/NVIDIA/Gemini models. In the cloud the router starts from its heuristic prior and learns from
verified traffic. To start from measured outcomes instead, run the benchmark once against the cloud profile.
It uses about 1,000 free-tier calls, waits out rate limits, and takes roughly an hour:

```bash
cd backend
uv sync --extra ml
uv run python ../bench/run_bench.py --models models.yaml --embedder fastembed --primary-only
```

This writes `backend/artifacts/experience-cloud-fastembed_bge_small_en_v1_5.npz` (and `confidence-cloud.json` if
the learned combiner wins). The image copies them at build time.

## 9. Operational notes

- **Multi-replica state.** Set `NR_REDIS_URL` to share live dashboard events and invalidate stale per-key
  experience-memory snapshots across replicas. Provider quotas, circuit breakers, rate-limit counters, and
  answer-cache entries remain local to each process, so replicas can still exceed a provider-wide budget or
  return different cache results.
- **Public demo privacy.** Prompt previews (first 200 characters, PII-masked) appear on the Live and Traces
  pages for everyone using the demo key. Tell users not to paste anything sensitive.
- **Public demo abuse.** The per-IP limit trusts the proxy's `X-Forwarded-For`, which a determined client can
  spoof; the daily cap (`DEMO_DAILY_CAP`) is the hard bound on total demo traffic, so keep it below your free
  quotas. Demo feedback is recorded but never trains the router, and feedback is accepted only from the API key
  that made the request, so nobody can poison the experience memory with fake ratings.
- **Secrets.** `.env` is in `.gitignore` and `.dockerignore`. Provider keys live only in the host's secret store.
- **Free-tier limits change.** The quota manager reads Groq's live rate-limit headers and honours `Retry-After`.
  A model that is gone or out of quota trips its circuit breaker, and traffic moves to the next provider.

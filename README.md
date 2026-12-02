# NeuroRoute

[![CI](https://github.com/muditagrawal-alt/NeuroRoute/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/muditagrawal-alt/NeuroRoute/actions/workflows/ci.yml)

**An adaptive inference gateway that plans, executes, and checks a request-specific AI workflow.**

Most model routers choose a model before generation. NeuroRoute can also choose retrieval, tools, modality-aware models, verification, and a compute budget. It records each decision and escalates only when the expected quality gain justifies the remaining budget.

The hosted [web app](https://neuroroute-navy.vercel.app) and [API health endpoint](https://neuroroute-navy.vercel.app/healthz) are live. The hosted API currently has no provider credentials configured, so chat inference is not enabled there yet.

## What it does

- **Adaptive routing:** estimates request complexity and risk, then selects a tier and builds an execution plan.
- **Context and tools:** conditionally retrieves private documents, searches the web, or audits arithmetic.
- **Confidence and verification:** combines response checks with model signals and an optional verifier from a different provider family.
- **Budget-aware escalation:** tracks model calls, tokens, latency, and shadow cost; stops when confidence is sufficient or further work is not worth the cost.
- **OpenAI-compatible API:** supports chat completions, streaming, tool calls, and JSON response mode.
- **Operational console:** account sessions, API keys, traces, provider health, feedback, knowledge documents, and live request events.
- **Local or hosted models:** use Ollama locally or configure OpenAI-compatible cloud providers.

## Architecture

    Request
      → feature extraction, risk screening, and complexity estimate
      → plan a request-specific graph
      → retrieve, call tools, and run one or more model tiers
      → check confidence and verify when needed
      → escalate within budget or stop
      → return the answer and persist the decision trace

The planner generates the execution graph. Independent context nodes can run in parallel. Each request trace records the selected tier, tools, model calls, confidence signals, escalations, termination reason, latency, token counts, and estimated cost.

## Evaluation

The committed benchmark contains 110 held-out items across easy requests, knowledge questions, maths, reasoning, private-document retrieval, and risk cases. It uses automatic graders and two-fold cross-validation. The detailed local and cloud reports, datasets, and harness are in [bench/results](bench/results/README.md) and [bench/](bench/).

Selected local-profile results:

| Pipeline | Accuracy | Cost per correct answer | Median latency |
|---|---:|---:|---:|
| Fixed medium tier | 79% | $0.000216 | 1.0 s |
| Fixed maximum pipeline | 91% | $0.001963 | 19.8 s |
| NeuroRoute auto | 92% | $0.000380 | 2.0 s |
| NeuroRoute quality | 95% | $0.000722 | 10.0 s |

These are small, model-specific benchmark results, not service-level guarantees. The harness uses cached outputs so that routing policies are compared on the same model responses. Cost is a shadow estimate based on equivalent paid list prices. See the [full evaluation notes](bench/results/latest-local.md) and [cloud report](bench/results/latest-cloud.md), including limitations.

## Quick start

### Requirements

- Python 3.11 or newer
- uv
- Node.js 24 or newer
- Ollama and the models in backend/config/models.local.yaml for local inference

### Start the local gateway

    cp .env.example .env
    cd backend
    uv sync --group dev
    cd ../website
    npm ci
    npm run build
    cd ../backend
    uv run uvicorn app.main:app --reload --port 8000

Open http://localhost:8000. The example environment uses the local Ollama profile. Pull the configured Ollama models and keep Ollama running for local completions. The site and health endpoint can also run without model credentials.

For cloud inference, set the provider keys in .env and choose models.yaml or models.hybrid.yaml. Keep provider keys in an environment or secret manager; do not commit them.

### Send an OpenAI SDK request

    from openai import OpenAI

    client = OpenAI(
        base_url="http://localhost:8000/v1",
        api_key="nr_dev_local",
    )
    response = client.chat.completions.create(
        model="neuroroute/auto",
        messages=[{"role": "user", "content": "What is our refund window for annual plans?"}],
    )
    print(response.choices[0].message.content)
    print(response.model_extra["neuroroute"])

The well-known development key is available only outside production. Production requires a user API key or an authenticated console session.

## API surface

| Route | Purpose |
|---|---|
| POST /v1/chat/completions | OpenAI-compatible chat, streaming, tools, JSON mode, and routing trace metadata |
| GET /v1/models | Available NeuroRoute presets and tier aliases |
| POST /v1/route/plan | Inspect a plan without calling a model |
| POST /v1/shadow/replay | Estimate adaptive versus fixed-pipeline cost for a batch |
| GET /v1/traces and GET /v1/traces/{id} | Request and step-level decision traces, scoped to the caller |
| GET /v1/stats/summary and GET /v1/stats/timeseries | Cost, latency, confidence, tier mix, and escalation metrics |
| GET /v1/stats/stream | Server-sent events for live console updates |
| GET/POST /v1/knowledge | Admin-managed Markdown knowledge base and retrieval test endpoint |
| GET /v1/providers/health | Provider availability, quotas, and circuit state |
| POST /v1/feedback | Record request outcome feedback |
| GET /healthz | Liveness and deployment configuration summary |

See the built-in OpenAPI document at /docs for request and response schemas. Console accounts sign in at /login; the console is under /app.

## Configuration and security

- Production disables development API keys and closes signup by default.
- New production databases require NR_ADMIN_EMAIL and a strong NR_ADMIN_PASSWORD, or an existing active admin. Startup fails if neither is available.
- API keys are returned once and stored as hashes. Browser sessions use HTTP-only cookies.
- Bundled Acme Cloud knowledge documents are development fixtures; they are not indexed in production unless NR_LOAD_SAMPLE_DOCS=true. Configure DOCS_DIR for a tenant knowledge base and mount it on persistent storage.
- Production SQLite, rate limits, provider quotas, cache, and event state are single-process. Use persistent storage for SQLite and knowledge documents; use Postgres for durable shared records. Redis shares events and invalidates per-key memory snapshots, but does not share quotas or rate limits.
- Proxy headers are accepted only from local/private CIDRs by default. Set FORWARDED_ALLOW_IPS to the trusted proxy's addresses when needed; do not set it to * on a public interface.
- Prompt previews are recorded in traces after masking. Choose retention and access policies appropriate for the data handled by your deployment.
- Billing, SSO, team workspaces, and high-availability multi-region operation are not included.

## Development and CI

The GitHub Actions workflow runs Ruff, backend tests, the TypeScript/Vite production build, a Docker image build, and a production-mode container smoke test. Manually dispatch `ci` with a deployed HTTPS URL to check the public website and API routes. Dependabot checks Python, npm, Docker images, and GitHub Actions weekly; update pull requests use the same CI checks.

    cd backend
    uv run --group dev ruff check app tests ../bench ../scripts
    uv run --group dev pytest -q
    cd ../website
    npm ci
    npm run build
    cd ..
    docker build -t neuroroute:ci .

For benchmark reproduction, use the commands and quota notes in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and [bench/results/README.md](bench/results/README.md). Full cloud benchmarks can consume provider quotas.

## Deploy

The gateway and web console can run together from one Docker image. See the [deployment and operations guide](docs/DEPLOYMENT.md) for production configuration, persistent storage, health checks, and the current Vercel + OCI topology.

Current production URLs:

- Web app: https://neuroroute-navy.vercel.app
- API origin: https://141.148.177.181.nip.io

## Repository map

    backend/          FastAPI gateway, routing, providers, execution, persistence, and tests
    website/          React + TypeScript web app, sign-in, and console
    bench/            Dataset, benchmark harness, graders, and reports
    data/docs/        Fictional Acme Cloud documents used only as development fixtures
    scripts/          Demo client and provider catalogue checks
    docs/             Architecture, deployment, and implementation notes
    Dockerfile        Multi-stage image for the site and API
    .github/workflows Continuous integration and optional Hugging Face deployment

## License

No license is currently specified. Add one before granting third parties permission to reuse or redistribute this code.

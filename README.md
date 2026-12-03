<div align="center">

<h1>NeuroRoute</h1>

<p><strong>Self-optimizing adaptive AI inference gateway.</strong><br />
Dynamically compiles a custom model, retrieval, verification, and safety execution graph for every prompt—instead of forcing every request through one large model.</p>

<p>
  <a href="https://neuroroute-navy.vercel.app"><img src="https://img.shields.io/badge/Live_Console-neuroroute--navy.vercel.app-FF5A1F?style=for-the-badge" alt="Live Console" /></a>
  <a href="https://129.146.16.224.nip.io/docs"><img src="https://img.shields.io/badge/API_Gateway-Swagger_%2Fdocs-18181B?style=for-the-badge" alt="API Gateway Docs" /></a>
  <a href="https://neuroroute-navy.vercel.app/benchmarks"><img src="https://img.shields.io/badge/Cloud_Accuracy-96.0%25_(+14_pts)-16A34A?style=for-the-badge" alt="96% Cloud Accuracy" /></a>
  <a href="https://neuroroute-navy.vercel.app/benchmarks"><img src="https://img.shields.io/badge/Cost_vs_Large--Tier--76.8%25-2563EB?style=for-the-badge" alt="-76.8% Cost vs Fixed T2" /></a>
  <a href="#demo-video--live-walkthrough"><img src="https://img.shields.io/badge/Demo_Video-Subtitled_MP4-E11D48?style=for-the-badge" alt="Demo Video" /></a>
</p>

<p>
  <a href="https://neuroroute-navy.vercel.app"><strong>Try Live App →</strong></a> ·
  <a href="docs/media/neuroroute-demo.mp4"><strong>Watch Pitch Demo →</strong></a> ·
  <a href="https://neuroroute-navy.vercel.app/benchmarks"><strong>Benchmarks →</strong></a> ·
  <a href="https://neuroroute-navy.vercel.app/developers"><strong>SDK Quickstart →</strong></a> ·
  <a href="docs/TECHNICAL_DESIGN.md"><strong>Technical Design →</strong></a>
</p>

</div>

---

## About NeuroRoute

Most LLM gateways stop at static routing or fallbacks: every prompt either hits a single oversized frontier model (`Input → Large Model → Output`), or pays only to pick a single model tier with zero tool orchestration, verification, or stopping criteria.

**NeuroRoute** replaces static inference pipelines with a **6-stage adaptive execution planner and runtime** behind a drop-in OpenAI-compatible endpoint (`/v1/chat/completions`):

1. **Pre-flight Guard & Prompt Injection Defense** — Screens inputs with **RouteShield** (prompt-injection / cost-inflation defense) and high-risk domain classification, routing safety-sensitive queries through a dedicated guard tier (`G`) and mandatory cross-family verification.
2. **Online Complexity & Calibration Estimation** — Estimates per-tier success probability `P(correct | prompt, tier)` across tiers `T0`–`T3` by combining lexical/structural complexity features with tenant-isolated online experience memory (logistic regression + kNN + feedback bandit).
3. **Dynamic DAG Plan Synthesis** — Compiles a request-specific `ExecutionPlan` deciding generation tier (`T0` small, `T1` medium, `T2` large, `T3` high-reasoning, `V` vision), conditional Vector **RAG** threshold retrieval, conditional live **Web Search**, deterministic arithmetic audit (`arith_check`), self-consistency sampling, and whether cross-family verifier `J` should run.
4. **Provider-Diverse Execution & Failover Ladders** — Executes each node across **Groq**, **Google Gemini**, and **NVIDIA NIM** (or local **Ollama**) with live rate-limit tracking, circuit breakers, streaming SSE events, and zero-same-family bias between generators (`gpt-oss` / `qwen3.8` / `Nemotron`) and the verifier (`gemini-3.5-flash-lite` / `gemini-3-flash-preview`).
5. **Value-of-Computation (`VoC`) Confidence & Escalation** — Evaluates post-generation confidence and escalates (`T0 → T1 → T2`, or injects RAG/repair) **only when expected accuracy gain minus cost beats the threshold**: `(p_next - confidence) - λ · cost > 0`.
6. **Multi-Tenant Cost Protection & BYOK (`X-BYOK-*`)** — Gives hosted visitors and member accounts **5 free hosted API calls** before automatically surfacing a Bring Your Own Key (BYOK) card (`X-BYOK-Groq`, `X-BYOK-Gemini`, `X-BYOK-Nvidia`) verified server-side and persisted locally in browser `localStorage` without ever mutating host provider quotas.

### Live Production Deployments

| Surface | URL | Purpose |
| :--- | :--- | :--- |
| **Web Console & Sandbox** | https://neuroroute-navy.vercel.app | Landing sandbox (*Try now*, no signup needed), Playground, Compare, Traces, Knowledge RAG, Providers, API Keys, BYOK Settings |
| **Interactive Onboarding Tour** | https://neuroroute-navy.vercel.app/app | 13-step workspace-scoped interactive walkthrough (activates automatically for first-time authenticated workspace builders) |
| **OpenAI-Compatible API Gateway** | https://129.146.16.224.nip.io/v1 | FastAPI + uvicorn gateway on Oracle Cloud with TLS + Caddy reverse proxy |
| **Interactive Swagger Docs** | https://129.146.16.224.nip.io/docs | OpenAPI 3 specification and live request testing |

---

<p align="center">
  <img src="docs/media/hero.png" alt="NeuroRoute Live Production Console Landing Hero" width="100%" />
</p>

## Demo Video & Live Walkthrough

### Full Hackathon Pitch Demo (Screen-Recorded + Bottom-Center Movie Subtitles + Music)

> **[▶ Watch `docs/media/neuroroute-demo.mp4` (79.5 s · 7.7 MB · H.264 + AAC + Burned-in Subtitles)](docs/media/neuroroute-demo.mp4)**  
> *(Direct GitHub raw download/stream: [`neuroroute-demo.mp4`](https://raw.githubusercontent.com/muditagrawal-alt/NeuroRoute/main/docs/media/neuroroute-demo.mp4))*

The screen recording walks end-to-end across the live deployed production system at `https://neuroroute-navy.vercel.app`:
- **00:00 – 00:19** · Problem framing on Hero live demo + 6-stage `Shield → Estimate → Plan → Check → Decide → Learn` pipeline
- **00:19 – 00:37** · Unauthenticated *Try now* RAG execution → instant signup + workspace-scoped interactive tour (`/app`)
- **00:37 – 01:09** · Playground zero-cost `Plan only`, live DAG + arithmetic verification + feedback, side-by-side `Compare` (`eco` vs `auto` vs `always T2`), full step `Traces`, `Knowledge RAG`, and hitting the **5/5 free-call limit → BYOK Flash Card** unblocking the 6th request seamlessly
- **01:09 – 01:20** · Live cloud benchmark frontier and two-line OpenAI SDK drop-in quickstart

### Core Workflows in Motion

<table>
  <tr>
    <td width="50%" align="center">
      <strong>Dynamic Pathway Execution & Exact Arithmetic Check</strong><br /><br />
      <img src="docs/media/playground-demo.gif" alt="Playground Plan-Only to Live Pathway Execution GIF" width="100%" /><br />
      <sub>Preview exact execution DAGs at $0 with <code>Plan only</code>, stream live execution nodes, verify equations deterministically, and reinforce online routing via 👍 / 👎 feedback.</sub>
    </td>
    <td width="50%" align="center">
      <strong>5-Call Free Trial Guardrail & Instant BYOK Unlock</strong><br /><br />
      <img src="docs/media/byok-flash-demo.gif" alt="5-Call Free Limit to BYOK Flash Notification Unlock GIF" width="100%" /><br />
      <sub>Hosted accounts get 5 free calls. Hitting <code>5/5</code> flashes the BYOK card; paste a Groq, Gemini, or NVIDIA key, verify via <code>/v1/byok/verify</code>, and resume immediately over <code>X-BYOK-*</code>.</sub>
    </td>
  </tr>
</table>

---

## How NeuroRoute Compares

Rather than treating routing as a single softmax classifier, NeuroRoute orchestrates **when to retrieve, which model runs, whether to verify across model families, and when to stop**.

### Quantitative Benchmarks (`110` Held-Out Evaluation Tasks, 2-Fold CV)

Dataset mix (`bench/results/latest-cloud.md`): **20** Easy Chat · **20** MMLU · **25** GSM8K Maths · **15** ARC Reasoning · **20** Internal Knowledge RAG · **10** High-Risk Adversarial/Clinical/Policy Prompts. Every policy uses identical underlying model endpoints and cached outputs.

#### 1. Cloud Tiers Profile (`groq` + `gemini` + `nvidia` · `models.yaml`)

| Policy / Project Baseline | Accuracy | Cost / Correct | Total Spend (110 items) | Latency (p50) | Latency (p95) | Risk Compliance | Escalations | Model Calls / Req |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `fixed-T0` (Always Small · `gpt-oss-20b`) | 79.0% | `$0.000088` | `$0.00692` | 537.5 ms | 1434.2 ms | 0.0% | 0.0% | 1.00 |
| `fixed-T1` (Always Medium · `qwen3.8-27b`) | 90.0% | `$0.000353` | `$0.03179` | 424.0 ms | 1378.9 ms | 0.0% | 0.0% | 1.00 |
| `fixed-T2` (Single Large Model · `gpt-oss-120b`) | 82.0% | `$0.001529` | `$0.12534` | 542.5 ms | 1476.2 ms | 0.0% | 0.0% | 1.00 |
| `baseline-knn-router` *(Model-only router baseline)* | 87.0% | `$0.000249` | `$0.02165` | 557.5 ms | 1422.8 ms | 0.0% | 0.0% | 1.00 |
| `baseline-cascade` *(FrugalGPT-style sequential cascade)* | 88.0% | `$0.000268` | `$0.02357` | 2230.5 ms | 6910.6 ms | 0.0% | 21.0% | 2.44 |
| `nr-heuristic` *(NeuroRoute without learned priors)* | 91.0% | `$0.000515` | `$0.04690` | 824.5 ms | 6533.8 ms | **100.0%** | 1.0% | 1.50 |
| **`nr-eco`** *(NeuroRoute cost-optimized)* | **89.0%** | **`$0.000238`** | **`$0.02119`** | **549.0 ms** | 2402.2 ms | **100.0%** | 2.0% | 1.08 |
| **`nr-auto`** *(NeuroRoute default balance)* | **96.0%** | **`$0.000354`** | **`$0.03403`** | **1119.5 ms** | 4705.3 ms | **100.0%** | 2.0% | 2.03 |
| **`nr-quality`** *(NeuroRoute max reliability)* | **98.0%** | **`$0.000454`** | **`$0.04445`** | 2309.5 ms | 7734.3 ms | **100.0%** | 3.0% | 2.96 |
| *Theoretical Retrospective Oracle* | *100.0%* | *`$0.000109`* | — | — | — | — | — | — |

**Key Takeaways Verified in Production:**
- **`nr-auto` vs `fixed-T2` (Single Large Model):** **+14.0 percentage points higher accuracy** (`96.0%` vs `82.0%`), **-76.8% lower cost per correct answer** (`$0.000354` vs `$0.001529`), **-72.9% total spend**, and **100% risk-verification compliance vs 0%**.
- **Non-RAG Subset Isolation (`80` prompts excluding RAG):** Even without retrieval tasks, `nr-auto` achieves **98.75% accuracy** vs `fixed-T2`'s **96.25%** at **55.0% lower total spend** (`$0.03050` vs `$0.06771`).
- **`nr-auto` vs `baseline-cascade`:** **+8.0 pts higher accuracy** (`96.0%` vs `88.0%`) at **~2.0× faster median latency** (`1119.5 ms` vs `2230.5 ms`) and **100% vs 0% risk compliance**—because `nr-auto` routes hard prompts upfront and verifies selectively (`2.0%` escalations vs `21.0%`).
- **`nr-auto` vs `baseline-knn-router`:** **+9.0 pts higher accuracy** (`96.0%` vs `87.0%`) because kNN/classifier routers only pick an LLM tier and never gate RAG retrieval, exact arithmetic checks, or cross-family verification.
- **Self-Hosted Local Models (`models.local.yaml` via Ollama `qwen3.5:2b` / `qwen2.5:7b` / `qwen3.5:9b`):** On local weights, `nr-auto` vs `fixed-T2` achieves **92.0% vs 84.0% accuracy (+8.0 pts)**, **-75.9% lower cost/correct**, **-82.1% lower median latency (`1993.5 ms` vs `11161.5 ms`)**, and **100% risk compliance**.

### Technical Architecture Matrix vs Alternatives

| Capability | Fixed Single Model (`fixed-T2`) | Model-Only Routers *(kNN / RouteLLM-style)* | Naive Answer Cascades *(FrugalGPT-style)* | **NeuroRoute** |
| :--- | :---: | :---: | :---: | :---: |
| **Per-input complexity & tier selection (`T0`–`T3`)** | — | Single pass | Sequential trial-and-error | **Hybrid online estimator + heuristic priors + SLA constraints** |
| **Dynamic RAG & live Web Search gating** | Always on or always off | Never decides tools | Not integrated | **Similarity-threshold RAG + freshness Web gate** |
| **Multimodal vision routing (`V`)** | Manual model switch | Typically text-only | Rarely supported | **Automatic image payload detection → Vision tier `V`** |
| **Zero-cost exact arithmetic audit (`arith_check`)** | — | — | — | **Deterministic AST/equation check + targeted repair before LLM verify** |
| **Cross-family verifier (`J`) & Safety Guard (`G`)** | None | None | Self-verify or reward judge only | **Cross-provider verifier (`Gemini` vs `Groq`/`Nemotron`) + dedicated Guard `G`** |
| **Value-of-Computation (`VoC`) stopping rule** | None | None | Confidence threshold only | **Cost-aware stopping `(p_next - conf) - λ·cost ≤ 0`** |
| **Prompt-injection / cost-inflation defense (`RouteShield`)** | Vulnerable | Partial | Vulnerable | **Pre-flight structural sanitization against tier-forcing attacks** |
| **Per-tenant online learning (`👍`/`👎` feedback)** | Static | Offline retrain | Static | **Immediate per-user memory invalidation + incremental calibration** |
| **BYOK credit protection (`5` free calls → `X-BYOK-*`)** | Host key only | Host key only | Host key only | **Enforced 5-call limit + instant BYOK flash UI + isolated user quota headers** |
| **Zero-cost dry-run preview (`/v1/route/plan`)** | — | Rarely exposed | Impossible (must execute) | **Full `PlanNode` DAG & `P(correct)` preview at `$0.00`** |

---

## Visual Product Tour

<table>
  <tr>
    <td width="50%" align="center">
      <strong>6-Stage Pipeline & Stop Rule</strong><br />
      <img src="docs/media/architecture-pipeline.png" alt="NeuroRoute 6-stage pipeline and VoC Stop Rule" width="100%" />
    </td>
    <td width="50%" align="center">
      <strong>Try It Now (Zero-Signup Sandbox)</strong><br />
      <img src="docs/media/trylive-sandbox.png" alt="Landing Try Now RAG Sandbox" width="100%" />
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <strong>Workspace-Scoped Interactive Onboarding Tour</strong><br />
      <img src="docs/media/workspace-tour.png" alt="Workspace Spotlight Tour inside Console" width="100%" />
    </td>
    <td width="50%" align="center">
      <strong>Playground Pathway & Exact Arithmetic Graph</strong><br />
      <img src="docs/media/playground.png" alt="Playground Live Execution Pathway and P(correct) Bars" width="100%" />
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <strong>Side-by-Side Policy Compare (`eco` vs `auto` vs `always T2`)</strong><br />
      <img src="docs/media/compare.png" alt="Compare View across eco, auto, and always T2" width="100%" />
    </td>
    <td width="50%" align="center">
      <strong>Full Step Audit Drawer (`Traces`)</strong><br />
      <img src="docs/media/traces.png" alt="Trace Audit Drawer showing per-step latency and confidence" width="100%" />
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <strong>Knowledge RAG Similarity Inspector</strong><br />
      <img src="docs/media/knowledge-rag.png" alt="Knowledge RAG Search Threshold Diagnostic" width="100%" />
    </td>
    <td width="50%" align="center">
      <strong>5/5 Free Calls Reached → BYOK Flash Card</strong><br />
      <img src="docs/media/byok-flash.png" alt="BYOK Flash Notification Card in Console" width="100%" />
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <strong>Pareto Frontier Benchmarks Explorer</strong><br />
      <img src="docs/media/benchmarks.png" alt="NeuroRoute Pareto Frontier Cost vs Accuracy Plot" width="100%" />
    </td>
    <td width="50%" align="center">
      <strong>OpenAI-Compatible SDK Quickstart</strong><br />
      <img src="docs/media/developers-sdk.png" alt="NeuroRoute OpenAI SDK Quickstart" width="100%" />
    </td>
  </tr>
</table>

---

## Quickstart: Drop-In OpenAI SDK + BYOK

Point any OpenAI Python, Node.js, or HTTP client at `https://129.146.16.224.nip.io/v1` (or your self-hosted gateway) with a Console API key (`nr_live_...`), and pick a preset as `model`:

```python
from openai import OpenAI

client = OpenAI(
    base_url="https://129.146.16.224.nip.io/v1",
    api_key="nr_live_YOUR_CONSOLE_KEY",
    # Optional after 5 hosted trial calls: pass your own provider keys directly via headers
    # default_headers={"X-BYOK-Groq": "gsk_...", "X-BYOK-Gemini": "AIza..."},
)

resp = client.chat.completions.create(
    model="neuroroute/auto",  # also supports: neuroroute/eco, neuroroute/quality, neuroroute/tier/T0..T3
    messages=[{"role": "user", "content": "What is our refund window for annual plans?"}],
    extra_body={
        "neuroroute": {
            "quality_floor": 0.85,
            "max_latency_ms": 3000,
        }
    },
)

print(resp.choices[0].message.content)
print(resp.model_extra["neuroroute"])  # trace_id, complexity, initial_tier, final_tier, confidence, shadow_cost_usd
```

Response headers always report remaining hosted free calls (`x-neuroroute-free-limit`, `x-neuroroute-free-used`, `x-neuroroute-free-remaining`), trace ID (`x-neuroroute-trace-id`), and BYOK status (`x-neuroroute-byok`).

---

## API Surface

| Endpoint | Method | Purpose |
| :--- | :---: | :--- |
| `/v1/chat/completions` | `POST` | OpenAI-compatible chat completions returning `choices` + `neuroroute` decision metadata |
| `/v1/route/plan` | `POST` | Zero-cost dry-run returning `ExecutionPlan`, `PlanNode[]` DAG, `complexity`, `risk`, and `p_correct` |
| `/v1/models` | `GET` | Lists virtual models (`neuroroute/eco`, `neuroroute/auto`, `neuroroute/quality`, `neuroroute/tier/*`) |
| `/v1/byok/verify` | `POST` | Validates user-supplied Groq, Gemini, or NVIDIA keys without mutating host state |
| `/v1/traces` · `/v1/traces/{id}` | `GET` | Searchable request history and step-by-step latency/cost/verifier audit logs |
| `/v1/feedback` | `POST` | Records 👍/👎 human accuracy ratings for online estimator calibration |
| `/v1/knowledge` · `/v1/knowledge/search` | `GET`/`POST`/`DELETE` | Upload markdown docs into the vector index and inspect cosine similarity thresholds |
| `/v1/providers/health` | `GET` | Live tier failover ladders, RPM/RPD/TPM quotas, and circuit-breaker state |
| `/v1/stats/summary` · `/v1/stats/stream` | `GET` | Aggregate KPIs, timeseries telemetry, and real-time SSE node execution events |
| `/auth/signup` · `/auth/login` · `/v1/keys` | `POST`/`GET`/`DELETE` | Cookie-authenticated accounts and self-service `nr_live_` bearer keys |
| `/healthz` · `/docs` | `GET` | Service health/config readiness and Swagger OpenAPI UI |

---

## Self-Hosting Locally

### Backend (`FastAPI` + `uv`)

```bash
cd backend
uv sync --group dev --extra tools
cp ../.env.example ../.env  # set GROQ_API_KEY / GEMINI_API_KEY / NVIDIA_API_KEY or Ollama URL
uv run uvicorn app.main:app --reload --port 7860
```

### Frontend (`React 19` + `Vite 8` + `Tailwind v4`)

```bash
cd website
npm install
npm run dev
```

### Full-Stack Container (`Docker`)

```bash
docker compose up --build
```

Open `http://127.0.0.1:7860` (`http://127.0.0.1:5173` during `vite dev`).

---

## Repository Structure

```text
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI routers: chat, platform, accounts, admin, knowledge
│   │   ├── cache/          # Exact + semantic verified answer cache
│   │   ├── core/           # Auth, PBKDF2 passwords, 5-call tracker, config, services DI
│   │   ├── db/             # SQLAlchemy async SQLite/Postgres + Catalyst Data Store adapters
│   │   ├── execution/      # Orchestrator, VoC stopping/escalation, arithmetic verifier, RAG
│   │   ├── providers/      # Multi-provider pool, quota tracker, circuit breakers
│   │   └── routing/        # Feature extraction, complexity estimator, RouteShield, planner, memory
│   ├── config/models.yaml  # Groq / Gemini / NVIDIA NIM failover ladders (T0..T3, V, J, G)
│   └── tests/              # Comprehensive pytest suite covering routing, BYOK, security, and storage
├── bench/
│   ├── datasets/           # 110-item curated evaluation suite across 6 task slices
│   ├── results/            # Verified cloud & local benchmark reports (latest-cloud.md, latest-local.md)
│   └── run_bench.py        # Reproducible 2-fold CV benchmark & baseline harness
├── data/docs/              # Sample markdown documents indexed for live Knowledge RAG retrieval
├── docs/
│   ├── media/              # Screen-recorded subtitled MP4 pitch, loop GIFs, and product screenshots
│   ├── TECHNICAL_DESIGN.md # Detailed routing formulas, estimator calibration, and security model
│   └── DEPLOYMENT.md       # OCI, Vercel, Render, Hugging Face, and Catalyst deployment guides
└── website/                # React + TypeScript + Tailwind v4 marketing site & live workspace console
```

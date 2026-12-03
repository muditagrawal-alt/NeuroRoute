# NeuroRoute — Project Submission Overview

> **Adaptive AI Inference Gateway**: Dynamically compiles a per-request model, retrieval, verification, and safety pathway for every prompt—cutting cost per correct answer by **76.8%** while improving cloud benchmark accuracy by **+14.0 percentage points** over always calling a large model.

- **Live Console & Sandbox**: https://neuroroute-navy.vercel.app
- **Interactive Workspace & Guided Tour (`/app`)**: https://neuroroute-navy.vercel.app/app
- **Live OpenAI-Compatible API Gateway & Swagger Docs**: https://129.146.16.224.nip.io/docs
- **Live Benchmarks Explorer**: https://neuroroute-navy.vercel.app/benchmarks
- **Screen-Recorded Pitch Demo (Subtitles + Audio)**: [`docs/media/neuroroute-demo.mp4`](media/neuroroute-demo.mp4)

---

## 1. Problem Being Addressed

Modern AI systems typically rely on a static, fixed inference pipeline:

```text
Input  ──▶  Single Fixed Large Model  ──▶  Output
```

This creates a simultaneous **efficiency**, **reliability**, and **operational risk** bottleneck:
- **Over-provisioning trivial queries**: Simple rewrites, classifications, and formatting prompts consume frontier-tier latency and token spend (`$0.001529` per correct answer on `fixed-T2` vs `$0.000088` on `fixed-T0`).
- **Silent failures on hard or grounded tasks**: Even an expensive general-purpose model hits only `82.0%` overall accuracy across our 110-task benchmark (`25%` on internal-knowledge RAG tasks and `0.0%` high-risk verification compliance) when invoked without retrieval gating, arithmetic validation, or cross-family verification.
- **Limitations of existing model-only routers & naive cascades**: Embedding/kNN routers (`baseline-knn-router`, `87.0%` accuracy) stop after selecting a single model tier—they cannot decide whether RAG or web search is needed, check calculations deterministically, or escalate uncertain outputs. Sequential cascades (`baseline-cascade`, `88.0%` accuracy) waste time (`2230.5 ms` p50, `21.0%` escalations) retrying small models before running large ones, still achieving `0.0%` high-risk compliance.

---

## 2. Target Users & Stakeholders

| Stakeholder | Need Addressed by NeuroRoute |
| :--- | :--- |
| **AI Application Developers** | Drop-in OpenAI Python/Node/HTTP SDK compatibility (`base_url` + `api_key`) with tunable policy presets (`neuroroute/eco`, `neuroroute/auto`, `neuroroute/quality`), dry-run DAG inspection, and SLA constraints (`quality_floor`, `max_latency_ms`, `max_cost_usd`). |
| **Platform, Infrastructure & FinOps Teams** | Multi-provider failover (`Groq`, `Google Gemini`, `NVIDIA NIM`, local `Ollama`), live RPM/RPD/TPM quota tracking, circuit breakers, verified semantic answer caching, and multi-tenant hosted trial caps (`5` free calls → BYOK). |
| **Trust, Safety & Compliance Reviewers** | Dedicated Guard tier (`G`), prompt-injection stripping (`RouteShield`), mandatory cross-family verification (`J`) on high-risk inputs (`100%` compliance), and per-step auditable execution traces (`/v1/traces`). |
| **First-Time Builders & Evaluators** | Zero-signup landing sandbox (*Try it now*), automatic 13-step in-app workspace walkthrough (`/app`), side-by-side policy benchmarking (`Compare`), and live interactive Pareto reports (`/benchmarks`). |

---

## 3. Proposed Solution

NeuroRoute replaces fixed single-model inference with a **6-stage adaptive inference planner and execution engine**:

```mermaid
flowchart TD
    In["Client Input (/v1/chat/completions or /v1/route/plan)"] --> Quota{"5 Hosted Calls Left or X-BYOK-*?"}
    Quota -- "5/5 Used, No BYOK" --> BYOK["HTTP 402 + BYOK Flash Card"]
    Quota -- "Authorized" --> Shield["1. RouteShield Sanitization & Risk Guard (G)"]
    Shield --> Est["2. Complexity & Online Memory Estimator -> P(correct | T0..T3)"]
    Est --> DAG["3. Dynamic ExecutionPlan DAG"]
    DAG --> Cache{"Verified Semantic Cache Hit?"}
    Cache -- "Hit" --> Out["Return Answer + Trace"]
    Cache -- "Miss" --> Tools{"RAG or Web Search Needed?"}
    Tools -- "RAG >= threshold" --> RAG["Retrieve Passages"]
    Tools -- "Freshness" --> Web["Live Web Search"]
    Tools -- "Direct" --> Exec["4. Execute Tier via Failover Pool (T0..T3 / V)"]
    RAG --> Exec
    Web --> Exec
    Exec --> Check["5. AST Arithmetic Check + Cross-Family Verifier J"]
    Check --> VoC{"6. VoC Confidence Check: conf >= threshold?"}
    VoC -- "Yes or Not Worth Cost" --> Mem["Record Trace & Update Memory"]
    VoC -- "Escalate: (p_next - conf) - lambda * cost > 0" --> Esc["Upgrade Tier / Add RAG / Repair"]
    Esc --> Exec
    Mem --> Out
```

Instead of only selecting a model, NeuroRoute dynamically decides **which model runs**, **whether internal RAG or live Web Search is needed**, **whether vision processing (`V`) is required**, **whether free deterministic arithmetic audit applies**, **whether a cross-family verifier (`J`) or safety guard (`G`) should execute**, **how much latency/cost budget remains**, and **when to stop reasoning**.

---

## 4. Key Features

- **7 Specialized Computational Roles**: Orchestrates `T0` (fast/small), `T1` (medium), `T2` (large), `T3` (high-effort reasoning), `V` (multimodal vision), `J` (cross-family Gemini verifier), and `G` (NVIDIA Nemotron safety guard) defined in [`backend/config/models.yaml`](../backend/config/models.yaml).
- **Dynamic Conditional Tool & Retrieval Gating**: Triggers local Vector RAG only when passage similarity clears relevance thresholds (`backend/app/execution/tools/retrieve.py`), gates live DuckDuckGo web search for time-sensitive queries (`web_search.py`), and checks step-by-step math equations at zero token cost (`arithmetic.py`).
- **Pre-Flight Injection Defense (`RouteShield`)**: Removes manipulative complexity triggers before routing estimation (`backend/app/routing/shield.py`) while preserving the unmodified user prompt for model execution.
- **Value-of-Computation Stopping & Escalation**: Escalates selectively (`2.0%` escalation rate on `nr-auto` vs `21.0%` on naive cascade) using calibrated marginal utility `(p_next - confidence) - λ · cost > 0`.
- **Hosted Quota Guardrail & Client-Side BYOK (`X-BYOK-*`)**: Caps hosted free usage at `5` API calls per visitor/account (`FreeCallTracker`), flashes a Bring Your Own Key verification dialog (`POST /v1/byok/verify`), stores user keys locally in browser `localStorage`, and forwards `X-BYOK-Groq`, `X-BYOK-Gemini`, and `X-BYOK-Nvidia` headers cleanly without touching host quotas.
- **Full-Stack Control Plane & Workspace Onboarding**: Interactive **Playground** (`Plan only` `$0` DAG preview + live node stream), **Compare** (side-by-side policy benchmarking), **Traces** (full step audit drawer + CSV export), **Knowledge** (RAG threshold simulator & doc uploader), **Providers** (failover ladders & circuit breakers), and a **13-step spotlight tour** scoped inside `/app`.

---

## 5. Technical Implementation

| Layer | Modules & Responsibilities |
| :--- | :--- |
| **API Gateway (`backend/app/api/`)** | OpenAI-compatible `/v1/chat/completions`, dry-run `/v1/route/plan`, `/v1/byok/verify`, `/v1/traces`, `/v1/feedback`, `/v1/knowledge*`, `/v1/providers/health`, `/v1/stats/stream` SSE, cookie auth & `nr_live_` keys. |
| **Routing & Intelligence (`backend/app/routing/`)** | `features.py` (lexical/structural cues), `shield.py` (attack sanitization), `risk.py` (domain/safety triggers), `estimator.py` + `memory.py` (tenant-isolated logistic regression + kNN + feedback bandit), `policy.py` (`eco`/`auto`/`quality`), and `planner.py` (`ExecutionPlan` / `PlanNode[]` DAG synthesis). |
| **Execution Engine (`backend/app/execution/`)** | `orchestrator.py` (parallel/sequential DAG execution, SSE broadcast, trace persistence), `confidence.py` (heuristic + verifier confidence calibration), `escalation.py` (VoC stopping & repair loops), plus `tools/retrieve.py`, `tools/web_search.py`, and `tools/arithmetic.py`. |
| **Provider Mesh & Caching (`backend/app/providers/`, `cache/`)** | `registry.py` (YAML tier ladders), `quota.py` (RPM/RPD/TPM + circuit breakers), `pool.py` (BYOK isolation via `_ACTIVE_BYOK` contextvar), `pricing.py` (shadow cost tracking), and `semantic_cache.py` (exact + cosine-similarity verified response cache). |
| **Security & Persistence (`backend/app/core/`, `db/`)** | `auth.py` & `passwords.py` (PBKDF2 hashes, session cookies, API key hashing), `ratelimit.py` (`DemoLimiter` & `FreeCallTracker` with safe ID reuse resets), SQLAlchemy async ORM (SQLite / PostgreSQL) + Zoho Catalyst CloudScale Data Store adapter. |
| **Web Console (`website/src/`)** | React SPA with role-aware routes, live WebGL hero canvas, Spotlight walkthrough (`Tour.tsx`), real-time SSE `PathwayGraph`, Recharts/SVG Pareto benchmark plots, and `⌘K` command palette. |

---

## 6. Technologies & Frameworks Used

- **Backend**: Python (`>=3.11`, containerized on `3.12`), FastAPI (`>=0.115`), Uvicorn (`>=0.30` with `uvloop`), Pydantic v2 (`>=2.7`) & `pydantic-settings`, `openai` SDK (`>=1.40`), `httpx`, SQLAlchemy (`>=2.0`, `aiosqlite`, `asyncpg`), Redis (`>=5.0`), `ddgs`, `numpy`, optional ML stack (`fastembed`, `scikit-learn`, `lightgbm`, `joblib`), `uv`, Ruff, Pytest (`189` automated tests).
- **Frontend**: React `19` (`^19.3.1`), TypeScript (`^7.0.2`), Vite `8` (`^8.3.8`), Tailwind CSS v4 (`@tailwindcss/vite`), React Router (`^8.5.1`), Radix UI primitives, Motion, GSAP, Lenis, Recharts, `cmdk`, Phosphor Icons, Sonner.
- **Model Providers & Inference**: Groq (`openai/gpt-oss-20b`, `qwen/qwen3.8-27b`, `openai/gpt-oss-120b`), Google Gemini (`gemini-3.5-flash-lite`, `gemini-3-flash-preview`), NVIDIA NIM (`nvidia/nemotron-3.5-bolt-e4b`, `nvidia/nemotron-3.5-super-vl-120b-a12b`, `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning`, `nvidia/llama-3.1-nemotron-safety-guard-8b-v3`), and local Ollama (`qwen3.5:2b`, `qwen2.5:7b-instruct`, `qwen3.5:9b`, `gemma4:12b`).
- **Infrastructure & Deployment**: Vercel (frontend SPA hosting), Oracle Cloud Infrastructure (Docker multi-stage container + Caddy TLS reverse proxy + firewall security rules), SQLite / PostgreSQL / Catalyst Data Store.

---

## 7. Working Demonstration

- **Live Deployed App**: Visit https://neuroroute-navy.vercel.app to test the *Try it now* RAG/math sandbox without signup, or create an account to walk through the guided tour inside `/app`.
- **Screen-Recorded Pitch Video**:
  - Full-length inline preview across all 7 subtitled scenes:
    [![NeuroRoute Full Screen-Recorded Pitch Demo](media/demo-preview.gif)](media/neuroroute-demo.mp4)
  - Full `79.5s` `1280×720` H.264 MP4 with AAC stock music & burned-in subtitles: [`docs/media/neuroroute-demo.mp4`](media/neuroroute-demo.mp4)
  <video src="media/neuroroute-demo.mp4" controls preload="metadata" width="100%" poster="media/hero.png"></video>
- **GIFs & Screenshots**:
  - Live DAG & arithmetic check: [`docs/media/playground-demo.gif`](media/playground-demo.gif)
  - 5-call limit → BYOK instant unlock: [`docs/media/byok-flash-demo.gif`](media/byok-flash-demo.gif)
  - Visual tour across all views: [`docs/media/hero.png`](media/hero.png), [`docs/media/playground.png`](media/playground.png), [`docs/media/compare.png`](media/compare.png), [`docs/media/traces.png`](media/traces.png), [`docs/media/knowledge-rag.png`](media/knowledge-rag.png), [`docs/media/byok-flash.png`](media/byok-flash.png), [`docs/media/benchmarks.png`](media/benchmarks.png).

---

## 8. Potential Impact, Use Cases & Practical Value

### Measured Quantitative Impact (`110` Held-Out Tasks, 2-Fold CV)
- **Cloud Profile (`models.yaml`)**: Default `nr-auto` achieves **96.0% accuracy** vs **82.0%** for `fixed-T2` (**+14.0 pts**), reduces cost per correct answer by **76.8%** (`$0.000354` vs `$0.001529`), cuts total spend by **72.9%** (`$0.03403` vs `$0.12534`), achieves **100% risk-verification compliance** (vs **0%**), and runs **~2.0× faster** at median latency than a naive cascade (`1119.5 ms` vs `2230.5 ms`). `nr-quality` reaches **98.0% accuracy** while still cutting cost/correct by **70.3%**.
- **Non-RAG Isolation (`80` prompts)**: Even without retrieval tasks, `nr-auto` reaches **98.75%** vs `fixed-T2`'s **96.25%** at **55.0% lower total spend** (`$0.03050` vs `$0.06771`).
- **Self-Hosted Local Profile (`models.local.yaml`, Ollama)**: `nr-auto` delivers **92.0% vs 84.0% accuracy (+8.0 pts)** while reducing cost per correct answer by **75.9%** and median latency by **82.1%** (`1993.5 ms` vs `11161.5 ms`).

### Real-World Use Cases
1. **SaaS AI Products & Copilot APIs**: Drop into existing OpenAI SDK integrations to slash LLM COGS on high-volume formatting/routing calls while upgrading reasoning & math accuracy automatically.
2. **Enterprise Internal Knowledge & Support Portals**: Conditional RAG lookup keeps internal policy answers grounded (`refund-policy.md`, `sla.md`, `oncall-runbook.md`) without paying embedding/retrieval overhead on unrelated requests.
3. **Regulated / High-Stakes Clinical, Financial & Legal Triage**: Enforces safety guard checks (`G`), cross-provider verification (`J`), deterministic arithmetic validation, and step-level audit traces (`Traces`) with 100% measured compliance on risk slices.
4. **Multi-Provider Resilience & Developer Trial SaaS**: Eliminates single-provider outages via ordered failover ladders and protects host API billing via enforced 5-call trials and instant client-side BYOK escalation.

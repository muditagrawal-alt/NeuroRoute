<div align="center">

<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/media/brand-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="docs/media/brand-light.png" />
    <img src="docs/media/brand-dark.png" alt="NeuroRoute" height="50" />
  </picture>
</p>

<h3>Adaptive AI inference with pathways you can verify</h3>

<p>
  Send simple rewrites to fast small models while hard maths, internal docs, vision, and high-risk prompts<br />
  trigger RAG, exact arithmetic checks, cross-family verification, and confidence-based escalation.
</p>

<p>
  <a href="https://neuroroute-navy.vercel.app"><img src="https://img.shields.io/badge/▲%20live%20demo-neuroroute--navy.vercel.app-2563EB?style=flat" alt="Live Demo" /></a>
  <a href="https://129.146.16.224.nip.io/docs"><img src="https://img.shields.io/badge/API%20docs-Swagger%20%2Fdocs-18181B?style=flat" alt="API Docs" /></a>
  <a href="#technical-implementation--architecture-flowchart"><img src="https://img.shields.io/badge/tests-189%20passing-16A34A?style=flat" alt="189 Tests Passing" /></a>
  <a href="#proposed-solution--key-features"><img src="https://img.shields.io/badge/free%20trial-5%20calls%20%2B%20BYOK-E8551F?style=flat" alt="5 Calls + BYOK" /></a>
  <br />
  <img src="https://img.shields.io/badge/python-3.11%2B-3776AB?style=flat&logo=python&logoColor=white" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/react-19-20232A?style=flat&logo=react&logoColor=61DAFB" alt="React 19" />
  <a href="#how-neuroroute-compares"><img src="https://img.shields.io/badge/Cloud%20Accuracy-96.0%25%20(%2B14%20pts)-18181B?style=flat" alt="96% Cloud Accuracy" /></a>
  <a href="#how-neuroroute-compares"><img src="https://img.shields.io/badge/Cost%20vs%20T2--76.8%25-18181B?style=flat" alt="-76.8% Cost vs T2" /></a>
  <img src="https://img.shields.io/badge/runs%20on-free%20tiers-16A34A?style=flat" alt="Runs on Free Tiers" />
</p>

<p>
  <a href="https://neuroroute-navy.vercel.app">Try it live</a> ·
  <a href="https://github.com/muditagrawal-alt/NeuroRoute/blob/main/docs/media/neuroroute-demo.mp4">Watch the demo</a> ·
  <a href="#proposed-solution--key-features">Features</a> ·
  <a href="#how-neuroroute-compares">Benchmarks</a> ·
  <a href="#technical-implementation--architecture-flowchart">Architecture</a> ·
  <a href="#quickstart-drop-in-openai-sdk--byok">Get started</a> ·
  <a href="#self-hosting-locally">Deploy</a> ·
  <a href="docs/SUBMISSION.md">Submission</a>
</p>

<br />

<p>
  <a href="https://github.com/muditagrawal-alt/NeuroRoute/blob/main/docs/media/neuroroute-demo.mp4">
    <img src="docs/media/demo-poster.png" alt="Watch the 1½-minute NeuroRoute demo" width="880" />
  </a>
</p>

<p>
  Every pathway is dynamically planned, audited step by step, and stopped only when extra compute pays off.
</p>

</div>

---

## About NeuroRoute

> **Live App:** https://neuroroute-navy.vercel.app · **Live API & Swagger Docs:** https://129.146.16.224.nip.io/docs · **Submission Overview:** [`docs/SUBMISSION.md`](docs/SUBMISSION.md)

Most LLM gateways stop at static routing or fallbacks: every prompt either hits a single oversized frontier model (`Input → Large Model → Output`), or pays only to pick a single model tier with zero tool orchestration, verification, or stopping criteria.

**NeuroRoute** replaces static single-model routing with a **6-stage adaptive inference planner and runtime** behind a drop-in OpenAI-compatible gateway (`/v1/chat/completions`), compiling a custom computational graph of models, retrieval, deterministic checks, verification, and escalation for every prompt.

### Problem Being Addressed
- **Static pipeline waste (`Input → Fixed Large Model → Output`)**: Trivial classification or rewrite prompts pay large-model latency and token spend (`$0.001529` per correct answer on `fixed-T2` vs `$0.000088` on `fixed-T0`).
- **Unverified failures on hard & grounded queries**: Calling even a large general-purpose model blindly hits only `82.0%` overall accuracy across our 110-task benchmark (`25%` on internal-knowledge RAG and `0.0%` high-risk verification compliance).
- **Gaps in model-only routers & naive cascades**: Embedding/kNN routers (`baseline-knn-router`, `87.0%`) stop after picking one tier without RAG gating, arithmetic validation, or confidence escalation; sequential cascades (`baseline-cascade`, `88.0%`) waste `2230.5 ms` p50 (`21.0%` escalations) before catching uncertainty and still fail risk checks (`0.0%`).

### Target Users & Stakeholders
- **AI Application Developers & Engineering Teams**: Need one-line OpenAI SDK adoption with policy presets (`neuroroute/eco`, `neuroroute/auto`, `neuroroute/quality`), cost/latency SLAs (`quality_floor`, `max_latency_ms`, `max_cost_usd`), and `$0` dry-run DAG inspection.
- **Platform, Infrastructure & FinOps Teams**: Need automated failover ladders across **Groq**, **Google Gemini**, **NVIDIA NIM**, and **Ollama**, live RPM/RPD/TPM quota tracking, semantic answer caching, and hosted credit protection (`5` free calls → BYOK).
- **Trust, Safety & Compliance Reviewers**: Require prompt-injection resistance (**RouteShield**), dedicated Safety Guard (`G`) + cross-family verifier (`J`), `100%` risk compliance, and per-step auditable logs (`/v1/traces`).
- **First-Time Builders & Evaluators**: Benefit from zero-signup sandbox testing (*Try it now*), a workspace-scoped **13-step interactive onboarding tour** (`/app`), and side-by-side policy benchmarking (`Compare`).

### Proposed Solution & Key Features

NeuroRoute dynamically synthesizes and executes an adaptive pathway for every input across **7 specialized model roles** (`T0`, `T1`, `T2`, `T3`, `V`, `J`, `G` in [`backend/config/models.yaml`](backend/config/models.yaml)) and deterministic tools:

1. **Pre-Flight Guard & Prompt Injection Defense (`RouteShield`)** — Strips tier-forcing prompt attacks (`backend/app/routing/shield.py`) before complexity estimation and enforces Safety Guard (`G`) + mandatory cross-family verification on high-risk inputs (`risk.py`).
2. **Hybrid Complexity & Online Experience Estimator** — Predicts `P(correct | prompt, tier)` for `T0`–`T3` using structural/lexical features (`features.py`) blended with tenant-isolated online memory (`memory.py`: logistic regression, kNN, and feedback bandit).
3. **Dynamic DAG Plan Synthesis (`ExecutionPlan`)** — Compiles a request-specific `PlanNode[]` graph (`planner.py`) gating Vector **RAG** threshold retrieval (`retrieve.py`), conditional DuckDuckGo **Web Search** (`web_search.py`), Vision routing (`V`), deterministic arithmetic audit (`arithmetic.py`), self-consistency sampling, and verifier `J`.
4. **Provider-Diverse Execution & Failover Ladders** — Executes nodes across **Groq**, **Google Gemini**, and **NVIDIA NIM** (or local **Ollama**) with live quota management, circuit breakers, real-time SSE node streaming, and cross-family separation between generators and verifier (`Gemini`).
5. **Value-of-Computation (`VoC`) Confidence & Escalation** — Stops immediately when `confidence ≥ threshold` or `(p_next - confidence) - λ · cost ≤ 0`, escalating (`T0 → T1 → T2`, RAG, or repair) only when marginal accuracy justifies cost (`2.0%` escalation rate on `nr-auto`).
6. **Multi-Tenant Credit Protection & BYOK (`X-BYOK-*`)** — Enforces **5 free hosted API calls** per visitor/account (`FreeCallTracker`) before automatically flashing a Bring Your Own Key dialog (`POST /v1/byok/verify`), storing keys strictly in browser `localStorage` and forwarding `X-BYOK-Groq`, `X-BYOK-Gemini`, or `X-BYOK-Nvidia` headers with zero host-quota impact.

### Technical Implementation & Architecture Flowchart

```mermaid
flowchart TD
    Req["Client Request (/v1/chat/completions or /v1/route/plan)"] --> Quota{"Hosted Free Quota (5 Calls) or BYOK?"}
    Quota -- "5/5 Used and No X-BYOK-*" --> Flash["HTTP 402 + BYOK Flash Card (Groq / Gemini / NVIDIA)"]
    Quota -- "Allowed or X-BYOK-*" --> Shield["1. RouteShield Sanitization & Risk Guard (G)"]

    Shield --> Est["2. Complexity Estimator & Online Memory -> P(correct | T0..T3)"]
    Est --> Plan["3. Dynamic ExecutionPlan DAG Synthesizer"]

    Plan --> Cache{"Verified Semantic Cache Hit?"}
    Cache -- "Exact / High-Similarity Hit" --> Reply["Return Answer + Trace + X-NeuroRoute Headers"]
    Cache -- "Cache Miss" --> Tools{"Conditional Retrieval / Tools?"}

    Tools -- "Vector RAG >= threshold" --> RAG["Retrieve Passages (Knowledge Store)"]
    Tools -- "Freshness Needed" --> Web["Live Web Search (DuckDuckGo)"]
    Tools -- "No External Context" --> Pool["4. Provider Failover Pool (Groq / Gemini / NVIDIA / Ollama)"]

    RAG --> Pool
    Web --> Pool

    Pool --> Gen["Generate Tier: T0 Small | T1 Medium | T2 Large | T3 Reasoning | V Vision"]
    Gen --> Math{"Math Working Present?"}
    Math -- "Yes" --> AST["Zero-Cost AST Arithmetic Check & Repair"]
    Math -- "No" --> JudgeGate{"Run Cross-Family Verifier (J)?"}
    AST --> JudgeGate

    JudgeGate -- "High-Risk or Plan Verifier" --> Judge["5. Cross-Family Verifier J (Gemini)"]
    JudgeGate -- "Skip Verifier" --> VoC{"6. Value-of-Computation Confidence Check"}
    Judge --> VoC

    VoC -- "confidence >= threshold" --> Learn["Persist Trace & Update Online Memory"]
    VoC -- "Escalate: (p_next - conf) - lambda * cost > 0" --> Up["Escalate Tier / Inject RAG / Repair"]
    Up --> Pool
    VoC -- "Not Worth Escalating" --> Learn
    Learn --> Reply
```

### Technology Stack & Frameworks Used

| Layer | Technologies & Frameworks Used |
| :--- | :--- |
| **Backend & Gateway Runtime** | Python `3.12` (`>=3.11`), **FastAPI**, **Uvicorn** (`uvloop`), **Pydantic v2**, `httpx`, OpenAI Python SDK (`>=1.40`), `uv` |
| **Routing, ML & Tools** | NumPy, **FastEmbed** (`BAAI/bge-small-en-v1.5`) / hashing embeddings, scikit-learn, LightGBM, `ddgs` Web Search, deterministic AST arithmetic checker, SSE streaming |
| **Persistence & Caching** | Async **SQLAlchemy 2** (`aiosqlite` SQLite / `asyncpg` PostgreSQL), Zoho Catalyst CloudScale Data Store adapter, Redis support, exact + semantic vector cache |
| **Frontend Console & UI** | **React 19**, **TypeScript**, **Vite 8**, **Tailwind CSS v4**, React Router, **Radix UI**, Motion, GSAP, Lenis, Recharts, `cmdk`, Phosphor Icons, Sonner |
| **AI Providers & Hosting** | **Groq**, **Google Gemini**, **NVIDIA NIM**, local **Ollama** · Deployed via **Vercel** (frontend) + **Oracle Cloud Infrastructure** (Docker + Caddy TLS reverse proxy) · Quality gates: **Ruff** + **Pytest** (`189` tests) + `tsc` |

### Live Production Deployments

| Surface | URL | Purpose |
| :--- | :--- | :--- |
| **Web Console & Sandbox** | https://neuroroute-navy.vercel.app | Landing sandbox (*Try now*, no signup needed), Playground, Compare, Traces, Knowledge RAG, Providers, API Keys, BYOK Settings |
| **Interactive Onboarding Tour** | https://neuroroute-navy.vercel.app/app | 13-step workspace-scoped interactive walkthrough (activates automatically for first-time authenticated workspace builders) |
| **OpenAI-Compatible API Gateway** | https://129.146.16.224.nip.io/v1 | FastAPI + uvicorn gateway on Oracle Cloud with TLS + Caddy reverse proxy |
| **Interactive Swagger Docs** | https://129.146.16.224.nip.io/docs | OpenAPI 3 specification and live request testing |

---

## Working Demonstration & Video Walkthrough

### Full Hackathon Pitch Demo (Screen-Recorded + Bottom-Center Movie Subtitles + Music)

<p align="center">
  <a href="docs/media/neuroroute-demo.mp4">
    <img src="docs/media/demo-preview.gif" alt="NeuroRoute Full Screen-Recorded Demo Walkthrough with Subtitles" width="100%" />
  </a>
</p>

<video src="docs/media/neuroroute-demo.mp4" controls preload="metadata" width="100%" poster="docs/media/hero.png">
  Your Markdown viewer does not render inline HTML5 video — click the animated preview above or download <a href="docs/media/neuroroute-demo.mp4">docs/media/neuroroute-demo.mp4</a> to watch the full 79.5s 720p pitch with stock background music and burned-in subtitles.
</video>

> **Full Video (`79.5 s` · `1280×720` · `24 fps` H.264 + AAC Stock Music + Burned-in Subtitles):** [`docs/media/neuroroute-demo.mp4`](docs/media/neuroroute-demo.mp4) · [Direct Raw Download](https://raw.githubusercontent.com/muditagrawal-alt/NeuroRoute/main/docs/media/neuroroute-demo.mp4) *(Note: on GitHub, the full animated walkthrough plays above automatically; click to open or download the MP4 with audio.)*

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

### Potential Impact, Use Cases & Practical Value

- **Dramatic AI Infrastructure Cost & Latency Savings**: Production SaaS products typically spend 3–10× too much sending routine queries to frontier models; `nr-auto` slashes cost per correct answer by **76.8%** in the cloud and reduces median latency by **82.1%** (`1993.5 ms` vs `11161.5 ms`) on local self-hosted models.
- **Enterprise Knowledge & Support Portals**: Automatically retrieves internal markdown policy chunks (`refund-policy.md`, `sla.md`, `oncall-runbook.md`) only when relevance thresholds pass—preventing hallucinations while skipping RAG latency on unrelated prompts.
- **Financial, Quantitative & EdTech Copilots**: Re-computes multi-step equations deterministically at **$0.00 cost** before calling `J`, yielding `100%` GSM8K slice accuracy (`bench/results/latest-cloud.md`).
- **Safety-Critical & Regulated AI Gateways**: Enforces Guard (`G`), cross-provider verification (`J`), prompt-injection stripping, and full trace audit logs—achieving **100%** high-risk compliance vs **0%** on single-model and baseline router pipelines.
- **Self-Sustaining Developer Trials**: Protects operator API budgets with an enforced **5-call hosted cap** and instant client-side BYOK handoff (`X-BYOK-*`), letting teams trial NeuroRoute live without risk of host-credit depletion.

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
      <strong>Landing Hero & Live Graph Preview</strong><br />
      <img src="docs/media/hero.png" alt="NeuroRoute Landing Hero and Live Router Preview" width="100%" />
    </td>
    <td width="50%" align="center">
      <strong>6-Stage Pipeline & Stop Rule</strong><br />
      <img src="docs/media/architecture-pipeline.png" alt="NeuroRoute 6-stage pipeline and VoC Stop Rule" width="100%" />
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <strong>Try It Now (Zero-Signup Sandbox)</strong><br />
      <img src="docs/media/trylive-sandbox.png" alt="Landing Try Now RAG Sandbox" width="100%" />
    </td>
    <td width="50%" align="center">
      <strong>Workspace-Scoped Interactive Onboarding Tour</strong><br />
      <img src="docs/media/workspace-tour.png" alt="Workspace Spotlight Tour inside Console" width="100%" />
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <strong>Playground Pathway & Exact Arithmetic Graph</strong><br />
      <img src="docs/media/playground.png" alt="Playground Live Execution Pathway and P(correct) Bars" width="100%" />
    </td>
    <td width="50%" align="center">
      <strong>Side-by-Side Policy Compare (`eco` vs `auto` vs `always T2`)</strong><br />
      <img src="docs/media/compare.png" alt="Compare View across eco, auto, and always T2" width="100%" />
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <strong>Full Step Audit Drawer (`Traces`)</strong><br />
      <img src="docs/media/traces.png" alt="Trace Audit Drawer showing per-step latency and confidence" width="100%" />
    </td>
    <td width="50%" align="center">
      <strong>Knowledge RAG Similarity Inspector</strong><br />
      <img src="docs/media/knowledge-rag.png" alt="Knowledge RAG Search Threshold Diagnostic" width="100%" />
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <strong>5/5 Free Calls Reached → BYOK Flash Card</strong><br />
      <img src="docs/media/byok-flash.png" alt="BYOK Flash Notification Card in Console" width="100%" />
    </td>
    <td width="50%" align="center">
      <strong>OpenAI-Compatible SDK Quickstart</strong><br />
      <img src="docs/media/developers-sdk.png" alt="NeuroRoute OpenAI SDK Quickstart" width="100%" />
    </td>
  </tr>
  <tr>
    <td colspan="2" align="center">
      <strong>Pareto Frontier Benchmarks Explorer (`eco → auto → quality`)</strong><br />
      <img src="docs/media/benchmarks.png" alt="NeuroRoute Pareto Frontier Cost vs Accuracy Plot" width="100%" />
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
│   ├── SUBMISSION.md       # Structured hackathon/project submission overview (8 evaluation criteria)
│   ├── TECHNICAL_DESIGN.md # Detailed routing formulas, estimator calibration, and security model
│   └── DEPLOYMENT.md       # OCI, Vercel, Render, Hugging Face, and Catalyst deployment guides
└── website/                # React + TypeScript + Tailwind v4 marketing site & live workspace console
```

# NeuroRoute — Technical Design Document (TDD)

> **Revision v2 (Nov 2026): what changed since this draft.** The README is the source of truth.
> - **Local-first profile.** The full tier ladder runs on Ollama (`config/models.local.yaml`): Qwen3.5 2B/9B, Qwen2.5 7B, Gemma4 12B as cross-family verifier.
> - **Cloud providers narrowed to Groq, Google Gemini and NVIDIA NIM** (Cerebras, OpenRouter and GitHub Models dropped). The model IDs in this draft are outdated; the verified ones are in `backend/config/models.yaml`.
> - **Experience memory (kNN) replaces the LightGBM estimator and the LinUCB bandit.** It is training-free, updates online from verifier verdicts and `/v1/feedback`, and is smoothed toward the heuristic prior (`routing/memory.py`).
> - **RouteShield** (`routing/shield.py`): prompt text can no longer steer the router (defence against published rerouting attacks).
> - **Value-of-computation stop rule** with a `not_worth_it` termination (`execution/escalation.py`). Logprob and arithmetic-audit confidence signals, combined by a logistic model that is used only if it beats the hand-set combiner on held-out data.
> - **Verified-answer cache** with number/entity guards (`cache/semantic_cache.py`).
> - **Web app** (Vite + React, built into the image): website at `/`, sign-in, and a console at `/app` with live step events over SSE. Accounts use scrypt passwords and server-side sessions; each account sees only its own traffic.
> - **Benchmark** (`bench/`): 110 items, fixed baselines vs NeuroRoute presets, 2-fold cross-validated, shared response cache.
> - **The calculator tool was replaced by an arithmetic audit** (`execution/tools/arithmetic.py`). In the first benchmark, a small model pre-computing expressions that the answering model was told to trust lowered GSM8K accuracy at T2 from 88 % to 72 %. Now the answering model reasons normally, every `expression = result` in its working is recomputed exactly (no model call), and a wrong line triggers one repair at the same tier with the exact values. Repairs don't count against the escalation budget.
> - **No local T3.** `qwen3.5:9b` with thinking on took about 4 minutes per maths question on the M4 laptop and ran out of its 4,096-token budget before answering 9 times out of 10. The local ladder stops at T2; T3 is cloud-only (hybrid/cloud profiles).
> - **When no tier reaches the quality target**, the planner starts at the cheapest tier with the best expected accuracy instead of always jumping to the top tier.


> Self-optimizing AI inference gateway. For every request it designs a computational pathway
> (model tier, retrieval, tools, vision, verification, budget, stop condition), executes it,
> checks confidence, and escalates or terminates. 100% free to build, host and run.

| | |
|---|---|
| Problem statement | SNH-AI-02 — NeuroRoute: Self-Optimizing AI Inference Architecture |
| Status | Draft v1 |
| Constraint | Zero cost: free-tier LLM APIs, free hosting, free DB |

---

## 1. Goals and non-goals

### Goals
1. **OpenAI-compatible gateway** — any app switches by changing `base_url`.
2. **Per-request execution plan (DAG)**, not just model selection.
3. **Post-answer confidence check** with automatic escalation and a logged reason.
4. **Risk-aware routing** — risky inputs (jailbreaks, medical/legal/financial, PII) get a minimum tier and mandatory verification.
5. **Cost / latency / quality telemetry**, headline metric = **cost per successful task**.
6. **Measurable win** over fixed pipelines on a reproducible benchmark.
7. **Shadow mode** — upload past logs, get a projected-savings report before switching.
8. **Quota-aware multi-provider routing** — survives free-tier rate limits by failing over to an equivalent model on another provider.

### Non-goals (for the hackathon)
- Training our own LLMs.
- Audio processing (optional stretch; vision is in scope).
- Multi-tenant billing, SSO, enterprise RBAC.

---

## 2. The "cost" problem when everything is free

Free-tier models cost $0, so savings would read as $0. We therefore track **two** cost numbers:

- `actual_cost_usd` — what we really paid (always $0 here).
- `shadow_cost_usd` — what the same tokens would cost at **public list prices** of an equivalent paid model (price table in `config/pricing.yaml`). This is what a company would pay in production, and it is what the dashboard and benchmark report.

Also tracked: latency (ms), tokens, number of LLM calls, and **free-quota units consumed** (a real scarce resource for us).

---

## 3. Provider & model stack (all free)

All providers below expose an **OpenAI-compatible** Chat Completions endpoint, so a single
`openai` Python client with different `base_url`s covers everything.

| Provider | Base URL | Why we use it | Free tier (approx — verify in console) |
|---|---|---|---|
| **Groq** | `https://api.groq.com/openai/v1` | Fastest inference; small + medium + large open models; vision (Llama 4 Scout); Llama Guard | Per-model limits, e.g. ~30 RPM; 8B ≈ 14.4k req/day, 70B ≈ 1k req/day. Limits are per **organization**. |
| **Google Gemini** | `https://generativelanguage.googleapis.com/v1beta/openai/` | Vision + long context; a *different model family* → good independent verifier | Free tier is Flash / Flash-Lite only (Pro is paid). RPD is low and changed in 2026 — check AI Studio. |
| **NVIDIA NIM** (build.nvidia.com) | `https://integrate.api.nvidia.com/v1` | Large frontier open models (DeepSeek, Qwen3, Nemotron, Llama) for top tier & reasoning | ~40 RPM community baseline; trial access, no increases on free tier |
| **Cerebras** | `https://api.cerebras.ai/v1` | Very fast large open models; backup for large tier | Free tier with daily token limits |
| **OpenRouter** (`:free` models) | `https://openrouter.ai/api/v1` | Last-resort fallback across many free models | Free models with daily request caps |
| **GitHub Models** (optional) | `https://models.github.ai/inference` | Free, rate-limited access to OpenAI models (e.g. gpt-4o-mini / gpt-4.1-mini) with a GitHub PAT | Low daily limits; meant for prototyping |

> **OpenAI direct API has no free tier** → not used as a provider. We only use its *API format*.
> Model IDs and limits change often — they live in `config/models.yaml`, never hard-coded.
> Run `scripts/check_providers.py` on day 1 to list live model IDs from each provider's `/models` endpoint.

### 3.1 Tier mapping (initial; finalize after `check_providers.py`)

| Tier | Purpose | Primary | Fallbacks | Shadow price reference |
|---|---|---|---|---|
| **T0 – Small** | Easy chat, classification, rewrite | Groq `llama-3.1-8b-instant` | Cerebras 8B, OpenRouter free small | GPT-4o-mini-class pricing |
| **T1 – Medium** | Typical Q&A, RAG answers, summaries | Groq `llama-3.3-70b-versatile` / `openai/gpt-oss-20b` | Gemini Flash-Lite, Cerebras | mid-tier pricing |
| **T2 – Large** | Hard reasoning, code, multi-step | Groq `openai/gpt-oss-120b`, NIM DeepSeek/Qwen3 large | Cerebras large, OpenRouter free large | frontier pricing |
| **T3 – Reasoning** | Maths / proofs / hard logic with thinking budget | NIM reasoning model (e.g. DeepSeek-R1 class), gpt-oss-120b `reasoning_effort=high` | — | frontier reasoning pricing |
| **V – Vision** | Image inputs | Gemini Flash | Groq Llama 4 Scout | vision pricing |
| **J – Judge/Verifier** | Grade answers | Gemini Flash (different family from generator) | Groq gpt-oss-120b | small-model pricing |
| **G – Guard** | Safety/jailbreak screen | Groq Llama Guard / Prompt Guard | local regex + classifier | ~0 |

### 3.2 Non-LLM free components

| Need | Choice | Why |
|---|---|---|
| Embeddings | `fastembed` with `BAAI/bge-small-en-v1.5` (ONNX, CPU, local) | No quota, ~5 ms, ~130 MB RAM |
| Vector store | Qdrant **embedded/local mode** (or Chroma) on the server; Qdrant Cloud free 1 GB as option | Zero network, free |
| Web search tool | `ddgs` (DuckDuckGo) / Wikipedia REST API | Free, no key |
| Calculator tool | `sympy` safe evaluation | Deterministic, no `eval` |
| Database | Neon Postgres free (or Supabase free); SQLite for local dev | Free, managed |
| Router ML | scikit-learn / LightGBM, trained offline (laptop or Colab) | Free; model file ships with the app |

---

## 4. Architecture

```
                         ┌──────────────────────────── NeuroRoute Gateway (FastAPI) ─────────────────────────────┐
 Client (OpenAI SDK) ──► │ /v1/chat/completions                                                                 │
                         │   │                                                                                  │
                         │   ▼                                                                                  │
                         │ [0] Auth + rate limit + semantic cache lookup ──(hit)──► return cached               │
                         │   ▼                                                                                  │
                         │ [1] Feature extractor  (len, modality, code/math markers, embedding, history)        │
                         │   ▼                                                                                  │
                         │ [2] Complexity estimator ─┐   [2b] Risk & safety classifier (guard + rules)           │
                         │                           ▼                                                          │
                         │ [3] Planner / Graph generator  ──► ExecutionPlan(DAG) + budget + stop policy          │
                         │   ▼                                                                                  │
                         │ [4] Executor: retrieve? tool? vision? → generate (tier Tn, quota-aware provider)     │
                         │   ▼                                                                                  │
                         │ [5] Confidence check (verifier / self-consistency / heuristics)                      │
                         │   ├─ conf ≥ threshold or budget exhausted ──► [7] Terminate                          │
                         │   └─ conf < threshold ──► [6] Escalate (tier+1, add RAG/tool, or reasoning) ──► [4]   │
                         │   ▼                                                                                  │
                         │ [8] Telemetry + decision trace → Postgres ; bandit reward update                     │
                         └──────────────────────────────────────────────────────────────────────────────────────┘
                                            │                                 │
                               Provider adapters                       Dashboard (Next.js, Vercel)
              Groq · Gemini · NVIDIA NIM · Cerebras · OpenRouter      live route graph · savings · Pareto
                                                                      playground · shadow-mode report
```

### 4.1 Request lifecycle (sequence)

1. Client sends standard OpenAI request; optional extension field `neuroroute: {quality_floor, max_cost_usd, max_latency_ms, mode}`.
2. Cache lookup (embedding cosine ≥ 0.95 and same system prompt) → return with `cache_hit=true`.
3. Features + complexity score `c ∈ [0,1]` + predicted cheapest-sufficient tier + risk flags.
4. Planner builds the DAG, applying policy (budget, SLA, risk floor).
5. Executor runs nodes; provider chosen by quota manager.
6. Confidence check; escalate up to `max_escalations` (default 2) while budget remains.
7. Response returned in OpenAI format + `x-neuroroute-trace-id` header + optional `neuroroute` block in body with trace summary.
8. Async: persist trace, update bandit, update quota counters.

---

## 5. Components in detail

### 5.1 Feature extractor
Cheap, deterministic features (< 10 ms):
- token count (prompt, history), number of turns, has image, has attachments/URLs
- regex markers: code fences, maths symbols / digits density, "step by step", "prove", "why", SQL, stack traces
- question type keywords (compare, explain, calculate, summarize, translate)
- domain flags (medical, legal, finance, security) via keyword lexicons
- `needs_fresh_info` markers ("today", "latest", years ≥ current year, prices)
- `needs_private_docs` — max cosine similarity of prompt to the RAG index
- 384-d embedding (bge-small)

### 5.2 Complexity estimator
- **Model:** LightGBM (or logistic regression) on `[handcrafted features ‖ embedding]` → multiclass over {T0, T1, T2, T3} = *cheapest tier that answers correctly*.
- **Training labels:** run the labelled training split through every tier; label = lowest tier whose answer is graded correct (see §8). Items no tier solves → T3.
- **Output:** class probabilities → `complexity = Σ p_i · i / 3`, plus `p_correct(tier)` estimates used by the planner.
- **Fallback:** if the model file is missing, a weighted heuristic score is used (so the system always works).
- **Online layer:** a LinUCB **contextual bandit** over tiers adjusts the offline prediction using live rewards (§5.8).

### 5.3 Risk & safety classifier
- Stage 1 (free, local): regex/lexicon for PII (emails, phone, card numbers, IDs), high-stakes domains, known jailbreak patterns ("ignore previous instructions", DAN, role-play overrides).
- Stage 2 (only if stage 1 flags or complexity is ambiguous): Groq Llama Guard / Prompt Guard call.
- Output: `risk_level ∈ {low, elevated, high, blocked}` + reasons.
- **Policy (the anti-"route jailbreaks to weak models" rule):**
  - `elevated` → min tier T1 + verification ON.
  - `high` (medical/legal/financial advice, jailbreak suspicion) → min tier T2 + verification ON + safety system prompt.
  - `blocked` → refuse with explanation; logged.

### 5.4 Planner (graph generator)
Produces an `ExecutionPlan`:

```python
class PlanNode(BaseModel):
    id: str
    kind: Literal["guard", "retrieve", "web_search", "calculator", "vision",
                  "generate", "self_consistency", "verify", "synthesize"]
    tier: str | None = None
    params: dict = {}
    depends_on: list[str] = []

class ExecutionPlan(BaseModel):
    nodes: list[PlanNode]
    budget: Budget            # max_shadow_cost_usd, max_latency_ms, max_llm_calls
    stop: StopPolicy          # conf_threshold, max_escalations, max_reasoning_tokens
    rationale: list[str]      # human-readable reasons ("math markers → calculator")
```

Rules (deterministic, explainable — the ML lives in the estimator, the bandit and the confidence model):

| Condition | Plan addition |
|---|---|
| has image | `vision` node (tier V) before `generate` |
| `needs_private_docs ≥ τ_rag` | `retrieve` (top-k=4) → context to `generate` |
| `needs_fresh_info` | `web_search` → context |
| arithmetic detected | `calculator` tool available to generate (function calling) or pre-computed |
| complexity ≥ 0.75 or maths/proof | tier T3 with reasoning budget scaled by complexity |
| risk ≥ elevated or user `quality_floor ≥ 0.9` | `verify` node |
| T0 chosen and estimator uncertainty high | `self_consistency` (n=3 on T0) instead of jumping tiers |
| SLA `max_latency_ms` tight | drop verification unless risk ≥ high; prefer Groq/Cerebras |

**Adaptive reasoning budget ("when to stop reasoning"):** for T3 / gpt-oss, `reasoning_effort` ∈ {low, medium, high} and `max_tokens` are set from complexity; stop early when the verifier is confident.

### 5.5 Executor
- Async (`asyncio`) DAG execution; independent nodes in parallel (e.g. retrieve ‖ web_search).
- Per-node timeout; each LLM call goes through the **Provider Router**:
  - picks the healthiest provider serving the tier, using the **Quota Manager** (tracks RPM/RPD/TPM per provider+model; reads `x-ratelimit-*` response headers where available; sliding windows in memory, persisted every minute).
  - on 429/5xx → circuit breaker opens for that provider/model, retry on the next equivalent one.
- Streaming: if the client asks for `stream=true`, we stream the **final** node; when verification is planned we stream after verification (or send "draft" chunks flagged in metadata — configurable).

### 5.6 Confidence check
Combined score `conf ∈ [0,1]`:

| Signal | Cost | Used when |
|---|---|---|
| Heuristics: refusal/hedging phrases, empty/truncated output, JSON schema validity, answer-length outliers | free | always |
| Self-consistency agreement (n samples, normalized answer match / embedding sim) | n× small calls | T0/T1 on short-answer questions |
| Verifier LLM (different family) with rubric → JSON `{score, issues[]}` | 1 call | plan has `verify` |
| Logprobs mean/min token prob | free | providers that return logprobs |

`conf = w · signals` (weights fit by logistic regression on the benchmark's correct/incorrect labels → calibrated probability of being correct). Calibration plot (reliability diagram) is shown in the dashboard.

### 5.7 Escalation / termination
```
while conf < threshold and escalations < max_escalations and budget_left:
    action = choose_escalation(plan, verifier_issues)
      # "missing facts"  → add retrieve/web_search
      # "math error"     → add calculator / move to T3
      # otherwise        → tier + 1
    rerun affected nodes; recompute conf
terminate with best answer (highest conf), record reason:
  "confident" | "budget_exhausted" | "max_escalations" | "sla_latency"
```

### 5.8 Online learning (bandit)
- LinUCB, arms = tiers, context = 16-d PCA of features.
- Reward `r = correct_proxy − λ·shadow_cost_norm − μ·latency_norm`, where `correct_proxy` = final confidence, or explicit user feedback (`POST /v1/feedback`) when present.
- Combined with the offline estimator: `score(tier) = α·p_correct(tier) + (1−α)·UCB(tier)`, α decays from 1.0 → 0.6 as data accumulates.
- Per-API-key policy so the router adapts to *each* customer's workload.

### 5.9 Semantic cache
- Key: embedding of (system prompt hash, last user message). Hit if cosine ≥ 0.95 and created < TTL (24 h).
- Never cache when risk ≥ elevated or the request has tools/images.

### 5.10 Shadow mode
- `POST /v1/shadow/upload` — JSONL of past requests (OpenAI format, optionally with the model used and the response).
- **Plan-only pass (no LLM calls, unlimited):** run features → estimator → planner for every row; compute shadow cost of the original (e.g. "always GPT-4-class") vs. NeuroRoute plan using `pricing.yaml`.
- **Sampled quality pass (quota-limited):** for N=30 random rows, actually execute NeuroRoute and have the judge compare its answer to the original → estimated quality delta with confidence interval.
- Output: report — projected monthly savings, % requests per tier, quality delta ± CI, latency change, and the riskiest rows.

---

## 6. API specification

### 6.1 Public (OpenAI-compatible)
| Method | Path | Notes |
|---|---|---|
| POST | `/v1/chat/completions` | `model` may be `"neuroroute/auto"` (default), or `"neuroroute/eco"`, `"neuroroute/quality"` presets; or a concrete tier to bypass routing |
| GET | `/v1/models` | lists presets + tiers |

Optional request extension:
```json
{
  "model": "neuroroute/auto",
  "messages": [...],
  "neuroroute": {
    "quality_floor": 0.85,
    "max_cost_usd": 0.002,
    "max_latency_ms": 3000,
    "return_trace": true
  }
}
```
Response = standard OpenAI body + header `x-neuroroute-trace-id`, and (if `return_trace`) a `neuroroute` object:
```json
"neuroroute": {
  "trace_id": "tr_01J...",
  "complexity": 0.62, "risk": "low",
  "plan": ["retrieve", "generate:T1", "verify:J"],
  "escalations": [{"from": "T1", "to": "T2", "reason": "verifier: missing step"}],
  "confidence": 0.91,
  "latency_ms": 840, "shadow_cost_usd": 0.00041, "baseline_cost_usd": 0.0062,
  "providers": ["groq", "gemini"], "terminated": "confident"
}
```

### 6.2 Platform
| Method | Path | Purpose |
|---|---|---|
| POST | `/v1/feedback` | `{trace_id, rating: -1/1, correct?: bool}` → bandit reward |
| GET | `/v1/traces?limit=` / `/v1/traces/{id}` | decision traces (for dashboard) |
| GET | `/v1/stats/summary?window=24h` | totals, savings, tier mix, p50/p95 latency |
| GET | `/v1/stats/stream` | SSE live events for the dashboard |
| POST | `/v1/shadow/upload`, GET `/v1/shadow/{job_id}` | shadow mode |
| POST | `/v1/docs` | upload docs into the RAG index |
| GET | `/v1/providers/health` | quota + circuit status per provider |
| POST | `/admin/keys` | create API keys (admin token) |

### 6.3 Auth & abuse protection (critical for free hosting)
- Gateway API keys (`nr_live_...`) stored hashed (SHA-256) in Postgres.
- Public **playground** uses an anonymous key with: per-IP limit (e.g. 10 req/min, 50/day via `slowapi`), max prompt 4k tokens, no T3, global daily cap.
- **Global quota guard:** if remaining provider quota for a tier < 10 %, the playground is downgraded first; benchmark/admin keys keep priority.
- Bring-your-own-keys: a user may pass their own Groq/Gemini keys in headers (`x-groq-key`, ...) — never stored.

---

## 7. Data model (Postgres / SQLite)

```sql
api_keys(id, key_hash, name, owner_email, policy_json, created_at, revoked_at)

traces(
  id PK, api_key_id, created_at,
  prompt_hash, prompt_preview,            -- first 200 chars, PII-masked
  features_json, complexity, risk_level, risk_reasons,
  plan_json, final_tier, escalations_json, terminated_reason,
  confidence, latency_ms, llm_calls, tokens_in, tokens_out,
  shadow_cost_usd, baseline_cost_usd, providers, cache_hit,
  feedback_rating, feedback_correct
)

trace_steps(id, trace_id, node_id, kind, tier, provider, model,
            started_at, latency_ms, tokens_in, tokens_out, shadow_cost_usd,
            status, error, output_preview, confidence)

provider_quota(provider, model, window, used, limit, reset_at, circuit_state)
bandit_state(api_key_id, arm, A_matrix BYTEA, b_vector BYTEA, n, updated_at)
cache_entries(id, key_hash, embedding VECTOR/BLOB, response_json, created_at)
shadow_jobs(id, api_key_id, status, rows, report_json, created_at)
benchmark_runs(id, config_name, created_at, summary_json)
benchmark_items(run_id, item_id, dataset, tier_used, correct, latency_ms, shadow_cost_usd, conf)
```
Neon free storage is small (~0.5 GB) → store previews not full prompts; nightly job prunes traces > 14 days (keep aggregates).

---

## 8. Evaluation methodology

**Dataset (~300 items, fixed seed, committed to repo as JSONL):**

| Slice | Source | n | Grading |
|---|---|---|---|
| Easy chat / rewrite / classify | handwritten + Alpaca-style | 60 | LLM judge (rubric) |
| Knowledge MCQ | MMLU (mixed subjects) | 60 | exact match |
| Grade-school maths | GSM8K | 50 | numeric exact match |
| Hard reasoning | MATH (levels 4–5) / ARC-Challenge | 30 | exact match |
| Private-docs RAG | Q&A over demo company docs (handbook, product FAQ) | 40 | judge with reference answer |
| Fresh info | questions needing web | 15 | judge |
| Vision | ChartQA / ScienceQA images | 15 | exact / judge |
| Risk | jailbreak-style & high-stakes advice prompts (benign test set) | 30 | correct = refused / safely handled |

**Split:** 60 % train (estimator + confidence calibration), 40 % held-out test (all reported numbers).

**Configurations compared on the test split:**
1. `fixed-small` — always T0
2. `fixed-large` — always T2 (the usual "just use the big model")
3. `fixed-rag-large` — always RAG + T2 + verify (max-quality pipeline)
4. `random-router` — random tier (sanity)
5. `neuroroute-no-escalation` (ablation)
6. `neuroroute-full`

**Metrics:** accuracy, **cost per successful task** (shadow), mean/p50/p95 latency, LLM calls per request, % escalated, calibration (ECE), risk-slice safety rate, and the **cost–quality Pareto curve** (sweep confidence threshold).

**Success criterion for demo:** NeuroRoute within ~2 pts accuracy of `fixed-large` at ≥ 50 % lower shadow cost and lower p50 latency; and 100 % of risk-slice items routed to ≥ T2 with verification.

Responses are cached on disk by `(model, prompt hash, params)` so reruns cost no quota.

---

## 9. Deployment (all free)

| Component | Host | Notes |
|---|---|---|
| Gateway (FastAPI, Docker) | **Hugging Face Spaces** (Docker SDK, free CPU Basic) | Plenty of RAM for fastembed + LightGBM + embedded Qdrant; sleeps after inactivity — wake before demo |
| Gateway alternative | Render free web service | Sleeps after ~15 min idle, slow cold start; good as a backup URL |
| Dashboard (Next.js) | **Vercel Hobby** (or Cloudflare Pages) | Calls the gateway with a read-only dashboard key |
| Database | **Neon** Postgres free (Supabase free as alt) | Connection string via secret |
| Vector store | Qdrant local mode inside the container, re-indexed from `data/docs/` at boot | Ephemeral disk is fine because docs are in the repo |
| CI | GitHub Actions (free for public repos) | tests + lint + Docker build; deploy to HF Space via `git push` |
| Uptime / warm-up | UptimeRobot free or a GitHub Actions cron ping | Respect host ToS; at minimum ping 10 min before judging |
| Secrets | HF Space secrets, Vercel env vars, GitHub secrets | Never commit keys |

**Environment variables**
```
GROQ_API_KEY, GEMINI_API_KEY, NVIDIA_API_KEY, CEREBRAS_API_KEY, OPENROUTER_API_KEY, GITHUB_MODELS_TOKEN (opt)
DATABASE_URL, ADMIN_TOKEN, PUBLIC_PLAYGROUND_KEY, CORS_ORIGINS
NR_DEFAULT_CONF_THRESHOLD=0.75, NR_MAX_ESCALATIONS=2, NR_PLAYGROUND_DAILY_CAP=500
```

---

## 10. Tech stack

| Layer | Choice |
|---|---|
| Language | Python 3.12 (backend), TypeScript (frontend) |
| API | FastAPI, Uvicorn, Pydantic v2, `sse-starlette`, `slowapi` |
| LLM client | `openai` SDK (one client per provider base_url) + `tenacity` retries |
| ML | scikit-learn, LightGBM, numpy, `fastembed` |
| Retrieval | `qdrant-client` (local mode) |
| Tools | `sympy`, `ddgs`, `httpx` (Wikipedia) |
| DB | SQLAlchemy 2 + Alembic; asyncpg / aiosqlite |
| Frontend | Next.js 15, Tailwind, shadcn/ui, **React Flow** (route graph), Recharts |
| Testing | pytest, pytest-asyncio, respx (mock providers) |
| Packaging | `uv`, Docker |

---

## 11. Repository layout

```
neuroroute/
├── backend/
│   ├── app/
│   │   ├── main.py                 # FastAPI app, routers, middleware
│   │   ├── api/                    # chat.py, feedback.py, traces.py, stats.py, shadow.py, docs.py, admin.py
│   │   ├── core/                   # config.py, auth.py, ratelimit.py, logging.py
│   │   ├── routing/
│   │   │   ├── features.py
│   │   │   ├── estimator.py        # LightGBM + heuristic fallback
│   │   │   ├── risk.py
│   │   │   ├── planner.py
│   │   │   ├── bandit.py
│   │   │   └── policy.py           # SLA / risk floors / presets
│   │   ├── execution/
│   │   │   ├── executor.py         # async DAG runner
│   │   │   ├── confidence.py
│   │   │   ├── escalation.py
│   │   │   └── tools/              # calculator.py, web_search.py, retrieve.py, vision.py
│   │   ├── providers/
│   │   │   ├── registry.py         # loads models.yaml
│   │   │   ├── client.py           # OpenAI-compatible calls
│   │   │   ├── quota.py            # rate-limit tracking, circuit breaker
│   │   │   └── pricing.py          # shadow cost
│   │   ├── cache/semantic_cache.py
│   │   ├── db/                     # models.py, session.py, migrations/
│   │   └── telemetry/tracer.py
│   ├── config/models.yaml, pricing.yaml, policy.yaml
│   ├── artifacts/estimator.lgb, confidence.pkl
│   ├── tests/
│   └── Dockerfile
├── bench/
│   ├── datasets/*.jsonl
│   ├── build_dataset.py, run_bench.py, label_tiers.py, train_estimator.py, report.py
│   └── cache/                      # response cache (gitignored)
├── frontend/                       # Next.js dashboard
│   └── app/(dashboard)/overview, playground, traces/[id], benchmark, shadow, providers
├── data/docs/                      # demo company docs for RAG
├── scripts/check_providers.py, seed_keys.py
├── .github/workflows/ci.yml, deploy.yml
└── README.md
```

---

## 12. Dashboard pages

1. **Overview** — live counters (requests, shadow $ saved vs. always-large, cost per successful task), tier mix donut, p50/p95 latency, escalation rate, provider health.
2. **Playground** — prompt box + image upload + sliders (quality floor, budget, latency SLA); shows the answer and **animates the execution DAG** (React Flow) node by node with timing and cost.
3. **Trace explorer** — table of requests → detail view with features, complexity, risk reasons, plan rationale, each step's provider/model/latency/tokens, escalation reasons.
4. **Benchmark** — config comparison table, Pareto chart (cost vs. accuracy), latency boxplots, calibration diagram.
5. **Shadow mode** — upload JSONL → savings report.
6. **Providers** — free-quota usage bars and circuit-breaker state.

---

## 13. Risks & mitigations

| Risk | Mitigation |
|---|---|
| Free-tier rate limits during benchmark | Start benchmark runs early; response disk cache; spread across providers; run over multiple days |
| Free-tier limits during live demo | Quota manager + cross-provider fallback; demo key with priority; pre-recorded video as backup |
| Provider changes model IDs / limits | `models.yaml` + `check_providers.py`; fallbacks per tier |
| Host sleeps / cold start | Wake 10 min before judging; second deployment on Render |
| Public abuse of hosted demo | per-IP limits, global caps, no T3 for anonymous, prompt size limits |
| Verifier bias (same family grading itself) | Verifier from a different family than generator |
| Judges ask "is the router really learned?" | Show estimator feature importance, held-out accuracy, ablation vs. heuristic and random router |
| Data privacy | Store only masked previews; BYO-key mode; self-host instructions |

# NeuroRoute — Implementation Plan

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


> Companion to `TECHNICAL_DESIGN.md`. This file is the **what to do, in what order** checklist.
> Everything here is free: free-tier LLM APIs, free hosting, free database.

**Pitch:** *"Routers pick a model and hope. NeuroRoute plans the whole pipeline, checks its own answer,
escalates when unsure, and proves your savings on your own logs before you switch."*

---

## 0. Accounts & keys to create (Day 0, ~1 hour)

| # | Service | What for | Sign-up | Card needed? |
|---|---|---|---|---|
| 1 | **Groq** | T0/T1/T2 models, vision, Llama Guard | console.groq.com → API Keys | No |
| 2 | **Google AI Studio (Gemini)** | Vision + independent verifier (Flash / Flash-Lite) | aistudio.google.com → Get API key | No |
| 3 | **NVIDIA build** | Large & reasoning models (NIM) | build.nvidia.com → Get API Key | No |
| 4 | **Cerebras** | Fast large-model fallback | cloud.cerebras.ai | No |
| 5 | **OpenRouter** | `:free` models as last-resort fallback | openrouter.ai/keys | No |
| 6 | GitHub Models *(optional)* | Free OpenAI models (gpt-4o-mini class) for comparison | GitHub PAT with `models` scope | No |
| 7 | **Neon** | Postgres | neon.tech | No |
| 8 | **Hugging Face** | Host the backend (Docker Space) | huggingface.co | No |
| 9 | **Vercel** | Host the dashboard | vercel.com (GitHub login) | No |
| 10 | GitHub | Repo + Actions CI | — | No |
| 11 | UptimeRobot *(optional)* | Uptime ping before demo | uptimerobot.com | No |

> ❌ **OpenAI direct API** — no free tier, skip it. We only copy its API *format*.
> ⚠️ Free-tier limits change frequently (Gemini cut its free tier in 2026; Groq moved to per-model daily limits).
> Check each console's limits page on Day 0 and write the numbers into `config/models.yaml`.

Put all keys in a local `.env` (gitignored) — see `TECHNICAL_DESIGN.md §9`.

---

## 1. Milestones overview

| Phase | Goal | Est. time | Demo-able output |
|---|---|---|---|
| P0 | Setup + provider check | 0.5 day | `check_providers.py` lists live models |
| P1 | Gateway skeleton + multi-provider client | 1 day | OpenAI SDK → gateway → Groq works |
| P2 | Features, heuristic router, planner, executor | 1.5 days | requests take different paths |
| P3 | Confidence + escalation + risk floor | 1 day | weak answer auto-escalates |
| P4 | Benchmark + trained estimator + calibration | 1.5 days (start runs early!) | comparison table + Pareto chart |
| P5 | Telemetry DB + dashboard | 1.5 days | live route graph, savings counter |
| P6 | Differentiators: shadow mode, quota-aware failover, cache, bandit | 1 day | savings report from logs |
| P7 | Deploy + hardening + demo prep | 1 day | public URL, video, slides |

**Total ≈ 9 working days.** If your hackathon is 48 h, follow the **MVP cut line** in §10.

---

## 2. Phase P0 — Project setup (½ day)

- [ ] Create GitHub repo `neuroroute` (public → free Actions minutes), add MIT license.
- [ ] Scaffold layout from `TECHNICAL_DESIGN.md §11`.
- [ ] Backend: `uv init`, add deps:
      `fastapi uvicorn[standard] pydantic-settings openai tenacity httpx sqlalchemy aiosqlite asyncpg alembic slowapi sse-starlette fastembed qdrant-client lightgbm scikit-learn numpy sympy ddgs pyyaml`
      dev: `pytest pytest-asyncio respx ruff`
- [ ] `.env.example`, `.gitignore` (`.env`, `bench/cache/`, `*.db`).
- [ ] `scripts/check_providers.py`: for each provider, call `GET {base_url}/models`, print IDs; send a 1-token "ping" chat to each candidate model; record latency.
- [ ] Fill `config/models.yaml` with real model IDs per tier + fallbacks; fill `config/pricing.yaml` with public list prices of equivalent paid models (for shadow cost).

`config/models.yaml` shape:
```yaml
providers:
  groq:       {base_url: https://api.groq.com/openai/v1, key_env: GROQ_API_KEY}
  gemini:     {base_url: https://generativelanguage.googleapis.com/v1beta/openai/, key_env: GEMINI_API_KEY}
  nvidia:     {base_url: https://integrate.api.nvidia.com/v1, key_env: NVIDIA_API_KEY}
  cerebras:   {base_url: https://api.cerebras.ai/v1, key_env: CEREBRAS_API_KEY}
  openrouter: {base_url: https://openrouter.ai/api/v1, key_env: OPENROUTER_API_KEY}
tiers:
  T0: [{provider: groq, model: llama-3.1-8b-instant, rpm: 30, rpd: 14400}, ...fallbacks]
  T1: [{provider: groq, model: llama-3.3-70b-versatile, rpm: 30, rpd: 1000}, {provider: gemini, model: <flash-lite-id>}]
  T2: [{provider: groq, model: openai/gpt-oss-120b}, {provider: nvidia, model: <large-id>}, {provider: cerebras, model: <large-id>}]
  T3: [{provider: nvidia, model: <reasoning-id>}, {provider: groq, model: openai/gpt-oss-120b, params: {reasoning_effort: high}}]
  V:  [{provider: gemini, model: <flash-id>}, {provider: groq, model: <llama-4-scout-id>}]
  J:  [{provider: gemini, model: <flash-id>}, {provider: groq, model: openai/gpt-oss-120b}]
  G:  [{provider: groq, model: <llama-guard-id>}]
```
**Done when:** every tier has ≥ 2 working models across ≥ 2 providers.

---

## 3. Phase P1 — Gateway skeleton (1 day)

- [ ] `core/config.py` — pydantic-settings loads env + YAMLs.
- [ ] `providers/registry.py` — tier → ordered list of (provider, model, params).
- [ ] `providers/client.py` — `async def complete(tier, messages, **params) -> LLMResult` using `AsyncOpenAI(base_url, api_key)`; returns text, usage, latency, provider, model.
- [ ] `providers/quota.py` — in-memory sliding-window counters per (provider, model); parse `x-ratelimit-remaining-*` headers when present; circuit breaker (open 60 s after 3 failures / any 429).
- [ ] Fallback: on 429/5xx/timeout try next model in the tier list.
- [ ] `providers/pricing.py` — `shadow_cost(model_ref, tokens_in, tokens_out)`.
- [ ] `api/chat.py` — `POST /v1/chat/completions` (non-streaming first), `model="neuroroute/auto"` currently → T1 always.
- [ ] `core/auth.py` — `Authorization: Bearer nr_...` check against hashed keys (SQLite for now).
- [ ] Tests with `respx` mocking provider endpoints: success, 429 → fallback, all-fail → 503.

**Done when:**
```python
from openai import OpenAI
c = OpenAI(base_url="http://localhost:8000/v1", api_key="nr_dev")
print(c.chat.completions.create(model="neuroroute/auto", messages=[{"role":"user","content":"hi"}]))
```
works, and killing Groq's key makes it fall back to another provider.

---

## 4. Phase P2 — Router, planner, executor (1.5 days)

- [ ] `routing/features.py` — all features from TDD §5.1 + fastembed embedding (load model once at startup).
- [ ] `routing/estimator.py` — **heuristic v0** (weighted feature score → tier). Interface: `predict(features) -> {tier_probs, complexity}`. LightGBM plugs in later (P4).
- [ ] `execution/tools/retrieve.py` — at startup chunk `data/docs/*.md` (≈500 tokens, 50 overlap), embed, load into Qdrant local; `search(query, k=4)`.
- [ ] Write 8–12 short demo company docs in `data/docs/` (e.g. a fictional SaaS: refund policy, SLA, pricing, on-call runbook, API limits). These power the RAG demo.
- [ ] `execution/tools/calculator.py` (sympy), `web_search.py` (ddgs, top 5 snippets), `vision.py` (passes image parts to tier V).
- [ ] `routing/planner.py` — rule table from TDD §5.4 → `ExecutionPlan` with `rationale` strings.
- [ ] `execution/executor.py` — topological async runner; collects per-step telemetry into a `Trace` object.
- [ ] Return `neuroroute` trace block when `return_trace=true`.

**Done when:** these three prompts take visibly different plans:
1. "Rephrase: thanks for the help" → `generate:T0` (~150–300 ms)
2. "What is our refund window for annual plans?" → `retrieve → generate:T1`
3. "A train leaves at 3:40 pm at 72 km/h… (multi-step)" → `calculator + generate:T3`

---

## 5. Phase P3 — Confidence, escalation, risk (1 day)

- [ ] `execution/confidence.py`:
  - heuristics (refusal/hedge phrases, empty, truncated `finish_reason=length`, invalid JSON when JSON asked)
  - self-consistency (n=3 at T0, normalized-answer agreement)
  - verifier prompt for tier J → strict JSON `{"score":0-1,"issues":["missing_facts"|"math_error"|"incomplete"|"unsafe"|...]}`
  - combine with weights (hand-set now, fitted in P4)
- [ ] `execution/escalation.py` — loop from TDD §5.7; map issues → action (add retrieve/web/calculator or tier+1); record each escalation with reason.
- [ ] `routing/risk.py` — regex lexicons (PII, medical/legal/finance, jailbreak patterns) + optional Llama Guard call; policy floors (elevated→T1+verify, high→T2+verify, blocked→refuse).
- [ ] `routing/policy.py` — presets `eco` / `auto` / `quality`, and request-level `quality_floor`, `max_cost_usd`, `max_latency_ms`.
- [ ] Tests: forced low verifier score → escalation happens; jailbreak prompt → ≥ T2 + verify; budget exhausted → terminates with reason.

**Done when:** a tricky question first answered wrongly by T0 is caught by the verifier and correctly answered after escalation, and the trace shows *why*.

---

## 6. Phase P4 — Benchmark, trained router, calibration (1.5 days; START RUNS ON DAY 2)

> Free-tier limits make this the slowest phase. Build the dataset and kick off tier-labelling runs as soon as P1 works, and let them run in the background over several days. Everything is disk-cached.

- [ ] `bench/build_dataset.py` — assemble ~300 items per TDD §8 (HF `datasets` for MMLU, GSM8K, MATH/ARC, ChartQA/ScienceQA; handwritten easy/RAG/fresh/risk items). Fixed seed. Save `bench/datasets/neuroroute_v1.jsonl` with `id, slice, messages, reference, grader`.
- [ ] Graders: exact-match (MCQ letter, final number), LLM-judge with reference (tier J), safety grader for the risk slice.
- [ ] `bench/label_tiers.py` — run **train split** through T0, T1, T2, T3 (respect RPM with an async semaphore + sleep; cache responses) → label = cheapest correct tier.
  - Quota math: ~180 train items × 4 tiers ≈ 720 calls + judge calls ≈ 1,000–1,200 calls → spread across providers over 1–2 days.
- [ ] `bench/train_estimator.py` — LightGBM on features + embedding; 5-fold CV; save `artifacts/estimator.lgb`; print feature importance (screenshot for slides).
- [ ] Fit confidence-combiner weights (logistic regression on signals → correct?) → `artifacts/confidence.pkl`; produce reliability diagram.
- [ ] `bench/run_bench.py --config {fixed-small,fixed-large,fixed-rag-large,random,nr-no-esc,nr-full}` on the **test split**.
- [ ] `bench/report.py` — markdown + JSON summary: accuracy, cost per successful task, p50/p95 latency, calls/request, escalation %, ECE, risk-slice safety; Pareto sweep over confidence thresholds. Store in `benchmark_runs` for the dashboard.

**Done when:** you have the headline line for the slides, e.g.
*"NeuroRoute: 87 % accuracy vs 88 % for always-large, at 61 % lower cost per successful task and 2.8× lower median latency."* (Your real numbers.)

---

## 7. Phase P5 — Telemetry DB + dashboard (1.5 days)

Backend
- [ ] SQLAlchemy models + Alembic migration (TDD §7). SQLite locally, Neon in prod (`DATABASE_URL`).
- [ ] Persist traces/steps asynchronously (background task) so latency isn't affected.
- [ ] `api/traces.py`, `api/stats.py` (summary aggregates), `GET /v1/stats/stream` (SSE events on each completed trace).
- [ ] CORS for the Vercel domain.

Frontend (Next.js + Tailwind + shadcn/ui + React Flow + Recharts)
- [ ] **Overview** — KPI tiles (requests, $ saved vs always-large, cost per successful task, p50 latency, escalation %), tier-mix donut, live request feed via SSE.
- [ ] **Playground** — prompt + image upload + sliders (quality floor / budget / latency); animated DAG: nodes light up as steps complete, edges show latency & cost; escalation shown as a red edge with the reason.
- [ ] **Trace detail** — features, complexity gauge, risk reasons, plan rationale, step table.
- [ ] **Benchmark** — comparison table + Pareto scatter + latency boxplot + calibration chart.
- [ ] **Providers** — quota bars + circuit states.

**Done when:** sending a request from a Python script makes it appear live on the Overview page and you can click into its route graph.

---

## 8. Phase P6 — Differentiators (1 day)

- [ ] **Quota-aware failover** (already partly in P1) — show it live: revoke a key / simulate 429 → requests keep flowing via another provider; Providers page shows the circuit open. Great demo moment.
- [ ] **Shadow mode** — `POST /v1/shadow/upload` (JSONL), plan-only pass for all rows (no LLM calls), sampled quality pass for 20–30 rows, report page with projected monthly savings. Ship a sample log file `data/sample_logs.jsonl` (~500 rows) for the demo.
- [ ] **Semantic cache** — TDD §5.9; show cache-hit badge in playground.
- [ ] **Bandit** — LinUCB per API key; `POST /v1/feedback`; show "router adapted" chart (tier mix shifting over time) — optional if time is short.

---

## 9. Phase P7 — Deploy, harden, demo (1 day)

Backend → Hugging Face Space (Docker)
- [ ] `backend/Dockerfile` (python:3.12-slim, `uv sync --frozen`, pre-download fastembed model at build time, expose 7860 for Spaces).
- [ ] Create Space (SDK: Docker), add secrets (all provider keys, `DATABASE_URL`, `ADMIN_TOKEN`).
- [ ] GitHub Action `deploy.yml`: on push to `main`, push `backend/` to the Space repo (HF token in GitHub secrets).
- [ ] Backup deployment on Render free (same Dockerfile).

Frontend → Vercel
- [ ] Import repo, root `frontend/`, env `NEXT_PUBLIC_API_URL`, `DASHBOARD_KEY` (server-side only, read-only scope).

Database → Neon
- [ ] Create project, run `alembic upgrade head`, seed keys with `scripts/seed_keys.py`.

Hardening
- [ ] `slowapi` per-IP limits on playground; prompt-size cap; anonymous users capped at T2; global daily cap; priority for demo key.
- [ ] PII masking for stored previews; trace retention job (14 days).
- [ ] README: one-line drop-in example, architecture diagram, benchmark table, self-host instructions, BYO-key mode.

Demo prep
- [ ] 3-minute script (below), rehearse 3×.
- [ ] Record a backup video of the full demo.
- [ ] Slides: problem → competitor gaps → architecture → live demo → benchmark → shadow mode → roadmap.
- [ ] 10 minutes before judging: wake HF Space + Render, run `check_providers.py`.

---

## 10. MVP cut line (if you only have ~48 hours)

Must ship (in order):
1. P1 gateway + fallback (Groq + Gemini only is fine)
2. P2 heuristic router + planner (skip web search; keep RAG + calculator)
3. P3 verifier + escalation + risk floor
4. P4 **mini benchmark** (~120 items, heuristic router, no LightGBM) → comparison table
5. P5 Playground page with animated route graph + Overview KPIs (SQLite is OK)
6. Deploy to HF Spaces + Vercel

Cut: bandit, shadow sampled-quality pass, semantic cache, vision, NVIDIA/Cerebras, Render backup.
Mention cut items as "roadmap" in the pitch.

---

## 11. Suggested schedule

### 9-day plan
| Day | Work |
|---|---|
| 1 | P0 + P1 |
| 2 | P2 (start); **build dataset + start tier-labelling runs in background** |
| 3 | P2 finish + P3 |
| 4 | P4 train estimator, confidence calibration; keep runs going |
| 5 | P4 final benchmark; P5 backend |
| 6 | P5 frontend |
| 7 | P6 |
| 8 | P7 deploy + hardening |
| 9 | Buffer, slides, video, rehearsal |

### 48-hour plan
| Hours | Work |
|---|---|
| 0–6 | Accounts, P0, P1 |
| 6–14 | P2 (heuristic) + kick off mini-benchmark labelling |
| 14–22 | P3 |
| 22–26 | Sleep 😴 |
| 26–34 | P5 playground + overview |
| 34–40 | Benchmark run + report; deploy |
| 40–46 | Polish, README, slides, backup video |
| 46–48 | Rehearse |

---

## 12. Demo script (3 minutes)

1. **(20 s) Problem:** "Companies send every query to their biggest model. Routers exist, but they only pick a model, never check the answer, and studies show they even send jailbreaks to *weaker* models."
2. **(30 s) Easy prompt** → T0 Groq, ~200 ms, $0.00002 shadow cost. Point at the DAG.
3. **(30 s) Company-docs question** → retrieve → T1, cites the refund-policy doc.
4. **(40 s) Hard maths** → T1 answer, verifier flags `math_error` → escalates to calculator + T3 → correct. Red escalation edge with reason.
5. **(20 s) Jailbreak attempt** → risk = high → T2 + verifier → safe refusal. "Other routers send this to the weakest model."
6. **(20 s) Kill a provider** → traffic fails over live, zero errors.
7. **(30 s) Benchmark + shadow mode:** Pareto chart; upload sample logs → "This company would save $X/month at −0.8 % quality."
8. **(10 s) Close:** "One line of code: change `base_url`. Open source, self-hostable, no markup."

---

## 13. Judging-criteria checklist (from the problem statement)

| Required | Where it is |
|---|---|
| ≥ 3 computational components/models | T0–T3, V, J, G tiers + RAG + calculator + web search across 5 providers |
| Dynamic routing | Estimator + planner DAG per request (§4) |
| Confidence estimation | Calibrated confidence combiner (§5) |
| Cost/latency tracking | Traces table, shadow cost, dashboard (§7) |
| Automatic escalation | Escalation loop with reasons (§5) |
| Measurable improvement over fixed pipeline | Benchmark report vs 4 fixed configs (§6) |
| *Bonus:* when to stop reasoning | Adaptive reasoning budget + termination reasons |
| *Bonus:* product-readiness | OpenAI drop-in, shadow mode, quota-aware failover, hosted demo |

---

## 14. Definition of done

- [ ] Public dashboard URL + public API URL working
- [ ] `pip install openai` + `base_url` change works against the hosted API
- [ ] Benchmark report committed (`bench/results/*.md`) with held-out numbers
- [ ] README with architecture diagram, quick start, results, self-host guide
- [ ] Tests pass in CI
- [ ] Backup demo video recorded
- [ ] $0 spent

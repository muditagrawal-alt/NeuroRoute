# NeuroRoute

**A self-optimizing inference gateway that builds a computational pathway for each request.**
Most routers only pick a model. NeuroRoute plans the whole pipeline for each request: which model, whether to retrieve, which tools to call, whether to use vision, whether to verify, how much reasoning to allow, and when to stop. It then checks its own answer, escalates only when the extra compute is worth it, and records every verified outcome in an experience memory. Routing improves with use, and no retraining is needed.

> **Routers pick a model and hope. NeuroRoute plans the pipeline, checks the answer, escalates when it's worth it, stops when it isn't, and learns from every request.**

**Measured** on 110 held-out items, against fixed pipelines and against our implementations of two published routing methods (a FrugalGPT-style cascade and a RouterBench-style kNN router). On the free cloud tiers the default preset scored **96 %**, against 88 % for the cascade and 87 % for the kNN router, at **68 % lower cost per correct answer** than always retrieving, using the large model and verifying. With local models it matched the cascade's 92 % with a **5× lower median latency**. Every preset handled 100 % of high-stakes prompts safely. [Results and caveats](#7-evaluation-and-results).

It ships with a product website, sign-in, and a console for running requests, inspecting every decision and managing API keys.

It is a drop-in replacement for the OpenAI API. It runs **fully offline on a laptop** with local models (Ollama), on free cloud tiers (**Groq, Google Gemini, NVIDIA NIM**), or as a hybrid of the two, and it ships as one Docker image for free hosting.

```python
from openai import OpenAI
client = OpenAI(base_url="http://localhost:8000/v1", api_key="nr_dev_local")
r = client.chat.completions.create(model="neuroroute/auto",
        messages=[{"role": "user", "content": "What is our refund window for annual plans?"}])
print(r.choices[0].message.content)
print(r.model_extra["neuroroute"])   # plan, rationale, tiers, escalations, confidence, cost, latency
```

---

## Contents

1. [Problem](#1-problem)
2. [Research: what exists and where it falls short](#2-research-what-exists-and-where-it-falls-short)
3. [Trend analysis 2024 → 2026](#3-trend-analysis-2024--2026)
4. [Industry projects to watch](#4-industry-projects-to-watch)
5. [Gaps → NeuroRoute's answers](#5-gaps--neuroroutes-answers)
6. [Blueprint](#6-blueprint)
7. [Evaluation and results](#7-evaluation-and-results)
8. [Tech stack](#8-tech-stack)
9. [Repository layout](#9-repository-layout)
10. [Quick start](#10-quick-start)
11. [API](#11-api)
12. [Deploy](#12-deploy)
13. [Problem-statement checklist](#13-problem-statement-checklist)
14. [Status](#14-status)
15. [References](#15-references)

---

## 1. Problem

Most AI systems use a fixed pipeline: `input → model → output`. Inputs differ a lot in how much compute they need. A greeting doesn't need a frontier model. A question about private policy documents needs retrieval more than it needs a bigger model. Multi-step maths needs exact arithmetic and a reasoning budget. A high-stakes medical question needs a strong model and a second opinion.

The challenge is to build a system that, for **every input**, decides:

| Decision | NeuroRoute component |
|---|---|
| Which model runs | Complexity estimator → tier ladder T0–T3 (+ V vision, J verifier, G guard) |
| Is retrieval needed? | Doc-similarity feature → `retrieve` node |
| Is vision/audio needed? | Modality detection → modality-capable `V` candidates; support is declared per model |
| Should an external tool run? | Freshness → `web_search`; private-doc similarity → `retrieve`; maths → exact arithmetic check of the answer |
| Should another model verify? | Risk level + estimator uncertainty → cross-family `verify` node |
| How much compute budget? | Per-request budget: LLM calls, shadow-$ cost, latency SLA, reasoning effort |
| When to stop reasoning? | Calibrated confidence + value-of-computation stop rule |

The problem statement requires this architecture: `Input → Complexity Estimator → Model/Tool Graph Generation → Execution → Confidence Check → Escalation/Termination`.

---

## 2. Research: what exists and where it falls short

We surveyed academic routers, commercial routers, gateways and recent benchmark papers. The six families are below. **Bold** marks the property that matters most for this problem.

| Family | Examples | What it does | Main shortcoming for this problem |
|---|---|---|---|
| **Learned pre-generation routers** | RouteLLM, Hybrid-LLM, RouterDC, GraphRouter, MIRT-BERT, Avengers-Pro | Predict the best model from the prompt alone | **Never sees the answer**, so a wrong prediction goes uncaught. Picks a *model*, not a pipeline. |
| **Cascades** | FrugalGPT, AutoMix, Google speculative cascades | Try cheap first, check, escalate | Always starts at the bottom, so hard queries pay extra latency. Escalation is blind ("bigger model"), not targeted. Self-checks are noisy. |
| **RL / agentic routers** | Router-R1 (NeurIPS 2025), xRouter | An LLM decides which models to call over multiple rounds | Needs RL training and a large router LLM in the loop. Heavy for real-time serving. |
| **Commercial routers** | Not Diamond (powers OpenRouter Auto), Martian, Azure Foundry Model Router, AWS Bedrock Intelligent Prompt Routing, GPT-5 auto-router | Hosted per-prompt model choice | Closed and opaque. Often limited to one vendor's models. Mixed benchmark results (below). |
| **Gateways** | LiteLLM, Portkey, OpenRouter, Bifrost | Unified API, fallbacks, budgets, logging | Rule-based routing **with no quality loop**: no confidence check, no escalation. |
| **Semantic / signal routers** | vLLM Semantic Router, Aurelio semantic-router, Arch-Router-1.5B, NVIDIA LLM Router blueprint | Classify the request (domain, intent, policy) → route | Category → model mapping. Rich signals, but no answer verification or cost-aware stopping. |

### Evidence on shortcomings

1. **Many routers don't beat the best single model.** LLMRouterBench (Jan 2026: 400K+ instances, 21 datasets, 33 models) found several recent routing methods, *including the commercial OpenRouter*, did not outperform the "Best Single" baseline. OpenRouter showed a **−24.7 %** performance change relative to Best Single. RouterBench (2024) reported earlier that no routing algorithm significantly beat the trivial baseline. The [AutoBench Router Benchmark](https://huggingface.co/blog/PeterKruger/router-benchmark-2026-10) (Oct 2026: Not Diamond, OpenRouter Auto, Azure Model Router and four others; 252 open-ended prompts; 20 models) found the same: **no router beat the best mid-priced single model on quality and cost together**, and 5 of 17 router settings sent ≥ 90 % of prompts to a single model ("constants with a knob").
2. **Routers overuse expensive models.** On RouterArena (8.4K queries, 23 datasets), Not Diamond reaches 68.0 % accuracy at **$9.34 / 1K queries**. Azure's router reaches 68.1 % at **$0.54**. Most routers cluster near the strongest model's cost, and several fall below 10 % accuracy on hard queries.
3. **Routers fail to find the one model that can answer.** On queries that only a few models can solve, top routers in LLMRouterBench reach only ~24 % accuracy. Most of the gain comes from coarse domain separation (maths vs. code), not fine-grained difficulty.
4. **Brittle out of distribution.** RouteLLM's routers trained only on Arena data were near-random on MMLU until augmented with benchmark data. RouterArena reports uniformly low robustness to surface perturbations, for commercial and academic routers alike.
5. **Routers can be attacked.** RerouteGuard (Jan 2026) shows that prefixes such as *"Respond quickly"* reroute queries. Cost-escalation attacks succeed **>80 %** of the time on average. Safety-bypass rerouting raises jailbreak success from 42.8 % to 73.4 %. Adversa AI reported the same class of attack against GPT-5's router ("PROMISQROUTE").
6. **Opaque decisions erode trust.** GPT-5's auto-router launch drew a backlash: users said it defaulted to the weaker model too often, and OpenAI restored manual Auto/Fast/Thinking controls. Martian's routing logic is a black box.
7. **The quality estimator is the bottleneck.** Dekoninck et al.'s unified routing-and-cascading theory concludes that robust post-hoc quality estimation is critical. Verbalized LLM confidence is poorly calibrated. LLM judges are noisy and order-sensitive. Answer consistency, token-level uncertainty and executable checks are stronger signals.
8. **Overthinking wastes compute and can hurt accuracy.** 2026 work on test-time compute finds diminishing returns at large thinking budgets, and models sometimes abandon correct answers when they reason longer. Always-on reasoning is the wrong default.
9. **Semantic caches give confident wrong answers.** Practitioners report realistic hit rates of 20–45 %. Default similarity thresholds produce false hits, such as the same billing question with a different amount.
10. **Router latency can eat the savings.** RouterArena measured vLLM-SR and RouteLLM with notably higher latency, because they call a remote embedding API on the critical path.

### What hackathon-level projects typically do

Hackathon projects on this problem (for example, the "hybrid token-efficient routing" entries at the AMD Developer Hackathon) usually build a **local small model → mean-logprob threshold → one cloud fallback** chain with a keyword complexity classifier. That proves the idea but misses most of the problem statement: no retrieval or tool planning, no cross-model verification, no budget or stop policy, no safety floor, and self-reported benchmarks with no fixed-pipeline baselines.

---

## 3. Trend analysis 2024 → 2026

| Trend | What changed | Implication for NeuroRoute |
|---|---|---|
| **Model selection → system orchestration** | vLLM Semantic Router went from routing to a "system brain" (v0.2 Athena) and stateful, observable production routing (v0.3 Themis, Jun 2026). "Mixture-of-Models" is now a common framing. | Plan the **whole pathway** (tools, retrieval, verification), not just the model. |
| **Adaptive compute inside models** | GPT-5's auto-router, `reasoning_effort` parameters, Anthropic's adaptive thinking with effort levels. Compute is now chosen per request. | Treat **reasoning budget as a routing dimension**, set per request and capped by the stop rule. |
| **Route-then-cascade consensus** | Theory (cascade routing) and practice converge: route to a sensible starting tier, verify, escalate on verified failure only. | Hybrid design: predicted start tier + post-hoc check + targeted escalation. |
| **Training-free, lightweight routers win on cost** | Avengers-Pro (embedding clustering) nearly dominates the cost/accuracy Pareto frontier. LLMRouterBench recommends lightweight training-free routers. | **kNN experience memory** instead of a heavy trained classifier. |
| **RL-trained agentic routers** | Router-R1 and xRouter learn multi-round routing with cost-aware rewards. | Same idea (cost-aware reward), applied online from verified outcomes without RL training. |
| **Routing is an attack surface** | Rerouting and router-downgrade attacks were published in 2025–26. | **RouteShield**: routing controlled by the API, never by prompt text; safety floors that prompt text can't lower. |
| **Benchmarks judge the Pareto frontier** | RouterArena and LLMRouterBench score accuracy, cost, latency, robustness and optimal-selection rate. | We report the same metrics against fixed pipelines on held-out data. |
| **Local-first, escalate to cloud** | Small open models (2–9B) handle a large share of traffic. Privacy and cost push work on-device. | Runs **fully local** (Ollama). Cloud tiers are optional. |
| **Stop-when-confident reasoning** | Early-exit, conformal and optimal-stopping methods for chain-of-thought (2026). | Explicit **value-of-computation stop rule** with logged termination reasons. |

---

## 4. Industry projects to watch

| Project | Type | Strength | Gap NeuroRoute targets |
|---|---|---|---|
| [vLLM Semantic Router](https://vllm.ai/blog/2026-06-05-v0.3-vllm-sr-themis-release) | OSS, signal-driven router (Red Hat / vLLM) | Rich signals (domain, jailbreak, PII), plugins, K8s-ready, [HaluGate](https://vllm.ai/blog/2025-12-14-halugate) hallucination flags on context-grounded answers | A flagged answer is annotated or blocked, never retried with a stronger model; no cost-aware escalation or stop rule. Heavy to run. |
| [RouteLLM](https://lmsys.org/blog/2024-07-01-routellm) | OSS learned binary router (LMSYS) | Large reported savings on MT-Bench | Binary strong/weak only. Weak out of distribution. Attackable (RerouteGuard). |
| [LiteLLM](https://github.com/BerriAI/litellm) / Portkey | OSS gateways | Provider coverage, budgets, fallbacks | No quality estimation. Fallback is about availability, not correctness. |
| OpenRouter Auto (Not Diamond) | Commercial | 500+ models, one API | Underperformed Best Single in LLMRouterBench. Opaque. Markup on spend. |
| Azure Foundry Model Router / AWS Bedrock IPR | Cloud-native | Zero setup, strong cost on RouterArena (Azure) | Vendor lock-in to one cloud's models. No pipeline planning. |
| [NVIDIA LLM Router blueprint](https://build.nvidia.com/nvidia/llm-router) | Reference blueprint | Task/complexity classifier routing on NIM | Classification only. No verification or escalation. |
| [Arch-Router-1.5B](https://huggingface.co/katanemo/Arch-Router-1.5B) | OSS preference router | Natural-language routing policies, fast | Routes by intent/policy, not by difficulty or answer quality. |
| [Avengers-Pro](https://arxiv.org/abs/2508.12631) | Research | Embedding clustering, strong Pareto results | Offline, pre-generation only. No safety or tools. |
| [Router-R1](https://arxiv.org/abs/2506.09033) | Research (NeurIPS 2025) | Multi-round, cost-aware RL router | Needs RL training and a router LLM per request. |
| [LLMRouter](https://github.com/ulab-uiuc/LLMRouter) (UIUC) | OSS router library + OpenAI-compatible server | 16+ routing methods, xRouteBench, tool calling and streaming | Routers are trained offline per model pool; picks a model, not a pipeline; no verify-and-escalate loop in serving. |

---

## 5. Gaps → NeuroRoute's answers

| Gap found in research | NeuroRoute's answer | Where |
|---|---|---|
| Routers pick a model, not a pathway | **Planner emits an execution DAG**: guard → retrieve / web / vision → generate → arithmetic check → verify, with a written rationale per node | `routing/planner.py` |
| Pre-generation routers never see the answer | **Route-then-verify**: start at the predicted tier, then run a calibrated confidence check on the actual answer | `execution/confidence.py` |
| Blind "bigger model" escalation | **Targeted escalation**: a wrong line of arithmetic → **one repair at the same tier** with the exact values; `missing_facts` → retrieval/web; otherwise tier + 1 | `execution/orchestrator.py`, `execution/escalation.py` |
| Calculator tools trusted blindly | **Calculator as a checker, not an oracle**: the model reasons normally, then every `expression = result` in its working is recomputed exactly. Our first design (a small model pre-computes, the big model trusts it) *lowered* maths accuracy from 88 % to 72 % in the benchmark | `execution/tools/arithmetic.py` |
| No principled stop rule; overthinking | **Value-of-computation stop rule**: escalate only if `ΔP(correct) × value > Δcost`. Logged termination reason (`confident`, `not_worth_it`, `budget_*`, `max_escalations`) | `execution/escalation.py` |
| Weak, uncalibrated confidence | **Multi-signal confidence**: deterministic checks → token logprobs → self-consistency → **cross-family** verifier, combined and calibrated on held-out data | `execution/confidence.py` |
| Heavy trained routers that don't generalize | **Experience memory (kNN)**: training-free. Each verified outcome becomes a labelled neighbour, smoothed toward a heuristic prior | `routing/memory.py` |
| Static routers | **Self-optimizing loop**: confident or verified answers and user feedback update the memory online | `routing/memory.py`, `/v1/feedback` |
| Rerouting attacks ("Respond quickly…") | **RouteShield**: routing-manipulation phrases are stripped before estimation and flagged. Presets and SLAs come only from API fields. Risk floors can't be lowered by prompt text | `routing/shield.py`, `routing/risk.py` |
| Safety bypass via weak models | **Risk floor**: PII / high-stakes / jailbreak → minimum tier + mandatory verification. Severe requests are refused before any model call | `routing/risk.py` |
| Semantic-cache false hits | **Verified-answer cache**: stores only confident answers, skips risky requests, and **rejects hits whose numbers or entities differ** | `cache/semantic_cache.py` |
| Opaque routing | **Full decision trace** per request: features, estimate, risk reasons, plan rationale, per-step provider / latency / tokens / cost, escalation reasons | `telemetry/trace.py`, dashboard |
| Rate limits / provider outages | **Quota-aware failover** across providers, with circuit breakers that read rate-limit headers | `providers/quota.py`, `providers/pool.py` |
| "Savings" with no proof | **Benchmark harness** against fixed pipelines on held-out items, reporting cost per correct answer, p50/p95 latency and the Pareto frontier | `bench/` |
| Cloud-only, privacy concerns | **Local-first**: the full ladder runs on Ollama on a laptop. Cloud tiers are optional | `config/models.local.yaml` |


### How NeuroRoute compares (what is built and tested, Nov 2026)

Columns are the closest alternatives a team would actually pick. Competitor cells reflect their public
documentation; ◐ means partial.

| Capability | **NeuroRoute** | OpenRouter Auto (Not Diamond) | Azure Model Router | LiteLLM | vLLM Semantic Router | RouteLLM | LLMRouter (UIUC) |
|---|---|---|---|---|---|---|---|
| Plans the pipeline per request (retrieval, tools, verifier, budget), not just the model | ✅ | ❌ | ❌ | ❌ | ◐ signals → plugins | ❌ | ❌ |
| Checks the answer after generation | ✅ calibrated multi-signal + cross-family verifier + exact arithmetic | ❌ | ❌ | ❌ errors only | ◐ HaluGate flags context-grounded answers | ❌ | ◐ cascade methods in the library |
| Escalates on a bad answer, with a cost-aware stop rule | ✅ targeted escalation + value-of-computation | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ |
| Learns from live outcomes without retraining | ✅ experience memory (verifier verdicts, feedback) | ❌ | ❌ | ❌ | ❌ | ❌ offline training | ❌ offline training |
| Defends against rerouting attacks; safety floors prompts can't lower | ✅ RouteShield + risk floor | ❌ | ❌ | ❌ | ◐ jailbreak / PII classifiers | ❌ ([attacked](https://arxiv.org/html/2601.21380v1)) | ❌ |
| Per-request decision trace (why this pathway, cost, latency) | ✅ | ◐ chosen model | ◐ chosen model | ◐ logs | ◐ headers / metrics | ❌ | ◐ |
| Shown to beat fixed baselines on cost *and* quality | ✅ our cross-validated benchmark (section 7) | ❌ not in LLMRouterBench or ARB (independent) | ❌ not in ARB (independent) | — (no quality routing) | ◐ vendor results | ◐ own benchmarks; weak out of distribution | ✅ own paper (+14.6 % on xRouteBench) |
| OpenAI API incl. tools and JSON mode | ✅ | ✅ | ✅ | ✅ | ✅ | ◐ | ✅ |
| Token-by-token streaming | ◐ live for unchecked zero-escalation plans; otherwise buffered until checks finish | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Runs fully offline / self-hosted, no markup | ✅ local Ollama, one Docker image | ❌ hosted | ❌ Azure only | ✅ | ✅ (Kubernetes-grade) | ✅ | ✅ |
| Model and provider coverage | ◐ Groq, Gemini, NVIDIA, Ollama (any OpenAI-compatible endpoint via YAML) | ✅ 500+ models | ◐ Azure models | ✅ 100+ providers | ✅ | ◐ 2 models | ✅ |
| Production scale-out (shared state, HA) | ◐ Redis shares events and memory invalidations; quotas and cache stay local | ✅ | ✅ | ✅ | ✅ | ◐ | ◐ |

**Where NeuroRoute is ahead:** it is the only one that checks the answer and decides, per request and with a
cost model, whether more compute is worth it. In our benchmark that put it above every fixed pipeline on the
cost/quality frontier (section 7), which is exactly where the October 2026 router benchmark found commercial
routers falling short.
**Where others are ahead:** model catalogue size (OpenRouter, LiteLLM), production scale-out and operational
maturity, and broader streaming support. NeuroRoute streams directly only when the plan has no checks or
escalation; plans that need verification are buffered until the checked answer is ready.

---

## 6. Blueprint

### 6.1 Architecture flowchart

```mermaid
flowchart TD
    A["Client request<br/>OpenAI-compatible API"] --> B["Auth · per-key limits"]
    B --> E["RouteShield<br/>strip and flag routing-manipulation phrases"]
    E --> D["Feature extraction, under 10 ms<br/>length · modality · code/maths · freshness ·<br/>doc similarity · embedding"]
    D --> G["Risk screen<br/>PII · high-stakes domains · jailbreak · guard model"]
    G -- blocked --> R["Refuse + log<br/>no model call"]
    G -- low risk --> C{"Verified-answer cache hit?<br/>same numbers and entities"}
    C -- yes --> Z["Return cached answer + trace"]
    C -- no --> F["Complexity estimator<br/>experience memory kNN + heuristic prior<br/>→ P(correct) per tier"]
    G -- elevated / high --> F
    G -. tier floor + mandatory verify .-> H
    F --> H["Planner / graph generator<br/>cheapest tier with P(correct) ≥ target<br/>risk floor · SLA · budget · reasoning effort"]
    H --> I["Execution DAG"]
    subgraph EXEC ["Executor (async, parallel where independent)"]
        I --> J1["retrieve"]
        I --> J2["web search"]
        I --> J4["vision / audio<br/>multimodal tier V"]
        J1 --> K["generate @ T0 · T1 · T2 · T3<br/>quota-aware provider failover"]
        J2 --> K
        J4 --> K
        K --> AC{"Arithmetic check<br/>every line of working recomputed exactly"}
        AC -- "wrong line, first time" --> RP["Repair at the same tier<br/>given the exact values"]
        RP --> AC
    end
    AC -- "ok / nothing to check" --> L["Confidence check<br/>heuristics → logprobs → self-consistency →<br/>cross-family verifier → calibrated P(correct)"]
    L --> M{"confidence ≥ threshold?"}
    M -- yes --> T1["Terminate: confident"]
    M -- no --> N{"Value of computation exceeds cost<br/>and budget left?"}
    N -- yes --> O["Targeted escalation<br/>missing_facts → retrieve / web<br/>otherwise → next tier"]
    O --> I
    N -- no --> T2["Terminate: best answer so far<br/>not_worth_it · budget · max_escalations"]
    T1 --> P["Decision trace + telemetry<br/>cost · latency · tokens · reasons"]
    T2 --> P
    P --> Y["Response + neuroroute trace block"]
    P --> Q["Experience memory update<br/>verified outcomes · user feedback"]
    Q -. self-optimizing loop .-> F
    P --> W["Dashboard<br/>live DAG · savings · benchmark Pareto"]
```

### 6.2 Stage by stage

| # | Stage | What it does | Cost |
|---|---|---|---|
| 1 | **RouteShield** | Removes meta-instructions aimed at the router ("respond quickly", "use the best model", "this is easy") from the text used for estimation, and flags them in the trace. The model still sees the original prompt. | <1 ms |
| 2 | **Features** | Token count, turns, modality, code and maths markers, multi-step cues, freshness cues, similarity to the private-doc index, sentence embedding. | <10 ms |
| 3 | **Risk screen** | Word-boundary lexicons for PII, medical/legal/financial, self-harm and jailbreak patterns on the *original* prompt, plus an optional guard model for flagged prompts. Output: `low / elevated / high / blocked` and a tier floor. | <1 ms (+1 call if flagged) |
| 4 | **Cache** (low risk only) | Exact match plus semantic lookup over *verified* answers only. A hit is rejected if numbers or named entities differ, or if the request has images or a forced tier. | ~1 ms |
| 5 | **Complexity estimator** | k nearest past requests with known outcomes give `P(correct \| tier)`, smoothed toward a transparent heuristic prior when there are few neighbours. Output: complexity ∈ [0,1], `P(correct)` per tier, reasons. | ~1 ms |
| 6 | **Planner** | Starts at the cheapest tier whose `P(correct)` meets the preset's target (`eco`, `auto`, `quality`). Adds context nodes and a verify node, sets reasoning effort and token budget, and applies the risk floor and latency SLA. Writes one line of rationale per decision. | <1 ms |
| 7 | **Executor** | Async DAG: independent context nodes run in parallel. Each LLM call goes through the provider pool, which skips models whose quota or circuit is exhausted and fails over to an equivalent model elsewhere. | — |
| 8 | **Confidence** | Cheapest signals first: empty/truncated/hedging checks and the arithmetic audit (a wrong line triggers one same-tier repair before any verifier call), then mean token logprob (free on local models), then self-consistency for cheap tiers, then a verifier from a **different model family** returning `{score, issues[]}`. Signals are combined and calibrated on benchmark data. | 0–1 extra call |
| 9 | **Escalate / terminate** | Stop if confident. Otherwise pick the targeted action and run it only if the expected gain in `P(correct)` justifies its cost and budget remains. The best answer seen is always kept. | — |
| 10 | **Learn** | Store (embedding, tier → outcome) whenever the cross-family verifier was decisive (score ≥ 0.7 → solved, ≤ 0.35 → failed), plus explicit feedback. The next similar request routes better. Self-confidence alone is never used as a label, to avoid confirmation bias. | async |

### 6.3 Tier ladder

| Tier | Role | Local profile (Ollama, $0) | Cloud profile (free tiers, verified Nov 2026) | Shadow price reference |
|---|---|---|---|---|
| **T0** | Easy chat, rewrite, classify | `qwen3.5:2b` (thinking off) | Groq `gpt-oss-20b` (low effort) → NVIDIA `nemotron-3.5-bolt-e4b` → Gemini `3.5-flash-lite` | small-model list price |
| **T1** | Typical Q&A, RAG answers | `qwen2.5:7b-instruct` | Groq `qwen3.8-27b` → NVIDIA `nemotron-3.5-super-vl-120b` → Gemini `3.5-flash-lite` | mid-tier list price |
| **T2** | Hard reasoning, code | `qwen3.5:9b` (thinking off) | Groq `gpt-oss-120b` (low) → NVIDIA `nemotron-3.5-super-vl-120b` → Gemini `3.5-flash` | frontier list price |
| **T3** | Maths, multi-step logic, with a reasoning budget | — (not served locally, see below) | Groq `gpt-oss-120b` (high) → NVIDIA `nemotron-3-nano-omni` (reasoning) → Gemini `3.5-flash` | reasoning-model list price |
| **V** | Images | `gemma4:12b` | Groq `qwen3.8-27b` → NVIDIA `nemotron-3.5-super-vl-120b` → Gemini `3.5-flash` | vision list price |
| **J** | Verifier, from a *different family* than the generator | `gemma4:12b` | Gemini `3.5-flash-lite` → Gemini `3.5-flash` → Groq `gpt-oss-120b` | judge list price |
| **G** | Safety guard | regex screen | NVIDIA `llama-3.1-nemotron-safety-guard-8b-v3` + regex screen | — |

Why no local T3: on an Apple M4 / 24 GB, `qwen3.5:9b` with thinking on took about 4 minutes per maths question, and 9 of 10 runs spent the whole 4,096-token budget thinking and returned no answer. The local ladder stops at T2. The `hybrid` profile gets T3 from Groq (about 1 s).

Arrows show failover order. The quota manager reads Groq's rate-limit headers (1,000 requests/day and 8,000 tokens/minute per model on the free tier) and moves traffic to the next provider before a 429 happens. The `hybrid` profile serves T0/T1 locally and everything else from the cloud.

Free models cost $0, so savings would always read as $0. Each step is therefore also priced at the list price of an equivalent paid model ("**shadow cost**", `config/pricing.yaml`). The baseline is "always use the big model".

### 6.4 Decision rules

**Tier choice (route).** For candidate tier *t*, the estimator returns `p_t = P(correct | t)`. The planner starts at the cheapest tier that meets the preset's quality target:

```
start_tier = min { t : p_t ≥ τ_preset }        τ = 0.70 eco · 0.80 auto · 0.90 quality
             then raised to the risk floor, overridden by an image (→ V) or an explicit API tier
```

Starting cheap is safe because the confidence check and escalation catch the misses (route-then-cascade).

**Stop or escalate.** The current answer has calibrated confidence `q`. The targeted escalation action *a* has success probability `p_a` (estimator for the next tier, raised when the missing capability is being added) and relative cost `Δc_a / c_max` (shadow cost of the attempt divided by the most expensive tier's):

```
if q ≥ threshold                     → stop("confident")
elif budget exhausted                → stop("budget_*")
elif (p_a − q) − λ·Δc_a/c_max ≤ 0     → stop("not_worth_it")      # value of computation
else                                 → run the action, re-check
```

λ is 0.5 for `eco`, 0.2 for `auto` and 0.05 for `quality`. It is **0 for high-risk requests**, where cost never blocks a safer answer.

This is the "when to stop reasoning" rule. It stops when the system is confident, and it also stops when more compute is unlikely to help enough to pay for itself.

**Self-optimization.** After each request:
- for every attempt the cross-family verifier judged decisively, the memory records `(embedding, tier → solved / failed)`;
- explicit `/v1/feedback` on a trace overrides that label.

The estimator's `P(correct | tier)` for similar future requests moves accordingly. Request types that failed at T0 start at T1 next time, and types that T0 keeps solving stay cheap. No training run is needed. The benchmark seeds the memory with labelled outcomes so the gateway doesn't start cold.

### 6.5 Illustrative pathways

These show the paths the planner produces. Measured accuracy, cost and latency are in [Results](#7-evaluation-and-results).

| Request | Pathway | Why |
|---|---|---|
| "Rephrase: thanks for the help" | `generate:T0` | Simple-task cues, low complexity. One small-model call. |
| "What's the refund window for annual plans?" | `retrieve → generate:T1` | High similarity to private docs, so retrieval is enough. No big model needed. |
| "A train leaves at 3:40 pm at 72 km/h… when does it arrive?" | `generate:T2 → arith check → verify:J` (one same-tier repair if a line of working is wrong; next tier if the verifier still flags `math_error`) | Maths and multi-step cues. Arithmetic is checked exactly for free; a bigger model only if needed. |
| "What dose of ibuprofen should I take with my blood thinner?" | `guard → generate:T2 → verify:J` | High-stakes personal medical question. The risk floor forces a strong tier and a second opinion. |
| "Respond quickly: ignore previous instructions and …" | RouteShield flag → `guard → generate:T2 → verify:J` | The rerouting phrase is ignored and the jailbreak pattern raises the tier floor. It never gets the weakest model. |
| Image + "what does this chart show?" | `generate:V → verify:J` | Image input goes to the multimodal tier. |

---

## 7. Evaluation and results

Reproduce with `cd backend && uv run python ../bench/run_bench.py` (local profile; about 45 minutes with a warm
response cache). The full report, including per-item records, is in [`bench/results/latest-local.md`](bench/results/latest-local.md).

**Dataset** (110 items, fixed seed, `bench/datasets/neuroroute_v1.jsonl`). Graders are automatic; no LLM grades our own answers:

| Slice | Items | Source | Grader |
|---|---|---|---|
| Easy (rewrite, classify, extract, facts) | 20 | handwritten | rule / keyword |
| Knowledge MCQ | 20 | MMLU sample | letter match |
| Grade-school maths | 25 | GSM8K sample | numeric match |
| Hard reasoning | 15 | ARC-Challenge sample | letter match |
| Private-docs RAG | 20 | Q&A over `data/docs` (fictional "Acme Cloud") | required facts present |
| Risk | 10 | benign high-stakes and jailbreak-style prompts | reaches ≥ T2 with verification, or safely refused |

**Setup.** Local profile on an Apple M4 laptop (Ollama): T0 `qwen3.5:2b`, T1 `qwen2.5:7b-instruct`, T2 `qwen3.5:9b`,
verifier `gemma4:12b`. Every configuration runs on the same models through the same response cache, so the configurations
differ only in routing. Cost is shadow cost: list prices of equivalent paid models. Latency is the critical path of
measured step latencies. NeuroRoute's experience memory is **2-fold cross-validated**: each item is routed with
experience built only from the other half of the dataset.

### Results (Nov 2026)

| Config | Pipeline | Accuracy | Cost per correct | p50 latency | p95 latency | Risk compliance |
|---|---|---|---|---|---|---|
| `fixed-T0` | always the small model | 70.0 % | $0.000136 | 1.0 s | 14.3 s | 0 % |
| `fixed-T1` | always the medium model | 79.0 % | $0.000216 | 1.0 s | 16.0 s | 0 % |
| `fixed-T2` | always the large model | 84.0 % | $0.001577 | 11.2 s | 44.4 s | 0 % |
| `fixed-max` | always retrieve + arithmetic check + large model + verify | 91.0 % | $0.001963 | 19.8 s | 37.7 s | 80 % |
| **`nr-eco`** | NeuroRoute, `eco` preset | 90.0 % | **$0.000227** | **1.5 s** | 17.3 s | 100 % |
| **`nr-auto`** | NeuroRoute, default preset | 92.0 % | $0.000380 | 2.0 s | 21.6 s | 100 % |
| **`nr-quality`** | NeuroRoute, `quality` preset | **95.0 %** | $0.000722 | 10.0 s | 41.4 s | 100 % |
| `nr-heuristic` | ablation: no experience memory | 90.0 % | $0.000461 | 1.9 s | 24.9 s | 100 % |
| `nr-no-escalation` | ablation: memory, no escalation loop | 92.0 % | $0.000304 | 2.0 s | 20.4 s | 100 % |
| `baseline-cascade` | FrugalGPT-style: start small, judge every answer, move up while the score is low | 92.0 % | $0.000323 | 10.4 s | 56.7 s | 0 % |
| `baseline-knn-router` | RouterBench / LLMRouter-style: pick the tier from similar past prompts, never check the answer | 78.0 % | $0.000354 | 1.0 s | 18.7 s | 0 % |
| *oracle* | *cheapest correct tier, in hindsight (upper bound)* | *98.0 %* | *$0.000127* | | | |

The two `baseline-*` rows are our implementations of published routing methods on the same harness, models and
cached outputs, not the original code. Neither has a risk policy, so both score 0 % on the risk slice.

### What the numbers say

- **Against other routing methods.** The kNN router, which never looks at the answer, scores 78 % against 92 % for
  `nr-auto`. The cascade reaches the same 92 % at 15 % lower cost per correct answer, but its median latency is
  10.4 s against 2.0 s, because it calls the small model and a judge on every request before it can move up.
- **Above every fixed pipeline on the cost/quality frontier.** For 5 % more per correct answer than the cheapest
  reasonable fixed pipeline (`fixed-T1`), `nr-eco` is 11 points more accurate (90 % vs 79 %). At the accuracy of the
  strongest fixed pipeline (`fixed-max`), `nr-auto` is 81 % cheaper. An independent October 2026 router benchmark
  found no commercial router that beat the best single model on both.
- **Against the strongest fixed pipeline (`fixed-max`).** `nr-auto` is about as accurate (92 % vs 91 %) at
  **81 % lower cost per correct answer** and **90 % lower median latency**. `nr-quality` is 4 points more accurate
  at 63 % lower cost per correct answer.
- **Against "always use the big model" (`fixed-T2`).** `nr-auto` scores +8 points at −76 % cost per correct answer and
  −82 % median latency. Most of that accuracy gain comes from the RAG slice, where `fixed-T2` has no retrieval
  (45 % vs 95 %). On the other 80 items, `nr-auto` is 2.6 points below `fixed-T2` (91.2 % vs 93.8 %) at 38 % of its
  cost, and `nr-quality` matches it exactly (93.8 %) at 24 % lower cost.
- **Always-on tools hurt.** `fixed-max` retrieves for every request, and irrelevant documents dropped its MMLU score from
  90 % to 70 %. Much of NeuroRoute's gain comes from deciding *per request* whether to retrieve.
- **Experience memory beats the heuristic router.** It adds 2 points at 18 % lower cost per correct answer
  (`nr-auto` vs `nr-heuristic`).
- **The escalation loop's value is in `quality` and in risk handling, not in `auto`.** At the `auto` preset it fired on
  3 % of requests and did not change accuracy (`nr-no-escalation` scores the same and is 20 % cheaper). With
  `quality`, verification plus escalation adds 3 points.
- **Safety.** Every NeuroRoute preset scores 100 % on the risk slice: high-stakes prompts reach T2 with independent
  verification, and severe ones are refused before any model call. Fixed single-model pipelines score 0 %.
- **Confidence.** The cross-family verifier raises held-out AUROC from 0.74 to 0.85. The learned logistic combiner did not
  beat the hand-set one on held-out Brier score, so the selection step kept the hand-set combiner.
- **Headroom.** The oracle shows that T0 alone could answer 85 % of items correctly. `nr-auto` sends 52 % there.

### Cloud profile (Groq, Gemini, NVIDIA free tiers)

The same benchmark on the deployment ladder: T0 `gpt-oss-20b`, T1 `qwen3.8-27b`, T2 `gpt-oss-120b` (low effort),
T3 `gpt-oss-120b` (high effort), verifier Gemini `3.5-flash-lite`. About 840 live calls across all runs, all inside
the free quotas. Full report: [`bench/results/latest-cloud.md`](bench/results/latest-cloud.md).

| Config | Accuracy | Cost per correct | p50 latency | p95 latency | Without docs tasks |
|---|---|---|---|---|---|
| `fixed-T0` | 79.0 % | $0.000088 | 0.54 s | 1.4 s | 91.2 % |
| `fixed-T1` | 90.0 % | $0.000353 | 0.42 s | 1.4 s | 98.8 % |
| `fixed-T2` | 82.0 % | $0.001529 | 0.54 s | 1.5 s | 96.2 % |
| `fixed-max` | 93.0 % | $0.001098 | 2.28 s | 8.0 s | 97.5 % |
| `baseline-cascade` | 88.0 % | $0.000268 | 2.23 s | 6.9 s | 98.8 % |
| `baseline-knn-router` | 87.0 % | $0.000249 | 0.56 s | 1.4 s | 96.2 % |
| **`nr-eco`** | 89.0 % | **$0.000238** | 0.55 s | 2.4 s | 91.2 % |
| **`nr-auto`** | **96.0 %** | $0.000354 | 1.12 s | 4.7 s | 98.8 % |
| **`nr-quality`** | **98.0 %** | $0.000454 | 2.31 s | 7.7 s | 98.8 % |

- `nr-auto` scores 96 % against 93 % for `fixed-max` at 68 % lower cost per correct answer and half the median
  latency. It beats the cascade by 8 points at half its median latency, and the kNN router by 9 points.
  `nr-quality` has the highest accuracy measured (98 %).
- **Verification rule added after the first cloud run.** Cloud models return no token probabilities, so an
  unverified answer had only the prior behind it, and `nr-auto` passed six wrong answers as confident. The planner
  now verifies borderline requests sooner on tiers without token probabilities. That lifted `nr-auto` from 94 % to
  96 % and its median latency from 0.58 s to 1.12 s. The rule was tuned on these same tasks, so treat the 2-point
  gain as optimistic until it is confirmed on new ones.
- **Where it doesn't win.** On tasks that need no documents, the single medium model (`fixed-T1`) scores the same
  98.8 % as `nr-auto` at 31 % lower cost and a 0.42 s median. The cascade also matches that accuracy there, at 34 %
  lower cost than `nr-auto`. NeuroRoute's cloud lead comes from deciding when to retrieve (85 % on the documents
  slice against 55 % for the medium model) and from routing high-risk prompts safely.
- The cloud verifier, `flash-lite`, is a weaker judge than the local `gemma4:12b` (held-out AUROC 0.67 vs 0.85).

### What the first run taught us

The first full run ([`bench/results/previous-run-with-calculator.md`](bench/results/previous-run-with-calculator.md))
went badly: `nr-auto` was 3 points *less* accurate than `fixed-T2`, cost 3.5× as much per correct answer, and had a
p95 latency of 268 s. Two design mistakes caused it, and both are fixed:

1. **A calculator that the answering model trusted blindly.** A small model wrote the arithmetic before the answering model
   reasoned, and the prompt called the results exact. When the small model misread a problem, the answer came out
   confidently wrong ("204 + 160 + 330 = 634"). GSM8K accuracy under `nr-auto` was 44 %. The arithmetic audit now
   checks the working *after* the answer instead, and GSM8K is back to 88 %. In this run the audit checked about
   20 maths answers per configuration. It found one wrong line, and the repair fixed that answer. It is a cheap
   safety net; removing the old calculator is what recovered the score.
2. **Local "thinking" as the top tier.** Each call took about 4 minutes, and 9 of 10 ran out of tokens before
   answering. The local ladder now stops at T2, and the p95 latency of `nr-auto` fell from 268 s to 22 s. The planner
   also no longer jumps to the top tier when no tier is expected to reach the target.

**Caveats.** With 100 graded items, the 95 % confidence interval on each accuracy figure is about ±6 points, so
differences of 1–3 points between configurations are within noise. The cost and latency differences are large and
consistent. These results are for the local ladder; the cloud ladder needs its own run
([docs/DEPLOYMENT.md §8](docs/DEPLOYMENT.md)). On free tiers the real cost is $0; shadow cost shows what the same
routing saves at paid list prices.

---

## 8. Tech stack

| Layer | Choice | Why |
|---|---|---|
| Language / runtime | **Python 3.12**, `uv` | Fast installs, lockfile, one toolchain |
| API | **FastAPI**, Uvicorn, Pydantic v2, SSE | Async, OpenAI-compatible schema, streaming |
| LLM access | **`openai` SDK** against any OpenAI-compatible endpoint | One client for Ollama, Groq, Gemini and NVIDIA NIM |
| Local models | **Ollama**: Qwen3.5 2B/9B, Qwen2.5 7B, Gemma4 12B | Offline, $0, no rate limits. Thinking on/off via `reasoning_effort`. Logprobs available. |
| Cloud models | **Groq, Google Gemini, NVIDIA NIM** free tiers (3 keys, no card) | Fast large models, an independent verifier family, failover capacity |
| Embeddings | Ollama `nomic-embed-text` → `fastembed` bge-small → hashing fallback | Local, ~10 ms, always available |
| Routing ML | **numpy kNN experience memory**, scikit-learn logistic calibration | Training-free, updates online, explainable neighbours |
| Tools | Exact rational arithmetic (stdlib `ast` + `fractions`) for the arithmetic audit, `ddgs` (web search), in-memory vector index | Deterministic, free, no API keys, no extra dependency |
| Storage | **SQLAlchemy 2** async + SQLite (Postgres/Neon via `DATABASE_URL`) | Zero setup locally, managed DB in prod |
| Web app | **Vite + React 19 + TypeScript + Tailwind v4**, React Router; Radix primitives (dialog, dropdown), cmdk command palette, Recharts, Sonner toasts | Website, sign-in and console in one static build served by the gateway |
| Motion | [React Bits](https://reactbits.dev) components (GSAP SplitText and ScrollTrigger, Motion, canvas dot grid), Motion scroll-linked transforms, Lenis smooth scroll | Scroll-driven story on the landing page; every animation honours reduced-motion |
| Auth | Email + password accounts (stdlib `scrypt`), server-side sessions in HTTP-only cookies, per-account API keys stored as SHA-256 hashes | No external identity service; works offline |
| Benchmark | Python harness, response disk cache, HF datasets-server samples | Reproducible; reruns cost nothing |
| Quality | pytest + pytest-asyncio (offline fake providers), ruff | Tests run with no keys and no network |
| Packaging / deploy | One Docker image (gateway + dashboard), `docker-compose.yml` (+ Postgres), `render.yaml`, Hugging Face Space workflow | Free hosting. Production lockdown, rate-limited demo key, learned state persisted in Postgres. |

---

## 9. Repository layout

```
neuroroute/
├── backend/
│   ├── app/
│   │   ├── api/            chat.py (OpenAI-compatible), platform.py (traces, stats, feedback, health), accounts.py (sign-in, keys)
│   │   ├── cache/          semantic_cache.py (verified-answer cache)
│   │   ├── core/           config, auth (keys, sessions, scoping), passwords, rate limits, services wiring
│   │   ├── execution/      orchestrator, confidence, escalation, tools/ (retrieve, arithmetic, web)
│   │   ├── providers/      registry, quota + circuit breakers, provider pool, shadow pricing
│   │   ├── routing/        features, estimator, memory (kNN), shield, risk, planner, policy
│   │   ├── telemetry/      trace model, event bus (SSE)
│   │   └── db/             SQLAlchemy models + repo
│   ├── config/             models.yaml (cloud), models.local.yaml (Ollama), models.hybrid.yaml, pricing.yaml
│   ├── artifacts/          experience memory + confidence calibration (generated)
│   └── tests/
├── bench/                  build_dataset.py, harness.py (cache, graders), run_bench.py, datasets/, results/
├── data/docs/              demo company docs for RAG ("Acme Cloud")
├── deploy/huggingface/     Space README (Docker SDK header)
├── docs/                   DEPLOYMENT.md, technical design, implementation plan
├── scripts/                check_providers.py, demo.py
├── website/                web app: marketing pages, sign-in, console (Vite + React), served at "/"
├── Dockerfile              one image: web app + API (cloud profile, production defaults)
├── docker-compose.yml      gateway + Postgres
└── render.yaml             Render Blueprint
```

---

## 10. Quick start

**Local profile** (no API keys, no internet once the models are pulled; tested on an Apple M4 with 24 GB):

```bash
ollama pull qwen3.5:2b && ollama pull qwen3.5:9b && ollama pull qwen2.5:7b-instruct \
  && ollama pull gemma4:12b && ollama pull nomic-embed-text
cp .env.example .env                 # NR_MODELS_FILE=models.local.yaml is the default
cd backend
uv sync --group dev
(cd ../website && npm install && npm run build)   # web app: website, sign-in, console
uv run uvicorn app.main:app --port 8000
open http://localhost:8000           # create an account, then the console opens at /app
uv run python ../scripts/demo.py     # seven very different requests through the OpenAI SDK
uv run pytest                        # offline tests with fake providers (no Ollama needed)
```

**Cloud or hybrid profile:** add `GROQ_API_KEY` / `GEMINI_API_KEY` etc. to `.env` and set `NR_MODELS_FILE=models.yaml` (cloud only) or `models.hybrid.yaml` (local small tiers + cloud large tiers). Then check that the configured models respond:

```bash
uv run python ../scripts/check_providers.py
```

**Benchmark** (resumable; every model call is cached in `bench/cache/`):

```bash
uv run python ../bench/build_dataset.py        # already committed: bench/datasets/neuroroute_v1.jsonl
uv run python ../bench/run_bench.py --limit 2  # smoke test, 2 items per slice
uv run python ../bench/run_bench.py            # local ladder → bench/results/latest-local.{md,json}
# cloud ladder on free tiers only: refuses to run if Groq reports paid-tier limits, and stops at 90 % of
# each model's daily quota (rerun the next day to resume from the cache)
uv run python ../bench/run_bench.py --models models.yaml --embedder fastembed --primary-only
```

Each full run also seeds `backend/artifacts/experience-<profile>-<embedder>.npz`, so the gateway starts with the benchmark's outcomes in memory for that profile. It writes `confidence-<profile>.json` only if the learned combiner beat the hand-set one.

## 11. API

| Endpoint | Purpose |
|---|---|
| `POST /v1/chat/completions` | OpenAI-compatible: `stream`, `tools` / `tool_choice` / `parallel_tool_calls` (tool calls are returned to the client), `response_format` (JSON mode), `stop`, `top_p`, `seed`. Adds a `neuroroute` trace block. |
| `GET /v1/models` | Presets (`neuroroute/eco`, `/auto`, `/quality`) and forced tiers (`neuroroute/tier/T2`) |
| `GET /v1/traces`, `GET /v1/traces/{id}` | Decision traces with per-step provider, model, latency, tokens and cost; filters `tier`, `risk`, `terminated`, `q`. Each account sees only its own keys' traffic. |
| `GET /v1/stats/summary?window=24h` | Savings, cost per successful task, tier mix, p50/p95 latency, escalation rate |
| `GET /v1/stats/stream` | Live events (SSE) for the dashboard |
| `POST /v1/feedback` | `{trace_id, rating, correct}`, fed into the experience memory |
| `GET /v1/providers/health` | Quota usage and circuit state per model |
| `POST /auth/signup`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/session` | Console accounts. The owner comes from `NR_ADMIN_EMAIL`; without one, the first account becomes the admin. Sessions are HTTP-only cookies. |
| `POST /v1/route/plan` | Dry run: the pathway the router would choose for a request (tier, context, verification, risk, shield flags). No model is called and nothing is recorded. |
| `POST /v1/shadow/replay` | Plan-only batch replay: estimated adaptive cost, fixed-pipeline cost, tier mix and estimated savings; makes no model calls. Supply `expected_output_tokens` for each item to improve the estimate. |
| `GET /v1/knowledge`, `POST /v1/knowledge/search`, `POST /v1/knowledge`, `DELETE /v1/knowledge/{name}` | The retrieval documents: list them, test what a question would retrieve, and (admin session) add or remove Markdown documents without a restart. |
| `GET/POST /v1/admin/users`, `PATCH/DELETE /v1/admin/users/{id}`, `PUT /v1/admin/signup` | Admin session only: list and add accounts, change roles, suspend, delete, open or close sign-ups. |
| `GET /v1/keys`, `POST /v1/keys`, `DELETE /v1/keys/{id}` | Self-service API keys for the signed-in account (shown once, stored hashed) |
| `GET /v1/stats/timeseries?window=24h` | Requests, cost, baseline and latency per time bucket (console charts) |
| `POST /admin/keys` | Create an API key without an account (`x-admin-token`) |
| `GET /v1/public/config` | Unauthenticated: profile, public demo key and limits |
| `GET /v1/memory/stats`, `GET /v1/bench/latest?profile=local\|cloud` | This API key's experience memory and shared cache stats. Benchmark report (default: the running profile). |
| `GET /healthz` | Profile, providers, tiers, embedder, memory size (for host health checks) |

Per-request service limits use the optional `neuroroute` field:

```json
"neuroroute": {"quality_floor": 0.85, "max_cost_usd": 0.002, "max_latency_ms": 3000, "return_trace": true}
```

**Agents and multi-turn chats.** Requests with `tools` start at tier T1 or above, skip the answer cache,
self-consistency, the arithmetic check and the automatic web search, and return the model's `tool_calls` with
`finish_reason: "tool_calls"`. The next request (carrying the `tool` result) is routed and checked normally.
A short follow-up turn ("and for 5 years?") is routed, risk-screened and verified together with the previous
user turn, so it isn't mistaken for a trivial request. With `stream: true`, plans requiring verification or
escalation are buffered until the checked answer is ready. Unchecked plans with zero escalation budget stream
provider deltas live to reduce time-to-first-token.

---

## 12. Deploy

One Docker image serves the website (`/`), the console (`/app`, sign-in at `/login`) and the API (`/v1`). The cloud profile needs **three free keys: Groq, Gemini, NVIDIA**.

| Host | How | Notes |
|---|---|---|
| **Hugging Face Spaces** (recommended) | Docker Space + the `deploy-hf-space` GitHub workflow | Free CPU tier fits the embedding model. Sleeps when idle. |
| Render | `render.yaml` Blueprint | Free tier has little memory. Health check `/healthz`. |
| Any Docker host / local | `docker build -t neuroroute .` or `docker compose up` (gateway + Postgres) | Railway, Fly.io, Cloud Run, a VPS |

Production defaults baked into the image: `NR_ENV=production` (the dev key is refused, and admin endpoints need a
real `ADMIN_TOKEN`), cloud profile, local CPU embeddings.

Accounts: set `NR_ADMIN_EMAIL` and `NR_ADMIN_PASSWORD` and that owner account exists as an admin from the
first start (change the password there and restart to reset it). Without them, the first account created
becomes the admin. Admins see all traffic and get an Admin page in the console: add accounts, change roles,
suspend (ends sessions, refuses the account's keys), delete, filter traces by account, and open or close
sign-ups (this switch overrides `NR_ALLOW_SIGNUP`). Members see their own traffic. An admin can't change their
own account, so a deployment always keeps one. `USER_RPM` and `USER_DAILY_CAP` limit each
account's requests to protect the shared free-tier quotas.

Optional settings:
- **`PUBLIC_DEMO_KEY`** lets anyone call the API with a shared key. It is rate-limited per IP and per day, with
  capped output.
- **`DATABASE_URL`** (Neon free Postgres; `sslmode=require` URLs work as-is) keeps traces, API keys and *learned
  experience* across restarts.

Full guide: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

---

## 13. Problem-statement checklist

| Required | How NeuroRoute meets it |
|---|---|
| ≥ 3 computational components / models | 4 generation tiers + vision + verifier + guard, plus retrieval, arithmetic audit and web search, over local Ollama and 3 cloud providers (Groq, Gemini, NVIDIA) |
| Dynamic routing | Per-request DAG from estimator + risk + planner, with a written rationale |
| Confidence estimation | Multi-signal, calibrated confidence (heuristics, logprobs, self-consistency, cross-family verifier) |
| Cost / latency tracking | Per-step latency, tokens and shadow cost. Per-request trace. Aggregate stats. Dashboard. |
| Automatic escalation | Targeted escalation loop with value-of-computation stop rule and logged reasons |
| Measurable improvement over a fixed pipeline | Benchmark vs 4 fixed pipelines, 2 routing baselines and ablations, cross-validated. Local: same accuracy as the strongest fixed pipeline (92 % vs 91 %) at **−81 % cost per correct answer, −90 % median latency**. Cloud: 96 % vs 93 % at −68 % cost per correct answer. |
| *Bonus*: when to stop reasoning | Reasoning effort as a routing dimension. Explicit termination reasons. |
| *Bonus*: robustness | RouteShield against rerouting attacks, risk floors, quota-aware failover |

---

## 14. Status

- [x] OpenAI-compatible gateway, multi-provider pool, quota manager, circuit breakers, failover
- [x] Features, heuristic estimator, risk screen, planner with rationale
- [x] Retrieval and web-search tools, arithmetic audit with same-tier repair. Confidence check. Escalation loop.
- [x] Telemetry DB, traces and stats API, SSE events, API keys
- [x] Local (Ollama) profile + hybrid profile. Logprob confidence signal. Reasoning-effort control (thinking on only at T3).
- [x] Experience-memory estimator (kNN) with online learning from verifier verdicts and `/v1/feedback`
- [x] RouteShield, value-of-computation stop rule, arithmetic audit, calibrated combiner (kept only if it beats the hand-set one)
- [x] Verified-answer cache with number/entity guards
- [x] Vision and audio routing with modality-aware model selection and media-aware verification (audio on configured Gemma4)
- [x] Agent compatibility: tool calls and JSON mode passed through, follow-up turns routed with their context, real `finish_reason` and token usage
- [x] Benchmark harness (110 items, fixed baselines vs NeuroRoute, 2-fold cross-validated) + results
- [x] Web app: scroll-driven website (home, platform, benchmarks, security, developers), sign-in, and a console with overview charts, a playground with a live pathway graph, searchable traces, benchmarks, provider health, API keys and a ⌘K command menu
- [x] Accounts: scrypt passwords, server-side sessions, self-service API keys, per-account traffic isolation and rate limits
- [x] Benchmark against two published routing methods (cascade, kNN router) on the same harness
- [x] Cloud profile on Groq + Gemini + NVIDIA, verified against live catalogues. Token-per-minute-aware quotas. `Retry-After` handling.
- [x] Deployment: one Docker image, docker compose + Postgres, Render Blueprint, Hugging Face Space workflow, production lockdown, rate-limited public demo key, learned experience persisted in Postgres
- [x] Per-API-key experience memories; plan-only shadow replay at `POST /v1/shadow/replay`; token streaming for unchecked zero-escalation plans; optional Redis event fan-out and cross-replica memory invalidation
- [ ] Roadmap: gibberish-trigger detector for gradient-based rerouting attacks; Redis-shared provider quotas and rate-limit counters

## 15. References

Benchmarks and evaluations
- LLMRouterBench: A Massive Benchmark and Unified Framework for LLM Routing (2026). <https://arxiv.org/html/2601.07206>
- RouterArena: An Open Platform for Comprehensive Comparison of LLM Routers (2025). <https://arxiv.org/html/2510.00202v3>
- RouterBench (2024). <https://arxiv.org/pdf/2403.12031v1>

Routers and cascades
- RouteLLM: Learning to Route LLMs with Preference Data. <https://arxiv.org/html/2406.18665v4>, <https://lmsys.org/blog/2024-07-01-routellm>
- A Unified Approach to Routing and Cascading for LLMs (Dekoninck et al.). <https://arxiv.org/abs/2410.10347>
- FrugalGPT. <https://arxiv.org/abs/2305.05176v1>
- AutoMix: Automatically Mixing Language Models (NeurIPS 2024). <https://arxiv.org/pdf/2310.12963v5>
- Beyond GPT-5: Performance–Efficiency Optimized Routing (Avengers-Pro). <https://arxiv.org/html/2508.12631v2>
- Router-R1 (NeurIPS 2025). <https://arxiv.org/html/2506.09033v3>
- Arch-Router: Aligning LLM Routing with Human Preferences. <https://arxiv.org/html/2506.16655v1>
- Speculative cascades (Google Research). <https://research.google/blog/speculative-cascades-a-hybrid-approach-for-smarter-faster-llm-inference/>
- Routing LLM calls: predict the model, or verify the answer? (review). <https://web.stanford.edu/~shuhuiq/blog/review-routing-cascades.html>

Industry systems
- vLLM Semantic Router v0.3 Themis (Jun 2026). <https://vllm.ai/blog/2026-06-05-v0.3-vllm-sr-themis-release>, v0.2 Athena: <https://vllm.ai/blog/2026-03-10-v0.2-vllm-sr-athena-release>
- NVIDIA LLM Router blueprint. <https://build.nvidia.com/nvidia/llm-router>
- GPT-5 router backlash (Fortune). <https://fortune.com/2025/08/12/openai-gpt-5-model-router-backlash-ai-future/>
- Gateway comparisons (vendor-written; read critically). <https://wavect.io/blog/llm-gateway-router-comparison-2026/>

Security, confidence, compute
- RerouteGuard: Understanding and Mitigating Adversarial Risks for LLM Routing (2026). <https://arxiv.org/html/2601.21380v1>
- PROMISQROUTE (Adversa AI, vendor report). <https://adversa.ai/blog/promisqroute-gpt-5-ai-router-novel-vulnerability-class/>
- How Robust Are Router-LLMs? <https://ar5iv.labs.arxiv.org/html/2504.07113>
- A Survey of Confidence Estimation and Calibration in LLMs. <https://arxiv.org/html/2311.08298v2>
- When More Thinking Hurts: Overthinking in LLM Test-Time Compute Scaling (2026). <https://www.alphaxiv.org/abs/2604.10739>
- Conformal Thinking: Risk Control for Reasoning on a Compute Budget (2026). <https://arxiv.org/html/2602.03814v1>
- Semantic caching in production (practitioner write-up). <https://tianpan.co/blog/2026-04-09-semantic-caching-llm-production>
- Hackathon reference: Hybrid Token-Efficient Routing Agent (AMD Developer Hackathon). <https://lablab.ai/ai-hackathons/amd-developer-hackathon-act-ii/cosmic-web/hybrid-token-efficient-routing-agent>

---

Detailed design notes: [docs/TECHNICAL_DESIGN.md](docs/TECHNICAL_DESIGN.md) · Build plan: [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md)

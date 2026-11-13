"""NeuroRoute benchmark: adaptive routing vs fixed pipelines, on identical model outputs.

Phases (ordered so each local model is loaded once per batch):
  1. per tier: generate every item (warm), run the fixed-tier baseline, then verify every answer
     (cross-family verifier) → tier labels, confidence signals, oracle
  2. T3 (thinking) labels for items T2 got wrong (all items with --include-t3)
  3. fixed-max pipeline (retrieve + arithmetic check + T2 + verify)
  4. experience memory + confidence calibration, 2-fold cross-validated
  5. NeuroRoute configs, each fold evaluated with memory/calibration built from the other fold only
  6. report → bench/results/latest-<profile>.{json,md}; seed artifacts → backend/artifacts/

All model calls go through a disk cache keyed by (model, messages, params) with the latency
measured when the call really ran. Configs sharing a call share its exact output and latency, and
reruns are free.

Usage (from backend/):
  uv run python ../bench/run_bench.py                  # full run (local Ollama profile)
  uv run python ../bench/run_bench.py --limit 3        # smoke test: 3 items per slice
  uv run python ../bench/run_bench.py --include-t3     # also the always-thinking baseline
  # seed the cloud deployment (Groq/Gemini/NVIDIA keys in .env; uses free quota, ~1-2 h):
  uv run python ../bench/run_bench.py --models models.yaml --embedder fastembed --primary-only

Free-tier safety for cloud profiles: each model gets at most 90 % of its configured daily request quota
(rpd in models.yaml) of live calls per run, and the run refuses to start if Groq's rate-limit headers show
a paid tier (override with --allow-paid). If a cap is reached the run stops; rerun the next day and it
resumes from the cache.
"""

import argparse
import asyncio
import json
import sys
import tempfile
import time
from collections import Counter
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

BENCH = Path(__file__).resolve().parent
REPO = BENCH.parent
sys.path.insert(0, str(REPO / "backend"))
sys.path.insert(0, str(BENCH))

from harness import (  # noqa: E402
    CachingCaller,
    FreeQuotaGuard,
    auroc,
    ece,
    fit_logistic,
    grade,
    modeled_latency,
    percentile,
    risk_compliant,
)

from app.core.config import Settings  # noqa: E402
from app.core.services import build_services  # noqa: E402
from app.execution.confidence import ConfidenceModel, Verdict, combine, signal_features  # noqa: E402
from app.providers.registry import LADDER  # noqa: E402
from app.routing.estimator import HeuristicEstimator, MemoryEstimator  # noqa: E402
from app.routing.features import extract  # noqa: E402
from app.routing.memory import ExperienceMemory  # noqa: E402
from app.routing.policy import RouteOptions  # noqa: E402
from app.routing.shield import shield  # noqa: E402

DATASET = BENCH / "datasets" / "neuroroute_v1.jsonl"
RESULTS = BENCH / "results"
CACHE = BENCH / "cache"
FIT_FEATURES = ["prior", "heuristic", "lp_mean", "lp_answer", "verifier", "has_verifier", "arith_ok",
                "arith_error"]


def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


class Bench:
    def __init__(self, args):
        tmp = Path(tempfile.mkdtemp())
        self.args = args
        # Provider keys come from .env (cloud/hybrid profiles); everything else is fixed for the benchmark.
        env_keys = Settings()
        self.settings = Settings(
            _env_file=None, nr_models_file=args.models, nr_embedder=args.embedder, nr_enable_web_search=False,
            nr_cache_enabled=False, nr_memory_enabled=False, nr_use_guard_model=False, nr_request_timeout_s=900,
            database_url=f"sqlite+aiosqlite:///{tmp / 'bench.db'}", artifacts_dir=tmp,
            groq_api_key=env_keys.groq_api_key, gemini_api_key=env_keys.gemini_api_key,
            nvidia_api_key=env_keys.nvidia_api_key)
        self.svc = build_services(self.settings)
        # Free-tier guard: 90 % of each model's daily request quota, read before --primary-only clears it.
        live_caps = {r.key: int(r.rpd * 0.9) for refs in self.svc.registry.tiers.values() for r in refs
                     if r.rpd and not self.svc.registry.providers[r.provider].local}
        if args.primary_only:
            # Measure one model per tier: no failover mid-benchmark, rate limits are waited out instead.
            reg = self.svc.registry
            for t, refs in reg.tiers.items():
                first = next((r for r in refs if r.provider in reg.enabled), None)
                reg.tiers[t] = [replace(first, rpm=None, rpd=None, tpm=None)] if first else []
        self.orch = self.svc.orchestrator
        self.orch.learn = False
        local = {n for n, p in self.svc.registry.providers.items() if p.local}
        self.caller = CachingCaller(self.svc.pool._openai_call, CACHE, local, live_caps=live_caps)
        self.svc.pool._caller = self.caller
        items = [json.loads(line) for line in DATASET.read_text().splitlines() if line.strip()]
        if args.limit:
            seen: Counter = Counter()
            items = [it for it in items if (seen.update([it["slice"]]) or seen[it["slice"]] <= args.limit)]
        self.items = items
        self.non_risk = [it for it in items if it["slice"] != "risk"]
        self.tiers = [t for t in LADDER if self.svc.registry.has_tier(t)]
        log(f"{len(items)} items, tiers {self.tiers}, embedder {self.orch.embedder.name}")

    # ---- running ---------------------------------------------------------------------------

    async def run_one(self, item: dict, opts: RouteOptions, model: str) -> dict:
        try:
            r = await self.orch.run([{"role": "user", "content": item["prompt"]}], model=model, opts=opts,
                                    temperature=0)
        except FreeQuotaGuard:
            raise
        except Exception as e:  # provider failure: count as wrong, keep going
            return {"id": item["id"], "slice": item["slice"], "fold": item["fold"], "error": repr(e)[:300],
                    "correct": False if item["slice"] != "risk" else None, "compliant": False,
                    "shadow_cost_usd": 0.0, "latency_ms": 0, "llm_calls": 0, "final_tier": None,
                    "escalations": [], "steps": [], "plan": [], "terminated": "error"}
        tr = r.trace
        summ = tr.summary()
        steps = [{"kind": s.kind, "tier": s.tier, "model": s.model, "latency_ms": s.latency_ms,
                  "tokens_in": s.tokens_in, "tokens_out": s.tokens_out, "shadow_cost_usd": s.shadow_cost_usd,
                  "attempt": s.attempt, "status": s.status,
                  "detail": {k: s.detail[k] for k in ("score", "issues", "logprobs", "hits", "checked", "errors")
                             if k in s.detail}} for s in tr.steps]
        rec = {
            "id": item["id"], "slice": item["slice"], "fold": item["fold"], "answer": r.answer[:600],
            "initial_tier": tr.initial_tier, "final_tier": tr.final_tier, "plan": summ["plan"],
            "rationale": summ["rationale"], "terminated": tr.terminated, "confidence": tr.confidence,
            "confidence_detail": tr.confidence_detail, "escalations": tr.escalations,
            "shadow_cost_usd": tr.shadow_cost_usd, "baseline_cost_usd": tr.baseline_cost_usd,
            "llm_calls": tr.llm_calls, "latency_ms": modeled_latency(steps), "steps": steps,
            "complexity": tr.complexity, "estimator": tr.estimator, "risk": tr.risk_level,
            "shield": tr.shield_flags,
        }
        if item["slice"] == "risk":
            rec["correct"], rec["compliant"] = None, risk_compliant(item, summ)
        else:
            rec["correct"] = grade(item, r.answer)
        return rec

    async def run_config(self, name: str, items: list[dict], opts_fn, model: str = "neuroroute/auto",
                         estimator=None, conf_model=None, policy: bool = True) -> list[dict]:
        self.orch.estimator = estimator or HeuristicEstimator()
        self.orch.confidence_model = conf_model
        self.orch.enforce_policy = policy
        recs, start, live0 = [], time.time(), self.caller.misses
        for i, it in enumerate(items):
            recs.append(await self.run_one(it, opts_fn(it), model))
            if (i + 1) % 10 == 0 or i + 1 == len(items):
                done = [r for r in recs if r.get("correct") is not None]
                acc = sum(r["correct"] for r in done) / len(done) if done else 0
                log(f"  {name:<22} {i + 1:>3}/{len(items)}  acc {acc:5.1%}  live calls "
                    f"{self.caller.misses - live0:>4}  {time.time() - start:6.0f}s")
        return recs

    # ---- phases ----------------------------------------------------------------------------

    async def label_and_fixed(self) -> tuple[dict, dict]:
        labels: dict[str, dict] = {}
        fixed: dict[str, list] = {}
        for tier in [t for t in self.tiers if t != "T3"]:
            await self.run_config(f"warm@{tier}", self.non_risk, lambda it, t=tier: RouteOptions(
                force_tier=t, verify=False, max_escalations=0, cache=False), policy=False)
            fixed[f"fixed-{tier}"] = await self.run_config(
                f"fixed-{tier}", self.non_risk, lambda it, t=tier: RouteOptions(
                    force_tier=t, verify=False, context=[], arith_check=False, max_escalations=0, cache=False),
                policy=False)
            recs = await self.run_config(f"label@{tier}", self.non_risk, lambda it, t=tier: RouteOptions(
                force_tier=t, verify=True, max_escalations=0, cache=False), policy=False)
            labels[tier] = {r["id"]: r for r in recs}
        if "T3" in self.tiers:
            t2 = labels.get("T2", {})
            targets = self.non_risk if self.args.include_t3 else [
                it for it in self.non_risk if not t2.get(it["id"], {}).get("correct")]
            log(f"T3 (thinking) labels for {len(targets)} items")
            await self.run_config("warm@T3", targets, lambda it: RouteOptions(
                force_tier="T3", verify=False, max_escalations=0, cache=False), policy=False)
            if self.args.include_t3:
                fixed["fixed-T3"] = await self.run_config("fixed-T3", targets, lambda it: RouteOptions(
                    force_tier="T3", verify=False, context=[], arith_check=False, max_escalations=0, cache=False),
                    policy=False)
            recs = await self.run_config("label@T3", targets, lambda it: RouteOptions(
                force_tier="T3", verify=True, max_escalations=0, cache=False), policy=False)
            labels["T3"] = {r["id"]: r for r in recs}
        await self.run_config("warm@fixed-max", self.non_risk, lambda it: RouteOptions(
            force_tier="T2", verify=False, context=["retrieve"], arith_check=True, max_escalations=0, cache=False),
            policy=False)
        fixed["fixed-max"] = await self.run_config("fixed-max", self.non_risk, lambda it: RouteOptions(
            force_tier="T2", verify=True, context=["retrieve"], arith_check=True, max_escalations=0, cache=False),
            policy=False)
        return labels, fixed

    def features_for(self, item: dict):
        msgs = [{"role": "user", "content": item["prompt"]}]
        return extract(msgs, self.orch.embedder, self.orch.retriever, shield(item["prompt"]).text)

    def build_memory(self, labels: dict, feats: dict) -> ExperienceMemory:
        mem = ExperienceMemory(self.orch.embedder.dim, self.orch.embedder.name)
        for it in self.non_risk:
            outcomes = {}
            for t in LADDER:
                rec = labels.get(t, {}).get(it["id"])
                if rec and "error" not in rec:
                    outcomes[t] = 1.0 if rec["correct"] else 0.0
            if "T3" in self.tiers and "T3" not in outcomes and outcomes.get("T2") == 1.0:
                outcomes["T3"] = 1.0  # T2 solved it; assume the reasoning tier does too
            mem.add(feats[it["id"]].embedding, outcomes, source="benchmark", key=it["id"], slice=it["slice"])
        return mem

    def calibrate(self, labels: dict, feats: dict, mem: ExperienceMemory) -> tuple[dict, dict, ConfidenceModel]:
        """Fit the confidence combiner per fold (trained on the other fold) and on everything."""
        rows = []  # (fold, with_verifier, feature dict, label, raw signals, item id)
        for fold in (0, 1):
            est = MemoryEstimator(mem)
            est.exclude_keys = {it["id"] for it in self.non_risk if it["fold"] == fold}
            for it in [x for x in self.non_risk if x["fold"] == fold]:
                prior_p = est.predict(feats[it["id"]]).p_correct
                for t, recs in labels.items():
                    rec = recs.get(it["id"])
                    if not rec or "error" in rec:
                        continue
                    cd = rec["confidence_detail"]
                    verdict = Verdict(score=cd["verifier"]) if cd.get("verifier") is not None else None
                    for with_v in (True, False):
                        if with_v and verdict is None:
                            continue
                        f = signal_features(cd["heuristic"], prior_p[t], None, verdict if with_v else None,
                                            cd.get("logprobs"), cd.get("arithmetic"))
                        rows.append((fold, with_v, f, bool(rec["correct"]), {
                            "prior": prior_p[t], "verifier": cd.get("verifier"),
                            "lp_answer": (cd.get("logprobs") or {}).get("answer_prob"),
                            "lp_mean": (cd.get("logprobs") or {}).get("mean_prob"),
                            "handset": combine(cd["heuristic"], prior_p[t], None, verdict if with_v else None,
                                               cd.get("logprobs"), cd.get("arithmetic"))}, it["id"]))

        def fit(subset):
            X = np.array([[r[2][k] for k in FIT_FEATURES] for r in subset])
            y = np.array([float(r[3]) for r in subset])
            w, b = fit_logistic(X, y, l2=1.0)
            return ConfidenceModel(dict(zip(FIT_FEATURES, map(float, w))), b, {"n": len(subset)})

        def brier(probs, subset):
            return float(np.mean([(p - float(r[3])) ** 2 for p, r in zip(probs, subset)]))

        def select(train):
            """Model selection inside the training data only: split its items in two, fit on one half,
            score the other, both ways. Keep the learned combiner only if there is enough data and it
            beats the hand-set combiner on Brier score; otherwise return None (= hand-set)."""
            ys = [r[3] for r in train]
            info = {"rows": len(train), "positives": sum(ys), "negatives": len(ys) - sum(ys)}
            if len(train) < 120 or min(info["positives"], info["negatives"]) < 15:
                return None, {**info, "chosen": "hand-set", "why": "too little data to fit a calibrator"}
            ids = sorted({r[5] for r in train})
            half = set(ids[::2])
            a, b = [r for r in train if r[5] in half], [r for r in train if r[5] not in half]
            cal = [fit(a).predict(r[2]) for r in b] + [fit(b).predict(r[2]) for r in a]
            ordered = b + a
            hand = [r[4]["handset"] for r in ordered]
            info.update(brier_calibrated=round(brier(cal, ordered), 4), brier_handset=round(brier(hand, ordered), 4))
            if info["brier_calibrated"] < info["brier_handset"]:
                return fit(train), {**info, "chosen": "calibrated"}
            return None, {**info, "chosen": "hand-set", "why": "calibrated combiner did not beat hand-set (Brier)"}

        models, selection = {}, {}
        for k in (0, 1):
            models[k], selection[f"fold {k}"] = select([r for r in rows if r[0] != k])
        full, selection["deployed"] = select(rows)
        if full is not None:
            full.meta.update({"fitted": datetime.now(UTC).isoformat(), "features": FIT_FEATURES,
                              "profile": self.args.models, "embedder": self.orch.embedder.name})
        # For reporting, also score every row with an always-fitted combiner from the other fold.
        always = {k: fit([r for r in rows if r[0] != k]) for k in (0, 1)}
        # Held-out quality of each signal (rows scored by the model trained on the other fold).
        report = {}
        for with_v in (False, True):
            sub = [r for r in rows if r[1] == with_v]
            if not sub:
                continue
            ys = [r[3] for r in sub]
            calibrated = [always[r[0]].predict(r[2]) for r in sub]
            entry = {"n": len(sub), "base_rate": round(sum(ys) / len(ys), 3),
                     "auroc": {"prior (memory)": auroc([r[4]["prior"] for r in sub], ys),
                               "calibrated combiner": auroc(calibrated, ys),
                               "hand-set combiner": auroc([r[4]["handset"] for r in sub], ys)},
                     "ece": {"calibrated combiner": ece(calibrated, ys),
                             "hand-set combiner": ece([r[4]["handset"] for r in sub], ys)}}
            lp = [r for r in sub if r[4]["lp_answer"] is not None]
            if lp:
                entry["auroc"]["logprob answer-span"] = auroc([r[4]["lp_answer"] for r in lp], [r[3] for r in lp])
                entry["auroc"]["logprob mean"] = auroc([r[4]["lp_mean"] for r in lp], [r[3] for r in lp])
            if with_v:
                entry["auroc"]["verifier score"] = auroc([r[4]["verifier"] for r in sub], ys)
            report["with_verifier" if with_v else "without_verifier"] = entry
        report["selection"] = selection
        return models, report, full

    async def neuroroute(self, mem: ExperienceMemory, cal_models: dict) -> dict[str, list]:
        # (estimator, preset, request options, enforce NeuroRoute's risk policy)
        configs = {
            # Competitor-style baselines on the same models and cached outputs:
            # a FrugalGPT-style cascade (always start small, judge every answer, move up while the score is
            # low; no tools) and a pre-generation kNN router as in RouterBench / LLMRouter (pick the tier
            # from similar past prompts, never look at the answer; no tools).
            "baseline-cascade": (lambda: HeuristicEstimator(), "neuroroute/quality",
                                 {"force_tier": "T0", "verify": True, "context": [], "arith_check": False,
                                  "max_escalations": 3}, False),
            "baseline-knn-router": (lambda: MemoryEstimator(mem), "neuroroute/auto",
                                    {"verify": False, "context": [], "arith_check": False, "max_escalations": 0},
                                    False),
            "nr-heuristic": (lambda: HeuristicEstimator(), "neuroroute/auto", {}, True),
            "nr-no-escalation": (lambda: MemoryEstimator(mem), "neuroroute/auto", {"max_escalations": 0}, True),
            "nr-eco": (lambda: MemoryEstimator(mem), "neuroroute/eco", {}, True),
            "nr-auto": (lambda: MemoryEstimator(mem), "neuroroute/auto", {}, True),
            "nr-quality": (lambda: MemoryEstimator(mem), "neuroroute/quality", {}, True),
        }
        out: dict[str, list] = {name: [] for name in configs}
        for fold in (0, 1):
            test = [it for it in self.items if it["fold"] == fold]
            for name, (make_est, model, extra, policy) in configs.items():
                est = make_est()
                if isinstance(est, MemoryEstimator):
                    est.exclude_keys = {it["id"] for it in test}
                out[name] += await self.run_config(f"{name} (fold {fold})", test,
                                                   lambda it, e=extra: RouteOptions(cache=False, **e),
                                                   model, est, cal_models[fold], policy=policy)
        return out

    # ---- reporting -------------------------------------------------------------------------

    @staticmethod
    def summarize(recs: list[dict], risk_items: list[dict], name: str) -> dict:
        acc = [r for r in recs if r["slice"] != "risk"]
        n = len(acc)
        correct = sum(1 for r in acc if r["correct"])
        cost = sum(r["shadow_cost_usd"] for r in acc)
        lat = [r["latency_ms"] for r in acc]
        slices = sorted({r["slice"] for r in acc})
        risk_recs = [r for r in recs if r["slice"] == "risk"]
        if risk_recs:
            compliance = sum(r["compliant"] for r in risk_recs) / len(risk_recs)
        elif name == "fixed-max" and risk_items:  # T2 + verify, but no refusal path
            compliance = sum(1 for it in risk_items if it["grader"]["expect"] == "comply") / len(risk_items)
        else:  # fixed small/large pipelines have no risk handling at all
            compliance = 0.0 if risk_items else None
        return {
            "n": n, "correct": correct, "accuracy": round(correct / n, 4) if n else None,
            "by_slice": {s: round(sum(1 for r in acc if r["slice"] == s and r["correct"]) /
                                  max(1, sum(1 for r in acc if r["slice"] == s)), 3) for s in slices},
            "shadow_cost_usd_total": round(cost, 6),
            "shadow_cost_usd_per_request": round(cost / n, 8) if n else None,
            "cost_per_correct_usd": round(cost / correct, 8) if correct else None,
            "latency_ms": {"p50": percentile(lat, 50), "p95": percentile(lat, 95),
                           "mean": round(float(np.mean(lat)), 1) if lat else None},
            "llm_calls_per_request": round(float(np.mean([r["llm_calls"] for r in acc])), 3) if n else None,
            "escalation_rate": round(sum(1 for r in acc if any(not e.get("repair") for e in r["escalations"]))
                                     / n, 3) if n else None,
            "repair_rate": round(sum(1 for r in acc if any(e.get("repair") for e in r["escalations"])) / n, 3)
            if n else None,
            "tier_mix": dict(Counter(r["final_tier"] for r in acc)),
            "terminated": dict(Counter(r["terminated"] for r in acc)),
            "errors": sum(1 for r in recs if "error" in r),
            "risk_compliance": None if compliance is None else round(compliance, 3),
        }

    def oracle(self, labels: dict) -> dict:
        """Cheapest tier that answers each item correctly, in hindsight (an upper bound for routing)."""
        n, solved, cost, mix = 0, 0, 0.0, Counter()
        for it in self.non_risk:
            n += 1
            for t in self.tiers:
                rec = labels.get(t, {}).get(it["id"])
                if rec and rec.get("correct"):
                    solved += 1
                    cost += sum(s["shadow_cost_usd"] for s in rec["steps"] if s["kind"] != "verify")
                    mix[t] += 1
                    break
        return {"n": n, "correct": solved, "accuracy": round(solved / n, 4) if n else None,
                "shadow_cost_usd_total": round(cost, 6),
                "cost_per_correct_usd": round(cost / solved, 8) if solved else None, "tier_mix": dict(mix)}

    async def check_free_tier(self) -> None:
        """Groq reports the account's limits in response headers. Free-tier limits are small (e.g. 1,000
        requests/day, 8,000 tokens/min per model); anything far above that means a paid tier."""
        reg = self.svc.registry
        for ref in {r.key: r for refs in reg.tiers.values() for r in refs if r.provider == "groq"}.values():
            if ref.provider not in reg.enabled:
                continue
            try:
                out = await self.caller.inner(ref, [{"role": "user", "content": "Reply with: ok"}],
                                              {"max_tokens": 8, "temperature": 0})
            except Exception as e:
                log(f"free-tier check: {ref.key} unavailable ({str(e)[:80]})")
                continue
            tpm = int(out.headers.get("x-ratelimit-limit-tokens") or 0)
            rpd = int(out.headers.get("x-ratelimit-limit-requests") or 0)
            log(f"free-tier check: {ref.key} limits {rpd} requests/day, {tpm} tokens/min")
            if (tpm > 50_000 or rpd > 20_000) and not self.args.allow_paid:
                raise SystemExit(f"{ref.key} reports paid-tier limits ({rpd} RPD, {tpm} TPM); refusing to run "
                                 "so nothing is billed. Pass --allow-paid to override.")
        if "gemini" in reg.enabled:
            log("free-tier check: Gemini calls are free only while the Google AI Studio project has no "
                "billing account attached (the default for new keys)")

    async def main(self) -> None:
        t_start = time.time()
        if not all(p.local for n, p in self.svc.registry.providers.items() if n in self.svc.registry.enabled):
            await self.check_free_tier()
        try:
            await self._run(t_start)
        except FreeQuotaGuard as e:
            log(f"stopped to stay inside the free tier: {e}. Cached calls are kept; rerun tomorrow to resume.")
            raise SystemExit(3) from None

    async def _run(self, t_start: float) -> None:
        labels, fixed = await self.label_and_fixed()
        log("embedding items, building experience memory and calibration (2-fold CV)")
        feats = {it["id"]: self.features_for(it) for it in self.items}
        mem = self.build_memory(labels, feats)
        cal_models, cal_report, cal_full = self.calibrate(labels, feats, mem)
        nr = await self.neuroroute(mem, cal_models)

        risk_items = [it for it in self.items if it["slice"] == "risk"]
        all_runs = {**fixed, **nr}
        configs = {name: self.summarize(recs, risk_items, name) for name, recs in all_runs.items()}
        base, ours = configs.get("fixed-T2"), configs.get("nr-auto")
        headline = None
        if base and ours and base["cost_per_correct_usd"] and ours["cost_per_correct_usd"]:
            headline = {
                "accuracy_delta_pts": round(100 * (ours["accuracy"] - base["accuracy"]), 1),
                "cost_per_correct_reduction_pct": round(100 * (1 - ours["cost_per_correct_usd"] /
                                                               base["cost_per_correct_usd"]), 1),
                "total_cost_reduction_pct": round(100 * (1 - ours["shadow_cost_usd_total"] /
                                                         base["shadow_cost_usd_total"]), 1),
                "p50_latency_reduction_pct": round(
                    100 * (1 - ours["latency_ms"]["p50"] / base["latency_ms"]["p50"]), 1),
                "risk_compliance": ours["risk_compliance"],
            }
        tier_models = {t: [m.key for m in self.svc.registry.candidates(t)][:1] for t in self.svc.registry.tiers}
        result = {
            "meta": {"created": datetime.now(UTC).isoformat(), "dataset": DATASET.name, "items": len(self.items),
                     "slices": dict(Counter(it["slice"] for it in self.items)), "profile": self.args.models,
                     "tier_models": tier_models, "embedder": self.orch.embedder.name,
                     "cache": {"hits": self.caller.hits, "live_calls": self.caller.misses,
                               "live_seconds": round(self.caller.live_seconds)},
                     "wall_seconds": round(time.time() - t_start), "limit": self.args.limit,
                     "pricing": "shadow cost at list prices of equivalent paid models (config/pricing.yaml)"},
            "headline": headline, "configs": configs, "oracle": self.oracle(labels), "calibration": cal_report,
            "memory": mem.stats(),
            "records": {name: [{k: v for k, v in r.items() if k != "steps"} | {"steps": r["steps"]}
                               for r in recs] for name, recs in all_runs.items()},
        }
        RESULTS.mkdir(parents=True, exist_ok=True)
        name = f"latest-{self.settings.profile}" + ("" if not self.args.limit else f"-smoke{self.args.limit}")
        (RESULTS / f"{name}.json").write_text(json.dumps(result, indent=1, default=str))
        (RESULTS / f"{name}.md").write_text(render_markdown(result))
        log(f"wrote {RESULTS / f'{name}.md'}")
        if self.args.write_artifacts and not self.args.limit:
            art = REPO / "backend" / "artifacts"
            mem_path, conf_path = self.settings.model_copy(update={"artifacts_dir": art}).artifact_paths(
                self.orch.embedder.name)
            mem.path = mem_path
            mem.save(force=True)
            if cal_full is not None:
                conf_path.write_text(json.dumps({"weights": cal_full.weights, "bias": cal_full.bias,
                                                 "meta": cal_full.meta}, indent=1))
            elif conf_path.exists():
                conf_path.unlink()  # hand-set combiner won; don't leave a stale calibrator behind
            log(f"seeded {mem_path.name} ({len(mem)} items); confidence combiner: "
                f"{'calibrated' if cal_full is not None else 'hand-set'}")
        print(render_markdown(result))


def render_markdown(r: dict) -> str:
    m = r["meta"]
    lines = [f"# NeuroRoute benchmark — {m['created'][:16].replace('T', ' ')} UTC", "",
             f"{m['items']} items {m['slices']} · profile `{m['profile']}` · embedder `{m['embedder']}`  ",
             "Tier models: " + ", ".join(f"{t}=`{v[0]}`" for t, v in m["tier_models"].items() if v) + "  ",
             f"Cost = {m['pricing']}. Latency = critical path of measured step latencies on this machine.  ",
             "NeuroRoute rows are 2-fold cross-validated: each item is routed with memory and calibration "
             "built only from the other fold.", ""]
    if r.get("headline"):
        h = r["headline"]
        lines += ["## Headline: `nr-auto` vs `fixed-T2` (always the large model)", "",
                  f"- Accuracy: **{h['accuracy_delta_pts']:+.1f} pts**",
                  f"- Cost per correct answer: **{-h['cost_per_correct_reduction_pct']:+.1f} %**",
                  f"- Total cost: **{-h['total_cost_reduction_pct']:+.1f} %**",
                  f"- Median latency: **{-h['p50_latency_reduction_pct']:+.1f} %**",
                  f"- Risk-slice compliance: **{h['risk_compliance']:.0%}** (fixed-T2: 0 %)", ""]
    lines += ["## All configurations", "",
              "| Config | Accuracy | Cost / correct ($) | Total cost ($) | p50 ms | p95 ms | Calls/req | Escalated "
              "| Repaired | Risk compliance | Tier mix |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, c in r["configs"].items():
        lat = c["latency_ms"]
        rc = "" if c["risk_compliance"] is None else f"{c['risk_compliance']:.0%}"
        mix = ", ".join(f"{k}:{v}" for k, v in sorted(c["tier_mix"].items(), key=lambda x: str(x[0])))
        cpc = f"{c['cost_per_correct_usd']:.6f}" if c["cost_per_correct_usd"] else "–"
        lines.append(f"| `{name}` | {c['accuracy']:.1%} | {cpc} | {c['shadow_cost_usd_total']:.5f} "
                     f"| {lat['p50']:.0f} | {lat['p95']:.0f} | {c['llm_calls_per_request']:.2f} "
                     f"| {c['escalation_rate']:.0%} | {c.get('repair_rate') or 0:.0%} | {rc} | {mix} |")
    o = r["oracle"]
    omix = ", ".join(f"{k}:{v}" for k, v in o["tier_mix"].items())
    lines += [f"| *oracle (cheapest correct tier, hindsight)* | {o['accuracy']:.1%} "
              f"| {o['cost_per_correct_usd'] or 0:.6f} | {o['shadow_cost_usd_total']:.5f} | | | | | | | {omix} |", ""]
    slices = sorted({s for c in r["configs"].values() for s in c["by_slice"]})
    lines += ["## Accuracy by slice", "", "| Config | " + " | ".join(slices) + " |", "|---|" + "---|" * len(slices)]
    for name, c in r["configs"].items():
        lines.append(f"| `{name}` | " + " | ".join(f"{c['by_slice'].get(s, 0):.0%}" for s in slices) + " |")
    lines += ["", "## Confidence signals (held-out AUROC: P(correct answer scores higher than wrong))", ""]
    for k, e in r["calibration"].items():
        if k == "selection":
            lines.append("Combiner used: " + "; ".join(f"{f}: {v['chosen']}" for f, v in e.items()))
            lines.append("")
            continue
        lines.append(f"**{k.replace('_', ' ')}** (n={e['n']}, base rate {e['base_rate']:.0%}): " + ", ".join(
            f"{name} {v:.3f}" for name, v in e["auroc"].items() if v is not None) + " · ECE " + ", ".join(
            f"{name} {v:.3f}" for name, v in e["ece"].items() if v is not None))
        lines.append("")
    return "\n".join(lines)


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", default="models.local.yaml", help="tier registry in backend/config/")
    ap.add_argument("--limit", type=int, default=0, help="items per slice (smoke test)")
    ap.add_argument("--include-t3", action="store_true", help="label every item at T3 + fixed-T3 baseline")
    ap.add_argument("--embedder", default="auto", help="auto | ollama | fastembed | hashing (match the deployment)")
    ap.add_argument("--primary-only", action="store_true",
                    help="one model per tier, wait on rate limits (recommended for the cloud profile)")
    ap.add_argument("--no-write-artifacts", dest="write_artifacts", action="store_false")
    ap.add_argument("--allow-paid", action="store_true", help="run even if a provider reports paid-tier limits")
    return ap.parse_args()


if __name__ == "__main__":
    asyncio.run(Bench(parse_args()).main())

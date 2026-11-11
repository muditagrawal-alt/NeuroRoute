"""Persistence and aggregate queries for traces."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.db.models import ExperienceRow, StepRow, TraceRow
from app.telemetry.trace import Trace

WINDOWS = {"1h": timedelta(hours=1), "24h": timedelta(hours=24), "7d": timedelta(days=7),
           "30d": timedelta(days=30)}


async def save_trace(sessionmaker, trace: Trace, api_key_id: int | None) -> None:
    d = trace.to_dict()
    async with sessionmaker() as s:
        s.add(TraceRow(
            id=trace.id, created_at=datetime.fromtimestamp(trace.created_at, UTC),
            api_key_id=api_key_id, preset=trace.preset, prompt_preview=trace.prompt_preview,
            features=trace.features, complexity=trace.complexity, estimator=trace.estimator,
            risk_level=trace.risk_level, risk_reasons=trace.risk_reasons, plan=trace.plan,
            plan_nodes=trace.plan_nodes, initial_tier=trace.initial_tier, final_tier=trace.final_tier,
            escalations=trace.escalations, confidence=trace.confidence,
            confidence_detail=trace.confidence_detail, terminated=trace.terminated,
            latency_ms=trace.latency_ms, llm_calls=d["llm_calls"], tokens_in=d["tokens_in"],
            tokens_out=d["tokens_out"], shadow_cost_usd=trace.shadow_cost_usd,
            baseline_cost_usd=trace.baseline_cost_usd, providers=d["providers"], error=trace.error,
        ))
        for i, st in enumerate(trace.steps):
            s.add(StepRow(trace_id=trace.id, seq=i, attempt=st.attempt, kind=st.kind, tier=st.tier,
                          provider=st.provider, model=st.model, latency_ms=st.latency_ms,
                          tokens_in=st.tokens_in, tokens_out=st.tokens_out,
                          shadow_cost_usd=st.shadow_cost_usd, status=st.status, detail=st.detail))
        await s.commit()


def row_to_dict(row: TraceRow, steps: list[StepRow] | None = None) -> dict:
    d = {c.name: getattr(row, c.name) for c in TraceRow.__table__.columns}
    d["created_at"] = row.created_at.isoformat()
    if steps is not None:
        d["steps"] = [{c.name: getattr(st, c.name) for c in StepRow.__table__.columns
                       if c.name not in ("id", "trace_id")} for st in steps]
    return d


async def list_traces(sessionmaker, limit: int = 50, offset: int = 0) -> list[dict]:
    async with sessionmaker() as s:
        rows = (await s.execute(select(TraceRow).order_by(TraceRow.created_at.desc())
                                .limit(limit).offset(offset))).scalars().all()
    return [row_to_dict(r) for r in rows]


async def get_trace(sessionmaker, trace_id: str) -> dict | None:
    async with sessionmaker() as s:
        row = await s.get(TraceRow, trace_id)
        if row is None:
            return None
        steps = (await s.execute(select(StepRow).where(StepRow.trace_id == trace_id)
                                 .order_by(StepRow.seq))).scalars().all()
    return row_to_dict(row, list(steps))


async def set_feedback(sessionmaker, trace_id: str, rating: int | None, correct: bool | None,
                       api_key_id: int | None) -> bool:
    """Only the API key that made the request may rate it (returns False otherwise, like a missing trace)."""
    async with sessionmaker() as s:
        row = await s.get(TraceRow, trace_id)
        if row is None or row.api_key_id != api_key_id:
            return False
        row.feedback_rating, row.feedback_correct = rating, correct
        await s.commit()
    return True


async def summary(sessionmaker, window: str = "24h") -> dict:
    since = datetime.now(UTC) - WINDOWS.get(window, WINDOWS["24h"])
    async with sessionmaker() as s:
        base = select(TraceRow).where(TraceRow.created_at >= since)
        totals = (await s.execute(select(
            func.count(TraceRow.id), func.coalesce(func.sum(TraceRow.shadow_cost_usd), 0),
            func.coalesce(func.sum(TraceRow.baseline_cost_usd), 0), func.avg(TraceRow.confidence),
            func.avg(TraceRow.llm_calls),
        ).where(TraceRow.created_at >= since))).one()
        tiers = (await s.execute(select(TraceRow.final_tier, func.count()).where(TraceRow.created_at >= since)
                                 .group_by(TraceRow.final_tier))).all()
        risk = (await s.execute(select(TraceRow.risk_level, func.count()).where(TraceRow.created_at >= since)
                                .group_by(TraceRow.risk_level))).all()
        rows = (await s.execute(base.with_only_columns(TraceRow.latency_ms, TraceRow.escalations,
                                                       TraceRow.feedback_correct))).all()
    n, cost, baseline, avg_conf, avg_calls = totals
    latencies = sorted(r[0] for r in rows)
    escalated = sum(1 for r in rows if any(not e.get("repair") for e in (r[1] or [])))
    repaired = sum(1 for r in rows if any(e.get("repair") for e in (r[1] or [])))
    judged = [r[2] for r in rows if r[2] is not None]
    success_rate = (sum(judged) / len(judged)) if judged else None
    successes = n * success_rate if success_rate is not None else n
    return {
        "window": window,
        "requests": n,
        "shadow_cost_usd": round(cost, 6),
        "baseline_cost_usd": round(baseline, 6),
        "saved_usd": round(baseline - cost, 6),
        "saved_pct": round(100 * (1 - cost / baseline), 1) if baseline else None,
        "cost_per_successful_task_usd": round(cost / successes, 8) if successes else None,
        "feedback_success_rate": success_rate,
        "avg_confidence": round(avg_conf, 3) if avg_conf is not None else None,
        "avg_llm_calls": round(avg_calls, 2) if avg_calls is not None else None,
        "escalation_rate": round(escalated / n, 3) if n else None,
        "repair_rate": round(repaired / n, 3) if n else None,
        "latency_ms": {"p50": _pct(latencies, 50), "p95": _pct(latencies, 95)},
        "tier_mix": {t: c for t, c in tiers},
        "risk_mix": {r: c for r, c in risk},
    }


def _pct(values: list[int], p: int) -> int | None:
    if not values:
        return None
    return values[min(len(values) - 1, int(len(values) * p / 100))]


async def upsert_experience(sessionmaker, profile: str, embedder: str, key: str, vector: bytes,
                            outcomes: dict[str, float], source: str) -> None:
    async with sessionmaker() as s:
        row = (await s.execute(select(ExperienceRow).where(
            ExperienceRow.profile == profile, ExperienceRow.embedder == embedder,
            ExperienceRow.key == key))).scalar_one_or_none()
        if row is None:
            s.add(ExperienceRow(profile=profile, embedder=embedder, key=key, vector=vector,
                                labels=dict(outcomes), source=source))
        else:
            row.labels = {**(row.labels or {}), **outcomes}
            row.source = source
        await s.commit()


async def load_experience(sessionmaker, profile: str, embedder: str, limit: int = 20_000) -> list[ExperienceRow]:
    async with sessionmaker() as s:
        return list((await s.execute(select(ExperienceRow).where(
            ExperienceRow.profile == profile, ExperienceRow.embedder == embedder)
            .order_by(ExperienceRow.id).limit(limit))).scalars().all())

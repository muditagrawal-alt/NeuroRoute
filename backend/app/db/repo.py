"""Persistence and aggregate queries for traces."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.db.models import ExperienceRow, StepRow, TraceRow
from app.telemetry.trace import Trace


def _catalyst(sessionmaker):
    from app.db.catalyst import CatalystStore

    return sessionmaker if isinstance(sessionmaker, CatalystStore) else None

WINDOWS = {"1h": timedelta(hours=1), "24h": timedelta(hours=24), "7d": timedelta(days=7),
           "30d": timedelta(days=30)}


async def save_trace(sessionmaker, trace: Trace, api_key_id: int | None) -> None:
    if storage := _catalyst(sessionmaker):
        await storage.save_trace(trace, api_key_id)
        return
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
        await s.flush()
        for i, st in enumerate(trace.steps):
            s.add(StepRow(trace_id=trace.id, seq=i, attempt=st.attempt, kind=st.kind, tier=st.tier,
                          provider=st.provider, model=st.model, latency_ms=st.latency_ms,
                          tokens_in=st.tokens_in, tokens_out=st.tokens_out,
                          shadow_cost_usd=st.shadow_cost_usd, status=st.status, detail=st.detail))
        await s.commit()


def iso_utc(dt: datetime | None) -> str | None:
    """ISO timestamp that always carries its UTC offset. SQLite returns naive datetimes; without the
    offset a browser reads them as local time and shows every request hours off."""
    if dt is None:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=UTC)).isoformat()


def row_to_dict(row: TraceRow, steps: list[StepRow] | None = None) -> dict:
    d = {c.name: getattr(row, c.name) for c in TraceRow.__table__.columns}
    d["created_at"] = iso_utc(row.created_at)
    if steps is not None:
        d["steps"] = [{c.name: getattr(st, c.name) for c in StepRow.__table__.columns
                       if c.name not in ("id", "trace_id")} for st in steps]
    return d


def _owned(scope: set[int] | None):
    """SQL filter for "traces the caller may see" (scope None = all)."""
    return [] if scope is None else [TraceRow.api_key_id.in_(scope or {-999_999})]


async def list_traces(sessionmaker, limit: int = 50, offset: int = 0, scope: set[int] | None = None,
                      tier: str | None = None, terminated: str | None = None, risk: str | None = None,
                      q: str | None = None) -> tuple[list[dict], int]:
    if storage := _catalyst(sessionmaker):
        return await storage.list_traces(limit, offset, scope, tier, terminated, risk, q)
    conds = _owned(scope)
    if tier:
        conds.append(TraceRow.final_tier == tier)
    if terminated:
        conds.append(TraceRow.terminated == terminated)
    if risk:
        conds.append(TraceRow.risk_level == risk)
    if q:
        conds.append(TraceRow.prompt_preview.ilike(f"%{q}%"))
    async with sessionmaker() as s:
        total = (await s.execute(select(func.count(TraceRow.id)).where(*conds))).scalar_one()
        rows = (await s.execute(select(TraceRow).where(*conds).order_by(TraceRow.created_at.desc())
                                .limit(limit).offset(offset))).scalars().all()
    return [row_to_dict(r) for r in rows], total


async def get_trace(sessionmaker, trace_id: str, scope: set[int] | None = None) -> dict | None:
    if storage := _catalyst(sessionmaker):
        return await storage.get_trace(trace_id, scope)
    async with sessionmaker() as s:
        row = await s.get(TraceRow, trace_id)
        if row is None or (scope is not None and row.api_key_id not in scope):
            return None
        steps = (await s.execute(select(StepRow).where(StepRow.trace_id == trace_id)
                                 .order_by(StepRow.seq))).scalars().all()
    return row_to_dict(row, list(steps))


async def set_feedback(sessionmaker, trace_id: str, rating: int | None, correct: bool | None,
                       scope: set[int] | None) -> bool:
    """Only the owner of a request may rate it (returns False otherwise, like a missing trace)."""
    if storage := _catalyst(sessionmaker):
        return await storage.set_feedback(trace_id, rating, correct, scope)
    async with sessionmaker() as s:
        row = await s.get(TraceRow, trace_id)
        if row is None or (scope is not None and row.api_key_id not in scope):
            return False
        row.feedback_rating, row.feedback_correct = rating, correct
        await s.commit()
    return True


async def summary(sessionmaker, window: str = "24h", scope: set[int] | None = None) -> dict:
    if storage := _catalyst(sessionmaker):
        return await storage.summary(window, scope)
    since = datetime.now(UTC) - WINDOWS.get(window, WINDOWS["24h"])
    conds = [TraceRow.created_at >= since, *_owned(scope)]
    async with sessionmaker() as s:
        base = select(TraceRow).where(*conds)
        totals = (await s.execute(select(
            func.count(TraceRow.id), func.coalesce(func.sum(TraceRow.shadow_cost_usd), 0),
            func.coalesce(func.sum(TraceRow.baseline_cost_usd), 0), func.avg(TraceRow.confidence),
            func.avg(TraceRow.llm_calls),
        ).where(*conds))).one()
        tiers = (await s.execute(select(TraceRow.final_tier, func.count()).where(*conds)
                                 .group_by(TraceRow.final_tier))).all()
        risk = (await s.execute(select(TraceRow.risk_level, func.count()).where(*conds)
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


BUCKETS = {"1h": (12, timedelta(minutes=5)), "24h": (24, timedelta(hours=1)), "7d": (28, timedelta(hours=6)),
           "30d": (30, timedelta(days=1))}


async def timeseries(sessionmaker, window: str = "24h", scope: set[int] | None = None) -> dict:
    """Requests, cost and latency per time bucket, for the console's charts."""
    if storage := _catalyst(sessionmaker):
        return await storage.timeseries(window, scope)
    window = window if window in BUCKETS else "24h"
    n, width = BUCKETS[window]
    end = datetime.now(UTC)
    start = end - n * width
    async with sessionmaker() as s:
        rows = (await s.execute(select(
            TraceRow.created_at, TraceRow.shadow_cost_usd, TraceRow.baseline_cost_usd, TraceRow.latency_ms,
            TraceRow.final_tier, TraceRow.terminated,
        ).where(TraceRow.created_at >= start, *_owned(scope)).order_by(TraceRow.created_at)
            .limit(50_000))).all()
    buckets = [{"t": (start + i * width).isoformat(), "requests": 0, "cost": 0.0, "baseline": 0.0, "lat": [],
                "tiers": {}, "cache_hits": 0} for i in range(n)]
    for created, cost, baseline, latency, tier, terminated in rows:
        created = created if created.tzinfo else created.replace(tzinfo=UTC)
        b = buckets[min(n - 1, max(0, int((created - start) / width)))]
        b["requests"] += 1
        b["cost"] += cost or 0.0
        b["baseline"] += baseline or 0.0
        b["lat"].append(latency or 0)
        b["tiers"][tier or "-"] = b["tiers"].get(tier or "-", 0) + 1
        b["cache_hits"] += terminated == "cache_hit"
    for b in buckets:
        lat = sorted(b.pop("lat"))
        b["p50_ms"], b["p95_ms"] = _pct(lat, 50), _pct(lat, 95)
        b["cost"], b["baseline"] = round(b["cost"], 6), round(b["baseline"], 6)
    return {"window": window, "bucket_seconds": int(width.total_seconds()), "buckets": buckets}


def _pct(values: list[int], p: int) -> int | None:
    if not values:
        return None
    return values[min(len(values) - 1, int(len(values) * p / 100))]


async def upsert_experience(sessionmaker, profile: str, embedder: str, key: str, vector: bytes,
                            outcomes: dict[str, float], source: str) -> None:
    if storage := _catalyst(sessionmaker):
        await storage.upsert_experience(profile, embedder, key, vector, outcomes, source)
        return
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
    if storage := _catalyst(sessionmaker):
        return await storage.load_experience(profile, embedder, limit)
    async with sessionmaker() as s:
        return list((await s.execute(select(ExperienceRow).where(
            ExperienceRow.profile == profile, ExperienceRow.embedder == embedder)
            .order_by(ExperienceRow.id).limit(limit))).scalars().all())


async def get_setting(sessionmaker, key: str, default):
    if storage := _catalyst(sessionmaker):
        return await storage.get_setting(key, default)
    from app.db.models import AppSetting

    async with sessionmaker() as s:
        row = await s.get(AppSetting, key)
    return default if row is None else row.value.get("v", default)


async def set_setting(sessionmaker, key: str, value) -> None:
    if storage := _catalyst(sessionmaker):
        await storage.set_setting(key, value)
        return
    from app.db.models import AppSetting

    async with sessionmaker() as s:
        row = await s.get(AppSetting, key)
        if row is None:
            s.add(AppSetting(key=key, value={"v": value}))
        else:
            row.value = {"v": value}
        await s.commit()


async def key_ids_of(sessionmaker, user_id: int) -> set[int]:
    if storage := _catalyst(sessionmaker):
        return await storage.key_ids_of(user_id)
    from app.db.models import ApiKey

    async with sessionmaker() as s:
        return set((await s.execute(select(ApiKey.id).where(ApiKey.user_id == user_id))).scalars().all())

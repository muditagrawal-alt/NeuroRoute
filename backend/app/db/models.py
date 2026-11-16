from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)  # stored lower-case
    name: Mapped[str] = mapped_column(String(80))
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(16), default="member")  # admin | member
    disabled: Mapped[bool] = mapped_column(Boolean, default=False)  # suspended by an admin
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AppSetting(Base):
    """Deployment settings an admin changes from the console (they override the environment defaults)."""
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)


class SessionRow(Base):
    """Browser sessions. Only the SHA-256 of the cookie token is stored."""
    __tablename__ = "sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ApiKey(Base):
    __tablename__ = "api_keys"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    prefix: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    # Owner (None for keys issued with the admin token) and last use, shown in the console.
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TraceRow(Base):
    __tablename__ = "traces"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    api_key_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    preset: Mapped[str] = mapped_column(String(16))
    prompt_preview: Mapped[str] = mapped_column(Text)
    features: Mapped[dict] = mapped_column(JSON)
    complexity: Mapped[float] = mapped_column(Float)
    estimator: Mapped[str] = mapped_column(String(32))
    risk_level: Mapped[str] = mapped_column(String(16))
    risk_reasons: Mapped[list] = mapped_column(JSON)
    plan: Mapped[dict] = mapped_column(JSON)
    plan_nodes: Mapped[list] = mapped_column(JSON)
    initial_tier: Mapped[str] = mapped_column(String(8))
    final_tier: Mapped[str] = mapped_column(String(8), index=True)
    escalations: Mapped[list] = mapped_column(JSON)
    confidence: Mapped[float] = mapped_column(Float)
    confidence_detail: Mapped[dict] = mapped_column(JSON)
    terminated: Mapped[str] = mapped_column(String(32))
    latency_ms: Mapped[int] = mapped_column(Integer)
    llm_calls: Mapped[int] = mapped_column(Integer)
    tokens_in: Mapped[int] = mapped_column(Integer)
    tokens_out: Mapped[int] = mapped_column(Integer)
    shadow_cost_usd: Mapped[float] = mapped_column(Float)
    baseline_cost_usd: Mapped[float] = mapped_column(Float)
    providers: Mapped[list] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    feedback_rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    feedback_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)


class StepRow(Base):
    __tablename__ = "trace_steps"
    id: Mapped[int] = mapped_column(primary_key=True)
    trace_id: Mapped[str] = mapped_column(ForeignKey("traces.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    attempt: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(32))
    tier: Mapped[str | None] = mapped_column(String(8), nullable=True)
    provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer)
    tokens_in: Mapped[int] = mapped_column(Integer)
    tokens_out: Mapped[int] = mapped_column(Integer)
    shadow_cost_usd: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(16))
    detail: Mapped[dict] = mapped_column(JSON)


class ExperienceRow(Base):
    """Experience-memory items learned online, so the self-optimizing loop survives restarts on
    hosts with ephemeral disks. One row per request (key = trace id); labels map tier → 0/1."""
    __tablename__ = "experience"
    __table_args__ = (UniqueConstraint("profile", "embedder", "key", name="uq_experience_item"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    profile: Mapped[str] = mapped_column(String(32), index=True)
    embedder: Mapped[str] = mapped_column(String(80))
    key: Mapped[str] = mapped_column(String(64))
    vector: Mapped[bytes] = mapped_column(LargeBinary)
    labels: Mapped[dict] = mapped_column(JSON)
    source: Mapped[str] = mapped_column(String(16))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

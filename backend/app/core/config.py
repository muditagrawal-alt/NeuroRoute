import re
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_DIR = BACKEND_DIR.parent
DEFAULT_DEV_KEY = "nr_dev_local"
DEFAULT_ADMIN_TOKEN = "change-me"


class Settings(BaseSettings):
    # Blank values (e.g. "NR_EMBEDDER=" copied from .env.example) fall back to the defaults below.
    model_config = SettingsConfigDict(env_file=(REPO_DIR / ".env", BACKEND_DIR / ".env"), extra="ignore",
                                      env_ignore_empty=True)

    # Cloud providers (free tiers). Only needed for the cloud / hybrid profiles.
    groq_api_key: str = ""
    gemini_api_key: str = ""
    nvidia_api_key: str = ""

    database_url: str = f"sqlite+aiosqlite:///{BACKEND_DIR / 'neuroroute.db'}"
    nr_storage_backend: str = "sqlalchemy"  # sqlalchemy | catalyst
    nr_redis_url: str = ""  # optional shared event bus and cross-replica memory invalidation
    admin_token: str = DEFAULT_ADMIN_TOKEN
    dev_api_key: str = DEFAULT_DEV_KEY
    cors_origins: str = "*"
    forwarded_allow_ips: str = "127.0.0.1,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16"
    nr_trust_vercel_headers: bool = True
    nr_proxy_shared_secret: str = ""
    nr_max_concurrent_inference: int = 64
    nr_max_sse_connections: int = 200

    # Deployment. In production the default dev key and admin token are refused, so a public URL
    # can't be used with the well-known local defaults.
    nr_env: str = "development"  # development | production
    # Optional key for a public demo: prefilled in the dashboard, rate-limited per IP and per day.
    public_demo_key: str = ""
    demo_rpm_per_ip: int = 8
    demo_daily_cap: int = 300
    demo_max_tokens: int = 1024

    # Accounts for the console. The first account created becomes the admin (sees all traffic).
    # None keeps local development convenient while requiring production deployments to opt in.
    nr_allow_signup: bool | None = None
    # Owner account, created (or promoted and re-keyed) on every start when both are set, so a deployment has
    # an admin without anyone signing up. Changing the password here and restarting resets it.
    nr_admin_email: str = ""
    nr_admin_password: str = ""
    session_days: int = 14
    # Per-account request limits (0 = unlimited): they protect the shared free-tier provider quotas.
    user_rpm: int = 30
    user_daily_cap: int = 1000
    # Hosted API call cap per non-admin account / IP visitor before BYOK is required (None = 5 in production, 0 in dev).
    nr_free_calls_limit: int | None = None

    config_dir: Path = BACKEND_DIR / "config"
    # Built web app (website/ → npm run build): landing pages at "/", console at "/app".
    site_dir: Path = REPO_DIR / "website" / "dist"
    docs_dir: Path = REPO_DIR / "data" / "docs"
    nr_load_sample_docs: bool | None = None
    artifacts_dir: Path = BACKEND_DIR / "artifacts"

    nr_conf_threshold: float = 0.75
    nr_max_escalations: int = 2
    nr_max_llm_calls: int = 8
    nr_request_timeout_s: float = 60.0
    nr_embedder: str = "auto"  # auto | fastembed | hashing
    nr_enable_web_search: bool = True
    nr_use_guard_model: bool = True
    # Which tier registry to load from config/: models.yaml (cloud free tiers), models.local.yaml
    # (Ollama, fully offline) or models.hybrid.yaml (local small tiers + cloud large tiers).
    nr_models_file: str = "models.yaml"
    ollama_base_url: str = "http://localhost:11434"
    nr_cache_enabled: bool = True
    nr_memory_enabled: bool = True

    def key_for(self, env_name: str | None) -> str:
        return (getattr(self, env_name.lower(), "") or "") if env_name else ""

    @property
    def models_path(self) -> Path:
        return self.config_dir / self.nr_models_file

    @property
    def production(self) -> bool:
        return self.nr_env.lower() in ("prod", "production")

    @property
    def free_calls_limit(self) -> int:
        if self.nr_free_calls_limit is not None:
            return max(0, self.nr_free_calls_limit)
        return 5 if self.production else 0

    @property
    def catalyst_storage(self) -> bool:
        return self.nr_storage_backend.strip().lower() == "catalyst"

    @property
    def signup_open_by_default(self) -> bool:
        """Resolve the signup policy from an explicit override or the environment's safe default."""
        if self.nr_allow_signup is not None:
            return self.nr_allow_signup
        return not self.production

    @property
    def should_index_docs(self) -> bool:
        """Use bundled demo policies only outside production unless an operator opts in."""
        bundled = (REPO_DIR / "data" / "docs").resolve()
        if self.docs_dir.resolve() != bundled:
            return True
        if self.nr_load_sample_docs is not None:
            return self.nr_load_sample_docs
        return not self.production

    @property
    def profile(self) -> str:
        """local | cloud | hybrid (or the registry file's stem): learned artifacts are per profile,
        because outcomes measured on one model ladder don't transfer to another."""
        name = Path(self.nr_models_file).name
        return {"models.yaml": "cloud", "models.local.yaml": "local", "models.hybrid.yaml": "hybrid"}.get(
            name, re.sub(r"^models\.|\.ya?ml$", "", name))

    def artifact_paths(self, embedder_name: str) -> tuple[Path, Path]:
        """(experience memory, confidence calibration) for this profile and embedder."""
        emb = re.sub(r"[^a-zA-Z0-9]+", "_", embedder_name).strip("_")
        return (self.artifacts_dir / f"experience-{self.profile}-{emb}.npz",
                self.artifacts_dir / f"confidence-{self.profile}.json")


@lru_cache
def get_settings() -> Settings:
    return Settings()

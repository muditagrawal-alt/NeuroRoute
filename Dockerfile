# NeuroRoute in one image: website at /, console at /app (sign-in at /login), OpenAI-compatible API at /v1.
# Works on Hugging Face Spaces (Docker SDK, port 7860), Render, Railway, Fly.io, Cloud Run or any host.
#   docker build -t neuroroute .
#   docker run -p 7860:7860 --env-file .env neuroroute     →  http://localhost:7860

# Stage 1: build the web app (static files only; Node is not in the final image).
FROM node:24-slim AS site
WORKDIR /site
COPY website/package.json website/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY website/ ./
RUN npm run build

# Stage 2: install Python dependencies in a build-only image. Keeping uv and its wheel cache
# out of the runtime image is important for hosts with small AppSail disk allocations.
FROM python:3.12-slim-bookworm AS backend-deps

# Catalyst AppSail is CPU-only and limited to 2 GB memory. Its container can omit optional
# local-ML dependencies and use the hashing embedder; normal builds retain the full profile.
ARG NR_INSTALL_ML=1
ARG NR_EMBEDDER=fastembed
ENV UV_LINK_MODE=copy HF_HOME=/app/.cache/huggingface FASTEMBED_CACHE_PATH=/app/.cache/fastembed
COPY --from=ghcr.io/astral-sh/uv:0.12.13 /uv /usr/local/bin/uv

WORKDIR /app/backend
# Dependencies first (cached layer), exactly as locked.
COPY backend/pyproject.toml backend/uv.lock ./
RUN if [ "$NR_INSTALL_ML" = "1" ]; then \
      uv sync --frozen --no-dev --extra ml --extra tools --extra postgres --no-install-project; \
      uv run --no-sync python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5')"; \
    else \
      uv sync --frozen --no-dev --extra tools --extra postgres --no-install-project; \
    fi && uv cache clean
RUN mkdir -p /app/.cache

# Stage 3: runtime. The app and writable data paths are owned by the unprivileged user at
# copy time, avoiding a recursive chown layer that duplicates the entire dependency tree.
FROM python:3.12-slim-bookworm
ARG NR_EMBEDDER=fastembed
ARG NR_STORAGE_BACKEND=sqlalchemy

# Containers default to the cloud profile (Groq + Gemini + NVIDIA). For the hybrid profile set
# NR_MODELS_FILE=models.hybrid.yaml and OLLAMA_BASE_URL to an Ollama server the container can reach.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    PORT=7860 NR_MODELS_FILE=models.yaml NR_EMBEDDER=${NR_EMBEDDER} \
    NR_STORAGE_BACKEND=${NR_STORAGE_BACKEND} NR_ENV=production \
    HF_HOME=/app/.cache/huggingface FASTEMBED_CACHE_PATH=/app/.cache/fastembed \
    FORWARDED_ALLOW_IPS=127.0.0.1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16

RUN useradd -m -u 1000 user && mkdir -p /app/backend /app/.cache && chown -R user:user /app
WORKDIR /app/backend
COPY --from=backend-deps --chown=user:user /app/backend/.venv ./.venv
COPY --from=backend-deps --chown=user:user /app/.cache /app/.cache

COPY --chown=user:user backend/app ./app
COPY --chown=user:user backend/config ./config
COPY --chown=user:user backend/artifacts ./artifacts
COPY --chown=user:user data /app/data
# Benchmark report for the dashboard's Benchmark tab (/v1/bench/latest)
COPY --chown=user:user bench/results /app/bench/results
COPY --from=site --chown=user:user /site/dist /app/website/dist

USER user
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"7860\")}/healthz', timeout=4)"
# One worker: routing state (quotas, circuit breakers, memory, cache, live events) lives in-process.
# Trust forwarded headers only from local/private proxy networks by default. Set FORWARDED_ALLOW_IPS to exact
# proxy addresses/CIDRs when your proxy runs elsewhere; never use "*" on a publicly reachable container.
CMD ["sh", "-c", "exec /app/backend/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port \"${X_ZOHO_CATALYST_LISTEN_PORT:-${PORT:-7860}}\" --proxy-headers --forwarded-allow-ips \"${FORWARDED_ALLOW_IPS}\""]

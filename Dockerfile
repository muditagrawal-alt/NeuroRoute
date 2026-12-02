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

# Stage 2: the gateway.
FROM python:3.12-slim-bookworm

# Catalyst AppSail is CPU-only and limited to 2 GB memory. Its container can omit optional
# local-ML dependencies and use the hashing embedder; normal builds retain the full profile.
ARG NR_INSTALL_ML=1
ARG NR_EMBEDDER=fastembed

# Containers default to the cloud profile (Groq + Gemini + NVIDIA). For the hybrid profile set
# NR_MODELS_FILE=models.hybrid.yaml and OLLAMA_BASE_URL to an Ollama server the container can reach.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy \
    PORT=7860 NR_MODELS_FILE=models.yaml NR_EMBEDDER=${NR_EMBEDDER} NR_ENV=production \
    HF_HOME=/app/.cache/huggingface FASTEMBED_CACHE_PATH=/app/.cache/fastembed \
    FORWARDED_ALLOW_IPS=127.0.0.1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16
COPY --from=ghcr.io/astral-sh/uv:0.12.13 /uv /usr/local/bin/uv

WORKDIR /app/backend
# Dependencies first (cached layer), exactly as locked.
COPY backend/pyproject.toml backend/uv.lock ./
RUN if [ "$NR_INSTALL_ML" = "1" ]; then \
      uv sync --frozen --no-dev --extra ml --extra tools --extra postgres --no-install-project; \
    else \
      uv sync --frozen --no-dev --extra tools --extra postgres --no-install-project; \
    fi
# Pre-download the embedding model so cold starts don't hit the network.
RUN if [ "$NR_INSTALL_ML" = "1" ]; then \
      uv run --no-sync python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5')"; \
    fi

COPY backend/app ./app
COPY backend/config ./config
COPY backend/artifacts ./artifacts
COPY data /app/data
# Benchmark report for the dashboard's Benchmark tab (/v1/bench/latest)
COPY bench/results /app/bench/results
COPY --from=site /site/dist /app/website/dist

RUN useradd -m -u 1000 user && chown -R user /app
USER user
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"7860\")}/healthz', timeout=4)"
# One worker: routing state (quotas, circuit breakers, memory, cache, live events) lives in-process.
# Trust forwarded headers only from local/private proxy networks by default. Set FORWARDED_ALLOW_IPS to exact
# proxy addresses/CIDRs when your proxy runs elsewhere; never use "*" on a publicly reachable container.
CMD ["sh", "-c", "uv run --no-sync uvicorn app.main:app --host 0.0.0.0 --port \"${X_ZOHO_CATALYST_LISTEN_PORT:-${PORT:-7860}}\" --proxy-headers --forwarded-allow-ips \"${FORWARDED_ALLOW_IPS}\""]

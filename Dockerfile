# Fundoscope in one image: the API, the background job worker, and the web app.
# Built and run by `docker compose up` (see docker-compose.yml and the README).
# No credentials, data, or models go into the image: they come from .env and the mounted
# data/ and models/ folders when the container starts.

# --- 1. Build the web app ---
FROM node:24-slim AS web
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# --- 2. The API, with the built web app ---
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.12.20 /uv /bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/app/data \
    MODELS_DIR=/app/models \
    WEB_DIR=/app/frontend/dist

WORKDIR /app/backend
# Dependencies first, so a code change doesn't reinstall them. No dev tools, no PyTorch.
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY backend/src ./src
RUN uv sync --locked --no-dev

COPY --from=web /app/frontend/dist /app/frontend/dist

EXPOSE 8020
# Bring the tables up to date, then serve. The worker starts with the API.
CMD ["sh", "-c", "fundoscope db upgrade && exec uvicorn fundoscope.api.main:app --host 0.0.0.0 --port 8020"]

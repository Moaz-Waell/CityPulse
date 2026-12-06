# syntax=docker/dockerfile:1
# CityPulse civic service image. Build context: ./backend (P0-01 build contract):
#   docker build -f backend/packages/civic/Dockerfile backend
ARG PYTHON_IMAGE=python:3.15-slim
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.13.10

FROM ${UV_IMAGE} AS uv

# ---------------------------------------------------------------- build stage
FROM ${PYTHON_IMAGE} AS builder
COPY --from=uv /uv /uvx /bin/
ENV UV_COMPILE_BYTECODE=1     UV_LINK_MODE=copy     UV_PYTHON_DOWNLOADS=never     UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /src

# 1) Third-party dependencies only (cached layer: changes only when the lockfile changes).
COPY pyproject.toml uv.lock ./
COPY packages/common/pyproject.toml packages/common/pyproject.toml
COPY packages/identity/pyproject.toml packages/identity/pyproject.toml
COPY packages/civic/pyproject.toml packages/civic/pyproject.toml
COPY packages/emergency/pyproject.toml packages/emergency/pyproject.toml
COPY packages/worker/pyproject.toml packages/worker/pyproject.toml
RUN --mount=type=cache,target=/root/.cache/uv     uv sync --frozen --no-dev --no-install-workspace --package citypulse-civic

# 2) Workspace sources, installed non-editable so the runtime stage needs no /src.
COPY packages ./packages
RUN --mount=type=cache,target=/root/.cache/uv     uv sync --frozen --no-dev --no-editable --package citypulse-civic

# ---------------------------------------------------------------- runtime stage
FROM ${PYTHON_IMAGE} AS runtime
RUN apt-get update     && apt-get install -y --no-install-recommends curl     && rm -rf /var/lib/apt/lists/*     && groupadd --system --gid 10001 app     && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app
COPY --from=builder --chown=app:app /app/.venv /app/.venv
# Alembic: run by the one-shot compose job migrate-civic (admin login), never by the service.
# The seed job (python -m civic.seed) uses the installed package + the manifest mounted at /seed.
COPY --from=builder /src/packages/civic/alembic.ini /app/alembic.ini
COPY --from=builder /src/packages/civic/migrations /app/migrations
ENV PATH="/app/.venv/bin:$PATH"     PYTHONUNBUFFERED=1     PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
USER app
EXPOSE 8000
CMD ["uvicorn","civic.main:app","--host","0.0.0.0","--port","8000","--proxy-headers","--forwarded-allow-ips","*"]

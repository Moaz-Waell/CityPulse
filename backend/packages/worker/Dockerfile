# syntax=docker/dockerfile:1
# CityPulse worker image (Redis Streams consumers + timers + e-KYC CV stack). Build context:
# ./backend (P0-01 build contract):
#   docker build -f backend/packages/worker/Dockerfile backend
# Python version decided by the P0-03 CV spike (backend/packages/worker/spike/RESULTS.md).
# The package keeps requires-python >=3.14, so switching is a one-line PYTHON_IMAGE change.
ARG PYTHON_IMAGE=python:3.15-slim
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.13.10

FROM ${UV_IMAGE} AS uv

# ---------------------------------------------------------------- build stage
FROM ${PYTHON_IMAGE} AS builder
COPY --from=uv /uv /uvx /bin/
# dlib is source-only: the compiler toolchain lives in this stage only. dlib's setup.py turns
# CMAKE_BUILD_PARALLEL_LEVEL into `make -j2` (keeps cc1plus within a ~4 GB Docker VM).
# Arabic fonts for the build-time digit-classifier training (ADR-014 §2): builder stage only, the
# runtime image gets the trained model, never the fonts. Noto Naskh (the synthetic test cards'
# font, part of fonts-noto-core) is excluded by train_digits.py itself.
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential cmake \
        fonts-hosny-amiri fonts-sil-lateef fonts-sil-scheherazade fonts-dejavu-core \
        fonts-freefont-ttf fonts-noto-core fonts-arabeyes \
    && dpkg -s fonts-hosny-amiri fonts-sil-lateef fonts-sil-scheherazade fonts-dejavu-core \
        fonts-freefont-ttf fonts-noto-core fonts-arabeyes >/dev/null \
    && rm -rf /var/lib/apt/lists/*
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    CMAKE_BUILD_PARALLEL_LEVEL=2
WORKDIR /src

# 1) Third-party dependencies incl. the `cv` extra (cached layer: changes only with the lockfile).
COPY pyproject.toml uv.lock ./
COPY packages/common/pyproject.toml packages/common/pyproject.toml
COPY packages/identity/pyproject.toml packages/identity/pyproject.toml
COPY packages/civic/pyproject.toml packages/civic/pyproject.toml
COPY packages/emergency/pyproject.toml packages/emergency/pyproject.toml
COPY packages/worker/pyproject.toml packages/worker/pyproject.toml
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-workspace --package citypulse-worker --extra cv

# 2) Workspace code only (src/ of each package the worker imports), installed non-editable.
#    Never packages/worker/spike/ (test cards, local face photos) or any tests/.
COPY packages/common/src packages/common/src
COPY packages/identity/src packages/identity/src
COPY packages/civic/src packages/civic/src
COPY packages/emergency/src packages/emergency/src
COPY packages/worker/src packages/worker/src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable --package citypulse-worker --extra cv

# 3) Train the National ID digit classifier (ADR-014 §2; fixed seed, ~15 s). No model file is
#    committed: every image build writes its own.
RUN /app/.venv/bin/python -m worker.identity.kyc.train_digits --out /opt/citypulse/models/digits.yml

# ---------------------------------------------------------------- runtime stage
FROM ${PYTHON_IMAGE} AS runtime
# Tesseract + Arabic/English data for e-KYC OCR; libstdc++/libgomp for the compiled dlib module.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        tesseract-ocr tesseract-ocr-ara tesseract-ocr-eng libstdc++6 libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app
COPY --from=builder --chown=app:app /app/.venv /app/.venv
COPY --from=builder --chown=app:app /opt/citypulse/models /opt/citypulse/models
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
USER app
HEALTHCHECK --interval=15s --timeout=5s --retries=3 CMD ["python", "-m", "worker.healthcheck"]
CMD ["python", "-m", "worker.main"]

# ---------------------------------------------------------------- cv-test stage (P2-02 AC2)
# Runtime + pytest for the `cv`-marked regression on the synthetic cards (only that file: other
# worker tests need dev-only packages such as respx). Never deployed: compose builds the
# `runtime` target. Tests and sample images are bind-mounted read-only:
#   docker build --target cv-test -t citypulse-worker-cv-test -f backend/packages/worker/Dockerfile backend
#   docker run --rm -v "$PWD/backend/packages/worker:/src/worker:ro" \
#     -v "$PWD/infra/seed/sample-images:/samples:ro" citypulse-worker-cv-test
FROM runtime AS cv-test
COPY --from=uv /uv /bin/
USER root
RUN uv pip install --python /app/.venv/bin/python --no-cache pytest
USER app
ENV KYC_SAMPLE_IMAGES=/samples
CMD ["python", "-m", "pytest", "-m", "cv", "-q", "-s", "-p", "no:cacheprovider", \
     "-o", "markers=cv: needs the cv extra", "/src/worker/tests/test_kyc_cv_regression.py"]

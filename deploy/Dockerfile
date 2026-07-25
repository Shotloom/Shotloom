# syntax=docker/dockerfile:1
# Immagine unica dei servizi Shotloom (ADR 0002). CPU di default; GPU via compose.gpu.yml.

# --- Stage 1: build della web app (React/TS → apps/web/dist) -------------------
FROM node:22-slim AS web
WORKDIR /web
RUN corepack enable
# manifest + lockfile del workspace prima delle sorgenti: cache dei layer di install
COPY pnpm-workspace.yaml pnpm-lock.yaml package.json ./
COPY apps ./apps
COPY packages ./packages
RUN pnpm install --frozen-lockfile
RUN pnpm --filter @shotloom/web build

# --- Stage 2: runtime Python + FFmpeg -----------------------------------------
FROM python:3.12-slim

# ffmpeg + curl (healthcheck) + toolchain build per llama-cpp-python (#22: senza
# build-essential/cmake l'install degli extra LLM falliva sul server)
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg curl build-essential cmake git \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY services ./services
COPY packages ./packages
COPY scripts ./scripts

RUN uv sync --locked --no-dev --all-packages

# VLM + caption (llama-cpp-python): opt-in, bakati nell'immagine così sopravvivono al
# `compose up --build` / recreate (#22) invece del pip manuale che spariva. Compila da
# sorgente (serve la toolchain sopra); per CPU-only si può usare il wheel index prebuilt.
# Attivare con:  docker build --build-arg WITH_LLM=1 ...
ARG WITH_LLM=0
RUN if [ "$WITH_LLM" = "1" ]; then \
      uv pip install --python .venv "llama-cpp-python>=0.3.0"; \
    fi

# la build statica della UI servita da services/api (default SHOTLOOM_WEB_DIST=apps/web/dist)
COPY --from=web /web/apps/web/dist ./apps/web/dist

ENV SHOTLOOM_MODELS_DIR=/models \
    SHOTLOOM_PROJECTS_DIR=/projects

EXPOSE 8000

CMD ["uv", "run", "--no-sync", "--package", "shotloom-api", \
     "uvicorn", "shotloom_api.main:app", "--host", "0.0.0.0", "--port", "8000"]

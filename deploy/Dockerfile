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

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg curl \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY services ./services
COPY packages ./packages
COPY scripts ./scripts

RUN uv sync --locked --no-dev --all-packages

# la build statica della UI servita da services/api (default SHOTLOOM_WEB_DIST=apps/web/dist)
COPY --from=web /web/apps/web/dist ./apps/web/dist

ENV SHOTLOOM_MODELS_DIR=/models \
    SHOTLOOM_PROJECTS_DIR=/projects

EXPOSE 8000

CMD ["uv", "run", "--no-sync", "--package", "shotloom-api", \
     "uvicorn", "shotloom_api.main:app", "--host", "0.0.0.0", "--port", "8000"]

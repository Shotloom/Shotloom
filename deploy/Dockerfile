# syntax=docker/dockerfile:1
# Immagine unica dei servizi Shotloom (ADR 0002). CPU di default; GPU via compose.gpu.yml.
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

ENV SHOTLOOM_MODELS_DIR=/models \
    SHOTLOOM_PROJECTS_DIR=/projects

EXPOSE 8000

CMD ["uv", "run", "--no-sync", "--package", "shotloom-api", \
     "uvicorn", "shotloom_api.main:app", "--host", "0.0.0.0", "--port", "8000"]

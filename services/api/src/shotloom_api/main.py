"""Shotloom API — entrypoint FastAPI (Fase 0: skeleton).

Sicurezza localhost (NFR5): le route /v1 richiedono il token di sessione
(env SHOTLOOM_TOKEN, oppure generato a ogni avvio e stampato nei log).
"""

import logging
import os
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

logger = logging.getLogger("shotloom.api")

TOKEN = os.environ.get("SHOTLOOM_TOKEN") or secrets.token_urlsafe(24)

_bearer = HTTPBearer(auto_error=False)


def require_token(credentials: HTTPAuthorizationCredentials | None = Security(_bearer)) -> None:
    """Dependency: rifiuta richieste senza il token di sessione."""
    if credentials is None or not secrets.compare_digest(credentials.credentials, TOKEN):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="token mancante o non valido",
        )


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    logging.basicConfig(level=logging.INFO)
    logger.info("Shotloom API avviata. Token di sessione: %s", TOKEN)
    yield


app = FastAPI(title="Shotloom API", version="0.1.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    """Healthcheck per Docker/CI: aperto, niente token."""
    return {"status": "ok"}


@app.get("/v1/status", dependencies=[Depends(require_token)])
def v1_status() -> dict[str, str]:
    return {"status": "ok", "version": app.version}

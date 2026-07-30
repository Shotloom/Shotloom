"""Shotloom API — progetti, job, timeline, artifacts, serve la web app.

Sicurezza localhost (NFR5): le route /v1 richiedono il token di sessione
(env SHOTLOOM_TOKEN, oppure generato a ogni avvio e stampato nei log).
La WebSocket lo riceve come query param `?token=` (il browser non manda header).
"""

import json
import logging
import os
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import (
    Depends,
    FastAPI,
    File,
    HTTPException,
    Query,
    Security,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from shotloom_media.ingest import ingest
from shotloom_types.io import atomic_write_json, load_project
from shotloom_types.project import (
    AudioMode,
    Branding,
    Durations,
    EditRhythm,
    EditRole,
    SubtitlesMode,
)
from shotloom_types.timeline import Timeline

from .jobs import JobManager, read_job
from .projects import ProjectRegistry, UnknownProjectError, list_projects

logger = logging.getLogger("shotloom.api")

TOKEN = os.environ.get("SHOTLOOM_TOKEN") or secrets.token_urlsafe(24)
# opt-in: espone il token alla UI senza copiarlo dai log (#26). Default OFF → il gate
# manuale resta (NFR5: niente API aperta a qualunque processo locale).
AUTOTOKEN = os.environ.get("SHOTLOOM_AUTOTOKEN") == "1"
WEB_DIST = Path(os.environ.get("SHOTLOOM_WEB_DIST", "apps/web/dist"))
ARTIFACT_PREFIXES = ("proxy/", "exports/", "analysis/", "timeline/")

_bearer = HTTPBearer(auto_error=False)
registry = ProjectRegistry()
manager = JobManager(use_subprocess=os.environ.get("SHOTLOOM_JOBS_INPROCESS") != "1")


def require_token(credentials: HTTPAuthorizationCredentials | None = Security(_bearer)) -> None:
    """Dependency: rifiuta richieste senza il token di sessione."""
    if credentials is None or not secrets.compare_digest(credentials.credentials, TOKEN):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="token mancante o non valido",
        )


def _project_dir(project_id: str) -> Path:
    try:
        return registry.get(project_id)
    except UnknownProjectError:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "progetto sconosciuto (ri-registrare con POST /v1/projects)",
        ) from None


class CreateProjectRequest(BaseModel):
    # #40: nome obbligatorio per utenti; dir opzionale solo power-user / legacy
    name: str | None = None
    dir: str | None = None


class ImportRequest(BaseModel):
    files: list[str]


class JobRequest(BaseModel):
    type: str
    params: dict[str, str] = {}


class ExportRequest(BaseModel):
    platform: str
    hw: bool = False
    subtitles_mode: str | None = None  # off / sidecar / burn (#3)
    branding: bool = True  # intro/outro di canale; False = salta per questo render (#17)


class SettingsPatch(BaseModel):
    # durata/teaser per piattaforma (#30): {"tiktok": {"mode": "target", "target_ms": 60000}}
    durations: dict[str, Durations] | None = None
    # intro/outro per piattaforma (#17): {"youtube": {"intro": "branding/yt.mp4"}}
    branding: dict[str, Branding] | None = None
    # ritmo + strategia di montaggio (#4)
    edit_rhythm: EditRhythm | None = None
    # scelte per-progetto che ora persistono (#6/#2/#3): prima solo React, reload = default.
    # Applicate solo se presenti nel body (model_fields_set) → un null esplicito è valido.
    language: str | None = None  # lingua parlato / ASR (#6)
    audio_mode: str | None = None  # ref / best_mic / follow_video (#2)
    subtitles_mode: str | None = None  # off / sidecar / burn (#3)
    subtitle_language: str | None = None  # null = come parlato (#3)


class CameraRolesPatch(BaseModel):
    # ruoli di montaggio per lo speaker_follow (#4): {"cam_a": "speaker_a", ...}
    edit_roles: dict[str, str | None]


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    logging.basicConfig(level=logging.INFO)
    manager.start()
    logger.info("Shotloom API avviata. Token di sessione: %s", TOKEN)
    yield
    await manager.stop()


app = FastAPI(title="Shotloom API", version="0.1.0", lifespan=lifespan)

# CORS: lo studio OpenCut (apps/studio, porta diversa in dev) chiama l'API cross-origin.
# In prod stanno dietro lo stesso host (proxy), ma in locale sono origini diverse. Il
# token viaggia in header Authorization → serve il preflight. Solo localhost/127.0.0.1.
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    """Healthcheck per Docker/CI: aperto, niente token."""
    return {"status": "ok"}


@app.get("/v1/session-token")
def session_token() -> dict[str, str]:
    """Consegna il token alla UI senza copiarlo dai log (#26).

    Solo se l'operatore ha abilitato SHOTLOOM_AUTOTOKEN=1 (comodo in locale
    single-user). Default off → 404 e la UI mostra il gate manuale.
    """
    if not AUTOTOKEN:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "auth automatica disabilitata")
    return {"token": TOKEN}


@app.get("/v1/status", dependencies=[Depends(require_token)])
def v1_status() -> dict[str, str]:
    return {"status": "ok", "version": app.version}


def _has_module(name: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(name) is not None


@app.get("/v1/capabilities", dependencies=[Depends(require_token)])
def capabilities() -> dict[str, bool]:
    """Cosa può fare questo runtime (#22): l'API sta su anche senza LLM.

    La UI usa questi flag per marcare VLM/caption come "non disponibili" invece di
    far cliccare un job che fallirà. faster-whisper è dipendenza dura; VLM e caption
    richiedono l'extra opzionale llama-cpp-python.
    """
    llama = _has_module("llama_cpp")
    return {"asr": _has_module("faster_whisper"), "vlm": llama, "caption": llama}


@app.get("/v1/projects", dependencies=[Depends(require_token)])
def list_projects_ep() -> dict[str, Any]:
    """Progetti sotto SHOTLOOM_PROJECTS_DIR per il picker UI (niente path a mano, #12)."""
    return {"projects": list_projects()}


@app.post("/v1/projects", dependencies=[Depends(require_token)])
def create_project_ep(body: CreateProjectRequest) -> dict[str, Any]:
    """Crea/apri progetto. Preferito: solo `name` → cartella sotto SHOTLOOM_PROJECTS_DIR (#40)."""
    from .projects import allocate_project_dir

    if body.dir:
        project_dir = body.dir
        project = registry.register(project_dir, body.name)
    else:
        name = (body.name or "").strip()
        if not name:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "serve un nome progetto (o dir per power-user)",
            )
        try:
            project_dir = str(allocate_project_dir(name))
        except ValueError as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
        project = registry.register(project_dir, name)
    return {"id": str(project.id), "dir": str(project_dir), "name": project.name}


@app.get("/v1/projects/{project_id}", dependencies=[Depends(require_token)])
def get_project(project_id: str) -> dict[str, Any]:
    project_dir = _project_dir(project_id)
    project = load_project(project_dir)
    return {"id": project_id, "dir": str(project_dir), "project": project.model_dump(mode="json")}


@app.post("/v1/projects/{project_id}/import", dependencies=[Depends(require_token)])
def import_ep(project_id: str, body: ImportRequest) -> dict[str, Any]:
    project_dir = _project_dir(project_id)
    project = ingest(project_dir, [Path(f) for f in body.files])
    return {"cameras": [c.model_dump(mode="json") for c in project.cameras]}


@app.post("/v1/projects/{project_id}/import-upload", dependencies=[Depends(require_token)])
async def import_upload_ep(project_id: str, files: list[UploadFile] = File(...)) -> dict[str, Any]:
    """Upload dal browser: salva in inbox/ (streaming, niente file in RAM).

    Ritorna i path salvati: l'UI avvia poi il job `ingest` su di essi.
    """
    project_dir = _project_dir(project_id)
    inbox = project_dir / "inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    for upload in files:
        # mai fidarsi del filename client: solo il nome, niente path
        name = Path(upload.filename or "clip").name
        dest = inbox / name
        with dest.open("wb") as out:
            while chunk := await upload.read(1 << 20):
                out.write(chunk)
        saved.append(str(dest))
    return {"files": saved}


@app.post("/v1/projects/{project_id}/jobs", dependencies=[Depends(require_token)])
def create_job(project_id: str, body: JobRequest) -> dict[str, Any]:
    project_dir = _project_dir(project_id)
    job = manager.create(project_dir, project_id, body.type, body.params)
    return job.model_dump(mode="json")


@app.get("/v1/projects/{project_id}/jobs/{job_id}", dependencies=[Depends(require_token)])
def get_job(project_id: str, job_id: str) -> dict[str, Any]:
    project_dir = _project_dir(project_id)
    job_path = project_dir / "jobs" / f"{job_id}.json"
    if not job_path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "job sconosciuto")
    return read_job(job_path).model_dump(mode="json")


@app.get("/v1/projects/{project_id}/timeline/{platform}", dependencies=[Depends(require_token)])
def get_timeline(project_id: str, platform: str) -> dict[str, Any]:
    project_dir = _project_dir(project_id)
    path = project_dir / "timeline" / f"edit_{platform}.json"
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"timeline {platform} non trovata")
    timeline = Timeline.model_validate(json.loads(path.read_text(encoding="utf-8")))
    return timeline.model_dump(mode="json")


@app.put("/v1/projects/{project_id}/timeline/{platform}", dependencies=[Depends(require_token)])
def put_timeline(project_id: str, platform: str, timeline: Timeline) -> dict[str, str]:
    project_dir = _project_dir(project_id)
    if timeline.platform.value != platform:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "platform del body diversa dal path")
    atomic_write_json(
        project_dir / "timeline" / f"edit_{platform}.json",
        timeline.model_dump(mode="json", exclude_none=True),
    )
    return {"status": "ok"}


@app.post("/v1/projects/{project_id}/export", dependencies=[Depends(require_token)])
def export_ep(project_id: str, body: ExportRequest) -> dict[str, Any]:
    project_dir = _project_dir(project_id)
    params: dict[str, str] = {"platform": body.platform}
    if body.hw:
        params["hw"] = "1"
    if body.subtitles_mode:
        params["subtitles_mode"] = body.subtitles_mode
    if not body.branding:
        params["no_branding"] = "1"
    job = manager.create(project_dir, project_id, "export", params)
    return job.model_dump(mode="json")


@app.patch("/v1/projects/{project_id}/settings", dependencies=[Depends(require_token)])
def patch_settings(project_id: str, body: SettingsPatch) -> dict[str, Any]:
    """Aggiorna i settings del progetto: durata/teaser (#30), intro/outro (#17),
    ritmo (#4), e le scelte lingua/audio/sottotitoli (#6/#2/#3) che ora persistono."""
    project_dir = _project_dir(project_id)
    project = load_project(project_dir)
    if body.durations is not None:
        project.settings.durations = body.durations
    if body.branding is not None:
        project.settings.branding = body.branding
    if body.edit_rhythm is not None:
        project.settings.edit_rhythm = body.edit_rhythm
    # applica solo i campi realmente inviati (un null esplicito è un valore valido)
    sent = body.model_fields_set
    if "language" in sent and body.language:
        project.settings.language = body.language
    if "audio_mode" in sent:
        project.settings.audio_mode = AudioMode(body.audio_mode) if body.audio_mode else None
    if "subtitles_mode" in sent:
        project.settings.subtitles_mode = (
            SubtitlesMode(body.subtitles_mode) if body.subtitles_mode else None
        )
    if "subtitle_language" in sent:
        project.settings.subtitle_language = body.subtitle_language
    atomic_write_json(
        project_dir / "project.json", project.model_dump(mode="json", exclude_none=True)
    )
    return {"status": "ok", "settings": project.settings.model_dump(mode="json", exclude_none=True)}


@app.patch("/v1/projects/{project_id}/cameras", dependencies=[Depends(require_token)])
def patch_cameras(project_id: str, body: CameraRolesPatch) -> dict[str, Any]:
    """Assegna i ruoli di montaggio alle camere (speaker_a/speaker_b/wide/other, #4)."""
    project_dir = _project_dir(project_id)
    project = load_project(project_dir)
    for cam in project.cameras:
        if cam.id in body.edit_roles:
            value = body.edit_roles[cam.id]
            cam.edit_role = EditRole(value) if value else None
    atomic_write_json(
        project_dir / "project.json", project.model_dump(mode="json", exclude_none=True)
    )
    return {"status": "ok", "cameras": [c.model_dump(mode="json") for c in project.cameras]}


@app.api_route(
    "/v1/projects/{project_id}/artifacts/{relpath:path}",
    methods=["GET", "HEAD"],
    dependencies=[Depends(require_token)],
)
def artifact(project_id: str, relpath: str) -> FileResponse:
    project_dir = _project_dir(project_id)
    if not relpath.startswith(ARTIFACT_PREFIXES):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "path non consentito")
    path = (project_dir / relpath).resolve()
    if not path.is_relative_to(project_dir.resolve()) or not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "artifact non trovato")
    # mai servire file temporanei di export (#38)
    if path.name.endswith(".tmp"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "artifact non trovato")
    return FileResponse(path)


@app.websocket("/v1/ws/jobs/{job_id}")
async def ws_job(websocket: WebSocket, job_id: str, token: str = Query(default="")) -> None:
    if token != TOKEN:
        await websocket.close(code=4401)
        return
    await manager.connect(job_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(job_id, websocket)


if WEB_DIST.is_dir():
    app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")

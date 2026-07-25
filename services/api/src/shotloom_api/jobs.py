"""Job manager: coda seriale, worker in subprocess, broadcast WebSocket.

- Un job alla volta (CPU/GPU non si saturano; ordine deterministico)
- Worker in subprocess (crash del worker ≠ crash dell'API, NFR6)
- Il file jobs/<id>.json è la fonte di verità: il manager lo rilegge e basta
"""

from __future__ import annotations

import asyncio
import json
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import WebSocket
from shotloom_types.io import atomic_write_json
from shotloom_types.job import Job, Status, Type

from .job_worker import JOB_FUNCS


def read_job(job_path: Path) -> Job:
    return Job.model_validate(json.loads(job_path.read_text(encoding="utf-8")))


class JobManager:
    def __init__(self, *, use_subprocess: bool = True, poll_s: float = 0.5) -> None:
        self.use_subprocess = use_subprocess
        self.poll_s = poll_s
        # la queue va creata su un loop vivo (start()): asyncio.Queue si lega al
        # primo loop che la usa e non si risveglia su loop successivi (es. test
        # con più TestClient → più loop)
        self._queue: asyncio.Queue[tuple[Path, Path]] | None = None
        self._params: dict[str, dict[str, str]] = {}
        self._sockets: dict[str, set[WebSocket]] = {}
        self._runner: asyncio.Task[None] | None = None

    def start(self) -> None:
        self._queue = asyncio.Queue()
        self._runner = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._runner:
            self._runner.cancel()
            self._runner = None

    # --- creazione e lettura -----------------------------------------------

    def create(
        self,
        project_dir: Path,
        project_id: str,
        job_type: str,
        params: dict[str, str] | None = None,
    ) -> Job:
        jobs_dir = project_dir / "jobs"
        jobs_dir.mkdir(parents=True, exist_ok=True)
        job = Job(
            id=uuid.uuid4(),
            type=Type(job_type),
            project_id=uuid.UUID(project_id),
            status=Status.queued,
            progress=0.0,
            created_at=datetime.now(UTC),
        )
        job_path = jobs_dir / f"{job.id}.json"
        atomic_write_json(job_path, job.model_dump(mode="json"))
        self._params[str(job.id)] = params or {}
        if self._queue is None:
            raise RuntimeError("JobManager non avviato (start() non chiamato)")
        self._queue.put_nowait((project_dir, job_path))
        return job

    # --- coda ----------------------------------------------------------------

    async def _loop(self) -> None:
        queue = self._queue
        if queue is None:
            raise RuntimeError("JobManager non avviato")
        while True:
            project_dir, job_path = await queue.get()
            try:
                await self._run(project_dir, job_path)
            except Exception:
                continue  # un job rotto non ferma la coda

    async def _run(self, project_dir: Path, job_path: Path) -> None:
        params = self._params.pop(job_path.stem, {})
        if self.use_subprocess:
            await self._run_subprocess(project_dir, job_path, params)
        else:
            await self._run_inprocess(project_dir, job_path, params)
        await self._broadcast(job_path, final=True)

    async def _run_subprocess(
        self, project_dir: Path, job_path: Path, params: dict[str, str]
    ) -> None:
        param_args = [f"--{k}={v}" for k, v in params.items()]
        # stderr su file: con PIPE non drenata llama-cpp riempie il buffer (~64KB)
        # e il worker si blocca su write (wchan sock_alloc_send_pskb) — job "running" fantasma.
        log_path = job_path.with_suffix(".log")
        log_f = log_path.open("wb")
        try:
            proc = await asyncio.create_subprocess_exec(
                sys.executable,
                "-m",
                "shotloom_api.job_worker",
                "--job",
                str(job_path),
                "--dir",
                str(project_dir),
                *param_args,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=log_f,
            )
            while True:
                try:
                    await asyncio.wait_for(asyncio.shield(proc.wait()), timeout=self.poll_s)
                    break
                except TimeoutError:
                    await self._broadcast(job_path, final=False)
        finally:
            log_f.close()
        if proc.returncode != 0:
            job = read_job(job_path)
            # worker morto prima di scrivere un esito (crash, o argparse che rifiuta
            # gli argomenti prima ancora di passare a running): non resti appeso a queued
            if job.status not in (Status.succeeded, Status.failed, Status.cancelled):
                job.status = Status.failed
                err = ""
                try:
                    err = log_path.read_text(encoding="utf-8", errors="replace")[-500:]
                except OSError:
                    pass
                job.error = f"worker terminato (rc={proc.returncode}): {err}"
                job.finished_at = datetime.now(UTC)
                atomic_write_json(job_path, job.model_dump(mode="json"))

    async def _run_inprocess(
        self, project_dir: Path, job_path: Path, params: dict[str, str]
    ) -> None:
        job = read_job(job_path)
        job.status = Status.running
        atomic_write_json(job_path, job.model_dump(mode="json"))
        await self._broadcast(job_path, final=False)
        try:
            func = JOB_FUNCS[job.type.value]
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(None, func, project_dir, params)
            job.status = Status.succeeded
            job.progress = 1.0
        except Exception as exc:
            job.status = Status.failed
            job.error = str(exc)
        job.finished_at = datetime.now(UTC)
        atomic_write_json(job_path, job.model_dump(mode="json"))

    # --- websocket -------------------------------------------------------------

    async def connect(self, job_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self._sockets.setdefault(job_id, set()).add(ws)

    def disconnect(self, job_id: str, ws: WebSocket) -> None:
        if job_id in self._sockets:
            self._sockets[job_id].discard(ws)

    async def _broadcast(self, job_path: Path, *, final: bool) -> None:
        sockets = self._sockets.get(job_path.stem)
        if not sockets:
            return
        job = read_job(job_path)
        if final:
            event = "completed" if job.status == Status.succeeded else "failed"
        else:
            event = "progress"
        payload = {"event": event, "job": job.model_dump(mode="json")}
        dead: list[WebSocket] = []
        for ws in list(sockets):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(job_path.stem, ws)

"""Test worker: heartbeat di fase durante i job lunghi (#9)."""

from __future__ import annotations

import json
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from shotloom_api import job_worker
from shotloom_types.io import atomic_write_json
from shotloom_types.job import Job, Status, Type


def _write_job(tmp_path: Path, job_type: Type) -> tuple[Job, Path]:
    job = Job(
        id=uuid.uuid4(),
        type=job_type,
        project_id=uuid.uuid4(),
        status=Status.queued,
        progress=0.0,
        created_at=datetime.now(UTC),
    )
    path = tmp_path / f"{job.id}.json"
    atomic_write_json(path, job.model_dump(mode="json"))
    return job, path


def test_heartbeat_writes_phase_and_elapsed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(job_worker, "HEARTBEAT_S", 0.02)
    written: list[str | None] = []
    real_write = job_worker.atomic_write_json

    def spy(path: Path, payload: dict) -> None:  # type: ignore[type-arg]
        written.append(payload.get("message"))
        real_write(path, payload)

    monkeypatch.setattr(job_worker, "atomic_write_json", spy)
    # job lento finto → il heartbeat deve scattare mentre "lavora"
    monkeypatch.setitem(job_worker.JOB_FUNCS, "analyze_sync", lambda d, p: time.sleep(0.2))

    _job, job_path = _write_job(tmp_path, Type.analyze_sync)
    rc = job_worker.run_job(job_path, tmp_path, {})

    assert rc == 0
    # almeno un heartbeat con fase + secondi ("sincronizzazione audio — Ns")
    assert any(m and "—" in m for m in written), written
    # esito finale coerente: message azzerato, succeeded
    final = Job.model_validate(json.loads(job_path.read_text(encoding="utf-8")))
    assert final.status == Status.succeeded
    assert final.message is None


def test_no_heartbeat_leak_on_fast_job(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Job istantaneo: nessun heartbeat, esito pulito (il thread non resta appeso)."""
    monkeypatch.setattr(job_worker, "HEARTBEAT_S", 5.0)
    monkeypatch.setitem(job_worker.JOB_FUNCS, "analyze_sync", lambda d, p: None)
    _job, job_path = _write_job(tmp_path, Type.analyze_sync)
    rc = job_worker.run_job(job_path, tmp_path, {})
    assert rc == 0
    assert Job.model_validate(json.loads(job_path.read_text(encoding="utf-8"))).status == (
        Status.succeeded
    )


def test_every_job_type_has_worker_and_is_in_schema() -> None:
    # regressione #3: il tipo "subtitles" mancava dall'enum Job.type (job fuori schema)
    assert Type("subtitles") == Type.subtitles
    for t in Type:
        assert t.value in job_worker.JOB_FUNCS, f"job type senza worker: {t.value}"

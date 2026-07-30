"""Test end-to-end dell'API: progetti, import, job+WS, timeline, artifacts."""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from shotloom_api import main as api_main
from shotloom_api.job_worker import JOB_FUNCS
from shotloom_api.main import TOKEN, app

AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    # in test i job girano in-process (niente subprocess), con funzioni finte
    monkeypatch.setattr(api_main.manager, "use_subprocess", False)
    monkeypatch.setattr(api_main.manager, "poll_s", 0.05)
    with TestClient(app) as c:
        yield c


def _register(client: TestClient, project_dir: Path) -> str:
    resp = client.post("/v1/projects", json={"dir": str(project_dir)}, headers=AUTH)
    assert resp.status_code == 200, resp.text
    return resp.json()["id"]


def test_auth_required(client: TestClient) -> None:
    assert client.get("/v1/projects/x").status_code == 401
    assert client.get("/health").status_code == 200  # aperto


def test_session_token_opt_in(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """#26: token auto solo con SHOTLOOM_AUTOTOKEN; default off = gate manuale (NFR5)."""
    assert client.get("/v1/session-token").status_code == 404  # default: disabilitato
    monkeypatch.setattr(api_main, "AUTOTOKEN", True)
    resp = client.get("/v1/session-token")
    assert resp.status_code == 200
    assert resp.json()["token"] == TOKEN


def test_capabilities(client: TestClient) -> None:
    """#22: l'API dichiara cosa può fare (l'app sta su anche senza LLM)."""
    resp = client.get("/v1/capabilities", headers=AUTH)
    assert resp.status_code == 200
    caps = resp.json()
    assert set(caps) == {"asr", "vlm", "caption"}
    assert caps["asr"] is True  # faster-whisper è dipendenza dura
    assert caps["vlm"] == caps["caption"]  # entrambi guidati dall'extra llama-cpp-python


def test_list_projects(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """#12: GET /v1/projects elenca i progetti su disco per il picker UI."""
    monkeypatch.setenv("SHOTLOOM_PROJECTS_DIR", str(tmp_path))
    from shotloom_media.ingest import create_project

    create_project(tmp_path / "alpha")
    create_project(tmp_path / "beta")
    resp = client.get("/v1/projects", headers=AUTH)
    assert resp.status_code == 200
    projects = resp.json()["projects"]
    names = {p["name"] for p in projects}
    assert {"alpha", "beta"} <= names
    assert all({"id", "name", "dir", "cameras"} <= set(p) for p in projects)


def test_create_project_by_name(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """#40: POST /v1/projects con solo name — niente path dal client."""
    monkeypatch.setenv("SHOTLOOM_PROJECTS_DIR", str(tmp_path))
    resp = client.post("/v1/projects", json={"name": "Intervista Obama"}, headers=AUTH)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["name"] == "Intervista Obama"
    assert (tmp_path / "intervista-obama" / "project.json").is_file()
    assert body["id"]
    # seconda creazione stesso nome → slug-2
    resp2 = client.post("/v1/projects", json={"name": "Intervista Obama"}, headers=AUTH)
    assert resp2.status_code == 200
    assert (tmp_path / "intervista-obama-2" / "project.json").is_file()


def test_create_and_get_project(client: TestClient, tmp_path: Path) -> None:
    project_id = _register(client, tmp_path / "proj")
    resp = client.get(f"/v1/projects/{project_id}", headers=AUTH)
    assert resp.status_code == 200
    body = resp.json()
    assert body["project"]["name"] == "proj"
    assert body["project"]["cameras"] == []
    assert (tmp_path / "proj" / "project.json").is_file()


def test_import(client: TestClient, tmp_path: Path, cfr_clip: Path) -> None:
    project_id = _register(client, tmp_path / "proj")
    resp = client.post(
        f"/v1/projects/{project_id}/import",
        json={"files": [str(cfr_clip)]},
        headers=AUTH,
    )
    assert resp.status_code == 200, resp.text
    cameras = resp.json()["cameras"]
    assert [c["id"] for c in cameras] == ["cam_a"]
    assert (tmp_path / "proj" / "proxy" / "cam_a.mp4").is_file()


def test_import_upload(client: TestClient, tmp_path: Path) -> None:
    project_id = _register(client, tmp_path / "proj")
    payload = b"\x00\x01\x02" * 100
    resp = client.post(
        f"/v1/projects/{project_id}/import-upload",
        files=[("files", ("clip_a.mp4", payload, "video/mp4"))],
        headers=AUTH,
    )
    assert resp.status_code == 200, resp.text
    saved = resp.json()["files"]
    assert len(saved) == 1
    assert saved[0].endswith("clip_a.mp4")
    # mai path dal client: il file finisce in inbox/ del progetto
    assert (tmp_path / "proj" / "inbox" / "clip_a.mp4").read_bytes() == payload


def test_job_lifecycle_and_ws(client: TestClient, tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    gate = threading.Event()
    monkeypatch.setitem(JOB_FUNCS, "analyze_sync", lambda d, p: gate.wait(5))
    project_id = _register(client, tmp_path / "proj")

    created = client.post(
        f"/v1/projects/{project_id}/jobs",
        json={"type": "analyze_sync"},
        headers=AUTH,
    )
    assert created.status_code == 200, created.text
    job_id = created.json()["id"]

    with client.websocket_connect(f"/v1/ws/jobs/{job_id}?token={TOKEN}") as ws:
        gate.set()
        for _ in range(20):
            msg = ws.receive_json()
            if msg["event"] == "completed":
                break
        else:
            pytest.fail("nessun evento completed ricevuto")
    assert msg["job"]["status"] == "succeeded"

    resp = client.get(f"/v1/projects/{project_id}/jobs/{job_id}", headers=AUTH)
    assert resp.json()["status"] == "succeeded"
    assert resp.json()["finished_at"] is not None


def test_job_failed(client: TestClient, tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    def boom(d: Path, p: dict) -> None:
        raise RuntimeError("errore di prova")

    monkeypatch.setitem(JOB_FUNCS, "analyze_scores", lambda d, p: boom(d, p))
    project_id = _register(client, tmp_path / "proj")
    created = client.post(
        f"/v1/projects/{project_id}/jobs",
        json={"type": "analyze_scores"},
        headers=AUTH,
    )
    job_id = created.json()["id"]
    for _ in range(50):
        status = client.get(f"/v1/projects/{project_id}/jobs/{job_id}", headers=AUTH).json()[
            "status"
        ]
        if status in ("succeeded", "failed"):
            break
        time.sleep(0.05)
    assert status == "failed"
    body = client.get(f"/v1/projects/{project_id}/jobs/{job_id}", headers=AUTH).json()
    assert "errore di prova" in body["error"]


def test_timeline_roundtrip(client: TestClient, tmp_path: Path) -> None:
    project_id = _register(client, tmp_path / "proj")
    timeline = {
        "schema_version": "1.0",
        "platform": "youtube",
        "tracks": [
            {
                "id": "program",
                "kind": "video",
                "role": "program",
                "clips": [
                    {
                        "camera_id": "cam_a",
                        "src_in_ms": 0,
                        "src_out_ms": 1000,
                        "timeline_in_ms": 0,
                        "timeline_out_ms": 1000,
                    }
                ],
            }
        ],
    }
    resp = client.put(f"/v1/projects/{project_id}/timeline/youtube", json=timeline, headers=AUTH)
    assert resp.status_code == 200, resp.text

    got = client.get(f"/v1/projects/{project_id}/timeline/youtube", headers=AUTH)
    assert got.status_code == 200
    assert got.json()["tracks"][0]["clips"][0]["src_out_ms"] == 1000

    wrong = dict(timeline, platform="tiktok")
    resp = client.put(f"/v1/projects/{project_id}/timeline/youtube", json=wrong, headers=AUTH)
    assert resp.status_code == 400


def test_export_job_params(client: TestClient, tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    seen: dict[str, str] = {}
    monkeypatch.setitem(JOB_FUNCS, "export", lambda d, p: seen.update(p))
    project_id = _register(client, tmp_path / "proj")
    resp = client.post(
        f"/v1/projects/{project_id}/export",
        json={"platform": "tiktok", "hw": True},
        headers=AUTH,
    )
    assert resp.status_code == 200
    for _ in range(50):
        if seen:
            break
        time.sleep(0.05)
    assert seen["platform"] == "tiktok"
    assert seen["hw"] == "1"


def test_new_job_types_accepted(client: TestClient, tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """analyze_vlm e caption (Fase 8) sono tipi validi e passano dalla coda job."""
    ran: list[str] = []
    monkeypatch.setitem(JOB_FUNCS, "analyze_vlm", lambda d, p: ran.append("vlm"))
    monkeypatch.setitem(JOB_FUNCS, "caption", lambda d, p: ran.append("caption"))
    project_id = _register(client, tmp_path / "proj")

    for job_type in ("analyze_vlm", "caption"):
        created = client.post(
            f"/v1/projects/{project_id}/jobs", json={"type": job_type}, headers=AUTH
        )
        assert created.status_code == 200, created.text
        job_id = created.json()["id"]
        for _ in range(50):
            status = client.get(f"/v1/projects/{project_id}/jobs/{job_id}", headers=AUTH).json()[
                "status"
            ]
            if status in ("succeeded", "failed"):
                break
            time.sleep(0.05)
        assert status == "succeeded"
    assert set(ran) == {"vlm", "caption"}


def test_worker_ingest_accepts_files_arg(tmp_path: Path, cfr_clip: Path) -> None:
    """Regressione: il worker deve accettare --files (path upload→ingest della UI).

    Prima l'argparse non conosceva --files e usciva rc=2 → job ingest sempre fallito.
    """
    import uuid
    from datetime import UTC, datetime

    from shotloom_api import job_worker
    from shotloom_media.ingest import create_project
    from shotloom_types.io import atomic_write_json
    from shotloom_types.job import Job, Status, Type

    project = create_project(tmp_path / "proj")
    job = Job(
        id=uuid.uuid4(),
        type=Type.ingest,
        project_id=project.id,
        status=Status.queued,
        progress=0.0,
        created_at=datetime.now(UTC),
    )
    job_path = tmp_path / "proj" / "jobs" / f"{job.id}.json"
    atomic_write_json(job_path, job.model_dump(mode="json"))

    rc = job_worker.main(
        ["--job", str(job_path), "--dir", str(tmp_path / "proj"), "--files", str(cfr_clip)]
    )
    assert rc == 0
    assert job_worker.Job.model_validate_json(job_path.read_text()).status == Status.succeeded
    assert (tmp_path / "proj" / "proxy" / "cam_a.mp4").is_file()


def test_artifacts(client: TestClient, tmp_path: Path) -> None:
    project_id = _register(client, tmp_path / "proj")
    proxy = tmp_path / "proj" / "proxy" / "cam_a.mp4"
    proxy.parent.mkdir(parents=True, exist_ok=True)
    proxy.write_bytes(b"\x00" * 500)

    resp = client.get(
        f"/v1/projects/{project_id}/artifacts/proxy/cam_a.mp4",
        headers={**AUTH, "Range": "bytes=0-99"},
    )
    assert resp.status_code == 206
    assert len(resp.content) == 100

    assert (
        client.get(f"/v1/projects/{project_id}/artifacts/../project.json", headers=AUTH).status_code
        == 404
    )
    assert (
        client.get(
            f"/v1/projects/{project_id}/artifacts/proxy/mancante.mp4", headers=AUTH
        ).status_code
        == 404
    )


def test_artifact_head(client: TestClient, tmp_path: Path) -> None:
    """#8: HEAD sugli artifact deve rispondere (200 se esiste, 404 se no)."""
    project_id = _register(client, tmp_path / "proj")
    proxy = tmp_path / "proj" / "proxy" / "cam_a.mp4"
    proxy.parent.mkdir(parents=True, exist_ok=True)
    proxy.write_bytes(b"\x00" * 64)
    ok = client.head(f"/v1/projects/{project_id}/artifacts/proxy/cam_a.mp4", headers=AUTH)
    assert ok.status_code == 200
    missing = client.head(f"/v1/projects/{project_id}/artifacts/proxy/nope.mp4", headers=AUTH)
    assert missing.status_code == 404


def test_subprocess_redirects_stderr_to_log(tmp_path: Path) -> None:
    """#10: lo stderr del worker va su jobs/{id}.log (file), non su una PIPE non drenata.

    Con PIPE non drenata llama-cpp riempie il buffer e il worker si blocca; qui un job
    che fallisce nel worker deve comunque terminare e lasciare il file .log accanto al job.
    """
    import asyncio
    import uuid

    from shotloom_api.jobs import JobManager, read_job
    from shotloom_types.job import Status

    proj = tmp_path / "proj"
    (proj / "jobs").mkdir(parents=True)

    async def run() -> str:
        mgr = JobManager(use_subprocess=True, poll_s=0.05)
        mgr.start()
        # analyze_sync senza project.json → il worker fallisce (non deve impiccarsi)
        job = mgr.create(proj, str(uuid.uuid4()), "analyze_sync", {})
        for _ in range(200):
            status = read_job(proj / "jobs" / f"{job.id}.json").status
            if status in (Status.succeeded, Status.failed, Status.cancelled):
                break
            await asyncio.sleep(0.05)
        await mgr.stop()
        return str(job.id)

    job_id = asyncio.run(run())
    assert (proj / "jobs" / f"{job_id}.log").is_file()  # stderr su file (#10), non PIPE
    assert read_job(proj / "jobs" / f"{job_id}.json").status == Status.failed


def test_patch_settings_durations(client: TestClient, tmp_path: Path) -> None:
    """#30: durata/teaser per piattaforma, persistita nei settings del progetto."""
    import json

    project_id = _register(client, tmp_path / "proj")
    resp = client.patch(
        f"/v1/projects/{project_id}/settings",
        json={"durations": {"tiktok": {"mode": "target", "target_ms": 60000}}},
        headers=AUTH,
    )
    assert resp.status_code == 200, resp.text
    settings = resp.json()["settings"]
    assert settings["durations"]["tiktok"] == {"mode": "target", "target_ms": 60000}

    data = json.loads((tmp_path / "proj" / "project.json").read_text(encoding="utf-8"))
    assert data["settings"]["durations"]["tiktok"]["target_ms"] == 60000
    resp2 = client.get(f"/v1/projects/{project_id}", headers=AUTH)
    assert resp2.json()["project"]["settings"]["durations"]["tiktok"]["mode"] == "target"


def test_patch_settings_branding(client: TestClient, tmp_path: Path) -> None:
    """#17: intro/outro per piattaforma, persistiti nei settings del progetto."""
    project_id = _register(client, tmp_path / "proj")
    resp = client.patch(
        f"/v1/projects/{project_id}/settings",
        json={"branding": {"youtube": {"intro": "branding/yt.mp4", "outro": None}}},
        headers=AUTH,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["settings"]["branding"]["youtube"]["intro"] == "branding/yt.mp4"
    resp2 = client.get(f"/v1/projects/{project_id}", headers=AUTH)
    assert resp2.json()["project"]["settings"]["branding"]["youtube"]["intro"] == "branding/yt.mp4"


def test_patch_edit_rhythm(client: TestClient, tmp_path: Path) -> None:
    """#4: ritmo/strategia persistiti nei settings del progetto."""
    project_id = _register(client, tmp_path / "proj")
    resp = client.patch(
        f"/v1/projects/{project_id}/settings",
        json={"edit_rhythm": {"preset": "punchy", "strategy": "speaker_follow"}},
        headers=AUTH,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["settings"]["edit_rhythm"]["preset"] == "punchy"
    resp2 = client.get(f"/v1/projects/{project_id}", headers=AUTH)
    assert resp2.json()["project"]["settings"]["edit_rhythm"]["strategy"] == "speaker_follow"


def test_patch_camera_roles(client: TestClient, tmp_path: Path, cfr_clip: Path) -> None:
    """#4: assegnazione ruoli di montaggio alle camere."""
    project_id = _register(client, tmp_path / "proj")
    client.post(f"/v1/projects/{project_id}/import", json={"files": [str(cfr_clip)]}, headers=AUTH)
    proj = client.get(f"/v1/projects/{project_id}", headers=AUTH).json()["project"]
    cam_id = proj["cameras"][0]["id"]
    resp = client.patch(
        f"/v1/projects/{project_id}/cameras",
        json={"edit_roles": {cam_id: "speaker_a"}},
        headers=AUTH,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["cameras"][0]["edit_role"] == "speaker_a"


def test_patch_settings_persists_mix_and_subtitle_choices(
    client: TestClient, tmp_path: Path
) -> None:
    """#31/6: audio_mode, subtitles_mode, subtitle_language, language ora persistono."""
    project_id = _register(client, tmp_path / "proj")
    resp = client.patch(
        f"/v1/projects/{project_id}/settings",
        json={
            "audio_mode": "best_mic",
            "subtitles_mode": "burn",
            "subtitle_language": "en",
            "language": "en",
        },
        headers=AUTH,
    )
    assert resp.status_code == 200, resp.text
    s = resp.json()["settings"]
    assert (s["audio_mode"], s["subtitles_mode"]) == ("best_mic", "burn")
    assert (s["subtitle_language"], s["language"]) == ("en", "en")
    # round-trip da disco
    proj = client.get(f"/v1/projects/{project_id}", headers=AUTH).json()["project"]
    assert proj["settings"]["audio_mode"] == "best_mic"

    # null esplicito su subtitle_language ("come parlato") e patch parziale non tocca il resto
    resp2 = client.patch(
        f"/v1/projects/{project_id}/settings",
        json={"subtitle_language": None},
        headers=AUTH,
    )
    s2 = resp2.json()["settings"]
    assert s2.get("subtitle_language") is None  # rimosso (exclude_none)
    assert s2["audio_mode"] == "best_mic"  # patch parziale: gli altri restano

"""Test edit engine: artefatti sintetici, niente media reali."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import opentimelineio as otio
from shotloom_edit.profiles import PROFILES
from shotloom_edit.timeline import build_timeline, build_timelines
from shotloom_types.project import EditRhythm, Project
from shotloom_types.shot_scores import CameraScores, ScoreBucket, ShotScores
from shotloom_types.sync import Method, SyncResult
from shotloom_types.timeline import Clip, Meta, Role, Timeline

YOUTUBE = PROFILES["youtube"]
TIKTOK = PROFILES["tiktok"]


def _scores(recs: list[str]) -> ShotScores:
    buckets = []
    for i, rec in enumerate(recs):
        per_cam = {
            cid: CameraScores(
                speech=1.0 if rec == cid else 0.0,
                sharpness=0.8,
                exposure=0.8,
            )
            for cid in ("cam_a", "cam_b")
        }
        buckets.append(
            ScoreBucket(index=i, start_ms=i * 1000, scores=per_cam, recommended_camera_id=rec)
        )
    return ShotScores(
        schema_version="1.0",
        bucket_ms=1000,
        camera_ids=["cam_a", "cam_b"],
        buckets=buckets,
    )


def _project() -> Project:
    return Project.model_validate(
        {
            "schema_version": "1.0",
            "id": str(uuid.uuid4()),
            "name": "t",
            "created_at": "2026-01-01T00:00:00+00:00",
            "updated_at": "2026-01-01T00:00:00+00:00",
            "cameras": [
                {"id": "cam_a", "label": "A", "path": "raw/a.mp4", "role": "ref"},
                {"id": "cam_b", "label": "B", "path": "raw/b.mp4", "role": "additional"},
            ],
            "settings": {"language": "it", "target_platforms": ["youtube"]},
        }
    )


def _sync(offset_b: int = -412) -> SyncResult:
    return SyncResult(
        schema_version="1.0",
        ref_camera_id="cam_a",
        offsets_ms={"cam_a": 0, "cam_b": offset_b},
        confidence={"cam_b": 0.95},
        method=Method.audio_xcorr,
    )


def _program(timeline: Timeline) -> object:
    return next(t for t in timeline.tracks if t.role == Role.program)


def test_two_segments_with_sync_offset() -> None:
    scores = _scores(["cam_b"] * 5 + ["cam_a"] * 5)
    tl = build_timeline(_project(), _sync(), scores, YOUTUBE)
    clips = _program(tl).clips  # type: ignore[union-attr]
    assert len(clips) == 2
    first, second = clips
    # cam_b offset -412 → t_cam = t_ref + 412
    assert (first.src_in_ms, first.src_out_ms) == (412, 5412)
    assert (second.camera_id, second.src_in_ms, second.src_out_ms) == ("cam_a", 5000, 10000)
    # contiguità timeline
    assert (first.timeline_in_ms, first.timeline_out_ms) == (0, 5000)
    assert (second.timeline_in_ms, second.timeline_out_ms) == (5000, 10000)
    assert first.meta and first.meta.reason and "speech" in first.meta.reason
    roles = {(t.id, t.role) for t in tl.tracks}
    assert ("ref_cam_a", Role.camera_reference) in roles
    assert ("ref_cam_b", Role.camera_reference) in roles
    assert ("audio_mix", Role.mix) in roles


def test_isolated_bucket_does_not_cut() -> None:
    recs = ["cam_a"] * 2 + ["cam_b"] + ["cam_a"] * 2
    tl = build_timeline(_project(), _sync(), _scores(recs), YOUTUBE)
    assert len(_program(tl).clips) == 1  # type: ignore[union-attr]


def test_max_hold_forces_cutaway() -> None:
    # 12s sempre su cam_a: il montaggio non deve restare a inquadratura unica
    tl = build_timeline(_project(), _sync(), _scores(["cam_a"] * 12), YOUTUBE)
    clips = _program(tl).clips  # type: ignore[union-attr]
    assert len(clips) >= 2  # almeno uno stacco di varietà
    assert any(c.camera_id == "cam_b" for c in clips)  # cutaway sull'altra cam
    # ogni segmento dura almeno min_hold (3s per YouTube): niente flicker
    assert all(c.timeline_out_ms - c.timeline_in_ms >= 3000 for c in clips)


def test_fallback_ref_when_cam_not_started() -> None:
    # cam_b inizia 3s dopo la ref: a t=1000 il suo src sarebbe negativo → fallback ref
    recs = ["cam_a"] + ["cam_b"] * 4
    tl = build_timeline(_project(), _sync(offset_b=3000), _scores(recs), YOUTUBE)
    clips = _program(tl).clips  # type: ignore[union-attr]
    assert len(clips) == 2
    assert clips[1].camera_id == "cam_a"
    assert (clips[1].src_in_ms, clips[1].src_out_ms) == (1000, 5000)
    assert clips[1].meta and "non attiva" in (clips[1].meta.reason or "")


def test_hook_skips_weak_intro() -> None:
    recs = ["cam_a"] * 4 + ["cam_b"] * 6
    scores = _scores(recs)
    for bucket in scores.buckets[:4]:  # intro debole: composite ~0.05
        for s in bucket.scores.values():
            s.speech, s.sharpness, s.exposure = 0.0, 0.1, 0.1
    tl = build_timeline(_project(), _sync(0), scores, TIKTOK)
    first = _program(tl).clips[0]  # type: ignore[union-attr]
    assert first.timeline_in_ms == 0
    assert first.src_in_ms == 4000  # intro saltato
    # l'audio deve seguire il video: parte dallo stesso istante ref (no desync A/V)
    program_end = _program(tl).clips[-1].timeline_out_ms  # type: ignore[union-attr]
    audio = next(t for t in tl.tracks if t.role == Role.mix).clips[0]
    assert audio.src_in_ms == 4000
    assert audio.src_out_ms - audio.src_in_ms == program_end  # stessa durata del programma
    # stesso input su YouTube (niente hook): si parte da 0
    tl_yt = build_timeline(_project(), _sync(0), scores, YOUTUBE)
    assert _program(tl_yt).clips[0].src_in_ms == 0  # type: ignore[union-attr]
    assert next(t for t in tl_yt.tracks if t.role == Role.mix).clips[0].src_in_ms == 0


def _assert_contiguous(clips: list[Clip]) -> None:
    assert clips[0].timeline_in_ms == 0
    for a, b in zip(clips, clips[1:], strict=False):
        assert a.timeline_out_ms == b.timeline_in_ms  # niente buchi né sovrapposizioni


def _locked(camera_id: str, t0: int, t1: int) -> Clip:
    return Clip(
        camera_id=camera_id,
        src_in_ms=t0,
        src_out_ms=t1,
        timeline_in_ms=t0,
        timeline_out_ms=t1,
        meta=Meta(user_locked=True, reason="scelta utente"),
    )


def test_locked_clip_survives_regeneration() -> None:
    # AI: cam_b [0,5000), cam_a [5000,10000). L'utente blocca il 2° segmento su cam_b.
    scores = _scores(["cam_b"] * 5 + ["cam_a"] * 5)
    locked = _locked("cam_b", 5000, 10000)
    tl = build_timeline(_project(), _sync(), scores, YOUTUBE, locked_clips=[locked])
    clips = _program(tl).clips  # type: ignore[union-attr]
    _assert_contiguous(clips)
    assert len(clips) == 2
    assert (clips[0].camera_id, clips[0].meta and clips[0].meta.user_locked) == ("cam_b", False)
    # il segmento bloccato resta cam_b (l'AI avrebbe messo cam_a) ed è ancora locked
    assert (clips[1].camera_id, clips[1].timeline_in_ms) == ("cam_b", 5000)
    assert clips[1].meta and clips[1].meta.user_locked is True


def test_lock_crossing_ai_cut() -> None:
    # lock [2000,7000) attraversa il taglio AI a 5000: i clip AI vengono ritagliati
    scores = _scores(["cam_b"] * 5 + ["cam_a"] * 5)
    tl = build_timeline(
        _project(), _sync(), scores, YOUTUBE, locked_clips=[_locked("cam_a", 2000, 7000)]
    )
    clips = _program(tl).clips  # type: ignore[union-attr]
    _assert_contiguous(clips)
    ranges = [(c.timeline_in_ms, c.timeline_out_ms, c.camera_id) for c in clips]
    assert ranges == [(0, 2000, "cam_b"), (2000, 7000, "cam_a"), (7000, 10000, "cam_a")]
    assert clips[1].meta and clips[1].meta.user_locked is True
    # il clip AI ritagliato mantiene sorgente coerente (durata src == durata timeline)
    assert clips[0].src_out_ms - clips[0].src_in_ms == 2000


def test_build_timelines_preserves_locked_across_rebuild(tmp_path: Path) -> None:
    (tmp_path / "analysis").mkdir()
    (tmp_path / "project.json").write_text(_project().model_dump_json(), encoding="utf-8")
    (tmp_path / "analysis" / "sync.json").write_text(_sync().model_dump_json(), encoding="utf-8")
    (tmp_path / "analysis" / "shot_scores.json").write_text(
        _scores(["cam_b"] * 5 + ["cam_a"] * 5).model_dump_json(), encoding="utf-8"
    )
    build_timelines(tmp_path, ["youtube"])

    # l'utente blocca il 1° clip su cam_a e salva (come farebbe la UI via PUT)
    path = tmp_path / "timeline" / "edit_youtube.json"
    tl = Timeline.model_validate(json.loads(path.read_text(encoding="utf-8")))
    program = next(t for t in tl.tracks if t.role == Role.program)
    program.clips[0] = program.clips[0].model_copy(
        update={"camera_id": "cam_a", "meta": Meta(user_locked=True, reason="mia")}
    )
    path.write_text(tl.model_dump_json(exclude_none=True), encoding="utf-8")

    # rigenera: il clip bloccato deve restare cam_a + locked
    build_timelines(tmp_path, ["youtube"])
    tl2 = Timeline.model_validate(json.loads(path.read_text(encoding="utf-8")))
    first = next(t for t in tl2.tracks if t.role == Role.program).clips[0]
    assert first.camera_id == "cam_a"
    assert first.meta and first.meta.user_locked is True

    # reset (#25): rigenera da zero ignorando i lock → torna la scelta AI (cam_b) non locked
    build_timelines(tmp_path, ["youtube"], reset=True)
    tl3 = Timeline.model_validate(json.loads(path.read_text(encoding="utf-8")))
    reset_first = next(t for t in tl3.tracks if t.role == Role.program).clips[0]
    assert reset_first.camera_id == "cam_b"
    assert not (reset_first.meta and reset_first.meta.user_locked)


def test_audio_mode_ref_default() -> None:
    tl = build_timeline(_project(), _sync(), _scores(["cam_a"] * 5), YOUTUBE)
    mix = next(t for t in tl.tracks if t.role == Role.mix).clips
    assert len(mix) == 1 and mix[0].camera_id == "cam_a"


def test_audio_mode_best_mic() -> None:
    # best_cam=cam_b (offset -412): src ref-time 0 -> cam-time 0 - (-412) = 412
    tl = build_timeline(
        _project(),
        _sync(),
        _scores(["cam_a"] * 5),
        YOUTUBE,
        audio_mode="best_mic",
        best_cam="cam_b",
    )
    mix = next(t for t in tl.tracks if t.role == Role.mix).clips
    assert len(mix) == 1
    assert mix[0].camera_id == "cam_b"
    assert mix[0].src_in_ms == 412


def test_audio_mode_follow_video() -> None:
    scores = _scores(["cam_b"] * 5 + ["cam_a"] * 5)
    tl = build_timeline(_project(), _sync(), scores, YOUTUBE, audio_mode="follow_video")
    prog = _program(tl).clips  # type: ignore[union-attr]
    mix = next(t for t in tl.tracks if t.role == Role.mix).clips
    assert len(mix) == len(prog)
    assert [c.camera_id for c in mix] == [c.camera_id for c in prog]
    assert all(m.src_in_ms == p.src_in_ms for m, p in zip(mix, prog, strict=True))


def test_build_timelines_writes_files(tmp_path: Path) -> None:
    (tmp_path / "analysis").mkdir()
    (tmp_path / "project.json").write_text(_project().model_dump_json(), encoding="utf-8")
    (tmp_path / "analysis" / "sync.json").write_text(_sync().model_dump_json(), encoding="utf-8")
    (tmp_path / "analysis" / "shot_scores.json").write_text(
        _scores(["cam_b"] * 5 + ["cam_a"] * 5).model_dump_json(), encoding="utf-8"
    )

    out = build_timelines(tmp_path, ["youtube"])
    assert "youtube" in out

    saved = Timeline.model_validate(
        json.loads((tmp_path / "timeline" / "edit_youtube.json").read_text(encoding="utf-8"))
    )
    assert len(_program(saved).clips) == 2  # type: ignore[union-attr]

    otio_tl = otio.adapters.read_from_file(str(tmp_path / "timeline" / "edit_youtube.otio"))
    assert len(otio_tl.tracks) == 1
    assert len(otio_tl.tracks[0]) == 2


# --- teaser / durata per piattaforma (#30) ------------------------------------


def test_teaser_reduces_to_target() -> None:
    scores = _scores((["cam_a"] * 3 + ["cam_b"] * 3) * 4)  # 24s → 8 segmenti da 3s
    full = _program(build_timeline(_project(), _sync(), scores, YOUTUBE))
    assert full.clips[-1].timeline_out_ms == 24000  # type: ignore[union-attr]

    tl = build_timeline(
        _project(), _sync(), scores, YOUTUBE, duration_mode="target", duration_target_ms=8000
    )
    prog = _program(tl)
    assert (
        prog.clips[-1].timeline_out_ms == 8000
    )  # rifilato esattamente al target  # type: ignore[union-attr]
    assert prog.clips[0].timeline_in_ms == 0  # apre con l'hook  # type: ignore[union-attr]
    assert all("teaser" in (c.meta.reason or "") for c in prog.clips if c.meta)  # type: ignore[union-attr]
    # audio per-segmento nel teaser (ref): tanti clip quanti i segmenti del programma
    mix = next(t for t in tl.tracks if t.role == Role.mix).clips
    assert len(mix) == len(prog.clips)  # type: ignore[union-attr]


def test_teaser_noop_when_already_shorter() -> None:
    scores = _scores((["cam_a"] * 3 + ["cam_b"] * 3) * 4)  # 24s
    tl = build_timeline(
        _project(), _sync(), scores, YOUTUBE, duration_mode="target", duration_target_ms=60000
    )
    prog = _program(tl)
    assert (
        prog.clips[-1].timeline_out_ms == 24000
    )  # già più corto → invariato  # type: ignore[union-attr]
    mix = next(t for t in tl.tracks if t.role == Role.mix).clips
    assert len(mix) == 1  # non-teaser: audio continuo (ref)


def test_teaser_full_mode_is_noop() -> None:
    scores = _scores((["cam_a"] * 3 + ["cam_b"] * 3) * 4)
    tl = build_timeline(
        _project(), _sync(), scores, YOUTUBE, duration_mode="full", duration_target_ms=5000
    )
    prog = _program(tl)
    assert (
        prog.clips[-1].timeline_out_ms == 24000
    )  # full ignora il target  # type: ignore[union-attr]


# --- ritmo + speaker_follow (#4) ----------------------------------------------

_ENERGY = {
    "a": (1.0, 0.0, 0.5),
    "b": (0.0, 1.0, 0.5),
    "both": (1.0, 1.0, 0.8),
    "none": (0.0, 0.0, 0.1),
}


def _speaker_scores(pattern: list[str]) -> ShotScores:
    buckets = []
    for i, p in enumerate(pattern):
        ea, eb, ew = _ENERGY[p]
        scores = {
            "cam_a": CameraScores(speech=ea, sharpness=0.8, exposure=0.8),
            "cam_b": CameraScores(speech=eb, sharpness=0.8, exposure=0.8),
            "cam_wide": CameraScores(speech=ew, sharpness=0.8, exposure=0.8),
        }
        rec = "cam_a" if ea >= eb else "cam_b"
        buckets.append(
            ScoreBucket(index=i, start_ms=i * 1000, scores=scores, recommended_camera_id=rec)
        )
    return ShotScores(
        schema_version="1.0",
        bucket_ms=1000,
        camera_ids=["cam_a", "cam_b", "cam_wide"],
        buckets=buckets,
    )


def _project3() -> Project:
    return Project.model_validate(
        {
            "schema_version": "1.0",
            "id": str(uuid.uuid4()),
            "name": "t3",
            "created_at": "2026-01-01T00:00:00+00:00",
            "updated_at": "2026-01-01T00:00:00+00:00",
            "cameras": [
                {"id": "cam_a", "label": "A", "path": "raw/a.mp4", "role": "ref"},
                {"id": "cam_b", "label": "B", "path": "raw/b.mp4", "role": "additional"},
                {"id": "cam_wide", "label": "W", "path": "raw/w.mp4", "role": "additional"},
            ],
            "settings": {"language": "it", "target_platforms": ["youtube"]},
        }
    )


def _sync3() -> SyncResult:
    return SyncResult(
        schema_version="1.0",
        ref_camera_id="cam_a",
        offsets_ms={"cam_a": 0, "cam_b": -412, "cam_wide": 100},
        confidence={"cam_b": 0.95, "cam_wide": 0.9},
        method=Method.audio_xcorr,
    )


_ROLES2 = {"cam_a": "speaker_a", "cam_b": "speaker_b"}
_ROLES3 = {"cam_a": "speaker_a", "cam_b": "speaker_b", "cam_wide": "wide"}


def test_speaker_follow_two_close_follows_speaker() -> None:
    scores = _speaker_scores(["a"] * 5 + ["b"] * 5)  # parla A poi B
    tl = build_timeline(
        _project(),
        _sync(),
        scores,
        YOUTUBE,
        rhythm=EditRhythm(strategy="speaker_follow"),
        roles=_ROLES2,
    )
    clips = _program(tl).clips  # type: ignore[union-attr]
    assert [c.camera_id for c in clips] == ["cam_a", "cam_b"]
    assert all("speaker_follow" in (c.meta.reason or "") for c in clips if c.meta)


def test_speaker_follow_three_cam_wide_on_overlap_and_silence() -> None:
    scores = _speaker_scores(["a"] * 4 + ["b"] * 4 + ["both"] * 4 + ["none"] * 4)
    tl = build_timeline(
        _project3(),
        _sync3(),
        scores,
        YOUTUBE,
        rhythm=EditRhythm(strategy="speaker_follow", cam_layout="two_close_plus_wide"),
        roles=_ROLES3,
    )
    clips = _program(tl).clips  # type: ignore[union-attr]
    cams = [c.camera_id for c in clips]
    # A→close A, B→close B, overlap+silenzio→wide (contiguo = un solo segmento wide)
    assert cams == ["cam_a", "cam_b", "cam_wide"]
    reasons = [c.meta.reason for c in clips if c.meta]
    assert "cam_a" in reasons[0] and "cam_b" in reasons[1] and "wide_overlap" in reasons[2]


def test_speaker_follow_falls_back_to_score_without_roles() -> None:
    scores = _speaker_scores(["a"] * 5 + ["b"] * 5)
    tl = build_timeline(
        _project(),
        _sync(),
        scores,
        YOUTUBE,
        rhythm=EditRhythm(strategy="speaker_follow"),
        roles={},
    )
    clips = _program(tl).clips  # type: ignore[union-attr]
    assert all("speaker_follow" not in (c.meta.reason or "") for c in clips if c.meta)


def test_rhythm_preset_punchy_cuts_more_than_default() -> None:
    scores = _scores(["cam_a"] * 20)  # una cam dominante → tagli di varietà
    n_default = len(_program(build_timeline(_project(), _sync(), scores, YOUTUBE)).clips)  # type: ignore[union-attr]
    n_punchy = len(
        _program(
            build_timeline(_project(), _sync(), scores, YOUTUBE, rhythm=EditRhythm(preset="punchy"))
        ).clips  # type: ignore[union-attr]
    )
    assert n_punchy > n_default


# --- single-cam viewport (#18) ------------------------------------------------


def _project1() -> Project:
    return Project.model_validate(
        {
            "schema_version": "1.0",
            "id": str(uuid.uuid4()),
            "name": "solo",
            "created_at": "2026-01-01T00:00:00+00:00",
            "updated_at": "2026-01-01T00:00:00+00:00",
            "cameras": [{"id": "cam_a", "label": "A", "path": "raw/a.mp4", "role": "ref"}],
            "settings": {"language": "it", "target_platforms": ["youtube"]},
        }
    )


def _sync1() -> SyncResult:
    return SyncResult(
        schema_version="1.0",
        ref_camera_id="cam_a",
        offsets_ms={"cam_a": 0},
        confidence={},
        method=Method.audio_xcorr,
    )


def test_single_cam_alternates_wide_and_close() -> None:
    scores = _scores(["cam_a"] * 12)  # 12s, YouTube max_hold 6s → blocchi [0,6),[6,12)
    faces = {8: (0.5, 0.4, 0.2, 0.3)}  # volto nel 2° blocco → close
    tl = build_timeline(_project1(), _sync1(), scores, YOUTUBE, face_boxes=faces)
    clips = _program(tl).clips  # type: ignore[union-attr]
    assert len(clips) == 2
    assert clips[0].meta and clips[0].meta.crop is None  # wide
    assert clips[1].meta and clips[1].meta.crop is not None  # close sul volto
    assert "wide" in (clips[0].meta.reason or "") and "close" in (clips[1].meta.reason or "")
    assert all(c.camera_id == "cam_a" for c in clips)
    assert clips[0].timeline_out_ms == clips[1].timeline_in_ms == 6000
    mix = next(t for t in tl.tracks if t.role == Role.mix).clips
    assert len(mix) == 1 and mix[0].camera_id == "cam_a"  # audio continuo dal master


def test_single_cam_no_faces_stays_wide() -> None:
    scores = _scores(["cam_a"] * 12)
    tl = build_timeline(_project1(), _sync1(), scores, YOUTUBE, face_boxes={})
    clips = _program(tl).clips  # type: ignore[union-attr]
    # nessun volto → niente close finto (no zoom cieco); blocchi wide uniti
    assert len(clips) == 1
    assert all(c.meta and c.meta.crop is None for c in clips)

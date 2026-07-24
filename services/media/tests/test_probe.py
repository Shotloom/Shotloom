from pathlib import Path

from shotloom_media.probe import probe


def test_probe_cfr(cfr_clip: Path) -> None:
    info = probe(cfr_clip)
    assert 1800 <= info.duration_ms <= 2200
    assert info.width == 320
    assert info.height == 240
    assert info.has_audio
    assert not info.vfr


def test_probe_vfr_detect(vfr_clip: Path) -> None:
    info = probe(vfr_clip)
    assert info.vfr
    assert info.fps > 0 and info.base_fps > 0

import numpy as np
from shotloom_media.frames import grab_jpeg, iter_frames


def test_iter_frames(cfr_clip) -> None:  # type: ignore[no-untyped-def]
    frames = list(iter_frames(cfr_clip, fps=1.0, width=160))
    assert 1 <= len(frames) <= 4  # clip da 2s
    h, w = frames[0].shape
    assert w == 160
    assert h == 120
    assert frames[0].dtype == np.float32
    assert float(frames[0].min()) >= 0.0
    assert float(frames[0].max()) <= 1.0


def test_grab_jpeg(cfr_clip) -> None:  # type: ignore[no-untyped-def]
    data = grab_jpeg(cfr_clip, at_ms=1000, width=128)
    assert data[:2] == b"\xff\xd8"  # magic byte JPEG
    assert data[-2:] == b"\xff\xd9"  # fine JPEG
    assert len(data) > 100

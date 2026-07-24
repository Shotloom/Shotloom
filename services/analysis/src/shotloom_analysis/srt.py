"""SRT da segmenti di transcript."""

from __future__ import annotations

from shotloom_types.transcript import Segment


def _ts(ms: int) -> str:
    """Millisecondi → timestamp SRT `HH:MM:SS,mmm`."""
    if ms < 0:
        ms = 0
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, milli = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{milli:03d}"


def segments_to_srt(segments: list[Segment]) -> str:
    """Blocchi SRT separati da riga vuota; file termina con singolo newline."""
    blocks = [
        f"{i}\n{_ts(seg.start_ms)} --> {_ts(seg.end_ms)}\n{seg.text}"
        for i, seg in enumerate(segments, start=1)
    ]
    return "\n\n".join(blocks) + ("\n" if blocks else "")

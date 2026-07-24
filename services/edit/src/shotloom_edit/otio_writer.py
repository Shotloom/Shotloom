"""Export OTIO della program track (timebase ms: rate=1000 → 1 unità = 1 ms)."""

from __future__ import annotations

from pathlib import Path

import opentimelineio as otio
from shotloom_types.timeline import Role, Timeline


def write_otio(path: Path | str, timeline: Timeline, media_paths: dict[str, str]) -> None:
    def rt(ms: int) -> otio.opentime.RationalTime:
        return otio.opentime.RationalTime(float(ms), 1000.0)

    program = next(t for t in timeline.tracks if t.role == Role.program)
    track = otio.schema.Track(name="program", kind=otio.schema.TrackKind.Video)
    for clip in program.clips:
        track.append(
            otio.schema.Clip(
                name=f"{clip.camera_id} [{clip.src_in_ms}→{clip.src_out_ms}]",
                media_reference=otio.schema.ExternalReference(
                    target_url=media_paths.get(clip.camera_id, clip.camera_id)
                ),
                source_range=otio.opentime.TimeRange(
                    rt(clip.src_in_ms), rt(clip.src_out_ms - clip.src_in_ms)
                ),
                metadata={"shotloom_reason": clip.meta.reason if clip.meta else None},
            )
        )
    otio_tl = otio.schema.Timeline(name=f"shotloom_{timeline.platform.value}")
    otio_tl.tracks.append(track)
    otio.adapters.write_to_file(otio_tl, str(path))

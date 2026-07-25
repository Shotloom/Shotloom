import type { Camera } from "../../../../packages/shared/typescript/project";
import type { Clip, Timeline } from "../../../../packages/shared/typescript/timeline";

const TRACK_LABELS: Record<string, string> = {
  program: "Montaggio",
  camera_reference: "Sorgente",
  mix: "Audio",
};

function Ruler({ totalMs, onSeek }: { totalMs: number; onSeek?: (ms: number) => void }) {
  const secs = Math.max(1, Math.round(totalMs / 1000));
  const step = secs <= 20 ? 5 : secs <= 90 ? 10 : 30;
  const marks: number[] = [];
  for (let s = 0; s <= secs; s += step) marks.push(s);
  return (
    <div className="ruler">
      <div className="track-label" />
      <div
        className="ruler-track"
        onClick={(e) => {
          if (!onSeek || totalMs <= 0) return;
          const rect = e.currentTarget.getBoundingClientRect();
          const frac = (e.clientX - rect.left) / rect.width;
          onSeek(Math.max(0, Math.min(1, frac)) * totalMs);
        }}
      >
        {marks.map((s) => (
          <span key={s} className="ruler-mark" style={{ left: `${((s * 1000) / totalMs) * 100}%` }}>
            {s}s
          </span>
        ))}
      </div>
    </div>
  );
}

function TrackRow({
  label,
  clips,
  totalMs,
  selected,
  playheadMs,
  onClipClick,
  readOnly,
}: {
  label: string;
  clips: Clip[];
  totalMs: number;
  selected?: number | null;
  playheadMs?: number | null;
  onClipClick?: (idx: number, clip: Clip) => void;
  readOnly?: boolean;
}) {
  return (
    <div className="track">
      <div className="track-label" title={label}>
        {label}
      </div>
      <div className="track-clips">
        {playheadMs != null && totalMs > 0 && (
          <div className="playhead" style={{ left: `${(playheadMs / totalMs) * 100}%` }} />
        )}
        {clips.length === 0 && <span className="hint">—</span>}
        {clips.map((clip, i) => {
          const dur = clip.src_out_ms - clip.src_in_ms;
          const width = totalMs > 0 ? Math.max(3, (dur / totalMs) * 100) : 10;
          return (
            <button
              key={i}
              className={`clip cam-${clip.camera_id} ${selected === i ? "selected" : ""} ${readOnly ? "readonly" : ""}`}
              style={{ width: `${width}%` }}
              title={
                (clip.meta?.reason ? `${clip.meta.reason}\n` : "") +
                `${clip.src_in_ms}→${clip.src_out_ms} ms`
              }
              onClick={() => onClipClick?.(i, clip)}
              disabled={readOnly}
            >
              <b>{clip.camera_id}</b>
              <small>{Math.round(dur / 100) / 10}s</small>
              {clip.meta?.user_locked && <span className="lock">🔒</span>}
            </button>
          );
        })}
      </div>
    </div>
  );
}

export function TimelineEditor({
  timeline,
  cameras,
  selected,
  onSelect,
  playheadMs,
  onSeek,
}: {
  timeline: Timeline;
  cameras: Camera[];
  selected: number | null;
  onSelect: (idx: number | null) => void;
  playheadMs?: number | null;
  onSeek?: (ms: number) => void;
}) {
  const program = timeline.tracks.find((t) => t.role === "program");
  const totalMs = program
    ? program.clips.reduce((acc, c) => acc + (c.src_out_ms - c.src_in_ms), 0)
    : 0;
  const refTracks = timeline.tracks.filter((t) => t.role === "camera_reference");
  const audioTracks = timeline.tracks.filter((t) => t.role === "mix");

  return (
    <div className="timeline">
      <Ruler totalMs={totalMs} onSeek={onSeek} />
      <TrackRow
        label={TRACK_LABELS.program}
        clips={program?.clips ?? []}
        totalMs={totalMs}
        selected={selected}
        playheadMs={playheadMs}
        onClipClick={(i, clip) => {
          onSelect(i === selected ? null : i);
          onSeek?.(clip.timeline_in_ms);
        }}
      />
      {refTracks.map((t) => (
        <TrackRow
          key={t.id}
          label={`${TRACK_LABELS.camera_reference} ${t.camera_id ?? ""}`}
          clips={t.clips}
          totalMs={totalMs}
          readOnly
        />
      ))}
      {audioTracks.map((t) => (
        <TrackRow key={t.id} label={TRACK_LABELS.mix} clips={t.clips} totalMs={totalMs} readOnly />
      ))}
      <div className="timeline-footer">
        <span className="hint">
          {program?.clips.length ?? 0} clip · {Math.round(totalMs / 100) / 10}s · clicca una clip per
          modificarla o spostare il playhead
        </span>
        <span className="hint">{cameras.length} camere</span>
      </div>
    </div>
  );
}

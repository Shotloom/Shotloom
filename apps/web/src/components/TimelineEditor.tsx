import type { Camera } from "../../../../packages/shared/typescript/project";
import type { Clip, Timeline } from "../../../../packages/shared/typescript/timeline";

const TRACK_LABELS: Record<string, string> = {
  program: "Montaggio",
  camera_reference: "Sorgente",
  mix: "Audio",
  subtitles: "Sottotitoli",
};

/** Traccia sottotitoli: clip posizionate in ASSOLUTO per tempo timeline (hanno gap,
 * a differenza del montaggio contiguo) e mostrano il testo, non la camera. */
function SubtitleTrack({
  label,
  clips,
  totalMs,
  playheadMs,
  onSeek,
}: {
  label: string;
  clips: Clip[];
  totalMs: number;
  playheadMs?: number | null;
  onSeek?: (ms: number) => void;
}) {
  return (
    <div className="track subtitle-track">
      <div className="track-label" title={label}>
        <span>{label}</span>
      </div>
      <div className="track-clips">
        {playheadMs != null && totalMs > 0 && (
          <div className="playhead" style={{ left: `${(playheadMs / totalMs) * 100}%` }} />
        )}
        {clips.length === 0 && <span className="hint">—</span>}
        {clips.map((clip, i) => {
          const left = totalMs > 0 ? (clip.timeline_in_ms / totalMs) * 100 : 0;
          const width =
            totalMs > 0
              ? Math.max(1.2, ((clip.timeline_out_ms - clip.timeline_in_ms) / totalMs) * 100)
              : 5;
          return (
            <button
              key={`sub-${clip.timeline_in_ms}-${i}`}
              type="button"
              className="sub-clip"
              style={{ left: `${left}%`, width: `${width}%` }}
              title={clip.text ?? ""}
              onClick={() => onSeek?.(clip.timeline_in_ms)}
            >
              <span>{clip.text}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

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
  onReorder,
  muted,
  onToggleMute,
  hidden,
  onToggleHide,
  readOnly,
}: {
  label: string;
  clips: Clip[];
  totalMs: number;
  selected?: number | null;
  playheadMs?: number | null;
  onClipClick?: (idx: number, clip: Clip) => void;
  onReorder?: (from: number, to: number) => void;
  muted?: boolean;
  onToggleMute?: () => void;
  hidden?: boolean;
  onToggleHide?: () => void;
  readOnly?: boolean;
}) {
  return (
    <div className={`track ${muted ? "muted" : ""} ${hidden ? "hidden-track" : ""}`}>
      <div className="track-label" title={label}>
        <span>{label}</span>
        <span className="track-btns">
          {onToggleHide && (
            <button
              type="button"
              className={`track-mute ${hidden ? "on" : ""}`}
              onClick={onToggleHide}
              title={hidden ? "Show" : "Hide"}
            >
              {hidden ? "👁‍🗨" : "👁"}
            </button>
          )}
          {onToggleMute && (
            <button
              type="button"
              className={`track-mute ${muted ? "on" : ""}`}
              onClick={onToggleMute}
              title={muted ? "Unmute" : "Mute"}
            >
              {muted ? "🔇" : "🔊"}
            </button>
          )}
        </span>
      </div>
      <div
        className="track-clips"
        onDragOver={(e) => {
          if (readOnly || !onReorder) return;
          e.preventDefault();
        }}
      >
        {playheadMs != null && totalMs > 0 && (
          <div className="playhead" style={{ left: `${(playheadMs / totalMs) * 100}%` }} />
        )}
        {clips.length === 0 && <span className="hint">—</span>}
        {clips.map((clip, i) => {
          const dur = clip.src_out_ms - clip.src_in_ms;
          const width = totalMs > 0 ? Math.max(3, (dur / totalMs) * 100) : 10;
          return (
            <button
              key={`${clip.camera_id}-${clip.timeline_in_ms}-${i}`}
              type="button"
              draggable={!readOnly && !!onReorder}
              className={`clip cam-${clip.camera_id} ${selected === i ? "selected" : ""} ${readOnly ? "readonly" : ""}`}
              style={{ width: `${width}%` }}
              title={
                (clip.meta?.reason ? `${clip.meta.reason}\n` : "") +
                `${clip.src_in_ms}→${clip.src_out_ms} ms`
              }
              onClick={() => onClipClick?.(i, clip)}
              disabled={readOnly}
              onDragStart={(e) => {
                if (readOnly || !onReorder) return;
                e.dataTransfer.setData("text/plain", String(i));
                e.dataTransfer.effectAllowed = "move";
              }}
              onDrop={(e) => {
                if (readOnly || !onReorder) return;
                e.preventDefault();
                const from = Number(e.dataTransfer.getData("text/plain"));
                if (Number.isFinite(from) && from !== i) onReorder(from, i);
              }}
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
  onSplit,
  onTrimIn,
  onTrimOut,
  onRippleDelete,
  onSave,
  onReset,
  onUndo,
  onRedo,
  canUndo,
  canRedo,
  onDuplicate,
  snap,
  onToggleSnap,
  bookmarks,
  onAddBookmark,
  onSeekBookmark,
  onReorder,
  mutedTracks,
  onToggleMuteTrack,
  hiddenTracks,
  onToggleHideTrack,
  dirty,
  busy,
}: {
  timeline: Timeline;
  cameras: Camera[];
  selected: number | null;
  onSelect: (idx: number | null) => void;
  playheadMs?: number | null;
  onSeek?: (ms: number) => void;
  onSplit?: () => void;
  onTrimIn?: () => void;
  onTrimOut?: () => void;
  onRippleDelete?: () => void;
  onSave?: () => void;
  onReset?: () => void;
  onUndo?: () => void;
  onRedo?: () => void;
  onDuplicate?: () => void;
  canUndo?: boolean;
  canRedo?: boolean;
  dirty?: boolean;
  busy?: boolean;
  snap?: boolean;
  onToggleSnap?: () => void;
  bookmarks?: number[];
  onAddBookmark?: () => void;
  onSeekBookmark?: (ms: number) => void;
  onReorder?: (from: number, to: number) => void;
  mutedTracks?: Record<string, boolean>;
  onToggleMuteTrack?: (trackId: string) => void;
  hiddenTracks?: Record<string, boolean>;
  onToggleHideTrack?: (trackId: string) => void;
}) {
  const program = timeline.tracks.find((t) => t.role === "program");
  const totalMs = program
    ? program.clips.reduce((acc, c) => acc + (c.src_out_ms - c.src_in_ms), 0)
    : 0;
  const refTracks = timeline.tracks.filter((t) => t.role === "camera_reference");
  const subTrack = timeline.tracks.find((t) => t.role === "subtitles" && t.clips.length);
  const audioTracks = timeline.tracks.filter((t) => t.role === "mix");
  const hasProgram = !!program?.clips.length;

  return (
    <div className="timeline">
      <div className="timeline-toolbar" role="toolbar" aria-label="timeline tools">
        <button type="button" onClick={onUndo} disabled={!canUndo} title="Undo (Ctrl+Z)">
          Undo
        </button>
        <button type="button" onClick={onRedo} disabled={!canRedo} title="Redo (Ctrl+Y)">
          Redo
        </button>
        <span className="tl-sep" />
        <button type="button" onClick={onSplit} disabled={!hasProgram} title="Split (S)">
          ✂ Split
        </button>
        <button type="button" onClick={onTrimIn} disabled={selected === null} title="Trim in">
          ⇥ In
        </button>
        <button type="button" onClick={onTrimOut} disabled={selected === null} title="Trim out">
          ⇤ Out
        </button>
        <button
          type="button"
          onClick={onRippleDelete}
          disabled={selected === null}
          title="Delete ripple"
        >
          🗑 Delete
        </button>
        <button type="button" onClick={onDuplicate} disabled={selected === null} title="Duplicate (Ctrl+D)">
          Duplicate
        </button>
        <span className="tl-sep" />
        <button
          type="button"
          className={snap ? "on" : ""}
          onClick={onToggleSnap}
          title="Magnet snap"
        >
          Snap
        </button>
        <button type="button" onClick={onAddBookmark} disabled={!hasProgram} title="Bookmark playhead">
          Bookmark
        </button>
        <span className="tl-sep" />
        <button type="button" onClick={onSave} disabled={!dirty} title="Salva override">
          Save
        </button>
        <button
          type="button"
          className="ghost"
          onClick={onReset}
          disabled={busy || !hasProgram}
          title="Rigenera da zero (ignora lock)"
        >
          Reset AI
        </button>
        {dirty && <span className="hint">unsaved</span>}
        {!dirty && hasProgram && <span className="hint">locks 🔒 survive Analizza</span>}
      </div>
      {(bookmarks?.length ?? 0) > 0 && (
        <div className="bookmark-row">
          {bookmarks!.map((ms) => (
            <button
              key={ms}
              type="button"
              className="bookmark-chip"
              onClick={() => onSeekBookmark?.(ms)}
              title={`${Math.round(ms)}ms`}
            >
              ◆ {Math.round(ms / 100) / 10}s
            </button>
          ))}
        </div>
      )}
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
        onReorder={onReorder}
        muted={!!mutedTracks?.program}
        onToggleMute={() => onToggleMuteTrack?.("program")}
        hidden={!!hiddenTracks?.program}
        onToggleHide={() => onToggleHideTrack?.("program")}
      />
      {refTracks.map((t) => (
        <TrackRow
          key={t.id}
          label={`${TRACK_LABELS.camera_reference} ${t.camera_id ?? ""}`}
          clips={t.clips}
          totalMs={totalMs}
          readOnly
          muted={!!mutedTracks?.[t.id]}
          onToggleMute={() => onToggleMuteTrack?.(t.id)}
          hidden={!!hiddenTracks?.[t.id]}
          onToggleHide={() => onToggleHideTrack?.(t.id)}
        />
      ))}
      {subTrack && (
        <SubtitleTrack
          label={TRACK_LABELS.subtitles}
          clips={subTrack.clips}
          totalMs={totalMs}
          playheadMs={playheadMs}
          onSeek={onSeek}
        />
      )}
      {audioTracks.map((t) => (
        <TrackRow
          key={t.id}
          label={TRACK_LABELS.mix}
          clips={t.clips}
          totalMs={totalMs}
          readOnly
          muted={!!mutedTracks?.[t.id]}
          onToggleMute={() => onToggleMuteTrack?.(t.id)}
          hidden={!!hiddenTracks?.[t.id]}
          onToggleHide={() => onToggleHideTrack?.(t.id)}
        />
      ))}
      <div className="timeline-footer">
        <span className="hint">
          {program?.clips.length ?? 0} clip · {Math.round(totalMs / 100) / 10}s · {cameras.length} cam
          · drag per riordinare
        </span>
      </div>
    </div>
  );
}

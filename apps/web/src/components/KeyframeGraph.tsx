import type { EffectKeyframe } from "../editor/keyframes";
import type { EffectId } from "../editor/refineCatalog";

/** Mini graph editor OpenCut-like per intensità effetto. */

export function KeyframeGraph({
  effectId,
  keyframes,
  playheadMs,
  durationMs,
  onSeek,
}: {
  effectId: EffectId;
  keyframes: EffectKeyframe[];
  playheadMs: number;
  durationMs: number;
  onSeek?: (ms: number) => void;
}) {
  const pts = keyframes
    .filter((k) => k.effectId === effectId)
    .sort((a, b) => a.tMs - b.tMs);
  const w = 280;
  const h = 72;
  const dur = Math.max(1, durationMs);
  const x = (t: number) => (t / dur) * w;
  const y = (intensity: number) => h - (intensity / 100) * (h - 8) - 4;
  const poly =
    pts.length === 0
      ? ""
      : pts.map((p, i) => `${i === 0 ? "M" : "L"}${x(p.tMs)},${y(p.intensity)}`).join(" ");

  return (
    <svg
      className="keyframe-graph"
      viewBox={`0 0 ${w} ${h}`}
      width="100%"
      height={h}
      role="img"
      aria-label={`keyframes ${effectId}`}
      onClick={(e) => {
        if (!onSeek) return;
        const rect = e.currentTarget.getBoundingClientRect();
        const frac = (e.clientX - rect.left) / rect.width;
        onSeek(Math.max(0, Math.min(1, frac)) * dur);
      }}
    >
      <rect x={0} y={0} width={w} height={h} fill="transparent" />
      <line x1={0} y1={h / 2} x2={w} y2={h / 2} stroke="currentColor" opacity={0.2} />
      {poly && <path d={poly} fill="none" stroke="currentColor" strokeWidth={2} />}
      {pts.map((p) => (
        <circle key={`${p.tMs}-${p.intensity}`} cx={x(p.tMs)} cy={y(p.intensity)} r={3.5} fill="currentColor" />
      ))}
      <line
        x1={x(playheadMs)}
        y1={0}
        x2={x(playheadMs)}
        y2={h}
        stroke="var(--accent, #6cf)"
        strokeWidth={1.5}
      />
    </svg>
  );
}

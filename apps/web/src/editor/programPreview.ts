import type { Clip, Timeline } from "../../../../packages/shared/typescript/timeline";

/** Clip program attiva al tempo timeline (ms). */
export function clipAtProgramMs(timeline: Timeline | null, ms: number): { index: number; clip: Clip } | null {
  const program = timeline?.tracks.find((t) => t.role === "program");
  if (!program?.clips.length) return null;
  const clips = program.clips;
  for (let i = 0; i < clips.length; i++) {
    const c = clips[i];
    if (ms >= c.timeline_in_ms && ms < c.timeline_out_ms) return { index: i, clip: c };
  }
  // fine esatta / oltre: ultima clip
  if (ms >= clips[clips.length - 1].timeline_out_ms) {
    const i = clips.length - 1;
    return { index: i, clip: clips[i] };
  }
  // prima del primo
  return { index: 0, clip: clips[0] };
}

/** Tempo sorgente (proxy) corrispondente al playhead programma. */
export function programMsToSrcMs(clip: Clip, programMs: number): number {
  const offset = Math.max(0, programMs - clip.timeline_in_ms);
  return clip.src_in_ms + offset;
}

/** Playhead programma da tempo corrente del proxy + clip attiva. */
export function srcMsToProgramMs(clip: Clip, srcMs: number): number {
  const offset = Math.max(0, srcMs - clip.src_in_ms);
  return clip.timeline_in_ms + offset;
}

import type { ActiveEffect, EffectId } from "./refineCatalog";

export type EffectKeyframe = {
  effectId: EffectId;
  tMs: number;
  intensity: number;
};

/** Interpola intensità effetto al tempo playhead (OpenCut keyframe semplificato). */
export function intensityAtTime(
  effectId: EffectId,
  tMs: number,
  keyframes: EffectKeyframe[],
  fallback: number,
): number {
  const pts = keyframes
    .filter((k) => k.effectId === effectId)
    .sort((a, b) => a.tMs - b.tMs);
  if (!pts.length) return fallback;
  if (tMs <= pts[0].tMs) return pts[0].intensity;
  const last = pts[pts.length - 1];
  if (tMs >= last.tMs) return last.intensity;
  for (let i = 0; i < pts.length - 1; i++) {
    const a = pts[i];
    const b = pts[i + 1];
    if (tMs >= a.tMs && tMs <= b.tMs) {
      const u = (tMs - a.tMs) / Math.max(1, b.tMs - a.tMs);
      return a.intensity + (b.intensity - a.intensity) * u;
    }
  }
  return fallback;
}

export function upsertKeyframe(
  keyframes: EffectKeyframe[],
  effectId: EffectId,
  tMs: number,
  intensity: number,
): EffectKeyframe[] {
  const rounded = Math.round(tMs);
  const without = keyframes.filter(
    (k) => !(k.effectId === effectId && Math.abs(k.tMs - rounded) < 40),
  );
  return [...without, { effectId, tMs: rounded, intensity }].sort((a, b) => a.tMs - b.tMs);
}

export function effectsWithKeyframes(
  effects: ActiveEffect[],
  keyframes: EffectKeyframe[],
  tMs: number,
): ActiveEffect[] {
  return effects.map((e) => ({
    ...e,
    intensity: intensityAtTime(e.id, tMs, keyframes, e.intensity),
  }));
}

/**
 * Smoke: preview resolve (#34/#37) + refine catalog OpenCut-like.
 * Run: node apps/web/scripts/smoke_preview.mjs
 */
import assert from "node:assert/strict";

function resolvePreviewRel(args) {
  const { previewMode, platform, platformExported, roughCamId, sourceCamId } = args;
  if (previewMode === "program" && platformExported) return `exports/${platform}.mp4`;
  if (previewMode === "program" && roughCamId) return `proxy/${roughCamId}.mp4`;
  return sourceCamId ? `proxy/${sourceCamId}.mp4` : null;
}

function clipAtProgramMs(timeline, ms) {
  const program = timeline?.tracks.find((t) => t.role === "program");
  if (!program?.clips.length) return null;
  const clips = program.clips;
  for (let i = 0; i < clips.length; i++) {
    const c = clips[i];
    if (ms >= c.timeline_in_ms && ms < c.timeline_out_ms) return { index: i, clip: c };
  }
  if (ms >= clips[clips.length - 1].timeline_out_ms) {
    const i = clips.length - 1;
    return { index: i, clip: clips[i] };
  }
  return { index: 0, clip: clips[0] };
}

function programMsToSrcMs(clip, programMs) {
  return clip.src_in_ms + Math.max(0, programMs - clip.timeline_in_ms);
}

function refineToCssFilter(state) {
  const parts = [];
  const a = state.adjustment;
  if (a.brightness) parts.push(`brightness(${1 + a.brightness / 100})`);
  if (a.contrast) parts.push(`contrast(${1 + a.contrast / 100})`);
  if (a.saturation) parts.push(`saturate(${1 + a.saturation / 100})`);
  for (const e of state.effects) {
    if (e.id === "blur") parts.push(`blur(${(e.intensity / 100) * 8}px)`);
  }
  return parts.length ? parts.join(" ") : "none";
}

const timeline = {
  tracks: [
    {
      role: "program",
      clips: [
        {
          camera_id: "cam_a",
          src_in_ms: 1000,
          src_out_ms: 4000,
          timeline_in_ms: 0,
          timeline_out_ms: 3000,
        },
        {
          camera_id: "cam_b",
          src_in_ms: 5000,
          src_out_ms: 8000,
          timeline_in_ms: 3000,
          timeline_out_ms: 6000,
        },
      ],
    },
  ],
};

assert.equal(
  resolvePreviewRel({
    previewMode: "program",
    platform: "tiktok",
    platformExported: false,
    roughCamId: "cam_b",
    sourceCamId: "cam_a",
  }),
  "proxy/cam_b.mp4",
);

assert.equal(
  resolvePreviewRel({
    previewMode: "program",
    platform: "youtube",
    platformExported: true,
    roughCamId: "cam_b",
    sourceCamId: "cam_a",
  }),
  "exports/youtube.mp4",
);

const at1 = clipAtProgramMs(timeline, 3500);
assert.equal(at1.clip.camera_id, "cam_b");
assert.equal(programMsToSrcMs(at1.clip, 3500), 5500);

assert.equal(
  refineToCssFilter({
    effects: [{ id: "blur", intensity: 50 }],
    stickers: [],
    transition: "cut",
    adjustment: { brightness: 10, contrast: 0, saturation: 0 },
    titleText: "",
    keyframes: [],
  }),
  "brightness(1.1) blur(4px)",
);

function intensityAtTime(effectId, tMs, keyframes, fallback) {
  const pts = keyframes.filter((k) => k.effectId === effectId).sort((a, b) => a.tMs - b.tMs);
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

assert.equal(
  intensityAtTime("blur", 500, [
    { effectId: "blur", tMs: 0, intensity: 0 },
    { effectId: "blur", tMs: 1000, intensity: 100 },
  ], 35),
  50,
);

console.log("smoke_preview: OK (refine+preview+keyframes asserts)");

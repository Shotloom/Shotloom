/**
 * Roundtrip smoke del mapper REALE Shotloom ↔ scena bridge (DoD #45, item 1).
 * Importa `src/timeline-map.ts` (non una copia inline) → esegui con bun:
 *   bun packages/shotloom-bridge/scripts/smoke_timeline_map.mjs
 */
import assert from "node:assert/strict";
import {
  applyMediaIdMap,
  camerasFromTimeline,
  sceneToShotloomTimeline,
  shotloomTimelineToScene,
} from "../src/timeline-map.ts";

const tl = {
  schema_version: "1.0",
  platform: "youtube",
  fps: 25,
  tracks: [
    {
      id: "program",
      kind: "video",
      role: "program",
      clips: [
        {
          camera_id: "cam_a",
          src_in_ms: 1000,
          src_out_ms: 4000,
          timeline_in_ms: 0,
          timeline_out_ms: 3000,
          // lock utente + crop (viewport #18): devono sopravvivere al roundtrip
          meta: {
            user_locked: true,
            reason: "swap",
            ai_generated: false,
            crop: { x: 0.1, y: 0.0, w: 0.8, h: 0.8 },
          },
        },
        {
          camera_id: "cam_b",
          src_in_ms: 5000,
          src_out_ms: 8000,
          timeline_in_ms: 3000,
          timeline_out_ms: 6000,
          meta: { user_locked: false, reason: null, ai_generated: true, crop: null },
        },
      ],
    },
    {
      id: "ref_cam_a",
      kind: "video",
      role: "camera_reference",
      camera_id: "cam_a",
      clips: [
        {
          camera_id: "cam_a",
          src_in_ms: 0,
          src_out_ms: 10000,
          timeline_in_ms: 0,
          timeline_out_ms: 10000,
        },
      ],
    },
    {
      id: "audio_mix",
      kind: "audio",
      role: "mix",
      clips: [
        {
          camera_id: "cam_a",
          src_in_ms: 0,
          src_out_ms: 6000,
          timeline_in_ms: 0,
          timeline_out_ms: 6000,
        },
      ],
    },
  ],
};

// --- forward: timeline → scena bridge ---
const scene = shotloomTimelineToScene(tl);
assert.equal(scene.platform, "youtube");
assert.equal(scene.fps, 25);
assert.equal(scene.program.length, 2);
assert.equal(scene.references.length, 1);
assert.equal(scene.audio.length, 1, "la traccia mix deve finire nell'audio della scena");
const p0 = scene.program[0];
assert.equal(p0.cameraId, "cam_a");
assert.equal(p0.startMs, 0);
assert.equal(p0.durationMs, 3000);
assert.equal(p0.srcInMs, 1000);
assert.equal(p0.srcOutMs, 4000);
assert.equal(p0.userLocked, true);
assert.deepEqual(p0.crop, { x: 0.1, y: 0.0, w: 0.8, h: 0.8 });
assert.equal(p0.mediaId, "shotloom:cam_a");

// --- back: scena → timeline (deve preservare clip, lock, crop, ref, mix) ---
const back = sceneToShotloomTimeline(scene);
assert.equal(back.platform, "youtube");
assert.equal(back.fps, 25);
const prog = back.tracks.find((t) => t.role === "program");
assert.equal(prog.clips.length, 2);
assert.equal(prog.clips[0].camera_id, "cam_a");
assert.equal(prog.clips[0].src_in_ms, 1000);
assert.equal(prog.clips[0].src_out_ms, 4000);
assert.equal(prog.clips[0].timeline_in_ms, 0);
assert.equal(prog.clips[0].timeline_out_ms, 3000);
assert.equal(prog.clips[0].meta.user_locked, true);
assert.deepEqual(prog.clips[0].meta.crop, { x: 0.1, y: 0.0, w: 0.8, h: 0.8 });
assert.equal(prog.clips[1].camera_id, "cam_b");
assert.ok(back.tracks.some((t) => t.role === "camera_reference" && t.camera_id === "cam_a"));
assert.ok(back.tracks.some((t) => t.role === "mix" && t.kind === "audio"));

// --- remap mediaId dopo che OpenCut registra i proxy ---
const mapped = applyMediaIdMap(scene, { cam_a: "media_123", cam_b: "media_456" });
assert.equal(mapped.program[0].mediaId, "media_123");
assert.equal(mapped.program[1].mediaId, "media_456");
assert.equal(scene.program[0].mediaId, "shotloom:cam_a", "applyMediaIdMap non muta l'originale");

// --- elenco camere ---
assert.deepEqual(camerasFromTimeline(tl).sort(), ["cam_a", "cam_b"]);

console.log("smoke_timeline_map (src reale): OK — program/ref/mix + lock + crop + mediaId roundtrip");

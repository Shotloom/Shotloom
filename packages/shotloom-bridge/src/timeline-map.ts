/**
 * Shotloom Timeline ↔ portable bridge scene (ms-based).
 * Studio converts BridgeClip ↔ OpenCut MediaTime / VideoElement.
 */

import type { ShotloomPlatform } from "./types";

/** Minimal Shotloom timeline shapes (avoid coupling to generated shared pkg). */
export type ShotloomClip = {
  camera_id: string;
  src_in_ms: number;
  src_out_ms: number;
  timeline_in_ms: number;
  timeline_out_ms: number;
  text?: string | null;
  meta?: {
    ai_generated?: boolean;
    user_locked?: boolean;
    reason?: string | null;
    crop?: { x: number; y: number; w: number; h: number } | null;
  };
};

export type ShotloomTrack = {
  id: string;
  kind: "video" | "audio" | "subtitle";
  role?: "program" | "camera_reference" | "mix" | "subtitles";
  camera_id?: string;
  clips: ShotloomClip[];
};

export type ShotloomTimeline = {
  schema_version: string;
  platform: ShotloomPlatform;
  fps?: number;
  tracks: ShotloomTrack[];
};

export type BridgeClip = {
  id: string;
  cameraId: string;
  /** OpenCut media id once registered; before load equals `shotloom:${cameraId}`. */
  mediaId: string;
  name: string;
  startMs: number;
  durationMs: number;
  srcInMs: number;
  srcOutMs: number;
  userLocked: boolean;
  reason: string | null;
  crop: { x: number; y: number; w: number; h: number } | null;
  aiGenerated: boolean;
};

/** Sottotitolo portabile (#45 WYSIWYG): testo + finestra sul tempo timeline. */
export type BridgeSubtitle = {
  id: string;
  startMs: number;
  durationMs: number;
  text: string;
};

export type BridgeScene = {
  platform: ShotloomPlatform;
  fps: number;
  schemaVersion: string;
  program: BridgeClip[];
  references: { cameraId: string; trackId: string; clips: BridgeClip[] }[];
  audio: BridgeClip[];
  subtitles: BridgeSubtitle[];
};

function clipId(prefix: string, cameraId: string, index: number): string {
  return `${prefix}:${cameraId}:${index}`;
}

function toBridgeClip(
  clip: ShotloomClip,
  prefix: string,
  index: number,
): BridgeClip {
  const durationMs = Math.max(0, clip.timeline_out_ms - clip.timeline_in_ms);
  return {
    id: clipId(prefix, clip.camera_id, index),
    cameraId: clip.camera_id,
    mediaId: `shotloom:${clip.camera_id}`,
    name: `${clip.camera_id} · ${index + 1}`,
    startMs: clip.timeline_in_ms,
    durationMs,
    srcInMs: clip.src_in_ms,
    srcOutMs: clip.src_out_ms,
    userLocked: !!clip.meta?.user_locked,
    reason: clip.meta?.reason ?? null,
    crop: clip.meta?.crop ?? null,
    aiGenerated: clip.meta?.ai_generated ?? true,
  };
}

function fromBridgeClip(clip: BridgeClip): ShotloomClip {
  return {
    camera_id: clip.cameraId,
    src_in_ms: clip.srcInMs,
    src_out_ms: clip.srcOutMs,
    timeline_in_ms: clip.startMs,
    timeline_out_ms: clip.startMs + clip.durationMs,
    meta: {
      ai_generated: clip.aiGenerated,
      user_locked: clip.userLocked,
      reason: clip.reason,
      crop: clip.crop,
    },
  };
}

/** Shotloom timeline → portable bridge scene. */
export function shotloomTimelineToScene(tl: ShotloomTimeline): BridgeScene {
  const programTrack = tl.tracks.find((t) => t.role === "program" && t.kind === "video");
  const refTracks = tl.tracks.filter(
    (t) => t.role === "camera_reference" && t.kind === "video",
  );
  const audioTracks = tl.tracks.filter((t) => t.kind === "audio" || t.role === "mix");
  const subtitleTrack = tl.tracks.find(
    (t) => t.role === "subtitles" || t.kind === "subtitle",
  );

  return {
    platform: tl.platform,
    fps: tl.fps ?? 30,
    schemaVersion: tl.schema_version || "1.0",
    program: (programTrack?.clips ?? []).map((c, i) => toBridgeClip(c, "prog", i)),
    references: refTracks.map((t) => ({
      cameraId: t.camera_id ?? "cam",
      trackId: t.id,
      clips: t.clips.map((c, i) => toBridgeClip(c, `ref:${t.id}`, i)),
    })),
    audio: audioTracks.flatMap((t) =>
      t.clips.map((c, i) => toBridgeClip(c, `aud:${t.id}`, i)),
    ),
    subtitles: (subtitleTrack?.clips ?? [])
      .map((c, i) => ({
        id: `sub:${i}`,
        startMs: c.timeline_in_ms,
        durationMs: Math.max(0, c.timeline_out_ms - c.timeline_in_ms),
        text: (c.text ?? "").trim(),
      }))
      .filter((s) => s.text.length > 0),
  };
}

/**
 * Bridge scene → Shotloom timeline (program + optional refs/audio).
 * Export server consumes program track primarily.
 */
export function sceneToShotloomTimeline(scene: BridgeScene): ShotloomTimeline {
  const tracks: ShotloomTrack[] = [
    {
      id: "program",
      kind: "video",
      role: "program",
      clips: scene.program.map(fromBridgeClip),
    },
  ];

  for (const ref of scene.references) {
    tracks.push({
      id: ref.trackId,
      kind: "video",
      role: "camera_reference",
      camera_id: ref.cameraId,
      clips: ref.clips.map(fromBridgeClip),
    });
  }

  if (scene.audio.length) {
    tracks.push({
      id: "mix",
      kind: "audio",
      role: "mix",
      clips: scene.audio.map(fromBridgeClip),
    });
  }

  if (scene.subtitles.length) {
    // camera_id vuoto: i sottotitoli non appartengono a una camera (il server, quando
    // rigenera, li riscrive con la cam ref; camerasFromTimeline salta le tracce subtitle)
    tracks.push({
      id: "subtitles",
      kind: "subtitle",
      role: "subtitles",
      clips: scene.subtitles.map((s) => ({
        camera_id: "",
        src_in_ms: s.startMs,
        src_out_ms: s.startMs + s.durationMs,
        timeline_in_ms: s.startMs,
        timeline_out_ms: s.startMs + s.durationMs,
        text: s.text,
      })),
    });
  }

  return {
    schema_version: scene.schemaVersion,
    platform: scene.platform,
    fps: scene.fps,
    tracks,
  };
}

/** Remap mediaId after OpenCut registers proxy files. */
export function applyMediaIdMap(
  scene: BridgeScene,
  cameraToMediaId: Record<string, string>,
): BridgeScene {
  const mapClip = (c: BridgeClip): BridgeClip => ({
    ...c,
    mediaId: cameraToMediaId[c.cameraId] ?? c.mediaId,
  });
  return {
    ...scene,
    program: scene.program.map(mapClip),
    references: scene.references.map((r) => ({
      ...r,
      clips: r.clips.map(mapClip),
    })),
    audio: scene.audio.map(mapClip),
  };
}

/** Collect unique camera ids from a Shotloom timeline (subtitle tracks excluded). */
export function camerasFromTimeline(tl: ShotloomTimeline): string[] {
  const ids = new Set<string>();
  for (const t of tl.tracks) {
    if (t.kind === "subtitle" || t.role === "subtitles") continue;
    if (t.camera_id) ids.add(t.camera_id);
    for (const c of t.clips) if (c.camera_id) ids.add(c.camera_id);
  }
  return [...ids];
}

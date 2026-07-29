/**
 * Apply / read BridgeScene on OpenCut EditorCore (MediaTime + SceneTracks).
 */

import type { BridgeClip, BridgeScene, ShotloomPlatform } from "@shotloom/bridge";
import {
	applyMediaIdMap,
	camerasFromTimeline,
	createShotloomApi,
	getShotloomPlatform,
	getShotloomProjectId,
	getShotloomToken,
	sceneToShotloomTimeline,
	shotloomTimelineToScene,
	type ShotloomTimeline,
} from "@shotloom/bridge";
import type { EditorCore } from "@/core";
import type { SceneTracks, VideoElement, VideoTrack } from "@/timeline";
import { generateUUID } from "@/utils/id";
import { processMediaAssets } from "@/media/processing";
import { MAIN_TRACK_NAME } from "@/timeline/placement/main-track";
import { buildDefaultParamValues, getBuiltInElementParams } from "@/params/registry";
import {
	mediaTimeFromSeconds,
	mediaTimeToSeconds,
	type MediaTime,
	ZERO_MEDIA_TIME,
} from "@/wasm";

/** Meta Shotloom keyed by OpenCut element id (locks/reason/crop). */
const clipMetaByElementId = new Map<
	string,
	{
		cameraId: string;
		userLocked: boolean;
		reason: string | null;
		crop: BridgeClip["crop"];
		aiGenerated: boolean;
		srcInMs: number;
		srcOutMs: number;
	}
>();

function msToMediaTime(ms: number): MediaTime {
	return mediaTimeFromSeconds({ seconds: ms / 1000 });
}

function mediaTimeToMs(t: MediaTime): number {
	return Math.round(mediaTimeToSeconds({ time: t }) * 1000);
}

function videoParams() {
	return buildDefaultParamValues(getBuiltInElementParams({ type: "video" }));
}

function bridgeClipToVideoElement(clip: BridgeClip): VideoElement {
	const id = generateUUID();
	clipMetaByElementId.set(id, {
		cameraId: clip.cameraId,
		userLocked: clip.userLocked,
		reason: clip.reason,
		crop: clip.crop,
		aiGenerated: clip.aiGenerated,
		srcInMs: clip.srcInMs,
		srcOutMs: clip.srcOutMs,
	});
	return {
		id,
		type: "video",
		mediaId: clip.mediaId,
		name: clip.name,
		duration: msToMediaTime(clip.durationMs),
		startTime: msToMediaTime(clip.startMs),
		trimStart: msToMediaTime(clip.srcInMs),
		trimEnd: ZERO_MEDIA_TIME,
		sourceDuration: msToMediaTime(clip.srcOutMs),
		isSourceAudioEnabled: true,
		hidden: false,
		params: videoParams(),
	};
}

function videoElementToBridgeClip(el: VideoElement): BridgeClip {
	const meta = clipMetaByElementId.get(el.id);
	const startMs = mediaTimeToMs(el.startTime);
	const durationMs = mediaTimeToMs(el.duration);
	const trimStart = mediaTimeToMs(el.trimStart);
	const srcInMs = meta?.srcInMs ?? trimStart;
	const srcOutMs =
		meta?.srcOutMs ??
		(el.sourceDuration
			? mediaTimeToMs(el.sourceDuration)
			: trimStart + durationMs);
	const cameraId =
		meta?.cameraId ??
		(el.mediaId.startsWith("shotloom:")
			? el.mediaId.slice("shotloom:".length)
			: el.name.split(" ")[0] || "cam");

	return {
		id: el.id,
		cameraId,
		mediaId: el.mediaId,
		name: el.name,
		startMs,
		durationMs,
		srcInMs,
		srcOutMs: Math.max(srcOutMs, srcInMs + durationMs),
		userLocked: meta?.userLocked ?? false,
		reason: meta?.reason ?? null,
		crop: meta?.crop ?? null,
		aiGenerated: meta?.aiGenerated ?? true,
	};
}

export function bridgeSceneToSceneTracks(scene: BridgeScene): SceneTracks {
	const main: VideoTrack = {
		id: generateUUID(),
		name: MAIN_TRACK_NAME,
		type: "video",
		elements: scene.program.map(bridgeClipToVideoElement),
		muted: false,
		hidden: false,
	};

	const overlay: VideoTrack[] = scene.references.map((ref) => ({
		id: generateUUID(),
		name: `Ref ${ref.cameraId}`,
		type: "video" as const,
		elements: ref.clips.map(bridgeClipToVideoElement),
		muted: true,
		hidden: true,
	}));

	return {
		overlay,
		main,
		audio: [],
	};
}

export function sceneTracksToBridgeScene(
	tracks: SceneTracks,
	platform: ShotloomPlatform,
	fps = 30,
	schemaVersion = "1.0",
): BridgeScene {
	const program = tracks.main.elements
		.filter((e): e is VideoElement => e.type === "video")
		.map(videoElementToBridgeClip);

	const references = tracks.overlay
		.filter((t): t is VideoTrack => t.type === "video")
		.map((t, i) => {
			const clips = t.elements
				.filter((e): e is VideoElement => e.type === "video")
				.map(videoElementToBridgeClip);
			const cameraId = clips[0]?.cameraId ?? `ref_${i}`;
			return {
				cameraId,
				trackId: t.id,
				clips,
			};
		});

	return {
		platform,
		fps,
		schemaVersion,
		program,
		references,
		audio: [],
	};
}

export async function registerProxyMedia({
	editor,
	opencutProjectId,
	shotloomProjectId,
	cameraIds,
}: {
	editor: EditorCore;
	opencutProjectId: string;
	shotloomProjectId: string;
	cameraIds: string[];
}): Promise<Record<string, string>> {
	const api = createShotloomApi();
	const map: Record<string, string> = {};

	for (const cam of cameraIds) {
		try {
			const blob = await api.fetchArtifactBlob(
				shotloomProjectId,
				`proxy/${cam}.mp4`,
			);
			const file = new File([blob], `${cam}.mp4`, { type: "video/mp4" });
			// stesso processing dell'import normale OpenCut → genera thumbnail +
			// metadata (width/height/durata): senza, il clip in timeline restava
			// senza anteprima (usa mediaAsset.thumbnailUrl come sfondo, #45)
			const [processed] = await processMediaAssets({ files: [file] });
			if (!processed) continue;
			const asset = await editor.media.addMediaAsset({
				projectId: opencutProjectId,
				asset: { ...processed, name: cam },
			});
			if (asset) map[cam] = asset.id;
		} catch (err) {
			console.warn(`Shotloom proxy missing for ${cam}`, err);
		}
	}
	return map;
}

export async function loadShotloomTimelineIntoEditor({
	editor,
	opencutProjectId,
}: {
	editor: EditorCore;
	opencutProjectId: string;
}): Promise<{ ok: boolean; message: string }> {
	const shotloomProjectId = getShotloomProjectId();
	if (!shotloomProjectId) {
		return { ok: false, message: "Nessun progetto Shotloom collegato" };
	}
	if (!getShotloomToken()) {
		return { ok: false, message: "Manca token Shotloom" };
	}

	const api = createShotloomApi();
	const platform = getShotloomPlatform();

	let tl: ShotloomTimeline;
	try {
		tl = await api.getTimeline(shotloomProjectId, platform);
	} catch (e) {
		return {
			ok: false,
			message: e instanceof Error ? e.message : "Timeline non disponibile",
		};
	}

	const cameraIds = camerasFromTimeline(tl);
	const mediaMap = await registerProxyMedia({
		editor,
		opencutProjectId,
		shotloomProjectId,
		cameraIds,
	});

	let scene = shotloomTimelineToScene(tl);
	scene = applyMediaIdMap(scene, mediaMap);
	const tracks = bridgeSceneToSceneTracks(scene);
	editor.scenes.updateSceneTracks({ tracks });

	return {
		ok: true,
		message: `Caricata timeline ${platform} (${scene.program.length} clip)`,
	};
}

export async function saveEditorTimelineToShotloom({
	editor,
}: {
	editor: EditorCore;
}): Promise<{ ok: boolean; message: string }> {
	const shotloomProjectId = getShotloomProjectId();
	if (!shotloomProjectId) {
		return { ok: false, message: "Nessun progetto Shotloom collegato" };
	}
	const active = editor.scenes.getActiveScene();
	if (!active) {
		return { ok: false, message: "Nessuna scena attiva" };
	}

	const platform = getShotloomPlatform();
	const bridge = sceneTracksToBridgeScene(active.tracks, platform);
	const timeline = sceneToShotloomTimeline(bridge);
	const api = createShotloomApi();
	await api.putTimeline(shotloomProjectId, platform, timeline);
	return { ok: true, message: `Salvato override ${platform}` };
}

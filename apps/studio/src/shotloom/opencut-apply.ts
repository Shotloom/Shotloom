/**
 * Apply / read BridgeScene on OpenCut EditorCore (MediaTime + SceneTracks).
 */

import type {
	BridgeClip,
	BridgeScene,
	BridgeSubtitle,
	ShotloomPlatform,
} from "@shotloom/bridge";
import {
	applyMediaIdMap,
	camerasFromTimeline,
	createShotloomApi,
	getShotloomPlatform,
	getShotloomProjectId,
	getShotloomToken,
	sceneToShotloomTimeline,
	SHOTLOOM_PLATFORMS,
	shotloomTimelineToScene,
	type ShotloomTimeline,
} from "@shotloom/bridge";
import type { EditorCore } from "@/core";
import type {
	OverlayTrack,
	SceneTracks,
	TextElement,
	TextTrack,
	VideoElement,
	VideoTrack,
} from "@/timeline";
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

function textParams() {
	return buildDefaultParamValues(getBuiltInElementParams({ type: "text" }));
}

// Geometria sottotitoli allineata all'export (libass _subtitle_style, spazio-script
// PlayResY=288 default del filtro subtitles di ffmpeg). Serve a mettere preview e burn
// nella STESSA fascia, alla STESSA scala (#45).
const LIBASS_REF = 288;
const TEXT_LINE_HEIGHT = 1.2; // = DEFAULTS.text.lineHeight OpenCut
const FONT_SIZE_SCALE_REFERENCE = 90; // = OpenCut: scaledFontSizePx = fontSize * H / 90

/** Manda a capo per parole entro un budget di caratteri: OpenCut spezza SOLO su `\n`,
 * quindi il wrapping va fatto qui (altrimenti riga unica che sfora il frame). */
function wrapSubtitle(text: string, maxChars: number): string {
	const words = text.replace(/\s+/g, " ").trim().split(" ");
	const lines: string[] = [];
	let line = "";
	for (const w of words) {
		if (line && line.length + 1 + w.length > maxChars) {
			lines.push(line);
			line = w;
		} else {
			line = line ? `${line} ${w}` : w;
		}
	}
	if (line) lines.push(line);
	return lines.join("\n");
}

/**
 * Sottotitolo Shotloom → TextElement OpenCut: dimensione e posizione derivate dalla
 * stessa geometria di libass usata in export, a capo adattato al FORMATO (verticale vs
 * orizzontale). Il blocco ha il fondo a `marginV` dal fondo frame come il burn → preview
 * e export nella stessa fascia (#45). Preview (canvas) vs libass: visivamente uguale, non
 * pixel-identico (due renderer diversi).
 */
function bridgeSubtitleToTextElement(
	sub: BridgeSubtitle,
	canvas: { width: number; height: number },
): TextElement {
	const params = textParams();
	const vertical = canvas.height >= canvas.width;
	const fontScript = vertical ? 14 : 24; // = _subtitle_style export (unità script 288)
	const marginScript = vertical ? 55 : 40; // verticale: lower third, via dal volto
	// scaledFontSizePx OpenCut = fontSize*H/90; per eguagliare il nominale libass
	// (fontScript/288 * H) → fontSize = fontScript/288 * 90.
	const fontSize = (fontScript / LIBASS_REF) * FONT_SIZE_SCALE_REFERENCE;
	const scaledFontSizePx = (fontSize * canvas.height) / FONT_SIZE_SCALE_REFERENCE;
	// a capo in base al formato: quanti caratteri stanno nella larghezza utile (~0.5em/glifo)
	const maxChars = Math.max(
		8,
		Math.floor((canvas.width * 0.86) / (scaledFontSizePx * 0.5)),
	);
	const content = wrapSubtitle(sub.text, maxChars);
	const lineCount = content.split("\n").length;
	// blocco col FONDO a marginScript dal fondo frame (= libass Alignment=2, bottom-center)
	const marginBottomPx = (marginScript / LIBASS_REF) * canvas.height;
	const blockHeight = lineCount * scaledFontSizePx * TEXT_LINE_HEIGHT;
	params.content = content;
	params.fontSize = fontSize;
	params.textAlign = "center";
	// box semi-trasparente dietro il testo (leggibile su ogni sfondo, come il burn export
	// con BorderStyle=3). paddingX/Y sono scalati da OpenCut per fontSize/15.
	params["background.enabled"] = true;
	params["background.color"] = "rgba(0,0,0,0.55)";
	params["background.paddingX"] = 60;
	params["background.paddingY"] = 30;
	params["background.cornerRadius"] = 18;
	params["transform.positionX"] = 0;
	// positionY positivo = verso il basso (cy = H/2 + posY)
	params["transform.positionY"] =
		canvas.height / 2 - marginBottomPx - blockHeight / 2;
	return {
		id: generateUUID(),
		type: "text",
		name: sub.text.slice(0, 24) || "Sottotitolo",
		duration: msToMediaTime(sub.durationMs),
		startTime: msToMediaTime(sub.startMs),
		trimStart: ZERO_MEDIA_TIME,
		trimEnd: ZERO_MEDIA_TIME,
		params,
	};
}

/** Canvas canonico per piattaforma (deve combaciare con quello applicato dalla UI). */
export const CANVAS_BY_PLATFORM: Record<
	ShotloomPlatform,
	{ width: number; height: number }
> = {
	youtube: { width: 1920, height: 1080 },
	facebook: { width: 1920, height: 1080 },
	tiktok: { width: 1080, height: 1920 },
	instagram: { width: 1080, height: 1920 },
};

/** Contesto per mappare crop↔transform: canvas della piattaforma + dimensioni sorgente. */
type BridgeBuildCtx = {
	canvas: { width: number; height: number };
	assetDims: Map<string, { width: number; height: number }>;
};

const CROP_UNIFORM_EPS = 0.02; // tolleranza per accettare uno scale "uniforme"

/**
 * `meta.crop` (rect 0..1 sul sorgente) → transform OpenCut che riempie il canvas
 * mostrando esattamente quel rect (stesso modello del compositor: contain baseline
 * `k=min(CW/SW,CH/SH)`, scale moltiplica, position in px dal centro; il resto è clippato
 * dal canvas). WYSIWYG (#45): il preview rende lo stesso crop dell'export `_viewport_geom`.
 *
 * Ritorna null se non c'è crop o se il crop NON ha l'aspect del canvas (scale non uniforme
 * = deformazione): meglio nessun crop nel preview che un'immagine stirata. Lo smart-crop
 * 9:16 ha per costruzione aspect == canvas → scale uniforme → sempre applicato.
 */
function cropToTransform({
	crop,
	canvas,
	source,
}: {
	crop: { x: number; y: number; w: number; h: number };
	canvas: { width: number; height: number };
	source: { width: number; height: number };
}): { scaleX: number; scaleY: number; positionX: number; positionY: number } | null {
	const { width: CW, height: CH } = canvas;
	const { width: SW, height: SH } = source;
	if (crop.w <= 0 || crop.h <= 0 || SW <= 0 || SH <= 0) return null;
	const k = Math.min(CW / SW, CH / SH);
	const scaleX = CW / (crop.w * SW * k);
	const scaleY = CH / (crop.h * SH * k);
	if (Math.abs(scaleX - scaleY) / Math.max(scaleX, scaleY) > CROP_UNIFORM_EPS) {
		return null; // crop non conforme all'aspect del canvas → non deformare
	}
	const positionX = CW * ((0.5 - crop.x) / crop.w - 0.5);
	const positionY = CH * ((0.5 - crop.y) / crop.h - 0.5);
	// crop identità (nessuna trasformazione utile) → default
	if (
		Math.abs(scaleX - 1) < 1e-3 &&
		Math.abs(scaleY - 1) < 1e-3 &&
		Math.abs(positionX) < 0.5 &&
		Math.abs(positionY) < 0.5
	) {
		return null;
	}
	return { scaleX, scaleY, positionX, positionY };
}

/** Inverso di cropToTransform: transform corrente dell'elemento → `meta.crop`.
 * Serve al round-trip: se l'utente sposta/zooma un clip in OpenCut, la modifica torna
 * nella timeline e finisce in export. Ritorna null se il transform è identità (nessun crop). */
function transformToCrop({
	params,
	canvas,
	source,
}: {
	params: Record<string, unknown>;
	canvas: { width: number; height: number };
	source: { width: number; height: number };
}): { x: number; y: number; w: number; h: number } | null {
	const num = (v: unknown, fb: number) => (typeof v === "number" ? v : fb);
	const scaleX = num(params["transform.scaleX"], 1);
	const scaleY = num(params["transform.scaleY"], 1);
	const positionX = num(params["transform.positionX"], 0);
	const positionY = num(params["transform.positionY"], 0);
	const { width: CW, height: CH } = canvas;
	const { width: SW, height: SH } = source;
	if (SW <= 0 || SH <= 0 || scaleX <= 0 || scaleY <= 0) return null;
	const k = Math.min(CW / SW, CH / SH);
	const clamp01 = (v: number) => Math.min(1, Math.max(0, v));
	const round4 = (v: number) => Math.round(v * 1e4) / 1e4;
	const w = clamp01(CW / (scaleX * SW * k));
	const h = clamp01(CH / (scaleY * SH * k));
	const x = clamp01(0.5 - w * (positionX / CW + 0.5));
	const y = clamp01(0.5 - h * (positionY / CH + 0.5));
	if (x < 1e-3 && y < 1e-3 && Math.abs(w - 1) < 1e-3 && Math.abs(h - 1) < 1e-3) {
		return null; // identità → nessun crop
	}
	return { x: round4(x), y: round4(y), w: round4(w), h: round4(h) };
}

function bridgeClipToVideoElement(clip: BridgeClip, ctx?: BridgeBuildCtx): VideoElement {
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
	const params = videoParams();
	// crop 9:16 → transform OpenCut: il preview mostra ESATTAMENTE ciò che esporterà
	// (persona zoomata a riempire il verticale), stesso rect dell'export (#45 WYSIWYG).
	if (clip.crop && ctx) {
		const source = ctx.assetDims.get(clip.mediaId);
		const t = source
			? cropToTransform({ crop: clip.crop, canvas: ctx.canvas, source })
			: null;
		if (t) {
			params["transform.scaleX"] = t.scaleX;
			params["transform.scaleY"] = t.scaleY;
			params["transform.positionX"] = t.positionX;
			params["transform.positionY"] = t.positionY;
		}
	}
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
		params,
	};
}

function videoElementToBridgeClip(el: VideoElement, ctx?: BridgeBuildCtx): BridgeClip {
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

	// round-trip: il crop lo derivo dal transform CORRENTE dell'elemento (se l'utente lo
	// ha spostato/zoomato la modifica esce in export). Senza ctx (o media ignoto) tengo
	// il crop originale memorizzato.
	let crop = meta?.crop ?? null;
	if (ctx) {
		const source = ctx.assetDims.get(el.mediaId);
		if (source) {
			crop = transformToCrop({ params: el.params, canvas: ctx.canvas, source });
		}
	}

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
		crop,
		aiGenerated: meta?.aiGenerated ?? true,
	};
}

export function bridgeSceneToSceneTracks(
	scene: BridgeScene,
	ctx?: BridgeBuildCtx,
): SceneTracks {
	const main: VideoTrack = {
		id: generateUUID(),
		name: MAIN_TRACK_NAME,
		type: "video",
		elements: scene.program.map((c) => bridgeClipToVideoElement(c, ctx)),
		muted: false,
		hidden: false,
	};

	const overlay: OverlayTrack[] = scene.references.map((ref) => ({
		id: generateUUID(),
		name: `Ref ${ref.cameraId}`,
		type: "video" as const,
		elements: ref.clips.map((c) => bridgeClipToVideoElement(c, ctx)),
		muted: true,
		hidden: true,
	}));

	// sottotitoli come TextTrack visibile (#45 WYSIWYG): il preview mostra ciò che l'export
	// brucia. Canvas della piattaforma per posizionarli in basso come l'export.
	if (scene.subtitles.length) {
		const canvas = ctx?.canvas ?? CANVAS_BY_PLATFORM[scene.platform];
		const subtitleTrack: TextTrack = {
			id: generateUUID(),
			name: "Sottotitoli",
			type: "text",
			elements: scene.subtitles.map((s) => bridgeSubtitleToTextElement(s, canvas)),
			hidden: false,
		};
		overlay.push(subtitleTrack);
	}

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
	ctx?: BridgeBuildCtx,
): BridgeScene {
	const program = tracks.main.elements
		.filter((e): e is VideoElement => e.type === "video")
		.map((e) => videoElementToBridgeClip(e, ctx));

	const references = tracks.overlay
		.filter((t): t is VideoTrack => t.type === "video")
		.map((t, i) => {
			const clips = t.elements
				.filter((e): e is VideoElement => e.type === "video")
				.map((e) => videoElementToBridgeClip(e, ctx));
			const cameraId = clips[0]?.cameraId ?? `ref_${i}`;
			return {
				cameraId,
				trackId: t.id,
				clips,
			};
		});

	// roundtrip sottotitoli: le TextTrack tornano in traccia subtitles → export (#45).
	// Testo/timing editati in OpenCut finiscono nell'esportato.
	const subtitles: BridgeSubtitle[] = tracks.overlay
		.filter((t): t is TextTrack => t.type === "text")
		.flatMap((t) =>
			t.elements
				.filter((e): e is TextElement => e.type === "text")
				.map((e) => ({
					id: e.id,
					startMs: mediaTimeToMs(e.startTime),
					durationMs: mediaTimeToMs(e.duration),
					// collassa gli a-capo del wrap: il testo salvato resta una riga pulita,
					// il wrapping si riapplica al caricamento in base al formato
					text:
						typeof e.params?.content === "string"
							? e.params.content.replace(/\s+/g, " ").trim()
							: "",
				}))
				.filter((s) => s.text.trim().length > 0),
		);

	return {
		platform,
		fps,
		schemaVersion,
		program,
		references,
		audio: [],
		subtitles,
	};
}

/** Dimensioni sorgente per media id (per la matematica crop↔transform). */
function assetDimsMap(
	editor: EditorCore,
): Map<string, { width: number; height: number }> {
	const dims = new Map<string, { width: number; height: number }>();
	for (const a of editor.media.getAssets()) {
		if (
			typeof a.width === "number" &&
			typeof a.height === "number" &&
			a.width > 0 &&
			a.height > 0
		) {
			dims.set(a.id, { width: a.width, height: a.height });
		}
	}
	return dims;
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
	// dedup: il media è a livello progetto (condiviso tra le scene delle piattaforme).
	// Senza questo, ogni «Carica»/switch riaggiungeva gli stessi proxy nel bin.
	const existing = new Map(editor.media.getAssets().map((a) => [a.name, a.id]));

	for (const cam of cameraIds) {
		const already = existing.get(cam);
		if (already) {
			map[cam] = already;
			continue;
		}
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
			if (asset) {
				map[cam] = asset.id;
				existing.set(cam, asset.id);
			}
		} catch (err) {
			console.warn(`Shotloom proxy missing for ${cam}`, err);
		}
	}
	return map;
}

const PLATFORM_SCENE_NAME: Record<ShotloomPlatform, string> = {
	youtube: "YouTube",
	tiktok: "TikTok",
	instagram: "Instagram",
	facebook: "Facebook",
};

/** Passa alla scena della piattaforma (edit preservati per scena). false se non caricata. */
export async function switchToPlatformScene({
	editor,
	platform,
}: {
	editor: EditorCore;
	platform: ShotloomPlatform;
}): Promise<boolean> {
	const name = PLATFORM_SCENE_NAME[platform];
	const scene = editor.scenes.getScenes().find((s) => s.name === name);
	if (!scene) return false;
	await editor.scenes.switchToScene({ sceneId: scene.id });
	return true;
}

/**
 * Carica OGNI piattaforma come una SCENA OpenCut (#45): media condiviso (registrato
 * una volta, deduplicato), timeline per-piattaforma in scene distinte → edit manuali
 * preservati per scena. Attiva la scena della piattaforma corrente.
 */
export async function loadShotloomPlatformsIntoEditor({
	editor,
	opencutProjectId,
}: {
	editor: EditorCore;
	opencutProjectId: string;
}): Promise<{ ok: boolean; message: string; loaded: ShotloomPlatform[] }> {
	const shotloomProjectId = getShotloomProjectId();
	if (!shotloomProjectId) {
		return { ok: false, message: "Nessun progetto Shotloom collegato", loaded: [] };
	}
	if (!getShotloomToken()) {
		return { ok: false, message: "Manca token Shotloom", loaded: [] };
	}
	const api = createShotloomApi();

	// 1. timeline per piattaforma (salta quelle non ancora generate)
	const perPlatform: { platform: ShotloomPlatform; tl: ShotloomTimeline }[] = [];
	for (const { id } of SHOTLOOM_PLATFORMS) {
		try {
			perPlatform.push({ platform: id, tl: await api.getTimeline(shotloomProjectId, id) });
		} catch {
			/* non generata per questa piattaforma */
		}
	}
	if (perPlatform.length === 0) {
		return { ok: false, message: "Nessuna timeline: lancia «Analizza e monta»", loaded: [] };
	}

	// 2. media UNA volta (union camere, dedup) — condiviso tra le scene
	const cams = [...new Set(perPlatform.flatMap(({ tl }) => camerasFromTimeline(tl)))];
	const mediaMap = await registerProxyMedia({
		editor,
		opencutProjectId,
		shotloomProjectId,
		cameraIds: cams,
	});
	const assetDims = assetDimsMap(editor); // dopo la registrazione: dims disponibili

	// 3. una scena per piattaforma (riusa la scena "Main" iniziale per la prima)
	const platformNames = Object.values(PLATFORM_SCENE_NAME);
	for (let i = 0; i < perPlatform.length; i++) {
		const { platform, tl } = perPlatform[i];
		const name = PLATFORM_SCENE_NAME[platform];
		const scenes = editor.scenes.getScenes();
		let sceneId = scenes.find((s) => s.name === name)?.id ?? null;
		if (!sceneId) {
			const main = scenes.find((s) => s.isMain);
			if (i === 0 && main && !scenes.some((s) => platformNames.includes(s.name))) {
				await editor.scenes.renameScene({ sceneId: main.id, name });
				sceneId = main.id;
			} else {
				sceneId = await editor.scenes.createScene({ name, isMain: false });
			}
		}
		await editor.scenes.switchToScene({ sceneId });
		const scene = applyMediaIdMap(shotloomTimelineToScene(tl), mediaMap);
		// crop→transform con il canvas della PIATTAFORMA (non quello corrente del progetto):
		// così l'anteprima di ogni scena mostra il crop giusto quando è attiva.
		const ctx: BridgeBuildCtx = { canvas: CANVAS_BY_PLATFORM[platform], assetDims };
		editor.scenes.updateSceneTracks({ tracks: bridgeSceneToSceneTracks(scene, ctx) });
	}

	// 4. attiva la scena della piattaforma corrente (o la prima caricata)
	const current = getShotloomPlatform();
	const loaded = perPlatform.map((p) => p.platform);
	await switchToPlatformScene({ editor, platform: loaded.includes(current) ? current : loaded[0] });

	return { ok: true, message: `Caricate ${loaded.length} piattaforme come scene`, loaded };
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
	const ctx: BridgeBuildCtx = {
		canvas: CANVAS_BY_PLATFORM[platform],
		assetDims: assetDimsMap(editor),
	};
	const tracks = bridgeSceneToSceneTracks(scene, ctx);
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
	// round-trip WYSIWYG: il crop viene riletto dal transform corrente dei clip → le
	// modifiche fatte in OpenCut (spostare/zoomare) finiscono nella timeline esportata.
	const ctx: BridgeBuildCtx = {
		canvas: CANVAS_BY_PLATFORM[platform],
		assetDims: assetDimsMap(editor),
	};
	const bridge = sceneTracksToBridgeScene(active.tracks, platform, 30, "1.0", ctx);
	const timeline = sceneToShotloomTimeline(bridge);
	const api = createShotloomApi();
	await api.putTimeline(shotloomProjectId, platform, timeline);
	return { ok: true, message: `Salvato override ${platform}` };
}

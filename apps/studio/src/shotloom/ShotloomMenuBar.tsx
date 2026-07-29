"use client";

/**
 * Menu Shotloom stile desktop dentro la shell OpenCut (#45): tutti i comandi
 * Shotloom in tendine (Piattaforma / Montaggio / Audio & Sottotitoli) + Esporta.
 * Le scelte persistono via PATCH /settings; la piattaforma aggiorna anche il
 * canvas OpenCut (fix regressione aspect 9:16).
 */

import { Button } from "@/components/ui/button";
import {
	DropdownMenu,
	DropdownMenuContent,
	DropdownMenuItem,
	DropdownMenuLabel,
	DropdownMenuRadioGroup,
	DropdownMenuRadioItem,
	DropdownMenuSeparator,
	DropdownMenuSub,
	DropdownMenuSubContent,
	DropdownMenuSubTrigger,
	DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useEffect, useState } from "react";
import {
	createShotloomApi,
	getShotloomPlatform,
	getShotloomToken,
	loadShotloomPlatformsIntoEditor,
	runAnalizzaEMonta,
	saveEditorTimelineToShotloom,
	setShotloomPlatform,
	SHOTLOOM_PLATFORMS,
	switchToPlatformScene,
	waitJobWs,
	type ShotloomPlatform,
} from "@/shotloom/bridge";
import { useEditor } from "@/editor/use-editor";
import { toast } from "sonner";

const CANVAS_BY_PLATFORM: Record<ShotloomPlatform, { width: number; height: number }> = {
	youtube: { width: 1920, height: 1080 },
	facebook: { width: 1920, height: 1080 },
	tiktok: { width: 1080, height: 1920 },
	instagram: { width: 1080, height: 1920 },
};

export function ShotloomMenuBar({ projectId }: { projectId: string | null }) {
	const editor = useEditor();
	const opencutProject = useEditor((e) => e.project.getActiveOrNull());
	const [busy, setBusy] = useState(false);
	const [platform, setPlatformState] = useState<ShotloomPlatform>(getShotloomPlatform);

	// scelte Shotloom (persistono lato server)
	const [audioMode, setAudioMode] = useState("ref");
	const [subLang, setSubLang] = useState("source");
	const [subMode, setSubMode] = useState("sidecar");
	const [preset, setPreset] = useState("platform_default");
	const [strategy, setStrategy] = useState("score");
	const [layout, setLayout] = useState("auto");
	const [duration, setDuration] = useState("full");
	const [durations, setDurations] = useState<
		Record<string, { mode: string; target_ms: number | null }>
	>({});

	const patch = (body: Parameters<ReturnType<typeof createShotloomApi>["patchSettings"]>[1]) => {
		if (!projectId) return;
		void createShotloomApi()
			.patchSettings(projectId, body)
			.catch(() => {});
	};

	// aggiorna il canvas OpenCut alle dimensioni della piattaforma (fix aspect 9:16)
	const applyCanvas = (p: ShotloomPlatform) => {
		const size = CANVAS_BY_PLATFORM[p];
		if (size) {
			editor.project.updateSettings({
				settings: { canvasSize: size, canvasSizeMode: "preset" },
			});
		}
	};

	// al caricamento del progetto OpenCut, allinea il canvas alla piattaforma corrente
	useEffect(() => {
		if (opencutProject) applyCanvas(platform);
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [opencutProject?.metadata.id]);

	const onPlatform = (p: ShotloomPlatform) => {
		setPlatformState(p);
		setShotloomPlatform(p);
		applyCanvas(p);
		// ogni piattaforma è una SCENA distinta: passa alla sua (edit preservati per
		// scena, media condiviso). Se non ancora caricata, «Carica»/«Analizza» le crea.
		if (opencutProject) void switchToPlatformScene({ editor, platform: p });
	};

	// carica TUTTE le piattaforme come scene OpenCut (media condiviso, edit per scena)
	const loadAll = async () => {
		if (!opencutProject) return;
		const r = await loadShotloomPlatformsIntoEditor({
			editor,
			opencutProjectId: opencutProject.metadata.id,
		});
		if (r.ok) toast.message(r.message);
		else toast.warning(r.message);
	};

	const guard = (): boolean => {
		if (!projectId) {
			toast.error("Collega un progetto Shotloom (launch dalla home)");
			return false;
		}
		if (!getShotloomToken()) {
			toast.error("Manca il token Shotloom");
			return false;
		}
		return true;
	};

	const runJob = async (
		type: "build_edit" | "subtitles" | "caption",
		params: Record<string, string>,
		okMsg: string,
		reload = false,
	) => {
		if (!guard()) return;
		setBusy(true);
		try {
			const api = createShotloomApi();
			const job = await api.startJob(projectId!, type, params);
			await waitJobWs(job.id, getShotloomToken());
			toast.success(okMsg);
			if (reload) await loadAll();
		} catch (e) {
			toast.error(e instanceof Error ? e.message : String(e));
		} finally {
			setBusy(false);
		}
	};

	const onAnalizza = async () => {
		if (!guard()) return;
		setBusy(true);
		try {
			await runAnalizzaEMonta(createShotloomApi(), projectId!, getShotloomToken());
			toast.success("Analizza e monta completato");
			await loadAll();
		} catch (e) {
			toast.error(e instanceof Error ? e.message : String(e));
		} finally {
			setBusy(false);
		}
	};

	const onLoad = async () => {
		if (!opencutProject) return;
		setBusy(true);
		try {
			const r = await loadShotloomPlatformsIntoEditor({
				editor,
				opencutProjectId: opencutProject.metadata.id,
			});
			r.ok ? toast.success(r.message) : toast.error(r.message);
		} finally {
			setBusy(false);
		}
	};

	const onSave = async () => {
		setBusy(true);
		try {
			const r = await saveEditorTimelineToShotloom({ editor });
			r.ok ? toast.success(r.message) : toast.error(r.message);
		} finally {
			setBusy(false);
		}
	};

	const onExport = async () => {
		if (!guard()) return;
		setBusy(true);
		try {
			await saveEditorTimelineToShotloom({ editor });
			const api = createShotloomApi();
			const job = await api.export(projectId!, platform);
			await waitJobWs(job.id, getShotloomToken());
			const blob = await api.fetchArtifactBlob(projectId!, `exports/${platform}.mp4`);
			const a = document.createElement("a");
			a.href = URL.createObjectURL(blob);
			a.download = `${platform}.mp4`;
			a.click();
			URL.revokeObjectURL(a.href);
			toast.success(`Export ${platform} scaricato`);
		} catch (e) {
			toast.error(e instanceof Error ? e.message : String(e));
		} finally {
			setBusy(false);
		}
	};

	// --- setter che persistono ---
	const chooseAudio = (v: string) => {
		setAudioMode(v);
		patch({ audio_mode: v });
	};
	const chooseSubLang = (v: string) => {
		setSubLang(v);
		patch({ subtitle_language: v === "source" ? null : v });
	};
	const chooseSubMode = (v: string) => {
		setSubMode(v);
		patch({ subtitles_mode: v });
	};
	const choosePreset = (v: string) => {
		setPreset(v);
		patch({ edit_rhythm: { preset: v, strategy, cam_layout: layout } });
	};
	const chooseStrategy = (v: string) => {
		setStrategy(v);
		patch({ edit_rhythm: { preset, strategy: v, cam_layout: layout } });
	};
	const chooseLayout = (v: string) => {
		setLayout(v);
		patch({ edit_rhythm: { preset, strategy, cam_layout: v } });
	};
	const chooseDuration = (v: string) => {
		setDuration(v);
		const value =
			v === "full"
				? { mode: "full", target_ms: null }
				: { mode: "target", target_ms: Number(v) * 1000 };
		const next = { ...durations, [platform]: value };
		setDurations(next);
		patch({ durations: next });
	};

	const disabled = busy || !projectId;

	return (
		<div className="flex items-center gap-1 border-r pr-2 mr-1">
			<span className="text-xs font-semibold tracking-wide text-muted-foreground">Shotloom</span>

			{/* Piattaforma (aggiorna anche il canvas) */}
			<DropdownMenu>
				<DropdownMenuTrigger asChild>
					<Button type="button" size="sm" variant="ghost">
						{SHOTLOOM_PLATFORMS.find((p) => p.id === platform)?.label ?? "Piattaforma"} ▾
					</Button>
				</DropdownMenuTrigger>
				<DropdownMenuContent>
					<DropdownMenuLabel>Piattaforma</DropdownMenuLabel>
					<DropdownMenuRadioGroup value={platform} onValueChange={(v) => onPlatform(v as ShotloomPlatform)}>
						{SHOTLOOM_PLATFORMS.map((p) => (
							<DropdownMenuRadioItem key={p.id} value={p.id}>
								{p.label}
							</DropdownMenuRadioItem>
						))}
					</DropdownMenuRadioGroup>
				</DropdownMenuContent>
			</DropdownMenu>

			{/* Montaggio */}
			<DropdownMenu>
				<DropdownMenuTrigger asChild>
					<Button type="button" size="sm" variant="ghost" disabled={disabled}>
						Montaggio ▾
					</Button>
				</DropdownMenuTrigger>
				<DropdownMenuContent className="w-56">
					<DropdownMenuItem onClick={() => void onAnalizza()}>Analizza e monta</DropdownMenuItem>
					<DropdownMenuItem onClick={() => void onLoad()}>Carica timeline</DropdownMenuItem>
					<DropdownMenuItem onClick={() => void onSave()}>Salva override</DropdownMenuItem>
					<DropdownMenuItem onClick={() => void runJob("build_edit", { reset: "1" }, "Rigenerato", true)}>
						Rigenera (reset)
					</DropdownMenuItem>
					<DropdownMenuSeparator />
					<DropdownMenuSub>
						<DropdownMenuSubTrigger>Ritmo</DropdownMenuSubTrigger>
						<DropdownMenuSubContent>
							<DropdownMenuRadioGroup value={preset} onValueChange={choosePreset}>
								<DropdownMenuRadioItem value="platform_default">Default piattaforma</DropdownMenuRadioItem>
								<DropdownMenuRadioItem value="calm">Calmo</DropdownMenuRadioItem>
								<DropdownMenuRadioItem value="balanced">Bilanciato</DropdownMenuRadioItem>
								<DropdownMenuRadioItem value="punchy">Incalzante</DropdownMenuRadioItem>
							</DropdownMenuRadioGroup>
						</DropdownMenuSubContent>
					</DropdownMenuSub>
					<DropdownMenuSub>
						<DropdownMenuSubTrigger>Strategia</DropdownMenuSubTrigger>
						<DropdownMenuSubContent>
							<DropdownMenuRadioGroup value={strategy} onValueChange={chooseStrategy}>
								<DropdownMenuRadioItem value="score">Score (qualità)</DropdownMenuRadioItem>
								<DropdownMenuRadioItem value="speaker_follow">Segui chi parla</DropdownMenuRadioItem>
							</DropdownMenuRadioGroup>
						</DropdownMenuSubContent>
					</DropdownMenuSub>
					{strategy === "speaker_follow" && (
						<DropdownMenuSub>
							<DropdownMenuSubTrigger>Layout camere</DropdownMenuSubTrigger>
							<DropdownMenuSubContent>
								<DropdownMenuRadioGroup value={layout} onValueChange={chooseLayout}>
									<DropdownMenuRadioItem value="auto">Auto</DropdownMenuRadioItem>
									<DropdownMenuRadioItem value="two_close">2 close (A/B)</DropdownMenuRadioItem>
									<DropdownMenuRadioItem value="two_close_plus_wide">2 close + wide</DropdownMenuRadioItem>
								</DropdownMenuRadioGroup>
							</DropdownMenuSubContent>
						</DropdownMenuSub>
					)}
					<DropdownMenuSub>
						<DropdownMenuSubTrigger>Durata ({platform})</DropdownMenuSubTrigger>
						<DropdownMenuSubContent>
							<DropdownMenuRadioGroup value={duration} onValueChange={chooseDuration}>
								<DropdownMenuRadioItem value="full">Intera</DropdownMenuRadioItem>
								<DropdownMenuRadioItem value="30">Teaser 30s</DropdownMenuRadioItem>
								<DropdownMenuRadioItem value="60">Teaser 60s</DropdownMenuRadioItem>
								<DropdownMenuRadioItem value="90">Teaser 90s</DropdownMenuRadioItem>
							</DropdownMenuRadioGroup>
						</DropdownMenuSubContent>
					</DropdownMenuSub>
					<DropdownMenuLabel className="text-[0.65rem] font-normal text-muted-foreground">
						Ritmo/durata si applicano al prossimo «Analizza e monta»
					</DropdownMenuLabel>
				</DropdownMenuContent>
			</DropdownMenu>

			{/* Audio & Sottotitoli */}
			<DropdownMenu>
				<DropdownMenuTrigger asChild>
					<Button type="button" size="sm" variant="ghost" disabled={disabled}>
						Audio & Sottotitoli ▾
					</Button>
				</DropdownMenuTrigger>
				<DropdownMenuContent className="w-56">
					<DropdownMenuSub>
						<DropdownMenuSubTrigger>Audio</DropdownMenuSubTrigger>
						<DropdownMenuSubContent>
							<DropdownMenuRadioGroup value={audioMode} onValueChange={chooseAudio}>
								<DropdownMenuRadioItem value="ref">Cam riferimento</DropdownMenuRadioItem>
								<DropdownMenuRadioItem value="best_mic">Mic migliore</DropdownMenuRadioItem>
								<DropdownMenuRadioItem value="follow_video">Segue il video</DropdownMenuRadioItem>
							</DropdownMenuRadioGroup>
						</DropdownMenuSubContent>
					</DropdownMenuSub>
					<DropdownMenuSub>
						<DropdownMenuSubTrigger>Lingua sottotitoli</DropdownMenuSubTrigger>
						<DropdownMenuSubContent>
							<DropdownMenuRadioGroup value={subLang} onValueChange={chooseSubLang}>
								<DropdownMenuRadioItem value="source">Come parlato</DropdownMenuRadioItem>
								<DropdownMenuRadioItem value="it">Italiano</DropdownMenuRadioItem>
								<DropdownMenuRadioItem value="en">English</DropdownMenuRadioItem>
								<DropdownMenuRadioItem value="es">Español</DropdownMenuRadioItem>
								<DropdownMenuRadioItem value="fr">Français</DropdownMenuRadioItem>
								<DropdownMenuRadioItem value="de">Deutsch</DropdownMenuRadioItem>
							</DropdownMenuRadioGroup>
						</DropdownMenuSubContent>
					</DropdownMenuSub>
					<DropdownMenuSub>
						<DropdownMenuSubTrigger>Sottotitoli</DropdownMenuSubTrigger>
						<DropdownMenuSubContent>
							<DropdownMenuRadioGroup value={subMode} onValueChange={chooseSubMode}>
								<DropdownMenuRadioItem value="off">Nessuno</DropdownMenuRadioItem>
								<DropdownMenuRadioItem value="sidecar">.srt a parte</DropdownMenuRadioItem>
								<DropdownMenuRadioItem value="burn">Stampati nel video</DropdownMenuRadioItem>
							</DropdownMenuRadioGroup>
						</DropdownMenuSubContent>
					</DropdownMenuSub>
					<DropdownMenuSeparator />
					<DropdownMenuItem
						onClick={() =>
							void runJob(
								"subtitles",
								subLang === "source" ? {} : { subtitle_language: subLang },
								"Sottotitoli pronti",
							)
						}
					>
						Genera/Traduci sottotitoli
					</DropdownMenuItem>
					<DropdownMenuItem onClick={() => void runJob("caption", {}, "Caption pronte")}>
						Caption AI
					</DropdownMenuItem>
				</DropdownMenuContent>
			</DropdownMenu>

			<Button type="button" size="sm" variant="default" disabled={disabled} onClick={() => void onExport()}>
				{busy ? "…" : "Esporta"}
			</Button>
		</div>
	);
}

"use client";

/**
 * Azioni primarie Shotloom dentro la shell OpenCut.
 */

import { Button } from "@/components/ui/button";
import {
	Select,
	SelectContent,
	SelectItem,
	SelectTrigger,
	SelectValue,
} from "@/components/ui/select";
import { useState } from "react";
import {
	createShotloomApi,
	getShotloomPlatform,
	getShotloomToken,
	loadShotloomTimelineIntoEditor,
	runAnalizzaEMonta,
	saveEditorTimelineToShotloom,
	setShotloomPlatform,
	SHOTLOOM_PLATFORMS,
	waitJobWs,
	type ShotloomPlatform,
} from "@/shotloom/bridge";
import { useEditor } from "@/editor/use-editor";
import { toast } from "sonner";

export function ShotloomPrimaryBar({ projectId }: { projectId: string | null }) {
	const editor = useEditor();
	const opencutProject = useEditor((e) => e.project.getActiveOrNull());
	const [busy, setBusy] = useState(false);
	const [platform, setPlatform] = useState<ShotloomPlatform>(getShotloomPlatform);

	const onPlatform = (p: ShotloomPlatform) => {
		setPlatform(p);
		setShotloomPlatform(p);
	};

	const onAnalizza = async () => {
		if (!projectId) {
			toast.error("Collega un progetto Shotloom (launch da home)");
			return;
		}
		if (!getShotloomToken()) {
			toast.error("Manca SHOTLOOM_TOKEN / session token");
			return;
		}
		setBusy(true);
		try {
			const api = createShotloomApi();
			await runAnalizzaEMonta(api, projectId, getShotloomToken());
			toast.success("Analizza e monta completato");
			if (opencutProject) {
				const r = await loadShotloomTimelineIntoEditor({
					editor,
					opencutProjectId: opencutProject.metadata.id,
				});
				if (r.ok) toast.message(r.message);
				else toast.warning(r.message);
			}
		} catch (e) {
			toast.error(e instanceof Error ? e.message : String(e));
		} finally {
			setBusy(false);
		}
	};

	const onLoad = async () => {
		if (!opencutProject) {
			toast.error("Apri un progetto OpenCut");
			return;
		}
		setBusy(true);
		try {
			const r = await loadShotloomTimelineIntoEditor({
				editor,
				opencutProjectId: opencutProject.metadata.id,
			});
			if (r.ok) toast.success(r.message);
			else toast.error(r.message);
		} catch (e) {
			toast.error(e instanceof Error ? e.message : String(e));
		} finally {
			setBusy(false);
		}
	};

	const onSave = async () => {
		setBusy(true);
		try {
			const r = await saveEditorTimelineToShotloom({ editor });
			if (r.ok) toast.success(r.message);
			else toast.error(r.message);
		} catch (e) {
			toast.error(e instanceof Error ? e.message : String(e));
		} finally {
			setBusy(false);
		}
	};

	const onExport = async () => {
		if (!projectId) {
			toast.error("Nessun progetto Shotloom");
			return;
		}
		setBusy(true);
		try {
			await saveEditorTimelineToShotloom({ editor });
			const api = createShotloomApi();
			const job = await api.export(projectId, platform);
			await waitJobWs(job.id, getShotloomToken());
			const blob = await api.fetchArtifactBlob(
				projectId,
				`exports/${platform}.mp4`,
			);
			const a = document.createElement("a");
			a.href = URL.createObjectURL(blob);
			a.download = `${platform}.mp4`;
			a.click();
			URL.revokeObjectURL(a.href);
			toast.success(`Export ${platform} pronto`);
		} catch (e) {
			toast.error(e instanceof Error ? e.message : String(e));
		} finally {
			setBusy(false);
		}
	};

	return (
		<div className="flex items-center gap-2 border-r pr-2 mr-1">
			<span className="text-xs font-semibold tracking-wide text-muted-foreground">
				Shotloom
			</span>
			<Select
				value={platform}
				onValueChange={(v) => onPlatform(v as ShotloomPlatform)}
			>
				<SelectTrigger className="h-8 w-[7.5rem] text-xs">
					<SelectValue />
				</SelectTrigger>
				<SelectContent>
					{SHOTLOOM_PLATFORMS.map((p) => (
						<SelectItem key={p.id} value={p.id}>
							{p.label}
						</SelectItem>
					))}
				</SelectContent>
			</Select>
			<Button
				type="button"
				size="sm"
				variant="default"
				disabled={busy || !projectId}
				onClick={() => void onAnalizza()}
				title="Pipeline: sync → ASR → scores → rough cut"
			>
				{busy ? "…" : "Analizza"}
			</Button>
			<Button
				type="button"
				size="sm"
				variant="secondary"
				disabled={busy || !projectId}
				onClick={() => void onLoad()}
				title="Carica timeline Shotloom in OpenCut"
			>
				Carica
			</Button>
			<Button
				type="button"
				size="sm"
				variant="secondary"
				disabled={busy || !projectId}
				onClick={() => void onSave()}
				title="Salva override timeline su Shotloom"
			>
				Salva
			</Button>
			<Button
				type="button"
				size="sm"
				variant="secondary"
				disabled={busy || !projectId}
				onClick={() => void onExport()}
				title="Export server Shotloom"
			>
				Esporta
			</Button>
		</div>
	);
}

"use client";

import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import {
	createShotloomApi,
	getShotloomProjectId,
	getShotloomToken,
} from "@/shotloom/bridge";
import { toast } from "sonner";

/** Settings Shotloom (pipeline) sotto il pannello OpenCut. */
export function ShotloomSettingsPanel() {
	const projectId = getShotloomProjectId();
	const [language, setLanguage] = useState("it");
	const [busy, setBusy] = useState(false);

	if (!projectId) {
		return (
			<div className="border-t p-3 text-xs text-muted-foreground">
				Shotloom: apri un progetto dalla home Vite per collegare settings
				server.
			</div>
		);
	}

	const save = async () => {
		if (!getShotloomToken()) {
			toast.error("Manca token Shotloom");
			return;
		}
		setBusy(true);
		try {
			const api = createShotloomApi();
			await api.patchSettings(projectId, { language });
			toast.success("Settings Shotloom salvate");
		} catch (e) {
			toast.error(e instanceof Error ? e.message : String(e));
		} finally {
			setBusy(false);
		}
	};

	return (
		<div className="border-t p-3 space-y-2">
			<p className="text-xs font-semibold">Shotloom pipeline</p>
			<label className="flex flex-col gap-1 text-xs">
				Lingua ASR
				<select
					className="border rounded px-2 py-1 bg-background"
					value={language}
					onChange={(e) => setLanguage(e.target.value)}
				>
					<option value="it">Italiano</option>
					<option value="en">English</option>
					<option value="es">Español</option>
					<option value="fr">Français</option>
					<option value="de">Deutsch</option>
				</select>
			</label>
			<Button size="sm" disabled={busy} onClick={() => void save()}>
				Salva settings server
			</Button>
		</div>
	);
}

/** Captions Shotloom — avvia job subtitles/caption. */
export function ShotloomCaptionsPanel() {
	const projectId = getShotloomProjectId();
	const [busy, setBusy] = useState(false);
	const [mode, setMode] = useState("burn");

	useEffect(() => {
		/* hydrate noop — token already in storage */
	}, []);

	if (!projectId) {
		return (
			<div className="border-t p-3 text-xs text-muted-foreground">
				Shotloom: collega un progetto per burn/sidecar captions server.
			</div>
		);
	}

	const run = async (type: "subtitles" | "caption") => {
		if (!getShotloomToken()) {
			toast.error("Manca token Shotloom");
			return;
		}
		setBusy(true);
		try {
			const api = createShotloomApi();
			const { waitJobWs } = await import("@shotloom/bridge");
			const job = await api.startJob(projectId, type, {
				subtitles_mode: mode,
			});
			await waitJobWs(job.id, getShotloomToken());
			toast.success(`${type} completato`);
		} catch (e) {
			toast.error(e instanceof Error ? e.message : String(e));
		} finally {
			setBusy(false);
		}
	};

	return (
		<div className="border-t p-3 space-y-2">
			<p className="text-xs font-semibold">Shotloom captions</p>
			<label className="flex flex-col gap-1 text-xs">
				Mode
				<select
					className="border rounded px-2 py-1 bg-background"
					value={mode}
					onChange={(e) => setMode(e.target.value)}
				>
					<option value="burn">Burn-in</option>
					<option value="sidecar">Sidecar SRT</option>
					<option value="off">Off</option>
				</select>
			</label>
			<div className="flex gap-2">
				<Button
					size="sm"
					variant="secondary"
					disabled={busy}
					onClick={() => void run("subtitles")}
				>
					Subtitles
				</Button>
				<Button
					size="sm"
					variant="secondary"
					disabled={busy}
					onClick={() => void run("caption")}
				>
					Caption AI
				</Button>
			</div>
		</div>
	);
}

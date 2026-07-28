"use client";

/**
 * Entry da apps/web: salva token/project/platform e apre un progetto OpenCut.
 */

import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { EditorCore } from "@/core";
import {
	setShotloomPlatform,
	setShotloomProjectId,
	setShotloomToken,
	type ShotloomPlatform,
} from "@/shotloom/bridge";

export default function ShotloomLaunchInner() {
	const router = useRouter();
	const params = useSearchParams();
	const [error, setError] = useState<string | null>(null);

	useEffect(() => {
		let cancelled = false;
		(async () => {
			try {
				const projectId =
					params.get("shotloom_project_id") || params.get("project");
				const token = params.get("token");
				const platform = (params.get("platform") ||
					"youtube") as ShotloomPlatform;
				const name =
					params.get("name") || `Shotloom ${projectId?.slice(0, 8) ?? ""}`;

				if (!projectId) {
					setError("Manca shotloom_project_id");
					return;
				}
				if (token) setShotloomToken(token);
				setShotloomProjectId(projectId);
				setShotloomPlatform(
					["youtube", "tiktok", "instagram", "facebook"].includes(platform)
						? platform
						: "youtube",
				);

				const editor = EditorCore.getInstance();
				const newId = await editor.project.createNewProject({ name });
				if (cancelled) return;
				router.replace(`/editor/${newId}`);
			} catch (e) {
				if (!cancelled) {
					setError(e instanceof Error ? e.message : String(e));
				}
			}
		})();
		return () => {
			cancelled = true;
		};
	}, [params, router]);

	if (error) {
		return (
			<div className="flex h-screen items-center justify-center p-6">
				<p className="text-destructive">{error}</p>
			</div>
		);
	}

	return (
		<div className="flex h-screen items-center justify-center text-muted-foreground">
			Collegamento Shotloom → OpenCut…
		</div>
	);
}

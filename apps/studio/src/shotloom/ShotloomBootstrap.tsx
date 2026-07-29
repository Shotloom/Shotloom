"use client";

/**
 * Dopo il load del progetto OpenCut, se c'è un link Shotloom carica la timeline.
 */

import { useEffect, useRef } from "react";
import { useEditor } from "@/editor/use-editor";
import {
	getShotloomProjectId,
	getShotloomToken,
	loadShotloomPlatformsIntoEditor,
} from "@/shotloom/bridge";
import { toast } from "sonner";

export function ShotloomBootstrap() {
	const editor = useEditor();
	const opencutProject = useEditor((e) => e.project.getActiveOrNull());
	const ran = useRef(false);

	useEffect(() => {
		if (ran.current || !opencutProject) return;
		const shotloomId = getShotloomProjectId();
		if (!shotloomId || !getShotloomToken()) return;
		ran.current = true;

		void (async () => {
			// crea TUTTE le piattaforme come scene al launch (non una sola): così lo
			// switch piattaforma mostra il montaggio giusto, non solo il cambio aspect
			const r = await loadShotloomPlatformsIntoEditor({
				editor,
				opencutProjectId: opencutProject.metadata.id,
			});
			if (r.ok) toast.success(r.message);
			else toast.message(`Shotloom: ${r.message}`);
		})();
	}, [editor, opencutProject]);

	return null;
}

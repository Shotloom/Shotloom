"use client";

import "@/wasm-polyfill"; // prima di EditorCore (carica opencut-wasm)
import { Suspense } from "react";
import ShotloomLaunchInner from "./launch-client";

export default function ShotloomLaunchPage() {
	return (
		<Suspense
			fallback={
				<div className="flex h-screen items-center justify-center text-muted-foreground">
					Collegamento Shotloom → OpenCut…
				</div>
			}
		>
			<ShotloomLaunchInner />
		</Suspense>
	);
}

// Polyfill di WebAssembly.instantiateStreaming.
//
// Il runtime turbopack carica opencut-wasm via `WebAssembly.instantiateStreaming`,
// che Bun su Linux (immagine oven/bun del container) non implementa → in prerender
// SSR e a runtime le pagine dell'editor falliscono con
// "WebAssembly.instantiateStreaming is not a function". Il bun locale (dev) ce l'ha,
// per questo il build passava solo lì. Fallback standard: leggi i byte e usa
// WebAssembly.instantiate. Importato per primo nel root layout così gira prima che
// qualunque pagina istanzi il wasm.
if (typeof WebAssembly !== "undefined" && !WebAssembly.instantiateStreaming) {
	WebAssembly.instantiateStreaming = async (
		source: Response | PromiseLike<Response>,
		importObject?: WebAssembly.Imports,
	): Promise<WebAssembly.WebAssemblyInstantiatedSource> => {
		const response = await source;
		const bytes = await response.arrayBuffer();
		return WebAssembly.instantiate(bytes, importObject);
	};
}

export {};

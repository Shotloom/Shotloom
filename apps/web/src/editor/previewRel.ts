/**
 * Risolve quale artifact caricare in preview (#34 / #37).
 * Pure function — testabile senza browser.
 */
export function resolvePreviewRel(args: {
  previewMode: "source" | "program";
  platform: string;
  platformExported: boolean;
  roughCamId: string | null;
  sourceCamId: string | null;
}): string | null {
  const { previewMode, platform, platformExported, roughCamId, sourceCamId } = args;
  if (previewMode === "program" && platformExported) {
    return `exports/${platform}.mp4`;
  }
  if (previewMode === "program" && roughCamId) {
    return `proxy/${roughCamId}.mp4`;
  }
  return sourceCamId ? `proxy/${sourceCamId}.mp4` : null;
}

/** True solo se possiamo fetchare l'export della piattaforma attiva (#37). */
export function canFetchPlatformExport(platformExported: boolean): boolean {
  return platformExported;
}

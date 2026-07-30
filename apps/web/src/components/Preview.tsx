import type { CSSProperties, RefObject } from "react";
import { STICKER_CATALOG, type StickerId } from "../editor/refineCatalog";
import { maskToClipPath } from "../editor/maskPreview";

export function Preview({
  url,
  vertical,
  platform,
  hasCameras,
  mode,
  programAvailable,
  programReady = false,
  programKind = "none",
  roughCamId = null,
  cssFilter = "none",
  stickers = [],
  titleText = "",
  maskId = "none",
  playbackRate = 1,
  muted = false,
  opacity = 1,
  blendMode = "normal",
  onMode,
  videoRef,
  onTime,
}: {
  url: string | null;
  vertical: boolean;
  platform: string;
  hasCameras: boolean;
  mode: "source" | "program";
  programAvailable: boolean;
  programReady?: boolean;
  programKind?: "export" | "rough" | "none";
  roughCamId?: string | null;
  cssFilter?: string;
  stickers?: StickerId[];
  titleText?: string;
  maskId?: string;
  playbackRate?: number;
  muted?: boolean;
  opacity?: number;
  blendMode?: string;
  onMode: (m: "source" | "program") => void;
  videoRef?: RefObject<HTMLVideoElement>;
  onTime?: (ms: number) => void;
}) {
  const wantProgram = mode === "program" && programAvailable;
  const showingProgram = wantProgram && programReady && !!url;
  const platformLabel =
    platform === "tiktok"
      ? "TikTok"
      : platform === "instagram"
        ? "Instagram"
        : platform === "facebook"
          ? "Facebook"
          : platform === "youtube"
            ? "YouTube"
            : platform;

  const stickerGlyphs = stickers
    .map((id) => STICKER_CATALOG.find((s) => s.id === id)?.glyph)
    .filter(Boolean);

  function goFullscreen() {
    const el = videoRef?.current?.closest(".preview-matte") as HTMLElement | null;
    if (!el) return;
    if (document.fullscreenElement) void document.exitFullscreen();
    else void el.requestFullscreen();
  }

  function saveSnapshot() {
    const v = videoRef?.current;
    if (!v || !v.videoWidth) return;
    const canvas = document.createElement("canvas");
    canvas.width = v.videoWidth;
    canvas.height = v.videoHeight;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.filter = cssFilter === "none" ? "none" : cssFilter;
    ctx.drawImage(v, 0, 0);
    canvas.toBlob((blob) => {
      if (!blob) return;
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `shotloom-snapshot-${platform}.png`;
      a.click();
      URL.revokeObjectURL(a.href);
    }, "image/png");
  }

  return (
    <div className="preview-wrap">
      {programAvailable && (
        <div className="preview-toggle" role="tablist" aria-label="cosa mostrare">
          <button
            className={mode === "source" ? "active" : ""}
            aria-selected={mode === "source"}
            onClick={() => onMode("source")}
          >
            Sorgente
          </button>
          <button
            className={mode === "program" ? "active" : ""}
            aria-selected={mode === "program"}
            onClick={() => onMode("program")}
          >
            Montaggio
          </button>
        </div>
      )}
      <div className="preview-actions">
        <button type="button" className="ghost" onClick={goFullscreen} title="Fullscreen">
          Fullscreen
        </button>
        <button
          type="button"
          className="ghost"
          onClick={saveSnapshot}
          disabled={!(showingProgram || (mode === "source" && url))}
          title="Save snapshot"
        >
          Snapshot
        </button>
      </div>
      <div className="preview-matte">
        <div className={`screen ${vertical && wantProgram ? "v916" : "v169"}`}>
          {showingProgram || (mode === "source" && url) ? (
            <>
              <video
                key={url ?? "empty"}
                ref={videoRef}
                controls
                muted={muted}
                src={url ?? undefined}
                style={{
                  filter: cssFilter,
                  clipPath: maskToClipPath(maskId),
                  opacity,
                  mixBlendMode: blendMode as CSSProperties["mixBlendMode"],
                }}
                onLoadedMetadata={(e) => {
                  e.currentTarget.playbackRate = playbackRate;
                }}
                onRateChange={(e) => {
                  if (Math.abs(e.currentTarget.playbackRate - playbackRate) > 0.01) {
                    e.currentTarget.playbackRate = playbackRate;
                  }
                }}
                onTimeUpdate={(e) => {
                  if (Math.abs(e.currentTarget.playbackRate - playbackRate) > 0.01) {
                    e.currentTarget.playbackRate = playbackRate;
                  }
                  onTime?.(e.currentTarget.currentTime * 1000);
                }}
              />
              {stickerGlyphs.length > 0 && (
                <div className="preview-stickers" aria-hidden>
                  {stickerGlyphs.map((g, i) => (
                    <span key={`${g}-${i}`}>{g}</span>
                  ))}
                </div>
              )}
              {titleText.trim() && (
                <div className="preview-title-overlay" aria-hidden>
                  {titleText.trim()}
                </div>
              )}
            </>
          ) : (
            <div className="empty">
              {hasCameras ? (
                wantProgram && !programReady ? (
                  <>
                    <p className="empty-title">Montaggio {platformLabel}</p>
                    <p className="hint">
                      Timeline in preparazione, oppure premi Esporta per l&apos;MP4 finale.
                    </p>
                  </>
                ) : (
                  <p>Proxy in preparazione o mancante…</p>
                )
              ) : (
                <>
                  <p className="empty-title">Niente da mostrare (ancora)</p>
                  <p className="hint">Importa le clip a sinistra per vedere l&apos;anteprima.</p>
                </>
              )}
            </div>
          )}
        </div>
      </div>
      <div className="preview-caption">
        {showingProgram && programKind === "export" ? (
          <>
            <b>Montaggio · {platformLabel}</b> · export con i tagli · {vertical ? "9:16" : "16:9"}
          </>
        ) : showingProgram && programKind === "rough" ? (
          <>
            <b>Rough cut · {platformLabel}</b>
            {roughCamId ? (
              <>
                {" "}
                · on-air <b>{roughCamId}</b> (proxy) — clicca le clip in timeline per i cambi camera
              </>
            ) : (
              <> · anteprima proxy multicam</>
            )}
          </>
        ) : wantProgram && !programReady ? (
          <>
            <b>Montaggio · {platformLabel}</b> — timeline pronta · premi <b>Esporta</b> per l&apos;MP4
          </>
        ) : (
          <>
            anteprima <b>sorgente</b> (proxy cam)
            {programAvailable ? " — premi «Montaggio» per il rough cut" : ""}
          </>
        )}
      </div>
    </div>
  );
}

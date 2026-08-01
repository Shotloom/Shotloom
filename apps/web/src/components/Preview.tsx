import { type CSSProperties, type RefObject, useEffect, useRef, useState } from "react";
import { STICKER_CATALOG, type StickerId } from "../editor/refineCatalog";
import { maskToClipPath } from "../editor/maskPreview";

const SUB_SIZE_FACTOR: Record<string, number> = { s: 0.82, m: 1, l: 1.25 };

function hexToRgba(hex: string, alpha: number): string {
  const h = (hex || "").replace("#", "");
  if (h.length !== 6) return `rgba(0,0,0,${alpha})`;
  const n = parseInt(h, 16);
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${alpha})`;
}

/** Contorno colorato attorno al testo (box="outline") per contrasto, come libass BorderStyle=1. */
function outlineShadow(col: string): string {
  return [
    `-0.03em -0.03em 0 ${col}`,
    `0.03em -0.03em 0 ${col}`,
    `-0.03em 0.03em 0 ${col}`,
    `0.03em 0.03em 0 ${col}`,
    `0 0 0.05em ${col}`,
  ].join(",");
}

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
  crop = null,
  subtitleText = "",
  subStyle = {},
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
  crop?: { x: number; y: number; w: number; h: number } | null;
  subtitleText?: string;
  subStyle?: {
    font?: string;
    size?: string;
    text_color?: string;
    box?: string;
    box_color?: string;
    position?: string;
  };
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

  // altezza reale del frame 9:16/16:9 (px), per dimensionare il sottotitolo in proporzione
  // al monitor (il frame è auto-sized da aspect-ratio, quindi lo misuriamo). ResizeObserver
  // per seguire il drag della maniglia timeline / il resize finestra.
  const screenRef = useRef<HTMLDivElement>(null);
  const [screenH, setScreenH] = useState(0);
  useEffect(() => {
    const el = screenRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setScreenH(el.clientHeight));
    ro.observe(el);
    setScreenH(el.clientHeight);
    return () => ro.disconnect();
  }, []);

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

  // WYSIWYG (#45): il rough cut è un proxy 16:9; per il 9:16 replichiamo qui lo STESSO
  // crop-on-face che l'export applica via ffmpeg (meta.crop del clip). object-fit:cover
  // riempie il frame 9:16 (stesso rect: cover scala per riempire, la larghezza visibile è
  // crop.w) e object-position pan sul volto → anteprima == export. Il video resta IN FLUSSO
  // (niente position:absolute: collasserebbe lo .screen auto-size a 0). L'export MP4 è già
  // croppato (programKind === "export") → nessun override, object-fit:contain di default.
  const cropStyle: CSSProperties | undefined =
    crop && crop.w > 0 && crop.h > 0 && vertical && showingProgram && programKind === "rough"
      ? {
          objectFit: "cover",
          objectPosition: `${crop.w < 0.999 ? (crop.x / (1 - crop.w)) * 100 : 50}% ${
            crop.h < 0.999 ? (crop.y / (1 - crop.h)) * 100 : 50
          }%`,
        }
      : undefined;

  // stile del sottotitolo nel preview = stessa scelta utente che l'export brucia via libass
  // (#3/#45): font, dimensione, colore testo, box/contorno/niente, posizione. La dimensione
  // usa unità container (cqh) così scala col monitor. showSub solo su rough cut con testo.
  const showSub = !!subtitleText.trim() && showingProgram && programKind === "rough";
  const subBox = subStyle.box ?? "box";
  const subCol = subStyle.box_color ?? "#000000";
  const subSizeF = SUB_SIZE_FACTOR[subStyle.size ?? "m"] ?? 1;
  const subPos = subStyle.position ?? "bottom";
  // dimensione ≈ frazione dell'altezza del frame × fattore utente (s/m/l), come il burn
  const subFontPx = Math.max(11, screenH * (vertical ? 0.044 : 0.06) * subSizeF);
  const cueStyle: CSSProperties = {
    fontFamily: subStyle.font || "Arial",
    color: subStyle.text_color || "#ffffff",
    fontSize: `${subFontPx}px`,
    ...(subBox === "box"
      ? { background: hexToRgba(subCol, 0.6), padding: "0.12em 0.5em", borderRadius: "5px" }
      : subBox === "outline"
        ? { textShadow: outlineShadow(subCol) }
        : { textShadow: "0 1px 4px rgba(0,0,0,0.85)" }),
  };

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
        <div ref={screenRef} className={`screen ${vertical && wantProgram ? "v916" : "v169"}`}>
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
                  ...cropStyle,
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
              {showSub && (
                <div className={`sub-overlay sub-${subPos}`} aria-hidden>
                  <span className="sub-cue" style={cueStyle}>
                    {subtitleText.trim()}
                  </span>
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

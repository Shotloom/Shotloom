import type { RefObject } from "react";

export function Preview({
  url,
  vertical,
  platform,
  hasCameras,
  mode,
  programAvailable,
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
  onMode: (m: "source" | "program") => void;
  videoRef?: RefObject<HTMLVideoElement>;
  onTime?: (ms: number) => void;
}) {
  const showingProgram = mode === "program" && programAvailable;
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
      <div className="preview-matte">
        <div className={`screen ${vertical && showingProgram ? "v916" : "v169"}`}>
          {url ? (
            <video
              key={url}
              ref={videoRef}
              controls
              src={url}
              onTimeUpdate={(e) => onTime?.(e.currentTarget.currentTime * 1000)}
            />
          ) : (
            <div className="empty">
              {hasCameras ? (
                <p>
                  {showingProgram ? "Export in preparazione…" : "Proxy in preparazione o mancante…"}
                </p>
              ) : (
                <>
                  <p className="empty-title">Niente da mostrare (ancora)</p>
                  <p className="hint">Importa le clip a sinistra per vedere l'anteprima.</p>
                </>
              )}
            </div>
          )}
        </div>
      </div>
      <div className="preview-caption">
        {showingProgram ? (
          <>
            <b>Montaggio</b> · export {platform} con i tagli · {vertical ? "9:16" : "16:9"}
          </>
        ) : (
          <>
            anteprima <b>sorgente</b> (proxy cam){programAvailable ? " — premi «Montaggio» per il risultato" : ""}
          </>
        )}
      </div>
    </div>
  );
}

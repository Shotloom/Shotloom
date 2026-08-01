/** Pannello Captions — tool Shotloom primario (non catalogo CapCut). */

export type SubStyle = {
  font?: string;
  size?: string; // s | m | l
  text_color?: string;
  box?: string; // box | outline | none
  box_color?: string;
  position?: string; // bottom | center | top
};

type Props = {
  busy: boolean;
  capsCaption: boolean;
  subLang: string;
  subMode: string;
  subsReady: boolean;
  captionReady: boolean;
  platform: string;
  onSubLang: (v: string) => void;
  onSubMode: (v: string) => void;
  onTranslate: () => void;
  onCaptionAi: () => void;
  onDownloadCaption: () => void;
};

export function CaptionsTool({
  busy,
  capsCaption,
  subLang,
  subMode,
  subsReady,
  captionReady,
  platform,
  onSubLang,
  onSubMode,
  onTranslate,
  onCaptionAi,
  onDownloadCaption,
}: Props) {
  return (
    <div className="tool-panel">
      <header className="tool-panel-head">
        <h2>Sottotitoli</h2>
        <p className="hint">ASR → sottotitoli per piattaforma. Scegli lingua, modalità e stile.</p>
      </header>

      <label className="tool-field">
        Lingua
        <select
          value={subLang}
          onChange={(e) => onSubLang(e.target.value)}
          disabled={busy}
          title="Se diversa dal parlato, i sottotitoli vengono tradotti in locale"
        >
          <option value="source">come parlato</option>
          <option value="it">italiano</option>
          <option value="en">inglese</option>
          <option value="es">spagnolo</option>
          <option value="fr">francese</option>
          <option value="de">tedesco</option>
        </select>
      </label>

      <label className="tool-field">
        Modalità
        <select value={subMode} onChange={(e) => onSubMode(e.target.value)} disabled={busy}>
          <option value="burn">nel video</option>
          <option value="sidecar">.srt a parte</option>
          <option value="off">nessuno</option>
        </select>
      </label>

      {subMode === "burn" && (
        <p className="hint">
          🎨 Font, colore, box e posizione dei sottotitoli → pannello <b>Sottotitoli</b> a destra
          (con anteprima dal vivo).
        </p>
      )}

      {subLang !== "source" && (
        <button
          type="button"
          className="ghost"
          onClick={onTranslate}
          disabled={busy || !capsCaption}
          title={
            !capsCaption
              ? "Traduzione non disponibile: manca llama-cpp / il modello sul server"
              : "Traduce i sottotitoli nella lingua scelta (prima dell'export)"
          }
        >
          {capsCaption ? `Traduci sottotitoli → ${subLang}` : "Traduci (non disponibile)"}
        </button>
      )}
      {subsReady && <p className="hint">Sottotitoli pronti ({subLang})</p>}

      <button
        type="button"
        className="ghost"
        onClick={onCaptionAi}
        disabled={busy || !capsCaption}
        title={!capsCaption ? "Caption non disponibile: manca llama-cpp / modello" : undefined}
      >
        {capsCaption ? "Caption AI (tutte le piattaforme)" : "Caption AI (non disponibile)"}
      </button>
      {captionReady && (
        <button type="button" className="ghost" onClick={onDownloadCaption}>
          Scarica caption {platform}
        </button>
      )}
    </div>
  );
}

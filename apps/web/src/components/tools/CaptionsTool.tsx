/** Pannello Captions — tool Shotloom primario (non catalogo CapCut). */

export type SubStyle = {
  font?: string;
  size?: string; // s | m | l
  text_color?: string;
  box?: string; // box | outline | none
  box_color?: string;
  position?: string; // bottom | center | top
};

const TEXT_COLORS = ["#ffffff", "#ffe14d", "#ff5b45", "#38e1d6"];
const BOX_COLORS = ["#000000", "#1b1f29", "#ff5b45", "#ffffff"];

type Props = {
  busy: boolean;
  capsCaption: boolean;
  subLang: string;
  subMode: string;
  subsReady: boolean;
  captionReady: boolean;
  platform: string;
  subStyle: SubStyle;
  onSubStyle: (patch: SubStyle) => void;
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
  subStyle,
  onSubStyle,
  onSubLang,
  onSubMode,
  onTranslate,
  onCaptionAi,
  onDownloadCaption,
}: Props) {
  const s: Required<SubStyle> = {
    font: subStyle.font ?? "Arial",
    size: subStyle.size ?? "m",
    text_color: subStyle.text_color ?? "#ffffff",
    box: subStyle.box ?? "box",
    box_color: subStyle.box_color ?? "#000000",
    position: subStyle.position ?? "bottom",
  };
  const previewCap: React.CSSProperties = {
    color: s.text_color,
    fontFamily: s.font,
    fontSize: s.size === "s" ? "0.8rem" : s.size === "l" ? "1.2rem" : "1rem",
    fontWeight: 700,
    padding: s.box === "box" ? "4px 10px" : 0,
    borderRadius: 6,
    background: s.box === "box" ? s.box_color : "transparent",
    WebkitTextStroke: s.box === "outline" ? `1px ${s.box_color}` : "0",
  };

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
        <div className="sub-style">
          <div className="sub-style-head">Stile</div>

          <label className="tool-field">
            Font
            <select value={s.font} onChange={(e) => onSubStyle({ font: e.target.value })} disabled={busy}>
              <option value="Arial">Arial</option>
              <option value="Arial Black">Arial Black</option>
              <option value="Verdana">Verdana</option>
              <option value="Georgia">Georgia</option>
              <option value="Impact">Impact</option>
            </select>
          </label>

          <label className="tool-field">
            Dimensione
            <select value={s.size} onChange={(e) => onSubStyle({ size: e.target.value })} disabled={busy}>
              <option value="s">Piccolo</option>
              <option value="m">Medio</option>
              <option value="l">Grande</option>
            </select>
          </label>

          <div className="tool-field">
            Colore testo
            <div className="swatches">
              {TEXT_COLORS.map((c) => (
                <button
                  key={c}
                  type="button"
                  className={`swatch ${s.text_color === c ? "on" : ""}`}
                  style={{ background: c }}
                  onClick={() => onSubStyle({ text_color: c })}
                  aria-label={c}
                />
              ))}
            </div>
          </div>

          <label className="tool-field">
            Sfondo
            <select value={s.box} onChange={(e) => onSubStyle({ box: e.target.value })} disabled={busy}>
              <option value="box">Box pieno</option>
              <option value="outline">Solo contorno</option>
              <option value="none">Niente</option>
            </select>
          </label>

          {s.box !== "none" && (
            <div className="tool-field">
              {s.box === "box" ? "Colore box" : "Colore contorno"}
              <div className="swatches">
                {BOX_COLORS.map((c) => (
                  <button
                    key={c}
                    type="button"
                    className={`swatch ${s.box_color === c ? "on" : ""}`}
                    style={{ background: c }}
                    onClick={() => onSubStyle({ box_color: c })}
                    aria-label={c}
                  />
                ))}
              </div>
            </div>
          )}

          <label className="tool-field">
            Posizione
            <select value={s.position} onChange={(e) => onSubStyle({ position: e.target.value })} disabled={busy}>
              <option value="bottom">Basso</option>
              <option value="center">Centro</option>
              <option value="top">Alto</option>
            </select>
          </label>

          <div className="sub-preview">
            <span style={previewCap}>Ciao, benvenuti al test.</span>
          </div>
          <p className="hint">Lo stile si applica ai sottotitoli bruciati all'export.</p>
        </div>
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

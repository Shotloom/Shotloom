import type { CSSProperties } from "react";
import type { SubStyle } from "./tools/CaptionsTool";

/** Pannello STILE sottotitoli nella colonna destra (direzione Creator): controlli +
 * demo dal vivo che riflette esattamente ciò che l'export brucia (#3/#45). */

const TEXT_COLORS = ["#ffffff", "#ffe14d", "#ff5b45", "#38e1d6"];
const BOX_COLORS = ["#000000", "#1b1f29", "#ff5b45", "#ffffff"];
const FONTS = ["Arial", "Arial Black", "Verdana", "Georgia", "Impact"];

function hexToRgba(hex: string, alpha: number): string {
  const h = (hex || "").replace("#", "");
  if (h.length !== 6) return `rgba(0,0,0,${alpha})`;
  const n = parseInt(h, 16);
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${alpha})`;
}
function outlineShadow(col: string): string {
  return [
    `-0.03em -0.03em 0 ${col}`,
    `0.03em -0.03em 0 ${col}`,
    `-0.03em 0.03em 0 ${col}`,
    `0.03em 0.03em 0 ${col}`,
  ].join(",");
}

function Seg({
  value,
  options,
  onChange,
  busy,
}: {
  value: string;
  options: [string, string][];
  onChange: (v: string) => void;
  busy?: boolean;
}) {
  return (
    <div className="seg2" role="group">
      {options.map(([v, label]) => (
        <button
          key={v}
          type="button"
          className={value === v ? "on" : ""}
          aria-pressed={value === v}
          disabled={busy}
          onClick={() => onChange(v)}
        >
          {label}
        </button>
      ))}
    </div>
  );
}

export function SubtitleStylePanel({
  subStyle,
  onSubStyle,
  busy,
  subMode,
}: {
  subStyle: SubStyle;
  onSubStyle: (patch: SubStyle) => void;
  busy?: boolean;
  subMode: string;
}) {
  const s: Required<SubStyle> = {
    font: subStyle.font ?? "Arial",
    size: subStyle.size ?? "m",
    text_color: subStyle.text_color ?? "#ffffff",
    box: subStyle.box ?? "box",
    box_color: subStyle.box_color ?? "#000000",
    position: subStyle.position ?? "bottom",
  };

  const cue: CSSProperties = {
    fontFamily: s.font,
    color: s.text_color,
    fontWeight: 700,
    fontSize: s.size === "s" ? "0.8rem" : s.size === "l" ? "1.2rem" : "0.98rem",
    ...(s.box === "box"
      ? { background: hexToRgba(s.box_color, 0.6), padding: "3px 9px", borderRadius: "5px" }
      : s.box === "outline"
        ? { textShadow: outlineShadow(s.box_color) }
        : { textShadow: "0 1px 4px rgba(0,0,0,0.85)" }),
  };

  return (
    <section className="substyle-panel">
      <div className="substyle-head">
        <span>Sottotitoli</span>
        <span className="substyle-sub">stile · bruciato = anteprima</span>
      </div>

      {subMode !== "burn" ? (
        <p className="hint">
          Imposta la modalità su <b>«nel video»</b> (tab Sottotitoli) per personalizzare lo stile.
        </p>
      ) : (
        <>
          <div className={`substyle-demo pos-${s.position}`} aria-hidden>
            <span style={cue}>Ciao, benvenuti al test.</span>
          </div>

          <div className="tool-field">
            Font
            <select value={s.font} onChange={(e) => onSubStyle({ font: e.target.value })} disabled={busy}>
              {FONTS.map((f) => (
                <option key={f} value={f} style={{ fontFamily: f }}>
                  {f}
                </option>
              ))}
            </select>
          </div>

          <div className="tool-field">
            Dimensione
            <Seg
              value={s.size}
              busy={busy}
              onChange={(v) => onSubStyle({ size: v })}
              options={[
                ["s", "Piccolo"],
                ["m", "Medio"],
                ["l", "Grande"],
              ]}
            />
          </div>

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
                  aria-label={`testo ${c}`}
                />
              ))}
            </div>
          </div>

          <div className="tool-field">
            Sfondo
            <Seg
              value={s.box}
              busy={busy}
              onChange={(v) => onSubStyle({ box: v })}
              options={[
                ["box", "Box"],
                ["outline", "Contorno"],
                ["none", "Niente"],
              ]}
            />
          </div>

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
                    aria-label={`sfondo ${c}`}
                  />
                ))}
              </div>
            </div>
          )}

          <div className="tool-field">
            Posizione
            <Seg
              value={s.position}
              busy={busy}
              onChange={(v) => onSubStyle({ position: v })}
              options={[
                ["top", "Alto"],
                ["center", "Centro"],
                ["bottom", "Basso"],
              ]}
            />
          </div>
        </>
      )}
    </section>
  );
}

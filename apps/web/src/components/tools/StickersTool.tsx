import {
  STICKER_CATALOG,
  type RefineState,
  type StickerId,
  toggleSticker,
} from "../../editor/refineCatalog";

export function StickersTool({
  refine,
  onChange,
}: {
  refine: RefineState;
  onChange: (next: RefineState) => void;
}) {
  return (
    <div className="tool-panel">
      <header className="tool-panel-head">
        <h2>Stickers</h2>
        <p className="hint">Flags / shapes / emoji (OpenCut stickers). Overlay preview; export in porting.</p>
      </header>
      <div className="asset-grid">
        {STICKER_CATALOG.map((s) => {
          const on = refine.stickers.includes(s.id);
          return (
            <button
              key={s.id}
              type="button"
              className={`asset-card sticker ${on ? "on" : ""}`}
              onClick={() => onChange(toggleSticker(refine, s.id as StickerId))}
              title={s.label}
            >
              <span className="sticker-glyph">{s.glyph}</span>
              <span>{s.label}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

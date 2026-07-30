import type { RefineState } from "../../editor/refineCatalog";

/** Text stile OpenCut — Default text va in overlay preview. */

export function TextTool({
  refine,
  onChange,
  onGoCaptions,
}: {
  refine: RefineState;
  onChange: (next: RefineState) => void;
  onGoCaptions: () => void;
}) {
  return (
    <div className="tool-panel">
      <header className="tool-panel-head">
        <h2>Text</h2>
        <p className="hint">
          OpenCut: Default text sulla timeline. Qui overlay preview + Captions ASR per il prodotto.
        </p>
      </header>
      <button
        type="button"
        className="opencut-asset-card"
        onClick={() =>
          onChange({
            ...refine,
            titleText: refine.titleText?.trim() ? refine.titleText : "Default text",
          })
        }
      >
        <span className="opencut-asset-preview" aria-hidden>
          Aa
        </span>
        <span>Default text</span>
      </button>
      <label className="tool-field">
        Titolo overlay
        <input
          type="text"
          value={refine.titleText}
          placeholder="Default text"
          onChange={(e) => onChange({ ...refine, titleText: e.target.value })}
        />
      </label>
      <button type="button" className="ghost" onClick={() => onChange({ ...refine, titleText: "" })}>
        Rimuovi testo
      </button>
      <button type="button" className="ghost" onClick={onGoCaptions}>
        Vai a Captions (ASR / burn-in)
      </button>
    </div>
  );
}

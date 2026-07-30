import { DEFAULT_ADJUSTMENT, type RefineState } from "../../editor/refineCatalog";

export function AdjustmentTool({
  refine,
  onChange,
}: {
  refine: RefineState;
  onChange: (next: RefineState) => void;
}) {
  const a = refine.adjustment;
  function setField(key: keyof typeof a, value: number) {
    onChange({ ...refine, adjustment: { ...a, [key]: value } });
  }
  return (
    <div className="tool-panel">
      <header className="tool-panel-head">
        <h2>Adjustment</h2>
        <p className="hint">
          OpenCut classic: coming soon. Qui grade preview (CSS) su monitor — export grade in porting.
        </p>
      </header>
      <label className="tool-field">
        Brightness {a.brightness}
        <input
          type="range"
          min={-50}
          max={50}
          value={a.brightness}
          onChange={(e) => setField("brightness", Number(e.target.value))}
        />
      </label>
      <label className="tool-field">
        Contrast {a.contrast}
        <input
          type="range"
          min={-50}
          max={50}
          value={a.contrast}
          onChange={(e) => setField("contrast", Number(e.target.value))}
        />
      </label>
      <label className="tool-field">
        Saturation {a.saturation}
        <input
          type="range"
          min={-50}
          max={50}
          value={a.saturation}
          onChange={(e) => setField("saturation", Number(e.target.value))}
        />
      </label>
      <button
        type="button"
        className="ghost"
        onClick={() => onChange({ ...refine, adjustment: { ...DEFAULT_ADJUSTMENT } })}
      >
        Reset
      </button>
    </div>
  );
}

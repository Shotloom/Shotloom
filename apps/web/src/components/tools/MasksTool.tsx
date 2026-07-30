import { maskToClipPath } from "../../editor/maskPreview";

const MASKS = [
  { id: "none", label: "None" },
  { id: "circle", label: "Circle" },
  { id: "rectangle", label: "Rectangle" },
  { id: "cinematic", label: "Cinematic bars" },
  { id: "heart", label: "Heart" },
] as const;

/** Masks OpenCut-like — preview CSS clip-path; export mask in porting. */

export function MasksTool({
  maskId,
  onChange,
}: {
  maskId: string;
  onChange: (id: string) => void;
}) {
  return (
    <div className="tool-panel">
      <header className="tool-panel-head">
        <h2>Masks</h2>
        <p className="hint">OpenCut masks (circle/rect/…). Preview sul monitor; burn-in export TBD.</p>
      </header>
      <div className="asset-grid">
        {MASKS.map((m) => (
          <button
            key={m.id}
            type="button"
            className={`asset-card ${maskId === m.id ? "on" : ""}`}
            onClick={() => onChange(m.id)}
          >
            <span className="asset-thumb-label">{m.label}</span>
          </button>
        ))}
      </div>
      {maskId !== "none" && (
        <p className="hint">clip-path attivo: {maskToClipPath(maskId)}</p>
      )}
    </div>
  );
}

import {
  TRANSITION_CATALOG,
  type RefineState,
  type TransitionId,
} from "../../editor/refineCatalog";

export function TransitionsTool({
  refine,
  onChange,
}: {
  refine: RefineState;
  onChange: (next: RefineState) => void;
}) {
  return (
    <div className="tool-panel">
      <header className="tool-panel-head">
        <h2>Transitions</h2>
        <p className="hint">
          OpenCut classic: tab “coming soon”. Qui UI reale; cut è già il default Shotloom.
        </p>
      </header>
      <div className="asset-grid">
        {TRANSITION_CATALOG.map((t) => (
          <button
            key={t.id}
            type="button"
            className={`asset-card ${refine.transition === t.id ? "on" : ""}`}
            onClick={() => onChange({ ...refine, transition: t.id as TransitionId })}
            title={t.note}
          >
            <span className="asset-thumb-label">{t.name}</span>
            <small className="hint">{t.note}</small>
          </button>
        ))}
      </div>
    </div>
  );
}

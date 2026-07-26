import type { Step } from "../steps";

export function Topbar({
  projectName,
  steps,
  onLogout,
  leftOpen,
  rightOpen,
  onToggleLeft,
  onToggleRight,
  onFocus,
}: {
  projectName: string;
  steps: Step[];
  onLogout: () => void;
  leftOpen: boolean;
  rightOpen: boolean;
  onToggleLeft: () => void;
  onToggleRight: () => void;
  onFocus: () => void;
}) {
  return (
    <header className="topbar">
      <div className="brand">Shotloom</div>
      <nav className="stepper" aria-label="avanzamento">
        {steps.map((s, i) => (
          <div key={s.id} className={`step ${s.state}`} title={s.hint}>
            <span className="step-dot">{s.state === "done" ? "✓" : i + 1}</span>
            <span className="step-label">{s.label}</span>
            {i < steps.length - 1 && <span className="step-sep">→</span>}
          </div>
        ))}
      </nav>
      <div className="topbar-right">
        <div className="view-ctl">
          <button
            className={leftOpen ? "" : "on"}
            onClick={onToggleLeft}
            title="Mostra/nascondi la colonna Media"
          >
            «
          </button>
          <button onClick={onFocus} title="Fullscreen editor (nascondi entrambi i lati)">
            ⤢ Focus
          </button>
          <button
            className={rightOpen ? "" : "on"}
            onClick={onToggleRight}
            title="Mostra/nascondi la colonna Clip/Esporta"
          >
            »
          </button>
        </div>
        <span className="project-name" title={projectName}>
          {projectName}
        </span>
        <button className="ghost" onClick={onLogout}>
          Esci
        </button>
      </div>
    </header>
  );
}

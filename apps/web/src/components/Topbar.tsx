import type { Step } from "../steps";

export function Topbar({
  projectName,
  steps,
  onLogout,
}: {
  projectName: string;
  steps: Step[];
  onLogout: () => void;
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

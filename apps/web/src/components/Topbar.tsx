import type { Step } from "../steps";

/** Header stile OpenCut: brand + azioni rapide Shotloom a destra. */

export function Topbar({
  projectName,
  steps,
  onLogout,
  leftOpen,
  rightOpen,
  onToggleLeft,
  onToggleRight,
  onFocus,
  onPipeline,
  onExport,
  onShortcuts,
  onOpenStudio,
  busy,
  canPipeline,
  canExport,
}: {
  projectName: string;
  steps: Step[];
  onLogout: () => void;
  leftOpen: boolean;
  rightOpen: boolean;
  onToggleLeft: () => void;
  onToggleRight: () => void;
  onFocus: () => void;
  onPipeline?: () => void;
  onExport?: () => void;
  onShortcuts?: () => void;
  onOpenStudio?: () => void;
  busy?: boolean;
  canPipeline?: boolean;
  canExport?: boolean;
}) {
  return (
    <header className="topbar">
      <div className="topbar-left">
        <div className="brand">Shotloom</div>
        <nav className="menubar" aria-label="menu principale">
          <div className="menu">
            <button type="button" className="menu-trigger">
              File
            </button>
            <div className="menu-drop">
              <button type="button" onClick={onLogout}>
                Progetti…
              </button>
            </div>
          </div>
          <div className="menu">
            <button type="button" className="menu-trigger">
              Montaggio
            </button>
            <div className="menu-drop">
              <button type="button" disabled={busy || !canPipeline} onClick={onPipeline}>
                Analizza e monta
              </button>
            </div>
          </div>
          <div className="menu">
            <button type="button" className="menu-trigger">
              Esporta
            </button>
            <div className="menu-drop">
              <button type="button" disabled={busy || !canExport} onClick={onExport}>
                Esporta piattaforma attiva
              </button>
            </div>
          </div>
          <div className="menu">
            <button type="button" className="menu-trigger">
              Aiuto
            </button>
            <div className="menu-drop">
              <button type="button" onClick={onShortcuts}>
                Shortcuts…
              </button>
            </div>
          </div>
        </nav>
        <span className="project-name" title={projectName}>
          {projectName}
        </span>
      </div>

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
            title="Mostra/nascondi Assets"
          >
            «
          </button>
          <button onClick={onFocus} title="Focus preview">
            ⤢
          </button>
          <button
            className={rightOpen ? "" : "on"}
            onClick={onToggleRight}
            title="Mostra/nascondi Properties"
          >
            »
          </button>
        </div>
        <button
          type="button"
          className="topbar-cta"
          onClick={onOpenStudio}
          title="Apri editor OpenCut (apps/studio)"
        >
          OpenCut
        </button>
        <button
          type="button"
          className="topbar-cta pipeline"
          disabled={busy || !canPipeline}
          onClick={onPipeline}
          title="Pipeline automatica Shotloom"
        >
          ▶ Analizza e monta
        </button>
        <button
          type="button"
          className="topbar-cta export"
          disabled={busy || !canExport}
          onClick={onExport}
          title="Export server piattaforma attiva"
        >
          Esporta
        </button>
      </div>
    </header>
  );
}

/** Dialog scorciatoie stile OpenCut. */

const ROWS: { keys: string; action: string }[] = [
  { keys: "Ctrl+Z", action: "Undo" },
  { keys: "Ctrl+Y / Ctrl+Shift+Z", action: "Redo" },
  { keys: "Ctrl+C / Ctrl+V", action: "Copy / Paste clip" },
  { keys: "Ctrl+D", action: "Duplicate clip" },
  { keys: "Click ruler / clip", action: "Seek playhead" },
  { keys: "Toolbar Split / In / Out", action: "Edit strutturale" },
];

export function ShortcutsDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  if (!open) return null;
  return (
    <div className="modal-backdrop" role="presentation" onClick={onClose}>
      <div
        className="modal-card"
        role="dialog"
        aria-label="Shortcuts"
        onClick={(e) => e.stopPropagation()}
      >
        <header className="tool-panel-head">
          <h2>Shortcuts</h2>
          <button type="button" className="ghost" onClick={onClose}>
            Chiudi
          </button>
        </header>
        <table className="shortcuts-table">
          <tbody>
            {ROWS.map((r) => (
              <tr key={r.keys}>
                <td>
                  <kbd>{r.keys}</kbd>
                </td>
                <td>{r.action}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

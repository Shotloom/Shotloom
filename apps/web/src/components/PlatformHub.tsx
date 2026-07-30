/** Hub anteprime multi-piattaforma (#42) — scegli formato prima di scaricare. */

export type PlatformStatus = {
  id: string;
  short: string;
  aspect: "16:9" | "9:16";
  timeline: boolean;
  exported: boolean;
};

export function PlatformHub({
  platforms,
  active,
  onSelect,
}: {
  platforms: PlatformStatus[];
  active: string;
  onSelect: (id: string) => void;
}) {
  return (
    <div className="platform-hub">
      <div className="platform-hub-head">
        <h2>Anteprime per piattaforma</h2>
        <p className="hint">Guarda ogni formato, poi esporta/scarica. Click = attiva.</p>
      </div>
      <div className="platform-hub-grid">
        {platforms.map((p) => {
          const status = p.exported
            ? "Export pronto"
            : p.timeline
              ? "Montaggio · da esportare"
              : "Da montare";
          return (
            <button
              key={p.id}
              type="button"
              className={`platform-card ${active === p.id ? "active" : ""} ${
                p.aspect === "9:16" ? "vert" : "horiz"
              }`}
              onClick={() => onSelect(p.id)}
              aria-pressed={active === p.id}
            >
              <span className="platform-card-frame" aria-hidden>
                <span className="platform-card-screen" />
              </span>
              <span className="platform-card-meta">
                <b>{p.short}</b>
                <small>{p.aspect}</small>
                <span
                  className={`platform-card-badge ${
                    p.exported ? "ok" : p.timeline ? "warn" : "muted"
                  }`}
                >
                  {status}
                </span>
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

export type JobState = {
  status: string;
  progress: number;
  error?: string | null;
  message?: string | null;
};

const JOB_DESCRIPTIONS: Record<string, string> = {
  ingest: "Copia le clip nel progetto e prepara proxy/audio",
  analyze_sync: "Allinea le camere via audio",
  analyze_asr: "Trascrive il parlato (whisper)",
  analyze_scores: "Valuta inquadrature e parlato",
  analyze_vlm: "Affina la scelta camera (AI visione)",
  build_edit: "Genera il rough cut AI",
  caption: "Genera i testi dei post",
  export: "Renderizza l'MP4 finale",
};

export function JobLog({ jobs }: { jobs: Record<string, JobState> }) {
  const entries = Object.entries(jobs);
  if (!entries.length) return null;
  return (
    <div className="joblog">
      <h2>Job</h2>
      {entries.map(([type, j]) => (
        <div key={type} className={`jobline ${j.status}`}>
          <div className="jobline-head">
            <b>{type}</b>
            <span className={j.status === "failed" ? "error" : "muted"}>{j.status}</span>
          </div>
          <small className="hint">
            {j.status === "running" && j.message ? j.message : (JOB_DESCRIPTIONS[type] ?? type)}
          </small>
          {j.status !== "failed" && (
            <div
              className={`jobbar ${
                j.status === "succeeded" || j.progress > 0 ? "" : "indeterminate"
              }`}
            >
              <div
                className="jobbar-fill"
                style={
                  j.status === "succeeded"
                    ? { width: "100%" }
                    : j.progress > 0
                      ? { width: `${Math.round(j.progress * 100)}%` }
                      : undefined
                }
              />
            </div>
          )}
          {j.error && <p className="error">{j.error.slice(0, 300)}</p>}
        </div>
      ))}
    </div>
  );
}

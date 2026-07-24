export type JobState = { status: string; progress: number; error?: string | null };

const JOB_DESCRIPTIONS: Record<string, string> = {
  ingest: "Copia le clip nel progetto e prepara proxy/audio",
  analyze_sync: "Allinea le camere via audio",
  analyze_asr: "Trascrive il parlato (whisper)",
  analyze_scores: "Valuta inquadrature e parlato",
  build_edit: "Genera il rough cut AI",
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
          <small className="hint">{JOB_DESCRIPTIONS[type] ?? type}</small>
          <progress value={j.progress} max={1} />
          {j.error && <p className="error">{j.error.slice(0, 300)}</p>}
        </div>
      ))}
    </div>
  );
}

import type { ReactNode } from "react";

/** Settings pipeline Shotloom — mappa al tab Settings OpenCut, contenuto diverso. */

export type CamRoleMap = Record<string, string>;

type Cam = { id: string; label: string };

type PipelineStep = {
  type: string;
  label: string;
  desc: string;
};

type Props = {
  busy: boolean;
  cams: Cam[];
  asrLang: string;
  audioMode: string;
  rhythm: { preset: string; strategy: string; cam_layout: string };
  camRoles: CamRoleMap;
  vlmAvailable: boolean;
  pipeline: PipelineStep[];
  onAsrLang: (v: string) => void;
  onAudioMode: (v: string) => void;
  onRhythm: (field: "preset" | "strategy" | "cam_layout", value: string) => void;
  onCamRole: (camId: string, role: string) => void;
  onPipeline: () => void;
  onJob: (type: string) => void;
  extras?: ReactNode;
};

export function SettingsTool({
  busy,
  cams,
  asrLang,
  audioMode,
  rhythm,
  camRoles,
  vlmAvailable,
  pipeline,
  onAsrLang,
  onAudioMode,
  onRhythm,
  onCamRole,
  onPipeline,
  onJob,
  extras,
}: Props) {
  return (
    <div className="tool-panel">
      <header className="tool-panel-head">
        <h2>Settings</h2>
        <p className="hint">
          Parametri della pipeline automatica. In OpenCut questo tab è project chrome; qui è il cuore Shotloom.
        </p>
      </header>

      <label className="tool-field">
        Lingua parlato
        <select value={asrLang} onChange={(e) => onAsrLang(e.target.value)} disabled={busy}>
          <option value="auto">rileva</option>
          <option value="it">italiano</option>
          <option value="en">inglese</option>
          <option value="es">spagnolo</option>
          <option value="fr">francese</option>
          <option value="de">tedesco</option>
        </select>
      </label>

      <label className="tool-field">
        Audio
        <select
          value={audioMode}
          onChange={(e) => onAudioMode(e.target.value)}
          disabled={busy}
          title="Sorgente audio del montaggio"
        >
          <option value="ref">cam riferimento</option>
          <option value="best_mic">mic migliore</option>
          <option value="follow_video">segue il video</option>
        </select>
      </label>

      <label className="tool-field">
        Ritmo
        <select
          value={rhythm.preset}
          onChange={(e) => onRhythm("preset", e.target.value)}
          disabled={busy}
          title="Densità dei tagli"
        >
          <option value="platform_default">default piattaforma</option>
          <option value="calm">calmo</option>
          <option value="balanced">bilanciato</option>
          <option value="punchy">incalzante</option>
        </select>
      </label>

      <label className="tool-field">
        Strategia camera
        <select
          value={rhythm.strategy}
          onChange={(e) => onRhythm("strategy", e.target.value)}
          disabled={busy}
          title="Come sceglie la camera"
        >
          <option value="score">score (qualità)</option>
          <option value="speaker_follow">segui chi parla</option>
        </select>
      </label>

      {rhythm.strategy === "speaker_follow" && (
        <div className="tool-subblock">
          <label className="tool-field">
            Layout
            <select
              value={rhythm.cam_layout}
              onChange={(e) => onRhythm("cam_layout", e.target.value)}
              disabled={busy}
            >
              <option value="auto">auto</option>
              <option value="two_close">2 close (A/B)</option>
              <option value="two_close_plus_wide">2 close + wide</option>
            </select>
          </label>
          {cams.map((c) => (
            <label key={c.id} className="tool-field">
              {c.label}
              <select
                value={camRoles[c.id] ?? ""}
                onChange={(e) => onCamRole(c.id, e.target.value)}
                disabled={busy}
              >
                <option value="">—</option>
                <option value="speaker_a">close A</option>
                <option value="speaker_b">close B</option>
                <option value="wide">wide</option>
                <option value="other">altro</option>
              </select>
            </label>
          ))}
          <p className="hint">
            speaker_follow richiede close A/B (e wide per 3 cam); senza ruoli usa «score»
          </p>
        </div>
      )}

      <button
        type="button"
        className="pipeline-run"
        onClick={onPipeline}
        disabled={busy || cams.length === 0}
      >
        <b>▶ Analizza e monta</b>
        <small>Sync → ASR → Scores → rough cut</small>
      </button>

      <details className="pipeline-steps">
        <summary>Passi singoli (avanzato)</summary>
        <div className="pipeline-grid">
          {pipeline.map((p) => {
            const unavailable = p.type === "analyze_vlm" && !vlmAvailable;
            return (
              <button
                key={p.type}
                type="button"
                className="pipeline-btn"
                onClick={() => onJob(p.type)}
                disabled={busy || cams.length === 0 || unavailable}
                title={
                  unavailable
                    ? "VLM non disponibile: manca llama-cpp / il modello sul server"
                    : undefined
                }
              >
                <b>{p.label}</b>
                <small>{unavailable ? "non disponibile su questo server" : p.desc}</small>
              </button>
            );
          })}
        </div>
      </details>

      {extras}
    </div>
  );
}

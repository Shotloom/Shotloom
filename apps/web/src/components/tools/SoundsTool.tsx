import { useEffect, useState } from "react";
import type { Camera } from "../../../../../packages/shared/typescript/project";
import { fetchArtifactBlob } from "../../api";

/** Sounds: audio delle cam (proxy wav) — OpenCut SFX library analogo “project sounds”. */

export function SoundsTool({
  projectId,
  cameras,
}: {
  projectId: string;
  cameras: Camera[];
}) {
  const [playing, setPlaying] = useState<string | null>(null);
  const [urls, setUrls] = useState<Record<string, string>>({});
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    const created: string[] = [];
    void (async () => {
      const next: Record<string, string> = {};
      for (const cam of cameras) {
        try {
          const blob = await fetchArtifactBlob(projectId, `analysis/wav/${cam.id}.wav`);
          const url = URL.createObjectURL(blob);
          created.push(url);
          next[cam.id] = url;
        } catch {
          // wav può mancare pre-ingest
        }
      }
      if (alive) setUrls(next);
    })();
    return () => {
      alive = false;
      for (const u of created) URL.revokeObjectURL(u);
    };
  }, [projectId, cameras]);

  return (
    <div className="tool-panel">
      <header className="tool-panel-head">
        <h2>Sounds</h2>
        <p className="hint">Audio cam del progetto (analysis/wav). Library Freesound OpenCut = porting successivo.</p>
      </header>
      {err && <p className="error">{err}</p>}
      {cameras.length === 0 ? (
        <p className="hint">Nessuna camera — importa media prima.</p>
      ) : (
        <ul className="sound-list">
          {cameras.map((c) => (
            <li key={c.id}>
              <div>
                <b>{c.label || c.id}</b>
                <small className="hint">analysis/wav/{c.id}.wav</small>
              </div>
              {urls[c.id] ? (
                <audio
                  controls
                  src={urls[c.id]}
                  onPlay={() => {
                    setPlaying(c.id);
                    setErr(null);
                  }}
                  onPause={() => setPlaying((p) => (p === c.id ? null : p))}
                  onError={() => setErr(`playback ${c.id} fallito`)}
                />
              ) : (
                <span className="hint">{playing === c.id ? "…" : "wav non pronto"}</span>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

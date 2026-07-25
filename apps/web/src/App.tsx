import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError,
  api,
  artifactExists,
  downloadBlob,
  fetchArtifactBlob,
  fetchArtifactJson,
  getToken,
  setToken,
  uploadFiles,
  watchJob,
} from "./api";
import { Topbar } from "./components/Topbar";
import { MediaBin } from "./components/MediaBin";
import { Preview } from "./components/Preview";
import { TimelineEditor } from "./components/TimelineEditor";
import { Inspector } from "./components/Inspector";
import { JobLog } from "./components/JobLog";
import type { JobState } from "./components/JobLog";
import { computeSteps } from "./steps";
import type { Job } from "../../../packages/shared/typescript/job";
import type { Project } from "../../../packages/shared/typescript/project";
import type { SyncResult } from "../../../packages/shared/typescript/sync";
import type { Timeline } from "../../../packages/shared/typescript/timeline";

const PLATFORMS = ["youtube", "tiktok", "instagram", "facebook"];

const PIPELINE = [
  { type: "analyze_sync", label: "Sync", desc: "Allinea le camere via audio" },
  { type: "analyze_asr", label: "ASR", desc: "Trascrive il parlato" },
  { type: "analyze_scores", label: "Scores", desc: "Valuta inquadrature e parlato" },
  { type: "analyze_vlm", label: "VLM", desc: "Affina la scelta camera (AI visione, richiede modello)" },
  { type: "build_edit", label: "Build edit", desc: "Genera il rough cut AI" },
];

export default function App() {
  const [tokenOk, setTokenOk] = useState<boolean | null>(null);
  const [projectId, setProjectId] = useState<string | null>(null);

  useEffect(() => {
    if (!getToken()) {
      setTokenOk(false);
      return;
    }
    api
      .status()
      .then(() => setTokenOk(true))
      .catch(() => setTokenOk(false));
  }, []);

  if (tokenOk === null) return <div className="boot">…</div>;
  if (!tokenOk) return <TokenGate onOk={() => setTokenOk(true)} />;
  if (!projectId) return <ProjectOpen onOpen={setProjectId} />;
  return <ProjectView id={projectId} onLogout={() => setProjectId(null)} />;
}

function TokenGate({ onOk }: { onOk: () => void }) {
  const [value, setValue] = useState("");
  const [error, setError] = useState("");

  async function submit(ev: FormEvent) {
    ev.preventDefault();
    setToken(value.trim());
    try {
      await api.status();
      onOk();
    } catch {
      setError("Token non valido — controlla la console dove gira l'API e riprova.");
    }
  }

  return (
    <div className="boot">
      <form className="card narrow" onSubmit={submit}>
        <h1>Shotloom</h1>
        <p className="hint">
          Gira tutto sul tuo PC. Per entrare incolla il <b>token di sessione</b>: è stampato nella
          console dove hai avviato l'API (<code>Shotloom API avviata. Token…</code>).
        </p>
        <input
          type="password"
          placeholder="token di sessione"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          autoFocus
        />
        <button type="submit">Entra</button>
        {error && <p className="error">{error}</p>}
      </form>
    </div>
  );
}

function ProjectOpen({ onOpen }: { onOpen: (id: string) => void }) {
  const [dir, setDir] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(ev: FormEvent) {
    ev.preventDefault();
    setBusy(true);
    try {
      const resp = await api.createProject(dir.trim(), name.trim() || undefined);
      onOpen(resp.id);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="boot">
      <form className="card narrow" onSubmit={submit}>
        <h1>Apri un progetto</h1>
        <p className="hint">
          Un progetto è una <b>cartella sul tuo PC</b>: Shotloom ci mette dentro proxy, analisi,
          timeline ed export. Scrivi un path nuovo (lo crea lui) o uno esistente.
        </p>
        <input
          placeholder="es. C:/ShotloomProjects/intervista"
          value={dir}
          onChange={(e) => setDir(e.target.value)}
          autoFocus
        />
        <input
          placeholder="nome progetto (opzionale)"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <button type="submit" disabled={busy || !dir.trim()}>
          {busy ? "Apertura…" : "Apri / Crea"}
        </button>
        {error && <p className="error">{error}</p>}
      </form>
    </div>
  );
}

function ProjectView({ id, onLogout }: { id: string; onLogout: () => void }) {
  const [project, setProject] = useState<Project | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [jobs, setJobs] = useState<Record<string, JobState>>({});
  const [busy, setBusy] = useState(false);
  const [platform, setPlatform] = useState("youtube");
  const [timeline, setTimeline] = useState<Timeline | null>(null);
  const [timelineMsg, setTimelineMsg] = useState("");
  const [selected, setSelected] = useState<number | null>(null);
  const [dirty, setDirty] = useState(false);
  const [videoUrl, setVideoUrl] = useState<string | null>(null);
  const [previewMode, setPreviewMode] = useState<"source" | "program">("source");
  const [exportsReady, setExportsReady] = useState(false);
  const [captionReady, setCaptionReady] = useState(false);
  const [uploadPct, setUploadPct] = useState<number | null>(null);
  const [flags, setFlags] = useState({ analyzed: false, timeline: false, exported: false });
  const videoRef = useRef<string | null>(null);
  const syncRef = useRef<Record<string, number> | null>(null);

  const refresh = useCallback(async () => {
    const resp = await api.getProject(id);
    setProject(resp.project);
  }, [id]);

  const refreshFlags = useCallback(async () => {
    const [syncOk, transcriptOk, scoresOk] = await Promise.all([
      artifactExists(id, "analysis/sync.json"),
      artifactExists(id, "analysis/transcript.json"),
      artifactExists(id, "analysis/shot_scores.json"),
    ]);
    const [tlOk, expOk] = await Promise.all([
      artifactExists(id, `timeline/edit_${platform}.json`),
      artifactExists(id, `exports/${platform}.mp4`),
    ]);
    setFlags({ analyzed: syncOk && transcriptOk && scoresOk, timeline: tlOk, exported: expOk });
  }, [id, platform]);

  useEffect(() => {
    refresh().catch((e) => setError(String(e)));
  }, [refresh]);
  useEffect(() => {
    void refreshFlags();
  }, [refreshFlags]);

  // export gia su disco (anche dopo refresh): mostra download + passa al montaggio in preview
  useEffect(() => {
    if (flags.exported) {
      setExportsReady(true);
      setPreviewMode("program"); // appena c'e un export, mostra il montaggio (#13)
    }
  }, [flags.exported, platform]);

  // preview: il MONTAGGIO (export mp4, con i tagli) se disponibile e scelto,
  // altrimenti il proxy della prima cam. blob: <video> non manda Authorization
  useEffect(() => {
    const cam = project?.cameras[0];
    const showProgram = previewMode === "program" && flags.exported;
    const rel = showProgram ? `exports/${platform}.mp4` : cam ? `proxy/${cam.id}.mp4` : null;
    if (!rel) return;
    let alive = true;
    fetchArtifactBlob(id, rel)
      .then((blob) => {
        if (!alive) return;
        if (videoRef.current) URL.revokeObjectURL(videoRef.current);
        const url = URL.createObjectURL(blob);
        videoRef.current = url;
        setVideoUrl(url);
      })
      .catch(() => setVideoUrl(null));
    return () => {
      alive = false;
    };
  }, [id, project, previewMode, platform, flags.exported]);

  const loadTimeline = useCallback(async () => {
    try {
      const tl = await api.getTimeline(id, platform);
      setTimeline(tl);
      setTimelineMsg("");
      setDirty(false);
    } catch (e) {
      setTimeline(null);
      setTimelineMsg(
        e instanceof ApiError && e.status === 404
          ? "nessun rough cut ancora — lancia Build edit"
          : String(e)
      );
    }
  }, [id, platform]);

  useEffect(() => {
    if (project) void loadTimeline();
  }, [project, loadTimeline]);

  function trackJob(type: string, job: Job, onDone?: () => void) {
    watchJob(job.id, (event, j) => {
      setJobs((s) => ({
        ...s,
        [type]: { status: j.status, progress: j.progress, error: j.error, message: j.message },
      }));
      if (event === "completed") {
        setBusy(false);
        void refresh();
        void refreshFlags();
        onDone?.();
      }
      if (event === "failed") setBusy(false);
    });
  }

  function runJob(type: string) {
    setBusy(true);
    setJobs((s) => ({ ...s, [type]: { status: "queued", progress: 0 } }));
    api
      .startJob(id, type)
      .then((job) =>
        trackJob(type, job, type === "build_edit" ? () => void loadTimeline() : undefined)
      )
      .catch((e) => {
        setJobs((s) => ({ ...s, [type]: { status: "failed", progress: 0, error: String(e) } }));
        setBusy(false);
      });
  }

  function runExport() {
    setBusy(true);
    setExportsReady(false);
    api
      .export(id, platform)
      .then((job) => trackJob("export", job, () => setExportsReady(true)))
      .catch(() => setBusy(false));
  }

  // caption AI: genera i testi dei post per tutte le piattaforme (richiede il modello sul server)
  function runCaption() {
    setBusy(true);
    setJobs((s) => ({ ...s, caption: { status: "queued", progress: 0 } }));
    api
      .startJob(id, "caption")
      .then((job) => trackJob("caption", job, () => setCaptionReady(true)))
      .catch((e) => {
        setJobs((s) => ({ ...s, caption: { status: "failed", progress: 0, error: String(e) } }));
        setBusy(false);
      });
  }

  async function doUpload(files: File[]) {
    setBusy(true);
    setError(null);
    setUploadPct(0);
    try {
      const resp = await uploadFiles(id, files, setUploadPct);
      const job = await api.startJob(id, "ingest", { files: resp.files.join("|") });
      setJobs((s) => ({ ...s, ingest: { status: "queued", progress: 0 } }));
      trackJob("ingest", job);
    } catch (e) {
      setError(String(e));
      setBusy(false);
    } finally {
      setUploadPct(null);
    }
  }

  async function offsets(): Promise<Record<string, number>> {
    if (!syncRef.current) {
      try {
        const sync = await fetchArtifactJson<SyncResult>(id, "analysis/sync.json");
        syncRef.current = sync.offsets_ms;
      } catch {
        syncRef.current = {};
      }
    }
    return syncRef.current;
  }

  function mutateProgram(mutate: (clips: Timeline["tracks"][number]["clips"]) => void) {
    setTimeline((tl) => {
      if (!tl) return tl;
      return {
        ...tl,
        tracks: tl.tracks.map((t) => {
          if (t.role !== "program") return t;
          const clips = [...t.clips];
          mutate(clips);
          return { ...t, clips };
        }),
      };
    });
    setDirty(true);
  }

  // swap cam rispettando gli offset di sync: t_cam = t_ref - offset
  async function onSwap(idx: number, camId: string) {
    const offs = await offsets();
    mutateProgram((clips) => {
      const clip = { ...clips[idx] };
      const duration = clip.src_out_ms - clip.src_in_ms;
      const refIn = clip.src_in_ms + (offs[clip.camera_id] ?? 0);
      clip.src_in_ms = Math.max(0, refIn - (offs[camId] ?? 0));
      clip.src_out_ms = clip.src_in_ms + duration;
      clip.camera_id = camId;
      clips[idx] = clip;
    });
  }

  function onLock(idx: number, locked: boolean) {
    mutateProgram((clips) => {
      clips[idx] = { ...clips[idx], meta: { ...(clips[idx].meta ?? {}), user_locked: locked } };
    });
  }

  async function saveTimeline() {
    if (!timeline) return;
    try {
      await api.putTimeline(id, platform, timeline);
      setDirty(false);
      setTimelineMsg("override salvato ✓ — riesporta per applicarlo");
    } catch (e) {
      setTimelineMsg(String(e));
    }
  }

  function download(rel: string, filename: string) {
    void fetchArtifactBlob(id, rel).then((b) => downloadBlob(b, filename));
  }

  const cams = project?.cameras ?? [];
  const program = timeline?.tracks.find((t) => t.role === "program");
  const selectedClip =
    selected !== null && program ? (program.clips[selected] ?? null) : null;
  const steps = computeSteps({
    cameras: cams.length,
    analyzed: flags.analyzed,
    timeline: flags.timeline,
    exported: flags.exported,
  });
  const vertical = platform === "tiktok" || platform === "instagram";

  return (
    <div className="app-shell">
      <Topbar projectName={project?.name ?? "…"} steps={steps} onLogout={onLogout} />

      <MediaBin cameras={cams} busy={busy} uploadProgress={uploadPct} onUpload={(f) => void doUpload(f)} />

      <main className="center-col">
        {error && <p className="error banner">{error}</p>}
        <Preview
          url={videoUrl}
          vertical={vertical}
          platform={platform}
          hasCameras={cams.length > 0}
          mode={previewMode}
          programAvailable={flags.exported}
          onMode={setPreviewMode}
        />
        <div className="pipeline-card">
          {PIPELINE.map((p) => (
            <button
              key={p.type}
              className="pipeline-btn"
              onClick={() => runJob(p.type)}
              disabled={busy || cams.length === 0}
            >
              <b>{p.label}</b>
              <small>{p.desc}</small>
            </button>
          ))}
        </div>
      </main>

      <section className="timeline-area">
        {timeline && program ? (
          <TimelineEditor
            timeline={timeline}
            cameras={cams}
            selected={selected}
            onSelect={(i) => setSelected(i === selected ? null : i)}
          />
        ) : (
          <div className="empty">
            <p className="hint">{timelineMsg || "la timeline comparirà qui"}</p>
          </div>
        )}
        <div className="timeline-actions">
          <button onClick={() => void saveTimeline()} disabled={!dirty}>
            Salva override
          </button>
          {dirty && <span className="hint">modifiche non salvate</span>}
        </div>
      </section>

      <aside className="right-col">
        <Inspector
          clip={selectedClip}
          cameras={cams}
          onSwap={(cam) => {
            if (selected !== null) void onSwap(selected, cam);
          }}
          onLock={(l) => {
            if (selected !== null) onLock(selected, l);
          }}
        />
        <div className="export-card">
          <h2>Esporta</h2>
          <select value={platform} onChange={(e) => setPlatform(e.target.value)}>
            {PLATFORMS.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
          <button onClick={runExport} disabled={busy || !program}>
            Esporta {platform}
          </button>
          <button className="ghost" onClick={runCaption} disabled={busy || cams.length === 0}>
            Caption AI (tutte le piattaforme)
          </button>
          {captionReady && (
            <div className="download-row">
              <button
                className="ghost"
                onClick={() => download(`exports/${platform}.caption.txt`, `${platform}.caption.txt`)}
              >
                Scarica caption {platform}
              </button>
            </div>
          )}
          {exportsReady && (
            <div className="download-row">
              <button
                type="button"
                onClick={() => download(`exports/${platform}.mp4`, `${platform}.mp4`)}
              >
                Scarica MP4 {platform}
              </button>
              <button
                type="button"
                className="ghost"
                onClick={() => download(`exports/${platform}.srt`, `${platform}.srt`)}
              >
                Scarica SRT
              </button>
              <button
                type="button"
                className="ghost"
                onClick={() => download(`exports/${platform}.caption.txt`, `${platform}.caption.txt`)}
              >
                Scarica caption
              </button>
            </div>
          )}
        </div>
        <JobLog jobs={jobs} />
      </aside>
    </div>
  );
}

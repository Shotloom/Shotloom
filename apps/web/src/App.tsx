import {
  FormEvent,
  type PointerEvent as ReactPointerEvent,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  ApiError,
  api,
  artifactExists,
  downloadBlob,
  fetchArtifactBlob,
  fetchArtifactJson,
  fetchSessionToken,
  getToken,
  setToken,
  uploadFiles,
  watchJob,
} from "./api";
import type { ProjectSummary } from "./api";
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
import type { Clip, Timeline } from "../../../packages/shared/typescript/timeline";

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
    let alive = true;
    (async () => {
      // 1) token gia salvato in questo browser
      if (getToken()) {
        try {
          await api.status();
          if (alive) setTokenOk(true);
          return;
        } catch {
          /* token vecchio/non valido: prova le alternative */
        }
      }
      // 2) auth automatica se il server la espone (SHOTLOOM_AUTOTOKEN, #26)
      const auto = await fetchSessionToken();
      if (auto) {
        setToken(auto);
        try {
          await api.status();
          if (alive) setTokenOk(true);
          return;
        } catch {
          /* fallback al gate manuale */
        }
      }
      if (alive) setTokenOk(false);
    })();
    return () => {
      alive = false;
    };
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
          Incolla il <b>token di sessione</b>: è stampato dove gira l'API — console locale o{" "}
          <code>docker compose logs api</code> (riga <code>Token di sessione: …</code>).
        </p>
        <p className="hint">
          Per non reincollarlo: imposta <code>SHOTLOOM_TOKEN</code> fisso, oppure{" "}
          <code>SHOTLOOM_AUTOTOKEN=1</code> (in locale) per entrare senza token.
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

type Recent = { id: string; name: string };
const RECENTS_KEY = "shotloom_recents";

function readRecents(): Recent[] {
  try {
    return JSON.parse(localStorage.getItem(RECENTS_KEY) ?? "[]") as Recent[];
  } catch {
    return [];
  }
}

function pushRecent(r: Recent): void {
  const list = [r, ...readRecents().filter((x) => x.id !== r.id)].slice(0, 8);
  localStorage.setItem(RECENTS_KEY, JSON.stringify(list));
}

// ricontiguizza la program track: timeline_in/out consecutivi dalle durate (dopo split/ripple)
function retime(clips: Clip[]): Clip[] {
  let cursor = 0;
  return clips.map((c) => {
    const dur = c.src_out_ms - c.src_in_ms;
    const nc = { ...c, timeline_in_ms: cursor, timeline_out_ms: cursor + dur };
    cursor += dur;
    return nc;
  });
}

// deriva la traccia audio dalla program: ref-audio contigua dove il ref-time e'
// contiguo, con un taglio dove un ripple ha rimosso contenuto (#23) -> l'audio segue gli edit
function rebuildMix(
  program: Clip[],
  offsets: Record<string, number>,
  audioCam: string,
  audioMode: string,
): Clip[] {
  // follow_video (#2): l'audio segue la cam visibile, un segmento per clip
  if (audioMode === "follow_video") {
    return program.map((c) => ({
      camera_id: c.camera_id,
      src_in_ms: c.src_in_ms,
      src_out_ms: c.src_out_ms,
      timeline_in_ms: c.timeline_in_ms,
      timeline_out_ms: c.timeline_out_ms,
    }));
  }
  // ref / best_mic: traccia continua da audioCam, tagliata dove un ripple ha rimosso
  // contenuto (mirror del _build_mix server, che rispetta la modalità audio #2/#23)
  const mix: Clip[] = [];
  const audioOff = offsets[audioCam] ?? 0;
  for (const c of program) {
    const tRef = c.src_in_ms + (offsets[c.camera_id] ?? 0); // cam-time → ref-time
    const src = Math.max(0, tRef - audioOff); // ref-time → cam audio scelta
    const dur = c.src_out_ms - c.src_in_ms;
    const prev = mix[mix.length - 1];
    if (prev && prev.src_out_ms === src && prev.timeline_out_ms === c.timeline_in_ms) {
      prev.src_out_ms += dur;
      prev.timeline_out_ms = c.timeline_out_ms;
    } else {
      mix.push({
        camera_id: audioCam,
        src_in_ms: src,
        src_out_ms: src + dur,
        timeline_in_ms: c.timeline_in_ms,
        timeline_out_ms: c.timeline_out_ms,
      });
    }
  }
  return mix;
}

function ProjectOpen({ onOpen }: { onOpen: (id: string) => void }) {
  const [dir, setDir] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [projects, setProjects] = useState<ProjectSummary[] | null>(null);
  const [showNew, setShowNew] = useState(false);
  const recents = readRecents();

  useEffect(() => {
    api
      .listProjects()
      .then((r) => setProjects(r.projects))
      .catch(() => setProjects([]));
  }, []);

  function open(id: string, projectName: string) {
    pushRecent({ id, name: projectName });
    onOpen(id);
  }

  // il registry reidrata dal disco (#11): aprire per id funziona anche dopo un restart API
  async function submit(ev: FormEvent) {
    ev.preventDefault();
    setBusy(true);
    setError("");
    try {
      const resp = await api.createProject(dir.trim(), name.trim() || undefined);
      open(resp.id, resp.name || dir.trim());
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="boot">
      <div className="card narrow">
        <h1>Apri un progetto</h1>

        {recents.length > 0 && (
          <div className="recents">
            <small className="hint">Recenti</small>
            <div className="recents-chips">
              {recents.map((r) => (
                <button key={r.id} className="chip" onClick={() => onOpen(r.id)}>
                  {r.name}
                </button>
              ))}
            </div>
          </div>
        )}

        {projects === null ? (
          <p className="hint">Carico i progetti…</p>
        ) : projects.length > 0 ? (
          <ul className="project-list">
            {projects.map((p) => (
              <li key={p.id}>
                <button className="project-item" onClick={() => open(p.id, p.name)}>
                  <b>{p.name}</b>
                  <small>
                    {p.cameras} cam · {p.dir}
                  </small>
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="hint">Nessun progetto ancora — creane uno qui sotto.</p>
        )}

        <button type="button" className="ghost link" onClick={() => setShowNew((v) => !v)}>
          {showNew ? "↑ Nascondi" : "+ Nuovo progetto (path)"}
        </button>
        {showNew && (
          <form className="new-project" onSubmit={submit}>
            <p className="hint">
              Il path è quello <b>del server</b> dove gira Shotloom (es. <code>/projects/…</code>),
              non del tuo PC.
            </p>
            <input
              placeholder="es. /projects/intervista"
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
              {busy ? "Apertura…" : "Crea / Apri"}
            </button>
          </form>
        )}
        {error && <p className="error">{error}</p>}
      </div>
    </div>
  );
}

function ProjectView({ id, onLogout }: { id: string; onLogout: () => void }) {
  const [project, setProject] = useState<Project | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [jobs, setJobs] = useState<Record<string, JobState>>({});
  const [busy, setBusy] = useState(false);
  const [platform, setPlatform] = useState("youtube");
  const [asrLang, setAsrLang] = useState("auto"); // lingua parlato per l'ASR (#6)
  const [audioMode, setAudioMode] = useState("ref"); // sorgente audio del montaggio (#2)
  const [subLang, setSubLang] = useState("source"); // lingua sottotitoli; "source" = come parlato (#3)
  const [subMode, setSubMode] = useState("sidecar"); // off / sidecar (.srt) / burn (nel video) (#3)
  const [subsReady, setSubsReady] = useState(false); // sottotitoli tradotti pronti (#3)
  // durata/teaser per piattaforma (#30): { tiktok: { mode, target_ms } }
  const [durations, setDurations] = useState<Record<string, { mode: string; target_ms: number | null }>>({});
  // intro/outro per piattaforma (#17) + toggle sigla per singolo export
  const [brandingPaths, setBrandingPaths] = useState<Record<string, { intro: string | null; outro: string | null }>>({});
  const [brandingOn, setBrandingOn] = useState(true);
  // ritmo + strategia di montaggio (#4) e ruoli camera per lo speaker_follow
  const [rhythm, setRhythm] = useState({ preset: "platform_default", strategy: "score", cam_layout: "auto" });
  const [camRoles, setCamRoles] = useState<Record<string, string>>({});
  // layout NLE (#16): pannelli richiudibili + altezza timeline ridimensionabile
  const [leftOpen, setLeftOpen] = useState(true);
  const [rightOpen, setRightOpen] = useState(true);
  const [tlHeight, setTlHeight] = useState(280);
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
  // cosa sa fare questo server (#22/#29): VLM/caption disabilitati se manca l'LLM
  const [caps, setCaps] = useState({ asr: true, vlm: true, caption: true });
  const [playheadMs, setPlayheadMs] = useState(0);
  const videoRef = useRef<string | null>(null); // object URL corrente
  const videoElRef = useRef<HTMLVideoElement>(null); // elemento <video> (playhead/seek, #7)
  const syncRef = useRef<Record<string, number> | null>(null);

  // carica i settings salvati quando il progetto cambia (#30, #17, #4, #6/#2/#3)
  useEffect(() => {
    const s = project?.settings;
    if (s?.durations) setDurations(s.durations as Record<string, { mode: string; target_ms: number | null }>);
    if (s?.branding) setBrandingPaths(s.branding as Record<string, { intro: string | null; outro: string | null }>);
    if (s?.edit_rhythm) {
      const r = s.edit_rhythm as { preset?: string; strategy?: string; cam_layout?: string };
      setRhythm((prev) => ({
        preset: r.preset ?? prev.preset,
        strategy: r.strategy ?? prev.strategy,
        cam_layout: r.cam_layout ?? prev.cam_layout,
      }));
    }
    // scelte lingua/audio/sottotitoli persistite (#6/#2/#3): ripristina la UI al reload
    if (s?.language) setAsrLang(s.language);
    if (s?.audio_mode) setAudioMode(s.audio_mode);
    if (s?.subtitles_mode) setSubMode(s.subtitles_mode);
    setSubLang(s?.subtitle_language ?? "source");
    if (project?.cameras) {
      setCamRoles(Object.fromEntries(project.cameras.map((c) => [c.id, c.edit_role ?? ""])));
    }
  }, [project]);

  // scrive una scelta di montaggio (lingua/audio/sottotitoli) nei settings del progetto
  // (#6/#2/#3): prima era solo React → al reload si perdeva. Persistenza best-effort.
  function persistSetting(patch: {
    language?: string;
    audio_mode?: string | null;
    subtitles_mode?: string | null;
    subtitle_language?: string | null;
  }) {
    void api.patchSettings(id, patch).catch(() => {});
  }

  const refresh = useCallback(async () => {
    const resp = await api.getProject(id);
    setProject(resp.project);
  }, [id]);

  useEffect(() => {
    api.capabilities().then(setCaps).catch(() => undefined);
  }, []);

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

  // parametri per tipo job: lingua all'ASR (#6), sorgente audio al montaggio (#2)
  function jobParams(type: string): Record<string, string> | undefined {
    if (type === "analyze_asr") return { language: asrLang };
    if (type === "build_edit") return { audio_mode: audioMode };
    // "source" = sottotitoli nella lingua del parlato → nessuna traduzione (#3)
    if (type === "subtitles") return subLang === "source" ? {} : { subtitle_language: subLang };
    return undefined;
  }

  function runJob(type: string) {
    setBusy(true);
    setJobs((s) => ({ ...s, [type]: { status: "queued", progress: 0 } }));
    api
      .startJob(id, type, jobParams(type))
      .then((job) =>
        trackJob(type, job, type === "build_edit" ? () => void loadTimeline() : undefined)
      )
      .catch((e) => {
        setJobs((s) => ({ ...s, [type]: { status: "failed", progress: 0, error: String(e) } }));
        setBusy(false);
      });
  }

  // un solo job, atteso fino a completed/failed (per la pipeline guidata #7)
  function runStep(type: string): Promise<void> {
    setJobs((s) => ({ ...s, [type]: { status: "queued", progress: 0 } }));
    return api.startJob(id, type, jobParams(type)).then(
      (job) =>
        new Promise<void>((resolve, reject) => {
          watchJob(job.id, (event, j) => {
            setJobs((s) => ({
              ...s,
              [type]: {
                status: j.status,
                progress: j.progress,
                error: j.error,
                message: j.message,
              },
            }));
            if (event === "completed") resolve();
            if (event === "failed") reject(new Error(j.error ?? `${type} fallito`));
          });
        })
    );
  }

  // flusso Analizza guidato (#7): Sync -> ASR -> Scores -> rough cut, in ordine
  async function runPipeline() {
    setBusy(true);
    setError(null);
    try {
      for (const type of ["analyze_sync", "analyze_asr", "analyze_scores", "build_edit"]) {
        await runStep(type);
      }
      await refresh();
      await refreshFlags();
      await loadTimeline();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  function runExport() {
    setBusy(true);
    setExportsReady(false);
    api
      .export(id, platform, subMode, brandingOn)
      .then((job) => trackJob("export", job, () => setExportsReady(true)))
      .catch(() => setBusy(false));
  }

  // sottotitoli (#3): prepara analysis/subtitles.srt, traducendo se la lingua
  // scelta differisce dal parlato (richiede il modello LLM sul server)
  function runSubtitles() {
    setBusy(true);
    setSubsReady(false);
    setJobs((s) => ({ ...s, subtitles: { status: "queued", progress: 0 } }));
    api
      .startJob(id, "subtitles", jobParams("subtitles"))
      .then((job) => trackJob("subtitles", job, () => setSubsReady(true)))
      .catch((e) => {
        setJobs((s) => ({ ...s, subtitles: { status: "failed", progress: 0, error: String(e) } }));
        setBusy(false);
      });
  }

  // durata/teaser della piattaforma corrente (#30): preset in secondi o "full"
  function durationPreset(): string {
    const cur = durations[platform];
    if (!cur || cur.mode !== "target" || !cur.target_ms) return "full";
    return String(Math.round(cur.target_ms / 1000));
  }

  function setDurationPreset(preset: string) {
    const value =
      preset === "full"
        ? { mode: "full", target_ms: null }
        : { mode: "target", target_ms: Number(preset) * 1000 };
    const next = { ...durations, [platform]: value };
    setDurations(next);
    void api.patchSettings(id, { durations: next }).catch(() => {});
  }

  // intro/outro della piattaforma corrente (#17): path relativo al progetto
  function setBrandingPath(field: "intro" | "outro", value: string) {
    setBrandingPaths((prev) => {
      const curr = prev[platform] ?? { intro: null, outro: null };
      return { ...prev, [platform]: { ...curr, [field]: value || null } };
    });
  }

  function saveBranding() {
    void api.patchSettings(id, { branding: brandingPaths }).catch(() => {});
  }

  // ritmo/strategia di montaggio (#4)
  function setRhythmField(field: "preset" | "strategy" | "cam_layout", value: string) {
    const next = { ...rhythm, [field]: value };
    setRhythm(next);
    void api.patchSettings(id, { edit_rhythm: next }).catch(() => {});
  }

  // ruolo di montaggio di una camera (speaker_a / speaker_b / wide / other)
  function setCamRole(camId: string, role: string) {
    const next = { ...camRoles, [camId]: role };
    setCamRoles(next);
    const payload = Object.fromEntries(Object.entries(next).map(([k, v]) => [k, v || null]));
    void api.patchCameras(id, payload).catch(() => {});
  }

  // rigenera il montaggio AI da zero ignorando i clip bloccati (#25)
  function runReset() {
    setBusy(true);
    setJobs((s) => ({ ...s, build_edit: { status: "queued", progress: 0 } }));
    api
      .startJob(id, "build_edit", { reset: "1", audio_mode: audioMode })
      .then((job) => trackJob("build_edit", job, () => void loadTimeline()))
      .catch(() => setBusy(false));
  }

  // click su una clip o sul righello → sposta il playhead della preview montaggio (#7).
  // Nel montaggio (export mp4) il tempo video coincide col tempo timeline.
  function seekTo(ms: number) {
    const at = Math.max(0, ms);
    if (previewMode !== "program" && flags.exported) setPreviewMode("program");
    const v = videoElRef.current;
    if (v) v.currentTime = at / 1000;
    setPlayheadMs(at);
  }

  // trascina la maniglia sopra la timeline: giù = video più grande, su = timeline più grande (#16)
  function onTlResize(e: ReactPointerEvent<HTMLDivElement>) {
    const startY = e.clientY;
    const startH = tlHeight;
    e.currentTarget.setPointerCapture(e.pointerId);
    const move = (ev: PointerEvent) =>
      setTlHeight(Math.max(140, Math.min(560, startH - (ev.clientY - startY))));
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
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

  // precarica gli offset: servono a rideriva l'audio dopo split/ripple (#23)
  useEffect(() => {
    void offsets();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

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

  // edit strutturali (#23): trasforma la program, ricontiguizza e rideriva l'audio (mix)
  function applyProgramEdit(transform: (clips: Clip[]) => Clip[]) {
    setTimeline((tl) => {
      if (!tl) return tl;
      const program = tl.tracks.find((t) => t.role === "program");
      if (!program) return tl;
      const newClips = retime(transform([...program.clips]));
      const refId =
        project?.cameras.find((c) => c.role === "ref")?.id ?? project?.cameras[0]?.id ?? "";
      // cam audio corrente: quella scelta dal server (ref o mic migliore, #2); per
      // follow_video rebuildMix usa la cam visibile per clip
      const audioCam = tl.tracks.find((t) => t.role === "mix")?.clips[0]?.camera_id ?? refId;
      const mixClips = rebuildMix(newClips, syncRef.current ?? {}, audioCam, audioMode);
      return {
        ...tl,
        tracks: tl.tracks.map((t) => {
          if (t.role === "program") return { ...t, clips: newClips };
          if (t.role === "mix") return { ...t, clips: mixClips };
          return t;
        }),
      };
    });
    setDirty(true);
  }

  // dividi la clip sotto il playhead in due
  function splitAtPlayhead() {
    applyProgramEdit((clips) => {
      const at = playheadMs;
      const i = clips.findIndex((c) => at > c.timeline_in_ms && at < c.timeline_out_ms);
      if (i < 0) return clips;
      const c = clips[i];
      const srcSplit = c.src_in_ms + (at - c.timeline_in_ms);
      return [
        ...clips.slice(0, i),
        { ...c, src_out_ms: srcSplit },
        { ...c, src_in_ms: srcSplit },
        ...clips.slice(i + 1),
      ];
    });
    setSelected(null);
  }

  // elimina la clip selezionata chiudendo il buco: l'audio salta il pezzo rimosso
  function rippleDelete() {
    if (selected === null) return;
    const i = selected;
    applyProgramEdit((clips) => clips.filter((_, j) => j !== i));
    setSelected(null);
  }

  // trim: accorcia la clip selezionata al playhead (bordo in o out) e richiude il buco
  function trimToPlayhead(edge: "in" | "out") {
    if (selected === null) return;
    const i = selected;
    applyProgramEdit((clips) => {
      const c = clips[i];
      if (!c || playheadMs <= c.timeline_in_ms || playheadMs >= c.timeline_out_ms) return clips;
      const off = playheadMs - c.timeline_in_ms; // offset nel sorgente
      return clips.map((x, j) =>
        j !== i
          ? x
          : edge === "out"
            ? { ...x, src_out_ms: x.src_in_ms + off }
            : { ...x, src_in_ms: x.src_in_ms + off },
      );
    });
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
    <div
      className={`app-shell ${leftOpen ? "" : "lc"} ${rightOpen ? "" : "rc"}`}
      style={{ ["--tl" as string]: `${tlHeight}px` }}
    >
      <Topbar
        projectName={project?.name ?? "…"}
        steps={steps}
        onLogout={onLogout}
        leftOpen={leftOpen}
        rightOpen={rightOpen}
        onToggleLeft={() => setLeftOpen((v) => !v)}
        onToggleRight={() => setRightOpen((v) => !v)}
        onFocus={() => {
          const anyOpen = leftOpen || rightOpen;
          setLeftOpen(!anyOpen);
          setRightOpen(!anyOpen);
        }}
      />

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
          videoRef={videoElRef}
          onTime={setPlayheadMs}
        />
        <div className="pipeline-card">
          <div className="pipeline-settings">
            <label>
              Lingua parlato
              <select
                value={asrLang}
                onChange={(e) => {
                  setAsrLang(e.target.value);
                  if (e.target.value !== "auto") persistSetting({ language: e.target.value });
                }}
                disabled={busy}
              >
                <option value="auto">rileva</option>
                <option value="it">italiano</option>
                <option value="en">inglese</option>
                <option value="es">spagnolo</option>
                <option value="fr">francese</option>
                <option value="de">tedesco</option>
              </select>
            </label>
            <label>
              Audio
              <select
                value={audioMode}
                onChange={(e) => {
                  setAudioMode(e.target.value);
                  persistSetting({ audio_mode: e.target.value });
                }}
                disabled={busy}
                title="Sorgente audio del montaggio"
              >
                <option value="ref">cam riferimento</option>
                <option value="best_mic">mic migliore</option>
                <option value="follow_video">segue il video</option>
              </select>
            </label>
            <label>
              Lingua sottotitoli
              <select
                value={subLang}
                onChange={(e) => {
                  setSubLang(e.target.value);
                  persistSetting({
                    subtitle_language: e.target.value === "source" ? null : e.target.value,
                  });
                }}
                disabled={busy}
                title="Se diversa dal parlato, i sottotitoli vengono tradotti in locale"
              >
                <option value="source">come parlato</option>
                <option value="it">italiano</option>
                <option value="en">inglese</option>
                <option value="es">spagnolo</option>
                <option value="fr">francese</option>
                <option value="de">tedesco</option>
              </select>
            </label>
            <label>
              Ritmo
              <select
                value={rhythm.preset}
                onChange={(e) => setRhythmField("preset", e.target.value)}
                disabled={busy}
                title="Densità dei tagli"
              >
                <option value="platform_default">default piattaforma</option>
                <option value="calm">calmo</option>
                <option value="balanced">bilanciato</option>
                <option value="punchy">incalzante</option>
              </select>
            </label>
            <label>
              Strategia
              <select
                value={rhythm.strategy}
                onChange={(e) => setRhythmField("strategy", e.target.value)}
                disabled={busy}
                title="Come sceglie la camera"
              >
                <option value="score">score (qualità)</option>
                <option value="speaker_follow">segui chi parla</option>
              </select>
            </label>
          </div>
          {rhythm.strategy === "speaker_follow" && (
            <div className="pipeline-settings roles">
              <label>
                Layout
                <select
                  value={rhythm.cam_layout}
                  onChange={(e) => setRhythmField("cam_layout", e.target.value)}
                  disabled={busy}
                >
                  <option value="auto">auto</option>
                  <option value="two_close">2 close (A/B)</option>
                  <option value="two_close_plus_wide">2 close + wide</option>
                </select>
              </label>
              {cams.map((c) => (
                <label key={c.id}>
                  {c.label}
                  <select
                    value={camRoles[c.id] ?? ""}
                    onChange={(e) => setCamRole(c.id, e.target.value)}
                    disabled={busy}
                    title="Ruolo di montaggio della camera"
                  >
                    <option value="">—</option>
                    <option value="speaker_a">close A</option>
                    <option value="speaker_b">close B</option>
                    <option value="wide">wide</option>
                    <option value="other">altro</option>
                  </select>
                </label>
              ))}
              <span className="hint">
                lo speaker_follow richiede close A/B (e wide per 3 cam); senza ruoli usa «score»
              </span>
            </div>
          )}
          <button
            className="pipeline-run"
            onClick={() => void runPipeline()}
            disabled={busy || cams.length === 0}
          >
            <b>▶ Analizza e monta</b>
            <small>Sync → ASR → Scores → rough cut, in ordine</small>
          </button>
          <details className="pipeline-steps">
            <summary>Passi singoli (avanzato)</summary>
            <div className="pipeline-grid">
              {PIPELINE.map((p) => {
                const unavailable = p.type === "analyze_vlm" && !caps.vlm;
                return (
                  <button
                    key={p.type}
                    className="pipeline-btn"
                    onClick={() => runJob(p.type)}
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
        </div>
      </main>

      <section className="timeline-area">
        <div
          className="tl-resizer"
          onPointerDown={onTlResize}
          title="Trascina su/giù per ridimensionare video e timeline"
        />
        {timeline && program ? (
          <TimelineEditor
            timeline={timeline}
            cameras={cams}
            selected={selected}
            onSelect={(i) => setSelected(i === selected ? null : i)}
            playheadMs={previewMode === "program" && flags.exported ? playheadMs : null}
            onSeek={seekTo}
          />
        ) : (
          <div className="empty">
            <p className="hint">{timelineMsg || "la timeline comparirà qui"}</p>
          </div>
        )}
        <div className="timeline-actions">
          <button onClick={splitAtPlayhead} disabled={!program} title="Dividi la clip al playhead">
            ✂ Dividi
          </button>
          <button
            onClick={() => trimToPlayhead("in")}
            disabled={selected === null}
            title="Taglia l'inizio della clip selezionata al playhead"
          >
            ⇥ Trim inizio
          </button>
          <button
            onClick={() => trimToPlayhead("out")}
            disabled={selected === null}
            title="Taglia la fine della clip selezionata al playhead"
          >
            ⇤ Trim fine
          </button>
          <button
            onClick={rippleDelete}
            disabled={selected === null}
            title="Elimina la clip selezionata e chiudi il buco"
          >
            🗑 Elimina (ripple)
          </button>
          <button onClick={() => void saveTimeline()} disabled={!dirty}>
            Salva override
          </button>
          <button
            className="ghost"
            onClick={runReset}
            disabled={busy || !program}
            title="Rigenera il montaggio AI da zero, ignorando i clip bloccati 🔒"
          >
            ↻ Rigenera da zero
          </button>
          {dirty && <span className="hint">modifiche non salvate</span>}
          {!dirty && program && (
            <span className="hint">i clip 🔒 sopravvivono a «Analizza e monta»</span>
          )}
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
          <label className="export-opt">
            Durata montaggio
            <select value={durationPreset()} onChange={(e) => setDurationPreset(e.target.value)} disabled={busy}>
              <option value="full">intera</option>
              <option value="30">teaser 30s</option>
              <option value="60">teaser 60s</option>
              <option value="90">teaser 90s</option>
            </select>
          </label>
          {durationPreset() !== "full" && (
            <div className="hint">rilancia «Analizza e monta» per applicare il teaser</div>
          )}
          <label className="export-opt">
            Sottotitoli
            <select
              value={subMode}
              onChange={(e) => {
                setSubMode(e.target.value);
                persistSetting({ subtitles_mode: e.target.value });
              }}
              disabled={busy}
            >
              <option value="off">nessuno</option>
              <option value="sidecar">.srt a parte</option>
              <option value="burn">stampati nel video</option>
            </select>
          </label>
          <label className="export-opt">
            Intro ({platform})
            <input
              type="text"
              value={brandingPaths[platform]?.intro ?? ""}
              placeholder="es. branding/intro-yt.mp4"
              onChange={(e) => setBrandingPath("intro", e.target.value)}
              onBlur={saveBranding}
              disabled={busy}
            />
          </label>
          <label className="export-opt">
            Outro ({platform})
            <input
              type="text"
              value={brandingPaths[platform]?.outro ?? ""}
              placeholder="es. branding/outro.mp4"
              onChange={(e) => setBrandingPath("outro", e.target.value)}
              onBlur={saveBranding}
              disabled={busy}
            />
          </label>
          <label className="export-check">
            <input
              type="checkbox"
              checked={brandingOn}
              onChange={(e) => setBrandingOn(e.target.checked)}
              disabled={busy}
            />
            includi sigla in questo export
          </label>
          <button onClick={runExport} disabled={busy || !program}>
            Esporta {platform}
          </button>
          {subLang !== "source" && (
            <button
              className="ghost"
              onClick={runSubtitles}
              disabled={busy || cams.length === 0 || !caps.caption}
              title={
                !caps.caption
                  ? "Traduzione non disponibile: manca llama-cpp / il modello sul server"
                  : "Traduce i sottotitoli nella lingua scelta (prima dell'export)"
              }
            >
              {caps.caption ? `Traduci sottotitoli → ${subLang}` : "Traduci sottotitoli (non disponibile)"}
            </button>
          )}
          {subsReady && <div className="hint">Sottotitoli pronti ({subLang})</div>}
          <button
            className="ghost"
            onClick={runCaption}
            disabled={busy || cams.length === 0 || !caps.caption}
            title={!caps.caption ? "Caption non disponibile: manca llama-cpp / il modello sul server" : undefined}
          >
            {caps.caption ? "Caption AI (tutte le piattaforme)" : "Caption AI (non disponibile)"}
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
              {subMode !== "off" && (
                <button
                  type="button"
                  className="ghost"
                  onClick={() => download(`exports/${platform}.srt`, `${platform}.srt`)}
                >
                  Scarica SRT
                </button>
              )}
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

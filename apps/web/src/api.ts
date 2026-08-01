import type { Job } from "../../../packages/shared/typescript/job";
import type { Camera, Project } from "../../../packages/shared/typescript/project";
import type { Timeline } from "../../../packages/shared/typescript/timeline";

const TOKEN_KEY = "shotloom_token";

export function getToken(): string {
  return localStorage.getItem(TOKEN_KEY) ?? "";
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export class ApiError extends Error {
  constructor(
    public status: number,
    detail: string
  ) {
    super(detail);
  }
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(path, {
    ...init,
    headers: {
      Authorization: `Bearer ${getToken()}`,
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
    },
  });
  if (!resp.ok) {
    throw new ApiError(resp.status, await resp.text());
  }
  return (await resp.json()) as T;
}

export type ProjectSummary = {
  id: string;
  name: string;
  dir: string;
  updated_at: string;
  cameras: number;
};

export const api = {
  status: () => req<{ status: string }>("/v1/status"),
  capabilities: () => req<{ asr: boolean; vlm: boolean; caption: boolean }>("/v1/capabilities"),
  listProjects: () => req<{ projects: ProjectSummary[] }>("/v1/projects"),
  createProject: (name: string) =>
    req<{ id: string; dir: string; name: string }>("/v1/projects", {
      method: "POST",
      body: JSON.stringify({ name }),
    }),
  /** Power-user: registra una cartella già nota sul server (legacy). */
  createProjectAtDir: (dir: string, name?: string) =>
    req<{ id: string; dir: string; name: string }>("/v1/projects", {
      method: "POST",
      body: JSON.stringify({ dir, name }),
    }),
  getProject: (id: string) =>
    req<{ id: string; dir: string; project: Project }>(`/v1/projects/${id}`),
  importFiles: (id: string, files: string[]) =>
    req<{ cameras: Camera[] }>(`/v1/projects/${id}/import`, {
      method: "POST",
      body: JSON.stringify({ files }),
    }),
  startJob: (id: string, type: string, params: Record<string, string> = {}) =>
    req<Job>(`/v1/projects/${id}/jobs`, {
      method: "POST",
      body: JSON.stringify({ type, params }),
    }),
  getJob: (id: string, jobId: string) =>
    req<Job>(`/v1/projects/${id}/jobs/${jobId}`),
  getTimeline: (id: string, platform: string) =>
    req<Timeline>(`/v1/projects/${id}/timeline/${platform}`),
  putTimeline: (id: string, platform: string, timeline: Timeline) =>
    req<{ status: string }>(`/v1/projects/${id}/timeline/${platform}`, {
      method: "PUT",
      body: JSON.stringify(timeline),
    }),
  export: (id: string, platform: string, subtitlesMode?: string, branding = true) =>
    req<Job>(`/v1/projects/${id}/export`, {
      method: "POST",
      body: JSON.stringify({ platform, subtitles_mode: subtitlesMode, branding }),
    }),
  // settings: durata/teaser (#30), intro/outro (#17), ritmo/strategia (#4),
  // e le scelte per-progetto lingua/audio/sottotitoli (#6/#2/#3) che ora persistono
  patchSettings: (
    id: string,
    body: {
      durations?: Record<string, { mode: string; target_ms: number | null }>;
      branding?: Record<string, { intro: string | null; outro: string | null }>;
      edit_rhythm?: { preset?: string; strategy?: string; cam_layout?: string };
      language?: string;
      audio_mode?: string | null;
      subtitles_mode?: string | null;
      subtitle_language?: string | null;
    }
  ) =>
    req<{ status: string }>(`/v1/projects/${id}/settings`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  // ruoli di montaggio delle camere per lo speaker_follow (#4)
  patchCameras: (id: string, editRoles: Record<string, string | null>) =>
    req<{ status: string }>(`/v1/projects/${id}/cameras`, {
      method: "PATCH",
      body: JSON.stringify({ edit_roles: editRoles }),
    }),
};

/** Token di sessione dal server senza copiarlo dai log (#26). null se non esposto. */
export async function fetchSessionToken(): Promise<string | null> {
  try {
    const resp = await fetch("/v1/session-token");
    if (!resp.ok) return null;
    return ((await resp.json()) as { token: string }).token;
  } catch {
    return null;
  }
}

/** <video>/<a> non mandano header: fetch con Authorization → Blob → object URL. */
export async function fetchArtifactBlob(projectId: string, relpath: string): Promise<Blob> {
  const resp = await fetch(`/v1/projects/${projectId}/artifacts/${relpath}`, {
    headers: { Authorization: `Bearer ${getToken()}` },
  });
  if (!resp.ok) throw new ApiError(resp.status, await resp.text());
  return resp.blob();
}

/** Esistenza artifact senza scaricare tutto (Range 0-0: HEAD sull'API non e registrato → 404). */
export async function artifactExists(projectId: string, relpath: string): Promise<boolean> {
  const resp = await fetch(`/v1/projects/${projectId}/artifacts/${relpath}`, {
    headers: {
      Authorization: `Bearer ${getToken()}`,
      Range: "bytes=0-0",
    },
  });
  return resp.ok || resp.status === 206;
}

export async function fetchArtifactJson<T>(projectId: string, relpath: string): Promise<T> {
  const blob = await fetchArtifactBlob(projectId, relpath);
  return JSON.parse(await blob.text()) as T;
}

export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

/** Upload multipart con progress (XMLHttpRequest: fetch non la espone). */
export function uploadFiles(
  projectId: string,
  files: File[],
  onProgress: (pct: number) => void
): Promise<{ files: string[] }> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    for (const f of files) form.append("files", f);
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `/v1/projects/${projectId}/import-upload`);
    xhr.setRequestHeader("Authorization", `Bearer ${getToken()}`);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(e.loaded / e.total);
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(JSON.parse(xhr.responseText) as { files: string[] });
      } else {
        reject(new ApiError(xhr.status, xhr.responseText));
      }
    };
    xhr.onerror = () => reject(new ApiError(0, "errore di rete durante l'upload"));
    xhr.send(form);
  });
}

export type JobEventHandler = (event: string, job: Job) => void;

/** Segue un job fino a completed/failed. WebSocket per il realtime + polling di
 * fallback: se il WS non consegna (rete/proxy/host), la UI si aggiorna comunque e
 * la pipeline non resta appesa. Ritorna la funzione di chiusura. */
export function watchJob(
  projectId: string,
  jobId: string,
  onEvent: JobEventHandler,
): () => void {
  let done = false;
  let poll: ReturnType<typeof setInterval> | undefined;
  let ws: WebSocket | undefined;
  const stop = () => {
    done = true;
    if (poll) clearInterval(poll);
    try {
      ws?.close();
    } catch {
      /* ignore */
    }
  };
  // lo stato del job → evento atteso da trackJob; terminale = smetti di seguire
  const handle = (job: Job) => {
    if (done) return;
    const event =
      job.status === "succeeded"
        ? "completed"
        : job.status === "failed" || job.status === "cancelled"
          ? "failed"
          : "progress";
    onEvent(event, job);
    if (event !== "progress") stop();
  };

  const proto = location.protocol === "https:" ? "wss" : "ws";
  try {
    ws = new WebSocket(`${proto}://${location.host}/v1/ws/jobs/${jobId}?token=${getToken()}`);
    ws.onmessage = (ev: MessageEvent<string>) => {
      try {
        handle((JSON.parse(ev.data) as { job: Job }).job);
      } catch {
        /* ignore */
      }
    };
  } catch {
    /* WS non disponibile: resta il polling */
  }

  poll = setInterval(() => {
    if (done) return;
    void api
      .getJob(projectId, jobId)
      .then(handle)
      .catch(() => {
        /* riprova al prossimo tick */
      });
  }, 1500);

  return stop;
}

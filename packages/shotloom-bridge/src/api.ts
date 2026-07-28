import type { ShotloomJobType, ShotloomPlatform } from "./types";
import type { ShotloomTimeline } from "./timeline-map";
import { SESSION_KEYS } from "./types";

export function getShotloomToken(): string {
  if (typeof localStorage === "undefined") return "";
  return localStorage.getItem(SESSION_KEYS.token) ?? "";
}

export function setShotloomToken(token: string): void {
  if (typeof localStorage === "undefined") return;
  localStorage.setItem(SESSION_KEYS.token, token);
}

export function getShotloomProjectId(): string | null {
  if (typeof sessionStorage === "undefined") return null;
  return sessionStorage.getItem(SESSION_KEYS.projectId);
}

export function setShotloomProjectId(id: string | null): void {
  if (typeof sessionStorage === "undefined") return;
  if (id) sessionStorage.setItem(SESSION_KEYS.projectId, id);
  else sessionStorage.removeItem(SESSION_KEYS.projectId);
}

export function getShotloomPlatform(): ShotloomPlatform {
  if (typeof sessionStorage === "undefined") return "youtube";
  const p = sessionStorage.getItem(SESSION_KEYS.platform);
  if (p === "tiktok" || p === "instagram" || p === "facebook" || p === "youtube") {
    return p;
  }
  return "youtube";
}

export function setShotloomPlatform(platform: ShotloomPlatform): void {
  if (typeof sessionStorage === "undefined") return;
  sessionStorage.setItem(SESSION_KEYS.platform, platform);
}

export type ShotloomApiOptions = {
  /** Empty = same origin (Next rewrite / Vite proxy). */
  baseUrl?: string;
  getToken?: () => string;
};

function resolveBase(baseUrl?: string): string {
  if (baseUrl !== undefined) return baseUrl.replace(/\/$/, "");
  if (typeof process !== "undefined" && process.env?.NEXT_PUBLIC_SHOTLOOM_API) {
    return String(process.env.NEXT_PUBLIC_SHOTLOOM_API).replace(/\/$/, "");
  }
  return "";
}

export class ShotloomApiError extends Error {
  constructor(
    public status: number,
    detail: string,
  ) {
    super(detail);
  }
}

export function createShotloomApi(opts: ShotloomApiOptions = {}) {
  const getToken = opts.getToken ?? getShotloomToken;

  async function req<T>(path: string, init?: RequestInit): Promise<T> {
    const base = resolveBase(opts.baseUrl);
    const resp = await fetch(`${base}${path}`, {
      ...init,
      headers: {
        Authorization: `Bearer ${getToken()}`,
        ...(init?.body ? { "Content-Type": "application/json" } : {}),
        ...init?.headers,
      },
    });
    if (!resp.ok) {
      throw new ShotloomApiError(resp.status, await resp.text());
    }
    if (resp.status === 204) return undefined as T;
    const text = await resp.text();
    if (!text) return undefined as T;
    return JSON.parse(text) as T;
  }

  return {
    status: () => req<{ status: string }>("/v1/status"),
    getProject: (id: string) =>
      req<{ id: string; dir: string; project: Record<string, unknown> }>(
        `/v1/projects/${id}`,
      ),
    getTimeline: (id: string, platform: string) =>
      req<ShotloomTimeline>(`/v1/projects/${id}/timeline/${platform}`),
    putTimeline: (id: string, platform: string, timeline: ShotloomTimeline) =>
      req<{ status: string }>(`/v1/projects/${id}/timeline/${platform}`, {
        method: "PUT",
        body: JSON.stringify(timeline),
      }),
    startJob: (
      id: string,
      type: ShotloomJobType | string,
      params: Record<string, string> = {},
    ) =>
      req<{ id: string; status?: string }>(`/v1/projects/${id}/jobs`, {
        method: "POST",
        body: JSON.stringify({ type, params }),
      }),
    export: (
      id: string,
      platform: string,
      subtitlesMode?: string,
      branding = true,
    ) =>
      req<{ id: string }>(`/v1/projects/${id}/export`, {
        method: "POST",
        body: JSON.stringify({
          platform,
          subtitles_mode: subtitlesMode,
          branding,
        }),
      }),
    patchSettings: (id: string, body: Record<string, unknown>) =>
      req<{ status: string }>(`/v1/projects/${id}/settings`, {
        method: "PATCH",
        body: JSON.stringify(body),
      }),
    artifactUrl: (projectId: string, rel: string) => {
      const base = resolveBase(opts.baseUrl);
      return `${base}/v1/projects/${projectId}/artifacts/${rel.replace(/^\//, "")}`;
    },
    async fetchArtifactBlob(projectId: string, rel: string): Promise<Blob> {
      const base = resolveBase(opts.baseUrl);
      const resp = await fetch(
        `${base}/v1/projects/${projectId}/artifacts/${rel.replace(/^\//, "")}`,
        { headers: { Authorization: `Bearer ${getToken()}` } },
      );
      if (!resp.ok) throw new ShotloomApiError(resp.status, await resp.text());
      return resp.blob();
    },
  };
}

export type ShotloomApi = ReturnType<typeof createShotloomApi>;

/** Wait for job via WebSocket.
 * Prefer API host (SHOTLOOM / NEXT_PUBLIC_SHOTLOOM_WS_HOST) — Next rewrites are HTTP-only.
 */
export function waitJobWs(jobId: string, token: string): Promise<void> {
  const wsHostEnv =
    (typeof process !== "undefined" &&
      (process.env?.NEXT_PUBLIC_SHOTLOOM_WS_HOST ||
        process.env?.NEXT_PUBLIC_SHOTLOOM_API)) ||
    "";
  let proto = "ws";
  let host = "127.0.0.1:8765";
  if (wsHostEnv) {
    try {
      const u = new URL(wsHostEnv.includes("://") ? wsHostEnv : `http://${wsHostEnv}`);
      host = u.host;
      proto = u.protocol === "https:" ? "wss" : "ws";
    } catch {
      host = wsHostEnv.replace(/^https?:\/\//, "");
    }
  } else if (typeof location !== "undefined" && location.port === "8765") {
    host = location.host;
    proto = location.protocol === "https:" ? "wss" : "ws";
  }
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(`${proto}://${host}/v1/ws/jobs/${jobId}?token=${token}`);
    ws.onmessage = (ev) => {
      const msg = JSON.parse(String(ev.data)) as { event: string };
      if (msg.event === "completed") {
        ws.close();
        resolve();
      }
      if (msg.event === "failed") {
        ws.close();
        reject(new Error(`job ${jobId} failed`));
      }
    };
    ws.onerror = () => reject(new Error(`ws error ${jobId}`));
  });
}

export async function runAnalizzaEMonta(
  api: ShotloomApi,
  projectId: string,
  token: string,
): Promise<void> {
  const steps = ["analyze_sync", "analyze_asr", "analyze_scores", "build_edit"] as const;
  for (const type of steps) {
    const job = await api.startJob(projectId, type);
    await waitJobWs(job.id, token);
  }
}

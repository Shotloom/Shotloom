export type ShotloomPlatform = "youtube" | "tiktok" | "instagram" | "facebook";

export type ShotloomJobType =
  | "ingest"
  | "analyze_sync"
  | "analyze_asr"
  | "analyze_scores"
  | "analyze_vlm"
  | "build_edit"
  | "subtitles"
  | "caption"
  | "export";

/** Azioni Shotloom da montare nell'header OpenCut (flusso primario). */
export const SHOTLOOM_PRIMARY_ACTIONS = [
  "analizza_e_monta",
  "build_edit",
  "export_platform",
  "platform_hub",
  "open_projects",
  "save_timeline",
] as const;

/** Tab OpenCut assets che devono restare (oltre ai pannelli Shotloom). */
export const OPENCUT_ASSET_TABS = [
  "media",
  "sounds",
  "text",
  "stickers",
  "effects",
  "transitions",
  "captions",
  "adjustment",
  "settings",
] as const;

export const SHOTLOOM_PLATFORMS: { id: ShotloomPlatform; label: string }[] = [
  { id: "youtube", label: "YouTube" },
  { id: "tiktok", label: "TikTok" },
  { id: "instagram", label: "Instagram" },
  { id: "facebook", label: "Facebook" },
];

export type BridgeStatus = {
  shotloomProjectId: string | null;
  platform: ShotloomPlatform;
  tokenPresent: boolean;
};

export const SESSION_KEYS = {
  token: "shotloom_token",
  projectId: "shotloom_project_id",
  platform: "shotloom_platform",
} as const;

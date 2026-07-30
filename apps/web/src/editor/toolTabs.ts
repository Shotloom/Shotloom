/**
 * Tassonomia tool: stessi id di OpenCut classic (assets-panel-store),
 * ordine e ruolo adattati al prodotto Shotloom (auto prima, raffinamento dopo).
 * Vedi docs/editor-tools.md e ADR 0006.
 */

export const OPENCUT_TAB_KEYS = [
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

export type ToolTab = (typeof OPENCUT_TAB_KEYS)[number];

/** Ordine UI Shotloom — non quello di OpenCut. */
export const SHOTLOOM_TAB_ORDER: ToolTab[] = [
  "media",
  "captions",
  "settings",
  "effects",
  "transitions",
  "text",
  "stickers",
  "sounds",
  "adjustment",
];

export type ToolRole = "shotloom" | "refine";

export type ToolMeta = {
  id: ToolTab;
  label: string;
  /** Lettera/abbrev nella rail (niente dipendenza Hugeicons in v1). */
  glyph: string;
  role: ToolRole;
  /** Cosa fa in Shotloom (tooltip / stub). */
  shotloom: string;
  /** Controparte OpenCut classic. */
  opencut: string;
};

export const TOOL_META: Record<ToolTab, ToolMeta> = {
  media: {
    id: "media",
    label: "Media",
    glyph: "M",
    role: "shotloom",
    shotloom: "Camere e ingest multicam — input della pipeline automatica",
    opencut: "Media library / assets",
  },
  captions: {
    id: "captions",
    label: "Captions",
    glyph: "Cc",
    role: "shotloom",
    shotloom: "Sottotitoli ASR, burn-in, traduzione e caption AI per piattaforma",
    opencut: "Captions / subtitles assets",
  },
  settings: {
    id: "settings",
    label: "Settings",
    glyph: "⚙",
    role: "shotloom",
    shotloom: "Lingua, audio, ritmo, ruoli cam e passi pipeline",
    opencut: "Project settings (background, ecc.)",
  },
  effects: {
    id: "effects",
    label: "Effects",
    glyph: "Fx",
    role: "refine",
    shotloom: "Raffinamento post-montaggio automatico",
    opencut: "Effects registry + drag sulla timeline",
  },
  transitions: {
    id: "transitions",
    label: "Transitions",
    glyph: "Tr",
    role: "refine",
    shotloom: "Transizioni tra clip (dopo rough cut AI)",
    opencut: "Transitions view (classic: coming soon)",
  },
  text: {
    id: "text",
    label: "Text",
    glyph: "T",
    role: "refine",
    shotloom: "Titoli/overlay manuali — non sostituisce i caption ASR",
    opencut: "Text assets",
  },
  stickers: {
    id: "stickers",
    label: "Stickers",
    glyph: "★",
    role: "refine",
    shotloom: "Sticker/emoji per social — secondario rispetto al multicam",
    opencut: "Stickers assets",
  },
  sounds: {
    id: "sounds",
    label: "Sounds",
    glyph: "♪",
    role: "refine",
    shotloom: "Musiche/SFX — l’audio primario resta dalla pipeline cam",
    opencut: "Sounds assets",
  },
  adjustment: {
    id: "adjustment",
    label: "Adjustment",
    glyph: "≡",
    role: "refine",
    shotloom: "Color/grade sul programma già montato",
    opencut: "Adjustment view (classic: coming soon)",
  },
};

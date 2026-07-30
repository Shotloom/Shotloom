/** Stato raffinamento OpenCut-like in Shotloom (locale UI, non rompe pipeline). */

export type EffectId = "blur" | "vignette" | "sharpen" | "grain";

export type EffectDef = {
  id: EffectId;
  name: string;
  /** CSS filter fragment at intensity 0..100 */
  css: (intensity: number) => string;
};

/** Catalogo effetti portabile (OpenCut ha Blur; altri sono CSS-preview equivalenti). */
export const EFFECT_CATALOG: EffectDef[] = [
  {
    id: "blur",
    name: "Blur",
    css: (i) => `blur(${(i / 100) * 8}px)`,
  },
  {
    id: "vignette",
    name: "Vignette",
    css: (i) => `brightness(${1 - (i / 100) * 0.35})`,
  },
  {
    id: "sharpen",
    name: "Sharpen",
    css: (i) => `contrast(${1 + (i / 100) * 0.4})`,
  },
  {
    id: "grain",
    name: "Grain",
    css: (i) => `contrast(${1 + (i / 100) * 0.15}) saturate(${1 - (i / 100) * 0.2})`,
  },
];

export type StickerId = "flag-it" | "flag-us" | "shape-circle" | "shape-star" | "emoji-fire" | "emoji-ok";

export type StickerDef = { id: StickerId; label: string; glyph: string };

export const STICKER_CATALOG: StickerDef[] = [
  { id: "flag-it", label: "Italy", glyph: "🇮🇹" },
  { id: "flag-us", label: "USA", glyph: "🇺🇸" },
  { id: "shape-circle", label: "Circle", glyph: "●" },
  { id: "shape-star", label: "Star", glyph: "★" },
  { id: "emoji-fire", label: "Fire", glyph: "🔥" },
  { id: "emoji-ok", label: "OK", glyph: "👌" },
];

export type TransitionId = "cut" | "crossfade" | "fade_black" | "dip";

export type TransitionDef = { id: TransitionId; name: string; note: string };

/** OpenCut classic: transitions coming soon — qui UI reale, apply = preferenza locale. */
export const TRANSITION_CATALOG: TransitionDef[] = [
  { id: "cut", name: "Cut", note: "Default Shotloom (hard cut)" },
  { id: "crossfade", name: "Crossfade", note: "Preview intent — export in porting" },
  { id: "fade_black", name: "Fade black", note: "Preview intent — export in porting" },
  { id: "dip", name: "Dip to color", note: "Preview intent — export in porting" },
];

export type AdjustmentState = {
  brightness: number; // -50..50
  contrast: number;
  saturation: number;
};

export const DEFAULT_ADJUSTMENT: AdjustmentState = {
  brightness: 0,
  contrast: 0,
  saturation: 0,
};

export type ActiveEffect = { id: EffectId; intensity: number };

export type RefineState = {
  effects: ActiveEffect[];
  stickers: StickerId[];
  transition: TransitionId;
  adjustment: AdjustmentState;
  /** Titolo overlay preview (OpenCut Default text). */
  titleText: string;
  keyframes: import("./keyframes").EffectKeyframe[];
};

export const DEFAULT_REFINE: RefineState = {
  effects: [],
  stickers: [],
  transition: "cut",
  adjustment: { ...DEFAULT_ADJUSTMENT },
  titleText: "",
  keyframes: [],
};

export function refineToCssFilter(state: RefineState): string {
  const parts: string[] = [];
  const a = state.adjustment;
  if (a.brightness) parts.push(`brightness(${1 + a.brightness / 100})`);
  if (a.contrast) parts.push(`contrast(${1 + a.contrast / 100})`);
  if (a.saturation) parts.push(`saturate(${1 + a.saturation / 100})`);
  for (const e of state.effects) {
    const def = EFFECT_CATALOG.find((x) => x.id === e.id);
    if (def) parts.push(def.css(e.intensity));
  }
  return parts.length ? parts.join(" ") : "none";
}

export function toggleEffect(state: RefineState, id: EffectId): RefineState {
  const exists = state.effects.find((e) => e.id === id);
  if (exists) {
    return { ...state, effects: state.effects.filter((e) => e.id !== id) };
  }
  return { ...state, effects: [...state.effects, { id, intensity: 35 }] };
}

export function toggleSticker(state: RefineState, id: StickerId): RefineState {
  if (state.stickers.includes(id)) {
    return { ...state, stickers: state.stickers.filter((s) => s !== id) };
  }
  return { ...state, stickers: [...state.stickers, id] };
}

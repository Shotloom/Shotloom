import type { Camera } from "../../../../packages/shared/typescript/project";
import type { Clip } from "../../../../packages/shared/typescript/timeline";
import type { RefineState } from "../editor/refineCatalog";
import { MasksTool } from "./tools/MasksTool";

/** Properties panel (OpenCut) — clip Shotloom + refine attivo. */

export function Inspector({
  clip,
  cameras,
  onSwap,
  onLock,
  refine,
  maskId = "none",
  onMask,
  previewSpeed = 1,
  onPreviewSpeed,
  opacity = 1,
  onOpacity,
  blendMode = "normal",
  onBlendMode,
}: {
  clip: Clip | null;
  cameras: Camera[];
  onSwap: (camId: string) => void;
  onLock: (locked: boolean) => void;
  refine?: RefineState;
  maskId?: string;
  onMask?: (id: string) => void;
  previewSpeed?: number;
  onPreviewSpeed?: (v: number) => void;
  opacity?: number;
  onOpacity?: (v: number) => void;
  blendMode?: string;
  onBlendMode?: (v: string) => void;
}) {
  if (!clip) {
    return (
      <div className="inspector properties-panel">
        <h2>Properties</h2>
        <div className="empty">
          <p className="hint">Nessuna clip selezionata — clicca un blocco nella timeline.</p>
        </div>
        {refine && <RefineSummary refine={refine} />}
        {onMask && <MasksTool maskId={maskId} onChange={onMask} />}
      </div>
    );
  }
  const dur = clip.src_out_ms - clip.src_in_ms;
  return (
    <div className="inspector properties-panel">
      <h2>Properties</h2>
      <div className="prop-tabs" role="tablist" aria-label="proprietà clip">
        <span className="prop-tab active" role="tab" aria-selected>
          Clip
        </span>
      </div>
      <div className="field">
        <label>Camera</label>
        <select value={clip.camera_id} onChange={(e) => onSwap(e.target.value)}>
          {cameras.map((c) => (
            <option key={c.id} value={c.id}>
              {c.id} — {c.label}
            </option>
          ))}
        </select>
      </div>
      <div className="field">
        <label>
          <input
            type="checkbox"
            checked={clip.meta?.user_locked ?? false}
            onChange={(e) => onLock(e.target.checked)}
          />{" "}
          Blocca (l&apos;AI non la sovrascrive)
        </label>
      </div>
      <dl className="kv">
        <dt>sorgente</dt>
        <dd>
          {clip.src_in_ms} → {clip.src_out_ms} ms
        </dd>
        <dt>durata</dt>
        <dd>{Math.round(dur / 100) / 10}s</dd>
        <dt>timeline</dt>
        <dd>
          {clip.timeline_in_ms} → {clip.timeline_out_ms} ms
        </dd>
      </dl>
      {clip.meta?.reason && (
        <div className="reason">
          <small className="hint">perché l&apos;AI ha scelto questa cam</small>
          <p>{clip.meta.reason}</p>
        </div>
      )}
      {refine && <RefineSummary refine={refine} />}
      {onPreviewSpeed && (
        <label className="tool-field">
          Speed (preview) {previewSpeed.toFixed(2)}x
          <input
            type="range"
            min={0.5}
            max={2}
            step={0.05}
            value={previewSpeed}
            onChange={(e) => onPreviewSpeed(Number(e.target.value))}
          />
        </label>
      )}
      {onOpacity && (
        <label className="tool-field">
          Opacity {Math.round(opacity * 100)}%
          <input
            type="range"
            min={0}
            max={1}
            step={0.01}
            value={opacity}
            onChange={(e) => onOpacity(Number(e.target.value))}
          />
        </label>
      )}
      {onBlendMode && (
        <label className="tool-field">
          Blend
          <select value={blendMode} onChange={(e) => onBlendMode(e.target.value)}>
            {["normal", "multiply", "screen", "overlay", "darken", "lighten", "soft-light"].map(
              (m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ),
            )}
          </select>
        </label>
      )}
      {onMask && <MasksTool maskId={maskId} onChange={onMask} />}
    </div>
  );
}

function RefineSummary({ refine }: { refine: RefineState }) {
  return (
    <div className="refine-summary">
      <h3>Refine (preview)</h3>
      <dl className="kv">
        <dt>effects</dt>
        <dd>{refine.effects.map((e) => e.id).join(", ") || "—"}</dd>
        <dt>transition</dt>
        <dd>{refine.transition}</dd>
        <dt>stickers</dt>
        <dd>{refine.stickers.length || "—"}</dd>
        <dt>text</dt>
        <dd>{refine.titleText || "—"}</dd>
      </dl>
    </div>
  );
}

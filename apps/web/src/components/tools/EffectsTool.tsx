import {
  EFFECT_CATALOG,
  type EffectId,
  type RefineState,
  toggleEffect,
} from "../../editor/refineCatalog";
import { upsertKeyframe } from "../../editor/keyframes";
import { KeyframeGraph } from "../KeyframeGraph";

export function EffectsTool({
  refine,
  onChange,
  playheadMs = 0,
  durationMs = 10000,
  onSeek,
}: {
  refine: RefineState;
  onChange: (next: RefineState) => void;
  playheadMs?: number;
  durationMs?: number;
  onSeek?: (ms: number) => void;
}) {
  return (
    <div className="tool-panel">
      <header className="tool-panel-head">
        <h2>Effects</h2>
        <p className="hint">
          Da OpenCut → Shotloom: catalogo + keyframe + mini graph. Preview CSS; export burn TBD.
        </p>
      </header>
      <div className="asset-grid">
        {EFFECT_CATALOG.map((fx) => {
          const active = refine.effects.some((e) => e.id === fx.id);
          const intensity = refine.effects.find((e) => e.id === fx.id)?.intensity ?? 35;
          return (
            <div key={fx.id} className={`asset-card ${active ? "on" : ""}`}>
              <button
                type="button"
                className="asset-thumb"
                onClick={() => onChange(toggleEffect(refine, fx.id as EffectId))}
                title={fx.name}
              >
                <span className="asset-thumb-label">{fx.name}</span>
              </button>
              {active && (
                <>
                  <label className="asset-slider">
                    <span>Intensity</span>
                    <input
                      type="range"
                      min={0}
                      max={100}
                      value={intensity}
                      onChange={(e) => {
                        const v = Number(e.target.value);
                        onChange({
                          ...refine,
                          effects: refine.effects.map((x) =>
                            x.id === fx.id ? { ...x, intensity: v } : x,
                          ),
                        });
                      }}
                    />
                  </label>
                  <button
                    type="button"
                    className="ghost"
                    onClick={() =>
                      onChange({
                        ...refine,
                        keyframes: upsertKeyframe(
                          refine.keyframes,
                          fx.id as EffectId,
                          playheadMs,
                          intensity,
                        ),
                      })
                    }
                    title="Aggiungi keyframe al playhead"
                  >
                    ◆ Key @ {Math.round(playheadMs / 100) / 10}s
                  </button>
                  <KeyframeGraph
                    effectId={fx.id as EffectId}
                    keyframes={refine.keyframes}
                    playheadMs={playheadMs}
                    durationMs={durationMs}
                    onSeek={onSeek}
                  />
                </>
              )}
            </div>
          );
        })}
      </div>
      {refine.keyframes.length > 0 && (
        <p className="hint">{refine.keyframes.length} keyframe</p>
      )}
    </div>
  );
}

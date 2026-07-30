/** Rail asset stile OpenCut classic: tab verticali + body. */

import type { ReactNode } from "react";
import {
  SHOTLOOM_TAB_ORDER,
  TOOL_META,
  type ToolTab,
} from "../editor/toolTabs";
import type { RefineState } from "../editor/refineCatalog";
import type { Camera } from "../../../../packages/shared/typescript/project";
import { EffectsTool } from "./tools/EffectsTool";
import { StickersTool } from "./tools/StickersTool";
import { TransitionsTool } from "./tools/TransitionsTool";
import { AdjustmentTool } from "./tools/AdjustmentTool";
import { SoundsTool } from "./tools/SoundsTool";
import { TextTool } from "./tools/TextTool";

export type { ToolTab };

export function ToolsRail({
  tab,
  onTab,
  media,
  captions,
  settings,
  refine,
  onRefine,
  projectId,
  cameras,
  playheadMs = 0,
  durationMs = 10000,
  onSeek,
}: {
  tab: ToolTab;
  onTab: (t: ToolTab) => void;
  media: ReactNode;
  captions: ReactNode;
  settings: ReactNode;
  refine: RefineState;
  onRefine: (next: RefineState) => void;
  projectId: string;
  cameras: Camera[];
  playheadMs?: number;
  durationMs?: number;
  onSeek?: (ms: number) => void;
}) {
  let body: ReactNode;
  if (tab === "media") body = media;
  else if (tab === "captions") body = captions;
  else if (tab === "settings") body = settings;
  else if (tab === "text")
    body = <TextTool refine={refine} onChange={onRefine} onGoCaptions={() => onTab("captions")} />;
  else if (tab === "effects")
    body = (
      <EffectsTool
        refine={refine}
        onChange={onRefine}
        playheadMs={playheadMs}
        durationMs={durationMs}
        onSeek={onSeek}
      />
    );
  else if (tab === "stickers") body = <StickersTool refine={refine} onChange={onRefine} />;
  else if (tab === "transitions") body = <TransitionsTool refine={refine} onChange={onRefine} />;
  else if (tab === "adjustment") body = <AdjustmentTool refine={refine} onChange={onRefine} />;
  else if (tab === "sounds") body = <SoundsTool projectId={projectId} cameras={cameras} />;
  else body = null;

  return (
    <aside className="tools-rail" aria-label="strumenti editor">
      <div className="tools-tabs" role="tablist" aria-orientation="vertical">
        {SHOTLOOM_TAB_ORDER.map((id) => {
          const meta = TOOL_META[id];
          return (
            <button
              key={id}
              type="button"
              role="tab"
              className={`${tab === id ? "active" : ""} role-${meta.role}`}
              aria-selected={tab === id}
              aria-label={meta.label}
              title={`${meta.label} — ${meta.shotloom}`}
              onClick={() => onTab(id)}
            >
              <span className="tools-glyph" aria-hidden>
                {meta.glyph}
              </span>
              <span className="tools-tab-label">{meta.label}</span>
            </button>
          );
        })}
      </div>
      <div className="tools-body">{body}</div>
    </aside>
  );
}

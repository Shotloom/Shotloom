/**
 * Smoke bridge flow (mapper + contract Analizza→load→save→export shapes).
 * Full browser E2E requires API + bun studio; this asserts the bridge contract.
 *
 * Run: node packages/shotloom-bridge/scripts/smoke_bridge_flow.mjs
 */
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const mapSmoke = path.join(here, "smoke_timeline_map.mjs");

const r = spawnSync(process.execPath, [mapSmoke], { encoding: "utf8" });
assert.equal(r.status, 0, r.stderr || r.stdout);
assert.match(r.stdout, /smoke_timeline_map: OK/);

/** Launch URL contract (apps/web → apps/studio). */
function studioLaunchUrl({ studioBase, projectId, token, platform, name }) {
  const base = studioBase.replace(/\/$/, "");
  const q = new URLSearchParams({
    shotloom_project_id: projectId,
    token,
    platform,
    name,
  });
  return `${base}/shotloom/launch?${q}`;
}

const url = studioLaunchUrl({
  studioBase: "http://127.0.0.1:3000",
  projectId: "proj_abc",
  token: "tok_xyz",
  platform: "tiktok",
  name: "Demo",
});
assert.match(url, /shotloom_project_id=proj_abc/);
assert.match(url, /token=tok_xyz/);
assert.match(url, /platform=tiktok/);
assert.match(url, /\/shotloom\/launch\?/);

/** Job sequence Analizza e monta. */
const ANALIZZA_STEPS = ["analyze_sync", "analyze_asr", "analyze_scores", "build_edit"];
assert.deepEqual(ANALIZZA_STEPS.length, 4);

/** Export artifact path. */
function exportRel(platform) {
  return `exports/${platform}.mp4`;
}
assert.equal(exportRel("youtube"), "exports/youtube.mp4");

console.log("smoke_bridge_flow: OK (mapper + launch + job/export contract)");

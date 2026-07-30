/**
 * Bridge runtime Shotloom dentro OpenCut studio.
 */

export {
	OPENCUT_ASSET_TABS,
	SHOTLOOM_PRIMARY_ACTIONS,
	SHOTLOOM_PLATFORMS,
	createShotloomApi,
	getShotloomToken,
	setShotloomToken,
	getShotloomProjectId,
	setShotloomProjectId,
	getShotloomPlatform,
	setShotloomPlatform,
	runAnalizzaEMonta,
	waitJobWs,
	type BridgeStatus,
	type ShotloomJobType,
	type ShotloomPlatform,
} from "@shotloom/bridge";

export {
	CANVAS_BY_PLATFORM,
	loadShotloomTimelineIntoEditor,
	loadShotloomPlatformsIntoEditor,
	switchToPlatformScene,
	saveEditorTimelineToShotloom,
} from "./opencut-apply";

/*
**	Command & Conquer Generals Zero Hour(tm) — GeneralsAP
**	In-game PopTracker-style Archipelago Logic Map (Shell + F9 Mid-Mission Overlay)
**
**	Single-source-of-truth consumer: reads Logic-Map-State.json produced by
**	GeneralsAPBridge (C# mirror of vendor/.../ap_logic_v2.py, 0-mismatch parity),
**	overlays instantaneous local completion & live mid-mission camp HP telemetry,
**	and emits Logic-Map-Requests.json for What-If simulation & AP CreateHints.
**
**	Visual styling hot-reloads from Data/Archipelago/UI/ap_logic_map_theme.json
**	(auto-checked every ~1s or immediately via F5).
*/

#include "PreRTS.h"

#include "GameClient/APLogicMapView.h"

#include "Common/FileSystem.h"
#include "Common/GameEngine.h"
#include "Common/GlobalData.h"
#include "Common/NameKeyGenerator.h"
#include "Common/Player.h"
#include "Common/PlayerList.h"
#include "Common/PlayerTemplate.h"
#include "Common/Radar.h"
#include "Common/ThingFactory.h"
#include "Common/ThingTemplate.h"

#include "GameClient/CampaignManager.h"
#include "GameClient/ChallengeGenerals.h"
#include "GameClient/Color.h"
#include "GameClient/Display.h"
#include "GameClient/DisplayString.h"
#include "GameClient/DisplayStringManager.h"
#include "GameClient/GameClient.h"
#include "GameClient/GameFont.h"
#include "GameClient/GameWindow.h"
#include "GameClient/GameWindowManager.h"
#include "GameClient/GUICallbacks.h"
#include "GameClient/Image.h"
#include "GameClient/KeyDefs.h"
#include "GameClient/Mouse.h"
#include "GameClient/Shell.h"
#include "GameClient/View.h"
#include "GameClient/WindowLayout.h"

#include "GameClient/InGameUI.h"
#include "GameLogic/APMapNames.h"
#include "GameLogic/ArchipelagoJson.h"
#include "GameLogic/ArchipelagoSlotData.h"
#include "GameLogic/ArchipelagoState.h"
#include "GameLogic/GameLogic.h"
#include "GameLogic/TerrainLogic.h"
#include "GameLogic/UnlockableCheckSpawner.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>

#ifdef _WIN32
#include <windows.h>
#endif

namespace
{
using ArchipelagoJson::JsonParser;
using ArchipelagoJson::JsonValue;

static constexpr Real kPi = 3.14159265358979323846f;
static constexpr Int kMapCount = 8;

static const char* const kMapOrder[kMapCount] = {
	"air_force", "laser", "superweapon", "tank",
	"nuke", "stealth", "toxin", "boss"
};

static const char* const kMapShortCodes[kMapCount] = {
	"AirForce", "Laser", "SuperWep", "Tank",
	"Nuke", "Stealth", "Toxin", "Boss"
};

static const char* const kMapDefaultLabels[kMapCount] = {
	"Air Force General", "Laser General", "Superweapons General", "Tank General",
	"Nuke General", "Stealth General", "Toxin General", "General Leang (Boss)"
};

struct DefaultMapGeom
{
	Int width;
	Int height;
	Real startX;
	Real startY;
	Real enemyX;
	Real enemyY;
	Int waterBarrierY;
};

static const DefaultMapGeom kDefaultGeom[kMapCount] = {
	{ 2190, 2840,  400.0f,  420.0f, 1790.0f, 2400.0f,   -1 }, // air_force
	{ 2790, 3390,  460.0f,  460.0f, 2240.0f, 2900.0f,   -1 }, // laser
	{ 2490, 2990,  500.0f,  480.0f, 2031.0f, 2390.0f, 1340 }, // superweapon
	{ 3990, 2990,  520.0f,  540.0f, 3420.0f, 2450.0f,   -1 }, // tank
	{ 2490, 3490,  460.0f,  440.0f, 2183.0f, 3170.0f,   -1 }, // nuke
	{ 2990, 2190, 2480.0f,  520.0f,  500.0f, 1650.0f,   -1 }, // stealth (E->W)
	{ 2390, 2990,  460.0f,  440.0f, 1920.0f, 2500.0f,   -1 }, // toxin
	{ 2740, 3990,  560.0f,  420.0f, 1370.0f, 3480.0f,   -1 }, // boss
};

static const char* const kGeneralKeys[9] = {
	"air_force", "laser", "superweapon",
	"tank", "infantry", "nuke",
	"toxin", "demolition", "stealth"
};

static const char* const kGeneralShort[9] = {
	"AirForce", "Laser", "SuperWep",
	"Tank", "Infantry", "Nuke",
	"Toxin", "Demo", "Stealth"
};

static Int generalIndexFromKey(const std::string& key)
{
	for (Int i = 0; i < 9; ++i)
	{
		if (key == kGeneralKeys[i])
			return i;
	}
	return -1;
}

static std::string generalKeyFromTemplateName(const AsciiString& tmpl)
{
	if (tmpl.compareNoCase("FactionAmericaAirForceGeneral") == 0) return "air_force";
	if (tmpl.compareNoCase("FactionAmericaLaserGeneral") == 0) return "laser";
	if (tmpl.compareNoCase("FactionAmericaSuperWeaponGeneral") == 0) return "superweapon";
	if (tmpl.compareNoCase("FactionChinaTankGeneral") == 0) return "tank";
	if (tmpl.compareNoCase("FactionChinaInfantryGeneral") == 0) return "infantry";
	if (tmpl.compareNoCase("FactionChinaNukeGeneral") == 0) return "nuke";
	if (tmpl.compareNoCase("FactionGLAToxinGeneral") == 0) return "toxin";
	if (tmpl.compareNoCase("FactionGLADemolitionGeneral") == 0) return "demolition";
	if (tmpl.compareNoCase("FactionGLAStealthGeneral") == 0) return "stealth";
	return "";
}

static std::string generalShortLabel(const std::string& key)
{
	Int idx = generalIndexFromKey(key);
	if (idx >= 0) return kGeneralShort[idx];
	return key.empty() ? "BEST" : key;
}

static Int mapIndexFromKey(const std::string& key)
{
	for (Int i = 0; i < kMapCount; ++i)
	{
		if (key == kMapOrder[i]) return i;
	}
	return -1;
}

static std::string mapShortLabel(const std::string& key)
{
	Int idx = mapIndexFromKey(key);
	return idx >= 0 ? kMapShortCodes[idx] : key;
}

// -----------------------------------------------------------------------------
// Theme (hot-reloadable via Data/Archipelago/UI/ap_logic_map_theme.json)
// -----------------------------------------------------------------------------
struct RGBA
{
	UnsignedByte r, g, b, a;
	Color toColor() const { return GameMakeColor(r, g, b, a); }
	Color withAlpha(UnsignedByte newA) const { return GameMakeColor(r, g, b, newA); }
};

struct LogicMapTheme
{
	std::string themeName = "Zero Hour Classic Remastered (v11)";
	std::string title = "AP LOGIC MAP";
	std::string subtitleShell = "";
	std::string subtitleOverlay = "PAUSED  [F9]";
	std::string whatIfBannerPrefix = "WHAT-IF";
	std::string waterBarrierLabel = "WATER CROSS";

	std::string fontFamily = "Segoe UI";
	std::string titleFontFamily = "Segoe UI";
	std::string headingFontFamily = "Segoe UI";
	Real fontScale = 1.0f;
	Int minFontPx = 10;
	Int titlePt1080 = 24;
	Int headingPt1080 = 19;
	Int bodyPt1080 = 16;
	Int smallPt1080 = 14;
	Int microPt1080 = 12;

	Int outerMarginPx1080 = 28;
	Int headerHeightPx1080 = 78;
	Int generalStripHeightPx1080 = 0;
	Int whatIfBarHeightPx1080 = 0;
	Int panelGapPx1080 = 12;
	Real inspectorWidthFraction = 0.42f;
	Int cardGapPx1080 = 10;
	Real borderWidth = 2.0f;
	Int accentStripeHeight = 0;
	Int cornerTickLength = 14;
	Int chamferPx1080 = 8;
	Int chamferSmallPx1080 = 4;
	Int glintLengthPx1080 = 0;

	Int overviewRadiusPx1080 = 9;
	Int mapBaseRadiusPx1080 = 21;
	Int mapSelectedRadiusPx1080 = 27;
	Int ringSegments = 40;
	Int unitPipSizePx1080 = 8;
	Int unitPipGapPx1080 = 3;
	Bool showLeashRingsByDefault = TRUE;
	Bool showLabelsOnMap = FALSE;
	Bool showUnitPipsOnMap = TRUE;

	RGBA backdropShell{ 4, 6, 9, 44 };
	RGBA backdropOverlay{ 4, 6, 9, 64 };
	RGBA panelBg{ 10, 13, 18, 198 };
	RGBA panelBgAlt{ 12, 16, 22, 172 };
	RGBA panelHeaderBg{ 9, 12, 17, 208 };
	RGBA panelBorder{ 102, 118, 140, 215 };
	RGBA panelBorderStrong{ 152, 172, 198, 240 };
	RGBA cornerTick{ 220, 242, 128, 255 };
	RGBA mapFrameBg{ 6, 8, 12, 152 };
	RGBA textPrimary{ 228, 234, 242, 255 };
	RGBA textSecondary{ 192, 202, 216, 255 };
	RGBA textMuted{ 154, 166, 184, 255 };
	RGBA textShadow{ 0, 0, 0, 205 };
	RGBA tabBg{ 16, 20, 28, 146 };
	RGBA tabBgActive{ 38, 56, 92, 172 };
	RGBA tabBorderActive{ 152, 176, 208, 242 };
	RGBA buttonBg{ 18, 22, 30, 150 };
	RGBA buttonBgHover{ 40, 58, 96, 176 };
	RGBA buttonLaunchBg{ 22, 58, 38, 162 };
	RGBA buttonLaunchHover{ 30, 82, 52, 192 };
	RGBA buttonDisabledBg{ 12, 15, 20, 108 };
	RGBA buttonDangerBg{ 78, 30, 34, 162 };
	RGBA stateGreenStrong{ 94, 238, 138, 255 };
	RGBA stateGreen{ 146, 216, 80, 255 };
	RGBA stateYellow{ 244, 200, 66, 255 };
	RGBA stateRed{ 238, 96, 92, 255 };
	RGBA stateClearedConfirmed{ 138, 154, 170, 245 };
	RGBA stateClearedSaved{ 80, 176, 168, 235 };
	RGBA stateUnknown{ 138, 146, 160, 220 };
	RGBA hintProgression{ 180, 156, 236, 255 };
	RGBA hintUseful{ 130, 158, 240, 255 };
	RGBA hintFiller{ 112, 216, 222, 255 };
	RGBA hintTrap{ 246, 126, 168, 255 };
	RGBA whatIfBorder{ 240, 176, 66, 255 };
	RGBA whatIfAddBg{ 58, 44, 18, 224 };
	RGBA whatIfRemoveBg{ 68, 26, 30, 224 };
	RGBA whatIfFlipRing{ 250, 230, 168, 255 };
	RGBA waterTint{ 54, 136, 174, 34 };
	RGBA waterLine{ 108, 208, 236, 232 };
	RGBA factionUSA{ 100, 150, 224, 255 };
	RGBA factionChina{ 222, 96, 82, 255 };
	RGBA factionGLA{ 208, 180, 84, 255 };
	RGBA factionBoss{ 214, 186, 128, 255 };
	RGBA bossPrismStops[4]{
		{ 102, 162, 218, 245 },
		{ 216, 104, 98, 245 },
		{ 218, 184, 96, 245 },
		{ 148, 136, 214, 245 },
	};
	RGBA bossPanelTint{ 14, 14, 20, 212 };
	RGBA bossUnlockedGlow{ 128, 232, 168, 220 };
	RGBA bossSealParticle{ 106, 168, 236, 255 };
	RGBA bossSealNuke{ 228, 106, 96, 255 };
	RGBA bossSealScud{ 222, 188, 92, 255 };
	RGBA bossSealRebuilding{ 250, 178, 66, 255 };
	RGBA bossSealBroken{ 96, 108, 124, 190 };
	RGBA playerMarker{ 98, 192, 242, 255 };
	RGBA enemyMarker{ 164, 34, 46, 240 };
	RGBA ringSpawn{ 245, 248, 252, 175 };
	RGBA ringDefend{ 174, 196, 228, 148 };
	RGBA ringChase{ 150, 166, 190, 92 };
	RGBA cashBarBg{ 11, 14, 20, 232 };
	RGBA cashBarFill{ 84, 204, 128, 255 };
	RGBA cashBarSimFill{ 240, 176, 66, 255 };
	RGBA cashBarNotch{ 232, 236, 242, 232 };
	RGBA pinHalo{ 4, 6, 10, 245 };
	RGBA pinRim{ 232, 238, 246, 255 };
	RGBA pinGlyph{ 8, 11, 16, 255 };
	RGBA pinLockedFace{ 28, 13, 15, 245 };
	RGBA tagBg{ 10, 13, 19, 214 };
	RGBA gatePassBg{ 22, 54, 38, 132 };
	RGBA gateFailBg{ 44, 22, 25, 124 };
	RGBA zebraA{ 14, 18, 25, 108 };
	RGBA zebraB{ 18, 23, 32, 122 };
};

// -----------------------------------------------------------------------------
// Parsed Logic-Map-State.json structures
// -----------------------------------------------------------------------------
struct HintData
{
	Bool present = FALSE;
	std::string itemName;
	std::string receivingPlayer;
	Int flags = 0;
	Bool found = FALSE;
};

struct UnitCheckData
{
	std::string unitKey;
	Int apLocationId = 0;
	std::string runtimeKey;
	std::string tmpl;
	std::string displayName;
	std::vector<std::string> upgrades;
	std::string status; // unchecked | saved | confirmed
	HintData hint;
};

struct CounterInfo
{
	Bool present = FALSE;
	std::string tmpl;
	std::string displayName;
	Int code = 0;
	Real ratio = 0.0f;
	Bool passes = FALSE;
};

struct NearestUnlockInfo
{
	Bool present = FALSE;
	std::string item;
	std::string tmpl;
	std::string displayName;
	Int code = 0;
	Real ratio = 0.0f;
};

struct DefenderRowData
{
	std::string tmpl;
	std::string displayName;
	Int count = 1;
	std::vector<std::string> upgrades;
	CounterInfo bestCounter;
	NearestUnlockInfo nearestUnlock;
};

struct CampGenState
{
	std::string state; // green_strong | green | yellow | red
	std::string reason;
};

struct CampPairState
{
	std::string clearRuntimeKey;
	Int clearApLocationId = 0;
	std::string clearStatus; // unchecked | saved | confirmed
	HintData clearHint;
	std::vector<UnitCheckData> units;
};

struct CampData
{
	std::string clusterKey;
	std::string clusterId;
	std::string displayName;
	std::string tier; // easy | medium | hard
	std::string checkMode = "per_unit"; // per_unit | per_camp
	std::string clearRuntimeKey;
	Int clearApLocationId = 0;
	std::string clearStatus; // unchecked | saved | confirmed
	HintData clearHint;
	std::map<std::string, CampPairState> pairStates;
	Real x = 0.0f;
	Real y = 0.0f;
	Real radius = 140.0f;
	Real defendRadius = 375.0f;
	Real maxChaseRadius = 500.0f;
	Real hpMult = 2.5f;
	Real dmgMult = 1.0f;
	Int veterancyRank = 0;
	Bool offIsland = FALSE;
	std::string state;      // cleared_confirmed | cleared_saved | green_strong | green | yellow | red | unknown
	std::string logicState; // without cleared override
	Bool simFlipped = FALSE;
	std::string bestGeneral;
	std::string reason;
	std::map<std::string, CampGenState> stateByGeneral;
	Int total = 0;
	Int saved = 0;
	Int confirmed = 0;
	Int remaining = 0;
	Int hinted = 0;
	Int hintFlags = -1;
	std::vector<DefenderRowData> defenders;
	std::vector<UnitCheckData> units;
};

struct TechBuildingData
{
	std::string buildingKey;
	std::string runtimeKey;
	Int apLocationId = 0;
	std::string label;
	std::string tmpl;
	std::string safetyTier;
	Real x = 0.0f;
	Real y = 0.0f;
	Bool hasPosition = FALSE;
	Bool islandRestricted = FALSE;
	std::string status; // unchecked | saved | confirmed
	std::string logicState;
	std::string reason;
	std::map<std::string, CampGenState> stateByGeneral;
	HintData hint;
};

struct PerGeneralVictoryData
{
	std::string generalKey;
	Int apLocationId = 0;
	std::string runtimeKey;
	Bool cleared = FALSE;
	std::string status; // unchecked | saved | confirmed
	std::string logicState;
	std::string reason;
	HintData hint;
};

struct RouteData
{
	Bool legal = FALSE;
	Bool unlocked = FALSE;
	Bool entryAllowed = FALSE;
	Bool opening = FALSE;
	Bool hold = FALSE;
	Bool win = FALSE;
	Bool winHard = FALSE;
	Bool hasCaptureBuilding = FALSE;
	Bool hasCaptureBuildingKnown = FALSE;
	Bool hasWaterCross = FALSE;
	Bool hasWaterCrossCamp = FALSE;
	Int cashOpen = 3500;
	Int cashHold = 5000;
	Int cashWin = 6000;
	std::vector<std::string> pillars;
	std::vector<std::string> missingOpening;
	std::vector<std::string> missingHold;
	std::vector<std::string> missingWin;
};

struct MapData
{
	std::string mapKey;
	std::string mapLeaf;
	std::string label;
	std::string mappedImage;
	Int worldWidth = 3000;
	Int worldHeight = 3000;
	Real playerStartX = 400.0f;
	Real playerStartY = 400.0f;
	Real enemyBaseX = 2400.0f;
	Real enemyBaseY = 2400.0f;
	Int waterBarrierY = -1;
	Int bridgeCount = 0;
	Bool entryAllowed = FALSE;
	std::string entryReason;
	std::string bestGeneral;
	Int victoryLocationId = 0;
	std::string victoryRuntimeKey;
	std::string victoryStatus;
	HintData victoryHint;
	Int countTotal = 0;
	Int countCleared = 0;
	Int countInLogic = 0;
	Int countYellow = 0;
	Int countHinted = 0;
	std::map<std::string, RouteData> routes;
	struct CoalitionRouteData
	{
		Bool present = FALSE;
		Bool legal = FALSE;
		Bool entryAllowed = FALSE;
		Bool opening = FALSE;
		Bool hold = FALSE;
		Bool win = FALSE;
		Bool winHard = FALSE;
		Int cash = 0;
		Int holdEconomyCredit = 0;
		Int winEconomyCredit = 0;
		Int cashOpen = 3500;
		Int cashHold = 7500;
		Int cashWin = 8500;
		std::vector<std::string> unlockedGenerals;
		std::vector<std::string> pillars;
		std::map<std::string, std::vector<std::string>> attribution;
		std::map<std::string, std::vector<std::string>> pillarAttribution;
	} coalitionRoute;
	std::vector<CampData> camps;
	std::vector<TechBuildingData> techBuildings;
	std::vector<PerGeneralVictoryData> perGeneralVictories;
};

struct TrackableItemData
{
	std::string name;
	std::string shortLabel;
	std::string category; // facility | unit | upgrade | general | entry | medal | economy
	Int realCount = 0;
	Int simCount = 0;
};

struct NextBestUnlockData
{
	std::string itemName;
	Int checksOpened = 0;
	std::vector<std::string> gatesOpened;
};

struct LogicMapSnapshot
{
	Bool loadedFromBridge = FALSE;
	Bool loadedFromSlotFallback = FALSE;
	Bool identityMismatch = FALSE;
	Int64 updatedAtUnix = 0;
	std::string seedId;
	std::string slotName;
	std::string logicComfort = "standard";
	std::string activeComfort = "standard";
	std::string unitUnlockMode = "grouped";
	std::string promotionMode = "earned";
	std::string upgradeScope = "shared";
	std::string entryMode = "shared";
	std::string campCheckGranularity = "per_unit";
	Bool pairSpecificCamps = FALSE;
	Bool techBuildingChecksEnabled = FALSE;
	Bool perGeneralVictoriesEnabled = FALSE;
	Int effectiveCash = 5000;
	Int realCash = 5000;
	Int cashStep = 500;
	Int cashCopiesOwned = 0;
	Int cashCopiesMax = 20;
	Int hintPoints = 0;
	Int hintCost = 0;
	std::vector<std::string> medalsOwned;
	Int medalsRequired = 7;
	std::vector<std::string> enabledGenerals;
	std::vector<std::string> unlockedGenerals;
	Int totalChecks = 0;
	Int totalCleared = 0;
	Int totalConfirmed = 0;
	Int totalInLogic = 0;
	Int totalYellow = 0;
	Int totalHinted = 0;

	Int whatIfAckRequestId = 0;
	Bool whatIfActive = FALSE;
	Int whatIfChecksDelta = 0;
	std::vector<std::string> whatIfHoldsOpened;
	std::vector<std::string> whatIfWinsOpened;

	std::vector<NextBestUnlockData> nextBest;
	std::vector<TrackableItemData> items;
	std::map<std::string, MapData> maps;
};

struct Point2F
{
	Real x = 0.0f;
	Real y = 0.0f;
};

struct BridgeSpan
{
	Real x0 = 0.0f;
	Real y0 = 0.0f;
	Real x1 = 0.0f;
	Real y1 = 0.0f;
};

struct MapGeomExtras
{
	Int borderSize = 70;
	std::vector<Point2F> supplyDocks;
	std::vector<Point2F> oilDerricks;
	std::vector<BridgeSpan> bridges;
};

enum InspectKind
{
	INSPECT_NONE = 0,
	INSPECT_MAP_SUMMARY,
	INSPECT_CAMP,
	INSPECT_ENEMY_HQ,
	INSPECT_PLAYER_START,
	INSPECT_WATER_BARRIER,
	INSPECT_GATE,          // intArg = 0(OPENING), 1(HOLD), 2(WIN); strArg = mapKey
	INSPECT_PILLAR,        // intArg = 0(siege), 1(heavy_tech), 2(strike_air), 3(superweapon), 4(water); strArg = mapKey
	INSPECT_SUPPLY_DOCK,   // intArg = dock index; strArg = mapKey
	INSPECT_OIL_DERRICK,   // intArg = derrick index; strArg = mapKey
	INSPECT_BRIDGE,        // intArg = bridge index; strArg = mapKey
	INSPECT_ITEM,          // strArg = itemName
	INSPECT_MEDAL,         // strArg = mapKey
	INSPECT_BOSS_GATE,
	INSPECT_NEXT_UNLOCK,   // intArg = index in snap.nextBest
	INSPECT_TECH_BUILDING, // strArg = mapKey; strArg2 = buildingKey
};

struct InspectTarget
{
	InspectKind kind = INSPECT_NONE;
	Int intArg = 0;
	std::string strArg;
	std::string strArg2;

	Bool valid() const { return kind != INSPECT_NONE; }
	Bool operator==(const InspectTarget& o) const
	{
		return kind == o.kind && intArg == o.intArg && strArg == o.strArg && strArg2 == o.strArg2;
	}
	Bool operator!=(const InspectTarget& o) const { return !(*this == o); }
};

// -----------------------------------------------------------------------------
// Immediate-mode hit target
// -----------------------------------------------------------------------------
enum HitAction
{
	HIT_NONE = 0,
	HIT_TAB,
	HIT_CLOSE,
	HIT_SELECT_GENERAL,
	HIT_CYCLE_GENERAL,
	HIT_TOGGLE_GENERAL_PICKER,
	HIT_SELECT_MAP,
	HIT_INSPECT_MAP,
	HIT_LAUNCH_MAP,
	HIT_SELECT_CAMP,
	HIT_INSPECT_TARGET,
	HIT_UNPIN_INSPECT,
	HIT_FILTER,
	HIT_CYCLE_FILTER,
	HIT_TOGGLE_HIDE_DONE,
	HIT_TOGGLE_RINGS,
	HIT_TOGGLE_ECON,
	HIT_TOGGLE_GRID,
	HIT_TOGGLE_LIVE_RADAR,
	HIT_TOGGLE_RADAR_COLORS,
	HIT_RESET_VIEW,
	HIT_TOGGLE_WHATIF_DRAWER,
	HIT_WHATIF_ITEM,
	HIT_WHATIF_CASH_DELTA,
	HIT_WHATIF_COMFORT,
	HIT_WHATIF_RESET,
	HIT_WHATIF_PREVIEW_UNLOCK,
	HIT_HINT_REQUEST,
	HIT_JUMP_CAMERA,
	HIT_PING_RADAR,
	HIT_JUMP_FIRST_ACTIONABLE,
	HIT_LEDGER_MAP_FILTER,
	HIT_LEDGER_STATE_FILTER,
	HIT_LEDGER_ROW,
	HIT_RELOAD_THEME,
};

struct HitRect
{
	Int x, y, w, h;
	HitAction action;
	Int intArg;
	Int intArg2;
	std::string strArg;
	std::string strArg2;
};

struct QueuedHintEntry
{
	std::string nonce;
	Int locationId = 0;
};

enum TabId
{
	TAB_MAP = 0,
	TAB_OVERVIEW = 1,
	TAB_ITEMS = 2,
	TAB_LEDGER = 3,
};

enum MapFilterId
{
	FILTER_ALL = 0,
	FILTER_IN_LOGIC = 1,
	FILTER_TIGHT = 2,
	FILTER_LOCKED = 3,
	FILTER_HINTED = 4,
};

struct RectI
{
	Int x, y, w, h;
	Bool contains(Int px, Int py) const { return px >= x && py >= y && px < x + w && py < y + h; }
};

// -----------------------------------------------------------------------------
// Global view state
// -----------------------------------------------------------------------------
struct ViewState
{
	LogicMapTheme theme;
	UnsignedInt64 lastThemeMtime = 0;
	UnsignedInt64 lastThemePollMs = 0;
	UnsignedInt64 themeReloadToastUntilMs = 0;
	Bool themeLoadedFromDisk = FALSE;

	LogicMapSnapshot snap;
	UnsignedInt64 lastStateMtime = 0;
	UnsignedInt64 lastStatePollMs = 0;

	// Mode & windows
	Bool shellActive = FALSE;
	WindowLayout* shellLayout = nullptr;
	GameWindow* shellCanvas = nullptr;
	std::vector<GameWindow*> hiddenShellWindows;

	Bool overlayVisible = FALSE;
	Bool overlayPausedGame = FALSE;
	WindowLayout* overlayLayout = nullptr;
	GameWindow* overlayCanvas = nullptr;

	// Navigation & selection
	TabId activeTab = TAB_MAP;
	std::string selectedGeneral; // "" = BEST available
	std::string selectedMap = "tank";
	std::string selectedCampKey;
	std::string liveMissionMapKey;

	// Universal hover-preview + click-to-pin inspector state
	InspectTarget mapPinned;
	InspectTarget overallPinned;
	std::map<std::string, MapGeomExtras> geomExtras;
	Bool geomExtrasLoaded = FALSE;

	// Map viewport camera
	Real zoom = 1.0f;
	Real panX = 0.0f; // normalized world offset fraction
	Real panY = 0.0f;
	Bool draggingPan = FALSE;
	Int dragLastX = 0;
	Int dragLastY = 0;
	RectI lastMapViewport{ 0, 0, 0, 0 };

	// Filters & toggles
	MapFilterId mapFilter = FILTER_ALL;
	Bool hideCleared = FALSE;
	Bool showLeashRings = TRUE;
	Bool showEconIcons = FALSE;
	Bool showMapGrid = FALSE;
	Bool showLiveRadar = FALSE;
	Bool radarLogicColors = FALSE;
	Bool whatIfDrawerOpen = FALSE;
	Bool generalPickerOpen = FALSE;
	RectI generalPickerAnchor{ 0, 0, 0, 0 };
	RectI generalPickerRect{ 0, 0, 0, 0 };

	// Local scrolling
	Int itemsScrollPx = 0;
	Int itemsMaxScrollPx = 0;
	RectI lastItemsScrollRect{ 0, 0, 0, 0 };
	Int ledgerScrollRows = 0;
	Int ledgerMaxScrollRows = 0;
	RectI lastLedgerRect{ 0, 0, 0, 0 };
	Int inspectorScrollPx = 0;
	Int inspectorMaxScrollPx = 0;
	RectI lastInspectorRect{ 0, 0, 0, 0 };
	Int overallInspectorScrollPx = 0;
	Int overallInspectorMaxScrollPx = 0;
	RectI lastOverallInspectorRect{ 0, 0, 0, 0 };
	Int overallListScrollPx = 0;
	Int overallListMaxScrollPx = 0;
	RectI lastOverallListRect{ 0, 0, 0, 0 };

	// Ledger filters
	std::string ledgerMapFilter; // "" = all
	Int ledgerStateFilter = 0;   // 0=all,1=open,2=in-logic,3=tight,4=cleared,5=hinted

	// Local What-If request state (written to Logic-Map-Requests.json)
	Int localRequestId = 0;
	std::vector<std::string> virtualAdd;
	std::vector<std::string> virtualRemove;
	Int cashDeltaCopies = 0;
	std::string comfortOverride; // "" = seed default

	// Two-click AP hint confirmation + persistent queue for Bridge
	Int pendingHintConfirmLocId = 0;
	UnsignedInt64 pendingHintConfirmExpiryMs = 0;
	std::vector<QueuedHintEntry> hintQueue;
	Int hintNonceCounter = 0;

	// Toast feedback message
	std::string toastText;
	UnsignedInt64 toastUntilMs = 0;

	// Launch handoff to ChallengeMenu.wnd
	Int preferredGeneralIndex = -1;

	// Boss Finale unlock pulse (3.5s single transition pulse) & 2-click under-equipped confirm
	Bool lastSeenBossUnlocked = FALSE;
	UnsignedInt64 bossUnlockPulseStartMs = 0;
	Bool bossLaunchConfirmArmed = FALSE;
	UnsignedInt64 bossLaunchConfirmArmedMs = 0;
	std::string lastMainMapBeforeBoss = "air_force";

	// Immediate-mode hit targets rebuilt each draw
	std::vector<HitRect> hits;

	// Cached DPI fonts + single reusable DisplayString
	Int cachedDisplayH = 0;
	Real cachedFontScale = 0.0f;
	GameFont* fontTitle = nullptr;
	GameFont* fontHeading = nullptr;
	GameFont* fontBody = nullptr;
	GameFont* fontBodyBold = nullptr;
	GameFont* fontSmall = nullptr;
	GameFont* fontSmallBold = nullptr;
	GameFont* fontMicro = nullptr;
	GameFont* fontMicroBold = nullptr;
	GameFont* fontTag = nullptr;
	DisplayString* scratchString = nullptr;

	// Exact GDI rasterized ink-bounds cache (keyed by font + symbol) and cap-height visual midpoint
	// per font, so pins/badges/pills center on actual ink pixels instead of tmHeight / PixelOverlap.
	struct GlyphInkBounds
	{
		Int left = 0;
		Int right = 0;
		Int top = 0;
		Int bottom = 0;
		Bool valid = FALSE;
	};
	std::map<std::pair<const GameFont*, std::string>, GlyphInkBounds> glyphInkCache;
	std::map<const GameFont*, Real> fontCapMidCache;

	// Cached MappedImages
	std::map<std::string, const Image*> mapImages;
	std::map<std::string, const Image*> unitCameos;
};

static ViewState g_view;

// -----------------------------------------------------------------------------
// Platform & JSON helpers
// -----------------------------------------------------------------------------
static UnsignedInt64 nowMs()
{
#ifdef _WIN32
	return static_cast<UnsignedInt64>(GetTickCount64());
#else
	return 0;
#endif
}

static UnsignedInt64 getFileMtime(const std::string& path)
{
#ifdef _WIN32
	WIN32_FILE_ATTRIBUTE_DATA data;
	if (!GetFileAttributesExA(path.c_str(), GetFileExInfoStandard, &data))
		return 0;
	ULARGE_INTEGER ui;
	ui.LowPart = data.ftLastWriteTime.dwLowDateTime;
	ui.HighPart = data.ftLastWriteTime.dwHighDateTime;
	return ui.QuadPart;
#else
	(void)path;
	return 0;
#endif
}

static Bool readWholeFile(const std::string& path, std::string& out)
{
	std::ifstream in(path.c_str(), std::ios::in | std::ios::binary);
	if (!in.is_open()) return FALSE;
	std::ostringstream ss;
	ss << in.rdbuf();
	out = ss.str();
	return TRUE;
}

static Bool atomicWriteTextFile(const std::string& path, const std::string& content)
{
	std::string tmp = path + ".tmp";
	{
		std::ofstream out(tmp.c_str(), std::ios::out | std::ios::binary | std::ios::trunc);
		if (!out.is_open()) return FALSE;
		out.write(content.data(), static_cast<std::streamsize>(content.size()));
		if (!out.good()) return FALSE;
	}
#ifdef _WIN32
	if (MoveFileExA(tmp.c_str(), path.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH))
		return TRUE;
	DeleteFileA(tmp.c_str());
	return FALSE;
#else
	return std::rename(tmp.c_str(), path.c_str()) == 0;
#endif
}

static std::string jsonEscape(const std::string& s)
{
	std::string out;
	out.reserve(s.size() + 8);
	for (size_t i = 0; i < s.size(); ++i)
	{
		unsigned char c = static_cast<unsigned char>(s[i]);
		switch (c)
		{
			case '"':  out += "\\\""; break;
			case '\\': out += "\\\\"; break;
			case '\n': out += "\\n"; break;
			case '\r': out += "\\r"; break;
			case '\t': out += "\\t"; break;
			default:
				if (c >= 0x20) out.push_back(static_cast<char>(c));
				break;
		}
	}
	return out;
}

static std::string jStr(const JsonValue* obj, const char* key, const std::string& def = "")
{
	if (!obj) return def;
	const JsonValue* v = obj->get(key);
	return (v && v->type == JsonValue::JSON_STRING) ? v->stringValue : def;
}

static Int jInt(const JsonValue* obj, const char* key, Int def = 0)
{
	if (!obj) return def;
	const JsonValue* v = obj->get(key);
	return (v && v->type == JsonValue::JSON_NUMBER) ? static_cast<Int>(v->numberValue) : def;
}

static Real jReal(const JsonValue* obj, const char* key, Real def = 0.0f)
{
	if (!obj) return def;
	const JsonValue* v = obj->get(key);
	return (v && v->type == JsonValue::JSON_NUMBER) ? static_cast<Real>(v->numberValue) : def;
}

static Bool jBool(const JsonValue* obj, const char* key, Bool def = FALSE)
{
	if (!obj) return def;
	const JsonValue* v = obj->get(key);
	return (v && v->type == JsonValue::JSON_BOOL) ? (v->boolValue ? TRUE : FALSE) : def;
}

static void jStrVec(const JsonValue* obj, const char* key, std::vector<std::string>& out)
{
	out.clear();
	if (!obj) return;
	const JsonValue* v = obj->get(key);
	if (!v || v->type != JsonValue::JSON_ARRAY) return;
	for (size_t i = 0; i < v->arrayValue.size(); ++i)
	{
		if (v->arrayValue[i].type == JsonValue::JSON_STRING)
			out.push_back(v->arrayValue[i].stringValue);
	}
}

static void jRgba(const JsonValue* obj, const char* key, RGBA& dst)
{
	if (!obj) return;
	const JsonValue* v = obj->get(key);
	if (!v || v->type != JsonValue::JSON_ARRAY || v->arrayValue.size() < 3) return;
	auto clampB = [](double d) -> UnsignedByte {
		if (d < 0.0) return 0;
		if (d > 255.0) return 255;
		return static_cast<UnsignedByte>(d + 0.5);
	};
	if (v->arrayValue[0].type == JsonValue::JSON_NUMBER) dst.r = clampB(v->arrayValue[0].numberValue);
	if (v->arrayValue[1].type == JsonValue::JSON_NUMBER) dst.g = clampB(v->arrayValue[1].numberValue);
	if (v->arrayValue[2].type == JsonValue::JSON_NUMBER) dst.b = clampB(v->arrayValue[2].numberValue);
	if (v->arrayValue.size() >= 4 && v->arrayValue[3].type == JsonValue::JSON_NUMBER)
		dst.a = clampB(v->arrayValue[3].numberValue);
}

static void showToast(const std::string& msg, UnsignedInt64 durationMs = 2600)
{
	g_view.toastText = msg;
	g_view.toastUntilMs = nowMs() + durationMs;
}

// -----------------------------------------------------------------------------
// DPI Scaling & Font Cache
// -----------------------------------------------------------------------------
static Real uiScale()
{
	Int w = TheDisplay ? static_cast<Int>(TheDisplay->getWidth()) : 1920;
	Int h = TheDisplay ? static_cast<Int>(TheDisplay->getHeight()) : 1080;
	if (h < 480) h = 480;
	if (w < 640) w = 640;
	Real sy = static_cast<Real>(h) / 1080.0f;
	Real sx = static_cast<Real>(w) / 1920.0f;
	Real s = (sy < 1.0f) ? (std::min)(sy, sx * 1.12f) : sy;
	return (std::max)(0.48f, s);
}

// Integer stroke unit: 1px at 720p-1440p, 2px at 4K. Keeps borders crisp (no half-pixel smearing).
static Real strokeUnit()
{
	return (std::max)(1.0f, std::floor(uiScale() + 0.5f));
}

static Int sc(Int pxAt1080, Int minPx = 1)
{
	Int v = static_cast<Int>(std::floor(pxAt1080 * uiScale() + 0.5f));
	return (std::max)(minPx, v);
}

static void releaseScratchString()
{
	if (g_view.scratchString && TheDisplayStringManager)
	{
		TheDisplayStringManager->freeDisplayString(g_view.scratchString);
		g_view.scratchString = nullptr;
	}
	// Always invalidate cached font pointers alongside scratchString so returning
	// from a mission (which resets display/font state) cleanly recreates both.
	g_view.cachedDisplayH = 0;
	g_view.fontTitle = nullptr;
	g_view.fontHeading = nullptr;
	g_view.fontBody = nullptr;
	g_view.fontBodyBold = nullptr;
	g_view.fontSmall = nullptr;
	g_view.fontSmallBold = nullptr;
	g_view.fontMicro = nullptr;
	g_view.fontMicroBold = nullptr;
	g_view.fontTag = nullptr;
	g_view.glyphInkCache.clear();
	g_view.fontCapMidCache.clear();
}

static void ensureFonts()
{
	if (!TheFontLibrary || !TheDisplay) return;
	Int h = static_cast<Int>(TheDisplay->getHeight());
	if (h == g_view.cachedDisplayH && std::fabs(g_view.theme.fontScale - g_view.cachedFontScale) < 0.001f
		&& g_view.fontBody && g_view.scratchString)
		return;

	g_view.cachedDisplayH = h;
	g_view.cachedFontScale = g_view.theme.fontScale;
	g_view.glyphInkCache.clear();
	g_view.fontCapMidCache.clear();
	Real s = uiScale() * g_view.theme.fontScale;
	Int effMinFont = (h >= 1000) ? g_view.theme.minFontPx
		: (h >= 700) ? (std::min)(g_view.theme.minFontPx, 10)
		: (std::min)(g_view.theme.minFontPx, 9);
	auto pt = [&](Int base1080) -> Int {
		Int p = static_cast<Int>(std::floor(base1080 * s + 0.5f));
		return (std::max)(effMinFont, (std::min)(44, p));
	};

	AsciiString fam(g_view.theme.fontFamily.c_str());
	AsciiString titleFam(g_view.theme.titleFontFamily.c_str());
	AsciiString headFam(g_view.theme.headingFontFamily.c_str());
	auto getSemibold = [&](const AsciiString& baseFam, Int ptSz) -> GameFont* {
		if (baseFam.compareNoCase("Segoe UI") == 0)
		{
			if (GameFont* semi = TheFontLibrary->getFont(AsciiString("Segoe UI Semibold"), ptSz, FALSE))
				return semi;
		}
		return TheFontLibrary->getFont(baseFam, ptSz, TRUE);
	};

	Bool titleBold = (titleFam.compareNoCase("Generals") != 0);
	if (titleFam.compareNoCase("Segoe UI") == 0)
		g_view.fontTitle = getSemibold(titleFam, pt(g_view.theme.titlePt1080));
	else
		g_view.fontTitle = TheFontLibrary->getFont(titleFam, pt(g_view.theme.titlePt1080), titleBold);
	if (!g_view.fontTitle) g_view.fontTitle = getSemibold(fam, pt(g_view.theme.titlePt1080));
	Bool headBold = (headFam.compareNoCase("Generals") != 0);
	if (headFam.compareNoCase("Segoe UI") == 0)
		g_view.fontHeading = getSemibold(headFam, pt(g_view.theme.headingPt1080));
	else
		g_view.fontHeading = headFam.isEmpty() ? nullptr : TheFontLibrary->getFont(headFam, pt(g_view.theme.headingPt1080), headBold);
	if (!g_view.fontHeading) g_view.fontHeading = getSemibold(fam, pt(g_view.theme.headingPt1080));

	g_view.fontBody = TheFontLibrary->getFont(fam, pt(g_view.theme.bodyPt1080), FALSE);
	g_view.fontBodyBold = getSemibold(fam, pt(g_view.theme.bodyPt1080));
	g_view.fontSmall = TheFontLibrary->getFont(fam, pt(g_view.theme.smallPt1080), FALSE);
	g_view.fontSmallBold = getSemibold(fam, pt(g_view.theme.smallPt1080));
	g_view.fontMicro = TheFontLibrary->getFont(fam, pt(g_view.theme.microPt1080), FALSE);
	g_view.fontMicroBold = getSemibold(fam, pt(g_view.theme.microPt1080));
	Int tagFloor = (h >= 1000) ? 11 : (h >= 700) ? 10 : 9;
	Int tagPt = (std::max)(tagFloor, static_cast<Int>(std::floor(11.0f * s + 0.5f)));
	g_view.fontTag = getSemibold(fam, tagPt);
	if (!g_view.fontMicroBold) g_view.fontMicroBold = g_view.fontSmallBold;
	if (!g_view.fontTag) g_view.fontTag = g_view.fontMicroBold;

	if (!g_view.scratchString && TheDisplayStringManager)
		g_view.scratchString = TheDisplayStringManager->newDisplayString();
}

static UnicodeString utf8ToUnicode(const std::string& text)
{
	std::vector<WideChar> buf;
	buf.reserve(text.size() + 1);
	size_t i = 0;
	const size_t n = text.size();
	while (i < n)
	{
		unsigned char c = static_cast<unsigned char>(text[i]);
		unsigned int cp = 0;
		if (c < 0x80u)
		{
			cp = c;
			i += 1;
		}
		else if ((c & 0xE0u) == 0xC0u && i + 1 < n)
		{
			cp = ((c & 0x1Fu) << 6) | (static_cast<unsigned char>(text[i + 1]) & 0x3Fu);
			i += 2;
		}
		else if ((c & 0xF0u) == 0xE0u && i + 2 < n)
		{
			cp = ((c & 0x0Fu) << 12)
				| ((static_cast<unsigned char>(text[i + 1]) & 0x3Fu) << 6)
				| (static_cast<unsigned char>(text[i + 2]) & 0x3Fu);
			i += 3;
		}
		else if ((c & 0xF8u) == 0xF0u && i + 3 < n)
		{
			cp = ((c & 0x07u) << 18)
				| ((static_cast<unsigned char>(text[i + 1]) & 0x3Fu) << 12)
				| ((static_cast<unsigned char>(text[i + 2]) & 0x3Fu) << 6)
				| (static_cast<unsigned char>(text[i + 3]) & 0x3Fu);
			i += 4;
		}
		else
		{
			cp = c;
			i += 1;
		}
		if (cp <= 0xFFFFu)
		{
			buf.push_back(static_cast<WideChar>(cp));
		}
		else
		{
			cp -= 0x10000u;
			buf.push_back(static_cast<WideChar>(0xD800u + (cp >> 10)));
			buf.push_back(static_cast<WideChar>(0xDC00u + (cp & 0x3FFu)));
		}
	}
	buf.push_back(0);
	UnicodeString u;
	u.set(buf.data());
	return u;
}

static std::string fitText(GameFont* font, const std::string& text, Int maxWidth)
{
	if (!g_view.scratchString || !font || maxWidth <= 8 || text.empty())
		return text;
	g_view.scratchString->setFont(font);
	g_view.scratchString->setWordWrap(0);
	UnicodeString u = utf8ToUnicode(text);
	g_view.scratchString->setText(u);
	Int w = 0, h = 0;
	g_view.scratchString->getSize(&w, &h);
	if (w <= maxWidth) return text;

	// Collect UTF-8 codepoint boundary offsets so truncation never splits multi-byte glyphs.
	std::vector<size_t> bounds;
	bounds.reserve(text.size() + 1);
	bounds.push_back(0);
	for (size_t i = 1; i < text.size(); ++i)
	{
		if ((static_cast<unsigned char>(text[i]) & 0xC0u) != 0x80u)
			bounds.push_back(i);
	}
	bounds.push_back(text.size());

	// Binary search truncation with "..."
	size_t lo = 0, hi = bounds.size() - 1;
	while (lo < hi)
	{
		size_t mid = (lo + hi + 1) / 2;
		std::string cand = text.substr(0, bounds[mid]) + "...";
		u = utf8ToUnicode(cand);
		g_view.scratchString->setText(u);
		g_view.scratchString->getSize(&w, &h);
		if (w <= maxWidth) lo = mid;
		else hi = mid - 1;
	}
	return lo > 0 ? text.substr(0, bounds[lo]) + "..." : (bounds.size() > 1 ? text.substr(0, bounds[1]) : text);
}

static Int measureTextW(GameFont* font, const std::string& text)
{
	if (!g_view.scratchString || !font || text.empty()) return 0;
	g_view.scratchString->setFont(font);
	g_view.scratchString->setWordWrap(0);
	UnicodeString u = utf8ToUnicode(text);
	g_view.scratchString->setText(u);
	Int w = 0, h = 0;
	g_view.scratchString->getSize(&w, &h);
	return w;
}

static Int measureTextH(GameFont* font)
{
	if (!g_view.scratchString || !font) return sc(14);
	g_view.scratchString->setFont(font);
	g_view.scratchString->setWordWrap(0);
	UnicodeString u;
	u.translate(AsciiString("Ag"));
	g_view.scratchString->setText(u);
	Int w = 0, h = 0;
	g_view.scratchString->getSize(&w, &h);
	return h > 0 ? h : sc(14);
}

// Replicates FontCharsClass::Create_GDI_Font + Store_GDI_Char + Blit_Char (4-bit coverage >= 16)
// so single-token symbols and single-line badges center on actual rasterized ink pixels.
static ViewState::GlyphInkBounds measureGlyphInkBounds(GameFont* font, const std::string& text)
{
	ViewState::GlyphInkBounds res;
	if (!font || text.empty())
		return res;
	auto key = std::make_pair(static_cast<const GameFont*>(font), text);
	auto it = g_view.glyphInkCache.find(key);
	if (it != g_view.glyphInkCache.end())
		return it->second;

#ifdef _WIN32
	const char* face = font->nameString.str();
	const bool doingGenerals = (std::strcmp(face, "Generals") == 0);
	if (doingGenerals)
		face = "Arial";

	const int fontHeight = -MulDiv(font->pointSize, 96, 72);
	const int fontWidth = doingGenerals ? static_cast<int>(-fontHeight * 0.40f) : 0;
	int pixelOverlap = (-fontHeight) / 8;
	if (pixelOverlap < 0) pixelOverlap = 0;
	if (pixelOverlap > 4) pixelOverlap = 4;

	HDC screenDC = ::GetDC(nullptr);
	HDC memDC = ::CreateCompatibleDC(screenDC);
	HFONT hFont = ::CreateFontA(fontHeight, fontWidth, 0, 0,
		font->bold ? FW_BOLD : FW_NORMAL, FALSE, FALSE, FALSE,
		DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
		ANTIALIASED_QUALITY, VARIABLE_PITCH, face);

	if (memDC && hFont)
	{
		HFONT oldFont = static_cast<HFONT>(::SelectObject(memDC, hFont));
		TEXTMETRICA tm = { 0 };
		::GetTextMetricsA(memDC, &tm);
		const int charOverhang = doingGenerals ? 0 : tm.tmOverhang;
		const int maxExtent = font->pointSize * 4 + 8;
		const int minW = font->pointSize * 2;
		int bmpW = static_cast<int>(tm.tmMaxCharWidth) + (tm.tmOverhang > 0 ? tm.tmOverhang : 0) + pixelOverlap + 1;
		bmpW = (std::max)(minW, (std::min)(bmpW, maxExtent));
		int bmpH = (std::max)(1, (std::min)(static_cast<int>(tm.tmHeight), maxExtent));

		BITMAPINFOHEADER bmi = { 0 };
		bmi.biSize = sizeof(BITMAPINFOHEADER);
		bmi.biWidth = bmpW;
		bmi.biHeight = -bmpH; // Top-down DIB matches FontCharsClass
		bmi.biPlanes = 1;
		bmi.biBitCount = 24;
		bmi.biCompression = BI_RGB;
		const int stride = ((bmpW * 3) + 3) & ~3;
		bmi.biSizeImage = stride * bmpH;

		unsigned char* bits = nullptr;
		HBITMAP hBmp = ::CreateDIBSection(screenDC, reinterpret_cast<const BITMAPINFO*>(&bmi),
			DIB_RGB_COLORS, reinterpret_cast<void**>(&bits), nullptr, 0);
		if (hBmp && bits)
		{
			HBITMAP oldBmp = static_cast<HBITMAP>(::SelectObject(memDC, hBmp));
			::SetBkColor(memDC, RGB(0, 0, 0));
			::SetTextColor(memDC, RGB(255, 255, 255));

			UnicodeString u = utf8ToUnicode(text);
			const WideChar* ws = u.str();
			int penX = 0;
			int minX = 100000, maxX = -100000, minY = 100000, maxY = -100000;
			bool foundInk = false;
			RECT clearRect = { 0, 0, bmpW, bmpH };

			for (const WideChar* p = ws; p && *p != 0; ++p)
			{
				WideChar ch = *p;
				int xOrigin = (ch == L'W') ? 1 : 0;
				::ExtTextOutW(memDC, xOrigin, 0, ETO_OPAQUE, &clearRect, &ch, 1, nullptr);
				SIZE sz = { 0, 0 };
				::GetTextExtentPoint32W(memDC, &ch, 1, &sz);
				int cw = (std::min)((std::max)(static_cast<int>(sz.cx) + pixelOverlap + xOrigin, 0), bmpW);
				int chH = (std::min)((std::max)(static_cast<int>(sz.cy), 0), bmpH);

				for (int row = 0; row < chH; ++row)
				{
					const unsigned char* rowPtr = bits + row * stride;
					for (int col = 0; col < cw; ++col)
					{
						if (rowPtr[col * 3] >= 16)
						{
							int gx = penX + col;
							if (gx < minX) minX = gx;
							if (gx > maxX) maxX = gx;
							if (row < minY) minY = row;
							if (row > maxY) maxY = row;
							foundInk = true;
						}
					}
				}
				int spacing = cw - pixelOverlap - charOverhang;
				if (spacing > 0)
					penX += spacing;
			}

			if (foundInk)
			{
				res.left = minX;
				res.right = maxX;
				res.top = minY;
				res.bottom = maxY;
				res.valid = TRUE;
			}
			::SelectObject(memDC, oldBmp);
			::DeleteObject(hBmp);
		}
		::SelectObject(memDC, oldFont);
	}
	if (hFont) ::DeleteObject(hFont);
	if (memDC) ::DeleteDC(memDC);
	if (screenDC) ::ReleaseDC(nullptr, screenDC);
#endif

	g_view.glyphInkCache[key] = res;
	return res;
}

static Real fontCapMidY(GameFont* font)
{
	if (!font) return 0.0f;
	auto it = g_view.fontCapMidCache.find(font);
	if (it != g_view.fontCapMidCache.end())
		return it->second;
	ViewState::GlyphInkBounds b = measureGlyphInkBounds(font, "H5");
	Real mid = b.valid ? ((b.top + b.bottom) * 0.5f) : (measureTextH(font) * 0.5f);
	g_view.fontCapMidCache[font] = mid;
	return mid;
}

static Int centerTextY(GameFont* font, Int boxY, Int boxH)
{
	return static_cast<Int>(std::lround(boxY + (boxH - 1) * 0.5f - fontCapMidY(font)));
}

static void drawCenteredGlyph(GameFont* font, Real cx, Real cy, const std::string& text, Color col, Bool shadow = FALSE)
{
	if (!g_view.scratchString || !font || text.empty()) return;
	ViewState::GlyphInkBounds b = measureGlyphInkBounds(font, text);
	g_view.scratchString->setFont(font);
	g_view.scratchString->setWordWrap(0);
	g_view.scratchString->setText(utf8ToUnicode(text));
	Int drawX, drawY;
	if (b.valid)
	{
		drawX = static_cast<Int>(std::lround(cx - (b.left + b.right) * 0.5f));
		drawY = static_cast<Int>(std::lround(cy - (b.top + b.bottom) * 0.5f));
	}
	else
	{
		Int w = g_view.scratchString->getWidth(-1);
		if (w <= 0)
		{
			Int h = 0;
			g_view.scratchString->getSize(&w, &h);
		}
		drawX = static_cast<Int>(std::lround(cx - w * 0.5f));
		drawY = static_cast<Int>(std::lround(cy - measureTextH(font) * 0.5f));
	}
	if (shadow)
	{
		const Int shOff = static_cast<Int>(strokeUnit());
		g_view.scratchString->draw(drawX, drawY, col, g_view.theme.textShadow.toColor(), shOff, shOff);
	}
	else
	{
		g_view.scratchString->draw(drawX, drawY, col, GameMakeColor(0, 0, 0, 0), 0, 0);
	}
}

static void drawTextEx(GameFont* font, Int x, Int y, const std::string& text, Color col, Int maxWidth, Bool centerX, Bool shadow)
{
	if (!g_view.scratchString || !font || text.empty()) return;
	std::string s = (maxWidth > 0) ? fitText(font, text, maxWidth) : text;
	if (s.empty()) return;
	g_view.scratchString->setFont(font);
	g_view.scratchString->setWordWrap(0);
	UnicodeString u = utf8ToUnicode(s);
	g_view.scratchString->setText(u);
	Int drawX = x;
	if (centerX && maxWidth > 0)
	{
		// getWidth(-1) sums pure character advance without Render2DSentenceClass's trailing PixelOverlap padding.
		Int w = g_view.scratchString->getWidth(-1);
		if (w <= 0)
		{
			Int h = 0;
			g_view.scratchString->getSize(&w, &h);
		}
		drawX = x + (maxWidth - w) / 2;
	}
	if (shadow)
	{
		const Int shOff = static_cast<Int>(strokeUnit());
		if (font == g_view.fontTitle || font == g_view.fontHeading)
		{
			// Clean crisp drop shadow — zero horizontal faux-bold smear
			g_view.scratchString->draw(drawX, y, col, GameMakeColor(0, 0, 0, 185), shOff, shOff);
		}
		else
		{
			g_view.scratchString->draw(drawX, y, col, g_view.theme.textShadow.toColor(), shOff, shOff);
		}
	}
	else
		g_view.scratchString->draw(drawX, y, col, GameMakeColor(0, 0, 0, 0), 0, 0); // fully transparent drop = crisp glyph on bright token faces
}

static void drawText(GameFont* font, Int x, Int y, const std::string& text, Color col, Int maxWidth = -1, Bool centerX = FALSE)
{
	drawTextEx(font, x, y, text, col, maxWidth, centerX, TRUE);
}

// Small filled down-pointing caret for dropdown pills (replaces the old ASCII " v" suffix).
static void drawCaretDown(Int cx, Int cy, Int halfW, Color col)
{
	if (!TheDisplay || halfW <= 0) return;
	const Int rows = (std::max)(1, (halfW * 3) / 4 + 1);
	const Int top = cy - rows / 2;
	for (Int r = 0; r < rows; ++r)
	{
		const Int span = halfW - (r * halfW) / rows;
		TheDisplay->drawFillRect(cx - span, top + r, span * 2 + 1, 1, col);
	}
}

// Word-wrapped multi-line text renderer returning total pixel height drawn.
static Int drawWrappedText(GameFont* font, Int x, Int y, const std::string& text, Color col, Int maxWidth, Int lineGap = 2)
{
	if (!font || text.empty() || maxWidth <= 16) return 0;
	Int lh = measureTextH(font);
	Int curY = y;

	size_t pos = 0;
	while (pos <= text.size())
	{
		size_t nl = text.find('\n', pos);
		std::string para = (nl == std::string::npos) ? text.substr(pos) : text.substr(pos, nl - pos);
		if (para.empty())
		{
			curY += lh / 2 + lineGap;
		}
		else
		{
			std::istringstream iss(para);
			std::string word;
			std::string line;
			while (iss >> word)
			{
				std::string cand = line.empty() ? word : (line + " " + word);
				if (!line.empty() && measureTextW(font, cand) > maxWidth)
				{
					drawText(font, x, curY, line, col, maxWidth);
					curY += lh + lineGap;
					line = word;
				}
				else
				{
					line = cand;
				}
			}
			if (!line.empty())
			{
				drawText(font, x, curY, line, col, maxWidth);
				curY += lh + lineGap;
			}
		}
		if (nl == std::string::npos) break;
		pos = nl + 1;
	}
	return (curY > y) ? (curY - y - lineGap) : 0;
}

static Int measureWrappedH(GameFont* font, const std::string& text, Int maxWidth, Int lineGap = 2)
{
	if (!font || text.empty() || maxWidth <= 16) return 0;
	Int lh = measureTextH(font);
	Int curY = 0;

	size_t pos = 0;
	while (pos <= text.size())
	{
		size_t nl = text.find('\n', pos);
		std::string para = (nl == std::string::npos) ? text.substr(pos) : text.substr(pos, nl - pos);
		if (para.empty())
		{
			curY += lh / 2 + lineGap;
		}
		else
		{
			std::istringstream iss(para);
			std::string word;
			std::string line;
			while (iss >> word)
			{
				std::string cand = line.empty() ? word : (line + " " + word);
				if (!line.empty() && measureTextW(font, cand) > maxWidth)
				{
					curY += lh + lineGap;
					line = word;
				}
				else
				{
					line = cand;
				}
			}
			if (!line.empty())
				curY += lh + lineGap;
		}
		if (nl == std::string::npos) break;
		pos = nl + 1;
	}
	return (curY > 0) ? (curY - lineGap) : 0;
}

static void loadMapGeometryExtras()
{
	if (g_view.geomExtrasLoaded) return;
	g_view.geomExtrasLoaded = TRUE;

	const char* candidates[] = {
		"Data\\Archipelago\\UI\\Maps\\map_geometry.json",
		"Data\\Archipelago\\UI\\map_geometry.json",
	};
	std::string raw;
	Bool ok = FALSE;
	for (size_t i = 0; i < sizeof(candidates) / sizeof(candidates[0]); ++i)
	{
		if (readWholeFile(candidates[i], raw))
		{
			ok = TRUE;
			break;
		}
	}
	if (!ok && TheArchipelagoState)
	{
		std::string p = std::string(TheArchipelagoState->getBridgeDirectoryPath().str()) + "\\map_geometry.json";
		ok = readWholeFile(p, raw);
	}
	if (!ok) return;

	JsonValue root;
	std::string err;
	JsonParser parser(raw);
	if (!parser.parse(root, err) || root.type != JsonValue::JSON_OBJECT) return;
	const JsonValue* maps = root.get("maps");
	if (!maps || maps->type != JsonValue::JSON_OBJECT) return;

	for (auto it = maps->objectValue.begin(); it != maps->objectValue.end(); ++it)
	{
		const JsonValue& mo = it->second;
		MapGeomExtras ex;
		ex.borderSize = jInt(&mo, "borderSize", (it->first == "boss") ? 50 : 70);
		if (const JsonValue* docks = mo.get("supplyDocks"); docks && docks->type == JsonValue::JSON_ARRAY)
		{
			for (size_t i = 0; i < docks->arrayValue.size(); ++i)
			{
				const JsonValue& pt = docks->arrayValue[i];
				if (pt.type == JsonValue::JSON_ARRAY && pt.arrayValue.size() >= 2)
				{
					Point2F p;
					p.x = static_cast<Real>(pt.arrayValue[0].numberValue);
					p.y = static_cast<Real>(pt.arrayValue[1].numberValue);
					// Cluster adjacent supply boxes belonging to the same supply dock (<160u apart)
					Bool merged = FALSE;
					for (size_t k = 0; k < ex.supplyDocks.size(); ++k)
					{
						Real dx = ex.supplyDocks[k].x - p.x;
						Real dy = ex.supplyDocks[k].y - p.y;
						if (dx * dx + dy * dy < 160.0f * 160.0f)
						{
							ex.supplyDocks[k].x = (ex.supplyDocks[k].x + p.x) * 0.5f;
							ex.supplyDocks[k].y = (ex.supplyDocks[k].y + p.y) * 0.5f;
							merged = TRUE;
							break;
						}
					}
					if (!merged)
						ex.supplyDocks.push_back(p);
				}
			}
		}
		if (const JsonValue* oils = mo.get("oilDerricks"); oils && oils->type == JsonValue::JSON_ARRAY)
		{
			for (size_t i = 0; i < oils->arrayValue.size(); ++i)
			{
				const JsonValue& pt = oils->arrayValue[i];
				if (pt.type == JsonValue::JSON_ARRAY && pt.arrayValue.size() >= 2)
				{
					Point2F p;
					p.x = static_cast<Real>(pt.arrayValue[0].numberValue);
					p.y = static_cast<Real>(pt.arrayValue[1].numberValue);
					ex.oilDerricks.push_back(p);
				}
			}
		}
		if (const JsonValue* brs = mo.get("bridges"); brs && brs->type == JsonValue::JSON_ARRAY)
		{
			for (size_t i = 0; i < brs->arrayValue.size(); ++i)
			{
				const JsonValue& b = brs->arrayValue[i];
				if (b.type == JsonValue::JSON_ARRAY && b.arrayValue.size() >= 4)
				{
					BridgeSpan bs;
					bs.x0 = static_cast<Real>(b.arrayValue[0].numberValue);
					bs.y0 = static_cast<Real>(b.arrayValue[1].numberValue);
					bs.x1 = static_cast<Real>(b.arrayValue[2].numberValue);
					bs.y1 = static_cast<Real>(b.arrayValue[3].numberValue);
					ex.bridges.push_back(bs);
				}
			}
		}
		g_view.geomExtras[it->first] = ex;
	}
}

// -----------------------------------------------------------------------------
// Theme Loader
// -----------------------------------------------------------------------------
static std::string findThemePath()
{
	const char* candidates[] = {
		"Data\\Archipelago\\UI\\ap_logic_map_theme.json",
		"Data\\Archipelago\\Setup\\ap_logic_map_theme.json",
	};
	for (size_t i = 0; i < sizeof(candidates) / sizeof(candidates[0]); ++i)
	{
		if (getFileMtime(candidates[i]) != 0)
			return candidates[i];
	}
	if (TheArchipelagoState)
	{
		std::string p = std::string(TheArchipelagoState->getBridgeDirectoryPath().str()) + "\\ap_logic_map_theme.json";
		if (getFileMtime(p) != 0)
			return p;
	}
	return "Data\\Archipelago\\UI\\ap_logic_map_theme.json";
}

static void loadTheme(Bool forceToast = FALSE)
{
	std::string path = findThemePath();
	UnsignedInt64 mt = getFileMtime(path);
	if (mt == 0)
		return;
	if (!forceToast && mt == g_view.lastThemeMtime && g_view.themeLoadedFromDisk)
		return;

	std::string raw;
	if (!readWholeFile(path, raw))
		return;

	JsonValue root;
	std::string err;
	JsonParser parser(raw);
	if (!parser.parse(root, err) || root.type != JsonValue::JSON_OBJECT)
	{
		if (forceToast) showToast("Theme JSON parse error: " + err, 3500);
		return;
	}

	LogicMapTheme t; // start from defaults so partial theme files stay valid!
	if (const JsonValue* meta = root.get("meta"))
		t.themeName = jStr(meta, "themeName", t.themeName);
	if (const JsonValue* lbl = root.get("labels"))
	{
		t.title = jStr(lbl, "title", t.title);
		t.subtitleShell = jStr(lbl, "subtitleShell", t.subtitleShell);
		t.subtitleOverlay = jStr(lbl, "subtitleOverlay", t.subtitleOverlay);
		t.whatIfBannerPrefix = jStr(lbl, "whatIfBannerPrefix", t.whatIfBannerPrefix);
		t.waterBarrierLabel = jStr(lbl, "waterBarrierLabel", t.waterBarrierLabel);
	}
	if (const JsonValue* typ = root.get("typography"))
	{
		t.fontFamily = jStr(typ, "fontFamily", t.fontFamily);
		t.titleFontFamily = jStr(typ, "titleFontFamily", t.titleFontFamily);
		t.headingFontFamily = jStr(typ, "headingFontFamily", t.headingFontFamily);
		t.fontScale = (std::max)(0.65f, (std::min)(1.8f, jReal(typ, "fontScale", t.fontScale)));
		t.minFontPx = (std::max)(8, (std::min)(18, jInt(typ, "minFontPx", t.minFontPx)));
		t.titlePt1080 = jInt(typ, "titlePt1080", t.titlePt1080);
		t.headingPt1080 = jInt(typ, "headingPt1080", t.headingPt1080);
		t.bodyPt1080 = jInt(typ, "bodyPt1080", t.bodyPt1080);
		t.smallPt1080 = jInt(typ, "smallPt1080", t.smallPt1080);
		t.microPt1080 = jInt(typ, "microPt1080", t.microPt1080);
	}
	if (const JsonValue* lay = root.get("layout"))
	{
		t.outerMarginPx1080 = jInt(lay, "outerMarginPx1080", t.outerMarginPx1080);
		t.headerHeightPx1080 = jInt(lay, "headerHeightPx1080", t.headerHeightPx1080);
		t.generalStripHeightPx1080 = jInt(lay, "generalStripHeightPx1080", t.generalStripHeightPx1080);
		t.whatIfBarHeightPx1080 = jInt(lay, "whatIfBarHeightPx1080", t.whatIfBarHeightPx1080);
		t.panelGapPx1080 = jInt(lay, "panelGapPx1080", t.panelGapPx1080);
		t.inspectorWidthFraction = (std::max)(0.26f, (std::min)(0.52f, jReal(lay, "inspectorWidthFraction", t.inspectorWidthFraction)));
		t.cardGapPx1080 = jInt(lay, "cardGapPx1080", t.cardGapPx1080);
		t.borderWidth = (std::max)(1.0f, (std::min)(4.0f, jReal(lay, "borderWidth", t.borderWidth)));
		t.accentStripeHeight = (std::max)(0, (std::min)(8, jInt(lay, "accentStripeHeight", t.accentStripeHeight)));
		t.cornerTickLength = (std::max)(0, (std::min)(24, jInt(lay, "cornerTickLength", t.cornerTickLength)));
		t.chamferPx1080 = (std::max)(0, (std::min)(24, jInt(lay, "chamferPx1080", t.chamferPx1080)));
		t.chamferSmallPx1080 = (std::max)(0, (std::min)(12, jInt(lay, "chamferSmallPx1080", t.chamferSmallPx1080)));
		t.glintLengthPx1080 = (std::max)(0, (std::min)(160, jInt(lay, "glintLengthPx1080", t.glintLengthPx1080)));
	}
	if (const JsonValue* pins = root.get("pins"))
	{
		t.overviewRadiusPx1080 = (std::max)(2, (std::min)(12, jInt(pins, "overviewRadiusPx1080", t.overviewRadiusPx1080)));
		t.mapBaseRadiusPx1080 = (std::max)(6, (std::min)(24, jInt(pins, "mapBaseRadiusPx1080", t.mapBaseRadiusPx1080)));
		t.mapSelectedRadiusPx1080 = (std::max)(8, (std::min)(30, jInt(pins, "mapSelectedRadiusPx1080", t.mapSelectedRadiusPx1080)));
		t.ringSegments = (std::max)(12, (std::min)(64, jInt(pins, "ringSegments", t.ringSegments)));
		t.unitPipSizePx1080 = (std::max)(3, (std::min)(12, jInt(pins, "unitPipSizePx1080", t.unitPipSizePx1080)));
		t.unitPipGapPx1080 = (std::max)(1, (std::min)(8, jInt(pins, "unitPipGapPx1080", t.unitPipGapPx1080)));
		t.showLeashRingsByDefault = jBool(pins, "showLeashRingsByDefault", t.showLeashRingsByDefault);
		t.showLabelsOnMap = jBool(pins, "showLabelsOnMap", t.showLabelsOnMap);
		t.showUnitPipsOnMap = jBool(pins, "showUnitPipsOnMap", t.showUnitPipsOnMap);
	}
	if (const JsonValue* col = root.get("colors"))
	{
		jRgba(col, "backdropShell", t.backdropShell);
		jRgba(col, "backdropOverlay", t.backdropOverlay);
		jRgba(col, "panelBg", t.panelBg);
		jRgba(col, "panelBgAlt", t.panelBgAlt);
		jRgba(col, "panelHeaderBg", t.panelHeaderBg);
		jRgba(col, "panelBorder", t.panelBorder);
		jRgba(col, "panelBorderStrong", t.panelBorderStrong);
		jRgba(col, "cornerTick", t.cornerTick);
		jRgba(col, "mapFrameBg", t.mapFrameBg);
		jRgba(col, "textPrimary", t.textPrimary);
		jRgba(col, "textSecondary", t.textSecondary);
		jRgba(col, "textMuted", t.textMuted);
		jRgba(col, "textShadow", t.textShadow);
		jRgba(col, "tabBg", t.tabBg);
		jRgba(col, "tabBgActive", t.tabBgActive);
		jRgba(col, "tabBorderActive", t.tabBorderActive);
		jRgba(col, "buttonBg", t.buttonBg);
		jRgba(col, "buttonBgHover", t.buttonBgHover);
		jRgba(col, "buttonLaunchBg", t.buttonLaunchBg);
		jRgba(col, "buttonLaunchHover", t.buttonLaunchHover);
		jRgba(col, "buttonDisabledBg", t.buttonDisabledBg);
		jRgba(col, "buttonDangerBg", t.buttonDangerBg);
		jRgba(col, "stateGreenStrong", t.stateGreenStrong);
		jRgba(col, "stateGreen", t.stateGreen);
		jRgba(col, "stateYellow", t.stateYellow);
		jRgba(col, "stateRed", t.stateRed);
		jRgba(col, "stateClearedConfirmed", t.stateClearedConfirmed);
		jRgba(col, "stateClearedSaved", t.stateClearedSaved);
		jRgba(col, "stateUnknown", t.stateUnknown);
		jRgba(col, "hintProgression", t.hintProgression);
		jRgba(col, "hintUseful", t.hintUseful);
		jRgba(col, "hintFiller", t.hintFiller);
		jRgba(col, "hintTrap", t.hintTrap);
		jRgba(col, "whatIfBorder", t.whatIfBorder);
		jRgba(col, "whatIfAddBg", t.whatIfAddBg);
		jRgba(col, "whatIfRemoveBg", t.whatIfRemoveBg);
		jRgba(col, "whatIfFlipRing", t.whatIfFlipRing);
		jRgba(col, "waterTint", t.waterTint);
		jRgba(col, "waterLine", t.waterLine);
		jRgba(col, "factionUSA", t.factionUSA);
		jRgba(col, "factionChina", t.factionChina);
		jRgba(col, "factionGLA", t.factionGLA);
		jRgba(col, "factionBoss", t.factionBoss);
		jRgba(col, "bossPanelTint", t.bossPanelTint);
		jRgba(col, "bossUnlockedGlow", t.bossUnlockedGlow);
		jRgba(col, "bossSealParticle", t.bossSealParticle);
		jRgba(col, "bossSealNuke", t.bossSealNuke);
		jRgba(col, "bossSealScud", t.bossSealScud);
		jRgba(col, "bossSealRebuilding", t.bossSealRebuilding);
		jRgba(col, "bossSealBroken", t.bossSealBroken);
		if (const JsonValue* psArr = col->get("bossPrismStops"); psArr && psArr->type == JsonValue::JSON_ARRAY && psArr->arrayValue.size() >= 4)
		{
			for (size_t si = 0; si < 4; ++si)
			{
				const JsonValue& row = psArr->arrayValue[si];
				if (row.type == JsonValue::JSON_ARRAY && row.arrayValue.size() >= 4)
				{
					t.bossPrismStops[si].r = static_cast<UnsignedByte>(row.arrayValue[0].numberValue);
					t.bossPrismStops[si].g = static_cast<UnsignedByte>(row.arrayValue[1].numberValue);
					t.bossPrismStops[si].b = static_cast<UnsignedByte>(row.arrayValue[2].numberValue);
					t.bossPrismStops[si].a = static_cast<UnsignedByte>(row.arrayValue[3].numberValue);
				}
			}
		}
		jRgba(col, "playerMarker", t.playerMarker);
		jRgba(col, "enemyMarker", t.enemyMarker);
		jRgba(col, "ringSpawn", t.ringSpawn);
		jRgba(col, "ringDefend", t.ringDefend);
		jRgba(col, "ringChase", t.ringChase);
		jRgba(col, "cashBarBg", t.cashBarBg);
		jRgba(col, "cashBarFill", t.cashBarFill);
		jRgba(col, "cashBarSimFill", t.cashBarSimFill);
		jRgba(col, "cashBarNotch", t.cashBarNotch);
		jRgba(col, "pinHalo", t.pinHalo);
		jRgba(col, "pinRim", t.pinRim);
		jRgba(col, "pinGlyph", t.pinGlyph);
		jRgba(col, "pinLockedFace", t.pinLockedFace);
		jRgba(col, "tagBg", t.tagBg);
		jRgba(col, "gatePassBg", t.gatePassBg);
		jRgba(col, "gateFailBg", t.gateFailBg);
		jRgba(col, "zebraA", t.zebraA);
		jRgba(col, "zebraB", t.zebraB);
	}

	Bool wasLoaded = g_view.themeLoadedFromDisk;
	g_view.theme = t;
	g_view.lastThemeMtime = mt;
	g_view.themeLoadedFromDisk = TRUE;
	g_view.cachedDisplayH = 0; // force font refresh
	if (!wasLoaded)
		g_view.showLeashRings = t.showLeashRingsByDefault;
	if (forceToast || wasLoaded)
		showToast("Theme reloaded: " + t.themeName, 2200);
}

// -----------------------------------------------------------------------------
// Logic-Map-State.json Parser + Offline Slot-Data Fallback
// -----------------------------------------------------------------------------
static HintData parseHint(const JsonValue* h)
{
	HintData out;
	if (!h || h->type != JsonValue::JSON_OBJECT) return out;
	out.present = TRUE;
	out.itemName = jStr(h, "itemName");
	out.receivingPlayer = jStr(h, "receivingPlayer");
	out.flags = jInt(h, "flags", 0);
	out.found = jBool(h, "found", FALSE);
	return out;
}

static Bool loadFallbackFromSlotData()
{
	if (!TheArchipelagoState) return FALSE;
	const ArchipelagoSlotData* sd = TheArchipelagoState->getMissionSelectionSlotData();
	if (!sd || !sd->isLoaded()) sd = TheArchipelagoState->getSlotData();
	if (!sd || !sd->isLoaded()) return FALSE;

	LogicMapSnapshot snap;
	snap.loadedFromSlotFallback = TRUE;
	snap.seedId = sd->getSeedId().str();
	snap.slotName = sd->getSlotName().str();
	snap.promotionMode = sd->getPromotionMode();
	snap.medalsRequired = sd->getMedalsRequiredForBoss();
	snap.campCheckGranularity = sd->getCampCheckGranularity().str();
	snap.pairSpecificCamps = sd->isPairSpecificCamps();
	snap.techBuildingChecksEnabled = sd->isTechBuildingChecksEnabled();
	snap.perGeneralVictoriesEnabled = sd->isPerGeneralVictoriesEnabled();
	snap.entryMode = sd->isPairSpecificCamps() || sd->getMissionEntryPolicy().mode == "pair_specific" ? "pair_specific" : "shared";

	for (Int i = 0; i < 9; ++i)
	{
		if (TheArchipelagoState->isGeneralUnlocked(i))
		{
			snap.enabledGenerals.push_back(kGeneralKeys[i]);
			snap.unlockedGenerals.push_back(kGeneralKeys[i]);
		}
	}

	for (Int mi = 0; mi < kMapCount; ++mi)
	{
		std::string mk = kMapOrder[mi];
		const ArchipelagoSlotMap* sm = sd->findMapByKey(AsciiString(mk.c_str()));
		if (!sm) continue;

		MapData md;
		md.mapKey = mk;
		md.mapLeaf = sm->mapLeafName.str();
		md.label = kMapDefaultLabels[mi];
		md.mappedImage = "APMap_" + mk;
		md.worldWidth = kDefaultGeom[mi].width;
		md.worldHeight = kDefaultGeom[mi].height;
		md.playerStartX = kDefaultGeom[mi].startX;
		md.playerStartY = kDefaultGeom[mi].startY;
		md.enemyBaseX = kDefaultGeom[mi].enemyX;
		md.enemyBaseY = kDefaultGeom[mi].enemyY;
		md.waterBarrierY = kDefaultGeom[mi].waterBarrierY;
		md.entryAllowed = TheArchipelagoState->canEnterChallengeMap(sm->mapLeafName);
		md.entryReason = md.entryAllowed ? "Entry open (awaiting Bridge logic)" : "Locked";
		md.victoryLocationId = sm->missionApLocationId;
		md.victoryRuntimeKey = sm->missionRuntimeKey.str();
		Bool vDone = TheArchipelagoState->isCheckComplete(sm->missionRuntimeKey);
		md.victoryStatus = vDone ? "saved" : "unchecked";

		if (mk != "boss")
		{
			md.countTotal++;
			snap.totalChecks++;
			if (vDone) { md.countCleared++; snap.totalCleared++; }
			for (size_t vi = 0; vi < sm->perGeneralVictories.size(); ++vi)
			{
				const ArchipelagoSlotPerGeneralVictory& pv = sm->perGeneralVictories[vi];
				if (pv.runtimeKey.isEmpty() || pv.apLocationId <= 0) continue;
				PerGeneralVictoryData pvd;
				pvd.generalKey = pv.generalKey.str();
				pvd.apLocationId = pv.apLocationId;
				pvd.runtimeKey = pv.runtimeKey.str();
				const Bool pvDone = TheArchipelagoState->isCheckComplete(pv.runtimeKey);
				pvd.cleared = pvDone;
				pvd.status = pvDone ? "saved" : "unchecked";
				const Int pvGenIdx = generalIndexFromKey(pvd.generalKey);
				const Bool pvCanEnter = (pvGenIdx >= 0)
					? TheArchipelagoState->canEnterChallengeMapAsGeneral(sm->mapLeafName, pvGenIdx)
					: md.entryAllowed;
				pvd.logicState = pvCanEnter ? "unknown" : "red";
				pvd.reason = pvCanEnter ? "Start Bridge for live ap_logic_v2 rating" : "Entry locked";
				md.perGeneralVictories.push_back(pvd);
				md.countTotal++;
				snap.totalChecks++;
				if (pvDone)
				{
					md.countCleared++;
					snap.totalCleared++;
				}
			}
		}

		for (size_t ci = 0; ci < sm->clusters.size(); ++ci)
		{
			const ArchipelagoSlotCluster& scCluster = sm->clusters[ci];
			CampData cd;
			cd.clusterKey = scCluster.clusterKey.str();
			cd.displayName = cd.clusterKey + " (" + scCluster.tier.str() + ")";
			cd.tier = scCluster.tier.str();
			cd.checkMode = scCluster.checkMode.isEmpty() ? snap.campCheckGranularity : scCluster.checkMode.str();
			cd.clearRuntimeKey = scCluster.clearRuntimeKey.str();
			cd.clearApLocationId = scCluster.clearApLocationId;
			cd.clearStatus = (!cd.clearRuntimeKey.empty() && TheArchipelagoState->isCheckComplete(scCluster.clearRuntimeKey)) ? "saved" : "unchecked";
			cd.x = scCluster.center.x;
			cd.y = scCluster.center.y;
			cd.radius = scCluster.radius;
			cd.defendRadius = scCluster.defendRadius;
			cd.maxChaseRadius = scCluster.maxChaseRadius;
			cd.hpMult = scCluster.hpMult;
			cd.dmgMult = scCluster.damageMult;
			cd.veterancyRank = scCluster.veterancyRank;
			cd.offIsland = (mk == "superweapon" && cd.y > 1340.0f);
			cd.logicState = md.entryAllowed ? "unknown" : "red";
			cd.reason = md.entryAllowed ? "Start Bridge for live ap_logic_v2 rating" : "Map entry locked";

			std::map<std::string, Int> defCounts;
			std::map<std::string, std::string> defNames;
			for (size_t ui = 0; ui < scCluster.units.size(); ++ui)
			{
				const ArchipelagoSlotUnit& su = scCluster.units[ui];
				UnitCheckData ud;
				ud.unitKey = su.unitKey.str();
				ud.apLocationId = su.apLocationId;
				ud.runtimeKey = su.runtimeKey.str();
				ud.tmpl = su.defenderTemplate.str();
				ud.displayName = su.displayName.isNotEmpty() ? su.displayName.str() : ud.tmpl;
				Bool done = (!ud.runtimeKey.empty() && TheArchipelagoState->isCheckComplete(su.runtimeKey));
				ud.status = done ? "saved" : "unchecked";
				defCounts[ud.tmpl]++;
				defNames[ud.tmpl] = ud.displayName;
				cd.units.push_back(ud);
			}
			for (auto pit = scCluster.pairChecks.begin(); pit != scCluster.pairChecks.end(); ++pit)
			{
				CampPairState ps;
				ps.clearRuntimeKey = pit->second.clearRuntimeKey.str();
				ps.clearApLocationId = pit->second.clearApLocationId;
				ps.clearStatus = (!ps.clearRuntimeKey.empty() && TheArchipelagoState->isCheckComplete(pit->second.clearRuntimeKey)) ? "saved" : "unchecked";
				for (size_t pui = 0; pui < pit->second.units.size(); ++pui)
				{
					const ArchipelagoSlotPairUnitCheck& puc = pit->second.units[pui];
					UnitCheckData pud;
					pud.unitKey = puc.unitKey.str();
					pud.apLocationId = puc.apLocationId;
					pud.runtimeKey = puc.runtimeKey.str();
					for (size_t ui = 0; ui < cd.units.size(); ++ui)
					{
						if (cd.units[ui].unitKey == pud.unitKey)
						{
							pud.tmpl = cd.units[ui].tmpl;
							pud.displayName = cd.units[ui].displayName;
							break;
						}
					}
					pud.status = (!pud.runtimeKey.empty() && TheArchipelagoState->isCheckComplete(puc.runtimeKey)) ? "saved" : "unchecked";
					ps.units.push_back(pud);
				}
				cd.pairStates[pit->first.str()] = ps;
			}
			for (auto it = defCounts.begin(); it != defCounts.end(); ++it)
			{
				DefenderRowData dr;
				dr.tmpl = it->first;
				dr.displayName = defNames[it->first];
				dr.count = it->second;
				cd.defenders.push_back(dr);
			}
			if (snap.pairSpecificCamps && mk != "boss" && !cd.pairStates.empty())
			{
				cd.total = 0;
				cd.saved = 0;
				for (auto pit = cd.pairStates.begin(); pit != cd.pairStates.end(); ++pit)
				{
					const CampPairState& ps = pit->second;
					if (cd.checkMode == "per_camp")
					{
						cd.total += 1;
						if (ps.clearStatus == "saved") cd.saved += 1;
					}
					else
					{
						cd.total += static_cast<Int>(ps.units.size());
						for (size_t ui = 0; ui < ps.units.size(); ++ui)
							if (ps.units[ui].status == "saved") cd.saved++;
					}
				}
				cd.remaining = cd.total - cd.saved;
			}
			else if (cd.checkMode == "per_camp")
			{
				cd.total = 1;
				cd.saved = (cd.clearStatus == "saved") ? 1 : 0;
				cd.remaining = cd.total - cd.saved;
			}
			else
			{
				cd.total = static_cast<Int>(cd.units.size());
				cd.saved = 0;
				for (size_t ui = 0; ui < cd.units.size(); ++ui)
					if (cd.units[ui].status == "saved") cd.saved++;
				cd.remaining = cd.total - cd.saved;
			}
			cd.state = (cd.total > 0 && cd.saved >= cd.total) ? "cleared_saved" : cd.logicState;
			md.countTotal += cd.total;
			md.countCleared += cd.saved;
			snap.totalChecks += cd.total;
			snap.totalCleared += cd.saved;
			md.camps.push_back(cd);
		}
		for (size_t bi = 0; bi < sm->capturedBuildings.size(); ++bi)
		{
			const ArchipelagoSlotCapturedBuilding& sb = sm->capturedBuildings[bi];
			TechBuildingData tb;
			tb.buildingKey = sb.buildingKey.str();
			tb.runtimeKey = sb.runtimeKey.str();
			tb.apLocationId = sb.apLocationId;
			tb.label = sb.label.isNotEmpty() ? sb.label.str() : tb.buildingKey;
			tb.tmpl = sb.templateName.str();
			tb.safetyTier = sb.safetyTier.isNotEmpty() ? sb.safetyTier.str() : "Hold";
			tb.x = sb.position.x;
			tb.y = sb.position.y;
			tb.hasPosition = sb.hasPosition;
			tb.islandRestricted = sb.islandRestricted;
			tb.status = (!tb.runtimeKey.empty() && TheArchipelagoState->isCheckComplete(sb.runtimeKey)) ? "saved" : "unchecked";
			tb.logicState = md.entryAllowed ? "unknown" : "red";
			tb.reason = md.entryAllowed ? "Start Bridge for live ap_logic_v2 rating" : "Map entry locked";
			md.techBuildings.push_back(tb);
			md.countTotal++;
			snap.totalChecks++;
			if (tb.status == "saved") { md.countCleared++; snap.totalCleared++; }
		}
		snap.maps[mk] = md;
	}

	g_view.snap = snap;
	return TRUE;
}

static void loadLogicMapState(Bool force = FALSE)
{
	if (!TheArchipelagoState) return;
	std::string path = std::string(TheArchipelagoState->getBridgeDirectoryPath().str()) + "\\Logic-Map-State.json";
	UnsignedInt64 mt = getFileMtime(path);
	if (mt == 0)
	{
		if (!g_view.snap.loadedFromBridge)
			loadFallbackFromSlotData();
		return;
	}
	if (!force && mt == g_view.lastStateMtime && g_view.snap.loadedFromBridge)
		return;

	std::string raw;
	if (!readWholeFile(path, raw))
		return;

	JsonValue root;
	std::string err;
	JsonParser parser(raw);
	if (!parser.parse(root, err) || root.type != JsonValue::JSON_OBJECT)
		return;
	if (jStr(&root, "kind") != "generalsap_logic_map_state")
		return;

	LogicMapSnapshot snap;
	snap.loadedFromBridge = TRUE;
	snap.updatedAtUnix = static_cast<Int64>(jReal(&root, "updatedAtUnixSeconds", 0.0f));

	if (const JsonValue* ident = root.get("identity"))
	{
		snap.seedId = jStr(ident, "seedId");
		snap.slotName = jStr(ident, "slotName");
		const ArchipelagoSlotData* sd = TheArchipelagoState->getMissionSelectionSlotData();
		if (sd && sd->isLoaded())
		{
			if ((!snap.seedId.empty() && snap.seedId != sd->getSeedId().str())
				|| (!snap.slotName.empty() && snap.slotName != sd->getSlotName().str()))
			{
				snap.identityMismatch = TRUE;
			}
		}
	}

	if (const JsonValue* sess = root.get("session"))
	{
		snap.logicComfort = jStr(sess, "logicComfort", "standard");
		snap.activeComfort = jStr(sess, "activeComfort", snap.logicComfort);
		snap.unitUnlockMode = jStr(sess, "unitUnlockMode", "grouped");
		snap.promotionMode = jStr(sess, "promotionMode", "earned");
		snap.upgradeScope = jStr(sess, "upgradeScope", "shared");
		snap.entryMode = jStr(sess, "entryMode", "shared");
		snap.effectiveCash = jInt(sess, "effectiveCash", 5000);
		snap.realCash = jInt(sess, "realCash", snap.effectiveCash);
		snap.cashStep = jInt(sess, "cashStep", 500);
		snap.cashCopiesOwned = jInt(sess, "cashCopiesOwned", 0);
		snap.cashCopiesMax = jInt(sess, "cashCopiesMax", 20);
		snap.hintPoints = jInt(sess, "hintPoints", 0);
		snap.hintCost = jInt(sess, "hintCost", 0);
		const ArchipelagoSlotData* sdFallback = TheArchipelagoState->getMissionSelectionSlotData();
		if (!sdFallback || !sdFallback->isLoaded()) sdFallback = TheArchipelagoState->getSlotData();
		snap.campCheckGranularity = jStr(sess, "campCheckGranularity",
			sdFallback ? sdFallback->getCampCheckGranularity().str() : "per_unit");
		snap.pairSpecificCamps = jBool(sess, "pairSpecificCamps",
			sdFallback ? sdFallback->isPairSpecificCamps() : FALSE);
		snap.techBuildingChecksEnabled = jBool(sess, "techBuildingChecksEnabled",
			sdFallback ? sdFallback->isTechBuildingChecksEnabled() : FALSE);
		snap.perGeneralVictoriesEnabled = jBool(sess, "perGeneralVictoriesEnabled",
			sdFallback ? sdFallback->isPerGeneralVictoriesEnabled() : FALSE);
		if (sdFallback && sdFallback->isLoaded())
			snap.medalsRequired = jInt(sess, "medalsRequired", sdFallback->getMedalsRequiredForBoss());
		else
			snap.medalsRequired = jInt(sess, "medalsRequired", 7);
		jStrVec(sess, "medalsOwned", snap.medalsOwned);
		jStrVec(sess, "enabledGenerals", snap.enabledGenerals);
		jStrVec(sess, "unlockedGenerals", snap.unlockedGenerals);
		if (const JsonValue* tot = sess->get("totals"))
		{
			snap.totalChecks = jInt(tot, "total", 0);
			snap.totalCleared = jInt(tot, "cleared", 0);
			snap.totalConfirmed = jInt(tot, "confirmed", 0);
			snap.totalInLogic = jInt(tot, "inLogic", 0);
			snap.totalYellow = jInt(tot, "yellow", 0);
			snap.totalHinted = jInt(tot, "hinted", 0);
		}
	}

	if (const JsonValue* wi = root.get("whatIf"))
	{
		snap.whatIfAckRequestId = jInt(wi, "requestId", 0);
		snap.whatIfActive = jBool(wi, "active", FALSE);
		snap.whatIfChecksDelta = jInt(wi, "checksDelta", 0);
		jStrVec(wi, "holdsOpened", snap.whatIfHoldsOpened);
		jStrVec(wi, "winsOpened", snap.whatIfWinsOpened);
	}

	if (const JsonValue* nb = root.get("nextBestUnlocks"); nb && nb->type == JsonValue::JSON_ARRAY)
	{
		for (size_t i = 0; i < nb->arrayValue.size(); ++i)
		{
			const JsonValue& o = nb->arrayValue[i];
			NextBestUnlockData row;
			row.itemName = jStr(&o, "itemName");
			row.checksOpened = jInt(&o, "checksOpened", 0);
			jStrVec(&o, "gatesOpened", row.gatesOpened);
			if (!row.itemName.empty())
				snap.nextBest.push_back(row);
		}
	}

	if (const JsonValue* itms = root.get("items"); itms && itms->type == JsonValue::JSON_ARRAY)
	{
		for (size_t i = 0; i < itms->arrayValue.size(); ++i)
		{
			const JsonValue& o = itms->arrayValue[i];
			TrackableItemData it;
			it.name = jStr(&o, "name");
			it.shortLabel = jStr(&o, "shortLabel", it.name);
			it.category = jStr(&o, "category", "unit");
			it.realCount = jInt(&o, "realCount", 0);
			it.simCount = jInt(&o, "simCount", it.realCount);
			if (!it.name.empty())
				snap.items.push_back(it);
		}
	}

	if (const JsonValue* maps = root.get("maps"); maps && maps->type == JsonValue::JSON_OBJECT)
	{
		for (auto it = maps->objectValue.begin(); it != maps->objectValue.end(); ++it)
		{
			const std::string& mk = it->first;
			const JsonValue& mo = it->second;
			Int mi = mapIndexFromKey(mk);
			MapData md;
			md.mapKey = mk;
			md.mapLeaf = jStr(&mo, "mapLeaf", mk);
			md.label = jStr(&mo, "label", mi >= 0 ? kMapDefaultLabels[mi] : mk);
			md.mappedImage = jStr(&mo, "mappedImage", "APMap_" + mk);
			md.worldWidth = (std::max)(100, jInt(&mo, "worldWidth", mi >= 0 ? kDefaultGeom[mi].width : 3000));
			md.worldHeight = (std::max)(100, jInt(&mo, "worldHeight", mi >= 0 ? kDefaultGeom[mi].height : 3000));
			if (const JsonValue* ps = mo.get("playerStart"); ps && ps->type == JsonValue::JSON_ARRAY && ps->arrayValue.size() >= 2)
			{
				md.playerStartX = static_cast<Real>(ps->arrayValue[0].numberValue);
				md.playerStartY = static_cast<Real>(ps->arrayValue[1].numberValue);
			}
			if (const JsonValue* eb = mo.get("enemyBase"); eb && eb->type == JsonValue::JSON_ARRAY && eb->arrayValue.size() >= 2)
			{
				md.enemyBaseX = static_cast<Real>(eb->arrayValue[0].numberValue);
				md.enemyBaseY = static_cast<Real>(eb->arrayValue[1].numberValue);
			}
			md.waterBarrierY = jInt(&mo, "waterBarrierY", -1);
			md.bridgeCount = jInt(&mo, "bridgeCount", 0);
			md.entryAllowed = jBool(&mo, "entryAllowed", FALSE);
			md.entryReason = jStr(&mo, "entryReason");
			md.bestGeneral = jStr(&mo, "bestGeneral");
			md.victoryLocationId = jInt(&mo, "victoryLocationId", 0);
			md.victoryRuntimeKey = jStr(&mo, "victoryRuntimeKey");
			md.victoryStatus = jStr(&mo, "victoryStatus", "unchecked");
			md.victoryHint = parseHint(mo.get("victoryHint"));

			if (const JsonValue* cnt = mo.get("counts"))
			{
				md.countTotal = jInt(cnt, "total", 0);
				md.countCleared = jInt(cnt, "cleared", 0);
				md.countInLogic = jInt(cnt, "inLogic", 0);
				md.countYellow = jInt(cnt, "yellow", 0);
				md.countHinted = jInt(cnt, "hinted", 0);
			}

			if (const JsonValue* rts = mo.get("routes"); rts && rts->type == JsonValue::JSON_OBJECT)
			{
				for (auto rit = rts->objectValue.begin(); rit != rts->objectValue.end(); ++rit)
				{
					const JsonValue& ro = rit->second;
					RouteData rd;
					rd.legal = jBool(&ro, "legal", FALSE);
					rd.unlocked = jBool(&ro, "unlocked", FALSE);
					rd.entryAllowed = jBool(&ro, "entryAllowed", FALSE);
					rd.opening = jBool(&ro, "opening", FALSE);
					rd.hold = jBool(&ro, "hold", FALSE);
					rd.win = jBool(&ro, "win", FALSE);
					rd.winHard = jBool(&ro, "winHard", FALSE);
					rd.hasCaptureBuildingKnown = (ro.get("hasCaptureBuilding") != nullptr);
					rd.hasCaptureBuilding = jBool(&ro, "hasCaptureBuilding", FALSE);
					rd.hasWaterCross = jBool(&ro, "hasWaterCross", FALSE);
					rd.hasWaterCrossCamp = jBool(&ro, "hasWaterCrossCamp", rd.hasWaterCross);
					if (const JsonValue* cf = ro.get("cashFloors"))
					{
						rd.cashOpen = jInt(cf, "opening", 3500);
						rd.cashHold = jInt(cf, "hold", 5000);
						rd.cashWin = jInt(cf, "win", 6000);
					}
					jStrVec(&ro, "pillars", rd.pillars);
					jStrVec(&ro, "missingOpening", rd.missingOpening);
					jStrVec(&ro, "missingHold", rd.missingHold);
					jStrVec(&ro, "missingWin", rd.missingWin);
					md.routes[rit->first] = rd;
				}
			}

			if (const JsonValue* cmps = mo.get("camps"); cmps && cmps->type == JsonValue::JSON_ARRAY)
			{
				for (size_t ci = 0; ci < cmps->arrayValue.size(); ++ci)
				{
					const JsonValue& co = cmps->arrayValue[ci];
					CampData cd;
					cd.clusterKey = jStr(&co, "clusterKey");
					cd.clusterId = jStr(&co, "clusterId");
					cd.displayName = jStr(&co, "displayName", cd.clusterKey);
					cd.tier = jStr(&co, "tier", "easy");
					cd.checkMode = jStr(&co, "checkMode", snap.campCheckGranularity);
					cd.clearRuntimeKey = jStr(&co, "clearRuntimeKey");
					cd.clearApLocationId = jInt(&co, "clearApLocationId", 0);
					cd.clearStatus = jStr(&co, "clearStatus", "unchecked");
					cd.clearHint = parseHint(co.get("clearHint"));
					cd.x = jReal(&co, "x", 0.0f);
					cd.y = jReal(&co, "y", 0.0f);
					cd.radius = jReal(&co, "radius", 140.0f);
					cd.defendRadius = jReal(&co, "defendRadius", 375.0f);
					cd.maxChaseRadius = jReal(&co, "maxChaseRadius", 500.0f);
					cd.hpMult = jReal(&co, "hpMult", 2.5f);
					cd.dmgMult = jReal(&co, "dmgMult", 1.0f);
					cd.veterancyRank = jInt(&co, "veterancyRank", 0);
					cd.offIsland = jBool(&co, "offIsland", FALSE);
					cd.state = jStr(&co, "state", "red");
					cd.logicState = jStr(&co, "logicState", cd.state);
					cd.simFlipped = jBool(&co, "simFlipped", FALSE);
					cd.bestGeneral = jStr(&co, "bestGeneral");
					cd.reason = jStr(&co, "reason");
					cd.total = jInt(&co, "total", 0);
					cd.saved = jInt(&co, "saved", 0);
					cd.confirmed = jInt(&co, "confirmed", 0);
					cd.remaining = jInt(&co, "remaining", 0);
					cd.hinted = jInt(&co, "hinted", 0);
					cd.hintFlags = jInt(&co, "hintFlags", -1);

					if (const JsonValue* sbg = co.get("stateByGeneral"); sbg && sbg->type == JsonValue::JSON_OBJECT)
					{
						for (auto sit = sbg->objectValue.begin(); sit != sbg->objectValue.end(); ++sit)
						{
							CampGenState cgs;
							if (sit->second.type == JsonValue::JSON_OBJECT)
							{
								cgs.state = jStr(&sit->second, "state", "red");
								cgs.reason = jStr(&sit->second, "reason");
							}
							else if (sit->second.type == JsonValue::JSON_STRING)
							{
								cgs.state = sit->second.stringValue;
							}
							cd.stateByGeneral[sit->first] = cgs;
						}
					}

					if (const JsonValue* defs = co.get("defenders"); defs && defs->type == JsonValue::JSON_ARRAY)
					{
						for (size_t di = 0; di < defs->arrayValue.size(); ++di)
						{
							const JsonValue& dob = defs->arrayValue[di];
							DefenderRowData dr;
							dr.tmpl = jStr(&dob, "template");
							dr.displayName = jStr(&dob, "displayName", dr.tmpl);
							dr.count = jInt(&dob, "count", 1);
							jStrVec(&dob, "upgrades", dr.upgrades);
							if (const JsonValue* bc = dob.get("bestCounter"); bc && bc->type == JsonValue::JSON_OBJECT)
							{
								dr.bestCounter.present = TRUE;
								dr.bestCounter.tmpl = jStr(bc, "template");
								dr.bestCounter.displayName = jStr(bc, "displayName", dr.bestCounter.tmpl);
								dr.bestCounter.code = jInt(bc, "code", 0);
								dr.bestCounter.ratio = jReal(bc, "ratio", 0.0f);
								dr.bestCounter.passes = jBool(bc, "passes", FALSE);
							}
							if (const JsonValue* nu = dob.get("nearestUnlock"); nu && nu->type == JsonValue::JSON_OBJECT)
							{
								dr.nearestUnlock.present = TRUE;
								dr.nearestUnlock.item = jStr(nu, "item");
								dr.nearestUnlock.tmpl = jStr(nu, "template");
								dr.nearestUnlock.displayName = jStr(nu, "displayName", dr.nearestUnlock.tmpl);
								dr.nearestUnlock.code = jInt(nu, "code", 0);
								dr.nearestUnlock.ratio = jReal(nu, "ratio", 0.0f);
							}
							cd.defenders.push_back(dr);
						}
					}

					if (const JsonValue* us = co.get("units"); us && us->type == JsonValue::JSON_ARRAY)
					{
						for (size_t ui = 0; ui < us->arrayValue.size(); ++ui)
						{
							const JsonValue& uo = us->arrayValue[ui];
							UnitCheckData ud;
							ud.unitKey = jStr(&uo, "unitKey");
							ud.apLocationId = jInt(&uo, "apLocationId", 0);
							ud.runtimeKey = jStr(&uo, "runtimeKey");
							ud.tmpl = jStr(&uo, "template");
							ud.displayName = jStr(&uo, "displayName", ud.tmpl);
							jStrVec(&uo, "upgrades", ud.upgrades);
							ud.status = jStr(&uo, "status", "unchecked");
							ud.hint = parseHint(uo.get("hint"));
							cd.units.push_back(ud);
						}
					}

					if (const JsonValue* pstates = co.get("pairStates"); pstates && pstates->type == JsonValue::JSON_OBJECT)
					{
						for (auto pit = pstates->objectValue.begin(); pit != pstates->objectValue.end(); ++pit)
						{
							const JsonValue& po = pit->second;
							CampPairState ps;
							ps.clearRuntimeKey = jStr(&po, "clearRuntimeKey");
							ps.clearApLocationId = jInt(&po, "clearApLocationId", 0);
							ps.clearStatus = jStr(&po, "clearStatus", "unchecked");
							ps.clearHint = parseHint(po.get("clearHint"));
							if (const JsonValue* pus = po.get("units"); pus && pus->type == JsonValue::JSON_ARRAY)
							{
								for (size_t pui = 0; pui < pus->arrayValue.size(); ++pui)
								{
									const JsonValue& puo = pus->arrayValue[pui];
									UnitCheckData ud;
									ud.unitKey = jStr(&puo, "unitKey");
									ud.apLocationId = jInt(&puo, "apLocationId", 0);
									ud.runtimeKey = jStr(&puo, "runtimeKey");
									ud.tmpl = jStr(&puo, "template");
									ud.displayName = jStr(&puo, "displayName", ud.tmpl);
									jStrVec(&puo, "upgrades", ud.upgrades);
									ud.status = jStr(&puo, "status", "unchecked");
									ud.hint = parseHint(puo.get("hint"));
									ps.units.push_back(ud);
								}
							}
							cd.pairStates[pit->first] = ps;
						}
					}

					// Supplement per_camp / pairStates metadata from slot data when Bridge JSON predates those fields.
					const ArchipelagoSlotData* sdCampRef = TheArchipelagoState->getMissionSelectionSlotData();
					if (!sdCampRef || !sdCampRef->isLoaded()) sdCampRef = TheArchipelagoState->getSlotData();
					if (const ArchipelagoSlotMap* smRef = (sdCampRef && sdCampRef->isLoaded()) ? sdCampRef->findMapByKey(AsciiString(mk.c_str())) : nullptr)
					{
						for (size_t sci = 0; sci < smRef->clusters.size(); ++sci)
						{
							const ArchipelagoSlotCluster& scRef = smRef->clusters[sci];
							if (scRef.clusterKey != AsciiString(cd.clusterKey.c_str())) continue;
							if (!scRef.checkMode.isEmpty() && cd.checkMode.empty())
								cd.checkMode = scRef.checkMode.str();
							if (cd.clearRuntimeKey.empty() && !scRef.clearRuntimeKey.isEmpty())
							{
								cd.clearRuntimeKey = scRef.clearRuntimeKey.str();
								cd.clearApLocationId = scRef.clearApLocationId;
							}
							if (cd.pairStates.empty() && !scRef.pairChecks.empty())
							{
								for (auto pit = scRef.pairChecks.begin(); pit != scRef.pairChecks.end(); ++pit)
								{
									CampPairState ps;
									ps.clearRuntimeKey = pit->second.clearRuntimeKey.str();
									ps.clearApLocationId = pit->second.clearApLocationId;
									ps.clearStatus = (!ps.clearRuntimeKey.empty() && TheArchipelagoState->isCheckComplete(pit->second.clearRuntimeKey)) ? "saved" : "unchecked";
									for (size_t pui = 0; pui < pit->second.units.size(); ++pui)
									{
										const ArchipelagoSlotPairUnitCheck& puc = pit->second.units[pui];
										UnitCheckData pud;
										pud.unitKey = puc.unitKey.str();
										pud.apLocationId = puc.apLocationId;
										pud.runtimeKey = puc.runtimeKey.str();
										for (size_t ui = 0; ui < cd.units.size(); ++ui)
										{
											if (cd.units[ui].unitKey == pud.unitKey)
											{
												pud.tmpl = cd.units[ui].tmpl;
												pud.displayName = cd.units[ui].displayName;
												break;
											}
										}
										pud.status = (!pud.runtimeKey.empty() && TheArchipelagoState->isCheckComplete(puc.runtimeKey)) ? "saved" : "unchecked";
										ps.units.push_back(pud);
									}
									cd.pairStates[pit->first.str()] = ps;
								}
							}
							break;
						}
					}

					md.camps.push_back(cd);
				}
			}

			const JsonValue* tbs = mo.get("capturedBuildings");
			if (!tbs) tbs = mo.get("techBuildings");
			if (tbs && tbs->type == JsonValue::JSON_ARRAY)
			{
				for (size_t bi = 0; bi < tbs->arrayValue.size(); ++bi)
				{
					const JsonValue& bo = tbs->arrayValue[bi];
					TechBuildingData tb;
					tb.buildingKey = jStr(&bo, "buildingKey");
					tb.runtimeKey = jStr(&bo, "runtimeKey");
					tb.apLocationId = jInt(&bo, "apLocationId", 0);
					tb.label = jStr(&bo, "label", tb.buildingKey);
					tb.tmpl = jStr(&bo, "template");
					if (tb.tmpl.empty()) tb.tmpl = jStr(&bo, "templateName");
					tb.safetyTier = jStr(&bo, "safetyTier", "Hold");
					if (const JsonValue* posObj = bo.get("position"); posObj && posObj->type == JsonValue::JSON_OBJECT)
					{
						tb.x = jReal(posObj, "x", 0.0f);
						tb.y = jReal(posObj, "y", 0.0f);
						tb.hasPosition = TRUE;
					}
					else if (bo.get("x") && bo.get("y"))
					{
						tb.x = jReal(&bo, "x", 0.0f);
						tb.y = jReal(&bo, "y", 0.0f);
						tb.hasPosition = TRUE;
					}
					tb.islandRestricted = jBool(&bo, "islandRestricted", FALSE);
					tb.status = jStr(&bo, "status", "unchecked");
					tb.logicState = jStr(&bo, "logicState", "unknown");
					tb.reason = jStr(&bo, "reason");
					if (const JsonValue* sbg = bo.get("stateByGeneral"); sbg && sbg->type == JsonValue::JSON_OBJECT)
					{
						for (auto sit = sbg->objectValue.begin(); sit != sbg->objectValue.end(); ++sit)
						{
							CampGenState tgs;
							if (sit->second.type == JsonValue::JSON_OBJECT)
							{
								tgs.state = jStr(&sit->second, "state", "red");
								tgs.reason = jStr(&sit->second, "reason");
							}
							else if (sit->second.type == JsonValue::JSON_STRING)
							{
								tgs.state = sit->second.stringValue;
							}
							tb.stateByGeneral[sit->first] = tgs;
						}
					}
					tb.hint = parseHint(bo.get("hint"));
					md.techBuildings.push_back(tb);
				}
			}
			else
			{
				const ArchipelagoSlotData* sdTbRef = TheArchipelagoState->getMissionSelectionSlotData();
				if (!sdTbRef || !sdTbRef->isLoaded()) sdTbRef = TheArchipelagoState->getSlotData();
				if (const ArchipelagoSlotMap* smRef = (sdTbRef && sdTbRef->isLoaded()) ? sdTbRef->findMapByKey(AsciiString(mk.c_str())) : nullptr)
				{
					for (size_t bi = 0; bi < smRef->capturedBuildings.size(); ++bi)
					{
						const ArchipelagoSlotCapturedBuilding& sb = smRef->capturedBuildings[bi];
						TechBuildingData tb;
						tb.buildingKey = sb.buildingKey.str();
						tb.runtimeKey = sb.runtimeKey.str();
						tb.apLocationId = sb.apLocationId;
						tb.label = sb.label.isNotEmpty() ? sb.label.str() : tb.buildingKey;
						tb.tmpl = sb.templateName.str();
						tb.safetyTier = sb.safetyTier.isNotEmpty() ? sb.safetyTier.str() : "Hold";
						tb.x = sb.position.x;
						tb.y = sb.position.y;
						tb.hasPosition = sb.hasPosition;
						tb.islandRestricted = sb.islandRestricted;
						tb.status = (!tb.runtimeKey.empty() && TheArchipelagoState->isCheckComplete(sb.runtimeKey)) ? "saved" : "unchecked";
						tb.logicState = md.entryAllowed ? "unknown" : "red";
						md.techBuildings.push_back(tb);
					}
				}
			}

			if (mk != "boss")
			{
				if (const JsonValue* pgvs = mo.get("perGeneralVictories"); pgvs && pgvs->type == JsonValue::JSON_ARRAY)
				{
					for (size_t vi = 0; vi < pgvs->arrayValue.size(); ++vi)
					{
						const JsonValue& pvo = pgvs->arrayValue[vi];
						PerGeneralVictoryData pvd;
						pvd.generalKey = jStr(&pvo, "generalKey");
						pvd.apLocationId = jInt(&pvo, "apLocationId", 0);
						pvd.runtimeKey = jStr(&pvo, "runtimeKey");
						if (pvd.generalKey.empty() || pvd.apLocationId <= 0) continue;
						pvd.cleared = jBool(&pvo, "cleared", FALSE);
						const Bool pConf = jBool(&pvo, "confirmed", FALSE);
						pvd.status = jStr(&pvo, "status", pConf ? "confirmed" : (pvd.cleared ? "saved" : "unchecked"));
						if (pvd.status == "confirmed" || pvd.status == "saved") pvd.cleared = TRUE;
						pvd.logicState = jStr(&pvo, "logicState", "unknown");
						pvd.reason = jStr(&pvo, "reason");
						pvd.hint = parseHint(pvo.get("hint"));
						md.perGeneralVictories.push_back(pvd);
					}
				}
				else
				{
					const ArchipelagoSlotData* sdPgvRef = TheArchipelagoState->getMissionSelectionSlotData();
					if (!sdPgvRef || !sdPgvRef->isLoaded()) sdPgvRef = TheArchipelagoState->getSlotData();
					if (const ArchipelagoSlotMap* smRef = (sdPgvRef && sdPgvRef->isLoaded()) ? sdPgvRef->findMapByKey(AsciiString(mk.c_str())) : nullptr)
					{
						for (size_t vi = 0; vi < smRef->perGeneralVictories.size(); ++vi)
						{
							const ArchipelagoSlotPerGeneralVictory& pv = smRef->perGeneralVictories[vi];
							if (pv.runtimeKey.isEmpty() || pv.apLocationId <= 0) continue;
							PerGeneralVictoryData pvd;
							pvd.generalKey = pv.generalKey.str();
							pvd.apLocationId = pv.apLocationId;
							pvd.runtimeKey = pv.runtimeKey.str();
							const Bool pvDone = TheArchipelagoState->isCheckComplete(pv.runtimeKey);
							pvd.cleared = pvDone;
							pvd.status = pvDone ? "saved" : "unchecked";
							pvd.logicState = "unknown";
							md.perGeneralVictories.push_back(pvd);
						}
					}
				}
			}

			if (const JsonValue* cr = mo.get("coalitionRoute"); cr && cr->type == JsonValue::JSON_OBJECT)
			{
				md.coalitionRoute.present = TRUE;
				md.coalitionRoute.legal = jBool(cr, "legal", FALSE);
				md.coalitionRoute.entryAllowed = jBool(cr, "entryAllowed", FALSE);
				md.coalitionRoute.opening = jBool(cr, "opening", FALSE);
				md.coalitionRoute.hold = jBool(cr, "hold", FALSE);
				md.coalitionRoute.win = jBool(cr, "win", FALSE);
				md.coalitionRoute.winHard = jBool(cr, "winHard", FALSE);
				md.coalitionRoute.cash = jInt(cr, "cash", snap.effectiveCash);
				md.coalitionRoute.holdEconomyCredit = jInt(cr, "holdEconomyCredit", 0);
				md.coalitionRoute.winEconomyCredit = jInt(cr, "winEconomyCredit", 0);
				if (const JsonValue* cf = cr->get("cashFloors"))
				{
					md.coalitionRoute.cashOpen = jInt(cf, "opening", 3500);
					md.coalitionRoute.cashHold = jInt(cf, "hold", 7500);
					md.coalitionRoute.cashWin = jInt(cf, "win", 8500);
				}
				jStrVec(cr, "unlockedGenerals", md.coalitionRoute.unlockedGenerals);
				jStrVec(cr, "pillars", md.coalitionRoute.pillars);
				if (const JsonValue* ao = cr->get("attribution"); ao && ao->type == JsonValue::JSON_OBJECT)
				{
					for (auto ait = ao->objectValue.begin(); ait != ao->objectValue.end(); ++ait)
					{
						if (ait->second.type == JsonValue::JSON_ARRAY)
						{
							std::vector<std::string> gs;
							for (size_t gi = 0; gi < ait->second.arrayValue.size(); ++gi)
								if (ait->second.arrayValue[gi].type == JsonValue::JSON_STRING)
									gs.push_back(ait->second.arrayValue[gi].stringValue);
							md.coalitionRoute.attribution[ait->first] = gs;
						}
					}
				}
				if (const JsonValue* po = cr->get("pillarAttribution"); po && po->type == JsonValue::JSON_OBJECT)
				{
					for (auto pit = po->objectValue.begin(); pit != po->objectValue.end(); ++pit)
					{
						if (pit->second.type == JsonValue::JSON_ARRAY)
						{
							std::vector<std::string> gs;
							for (size_t gi = 0; gi < pit->second.arrayValue.size(); ++gi)
								if (pit->second.arrayValue[gi].type == JsonValue::JSON_STRING)
									gs.push_back(pit->second.arrayValue[gi].stringValue);
							md.coalitionRoute.pillarAttribution[pit->first] = gs;
						}
					}
				}
			}

			snap.maps[mk] = md;
		}
	}

	g_view.snap = snap;
	g_view.lastStateMtime = mt;
}

static void writeLogicMapRequests()
{
	if (!TheArchipelagoState) return;
	std::string path = std::string(TheArchipelagoState->getBridgeDirectoryPath().str()) + "\\Logic-Map-Requests.json";
	std::ostringstream ss;
	ss << "{\n"
	   << "  \"schemaVersion\": 1,\n"
	   << "  \"whatIf\": {\n"
	   << "    \"requestId\": " << g_view.localRequestId << ",\n"
	   << "    \"virtualAdd\": [";
	for (size_t i = 0; i < g_view.virtualAdd.size(); ++i)
	{
		if (i > 0) ss << ", ";
		ss << "\"" << jsonEscape(g_view.virtualAdd[i]) << "\"";
	}
	ss << "],\n    \"virtualRemove\": [";
	for (size_t i = 0; i < g_view.virtualRemove.size(); ++i)
	{
		if (i > 0) ss << ", ";
		ss << "\"" << jsonEscape(g_view.virtualRemove[i]) << "\"";
	}
	ss << "],\n    \"cashDeltaCopies\": " << g_view.cashDeltaCopies << ",\n";
	if (g_view.comfortOverride.empty())
		ss << "    \"comfortOverride\": null\n";
	else
		ss << "    \"comfortOverride\": \"" << jsonEscape(g_view.comfortOverride) << "\"\n";
	ss << "  },\n  \"hintQueue\": [";
	for (size_t i = 0; i < g_view.hintQueue.size(); ++i)
	{
		if (i > 0) ss << ", ";
		ss << "{\"nonce\": \"" << jsonEscape(g_view.hintQueue[i].nonce)
		   << "\", \"locationId\": " << g_view.hintQueue[i].locationId << "}";
	}
	ss << "]\n}\n";
	atomicWriteTextFile(path, ss.str());
}

static void pollFilesIfDue()
{
	UnsignedInt64 t = nowMs();
	if (t - g_view.lastThemePollMs >= 900)
	{
		g_view.lastThemePollMs = t;
		loadTheme(FALSE);
	}
	if (t - g_view.lastStatePollMs >= 200)
	{
		g_view.lastStatePollMs = t;
		loadLogicMapState(FALSE);
	}
}

// -----------------------------------------------------------------------------
// Live local check overlay + effective camp state helper
// -----------------------------------------------------------------------------
static Bool isUnitLocallyDone(const UnitCheckData& u)
{
	if (u.status == "confirmed" || u.status == "saved") return TRUE;
	if (TheArchipelagoState && !u.runtimeKey.empty() && TheArchipelagoState->isCheckComplete(AsciiString(u.runtimeKey.c_str())))
		return TRUE;
	return FALSE;
}

static Bool isUnitConfirmed(const UnitCheckData& u)
{
	return u.status == "confirmed";
}

static const CampPairState* activePairStateForCamp(const CampData& c, const std::string& mapKey = "")
{
	const std::string& effMap = mapKey.empty() ? g_view.selectedMap : mapKey;
	if (!g_view.snap.pairSpecificCamps || effMap == "boss" || c.pairStates.empty())
		return nullptr;
	if (!g_view.selectedGeneral.empty())
	{
		auto it = c.pairStates.find(g_view.selectedGeneral);
		if (it != c.pairStates.end()) return &it->second;
	}
	if (!c.bestGeneral.empty())
	{
		auto it = c.pairStates.find(c.bestGeneral);
		if (it != c.pairStates.end()) return &it->second;
	}
	return nullptr;
}

static Bool isTechBuildingLocallyDone(const TechBuildingData& tb, Bool* outConfirmed = nullptr)
{
	Bool conf = (tb.status == "confirmed");
	if (outConfirmed) *outConfirmed = conf;
	if (conf || tb.status == "saved") return TRUE;
	if (TheArchipelagoState && !tb.runtimeKey.empty()
		&& TheArchipelagoState->isCheckComplete(AsciiString(tb.runtimeKey.c_str())))
		return TRUE;
	return FALSE;
}

static Bool hasCaptureBuildingOwnedForRoute(const RouteData* rt, const std::string& genKey)
{
	if (rt && rt->hasCaptureBuildingKnown)
		return rt->hasCaptureBuilding;

	const Int genIdx = generalIndexFromKey(genKey);
	if (!g_view.snap.items.empty())
	{
		if (g_view.snap.upgradeScope == "per_general")
		{
			static const char* const kGenUpgradeTags[9] = {
				"Air Force", "Laser", "Superweapon",
				"Tank", "Infantry", "Nuke",
				"Toxin", "Demolition", "Stealth"
			};
			if (genIdx >= 0 && genIdx < 9)
			{
				const std::string tag = kGenUpgradeTags[genIdx];
				for (size_t i = 0; i < g_view.snap.items.size(); ++i)
				{
					const TrackableItemData& it = g_view.snap.items[i];
					if (it.name.find("Capture Building (") == 0 && it.name.find(tag) != std::string::npos)
						return it.simCount > 0 ? TRUE : FALSE;
				}
			}
		}
		else
		{
			for (size_t i = 0; i < g_view.snap.items.size(); ++i)
			{
				const TrackableItemData& it = g_view.snap.items[i];
				if (it.name == "Capture Building" || it.name == "Free Capture Building")
					return it.simCount > 0 ? TRUE : FALSE;
			}
		}
	}

	if (TheArchipelagoState && genIdx >= 0)
		return TheArchipelagoState->hasCaptureBuildingForGeneral(genIdx);
	return FALSE;
}

static std::string effectiveTechBuildingState(const TechBuildingData& tb, const MapData& md, const RouteData* rt, std::string* outReason = nullptr)
{
	Bool conf = FALSE;
	if (isTechBuildingLocallyDone(tb, &conf))
	{
		if (outReason) *outReason = conf ? "Capture confirmed on AP server" : "Captured (saved locally)";
		return conf ? "cleared_confirmed" : "cleared_saved";
	}
	if (!g_view.selectedGeneral.empty())
	{
		auto it = tb.stateByGeneral.find(g_view.selectedGeneral);
		if (it != tb.stateByGeneral.end() && !it->second.state.empty())
		{
			if (outReason) *outReason = it->second.reason.empty() ? tb.reason : it->second.reason;
			return it->second.state;
		}
	}
	else if (!tb.logicState.empty() && tb.logicState != "unknown")
	{
		if (outReason) *outReason = tb.reason;
		return tb.logicState;
	}

	if (rt == nullptr)
	{
		if (!g_view.selectedGeneral.empty())
		{
			if (!md.routes.empty())
			{
				if (outReason) *outReason = "General locked";
				return "red";
			}
			if (TheArchipelagoState && !md.mapLeaf.empty())
			{
				const Int gi = generalIndexFromKey(g_view.selectedGeneral);
				if (gi >= 0 && !TheArchipelagoState->canEnterChallengeMapAsGeneral(AsciiString(md.mapLeaf.c_str()), gi))
				{
					if (outReason) *outReason = (g_view.selectedGeneral == md.mapKey) ? "Mirror matchup (illegal)" : "Mission entry locked";
					return "red";
				}
			}
		}
		if (outReason) *outReason = md.entryAllowed ? tb.reason : "Mission entry locked";
		return md.entryAllowed ? "unknown" : "red";
	}

	if (!rt->legal || !rt->unlocked || !rt->entryAllowed)
	{
		if (outReason)
		{
			*outReason = !rt->legal ? "Mirror matchup (illegal)"
				: !rt->unlocked ? "General locked" : "Mission entry locked";
		}
		return "red";
	}

	std::string routeGenKey = !g_view.selectedGeneral.empty() ? g_view.selectedGeneral : md.bestGeneral;
	for (auto rit = md.routes.begin(); rit != md.routes.end(); ++rit)
	{
		if (&rit->second == rt)
		{
			routeGenKey = rit->first;
			break;
		}
	}

	if (!hasCaptureBuildingOwnedForRoute(rt, routeGenKey))
	{
		if (outReason) *outReason = "Capture Building";
		return "red";
	}

	const Bool isIsland = tb.islandRestricted || (md.mapKey == "superweapon" && tb.y > 1340.0f);
	if (isIsland && !rt->hasWaterCrossCamp)
	{
		if (outReason) *outReason = "Off-island: requires air or Sneak Attack crossing";
		return "red";
	}

	const AsciiString tierAscii(tb.safetyTier.c_str());
	if (tierAscii.compareNoCase("win") == 0)
		return rt->win ? "green" : (rt->hold || rt->winHard) ? "yellow" : "red";
	if (tierAscii.compareNoCase("hold") == 0)
		return rt->hold ? "green" : rt->opening ? "yellow" : "red";
	return rt->opening ? "green_strong" : "red";
}

static Bool isPerGeneralVictoryLocallyDone(const PerGeneralVictoryData& pv, Bool* outConfirmed = nullptr)
{
	Bool conf = (pv.status == "confirmed");
	if (outConfirmed) *outConfirmed = conf;
	if (conf || pv.status == "saved" || pv.cleared) return TRUE;
	if (TheArchipelagoState && !pv.runtimeKey.empty()
		&& TheArchipelagoState->isCheckComplete(AsciiString(pv.runtimeKey.c_str())))
		return TRUE;
	return FALSE;
}

static std::string effectivePerGeneralVictoryState(const PerGeneralVictoryData& pv, const MapData& md)
{
	Bool conf = FALSE;
	if (isPerGeneralVictoryLocallyDone(pv, &conf))
		return conf ? "cleared_confirmed" : "cleared_saved";
	if (!pv.logicState.empty() && pv.logicState != "unknown")
		return pv.logicState;
	auto rit = md.routes.find(pv.generalKey);
	if (rit != md.routes.end())
	{
		const RouteData& r = rit->second;
		if (!r.legal || !r.unlocked || !r.entryAllowed) return "red";
		if (r.win) return "green";
		if (r.hold || r.winHard) return "yellow";
		return "red";
	}
	if (md.routes.empty())
	{
		if (TheArchipelagoState && !md.mapLeaf.empty())
		{
			const Int gi = generalIndexFromKey(pv.generalKey);
			if (gi >= 0 && !TheArchipelagoState->canEnterChallengeMapAsGeneral(AsciiString(md.mapLeaf.c_str()), gi))
				return "red";
		}
		return md.entryAllowed ? "unknown" : "red";
	}
	return "red";
}

static void computeLiveCampCounts(const CampData& c, Int& outTotal, Int& outSaved, Int& outConfirmed, Int& outRem, Int& outHinted, const std::string& mapKey = "")
{
	const std::string& effMap = mapKey.empty() ? g_view.selectedMap : mapKey;
	if (g_view.snap.pairSpecificCamps && effMap != "boss" && !c.pairStates.empty() && g_view.selectedGeneral.empty())
	{
		outTotal = 0;
		outSaved = 0;
		outConfirmed = 0;
		outHinted = 0;
		for (auto pit = c.pairStates.begin(); pit != c.pairStates.end(); ++pit)
		{
			const CampPairState& pair = pit->second;
			if (c.checkMode == "per_camp")
			{
				outTotal += 1;
				const Bool conf = (pair.clearStatus == "confirmed");
				const Bool done = conf || (pair.clearStatus == "saved")
					|| (TheArchipelagoState && !pair.clearRuntimeKey.empty()
						&& TheArchipelagoState->isCheckComplete(AsciiString(pair.clearRuntimeKey.c_str())));
				if (conf) outConfirmed++;
				if (done) outSaved++;
				else if (pair.clearHint.present) outHinted++;
			}
			else
			{
				outTotal += static_cast<Int>(pair.units.size());
				for (size_t ui = 0; ui < pair.units.size(); ++ui)
				{
					const Bool conf = isUnitConfirmed(pair.units[ui]);
					const Bool done = isUnitLocallyDone(pair.units[ui]);
					if (conf) outConfirmed++;
					if (done) outSaved++;
					else if (pair.units[ui].hint.present) outHinted++;
				}
			}
		}
		outRem = outTotal - outSaved;
		return;
	}
	const CampPairState* ps = activePairStateForCamp(c, mapKey);
	if (c.checkMode == "per_camp")
	{
		const std::string& st = ps ? ps->clearStatus : c.clearStatus;
		const std::string& rkey = ps ? ps->clearRuntimeKey : c.clearRuntimeKey;
		const HintData& hint = ps ? ps->clearHint : c.clearHint;
		outTotal = 1;
		Bool conf = (st == "confirmed");
		Bool done = conf || (st == "saved")
			|| (TheArchipelagoState && !rkey.empty() && TheArchipelagoState->isCheckComplete(AsciiString(rkey.c_str())));
		outConfirmed = conf ? 1 : 0;
		outSaved = done ? 1 : 0;
		outHinted = (!done && hint.present) ? 1 : 0;
		outRem = outTotal - outSaved;
		return;
	}
	const std::vector<UnitCheckData>& unitList = (ps && !ps->units.empty()) ? ps->units : c.units;
	outTotal = static_cast<Int>(unitList.size());
	outSaved = 0;
	outConfirmed = 0;
	outHinted = 0;
	for (size_t i = 0; i < unitList.size(); ++i)
	{
		Bool conf = isUnitConfirmed(unitList[i]);
		Bool done = isUnitLocallyDone(unitList[i]);
		if (conf) outConfirmed++;
		if (done) outSaved++;
		else if (unitList[i].hint.present) outHinted++;
	}
	outRem = outTotal - outSaved;
}

static std::string effectiveCampState(const CampData& c, std::string* outReason = nullptr, const std::string& mapKey = "")
{
	Int tot, sav, conf, rem, hnt;
	computeLiveCampCounts(c, tot, sav, conf, rem, hnt, mapKey);
	if (tot > 0 && conf == tot)
	{
		if (outReason) *outReason = "All checks confirmed on AP server";
		return "cleared_confirmed";
	}
	if (tot > 0 && sav == tot)
	{
		if (outReason) *outReason = "All checks cleared (saved locally)";
		return "cleared_saved";
	}
	if (!g_view.selectedGeneral.empty())
	{
		auto it = c.stateByGeneral.find(g_view.selectedGeneral);
		if (it != c.stateByGeneral.end() && !it->second.state.empty())
		{
			if (outReason) *outReason = it->second.reason.empty() ? c.reason : it->second.reason;
			return it->second.state;
		}
	}
	if (outReason) *outReason = c.reason;
	return c.logicState.empty() ? c.state : c.logicState;
}

static Bool isInLogicState(const std::string& st)
{
	return st == "green_strong" || st == "green";
}

static Bool isClearedState(const std::string& st)
{
	return st == "cleared_confirmed" || st == "cleared_saved";
}

static Int scoreRouteForAutoSelection(const RouteData& r)
{
	return (r.entryAllowed ? 256 : 0)
		+ (r.unlocked ? 128 : 0)
		+ (r.win ? 64 : 0)
		+ (r.hold ? 32 : 0)
		+ (r.opening ? 16 : 0)
		+ (r.winHard ? 4 : 0)
		+ (r.legal ? 1 : 0);
}

static const RouteData* activeRouteForMap(const MapData& md, std::string* outGenKey = nullptr)
{
	if (!g_view.selectedGeneral.empty())
	{
		auto it = md.routes.find(g_view.selectedGeneral);
		if (outGenKey) *outGenKey = g_view.selectedGeneral;
		return (it != md.routes.end()) ? &it->second : nullptr;
	}
	if (!md.bestGeneral.empty())
	{
		auto it = md.routes.find(md.bestGeneral);
		if (it != md.routes.end() && (!md.entryAllowed || it->second.entryAllowed))
		{
			if (outGenKey) *outGenKey = md.bestGeneral;
			return &it->second;
		}
	}
	const RouteData* bestRt = nullptr;
	std::string bestKey;
	Int bestScore = -1;
	for (auto it = md.routes.begin(); it != md.routes.end(); ++it)
	{
		if (md.entryAllowed && !it->second.entryAllowed)
			continue;
		const Int sc = scoreRouteForAutoSelection(it->second);
		if (sc > bestScore)
		{
			bestScore = sc;
			bestRt = &it->second;
			bestKey = it->first;
		}
	}
	if (!bestRt)
	{
		for (auto it = md.routes.begin(); it != md.routes.end(); ++it)
		{
			const Int sc = scoreRouteForAutoSelection(it->second);
			if (sc > bestScore)
			{
				bestScore = sc;
				bestRt = &it->second;
				bestKey = it->first;
			}
		}
	}
	if (bestRt)
	{
		if (outGenKey) *outGenKey = bestKey;
		return bestRt;
	}
	if (outGenKey) outGenKey->clear();
	return nullptr;
}

static RGBA stateRgba(const std::string& st)
{
	const LogicMapTheme& th = g_view.theme;
	if (st == "green_strong") return th.stateGreenStrong;
	if (st == "green") return th.stateGreen;
	if (st == "yellow") return th.stateYellow;
	if (st == "red") return th.stateRed;
	if (st == "cleared_confirmed") return th.stateClearedConfirmed;
	if (st == "cleared_saved") return th.stateClearedSaved;
	return th.stateUnknown;
}

static RGBA hintRgba(Int flags)
{
	const LogicMapTheme& th = g_view.theme;
	if ((flags & 1) != 0) return th.hintProgression;
	if ((flags & 4) != 0) return th.hintTrap;
	if ((flags & 2) != 0) return th.hintUseful;
	return th.hintFiller;
}

static RGBA factionRgbaForKey(const std::string& key)
{
	const LogicMapTheme& th = g_view.theme;
	if (key == "air_force" || key == "laser" || key == "superweapon") return th.factionUSA;
	if (key == "tank" || key == "nuke" || key == "infantry") return th.factionChina;
	if (key == "stealth" || key == "toxin" || key == "demolition") return th.factionGLA;
	return th.factionBoss;
}

// Mission-victory location rendered as a real logic location on the Enemy HQ marker.
static RGBA victoryRgba(const MapData& md, const RouteData* rt)
{
	const LogicMapTheme& th = g_view.theme;
	if (md.victoryStatus == "confirmed") return th.stateClearedConfirmed;
	if (md.victoryStatus == "saved"
		|| (TheArchipelagoState && !md.victoryRuntimeKey.empty()
			&& TheArchipelagoState->isCheckComplete(AsciiString(md.victoryRuntimeKey.c_str()))))
		return th.stateClearedSaved;
	Bool entry = rt ? rt->entryAllowed : md.entryAllowed;
	if (entry && rt && rt->win) return th.stateGreen;
	if (entry && rt && (rt->hold || rt->winHard)) return th.stateYellow;
	return th.stateRed;
}

static const Image* getMapMappedImage(const MapData& md)
{
	auto it = g_view.mapImages.find(md.mapKey);
	if (it != g_view.mapImages.end()) return it->second;
	const Image* img = nullptr;
	if (TheMappedImageCollection)
		img = TheMappedImageCollection->findImageByName(md.mappedImage.c_str());
	g_view.mapImages[md.mapKey] = img;
	return img;
}

static const Image* getUnitCameo(const std::string& tmplName)
{
	if (tmplName.empty()) return nullptr;
	auto it = g_view.unitCameos.find(tmplName);
	if (it != g_view.unitCameos.end()) return it->second;
	const Image* img = nullptr;
	if (TheThingFactory)
	{
		const ThingTemplate* tt = TheThingFactory->findTemplate(AsciiString(tmplName.c_str()));
		if (tt) img = tt->getButtonImage();
	}
	g_view.unitCameos[tmplName] = img;
	return img;
}

static Bool hasLocalWhatIf()
{
	return !g_view.virtualAdd.empty() || !g_view.virtualRemove.empty()
		|| g_view.cashDeltaCopies != 0 || !g_view.comfortOverride.empty();
}

static Int countInVec(const std::vector<std::string>& v, const std::string& key)
{
	Int n = 0;
	for (size_t i = 0; i < v.size(); ++i)
		if (v[i] == key) n++;
	return n;
}

static Bool removeOneFromVec(std::vector<std::string>& v, const std::string& key)
{
	for (auto it = v.begin(); it != v.end(); ++it)
	{
		if (*it == key) { v.erase(it); return TRUE; }
	}
	return FALSE;
}

static std::string detectLiveChallengeMapKey()
{
	if (!TheGlobalData || TheGlobalData->m_mapName.isEmpty())
		return "";
	std::string leaf = APMapNames::leafFromPath(TheGlobalData->m_mapName.str());
	for (Int i = 0; i < kMapCount; ++i)
	{
		if (APMapNames::matches(kMapOrder[i], leaf.c_str()))
			return kMapOrder[i];
	}
	return "";
}

static std::string formatCash(Int amount)
{
	char buf[32];
	if (amount >= 1000)
		std::snprintf(buf, sizeof(buf), "$%d,%03d", amount / 1000, std::abs(amount % 1000));
	else
		std::snprintf(buf, sizeof(buf), "$%d", amount);
	return buf;
}

// -----------------------------------------------------------------------------
// Low-level W3DDisplay vector primitives
// -----------------------------------------------------------------------------
static void pushHit(Int x, Int y, Int w, Int h, HitAction action, Int intArg = 0, const std::string& s1 = "", const std::string& s2 = "", Int intArg2 = 0)
{
	if (w <= 0 || h <= 0) return;
	HitRect hr;
	hr.x = x; hr.y = y; hr.w = w; hr.h = h;
	hr.action = action; hr.intArg = intArg; hr.intArg2 = intArg2;
	hr.strArg = s1; hr.strArg2 = s2;
	g_view.hits.push_back(hr);
}

static void drawCornerTicks(Int x, Int y, Int w, Int h, Int len, Real thickness, Color col)
{
	if (len <= 0 || !TheDisplay) return;
	Int l = (std::min)(len, (std::min)(w / 3, h / 3));
	TheDisplay->drawLine(x, y, x + l, y, thickness, col);
	TheDisplay->drawLine(x, y, x, y + l, thickness, col);
	TheDisplay->drawLine(x + w - l, y, x + w, y, thickness, col);
	TheDisplay->drawLine(x + w, y, x + w, y + l, thickness, col);
	TheDisplay->drawLine(x, y + h, x + l, y + h, thickness, col);
	TheDisplay->drawLine(x, y + h - l, x, y + h, thickness, col);
	TheDisplay->drawLine(x + w - l, y + h, x + w, y + h, thickness, col);
	TheDisplay->drawLine(x + w, y + h - l, x + w, y + h, thickness, col);
}

static Color scaleAlpha(Color c, Real m)
{
	if (m >= 0.999f) return c;
	UnsignedInt cu = static_cast<UnsignedInt>(c);
	UnsignedInt a = (cu >> 24) & 0xFFu;
	a = static_cast<UnsignedInt>(static_cast<Real>(a) * (std::max)(0.0f, m) + 0.5f);
	if (a > 255u) a = 255u;
	return static_cast<Color>((cu & 0x00FFFFFFu) | (a << 24));
}

// v3 chamfered ZH plate: TL + BR 45-degree cuts. Fill = 2c+1 non-overlapping drawFillRect rows (safe with alpha).
static Int chamferFor(Int w, Int h, Bool isSmall)
{
	const LogicMapTheme& th = g_view.theme;
	Int base = isSmall ? th.chamferSmallPx1080 : th.chamferPx1080;
	if (base <= 0) return 0;
	Int c = sc(base, 2);
	return (std::max)(0, (std::min)(c, (std::min)(w, h) / 3));
}

static void drawChamferFill(Int x, Int y, Int w, Int h, Int c, Color col)
{
	if (!TheDisplay || w <= 0 || h <= 0) return;
	if (c <= 0 || h <= 2 * c)
	{
		TheDisplay->drawFillRect(x, y, w, h, col);
		return;
	}
	for (Int i = 0; i < c; ++i)
	{
		TheDisplay->drawFillRect(x + c - i, y + i, w - (c - i), 1, col);   // top rows (TL cut)
		TheDisplay->drawFillRect(x, y + h - 1 - i, w - (c - i), 1, col);   // bottom rows (BR cut)
	}
	TheDisplay->drawFillRect(x, y + c, w, h - 2 * c, col);
}

static void drawChamferOutline(Int x, Int y, Int w, Int h, Int c, Real width, Color col)
{
	if (!TheDisplay || w <= 1 || h <= 1) return;
	if (c <= 0 || h <= 2 * c)
	{
		TheDisplay->drawOpenRect(x, y, w, h, width, col);
		return;
	}
	Int r = x + w - 1, b = y + h - 1;
	TheDisplay->drawLine(x + c, y, r, y, width, col);
	TheDisplay->drawLine(r, y, r, b - c, width, col);
	TheDisplay->drawLine(r, b - c, r - c, b, width, col);
	TheDisplay->drawLine(r - c, b, x, b, width, col);
	TheDisplay->drawLine(x, b, x, y + c, width, col);
	TheDisplay->drawLine(x, y + c, x + c, y, width, col);
}

static Color shadeColor(Color c, Int dR, Int dG, Int dB, Int dA = 0)
{
	UnsignedInt cu = static_cast<UnsignedInt>(c);
	Int a = static_cast<Int>((cu >> 24) & 0xFFu) + dA;
	Int r = static_cast<Int>((cu >> 16) & 0xFFu) + dR;
	Int g = static_cast<Int>((cu >> 8) & 0xFFu) + dG;
	Int b = static_cast<Int>(cu & 0xFFu) + dB;
	auto cl = [](Int v) -> UnsignedByte { return static_cast<UnsignedByte>(v < 0 ? 0 : (v > 255 ? 255 : v)); };
	return GameMakeColor(cl(r), cl(g), cl(b), cl(a));
}

static Color lerpColor(Color c0, Color c1, Real t)
{
	if (t <= 0.0f) return c0;
	if (t >= 1.0f) return c1;
	UnsignedInt u0 = static_cast<UnsignedInt>(c0), u1 = static_cast<UnsignedInt>(c1);
	auto ch = [&](Int shift) -> UnsignedByte {
		Real v0 = static_cast<Real>((u0 >> shift) & 0xFFu);
		Real v1 = static_cast<Real>((u1 >> shift) & 0xFFu);
		Int v = static_cast<Int>(v0 + (v1 - v0) * t + 0.5f);
		return static_cast<UnsignedByte>(v < 0 ? 0 : (v > 255 ? 255 : v));
	};
	return GameMakeColor(ch(16), ch(8), ch(0), ch(24));
}

// Smooth vertical gradient using non-overlapping bands (zero alpha seams, D3D8-native fast).
static void drawGradRectV(Int x, Int y, Int w, Int h, Color topCol, Color botCol, Int bands = 8)
{
	if (!TheDisplay || w <= 0 || h <= 0) return;
	Int n = (std::max)(1, (std::min)(bands, h));
	for (Int i = 0; i < n; ++i)
	{
		Int y0 = y + (i * h) / n;
		Int y1 = y + ((i + 1) * h) / n;
		if (y1 <= y0) continue;
		Real t = (n > 1) ? static_cast<Real>(i) / static_cast<Real>(n - 1) : 0.0f;
		TheDisplay->drawFillRect(x, y0, w, y1 - y0, lerpColor(topCol, botCol, t));
	}
}

// Smooth horizontal edge->center->edge metallic sheen matching Zero Hour's active/hovered bar.
static void drawCenterGlowBar(Int x, Int y, Int w, Int h, Color edgeCol, Color midCol, Int bands = 48)
{
	if (!TheDisplay || w <= 0 || h <= 0) return;
	Int n = (std::max)(16, (std::min)(bands, (std::max)(16, w / 6)));
	for (Int i = 0; i < n; ++i)
	{
		Int x0 = x + (i * w) / n;
		Int x1 = x + ((i + 1) * w) / n;
		if (x1 <= x0) continue;
		Real u = (static_cast<Real>(i) + 0.5f) / static_cast<Real>(n);
		Real glow = 1.0f - std::fabs(u * 2.0f - 1.0f);
		glow = glow * (2.0f - glow);
		Color c = lerpColor(edgeCol, midCol, glow);
		TheDisplay->drawFillRect(x0, y, x1 - x0, h, c);
	}
	Int glossH = (std::max)(2, (h * 45) / 100);
	TheDisplay->drawFillRect(x + 1, y + 1, (std::max)(1, w - 2), glossH, GameMakeColor(205, 224, 255, 22));
}

// Classic Zero Hour Remastered machined-steel interactive button:
// Sleek 1px hardware rim + subtle 1px inner specular highlight over brushed smoked metal / center-glow.
static void drawBevelBox(Int x, Int y, Int w, Int h, Color baseCol, Color borderCol,
	Bool highlighted = FALSE, Bool recessed = FALSE, Color accentLeft = 0)
{
	if (!TheDisplay || w <= 4 || h <= 4) return;
	TheDisplay->drawOpenRect(x - 1, y - 1, w + 2, h + 2, 1.0f, GameMakeColor(0, 0, 0, 130));
	if (highlighted)
	{
		Color edgeC = shadeColor(baseCol, -12, -16, -20, 0);
		Color midC = shadeColor(baseCol, 12, 16, 22, 0);
		drawCenterGlowBar(x, y, w, h, edgeC, midC, 48);
		TheDisplay->drawFillRect(x + 1, y + 1, w - 2, 1, GameMakeColor(200, 222, 248, 56));
		TheDisplay->drawFillRect(x + 1, y + h - 2, w - 2, 1, GameMakeColor(6, 12, 22, 125));
	}
	else if (recessed)
	{
		drawGradRectV(x, y, w, h, shadeColor(baseCol, -4, -5, -7, 0), shadeColor(baseCol, 4, 5, 7, 0), 5);
		TheDisplay->drawFillRect(x + 1, y + 1, w - 2, 1, GameMakeColor(0, 0, 0, 115));
		TheDisplay->drawFillRect(x + 1, y + h - 2, w - 2, 1, GameMakeColor(175, 194, 218, 34));
	}
	else
	{
		drawGradRectV(x, y, w, h, shadeColor(baseCol, 10, 12, 15, 0), shadeColor(baseCol, -5, -6, -8, 0), 6);
		TheDisplay->drawFillRect(x + 1, y + 1, w - 2, 1, GameMakeColor(196, 212, 232, 36));
		TheDisplay->drawFillRect(x + 1, y + h - 2, w - 2, 1, GameMakeColor(4, 6, 10, 110));
	}
	Color hiRim = shadeColor(borderCol, 16, 18, 22);
	Color loRim = shadeColor(borderCol, -22, -26, -30);
	TheDisplay->drawLine(x, y, x + w - 1, y, 1.0f, hiRim);
	TheDisplay->drawLine(x, y, x, y + h - 1, 1.0f, hiRim);
	TheDisplay->drawLine(x, y + h - 1, x + w - 1, y + h - 1, 1.0f, loRim);
	TheDisplay->drawLine(x + w - 1, y, x + w - 1, y + h - 1, 1.0f, loRim);
	if (accentLeft != 0 && h > 6)
		TheDisplay->drawFillRect(x + 1, y + 1, sc(3, 2), h - 2, accentLeft);
}

// Quiet hairline interior card / chip / badge (keeps visual focus on the content, not thick borders!)
static void drawInfoCard(Int x, Int y, Int w, Int h, Color baseCol, Color borderCol,
	Bool highlighted = FALSE, Bool recessed = FALSE, Color accentLeft = 0)
{
	if (!TheDisplay || w <= 2 || h <= 2) return;
	if (highlighted)
	{
		Color edgeC = shadeColor(baseCol, -10, -14, -18, 0);
		Color midC = shadeColor(baseCol, 10, 14, 20, 0);
		drawCenterGlowBar(x, y, w, h, edgeC, midC, 40);
	}
	else if (recessed)
	{
		TheDisplay->drawFillRect(x, y, w, h, baseCol);
		TheDisplay->drawFillRect(x + 1, y + 1, w - 2, 1, GameMakeColor(0, 0, 0, 85));
	}
	else
	{
		drawGradRectV(x, y, w, h, shadeColor(baseCol, 5, 6, 8, 0), shadeColor(baseCol, -3, -4, -5, 0), 4);
	}
	TheDisplay->drawOpenRect(x, y, w, h, 1.0f, borderCol);
	if (accentLeft != 0 && h > 6)
		TheDisplay->drawFillRect(x + 1, y + 1, sc(3, 2), h - 2, accentLeft);
}

// Zero Hour Classic Remastered (v8) machined console plate:
// Sculpted brushed-steel outer housing rail (matching the in-game Zero Hour HUD bar!)
// framing a translucent smoked-glass interior well with subtle top reflection & corner hardware ticks.
static void drawPanel(Int x, Int y, Int w, Int h, Color bg, Color border, Bool withTicks = FALSE, Color tickCol = 0, Color accent = 0)
{
	if (!TheDisplay || w <= 0 || h <= 0) return;
	const LogicMapTheme& th = g_view.theme;
	Int rail = (w > sc(120) && h > sc(60)) ? sc(4, 3) : sc(2, 1);

	// 1) Deep outer drop frame so the metallic housing lifts off the live 3D battlefield
	TheDisplay->drawOpenRect(x - 1, y - 1, w + 2, h + 2, 1.5f * strokeUnit(), GameMakeColor(0, 0, 0, 215));

	// 2) Brushed gunmetal-steel outer rail bezel (4px machined metallic frame like Zero Hour's HUD!)
	Color steelTop = shadeColor(border, 38, 42, 46, 20);
	Color steelMid = shadeColor(border, -22, -24, -26, 10);
	Color steelBot = shadeColor(border, -52, -56, -60, 25);
	TheDisplay->drawFillRect(x, y, w, rail, steelMid);
	TheDisplay->drawFillRect(x, y + h - rail, w, rail, steelBot);
	TheDisplay->drawFillRect(x, y, rail, h, steelMid);
	TheDisplay->drawFillRect(x + w - rail, y, rail, h, steelBot);
	// Specular silver-steel catchlights on top & left outer bevels
	TheDisplay->drawLine(x, y, x + w - 1, y, 1.5f * strokeUnit(), steelTop);
	TheDisplay->drawLine(x, y, x, y + h - 1, 1.5f * strokeUnit(), shadeColor(border, 16, 18, 22, 10));
	TheDisplay->drawLine(x, y + h - 1, x + w - 1, y + h - 1, 1.5f * strokeUnit(), GameMakeColor(16, 22, 30, 240));
	TheDisplay->drawLine(x + w - 1, y, x + w - 1, y + h - 1, 1.5f * strokeUnit(), GameMakeColor(22, 28, 38, 235));

	// 3) Translucent smoked-glass recessed interior well (lets the 3D battlefield breathe through!)
	Int ix = x + rail, iy = y + rail, iw = w - rail * 2, ih = h - rail * 2;
	if (iw > 2 && ih > 2)
	{
		drawGradRectV(ix, iy, iw, ih, shadeColor(bg, 6, 8, 10, 0), shadeColor(bg, -3, -4, -5, 0), 8);
		Int sheenH = (std::min)(sc(22, 12), ih / 3);
		if (sheenH > 2)
			drawGradRectV(ix, iy, iw, sheenH, GameMakeColor(188, 206, 230, 18), GameMakeColor(188, 206, 230, 0), 5);
		TheDisplay->drawOpenRect(ix, iy, iw, ih, 1.0f, GameMakeColor(0, 0, 0, 165));
		TheDisplay->drawFillRect(ix + 1, iy + ih - 2, iw - 2, 1, GameMakeColor(150, 170, 198, 24));
	}

	// 4) Subtle classic Zero Hour angled steel corner accents (hardware shoulders)
	Int ck = (std::min)(sc(th.chamferPx1080, 0), (std::min)(w, h) / 6);
	if (ck >= 4)
	{
		Color cap = shadeColor(border, 52, 56, 62, 20);
		TheDisplay->drawLine(x, y + ck, x + ck, y, 2.0f * strokeUnit(), cap);
		TheDisplay->drawLine(x + w - 1 - ck, y, x + w - 1, y + ck, 2.0f * strokeUnit(), shadeColor(border, 24, 28, 34, 15));
		TheDisplay->drawLine(x + w - 1, y + h - 1 - ck, x + w - 1 - ck, y + h - 1, 2.0f * strokeUnit(), shadeColor(border, -28, -32, -36, 15));
	}
	if (accent != 0 && ih > 8)
		TheDisplay->drawFillRect(ix + 1, iy + 1, sc(5, 3), ih - 2, accent);
	(void)withTicks;
	(void)tickCol;
}

static void drawDashedLine(Int x0, Int y0, Int x1, Int y1, Real width, Color col, Int dashLen = 8, Int gapLen = 6)
{
	if (!TheDisplay) return;
	Real dx = static_cast<Real>(x1 - x0);
	Real dy = static_cast<Real>(y1 - y0);
	Real dist = std::sqrt(dx * dx + dy * dy);
	if (dist < 1.0f) return;
	Real step = static_cast<Real>(dashLen + gapLen);
	for (Real d = 0.0f; d < dist; d += step)
	{
		Real t0 = d / dist;
		Real t1 = (std::min)(dist, d + dashLen) / dist;
		TheDisplay->drawLine(
			static_cast<Int>(x0 + dx * t0), static_cast<Int>(y0 + dy * t0),
			static_cast<Int>(x0 + dx * t1), static_cast<Int>(y0 + dy * t1),
			width, col);
	}
}

static void drawPolyOutline(Int cx, Int cy, Real rx, Real ry, Int sides, Real rotRad, Real lineW, Color col, Bool dashed = FALSE)
{
	if (!TheDisplay || sides < 3 || rx < 1.0f || ry < 1.0f) return;
	for (Int i = 0; i < sides; ++i)
	{
		if (dashed && (i % 2 == 1)) continue;
		Real a0 = rotRad + (2.0f * kPi * i) / sides;
		Real a1 = rotRad + (2.0f * kPi * (i + 1)) / sides;
		TheDisplay->drawLine(
			cx + static_cast<Int>(std::lround(std::cos(a0) * rx)),
			cy + static_cast<Int>(std::lround(std::sin(a0) * ry)),
			cx + static_cast<Int>(std::lround(std::cos(a1) * rx)),
			cy + static_cast<Int>(std::lround(std::sin(a1) * ry)),
			lineW, col);
	}
}

// -----------------------------------------------------------------------------
// v3 enamel tokens (pins): white edge -> dark halo -> face. Pure scanline fills + polylines.
// -----------------------------------------------------------------------------
static void fillTierShape(Int cx, Int cy, Int r, const std::string& shape, Color col)
{
	if (!TheDisplay || r <= 0) return;
	if (shape == "hard")
	{
		Int halfH = static_cast<Int>(r * 0.866f + 0.5f);
		for (Int dy = -halfH; dy <= halfH; ++dy)
		{
			Real frac = halfH > 0 ? static_cast<Real>(std::abs(dy)) / halfH : 0.0f;
			Int span = static_cast<Int>(r * (1.0f - 0.5f * frac) + 0.5f);
			TheDisplay->drawFillRect(cx - span, cy + dy, span * 2 + 1, 1, col);
		}
	}
	else if (shape == "medium")
	{
		for (Int dy = -r; dy <= r; ++dy)
		{
			Int span = r - std::abs(dy);
			TheDisplay->drawFillRect(cx - span, cy + dy, span * 2 + 1, 1, col);
		}
	}
	else if (shape == "square")
	{
		TheDisplay->drawFillRect(cx - r, cy - r, r * 2 + 1, r * 2 + 1, col);
	}
	else
	{
		Real rr = static_cast<Real>(r * r);
		for (Int dy = -r; dy <= r; ++dy)
		{
			Real inside = rr - static_cast<Real>(dy * dy);
			if (inside < 0.0f) continue;
			Int span = static_cast<Int>(std::sqrt(inside) + 0.35f);
			TheDisplay->drawFillRect(cx - span, cy + dy, span * 2 + 1, 1, col);
		}
	}
}

static void outlineTierShape(Int cx, Int cy, Real r, const std::string& shape, Real lineW, Color col, Bool dashed = FALSE)
{
	if (!TheDisplay || r < 1.0f) return;
	if (shape == "square" && !dashed)
	{
		Int ir = static_cast<Int>(std::lround(r));
		TheDisplay->drawOpenRect(cx - ir, cy - ir, ir * 2 + 1, ir * 2 + 1, lineW, col);
		return;
	}
	if (shape != "hard" && shape != "medium" && shape != "square")
	{
		drawPolyOutline(cx, cy, r, r, r > 10.0f ? 28 : 20, 0.0f, lineW, col, dashed);
		return;
	}
	Int sides = (shape == "hard") ? 6 : 4;
	Real rot = (shape == "square") ? kPi * 0.25f : 0.0f;
	Real rad = (shape == "square") ? r * 1.4142f : r;
	if (!dashed)
	{
		drawPolyOutline(cx, cy, rad, rad, sides, rot, lineW, col, FALSE);
		return;
	}
	Int dash = sc(3, 2);
	for (Int i = 0; i < sides; ++i)
	{
		Real a0 = rot + (2.0f * kPi * i) / sides;
		Real a1 = rot + (2.0f * kPi * (i + 1)) / sides;
		drawDashedLine(
			cx + static_cast<Int>(std::lround(std::cos(a0) * rad)),
			cy + static_cast<Int>(std::lround(std::sin(a0) * rad)),
			cx + static_cast<Int>(std::lround(std::cos(a1) * rad)),
			cy + static_cast<Int>(std::lround(std::sin(a1) * rad)),
			lineW, col, dash, dash);
	}
}

// -----------------------------------------------------------------------------
// Logic-state hatch (colour-blind cue for HARD LOGIC): diagonal stripes clipped to the tier face.
// -----------------------------------------------------------------------------
static Int tierFacePolygon(const std::string& shape, Real cx, Real cy, Real r, Real* px, Real* py)
{
	if (shape == "medium")
	{
		const Real x[4] = { 0.0f, 1.0f, 0.0f, -1.0f }, y[4] = { -1.0f, 0.0f, 1.0f, 0.0f };
		for (Int i = 0; i < 4; ++i) { px[i] = cx + x[i] * r; py[i] = cy + y[i] * r; }
		return 4;
	}
	if (shape == "hard")
	{
		for (Int i = 0; i < 6; ++i)
		{
			Real a = (kPi / 3.0f) * i;
			px[i] = cx + std::cos(a) * r;
			py[i] = cy + std::sin(a) * r;
		}
		return 6;
	}
	if (shape == "square")
	{
		px[0] = cx - r; py[0] = cy - r; px[1] = cx + r; py[1] = cy - r;
		px[2] = cx + r; py[2] = cy + r; px[3] = cx - r; py[3] = cy + r;
		return 4;
	}
	for (Int i = 0; i < 20; ++i)
	{
		Real a = (2.0f * kPi * i) / 20.0f;
		px[i] = cx + std::cos(a) * r;
		py[i] = cy + std::sin(a) * r;
	}
	return 20;
}

// Cyrus-Beck clip of one segment against a convex polygon (any winding).
static Bool clipSegmentToConvex(Real& x0, Real& y0, Real& x1, Real& y1, const Real* px, const Real* py, Int n)
{
	Real area = 0.0f;
	for (Int i = 0; i < n; ++i)
	{
		Int j = (i + 1) % n;
		area += px[i] * py[j] - px[j] * py[i];
	}
	const Real sgn = (area >= 0.0f) ? 1.0f : -1.0f;
	const Real dx = x1 - x0, dy = y1 - y0;
	Real tE = 0.0f, tL = 1.0f;
	for (Int i = 0; i < n; ++i)
	{
		Int j = (i + 1) % n;
		const Real ex = px[j] - px[i], ey = py[j] - py[i];
		const Real num = sgn * (ex * (y0 - py[i]) - ey * (x0 - px[i]));
		const Real den = sgn * (ex * dy - ey * dx);
		if (std::fabs(den) < 1e-6f)
		{
			if (num < 0.0f) return FALSE;
			continue;
		}
		const Real t = -num / den;
		if (den > 0.0f) { if (t > tE) tE = t; }
		else { if (t < tL) tL = t; }
		if (tE > tL) return FALSE;
	}
	const Real nx0 = x0 + tE * dx, ny0 = y0 + tE * dy, nx1 = x0 + tL * dx, ny1 = y0 + tL * dy;
	x0 = nx0; y0 = ny0; x1 = nx1; y1 = ny1;
	return TRUE;
}

static void drawFaceHatch(Int cx, Int cy, Int r, const std::string& shape, Color stripe)
{
	if (!TheDisplay || r < 4) return;
	Real px[20], py[20];
	const Int n = tierFacePolygon(shape, static_cast<Real>(cx), static_cast<Real>(cy), static_cast<Real>(r) - 0.5f, px, py);
	const Int period = (std::max)(5, sc(9, 5));
	const Real w = strokeUnit();
	for (Int off = -2 * r; off <= 2 * r; off += period)
	{
		Real x0 = static_cast<Real>(cx - 2 * r), y0 = static_cast<Real>(cy + off + 2 * r);
		Real x1 = static_cast<Real>(cx + 2 * r), y1 = static_cast<Real>(cy + off - 2 * r);
		if (clipSegmentToConvex(x0, y0, x1, y1, px, py, n))
			TheDisplay->drawLine(static_cast<Int>(x0), static_cast<Int>(y0), static_cast<Int>(x1), static_cast<Int>(y1), w, stripe);
	}
}

// -----------------------------------------------------------------------------
// Camp defender strip (replaces the old black pip box) -- purely visual, no text.
//   per-unit : one gapped segment PER DEFENDER; each is its own check, filled when cleared.
//   per-camp : the SAME N segments FUSED into one bracketed block (so you can still count the
//              defenders) followed by ONE check box per check (a single box = one check for all).
// Done colours match the cleared-token check: white = server confirmed, amber = saved locally.
// More than 12 defenders: proportional fused bar with quarter ticks.
// -----------------------------------------------------------------------------
// Bold BLACK tick with a thin light halo so it stays readable on any state colour (green / yellow / red).
static void drawCellTick(Int px, Int py, Int size, Color tick, Color outline)
{
	const Real u = strokeUnit();
	const Int x0 = px + size * 20 / 100, y0 = py + size * 52 / 100;
	const Int x1 = px + size * 42 / 100, y1 = py + size * 76 / 100;
	const Int x2 = px + size * 82 / 100, y2 = py + size * 24 / 100;
	// black tick core, thin light halo (white = server confirmed, amber = saved locally) for separation
	TheDisplay->drawLine(x0, y0, x1, y1, 4.5f * u, tick);
	TheDisplay->drawLine(x1, y1, x2, y2, 4.5f * u, tick);
	TheDisplay->drawLine(x0, y0, x1, y1, 2.5f * u, outline);
	TheDisplay->drawLine(x1, y1, x2, y2, 2.5f * u, outline);
}

// Grid layout shared by sizing + drawing: one big cell per defender, wrapped into rows (max 6 per row).
static void countStripGrid(Int defenders, Int& outCells, Int& outCols, Int& outRows)
{
	outCells = (std::max)(1, (std::min)(18, defenders));
	outCols = (outCells <= 4) ? outCells : ((outCells <= 8) ? (outCells + 1) / 2 : ((outCells <= 12) ? (outCells + 2) / 3 : (outCells + 3) / 4));
	outRows = (outCells + outCols - 1) / outCols;
}

static void countStripSize(Int defenders, Int checks, Bool perCamp, Int& outW, Int& outH)
{
	Int cells, cols, rows;
	countStripGrid(defenders, cells, cols, rows);
	const Int cell = (std::max)(8, sc(15, 8)), gap = sc(2, 1), pad = sc(3, 2);
	const Int gridW = cols * (cell + gap) - gap;
	const Int gridH = rows * (cell + gap) - gap;
	outW = gridW + 2 * pad;
	outH = gridH + 2 * pad;
	if (perCamp)
	{
		// fused block has no gaps: it is slightly wider/taller than the gapped per-unit grid
		outW += gap;
		outH += gap;
	}
	(void)checks;
}

static Int drawCountStrip(Int cx, Int top, Int defenders, Int checks, Int doneConfirmed, Int doneSaved,
	Bool perCamp, Color remCol, Color faceCol, Real alphaMul = 1.0f)
{
	if (!TheDisplay) return 0;
	const LogicMapTheme& th = g_view.theme;
	Int cw, ch;
	countStripSize(defenders, checks, perCamp, cw, ch);
	Int cells, cols, rows;
	countStripGrid(defenders, cells, cols, rows);
	const Int x0 = cx - cw / 2;
	const Real u = strokeUnit();
	const Int pad = sc(3, 2);
	const Int cell = (std::max)(8, sc(15, 8)), gap = sc(2, 1);
	const Int gridW = cols * (cell + gap) - gap;
	const Int gridH = rows * (cell + gap) - gap;
	const Int bx = x0 + pad, by = top + pad;
	const Color confCol = scaleAlpha(GameMakeColor(238, 246, 240, 255), alphaMul);
	const Color savedCol = scaleAlpha(GameMakeColor(255, 214, 120, 255), alphaMul);
	const Color remC = scaleAlpha(remCol, alphaMul);
	const Color faceC = scaleAlpha(faceCol, alphaMul);
	const Color darkC = scaleAlpha(GameMakeColor(6, 8, 12, 255), alphaMul);
	const Color brk = scaleAlpha(GameMakeColor(238, 244, 252, 255), alphaMul);
	TheDisplay->drawFillRect(x0, top, cw, ch, scaleAlpha(GameMakeColor(6, 8, 12, 240), alphaMul));
	TheDisplay->drawOpenRect(x0, top, cw, ch, u, scaleAlpha(th.panelBorderStrong.withAlpha(235), alphaMul));

	const Int doneChecks = (std::min)(checks, doneConfirmed + doneSaved);
	// per_unit: each cell is its own check. per_camp: the whole block is the check(s) -- cells fill together
	// (all at once for 1 check, in equal shares when a camp has several pair checks).
	const Int nChecks = (std::max)(1, checks);
	const Int doneUnits = perCamp ? (cells * doneChecks) / nChecks : (std::min)(cells, doneConfirmed + doneSaved);
	const Int confUnits = perCamp ? (cells * (std::min)(nChecks, doneConfirmed)) / nChecks : (std::min)(cells, doneConfirmed);
	const Int stepX = cell + (perCamp ? 0 : gap), stepY = cell + (perCamp ? 0 : gap);

	for (Int i = 0; i < cells; ++i)
	{
		const Int col = i % cols, row = i / cols;
		const Int px = bx + col * (cell + gap) - (perCamp ? 0 : 0);
		const Int py = by + row * (cell + gap);
		const Bool isDone = i < doneUnits;
		const Color c = isDone ? faceC : remC; // done keeps the logic-state colour; the tick says "done"
		const Color tick = (i < confUnits) ? confCol : savedCol; // white tick = confirmed, amber = saved locally
		if (perCamp)
		{
			// fused: cells touch (1px dark divider) so it reads as ONE block that still shows the head-count
			TheDisplay->drawFillRect(px, py, cell + gap, cell + gap, c);
			TheDisplay->drawOpenRect(px, py, cell + gap, cell + gap, u, darkC);
			if (i < doneUnits)
				drawCellTick(px, py, cell + gap, tick, darkC);
		}
		else
		{
			TheDisplay->drawFillRect(px, py, cell, cell, c);
			TheDisplay->drawOpenRect(px, py, cell, cell, u, darkC);
			if (i < doneUnits) // done cells carry a tick so they never rely on colour alone
				drawCellTick(px, py, cell, tick, darkC);
		}
	}
	(void)stepX; (void)stepY;
	if (!perCamp)
		return ch;

	// bracket around the fused block + ONE big check box per check (single box = one check for the whole camp)
	const Int bw = (std::max)(1, static_cast<Int>(u));
	const Int fusedW = cols * (cell + gap), fusedH = rows * (cell + gap);
	TheDisplay->drawFillRect(bx - bw - 1, by - 2, bw, fusedH + 4, brk);
	TheDisplay->drawFillRect(bx + fusedW + 1, by - 2, bw, fusedH + 4, brk);
	(void)gridW; (void)gridH;
	return ch;
}

// Remaining-segment colour for a logic state (locked stays muted red so the bar never looks "full of green").
static Color countChipRemColor(const std::string& st, RGBA stCol)
{
	if (st == "red") return GameMakeColor(150, 64, 62, 255);
	return GameMakeColor(static_cast<UnsignedByte>(stCol.r * 0.62f), static_cast<UnsignedByte>(stCol.g * 0.62f),
		static_cast<UnsignedByte>(stCol.b * 0.62f), 255);
}

// Returns the face radius actually used (callers place glyph / pips / badges off it).
static Int drawToken(Int cx, Int cy, Int r, const std::string& tier, const std::string& st, RGBA face, Bool selected, Real alphaMul = 1.0f)
{
	const LogicMapTheme& th = g_view.theme;
	const Bool cleared = isClearedState(st);
	const Bool locked = (st == "red");
	const std::string shape = cleared ? std::string("square") : ((tier == "hard" || tier == "medium") ? tier : std::string("easy"));
	const Int rr = cleared ? (std::max)(3, (r * 72) / 100) : (tier == "medium" ? r + 1 : r);
	const Real u = strokeUnit();
	const Int halo = sc(3, 2);

	// 1) dark halo body FIRST so the white outer rim is never clipped/eaten by fillTierShape
	fillTierShape(cx, cy, rr + halo, shape, scaleAlpha(th.pinHalo.toColor(), alphaMul));
	// 2) face
	if (locked)
	{
		fillTierShape(cx, cy, rr, shape, scaleAlpha(th.pinLockedFace.toColor(), alphaMul));
		outlineTierShape(cx, cy, static_cast<Real>(rr - 1), shape, 2.5f * u, scaleAlpha(face.toColor(), alphaMul));
	}
	else
	{
		fillTierShape(cx, cy, rr, shape, scaleAlpha(face.toColor(), alphaMul));
		if (!cleared && rr >= 6)
		{
			Color hi = scaleAlpha(GameMakeColor(255, 255, 255, 90), alphaMul);
			if (shape == "medium")
				TheDisplay->drawLine(cx - rr + 2, cy - 1, cx - 1, cy - rr + 2, u, hi);
			else if (shape == "hard")
			{
				Int hy = cy - static_cast<Int>(rr * 0.866f) + 2;
				TheDisplay->drawLine(cx - rr / 2 + 1, hy, cx + rr / 2 - 1, hy, u, hi);
			}
			else
			{
				Real br = static_cast<Real>(rr - 2);
				for (Int i = 11; i < 16; ++i)
				{
					Real a0 = (2.0f * kPi * i) / 20.0f, a1 = (2.0f * kPi * (i + 1)) / 20.0f;
					TheDisplay->drawLine(cx + static_cast<Int>(std::cos(a0) * br), cy + static_cast<Int>(std::sin(a0) * br),
						cx + static_cast<Int>(std::cos(a1) * br), cy + static_cast<Int>(std::sin(a1) * br), u, hi);
				}
			}
			if (st == "green_strong") // double border = hard counter (colour-independent cue)
				outlineTierShape(cx, cy, static_cast<Real>(rr) - 3.5f * uiScale(), shape, u, scaleAlpha(GameMakeColor(8, 12, 18, 200), alphaMul));
		}
		// HARD LOGIC = diagonal hatch across yellow face (colour-blind cue)
		if (!cleared && st == "yellow" && rr >= 4)
			drawFaceHatch(cx, cy, rr, shape, scaleAlpha(GameMakeColor(60, 38, 0, 205), alphaMul));
	}
	// 3) crisp unbroken white enamel outer rim ON TOP of the dark halo
	outlineTierShape(cx, cy, static_cast<Real>(rr + halo), shape, (selected ? 2.0f : 1.15f) * u,
		scaleAlpha(selected ? GameMakeColor(255, 255, 255, 255) : th.pinRim.toColor(), alphaMul), FALSE);
	// 4) cleared glyph: check (white = server-confirmed, amber + sync dot = saved locally, awaiting ack)
	if (cleared)
	{
		Real q = rr * 0.6f;
		Bool conf = (st == "cleared_confirmed");
		Color ck = scaleAlpha(conf ? GameMakeColor(238, 246, 240, 255) : GameMakeColor(255, 214, 120, 255), alphaMul);
		TheDisplay->drawLine(cx - static_cast<Int>(q), cy, cx - static_cast<Int>(q * 0.25f), cy + static_cast<Int>(q * 0.7f), 2.0f * u, ck);
		TheDisplay->drawLine(cx - static_cast<Int>(q * 0.25f), cy + static_cast<Int>(q * 0.7f), cx + static_cast<Int>(q), cy - static_cast<Int>(q * 0.65f), 2.0f * u, ck);
		if (!conf)
		{
			Int d = static_cast<Int>(4.0f * u);
			TheDisplay->drawFillRect(cx + rr - 1, cy - rr - 1, d, d, scaleAlpha(th.whatIfBorder.toColor(), alphaMul));
		}
	}
	return rr;
}

static void drawTokenGlyph(Int cx, Int cy, Int /*rr*/, const std::string& text, GameFont* font, Color col)
{
	if (!font || text.empty()) return;
	drawCenteredGlyph(font, static_cast<Real>(cx), static_cast<Real>(cy), text, col, FALSE);
}

static void drawHintRing(Int cx, Int cy, Int rr, Color hc, Real alphaMul = 1.0f)
{
	Real u = strokeUnit();
	Real hr = static_cast<Real>(rr + sc(7, 4));
	drawPolyOutline(cx, cy, hr, hr, 24, 0.0f, 4.0f * u, scaleAlpha(GameMakeColor(6, 8, 12, 210), alphaMul));
	drawPolyOutline(cx, cy, hr, hr, 24, 0.0f, 2.0f * u, scaleAlpha(hc, alphaMul));
}

static void drawHintBadge(Int cx, Int cy, Int rr, Color hc, GameFont* font)
{
	const LogicMapTheme& th = g_view.theme;
	Int bx = cx + (rr * 78) / 100 + sc(3, 2);
	Int by = cy - (rr * 78) / 100 - sc(3, 2);
	Int br = sc(6, 4);
	fillTierShape(bx, by, br + sc(2, 1), "medium", th.pinHalo.toColor());
	fillTierShape(bx, by, br, "medium", hc);
	if (font)
		drawCenteredGlyph(font, static_cast<Real>(bx), static_cast<Real>(by), "!", th.pinGlyph.toColor(), FALSE);
}

// What-If flipped camp: marching-ants dashed ring (rotates ~0.9 rad/s) with a 1.2 Hz alpha pulse.
static void drawFlipRing(Int cx, Int cy, Int rr, Real alphaMul = 1.0f)
{
	const LogicMapTheme& th = g_view.theme;
	Real t = static_cast<Real>(nowMs() % 600000ULL) / 1000.0f;
	Real rot = t * 0.9f;
	Real pulse = 0.5f + 0.5f * std::sin(t * 2.0f * kPi * 1.2f);
	UnsignedByte a = static_cast<UnsignedByte>(180.0f + 75.0f * pulse);
	Real u = strokeUnit();
	Real fr = static_cast<Real>(rr + sc(15, 8));
	drawPolyOutline(cx, cy, fr, fr, 24, rot, 3.5f * u, scaleAlpha(GameMakeColor(6, 8, 12, 200), alphaMul), TRUE);
	drawPolyOutline(cx, cy, fr, fr, 24, rot, 2.0f * u, scaleAlpha(th.whatIfFlipRing.withAlpha(a), alphaMul), TRUE);
}

// Tactical selection reticle: 4 white L-brackets.
static void drawReticle(Int cx, Int cy, Int R, Int L)
{
	Real w = 2.0f * strokeUnit();
	Color c = GameMakeColor(255, 255, 255, 235);
	const Int sx[4] = { -1, 1, -1, 1 };
	const Int sy[4] = { -1, -1, 1, 1 };
	for (Int i = 0; i < 4; ++i)
	{
		Int x = cx + sx[i] * R, y = cy + sy[i] * R;
		TheDisplay->drawLine(x, y, x - sx[i] * L, y, w, c);
		TheDisplay->drawLine(x, y, x, y - sy[i] * L, w, c);
	}
}

static void drawPentagram(Int cx, Int cy, Real r, Real w, Color col)
{
	Int px[6], py[6];
	for (Int i = 0; i < 6; ++i)
	{
		Real a = -kPi * 0.5f + i * 4.0f * kPi / 5.0f;
		px[i] = cx + static_cast<Int>(std::cos(a) * r);
		py[i] = cy + static_cast<Int>(std::sin(a) * r);
	}
	for (Int i = 0; i < 5; ++i)
		TheDisplay->drawLine(px[i], py[i], px[i + 1], py[i + 1], w, col);
}

// NATO-style friendly start frame.
static void drawPlayerMarker(Int x, Int y, Int w, Int h, GameFont* font)
{
	const LogicMapTheme& th = g_view.theme;
	Int r = (std::max)(sc(6, 4), (std::min)(w, h) / 2);
	Int hp = sc(3, 2);
	fillTierShape(x, y, r + hp, "easy", th.pinHalo.toColor());
	fillTierShape(x, y, r, "easy", GameMakeColor(18, 56, 108, 246));
	outlineTierShape(x, y, static_cast<Real>(r), "easy", (r >= 12 ? 2.6f : 1.8f) * strokeUnit(), th.playerMarker.toColor());
	if (font)
		drawCenteredGlyph(font, static_cast<Real>(x), static_cast<Real>(y), "P", GameMakeColor(255, 255, 255, 255), TRUE);
}

// NATO-style hostile diamond, bordered in the mission-victory gate's logic colour.
static void drawHQMarker(Int x, Int y, Int r, Color victoryCol)
{
	const LogicMapTheme& th = g_view.theme;
	fillTierShape(x, y, r + sc(3, 2), "medium", th.pinHalo.toColor());
	fillTierShape(x, y, r, "medium", GameMakeColor(18, 8, 12, 240));
	outlineTierShape(x, y, static_cast<Real>(r - 1), "medium", 2.5f * strokeUnit(), victoryCol);
	if (r >= 7)
		drawPentagram(x, y, r * 0.5f, 1.6f * strokeUnit(), GameMakeColor(255, 255, 255, 240));
}

static RectI fitAspectRect(const RectI& bounds, Int worldW, Int worldH, Real zoom = 1.0f, Real panX = 0.0f, Real panY = 0.0f)
{
	Real aspect = (worldH > 0) ? static_cast<Real>(worldW) / static_cast<Real>(worldH) : 1.0f;
	Real boxAspect = (bounds.h > 0) ? static_cast<Real>(bounds.w) / static_cast<Real>(bounds.h) : 1.0f;
	Real baseW, baseH;
	if (aspect > boxAspect)
	{
		baseW = static_cast<Real>(bounds.w);
		baseH = baseW / aspect;
	}
	else
	{
		baseH = static_cast<Real>(bounds.h);
		baseW = baseH * aspect;
	}
	Real drawW = baseW * zoom;
	Real drawH = baseH * zoom;
	Real cx = bounds.x + bounds.w * 0.5f + panX * baseW;
	Real cy = bounds.y + bounds.h * 0.5f + panY * baseH;
	RectI r;
	r.x = static_cast<Int>(cx - drawW * 0.5f);
	r.y = static_cast<Int>(cy - drawH * 0.5f);
	r.w = (std::max)(1, static_cast<Int>(drawW));
	r.h = (std::max)(1, static_cast<Int>(drawH));
	return r;
}

static void worldToScreen(const RectI& mapRect, Int worldW, Int worldH, Real wx, Real wy, Int& outX, Int& outY)
{
	Real nx = (worldW > 0) ? (wx / static_cast<Real>(worldW)) : 0.5f;
	Real ny = (worldH > 0) ? (1.0f - wy / static_cast<Real>(worldH)) : 0.5f; // SAGE Y=0 is South/bottom
	outX = mapRect.x + static_cast<Int>(nx * mapRect.w + 0.5f);
	outY = mapRect.y + static_cast<Int>(ny * mapRect.h + 0.5f);
}

static void setClip(const RectI& r)
{
	if (!TheDisplay) return;
	IRegion2D clip;
	clip.lo.x = r.x;
	clip.lo.y = r.y;
	clip.hi.x = r.x + r.w;
	clip.hi.y = r.y + r.h;
	TheDisplay->setClipRegion(&clip);
	TheDisplay->enableClipping(TRUE);
	if (g_view.scratchString)
		g_view.scratchString->setClipRegion(&clip);
}

static void clearClip()
{
	if (TheDisplay)
	{
		TheDisplay->enableClipping(FALSE);
		if (g_view.scratchString)
		{
			IRegion2D full;
			full.lo.x = 0;
			full.lo.y = 0;
			full.hi.x = static_cast<Int>(TheDisplay->getWidth());
			full.hi.y = static_cast<Int>(TheDisplay->getHeight());
			g_view.scratchString->setClipRegion(&full);
		}
	}
}

static Bool isHovered(Int x, Int y, Int w, Int h, Int mx, Int my)
{
	return mx >= x && my >= y && mx < x + w && my < y + h;
}

// Crisp vector check or X icon (replaces ASCII [OK]/[X] everywhere for authentic game UI feel)
static void drawStatusGlyph(Int cx, Int cy, Int r, Bool ok, Color col)
{
	if (!TheDisplay || r < 2) return;
	Real w = 2.2f * strokeUnit();
	if (ok)
	{
		TheDisplay->drawLine(cx - r, cy, cx - r / 4, cy + (r * 3) / 4, w, col);
		TheDisplay->drawLine(cx - r / 4, cy + (r * 3) / 4, cx + r, cy - (r * 3) / 4, w, col);
	}
	else
	{
		Int d = (r * 3) / 4;
		TheDisplay->drawLine(cx - d, cy - d, cx + d, cy + d, w, col);
		TheDisplay->drawLine(cx + d, cy - d, cx - d, cy + d, w, col);
	}
}

static void drawPillButton(Int x, Int y, Int w, Int h, const std::string& label, GameFont* font,
	Color bg, Color bgHover, Color border, Color textCol, Int mx, Int my,
	HitAction action, Int intArg = 0, const std::string& s1 = "", const std::string& s2 = "", Bool enabled = TRUE)
{
	const LogicMapTheme& th = g_view.theme;
	Bool hov = enabled && isHovered(x, y, w, h, mx, my);
	Color effBorder = !enabled ? th.panelBorder.withAlpha(130) : (hov ? th.panelBorderStrong.toColor() : border);
	drawBevelBox(x, y, w, h, enabled ? (hov ? bgHover : bg) : th.buttonDisabledBg.withAlpha(195), effBorder, hov, !enabled);
	Color effText = !enabled ? th.textSecondary.withAlpha(190)
		: (hov && (textCol == th.textPrimary.toColor() || textCol == th.textSecondary.toColor())) ? th.cornerTick.toColor() : textCol;
	drawText(font, x + sc(4, 2), centerTextY(font, y, h), label, effText, w - sc(8, 4), TRUE);
	if (enabled && action != HIT_NONE)
		pushHit(x, y, w, h, action, intArg, s1, s2);
}

// Thin machined right-edge scroll indicator for scrollable panels (CAMPAIGN, ITEMS, HINTS).
static void drawScrollbar(const RectI& box, Int scrollPos, Int maxScroll, Int visibleExtent)
{
	if (!TheDisplay || maxScroll <= 0 || box.h < 24 || visibleExtent <= 0)
		return;
	const LogicMapTheme& th = g_view.theme;
	const Int trackW = sc(6, 4);
	const Int trackX = box.x + box.w - trackW - sc(2, 1);
	const Int trackY = box.y + sc(2, 1);
	const Int trackH = box.h - sc(4, 2);
	TheDisplay->drawFillRect(trackX, trackY, trackW, trackH, GameMakeColor(6, 9, 14, 140));
	const Int total = visibleExtent + maxScroll;
	const Int thumbH = (std::max)(sc(24, 16), (trackH * visibleExtent) / total);
	const Int thumbTravel = (std::max)(0, trackH - thumbH);
	const Int thumbY = trackY + (thumbTravel * (std::max)(0, (std::min)(maxScroll, scrollPos))) / maxScroll;
	TheDisplay->drawFillRect(trackX, thumbY, trackW, thumbH, th.panelBorderStrong.toColor());
}

// -----------------------------------------------------------------------------
// Ops Table v3 Tactical Helpers & Universal Interactive Logic Dossier
// -----------------------------------------------------------------------------
static std::string toLowerCopy(std::string s)
{
	std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
	return s;
}

static Bool hasMedalOwned(const std::string& mapKey)
{
	if (mapKey == "boss") return FALSE;
	const auto& owned = g_view.snap.medalsOwned;
	std::string mkLow = toLowerCopy(mapKey);
	std::string mkSpace = mkLow;
	std::replace(mkSpace.begin(), mkSpace.end(), '_', ' ');
	for (size_t i = 0; i < owned.size(); ++i)
	{
		std::string s = toLowerCopy(owned[i]);
		if (s == mkLow || s.find(mkLow) != std::string::npos || s.find(mkSpace) != std::string::npos)
			return TRUE;
		if (mapKey == "superweapon" && s.find("superweapon") != std::string::npos)
			return TRUE;
	}
	return FALSE;
}

static Bool isVictoryLocallyDone(const MapData& md, Bool* outConfirmed = nullptr)
{
	Bool conf = (md.victoryStatus == "confirmed");
	if (outConfirmed) *outConfirmed = conf;
	if (conf || md.victoryStatus == "saved") return TRUE;
	if (TheArchipelagoState && !md.victoryRuntimeKey.empty()
		&& TheArchipelagoState->isCheckComplete(AsciiString(md.victoryRuntimeKey.c_str())))
		return TRUE;
	return FALSE;
}

static void computeMapLiveStats(const MapData& md, const RouteData* rt,
	Int& outTotal, Int& outCleared, Int& outInLogic, Int& outYellow, Int& outHinted)
{
	outTotal = (md.mapKey == "boss") ? 0 : 1;
	outCleared = 0; outInLogic = 0; outYellow = 0; outHinted = 0;
	if (md.mapKey != "boss")
	{
		Bool vConf = FALSE;
		Bool vd = isVictoryLocallyDone(md, &vConf);
		if (vd) outCleared++;
		else if (rt && rt->entryAllowed && rt->win) outInLogic++;
		else if (rt && rt->entryAllowed && (rt->hold || rt->winHard)) outYellow++;
		if (!vd && md.victoryHint.present) outHinted++;

		for (size_t vi = 0; vi < md.perGeneralVictories.size(); ++vi)
		{
			const PerGeneralVictoryData& pv = md.perGeneralVictories[vi];
			if (!g_view.selectedGeneral.empty() && pv.generalKey != g_view.selectedGeneral)
				continue;
			outTotal++;
			if (isPerGeneralVictoryLocallyDone(pv))
			{
				outCleared++;
			}
			else
			{
				if (pv.hint.present) outHinted++;
				const std::string pst = effectivePerGeneralVictoryState(pv, md);
				if (isInLogicState(pst)) outInLogic++;
				else if (pst == "yellow") outYellow++;
			}
		}
	}
	for (size_t ci = 0; ci < md.camps.size(); ++ci)
	{
		Int t, s, cf, rem, h;
		computeLiveCampCounts(md.camps[ci], t, s, cf, rem, h, md.mapKey);
		outTotal += t;
		outCleared += s;
		outHinted += h;
		if (rem > 0)
		{
			std::string st = effectiveCampState(md.camps[ci], nullptr, md.mapKey);
			if (isInLogicState(st)) outInLogic += rem;
			else if (st == "yellow") outYellow += rem;
		}
	}
	for (size_t bi = 0; bi < md.techBuildings.size(); ++bi)
	{
		const TechBuildingData& tb = md.techBuildings[bi];
		outTotal++;
		if (isTechBuildingLocallyDone(tb))
		{
			outCleared++;
		}
		else
		{
			if (tb.hint.present) outHinted++;
			std::string st = effectiveTechBuildingState(tb, md, rt);
			if (isInLogicState(st)) outInLogic++;
			else if (st == "yellow") outYellow++;
		}
	}
}

static std::string generalFactionLabel(const std::string& gk)
{
	if (gk == "air_force" || gk == "laser" || gk == "superweapon") return "USA";
	if (gk == "tank" || gk == "infantry" || gk == "nuke") return "China";
	if (gk == "toxin" || gk == "demolition" || gk == "stealth") return "GLA";
	return "Any";
}

static std::string describeCapabilityToken(const std::string& cap)
{
	std::string lc = toLowerCopy(cap);
	if (lc.find("anti-armor") != std::string::npos || lc.find("antiarmor") != std::string::npos)
		return "Anti-Armor: Tanks, RPG infantry + Defense/Humvee/Battle Bus, or combat Helicopters.";
	if (lc.find("anti-heavy") != std::string::npos || lc.find("antiheavy") != std::string::npos)
		return "Anti-Heavy Armor: Heavy armor counters, RPG + mobile/base support, China Helis, or Strike Air.";
	if (lc.find("anti-infantry") != std::string::npos || lc.find("antiinf") != std::string::npos)
		return "Anti-Infantry: MG vehicles, flame/toxin units, or Base Defenses.";
	if (lc.find("heavy anti-air") != std::string::npos || lc.find("heavyaa") != std::string::npos)
		return "Heavy Anti-Air: Fast AA units (Avenger/Gatling/Quad) + Defenses or 2+ AA types, or Defenses + Rockets + support.";
	if (lc.find("light anti-air") != std::string::npos || lc.find("lightaa") != std::string::npos)
		return "Light Anti-Air: Any dedicated anti-air unit or Base Defenses.";
	if (lc.find("anti-artillery") != std::string::npos || lc.find("antiarty") != std::string::npos)
		return "Anti-Artillery: Fast strike vehicles, aircraft, or long-range counter-battery to neutralize enemy siege.";
	if (lc.find("mobile") != std::string::npos && lc.find("detect") != std::string::npos)
		return "Mobile Stealth Detection: Radar Van, Outpost/Listening Outpost, Humvee Spy Drone, or mobile detector to push into stealth defenses.";
	if (lc.find("detect") != std::string::npos)
		return "Base Stealth Detection: Base Defenses (Patriot/Gatling/Stinger/Speaker) or a mobile detector.";
	if (lc.find("secondary income") != std::string::npos || lc.find("income") != std::string::npos)
		return "Secondary Income: Supply Drop Zone, Hackers/Internet Center, or Black Market for sustained late-game economy.";
	if (lc.find("water") != std::string::npos)
		return "WaterCross: Required to cross Superweapons General's y=1340 ocean barrier (Airfield+Air, Superweapon+Tech, or GLA RadarVan+SCUD / earned Rank-3 Sneak Attack).";
	if (lc.find("basebreaker") != std::string::npos)
		return "BaseBreaker: High-tier siege/breakthrough power — Siege Artillery, Heavy+Tech, Strike Air, or Superweapon (+Tech). Boss requires >=2 pillars.";
	if (lc.find("base defense") != std::string::npos)
		return "Base Defenses: Static turret line required to stabilize against heavy waves.";
	if (lc.find("tech") != std::string::npos)
		return "Tech Tier: Strategy Center, Propaganda Center, or Palace unlocking endgame units and upgrades.";
	if (lc.find("cash") != std::string::npos)
		return "Starting Cash: Collect Progressive Starting Money copies to meet the mission's safe opening/hold/win cash floor.";
	return cap;
}

static std::string mapSpecialNote(const std::string& mk, Int bridgeCount)
{
	if (mk == "superweapon") return "Ocean barrier at y=1340 — north/west islands and Enemy HQ require WaterCross.";
	if (mk == "stealth") return "Reverse East -> West attack flow; stealth detection is vital for Hold and Win.";
	if (mk == "boss")
	{
		char b[128];
		std::snprintf(b, sizeof(b), "Final Challenge (borderSize 50) — requires %d Challenge Medal%s, Tech Tier, and >=2 BaseBreaker pillars.",
			g_view.snap.medalsRequired, g_view.snap.medalsRequired == 1 ? "" : "s");
		return b;
	}
	if (mk == "tank") return "Sphere-0 primary starter mission — balanced armor pressure, no water barrier.";
	if (bridgeCount > 0)
	{
		char b[96];
		std::snprintf(b, sizeof(b), "%d tactical bridge chokepoint%s on this map.", bridgeCount, bridgeCount == 1 ? "" : "s");
		return b;
	}
	return "Standard land Challenge layout.";
}

// 20-segment Zero Hour power-bar style cash gauge with dark-underlaid HOLD & WIN notches.
static void drawSegmentedCashBar(Int x, Int y, Int w, Int h, Int realCash, Int effCash, Int cashHold, Int cashWin, Int cashStep)
{
	const LogicMapTheme& th = g_view.theme;
	Int step = (cashStep > 0) ? cashStep : 500;
	Int maxCash = (std::max)(10000, (std::max)(cashWin + step * 2, (std::max)(realCash, effCash)));
	Int segs = (std::max)(10, (std::min)(24, (maxCash + step - 1) / step));
	maxCash = segs * step;

	TheDisplay->drawFillRect(x, y, w, h, th.cashBarBg.toColor());
	Int gap = sc(2, 1);
	Real segW = static_cast<Real>(w - gap * (segs - 1)) / static_cast<Real>(segs);
	Int minReal = (std::min)(realCash, effCash);
	for (Int i = 0; i < segs; ++i)
	{
		Int sx = x + static_cast<Int>(i * (segW + gap));
		Int sw = (std::max)(1, static_cast<Int>(segW));
		Int segEnd = (i + 1) * step;
		Color col = GameMakeColor(22, 32, 52, 220);
		if (segEnd <= minReal)
			col = th.cashBarFill.toColor();
		else if (segEnd <= effCash)
			col = th.cashBarSimFill.toColor(); // simulated added cash
		else if (segEnd <= realCash)
			col = th.stateRed.withAlpha(140);  // simulated removed cash
		TheDisplay->drawFillRect(sx, y + 1, sw, (std::max)(2, h - 2), col);
	}
	TheDisplay->drawOpenRect(x, y, w, h, strokeUnit(), th.panelBorder.withAlpha(190));

	Int hX = x + static_cast<Int>(w * (std::min)(1.0f, static_cast<Real>(cashHold) / maxCash));
	Int wX = x + static_cast<Int>(w * (std::min)(1.0f, static_cast<Real>(cashWin) / maxCash));
	TheDisplay->drawLine(hX, y - sc(2), hX, y + h + sc(2), 4.0f * strokeUnit(), th.pinHalo.toColor());
	TheDisplay->drawLine(wX, y - sc(2), wX, y + h + sc(2), 4.0f * strokeUnit(), th.pinHalo.toColor());
	TheDisplay->drawLine(hX, y - sc(1), hX, y + h + sc(1), 1.8f * strokeUnit(), th.stateYellow.toColor());
	TheDisplay->drawLine(wX, y - sc(1), wX, y + h + sc(1), 1.8f * strokeUnit(), th.cashBarNotch.toColor());
}

// 10-segment threat meter (HP / DMG) — bold & legible
static void drawThreatMeter(Int x, Int y, const char* label, Real mult, Real maxMult, Color fillCol)
{
	const LogicMapTheme& th = g_view.theme;
	Int lblW = sc(38, 28);
	drawText(g_view.fontSmallBold, x, y, label, th.textMuted.toColor(), lblW);
	Int segs = 10;
	Int sw = sc(9, 6);
	Int sh = sc(9, 6);
	Int sg = sc(2, 1);
	Int lit = (std::max)(1, (std::min)(segs, static_cast<Int>((mult / maxMult) * segs + 0.5f)));
	Int bx = x + lblW;
	Int by = y + (measureTextH(g_view.fontSmallBold) - sh) / 2;
	for (Int i = 0; i < segs; ++i)
		TheDisplay->drawFillRect(bx + i * (sw + sg), by, sw, sh, (i < lit) ? fillCol : GameMakeColor(26, 36, 56, 220));
	char vb[16];
	std::snprintf(vb, sizeof(vb), "x%.1f", mult);
	drawText(g_view.fontSmallBold, bx + segs * (sw + sg) + sc(6), y, vb, th.textPrimary.toColor());
}

// 3 Veterancy chevrons — bold & legible
static void drawVetChevrons(Int x, Int y, Int rank)
{
	const LogicMapTheme& th = g_view.theme;
	Int lblW = sc(34, 24);
	drawText(g_view.fontSmallBold, x, y, "VET", th.textMuted.toColor(), lblW);
	Int cx = x + lblW + sc(4);
	Int cy = y + measureTextH(g_view.fontSmallBold) / 2;
	for (Int i = 0; i < 3; ++i)
	{
		Color c = (i < rank) ? th.stateYellow.toColor() : GameMakeColor(44, 56, 82, 200);
		Int vx = cx + i * sc(13, 9);
		TheDisplay->drawLine(vx, cy - sc(4), vx + sc(4), cy + sc(3), 2.0f * strokeUnit(), c);
		TheDisplay->drawLine(vx + sc(4), cy + sc(3), vx + sc(8), cy - sc(4), 2.0f * strokeUnit(), c);
	}
	char vb[16];
	std::snprintf(vb, sizeof(vb), "Rank %d", rank);
	drawText(g_view.fontSmall, cx + sc(44, 30), y, vb, th.textSecondary.toColor());
}

// Counter strength diamonds: ◆◆ hard (code>=2), ◆◇ trade (code==1), ◇◇ none
static void drawCounterDiamonds(Int x, Int y, Int code, Bool passes)
{
	const LogicMapTheme& th = g_view.theme;
	Int r = sc(5, 4);
	Color c1 = passes ? (code >= 2 ? th.stateGreenStrong.toColor() : th.stateGreen.toColor()) : th.stateRed.withAlpha(180);
	Color c2 = (passes && code >= 2) ? th.stateGreenStrong.toColor() : GameMakeColor(38, 48, 72, 220);
	if (passes)
		fillTierShape(x + r, y, r, "medium", c1);
	else
		outlineTierShape(x + r, y, static_cast<Real>(r), "medium", 1.5f * strokeUnit(), c1);

	Int x2 = x + r * 3 + sc(3);
	if (passes && code >= 2)
		fillTierShape(x2, y, r, "medium", c2);
	else
		outlineTierShape(x2, y, static_cast<Real>(r), "medium", 1.5f * strokeUnit(), passes ? th.stateGreen.withAlpha(170) : c2);
}

// Dynamic ECON icons (Supply Dock crate & Oil Derrick triangle) drawn from map_geometry.json
static void drawEconSupplyIcon(Int cx, Int cy, Int r, Bool hovered, Bool pinned)
{
	const LogicMapTheme& th = g_view.theme;
	Int h = r + sc(2, 1);
	TheDisplay->drawFillRect(cx - h, cy - h, h * 2 + 1, h * 2 + 1, th.pinHalo.toColor());
	Color fill = (hovered || pinned) ? GameMakeColor(255, 226, 118, 255) : GameMakeColor(224, 186, 74, 235);
	TheDisplay->drawFillRect(cx - r, cy - r, r * 2 + 1, r * 2 + 1, fill);
	TheDisplay->drawOpenRect(cx - r, cy - r, r * 2 + 1, r * 2 + 1, strokeUnit(),
		(hovered || pinned) ? GameMakeColor(255, 255, 255, 255) : GameMakeColor(40, 28, 8, 240));
	// Horizontal crate seam
	TheDisplay->drawLine(cx - r + 1, cy, cx + r - 1, cy, strokeUnit(), GameMakeColor(40, 28, 8, 210));
	if (hovered || pinned)
		drawReticle(cx, cy, r + sc(6, 4), sc(4, 3));
}

static void drawEconOilIcon(Int cx, Int cy, Int r, Bool hovered, Bool pinned)
{
	const LogicMapTheme& th = g_view.theme;
	Int hr = r + sc(2, 1);
	// Upward triangle halo + fill
	for (Int dy = -hr; dy <= hr; ++dy)
	{
		Real frac = static_cast<Real>(dy + hr) / static_cast<Real>(hr * 2 + 1);
		Int span = static_cast<Int>(frac * hr + 0.5f);
		TheDisplay->drawFillRect(cx - span, cy + dy, span * 2 + 1, 1, th.pinHalo.toColor());
	}
	Color fill = (hovered || pinned) ? GameMakeColor(136, 232, 255, 255) : GameMakeColor(78, 188, 216, 235);
	for (Int dy = -r; dy <= r; ++dy)
	{
		Real frac = static_cast<Real>(dy + r) / static_cast<Real>(r * 2 + 1);
		Int span = static_cast<Int>(frac * r + 0.5f);
		TheDisplay->drawFillRect(cx - span, cy + dy, span * 2 + 1, 1, fill);
	}
	if (hovered || pinned)
		drawReticle(cx, cy, r + sc(6, 4), sc(4, 3));
}

static void drawTechBuildingMarker(Int cx, Int cy, Int r, const std::string& st, RGBA face, Bool selected, Real alphaMul = 1.0f)
{
	const LogicMapTheme& th = g_view.theme;
	const Real u = strokeUnit();
	const Bool cleared = isClearedState(st);
	const Bool locked = (st == "red");
	const Int rr = cleared ? (std::max)(4, (r * 78) / 100) : r;
	const Int tbHalo = rr + sc(2, 1);
	fillTierShape(cx, cy, tbHalo, "medium", scaleAlpha(th.pinHalo.toColor(), alphaMul));
	if (locked)
	{
		fillTierShape(cx, cy, rr, "medium", scaleAlpha(th.pinLockedFace.toColor(), alphaMul));
		outlineTierShape(cx, cy, static_cast<Real>(rr - 1), "medium", 2.2f * u, scaleAlpha(face.toColor(), alphaMul));
	}
	else
	{
		fillTierShape(cx, cy, rr, "medium", scaleAlpha(face.toColor(), alphaMul));
	}
	outlineTierShape(cx, cy, static_cast<Real>(tbHalo), "medium", (selected ? 2.0f : 1.15f) * u,
		scaleAlpha(selected ? GameMakeColor(255, 255, 255, 255) : th.pinRim.toColor(), alphaMul), FALSE);
	if (cleared)
		drawStatusGlyph(cx, cy, sc(5, 4), TRUE, scaleAlpha(GameMakeColor(255, 255, 255, 245), alphaMul));
	else
		drawCenteredGlyph(g_view.fontMicroBold, static_cast<Real>(cx), static_cast<Real>(cy), "T",
			scaleAlpha(locked ? face.toColor() : th.pinGlyph.toColor(), alphaMul), FALSE);
}

static void drawMedalSocket(Int cx, Int cy, Int r, Bool earned, RGBA fCol, Bool hovered, Bool pinned)
{
	const LogicMapTheme& th = g_view.theme;
	Real u = strokeUnit();
	if (earned)
	{
		fillTierShape(cx, cy, r + sc(2, 1), "easy", th.pinHalo.toColor());
		fillTierShape(cx, cy, r, "easy", fCol.toColor());
		outlineTierShape(cx, cy, static_cast<Real>(r + sc(2, 1)), "easy", (hovered || pinned ? 2.0f : 1.2f) * u,
			GameMakeColor(255, 255, 255, 245));
		drawPentagram(cx, cy, r * 0.55f, 1.5f * u, GameMakeColor(255, 255, 255, 245));
	}
	else
	{
		fillTierShape(cx, cy, r, "easy", GameMakeColor(12, 18, 34, 240));
		outlineTierShape(cx, cy, static_cast<Real>(r), "easy", (hovered || pinned ? 2.0f : 1.4f) * u,
			hovered || pinned ? GameMakeColor(255, 255, 255, 235) : fCol.withAlpha(165), FALSE);
	}
	if (pinned)
		drawReticle(cx, cy, r + sc(6, 4), sc(4, 3));
}

static void drawPrismaticBar(Int x, Int y, Int w, Int h, Bool vertical, Real alphaMul = 1.0f)
{
	const LogicMapTheme& th = g_view.theme;
	if (w <= 0 || h <= 0) return;
	for (Int i = 0; i < 4; ++i)
	{
		const UnsignedByte a = static_cast<UnsignedByte>(
			(std::max)(0.0f, (std::min)(255.0f, static_cast<Real>(th.bossPrismStops[i].a) * alphaMul)));
		const Color c = th.bossPrismStops[i].withAlpha(a);
		if (vertical)
		{
			const Int segH = (std::max)(1, h / 4);
			const Int sy = y + i * segH;
			const Int sh = (i == 3) ? (y + h - sy) : segH;
			TheDisplay->drawFillRect(x, sy, w, (std::max)(1, sh - (i < 3 ? 1 : 0)), c);
		}
		else
		{
			const Int segW = (std::max)(1, w / 4);
			const Int sx = x + i * segW;
			const Int sw = (i == 3) ? (x + w - sx) : segW;
			TheDisplay->drawFillRect(sx, y, (std::max)(1, sw - (i < 3 ? 1 : 0)), h, c);
		}
	}
}

static Real bossUnlockPulseAlpha()
{
	if (g_view.bossUnlockPulseStartMs == 0)
		return 1.0f;
	const UnsignedInt64 now = nowMs();
	if (now < g_view.bossUnlockPulseStartMs)
		return 1.0f;
	const UnsignedInt64 elapsed = now - g_view.bossUnlockPulseStartMs;
	if (elapsed >= 3500ULL)
	{
		g_view.bossUnlockPulseStartMs = 0;
		return 1.0f;
	}
	const Real t = static_cast<Real>(elapsed) / 3500.0f;
	return 0.45f + 0.55f * (0.5f - 0.5f * std::cos(t * 6.2831853f * 2.0f));
}

static std::string joinAttributionNames(const std::vector<std::string>& gens)
{
	if (gens.empty()) return "None unlocked yet";
	std::string out;
	for (size_t i = 0; i < gens.size(); ++i)
	{
		if (i > 0) out += ", ";
		Int idx = generalIndexFromKey(gens[i]);
		out += (idx >= 0 && idx < 9) ? kGeneralShort[idx] : gens[i];
	}
	return out;
}

static void drawBossGateHex(Int cx, Int cy, Int r, Int owned, Int req, Bool hovered, Bool pinned)
{
	const LogicMapTheme& th = g_view.theme;
	Bool ready = (owned >= req);
	const Real pulseA = ready ? bossUnlockPulseAlpha() : 1.0f;
	Color rim = ready ? th.bossUnlockedGlow.withAlpha(static_cast<UnsignedByte>(220.0f * pulseA)) : th.factionBoss.toColor();
	fillTierShape(cx, cy, r + sc(2, 1), "hard", th.pinHalo.toColor());
	fillTierShape(cx, cy, r, "hard", ready ? GameMakeColor(18, 58, 38, 245) : th.bossPanelTint.withAlpha(245));
	outlineTierShape(cx, cy, static_cast<Real>(r), "hard", (hovered || pinned ? 2.4f : 1.8f) * strokeUnit(),
		hovered ? GameMakeColor(255, 255, 255, 255) : rim);
	char mb[16];
	std::snprintf(mb, sizeof(mb), "%d/%d", owned, req);
	drawTokenGlyph(cx, cy, r, mb, g_view.fontSmallBold, ready ? th.bossUnlockedGlow.toColor() : th.textPrimary.toColor());
	if (pinned)
		drawReticle(cx, cy, r + sc(6, 4), sc(5, 3));
}

// Ruler band (500u ticks + A..H / 1..8) and subtle interior tactical grid
static void drawRulerBandAndGrid(const RectI& mapR, const MapData& md)
{
	const LogicMapTheme& th = g_view.theme;
	Int stepW = 500;
	Color gridCol = GameMakeColor(190, 220, 255, 22);
	Color tickCol = th.textMuted.withAlpha(190);
	Int cols = (std::max)(1, md.worldWidth / stepW);
	Int rows = (std::max)(1, md.worldHeight / stepW);

	for (Int c = 1; c < cols; ++c)
	{
		Int sx, sy;
		worldToScreen(mapR, md.worldWidth, md.worldHeight, static_cast<Real>(c * stepW), 0.0f, sx, sy);
		if (sx > mapR.x && sx < mapR.x + mapR.w)
			TheDisplay->drawLine(sx, mapR.y, sx, mapR.y + mapR.h, 1.0f, gridCol);
	}
	for (Int r = 1; r < rows; ++r)
	{
		Int sx, sy;
		worldToScreen(mapR, md.worldWidth, md.worldHeight, 0.0f, static_cast<Real>(r * stepW), sx, sy);
		if (sy > mapR.y && sy < mapR.y + mapR.h)
			TheDisplay->drawLine(mapR.x, sy, mapR.x + mapR.w, sy, 1.0f, gridCol);
	}
	// Column letters along top edge & row numbers along left edge (outside mapR if room)
	Int thH = measureTextH(g_view.fontMicro);
	for (Int c = 0; c < cols && c < 12; ++c)
	{
		Int sx0, sx1, dum;
		worldToScreen(mapR, md.worldWidth, md.worldHeight, static_cast<Real>(c * stepW), 0.0f, sx0, dum);
		worldToScreen(mapR, md.worldWidth, md.worldHeight, static_cast<Real>((std::min)(md.worldWidth, (c + 1) * stepW)), 0.0f, sx1, dum);
		char ch[4];
		ch[0] = static_cast<char>('A' + c); ch[1] = 0;
		drawTextEx(g_view.fontMicro, sx0, mapR.y - thH - sc(2), ch, tickCol, (std::max)(8, sx1 - sx0), TRUE, FALSE);
	}
	for (Int r = 0; r < rows && r < 12; ++r)
	{
		Int sy0, sy1, dum;
		worldToScreen(mapR, md.worldWidth, md.worldHeight, 0.0f, static_cast<Real>(md.worldHeight - r * stepW), dum, sy0);
		worldToScreen(mapR, md.worldWidth, md.worldHeight, 0.0f, static_cast<Real>((std::max)(0, md.worldHeight - (r + 1) * stepW)), dum, sy1);
		char num[8];
		std::snprintf(num, sizeof(num), "%d", r + 1);
		drawTextEx(g_view.fontMicro, mapR.x - sc(16), (sy0 + sy1) / 2 - thH / 2, num, tickCol, sc(14), TRUE, FALSE);
	}
}

// Minimal visual MAP KEY for portrait side gutters — big tokens + 1-word labels only (no prose)
static void drawPortraitMapKey(Int x, Int y, Int w, Int h, const MapData& md)
{
	const LogicMapTheme& th = g_view.theme;
	Int cy = y + sc(10);
	Int pad = sc(10);
	drawText(g_view.fontHeading, x + pad, cy, mapShortLabel(md.mapKey), factionRgbaForKey(md.mapKey).toColor(), w - pad * 2);
	cy += measureTextH(g_view.fontHeading) + sc(10);
	TheDisplay->drawLine(x + pad, cy, x + w - pad, cy, 2.0f * strokeUnit(), th.panelBorder.withAlpha(160));
	cy += sc(14);

	Int r = sc(10, 7);
	Int rowH = sc(38, 28);
	auto keyTok = [&](const char* txt, const char* tier, const char* st, RGBA col) {
		if (cy + rowH > y + h - sc(12)) return;
		drawToken(x + pad + r + sc(6), cy + rowH / 2, r, tier, st, col, FALSE);
		drawText(g_view.fontSmallBold, x + pad + r * 2 + sc(22), centerTextY(g_view.fontSmallBold, cy, rowH),
			txt, th.textPrimary.toColor(), w - pad * 2 - r * 2 - sc(24));
		cy += rowH;
	};
	keyTok("In Logic", "easy", "green_strong", th.stateGreenStrong);
	keyTok("Hard Logic", "easy", "yellow", th.stateYellow);
	keyTok("Locked", "easy", "red", th.stateRed);
	keyTok("Cleared", "easy", "cleared_confirmed", th.stateClearedConfirmed);
	cy += sc(14);
	RGBA neut{ 196, 206, 222, 255 };
	keyTok("Easy", "easy", "green", neut);
	keyTok("Medium", "medium", "green", neut);
	keyTok("Hard", "hard", "green", neut);
	cy += sc(14);
	if (cy + rowH * 2 <= y + h - sc(12))
	{
		Int cw, chh;
		countStripSize(5, 1, FALSE, cw, chh);
		drawCountStrip(x + pad + cw / 2, cy + (rowH - chh) / 2, 5, 1, 2, 1, FALSE, countChipRemColor("green_strong", th.stateGreenStrong), th.stateGreenStrong.toColor());
		drawText(g_view.fontSmallBold, x + pad + cw + sc(10), centerTextY(g_view.fontSmallBold, cy, rowH),
			"1 check each", th.textPrimary.toColor(), w - pad * 2 - cw - sc(12));
		cy += rowH;
		countStripSize(5, 1, TRUE, cw, chh);
		drawCountStrip(x + pad + cw / 2, cy + (rowH - chh) / 2, 5, 1, 0, 0, TRUE, countChipRemColor("green_strong", th.stateGreenStrong), th.stateGreenStrong.toColor());
		drawText(g_view.fontSmallBold, x + pad + cw + sc(10), centerTextY(g_view.fontSmallBold, cy, rowH),
			"1 check total", th.textPrimary.toColor(), w - pad * 2 - cw - sc(12));
		cy += rowH;
	}
	if (cy + rowH <= y + h - sc(12))
	{
		drawPlayerMarker(x + pad + r + sc(6), cy + rowH / 2, r * 2, r * 2, g_view.fontTag);
		drawText(g_view.fontSmallBold, x + pad + r * 2 + sc(22), centerTextY(g_view.fontSmallBold, cy, rowH),
			"Player Base", th.playerMarker.toColor(), w - pad * 2 - r * 2 - sc(24));
		cy += rowH;
	}
	if (cy + rowH <= y + h - sc(12))
	{
		drawHQMarker(x + pad + r + sc(6), cy + rowH / 2, r + sc(1), th.stateRed.toColor());
		drawText(g_view.fontSmallBold, x + pad + r * 2 + sc(22), centerTextY(g_view.fontSmallBold, cy, rowH),
			"Enemy HQ", th.textPrimary.toColor(), w - pad * 2 - r * 2 - sc(24));
		cy += rowH;
	}
	if (cy + rowH <= y + h - sc(12))
	{
		drawHintBadge(x + pad + r + sc(4), cy + rowH / 2 + sc(4), 0, th.hintProgression.toColor(), nullptr);
		drawText(g_view.fontSmallBold, x + pad + r * 2 + sc(22), centerTextY(g_view.fontSmallBold, cy, rowH),
			"Hint", th.hintProgression.toColor(), w - pad * 2 - r * 2 - sc(24));
	}
}

// Zero Hour v6 Mission Header + 3 Big Visual Gate Steps (OPEN -> HOLD -> WIN)
static void drawInteractiveReadinessCard(
	Int x, Int y, Int w, Int h, const MapData& md, Int mx, Int my,
	InspectTarget& ioHover, const InspectTarget& pinned)
{
	const LogicMapTheme& th = g_view.theme;
	std::string rGen;
	const RouteData* rt = activeRouteForMap(md, &rGen);
	RGBA fCol = factionRgbaForKey(md.mapKey);

	drawInfoCard(x, y, w, h, th.panelBgAlt.toColor(), th.panelBorder.withAlpha(115), FALSE, FALSE, fCol.withAlpha(205));
	Int padX = sc(14);
	Int ry = y + sc(10);
	Int innerW = w - padX * 2;

	Bool entryOk = rt ? rt->entryAllowed : md.entryAllowed;
	Bool isMirror = (rt && !rt->legal && !g_view.selectedGeneral.empty());
	std::string entTxt = entryOk ? "OPEN" : (isMirror ? "MIRROR" : "LOCKED");
	Color entCol = entryOk ? th.stateGreenStrong.toColor() : (isMirror ? th.textSecondary.toColor() : th.stateRed.toColor());
	Int badgeH = (std::max)(sc(30, 22), measureTextH(g_view.fontMicroBold) + sc(10, 6));
	Int entW = (std::max)(sc(80, 60), measureTextW(g_view.fontMicroBold, entTxt) + sc(18));

	// Quiet status pill (far right) — Playing-As selector lives exclusively in the top header bar.
	Int rightEdge = x + w - padX;
	Int entX = rightEdge - entW;
	drawInfoCard(entX, ry, entW, badgeH, entryOk ? th.gatePassBg.withAlpha(95) : th.gateFailBg.withAlpha(95),
		scaleAlpha(entCol, 0.55f));
	drawText(g_view.fontMicroBold, entX + 2, centerTextY(g_view.fontMicroBold, ry, badgeH), entTxt, entCol, entW - 4, TRUE);

	// Big Challenge Title ("VS. Tank General" so enemy challenge is unmistakable from playable general!)
	Int titleMaxW = entX - (x + padX) - sc(10);
	std::string vsTitle = "VS. " + md.label;
	drawText(g_view.fontHeading, x + padX, centerTextY(g_view.fontHeading, ry, badgeH),
		vsTitle, th.textPrimary.toColor(), titleMaxW);
	ry += badgeH + sc(10);

	// 3 Sleek Quiet Stage Steps (OPEN -> HOLD -> WIN, or Boss Finale Readiness: MEDALS | COALITION | FINALE)
	Int arrowGap = sc(14, 8);
	Int gW = (innerW - arrowGap * 2) / 3;
	Int topH = measureTextH(g_view.fontSmallBold);
	Int subH = measureTextH(g_view.fontMicro);
	Int minGH = topH + subH + sc(10, 6);
	Int gH = (std::max)(minGH, (std::max)(sc(46, 34), y + h - sc(10, 6) - ry));
	const Bool isBossCard = (md.mapKey == "boss");
	const char* gNames[3] = { "OPEN", "HOLD", "WIN" };
	std::string gSub[3] = { "Easy Camps", "Med Camps", "Hard & HQ" };
	Bool gPass[3] = { rt && rt->opening && rt->entryAllowed, rt && rt->hold && rt->entryAllowed, rt && rt->win && rt->entryAllowed };
	if (isBossCard)
	{
		const Int ownedM = static_cast<Int>(g_view.snap.medalsOwned.size());
		const Int reqM = g_view.snap.medalsRequired;
		Int unlG = 0;
		for (Int gi2 = 0; gi2 < 9; ++gi2)
		{
			if (TheArchipelagoState && TheArchipelagoState->isGeneralUnlocked(gi2))
				++unlG;
		}
		const Bool bEntry = ownedM >= reqM;
		const Bool bDone = isVictoryLocallyDone(md);
		const Bool bCoalWin = md.coalitionRoute.present ? md.coalitionRoute.win : FALSE;
		gNames[0] = "MEDALS";
		gNames[1] = "COALITION";
		gNames[2] = "FINALE";
		char mb[32], cb[32];
		std::snprintf(mb, sizeof(mb), "%d/%d", ownedM, reqM);
		std::snprintf(cb, sizeof(cb), "%d/9 Generals", unlG);
		gSub[0] = mb;
		gSub[1] = cb;
		gSub[2] = bDone ? "Victory" : (!bEntry ? "Locked" : (bCoalWin ? "Ready" : "Under-Equip"));
		gPass[0] = bEntry;
		gPass[1] = (unlG > 0);
		gPass[2] = bDone || (bEntry && bCoalWin);
	}

	for (Int gi = 0; gi < 3; ++gi)
	{
		Int gx = x + padX + gi * (gW + arrowGap);
		InspectTarget gt;
		if (isBossCard)
		{
			gt.kind = (gi < 2) ? INSPECT_BOSS_GATE : INSPECT_ENEMY_HQ;
			gt.intArg = 0;
			gt.strArg = "boss";
		}
		else
		{
			gt.kind = INSPECT_GATE;
			gt.intArg = gi;
			gt.strArg = md.mapKey;
		}
		Bool hov = isHovered(gx, ry, gW, gH, mx, my);
		Bool pin = (pinned == gt);
		if (hov) ioHover = gt;

		Color fill = (hov || pin) ? th.tabBgActive.toColor()
			: (gPass[gi] ? th.gatePassBg.withAlpha(92) : th.gateFailBg.withAlpha(78));
		Color brd = (hov || pin) ? th.panelBorderStrong.toColor()
			: (gPass[gi] ? th.stateGreenStrong.withAlpha(115) : th.panelBorder.withAlpha(110));
		drawInfoCard(gx, ry, gW, gH, fill, brd, hov || pin);

		Int padT = (std::max)(2, (gH - topH - subH - 1) / 2);
		Int topY = ry + padT;
		Int subY = topY + topH + 1;
		Int glyphR = sc(5, 4);
		Color gColTxt = (hov || pin) ? th.cornerTick.toColor() : (gPass[gi] ? th.stateGreenStrong.toColor() : th.textPrimary.toColor());
		Int nameW = measureTextW(g_view.fontSmallBold, gNames[gi]);
		Int totalTopW = glyphR * 2 + sc(7, 4) + nameW;
		Int startTopX = gx + (gW - totalTopW) / 2;
		drawStatusGlyph(startTopX + glyphR, topY + topH / 2, glyphR, gPass[gi],
			gPass[gi] ? th.stateGreenStrong.toColor() : th.stateRed.toColor());
		drawText(g_view.fontSmallBold, startTopX + glyphR * 2 + sc(7, 4), topY, gNames[gi], gColTxt);

		drawText(g_view.fontMicro, gx + sc(4, 2), subY, gSub[gi],
			th.textSecondary.toColor(), gW - sc(8, 4), TRUE);

		pushHit(gx, ry, gW, gH, HIT_INSPECT_TARGET, static_cast<Int>(gt.kind), gt.strArg, "", gt.intArg);

		if (gi < 2)
		{
			Int ax = gx + gW + arrowGap / 2;
			Int ay = ry + gH / 2;
			Color ac = gPass[gi] ? th.stateGreenStrong.withAlpha(220) : th.textMuted.withAlpha(140);
			TheDisplay->drawLine(ax - sc(4), ay - sc(5), ax + sc(3), ay, 2.0f * strokeUnit(), ac);
			TheDisplay->drawLine(ax + sc(3), ay, ax - sc(4), ay + sc(5), 2.0f * strokeUnit(), ac);
		}
	}
}

// -----------------------------------------------------------------------------
// Zero Hour v6 Universal Visual Inspector — Information Behind Interaction!
// Big cameos, tactile check squares, visual chips + 56px bottom hover-detail strip.
// -----------------------------------------------------------------------------
// Deterministic tactical camp formation shared by both map miniature pips and inspector formation pad.
// Mimics a real camp guard perimeter while keeping one consistent formation grammar per unit count.
static void getCampFormationSlot(Int idx, Int count, Real& outFx, Real& outFy, const char*& outSlotName)
{
	outFx = 0.0f; outFy = 0.0f; outSlotName = "Center";
	if (count <= 1) return;
	if (count == 2)
	{
		static const Real kX[2] = { -0.56f, 0.56f };
		static const char* kN[2] = { "Left Flank", "Right Flank" };
		Int i = (std::max)(0, (std::min)(1, idx));
		outFx = kX[i]; outFy = 0.0f; outSlotName = kN[i];
		return;
	}
	if (count == 3)
	{
		static const Real kX[3] = { 0.0f, -0.64f, 0.64f };
		static const Real kY[3] = { -0.58f, 0.46f, 0.46f };
		static const char* kN[3] = { "Front Point", "Rear-Left", "Rear-Right" };
		Int i = (std::max)(0, (std::min)(2, idx));
		outFx = kX[i]; outFy = kY[i]; outSlotName = kN[i];
		return;
	}
	if (count == 4)
	{
		static const Real kX[4] = { -0.56f, 0.56f, -0.56f, 0.56f };
		static const Real kY[4] = { -0.52f, -0.52f, 0.52f, 0.52f };
		static const char* kN[4] = { "Front-Left", "Front-Right", "Rear-Left", "Rear-Right" };
		Int i = (std::max)(0, (std::min)(3, idx));
		outFx = kX[i]; outFy = kY[i]; outSlotName = kN[i];
		return;
	}
	if (count == 5)
	{
		static const Real kX[5] = { -0.48f, 0.48f, -0.76f, 0.0f, 0.76f };
		static const Real kY[5] = { -0.56f, -0.56f, 0.34f, 0.62f, 0.34f };
		static const char* kN[5] = { "Front-Left", "Front-Right", "Rear-Left", "Rear-Center", "Rear-Right" };
		Int i = (std::max)(0, (std::min)(4, idx));
		outFx = kX[i]; outFy = kY[i]; outSlotName = kN[i];
		return;
	}
	if (count == 6)
	{
		static const Real kX[6] = { -0.74f, 0.0f, 0.74f, -0.74f, 0.0f, 0.74f };
		static const Real kY[6] = { -0.50f, -0.70f, -0.50f, 0.50f, 0.70f, 0.50f };
		static const char* kN[6] = { "Front-Left", "Front-Center", "Front-Right", "Rear-Left", "Rear-Center", "Rear-Right" };
		Int i = (std::max)(0, (std::min)(5, idx));
		outFx = kX[i]; outFy = kY[i]; outSlotName = kN[i];
		return;
	}
	if (count == 7)
	{
		static const Real kX[7] = { -0.76f, 0.0f, 0.76f, 0.0f, -0.76f, 0.0f, 0.76f };
		static const Real kY[7] = { -0.58f, -0.78f, -0.58f, 0.0f, 0.58f, 0.78f, 0.58f };
		static const char* kN[7] = { "Front-Left", "Front-Center", "Front-Right", "Center", "Rear-Left", "Rear-Center", "Rear-Right" };
		Int i = (std::max)(0, (std::min)(6, idx));
		outFx = kX[i]; outFy = kY[i]; outSlotName = kN[i];
		return;
	}
	if (count == 8)
	{
		static const Real kX[8] = { -0.72f, 0.0f, 0.72f, -0.84f, 0.84f, -0.72f, 0.0f, 0.72f };
		static const Real kY[8] = { -0.52f, -0.68f, -0.52f, 0.0f, 0.0f, 0.52f, 0.68f, 0.52f };
		static const char* kN[8] = { "Front-Left", "Front-Center", "Front-Right", "Left Flank", "Right Flank", "Rear-Left", "Rear-Center", "Rear-Right" };
		Int i = (std::max)(0, (std::min)(7, idx));
		outFx = kX[i]; outFy = kY[i]; outSlotName = kN[i];
		return;
	}
	Real ang = -kPi * 0.5f + (2.0f * kPi * static_cast<Real>(idx)) / static_cast<Real>(count);
	outFx = std::cos(ang) * 0.78f;
	outFy = std::sin(ang) * 0.68f;
	outSlotName = "Perimeter";
}

static std::string shortUnitCode(const std::string& displayName)
{
	std::string lc = toLowerCopy(displayName);
	if (lc.find("battlemaster") != std::string::npos) return "BM";
	if (lc.find("emperor") != std::string::npos) return "EO";
	if (lc.find("overlord") != std::string::npos) return "OL";
	if (lc.find("humvee") != std::string::npos) return "HV";
	if (lc.find("comanche") != std::string::npos) return "CM";
	if (lc.find("tomahawk") != std::string::npos) return "TM";
	if (lc.find("pathfinder") != std::string::npos) return "PF";
	if (lc.find("crusader") != std::string::npos) return "CR";
	if (lc.find("paladin") != std::string::npos) return "PL";
	if (lc.find("helix") != std::string::npos) return "HX";
	if (lc.find("avenger") != std::string::npos) return "AV";
	if (lc.find("gattling") != std::string::npos) return "GT";
	if (lc.find("scorpion") != std::string::npos) return "SC";
	if (lc.find("marauder") != std::string::npos) return "MR";
	if (lc.find("technical") != std::string::npos) return "TC";
	if (lc.find("buggy") != std::string::npos) return "RB";
	if (lc.find("quad") != std::string::npos) return "QC";
	if (lc.find("scud") != std::string::npos) return "SD";
	if (lc.find("dragon") != std::string::npos) return "DR";
	if (lc.find("inferno") != std::string::npos) return "IN";
	if (lc.find("outpost") != std::string::npos) return "OP";
	if (lc.find("ranger") != std::string::npos) return "RG";
	if (lc.find("rebel") != std::string::npos) return "RB";
	if (lc.find("hijacker") != std::string::npos) return "HJ";
	if (lc.find("jarmen") != std::string::npos) return "JK";
	if (lc.find("lotus") != std::string::npos) return "LT";
	if (lc.find("burton") != std::string::npos) return "CB";
	// Fallback: first letter of first two non-parenthesized words, or first 2 chars
	std::string base = displayName;
	size_t paren = base.find('(');
	if (paren != std::string::npos) base = base.substr(0, paren);
	std::string code;
	Bool startW = TRUE;
	for (size_t i = 0; i < base.size() && code.size() < 2; ++i)
	{
		unsigned char ch = static_cast<unsigned char>(base[i]);
		if (std::isalnum(ch))
		{
			if (startW)
			{
				code.push_back(static_cast<char>(std::toupper(ch)));
				startW = FALSE;
			}
		}
		else
		{
			startW = TRUE;
		}
	}
	if (code.size() < 2)
	{
		code.clear();
		for (size_t i = 0; i < base.size() && code.size() < 2; ++i)
			if (std::isalnum(static_cast<unsigned char>(base[i])))
				code.push_back(static_cast<char>(std::toupper(static_cast<unsigned char>(base[i]))));
	}
	return code.empty() ? "U" : code;
}

static std::string shortUpgradeLabel(const std::string& rawUpg)
{
	std::string s = rawUpg;
	const char* prefixes[] = {
		"Upgrade_America", "Upgrade_China", "Upgrade_GLA",
		"Upgrade_AirForce", "Upgrade_Laser", "Upgrade_SuperWeapon",
		"Upgrade_Tank", "Upgrade_Nuke", "Upgrade_Infantry",
		"Upgrade_Toxin", "Upgrade_Stealth", "Upgrade_Demo", "Upgrade_"
	};
	for (size_t i = 0; i < sizeof(prefixes) / sizeof(prefixes[0]); ++i)
	{
		size_t plen = std::strlen(prefixes[i]);
		if (s.size() > plen && s.compare(0, plen, prefixes[i]) == 0)
		{
			s = s.substr(plen);
			break;
		}
	}
	// Insert spaces before internal capitals (e.g. CompositeArmor -> Composite Armor)
	std::string out;
	for (size_t i = 0; i < s.size(); ++i)
	{
		if (i > 0 && std::isupper(static_cast<unsigned char>(s[i])) && std::islower(static_cast<unsigned char>(s[i - 1])))
			out.push_back(' ');
		if (s[i] == '_') out.push_back(' ');
		else out.push_back(s[i]);
	}
	return out;
}

static Color defenderGroupAccent(Int groupIdx)
{
	static const RGBA kAcc[4] = {
		{ 112, 212, 248, 255 }, // Ice Cyan (Group 1)
		{ 248, 194,  86, 255 }, // Warm Amber (Group 2)
		{ 196, 152, 246, 255 }, // Soft Violet (Group 3)
		{ 110, 232, 186, 255 }  // Mint Teal (Group 4)
	};
	return kAcc[(groupIdx < 0 ? 0 : groupIdx) % 4].toColor();
}

static std::string titleCaseWords(const std::string& raw)
{
	std::string out;
	out.reserve(raw.size());
	Bool capNext = TRUE;
	for (size_t i = 0; i < raw.size(); ++i)
	{
		char ch = raw[i];
		if (ch == '_') ch = ' ';
		if (std::isspace(static_cast<unsigned char>(ch)) || ch == ':' || ch == '-' || ch == '/' || ch == '(')
		{
			out.push_back(ch);
			capNext = TRUE;
		}
		else
		{
			if (capNext && std::islower(static_cast<unsigned char>(ch)))
				out.push_back(static_cast<char>(std::toupper(static_cast<unsigned char>(ch))));
			else
				out.push_back(ch);
			capNext = FALSE;
		}
	}
	return out;
}

static std::string prettyGeneralTitle(const std::string& key)
{
	std::string lc = toLowerCopy(key);
	if (lc == "air_force") return "Air Force";
	if (lc == "laser") return "Laser";
	if (lc == "superweapon") return "Superweapons";
	if (lc == "tank") return "Tank";
	if (lc == "infantry") return "Infantry";
	if (lc == "nuke") return "Nuke";
	if (lc == "toxin") return "Toxin";
	if (lc == "demolition" || lc == "demo") return "Demolition";
	if (lc == "stealth") return "Stealth";
	if (lc == "boss") return "General Leang";
	return titleCaseWords(key);
}

static std::string prettyItemLabel(const std::string& itemName, const std::string& category, Bool inCategoryGrid)
{
	if (itemName == "Shared War Factories and Arms Dealers") return "War Factory & Arms Dealer";
	if (itemName == "Shared Airfields") return "Airfields";
	if (itemName == "Shared Strategy Buildings") return "Strategy Buildings";
	if (itemName == "Shared Base Defenses") return "Base Defenses";
	if (itemName == "Income Buildings") return "Income Buildings";
	if (itemName == "Superweapon Buildings") return "Superweapon Buildings";
	if (itemName == "Upgrade Radar") return "Radar Upgrade";
	if (itemName == "Progressive Starting Money") return "Starting Cash (+$500)";
	if (itemName.compare(0, 18, "Playable General: ") == 0)
	{
		std::string g = prettyGeneralTitle(itemName.substr(18));
		return inCategoryGrid ? (g + " General") : ("Playable General: " + g);
	}
	if (itemName.compare(0, 15, "Mission Entry: ") == 0)
	{
		std::string g = prettyGeneralTitle(itemName.substr(15));
		return inCategoryGrid ? (g + " Challenge") : ("Mission Entry: " + g);
	}
	if (category == "medal")
	{
		if (itemName.size() > 14 && itemName.compare(itemName.size() - 14, 14, " General Medal") == 0)
			return inCategoryGrid ? (itemName.substr(0, itemName.size() - 14) + " Medal") : itemName;
	}
	if (itemName.compare(0, 7, "Shared ") == 0)
		return titleCaseWords(itemName.substr(7));
	return titleCaseWords(itemName);
}

// =============================================================================
// Systematic Player Disclosure & Advice Layer
// -----------------------------------------------------------------------------
// Policy:
//   - EXPLICIT (always shown concretely): Mission Entry unlocks, Playable General
//     / Mirror restrictions, Victory Medals / Boss Gate, apparent Water Crossing.
//   - ADVISORY (general guidance, zero raw formulas/thresholds/ratios): Economy,
//     Holding Power, Combat Arsenal/Counters, Siege/Base-Breaking power.
// Centralizing this mapping makes it trivial to refine as logic rules evolve.
// =============================================================================
struct TacticalAdviceChip
{
	Bool isExplicit;
	Bool ok;
	std::string label;
	std::string title;
	std::string advice;
};

static std::string prettyEntryBlocker(const MapData& md, const RouteData* rt)
{
	if (rt && !rt->legal && !g_view.selectedGeneral.empty())
		return "Mirror match — switch Playing As to another general.";
	if (md.mapKey == "boss")
		return "Collect the required Victory Medals to unlock General Leang.";
	return "Requires " + prettyGeneralTitle(md.mapKey) + " Challenge Entry.";
}

static std::vector<TacticalAdviceChip> collectStageAdvice(
	const MapData& md, const RouteData& rt, Int stageIdx, Int effectiveCash, const std::string& rGen)
{
	std::vector<TacticalAdviceChip> out;
	const std::vector<std::string>& miss = (stageIdx == 0) ? rt.missingOpening
		: (stageIdx == 1) ? rt.missingHold : rt.missingWin;
	Int reqCash = (stageIdx == 0) ? rt.cashOpen : (stageIdx == 1) ? rt.cashHold : rt.cashWin;
	Bool pass = rt.entryAllowed && ((stageIdx == 0) ? rt.opening : (stageIdx == 1) ? rt.hold : rt.win);

	// 1) EXPLICIT: Challenge Entry / Mirror / Boss Medals
	out.push_back({ TRUE, rt.entryAllowed,
		md.mapKey == "boss" ? "Victory Medals" : "Challenge Entry",
		md.mapKey == "boss" ? "Boss Gate Requirement" : "Challenge Access",
		rt.entryAllowed ? ("Unlocked and legal as " + generalShortLabel(rGen) + ".") : prettyEntryBlocker(md, &rt) });

	// 2) EXPLICIT (apparent map feature): Water Crossing on island maps
	if (md.waterBarrierY > 0 && stageIdx == 2)
	{
		out.push_back({ TRUE, rt.hasWaterCross, "Water Crossing", "Off-Island Crossing (Logic)",
			rt.hasWaterCross
				? "You have tools to reach or strike across the water channel."
				: "Northern island objectives need a way to cross or strike over water (air power, long-range weapons, or special reach)." });
	}

	// 3) ADVISORY: Systematically classify computed shortfalls into general player pillars (no raw formulas!)
	Bool needEcon = (effectiveCash < reqCash);
	Bool needSiege = FALSE;
	Bool needArsenal = FALSE;
	Bool needStability = FALSE;
	if (stageIdx == 2)
	{
		Int needP = (md.mapKey == "boss") ? 2 : 1;
		if (static_cast<Int>(rt.pillars.size()) < needP) needSiege = TRUE;
	}
	for (size_t i = 0; i < miss.size(); ++i)
	{
		std::string lc = toLowerCopy(miss[i]);
		if (lc.find("cash") != std::string::npos || lc.find("income") != std::string::npos || lc.find("market") != std::string::npos || lc.find("hacker") != std::string::npos || lc.find("drop") != std::string::npos)
			needEcon = TRUE;
		else if (lc.find("breaker") != std::string::npos || lc.find("siege") != std::string::npos || lc.find("superweapon") != std::string::npos)
			needSiege = TRUE;
		else if (lc.find("hold") != std::string::npos || lc.find("open") != std::string::npos || lc.find("defense") != std::string::npos)
			needStability = TRUE;
		else if (lc.find("water") == std::string::npos)
			needArsenal = TRUE;
	}

	if (needEcon)
		out.push_back({ FALSE, FALSE, "Stronger Economy", "Economy Advice",
			"More starting funds or steady late-game income will help sustain this stage." });
	if (needStability)
		out.push_back({ FALSE, FALSE, "Mid-Game Stability", "Holding Power Advice",
			"Build up stronger base defenses, mobility, or early unit coverage before pushing deeper." });
	if (needArsenal)
		out.push_back({ FALSE, FALSE, "Broader Arsenal", "Combat Coverage Advice",
			"Unlocking stronger anti-armor, anti-air, or tech options helps answer tougher enemy units." });
	if (needSiege)
		out.push_back({ FALSE, FALSE, "Siege / Heavy Power", "Base-Breaking Advice",
			"Bring heavier firepower—such as artillery, heavy armor, strike aircraft, or superweapons—to crack fortified bases." });

	if (pass)
		out.push_back({ FALSE, TRUE, "Stage Ready", "Readiness Assessment",
			"Your current unlocks look well-suited for this stage as " + generalShortLabel(rGen) + "." });
	return out;
}

static std::string campThreatSubtitle(const CampData& c, Int sav, Int tot, Bool compact = FALSE)
{
	const char* tierLbl = (c.tier == "easy") ? (compact ? "Easy" : "Easy Camp")
		: (c.tier == "medium") ? (compact ? "Medium" : "Medium Camp")
		: (compact ? "Hard" : "Hard Camp");
	const char* guardLbl = (c.tier == "hard" || c.veterancyRank >= 3) ? "Elite Guard"
		: (c.tier == "medium" || c.veterancyRank >= 2) ? "Veteran Guard" : "Standard Guard";
	char buf[96];
	if (compact)
		std::snprintf(buf, sizeof(buf), "%s  •  %d/%d Cleared", tierLbl, sav, tot);
	else
		std::snprintf(buf, sizeof(buf), "%s  •  %s  •  %d/%d Cleared", tierLbl, guardLbl, sav, tot);
	return std::string(buf);
}

static std::string campVerdictAdvice(const MapData& md, const CampData& c, const RouteData* rt, const std::string& st, Bool gatePass, Bool countersOk)
{
	if (isInLogicState(st))
		return "IN LOGIC  •  Well-equipped to clear this camp";
	if (!rt || !rt->entryAllowed)
		return "LOCKED  •  " + prettyEntryBlocker(md, rt);
	if (c.offIsland && !rt->hasWaterCrossCamp)
		return "LOCKED  •  Across water — needs direct off-island assault (air or Sneak Attack)";
	const char* prefix = (st == "yellow") ? "HARD LOGIC  •  " : "LOCKED  •  ";
	if (!countersOk && !gatePass)
		return std::string(prefix) + "Tough guards and stronger economy or tech recommended";
	if (!countersOk)
		return std::string(prefix) + "Lacking a comfortable counter for some defenders here";
	if (!gatePass)
	{
		if (c.tier == "hard")
			return std::string(prefix) + "Counters look okay — stronger late-game economy or heavy firepower advised";
		if (c.tier == "medium")
			return std::string(prefix) + "Counters look okay — stronger mid-game economy or tech advised";
		return std::string(prefix) + "Stronger early economy or opening units advised";
	}
	return std::string(prefix) + "Additional unlocks recommended before engaging";
}

static std::string shortCapLabel(const std::string& cap)
{
	std::string lc = toLowerCopy(cap);
	if (lc.find("anti-heavy") != std::string::npos || lc.find("antiheavy") != std::string::npos) return "Anti-Heavy";
	if (lc.find("anti-armor") != std::string::npos || lc.find("antiarmor") != std::string::npos) return "Anti-Armor";
	if (lc.find("anti-inf") != std::string::npos) return "Anti-Infantry";
	if (lc.find("heavy anti-air") != std::string::npos || lc.find("heavyaa") != std::string::npos) return "Heavy AA";
	if (lc.find("light anti-air") != std::string::npos || lc.find("lightaa") != std::string::npos) return "Anti-Air";
	if (lc.find("anti-artillery") != std::string::npos || lc.find("antiarty") != std::string::npos) return "Anti-Artillery";
	if (lc.find("mobile") != std::string::npos && lc.find("detect") != std::string::npos) return "Mobile Detect";
	if (lc.find("detect") != std::string::npos) return "Stealth Detect";
	if (lc.find("income") != std::string::npos) return "2nd Income";
	if (lc.find("water") != std::string::npos) return "WaterCross";
	if (lc.find("basebreaker") != std::string::npos) return "BaseBreaker";
	if (lc.find("defense") != std::string::npos) return "Base Defense";
	if (lc.find("tech") != std::string::npos) return "Tech Tier";
	if (lc.find("cash") != std::string::npos) return "Starting Cash";
	if (lc.find("hold gate") != std::string::npos) return "Hold Gate";
	if (lc.find("open") != std::string::npos && lc.find("gate") != std::string::npos) return "Open Gate";
	return titleCaseWords(cap);
}

static void drawUniversalInspectorDossier(
	const RectI& box, const InspectTarget& target, Bool isHoverPreview,
	const std::string& fallbackMapKey, Int mx, Int my, Bool isOverlay,
	Int& ioScrollPx, Int& outMaxScrollPx, Int& outNextHintLocId, std::string& outHintBtnLabel)
{
	const LogicMapTheme& th = g_view.theme;
	const LogicMapSnapshot& snap = g_view.snap;
	outNextHintLocId = 0;
	outHintBtnLabel = "HINT";

	Color boxBorder = isHoverPreview ? th.waterLine.withAlpha(145) : th.panelBorder.withAlpha(110);
	drawInfoCard(box.x, box.y, box.w, box.h, th.panelBgAlt.toColor(), boxBorder, FALSE, TRUE);

	// Compact top mode bar (clean hairline header, no nested 4px steel bezel)
	Int modeH = (std::max)(sc(30, 22), measureTextH(g_view.fontMicro) + sc(8, 4));
	drawGradRectV(box.x + 1, box.y + 1, box.w - 2, modeH,
		isHoverPreview ? GameMakeColor(22, 44, 74, 130) : GameMakeColor(18, 23, 32, 118),
		isHoverPreview ? GameMakeColor(12, 24, 44, 135) : GameMakeColor(10, 14, 20, 122), 4);
	TheDisplay->drawLine(box.x + 1, box.y + 1 + modeH, box.x + box.w - 1, box.y + 1 + modeH,
		1.0f, isHoverPreview ? th.waterLine.withAlpha(135) : th.panelBorder.withAlpha(95));
	drawText(g_view.fontMicro, box.x + sc(14), centerTextY(g_view.fontMicro, box.y + 1, modeH),
		isHoverPreview ? "PREVIEWING  (Click to pin)" : "PINNED",
		isHoverPreview ? th.waterLine.toColor() : th.textMuted.toColor(), box.w - sc(110));
	if (!isHoverPreview && target.kind != INSPECT_MAP_SUMMARY && g_view.activeTab == TAB_MAP)
	{
		Int ubW = (std::max)(sc(104, 72), measureTextW(g_view.fontTag, "MAP INFO") + sc(18, 12));
		Int ubX = box.x + box.w - ubW - sc(6);
		Int ubY = box.y + sc(3);
		Int ubH = modeH - sc(4);
		Bool ubHov = isHovered(ubX, ubY, ubW, ubH, mx, my);
		drawInfoCard(ubX, ubY, ubW, ubH, ubHov ? th.tabBgActive.toColor() : th.buttonBg.withAlpha(105),
			ubHov ? th.panelBorderStrong.toColor() : th.panelBorder.withAlpha(115), ubHov);
		drawText(g_view.fontTag, ubX + 2, centerTextY(g_view.fontTag, ubY, ubH),
			"MAP INFO", ubHov ? th.cornerTick.toColor() : th.textSecondary.toColor(), ubW - 4, TRUE);
		pushHit(ubX, ubY, ubW, ubH, HIT_UNPIN_INSPECT);
	}

	// Reserve a compact docked Hover-Detail Strip at the bottom (expands smoothly if actual hover content wraps to 2 lines).
	Int detailH = (std::max)(sc(34, 24), measureTextH(g_view.fontMicro) + sc(12, 8));
	RectI detailBox{ box.x + sc(10), box.y + box.h - detailH - sc(8), box.w - sc(20), detailH };
	std::string detailTitle;
	std::string detailBody = "Hover any defender, check square, or chip for details.";
	Color detailAccent = th.panelBorder.withAlpha(180);
	Bool detailActive = FALSE;

	auto setHoverDetail = [&](const std::string& head, const std::string& bodyTxt, Color col) {
		detailTitle = head;
		detailBody = bodyTxt;
		detailAccent = col;
		detailActive = TRUE;
	};

	RectI contentBox{
		box.x + sc(4),
		box.y + modeH + sc(6),
		box.w - sc(8),
		(std::max)(sc(60), detailBox.y - sc(8) - (box.y + modeH + sc(6)))
	};
	setClip(contentBox);

	Int effScroll = isHoverPreview ? 0 : ioScrollPx;
	Int sy = contentBox.y + sc(8) - effScroll;
	Int startSy = sy;
	Int sx = contentBox.x + sc(12);
	Int sw = contentBox.w - sc(24);

	auto drawSectionTitle = [&](const std::string& title, Color col) {
		drawText(g_view.fontMicro, sx, sy, title, col, sw);
		sy += measureTextH(g_view.fontMicro) + sc(6);
	};

	// Helper: quiet sleek status/advice chip (thin 1px border so the glyph & text lead the eye!)
	auto drawReqChip = [&](Int cx, Int cy, Int cw, Int ch, Bool ok, const std::string& label,
		const std::string& hoverTitle, const std::string& hoverDesc,
		HitAction clickAct = HIT_NONE, Int arg1 = 0, const std::string& s1 = "", const std::string& s2 = "", Int arg2 = 0)
	{
		Bool hov = contentBox.contains(mx, my) && isHovered(cx, cy, cw, ch, mx, my);
		Color c = ok ? th.stateGreenStrong.toColor() : th.stateRed.toColor();
		Color bg = hov ? th.tabBgActive.toColor() : (ok ? th.gatePassBg.withAlpha(84) : GameMakeColor(24, 18, 22, 92));
		Color brd = hov ? th.panelBorderStrong.toColor() : (ok ? th.stateGreenStrong.withAlpha(105) : th.panelBorder.withAlpha(105));
		drawInfoCard(cx, cy, cw, ch, bg, brd, hov);
		Int gr = sc(5, 4);
		drawStatusGlyph(cx + sc(15, 11), cy + ch / 2, gr, ok, c);
		drawText(g_view.fontSmallBold, cx + sc(28, 21), centerTextY(g_view.fontSmallBold, cy, ch),
			label, hov ? th.cornerTick.toColor() : th.textPrimary.toColor(), cw - sc(34, 24));
		if (hov)
			setHoverDetail(hoverTitle, hoverDesc, c);
		if (!isHoverPreview && clickAct != HIT_NONE && cy + ch > contentBox.y && cy < contentBox.y + contentBox.h)
			pushHit(cx, cy, cw, ch, clickAct, arg1, s1, s2, arg2);
	};

	// Resolve map context
	std::string mk = !target.strArg.empty() && snap.maps.find(target.strArg) != snap.maps.end() ? target.strArg : fallbackMapKey;
	auto mit = snap.maps.find(mk);
	const MapData* pMd = (mit != snap.maps.end()) ? &mit->second : nullptr;
	std::string rGen;
	const RouteData* rt = pMd ? activeRouteForMap(*pMd, &rGen) : nullptr;
	const CampData* inspectCampPtr = nullptr;
	if (target.kind == INSPECT_CAMP && pMd)
	{
		std::string ckWant = !target.strArg2.empty() ? target.strArg2 : target.strArg;
		for (size_t i = 0; i < pMd->camps.size(); ++i)
		{
			if (pMd->camps[i].clusterKey == ckWant) { inspectCampPtr = &pMd->camps[i]; break; }
		}
	}

	// ---- CASE 1: CAMP VISUAL DOSSIER (Huge cameos, tactile check squares, zero text walls!) ----
	if (target.kind == INSPECT_CAMP && pMd && inspectCampPtr)
	{
		const CampData* cp = inspectCampPtr;
		if (cp)
		{
			const CampData& c = *cp;
			const CampPairState* ps = activePairStateForCamp(c, pMd->mapKey);
			const std::vector<UnitCheckData>& activeUnits = (ps && !ps->units.empty()) ? ps->units : c.units;
			std::string reason;
			std::string st = effectiveCampState(c, &reason, pMd->mapKey);
			RGBA stCol = stateRgba(st);
			Int tot, sav, conf, rem, hnt;
			computeLiveCampCounts(c, tot, sav, conf, rem, hnt, pMd->mapKey);

			if (c.checkMode == "per_camp")
			{
				const Int cLocId = ps ? ps->clearApLocationId : c.clearApLocationId;
				const HintData& cHint = ps ? ps->clearHint : c.clearHint;
				if (!isClearedState(st) && !cHint.present && cLocId > 0)
				{
					outNextHintLocId = cLocId;
					outHintBtnLabel = "HINT CAMP";
				}
			}
			else
			{
				for (size_t ui = 0; ui < activeUnits.size(); ++ui)
				{
					if (!isUnitLocallyDone(activeUnits[ui]) && !activeUnits[ui].hint.present && activeUnits[ui].apLocationId > 0)
					{
						outNextHintLocId = activeUnits[ui].apLocationId;
						outHintBtnLabel = "HINT UNIT";
						break;
					}
				}
			}

			// 1) Big Header: r=20 live token + 26px Camp Name + big Status Pill
			Int tokR = sc(20, 14);
			Int tokCx = sx + tokR + sc(4);
			Int tokCy = sy + tokR + sc(4);
			Int frr = drawToken(tokCx, tokCy, tokR, c.tier, st, stCol, FALSE);
			if (!isClearedState(st))
			{
				char rb[8];
				std::snprintf(rb, sizeof(rb), "%d", rem);
				drawTokenGlyph(tokCx, tokCy, frr, rb, g_view.fontBodyBold,
					st == "red" ? stCol.toColor() : th.pinGlyph.toColor());
			}
			std::string stWord = (st == "green_strong" || st == "green") ? "IN LOGIC"
				: (st == "yellow") ? "HARD LOGIC"
				: (st == "red") ? "LOCKED"
				: isClearedState(st) ? "CLEARED" : "OFFLINE";
			Int stW = (std::max)(sc(96, 72), measureTextW(g_view.fontMicroBold, stWord) + sc(20));
			Int stH = (std::max)(sc(30, 22), measureTextH(g_view.fontMicroBold) + sc(10, 6));
			Int stX = sx + sw - stW;
			drawInfoCard(stX, sy + sc(5), stW, stH, isInLogicState(st) ? th.gatePassBg.withAlpha(95) : GameMakeColor(32, 26, 16, 100),
				stCol.withAlpha(140));
			drawText(g_view.fontMicroBold, stX + 2, centerTextY(g_view.fontMicroBold, sy + sc(5), stH), stWord, stCol.toColor(), stW - 4, TRUE);

			Int hx = sx + tokR * 2 + sc(18);
			Int hw = stX - hx - sc(10);
			drawText(g_view.fontHeading, hx, sy + sc(1), c.displayName, th.textPrimary.toColor(), hw);
			std::string subFull = campThreatSubtitle(c, sav, tot, FALSE);
			std::string subShow = (measureTextW(g_view.fontSmall, subFull) <= hw) ? subFull : campThreatSubtitle(c, sav, tot, TRUE);
			drawText(g_view.fontSmall, hx, sy + measureTextH(g_view.fontHeading) + sc(4, 2), subShow, th.textSecondary.toColor(), hw);
			sy += (std::max)(tokR * 2 + sc(18, 12), measureTextH(g_view.fontHeading) + measureTextH(g_view.fontSmall) + sc(18, 12));

			// Live mid-mission HP pill (F9 overlay only)
			if (isOverlay && pMd->mapKey == g_view.liveMissionMapKey && TheUnlockableCheckSpawner)
			{
				Int alive = 0, spTotal = 0, avgHpPct = 0;
				if (TheUnlockableCheckSpawner->getCampAliveStats(AsciiString(c.clusterKey.c_str()), &alive, &spTotal, &avgHpPct))
				{
					char liveBuf[80];
					std::snprintf(liveBuf, sizeof(liveBuf), "LIVE:  %d/%d ALIVE  (%d%% HP)", alive, spTotal, avgHpPct);
					drawText(g_view.fontSmallBold, sx, sy, liveBuf, th.stateClearedSaved.toColor(), sw);
					sy += measureTextH(g_view.fontSmallBold) + sc(8);
				}
			}

			// 2) Interactive Stage & Matchup Pills + Systematic Qualitative Advice Strip (no raw formulas!)
			if (!isClearedState(st) && rt)
			{
				Int gateIdx = (c.tier == "easy") ? 0 : (c.tier == "medium") ? 1 : 2;
				Bool gatePass = rt->entryAllowed && ((gateIdx == 0) ? rt->opening : (gateIdx == 1) ? rt->hold : rt->win);
				std::string gateLbl = (gateIdx == 0) ? "OPEN STAGE" : (gateIdx == 1) ? "HOLD STAGE" : "WIN STAGE";
				std::string gateDesc = !rt->entryAllowed ? prettyEntryBlocker(*pMd, rt)
					: gatePass ? (gateLbl + " readiness met as " + generalShortLabel(rGen) + ". Click for overview.")
					: (gateLbl + " readiness not met yet. Click for general tactical advice.");

				Int passDefs = 0, totalDefs = static_cast<Int>(c.defenders.size());
				for (size_t di = 0; di < c.defenders.size(); ++di)
					if (c.defenders[di].bestCounter.present && c.defenders[di].bestCounter.passes) passDefs++;
				Bool countersOk = (totalDefs > 0 && passDefs == totalDefs);
				char cntLbl[40];
				std::snprintf(cntLbl, sizeof(cntLbl), "MATCHUPS %d/%d", passDefs, totalDefs);
				std::string cntDesc = countersOk
					? "Your unlocked units have workable matchups against every defender type here."
					: "Some defenders here lack a comfortable counter — hover cards below for advice.";

				Int nPills = c.offIsland ? 3 : 2;
				Int pGap = sc(8);
				Int pW = (sw - pGap * (nPills - 1)) / nPills;
				Int pH = (std::max)(sc(38, 28), measureTextH(g_view.fontSmallBold) + sc(12, 8));

				drawReqChip(sx, sy, pW, pH, gatePass, gateLbl, gateLbl, gateDesc,
					HIT_INSPECT_TARGET, static_cast<Int>(INSPECT_GATE), pMd->mapKey, "", gateIdx);
				drawReqChip(sx + pW + pGap, sy, pW, pH, countersOk, cntLbl, "UNIT MATCHUPS", cntDesc);
				if (c.offIsland)
				{
					drawReqChip(sx + (pW + pGap) * 2, sy, pW, pH, rt->hasWaterCrossCamp, "WATER",
						"Off-Island Camp Crossing", rt->hasWaterCrossCamp
							? "Ready to assault off-island camps across the water channel."
							: "Off-island AP camps resist superweapons — needs air power or Sneak Attack to cross.",
						HIT_INSPECT_TARGET, static_cast<Int>(INSPECT_WATER_BARRIER), pMd->mapKey);
				}
				sy += pH + sc(10, 7);

				// 1-Line Systematic Qualitative Verdict Strip (quiet hairline card with slim accent)
				std::string verdictLine = campVerdictAdvice(*pMd, c, rt, st, gatePass, countersOk);
				Int vH = (std::max)(sc(34, 24), measureTextH(g_view.fontMicro) + sc(12, 6));
				Color vBg = isInLogicState(st) ? th.gatePassBg.withAlpha(78)
					: (st == "yellow" ? GameMakeColor(36, 30, 14, 96) : th.gateFailBg.withAlpha(82));
				drawInfoCard(sx, sy, sw, vH, vBg, th.panelBorder.withAlpha(85), FALSE, FALSE, stCol.withAlpha(210));
				drawText(g_view.fontMicro, sx + sc(12), centerTextY(g_view.fontMicro, sy, vH),
					verdictLine, th.textPrimary.toColor(), sw - sc(18));
				if (contentBox.contains(mx, my) && isHovered(sx, sy, sw, vH, mx, my))
				{
					setHoverDetail("Camp Advice",
						verdictLine + "  •  Click stage or hover defenders for ideas.", stCol.toColor());
				}
				sy += vH + sc(16, 10);
			}

			// 3) Quiet Sleek Defender Cards (cameos & matchup text lead the eye, not thick borders!)
			drawSectionTitle("DEFENDERS", th.panelBorderStrong.toColor());
			Int cameoSz = sc(56, 42);
			Bool multiGroup = (c.defenders.size() > 1);
			std::string hoveredDefTmpl;
			for (size_t di = 0; di < c.defenders.size(); ++di)
			{
				const DefenderRowData& dr = c.defenders[di];
				Int cardH = (std::max)(cameoSz + sc(12),
					measureTextH(g_view.fontBodyBold) + measureTextH(g_view.fontSmallBold) + sc(14, 10));
				Bool hov = contentBox.contains(mx, my) && isHovered(sx, sy, sw, cardH, mx, my);
				if (hov) hoveredDefTmpl = dr.tmpl;
				Bool passes = dr.bestCounter.present && dr.bestCounter.passes;
				Color cardBrd = hov ? th.panelBorderStrong.withAlpha(195) : th.panelBorder.withAlpha(95);
				Color grpAcc = multiGroup ? defenderGroupAccent(static_cast<Int>(di)) : 0;
				drawInfoCard(sx, sy, sw, cardH, hov ? th.tabBgActive.withAlpha(150) : th.buttonBg.withAlpha(108), cardBrd, hov, FALSE, grpAcc);

				Int iconX = sx + sc(multiGroup ? 10 : 7);
				Int iconY = sy + (cardH - cameoSz) / 2;
				const Image* cameo = getUnitCameo(dr.tmpl);
				if (cameo)
				{
					TheDisplay->drawImage(cameo, iconX, iconY, iconX + cameoSz, iconY + cameoSz, 0xFFFFFFFF, Display::DRAW_IMAGE_ALPHA);
					TheDisplay->drawOpenRect(iconX, iconY, cameoSz, cameoSz, 1.0f, th.panelBorder.withAlpha(155));
				}
				else
				{
					drawInfoCard(iconX, iconY, cameoSz, cameoSz, GameMakeColor(20, 28, 40, 210), th.panelBorder.withAlpha(135), FALSE, TRUE);
					std::string init = shortUnitCode(dr.displayName);
					drawCenteredGlyph(g_view.fontHeading, iconX + (cameoSz - 1) * 0.5f, iconY + (cameoSz - 1) * 0.5f,
						init, th.textSecondary.toColor(), TRUE);
				}
				char cntTag[12];
				std::snprintf(cntTag, sizeof(cntTag), "%dx", dr.count);
				Int ctW = measureTextW(g_view.fontMicro, cntTag) + sc(6, 4);
				Int ctH = measureTextH(g_view.fontMicro) + sc(2, 1);
				Int ctX = iconX + cameoSz - ctW - sc(1, 1);
				Int ctY = iconY + cameoSz - ctH - sc(1, 1);
				// Low-alpha scrim tightly hugging the count so the cameo art reads through clearly.
				TheDisplay->drawFillRect(ctX, ctY, ctW, ctH, GameMakeColor(4, 8, 16, 100));
				drawText(g_view.fontMicro, ctX + 1, centerTextY(g_view.fontMicro, ctY, ctH) + 1, cntTag, GameMakeColor(0, 0, 0, 210), ctW, TRUE);
				drawText(g_view.fontMicro, ctX, centerTextY(g_view.fontMicro, ctY, ctH), cntTag, th.cornerTick.toColor(), ctW, TRUE);

				// Right-side Quiet Matchup Tag (STRONG / EVEN / RISKY)
				std::string tierPill;
				Color tierCol = th.stateRed.toColor();
				Color tierBg = th.gateFailBg.withAlpha(88);
				if (dr.bestCounter.present && passes)
				{
					tierPill = (dr.bestCounter.code >= 2) ? "STRONG" : "EVEN";
					tierCol = (dr.bestCounter.code >= 2) ? th.stateGreenStrong.toColor() : th.stateGreen.toColor();
					tierBg = th.gatePassBg.withAlpha(88);
				}
				else if (dr.nearestUnlock.present)
				{
					tierPill = "UPGRADE";
					tierCol = th.whatIfBorder.toColor();
					tierBg = th.whatIfAddBg.withAlpha(88);
				}
				else
				{
					tierPill = "RISKY";
				}
				Int tpW = (std::max)(sc(78, 58), measureTextW(g_view.fontTag, tierPill) + sc(16));
				Int tpH = (std::max)(sc(28, 20), measureTextH(g_view.fontTag) + sc(8, 4));
				Int tpX = sx + sw - tpW - sc(10);
				Int tpY = sy + sc(6);
				drawInfoCard(tpX, tpY, tpW, tpH, tierBg, scaleAlpha(tierCol, 0.50f));
				drawText(g_view.fontTag, tpX + 1, centerTextY(g_view.fontTag, tpY, tpH), tierPill, tierCol, tpW - 2, TRUE);

				Int tx = iconX + cameoSz + sc(12);
				Int tw = tpX - tx - sc(8);
				std::string nameLine = dr.displayName;
				if (!dr.upgrades.empty())
					nameLine += "  [+" + shortUpgradeLabel(dr.upgrades[0]) + "]";
				drawText(g_view.fontBodyBold, tx, sy + sc(5), nameLine,
					hov ? th.cornerTick.toColor() : th.textPrimary.toColor(), tw);

				Int subY = sy + cardH - measureTextH(g_view.fontSmallBold) - sc(6);
				Int fullTw = sx + sw - tx - sc(10);
				if (dr.bestCounter.present)
				{
					drawCounterDiamonds(tx, subY + measureTextH(g_view.fontSmallBold) / 2, dr.bestCounter.code, dr.bestCounter.passes);
					Int dxOff = sc(32, 24);
					Color cc = passes ? (dr.bestCounter.code >= 2 ? th.stateGreenStrong.toColor() : th.stateGreen.toColor()) : th.stateRed.toColor();
					drawText(g_view.fontSmallBold, tx + dxOff, subY, dr.bestCounter.displayName, cc, fullTw - dxOff);

					if (hov)
					{
						std::string adv = passes
							? (dr.bestCounter.code >= 2
								? ("Strong matchup — " + dr.bestCounter.displayName + " handles " + dr.displayName + " comfortably.")
								: ("Workable trade — " + dr.bestCounter.displayName + " can fight " + dr.displayName + " with support."))
							: ("Tough fight — " + dr.bestCounter.displayName + " struggles here; look for stronger counters.");
						setHoverDetail(dr.displayName + " Matchup", adv, cc);
					}
				}
				else if (dr.nearestUnlock.present)
				{
					drawCounterDiamonds(tx, subY + measureTextH(g_view.fontSmallBold) / 2, 0, FALSE);
					Int dxOff = sc(32, 24);
					std::string prettyNeed = prettyItemLabel(dr.nearestUnlock.item, "", FALSE);
					drawText(g_view.fontSmallBold, tx + dxOff, subY, "Consider " + prettyNeed, th.whatIfBorder.toColor(), fullTw - dxOff);
					if (hov)
					{
						setHoverDetail("Counter Idea",
							"Unlocking " + prettyNeed + " opens a stronger answer here — click to test in What-If.", th.whatIfBorder.toColor());
					}
					if (!isHoverPreview && sy + cardH > contentBox.y && sy < contentBox.y + contentBox.h)
						pushHit(sx, sy, sw, cardH, HIT_WHATIF_PREVIEW_UNLOCK, 0, dr.nearestUnlock.item);
				}
				else
				{
					drawCounterDiamonds(tx, subY + measureTextH(g_view.fontSmallBold) / 2, 0, FALSE);
					Int dxOff = sc(32, 24);
					drawText(g_view.fontSmallBold, tx + dxOff, subY, "No Strong Answer Yet", th.stateRed.toColor(), fullTw - dxOff);
					if (hov)
					{
						setHoverDetail(dr.displayName,
							"None of your current units counter " + dr.displayName + " cleanly yet — look for broader combat unlocks.", th.stateRed.toColor());
					}
				}
				sy += cardH + sc(10, 6);
			}

			// 4) Defined Tactical Camp Formation Pad (clean spatial layout — zero raw engine coordinates/radii!)
			const HintData* firstCampHint = nullptr;
			const UnitCheckData* firstHinted = nullptr;
			if (c.checkMode == "per_camp")
			{
				const HintData& ch = ps ? ps->clearHint : c.clearHint;
				if (ch.present) firstCampHint = &ch;
			}
			else
			{
				for (size_t hi = 0; hi < activeUnits.size(); ++hi)
				{
					if (activeUnits[hi].hint.present) { firstHinted = &activeUnits[hi]; break; }
				}
			}
			const HintData* showCampHint = firstCampHint ? firstCampHint : (firstHinted ? &firstHinted->hint : nullptr);

			sy += sc(8, 4);
			char chHdr[96];
			if (c.checkMode == "per_camp")
				std::snprintf(chHdr, sizeof(chHdr), "CAMP FORMATION   %d / %d CHECK%s CLEARED",
					sav, tot, tot == 1 ? "" : "S");
			else
				std::snprintf(chHdr, sizeof(chHdr), "CAMP FORMATION   %d / %d CLEARED", sav, tot);
			drawSectionTitle(chHdr, th.textSecondary.toColor());

			const Int hintBannerH = showCampHint ? sc(38, 24) : 0;
			const Int hintReserve = showCampHint ? (hintBannerH + sc(8, 4)) : 0;
			Int availPadH = (contentBox.y + contentBox.h) - sy - sc(8, 4) - hintReserve;
			Int padH = (std::max)(sc(68, 48), (std::min)(sc(220, 128), availPadH));
			drawInfoCard(sx, sy, sw, padH, GameMakeColor(8, 12, 18, 128), th.panelBorder.withAlpha(110), FALSE, TRUE);
			Int fCx = sx + sw / 2;
			Int fCy = sy + padH / 2;
			Real fRx = (std::min)(static_cast<Real>(sw) * 0.25f, static_cast<Real>(sc(155, 110)));
			Real fRy = static_cast<Real>(padH) * 0.37f;
			drawPolyOutline(fCx, fCy, fRx * 1.24f, fRy * 1.26f, 36, 0.0f, 1.3f * strokeUnit(), th.panelBorder.withAlpha(105), TRUE);
			TheDisplay->drawLine(fCx - sc(8), fCy, fCx + sc(8), fCy, strokeUnit(), th.panelBorder.withAlpha(115));
			TheDisplay->drawLine(fCx, fCy - sc(8), fCx, fCy + sc(8), strokeUnit(), th.panelBorder.withAlpha(115));
			Int padLblY = sc(5, 3);
			drawText(g_view.fontMicro, sx + sc(12, 6), sy + padLblY, "FRONT", th.textMuted.withAlpha(185));
			drawText(g_view.fontMicro, sx + sc(12, 6), sy + padH - measureTextH(g_view.fontMicro) - padLblY, "REAR", th.textMuted.withAlpha(185));
			char unitCntLbl[32];
			std::snprintf(unitCntLbl, sizeof(unitCntLbl), "%d UNITS", static_cast<Int>(activeUnits.size()));
			drawText(g_view.fontMicro, sx + sw - measureTextW(g_view.fontMicro, unitCntLbl) - sc(12, 6), sy + padLblY, unitCntLbl, th.textMuted.withAlpha(185));
			drawText(g_view.fontMicro, sx + sw - measureTextW(g_view.fontMicro, "GUARD ZONE") - sc(12, 6), sy + padH - measureTextH(g_view.fontMicro) - padLblY, "GUARD ZONE", th.textMuted.withAlpha(185));

			Int sqSz = (std::min)(sc(38, 24), (std::max)(15, (padH - sc(18, 10)) / 2));
			const Bool perCampConf = (st == "cleared_confirmed");
			const Bool perCampDone = isClearedState(st);
			Int unitN = static_cast<Int>(activeUnits.size());
			for (Int ui = 0; ui < unitN; ++ui)
			{
				const UnitCheckData& u = activeUnits[static_cast<size_t>(ui)];
				Real fx = 0.0f, fy = 0.0f;
				const char* slotName = "Center";
				getCampFormationSlot(ui, unitN, fx, fy, slotName);
				Int sqX = fCx + static_cast<Int>(fx * fRx) - sqSz / 2;
				Int sqY = fCy + static_cast<Int>(fy * fRy) - sqSz / 2;

				// Find matching defender group index for visual color linkage
				Int grpIdx = 0;
				for (size_t di = 0; di < c.defenders.size(); ++di)
				{
					if (c.defenders[di].tmpl == u.tmpl) { grpIdx = static_cast<Int>(di); break; }
				}
				Bool defMatchHov = !hoveredDefTmpl.empty() && (u.tmpl == hoveredDefTmpl);
				Bool uConf = (c.checkMode == "per_camp") ? (ui < (unitN * (std::min)((std::max)(1, tot), conf)) / (std::max)(1, tot) || perCampConf) : isUnitConfirmed(u);
				Bool uDone = (c.checkMode == "per_camp") ? (ui < (unitN * (std::min)((std::max)(1, tot), sav)) / (std::max)(1, tot) || perCampDone) : isUnitLocallyDone(u);
				Bool uHinted = (c.checkMode == "per_camp") ? (firstCampHint != nullptr) : u.hint.present;
				Int uHintFlags = (c.checkMode == "per_camp" && firstCampHint) ? firstCampHint->flags : u.hint.flags;
				Bool sqHov = contentBox.contains(mx, my) && isHovered(sqX, sqY, sqSz, sqSz, mx, my);
				Color fill = uConf ? th.stateClearedConfirmed.toColor()
					: uDone ? th.stateClearedSaved.toColor()
					: uHinted ? hintRgba(uHintFlags).toColor()
					: (st == "red" ? th.pinLockedFace.toColor() : stCol.toColor());
				Color brd = (sqHov || defMatchHov) ? GameMakeColor(255, 255, 255, 255)
					: (st == "red" && !uDone && !uHinted ? stCol.toColor() : GameMakeColor(20, 26, 36, 230));
				TheDisplay->drawOpenRect(sqX - 1, sqY - 1, sqSz + 2, sqSz + 2, 1.0f, GameMakeColor(0, 0, 0, 205));
				drawGradRectV(sqX, sqY, sqSz, sqSz, shadeColor(fill, 24, 24, 24), shadeColor(fill, -26, -26, -26), 5);
				TheDisplay->drawFillRect(sqX + 1, sqY + 1, sqSz - 2, 2, GameMakeColor(255, 255, 255, 78));
				TheDisplay->drawFillRect(sqX + 1, sqY + sqSz - 2, sqSz - 2, 1, GameMakeColor(0, 0, 0, 145));
				// Multi-defender camp group color bar on top of square
				if (multiGroup && !uDone)
					TheDisplay->drawFillRect(sqX + 2, sqY + 2, sqSz - 4, sc(4, 3), defenderGroupAccent(grpIdx));
				TheDisplay->drawOpenRect(sqX, sqY, sqSz, sqSz, ((sqHov || defMatchHov) ? 2.0f : 1.0f) * strokeUnit(), brd);

				if (uDone)
					drawStatusGlyph(sqX + sqSz / 2, sqY + sqSz / 2, sc(7, 5), TRUE, GameMakeColor(255, 255, 255, 245));
				else if (uHinted)
				{
					const Int topBar = multiGroup ? (sc(4, 3) + 2) : 0;
					drawCenteredGlyph(g_view.fontBodyBold,
						sqX + (sqSz - 1) * 0.5f,
						sqY + topBar + (sqSz - topBar - 1) * 0.5f,
						"!", th.pinGlyph.toColor(), FALSE);
				}
				else
				{
					std::string uCode = shortUnitCode(u.displayName);
					Color codeCol = (st == "red") ? stCol.toColor() : th.pinGlyph.toColor();
					const Int topBar = multiGroup ? (sc(4, 3) + 2) : 0;
					drawCenteredGlyph(g_view.fontMicroBold,
						sqX + (sqSz - 1) * 0.5f,
						sqY + topBar + (sqSz - topBar - 1) * 0.5f,
						uCode, codeCol, FALSE);
				}

				if (sqHov)
				{
					std::string stTxt = uConf ? "Synced" : uDone ? "Saved Locally" : "Unchecked";
					std::string hdr = u.displayName + "  #" + std::to_string(ui + 1) + "  (" + slotName + ")";
					if (c.checkMode == "per_camp" && firstCampHint)
						setHoverDetail(hdr, "CAMP HINT: " + prettyItemLabel(firstCampHint->itemName, "", FALSE) + "  ->  " + firstCampHint->receivingPlayer, hintRgba(firstCampHint->flags).toColor());
					else if (u.hint.present)
						setHoverDetail(hdr, "HINT: " + prettyItemLabel(u.hint.itemName, "", FALSE) + "  ->  " + u.hint.receivingPlayer, hintRgba(u.hint.flags).toColor());
					else if (c.checkMode == "per_camp")
						setHoverDetail(hdr, "Per-Camp Clear Check  •  " + stTxt + "  •  Unit " + std::to_string(ui + 1) + " of " + std::to_string(unitN),
							uDone ? th.stateClearedSaved.toColor() : stCol.toColor());
					else
						setHoverDetail(hdr, stTxt + "  •  " + stWord + "  •  Unit " + std::to_string(ui + 1) + " of " + std::to_string(unitN),
							uDone ? th.stateClearedSaved.toColor() : stCol.toColor());
				}
			}
			sy += padH + sc(6, 4);

			// If any check in this camp is hinted, surface ONE crisp AP Hint bar right here!
			if (showCampHint)
			{
				RGBA hc = hintRgba(showCampHint->flags);
				Int hbH = hintBannerH;
				GameFont* hbFont = (hbH < 28) ? g_view.fontMicroBold : g_view.fontSmallBold;
				drawBevelBox(sx, sy, sw, hbH, GameMakeColor(30, 24, 48, 158), hc.toColor(), FALSE, FALSE, hc.toColor());
				drawText(hbFont, sx + sc(12, 8), centerTextY(hbFont, sy, hbH),
					"! " + showCampHint->itemName + "  ->  " + showCampHint->receivingPlayer,
					hc.toColor(), sw - sc(18, 12));
				sy += hbH + sc(8, 4);
			}

			// Optional single "+ TRY" What-If chip when locked & a single item helps
			if (!isClearedState(st) && !isInLogicState(st) && !isHoverPreview)
			{
				std::string simItem;
				for (size_t di = 0; di < c.defenders.size(); ++di)
				{
					if (!c.defenders[di].bestCounter.passes && c.defenders[di].nearestUnlock.present && !c.defenders[di].nearestUnlock.item.empty())
					{
						simItem = c.defenders[di].nearestUnlock.item;
						break;
					}
				}
				if (!simItem.empty())
				{
					Int bH = sc(40, 30);
					drawPillButton(sx, sy, sw, bH, "+ SIMULATE: " + simItem, g_view.fontSmallBold,
						th.whatIfAddBg.toColor(), GameMakeColor(112, 82, 24, 255),
						th.whatIfBorder.toColor(), th.whatIfBorder.toColor(), mx, my, HIT_WHATIF_PREVIEW_UNLOCK, 0, simItem);
					sy += bH + sc(8);
				}
			}
		}
	}
	// ---- CASE 2: STAGE OVERVIEW (OPEN / HOLD / WIN — Explicit Unlocks + Qualitative Advice!) ----
	else if (target.kind == INSPECT_GATE && pMd && rt)
	{
		Int gi = target.intArg;
		const char* gTitles[3] = { "OPENING STAGE", "HOLDING STAGE", "VICTORY STAGE" };
		const char* gSummaries[3] = {
			"Early-game skirmishes and outer Easy camps.",
			"Mid-game pressure, holding your base, and Medium camps.",
			"Breaking into fortified enemy territory, Hard camps, and Enemy HQ."
		};
		Bool pass = (gi == 0) ? (rt->entryAllowed && rt->opening) : (gi == 1) ? (rt->entryAllowed && rt->hold) : (rt->entryAllowed && rt->win);

		// Header + Quiet Status Pill
		std::string stW = pass ? "READY" : "NOT READY";
		Int stWpx = (std::max)(sc(96, 72), measureTextW(g_view.fontMicroBold, stW) + sc(20));
		Int stH = (std::max)(sc(30, 22), measureTextH(g_view.fontMicroBold) + sc(10, 6));
		drawInfoCard(sx + sw - stWpx, sy + sc(2), stWpx, stH, pass ? th.gatePassBg.withAlpha(95) : th.gateFailBg.withAlpha(95),
			pass ? th.stateGreenStrong.withAlpha(135) : th.stateRed.withAlpha(135));
		drawText(g_view.fontMicroBold, sx + sw - stWpx + 2, centerTextY(g_view.fontMicroBold, sy + sc(2), stH),
			stW, pass ? th.stateGreenStrong.toColor() : th.stateRed.toColor(), stWpx - 4, TRUE);
		drawText(g_view.fontHeading, sx, sy, gTitles[gi], th.textPrimary.toColor(), sw - stWpx - sc(10));
		sy += measureTextH(g_view.fontHeading) + sc(6);
		sy += drawWrappedText(g_view.fontSmall, sx, sy, gSummaries[gi], th.textSecondary.toColor(), sw, sc(2)) + sc(14);

		// Systematic Explicit Unlocks + Qualitative Advice Chips (sleek 36px hairline cards)
		drawSectionTitle("ACCESS & TACTICAL ADVICE  (HOVER FOR IDEAS)", th.panelBorderStrong.toColor());
		std::vector<TacticalAdviceChip> chips = collectStageAdvice(*pMd, *rt, gi, snap.effectiveCash, rGen);
		Int cGap = sc(8);
		Int cW = (sw - cGap) / 2;
		Int cH = sc(38, 30);
		for (size_t i = 0; i < chips.size(); ++i)
		{
			Int col = static_cast<Int>(i % 2);
			Int row = static_cast<Int>(i / 2);
			Int cx = sx + col * (cW + cGap);
			Int cy = sy + row * (cH + cGap);
			drawReqChip(cx, cy, cW, cH, chips[i].ok, chips[i].label, chips[i].title, chips[i].advice);
		}
		Int nRows = (static_cast<Int>(chips.size()) + 1) / 2;
		sy += nRows * (cH + cGap) + sc(14);

		// Clickable Camp Token Chips in this stage tier
		std::string tierKey = (gi == 0) ? "easy" : (gi == 1) ? "medium" : "hard";
		drawSectionTitle("CAMPS IN THIS TIER", th.textSecondary.toColor());
		Int cx = sx;
		Int chipH = sc(36, 26);
		for (size_t ci = 0; ci < pMd->camps.size(); ++ci)
		{
			const CampData& c = pMd->camps[ci];
			if (c.tier != tierKey) continue;
			std::string cst = effectiveCampState(c);
			Int cw = (std::min)(sw, measureTextW(g_view.fontSmallBold, c.displayName) + sc(48));
			if (cx + cw > sx + sw && cx > sx) { cx = sx; sy += chipH + sc(6); }
			Bool hov = contentBox.contains(mx, my) && isHovered(cx, sy, cw, chipH, mx, my);
			drawInfoCard(cx, sy, cw, chipH, hov ? th.tabBgActive.toColor() : th.buttonBg.withAlpha(110),
				hov ? th.panelBorderStrong.toColor() : th.panelBorder.withAlpha(105), hov);
			drawToken(cx + sc(18), sy + chipH / 2, sc(8, 5), c.tier, cst, stateRgba(cst), FALSE);
			drawText(g_view.fontSmallBold, cx + sc(34), sy + (chipH - measureTextH(g_view.fontSmallBold)) / 2,
				c.displayName, hov ? th.cornerTick.toColor() : th.textPrimary.toColor(), cw - sc(40));
			if (hov) setHoverDetail(c.displayName, "Click to pin camp details on map.", stateRgba(cst).toColor());
			if (!isHoverPreview && sy + chipH > contentBox.y && sy < contentBox.y + contentBox.h)
				pushHit(cx, sy, cw, chipH, HIT_INSPECT_TARGET, static_cast<Int>(INSPECT_CAMP), pMd->mapKey, c.clusterKey);
			cx += cw + sc(8);
		}
		sy += chipH + sc(8);
	}
	// ---- CASE 3: ENEMY HQ / VICTORY ----
	else if (target.kind == INSPECT_ENEMY_HQ && pMd)
	{
		Bool vConf = FALSE;
		Bool vDone = isVictoryLocallyDone(*pMd, &vConf);
		RGBA vCol = victoryRgba(*pMd, rt);
		if (pMd->mapKey != "boss" && !vDone && !pMd->victoryHint.present && pMd->victoryLocationId > 0)
		{
			outNextHintLocId = pMd->victoryLocationId;
			outHintBtnLabel = "HINT VICTORY";
		}

		drawHQMarker(sx + sc(22), sy + sc(22), sc(18, 13), vCol.toColor());
		drawText(g_view.fontHeading, sx + sc(52), sy + sc(2), "Enemy HQ", th.textPrimary.toColor(), sw - sc(56));
		drawText(g_view.fontSmall, sx + sc(52), sy + measureTextH(g_view.fontHeading) + sc(2),
			pMd->mapKey == "boss" ? "Final Campaign Goal" : "Mission Victory  +  Medal", vCol.toColor(), sw - sc(56));
		sy += sc(54);

		if (pMd->victoryHint.present)
		{
			RGBA hc = hintRgba(pMd->victoryHint.flags);
			Int hbH = sc(40, 30);
			drawBevelBox(sx, sy, sw, hbH, GameMakeColor(30, 24, 48, 158), hc.toColor(), FALSE, FALSE, hc.toColor());
			drawText(g_view.fontSmallBold, sx + sc(14), sy + (hbH - measureTextH(g_view.fontSmallBold)) / 2,
				"! " + prettyItemLabel(pMd->victoryHint.itemName, "", FALSE) + " -> " + pMd->victoryHint.receivingPlayer, hc.toColor(), sw - sc(22));
			sy += hbH + sc(12);
		}

		if (pMd->mapKey != "boss" && !pMd->perGeneralVictories.empty())
		{
			drawSectionTitle("PER-GENERAL VICTORY CHECKS", th.textSecondary.toColor());
			Int rh = sc(38, 28);
			for (size_t vi = 0; vi < pMd->perGeneralVictories.size(); ++vi)
			{
				const PerGeneralVictoryData& pv = pMd->perGeneralVictories[vi];
				if (!g_view.selectedGeneral.empty() && pv.generalKey != g_view.selectedGeneral)
					continue;
				Bool pvConf = FALSE;
				const Bool pvDone = isPerGeneralVictoryLocallyDone(pv, &pvConf);
				const std::string pvSt = effectivePerGeneralVictoryState(pv, *pMd);
				const RGBA pvCol = stateRgba(pvSt);
				if (outNextHintLocId == 0 && !pvDone && !pv.hint.present && pv.apLocationId > 0)
				{
					outNextHintLocId = pv.apLocationId;
					outHintBtnLabel = "HINT GEN WIN";
				}
				Bool hov = contentBox.contains(mx, my) && isHovered(sx, sy, sw, rh, mx, my);
				drawInfoCard(sx, sy, sw, rh, hov ? th.tabBgActive.toColor() : th.buttonBg.withAlpha(108),
					hov ? th.panelBorderStrong.toColor() : th.panelBorder.withAlpha(105), hov);
				drawHQMarker(sx + sc(20), sy + rh / 2, sc(9, 6), pvCol.toColor());
				const std::string pvLbl = "Victory (" + generalShortLabel(pv.generalKey) + ")";
				drawText(g_view.fontSmallBold, sx + sc(40), centerTextY(g_view.fontSmallBold, sy, rh),
					pvLbl, hov ? th.cornerTick.toColor() : th.textPrimary.toColor(), sw - sc(136));
				const std::string pvTag = pvConf ? "SYNCED" : pvDone ? "DONE"
					: isInLogicState(pvSt) ? "IN LOGIC" : (pvSt == "yellow" ? "HARD" : "LOCKED");
				drawText(g_view.fontMicroBold, sx + sw - sc(88), centerTextY(g_view.fontMicroBold, sy, rh),
					pvTag, pvCol.toColor(), sc(80), TRUE);
				if (hov)
				{
					if (pv.hint.present)
						setHoverDetail(pvLbl, "HINT: " + prettyItemLabel(pv.hint.itemName, "", FALSE) + " -> " + pv.hint.receivingPlayer, hintRgba(pv.hint.flags).toColor());
					else
						setHoverDetail(pvLbl, pv.reason.empty() ? ("Defeat " + pMd->label + " as " + generalShortLabel(pv.generalKey) + ".") : pv.reason, pvCol.toColor());
				}
				sy += rh + sc(6);
			}
			sy += sc(6);
		}

		if (rt)
		{
			drawSectionTitle("VICTORY READINESS  (HOVER FOR IDEAS)", th.panelBorderStrong.toColor());
			std::vector<TacticalAdviceChip> chips = collectStageAdvice(*pMd, *rt, 2, snap.effectiveCash, rGen);
			Int cGap = sc(8);
			Int cW = (sw - cGap) / 2;
			Int cH = sc(44, 34);
			for (size_t i = 0; i < chips.size(); ++i)
			{
				Int col = static_cast<Int>(i % 2);
				Int row = static_cast<Int>(i / 2);
				drawReqChip(sx + col * (cW + cGap), sy + row * (cH + cGap), cW, cH,
					chips[i].ok, chips[i].label, chips[i].title, chips[i].advice);
			}
			sy += ((static_cast<Int>(chips.size()) + 1) / 2) * (cH + cGap) + sc(10);
		}
	}
	// ---- CASE 4: PLAYER START [P] ----
	else if (target.kind == INSPECT_PLAYER_START && pMd)
	{
		drawPlayerMarker(sx + sc(22), sy + sc(20), sc(38, 26), sc(38, 26), g_view.fontBodyBold);
		drawText(g_view.fontHeading, sx + sc(54), sy + sc(1), "Player Base", th.textPrimary.toColor(), sw - sc(58));
		drawText(g_view.fontSmall, sx + sc(54), sy + measureTextH(g_view.fontHeading) + sc(2),
			"Playing as " + generalShortLabel(rGen), th.playerMarker.toColor(), sw - sc(58));
		sy += sc(54);

		if (rt)
		{
			std::vector<TacticalAdviceChip> chips = collectStageAdvice(*pMd, *rt, 0, snap.effectiveCash, rGen);
			Int cGap = sc(8);
			Int cW = (sw - cGap) / 2;
			Int cH = sc(44, 34);
			for (size_t i = 0; i < chips.size() && i < 2; ++i)
				drawReqChip(sx + static_cast<Int>(i) * (cW + cGap), sy, cW, cH,
					chips[i].ok, chips[i].label, chips[i].title, chips[i].advice);
			sy += cH + sc(12);
		}
		sy += drawWrappedText(g_view.fontSmall, sx, sy, mapSpecialNote(pMd->mapKey, pMd->bridgeCount), th.textSecondary.toColor(), sw, sc(4)) + sc(10);
	}
	// ---- CASE 5: WATER CROSSING (LOGIC BOUNDARY) ----
	else if (target.kind == INSPECT_WATER_BARRIER && pMd)
	{
		Bool passWin = rt && rt->hasWaterCross;
		Bool passCamp = rt && rt->hasWaterCrossCamp;
		Color wCol = passCamp ? th.stateGreenStrong.toColor()
			: (passWin ? th.stateYellow.toColor() : th.waterLine.toColor());
		std::string stW = passCamp ? "READY" : (passWin ? "BASE ONLY" : "NEEDED");
		Int stWpx = sc(108, 78);
		Int stH = sc(32, 24);
		Color badgeBg = passCamp ? th.gatePassBg.toColor()
			: (passWin ? GameMakeColor(44, 34, 14, 210) : th.gateFailBg.toColor());
		drawBevelBox(sx + sw - stWpx, sy, stWpx, stH, badgeBg, wCol);
		drawText(g_view.fontSmallBold, sx + sw - stWpx + 2, sy + (stH - measureTextH(g_view.fontSmallBold)) / 2, stW, wCol, stWpx - 4, TRUE);
		drawText(g_view.fontHeading, sx, sy, "Water Crossing", wCol, sw - stWpx - sc(10));
		sy += measureTextH(g_view.fontHeading) + sc(4);
		drawText(g_view.fontMicroBold, sx, sy, "ARCHIPELAGO LOGIC BOUNDARY", th.textSecondary.toColor(), sw);
		sy += measureTextH(g_view.fontMicroBold) + sc(14);

		Int cGap = sc(8);
		Int cW = (sw - cGap) / 2;
		Int cH = sc(44, 34);
		drawReqChip(sx, sy, cW, cH, passCamp,
			passCamp ? "Camps Ready" : "Camps Locked",
			"Off-Island AP Camps",
			passCamp ? ("Direct crossing ready as " + generalShortLabel(rGen) + " to clear northern camps.")
				     : "Off-island AP camps resist superweapons — bring aircraft or GLA Sneak Attack.");
		drawReqChip(sx + cW + cGap, sy, cW, cH, passWin,
			passWin ? "Base Ready" : "Base Locked",
			"Enemy Main Base (Win)",
			passWin ? ("Can reach or strike the northern enemy base as " + generalShortLabel(rGen) + ".")
				    : "Needs aircraft, Sneak Attack, or a superweapon to strike across water.");
		sy += cH + sc(16);

		drawSectionTitle("TACTICAL ADVICE", th.panelBorderStrong.toColor());
		sy += drawWrappedText(g_view.fontSmall, sx, sy,
			"This island map separates the enemy main base and northern camps behind an ocean channel. Ground armies alone cannot cross into logic.",
			th.textPrimary.toColor(), sw, sc(4)) + sc(12);
		sy += drawWrappedText(g_view.fontSmall, sx, sy,
			"Superweapons can help destroy the enemy base for mission victory, while northern AP camps require direct assault tools (air power or GLA Sneak Attack).",
			th.textSecondary.toColor(), sw, sc(4)) + sc(8);
	}
	// ---- CASE 6: MEDAL SOCKET ----
	else if (target.kind == INSPECT_MEDAL && pMd)
	{
		Bool owned = hasMedalOwned(pMd->mapKey);
		RGBA fCol = factionRgbaForKey(pMd->mapKey);
		drawMedalSocket(sx + sc(20), sy + sc(20), sc(17, 12), owned, fCol, FALSE, FALSE);
		drawText(g_view.fontHeading, sx + sc(48), sy + sc(2), pMd->label, th.textPrimary.toColor(), sw - sc(52));
		drawText(g_view.fontSmallBold, sx + sc(48), sy + measureTextH(g_view.fontHeading) + sc(2),
			owned ? "MEDAL EARNED" : "CHALLENGE MEDAL", owned ? th.stateGreenStrong.toColor() : fCol.toColor(), sw - sc(52));
		sy += sc(54);

		Bool winReady = rt && rt->entryAllowed && rt->win;
		Int cH = sc(44, 34);
		char medalDesc[80];
		std::snprintf(medalDesc, sizeof(medalDesc), "Counts toward the %d-medal China Boss gate.", snap.medalsRequired);
		drawReqChip(sx, sy, sw, cH, owned || winReady,
			owned ? "Medal Collected" : (winReady ? "Win Gate Ready" : "Win Gate Missing"),
			"Medal Unlock", owned ? medalDesc : "Beat this Challenge map to earn its medal.");
		sy += cH + sc(12);
		if (rt && !rt->missingWin.empty() && !owned)
		{
			drawSectionTitle("MISSING FOR WIN", th.stateYellow.toColor());
			Int cGap = sc(8);
			Int cW = (sw - cGap) / 2;
			for (size_t i = 0; i < rt->missingWin.size(); ++i)
			{
				Int cx = sx + static_cast<Int>(i % 2) * (cW + cGap);
				Int cy = sy + static_cast<Int>(i / 2) * (cH + cGap);
				drawReqChip(cx, cy, cW, cH, FALSE, shortCapLabel(rt->missingWin[i]),
					rt->missingWin[i], describeCapabilityToken(rt->missingWin[i]));
			}
			sy += ((static_cast<Int>(rt->missingWin.size()) + 1) / 2) * (cH + cGap) + sc(8);
		}
	}
	// ---- CASE 7: BOSS GATE HEX ----
	else if (target.kind == INSPECT_BOSS_GATE)
	{
		Int ownedN = static_cast<Int>(snap.medalsOwned.size());
		Bool ready = ownedN >= snap.medalsRequired;
		drawBossGateHex(sx + sc(24), sy + sc(24), sc(20, 14), ownedN, snap.medalsRequired, FALSE, FALSE);
		drawText(g_view.fontHeading, sx + sc(56), sy + sc(2), "China Boss Gate", ready ? th.bossUnlockedGlow.toColor() : th.factionBoss.toColor(), sw - sc(60));
		char reqBossBuf[64];
		std::snprintf(reqBossBuf, sizeof(reqBossBuf), "General Leang  •  %d Medal%s Required",
			snap.medalsRequired, snap.medalsRequired == 1 ? "" : "s");
		drawText(g_view.fontSmall, sx + sc(56), sy + measureTextH(g_view.fontHeading) + sc(2),
			ready ? "Entry Unlocked  •  All-In-One Coalition Finale" : reqBossBuf, th.textSecondary.toColor(), sw - sc(60));
		sy += sc(62, 46);

		drawSectionTitle("REQUIRED VICTORY MEDALS", th.textSecondary.toColor());
		Int cGap = sc(8, 5);
		Int cW = (sw - cGap) / 2;
		Int cH = sc(38, 28);
		for (Int i = 0; i < 7; ++i)
		{
			Bool hasM = hasMedalOwned(kMapOrder[i]);
			Int cx = sx + (i % 2) * (cW + cGap);
			Int cy = sy + (i / 2) * (cH + cGap);
			drawReqChip(cx, cy, cW, cH, hasM, kMapShortCodes[i], kMapDefaultLabels[i],
				hasM ? "Medal earned!" : "Defeat this General to earn medal.");
		}
		sy += 4 * (cH + cGap) + sc(10, 6);

		auto bIt = snap.maps.find("boss");
		if (bIt != snap.maps.end())
		{
			const MapData& bMd = bIt->second;
			const auto& cr = bMd.coalitionRoute;

			// Active Coalition Roster badge strip (every unlocked general joins you in GC_ChinaBoss)
			drawSectionTitle("COALITION ROSTER (ALL-IN-ONE)", th.factionBoss.toColor());
			Int bx = sx;
			Int badgeH = sc(24, 18);
			for (Int gi = 0; gi < 9; ++gi)
			{
				const Bool isUnl = TheArchipelagoState && TheArchipelagoState->isGeneralUnlocked(gi);
				if (!isUnl) continue;
				std::string blbl = kGeneralShort[gi];
				Int bw = (std::max)(sc(56, 40), measureTextW(g_view.fontMicroBold, blbl) + sc(14, 10));
				if (bx + bw > sx + sw) { bx = sx; sy += badgeH + sc(4, 3); }
				Color fc = (gi < 3) ? th.factionUSA.toColor() : (gi < 6) ? th.factionChina.toColor() : th.factionGLA.toColor();
				drawBevelBox(bx, sy, bw, badgeH, th.bossPanelTint.toColor(), fc, FALSE, FALSE, fc);
				drawTextEx(g_view.fontMicroBold, bx, centerTextY(g_view.fontMicroBold, sy, badgeH), blbl, th.textPrimary.toColor(), bw, TRUE, FALSE);
				bx += bw + sc(6, 4);
			}
			sy += badgeH + sc(10, 6);

			// Spoiler-free Coalition Readiness chips with general-attribution hover tooltips
			drawSectionTitle("FINAL GOAL & COMBAT READINESS", th.panelBorderStrong.toColor());
			if (cr.present)
			{
				auto attrOf = [&](const char* key) -> std::string {
					auto it = cr.attribution.find(key);
					return (it != cr.attribution.end()) ? joinAttributionNames(it->second) : "None unlocked yet";
				};
				auto hasCap = [&](const char* key) -> Bool {
					auto it = cr.attribution.find(key);
					return it != cr.attribution.end() && !it->second.empty();
				};
				struct CoalChip { Bool ok; std::string label; const char* title; std::string tip; };
				char bankBuf[48];
				std::snprintf(bankBuf, sizeof(bankBuf), "$%d Bank", cr.cash + cr.winEconomyCredit);
				char pilBuf[48];
				std::snprintf(pilBuf, sizeof(pilBuf), "2 Siege Pillars (%d/2)", (Int)cr.pillars.size());
				std::string pilTip = "Covered pillars: ";
				if (cr.pillars.empty()) pilTip += "None yet";
				else
				{
					for (size_t pi = 0; pi < cr.pillars.size(); ++pi)
					{
						if (pi > 0) pilTip += " • ";
						auto pat = cr.pillarAttribution.find(cr.pillars[pi]);
						pilTip += cr.pillars[pi] + " (" + (pat != cr.pillarAttribution.end() ? joinAttributionNames(pat->second) : "?") + ")";
					}
				}
				std::vector<CoalChip> cChips = {
					{ cr.cash + cr.winEconomyCredit >= cr.cashWin, bankBuf, "Opening / Win Cash Bank",
					  "Effective cash + max economy credit across unlocked generals." },
					{ hasCap("heavyAA"), "Heavy AA", "Heavy Air Defense", "Covered by: " + attrOf("heavyAA") },
					{ hasCap("antiHeavyArmor"), "Anti-Heavy Armor", "Anti-Heavy Armor", "Covered by: " + attrOf("antiHeavyArmor") },
					{ hasCap("antiInfLight"), "Anti-Infantry", "Anti-Infantry / Light", "Covered by: " + attrOf("antiInfLight") },
					{ hasCap("antiArty"), "Anti-Arty", "Anti-Artillery", "Covered by: " + attrOf("antiArty") },
					{ hasCap("baseDefenses"), "Base Defenses", "Base Defenses", "Covered by: " + attrOf("baseDefenses") },
					{ hasCap("mobileDetect"), "Mobile Detect", "Mobile Detection", "Covered by: " + attrOf("mobileDetect") },
					{ hasCap("secondaryIncome"), "Sec. Economy", "Sustained Secondary Economy", "Covered by: " + attrOf("secondaryIncome") },
					{ hasCap("techTier"), "Tech Tier", "Tier-3 Tech Building", "Covered by: " + attrOf("techTier") },
					{ cr.pillars.size() >= 2, pilBuf, "2 Base-Breaker Siege Pillars", pilTip },
				};
				for (size_t i = 0; i < cChips.size(); ++i)
				{
					Int cx = sx + static_cast<Int>(i % 2) * (cW + cGap);
					Int cy = sy + static_cast<Int>(i / 2) * (cH + cGap);
					drawReqChip(cx, cy, cW, cH, cChips[i].ok, cChips[i].label, cChips[i].title, cChips[i].tip);
				}
				sy += ((static_cast<Int>(cChips.size()) + 1) / 2) * (cH + cGap) + sc(8, 4);
			}
			else
			{
				std::string bossGen;
				const RouteData* bossRt = activeRouteForMap(bMd, &bossGen);
				if (bossRt)
				{
					std::vector<TacticalAdviceChip> bChips = collectStageAdvice(bMd, *bossRt, 2, snap.effectiveCash, bossGen);
					for (size_t i = 0; i < bChips.size(); ++i)
					{
						Int cx = sx + static_cast<Int>(i % 2) * (cW + cGap);
						Int cy = sy + static_cast<Int>(i / 2) * (cH + cGap);
						drawReqChip(cx, cy, cW, cH, bChips[i].ok, bChips[i].label, bChips[i].title, bChips[i].advice);
					}
					sy += ((static_cast<Int>(bChips.size()) + 1) / 2) * (cH + cGap) + sc(8, 4);
				}
			}
		}
	}
	// ---- CASE 8: SUPPLY DOCK / OIL DERRICK / BRIDGE ----
	else if ((target.kind == INSPECT_SUPPLY_DOCK || target.kind == INSPECT_OIL_DERRICK || target.kind == INSPECT_BRIDGE) && pMd)
	{
		auto git = g_view.geomExtras.find(pMd->mapKey);
		Real wx = 0.0f, wy = 0.0f;
		std::string title = "Map Node";
		if (git != g_view.geomExtras.end())
		{
			if (target.kind == INSPECT_SUPPLY_DOCK && target.intArg >= 0 && target.intArg < static_cast<Int>(git->second.supplyDocks.size()))
			{
				wx = git->second.supplyDocks[target.intArg].x; wy = git->second.supplyDocks[target.intArg].y;
				title = "Supply Dock";
				drawEconSupplyIcon(sx + sc(16), sy + sc(16), sc(9, 6), TRUE, FALSE);
			}
			else if (target.kind == INSPECT_OIL_DERRICK && target.intArg >= 0 && target.intArg < static_cast<Int>(git->second.oilDerricks.size()))
			{
				wx = git->second.oilDerricks[target.intArg].x; wy = git->second.oilDerricks[target.intArg].y;
				title = "Oil Derrick";
				drawEconOilIcon(sx + sc(16), sy + sc(16), sc(9, 6), TRUE, FALSE);
			}
			else if (target.kind == INSPECT_BRIDGE && target.intArg >= 0 && target.intArg < static_cast<Int>(git->second.bridges.size()))
			{
				const BridgeSpan& b = git->second.bridges[target.intArg];
				wx = (b.x0 + b.x1) * 0.5f; wy = (b.y0 + b.y1) * 0.5f;
				title = "Bridge";
			}
		}
		drawText(g_view.fontHeading, sx + sc(38), sy, title, th.textPrimary.toColor(), sw - sc(42));
		sy += sc(44);
		char loc[80];
		std::snprintf(loc, sizeof(loc), "Coords (%.0f, %.0f)", wx, wy);
		drawText(g_view.fontSmall, sx, sy, loc, th.textSecondary.toColor(), sw);
		sy += measureTextH(g_view.fontSmall) + sc(12);
		for (size_t ci = 0; ci < pMd->camps.size(); ++ci)
		{
			const CampData& c = pMd->camps[ci];
			Real dc = std::sqrt((wx - c.x) * (wx - c.x) + (wy - c.y) * (wy - c.y));
			if (dc <= c.maxChaseRadius + 140.0f)
			{
				drawReqChip(sx, sy, sw, sc(40, 30), FALSE, c.displayName + " Leash",
					c.displayName, dc <= c.defendRadius ? "Inside camp defend aggro range." : "Near camp chase range.");
				sy += sc(46, 36);
			}
		}
	}
	// ---- CASE 9: NEXT BEST UNLOCK ----
	else if (target.kind == INSPECT_NEXT_UNLOCK && target.intArg >= 0 && target.intArg < static_cast<Int>(snap.nextBest.size()))
	{
		const NextBestUnlockData& nb = snap.nextBest[target.intArg];
		drawText(g_view.fontHeading, sx, sy, nb.itemName, th.hintProgression.toColor(), sw);
		sy += measureTextH(g_view.fontHeading) + sc(10);
		char vb[64];
		std::snprintf(vb, sizeof(vb), "+%d checks enter logic", nb.checksOpened);
		drawReqChip(sx, sy, sw, sc(44, 34), TRUE, vb, "Progression Jump", "Click below to preview this unlock in What-If mode.");
		sy += sc(54, 42);
		if (!isHoverPreview)
		{
			drawPillButton(sx, sy, sw, sc(44, 34), "+ SIMULATE: " + nb.itemName, g_view.fontSmallBold,
				th.whatIfAddBg.toColor(), GameMakeColor(118, 86, 22, 255),
				th.whatIfBorder.toColor(), th.whatIfBorder.toColor(), mx, my, HIT_WHATIF_PREVIEW_UNLOCK, 0, nb.itemName);
			sy += sc(52, 40);
		}
	}
	// ---- CASE 9B: TECH BUILDING CHECK ----
	else if (target.kind == INSPECT_TECH_BUILDING && pMd)
	{
		const TechBuildingData* pTb = nullptr;
		for (size_t bi = 0; bi < pMd->techBuildings.size(); ++bi)
		{
			if (pMd->techBuildings[bi].buildingKey == target.strArg2) { pTb = &pMd->techBuildings[bi]; break; }
		}
		if (pTb)
		{
			const TechBuildingData& tb = *pTb;
			Bool tbConf = FALSE;
			Bool tbDone = isTechBuildingLocallyDone(tb, &tbConf);
			std::string tbReason;
			std::string tst = effectiveTechBuildingState(tb, *pMd, rt, &tbReason);
			RGBA stCol = stateRgba(tst);
			if (!tbDone && !tb.hint.present && tb.apLocationId > 0)
			{
				outNextHintLocId = tb.apLocationId;
				outHintBtnLabel = "HINT TECH";
			}

			Int tokR = sc(16, 12);
			drawTechBuildingMarker(sx + tokR + sc(4), sy + tokR + sc(4), tokR, tst, stCol, FALSE);
			std::string stWord = (tst == "cleared_confirmed") ? "CONFIRMED"
				: (tst == "cleared_saved") ? "SAVED"
				: isInLogicState(tst) ? "IN LOGIC"
				: (tst == "yellow") ? "HARD LOGIC"
				: (tst == "red") ? "LOCKED" : "OFFLINE";
			Int stW = (std::max)(sc(96, 72), measureTextW(g_view.fontMicroBold, stWord) + sc(20));
			Int stH = (std::max)(sc(30, 22), measureTextH(g_view.fontMicroBold) + sc(10, 6));
			Int stX = sx + sw - stW;
			drawInfoCard(stX, sy + sc(5), stW, stH, isInLogicState(tst) ? th.gatePassBg.withAlpha(95) : GameMakeColor(32, 26, 16, 100),
				stCol.withAlpha(140));
			drawText(g_view.fontMicroBold, stX + 2, centerTextY(g_view.fontMicroBold, sy + sc(5), stH), stWord, stCol.toColor(), stW - 4, TRUE);

			Int hx = sx + tokR * 2 + sc(18);
			Int hw = stX - hx - sc(10);
			drawText(g_view.fontHeading, hx, sy + sc(1), tb.label, th.textPrimary.toColor(), hw);
			std::string sub = tb.tmpl.empty() ? tb.safetyTier : (tb.tmpl + "  •  " + tb.safetyTier + " Stage");
			drawText(g_view.fontSmall, hx, sy + measureTextH(g_view.fontHeading) + sc(3, 2), sub, th.textSecondary.toColor(), hw);
			sy += (std::max)(tokR * 2 + sc(14), measureTextH(g_view.fontHeading) + measureTextH(g_view.fontSmall) + sc(14));

			if (tb.hint.present)
			{
				RGBA hc = hintRgba(tb.hint.flags);
				Int hbH = sc(40, 30);
				drawBevelBox(sx, sy, sw, hbH, GameMakeColor(30, 24, 48, 158), hc.toColor(), FALSE, FALSE, hc.toColor());
				drawText(g_view.fontSmallBold, sx + sc(14), sy + (hbH - measureTextH(g_view.fontSmallBold)) / 2,
					"! " + prettyItemLabel(tb.hint.itemName, "", FALSE) + " -> " + tb.hint.receivingPlayer, hc.toColor(), sw - sc(22));
				sy += hbH + sc(12);
			}

			Int cH = sc(42, 32);
			Bool entryOpen = rt ? rt->entryAllowed : pMd->entryAllowed;
			const std::string& effTbReason = !tbReason.empty() ? tbReason : tb.reason;
			drawReqChip(sx, sy, sw, cH, tbDone || entryOpen,
				tbConf ? "Capture Confirmed" : tbDone ? "Captured (Saved)" : (entryOpen ? "Capture With Infantry" : "Mission Locked"),
				"Tech Building Capture",
				effTbReason.empty() ? "Capture this neutral Tech Building with a Ranger, Red Guard, Rebel, or Terrorist." : effTbReason);
			sy += cH + sc(10);

			if (tb.islandRestricted)
			{
				Bool wc = rt && rt->hasWaterCrossCamp;
				drawReqChip(sx, sy, sw, cH, wc, wc ? "Island Reach Ready" : "Island Crossing Needed",
					"Off-Island Tech Building",
					wc ? "Air transport or Sneak Attack can reach this island." : "Requires air or Sneak Attack access across water.");
				sy += cH + sc(10);
			}
			if (tb.hasPosition)
			{
				char locBuf[64];
				std::snprintf(locBuf, sizeof(locBuf), "Map Coords: (%.0f, %.0f)  •  Check %s", tb.x, tb.y, tb.buildingKey.c_str());
				drawText(g_view.fontMicro, sx, sy, locBuf, th.textMuted.toColor(), sw);
				sy += measureTextH(g_view.fontMicro) + sc(8);
			}
		}
	}
	// ---- CASE 10: MAP SUMMARY (clean, visual objective list!) ----
	else if (pMd)
	{
		Int cTot, cClr, cIn, cYel, cHnt;
		computeMapLiveStats(*pMd, rt, cTot, cClr, cIn, cYel, cHnt);
		RGBA fCol = factionRgbaForKey(pMd->mapKey);
		drawText(g_view.fontHeading, sx, sy, pMd->label, fCol.toColor(), sw);
		sy += measureTextH(g_view.fontHeading) + sc(4);
		char sub[96];
		if (pMd->mapKey == "boss" && cTot == 0)
		{
			const Bool bDone = isVictoryLocallyDone(*pMd);
			const Bool bWinReady = !bDone && rt && rt->entryAllowed && rt->win;
			std::snprintf(sub, sizeof(sub), "Final Campaign Goal   •   %s",
				bDone ? "Completed" : (bWinReady ? "Victory Ready" : "0 Camp Checks"));
			drawText(g_view.fontSmallBold, sx, sy, sub,
				bWinReady ? th.stateGreenStrong.toColor() : th.textSecondary.toColor(), sw);
		}
		else
		{
			std::snprintf(sub, sizeof(sub), "+%d In Logic   •   %d/%d Done", cIn, cClr, cTot);
			drawText(g_view.fontSmallBold, sx, sy, sub, cIn > 0 ? th.stateGreenStrong.toColor() : th.textSecondary.toColor(), sw);
		}
		sy += measureTextH(g_view.fontSmallBold) + sc(14);

		// Clickable objective plates (quiet hairline cards; skip W3D primitive draws outside contentBox!)
		Int rh = sc(42, 32);
		const auto rowInsideClip = [&](Int rowY, Int rowH) -> Bool {
			return rowY >= contentBox.y && (rowY + rowH) <= (contentBox.y + contentBox.h);
		};
		{
			const Bool isBossMap = (pMd->mapKey == "boss");
			RGBA vc = victoryRgba(*pMd, rt);
			if (rowInsideClip(sy, rh))
			{
				Bool hov = contentBox.contains(mx, my) && isHovered(sx, sy, sw, rh, mx, my);
				drawInfoCard(sx, sy, sw, rh, hov ? th.tabBgActive.toColor() : th.buttonBg.withAlpha(108),
					hov ? th.panelBorderStrong.toColor() : th.panelBorder.withAlpha(105), hov);
				drawHQMarker(sx + sc(22), sy + rh / 2, sc(11, 8), vc.toColor());
				drawText(g_view.fontBodyBold, sx + sc(44), sy + (rh - measureTextH(g_view.fontBodyBold)) / 2,
					isBossMap ? "Enemy HQ  (Final Goal)" : "Enemy HQ",
					hov ? th.cornerTick.toColor() : th.textPrimary.toColor(), sw - sc(54));
				if (hov)
				{
					setHoverDetail("Enemy HQ",
						isBossMap ? "Final Campaign Goal — click to inspect Victory Readiness." : "Mission Victory check + Challenge Medal.",
						vc.toColor());
				}
				if (!isHoverPreview)
					pushHit(sx, sy, sw, rh, HIT_INSPECT_TARGET, static_cast<Int>(INSPECT_ENEMY_HQ), pMd->mapKey);
			}
			sy += rh + sc(6);
		}
		if (pMd->mapKey != "boss")
		{
			for (size_t vi = 0; vi < pMd->perGeneralVictories.size(); ++vi)
			{
				const PerGeneralVictoryData& pv = pMd->perGeneralVictories[vi];
				if (!g_view.selectedGeneral.empty() && pv.generalKey != g_view.selectedGeneral)
					continue;
				if (rowInsideClip(sy, rh))
				{
					const std::string pvSt = effectivePerGeneralVictoryState(pv, *pMd);
					const Bool pvDone = isPerGeneralVictoryLocallyDone(pv);
					const RGBA pvc = stateRgba(pvSt);
					const Bool pvHov = contentBox.contains(mx, my) && isHovered(sx, sy, sw, rh, mx, my);
					drawInfoCard(sx, sy, sw, rh, pvHov ? th.tabBgActive.toColor() : th.buttonBg.withAlpha(108),
						pvHov ? th.panelBorderStrong.toColor() : th.panelBorder.withAlpha(105), pvHov);
					drawHQMarker(sx + sc(22), sy + rh / 2, sc(10, 7), pvc.toColor());
					const std::string pvTitle = "Victory (" + generalShortLabel(pv.generalKey) + ")";
					drawText(g_view.fontSmallBold, sx + sc(44), sy + (rh - measureTextH(g_view.fontSmallBold)) / 2,
						pvTitle, pvHov ? th.cornerTick.toColor() : th.textPrimary.toColor(), sw - sc(112));
					drawText(g_view.fontSmallBold, sx + sw - sc(60), sy + (rh - measureTextH(g_view.fontSmallBold)) / 2,
						pvDone ? "1/1" : "0/1", pvc.toColor(), sc(52));
					if (pvHov)
						setHoverDetail(pvTitle, "Per-general mission victory check — click to inspect Enemy HQ.", pvc.toColor());
					if (!isHoverPreview)
						pushHit(sx, sy, sw, rh, HIT_INSPECT_TARGET, static_cast<Int>(INSPECT_ENEMY_HQ), pMd->mapKey);
				}
				sy += rh + sc(6);
			}
		}
		for (size_t ci = 0; ci < pMd->camps.size(); ++ci)
		{
			const CampData& c = pMd->camps[ci];
			if (rowInsideClip(sy, rh))
			{
				std::string cst = effectiveCampState(c, nullptr, pMd->mapKey);
				Int tot, sav, conf, rem, hnt;
				computeLiveCampCounts(c, tot, sav, conf, rem, hnt, pMd->mapKey);
				Bool hov = contentBox.contains(mx, my) && isHovered(sx, sy, sw, rh, mx, my);
				drawInfoCard(sx, sy, sw, rh, hov ? th.tabBgActive.toColor() : th.buttonBg.withAlpha(108),
					hov ? th.panelBorderStrong.toColor() : th.panelBorder.withAlpha(105), hov);
				drawToken(sx + sc(22), sy + rh / 2, sc(10, 7), c.tier, cst, stateRgba(cst), FALSE);
				drawText(g_view.fontSmallBold, sx + sc(44), sy + (rh - measureTextH(g_view.fontSmallBold)) / 2,
					c.displayName, hov ? th.cornerTick.toColor() : th.textPrimary.toColor(), sw - sc(112));
				char cntb[20];
				std::snprintf(cntb, sizeof(cntb), "%d/%d", sav, tot);
				drawText(g_view.fontSmallBold, sx + sw - sc(60), sy + (rh - measureTextH(g_view.fontSmallBold)) / 2,
					cntb, stateRgba(cst).toColor(), sc(52));
				if (hov)
					setHoverDetail(c.displayName, "Click to inspect defenders, counters, and checks.", stateRgba(cst).toColor());
				if (!isHoverPreview)
				{
					if (g_view.activeTab == TAB_OVERVIEW)
						pushHit(sx, sy, sw, rh, HIT_LEDGER_ROW, static_cast<Int>(INSPECT_CAMP), pMd->mapKey, c.clusterKey);
					else
						pushHit(sx, sy, sw, rh, HIT_INSPECT_TARGET, static_cast<Int>(INSPECT_CAMP), pMd->mapKey, c.clusterKey);
				}
			}
			sy += rh + sc(6);
		}
		for (size_t bi = 0; bi < pMd->techBuildings.size(); ++bi)
		{
			const TechBuildingData& tb = pMd->techBuildings[bi];
			if (rowInsideClip(sy, rh))
			{
				std::string tst = effectiveTechBuildingState(tb, *pMd, rt);
				Bool tbDone = isTechBuildingLocallyDone(tb);
				Bool hov = contentBox.contains(mx, my) && isHovered(sx, sy, sw, rh, mx, my);
				drawInfoCard(sx, sy, sw, rh, hov ? th.tabBgActive.toColor() : th.buttonBg.withAlpha(108),
					hov ? th.panelBorderStrong.toColor() : th.panelBorder.withAlpha(105), hov);
				drawTechBuildingMarker(sx + sc(22), sy + rh / 2, sc(9, 6), tst, stateRgba(tst), FALSE);
				drawText(g_view.fontSmallBold, sx + sc(44), sy + (rh - measureTextH(g_view.fontSmallBold)) / 2,
					tb.label, hov ? th.cornerTick.toColor() : th.textPrimary.toColor(), sw - sc(112));
				drawText(g_view.fontSmallBold, sx + sw - sc(60), sy + (rh - measureTextH(g_view.fontSmallBold)) / 2,
					tbDone ? "1/1" : "0/1", stateRgba(tst).toColor(), sc(52));
				if (hov)
					setHoverDetail(tb.label, "Tech Building Capture check — click to inspect or ping.", stateRgba(tst).toColor());
				if (!isHoverPreview)
				{
					if (g_view.activeTab == TAB_OVERVIEW)
						pushHit(sx, sy, sw, rh, HIT_LEDGER_ROW, static_cast<Int>(INSPECT_TECH_BUILDING), pMd->mapKey, tb.buildingKey);
					else
						pushHit(sx, sy, sw, rh, HIT_INSPECT_TARGET, static_cast<Int>(INSPECT_TECH_BUILDING), pMd->mapKey, tb.buildingKey);
				}
			}
			sy += rh + sc(6);
		}
	}

	Int contentH = sy - startSy + sc(12);
	if (!isHoverPreview)
	{
		outMaxScrollPx = (std::max)(0, contentH - contentBox.h);
		if (ioScrollPx > outMaxScrollPx) ioScrollPx = outMaxScrollPx;
		drawScrollbar(contentBox, ioScrollPx, outMaxScrollPx, contentBox.h);
	}
	clearClip();

	// Draw the docked Hover-Detail Strip at the bottom (compact single-line idle bar; expands cleanly on hover)
	RectI activeDetailBox = detailBox;
	if (detailActive)
	{
		Int actH = (std::max)(detailBox.h, measureTextH(g_view.fontSmallBold) + measureTextH(g_view.fontMicro) + sc(16, 10));
		activeDetailBox.y = detailBox.y + detailBox.h - actH;
		activeDetailBox.h = actH;
	}
	drawInfoCard(activeDetailBox.x, activeDetailBox.y, activeDetailBox.w, activeDetailBox.h,
		detailActive ? GameMakeColor(14, 20, 30, 215) : th.panelHeaderBg.withAlpha(115),
		detailActive ? th.panelBorder.withAlpha(145) : th.panelBorder.withAlpha(85), FALSE, !detailActive, detailAccent);
	if (detailActive)
	{
		drawText(g_view.fontSmallBold, activeDetailBox.x + sc(14), activeDetailBox.y + sc(5, 3), detailTitle, detailAccent, activeDetailBox.w - sc(22));
		drawText(g_view.fontMicro, activeDetailBox.x + sc(14), activeDetailBox.y + activeDetailBox.h - measureTextH(g_view.fontMicro) - sc(6, 3),
			detailBody, th.textPrimary.toColor(), activeDetailBox.w - sc(22));
	}
	else
	{
		// Narrow displays (800x600): use the short idle hint instead of ellipsizing the long one.
		const std::string idleShort = "Hover a defender or chip for details.";
		const std::string idleText = (measureTextW(g_view.fontMicro, detailBody) <= activeDetailBox.w - sc(22)) ? detailBody : idleShort;
		drawText(g_view.fontMicro, activeDetailBox.x + sc(14), centerTextY(g_view.fontMicro, activeDetailBox.y, activeDetailBox.h),
			idleText, th.textMuted.toColor(), activeDetailBox.w - sc(22));
	}
}

// -----------------------------------------------------------------------------
// Ensure valid selected map & camp
// -----------------------------------------------------------------------------
static void ensureValidSelection()
{
	loadMapGeometryExtras();
	if (g_view.snap.maps.empty()) return;
	if (g_view.selectedMap == "boss" || g_view.snap.maps.find(g_view.selectedMap) == g_view.snap.maps.end())
	{
		// Prefer first open main challenge map (excluding boss — Boss uses Campaign dossier directly)
		g_view.selectedMap.clear();
		for (Int i = 0; i < kMapCount; ++i)
		{
			if (std::string(kMapOrder[i]) == "boss") continue;
			auto it = g_view.snap.maps.find(kMapOrder[i]);
			if (it != g_view.snap.maps.end() && it->second.entryAllowed)
			{
				g_view.selectedMap = kMapOrder[i];
				break;
			}
		}
		if (g_view.selectedMap.empty())
		{
			for (Int i = 0; i < kMapCount; ++i)
			{
				if (std::string(kMapOrder[i]) == "boss") continue;
				if (g_view.snap.maps.find(kMapOrder[i]) != g_view.snap.maps.end())
				{
					g_view.selectedMap = kMapOrder[i];
					break;
				}
			}
		}
		if (g_view.selectedMap.empty())
			g_view.selectedMap = g_view.snap.maps.begin()->first;
	}
	const MapData& md = g_view.snap.maps[g_view.selectedMap];
	if (md.camps.empty())
	{
		g_view.selectedCampKey.clear();
	}
	else
	{
		Bool foundCamp = FALSE;
		for (size_t i = 0; i < md.camps.size(); ++i)
		{
			if (md.camps[i].clusterKey == g_view.selectedCampKey)
			{
				foundCamp = TRUE;
				break;
			}
		}
		if (!foundCamp)
		{
			// Prefer first in-logic camp on this map, else first camp
			g_view.selectedCampKey = md.camps[0].clusterKey;
			for (size_t i = 0; i < md.camps.size(); ++i)
			{
				if (isInLogicState(effectiveCampState(md.camps[i])))
				{
					g_view.selectedCampKey = md.camps[i].clusterKey;
					break;
				}
			}
		}
	}

	auto campTargetExists = [&](const InspectTarget& t) -> Bool {
		const std::string& tMap = !t.strArg.empty() ? t.strArg : g_view.selectedMap;
		auto tIt = g_view.snap.maps.find(tMap);
		if (tIt == g_view.snap.maps.end() || tIt->second.camps.empty())
			return FALSE;
		const std::string& ckWant = !t.strArg2.empty() ? t.strArg2 : t.strArg;
		for (size_t i = 0; i < tIt->second.camps.size(); ++i)
		{
			if (tIt->second.camps[i].clusterKey == ckWant)
				return TRUE;
		}
		return FALSE;
	};

	if (g_view.mapPinned.kind == INSPECT_CAMP && !campTargetExists(g_view.mapPinned))
		g_view.mapPinned = InspectTarget{};
	if (g_view.overallPinned.kind == INSPECT_CAMP && !campTargetExists(g_view.overallPinned))
	{
		const std::string fallbackMap = !g_view.overallPinned.strArg.empty()
			&& g_view.snap.maps.find(g_view.overallPinned.strArg) != g_view.snap.maps.end()
			? g_view.overallPinned.strArg : g_view.selectedMap;
		g_view.overallPinned = InspectTarget{};
		g_view.overallPinned.kind = INSPECT_MAP_SUMMARY;
		g_view.overallPinned.strArg = fallbackMap;
	}

	if (!g_view.mapPinned.valid())
	{
		if (!g_view.selectedCampKey.empty())
		{
			g_view.mapPinned.kind = INSPECT_CAMP;
			g_view.mapPinned.strArg = g_view.selectedMap;
			g_view.mapPinned.strArg2 = g_view.selectedCampKey;
		}
		else
		{
			g_view.mapPinned.kind = INSPECT_MAP_SUMMARY;
			g_view.mapPinned.strArg = g_view.selectedMap;
		}
	}
	if (!g_view.overallPinned.valid())
	{
		g_view.overallPinned.kind = INSPECT_MAP_SUMMARY;
		g_view.overallPinned.strArg = g_view.selectedMap;
	}
}

// -----------------------------------------------------------------------------
// Zero Hour v6 Single Top Command Bar (NO 2nd General Strip!)
// -----------------------------------------------------------------------------
static void drawHeaderAndGeneralStrip(const RectI& outer, Int mx, Int my, Bool isOverlay, Int& outBodyY)
{
	const LogicMapTheme& th = g_view.theme;
	const LogicMapSnapshot& snap = g_view.snap;
	Bool simBanner = snap.whatIfActive || hasLocalWhatIf();

	Int tagH = measureTextH(g_view.fontTag);
	Int valBodyH = measureTextH(g_view.fontBodyBold);
	Int valSmallH = measureTextH(g_view.fontSmallBold);
	Int valH = (std::max)(valBodyH, valSmallH);
	Int minBtnH = tagH + valH + sc(10, 6);
	Int hdrH = (std::max)(sc(th.headerHeightPx1080, 48), minBtnH + sc(16, 10));
	Color hdrBorder = simBanner ? th.whatIfBorder.toColor() : th.panelBorderStrong.toColor();
	drawPanel(outer.x, outer.y, outer.w, hdrH, th.panelHeaderBg.toColor(), hdrBorder, FALSE);

	// Right side: BACK/RESUME, labeled CHECKS gauge, labeled START CASH gauge, global PLAYING AS selector
	Int btnH = (std::max)(minBtnH, hdrH - sc(26, 14));
	Int btnY = outer.y + (hdrH - btnH) / 2;

	// Left: Clean, crisp Segoe UI Bold title (matches rest of UI seamlessly)
	Int titleBarX = outer.x + sc(20, 10);
	Int titleBarH = sc(30, 20);
	TheDisplay->drawFillRect(titleBarX, outer.y + (hdrH - titleBarH) / 2, sc(4, 3), titleBarH, th.panelBorderStrong.toColor());
	drawText(g_view.fontTitle, titleBarX + sc(14, 8), centerTextY(g_view.fontTitle, outer.y, hdrH), th.title,
		GameMakeColor(242, 246, 252, 255), sc(300));
	// From the ESC pause menu the pause menu owns the pause: the pill returns there instead of resuming play.
	const Bool fromPauseMenu = isOverlay && TheInGameUI && TheInGameUI->isQuitMenuVisible();
	const char* closeLbl = fromPauseMenu ? "PAUSE MENU" : (isOverlay ? "RESUME" : "BACK");
	Int closeW = (std::max)(sc(isOverlay ? 134 : 114, 72), measureTextW(g_view.fontBodyBold, closeLbl) + sc(26, 16));
	Int closeX = outer.x + outer.w - closeW - sc(14, 8);
	drawPillButton(closeX, btnY, closeW, btnH, closeLbl,
		g_view.fontBodyBold, th.buttonBg.toColor(), th.buttonBgHover.toColor(),
		th.panelBorderStrong.toColor(), th.textPrimary.toColor(), mx, my, HIT_CLOSE);

	Int rightCursor = closeX - sc(10, 6);

	// Labeled 2-line CHECKS recessed HUD gauge ("CHECKS" / "0 / 136")
	char chkBuf[32];
	std::snprintf(chkBuf, sizeof(chkBuf), "%d / %d", snap.totalCleared, snap.totalChecks);
	Int chkW = (std::max)(sc(112, 70), (std::max)(measureTextW(g_view.fontBodyBold, chkBuf), measureTextW(g_view.fontTag, "CHECKS")) + sc(22, 12));
	rightCursor -= chkW;
	drawBevelBox(rightCursor, btnY, chkW, btnH, GameMakeColor(8, 11, 16, 162), th.panelBorder.withAlpha(205), FALSE, TRUE);
	Int chkStackH = tagH + valBodyH + 2;
	Int chkPadT = (std::max)(2, (btnH - chkStackH) / 2);
	drawText(g_view.fontTag, rightCursor + sc(4, 2), btnY + chkPadT, "CHECKS", th.textSecondary.toColor(), chkW - sc(8, 4), TRUE);
	drawText(g_view.fontBodyBold, rightCursor + sc(4, 2), btnY + chkPadT + tagH + 2,
		chkBuf, th.textPrimary.toColor(), chkW - sc(8, 4), TRUE);
	rightCursor -= sc(10, 6);

	// Labeled 2-line START CASH recessed HUD gauge ("START CASH" / "$5,000")
	std::string cashTxt = formatCash(snap.effectiveCash);
	Int cashW = (std::max)(sc(132, 82), (std::max)(measureTextW(g_view.fontBodyBold, cashTxt), measureTextW(g_view.fontTag, "START CASH")) + sc(24, 12));
	rightCursor -= cashW;
	Color cashCol = (snap.whatIfActive && snap.effectiveCash != snap.realCash) ? th.whatIfBorder.toColor() : th.stateGreenStrong.toColor();
	drawBevelBox(rightCursor, btnY, cashW, btnH, GameMakeColor(8, 11, 16, 162), th.panelBorderStrong.withAlpha(205), FALSE, TRUE);
	Int cashStackH = tagH + valBodyH + 2;
	Int cashPadT = (std::max)(2, (btnH - cashStackH) / 2);
	drawText(g_view.fontTag, rightCursor + sc(4, 2), btnY + cashPadT, "START CASH", th.textSecondary.toColor(), cashW - sc(8, 4), TRUE);
	drawText(g_view.fontBodyBold, rightCursor + sc(4, 2), btnY + cashPadT + tagH + 2,
		cashTxt, cashCol, cashW - sc(8, 4), TRUE);
	rightCursor -= sc(10, 6);

	// Global 2-line PLAYING AS selector pill (click opens 1-click 3x3 General Picker; R-click cycles!)
	std::string activePlayKey = g_view.selectedGeneral;
	if (activePlayKey.empty() && !snap.unlockedGenerals.empty())
		activePlayKey = snap.unlockedGenerals[0];
	std::string playVal = g_view.selectedGeneral.empty()
		? (activePlayKey.empty() ? "Auto (Best)" : ("Auto: " + generalShortLabel(activePlayKey)))
		: generalShortLabel(g_view.selectedGeneral);
	const Int playCaretW = sc(16, 10);
	Int playW = (std::max)(sc(178, 108), (std::max)(measureTextW(g_view.fontSmallBold, playVal) + playCaretW, measureTextW(g_view.fontTag, "PLAYING AS")) + sc(32, 16));
	rightCursor -= playW;
	RGBA playAcc = activePlayKey.empty() ? th.panelBorderStrong : factionRgbaForKey(activePlayKey);
	Bool playHov = isHovered(rightCursor, btnY, playW, btnH, mx, my);
	Bool playAct = g_view.generalPickerOpen || playHov;
	drawBevelBox(rightCursor, btnY, playW, btnH,
		playAct ? th.tabBgActive.toColor() : th.buttonBg.toColor(),
		playAct ? th.cornerTick.toColor() : playAcc.toColor(),
		playAct, FALSE, playAcc.toColor());
	Int playStackH = tagH + valSmallH + 2;
	Int playPadT = (std::max)(2, (btnH - playStackH) / 2);
	drawText(g_view.fontTag, rightCursor + sc(14, 8), btnY + playPadT, "PLAYING AS",
		th.textSecondary.toColor(), playW - sc(26, 14));
	drawText(g_view.fontSmallBold, rightCursor + sc(14, 8), btnY + playPadT + tagH + 2,
		playVal, playAct ? th.cornerTick.toColor() : th.textPrimary.toColor(), playW - sc(26, 14) - playCaretW);
	drawCaretDown(rightCursor + playW - sc(10, 6) - playCaretW / 2, btnY + playPadT + tagH + 2 + valSmallH / 2,
		sc(5, 3), playAct ? th.cornerTick.toColor() : th.textSecondary.toColor());
	g_view.generalPickerAnchor = RectI{ rightCursor, btnY, playW, btnH };
	pushHit(rightCursor, btnY, playW, btnH, HIT_TOGGLE_GENERAL_PICKER);
	rightCursor -= sc(10, 6);

	// Conditional glowing amber WHAT-IF reset pill (ONLY shown when a simulation is active!)
	if (simBanner)
	{
		std::string wiTxt = "WHAT-IF  x";
		Int wiW = (std::max)(sc(120, 88), measureTextW(g_view.fontSmallBold, wiTxt) + sc(20));
		rightCursor -= wiW;
		drawPillButton(rightCursor, btnY, wiW, btnH, wiTxt, g_view.fontSmallBold,
			th.whatIfAddBg.toColor(), th.buttonDangerBg.toColor(),
			th.whatIfBorder.toColor(), th.whatIfBorder.toColor(), mx, my, HIT_WHATIF_RESET);
		rightCursor -= sc(10, 6);
	}

	// Center: 4 Big Zero Hour Navigation Tabs (MAP | CAMPAIGN | ITEMS | HINTS)
	const char* tabNames[4] = { "MAP", "CAMPAIGN", "ITEMS", "HINTS" };
	const char* tabShortNames[4] = { "MAP", "CAMP", "ITEMS", "HINTS" };
	Int tabGap = sc(8, 4);
	Int titleRight = titleBarX + sc(14, 6) + measureTextW(g_view.fontTitle, th.title) + sc(12, 6);
	Int tabAreaL = (std::min)(outer.x + sc(332), titleRight);
	Int tabAreaR = rightCursor - sc(6, 4);
	Int availTabW = tabAreaR - tabAreaL;
	Int baseTabW = (std::min)(sc(176, 56), (availTabW - tabGap * 3) / 4);
	if (baseTabW >= sc(56, 36))
	{
		Int tabWidths[4] = { baseTabW, baseTabW, baseTabW, baseTabW };
		const Int campMinFullW = measureTextW(g_view.fontMicroBold, "CAMPAIGN") + sc(10, 6);
		if (baseTabW < campMinFullW && availTabW >= campMinFullW + 3 * sc(52, 42) + tabGap * 3)
		{
			const Int need = campMinFullW - baseTabW;
			const Int takeEach = (need + 2) / 3;
			tabWidths[0] -= takeEach;
			tabWidths[2] -= takeEach;
			tabWidths[3] -= (need - takeEach * 2);
			tabWidths[1] += need;
		}
		Int totalTabsW = tabWidths[0] + tabWidths[1] + tabWidths[2] + tabWidths[3] + tabGap * 3;
		Int tabX = tabAreaL + (std::max)(0, (availTabW - totalTabsW) / 2);
		for (Int ti = 0; ti < 4; ++ti)
		{
			const Int tabW = tabWidths[ti];
			Bool act = (static_cast<Int>(g_view.activeTab) == ti);
			Bool hov = isHovered(tabX, btnY, tabW, btnH, mx, my);
			Color bg = act ? th.tabBgActive.toColor() : (hov ? th.buttonBgHover.toColor() : th.tabBg.toColor());
			Color brd = (act || hov) ? th.panelBorderStrong.toColor() : th.panelBorder.toColor();
			drawBevelBox(tabX, btnY, tabW, btnH, bg, brd, act || hov);
			Color tc = (act || hov) ? th.cornerTick.toColor() : th.textPrimary.toColor();
			const char* tabLabel = (measureTextW(g_view.fontMicroBold, tabNames[ti]) + sc(8, 4) <= tabW)
				? tabNames[ti] : tabShortNames[ti];
			GameFont* tabFont = (measureTextW(g_view.fontBodyBold, tabLabel) + sc(14, 8) <= tabW)
				? g_view.fontBodyBold
				: (measureTextW(g_view.fontSmallBold, tabLabel) + sc(10, 6) <= tabW
					? g_view.fontSmallBold
					: g_view.fontMicroBold);
			drawText(tabFont, tabX + sc(3, 2), centerTextY(tabFont, btnY, btnH),
				tabLabel, tc, tabW - sc(6, 4), TRUE);
			pushHit(tabX, btnY, tabW, btnH, HIT_TAB, ti);
			tabX += tabW + tabGap;
		}
	}

	outBodyY = outer.y + hdrH + sc(th.panelGapPx1080, 10);
}

// Floating 1-click General Picker popover (zero persistent toolbar bloat!)
static void drawGeneralPickerPopover(Int dispW, Int dispH, Int mx, Int my)
{
	if (!g_view.generalPickerOpen)
	{
		g_view.generalPickerRect = RectI{ 0, 0, 0, 0 };
		return;
	}
	const LogicMapTheme& th = g_view.theme;
	const LogicMapSnapshot& snap = g_view.snap;
	Int pad = sc(14, 10);
	Int cellW = sc(116, 84);
	Int cellH = sc(46, 34);
	Int cellGap = sc(8, 5);
	Int popW = pad * 2 + cellW * 3 + cellGap * 2;
	Int hdrH = sc(26, 20);
	Int autoH = sc(42, 32);
	Int popH = pad * 2 + hdrH + sc(8) + autoH + sc(10) + cellH * 3 + cellGap * 2;

	Int popX = g_view.generalPickerAnchor.x + g_view.generalPickerAnchor.w - popW;
	Int popY = g_view.generalPickerAnchor.y + g_view.generalPickerAnchor.h + sc(8);
	if (popX < sc(16)) popX = sc(16);
	if (popX + popW > dispW - sc(16)) popX = dispW - popW - sc(16);
	if (popY + popH > dispH - sc(16)) popY = dispH - popH - sc(16);
	g_view.generalPickerRect = RectI{ popX, popY, popW, popH };

	drawPanel(popX, popY, popW, popH, GameMakeColor(11, 15, 22, 238), th.panelBorderStrong.toColor(), FALSE);
	Int cy = popY + pad;
	drawText(g_view.fontTag, popX + pad, cy, "PLAYING AS  (UPDATES ALL CHALLENGES & LOGIC)", th.textSecondary.toColor(), popW - pad * 2);
	cy += hdrH + sc(4);

	// Full-width AUTO (BEST UNLOCKED) option
	Bool autoSel = g_view.selectedGeneral.empty();
	Bool autoHov = isHovered(popX + pad, cy, popW - pad * 2, autoH, mx, my);
	drawBevelBox(popX + pad, cy, popW - pad * 2, autoH,
		autoSel ? th.tabBgActive.toColor() : (autoHov ? th.buttonBgHover.toColor() : th.buttonBg.toColor()),
		(autoSel || autoHov) ? th.cornerTick.toColor() : th.panelBorderStrong.toColor(),
		autoSel || autoHov);
	drawText(g_view.fontSmallBold, popX + pad + sc(8), centerTextY(g_view.fontSmallBold, cy, autoH),
		"AUTO  —  BEST UNLOCKED GENERAL",
		(autoSel || autoHov) ? th.cornerTick.toColor() : th.textPrimary.toColor(), popW - pad * 2 - sc(16), TRUE);
	pushHit(popX + pad, cy, popW - pad * 2, autoH, HIT_SELECT_GENERAL, 0, "");
	cy += autoH + sc(10);

	// 3x3 grid of all 9 playable generals (USA | China | GLA)
	auto isUnlockedGen = [&](const std::string& gk) -> Bool {
		for (size_t i = 0; i < snap.unlockedGenerals.size(); ++i)
			if (snap.unlockedGenerals[i] == gk) return TRUE;
		for (size_t i = 0; i < snap.enabledGenerals.size(); ++i)
			if (snap.enabledGenerals[i] == gk) return TRUE;
		return FALSE;
	};
	for (Int gi = 0; gi < 9; ++gi)
	{
		Int col = gi % 3;
		Int row = gi / 3;
		Int gx = popX + pad + col * (cellW + cellGap);
		Int gy = cy + row * (cellH + cellGap);
		std::string gk = kGeneralKeys[gi];
		Bool unl = isUnlockedGen(gk);
		Bool sel = (g_view.selectedGeneral == gk);
		Bool hov = isHovered(gx, gy, cellW, cellH, mx, my);
		RGBA fc = factionRgbaForKey(gk);
		Color bg = sel ? th.tabBgActive.toColor()
			: (hov && unl) ? th.buttonBgHover.toColor()
			: unl ? th.buttonBg.toColor() : th.buttonDisabledBg.toColor();
		Color brd = sel ? th.cornerTick.toColor()
			: (hov && unl) ? th.panelBorderStrong.toColor()
			: unl ? fc.withAlpha(205) : th.textMuted.withAlpha(80);
		drawBevelBox(gx, gy, cellW, cellH, bg, brd, sel || (hov && unl), !unl, unl ? fc.toColor() : 0);
		if (unl)
		{
			drawText(g_view.fontSmallBold, gx + sc(10), centerTextY(g_view.fontSmallBold, gy, cellH),
				kGeneralShort[gi], (sel || hov) ? th.cornerTick.toColor() : th.textPrimary.toColor(), cellW - sc(14), TRUE);
			pushHit(gx, gy, cellW, cellH, HIT_SELECT_GENERAL, 0, gk);
		}
		else
		{
			drawText(g_view.fontMicroBold, gx + sc(4), gy + sc(5), kGeneralShort[gi], th.textMuted.toColor(), cellW - sc(8), TRUE);
			drawText(g_view.fontTag, gx + sc(4), gy + cellH - measureTextH(g_view.fontTag) - sc(4), "LOCKED", th.textMuted.withAlpha(185), cellW - sc(8), TRUE);
		}
	}
}

// -----------------------------------------------------------------------------
// Tab 2 — Overall Campaign Logic Board (Zero Hour v6 — Map-Free, Big Plates!)
// -----------------------------------------------------------------------------
static void drawOverviewTab(const RectI& body, Int mx, Int my, Bool isOverlay)
{
	const LogicMapTheme& th = g_view.theme;
	const LogicMapSnapshot& snap = g_view.snap;
	Bool simFrame = snap.whatIfActive || hasLocalWhatIf();
	Color frameBorder = simFrame ? th.whatIfBorder.toColor() : th.panelBorder.toColor();

	Int gap = sc(th.panelGapPx1080, 10);
	Int inspW = (std::max)(sc(440, 310), static_cast<Int>(body.w * th.inspectorWidthFraction));
	Int leftW = body.w - inspW - gap;
	Int pad = sc(12, 8);

	InspectTarget hoveredTarget;
	const InspectTarget& pinned = g_view.overallPinned;

	// 1) Top Zero Hour Medal Strip (96px tall, r=20 sockets -> r=26 Boss Hex)
	Int railH = sc(96, 72);
	drawPanel(body.x, body.y, leftW, railH, th.panelBg.toColor(), frameBorder, FALSE, 0, th.factionBoss.toColor());
	{
		char medTitle[40];
		std::snprintf(medTitle, sizeof(medTitle), "MEDALS  %d/%d", static_cast<Int>(snap.medalsOwned.size()), snap.medalsRequired);
		Int medTitleX = body.x + sc(18, 12);
		Int medTitleW = measureTextW(g_view.fontHeading, medTitle);
		drawText(g_view.fontHeading, medTitleX, centerTextY(g_view.fontHeading, body.y, railH),
			medTitle, th.textPrimary.toColor(), sc(210, 120));

		Int railCy = body.y + railH / 2 - sc(10, 7);
		Int medR = sc(19, 12);
		Int bossR = sc(23, 15);
		Int startX = medTitleX + medTitleW + medR + sc(26, 16);
		Int bossX = body.x + leftW - bossR - sc(26, 18);
		Int stepX = (std::max)(sc(40, 32), (bossX - bossR - medR - sc(22, 12) - startX) / 6);
		Int lastMedalX = startX + 6 * stepX;

		TheDisplay->drawLine(startX, railCy, lastMedalX, railCy, 5.0f * strokeUnit(), th.pinHalo.toColor());
		TheDisplay->drawLine(startX, railCy, lastMedalX, railCy, 2.5f * strokeUnit(), th.panelBorderStrong.toColor());
		drawDashedLine(lastMedalX, railCy, bossX, railCy, 2.5f * strokeUnit(), th.factionBoss.toColor(), sc(8), sc(5));

		static const char* const kMedalCompactCodes[7] = { "Air", "Laser", "Super", "Tank", "Nuke", "Stealth", "Toxin" };
		for (Int i = 0; i < 7; ++i)
		{
			std::string mk = kMapOrder[i];
			Int mxp = startX + i * stepX;
			Bool owned = hasMedalOwned(mk);
			InspectTarget mt; mt.kind = INSPECT_MEDAL; mt.strArg = mk;
			Bool hov = (mx - mxp) * (mx - mxp) + (my - railCy) * (my - railCy) <= (medR + sc(10)) * (medR + sc(10));
			Bool pin = (pinned == mt);
			if (hov) hoveredTarget = mt;
			drawMedalSocket(mxp, railCy, medR, owned, factionRgbaForKey(mk), hov, pin);
			Int medLblW = (std::max)(stepX + sc(4, 2), sc(48, 36));
			const char* medLbl = (measureTextW(g_view.fontMicroBold, kMapShortCodes[i]) <= medLblW)
				? kMapShortCodes[i] : kMedalCompactCodes[i];
			drawTextEx(g_view.fontMicroBold, mxp - medLblW / 2, railCy + medR + sc(4, 3), medLbl,
				owned ? th.cornerTick.toColor() : th.textSecondary.toColor(), medLblW, TRUE, FALSE);
			pushHit(mxp - medR - sc(8), railCy - medR - sc(8), (medR + sc(8)) * 2, (medR + sc(8)) * 2,
				HIT_INSPECT_TARGET, static_cast<Int>(INSPECT_MEDAL), mk);
		}

		InspectTarget bt; bt.kind = INSPECT_BOSS_GATE; bt.strArg = "boss";
		Bool bHov = (mx - bossX) * (mx - bossX) + (my - railCy) * (my - railCy) <= (bossR + sc(10)) * (bossR + sc(10));
		Bool bPin = (pinned == bt);
		if (bHov) hoveredTarget = bt;
		drawBossGateHex(bossX, railCy, bossR, static_cast<Int>(snap.medalsOwned.size()), snap.medalsRequired, bHov, bPin);
		Int bossLblW = sc(80, 48);
		drawTextEx(g_view.fontMicroBold, bossX - bossLblW / 2, railCy + bossR + sc(4, 3), "BOSS", th.factionBoss.toColor(), bossLblW, TRUE, FALSE);
		pushHit(bossX - bossR - sc(8), railCy - bossR - sc(8), (bossR + sc(8)) * 2, (bossR + sc(8)) * 2,
			HIT_INSPECT_TARGET, static_cast<Int>(INSPECT_BOSS_GATE), "boss");
	}

	// Trigger single 3.5s unlock pulse on first CAMPAIGN visit after crossing medalsRequired.
	{
		const Bool bossUnl = static_cast<Int>(snap.medalsOwned.size()) >= snap.medalsRequired;
		if (bossUnl && !g_view.lastSeenBossUnlocked)
		{
			g_view.lastSeenBossUnlocked = TRUE;
			g_view.bossUnlockPulseStartMs = nowMs();
		}
		else if (!bossUnl)
		{
			g_view.lastSeenBossUnlocked = FALSE;
			g_view.bossUnlockPulseStartMs = 0;
		}
	}

	// 2) 7 Main Challenge Mission Plates above prismatic divider + pinned Finale Footer Card
	Int matY = body.y + railH + gap;
	Int finaleCardH = sc(92, 68);
	Int dividerH = sc(3, 2);
	Int matH = body.h - railH - gap - dividerH - sc(6, 4) - finaleCardH;
	RectI matPanel{ body.x, matY, leftW, matH };
	g_view.lastOverallListRect = matPanel;
	drawPanel(matPanel.x, matPanel.y, matPanel.w, matPanel.h, th.panelBg.toColor(), frameBorder, FALSE);

	RectI listBox{ matPanel.x + pad, matPanel.y + pad, matPanel.w - pad * 2, matPanel.h - pad * 2 };
	setClip(listBox);

	Int rowGap = sc(8, 4);
	Int rowH = (std::max)(sc(68, 44), (listBox.h - rowGap * 6) / 7);
	Int sy = listBox.y - g_view.overallListScrollPx;
	Int startSy = sy;

	const Bool showRowMapBtn = (listBox.w >= 520);
	Int mapBtnW = showRowMapBtn ? sc(106, 78) : 0;
	Int gateChipW = showRowMapBtn ? sc(96, 68) : sc(74, 54);
	Int gateGap = sc(8, 4);
	Int gateBlockW = gateChipW * 3 + gateGap * 2;

	for (Int mi = 0; mi < 7; ++mi)
	{
		std::string mk = kMapOrder[mi];
		auto mit = snap.maps.find(mk);
		if (mit == snap.maps.end()) continue;
		const MapData& md = mit->second;
		std::string rGen;
		const RouteData* rt = activeRouteForMap(md, &rGen);
		Int cTot, cClr, cIn, cYel, cHnt;
		computeMapLiveStats(md, rt, cTot, cClr, cIn, cYel, cHnt);
		Bool entryOpen = rt ? rt->entryAllowed : md.entryAllowed;
		RGBA fCol = factionRgbaForKey(mk);

		InspectTarget rowT; rowT.kind = INSPECT_MAP_SUMMARY; rowT.strArg = mk;
		Bool rowHov = listBox.contains(mx, my) && isHovered(listBox.x, sy, listBox.w, rowH, mx, my);
		Bool rowPin = (pinned.kind == INSPECT_MAP_SUMMARY && pinned.strArg == mk);
		if (rowHov) hoveredTarget = rowT;

		Color rBg = rowHov ? th.tabBgActive.toColor()
			: rowPin ? shadeColor(th.tabBgActive.toColor(), -12, -16, -24)
			: (mi % 2 == 0) ? th.zebraA.toColor() : th.zebraB.toColor();
		Color rBrd = (rowPin || rowHov) ? th.panelBorderStrong.toColor()
			: (cIn > 0 ? th.stateGreenStrong.withAlpha(170) : th.panelBorder.withAlpha(155));
		drawBevelBox(listBox.x, sy, listBox.w, rowH, rBg, rBrd, rowHov || rowPin, FALSE, fCol.toColor());

		if (sy + rowH > listBox.y && sy < listBox.y + listBox.h)
			pushHit(listBox.x, sy, listBox.w, rowH, HIT_INSPECT_TARGET, static_cast<Int>(INSPECT_MAP_SUMMARY), mk);

		// Right-aligned MAP > button (hidden on narrow widths so mission names stay readable)
		Int bH = (std::min)(rowH - 8, sc(42, 28));
		Int bY = sy + (rowH - bH) / 2;
		Int xMapBtn = showRowMapBtn ? (listBox.x + listBox.w - mapBtnW - sc(12)) : (listBox.x + listBox.w - sc(8));
		if (showRowMapBtn && sy + rowH > listBox.y && sy < listBox.y + listBox.h)
		{
			drawPillButton(xMapBtn, bY, mapBtnW, bH, "MAP >", g_view.fontSmallBold,
				th.buttonBg.toColor(), th.buttonBgHover.toColor(), th.panelBorderStrong.toColor(),
				th.textPrimary.toColor(), mx, my, HIT_INSPECT_MAP, 0, mk);
		}

		// Clear 2-line Campaign Status Readout right next to MAP > (no cryptic "+5" or "7 MED"!)
		Int statW = showRowMapBtn ? sc(124, 90) : sc(102, 74);
		Int xStat = xMapBtn - statW - sc(10, 6);
		Bool isMirror = (!entryOpen && rt && !rt->legal && !g_view.selectedGeneral.empty());
		Int topH = measureTextH(g_view.fontSmallBold);
		Int botH = measureTextH(g_view.fontMicro);
		Int topLineY = sy + (rowH - topH - botH - sc(2)) / 2;
		Int botLineY = topLineY + topH + sc(2);
		if (cIn > 0)
		{
			char ib[32], db[32];
			std::snprintf(ib, sizeof(ib), "%d READY", cIn);
			std::snprintf(db, sizeof(db), "%d/%d done", cClr, cTot);
			drawText(g_view.fontSmallBold, xStat, topLineY, ib, th.stateGreenStrong.toColor(), statW, TRUE);
			drawText(g_view.fontMicro, xStat, botLineY, db, th.textSecondary.toColor(), statW, TRUE);
		}
		else if (entryOpen)
		{
			if (mk == "boss" && isVictoryLocallyDone(md) && (cTot == 0 || cClr >= cTot))
			{
				drawText(g_view.fontSmallBold, xStat, topLineY, "COMPLETE", th.stateClearedConfirmed.toColor(), statW, TRUE);
				drawText(g_view.fontMicro, xStat, botLineY, "FINAL HQ", th.textSecondary.toColor(), statW, TRUE);
			}
			else if (mk == "boss" && rt && rt->win)
			{
				char db[32];
				if (cTot > 0) std::snprintf(db, sizeof(db), "%d/%d done", cClr, cTot);
				else std::snprintf(db, sizeof(db), "FINAL HQ");
				drawText(g_view.fontSmallBold, xStat, topLineY, "GOAL READY", th.stateGreenStrong.toColor(), statW, TRUE);
				drawText(g_view.fontMicro, xStat, botLineY, db, th.textSecondary.toColor(), statW, TRUE);
			}
			else if (mk == "boss" && cTot == 0)
			{
				drawText(g_view.fontSmallBold, xStat, topLineY, "BOSS OPEN", th.stateYellow.toColor(), statW, TRUE);
				drawText(g_view.fontMicro, xStat, botLineY, "FINAL HQ", th.textSecondary.toColor(), statW, TRUE);
			}
			else
			{
				char db[32];
				std::snprintf(db, sizeof(db), "%d/%d done", cClr, cTot);
				drawText(g_view.fontSmallBold, xStat, topLineY, "0 READY", th.stateYellow.toColor(), statW, TRUE);
				drawText(g_view.fontMicro, xStat, botLineY, db, th.textSecondary.toColor(), statW, TRUE);
			}
		}
		else if (isMirror)
		{
			drawText(g_view.fontSmallBold, xStat, topLineY, "MIRROR", th.textSecondary.toColor(), statW, TRUE);
			drawText(g_view.fontMicro, xStat, botLineY, "SAME GEN", th.textMuted.toColor(), statW, TRUE);
		}
		else if (mk == "boss")
		{
			char mb[32], nb[32];
			std::snprintf(mb, sizeof(mb), "%d/%d MEDALS", static_cast<Int>(snap.medalsOwned.size()), snap.medalsRequired);
			std::snprintf(nb, sizeof(nb), "NEED %d", snap.medalsRequired);
			drawText(g_view.fontSmallBold, xStat, topLineY, mb, th.factionBoss.toColor(), statW, TRUE);
			drawText(g_view.fontMicro, xStat, botLineY, nb, th.textSecondary.toColor(), statW, TRUE);
		}
		else
		{
			drawText(g_view.fontSmallBold, xStat, topLineY, "LOCKED", th.stateRed.toColor(), statW, TRUE);
			drawText(g_view.fontMicro, xStat, botLineY, "NO ENTRY", th.textMuted.toColor(), statW, TRUE);
		}

		// 3 Big Zero Hour Gate Pills (OPEN | HOLD | WIN)
		Int xGates = xStat - gateBlockW - sc(16);
		const char* gLbls[3] = { "OPEN", "HOLD", "WIN" };
		Bool gOk[3] = { rt && rt->entryAllowed && rt->opening, rt && rt->entryAllowed && rt->hold, rt && rt->entryAllowed && rt->win };
		Int gH = (std::min)(rowH - 8, sc(40, 28));
		Int gY = sy + (rowH - gH) / 2;
		for (Int gi = 0; gi < 3; ++gi)
		{
			Int gx = xGates + gi * (gateChipW + gateGap);
			InspectTarget gt; gt.kind = INSPECT_GATE; gt.intArg = gi; gt.strArg = mk;
			Bool gHov = listBox.contains(mx, my) && isHovered(gx, gY, gateChipW, gH, mx, my);
			Bool gPin = (pinned == gt);
			if (gHov) hoveredTarget = gt;
			drawBevelBox(gx, gY, gateChipW, gH,
				(gHov || gPin) ? th.tabBgActive.toColor() : (gOk[gi] ? th.gatePassBg.toColor() : th.gateFailBg.toColor()),
				(gHov || gPin) ? th.panelBorderStrong.toColor() : (gOk[gi] ? th.stateGreenStrong.withAlpha(190) : th.stateRed.withAlpha(165)),
				gHov || gPin);
			drawStatusGlyph(gx + sc(14), gY + gH / 2, sc(5, 4), gOk[gi], gOk[gi] ? th.stateGreenStrong.toColor() : th.stateRed.toColor());
			drawText(g_view.fontMicro, gx + sc(26), centerTextY(g_view.fontMicro, gY, gH),
				gLbls[gi], (gHov || gPin) ? th.cornerTick.toColor() : th.textPrimary.toColor(), gateChipW - sc(30));
			if (sy + rowH > listBox.y && sy < listBox.y + listBox.h)
				pushHit(gx, gY, gateChipW, gH, HIT_INSPECT_TARGET, static_cast<Int>(INSPECT_GATE), mk, "", gi);
		}

		// Left: BIG 20px Bold Mission Name + visual r=7 camp/HQ tokens underneath
		Int xName = listBox.x + sc(18, 12);
		Int nameW = xGates - xName - sc(12, 8);
		Int namePadT = (rowH >= 56) ? sc(10, 6) : 4;
		drawText(g_view.fontBodyBold, xName, sy + namePadT, md.label,
			rowHov ? th.cornerTick.toColor() : (entryOpen ? th.textPrimary.toColor() : th.textSecondary.toColor()), nameW);

		Int dotX = xName + sc(9, 6);
		Int dotY = sy + rowH - ((rowH >= 56) ? sc(18, 12) : 11);
		for (size_t ci = 0; ci < md.camps.size(); ++ci)
		{
			if (dotX + sc(16) > xGates - sc(8)) break;
			std::string cst = effectiveCampState(md.camps[ci], nullptr, md.mapKey);
			drawToken(dotX, dotY, sc(7, 5), md.camps[ci].tier, cst, stateRgba(cst), FALSE);
			dotX += sc(24, 17);
		}
		if (md.camps.empty())
		{
			for (size_t bi = 0; bi < md.techBuildings.size(); ++bi)
			{
				if (dotX + sc(16) > xGates - sc(8)) break;
				std::string tst = effectiveTechBuildingState(md.techBuildings[bi], md, rt);
				drawTechBuildingMarker(dotX, dotY, sc(6, 4), tst, stateRgba(tst), FALSE);
				dotX += sc(20, 14);
			}
		}
		if ((md.mapKey != "boss" || md.camps.empty()) && dotX + sc(16) <= xGates - sc(6))
			drawHQMarker(dotX + sc(3), dotY, sc(7, 5), victoryRgba(md, rt).toColor());

		sy += rowH + rowGap;
	}
	g_view.overallListMaxScrollPx = (std::max)(0, (sy - startSy) - listBox.h + sc(4));
	if (g_view.overallListScrollPx > g_view.overallListMaxScrollPx)
		g_view.overallListScrollPx = g_view.overallListMaxScrollPx;
	drawScrollbar(listBox, g_view.overallListScrollPx, g_view.overallListMaxScrollPx, listBox.h);
	clearClip();

	// 2b) Prismatic divider + elevated pinned FINALE FOOTER CARD (General Leang)
	Int divY = matY + matH + sc(3, 2);
	drawPrismaticBar(body.x, divY, leftW, dividerH, FALSE, bossUnlockPulseAlpha());
	Int fcY = divY + dividerH + sc(3, 2);
	auto bMit = snap.maps.find("boss");
	if (bMit != snap.maps.end())
	{
		const MapData& bMd = bMit->second;
		const Int ownedM = static_cast<Int>(snap.medalsOwned.size());
		const Bool bEntry = ownedM >= snap.medalsRequired;
		const Bool bDone = isVictoryLocallyDone(bMd);
		const Bool bCoalWin = bMd.coalitionRoute.present ? bMd.coalitionRoute.win : FALSE;
		const Real pulseA = bEntry ? bossUnlockPulseAlpha() : 1.0f;
		Color fcBrd = bEntry
			? th.bossUnlockedGlow.withAlpha(static_cast<UnsignedByte>(220.0f * pulseA))
			: th.factionBoss.withAlpha(190);
		InspectTarget bt; bt.kind = INSPECT_BOSS_GATE; bt.strArg = "boss";
		Bool fcHov = isHovered(body.x, fcY, leftW, finaleCardH, mx, my);
		Bool fcPin = (pinned.kind == INSPECT_BOSS_GATE);
		if (fcHov) hoveredTarget = bt;
		drawBevelBox(body.x, fcY, leftW, finaleCardH, fcHov ? th.tabBgActive.toColor() : th.bossPanelTint.toColor(), fcBrd, fcHov || fcPin, FALSE);
		drawPrismaticBar(body.x, fcY, sc(5, 4), finaleCardH, TRUE, pulseA);
		pushHit(body.x, fcY, leftW, finaleCardH, HIT_INSPECT_TARGET, static_cast<Int>(INSPECT_BOSS_GATE), "boss");

		Int hx = body.x + sc(34, 24);
		Int hy = fcY + finaleCardH / 2;
		drawBossGateHex(hx, hy, sc(20, 14), ownedM, snap.medalsRequired, fcHov, fcPin);

		Int tx = body.x + sc(66, 48);
		const char* briefLbl = "BRIEFING >";
		Int btnW = (std::max)(sc(138, 102), measureTextW(g_view.fontMicroBold, briefLbl) + sc(28, 18));
		btnW = (std::min)(btnW, (std::max)(sc(126, 100), (leftW * 2) / 5));
		Int btnH = sc(38, 28);
		Int btnX = body.x + leftW - btnW - sc(14, 10);
		Int btnY = fcY + (finaleCardH - btnH) / 2;
		drawText(g_view.fontBodyBold, tx, fcY + sc(10, 6), "GENERAL LEANG  —  FINAL SHOWDOWN",
			bDone ? th.bossPrismStops[0].toColor() : (bEntry ? th.bossUnlockedGlow.toColor() : th.factionBoss.toColor()), btnX - tx - sc(12));

		char statusLine[96];
		Color stCol = th.factionBoss.toColor();
		if (bDone) { std::snprintf(statusLine, sizeof(statusLine), "VICTORY COMPLETE"); stCol = th.bossUnlockedGlow.toColor(); }
		else if (!bEntry) { std::snprintf(statusLine, sizeof(statusLine), "%d/%d MEDALS REQUIRED  •  ALL-IN-ONE COALITION", ownedM, snap.medalsRequired); }
		else if (bCoalWin) { std::snprintf(statusLine, sizeof(statusLine), "COALITION READY  •  ALL-IN-ONE FINALE"); stCol = th.stateGreenStrong.toColor(); }
		else { std::snprintf(statusLine, sizeof(statusLine), "ENTRY OPEN (UNDER-EQUIPPED)  •  ALL-IN-ONE COALITION"); stCol = th.stateYellow.toColor(); }
		drawText(g_view.fontSmallBold, tx, fcY + sc(34, 24), statusLine, stCol, btnX - tx - sc(12));

		// Unlocked faction chips
		Int fx = tx;
		const Int chipH = sc(16, 12);
		Int fy = fcY + finaleCardH - chipH - sc(10, 7);
		static const char* const kFNames[3] = { "USA", "CHN", "GLA" };
		const Color kFCols[3] = { th.factionUSA.toColor(), th.factionChina.toColor(), th.factionGLA.toColor() };
		for (Int fi = 0; fi < 3; ++fi)
		{
			const Bool fOk = TheArchipelagoState && TheArchipelagoState->hasUnlockedGeneralInFaction(fi);
			drawBevelBox(fx, fy, sc(42, 32), chipH, fOk ? kFCols[fi] : th.buttonDisabledBg.toColor(), fOk ? kFCols[fi] : th.panelBorder.withAlpha(80), FALSE, !fOk);
			drawTextEx(g_view.fontMicroBold, fx, centerTextY(g_view.fontMicroBold, fy, chipH), kFNames[fi],
				fOk ? GameMakeColor(10, 12, 18, 255) : th.textMuted.toColor(), sc(42, 32), TRUE, FALSE);
			fx += sc(48, 36);
		}

		drawPillButton(btnX, btnY, btnW, btnH, briefLbl, g_view.fontMicroBold,
			th.buttonBg.toColor(), th.buttonBgHover.toColor(), fcBrd, th.textPrimary.toColor(), mx, my, HIT_INSPECT_TARGET, static_cast<Int>(INSPECT_BOSS_GATE), "boss");
	}

	// 3) Right Column: Same Big Zero Hour Visual Inspector + 56px Action Bar
	Int ix = body.x + leftW + gap;
	drawPanel(ix, body.y, inspW, body.h, th.panelBg.toColor(), frameBorder, FALSE);
	Int iw = inspW - pad * 2;
	Int inspFootH = sc(56, 40);
	Int inspFootY = body.y + body.h - pad - inspFootH;

	RectI inspBox{ ix + pad, body.y + pad, iw, (std::max)(sc(120), inspFootY - sc(10) - (body.y + pad)) };
	g_view.lastOverallInspectorRect = inspBox;

	Bool useHover = hoveredTarget.valid() && (hoveredTarget != pinned) && !inspBox.contains(mx, my);
	const InspectTarget& activeDisp = useHover ? hoveredTarget : pinned;

	std::string focusMapKey = !activeDisp.strArg.empty() && snap.maps.find(activeDisp.strArg) != snap.maps.end()
		? activeDisp.strArg : g_view.selectedMap;

	Int dummyHintId = 0;
	std::string dummyHintLbl;
	drawUniversalInspectorDossier(inspBox, activeDisp, useHover, focusMapKey, mx, my, isOverlay,
		g_view.overallInspectorScrollPx, g_view.overallInspectorMaxScrollPx, dummyHintId, dummyHintLbl);

	const Bool isBossFocus = (focusMapKey == "boss");
	Int bw = (iw - sc(10)) / 2;
	if (!isBossFocus)
	{
		drawPillButton(ix + pad, inspFootY, bw, inspFootH, "OPEN MAP", g_view.fontBodyBold,
			th.buttonBg.toColor(), th.buttonBgHover.toColor(), th.panelBorderStrong.toColor(),
			th.textPrimary.toColor(), mx, my, HIT_INSPECT_MAP, 0, focusMapKey);
	}
	const Int rightBtnX = isBossFocus ? (ix + pad) : (ix + pad + bw + sc(10));
	const Int rightBtnW = isBossFocus ? iw : bw;

	auto fmit = snap.maps.find(focusMapKey);
	if (!isOverlay && fmit != snap.maps.end())
	{
		if (isBossFocus)
		{
			const Bool canLaunch = TheArchipelagoState && TheArchipelagoState->canEnterBossAsCoalition();
			const Bool bDone = isVictoryLocallyDone(fmit->second);
			const Bool bCoalWin = fmit->second.coalitionRoute.present ? fmit->second.coalitionRoute.win : FALSE;
			if (g_view.bossLaunchConfirmArmed && nowMs() >= g_view.bossLaunchConfirmArmedMs + 5000ULL)
				g_view.bossLaunchConfirmArmed = FALSE;
			const char* bLbl = !canLaunch ? "NEED MEDALS"
				: bDone ? "REPLAY FINALE"
				: bCoalWin ? "LAUNCH FINALE"
				: (g_view.bossLaunchConfirmArmed ? "CLICK AGAIN TO LAUNCH" : "LAUNCH (2-CLICK*)");
			Color bBg = (!bCoalWin && canLaunch && g_view.bossLaunchConfirmArmed) ? GameMakeColor(86, 58, 16, 220) : th.buttonLaunchBg.toColor();
			Color bBrd = (!bCoalWin && canLaunch && g_view.bossLaunchConfirmArmed) ? th.stateYellow.toColor() : th.stateGreenStrong.toColor();
			drawPillButton(rightBtnX, inspFootY, rightBtnW, inspFootH, bLbl, g_view.fontSmallBold,
				bBg, th.buttonLaunchHover.toColor(), bBrd,
				th.textPrimary.toColor(), mx, my, HIT_LAUNCH_MAP, 0, focusMapKey, "", canLaunch);
		}
		else
		{
			Bool canLaunch = TheArchipelagoState && TheArchipelagoState->canEnterChallengeMap(AsciiString(fmit->second.mapLeaf.c_str()));
			drawPillButton(rightBtnX, inspFootY, rightBtnW, inspFootH, "LAUNCH", g_view.fontBodyBold,
				th.buttonLaunchBg.toColor(), th.buttonLaunchHover.toColor(), th.stateGreenStrong.toColor(),
				th.textPrimary.toColor(), mx, my, HIT_LAUNCH_MAP, 0, focusMapKey, "", canLaunch);
		}
	}
	else
	{
		drawPillButton(rightBtnX, inspFootY, rightBtnW, inspFootH, "ITEMS", g_view.fontBodyBold,
			th.buttonBg.toColor(), th.buttonBgHover.toColor(), th.panelBorderStrong.toColor(),
			th.textPrimary.toColor(), mx, my, HIT_TAB, TAB_ITEMS);
	}
}

// -----------------------------------------------------------------------------
// Tab 1 — Standalone PopTracker Map + Zero Hour Visual Inspector (v6)
// -----------------------------------------------------------------------------
static Bool campMatchesFilter(const CampData& c, const std::string& effState, const std::string& mapKey = "")
{
	if (g_view.hideCleared && isClearedState(effState)) return FALSE;
	switch (g_view.mapFilter)
	{
		case FILTER_IN_LOGIC: return isInLogicState(effState);
		case FILTER_TIGHT:    return effState == "yellow";
		case FILTER_LOCKED:   return effState == "red";
		case FILTER_HINTED:
		{
			Int t, s, cf, rem, h;
			computeLiveCampCounts(c, t, s, cf, rem, h, mapKey);
			return h > 0;
		}
		default: return TRUE;
	}
}

static void drawMapIntelTab(const RectI& body, Int mx, Int my, Bool isOverlay)
{
	const LogicMapTheme& th = g_view.theme;
	const LogicMapSnapshot& snap = g_view.snap;
	auto mit = snap.maps.find(g_view.selectedMap);
	if (mit == snap.maps.end()) return;
	const MapData& md = mit->second;

	Int gap = sc(th.panelGapPx1080, 10);
	Int mainH = body.h;
	Int inspW = static_cast<Int>(body.w * th.inspectorWidthFraction);
	inspW = (std::max)(sc(440, 310), (std::min)(static_cast<Int>(body.w * 0.46f), inspW));
	Int leftW = body.w - inspW - gap;
	Bool simFrame = snap.whatIfActive || hasLocalWhatIf();
	Color frameBorder = simFrame ? th.whatIfBorder.toColor() : th.panelBorder.toColor();

	InspectTarget hoveredTarget;
	const InspectTarget& pinned = g_view.mapPinned;

	// ---- LEFT PANEL: 1 Big Map Switcher Bar + Huge Standalone Map + Clean Bottom Bar ----
	drawPanel(body.x, body.y, leftW, mainH, th.panelBg.toColor(), frameBorder, FALSE);
	Int pad = sc(12, 8);
	Int curY = body.y + pad;

	// Row 1: Prismatic Finale header when viewing Boss, else 7 Main Challenge Map Switcher Buttons
	constexpr Int kMapBarCount = 7;
	Int swH = sc(48, 34);
	if (g_view.selectedMap == "boss")
	{
		Int hx = body.x + pad;
		Int hw = leftW - pad * 2;
		drawBevelBox(hx, curY, hw, swH, th.bossPanelTint.toColor(), th.factionBoss.toColor(), TRUE, FALSE);
		drawPrismaticBar(hx, curY + swH - sc(3, 2), hw, sc(3, 2), FALSE);
		Int leftBadgeW = sc(142, 108);
		if (!isOverlay)
		{
			drawPillButton(hx + sc(8, 6), curY + sc(8, 5), leftBadgeW, swH - sc(16, 10), "<- 7 GENERALS", g_view.fontMicroBold,
				th.buttonBg.toColor(), th.buttonBgHover.toColor(), th.panelBorderStrong.toColor(), th.textPrimary.toColor(),
				mx, my, HIT_SELECT_MAP, 0, g_view.lastMainMapBeforeBoss.empty() ? "air_force" : g_view.lastMainMapBeforeBoss);
		}
		else
		{
			const char* liveLbl = "LIVE MISSION [F9]";
			leftBadgeW = (std::max)(leftBadgeW, measureTextW(g_view.fontMicroBold, liveLbl) + sc(22, 16));
			drawBevelBox(hx + sc(8, 6), curY + sc(8, 5), leftBadgeW, swH - sc(16, 10), GameMakeColor(24, 52, 38, 220), th.bossUnlockedGlow.toColor(), FALSE, FALSE);
			drawTextEx(g_view.fontMicroBold, hx + sc(8, 6), centerTextY(g_view.fontMicroBold, curY + sc(8, 5), swH - sc(16, 10)),
				liveLbl, th.bossUnlockedGlow.toColor(), leftBadgeW, TRUE, FALSE);
		}
		const Int titleX = hx + sc(8, 6) + leftBadgeW + sc(12, 8);
		const Int titleMaxW = (std::max)(40, hx + hw - sc(12, 8) - titleX);
		drawTextEx(g_view.fontHeading, titleX, centerTextY(g_view.fontHeading, curY, swH),
			"FINAL SHOWDOWN  —  GENERAL LEANG", th.factionBoss.toColor(), titleMaxW, TRUE, TRUE);
		curY += swH + sc(10);
	}
	else
	{
		g_view.lastMainMapBeforeBoss = g_view.selectedMap;
		Int swGap = sc(6, 3);
		Int swW = (leftW - pad * 2 - swGap * (kMapBarCount - 1)) / kMapBarCount;
		const char* mapBarNames[kMapBarCount] = { "AirForce", "Laser", "SuperWep", "Tank", "Nuke", "Stealth", "Toxin" };
		const char* mapBarShortNames[kMapBarCount] = { "Air", "Laser", "Super", "Tank", "Nuke", "Stealth", "Toxin" };
		const char* mapBarCodeNames[kMapBarCount] = { "AIR", "LASR", "SUPW", "TANK", "NUKE", "STLH", "TOXN" };
		const char* mapBarTinyNames[kMapBarCount] = { "AIR", "LAS", "SUP", "TNK", "NUK", "STL", "TOX" };
		for (Int i = 0; i < kMapBarCount; ++i)
		{
			std::string mk = kMapOrder[i];
			Bool sel = (mk == g_view.selectedMap);
			Bool isLive = isOverlay && (mk == g_view.liveMissionMapKey);
			auto it = snap.maps.find(mk);
			const RouteData* swRt = (it != snap.maps.end()) ? activeRouteForMap(it->second) : nullptr;
			Bool open = swRt ? swRt->entryAllowed : (it != snap.maps.end() && it->second.entryAllowed);
			Bool isMirror = (swRt && !swRt->legal && !g_view.selectedGeneral.empty());
			RGBA fc = factionRgbaForKey(mk);
			Int sx = body.x + pad + i * (swW + swGap);
			Bool hov = isHovered(sx, curY, swW, swH, mx, my);

			Color bg = sel ? th.tabBgActive.toColor()
				: (hov ? th.buttonBgHover.toColor() : (open ? th.buttonBg.toColor() : th.buttonDisabledBg.toColor()));
			Color brd = sel ? fc.toColor() : (hov ? th.panelBorderStrong.toColor() : (open ? th.panelBorder.toColor() : th.textMuted.withAlpha(75)));
			drawBevelBox(sx, curY, swW, swH, bg, brd, sel || hov, !open && !sel && !hov);
			if (sel)
				TheDisplay->drawFillRect(sx + 1, curY + swH - sc(4, 3), swW - 2, sc(3, 2), fc.toColor());

			Color dotCol = isMirror ? th.textMuted.toColor() : th.stateRed.toColor();
			if (!isMirror && it != snap.maps.end())
			{
				Int tot, clr, inl, yel, hnt;
				computeMapLiveStats(it->second, swRt, tot, clr, inl, yel, hnt);
				const Bool bossDone = (mk == "boss") && isVictoryLocallyDone(it->second) && (tot == 0 || clr >= tot);
				const Bool bossWinReady = (mk == "boss") && open && swRt && swRt->win;
				if (bossDone || (tot > 0 && clr >= tot && mk != "boss")) dotCol = th.stateClearedConfirmed.toColor();
				else if (inl > 0 || bossWinReady) dotCol = th.stateGreenStrong.toColor();
				else if (open) dotCol = th.stateYellow.toColor();
			}
			Int dotR = sc(5, 4);
			fillTierShape(sx + sc(11, 8), curY + swH / 2, dotR, "easy", dotCol);

			Bool ownedMedal = hasMedalOwned(mk);
			Int rightPad = ownedMedal ? sc(20, 14) : sc(6, 4);
			Int textX = sx + sc(18, 14);
			Int textW = (std::max)(20, sx + swW - rightPad - textX);
			std::string fullLbl = isLive ? ("*" + std::string(mapBarNames[i])) : std::string(mapBarNames[i]);
			std::string shortLbl = isLive ? ("*" + std::string(mapBarShortNames[i])) : std::string(mapBarShortNames[i]);
			std::string lbl = (measureTextW(g_view.fontSmallBold, fullLbl) <= textW) ? fullLbl : shortLbl;
			GameFont* tabLblFont = (measureTextW(g_view.fontSmallBold, lbl) <= textW) ? g_view.fontSmallBold : g_view.fontMicroBold;
			if (measureTextW(tabLblFont, lbl) > textW)
			{
				// Last tiers before ellipsizing: 4-letter emblem codes, then 3-letter codes at 600p.
				lbl = isLive ? ("*" + std::string(mapBarCodeNames[i])) : std::string(mapBarCodeNames[i]);
				tabLblFont = g_view.fontMicroBold;
				if (measureTextW(tabLblFont, lbl) > textW)
					lbl = isLive ? ("*" + std::string(mapBarTinyNames[i])) : std::string(mapBarTinyNames[i]);
			}
			Color tc = (sel || hov) ? th.cornerTick.toColor()
				: isMirror ? th.textMuted.toColor()
				: (open ? th.textPrimary.toColor() : th.textSecondary.toColor());
			drawText(tabLblFont, textX, centerTextY(tabLblFont, curY, swH),
				lbl, tc, textW, TRUE);

			if (ownedMedal)
				drawPentagram(sx + swW - sc(12, 8), curY + swH / 2, static_cast<Real>(sc(6, 4)), 1.6f * strokeUnit(), th.stateYellow.toColor());

			pushHit(sx, curY, swW, swH, HIT_SELECT_MAP, 0, mk);
		}
		curY += swH + sc(10);
	}

	// Bottom bar reserved height (38px): clean visual legend on left + compact filter/ECON toggles on right
	Int legH = sc(38, 28);
	Int availH = (std::max)(sc(160, 100), body.y + mainH - pad - legH - sc(8) - curY);
	Int availW = leftW - pad * 2;
	Real aspect = (md.worldHeight > 0) ? static_cast<Real>(md.worldWidth) / static_cast<Real>(md.worldHeight) : 1.0f;
	Int fitMapW = static_cast<Int>(availH * aspect);
	Bool usePortraitKey = (aspect < 0.95f && (availW - fitMapW) >= sc(200, 150) && g_view.zoom <= 1.02f);
	Int keyColW = usePortraitKey ? (std::min)(sc(210, 156), availW - fitMapW - sc(14)) : 0;

	RectI vp;
	vp.x = body.x + pad + keyColW;
	vp.y = curY;
	vp.w = availW - keyColW;
	vp.h = availH;
	g_view.lastMapViewport = vp;

	if (usePortraitKey)
		drawPortraitMapKey(body.x + pad, curY, keyColW - sc(8), vp.h, md);

	drawBevelBox(vp.x, vp.y, vp.w, vp.h, th.mapFrameBg.toColor(), th.panelBorder.toColor(), FALSE, TRUE);

	Int rulerPad = g_view.showMapGrid ? sc(18, 12) : sc(8, 4);
	RectI fitBounds{ vp.x + rulerPad, vp.y + rulerPad, (std::max)(40, vp.w - rulerPad - sc(8)), (std::max)(40, vp.h - rulerPad - sc(8)) };
	RectI mapR = fitAspectRect(fitBounds, md.worldWidth, md.worldHeight, g_view.zoom, g_view.panX, g_view.panY);

	pushHit(vp.x, vp.y, vp.w, vp.h, HIT_UNPIN_INSPECT);

	setClip(vp);
	if (isOverlay && g_view.showLiveRadar && g_view.selectedMap == g_view.liveMissionMapKey && TheRadar)
	{
		TheRadar->draw(mapR.x, mapR.y, mapR.w, mapR.h);
	}
	else if (const Image* img = getMapMappedImage(md))
	{
		TheDisplay->drawImage(img, mapR.x, mapR.y, mapR.x + mapR.w, mapR.y + mapR.h, 0xFFFFFFFF, Display::DRAW_IMAGE_ALPHA);
	}
	else
	{
		TheDisplay->drawFillRect(mapR.x, mapR.y, mapR.w, mapR.h, GameMakeColor(20, 30, 48, 255));
		drawText(g_view.fontBody, mapR.x + sc(16), mapR.y + mapR.h / 2, "Map texture missing: " + md.mappedImage, th.stateYellow.toColor(), mapR.w - sc(32), TRUE);
	}
	TheDisplay->drawOpenRect(mapR.x, mapR.y, mapR.w, mapR.h, 2.0f * strokeUnit(), th.panelBorderStrong.withAlpha(200));

	if (g_view.showMapGrid)
		drawRulerBandAndGrid(mapR, md);

	// Superweapons live Water Crossing Logic Boundary (check/X status makes it visibly part of AP logic!)
	if (md.waterBarrierY > 0)
	{
		const RouteData* wbRt = activeRouteForMap(md);
		Bool wbPassCamp = (wbRt && wbRt->hasWaterCrossCamp);
		Bool wbPassWin = (wbRt && wbRt->hasWaterCross);
		Color wbLineCol = wbPassCamp ? th.stateGreenStrong.toColor()
			: (wbPassWin ? th.stateYellow.toColor() : th.waterLine.toColor());
		Int dummyX, wy;
		worldToScreen(mapR, md.worldWidth, md.worldHeight, 0.0f, static_cast<Real>(md.waterBarrierY), dummyX, wy);
		if (wy > mapR.y)
			TheDisplay->drawFillRect(mapR.x, mapR.y, mapR.w, wy - mapR.y, th.waterTint.toColor());
		InspectTarget wbT;
		wbT.kind = INSPECT_WATER_BARRIER; wbT.strArg = md.mapKey;
		Bool wbHov = vp.contains(mx, my) && mx >= mapR.x && mx <= mapR.x + mapR.w && std::abs(my - wy) <= sc(14, 10);
		Bool wbPin = (pinned == wbT);
		if (wbHov) hoveredTarget = wbT;

		drawDashedLine(mapR.x, wy, mapR.x + mapR.w, wy, (wbHov || wbPin ? 5.5f : 4.5f) * strokeUnit(), GameMakeColor(6, 8, 12, 220), sc(12), sc(7));
		drawDashedLine(mapR.x, wy, mapR.x + mapR.w, wy, (wbHov || wbPin ? 3.0f : 2.2f) * strokeUnit(),
			(wbHov || wbPin) ? GameMakeColor(255, 255, 255, 250) : wbLineCol, sc(12), sc(7));
		{
			std::string wbTxt = (wbPassWin && !wbPassCamp) ? (th.waterBarrierLabel + " (BASE ONLY)") : th.waterBarrierLabel;
			Int glyphR = sc(5, 4);
			Int lblW = (std::min)(mapR.w - sc(16), glyphR * 2 + sc(26) + measureTextW(g_view.fontMicroBold, wbTxt));
			Int lblH = measureTextH(g_view.fontMicroBold) + sc(8);
			Int lx = mapR.x + sc(10);
			Int ly = wy - lblH - sc(6);
			if (vp.contains(mx, my) && isHovered(lx, ly, lblW, lblH, mx, my))
			{
				wbHov = TRUE;
				hoveredTarget = wbT;
			}
			Color wbBg = wbPassCamp ? th.gatePassBg.toColor()
				: (wbPassWin ? GameMakeColor(44, 34, 14, 210) : th.tagBg.toColor());
			drawBevelBox(lx, ly, lblW, lblH, wbBg,
				(wbHov || wbPin) ? GameMakeColor(255, 255, 255, 240) : wbLineCol, wbHov || wbPin);
			drawStatusGlyph(lx + sc(12), ly + lblH / 2, glyphR, wbPassCamp,
				wbPassCamp ? th.stateGreenStrong.toColor()
					: (wbPassWin ? th.stateYellow.toColor() : th.stateRed.toColor()));
			drawText(g_view.fontMicroBold, lx + sc(24), centerTextY(g_view.fontMicroBold, ly, lblH),
				wbTxt, (wbHov || wbPin) ? th.cornerTick.toColor() : wbLineCol, lblW - sc(28));
			pushHit(mapR.x, wy - sc(12), mapR.w, sc(24), HIT_INSPECT_TARGET, static_cast<Int>(INSPECT_WATER_BARRIER), md.mapKey);
			pushHit(lx, ly, lblW, lblH, HIT_INSPECT_TARGET, static_cast<Int>(INSPECT_WATER_BARRIER), md.mapKey);
		}
	}

	// Dynamic ECON layer (off by default for clean terrain; toggleable via ECON pill)
	if (g_view.showEconIcons)
	{
		auto git = g_view.geomExtras.find(md.mapKey);
		if (git != g_view.geomExtras.end())
		{
			const MapGeomExtras& ex = git->second;
			for (size_t bi = 0; bi < ex.bridges.size(); ++bi)
			{
				Int bx0, by0, bx1, by1;
				worldToScreen(mapR, md.worldWidth, md.worldHeight, ex.bridges[bi].x0, ex.bridges[bi].y0, bx0, by0);
				worldToScreen(mapR, md.worldWidth, md.worldHeight, ex.bridges[bi].x1, ex.bridges[bi].y1, bx1, by1);
				Int bmx = (bx0 + bx1) / 2, bmy = (by0 + by1) / 2;
				InspectTarget bt;
				bt.kind = INSPECT_BRIDGE; bt.intArg = static_cast<Int>(bi); bt.strArg = md.mapKey;
				Bool bHov = vp.contains(mx, my) && std::abs(mx - bmx) <= sc(14) && std::abs(my - bmy) <= sc(14);
				Bool bPin = (pinned == bt);
				if (bHov) hoveredTarget = bt;
				TheDisplay->drawLine(bx0, by0, bx1, by1, (bHov || bPin ? 5.0f : 3.0f) * strokeUnit(), GameMakeColor(6, 8, 12, 190));
				TheDisplay->drawLine(bx0, by0, bx1, by1, (bHov || bPin ? 2.6f : 1.6f) * strokeUnit(),
					(bHov || bPin) ? th.waterLine.toColor() : GameMakeColor(230, 212, 168, 210));
				if (vp.contains(bmx, bmy))
					pushHit(bmx - sc(14), bmy - sc(14), sc(28), sc(28), HIT_INSPECT_TARGET, static_cast<Int>(INSPECT_BRIDGE), md.mapKey, "", static_cast<Int>(bi));
			}
			Int econR = sc(9, 6);
			for (size_t si = 0; si < ex.supplyDocks.size(); ++si)
			{
				Int sxp, syp;
				worldToScreen(mapR, md.worldWidth, md.worldHeight, ex.supplyDocks[si].x, ex.supplyDocks[si].y, sxp, syp);
				InspectTarget dt;
				dt.kind = INSPECT_SUPPLY_DOCK; dt.intArg = static_cast<Int>(si); dt.strArg = md.mapKey;
				Bool dHov = vp.contains(mx, my) && std::abs(mx - sxp) <= sc(12) && std::abs(my - syp) <= sc(12);
				Bool dPin = (pinned == dt);
				if (dHov) hoveredTarget = dt;
				drawEconSupplyIcon(sxp, syp, econR, dHov, dPin);
				if (vp.contains(sxp, syp))
					pushHit(sxp - sc(12), syp - sc(12), sc(24), sc(24), HIT_INSPECT_TARGET, static_cast<Int>(INSPECT_SUPPLY_DOCK), md.mapKey, "", static_cast<Int>(si));
			}
			for (size_t oi = 0; oi < ex.oilDerricks.size(); ++oi)
			{
				Int oxp, oyp;
				worldToScreen(mapR, md.worldWidth, md.worldHeight, ex.oilDerricks[oi].x, ex.oilDerricks[oi].y, oxp, oyp);
				InspectTarget ot;
				ot.kind = INSPECT_OIL_DERRICK; ot.intArg = static_cast<Int>(oi); ot.strArg = md.mapKey;
				Bool oHov = vp.contains(mx, my) && std::abs(mx - oxp) <= sc(12) && std::abs(my - oyp) <= sc(12);
				Bool oPin = (pinned == ot);
				if (oHov) hoveredTarget = ot;
				drawEconOilIcon(oxp, oyp, econR, oHov, oPin);
				if (vp.contains(oxp, oyp))
					pushHit(oxp - sc(12), oyp - sc(12), sc(24), sc(24), HIT_INSPECT_TARGET, static_cast<Int>(INSPECT_OIL_DERRICK), md.mapKey, "", static_cast<Int>(oi));
			}
		}
	}

	// Pre-detect pinned & hovered camps for leash rings
	const CampData* pinnedCamp = nullptr;
	const CampData* hoveredCamp = nullptr;
	Int basePinR = sc(th.mapBaseRadiusPx1080, 12);
	Int selPinR = sc(th.mapSelectedRadiusPx1080, 16);

	for (size_t ci = 0; ci < md.camps.size(); ++ci)
	{
		const CampData& c = md.camps[ci];
		if (pinned.kind == INSPECT_CAMP && pinned.strArg2 == c.clusterKey) pinnedCamp = &c;
		Int cxp, cyp;
		worldToScreen(mapR, md.worldWidth, md.worldHeight, c.x, c.y, cxp, cyp);
		if (vp.contains(mx, my))
		{
			Int dx = mx - cxp, dy = my - cyp;
			if (dx * dx + dy * dy <= (selPinR + sc(8)) * (selPinR + sc(8)))
				hoveredCamp = &c;
		}
	}

	// Leash rings automatically draw on pinned/hovered camp (zero toggle button clutter!)
	if (g_view.showLeashRings)
	{
		Real pxPerWorldX = static_cast<Real>(mapR.w) / static_cast<Real>(md.worldWidth);
		Real pxPerWorldY = static_cast<Real>(mapR.h) / static_cast<Real>(md.worldHeight);
		const CampData* ringTargets[2] = { pinnedCamp, (hoveredCamp && hoveredCamp != pinnedCamp) ? hoveredCamp : nullptr };
		for (Int ri = 0; ri < 2; ++ri)
		{
			const CampData* rc = ringTargets[ri];
			if (!rc) continue;
			Int cxp, cyp;
			worldToScreen(mapR, md.worldWidth, md.worldHeight, rc->x, rc->y, cxp, cyp);
			Bool isPri = (ri == 0);
			if (rc->maxChaseRadius > 1.0f)
				drawPolyOutline(cxp, cyp, rc->maxChaseRadius * pxPerWorldX, rc->maxChaseRadius * pxPerWorldY,
					th.ringSegments, 0.0f, isPri ? 1.5f : 1.0f, th.ringChase.withAlpha(isPri ? th.ringChase.a : 80), TRUE);
			if (rc->defendRadius > 1.0f)
				drawPolyOutline(cxp, cyp, rc->defendRadius * pxPerWorldX, rc->defendRadius * pxPerWorldY,
					th.ringSegments, 0.12f, isPri ? 2.0f : 1.2f, th.ringDefend.withAlpha(isPri ? th.ringDefend.a : 110), TRUE);
			if (rc->radius > 1.0f)
				drawPolyOutline(cxp, cyp, rc->radius * pxPerWorldX, rc->radius * pxPerWorldY,
					th.ringSegments, 0.0f, isPri ? 1.8f : 1.0f, th.ringSpawn.withAlpha(isPri ? th.ringSpawn.a : 120), FALSE);
		}
	}

	// HUGE Interactive Player Start [P] (40x28) & Enemy HQ Diamond (r=24)
	{
		Int px, py, ex, ey;
		worldToScreen(mapR, md.worldWidth, md.worldHeight, md.playerStartX, md.playerStartY, px, py);
		worldToScreen(mapR, md.worldWidth, md.worldHeight, md.enemyBaseX, md.enemyBaseY, ex, ey);

		Int pw = sc(38, 26), ph = sc(38, 26);
		InspectTarget psT; psT.kind = INSPECT_PLAYER_START; psT.strArg = md.mapKey;
		Bool psHov = vp.contains(mx, my) && (mx - px) * (mx - px) + (my - py) * (my - py) <= (pw / 2 + sc(8)) * (pw / 2 + sc(8));
		Bool psPin = (pinned == psT);
		if (psHov) hoveredTarget = psT;
		drawPlayerMarker(px, py, pw, ph, g_view.fontBodyBold);
		if (psPin || psHov)
			drawReticle(px, py, sc(29, 19), sc(8, 5));
		if (vp.contains(px, py))
			pushHit(px - pw / 2 - sc(8), py - ph / 2 - sc(8), pw + sc(16), ph + sc(16), HIT_INSPECT_TARGET, static_cast<Int>(INSPECT_PLAYER_START), md.mapKey);

		Int hqR = sc(24, 16);
		InspectTarget hqT; hqT.kind = INSPECT_ENEMY_HQ; hqT.strArg = md.mapKey;
		Bool hqHov = vp.contains(mx, my) && (mx - ex) * (mx - ex) + (my - ey) * (my - ey) <= (hqR + sc(10)) * (hqR + sc(10));
		Bool hqPin = (pinned == hqT);
		if (hqHov) hoveredTarget = hqT;
		RGBA vCol = victoryRgba(md, activeRouteForMap(md));
		if (md.victoryHint.present && !isVictoryLocallyDone(md))
			drawHintRing(ex, ey, hqR, hintRgba(md.victoryHint.flags).toColor());
		drawHQMarker(ex, ey, hqPin ? hqR + sc(3) : hqR, vCol.toColor());
		if (md.victoryHint.present && !isVictoryLocallyDone(md))
			drawHintBadge(ex, ey, hqR, hintRgba(md.victoryHint.flags).toColor(), g_view.fontMicro);
		if (hqPin || hqHov)
			drawReticle(ex, ey, hqR + sc(12, 8), sc(8, 5));
		if (vp.contains(ex, ey))
			pushHit(ex - hqR - sc(10), ey - hqR - sc(10), (hqR + sc(10)) * 2, (hqR + sc(10)) * 2, HIT_INSPECT_TARGET, static_cast<Int>(INSPECT_ENEMY_HQ), md.mapKey);
	}

	// Tech Building Capture Markers (vector diamond beacons)
	{
		const RouteData* tbRt = activeRouteForMap(md);
		Int tbR = sc(12, 8);
		for (size_t bi = 0; bi < md.techBuildings.size(); ++bi)
		{
			const TechBuildingData& tb = md.techBuildings[bi];
			if (!tb.hasPosition) continue;
			Int txp, typ;
			worldToScreen(mapR, md.worldWidth, md.worldHeight, tb.x, tb.y, txp, typ);
			std::string tst = effectiveTechBuildingState(tb, md, tbRt);
			Bool tbDone = isTechBuildingLocallyDone(tb);
			Bool tbMatch = TRUE;
			if (g_view.hideCleared && tbDone) tbMatch = FALSE;
			else if (g_view.mapFilter == FILTER_IN_LOGIC) tbMatch = isInLogicState(tst);
			else if (g_view.mapFilter == FILTER_TIGHT) tbMatch = (tst == "yellow");
			else if (g_view.mapFilter == FILTER_LOCKED) tbMatch = (tst == "red");
			else if (g_view.mapFilter == FILTER_HINTED) tbMatch = !tbDone && tb.hint.present;

			InspectTarget tbT;
			tbT.kind = INSPECT_TECH_BUILDING;
			tbT.strArg = md.mapKey;
			tbT.strArg2 = tb.buildingKey;
			Bool tbHov = vp.contains(mx, my) && (mx - txp) * (mx - txp) + (my - typ) * (my - typ) <= (tbR + sc(7)) * (tbR + sc(7));
			Bool tbPin = (pinned == tbT);
			if (tbHov) hoveredTarget = tbT;

			Real am = tbMatch ? 1.0f : 0.28f;
			RGBA tbCol = stateRgba(tst);
			if (tbMatch && tb.hint.present && !tbDone)
				drawHintRing(txp, typ, tbR, hintRgba(tb.hint.flags).toColor());
			drawTechBuildingMarker(txp, typ, tbPin ? tbR + sc(2) : (tbHov ? tbR + sc(1) : tbR), tst, tbCol, tbPin || tbHov, am);
			if (tbMatch && tb.hint.present && !tbDone)
				drawHintBadge(txp, typ, tbR, hintRgba(tb.hint.flags).toColor(), g_view.fontMicro);
			if (tbPin || tbHov)
				drawReticle(txp, typ, tbR + sc(9, 6), sc(5, 3));
			if (tbMatch && (th.showLabelsOnMap || tbPin || tbHov))
			{
				Int lw = (std::min)(sc(240), measureTextW(g_view.fontMicroBold, tb.label) + sc(18));
				Int lh = measureTextH(g_view.fontMicroBold) + sc(6);
				Int lx = txp - lw / 2;
				if (lx < vp.x + 4) lx = vp.x + 4;
				if (lx + lw > vp.x + vp.w - 4) lx = vp.x + vp.w - lw - 4;
				Int ly = (typ + tbR + sc(6) + lh < vp.y + vp.h - sc(4)) ? (typ + tbR + sc(6)) : (typ - tbR - lh - sc(6));
				drawBevelBox(lx, ly, lw, lh, th.tagBg.toColor(), th.panelBorderStrong.toColor(), FALSE, FALSE, tbCol.toColor());
				drawText(g_view.fontMicroBold, lx + sc(9), centerTextY(g_view.fontMicroBold, ly, lh), tb.label, th.textPrimary.toColor(), lw - sc(14));
			}
			if (vp.contains(txp, typ))
			{
				Int hr = tbR + sc(6);
				pushHit(txp - hr, typ - hr, hr * 2, hr * 2, HIT_INSPECT_TARGET, static_cast<Int>(INSPECT_TECH_BUILDING), md.mapKey, tb.buildingKey);
			}
		}
	}

	// HUGE Camp Enamel Tokens (r=21 / 27) + big 8px pips + crisp callout on hover/pin
	for (size_t ci = 0; ci < md.camps.size(); ++ci)
	{
		const CampData& cd = md.camps[ci];
		const CampPairState* ps = activePairStateForCamp(cd, md.mapKey);
		const std::vector<UnitCheckData>& activeUnits = (ps && !ps->units.empty()) ? ps->units : cd.units;
		std::string st = effectiveCampState(cd, nullptr, md.mapKey);
		Bool matches = campMatchesFilter(cd, st, md.mapKey);
		Int cxp, cyp;
		worldToScreen(mapR, md.worldWidth, md.worldHeight, cd.x, cd.y, cxp, cyp);
		Bool isPin = (pinnedCamp == &cd);
		Bool isHov = (hoveredCamp == &cd);
		if (isHov)
		{
			hoveredTarget.kind = INSPECT_CAMP;
			hoveredTarget.intArg = 0;
			hoveredTarget.strArg = md.mapKey;
			hoveredTarget.strArg2 = cd.clusterKey;
		}
		Int pr = isPin ? selPinR : (isHov ? basePinR + sc(3) : basePinR);

		Int tot, sav, conf, rem, hnt;
		computeLiveCampCounts(cd, tot, sav, conf, rem, hnt, md.mapKey);
		Int campHintFlags = cd.hintFlags;
		if (cd.checkMode == "per_camp")
		{
			const HintData& ch = ps ? ps->clearHint : cd.clearHint;
			if (ch.present) campHintFlags = ch.flags;
		}

		RGBA scCol = stateRgba(st);
		Bool cleared = isClearedState(st);
		Bool locked = (st == "red");
		Real am = matches ? 1.0f : 0.28f;

		if (matches && cd.simFlipped)
			drawFlipRing(cxp, cyp, pr);
		if (matches && hnt > 0 && !cleared)
			drawHintRing(cxp, cyp, pr, hintRgba(campHintFlags).toColor());

		Int frr = drawToken(cxp, cyp, pr, cd.tier, st, scCol, isPin || isHov, am);

		if (!cleared && matches)
		{
			char remTxt[8];
			std::snprintf(remTxt, sizeof(remTxt), "%d", rem);
			drawTokenGlyph(cxp, cyp, frr, remTxt, g_view.fontBodyBold,
				locked ? scCol.toColor() : th.pinGlyph.toColor());
		}

		if (matches && hnt > 0 && !cleared)
			drawHintBadge(cxp, cyp, frr, hintRgba(campHintFlags).toColor(), g_view.fontMicro);

		Int belowY = cyp + frr + sc(7);
		const Int clampL = (std::max)(vp.x, mapR.x);
		const Int clampR = (std::min)(vp.x + vp.w, mapR.x + mapR.w);
		const Int clampT = (std::max)(vp.y, mapR.y);
		const Int clampB = (std::min)(vp.y + vp.h, mapR.y + mapR.h);
		if (matches && th.showUnitPipsOnMap && tot > 0 && !cleared)
		{
			// Defender strip: one segment per real defender (per_camp = fused block + a single check box)
			const Bool perCampMode = (cd.checkMode == "per_camp");
			Int defN = static_cast<Int>(activeUnits.size());
			if (defN <= 0) defN = tot;
			Int stripW, stripHt;
			countStripSize(defN, tot, perCampMode, stripW, stripHt);
			// keep the strip inside the rendered map frame: slide sideways at the edges, flip above the token at the bottom
			const Int stripCx = (std::max)(clampL + stripW / 2 + 2, (std::min)(clampR - stripW / 2 - 2, cxp));
			const Bool flipAbove = (belowY + stripHt > clampB - 3) && (cyp - frr - sc(7) - stripHt > clampT + 2);
			const Int stripTop = flipAbove ? (cyp - frr - sc(7) - stripHt) : belowY;
			const Int stripH = drawCountStrip(stripCx, stripTop, defN, tot, conf, (std::max)(0, sav - conf),
				perCampMode, countChipRemColor(st, scCol), (st == "red") ? GameMakeColor(238, 96, 92, 255) : scCol.toColor());
			if (!flipAbove)
				belowY += stripH + sc(4);
		}

		if (isPin)
			drawReticle(cxp, cyp, frr + sc(15, 9), sc(8, 5));
		else if (isHov)
			drawReticle(cxp, cyp, frr + sc(12, 7), sc(6, 4));

		if (matches && (th.showLabelsOnMap || isPin || isHov))
		{
			std::string lbl = cd.displayName;
			Int lw = (std::min)(sc(280), measureTextW(g_view.fontSmallBold, lbl) + sc(22));
			Int lh = measureTextH(g_view.fontSmallBold) + sc(8);
			const auto clampBoxX = [&](Int rawX) -> Int {
				return (std::max)(clampL + 4, (std::min)(clampR - lw - 4, rawX));
			};
			const auto overlapsNeighborCamp = [&](Int bx, Int by) -> Bool {
				for (size_t oci = 0; oci < md.camps.size(); ++oci)
				{
					if (oci == ci) continue;
					const CampData& oc = md.camps[oci];
					Int ocx, ocy;
					worldToScreen(mapR, md.worldWidth, md.worldHeight, oc.x, oc.y, ocx, ocy);
					const CampPairState* ops = activePairStateForCamp(oc, md.mapKey);
					const std::vector<UnitCheckData>& oUnits = (ops && !ops->units.empty()) ? ops->units : oc.units;
					Int oTot, oSav, oConf, oRem, oHnt;
					computeLiveCampCounts(oc, oTot, oSav, oConf, oRem, oHnt, md.mapKey);
					Int oDefN = static_cast<Int>(oUnits.size());
					if (oDefN <= 0) oDefN = (std::max)(1, oTot);
					Int oStripW = 0, oStripH = 0;
					if (th.showUnitPipsOnMap && oTot > 0)
						countStripSize(oDefN, oTot, oc.checkMode == "per_camp", oStripW, oStripH);
					const Int halfW = (std::max)(basePinR + 2, oStripW / 2 + 2);
					const Int topY = ocy - basePinR - 2;
					const Int botY = ocy + basePinR + (oStripH > 0 ? (sc(7) + oStripH + 2) : 2);
					if (ocx + halfW >= bx && ocx - halfW <= bx + lw && botY >= by && topY <= by + lh)
						return TRUE;
				}
				return FALSE;
			};

			Int lx = clampBoxX(cxp - lw / 2);
			Int lyBelow = belowY + sc(3);
			Int lyAbove = cyp - frr - lh - sc(12);
			const Int candidates[5][2] = {
				{ lx, lyBelow },
				{ clampBoxX(cxp - lw + frr), lyBelow },
				{ cxp + frr + sc(10, 6), (std::max)(clampT + 4, (std::min)(clampB - lh - 4, cyp - lh / 2)) },
				{ cxp - frr - sc(10, 6) - lw, (std::max)(clampT + 4, (std::min)(clampB - lh - 4, cyp - lh / 2)) },
				{ lx, lyAbove },
			};
			Int chosenX = lx;
			Int chosenY = (lyBelow + lh < clampB - sc(4)) ? lyBelow : (std::max)(clampT + 4, lyAbove);
			for (Int ciCand = 0; ciCand < 5; ++ciCand)
			{
				const Int cxCand = candidates[ciCand][0];
				const Int cyCand = candidates[ciCand][1];
				if (cxCand < clampL + 3 || cxCand + lw > clampR - 3) continue;
				if (cyCand < clampT + 3 || cyCand + lh > clampB - 3) continue;
				if (!overlapsNeighborCamp(cxCand, cyCand))
				{
					chosenX = cxCand;
					chosenY = cyCand;
					break;
				}
			}
			drawBevelBox(chosenX, chosenY, lw, lh, th.tagBg.toColor(), th.panelBorderStrong.toColor(), FALSE, FALSE, scCol.toColor());
			drawText(g_view.fontSmallBold, chosenX + sc(12), centerTextY(g_view.fontSmallBold, chosenY, lh), lbl, th.textPrimary.toColor(), lw - sc(18));
		}

		if (vp.contains(cxp, cyp))
		{
			Int hr = pr + sc(8);
			pushHit(cxp - hr, cyp - hr, hr * 2, hr * 2, HIT_INSPECT_TARGET, static_cast<Int>(INSPECT_CAMP), md.mapKey, cd.clusterKey);
		}
	}

	clearClip();

	// Clean Bottom Strip (38px): visual legend on left + compact interactive toggles on right
	{
		Int legY = body.y + mainH - pad - legH;
		Int legCy = legY + legH / 2;
		Int btnH = (std::max)(sc(32, 24), measureTextH(g_view.fontMicro) + sc(10, 6));
		if (btnH > legH) btnH = legH;
		Int btnY = legY + (legH - btnH) / 2;

		Int rx = body.x + leftW - pad;
		// Economy icons toggle
		Int econW = (std::max)(sc(102, 74), measureTextW(g_view.fontMicro, "ECONOMY") + sc(20, 14));
		rx -= econW;
		drawPillButton(rx, btnY, econW, btnH, "ECONOMY", g_view.fontMicro,
			g_view.showEconIcons ? th.tabBgActive.toColor() : th.buttonBg.toColor(), th.buttonBgHover.toColor(),
			g_view.showEconIcons ? th.stateYellow.toColor() : th.panelBorder.toColor(),
			g_view.showEconIcons ? th.cornerTick.toColor() : th.textSecondary.toColor(), mx, my, HIT_TOGGLE_ECON);
		rx -= sc(8, 5);

		// Compact Filter Cycle pill (keeps "FILTER:" prefix in every state)
		const char* flShort[5] = { "FILTER: ALL", "FILTER: IN LOGIC", "FILTER: HARD", "FILTER: LOCKED", "FILTER: HINTED" };
		std::string flLbl = flShort[static_cast<Int>(g_view.mapFilter)];
		Bool filtered = (g_view.mapFilter != FILTER_ALL);
		Int flW = (std::max)(sc(126, 92), measureTextW(g_view.fontMicro, flLbl) + sc(22, 14));
		rx -= flW;
		drawPillButton(rx, btnY, flW, btnH, flLbl, g_view.fontMicro,
			filtered ? th.tabBgActive.toColor() : th.buttonBg.toColor(), th.buttonBgHover.toColor(),
			filtered ? th.panelBorderStrong.toColor() : th.panelBorder.toColor(),
			filtered ? th.cornerTick.toColor() : th.textPrimary.toColor(), mx, my, HIT_CYCLE_FILTER);
		rx -= sc(8, 5);

		// Conditional zoom reset (ONLY when zoomed in!)
		if (g_view.zoom > 1.02f)
		{
			Int zw = (std::max)(sc(96, 68), measureTextW(g_view.fontMicro, "RESET ZOOM") + sc(18, 12));
			rx -= zw;
			drawPillButton(rx, btnY, zw, btnH, "RESET ZOOM", g_view.fontMicro,
				th.buttonBg.toColor(), th.buttonBgHover.toColor(), th.panelBorderStrong.toColor(),
				th.textPrimary.toColor(), mx, my, HIT_RESET_VIEW);
			rx -= sc(8, 5);
		}

		// Conditional Live Radar + HUD Minimap Dots toggles (F9 overlay on live map only)
		if (isOverlay && g_view.selectedMap == g_view.liveMissionMapKey && TheRadar)
		{
			const char* lrLbl = g_view.showLiveRadar ? "RADAR" : "PREVIEW";
			Int lrw = (std::max)(sc(88, 60), measureTextW(g_view.fontMicro, lrLbl) + sc(22, 14));
			rx -= lrw;
			drawPillButton(rx, btnY, lrw, btnH, lrLbl, g_view.fontMicro,
				g_view.showLiveRadar ? th.buttonLaunchBg.toColor() : th.buttonBg.toColor(), th.buttonBgHover.toColor(),
				g_view.showLiveRadar ? th.stateGreenStrong.toColor() : th.panelBorder.toColor(),
				th.textPrimary.toColor(), mx, my, HIT_TOGGLE_LIVE_RADAR);
			rx -= sc(8, 5);

			const char* dcLbl = g_view.radarLogicColors ? "COLORS: LOGIC" : "COLORS: FACTION";
			Int dcw = (std::max)(sc(132, 92), measureTextW(g_view.fontMicro, dcLbl) + sc(22, 14));
			rx -= dcw;
			drawPillButton(rx, btnY, dcw, btnH, dcLbl, g_view.fontMicro,
				g_view.radarLogicColors ? th.tabBgActive.toColor() : th.buttonBg.toColor(), th.buttonBgHover.toColor(),
				g_view.radarLogicColors ? th.stateGreenStrong.toColor() : th.panelBorder.toColor(),
				g_view.radarLogicColors ? th.cornerTick.toColor() : th.textPrimary.toColor(), mx, my, HIT_TOGGLE_RADAR_COLORS);
			rx -= sc(8, 5);
		}

		// Left visual token legend (only when portrait key is NOT already displayed)
		if (!usePortraitKey)
		{
			Int lx = body.x + pad + sc(4);
			Int legR = sc(7, 5);
			Bool legStopped = FALSE;
			auto drawLegToken = [&](const char* txt, const char* tier, const char* st, RGBA col) {
				if (legStopped) return;
				Int tw = measureTextW(g_view.fontMicro, txt);
				if (lx + legR * 2 + sc(12) + tw > rx) { legStopped = TRUE; return; }
				drawToken(lx + legR + sc(3), legCy, legR, tier, st, col, FALSE);
				lx += legR * 2 + sc(12);
				drawText(g_view.fontMicro, lx, centerTextY(g_view.fontMicro, legY, legH), txt, th.textSecondary.toColor());
				lx += tw + sc(13);
			};
			drawLegToken("In Logic", "easy", "green_strong", th.stateGreenStrong);
			drawLegToken("Hard Logic", "easy", "yellow", th.stateYellow);
			drawLegToken("Locked", "easy", "red", th.stateRed);
			drawLegToken("Done", "easy", "cleared_confirmed", th.stateClearedConfirmed);
			RGBA neut{ 196, 206, 222, 255 };
			drawLegToken("Easy", "easy", "green", neut);
			drawLegToken("Med", "medium", "green", neut);
			drawLegToken("Hard", "hard", "green", neut);
			if (!legStopped)
			{
				Int tw = measureTextW(g_view.fontMicro, "Base");
				if (lx + legR * 2 + sc(12) + tw <= rx)
				{
					drawPlayerMarker(lx + legR + sc(3), legCy, legR * 2 + sc(2), legR * 2 + sc(2), g_view.fontTag);
					lx += legR * 2 + sc(12);
					drawText(g_view.fontMicro, lx, centerTextY(g_view.fontMicro, legY, legH), "Base", th.playerMarker.toColor());
					lx += tw + sc(13);
				}
				else
					legStopped = TRUE;
			}
			if (!legStopped)
			{
				Int tw = measureTextW(g_view.fontMicro, "HQ");
				if (lx + legR * 2 + sc(12) + tw <= rx)
				{
					drawHQMarker(lx + legR + sc(3), legCy, legR + sc(1), th.stateRed.toColor());
					lx += legR * 2 + sc(12);
					drawText(g_view.fontMicro, lx, centerTextY(g_view.fontMicro, legY, legH), "HQ", th.textSecondary.toColor());
					lx += tw + sc(13);
					// Progress chip legend ("3/8" + segmented bar = units done) -- only when there is room (never evicts Base / HQ)
					Int cw, chh;
					countStripSize(5, 1, FALSE, cw, chh);
					Int utw = measureTextW(g_view.fontMicro, "Defenders");
					if (chh <= legH && lx + cw + sc(8) + utw <= rx)
					{
						drawCountStrip(lx + cw / 2, legCy - chh / 2, 5, 1, 2, 1, FALSE, countChipRemColor("green_strong", th.stateGreenStrong), th.stateGreenStrong.toColor());
						lx += cw + sc(8);
						drawText(g_view.fontMicro, lx, centerTextY(g_view.fontMicro, legY, legH), "Defenders", th.textSecondary.toColor());
					}
				}
			}
		}
	}

	// ---- RIGHT PANEL: 122px Mission & Gate Selector + Visual Dossier + 56px Zero Hour Action Bar ----
	Int ix = body.x + leftW + gap;
	drawPanel(ix, body.y, inspW, mainH, th.panelBg.toColor(), frameBorder, FALSE);
	Int iy = body.y + pad;
	Int iw = inspW - pad * 2;

	Int readyBadgeH = (std::max)(sc(30, 22), measureTextH(g_view.fontMicroBold) + sc(10, 6));
	Int readyMinH = sc(10) + readyBadgeH + sc(10, 6) + (measureTextH(g_view.fontSmallBold) + measureTextH(g_view.fontMicro) + sc(10, 6)) + sc(10, 6);
	Int readyH = (std::max)(sc(110, 84), readyMinH);
	drawInteractiveReadinessCard(ix + pad, iy, iw, readyH, md, mx, my, hoveredTarget, pinned);
	iy += readyH + sc(10);

	Int footH = sc(48, 36);
	Int footY = body.y + mainH - pad - footH;
	RectI inspBox{ ix + pad, iy, iw, (std::max)(sc(120, 80), footY - sc(10) - iy) };
	g_view.lastInspectorRect = inspBox;

	Bool useHover = hoveredTarget.valid() && (hoveredTarget != pinned) && !inspBox.contains(mx, my);
	const InspectTarget& activeDisp = useHover ? hoveredTarget : pinned;

	Int nextHintableLocId = 0;
	std::string hintBaseLabel = "HINT";
	drawUniversalInspectorDossier(inspBox, activeDisp, useHover, md.mapKey, mx, my, isOverlay,
		g_view.inspectorScrollPx, g_view.inspectorMaxScrollPx, nextHintableLocId, hintBaseLabel);

	// Bottom Zero Hour Action Bar (hide dead Hint button when hints aren't available/configured!)
	Bool showHintBtn = (nextHintableLocId > 0 && snap.loadedFromBridge
		&& (snap.hintCost > 0 || snap.hintPoints > 0));
	Bool confirmingHint = (showHintBtn
		&& g_view.pendingHintConfirmLocId == nextHintableLocId
		&& nowMs() < g_view.pendingHintConfirmExpiryMs);
	Bool canAffordHint = (showHintBtn && (snap.hintCost == 0 || snap.hintPoints >= snap.hintCost));
	char hLbl[48];
	if (confirmingHint) std::snprintf(hLbl, sizeof(hLbl), "CONFIRM?");
	else if (snap.hintCost > 0 && !canAffordHint) std::snprintf(hLbl, sizeof(hLbl), "HINT %d/%d", snap.hintPoints, snap.hintCost);
	else if (snap.hintCost > 0) std::snprintf(hLbl, sizeof(hLbl), "HINT (%d)", snap.hintCost);
	else std::snprintf(hLbl, sizeof(hLbl), "HINT");

	Bool hasLiveLocTarget = isOverlay && g_view.selectedMap == g_view.liveMissionMapKey
		&& (pinned.kind == INSPECT_CAMP || pinned.kind == INSPECT_ENEMY_HQ
			|| pinned.kind == INSPECT_PLAYER_START || pinned.kind == INSPECT_TECH_BUILDING);
	if (hasLiveLocTarget)
	{
		if (showHintBtn)
		{
			Int bw = (iw - sc(16)) / 3;
			drawPillButton(ix + pad, footY, bw, footH, hLbl, g_view.fontSmallBold,
				confirmingHint ? th.whatIfAddBg.toColor() : th.buttonBg.toColor(), th.buttonBgHover.toColor(),
				th.hintProgression.toColor(), th.hintProgression.toColor(), mx, my,
				HIT_HINT_REQUEST, nextHintableLocId, "", "", canAffordHint);
			drawPillButton(ix + pad + bw + sc(8), footY, bw, footH, "PING", g_view.fontBodyBold,
				th.buttonBg.toColor(), th.buttonBgHover.toColor(), th.waterLine.toColor(),
				th.textPrimary.toColor(), mx, my, HIT_PING_RADAR);
			drawPillButton(ix + pad + (bw + sc(8)) * 2, footY, bw, footH, "JUMP", g_view.fontBodyBold,
				th.buttonLaunchBg.toColor(), th.buttonLaunchHover.toColor(), th.stateGreenStrong.toColor(),
				th.textPrimary.toColor(), mx, my, HIT_JUMP_CAMERA);
		}
		else
		{
			Int bw = (iw - sc(10)) / 2;
			drawPillButton(ix + pad, footY, bw, footH, "PING RADAR", g_view.fontBodyBold,
				th.buttonBg.toColor(), th.buttonBgHover.toColor(), th.waterLine.toColor(),
				th.textPrimary.toColor(), mx, my, HIT_PING_RADAR);
			drawPillButton(ix + pad + bw + sc(10), footY, bw, footH, "JUMP CAMERA", g_view.fontBodyBold,
				th.buttonLaunchBg.toColor(), th.buttonLaunchHover.toColor(), th.stateGreenStrong.toColor(),
				th.textPrimary.toColor(), mx, my, HIT_JUMP_CAMERA);
		}
	}
	else if (!isOverlay)
	{
		if (md.mapKey == "boss")
		{
			const Bool canLaunch = TheArchipelagoState && TheArchipelagoState->canEnterBossAsCoalition();
			const Bool bDone = isVictoryLocallyDone(md);
			const Bool bCoalWin = md.coalitionRoute.present ? md.coalitionRoute.win : FALSE;
			if (g_view.bossLaunchConfirmArmed && nowMs() >= g_view.bossLaunchConfirmArmedMs + 5000ULL)
				g_view.bossLaunchConfirmArmed = FALSE;
			const char* bLbl = !canLaunch ? "NEED MEDALS"
				: bDone ? "REPLAY FINALE"
				: bCoalWin ? "LAUNCH FINALE"
				: (g_view.bossLaunchConfirmArmed ? "CLICK AGAIN TO LAUNCH" : "LAUNCH (2-CLICK*)");
			Color bBg = (!bCoalWin && canLaunch && g_view.bossLaunchConfirmArmed) ? GameMakeColor(86, 58, 16, 220) : th.buttonLaunchBg.toColor();
			Color bBrd = (!bCoalWin && canLaunch && g_view.bossLaunchConfirmArmed) ? th.stateYellow.toColor() : th.stateGreenStrong.toColor();
			drawPillButton(ix + pad, footY, iw, footH, bLbl, g_view.fontBodyBold,
				bBg, th.buttonLaunchHover.toColor(), bBrd,
				th.textPrimary.toColor(), mx, my, HIT_LAUNCH_MAP, 0, md.mapKey, "", canLaunch);
		}
		else
		{
			Bool canLaunch = TheArchipelagoState && TheArchipelagoState->canEnterChallengeMap(AsciiString(md.mapLeaf.c_str()));
			if (showHintBtn)
			{
				Int hw = sc(160, 120);
				drawPillButton(ix + pad, footY, hw, footH, hLbl, g_view.fontSmallBold,
					confirmingHint ? th.whatIfAddBg.toColor() : th.buttonBg.toColor(), th.buttonBgHover.toColor(),
					th.hintProgression.toColor(), th.hintProgression.toColor(), mx, my,
					HIT_HINT_REQUEST, nextHintableLocId, "", "", canAffordHint);
				drawPillButton(ix + pad + hw + sc(10), footY, iw - hw - sc(10), footH, "LAUNCH MISSION", g_view.fontBodyBold,
					th.buttonLaunchBg.toColor(), th.buttonLaunchHover.toColor(), th.stateGreenStrong.toColor(),
					th.textPrimary.toColor(), mx, my, HIT_LAUNCH_MAP, 0, md.mapKey, "", canLaunch);
			}
			else
			{
				drawPillButton(ix + pad, footY, iw, footH, "LAUNCH MISSION", g_view.fontBodyBold,
					th.buttonLaunchBg.toColor(), th.buttonLaunchHover.toColor(), th.stateGreenStrong.toColor(),
					th.textPrimary.toColor(), mx, my, HIT_LAUNCH_MAP, 0, md.mapKey, "", canLaunch);
			}
		}
	}
	else
	{
		drawPillButton(ix + pad, footY, iw, footH, "CAMPAIGN", g_view.fontBodyBold,
			th.buttonBg.toColor(), th.buttonBgHover.toColor(), th.panelBorderStrong.toColor(),
			th.textPrimary.toColor(), mx, my, HIT_TAB, TAB_OVERVIEW);
	}
}

// -----------------------------------------------------------------------------
// Tab 3 — Full Item Tracker & What-If Matrix
// -----------------------------------------------------------------------------
static void drawItemsTab(const RectI& body, Int mx, Int my)
{
	const LogicMapTheme& th = g_view.theme;
	const LogicMapSnapshot& snap = g_view.snap;
	Int gap = sc(th.panelGapPx1080, 6);
	Int sideW = (std::max)(sc(280, 210), static_cast<Int>(body.w * 0.28f));
	Int leftW = body.w - sideW - gap;
	Int pad = sc(14, 10);

	// Left scrollable categorized item grid
	RectI gridPanel{ body.x, body.y, leftW, body.h };
	g_view.lastItemsScrollRect = gridPanel;
	drawPanel(gridPanel.x, gridPanel.y, gridPanel.w, gridPanel.h, th.panelBg.toColor(),
		(snap.whatIfActive || hasLocalWhatIf()) ? th.whatIfBorder.toColor() : th.panelBorder.toColor(), TRUE);

	const Int itemsHdrH = measureTextH(g_view.fontSmallBold);
	drawText(g_view.fontSmallBold, gridPanel.x + pad, gridPanel.y + sc(10), "ITEM TRACKER & WHAT-IF", th.textPrimary.toColor(), leftW - pad * 2);
	const std::string itemsHint = "L-Click: add  |  R-Click: remove  |  Wheel: scroll";
	const Int itemsHintW = measureTextW(g_view.fontMicro, itemsHint);
	if (leftW - pad * 2 > measureTextW(g_view.fontSmallBold, "ITEM TRACKER & WHAT-IF") + itemsHintW + sc(24))
		drawText(g_view.fontMicro, gridPanel.x + leftW - pad - itemsHintW,
			gridPanel.y + sc(10) + (itemsHdrH - measureTextH(g_view.fontMicro)) / 2, itemsHint, th.textMuted.toColor());

	Int scrollTop = gridPanel.y + sc(10) + itemsHdrH + sc(10);
	RectI scrollBox{ gridPanel.x + pad, scrollTop, leftW - pad * 2, (std::max)(sc(80), gridPanel.y + gridPanel.h - pad - scrollTop) };
	setClip(scrollBox);
	Int sy = scrollBox.y - g_view.itemsScrollPx;
	Int startY = sy;

	const char* catKeys[7] = { "facility", "unit", "upgrade", "general", "entry", "medal", "economy" };
	const char* catTitles[7] = {
		"CORE FACILITIES", "UNIT UNLOCKS", "COMBAT UPGRADES",
		"PLAYABLE GENERALS", "MISSION ENTRIES", "VICTORY MEDALS", "ECONOMY"
	};

	Int cols = (std::max)(3, scrollBox.w / sc(275, 200));
	Int tGap = sc(8, 5);
	Int tileW = (scrollBox.w - tGap * (cols - 1)) / cols;
	Int tileH = sc(50, 36);

	for (Int ci = 0; ci < 7; ++ci)
	{
		std::vector<const TrackableItemData*> bucket;
		for (size_t i = 0; i < snap.items.size(); ++i)
			if (snap.items[i].category == catKeys[ci]) bucket.push_back(&snap.items[i]);
		if (bucket.empty()) continue;

		const Int catHdrH = measureTextH(g_view.fontBodyBold);
		if (sy >= scrollBox.y && sy + catHdrH <= scrollBox.y + scrollBox.h)
			drawText(g_view.fontBodyBold, scrollBox.x, sy + sc(2), catTitles[ci], th.textPrimary.toColor(), scrollBox.w);
		sy += catHdrH + sc(6);

		for (size_t bi = 0; bi < bucket.size(); ++bi)
		{
			Int c = static_cast<Int>(bi) % cols;
			Int r = static_cast<Int>(bi) / cols;
			Int tx = scrollBox.x + c * (tileW + tGap);
			Int ty = sy + r * (tileH + tGap);
			if (ty >= scrollBox.y && ty + tileH <= scrollBox.y + scrollBox.h)
			{
				const TrackableItemData& it = *bucket[bi];
				Int added = countInVec(g_view.virtualAdd, it.name);
				Int removed = countInVec(g_view.virtualRemove, it.name);
				Int eff = (std::max)(0, it.realCount + added - removed);
				Bool isAdd = (added > 0);
				Bool isRem = (removed > 0 && added == 0);
				Color bg = isAdd ? th.whatIfAddBg.toColor()
					: isRem ? th.whatIfRemoveBg.toColor()
					: eff > 0 ? th.gatePassBg.toColor() : th.buttonBg.toColor();
				Color brd = isAdd ? th.whatIfBorder.toColor()
					: isRem ? th.stateRed.toColor()
					: eff > 0 ? th.stateGreenStrong.withAlpha(200) : th.panelBorder.withAlpha(175);

				std::string lbl = prettyItemLabel(it.name, it.category, TRUE);
				if (eff > 1 || it.category == "economy")
				{
					char cb[16];
					std::snprintf(cb, sizeof(cb), " x%d", eff);
					lbl += cb;
				}
				if (isAdd) lbl = "+ " + lbl;
				else if (isRem) lbl = "- " + lbl;

				Color txtCol = (eff > 0 || isAdd) ? th.textPrimary.toColor() : th.textSecondary.toColor();
				drawPillButton(tx, ty, tileW, tileH, lbl, g_view.fontSmallBold, bg, th.buttonBgHover.toColor(),
					brd, txtCol,
					mx, my, HIT_WHATIF_ITEM, it.realCount, it.name);
			}
		}
		Int rows = (static_cast<Int>(bucket.size()) + cols - 1) / cols;
		sy += rows * (tileH + tGap) + sc(12);
	}

	g_view.itemsMaxScrollPx = (std::max)(0, (sy - startY) - scrollBox.h + sc(12));
	if (g_view.itemsScrollPx > g_view.itemsMaxScrollPx) g_view.itemsScrollPx = g_view.itemsMaxScrollPx;
	drawScrollbar(scrollBox, g_view.itemsScrollPx, g_view.itemsMaxScrollPx, scrollBox.h);
	clearClip();

	// Right sidebar: What-If Controls + Next Best Unlocks
	Int sx = body.x + leftW + gap;
	drawPanel(sx, body.y, sideW, body.h, th.panelBg.toColor(), th.panelBorder.toColor(), TRUE);
	Int ry = body.y + pad;
	Int rw = sideW - pad * 2;

	drawText(g_view.fontHeading, sx + pad, ry, "WHAT-IF CONTROLS", th.whatIfBorder.toColor(), rw);
	ry += measureTextH(g_view.fontHeading) + sc(8);

	// Comfort preset override
	drawText(g_view.fontMicroBold, sx + pad, ry, "LOGIC COMFORT PREVIEW", th.textSecondary.toColor(), rw);
	ry += measureTextH(g_view.fontMicroBold) + sc(5);
	const char* cVals[3] = { "tight", "standard", "comfortable" };
	const char* cLbls[3] = { "STRICT", "STANDARD", "RELAXED" };
	const Int cGap = sc(4, 3);
	const Int cTextW0 = measureTextW(g_view.fontMicroBold, cLbls[0]);
	const Int cTextW1 = measureTextW(g_view.fontMicroBold, cLbls[1]);
	const Int cTextW2 = measureTextW(g_view.fontMicroBold, cLbls[2]);
	const Int cExtraTotal = (std::max)(0, (rw - cGap * 2) - (cTextW0 + cTextW1 + cTextW2));
	Int cWidths[3] = {
		cTextW0 + cExtraTotal / 3,
		cTextW1 + cExtraTotal / 3,
		0,
	};
	cWidths[2] = (rw - cGap * 2) - cWidths[0] - cWidths[1];
	Int ch = sc(38, 28);
	Int cxRun = sx + pad;
	for (Int i = 0; i < 3; ++i)
	{
		Bool act = (snap.activeComfort == cVals[i]);
		drawPillButton(cxRun, ry, cWidths[i], ch, cLbls[i], g_view.fontMicroBold,
			act ? th.tabBgActive.toColor() : th.tabBg.toColor(), th.buttonBgHover.toColor(),
			act ? th.whatIfBorder.toColor() : th.panelBorder.toColor(), act ? th.cornerTick.toColor() : th.textPrimary.toColor(),
			mx, my, HIT_WHATIF_COMFORT, 0, cVals[i]);
		cxRun += cWidths[i] + cGap;
	}
	ry += ch + sc(12);

	// Cash stepper
	char cashHdr[64];
	std::snprintf(cashHdr, sizeof(cashHdr), "SIMULATED CASH: %s",
		formatCash(snap.effectiveCash).c_str());
	drawText(g_view.fontSmallBold, sx + pad, ry, cashHdr, th.textPrimary.toColor(), rw);
	ry += measureTextH(g_view.fontSmallBold) + sc(6);
	Int bw = (rw - sc(6)) / 2;
	drawPillButton(sx + pad, ry, bw, ch, "-$500", g_view.fontSmallBold,
		th.buttonBg.toColor(), th.buttonBgHover.toColor(), th.stateRed.withAlpha(200),
		th.stateRed.toColor(), mx, my, HIT_WHATIF_CASH_DELTA, -1);
	drawPillButton(sx + pad + bw + sc(6), ry, bw, ch, "+$500", g_view.fontSmallBold,
		th.buttonBg.toColor(), th.buttonBgHover.toColor(), th.stateGreenStrong.withAlpha(200),
		th.stateGreenStrong.toColor(), mx, my, HIT_WHATIF_CASH_DELTA, 1);
	ry += ch + sc(8);

	drawPillButton(sx + pad, ry, rw, ch, "RESET WHAT-IF", g_view.fontSmallBold,
		th.whatIfRemoveBg.toColor(), th.buttonDangerBg.toColor(),
		th.whatIfBorder.toColor(), th.textPrimary.toColor(), mx, my,
		HIT_WHATIF_RESET, 0, "", "", snap.whatIfActive || hasLocalWhatIf());
	ry += ch + sc(12);

	// Next Best Unlocks top 6
	drawText(g_view.fontHeading, sx + pad, ry, "NEXT BEST UNLOCKS", th.hintProgression.toColor(), rw);
	ry += measureTextH(g_view.fontHeading) + sc(8);
	if (snap.nextBest.empty())
	{
		drawText(g_view.fontSmallBold, sx + pad, ry, "No single-item progression jumps found.", th.textSecondary.toColor(), rw);
	}
	for (size_t i = 0; i < snap.nextBest.size(); ++i)
	{
		Int cardH = sc(62, 46);
		if (ry + cardH > body.y + body.h - pad) break;
		const NextBestUnlockData& nb = snap.nextBest[i];
		drawBevelBox(sx + pad, ry, rw, cardH, th.buttonBg.toColor(), th.hintProgression.withAlpha(185));
		Int pbW = sc(80, 56);
		Int nbMaxW = rw - pbW - sc(20, 14);
		std::string nbLbl = prettyItemLabel(nb.itemName, "", FALSE);
		if (measureTextW(g_view.fontSmallBold, nbLbl) > nbMaxW && nbLbl.compare(0, 15, "Mission Entry: ") == 0)
			nbLbl = "Entry: " + nbLbl.substr(15);
		GameFont* nbFont = (measureTextW(g_view.fontSmallBold, nbLbl) <= nbMaxW) ? g_view.fontSmallBold : g_view.fontMicroBold;
		drawText(nbFont, sx + pad + sc(10, 7), ry + sc(7, 5), nbLbl, GameMakeColor(244, 248, 255, 255), nbMaxW);
		std::ostringstream sub;
		sub << "+" << nb.checksOpened << " checks";
		for (size_t gi = 0; gi < nb.gatesOpened.size() && gi < 2; ++gi)
			sub << "  |  " << nb.gatesOpened[gi];
		drawText(g_view.fontMicroBold, sx + pad + sc(10), ry + cardH - measureTextH(g_view.fontMicroBold) - sc(7),
			sub.str(), th.stateGreenStrong.toColor(), rw - pbW - sc(20));
		Int tryH = sc(34, 24);
		drawPillButton(sx + pad + rw - pbW - sc(6), ry + (cardH - tryH) / 2, pbW, tryH, "+ TRY",
			g_view.fontMicroBold, th.whatIfAddBg.toColor(), GameMakeColor(118, 86, 22, 255),
			th.whatIfBorder.toColor(), th.whatIfBorder.toColor(), mx, my,
			HIT_WHATIF_PREVIEW_UNLOCK, 0, nb.itemName);
		ry += cardH + sc(8);
	}
}

// -----------------------------------------------------------------------------
// Tab 4 — Checks & Hints Ledger
// -----------------------------------------------------------------------------
struct LedgerRow
{
	std::string mapKey;
	std::string campKey;
	std::string campName;
	std::string label;
	std::string status;
	std::string logicState;
	HintData hint;
	InspectKind targetKind = INSPECT_CAMP;
};

static void drawLedgerTab(const RectI& body, Int mx, Int my)
{
	const LogicMapTheme& th = g_view.theme;
	const LogicMapSnapshot& snap = g_view.snap;
	drawPanel(body.x, body.y, body.w, body.h, th.panelBg.toColor(), th.panelBorder.toColor(), TRUE);
	Int pad = sc(14, 10);
	Int curY = body.y + pad;

	// Filter bar: Map pills + State pills (wraps onto 2 clean rows when narrow so zero overlap at 600p)
	Int pH = (std::max)(sc(34, 24), measureTextH(g_view.fontMicroBold) + sc(12, 6));
	Int fx = body.x + pad;
	{
		Bool act = g_view.ledgerMapFilter.empty();
		Int w = sc(58, 42);
		drawPillButton(fx, curY, w, pH, "ALL", g_view.fontMicroBold,
			act ? th.tabBgActive.toColor() : th.tabBg.toColor(), th.buttonBgHover.toColor(),
			act ? th.tabBorderActive.toColor() : th.panelBorder.toColor(), act ? th.cornerTick.toColor() : th.textPrimary.toColor(),
			mx, my, HIT_LEDGER_MAP_FILTER, 0, "");
		fx += w + sc(5, 3);
	}
	for (Int i = 0; i < kMapCount; ++i)
	{
		Bool act = (g_view.ledgerMapFilter == kMapOrder[i]);
		Int w = (std::max)(sc(70, 44), measureTextW(g_view.fontMicroBold, kMapShortCodes[i]) + sc(18, 10));
		drawPillButton(fx, curY, w, pH, kMapShortCodes[i], g_view.fontMicroBold,
			act ? th.tabBgActive.toColor() : th.tabBg.toColor(), th.buttonBgHover.toColor(),
			act ? factionRgbaForKey(kMapOrder[i]).toColor() : th.panelBorder.withAlpha(150),
			act ? th.cornerTick.toColor() : th.textPrimary.toColor(), mx, my, HIT_LEDGER_MAP_FILTER, 0, kMapOrder[i]);
		fx += w + sc(5, 3);
	}

	const char* stLabels[6] = { "ANY", "REMAINING", "IN LOGIC", "HARD LOGIC", "DONE", "HINTED" };
	Int totalStateW = 0;
	for (Int si = 0; si < 6; ++si)
		totalStateW += measureTextW(g_view.fontMicroBold, stLabels[si]) + sc(26, 14) + sc(5, 3);
	if (fx + totalStateW + sc(12) > body.x + body.w - pad)
		curY += pH + sc(6, 4);
	Int rx = body.x + body.w - pad;
	for (Int si = 5; si >= 0; --si)
	{
		Bool act = (g_view.ledgerStateFilter == si);
		Int w = measureTextW(g_view.fontMicroBold, stLabels[si]) + sc(26, 14);
		rx -= w;
		drawPillButton(rx, curY, w, pH, stLabels[si], g_view.fontMicroBold,
			act ? th.tabBgActive.toColor() : th.tabBg.toColor(), th.buttonBgHover.toColor(),
			act ? th.tabBorderActive.toColor() : th.panelBorder.withAlpha(150),
			act ? th.cornerTick.toColor() : th.textPrimary.toColor(), mx, my, HIT_LEDGER_STATE_FILTER, si);
		rx -= sc(5, 3);
	}
	curY += pH + sc(10, 6);

	// Gather matching rows
	std::vector<LedgerRow> rows;
	for (Int mi = 0; mi < kMapCount; ++mi)
	{
		std::string mk = kMapOrder[mi];
		if (!g_view.ledgerMapFilter.empty() && g_view.ledgerMapFilter != mk) continue;
		auto it = snap.maps.find(mk);
		if (it == snap.maps.end()) continue;
		const MapData& md = it->second;

		auto passState = [&](Bool done, const std::string& lst, Bool hinted) -> Bool {
			switch (g_view.ledgerStateFilter)
			{
				case 1: return !done;
				case 2: return !done && isInLogicState(lst);
				case 3: return !done && lst == "yellow";
				case 4: return done;
				case 5: return hinted;
				default: return TRUE;
			}
		};

		// Mission victory row
		if (mk != "boss")
		{
			Bool vConf = (md.victoryStatus == "confirmed");
			Bool vDone = vConf || md.victoryStatus == "saved"
				|| (TheArchipelagoState && !md.victoryRuntimeKey.empty()
					&& TheArchipelagoState->isCheckComplete(AsciiString(md.victoryRuntimeKey.c_str())));
			const RouteData* rt = activeRouteForMap(md);
			std::string lst = vConf ? "cleared_confirmed" : vDone ? "cleared_saved"
				: (rt && rt->entryAllowed && rt->win) ? "green_strong"
				: (rt && rt->entryAllowed && (rt->hold || rt->winHard)) ? "yellow" : "red";
			if (passState(vDone, lst, md.victoryHint.present))
			{
				LedgerRow r;
				r.mapKey = mk;
				r.campKey = ""; // empty campKey -> pins Enemy HQ Victory on click
				r.campName = "Enemy HQ";
				r.label = "Mission Victory";
				r.status = vConf ? "Confirmed" : vDone ? "Saved" : "Open";
				r.logicState = lst;
				r.hint = md.victoryHint;
				r.targetKind = INSPECT_ENEMY_HQ;
				rows.push_back(r);
			}

			for (size_t vi = 0; vi < md.perGeneralVictories.size(); ++vi)
			{
				const PerGeneralVictoryData& pv = md.perGeneralVictories[vi];
				if (!g_view.selectedGeneral.empty() && pv.generalKey != g_view.selectedGeneral)
					continue;
				Bool pvConf = FALSE;
				const Bool pvDone = isPerGeneralVictoryLocallyDone(pv, &pvConf);
				const std::string pvLst = effectivePerGeneralVictoryState(pv, md);
				if (!passState(pvDone, pvLst, pv.hint.present))
					continue;
				LedgerRow r;
				r.mapKey = mk;
				r.campKey = ""; // pins Enemy HQ on click
				r.campName = "Enemy HQ";
				r.label = "Victory (" + generalShortLabel(pv.generalKey) + ")";
				r.status = pvConf ? "Confirmed" : pvDone ? "Saved" : "Open";
				r.logicState = pvLst;
				r.hint = pv.hint;
				r.targetKind = INSPECT_ENEMY_HQ;
				rows.push_back(r);
			}
		}

		for (size_t ci = 0; ci < md.camps.size(); ++ci)
		{
			const CampData& cd = md.camps[ci];
			const CampPairState* ps = activePairStateForCamp(cd, mk);
			std::string clst = effectiveCampState(cd, nullptr, mk);
			if (cd.checkMode == "per_camp")
			{
				const std::string& st = ps ? ps->clearStatus : cd.clearStatus;
				const std::string& rkey = ps ? ps->clearRuntimeKey : cd.clearRuntimeKey;
				const HintData& cHint = ps ? ps->clearHint : cd.clearHint;
				Bool cConf = (st == "confirmed");
				Bool cDone = cConf || (st == "saved")
					|| (TheArchipelagoState && !rkey.empty() && TheArchipelagoState->isCheckComplete(AsciiString(rkey.c_str())));
				std::string lst = cConf ? "cleared_confirmed" : cDone ? "cleared_saved" : clst;
				if (!passState(cDone, lst, cHint.present)) continue;
				LedgerRow r;
				r.mapKey = mk;
				r.campKey = cd.clusterKey;
				r.campName = cd.displayName;
				r.label = "Camp Clear Check";
				r.status = cConf ? "Confirmed" : cDone ? "Saved" : "Open";
				r.logicState = lst;
				r.hint = cHint;
				r.targetKind = INSPECT_CAMP;
				rows.push_back(r);
			}
			else
			{
				const std::vector<UnitCheckData>& activeUnits = (ps && !ps->units.empty()) ? ps->units : cd.units;
				for (size_t ui = 0; ui < activeUnits.size(); ++ui)
				{
					const UnitCheckData& u = activeUnits[ui];
					Bool uConf = isUnitConfirmed(u);
					Bool uDone = isUnitLocallyDone(u);
					std::string lst = uConf ? "cleared_confirmed" : uDone ? "cleared_saved" : clst;
					if (!passState(uDone, lst, u.hint.present)) continue;
					LedgerRow r;
					r.mapKey = mk;
					r.campKey = cd.clusterKey;
					r.campName = cd.displayName;
					r.label = u.displayName + "  #" + std::to_string(ui + 1);
					r.status = uConf ? "Confirmed" : uDone ? "Saved" : "Open";
					r.logicState = lst;
					r.hint = u.hint;
					r.targetKind = INSPECT_CAMP;
					rows.push_back(r);
				}
			}
		}

		for (size_t bi = 0; bi < md.techBuildings.size(); ++bi)
		{
			const TechBuildingData& tb = md.techBuildings[bi];
			Bool tbConf = FALSE;
			Bool tbDone = isTechBuildingLocallyDone(tb, &tbConf);
			std::string lst = effectiveTechBuildingState(tb, md, activeRouteForMap(md));
			if (!passState(tbDone, lst, tb.hint.present)) continue;
			LedgerRow r;
			r.mapKey = mk;
			r.campKey = tb.buildingKey;
			r.campName = "Tech Building";
			r.label = tb.label;
			r.status = tbConf ? "Confirmed" : tbDone ? "Saved" : "Open";
			r.logicState = lst;
			r.hint = tb.hint;
			r.targetKind = INSPECT_TECH_BUILDING;
			rows.push_back(r);
		}
	}

	// Table header
	Int tableW = body.w - pad * 2;
	Int hdrH = (std::max)(sc(30, 22), measureTextH(g_view.fontMicroBold) + sc(10, 6));
	TheDisplay->drawFillRect(body.x + pad, curY, tableW, hdrH, th.panelHeaderBg.toColor());
	Int cMap = sc(112, 66), cCamp = sc(250, 128), cUnit = static_cast<Int>(tableW * 0.24f), cStat = sc(114, 72), cLog = sc(142, 82);
	Int cHint = (std::max)(sc(140, 96), tableW - cMap - cCamp - cUnit - cStat - cLog);
	Int x0 = body.x + pad + sc(10, 6);
	Int hty = centerTextY(g_view.fontMicroBold, curY, hdrH);
	drawText(g_view.fontMicroBold, x0, hty, "MAP", th.textSecondary.toColor(), cMap - sc(6, 4));
	drawText(g_view.fontMicroBold, x0 + cMap, hty, "CAMP", th.textSecondary.toColor(), cCamp - sc(8, 5));
	drawText(g_view.fontMicroBold, x0 + cMap + cCamp, hty, "LOCATION / UNIT", th.textSecondary.toColor(), cUnit - sc(8, 5));
	drawText(g_view.fontMicroBold, x0 + cMap + cCamp + cUnit, hty, "STATUS", th.textSecondary.toColor(), cStat - sc(6, 4));
	drawText(g_view.fontMicroBold, x0 + cMap + cCamp + cUnit + cStat, hty, "LOGIC", th.textSecondary.toColor(), cLog - sc(6, 4));
	char hCnt[48];
	std::snprintf(hCnt, sizeof(hCnt), "HINT  (%d rows)", static_cast<Int>(rows.size()));
	drawText(g_view.fontMicroBold, x0 + cMap + cCamp + cUnit + cStat + cLog, hty, hCnt, th.textSecondary.toColor(), cHint - sc(8, 5));
	curY += hdrH + sc(4);

	RectI tblRect{ body.x + pad, curY, tableW, body.y + body.h - pad - curY };
	g_view.lastLedgerRect = tblRect;
	Int rowH = (std::max)(sc(34, 24), measureTextH(g_view.fontMicro) + sc(12, 6));
	Int visRows = (std::max)(1, tblRect.h / rowH);
	g_view.ledgerMaxScrollRows = (std::max)(0, static_cast<Int>(rows.size()) - visRows);
	if (g_view.ledgerScrollRows > g_view.ledgerMaxScrollRows) g_view.ledgerScrollRows = g_view.ledgerMaxScrollRows;

	setClip(tblRect);
	if (rows.empty())
	{
		drawText(g_view.fontSmallBold, tblRect.x, tblRect.y + sc(28, 18),
			"No checks match this filter.", th.textSecondary.toColor(), tblRect.w, TRUE);
	}
	for (Int vi = 0; vi < visRows; ++vi)
	{
		Int idx = g_view.ledgerScrollRows + vi;
		if (idx >= static_cast<Int>(rows.size())) break;
		const LedgerRow& r = rows[idx];
		Int ry = tblRect.y + vi * rowH;
		Bool hov = isHovered(tblRect.x, ry, tblRect.w, rowH - 1, mx, my);
		TheDisplay->drawFillRect(tblRect.x, ry, tblRect.w, rowH - 1,
			hov ? th.buttonBgHover.withAlpha(200) : ((vi % 2 == 0) ? th.zebraA.toColor() : th.zebraB.toColor()));

		Int ty = centerTextY(g_view.fontMicro, ry, rowH);
		drawText(g_view.fontMicroBold, x0, ty, mapShortLabel(r.mapKey), factionRgbaForKey(r.mapKey).toColor(), cMap - sc(6, 4));
		drawText(g_view.fontMicro, x0 + cMap, ty, r.campName, th.textSecondary.toColor(), cCamp - sc(8, 5));
		drawText(g_view.fontMicro, x0 + cMap + cCamp, ty, r.label,
			r.status == "Open" ? th.textPrimary.toColor() : th.textMuted.toColor(), cUnit - sc(8, 5));
		drawText(g_view.fontMicro, x0 + cMap + cCamp + cUnit, ty, r.status,
			r.status == "Confirmed" ? th.stateClearedConfirmed.toColor()
			: r.status == "Saved" ? th.stateClearedSaved.toColor() : th.textSecondary.toColor(), cStat - sc(6, 4));

		std::string lTag = r.logicState == "green_strong" ? "In Logic"
			: r.logicState == "green" ? "In Logic"
			: r.logicState == "yellow" ? "Hard Logic"
			: r.logicState == "red" ? "Locked"
			: isClearedState(r.logicState) ? "Done" : "Offline";
		drawText(g_view.fontMicroBold, x0 + cMap + cCamp + cUnit + cStat, ty, lTag, stateRgba(r.logicState).toColor(), cLog - sc(6, 4));

		if (r.hint.present)
		{
			std::string hStr = prettyItemLabel(r.hint.itemName, "", FALSE) + "  ->  " + r.hint.receivingPlayer;
			drawText(g_view.fontMicro, x0 + cMap + cCamp + cUnit + cStat + cLog, ty, hStr, hintRgba(r.hint.flags).toColor(), cHint - sc(8, 5));
		}
		pushHit(tblRect.x, ry, tblRect.w, rowH - 1, HIT_LEDGER_ROW, static_cast<Int>(r.targetKind), r.mapKey, r.campKey);
	}
	drawScrollbar(tblRect, g_view.ledgerScrollRows, g_view.ledgerMaxScrollRows, visRows);
	clearClip();
}

// -----------------------------------------------------------------------------
// Launch trigger helper (Shell -> ChallengeMenu.wnd)
// -----------------------------------------------------------------------------
static void triggerShellLaunch(const std::string& mapKey)
{
	if (!TheArchipelagoState || !TheCampaignManager || !TheChallengeGenerals || !TheShell)
		return;
	if (mapKey == "boss")
	{
		if (!TheArchipelagoState->canEnterBossAsCoalition())
		{
			showToast("Boss Gate locked — earn required Victory Medals first.", 2600);
			return;
		}
		auto bIt = g_view.snap.maps.find("boss");
		const Bool bCoalWin = (bIt != g_view.snap.maps.end() && bIt->second.coalitionRoute.present)
			? bIt->second.coalitionRoute.win : FALSE;
		if (!bCoalWin)
		{
			if (!g_view.bossLaunchConfirmArmed || nowMs() >= g_view.bossLaunchConfirmArmedMs + 5000ULL)
			{
				g_view.bossLaunchConfirmArmed = TRUE;
				g_view.bossLaunchConfirmArmedMs = nowMs();
				showToast("Under-equipped for Leang — click LAUNCH again within 5s to deploy.", 3200);
				return;
			}
		}
		g_view.bossLaunchConfirmArmed = FALSE;
		g_view.generalPickerOpen = FALSE;
		if (!TheArchipelagoState->beginBossCoalitionLaunch())
			showToast("Failed to launch FactionAPCoalition on GC_ChinaBoss.", 2800);
		return;
	}
	if (!TheArchipelagoState->beginChallengeMissionSelection(AsciiString(mapKey.c_str())))
	{
		showToast("Cannot launch " + mapShortLabel(mapKey) + " yet (entry or general locked).", 2600);
		return;
	}
	// Pass currently chosen general to ChallengeMenu.wnd so it auto-selects it if legal!
	g_view.preferredGeneralIndex = generalIndexFromKey(g_view.selectedGeneral);
	if (g_view.preferredGeneralIndex < 0)
	{
		auto it = g_view.snap.maps.find(mapKey);
		if (it != g_view.snap.maps.end())
			g_view.preferredGeneralIndex = generalIndexFromKey(it->second.bestGeneral);
	}
	g_view.generalPickerOpen = FALSE;
	TheChallengeGenerals->setCurrentDifficulty(TheCampaignManager->getGameDifficulty());
	TheShell->push("Menus/ChallengeMenu.wnd");
}

static void closeActiveView()
{
	g_view.generalPickerOpen = FALSE;
	if (g_view.overlayVisible)
	{
		CloseAPLogicMapOverlay();
		return;
	}
	if (g_view.shellActive && TheShell)
	{
		TheShell->pop();
	}
}

static void toggleWhatIfItem(const std::string& itemName, Int realCount, Bool isRightClick)
{
	if (isRightClick)
	{
		// Right-click: remove virtual add first, else virtually remove a real owned copy
		if (!removeOneFromVec(g_view.virtualAdd, itemName))
		{
			Int remCnt = countInVec(g_view.virtualRemove, itemName);
			if (realCount > remCnt)
				g_view.virtualRemove.push_back(itemName);
		}
	}
	else
	{
		// Left-click: undo virtual remove first; if unowned (or stackable economy), add virtual; else toggle off virtual add
		if (!removeOneFromVec(g_view.virtualRemove, itemName))
		{
			if (itemName == "Progressive Starting Money")
			{
				g_view.cashDeltaCopies++;
			}
			else if (countInVec(g_view.virtualAdd, itemName) > 0)
			{
				removeOneFromVec(g_view.virtualAdd, itemName);
			}
			else if (realCount == 0)
			{
				g_view.virtualAdd.push_back(itemName);
			}
			else
			{
				g_view.virtualRemove.push_back(itemName);
			}
		}
	}
	g_view.localRequestId++;
	writeLogicMapRequests();
}

static void handleHit(const HitRect& hr, Bool isRightClick)
{
	switch (hr.action)
	{
		case HIT_TAB:
			g_view.activeTab = static_cast<TabId>(hr.intArg);
			g_view.bossLaunchConfirmArmed = FALSE;
			break;
		case HIT_CLOSE:
			g_view.bossLaunchConfirmArmed = FALSE;
			closeActiveView();
			break;
		case HIT_SELECT_GENERAL:
			g_view.selectedGeneral = hr.strArg;
			g_view.generalPickerOpen = FALSE;
			break;
		case HIT_TOGGLE_GENERAL_PICKER:
			if (isRightClick)
			{
				// Right-click power shortcut: quick-cycle unlocked generals without opening popover
				g_view.generalPickerOpen = FALSE;
				const auto& gens = !g_view.snap.unlockedGenerals.empty() ? g_view.snap.unlockedGenerals : g_view.snap.enabledGenerals;
				if (gens.empty()) { g_view.selectedGeneral.clear(); break; }
				if (g_view.selectedGeneral.empty()) g_view.selectedGeneral = gens[0];
				else
				{
					Int idx = -1;
					for (size_t i = 0; i < gens.size(); ++i)
						if (gens[i] == g_view.selectedGeneral) { idx = static_cast<Int>(i); break; }
					if (idx < 0 || idx + 1 >= static_cast<Int>(gens.size())) g_view.selectedGeneral.clear();
					else g_view.selectedGeneral = gens[idx + 1];
				}
			}
			else
			{
				g_view.generalPickerOpen = !g_view.generalPickerOpen;
			}
			break;
		case HIT_CYCLE_GENERAL:
		{
			const auto& gens = g_view.snap.enabledGenerals;
			if (isRightClick || gens.empty())
			{
				g_view.selectedGeneral.clear();
				break;
			}
			if (g_view.selectedGeneral.empty())
			{
				g_view.selectedGeneral = gens[0];
			}
			else
			{
				Int idx = -1;
				for (size_t i = 0; i < gens.size(); ++i)
					if (gens[i] == g_view.selectedGeneral) { idx = static_cast<Int>(i); break; }
				if (idx < 0 || idx + 1 >= static_cast<Int>(gens.size()))
					g_view.selectedGeneral.clear();
				else
					g_view.selectedGeneral = gens[idx + 1];
			}
			break;
		}
		case HIT_SELECT_MAP:
			if (hr.strArg == "boss")
			{
				g_view.overallPinned = InspectTarget{};
				g_view.overallPinned.kind = INSPECT_BOSS_GATE;
				g_view.overallPinned.strArg = "boss";
				g_view.overallInspectorScrollPx = 0;
				g_view.activeTab = TAB_OVERVIEW;
				g_view.bossLaunchConfirmArmed = FALSE;
				break;
			}
			g_view.selectedMap = hr.strArg;
			g_view.selectedCampKey.clear();
			g_view.mapPinned = InspectTarget{};
			g_view.zoom = 1.0f; g_view.panX = 0.0f; g_view.panY = 0.0f;
			g_view.inspectorScrollPx = 0;
			g_view.bossLaunchConfirmArmed = FALSE;
			ensureValidSelection();
			break;
		case HIT_INSPECT_MAP:
			if (hr.strArg == "boss")
			{
				g_view.overallPinned = InspectTarget{};
				g_view.overallPinned.kind = INSPECT_BOSS_GATE;
				g_view.overallPinned.strArg = "boss";
				g_view.overallInspectorScrollPx = 0;
				g_view.activeTab = TAB_OVERVIEW;
				g_view.bossLaunchConfirmArmed = FALSE;
				break;
			}
			g_view.selectedMap = hr.strArg;
			g_view.selectedCampKey.clear();
			g_view.mapPinned = InspectTarget{};
			g_view.zoom = 1.0f; g_view.panX = 0.0f; g_view.panY = 0.0f;
			g_view.inspectorScrollPx = 0;
			g_view.activeTab = TAB_MAP;
			g_view.bossLaunchConfirmArmed = FALSE;
			ensureValidSelection();
			break;
		case HIT_LAUNCH_MAP:
			if (!g_view.overlayVisible)
				triggerShellLaunch(hr.strArg);
			break;
		case HIT_SELECT_CAMP:
			g_view.selectedCampKey = hr.strArg;
			g_view.mapPinned.kind = INSPECT_CAMP;
			g_view.mapPinned.intArg = 0;
			g_view.mapPinned.strArg = g_view.selectedMap;
			g_view.mapPinned.strArg2 = hr.strArg;
			g_view.inspectorScrollPx = 0;
			g_view.pendingHintConfirmLocId = 0;
			break;
		case HIT_INSPECT_TARGET:
		{
			InspectTarget t;
			t.kind = static_cast<InspectKind>(hr.intArg);
			t.intArg = hr.intArg2;
			t.strArg = hr.strArg;
			t.strArg2 = hr.strArg2;
			if (g_view.activeTab == TAB_OVERVIEW)
			{
				g_view.overallPinned = t;
				g_view.overallInspectorScrollPx = 0;
			}
			else
			{
				g_view.mapPinned = t;
				if (t.kind == INSPECT_CAMP && !t.strArg2.empty())
					g_view.selectedCampKey = t.strArg2;
				g_view.inspectorScrollPx = 0;
				g_view.pendingHintConfirmLocId = 0;
			}
			break;
		}
		case HIT_UNPIN_INSPECT:
			g_view.mapPinned.kind = INSPECT_MAP_SUMMARY;
			g_view.mapPinned.intArg = 0;
			g_view.mapPinned.strArg = g_view.selectedMap;
			g_view.mapPinned.strArg2.clear();
			g_view.inspectorScrollPx = 0;
			g_view.pendingHintConfirmLocId = 0;
			break;
		case HIT_FILTER:
			g_view.mapFilter = static_cast<MapFilterId>(hr.intArg);
			break;
		case HIT_CYCLE_FILTER:
			g_view.mapFilter = isRightClick ? FILTER_ALL : static_cast<MapFilterId>((static_cast<Int>(g_view.mapFilter) + 1) % 5);
			break;
		case HIT_TOGGLE_HIDE_DONE:
			g_view.hideCleared = !g_view.hideCleared;
			break;
		case HIT_TOGGLE_RINGS:
			g_view.showLeashRings = !g_view.showLeashRings;
			break;
		case HIT_TOGGLE_ECON:
			g_view.showEconIcons = !g_view.showEconIcons;
			break;
		case HIT_TOGGLE_GRID:
			g_view.showMapGrid = !g_view.showMapGrid;
			break;
		case HIT_TOGGLE_LIVE_RADAR:
			g_view.showLiveRadar = !g_view.showLiveRadar;
			break;
		case HIT_TOGGLE_RADAR_COLORS:
			g_view.radarLogicColors = !g_view.radarLogicColors;
			showToast(g_view.radarLogicColors ? "HUD minimap dots: Logic Colors" : "HUD minimap dots: Rainbow", 1800);
			break;
		case HIT_RESET_VIEW:
			g_view.zoom = 1.0f; g_view.panX = 0.0f; g_view.panY = 0.0f;
			break;
		case HIT_TOGGLE_WHATIF_DRAWER:
			g_view.whatIfDrawerOpen = !g_view.whatIfDrawerOpen;
			break;
		case HIT_WHATIF_ITEM:
			toggleWhatIfItem(hr.strArg, hr.intArg, isRightClick);
			break;
		case HIT_WHATIF_CASH_DELTA:
			g_view.cashDeltaCopies += hr.intArg;
			g_view.localRequestId++;
			writeLogicMapRequests();
			break;
		case HIT_WHATIF_COMFORT:
			g_view.comfortOverride = (hr.strArg == g_view.snap.logicComfort) ? "" : hr.strArg;
			g_view.localRequestId++;
			writeLogicMapRequests();
			break;
		case HIT_WHATIF_RESET:
			g_view.virtualAdd.clear();
			g_view.virtualRemove.clear();
			g_view.cashDeltaCopies = 0;
			g_view.comfortOverride.clear();
			g_view.localRequestId++;
			writeLogicMapRequests();
			showToast("What-If simulation cleared", 1600);
			break;
		case HIT_WHATIF_PREVIEW_UNLOCK:
			if (hr.strArg == "Progressive Starting Money")
				g_view.cashDeltaCopies++;
			else if (countInVec(g_view.virtualAdd, hr.strArg) == 0)
				g_view.virtualAdd.push_back(hr.strArg);
			g_view.localRequestId++;
			writeLogicMapRequests();
			showToast("What-If preview: + " + hr.strArg, 2200);
			break;
		case HIT_HINT_REQUEST:
			if (hr.intArg > 0)
			{
				UnsignedInt64 t = nowMs();
				if (g_view.pendingHintConfirmLocId == hr.intArg && t < g_view.pendingHintConfirmExpiryMs)
				{
					g_view.pendingHintConfirmLocId = 0;
					char nb[64];
					std::snprintf(nb, sizeof(nb), "h_%llu_%d", static_cast<unsigned long long>(t), ++g_view.hintNonceCounter);
					QueuedHintEntry qe;
					qe.nonce = nb;
					qe.locationId = hr.intArg;
					g_view.hintQueue.push_back(qe);
					writeLogicMapRequests();
					showToast("AP hint request queued to Bridge!", 2400);
				}
				else
				{
					g_view.pendingHintConfirmLocId = hr.intArg;
					g_view.pendingHintConfirmExpiryMs = t + 4000;
					showToast("Click again within 4s to confirm AP hint spend.", 3500);
				}
			}
			break;
		case HIT_JUMP_CAMERA:
		case HIT_PING_RADAR:
		{
			auto mit = g_view.snap.maps.find(g_view.selectedMap);
			if (mit == g_view.snap.maps.end()) break;
			Coord3D pos;
			Bool hasPos = FALSE;
			std::string label;
			if (g_view.mapPinned.kind == INSPECT_ENEMY_HQ)
			{
				pos.x = mit->second.enemyBaseX; pos.y = mit->second.enemyBaseY;
				pos.z = TheTerrainLogic ? TheTerrainLogic->getGroundHeight(pos.x, pos.y) : 0.0f;
				hasPos = TRUE; label = "Enemy HQ";
			}
			else if (g_view.mapPinned.kind == INSPECT_PLAYER_START)
			{
				pos.x = mit->second.playerStartX; pos.y = mit->second.playerStartY;
				pos.z = TheTerrainLogic ? TheTerrainLogic->getGroundHeight(pos.x, pos.y) : 0.0f;
				hasPos = TRUE; label = "Player Start";
			}
			else if (g_view.mapPinned.kind == INSPECT_TECH_BUILDING)
			{
				for (size_t i = 0; i < mit->second.techBuildings.size(); ++i)
				{
					const TechBuildingData& tb = mit->second.techBuildings[i];
					if (tb.buildingKey != g_view.mapPinned.strArg2 || !tb.hasPosition) continue;
					pos.x = tb.x; pos.y = tb.y;
					pos.z = TheTerrainLogic ? TheTerrainLogic->getGroundHeight(pos.x, pos.y) : 0.0f;
					hasPos = TRUE; label = tb.label;
					break;
				}
			}
			else
			{
				for (size_t i = 0; i < mit->second.camps.size(); ++i)
				{
					const CampData& c = mit->second.camps[i];
					if (c.clusterKey != g_view.selectedCampKey) continue;
					pos.x = c.x; pos.y = c.y;
					pos.z = TheTerrainLogic ? TheTerrainLogic->getGroundHeight(pos.x, pos.y) : 0.0f;
					hasPos = TRUE; label = !c.displayName.empty() ? c.displayName : c.clusterKey;
					break;
				}
			}
			if (hasPos)
			{
				if (hr.action == HIT_PING_RADAR && TheRadar)
				{
					TheRadar->createEvent(&pos, RADAR_EVENT_INFORMATION, 8.0f);
					showToast("Pinged " + label + " on radar!", 1800);
				}
				else if (hr.action == HIT_JUMP_CAMERA && TheTacticalView && TheTerrainLogic != nullptr)
				{
					TheTacticalView->lookAt(&pos);
					if (TheRadar) TheRadar->createEvent(&pos, RADAR_EVENT_INFORMATION, 5.0f);
					CloseAPLogicMapOverlay();
				}
			}
			break;
		}
		case HIT_JUMP_FIRST_ACTIONABLE:
			for (Int i = 0; i < kMapCount; ++i)
			{
				auto it = g_view.snap.maps.find(kMapOrder[i]);
				if (it == g_view.snap.maps.end()) continue;
				for (size_t ci = 0; ci < it->second.camps.size(); ++ci)
				{
					const CampData& c = it->second.camps[ci];
					if (isInLogicState(effectiveCampState(c)))
					{
						g_view.selectedMap = kMapOrder[i];
						g_view.selectedCampKey = c.clusterKey;
						g_view.mapPinned.kind = INSPECT_CAMP;
						g_view.mapPinned.intArg = 0;
						g_view.mapPinned.strArg = kMapOrder[i];
						g_view.mapPinned.strArg2 = c.clusterKey;
						g_view.activeTab = TAB_MAP;
						g_view.zoom = 1.0f; g_view.panX = 0.0f; g_view.panY = 0.0f;
						g_view.inspectorScrollPx = 0;
						return;
					}
				}
			}
			break;
		case HIT_LEDGER_MAP_FILTER:
			g_view.ledgerMapFilter = hr.strArg;
			g_view.ledgerScrollRows = 0;
			break;
		case HIT_LEDGER_STATE_FILTER:
			g_view.ledgerStateFilter = hr.intArg;
			g_view.ledgerScrollRows = 0;
			break;
		case HIT_LEDGER_ROW:
			if (hr.strArg == "boss")
			{
				g_view.overallPinned = InspectTarget{};
				g_view.overallPinned.kind = INSPECT_BOSS_GATE;
				g_view.overallPinned.strArg = "boss";
				g_view.overallInspectorScrollPx = 0;
				g_view.activeTab = TAB_OVERVIEW;
				g_view.bossLaunchConfirmArmed = FALSE;
				break;
			}
			g_view.selectedMap = hr.strArg;
			if (hr.intArg == static_cast<Int>(INSPECT_TECH_BUILDING))
			{
				g_view.mapPinned.kind = INSPECT_TECH_BUILDING;
			}
			else
			{
				g_view.selectedCampKey = hr.strArg2;
				g_view.mapPinned.kind = hr.strArg2.empty() ? INSPECT_ENEMY_HQ : INSPECT_CAMP;
			}
			g_view.mapPinned.intArg = 0;
			g_view.mapPinned.strArg = hr.strArg;
			g_view.mapPinned.strArg2 = hr.strArg2;
			g_view.activeTab = TAB_MAP;
			g_view.zoom = 1.0f; g_view.panX = 0.0f; g_view.panY = 0.0f;
			g_view.inspectorScrollPx = 0;
			ensureValidSelection();
			break;
		case HIT_RELOAD_THEME:
			loadTheme(TRUE);
			break;
		default:
			break;
	}
}

static void cycleSelectedCamp(Int dir)
{
	auto mit = g_view.snap.maps.find(g_view.selectedMap);
	if (mit == g_view.snap.maps.end() || mit->second.camps.empty()) return;
	const auto& camps = mit->second.camps;
	Int cur = 0;
	for (size_t i = 0; i < camps.size(); ++i)
		if (camps[i].clusterKey == g_view.selectedCampKey) { cur = static_cast<Int>(i); break; }
	Int n = static_cast<Int>(camps.size());
	Int next = ((cur + dir) % n + n) % n;
	g_view.selectedCampKey = camps[next].clusterKey;
	g_view.mapPinned.kind = INSPECT_CAMP;
	g_view.mapPinned.intArg = 0;
	g_view.mapPinned.strArg = g_view.selectedMap;
	g_view.mapPinned.strArg2 = g_view.selectedCampKey;
	g_view.inspectorScrollPx = 0;
}

static WindowMsgHandledType handleKeyEvent(UnsignedByte key, UnsignedByte stateFlags)
{
	if (!BitIsSet(stateFlags, KEY_STATE_DOWN) && key != KEY_ESC)
		return MSG_IGNORED;
	if (key == KEY_ESC)
	{
		if (BitIsSet(stateFlags, KEY_STATE_UP))
		{
			if (g_view.generalPickerOpen)
				g_view.generalPickerOpen = FALSE;
			else
				closeActiveView();
			return MSG_HANDLED;
		}
		return MSG_HANDLED;
	}
	if (key == KEY_F9 && g_view.overlayVisible)
	{
		CloseAPLogicMapOverlay();
		return MSG_HANDLED;
	}
	if (key == KEY_F5)
	{
		loadTheme(TRUE);
		return MSG_HANDLED;
	}
	if (key == KEY_1) { g_view.activeTab = TAB_MAP; return MSG_HANDLED; }
	if (key == KEY_2) { g_view.activeTab = TAB_OVERVIEW; return MSG_HANDLED; }
	if (key == KEY_3) { g_view.activeTab = TAB_ITEMS; return MSG_HANDLED; }
	if (key == KEY_4) { g_view.activeTab = TAB_LEDGER; return MSG_HANDLED; }
	if (key == KEY_TAB && g_view.activeTab == TAB_MAP)
	{
		cycleSelectedCamp(1);
		return MSG_HANDLED;
	}
	return MSG_IGNORED;
}

} // anonymous namespace

// =============================================================================
// Public Canvas Draw & Input Callbacks
// =============================================================================
void APLogicMapCanvasDraw(GameWindow* window, WinInstanceData* /*instData*/)
{
	if (!window || !TheDisplay) return;
	pollFilesIfDue();
	ensureFonts();
	ensureValidSelection();

	Int dispW = static_cast<Int>(TheDisplay->getWidth());
	Int dispH = static_cast<Int>(TheDisplay->getHeight());
	if (dispW <= 0 || dispH <= 0) return;

	// Keep canvas exactly matched to live display resolution (no WND 800x600 distortion)
	Int curW = 0, curH = 0;
	window->winGetSize(&curW, &curH);
	if (curW != dispW || curH != dispH)
	{
		window->winSetPosition(0, 0);
		window->winSetSize(dispW, dispH);
	}

	Int mx = -1, my = -1;
	if (TheMouse)
	{
		const MouseIO* mio = TheMouse->getMouseStatus();
		if (mio) { mx = mio->pos.x; my = mio->pos.y; }
	}

	Bool isOverlay = g_view.overlayVisible && (window == g_view.overlayCanvas);
	const LogicMapTheme& th = g_view.theme;
	g_view.hits.clear();

	// Translucent fullscreen tactical backdrop
	TheDisplay->drawFillRect(0, 0, dispW, dispH,
		isOverlay ? th.backdropOverlay.toColor() : th.backdropShell.toColor());

	Int margin = sc(th.outerMarginPx1080, 8);
	RectI outer{ margin, margin, dispW - margin * 2, dispH - margin * 2 };

	Int bodyY = outer.y;
	drawHeaderAndGeneralStrip(outer, mx, my, isOverlay, bodyY);
	RectI body{ outer.x, bodyY, outer.w, (std::max)(sc(160), outer.y + outer.h - bodyY) };

	if (g_view.snap.maps.empty())
	{
		drawPanel(body.x, body.y, body.w, body.h, th.panelBg.toColor(), th.panelBorder.toColor(), TRUE);
		drawText(g_view.fontHeading, body.x + sc(24), body.y + body.h / 2 - sc(24),
			"No Archipelago seed loaded yet.", th.textPrimary.toColor(), body.w - sc(48), TRUE);
		drawText(g_view.fontBody, body.x + sc(24), body.y + body.h / 2 + sc(8),
			"Connect to a room via AP Connect or place Seed-Slot-Data.json + Logic-Map-State.json in UserData\\Archipelago.",
			th.textSecondary.toColor(), body.w - sc(48), TRUE);
	}
	else
	{
		switch (g_view.activeTab)
		{
			case TAB_OVERVIEW: drawOverviewTab(body, mx, my, isOverlay); break;
			case TAB_MAP:      drawMapIntelTab(body, mx, my, isOverlay); break;
			case TAB_ITEMS:    drawItemsTab(body, mx, my); break;
			case TAB_LEDGER:   drawLedgerTab(body, mx, my); break;
		}
	}

	// Floating General Picker Popover (renders on top of active tab when open)
	drawGeneralPickerPopover(dispW, dispH, mx, my);

	// Toast pill (anchored cleanly above the footer button row)
	if (!g_view.toastText.empty() && nowMs() < g_view.toastUntilMs)
	{
		Int tw = (std::min)(dispW - margin * 2, measureTextW(g_view.fontSmallBold, g_view.toastText) + sc(28));
		Int thH = sc(28, 20);
		Int tx = (dispW - tw) / 2;
		const Int footerClearance = (g_view.activeTab == TAB_OVERVIEW) ? sc(106, 78) : sc(74, 54);
		Int ty = (std::max)(outer.y + sc(60, 40), dispH - margin - footerClearance - thH);
		TheDisplay->drawFillRect(tx, ty, tw, thH, th.panelHeaderBg.withAlpha(245));
		TheDisplay->drawOpenRect(tx, ty, tw, thH, 1.5f, th.whatIfBorder.toColor());
		drawText(g_view.fontSmallBold, tx + sc(6), ty + (thH - measureTextH(g_view.fontSmallBold)) / 2,
			g_view.toastText, th.textPrimary.toColor(), tw - sc(12), TRUE);
	}
}

WindowMsgHandledType APLogicMapCanvasInput(
	GameWindow* /*window*/, UnsignedInt msg, WindowMsgData mData1, WindowMsgData mData2)
{
	if (msg == GWM_CHAR)
		return handleKeyEvent(static_cast<UnsignedByte>(mData1), static_cast<UnsignedByte>(mData2));

	Int mx = static_cast<Short>(LOLONGTOSHORT(mData1));
	Int my = static_cast<Short>(HILONGTOSHORT(mData1));
	if (TheMouse)
	{
		const MouseIO* mio = TheMouse->getMouseStatus();
		if (mio) { mx = mio->pos.x; my = mio->pos.y; }
	}

	if (msg == GWM_LEFT_DOWN || msg == GWM_RIGHT_DOWN)
	{
		Bool isRight = (msg == GWM_RIGHT_DOWN);
		// Clicking outside an open General Picker popover closes it cleanly first
		if (g_view.generalPickerOpen
			&& !g_view.generalPickerRect.contains(mx, my)
			&& !g_view.generalPickerAnchor.contains(mx, my))
		{
			g_view.generalPickerOpen = FALSE;
			return MSG_HANDLED;
		}
		Bool insideOpenPopover = g_view.generalPickerOpen && g_view.generalPickerRect.contains(mx, my);
		// Check top-most hit rect first (reverse draw order)
		for (Int i = static_cast<Int>(g_view.hits.size()) - 1; i >= 0; --i)
		{
			const HitRect& hr = g_view.hits[i];
			if (insideOpenPopover && hr.action != HIT_SELECT_GENERAL)
				continue;
			if (mx >= hr.x && my >= hr.y && mx < hr.x + hr.w && my < hr.y + hr.h)
			{
				if (isRight && hr.action != HIT_WHATIF_ITEM && hr.action != HIT_CYCLE_GENERAL && hr.action != HIT_TOGGLE_GENERAL_PICKER && hr.action != HIT_CYCLE_FILTER)
					break;
				handleHit(hr, isRight);
				return MSG_HANDLED;
			}
		}
		if (insideOpenPopover)
			return MSG_HANDLED; // swallow clicks on popover margins without hitting map/tabs behind it
		// Start map pan on right-click inside viewport
		if (isRight && g_view.activeTab == TAB_MAP && g_view.lastMapViewport.contains(mx, my))
		{
			g_view.draggingPan = TRUE;
			g_view.dragLastX = mx;
			g_view.dragLastY = my;
			return MSG_HANDLED;
		}
		return MSG_HANDLED; // modal: swallow clicks behind canvas
	}

	if (msg == GWM_RIGHT_DRAG)
	{
		if (g_view.draggingPan && g_view.lastMapViewport.w > 0 && g_view.lastMapViewport.h > 0)
		{
			Int dx = mx - g_view.dragLastX;
			Int dy = my - g_view.dragLastY;
			g_view.dragLastX = mx;
			g_view.dragLastY = my;
			Real denom = static_cast<Real>((std::min)(g_view.lastMapViewport.w, g_view.lastMapViewport.h));
			if (denom > 10.0f)
			{
				g_view.panX = (std::max)(-1.5f, (std::min)(1.5f, g_view.panX + dx / denom));
				g_view.panY = (std::max)(-1.5f, (std::min)(1.5f, g_view.panY + dy / denom));
			}
		}
		return MSG_HANDLED;
	}

	if (msg == GWM_RIGHT_UP || msg == GWM_MOUSE_LEAVING)
	{
		g_view.draggingPan = FALSE;
		return MSG_HANDLED;
	}

	if (msg == GWM_WHEEL_UP || msg == GWM_WHEEL_DOWN)
	{
		Bool up = (msg == GWM_WHEEL_UP);
		if (g_view.activeTab == TAB_MAP)
		{
			if (g_view.lastMapViewport.contains(mx, my))
			{
				g_view.zoom = up ? (std::min)(4.0f, g_view.zoom * 1.2f) : (std::max)(1.0f, g_view.zoom / 1.2f);
				if (g_view.zoom <= 1.02f) { g_view.zoom = 1.0f; g_view.panX = 0.0f; g_view.panY = 0.0f; }
				return MSG_HANDLED;
			}
			if (g_view.lastInspectorRect.contains(mx, my))
			{
				Int step = sc(38, 20);
				g_view.inspectorScrollPx = (std::max)(0, (std::min)(g_view.inspectorMaxScrollPx,
					g_view.inspectorScrollPx + (up ? -step : step)));
				return MSG_HANDLED;
			}
		}
		else if (g_view.activeTab == TAB_OVERVIEW)
		{
			Int step = sc(38, 20);
			if (g_view.lastOverallInspectorRect.contains(mx, my))
			{
				g_view.overallInspectorScrollPx = (std::max)(0, (std::min)(g_view.overallInspectorMaxScrollPx,
					g_view.overallInspectorScrollPx + (up ? -step : step)));
				return MSG_HANDLED;
			}
			if (g_view.lastOverallListRect.contains(mx, my))
			{
				g_view.overallListScrollPx = (std::max)(0, (std::min)(g_view.overallListMaxScrollPx,
					g_view.overallListScrollPx + (up ? -step : step)));
				return MSG_HANDLED;
			}
		}
		else if (g_view.activeTab == TAB_ITEMS && g_view.lastItemsScrollRect.contains(mx, my))
		{
			Int step = sc(44, 24);
			g_view.itemsScrollPx = (std::max)(0, (std::min)(g_view.itemsMaxScrollPx,
				g_view.itemsScrollPx + (up ? -step : step)));
			return MSG_HANDLED;
		}
		else if (g_view.activeTab == TAB_LEDGER && g_view.lastLedgerRect.contains(mx, my))
		{
			g_view.ledgerScrollRows = (std::max)(0, (std::min)(g_view.ledgerMaxScrollRows,
				g_view.ledgerScrollRows + (up ? -3 : 3)));
			return MSG_HANDLED;
		}
		return MSG_HANDLED;
	}

	if (msg == GWM_LEFT_UP || msg == GWM_LEFT_DOUBLE_CLICK || msg == GWM_LEFT_DRAG)
		return MSG_HANDLED;

	return MSG_IGNORED;
}

// =============================================================================
// Shell Mode Integration (APMissionIntel.wnd)
// =============================================================================
static void hideLegacySubtree(GameWindow* win)
{
	for (GameWindow* child = win ? win->winGetChild() : nullptr; child != nullptr; child = child->winGetNext())
	{
		child->winHide(TRUE);
		g_view.hiddenShellWindows.push_back(child);
		hideLegacySubtree(child);
	}
}

void APLogicMapAttachShell(WindowLayout* layout)
{
	APLogicMapDetachShell();
	if (!layout || !TheWindowManager || !TheDisplay) return;

	GameWindow* parent = layout->getFirstWindow();
	if (!parent) return;

	// Hide ALL legacy WND child panels/controls at runtime while keeping WND control contracts intact!
	hideLegacySubtree(parent);

	Int dispW = static_cast<Int>(TheDisplay->getWidth());
	Int dispH = static_cast<Int>(TheDisplay->getHeight());
	GameWindow* canvas = TheWindowManager->winCreate(
		parent,
		WIN_STATUS_ENABLED | WIN_STATUS_RIGHT_CLICK,
		0, 0, dispW, dispH,
		nullptr, nullptr);
	if (!canvas) return;

	canvas->winSetDrawFunc(APLogicMapCanvasDraw);
	canvas->winSetInputFunc(APLogicMapCanvasInput);
	canvas->winHide(FALSE);

	g_view.shellLayout = layout;
	g_view.shellCanvas = canvas;
	g_view.shellActive = TRUE;
	g_view.cachedDisplayH = 0;
	g_view.liveMissionMapKey.clear();
	g_view.mapImages.clear();
	g_view.unitCameos.clear();

	loadTheme(FALSE);
	loadLogicMapState(TRUE);
	ensureValidSelection();
	TheWindowManager->winSetFocus(canvas);
}

void APLogicMapUpdateShell()
{
	if (!g_view.shellActive) return;
	for (size_t i = 0; i < g_view.hiddenShellWindows.size(); ++i)
	{
		if (g_view.hiddenShellWindows[i] && !g_view.hiddenShellWindows[i]->winIsHidden())
			g_view.hiddenShellWindows[i]->winHide(TRUE);
	}
	pollFilesIfDue();
}

void APLogicMapDetachShell()
{
	if (g_view.shellCanvas && TheWindowManager)
	{
		TheWindowManager->winDestroy(g_view.shellCanvas);
	}
	g_view.shellCanvas = nullptr;
	g_view.hiddenShellWindows.clear();
	g_view.shellLayout = nullptr;
	g_view.shellActive = FALSE;
	g_view.draggingPan = FALSE;
	g_view.generalPickerOpen = FALSE;
	if (!g_view.overlayVisible)
		releaseScratchString();
}

WindowMsgHandledType APLogicMapHandleShellInput(
	GameWindow* window, UnsignedInt msg, WindowMsgData mData1, WindowMsgData mData2)
{
	if (!g_view.shellActive) return MSG_IGNORED;
	return APLogicMapCanvasInput(window, msg, mData1, mData2);
}

Bool APLogicMapIsShellActive()
{
	return g_view.shellActive;
}

Int APLogicMapConsumePreferredGeneralIndex()
{
	Int v = g_view.preferredGeneralIndex;
	g_view.preferredGeneralIndex = -1;
	return v;
}

// =============================================================================
// Mid-Mission Pauseable Modal Overlay (F9)
// =============================================================================
void APLogicMapOverlayInit(WindowLayout* layout, void* /*userData*/)
{
	if (!layout) return;
	GameWindow* root = layout->getFirstWindow();
	if (root && TheDisplay)
	{
		root->winSetPosition(0, 0);
		root->winSetSize(static_cast<Int>(TheDisplay->getWidth()), static_cast<Int>(TheDisplay->getHeight()));
		root->winSetStatus(WIN_STATUS_ENABLED | WIN_STATUS_ABOVE | WIN_STATUS_RIGHT_CLICK);
		root->winSetDrawFunc(APLogicMapCanvasDraw);
		root->winSetInputFunc(APLogicMapCanvasInput);
		g_view.overlayCanvas = root;
	}
}

void APLogicMapOverlayUpdate(WindowLayout* /*layout*/, void* /*userData*/)
{
	if (g_view.overlayVisible)
		pollFilesIfDue();
}

void APLogicMapOverlayShutdown(WindowLayout* /*layout*/, void* /*userData*/)
{
	g_view.overlayVisible = FALSE;
	g_view.overlayCanvas = nullptr;
}

WindowMsgHandledType APLogicMapOverlayInput(
	GameWindow* window, UnsignedInt msg, WindowMsgData mData1, WindowMsgData mData2)
{
	return APLogicMapCanvasInput(window, msg, mData1, mData2);
}

WindowMsgHandledType APLogicMapOverlaySystem(
	GameWindow* /*window*/, UnsignedInt msg, WindowMsgData mData1, WindowMsgData mData2)
{
	if (msg == GWM_INPUT_FOCUS)
	{
		if (mData1 == TRUE && mData2)
			*(Bool*)mData2 = TRUE;
		return MSG_HANDLED;
	}
	return MSG_IGNORED;
}

void ToggleAPLogicMapOverlay()
{
	if (g_view.overlayVisible)
	{
		CloseAPLogicMapOverlay();
		return;
	}
	if (!TheGameLogic || !TheGameLogic->isInGame() || TheGameLogic->isInShellGame()
		|| TheGameLogic->isLoadingMap() || TheGameLogic->isIntroMoviePlaying())
		return;
	if (!TheWindowManager || !TheDisplay)
		return;

	if (!g_view.overlayLayout)
	{
		g_view.overlayLayout = TheWindowManager->winCreateLayout("Menus/APLogicMapOverlay.wnd");
		if (!g_view.overlayLayout)
			return;
		g_view.overlayLayout->runInit();
	}

	g_view.overlayVisible = TRUE;
	g_view.cachedDisplayH = 0;
	g_view.draggingPan = FALSE;
	g_view.mapImages.clear();
	g_view.unitCameos.clear();
	loadTheme(FALSE);
	loadLogicMapState(TRUE);

	// Auto-focus currently loaded Challenge map & active player general!
	g_view.liveMissionMapKey = detectLiveChallengeMapKey();
	if (!g_view.liveMissionMapKey.empty()
		&& g_view.snap.maps.find(g_view.liveMissionMapKey) != g_view.snap.maps.end())
	{
		if (g_view.liveMissionMapKey == "boss")
		{
			g_view.overallPinned = InspectTarget{};
			g_view.overallPinned.kind = INSPECT_BOSS_GATE;
			g_view.overallPinned.strArg = "boss";
			g_view.overallInspectorScrollPx = 0;
			g_view.activeTab = TAB_OVERVIEW;
			g_view.bossLaunchConfirmArmed = FALSE;
		}
		else
		{
			if (g_view.selectedMap != g_view.liveMissionMapKey)
			{
				g_view.selectedMap = g_view.liveMissionMapKey;
				g_view.selectedCampKey.clear();
				g_view.mapPinned = InspectTarget{};
			}
			g_view.activeTab = TAB_MAP;
		}
	}
	if (ThePlayerList && ThePlayerList->getLocalPlayer() && ThePlayerList->getLocalPlayer()->getPlayerTemplate())
	{
		std::string pg = generalKeyFromTemplateName(ThePlayerList->getLocalPlayer()->getPlayerTemplate()->getName());
		if (!pg.empty())
			g_view.selectedGeneral = pg;
	}
	ensureValidSelection();

	// Auto-pause single-player games when opening the overlay
	g_view.overlayPausedGame = FALSE;
	if (!TheGameLogic->isInMultiplayerGame() && !TheGameLogic->isGamePaused())
	{
		TheGameLogic->setGamePaused(TRUE);
		g_view.overlayPausedGame = TRUE;
	}

	if (TheMouse)
		TheMouse->setCursor(Mouse::ARROW);
	g_view.overlayLayout->hide(FALSE);
	g_view.overlayLayout->bringForward();
	if (g_view.overlayCanvas)
		TheWindowManager->winSetFocus(g_view.overlayCanvas);
}

void OpenAPLogicMapOverlayFromPauseMenu()
{
	if (g_view.overlayVisible || !TheGameLogic || TheGameLogic->isInMultiplayerGame())
		return;
	ToggleAPLogicMapOverlay();
	if (!g_view.overlayVisible)
		return;
	// The ESC pause menu already paused the game and unpauses it itself; the overlay must never do either.
	if (!TheGameLogic->isGamePaused())
		TheGameLogic->setGamePaused(TRUE);
	g_view.overlayPausedGame = FALSE;
}

void CloseAPLogicMapOverlay()
{
	if (!g_view.overlayVisible) return;
	g_view.overlayVisible = FALSE;
	g_view.draggingPan = FALSE;
	g_view.generalPickerOpen = FALSE;
	if (g_view.overlayLayout)
		g_view.overlayLayout->hide(TRUE);
	if (g_view.overlayPausedGame && TheGameLogic && !TheGameLogic->isInMultiplayerGame())
	{
		TheGameLogic->setGamePaused(FALSE);
	}
	g_view.overlayPausedGame = FALSE;
}

void DestroyAPLogicMapOverlay()
{
	CloseAPLogicMapOverlay();
	if (g_view.overlayLayout)
	{
		g_view.overlayLayout->destroyWindows();
		deleteInstance(g_view.overlayLayout);
		g_view.overlayLayout = nullptr;
	}
	g_view.overlayCanvas = nullptr;
	g_view.liveMissionMapKey.clear();
	if (!g_view.shellActive)
		releaseScratchString();
}

Bool IsAPLogicMapOverlayVisible()
{
	return g_view.overlayVisible;
}

// =============================================================================
// Optional Live HUD Minimap Logic-Color Hook
// =============================================================================
Bool IsAPLogicMapRadarColorsEnabled()
{
	return g_view.radarLogicColors;
}

void SetAPLogicMapRadarColorsEnabled(Bool enabled)
{
	g_view.radarLogicColors = enabled;
}

Bool APLogicMapLookupCampRadarColor(const AsciiString& clusterKey, Color* outColor)
{
	if (!g_view.radarLogicColors || !outColor || clusterKey.isEmpty())
		return FALSE;
	pollFilesIfDue();
	std::string mk = g_view.liveMissionMapKey.empty() ? detectLiveChallengeMapKey() : g_view.liveMissionMapKey;
	if (mk.empty()) return FALSE;
	auto mit = g_view.snap.maps.find(mk);
	if (mit == g_view.snap.maps.end()) return FALSE;
	for (size_t i = 0; i < mit->second.camps.size(); ++i)
	{
		const CampData& c = mit->second.camps[i];
		if (clusterKey.compareNoCase(c.clusterKey.c_str()) == 0)
		{
			Int tot, sav, conf, rem, hnt;
			computeLiveCampCounts(c, tot, sav, conf, rem, hnt);
			std::string st = effectiveCampState(c);
			if (hnt > 0 && !isClearedState(st))
				*outColor = hintRgba(c.hintFlags).toColor();
			else
				*outColor = stateRgba(st).toColor();
			return TRUE;
		}
	}
	return FALSE;
}

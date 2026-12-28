/*
**	Command & Conquer Generals Zero Hour(tm)
**	Copyright 2025 Electronic Arts Inc.
**
**	This program is free software: you can redistribute it and/or modify
**	it under the terms of the GNU General Public License as published by
**	the Free Software Foundation, either version 3 of the License, or
**	(at your option) any later version.
**
**	This program is distributed in the hope that it will be useful,
**	but WITHOUT ANY WARRANTY; without even the implied warranty of
**	MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
**	GNU General Public License for more details.
**
**	You should have received a copy of the GNU General Public License
**	along with this program.  If not, see <http://www.gnu.org/licenses/>.
*/

#include "PreRTS.h"

#include "GameClient/WindowLayout.h"
#include "GameClient/Gadget.h"
#include "GameClient/GadgetComboBox.h"
#include "GameClient/GadgetListBox.h"
#include "GameClient/GadgetPushButton.h"
#include "GameClient/GadgetStaticText.h"
#include "GameClient/GadgetTextEntry.h"
#include "GameClient/Display.h"
#include "GameClient/Shell.h"
#include "GameClient/KeyDefs.h"
#include "GameClient/GameWindowManager.h"
#include "GameClient/GameText.h"
#include "GameClient/GameWindowTransitions.h"
#include "GameClient/Image.h"
#include "GameClient/GameFont.h"
#include "GameClient/GlobalLanguage.h"
#include "GameClient/DisplayString.h"
#include "Common/NameKeyGenerator.h"
#include "GameLogic/ArchipelagoState.h"
#include "GameLogic/ArchipelagoJson.h"
#include "GameLogic/APMapNames.h"
#include "GameLogic/APBridgeStatus.h"
#ifdef _WIN32
#include "GameLogic/APPrivateBridgeMenu.h"
#endif
#include "Common/GlobalData.h"
#include "Common/ThingFactory.h"
#include "Common/ThingTemplate.h"
#include "GameClient/CampaignManager.h"
#include "GameClient/ChallengeGenerals.h"
#include "GameClient/APLogicMapView.h"

#include <stdio.h>
#include <stdlib.h>
#include <ctype.h>
#include <fstream>
#include <string>
#include <vector>
#include <time.h>

Image *getMapPreviewImage( AsciiString mapName );

namespace
{
#ifdef _WIN32
    APPrivateBridge::Worker s_privateWorker;
    std::string s_privateInstance;
#endif
	const char *const AP_FIXTURE_PATH = "Data\\Archipelago\\APShellReviewFixture.json";
	const char *const AP_REVIEW_FLAG_PATH = "UserData\\Archipelago\\APShellReviewOpen.txt";
	// Shared shell palette: mirrors ap_logic_map_theme.json (Zero Hour Classic Remastered v9)
	// so the AP Deck, Connection and Check Tracker screens match the Logic Map.
	const Color AP_LIST_COLOR = GameMakeColor(228, 234, 242, 255);   // textPrimary
	const Color AP_CHECKED_COLOR = GameMakeColor(150, 218, 84, 255); // stateGreen
	const Color AP_GREEN_COLOR = GameMakeColor(150, 218, 84, 255);   // stateGreen
	const Color AP_YELLOW_COLOR = GameMakeColor(246, 204, 70, 255);  // stateYellow
	const Color AP_RED_COLOR = GameMakeColor(240, 102, 98, 255);     // stateRed
	const Color AP_LOCKED_COLOR = GameMakeColor(146, 154, 168, 255); // stateUnknown
	const Color AP_INFO_COLOR = GameMakeColor(192, 202, 216, 255);   // textSecondary
	const Color AP_MUTED_COLOR = GameMakeColor(154, 166, 184, 255);  // textMuted
	const Color AP_SAVED_COLOR = GameMakeColor(84, 182, 174, 255);   // stateClearedSaved
	const Color AP_GROUP_COLOR = GameMakeColor(220, 242, 128, 255);  // cornerTick accent
	const Color AP_PILL_BORDER_COLOR = GameMakeColor(102, 118, 140, 215);
	const char *const AP_SCALED_FONT_MARKER = "APResolutionScaledFont";
	const Int AP_GENERAL_COUNT = 8;
	const char *const AP_GENERAL_LABELS[AP_GENERAL_COUNT] = { "Air Force", "Laser", "Superweapons", "Tank", "Nuke", "Stealth", "Toxin", "Boss" };
	const char *const AP_GENERAL_HEADINGS[AP_GENERAL_COUNT] = { "AIR FORCE GENERAL", "LASER GENERAL", "SUPERWEAPON GENERAL", "TANK GENERAL", "NUKE GENERAL", "STEALTH GENERAL", "TOXIN GENERAL", "BOSS GENERAL" };
	const Int AP_MARKER_COUNT = 9;

	enum APScreenKind
	{
		AP_SCREEN_HUB = 0,
		AP_SCREEN_CONNECT,
		AP_SCREEN_MISSION_INTEL,
		AP_SCREEN_CHECK_TRACKER,
		AP_SCREEN_COUNT
	};

	struct APConnectionFixture
	{
		AsciiString state;
		AsciiString host;
		AsciiString port;
		AsciiString slot;
		AsciiString playerName;
		AsciiString lastError;
	};

	struct APDeckFixture
	{
		AsciiString hint;
		Int completedCheckCount;
		Int pendingCheckCount;
		AsciiString playerSlotLabel;

		APDeckFixture() : completedCheckCount(-1), pendingCheckCount(-1) {}
	};

	struct APMissionSelectorOption
	{
		AsciiString id;
		AsciiString label;
	};

	struct APMissionSelectorFixture
	{
		AsciiString currentId;
		std::vector<APMissionSelectorOption> options;
	};

	struct APClusterFixture
	{
		AsciiString id;
		AsciiString label;
		AsciiString status;
		std::vector<AsciiString> missingTypes;
		Int markerX;
		Int markerY;
		Bool selected;

		APClusterFixture() : markerX(0), markerY(0), selected(FALSE) {}
	};

	struct APMissionFixture
	{
		AsciiString id;
		AsciiString label;
		AsciiString status;
		std::vector<AsciiString> holdMissing;
		std::vector<AsciiString> winMissing;
		AsciiString minimapImage;
		AsciiString emblemImage;
		AsciiString emblemAbbrev;
		Bool selected;
		std::vector<APClusterFixture> clusters;
		Bool entryAllowed;

		APMissionFixture() : selected(FALSE), entryAllowed(FALSE) {}
	};

	struct APCheckFixture
	{
		AsciiString id;
		AsciiString label;
		AsciiString source;
		AsciiString templateName;
		Bool checked;
		Bool acknowledged;
		APCheckFixture() : checked(FALSE), acknowledged(FALSE) {}
	};

	struct APFixtureData
	{
		APDeckFixture deck;
		APConnectionFixture connection;
		APMissionSelectorFixture missionSelector;
		std::vector<APMissionFixture> missions;
		std::vector<APCheckFixture> checks;
		Bool loaded;

		APFixtureData() : loaded(FALSE) {}
	};

	struct APScreenState
	{
		Bool buttonPushed;
		Bool isShuttingDown;
		Bool isPopulating;
		Int selectedMissionIndex;
		Int selectedClusterIndex;

		APScreenState() : buttonPushed(FALSE), isShuttingDown(FALSE), isPopulating(FALSE), selectedMissionIndex(-1), selectedClusterIndex(-1) {}
	};

	static APFixtureData s_fixture;
	static APFixtureData s_playerData;
	static APBridgeStatus::Snapshot s_bridgeStatus;
	static std::string s_playerIdentity;
	static time_t s_playerRefreshTime = 0;
	// Mission Intel is a native-state view, not part of the retained shell review fixture.
	static APFixtureData s_missionData;
	static AsciiString s_missionSeed, s_missionSlot, s_missionSourceHash;
	static APScreenState s_screenStates[AP_SCREEN_COUNT];
	static Bool s_reviewCaptureDone = FALSE;

	static UnicodeString toUnicode(const AsciiString &value)
	{
		UnicodeString text;
		text.translate(value);
		return text;
	}

	static UnicodeString toUnicode(const std::string &value)
	{
		UnicodeString text;
		text.translate(AsciiString(value.c_str()));
		return text;
	}

	static std::string readTextFile(const char *path)
	{
		std::ifstream input(path, std::ios::binary);
		if (!input)
			return std::string();

		std::string content;
		char buffer[1024];
		while (input.read(buffer, sizeof(buffer)))
			content.append(buffer, static_cast<size_t>(input.gcount()));
		if (input.gcount() > 0)
			content.append(buffer, static_cast<size_t>(input.gcount()));
		return content;
	}

	static AsciiString readReviewTarget()
	{
		std::string content = readTextFile(AP_REVIEW_FLAG_PATH);
		if (content.empty())
			return AsciiString::TheEmptyString;

		size_t newline = content.find_first_of("\r\n");
		if (newline != std::string::npos)
			content.resize(newline);

		size_t begin = 0;
		while (begin < content.size() && isspace(static_cast<unsigned char>(content[begin])))
			++begin;

		size_t end = content.size();
		while (end > begin && isspace(static_cast<unsigned char>(content[end - 1])))
			--end;

		if (begin >= end)
			return AsciiString::TheEmptyString;

		return AsciiString(content.substr(begin, end - begin).c_str());
	}

	static AsciiString readJsonString(const ArchipelagoJson::JsonValue *obj, const char *key)
	{
		const ArchipelagoJson::JsonValue *v = obj ? obj->get(key) : nullptr;
		return (v && v->type == ArchipelagoJson::JsonValue::JSON_STRING) ? AsciiString(v->stringValue.c_str()) : AsciiString::TheEmptyString;
	}

	static Bool readJsonBool(const ArchipelagoJson::JsonValue *obj, const char *key, Bool defaultValue)
	{
		const ArchipelagoJson::JsonValue *v = obj ? obj->get(key) : nullptr;
		return (v && v->type == ArchipelagoJson::JsonValue::JSON_BOOL) ? (v->boolValue ? TRUE : FALSE) : defaultValue;
	}

	static Int readJsonInt(const ArchipelagoJson::JsonValue *obj, const char *key, Int defaultValue)
	{
		const ArchipelagoJson::JsonValue *v = obj ? obj->get(key) : nullptr;
		return (v && v->type == ArchipelagoJson::JsonValue::JSON_NUMBER) ? static_cast<Int>(v->numberValue) : defaultValue;
	}

	static std::vector<AsciiString> readJsonStringArray(const ArchipelagoJson::JsonValue *obj, const char *key)
	{
		std::vector<AsciiString> items;
		const ArchipelagoJson::JsonValue *v = obj ? obj->get(key) : nullptr;
		if (!v || v->type != ArchipelagoJson::JsonValue::JSON_ARRAY)
			return items;
		for (size_t i = 0; i < v->arrayValue.size(); ++i)
		{
			if (v->arrayValue[i].type == ArchipelagoJson::JsonValue::JSON_STRING)
				items.push_back(AsciiString(v->arrayValue[i].stringValue.c_str()));
		}
		return items;
	}

	static AsciiString joinValues(const std::vector<AsciiString> &values, const char *emptyText)
	{
		if (values.empty())
			return AsciiString(emptyText);

		AsciiString joined(values.front());
		for (size_t index = 1; index < values.size(); ++index)
		{
			joined.concat(", ");
			joined.concat(values[index]);
		}
		return joined;
	}

	static AsciiString formatCheckSummary(const APFixtureData &fixture)
	{
		Int checked = 0;
		for (size_t index = 0; index < fixture.checks.size(); ++index)
			if (fixture.checks[index].checked)
				++checked;
		AsciiString summary;
		summary.format("Completed %d of %d checks", checked, static_cast<Int>(fixture.checks.size()));
		return summary;
	}

	static Int countCompletedChecks(const APFixtureData &fixture)
	{
		Int checked = 0;
		for (size_t index = 0; index < fixture.checks.size(); ++index)
			if (fixture.checks[index].checked)
				++checked;
		return checked;
	}

	static Int countAvailableMissions(const APFixtureData &fixture)
	{
		Int available = 0;
		for (size_t index = 0; index < fixture.missions.size(); ++index)
		{
			if (fixture.missions[index].status.compareNoCase("locked") != 0)
				++available;
		}
		return available;
	}

	static AsciiString formatMissingValue(const std::vector<AsciiString> &values)
	{
		return joinValues(values, "None");
	}

	static void loadFixtureData()
	{
		if (s_fixture.loaded)
			return;

		s_fixture = APFixtureData();
		s_fixture.deck.hint = "Review shell only. Live sync and launch stay offline.";
		s_fixture.connection.state = "disconnected";
		s_fixture.connection.host = "localhost";
		s_fixture.connection.port = "38281";
		s_fixture.connection.slot = "slot";
		s_fixture.connection.playerName = "Unknown";

		std::string content = readTextFile(AP_FIXTURE_PATH);
		if (content.empty())
		{
			s_fixture.loaded = TRUE;
			return;
		}

		ArchipelagoJson::JsonValue root;
		std::string parseError;
		if (!ArchipelagoJson::JsonParser(content).parse(root, parseError) || root.type != ArchipelagoJson::JsonValue::JSON_OBJECT)
		{
			s_fixture.loaded = TRUE;
			return;
		}

		if (const ArchipelagoJson::JsonValue *deck = root.get("deck"))
		{
			s_fixture.deck.hint = readJsonString(deck, "hint");
			s_fixture.deck.completedCheckCount = readJsonInt(deck, "completed_check_count", -1);
			s_fixture.deck.pendingCheckCount = readJsonInt(deck, "pending_check_count", -1);
			s_fixture.deck.playerSlotLabel = readJsonString(deck, "player_slot_label");
		}

		if (const ArchipelagoJson::JsonValue *conn = root.get("connection"))
		{
			s_fixture.connection.state = readJsonString(conn, "state");
			s_fixture.connection.host = readJsonString(conn, "host");
			s_fixture.connection.port = readJsonString(conn, "port");
			s_fixture.connection.slot = readJsonString(conn, "slot");
			s_fixture.connection.playerName = readJsonString(conn, "player_name");
			s_fixture.connection.lastError = readJsonString(conn, "last_error");
		}

		if (const ArchipelagoJson::JsonValue *selector = root.get("mission_selector"))
		{
			s_fixture.missionSelector.currentId = readJsonString(selector, "current_id");
			const ArchipelagoJson::JsonValue *opts = selector->get("options");
			if (opts && opts->type == ArchipelagoJson::JsonValue::JSON_ARRAY)
			{
				for (size_t optionIndex = 0; optionIndex < opts->arrayValue.size(); ++optionIndex)
				{
					const ArchipelagoJson::JsonValue &optVal = opts->arrayValue[optionIndex];
					APMissionSelectorOption option;
					option.id = readJsonString(&optVal, "id");
					option.label = readJsonString(&optVal, "label");
					s_fixture.missionSelector.options.push_back(option);
				}
			}
		}

		if (const ArchipelagoJson::JsonValue *missions = root.get("missions"); missions && missions->type == ArchipelagoJson::JsonValue::JSON_ARRAY)
		{
			for (size_t index = 0; index < missions->arrayValue.size(); ++index)
			{
				const ArchipelagoJson::JsonValue &mVal = missions->arrayValue[index];
				APMissionFixture mission;
				mission.id = readJsonString(&mVal, "id");
				mission.label = readJsonString(&mVal, "label");
				mission.status = readJsonString(&mVal, "status");
				mission.holdMissing = readJsonStringArray(&mVal, "hold_missing");
				mission.winMissing = readJsonStringArray(&mVal, "win_missing");
				mission.minimapImage = readJsonString(&mVal, "minimap_image");
				mission.emblemImage = readJsonString(&mVal, "emblem_image");
				mission.emblemAbbrev = readJsonString(&mVal, "emblem_abbrev");
				mission.selected = readJsonBool(&mVal, "selected", FALSE);
				const ArchipelagoJson::JsonValue *clusters = mVal.get("clusters");
				if (clusters && clusters->type == ArchipelagoJson::JsonValue::JSON_ARRAY)
				{
					for (size_t clusterIndex = 0; clusterIndex < clusters->arrayValue.size(); ++clusterIndex)
					{
						const ArchipelagoJson::JsonValue &cVal = clusters->arrayValue[clusterIndex];
						APClusterFixture cluster;
						cluster.id = readJsonString(&cVal, "id");
						cluster.label = readJsonString(&cVal, "label");
						cluster.status = readJsonString(&cVal, "state");
						cluster.missingTypes = readJsonStringArray(&cVal, "missing_types");
						cluster.markerX = readJsonInt(&cVal, "marker_x", 0);
						cluster.markerY = readJsonInt(&cVal, "marker_y", 0);
						cluster.selected = readJsonBool(&cVal, "selected", FALSE);
						mission.clusters.push_back(cluster);
					}
				}
				s_fixture.missions.push_back(mission);
			}
		}

		if (const ArchipelagoJson::JsonValue *checks = root.get("checks"); checks && checks->type == ArchipelagoJson::JsonValue::JSON_ARRAY)
		{
			for (size_t index = 0; index < checks->arrayValue.size(); ++index)
			{
				const ArchipelagoJson::JsonValue &chVal = checks->arrayValue[index];
				APCheckFixture check;
				check.id = readJsonString(&chVal, "id");
				check.label = readJsonString(&chVal, "label");
				check.source = readJsonString(&chVal, "source");
				check.checked = readJsonBool(&chVal, "checked", FALSE);
				s_fixture.checks.push_back(check);
			}
		}

		s_fixture.loaded = TRUE;
	}

	static GameWindow *findWindow(const char *name)
	{
		NameKeyType id = TheNameKeyGenerator->nameToKey(name);
		return TheWindowManager->winGetWindowFromId(nullptr, id);
	}

	static void setStaticText(const char *name, const AsciiString &text)
	{
		GameWindow *window = findWindow(name);
		if (window != nullptr)
			GadgetStaticTextSetText(window, toUnicode(text));
	}

	static Int defaultSelectedMissionIndex()
	{
		if (!s_missionData.missionSelector.currentId.isEmpty())
		{
			for (size_t index = 0; index < s_missionData.missions.size(); ++index)
			{
				if (s_missionData.missions[index].id.compareNoCase(s_missionData.missionSelector.currentId) == 0)
					return static_cast<Int>(index);
			}
		}
		for (size_t index = 0; index < s_missionData.missions.size(); ++index)
			if (s_missionData.missions[index].selected)
				return static_cast<Int>(index);
		return s_missionData.missions.empty() ? -1 : 0;
	}

	static Int findMissionIndexById(const AsciiString &missionId)
	{
		if (missionId.isEmpty())
			return -1;
		for (size_t index = 0; index < s_missionData.missions.size(); ++index)
		{
			if (s_missionData.missions[index].id.compareNoCase(missionId) == 0)
				return static_cast<Int>(index);
		}
		return -1;
	}

	static Int defaultSelectedClusterIndex(const APMissionFixture &mission)
	{
		for (size_t index = 0; index < mission.clusters.size(); ++index)
			if (mission.clusters[index].selected)
				return static_cast<Int>(index);
		return mission.clusters.empty() ? -1 : 0;
	}

	static Color missionStatusColor(const AsciiString &status)
	{
		if (status.compareNoCase("available") == 0)
			return AP_INFO_COLOR;
		if (status.compareNoCase("completed") == 0 || status.compareNoCase("win") == 0)
			return AP_GREEN_COLOR;
		if (status.compareNoCase("hold") == 0)
			return AP_YELLOW_COLOR;
		return AP_LOCKED_COLOR;
	}

	static Color clusterStatusColor(const AsciiString &status)
	{
		if (status.compareNoCase("unknown") == 0)
			return AP_MUTED_COLOR;
		if (status.compareNoCase("green") == 0)
			return AP_GREEN_COLOR;
		if (status.compareNoCase("yellow") == 0)
			return AP_YELLOW_COLOR;
		return AP_RED_COLOR;
	}

	static std::string readBridgeStatus()
	{
		if (!TheGlobalData) return std::string();
		AsciiString path = TheGlobalData->getPath_UserData();
		path.concat("Archipelago\\Bridge-Status.json");
		std::ifstream input(path.str(), std::ios::binary);
		std::string bytes;
		char buffer[4096];
		while (input && bytes.size() <= APBridgeStatus::MAX_BYTES)
		{
			input.read(buffer, sizeof(buffer));
			bytes.append(buffer, static_cast<size_t>(input.gcount()));
		}
		return bytes;
	}

	static Bool refreshPlayerData(Bool force = FALSE)
	{
		const time_t now = time(NULL);
		if (!force && now == s_playerRefreshTime) return FALSE;
		s_playerRefreshTime = now;
		APFixtureData next;
		APBridgeStatus::Identity identity;
#ifdef _WIN32
        identity.bridgeInstance = s_privateInstance;
#endif
		std::map<std::string, int> selectedIds;
		const ArchipelagoSlotData* data = TheArchipelagoState
			? TheArchipelagoState->getMissionSelectionSlotData() : NULL;
		if (data)
		{
			next.loaded = TRUE;
			identity.seed = data->getSeedId().str();
			identity.slot = data->getSlotName().str();
			identity.nonce = data->getSessionNonce().str();
			identity.sourceHash = data->getSourceHash().str();
			identity.combatHash = data->getCombatProfileHash().str();
			next.connection.slot = data->getSlotName();
			const char* keys[] = { "air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin", "boss" };
			const char* labels[] = { "Air Force", "Laser", "Superweapons", "Tank", "Nuke", "Stealth", "Toxin", "Boss" };
			for (size_t i = 0; i < 8; ++i)
			{
				const ArchipelagoSlotMap* map = data->findMapByKey(keys[i]);
				if (!map) continue;
				if (std::strcmp(keys[i], "boss") != 0)
				{
					APCheckFixture victory;
					victory.id = map->missionRuntimeKey;
					victory.label = "Mission victory";
					victory.source = labels[i];
					victory.checked = TheArchipelagoState->isCheckComplete(victory.id);
					next.checks.push_back(victory);
					selectedIds[victory.id.str()] = map->missionApLocationId;
					identity.selectedLocations.insert(map->missionApLocationId);
					for (size_t v = 0; v < map->perGeneralVictories.size(); ++v)
					{
						const ArchipelagoSlotPerGeneralVictory& pv = map->perGeneralVictories[v];
						if (pv.runtimeKey.isEmpty() || pv.apLocationId <= 0) continue;
						APCheckFixture row;
						row.id = pv.runtimeKey;
						row.label = "General victory (";
						row.label.concat(pv.generalKey);
						row.label.concat(")");
						row.source = labels[i];
						row.checked = TheArchipelagoState->isCheckComplete(row.id);
						next.checks.push_back(row);
						selectedIds[row.id.str()] = pv.apLocationId;
						identity.selectedLocations.insert(pv.apLocationId);
					}
				}
				for (size_t c = 0; c < map->clusters.size(); ++c)
				{
					const ArchipelagoSlotCluster& cluster = map->clusters[c];
					if (!cluster.pairChecks.empty())
					{
						for (std::map<AsciiString, ArchipelagoSlotPairChecks>::const_iterator pit = cluster.pairChecks.begin();
							pit != cluster.pairChecks.end(); ++pit)
						{
							const ArchipelagoSlotPairChecks& pair = pit->second;
							if (!pair.clearRuntimeKey.isEmpty() && pair.clearApLocationId > 0)
							{
								APCheckFixture row;
								row.id = pair.clearRuntimeKey;
								row.label = cluster.tier;
								row.label.concat(" camp clear (");
								row.label.concat(pair.generalKey);
								row.label.concat(")");
								row.source = labels[i];
								row.checked = TheArchipelagoState->isCheckComplete(row.id);
								next.checks.push_back(row);
								selectedIds[row.id.str()] = pair.clearApLocationId;
								identity.selectedLocations.insert(pair.clearApLocationId);
							}
							else
							{
								for (size_t u = 0; u < pair.units.size(); ++u)
								{
									const ArchipelagoSlotPairUnitCheck& pairUnit = pair.units[u];
									APCheckFixture row;
									row.id = pairUnit.runtimeKey;
									row.label = cluster.tier;
									row.label.concat(" camp (");
									row.label.concat(pair.generalKey);
									row.label.concat(")");
									for (size_t su = 0; su < cluster.units.size(); ++su)
									{
										if (cluster.units[su].unitKey == pairUnit.unitKey)
										{
											row.templateName = cluster.units[su].defenderTemplate;
											break;
										}
									}
									row.source = labels[i];
									row.checked = TheArchipelagoState->isCheckComplete(row.id);
									next.checks.push_back(row);
									selectedIds[row.id.str()] = pairUnit.apLocationId;
									identity.selectedLocations.insert(pairUnit.apLocationId);
								}
							}
						}
					}
					else if (!cluster.clearRuntimeKey.isEmpty() && cluster.clearApLocationId > 0
						&& cluster.checkMode.compareNoCase("per_camp") == 0)
					{
						APCheckFixture row;
						row.id = cluster.clearRuntimeKey;
						row.label = cluster.tier;
						row.label.concat(" camp clear");
						row.source = labels[i];
						row.checked = TheArchipelagoState->isCheckComplete(row.id);
						next.checks.push_back(row);
						selectedIds[row.id.str()] = cluster.clearApLocationId;
						identity.selectedLocations.insert(cluster.clearApLocationId);
					}
					else
					{
						for (size_t u = 0; u < cluster.units.size(); ++u)
						{
							const ArchipelagoSlotUnit& unit = cluster.units[u];
							APCheckFixture row;
							row.id = unit.runtimeKey;
							row.label = cluster.tier;
							row.label.concat(" camp");
							row.templateName = unit.defenderTemplate;
							row.source = labels[i];
							row.checked = TheArchipelagoState->isCheckComplete(row.id);
							next.checks.push_back(row);
							selectedIds[row.id.str()] = unit.apLocationId;
							identity.selectedLocations.insert(unit.apLocationId);
						}
					}
				}
				for (size_t b = 0; b < map->capturedBuildings.size(); ++b)
				{
					const ArchipelagoSlotCapturedBuilding& tb = map->capturedBuildings[b];
					if (tb.runtimeKey.isEmpty() || tb.apLocationId <= 0) continue;
					APCheckFixture row;
					row.id = tb.runtimeKey;
					row.label = "Tech: ";
					row.label.concat(tb.label.isEmpty() ? tb.buildingKey : tb.label);
					row.templateName = tb.templateName;
					row.source = labels[i];
					row.checked = TheArchipelagoState->isCheckComplete(row.id);
					next.checks.push_back(row);
					selectedIds[row.id.str()] = tb.apLocationId;
					identity.selectedLocations.insert(tb.apLocationId);
				}
			}
		}
		APBridgeStatus::Snapshot status = APBridgeStatus::parse(readBridgeStatus(), identity, static_cast<double>(now));
#ifdef _WIN32
        if (!s_privateInstance.empty())
        {
            APPrivateBridge::Worker::Phase phase = s_privateWorker.phase();
            status = APBridgeStatus::requireOwnedState(status, phase == APPrivateBridge::Worker::Ready,
                phase == APPrivateBridge::Worker::Starting, phase == APPrivateBridge::Worker::Stopping);
        }
#endif
		if (data)
		{
			for (size_t i = 0; i < next.checks.size(); ++i)
			{
				// Resolve only already-selected canonical IDs; no completion is written.
				next.checks[i].acknowledged = status.acknowledged.count(selectedIds[next.checks[i].id.str()]) != 0;
				next.checks[i].checked = next.checks[i].checked || next.checks[i].acknowledged;
			}
		}
		const std::string session = identity.seed + "\n" + identity.slot + "\n" + identity.nonce
			+ "\n" + identity.sourceHash + "\n" + identity.combatHash;
		Bool changed = next.loaded != s_playerData.loaded || session != s_playerIdentity
			|| status.state != s_bridgeStatus.state || status.message != s_bridgeStatus.message
			|| next.checks.size() != s_playerData.checks.size();
		for (size_t i = 0; !changed && i < next.checks.size(); ++i)
			changed = next.checks[i].id != s_playerData.checks[i].id
				|| next.checks[i].label != s_playerData.checks[i].label
				|| next.checks[i].templateName != s_playerData.checks[i].templateName
				|| next.checks[i].checked != s_playerData.checks[i].checked
				|| next.checks[i].acknowledged != s_playerData.checks[i].acknowledged;
		s_playerData = next;
		s_playerIdentity = session;
		s_bridgeStatus = status;
		return changed;
	}

	static Color connectionStatusColor()
	{
		if (s_bridgeStatus.state == "connected")
			return AP_GREEN_COLOR;
		if (s_bridgeStatus.state == "connecting" || s_bridgeStatus.state == "syncing" || s_bridgeStatus.state == "reconnecting")
			return AP_YELLOW_COLOR;
		return AP_RED_COLOR;
	}

	static Color missingValueColor(const std::vector<AsciiString> &values)
	{
		return values.empty() ? AP_GREEN_COLOR : AP_YELLOW_COLOR;
	}

	static AsciiString missionStateValue(const AsciiString &status)
	{
		if (status.compareNoCase("available") == 0)
			return "ENTRY OPEN";
		if (status.compareNoCase("completed") == 0)
			return "COMPLETED";
		if (status.compareNoCase("win") == 0)
			return "WIN READY";
		if (status.compareNoCase("hold") == 0)
			return "HOLD READY";
		return "LOCKED";
	}

	static AsciiString clusterStateValue(const AsciiString &status)
	{
		if (status.compareNoCase("unknown") == 0)
			return "NOT CHECKED";
		if (status.compareNoCase("green") == 0)
			return "GREEN";
		if (status.compareNoCase("yellow") == 0)
			return "YELLOW";
		return "RED";
	}

	static AsciiString holdStatusValue(const APMissionFixture &mission)
	{
		return "NOT SET";
	}

	static AsciiString winStatusValue(const APMissionFixture &mission)
	{
		return "NOT SET";
	}

	static AsciiString connectionSummary()
	{
		return AsciiString(s_bridgeStatus.message.c_str());
	}

	static void setButtonAltSoundIfPresent(const char *name, const char *soundName)
	{
		GameWindow *window = findWindow(name);
		if (window != nullptr)
			GadgetButtonSetAltSound(window, AsciiString(soundName));
	}

	static void applyHubSounds()
	{
		setButtonAltSoundIfPresent("ArchipelagoHub.wnd:ButtonMissionIntel", "GUIGenShortcutClick");
		setButtonAltSoundIfPresent("ArchipelagoHub.wnd:ButtonCheckTracker", "GUICommandBarClick");
		setButtonAltSoundIfPresent("ArchipelagoHub.wnd:ButtonConnect", "GUICommandBarClick");
		setButtonAltSoundIfPresent("ArchipelagoHub.wnd:ButtonBack", "GUICommandBarClick");
	}

	static void applyConnectSounds()
	{
		setButtonAltSoundIfPresent("APConnect.wnd:ButtonConnect", "GUIGenShortcutClick");
		setButtonAltSoundIfPresent("APConnect.wnd:ButtonDisconnect", "GUICommandBarClick");
		setButtonAltSoundIfPresent("APConnect.wnd:ButtonBack", "GUICommandBarClick");
	}

	static void applyMissionIntelSounds()
	{
		setButtonAltSoundIfPresent("APMissionIntel.wnd:ButtonLaunch", "GUIGenShortcutClick");
		setButtonAltSoundIfPresent("APMissionIntel.wnd:ButtonBack", "GUICommandBarClick");
		char emblemName[64];
		for (Int index = 0; index < 8; ++index)
		{
			_snprintf(emblemName, sizeof(emblemName), "APMissionIntel.wnd:ButtonEmblem%02d", index + 1);
			setButtonAltSoundIfPresent(emblemName, "GUICommandBarClick");
		}
		char markerName[64];
		for (Int markerIndex = 0; markerIndex < AP_MARKER_COUNT; ++markerIndex)
		{
			_snprintf(markerName, sizeof(markerName), "APMissionIntel.wnd:ButtonClusterMarker%02d", markerIndex + 1);
			setButtonAltSoundIfPresent(markerName, "GUICommandBarClick");
		}
	}

	static void applyCheckTrackerSounds()
	{
		setButtonAltSoundIfPresent("APCheckTracker.wnd:ButtonBack", "GUICommandBarClick");
	}

	static void setTextColors(const char *name, Color color);

	// Fonts authored directly in .wnd files (no HEADERTEMPLATE) are not resolution-scaled by the
	// engine, while HeaderTemplate's ClassicNoCeiling scales by display width (inflating fonts
	// 10-18% taller than their boxes on 16:9). Scale AP shell fonts strictly by display height
	// (H / 600) so text-to-box proportions stay 1:1 across 600p, 720p, 1080p, 1440p, and ultrawide.
	static void applyResolutionFonts(GameWindow *root)
	{
		if (root == nullptr || TheFontLibrary == nullptr || TheDisplay == nullptr)
			return;
		const Int dispH = static_cast<Int>(TheDisplay->getHeight());
		const Real hScale = (dispH > 0) ? (static_cast<Real>(dispH) / 600.0f) : 1.0f;
		for (GameWindow *child = root->winGetChild(); child != nullptr; child = child->winGetNext())
		{
			WinInstanceData *instData = child->winGetInstanceData();
			GameFont *font = child->winGetFont();
			if (instData != nullptr && font != nullptr && instData->m_headerTemplateName.isEmpty())
			{
				instData->m_headerTemplateName = AP_SCALED_FONT_MARKER;
				Int scaledSize = static_cast<Int>(font->pointSize * hScale + 0.5f);
				if (scaledSize < 8)
					scaledSize = 8;
				GameFont *scaled = scaledSize != font->pointSize
					? TheFontLibrary->getFont(font->nameString, scaledSize, font->bold) : nullptr;
				if (scaled != nullptr)
				{
					child->winSetFont(scaled);
					if (BitIsSet(child->winGetStyle(), GWS_STATIC_TEXT))
						GadgetStaticTextSetFont(child, scaled);
					else if (BitIsSet(child->winGetStyle(), GWS_ENTRY_FIELD))
						GadgetTextEntrySetFont(child, scaled);
					else if (DisplayString *text = instData->getTextDisplayString())
						text->setFont(scaled);
				}
			}
			applyResolutionFonts(child);
		}
	}

	static void setBorderColor(const char *name, Color color)
	{
		GameWindow *window = findWindow(name);
		if (window != nullptr)
			window->winSetEnabledBorderColor(0, color);
	}

	static void setHidden(const char *name, Bool hidden)
	{
		GameWindow *window = findWindow(name);
		if (window != nullptr)
			window->winHide(hidden);
	}

	static AsciiString connectionStateLabel()
	{
		if (s_bridgeStatus.state == "connected")
			return "CONNECTED";
		if (s_bridgeStatus.state == "connecting" || s_bridgeStatus.state == "reconnecting")
			return "CONNECTING";
		if (s_bridgeStatus.state == "syncing")
			return "SYNCING";
		if (s_bridgeStatus.state == "error")
			return "BRIDGE ERROR";
		return "OFFLINE";
	}

	static Int countAcknowledgedChecks(const APFixtureData &fixture)
	{
		Int acknowledged = 0;
		for (size_t index = 0; index < fixture.checks.size(); ++index)
			if (fixture.checks[index].acknowledged)
				++acknowledged;
		return acknowledged;
	}

	static void populateHubScreen()
	{
		refreshPlayerData(TRUE);
		const Color stateColor = connectionStatusColor();
		setStaticText("ArchipelagoHub.wnd:LabelConnectionState", connectionStateLabel());
		setTextColors("ArchipelagoHub.wnd:LabelConnectionState", stateColor);
		setBorderColor("ArchipelagoHub.wnd:LabelConnectionState", stateColor);

		const Int total = static_cast<Int>(s_playerData.checks.size());
		const Int completed = countCompletedChecks(s_playerData);
		AsciiString completedText;
		completedText.format("%d", completed);
		AsciiString pendingText;
		pendingText.format("%d", total - completed);
		if (!s_playerData.loaded)
		{
			completedText = "--";
			pendingText = "--";
		}
		setStaticText("ArchipelagoHub.wnd:LabelCompletedChecksValue", completedText);
		setTextColors("ArchipelagoHub.wnd:LabelCompletedChecksValue", AP_GREEN_COLOR);
		setStaticText("ArchipelagoHub.wnd:LabelPendingChecksValue", pendingText);
		setTextColors("ArchipelagoHub.wnd:LabelPendingChecksValue", AP_YELLOW_COLOR);
		setStaticText("ArchipelagoHub.wnd:LabelPlayerValue", s_playerData.loaded ? s_playerData.connection.slot : AsciiString("No session"));
		setTextColors("ArchipelagoHub.wnd:LabelPlayerValue", s_playerData.loaded ? AP_LIST_COLOR : AP_MUTED_COLOR);

		AsciiString progressText("No AP session loaded");
		if (s_playerData.loaded && total > 0)
			progressText.format("%d of %d checks sent (%d%%)", completed, total, (completed * 100) / total);
		setStaticText("ArchipelagoHub.wnd:LabelProgress", progressText);

		GameWindow *track = findWindow("ArchipelagoHub.wnd:ProgressTrack");
		GameWindow *fill = findWindow("ArchipelagoHub.wnd:ProgressFill");
		if (track != nullptr && fill != nullptr)
		{
			Int trackW = 0, trackH = 0;
			track->winGetSize(&trackW, &trackH);
			const Int fillW = (s_playerData.loaded && total > 0) ? (trackW * completed) / total : 0;
			fill->winHide(fillW <= 0);
			if (fillW > 0)
				fill->winSetSize(fillW, trackH);
		}
	}

    static void clearPrivatePassword()
    {
        GameWindow* field = findWindow("APConnect.wnd:EditPassword");
        if (field) GadgetTextEntrySetText(field, UnicodeString::TheEmptyString);
    }

    static void initializePrivateEntries()
    {
        const char* names[] = { "EditHost", "EditPort", "EditSlot", "EditPassword" };
        for (int i = 0; i < 4; ++i)
        {
            AsciiString name("APConnect.wnd:"); name.concat(names[i]);
            GameWindow* field = findWindow(name.str());
            if (field)
            {
                GadgetTextEntrySetText(field, UnicodeString::TheEmptyString);
#ifdef _WIN32
                field->winEnable(APPrivateBridgeMenu::ACTIONS_VERIFIED);
#else
                field->winEnable(FALSE);
#endif
            }
        }
    }

    static void requestPrivateDisconnect()
    {
#ifdef _WIN32
        if (APPrivateBridgeMenu::ACTIONS_VERIFIED) s_privateWorker.requestStop();
#endif
        clearPrivatePassword();
    }

    static void requestPrivateConnection()
    {
#ifdef _WIN32
        if (!APPrivateBridgeMenu::ACTIONS_VERIFIED || !TheGlobalData) return;
        std::string values[4];
        const char* names[] = { "EditHost", "EditPort", "EditSlot", "EditPassword" };
        bool valid = true;
        for (int i = 0; i < 4; ++i)
        {
            AsciiString name("APConnect.wnd:"); name.concat(names[i]);
            GameWindow* field = findWindow(name.str());
            if (!field) { valid = false; break; }
            UnicodeString text = GadgetTextEntryGetText(field);
            valid = valid && APPrivateBridgeMenu::utf8(std::wstring(text.str(), text.getLength()), values[i]);
        }
        clearPrivatePassword();
        unsigned int port = 0;
        if (values[1].empty() || values[1].size() > 5) valid = false;
        for (size_t i = 0; valid && i < values[1].size(); ++i)
        {
            if (values[1][i] < '0' || values[1][i] > '9') valid = false;
            else port = port * 10 + values[1][i] - '0';
        }
        valid = valid && port > 0 && port <= 65535;
        AsciiString user = TheGlobalData->getPath_UserData();
        int length = MultiByteToWideChar(CP_ACP, 0, user.str(), -1, NULL, 0);
        std::wstring profile;
        if (length > 0)
        {
            profile.resize(length);
            MultiByteToWideChar(CP_ACP, 0, user.str(), -1, &profile[0], length);
            profile.resize(length - 1); profile += L"Archipelago";
        }
        else valid = false;
        std::map<std::string, std::string> identity;
        const ArchipelagoSlotData* data = TheArchipelagoState ? TheArchipelagoState->getMissionSelectionSlotData() : NULL;
        identity["seedId"] = data ? data->getSeedId().str() : "";
        identity["sessionNonce"] = data ? data->getSessionNonce().str() : "";
        identity["sourceHash"] = data ? data->getSourceHash().str() : "";
        identity["combatProfileHash"] = data ? data->getCombatProfileHash().str() : "";
        APPrivateBridge::Worker::Task task;
        valid = valid && APPrivateBridgeMenu::prepare(profile, "ws://" + values[0] + ":" + values[1] + "/",
            values[2], values[3], identity, task);
        if (!values[3].empty()) SecureZeroMemory(&values[3][0], values[3].size());
        if (valid)
        {
            std::string instance = task.instance;
            if (s_privateWorker.start(std::move(task)))
            { s_privateInstance = instance; setStaticText("APConnect.wnd:LabelStatus", "Connecting"); return; }
        }
        setStaticText("APConnect.wnd:LabelStatus", "Check connection setup");
#endif
    }

	static void populateConnectScreen()
	{
		refreshPlayerData(TRUE);
		const Color stateColor = connectionStatusColor();
		setStaticText("APConnect.wnd:LabelPlayer", s_playerData.loaded ? s_playerData.connection.slot : AsciiString("No session"));
		setTextColors("APConnect.wnd:LabelPlayer", s_playerData.loaded ? AP_LIST_COLOR : AP_MUTED_COLOR);
		setStaticText("APConnect.wnd:LabelStatus", connectionSummary());
		setTextColors("APConnect.wnd:LabelStatus", stateColor);
		setBorderColor("APConnect.wnd:LabelStatus", stateColor);

		const ArchipelagoSlotData* slotData = TheArchipelagoState ? TheArchipelagoState->getMissionSelectionSlotData() : NULL;
		const AsciiString seed = slotData ? slotData->getSeedId() : AsciiString::TheEmptyString;
		setStaticText("APConnect.wnd:LabelSeedValue", seed.isEmpty() ? AsciiString("--") : seed);
		AsciiString confirmedText("--");
		AsciiString savedText("--");
		if (s_playerData.loaded)
		{
			confirmedText.format("%d", countAcknowledgedChecks(s_playerData));
			savedText.format("%d", countCompletedChecks(s_playerData));
		}
		setStaticText("APConnect.wnd:LabelConfirmedValue", confirmedText);
		setStaticText("APConnect.wnd:LabelSavedValue", savedText);

		GameWindow *buttonConnect = findWindow("APConnect.wnd:ButtonConnect");
		GameWindow *buttonDisconnect = findWindow("APConnect.wnd:ButtonDisconnect");
		if (buttonConnect != nullptr)
			buttonConnect->winEnable(FALSE);
		if (buttonDisconnect != nullptr)
			buttonDisconnect->winEnable(FALSE);
		// Session actions stay hidden (not just disabled) until the private bridge path is verified,
		// so the primary footer slots are never occupied by dead controls.
		Bool privateActionsVisible = FALSE;
#ifdef _WIN32
		privateActionsVisible = APPrivateBridgeMenu::ACTIONS_VERIFIED ? TRUE : FALSE;
#endif
		setHidden("APConnect.wnd:PanelPrivateFields", !privateActionsVisible);
		setHidden("APConnect.wnd:ButtonConnect", !privateActionsVisible);
		setHidden("APConnect.wnd:ButtonDisconnect", !privateActionsVisible);
#ifdef _WIN32
        if (APPrivateBridgeMenu::ACTIONS_VERIFIED)
        {
            APPrivateBridge::Worker::Phase phase = s_privateWorker.phase();
            Bool busy = phase == APPrivateBridge::Worker::Starting || phase == APPrivateBridge::Worker::Ready || phase == APPrivateBridge::Worker::Stopping;
            if (buttonConnect) buttonConnect->winEnable(!busy);
            if (buttonDisconnect) buttonDisconnect->winEnable(busy);
        }
#endif
	}

	static void setTextColors(const char *name, Color color)
	{
		GameWindow *window = findWindow(name);
		if (window == nullptr)
			return;
		window->winSetEnabledTextColors(color, GameMakeColor(0, 0, 0, 255));
		window->winSetHiliteTextColors(color, GameMakeColor(0, 0, 0, 255));
	}

	static APScreenState &missionIntelState()
	{
		return s_screenStates[AP_SCREEN_MISSION_INTEL];
	}

	static const APMissionFixture *selectedMissionFixture()
	{
		APScreenState &state = missionIntelState();
		if (state.selectedMissionIndex < 0 || state.selectedMissionIndex >= static_cast<Int>(s_missionData.missions.size()))
			return nullptr;
		return &s_missionData.missions[state.selectedMissionIndex];
	}

	static const APClusterFixture *selectedClusterFixture()
	{
		const APMissionFixture *mission = selectedMissionFixture();
		if (mission == nullptr)
			return nullptr;

		APScreenState &state = missionIntelState();
		if (state.selectedClusterIndex < 0 || state.selectedClusterIndex >= static_cast<Int>(mission->clusters.size()))
			return nullptr;
		return &mission->clusters[state.selectedClusterIndex];
	}

	static void ensureMissionIntelSelection()
	{
		APScreenState &state = missionIntelState();
		if (state.selectedMissionIndex < 0 || state.selectedMissionIndex >= static_cast<Int>(s_missionData.missions.size()))
			state.selectedMissionIndex = defaultSelectedMissionIndex();

		const APMissionFixture *mission = selectedMissionFixture();
		if (mission == nullptr)
		{
			state.selectedClusterIndex = -1;
			return;
		}

		if (state.selectedClusterIndex < 0 || state.selectedClusterIndex >= static_cast<Int>(mission->clusters.size()))
			state.selectedClusterIndex = defaultSelectedClusterIndex(*mission);
	}

	static void selectMissionIntelMission(Int index)
	{
		APScreenState &state = missionIntelState();
		if (index < 0 || index >= static_cast<Int>(s_missionData.missions.size()))
			return;
		state.selectedMissionIndex = index;
		s_missionData.missionSelector.currentId = s_missionData.missions[index].id;
		state.selectedClusterIndex = defaultSelectedClusterIndex(s_missionData.missions[index]);
	}

	static void selectMissionIntelMissionById(const AsciiString &missionId)
	{
		Int index = findMissionIndexById(missionId);
		if (index >= 0)
			selectMissionIntelMission(index);
	}

	static void selectMissionIntelCluster(Int index)
	{
		const APMissionFixture *mission = selectedMissionFixture();
		if (mission == nullptr || index < 0 || index >= static_cast<Int>(mission->clusters.size()))
			return;
		missionIntelState().selectedClusterIndex = index;
	}

	static Bool refreshMissionIntelData()
	{
		APFixtureData next;
		next.loaded = TRUE;
		const ArchipelagoSlotData* data = TheArchipelagoState
			? TheArchipelagoState->getMissionSelectionSlotData() : NULL;
		const AsciiString seed = data ? data->getSeedId() : AsciiString::TheEmptyString;
		const AsciiString slot = data ? data->getSlotName() : AsciiString::TheEmptyString;
		const AsciiString hash = data ? data->getSlotDataHash() : AsciiString::TheEmptyString;
		const Bool sameSession = seed == s_missionSeed && slot == s_missionSlot;
		const APMissionFixture* oldMission = selectedMissionFixture();
		const APClusterFixture* oldCluster = selectedClusterFixture();
		const AsciiString selectedId = sameSession && oldMission ? oldMission->id : AsciiString::TheEmptyString;
		const AsciiString clusterId = sameSession && oldCluster ? oldCluster->id : AsciiString::TheEmptyString;
		if (data)
		{
			const char* keys[] = { "air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin", "boss" };
			const char* labels[] = { "Air Force General", "Laser General", "Superweapons General", "Tank General",
				"Nuke General", "Stealth General", "Toxin General", "China Boss General" };
			for (size_t i = 0; i < 8; ++i)
			{
				const ArchipelagoSlotMap* map = data->findMapByKey(keys[i]);
				if (!map || !APMapNames::matches(keys[i], map->mapLeafName.str()))
					continue;
				APMissionFixture mission;
				mission.id = map->mapKey;
				mission.label = labels[i];
				mission.entryAllowed = TheArchipelagoState->canEnterChallengeMap(map->mapLeafName);
				mission.status = mission.entryAllowed ? "available" : "locked";
				if (TheArchipelagoState->isCheckComplete(map->missionRuntimeKey))
					mission.status = "completed";
				// Entry permission does not establish mission or counter requirements.
				mission.holdMissing.push_back("Not set yet");
				mission.winMissing.push_back("Not set yet");
				mission.minimapImage = "Maps\\";
				mission.minimapImage.concat(map->mapLeafName);
				mission.minimapImage.concat("\\");
				mission.minimapImage.concat(map->mapLeafName);
				mission.minimapImage.concat(".map");
				next.missions.push_back(mission);
			}
		}
		Bool changed = !s_missionData.loaded || !sameSession || hash != s_missionSourceHash
			|| next.missions.size() != s_missionData.missions.size();
		for (size_t i = 0; !changed && i < next.missions.size(); ++i)
			changed = next.missions[i].id != s_missionData.missions[i].id
				|| next.missions[i].status != s_missionData.missions[i].status
				|| next.missions[i].entryAllowed != s_missionData.missions[i].entryAllowed;
		if (!changed)
			return FALSE;
		// Camp rows only need rebuilding when the verified source or admission
		// state changes, not on every shell frame.
		for (size_t i = 0; data && i < next.missions.size(); ++i)
		{
			const ArchipelagoSlotMap* map = data->findMapByKey(next.missions[i].id);
			for (size_t c = 0; c < map->clusters.size(); ++c)
			{
				APClusterFixture camp;
				camp.id = map->clusters[c].clusterKey;
				camp.label = map->clusters[c].clusterKey;
				camp.status = "unknown";
				camp.missingTypes.push_back("Not checked yet");
				next.missions[i].clusters.push_back(camp);
			}
		}
		next.missionSelector.currentId = selectedId;
		s_missionData = next;
		s_missionSeed = seed;
		s_missionSlot = slot;
		s_missionSourceHash = hash;
		APScreenState& state = missionIntelState();
		state.selectedMissionIndex = defaultSelectedMissionIndex();
		state.selectedClusterIndex = -1;
		const APMissionFixture* selected = selectedMissionFixture();
		if (selected)
		{
			for (size_t i = 0; i < selected->clusters.size(); ++i)
				if (selected->clusters[i].id == clusterId)
					state.selectedClusterIndex = static_cast<Int>(i);
			if (state.selectedClusterIndex < 0)
				state.selectedClusterIndex = defaultSelectedClusterIndex(*selected);
		}
		return TRUE;
	}

	static const Image *resolvePreviewImage(const AsciiString &imageName)
	{
		if (!imageName.isEmpty())
		{
			if (Image *preview = getMapPreviewImage(imageName))
				return preview;
			if (const Image *mapped = TheMappedImageCollection->findImageByName(imageName))
				return mapped;
		}
		return TheMappedImageCollection->findImageByName("UnknownMap");
	}

	static const Image *resolveEmblemImage(const AsciiString &imageName)
	{
		if (imageName.isEmpty())
			return nullptr;
		return TheMappedImageCollection->findImageByName(imageName);
	}

	static void populateMissionIntelPreview()
	{
		GameWindow *preview = findWindow("APMissionIntel.wnd:WinMapPreview");
		const APMissionFixture *mission = selectedMissionFixture();
		if (preview == nullptr)
			return;

		const Image *image = resolvePreviewImage(mission != nullptr ? mission->minimapImage : AsciiString::TheEmptyString);
		preview->winSetEnabledImage(0, image);
	}

	static AsciiString markerTooltipText(const APClusterFixture &cluster)
	{
		AsciiString tooltip(cluster.label);
		tooltip.concat(" - ");
		tooltip.concat(clusterStateValue(cluster.status));
		tooltip.concat(" / ");
		tooltip.concat(formatMissingValue(cluster.missingTypes));
		return tooltip;
	}

	static void configureMarkerButton(GameWindow *markerButton, const APClusterFixture &cluster, Bool selected)
	{
		if (markerButton == nullptr)
			return;

		markerButton->winHide(FALSE);
		markerButton->winEnable(TRUE);
		markerButton->winSetPosition(cluster.markerX + 72, cluster.markerY + 148);
		markerButton->winSetHiliteState(selected);
		markerButton->winSetTooltip(toUnicode(markerTooltipText(cluster)));

		const Color fill = clusterStatusColor(cluster.status);
		markerButton->winSetEnabledColor(0, fill);
		markerButton->winSetEnabledBorderColor(0, selected ? GameMakeColor(255, 255, 255, 255) : GameMakeColor(0, 0, 0, 255));
		markerButton->winSetDisabledColor(0, fill);
		markerButton->winSetHiliteColor(0, fill);
		markerButton->winSetHiliteBorderColor(0, GameMakeColor(255, 255, 255, 255));
		markerButton->winSetEnabledTextColors(GameMakeColor(0, 0, 0, 255), GameMakeColor(0, 0, 0, 255));
		markerButton->winSetHiliteTextColors(GameMakeColor(0, 0, 0, 255), GameMakeColor(0, 0, 0, 255));
	}

	static void hideUnusedMarkers()
	{
		char markerName[64];
		for (Int index = 0; index < AP_MARKER_COUNT; ++index)
		{
			_snprintf(markerName, sizeof(markerName), "APMissionIntel.wnd:ButtonClusterMarker%02d", index + 1);
			GameWindow *markerButton = findWindow(markerName);
			if (markerButton != nullptr)
			{
				markerButton->winHide(TRUE);
				markerButton->winEnable(FALSE);
				markerButton->winSetHiliteState(FALSE);
			}
		}
	}

	static void populateMissionIntelMarkers()
	{
		hideUnusedMarkers();
		// The seed does not carry a verified world-to-preview transform. Never
		// draw the old fixture's pixel coordinates over a real selected map.
	}

	static void populateMissionIntelSelector()
	{
		GameWindow *combo = findWindow("APMissionIntel.wnd:ComboMissionSelect");
		if (combo == nullptr)
			return;

		GadgetComboBoxReset(combo);
		GadgetComboBoxSetIsEditable(combo, FALSE);

		Int selectedPos = -1;
		if (!s_missionData.missionSelector.options.empty())
		{
			for (size_t index = 0; index < s_missionData.missionSelector.options.size(); ++index)
			{
				const APMissionSelectorOption &option = s_missionData.missionSelector.options[index];
				Int missionIndex = findMissionIndexById(option.id);
				Color color = missionIndex >= 0 ? missionStatusColor(s_missionData.missions[missionIndex].status) : AP_LIST_COLOR;
				GadgetComboBoxAddEntry(combo, toUnicode(option.label), color);
				if (missionIndex == missionIntelState().selectedMissionIndex)
					selectedPos = static_cast<Int>(index);
			}
		}
		else
		{
			for (size_t index = 0; index < s_missionData.missions.size(); ++index)
			{
				GadgetComboBoxAddEntry(combo, toUnicode(s_missionData.missions[index].label), missionStatusColor(s_missionData.missions[index].status));
				if (static_cast<Int>(index) == missionIntelState().selectedMissionIndex)
					selectedPos = static_cast<Int>(index);
			}
		}

		if (selectedPos >= 0)
			GadgetComboBoxSetSelectedPos(combo, selectedPos, TRUE);
	}

	static void populateMissionIntelClusterDetail()
	{
		const APClusterFixture *cluster = selectedClusterFixture();
		if (cluster == nullptr)
		{
			setStaticText("APMissionIntel.wnd:LabelClusterName", "No cluster selected");
			setStaticText("APMissionIntel.wnd:LabelClusterState", "RED");
			setStaticText("APMissionIntel.wnd:LabelMissingTypes", "None");
			setTextColors("APMissionIntel.wnd:LabelClusterState", AP_RED_COLOR);
			setTextColors("APMissionIntel.wnd:LabelMissingTypes", AP_MUTED_COLOR);
			return;
		}

		setStaticText("APMissionIntel.wnd:LabelClusterName", cluster->label);
		setStaticText("APMissionIntel.wnd:LabelClusterState", clusterStateValue(cluster->status));
		setStaticText("APMissionIntel.wnd:LabelMissingTypes", formatMissingValue(cluster->missingTypes));
		setTextColors("APMissionIntel.wnd:LabelClusterState", clusterStatusColor(cluster->status));
		setTextColors("APMissionIntel.wnd:LabelMissingTypes", missingValueColor(cluster->missingTypes));
	}

	static void populateMissionIntelMissionDetail()
	{
		const APMissionFixture *mission = selectedMissionFixture();
		if (mission == nullptr)
		{
			setStaticText("APMissionIntel.wnd:LabelMissionName", "No verified session");
			setStaticText("APMissionIntel.wnd:LabelMissionState", "LOCKED");
			setStaticText("APMissionIntel.wnd:LabelHoldState", "NOT SET");
			setStaticText("APMissionIntel.wnd:LabelHoldMissing", "None");
			setStaticText("APMissionIntel.wnd:LabelWinState", "NOT SET");
			setStaticText("APMissionIntel.wnd:LabelWinMissing", "None");
			setTextColors("APMissionIntel.wnd:LabelMissionState", AP_LOCKED_COLOR);
			setTextColors("APMissionIntel.wnd:LabelHoldState", AP_LOCKED_COLOR);
			setTextColors("APMissionIntel.wnd:LabelWinState", AP_LOCKED_COLOR);
			setTextColors("APMissionIntel.wnd:LabelHoldMissing", AP_MUTED_COLOR);
			setTextColors("APMissionIntel.wnd:LabelWinMissing", AP_MUTED_COLOR);
			return;
		}

		setStaticText("APMissionIntel.wnd:LabelMissionName", mission->label);
		setStaticText("APMissionIntel.wnd:LabelMissionState", missionStateValue(mission->status));
		setStaticText("APMissionIntel.wnd:LabelHoldState", holdStatusValue(*mission));
		setStaticText("APMissionIntel.wnd:LabelHoldMissing", formatMissingValue(mission->holdMissing));
		setStaticText("APMissionIntel.wnd:LabelWinState", winStatusValue(*mission));
		setStaticText("APMissionIntel.wnd:LabelWinMissing", formatMissingValue(mission->winMissing));
		setTextColors("APMissionIntel.wnd:LabelMissionState", missionStatusColor(mission->status));
		setTextColors("APMissionIntel.wnd:LabelHoldState", mission->holdMissing.empty() ? AP_GREEN_COLOR : AP_RED_COLOR);
		setTextColors("APMissionIntel.wnd:LabelWinState", mission->winMissing.empty() ? AP_GREEN_COLOR : AP_RED_COLOR);
		setTextColors("APMissionIntel.wnd:LabelHoldMissing", missingValueColor(mission->holdMissing));
		setTextColors("APMissionIntel.wnd:LabelWinMissing", missingValueColor(mission->winMissing));
	}

	static void populateMissionIntelEmblems()
	{
		char emblemName[64];
		for (Int index = 0; index < 8; ++index)
		{
			_snprintf(emblemName, sizeof(emblemName), "APMissionIntel.wnd:ButtonEmblem%02d", index + 1);
			GameWindow *badge = findWindow(emblemName);
			if (badge == nullptr)
				continue;

			if (index >= static_cast<Int>(s_missionData.missions.size()))
			{
				badge->winHide(TRUE);
				badge->winEnable(FALSE);
				continue;
			}

			const APMissionFixture &mission = s_missionData.missions[index];
			const Bool selected = index == missionIntelState().selectedMissionIndex;
			badge->winHide(FALSE);
			badge->winEnable(TRUE);
			badge->winSetHiliteState(selected);
			badge->winSetEnabledBorderColor(0, selected ? GameMakeColor(255, 255, 255, 255) : GameMakeColor(84, 116, 218, 255));
			badge->winSetHiliteBorderColor(0, GameMakeColor(255, 255, 255, 255));
			badge->winSetEnabledColor(0, GameMakeColor(8, 12, 28, 236));
			badge->winSetHiliteColor(0, GameMakeColor(18, 30, 64, 244));
			badge->winSetTooltip(toUnicode(mission.label));
			setStaticText(emblemName, mission.emblemAbbrev.isEmpty() ? mission.label : mission.emblemAbbrev);
			setTextColors(emblemName, selected ? AP_GREEN_COLOR : missionStatusColor(mission.status));
		}
	}

	static void populateMissionIntelScreen()
	{
		APScreenState &state = missionIntelState();
		state.isPopulating = TRUE;

		refreshMissionIntelData();
		DEBUG_LOG(("APMissionIntel: ensureMissionIntelSelection"));
		ensureMissionIntelSelection();
		DEBUG_LOG(("APMissionIntel: populate selector"));
		populateMissionIntelSelector();
		DEBUG_LOG(("APMissionIntel: populate emblems skipped"));
		DEBUG_LOG(("APMissionIntel: populate mission detail"));
		populateMissionIntelMissionDetail();
		DEBUG_LOG(("APMissionIntel: populate preview"));
		populateMissionIntelPreview();
		DEBUG_LOG(("APMissionIntel: populate markers"));
		populateMissionIntelMarkers();
		DEBUG_LOG(("APMissionIntel: populate cluster detail"));
		populateMissionIntelClusterDetail();

		GameWindow *buttonLaunch = findWindow("APMissionIntel.wnd:ButtonLaunch");
		if (buttonLaunch != nullptr)
		{
			const APMissionFixture* mission = selectedMissionFixture();
			buttonLaunch->winEnable(mission && mission->entryAllowed && TheArchipelagoState
				&& TheArchipelagoState->getMissionSelectionSlotData() && TheCampaignManager && TheChallengeGenerals);
		}

		state.isPopulating = FALSE;
	}

	static Int generalIndexForSource(const AsciiString &source)
	{
		for (Int index = 0; index < AP_GENERAL_COUNT; ++index)
			if (source.compareNoCase(AP_GENERAL_LABELS[index]) == 0)
				return index;
		return -1;
	}

	static AsciiString titleCaseLabel(const AsciiString &label)
	{
		AsciiString result;
		Bool wordStart = TRUE;
		for (const char *c = label.str(); *c != '\0'; ++c)
		{
			const char ch = (wordStart && *c >= 'a' && *c <= 'z') ? static_cast<char>(*c - 'a' + 'A') : *c;
			result.concat(ch);
			wordStart = (*c == ' ' || *c == '-');
		}
		return result;
	}

	static void populateCheckTrackerScreen()
	{
		refreshPlayerData(TRUE);
		const Int checked = countCompletedChecks(s_playerData);
		const Int pending = static_cast<Int>(s_playerData.checks.size()) - checked;
		AsciiString summary;
		summary.format("%d sent / %d confirmed", checked, countAcknowledgedChecks(s_playerData));
		setStaticText("APCheckTracker.wnd:LabelSummary", s_playerData.loaded ? summary : AsciiString("No AP session loaded"));
		AsciiString completedText;
		completedText.format("%d", checked);
		if (!s_playerData.loaded) completedText = "--";
		setStaticText("APCheckTracker.wnd:LabelCompletedValue", completedText);
		AsciiString pendingText;
		pendingText.format("%d", pending);
		if (!s_playerData.loaded) pendingText = "--";
		setStaticText("APCheckTracker.wnd:LabelPendingValue", pendingText);

		Int generalDone[AP_GENERAL_COUNT] = { 0 };
		Int generalTotal[AP_GENERAL_COUNT] = { 0 };
		for (size_t index = 0; index < s_playerData.checks.size(); ++index)
		{
			const Int general = generalIndexForSource(s_playerData.checks[index].source);
			if (general < 0)
				continue;
			++generalTotal[general];
			if (s_playerData.checks[index].checked)
				++generalDone[general];
		}
		char countName[64];
		for (Int general = 0; general < AP_GENERAL_COUNT; ++general)
		{
			_snprintf(countName, sizeof(countName), "APCheckTracker.wnd:LabelGeneralCount%02d", general + 1);
			AsciiString countText("--");
			if (generalTotal[general] > 0)
				countText.format("%d/%d", generalDone[general], generalTotal[general]);
			setStaticText(countName, countText);
			const Color countColor = generalTotal[general] > 0 && generalDone[general] == generalTotal[general] ? AP_GREEN_COLOR
				: generalDone[general] > 0 ? AP_YELLOW_COLOR : AP_MUTED_COLOR;
			setTextColors(countName, countColor);
		}

		GameWindow *list = findWindow("APCheckTracker.wnd:ListChecks");
		if (list == nullptr)
			return;

		// Two-column ledger grouped by general: status chip | "Camp - Unit".
		GadgetListBoxReset(list);
		Int currentGeneral = -2;
		for (size_t index = 0; index < s_playerData.checks.size(); ++index)
		{
			const APCheckFixture& row = s_playerData.checks[index];
			const Int general = generalIndexForSource(row.source);
			if (general != currentGeneral)
			{
				currentGeneral = general;
				AsciiString heading(general >= 0 ? AP_GENERAL_HEADINGS[general] : row.source.str());
				if (general >= 0)
				{
					AsciiString tally;
					tally.format("  %d/%d", generalDone[general], generalTotal[general]);
					heading.concat(tally);
				}
				const Int headingRow = GadgetListBoxAddEntryText(list, UnicodeString(L" "), AP_GROUP_COLOR, -1, 0);
				GadgetListBoxAddEntryText(list, toUnicode(heading), AP_GROUP_COLOR, headingRow, 1);
			}
			const char *status = row.acknowledged ? "  SENT" : row.checked ? "  SAVED" : "   -";
			const Color statusColor = row.acknowledged ? AP_CHECKED_COLOR : row.checked ? AP_SAVED_COLOR : AP_MUTED_COLOR;
			UnicodeString text = toUnicode(titleCaseLabel(row.label));
			const ThingTemplate* unit = TheThingFactory && !row.templateName.isEmpty()
				? TheThingFactory->findTemplate(row.templateName, FALSE) : NULL;
			if (unit)
			{
				text.concat(L" - ");
				text.concat(unit->getDisplayName());
			}
			const Int entryRow = GadgetListBoxAddEntryText(list, toUnicode(AsciiString(status)), statusColor, -1, 0);
			GadgetListBoxAddEntryText(list, text, row.checked ? AP_LIST_COLOR : AP_INFO_COLOR, entryRow, 1);
		}
	}

	static void shutdownComplete(WindowLayout *layout, APScreenState &state)
	{
		state.isShuttingDown = FALSE;
		layout->hide(TRUE);
		TheShell->shutdownComplete(layout);
	}

	static void initScreen(WindowLayout *layout, APScreenState &state, const char *parentName, const char *transitionGroup)
	{
		state.buttonPushed = FALSE;
		state.isShuttingDown = FALSE;
		state.isPopulating = FALSE;
		TheShell->showShellMap(TRUE);
		layout->hide(FALSE);
		GameWindow *parent = findWindow(parentName);
		applyResolutionFonts(parent);
		if (parent != nullptr)
			TheWindowManager->winSetFocus(parent);
		if (transitionGroup != nullptr)
			TheTransitionHandler->setGroup(transitionGroup);
	}

	static void shutdownScreen(WindowLayout *layout, void *userData, APScreenState &state, const char *transitionGroup)
	{
		state.isShuttingDown = TRUE;
		Bool popImmediate = userData != nullptr ? *(Bool *)userData : FALSE;
		if (popImmediate)
		{
			shutdownComplete(layout, state);
			return;
		}

		TheShell->reverseAnimatewindow();
		if (transitionGroup != nullptr)
			TheTransitionHandler->reverse(transitionGroup);
	}

	static void updateScreen(WindowLayout *layout, APScreenState &state)
	{
		if (state.isShuttingDown && TheShell->isAnimFinished() && TheTransitionHandler->isFinished())
			shutdownComplete(layout, state);
	}

	static void maybeCaptureReviewTarget(const char *expectedTarget, APScreenState &state)
	{
		if (s_reviewCaptureDone || state.buttonPushed || state.isShuttingDown)
			return;
		if (!TheShell->isAnimFinished() || !TheTransitionHandler->isFinished())
			return;

		const AsciiString target = readReviewTarget();
		if (target.isEmpty() || target.compareNoCase(expectedTarget) != 0)
			return;

		s_reviewCaptureDone = TRUE;
		TheDisplay->takeScreenShot(SCREENSHOT_PNG);
	}

	static WindowMsgHandledType handleEsc(GameWindow *window, UnsignedInt msg, WindowMsgData mData1, WindowMsgData mData2, APScreenState &state, const char *backName)
	{
		if (msg != GWM_CHAR)
			return MSG_IGNORED;

		UnsignedByte key = mData1;
		UnsignedByte stateFlags = mData2;
		if (state.buttonPushed || key != KEY_ESC || !BitIsSet(stateFlags, KEY_STATE_UP))
			return MSG_IGNORED;

		NameKeyType backID = TheNameKeyGenerator->nameToKey(backName);
		GameWindow *button = TheWindowManager->winGetWindowFromId(window, backID);
		TheWindowManager->winSendSystemMsg(window, GBM_SELECTED, (WindowMsgData)button, backID);
		return MSG_HANDLED;
	}

	static WindowMsgHandledType handleCommonSystem(UnsignedInt msg, WindowMsgData mData1, WindowMsgData mData2)
	{
		if (msg == GWM_INPUT_FOCUS)
		{
			if (mData1 == TRUE)
				*(Bool *)mData2 = TRUE;
			return MSG_HANDLED;
		}
		return MSG_IGNORED;
	}

	static void hubPush(const char *wndName, APScreenState &state)
	{
		state.buttonPushed = TRUE;
		TheShell->push(wndName);
	}
}

void ArchipelagoHubInit(WindowLayout *layout, void *userData)
{
	initScreen(layout, s_screenStates[AP_SCREEN_HUB], "ArchipelagoHub.wnd:ArchipelagoHubParent", "ArchipelagoHubFade");
	s_reviewCaptureDone = FALSE;
	applyHubSounds();
	populateHubScreen();
}

void ArchipelagoHubUpdate(WindowLayout *layout, void *userData)
{
	updateScreen(layout, s_screenStates[AP_SCREEN_HUB]);
	if (!s_screenStates[AP_SCREEN_HUB].isShuttingDown && refreshPlayerData()) populateHubScreen();
	maybeCaptureReviewTarget("hub", s_screenStates[AP_SCREEN_HUB]);
}

void ArchipelagoHubShutdown(WindowLayout *layout, void *userData)
{
	shutdownScreen(layout, userData, s_screenStates[AP_SCREEN_HUB], "ArchipelagoHubFade");
}

WindowMsgHandledType ArchipelagoHubInput(GameWindow *window, UnsignedInt msg, WindowMsgData mData1, WindowMsgData mData2)
{
	return handleEsc(window, msg, mData1, mData2, s_screenStates[AP_SCREEN_HUB], "ArchipelagoHub.wnd:ButtonBack");
}

WindowMsgHandledType ArchipelagoHubSystem(GameWindow *window, UnsignedInt msg, WindowMsgData mData1, WindowMsgData mData2)
{
	if (handleCommonSystem(msg, mData1, mData2) == MSG_HANDLED)
		return MSG_HANDLED;

	if (msg != GBM_SELECTED)
		return MSG_IGNORED;

	GameWindow *control = (GameWindow *)mData1;
	if (control == nullptr || s_screenStates[AP_SCREEN_HUB].buttonPushed)
		return MSG_HANDLED;

	Int controlID = control->winGetWindowId();
	if (controlID == TheNameKeyGenerator->nameToKey("ArchipelagoHub.wnd:ButtonConnect"))
		hubPush("Menus/APConnect.wnd", s_screenStates[AP_SCREEN_HUB]);
	else if (controlID == TheNameKeyGenerator->nameToKey("ArchipelagoHub.wnd:ButtonMissionIntel"))
		hubPush("Menus/APMissionIntel.wnd", s_screenStates[AP_SCREEN_HUB]);
	else if (controlID == TheNameKeyGenerator->nameToKey("ArchipelagoHub.wnd:ButtonCheckTracker"))
		hubPush("Menus/APCheckTracker.wnd", s_screenStates[AP_SCREEN_HUB]);
	else if (controlID == TheNameKeyGenerator->nameToKey("ArchipelagoHub.wnd:ButtonBack"))
	{
		s_screenStates[AP_SCREEN_HUB].buttonPushed = TRUE;
		TheShell->pop();
	}

	return MSG_HANDLED;
}

void APConnectInit(WindowLayout *layout, void *userData)
{
	initScreen(layout, s_screenStates[AP_SCREEN_CONNECT], "APConnect.wnd:APConnectParent", "APConnectFade");
	s_reviewCaptureDone = FALSE;
	applyConnectSounds();
	initializePrivateEntries();
	populateConnectScreen();
}

void APConnectUpdate(WindowLayout *layout, void *userData)
{
	updateScreen(layout, s_screenStates[AP_SCREEN_CONNECT]);
	if (!s_screenStates[AP_SCREEN_CONNECT].isShuttingDown && refreshPlayerData()) populateConnectScreen();
	maybeCaptureReviewTarget("connect", s_screenStates[AP_SCREEN_CONNECT]);
}

void APConnectShutdown(WindowLayout *layout, void *userData)
{
    clearPrivatePassword();
	shutdownScreen(layout, userData, s_screenStates[AP_SCREEN_CONNECT], "APConnectFade");
}

WindowMsgHandledType APConnectInput(GameWindow *window, UnsignedInt msg, WindowMsgData mData1, WindowMsgData mData2)
{
	return handleEsc(window, msg, mData1, mData2, s_screenStates[AP_SCREEN_CONNECT], "APConnect.wnd:ButtonBack");
}

WindowMsgHandledType APConnectSystem(GameWindow *window, UnsignedInt msg, WindowMsgData mData1, WindowMsgData mData2)
{
	if (handleCommonSystem(msg, mData1, mData2) == MSG_HANDLED)
		return MSG_HANDLED;

	if (msg != GBM_SELECTED)
		return MSG_IGNORED;

	GameWindow *control = (GameWindow *)mData1;
	if (control == nullptr || s_screenStates[AP_SCREEN_CONNECT].buttonPushed)
		return MSG_HANDLED;

	Int controlID = control->winGetWindowId();
	if (controlID == TheNameKeyGenerator->nameToKey("APConnect.wnd:ButtonConnect"))
    { requestPrivateConnection(); return MSG_HANDLED; }
    if (controlID == TheNameKeyGenerator->nameToKey("APConnect.wnd:ButtonDisconnect"))
    {
        requestPrivateDisconnect(); return MSG_HANDLED;
    }
	if (controlID == TheNameKeyGenerator->nameToKey("APConnect.wnd:ButtonBack"))
	{
		s_screenStates[AP_SCREEN_CONNECT].buttonPushed = TRUE;
		TheShell->pop();
	}

	return MSG_HANDLED;
}

void APMissionIntelInit(WindowLayout *layout, void *userData)
{
	initScreen(layout, s_screenStates[AP_SCREEN_MISSION_INTEL], "APMissionIntel.wnd:APMissionIntelParent", nullptr);
	s_reviewCaptureDone = FALSE;
	applyMissionIntelSounds();
	populateMissionIntelScreen();
	APLogicMapAttachShell(layout);
}

void APMissionIntelUpdate(WindowLayout *layout, void *userData)
{
	updateScreen(layout, s_screenStates[AP_SCREEN_MISSION_INTEL]);
	if (!s_screenStates[AP_SCREEN_MISSION_INTEL].isShuttingDown
		&& !s_screenStates[AP_SCREEN_MISSION_INTEL].buttonPushed)
	{
		if (refreshMissionIntelData() && !APLogicMapIsShellActive())
			populateMissionIntelScreen();
		APLogicMapUpdateShell();
	}
	maybeCaptureReviewTarget("mission-intel", s_screenStates[AP_SCREEN_MISSION_INTEL]);
}

void APMissionIntelShutdown(WindowLayout *layout, void *userData)
{
	APLogicMapDetachShell();
	shutdownScreen(layout, userData, s_screenStates[AP_SCREEN_MISSION_INTEL], nullptr);
}

WindowMsgHandledType APMissionIntelInput(GameWindow *window, UnsignedInt msg, WindowMsgData mData1, WindowMsgData mData2)
{
	if (APLogicMapIsShellActive() && APLogicMapHandleShellInput(window, msg, mData1, mData2) == MSG_HANDLED)
		return MSG_HANDLED;
	return handleEsc(window, msg, mData1, mData2, s_screenStates[AP_SCREEN_MISSION_INTEL], "APMissionIntel.wnd:ButtonBack");
}

WindowMsgHandledType APMissionIntelSystem(GameWindow *window, UnsignedInt msg, WindowMsgData mData1, WindowMsgData mData2)
{
	if (handleCommonSystem(msg, mData1, mData2) == MSG_HANDLED)
		return MSG_HANDLED;

	if (msg == GCM_SELECTED)
	{
		APScreenState& state = missionIntelState();
		if (state.isPopulating || state.buttonPushed || state.isShuttingDown)
			return MSG_HANDLED;
		GameWindow* combo = (GameWindow*)mData1;
		if (!combo || combo->winGetWindowId() != TheNameKeyGenerator->nameToKey("APMissionIntel.wnd:ComboMissionSelect"))
			return MSG_IGNORED;
		Int selected = -1;
		GadgetComboBoxGetSelectedPos(combo, &selected);
		selectMissionIntelMission(selected);
		populateMissionIntelScreen();
		return MSG_HANDLED;
	}

	if (msg != GBM_SELECTED)
		return MSG_IGNORED;

	GameWindow *control = (GameWindow *)mData1;
	if (control == nullptr || s_screenStates[AP_SCREEN_MISSION_INTEL].buttonPushed)
		return MSG_HANDLED;

	const Int controlID = control->winGetWindowId();
	if (controlID == TheNameKeyGenerator->nameToKey("APMissionIntel.wnd:ButtonBack"))
	{
		s_screenStates[AP_SCREEN_MISSION_INTEL].buttonPushed = TRUE;
		TheShell->pop();
	}
	else if (controlID == TheNameKeyGenerator->nameToKey("APMissionIntel.wnd:ButtonLaunch"))
	{
		const APMissionFixture* mission = selectedMissionFixture();
		if (!mission || !TheArchipelagoState || !TheCampaignManager || !TheChallengeGenerals
			|| !TheArchipelagoState->beginChallengeMissionSelection(mission->id))
		{
			populateMissionIntelScreen();
			return MSG_HANDLED;
		}
		// Preserve the current campaign setting; the bare Challenge singleton's
		// difficulty is not initialized until the ordinary retail difficulty flow.
		TheChallengeGenerals->setCurrentDifficulty(TheCampaignManager->getGameDifficulty());
		s_screenStates[AP_SCREEN_MISSION_INTEL].buttonPushed = TRUE;
		TheShell->push("Menus/ChallengeMenu.wnd");
	}

	return MSG_HANDLED;
}

void APCheckTrackerInit(WindowLayout *layout, void *userData)
{
	initScreen(layout, s_screenStates[AP_SCREEN_CHECK_TRACKER], "APCheckTracker.wnd:APCheckTrackerParent", "APCheckTrackerFade");
	s_reviewCaptureDone = FALSE;
	applyCheckTrackerSounds();
	populateCheckTrackerScreen();
}

void APCheckTrackerUpdate(WindowLayout *layout, void *userData)
{
	updateScreen(layout, s_screenStates[AP_SCREEN_CHECK_TRACKER]);
	if (!s_screenStates[AP_SCREEN_CHECK_TRACKER].isShuttingDown && refreshPlayerData()) populateCheckTrackerScreen();
	maybeCaptureReviewTarget("check-tracker", s_screenStates[AP_SCREEN_CHECK_TRACKER]);
}

void APCheckTrackerShutdown(WindowLayout *layout, void *userData)
{
	shutdownScreen(layout, userData, s_screenStates[AP_SCREEN_CHECK_TRACKER], "APCheckTrackerFade");
}

WindowMsgHandledType APCheckTrackerInput(GameWindow *window, UnsignedInt msg, WindowMsgData mData1, WindowMsgData mData2)
{
	return handleEsc(window, msg, mData1, mData2, s_screenStates[AP_SCREEN_CHECK_TRACKER], "APCheckTracker.wnd:ButtonBack");
}

WindowMsgHandledType APCheckTrackerSystem(GameWindow *window, UnsignedInt msg, WindowMsgData mData1, WindowMsgData mData2)
{
	if (handleCommonSystem(msg, mData1, mData2) == MSG_HANDLED)
		return MSG_HANDLED;

	if (msg != GBM_SELECTED)
		return MSG_IGNORED;

	GameWindow *control = (GameWindow *)mData1;
	if (control == nullptr || s_screenStates[AP_SCREEN_CHECK_TRACKER].buttonPushed)
		return MSG_HANDLED;

	if (control->winGetWindowId() == TheNameKeyGenerator->nameToKey("APCheckTracker.wnd:ButtonBack"))
	{
		s_screenStates[AP_SCREEN_CHECK_TRACKER].buttonPushed = TRUE;
		TheShell->pop();
	}
	return MSG_HANDLED;
}

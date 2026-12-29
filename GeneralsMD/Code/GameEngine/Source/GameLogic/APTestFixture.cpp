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

#include "PreRTS.h"	// This must go first in EVERY cpp file in the GameEngine

#if defined(ARCHIPELAGO_ENABLE_TEST_FIXTURE)

#include "GameLogic/APTestFixture.h"
#include "GameLogic/APBossEncounter.h"

#include "Common/ActionManager.h"
#include "Common/AudioSettings.h"
#include "Common/BuildAssistant.h"
#include "Common/DataChunk.h"
#include "Common/DisabledTypes.h"
#include "Common/Energy.h"
#include "Common/FileSystem.h"
#include "Common/GameAudio.h"
#include "Common/GameEngine.h"
#include "Common/GameState.h"
#include "Common/GlobalData.h"
#include "Common/MapObject.h"
#include "Common/MapReaderWriterInfo.h"
#include "Common/MessageStream.h"
#include "Common/Money.h"
#include "Common/Player.h"
#include "Common/PlayerList.h"
#include "Common/PlayerTemplate.h"
#include "Common/RandomValue.h"
#include "Common/Science.h"
#include "Common/ScoreKeeper.h"
#include "Common/SpecialPower.h"
#include "Common/Team.h"
#include "Common/ThingFactory.h"
#include "Common/ThingTemplate.h"
#include "Common/Upgrade.h"

#include "GameClient/CampaignManager.h"
#include "GameClient/ChallengeGenerals.h"
#include "GameClient/ClientInstance.h"
#include "GameClient/ControlBar.h"
#include "GameClient/InGameUI.h"
#include "GameClient/Shell.h"
#include "GameClient/View.h"

#include "GameLogic/AI.h"
#include "GameLogic/AIPathfind.h"
#include "GameLogic/AIStateMachine.h"
#include "GameLogic/APCampSetup.h"
#include "GameLogic/APMapNames.h"
#include "GameLogic/ArchipelagoProgress.h"
#include "GameLogic/ArchipelagoState.h"
#include "GameLogic/ExperienceTracker.h"
#include "GameLogic/GameLogic.h"
#include "GameLogic/Module/AIUpdate.h"
#include "GameLogic/Module/ActiveBody.h"
#include "GameLogic/Module/BodyModule.h"
#include "GameLogic/Module/ContainModule.h"
#include "GameLogic/Module/CreateModule.h"
#include "GameLogic/Module/DockUpdate.h"
#include "GameLogic/Module/DozerAIUpdate.h"
#include "GameLogic/Module/PointDefenseLaserUpdate.h"
#include "GameLogic/Module/ProductionUpdate.h"
#include "GameLogic/Module/SpecialPowerModule.h"
#include "GameLogic/Module/SupplyTruckAIUpdate.h"
#include "GameLogic/Module/SupplyWarehouseDockUpdate.h"
#include "GameLogic/Object.h"
#include "GameLogic/PartitionManager.h"
#include "GameLogic/ScriptActions.h"
#include "GameLogic/ScriptEngine.h"
#include "GameLogic/TerrainLogic.h"
#include "GameLogic/UnlockRegistry.h"
#include "GameLogic/UnlockableCheckSpawner.h"
#include "GameLogic/VictoryConditions.h"
#include "GameLogic/Weapon.h"
#include "GameNetwork/GameInfo.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <sstream>

APTestFixture* TheAPTestFixture = nullptr;

std::string APTestFixture::s_initialWorkingDir;
std::string APTestFixture::s_requestedScenarioPath;
std::string APTestFixture::s_requestedOutputDir;
std::string APTestFixture::s_explicitUserDataDir;
Bool APTestFixture::s_hasExplicitUserDataDir = FALSE;

namespace
{
	using ArchipelagoJson::JsonParser;
	using ArchipelagoJson::JsonValue;

	std::map<std::string, ViewLocation> s_cameraBookmarks;

	inline bool hasKey(const JsonValue& v, const char* key)
	{
		return v.get(key) != nullptr;
	}

	inline JsonValue makeJson(JsonValue::Type t)
	{
		JsonValue v;
		v.type = t;
		return v;
	}

	std::string toLowerCopy(const std::string& s)
	{
		std::string out = s;
		for (size_t i = 0; i < out.size(); ++i)
		{
			if (out[i] >= 'A' && out[i] <= 'Z')
				out[i] = static_cast<char>(out[i] - 'A' + 'a');
		}
		return out;
	}

	bool isAbsoluteWindowsPath(const std::string& p)
	{
		if (p.size() >= 2 && p[1] == ':')
			return true;
		if (p.size() >= 2 && ((p[0] == '\\' && p[1] == '\\') || (p[0] == '/' && p[1] == '/')))
			return true;
		return false;
	}

	std::string resolveAgainstBaseDir(const std::string& baseDir, const std::string& rawPath)
	{
		if (rawPath.empty())
			return std::string();
		std::string candidate = rawPath;
		if (!isAbsoluteWindowsPath(candidate) && !baseDir.empty())
		{
			candidate = baseDir;
			if (candidate.back() != '\\' && candidate.back() != '/')
				candidate.push_back('\\');
			candidate += rawPath;
		}
		char fullBuf[MAX_PATH * 4] = { 0 };
		DWORD len = ::GetFullPathNameA(candidate.c_str(), static_cast<DWORD>(sizeof(fullBuf)), fullBuf, nullptr);
		if (len > 0 && len < sizeof(fullBuf))
			return std::string(fullBuf, len);
		return candidate;
	}

	void ensureDirectoryTree(const std::string& dirPath)
	{
		if (dirPath.empty())
			return;
		std::string norm = dirPath;
		for (size_t i = 0; i < norm.size(); ++i)
		{
			if (norm[i] == '/')
				norm[i] = '\\';
		}
		for (size_t i = 0; i < norm.size(); ++i)
		{
			if (norm[i] == '\\' && i > 2)
			{
				std::string prefix = norm.substr(0, i);
				::CreateDirectoryA(prefix.c_str(), nullptr);
			}
		}
		::CreateDirectoryA(norm.c_str(), nullptr);
	}

	std::string parentDirectoryOf(const std::string& filePath)
	{
		const size_t slash = filePath.find_last_of("/\\");
		return slash == std::string::npos ? std::string() : filePath.substr(0, slash);
	}

	bool readEntireTextFile(const std::string& path, std::string& outText)
	{
		std::ifstream in(path.c_str(), std::ios::in | std::ios::binary);
		if (!in.is_open())
			return false;
		std::ostringstream ss;
		ss << in.rdbuf();
		outText = ss.str();
		return true;
	}

	bool readEntireTextFileWithRetry(const std::string& path, std::string& outText, int maxAttempts = 10, DWORD sleepMs = 2)
	{
		for (int attempt = 0; attempt < maxAttempts; ++attempt)
		{
			if (readEntireTextFile(path, outText) && !outText.empty())
				return true;
			if (attempt + 1 < maxAttempts)
				::Sleep(sleepMs);
		}
		return false;
	}

	std::string formatCountMapJson(const std::map<std::string, Int>& counts)
	{
		std::ostringstream mapOut;
		mapOut << '{';
		bool first = true;
		for (std::map<std::string, Int>::const_iterator it = counts.begin(); it != counts.end(); ++it)
		{
			if (!first)
				mapOut << ',';
			first = false;
			mapOut << '"' ;
			ArchipelagoProgress::writeEscaped(mapOut, it->first);
			mapOut << "\":" << it->second;
		}
		mapOut << '}';
		return mapOut.str();
	}

	std::string jsonQuote(const std::string& raw)
	{
		std::ostringstream out;
		out << '"';
		ArchipelagoProgress::writeEscaped(out, raw);
		out << '"';
		return out.str();
	}

	std::string optString(const JsonValue& obj, const char* key, const std::string& fallback = "")
	{
		const JsonValue* v = obj.get(key);
		if (v && v->type == JsonValue::JSON_STRING)
			return v->stringValue;
		return fallback;
	}

	bool optBool(const JsonValue& obj, const char* key, bool fallback = false)
	{
		const JsonValue* v = obj.get(key);
		if (v && v->type == JsonValue::JSON_BOOL)
			return v->boolValue;
		return fallback;
	}

	int optInt(const JsonValue& obj, const char* key, int fallback = 0)
	{
		const JsonValue* v = obj.get(key);
		if (v && v->type == JsonValue::JSON_NUMBER && std::isfinite(v->numberValue))
			return static_cast<int>(v->numberValue);
		return fallback;
	}

	double optDouble(const JsonValue& obj, const char* key, double fallback = 0.0)
	{
		const JsonValue* v = obj.get(key);
		if (v && v->type == JsonValue::JSON_NUMBER && std::isfinite(v->numberValue))
			return v->numberValue;
		return fallback;
	}

	std::vector<std::string> optStringOrArray(const JsonValue& obj, const char* key)
	{
		std::vector<std::string> result;
		const JsonValue* v = obj.get(key);
		if (!v)
			return result;
		if (v->type == JsonValue::JSON_STRING)
		{
			result.push_back(v->stringValue);
		}
		else if (v->type == JsonValue::JSON_ARRAY)
		{
			for (size_t i = 0; i < v->arrayValue.size(); ++i)
			{
				if (v->arrayValue[i].type == JsonValue::JSON_STRING)
					result.push_back(v->arrayValue[i].stringValue);
			}
		}
		return result;
	}

	std::vector<int> optIntOrArray(const JsonValue& obj, const char* key)
	{
		std::vector<int> result;
		const JsonValue* v = obj.get(key);
		if (!v)
			return result;
		if (v->type == JsonValue::JSON_NUMBER && std::isfinite(v->numberValue))
		{
			result.push_back(static_cast<int>(v->numberValue));
		}
		else if (v->type == JsonValue::JSON_ARRAY)
		{
			for (size_t i = 0; i < v->arrayValue.size(); ++i)
			{
				if (v->arrayValue[i].type == JsonValue::JSON_NUMBER && std::isfinite(v->arrayValue[i].numberValue))
					result.push_back(static_cast<int>(v->arrayValue[i].numberValue));
			}
		}
		return result;
	}

	AsciiString getPlayerTemplateNameForApGeneral(Int apGeneralIndex)
	{
		switch (apGeneralIndex)
		{
			case 0: return AsciiString("FactionAmericaAirForceGeneral");
			case 1: return AsciiString("FactionAmericaLaserGeneral");
			case 2: return AsciiString("FactionAmericaSuperWeaponGeneral");
			case 3: return AsciiString("FactionChinaTankGeneral");
			case 4: return AsciiString("FactionChinaInfantryGeneral");
			case 5: return AsciiString("FactionChinaNukeGeneral");
			case 6: return AsciiString("FactionGLAToxinGeneral");
			case 7: return AsciiString("FactionGLADemolitionGeneral");
			case 8: return AsciiString("FactionGLAStealthGeneral");
			case 9: return AsciiString("FactionAPCoalition");
			default: break;
		}
		return AsciiString::TheEmptyString;
	}

	Int parsePlayerGeneralSpec(const JsonValue* node)
	{
		if (!node)
			return 2; // Default USA Superweapon General
		if (node->type == JsonValue::JSON_NUMBER && std::isfinite(node->numberValue))
		{
			const int idx = static_cast<int>(node->numberValue);
			return (idx >= 0 && idx <= 8) ? idx : -1;
		}
		if (node->type == JsonValue::JSON_STRING)
		{
			const std::string s = toLowerCopy(node->stringValue);
			if (s == "0" || s == "air" || s == "air_force" || s == "airforce" || s == "factionamericaairforcegeneral")
				return 0;
			if (s == "1" || s == "laser" || s == "factionamericalasergeneral")
				return 1;
			if (s == "2" || s == "superweapon" || s == "superweapons" || s == "supw" || s == "factionamericasuperweapongeneral")
				return 2;
			if (s == "3" || s == "tank" || s == "factionchinatankgeneral")
				return 3;
			if (s == "4" || s == "infantry" || s == "infa" || s == "factionchinainfantrygeneral")
				return 4;
			if (s == "5" || s == "nuke" || s == "factionchinanukegeneral")
				return 5;
			if (s == "6" || s == "toxin" || s == "chem" || s == "factionglatoxingeneral")
				return 6;
			if (s == "7" || s == "demo" || s == "demolition" || s == "factionglademolitiongeneral")
				return 7;
			if (s == "8" || s == "stealth" || s == "slth" || s == "factionglastealthgeneral")
				return 8;
			if (s == "9" || s == "coalition" || s == "ap_coalition" || s == "factionapcoalition")
				return 9;
		}
		return -1;
	}

	std::string resolveChallengeMapSpecToRelativeMapPath(const std::string& rawSpec)
	{
		const std::string trimmed = rawSpec;
		const std::string lower = toLowerCopy(trimmed);
		if (lower == "challenge_gold" || lower == "boss" || lower == "gc_chinaboss" || lower == "gc_bossgeneral")
			return "Maps\\GC_ChinaBoss\\GC_ChinaBoss.map";

		static const char* const kCanonicalKeys[] = {
			"air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin", "boss"
		};
		for (size_t i = 0; i < sizeof(kCanonicalKeys) / sizeof(kCanonicalKeys[0]); ++i)
		{
			const char* retail = APMapNames::retailLeaf(kCanonicalKeys[i]);
			if (lower == kCanonicalKeys[i] || APMapNames::matches(kCanonicalKeys[i], trimmed.c_str())
				|| APMapNames::matches(kCanonicalKeys[i], APMapNames::leafFromPath(trimmed.c_str()).c_str()))
			{
				if (retail && retail[0] != '\0')
				{
					std::string rel = "Maps\\";
					rel += retail;
					rel += "\\";
					rel += retail;
					rel += ".map";
					return rel;
				}
			}
		}

		if (trimmed.find('\\') != std::string::npos || trimmed.find('/') != std::string::npos)
		{
			std::string copy = trimmed;
			for (size_t i = 0; i < copy.size(); ++i)
			{
				if (copy[i] == '/')
					copy[i] = '\\';
			}
			if (toLowerCopy(copy).size() >= 4 && toLowerCopy(copy).substr(copy.size() - 4) == ".map")
			{
				const std::string leaf = APMapNames::leafFromPath(copy.c_str());
				const std::string expectedSuffix = std::string("\\") + leaf + "\\" + leaf + ".map";
				if (toLowerCopy(copy).find(toLowerCopy(expectedSuffix)) == std::string::npos)
					return std::string("Maps\\") + leaf + "\\" + leaf + ".map";
				return copy;
			}
		}

		const std::string leaf = APMapNames::leafFromPath(trimmed.c_str());
		if (!leaf.empty())
			return std::string("Maps\\") + leaf + "\\" + leaf + ".map";
		return trimmed;
	}

	struct MapExtentQueryResult
	{
		Real width;
		Real height;
		bool found;
	};

	Bool parseHeightMapExtentOnly(DataChunkInput& file, DataChunkInfo* info, void* userData)
	{
		MapExtentQueryResult* res = static_cast<MapExtentQueryResult*>(userData);
		if (res == nullptr || info == nullptr)
			return TRUE;
		const Int width = file.readInt();
		const Int height = file.readInt();
		Int borderSize = 0;
		if (info->version >= K_HEIGHT_MAP_VERSION_3)
			borderSize = file.readInt();

		Int playW = width - 2 * borderSize;
		Int playH = height - 2 * borderSize;
		if (info->version >= K_HEIGHT_MAP_VERSION_4)
		{
			const Int numBorders = file.readInt();
			if (numBorders > 0)
			{
				playW = file.readInt();
				playH = file.readInt();
				for (Int i = 1; i < numBorders; ++i)
				{
					file.readInt();
					file.readInt();
				}
			}
		}
		if (playW > 0 && playH > 0)
		{
			res->width = static_cast<Real>(playW) * MAP_XY_FACTOR;
			res->height = static_cast<Real>(playH) * MAP_XY_FACTOR;
			res->found = true;
		}
		return TRUE;
	}

	void queryMapExtents(const AsciiString& mapPath, Real& outWidth, Real& outHeight)
	{
		outWidth = 0.0f;
		outHeight = 0.0f;
		if (mapPath.isEmpty())
			return;
		try
		{
			CachedFileInputStream fileStrm;
			if (!fileStrm.open(mapPath))
				return;
			DataChunkInput chunkFile(&fileStrm);
			MapExtentQueryResult res = { 0.0f, 0.0f, false };
			chunkFile.registerParser("HeightMapData", AsciiString::TheEmptyString, parseHeightMapExtentOnly);
			chunkFile.parse(&res);
			if (res.found)
			{
				outWidth = res.width;
				outHeight = res.height;
			}
		}
		catch (...)
		{
		}
	}

	const char* classifyLocalBuildingCategory(Object* obj, const std::string& tname)
	{
		if (obj == nullptr)
			return "other";
		if (obj->isKindOf(KINDOF_COMMANDCENTER))
			return "cc";
		if (obj->isKindOf(KINDOF_REBUILD_HOLE))
			return "hole";
		if (obj->isKindOf(KINDOF_FS_SUPERWEAPON)
			|| tname.find("ParticleCannon") != std::string::npos
			|| tname.find("NuclearMissile") != std::string::npos
			|| tname.find("ScudStorm") != std::string::npos)
			return "superweapon";
		if (obj->isKindOf(KINDOF_FS_POWER))
			return "power";
		if (obj->isKindOf(KINDOF_FS_SUPPLY_CENTER))
			return "supply";
		if (obj->isKindOf(KINDOF_FS_SUPPLY_DROPZONE)
			|| obj->isKindOf(KINDOF_FS_BLACK_MARKET)
			|| obj->isKindOf(KINDOF_FS_INTERNET_CENTER))
			return "income";
		if (obj->isKindOf(KINDOF_FS_BASE_DEFENSE))
			return "defense";
		if (obj->isKindOf(KINDOF_FS_ADVANCED_TECH)
			|| obj->isKindOf(KINDOF_FS_STRATEGY_CENTER)
			|| obj->isKindOf(KINDOF_FS_TECHNOLOGY))
			return "tech";
		if (obj->isKindOf(KINDOF_FS_BARRACKS)
			|| obj->isKindOf(KINDOF_FS_WARFACTORY)
			|| obj->isKindOf(KINDOF_FS_AIRFIELD)
			|| obj->getProductionUpdateInterface() != nullptr)
			return "production";
		return "other";
	}

	bool isStingerOrTurretCrewName(const std::string& tname)
	{
		if (tname.empty())
			return false;
		const std::string lower = toLowerCopy(tname);
		return lower.find("stingersoldier") != std::string::npos;
	}

	bool isStructureContainedInfantry(const Object* obj)
	{
		if (obj == nullptr || !obj->isKindOf(KINDOF_INFANTRY))
			return false;
		const Object* container = obj->getContainedBy();
		return container != nullptr && container->isKindOf(KINDOF_STRUCTURE);
	}

	bool isActivelyFerryingWorker(Object* obj)
	{
		if (obj == nullptr || obj->isEffectivelyDead())
			return false;
		AIUpdateInterface* ai = obj->getAIUpdateInterface();
		SupplyTruckAIInterface* st = ai ? ai->getSupplyTruckAIInterface() : nullptr;
		return st != nullptr && (st->isCurrentlyFerryingSupplies() || st->isForcedIntoWantingState());
	}

	bool isArmedMobileCombatUnit(Object* obj, const std::string& tname)
	{
		if (obj == nullptr || obj->isEffectivelyDead())
			return false;
		if (!obj->isKindOf(KINDOF_INFANTRY) && !obj->isKindOf(KINDOF_VEHICLE) && !obj->isKindOf(KINDOF_AIRCRAFT))
			return false;
		if (obj->getAIUpdateInterface() == nullptr)
			return false;
		if (obj->getContainedBy() != nullptr)
			return false;
		if (obj->isKindOf(KINDOF_DOZER) || obj->isKindOf(KINDOF_HARVESTER) || obj->isKindOf(KINDOF_MONEY_HACKER)
			|| obj->isKindOf(KINDOF_INERT) || obj->isKindOf(KINDOF_NO_SELECT)
			|| obj->isKindOf(KINDOF_EMP_HARDENED) || obj->isKindOf(KINDOF_DRONE) || obj->isKindOf(KINDOF_PARACHUTE))
		{
			return false;
		}
		if (tname.compare(0, 13, "ToxicInfantry") == 0
			|| tname == "ChinaArtilleryCannon"
			|| isStingerOrTurretCrewName(tname))
		{
			return false;
		}
		if (obj->isKindOf(KINDOF_TRANSPORT) && !obj->isKindOf(KINDOF_CAN_ATTACK) && !obj->hasAnyWeapon())
			return false;
		return true;
	}
}

//-------------------------------------------------------------------------------------------------
APTestFixture::APTestFixture()
	: m_active(FALSE)
	, m_finished(FALSE)
	, m_passed(FALSE)
	, m_exitCode(1)
	, m_executionMode(MODE_BATCH)
	, m_allowTriggerVictory(FALSE)
	, m_exitOnComplete(TRUE)
	, m_missionLaunched(FALSE)
	, m_missionActive(FALSE)
	, m_observedVictory(FALSE)
	, m_observedDefeat(FALSE)
	, m_lastSaveLoadVerified(FALSE)
	, m_playerGeneralIndex(2)
	, m_difficulty(DIFFICULTY_NORMAL)
	, m_randomSeed(0u)
	, m_maxFrames(18000u)
	, m_maxWallClockSeconds(120u)
	, m_telemetryIntervalFrames(30u)
	, m_recordSpatialTelemetry(FALSE)
	, m_mapWidth(0.0f)
	, m_mapHeight(0.0f)
	, m_baseThreatRadius(600u)
	, m_startTickMs(::GetTickCount64())
	, m_lastTelemetryFrame(0xFFFFFFFFu)
	, m_totalFramesObserved(0u)
	, m_nextActionIndex(0u)
	, m_waitingFastForward(FALSE)
	, m_fastForwardStartFrame(0u)
	, m_fastForwardTargetFrame(0u)
	, m_fastForwardMaxFrame(0u)
	, m_fastForwardBaselineCash(0u)
	, m_stepPaused(FALSE)
	, m_stepPauseUntilFrame(0u)
	, m_lastStepCommandSeq(0)
	, m_stepStatusDirty(FALSE)
	, m_checkKillCount(0)
	, m_lockRefusalCount(0)
	, m_bridgeUnlockCount(0)
	, m_saveCount(0)
	, m_loadCount(0)
	, m_assertionsPassed(0)
	, m_assertionsFailed(0)
	, m_actionsExecuted(0)
{
}

APTestFixture::~APTestFixture()
{
	if (m_active && !m_finished)
	{
		failScenario("Engine shut down before scenario reached completion", "premature_shutdown");
	}
}

Int APTestFixture::finalizeAndGetExitCode()
{
	if (m_active && !m_finished)
	{
		failScenario("Engine exited before scenario reached completion", "premature_shutdown");
	}
	return m_exitCode;
}

void APTestFixture::setInitialWorkingDirectory(const char* dir)
{
	if (dir && dir[0] != '\0')
		s_initialWorkingDir = dir;
}

void APTestFixture::notifyExplicitUserDataDir(const char* dir)
{
	if (dir && dir[0] != '\0')
	{
		s_hasExplicitUserDataDir = TRUE;
		s_explicitUserDataDir = resolveAgainstBaseDir(s_initialWorkingDir, dir);
	}
}

void APTestFixture::configureFromCommandLine(const char* scenarioPath)
{
	if (scenarioPath && scenarioPath[0] != '\0')
		s_requestedScenarioPath = resolveAgainstBaseDir(s_initialWorkingDir, scenarioPath);
	else
		s_requestedScenarioPath = "__MISSING_SCENARIO_ARG__";

	// Multi-instance isolation so headless fixture never collides with desktop Zero Hour
	// and supports parallel v2 Hold/Win balance workers.
	if (!rts::ClientInstance::isInitialized())
	{
		rts::ClientInstance::setMultiInstance(TRUE);
		rts::ClientInstance::skipPrimaryInstance();
	}
}

void APTestFixture::configureOutputDirFromCommandLine(const char* outputDir)
{
	if (outputDir && outputDir[0] != '\0')
		s_requestedOutputDir = resolveAgainstBaseDir(s_initialWorkingDir, outputDir);
}

Bool APTestFixture::isRequested()
{
	return !s_requestedScenarioPath.empty();
}

Bool APTestFixture::hasExplicitUserDataDir()
{
	return s_hasExplicitUserDataDir;
}

void APTestFixture::validateStartupOrExit()
{
	if (!isRequested())
		return;

	auto abortStartup = [](const std::string& msg) {
		fprintf(stderr, "[APTestFixture FATAL] %s\n", msg.c_str());
		fflush(stderr);
		if (!s_requestedOutputDir.empty())
		{
			ensureDirectoryTree(s_requestedOutputDir);
			std::ostringstream out;
			out << "{\n"
				<< "  \"schemaVersion\": 1,\n"
				<< "  \"passed\": false,\n"
				<< "  \"exitCode\": 2,\n"
				<< "  \"failureCategory\": \"startup_gate\",\n"
				<< "  \"failureReason\": " << jsonQuote(msg) << "\n"
				<< "}\n";
			std::string err;
			ArchipelagoProgress::atomicWrite(s_requestedOutputDir + "\\summary.json", out.str(), err);
		}
		_exit(2);
	};

	if (!TheGlobalData || !TheGlobalData->m_headless)
	{
		abortStartup("-apTestFixture strictly requires -headless on the command line.");
	}

	if (!s_hasExplicitUserDataDir || s_explicitUserDataDir.empty())
	{
		abortStartup("-apTestFixture strictly requires an isolated per-run -userDataDir.");
	}

	const std::string lowerUserData = toLowerCopy(s_explicitUserDataDir);
	if (lowerUserData.find("command and conquer generals zero hour data") != std::string::npos)
	{
		abortStartup("-apTestFixture refuses to run against the default player Documents Zero Hour Data directory.");
	}

	if (s_requestedScenarioPath == "__MISSING_SCENARIO_ARG__")
	{
		abortStartup("-apTestFixture requires a <scenario.json> file path argument.");
	}

	// Ensure TheGlobalData uses the resolved absolute userDataDir even after WinMain changes CWD to exe dir.
	std::string normalizedUserData = s_explicitUserDataDir;
	if (!normalizedUserData.empty() && normalizedUserData.back() != '\\' && normalizedUserData.back() != '/')
		normalizedUserData.push_back('\\');
	ensureDirectoryTree(normalizedUserData);
	TheWritableGlobalData->setPath_UserData(AsciiString(normalizedUserData.c_str()));

	if (TheAPTestFixture == nullptr)
		TheAPTestFixture = new APTestFixture();

	std::string loadError;
	if (!TheAPTestFixture->loadScenarioFile(loadError))
	{
		abortStartup("Failed to load scenario JSON '" + s_requestedScenarioPath + "': " + loadError);
	}
}

bool APTestFixture::loadScenarioFile(std::string& outError)
{
	m_scenarioPath = s_requestedScenarioPath;
	std::string text;
	if (!readEntireTextFile(m_scenarioPath, text))
	{
		outError = "cannot open file";
		return false;
	}

	if (!JsonParser(text).parse(m_scenarioDoc, outError))
		return false;

	if (m_scenarioDoc.type != JsonValue::JSON_OBJECT)
	{
		outError = "root must be a JSON object";
		return false;
	}

	m_scenarioId = optString(m_scenarioDoc, "scenarioId", "unnamed_scenario");
	m_description = optString(m_scenarioDoc, "description", "");
	m_mapSpec = optString(m_scenarioDoc, "map", "GC_TankGeneral");
	m_resolvedMapPath = resolveChallengeMapSpecToRelativeMapPath(m_mapSpec);
	m_playerGeneralIndex = parsePlayerGeneralSpec(m_scenarioDoc.get("playerGeneral"));
	if (m_playerGeneralIndex < 0 || m_playerGeneralIndex > 9)
	{
		outError = "invalid playerGeneral (expected 0..9 or canonical general name / coalition)";
		return false;
	}

	const std::string diffStr = toLowerCopy(optString(m_scenarioDoc, "difficulty", "normal"));
	if (diffStr == "easy")
		m_difficulty = DIFFICULTY_EASY;
	else if (diffStr == "hard")
		m_difficulty = DIFFICULTY_HARD;
	else
		m_difficulty = DIFFICULTY_NORMAL;

	const std::string modeStr = toLowerCopy(optString(m_scenarioDoc, "executionMode", "batch"));
	m_executionMode = (modeStr == "step_pause") ? MODE_STEP_PAUSE : MODE_BATCH;

	m_randomSeed = static_cast<UnsignedInt>(std::max(0, optInt(m_scenarioDoc, "randomSeed", 0)));
	m_maxFrames = static_cast<UnsignedInt>(std::max(5, optInt(m_scenarioDoc, "maxFrames", 18000)));
	m_maxWallClockSeconds = static_cast<UnsignedInt>(std::max(1, optInt(m_scenarioDoc, "maxWallClockSeconds", 120)));
	m_telemetryIntervalFrames = static_cast<UnsignedInt>(std::max(1, optInt(m_scenarioDoc, "telemetryIntervalFrames", 30)));
	m_recordSpatialTelemetry = optBool(m_scenarioDoc, "recordSpatialTelemetry", false) ? TRUE : FALSE;
	m_baseThreatRadius = static_cast<UnsignedInt>(std::max(100, optInt(m_scenarioDoc, "baseThreatRadius", 600)));
	m_allowTriggerVictory = optBool(m_scenarioDoc, "allowTriggerVictory", false) ? TRUE : FALSE;
	m_exitOnComplete = optBool(m_scenarioDoc, "exitOnComplete", true) ? TRUE : FALSE;

	const std::string baseUserData = TheGlobalData ? TheGlobalData->getPath_UserData().str() : s_explicitUserDataDir;
	m_outputDir = !s_requestedOutputDir.empty() ? s_requestedOutputDir : baseUserData;
	ensureDirectoryTree(m_outputDir);
	std::string outPrefix = m_outputDir;
	if (!outPrefix.empty() && outPrefix.back() != '\\' && outPrefix.back() != '/')
		outPrefix.push_back('\\');

	const std::string customEvents = optString(m_scenarioDoc, "eventsJsonlPath", "");
	const std::string customSummary = optString(m_scenarioDoc, "summaryJsonPath", "");
	const std::string scenarioBase = parentDirectoryOf(m_scenarioPath);
	m_eventsJsonlPath = customEvents.empty()
		? (outPrefix + "events.jsonl")
		: resolveAgainstBaseDir(scenarioBase, customEvents);
	m_summaryJsonPath = customSummary.empty()
		? (outPrefix + "summary.json")
		: resolveAgainstBaseDir(scenarioBase, customSummary);
	m_stepControlPath = outPrefix + "step-control.json";
	m_stepResponsePath = outPrefix + "step-status.json";

	ensureDirectoryTree(parentDirectoryOf(m_eventsJsonlPath));
	ensureDirectoryTree(parentDirectoryOf(m_summaryJsonPath));

	// Truncate events.jsonl cleanly for this run.
	{
		std::ofstream trunc(m_eventsJsonlPath.c_str(), std::ios::out | std::ios::trunc | std::ios::binary);
		if (!trunc.is_open())
		{
			outError = "unable to open eventsJsonlPath for writing: " + m_eventsJsonlPath;
			return false;
		}
	}

	m_actions.clear();
	m_mediumCampReach.clear();
	const JsonValue* actionsNode = m_scenarioDoc.get("actions");
	if (actionsNode != nullptr)
	{
		if (actionsNode->type != JsonValue::JSON_ARRAY)
		{
			outError = "'actions' must be an array";
			return false;
		}
		m_actions = actionsNode->arrayValue;
	}

	if (m_executionMode == MODE_STEP_PAUSE)
	{
		m_stepPaused = optBool(m_scenarioDoc, "startPaused", false) ? TRUE : FALSE;
	}

	m_startTickMs = ::GetTickCount64();
	m_active = TRUE;
	return true;
}

void APTestFixture::onEngineInitialized()
{
	if (!m_active)
		return;

	s_cameraBookmarks.clear();
	queryMapExtents(AsciiString(m_resolvedMapPath.c_str()), m_mapWidth, m_mapHeight);

	std::ostringstream fields;
	fields << std::fixed << std::setprecision(1)
		<< "\"scenarioId\":" << jsonQuote(m_scenarioId)
		<< ",\"mapSpec\":" << jsonQuote(m_mapSpec)
		<< ",\"resolvedMap\":" << jsonQuote(m_resolvedMapPath)
		<< ",\"playerGeneral\":" << m_playerGeneralIndex
		<< ",\"telemetryIntervalFrames\":" << m_telemetryIntervalFrames
		<< ",\"recordSpatialTelemetry\":" << (m_recordSpatialTelemetry ? "true" : "false")
		<< ",\"mapWidth\":" << m_mapWidth
		<< ",\"mapHeight\":" << m_mapHeight
		<< ",\"maxFrames\":" << m_maxFrames
		<< ",\"maxWallClockSeconds\":" << m_maxWallClockSeconds
		<< ",\"executionMode\":" << jsonQuote(m_executionMode == MODE_STEP_PAUSE ? "step_pause" : "batch");
	appendEventJsonLine("scenario_start", fields.str());
}

Bool APTestFixture::prepareInitialMissionLaunch()
{
	if (!m_active || m_finished)
		return FALSE;

	// Stage optional initial Archipelago files inside isolated userDataDir/Archipelago before mission start.
	const std::string archDir = std::string(TheGlobalData->getPath_UserData().str()) + "Archipelago";
	ensureDirectoryTree(archDir);

	if (optBool(m_scenarioDoc, "wipeProgressOnStart", false) && TheArchipelagoState != nullptr)
	{
		TheArchipelagoState->wipeProgress();
	}

	const JsonValue* seedSlotNode = m_scenarioDoc.get("initialSeedSlotData");
	if (seedSlotNode != nullptr && seedSlotNode->type == JsonValue::JSON_OBJECT)
	{
		std::string err;
		const std::string slotText = ArchipelagoProgress::jsonText(*seedSlotNode) + "\n";
		if (!ArchipelagoProgress::atomicWrite(archDir + "\\Seed-Slot-Data.json", slotText, err))
		{
			failScenario("Failed to stage initialSeedSlotData: " + err, "bridge_stage_error");
			return FALSE;
		}
	}
	else
	{
		const std::string seedSlotPath = optString(m_scenarioDoc, "initialSeedSlotDataFile", "");
		if (!seedSlotPath.empty())
		{
			std::string rawText, err;
			const std::string resolved = resolveAgainstBaseDir(parentDirectoryOf(m_scenarioPath), seedSlotPath);
			if (!readEntireTextFile(resolved, rawText)
				|| !ArchipelagoProgress::atomicWrite(archDir + "\\Seed-Slot-Data.json", rawText, err))
			{
				failScenario("Failed to copy initialSeedSlotDataFile: " + resolved, "bridge_stage_error");
				return FALSE;
			}
		}
	}

	const JsonValue* inboundNode = m_scenarioDoc.get("initialBridgeInbound");
	if (inboundNode != nullptr && inboundNode->type == JsonValue::JSON_OBJECT)
	{
		std::string err;
		const std::string inboundText = ArchipelagoProgress::jsonText(*inboundNode) + "\n";
		if (!ArchipelagoProgress::atomicWrite(archDir + "\\Bridge-Inbound.json", inboundText, err))
		{
			failScenario("Failed to stage initialBridgeInbound: " + err, "bridge_stage_error");
			return FALSE;
		}
	}
	else
	{
		const std::string inboundFile = optString(m_scenarioDoc, "initialBridgeInboundFile", "");
		if (!inboundFile.empty())
		{
			std::string rawText, err;
			const std::string resolved = resolveAgainstBaseDir(parentDirectoryOf(m_scenarioPath), inboundFile);
			if (!readEntireTextFile(resolved, rawText)
				|| !ArchipelagoProgress::atomicWrite(archDir + "\\Bridge-Inbound.json", rawText, err))
			{
				failScenario("Failed to copy initialBridgeInboundFile: " + resolved, "bridge_stage_error");
				return FALSE;
			}
		}
	}

	const std::string customDemoIni = optString(m_scenarioDoc, "customUnlockableChecksIniContent", "");
	if (!customDemoIni.empty())
	{
		const std::string userIniDir = std::string(TheGlobalData->getPath_UserData().str()) + "INI";
		ensureDirectoryTree(userIniDir);
		std::string err;
		ArchipelagoProgress::atomicWrite(userIniDir + "\\UnlockableChecksDemo.ini", customDemoIni, err);
	}

	if (TheArchipelagoState != nullptr)
	{
		TheArchipelagoState->reset();
	}

	if (TheChallengeGenerals == nullptr || TheCampaignManager == nullptr || ThePlayerTemplateStore == nullptr)
	{
		failScenario("Challenge globals unavailable during prepareInitialMissionLaunch", "launch_error");
		return FALSE;
	}

	const AsciiString requestedTemplateName = getPlayerTemplateNameForApGeneral(m_playerGeneralIndex);
	const GeneralPersona* generals = TheChallengeGenerals->getChallengeGenerals();
	const GeneralPersona* playerPersona = nullptr;
	Int templateNum = -1;
	if (m_playerGeneralIndex == 9)
	{
		// Coalition launches directly into GC_ChinaBoss without a ChallengeMenu GeneralPersona.
		templateNum = ThePlayerTemplateStore->getTemplateNumByName(requestedTemplateName);
		playerPersona = &generals[0];
	}
	else
	{
		for (Int i = 0; i < NUM_GENERALS; ++i)
		{
			if (generals[i].getPlayerTemplateName().compareNoCase(requestedTemplateName) == 0)
			{
				playerPersona = &generals[i];
				break;
			}
		}
		if (playerPersona == nullptr)
		{
			failScenario("Missing GeneralPersona for template " + std::string(requestedTemplateName.str()), "launch_error");
			return FALSE;
		}
		templateNum = ThePlayerTemplateStore->getTemplateNumByName(playerPersona->getPlayerTemplateName());
	}
	const PlayerTemplate* playerTemplate = (templateNum >= 0) ? ThePlayerTemplateStore->getNthPlayerTemplate(templateNum) : nullptr;
	if (playerTemplate == nullptr)
	{
		failScenario("Missing PlayerTemplate for " + std::string(requestedTemplateName.str()), "launch_error");
		return FALSE;
	}

	TheWritableGlobalData->m_shellMapOn = FALSE;
	TheWritableGlobalData->m_playIntro = FALSE;
	TheWritableGlobalData->m_breakTheMovie = FALSE;
	if (TheShell != nullptr)
		TheShell->hideShell();

	if (TheChallengeGameInfo == nullptr)
		TheChallengeGameInfo = NEW SkirmishGameInfo;

	TheChallengeGameInfo->init();
	TheChallengeGameInfo->clearSlotList();
	TheChallengeGameInfo->reset();
	TheChallengeGameInfo->enterGame();

	const std::string targetLeaf = APMapNames::leafFromPath(m_resolvedMapPath.c_str());
	Bool matchedMission = FALSE;

	auto trySelectMissionInCampaign = [&](const AsciiString& campaignName) -> Bool {
		TheCampaignManager->setCampaign(campaignName);
		Campaign* campaign = TheCampaignManager->getCurrentCampaign();
		if (campaign == nullptr || !campaign->isChallengeCampaign())
			return FALSE;
		for (Campaign::MissionListIt it = campaign->m_missions.begin(); it != campaign->m_missions.end(); ++it)
		{
			Mission* mission = *it;
			if (mission != nullptr)
			{
				const std::string missionLeaf = APMapNames::leafFromPath(mission->m_mapName.str());
				if (APMapNames::equal(missionLeaf.c_str(), targetLeaf.c_str()))
				{
					TheCampaignManager->setCampaignAndMission(campaignName, mission->m_name);
					return TRUE;
				}
			}
		}
		return FALSE;
	};

	matchedMission = trySelectMissionInCampaign(playerPersona->getCampaign());
	if (!matchedMission)
	{
		// Fallback for mirror-general tests (e.g., Tank player on GC_TankGeneral):
		// locate any Challenge campaign containing the target mission leaf.
		for (Int i = 0; i < NUM_GENERALS && !matchedMission; ++i)
		{
			if (generals[i].getCampaign().isNotEmpty())
				matchedMission = trySelectMissionInCampaign(generals[i].getCampaign());
		}
	}

	TheChallengeGenerals->setCurrentPlayerTemplateNum(templateNum);
	TheCampaignManager->setGameDifficulty(m_difficulty);
	if (TheScriptEngine != nullptr)
		TheScriptEngine->setGlobalDifficulty(m_difficulty);

	GameSlot slot;
	slot.setState(SLOT_PLAYER, playerTemplate->getDisplayName());
	slot.setPlayerTemplate(templateNum);
	TheChallengeGameInfo->setSlot(0, slot);

	AsciiString pendingMap = matchedMission ? TheCampaignManager->getCurrentMap() : AsciiString(m_resolvedMapPath.c_str());
	if (pendingMap.isEmpty())
		pendingMap.set(m_resolvedMapPath.c_str());

	TheWritableGlobalData->m_initialFile = pendingMap;
	TheWritableGlobalData->m_pendingFile = pendingMap;
	TheChallengeGameInfo->setMap(pendingMap);

	GameMessage* msg = TheMessageStream->appendMessage(GameMessage::MSG_NEW_GAME);
	msg->appendIntegerArgument(GAME_SINGLE_PLAYER);
	msg->appendIntegerArgument(m_difficulty);
	msg->appendIntegerArgument(TheCampaignManager->getRankPoints());
	InitRandom(m_randomSeed);

	m_missionLaunched = TRUE;
	return TRUE;
}

Bool APTestFixture::shouldPauseLogicStep()
{
	if (!m_active || m_finished || m_executionMode != MODE_STEP_PAUSE)
		return FALSE;
	// Allow MSG_NEW_GAME to load the mission first before holding GameLogic paused.
	if (TheGameLogic == nullptr || !TheGameLogic->isInGame() || TheGameLogic->isInShellGame())
		return FALSE;
	if (m_stepStatusDirty && !m_pendingStepStatusPayload.empty())
	{
		writeStepStatusAtomicWithRetry(m_pendingStepStatusPayload);
	}
	pollExternalStepControl();
	if (m_stepPaused)
		::Sleep(2);
	return m_stepPaused;
}

bool APTestFixture::writeStepStatusAtomicWithRetry(const std::string& payload)
{
	if (m_stepResponsePath.empty())
		return false;
	std::string writeErr;
	for (int attempt = 0; attempt < 60; ++attempt)
	{
		if (ArchipelagoProgress::atomicWrite(m_stepResponsePath, payload, writeErr))
		{
			m_stepStatusDirty = FALSE;
			m_pendingStepStatusPayload.clear();
			return true;
		}
		if (attempt + 1 < 60)
			::Sleep(5);
	}
	m_pendingStepStatusPayload = payload;
	m_stepStatusDirty = TRUE;
	return false;
}

void APTestFixture::pollExternalStepControl()
{
	if (m_executionMode != MODE_STEP_PAUSE || m_stepControlPath.empty())
		return;

	std::string text, error;
	if (!readEntireTextFileWithRetry(m_stepControlPath, text))
		return;

	JsonValue cmd;
	if (!JsonParser(text).parse(cmd, error) || cmd.type != JsonValue::JSON_OBJECT)
		return;

	const Int seq = optInt(cmd, "sequence", 0);
	if (seq <= m_lastStepCommandSeq)
		return;
	m_lastStepCommandSeq = seq;

	const JsonValue* injectedActions = cmd.get("appendActions");
	if (injectedActions && injectedActions->type == JsonValue::JSON_ARRAY)
	{
		for (size_t i = 0; i < injectedActions->arrayValue.size(); ++i)
			m_actions.push_back(injectedActions->arrayValue[i]);
	}

	const std::string op = toLowerCopy(optString(cmd, "command", ""));
	const UnsignedInt curFrame = TheGameLogic ? TheGameLogic->getFrame() : 0u;
	if (op == "pause")
	{
		m_stepPaused = TRUE;
	}
	else if (op == "resume")
	{
		m_stepPaused = FALSE;
		m_stepPauseUntilFrame = 0u;
	}
	else if (op == "step")
	{
		const UnsignedInt stepFrames = static_cast<UnsignedInt>(std::max(1, optInt(cmd, "frames", 1)));
		m_stepPaused = FALSE;
		m_stepPauseUntilFrame = curFrame + stepFrames;
	}
	else if (op == "quit")
	{
		completeScenarioSuccess("External step controller requested quit");
		return;
	}

	std::ostringstream status;
	status << "{\n"
		<< "  \"acknowledgedSequence\": " << m_lastStepCommandSeq << ",\n"
		<< "  \"paused\": " << (m_stepPaused ? "true" : "false") << ",\n"
		<< "  " << buildTelemetryJsonFields() << "\n"
		<< "}\n";
	writeStepStatusAtomicWithRetry(status.str());
}

void APTestFixture::onPostFrameTick()
{
	if (!m_active || m_finished)
		return;

	const ULONGLONG elapsedMs = ::GetTickCount64() - m_startTickMs;
	if (elapsedMs > static_cast<ULONGLONG>(m_maxWallClockSeconds) * 1000ULL)
	{
		std::ostringstream msg;
		msg << "Exceeded maxWallClockSeconds (" << m_maxWallClockSeconds << "s, elapsed=" << elapsedMs << "ms)";
		failScenario(msg.str(), "wall_clock_timeout");
		return;
	}

	if (TheGameLogic == nullptr || !TheGameLogic->isInGame() || TheGameLogic->isInShellGame())
	{
		// If the mission ended via victory/clearGameData and all actions/assertions succeeded, finalize cleanly.
		if (m_missionActive && m_observedVictory && m_nextActionIndex >= m_actions.size() && !m_waitingFastForward)
		{
			completeScenarioSuccess("Mission victorious and all scenario actions completed");
		}
		return;
	}

	m_missionActive = TRUE;
	const UnsignedInt frame = TheGameLogic->getFrame();
	m_totalFramesObserved = frame;

	if (frame > m_maxFrames)
	{
		std::ostringstream msg;
		msg << "Exceeded maxFrames (" << m_maxFrames << " frames)";
		failScenario(msg.str(), "frame_timeout");
		return;
	}

	reconcilePendingProductionTags();

	if (m_lastTelemetryFrame == 0xFFFFFFFFu || (frame >= m_lastTelemetryFrame + m_telemetryIntervalFrames))
	{
		m_lastTelemetryFrame = frame;
		updateMediumCampReachTracking(frame);
		appendEventJsonLine("telemetry", buildTelemetryJsonFields(false));
		if (m_recordSpatialTelemetry)
		{
			appendEventJsonLine("spatial", buildSpatialTelemetryJsonFields());
		}
	}

	if (m_executionMode == MODE_STEP_PAUSE && m_stepPauseUntilFrame > 0u && frame >= m_stepPauseUntilFrame)
	{
		m_stepPaused = TRUE;
		m_stepPauseUntilFrame = 0u;
		std::ostringstream status;
		status << "{\n"
			<< "  \"acknowledgedSequence\": " << m_lastStepCommandSeq << ",\n"
			<< "  \"paused\": true,\n"
			<< "  " << buildTelemetryJsonFields() << "\n"
			<< "}\n";
		writeStepStatusAtomicWithRetry(status.str());
	}

	// Wait at least frame >= 2 before executing actions so Player, Team, and Spawner init have settled.
	if (frame < 2u)
		return;

	if (m_waitingFastForward)
	{
		if (isFastForwardSatisfied())
		{
			m_waitingFastForward = FALSE;
		}
		else if (m_fastForwardMaxFrame > 0u && frame >= m_fastForwardMaxFrame)
		{
			const bool failOnTimeout = optBool(m_activeFastForwardSpec, "failOnPredicateTimeout", true);
			const bool hasPredicate =
				hasKey(m_activeFastForwardSpec, "untilCheckComplete")
				|| hasKey(m_activeFastForwardSpec, "untilLocationComplete")
				|| hasKey(m_activeFastForwardSpec, "untilObjectDead")
				|| hasKey(m_activeFastForwardSpec, "untilTargetHpBelowPct")
				|| hasKey(m_activeFastForwardSpec, "untilTagExists")
				|| hasKey(m_activeFastForwardSpec, "untilConstructionComplete")
				|| hasKey(m_activeFastForwardSpec, "untilUpgradeComplete")
				|| hasKey(m_activeFastForwardSpec, "untilBridgeSequenceAtLeast")
				|| hasKey(m_activeFastForwardSpec, "untilSpawnedChecksMin")
				|| hasKey(m_activeFastForwardSpec, "untilVictory");
			if (hasPredicate && failOnTimeout)
			{
				std::ostringstream err;
				err << "fast_forward predicate timed out at frame " << frame
					<< " (limit " << m_fastForwardMaxFrame << ")";
				failScenario(err.str(), "fast_forward_timeout");
				return;
			}
			m_waitingFastForward = FALSE;
		}
		else
		{
			return;
		}
	}

	// Execute all actions ready on this frame until an action initiates a fast_forward wait
	// or schedules a future atFrame.
	while (!m_finished && !m_waitingFastForward && m_nextActionIndex < m_actions.size())
	{
		const JsonValue& action = m_actions[m_nextActionIndex];
		const int atFrame = optInt(action, "atFrame", -1);
		const UnsignedInt curFrame = TheGameLogic ? TheGameLogic->getFrame() : frame;
		if (atFrame >= 0 && curFrame < static_cast<UnsignedInt>(atFrame))
			break;

		const size_t currentIdx = m_nextActionIndex;
		++m_nextActionIndex;
		if (!executeAction(currentIdx, action))
			return;

		// If action triggered clearGameData or loadGame, re-evaluate on next tick if no longer in game.
		if (TheGameLogic == nullptr || !TheGameLogic->isInGame())
			break;
	}

	if (!m_finished && !m_waitingFastForward && m_nextActionIndex >= m_actions.size() && m_executionMode == MODE_BATCH)
	{
		if (m_exitOnComplete)
		{
			completeScenarioSuccess("All scenario actions and assertions passed");
		}
	}
}

void APTestFixture::onMissionEnded(Bool victorious)
{
	if (!m_active || m_finished)
		return;

	if (victorious)
	{
		m_observedVictory = TRUE;
		std::ostringstream fields;
		fields << "\"victorious\":true," << buildTelemetryJsonFields(false);
		appendEventJsonLine("victory", fields.str());
	}
	else
	{
		m_observedDefeat = TRUE;
		std::ostringstream fields;
		fields << "\"victorious\":false," << buildTelemetryJsonFields(false);
		appendEventJsonLine("defeat", fields.str());
	}

	// Allow remaining post-victory assert actions (which inspect ArchipelagoState / Bridge-Outbound.json)
	// to run immediately before GameEngine::reset() / setQuitting(TRUE) exits the main loop!
	if (m_waitingFastForward && hasKey(m_activeFastForwardSpec, "untilVictory") && victorious)
	{
		m_waitingFastForward = FALSE;
	}

	while (!m_finished && !m_waitingFastForward && m_nextActionIndex < m_actions.size())
	{
		const JsonValue& action = m_actions[m_nextActionIndex];
		const std::string type = toLowerCopy(optString(action, "type", ""));
		if (type != "assert" && type != "bridge_inject" && type != "record_snapshot")
			break;
		const size_t currentIdx = m_nextActionIndex;
		++m_nextActionIndex;
		if (!executeAction(currentIdx, action))
			return;
	}

	if (!m_finished && !m_waitingFastForward && m_nextActionIndex >= m_actions.size())
	{
		completeScenarioSuccess(victorious ? "Mission ended in victory and all assertions passed" : "Mission ended and all assertions passed");
	}
}

void APTestFixture::onCheckKilled(
	const Object* victim,
	const AsciiString& checkId,
	const AsciiString& tier,
	Int cashAwarded,
	UnsignedInt cashBefore,
	UnsignedInt cashAfter,
	Bool isNewCheck,
	Bool usesSlotData)
{
	if (!m_active || m_finished)
		return;

	++m_checkKillCount;
	std::ostringstream fields;
	fields << "\"checkId\":" << jsonQuote(checkId.str())
		<< ",\"victimId\":" << (victim ? static_cast<int>(victim->getID()) : 0)
		<< ",\"victimTemplate\":" << jsonQuote(victim && victim->getTemplate() ? victim->getTemplate()->getName().str() : "")
		<< ",\"tier\":" << jsonQuote(tier.isEmpty() ? "medium" : tier.str())
		<< ",\"cashAwarded\":" << cashAwarded
		<< ",\"cashBefore\":" << cashBefore
		<< ",\"cashAfter\":" << cashAfter
		<< ",\"isNewCheck\":" << (isNewCheck ? "true" : "false")
		<< ",\"seeded\":" << (usesSlotData ? "true" : "false")
		<< ",\"checkKillCount\":" << m_checkKillCount;
	appendEventJsonLine("check_kill", fields.str());
}

void APTestFixture::onBridgeStateImported(
	Int previousSequence,
	Int currentSequence,
	const std::vector<AsciiString>& newlyUnlockedGroups)
{
	if (!m_active || m_finished || !m_missionLaunched)
		return;

	++m_bridgeUnlockCount;
	std::ostringstream groupsJson;
	groupsJson << '[';
	for (size_t i = 0; i < newlyUnlockedGroups.size(); ++i)
	{
		if (i > 0)
			groupsJson << ',';
		groupsJson << jsonQuote(newlyUnlockedGroups[i].str());
	}
	groupsJson << ']';

	std::ostringstream fields;
	fields << "\"previousSequence\":" << previousSequence
		<< ",\"currentSequence\":" << currentSequence
		<< ",\"newlyUnlockedGroups\":" << groupsJson.str()
		<< ",\"bridgeUnlockCount\":" << m_bridgeUnlockCount;
	appendEventJsonLine("bridge_unlock", fields.str());
}

void APTestFixture::emitLockRefusal(
	const std::string& actionKind,
	const std::string& targetName,
	bool uiBlocked,
	bool multiSelectUiBlocked,
	bool backendBlocked,
	const std::string& reason)
{
	++m_lockRefusalCount;
	std::ostringstream fields;
	fields << "\"actionKind\":" << jsonQuote(actionKind)
		<< ",\"target\":" << jsonQuote(targetName)
		<< ",\"uiBlocked\":" << (uiBlocked ? "true" : "false")
		<< ",\"multiSelectUiBlocked\":" << (multiSelectUiBlocked ? "true" : "false")
		<< ",\"backendBlocked\":" << (backendBlocked ? "true" : "false")
		<< ",\"reason\":" << jsonQuote(reason)
		<< ",\"lockRefusalCount\":" << m_lockRefusalCount;
	appendEventJsonLine("lock_refusal", fields.str());
}

bool APTestFixture::executeAction(size_t actionIndex, const ArchipelagoJson::JsonValue& action)
{
	if (action.type != JsonValue::JSON_OBJECT)
	{
		failScenario("Action entry is not a JSON object", "invalid_action");
		return false;
	}

	const std::string type = toLowerCopy(optString(action, "type", ""));
	const std::string recordCashBefore = optString(action, "recordCashBeforeAs", "");
	if (!recordCashBefore.empty())
	{
		Player* local = getLocalPlayer();
		m_namedCashSnapshots[recordCashBefore] = local && local->getMoney() ? local->getMoney()->countMoney() : 0u;
	}

	std::string detail;
	ActionTargetMeta targetMeta;
	bool ok = false;
	if (type == "build")
		ok = executeBuildAction(action, detail, targetMeta);
	else if (type == "upgrade")
		ok = executeUpgradeAction(action, detail);
	else if (type == "command")
		ok = executeCommandAction(action, detail, targetMeta);
	else if (type == "bridge_inject")
		ok = executeBridgeInjectAction(action, detail);
	else if (type == "save_load")
		ok = executeSaveLoadAction(action, detail);
	else if (type == "fast_forward")
		ok = executeFastForwardAction(action, detail);
	else if (type == "assert")
		ok = executeAssertAction(action, detail);
	else if (type == "spawn_unit")
		ok = executeSpawnUnitAction(action, detail);
	else if (type == "trigger_victory")
		ok = executeTriggerVictoryAction(action, detail);
	else if (type == "record_snapshot")
		ok = executeRecordSnapshotAction(action, detail);
	else
	{
		failScenario("Unknown action type '" + type + "'", "invalid_action");
		return false;
	}

	const std::string recordCashAfter = optString(action, "recordCashAs", "");
	if (ok && !recordCashAfter.empty())
	{
		Player* local = getLocalPlayer();
		m_namedCashSnapshots[recordCashAfter] = local && local->getMoney() ? local->getMoney()->countMoney() : 0u;
	}

	++m_actionsExecuted;
	std::ostringstream fields;
	fields << std::fixed << std::setprecision(1)
		<< "\"actionIndex\":" << actionIndex
		<< ",\"actionType\":" << jsonQuote(type)
		<< ",\"ok\":" << (ok ? "true" : "false")
		<< ",\"detail\":" << jsonQuote(detail);
	if (!targetMeta.verb.empty())
		fields << ",\"verb\":" << jsonQuote(targetMeta.verb);
	if (!targetMeta.subject.empty())
		fields << ",\"subject\":" << jsonQuote(targetMeta.subject);
	if (targetMeta.hasTarget)
		fields << ",\"targetX\":" << targetMeta.targetX << ",\"targetY\":" << targetMeta.targetY;
	if (targetMeta.hasOrigin)
		fields << ",\"originX\":" << targetMeta.originX << ",\"originY\":" << targetMeta.originY;
	appendEventJsonLine("action_executed", fields.str());

	if (!ok && !m_finished)
	{
		failScenario("Action #" + std::to_string(actionIndex) + " (" + type + ") failed: " + detail, "action_failed");
	}
	return ok;
}

bool APTestFixture::executeRecordSnapshotAction(const ArchipelagoJson::JsonValue& action, std::string& detail)
{
	const std::string name = optString(action, "name", "default");
	Player* local = getLocalPlayer();
	const UnsignedInt cash = local && local->getMoney() ? local->getMoney()->countMoney() : 0u;
	m_namedCashSnapshots[name] = cash;
	detail = "Recorded cash snapshot '" + name + "' = " + std::to_string(cash);
	return true;
}

bool APTestFixture::executeBuildAction(const ArchipelagoJson::JsonValue& action, std::string& detail, ActionTargetMeta& targetMeta)
{
	const std::string tmplName = optString(action, "template", "");
	if (tmplName.empty() || TheThingFactory == nullptr)
	{
		detail = "missing template name";
		return false;
	}

	const ThingTemplate* tmpl = TheThingFactory->findTemplate(AsciiString(tmplName.c_str()));
	if (tmpl == nullptr)
	{
		detail = "unknown ThingTemplate: " + tmplName;
		return false;
	}

	Player* local = getLocalPlayer();
	if (local == nullptr)
	{
		detail = "local player unavailable";
		return false;
	}

	const bool expectBlocked = optBool(action, "expectBlocked", false);
	const bool checkMultiSelectUI = optBool(action, "checkMultiSelectUI", true);
	const std::string tag = optString(action, "tag", "");

	if (tmpl->isKindOf(KINDOF_STRUCTURE))
	{
		Object* builder = nullptr;
		if (hasKey(action, "producerTag") || hasKey(action, "producerTemplate"))
		{
			JsonValue sel = makeJson(JsonValue::JSON_OBJECT);
			if (hasKey(action, "producerTag"))
				sel.objectValue["tag"] = *action.get("producerTag");
			if (hasKey(action, "producerTemplate"))
				sel.objectValue["template"] = *action.get("producerTemplate");
			builder = findObjectForSelector(sel, "local");
		}
		else if (optBool(action, "requireIdleBuilder", false))
		{
			if (TheGameLogic != nullptr)
			{
				for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
				{
					if (obj->isEffectivelyDead() || obj->getControllingPlayer() != local || !obj->isKindOf(KINDOF_DOZER))
						continue;
					if (isActivelyFerryingWorker(obj))
						continue;
					AIUpdateInterface* ai = obj->getAIUpdateInterface();
					DozerAIInterface* dozerAi = ai ? ai->getDozerAIInterface() : nullptr;
					if (dozerAi == nullptr || dozerAi->getCurrentTask() == DOZER_TASK_INVALID)
					{
						builder = obj;
						break;
					}
				}
			}
			if (builder == nullptr)
			{
				detail = "soft-skipped structure build (no idle builder) for " + tmplName;
				return true;
			}
		}
		else
		{
			builder = findLocalDozer();
		}

		if (builder == nullptr)
		{
			detail = "no local Dozer/constructor available to build " + tmplName;
			return false;
		}

		const CommandButton* btn = findCommandButtonOnObjectForTemplate(builder, tmpl);
		bool uiBlocked = false;
		bool multiUiBlocked = false;
		if (TheControlBar != nullptr && btn != nullptr)
		{
			const CommandAvailability avail = TheControlBar->getCommandAvailability(btn, builder, nullptr);
			uiBlocked = (avail == COMMAND_RESTRICTED || avail == COMMAND_HIDDEN);
			if (checkMultiSelectUI)
			{
				// Multi-select uses getCommandAvailability() directly across each selected builder (CRIT-04).
				const CommandAvailability multiAvail = TheControlBar->getCommandAvailability(btn, builder, nullptr, nullptr, TRUE);
				multiUiBlocked = (multiAvail == COMMAND_RESTRICTED || multiAvail == COMMAND_HIDDEN);
			}
		}

		const CanMakeType canMake = TheBuildAssistant->canMakeUnit(builder, tmpl);
		Coord3D buildPos;
		if (hasKey(action, "pos"))
		{
			if (!resolvePosition(action.get("pos"), buildPos, false))
			{
				detail = "failed to resolve structure build 'pos' for " + tmplName;
				return false;
			}
		}
		else if (!resolvePosition(nullptr, buildPos, true))
		{
			const Coord3D* builderPos = builder->getPosition();
			buildPos = builderPos ? *builderPos : Coord3D{ 300.0f, 300.0f, 0.0f };
		}

		const bool hasPlacementExpectation = hasKey(action, "expectPlacementBlocked") || hasKey(action, "expectPlacementCode");
		if (optBool(action, "autoFindLocation", !hasPlacementExpectation))
		{
			Coord3D legalPos = buildPos;
			if (findLegalBuildPositionNear(builder, tmpl, buildPos, legalPos))
				buildPos = legalPos;
		}

		const bool apBlocked = TheArchipelagoState != nullptr
			&& (TheArchipelagoState->isTemplateBuildBlockedForPlayer(local, tmpl)
				|| TheArchipelagoState->isIndividualUnitPurchaseBlocked(local, tmpl));

		if (canMake != CANMAKE_OK || apBlocked)
		{
			if (!apBlocked && !expectBlocked && optBool(action, "softFailOnPlacement", false))
			{
				detail = "soft-skipped structure build (canMake=" + std::to_string(static_cast<int>(canMake)) + ") for " + tmplName;
				return true;
			}
			// Also verify buildObjectNow itself refuses!
			Object* attempted = TheBuildAssistant->buildObjectNow(builder, tmpl, &buildPos, 0.0f, local);
			const bool backendBlocked = (attempted == nullptr);
			if (attempted != nullptr && TheGameLogic != nullptr)
				TheGameLogic->destroyObject(attempted);

			emitLockRefusal("build_structure", tmplName, uiBlocked, multiUiBlocked, backendBlocked,
				apBlocked ? "archipelago_locked" : "canMake_refused");

			if (expectBlocked)
			{
				if (!backendBlocked || (btn != nullptr && (!uiBlocked || (checkMultiSelectUI && !multiUiBlocked))))
				{
					detail = "structure " + tmplName + " lock inconsistency (uiBlocked="
						+ std::to_string(uiBlocked) + ", multiUiBlocked=" + std::to_string(multiUiBlocked)
						+ ", backendBlocked=" + std::to_string(backendBlocked) + ")";
					return false;
				}
				detail = "blocked structure " + tmplName + " refused across UI, multi-select UI, and BuildAssistant";
				return true;
			}

			detail = "structure " + tmplName + " unexpectedly blocked (canMake=" + std::to_string(static_cast<int>(canMake)) + ")";
			return false;
		}

		if (expectBlocked)
		{
			detail = "expected structure " + tmplName + " to be blocked, but canMakeUnit returned CANMAKE_OK";
			return false;
		}

		if (hasKey(action, "expectPlacementBlocked") || hasKey(action, "expectPlacementCode"))
		{
			UnsignedInt checkOpts = BuildAssistant::TERRAIN_RESTRICTIONS
				| BuildAssistant::NO_OBJECT_OVERLAP
				| BuildAssistant::SHROUD_REVEALED;
			if (!optBool(action, "skipClearPath", false))
				checkOpts |= BuildAssistant::CLEAR_PATH;
			const LegalBuildCode lbc = TheBuildAssistant->isLocationLegalToBuild(&buildPos, tmpl, 0.0f, checkOpts, builder, local);
			const std::string wantCode = toLowerCopy(optString(action, "expectPlacementCode", ""));
			const bool wantBlocked = optBool(action, "expectPlacementBlocked", !wantCode.empty() && wantCode != "ok");
			bool codeMatches = true;
			if (wantCode == "ok")
				codeMatches = (lbc == LBC_OK);
			else if (wantCode == "shroud")
				codeMatches = (lbc == LBC_SHROUD);
			else if (wantCode == "generic_failure")
				codeMatches = (lbc == LBC_GENERIC_FAILURE);
			else if (wantBlocked)
				codeMatches = (lbc != LBC_OK);
			else
				codeMatches = (lbc == LBC_OK);

			if (!codeMatches)
			{
				detail = "placement check mismatch for " + tmplName + " (got LegalBuildCode=" + std::to_string(static_cast<int>(lbc))
					+ ", wantBlocked=" + std::to_string(wantBlocked ? 1 : 0) + ", wantCode=" + wantCode + ")";
				return false;
			}
			if (wantBlocked || optBool(action, "dryRun", false))
			{
				if (wantBlocked && wantCode != "shroud")
				{
					Object* attempted = TheBuildAssistant->buildObjectNow(builder, tmpl, &buildPos, 0.0f, local);
					if (attempted != nullptr)
					{
						if (TheGameLogic != nullptr)
							TheGameLogic->destroyObject(attempted);
						detail = "placement was expected blocked (lbc=" + std::to_string(static_cast<int>(lbc))
							+ ") but buildObjectNow unexpectedly created " + tmplName;
						return false;
					}
				}
				detail = "placement check passed for " + tmplName + " (LegalBuildCode=" + std::to_string(static_cast<int>(lbc)) + ")";
				return true;
			}
		}

		Object* created = nullptr;
		if (optBool(action, "instantComplete", false))
		{
			UnsignedInt checkOpts = BuildAssistant::TERRAIN_RESTRICTIONS
				| BuildAssistant::NO_OBJECT_OVERLAP
				| BuildAssistant::SHROUD_REVEALED;
			if (!optBool(action, "skipClearPath", false))
				checkOpts |= BuildAssistant::CLEAR_PATH;
			const LegalBuildCode lbc = TheBuildAssistant->isLocationLegalToBuild(&buildPos, tmpl, 0.0f, checkOpts, builder, local);
			if (lbc != LBC_OK)
			{
				detail = "illegal structure build location for " + tmplName + " (LegalBuildCode=" + std::to_string(static_cast<int>(lbc)) + ")";
				return false;
			}
			const Int cost = tmpl->calcPurchaseCostToBuild(local);
			if (cost > 0 && local->getMoney()->countMoney() < static_cast<UnsignedInt>(cost))
			{
				detail = "insufficient funds to build " + tmplName;
				return false;
			}
			// Passing nullptr constructor after verifying builder->canMakeUnit() == CANMAKE_OK and
			// isLocationLegalToBuild() == LBC_OK completes structure creation immediately via real BuildAssistant::buildObjectNow.
			created = TheBuildAssistant->buildObjectNow(nullptr, tmpl, &buildPos, 0.0f, local);
			if (created != nullptr)
			{
				if (cost > 0)
					local->getMoney()->withdraw(static_cast<UnsignedInt>(cost));
				created->clearStatus(MAKE_OBJECT_STATUS_MASK(OBJECT_STATUS_UNDER_CONSTRUCTION));
				created->clearStatus(MAKE_OBJECT_STATUS_MASK(OBJECT_STATUS_RECONSTRUCTING));
				created->setConstructionPercent(CONSTRUCTION_COMPLETE);
			}
		}
		else
		{
			created = TheBuildAssistant->buildObjectNow(builder, tmpl, &buildPos, 0.0f, local);
		}

		if (created == nullptr)
		{
			if (optBool(action, "softFailOnPlacement", false))
			{
				detail = "soft-skipped structure placement (location blocked) for " + tmplName;
				return true;
			}
			detail = "BuildAssistant::buildObjectNow returned nullptr for unlocked structure " + tmplName;
			return false;
		}

		if (!tag.empty())
			m_taggedObjects[tag] = created->getID();

		targetMeta.verb = "build_structure";
		targetMeta.subject = tmplName;
		if (created->getPosition() != nullptr)
		{
			targetMeta.hasTarget = true;
			targetMeta.targetX = created->getPosition()->x;
			targetMeta.targetY = created->getPosition()->y;
		}
		else
		{
			targetMeta.hasTarget = true;
			targetMeta.targetX = buildPos.x;
			targetMeta.targetY = buildPos.y;
		}
		if (builder != nullptr && builder->getPosition() != nullptr)
		{
			targetMeta.hasOrigin = true;
			targetMeta.originX = builder->getPosition()->x;
			targetMeta.originY = builder->getPosition()->y;
		}

		detail = "built structure " + tmplName + " (id=" + std::to_string(static_cast<int>(created->getID())) + ")";
		return true;
	}
	else
	{
		// Mobile unit production via real ProductionUpdateInterface + ControlBar.
		const CommandButton* btn = nullptr;
		Object* producer = nullptr;
		if (hasKey(action, "producerTag") || hasKey(action, "producerTemplate"))
		{
			JsonValue sel = makeJson(JsonValue::JSON_OBJECT);
			if (hasKey(action, "producerTag"))
				sel.objectValue["tag"] = *action.get("producerTag");
			if (hasKey(action, "producerTemplate"))
				sel.objectValue["template"] = *action.get("producerTemplate");
			producer = findObjectForSelector(sel, "local");
			if (producer != nullptr)
				btn = findCommandButtonOnObjectForTemplate(producer, tmpl);
		}
		else
		{
			producer = findLocalProducerForTemplate(tmpl, &btn);
		}

		if (producer == nullptr)
		{
			if (!expectBlocked && optBool(action, "softFailOnQueue", false))
			{
				detail = "soft-skipped unit queue (no local producer) for " + tmplName;
				return true;
			}
			detail = "no local production building found for unit " + tmplName;
			return false;
		}

		ProductionUpdateInterface* pu = producer->getProductionUpdateInterface();
		if (pu == nullptr)
		{
			detail = "selected producer lacks ProductionUpdateInterface for " + tmplName;
			return false;
		}

		bool uiBlocked = false;
		bool multiUiBlocked = false;
		if (TheControlBar != nullptr && btn != nullptr)
		{
			const CommandAvailability avail = TheControlBar->getCommandAvailability(btn, producer, nullptr);
			uiBlocked = (avail == COMMAND_RESTRICTED || avail == COMMAND_HIDDEN);
			if (checkMultiSelectUI)
			{
				const CommandAvailability multiAvail = TheControlBar->getCommandAvailability(btn, producer, nullptr, nullptr, TRUE);
				multiUiBlocked = (multiAvail == COMMAND_RESTRICTED || multiAvail == COMMAND_HIDDEN);
			}
		}

		const CanMakeType canQueue = pu->canQueueCreateUnit(tmpl);
		const ProductionID prodId = pu->requestUniqueUnitID();
		const Bool queued = pu->queueCreateUnit(tmpl, prodId);

		if (canQueue != CANMAKE_OK || !queued)
		{
			if (queued)
				pu->cancelUnitCreate(prodId);

			if (!expectBlocked && optBool(action, "softFailOnQueue", false))
			{
				detail = "soft-skipped unit queue for " + tmplName;
				return true;
			}

			const bool backendBlocked = !queued;
			emitLockRefusal("build_unit", tmplName, uiBlocked, multiUiBlocked, backendBlocked, "production_update_refused");

			if (expectBlocked)
			{
				if (!backendBlocked || (btn != nullptr && (!uiBlocked || (checkMultiSelectUI && !multiUiBlocked))))
				{
					detail = "unit " + tmplName + " lock inconsistency (uiBlocked="
						+ std::to_string(uiBlocked) + ", multiUiBlocked=" + std::to_string(multiUiBlocked)
						+ ", backendBlocked=" + std::to_string(backendBlocked) + ")";
					return false;
				}
				detail = "blocked unit " + tmplName + " refused across ControlBar, multi-select UI, and ProductionUpdate";
				return true;
			}

			detail = "unit " + tmplName + " unexpectedly refused by ProductionUpdate";
			return false;
		}

		if (expectBlocked)
		{
			pu->cancelUnitCreate(prodId);
			detail = "expected unit " + tmplName + " to be blocked, but ProductionUpdate queued it";
			return false;
		}

		if (!tag.empty())
		{
			PendingProductionTag pending;
			pending.producerId = producer->getID();
			pending.templateName = tmpl->getName();
			pending.tag = tag;
			for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
			{
				if (!obj->isEffectivelyDead() && obj->getControllingPlayer() == local
					&& obj->getTemplate() && obj->getTemplate()->isEquivalentTo(tmpl))
				{
					pending.preExistingIds.insert(obj->getID());
				}
			}
			m_pendingProductionTags.push_back(pending);
		}

		targetMeta.verb = "build_unit";
		targetMeta.subject = tmplName;
		if (producer != nullptr && producer->getPosition() != nullptr)
		{
			targetMeta.hasTarget = true;
			targetMeta.targetX = producer->getPosition()->x;
			targetMeta.targetY = producer->getPosition()->y;
		}

		detail = "queued unit " + tmplName + " at producer id=" + std::to_string(static_cast<int>(producer->getID()));
		return true;
	}
}

bool APTestFixture::executeUpgradeAction(const ArchipelagoJson::JsonValue& action, std::string& detail)
{
	Player* local = getLocalPlayer();
	if (local == nullptr)
	{
		detail = "local player unavailable";
		return false;
	}

	const bool expectBlocked = optBool(action, "expectBlocked", false);
	const bool checkMultiSelectUI = optBool(action, "checkMultiSelectUI", true);
	const bool softFailIfUnavailable = optBool(action, "softFailIfUnavailable", false);

	const std::string scienceName = optString(action, "science", "");
	if (!scienceName.empty())
	{
		if (TheScienceStore == nullptr)
		{
			detail = "ScienceStore unavailable";
			return false;
		}
		const ScienceType science = TheScienceStore->getScienceFromInternalName(AsciiString(scienceName.c_str()));
		if (science == SCIENCE_INVALID)
		{
			if (!expectBlocked && softFailIfUnavailable)
			{
				detail = "science " + scienceName + " soft-skipped (unknown ScienceType)";
				return true;
			}
			detail = "unknown ScienceType: " + scienceName;
			return false;
		}

		const bool apManaged = (TheArchipelagoState != nullptr)
			&& (!TheArchipelagoState->mayPurchaseScience(local, static_cast<Int>(science))
				|| !TheArchipelagoState->isScienceAvailableForPlayer(local, static_cast<Int>(science)));
		const Int sciCost = TheScienceStore->getSciencePurchaseCost(science);
		const bool uiEnabled = !apManaged
			&& !local->isScienceDisabled(science)
			&& !local->isScienceHidden(science)
			&& !local->hasScience(science)
			&& TheScienceStore->playerHasPrereqsForScience(local, science)
			&& (sciCost > 0)
			&& (sciCost <= local->getSciencePurchasePoints());
		const bool uiBlocked = !uiEnabled;
		const Bool purchased = local->attemptToPurchaseScience(science);
		if (!purchased)
		{
			if (!expectBlocked && softFailIfUnavailable)
			{
				detail = "science " + scienceName + " soft-skipped (unavailable/rank-locked)";
				return true;
			}
			emitLockRefusal("purchase_science", scienceName, uiBlocked, uiBlocked, true,
				apManaged ? "archipelago_science_locked" : "science_purchase_refused");
			if (expectBlocked)
			{
				if (!uiBlocked)
				{
					detail = "science " + scienceName + " lock inconsistency (uiBlocked=0, backendBlocked=1)";
					return false;
				}
				detail = "blocked science " + scienceName + " refused cleanly across UI and Player::attemptToPurchaseScience";
				return true;
			}
			detail = "science " + scienceName + " unexpectedly refused";
			return false;
		}

		if (expectBlocked)
		{
			detail = "expected science " + scienceName + " to be blocked, but purchase succeeded";
			return false;
		}
		detail = "purchased science " + scienceName;
		return true;
	}

	const std::string upgradeName = optString(action, "upgrade", "");
	if (upgradeName.empty() || TheUpgradeCenter == nullptr)
	{
		detail = "missing upgrade or science name";
		return false;
	}

	const UpgradeTemplate* upgrade = TheUpgradeCenter->findUpgrade(AsciiString(upgradeName.c_str()));
	if (upgrade == nullptr)
	{
		detail = "unknown UpgradeTemplate: " + upgradeName;
		return false;
	}

	const CommandButton* btn = nullptr;
	Object* producer = nullptr;
	if (hasKey(action, "producerTag") || hasKey(action, "producerTemplate"))
	{
		JsonValue sel = makeJson(JsonValue::JSON_OBJECT);
		if (hasKey(action, "producerTag"))
			sel.objectValue["tag"] = *action.get("producerTag");
		if (hasKey(action, "producerTemplate"))
			sel.objectValue["template"] = *action.get("producerTemplate");
		producer = findObjectForSelector(sel, "local");
		if (producer != nullptr)
			btn = findCommandButtonOnObjectForUpgrade(producer, upgrade);
	}
	else
	{
		producer = findLocalProducerForUpgrade(upgrade, &btn);
	}

	if (producer == nullptr)
	{
		detail = "no local producer found with upgrade " + upgradeName;
		return false;
	}

	ProductionUpdateInterface* pu = producer->getProductionUpdateInterface();
	if (pu == nullptr)
	{
		detail = "producer lacks ProductionUpdateInterface for upgrade " + upgradeName;
		return false;
	}

	bool uiBlocked = false;
	bool multiUiBlocked = false;
	if (TheControlBar != nullptr && btn != nullptr)
	{
		const CommandAvailability avail = TheControlBar->getCommandAvailability(btn, producer, nullptr);
		uiBlocked = (avail == COMMAND_RESTRICTED || avail == COMMAND_HIDDEN);
		if (checkMultiSelectUI)
		{
			const CommandAvailability multiAvail = TheControlBar->getCommandAvailability(btn, producer, nullptr, nullptr, TRUE);
			multiUiBlocked = (multiAvail == COMMAND_RESTRICTED || multiAvail == COMMAND_HIDDEN);
		}
	}

	const CanMakeType canQueue = pu->canQueueUpgrade(upgrade);
	const Bool queued = pu->queueUpgrade(upgrade);

	if (canQueue != CANMAKE_OK || !queued)
	{
		if (queued)
			pu->cancelUpgrade(upgrade);

		const bool backendBlocked = !queued;
		emitLockRefusal("queue_upgrade", upgradeName, uiBlocked, multiUiBlocked, backendBlocked, "upgrade_refused");

		if (expectBlocked)
		{
			if (!backendBlocked || (btn != nullptr && (!uiBlocked || (checkMultiSelectUI && !multiUiBlocked))))
			{
				detail = "upgrade " + upgradeName + " lock inconsistency (uiBlocked="
					+ std::to_string(uiBlocked) + ", multiUiBlocked=" + std::to_string(multiUiBlocked)
					+ ", backendBlocked=" + std::to_string(backendBlocked) + ")";
				return false;
			}
			detail = "blocked upgrade " + upgradeName + " refused across ControlBar, multi-select UI, and ProductionUpdate";
			return true;
		}

		detail = "upgrade " + upgradeName + " unexpectedly refused";
		return false;
	}

	if (expectBlocked)
	{
		pu->cancelUpgrade(upgrade);
		detail = "expected upgrade " + upgradeName + " to be blocked, but ProductionUpdate queued it";
		return false;
	}

	detail = "queued upgrade " + upgradeName + " on producer id=" + std::to_string(static_cast<int>(producer->getID()));
	return true;
}

bool APTestFixture::executeCommandAction(const ArchipelagoJson::JsonValue& action, std::string& detail, ActionTargetMeta& targetMeta)
{
	const std::string verb = toLowerCopy(optString(action, "verb", optString(action, "command", "")));
	if (verb.empty())
	{
		detail = "missing command verb";
		return false;
	}

	const std::string ownerStr = optString(action, "owner", "local");
	const bool hasExplicitActorSelector = hasKey(action, "tag") || hasKey(action, "objectId") || hasKey(action, "template")
		|| hasKey(action, "actorCheckId")
		|| hasKey(action, "near") || optBool(action, "combatOnly", false) || hasKey(action, "kindOf")
		|| optBool(action, "canCaptureOnly", false);
	const bool hasExplicitTargetSelector =
		hasKey(action, "targetTag")
		|| hasKey(action, "targetObjectId")
		|| hasKey(action, "targetCheckId")
		|| hasKey(action, "targetCheckChild")
		|| hasKey(action, "targetClusterTier")
		|| hasKey(action, "targetTemplate")
		|| optBool(action, "targetNearestGarrisonable", false)
		|| optBool(action, "targetNearestTechBuilding", false)
		|| optBool(action, "targetMostDamagedStructure", false);

	auto resolveTargetObject = [&]() -> Object* {
		if (hasKey(action, "targetTag"))
		{
			Object* o = findTaggedObject(optString(action, "targetTag", ""));
			return (o != nullptr && !o->isEffectivelyDead()) ? o : nullptr;
		}
		if (hasKey(action, "targetObjectId"))
		{
			Object* o = TheGameLogic->findObjectByID(static_cast<ObjectID>(optInt(action, "targetObjectId", 0)));
			return (o != nullptr && !o->isEffectivelyDead()) ? o : nullptr;
		}
		if (hasKey(action, "targetCheckId"))
		{
			const std::string cid = optString(action, "targetCheckId", "");
			for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
			{
				if (!obj->isEffectivelyDead() && obj->getArchipelagoCheckId().compareNoCase(cid.c_str()) == 0)
					return obj;
			}
		}
		if (hasKey(action, "targetCheckChild"))
		{
			const std::string cid = optString(action, "targetCheckChild", "");
			for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
			{
				if (obj->isEffectivelyDead() || obj->isKindOf(KINDOF_PROJECTILE))
					continue;
				const bool isCombatChild = obj->isKindOf(KINDOF_INFANTRY)
					|| obj->isKindOf(KINDOF_VEHICLE)
					|| obj->isKindOf(KINDOF_AIRCRAFT)
					|| obj->isKindOf(KINDOF_MOB_NEXUS)
					|| obj->isKindOf(KINDOF_DRONE);
				if (!isCombatChild)
					continue;
				if (obj->getAPCampRoot().compareNoCase(cid.c_str()) == 0
					&& obj->getArchipelagoCheckId().compareNoCase(cid.c_str()) != 0)
					return obj;
			}
		}
		if (hasKey(action, "targetClusterTier") && TheUnlockableCheckSpawner != nullptr)
		{
			const std::string wantTier = toLowerCopy(optString(action, "targetClusterTier", ""));
			for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
			{
				if (obj->isEffectivelyDead() || obj->getArchipelagoCheckId().isEmpty())
					continue;
				if (!TheUnlockableCheckSpawner->isSpawnedUnit(obj))
					continue;
				std::string tier = toLowerCopy(TheUnlockableCheckSpawner->getCampTier(obj).str());
				if (tier.empty())
					tier = "medium";
				if (tier == wantTier)
					return obj;
			}
		}
		if (hasKey(action, "targetTemplate"))
		{
			JsonValue sel = makeJson(JsonValue::JSON_OBJECT);
			sel.objectValue["template"] = *action.get("targetTemplate");
			const std::string targetOwner = optString(action, "targetOwner", verb == "enter" ? "local" : "enemy");
			return findObjectForSelector(sel, targetOwner.c_str());
		}
		Player* local = getLocalPlayer();
		Player* neutral = ThePlayerList ? ThePlayerList->getNeutralPlayer() : nullptr;
		Coord3D refPos;
		refPos.zero();
		bool haveRef = hasKey(action, "near") && resolvePosition(action.get("near"), refPos, false);
		if (!haveRef)
			haveRef = resolvePosition(nullptr, refPos, true);

		if (optBool(action, "targetNearestGarrisonable", false) && TheGameLogic != nullptr)
		{
			const std::string wantOwner = toLowerCopy(optString(action, "targetOwner", "any"));
			Object* best = nullptr;
			Real bestDistSq = 1.0e30f;
			for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
			{
				if (obj->isEffectivelyDead() || !obj->isKindOf(KINDOF_STRUCTURE))
					continue;
				if (obj->testStatus(OBJECT_STATUS_UNDER_CONSTRUCTION) || obj->testStatus(OBJECT_STATUS_SOLD))
					continue;
				Player* ctrl = obj->getControllingPlayer();
				if (wantOwner == "local" && ctrl != local)
					continue;
				if (wantOwner == "neutral" && ctrl != neutral)
					continue;
				if (wantOwner == "any" && ctrl != local && ctrl != neutral)
					continue;
				ContainModuleInterface* contain = obj->getContain();
				if (contain == nullptr || contain->getContainMax() <= 0)
					continue;
				if (static_cast<Int>(contain->getContainCount()) >= contain->getContainMax())
					continue;
				if (ctrl == neutral)
				{
					if (!contain->isGarrisonable())
						continue;
					const Player* apparent = contain->getApparentControllingPlayer(local);
					if (apparent != nullptr && apparent != neutral && apparent != local)
						continue;
				}
				else if (!contain->isGarrisonable() && !contain->isTunnelContain() && !contain->isPassengerAllowedToFire())
				{
					continue;
				}
				const Coord3D* p = obj->getPosition();
				if (p == nullptr)
					continue;
				const Real dSq = haveRef ? ((p->x - refPos.x) * (p->x - refPos.x) + (p->y - refPos.y) * (p->y - refPos.y)) : 0.0f;
				if (dSq < bestDistSq)
				{
					bestDistSq = dSq;
					best = obj;
				}
			}
			return best;
		}
		if (optBool(action, "targetNearestTechBuilding", false) && TheGameLogic != nullptr)
		{
			Object* best = nullptr;
			Real bestDistSq = 1.0e30f;
			for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
			{
				if (obj->isEffectivelyDead() || !obj->isKindOf(KINDOF_TECH_BUILDING) || obj->isKindOf(KINDOF_IMMUNE_TO_CAPTURE))
					continue;
				if (obj->testStatus(OBJECT_STATUS_UNDER_CONSTRUCTION) || obj->testStatus(OBJECT_STATUS_SOLD))
					continue;
				if (obj->getControllingPlayer() == local)
					continue;
				const Coord3D* p = obj->getPosition();
				if (p == nullptr)
					continue;
				const Real dSq = haveRef ? ((p->x - refPos.x) * (p->x - refPos.x) + (p->y - refPos.y) * (p->y - refPos.y)) : 0.0f;
				if (dSq < bestDistSq)
				{
					bestDistSq = dSq;
					best = obj;
				}
			}
			return best;
		}
		if (optBool(action, "targetMostDamagedStructure", false) && TheGameLogic != nullptr && local != nullptr)
		{
			Object* best = nullptr;
			Real bestPct = 98.0f;
			for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
			{
				if (obj->isEffectivelyDead() || obj->getControllingPlayer() != local || !obj->isKindOf(KINDOF_STRUCTURE))
					continue;
				if (obj->testStatus(OBJECT_STATUS_UNDER_CONSTRUCTION) || obj->testStatus(OBJECT_STATUS_SOLD))
					continue;
				BodyModuleInterface* body = obj->getBodyModule();
				if (body == nullptr || body->getMaxHealth() <= 0.0f)
					continue;
				const Real pct = (body->getHealth() / body->getMaxHealth()) * 100.0f;
				if (pct < bestPct)
				{
					bestPct = pct;
					best = obj;
				}
			}
			return best;
		}
		return nullptr;
	};

	const std::string buttonArg = optString(action, "commandButton", "");
	const bool isCombatDropRequest = (verb == "combat_drop")
		|| (verb == "special_power" && AsciiString(buttonArg.c_str()).compareNoCase("Command_CombatDrop") == 0);
	if (isCombatDropRequest)
	{
		const bool expectBlocked = optBool(action, "expectBlocked", false);
		const bool checkMultiSelectUI = optBool(action, "checkMultiSelectUI", true);
		const std::string buttonName = !buttonArg.empty() ? buttonArg : "Command_CombatDrop";

		Object* actor = nullptr;
		if (hasExplicitActorSelector)
		{
			std::vector<Object*> selected;
			if (!findObjectsForSelectorStrict(action, ownerStr.c_str(), selected, detail))
				return false;
			actor = selected[0];
		}
		else if (Player* local = getLocalPlayer())
		{
			for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
			{
				if (obj->isEffectivelyDead() || obj->getControllingPlayer() != local)
					continue;
				if (findCommandButtonOnObjectByName(obj, AsciiString(buttonName.c_str())) != nullptr)
				{
					actor = obj;
					break;
				}
			}
		}

		if (actor == nullptr)
		{
			detail = "no alive actor matched selector for 'combat_drop'";
			return false;
		}

		const CommandButton* btn = findCommandButtonOnObjectByName(actor, AsciiString(buttonName.c_str()));
		if (btn == nullptr && TheControlBar != nullptr)
			btn = TheControlBar->findCommandButton(AsciiString(buttonName.c_str()));

		bool uiBlocked = false;
		bool multiUiBlocked = false;
		if (TheControlBar != nullptr && btn != nullptr)
		{
			const CommandAvailability avail = TheControlBar->getCommandAvailability(btn, actor, nullptr);
			uiBlocked = (avail == COMMAND_RESTRICTED || avail == COMMAND_HIDDEN);
			if (checkMultiSelectUI)
			{
				const CommandAvailability multiAvail = TheControlBar->getCommandAvailability(btn, actor, nullptr, nullptr, TRUE);
				multiUiBlocked = (multiAvail == COMMAND_RESTRICTED || multiAvail == COMMAND_HIDDEN);
			}
		}

		Object* targetObj = hasExplicitTargetSelector ? resolveTargetObject() : nullptr;
		if (hasExplicitTargetSelector && targetObj == nullptr)
		{
			detail = "target selector did not match any alive object for 'combat_drop'";
			return false;
		}
		Coord3D targetPos;
		targetPos.zero();
		if (targetObj != nullptr && targetObj->getPosition() != nullptr)
		{
			targetPos = *targetObj->getPosition();
		}
		else if (!hasKey(action, "pos") || !resolvePosition(action.get("pos"), targetPos, false))
		{
			detail = "missing valid destination pos/target for 'combat_drop'";
			return false;
		}

		AIUpdateInterface* ai = actor->getAIUpdateInterface();
		if (ai == nullptr)
		{
			detail = "selected actor lacks AIUpdateInterface for 'combat_drop'";
			return false;
		}

		const bool apLocked = (TheArchipelagoState != nullptr && !TheArchipelagoState->isUnitUnlocked("Command_CombatDrop"));
		if (expectBlocked || uiBlocked || apLocked)
		{
			ai->aiIdle(CMD_FROM_AI);
			ai->aiCombatDrop(targetObj, targetPos, CMD_FROM_PLAYER);
			const bool backendBlocked = (ai->isIdle() == TRUE);
			if (!backendBlocked)
				ai->aiIdle(CMD_FROM_AI);

			if (uiBlocked || apLocked || backendBlocked)
			{
				emitLockRefusal("combat_drop", buttonName, uiBlocked, multiUiBlocked, backendBlocked, "combat_drop_locked");
				if (expectBlocked)
				{
					if (!backendBlocked || (btn != nullptr && (!uiBlocked || (checkMultiSelectUI && !multiUiBlocked))))
					{
						detail = "combat_drop lock inconsistency (uiBlocked="
							+ std::to_string(uiBlocked) + ", multiUiBlocked=" + std::to_string(multiUiBlocked)
							+ ", backendBlocked=" + std::to_string(backendBlocked) + ")";
						return false;
					}
					detail = "blocked combat_drop refused cleanly across ControlBar and ChinookAIUpdate";
					return true;
				}
				detail = "combat_drop unexpectedly blocked";
				return false;
			}

			detail = "expected combat_drop to be blocked, but ControlBar and ChinookAIUpdate allowed it";
			return false;
		}

		ai->aiIdle(CMD_FROM_AI);
		ai->aiCombatDrop(targetObj, targetPos, CMD_FROM_PLAYER);
		if (ai->isIdle())
		{
			detail = "combat_drop command was not accepted by ChinookAIUpdate";
			return false;
		}

		detail = "executed combat_drop via " + buttonName;
		targetMeta.verb = "combat_drop";
		targetMeta.subject = buttonName;
		targetMeta.hasTarget = true;
		targetMeta.targetX = targetPos.x;
		targetMeta.targetY = targetPos.y;
		if (actor->getPosition() != nullptr)
		{
			targetMeta.hasOrigin = true;
			targetMeta.originX = actor->getPosition()->x;
			targetMeta.originY = actor->getPosition()->y;
		}
		return true;
	}

	if (verb == "special_power")
	{
		const bool expectBlocked = optBool(action, "expectBlocked", false);
		const std::string buttonName = optString(action, "commandButton", "");
		const std::string spName = optString(action, "specialPower", "");
		Player* local = getLocalPlayer();

		Object* actor = nullptr;
		if (hasExplicitActorSelector)
		{
			std::vector<Object*> selected;
			if (!findObjectsForSelectorStrict(action, ownerStr.c_str(), selected, detail))
				return false;
			actor = selected[0];
		}

		const CommandButton* btn = nullptr;
		if (!buttonName.empty())
		{
			if (actor != nullptr)
				btn = findCommandButtonOnObjectByName(actor, AsciiString(buttonName.c_str()));
			if (btn == nullptr && TheControlBar != nullptr)
				btn = TheControlBar->findCommandButton(AsciiString(buttonName.c_str()));
		}

		const SpecialPowerTemplate* spTemplate = nullptr;
		if (!spName.empty() && TheSpecialPowerStore != nullptr)
			spTemplate = TheSpecialPowerStore->findSpecialPowerTemplate(AsciiString(spName.c_str()));
		else if (btn != nullptr)
			spTemplate = btn->getSpecialPowerTemplate();

		if (actor == nullptr && spTemplate != nullptr && local != nullptr)
		{
			// Shortcut / General's Powers resolve their owning ready source object via Player,
			// matching ControlBar::processCommandUI (GUI_COMMAND_SPECIAL_POWER_FROM_SHORTCUT).
			actor = local->findMostReadyShortcutSpecialPowerOfType(spTemplate->getSpecialPowerType());
			if (actor == nullptr && TheGameLogic != nullptr)
			{
				Object* fallbackOwner = nullptr;
				for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
				{
					if (obj->isEffectivelyDead() || obj->getControllingPlayer() != local)
						continue;
					if (obj->testStatus(OBJECT_STATUS_UNDER_CONSTRUCTION))
						continue;
					if (obj->getSpecialPowerModule(spTemplate) != nullptr)
					{
						if (TheSpecialPowerStore != nullptr && TheSpecialPowerStore->canUseSpecialPower(obj, spTemplate))
						{
							actor = obj;
							break;
						}
						if (fallbackOwner == nullptr)
							fallbackOwner = obj;
					}
				}
				if (actor == nullptr)
					actor = fallbackOwner;
			}
		}

		if (actor != nullptr && btn == nullptr && !buttonName.empty())
		{
			btn = findCommandButtonOnObjectByName(actor, AsciiString(buttonName.c_str()));
		}

		const bool checkMultiSelectUI = optBool(action, "checkMultiSelectUI", true);
		bool uiBlocked = false;
		bool multiUiBlocked = false;
		const bool isShortcutBtn = (btn != nullptr)
			&& (btn->getCommandType() == GUI_COMMAND_SPECIAL_POWER_FROM_SHORTCUT
				|| btn->getCommandType() == GUI_COMMAND_SPECIAL_POWER_CONSTRUCT_FROM_SHORTCUT);
		if (TheControlBar != nullptr && btn != nullptr && (actor != nullptr || isShortcutBtn))
		{
			const CommandAvailability avail = TheControlBar->getCommandAvailability(btn, actor, nullptr);
			uiBlocked = (avail == COMMAND_RESTRICTED || avail == COMMAND_HIDDEN);
			if (checkMultiSelectUI)
			{
				const CommandAvailability multiAvail = TheControlBar->getCommandAvailability(btn, actor, nullptr, nullptr, TRUE);
				multiUiBlocked = (multiAvail == COMMAND_RESTRICTED || multiAvail == COMMAND_HIDDEN);
			}
		}

		bool apLocked = false;
		if (TheArchipelagoState != nullptr && !buttonName.empty())
		{
			if (AsciiString(buttonName.c_str()).compareNoCase("Command_CombatDrop") == 0
				&& !TheArchipelagoState->isUnitUnlocked("Command_CombatDrop"))
			{
				apLocked = true;
			}
			else if (TheUnlockRegistry != nullptr
				&& TheUnlockRegistry->findGroupForTemplate(AsciiString(buttonName.c_str())) != nullptr
				&& !TheArchipelagoState->isUnitUnlocked(AsciiString(buttonName.c_str())))
			{
				apLocked = true;
			}
		}

		if (spTemplate != nullptr && spTemplate->getRequiredScience() != SCIENCE_INVALID)
		{
			Player* controller = actor ? actor->getControllingPlayer() : local;
			if (controller && !controller->hasScience(spTemplate->getRequiredScience()))
				apLocked = true;
		}

		const bool backendCanUse = (spTemplate != nullptr && actor != nullptr && TheSpecialPowerStore != nullptr)
			&& TheSpecialPowerStore->canUseSpecialPower(actor, spTemplate);
		const bool backendBlocked = apLocked || (spTemplate != nullptr && !backendCanUse);

		if (uiBlocked || apLocked || (expectBlocked && backendBlocked))
		{
			emitLockRefusal("special_power", !buttonName.empty() ? buttonName : spName, uiBlocked, multiUiBlocked, backendBlocked, "special_power_locked");
			if (expectBlocked)
			{
				if (!backendBlocked || (btn != nullptr && (actor != nullptr || isShortcutBtn) && (!uiBlocked || (checkMultiSelectUI && !multiUiBlocked))))
				{
					detail = "special_power lock inconsistency (uiBlocked="
						+ std::to_string(uiBlocked) + ", multiUiBlocked=" + std::to_string(multiUiBlocked)
						+ ", backendBlocked=" + std::to_string(backendBlocked) + ")";
					return false;
				}
				detail = "blocked special_power refused cleanly across ControlBar and SpecialPowerStore";
				return true;
			}
			detail = "special_power unexpectedly blocked";
			return false;
		}

		if (expectBlocked)
		{
			detail = "expected special_power to be blocked, but it was available";
			return false;
		}

		const bool softFailIfUnavailable = optBool(action, "softFailIfUnavailable", false);

		if (spTemplate == nullptr)
		{
			detail = "SpecialPowerTemplate not found";
			return false;
		}

		if (actor == nullptr)
		{
			if (softFailIfUnavailable)
			{
				detail = "skipped special_power (unavailable/owner dead): " + std::string(spTemplate->getName().str());
				return true;
			}
			detail = "no alive local object owns SpecialPowerModule for " + std::string(spTemplate->getName().str());
			return false;
		}

		SpecialPowerModuleInterface* spMod = actor->getSpecialPowerModule(spTemplate);
		if (spMod == nullptr)
		{
			if (softFailIfUnavailable)
			{
				detail = "skipped special_power (unavailable/owner dead): " + std::string(spTemplate->getName().str());
				return true;
			}
			detail = "selected actor does not own SpecialPowerModule for " + std::string(spTemplate->getName().str());
			return false;
		}

		const bool forced = optBool(action, "force", false);
		if (!forced && (actor->isDisabled() || !spMod->isReady() || TheSpecialPowerStore == nullptr || !TheSpecialPowerStore->canUseSpecialPower(actor, spTemplate)))
		{
			if (softFailIfUnavailable)
			{
				detail = "skipped special_power (unavailable/owner dead): " + std::string(spTemplate->getName().str());
				return true;
			}
			detail = "special_power is not ready or cannot be used by actor: " + std::string(spTemplate->getName().str());
			return false;
		}

		const UnsignedInt cmdOpts = btn ? btn->getOptions() : 0u;
		targetMeta.verb = "special_power";
		targetMeta.subject = spTemplate->getName().str();
		if (actor->getPosition() != nullptr)
		{
			targetMeta.hasOrigin = true;
			targetMeta.originX = actor->getPosition()->x;
			targetMeta.originY = actor->getPosition()->y;
		}
		if (hasExplicitTargetSelector)
		{
			Object* targetObj = resolveTargetObject();
			if (targetObj == nullptr)
			{
				detail = "target selector did not match any alive object for 'special_power'";
				return false;
			}
			actor->doSpecialPowerAtObject(spTemplate, targetObj, cmdOpts, forced);
			if (targetObj->getPosition() != nullptr)
			{
				targetMeta.hasTarget = true;
				targetMeta.targetX = targetObj->getPosition()->x;
				targetMeta.targetY = targetObj->getPosition()->y;
			}
		}
		else if (hasKey(action, "pos"))
		{
			Coord3D targetPos;
			if (!resolvePosition(action.get("pos"), targetPos, false))
			{
				detail = "failed to resolve 'pos' for 'special_power'";
				return false;
			}
			actor->doSpecialPowerAtLocation(spTemplate, &targetPos, 0.0f, cmdOpts, forced);
			targetMeta.hasTarget = true;
			targetMeta.targetX = targetPos.x;
			targetMeta.targetY = targetPos.y;
		}
		else
		{
			actor->doSpecialPower(spTemplate, cmdOpts, forced);
			if (actor->getPosition() != nullptr)
			{
				targetMeta.hasTarget = true;
				targetMeta.targetX = actor->getPosition()->x;
				targetMeta.targetY = actor->getPosition()->y;
			}
		}

		detail = "executed special_power " + std::string(spTemplate->getName().str());
		return true;
	}

	if (verb == "start_power_recharge")
	{
		const std::string spName = optString(action, "specialPower", "");
		const std::string buttonName = optString(action, "commandButton", "");
		Player* local = getLocalPlayer();
		const SpecialPowerTemplate* spTemplate = nullptr;
		if (!spName.empty() && TheSpecialPowerStore != nullptr)
			spTemplate = TheSpecialPowerStore->findSpecialPowerTemplate(AsciiString(spName.c_str()));
		else if (!buttonName.empty() && TheControlBar != nullptr)
		{
			if (const CommandButton* btn = TheControlBar->findCommandButton(AsciiString(buttonName.c_str())))
				spTemplate = btn->getSpecialPowerTemplate();
		}
		if (spTemplate == nullptr)
		{
			detail = "SpecialPowerTemplate not found for 'start_power_recharge'";
			return false;
		}
		Object* actor = nullptr;
		if (hasExplicitActorSelector)
		{
			std::vector<Object*> selected;
			if (!findObjectsForSelectorStrict(action, ownerStr.c_str(), selected, detail))
				return false;
			actor = selected[0];
		}
		else if (TheGameLogic != nullptr && local != nullptr)
		{
			for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
			{
				if (obj->isEffectivelyDead() || obj->getControllingPlayer() != local)
					continue;
				if (obj->testStatus(OBJECT_STATUS_SOLD))
					continue;
				if (obj->getSpecialPowerModule(spTemplate) != nullptr)
				{
					actor = obj;
					break;
				}
			}
		}
		if (actor == nullptr)
		{
			detail = "no alive local object owns SpecialPowerModule for " + std::string(spTemplate->getName().str());
			return false;
		}
		SpecialPowerModuleInterface* spMod = actor->getSpecialPowerModule(spTemplate);
		if (spMod == nullptr)
		{
			detail = "selected actor does not own SpecialPowerModule for " + std::string(spTemplate->getName().str());
			return false;
		}
		spMod->startPowerRecharge();
		detail = "started power recharge for " + std::string(spTemplate->getName().str())
			+ " (readyFrame=" + std::to_string(spMod->getReadyFrame())
			+ ", percentReady=" + std::to_string(spMod->getPercentReady()) + ")";
		return true;
	}

	if (verb == "camera_zoom" || verb == "user_zoom")
	{
		if (TheTacticalView == nullptr)
		{
			detail = "TheTacticalView is null for '" + verb + "'";
			return false;
		}
		const Real delta = static_cast<Real>(optDouble(action, "delta", optDouble(action, "height", 250.0)));
		if (!TheTacticalView->userZoom(delta))
		{
			detail = "TheTacticalView->userZoom(" + std::to_string(delta) + ") refused (user control locked)";
			return false;
		}
		targetMeta.verb = verb;
		detail = "userZoom(" + std::to_string(delta) + ") -> viewHeightAboveGround="
			+ std::to_string(TheTacticalView->getHeightAboveGround())
			+ ", viewDefaultHeightAboveGround=" + std::to_string(TheTacticalView->getDefaultHeightAboveGround())
			+ ", viewMaxHeightAboveGround=" + std::to_string(TheTacticalView->getMaxHeightAboveGround());
		return true;
	}

	if (verb == "camera_reset_zoom" || verb == "set_zoom_to_default")
	{
		if (TheTacticalView == nullptr)
		{
			detail = "TheTacticalView is null for '" + verb + "'";
			return false;
		}
		if (optBool(action, "direct", false))
		{
			TheTacticalView->setZoomToDefault();
		}
		else if (!TheTacticalView->userSetZoomToDefault())
		{
			detail = "TheTacticalView->userSetZoomToDefault() refused (user control locked)";
			return false;
		}
		targetMeta.verb = verb;
		detail = verb + " -> viewHeightAboveGround=" + std::to_string(TheTacticalView->getHeightAboveGround())
			+ ", viewDefaultHeightAboveGround=" + std::to_string(TheTacticalView->getDefaultHeightAboveGround());
		return true;
	}

	if (verb == "reset_camera")
	{
		if (TheTacticalView == nullptr)
		{
			detail = "TheTacticalView is null for 'reset_camera'";
			return false;
		}
		if (hasKey(action, "pos") || optBool(action, "scripted", false))
		{
			Coord3D dest;
			if (!resolvePosition(action.get("pos"), dest, true))
			{
				dest = TheTacticalView->getPosition();
			}
			const Int frames = std::max(1, optInt(action, "frames", 1));
			TheTacticalView->resetCamera(&dest, frames, 0.0f, 0.0f);
		}
		else if (TheInGameUI != nullptr)
		{
			TheInGameUI->resetCamera();
		}
		else if (!TheTacticalView->userSetZoomToDefault())
		{
			detail = "TheTacticalView->userSetZoomToDefault() refused during 'reset_camera'";
			return false;
		}
		targetMeta.verb = "reset_camera";
		detail = "reset_camera -> viewHeightAboveGround=" + std::to_string(TheTacticalView->getHeightAboveGround())
			+ ", viewDefaultHeightAboveGround=" + std::to_string(TheTacticalView->getDefaultHeightAboveGround());
		return true;
	}

	if (verb == "camera_set_default_view")
	{
		if (TheTacticalView == nullptr)
		{
			detail = "TheTacticalView is null for 'camera_set_default_view'";
			return false;
		}
		const Real pitchDeg = static_cast<Real>(optDouble(action, "pitchDegrees", TheGlobalData ? TheGlobalData->m_cameraPitch : 37.5));
		const Real yawDeg = static_cast<Real>(optDouble(action, "yawDegrees", TheGlobalData ? TheGlobalData->m_cameraYaw : 0.0));
		const Real maxHeightScale = static_cast<Real>(optDouble(action, "maxHeightScale", 1.0));
		TheTacticalView->setDefaultView(DEG_TO_RADF(pitchDeg), DEG_TO_RADF(yawDeg), maxHeightScale);
		if (optBool(action, "applyDefaultZoom", false))
		{
			TheTacticalView->setZoomToDefault();
		}
		targetMeta.verb = "camera_set_default_view";
		detail = "setDefaultView(scale=" + std::to_string(maxHeightScale) + ") -> defaultH="
			+ std::to_string(TheTacticalView->getDefaultHeightAboveGround())
			+ ", maxH=" + std::to_string(TheTacticalView->getMaxHeightAboveGround());
		return true;
	}

	if (verb == "camera_bookmark_save")
	{
		if (TheTacticalView == nullptr)
		{
			detail = "TheTacticalView is null for 'camera_bookmark_save'";
			return false;
		}
		const std::string name = optString(action, "name", "default");
		ViewLocation loc;
		TheTacticalView->getLocation(&loc);
		s_cameraBookmarks[name] = loc;
		targetMeta.verb = "camera_bookmark_save";
		detail = "saved camera bookmark '" + name + "' (zoom=" + std::to_string(loc.getZoom())
			+ ", heightAboveGround=" + std::to_string(TheTacticalView->getHeightAboveGround()) + ")";
		return true;
	}

	if (verb == "camera_bookmark_restore")
	{
		if (TheTacticalView == nullptr)
		{
			detail = "TheTacticalView is null for 'camera_bookmark_restore'";
			return false;
		}
		const std::string name = optString(action, "name", "default");
		std::map<std::string, ViewLocation>::const_iterator it = s_cameraBookmarks.find(name);
		if (it == s_cameraBookmarks.end() || !it->second.isValid())
		{
			detail = "camera bookmark '" + name + "' not found";
			return false;
		}
		if (!TheTacticalView->userSetLocation(&it->second))
		{
			detail = "userSetLocation refused for bookmark '" + name + "'";
			return false;
		}
		targetMeta.verb = "camera_bookmark_restore";
		detail = "restored camera bookmark '" + name + "' -> viewHeightAboveGround="
			+ std::to_string(TheTacticalView->getHeightAboveGround());
		return true;
	}

	if (!hasExplicitActorSelector && !optBool(action, "all", false))
	{
		detail = "command '" + verb + "' requires an explicit actor selector (tag, objectId, template, or all:true)";
		return false;
	}

	std::vector<Object*> actors;
	if (!findObjectsForSelectorStrict(action, ownerStr.c_str(), actors, detail))
	{
		if (optBool(action, "allowEmptySelector", false)
			&& detail.find("no alive objects matched selector") != std::string::npos)
		{
			detail = "command '" + verb + "' skipped (allowEmptySelector): " + detail;
			return true;
		}
		return false;
	}

	if (verb == "sell")
	{
		if (TheBuildAssistant == nullptr)
		{
			detail = "TheBuildAssistant unavailable for 'sell'";
			return false;
		}
		Player* local = getLocalPlayer();
		if (local == nullptr)
		{
			detail = "local player unavailable for 'sell'";
			return false;
		}
		std::set<ObjectID> seenSellIds;
		for (size_t i = 0; i < actors.size(); ++i)
		{
			Object* obj = actors[i];
			const std::string objLabel = (obj && obj->getTemplate()) ? obj->getTemplate()->getName().str() : "null";
			if (obj == nullptr || obj->isEffectivelyDead())
			{
				detail = "cannot sell dead or null object";
				return false;
			}
			if (!seenSellIds.insert(obj->getID()).second)
			{
				detail = "duplicate target ObjectID in 'sell' command for " + objLabel;
				return false;
			}
			if (obj->getControllingPlayer() != local)
			{
				detail = "cannot sell non-local object " + objLabel;
				return false;
			}
			if (!obj->isKindOf(KINDOF_STRUCTURE))
			{
				detail = "cannot sell non-structure object " + objLabel;
				return false;
			}
			if (obj->testStatus(OBJECT_STATUS_SOLD))
			{
				detail = "cannot sell already-sold structure " + objLabel;
				return false;
			}
			if (obj->testStatus(OBJECT_STATUS_UNDER_CONSTRUCTION))
			{
				detail = "cannot sell under-construction structure " + objLabel;
				return false;
			}
			if (obj->testScriptStatusBit(OBJECT_STATUS_SCRIPT_UNSELLABLE) || obj->isDisabledByType(DISABLED_SUBDUED))
			{
				detail = "cannot sell unsellable or subdued structure " + objLabel;
				return false;
			}
			if (TheControlBar != nullptr)
			{
				const CommandButton* sellBtn = findSellCommandButtonOnObject(obj);
				if (sellBtn == nullptr || TheControlBar->getCommandAvailability(sellBtn, obj, nullptr) != COMMAND_AVAILABLE)
				{
					detail = "structure lacks available GUI_COMMAND_SELL command: " + objLabel;
					return false;
				}
			}
		}
		for (size_t i = 0; i < actors.size(); ++i)
		{
			TheBuildAssistant->sellObject(actors[i]);
			if (!actors[i]->testStatus(OBJECT_STATUS_SOLD))
			{
				detail = "BuildAssistant::sellObject failed to mark structure OBJECT_STATUS_SOLD";
				return false;
			}
		}
		detail = "selling " + std::to_string(actors.size()) + " structure(s)";
		return true;
	}

	if (verb == "despawn")
	{
		for (size_t i = 0; i < actors.size(); ++i)
			TheGameLogic->destroyObject(actors[i]);
		detail = "despawned " + std::to_string(actors.size()) + " object(s)";
		return true;
	}

	if (verb == "stop")
	{
		size_t dispatched = 0;
		for (size_t i = 0; i < actors.size(); ++i)
		{
			if (AIUpdateInterface* ai = actors[i]->getAIUpdateInterface())
			{
				ai->aiIdle(CMD_FROM_PLAYER);
				++dispatched;
			}
		}
		if (dispatched == 0)
		{
			detail = "selected object(s) lack AIUpdateInterface for command 'stop'";
			return false;
		}
		detail = "stopped " + std::to_string(dispatched) + " object(s)";
		return true;
	}

	if (verb == "move" || verb == "attack_move" || verb == "guard")
	{
		Coord3D dest;
		Object* targetObj = hasExplicitTargetSelector ? resolveTargetObject() : nullptr;
		if (hasExplicitTargetSelector && targetObj == nullptr)
		{
			if (optBool(action, "allowMissingTarget", false))
			{
				detail = "command '" + verb + "' skipped (allowMissingTarget)";
				return true;
			}
			detail = "target selector did not match any alive object for '" + verb + "'";
			return false;
		}
		if (targetObj != nullptr && targetObj->getPosition() != nullptr)
		{
			dest = *targetObj->getPosition();
		}
		else if (!hasKey(action, "pos") || !resolvePosition(action.get("pos"), dest, false))
		{
			detail = "missing valid destination pos/target for '" + verb + "'";
			return false;
		}

		size_t dispatched = 0;
		Real oxSum = 0.0f, oySum = 0.0f;
		size_t oCnt = 0;
		for (size_t i = 0; i < actors.size(); ++i)
		{
			AIUpdateInterface* ai = actors[i]->getAIUpdateInterface();
			if (!ai)
				continue;
			if (verb == "move")
				ai->aiMoveToPosition(&dest, CMD_FROM_PLAYER);
			else if (verb == "attack_move")
				ai->aiAttackMoveToPosition(&dest, NO_MAX_SHOTS_LIMIT, CMD_FROM_PLAYER);
			else if (targetObj != nullptr)
				ai->aiGuardObject(targetObj, GUARDMODE_NORMAL, CMD_FROM_PLAYER);
			else
				ai->aiGuardPosition(&dest, GUARDMODE_NORMAL, CMD_FROM_PLAYER);
			if (actors[i]->getPosition() != nullptr)
			{
				oxSum += actors[i]->getPosition()->x;
				oySum += actors[i]->getPosition()->y;
				++oCnt;
			}
			++dispatched;
		}
		if (dispatched == 0)
		{
			detail = "selected object(s) lack AIUpdateInterface for command '" + verb + "'";
			return false;
		}
		targetMeta.verb = verb;
		targetMeta.hasTarget = true;
		targetMeta.targetX = dest.x;
		targetMeta.targetY = dest.y;
		if (oCnt > 0)
		{
			targetMeta.hasOrigin = true;
			targetMeta.originX = oxSum / static_cast<Real>(oCnt);
			targetMeta.originY = oySum / static_cast<Real>(oCnt);
		}
		detail = verb + " issued to " + std::to_string(dispatched) + " unit(s)";
		if (verb == "attack_move" && !actors.empty() && actors[0] != nullptr && actors[0]->getPosition() != nullptr)
		{
			const Coord3D* p = actors[0]->getPosition();
			detail += " (firstPos=" + std::to_string(static_cast<int>(std::lround(p->x)))
				+ "," + std::to_string(static_cast<int>(std::lround(p->y))) + ")";
		}
		return true;
	}

	if (verb == "attack" || verb == "force_attack" || verb == "fire_weapon")
	{
		Object* targetObj = hasExplicitTargetSelector ? resolveTargetObject() : nullptr;
		if (hasExplicitTargetSelector && targetObj == nullptr)
		{
			if (optBool(action, "allowMissingTarget", false))
			{
				detail = "command '" + verb + "' skipped (allowMissingTarget)";
				return true;
			}
			detail = "target selector did not match any alive object for '" + verb + "'";
			return false;
		}
		Coord3D targetPos;
		targetPos.zero();
		const bool hasPos = hasKey(action, "pos") && resolvePosition(action.get("pos"), targetPos, false);
		if (hasKey(action, "pos") && !hasPos)
		{
			detail = "failed to resolve 'pos' for '" + verb + "'";
			return false;
		}
		if (targetObj == nullptr && !hasPos)
		{
			detail = "attack/force_attack/fire_weapon requires target object or pos";
			return false;
		}

		const std::string slotStr = toLowerCopy(optString(action, "weaponSlot", ""));
		WeaponSlotType slot = PRIMARY_WEAPON;
		bool lockSlot = (verb == "fire_weapon") || !slotStr.empty();
		if (slotStr == "secondary")
			slot = SECONDARY_WEAPON;
		else if (slotStr == "tertiary")
			slot = TERTIARY_WEAPON;

		const Int maxShots = optInt(action, "maxShots", verb == "fire_weapon" ? 1 : NO_MAX_SHOTS_LIMIT);
		const bool forceAttack = (verb == "force_attack") || optBool(action, "force", false);

		size_t dispatched = 0;
		Real oxSum = 0.0f, oySum = 0.0f;
		size_t oCnt = 0;
		for (size_t i = 0; i < actors.size(); ++i)
		{
			if (lockSlot)
				actors[i]->setWeaponLock(slot, verb == "fire_weapon" ? LOCKED_TEMPORARILY : LOCKED_PERMANENTLY);
			AIUpdateInterface* ai = actors[i]->getAIUpdateInterface();
			if (!ai)
				continue;
			if (targetObj != nullptr)
			{
				if (forceAttack)
					ai->aiForceAttackObject(targetObj, maxShots, CMD_FROM_PLAYER);
				else
					ai->aiAttackObject(targetObj, maxShots, CMD_FROM_PLAYER);
			}
			else
				ai->aiAttackPosition(&targetPos, maxShots, CMD_FROM_PLAYER);
			if (actors[i]->getPosition() != nullptr)
			{
				oxSum += actors[i]->getPosition()->x;
				oySum += actors[i]->getPosition()->y;
				++oCnt;
			}
			++dispatched;
		}
		if (dispatched == 0)
		{
			detail = "selected object(s) lack AIUpdateInterface for command '" + verb + "'";
			return false;
		}

		if (targetObj != nullptr && hasKey(action, "bindTargetTag"))
		{
			m_taggedObjects[optString(action, "bindTargetTag", "")] = targetObj->getID();
		}

		targetMeta.verb = verb;
		if (targetObj != nullptr && targetObj->getPosition() != nullptr)
		{
			targetMeta.hasTarget = true;
			targetMeta.targetX = targetObj->getPosition()->x;
			targetMeta.targetY = targetObj->getPosition()->y;
			if (targetObj->getTemplate() != nullptr)
				targetMeta.subject = targetObj->getTemplate()->getName().str();
		}
		else if (hasPos)
		{
			targetMeta.hasTarget = true;
			targetMeta.targetX = targetPos.x;
			targetMeta.targetY = targetPos.y;
		}
		if (oCnt > 0)
		{
			targetMeta.hasOrigin = true;
			targetMeta.originX = oxSum / static_cast<Real>(oCnt);
			targetMeta.originY = oySum / static_cast<Real>(oCnt);
		}

		detail = verb + " issued by " + std::to_string(dispatched) + " unit(s)";
		return true;
	}

	if (verb == "switch_weapon")
	{
		const std::string slotStr = toLowerCopy(optString(action, "weaponSlot", "secondary"));
		WeaponSlotType slot = PRIMARY_WEAPON;
		if (slotStr == "secondary")
			slot = SECONDARY_WEAPON;
		else if (slotStr == "tertiary")
			slot = TERTIARY_WEAPON;

		for (size_t i = 0; i < actors.size(); ++i)
			actors[i]->setWeaponLock(slot, LOCKED_PERMANENTLY);

		detail = "switched weapon slot to " + slotStr;
		return true;
	}

	if (verb == "enter" || verb == "garrison")
	{
		if (!hasExplicitTargetSelector)
		{
			detail = "command 'enter' requires an explicit target selector (targetTag, targetObjectId, targetTemplate)";
			return false;
		}
		Object* targetObj = resolveTargetObject();
		if (targetObj == nullptr || targetObj->isEffectivelyDead())
		{
			if (optBool(action, "allowMissingTarget", false))
			{
				detail = "command 'enter' skipped (allowMissingTarget)";
				return true;
			}
			detail = "target selector did not match any alive object for 'enter'";
			return false;
		}
		size_t dispatched = 0;
		size_t canEnterCount = 0;
		Real oxSum = 0.0f, oySum = 0.0f;
		size_t oCnt = 0;
		for (size_t i = 0; i < actors.size(); ++i)
		{
			if (TheActionManager && TheActionManager->canEnterObject(actors[i], targetObj, CMD_FROM_PLAYER, CHECK_CAPACITY))
				++canEnterCount;
			if (AIUpdateInterface* ai = actors[i]->getAIUpdateInterface())
			{
				ai->aiEnter(targetObj, CMD_FROM_PLAYER);
				if (actors[i]->getPosition() != nullptr)
				{
					oxSum += actors[i]->getPosition()->x;
					oySum += actors[i]->getPosition()->y;
					++oCnt;
				}
				++dispatched;
			}
		}
		if (dispatched == 0)
		{
			detail = "selected object(s) lack AIUpdateInterface for command 'enter'";
			return false;
		}
		const UnsignedInt targetContain = targetObj->getContain() ? targetObj->getContain()->getContainCount() : 0;
		const Coord3D* tp = targetObj->getPosition();
		const ContainModuleInterface* tc = targetObj->getContain();
		const bool isGarrisonVerb = (verb == "garrison")
			|| (targetObj->isKindOf(KINDOF_STRUCTURE) && tc != nullptr
				&& (tc->isGarrisonable() || tc->isTunnelContain() || tc->isPassengerAllowedToFire()));
		targetMeta.verb = isGarrisonVerb ? "garrison" : "enter";
		if (targetObj->getTemplate() != nullptr)
			targetMeta.subject = targetObj->getTemplate()->getName().str();
		if (tp != nullptr)
		{
			targetMeta.hasTarget = true;
			targetMeta.targetX = tp->x;
			targetMeta.targetY = tp->y;
		}
		if (oCnt > 0)
		{
			targetMeta.hasOrigin = true;
			targetMeta.originX = oxSum / static_cast<Real>(oCnt);
			targetMeta.originY = oySum / static_cast<Real>(oCnt);
		}
		detail = "enter issued to " + std::to_string(dispatched) + " unit(s)"
			+ " (canEnter=" + std::to_string(canEnterCount)
			+ ", targetContain=" + std::to_string(targetContain)
			+ ", targetPos=" + (tp ? (std::to_string(static_cast<int>(std::lround(tp->x))) + "," + std::to_string(static_cast<int>(std::lround(tp->y)))) : "none")
			+ ")";
		return true;
	}

	if (verb == "evacuate")
	{
		const bool instantly = optBool(action, "instantly", false);
		size_t dispatched = 0;
		UnsignedInt totalPassengers = 0;
		const Coord3D* firstPos = nullptr;
		for (size_t i = 0; i < actors.size(); ++i)
		{
			if (ContainModuleInterface* contain = actors[i]->getContain())
			{
				if (firstPos == nullptr)
					firstPos = actors[i]->getPosition();
				totalPassengers += contain->getContainCount();
				contain->orderAllPassengersToExit(CMD_FROM_PLAYER, instantly ? TRUE : FALSE);
				++dispatched;
			}
		}
		if (dispatched == 0)
		{
			detail = "selected object(s) lack ContainModuleInterface for command 'evacuate'";
			return false;
		}
		targetMeta.verb = "evacuate";
		if (firstPos != nullptr)
		{
			targetMeta.hasTarget = true;
			targetMeta.targetX = firstPos->x;
			targetMeta.targetY = firstPos->y;
		}
		detail = "evacuate issued to " + std::to_string(dispatched) + " container(s)"
			+ " (passengers=" + std::to_string(totalPassengers)
			+ ", pos=" + (firstPos ? (std::to_string(static_cast<int>(std::lround(firstPos->x))) + "," + std::to_string(static_cast<int>(std::lround(firstPos->y)))) : "none")
			+ ")";
		return true;
	}

	if (verb == "capture")
	{
		if (!hasExplicitTargetSelector)
		{
			detail = "command 'capture' requires a target selector (targetObjectId, targetTag, targetTemplate, or targetNearestTechBuilding)";
			return false;
		}
		Object* targetObj = resolveTargetObject();
		if (targetObj == nullptr || targetObj->isEffectivelyDead())
		{
			if (optBool(action, "allowMissingTarget", false))
			{
				detail = "command 'capture' skipped (allowMissingTarget)";
				return true;
			}
			detail = "target selector did not match any alive object for 'capture'";
			return false;
		}
		if (targetObj->getControllingPlayer() == getLocalPlayer())
		{
			detail = "command 'capture' skipped (already owned by local player)";
			return true;
		}

		for (size_t i = 0; i < actors.size(); ++i)
		{
			Object* actor = actors[i];
			if (actor == nullptr || actor->isEffectivelyDead())
				continue;
			if (TheActionManager == nullptr || !TheActionManager->canCaptureBuilding(actor, targetObj, CMD_FROM_PLAYER))
				continue;

			const CommandButton* capBtn = nullptr;
			const SpecialPowerTemplate* spTmpl = nullptr;
			if (TheControlBar != nullptr)
			{
				if (const CommandSet* cs = TheControlBar->findCommandSet(actor->getCommandSetString()))
				{
					for (Int bi = 0; bi < MAX_COMMANDS_PER_SET; ++bi)
					{
						const CommandButton* btn = cs->getCommandButton(bi);
						if (btn == nullptr || btn->getCommandType() != GUI_COMMAND_SPECIAL_POWER || btn->getSpecialPowerTemplate() == nullptr)
							continue;
						const SpecialPowerType spType = btn->getSpecialPowerTemplate()->getSpecialPowerType();
						if (spType == SPECIAL_INFANTRY_CAPTURE_BUILDING || spType == SPECIAL_BLACKLOTUS_CAPTURE_BUILDING)
						{
							capBtn = btn;
							spTmpl = btn->getSpecialPowerTemplate();
							break;
						}
					}
				}
			}
			if (spTmpl == nullptr)
			{
				SpecialPowerModuleInterface* spMod = actor->findSpecialPowerModuleInterface(SPECIAL_INFANTRY_CAPTURE_BUILDING);
				if (spMod == nullptr)
					spMod = actor->findSpecialPowerModuleInterface(SPECIAL_BLACKLOTUS_CAPTURE_BUILDING);
				if (spMod != nullptr)
					spTmpl = spMod->getSpecialPowerTemplate();
			}
			if (spTmpl == nullptr)
				continue;
			if (TheControlBar != nullptr && capBtn != nullptr)
			{
				const CommandAvailability avail = TheControlBar->getCommandAvailability(capBtn, actor, nullptr);
				if (avail == COMMAND_RESTRICTED || avail == COMMAND_HIDDEN)
					continue;
			}

			const UnsignedInt cmdOpts = capBtn ? capBtn->getOptions() : 0u;
			if (TheAI != nullptr)
			{
				AIGroupPtr grp = TheAI->createGroup();
				grp->add(actor);
				grp->groupDoSpecialPowerAtObject(spTmpl->getID(), targetObj, cmdOpts);
#if RETAIL_COMPATIBLE_AIGROUP
				TheAI->destroyGroup(grp);
#else
				grp->removeAll();
#endif
			}
			else
			{
				actor->doSpecialPowerAtObject(spTmpl, targetObj, cmdOpts, FALSE);
			}
			const std::string tName = targetObj->getTemplate() ? targetObj->getTemplate()->getName().str() : "";
			targetMeta.verb = "capture";
			targetMeta.subject = tName;
			if (targetObj->getPosition() != nullptr)
			{
				targetMeta.hasTarget = true;
				targetMeta.targetX = targetObj->getPosition()->x;
				targetMeta.targetY = targetObj->getPosition()->y;
			}
			if (actor->getPosition() != nullptr)
			{
				targetMeta.hasOrigin = true;
				targetMeta.originX = actor->getPosition()->x;
				targetMeta.originY = actor->getPosition()->y;
			}
			detail = "capture issued to id=" + std::to_string(static_cast<int>(actor->getID()))
				+ " -> target=" + tName + "(id=" + std::to_string(static_cast<int>(targetObj->getID())) + ")";
			return true;
		}

		if (optBool(action, "allowUnable", false))
		{
			detail = "command 'capture' skipped (no eligible/ready capturing actor)";
			return true;
		}
		detail = "no selected actor can capture target building (check upgrade/cooldown/target)";
		return false;
	}

	if (verb == "repair")
	{
		if (!hasExplicitTargetSelector)
		{
			detail = "command 'repair' requires a target selector (targetObjectId, targetTag, or targetMostDamagedStructure)";
			return false;
		}
		Object* targetObj = resolveTargetObject();
		if (targetObj == nullptr || targetObj->isEffectivelyDead())
		{
			if (optBool(action, "allowMissingTarget", false))
			{
				detail = "command 'repair' skipped (allowMissingTarget)";
				return true;
			}
			detail = "target selector did not match any alive object for 'repair'";
			return false;
		}
		if (targetObj->getControllingPlayer() != getLocalPlayer() || !targetObj->isKindOf(KINDOF_STRUCTURE))
		{
			detail = "repair target must be a local structure";
			return false;
		}
		size_t dispatched = 0;
		const Coord3D* firstBuilderPos = nullptr;
		for (size_t i = 0; i < actors.size(); ++i)
		{
			if (!actors[i]->isKindOf(KINDOF_DOZER))
				continue;
			if (AIUpdateInterface* ai = actors[i]->getAIUpdateInterface())
			{
				if (targetObj->testStatus(OBJECT_STATUS_UNDER_CONSTRUCTION))
					ai->aiResumeConstruction(targetObj, CMD_FROM_PLAYER);
				else
					ai->aiRepair(targetObj, CMD_FROM_PLAYER);
				if (firstBuilderPos == nullptr)
					firstBuilderPos = actors[i]->getPosition();
				++dispatched;
			}
		}
		if (dispatched == 0)
		{
			if (optBool(action, "allowUnable", false))
			{
				detail = "command 'repair' skipped (no Dozer/Worker in selector)";
				return true;
			}
			detail = "selected object(s) lack KINDOF_DOZER/AIUpdateInterface for command 'repair'";
			return false;
		}
		targetMeta.verb = "repair";
		if (targetObj->getTemplate() != nullptr)
			targetMeta.subject = targetObj->getTemplate()->getName().str();
		if (targetObj->getPosition() != nullptr)
		{
			targetMeta.hasTarget = true;
			targetMeta.targetX = targetObj->getPosition()->x;
			targetMeta.targetY = targetObj->getPosition()->y;
		}
		if (firstBuilderPos != nullptr)
		{
			targetMeta.hasOrigin = true;
			targetMeta.originX = firstBuilderPos->x;
			targetMeta.originY = firstBuilderPos->y;
		}
		detail = "repair issued to " + std::to_string(dispatched) + " builder(s) -> id="
			+ std::to_string(static_cast<int>(targetObj->getID()));
		return true;
	}

	if (verb == "hack_internet")
	{
		size_t dispatched = 0;
		for (size_t i = 0; i < actors.size(); ++i)
		{
			if (AIUpdateInterface* ai = actors[i]->getAIUpdateInterface())
			{
				ai->aiHackInternet(CMD_FROM_PLAYER);
				++dispatched;
			}
		}
		if (dispatched == 0)
		{
			if (optBool(action, "allowUnable", false))
			{
				detail = "command 'hack_internet' skipped (no AIUpdateInterface)";
				return true;
			}
			detail = "selected object(s) lack AIUpdateInterface for command 'hack_internet'";
			return false;
		}
		detail = "hack_internet issued to " + std::to_string(dispatched) + " unit(s)";
		return true;
	}

	if (verb == "set_attack_priority")
	{
		if (TheScriptEngine == nullptr)
		{
			detail = "TheScriptEngine is null";
			return false;
		}
		const std::string priorityName = optString(action, "priorityName", "");
		if (priorityName.empty())
		{
			detail = "command 'set_attack_priority' requires 'priorityName'";
			return false;
		}
		struct ScriptEngineAttackInfoAccessor : public ScriptEngine
		{
			AttackPriorityInfo* fixtureFindAttackInfo(const AsciiString& name, Bool addIfNotFound)
			{
				return findAttackInfo(name, addIfNotFound);
			}
		};
		AttackPriorityInfo* info = static_cast<ScriptEngineAttackInfoAccessor*>(TheScriptEngine)
			->fixtureFindAttackInfo(AsciiString(priorityName.c_str()), TRUE);
		if (info == nullptr)
		{
			detail = "failed to allocate AttackPriorityInfo '" + priorityName + "'";
			return false;
		}
		const std::string priorityTemplate = optString(action, "priorityTemplate", "");
		if (!priorityTemplate.empty() && TheThingFactory != nullptr)
		{
			if (const ThingTemplate* tmpl = TheThingFactory->findTemplate(AsciiString(priorityTemplate.c_str())))
			{
				info->setPriority(tmpl, optInt(action, "priorityValue", 50));
			}
		}
		size_t dispatched = 0;
		for (size_t i = 0; i < actors.size(); ++i)
		{
			if (AIUpdateInterface* ai = actors[i]->getAIUpdateInterface())
			{
				ai->setAttackInfo(info);
				++dispatched;
			}
		}
		if (dispatched == 0)
		{
			detail = "selected object(s) lack AIUpdateInterface for command 'set_attack_priority'";
			return false;
		}
		detail = "set_attack_priority '" + priorityName + "' on " + std::to_string(dispatched) + " unit(s)";
		return true;
	}

	if (verb == "kill_tag")
	{
		size_t dispatched = 0;
		for (size_t i = 0; i < actors.size(); ++i)
		{
			if (actors[i] != nullptr && !actors[i]->isEffectivelyDead())
			{
				actors[i]->kill(DAMAGE_UNRESISTABLE, DEATH_NORMAL);
				++dispatched;
			}
		}
		if (dispatched == 0)
		{
			detail = "command 'kill_tag' found no live actors";
			return false;
		}
		detail = "kill_tag killed " + std::to_string(dispatched) + " unit(s)";
		return true;
	}

	detail = "unsupported command verb: " + verb;
	return false;
}

bool APTestFixture::executeBridgeInjectAction(const ArchipelagoJson::JsonValue& action, std::string& detail)
{
	if (TheArchipelagoState == nullptr)
	{
		detail = "TheArchipelagoState is null";
		return false;
	}

	const std::string inboundPath = TheArchipelagoState->getBridgeInboundFilePath().str();
	if (inboundPath.empty())
	{
		detail = "BridgeInboundFilePath is empty";
		return false;
	}

	ensureDirectoryTree(parentDirectoryOf(inboundPath));

	JsonValue doc = makeJson(JsonValue::JSON_OBJECT);
	if (const JsonValue* fullPayload = action.get("payload"))
	{
		if (fullPayload->type != JsonValue::JSON_OBJECT)
		{
			detail = "bridge_inject 'payload' must be a JSON object";
			return false;
		}
		doc = *fullPayload;
	}
	else
	{
		std::string existingText, parseErr;
		if (readEntireTextFile(inboundPath, existingText) && !existingText.empty())
		{
			if (!JsonParser(existingText).parse(doc, parseErr) || doc.type != JsonValue::JSON_OBJECT)
				doc = makeJson(JsonValue::JSON_OBJECT);
		}

		if (!hasKey(doc, "bridgeVersion"))
		{
			JsonValue v; v.type = JsonValue::JSON_NUMBER; v.numberValue = 1;
			doc.objectValue["bridgeVersion"] = v;
		}
		if (!hasKey(doc, "seedId"))
		{
			JsonValue v; v.type = JsonValue::JSON_STRING; v.stringValue = optString(action, "seedId", "fixture-live-seed");
			doc.objectValue["seedId"] = v;
		}
		if (!hasKey(doc, "slotName"))
		{
			JsonValue v; v.type = JsonValue::JSON_STRING; v.stringValue = optString(action, "slotName", "FixturePlayer");
			doc.objectValue["slotName"] = v;
		}
		if (!hasKey(doc, "sessionNonce"))
		{
			JsonValue v; v.type = JsonValue::JSON_STRING; v.stringValue = optString(action, "sessionNonce", "fixture-nonce-1");
			doc.objectValue["sessionNonce"] = v;
		}
		if (!hasKey(doc, "slotDataVersion"))
		{
			JsonValue v; v.type = JsonValue::JSON_NUMBER; v.numberValue = optInt(action, "slotDataVersion", 0);
			doc.objectValue["slotDataVersion"] = v;
		}
		if (!hasKey(doc, "slotDataPath"))
		{
			JsonValue v; v.type = JsonValue::JSON_STRING; v.stringValue = optString(action, "slotDataPath", "");
			doc.objectValue["slotDataPath"] = v;
		}
		if (!hasKey(doc, "slotDataHash"))
		{
			JsonValue v; v.type = JsonValue::JSON_STRING; v.stringValue = optString(action, "slotDataHash", "");
			doc.objectValue["slotDataHash"] = v;
		}
		if (!hasKey(doc, "unlockedUnits"))
			doc.objectValue["unlockedUnits"] = makeJson(JsonValue::JSON_ARRAY);
		if (!hasKey(doc, "unlockedBuildings"))
			doc.objectValue["unlockedBuildings"] = makeJson(JsonValue::JSON_ARRAY);
		if (!hasKey(doc, "unlockedGroupIds"))
			doc.objectValue["unlockedGroupIds"] = makeJson(JsonValue::JSON_ARRAY);
		if (!hasKey(doc, "completedChecks"))
			doc.objectValue["completedChecks"] = makeJson(JsonValue::JSON_ARRAY);
		if (!hasKey(doc, "completedLocations"))
			doc.objectValue["completedLocations"] = makeJson(JsonValue::JSON_ARRAY);
		if (!hasKey(doc, "capturedBuildingState"))
			doc.objectValue["capturedBuildingState"] = makeJson(JsonValue::JSON_ARRAY);
		if (!hasKey(doc, "supplyPileState"))
			doc.objectValue["supplyPileState"] = makeJson(JsonValue::JSON_ARRAY);
		if (!hasKey(doc, "receivedItems"))
			doc.objectValue["receivedItems"] = makeJson(JsonValue::JSON_ARRAY);
		if (!hasKey(doc, "startingGenerals"))
		{
			JsonValue arr = makeJson(JsonValue::JSON_ARRAY);
			JsonValue g; g.type = JsonValue::JSON_NUMBER; g.numberValue = m_playerGeneralIndex;
			arr.arrayValue.push_back(g);
			doc.objectValue["startingGenerals"] = arr;
			doc.objectValue["unlockedGenerals"] = arr;
		}
		if (!hasKey(doc, "sessionOptions"))
		{
			JsonValue opts = makeJson(JsonValue::JSON_OBJECT);
			JsonValue cashBonus; cashBonus.type = JsonValue::JSON_NUMBER; cashBonus.numberValue = 0;
			JsonValue prodMult; prodMult.type = JsonValue::JSON_NUMBER; prodMult.numberValue = 1.0;
			JsonValue disZoom; disZoom.type = JsonValue::JSON_BOOL; disZoom.boolValue = false;
			opts.objectValue["startingCashBonus"] = cashBonus;
			opts.objectValue["productionMultiplier"] = prodMult;
			opts.objectValue["disableZoomLimit"] = disZoom;
			opts.objectValue["starterGenerals"] = doc.objectValue["startingGenerals"];
			doc.objectValue["sessionOptions"] = opts;
		}

		JsonValue& receivedArr = doc.objectValue["receivedItems"];
		int maxSeq = 0;
		for (size_t i = 0; i < receivedArr.arrayValue.size(); ++i)
		{
			const int s = optInt(receivedArr.arrayValue[i], "sequence", 0);
			if (s > maxSeq)
				maxSeq = s;
		}

		if (const JsonValue* addItems = action.get("addReceivedItems"))
		{
			if (addItems->type == JsonValue::JSON_ARRAY)
			{
				for (size_t i = 0; i < addItems->arrayValue.size(); ++i)
				{
					JsonValue item = addItems->arrayValue[i];
					if (item.type != JsonValue::JSON_OBJECT)
						continue;
					if (!hasKey(item, "sequence"))
					{
						++maxSeq;
						JsonValue seqVal; seqVal.type = JsonValue::JSON_NUMBER; seqVal.numberValue = maxSeq;
						item.objectValue["sequence"] = seqVal;
					}
					else
					{
						maxSeq = std::max(maxSeq, optInt(item, "sequence", maxSeq));
					}
					if (!hasKey(item, "kind"))
					{
						JsonValue kindVal; kindVal.type = JsonValue::JSON_STRING; kindVal.stringValue = "unlock_group";
						item.objectValue["kind"] = kindVal;
					}
					receivedArr.arrayValue.push_back(item);
				}
			}
		}

		const std::vector<std::string> addGroups = optStringOrArray(action, "addUnlockedGroups");
		JsonValue& groupsArr = doc.objectValue["unlockedGroupIds"];
		for (size_t i = 0; i < addGroups.size(); ++i)
		{
			JsonValue gv; gv.type = JsonValue::JSON_STRING; gv.stringValue = addGroups[i];
			groupsArr.arrayValue.push_back(gv);
		}

		const std::vector<std::string> addUnits = optStringOrArray(action, "addUnlockedUnits");
		JsonValue& unitsArr = doc.objectValue["unlockedUnits"];
		for (size_t i = 0; i < addUnits.size(); ++i)
		{
			JsonValue uv; uv.type = JsonValue::JSON_STRING; uv.stringValue = addUnits[i];
			unitsArr.arrayValue.push_back(uv);
		}

		const std::vector<std::string> addBuildings = optStringOrArray(action, "addUnlockedBuildings");
		JsonValue& buildingsArr = doc.objectValue["unlockedBuildings"];
		for (size_t i = 0; i < addBuildings.size(); ++i)
		{
			JsonValue bv; bv.type = JsonValue::JSON_STRING; bv.stringValue = addBuildings[i];
			buildingsArr.arrayValue.push_back(bv);
		}
	}

	std::string writeErr;
	const std::string outText = ArchipelagoProgress::jsonText(doc) + "\n";
	if (!ArchipelagoProgress::atomicWrite(inboundPath, outText, writeErr))
	{
		detail = "atomicWrite Bridge-Inbound.json failed: " + writeErr;
		return false;
	}

	if (optBool(action, "pollImmediately", false))
	{
		TheArchipelagoState->forceBridgePollNow();
	}

	detail = "wrote Bridge-Inbound.json (" + std::to_string(outText.size()) + " bytes)";
	return true;
}

bool APTestFixture::executeSaveLoadAction(const ArchipelagoJson::JsonValue& action, std::string& detail)
{
	if (TheGameState == nullptr || TheGameLogic == nullptr)
	{
		detail = "GameState/GameLogic unavailable";
		return false;
	}

	m_lastSavedSpawnerUnits.clear();
	if (TheUnlockableCheckSpawner != nullptr)
	{
		for (size_t i = 0; i < TheUnlockableCheckSpawner->m_spawnedUnits.size(); ++i)
		{
			const UnlockableCheckSpawner::SpawnedUnitRuntimeEntry& entry = TheUnlockableCheckSpawner->m_spawnedUnits[i];
			Object* obj = TheGameLogic->findObjectByID(entry.objectId);
			if (obj == nullptr || obj->isEffectivelyDead())
				continue;
			SavedSpawnerUnitExpectation exp;
			exp.objectId = entry.objectId;
			exp.checkId = obj->getArchipelagoCheckId();
			exp.templateName = obj->getTemplate() ? obj->getTemplate()->getName() : AsciiString::TheEmptyString;
			exp.clusterId = entry.clusterId;
			exp.guardPos = entry.guardPos;
			exp.baselineMaxHP = entry.baselineMaxHP;
			exp.hpAtSave = obj->getBodyModule() ? obj->getBodyModule()->getHealth() : 0.0f;
			m_lastSavedSpawnerUnits.push_back(exp);
		}
	}

	const std::string saveFilename = optString(action, "filename", "APFixtureMidFight.sav");
	UnicodeString desc(L"AP Headless Fixture Save");
	const SaveCode saveRes = TheGameState->saveGame(AsciiString(saveFilename.c_str()), desc, SAVE_FILE_TYPE_NORMAL).saveCode;
	if (saveRes != SC_OK)
	{
		detail = "GameState::saveGame failed with code " + std::to_string(static_cast<int>(saveRes));
		return false;
	}
	++m_saveCount;

	AvailableGameInfo loadInfo;
	loadInfo.filename = AsciiString(saveFilename.c_str());
	TheGameState->getSaveGameInfoFromFile(
		TheGameState->getFilePathInSaveDirectory(loadInfo.filename),
		&loadInfo.saveGameInfo);

	const SaveCode loadRes = TheGameState->loadGame(loadInfo);
	if (loadRes != SC_OK)
	{
		detail = "GameState::loadGame failed with code " + std::to_string(static_cast<int>(loadRes));
		return false;
	}
	++m_loadCount;

	// Verify CHUNK_UnlockableCheckSpawner restored every pre-save tracked spawned unit's ObjectID,
	// guardPos, baselineMaxHP, clusterId, and isSpawnedUnit() tracking!
	bool allPreserved = true;
	std::string mismatchReason;
	if (TheUnlockableCheckSpawner != nullptr)
	{
		for (size_t i = 0; i < m_lastSavedSpawnerUnits.size(); ++i)
		{
			const SavedSpawnerUnitExpectation& exp = m_lastSavedSpawnerUnits[i];
			Object* restoredObj = TheGameLogic->findObjectByID(exp.objectId);
			if (restoredObj == nullptr || restoredObj->isEffectivelyDead())
			{
				allPreserved = false;
				mismatchReason = "missing restored ObjectID " + std::to_string(static_cast<int>(exp.objectId));
				break;
			}
			if (restoredObj->getArchipelagoCheckId() != exp.checkId)
			{
				allPreserved = false;
				mismatchReason = "restored checkId mismatch for ObjectID " + std::to_string(static_cast<int>(exp.objectId));
				break;
			}
			if (!TheUnlockableCheckSpawner->isSpawnedUnit(restoredObj))
			{
				allPreserved = false;
				mismatchReason = "isSpawnedUnit(restoredObj) == FALSE for ObjectID " + std::to_string(static_cast<int>(exp.objectId));
				break;
			}
			const Coord3D* restoredGuard = TheUnlockableCheckSpawner->getGuardPositionForUnit(restoredObj);
			if (restoredGuard == nullptr
				|| std::fabs(restoredGuard->x - exp.guardPos.x) > 0.05f
				|| std::fabs(restoredGuard->y - exp.guardPos.y) > 0.05f)
			{
				allPreserved = false;
				mismatchReason = "guardPos drift after load for ObjectID " + std::to_string(static_cast<int>(exp.objectId));
				break;
			}
			const Real restoredBaseline = TheUnlockableCheckSpawner->getBaselineMaxHPForUnit(restoredObj);
			if (exp.baselineMaxHP > 0.0f && std::fabs(restoredBaseline - exp.baselineMaxHP) > 0.1f)
			{
				allPreserved = false;
				mismatchReason = "baselineMaxHP drift after load for ObjectID " + std::to_string(static_cast<int>(exp.objectId));
				break;
			}
		}
	}

	m_lastSaveLoadVerified = allPreserved ? TRUE : FALSE;

	std::ostringstream fields;
	fields << "\"filename\":" << jsonQuote(saveFilename)
		<< ",\"preSaveTrackedUnits\":" << m_lastSavedSpawnerUnits.size()
		<< ",\"postLoadTrackedUnits\":" << (TheUnlockableCheckSpawner ? TheUnlockableCheckSpawner->m_spawnedUnits.size() : 0)
		<< ",\"snapshotPreserved\":" << (allPreserved ? "true" : "false")
		<< ",\"mismatchReason\":" << jsonQuote(mismatchReason)
		<< ",\"saveCount\":" << m_saveCount
		<< ",\"loadCount\":" << m_loadCount;
	appendEventJsonLine("save_load", fields.str());

	if (!allPreserved && optBool(action, "verifySpawnerSnapshot", true))
	{
		detail = "CHUNK_UnlockableCheckSpawner verification failed after save_load: " + mismatchReason;
		return false;
	}

	detail = "saved and reloaded '" + saveFilename + "' (preserved "
		+ std::to_string(m_lastSavedSpawnerUnits.size()) + " spawned check unit(s))";
	return true;
}

bool APTestFixture::executeFastForwardAction(const ArchipelagoJson::JsonValue& action, std::string& detail)
{
	const UnsignedInt curFrame = TheGameLogic ? TheGameLogic->getFrame() : 0u;
	const UnsignedInt frames = static_cast<UnsignedInt>(std::max(0, optInt(action, "frames", 0)));
	const UnsignedInt maxWait = static_cast<UnsignedInt>(std::max(
		static_cast<int>(frames),
		optInt(action, "maxFrames", frames > 0 ? static_cast<int>(frames) : 1800)));

	m_activeFastForwardSpec = action;
	m_fastForwardStartFrame = curFrame;
	m_fastForwardTargetFrame = frames > 0 ? (curFrame + frames) : curFrame;
	m_fastForwardMaxFrame = curFrame + maxWait;
	Player* local = getLocalPlayer();
	m_fastForwardBaselineCash = local && local->getMoney() ? local->getMoney()->countMoney() : 0u;

	if (isFastForwardSatisfied())
	{
		m_waitingFastForward = FALSE;
		detail = "fast_forward already satisfied immediately";
		return true;
	}

	m_waitingFastForward = TRUE;
	detail = "fast_forward armed from frame " + std::to_string(curFrame)
		+ " (maxFrame=" + std::to_string(m_fastForwardMaxFrame) + ")";
	return true;
}

bool APTestFixture::isFastForwardSatisfied() const
{
	const UnsignedInt curFrame = TheGameLogic ? TheGameLogic->getFrame() : 0u;
	const bool hasPredicate =
		hasKey(m_activeFastForwardSpec, "untilCheckComplete")
		|| hasKey(m_activeFastForwardSpec, "untilLocationComplete")
		|| hasKey(m_activeFastForwardSpec, "untilObjectDead")
		|| hasKey(m_activeFastForwardSpec, "untilTargetHpBelowPct")
		|| hasKey(m_activeFastForwardSpec, "untilTagExists")
		|| hasKey(m_activeFastForwardSpec, "untilConstructionComplete")
		|| hasKey(m_activeFastForwardSpec, "untilUpgradeComplete")
		|| hasKey(m_activeFastForwardSpec, "untilBridgeSequenceAtLeast")
		|| hasKey(m_activeFastForwardSpec, "untilSpawnedChecksMin")
		|| hasKey(m_activeFastForwardSpec, "untilVictory");

	if (!hasPredicate)
	{
		return curFrame >= m_fastForwardTargetFrame;
	}

	if (curFrame < m_fastForwardTargetFrame)
		return false;

	if (hasKey(m_activeFastForwardSpec, "untilVictory"))
	{
		if (!m_observedVictory)
			return false;
	}

	if (hasKey(m_activeFastForwardSpec, "untilCheckComplete"))
	{
		const std::vector<std::string> checks = optStringOrArray(m_activeFastForwardSpec, "untilCheckComplete");
		for (size_t i = 0; i < checks.size(); ++i)
		{
			if (!TheArchipelagoState || !TheArchipelagoState->isCheckComplete(AsciiString(checks[i].c_str())))
				return false;
		}
	}

	if (hasKey(m_activeFastForwardSpec, "untilLocationComplete"))
	{
		const std::vector<int> locs = optIntOrArray(m_activeFastForwardSpec, "untilLocationComplete");
		for (size_t i = 0; i < locs.size(); ++i)
		{
			if (!TheArchipelagoState || !TheArchipelagoState->isLocationComplete(locs[i]))
				return false;
		}
	}

	if (hasKey(m_activeFastForwardSpec, "untilObjectDead"))
	{
		const std::string tag = optString(m_activeFastForwardSpec, "untilObjectDead", "");
		Object* obj = findTaggedObject(tag);
		if (obj != nullptr && !obj->isEffectivelyDead())
			return false;
	}

	if (hasKey(m_activeFastForwardSpec, "untilTargetHpBelowPct"))
	{
		const double pctThreshold = optDouble(m_activeFastForwardSpec, "untilTargetHpBelowPct", 90.0);
		const std::string tag = optString(m_activeFastForwardSpec, "targetTag", "");
		Object* obj = findTaggedObject(tag);
		if (obj == nullptr || obj->isEffectivelyDead())
			return true;
		BodyModuleInterface* body = obj->getBodyModule();
		if (body == nullptr || body->getMaxHealth() <= 0.0f)
			return false;
		const double curPct = (static_cast<double>(body->getHealth()) / static_cast<double>(body->getMaxHealth())) * 100.0;
		if (curPct >= pctThreshold)
			return false;
	}

	if (hasKey(m_activeFastForwardSpec, "untilTagExists"))
	{
		const std::vector<std::string> tags = optStringOrArray(m_activeFastForwardSpec, "untilTagExists");
		if (tags.empty())
			return false;
		for (size_t i = 0; i < tags.size(); ++i)
		{
			Object* obj = findTaggedObject(tags[i]);
			if (obj == nullptr || obj->isEffectivelyDead())
				return false;
		}
	}

	if (hasKey(m_activeFastForwardSpec, "untilConstructionComplete"))
	{
		const std::vector<std::string> tags = optStringOrArray(m_activeFastForwardSpec, "untilConstructionComplete");
		if (tags.empty())
			return false;
		for (size_t i = 0; i < tags.size(); ++i)
		{
			Object* obj = findTaggedObject(tags[i]);
			if (obj == nullptr || obj->isEffectivelyDead() || obj->testStatus(OBJECT_STATUS_UNDER_CONSTRUCTION))
				return false;
		}
	}

	if (hasKey(m_activeFastForwardSpec, "untilUpgradeComplete"))
	{
		const std::vector<std::string> upgNames = optStringOrArray(m_activeFastForwardSpec, "untilUpgradeComplete");
		Player* local = getLocalPlayer();
		if (upgNames.empty() || local == nullptr || TheUpgradeCenter == nullptr)
			return false;
		for (size_t i = 0; i < upgNames.size(); ++i)
		{
			const UpgradeTemplate* upg = TheUpgradeCenter->findUpgrade(AsciiString(upgNames[i].c_str()));
			if (upg == nullptr)
				return false;
			if (upg->getUpgradeType() == UPGRADE_TYPE_OBJECT)
			{
				bool anyObjectHas = false;
				if (TheGameLogic != nullptr)
				{
					for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
					{
						if (!obj->isEffectivelyDead() && obj->getControllingPlayer() == local && obj->hasUpgrade(upg))
						{
							anyObjectHas = true;
							break;
						}
					}
				}
				if (!anyObjectHas)
					return false;
			}
			else if (!local->hasUpgradeComplete(upg))
			{
				return false;
			}
		}
	}

	if (hasKey(m_activeFastForwardSpec, "untilBridgeSequenceAtLeast"))
	{
		const int seq = optInt(m_activeFastForwardSpec, "untilBridgeSequenceAtLeast", 1);
		if (!TheArchipelagoState || TheArchipelagoState->getLastAppliedReceivedItemSequence() < seq)
			return false;
	}

	if (hasKey(m_activeFastForwardSpec, "untilSpawnedChecksMin"))
	{
		const int minCount = optInt(m_activeFastForwardSpec, "untilSpawnedChecksMin", 1);
		int alive = 0;
		if (TheUnlockableCheckSpawner != nullptr && TheGameLogic != nullptr)
		{
			for (size_t i = 0; i < TheUnlockableCheckSpawner->m_spawnedUnits.size(); ++i)
			{
				Object* o = TheGameLogic->findObjectByID(TheUnlockableCheckSpawner->m_spawnedUnits[i].objectId);
				if (o && !o->isEffectivelyDead())
					++alive;
			}
		}
		if (alive < minCount)
			return false;
	}

	return true;
}

bool APTestFixture::executeSpawnUnitAction(const ArchipelagoJson::JsonValue& action, std::string& detail)
{
	if (TheThingFactory == nullptr || TheGameLogic == nullptr || TheTerrainLogic == nullptr)
	{
		detail = "engine factories unavailable";
		return false;
	}

	const std::string tmplName = optString(action, "template", "");
	const ThingTemplate* tmpl = TheThingFactory->findTemplate(AsciiString(tmplName.c_str()));
	if (tmpl == nullptr)
	{
		detail = "unknown ThingTemplate: " + tmplName;
		return false;
	}

	const std::string ownerStr = toLowerCopy(optString(action, "owner", "local"));
	Player* ownerPlayer = nullptr;
	if (ownerStr == "local")
		ownerPlayer = getLocalPlayer();
	else if (ownerStr == "neutral" && ThePlayerList != nullptr)
		ownerPlayer = ThePlayerList->getNeutralPlayer();
	else
		ownerPlayer = getEnemyChallengePlayer();

	if (ownerPlayer == nullptr || ownerPlayer->getDefaultTeam() == nullptr)
	{
		detail = "owner player/default team unavailable for owner=" + ownerStr;
		return false;
	}

	Team* spawnTeam = ownerPlayer->getDefaultTeam();
	const std::string explicitTeamName = optString(action, "team", "");
	if (!explicitTeamName.empty() && TheTeamFactory != nullptr)
	{
		if (Team* foundTeam = TheTeamFactory->findTeam(AsciiString(explicitTeamName.c_str())))
			spawnTeam = foundTeam;
	}

	Coord3D pos;
	if (!resolvePosition(action.get("pos"), pos, !hasKey(action, "pos")))
	{
		detail = "failed to resolve spawn_unit pos";
		return false;
	}
	pos.z = TheTerrainLogic->getGroundHeight(pos.x, pos.y);

	const int count = std::max(1, optInt(action, "count", 1));
	const Real angle = static_cast<Real>(optDouble(action, "angle", 0.0));
	const std::string tag = optString(action, "tag", "");
	const std::string checkId = optString(action, "checkId", "");
	const std::string riderTemplateName = optString(action, "riderTemplate", "");

	Object* firstCreated = nullptr;
	for (int idx = 0; idx < count; ++idx)
	{
		Object* obj = TheThingFactory->newObject(tmpl, spawnTeam);
		if (obj == nullptr)
		{
			detail = "ThingFactory::newObject failed for " + tmplName;
			return false;
		}

		Coord3D unitPos = pos;
		if (idx > 0)
		{
			const int col = idx / 4;
			const int row = idx % 4;
			const Real yOff = static_cast<Real>((row % 2 == 1 ? 1 : -1) * ((row + 1) / 2) * 38);
			unitPos.x -= static_cast<Real>(col * 42);
			unitPos.y += yOff;
			unitPos.z = TheTerrainLogic->getGroundHeight(unitPos.x, unitPos.y);
		}
		obj->setPosition(&unitPos);
		obj->setOrientation(angle);

		if (obj->isKindOf(KINDOF_STRUCTURE))
		{
			TheAI->pathfinder()->addObjectToPathfindMap(obj);
			ownerPlayer->onStructureCreated(nullptr, obj);
			if (optBool(action, "underConstruction", false))
			{
				obj->setStatus(MAKE_OBJECT_STATUS_MASK(OBJECT_STATUS_UNDER_CONSTRUCTION));
			}
			else
			{
				ownerPlayer->onStructureConstructionComplete(nullptr, obj, FALSE);
			}
			for (BehaviorModule** m = obj->getBehaviorModules(); *m; ++m)
			{
				if (CreateModuleInterface* create = (*m)->getCreate())
					create->onBuildComplete();
			}
		}
		else
		{
			ownerPlayer->onUnitCreated(nullptr, obj);
		}
		obj->handlePartitionCellMaintenance();

		if (!riderTemplateName.empty())
		{
			ContainModuleInterface* contain = obj->getContain();
			const ThingTemplate* riderTmpl = TheThingFactory->findTemplate(AsciiString(riderTemplateName.c_str()));
			if (contain != nullptr && riderTmpl != nullptr && contain->getContainCount() == 0)
			{
				Object* rider = TheThingFactory->newObject(riderTmpl, spawnTeam);
				if (rider != nullptr)
				{
					rider->setPosition(&unitPos);
					contain->addToContain(rider);
				}
			}
		}

		if (hasKey(action, "veterancy") && obj->getExperienceTracker() != nullptr)
		{
			const int vet = std::max(0, std::min(3, optInt(action, "veterancy", 0)));
			obj->getExperienceTracker()->setVeterancyLevel(static_cast<VeterancyLevel>(vet));
		}

		const std::vector<std::string> upgrades = optStringOrArray(action, "upgrades");
		for (size_t u = 0; u < upgrades.size() && TheUpgradeCenter != nullptr; ++u)
		{
			if (const UpgradeTemplate* upg = TheUpgradeCenter->findUpgrade(AsciiString(upgrades[u].c_str())))
			{
				ownerPlayer->addUpgrade(upg, UPGRADE_STATUS_COMPLETE);
				obj->giveUpgrade(upg);
			}
		}

		if (hasKey(action, "hp") && obj->getBodyModule() != nullptr)
		{
			const Real targetHp = static_cast<Real>(std::max(1.0, optDouble(action, "hp", 100.0)));
			const Real curHp = obj->getBodyModule()->getHealth();
			if (targetHp != curHp)
				obj->getBodyModule()->internalChangeHealth(targetHp - curHp);
		}
		else if (hasKey(action, "hpPct") && obj->getBodyModule() != nullptr)
		{
			const Real pct = static_cast<Real>(std::max(0.01, std::min(100.0, optDouble(action, "hpPct", 100.0)))) / 100.0f;
			const Real targetHp = std::max(1.0f, obj->getBodyModule()->getMaxHealth() * pct);
			const Real curHp = obj->getBodyModule()->getHealth();
			obj->getBodyModule()->internalChangeHealth(targetHp - curHp);
		}

		if (!checkId.empty() && idx == 0)
		{
			obj->setArchipelagoCheckId(AsciiString(checkId.c_str()));
			if (TheUnlockableCheckSpawner != nullptr && optBool(action, "registerCheckInMapList", true))
			{
				std::vector<AsciiString>& mapIds = TheUnlockableCheckSpawner->m_currentMapAllCheckIds;
				const AsciiString cid(checkId.c_str());
				if (std::find(mapIds.begin(), mapIds.end(), cid) == mapIds.end())
					mapIds.push_back(cid);
			}
		}

		if (optBool(action, "holdPosition", false))
		{
			if (AIUpdateInterface* ai = obj->getAIUpdateInterface())
				ai->aiIdle(CMD_FROM_AI);
		}

		if (firstCreated == nullptr)
			firstCreated = obj;
	}

	if (hasKey(action, "grantSciencePurchasePoints"))
	{
		if (Player* local = getLocalPlayer())
			local->addSciencePurchasePoints(optInt(action, "grantSciencePurchasePoints", 0));
	}

	if (!tag.empty() && firstCreated != nullptr)
		m_taggedObjects[tag] = firstCreated->getID();

	detail = "spawned " + std::to_string(count) + "x " + tmplName + " (" + ownerStr + ")";
	return true;
}

bool APTestFixture::executeTriggerVictoryAction(const ArchipelagoJson::JsonValue& action, std::string& detail)
{
	if (!m_allowTriggerVictory)
	{
		detail = "trigger_victory refused: scenario did not opt in with \"allowTriggerVictory\": true";
		return false;
	}
	if (TheScriptActions == nullptr)
	{
		detail = "TheScriptActions is null";
		return false;
	}

	const bool quick = optBool(action, "quick", true);
	ScriptActions* concreteActions = static_cast<ScriptActions*>(TheScriptActions);
	if (quick)
		concreteActions->doQuickVictory();
	else
		concreteActions->doVictory();

	detail = quick ? "invoked ScriptActions::doQuickVictory()" : "invoked ScriptActions::doVictory()";
	return true;
}

bool APTestFixture::executeAssertAction(const ArchipelagoJson::JsonValue& action, std::string& detail)
{
	const std::string label = optString(action, "label", "assert");
	std::vector<std::string> failures;

	static const char* const kMetaKeys[] = {
		"type", "atFrame", "label", "recordCashBeforeAs", "recordCashAs", "cashRef"
	};
	static const char* const kPredicateKeys[] = {
		"cashEquals", "cashMin", "cashMax", "cashDeltaEquals",
		"checkComplete", "checkNotComplete", "locationComplete", "locationNotComplete",
		"groupUnlocked", "groupLocked", "templateUnlocked", "templateLocked",
		"upgradeComplete", "upgradeNotComplete", "hasScience", "lacksScience", "sciencePurchasePointsEquals",
		"outboundHasCheck", "outboundHasLocation",
		"spawnedChecksAliveMin", "spawnedChecksAliveEquals", "spawnedCheckSnapshotRestored",
		"tagAlive", "tagDead", "tagUnmanned", "tagConstructed", "tagEmptyContainer", "tagNonEmptyContainer",
		"tagDisabledSubdued", "tagDisabledEmp",
		"checkAlive", "checkAirborne", "checkNotDisabled", "checkChildrenNotDisabled", "damageRatioCheck",
		"specialPowerOnCooldown", "positionRevealed",
		"tagHasUpgrade", "tagLacksUpgrade", "hasRadar", "radarInterferenceActive", "productionDelayActive",
		"localTemplateCountEquals", "templatePurchaseCostEquals", "capturePreparationFramesEquals",
		"workerSupplyBoostEquals", "supplyIncomeMin",
		"tagAttackPriorityEquals", "pdlIgnoresDeadTarget", "dockApproachIgnoresMine",
		"skillPointsMin", "skillPointsEquals", "rankLevelMin",
		"capturedBuildingComplete", "capturedBuildingCountEquals",
		"extraBuildersGrantedEquals", "secondaryIncomeBoostPctEquals", "cooldownReductionPctEquals",
		"specialPowerReloadFramesEquals", "specialPowerModuleState",
		"productionMultiplierEquals", "templateBuildTimeFramesEquals", "jumpCameraGroundHeight",
		"defaultMaxCameraHeightEquals", "maxCameraHeightEquals",
		"viewDefaultHeightAboveGroundEquals", "viewHeightAboveGroundEquals", "viewMaxHeightAboveGroundEquals",
		"lockRefusalsMin", "lockRefusalsEquals", "checkKillsEquals", "checkKillsMin", "bridgeUnlocksMin", "bridgeUnlocksEquals", "isVictorious"
	};

	std::set<std::string> allowedMetaKeys(kMetaKeys, kMetaKeys + (sizeof(kMetaKeys) / sizeof(kMetaKeys[0])));
	std::set<std::string> allowedPredicateKeys(kPredicateKeys, kPredicateKeys + (sizeof(kPredicateKeys) / sizeof(kPredicateKeys[0])));
	int predicateCount = 0;
	for (std::map<std::string, JsonValue>::const_iterator kit = action.objectValue.begin(); kit != action.objectValue.end(); ++kit)
	{
		if (allowedPredicateKeys.find(kit->first) != allowedPredicateKeys.end())
		{
			++predicateCount;
		}
		else if (allowedMetaKeys.find(kit->first) == allowedMetaKeys.end())
		{
			failures.push_back("unknown assert property '" + kit->first + "'");
		}
	}
	if (predicateCount == 0)
	{
		failures.push_back("assert action specified zero assertion predicates");
	}

	Player* local = getLocalPlayer();
	const UnsignedInt currentCash = (local && local->getMoney()) ? local->getMoney()->countMoney() : 0u;

	if (hasKey(action, "cashEquals"))
	{
		const UnsignedInt expected = static_cast<UnsignedInt>(std::max(0, optInt(action, "cashEquals", 0)));
		if (currentCash != expected)
			failures.push_back("cashEquals expected " + std::to_string(expected) + " got " + std::to_string(currentCash));
	}
	if (hasKey(action, "cashMin"))
	{
		const UnsignedInt minCash = static_cast<UnsignedInt>(std::max(0, optInt(action, "cashMin", 0)));
		if (currentCash < minCash)
			failures.push_back("cashMin expected >=" + std::to_string(minCash) + " got " + std::to_string(currentCash));
	}
	if (hasKey(action, "cashMax"))
	{
		const UnsignedInt maxCash = static_cast<UnsignedInt>(std::max(0, optInt(action, "cashMax", 0)));
		if (currentCash > maxCash)
			failures.push_back("cashMax expected <=" + std::to_string(maxCash) + " got " + std::to_string(currentCash));
	}
	if (hasKey(action, "cashDeltaEquals"))
	{
		const std::string refName = optString(action, "cashRef", "default");
		std::map<std::string, UnsignedInt>::const_iterator it = m_namedCashSnapshots.find(refName);
		if (it == m_namedCashSnapshots.end())
		{
			failures.push_back("cashDeltaEquals missing cashRef snapshot '" + refName + "'");
		}
		else
		{
			const int actualDelta = static_cast<int>(currentCash) - static_cast<int>(it->second);
			const int expectedDelta = optInt(action, "cashDeltaEquals", 0);
			if (actualDelta != expectedDelta)
			{
				failures.push_back("cashDeltaEquals(ref=" + refName + ") expected "
					+ std::to_string(expectedDelta) + " got " + std::to_string(actualDelta)
					+ " (before=" + std::to_string(it->second) + ", now=" + std::to_string(currentCash) + ")");
			}
		}
	}

	if (hasKey(action, "checkComplete"))
	{
		const std::vector<std::string> checks = optStringOrArray(action, "checkComplete");
		for (size_t i = 0; i < checks.size(); ++i)
		{
			if (!TheArchipelagoState || !TheArchipelagoState->isCheckComplete(AsciiString(checks[i].c_str())))
				failures.push_back("expected checkComplete: " + checks[i]);
		}
	}
	if (hasKey(action, "checkNotComplete"))
	{
		const std::vector<std::string> checks = optStringOrArray(action, "checkNotComplete");
		for (size_t i = 0; i < checks.size(); ++i)
		{
			if (TheArchipelagoState && TheArchipelagoState->isCheckComplete(AsciiString(checks[i].c_str())))
				failures.push_back("expected checkNotComplete: " + checks[i]);
		}
	}
	if (hasKey(action, "locationComplete"))
	{
		const std::vector<int> locs = optIntOrArray(action, "locationComplete");
		for (size_t i = 0; i < locs.size(); ++i)
		{
			if (!TheArchipelagoState || !TheArchipelagoState->isLocationComplete(locs[i]))
				failures.push_back("expected locationComplete: " + std::to_string(locs[i]));
		}
	}
	if (hasKey(action, "locationNotComplete"))
	{
		const std::vector<int> locs = optIntOrArray(action, "locationNotComplete");
		for (size_t i = 0; i < locs.size(); ++i)
		{
			if (TheArchipelagoState && TheArchipelagoState->isLocationComplete(locs[i]))
				failures.push_back("expected locationNotComplete: " + std::to_string(locs[i]));
		}
	}

	if (hasKey(action, "groupUnlocked"))
	{
		const std::vector<std::string> groups = optStringOrArray(action, "groupUnlocked");
		for (size_t i = 0; i < groups.size(); ++i)
		{
			if (!TheArchipelagoState || !TheArchipelagoState->isGroupUnlocked(AsciiString(groups[i].c_str())))
				failures.push_back("expected groupUnlocked: " + groups[i]);
		}
	}
	if (hasKey(action, "groupLocked"))
	{
		const std::vector<std::string> groups = optStringOrArray(action, "groupLocked");
		for (size_t i = 0; i < groups.size(); ++i)
		{
			if (TheArchipelagoState && TheArchipelagoState->isGroupUnlocked(AsciiString(groups[i].c_str())))
				failures.push_back("expected groupLocked: " + groups[i]);
		}
	}

	if (hasKey(action, "templateUnlocked") && TheThingFactory != nullptr)
	{
		const std::vector<std::string> tmpls = optStringOrArray(action, "templateUnlocked");
		for (size_t i = 0; i < tmpls.size(); ++i)
		{
			const ThingTemplate* t = TheThingFactory->findTemplate(AsciiString(tmpls[i].c_str()));
			if (!t || !TheArchipelagoState || !TheArchipelagoState->isTemplateUnlocked(t))
				failures.push_back("expected templateUnlocked: " + tmpls[i]);
		}
	}
	if (hasKey(action, "templateLocked") && TheThingFactory != nullptr)
	{
		const std::vector<std::string> tmpls = optStringOrArray(action, "templateLocked");
		for (size_t i = 0; i < tmpls.size(); ++i)
		{
			const ThingTemplate* t = TheThingFactory->findTemplate(AsciiString(tmpls[i].c_str()));
			if (!t || (TheArchipelagoState && TheArchipelagoState->isTemplateUnlocked(t)))
				failures.push_back("expected templateLocked: " + tmpls[i]);
		}
	}

	auto playerOrObjectHasUpgrade = [&](const UpgradeTemplate* upg) -> bool {
		if (upg == nullptr || local == nullptr)
			return false;
		if (upg->getUpgradeType() == UPGRADE_TYPE_OBJECT)
		{
			if (TheGameLogic != nullptr)
			{
				for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
				{
					if (!obj->isEffectivelyDead() && obj->getControllingPlayer() == local && obj->hasUpgrade(upg))
						return true;
				}
			}
			return false;
		}
		return local->hasUpgradeComplete(upg) == TRUE;
	};

	if (hasKey(action, "upgradeComplete"))
	{
		const std::vector<std::string> upgNames = optStringOrArray(action, "upgradeComplete");
		for (size_t i = 0; i < upgNames.size(); ++i)
		{
			const UpgradeTemplate* upg = TheUpgradeCenter ? TheUpgradeCenter->findUpgrade(AsciiString(upgNames[i].c_str())) : nullptr;
			if (!upg || !playerOrObjectHasUpgrade(upg))
				failures.push_back("expected upgradeComplete: " + upgNames[i]);
		}
	}
	if (hasKey(action, "upgradeNotComplete"))
	{
		const std::vector<std::string> upgNames = optStringOrArray(action, "upgradeNotComplete");
		for (size_t i = 0; i < upgNames.size(); ++i)
		{
			const UpgradeTemplate* upg = TheUpgradeCenter ? TheUpgradeCenter->findUpgrade(AsciiString(upgNames[i].c_str())) : nullptr;
			if (!upg || playerOrObjectHasUpgrade(upg))
				failures.push_back("expected upgradeNotComplete: " + upgNames[i]);
		}
	}
	if (hasKey(action, "hasScience"))
	{
		const std::vector<std::string> sciNames = optStringOrArray(action, "hasScience");
		for (size_t i = 0; i < sciNames.size(); ++i)
		{
			const ScienceType st = TheScienceStore ? TheScienceStore->getScienceFromInternalName(AsciiString(sciNames[i].c_str())) : SCIENCE_INVALID;
			if (st == SCIENCE_INVALID || local == nullptr || !local->hasScience(st))
				failures.push_back("expected hasScience: " + sciNames[i]);
		}
	}
	if (hasKey(action, "lacksScience"))
	{
		const std::vector<std::string> sciNames = optStringOrArray(action, "lacksScience");
		for (size_t i = 0; i < sciNames.size(); ++i)
		{
			const ScienceType st = TheScienceStore ? TheScienceStore->getScienceFromInternalName(AsciiString(sciNames[i].c_str())) : SCIENCE_INVALID;
			if (st == SCIENCE_INVALID || (local != nullptr && local->hasScience(st)))
				failures.push_back("expected lacksScience: " + sciNames[i]);
		}
	}
	if (hasKey(action, "sciencePurchasePointsEquals"))
	{
		const int expectedPts = optInt(action, "sciencePurchasePointsEquals", 0);
		const int actualPts = local ? local->getSciencePurchasePoints() : 0;
		if (actualPts != expectedPts)
			failures.push_back("sciencePurchasePointsEquals expected " + std::to_string(expectedPts) + " got " + std::to_string(actualPts));
	}

	if (hasKey(action, "outboundHasCheck") || hasKey(action, "outboundHasLocation"))
	{
		std::string outboundText, parseErr;
		JsonValue outboundDoc;
		const std::string outPath = TheArchipelagoState ? TheArchipelagoState->getBridgeOutboundFilePath().str() : "";
		if (outPath.empty() || !readEntireTextFile(outPath, outboundText) || !JsonParser(outboundText).parse(outboundDoc, parseErr))
		{
			failures.push_back("failed to read/parse Bridge-Outbound.json at " + outPath + ": " + parseErr);
		}
		else
		{
			const std::vector<std::string> wantChecks = optStringOrArray(action, "outboundHasCheck");
			const JsonValue* checksArr = outboundDoc.get("completedChecks");
			for (size_t i = 0; i < wantChecks.size(); ++i)
			{
				bool found = false;
				if (checksArr && checksArr->type == JsonValue::JSON_ARRAY)
				{
					for (size_t j = 0; j < checksArr->arrayValue.size(); ++j)
					{
						if (checksArr->arrayValue[j].type == JsonValue::JSON_STRING
							&& checksArr->arrayValue[j].stringValue == wantChecks[i])
						{
							found = true;
							break;
						}
					}
				}
				if (!found)
					failures.push_back("Bridge-Outbound.json missing completedCheck: " + wantChecks[i]);
			}

			const std::vector<int> wantLocs = optIntOrArray(action, "outboundHasLocation");
			const JsonValue* locsArr = outboundDoc.get("completedLocations");
			for (size_t i = 0; i < wantLocs.size(); ++i)
			{
				bool found = false;
				if (locsArr && locsArr->type == JsonValue::JSON_ARRAY)
				{
					for (size_t j = 0; j < locsArr->arrayValue.size(); ++j)
					{
						if (locsArr->arrayValue[j].type == JsonValue::JSON_NUMBER
							&& static_cast<int>(locsArr->arrayValue[j].numberValue) == wantLocs[i])
						{
							found = true;
							break;
						}
					}
				}
				if (!found)
					failures.push_back("Bridge-Outbound.json missing completedLocation: " + std::to_string(wantLocs[i]));
			}
		}
	}

	if (hasKey(action, "spawnedChecksAliveMin") || hasKey(action, "spawnedChecksAliveEquals"))
	{
		int alive = 0;
		if (TheUnlockableCheckSpawner != nullptr && TheGameLogic != nullptr)
		{
			for (size_t i = 0; i < TheUnlockableCheckSpawner->m_spawnedUnits.size(); ++i)
			{
				Object* o = TheGameLogic->findObjectByID(TheUnlockableCheckSpawner->m_spawnedUnits[i].objectId);
				if (o && !o->isEffectivelyDead())
					++alive;
			}
		}
		if (hasKey(action, "spawnedChecksAliveMin"))
		{
			const int minAlive = optInt(action, "spawnedChecksAliveMin", 0);
			if (alive < minAlive)
				failures.push_back("spawnedChecksAliveMin expected >=" + std::to_string(minAlive) + " got " + std::to_string(alive));
		}
		if (hasKey(action, "spawnedChecksAliveEquals"))
		{
			const int eqAlive = optInt(action, "spawnedChecksAliveEquals", 0);
			if (alive != eqAlive)
				failures.push_back("spawnedChecksAliveEquals expected " + std::to_string(eqAlive) + " got " + std::to_string(alive));
		}
	}

	if (optBool(action, "spawnedCheckSnapshotRestored", false))
	{
		if (!m_lastSaveLoadVerified || m_saveCount == 0 || m_loadCount == 0)
			failures.push_back("spawnedCheckSnapshotRestored was not verified by save_load");
	}

	if (hasKey(action, "tagAlive"))
	{
		const std::vector<std::string> tags = optStringOrArray(action, "tagAlive");
		for (size_t i = 0; i < tags.size(); ++i)
		{
			Object* o = findTaggedObject(tags[i]);
			if (o == nullptr || o->isEffectivelyDead())
				failures.push_back("expected tagAlive: " + tags[i]);
		}
	}
	if (hasKey(action, "tagDead"))
	{
		const std::vector<std::string> tags = optStringOrArray(action, "tagDead");
		for (size_t i = 0; i < tags.size(); ++i)
		{
			Object* o = findTaggedObject(tags[i]);
			if (o != nullptr && !o->isEffectivelyDead())
				failures.push_back("expected tagDead: " + tags[i]);
		}
	}
	if (hasKey(action, "tagUnmanned"))
	{
		const std::vector<std::string> tags = optStringOrArray(action, "tagUnmanned");
		for (size_t i = 0; i < tags.size(); ++i)
		{
			Object* o = findTaggedObject(tags[i]);
			if (o == nullptr || !o->isDisabledByType(DISABLED_UNMANNED))
				failures.push_back("expected tagUnmanned (DISABLED_UNMANNED): " + tags[i]);
		}
	}
	if (hasKey(action, "tagDisabledSubdued"))
	{
		const std::vector<std::string> tags = optStringOrArray(action, "tagDisabledSubdued");
		for (size_t i = 0; i < tags.size(); ++i)
		{
			Object* o = findTaggedObject(tags[i]);
			if (o == nullptr || !o->isDisabledByType(DISABLED_SUBDUED))
				failures.push_back("expected tagDisabledSubdued (DISABLED_SUBDUED): " + tags[i]);
		}
	}
	if (hasKey(action, "tagDisabledEmp"))
	{
		const std::vector<std::string> tags = optStringOrArray(action, "tagDisabledEmp");
		for (size_t i = 0; i < tags.size(); ++i)
		{
			Object* o = findTaggedObject(tags[i]);
			if (o == nullptr || !o->isDisabledByType(DISABLED_EMP))
				failures.push_back("expected tagDisabledEmp (DISABLED_EMP): " + tags[i]);
		}
	}
	auto findAliveCheckRoot = [&](const std::string& cid) -> Object* {
		if (TheGameLogic == nullptr)
			return nullptr;
		for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
		{
			if (!obj->isEffectivelyDead() && obj->getArchipelagoCheckId().compareNoCase(cid.c_str()) == 0)
				return obj;
		}
		return nullptr;
	};
	auto checkObjectNotCombatDisabled = [&](Object* o, const std::string& desc) {
		if (o->isDisabledByType(DISABLED_EMP))
			failures.push_back(desc + " was DISABLED_EMP");
		if (o->isDisabledByType(DISABLED_SUBDUED))
			failures.push_back(desc + " was DISABLED_SUBDUED");
		if (o->isDisabledByType(DISABLED_HACKED))
			failures.push_back(desc + " was DISABLED_HACKED");
		if (o->isDisabledByType(DISABLED_PARALYZED))
			failures.push_back(desc + " was DISABLED_PARALYZED");
		if (!o->isKindOf(KINDOF_DRONE) && o->isDisabledByType(DISABLED_UNMANNED))
			failures.push_back(desc + " was DISABLED_UNMANNED");
		BodyModuleInterface* body = o->getBodyModule();
		if (body != nullptr && body->hasAnySubdualDamage())
			failures.push_back(desc + " accumulated subdual damage");
	};
	if (hasKey(action, "checkAlive"))
	{
		const std::vector<std::string> cids = optStringOrArray(action, "checkAlive");
		for (size_t i = 0; i < cids.size(); ++i)
		{
			if (findAliveCheckRoot(cids[i]) == nullptr)
				failures.push_back("expected checkAlive: " + cids[i]);
		}
	}
	if (hasKey(action, "checkAirborne"))
	{
		const std::vector<std::string> cids = optStringOrArray(action, "checkAirborne");
		for (size_t i = 0; i < cids.size(); ++i)
		{
			Object* o = findAliveCheckRoot(cids[i]);
			if (o == nullptr || !o->isAirborneTarget())
				failures.push_back("expected checkAirborne: " + cids[i]);
		}
	}
	if (hasKey(action, "checkNotDisabled"))
	{
		const std::vector<std::string> cids = optStringOrArray(action, "checkNotDisabled");
		for (size_t i = 0; i < cids.size(); ++i)
		{
			Object* o = findAliveCheckRoot(cids[i]);
			if (o == nullptr)
				failures.push_back("expected alive checkNotDisabled: " + cids[i]);
			else
				checkObjectNotCombatDisabled(o, "check " + cids[i]);
		}
	}
	if (hasKey(action, "checkChildrenNotDisabled"))
	{
		const std::vector<std::string> cids = optStringOrArray(action, "checkChildrenNotDisabled");
		for (size_t i = 0; i < cids.size(); ++i)
		{
			int childCount = 0;
			if (TheGameLogic != nullptr)
			{
				for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
				{
					if (obj->isEffectivelyDead() || obj->isKindOf(KINDOF_PROJECTILE))
						continue;
					const bool isCombatChild = obj->isKindOf(KINDOF_INFANTRY)
						|| obj->isKindOf(KINDOF_VEHICLE)
						|| obj->isKindOf(KINDOF_AIRCRAFT)
						|| obj->isKindOf(KINDOF_MOB_NEXUS)
						|| obj->isKindOf(KINDOF_DRONE);
					if (!isCombatChild)
						continue;
					if (obj->getAPCampRoot().compareNoCase(cids[i].c_str()) == 0
						&& obj->getArchipelagoCheckId().compareNoCase(cids[i].c_str()) != 0)
					{
						++childCount;
						checkObjectNotCombatDisabled(obj, "camp child of " + cids[i] + " (" + std::string(obj->getTemplate() ? obj->getTemplate()->getName().str() : "?") + ")");
					}
				}
			}
			if (childCount == 0)
				failures.push_back("expected >= 1 living camp child for checkChildrenNotDisabled: " + cids[i]);
		}
	}
	if (hasKey(action, "damageRatioCheck"))
	{
		const JsonValue* dr = action.get("damageRatioCheck");
		if (dr == nullptr || dr->type != JsonValue::JSON_OBJECT)
		{
			failures.push_back("damageRatioCheck must be a JSON object");
		}
		else
		{
			auto tagDamageTaken = [&](const std::string& tname, Real& outDmg) -> bool {
				Object* o = findTaggedObject(tname);
				if (o == nullptr || o->getBodyModule() == nullptr)
					return false;
				outDmg = o->getBodyModule()->getMaxHealth() - o->getBodyModule()->getHealth();
				return outDmg > 0.0f;
			};
			Real campDefDmg = 0.0f, campCtrlDmg = 0.0f, normDefDmg = 0.0f, normCtrlDmg = 0.0f;
			const bool okCD = tagDamageTaken(optString(*dr, "campDefenseTag", ""), campDefDmg);
			const bool okCC = tagDamageTaken(optString(*dr, "campControlTag", ""), campCtrlDmg);
			const bool okND = tagDamageTaken(optString(*dr, "normalDefenseTag", ""), normDefDmg);
			const bool okNC = tagDamageTaken(optString(*dr, "normalControlTag", ""), normCtrlDmg);
			if (!okCD || !okCC || !okND || !okNC)
			{
				failures.push_back("damageRatioCheck missing nonzero damage (cd=" + std::to_string(campDefDmg)
					+ ", cc=" + std::to_string(campCtrlDmg) + ", nd=" + std::to_string(normDefDmg)
					+ ", nc=" + std::to_string(normCtrlDmg) + ")");
			}
			else
			{
				const double campRatio = static_cast<double>(campDefDmg) / static_cast<double>(campCtrlDmg);
				const double normRatio = static_cast<double>(normDefDmg) / static_cast<double>(normCtrlDmg);
				const double effectiveMult = campRatio / normRatio;
				const double expected = optDouble(*dr, "expectedRatio", 3.5);
				const double tol = optDouble(*dr, "tolerance", 0.05);
				if (std::fabs(effectiveMult - expected) > tol)
				{
					failures.push_back("damageRatioCheck expected " + std::to_string(expected) + " +/- " + std::to_string(tol)
						+ " got " + std::to_string(effectiveMult) + " (cd=" + std::to_string(campDefDmg)
						+ ", cc=" + std::to_string(campCtrlDmg) + ", nd=" + std::to_string(normDefDmg)
						+ ", nc=" + std::to_string(normCtrlDmg) + ")");
				}
			}
		}
	}
	if (hasKey(action, "tagConstructed"))
	{
		const std::vector<std::string> tags = optStringOrArray(action, "tagConstructed");
		for (size_t i = 0; i < tags.size(); ++i)
		{
			Object* o = findTaggedObject(tags[i]);
			if (o == nullptr || o->isEffectivelyDead() || o->testStatus(OBJECT_STATUS_UNDER_CONSTRUCTION))
				failures.push_back("expected tagConstructed (alive & construction complete): " + tags[i]);
		}
	}
	if (hasKey(action, "tagEmptyContainer"))
	{
		const std::vector<std::string> tags = optStringOrArray(action, "tagEmptyContainer");
		for (size_t i = 0; i < tags.size(); ++i)
		{
			Object* o = findTaggedObject(tags[i]);
			ContainModuleInterface* contain = (o != nullptr && !o->isEffectivelyDead()) ? o->getContain() : nullptr;
			if (contain == nullptr || contain->getContainCount() != 0)
				failures.push_back("expected tagEmptyContainer: " + tags[i]);
		}
	}
	if (hasKey(action, "tagNonEmptyContainer"))
	{
		const std::vector<std::string> tags = optStringOrArray(action, "tagNonEmptyContainer");
		for (size_t i = 0; i < tags.size(); ++i)
		{
			Object* o = findTaggedObject(tags[i]);
			ContainModuleInterface* contain = (o != nullptr && !o->isEffectivelyDead()) ? o->getContain() : nullptr;
			if (contain == nullptr || contain->getContainCount() <= 0)
				failures.push_back("expected tagNonEmptyContainer: " + tags[i]);
		}
	}
	if (hasKey(action, "specialPowerOnCooldown"))
	{
		const std::vector<std::string> spNames = optStringOrArray(action, "specialPowerOnCooldown");
		for (size_t i = 0; i < spNames.size(); ++i)
		{
			const SpecialPowerTemplate* spTmpl = TheSpecialPowerStore
				? TheSpecialPowerStore->findSpecialPowerTemplate(AsciiString(spNames[i].c_str()))
				: nullptr;
			bool foundOnCooldown = false;
			if (spTmpl != nullptr && TheGameLogic != nullptr && local != nullptr)
			{
				for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
				{
					if (obj->isEffectivelyDead() || obj->getControllingPlayer() != local)
						continue;
					SpecialPowerModuleInterface* mod = obj->getSpecialPowerModule(spTmpl);
					if (mod != nullptr && !mod->isReady())
					{
						foundOnCooldown = true;
						break;
					}
				}
			}
			if (!foundOnCooldown)
				failures.push_back("expected specialPowerOnCooldown: " + spNames[i]);
		}
	}
	if (hasKey(action, "positionRevealed"))
	{
		Coord3D checkPos;
		if (!resolvePosition(action.get("positionRevealed"), checkPos, false))
		{
			failures.push_back("positionRevealed failed to resolve coordinate");
		}
		else if (local == nullptr || ThePartitionManager == nullptr
			|| ThePartitionManager->getShroudStatusForPlayer(local->getPlayerIndex(), &checkPos) != CELLSHROUD_CLEAR)
		{
			failures.push_back("expected positionRevealed to have CELLSHROUD_CLEAR");
		}
	}

	if (hasKey(action, "lockRefusalsMin"))
	{
		const int minRef = optInt(action, "lockRefusalsMin", 1);
		if (m_lockRefusalCount < minRef)
			failures.push_back("lockRefusalsMin expected >=" + std::to_string(minRef) + " got " + std::to_string(m_lockRefusalCount));
	}
	if (hasKey(action, "lockRefusalsEquals"))
	{
		const int eqRef = optInt(action, "lockRefusalsEquals", 0);
		if (m_lockRefusalCount != eqRef)
			failures.push_back("lockRefusalsEquals expected " + std::to_string(eqRef) + " got " + std::to_string(m_lockRefusalCount));
	}
	if (hasKey(action, "checkKillsEquals"))
	{
		const int eqKills = optInt(action, "checkKillsEquals", 0);
		if (m_checkKillCount != eqKills)
			failures.push_back("checkKillsEquals expected " + std::to_string(eqKills) + " got " + std::to_string(m_checkKillCount));
	}
	if (hasKey(action, "checkKillsMin"))
	{
		const int minKills = optInt(action, "checkKillsMin", 1);
		if (m_checkKillCount < minKills)
			failures.push_back("checkKillsMin expected >=" + std::to_string(minKills) + " got " + std::to_string(m_checkKillCount));
	}
	if (hasKey(action, "bridgeUnlocksMin"))
	{
		const int minUnlocks = optInt(action, "bridgeUnlocksMin", 1);
		if (m_bridgeUnlockCount < minUnlocks)
			failures.push_back("bridgeUnlocksMin expected >=" + std::to_string(minUnlocks) + " got " + std::to_string(m_bridgeUnlockCount));
	}
	if (hasKey(action, "bridgeUnlocksEquals"))
	{
		const int eqUnlocks = optInt(action, "bridgeUnlocksEquals", 0);
		if (m_bridgeUnlockCount != eqUnlocks)
			failures.push_back("bridgeUnlocksEquals expected " + std::to_string(eqUnlocks) + " got " + std::to_string(m_bridgeUnlockCount));
	}
	if (hasKey(action, "tagHasUpgrade"))
	{
		const JsonValue* node = action.get("tagHasUpgrade");
		std::vector<const JsonValue*> specs;
		if (node->type == JsonValue::JSON_OBJECT)
			specs.push_back(node);
		else if (node->type == JsonValue::JSON_ARRAY)
			for (size_t i = 0; i < node->arrayValue.size(); ++i)
				specs.push_back(&node->arrayValue[i]);
		for (size_t i = 0; i < specs.size(); ++i)
		{
			const std::string tag = optString(*specs[i], "tag", "");
			const std::string upgName = optString(*specs[i], "upgrade", "");
			Object* o = findTaggedObject(tag);
			const UpgradeTemplate* upg = TheUpgradeCenter ? TheUpgradeCenter->findUpgrade(AsciiString(upgName.c_str())) : nullptr;
			if (o == nullptr || o->isEffectivelyDead())
				failures.push_back("tagHasUpgrade tag '" + tag + "' not alive");
			else if (upg == nullptr)
				failures.push_back("tagHasUpgrade unknown upgrade '" + upgName + "'");
			else if (!o->hasUpgrade(upg))
				failures.push_back("tagHasUpgrade '" + tag + "' lacks upgrade '" + upgName + "'");
		}
	}
	if (hasKey(action, "tagLacksUpgrade"))
	{
		const JsonValue* node = action.get("tagLacksUpgrade");
		std::vector<const JsonValue*> specs;
		if (node->type == JsonValue::JSON_OBJECT)
			specs.push_back(node);
		else if (node->type == JsonValue::JSON_ARRAY)
			for (size_t i = 0; i < node->arrayValue.size(); ++i)
				specs.push_back(&node->arrayValue[i]);
		for (size_t i = 0; i < specs.size(); ++i)
		{
			const std::string tag = optString(*specs[i], "tag", "");
			const std::string upgName = optString(*specs[i], "upgrade", "");
			Object* o = findTaggedObject(tag);
			const UpgradeTemplate* upg = TheUpgradeCenter ? TheUpgradeCenter->findUpgrade(AsciiString(upgName.c_str())) : nullptr;
			if (o == nullptr || o->isEffectivelyDead())
				failures.push_back("tagLacksUpgrade tag '" + tag + "' not alive");
			else if (upg == nullptr)
				failures.push_back("tagLacksUpgrade unknown upgrade '" + upgName + "'");
			else if (o->hasUpgrade(upg))
				failures.push_back("tagLacksUpgrade '" + tag + "' unexpectedly has upgrade '" + upgName + "'");
		}
	}
	if (hasKey(action, "hasRadar"))
	{
		const bool want = optBool(action, "hasRadar", true);
		const bool got = (local != nullptr && local->hasRadar() == TRUE);
		if (got != want)
			failures.push_back(std::string("hasRadar expected ") + (want ? "true" : "false") + " got " + (got ? "true" : "false"));
	}
	if (hasKey(action, "radarInterferenceActive"))
	{
		const bool want = optBool(action, "radarInterferenceActive", true);
		const bool got = (TheArchipelagoState != nullptr && local != nullptr && TheArchipelagoState->isRadarInterferenceActive(local) == TRUE);
		if (got != want)
			failures.push_back(std::string("radarInterferenceActive expected ") + (want ? "true" : "false") + " got " + (got ? "true" : "false"));
	}
	if (hasKey(action, "productionDelayActive"))
	{
		const bool want = optBool(action, "productionDelayActive", true);
		const bool got = (TheArchipelagoState != nullptr && local != nullptr && TheArchipelagoState->isProductionDelayTrapActive(local) == TRUE);
		if (got != want)
			failures.push_back(std::string("productionDelayActive expected ") + (want ? "true" : "false") + " got " + (got ? "true" : "false"));
	}
	if (hasKey(action, "localTemplateCountEquals") && TheGameLogic != nullptr && local != nullptr)
	{
		const JsonValue* mapNode = action.get("localTemplateCountEquals");
		if (mapNode->type == JsonValue::JSON_OBJECT)
		{
			for (auto it = mapNode->objectValue.begin(); it != mapNode->objectValue.end(); ++it)
			{
				const std::string wantTmpl = it->first;
				const int wantCount = (it->second.type == JsonValue::JSON_NUMBER) ? static_cast<int>(it->second.numberValue) : 0;
				int gotCount = 0;
				for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
				{
					if (obj->isEffectivelyDead() || obj->getControllingPlayer() != local || obj->getTemplate() == nullptr)
						continue;
					if (obj->getTemplate()->getName().compareNoCase(wantTmpl.c_str()) == 0)
						++gotCount;
				}
				if (gotCount != wantCount)
					failures.push_back("localTemplateCountEquals '" + wantTmpl + "' expected " + std::to_string(wantCount) + " got " + std::to_string(gotCount));
			}
		}
	}
	if (hasKey(action, "templatePurchaseCostEquals") && TheThingFactory != nullptr && local != nullptr)
	{
		const JsonValue* mapNode = action.get("templatePurchaseCostEquals");
		if (mapNode->type == JsonValue::JSON_OBJECT)
		{
			for (auto it = mapNode->objectValue.begin(); it != mapNode->objectValue.end(); ++it)
			{
				const std::string tmplName = it->first;
				const int wantCost = (it->second.type == JsonValue::JSON_NUMBER) ? static_cast<int>(it->second.numberValue) : 0;
				const ThingTemplate* t = TheThingFactory->findTemplate(AsciiString(tmplName.c_str()));
				if (t == nullptr)
					failures.push_back("templatePurchaseCostEquals unknown template '" + tmplName + "'");
				else
				{
					const int gotCost = t->calcPurchaseCostToBuild(local);
					if (gotCost != wantCost)
						failures.push_back("templatePurchaseCostEquals '" + tmplName + "' expected " + std::to_string(wantCost) + " got " + std::to_string(gotCost));
				}
			}
		}
	}
	if (hasKey(action, "capturePreparationFramesEquals"))
	{
		const JsonValue* spec = action.get("capturePreparationFramesEquals");
		if (spec->type == JsonValue::JSON_OBJECT)
		{
			const std::string tag = optString(*spec, "tag", "");
			const UnsignedInt nativeFrames = static_cast<UnsignedInt>(std::max(0, optInt(*spec, "nativeFrames", 300)));
			const UnsignedInt wantFrames = static_cast<UnsignedInt>(std::max(0, optInt(*spec, "expectedFrames", 300)));
			Object* o = findTaggedObject(tag);
			if (o == nullptr || o->isEffectivelyDead())
				failures.push_back("capturePreparationFramesEquals tag '" + tag + "' not alive");
			else if (TheArchipelagoState == nullptr)
				failures.push_back("capturePreparationFramesEquals TheArchipelagoState is null");
			else
			{
				const UnsignedInt gotFrames = TheArchipelagoState->getCapturePreparationFrames(o, SPECIAL_INFANTRY_CAPTURE_BUILDING, nativeFrames);
				if (gotFrames != wantFrames)
					failures.push_back("capturePreparationFramesEquals '" + tag + "' expected " + std::to_string(wantFrames) + " got " + std::to_string(gotFrames));
			}
		}
	}
	if (hasKey(action, "workerSupplyBoostEquals"))
	{
		const JsonValue* spec = action.get("workerSupplyBoostEquals");
		if (spec->type == JsonValue::JSON_OBJECT)
		{
			const std::string tag = optString(*spec, "tag", "");
			const int wantBoost = optInt(*spec, "expectedBoost", 0);
			Object* o = findTaggedObject(tag);
			AIUpdateInterface* ai = o ? o->getAIUpdateInterface() : nullptr;
			SupplyTruckAIInterface* st = ai ? ai->getSupplyTruckAIInterface() : nullptr;
			if (o == nullptr || o->isEffectivelyDead())
				failures.push_back("workerSupplyBoostEquals tag '" + tag + "' not alive");
			else if (st == nullptr)
				failures.push_back("workerSupplyBoostEquals tag '" + tag + "' lacks SupplyTruckAIInterface");
			else
			{
				const int gotBoost = st->getUpgradedSupplyBoost();
				if (gotBoost != wantBoost)
					failures.push_back("workerSupplyBoostEquals '" + tag + "' expected " + std::to_string(wantBoost) + " got " + std::to_string(gotBoost));
			}
		}
	}
	if (hasKey(action, "supplyIncomeMin"))
	{
		const int minIncome = optInt(action, "supplyIncomeMin", 1);
		const int gotIncome = (local && local->getScoreKeeper()) ? local->getScoreKeeper()->getTotalMoneyEarned() : 0;
		if (gotIncome < minIncome)
			failures.push_back("supplyIncomeMin expected >=" + std::to_string(minIncome) + " got " + std::to_string(gotIncome));
	}
	if (hasKey(action, "tagAttackPriorityEquals"))
	{
		const JsonValue* spec = action.get("tagAttackPriorityEquals");
		if (spec == nullptr || spec->type != JsonValue::JSON_OBJECT)
		{
			failures.push_back("tagAttackPriorityEquals must be a JSON object");
		}
		else
		{
			const std::string tag = optString(*spec, "tag", "");
			const std::string wantName = optString(*spec, "name", "");
			Object* o = findTaggedObject(tag);
			AIUpdateInterface* ai = o ? o->getAIUpdateInterface() : nullptr;
			if (o == nullptr || o->isEffectivelyDead())
				failures.push_back("tagAttackPriorityEquals tag '" + tag + "' not alive");
			else if (ai == nullptr)
				failures.push_back("tagAttackPriorityEquals tag '" + tag + "' lacks AIUpdateInterface");
			else
			{
				const AttackPriorityInfo* info = ai->getAttackInfo();
				if (info == nullptr)
					failures.push_back("tagAttackPriorityEquals '" + tag + "' expected '" + wantName + "' got <null>");
				else if (info->getName().compareNoCase(wantName.c_str()) != 0)
					failures.push_back("tagAttackPriorityEquals '" + tag + "' expected '" + wantName + "' got '" + std::string(info->getName().str()) + "'");
			}
		}
	}
	if (hasKey(action, "pdlIgnoresDeadTarget"))
	{
		const JsonValue* spec = action.get("pdlIgnoresDeadTarget");
		if (spec == nullptr || spec->type != JsonValue::JSON_OBJECT)
		{
			failures.push_back("pdlIgnoresDeadTarget must be a JSON object");
		}
		else
		{
			const std::string pdlTag = optString(*spec, "pdlTag", "");
			const std::string targetTag = optString(*spec, "targetTag", "");
			const bool expectTargeted = optBool(*spec, "expectTargeted", false);
			const bool requireTargetDead = optBool(*spec, "requireTargetDead", !expectTargeted);
			Object* pdlObj = findTaggedObject(pdlTag);
			Object* targetObj = findTaggedObject(targetTag);
			if (pdlObj == nullptr || pdlObj->isEffectivelyDead())
			{
				failures.push_back("pdlIgnoresDeadTarget pdlTag '" + pdlTag + "' not alive");
			}
			else if (targetObj == nullptr)
			{
				failures.push_back("pdlIgnoresDeadTarget targetTag '" + targetTag + "' not found");
			}
			else
			{
				if (requireTargetDead && !targetObj->isEffectivelyDead())
					failures.push_back("pdlIgnoresDeadTarget targetTag '" + targetTag + "' expected dead");
				PointDefenseLaserUpdate* pdlMod = nullptr;
				static const NameKeyType kPdlKey = NAMEKEY("PointDefenseLaserUpdate");
				for (BehaviorModule** m = pdlObj->getBehaviorModules(); m != nullptr && *m != nullptr; ++m)
				{
					if ((*m)->getModuleNameKey() == kPdlKey)
					{
						pdlMod = static_cast<PointDefenseLaserUpdate*>(*m);
						break;
					}
				}
				if (pdlMod == nullptr)
				{
					failures.push_back("pdlIgnoresDeadTarget pdlTag '" + pdlTag + "' lacks PointDefenseLaserUpdate");
				}
				else
				{
					Object* scanned = pdlMod->scanClosestTarget();
					const bool gotTargeted = (scanned == targetObj);
					if (gotTargeted != expectTargeted)
					{
						failures.push_back(
							"pdlIgnoresDeadTarget pdlTag='" + pdlTag + "' targetTag='" + targetTag
							+ "' expected targeted=" + (expectTargeted ? "true" : "false")
							+ " got " + (gotTargeted ? "true" : "false")
							+ " (targetDead=" + (targetObj->isEffectivelyDead() ? "true" : "false") + ")"
						);
					}
				}
			}
		}
	}
	if (hasKey(action, "dockApproachIgnoresMine"))
	{
		const JsonValue* spec = action.get("dockApproachIgnoresMine");
		if (spec == nullptr || spec->type != JsonValue::JSON_OBJECT)
		{
			failures.push_back("dockApproachIgnoresMine must be a JSON object");
		}
		else if (ThePartitionManager == nullptr)
		{
			failures.push_back("dockApproachIgnoresMine ThePartitionManager is null");
		}
		else
		{
			const std::string dockTag = optString(*spec, "dockTag", "");
			const std::string actorTag = optString(*spec, "actorTag", "");
			const std::string mineTag = optString(*spec, "mineTag", "");
			Object* dockObj = findTaggedObject(dockTag);
			Object* actorObj = findTaggedObject(actorTag);
			Object* mineObj = findTaggedObject(mineTag);
			DockUpdateInterface* dock = dockObj ? dockObj->getDockUpdateInterface() : nullptr;
			if (dockObj == nullptr || dockObj->isEffectivelyDead() || dock == nullptr)
				failures.push_back("dockApproachIgnoresMine dockTag '" + dockTag + "' lacks live DockUpdateInterface");
			else if (actorObj == nullptr || actorObj->isEffectivelyDead())
				failures.push_back("dockApproachIgnoresMine actorTag '" + actorTag + "' not alive");
			else if (mineObj == nullptr || mineObj->isEffectivelyDead() || !mineObj->isKindOf(KINDOF_MINE))
				failures.push_back("dockApproachIgnoresMine mineTag '" + mineTag + "' is not a live KINDOF_MINE object");
			else
			{
				Coord3D minePos = *mineObj->getPosition();
				Coord3D foundNoIgnore = minePos;
				FindPositionOptions fpNoIgnore;
				fpNoIgnore.minRadius = 0.0f;
				fpNoIgnore.maxRadius = 0.0f;
				fpNoIgnore.sourceToPathToDest = actorObj;
				const Bool blockedWithoutIgnore = !ThePartitionManager->findPositionAround(&minePos, &fpNoIgnore, &foundNoIgnore);
				if (!blockedWithoutIgnore)
					failures.push_back("dockApproachIgnoresMine negative control failed: mine did not block findPositionAround without ignoreKindOfMask");

				Coord3D foundIgnoreMine = minePos;
				FindPositionOptions fpIgnoreMine;
				fpIgnoreMine.minRadius = 0.0f;
				fpIgnoreMine.maxRadius = 0.0f;
				fpIgnoreMine.sourceToPathToDest = actorObj;
				fpIgnoreMine.ignoreKindOfMask = MAKE_KINDOF_MASK(KINDOF_MINE);
				const Bool allowedWithIgnore = ThePartitionManager->findPositionAround(&minePos, &fpIgnoreMine, &foundIgnoreMine);
				if (!allowedWithIgnore)
					failures.push_back("dockApproachIgnoresMine positive control failed: findPositionAround with ignoreKindOfMask(KINDOF_MINE) was blocked");

				Coord3D approachPos;
				approachPos.zero();
				Int approachIdx = -1;
				const Bool reserved = dock->reserveApproachPosition(actorObj, &approachPos, &approachIdx);
				if (reserved)
					dock->cancelDock(actorObj);
				if (!reserved || !std::isfinite(approachPos.x) || !std::isfinite(approachPos.y))
					failures.push_back("dockApproachIgnoresMine DockUpdate::reserveApproachPosition failed");
			}
		}
	}
	if (hasKey(action, "skillPointsMin"))
	{
		const Int minSp = optInt(action, "skillPointsMin", 0);
		const Int gotSp = local ? local->getSkillPoints() : 0;
		if (gotSp < minSp)
			failures.push_back("skillPointsMin expected >=" + std::to_string(minSp) + " got " + std::to_string(gotSp));
	}
	if (hasKey(action, "skillPointsEquals"))
	{
		const Int wantSp = optInt(action, "skillPointsEquals", 0);
		const Int gotSp = local ? local->getSkillPoints() : 0;
		if (gotSp != wantSp)
			failures.push_back("skillPointsEquals expected " + std::to_string(wantSp) + " got " + std::to_string(gotSp));
	}
	if (hasKey(action, "rankLevelMin"))
	{
		const Int minRank = optInt(action, "rankLevelMin", 1);
		const Int gotRank = local ? local->getRankLevel() : 0;
		if (gotRank < minRank)
			failures.push_back("rankLevelMin expected >=" + std::to_string(minRank) + " got " + std::to_string(gotRank));
	}
	if (hasKey(action, "capturedBuildingComplete"))
	{
		const std::vector<std::string> keys = optStringOrArray(action, "capturedBuildingComplete");
		for (size_t i = 0; i < keys.size(); ++i)
		{
			const AsciiString rk(keys[i].c_str());
			const bool inState = TheArchipelagoState != nullptr
				&& TheArchipelagoState->getCapturedBuildingState().count(rk) != 0;
			const bool inChecks = TheArchipelagoState != nullptr && TheArchipelagoState->isCheckComplete(rk);
			if (!inState || !inChecks)
			{
				failures.push_back("capturedBuildingComplete '" + keys[i] + "' expected saved & complete (inState="
					+ std::to_string(inState) + ", inChecks=" + std::to_string(inChecks) + ")");
			}
		}
	}
	if (hasKey(action, "capturedBuildingCountEquals"))
	{
		const Int wantCnt = optInt(action, "capturedBuildingCountEquals", 0);
		const Int gotCnt = TheArchipelagoState
			? static_cast<Int>(TheArchipelagoState->getCapturedBuildingState().size()) : 0;
		if (gotCnt != wantCnt)
			failures.push_back("capturedBuildingCountEquals expected " + std::to_string(wantCnt) + " got " + std::to_string(gotCnt));
	}
	if (hasKey(action, "extraBuildersGrantedEquals"))
	{
		const Int wantCnt = optInt(action, "extraBuildersGrantedEquals", 0);
		const Int gotCnt = (TheArchipelagoState && local) ? TheArchipelagoState->getExtraStartingBuilderCount(local) : 0;
		if (gotCnt != wantCnt)
			failures.push_back("extraBuildersGrantedEquals expected " + std::to_string(wantCnt) + " got " + std::to_string(gotCnt));
	}
	if (hasKey(action, "secondaryIncomeBoostPctEquals"))
	{
		const Int wantPct = optInt(action, "secondaryIncomeBoostPctEquals", 0);
		const Int gotPct = (TheArchipelagoState && local) ? TheArchipelagoState->getSecondaryIncomeBoostPercent(local) : 0;
		if (gotPct != wantPct)
			failures.push_back("secondaryIncomeBoostPctEquals expected " + std::to_string(wantPct) + " got " + std::to_string(gotPct));
	}
	if (hasKey(action, "cooldownReductionPctEquals"))
	{
		const Int wantPct = optInt(action, "cooldownReductionPctEquals", 0);
		const Int gotPct = (TheArchipelagoState && local) ? TheArchipelagoState->getCooldownReductionPercent(local) : 0;
		if (gotPct != wantPct)
			failures.push_back("cooldownReductionPctEquals expected " + std::to_string(wantPct) + " got " + std::to_string(gotPct));
	}
	if (hasKey(action, "specialPowerReloadFramesEquals"))
	{
		const JsonValue* spec = action.get("specialPowerReloadFramesEquals");
		if (spec == nullptr || spec->type != JsonValue::JSON_OBJECT)
		{
			failures.push_back("specialPowerReloadFramesEquals must be a JSON object");
		}
		else
		{
			const std::string spName = optString(*spec, "specialPower", "");
			const Int wantFrames = optInt(*spec, "expectedFrames", 0);
			const SpecialPowerTemplate* spTmpl = (!spName.empty() && TheSpecialPowerStore)
				? TheSpecialPowerStore->findSpecialPowerTemplate(AsciiString(spName.c_str()))
				: nullptr;
			if (spTmpl == nullptr || local == nullptr || TheArchipelagoState == nullptr)
			{
				failures.push_back("specialPowerReloadFramesEquals could not resolve template '" + spName + "' or local player");
			}
			else
			{
				const UnsignedInt gotFrames = TheArchipelagoState->getScaledSpecialPowerReloadFrames(local, spTmpl->getReloadTime());
				if (static_cast<Int>(gotFrames) != wantFrames)
				{
					failures.push_back("specialPowerReloadFramesEquals '" + spName + "' expected "
						+ std::to_string(wantFrames) + " got " + std::to_string(gotFrames));
				}
			}
		}
	}
	if (hasKey(action, "specialPowerModuleState"))
	{
		const JsonValue* spec = action.get("specialPowerModuleState");
		if (spec == nullptr || spec->type != JsonValue::JSON_OBJECT)
		{
			failures.push_back("specialPowerModuleState must be a JSON object");
		}
		else
		{
			const std::string spName = optString(*spec, "specialPower", "");
			const std::string wantTag = optString(*spec, "tag", "");
			const std::string wantTpl = optString(*spec, "template", "");
			const SpecialPowerTemplate* spTmpl = (!spName.empty() && TheSpecialPowerStore)
				? TheSpecialPowerStore->findSpecialPowerTemplate(AsciiString(spName.c_str()))
				: nullptr;
			if (spTmpl == nullptr || local == nullptr || TheGameLogic == nullptr)
			{
				failures.push_back("specialPowerModuleState could not resolve template '" + spName + "' or local player");
			}
			else
			{
				Object* owner = nullptr;
				if (!wantTag.empty())
				{
					owner = findTaggedObject(wantTag);
					if (owner && owner->isEffectivelyDead()) owner = nullptr;
				}
				else
				{
					for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
					{
						if (obj->isEffectivelyDead() || obj->getControllingPlayer() != local)
							continue;
						if (obj->testStatus(OBJECT_STATUS_SOLD))
							continue;
						if (!wantTpl.empty() && (!obj->getTemplate() || obj->getTemplate()->getName().compareNoCase(wantTpl.c_str()) != 0))
							continue;
						if (obj->getSpecialPowerModule(spTmpl) != nullptr)
						{
							owner = obj;
							break;
						}
					}
				}
				SpecialPowerModuleInterface* spMod = owner ? owner->getSpecialPowerModule(spTmpl) : nullptr;
				if (spMod == nullptr)
				{
					failures.push_back("specialPowerModuleState could not find live SpecialPowerModule for '" + spName + "'");
				}
				else
				{
					const UnsignedInt readyFrame = spMod->getReadyFrame();
					const Real pctReady = spMod->getPercentReady();
					const Bool isReadyNow = spMod->isReady();
					if (!std::isfinite(pctReady))
					{
						failures.push_back("specialPowerModuleState '" + spName + "' returned non-finite getPercentReady()");
					}
					if (hasKey(*spec, "readyFrameEquals"))
					{
						const Int wantRf = optInt(*spec, "readyFrameEquals", 0);
						if (static_cast<Int>(readyFrame) != wantRf)
							failures.push_back("specialPowerModuleState '" + spName + "' readyFrame expected " + std::to_string(wantRf) + " got " + std::to_string(readyFrame));
					}
					if (hasKey(*spec, "minReadyFrame"))
					{
						const Int minRf = optInt(*spec, "minReadyFrame", 0);
						if (static_cast<Int>(readyFrame) < minRf)
							failures.push_back("specialPowerModuleState '" + spName + "' readyFrame expected >=" + std::to_string(minRf) + " got " + std::to_string(readyFrame));
					}
					if (hasKey(*spec, "maxReadyFrame"))
					{
						const Int maxRf = optInt(*spec, "maxReadyFrame", 0);
						if (static_cast<Int>(readyFrame) > maxRf)
							failures.push_back("specialPowerModuleState '" + spName + "' readyFrame expected <=" + std::to_string(maxRf) + " got " + std::to_string(readyFrame));
					}
					if (hasKey(*spec, "minPercentReady"))
					{
						const double minPct = optDouble(*spec, "minPercentReady", 0.0);
						if (static_cast<double>(pctReady) < minPct)
							failures.push_back("specialPowerModuleState '" + spName + "' percentReady expected >=" + std::to_string(minPct) + " got " + std::to_string(pctReady));
					}
					if (hasKey(*spec, "maxPercentReady"))
					{
						const double maxPct = optDouble(*spec, "maxPercentReady", 1.0);
						if (static_cast<double>(pctReady) > maxPct)
							failures.push_back("specialPowerModuleState '" + spName + "' percentReady expected <=" + std::to_string(maxPct) + " got " + std::to_string(pctReady));
					}
					if (hasKey(*spec, "isReady"))
					{
						const bool wantReady = optBool(*spec, "isReady", false);
						if ((isReadyNow == TRUE) != wantReady)
							failures.push_back("specialPowerModuleState '" + spName + "' isReady expected " + (wantReady ? "true" : "false") + " got " + (isReadyNow ? "true" : "false"));
					}
				}
			}
		}
	}
	if (hasKey(action, "productionMultiplierEquals"))
	{
		const double wantMult = optDouble(action, "productionMultiplierEquals", 1.0);
		const double gotMult = TheArchipelagoState ? static_cast<double>(TheArchipelagoState->getProductionMultiplier()) : 1.0;
		if (!std::isfinite(gotMult) || std::fabs(gotMult - wantMult) > 0.001)
		{
			failures.push_back("productionMultiplierEquals expected " + std::to_string(wantMult) + " got " + std::to_string(gotMult));
		}
	}
	if (hasKey(action, "templateBuildTimeFramesEquals") && TheThingFactory != nullptr && local != nullptr)
	{
		const JsonValue* mapNode = action.get("templateBuildTimeFramesEquals");
		if (mapNode->type == JsonValue::JSON_OBJECT)
		{
			for (auto it = mapNode->objectValue.begin(); it != mapNode->objectValue.end(); ++it)
			{
				const std::string tmplName = it->first;
				const int wantFrames = (it->second.type == JsonValue::JSON_NUMBER) ? static_cast<int>(it->second.numberValue) : 0;
				const ThingTemplate* t = TheThingFactory->findTemplate(AsciiString(tmplName.c_str()));
				if (t == nullptr)
					failures.push_back("templateBuildTimeFramesEquals unknown template '" + tmplName + "'");
				else
				{
					const int gotFrames = t->calcTimeToBuild(local);
					if (gotFrames != wantFrames)
						failures.push_back("templateBuildTimeFramesEquals '" + tmplName + "' expected " + std::to_string(wantFrames) + " got " + std::to_string(gotFrames));
				}
			}
		}
	}
	if (hasKey(action, "jumpCameraGroundHeight"))
	{
		const JsonValue* spec = action.get("jumpCameraGroundHeight");
		std::vector<const JsonValue*> items;
		if (spec != nullptr && spec->type == JsonValue::JSON_OBJECT)
			items.push_back(spec);
		else if (spec != nullptr && spec->type == JsonValue::JSON_ARRAY)
		{
			for (size_t i = 0; i < spec->arrayValue.size(); ++i)
				if (spec->arrayValue[i].type == JsonValue::JSON_OBJECT)
					items.push_back(&spec->arrayValue[i]);
		}
		if (items.empty())
		{
			failures.push_back("jumpCameraGroundHeight must be a JSON object or non-empty array of objects");
		}
		else if (TheTerrainLogic == nullptr)
		{
			failures.push_back("jumpCameraGroundHeight TheTerrainLogic is null");
		}
		else
		{
			for (size_t idx = 0; idx < items.size(); ++idx)
			{
				const JsonValue& item = *items[idx];
				const std::string itemLabel = optString(item, "label", label + "#" + std::to_string(idx));
				Coord3D pos;
				pos.zero();
				if (hasKey(item, "pos"))
				{
					if (!resolvePosition(item.get("pos"), pos, false))
					{
						failures.push_back("jumpCameraGroundHeight '" + itemLabel + "' could not resolve pos");
						continue;
					}
				}
				else if (hasKey(item, "anchor") || hasKey(item, "anchorCheckId"))
				{
					if (!resolvePosition(&item, pos, false))
					{
						failures.push_back("jumpCameraGroundHeight '" + itemLabel + "' could not resolve anchor");
						continue;
					}
				}
				else
				{
					pos.x = static_cast<Real>(optDouble(item, "x", 0.0));
					pos.y = static_cast<Real>(optDouble(item, "y", 0.0));
				}

				// Mirror APLogicMapView.cpp HIT_JUMP_CAMERA ground-height lookup verbatim.
				pos.z = TheTerrainLogic ? TheTerrainLogic->getGroundHeight(pos.x, pos.y) : 0.0f;
				const double minZ = optDouble(item, "minGroundHeight", 0.1);
				const bool invokeLookAt = optBool(item, "invokeLookAt", true);

				if (!std::isfinite(pos.z))
				{
					failures.push_back("jumpCameraGroundHeight '" + itemLabel + "' returned non-finite groundHeight");
					continue;
				}
				if (static_cast<double>(pos.z) < minZ)
				{
					failures.push_back("jumpCameraGroundHeight '" + itemLabel + "' groundHeightZ expected >="
						+ std::to_string(minZ) + " got " + std::to_string(pos.z));
				}

				Real camX = 0.0f;
				Real camY = 0.0f;
				bool lookAtDone = false;
				if (invokeLookAt)
				{
					if (TheTacticalView == nullptr)
					{
						failures.push_back("jumpCameraGroundHeight '" + itemLabel + "' TheTacticalView is null");
					}
					else
					{
						TheTacticalView->lookAt(&pos);
						const Coord3D camPos = TheTacticalView->getPosition();
						camX = camPos.x;
						camY = camPos.y;
						lookAtDone = true;
						if (!std::isfinite(camX) || !std::isfinite(camY))
						{
							failures.push_back("jumpCameraGroundHeight '" + itemLabel + "' lookAt produced non-finite camera position");
						}
					}
				}

				std::ostringstream evFields;
				evFields << std::fixed << std::setprecision(2)
					<< "\"label\":" << jsonQuote(itemLabel)
					<< ",\"x\":" << pos.x
					<< ",\"y\":" << pos.y
					<< ",\"groundHeightZ\":" << pos.z
					<< ",\"minGroundHeight\":" << minZ
					<< ",\"lookAtInvoked\":" << (lookAtDone ? "true" : "false")
					<< ",\"cameraX\":" << camX
					<< ",\"cameraY\":" << camY;
				appendEventJsonLine("jump_camera_check", evFields.str());
			}
		}
	}
	if (hasKey(action, "defaultMaxCameraHeightEquals"))
	{
		const double want = optDouble(action, "defaultMaxCameraHeightEquals", 0.0);
		const double got = TheGlobalData ? static_cast<double>(TheGlobalData->m_defaultMaxCameraHeight) : 0.0;
		if (!std::isfinite(got) || std::fabs(got - want) > 0.05)
			failures.push_back("defaultMaxCameraHeightEquals expected " + std::to_string(want) + " got " + std::to_string(got));
	}
	if (hasKey(action, "maxCameraHeightEquals"))
	{
		const double want = optDouble(action, "maxCameraHeightEquals", 0.0);
		const double got = TheGlobalData ? static_cast<double>(TheGlobalData->m_maxCameraHeight) : 0.0;
		if (!std::isfinite(got) || std::fabs(got - want) > 0.05)
			failures.push_back("maxCameraHeightEquals expected " + std::to_string(want) + " got " + std::to_string(got));
	}
	if (hasKey(action, "viewDefaultHeightAboveGroundEquals"))
	{
		const double want = optDouble(action, "viewDefaultHeightAboveGroundEquals", 0.0);
		const double got = TheTacticalView ? static_cast<double>(TheTacticalView->getDefaultHeightAboveGround()) : 0.0;
		if (TheTacticalView == nullptr || !std::isfinite(got) || std::fabs(got - want) > 0.05)
			failures.push_back("viewDefaultHeightAboveGroundEquals expected " + std::to_string(want) + " got " + std::to_string(got));
	}
	if (hasKey(action, "viewHeightAboveGroundEquals"))
	{
		const double want = optDouble(action, "viewHeightAboveGroundEquals", 0.0);
		const double got = TheTacticalView ? static_cast<double>(TheTacticalView->getHeightAboveGround()) : 0.0;
		if (TheTacticalView == nullptr || !std::isfinite(got) || std::fabs(got - want) > 0.05)
			failures.push_back("viewHeightAboveGroundEquals expected " + std::to_string(want) + " got " + std::to_string(got));
	}
	if (hasKey(action, "viewMaxHeightAboveGroundEquals"))
	{
		const double want = optDouble(action, "viewMaxHeightAboveGroundEquals", 0.0);
		const double got = TheTacticalView ? static_cast<double>(TheTacticalView->getMaxHeightAboveGround()) : 0.0;
		if (TheTacticalView == nullptr || !std::isfinite(got) || std::fabs(got - want) > 0.05)
			failures.push_back("viewMaxHeightAboveGroundEquals expected " + std::to_string(want) + " got " + std::to_string(got));
	}
	if (hasKey(action, "isVictorious"))
	{
		const bool wantVic = optBool(action, "isVictorious", true);
		const bool gotVic = (m_observedVictory == TRUE) || (TheCampaignManager && TheCampaignManager->isVictorious());
		if (wantVic != gotVic)
			failures.push_back(std::string("isVictorious expected ") + (wantVic ? "true" : "false"));
	}

	const bool passed = failures.empty();
	if (passed)
		++m_assertionsPassed;
	else
		++m_assertionsFailed;

	std::ostringstream joinedFailures;
	for (size_t i = 0; i < failures.size(); ++i)
	{
		if (i > 0)
			joinedFailures << "; ";
		joinedFailures << failures[i];
	}

	std::ostringstream fields;
	fields << "\"label\":" << jsonQuote(label)
		<< ",\"passed\":" << (passed ? "true" : "false")
		<< ",\"failure\":" << jsonQuote(joinedFailures.str())
		<< ",\"assertionsPassed\":" << m_assertionsPassed
		<< ",\"assertionsFailed\":" << m_assertionsFailed;
	appendEventJsonLine("assert_result", fields.str());

	detail = passed ? ("PASS: " + label) : ("FAIL: " + label + " -> " + joinedFailures.str());
	return passed;
}

void APTestFixture::reconcilePendingProductionTags()
{
	if (m_pendingProductionTags.empty() || TheGameLogic == nullptr)
		return;

	Player* local = getLocalPlayer();
	if (local == nullptr)
		return;

	for (size_t i = 0; i < m_pendingProductionTags.size(); )
	{
		PendingProductionTag& pending = m_pendingProductionTags[i];
		Object* matchedNewUnit = nullptr;
		for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
		{
			if (obj->isEffectivelyDead() || obj->getControllingPlayer() != local || !obj->getTemplate())
				continue;
			if (obj->getTemplate()->getName() != pending.templateName)
				continue;
			if (pending.preExistingIds.find(obj->getID()) != pending.preExistingIds.end())
				continue;
			matchedNewUnit = obj;
			break;
		}
		if (matchedNewUnit != nullptr)
		{
			m_taggedObjects[pending.tag] = matchedNewUnit->getID();
			m_pendingProductionTags.erase(m_pendingProductionTags.begin() + static_cast<std::ptrdiff_t>(i));
		}
		else
		{
			++i;
		}
	}
}

Player* APTestFixture::getLocalPlayer() const
{
	return ThePlayerList ? ThePlayerList->getLocalPlayer() : nullptr;
}

Player* APTestFixture::getEnemyChallengePlayer() const
{
	if (ThePlayerList == nullptr)
		return nullptr;
	Player* local = ThePlayerList->getLocalPlayer();
	Player* neutral = ThePlayerList->getNeutralPlayer();
	Player* bestEnemy = nullptr;
	Int bestObjectCount = -1;

	for (Int i = 0; i < ThePlayerList->getPlayerCount(); ++i)
	{
		Player* p = ThePlayerList->getNthPlayer(i);
		if (p == nullptr || p == local || p == neutral)
			continue;
		if (local != nullptr && local->getRelationship(p->getDefaultTeam()) != ENEMIES)
			continue;
		Int objCount = 0;
		if (TheGameLogic != nullptr)
		{
			for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
			{
				if (!obj->isEffectivelyDead() && obj->getControllingPlayer() == p)
					++objCount;
			}
		}
		if (objCount > bestObjectCount)
		{
			bestObjectCount = objCount;
			bestEnemy = p;
		}
	}
	return bestEnemy;
}

Object* APTestFixture::findTaggedObject(const std::string& tag) const
{
	if (tag.empty() || TheGameLogic == nullptr)
		return nullptr;
	std::map<std::string, ObjectID>::const_iterator it = m_taggedObjects.find(tag);
	if (it == m_taggedObjects.end())
		return nullptr;
	return TheGameLogic->findObjectByID(it->second);
}

Object* APTestFixture::findObjectForSelector(const ArchipelagoJson::JsonValue& selector, const char* defaultOwner) const
{
	std::vector<Object*> matches = findObjectsForSelector(selector, defaultOwner);
	return matches.empty() ? nullptr : matches[0];
}

bool APTestFixture::findObjectsForSelectorStrict(
	const ArchipelagoJson::JsonValue& selector,
	const char* defaultOwner,
	std::vector<Object*>& outObjects,
	std::string& outError) const
{
	outObjects.clear();
	if (TheGameLogic == nullptr)
	{
		outError = "TheGameLogic is unavailable";
		return false;
	}

	if (hasKey(selector, "tag"))
	{
		const std::vector<std::string> tags = optStringOrArray(selector, "tag");
		if (tags.empty())
		{
			outError = "empty 'tag' selector";
			return false;
		}
		for (size_t i = 0; i < tags.size(); ++i)
		{
			Object* o = findTaggedObject(tags[i]);
			if (o == nullptr || o->isEffectivelyDead())
			{
				outError = "tag '" + tags[i] + "' did not match any alive object";
				outObjects.clear();
				return false;
			}
			outObjects.push_back(o);
		}
		return true;
	}

	outObjects = findObjectsForSelector(selector, defaultOwner);
	if (outObjects.empty())
	{
		outError = "no alive objects matched selector";
		return false;
	}
	return true;
}

std::vector<Object*> APTestFixture::findObjectsForSelector(const ArchipelagoJson::JsonValue& selector, const char* defaultOwner) const
{
	std::vector<Object*> out;
	if (TheGameLogic == nullptr)
		return out;

	if (hasKey(selector, "tag"))
	{
		const std::vector<std::string> tags = optStringOrArray(selector, "tag");
		for (size_t i = 0; i < tags.size(); ++i)
		{
			Object* o = findTaggedObject(tags[i]);
			if (o != nullptr && !o->isEffectivelyDead())
				out.push_back(o);
		}
		return out;
	}

	if (hasKey(selector, "objectId"))
	{
		Object* o = TheGameLogic->findObjectByID(static_cast<ObjectID>(optInt(selector, "objectId", 0)));
		if (o != nullptr && !o->isEffectivelyDead())
			out.push_back(o);
		return out;
	}

	if (hasKey(selector, "actorCheckId"))
	{
		const std::string cid = optString(selector, "actorCheckId", "");
		for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
		{
			if (!obj->isEffectivelyDead() && obj->getArchipelagoCheckId().compareNoCase(cid.c_str()) == 0)
			{
				out.push_back(obj);
				break;
			}
		}
		return out;
	}

	const std::string tmplName = optString(selector, "template", "");
	const std::string ownerStr = toLowerCopy(optString(selector, "owner", defaultOwner ? defaultOwner : "local"));
	const bool hasNear = hasKey(selector, "near");
	const bool combatOnly = optBool(selector, "combatOnly", false);
	const bool groundOnly = optBool(selector, "groundOnly", false);
	const bool excludeGarrisoned = optBool(selector, "excludeGarrisoned", false);
	const bool includeTransports = optBool(selector, "includeTransports", false);
	const bool includeSupport = optBool(selector, "includeSupport", false);
	const bool idleOnly = optBool(selector, "idleOnly", false);
	const bool canCaptureOnly = optBool(selector, "canCaptureOnly", false);
	const std::string kindOfStr = toLowerCopy(optString(selector, "kindOf", ""));
	const int maxCount = optInt(selector, "maxCount", 0);
	const Real radius = static_cast<Real>(optDouble(selector, "radius", 0.0));
	const Real radiusSq = radius > 0.0f ? (radius * radius) : 0.0f;
	const bool selectAll = optBool(selector, "all", !tmplName.empty() || hasNear || combatOnly || !kindOfStr.empty() || canCaptureOnly);

	Coord3D nearPos;
	nearPos.zero();
	const bool nearResolved = hasNear && resolvePosition(selector.get("near"), nearPos, false);
	if (hasNear && !nearResolved)
		return out;

	Player* local = getLocalPlayer();
	Player* neutral = ThePlayerList ? ThePlayerList->getNeutralPlayer() : nullptr;

	std::vector<std::pair<Real, Object*> > ranked;

	for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
	{
		if (obj->isEffectivelyDead())
			continue;
		Player* ctrl = obj->getControllingPlayer();
		if (ownerStr == "local" && ctrl != local)
			continue;
		if (ownerStr == "neutral" && ctrl != neutral)
			continue;
		if (ownerStr == "enemy" && (ctrl == local || ctrl == neutral || (local && local->getRelationship(obj->getTeam()) != ENEMIES)))
			continue;
		if (!tmplName.empty())
		{
			if (!obj->getTemplate())
				continue;
			const ThingTemplate* wanted = TheThingFactory ? TheThingFactory->findTemplate(AsciiString(tmplName.c_str())) : nullptr;
			const bool match = (obj->getTemplate()->getName().compareNoCase(tmplName.c_str()) == 0)
				|| (wanted != nullptr && obj->getTemplate()->isEquivalentTo(wanted));
			if (!match)
				continue;
		}
		if (excludeGarrisoned && obj->getContainedBy() != nullptr)
			continue;
		if (groundOnly && obj->isKindOf(KINDOF_AIRCRAFT))
			continue;
		if (!kindOfStr.empty())
		{
			if (kindOfStr == "infantry" && !obj->isKindOf(KINDOF_INFANTRY))
				continue;
			if (kindOfStr == "vehicle" && !obj->isKindOf(KINDOF_VEHICLE))
				continue;
			if (kindOfStr == "aircraft" && !obj->isKindOf(KINDOF_AIRCRAFT))
				continue;
			if (kindOfStr == "dozer" && !obj->isKindOf(KINDOF_DOZER))
				continue;
		}
		if (combatOnly)
		{
			if (!obj->isKindOf(KINDOF_INFANTRY) && !obj->isKindOf(KINDOF_VEHICLE) && !obj->isKindOf(KINDOF_AIRCRAFT))
				continue;
			if (obj->getAIUpdateInterface() == nullptr)
				continue;
			if (obj->isKindOf(KINDOF_DOZER) || obj->isKindOf(KINDOF_HARVESTER) || obj->isKindOf(KINDOF_MONEY_HACKER)
				|| obj->isKindOf(KINDOF_INERT) || obj->isKindOf(KINDOF_NO_SELECT)
				|| obj->isKindOf(KINDOF_EMP_HARDENED) || obj->isKindOf(KINDOF_DRONE) || obj->isKindOf(KINDOF_PARACHUTE))
			{
				continue;
			}
			if (obj->getTemplate() != nullptr)
			{
				const std::string cTname = obj->getTemplate()->getName().str();
				if (cTname.compare(0, 13, "ToxicInfantry") == 0
					|| cTname == "ChinaArtilleryCannon"
					|| isStingerOrTurretCrewName(cTname))
					continue;
			}
			if (isStructureContainedInfantry(obj))
				continue;
			if (!includeTransports && obj->isKindOf(KINDOF_TRANSPORT) && !obj->isKindOf(KINDOF_CAN_ATTACK) && !obj->hasAnyWeapon())
				continue;
			if (!includeSupport && !obj->isKindOf(KINDOF_CAN_ATTACK))
				continue;
		}
		if (canCaptureOnly
			&& !obj->hasSpecialPower(SPECIAL_INFANTRY_CAPTURE_BUILDING)
			&& !obj->hasSpecialPower(SPECIAL_BLACKLOTUS_CAPTURE_BUILDING))
		{
			continue;
		}
		if (idleOnly)
		{
			AIUpdateInterface* ai = obj->getAIUpdateInterface();
			if (ai == nullptr || !ai->isIdle())
				continue;
		}

		Real distSq = 0.0f;
		if (nearResolved)
		{
			const Coord3D* p = obj->getPosition();
			if (p == nullptr)
				continue;
			const Real dx = p->x - nearPos.x;
			const Real dy = p->y - nearPos.y;
			distSq = dx * dx + dy * dy;
			if (radiusSq > 0.0f && distSq > radiusSq)
				continue;
		}
		ranked.push_back(std::make_pair(distSq, obj));
		if (!selectAll && !nearResolved)
			break;
	}

	if (nearResolved && ranked.size() > 1)
	{
		std::sort(ranked.begin(), ranked.end(), [](const std::pair<Real, Object*>& a, const std::pair<Real, Object*>& b) {
			return a.first < b.first;
		});
	}

	for (size_t i = 0; i < ranked.size(); ++i)
	{
		out.push_back(ranked[i].second);
		if (!selectAll)
			break;
		if (maxCount > 0 && static_cast<int>(out.size()) >= maxCount)
			break;
	}
	return out;
}

Object* APTestFixture::findLocalDozer() const
{
	Player* local = getLocalPlayer();
	if (local == nullptr || TheGameLogic == nullptr)
		return nullptr;
	Object* firstDozer = nullptr;
	Object* firstIdleAny = nullptr;
	for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
	{
		if (obj->isEffectivelyDead() || obj->getControllingPlayer() != local || !obj->isKindOf(KINDOF_DOZER))
			continue;
		if (firstDozer == nullptr)
			firstDozer = obj;
		AIUpdateInterface* ai = obj->getAIUpdateInterface();
		DozerAIInterface* dozerAi = ai ? ai->getDozerAIInterface() : nullptr;
		const bool dozerIdle = (dozerAi == nullptr || dozerAi->getCurrentTask() == DOZER_TASK_INVALID);
		if (dozerIdle)
		{
			if (!isActivelyFerryingWorker(obj))
				return obj;
			if (firstIdleAny == nullptr)
				firstIdleAny = obj;
		}
	}
	return firstIdleAny != nullptr ? firstIdleAny : firstDozer;
}

Object* APTestFixture::findLocalCommandCenter() const
{
	Player* local = getLocalPlayer();
	if (local == nullptr || TheGameLogic == nullptr)
		return nullptr;
	for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
	{
		if (!obj->isEffectivelyDead() && obj->getControllingPlayer() == local && obj->isKindOf(KINDOF_COMMANDCENTER))
			return obj;
	}
	return nullptr;
}

const CommandButton* APTestFixture::findCommandButtonOnObjectForTemplate(const Object* obj, const ThingTemplate* tmpl) const
{
	if (obj == nullptr || tmpl == nullptr || TheControlBar == nullptr)
		return nullptr;
	const CommandSet* cs = TheControlBar->findCommandSet(obj->getCommandSetString());
	if (cs == nullptr)
		return nullptr;
	for (Int i = 0; i < MAX_COMMANDS_PER_SET; ++i)
	{
		const CommandButton* btn = cs->getCommandButton(i);
		if (btn != nullptr
			&& (btn->getCommandType() == GUI_COMMAND_UNIT_BUILD || btn->getCommandType() == GUI_COMMAND_DOZER_CONSTRUCT)
			&& btn->getThingTemplate() != nullptr
			&& btn->getThingTemplate()->isEquivalentTo(tmpl))
		{
			return btn;
		}
	}
	return nullptr;
}

const CommandButton* APTestFixture::findCommandButtonOnObjectForUpgrade(const Object* obj, const UpgradeTemplate* upgrade) const
{
	if (obj == nullptr || upgrade == nullptr || TheControlBar == nullptr)
		return nullptr;
	const CommandSet* cs = TheControlBar->findCommandSet(obj->getCommandSetString());
	if (cs == nullptr)
		return nullptr;
	for (Int i = 0; i < MAX_COMMANDS_PER_SET; ++i)
	{
		const CommandButton* btn = cs->getCommandButton(i);
		if (btn != nullptr
			&& (btn->getCommandType() == GUI_COMMAND_PLAYER_UPGRADE || btn->getCommandType() == GUI_COMMAND_OBJECT_UPGRADE)
			&& btn->getUpgradeTemplate() == upgrade)
		{
			return btn;
		}
	}
	return nullptr;
}

const CommandButton* APTestFixture::findCommandButtonOnObjectByName(const Object* obj, const AsciiString& buttonName) const
{
	if (obj == nullptr || buttonName.isEmpty() || TheControlBar == nullptr)
		return nullptr;
	const CommandSet* cs = TheControlBar->findCommandSet(obj->getCommandSetString());
	if (cs == nullptr)
		return nullptr;
	for (Int i = 0; i < MAX_COMMANDS_PER_SET; ++i)
	{
		const CommandButton* btn = cs->getCommandButton(i);
		if (btn != nullptr && btn->getName().compareNoCase(buttonName) == 0)
			return btn;
	}
	return nullptr;
}

const CommandButton* APTestFixture::findSellCommandButtonOnObject(const Object* obj) const
{
	if (obj == nullptr || TheControlBar == nullptr)
		return nullptr;
	const CommandSet* cs = TheControlBar->findCommandSet(obj->getCommandSetString());
	if (cs == nullptr)
		return nullptr;
	for (Int i = 0; i < MAX_COMMANDS_PER_SET; ++i)
	{
		const CommandButton* btn = cs->getCommandButton(i);
		if (btn != nullptr && btn->getCommandType() == GUI_COMMAND_SELL)
			return btn;
	}
	return nullptr;
}

Object* APTestFixture::findLocalProducerForTemplate(const ThingTemplate* tmpl, const CommandButton** outButton) const
{
	Player* local = getLocalPlayer();
	if (local == nullptr || tmpl == nullptr || TheGameLogic == nullptr)
		return nullptr;
	Object* best = nullptr;
	const CommandButton* bestBtn = nullptr;
	UnsignedInt bestCount = 0xFFFFFFFFu;
	for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
	{
		if (obj->isEffectivelyDead() || obj->getControllingPlayer() != local)
			continue;
		ProductionUpdateInterface* pu = obj->getProductionUpdateInterface();
		if (obj->testStatus(OBJECT_STATUS_UNDER_CONSTRUCTION) || pu == nullptr)
			continue;
		const CommandButton* btn = findCommandButtonOnObjectForTemplate(obj, tmpl);
		if (btn != nullptr)
		{
			const UnsignedInt qCount = pu->getProductionCount();
			if (best == nullptr || qCount < bestCount)
			{
				best = obj;
				bestBtn = btn;
				bestCount = qCount;
			}
		}
	}
	if (best != nullptr && outButton)
		*outButton = bestBtn;
	return best;
}

Object* APTestFixture::findLocalProducerForUpgrade(const UpgradeTemplate* upgrade, const CommandButton** outButton) const
{
	Player* local = getLocalPlayer();
	if (local == nullptr || upgrade == nullptr || TheGameLogic == nullptr)
		return nullptr;
	for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
	{
		if (obj->isEffectivelyDead() || obj->getControllingPlayer() != local)
			continue;
		if (obj->testStatus(OBJECT_STATUS_UNDER_CONSTRUCTION) || obj->getProductionUpdateInterface() == nullptr)
			continue;
		const CommandButton* btn = findCommandButtonOnObjectForUpgrade(obj, upgrade);
		if (btn != nullptr)
		{
			if (outButton)
				*outButton = btn;
			return obj;
		}
	}
	return nullptr;
}

bool APTestFixture::resolvePosition(const ArchipelagoJson::JsonValue* posNode, Coord3D& outPos, bool allowDefaultAnchor) const
{
	outPos.zero();
	if (posNode == nullptr)
	{
		if (!allowDefaultAnchor)
			return false;
		// Default to local Command Center or Player_1_Start only when caller explicitly opted in.
		if (Object* cc = findLocalCommandCenter())
		{
			if (cc->getPosition())
			{
				outPos = *cc->getPosition();
				return true;
			}
		}
		if (TheTerrainLogic != nullptr)
		{
			if (Waypoint* wp = TheTerrainLogic->getWaypointByName(AsciiString("Player_1_Start")))
			{
				outPos = *wp->getLocation();
				return true;
			}
		}
		return false;
	}

	if (posNode->type != JsonValue::JSON_OBJECT)
		return false;

	if (hasKey(*posNode, "x") && hasKey(*posNode, "y") && !hasKey(*posNode, "anchor")
		&& !hasKey(*posNode, "anchorTag") && !hasKey(*posNode, "anchorCheckId") && !hasKey(*posNode, "anchorClusterTier"))
	{
		outPos.x = static_cast<Real>(optDouble(*posNode, "x", 0.0));
		outPos.y = static_cast<Real>(optDouble(*posNode, "y", 0.0));
		outPos.z = TheTerrainLogic ? TheTerrainLogic->getGroundHeight(outPos.x, outPos.y) : 0.0f;
		return true;
	}

	Coord3D base;
	base.zero();
	bool haveBase = false;

	const std::string anchorTag = optString(*posNode, "anchorTag", "");
	const std::string anchorCheck = optString(*posNode, "anchorCheckId", "");
	const std::string anchorTier = toLowerCopy(optString(*posNode, "anchorClusterTier", ""));
	const bool hasExplicitAnchor = hasKey(*posNode, "anchor") || !anchorTag.empty() || !anchorCheck.empty() || !anchorTier.empty();
	const std::string rawAnchor = optString(*posNode, "anchor", "player_start");
	const std::string anchor = toLowerCopy(rawAnchor);

	if (!anchorTag.empty())
	{
		Object* o = findTaggedObject(anchorTag);
		if (o != nullptr && !o->isEffectivelyDead() && o->getPosition() != nullptr)
		{
			base = *o->getPosition();
			haveBase = true;
		}
	}
	else if (!anchorCheck.empty() && TheGameLogic != nullptr)
	{
		for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
		{
			if (!obj->isEffectivelyDead() && obj->getArchipelagoCheckId().compareNoCase(anchorCheck.c_str()) == 0 && obj->getPosition())
			{
				base = *obj->getPosition();
				haveBase = true;
				break;
			}
		}
	}
	else if (!anchorTier.empty() && TheUnlockableCheckSpawner != nullptr && TheGameLogic != nullptr)
	{
		for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
		{
			if (obj->isEffectivelyDead() || !TheUnlockableCheckSpawner->isSpawnedUnit(obj) || !obj->getPosition())
				continue;
			std::string tier = toLowerCopy(TheUnlockableCheckSpawner->getCampTier(obj).str());
			if (tier.empty())
				tier = "medium";
			if (tier == anchorTier)
			{
				base = *obj->getPosition();
				haveBase = true;
				break;
			}
		}
	}
	else if (anchor == "local_cc")
	{
		if (Object* cc = findLocalCommandCenter())
		{
			if (cc->getPosition())
			{
				base = *cc->getPosition();
				haveBase = true;
			}
		}
	}
	else if (anchor == "player_start")
	{
		if (TheTerrainLogic != nullptr)
		{
			if (Waypoint* wp = TheTerrainLogic->getWaypointByName(AsciiString("Player_1_Start")))
			{
				base = *wp->getLocation();
				haveBase = true;
			}
		}
		if (!haveBase && !hasExplicitAnchor)
		{
			if (Object* cc = findLocalCommandCenter())
			{
				if (cc->getPosition())
				{
					base = *cc->getPosition();
					haveBase = true;
				}
			}
		}
	}
	else if (!rawAnchor.empty() && TheTerrainLogic != nullptr)
	{
		if (Waypoint* wp = TheTerrainLogic->getWaypointByName(AsciiString(rawAnchor.c_str())))
		{
			base = *wp->getLocation();
			haveBase = true;
		}
	}

	if (!haveBase)
		return false;

	outPos.x = base.x + static_cast<Real>(optDouble(*posNode, "dx", 0.0));
	outPos.y = base.y + static_cast<Real>(optDouble(*posNode, "dy", 0.0));
	outPos.z = TheTerrainLogic ? TheTerrainLogic->getGroundHeight(outPos.x, outPos.y) : base.z;
	return true;
}

bool APTestFixture::findLegalBuildPositionNear(Object* builder, const ThingTemplate* what, const Coord3D& center, Coord3D& outPos) const
{
	Player* local = getLocalPlayer();
	if (TheBuildAssistant == nullptr || TheTerrainLogic == nullptr || local == nullptr || what == nullptr)
		return false;

	const UnsignedInt checkOpts = BuildAssistant::TERRAIN_RESTRICTIONS
		| BuildAssistant::CLEAR_PATH
		| BuildAssistant::NO_OBJECT_OVERLAP
		| BuildAssistant::SHROUD_REVEALED;

	for (int ring = 0; ring <= 24; ++ring)
	{
		const Real radius = static_cast<Real>(ring) * 55.0f;
		const int samples = (ring == 0) ? 1 : (ring * 8);
		for (int s = 0; s < samples; ++s)
		{
			const Real theta = (2.0f * 3.14159265f * static_cast<Real>(s)) / static_cast<Real>(samples);
			Coord3D cand;
			cand.x = center.x + std::cos(theta) * radius;
			cand.y = center.y + std::sin(theta) * radius;
			cand.z = TheTerrainLogic->getGroundHeight(cand.x, cand.y);
			if (TheBuildAssistant->isLocationLegalToBuild(&cand, what, 0.0f, checkOpts, builder, local) == LBC_OK)
			{
				outPos = cand;
				return true;
			}
		}
	}
	if (builder != nullptr && builder->getPosition() != nullptr)
	{
		const Coord3D& bPos = *builder->getPosition();
		for (int ring = 1; ring <= 20; ++ring)
		{
			const Real radius = static_cast<Real>(ring) * 55.0f;
			const int samples = ring * 8;
			for (int s = 0; s < samples; ++s)
			{
				const Real theta = (2.0f * 3.14159265f * static_cast<Real>(s)) / static_cast<Real>(samples);
				Coord3D cand;
				cand.x = bPos.x + std::cos(theta) * radius;
				cand.y = bPos.y + std::sin(theta) * radius;
				cand.z = TheTerrainLogic->getGroundHeight(cand.x, cand.y);
				if (TheBuildAssistant->isLocationLegalToBuild(&cand, what, 0.0f, checkOpts, builder, local) == LBC_OK)
				{
					outPos = cand;
					return true;
				}
			}
		}
	}
	return false;
}

std::string APTestFixture::buildTelemetryJsonFields(bool includeWallClockMs) const
{
	const UnsignedInt frame = TheGameLogic ? TheGameLogic->getFrame() : m_totalFramesObserved;
	const ULONGLONG wallMs = ::GetTickCount64() - m_startTickMs;
	Player* local = getLocalPlayer();
	const UnsignedInt cash = (local && local->getMoney()) ? local->getMoney()->countMoney() : 0u;
	const Int moneyEarned = (local && local->getScoreKeeper()) ? local->getScoreKeeper()->getTotalMoneyEarned() : 0;
	const Int moneySpent = (local && local->getScoreKeeper()) ? local->getScoreKeeper()->getTotalMoneySpent() : 0;

	Int supplyBoxesRemaining = 0;
	Int homeSupplyBoxesRemaining = 0;
	Real bestHomeDockDistSq = 500.0f * 500.0f;
	const Int boxValue = TheGlobalData ? TheGlobalData->m_baseValuePerSupplyBox : 75;
	Int armyCount = 0;
	Int armyTotalCost = 0;
	Int mobileCombatCount = 0;
	Int mobileCombatCost = 0;
	Int builderCount = 0;
	Int idleBuilderCount = 0;
	Int harvesterCount = 0;
	Real ccHpSum = 0.0f;
	Real ccMaxHpSum = 0.0f;
	Int ccCount = 0;
	Real prodHpSum = 0.0f;
	Real prodMaxHpSum = 0.0f;
	Int prodCount = 0;
	Int waveEnemyCount = 0;
	Int waveEnemyCost = 0;
	Real waveSumX = 0.0f;
	Real waveSumY = 0.0f;
	std::map<std::string, Int> localStructures;
	std::map<std::string, Int> localCompletedStructures;
	std::map<std::string, Int> localArmyTemplates;
	std::map<std::string, Int> waveEnemyTemplates;
	std::set<std::string> readySpecialPowers;
	std::ostringstream spTimersArr;
	std::ostringstream techBuildingsArr;
	std::ostringstream garrisonableArr;
	std::ostringstream damagedStructuresArr;
	std::ostringstream unfinishedStructuresArr;
	std::ostringstream visibleEnemyStructuresArr;
	bool firstSpTimer = true;
	bool firstTech = true;
	bool firstGarr = true;
	bool firstDamaged = true;
	bool firstUnfinished = true;
	bool firstVisEnemy = true;
	spTimersArr << std::fixed << std::setprecision(4) << '[';
	techBuildingsArr << std::fixed << std::setprecision(1) << '[';
	garrisonableArr << std::fixed << std::setprecision(1) << '[';
	damagedStructuresArr << std::fixed << std::setprecision(1) << '[';
	unfinishedStructuresArr << std::fixed << std::setprecision(1) << '[';
	visibleEnemyStructuresArr << std::fixed << std::setprecision(1) << '[';

	Coord3D baseAnchor;
	baseAnchor.zero();
	bool haveBaseAnchor = false;
	if (Object* cc = findLocalCommandCenter())
	{
		if (cc->getPosition())
		{
			baseAnchor = *cc->getPosition();
			haveBaseAnchor = true;
		}
	}
	else if (TheTerrainLogic != nullptr)
	{
		if (Waypoint* wp = TheTerrainLogic->getWaypointByName(AsciiString("Player_1_Start")))
		{
			baseAnchor = *wp->getLocation();
			haveBaseAnchor = true;
		}
	}
	const Real threatRadiusSq = static_cast<Real>(m_baseThreatRadius) * static_cast<Real>(m_baseThreatRadius);
	const Real garrisonSearchRadiusSq = 2200.0f * 2200.0f;

	// Pre-collect AP-spawned AngryMob check nexus positions/teams so child mob members
	// never pollute enemyWavePressureNearBase telemetry.
	std::vector<Coord3D> apAngryMobPositions;
	std::set<Team*> apAngryMobTeams;
	if (TheUnlockableCheckSpawner != nullptr && TheGameLogic != nullptr)
	{
		for (size_t i = 0; i < TheUnlockableCheckSpawner->m_spawnedUnits.size(); ++i)
		{
			Object* sObj = TheGameLogic->findObjectByID(TheUnlockableCheckSpawner->m_spawnedUnits[i].objectId);
			if (sObj == nullptr || sObj->isEffectivelyDead() || sObj->getTemplate() == nullptr)
				continue;
			const std::string stName = sObj->getTemplate()->getName().str();
			if (stName.find("AngryMob") != std::string::npos)
			{
				if (sObj->getPosition())
					apAngryMobPositions.push_back(*sObj->getPosition());
				if (sObj->getTeam())
					apAngryMobTeams.insert(sObj->getTeam());
			}
		}
	}

	static const NameKeyType supplyDockKey = TheNameKeyGenerator
		? TheNameKeyGenerator->nameToKey("SupplyWarehouseDockUpdate")
		: NAMEKEY_INVALID;

	if (TheGameLogic != nullptr)
	{
		Player* neutral = ThePlayerList ? ThePlayerList->getNeutralPlayer() : nullptr;
		for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
		{
			if (obj->isEffectivelyDead())
				continue;

			if (supplyDockKey != NAMEKEY_INVALID)
			{
				if (SupplyWarehouseDockUpdate* dock = static_cast<SupplyWarehouseDockUpdate*>(obj->findUpdateModule(supplyDockKey)))
				{
					const Int boxes = dock->getBoxesStored();
					if (boxes > 0)
						supplyBoxesRemaining += boxes;
					Player* dCtrl = obj->getControllingPlayer();
					const Bool isNonCombatantDockOwner = (dCtrl == nullptr || dCtrl == neutral || dCtrl->getSide().isEmpty() || dCtrl->getSide().compareNoCase("Civilian") == 0);
					const Coord3D* dPos = obj->getPosition();
					if (haveBaseAnchor && isNonCombatantDockOwner && dPos != nullptr)
					{
						const Real dx = dPos->x - baseAnchor.x;
						const Real dy = dPos->y - baseAnchor.y;
						const Real distSq = dx * dx + dy * dy;
						if (distSq <= bestHomeDockDistSq)
						{
							bestHomeDockDistSq = distSq;
							homeSupplyBoxesRemaining = boxes > 0 ? boxes : 0;
						}
					}
				}
			}

			Player* ctrl = obj->getControllingPlayer();
			const std::string objTname = obj->getTemplate() ? obj->getTemplate()->getName().str() : "";
			const Coord3D* objPos = obj->getPosition();

			// Track capturable tech buildings (oil derricks, tech pads) across all owners.
			if (objPos != nullptr && obj->isKindOf(KINDOF_TECH_BUILDING) && !obj->isKindOf(KINDOF_IMMUNE_TO_CAPTURE)
				&& !obj->testStatus(OBJECT_STATUS_SOLD))
			{
				BodyModuleInterface* tbBody = obj->getBodyModule();
				const Real tbHp = tbBody ? tbBody->getHealth() : 0.0f;
				const Real tbMaxHp = tbBody ? tbBody->getMaxHealth() : 0.0f;
				const double tbHpPct = tbMaxHp > 0.0f ? ((static_cast<double>(tbHp) / static_cast<double>(tbMaxHp)) * 100.0) : 0.0;
				const char* tbOwner = (ctrl == local && local != nullptr) ? "local"
					: (ctrl == neutral ? "neutral"
					: ((local != nullptr && ctrl != nullptr && local->getRelationship(obj->getTeam()) == ENEMIES) ? "enemy" : "other"));
				if (!firstTech)
					techBuildingsArr << ',';
				firstTech = false;
				techBuildingsArr << "{\"objectId\":" << static_cast<int>(obj->getID())
					<< ",\"template\":" << jsonQuote(objTname)
					<< ",\"owner\":" << jsonQuote(tbOwner)
					<< ",\"x\":" << objPos->x
					<< ",\"y\":" << objPos->y
					<< ",\"hpPct\":" << tbHpPct
					<< '}';
			}

			if (ctrl == local && local != nullptr)
			{
				BodyModuleInterface* body = obj->getBodyModule();
				const Real hp = body ? body->getHealth() : 0.0f;
				const Real maxHp = body ? body->getMaxHealth() : 0.0f;
				const double hpPct = maxHp > 0.0f ? ((static_cast<double>(hp) / static_cast<double>(maxHp)) * 100.0) : 0.0;

				if (obj->isKindOf(KINDOF_STRUCTURE))
				{
					const Bool underCon = obj->testStatus(OBJECT_STATUS_UNDER_CONSTRUCTION);
					const Bool isSold = obj->testStatus(OBJECT_STATUS_SOLD);
					if (!isSold)
					{
						if (!objTname.empty())
						{
							++localStructures[objTname];
							if (!underCon)
								++localCompletedStructures[objTname];
						}
						if (underCon && objPos != nullptr)
						{
							if (!firstUnfinished)
								unfinishedStructuresArr << ',';
							firstUnfinished = false;
							unfinishedStructuresArr << "{\"objectId\":" << static_cast<int>(obj->getID())
								<< ",\"template\":" << jsonQuote(objTname)
								<< ",\"x\":" << objPos->x
								<< ",\"y\":" << objPos->y
								<< ",\"hpPct\":" << hpPct
								<< '}';
						}
						if (!underCon && objPos != nullptr && maxHp > 0.0f && hp < maxHp * 0.98f)
						{
							if (!firstDamaged)
								damagedStructuresArr << ',';
							firstDamaged = false;
							damagedStructuresArr << "{\"objectId\":" << static_cast<int>(obj->getID())
								<< ",\"template\":" << jsonQuote(objTname)
								<< ",\"x\":" << objPos->x
								<< ",\"y\":" << objPos->y
								<< ",\"hp\":" << hp
								<< ",\"maxHp\":" << maxHp
								<< ",\"hpPct\":" << hpPct
								<< '}';
						}
						if (!underCon && objPos != nullptr)
						{
							if (ContainModuleInterface* c = obj->getContain())
							{
								const Int maxSlots = c->getContainMax();
								if (maxSlots > 0 && (c->isGarrisonable() || c->isTunnelContain() || c->isPassengerAllowedToFire()
									|| objTname.find("InternetCenter") != std::string::npos))
								{
									const Int curCnt = static_cast<Int>(c->getContainCount());
									const Int openSlots = std::max(0, maxSlots - curCnt);
									if (!firstGarr)
										garrisonableArr << ',';
									firstGarr = false;
									garrisonableArr << "{\"objectId\":" << static_cast<int>(obj->getID())
										<< ",\"template\":" << jsonQuote(objTname)
										<< ",\"owner\":\"local\""
										<< ",\"x\":" << objPos->x
										<< ",\"y\":" << objPos->y
										<< ",\"count\":" << curCnt
										<< ",\"max\":" << maxSlots
										<< ",\"openSlots\":" << openSlots
										<< ",\"isTunnel\":" << (c->isTunnelContain() ? "true" : "false")
										<< ",\"hpPct\":" << hpPct
										<< '}';
								}
							}
						}
					}
					if (obj->isKindOf(KINDOF_COMMANDCENTER))
					{
						++ccCount;
						ccHpSum += hp;
						ccMaxHpSum += maxHp;
					}
					if (obj->getProductionUpdateInterface() != nullptr && !obj->isKindOf(KINDOF_COMMANDCENTER))
					{
						++prodCount;
						prodHpSum += hp;
						prodMaxHpSum += maxHp;
					}
				}
				else if (obj->isKindOf(KINDOF_DOZER))
				{
					++builderCount;
					if (isActivelyFerryingWorker(obj))
					{
						++harvesterCount;
					}
					else
					{
						AIUpdateInterface* dAiIf = obj->getAIUpdateInterface();
						DozerAIInterface* dozerAi = dAiIf ? dAiIf->getDozerAIInterface() : nullptr;
						if (dozerAi == nullptr || dozerAi->getCurrentTask() == DOZER_TASK_INVALID)
							++idleBuilderCount;
					}
				}
				else if (obj->isKindOf(KINDOF_HARVESTER))
				{
					++harvesterCount;
				}
				else if ((obj->isKindOf(KINDOF_INFANTRY) || obj->isKindOf(KINDOF_VEHICLE) || obj->isKindOf(KINDOF_AIRCRAFT))
					&& !obj->isKindOf(KINDOF_HARVESTER)
					&& obj->getAIUpdateInterface() != nullptr
					&& !obj->isKindOf(KINDOF_EMP_HARDENED)
					&& !obj->isKindOf(KINDOF_DRONE)
					&& !obj->isKindOf(KINDOF_PARACHUTE)
					&& objTname.compare(0, 13, "ToxicInfantry") != 0
					&& objTname != "ChinaArtilleryCannon"
					&& !isStingerOrTurretCrewName(objTname))
				{
					if (isStructureContainedInfantry(obj))
					{
						// Keep player-trained garrisoned infantry visible in localArmyTemplates
						// so bot garrison replenishment math stays aligned, while excluding
						// stationary turret/structure-bound infantry from armyCount/mobileCombatCount.
						if (obj->getTemplate())
							++localArmyTemplates[objTname];
					}
					else
					{
						++armyCount;
						const Int unitCost = obj->getTemplate() ? obj->getTemplate()->calcCostToBuild(local) : 0;
						if (obj->getTemplate())
						{
							armyTotalCost += unitCost;
							++localArmyTemplates[objTname];
						}
						if (isArmedMobileCombatUnit(obj, objTname))
						{
							++mobileCombatCount;
							mobileCombatCost += unitCost;
						}
					}
				}

				// Record genuinely ready, unlocked, non-forced special powers owned by completed local objects
				// (both CommandSet buttons AND shortcut General's Powers registered in SpecialPowerStore).
				if (TheSpecialPowerStore != nullptr && !obj->isDisabled() && !obj->testStatus(OBJECT_STATUS_UNDER_CONSTRUCTION) && !obj->testStatus(OBJECT_STATUS_SOLD))
				{
					if (TheControlBar != nullptr)
					{
						if (const CommandSet* cs = TheControlBar->findCommandSet(obj->getCommandSetString()))
						{
							for (Int bi = 0; bi < MAX_COMMANDS_PER_SET; ++bi)
							{
								const CommandButton* btn = cs->getCommandButton(bi);
								if (btn == nullptr)
									continue;
								const SpecialPowerTemplate* spTmpl = btn->getSpecialPowerTemplate();
								if (spTmpl == nullptr)
									continue;
								if (spTmpl->getSpecialPowerType() == SPECIAL_INFANTRY_CAPTURE_BUILDING
									|| spTmpl->getSpecialPowerType() == SPECIAL_BLACKLOTUS_CAPTURE_BUILDING)
								{
									continue;
								}
								if (spTmpl->getRequiredScience() != SCIENCE_INVALID && !local->hasScience(spTmpl->getRequiredScience()))
									continue;
								SpecialPowerModuleInterface* spMod = obj->getSpecialPowerModule(spTmpl);
								if (spMod != nullptr && spMod->isReady()
									&& TheSpecialPowerStore->canUseSpecialPower(obj, spTmpl)
									&& TheControlBar->getCommandAvailability(btn, obj, nullptr) == COMMAND_AVAILABLE)
								{
									readySpecialPowers.insert(spTmpl->getName().str());
								}
							}
						}
					}
					const Int numSp = TheSpecialPowerStore->getNumSpecialPowers();
					for (Int si = 0; si < numSp; ++si)
					{
						const SpecialPowerTemplate* spTmpl = TheSpecialPowerStore->getSpecialPowerTemplateByIndex(static_cast<UnsignedInt>(si));
						if (spTmpl == nullptr)
							continue;
						if (spTmpl->getSpecialPowerType() == SPECIAL_INFANTRY_CAPTURE_BUILDING
							|| spTmpl->getSpecialPowerType() == SPECIAL_BLACKLOTUS_CAPTURE_BUILDING)
						{
							continue;
						}
						SpecialPowerModuleInterface* spMod = obj->getSpecialPowerModule(spTmpl);
						if (spMod == nullptr || !spMod->isReady())
							continue;
						if (spTmpl->getRequiredScience() != SCIENCE_INVALID && !local->hasScience(spTmpl->getRequiredScience()))
							continue;
						if (TheUnlockRegistry != nullptr && TheArchipelagoState != nullptr
							&& TheUnlockRegistry->findGroupForTemplate(spTmpl->getName()) != nullptr
							&& !TheArchipelagoState->isUnitUnlocked(spTmpl->getName()))
						{
							continue;
						}
						if (TheSpecialPowerStore->canUseSpecialPower(obj, spTmpl))
						{
							readySpecialPowers.insert(spTmpl->getName().str());
						}
					}
					for (Int si = 0; si < numSp; ++si)
					{
						const SpecialPowerTemplate* spTmpl = TheSpecialPowerStore->getSpecialPowerTemplateByIndex(static_cast<UnsignedInt>(si));
						if (spTmpl == nullptr)
							continue;
						SpecialPowerModuleInterface* spMod = obj->getSpecialPowerModule(spTmpl);
						if (spMod == nullptr)
							continue;
						if (!firstSpTimer)
							spTimersArr << ',';
						firstSpTimer = false;
						spTimersArr << "{\"objectId\":" << static_cast<int>(obj->getID())
							<< ",\"template\":" << jsonQuote(objTname)
							<< ",\"power\":" << jsonQuote(spTmpl->getName().str())
							<< ",\"readyFrame\":" << spMod->getReadyFrame()
							<< ",\"percentReady\":" << spMod->getPercentReady()
							<< ",\"isReady\":" << (spMod->isReady() ? "true" : "false")
							<< '}';
					}
				}
			}
			else if (ctrl == neutral && local != nullptr && objPos != nullptr
				&& obj->isKindOf(KINDOF_STRUCTURE) && !obj->testStatus(OBJECT_STATUS_UNDER_CONSTRUCTION) && !obj->testStatus(OBJECT_STATUS_SOLD))
			{
				if (ContainModuleInterface* c = obj->getContain())
				{
					const Int maxSlots = c->getContainMax();
					if (maxSlots > 0 && c->isGarrisonable())
					{
						const Player* apparent = c->getApparentControllingPlayer(local);
						if (apparent == nullptr || apparent == neutral || apparent == local)
						{
							bool inRange = !haveBaseAnchor;
							if (haveBaseAnchor)
							{
								const Real gdx = objPos->x - baseAnchor.x;
								const Real gdy = objPos->y - baseAnchor.y;
								inRange = (gdx * gdx + gdy * gdy) <= garrisonSearchRadiusSq;
							}
							if (inRange)
							{
								BodyModuleInterface* gBody = obj->getBodyModule();
								const Real gHp = gBody ? gBody->getHealth() : 0.0f;
								const Real gMaxHp = gBody ? gBody->getMaxHealth() : 0.0f;
								const double gHpPct = gMaxHp > 0.0f ? ((static_cast<double>(gHp) / static_cast<double>(gMaxHp)) * 100.0) : 0.0;
								const Int curCnt = static_cast<Int>(c->getContainCount());
								const Int openSlots = std::max(0, maxSlots - curCnt);
								if (!firstGarr)
									garrisonableArr << ',';
								firstGarr = false;
								garrisonableArr << "{\"objectId\":" << static_cast<int>(obj->getID())
									<< ",\"template\":" << jsonQuote(objTname)
									<< ",\"owner\":\"neutral\""
									<< ",\"x\":" << objPos->x
									<< ",\"y\":" << objPos->y
									<< ",\"count\":" << curCnt
									<< ",\"max\":" << maxSlots
									<< ",\"openSlots\":" << openSlots
									<< ",\"isTunnel\":false"
									<< ",\"hpPct\":" << gHpPct
									<< '}';
							}
						}
					}
				}
			}
			else if (local != nullptr && ctrl != nullptr && ctrl != neutral
				&& local->getRelationship(obj->getTeam()) == ENEMIES)
			{
				// Fog-of-war honest enemy structure telemetry (only CLEAR, PARTIAL_CLEAR, or FOGGED).
				// Exclude neutral/garrisoned civilian houses, bridges, tech props, and 0-HP rubble so
				// pushing armies only target enemy faction buildings (KINDOF_MP_COUNT_FOR_VICTORY) and GLA holes.
				if (obj->isKindOf(KINDOF_STRUCTURE)
					&& !obj->testStatus(OBJECT_STATUS_SOLD)
					&& !obj->testStatus(OBJECT_STATUS_DESTROYED)
					&& !obj->isKindOf(KINDOF_BRIDGE)
					&& !obj->isKindOf(KINDOF_LANDMARK_BRIDGE)
					&& !obj->isKindOf(KINDOF_BRIDGE_TOWER)
					&& !obj->isKindOf(KINDOF_TECH_BUILDING)
					&& objPos != nullptr)
				{
					const bool isSw = obj->isKindOf(KINDOF_FS_SUPERWEAPON)
						|| objTname.find("ParticleCannon") != std::string::npos
						|| objTname.find("NuclearMissile") != std::string::npos
						|| objTname.find("ScudStorm") != std::string::npos;
					const bool isDef = obj->isKindOf(KINDOF_FS_BASE_DEFENSE);
					const bool isProd = (obj->getProductionUpdateInterface() != nullptr) || obj->isKindOf(KINDOF_COMMANDCENTER);
					const bool countsForVic = obj->isKindOf(KINDOF_MP_COUNT_FOR_VICTORY) ? true : false;
					const bool isRebuildHole = obj->isKindOf(KINDOF_REBUILD_HOLE) ? true : false;
					if (!countsForVic && !isSw && !isDef && !isProd && !isRebuildHole)
						continue;

					const ObjectShroudStatus ss = obj->getShroudedStatus(local->getPlayerIndex());
					if (ss == OBJECTSHROUD_CLEAR || ss == OBJECTSHROUD_PARTIAL_CLEAR || ss == OBJECTSHROUD_FOGGED)
					{
						const bool hiddenStealth = obj->testStatus(OBJECT_STATUS_STEALTHED)
							&& !obj->testStatus(OBJECT_STATUS_DETECTED)
							&& !obj->testStatus(OBJECT_STATUS_DISGUISED);
						if (!hiddenStealth)
						{
							BodyModuleInterface* eBody = obj->getBodyModule();
							const Real eHp = eBody ? eBody->getHealth() : 0.0f;
							const Real eMaxHp = eBody ? eBody->getMaxHealth() : 0.0f;
							if (eHp <= 0.5f || eMaxHp <= 0.0f)
								continue;
							const double eHpPct = (static_cast<double>(eHp) / static_cast<double>(eMaxHp)) * 100.0;
							if (!firstVisEnemy)
								visibleEnemyStructuresArr << ',';
							firstVisEnemy = false;
							visibleEnemyStructuresArr << "{\"objectId\":" << static_cast<int>(obj->getID())
								<< ",\"template\":" << jsonQuote(objTname)
								<< ",\"x\":" << objPos->x
								<< ",\"y\":" << objPos->y
								<< ",\"hpPct\":" << eHpPct
								<< ",\"shroud\":" << jsonQuote(ss == OBJECTSHROUD_FOGGED ? "fogged" : "clear")
								<< ",\"isSuperweapon\":" << (isSw ? "true" : "false")
								<< ",\"isDefense\":" << (isDef ? "true" : "false")
								<< ",\"isProducer\":" << (isProd ? "true" : "false")
								<< ",\"countsForVictory\":" << (countsForVic ? "true" : "false")
								<< ",\"isRebuildHole\":" << (isRebuildHole ? "true" : "false")
								<< '}';
						}
					}
				}
				else if (haveBaseAnchor && objPos != nullptr
					&& (obj->isKindOf(KINDOF_INFANTRY) || obj->isKindOf(KINDOF_VEHICLE) || obj->isKindOf(KINDOF_AIRCRAFT))
					&& !(TheUnlockableCheckSpawner && TheUnlockableCheckSpawner->isSpawnedUnit(obj)))
				{
					// Exclude Anthrax death-effect dummy units and AP-check Angry Mob child members.
					if (objTname.compare(0, 13, "ToxicInfantry") == 0)
						continue;
					if (objTname.compare(0, 19, "GLAInfantryAngryMob") == 0)
					{
						bool isApMobChild = (apAngryMobTeams.find(obj->getTeam()) != apAngryMobTeams.end());
						if (!isApMobChild)
						{
							for (size_t mi = 0; mi < apAngryMobPositions.size(); ++mi)
							{
								const Real mdx = objPos->x - apAngryMobPositions[mi].x;
								const Real mdy = objPos->y - apAngryMobPositions[mi].y;
								if ((mdx * mdx + mdy * mdy) <= (650.0f * 650.0f))
								{
									isApMobChild = true;
									break;
								}
							}
						}
						if (isApMobChild)
							continue;
					}
					const Real dx = objPos->x - baseAnchor.x;
					const Real dy = objPos->y - baseAnchor.y;
					if ((dx * dx + dy * dy) <= threatRadiusSq)
					{
						++waveEnemyCount;
						waveSumX += objPos->x;
						waveSumY += objPos->y;
						if (obj->getTemplate())
						{
							waveEnemyCost += obj->getTemplate()->calcCostToBuild(ctrl);
							++waveEnemyTemplates[objTname];
						}
					}
				}
			}
		}
	}
	spTimersArr << ']';
	techBuildingsArr << ']';
	garrisonableArr << ']';
	damagedStructuresArr << ']';
	unfinishedStructuresArr << ']';
	visibleEnemyStructuresArr << ']';

	std::ostringstream readySpArr;
	readySpArr << '[';
	bool firstSp = true;
	for (std::set<std::string>::const_iterator it = readySpecialPowers.begin(); it != readySpecialPowers.end(); ++it)
	{
		if (!firstSp)
			readySpArr << ',';
		firstSp = false;
		readySpArr << jsonQuote(*it);
	}
	readySpArr << ']';

	bool hasCaptureUpgrade = false;
	if (local != nullptr && TheUpgradeCenter != nullptr)
	{
		if (const UpgradeTemplate* capUpg = TheUpgradeCenter->findUpgrade(AsciiString("Upgrade_InfantryCaptureBuilding")))
			hasCaptureUpgrade = (local->hasUpgradeComplete(capUpg) == TRUE);
	}
	const Int sciPoints = local ? local->getSciencePurchasePoints() : 0;
	const Int skillPoints = local ? local->getSkillPoints() : 0;
	const Int rankLevel = local ? local->getRankLevel() : 1;
	const Int extraBuildersGranted = (TheArchipelagoState && local) ? TheArchipelagoState->getExtraStartingBuilderCount(local) : 0;
	const Int secondaryIncomeBoostPct = (TheArchipelagoState && local) ? TheArchipelagoState->getSecondaryIncomeBoostPercent(local) : 0;
	const Int cooldownReductionPct = (TheArchipelagoState && local) ? TheArchipelagoState->getCooldownReductionPercent(local) : 0;
	const Int medalsRequiredForBoss = TheArchipelagoState ? TheArchipelagoState->getMedalsRequiredForBoss() : 7;
	const Int capturedBuildingCount = TheArchipelagoState
		? static_cast<Int>(TheArchipelagoState->getCapturedBuildingState().size()) : 0;
	const Int powerProd = (local && local->getEnergy()) ? local->getEnergy()->getProduction() : 0;
	const Int powerCons = (local && local->getEnergy()) ? local->getEnergy()->getConsumption() : 0;
	const bool powerOk = (local && local->getEnergy()) ? (local->getEnergy()->hasSufficientPower() == TRUE) : true;

	std::ostringstream waveCentroidJson;
	if (waveEnemyCount > 0)
	{
		waveCentroidJson << std::fixed << std::setprecision(1)
			<< "{\"x\":" << (waveSumX / static_cast<Real>(waveEnemyCount))
			<< ",\"y\":" << (waveSumY / static_cast<Real>(waveEnemyCount))
			<< '}';
	}
	else
	{
		waveCentroidJson << "null";
	}

	std::ostringstream baseAnchorJson;
	if (haveBaseAnchor)
	{
		baseAnchorJson << std::fixed << std::setprecision(1)
			<< "{\"x\":" << baseAnchor.x << ",\"y\":" << baseAnchor.y << '}';
	}
	else
	{
		baseAnchorJson << "null";
	}

	const double ccHpPct = (ccMaxHpSum > 0.0f) ? ((static_cast<double>(ccHpSum) / static_cast<double>(ccMaxHpSum)) * 100.0) : 0.0;
	const double prodHpPct = (prodMaxHpSum > 0.0f) ? ((static_cast<double>(prodHpSum) / static_cast<double>(prodMaxHpSum)) * 100.0) : 0.0;

	Int spawnedAlive = 0;
	const Int configuredTotal = TheUnlockableCheckSpawner
		? static_cast<Int>(TheUnlockableCheckSpawner->m_currentMapAllCheckIds.size())
		: 0;
	Int completedOnMap = 0;
	if (TheUnlockableCheckSpawner != nullptr && TheArchipelagoState != nullptr)
	{
		for (size_t i = 0; i < TheUnlockableCheckSpawner->m_currentMapAllCheckIds.size(); ++i)
		{
			if (TheArchipelagoState->isCheckComplete(TheUnlockableCheckSpawner->m_currentMapAllCheckIds[i]))
				++completedOnMap;
		}
	}

	std::ostringstream spawnedUnitsArr;
	spawnedUnitsArr << '[';
	bool firstUnit = true;
	if (TheUnlockableCheckSpawner != nullptr && TheGameLogic != nullptr)
	{
		for (size_t i = 0; i < TheUnlockableCheckSpawner->m_spawnedUnits.size(); ++i)
		{
			const UnlockableCheckSpawner::SpawnedUnitRuntimeEntry& entry = TheUnlockableCheckSpawner->m_spawnedUnits[i];
			Object* o = TheGameLogic->findObjectByID(entry.objectId);
			if (!o || o->isEffectivelyDead())
				continue;
			++spawnedAlive;
			if (!firstUnit)
				spawnedUnitsArr << ',';
			firstUnit = false;
			BodyModuleInterface* body = o->getBodyModule();
			const Real hp = body ? body->getHealth() : 0.0f;
			const Real maxHp = body ? body->getMaxHealth() : 0.0f;
			const double hpPct = maxHp > 0.0f ? ((static_cast<double>(hp) / static_cast<double>(maxHp)) * 100.0) : 0.0;
			AsciiString tier = TheUnlockableCheckSpawner->getCampTier(o);
			spawnedUnitsArr << std::fixed << std::setprecision(1)
				<< "{\"objectId\":" << static_cast<int>(entry.objectId)
				<< ",\"checkId\":" << jsonQuote(o->getArchipelagoCheckId().str())
				<< ",\"template\":" << jsonQuote(o->getTemplate() ? o->getTemplate()->getName().str() : "")
				<< ",\"clusterId\":" << jsonQuote(entry.clusterId.str())
				<< ",\"tier\":" << jsonQuote(tier.isEmpty() ? "medium" : tier.str())
				<< ",\"hp\":" << hp
				<< ",\"maxHp\":" << maxHp
				<< ",\"hpPct\":" << hpPct
				<< ",\"guardX\":" << entry.guardPos.x
				<< ",\"guardY\":" << entry.guardPos.y
				<< "}";
		}
	}
	spawnedUnitsArr << ']';

	std::ostringstream bossEncounterJson;
	if (TheAPBossEncounter)
	{
		const APBossEncounterLogic::TierProfile bt = TheAPBossEncounter->getCurrentTier();
		bossEncounterJson << "{\"active\":" << (TheAPBossEncounter->isActive() ? "true" : "false")
			<< ",\"activeSeals\":" << TheAPBossEncounter->getActiveSealCount()
			<< ",\"tierName\":" << jsonQuote(bt.tierName)
			<< ",\"hpMult\":" << bt.hpMult
			<< ",\"vetLevel\":" << bt.vetLevel
			<< ",\"damageScalar\":" << bt.damageScalar
			<< ",\"buffedUnitCount\":" << TheAPBossEncounter->getBuffedUnitCount()
			<< ",\"activeRevealCount\":" << TheAPBossEncounter->getActiveRevealCount()
			<< ",\"seals\":[";
		for (Int si = 0; si < APBossEncounterLogic::BOSS_SEAL_COUNT; ++si)
		{
			const APBossSealRuntime& seal = TheAPBossEncounter->getSeal(si);
			if (si > 0) bossEncounterJson << ",";
			bossEncounterJson << "{\"slot\":" << si
				<< ",\"status\":" << static_cast<Int>(seal.status)
				<< ",\"scouted\":" << (seal.scoutedByPlayer ? "true" : "false")
				<< ",\"revealActive\":" << (seal.shroudRevealActive ? "true" : "false")
				<< "}";
		}
		bossEncounterJson << "]}";
	}
	else
	{
		bossEncounterJson << "null";
	}

	std::ostringstream out;
	out << std::fixed << std::setprecision(1)
		<< "\"cash\":" << cash
		<< ",\"supplyIncomeTotal\":" << moneyEarned
		<< ",\"moneySpentTotal\":" << moneySpent
		<< ",\"supplyBoxesRemaining\":" << supplyBoxesRemaining
		<< ",\"homeSupplyBoxesRemaining\":" << homeSupplyBoxesRemaining
		<< ",\"supplyValueRemaining\":" << (supplyBoxesRemaining * boxValue)
		<< ",\"hasRadar\":" << ((local && local->hasRadar()) ? "true" : "false")
		<< ",\"radarInterferenceActive\":" << ((TheArchipelagoState && local && TheArchipelagoState->isRadarInterferenceActive(local)) ? "true" : "false")
		<< ",\"productionDelayActive\":" << ((TheArchipelagoState && local && TheArchipelagoState->isProductionDelayTrapActive(local)) ? "true" : "false")
		<< ",\"productionMultiplier\":" << (TheArchipelagoState ? TheArchipelagoState->getProductionMultiplier() : 1.0f)
		<< ",\"armyCount\":" << armyCount
		<< ",\"armyTotalCost\":" << armyTotalCost
		<< ",\"mobileCombatCount\":" << mobileCombatCount
		<< ",\"mobileCombatCost\":" << mobileCombatCost
		<< ",\"builderCount\":" << builderCount
		<< ",\"idleBuilderCount\":" << idleBuilderCount
		<< ",\"harvesterCount\":" << harvesterCount
		<< ",\"localStructures\":" << formatCountMapJson(localStructures)
		<< ",\"localCompletedStructures\":" << formatCountMapJson(localCompletedStructures)
		<< ",\"localUnfinishedStructures\":" << unfinishedStructuresArr.str()
		<< ",\"localArmyTemplates\":" << formatCountMapJson(localArmyTemplates)
		<< ",\"commandCenterCount\":" << ccCount
		<< ",\"commandCenterHpPct\":" << ccHpPct
		<< ",\"productionBuildingCount\":" << prodCount
		<< ",\"productionBuildingHpPct\":" << prodHpPct
		<< ",\"baseAnchor\":" << baseAnchorJson.str()
		<< ",\"sciencePurchasePoints\":" << sciPoints
		<< ",\"skillPoints\":" << skillPoints
		<< ",\"rankLevel\":" << rankLevel
		<< ",\"extraBuildersGranted\":" << extraBuildersGranted
		<< ",\"secondaryIncomeBoostPct\":" << secondaryIncomeBoostPct
		<< ",\"cooldownReductionPct\":" << cooldownReductionPct
		<< ",\"medalsRequiredForBoss\":" << medalsRequiredForBoss
		<< ",\"capturedBuildingCount\":" << capturedBuildingCount
		<< ",\"powerProduction\":" << powerProd
		<< ",\"powerConsumption\":" << powerCons
		<< ",\"hasSufficientPower\":" << (powerOk ? "true" : "false")
		<< ",\"hasCaptureUpgrade\":" << (hasCaptureUpgrade ? "true" : "false")
		<< ",\"readySpecialPowers\":" << readySpArr.str()
		<< ",\"specialPowerTimers\":" << spTimersArr.str()
		<< ",\"neutralTechBuildings\":" << techBuildingsArr.str()
		<< ",\"bossEncounter\":" << bossEncounterJson.str()
		<< ",\"garrisonableBuildings\":" << garrisonableArr.str()
		<< ",\"localDamagedStructures\":" << damagedStructuresArr.str()
		<< ",\"visibleEnemyStructures\":" << visibleEnemyStructuresArr.str()
		<< ",\"enemyWavePressureNearBase\":{\"unitCount\":" << waveEnemyCount << ",\"totalCost\":" << waveEnemyCost << ",\"radius\":" << m_baseThreatRadius << ",\"centroid\":" << waveCentroidJson.str() << ",\"templates\":" << formatCountMapJson(waveEnemyTemplates) << "}"
		<< ",\"spawnedChecks\":{\"alive\":" << spawnedAlive << ",\"completed\":" << completedOnMap << ",\"total\":" << configuredTotal << ",\"units\":" << spawnedUnitsArr.str() << "}"
		<< ",\"counters\":{\"checkKills\":" << m_checkKillCount
		<< ",\"lockRefusals\":" << m_lockRefusalCount
		<< ",\"bridgeUnlocks\":" << m_bridgeUnlockCount
		<< ",\"saves\":" << m_saveCount
		<< ",\"loads\":" << m_loadCount
		<< ",\"assertionsPassed\":" << m_assertionsPassed
		<< ",\"assertionsFailed\":" << m_assertionsFailed
		<< ",\"actionsExecuted\":" << m_actionsExecuted
		<< ",\"victory\":" << (m_observedVictory ? "true" : "false")
		<< ",\"defeat\":" << (m_observedDefeat ? "true" : "false")
		<< "}"
		<< ",\"qol\":{\"borderlessWindow\":" << ((TheGlobalData && TheGlobalData->m_borderlessWindow) ? "true" : "false")
		<< ",\"disableZoomLimit\":" << ((TheGlobalData && TheGlobalData->m_disableZoomLimit) ? "true" : "false")
		<< ",\"effectiveZoomLimited\":" << ((TheTacticalView == nullptr || TheTacticalView->isZoomLimited()) ? "true" : "false")
		<< ",\"defaultMaxCameraHeight\":" << (TheGlobalData ? TheGlobalData->m_defaultMaxCameraHeight : 0.0f)
		<< ",\"maxCameraHeight\":" << (TheGlobalData ? TheGlobalData->m_maxCameraHeight : 0.0f)
		<< ",\"minCameraHeight\":" << (TheGlobalData ? TheGlobalData->m_minCameraHeight : 0.0f)
		<< ",\"viewDefaultHeightAboveGround\":" << (TheTacticalView ? TheTacticalView->getDefaultHeightAboveGround() : 0.0f)
		<< ",\"viewHeightAboveGround\":" << (TheTacticalView ? TheTacticalView->getHeightAboveGround() : 0.0f)
		<< ",\"viewMaxHeightAboveGround\":" << (TheTacticalView ? TheTacticalView->getMaxHeightAboveGround() : 0.0f)
		<< ",\"playAudioInBackground\":" << ((TheAudio && TheAudio->getAudioSettings() && TheAudio->getAudioSettings()->m_playAudioInBackground) ? "true" : "false")
		<< ",\"playAudioInBackgroundOverride\":" << (TheGlobalData ? TheGlobalData->m_playAudioInBackgroundOverride : -1)
		<< ",\"winCursors\":" << ((TheGlobalData && TheGlobalData->m_winCursors) ? "true" : "false")
		<< "}";
	if (includeWallClockMs)
		out << ",\"wallClockMs\":" << wallMs;
	out << ",\"logicFrame\":" << frame;
	return out.str();
}

std::string APTestFixture::buildSpatialTelemetryJsonFields() const
{
	Real mapW = m_mapWidth;
	Real mapH = m_mapHeight;
	if (TheTerrainLogic != nullptr)
	{
		Region3D ext;
		ext.lo.zero();
		ext.hi.zero();
		TheTerrainLogic->getExtent(&ext);
		if (ext.hi.x > ext.lo.x && ext.hi.y > ext.lo.y)
		{
			mapW = ext.hi.x - ext.lo.x;
			mapH = ext.hi.y - ext.lo.y;
		}
	}

	Player* local = getLocalPlayer();
	Player* neutral = ThePlayerList ? ThePlayerList->getNeutralPlayer() : nullptr;

	std::ostringstream docksArr;
	std::ostringstream localBldArr;
	std::ostringstream localUnitArr;
	std::ostringstream enemiesArr;
	docksArr << std::fixed << std::setprecision(1) << '[';
	localBldArr << std::fixed << std::setprecision(1) << '[';
	localUnitArr << std::fixed << std::setprecision(1) << '[';
	enemiesArr << std::fixed << std::setprecision(1) << '[';
	bool firstDock = true;
	bool firstBld = true;
	bool firstUnit = true;
	bool firstEnemy = true;

	static const NameKeyType supplyDockKey = TheNameKeyGenerator
		? TheNameKeyGenerator->nameToKey("SupplyWarehouseDockUpdate")
		: NAMEKEY_INVALID;

	if (TheGameLogic != nullptr)
	{
		for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
		{
			if (obj->isEffectivelyDead())
				continue;
			const Coord3D* objPos = obj->getPosition();
			const std::string tname = obj->getTemplate() ? obj->getTemplate()->getName().str() : "";
			Player* ctrl = obj->getControllingPlayer();

			if (objPos != nullptr && supplyDockKey != NAMEKEY_INVALID)
			{
				if (SupplyWarehouseDockUpdate* dock = static_cast<SupplyWarehouseDockUpdate*>(obj->findUpdateModule(supplyDockKey)))
				{
					if (!firstDock)
						docksArr << ',';
					firstDock = false;
					docksArr << "{\"x\":" << objPos->x
						<< ",\"y\":" << objPos->y
						<< ",\"boxes\":" << dock->getBoxesStored()
						<< '}';
				}
			}

			if (ctrl == local && local != nullptr)
			{
				BodyModuleInterface* body = obj->getBodyModule();
				const Real hp = body ? body->getHealth() : 0.0f;
				const Real maxHp = body ? body->getMaxHealth() : 0.0f;
				const double hpPct = maxHp > 0.0f ? ((static_cast<double>(hp) / static_cast<double>(maxHp)) * 100.0) : 0.0;

				if (obj->isKindOf(KINDOF_STRUCTURE))
				{
					if (objPos == nullptr || obj->testStatus(OBJECT_STATUS_SOLD) || obj->testStatus(OBJECT_STATUS_DESTROYED))
						continue;
					const bool underCon = obj->testStatus(OBJECT_STATUS_UNDER_CONSTRUCTION) ? true : false;
					const char* cat = classifyLocalBuildingCategory(obj, tname);
					if (!firstBld)
						localBldArr << ',';
					firstBld = false;
					localBldArr << "{\"id\":" << static_cast<int>(obj->getID())
						<< ",\"x\":" << objPos->x
						<< ",\"y\":" << objPos->y
						<< ",\"template\":" << jsonQuote(tname)
						<< ",\"hpPct\":" << hpPct
						<< ",\"isUnderConstruction\":" << (underCon ? "true" : "false")
						<< ",\"category\":" << jsonQuote(cat);
					if (ContainModuleInterface* c = obj->getContain())
					{
						const Int maxSlots = c->getContainMax();
						if (maxSlots > 0 && (c->isGarrisonable() || c->isTunnelContain() || c->isPassengerAllowedToFire()
							|| tname.find("InternetCenter") != std::string::npos))
						{
							localBldArr << ",\"garrisonCount\":" << static_cast<Int>(c->getContainCount())
								<< ",\"garrisonMax\":" << maxSlots;
						}
					}
					localBldArr << '}';
				}
				else if (obj->isKindOf(KINDOF_DOZER) || obj->isKindOf(KINDOF_HARVESTER)
					|| obj->isKindOf(KINDOF_INFANTRY) || obj->isKindOf(KINDOF_VEHICLE) || obj->isKindOf(KINDOF_AIRCRAFT))
				{
					if (obj->isKindOf(KINDOF_DRONE) || obj->isKindOf(KINDOF_PARACHUTE)
						|| obj->isKindOf(KINDOF_INERT) || obj->isKindOf(KINDOF_PROP)
						|| obj->isKindOf(KINDOF_EMP_HARDENED) || obj->isKindOf(KINDOF_NO_SELECT)
						|| tname.compare(0, 13, "ToxicInfantry") == 0
						|| tname == "ChinaArtilleryCannon"
						|| isStingerOrTurretCrewName(tname))
					{
						continue;
					}
					const Coord3D* drawPos = objPos;
					const Object* container = obj->getContainedBy();
					if (container != nullptr && container->getPosition() != nullptr)
						drawPos = container->getPosition();
					if (drawPos == nullptr)
						continue;

					const char* cat = "vehicle";
					if (container != nullptr)
						cat = "garrisoned";
					else if (obj->isKindOf(KINDOF_DOZER))
						cat = "builder";
					else if (obj->isKindOf(KINDOF_HARVESTER))
						cat = "harvester";
					else if (obj->isKindOf(KINDOF_AIRCRAFT))
						cat = "air";
					else if (obj->isKindOf(KINDOF_INFANTRY))
						cat = "infantry";

					if (!firstUnit)
						localUnitArr << ',';
					firstUnit = false;
					localUnitArr << "{\"id\":" << static_cast<int>(obj->getID())
						<< ",\"x\":" << drawPos->x
						<< ",\"y\":" << drawPos->y
						<< ",\"template\":" << jsonQuote(tname)
						<< ",\"hpPct\":" << hpPct
						<< ",\"category\":" << jsonQuote(cat)
						<< '}';
				}
			}
			else if (local != nullptr && ctrl != nullptr && ctrl != neutral && objPos != nullptr
				&& local->getRelationship(obj->getTeam()) == ENEMIES)
			{
				if (tname.compare(0, 13, "ToxicInfantry") == 0
					|| tname == "ChinaArtilleryCannon"
					|| obj->isKindOf(KINDOF_DRONE)
					|| obj->isKindOf(KINDOF_PARACHUTE)
					|| obj->isKindOf(KINDOF_INERT)
					|| obj->isKindOf(KINDOF_PROP)
					|| obj->isKindOf(KINDOF_OPTIMIZED_TREE)
					|| obj->isKindOf(KINDOF_BLAST_CRATER)
					|| obj->isKindOf(KINDOF_MINE)
					|| obj->isKindOf(KINDOF_PROJECTILE)
					|| obj->isKindOf(KINDOF_SMALL_MISSILE)
					|| obj->isKindOf(KINDOF_WAVEGUIDE)
					|| obj->isKindOf(KINDOF_WAVE_EFFECT)
					|| obj->isKindOf(KINDOF_CRATE)
					|| obj->isKindOf(KINDOF_EMP_HARDENED)
					|| obj->isKindOf(KINDOF_BRIDGE)
					|| obj->isKindOf(KINDOF_LANDMARK_BRIDGE)
					|| obj->isKindOf(KINDOF_BRIDGE_TOWER)
					|| obj->isKindOf(KINDOF_TECH_BUILDING)
					|| obj->testStatus(OBJECT_STATUS_SOLD)
					|| obj->testStatus(OBJECT_STATUS_DESTROYED))
				{
					continue;
				}

				BodyModuleInterface* eBody = obj->getBodyModule();
				const Real eHp = eBody ? eBody->getHealth() : 0.0f;
				const Real eMaxHp = eBody ? eBody->getMaxHealth() : 0.0f;
				if (eHp <= 0.5f || eMaxHp <= 0.0f)
					continue;

				const bool isStruct = obj->isKindOf(KINDOF_STRUCTURE) ? true : false;
				if (isStruct)
				{
					const bool keepStruct =
						obj->isKindOf(KINDOF_MP_COUNT_FOR_VICTORY)
						|| obj->isKindOf(KINDOF_FS_SUPERWEAPON)
						|| obj->isKindOf(KINDOF_FS_BASE_DEFENSE)
						|| obj->isKindOf(KINDOF_FS_POWER)
						|| obj->isKindOf(KINDOF_FS_SUPPLY_CENTER)
						|| obj->isKindOf(KINDOF_FS_BARRACKS)
						|| obj->isKindOf(KINDOF_FS_WARFACTORY)
						|| obj->isKindOf(KINDOF_FS_AIRFIELD)
						|| obj->isKindOf(KINDOF_FS_ADVANCED_TECH)
						|| obj->isKindOf(KINDOF_REBUILD_HOLE)
						|| obj->getProductionUpdateInterface() != nullptr
						|| obj->isKindOf(KINDOF_COMMANDCENTER);
					if (!keepStruct)
						continue;
				}
				else
				{
					const bool isUnit = obj->isKindOf(KINDOF_INFANTRY) || obj->isKindOf(KINDOF_VEHICLE)
						|| obj->isKindOf(KINDOF_AIRCRAFT) || obj->isKindOf(KINDOF_DOZER) || obj->isKindOf(KINDOF_HARVESTER);
					if (!isUnit || obj->isKindOf(KINDOF_IGNORED_IN_GUI))
						continue;
				}

				const ObjectShroudStatus ss = obj->getShroudedStatus(local->getPlayerIndex());
				const char* shroudStr = (ss == OBJECTSHROUD_CLEAR || ss == OBJECTSHROUD_PARTIAL_CLEAR) ? "clear"
					: (ss == OBJECTSHROUD_FOGGED ? "fogged" : "shrouded");
				const bool isApCheck = (TheUnlockableCheckSpawner != nullptr && TheUnlockableCheckSpawner->isSpawnedUnit(obj));
				const char* cat = isStruct ? classifyLocalBuildingCategory(obj, tname)
					: (obj->isKindOf(KINDOF_DOZER) ? "builder"
					: (obj->isKindOf(KINDOF_HARVESTER) ? "harvester"
					: (obj->isKindOf(KINDOF_AIRCRAFT) ? "air"
					: (obj->isKindOf(KINDOF_INFANTRY) ? "infantry" : "vehicle"))));
				const double eHpPct = (static_cast<double>(eHp) / static_cast<double>(eMaxHp)) * 100.0;

				if (!firstEnemy)
					enemiesArr << ',';
				firstEnemy = false;
				enemiesArr << "{\"id\":" << static_cast<int>(obj->getID())
					<< ",\"x\":" << objPos->x
					<< ",\"y\":" << objPos->y
					<< ",\"template\":" << jsonQuote(tname)
					<< ",\"hpPct\":" << eHpPct
					<< ",\"isStructure\":" << (isStruct ? "true" : "false")
					<< ",\"shroud\":" << jsonQuote(shroudStr)
					<< ",\"isApCheck\":" << (isApCheck ? "true" : "false")
					<< ",\"category\":" << jsonQuote(cat)
					<< '}';
			}
		}
	}

	docksArr << ']';
	localBldArr << ']';
	localUnitArr << ']';
	enemiesArr << ']';

	std::ostringstream out;
	out << std::fixed << std::setprecision(1)
		<< "\"mapWidth\":" << mapW
		<< ",\"mapHeight\":" << mapH
		<< ",\"supplyDocks\":" << docksArr.str()
		<< ",\"localBuildings\":" << localBldArr.str()
		<< ",\"localUnits\":" << localUnitArr.str()
		<< ",\"enemies\":" << enemiesArr.str();
	return out.str();
}

void APTestFixture::appendEventJsonLine(const std::string& eventType, const std::string& payloadFieldsJson)
{
	if (m_eventsJsonlPath.empty())
		return;
	const UnsignedInt frame = TheGameLogic ? TheGameLogic->getFrame() : m_totalFramesObserved;
	const ULONGLONG wallMs = ::GetTickCount64() - m_startTickMs;

	std::ofstream out(m_eventsJsonlPath.c_str(), std::ios::out | std::ios::app | std::ios::binary);
	if (!out.is_open())
		return;
	out << "{\"event\":" << jsonQuote(eventType)
		<< ",\"frame\":" << frame
		<< ",\"wallClockMs\":" << wallMs;
	if (!payloadFieldsJson.empty())
		out << ',' << payloadFieldsJson;
	out << "}\n";
	out.flush();
}

void APTestFixture::updateMediumCampReachTracking(UnsignedInt frame)
{
	if (TheGameLogic == nullptr || !TheGameLogic->isInGame())
		return;

	if (TheUnlockableCheckSpawner != nullptr)
	{
		struct ClusterAccum
		{
			Real sumX;
			Real sumY;
			Int count;
			ClusterAccum() : sumX(0.0f), sumY(0.0f), count(0) {}
		};
		std::map<std::string, ClusterAccum> accum;
		for (size_t i = 0; i < TheUnlockableCheckSpawner->m_spawnedUnits.size(); ++i)
		{
			const UnlockableCheckSpawner::SpawnedUnitRuntimeEntry& entry = TheUnlockableCheckSpawner->m_spawnedUnits[i];
			Object* o = TheGameLogic->findObjectByID(entry.objectId);
			if (o == nullptr || o->isEffectivelyDead())
				continue;
			const std::string tier = toLowerCopy(TheUnlockableCheckSpawner->getCampTier(o).str());
			if (tier != "medium")
				continue;
			const std::string cid = entry.clusterId.str();
			if (cid.empty())
				continue;
			ClusterAccum& a = accum[cid];
			a.sumX += entry.guardPos.x;
			a.sumY += entry.guardPos.y;
			++a.count;
		}
		for (std::map<std::string, ClusterAccum>::const_iterator it = accum.begin(); it != accum.end(); ++it)
		{
			if (m_mediumCampReach.find(it->first) == m_mediumCampReach.end() && it->second.count > 0)
			{
				MediumCampReachEntry e;
				e.clusterId = it->first;
				e.x = it->second.sumX / static_cast<Real>(it->second.count);
				e.y = it->second.sumY / static_cast<Real>(it->second.count);
				m_mediumCampReach[it->first] = e;
			}
		}
	}

	if (m_mediumCampReach.empty())
		return;

	Player* local = getLocalPlayer();
	if (local == nullptr)
		return;

	static const Real kReachThreshold = 300.0f;
	for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
	{
		if (obj->getControllingPlayer() != local)
			continue;
		const std::string tname = obj->getTemplate() ? obj->getTemplate()->getName().str() : "";
		if (!isArmedMobileCombatUnit(obj, tname))
			continue;
		const Coord3D* pos = obj->getPosition();
		if (pos == nullptr)
			continue;
		for (std::map<std::string, MediumCampReachEntry>::iterator it = m_mediumCampReach.begin(); it != m_mediumCampReach.end(); ++it)
		{
			MediumCampReachEntry& entry = it->second;
			const Real dx = pos->x - entry.x;
			const Real dy = pos->y - entry.y;
			const Real dist = static_cast<Real>(std::sqrt(static_cast<double>(dx) * static_cast<double>(dx) + static_cast<double>(dy) * static_cast<double>(dy)));
			if (!entry.hasValidDist || dist < entry.minDist)
			{
				entry.minDist = dist;
				entry.hasValidDist = TRUE;
			}
			if (dist <= kReachThreshold && !entry.reached)
			{
				entry.reached = TRUE;
				entry.reachedFrame = frame;
			}
		}
	}
}

std::string APTestFixture::buildMediumCampReachJson() const
{
	size_t total = m_mediumCampReach.size();
	size_t reached = 0;
	std::ostringstream clusters;
	clusters << '[';
	bool first = true;
	for (std::map<std::string, MediumCampReachEntry>::const_iterator it = m_mediumCampReach.begin(); it != m_mediumCampReach.end(); ++it)
	{
		const MediumCampReachEntry& e = it->second;
		if (e.reached)
			++reached;
		if (!first)
			clusters << ',';
		first = false;
		clusters << std::fixed << std::setprecision(1)
			<< "{\"clusterId\":" << jsonQuote(e.clusterId)
			<< ",\"x\":" << e.x
			<< ",\"y\":" << e.y
			<< ",\"minDist\":";
		if (e.hasValidDist)
			clusters << e.minDist;
		else
			clusters << "null";
		clusters << ",\"reached\":" << (e.reached ? "true" : "false")
			<< ",\"reachedFrame\":";
		if (e.reached)
			clusters << e.reachedFrame;
		else
			clusters << "null";
		clusters << '}';
	}
	clusters << ']';
	const bool allReached = (total == 0 || reached == total);

	std::ostringstream out;
	out << std::fixed << std::setprecision(1)
		<< "{\"total\":" << total
		<< ",\"reached\":" << reached
		<< ",\"allReached\":" << (allReached ? "true" : "false")
		<< ",\"threshold\":300.0"
		<< ",\"clusters\":" << clusters.str()
		<< '}';
	return out.str();
}

void APTestFixture::failScenario(const std::string& reason, const std::string& category)
{
	if (m_finished)
		return;

	m_finished = TRUE;
	m_passed = FALSE;
	m_exitCode = 1;
	m_failureReason = reason;

	const UnsignedInt endFrame = TheGameLogic ? TheGameLogic->getFrame() : m_totalFramesObserved;
	updateMediumCampReachTracking(endFrame);

	fprintf(stderr, "[APTestFixture FAIL] (%s) %s\n", category.c_str(), reason.c_str());
	fflush(stderr);

	std::ostringstream fields;
	fields << "\"passed\":false"
		<< ",\"category\":" << jsonQuote(category)
		<< ",\"reason\":" << jsonQuote(reason)
		<< ",\"mediumCampReach\":" << buildMediumCampReachJson()
		<< "," << buildTelemetryJsonFields(false);
	appendEventJsonLine("scenario_end", fields.str());
	writeSummaryJson();

	if (TheGameEngine != nullptr)
		TheGameEngine->setQuitting(TRUE);
}

void APTestFixture::completeScenarioSuccess(const std::string& reason)
{
	if (m_finished)
		return;

	m_finished = TRUE;
	m_passed = TRUE;
	m_exitCode = 0;
	m_completionReason = reason;

	const UnsignedInt endFrame = TheGameLogic ? TheGameLogic->getFrame() : m_totalFramesObserved;
	updateMediumCampReachTracking(endFrame);

	std::ostringstream fields;
	fields << "\"passed\":true"
		<< ",\"reason\":" << jsonQuote(reason)
		<< ",\"mediumCampReach\":" << buildMediumCampReachJson()
		<< "," << buildTelemetryJsonFields(false);
	appendEventJsonLine("scenario_end", fields.str());
	writeSummaryJson();

	if (TheGameEngine != nullptr && m_exitOnComplete)
		TheGameEngine->setQuitting(TRUE);
}

void APTestFixture::writeSummaryJson()
{
	if (m_summaryJsonPath.empty())
		return;

	const ULONGLONG wallMs = ::GetTickCount64() - m_startTickMs;
	const UnsignedInt frame = TheGameLogic ? TheGameLogic->getFrame() : m_totalFramesObserved;

	std::ostringstream out;
	out << "{\n"
		<< "  \"schemaVersion\": 1,\n"
		<< "  \"scenarioId\": " << jsonQuote(m_scenarioId) << ",\n"
		<< "  \"description\": " << jsonQuote(m_description) << ",\n"
		<< "  \"scenarioPath\": " << jsonQuote(m_scenarioPath) << ",\n"
		<< "  \"eventsJsonlPath\": " << jsonQuote(m_eventsJsonlPath) << ",\n"
		<< "  \"mapSpec\": " << jsonQuote(m_mapSpec) << ",\n"
		<< "  \"resolvedMap\": " << jsonQuote(m_resolvedMapPath) << ",\n"
		<< "  \"playerGeneral\": " << m_playerGeneralIndex << ",\n"
		<< "  \"passed\": " << (m_passed ? "true" : "false") << ",\n"
		<< "  \"exitCode\": " << m_exitCode << ",\n"
		<< "  \"completionReason\": " << jsonQuote(m_completionReason) << ",\n"
		<< "  \"failureReason\": " << jsonQuote(m_failureReason) << ",\n"
		<< "  \"finalFrame\": " << frame << ",\n"
		<< "  \"durationMs\": " << wallMs << ",\n"
		<< "  \"headless\": " << ((TheGlobalData && TheGlobalData->m_headless) ? "true" : "false") << ",\n"
		<< "  \"mediumCampReach\": " << buildMediumCampReachJson() << ",\n"
		<< "  \"telemetry\": { " << buildTelemetryJsonFields() << " }\n"
		<< "}\n";

	std::string err;
	ArchipelagoProgress::atomicWrite(m_summaryJsonPath, out.str(), err);
}

#endif // defined(ARCHIPELAGO_ENABLE_TEST_FIXTURE)

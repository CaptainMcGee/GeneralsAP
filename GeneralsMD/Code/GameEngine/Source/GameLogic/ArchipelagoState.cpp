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

#include "GameLogic/ArchipelagoState.h"
#if defined(ARCHIPELAGO_ENABLE_TEST_FIXTURE)
#include "GameLogic/APTestFixture.h"
#endif
#include "GameLogic/APMoneyOpening.h"
#include "GameLogic/PartitionManager.h"
#include "GameLogic/AIPathfind.h"
#include "GameLogic/TerrainLogic.h"
#include "GameLogic/ScriptEngine.h"
#include "GameLogic/TankPathfinderObservation.h"
#include "GameLogic/TankOpeningObservation.h"
#include "GameLogic/APFreeAddonPolicy.h"
#include "GameLogic/Module/ProductionUpdate.h"
#include "GameLogic/Module/BodyModule.h"
#include "GameLogic/ArchipelagoProgress.h"
#include "GameLogic/APMapNames.h"
#include "GameLogic/Module/SupplyWarehouseDockUpdate.h"
#include "GameLogic/UnlockRegistry.h"
#include "Common/Team.h"
#include "GameLogic/UnlockableCheckSpawner.h"
#include "GameLogic/Object.h"
#include "Common/ThingTemplate.h"
#include "Common/ThingFactory.h"
#include "Common/KindOf.h"
#include "Common/GameState.h"
#include "Common/GlobalData.h"
#include "Common/Player.h"
#include "Common/PlayerList.h"
#include "Common/PlayerTemplate.h"
#include "Common/Upgrade.h"
#include "GameClient/ControlBar.h"
#include "GameClient/CampaignManager.h"
#include "GameLogic/APCombatBehavior.h"
#include "GameLogic/APCampSetup.h"
#include "Common/Science.h"
#include "Common/SpecialPower.h"
#include "Common/FileSystem.h"
#include "Common/RandomValue.h"
#include "GameLogic/GameLogic.h"
#include "GameClient/Eva.h"
#include "GameClient/InGameUI.h"
#include "GameClient/View.h"
#include "GameNetwork/GameInfo.h"
#include "Common/Money.h"
#include "Common/Radar.h"
#include "Common/OptionPreferences.h"
#include "Common/MessageStream.h"
#include "GameClient/ChallengeGenerals.h"

#include <algorithm>
#include <cstring>
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <fstream>
#include <sstream>
#include <string>
#include <utility>

ArchipelagoState *TheArchipelagoState = NULL;
static TankPathfinderObservation g_tankPathfinderObservation;
static TankOpeningObservation g_tankOpeningObservation;
static TankPathfinderObservation g_tankHoldObservation;
static constexpr const char* TankHoldCase = "tank-toxin-paid-hold-v1";
// Review radius around the actual paid, depositing Supply Stash. The value
// applies only to the observation and does not change unit commands or access.
static constexpr Real TankHoldDockRadius = 150.0f;
static ObjectID g_tankHoldDock = INVALID_ID;
static std::set<ObjectID> g_tankHoldApproaching;
static bool g_tankHoldFirstDamage = false;
static bool g_tankHoldClear = false, g_tankHoldReset = false;
static AsciiString g_tankHoldSlotHash;

static std::string readTextFile(std::ifstream &file)
{
	std::string content;
	char buffer[4096];
	while (file.read(buffer, sizeof(buffer)))
		content.append(buffer, static_cast<size_t>(file.gcount()));
	if (file.gcount() > 0)
		content.append(buffer, static_cast<size_t>(file.gcount()));
	return content;
}

static void escapeJsonString(std::ostream &out, const char *s)
{
	ArchipelagoProgress::writeEscaped(out, s);
}

static void writeStringArray(std::ostream &out, const char *key, const std::set<AsciiString> &values, Bool trailingComma)
{
	out << "  \"" << key << "\": [";
	Bool first = TRUE;
	for (std::set<AsciiString>::const_iterator it = values.begin(); it != values.end(); ++it)
	{
		if (!first)
			out << ", ";
		out << '"';
		escapeJsonString(out, it->str());
		out << '"';
		first = FALSE;
	}
	out << "]";
	if (trailingComma)
		out << ",";
	out << "\n";
}

static void writeIntArray(std::ostream &out, const char *key, const std::set<Int> &values, Bool trailingComma)
{
	out << "  \"" << key << "\": [";
	Bool first = TRUE;
	for (std::set<Int>::const_iterator it = values.begin(); it != values.end(); ++it)
	{
		if (!first)
			out << ", ";
		out << *it;
		first = FALSE;
	}
	out << "]";
	if (trailingComma)
		out << ",";
	out << "\n";
}


static void writeRawJsonArray(std::ostream &out, const char *key, const std::string &rawArray, Bool trailingComma)
{
	out << "  \"" << key << "\": ";
	if (!rawArray.empty() && rawArray[0] == '[')
		out << rawArray;
	else
		out << "[]";
	if (trailingComma)
		out << ",";
	out << "\n";
}

static void writeFutureLocationStateArrays(
	std::ostream &out,
	const std::string &capturedBuildingStateJson,
	const std::string &supplyPileStateJson,
	Bool trailingComma )
{
	writeRawJsonArray(out, "capturedBuildingState", capturedBuildingStateJson, TRUE);
	writeRawJsonArray(out, "supplyPileState", supplyPileStateJson, trailingComma);
}


static UnsignedInt hashBridgeContent(const std::string &content)
{
	UnsignedInt hash = 2166136261u;
	for (std::string::const_iterator it = content.begin(); it != content.end(); ++it)
	{
		hash ^= static_cast<unsigned char>(*it);
		hash *= 16777619u;
	}
	return hash;
}

static std::string toLowerString(const char *text)
{
	std::string out = text ? text : "";
	for (size_t i = 0; i < out.size(); ++i)
		out[i] = (char)tolower((unsigned char)out[i]);
	return out;
}

static Bool startsWithNoCase(const AsciiString &value, const char *prefix)
{
	std::string lhs = toLowerString(value.str());
	std::string rhs = toLowerString(prefix);
	if (lhs.size() < rhs.size())
		return FALSE;
	return lhs.compare(0, rhs.size(), rhs) == 0;
}

static Bool endsWithNoCase(const AsciiString &value, const char *suffix)
{
	std::string lhs = toLowerString(value.str());
	std::string rhs = toLowerString(suffix);
	if (lhs.size() < rhs.size())
		return FALSE;
	return lhs.compare(lhs.size() - rhs.size(), rhs.size(), rhs) == 0;
}

static Bool containsNoCase(const AsciiString &value, const char *needle)
{
	std::string lhs = toLowerString(value.str());
	std::string rhs = toLowerString(needle);
	return lhs.find(rhs) != std::string::npos;
}

static AsciiString resolveLegacyTemplateName(const AsciiString &templateName)
{
	if (templateName.isEmpty())
		return templateName;

	if (TheThingFactory != NULL)
	{
		const ThingTemplate *exact = TheThingFactory->findTemplate(templateName, FALSE);
		if (exact != NULL)
			return exact->getName();
	}

	struct AliasPair
	{
		const char *legacy;
		const char *modern;
	};

	static const AliasPair kAliases[] =
	{
		{ "AmericaPathfinder", "AmericaInfantryPathfinder" },
		{ "AmericaColonelBurton", "AmericaInfantryColonelBurton" },
		{ "AmericaHumvee", "AmericaVehicleHumvee" },
		{ "AmericaTOWMissileHumvee", "AmericaVehicleHumvee" },
		{ "AmericaCrusaderTank", "AmericaTankCrusader" },
		{ "AmericaLaserTank", "AmericaTankCrusader" },
		{ "AmericaPaladinTank", "AmericaTankPaladin" },
		{ "AmericaTomahawk", "AmericaVehicleTomahawk" },
		{ "AmericaAmbulance", "AmericaVehicleMedic" },
		{ "AmericaSentryDroneRobot", "AmericaVehicleBattleDrone" },
		{ "AmericaComanche", "AmericaVehicleComanche" },
		{ "AmericaJetAuroraAlpha", "AmericaJetAurora" },

		{ "ChinaHacker", "ChinaInfantryHacker" },
		{ "ChinaSuperHacker", "ChinaInfantryHacker" },
		{ "ChinaBlackLotus", "ChinaInfantryBlackLotus" },
		{ "ChinaBattlemaster", "ChinaTankBattleMaster" },
		{ "ChinaEmperorBattlemaster", "ChinaTankBattleMaster" },
		{ "ChinaDragonTank", "ChinaTankDragon" },
		{ "ChinaGatlingTank", "ChinaTankGattling" },
		{ "ChinaInfernoCannon", "ChinaVehicleInfernoCannon" },
		{ "ChinaOverlord", "ChinaTankOverlord" },
		{ "ChinaEmperorOverlord", "Tank_ChinaTankEmperor" },
		{ "ChinaTroopCrawler", "ChinaVehicleTroopCrawler" },
		{ "ChinaNukeCannon", "ChinaVehicleNukeLauncher" },

		{ "GLARebel", "GLAInfantryRebel" },
		{ "GLAToxinRebel", "GLAInfantryRebel" },
		{ "GLATerrorist", "GLAInfantryTerrorist" },
		{ "GLAHijacker", "GLAInfantryHijacker" },
		{ "GLASaboteur", "GLAInfantryHijacker" },
		{ "GLAJarmenKell", "GLAInfantryJarmenKell" },
		{ "GLAAngryMob", "GLAInfantryAngryMobNexus" },
		{ "GLATechnical", "GLAVehicleTechnical" },
		{ "GLAScorpionTank", "GLATankScorpion" },
		{ "GLAMarauderTank", "GLATankMarauder" },
		{ "GLAQuadCannon", "GLAVehicleQuadCannon" },
		{ "GLARocketBuggy", "GLAVehicleRocketBuggy" },
		{ "GLAToxinTractor", "GLAVehicleToxinTruck" },
		{ "GLABombTruck", "GLAVehicleBombTruck" },
		{ "GLAScudLauncher", "GLAVehicleScudLauncher" },
		{ "GLABattleBus", "GLAVehicleTechnical" },
		{ NULL, NULL }
	};

	for (const AliasPair *it = kAliases; it->legacy != NULL; ++it)
	{
		if (templateName.compareNoCase(it->legacy) == 0)
		{
			AsciiString mapped(it->modern);
			if (TheThingFactory != NULL)
			{
				const ThingTemplate *tmpl = TheThingFactory->findTemplate(mapped, FALSE);
				if (tmpl != NULL)
					return tmpl->getName();
			}
			return mapped;
		}
	}

	return templateName;
}

enum ArchFaction
{
	ARCH_FACTION_UNKNOWN = 0,
	ARCH_FACTION_USA,
	ARCH_FACTION_CHINA,
	ARCH_FACTION_GLA
};

static std::string stripKnownGeneralPrefix(const std::string &name, std::string *outPrefix = NULL)
{
	size_t pos = name.find('_');
	if (pos != std::string::npos)
	{
		std::string prefix = toLowerString(name.substr(0, pos).c_str());
		if (prefix == "airf" || prefix == "lazr" || prefix == "supw" ||
			prefix == "tank" || prefix == "infa" || prefix == "nuke" ||
			prefix == "demo" || prefix == "slth" || prefix == "toxin" || prefix == "chem")
		{
			if (outPrefix != NULL)
				*outPrefix = prefix;
			return name.substr(pos + 1);
		}
	}

	if (outPrefix != NULL)
		outPrefix->clear();
	return name;
}

static ArchFaction detectFactionFromCoreName(const std::string &coreName)
{
	AsciiString name(coreName.c_str());
	if (startsWithNoCase(name, "America"))
		return ARCH_FACTION_USA;
	if (startsWithNoCase(name, "China"))
		return ARCH_FACTION_CHINA;
	if (startsWithNoCase(name, "GLA"))
		return ARCH_FACTION_GLA;
	return ARCH_FACTION_UNKNOWN;
}

static Bool isAllowedGeneralPrefixForFaction(const std::string &prefix, ArchFaction faction)
{
	if (prefix.empty())
		return TRUE;

	if (faction == ARCH_FACTION_USA)
		return prefix == "airf" || prefix == "lazr" || prefix == "supw";
	if (faction == ARCH_FACTION_CHINA)
		return prefix == "tank" || prefix == "infa" || prefix == "nuke";
	if (faction == ARCH_FACTION_GLA)
		return prefix == "demo" || prefix == "slth" || prefix == "toxin" || prefix == "chem";
	return FALSE;
}

static void expandUnlockAcrossFactionGenerals(const AsciiString &templateName, Bool isBuilding, std::set<AsciiString> &targetSet)
{
	const AsciiString resolved = resolveLegacyTemplateName(templateName);
	std::string sourceName = resolved.str();
	if (sourceName.empty())
		return;

	std::string sourcePrefix;
	std::string sourceCore = stripKnownGeneralPrefix(sourceName, &sourcePrefix);
	ArchFaction sourceFaction = detectFactionFromCoreName(sourceCore);
	if (sourceFaction == ARCH_FACTION_UNKNOWN || !isAllowedGeneralPrefixForFaction(sourcePrefix, sourceFaction))
	{
		targetSet.insert(resolved);
		return;
	}

	const std::string sourceCoreLower = toLowerString(sourceCore.c_str());
	Bool insertedAny = FALSE;

	if (TheThingFactory != NULL)
	{
		for (const ThingTemplate *tmpl = TheThingFactory->firstTemplate(); tmpl != NULL; tmpl = tmpl->friend_getNextTemplate())
		{
			const AsciiString &candidate = tmpl->getName();
			if (candidate.isEmpty())
				continue;
			if (startsWithNoCase(candidate, "GC_") || startsWithNoCase(candidate, "CINE_") || startsWithNoCase(candidate, "Boss_"))
				continue;
			if (tmpl->isKindOf(KINDOF_STRUCTURE) != isBuilding)
				continue;

			std::string candidateName = candidate.str();
			std::string candidatePrefix;
			std::string candidateCore = stripKnownGeneralPrefix(candidateName, &candidatePrefix);

			ArchFaction candidateFaction = detectFactionFromCoreName(candidateCore);
			if (candidateFaction != sourceFaction)
				continue;
			if (!isAllowedGeneralPrefixForFaction(candidatePrefix, candidateFaction))
				continue;
			if (toLowerString(candidateCore.c_str()) != sourceCoreLower)
				continue;

			targetSet.insert(candidate);
			insertedAny = TRUE;
		}
	}

	if (!insertedAny)
		targetSet.insert(resolved);
}

ArchipelagoState::ArchipelagoState( void ) :
	m_initialized(FALSE),
	m_usingImplicitDefaultStarter(FALSE),
	m_evaCuesEnabled(TRUE),
	m_evaCuesLoaded(FALSE),
	m_lastEvaCueFrame(0),
	m_bridgePollCountdown(0),
	m_lastImportedBridgeHash(0),
	m_lastImportedSessionNonce(AsciiString::TheEmptyString),
	m_persistenceBlocked(FALSE),
	m_persistenceDirty(FALSE),
	m_deferPersistence(FALSE),
	m_slotDataReferencePresent(FALSE),
	m_slotDataLoadFailed(FALSE),
	m_lastAppliedReceivedItemSequence(-1),
	m_startingCashBonus(0),
	m_productionMultiplier(1.0f),
	m_disableZoomLimit(FALSE),
	m_capturedBuildingStateJson("[]"),
	m_supplyPileStateJson("[]"),
	m_appliedMissionStartOptions(FALSE),
	m_pendingMissionStartOptions(FALSE),
	m_missionStartCashTarget(0u),
	m_missionStartOptionsEarliestFrame(0),
	m_missionStartOptionsLatestFrame(0),
	m_localFallbackUnlockSeed(0x41A7C3u),
	m_localFallbackConsumedCount(0),
	m_upgradeMode("legacy"),
	m_promotionMode("earned")
{
}

ArchipelagoState::~ArchipelagoState( void )
{
}

ArchipelagoState *ArchipelagoState::getInstance( void )
{
	if (TheArchipelagoState == NULL)
	{
		TheArchipelagoState = NEW ArchipelagoState();
	}
	return TheArchipelagoState;
}

void ArchipelagoState::init( void )
{
	if (m_initialized)
		return;

	AsciiString saveDir;
	if (TheGameState != NULL)
	{
		saveDir = TheGameState->getSaveDirectory();
		m_saveFilePath = TheGameState->getFilePathInSaveDirectory("ArchipelagoState.json");
	}
	else if (TheGlobalData != NULL)
	{
		saveDir = TheGlobalData->getPath_UserData();
		saveDir.concat("Save\\");
		m_saveFilePath = saveDir;
		m_saveFilePath.concat("ArchipelagoState.json");
	}
	else
	{
		m_saveFilePath = "ArchipelagoState.json";
	}

	// Importing the first receipt may commit state immediately.
	if (TheFileSystem && !saveDir.isEmpty())
		TheFileSystem->createDirectory(saveDir);

	initializeBridgePaths();
	loadFromFile();
	importBridgeState(FALSE);
	processRuntimeSmokeCompletionFile();
	processRuntimeSmokeDumpFile();
	syncUnlockedGroupsFromCurrentState();
	refreshUnlockedTemplateCachesFromGroups();
	ensureDefaultStartingGenerals();

	if (TheFileSystem && !TheFileSystem->doesFileExist(m_saveFilePath.str()))
		saveToFile();
	else
		exportBridgeState();

	m_bridgePollCountdown = 0;
	TheAPBossEncounter = &m_bossEncounter;
	m_bossUnlockAnnounced = ArchipelagoProgress::hasAllVictoryMedals(m_receivedVictoryMedals, getMedalsRequiredForBoss());
	m_initialized = TRUE;
	DEBUG_LOG(("[Archipelago] State initialized: save=%s inbound=%s outbound=%s",
		m_saveFilePath.str(),
		m_bridgeInboundFilePath.str(),
		m_bridgeOutboundFilePath.str()));
}

void ArchipelagoState::reset( void )
{
	if (g_tankHoldObservation.active())
	{
		if (g_tankHoldClear && !g_tankHoldReset)
		{
			finishTankHold("ap_reset_after_clear");
			g_tankHoldReset = true;
		}
		else g_tankHoldObservation.fail();
	}
	if (g_tankPathfinderObservation.active())
	{
		try { g_tankPathfinderObservation.boundary(g_tankPathfinderObservation.sealed() ? "ap_reset_after_clear" : "ap_reset_without_clear"); }
		catch (...) { g_tankPathfinderObservation.fail(); }
		if (!g_tankPathfinderObservation.sealed()) g_tankPathfinderObservation.fail();
	}
	// NOTE: this function is also called by engine lifecycle resets.
	// Do not wipe persistent Archipelago progress here.
	m_bossEncounter.onMissionEnd();
	m_bossEncounterLoaded = FALSE;
	m_coalitionStartDeployed = FALSE;
	m_coalitionRadarGranted = FALSE;
	initializeBridgePaths();
	loadFromFile();
	importBridgeState(FALSE);
	processRuntimeSmokeCompletionFile();
	processRuntimeSmokeDumpFile();
	syncUnlockedGroupsFromCurrentState();
	refreshUnlockedTemplateCachesFromGroups();
	ensureDefaultStartingGenerals();
	exportBridgeState();
	m_bridgePollCountdown = 0;
	DEBUG_LOG(("[Archipelago] State reset() reloaded from %s", m_saveFilePath.str()));
}

void ArchipelagoState::wipeProgress( void )
{
	cancelChallengeMissionSelection();
	m_progressSeedId.clear();
	m_progressSlotName.clear();
	m_savedProgressSeedId.clear();
	m_savedProgressSlotName.clear();
	m_persistenceBlocked = FALSE;
	m_persistenceDirty = FALSE;
	m_startingCashBonus = 0;
	m_productionMultiplier = 1.0f;
	m_disableZoomLimit = FALSE;
	m_sessionOptionStarterGenerals.clear();
	m_unlockedUnits.clear();
	m_unlockedBuildings.clear();
	m_unlockedGenerals.clear();
	m_startingGenerals.clear();
	m_usingImplicitDefaultStarter = FALSE;
	m_completedLocations.clear();
	m_completedChecks.clear();
	m_receivedVictoryMedals.clear();
	m_missionEntryPolicy = APMissionEntry::Policy();
	m_receivedMissionEntries.clear();
	m_receivedPromotions.clear();
	m_receivedUpgrades.clear();
	m_moneyPolicy = APMoneyPolicy::Policy();
	m_freshMoneyOpeningPending = FALSE;
	m_receivedMoneySequences.clear();
	m_unitPolicy=APIndividualUnits::Policy();
	m_receivedUnitItems.clear();
	m_supplyPolicy=APSupplyEconomy::Policy();m_receivedSupplyYield.clear();m_receivedSupplyReserve.clear();
	m_workPolicy=APWorkRewards::Policy();m_receivedProductionSequences.clear();m_receivedRepairSequences.clear();
	m_supportPolicy=APUnitSupport::Policy();for(auto& ids:m_receivedUnitSupport)ids.clear();
	m_trapPolicy=APSequentialTraps::Policy();m_traps.clear();m_trapLastFrame=m_trapPendingFrames=0;
	m_reinforcementPolicy=APReinforcements::Policy();m_receivedReinforcements.clear();m_reinforcementOpening=APReinforcements::Opening();
	m_expandedRewardsPolicy=APExpandedRewards::Policy();
	for(auto& s : m_receivedExpandedSequences) s.clear();
	m_fillerPolicy=APFillerPolicy::Policy();
	m_receivedFillerCashSequences.clear();
	m_receivedFillerXpSequences.clear();
	m_initialTechBuildings.clear();
	m_capturedBuildingState.clear();
	m_upgradeMode = "legacy";
	m_promotionMode = "earned";
	m_unlockedGroupIds.clear();
	m_lastImportedBridgeHash = 0;
	m_lastAppliedReceivedItemSequence = -1;
	m_appliedMissionStartOptions = FALSE;
	m_pendingMissionStartOptions = FALSE;
	m_lastImportedSessionNonce.clear();
	m_slotData.reset();
	m_slotDataReferencePresent = FALSE;
	m_slotDataLoadFailed = FALSE;
	m_lastSlotDataHash.clear();
	m_lastSlotDataSessionNonce.clear();
	m_lastSlotDataError.clear();
	m_missionStartCashTarget = 0u;
	m_missionStartOptionsEarliestFrame = 0;
	m_missionStartOptionsLatestFrame = 0;
	m_localFallbackUnlockSeed = 0x41A7C3u;
	m_localFallbackConsumedCount = 0;
	m_capturedBuildingStateJson = "[]";
	m_supplyPileStateJson = "[]";
	m_lastUnlockGroupId.clear();
	m_lastUnlockSource.clear();
	ensureDefaultStartingGenerals();
	saveToFile(TRUE); // Only this explicit user-reset path may replace another identity or legacy save.
}

void ArchipelagoState::update( void )
{
	if (!m_initialized || m_bridgeInboundFilePath.isEmpty())
		return;

	const Bool inLiveTacticalGame = (TheGameLogic != NULL
		&& TheGameLogic->isInGame()
		&& !TheGameLogic->isInShellGame());

	const Bool effectiveDisableZoomLimit = (TheGlobalData != NULL && TheGlobalData->m_disableZoomLimit) || m_disableZoomLimit;
	if (inLiveTacticalGame && effectiveDisableZoomLimit)
	{
		if (TheTacticalView != NULL && TheTacticalView->isZoomLimited())
			TheTacticalView->setZoomLimited(FALSE);
	}

	if (inLiveTacticalGame && m_pendingMissionStartOptions && !m_moneyPolicy.enabled() && ThePlayerList != NULL)
	{
		Player *localPlayer = ThePlayerList->getLocalPlayer();
		if (localPlayer != NULL
			&& TheGameLogic->getFrame() >= m_missionStartOptionsEarliestFrame + (UnsignedInt)LOGICFRAMES_PER_SECOND)
		{
			if (!m_appliedMissionStartOptions && m_startingCashBonus > 0)
			{
				Money *money = localPlayer->getMoney();
				if (money != NULL)
				{
					money->deposit((UnsignedInt)m_startingCashBonus, FALSE, FALSE);
					DEBUG_LOG(("[Archipelago] Applied additive mission-start cash bonus: +%d", m_startingCashBonus));
				}
			}
			m_appliedMissionStartOptions = TRUE;
			m_pendingMissionStartOptions = FALSE;
			saveToFile();
		}
	}

	if (inLiveTacticalGame)
	{
		if (!m_bossEncounterLoaded && TheGameLogic->getFrame() >= 1u)
		{
			m_bossEncounter.onMapLoaded(TheGameLogic->isLoadingSave());
			m_bossEncounterLoaded = TRUE;
		}
		if (m_bossEncounter.isActive())
		{
			m_bossEncounter.update();
		}
		reconcilePromotions();
		reconcileFreeUpgrades();
		reconcileCoalitionRadarAndSciences();
		reconcileStartingMoney();
		reconcileFillerRewards();
		deployBossCoalitionStart();
		deployStartingReinforcements();
		deployExtraStartingBuilders();
		reconcileSupplyReserve();
		updateSequentialTraps();
		sampleTankHold();
	}
	if (m_bridgePollCountdown > 0)
	{
		--m_bridgePollCountdown;
		return;
	}

	m_bridgePollCountdown = 30;
	if (m_persistenceDirty)
		saveToFile();
	importBridgeState(TRUE);
	if (g_tankHoldObservation.active() && !g_tankHoldObservation.sealed()
		&& (m_slotData.getSlotDataHash() != g_tankHoldSlotHash || m_slotDataLoadFailed || m_persistenceBlocked))
		g_tankHoldObservation.fail();
	observeTankPathfinder(NULL, 0, -1, -1);
	processRuntimeSmokeCompletionFile();
	processRuntimeSmokeDumpFile();
	exportBridgeState();
}

void ArchipelagoState::recordTankOpening(const char* event, Player* player, Int amount, const char* detail) noexcept
{
	if (std::strcmp(event, "opening_money") == 0)
		beginTankHold(player, amount, detail);
	else if (g_tankHoldObservation.active() && !g_tankHoldObservation.sealed()
		&& std::strcmp(event, "supply_delivery") != 0)
		g_tankHoldObservation.fail(); // A save/load transition cannot belong to this fresh visit.
	auto& observer = g_tankOpeningObservation;
	try {
		if (std::string(event) == "failed") { if (observer.active()) observer.fail(); return; }
		Player* local = ThePlayerList ? ThePlayerList->getLocalPlayer() : NULL;
		Campaign* campaign = TheCampaignManager ? TheCampaignManager->getCurrentCampaign() : NULL;
		Mission* mission = TheCampaignManager ? TheCampaignManager->getCurrentMission() : NULL;
		if (player && player != local) return;
		// The checksum serializer can clear pristineMapName. Use the active mission,
		// as the opening-money rule does; a nonempty conflicting save map still fails.
		const std::string missionMap = TheCampaignManager
			? APMapNames::leafFromPath(TheCampaignManager->getCurrentMap().str()) : std::string();
		const std::string saveMap = TheGameState
			? APMapNames::leafFromPath(TheGameState->getPristineMapName().str()) : std::string();
		const bool context = m_initialized && m_slotData.isLoaded() && m_slotData.isFoundry()
			&& !m_slotDataLoadFailed && !m_persistenceBlocked && m_moneyPolicy.initialCash == 3000
			&& m_progressSeedId == m_slotData.getSeedId() && m_progressSlotName == m_slotData.getSlotName()
			&& m_moneyPolicy.id == m_slotData.getMoneyPolicy().id
			&& std::string(m_progressSeedId.str()).find("OFFLINE-TANK-MISSION04-") == 0
			&& m_progressSlotName == "TankSliceReview" && local && local->getMoney()
			&& local->getPlayerTemplate() && local->getPlayerTemplate()->getName() == "FactionAmericaAirForceGeneral"
			&& TheGameLogic && TheGameLogic->getGameMode() == GAME_SINGLE_PLAYER
			&& campaign && campaign->isChallengeCampaign() && campaign->m_name.compareNoCase("challenge_0") == 0
			&& mission && mission->m_name.compareNoCase("mission04") == 0 && TheGameState
			&& APMapNames::matches("tank", missionMap.c_str())
			&& (saveMap.empty() || APMapNames::matches("tank", saveMap.c_str()));
		const bool privateOpening = std::string(event) == "opening_money" && player && player == local
			&& m_progressSlotName == "TankSliceReview"
			&& std::string(m_progressSeedId.str()).find("OFFLINE-TANK-MISSION04-") == 0;
		static bool reportedOpening = false;
		if (!context) {
			if (privateOpening && !reportedOpening) {
				reportedOpening = true;
				DEBUG_LOG(("[Archipelago] Tank opening recorder refused context: initialized=%d loaded=%d foundry=%d slotFailed=%d persistenceBlocked=%d cash=%d seedMatch=%d slotMatch=%d policyMatch=%d player=%s mode=%d campaign=%s challenge=%d mission=%s missionMap=%s saveMap=%s gameState=%d",
					m_initialized, m_slotData.isLoaded(), m_slotData.isFoundry(), m_slotDataLoadFailed, m_persistenceBlocked,
					m_moneyPolicy.initialCash, m_progressSeedId == m_slotData.getSeedId(), m_progressSlotName == m_slotData.getSlotName(),
					m_moneyPolicy.id == m_slotData.getMoneyPolicy().id,
					local && local->getPlayerTemplate() ? local->getPlayerTemplate()->getName().str() : "missing",
					TheGameLogic ? (int)TheGameLogic->getGameMode() : -1, campaign ? campaign->m_name.str() : "missing",
					campaign ? campaign->isChallengeCampaign() : false, mission ? mission->m_name.str() : "missing",
					missionMap.c_str(), saveMap.c_str(), TheGameState != NULL));
			}
			if(observer.active()) observer.fail(); return;
		}
		observer.begin(m_bridgeDirectoryPath.str(), m_progressSeedId.str(), m_progressSlotName.str(),
			m_slotData.getSessionNonce().str(), m_slotData.getSourceHash().str(), m_slotData.getCombatProfileHash().str());
		if (privateOpening && !reportedOpening) {
			reportedOpening = true;
			DEBUG_LOG(("[Archipelago] Tank opening recorder: active=%d sequence=%u walletOpening=%d script=%s missionMap=%s saveMap=%s directory=%s",
				observer.active(), observer.sequence(), local->getAPRewardWallet().openingApplied, detail,
				missionMap.c_str(), saveMap.c_str(), m_bridgeDirectoryPath.str()));
		}
		if (!observer.active()) return;
		if (std::string(event) == "opening_money" && (!local->getAPRewardWallet().openingApplied || observer.sequence()
			|| (std::string(detail) != "Give_Player $_EASY" && std::string(detail) != "Give_Player $_NORM"
				&& std::string(detail) != "Give_Player $_HARD"))) return;
		std::ostringstream out;
		out << "{\"schemaVersion\":1,\"kind\":\"tank_opening_observation\",\"runId\":\"" << observer.runId()
			<< "\",\"caseId\":\"" << observer.caseId() << "\",\"sequence\":" << observer.sequence() << ",\"event\":\"";
		escapeJsonString(out,event); out << "\",\"detail\":\""; escapeJsonString(out,detail);
		out << "\",\"frame\":" << TheGameLogic->getFrame() << ",\"amount\":" << amount
			<< ",\"money\":" << local->getMoney()->countMoney() << ",\"initialCash\":" << m_moneyPolicy.initialCash
			<< ",\"lastReceiptSequence\":" << m_lastAppliedReceivedItemSequence << ",\"units\":[";
		unsigned count = 0;
		for(Object* unit = TheGameLogic->getFirstObject(); unit; unit = unit->getNextObject()) {
			if(unit->getControllingPlayer() != local) continue;
			if(++count > 128) { observer.fail(); return; }
			if(count > 1) out << ',';
			out << "{\"id\":" << (UnsignedInt)unit->getID() << ",\"template\":\"";
			if(unit->getTemplate()) escapeJsonString(out,unit->getTemplate()->getName().str());
			out << "\"}";
		}
		out << "],\"unlockedGroups\":["; bool first = true;
		for(const auto& group : m_unlockedGroupIds) { if(!first) out << ','; out << '\"'; escapeJsonString(out,group.str()); out << '\"'; first = false; }
		out << "],\"context\":{\"seedId\":\""; escapeJsonString(out,m_progressSeedId.str());
		out << "\",\"slotName\":\""; escapeJsonString(out,m_progressSlotName.str());
		out << "\",\"sessionNonce\":\""; escapeJsonString(out,m_slotData.getSessionNonce().str());
		out << "\",\"sourceHash\":\""; escapeJsonString(out,m_slotData.getSourceHash().str());
		out << "\",\"combatProfileHash\":\""; escapeJsonString(out,m_slotData.getCombatProfileHash().str());
		out << "\"}}"; observer.write(out.str());
	} catch (...) { observer.fail(); }
}

static const char* tankHoldTemplate(const Object* object)
{
	return object && object->getTemplate() ? object->getTemplate()->getName().str() : "";
}

static bool isTankHoldTemplate(const char* name, const char* base)
{
	// Some inherited GLA objects retain the shared native template name.
	return std::strcmp(name, base) == 0 || (std::strncmp(name, "Chem_", 5) == 0 && std::strcmp(name + 5, base) == 0);
}

static bool isTankHoldLive(const Object* object)
{
	return object && !object->isDestroyed() && !object->isEffectivelyDead()
		&& object->getBodyModule() && object->getBodyModule()->getHealth() > 0
		&& !object->testStatus(OBJECT_STATUS_UNDER_CONSTRUCTION) && !object->isDisabled();
}

static bool isTankHoldDefender(const char* name)
{
	return std::strcmp(name, "Chem_GLATankScorpion") == 0 || std::strcmp(name, "Chem_GLAVehicleQuadCannon") == 0;
}

static Real tankHoldDistanceSquared(const Object* from, const Object* to)
{
	const Coord3D& a = *from->getPosition();
	const Coord3D& b = *to->getPosition();
	const Real x = a.x - b.x, y = a.y - b.y;
	return x * x + y * y;
}

static void writeTankHoldObject(std::ostream& out, const Object* object)
{
	if (!object) { out << "null"; return; }
	const Coord3D& pos = *object->getPosition();
	out << "{\"id\":" << (UnsignedInt)object->getID() << ",\"template\":\"";
	escapeJsonString(out, tankHoldTemplate(object));
	out << "\",\"x\":" << pos.x << ",\"y\":" << pos.y
		<< ",\"usable\":" << (isTankHoldLive(object) ? "true" : "false") << '}';
}

static void writeTankHoldHeader(std::ostream& out, const char* event, Int receiptSequence)
{
	out << "{\"schemaVersion\":1,\"kind\":\"tank_hold_observation\",\"runId\":\"" << g_tankHoldObservation.runId()
		<< "\",\"sequence\":" << g_tankHoldObservation.sequence() << ",\"event\":\"" << event << "\",\"frame\":"
		<< (TheGameLogic ? TheGameLogic->getFrame() : 0) << ",\"receiptSequence\":" << receiptSequence;
}

static void writeTankHoldSurvivors(std::ostream& out, const Object* dock, const Player* player)
{
	// Capture live, completed local Workers, Arms Dealers and the vehicles in
	// the dock area at the event frame. Pre-clear still records survivors when
	// the dock is lost. Oversized rows fail through the bounded writer.
	out << ",\"survivors\":[";
	bool first = true;
	for (Object* object = TheGameLogic->getFirstObject(); object; object = object->getNextObject())
	{
		if (object->getControllingPlayer() != player || !isTankHoldLive(object)) continue;
		const char* name = tankHoldTemplate(object);
		if (!isTankHoldTemplate(name, "GLAInfantryWorker") && !isTankHoldTemplate(name, "GLAArmsDealer")
			&& !(dock && isTankHoldDefender(name) && tankHoldDistanceSquared(object, dock) <= sqr(TankHoldDockRadius))) continue;
		if (!first) out << ',';
		writeTankHoldObject(out, object);
		first = false;
	}
	out << ']';
}

void ArchipelagoState::beginTankHold(Player* player, Int amount, const char* script) noexcept
{
	auto& observer = g_tankHoldObservation;
	try
	{
		Player* local = ThePlayerList ? ThePlayerList->getLocalPlayer() : NULL;
		if (!local || player != local) return;
		if (observer.active() && !observer.sealed()) { observer.fail(); return; }
		Campaign* campaign = TheCampaignManager ? TheCampaignManager->getCurrentCampaign() : NULL;
		const Mission* mission = TheCampaignManager ? TheCampaignManager->getCurrentMission() : NULL;
		const AsciiString mapPath = TheCampaignManager ? TheCampaignManager->getCurrentMap() : AsciiString();
		const auto* tank = m_slotData.findMapByKey("tank");
		if (!m_initialized || !tank || !m_slotData.isFoundry() || m_slotDataLoadFailed || m_persistenceBlocked
			|| m_persistenceDirty || m_slotData.getSeedId() != m_progressSeedId || m_slotData.getSlotName() != m_progressSlotName
			|| m_slotData.getSessionNonce() != m_lastImportedSessionNonce || !m_missionEntryPolicy.enabled()
			|| !TheGameLogic || TheGameLogic->getGameMode() != GAME_SINGLE_PLAYER || TheGameLogic->isLoadingSave()
			|| !campaign || !campaign->isChallengeCampaign() || APMissionEntry::campaignGeneral(campaign->m_name.str()) != GENERAL_GLA_TOXIN
			|| !mission || !APMapNames::matches("tank", APMapNames::leafFromPath(mapPath.str()).c_str())
			|| !canEnterChallengeMapAsGeneral(mapPath, GENERAL_GLA_TOXIN)
			|| !local->getPlayerTemplate() || APMissionEntry::templateGeneral(local->getPlayerTemplate()->getName().str()) != GENERAL_GLA_TOXIN
			|| m_unitPolicy.enabled() || m_moneyPolicy.initialCash != 5000 || amount != 5000
			|| !local->getAPRewardWallet().openingApplied || std::strcmp(script, "Give_Player $_NORM") != 0
			|| !m_receivedPromotions.empty() || !m_receivedUpgrades.empty() || m_startingCashBonus != 0
			|| m_productionMultiplier != 1.0f || m_disableZoomLimit) return;
		observer.begin(m_bridgeDirectoryPath.str(), "TankHoldObservation", TankHoldCase, m_slotData.getSlotDataHash().str());
		if (!observer.active()) return;
		g_tankHoldSlotHash = m_slotData.getSlotDataHash();
		const AsciiString playerTemplate = local->getPlayerTemplate()->getName();
		const std::pair<const char*, const char*> identity[] = {
			{"seedId", m_progressSeedId.str()}, {"slotName", m_progressSlotName.str()},
			{"sessionNonce", m_lastImportedSessionNonce.str()}, {"sourceHash", m_slotData.getSourceHash().str()},
			{"combatProfileHash", m_slotData.getCombatProfileHash().str()}, {"slotDataHash", m_slotData.getSlotDataHash().str()},
			{"entryMode", m_missionEntryPolicy.mode.c_str()}, {"mapPath", mapPath.str()},
			{"campaign", campaign->m_name.str()}, {"mission", mission->m_name.str()},
			{"playerTemplate", playerTemplate.str()}, {"script", script}
		};
		std::ostringstream out;
		writeTankHoldHeader(out, "opening", m_lastAppliedReceivedItemSequence);
		out << ",\"cash\":" << local->getMoney()->countMoney() << ",\"entryKey\":\"";
		escapeJsonString(out, APMissionEntry::entryKey(m_missionEntryPolicy, GENERAL_GLA_TOXIN, "tank").c_str());
		out << "\",\"dockRadius\":" << TankHoldDockRadius;
		for (const auto& field : identity)
		{
			out << ",\"" << field.first << "\":\"";
			escapeJsonString(out, field.second);
			out << '"';
		}
		out << ",\"groups\":[";
		bool first = true;
		for (const auto& group : m_unlockedGroupIds)
		{
			if (!first) out << ',';
			out << '"'; escapeJsonString(out, group.str()); out << '"';
			first = false;
		}
		out << "],\"mediumRoots\":[";
		first = true;
		for (const auto& camp : tank->clusters)
			if (camp.tier == "medium")
				for (const auto& root : camp.units)
				{
					if (!first) out << ',';
					out << "{\"location\":" << root.apLocationId << ",\"root\":\"";
					escapeJsonString(out, root.rootId.str());
					out << "\",\"runtimeKey\":\""; escapeJsonString(out, root.runtimeKey.str());
					out << "\",\"completed\":" << (isCheckComplete(root.runtimeKey) ? "true" : "false") << '}';
					first = false;
				}
		out << ']';
		writeTankHoldSurvivors(out, NULL, local);
		out << '}';
		observer.write(out.str());
	}
	catch (...) { observer.fail(); }
}

void ArchipelagoState::recordTankHold(TankHoldEvent event, const Object* subject, const Object* other,
	const ThingTemplate* product, UnsignedInt order, Real amount) noexcept
{
	auto& observer = g_tankHoldObservation;
	if (!observer.active() || observer.sealed() || !subject || !other) return;
	try
	{
		const Player* local = ThePlayerList->getLocalPlayer();
		if (subject->getControllingPlayer() != local || !local) return;
		const char* name = tankHoldTemplate(subject);
		const char* eventName = NULL;
		const ArchipelagoSlotUnit* campRoot = NULL;
		const Object* dock = NULL;
		switch (event)
		{
		case HOLD_BUILD_ORDER:
			name = tankHoldTemplate(other);
			if (isTankHoldTemplate(name, "GLASupplyStash") && g_tankHoldDock == INVALID_ID)
				g_tankHoldDock = other->getID();
			if (isTankHoldTemplate(name, "GLASupplyStash") || isTankHoldTemplate(name, "GLAArmsDealer")
				|| isTankHoldTemplate(name, "GLABarracks")) eventName = "paid_build_order";
			break;
		case HOLD_QUEUE:
		case HOLD_COMPLETION:
			name = product ? product->getName().str() : tankHoldTemplate(other);
			if (!isTankHoldDefender(name) || !isTankHoldTemplate(tankHoldTemplate(subject), "GLAArmsDealer") || amount <= 0)
				return;
			eventName = event == HOLD_QUEUE ? "paid_queue" : "paid_completion";
			if (event == HOLD_COMPLETION) g_tankHoldApproaching.insert(other->getID());
			break;
		case HOLD_DEPOSIT:
			if (subject->getID() != g_tankHoldDock) return;
			dock = subject;
			eventName = "dock_deposit";
			break;
		case HOLD_DAMAGE:
			if (g_tankHoldFirstDamage || other->getControllingPlayer() == local
				|| subject->getRelationship(other) != ENEMIES || other->getArchipelagoCheckId().isNotEmpty()) return;
			dock = TheGameLogic->findObjectByID(g_tankHoldDock);
			if (!isTankHoldLive(dock) || tankHoldDistanceSquared(subject, dock) > sqr(TankHoldDockRadius)) return;
			g_tankHoldFirstDamage = true;
			eventName = "first_dock_damage";
			break;
		case HOLD_ROOT:
			if (const auto* tank = m_slotData.findMapByKey("tank"))
				for (const auto& camp : tank->clusters)
					if (camp.tier == "medium")
						for (const auto& root : camp.units)
							if (root.runtimeKey == other->getArchipelagoCheckId()) campRoot = &root;
			if (!campRoot || m_persistenceDirty) return;
			eventName = "medium_root";
			break;
		}
		if (!eventName) return;
		if (m_slotDataLoadFailed || m_persistenceBlocked || m_slotData.getSessionNonce() != m_lastImportedSessionNonce)
		{
			observer.fail();
			return;
		}
		std::ostringstream out;
		writeTankHoldHeader(out, eventName, m_lastAppliedReceivedItemSequence);
		out << ",\"subject\":"; writeTankHoldObject(out, subject);
		out << ",\"other\":"; writeTankHoldObject(out, other);
		out << ",\"dock\":"; writeTankHoldObject(out, dock);
		out << ",\"amount\":" << amount << ",\"order\":" << order << ",\"product\":\"";
		escapeJsonString(out, product ? product->getName().str() : "");
		out << "\",\"cash\":" << local->getMoney()->countMoney();
		if (campRoot)
		{
			out << ",\"location\":" << campRoot->apLocationId << ",\"root\":\"";
			escapeJsonString(out, campRoot->rootId.str());
			out << "\",\"runtimeKey\":\""; escapeJsonString(out, campRoot->runtimeKey.str()); out << '"';
			out << ",\"expedition\":[";
			bool first = true;
			for (Object* unit = TheGameLogic->getFirstObject(); unit; unit = unit->getNextObject())
			{
				if (unit->getControllingPlayer() != local || !isTankHoldLive(unit)
					|| !isTankHoldDefender(tankHoldTemplate(unit))
					|| tankHoldDistanceSquared(unit, other) > sqr(TankHoldDockRadius)) continue;
				if (!first) out << ',';
				writeTankHoldObject(out, unit);
				first = false;
			}
			out << ']';
		}
		if (dock || campRoot)
		{
			if (campRoot) dock = TheGameLogic->findObjectByID(g_tankHoldDock);
			writeTankHoldSurvivors(out, dock, local);
		}
		out << '}';
		observer.write(out.str());
	}
	catch (...) { observer.fail(); }
}

void ArchipelagoState::sampleTankHold() noexcept
{
	auto& observer = g_tankHoldObservation;
	if (!observer.active() || observer.sealed() || g_tankHoldApproaching.empty()) return;
	try
	{
		const Object* dock = TheGameLogic->findObjectByID(g_tankHoldDock);
		if (!isTankHoldLive(dock)) return;
		for (auto it = g_tankHoldApproaching.begin(); it != g_tankHoldApproaching.end();)
		{
			const Object* unit = TheGameLogic->findObjectByID(*it);
			if (!unit || unit->isEffectivelyDead() || unit->isDestroyed())
			{
				it = g_tankHoldApproaching.erase(it);
				continue;
			}
			if (!isTankHoldLive(unit) || tankHoldDistanceSquared(unit, dock) > sqr(TankHoldDockRadius))
			{
				++it;
				continue;
			}
			std::ostringstream out;
			writeTankHoldHeader(out, "dock_arrival", m_lastAppliedReceivedItemSequence);
			out << ",\"subject\":"; writeTankHoldObject(out, unit);
			out << ",\"dock\":"; writeTankHoldObject(out, dock);
			writeTankHoldSurvivors(out, dock, ThePlayerList->getLocalPlayer());
			out << '}';
			observer.write(out.str());
			it = g_tankHoldApproaching.erase(it);
		}
	}
	catch (...) { observer.fail(); }
}

void ArchipelagoState::finishTankHold(const char* event) noexcept
{
	try
	{
		std::ostringstream out;
		writeTankHoldHeader(out, event, m_lastAppliedReceivedItemSequence);
		if (std::strcmp(event, "game_data_clear_begin") == 0)
		{
			const Object* dock = TheGameLogic->findObjectByID(g_tankHoldDock);
			out << ",\"dock\":"; writeTankHoldObject(out, dock);
			writeTankHoldSurvivors(out, dock, ThePlayerList->getLocalPlayer());
		}
		out << '}';
		g_tankHoldObservation.write(out.str());
	}
	catch (...) { g_tankHoldObservation.fail(); }
}

void ArchipelagoState::observeTankPathfinder(Player *player, Int event, Int scienceValue, Int result,
	const Object *killer, const Object *victim, Bool camp, Int requested, Int beforeValue) noexcept
{
	TankPathfinderObservation& observer = g_tankPathfinderObservation;
	static Int lastRank = -1, lastPoints = -1, lastXP = -1;
	static UnsignedInt lastSnapshot = 0;
	if (observer.sealed()) return;
	try
	{
		Player *local = ThePlayerList ? ThePlayerList->getLocalPlayer() : NULL;
		Campaign *campaign = TheCampaignManager ? TheCampaignManager->getCurrentCampaign() : NULL;
		Mission *mission = TheCampaignManager ? TheCampaignManager->getCurrentMission() : NULL;
		const char* groups[] = {"Shared_RocketInfantry", "Shared_InfantryVehicles",
			"Shared_WarFactoriesArmsDealers", "Shared_Artillery", "Shared_StrategyBuildings", "Shared_MiscInfantry"};
		const std::set<Int> starters = {0, 3, 6};
		bool context = m_initialized && m_slotData.isLoaded() && m_slotData.isFoundry()
			&& m_slotData.hasFreeUpgrades() && m_slotData.getUpgradeCatalogVersion() == 3
			&& !m_slotDataLoadFailed && !m_persistenceBlocked && !m_persistenceDirty
			&& m_promotionMode == "earned" && m_progressSeedId == "OFFLINE-TANK-PATHFINDER-20261026"
			&& m_progressSlotName == "TankPathfinderReview"
			&& m_slotData.getSeedId() == m_progressSeedId && m_slotData.getSlotName() == m_progressSlotName
			&& m_slotData.getSessionNonce() == "tank-pathfinder-prepared-not-live"
			&& m_lastImportedSessionNonce == m_slotData.getSessionNonce()
			&& m_lastAppliedReceivedItemSequence == 5
			&& m_startingGenerals == starters && m_sessionOptionStarterGenerals == starters
			&& m_receivedPromotions.empty() && m_receivedUpgrades.empty() && m_receivedVictoryMedals.empty()
			&& m_startingCashBonus == 0 && m_productionMultiplier == 1.0f && !m_disableZoomLimit
			&& local && local->getPlayerTemplate() && local->getPlayerTemplate()->getName() == "FactionAmericaAirForceGeneral"
			&& TheGameLogic && TheGameLogic->getGameMode() == GAME_SINGLE_PLAYER
			&& campaign && campaign->isChallengeCampaign() && campaign->m_name == "CHALLENGE_0"
			&& mission && mission->m_name == "Mission04"
			&& !TheGameLogic->isLoadingMap() && !TheGameLogic->isLoadingSave() && TheGameState
			&& APMapNames::matches("tank", APMapNames::leafFromPath(TheGameState->getPristineMapName().str()).c_str());
		for (const char* group : groups) context = context && m_unlockedGroupIds.count(AsciiString(group)) == 1;
		if (!context || !TheScienceStore || !TheThingFactory || !local->getMoney())
		{
			if (observer.active()) observer.fail();
			return;
		}
		if (player && player != local) return;
		if (event < 0 || event > 14 || ((event == 3 || event == 4) && (!killer || !victim)))
		{
			if (observer.active()) observer.fail();
			return;
		}
		const ScienceType pathfinder = TheScienceStore->getScienceFromInternalName("SCIENCE_Pathfinder");
		const ThingTemplate *unit = TheThingFactory->findTemplate("AirF_AmericaInfantryPathfinder", FALSE);
		if (pathfinder == SCIENCE_INVALID || !unit) { if (observer.active()) observer.fail(); return; }
		observer.begin(m_bridgeDirectoryPath.str());
		if (!observer.active()) return;
		const UnsignedInt frame = TheGameLogic->getFrame();
		const Int rank = local->getRankLevel(), points = local->getSciencePurchasePoints(), xp = local->getSkillPoints();
		if (event == 0 && observer.sequence() && rank == lastRank && points == lastPoints && xp == lastXP
			&& frame >= lastSnapshot && frame - lastSnapshot < 900) return;
		std::ostringstream out;
		const char *eventName = event == 0 ? "state" : event == 1 ? "purchase_before" : event == 2 ? "purchase_after"
			: event == 3 ? "kill_before" : event == 4 ? "kill_after" : event == 5 ? "script_victory_action"
			: event == 6 ? "script_defeat_action" : event == 7 ? "script_quick_victory_action"
			: event == 8 ? "xp_changed" : event == 9 ? "rank_reset" : event == 10 ? "rank_changed"
			: event == 11 ? "points_changed" : event == 12 ? "science_added"
			: event == 13 ? "pre_clear_state" : "sciences_reset";
		out << "{\"schemaVersion\":3,\"kind\":\"tank_pathfinder_observation\",\"caseId\":\"tank-pathfinder-evidence-v1\",\"runId\":\""
			<< observer.runId() << "\",\"sequence\":" << observer.sequence() << ",\"frame\":" << frame
			<< ",\"event\":\"" << eventName
			<< "\",\"playerIndex\":" << local->getPlayerIndex() << ",\"rank\":" << rank << ",\"xp\":" << xp
			<< ",\"points\":" << points << ",\"money\":" << local->getMoney()->countMoney()
			<< ",\"pathfinderCost\":" << TheScienceStore->getSciencePurchaseCost(pathfinder)
			<< ",\"pathfinderOwned\":" << (local->hasScience(pathfinder) ? "true" : "false")
			<< ",\"pathfinderPurchasable\":" << (local->isCapableOfPurchasingScience(pathfinder) ? "true" : "false")
			<< ",\"pathfinderPrerequisitesMet\":" << (local->hasPrereqsForScience(pathfinder) ? "true" : "false")
			<< ",\"pathfinderHidden\":" << (local->isScienceHidden(pathfinder) ? "true" : "false")
			<< ",\"pathfinderDisabled\":" << (local->isScienceDisabled(pathfinder) ? "true" : "false")
			<< ",\"unitUnlocked\":" << (isTemplateUnlocked(unit) ? "true" : "false")
			<< ",\"unitBuildable\":" << (local->canBuild(unit) ? "true" : "false")
			<< ",\"purchaseResult\":" << result << ",\"unlockedGroups\":[";
		bool first = true;
		for (const AsciiString& group : m_unlockedGroupIds)
		{
			if (!first) out << ',';
			out << '\"'; escapeJsonString(out, group.str()); out << '\"'; first = false;
		}
		out << "],\"purchasedScience\":\"";
		if ((event == 1 || event == 2 || event == 12) && scienceValue != SCIENCE_INVALID)
			escapeJsonString(out, TheScienceStore->getInternalNameForScience(static_cast<ScienceType>(scienceValue)).str());
		out << "\",\"kill\":";
		if (event == 3 || event == 4)
		{
			const Player *victimOwner = victim->getControllingPlayer();
			out << "{\"killerId\":" << static_cast<UnsignedInt>(killer->getID())
				<< ",\"victimId\":" << static_cast<UnsignedInt>(victim->getID())
				<< ",\"victimOwner\":" << (victimOwner ? victimOwner->getPlayerIndex() : -1)
				<< ",\"victimUnderConstruction\":" << (victim->testStatus(OBJECT_STATUS_UNDER_CONSTRUCTION) ? "true" : "false")
				<< ",\"registeredSpawn\":" << (camp ? "true" : "false") << ",\"victimCheckId\":\"";
			escapeJsonString(out, victim->getArchipelagoCheckId().str());
			out << "\",\"killerTemplate\":\"";
			if (killer->getTemplate()) escapeJsonString(out, killer->getTemplate()->getName().str());
			out << "\",\"victimTemplate\":\"";
			if (victim->getTemplate()) escapeJsonString(out, victim->getTemplate()->getName().str());
			out << "\"}";
		}
		else out << "null";
		out << ",\"change\":";
		if (event >= 8 && event <= 11)
			out << "{\"requested\":" << requested << ",\"before\":" << beforeValue << ",\"after\":"
				<< (event == 8 ? xp : event == 11 ? points : rank) << "}";
		else out << "null";
		out << ",\"context\":{\"seedId\":\""; escapeJsonString(out, m_progressSeedId.str());
		out << "\",\"slotName\":\""; escapeJsonString(out, m_progressSlotName.str());
		out << "\",\"sessionNonce\":\""; escapeJsonString(out, m_slotData.getSessionNonce().str());
		out << "\",\"sourceHash\":\""; escapeJsonString(out, m_slotData.getSourceHash().str());
		out << "\",\"combatProfileHash\":\""; escapeJsonString(out, m_slotData.getCombatProfileHash().str());
		out << "\",\"mapPath\":\""; escapeJsonString(out, TheGameState->getPristineMapName().str());
		out << "\",\"campaign\":\""; escapeJsonString(out, campaign->m_name.str());
		out << "\",\"mission\":\""; escapeJsonString(out, mission->m_name.str());
		out << "\",\"saveMapPath\":\""; escapeJsonString(out, TheGameState->getSaveGameInfo()->saveGameMapName.str());
		out << "\",\"playerTemplate\":\"FactionAmericaAirForceGeneral\",\"saveReloadVerified\":false}}";
		observer.write(out.str());
		lastRank = rank; lastPoints = points; lastXP = xp; lastSnapshot = frame;
	}
	catch (...) { observer.fail(); }
}

void ArchipelagoState::observeTankPathfinderBoundary(Int event) noexcept
{
	if (g_tankHoldObservation.active())
	{
		if (event == 0 && !g_tankHoldClear)
		{
			finishTankHold("game_data_clear_begin");
			g_tankHoldClear = true;
			g_tankHoldObservation.seal();
		}
		else if (event == 1 && g_tankHoldReset)
		{
			finishTankHold("engine_execute_returned");
			g_tankHoldObservation.close();
		}
		else if (event == 2) finishTankHold("application_quit_requested");
		else if (event == 3 && !g_tankHoldClear) finishTankHold("mission_quit_requested");
		else g_tankHoldObservation.fail();
	}
	TankPathfinderObservation& observer = g_tankPathfinderObservation;
	if (!observer.active()) return;
	try
	{
		if (event == 0)
		{
			observeTankPathfinder(NULL, 13, -1, -1);
			observer.boundary("game_data_clear_begin");
			observer.seal();
		}
		else if (event == 1)
		{
			observer.boundary("engine_execute_returned");
			observer.close();
		}
		else if (event == 2) observer.boundary("application_quit_requested");
		else if (event == 3) observer.boundary("mission_quit_requested");
		else observer.fail();
	}
	catch (...) { observer.fail(); }
}

Bool ArchipelagoState::isUnitUnlocked( const AsciiString &templateName ) const
{
	if(m_unitPolicy.enabled())
		if(const auto* row=APIndividualCatalog::native(templateName.str()))
		{
			if (!m_unitPolicy.categories() || APIndividualUnits::hasCategoryMember(row))
			{
				const Player* player=ThePlayerList?ThePlayerList->getLocalPlayer():NULL;
				const Bool ready=!m_persistenceBlocked && !m_persistenceDirty && !m_slotDataLoadFailed
					&& m_slotData.isLoaded() && m_slotData.getUnitPolicy().id==m_unitPolicy.id
					&& m_slotData.getSeedId()==m_progressSeedId && m_slotData.getSlotName()==m_progressSlotName
					&& m_slotData.isSelectedStarterGeneral(row->general) && getRewardGenerals().count(row->general)
					&& TheGameLogic && TheGameLogic->getGameMode()==GAME_SINGLE_PLAYER;
				return APIndividualUnits::owns(m_unitPolicy,m_receivedUnitItems,row,
					player && player->getPlayerTemplate()?player->getPlayerTemplate()->getName().str():"",ready);
			}
		}
	const auto* freeUpgrade = APFreeUpgradeRegistry::findNative(templateName.str());
	Player* localPlayer = ThePlayerList ? ThePlayerList->getLocalPlayer() : NULL;
	if(APRosterPolicy::modern(m_upgradeMode.str())&&localPlayer&&localPlayer->getPlayerTemplate())
	{
		Bool matchedUpgradeRow = FALSE;
		for(const auto& r:APRosterCatalog::Upgrades)
			if(std::string(r.native)==templateName.str()&&r.scoped==APRosterPolicy::scoped(m_upgradeMode.str())&&coalitionMatchesGeneral(localPlayer,r.general))
			{
				matchedUpgradeRow = TRUE;
				if (ownsScopedUpgrade(localPlayer,&r)) return TRUE;
			}
		if (matchedUpgradeRow) return FALSE;
	}
	if (freeUpgrade && localPlayer && localPlayer->getPlayerTemplate())
	{
		if (isCoalitionPlayer(localPlayer))
		{
			if (ownsFreeUpgrade(localPlayer, freeUpgrade->key)) return TRUE;
		}
		else
		{
			const auto* freeRoute = APFreeUpgradeRegistry::route(freeUpgrade->key, localPlayer->getPlayerTemplate()->getName().str());
			if (freeRoute && ownsFreeUpgrade(localPlayer, freeUpgrade->key)) return TRUE;
		}
	}
	const AsciiString resolved = resolveLegacyTemplateName(templateName);
	if (isAlwaysUnlocked(resolved))
		return TRUE;
	if (m_unlockedUnits.find(resolved) != m_unlockedUnits.end())
		return TRUE;
	return m_unlockedUnits.find(templateName) != m_unlockedUnits.end();
}

Bool ArchipelagoState::isIndividualUnitPurchaseBlocked( const Player *player, const ThingTemplate *unit ) const
{
	if (!m_unitPolicy.enabled() || !player || !unit || !ThePlayerList
		|| player != ThePlayerList->getLocalPlayer() || !TheGameLogic
		|| TheGameLogic->getGameMode() != GAME_SINGLE_PLAYER)
		return FALSE;
	const auto* row = APIndividualCatalog::native(unit->getName().str());
	if (!row)
		return FALSE;
	if (m_unitPolicy.categories() && !APIndividualUnits::hasCategoryMember(row))
		return FALSE; // GLA Radar Van belongs to Upgrade_Radar, not category members.
	return !isUnitUnlocked(unit->getName());
}

static std::string stripCoalitionGeneralPrefix(const char* name)
{
	if (!name || !*name) return "";
	static const char* const kPrefixes[] = {
		"AirF_", "Lazr_", "SupW_", "Tank_", "Infa_", "Nuke_", "Chem_", "Demo_", "Slth_"
	};
	for (size_t i = 0; i < sizeof(kPrefixes) / sizeof(kPrefixes[0]); ++i)
	{
		if (startsWithNoCase(AsciiString(name), kPrefixes[i]))
			return std::string(name + std::strlen(kPrefixes[i]));
	}
	return std::string(name);
}

static AsciiString mapCoalitionTemplateToRetail(const AsciiString& nm)
{
	static const struct { const char* coal; const char* retail; } kCoalUnlockMap[] = {
		{ "AP_CoalitionCrusader", "AmericaTankCrusader" },
		{ "AP_CoalitionBattleMaster", "ChinaTankBattleMaster" },
		{ "AP_CoalitionOverlord", "ChinaTankOverlord" },
		{ "AP_CoalitionHelix", "ChinaVehicleHelix" },
		{ "AP_CoalitionTunnel", "GLATunnelNetwork" },
		{ "AP_CoalitionStinger", "GLAStingerSite" },
		{ "AP_CoalitionSCUD", "GLAVehicleScudLauncher" },
		{ "AP_CoalitionUSABarracks", "AmericaBarracks" },
		{ "AP_CoalitionUSAWarFactory", "AmericaWarFactory" },
		{ "AP_CoalitionUSAAirfield", "AmericaAirfield" },
		{ "AP_CoalitionChinaBarracks", "ChinaBarracks" },
		{ "AP_CoalitionChinaWarFactory", "ChinaWarFactory" },
		{ "AP_CoalitionChinaAirfield", "ChinaAirfield" },
		{ "AP_CoalitionGLABarracks", "GLABarracks" },
		{ "AP_CoalitionGLAArmsDealer", "GLAArmsDealer" },
		{ "AP_CoalitionCommandCenter", "AmericaCommandCenter" },
	};
	for (size_t i = 0; i < sizeof(kCoalUnlockMap) / sizeof(kCoalUnlockMap[0]); ++i)
	{
		if (nm.compareNoCase(kCoalUnlockMap[i].coal) == 0)
			return AsciiString(kCoalUnlockMap[i].retail);
	}
	return nm;
}

static Int coalitionScienceFaction(const char* sciName)
{
	if (!sciName || !*sciName) return -2;
	const std::string low = toLowerString(sciName);
	if (low.find("spydrone") != std::string::npos
		|| low.find("a10thunderboltmissilestrike") != std::string::npos
		|| low.find("daisycutter") != std::string::npos)
		return 0; // USA
	if (low.find("artillerytraining") != std::string::npos
		|| low.find("artillerybarrage") != std::string::npos
		|| low.find("emppulse") != std::string::npos)
		return 1; // China
	if (low.find("cashbounty") != std::string::npos
		|| low.find("rebelambush") != std::string::npos
		|| low.find("sneakattack") != std::string::npos)
		return 2; // GLA
	if (low.find("emergencyrepair") != std::string::npos)
		return -1; // Coalition-universal (available if any general unlocked)
	return -2;
}

Bool ArchipelagoState::isTemplateBuildBlockedForPlayer( const Player *player, const ThingTemplate *tmpl ) const
{
	if (!player || !tmpl || !ThePlayerList
		|| player != ThePlayerList->getLocalPlayer() || !TheGameLogic
		|| TheGameLogic->getGameMode() != GAME_SINGLE_PLAYER)
		return FALSE;
	if (isCoalitionPlayer(player))
	{
		const AsciiString nm = tmpl->getName();
		if (nm.compareNoCase("AP_CoalitionUSADozer") == 0)
			return !hasUnlockedGeneralInFaction(0);
		if (nm.compareNoCase("AP_CoalitionChinaDozer") == 0)
			return !hasUnlockedGeneralInFaction(1);
		if (nm.compareNoCase("AP_CoalitionGLAWorker") == 0)
			return !hasUnlockedGeneralInFaction(2);
		if (nm.compareNoCase("AP_CoalitionCommandCenter") == 0)
			return FALSE;
		if (isCoalitionSuperweaponCapped(player, tmpl))
			return TRUE;
		// Enforce sub-general & faction gates FIRST without bypassing AP unit/building locks!
		if (nm.compareNoCase("Lazr_AmericaTankCrusader") == 0 && m_unlockedGenerals.count(GENERAL_USA_LASER) == 0)
			return TRUE;
		if (nm.compareNoCase("Lazr_AmericaPatriotBattery") == 0 && m_unlockedGenerals.count(GENERAL_USA_LASER) == 0)
			return TRUE;
		if (nm.compareNoCase("AirF_AmericaVehicleChinook") == 0 && m_unlockedGenerals.count(GENERAL_USA_AIRFORCE) == 0)
			return TRUE;
		if (nm.compareNoCase("Infa_ChinaInfantryMiniGunner") == 0 && m_unlockedGenerals.count(GENERAL_CHINA_INFANTRY) == 0)
			return TRUE;
		if (nm.compareNoCase("Chem_GLAInfantryRebel") == 0 && m_unlockedGenerals.count(GENERAL_GLA_TOXIN) == 0)
			return TRUE;
		if (nm.compareNoCase("Slth_GLAInfantryRebel") == 0 && !hasUnlockedGeneralInFaction(2))
			return TRUE;
		if (nm.compareNoCase("AP_CoalitionCrusader") == 0 && !hasUnlockedGeneralInFaction(0))
			return TRUE;
		// Map Coalition production/Chimera templates to their retail AP unlock equivalents and evaluate
		// across the union of unlocked generals so un-unlocked AP units/buildings stay blocked on Boss.
		const AsciiString unlockTarget = mapCoalitionTemplateToRetail(nm);
		if (isAlwaysUnlocked(unlockTarget))
			return FALSE;
		// Check APIndividualUnits (grouped_per_general / individual_shared / individual_general) by
		// canonical unprefixed suffix across ALL unlocked selected starter generals.
		if (m_unitPolicy.enabled())
		{
			const Bool ready = !m_persistenceBlocked && !m_persistenceDirty && !m_slotDataLoadFailed
				&& m_slotData.isLoaded() && m_slotData.getUnitPolicy().id == m_unitPolicy.id
				&& m_slotData.getSeedId() == m_progressSeedId && m_slotData.getSlotName() == m_progressSlotName;
			const std::string wantSuffix = toLowerString(stripCoalitionGeneralPrefix(unlockTarget.str()).c_str());
			const Bool isOverlord = (wantSuffix == "chinatankoverlord" || wantSuffix == "chinatankemperor");
			const Bool isCoalCrusader = (nm.compareNoCase("AP_CoalitionCrusader") == 0);
			if (isCoalCrusader)
			{
				if (ready)
				{
					// Unlocked if player owns Shared_Tanks (grouped) or any tank unit/category on an unlocked general.
					if (isGroupUnlocked(AsciiString("Shared_Tanks")))
						return FALSE;
					for (const auto& cat : APRosterCatalog::Categories)
					{
						if (m_unitPolicy.categories() && m_slotData.isSelectedStarterGeneral(cat.general)
							&& getRewardGenerals().count(cat.general)
							&& std::string(cat.key).find("Shared_Tanks") != std::string::npos
							&& m_receivedUnitItems.count(AsciiString(cat.key)))
							return FALSE;
					}
					for (const auto& row : APIndividualCatalog::Entries)
					{
						if (!m_slotData.isSelectedStarterGeneral(row.general) || !getRewardGenerals().count(row.general))
							continue;
						const std::string rs = toLowerString(stripCoalitionGeneralPrefix(row.engine).c_str());
						if (rs.find("tankcrusader") != std::string::npos || rs.find("tankbattlemaster") != std::string::npos || rs.find("tankscorpion") != std::string::npos)
						{
							if (APIndividualUnits::owns(m_unitPolicy, m_receivedUnitItems, &row, APIndividualUnits::side(row.general), ready))
								return FALSE;
						}
					}
				}
				return TRUE;
			}
			Bool anyCatalogMatch = FALSE;
			for (const auto& row : APIndividualCatalog::Entries)
			{
				const std::string rowSuffix = toLowerString(stripCoalitionGeneralPrefix(row.engine).c_str());
				const Bool matched = (rowSuffix == wantSuffix)
					|| (isOverlord && (rowSuffix == "chinatankoverlord" || rowSuffix == "chinatankemperor"));
				if (!matched)
					continue;
				if (m_unitPolicy.categories() && !APIndividualUnits::hasCategoryMember(&row))
					continue;
				anyCatalogMatch = TRUE;
				if (m_slotData.isSelectedStarterGeneral(row.general) && getRewardGenerals().count(row.general)
					&& APIndividualUnits::owns(m_unitPolicy, m_receivedUnitItems, &row, APIndividualUnits::side(row.general), ready))
					return FALSE;
			}
			if (anyCatalogMatch)
				return TRUE;
		}
		// Check legacy / grouped unlocks & tracked unlock groups.
		const AsciiString resolved = resolveLegacyTemplateName(unlockTarget);
		if (m_unlockedUnits.count(resolved) != 0 || m_unlockedUnits.count(unlockTarget) != 0
			|| m_unlockedBuildings.count(resolved) != 0 || m_unlockedBuildings.count(unlockTarget) != 0)
			return FALSE;
		if (TheUnlockRegistry != NULL && TheUnlockRegistry->findGroupForTemplate(unlockTarget) != NULL)
			return !isUnitUnlocked(unlockTarget) && !isBuildingUnlocked(unlockTarget);
		return FALSE;
	}
	if (isIndividualUnitPurchaseBlocked(player, tmpl))
		return TRUE;
	return !isTemplateUnlocked(tmpl);
}

Bool ArchipelagoState::isUpgradeBuildBlockedForPlayer( const Player *player, const UpgradeTemplate *upgrade ) const
{
	if (!player || !upgrade || !ThePlayerList
		|| player != ThePlayerList->getLocalPlayer() || !TheGameLogic
		|| TheGameLogic->getGameMode() != GAME_SINGLE_PLAYER)
		return FALSE;
	if (isFreeUpgradePurchaseBlocked(player, upgrade))
		return TRUE;
	const AsciiString &upgradeName = upgrade->getUpgradeName();
	if (isAlwaysUnlocked(upgradeName))
		return FALSE;
	if (upgradeName.compareNoCase("Upgrade_InfantryCaptureBuilding") == 0)
		return !isUnitUnlocked(upgradeName);
	if (TheUnlockRegistry != NULL && TheUnlockRegistry->findGroupForTemplate(upgradeName) != NULL)
		return !isUnitUnlocked(upgradeName);
	return FALSE;
}

AsciiString ArchipelagoState::getLockGroupDisplayNameForTemplate( const AsciiString &templateName ) const
{
	if (templateName.isEmpty() || TheUnlockRegistry == NULL)
		return AsciiString::TheEmptyString;
	const UnlockGroup *group = TheUnlockRegistry->findGroupForTemplate(templateName);
	if (group == NULL)
		return AsciiString::TheEmptyString;
	return group->displayName.isNotEmpty() ? group->displayName : group->groupName;
}

Bool ArchipelagoState::usesShuffledPromotionsForPlayer( const Player *player ) const
{
	return APPromotionPolicy::isShuffled(m_promotionMode.str()) && m_progressSeedId.isNotEmpty() && m_progressSlotName.isNotEmpty() && player && ThePlayerList
		&& player == ThePlayerList->getLocalPlayer() && player->getPlayerTemplate() && TheGameLogic
		&& TheGameLogic->getGameMode() == GAME_SINGLE_PLAYER;
}

Bool ArchipelagoState::isScienceAvailableForPlayer( const Player *player, Int science ) const
{
	if (!TheScienceStore || !player) return TRUE;
	if (isCoalitionPlayer(player))
	{
		const AsciiString sciName = TheScienceStore->getInternalNameForScience((ScienceType)science);
		const Int fac = coalitionScienceFaction(sciName.str());
		if (fac >= 0 && !hasUnlockedGeneralInFaction(fac))
			return FALSE;
		if (fac >= -1 && usesShuffledPromotionsForPlayer(player))
		{
			// Strict shuffled mode: available only once granted from collected AP promotion items.
			if (m_promotionMode.compareNoCase("shuffled_optional") != 0)
				return player->hasScience((ScienceType)science);
		}
		return TRUE;
	}
	if (!usesShuffledPromotionsForPlayer(player)) return TRUE;
	const auto* entry = APPromotionRegistry::find(player->getPlayerTemplate()->getName().str(),
		TheScienceStore->getInternalNameForScience((ScienceType)science).str());
	return !entry || !APPromotionPolicy::accepts(m_promotionMode.str(), entry) || (!m_persistenceBlocked && !m_persistenceDirty
		&& !m_slotDataLoadFailed && m_slotData.hasShuffledPromotions()
		&& m_slotData.isSelectedStarterGeneral(entry->general)
		&& getRewardGenerals().count(entry->general) && m_receivedPromotions.count(AsciiString(entry->key)));
}

Bool ArchipelagoState::mayPurchaseScience( const Player *player, Int science ) const
{
	if (!TheScienceStore || !player) return TRUE;
	if (isCoalitionPlayer(player))
	{
		const AsciiString sciName = TheScienceStore->getInternalNameForScience((ScienceType)science);
		const Int fac = coalitionScienceFaction(sciName.str());
		if (fac >= 0 && !hasUnlockedGeneralInFaction(fac))
			return FALSE;
		if (fac >= -1 && usesShuffledPromotionsForPlayer(player) && m_promotionMode.compareNoCase("shuffled_optional") != 0)
			return FALSE;
		return TRUE;
	}
	if (!usesShuffledPromotionsForPlayer(player)) return TRUE;
	// Managed sciences arrive as separate AP permissions, never as a point purchase.
	return !APPromotionPolicy::accepts(m_promotionMode.str(), APPromotionRegistry::find(player->getPlayerTemplate()->getName().str(),
		TheScienceStore->getInternalNameForScience((ScienceType)science).str()));
}

Bool ArchipelagoState::freeUpgradeContext( const Player *player ) const
{
	return player && ThePlayerList && player == ThePlayerList->getLocalPlayer() && player->getPlayerTemplate()
		&& TheUpgradeCenter && TheControlBar && TheGameLogic && TheGameLogic->getGameMode() == GAME_SINGLE_PLAYER
		&& !TheGameLogic->isLoadingMap() && !TheGameLogic->isLoadingSave()
		&& !m_persistenceBlocked && !m_persistenceDirty && !m_slotDataLoadFailed
		&& m_slotData.hasFreeUpgrades() && m_slotData.getSeedId() == m_progressSeedId
		&& m_slotData.getSlotName() == m_progressSlotName
		&& APFreeUpgradePolicy::catalogVersion(m_upgradeMode.str()) == m_slotData.getUpgradeCatalogVersion();
}

Bool ArchipelagoState::ownsFreeUpgrade( const Player *player, const char *key ) const
{
	const auto* entry = APFreeUpgradeRegistry::find(key);
	if (!freeUpgradeContext(player) || !APFreeUpgradePolicy::accepts(m_upgradeMode.str(), entry)) return FALSE;
	if (isCoalitionPlayer(player))
	{
		for (Int g : getRewardGenerals())
		{
			if (!m_slotData.isSelectedStarterGeneral(g)) continue;
			const auto* route = APFreeUpgradeRegistry::route(key, APIndividualUnits::side(g));
			if (route && (entry->requiredGroup[0] ? m_unlockedGroupIds.count(AsciiString(entry->requiredGroup))
				: m_receivedUpgrades.count(AsciiString(key))))
				return TRUE;
		}
		return FALSE;
	}
	const auto* route = APFreeUpgradeRegistry::route(key, player->getPlayerTemplate()->getName().str());
	return route && m_slotData.isSelectedStarterGeneral(route->general) && getRewardGenerals().count(route->general)
		&& (entry->requiredGroup[0] ? m_unlockedGroupIds.count(AsciiString(entry->requiredGroup))
			: m_receivedUpgrades.count(AsciiString(key)));
}

static Int installedAPAddon(const Object *obj, Int family)
{
	for(const auto& addon:APRosterCatalog::Upgrades)if(addon.addonFamily==family){
		const auto* upgrade=TheUpgradeCenter->findUpgrade(AsciiString(addon.native));
		if(upgrade&&obj->hasUpgrade(upgrade))return addon.addonCode;
	}
	for (const auto& addon : APFreeUpgradeRegistry::NativeAddons)
		if (addon.family == family)
		{
			const UpgradeTemplate* upgrade = TheUpgradeCenter->findUpgrade(AsciiString(addon.upgrade));
			if (upgrade && obj->hasUpgrade(upgrade)) return addon.code;
		}
	return 0;
}

Bool ArchipelagoState::isFreeUpgradeOwnedByPlayer( const Player *player, const UpgradeTemplate *upgrade ) const
{
	if(APRosterPolicy::modern(m_upgradeMode.str())){
		if(player&&player->getPlayerTemplate()&&upgrade){
			for(const auto& r:APRosterCatalog::Upgrades)
				if(std::string(r.native)==upgrade->getUpgradeName().str()&&r.scoped==APRosterPolicy::scoped(m_upgradeMode.str())&&coalitionMatchesGeneral(player,r.general))
					if(r.addonFamily != 1 && ownsScopedUpgrade(player,&r)) return TRUE;
			const auto* entry = APFreeUpgradeRegistry::findNative(upgrade->getUpgradeName().str());
			if (entry && entry->requiredGroup[0] && freeUpgradeContext(player)) {
				if (isCoalitionPlayer(player))
					return ownsFreeUpgrade(player, entry->key);
				const auto* route = APFreeUpgradeRegistry::route(entry->key, player->getPlayerTemplate()->getName().str());
				return route && m_slotData.isSelectedStarterGeneral(route->general) && getRewardGenerals().count(route->general)
					&& m_unlockedGroupIds.count(AsciiString(entry->requiredGroup));
			}
		}
		return FALSE;
	}
	const auto* entry = upgrade ? APFreeUpgradeRegistry::findNative(upgrade->getUpgradeName().str()) : NULL;
	if (entry && entry->addonFamily == 1) return FALSE; // Replacement USA drones cost normal cash & build time after the 1 free drone.
	return APFreeUpgradePolicy::catalogVersion(m_upgradeMode.str()) >= 3 && entry && ownsFreeUpgrade(player, entry->key);
}

Bool ArchipelagoState::isFreeDroneReplacementAllowed( const Object *obj, const UpgradeTemplate *upgrade ) const
{
	Player* player = obj ? obj->getControllingPlayer() : NULL;
	if (!obj || !upgrade || !freeUpgradeContext(player) || upgrade->getUpgradeType() != UPGRADE_TYPE_OBJECT
		|| obj->isEffectivelyDead() || obj->isDisabled()
		|| obj->testStatus(OBJECT_STATUS_UNDER_CONSTRUCTION)
		|| obj->testScriptStatusBit(OBJECT_STATUS_SCRIPT_DISABLED) || obj->testScriptStatusBit(OBJECT_STATUS_SCRIPT_UNPOWERED)
		|| (TheAPCombatBehavior && TheAPCombatBehavior->isCampUnit(obj))) return FALSE;
	const Int remembered = obj->getAPFreeAddonOwner() == player->getPlayerIndex() ? obj->getAPFreeAddonChoice() : 0;
	if (remembered == 0 || installedAPAddon(obj, 1) != 0) return FALSE;
	if (APRosterPolicy::modern(m_upgradeMode.str())) {
		for (const auto& r : APRosterCatalog::Upgrades)
			if (r.addonFamily == 1 && std::string(r.native) == upgrade->getUpgradeName().str()
				&& ownsScopedUpgrade(player, &r) && APRosterCatalog::target(r, obj->getTemplate()->getName().str()))
				return TRUE;
		return FALSE;
	}
	const auto* entry = APFreeUpgradeRegistry::findNative(upgrade->getUpgradeName().str());
	if (!entry || entry->addonFamily != 1 || !ownsFreeUpgrade(player, entry->key)) return FALSE;
	const auto* route = APFreeUpgradeRegistry::route(entry->key, player->getPlayerTemplate()->getName().str());
	return route && APFreeUpgradeRegistry::objectTarget(entry->key, route->general, obj->getTemplate()->getName().str());
}

Bool ArchipelagoState::isFreeUpgradeChoiceAvailable( Object *obj, const UpgradeTemplate *upgrade ) const
{
	if(APRosterPolicy::modern(m_upgradeMode.str()))return scopedUpgradeChoice(obj,upgrade);
	const auto* entry = upgrade ? APFreeUpgradeRegistry::findNative(upgrade->getUpgradeName().str()) : NULL;
	Player* player = obj ? obj->getControllingPlayer() : NULL;
	if (APFreeUpgradePolicy::catalogVersion(m_upgradeMode.str()) < 3 || !entry || !entry->addonFamily
		|| upgrade->getUpgradeType() != UPGRADE_TYPE_OBJECT
		|| !ownsFreeUpgrade(player, entry->key) || obj->isEffectivelyDead() || obj->isDisabled()
		|| obj->testStatus(OBJECT_STATUS_UNDER_CONSTRUCTION)
		|| obj->testScriptStatusBit(OBJECT_STATUS_SCRIPT_DISABLED) || obj->testScriptStatusBit(OBJECT_STATUS_SCRIPT_UNPOWERED)
		|| (TheAPCombatBehavior && TheAPCombatBehavior->isCampUnit(obj))) return FALSE;
	const auto* route = APFreeUpgradeRegistry::route(entry->key, player->getPlayerTemplate()->getName().str());
	if (!route || !APFreeUpgradeRegistry::objectTarget(entry->key, route->general, obj->getTemplate()->getName().str())) return FALSE;
	const Int remembered = obj->getAPFreeAddonOwner() == player->getPlayerIndex() ? obj->getAPFreeAddonChoice() : 0;
	if (!APFreeAddonPolicy::mayChoose(installedAPAddon(obj, entry->addonFamily), remembered, entry->addonCode)
		|| !obj->affectedByUpgrade(upgrade) || !obj->canProduceUpgrade(upgrade)) return FALSE;
	ProductionUpdateInterface* production = obj->getProductionUpdateInterface();
	if (!production || production->firstProduction()) return FALSE; // Respect an already queued native addon.
	const CommandSet* commands = TheControlBar->findCommandSet(obj->getCommandSetString());
	if (!commands) return FALSE;
	for (Int i = 0; i < MAX_COMMANDS_PER_SET; ++i)
	{
		const CommandButton* button = commands->getCommandButton(i);
		if (!button || button->getCommandType() != GUI_COMMAND_OBJECT_UPGRADE || button->getUpgradeTemplate() != upgrade) continue;
		for (size_t s = 0; s < button->getScienceVec().size(); ++s)
			if (!player->hasScience(button->getScienceVec()[s])) return FALSE;
		return TRUE;
	}
	return FALSE;
}

Bool ArchipelagoState::applyFreeUpgradeChoice( Object *obj, const UpgradeTemplate *upgrade )
{
	if (!isFreeUpgradeChoiceAvailable(obj, upgrade)) return FALSE;
	if(APRosterPolicy::modern(m_upgradeMode.str())){
		for(const auto& r:APRosterCatalog::Upgrades)if(std::string(r.native)==upgrade->getUpgradeName().str()&&ownsScopedUpgrade(obj->getControllingPlayer(),&r)){
			obj->setAPFreeAddonChoice(obj->getControllingPlayer()->getPlayerIndex(),r.addonCode);obj->giveUpgrade(upgrade);return TRUE;
		}
		return FALSE;
	}
	const auto* entry = APFreeUpgradeRegistry::findNative(upgrade->getUpgradeName().str());
	obj->setAPFreeAddonChoice(obj->getControllingPlayer()->getPlayerIndex(), entry->addonCode);
	obj->giveUpgrade(upgrade); // Native effect, immediately; no money, research queue or replacement.
	return TRUE;
}

Bool ArchipelagoState::isFreeUpgradePurchaseBlocked( const Player *player, const UpgradeTemplate *upgrade ) const
{
	if (!APFreeUpgradePolicy::catalogVersion(m_upgradeMode.str()) || !player || !upgrade || !ThePlayerList || !TheGameLogic
		|| player != ThePlayerList->getLocalPlayer() || !player->getPlayerTemplate()
		|| TheGameLogic->getGameMode() != GAME_SINGLE_PLAYER) return FALSE;
	if(APRosterPolicy::modern(m_upgradeMode.str())){
		for(const auto& r:APRosterCatalog::Upgrades)if(std::string(r.native)==upgrade->getUpgradeName().str()&&r.scoped==APRosterPolicy::scoped(m_upgradeMode.str())&&coalitionMatchesGeneral(player,r.general))return TRUE;
		for(const auto& entry:APFreeUpgradeRegistry::Entries)if(entry.requiredGroup[0]&&upgrade->getUpgradeName()==entry.upgrade){
			if (isCoalitionPlayer(player)) {
				for (Int g : getRewardGenerals()) if (m_slotData.isSelectedStarterGeneral(g) && APFreeUpgradeRegistry::route(entry.key, APIndividualUnits::side(g))) return TRUE;
			} else if (APFreeUpgradeRegistry::route(entry.key,player->getPlayerTemplate()->getName().str())) return TRUE;
		}
		return FALSE;
	}
	for (const auto& entry : APFreeUpgradeRegistry::Entries)
		if (APFreeUpgradePolicy::accepts(m_upgradeMode.str(), &entry) && upgrade->getUpgradeName() == entry.upgrade)
		{
			if (isCoalitionPlayer(player)) {
				for (Int g : getRewardGenerals()) if (m_slotData.isSelectedStarterGeneral(g) && APFreeUpgradeRegistry::route(entry.key, APIndividualUnits::side(g))) return TRUE;
			} else if (APFreeUpgradeRegistry::route(entry.key, player->getPlayerTemplate()->getName().str())) return TRUE;
		}
	return FALSE;
}

void ArchipelagoState::reconcileFreeUpgrades( void )
{
	if(APRosterPolicy::modern(m_upgradeMode.str())){reconcileScopedUpgrades();return;}
	Player* player = ThePlayerList ? ThePlayerList->getLocalPlayer() : NULL;
	if (!freeUpgradeContext(player)) return;
	const Bool coal = isCoalitionPlayer(player);
	for (const auto& row : APFreeUpgradeRegistry::Entries)
	{
		const auto* entry = &row;
		const AsciiString key(entry->key);
		if (!ownsFreeUpgrade(player, entry->key)) continue;
		const auto* route = coal ? NULL : APFreeUpgradeRegistry::route(entry->key, player->getPlayerTemplate()->getName().str());
		if (!coal && !route) continue;
		const UpgradeTemplate* upgrade = TheUpgradeCenter->findUpgrade(AsciiString(entry->upgrade));
		if (!upgrade || (upgrade->getUpgradeType() == UPGRADE_TYPE_OBJECT) != entry->objectUpgrade) continue;
		if (!entry->objectUpgrade)
		{
			// Native completion updates existing units and the player's future-unit mask.
			if (!player->hasUpgradeComplete(upgrade)) player->addUpgrade(upgrade, UPGRADE_STATUS_COMPLETE);
			continue;
		}
		const UpgradeTemplate* scout = TheUpgradeCenter->findUpgrade(AsciiString("Upgrade_AmericaScoutDrone"));
		const UpgradeTemplate* hellfire = TheUpgradeCenter->findUpgrade(AsciiString("Upgrade_AmericaHellfireDrone"));
		for (Object* obj = TheGameLogic->getFirstObject(); obj; )
		{
			Object* next = obj->getNextObject(); // The native upgrade may create a drone.
			Bool objTargeted = FALSE;
			if (obj->getControllingPlayer() == player && !obj->isEffectivelyDead()
				&& !obj->testStatus(OBJECT_STATUS_UNDER_CONSTRUCTION)
				&& !(TheAPCombatBehavior && TheAPCombatBehavior->isCampUnit(obj)))
			{
				if (!coal)
					objTargeted = APFreeUpgradeRegistry::objectTarget(entry->key, route->general, obj->getTemplate()->getName().str());
				else
					objTargeted = obj->affectedByUpgrade(upgrade);
			}
			if (objTargeted)
			{
				if (APFreeUpgradePolicy::catalogVersion(m_upgradeMode.str()) >= 3 && entry->addonFamily)
				{
					const Int owner = player->getPlayerIndex();
					if (obj->getAPFreeAddonOwner() != owner) obj->setAPFreeAddonChoice(owner, 0);
					const Int installed = installedAPAddon(obj, entry->addonFamily);
					if (installed)
					{
						// Hellfire is unmanaged: protect it while installed without consuming the 1 free drone.
						if (installed != 3) obj->setAPFreeAddonChoice(owner, installed);
					}
					else
					{
						Int count = 0, sole = 0;
						for (const auto& candidate : APFreeUpgradeRegistry::Entries)
							if (candidate.addonFamily == entry->addonFamily)
							{
								const UpgradeTemplate* u = TheUpgradeCenter->findUpgrade(AsciiString(candidate.upgrade));
								if (isFreeUpgradeChoiceAvailable(obj, u)) { ++count; sole = candidate.addonCode; }
							}
						const Int choice = APFreeAddonPolicy::automaticChoice(0, obj->getAPFreeAddonChoice(), count, sole);
						if (choice == entry->addonCode) applyFreeUpgradeChoice(obj, upgrade);
					}
				}
				else if (!obj->hasUpgrade(upgrade) && obj->affectedByUpgrade(upgrade)
					&& (key != "battle_drones" || (!(scout && obj->hasUpgrade(scout)) && !(hellfire && obj->hasUpgrade(hellfire)))))
					obj->giveUpgrade(upgrade);
			}
			obj = next;
		}
	}
}

Bool ArchipelagoState::ownsScopedUpgrade(const Player *player,const APRosterCatalog::Upgrade *entry) const
{
	return freeUpgradeContext(player)&&entry&&entry->scoped==APRosterPolicy::scoped(m_upgradeMode.str())
		&&coalitionMatchesGeneral(player,entry->general)
		&&m_slotData.isSelectedStarterGeneral(entry->general)&&getRewardGenerals().count(entry->general)
		&&m_receivedUpgrades.count(AsciiString(entry->key));
}

Bool ArchipelagoState::hasCaptureBuildingForGeneral(Int generalIndex) const
{
	if (generalIndex < 0 || generalIndex >= GENERAL_COUNT)
		return FALSE;
	if (APRosterPolicy::modern(m_upgradeMode.str()))
	{
		const bool wantScoped = APRosterPolicy::scoped(m_upgradeMode.str());
		for (const auto& r : APRosterCatalog::Upgrades)
		{
			if (r.scoped == wantScoped && r.general == generalIndex
				&& std::strcmp(r.native, "Upgrade_InfantryCaptureBuilding") == 0)
			{
				return m_receivedUpgrades.count(AsciiString(r.key)) != 0 ? TRUE : FALSE;
			}
		}
		return FALSE;
	}
	if (m_upgradeMode.compareNoCase("ap_items") == 0)
		return m_receivedUpgrades.count(AsciiString("capture_building")) != 0 ? TRUE : FALSE;
	return isUnitUnlocked(AsciiString("Upgrade_InfantryCaptureBuilding"));
}

Bool ArchipelagoState::scopedUpgradeChoice(Object *obj,const UpgradeTemplate *upgrade) const
{
	Player* player=obj?obj->getControllingPlayer():NULL;
	if(!upgrade||!freeUpgradeContext(player)||obj->isEffectivelyDead()||obj->isDisabled()
		||obj->testStatus(OBJECT_STATUS_UNDER_CONSTRUCTION)||obj->testScriptStatusBit(OBJECT_STATUS_SCRIPT_DISABLED)
		||obj->testScriptStatusBit(OBJECT_STATUS_SCRIPT_UNPOWERED)||(TheAPCombatBehavior&&TheAPCombatBehavior->isCampUnit(obj)))return FALSE;
	const Bool coal = isCoalitionPlayer(player);
	for(const auto& r:APRosterCatalog::Upgrades)if(std::string(r.native)==upgrade->getUpgradeName().str()&&r.addonFamily&&ownsScopedUpgrade(player,&r)
		&&(coal ? obj->affectedByUpgrade(upgrade) : APRosterCatalog::target(r,obj->getTemplate()->getName().str()))){
		const Int remembered=obj->getAPFreeAddonOwner()==player->getPlayerIndex()?obj->getAPFreeAddonChoice():0;
		if(!APFreeAddonPolicy::mayChoose(installedAPAddon(obj,r.addonFamily),remembered,r.addonCode)||!obj->affectedByUpgrade(upgrade)||!obj->canProduceUpgrade(upgrade))return FALSE;
		auto* production=obj->getProductionUpdateInterface();if(!production||production->firstProduction())return FALSE;
		const auto* commands=TheControlBar->findCommandSet(obj->getCommandSetString());if(!commands)return FALSE;
		for(Int i=0;i<MAX_COMMANDS_PER_SET;++i){const auto* button=commands->getCommandButton(i);
			if(!button||button->getCommandType()!=GUI_COMMAND_OBJECT_UPGRADE||button->getUpgradeTemplate()!=upgrade)continue;
			for(size_t s=0;s<button->getScienceVec().size();++s)if(!player->hasScience(button->getScienceVec()[s]))return FALSE;
			return TRUE;
		}
	}
	return FALSE;
}

void ArchipelagoState::reconcileScopedUpgrades()
{
	Player* player=ThePlayerList?ThePlayerList->getLocalPlayer():NULL;if(!freeUpgradeContext(player))return;
	const Bool coal = isCoalitionPlayer(player);
	for(const auto& r:APRosterCatalog::Upgrades){
		if(!ownsScopedUpgrade(player,&r))continue;
		const auto* upgrade=TheUpgradeCenter->findUpgrade(AsciiString(r.native));
		if(!upgrade||(upgrade->getUpgradeType()==UPGRADE_TYPE_OBJECT)!=r.objectUpgrade)continue;
		if(!r.objectUpgrade){if(!player->hasUpgradeComplete(upgrade))player->addUpgrade(upgrade,UPGRADE_STATUS_COMPLETE);continue;}
		for(Object* obj=TheGameLogic->getFirstObject();obj;){Object* next=obj->getNextObject();
			const Bool objTargeted = obj->getControllingPlayer()==player&&!obj->isEffectivelyDead()&&!obj->testStatus(OBJECT_STATUS_UNDER_CONSTRUCTION)
				&&!(TheAPCombatBehavior&&TheAPCombatBehavior->isCampUnit(obj))
				&&(coal ? obj->affectedByUpgrade(upgrade) : APRosterCatalog::target(r,obj->getTemplate()->getName().str()));
			if(objTargeted){
				if(r.addonFamily){
					if(obj->getAPFreeAddonOwner()!=player->getPlayerIndex())obj->setAPFreeAddonChoice(player->getPlayerIndex(),0);
					const Int installed=installedAPAddon(obj,r.addonFamily);
					if(installed){if(installed!=3)obj->setAPFreeAddonChoice(player->getPlayerIndex(),installed);}
					else{int count=0,sole=0;std::set<int> codes;
						for(const auto& c:APRosterCatalog::Upgrades)if(c.addonFamily==r.addonFamily&&ownsScopedUpgrade(player,&c)&&codes.insert(c.addonCode).second){
							const auto* u=TheUpgradeCenter->findUpgrade(AsciiString(c.native));if(scopedUpgradeChoice(obj,u)){++count;sole=c.addonCode;}}
						if(APFreeAddonPolicy::automaticChoice(0,obj->getAPFreeAddonChoice(),count,sole)==r.addonCode)applyFreeUpgradeChoice(obj,upgrade);
					}
				}else if(!obj->hasUpgrade(upgrade)&&obj->affectedByUpgrade(upgrade)){
					const auto* mines=TheUpgradeCenter->findUpgrade(AsciiString("Upgrade_ChinaMines"));
					if(std::string(r.native)!="Upgrade_ChinaEMPMines"||(mines&&obj->hasUpgrade(mines)))obj->giveUpgrade(upgrade);
				}
			}obj=next;
		}
	}
	// Also deliver Radar-group free upgrades (Upgrade_ChinaRadar on China CC, Upgrade_GLARadarVanScan on GLA) in free-v4!
	for (const auto& entry : APFreeUpgradeRegistry::Entries) {
		if (!entry.requiredGroup[0]) continue;
		if (!m_unlockedGroupIds.count(AsciiString(entry.requiredGroup))) continue;
		const auto* route = coal ? NULL : APFreeUpgradeRegistry::route(entry.key, player->getPlayerTemplate()->getName().str());
		if (!coal && (!route || !m_slotData.isSelectedStarterGeneral(route->general) || !getRewardGenerals().count(route->general))) continue;
		if (coal && !ownsFreeUpgrade(player, entry.key)) continue;
		const UpgradeTemplate* upgrade = TheUpgradeCenter->findUpgrade(AsciiString(entry.upgrade));
		if (!upgrade || (upgrade->getUpgradeType() == UPGRADE_TYPE_OBJECT) != entry.objectUpgrade) continue;
		if (!entry.objectUpgrade) {
			if (!player->hasUpgradeComplete(upgrade)) player->addUpgrade(upgrade, UPGRADE_STATUS_COMPLETE);
			continue;
		}
		for (Object* obj = TheGameLogic->getFirstObject(); obj; ) {
			Object* next = obj->getNextObject();
			const Bool objTargeted = obj->getControllingPlayer() == player && !obj->isEffectivelyDead()
				&& !obj->testStatus(OBJECT_STATUS_UNDER_CONSTRUCTION)
				&& !(TheAPCombatBehavior && TheAPCombatBehavior->isCampUnit(obj))
				&& (coal ? obj->affectedByUpgrade(upgrade) : APFreeUpgradeRegistry::objectTarget(entry.key, route->general, obj->getTemplate()->getName().str()));
			if (objTargeted && !obj->hasUpgrade(upgrade) && obj->affectedByUpgrade(upgrade))
				obj->giveUpgrade(upgrade);
			obj = next;
		}
	}
}

void ArchipelagoState::reconcilePromotions( void )
{
	Player* player = ThePlayerList ? ThePlayerList->getLocalPlayer() : NULL;
	if (!usesShuffledPromotionsForPlayer(player) || m_persistenceBlocked || m_persistenceDirty
		|| !m_slotData.hasShuffledPromotions() || m_slotDataLoadFailed || !TheScienceStore
		|| TheGameLogic->isLoadingMap() || TheGameLogic->isLoadingSave()
		|| m_slotData.getSeedId() != m_progressSeedId || m_slotData.getSlotName() != m_progressSlotName) return;
	for (const auto& key : m_receivedPromotions)
	{
		const auto* entry = APPromotionRegistry::find(key.str());
		if (!APPromotionPolicy::accepts(m_promotionMode.str(), entry) || !getRewardGenerals().count(entry->general) || !m_slotData.isSelectedStarterGeneral(entry->general)
			|| player->getPlayerTemplate()->getName() != entry->playerTemplate) continue;
		const ScienceType science = TheScienceStore->getScienceFromInternalName(AsciiString(entry->science));
		if (!TheScienceStore->isValidScience(science) || !TheScienceStore->isScienceGrantable(science)
			|| player->isScienceHidden(science) || player->isScienceDisabled(science)) continue;
		if (entry->previousKey[0])
		{
			const auto* previous = APPromotionRegistry::find(entry->previousKey);
			if (!previous || !player->hasScience(TheScienceStore->getScienceFromInternalName(AsciiString(previous->science))))
				continue; // A mission-restricted earlier level must not be bypassed.
		}
		// Reconcile after map/save loading too; a consumed receipt alone is insufficient.
		if (!player->hasScience(science)) player->grantScience(science);
	}
}

Bool ArchipelagoState::isBuildingUnlocked( const AsciiString &templateName ) const
{
	const AsciiString resolved = resolveLegacyTemplateName(templateName);
	if (isAlwaysUnlocked(resolved))
		return TRUE;
	if (m_unlockedBuildings.find(resolved) != m_unlockedBuildings.end())
		return TRUE;
	return m_unlockedBuildings.find(templateName) != m_unlockedBuildings.end();
}

Bool ArchipelagoState::isGroupSatisfied( const UnlockGroup *group ) const
{
	if (group == NULL)
		return FALSE;

	for (std::vector<AsciiString>::const_iterator groupTemplateIt = group->templates.begin(); groupTemplateIt != group->templates.end(); ++groupTemplateIt)
	{
		if (isAlwaysUnlocked(*groupTemplateIt))
			continue;

		if (TheUnlockRegistry != NULL && TheUnlockRegistry->isBuildingTemplate(*groupTemplateIt))
		{
			if (!isBuildingUnlocked(*groupTemplateIt))
				return FALSE;
		}
		else if (!isUnitUnlocked(*groupTemplateIt))
		{
			return FALSE;
		}
	}

	return TRUE;
}

Bool ArchipelagoState::isGroupUnlocked( const AsciiString &groupId ) const
{
	if (m_unlockedGroupIds.find(groupId) != m_unlockedGroupIds.end())
		return TRUE;
	if (TheUnlockRegistry == NULL)
		return FALSE;
	return isGroupSatisfied(TheUnlockRegistry->findGroupByName(groupId));
}

Bool ArchipelagoState::isGeneralUnlocked( Int generalIndex ) const
{
	return m_unlockedGenerals.find(generalIndex) != m_unlockedGenerals.end();
}

Int ArchipelagoState::getUnlockedGroupCount( void ) const
{
	if (TheUnlockRegistry == NULL)
		return static_cast<Int>(m_unlockedGroupIds.size());

	Int count = 0;
	for (Int i = 0; i < TheUnlockRegistry->getGroupCount(); ++i)
	{
		const UnlockGroup *group = TheUnlockRegistry->getGroupAt(i);
		if (group != NULL && isGroupUnlocked(group->groupName))
			++count;
	}
	return count;
}

Int ArchipelagoState::getUnlockedItemPoolGroupCount( void ) const
{
	if (TheUnlockRegistry == NULL)
		return 0;

	Int count = 0;
	for (Int i = 0; i < TheUnlockRegistry->getItemPoolGroupCount(); ++i)
	{
		const UnlockGroup *group = TheUnlockRegistry->getItemPoolGroupAt(i);
		if (group != NULL && isGroupUnlocked(group->groupName))
			++count;
	}
	return count;
}

Int ArchipelagoState::getTotalItemPoolGroupCount( void ) const
{
	return TheUnlockRegistry ? TheUnlockRegistry->getItemPoolGroupCount() : 0;
}

Int ArchipelagoState::getLastAppliedReceivedItemSequence( void ) const
{
	return m_lastAppliedReceivedItemSequence;
}

Int ArchipelagoState::getStartingCashBonus( void ) const
{
	return m_startingCashBonus;
}

Bool ArchipelagoState::supplyEconomyReady(Player* player) const
{
    if(!m_supplyPolicy.enabled()||m_persistenceDirty||m_persistenceBlocked||m_slotDataLoadFailed
        ||!m_slotData.isLoaded()||m_slotData.getSupplyPolicy().id!=m_supplyPolicy.id
        ||m_slotData.getSeedId()!=m_progressSeedId||m_slotData.getSlotName()!=m_progressSlotName
        ||!ThePlayerList||!player||player!=ThePlayerList->getLocalPlayer()||!player->getPlayerTemplate()
        ||!TheGameLogic||TheGameLogic->getGameMode()!=GAME_SINGLE_PLAYER||TheGameLogic->isLoadingMap()||TheGameLogic->isLoadingSave()
        ||!TheCampaignManager||!TheCampaignManager->getCurrentCampaign()||!TheCampaignManager->getCurrentMission()
        ||!TheCampaignManager->getCurrentCampaign()->isChallengeCampaign())return FALSE;
    const auto leaf=APMapNames::leafFromPath(TheCampaignManager->getCurrentMap().str());
    const auto* map=m_slotData.findMapByLeafName(AsciiString(leaf.c_str()));
    if(!map||!APMapNames::matches(map->mapKey.str(),leaf.c_str()))return FALSE;
    if(isCoalitionPlayer(player)){
        if(!APMapNames::matches("boss",leaf.c_str())||!canEnterBossAsCoalition()||!coalitionHasSelectedRewardGeneral(player))return FALSE;
    }else{
        Int currentGeneral=-1;for(Int g:getRewardGenerals())if(m_slotData.isSelectedStarterGeneral(g)
            &&player->getPlayerTemplate()->getName()==APIndividualUnits::side(g))currentGeneral=g;
        if(currentGeneral<0||!canEnterChallengeMapAsGeneral(AsciiString(leaf.c_str()),currentGeneral))return FALSE;
    }
    if(player->m_apSupplyPolicy.isEmpty()){
        player->m_apSupplySeed=m_progressSeedId;player->m_apSupplySlot=m_progressSlotName;
        player->m_apSupplyPolicy=m_supplyPolicy.id.c_str();player->m_apSupplyMap=map->mapKey;
        player->m_apSupplyCarry=0;player->m_apSupplyReserveApplied.clear();
    }
    for(int id:player->m_apSupplyReserveApplied)if(!m_receivedSupplyReserve.count(id))return FALSE;
    return player->m_apSupplySeed==m_progressSeedId&&player->m_apSupplySlot==m_progressSlotName
        &&player->m_apSupplyPolicy==m_supplyPolicy.id.c_str()&&player->m_apSupplyMap==map->mapKey;
}

UnsignedInt ArchipelagoState::supplyIncomeBonus(Player* player,UnsignedInt baseCargo)
{
    return supplyEconomyReady(player)?APSupplyEconomy::bonus(m_supplyPolicy,baseCargo,m_receivedSupplyYield.size(),player->m_apSupplyCarry):0;
}

void ArchipelagoState::reconcileSupplyReserve()
{
    Player* player=ThePlayerList?ThePlayerList->getLocalPlayer():NULL;
    if(!supplyEconomyReady(player)||TheGameLogic->getFrame()<30||m_receivedSupplyReserve.empty())return;
    std::set<int> entitled;Int delta=0;
    if(!APSupplyEconomy::reservePlan(m_supplyPolicy,m_receivedSupplyReserve,player->m_apSupplyReserveApplied,entitled,delta)
        ||!delta||TheGameLogic->getFrame()%30!=0)return;
    // Coordinates and names are exact audited retail donor home piles, never nearest-dock guesses.
    struct Home {const char* key;Real x,y;const char* name;};
    static const Home homes[]={
        {"air_force",108.2662735f,303.6060181f,""},{"boss",176.0154114f,550.6841431f,"SUPPLY - initial"},
        {"laser",559.3364868f,509.1679993f,""},{"nuke",121.6632996f,124.2262573f,""},
        {"stealth",2694.850342f,425.2033081f,""},{"superweapon",656.6348267f,406.2122192f,"Supply 1"},
        {"tank",237.9216003f,253.0487366f,"Supply Dock_Player"},{"toxin",127.2171097f,143.7654724f,"initial dock"}};
    const Home* home=NULL;for(const auto& h:homes)if(player->m_apSupplyMap==h.key)home=&h;
    if(!home)return;
    Object* chosen=NULL;SupplyWarehouseDockUpdate* dock=NULL;
    Player* neutral=ThePlayerList?ThePlayerList->getNeutralPlayer():NULL;
    static const NameKeyType key=TheNameKeyGenerator->nameToKey("SupplyWarehouseDockUpdate");
    for(Object* obj=TheGameLogic->getFirstObject();obj;obj=obj->getNextObject()){
        Player* ctrl=obj->getControllingPlayer();
        const Bool isNonCombatantDockOwner=ctrl&&(ctrl==neutral||ctrl->getSide().isEmpty()||ctrl->getSide().compareNoCase("Civilian")==0);
        if(obj->isEffectivelyDead()||obj->getTemplate()->getName()!="SupplyDock"
            ||!isNonCombatantDockOwner)continue;
        const Coord3D* pos=obj->getPosition();const Real dx=pos->x-home->x,dy=pos->y-home->y;
        if(dx*dx+dy*dy>1.0f||(home->name[0]&&obj->getName()!=home->name))continue;
        auto* candidate=(SupplyWarehouseDockUpdate*)obj->findUpdateModule(key);if(!candidate)continue;
        if(chosen)return;chosen=obj;dock=candidate;
    }
    if(!dock)return;
    // Boss has a delay-zero Normal script setting initial stock; wait for that write.
    if(player->m_apSupplyMap=="boss"&&!dock->hasScriptedCashValue())return;
    if(!dock->addAPReserveBoxes(delta))return;
    player->m_apSupplyReserveApplied.swap(entitled); // No allocation after publishing native stock.
}

Real ArchipelagoState::getProductionMultiplier( void ) const
{
	if(m_workPolicy.enabled())
		return workRewardsReady(ThePlayerList?ThePlayerList->getLocalPlayer():NULL)
			? APWorkRewards::multiplier(m_workPolicy.production,m_receivedProductionSequences.size()):1.0f;
	return m_productionMultiplier > 0.0f ? m_productionMultiplier : 1.0f;
}

Bool ArchipelagoState::workRewardsReady( const Player *player ) const
{
	if(!m_workPolicy.enabled() || m_persistenceDirty || m_persistenceBlocked || m_slotDataLoadFailed
		|| !m_slotData.isLoaded() || m_slotData.getWorkPolicy().id!=m_workPolicy.id
		|| m_slotData.getSeedId()!=m_progressSeedId || m_slotData.getSlotName()!=m_progressSlotName
		|| !ThePlayerList || !player || player!=ThePlayerList->getLocalPlayer() || !player->getPlayerTemplate()
		|| !TheGameLogic || TheGameLogic->getGameMode()!=GAME_SINGLE_PLAYER)return FALSE;
	if (coalitionHasSelectedRewardGeneral(player)) return TRUE;
	for(Int general:getRewardGenerals())
		if(m_slotData.isSelectedStarterGeneral(general)
			&& player->getPlayerTemplate()->getName()==APIndividualUnits::side(general))return TRUE;
	return FALSE;
}

Real ArchipelagoState::getBuildingRepairMultiplier( const Object *builder, const Object *structure ) const
{
	if(!builder || !structure || !workRewardsReady(builder->getControllingPlayer())
		|| builder->getArchipelagoCheckId().isNotEmpty() || structure->getArchipelagoCheckId().isNotEmpty()
		|| structure->getControllingPlayer()!=builder->getControllingPlayer()
		|| !structure->isKindOf(KINDOF_STRUCTURE) || structure->isKindOf(KINDOF_BRIDGE)
		|| structure->isKindOf(KINDOF_LANDMARK_BRIDGE) || structure->isKindOf(KINDOF_BRIDGE_TOWER)
		|| structure->isKindOf(KINDOF_REBUILD_HOLE))return 1.0f;
	return APWorkRewards::multiplier(m_workPolicy.repairs,m_receivedRepairSequences.size());
}

Bool ArchipelagoState::isZoomLimitDisabled( void ) const
{
	return m_disableZoomLimit;
}

Bool ArchipelagoState::trapsReady( const Player *player ) const
{
	if(!m_trapPolicy.enabled() || m_persistenceDirty || m_persistenceBlocked || m_slotDataLoadFailed
		|| !m_slotData.isLoaded() || m_slotData.getTrapPolicy().id!=m_trapPolicy.id
		|| m_slotData.getSeedId()!=m_progressSeedId || m_slotData.getSlotName()!=m_progressSlotName
		|| !ThePlayerList || !player || player!=ThePlayerList->getLocalPlayer() || !player->getPlayerTemplate()
		|| !TheGameLogic || TheGameLogic->getGameMode()!=GAME_SINGLE_PLAYER
		|| TheGameLogic->isLoadingMap() || TheGameLogic->isLoadingSave())return FALSE;
	if (coalitionHasSelectedRewardGeneral(player)) return TRUE;
	for(Int general:getRewardGenerals())
		if(m_slotData.isSelectedStarterGeneral(general)&&player->getPlayerTemplate()->getName()==APIndividualUnits::side(general))return TRUE;
	return FALSE;
}

Bool ArchipelagoState::isRadarInterferenceActive( const Player *player ) const
{
	return trapsReady(player)&&APSequentialTraps::active(m_traps)==1;
}

#if defined(ARCHIPELAGO_ENABLE_TEST_FIXTURE)
Bool ArchipelagoState::isProductionDelayTrapActive( const Player *player ) const
{
	return trapsReady(player)&&APSequentialTraps::active(m_traps)==0;
}
#endif

Bool ArchipelagoState::shouldAdvanceProduction( const Player *player ) const
{
	return !trapsReady(player)||APSequentialTraps::active(m_traps)!=0
		|| APSequentialTraps::workFrame(TheGameLogic->getFrame(),m_trapPolicy.slowdown);
}

void ArchipelagoState::updateSequentialTraps()
{
	const UnsignedInt frame=TheGameLogic?TheGameLogic->getFrame():0;
	const Player* local=ThePlayerList?ThePlayerList->getLocalPlayer():NULL;
	if(!trapsReady(local)||TheGameLogic->isGamePaused()||frame-m_trapLastFrame!=1){
		m_trapLastFrame=frame;m_trapPendingFrames=0;return;
	}
	m_trapLastFrame=frame;
	if(++m_trapPendingFrames<LOGICFRAMES_PER_SECOND)return;
	m_trapPendingFrames=0;
	const Int prevActive = APSequentialTraps::active(m_traps);
	// Commit time and phase before effects become visible to consumers. Failed
	// writes freeze progress/effects until the ordinary writer retry succeeds.
	if(APSequentialTraps::advance(m_trapPolicy,m_traps,LOGICFRAMES_PER_SECOND))
	{
		saveToFile();
		const Int nextActive = APSequentialTraps::active(m_traps);
		if (nextActive != prevActive && nextActive >= 0)
			notifyTrapActivated(nextActive, m_trapPolicy.duration, m_trapPolicy.slowdown);
	}
}

Bool ArchipelagoState::supportRewardsReady( const Player *player ) const
{
	if(!m_supportPolicy.enabled() || m_persistenceDirty || m_persistenceBlocked || m_slotDataLoadFailed
		|| !m_slotData.isLoaded() || m_slotData.getSupportPolicy().id!=m_supportPolicy.id
		|| m_slotData.getSeedId()!=m_progressSeedId || m_slotData.getSlotName()!=m_progressSlotName
		|| !ThePlayerList || !player || player!=ThePlayerList->getLocalPlayer() || !player->getPlayerTemplate()
		|| !TheGameLogic || TheGameLogic->getGameMode()!=GAME_SINGLE_PLAYER)return FALSE;
	if (coalitionHasSelectedRewardGeneral(player)) return TRUE;
	for(Int general:getRewardGenerals())
		if(m_slotData.isSelectedStarterGeneral(general)&&player->getPlayerTemplate()->getName()==APIndividualUnits::side(general))return TRUE;
	return FALSE;
}

Int ArchipelagoState::getUnitDiscountPercent( const Player *player, const ThingTemplate *unit ) const
{
	if(!unit || !supportRewardsReady(player) || unit->isKindOf(KINDOF_STRUCTURE) || unit->isKindOf(KINDOF_DOZER)
		|| unit->isKindOf(KINDOF_HARVESTER) || unit->isKindOf(KINDOF_MONEY_HACKER))return 0;
	const Int category=unit->isKindOf(KINDOF_AIRCRAFT)?2:unit->isKindOf(KINDOF_INFANTRY)?0:unit->isKindOf(KINDOF_VEHICLE)?1:-1;
	return category<0?0:APWorkRewards::bonus(m_supportPolicy.families[category],m_receivedUnitSupport[category].size());
}

UnsignedInt ArchipelagoState::getCapturePreparationFrames( const Object *unit, Int specialPowerType, UnsignedInt nativeFrames ) const
{
	if(!unit || specialPowerType!=SPECIAL_INFANTRY_CAPTURE_BUILDING || !unit->isKindOf(KINDOF_INFANTRY)
		|| unit->getArchipelagoCheckId().isNotEmpty() || !supportRewardsReady(unit->getControllingPlayer()))return nativeFrames;
	return APUnitSupport::captureFrames(nativeFrames,APWorkRewards::bonus(m_supportPolicy.families[3],m_receivedUnitSupport[3].size()));
}

Bool ArchipelagoState::expandedRewardsReady( const Player *player ) const
{
	if (!m_expandedRewardsPolicy.enabled() || m_persistenceDirty || m_persistenceBlocked || m_slotDataLoadFailed
		|| !m_slotData.isLoaded() || m_slotData.getExpandedRewardsPolicy().id != m_expandedRewardsPolicy.id
		|| m_slotData.getSeedId() != m_progressSeedId || m_slotData.getSlotName() != m_progressSlotName
		|| !ThePlayerList || !player || player != ThePlayerList->getLocalPlayer() || !player->getPlayerTemplate()
		|| !TheGameLogic || TheGameLogic->getGameMode() != GAME_SINGLE_PLAYER)
		return FALSE;
	if (coalitionHasSelectedRewardGeneral(player)) return TRUE;
	for (Int general : getRewardGenerals())
		if (m_slotData.isSelectedStarterGeneral(general)
			&& player->getPlayerTemplate()->getName() == APIndividualUnits::side(general))
			return TRUE;
	return FALSE;
}

Bool ArchipelagoState::fillerRewardsReady( const Player *player ) const
{
	if (!m_fillerPolicy.enabled() || m_persistenceDirty || m_persistenceBlocked || m_slotDataLoadFailed
		|| !m_slotData.isLoaded() || m_slotData.getFillerPolicy().id != m_fillerPolicy.id
		|| m_slotData.getSeedId() != m_progressSeedId || m_slotData.getSlotName() != m_progressSlotName
		|| !ThePlayerList || !player || player != ThePlayerList->getLocalPlayer() || !player->getPlayerTemplate()
		|| !TheGameLogic || TheGameLogic->getGameMode() != GAME_SINGLE_PLAYER)
		return FALSE;
	if (coalitionHasSelectedRewardGeneral(player)) return TRUE;
	for (Int general : getRewardGenerals())
		if (m_slotData.isSelectedStarterGeneral(general)
			&& player->getPlayerTemplate()->getName() == APIndividualUnits::side(general))
			return TRUE;
	return FALSE;
}

Int ArchipelagoState::getExtraStartingBuilderCount( const Player *player ) const
{
	if (!expandedRewardsReady(player))
		return 0;
	return APExpandedRewards::value(m_expandedRewardsPolicy.families[0], m_receivedExpandedSequences[0].size());
}

Int ArchipelagoState::getSecondaryIncomeBoostPercent( const Player *player ) const
{
	if (!expandedRewardsReady(player))
		return 0;
	return APExpandedRewards::value(m_expandedRewardsPolicy.families[1], m_receivedExpandedSequences[1].size());
}

UnsignedInt ArchipelagoState::applySecondaryIncomeBonus( Player *player, UnsignedInt baseAmount )
{
	if (!player || baseAmount == 0u)
		return baseAmount;
	const Int pct = getSecondaryIncomeBoostPercent(player);
	if (pct <= 0)
		return baseAmount;
	if (player->m_apSecondaryIncomeCarry >= 100u)
		player->m_apSecondaryIncomeCarry = 0u;
	const unsigned long long n = (unsigned long long)baseAmount * (unsigned long long)pct + (unsigned long long)player->m_apSecondaryIncomeCarry;
	const UnsignedInt bonus = (UnsignedInt)(n / 100ULL);
	player->m_apSecondaryIncomeCarry = (UnsignedInt)(n % 100ULL);
	return baseAmount + bonus;
}

Int ArchipelagoState::getCooldownReductionPercent( const Player *player ) const
{
	if (!expandedRewardsReady(player))
		return 0;
	return APExpandedRewards::value(m_expandedRewardsPolicy.families[2], m_receivedExpandedSequences[2].size());
}

UnsignedInt ArchipelagoState::getScaledSpecialPowerReloadFrames( const Player *player, UnsignedInt nativeFrames ) const
{
	if (nativeFrames == 0u)
		return 0u;
	const Int pct = getCooldownReductionPercent(player);
	if (pct <= 0)
		return nativeFrames;
	const unsigned long long scaled = ((unsigned long long)nativeFrames * (unsigned long long)(100 - pct) + 99ULL) / 100ULL;
	return scaled < 1ULL ? 1u : (UnsignedInt)scaled;
}

Int ArchipelagoState::getMedalsRequiredForBoss( void ) const
{
	return m_slotData.isLoaded() ? m_slotData.getMedalsRequiredForBoss() : 7;
}

void ArchipelagoState::rebuildCapturedBuildingStateJson( void )
{
	std::ostringstream arr;
	arr << '[';
	Bool first = TRUE;
	for (std::set<AsciiString>::const_iterator it = m_capturedBuildingState.begin(); it != m_capturedBuildingState.end(); ++it)
	{
		if (!first)
			arr << ", ";
		arr << '"';
		escapeJsonString(arr, it->str());
		arr << '"';
		first = FALSE;
	}
	arr << ']';
	m_capturedBuildingStateJson = arr.str();
}

void ArchipelagoState::parseCapturedBuildingStateJson( const std::string &rawJson )
{
	m_capturedBuildingState.clear();
	if (rawJson.empty())
	{
		m_capturedBuildingStateJson = "[]";
		return;
	}
	ArchipelagoJson::JsonValue arr;
	std::string err;
	if (!ArchipelagoJson::JsonParser(rawJson).parse(arr, err) || arr.type != ArchipelagoJson::JsonValue::JSON_ARRAY)
	{
		m_capturedBuildingStateJson = "[]";
		return;
	}
	for (size_t i = 0; i < arr.arrayValue.size(); ++i)
	{
		if (arr.arrayValue[i].type == ArchipelagoJson::JsonValue::JSON_STRING && !arr.arrayValue[i].stringValue.empty())
			m_capturedBuildingState.insert(AsciiString(arr.arrayValue[i].stringValue.c_str()));
	}
	rebuildCapturedBuildingStateJson();
}

void ArchipelagoState::recordInitialTechBuildingsForCurrentMap( void )
{
	m_initialTechBuildings.clear();
	if (!hasVerifiedSlotData() || !m_slotData.isTechBuildingChecksEnabled() || !TheGameLogic || !TheCampaignManager)
		return;
	const std::string leaf = APMapNames::leafFromPath(TheGlobalData && TheGlobalData->m_mapName.isNotEmpty()
		? TheGlobalData->m_mapName.str() : TheCampaignManager->getCurrentMap().str());
	// Pure Finale Mode: Boss neutral Tech Buildings are vanilla tactical assets only (0 AP checks).
	if (APMapNames::matches("boss", leaf.c_str()))
		return;
	const ArchipelagoSlotMap* slotMap = m_slotData.findMapByLeafName(AsciiString(leaf.c_str()));
	if (!slotMap || slotMap->capturedBuildings.empty())
		return;

	std::set<size_t> usedBuildingIndices;
	for (Object* obj = TheGameLogic->getFirstObject(); obj; obj = obj->getNextObject())
	{
		if (!obj || obj->isEffectivelyDead() || !obj->getTemplate() || !obj->getPosition())
			continue;
		const AsciiString& tmplName = obj->getTemplate()->getName();
		const Coord3D* pos = obj->getPosition();
		Int bestIdx = -1;
		Real bestDistSq = 32.0f * 32.0f + 0.001f;
		for (size_t bi = 0; bi < slotMap->capturedBuildings.size(); ++bi)
		{
			if (usedBuildingIndices.count(bi) != 0)
				continue;
			const ArchipelagoSlotCapturedBuilding& cb = slotMap->capturedBuildings[bi];
			if (cb.templateName.isNotEmpty() && cb.templateName.compareNoCase(tmplName) != 0)
				continue;
			if (!cb.hasPosition)
				continue;
			const Real dx = pos->x - cb.position.x;
			const Real dy = pos->y - cb.position.y;
			const Real distSq = dx * dx + dy * dy;
			if (distSq <= 32.0f * 32.0f && distSq < bestDistSq)
			{
				bestDistSq = distSq;
				bestIdx = static_cast<Int>(bi);
			}
		}
		if (bestIdx >= 0)
		{
			usedBuildingIndices.insert(static_cast<size_t>(bestIdx));
			const ArchipelagoSlotCapturedBuilding& cb = slotMap->capturedBuildings[static_cast<size_t>(bestIdx)];
			InitialTechBuildingEntry entry;
			entry.objectId = obj->getID();
			entry.templateName = tmplName;
			entry.position = *pos;
			entry.runtimeKey = cb.runtimeKey;
			entry.label = cb.label;
			m_initialTechBuildings.push_back(entry);
		}
	}
	DEBUG_LOG(("[Archipelago] Snapshot %d initial tech buildings on %s (slotMap=%d)",
		(Int)m_initialTechBuildings.size(), leaf.c_str(), (Int)slotMap->capturedBuildings.size()));
}

void ArchipelagoState::onTechBuildingCaptured( const Object *obj, Player *oldOwner, Player *newOwner )
{
	if (!obj || !TheGameLogic || TheGameLogic->isLoadingMap() || TheGameLogic->isLoadingSave()
		|| oldOwner == newOwner || !ThePlayerList || newOwner != ThePlayerList->getLocalPlayer()
		|| !hasVerifiedSlotData() || !m_slotData.isTechBuildingChecksEnabled()
		|| !TheCampaignManager || !TheCampaignManager->getCurrentCampaign()
		|| !TheCampaignManager->getCurrentCampaign()->isChallengeCampaign())
		return;

	const std::string leaf = APMapNames::leafFromPath(TheGlobalData && TheGlobalData->m_mapName.isNotEmpty()
		? TheGlobalData->m_mapName.str() : TheCampaignManager->getCurrentMap().str());
	const ArchipelagoSlotMap* loadedMap = m_slotData.findMapByLeafName(AsciiString(leaf.c_str()));
	if (!loadedMap || loadedMap->capturedBuildings.empty() || !obj->getTemplate() || !obj->getPosition())
		return;

	const AsciiString& tmplName = obj->getTemplate()->getName();
	const Coord3D* pos = obj->getPosition();
	AsciiString matchedRuntimeKey;
	AsciiString matchedLabel;

	for (size_t i = 0; i < m_initialTechBuildings.size(); ++i)
	{
		const InitialTechBuildingEntry& entry = m_initialTechBuildings[i];
		if (entry.objectId == obj->getID() && entry.templateName.compareNoCase(tmplName) == 0)
		{
			const Real dx = pos->x - entry.position.x;
			const Real dy = pos->y - entry.position.y;
			if (dx * dx + dy * dy <= 32.0f * 32.0f)
			{
				matchedRuntimeKey = entry.runtimeKey;
				matchedLabel = entry.label;
				break;
			}
		}
	}

	if (matchedRuntimeKey.isEmpty())
	{
		Real bestDistSq = 32.0f * 32.0f + 0.001f;
		for (size_t bi = 0; bi < loadedMap->capturedBuildings.size(); ++bi)
		{
			const ArchipelagoSlotCapturedBuilding& cb = loadedMap->capturedBuildings[bi];
			if (cb.templateName.isNotEmpty() && cb.templateName.compareNoCase(tmplName) != 0)
				continue;
			if (!cb.hasPosition)
				continue;
			const Real dx = pos->x - cb.position.x;
			const Real dy = pos->y - cb.position.y;
			const Real distSq = dx * dx + dy * dy;
			if (distSq <= 32.0f * 32.0f && distSq < bestDistSq)
			{
				bestDistSq = distSq;
				matchedRuntimeKey = cb.runtimeKey;
				matchedLabel = cb.label;
			}
		}
	}

	if (matchedRuntimeKey.isEmpty())
		return;

	const Bool newlyCaptured = markRuntimeCheckComplete(matchedRuntimeKey, AsciiString("tech-building-capture"));
	const Bool insertedState = m_capturedBuildingState.insert(matchedRuntimeKey).second;
	if (insertedState)
	{
		rebuildCapturedBuildingStateJson();
		saveToFile();
	}
	if (newlyCaptured && TheInGameUI)
	{
		UnicodeString msg;
		msg.format(L"Archipelago: Captured %hs", matchedLabel.isNotEmpty() ? matchedLabel.str() : matchedRuntimeKey.str());
		TheInGameUI->messageNoFormat(msg);
	}
	DEBUG_LOG(("[Archipelago] Tech building captured: key=%s new=%d tmpl=%s",
		matchedRuntimeKey.str(), (Int)newlyCaptured, tmplName.str()));
}

AsciiString ArchipelagoState::getLastUnlockGroupId( void ) const
{
	return m_lastUnlockGroupId;
}

AsciiString ArchipelagoState::getLastUnlockSource( void ) const
{
	return m_lastUnlockSource;
}

Bool ArchipelagoState::isTemplateUnlocked( const ThingTemplate *tmpl ) const
{
	if (tmpl == NULL)
		return TRUE;

	const AsciiString &name = tmpl->getName();
	if (isAlwaysUnlocked(name))
		return TRUE;

	if (tmpl->isKindOf(KINDOF_STRUCTURE))
		return isBuildingUnlocked(name);

	return isUnitUnlocked(name);
}

Bool ArchipelagoState::isAlwaysUnlocked( const AsciiString &templateName ) const
{
	if (TheUnlockRegistry != NULL && TheUnlockRegistry->isAlwaysUnlockedTemplate(templateName))
		return TRUE;

	static const char *usaAlways[] = {
		"AmericaDozer",
		"AmericaVehicleDozer",
		"AmericaChinook",
		"AmericaVehicleChinook",
		"AmericaRanger",
		"AmericaInfantryRanger",
		"AmericaCommandCenter",
		"AmericaSupplyCenter",
		"AmericaPowerPlant",
		"AmericaBarracks",
		NULL
	};
	static const char *chinaAlways[] = {
		"ChinaDozer",
		"ChinaVehicleDozer",
		"ChinaSupplyTruck",
		"ChinaVehicleSupplyTruck",
		"ChinaRedguard",
		"ChinaInfantryRedguard",
		"Infa_ChinaInfantryMiniGunner",
		"ChinaCommandCenter",
		"ChinaSupplyCenter",
		"ChinaPowerPlant",
		"ChinaBarracks",
		NULL
	};
	static const char *glaAlways[] = {
		"GLAWorker",
		"GLAInfantryWorker",
		"GLARebel",
		"GLAInfantryRebel",
		"GLACommandCenter",
		"GLASupplyStash",
		"GLABarracks",
		"Upgrade_GLABombTruckBioBomb",
		"Upgrade_GLABombTruckHighExplosiveBomb",
		NULL
	};

	for (const char **usaAlwaysIt = usaAlways; *usaAlwaysIt; ++usaAlwaysIt)
	{
		if (templateName.compareNoCase(*usaAlwaysIt) == 0)
			return TRUE;
	}
	for (const char **chinaAlwaysIt = chinaAlways; *chinaAlwaysIt; ++chinaAlwaysIt)
	{
		if (templateName.compareNoCase(*chinaAlwaysIt) == 0)
			return TRUE;
	}
	for (const char **glaAlwaysIt = glaAlways; *glaAlwaysIt; ++glaAlwaysIt)
	{
		if (templateName.compareNoCase(*glaAlwaysIt) == 0)
			return TRUE;
	}

	// Robust fallback for general-variant template names:
	// keep core economy/opening units and starter structures always available,
	// without matching upgrades (e.g. Upgrade_GLAWorkerShoes) or Combat/Battle Chinooks (MED-01).
	const Bool isUpgradeTemplate = templateName.startsWithNoCase("Upgrade_");
	if (!isUpgradeTemplate && (endsWithNoCase(templateName, "Dozer") || containsNoCase(templateName, "Dozer")))
	{
		return TRUE;
	}
	if (!isUpgradeTemplate && (endsWithNoCase(templateName, "Worker") || containsNoCase(templateName, "Worker")))
	{
		return TRUE;
	}
	if (!isUpgradeTemplate && endsWithNoCase(templateName, "SupplyTruck"))
	{
		return TRUE;
	}
	// Supply Chinooks (transport) always unlocked; exclude Battle and Combat Chinooks.
	if (!isUpgradeTemplate
		&& (endsWithNoCase(templateName, "Chinook") || containsNoCase(templateName, "Chinook"))
		&& !containsNoCase(templateName, "Battle")
		&& !containsNoCase(templateName, "Combat"))
	{
		return TRUE;
	}
	if (endsWithNoCase(templateName, "Ranger") ||
		endsWithNoCase(templateName, "Redguard") ||
		endsWithNoCase(templateName, "Rebel"))
	{
		return TRUE;
	}
	if (endsWithNoCase(templateName, "CommandCenter") ||
		endsWithNoCase(templateName, "PowerPlant") ||
		endsWithNoCase(templateName, "NuclearReactor") ||
		endsWithNoCase(templateName, "ColdFusionReactor") ||
		endsWithNoCase(templateName, "SupplyCenter") ||
		endsWithNoCase(templateName, "SupplyStash") ||
		endsWithNoCase(templateName, "Barracks"))
	{
		return TRUE;
	}

	return FALSE;
}

void ArchipelagoState::applyGroupMembers( const UnlockGroup *group )
{
	if (group == NULL)
		return;

	for (std::vector<AsciiString>::const_iterator memberTemplateIt = group->templates.begin(); memberTemplateIt != group->templates.end(); ++memberTemplateIt)
	{
		if (isAlwaysUnlocked(*memberTemplateIt))
			continue;

		Bool isBuilding = TheUnlockRegistry != NULL && TheUnlockRegistry->isBuildingTemplate(*memberTemplateIt);
		const AsciiString resolved = resolveLegacyTemplateName(*memberTemplateIt);

		if (group->expandGenerals)
		{
			if (isBuilding)
				expandUnlockAcrossFactionGenerals(resolved, TRUE, m_unlockedBuildings);
			else
				expandUnlockAcrossFactionGenerals(resolved, FALSE, m_unlockedUnits);
		}

		if (isBuilding)
		{
			m_unlockedBuildings.insert(*memberTemplateIt);
			m_unlockedBuildings.insert(resolved);
		}
		else
		{
			m_unlockedUnits.insert(*memberTemplateIt);
			m_unlockedUnits.insert(resolved);
		}
	}
}

void ArchipelagoState::refreshUnlockedTemplateCachesFromGroups( void )
{
	if (TheUnlockRegistry == NULL)
		return;

	for (std::set<AsciiString>::const_iterator unlockedGroupIt = m_unlockedGroupIds.begin(); unlockedGroupIt != m_unlockedGroupIds.end(); ++unlockedGroupIt)
		applyGroupMembers(TheUnlockRegistry->findGroupByName(*unlockedGroupIt));
}

void ArchipelagoState::syncUnlockedGroupsFromCurrentState( void )
{
	if (TheUnlockRegistry == NULL)
		return;

	for (Int groupIndex = 0; groupIndex < TheUnlockRegistry->getGroupCount(); ++groupIndex)
	{
		const UnlockGroup *group = TheUnlockRegistry->getGroupAt(groupIndex);
		if (group != NULL && isGroupSatisfied(group))
			m_unlockedGroupIds.insert(group->groupName);
	}
}

Int ArchipelagoState::countRemainingItemPoolGroups( void ) const
{
	if (TheUnlockRegistry == NULL)
		return 0;

	Int remaining = 0;
	for (Int remainingGroupIndex = 0; remainingGroupIndex < TheUnlockRegistry->getItemPoolGroupCount(); ++remainingGroupIndex)
	{
		const UnlockGroup *group = TheUnlockRegistry->getItemPoolGroupAt(remainingGroupIndex);
		if (group != NULL && !isGroupUnlocked(group->groupName))
			++remaining;
	}
	return remaining;
}

AsciiString ArchipelagoState::findNextAvailableItemPoolGroup( const std::set<AsciiString> &excludedGroupIds ) const
{
	if (TheUnlockRegistry == NULL)
		return AsciiString::TheEmptyString;

	for (Int candidateGroupIndex = 0; candidateGroupIndex < TheUnlockRegistry->getItemPoolGroupCount(); ++candidateGroupIndex)
	{
		const UnlockGroup *group = TheUnlockRegistry->getItemPoolGroupAt(candidateGroupIndex);
		if (group == NULL)
			continue;
		if (excludedGroupIds.find(group->groupName) != excludedGroupIds.end())
			continue;
		if (isGroupUnlocked(group->groupName))
			continue;
		return group->groupName;
	}

	return AsciiString::TheEmptyString;
}

void ArchipelagoState::armMissionStartOptions( Bool loadingSaveGame )
{
	m_reinforcementOpening.arm(loadingSaveGame);
	m_freshMoneyOpeningPending = !loadingSaveGame;
	m_bossEncounterLoaded = FALSE;
	m_coalitionStartDeployed = loadingSaveGame;
	m_coalitionRadarGranted = FALSE;
	if (loadingSaveGame)
	{
		m_appliedMissionStartOptions = TRUE;
		m_pendingMissionStartOptions = FALSE;
		m_missionStartCashTarget = 0u;
		m_missionStartOptionsEarliestFrame = 0;
		m_missionStartOptionsLatestFrame = 0;
		return;
	}

	m_appliedMissionStartOptions = FALSE;
	m_pendingMissionStartOptions = TRUE;
	m_missionStartCashTarget = 0u;
	if (TheGameLogic != NULL)
	{
		m_missionStartOptionsEarliestFrame = TheGameLogic->getFrame();
		m_missionStartOptionsLatestFrame = m_missionStartOptionsEarliestFrame + (UnsignedInt)(LOGICFRAMES_PER_SECOND * 90);
	}
	else
	{
		m_missionStartOptionsEarliestFrame = 0u;
		m_missionStartOptionsLatestFrame = (UnsignedInt)(LOGICFRAMES_PER_SECOND * 90);
	}
}

UnsignedInt ArchipelagoState::adjustMissionStartMoneyForPlayer( Player *player, UnsignedInt requestedMoney, Bool setAction )
{
	if(m_moneyPolicy.enabled())
	{
		const Bool context=player && ThePlayerList && player==ThePlayerList->getLocalPlayer()
			&& TheGameLogic && TheGameLogic->getGameMode()==GAME_SINGLE_PLAYER && !TheGameLogic->isLoadingSave()
			&& m_slotData.isLoaded() && !m_slotDataLoadFailed && !m_persistenceBlocked
			&& m_slotData.getSeedId()==m_progressSeedId && m_slotData.getSlotName()==m_progressSlotName
			&& m_slotData.getMoneyPolicy().id==m_moneyPolicy.id
			&& TheCampaignManager && TheCampaignManager->getCurrentCampaign()
			&& TheCampaignManager->getCurrentMission()
			&& TheCampaignManager->getCurrentCampaign()->isChallengeCampaign();
		if(context && TheScriptEngine)
		{
			const std::string leaf=APMapNames::leafFromPath(TheCampaignManager->getCurrentMap().str());
			APMoneyOpening::apply(player->getAPRewardWallet(),m_freshMoneyOpeningPending,
				m_progressSeedId.str(),m_progressSlotName.str(),m_moneyPolicy.id,true,
				leaf,setAction,TheScriptEngine->getCurrentScriptName().str(),requestedMoney,m_moneyPolicy.initialCash);
		}
		return requestedMoney; // Only the reviewed fresh opening may be replaced.
	}
	if (player == NULL || m_startingCashBonus <= 0 || !m_pendingMissionStartOptions || m_appliedMissionStartOptions || TheGameLogic == NULL || ThePlayerList == NULL)
		return requestedMoney;

	const UnsignedInt frame = TheGameLogic->getFrame();
	if (frame < m_missionStartOptionsEarliestFrame || frame > m_missionStartOptionsLatestFrame)
		return requestedMoney;

	const Player *localPlayer = ThePlayerList->getLocalPlayer();
	if (localPlayer == NULL || player != localPlayer)
		return requestedMoney;

	// Legacy startingCashBonus is strictly a one-shot additive bonus over the map's starting money (HIGH-06).
	m_appliedMissionStartOptions = TRUE;
	m_pendingMissionStartOptions = FALSE;
	return requestedMoney + (UnsignedInt)m_startingCashBonus;
}

void ArchipelagoState::unlockUnit( const AsciiString &templateName )
{
	const AsciiString resolved = resolveLegacyTemplateName(templateName);
	if (isAlwaysUnlocked(resolved))
		return;

	if (TheUnlockRegistry != NULL)
	{
		const UnlockGroup *group = TheUnlockRegistry->findGroupForTemplate(templateName);
		if (group == NULL && resolved.compareNoCase(templateName) != 0)
			group = TheUnlockRegistry->findGroupForTemplate(resolved);
		if (group != NULL)
		{
			applyUnlockGroupById(group->groupName, "legacy-template-unlock", TRUE);
			return;
		}
	}

	size_t before = m_unlockedUnits.size();
	expandUnlockAcrossFactionGenerals(resolved, FALSE, m_unlockedUnits);
	if (m_unlockedUnits.size() != before)
	{
		syncUnlockedGroupsFromCurrentState();
		saveToFile();
		notifyUnlock(resolved);
	}
}

void ArchipelagoState::unlockBuilding( const AsciiString &templateName )
{
	const AsciiString resolved = resolveLegacyTemplateName(templateName);
	if (isAlwaysUnlocked(resolved))
		return;

	if (TheUnlockRegistry != NULL)
	{
		const UnlockGroup *group = TheUnlockRegistry->findGroupForTemplate(templateName);
		if (group == NULL && resolved.compareNoCase(templateName) != 0)
			group = TheUnlockRegistry->findGroupForTemplate(resolved);
		if (group != NULL)
		{
			applyUnlockGroupById(group->groupName, "legacy-building-unlock", TRUE);
			return;
		}
	}

	size_t before = m_unlockedBuildings.size();
	expandUnlockAcrossFactionGenerals(resolved, TRUE, m_unlockedBuildings);
	if (m_unlockedBuildings.size() != before)
	{
		syncUnlockedGroupsFromCurrentState();
		saveToFile();
		notifyUnlock(resolved);
	}
}

Bool ArchipelagoState::unlockGroup( const UnlockGroup *group, const char* notifySuffix )
{
	if (group == NULL)
		return FALSE;
	UnlockItemOutcome outcome = applyUnlockGroupById(group->groupName, "legacy-group-unlock", TRUE, notifySuffix);
	return outcome.result == UNLOCK_ITEM_UNLOCKED || outcome.changedState;
}

ArchipelagoState::UnlockItemOutcome ArchipelagoState::applyUnlockGroupById( const AsciiString &groupId, const AsciiString &sourceTag, Bool notifyPlayer, const char *notifySuffix )
{
	UnlockItemOutcome outcome;
	outcome.groupId = groupId;
	outcome.sourceTag = sourceTag;

	if (TheUnlockRegistry == NULL)
		return outcome;

	const UnlockGroup *group = TheUnlockRegistry->findGroupByName(groupId);
	if (group == NULL)
	{
		DEBUG_LOG(("[Archipelago] Invalid unlock group id from %s: %s", sourceTag.str(), groupId.str()));
		return outcome;
	}

	outcome.groupId = group->groupName;
	outcome.displayName = group->displayName.isEmpty() ? group->groupName : group->displayName;

	Bool satisfied = isGroupSatisfied(group);
	if (m_unlockedGroupIds.insert(group->groupName).second)
		outcome.changedState = TRUE;

	if (!satisfied)
	{
		applyGroupMembers(group);
		syncUnlockedGroupsFromCurrentState();
		outcome.result = UNLOCK_ITEM_UNLOCKED;
		outcome.changedState = TRUE;
	}
	else
	{
		outcome.result = UNLOCK_ITEM_ALREADY_UNLOCKED;
	}

	m_lastUnlockGroupId = group->groupName;
	m_lastUnlockSource = sourceTag;

	if (outcome.changedState)
		saveToFile();

	if (notifyPlayer && (outcome.result == UNLOCK_ITEM_UNLOCKED || (notifySuffix != NULL && notifySuffix[0] != '\0')))
	{
		AsciiString msg = outcome.displayName;
		if (notifySuffix != NULL && notifySuffix[0] != '\0')
		{
			AsciiString withSuffix;
			withSuffix.format("%s%s", msg.str(), notifySuffix);
			msg = withSuffix;
		}
		notifyUnlock(msg);
	}

	DEBUG_LOG(("[Archipelago] Applied unlock group %s via %s result=%d changed=%d",
		group->groupName.str(),
		sourceTag.str(),
		(Int)outcome.result,
		(Int)outcome.changedState));
	return outcome;
}

Int ArchipelagoState::getCheckKillCashPayoutForTier( const AsciiString &tier )
{
	if (tier.compareNoCase("easy") == 0)
		return 500;
	if (tier.compareNoCase("hard") == 0)
		return 3000;
	// Medium and unclassified/fallback default to $1,000 (MED-04).
	return 1000;
}

ArchipelagoState::UnlockItemOutcome ArchipelagoState::consumeLocalFallbackUnlockItem( const AsciiString &sourceTag, Bool notifyPlayer, Int cashPayout )
{
	UnlockItemOutcome outcome;
	outcome.sourceTag = sourceTag;

	if (TheUnlockRegistry == NULL)
		return outcome;

	std::vector<const UnlockGroup*> remainingGroups;
	for (Int fallbackGroupIndex = 0; fallbackGroupIndex < TheUnlockRegistry->getItemPoolGroupCount(); ++fallbackGroupIndex)
	{
		const UnlockGroup *group = TheUnlockRegistry->getItemPoolGroupAt(fallbackGroupIndex);
		if (group != NULL && !isGroupUnlocked(group->groupName))
			remainingGroups.push_back(group);
	}

	++m_localFallbackConsumedCount;

	if (remainingGroups.empty())
	{
		m_lastUnlockGroupId.clear();
		m_lastUnlockSource = sourceTag;
		outcome.result = UNLOCK_ITEM_POOL_EXHAUSTED;
		outcome.cashAward = 10000;
		outcome.changedState = TRUE;
		saveToFile();
		if (notifyPlayer)
			notifyUnlock("All Archipelago items already unlocked (+$10000)");
		DEBUG_LOG(("[Archipelago] Local fallback unlock exhausted item pool via %s (+$10000)", sourceTag.str()));
		return outcome;
	}

	UnsignedInt selector = (m_localFallbackUnlockSeed ^ static_cast<UnsignedInt>(m_localFallbackConsumedCount * 2654435761u));
	Int index = static_cast<Int>(selector % static_cast<UnsignedInt>(remainingGroups.size()));
	const UnlockGroup *selectedGroup = remainingGroups[index];
	const Int effectiveCash = cashPayout > 0 ? cashPayout : 0;
	AsciiString suffix;
	if (effectiveCash > 0)
		suffix.format(" (+$%d)", effectiveCash);
	outcome = applyUnlockGroupById(selectedGroup->groupName, sourceTag, FALSE, NULL);
	outcome.cashAward = outcome.result == UNLOCK_ITEM_UNLOCKED ? effectiveCash : 0;
	if (notifyPlayer)
	{
		AsciiString msg = outcome.displayName;
		if (outcome.cashAward > 0)
		{
			AsciiString withCash;
			withCash.format("%s (+$%d)", msg.str(), outcome.cashAward);
			msg = withCash;
		}
		if (outcome.result == UNLOCK_ITEM_UNLOCKED || outcome.cashAward > 0)
			notifyUnlock(msg);
	}
	if (!outcome.changedState)
		saveToFile();
	return outcome;
}

ArchipelagoState::UnlockItemOutcome ArchipelagoState::applyConfiguredCheckReward( const AsciiString &checkId, const AsciiString &groupId, Bool notifyPlayer, Int cashPayout )
{
	const Int effectiveCash = cashPayout > 0 ? cashPayout : 0;
	if (groupId.isEmpty())
		return consumeLocalFallbackUnlockItem(checkId, notifyPlayer, effectiveCash);
	if (groupId.compareNoCase("__no_upgrade__") == 0)
	{
		UnlockItemOutcome outcome;
		outcome.result = UNLOCK_ITEM_ALREADY_UNLOCKED;
		outcome.groupId = groupId;
		outcome.displayName = "No upgrade";
		outcome.sourceTag = checkId;
		outcome.cashAward = effectiveCash;
		m_lastUnlockGroupId.clear();
		m_lastUnlockSource = checkId;
		if (notifyPlayer)
		{
			AsciiString msg("No upgrade");
			if (outcome.cashAward > 0)
				msg.format("No upgrade (+$%d)", outcome.cashAward);
			notifyUnlock(msg);
		}
		return outcome;
	}

	// If the configured reward group doesn't exist (e.g. granularity changed the group names),
	// fall back to a random item from the pool instead of silently failing.
	if (TheUnlockRegistry != NULL && TheUnlockRegistry->findGroupByName(groupId) == NULL)
	{
		DEBUG_LOG(("[Archipelago] Configured reward group %s not found for check %s, using fallback", groupId.str(), checkId.str()));
		return consumeLocalFallbackUnlockItem(checkId, notifyPlayer, effectiveCash);
	}

	// Suppress unconditional suffix inside applyUnlockGroupById so $0 grants never print "(+$X)" (MED-04).
	UnlockItemOutcome outcome = applyUnlockGroupById(groupId, checkId, FALSE, NULL);
	outcome.cashAward = outcome.result == UNLOCK_ITEM_UNLOCKED ? effectiveCash : 0;
	if (notifyPlayer && (outcome.result == UNLOCK_ITEM_UNLOCKED || outcome.cashAward > 0))
	{
		AsciiString msg = outcome.displayName;
		if (outcome.cashAward > 0)
		{
			AsciiString withCash;
			withCash.format("%s (+$%d)", msg.str(), outcome.cashAward);
			msg = withCash;
		}
		notifyUnlock(msg);
	}
	if (!outcome.changedState)
		saveToFile();
	return outcome;
}

ArchipelagoState::UnlockItemOutcome ArchipelagoState::replayConfiguredCheckReward( const AsciiString &checkId, const AsciiString &groupId, Bool notifyPlayer, Int cashPayout )
{
	const Int effectiveCash = cashPayout > 0 ? cashPayout : 0;
	UnlockItemOutcome outcome;
	outcome.sourceTag = checkId;
	outcome.cashAward = effectiveCash;

	if (groupId.compareNoCase("__no_upgrade__") == 0)
	{
		outcome.result = UNLOCK_ITEM_ALREADY_UNLOCKED;
		outcome.displayName = "No upgrade";
		m_lastUnlockGroupId.clear();
		m_lastUnlockSource = checkId;
		if (notifyPlayer)
		{
			AsciiString msg("No upgrade");
			if (outcome.cashAward > 0)
				msg.format("No upgrade (+$%d)", outcome.cashAward);
			notifyUnlock(msg);
		}
		DEBUG_LOG(("[Archipelago] Replayed no-upgrade reward for %s (+$%d)", checkId.str(), outcome.cashAward));
		return outcome;
	}

	if (groupId.isEmpty() || TheUnlockRegistry == NULL)
	{
		outcome.result = UNLOCK_ITEM_ALREADY_UNLOCKED;
		outcome.displayName = "Cleared";
		m_lastUnlockGroupId.clear();
		m_lastUnlockSource = checkId;
		if (notifyPlayer)
		{
			AsciiString msg("Cleared");
			if (outcome.cashAward > 0)
				msg.format("Cleared (+$%d)", outcome.cashAward);
			notifyUnlock(msg);
		}
		DEBUG_LOG(("[Archipelago] Replayed generic configured check reward for %s (+$%d)", checkId.str(), outcome.cashAward));
		return outcome;
	}

	const UnlockGroup *group = TheUnlockRegistry->findGroupByName(groupId);
	if (group == NULL)
	{
		// Configured group doesn't exist (e.g. granularity changed the group names).
		// Fall back to a random item from the pool instead of returning "Cleared".
		DEBUG_LOG(("[Archipelago] Replay: configured group %s not found for check %s, using fallback", groupId.str(), checkId.str()));
		return consumeLocalFallbackUnlockItem(checkId, notifyPlayer, effectiveCash);
	}

	if (!isGroupUnlocked(group->groupName))
	{
		outcome = applyUnlockGroupById(group->groupName, checkId, FALSE, NULL);
		outcome.cashAward = effectiveCash;
		if (notifyPlayer)
		{
			AsciiString msg = outcome.displayName;
			if (outcome.cashAward > 0)
			{
				AsciiString withCash;
				withCash.format("%s (+$%d)", msg.str(), outcome.cashAward);
				msg = withCash;
			}
			notifyUnlock(msg);
		}
		return outcome;
	}

	outcome.result = UNLOCK_ITEM_ALREADY_UNLOCKED;
	outcome.groupId = group->groupName;
	outcome.displayName = group->displayName.isEmpty() ? group->groupName : group->displayName;
	m_lastUnlockGroupId = group->groupName;
	m_lastUnlockSource = checkId;
	if (notifyPlayer)
	{
		AsciiString msg = outcome.displayName;
		if (outcome.cashAward > 0)
		{
			AsciiString withCash;
			withCash.format("%s (+$%d)", msg.str(), outcome.cashAward);
			msg = withCash;
		}
		notifyUnlock(msg);
	}
	DEBUG_LOG(("[Archipelago] Replayed configured check reward %s for duplicate check %s (+$%d)", group->groupName.str(), checkId.str(), outcome.cashAward));
	return outcome;
}

void ArchipelagoState::unlockGeneral( Int generalIndex )
{
	if (m_unlockedGenerals.insert(generalIndex).second)
	{
		saveToFile();
		static const char *kGeneralNames[] = {
			"USA Air Force",
			"USA Laser",
			"USA Superweapons",
			"China Tank",
			"China Infantry",
			"China Nuke",
			"GLA Toxin",
			"GLA Demolition",
			"GLA Stealth"
		};
		AsciiString msg;
		if (generalIndex >= 0 && generalIndex < GENERAL_COUNT)
			msg.format("%s General", kGeneralNames[generalIndex]);
		else
			msg.format("General %d", generalIndex);
		notifyUnlock(msg);
	}
}

void ArchipelagoState::unlockAll( void )
{
	for (Int generalIndex = 0; generalIndex < GENERAL_COUNT; ++generalIndex)
		m_unlockedGenerals.insert(generalIndex);

	if (TheUnlockRegistry != NULL)
	{
		for (Int unlockAllGroupIndex = 0; unlockAllGroupIndex < TheUnlockRegistry->getGroupCount(); ++unlockAllGroupIndex)
		{
			const UnlockGroup *group = TheUnlockRegistry->getGroupAt(unlockAllGroupIndex);
			if (group == NULL)
				continue;
			m_unlockedGroupIds.insert(group->groupName);
			applyGroupMembers(group);
		}
	}

	// Safety net: ensure every currently loaded unit/structure template is unlocked.
	// This makes debug unlock-all robust even if Archipelago.ini has stale template names.
	if (TheThingFactory != NULL)
	{
		for (const ThingTemplate *tmpl = TheThingFactory->firstTemplate(); tmpl != NULL; tmpl = tmpl->friend_getNextTemplate())
		{
			const AsciiString &name = tmpl->getName();
			if (name.isEmpty() || isAlwaysUnlocked(name))
				continue;

			if (tmpl->isKindOf(KINDOF_STRUCTURE))
				m_unlockedBuildings.insert(name);
			else
				m_unlockedUnits.insert(name);
		}
	}

	// Also unlock command/upgrade-style toggles that are not ThingTemplates.
	m_unlockedUnits.insert("Upgrade_InfantryCaptureBuilding");
	m_unlockedUnits.insert("Command_CombatDrop");
	syncUnlockedGroupsFromCurrentState();

	saveToFile();
	notifyUnlock("All Items");
}

void ArchipelagoState::markLocationComplete( Int locationId )
{
	if (m_completedLocations.insert(locationId).second)
		saveToFile();
}

Bool ArchipelagoState::isLocationComplete( Int locationId ) const
{
	return m_completedLocations.find(locationId) != m_completedLocations.end();
}

Bool ArchipelagoState::grantCheckForKill( const AsciiString& checkId, const AsciiString& victimTemplateName, Bool isSpawnedUnitKill )
{
	if ( checkId.isEmpty() )
		return FALSE;

	Bool changed = markRuntimeCheckComplete( checkId, isSpawnedUnitKill ? AsciiString( "spawned-kill" ) : AsciiString( "kill" ) );
	if ( changed )
		DEBUG_LOG( ( "[Archipelago] Check complete: %s (killed %s, spawned=%d)", checkId.str(), victimTemplateName.str(), (Int)isSpawnedUnitKill ) );
	return changed;
}

Bool ArchipelagoState::isCheckComplete( const AsciiString& checkId ) const
{
	return m_completedChecks.find( checkId ) != m_completedChecks.end();
}

Bool ArchipelagoState::markRuntimeCheckComplete( const AsciiString& checkId, const AsciiString& sourceTag )
{
	if ( checkId.isEmpty() )
		return FALSE;

	if ( m_slotDataReferencePresent && !hasVerifiedSlotData() )
	{
		DEBUG_LOG( ( "[Archipelago] Ignoring runtime check %s from %s because slot-data reference is not verified", checkId.str(), sourceTag.str() ) );
		return FALSE;
	}

	if ( hasVerifiedSlotData() && !m_slotData.isSelectedRuntimeKey( checkId ) )
	{
		DEBUG_LOG( ( "[Archipelago] Ignoring unselected runtime check %s from %s", checkId.str(), sourceTag.str() ) );
		return FALSE;
	}

	if ( m_completedChecks.find( checkId ) != m_completedChecks.end() )
		return FALSE;

	m_completedChecks.insert( checkId );
	saveToFile();
	DEBUG_LOG( ( "[Archipelago] Runtime check complete: %s source=%s", checkId.str(), sourceTag.str() ) );
	return TRUE;
}

void ArchipelagoState::processRuntimeSmokeCompletionFile( void )
{
	if ( m_bridgeDirectoryPath.isEmpty() )
		return;

	AsciiString flagPath = m_bridgeDirectoryPath;
	flagPath.concat( "Enable-Runtime-Smoke.flag" );
	std::ifstream flagFile( flagPath.str() );
	if ( !flagFile.is_open() )
		return;
	flagFile.close();

	AsciiString commandPath = m_bridgeDirectoryPath;
	commandPath.concat( "Runtime-Smoke-Complete.json" );
	std::ifstream commandFile( commandPath.str() );
	if ( !commandFile.is_open() )
		return;

	std::string content = readTextFile(commandFile);
	commandFile.close();

	std::set<AsciiString> requestedChecks;
	std::string parseError;
	if ( !ArchipelagoProgress::parseSmokeChecks( content, requestedChecks, parseError ) )
	{
		remove( commandPath.str() );
		DEBUG_LOG( ( "[Archipelago] Runtime smoke completion file rejected: %s", parseError.c_str() ) );
		return;
	}
	if ( requestedChecks.empty() )
	{
		remove( commandPath.str() );
		DEBUG_LOG( ( "[Archipelago] Runtime smoke completion file had no completedChecks" ) );
		return;
	}

	Int acceptedCount = 0;
	for ( std::set<AsciiString>::const_iterator requestedCheckIt = requestedChecks.begin(); requestedCheckIt != requestedChecks.end(); ++requestedCheckIt )
	{
		if ( markRuntimeCheckComplete( *requestedCheckIt, AsciiString( "runtime-smoke" ) ) )
			++acceptedCount;
	}

	remove( commandPath.str() );
	DEBUG_LOG( ( "[Archipelago] Runtime smoke completion file processed: requested=%d accepted=%d", (Int)requestedChecks.size(), acceptedCount ) );
}

void ArchipelagoState::processRuntimeSmokeDumpFile( void ) const
{
	if ( m_bridgeDirectoryPath.isEmpty() )
		return;

	AsciiString flagPath = m_bridgeDirectoryPath;
	flagPath.concat( "Enable-Runtime-Smoke.flag" );
	std::ifstream flagFile( flagPath.str() );
	if ( !flagFile.is_open() )
		return;
	flagFile.close();

	AsciiString dumpPath = m_bridgeDirectoryPath;
	dumpPath.concat( "Runtime-Smoke-DumpSpawned.flag" );
	std::ifstream dumpFile( dumpPath.str() );
	if ( !dumpFile.is_open() )
		return;
	dumpFile.close();

	if ( TheUnlockableCheckSpawner != NULL )
	{
		TheUnlockableCheckSpawner->dumpDebugState();
		DEBUG_LOG( ( "[Archipelago] Runtime smoke spawned-unit dump requested" ) );
	}
}

void ArchipelagoState::deployStartingReinforcements( void )
{
	if(m_reinforcementOpening.armed&&TheGameLogic&&TheGameLogic->getFrame()>10*LOGICFRAMES_PER_SECOND){
		m_reinforcementOpening.arm(true);DEBUG_LOG(("[Archipelago] Reinforcements deferred: fresh-opening admission window expired"));return;
	}
	if(!m_reinforcementOpening.armed||!m_reinforcementPolicy.enabled()||!TheGameLogic||!ThePlayerList
		||!TheThingFactory||!ThePartitionManager||!TheTerrainLogic||!TheScienceStore
		||TheGameLogic->getGameMode()!=GAME_SINGLE_PLAYER||TheGameLogic->isLoadingMap()||TheGameLogic->isLoadingSave()
		||TheGameLogic->getFrame()<30||m_persistenceDirty||m_persistenceBlocked||m_slotDataLoadFailed||!m_slotData.isLoaded()
		||m_slotData.getReinforcementPolicy().id!=m_reinforcementPolicy.id
		||m_slotData.getSeedId()!=m_progressSeedId||m_slotData.getSlotName()!=m_progressSlotName
		||!TheCampaignManager||!TheCampaignManager->getCurrentCampaign()||!TheCampaignManager->getCurrentMission()
		||!TheCampaignManager->getCurrentCampaign()->isChallengeCampaign()
		||!m_slotData.findMapByLeafName(AsciiString(APMapNames::leafFromPath(TheCampaignManager->getCurrentMap().str()).c_str())))return;
	Player* player=ThePlayerList->getLocalPlayer();if(!player||!player->getPlayerTemplate())return;
	if(m_moneyPolicy.enabled()&&!player->getAPRewardWallet().openingApplied)return;
	std::vector<int> targetGenerals;
	if (isCoalitionPlayer(player))
	{
		for (int g : getRewardGenerals())
			if (m_slotData.isSelectedStarterGeneral(g))
				targetGenerals.push_back(g);
	}
	else
	{
		for (int g : getRewardGenerals())
			if (player->getPlayerTemplate()->getName() == APIndividualUnits::side(g) && m_slotData.isSelectedStarterGeneral(g))
			{
				targetGenerals.push_back(g);
				break;
			}
	}
	if (targetGenerals.empty()) return;
	Object* anchor=NULL;
	for(Object* obj=TheGameLogic->getFirstObject();obj;obj=obj->getNextObject())
		if(obj->getControllingPlayer()==player&&obj->isKindOf(KINDOF_COMMANDCENTER)&&!obj->isEffectivelyDead()){anchor=obj;break;}
	if(!anchor)return;
	// Freeze once. Mid-mission receipts remain entitlements for the NEXT start;
	// failures never retry spawning a partially published force.
	if(!m_reinforcementOpening.seal(m_reinforcementPolicy,m_progressSeedId.str(),m_progressSlotName.str(),m_lastAppliedReceivedItemSequence))return;
	auto unitAllowed=[&](const std::string& label){
		const auto* unit=TheThingFactory->findTemplate(AsciiString(label.c_str()));
		return unit&&!isTemplateBuildBlockedForPlayer(player, unit)&&unit->getBuildable()!=BSTATUS_NO&&unit->getBuildable()!=BSTATUS_ONLY_BY_AI;
	};
	auto eligible=[&](const APReinforcementCatalog::Entry& r){
		if(!unitAllowed(r.engine))return false;
		ArchipelagoJson::JsonValue requirements,children;std::string error;
		if(!ArchipelagoJson::JsonParser(r.requirements).parse(requirements,error)
			||!APReinforcements::expression(requirements,[&](const std::string& group){return isGroupUnlocked(AsciiString(group.c_str()));},
			[&](const std::string& name){const ScienceType s=TheScienceStore->getScienceFromInternalName(AsciiString(name.c_str()));
				return TheScienceStore->isValidScience(s)&&player->hasScience(s)&&!player->isScienceDisabled(s)&&!player->isScienceHidden(s);})
			||!ArchipelagoJson::JsonParser(r.children).parse(children,error))return false;
		for(const auto& child:children.objectValue)if(!unitAllowed(child.first))return false;
		return true;
	};
	std::vector<const APReinforcementCatalog::Entry*> army;
	for (int tg : targetGenerals)
	{
		const auto part = APReinforcements::army(m_reinforcementPolicy, m_receivedReinforcements, tg, m_reinforcementOpening.cursor, eligible);
		army.insert(army.end(), part.begin(), part.end());
	}
	const auto* map=m_slotData.findMapByLeafName(AsciiString(APMapNames::leafFromPath(TheCampaignManager->getCurrentMap().str()).c_str()));
	struct Position {const ThingTemplate* unit;Coord3D pos;};std::vector<Position> planned;
	bool valid=true;Region3D extent;TheTerrainLogic->getExtent(&extent);
	for(const auto* row:army){
		const ThingTemplate* unit=TheThingFactory->findTemplate(AsciiString(row->engine));
		const auto& geometry=unit->getTemplateGeometryInfo();
		const Real radius=geometry.getBoundingCircleRadius();bool found=false;
		for(int attempt=0;attempt<48&&!found;++attempt){
			FindPositionOptions options;options.minRadius=100.0f+attempt*4.0f;options.maxRadius=options.minRadius+35.0f;
			options.startAngle=0.618f*(Real)(attempt+planned.size());options.flags=FPF_CLEAR_CELLS_ONLY;
			Coord3D pos=*anchor->getPosition();
			if(!ThePartitionManager->findPositionAround(anchor->getPosition(),&options,&pos)
				||pos.x-radius<extent.lo.x||pos.x+radius>extent.hi.x||pos.y-radius<extent.lo.y||pos.y+radius>extent.hi.y
				||TheTerrainLogic->isUnderwater(pos.x,pos.y))continue;
			pos.z=TheTerrainLogic->getGroundHeight(pos.x,pos.y);
			bool campOverlap=false;
			for(const auto& camp:map->clusters){
				const Real dx=pos.x-camp.center.x,dy=pos.y-camp.center.y;
				const Real boundary=std::max(camp.radius,camp.defendRadius)+radius;
				if(dx*dx+dy*dy<boundary*boundary){campOverlap=true;break;}
			}
			if(campOverlap)continue;
			SimpleObjectIterator* iter=ThePartitionManager->iteratePotentialCollisions(&pos,geometry,0.0f,TRUE);
			MemoryPoolObjectHolder hold(iter);bool collision=iter==NULL;
			if(iter)for(Object* other=iter->first();other;other=iter->next())if(!other->isEffectivelyDead()){collision=true;break;}
			for(const auto& previous:planned)if(ThePartitionManager->geomCollidesWithGeom(&pos,geometry,0.0f,&previous.pos,previous.unit->getTemplateGeometryInfo(),0.0f))collision=true;
			if(!collision){planned.push_back({unit,pos});found=true;}
		}
		if(!found){valid=false;break;}
	}
	if(!valid){
		DEBUG_LOG(("[Archipelago] Starting reinforcements NOT deployed: no complete safe formation; entitlements retained"));return;}
	std::vector<Object*> staged;
	for(const auto& proposed:planned){
		Object* obj=TheThingFactory->newObject(proposed.unit,player->getDefaultTeam());
		if(!obj){for(Object* prior:staged)TheGameLogic->destroyObject(prior);DEBUG_LOG(("[Archipelago] Reinforcement creation failed; no retry this mission"));return;}
		staged.push_back(obj);obj->setPosition(&proposed.pos);
		// Object construction already applies this player's native starting rank.
	}
	DEBUG_LOG(("[Archipelago] Starting reinforcements deployed: general=%d roots=%d cursor=%d",
		targetGenerals.empty() ? -1 : targetGenerals[0], (int)staged.size(), m_reinforcementOpening.cursor));
}

void ArchipelagoState::deployExtraStartingBuilders( void )
{
	if (!TheGameLogic || !ThePlayerList || !TheThingFactory || !ThePartitionManager || !TheTerrainLogic
		|| TheGameLogic->getGameMode() != GAME_SINGLE_PLAYER
		|| TheGameLogic->isLoadingMap() || TheGameLogic->isLoadingSave()
		|| TheGameLogic->getFrame() < 30u)
		return;
	Player* player = ThePlayerList->getLocalPlayer();
	if (!player || player->m_apExtraBuildersGrantedThisMatch || !expandedRewardsReady(player))
		return;
	// Coalition Boss spawns its Extra Starting Builders round-robin in deployBossCoalitionStart().
	if (isCoalitionPlayer(player))
	{
		player->m_apExtraBuildersGrantedThisMatch = TRUE;
		return;
	}
	const Int count = getExtraStartingBuilderCount(player);
	if (TheGameLogic->getFrame() > (UnsignedInt)(10 * LOGICFRAMES_PER_SECOND))
	{
		player->m_apExtraBuildersGrantedThisMatch = TRUE;
		if (count > 0)
		{
			DEBUG_LOG(("[Archipelago] Extra starting builders opening window expired at frame %u (pending=%d): deferred to next mission start",
				TheGameLogic->getFrame(), count));
		}
		return;
	}
	if (count <= 0)
		return;
	const Int genIdx = player->getPlayerTemplate()
		? APMissionEntry::templateGeneral(player->getPlayerTemplate()->getName().str()) : -1;
	if (genIdx < 0 || genIdx >= 9)
		return;
	static const char* const kBuilderTemplates[9] = {
		"AirF_AmericaVehicleDozer",
		"Lazr_AmericaVehicleDozer",
		"SupW_AmericaVehicleDozer",
		"Tank_ChinaVehicleDozer",
		"Infa_ChinaVehicleDozer",
		"Nuke_ChinaVehicleDozer",
		"Chem_GLAInfantryWorker",
		"Demo_GLAInfantryWorker",
		"Slth_GLAInfantryWorker"
	};
	const ThingTemplate* builderTmpl = TheThingFactory->findTemplate(AsciiString(kBuilderTemplates[genIdx]));
	if (!builderTmpl)
		return;
	Object* anchor = NULL;
	for (Object* obj = TheGameLogic->getFirstObject(); obj; obj = obj->getNextObject())
	{
		if (obj->getControllingPlayer() == player && obj->isKindOf(KINDOF_COMMANDCENTER) && !obj->isEffectivelyDead())
		{
			anchor = obj;
			break;
		}
	}
	if (!anchor || !anchor->getPosition())
		return;

	const auto& geometry = builderTmpl->getTemplateGeometryInfo();
	const Real radius = geometry.getBoundingCircleRadius();
	Region3D extent;
	TheTerrainLogic->getExtent(&extent);
	std::vector<Coord3D> planned;
	for (Int i = 0; i < count; ++i)
	{
		Bool found = FALSE;
		for (Int attempt = 0; attempt < 48 && !found; ++attempt)
		{
			FindPositionOptions options;
			options.minRadius = 85.0f + attempt * 4.0f;
			options.maxRadius = options.minRadius + 35.0f;
			options.startAngle = 0.618f * (Real)(attempt + i * 7);
			options.flags = FPF_CLEAR_CELLS_ONLY;
			Coord3D pos = *anchor->getPosition();
			if (!ThePartitionManager->findPositionAround(anchor->getPosition(), &options, &pos)
				|| pos.x - radius < extent.lo.x || pos.x + radius > extent.hi.x
				|| pos.y - radius < extent.lo.y || pos.y + radius > extent.hi.y
				|| TheTerrainLogic->isUnderwater(pos.x, pos.y))
				continue;
			pos.z = TheTerrainLogic->getGroundHeight(pos.x, pos.y);
			SimpleObjectIterator* iter = ThePartitionManager->iteratePotentialCollisions(&pos, geometry, 0.0f, TRUE);
			MemoryPoolObjectHolder hold(iter);
			Bool collision = (iter == NULL);
			if (iter)
			{
				for (Object* other = iter->first(); other; other = iter->next())
				{
					if (!other->isEffectivelyDead()) { collision = TRUE; break; }
				}
			}
			for (const auto& prevPos : planned)
			{
				if (ThePartitionManager->geomCollidesWithGeom(&pos, geometry, 0.0f, &prevPos, geometry, 0.0f))
					collision = TRUE;
			}
			if (!collision)
			{
				planned.push_back(pos);
				found = TRUE;
			}
		}
		if (!found)
			return;
	}

	Int spawned = 0;
	for (const auto& pos : planned)
	{
		Object* builder = TheThingFactory->newObject(builderTmpl, player->getDefaultTeam());
		if (builder)
		{
			builder->setPosition(&pos);
			if (TheAI && TheAI->pathfinder())
				TheAI->pathfinder()->addObjectToPathfindMap(builder);
			++spawned;
		}
	}
	if (spawned > 0)
	{
		player->m_apExtraBuildersGrantedThisMatch = TRUE;
		DEBUG_LOG(("[Archipelago] Extra starting builders spawned: general=%d count=%d template=%s",
			genIdx, spawned, kBuilderTemplates[genIdx]));
	}
}

void ArchipelagoState::reconcileFillerRewards( void )
{
	if (!TheGameLogic || !ThePlayerList
		|| TheGameLogic->isLoadingMap() || TheGameLogic->isLoadingSave()
		|| TheGameLogic->getFrame() < 1u)
		return;
	Player* player = ThePlayerList->getLocalPlayer();
	if (!fillerRewardsReady(player))
		return;

	const Bool cashOpeningReady = !m_moneyPolicy.enabled()
		? (TheGameLogic->getFrame() >= 2u || !m_pendingMissionStartOptions)
		: (player->getAPRewardWallet().openingApplied || TheGameLogic->getFrame() >= 30u);

	if (cashOpeningReady && player->getMoney() && m_fillerPolicy.cashCrateAmount > 0)
	{
		Int cashToAdd = 0;
		for (Int seq : m_receivedFillerCashSequences)
		{
			if (player->m_apAppliedFillerCashSequences.insert(seq).second)
				cashToAdd += m_fillerPolicy.cashCrateAmount;
		}
		if (cashToAdd > 0)
		{
			player->getMoney()->deposit((UnsignedInt)cashToAdd, FALSE, FALSE);
			const Int crateCount = (m_fillerPolicy.cashCrateAmount > 0) ? (cashToAdd / m_fillerPolicy.cashCrateAmount) : 1;
			notifyFillerCrate(TRUE, cashToAdd, crateCount);
			DEBUG_LOG(("[Archipelago] Applied filler cash crate(s): +$%d", cashToAdd));
		}
	}

	if (m_fillerPolicy.xpCrateAmount > 0)
	{
		Int xpCratesApplied = 0;
		for (Int seq : m_receivedFillerXpSequences)
		{
			if (player->m_apAppliedFillerXpSequences.insert(seq).second)
			{
				player->addSkillPoints(m_fillerPolicy.xpCrateAmount);
				++xpCratesApplied;
			}
		}
		if (xpCratesApplied > 0)
		{
			notifyFillerCrate(FALSE, xpCratesApplied * m_fillerPolicy.xpCrateAmount, xpCratesApplied);
			DEBUG_LOG(("[Archipelago] Applied filler XP crate(s): +%d XP (%d crates)",
				xpCratesApplied * m_fillerPolicy.xpCrateAmount, xpCratesApplied));
		}
	}
}

void ArchipelagoState::reconcileStartingMoney( void )
{
	if(!m_moneyPolicy.enabled() || m_persistenceBlocked || m_persistenceDirty || m_slotDataLoadFailed
		|| !m_slotData.isLoaded() || m_slotData.getMoneyPolicy().id!=m_moneyPolicy.id
		|| m_slotData.getSeedId()!=m_progressSeedId || m_slotData.getSlotName()!=m_progressSlotName
		|| !ThePlayerList) return;
	Player* local=ThePlayerList->getLocalPlayer();
	if(!local || !freeUpgradeContext(local) || local->getMoney()->countMoney()>INT_MAX) return;
	auto staged=local->getAPRewardWallet();
	const Int before=(Int)local->getMoney()->countMoney(); Int after=before;
	if(!APRewardFunds::reconcile(staged,after,m_progressSeedId.str(),m_progressSlotName.str(),
		m_moneyPolicy.id,APMoneyPolicy::benefit(m_moneyPolicy,m_receivedMoneySequences.size()),true)) return;
	if(after>before) local->getMoney()->deposit(after-before,FALSE,FALSE);
	local->getAPRewardWallet().creditedBonus=staged.creditedBonus;
}

Bool ArchipelagoState::saveToFile( Bool explicitReset )
{
	if (m_persistenceBlocked || m_saveFilePath.isEmpty())
		return FALSE;
	m_persistenceDirty = TRUE;
	if (m_deferPersistence)
		return FALSE;
	std::ostringstream file;

	file << "{\n";
	file << "  \"version\": " << ((m_expandedRewardsPolicy.enabled()||m_fillerPolicy.enabled())?14:(m_supplyPolicy.enabled()?13:m_missionEntryPolicy.enabled()?12:m_reinforcementPolicy.enabled()?11:m_trapPolicy.enabled()?10:m_supportPolicy.enabled()?9:m_workPolicy.enabled()?8:m_unitPolicy.enabled()?7:m_moneyPolicy.enabled()?6:5)) << ",\n";
	APExpandedRewards::write(file, m_expandedRewardsPolicy);
	if (m_expandedRewardsPolicy.enabled()) {
		file << "\"receivedExpandedRewards\":{";
		for (Int i = 0; i < 3; ++i) writeIntArray(file, APExpandedRewards::Keys[i], m_receivedExpandedSequences[i], i != 2);
		file << "},\n";
	}
	APFillerPolicy::write(file, m_fillerPolicy);
	if (m_fillerPolicy.enabled()) {
		file << "\"receivedFillerRewards\":{";
		writeIntArray(file, "cash_crate", m_receivedFillerCashSequences, TRUE);
		writeIntArray(file, "xp_crate", m_receivedFillerXpSequences, FALSE);
		file << "},\n";
	}
	APReinforcements::write(file,m_reinforcementPolicy,&m_receivedReinforcements);
	APSequentialTraps::write(file,m_trapPolicy,m_traps);
	APUnitSupport::write(file,m_supportPolicy);
	if(m_supportPolicy.enabled()){
		file<<"\"receivedUnitSupport\":{";
		for(Int i=0;i<4;++i)writeIntArray(file,APUnitSupport::Keys[i],m_receivedUnitSupport[i],i!=3);
		file<<"},\n";
	}
	APSupplyEconomy::write(file,m_supplyPolicy);
    if(m_supplyPolicy.enabled()){
        file<<"\"receivedSupplyEconomy\":{";
        writeIntArray(file,"supply_yield",m_receivedSupplyYield,TRUE);
        writeIntArray(file,"supply_reserve",m_receivedSupplyReserve,FALSE);file<<"},\n";
    }
	APWorkRewards::write(file,m_workPolicy);
	if(m_workPolicy.enabled()){
		file<<"\"receivedWorkRewards\":{";
		writeIntArray(file,"production",m_receivedProductionSequences,TRUE);
		writeIntArray(file,"repairs",m_receivedRepairSequences,FALSE);file<<"},\n";
	}
	APIndividualUnits::write(file,m_unitPolicy);
	if(m_unitPolicy.enabled()) writeStringArray(file,"receivedUnitItems",m_receivedUnitItems,TRUE);
	APMoneyPolicy::write(file,m_moneyPolicy);
	if(m_moneyPolicy.enabled()) writeIntArray(file,"receivedMoneySequences",m_receivedMoneySequences,TRUE);
	file << "  \"seedId\": \"";
	escapeJsonString(file, m_progressSeedId.str());
	file << "\",\n  \"slotName\": \"";
	escapeJsonString(file, m_progressSlotName.str());
	file << "\",\n";
	writeStringArray(file, "unlockedUnits", m_unlockedUnits, TRUE);
	writeStringArray(file, "unlockedBuildings", m_unlockedBuildings, TRUE);
	writeStringArray(file, "unlockedGroupIds", m_unlockedGroupIds, TRUE);
	writeIntArray(file, "unlockedGenerals", m_unlockedGenerals, TRUE);
	writeIntArray(file, "startingGenerals", m_startingGenerals, TRUE);
	writeIntArray(file, "completedLocations", m_completedLocations, TRUE);
	writeStringArray(file, "completedChecks", m_completedChecks, TRUE);
	writeStringArray(file, "receivedVictoryMedals", m_receivedVictoryMedals, TRUE);
	APMissionEntry::write(file, m_missionEntryPolicy);
	if(m_missionEntryPolicy.enabled())writeStringArray(file,"receivedMissionEntries",m_receivedMissionEntries,TRUE);
	writeStringArray(file, "receivedPromotions", m_receivedPromotions, TRUE);
	writeStringArray(file, "receivedUpgrades", m_receivedUpgrades, TRUE);
	file << "  \"upgradeMode\": \"" << m_upgradeMode.str() << "\",\n";
	file << "  \"promotionMode\": \"" << m_promotionMode.str() << "\",\n";
	writeFutureLocationStateArrays(file, m_capturedBuildingStateJson, m_supplyPileStateJson, TRUE);
	file << "  \"sessionOptions\": {\n";
	file << "    \"startingCashBonus\": " << m_startingCashBonus << ",\n";
	file << "    \"productionMultiplier\": " << m_productionMultiplier << ",\n";
	file << "    \"disableZoomLimit\": " << (m_disableZoomLimit ? "true" : "false") << ",\n";
	writeIntArray(file, "starterGenerals", m_sessionOptionStarterGenerals, FALSE);
	file << "  },\n";
	file << "  \"missionStartOptionsApplied\": " << (m_appliedMissionStartOptions ? "true" : "false") << ",\n";
	file << "  \"lastImportedSessionNonce\": \"";
	escapeJsonString(file, m_lastImportedSessionNonce.str());
	file << "\",\n";
	file << "  \"lastAppliedReceivedItemSequence\": " << m_lastAppliedReceivedItemSequence << ",\n";
	file << "  \"localFallbackUnlockSeed\": " << m_localFallbackUnlockSeed << ",\n";
	file << "  \"localFallbackConsumedCount\": " << m_localFallbackConsumedCount << "\n";
	file << "}\n";
	std::string error;
	const ArchipelagoProgress::Identity destination(m_savedProgressSeedId.str(), m_savedProgressSlotName.str());
	if (!file.good() || !ArchipelagoProgress::commitSave(m_saveFilePath.str(), file.str(), error,
		explicitReset, ArchipelagoProgress::WriteHooks(), &destination))
	{
		DEBUG_LOG(("[Archipelago] Save not committed: %s", error.c_str()));
		return FALSE;
	}
	m_savedProgressSeedId = m_progressSeedId;
	m_savedProgressSlotName = m_progressSlotName;
	m_persistenceDirty = FALSE;

	exportBridgeState();
	DEBUG_LOG(("[Archipelago] Saved state to %s", m_saveFilePath.str()));
	return TRUE;
}

void ArchipelagoState::loadFromFile( void )
{
	if (m_saveFilePath.isEmpty())
		return;
	if (m_persistenceDirty && !saveToFile())
	{
		DEBUG_LOG(("[Archipelago] Reload deferred: uncommitted live progress retained"));
		return;
	}
	if (GetFileAttributesA(m_saveFilePath.str()) == INVALID_FILE_ATTRIBUTES)
	{
		const DWORD error = GetLastError();
		if (error == ERROR_FILE_NOT_FOUND || error == ERROR_PATH_NOT_FOUND)
			return;
	}

	ArchipelagoJson::JsonValue doc;
	std::string error;
	if (!ArchipelagoProgress::loadSave(m_saveFilePath.str(),
		ArchipelagoProgress::Identity(m_progressSeedId.str(), m_progressSlotName.str()), doc, error))
	{
		m_persistenceBlocked = TRUE;
		DEBUG_LOG(("[Archipelago] Save rejected without changing progress or file: %s", error.c_str()));
		return;
	}

	// Stage every collection before swapping any live state.
	APMissionEntry::Policy entryPolicy;std::set<AsciiString> missionEntries;
	if(!APMissionEntry::read(doc,entryPolicy,error)||!APMissionEntry::readEntries(doc,entryPolicy,missionEntries,error))return;
	std::set<AsciiString> units, buildings, groups, checks, medals;
	std::set<Int> generals, starters, locations, optionStarters;
	if (!ArchipelagoProgress::readVictoryMedals(doc, medals, error))
		return; // Already validated by loadSave; keep the entire live state on failure.
	std::set<AsciiString> promotions;
	std::string promotionMode;
	if (!APPromotionPolicy::readSaved(doc, promotions, promotionMode, error)) return;
	std::set<AsciiString> upgrades;
	std::string upgradeMode;
	if (!APFreeUpgradePolicy::readSaved(doc, upgrades, upgradeMode, error)) return;
	APMoneyPolicy::Policy moneyPolicy; std::set<int> moneyIds;
	if(!APMoneyPolicy::saved(doc,moneyPolicy,moneyIds,error)) return;
	APIndividualUnits::Policy unitPolicy;std::set<AsciiString> unitItems;
	if(!APIndividualUnits::read(doc,unitPolicy,error) || !APIndividualUnits::saved(doc,unitPolicy,unitItems,error)) return;
	APSupplyEconomy::Policy supplyPolicy;std::set<int> supplyYield,supplyReserve;
    if(!APSupplyEconomy::read(doc,supplyPolicy,error)||!APSupplyEconomy::saved(doc,supplyPolicy,supplyYield,supplyReserve,error))return;
    if((m_supplyPolicy.enabled()&&m_supplyPolicy.id!=supplyPolicy.id)
        ||!std::includes(supplyYield.begin(),supplyYield.end(),m_receivedSupplyYield.begin(),m_receivedSupplyYield.end())
        ||!std::includes(supplyReserve.begin(),supplyReserve.end(),m_receivedSupplyReserve.begin(),m_receivedSupplyReserve.end())){m_persistenceBlocked=TRUE;return;}
	APWorkRewards::Policy workPolicy;std::set<int> productionIds,repairIds;
	if(!APWorkRewards::read(doc,workPolicy,error) || !APWorkRewards::saved(doc,workPolicy,productionIds,repairIds,error))return;
	APUnitSupport::Policy supportPolicy;std::set<int> supportIds[4];
	if(!APUnitSupport::read(doc,supportPolicy,error)||!APUnitSupport::saved(doc,supportPolicy,supportIds,error))return;
	APSequentialTraps::Policy trapPolicy;APSequentialTraps::State traps;
	APReinforcements::Policy reinforcementPolicy;APReinforcements::State reinforcementState;
	if(!APReinforcements::read(doc,reinforcementPolicy,error)||!APReinforcements::saved(doc,reinforcementPolicy,reinforcementState,error)
		||(m_reinforcementPolicy.enabled()&&m_reinforcementPolicy.id!=reinforcementPolicy.id)){m_persistenceBlocked=TRUE;return;}
	for(const auto& receipt:m_receivedReinforcements){
		auto saved=reinforcementState.find(receipt.first);
		if(saved==reinforcementState.end()||saved->second!=receipt.second){m_persistenceBlocked=TRUE;return;}
	}
	if(!APSequentialTraps::read(doc,trapPolicy,error)||!APSequentialTraps::saved(doc,trapPolicy,
		ArchipelagoProgress::stringField(doc,"seedId"),ArchipelagoProgress::stringField(doc,"slotName"),traps,error))return;
	if(m_trapPolicy.enabled()&&m_trapPolicy.id!=trapPolicy.id){m_persistenceBlocked=TRUE;return;}
	if(m_trapPolicy.enabled()&&!APSequentialTraps::follows(m_traps,traps)){m_persistenceBlocked=TRUE;return;}
	if(m_supportPolicy.enabled()&&m_supportPolicy.id!=supportPolicy.id)
	{
		m_persistenceBlocked=TRUE;
		DEBUG_LOG(("[Archipelago] Saved discount/capture policy changed; existing ownership retained"));
		return;
	}
	APExpandedRewards::Policy expandedPolicy; std::set<int> expandedIds[3];
	if (!APExpandedRewards::read(doc, expandedPolicy, error) || !APExpandedRewards::saved(doc, expandedPolicy, expandedIds, error)) return;
	if (m_expandedRewardsPolicy.enabled() && m_expandedRewardsPolicy.id != expandedPolicy.id) { m_persistenceBlocked = TRUE; return; }
	for (Int i = 0; i < 3; ++i)
		if (!std::includes(expandedIds[i].begin(), expandedIds[i].end(), m_receivedExpandedSequences[i].begin(), m_receivedExpandedSequences[i].end()))
		{ m_persistenceBlocked = TRUE; return; }
	APFillerPolicy::Policy fillerPolicy; std::set<int> fillerCashIds, fillerXpIds;
	if (!APFillerPolicy::read(doc, fillerPolicy, error) || !APFillerPolicy::saved(doc, fillerPolicy, fillerCashIds, fillerXpIds, error)) return;
	if (m_fillerPolicy.enabled() && m_fillerPolicy.id != fillerPolicy.id) { m_persistenceBlocked = TRUE; return; }
	if (!std::includes(fillerCashIds.begin(), fillerCashIds.end(), m_receivedFillerCashSequences.begin(), m_receivedFillerCashSequences.end())
		|| !std::includes(fillerXpIds.begin(), fillerXpIds.end(), m_receivedFillerXpSequences.begin(), m_receivedFillerXpSequences.end()))
	{ m_persistenceBlocked = TRUE; return; }
	ArchipelagoProgress::stringSet(doc, "unlockedUnits", units);
	ArchipelagoProgress::stringSet(doc, "unlockedBuildings", buildings);
	ArchipelagoProgress::stringSet(doc, "unlockedGroupIds", groups);
	ArchipelagoProgress::stringSet(doc, "completedChecks", checks);
	ArchipelagoProgress::intSet(doc, "unlockedGenerals", generals);
	ArchipelagoProgress::intSet(doc, "startingGenerals", starters);
	ArchipelagoProgress::intSet(doc, "completedLocations", locations);
	const ArchipelagoJson::JsonValue& options = *doc.get("sessionOptions");
	ArchipelagoProgress::intSet(options, "starterGenerals", optionStarters);
	std::string captured = ArchipelagoProgress::jsonText(*doc.get("capturedBuildingState"));
	std::string supply = ArchipelagoProgress::jsonText(*doc.get("supplyPileState"));

	m_unlockedUnits.swap(units);
	m_unlockedBuildings.swap(buildings);
	m_unlockedGroupIds.swap(groups);
	m_completedChecks.swap(checks);
	m_receivedVictoryMedals.swap(medals);
	m_missionEntryPolicy=entryPolicy;m_receivedMissionEntries.swap(missionEntries);
	m_receivedPromotions.swap(promotions);
	m_receivedUpgrades.swap(upgrades);
	m_moneyPolicy=moneyPolicy; m_receivedMoneySequences.swap(moneyIds);
	m_unitPolicy=unitPolicy;m_receivedUnitItems.swap(unitItems);
	m_supplyPolicy=supplyPolicy;m_receivedSupplyYield.swap(supplyYield);m_receivedSupplyReserve.swap(supplyReserve);
	m_workPolicy=workPolicy;m_receivedProductionSequences.swap(productionIds);m_receivedRepairSequences.swap(repairIds);
	m_supportPolicy=supportPolicy;for(Int i=0;i<4;++i)m_receivedUnitSupport[i].swap(supportIds[i]);
	m_trapPolicy=trapPolicy;m_traps.swap(traps);m_trapLastFrame=m_trapPendingFrames=0;
	m_reinforcementPolicy=reinforcementPolicy;m_receivedReinforcements.swap(reinforcementState);
	m_expandedRewardsPolicy = expandedPolicy;
	for (Int i = 0; i < 3; ++i) m_receivedExpandedSequences[i].swap(expandedIds[i]);
	m_fillerPolicy = fillerPolicy;
	m_receivedFillerCashSequences.swap(fillerCashIds);
	m_receivedFillerXpSequences.swap(fillerXpIds);
	m_upgradeMode = upgradeMode.c_str();
	m_promotionMode = promotionMode.c_str();
	m_unlockedGenerals.swap(generals);
	m_startingGenerals.swap(starters);
	m_completedLocations.swap(locations);
	m_sessionOptionStarterGenerals.swap(optionStarters);
	parseCapturedBuildingStateJson(captured);
	m_supplyPileStateJson.swap(supply);
	m_progressSeedId = ArchipelagoProgress::stringField(doc, "seedId").c_str();
	m_progressSlotName = ArchipelagoProgress::stringField(doc, "slotName").c_str();
	m_usingImplicitDefaultStarter = m_progressSeedId.isEmpty() && m_progressSlotName.isEmpty()
		&& m_startingGenerals.size() == 1 && m_startingGenerals.count(GENERAL_USA_SUPERWEAPON) == 1
		&& m_unlockedGenerals == m_startingGenerals && !hasUnboundProgress();
	m_savedProgressSeedId = m_progressSeedId;
	m_savedProgressSlotName = m_progressSlotName;
	m_lastImportedSessionNonce = ArchipelagoProgress::stringField(doc, "lastImportedSessionNonce").c_str();
	m_lastAppliedReceivedItemSequence = ArchipelagoProgress::intField(doc, "lastAppliedReceivedItemSequence");
	m_localFallbackUnlockSeed = (UnsignedInt)doc.get("localFallbackUnlockSeed")->numberValue;
	m_localFallbackConsumedCount = ArchipelagoProgress::intField(doc, "localFallbackConsumedCount");
	m_startingCashBonus = ArchipelagoProgress::intField(options, "startingCashBonus");
	m_productionMultiplier = (Real)options.get("productionMultiplier")->numberValue;
	m_disableZoomLimit = options.get("disableZoomLimit")->boolValue;
	m_appliedMissionStartOptions = doc.get("missionStartOptionsApplied")->boolValue;
	m_pendingMissionStartOptions = FALSE;
	m_missionStartCashTarget = 0u;
	m_missionStartOptionsEarliestFrame = 0;
	m_missionStartOptionsLatestFrame = 0;
	m_lastImportedBridgeHash = 0; // Reload must replay receipts newer than this snapshot.
	m_persistenceBlocked = FALSE;
	m_persistenceDirty = FALSE;
	syncUnlockedGroupsFromCurrentState();
	refreshUnlockedTemplateCachesFromGroups();
	DEBUG_LOG(("[Archipelago] Loaded state from %s", m_saveFilePath.str()));
}

void ArchipelagoState::pingLocalBaseRadar( Int radarEventType, Real durationSec )
{
	if (!TheRadar || !ThePlayerList || !TheGameLogic)
		return;
	Player* local = ThePlayerList->getLocalPlayer();
	if (!local)
		return;
	Object* anchor = nullptr;
	for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
	{
		if (obj->getControllingPlayer() != local)
			continue;
		if (!obj->isKindOf(KINDOF_STRUCTURE) || obj->isEffectivelyDead())
			continue;
		if (obj->isKindOf(KINDOF_COMMANDCENTER))
		{
			anchor = obj;
			break;
		}
		if (!anchor)
			anchor = obj;
	}
	if (!anchor)
		return;
	Coord3D pos = *anchor->getPosition();
	TheRadar->createEvent(&pos, static_cast<RadarEventType>(radarEventType), durationSec);
}

void ArchipelagoState::playAPEvacue( Int evaMessage, Bool bypassThrottle )
{
	if (!TheEva)
		return;
	if (!m_evaCuesLoaded)
	{
		OptionPreferences prefs;
		m_evaCuesEnabled = prefs.getBool("ArchipelagoEvaCues", TRUE);
		m_evaCuesLoaded = TRUE;
	}
	if (!m_evaCuesEnabled)
		return;
	const UnsignedInt frame = TheGameLogic ? TheGameLogic->getFrame() : 0u;
	if (!bypassThrottle && m_lastEvaCueFrame != 0u && frame >= m_lastEvaCueFrame && (frame - m_lastEvaCueFrame) < (LOGICFRAMES_PER_SECOND * 3u))
		return;
	m_lastEvaCueFrame = frame;
	TheEva->setShouldPlay(static_cast<EvaMessage>(evaMessage));
}

void ArchipelagoState::notifyUnlock( const AsciiString &itemName, Bool isMedal )
{
	if (TheInGameUI)
	{
		UnicodeString tag;
		tag.set(isMedal ? L"[AP MEDAL]" : L"[AP ITEM]");
		UnicodeString msg;
		msg.format(L"%hs", itemName.str());
		TheInGameUI->showAPToast(isMedal ? InGameUI::AP_TOAST_MEDAL : InGameUI::AP_TOAST_ITEM, tag, msg, isMedal ? 5500u : 4500u);
	}
	pingLocalBaseRadar(RADAR_EVENT_UPGRADE, 4.5f);
	playAPEvacue(isMedal ? EVA_GeneralLevelUp : EVA_UpgradeComplete);
}

void ArchipelagoState::notifyFillerCrate( Bool isCash, Int totalAmount, Int crateCount )
{
	if (TheInGameUI)
	{
		UnicodeString tag;
		tag.set(L"[AP CRATE]");
		UnicodeString msg;
		if (isCash)
		{
			if (crateCount > 1)
				msg.format(L"+$%d Supply Drop (%dx)", totalAmount, crateCount);
			else
				msg.format(L"+$%d Supply Drop", totalAmount);
		}
		else
		{
			if (crateCount > 1)
				msg.format(L"+%d General XP (%dx)", totalAmount, crateCount);
			else
				msg.format(L"+%d General XP", totalAmount);
		}
		TheInGameUI->showAPToast(isCash ? InGameUI::AP_TOAST_FILLER_CASH : InGameUI::AP_TOAST_FILLER_XP, tag, msg, 4000u);
	}
	pingLocalBaseRadar(RADAR_EVENT_INFORMATION, 4.0f);
	playAPEvacue(EVA_BeaconDetected);
}

void ArchipelagoState::notifyTrapActivated( Int trapKind, Int durationSeconds, Int slowdownPercent )
{
	if (TheInGameUI)
	{
		UnicodeString tag;
		tag.set(L"[AP TRAP]");
		UnicodeString msg;
		if (trapKind == 0)
			msg.format(L"Production Delay (-%d%% for %ds)", slowdownPercent, durationSeconds);
		else
			msg.format(L"Radar Interference (%ds)", durationSeconds);
		TheInGameUI->showAPToast(trapKind == 0 ? InGameUI::AP_TOAST_TRAP_PROD : InGameUI::AP_TOAST_TRAP_RADAR, tag, msg, 6000u);
	}
	pingLocalBaseRadar(RADAR_EVENT_INFILTRATION, 6.0f);
	playAPEvacue(EVA_BuildingSabotaged);
}

void ArchipelagoState::dumpDebugState( void ) const
{
	AsciiString debugPath = m_bridgeDirectoryPath;
	if (debugPath.isEmpty() && TheGlobalData != NULL)
	{
		debugPath = TheGlobalData->getPath_UserData();
		debugPath.concat("Archipelago\\");
	}
	if (debugPath.isEmpty())
		debugPath = ".\\";

	if (TheFileSystem != NULL)
		TheFileSystem->createDirectory(debugPath);

	debugPath.concat("ArchipelagoUnlockState.json");
	std::ofstream file(debugPath.str());
	if (!file.is_open())
		return;

	file << "{\n";
	file << "  \"saveFilePath\": \"";
	escapeJsonString(file, m_saveFilePath.str());
	file << "\",\n";
	file << "  \"lastAppliedReceivedItemSequence\": " << m_lastAppliedReceivedItemSequence << ",\n";
	file << "  \"localFallbackUnlockSeed\": " << m_localFallbackUnlockSeed << ",\n";
	file << "  \"localFallbackConsumedCount\": " << m_localFallbackConsumedCount << ",\n";
	file << "  \"lastUnlockGroupId\": \"";
	escapeJsonString(file, m_lastUnlockGroupId.str());
	file << "\",\n";
	file << "  \"lastUnlockSource\": \"";
	escapeJsonString(file, m_lastUnlockSource.str());
	file << "\",\n";
	writeStringArray(file, "unlockedGroupIds", m_unlockedGroupIds, TRUE);
	writeStringArray(file, "unlockedUnits", m_unlockedUnits, TRUE);
	writeStringArray(file, "unlockedBuildings", m_unlockedBuildings, TRUE);
	writeStringArray(file, "completedChecks", m_completedChecks, TRUE);
	writeIntArray(file, "completedLocations", m_completedLocations, TRUE);
	writeFutureLocationStateArrays(file, m_capturedBuildingStateJson, m_supplyPileStateJson, TRUE);
	file << "  \"remainingItemPoolGroups\": " << countRemainingItemPoolGroups() << ",\n";
	file << "  \"groups\": [\n";
	if (TheUnlockRegistry != NULL)
	{
		for (Int debugGroupIndex = 0; debugGroupIndex < TheUnlockRegistry->getGroupCount(); ++debugGroupIndex)
		{
			const UnlockGroup *group = TheUnlockRegistry->getGroupAt(debugGroupIndex);
			if (group == NULL)
				continue;
			file << "    {\n";
			file << "      \"groupId\": \"";
			escapeJsonString(file, group->groupName.str());
			file << "\",\n";
			file << "      \"displayName\": \"";
			escapeJsonString(file, (group->displayName.isEmpty() ? group->groupName : group->displayName).str());
			file << "\",\n";
			file << "      \"itemPool\": " << (group->itemPool ? "true" : "false") << ",\n";
			file << "      \"unlocked\": " << (isGroupUnlocked(group->groupName) ? "true" : "false") << ",\n";
			file << "      \"memberCount\": " << static_cast<Int>(group->templates.size()) << "\n";
			file << "    }";
			if (debugGroupIndex + 1 < TheUnlockRegistry->getGroupCount())
				file << ",";
			file << "\n";
		}
	}
	file << "  ]\n";
	file << "}\n";
	file.close();
	DEBUG_LOG(("[Archipelago] Wrote debug state dump to %s", debugPath.str()));
}

AsciiString ArchipelagoState::getSaveFilePath( void ) const
{
	return m_saveFilePath;
}

AsciiString ArchipelagoState::getBridgeDirectoryPath( void ) const
{
	return m_bridgeDirectoryPath;
}

AsciiString ArchipelagoState::getBridgeInboundFilePath( void ) const
{
	return m_bridgeInboundFilePath;
}

AsciiString ArchipelagoState::getBridgeOutboundFilePath( void ) const
{
	return m_bridgeOutboundFilePath;
}

AsciiString ArchipelagoState::getRuntimeSpawnSource( void ) const
{
	if ( m_slotData.isLoaded() )
	{
		AsciiString source( "Seed-Slot-Data.json " );
		source.concat( m_slotData.getSlotDataHash() );
		return source;
	}
	if ( m_slotDataReferencePresent && m_slotDataLoadFailed )
	{
		AsciiString source( "slot-data rejected: " );
		source.concat( m_lastSlotDataError );
		return source;
	}
	return AsciiString( "UnlockableChecksDemo.ini fallback" );
}

void ArchipelagoState::initializeBridgePaths( void )
{
	if (TheGlobalData != NULL)
	{
		m_bridgeDirectoryPath = TheGlobalData->getPath_UserData();
		m_bridgeDirectoryPath.concat("Archipelago\\");
		m_bridgeInboundFilePath = m_bridgeDirectoryPath;
		m_bridgeInboundFilePath.concat("Bridge-Inbound.json");
		m_bridgeOutboundFilePath = m_bridgeDirectoryPath;
		m_bridgeOutboundFilePath.concat("Bridge-Outbound.json");

		if (TheFileSystem != NULL)
			TheFileSystem->createDirectory(m_bridgeDirectoryPath);
	}
	else
	{
		m_bridgeDirectoryPath = AsciiString::TheEmptyString;
		m_bridgeInboundFilePath = "Bridge-Inbound.json";
		m_bridgeOutboundFilePath = "Bridge-Outbound.json";
	}

	DEBUG_LOG(("[Archipelago] Bridge paths: dir=%s inbound=%s outbound=%s",
		m_bridgeDirectoryPath.str(),
		m_bridgeInboundFilePath.str(),
		m_bridgeOutboundFilePath.str()));
}

AsciiString ArchipelagoState::resolveSlotDataPath( const AsciiString &slotDataPath ) const
{
	if ( slotDataPath.isEmpty() )
		return AsciiString::TheEmptyString;

	std::string raw = slotDataPath.str();
	if ( raw.find( ':' ) != std::string::npos || raw.find( ".." ) != std::string::npos )
		return AsciiString::TheEmptyString;
	if ( raw != "Seed-Slot-Data.json" )
		return AsciiString::TheEmptyString;

	AsciiString resolved = m_bridgeDirectoryPath;
	if ( resolved.isEmpty() )
		return slotDataPath;
	resolved.concat( slotDataPath );
	return resolved;
}

void ArchipelagoState::refreshSlotDataFromInbound(
	const AsciiString &seedId,
	const AsciiString &slotName,
	const AsciiString &sessionNonce,
	Int slotDataVersion,
	const AsciiString &slotDataPath,
	const AsciiString &slotDataHash,
	Bool logChanges )
{
	const Bool hasReference = slotDataPath.isNotEmpty() || slotDataHash.isNotEmpty() || slotDataVersion != 0;
	if ( !hasReference )
	{
		if ( m_slotDataReferencePresent || m_slotData.isLoaded() )
			DEBUG_LOG( ( "[Archipelago] No slot-data reference in inbound; using demo fallback" ) );
		m_slotData.reset();
		m_slotDataReferencePresent = FALSE;
		m_slotDataLoadFailed = FALSE;
		m_lastSlotDataHash.clear();
		m_lastSlotDataSessionNonce.clear();
		m_lastSlotDataError.clear();
		return;
	}

	m_slotDataReferencePresent = TRUE;
	if ( m_slotData.isLoaded()
		&& m_lastSlotDataHash.compare( slotDataHash ) == 0
		&& m_lastSlotDataSessionNonce.compare( sessionNonce ) == 0 )
	{
		return;
	}

	const AsciiString resolvedPath = resolveSlotDataPath( slotDataPath );
	if ( resolvedPath.isEmpty() )
	{
		m_slotData.reset();
		m_slotDataLoadFailed = TRUE;
		m_lastSlotDataError = "invalid slotDataPath";
		DEBUG_LOG( ( "[Archipelago] Slot data rejected: invalid slotDataPath %s", slotDataPath.str() ) );
		return;
	}

	AsciiString error;
	ArchipelagoSlotData loaded;
	if ( !loaded.loadFromFile( resolvedPath, slotDataHash, slotDataVersion, seedId, slotName, sessionNonce, error ) )
	{
		m_slotData.reset();
		m_slotDataLoadFailed = TRUE;
		m_lastSlotDataHash = slotDataHash;
		m_lastSlotDataSessionNonce = sessionNonce;
		m_lastSlotDataError = error;
		DEBUG_LOG( ( "[Archipelago] Slot data rejected: %s", error.str() ) );
		return;
	}

	m_slotData = loaded;
	m_slotDataLoadFailed = FALSE;
	m_lastSlotDataHash = slotDataHash;
	m_lastSlotDataSessionNonce = sessionNonce;
	m_lastSlotDataError.clear();
	if ( logChanges )
	{
		DEBUG_LOG( ( "[Archipelago] Loaded verified slot data: seed=%s slot=%s maps=%d checks=%d hash=%s",
			m_slotData.getSeedId().str(),
			m_slotData.getSlotName().str(),
			m_slotData.getMapCount(),
			m_slotData.getRuntimeCheckCount(),
			m_slotData.getSlotDataHash().str() ) );
	}
}

Bool ArchipelagoState::mergeBridgeState(
	const std::set<AsciiString> &unlockedUnits,
	const std::set<AsciiString> &unlockedBuildings,
	const std::set<AsciiString> &unlockedGroupIds,
	const std::set<Int> &unlockedGenerals,
	const std::set<Int> &startingGenerals,
	const std::set<Int> &sessionStarterGenerals,
	const std::set<Int> &completedLocations,
	const std::set<AsciiString> &completedChecks,
	Int startingCashBonus,
	Real productionMultiplier,
	Bool disableZoomLimit,
	const AsciiString &sessionNonce )
{
	Bool changed = FALSE;

	for (std::set<AsciiString>::const_iterator unlockedUnitIt = unlockedUnits.begin(); unlockedUnitIt != unlockedUnits.end(); ++unlockedUnitIt)
	{
		const AsciiString resolved = resolveLegacyTemplateName(*unlockedUnitIt);
		if (isAlwaysUnlocked(resolved))
			continue;

		size_t before = m_unlockedUnits.size();
		expandUnlockAcrossFactionGenerals(resolved, FALSE, m_unlockedUnits);
		m_unlockedUnits.insert(*unlockedUnitIt);
		m_unlockedUnits.insert(resolved);
		if (m_unlockedUnits.size() != before)
			changed = TRUE;
	}

	for (std::set<AsciiString>::const_iterator unlockedBuildingIt = unlockedBuildings.begin(); unlockedBuildingIt != unlockedBuildings.end(); ++unlockedBuildingIt)
	{
		const AsciiString resolved = resolveLegacyTemplateName(*unlockedBuildingIt);
		if (isAlwaysUnlocked(resolved))
			continue;

		size_t before = m_unlockedBuildings.size();
		expandUnlockAcrossFactionGenerals(resolved, TRUE, m_unlockedBuildings);
		m_unlockedBuildings.insert(*unlockedBuildingIt);
		m_unlockedBuildings.insert(resolved);
		if (m_unlockedBuildings.size() != before)
			changed = TRUE;
	}

	for (std::set<AsciiString>::const_iterator unlockedGroupIdIt = unlockedGroupIds.begin(); unlockedGroupIdIt != unlockedGroupIds.end(); ++unlockedGroupIdIt)
	{
		const UnlockGroup *group = TheUnlockRegistry ? TheUnlockRegistry->findGroupByName(*unlockedGroupIdIt) : NULL;
		if (group == NULL)
			continue;
		size_t beforeGroups = m_unlockedGroupIds.size();
		m_unlockedGroupIds.insert(group->groupName);
		applyGroupMembers(group);
		if (m_unlockedGroupIds.size() != beforeGroups)
			changed = TRUE;
	}

	for (std::set<Int>::const_iterator unlockedGeneralIt = unlockedGenerals.begin(); unlockedGeneralIt != unlockedGenerals.end(); ++unlockedGeneralIt)
	{
		if (m_unlockedGenerals.insert(*unlockedGeneralIt).second)
			changed = TRUE;
	}

	for (std::set<Int>::const_iterator startingGeneralIt = startingGenerals.begin(); startingGeneralIt != startingGenerals.end(); ++startingGeneralIt)
	{
		if (m_startingGenerals.insert(*startingGeneralIt).second)
			changed = TRUE;
		if (m_unlockedGenerals.insert(*startingGeneralIt).second)
			changed = TRUE;
	}

	if (m_sessionOptionStarterGenerals != sessionStarterGenerals)
	{
		m_sessionOptionStarterGenerals = sessionStarterGenerals;
		changed = TRUE;
	}

	for (std::set<Int>::const_iterator starterGeneralIt = m_sessionOptionStarterGenerals.begin(); starterGeneralIt != m_sessionOptionStarterGenerals.end(); ++starterGeneralIt)
	{
		if (m_startingGenerals.insert(*starterGeneralIt).second)
			changed = TRUE;
		if (m_unlockedGenerals.insert(*starterGeneralIt).second)
			changed = TRUE;
	}

	for (std::set<Int>::const_iterator completedLocationIt = completedLocations.begin(); completedLocationIt != completedLocations.end(); ++completedLocationIt)
	{
		if (m_completedLocations.insert(*completedLocationIt).second)
			changed = TRUE;
	}

	for (std::set<AsciiString>::const_iterator completedCheckIt = completedChecks.begin(); completedCheckIt != completedChecks.end(); ++completedCheckIt)
	{
		if (m_completedChecks.insert(*completedCheckIt).second)
			changed = TRUE;
	}

	size_t groupsBeforeSync = m_unlockedGroupIds.size();
	syncUnlockedGroupsFromCurrentState();
	if (m_unlockedGroupIds.size() != groupsBeforeSync)
		changed = TRUE;

	if (sessionNonce.isNotEmpty() && m_lastImportedSessionNonce.compare(sessionNonce) != 0)
	{
		m_lastImportedSessionNonce = sessionNonce;
		changed = TRUE;
	}

	Bool shouldRearmMissionStartOptions = FALSE;
	if (m_startingCashBonus != startingCashBonus)
	{
		m_startingCashBonus = startingCashBonus;
		changed = TRUE;
		shouldRearmMissionStartOptions = (startingCashBonus > 0);
	}

	if (shouldRearmMissionStartOptions)
	{
		m_appliedMissionStartOptions = FALSE;
		m_pendingMissionStartOptions = TRUE;
		m_missionStartCashTarget = 0u;
		m_missionStartOptionsEarliestFrame = TheGameLogic != NULL
			? TheGameLogic->getFrame()
			: 0u;
		m_missionStartOptionsLatestFrame = m_missionStartOptionsEarliestFrame + (UnsignedInt)(LOGICFRAMES_PER_SECOND * 90);
		changed = TRUE;
	}

	Real normalizedProductionMultiplier = productionMultiplier > 0.0f ? productionMultiplier : 1.0f;
	if (m_productionMultiplier != normalizedProductionMultiplier)
	{
		m_productionMultiplier = normalizedProductionMultiplier;
		changed = TRUE;
	}

	if (m_disableZoomLimit != disableZoomLimit)
	{
		m_disableZoomLimit = disableZoomLimit;
		changed = TRUE;
	}

	return changed;
}

Bool ArchipelagoState::hasUnboundProgress( void ) const
{
	if(m_missionEntryPolicy.enabled()||!m_receivedMissionEntries.empty())return TRUE;
	if(m_expandedRewardsPolicy.enabled()||m_fillerPolicy.enabled()||!m_capturedBuildingState.empty())return TRUE;
	if(m_supportPolicy.enabled())return TRUE;
	if(m_trapPolicy.enabled()||m_reinforcementPolicy.enabled())return TRUE;
	if(m_workPolicy.enabled())return TRUE;
	if (m_unitPolicy.enabled() || !m_receivedUnitItems.empty() || !m_receivedUpgrades.empty() || !m_receivedPromotions.empty() || !m_receivedVictoryMedals.empty() || !m_completedChecks.empty() || !m_completedLocations.empty() || m_lastAppliedReceivedItemSequence >= 0
		|| m_lastImportedSessionNonce.isNotEmpty() || m_startingCashBonus != 0 || m_productionMultiplier != 1.0f
		|| m_disableZoomLimit || !m_sessionOptionStarterGenerals.empty() || m_localFallbackConsumedCount != 0)
		return TRUE;
	// Registry-derived baseline unlocks do not constitute progress from another seed.
	for (std::set<AsciiString>::const_iterator it = m_unlockedUnits.begin(); it != m_unlockedUnits.end(); ++it)
		if (!isAlwaysUnlocked(*it)) return TRUE;
	for (std::set<AsciiString>::const_iterator it = m_unlockedBuildings.begin(); it != m_unlockedBuildings.end(); ++it)
		if (!isAlwaysUnlocked(*it)) return TRUE;
	for (std::set<AsciiString>::const_iterator it = m_unlockedGroupIds.begin(); it != m_unlockedGroupIds.end(); ++it)
	{
		const UnlockGroup* group = TheUnlockRegistry ? TheUnlockRegistry->findGroupByName(*it) : NULL;
		if (group == NULL || group->templates.empty()) return TRUE;
		for (std::vector<AsciiString>::const_iterator member = group->templates.begin(); member != group->templates.end(); ++member)
			if (!isAlwaysUnlocked(*member)) return TRUE;
	}
	for (std::set<Int>::const_iterator it = m_unlockedGenerals.begin(); it != m_unlockedGenerals.end(); ++it)
		if (m_startingGenerals.find(*it) == m_startingGenerals.end()) return TRUE;
	return FALSE;
}

void ArchipelagoState::importBridgeState( Bool logChanges )
{
	if (m_persistenceBlocked || m_bridgeInboundFilePath.isEmpty())
		return;
	std::ifstream file(m_bridgeInboundFilePath.str(), std::ios::binary);
	if (!file.is_open())
		return;
	const std::string content = readTextFile(file);
	if (file.bad() || content.empty())
		return;
	const UnsignedInt hash = hashBridgeContent(content);
	if (hash == m_lastImportedBridgeHash && !m_persistenceDirty && !m_slotDataLoadFailed)
		return;

	ArchipelagoJson::JsonValue doc;
	std::vector<ArchipelagoProgress::Receipt> receipts;
	std::string error;
	if (!ArchipelagoProgress::parseInbound(content, doc, receipts, error))
	{
		DEBUG_LOG(("[Archipelago] Inbound rejected before mutation: %s", error.c_str()));
		return;
	}
	const ArchipelagoProgress::Identity incoming(
		ArchipelagoProgress::stringField(doc, "seedId"), ArchipelagoProgress::stringField(doc, "slotName"));
	const ArchipelagoProgress::Identity current(m_progressSeedId.str(), m_progressSlotName.str());
	APMissionEntry::Policy entryPolicy;
	if(!APMissionEntry::read(doc,entryPolicy,error))return;
	if(current.bound() && !(entryPolicy==m_missionEntryPolicy))return;
	if (!ArchipelagoProgress::admitIdentity(current, incoming, hasUnboundProgress(), error))
	{
		DEBUG_LOG(("[Archipelago] Inbound identity refused: %s", error.c_str()));
		return;
	}
	const Bool freshImplicitStarter = !current.bound() && m_usingImplicitDefaultStarter && !hasUnboundProgress();
	if (doc.get("seedStarterGenerals"))
	{
		std::set<Int> selected;
		ArchipelagoProgress::intSet(doc, "seedStarterGenerals", selected);
		if (!(entryPolicy.enabled() && !current.bound()) && !freshImplicitStarter
			&& !ArchipelagoProgress::admitSeedStarters(m_startingGenerals, entryPolicy.enabled() && current.bound() ? m_startingGenerals : m_unlockedGenerals, selected, current.bound(), error))
		{
			DEBUG_LOG(("[Archipelago] Seed starters refused without merging progress: %s", error.c_str()));
			return;
		}
	}

	const AsciiString nonce(ArchipelagoProgress::stringField(doc, "sessionNonce").c_str());
	refreshSlotDataFromInbound(incoming.seed.c_str(), incoming.slot.c_str(), nonce,
		ArchipelagoProgress::intField(doc, "slotDataVersion"),
		ArchipelagoProgress::stringField(doc, "slotDataPath").c_str(),
		ArchipelagoProgress::stringField(doc, "slotDataHash").c_str(), logChanges);
	if (m_slotDataReferencePresent && m_slotDataLoadFailed)
		return;
	if(!(entryPolicy==m_slotData.getMissionEntryPolicy()))return;
	const std::string promotionMode = m_slotData.getPromotionMode();
	const std::string upgradeMode = m_slotData.hasFreeUpgrades() ? m_slotData.getUpgradeMode() : "legacy";
	if ((doc.get("upgradeMode") ? ArchipelagoProgress::stringField(doc, "upgradeMode") : "legacy") != upgradeMode
		|| (current.bound() && m_upgradeMode != upgradeMode.c_str()))
	{
		m_slotDataLoadFailed = TRUE;
		m_lastSlotDataError = "Upgrade delivery changed or differs from admitted seed data";
		m_slotData.reset();
		return;
	}
	const auto* inboundMode = doc.get("promotionMode");
	if ((inboundMode && inboundMode->stringValue != promotionMode)
		|| (current.bound() && m_promotionMode != promotionMode.c_str()))
	{
		m_slotDataLoadFailed = TRUE;
		m_lastSlotDataError = "Promotion mode changed or differs from admitted seed data";
		m_slotData.reset(); // Corrected inbound must revalidate instead of staying in a cached failure.
		return;
	}
	std::set<Int> selectedPromotions;
	APMoneyPolicy::Policy incomingMoney;
	if(!APMoneyPolicy::read(doc,incomingMoney,error) || incomingMoney.id!=m_slotData.getMoneyPolicy().id
		|| (current.bound() && m_moneyPolicy.id!=incomingMoney.id))
	{DEBUG_LOG(("[Archipelago] Money policy replacement or mismatch refused"));return;}
	APIndividualUnits::Policy incomingUnits;
	if(!APIndividualUnits::read(doc,incomingUnits,error) || incomingUnits.id!=m_slotData.getUnitPolicy().id
		|| (current.bound() && m_unitPolicy.id!=incomingUnits.id))
	{DEBUG_LOG(("[Archipelago] Individual-unit policy replacement or mismatch refused"));return;}
	APSupplyEconomy::Policy incomingSupply;
    if(!APSupplyEconomy::read(doc,incomingSupply,error)||incomingSupply.id!=m_slotData.getSupplyPolicy().id
        ||(current.bound()&&m_supplyPolicy.id!=incomingSupply.id)){DEBUG_LOG(("[Archipelago] Supply policy mismatch refused"));return;}
	APWorkRewards::Policy incomingWork;
	if(!APWorkRewards::read(doc,incomingWork,error) || incomingWork.id!=m_slotData.getWorkPolicy().id
		|| (current.bound() && m_workPolicy.id!=incomingWork.id))
	{DEBUG_LOG(("[Archipelago] Work reward policy replacement or mismatch refused"));return;}
	APUnitSupport::Policy incomingSupport;
	if(!APUnitSupport::read(doc,incomingSupport,error)||incomingSupport.id!=m_slotData.getSupportPolicy().id
		|| (current.bound()&&m_supportPolicy.id!=incomingSupport.id))
	{DEBUG_LOG(("[Archipelago] Discount/capture policy replacement or mismatch refused"));return;}
	APSequentialTraps::Policy incomingTraps;
	APReinforcements::Policy incomingReinforcements;
	if(!APReinforcements::read(doc,incomingReinforcements,error)||incomingReinforcements.id!=m_slotData.getReinforcementPolicy().id
		||(current.bound()&&m_reinforcementPolicy.id!=incomingReinforcements.id))
	{DEBUG_LOG(("[Archipelago] Reinforcement policy replacement or mismatch refused"));return;}
	if(!APSequentialTraps::read(doc,incomingTraps,error)||incomingTraps.id!=m_slotData.getTrapPolicy().id
		|| (current.bound()&&m_trapPolicy.id!=incomingTraps.id))
	{DEBUG_LOG(("[Archipelago] Trap policy replacement or mismatch refused"));return;}
	APExpandedRewards::Policy incomingExpanded;
	if(!APExpandedRewards::read(doc,incomingExpanded,error)||incomingExpanded.id!=m_slotData.getExpandedRewardsPolicy().id
		|| (current.bound()&&m_expandedRewardsPolicy.id!=incomingExpanded.id))
	{DEBUG_LOG(("[Archipelago] Expanded rewards policy replacement or mismatch refused"));return;}
	APFillerPolicy::Policy incomingFiller;
	if(!APFillerPolicy::read(doc,incomingFiller,error)||incomingFiller.id!=m_slotData.getFillerPolicy().id
		|| (current.bound()&&m_fillerPolicy.id!=incomingFiller.id))
	{DEBUG_LOG(("[Archipelago] Filler policy replacement or mismatch refused"));return;}
	ArchipelagoProgress::intSet(doc, "startingGenerals", selectedPromotions);
	if(entryPolicy.enabled())selectedPromotions=entryPolicy.enabledGenerals;
	for (const auto& receipt : receipts)
		if (receipt.kind == "grant_upgrade")
		{
			if(APRosterPolicy::modern(upgradeMode)) {
				const auto* row=APRosterPolicy::receipt(upgradeMode,receipt.groupId);
				bool allowed=false;for(const auto& e:APRosterCatalog::Upgrades)if(e.key==receipt.groupId&&m_slotData.isSelectedStarterGeneral(e.general))allowed=true;
				if(!row||!allowed){m_slotDataLoadFailed=TRUE;m_slotData.reset();return;}
				continue;
			}
			Bool allowed = FALSE;
			for (Int general : selectedPromotions)
				allowed |= m_slotData.isSelectedStarterGeneral(general) && APFreeUpgradeRegistry::allowed(receipt.groupId, general);
			if (!APFreeUpgradePolicy::accepts(upgradeMode, APFreeUpgradeRegistry::find(receipt.groupId)) || !allowed)
			{ DEBUG_LOG(("[Archipelago] Free upgrade receipt refused for seed/general")); return; }
		}
	for (const auto& receipt : receipts)
		if (receipt.kind == "grant_promotion")
		{
			const auto* entry = APPromotionRegistry::find(receipt.groupId);
			if (!m_slotData.hasShuffledPromotions() || !APPromotionPolicy::accepts(promotionMode, entry) || !selectedPromotions.count(entry->general)
				|| !m_slotData.isSelectedStarterGeneral(entry->general))
			{ DEBUG_LOG(("[Archipelago] Promotion receipt refused for this seed/general")); return; }
		}

	std::set<AsciiString> units, buildings, groups, checks, medals;
	std::set<Int> generals, starters, locations, optionStarters;
	if (!ArchipelagoProgress::readVictoryMedals(doc, medals, error))
		return; // Parse/admission completed before any medal grant.
	ArchipelagoProgress::stringSet(doc, "unlockedUnits", units);
	ArchipelagoProgress::stringSet(doc, "unlockedBuildings", buildings);
	ArchipelagoProgress::stringSet(doc, "unlockedGroupIds", groups);
	ArchipelagoProgress::stringSet(doc, "completedChecks", checks);
	ArchipelagoProgress::intSet(doc, "unlockedGenerals", generals);
	ArchipelagoProgress::intSet(doc, "startingGenerals", starters);
	ArchipelagoProgress::intSet(doc, "completedLocations", locations);
	const ArchipelagoJson::JsonValue& options = *doc.get("sessionOptions");
	ArchipelagoProgress::intSet(options, "starterGenerals", optionStarters);

	Bool changed = !current.bound();
#if defined(ARCHIPELAGO_ENABLE_TEST_FIXTURE)
	const bool wasAlreadyBound = current.bound();
	std::set<AsciiString> previousUnlockedGroups = m_unlockedGroupIds;
	if (TheUnlockRegistry != NULL)
	{
		for (Int gi = 0; gi < TheUnlockRegistry->getGroupCount(); ++gi)
		{
			const UnlockGroup* grp = TheUnlockRegistry->getGroupAt(gi);
			if (grp != NULL && isGroupSatisfied(grp))
				previousUnlockedGroups.insert(grp->groupName);
		}
	}
	const size_t previousUnlockedUnitsCount = m_unlockedUnits.size();
	const size_t previousUnlockedBuildingsCount = m_unlockedBuildings.size();
	const size_t previousPromotionsCount = m_receivedPromotions.size();
	const size_t previousUpgradesCount = m_receivedUpgrades.size();
	const size_t previousUnitItemsCount = m_receivedUnitItems.size();
	const size_t preMergeGeneralsCount = m_unlockedGenerals.size();
#endif
	// A genuinely fresh entry-aware profile replaces only registry defaults.
	// admitIdentity above has already refused any unbound earned progress.
	if((entryPolicy.enabled() || freshImplicitStarter) && !current.bound()){m_startingGenerals.clear();m_unlockedGenerals.clear();}
	m_usingImplicitDefaultStarter = FALSE;
	m_progressSeedId = incoming.seed.c_str();
	m_progressSlotName = incoming.slot.c_str();
	m_missionEntryPolicy=entryPolicy;
	if(entryPolicy.enabled())
	{
		for(const auto& pr : entryPolicy.startingPairs)
			m_receivedMissionEntries.insert(APMissionEntry::entryKey(entryPolicy,pr.general,pr.opponent).c_str());
	}
	m_promotionMode = promotionMode.c_str();
	m_upgradeMode = upgradeMode.c_str();
	const Int previousWatermark = m_lastAppliedReceivedItemSequence;
	const std::set<AsciiString> previousMedals = m_receivedVictoryMedals;
	m_moneyPolicy=incomingMoney;
	m_unitPolicy=incomingUnits;
	m_supplyPolicy=incomingSupply;
	m_workPolicy=incomingWork;
	m_supportPolicy=incomingSupport;
	m_trapPolicy=incomingTraps;
	m_reinforcementPolicy=incomingReinforcements;
	m_expandedRewardsPolicy=incomingExpanded;
	m_fillerPolicy=incomingFiller;
	// Commit the granted groups and their cursor in one snapshot, not in nested saves.
	m_deferPersistence = TRUE;
	changed |= mergeBridgeState(units, buildings, groups, entryPolicy.enabled()?starters:generals, starters, optionStarters,
		locations, checks, ArchipelagoProgress::intField(options, "startingCashBonus"),
		(Real)options.get("productionMultiplier")->numberValue, options.get("disableZoomLimit")->boolValue, nonce);
	// AP item ownership is monotonic within the admitted seed. Old bridge files
	// may omit the field; mission/check completions never grant these items.
	for (std::set<AsciiString>::const_iterator it = medals.begin(); it != medals.end(); ++it)
		changed |= m_receivedVictoryMedals.insert(*it).second;
#if defined(ARCHIPELAGO_ENABLE_TEST_FIXTURE)
	const size_t preReceiptGeneralsCount = m_unlockedGenerals.size();
	const size_t preReceiptEntriesCount = m_receivedMissionEntries.size();
	const size_t preReceiptExpandedCount = m_receivedExpandedSequences[0].size() + m_receivedExpandedSequences[1].size() + m_receivedExpandedSequences[2].size();
	const size_t preReceiptFillerCount = m_receivedFillerCashSequences.size() + m_receivedFillerXpSequences.size();
#endif
	const bool appliedAll = ArchipelagoProgress::applyReceipts(receipts, m_lastAppliedReceivedItemSequence,
		[this](const std::string& groupId) {
			const UnlockItemOutcome result = applyUnlockGroupById(groupId.c_str(), "bridge-received-item", FALSE);
			return result.result == UNLOCK_ITEM_UNLOCKED || result.result == UNLOCK_ITEM_ALREADY_UNLOCKED;
		}, [this](const std::string& key) {
			m_receivedPromotions.insert(AsciiString(key.c_str()));
			return true; // Entitlement and cursor commit together before player science changes.
		}, [this](const std::string& key) {
			m_receivedUpgrades.insert(AsciiString(key.c_str()));
			return true; // Save this entitlement before native upgrade completion.
		}, [this](const ArchipelagoProgress::Receipt& receipt) {
			if(!m_moneyPolicy.enabled() || receipt.groupId!="starting_money") return false;
			m_receivedMoneySequences.insert(receipt.sequence); return true;
		}, [this](const std::string& key) {
			if(!APIndividualUnits::available(m_unitPolicy,key,[this](int g){return m_slotData.isSelectedStarterGeneral(g);})) return false;
			m_receivedUnitItems.insert(AsciiString(key.c_str())); return true;
		}, [this](const ArchipelagoProgress::Receipt& receipt) {
			const auto* family=APWorkRewards::family(m_workPolicy,receipt.groupId);
			if(!m_workPolicy.enabled() || !family || !family->enabled)return false;
			(receipt.groupId=="production"?m_receivedProductionSequences:m_receivedRepairSequences).insert(receipt.sequence);
			return true;
		}, [this](const ArchipelagoProgress::Receipt& receipt) {
			Int i=APUnitSupport::index(receipt.groupId);
			if(!m_supportPolicy.enabled()||i<0||!m_supportPolicy.families[i].enabled)return false;
			m_receivedUnitSupport[i].insert(receipt.sequence);return true;
		}, [this](const ArchipelagoProgress::Receipt& receipt) {
			return APSequentialTraps::receive(m_trapPolicy,m_traps,m_progressSeedId.str(),m_progressSlotName.str(),receipt.sequence,receipt.groupId);
		}, [this](const ArchipelagoProgress::Receipt& receipt) {
			return APReinforcements::receive(m_reinforcementPolicy,m_receivedReinforcements,receipt.sequence,receipt.groupId);
		}, [this](const ArchipelagoProgress::Receipt& receipt) {
			if(APMissionEntry::itemId(m_missionEntryPolicy,receipt.kind,receipt.groupId)<0)return false;
			if(receipt.kind=="unlock_general")m_unlockedGenerals.insert(APMissionEntry::generalIndex(receipt.groupId));
			else m_receivedMissionEntries.insert(receipt.groupId.c_str());
			return true;
		}, [this](const ArchipelagoProgress::Receipt& receipt) {
            return APSupplyEconomy::receive(m_supplyPolicy,m_receivedSupplyYield,m_receivedSupplyReserve,receipt.sequence,receipt.groupId);
        }, [this](const ArchipelagoProgress::Receipt& receipt) {
			const int idx = APExpandedRewards::index(receipt.groupId);
			if(!m_expandedRewardsPolicy.enabled()||idx<0||!m_expandedRewardsPolicy.families[idx].enabled)return false;
			m_receivedExpandedSequences[idx].insert(receipt.sequence); return true;
		}, [this](const ArchipelagoProgress::Receipt& receipt) {
			if(!m_fillerPolicy.enabled())return false;
			if(receipt.groupId=="cash_crate"){m_receivedFillerCashSequences.insert(receipt.sequence);return true;}
			if(receipt.groupId=="xp_crate"){m_receivedFillerXpSequences.insert(receipt.sequence);return true;}
			return false;
		}, error);
	m_deferPersistence = FALSE;
	changed |= previousWatermark != m_lastAppliedReceivedItemSequence;
	if (!appliedAll)
		DEBUG_LOG(("[Archipelago] Inbound receipt retained for retry: %s", error.c_str()));
	if ((changed || m_persistenceDirty) && !saveToFile())
		return;
	// Announce only committed new receipts, not every bridge poll or save reload.
	const ArchipelagoJson::JsonValue* received = doc.get("receivedItems");
	if (received && received->type == ArchipelagoJson::JsonValue::JSON_ARRAY)
		for (size_t i = 0; i < received->arrayValue.size(); ++i)
		{
			const ArchipelagoJson::JsonValue& item = received->arrayValue[i];
			const Int sequence = ArchipelagoProgress::intField(item, "sequence");
			if (sequence <= previousWatermark || sequence > m_lastAppliedReceivedItemSequence) continue;
			// Older typed receipts need not contain display metadata. Ownership was
			// validated above; a missing optional label must never crash delivery.
			// Skip filler & trap receipts here: fillers announce coalesced on delivery in
			// reconcileFillerRewards(), and traps announce on activation in updateSequentialTraps()
			// to avoid duplicate spam or spoiling hidden sequential trap timers.
			const std::string kind = ArchipelagoProgress::isString(item.get("kind"))
				? ArchipelagoProgress::stringField(item, "kind") : "";
			if (kind == "filler" || kind == "trap") continue;
			const std::string name = ArchipelagoProgress::isString(item.get("itemName"))
				? ArchipelagoProgress::stringField(item, "itemName") : "";
			if (!name.empty()) notifyUnlock(name.c_str(), FALSE);
		}
	for (std::set<AsciiString>::const_iterator it = m_receivedVictoryMedals.begin(); it != m_receivedVictoryMedals.end(); ++it)
		if (previousMedals.find(*it) == previousMedals.end())
		{
			const char* label = it->str();
			if (it->compareNoCase("air_force") == 0) label = "Air Force";
			else if (it->compareNoCase("laser") == 0) label = "Laser";
			else if (it->compareNoCase("superweapon") == 0) label = "Superweapons";
			else if (it->compareNoCase("tank") == 0) label = "Tank";
			else if (it->compareNoCase("nuke") == 0) label = "Nuke";
			else if (it->compareNoCase("stealth") == 0) label = "Stealth";
			else if (it->compareNoCase("toxin") == 0) label = "Toxin";
			else if (it->compareNoCase("boss") == 0) label = "Boss";
			AsciiString notice;
			notice.format("%s Medal", label);
			notifyUnlock(notice, TRUE);
		}
	// Fire one-time Final Boss Unlocked celebration when crossing medalsRequired threshold.
	const Int medalsReq = getMedalsRequiredForBoss();
	const Bool bossNowUnlocked = ArchipelagoProgress::hasAllVictoryMedals(m_receivedVictoryMedals, medalsReq);
	if (bossNowUnlocked && !m_bossUnlockAnnounced)
	{
		m_bossUnlockAnnounced = TRUE;
		if (TheInGameUI)
		{
			UnicodeString tag;
			tag.set(L"[FINAL BOSS UNLOCKED]");
			UnicodeString msg;
			msg.format(L"General Leang's Citadel is now open! (%d/%d Medals)", (Int)m_receivedVictoryMedals.size(), medalsReq);
			TheInGameUI->showAPToast(InGameUI::AP_TOAST_BOSS_UNLOCK, tag, msg, 7000u);
		}
		pingLocalBaseRadar(RADAR_EVENT_INFORMATION, 6.0f);
		playAPEvacue(EVA_GeneralLevelUp, TRUE);
	}
	if (appliedAll)
		m_lastImportedBridgeHash = hash;
	reconcileStartingMoney(); // Only reached after the actual progress writer succeeds.
	if (changed)
	{
		reconcilePromotions();
		reconcileFreeUpgrades();
		if (TheControlBar)
			TheControlBar->markUIDirty();
#if defined(ARCHIPELAGO_ENABLE_TEST_FIXTURE)
		if (TheAPTestFixture != NULL && TheAPTestFixture->isActive())
		{
			std::vector<AsciiString> newlyUnlocked;
			for (std::set<AsciiString>::const_iterator git = m_unlockedGroupIds.begin(); git != m_unlockedGroupIds.end(); ++git)
			{
				if (previousUnlockedGroups.find(*git) == previousUnlockedGroups.end())
					newlyUnlocked.push_back(*git);
			}
			const size_t postReceiptExpandedCount = m_receivedExpandedSequences[0].size() + m_receivedExpandedSequences[1].size() + m_receivedExpandedSequences[2].size();
			const size_t postReceiptFillerCount = m_receivedFillerCashSequences.size() + m_receivedFillerXpSequences.size();
			const bool deliveredUnlock = !newlyUnlocked.empty()
				|| (m_unlockedUnits.size() > previousUnlockedUnitsCount)
				|| (m_unlockedBuildings.size() > previousUnlockedBuildingsCount)
				|| (m_receivedPromotions.size() > previousPromotionsCount)
				|| (m_receivedUpgrades.size() > previousUpgradesCount)
				|| (m_receivedUnitItems.size() > previousUnitItemsCount)
				|| (m_receivedVictoryMedals.size() > previousMedals.size())
				|| (m_unlockedGenerals.size() > preReceiptGeneralsCount)
				|| (m_receivedMissionEntries.size() > preReceiptEntriesCount)
				|| (postReceiptExpandedCount > preReceiptExpandedCount)
				|| (postReceiptFillerCount > preReceiptFillerCount)
				|| (wasAlreadyBound && m_unlockedGenerals.size() > preMergeGeneralsCount);
			if (deliveredUnlock)
			{
				TheAPTestFixture->onBridgeStateImported(previousWatermark, m_lastAppliedReceivedItemSequence, newlyUnlocked);
			}
		}
#endif
	}
	if (changed && logChanges)
		DEBUG_LOG(("[Archipelago] Imported bridge state from %s", m_bridgeInboundFilePath.str()));
}

Bool ArchipelagoState::canEnterChallengeMap( const AsciiString& mapPath ) const
{
	const std::string leaf = APMapNames::leafFromPath(mapPath.str());
	if(m_slotDataReferencePresent&&(m_slotDataLoadFailed||m_persistenceBlocked||m_persistenceDirty)) {
		for(const char* key:{"air_force","laser","superweapon","tank","nuke","stealth","toxin","boss"})
			if(APMapNames::matches(key,leaf.c_str()))return FALSE;
	}
	if(m_slotData.getMissionEntryPolicy().enabled()&&!m_missionEntryPolicy.enabled())return FALSE;
	if(m_missionEntryPolicy.enabled()) {
		const APMissionEntry::Policy& policy=m_missionEntryPolicy;
		for(int general:policy.enabledGenerals)if(canEnterChallengeMapAsGeneral(mapPath,general))return TRUE;
		// Unknown/non-Challenge maps are not AP mission entries.
		for(const char* key:{"air_force","laser","superweapon","tank","nuke","stealth","toxin","boss"})
			if(APMapNames::matches(key,leaf.c_str()))return FALSE;
		return TRUE;
	}
	if (!APMapNames::matches("boss", leaf.c_str()))
		return TRUE;
	if (m_persistenceBlocked || m_persistenceDirty || m_slotDataLoadFailed)
		return FALSE;
	// Leave ordinary, unbound retail play alone. A bound AP profile cannot fall
	// back to retail admission when its bridge or slot-data file is unavailable.
	if (!m_slotDataReferencePresent && m_progressSeedId.isEmpty() && m_progressSlotName.isEmpty()
		&& m_receivedVictoryMedals.empty())
		return TRUE;
	if (!m_slotData.isLoaded() || m_progressSeedId.isEmpty() || m_progressSlotName.isEmpty()
		|| m_slotData.getSeedId() != m_progressSeedId || m_slotData.getSlotName() != m_progressSlotName)
		return FALSE;
	const ArchipelagoSlotMap* boss = m_slotData.findMapByKey("boss");
	// Admission only: Hold/Win and natural Boss victory remain separate rules.
	return boss && APMapNames::matches("boss", boss->mapLeafName.str())
		&& ArchipelagoProgress::hasAllVictoryMedals(m_receivedVictoryMedals, getMedalsRequiredForBoss());
}

Bool ArchipelagoState::canEnterChallengeMapAsGeneral( const AsciiString& mapPath, Int generalIndex ) const
{
	if(!m_missionEntryPolicy.enabled())return isGeneralUnlocked(generalIndex)&&canEnterChallengeMap(mapPath);
	const ArchipelagoSlotData* data=getMissionSelectionSlotData();
	if(!data||!(data->getMissionEntryPolicy()==m_missionEntryPolicy))return FALSE;
	const std::string leaf=APMapNames::leafFromPath(mapPath.str());
	for(const char* key:{"air_force","laser","superweapon","tank","nuke","stealth","toxin","boss"}) {
		if(!APMapNames::matches(key,leaf.c_str()))continue;
		const ArchipelagoSlotMap* map=data->findMapByKey(key);
		return map&&APMapNames::matches(key,map->mapLeafName.str())
			&&APMissionEntry::canEnter(m_missionEntryPolicy,generalIndex,key,m_unlockedGenerals,m_receivedMissionEntries,
				ArchipelagoProgress::hasAllVictoryMedals(m_receivedVictoryMedals, getMedalsRequiredForBoss()));
	}
	return FALSE;
}

const ArchipelagoSlotData* ArchipelagoState::getMissionSelectionSlotData( void ) const
{
	// Unlike retail map admission, the AP selector never has a legacy/fixture fallback.
	if (!m_slotDataReferencePresent || m_persistenceBlocked || m_persistenceDirty || m_slotDataLoadFailed
		|| !m_slotData.isLoaded() || m_progressSeedId.isEmpty() || m_progressSlotName.isEmpty()
		|| m_slotData.getSeedId() != m_progressSeedId || m_slotData.getSlotName() != m_progressSlotName)
		return NULL;
	return &m_slotData;
}

Bool ArchipelagoState::beginChallengeMissionSelection( const AsciiString& mapKey )
{
	cancelChallengeMissionSelection();
	const ArchipelagoSlotData* data = getMissionSelectionSlotData();
	const ArchipelagoSlotMap* map = data ? data->findMapByKey(mapKey) : NULL;
	if (!map || !APMapNames::matches(mapKey.str(), map->mapLeafName.str()) || !canEnterChallengeMap(map->mapLeafName))
		return FALSE;
	m_pendingChallengeMapKey = mapKey;
	m_pendingChallengeSeed = data->getSeedId();
	m_pendingChallengeSlot = data->getSlotName();
	m_pendingChallengeSourceHash = data->getSlotDataHash();
	return TRUE;
}

const ArchipelagoSlotMap* ArchipelagoState::getPendingChallengeMission( void ) const
{
	const ArchipelagoSlotData* data = getMissionSelectionSlotData();
	if (!data || m_pendingChallengeMapKey.isEmpty() || data->getSeedId() != m_pendingChallengeSeed
		|| data->getSlotName() != m_pendingChallengeSlot || data->getSlotDataHash() != m_pendingChallengeSourceHash)
		return NULL;
	const ArchipelagoSlotMap* map = data->findMapByKey(m_pendingChallengeMapKey);
	return map && APMapNames::matches(map->mapKey.str(), map->mapLeafName.str())
		&& canEnterChallengeMap(map->mapLeafName) ? map : NULL;
}

void ArchipelagoState::cancelChallengeMissionSelection( void )
{
	m_pendingChallengeMapKey.clear();
	m_pendingChallengeSeed.clear();
	m_pendingChallengeSlot.clear();
	m_pendingChallengeSourceHash.clear();
}

void ArchipelagoState::forceBridgePollNow( void )
{
	m_bridgePollCountdown = 0;
	importBridgeState(TRUE);
}

Bool ArchipelagoState::recordChallengeMissionVictoryIfApplicable( void )
{
	const Bool isChallengeCampaign = (TheCampaignManager != NULL && TheCampaignManager->getCurrentCampaign() != NULL)
		? TheCampaignManager->getCurrentCampaign()->isChallengeCampaign()
		: FALSE;
	if (!isChallengeCampaign || TheCampaignManager == NULL || !TheCampaignManager->isVictorious())
		return FALSE;

	const Mission* mission = TheCampaignManager->getCurrentMission();
	if (hasVerifiedSlotData())
	{
		const ArchipelagoSlotData* slotData = getSlotData();
		const std::string leaf = APMapNames::leafFromPath(mission ? mission->m_mapName.str() : NULL);
		const ArchipelagoSlotMap* selectedMap = slotData != NULL
			? slotData->findMapByLeafName(AsciiString(leaf.c_str())) : NULL;
		const std::string loadedLeaf = APMapNames::leafFromPath(TheGlobalData ? TheGlobalData->m_mapName.str() : NULL);
		const ArchipelagoSlotMap* loadedMap = slotData != NULL
			? slotData->findMapByLeafName(AsciiString(loadedLeaf.c_str())) : NULL;
		if (selectedMap && selectedMap == loadedMap && slotData->isMissionRuntimeKey(selectedMap->missionRuntimeKey))
		{
			Bool anyCompleted = markRuntimeCheckComplete(selectedMap->missionRuntimeKey, AsciiString("mission-victory"));
			if (slotData->isPerGeneralVictoriesEnabled() && !selectedMap->perGeneralVictories.empty())
			{
				Int genIdx = -1;
				if (ThePlayerList && ThePlayerList->getLocalPlayer() && ThePlayerList->getLocalPlayer()->getPlayerTemplate())
					genIdx = APMissionEntry::templateGeneral(ThePlayerList->getLocalPlayer()->getPlayerTemplate()->getName().str());
				if (genIdx < 0 && TheCampaignManager->getCurrentCampaign())
					genIdx = APMissionEntry::campaignGeneral(TheCampaignManager->getCurrentCampaign()->m_name.str());
				for (size_t i = 0; i < selectedMap->perGeneralVictories.size(); ++i)
				{
					const ArchipelagoSlotPerGeneralVictory& pgv = selectedMap->perGeneralVictories[i];
					if (pgv.general == genIdx && slotData->isMissionRuntimeKey(pgv.runtimeKey))
					{
						anyCompleted |= markRuntimeCheckComplete(pgv.runtimeKey, AsciiString("mission-general-victory"));
						break;
					}
				}
			}
			return anyCompleted;
		}
		DEBUG_LOG(("[Archipelago] No selected mission victory key for map %s", leaf.c_str()));
		return FALSE;
	}
	else if (hasSlotDataReference())
	{
		DEBUG_LOG(("[Archipelago] Mission victory ignored because slot-data reference is present but not verified"));
		return FALSE;
	}
	else if (mission != NULL)
	{
		static const char* const kCanonicalMapKeys[8] = {
			"air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin", "boss"
		};
		const std::string fallbackLeaf = APMapNames::leafFromPath(mission->m_mapName.str());
		for (Int slotIndex = 0; slotIndex < 8; ++slotIndex)
		{
			if (APMapNames::matches(kCanonicalMapKeys[slotIndex], fallbackLeaf.c_str()))
			{
				markLocationComplete(270000000 + slotIndex);
				return TRUE;
			}
		}
	}
	return FALSE;
}

void ArchipelagoState::exportBridgeState( void ) const
{
	if (m_bridgeOutboundFilePath.isEmpty() || m_persistenceBlocked || m_persistenceDirty || m_deferPersistence)
		return;
	std::ostringstream file;

	file << "{\n";
	file << "  \"bridgeVersion\": 1,\n";
	file << "  \"stateVersion\": 5,\n";
	file << "  \"seedId\": \"";
	escapeJsonString(file, m_progressSeedId.str());
	file << "\",\n  \"slotName\": \"";
	escapeJsonString(file, m_progressSlotName.str());
	file << "\",\n";
	file << "  \"syncMode\": \"merge-only\",\n";
	file << "  \"runtimeSpawnSource\": \"";
	escapeJsonString(file, getRuntimeSpawnSource().str());
	file << "\",\n";
	file << "  \"saveFilePath\": \"";
	escapeJsonString(file, m_saveFilePath.str());
	file << "\",\n";
	writeStringArray(file, "unlockedUnits", m_unlockedUnits, TRUE);
	writeStringArray(file, "unlockedBuildings", m_unlockedBuildings, TRUE);
	writeStringArray(file, "unlockedGroupIds", m_unlockedGroupIds, TRUE);
	writeIntArray(file, "unlockedGenerals", m_unlockedGenerals, TRUE);
	APMissionEntry::write(file,m_missionEntryPolicy);
	if(m_missionEntryPolicy.enabled())writeStringArray(file,"receivedMissionEntries",m_receivedMissionEntries,TRUE);
	writeIntArray(file, "startingGenerals", m_startingGenerals, TRUE);
	writeIntArray(file, "completedLocations", m_completedLocations, TRUE);
	writeStringArray(file, "completedChecks", m_completedChecks, TRUE);
	writeFutureLocationStateArrays(file, m_capturedBuildingStateJson, m_supplyPileStateJson, TRUE);
	file << "  \"sessionOptions\": {\n";
	file << "    \"startingCashBonus\": " << m_startingCashBonus << ",\n";
	file << "    \"productionMultiplier\": " << m_productionMultiplier << ",\n";
	file << "    \"disableZoomLimit\": " << (m_disableZoomLimit ? "true" : "false") << ",\n";
	writeIntArray(file, "starterGenerals", m_sessionOptionStarterGenerals, FALSE);
	file << "  },\n";
	file << "  \"sessionNonce\": \"";
	escapeJsonString(file, m_lastImportedSessionNonce.str());
	file << "\",\n";
	file << "  \"lastAppliedReceivedItemSequence\": " << m_lastAppliedReceivedItemSequence << "\n";
	file << "}\n";
	std::string error;
	if (!file.good() || !ArchipelagoProgress::atomicWrite(m_bridgeOutboundFilePath.str(), file.str(), error))
	{
		DEBUG_LOG(("[Archipelago] Outbound not committed: %s", error.c_str()));
		return;
	}
	DEBUG_LOG(("[Archipelago] Exported bridge state to %s", m_bridgeOutboundFilePath.str()));
}

void ArchipelagoState::ensureDefaultStartingGenerals( void )
{
	if (!m_startingGenerals.empty())
	{
		for (std::set<Int>::const_iterator startingGeneralIt = m_startingGenerals.begin(); startingGeneralIt != m_startingGenerals.end(); ++startingGeneralIt)
			m_unlockedGenerals.insert(*startingGeneralIt);
		return;
	}

	if (!m_sessionOptionStarterGenerals.empty())
	{
		for (std::set<Int>::const_iterator sessionStarterGeneralIt = m_sessionOptionStarterGenerals.begin(); sessionStarterGeneralIt != m_sessionOptionStarterGenerals.end(); ++sessionStarterGeneralIt)
		{
			m_startingGenerals.insert(*sessionStarterGeneralIt);
			m_unlockedGenerals.insert(*sessionStarterGeneralIt);
		}
	}
	else
	{
		m_startingGenerals.insert(GENERAL_USA_SUPERWEAPON);
		m_unlockedGenerals.insert(GENERAL_USA_SUPERWEAPON);
		m_usingImplicitDefaultStarter = TRUE;
	}

	saveToFile();
}

//-------------------------------------------------------------------------------------------------
// Boss Finale Coalition Runtime (FactionAPCoalition on GC_ChinaBoss)
//-------------------------------------------------------------------------------------------------

Bool ArchipelagoState::isCoalitionPlayer( const Player *player ) const
{
	return player != NULL && player->getSide().compareNoCase("APCoalition") == 0;
}

Bool ArchipelagoState::coalitionMatchesGeneral( const Player *player, Int generalIndex ) const
{
	if (!player || !player->getPlayerTemplate())
		return FALSE;
	if (isCoalitionPlayer(player))
		return m_slotData.isSelectedStarterGeneral(generalIndex) && getRewardGenerals().count(generalIndex) != 0;
	return player->getPlayerTemplate()->getName() == APIndividualUnits::side(generalIndex);
}

Bool ArchipelagoState::coalitionHasSelectedRewardGeneral( const Player *player ) const
{
	if (!isCoalitionPlayer(player))
		return FALSE;
	for (Int g : getRewardGenerals())
	{
		if (m_slotData.isSelectedStarterGeneral(g))
			return TRUE;
	}
	return FALSE;
}

Bool ArchipelagoState::hasUnlockedGeneralInFaction( Int factionIdx ) const
{
	const Int lo = factionIdx * 3;
	const Int hi = lo + 2;
	for (Int g = lo; g <= hi; ++g)
	{
		if (m_unlockedGenerals.count(g) != 0)
			return TRUE;
	}
	return FALSE;
}

Bool ArchipelagoState::canEnterBossAsCoalition( void ) const
{
	if (m_unlockedGenerals.empty())
		return FALSE;
	if (!m_slotDataReferencePresent && m_progressSeedId.isEmpty() && m_progressSlotName.isEmpty()
		&& m_receivedVictoryMedals.empty())
		return TRUE;
	if (!m_slotData.isLoaded() || m_progressSeedId.isEmpty() || m_progressSlotName.isEmpty()
		|| m_slotData.getSeedId() != m_progressSeedId || m_slotData.getSlotName() != m_progressSlotName)
		return FALSE;
	return ArchipelagoProgress::hasAllVictoryMedals(m_receivedVictoryMedals, getMedalsRequiredForBoss());
}

Bool ArchipelagoState::beginBossCoalitionLaunch( void )
{
	if (!canEnterBossAsCoalition())
		return FALSE;
	if (!TheCampaignManager || !ThePlayerTemplateStore || !TheGameLogic || !TheMessageStream)
		return FALSE;

	// Locate FactionAPCoalition template index.
	Int coalIdx = -1;
	const PlayerTemplate* coalTmpl = NULL;
	const Int count = ThePlayerTemplateStore->getPlayerTemplateCount();
	for (Int i = 0; i < count; ++i)
	{
		const PlayerTemplate* pt = ThePlayerTemplateStore->getNthPlayerTemplate(i);
		if (pt && pt->getName().compareNoCase("FactionAPCoalition") == 0)
		{
			coalIdx = i;
			coalTmpl = pt;
			break;
		}
	}
	if (coalIdx < 0 || !coalTmpl)
		return FALSE;

	// Find GC_ChinaBoss mission inside any Challenge campaign (prefer an unlocked general's campaign first).
	AsciiString foundCampaign;
	AsciiString foundMission;
	const GeneralPersona* generals = TheChallengeGenerals ? TheChallengeGenerals->getChallengeGenerals() : NULL;
	for (Int pass = 0; pass < 2 && foundMission.isEmpty(); ++pass)
	{
		for (Int bi = 0; generals && bi < 9 && foundMission.isEmpty(); ++bi)
		{
			if (pass == 0 && m_unlockedGenerals.count(bi) == 0)
				continue;
			const GeneralPersona* gp = &generals[bi];
			const Campaign* cc = TheCampaignManager->findCampaign(gp->getCampaign());
			if (!cc || !cc->m_isChallengeCampaign)
				continue;
			for (Campaign::MissionList::const_iterator mit = cc->m_missions.begin(); mit != cc->m_missions.end(); ++mit)
			{
				Mission* m = *mit;
				if (!m) continue;
				const std::string leaf = APMapNames::leafFromPath(m->m_mapName.str());
				if (APMapNames::matches("boss", leaf.c_str()))
				{
					foundCampaign = cc->m_name;
					foundMission = m->m_name;
					break;
				}
			}
		}
	}
	if (foundCampaign.isEmpty() || foundMission.isEmpty())
		return FALSE;

	TheCampaignManager->setCampaignAndMission(foundCampaign, foundMission);
	if (TheChallengeGenerals)
	{
		TheChallengeGenerals->setCurrentPlayerTemplateNum(coalIdx);
		TheCampaignManager->setGameDifficulty(TheChallengeGenerals->getCurrentDifficulty());
		if (TheScriptEngine)
			TheScriptEngine->setGlobalDifficulty(TheChallengeGenerals->getCurrentDifficulty());
	}

	// Leaving ChallengeMenu.wnd deletes TheChallengeGameInfo; lazily recreate it
	// matching retail ChallengeMenuInit / GameEngine / APTestFixture conventions.
	if (!TheChallengeGameInfo)
		TheChallengeGameInfo = NEW SkirmishGameInfo;
	TheChallengeGameInfo->init();
	TheChallengeGameInfo->clearSlotList();
	TheChallengeGameInfo->reset();
	TheChallengeGameInfo->enterGame();

	GameSlot slot;
	slot.setState(SLOT_PLAYER, coalTmpl->getDisplayName());
	slot.setPlayerTemplate(coalIdx);
	TheChallengeGameInfo->setSlot(0, slot);

	AsciiString pendingMap = TheCampaignManager->getCurrentMap();
	if (pendingMap.isNotEmpty())
	{
		TheChallengeGameInfo->setMap(pendingMap);
		if (TheWritableGlobalData)
		{
			TheWritableGlobalData->m_initialFile = pendingMap;
			TheWritableGlobalData->m_pendingFile = pendingMap;
		}
	}

	if (TheGameLogic->isInGame())
		TheGameLogic->clearGameData(FALSE);

	m_pendingChallengeMapKey = "boss";
	GameMessage* msg = TheMessageStream->appendMessage(GameMessage::MSG_NEW_GAME);
	msg->appendIntegerArgument(GAME_SINGLE_PLAYER);
	msg->appendIntegerArgument(TheCampaignManager->getGameDifficulty());
	msg->appendIntegerArgument(TheCampaignManager->getRankPoints());
	msg->appendIntegerArgument(LOGICFRAMES_PER_SECOND);
	cancelChallengeMissionSelection();
	InitRandom(0);
	return TRUE;
}

void ArchipelagoState::deployBossCoalitionStart( void )
{
	if (m_coalitionStartDeployed || !TheGameLogic || !ThePlayerList || !TheThingFactory)
		return;
	if (TheGameLogic->getGameMode() != GAME_SINGLE_PLAYER || TheGameLogic->isLoadingMap() || TheGameLogic->isLoadingSave())
		return;
	const UnsignedInt frame = TheGameLogic->getFrame();
	if (frame < 2u || frame > LOGICFRAMES_PER_SECOND * 10u)
		return;
	Player* player = ThePlayerList->getLocalPlayer();
	if (!isCoalitionPlayer(player))
		return;

	// Locate Coalition CC anchor.
	Object* ccAnchor = NULL;
	std::vector<Object*> existingUSADozers;
	for (Object* obj = TheGameLogic->getFirstObject(); obj != NULL; obj = obj->getNextObject())
	{
		if (obj->isEffectivelyDead() || obj->getControllingPlayer() != player || !obj->getTemplate())
			continue;
		if (!ccAnchor && obj->isKindOf(KINDOF_COMMANDCENTER))
			ccAnchor = obj;
		if (obj->getTemplate()->getName().compareNoCase("AP_CoalitionUSADozer") == 0)
			existingUSADozers.push_back(obj);
	}
	if (!ccAnchor)
		return;

	m_coalitionStartDeployed = TRUE;
	const Coord3D ccPos = *ccAnchor->getPosition();

	const Bool wantUSA = hasUnlockedGeneralInFaction(0);
	const Bool wantChina = hasUnlockedGeneralInFaction(1);
	const Bool wantGLA = hasUnlockedGeneralInFaction(2);

	std::vector<const char*> desired;
	if (wantUSA) desired.push_back("AP_CoalitionUSADozer");
	if (wantChina) desired.push_back("AP_CoalitionChinaDozer");
	if (wantGLA) desired.push_back("AP_CoalitionGLAWorker");

	// Remove starter USA dozer if USA faction is locked.
	if (!wantUSA)
	{
		for (Object* d : existingUSADozers)
			TheGameLogic->destroyObject(d);
		existingUSADozers.clear();
	}

	auto spawnNearCC = [&](const char* tmplName, Real baseDist) -> void
	{
		const ThingTemplate* t = TheThingFactory->findTemplate(tmplName);
		if (!t)
			return;
		Coord3D pos = ccPos;
		if (ThePartitionManager)
		{
			FindPositionOptions fpOpts;
			fpOpts.minRadius = baseDist;
			fpOpts.maxRadius = baseDist + 160.0f;
			fpOpts.flags = FPF_CLEAR_CELLS_ONLY;
			Coord3D found;
			if (ThePartitionManager->findPositionAround(&ccPos, &fpOpts, &found))
				pos = found;
		}
		Object* unit = TheThingFactory->newObject(t, player->getDefaultTeam());
		if (unit)
		{
			unit->setPosition(&pos);
			if (TheAI && TheAI->pathfinder())
				TheAI->pathfinder()->addObjectToPathfindMap(unit);
		}
	};

	if (wantUSA && existingUSADozers.empty())
		spawnNearCC("AP_CoalitionUSADozer", 85.0f);
	if (wantChina)
		spawnNearCC("AP_CoalitionChinaDozer", 105.0f);
	if (wantGLA)
		spawnNearCC("AP_CoalitionGLAWorker", 125.0f);

	// Extra Starting Dozer / Worker AP upgrades round-robin across unlocked factions.
	const Int extraCount = getExtraStartingBuilderCount(player);
	if (!desired.empty() && extraCount > 0)
	{
		for (Int i = 0; i < extraCount; ++i)
			spawnNearCC(desired[static_cast<size_t>(i) % desired.size()], 145.0f + (Real)(i * 15));
	}
}

void ArchipelagoState::reconcileCoalitionRadarAndSciences( void )
{
	if (!TheGameLogic || !ThePlayerList || !TheScienceStore)
		return;
	if (TheGameLogic->isLoadingMap() || TheGameLogic->isLoadingSave())
		return;
	Player* player = ThePlayerList->getLocalPlayer();
	if (!isCoalitionPlayer(player))
		return;

	// Instant AP Radar on AP_CoalitionCommandCenter (no $500 tax).
	if (!m_coalitionRadarGranted && !player->hasRadar())
	{
		Bool ownsRadarUnlock = isUnitUnlocked("Upgrade_AmericaRadar") || isUnitUnlocked("Upgrade_ChinaRadar")
			|| isUnitUnlocked("Upgrade_Radar") || isUnitUnlocked("GLAVehicleRadarVan");
		if (ownsRadarUnlock)
		{
			player->addRadar(FALSE);
			m_coalitionRadarGranted = TRUE;
		}
	}

	// Auto-grant unit-enabling Sciences when compatible faction unlocked.
	static const struct { const char* science; Int factionIdx; } kUnitSciences[] = {
		{ "SCIENCE_Pathfinder", 0 },
		{ "SCIENCE_StealthFighter", 0 },
		{ "SCIENCE_NukeLauncher", 1 },
		{ "SCIENCE_MarauderTank", 2 },
		{ "SCIENCE_ScudLauncher", 2 },
	};
	for (size_t i = 0; i < sizeof(kUnitSciences) / sizeof(kUnitSciences[0]); ++i)
	{
		if (!hasUnlockedGeneralInFaction(kUnitSciences[i].factionIdx))
			continue;
		const ScienceType sci = TheScienceStore->getScienceFromInternalName(AsciiString(kUnitSciences[i].science));
		if (TheScienceStore->isValidScience(sci) && !player->hasScience(sci))
			player->grantScience(sci);
	}

	// Coalition All-Star shuffled / shuffled_optional parity: auto-grant collected equivalents.
	if (APPromotionPolicy::isShuffled(m_promotionMode.str()))
	{
		static const struct { const char* coalitionSci; const char* keySubstring; } kAllStars[] = {
			{ "SCIENCE_SpyDrone", "spydrone" },
			{ "SCIENCE_EmergencyRepair1", "emergencyrepair1" },
			{ "SCIENCE_EmergencyRepair2", "emergencyrepair2" },
			{ "SCIENCE_EmergencyRepair3", "emergencyrepair3" },
			{ "SCIENCE_ArtilleryTraining", "artillerytraining" },
			{ "SCIENCE_CashBounty1", "cashbounty1" },
			{ "SCIENCE_A10ThunderboltMissileStrike1", "a10thunderboltmissilestrike1" },
			{ "SCIENCE_A10ThunderboltMissileStrike2", "a10thunderboltmissilestrike2" },
			{ "SCIENCE_A10ThunderboltMissileStrike3", "a10thunderboltmissilestrike3" },
			{ "SCIENCE_ArtilleryBarrage1", "artillerybarrage1" },
			{ "SCIENCE_ArtilleryBarrage2", "artillerybarrage2" },
			{ "SCIENCE_ArtilleryBarrage3", "artillerybarrage3" },
			{ "SCIENCE_RebelAmbush1", "rebelambush1" },
			{ "SCIENCE_RebelAmbush2", "rebelambush2" },
			{ "SCIENCE_RebelAmbush3", "rebelambush3" },
			{ "SCIENCE_DaisyCutter", "daisycutter" },
			{ "SCIENCE_EMPPulse", "emppulse" },
			{ "SCIENCE_SneakAttack", "sneakattack" },
		};
		for (const auto& pk : m_receivedPromotions)
		{
			const std::string low = toLowerString(pk.str());
			for (size_t i = 0; i < sizeof(kAllStars) / sizeof(kAllStars[0]); ++i)
			{
				if (low.find(kAllStars[i].keySubstring) != std::string::npos)
				{
					const ScienceType sci = TheScienceStore->getScienceFromInternalName(AsciiString(kAllStars[i].coalitionSci));
					if (TheScienceStore->isValidScience(sci) && !player->hasScience(sci))
						player->grantScience(sci);
				}
			}
		}
	}
}

Int ArchipelagoState::getCoalitionBaseCostOverride( const Player *player, const ThingTemplate *tmpl, Int nativeBaseCost ) const
{
	if (!tmpl || !isCoalitionPlayer(player))
		return nativeBaseCost;
	const AsciiString nm = tmpl->getName();
	const Bool hasAirF = m_unlockedGenerals.count(GENERAL_USA_AIRFORCE) != 0;
	const Bool hasLasr = m_unlockedGenerals.count(GENERAL_USA_LASER) != 0;
	const Bool hasSupW = m_unlockedGenerals.count(GENERAL_USA_SUPERWEAPON) != 0;
	const Bool hasTank = m_unlockedGenerals.count(GENERAL_CHINA_TANK) != 0;
	const Bool hasInfa = m_unlockedGenerals.count(GENERAL_CHINA_INFANTRY) != 0;
	const Bool hasNuke = m_unlockedGenerals.count(GENERAL_CHINA_NUKE) != 0;
	const Bool hasToxn = m_unlockedGenerals.count(GENERAL_GLA_TOXIN) != 0;
	const Bool hasDemo = m_unlockedGenerals.count(GENERAL_GLA_DEMOLITION) != 0;

	// USA exact locked prices (with clean fallbacks when sub-general is locked)
	if (nm.compareNoCase("AP_CoalitionCrusader") == 0) return 750;
	if (nm.compareNoCase("Lazr_AmericaTankCrusader") == 0) return 900;
	if (nm.compareNoCase("AirF_AmericaJetRaptor") == 0) return 1400;
	if (nm.compareNoCase("SupW_AmericaJetAurora") == 0) return hasSupW ? 2500 : 2000;
	if (nm.compareNoCase("SupW_AmericaPatriotBattery") == 0 || nm.compareNoCase("Lazr_AmericaPatriotBattery") == 0) return 1000;
	if (nm.compareNoCase("SupW_AmericaPowerPlant") == 0) return hasSupW ? 800 : 1000;
	if (nm.endsWithNoCase("AmericaVehicleAvenger")) return hasLasr ? 1500 : 2000;
	if (nm.endsWithNoCase("AmericaVehicleComanche")) return hasAirF ? 1200 : 1500;
	if (nm.endsWithNoCase("AmericaParticleCannonUplink")) return hasSupW ? 3500 : 5000;

	// China exact locked Chimera prices
	if (nm.compareNoCase("AP_CoalitionBattleMaster") == 0) return (hasTank && hasNuke) ? 1000 : (hasNuke ? 900 : 800);
	if (nm.compareNoCase("AP_CoalitionOverlord") == 0) return (hasTank && hasNuke) ? 2400 : 2000;
	if (nm.compareNoCase("AP_CoalitionHelix") == 0) return (hasInfa && hasNuke) ? 1800 : (hasInfa ? 1750 : 1500);
	if (nm.endsWithNoCase("ChinaNuclearMissileLauncher")) return 5000;

	// GLA exact locked Chimera prices (zero defense surcharge!)
	if (nm.compareNoCase("AP_CoalitionTunnel") == 0) return 800;
	if (nm.compareNoCase("AP_CoalitionStinger") == 0) return 900;
	if (nm.compareNoCase("AP_CoalitionSCUD") == 0) return (hasToxn && hasDemo) ? 1350 : 1200;
	if (nm.endsWithNoCase("GLAScudStorm")) return 5000;
	if (hasToxn && hasDemo && (nm.endsWithNoCase("GLATankScorpion") || nm.endsWithNoCase("GLATankMarauder") || nm.endsWithNoCase("GLAVehicleRocketBuggy")))
		return nativeBaseCost + 100;

	return nativeBaseCost;
}

Bool ArchipelagoState::isCoalitionSuperweaponCapped( const Player *player, const ThingTemplate *tmpl ) const
{
	if (!player || !tmpl || !isCoalitionPlayer(player) || !TheGameLogic)
		return FALSE;
	const AsciiString nm = tmpl->getName();
	Int swSlot = -1;
	Int maxAllowed = 99;
	if (nm.endsWithNoCase("ParticleCannonUplink"))
	{
		swSlot = APBossEncounterLogic::BOSS_SEAL_PARTICLE;
		maxAllowed = APBossEncounterLogic::superweaponCapForCoalition(swSlot, m_unlockedGenerals.count(GENERAL_USA_SUPERWEAPON) != 0);
	}
	else if (nm.endsWithNoCase("NuclearMissileLauncher"))
	{
		swSlot = APBossEncounterLogic::BOSS_SEAL_NUKE;
		maxAllowed = APBossEncounterLogic::superweaponCapForCoalition(swSlot, m_unlockedGenerals.count(GENERAL_CHINA_NUKE) != 0);
	}
	else if (nm.endsWithNoCase("GLAScudStorm") || nm.endsWithNoCase("ScudStorm"))
	{
		swSlot = APBossEncounterLogic::BOSS_SEAL_SCUD;
		maxAllowed = APBossEncounterLogic::superweaponCapForCoalition(swSlot, false);
	}
	else
	{
		return FALSE;
	}

	Int owned = 0;
	for (Object* obj = TheGameLogic->getFirstObject(); obj != NULL; obj = obj->getNextObject())
	{
		if (obj->isEffectivelyDead() || obj->getControllingPlayer() != player || !obj->getTemplate())
			continue;
		const AsciiString onm = obj->getTemplate()->getName();
		if (swSlot == APBossEncounterLogic::BOSS_SEAL_PARTICLE && onm.endsWithNoCase("ParticleCannonUplink")) ++owned;
		else if (swSlot == APBossEncounterLogic::BOSS_SEAL_NUKE && onm.endsWithNoCase("NuclearMissileLauncher")) ++owned;
		else if (swSlot == APBossEncounterLogic::BOSS_SEAL_SCUD && (onm.endsWithNoCase("GLAScudStorm") || onm.endsWithNoCase("ScudStorm"))) ++owned;
	}
	return owned >= maxAllowed;
}

Bool ArchipelagoState::isCoalitionCommandBlocked( const Player *player, const Object *obj, const AsciiString &commandName ) const
{
	if (!isCoalitionPlayer(player))
		return FALSE;
	// GLA Fake Structures Page-2 drawer visible only when Stealth or Demo general is unlocked.
	if (commandName.compareNoCase("AP_Command_GLAFakePage2") == 0)
		return (m_unlockedGenerals.count(GENERAL_GLA_STEALTH) == 0 && m_unlockedGenerals.count(GENERAL_GLA_DEMOLITION) == 0);
	// Block unowned-faction All-Star Promotion Purchase buttons on Coalition tree.
	if (startsWithNoCase(commandName, "Command_PurchaseScience"))
	{
		const Int fac = coalitionScienceFaction(commandName.str());
		if (fac >= 0 && !hasUnlockedGeneralInFaction(fac))
			return TRUE;
	}
	// Disable Sell on the player's last living Coalition Command Center so they can't softlock.
	if (commandName.compareNoCase("Command_Sell") == 0 && obj && obj->isKindOf(KINDOF_COMMANDCENTER) && TheGameLogic)
	{
		Int ccCount = 0;
		for (Object* cand = TheGameLogic->getFirstObject(); cand != NULL; cand = cand->getNextObject())
		{
			if (!cand->isEffectivelyDead() && cand->getControllingPlayer() == player && cand->isKindOf(KINDOF_COMMANDCENTER))
				++ccCount;
		}
		if (ccCount <= 1)
			return TRUE;
	}
	return FALSE;
}

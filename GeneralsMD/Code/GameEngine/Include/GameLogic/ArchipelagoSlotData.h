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
**	MERCHANTIBILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
**	GNU General Public License for more details.
**
**	You should have received a copy of the GNU General Public License
**	along with this program.  If not, see <http://www.gnu.org/licenses/>.
*/
#pragma once
#include "GameLogic/APMoneyPolicy.h"
#include "GameLogic/APIndividualUnits.h"
#include "GameLogic/APWorkRewards.h"
#include "GameLogic/APSupplyEconomy.h"
#include "GameLogic/APUnitSupport.h"
#include "GameLogic/APSequentialTraps.h"
#include "GameLogic/APReinforcements.h"
#include "GameLogic/APMissionEntry.h"
#include "GameLogic/APExpandedRewards.h"
#include "GameLogic/APFillerPolicy.h"

#include "Lib/BaseType.h"
#include "Common/AsciiString.h"
#include "Common/Geometry.h"

#include <map>
#include <set>
#include <vector>

struct ArchipelagoSlotUnit
{
	AsciiString unitKey;
	AsciiString runtimeKey;
	Int apLocationId;
	AsciiString defenderTemplate;
	AsciiString displayName;
	AsciiString rootId;
	std::vector<AsciiString> upgrades;
	std::vector<AsciiString> weaponSetFlags;

	ArchipelagoSlotUnit() : apLocationId( 0 ) {}
};

struct ArchipelagoSlotPairUnitCheck
{
	AsciiString unitKey;
	AsciiString runtimeKey;
	Int apLocationId;

	ArchipelagoSlotPairUnitCheck() : apLocationId( 0 ) {}
};

struct ArchipelagoSlotPairChecks
{
	Int general;
	AsciiString generalKey;
	AsciiString clearRuntimeKey;
	Int clearApLocationId;
	std::vector<ArchipelagoSlotPairUnitCheck> units;

	ArchipelagoSlotPairChecks() : general( -1 ), clearApLocationId( 0 ) {}
};

struct ArchipelagoSlotCluster
{
	AsciiString clusterKey;
	AsciiString tier;
	AsciiString clusterClass;
	AsciiString primaryRequirement;
	AsciiString requiredMissionGate;
	AsciiString checkMode;
	AsciiString clearRuntimeKey;
	Int clearApLocationId;
	Coord3D center;
	Real radius;
	Real hpMult;
	Real damageMult;
	Int veterancyRank;
	Real defendRadius;
	Real maxChaseRadius;
	std::vector<ArchipelagoSlotUnit> units;
	std::map<AsciiString, ArchipelagoSlotPairChecks> pairChecks;

	ArchipelagoSlotCluster() : clearApLocationId( 0 ), radius( 0.0f ), hpMult( 3.0f ), damageMult( 1.0f ),
		veterancyRank( 3 ), defendRadius( 375.0f ), maxChaseRadius( 500.0f )
	{
		center.zero();
	}
};

struct ArchipelagoSlotCapturedBuilding
{
	AsciiString buildingKey;
	AsciiString runtimeKey;
	Int apLocationId;
	AsciiString label;
	AsciiString templateName;
	AsciiString authorStatus;
	AsciiString safetyTier;
	Coord3D position;
	Bool hasPosition;
	Bool islandRestricted;

	ArchipelagoSlotCapturedBuilding() : apLocationId( 0 ), hasPosition( FALSE ), islandRestricted( FALSE )
	{
		position.zero();
	}
};

struct ArchipelagoSlotPerGeneralVictory
{
	Int general;
	AsciiString generalKey;
	AsciiString runtimeKey;
	Int apLocationId;

	ArchipelagoSlotPerGeneralVictory() : general( -1 ), apLocationId( 0 ) {}
};

struct ArchipelagoSlotSupplyPileThreshold
{
	AsciiString pileKey;
	AsciiString thresholdKey;
	AsciiString runtimeKey;
	Int apLocationId;
	AsciiString label;
	AsciiString templateName;
	AsciiString authorStatus;
	Int startingAmount;
	Int amountCollected;
	Real fractionCollected;
	Bool hasStartingAmount;
	Bool hasAmountCollected;
	Bool hasFractionCollected;

	ArchipelagoSlotSupplyPileThreshold()
		: apLocationId( 0 )
		, startingAmount( 0 )
		, amountCollected( 0 )
		, fractionCollected( 0.0f )
		, hasStartingAmount( FALSE )
		, hasAmountCollected( FALSE )
		, hasFractionCollected( FALSE )
	{
	}
};

struct ArchipelagoSlotMap
{
	AsciiString mapKey;
	AsciiString mapLeafName;
	Int mapSlot;
	AsciiString missionRuntimeKey;
	Int missionApLocationId;
	std::vector<ArchipelagoSlotCluster> clusters;
	std::vector<ArchipelagoSlotCapturedBuilding> capturedBuildings;
	std::vector<ArchipelagoSlotPerGeneralVictory> perGeneralVictories;
	std::vector<ArchipelagoSlotSupplyPileThreshold> supplyPileThresholds;

	ArchipelagoSlotMap() : mapSlot( -1 ), missionApLocationId( 0 ) {}
};

class ArchipelagoSlotData
{
public:
	ArchipelagoSlotData();

	void reset();
	Bool loadFromFile(
		const AsciiString& filePath,
		const AsciiString& expectedHash,
		Int expectedVersion,
		const AsciiString& inboundSeedId,
		const AsciiString& inboundSlotName,
		const AsciiString& inboundSessionNonce,
		AsciiString& errorMessage );

	Bool isLoaded() const { return m_loaded; }
	const AsciiString& getSeedId() const { return m_seedId; }
	const AsciiString& getSlotName() const { return m_slotName; }
	const AsciiString& getSessionNonce() const { return m_sessionNonce; }
	const AsciiString& getSlotDataPath() const { return m_slotDataPath; }
	const AsciiString& getSlotDataHash() const { return m_slotDataHash; }
	Int getVersion() const { return m_version; }
	Bool isFoundry() const { return m_loaded && m_version == 3; }
	const APMoneyPolicy::Policy& getMoneyPolicy() const { return m_moneyPolicy; }
	const APIndividualUnits::Policy& getUnitPolicy() const { return m_unitPolicy; }
	const APWorkRewards::Policy& getWorkPolicy() const { return m_workPolicy; }
	const APSupplyEconomy::Policy& getSupplyPolicy() const { return m_supplyPolicy; }
	const APUnitSupport::Policy& getSupportPolicy() const { return m_supportPolicy; }
	const APSequentialTraps::Policy& getTrapPolicy() const { return m_trapPolicy; }
	const APReinforcements::Policy& getReinforcementPolicy() const { return m_reinforcementPolicy; }
	const APMissionEntry::Policy& getMissionEntryPolicy() const { return m_missionEntryPolicy; }
	const APExpandedRewards::Policy& getExpandedRewardsPolicy() const { return m_expandedRewardsPolicy; }
	const APFillerPolicy::Policy& getFillerPolicy() const { return m_fillerPolicy; }
	Int getMedalsRequiredForBoss() const { return m_medalsRequiredForBoss; }
	const AsciiString& getCampCheckGranularity() const { return m_campCheckGranularity; }
	Bool isPerCampGranularity() const { return m_campCheckGranularity.compareNoCase("per_camp") == 0; }
	Bool isPairSpecificCamps() const { return m_pairSpecificCamps; }
	Bool isTechBuildingChecksEnabled() const { return m_techBuildingChecksEnabled; }
	Bool isPerGeneralVictoriesEnabled() const { return m_perGeneralVictoriesEnabled; }
	const std::vector<AsciiString>& getWarnings() const { return m_warnings; }
	Bool hasShuffledPromotions() const { return isFoundry() && m_shuffledPromotions; }
	const std::string& getPromotionMode() const { return m_promotionMode; }
	Bool hasFreeUpgrades() const { return isFoundry() && m_freeUpgrades; }
	Int getUpgradeCatalogVersion() const { return m_upgradeCatalogVersion; }
	const std::string& getUpgradeMode() const { return m_upgradeMode; }
	Bool isSelectedStarterGeneral(Int general) const { return m_seedStarters.count(general) != 0; }
	const AsciiString& getCombatProfileHash() const { return m_combatProfileHash; }
	const AsciiString& getSourceHash() const { return m_sourceHash; }
	Int getMapCount() const { return static_cast<Int>( m_maps.size() ); }
	Int getRuntimeCheckCount() const { return static_cast<Int>( m_runtimeKeys.size() ); }
	Int getFutureLocationCount() const;

	const ArchipelagoSlotMap* findMapByKey( const AsciiString& mapKey ) const;
	const ArchipelagoSlotMap* findMapByLeafName( const AsciiString& mapLeafName ) const;
	AsciiString getMissionRuntimeKeyForGeneralIndex( Int generalIndex ) const;
	Bool isSelectedRuntimeKey( const AsciiString& runtimeKey ) const;
	Bool isMissionRuntimeKey( const AsciiString& runtimeKey ) const;

	static AsciiString mapKeyForGeneralIndex( Int generalIndex );
	static AsciiString mapLeafNameForKey( const AsciiString& mapKey );
	static Bool computeFileSha256( const AsciiString& filePath, AsciiString& outHash );

private:
	Bool m_loaded;
	APMoneyPolicy::Policy m_moneyPolicy;
	APIndividualUnits::Policy m_unitPolicy;
	APWorkRewards::Policy m_workPolicy;
	APSupplyEconomy::Policy m_supplyPolicy;
	APUnitSupport::Policy m_supportPolicy;
	APSequentialTraps::Policy m_trapPolicy;
	APReinforcements::Policy m_reinforcementPolicy;
	APMissionEntry::Policy m_missionEntryPolicy;
	APExpandedRewards::Policy m_expandedRewardsPolicy;
	APFillerPolicy::Policy m_fillerPolicy;
	Int m_medalsRequiredForBoss;
	AsciiString m_campCheckGranularity;
	Bool m_pairSpecificCamps;
	Bool m_techBuildingChecksEnabled;
	Bool m_perGeneralVictoriesEnabled;
	std::vector<AsciiString> m_warnings;
	Bool m_shuffledPromotions;
	std::string m_promotionMode;
	Bool m_freeUpgrades;
	Int m_upgradeCatalogVersion;
	std::string m_upgradeMode;
	std::set<Int> m_seedStarters;
	Int m_version;
	AsciiString m_logicModel;
	AsciiString m_combatProfileHash;
	AsciiString m_sourceHash;
	AsciiString m_seedId;
	AsciiString m_slotName;
	AsciiString m_sessionNonce;
	AsciiString m_slotDataPath;
	AsciiString m_slotDataHash;
	std::vector<ArchipelagoSlotMap> m_maps;
	std::set<AsciiString> m_runtimeKeys;
	std::set<AsciiString> m_missionRuntimeKeys;
};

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
#pragma once

#include "Lib/BaseType.h"
#include "Common/AsciiString.h"
#include "Common/STLTypedefs.h"
#include "Common/SubsystemInterface.h"
#include "GameLogic/ArchipelagoSlotData.h"
#include "GameLogic/APBossEncounter.h"

#include <map>
#include <set>
#include <string>
#include <vector>

class ThingTemplate;
class Player;
class UpgradeTemplate;
class Object;

class ArchipelagoState : public SubsystemInterface
{
public:
	enum GeneralIndex
	{
		GENERAL_USA_AIRFORCE = 0,
		GENERAL_USA_LASER = 1,
		GENERAL_USA_SUPERWEAPON = 2,
		GENERAL_CHINA_TANK = 3,
		GENERAL_CHINA_INFANTRY = 4,
		GENERAL_CHINA_NUKE = 5,
		GENERAL_GLA_TOXIN = 6,
		GENERAL_GLA_DEMOLITION = 7,
		GENERAL_GLA_STEALTH = 8,
		GENERAL_COUNT = 9
	};

public:
	enum UnlockItemApplyResult
	{
		UNLOCK_ITEM_INVALID = 0,
		UNLOCK_ITEM_UNLOCKED,
		UNLOCK_ITEM_ALREADY_UNLOCKED,
		UNLOCK_ITEM_POOL_EXHAUSTED
	};

	struct UnlockItemOutcome
	{
		UnlockItemApplyResult result;
		AsciiString groupId;
		AsciiString displayName;
		AsciiString sourceTag;
		Int cashAward;
		Bool changedState;

		UnlockItemOutcome() :
			result(UNLOCK_ITEM_INVALID),
			cashAward(0),
			changedState(FALSE)
		{
		}
	};

	ArchipelagoState( void );
	virtual ~ArchipelagoState( void );

	static ArchipelagoState *getInstance( void );

	virtual void init( void );
	virtual void reset( void );
	virtual void update( void );
	void wipeProgress( void );

	Bool isUnitUnlocked( const AsciiString &templateName ) const;
	Bool isIndividualUnitPurchaseBlocked( const Player *player, const ThingTemplate *unit ) const;
	Bool isTemplateBuildBlockedForPlayer( const Player *player, const ThingTemplate *tmpl ) const;
	Bool isUpgradeBuildBlockedForPlayer( const Player *player, const UpgradeTemplate *upgrade ) const;
	AsciiString getLockGroupDisplayNameForTemplate( const AsciiString &templateName ) const;
	Bool isBuildingUnlocked( const AsciiString &templateName ) const;
	Bool isGroupUnlocked( const AsciiString &groupId ) const;
	Bool isGeneralUnlocked( Int generalIndex ) const;
	Bool canEnterChallengeMapAsGeneral( const AsciiString& mapPath, Int generalIndex ) const;
	Bool hasMissionEntryPolicy() const { return m_missionEntryPolicy.enabled(); }
	const std::set<Int>& getRewardGenerals() const { return m_missionEntryPolicy.enabled()?m_unlockedGenerals:m_startingGenerals; }
	Bool isTemplateUnlocked( const ThingTemplate *tmpl ) const;
	void observeTankPathfinder( Player *player, Int event, Int science, Int result,
		const Object *killer = NULL, const Object *victim = NULL, Bool camp = FALSE,
		Int requested = 0, Int beforeValue = 0 ) noexcept;
	void observeTankPathfinderBoundary( Int event ) noexcept;
	void recordTankOpening(const char* event, Player* player = NULL, Int amount = 0, const char* detail = "") noexcept;
	enum TankHoldEvent { HOLD_BUILD_ORDER, HOLD_QUEUE, HOLD_COMPLETION, HOLD_DEPOSIT, HOLD_DAMAGE, HOLD_ROOT };
	void recordTankHold(TankHoldEvent event, const Object* subject, const Object* other,
		const ThingTemplate* product = NULL, UnsignedInt order = 0, Real amount = 0) noexcept;
	Bool isAlwaysUnlocked( const AsciiString &templateName ) const;
	Bool isScienceAvailableForPlayer( const Player *player, Int science ) const;
	Bool mayPurchaseScience( const Player *player, Int science ) const;
	Bool isFreeUpgradePurchaseBlocked( const Player *player, const UpgradeTemplate *upgrade ) const;
	Bool isFreeUpgradeOwnedByPlayer( const Player *player, const UpgradeTemplate *upgrade ) const;
	Bool isFreeUpgradeChoiceAvailable( Object *obj, const UpgradeTemplate *upgrade ) const;
	Bool isFreeDroneReplacementAllowed( const Object *obj, const UpgradeTemplate *upgrade ) const;
	Bool applyFreeUpgradeChoice( Object *obj, const UpgradeTemplate *upgrade );
	Bool ownsScopedUpgrade(const Player *player,const APRosterCatalog::Upgrade *entry) const;
	Bool hasCaptureBuildingForGeneral(Int generalIndex) const;
	Bool scopedUpgradeChoice(Object *obj,const UpgradeTemplate *upgrade) const;
	void reconcileScopedUpgrades();
	Int getUnlockedGroupCount( void ) const;
	Int getUnlockedItemPoolGroupCount( void ) const;
	Int getTotalItemPoolGroupCount( void ) const;
	Int getLastAppliedReceivedItemSequence( void ) const;
	Int getStartingCashBonus( void ) const;
	Real getProductionMultiplier( void ) const;
    Bool supplyEconomyReady(Player* player) const;
    UnsignedInt supplyIncomeBonus(Player* player, UnsignedInt baseCargo);
    void reconcileSupplyReserve();
	Real getBuildingRepairMultiplier( const Object *builder, const Object *structure ) const;
	Bool workRewardsReady( const Player *player ) const;
	Bool supportRewardsReady( const Player *player ) const;
	Bool trapsReady( const Player *player ) const;
	Bool isRadarInterferenceActive( const Player *player ) const;
#if defined(ARCHIPELAGO_ENABLE_TEST_FIXTURE)
	Bool isProductionDelayTrapActive( const Player *player ) const;
#endif
	Bool shouldAdvanceProduction( const Player *player ) const;
	void updateSequentialTraps();
	Int getUnitDiscountPercent( const Player *player, const ThingTemplate *unit ) const;
	UnsignedInt getCapturePreparationFrames( const Object *unit, Int specialPowerType, UnsignedInt nativeFrames ) const;
	Bool expandedRewardsReady( const Player *player ) const;
	Bool fillerRewardsReady( const Player *player ) const;
	Int getExtraStartingBuilderCount( const Player *player ) const;
	Int getSecondaryIncomeBoostPercent( const Player *player ) const;
	UnsignedInt applySecondaryIncomeBonus( Player *player, UnsignedInt baseAmount );
	Int getCooldownReductionPercent( const Player *player ) const;
	UnsignedInt getScaledSpecialPowerReloadFrames( const Player *player, UnsignedInt nativeFrames ) const;
	Int getMedalsRequiredForBoss( void ) const;
	void recordInitialTechBuildingsForCurrentMap( void );
	void onTechBuildingCaptured( const Object *obj, Player *oldOwner, Player *newOwner );
	const std::set<AsciiString>& getCapturedBuildingState( void ) const { return m_capturedBuildingState; }
	Bool isZoomLimitDisabled( void ) const;
	AsciiString getLastUnlockGroupId( void ) const;
	AsciiString getLastUnlockSource( void ) const;
	void armMissionStartOptions( Bool loadingSaveGame );
	UnsignedInt adjustMissionStartMoneyForPlayer( Player *player, UnsignedInt requestedMoney, Bool setAction = FALSE );

	void unlockUnit( const AsciiString &templateName );
	void unlockBuilding( const AsciiString &templateName );
	/** Unlock all templates in group at once (one save, one notify with group name).
	 *  @return TRUE if any templates were added, FALSE if all were already unlocked. */
	Bool unlockGroup( const struct UnlockGroup *group, const char* notifySuffix = nullptr );
	UnlockItemOutcome applyUnlockGroupById( const AsciiString &groupId, const AsciiString &sourceTag, Bool notifyPlayer, const char *notifySuffix = nullptr );
	static Int getCheckKillCashPayoutForTier( const AsciiString &tier );
	UnlockItemOutcome applyConfiguredCheckReward( const AsciiString &checkId, const AsciiString &groupId, Bool notifyPlayer, Int cashPayout = 1000 );
	UnlockItemOutcome replayConfiguredCheckReward( const AsciiString &checkId, const AsciiString &groupId, Bool notifyPlayer, Int cashPayout = 1000 );
	UnlockItemOutcome consumeLocalFallbackUnlockItem( const AsciiString &sourceTag, Bool notifyPlayer, Int cashPayout = 1000 );
	void unlockGeneral( Int generalIndex );
	void unlockAll( void );

	void markLocationComplete( Int locationId );
	Bool isLocationComplete( Int locationId ) const;

	/** Grant a kill check: records check completion only. Local fallback reward simulation is handled by UnlockableCheckSpawner. */
	Bool grantCheckForKill( const AsciiString& checkId, const AsciiString& victimTemplateName, Bool isSpawnedUnitKill = FALSE );
	Bool isCheckComplete( const AsciiString& checkId ) const;
	Bool markRuntimeCheckComplete( const AsciiString& checkId, const AsciiString& sourceTag );
	Bool recordChallengeMissionVictoryIfApplicable( void );
	void forceBridgePollNow( void );

	Bool hasSlotDataReference( void ) const { return m_slotDataReferencePresent; }
	Bool hasAPSessionContext( void ) const
	{
		return m_slotDataReferencePresent || m_progressSeedId.isNotEmpty() || m_progressSlotName.isNotEmpty();
	}
	Bool hasVerifiedSlotData( void ) const { return m_slotData.isLoaded(); }
	Bool isSlotDataLoadFailed( void ) const { return m_slotDataLoadFailed; }
	const ArchipelagoSlotData* getSlotData( void ) const { return m_slotData.isLoaded() ? &m_slotData : NULL; }
	AsciiString getRuntimeSpawnSource( void ) const;
	Bool canEnterChallengeMap( const AsciiString& mapPath ) const;
	const ArchipelagoSlotData* getMissionSelectionSlotData( void ) const;
	Bool beginChallengeMissionSelection( const AsciiString& mapKey );
	Bool canEnterBossAsCoalition( void ) const;
	Bool beginBossCoalitionLaunch( void );
	Bool isCoalitionPlayer( const Player *player ) const;
	Int getCoalitionBaseCostOverride( const Player *player, const ThingTemplate *tmpl, Int nativeBaseCost ) const;
	Bool isCoalitionSuperweaponCapped( const Player *player, const ThingTemplate *tmpl ) const;
	Bool isCoalitionCommandBlocked( const Player *player, const Object *obj, const AsciiString &commandName ) const;
	Bool hasUnlockedGeneralInFaction( Int factionIdx ) const;
	APBossEncounter& getBossEncounter( void ) { return m_bossEncounter; }
	const APBossEncounter& getBossEncounter( void ) const { return m_bossEncounter; }
	Bool hasPendingChallengeMissionSelection( void ) const { return m_pendingChallengeMapKey.isNotEmpty(); }
	const ArchipelagoSlotMap* getPendingChallengeMission( void ) const;
	void cancelChallengeMissionSelection( void );

	Bool saveToFile( Bool explicitReset = FALSE );
	void loadFromFile( void );
	void notifyUnlock( const AsciiString &itemName, Bool isMedal = FALSE );
	void notifyFillerCrate( Bool isCash, Int totalAmount, Int crateCount );
	void notifyTrapActivated( Int trapKind, Int durationSeconds, Int slowdownPercent );
	void pingLocalBaseRadar( Int radarEventType, Real durationSec );
	void playAPEvacue( Int evaMessage, Bool bypassThrottle = FALSE );
	void dumpDebugState( void ) const;
	AsciiString getSaveFilePath( void ) const;
	AsciiString getBridgeDirectoryPath( void ) const;
	AsciiString getBridgeInboundFilePath( void ) const;
	AsciiString getBridgeOutboundFilePath( void ) const;

private:
	void beginTankHold(Player* player, Int amount, const char* script) noexcept;
	void sampleTankHold() noexcept;
	void finishTankHold(const char* event) noexcept;
	void ensureDefaultStartingGenerals( void );
	Bool usesShuffledPromotionsForPlayer( const Player *player ) const;
	void reconcilePromotions( void );
	void reconcileFreeUpgrades( void );
	void reconcileStartingMoney( void );
	void deployStartingReinforcements( void );
	void deployExtraStartingBuilders( void );
	void deployBossCoalitionStart( void );
	void reconcileCoalitionRadarAndSciences( void );
	Bool coalitionMatchesGeneral( const Player *player, Int generalIndex ) const;
	Bool coalitionHasSelectedRewardGeneral( const Player *player ) const;
	void reconcileFillerRewards( void );
	void rebuildCapturedBuildingStateJson( void );
	void parseCapturedBuildingStateJson( const std::string &rawJson );
	Bool freeUpgradeContext( const Player *player ) const;
	Bool ownsFreeUpgrade( const Player *player, const char *key ) const;
	void initializeBridgePaths( void );
	void importBridgeState( Bool logChanges );
	void exportBridgeState( void ) const;
	void processRuntimeSmokeCompletionFile( void );
	void processRuntimeSmokeDumpFile( void ) const;
	void refreshSlotDataFromInbound(
		const AsciiString &seedId,
		const AsciiString &slotName,
		const AsciiString &sessionNonce,
		Int slotDataVersion,
		const AsciiString &slotDataPath,
		const AsciiString &slotDataHash,
		Bool logChanges );
	AsciiString resolveSlotDataPath( const AsciiString &slotDataPath ) const;
	void refreshUnlockedTemplateCachesFromGroups( void );
	void syncUnlockedGroupsFromCurrentState( void );
	Bool hasUnboundProgress( void ) const;
	Bool isGroupSatisfied( const struct UnlockGroup *group ) const;
	void applyGroupMembers( const struct UnlockGroup *group );
	Int countRemainingItemPoolGroups( void ) const;
	AsciiString findNextAvailableItemPoolGroup( const std::set<AsciiString> &excludedGroupIds ) const;
	Bool mergeBridgeState(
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
		const AsciiString &sessionNonce );

private:
	std::set<AsciiString> m_unlockedUnits;
	std::set<AsciiString> m_unlockedBuildings;
	std::set<AsciiString> m_unlockedGroupIds;
	std::set<Int> m_unlockedGenerals;
	std::set<Int> m_startingGenerals;
	std::set<Int> m_completedLocations;
	std::set<AsciiString> m_completedChecks;
	std::set<AsciiString> m_receivedVictoryMedals;
	APMissionEntry::Policy m_missionEntryPolicy;
	std::set<AsciiString> m_receivedMissionEntries;
	std::set<AsciiString> m_receivedPromotions;
	std::set<AsciiString> m_receivedUpgrades;
	APMoneyPolicy::Policy m_moneyPolicy;
	APIndividualUnits::Policy m_unitPolicy;
	std::set<AsciiString> m_receivedUnitItems;
	APWorkRewards::Policy m_workPolicy;
	APSupplyEconomy::Policy m_supplyPolicy;
	std::set<int> m_receivedSupplyYield, m_receivedSupplyReserve;
	std::set<Int> m_receivedProductionSequences,m_receivedRepairSequences;
	APUnitSupport::Policy m_supportPolicy;
	std::set<Int> m_receivedUnitSupport[4];
	APSequentialTraps::Policy m_trapPolicy;
	APSequentialTraps::State m_traps;
	APReinforcements::Policy m_reinforcementPolicy;
	APReinforcements::State m_receivedReinforcements;
	APReinforcements::Opening m_reinforcementOpening;
	APExpandedRewards::Policy m_expandedRewardsPolicy;
	std::set<Int> m_receivedExpandedSequences[3];
	APFillerPolicy::Policy m_fillerPolicy;
	std::set<Int> m_receivedFillerCashSequences;
	std::set<Int> m_receivedFillerXpSequences;
	struct InitialTechBuildingEntry
	{
		ObjectID objectId;
		AsciiString templateName;
		Coord3D position;
		AsciiString runtimeKey;
		AsciiString label;
	};
	std::vector<InitialTechBuildingEntry> m_initialTechBuildings;
	std::set<AsciiString> m_capturedBuildingState;
	UnsignedInt m_trapLastFrame=0, m_trapPendingFrames=0;
	std::set<Int> m_receivedMoneySequences;
	AsciiString m_upgradeMode;
	AsciiString m_promotionMode;
	Bool m_initialized;
	Bool m_usingImplicitDefaultStarter;
	Bool m_evaCuesEnabled;
	Bool m_evaCuesLoaded;
	UnsignedInt m_lastEvaCueFrame;
	AsciiString m_saveFilePath;
	AsciiString m_bridgeDirectoryPath;
	AsciiString m_bridgeInboundFilePath;
	AsciiString m_bridgeOutboundFilePath;
	UnsignedInt m_bridgePollCountdown;
	UnsignedInt m_lastImportedBridgeHash;
	AsciiString m_lastImportedSessionNonce;
	AsciiString m_progressSeedId;
	AsciiString m_progressSlotName;
	AsciiString m_savedProgressSeedId;
	AsciiString m_savedProgressSlotName;
	Bool m_persistenceBlocked;
	Bool m_persistenceDirty;
	Bool m_deferPersistence;
	ArchipelagoSlotData m_slotData;
	Bool m_slotDataReferencePresent;
	Bool m_slotDataLoadFailed;
	AsciiString m_lastSlotDataHash;
	AsciiString m_lastSlotDataSessionNonce;
	AsciiString m_lastSlotDataError;
	Int m_lastAppliedReceivedItemSequence;
	Int m_startingCashBonus;
	Real m_productionMultiplier;
	Bool m_disableZoomLimit;
	std::string m_capturedBuildingStateJson;
	std::string m_supplyPileStateJson;
	std::set<Int> m_sessionOptionStarterGenerals;
	Bool m_appliedMissionStartOptions;
	Bool m_freshMoneyOpeningPending = FALSE;
	Bool m_pendingMissionStartOptions;
	UnsignedInt m_missionStartCashTarget;
	UnsignedInt m_missionStartOptionsEarliestFrame;
	UnsignedInt m_missionStartOptionsLatestFrame;
	UnsignedInt m_localFallbackUnlockSeed;
	Int m_localFallbackConsumedCount;
	AsciiString m_lastUnlockGroupId;
	AsciiString m_lastUnlockSource;
	AsciiString m_pendingChallengeMapKey;
	AsciiString m_pendingChallengeSeed, m_pendingChallengeSlot, m_pendingChallengeSourceHash;
	APBossEncounter m_bossEncounter;
	Bool m_bossUnlockAnnounced = FALSE;
	Bool m_coalitionStartDeployed = FALSE;
	Bool m_coalitionRadarGranted = FALSE;
	Bool m_bossEncounterLoaded = FALSE;
};

extern ArchipelagoState *TheArchipelagoState;

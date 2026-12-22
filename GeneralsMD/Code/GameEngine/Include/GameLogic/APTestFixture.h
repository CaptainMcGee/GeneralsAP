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

#if defined(ARCHIPELAGO_ENABLE_TEST_FIXTURE)

#include "Lib/BaseType.h"
#include "Common/AsciiString.h"
#include "Common/GameType.h"
#include "GameLogic/ArchipelagoJson.h"

#include <map>
#include <set>
#include <string>
#include <vector>

class Object;
class Player;
class ThingTemplate;
class UpgradeTemplate;
class CommandButton;

class APTestFixture
{
public:
	enum ExecutionMode
	{
		MODE_BATCH = 0,
		MODE_STEP_PAUSE = 1
	};

	struct SavedSpawnerUnitExpectation
	{
		ObjectID objectId;
		AsciiString checkId;
		AsciiString templateName;
		AsciiString clusterId;
		Coord3D guardPos;
		Real baselineMaxHP;
		Real hpAtSave;

		SavedSpawnerUnitExpectation()
			: objectId(INVALID_ID)
			, baselineMaxHP(0.0f)
			, hpAtSave(0.0f)
		{
			guardPos.zero();
		}
	};

	struct ActionTargetMeta
	{
		bool hasTarget;
		Real targetX;
		Real targetY;
		bool hasOrigin;
		Real originX;
		Real originY;
		std::string verb;
		std::string subject;

		ActionTargetMeta()
			: hasTarget(false)
			, targetX(0.0f)
			, targetY(0.0f)
			, hasOrigin(false)
			, originX(0.0f)
			, originY(0.0f)
		{
		}
	};

	struct PendingProductionTag
	{
		ObjectID producerId;
		AsciiString templateName;
		std::string tag;
		std::set<ObjectID> preExistingIds;

		PendingProductionTag()
			: producerId(INVALID_ID)
		{
		}
	};

	struct MediumCampReachEntry
	{
		std::string clusterId;
		Real x;
		Real y;
		Real minDist;
		Bool reached;
		UnsignedInt reachedFrame;
		Bool hasValidDist;

		MediumCampReachEntry()
			: x(0.0f)
			, y(0.0f)
			, minDist(999999.0f)
			, reached(FALSE)
			, reachedFrame(0u)
			, hasValidDist(FALSE)
		{
		}
	};

public:
	APTestFixture();
	~APTestFixture();

	// Early startup CLI registration & safety gate (runs prior to window/engine init).
	static void setInitialWorkingDirectory(const char* dir);
	static void notifyExplicitUserDataDir(const char* dir);
	static void configureFromCommandLine(const char* scenarioPath);
	static void configureOutputDirFromCommandLine(const char* outputDir);
	static Bool isRequested();
	static Bool hasExplicitUserDataDir();
	static void validateStartupOrExit();

	// Lifecycle hooks.
	Bool isActive() const { return m_active; }
	Int getExitCode() const { return m_exitCode; }
	Int finalizeAndGetExitCode();
	Bool shouldPauseLogicStep();

	void onEngineInitialized();
	Bool prepareInitialMissionLaunch();
	void onPostFrameTick();
	void onMissionEnded(Bool victorious);

	// Instant engine event callbacks.
	void onCheckKilled(
		const Object* victim,
		const AsciiString& checkId,
		const AsciiString& tier,
		Int cashAwarded,
		UnsignedInt cashBefore,
		UnsignedInt cashAfter,
		Bool isNewCheck,
		Bool usesSlotData);

	void onBridgeStateImported(
		Int previousSequence,
		Int currentSequence,
		const std::vector<AsciiString>& newlyUnlockedGroups);

private:
	bool loadScenarioFile(std::string& outError);
	void failScenario(const std::string& reason, const std::string& category = "scenario_failure");
	void completeScenarioSuccess(const std::string& reason);
	void writeSummaryJson();
	void appendEventJsonLine(const std::string& eventType, const std::string& payloadFieldsJson);
	std::string buildTelemetryJsonFields(bool includeWallClockMs = true) const;
	std::string buildSpatialTelemetryJsonFields() const;
	void updateMediumCampReachTracking(UnsignedInt frame);
	std::string buildMediumCampReachJson() const;

	// v2 interactive step/pause seam.
	void pollExternalStepControl();
	bool writeStepStatusAtomicWithRetry(const std::string& payload);

	// Action execution.
	bool executeAction(size_t actionIndex, const ArchipelagoJson::JsonValue& action);
	bool executeBuildAction(const ArchipelagoJson::JsonValue& action, std::string& detail, ActionTargetMeta& targetMeta);
	bool executeUpgradeAction(const ArchipelagoJson::JsonValue& action, std::string& detail);
	bool executeCommandAction(const ArchipelagoJson::JsonValue& action, std::string& detail, ActionTargetMeta& targetMeta);
	bool executeBridgeInjectAction(const ArchipelagoJson::JsonValue& action, std::string& detail);
	bool executeSaveLoadAction(const ArchipelagoJson::JsonValue& action, std::string& detail);
	bool executeFastForwardAction(const ArchipelagoJson::JsonValue& action, std::string& detail);
	bool executeAssertAction(const ArchipelagoJson::JsonValue& action, std::string& detail);
	bool executeSpawnUnitAction(const ArchipelagoJson::JsonValue& action, std::string& detail);
	bool executeTriggerVictoryAction(const ArchipelagoJson::JsonValue& action, std::string& detail);
	bool executeRecordSnapshotAction(const ArchipelagoJson::JsonValue& action, std::string& detail);

	bool isFastForwardSatisfied() const;
	void reconcilePendingProductionTags();

	// Helpers.
	Player* getLocalPlayer() const;
	Player* getEnemyChallengePlayer() const;
	Object* findObjectForSelector(const ArchipelagoJson::JsonValue& selector, const char* defaultOwner = "local") const;
	std::vector<Object*> findObjectsForSelector(const ArchipelagoJson::JsonValue& selector, const char* defaultOwner = "local") const;
	bool findObjectsForSelectorStrict(
		const ArchipelagoJson::JsonValue& selector,
		const char* defaultOwner,
		std::vector<Object*>& outObjects,
		std::string& outError) const;
	Object* findTaggedObject(const std::string& tag) const;
	Object* findLocalDozer() const;
	Object* findLocalCommandCenter() const;
	Object* findLocalProducerForTemplate(const ThingTemplate* tmpl, const CommandButton** outButton = nullptr) const;
	Object* findLocalProducerForUpgrade(const UpgradeTemplate* upgrade, const CommandButton** outButton = nullptr) const;
	const CommandButton* findCommandButtonOnObjectForTemplate(const Object* obj, const ThingTemplate* tmpl) const;
	const CommandButton* findCommandButtonOnObjectForUpgrade(const Object* obj, const UpgradeTemplate* upgrade) const;
	const CommandButton* findCommandButtonOnObjectByName(const Object* obj, const AsciiString& buttonName) const;
	const CommandButton* findSellCommandButtonOnObject(const Object* obj) const;
	bool resolvePosition(const ArchipelagoJson::JsonValue* posNode, Coord3D& outPos, bool allowDefaultAnchor = false) const;
	bool findLegalBuildPositionNear(Object* builder, const ThingTemplate* what, const Coord3D& center, Coord3D& outPos) const;
	void emitLockRefusal(
		const std::string& actionKind,
		const std::string& targetName,
		bool uiBlocked,
		bool multiSelectUiBlocked,
		bool backendBlocked,
		const std::string& reason);

private:
	static std::string s_initialWorkingDir;
	static std::string s_requestedScenarioPath;
	static std::string s_requestedOutputDir;
	static std::string s_explicitUserDataDir;
	static Bool s_hasExplicitUserDataDir;

	Bool m_active;
	Bool m_finished;
	Bool m_passed;
	Int m_exitCode;
	ExecutionMode m_executionMode;
	Bool m_allowTriggerVictory;
	Bool m_exitOnComplete;
	Bool m_missionLaunched;
	Bool m_missionActive;
	Bool m_observedVictory;
	Bool m_observedDefeat;
	Bool m_lastSaveLoadVerified;

	std::string m_scenarioPath;
	std::string m_outputDir;
	std::string m_eventsJsonlPath;
	std::string m_summaryJsonPath;
	std::string m_stepControlPath;
	std::string m_stepResponsePath;
	std::string m_scenarioId;
	std::string m_description;
	std::string m_mapSpec;
	std::string m_resolvedMapPath;
	std::string m_failureReason;
	std::string m_completionReason;

	Int m_playerGeneralIndex;
	GameDifficulty m_difficulty;
	UnsignedInt m_randomSeed;
	UnsignedInt m_maxFrames;
	UnsignedInt m_maxWallClockSeconds;
	UnsignedInt m_telemetryIntervalFrames;
	Bool m_recordSpatialTelemetry;
	Real m_mapWidth;
	Real m_mapHeight;
	UnsignedInt m_baseThreatRadius;
	ULONGLONG m_startTickMs;
	UnsignedInt m_lastTelemetryFrame;
	UnsignedInt m_totalFramesObserved;

	// Step / fast-forward state.
	ArchipelagoJson::JsonValue m_scenarioDoc;
	std::vector<ArchipelagoJson::JsonValue> m_actions;
	size_t m_nextActionIndex;
	Bool m_waitingFastForward;
	UnsignedInt m_fastForwardStartFrame;
	UnsignedInt m_fastForwardTargetFrame;
	UnsignedInt m_fastForwardMaxFrame;
	ArchipelagoJson::JsonValue m_activeFastForwardSpec;
	UnsignedInt m_fastForwardBaselineCash;

	// Step/pause seam (v2 ready).
	Bool m_stepPaused;
	UnsignedInt m_stepPauseUntilFrame;
	Int m_lastStepCommandSeq;
	Bool m_stepStatusDirty;
	std::string m_pendingStepStatusPayload;

	// Object tags, snapshots, and counters.
	std::map<std::string, ObjectID> m_taggedObjects;
	std::vector<PendingProductionTag> m_pendingProductionTags;
	std::map<std::string, UnsignedInt> m_namedCashSnapshots;
	std::vector<SavedSpawnerUnitExpectation> m_lastSavedSpawnerUnits;
	std::map<std::string, MediumCampReachEntry> m_mediumCampReach;

	Int m_checkKillCount;
	Int m_lockRefusalCount;
	Int m_bridgeUnlockCount;
	Int m_saveCount;
	Int m_loadCount;
	Int m_assertionsPassed;
	Int m_assertionsFailed;
	Int m_actionsExecuted;
};

extern APTestFixture* TheAPTestFixture;

#endif // defined(ARCHIPELAGO_ENABLE_TEST_FIXTURE)

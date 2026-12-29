/*
**	Command & Conquer Generals Zero Hour(tm)
**	Copyright 2025 Electronic Arts Inc.
**
**	Live General Leang (GC_ChinaBoss) 3-Superweapon Seal weakening controller
**	and exposed Dozer rebuild shroud-reveal watcher.
*/
#pragma once

#include "Common/GameType.h"
#include "Common/GameCommon.h"
#include "Common/AsciiString.h"
#include "Lib/BaseType.h"
#include "GameLogic/APBossEncounterLogic.h"

class Object;

struct APBossSealRuntime
{
	APBossEncounterLogic::SealStatus status;
	ObjectID objectId;
	Coord3D pos;
	Bool hasKnownPos;
	Bool scoutedByPlayer;
	Bool shroudRevealActive;
	Coord3D revealPos;
	PlayerMaskType revealMask;
	Bool everExisted;
	AsciiString templateName;

	APBossSealRuntime()
		: status(APBossEncounterLogic::SEAL_BROKEN)
		, objectId(INVALID_ID)
		, hasKnownPos(FALSE)
		, scoutedByPlayer(FALSE)
		, shroudRevealActive(FALSE)
		, revealMask(0)
		, everExisted(FALSE)
	{
		pos.zero();
		revealPos.zero();
	}
};

class APBossEncounter
{
public:
	static constexpr Real kRebuildRevealRadius = 260.0f;

	APBossEncounter();
	~APBossEncounter();

	void reset();
	void onMapLoaded(Bool loadingSaveGame);
	void onMissionEnd();
	void update();

	Bool isActive() const { return m_active; }
	Int getActiveSealCount() const { return m_activeSealCount; }
	Int getBossPlayerIndex() const { return m_bossPlayerIndex; }
	APBossEncounterLogic::TierProfile getCurrentTier() const
	{
		return APBossEncounterLogic::getTierProfile(m_activeSealCount);
	}
	const APBossSealRuntime& getSeal(Int slot) const { return m_seals[slot]; }
	Bool isAnyRebuilding() const;

	// Returns live outgoing damage multiplier for eligible AI Boss mobile combat units.
	Real damageScalar(const Object* source) const;

	// Exposed for headless fixture verification / diagnostics.
	Int getBuffedUnitCount() const { return m_buffedUnitCount; }
	Int getActiveRevealCount() const;

private:
	void releaseReveal(Int slot);
	void startReveal(Int slot, const Coord3D& pos);
	void applyBuffIfNeeded(Object* obj);
	Bool isEligibleBossObject(const Object* obj) const;
	Int findSlotForSuperweapon(const Object* obj, Int alreadyAssigned[APBossEncounterLogic::BOSS_SEAL_COUNT]) const;

	Bool m_active;
	Int m_bossPlayerIndex;
	Int m_activeSealCount;
	Int m_buffedUnitCount;
	APBossSealRuntime m_seals[APBossEncounterLogic::BOSS_SEAL_COUNT];
};

extern APBossEncounter* TheAPBossEncounter;

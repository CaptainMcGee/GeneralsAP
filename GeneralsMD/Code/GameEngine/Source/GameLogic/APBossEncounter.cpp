/*
**	Command & Conquer Generals Zero Hour(tm)
**	Copyright 2025 Electronic Arts Inc.
**
**	Live General Leang (GC_ChinaBoss) 3-Superweapon Seal weakening controller
**	and exposed Dozer rebuild shroud-reveal watcher.
*/

#include "PreRTS.h"

#include "GameLogic/APBossEncounter.h"
#include "GameLogic/APMapNames.h"
#include "GameLogic/GameLogic.h"
#include "GameLogic/Object.h"
#include "GameLogic/PartitionManager.h"
#include "GameLogic/ExperienceTracker.h"
#include "GameLogic/Module/BodyModule.h"
#include "Common/GlobalData.h"
#include "Common/KindOf.h"
#include "Common/Player.h"
#include "Common/PlayerList.h"
#include "Common/ThingTemplate.h"

#include <stdio.h>

APBossEncounter* TheAPBossEncounter = nullptr;

namespace
{
	inline Real unrankedHealth(Real currentMax, Real veterancyBonus)
	{
		if (veterancyBonus > 0.01f)
			return currentMax / veterancyBonus;
		return currentMax;
	}
}

APBossEncounter::APBossEncounter()
	: m_active(FALSE)
	, m_bossPlayerIndex(-1)
	, m_activeSealCount(APBossEncounterLogic::BOSS_SEAL_COUNT)
	, m_buffedUnitCount(0)
{
}

APBossEncounter::~APBossEncounter()
{
	reset();
}

void APBossEncounter::releaseReveal(Int slot)
{
	if (slot < 0 || slot >= APBossEncounterLogic::BOSS_SEAL_COUNT)
		return;
	APBossSealRuntime& seal = m_seals[slot];
	if (seal.shroudRevealActive)
	{
		if (ThePartitionManager)
		{
			ThePartitionManager->queueUndoShroudReveal(
				seal.revealPos.x,
				seal.revealPos.y,
				kRebuildRevealRadius,
				seal.revealMask);
		}
		seal.shroudRevealActive = FALSE;
		seal.revealMask = 0;
	}
}

void APBossEncounter::startReveal(Int slot, const Coord3D& pos)
{
	if (slot < 0 || slot >= APBossEncounterLogic::BOSS_SEAL_COUNT)
		return;
	Player* localPlayer = ThePlayerList ? ThePlayerList->getLocalPlayer() : nullptr;
	if (!localPlayer || !ThePartitionManager)
		return;
	APBossSealRuntime& seal = m_seals[slot];
	if (seal.shroudRevealActive)
		releaseReveal(slot);
	seal.revealPos = pos;
	seal.revealMask = localPlayer->getPlayerMask();
	ThePartitionManager->doShroudReveal(pos.x, pos.y, kRebuildRevealRadius, seal.revealMask);
	seal.shroudRevealActive = TRUE;
	seal.scoutedByPlayer = TRUE;
}

void APBossEncounter::reset()
{
	for (Int i = 0; i < APBossEncounterLogic::BOSS_SEAL_COUNT; ++i)
	{
		releaseReveal(i);
		m_seals[i] = APBossSealRuntime();
	}
	m_active = FALSE;
	m_bossPlayerIndex = -1;
	m_activeSealCount = APBossEncounterLogic::BOSS_SEAL_COUNT;
	m_buffedUnitCount = 0;
}

void APBossEncounter::onMissionEnd()
{
	reset();
}

Int APBossEncounter::getActiveRevealCount() const
{
	Int n = 0;
	for (Int i = 0; i < APBossEncounterLogic::BOSS_SEAL_COUNT; ++i)
	{
		if (m_seals[i].shroudRevealActive)
			++n;
	}
	return n;
}

Bool APBossEncounter::isAnyRebuilding() const
{
	for (Int i = 0; i < APBossEncounterLogic::BOSS_SEAL_COUNT; ++i)
	{
		if (m_seals[i].status == APBossEncounterLogic::SEAL_REBUILDING)
			return TRUE;
	}
	return FALSE;
}

Int APBossEncounter::findSlotForSuperweapon(
	const Object* obj,
	Int alreadyAssigned[APBossEncounterLogic::BOSS_SEAL_COUNT]) const
{
	if (!obj || !obj->getTemplate())
		return -1;
	const Int exact = APBossEncounterLogic::classifyBossSealTemplate(obj->getTemplate()->getName().str());
	if (exact >= 0 && exact < APBossEncounterLogic::BOSS_SEAL_COUNT)
	{
		if (!alreadyAssigned[exact])
			return exact;
	}
	// Fallback safety: any AI-owned KINDOF_FS_SUPERWEAPON fills an unassigned slot.
	if (obj->isKindOf(KINDOF_FS_SUPERWEAPON))
	{
		for (Int i = 0; i < APBossEncounterLogic::BOSS_SEAL_COUNT; ++i)
		{
			if (!alreadyAssigned[i])
				return i;
		}
	}
	return -1;
}

void APBossEncounter::onMapLoaded(Bool /*loadingSaveGame*/)
{
	reset();
	if (!TheGlobalData || !TheGameLogic || !ThePlayerList)
		return;
	if (TheGameLogic->getGameMode() != GAME_SINGLE_PLAYER)
		return;
	const std::string leaf = APMapNames::leafFromPath(TheGlobalData->m_mapName.str());
	if (!APMapNames::matches("boss", leaf.c_str()))
		return;

	Player* localPlayer = ThePlayerList->getLocalPlayer();
	if (!localPlayer)
		return;

	// Locate General Leang (first hostile non-neutral non-local player with Boss template or structures).
	Int bossIdx = -1;
	for (Int p = 0; p < ThePlayerList->getPlayerCount(); ++p)
	{
		Player* cand = ThePlayerList->getNthPlayer(p);
		if (!cand || cand == localPlayer)
			continue;
		if (cand->getPlayerTemplate() == nullptr)
			continue;
		const AsciiString side = cand->getSide();
		if (side.compareNoCase("Boss") == 0)
		{
			bossIdx = cand->getPlayerIndex();
			break;
		}
		if (bossIdx < 0 && cand->getRelationship(localPlayer->getDefaultTeam()) == ENEMIES)
		{
			bossIdx = cand->getPlayerIndex();
		}
	}
	if (bossIdx < 0)
		return;

	m_bossPlayerIndex = bossIdx;
	m_active = TRUE;

	// Derive live standing Seal count (0..3) directly from living AI superweapons (save/reload safe).
	Int assigned[APBossEncounterLogic::BOSS_SEAL_COUNT] = { 0, 0, 0 };
	for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
	{
		if (obj->isEffectivelyDead())
			continue;
		const Player* owner = obj->getControllingPlayer();
		if (!owner || owner->getPlayerIndex() != m_bossPlayerIndex)
			continue;
		if (!obj->isKindOf(KINDOF_FS_SUPERWEAPON)
			&& APBossEncounterLogic::classifyBossSealTemplate(obj->getTemplate() ? obj->getTemplate()->getName().str() : "") < 0)
			continue;
		const Int slot = findSlotForSuperweapon(obj, assigned);
		if (slot < 0)
			continue;
		assigned[slot] = 1;
		APBossSealRuntime& seal = m_seals[slot];
		seal.objectId = obj->getID();
		seal.pos = *obj->getPosition();
		seal.hasKnownPos = TRUE;
		seal.everExisted = TRUE;
		if (obj->getTemplate())
			seal.templateName = obj->getTemplate()->getName();
		if (obj->getStatusBits().test(OBJECT_STATUS_UNDER_CONSTRUCTION))
		{
			seal.status = APBossEncounterLogic::SEAL_REBUILDING;
			startReveal(slot, seal.pos);
		}
		else
		{
			seal.status = APBossEncounterLogic::SEAL_ACTIVE;
		}
	}

	m_activeSealCount = 0;
	for (Int i = 0; i < APBossEncounterLogic::BOSS_SEAL_COUNT; ++i)
	{
		if (m_seals[i].status == APBossEncounterLogic::SEAL_ACTIVE)
			++m_activeSealCount;
	}
}

Bool APBossEncounter::isEligibleBossObject(const Object* obj) const
{
	if (!m_active || !obj)
		return FALSE;
	const Player* owner = obj->getControllingPlayer();
	if (!owner || owner->getPlayerIndex() != m_bossPlayerIndex)
		return FALSE;
	return APBossEncounterLogic::isEligibleBossMobileCombatUnit(
		obj->isKindOf(KINDOF_INFANTRY) ? true : false,
		obj->isKindOf(KINDOF_VEHICLE) ? true : false,
		obj->isKindOf(KINDOF_AIRCRAFT) ? true : false,
		obj->isKindOf(KINDOF_DOZER) ? true : false,
		obj->isKindOf(KINDOF_HARVESTER) ? true : false,
		obj->isKindOf(KINDOF_STRUCTURE) ? true : false,
		obj->isKindOf(KINDOF_FS_BASE_DEFENSE) ? true : false,
		obj->isKindOf(KINDOF_PROJECTILE) ? true : false) ? TRUE : FALSE;
}

void APBossEncounter::applyBuffIfNeeded(Object* obj)
{
	if (!obj || obj->isEffectivelyDead() || obj->isAPBossBuffApplied())
		return;
	if (!isEligibleBossObject(obj))
		return;
	const APBossEncounterLogic::TierProfile tier = getCurrentTier();
	ExperienceTracker* xp = obj->getExperienceTracker();
	if (xp && tier.vetLevel > 0)
	{
		xp->setVeterancyLevel(static_cast<VeterancyLevel>(tier.vetLevel), FALSE);
	}
	BodyModuleInterface* body = obj->getBodyModule();
	if (body && tier.hpMult > 1.001f)
	{
		const VeterancyLevel vLevel = xp ? xp->getVeterancyLevel() : LEVEL_REGULAR;
		const Real vBonus = TheGlobalData ? TheGlobalData->m_healthBonus[vLevel] : 1.0f;
		const Real baseHp = unrankedHealth(body->getMaxHealth(), vBonus);
		body->setMaxHealth(baseHp * tier.hpMult, FULLY_HEAL);
	}
	obj->markAPBossBuffApplied();
	++m_buffedUnitCount;
}

void APBossEncounter::update()
{
	if (!m_active || !TheGameLogic || !ThePlayerList)
		return;
	Player* localPlayer = ThePlayerList->getLocalPlayer();
	if (!localPlayer)
		return;

	Int assigned[APBossEncounterLogic::BOSS_SEAL_COUNT] = { 0, 0, 0 };
	Object* liveObjs[APBossEncounterLogic::BOSS_SEAL_COUNT] = { nullptr, nullptr, nullptr };

	// Single pass over live objects: locate Seal superweapons & buff newly spawned mobile combat units.
	for (Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject())
	{
		if (obj->isEffectivelyDead())
			continue;
		const Player* owner = obj->getControllingPlayer();
		if (!owner || owner->getPlayerIndex() != m_bossPlayerIndex)
			continue;

		if (obj->isKindOf(KINDOF_FS_SUPERWEAPON)
			|| (obj->getTemplate() && APBossEncounterLogic::classifyBossSealTemplate(obj->getTemplate()->getName().str()) >= 0))
		{
			const Int slot = findSlotForSuperweapon(obj, assigned);
			if (slot >= 0)
			{
				assigned[slot] = 1;
				liveObjs[slot] = obj;
			}
			continue;
		}

		applyBuffIfNeeded(obj);
	}

	// Update live active seal count so the underlying tier buff & damage scalar stay accurate.
	Int newActiveCount = 0;
	for (Int i = 0; i < APBossEncounterLogic::BOSS_SEAL_COUNT; ++i)
	{
		if (liveObjs[i] && !liveObjs[i]->getStatusBits().test(OBJECT_STATUS_UNDER_CONSTRUCTION))
			++newActiveCount;
	}
	m_activeSealCount = newActiveCount;

	// Reconcile state transitions per Seal slot silently (buff & rebuild reveal stay active under the hood).
	for (Int i = 0; i < APBossEncounterLogic::BOSS_SEAL_COUNT; ++i)
	{
		APBossSealRuntime& seal = m_seals[i];
		Object* obj = liveObjs[i];
		const APBossEncounterLogic::SealStatus prev = seal.status;

		if (!obj)
		{
			if (prev == APBossEncounterLogic::SEAL_ACTIVE || prev == APBossEncounterLogic::SEAL_REBUILDING)
			{
				releaseReveal(i);
				seal.objectId = INVALID_ID;
				seal.status = APBossEncounterLogic::SEAL_BROKEN;
			}
			continue;
		}

		seal.objectId = obj->getID();
		seal.pos = *obj->getPosition();
		seal.hasKnownPos = TRUE;
		seal.everExisted = TRUE;
		if (obj->getTemplate())
			seal.templateName = obj->getTemplate()->getName();

		const Bool underConstruction = obj->getStatusBits().test(OBJECT_STATUS_UNDER_CONSTRUCTION);
		if (underConstruction)
		{
			if (prev != APBossEncounterLogic::SEAL_REBUILDING)
			{
				seal.status = APBossEncounterLogic::SEAL_REBUILDING;
				startReveal(i, seal.pos);
			}
		}
		else
		{
			if (prev == APBossEncounterLogic::SEAL_REBUILDING)
			{
				releaseReveal(i);
			}
			seal.status = APBossEncounterLogic::SEAL_ACTIVE;

			// Update scouted flag once player clears shroud over this Seal at least once.
			if (!seal.scoutedByPlayer && ThePartitionManager)
			{
				if (ThePartitionManager->getShroudStatusForPlayer(localPlayer->getPlayerIndex(), &seal.pos) == CELLSHROUD_CLEAR)
				{
					seal.scoutedByPlayer = TRUE;
				}
			}
		}
	}
}

Real APBossEncounter::damageScalar(const Object* source) const
{
	if (!isEligibleBossObject(source))
		return 1.0f;
	return getCurrentTier().damageScalar;
}

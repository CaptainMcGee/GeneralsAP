/*
**	Command & Conquer Generals Zero Hour(tm)
**	Copyright 2025 Electronic Arts Inc.
**
**	Header-only pure logic for the General Leang (GC_ChinaBoss) 3-Seal encounter
**	and Coalition pricing/cap helpers. Safe to compile standalone with cl.exe /W4 /WX.
*/
#pragma once

#include <cstring>
#include <cctype>

#ifndef AP_BOSS_TYPES_DEFINED
#if !defined(INCLUDE_BASE_TYPE_H) && !defined(__BASETYPE_H__)
// Standalone unit-test fallback only when engine BaseType.h is not included.
#endif
#endif

namespace APBossEncounterLogic
{
	enum SealSlot
	{
		BOSS_SEAL_PARTICLE = 0,
		BOSS_SEAL_NUKE = 1,
		BOSS_SEAL_SCUD = 2,
		BOSS_SEAL_COUNT = 3
	};

	enum SealStatus
	{
		SEAL_ACTIVE = 0,
		SEAL_REBUILDING = 1,
		SEAL_BROKEN = 2
	};

	struct TierProfile
	{
		int activeSeals;
		const char* tierName;
		float hpMult;
		int vetLevel;
		float damageScalar;
	};

	inline TierProfile getTierProfile(int activeSeals) noexcept
	{
		if (activeSeals >= 3)
		{
			return TierProfile{ 3, "TIER III", 1.50f, 2, 1.25f };
		}
		if (activeSeals == 2)
		{
			return TierProfile{ 2, "TIER II", 1.35f, 1, 1.18f };
		}
		if (activeSeals == 1)
		{
			return TierProfile{ 1, "TIER I", 1.25f, 1, 1.12f };
		}
		return TierProfile{ 0, "SEALS BROKEN", 1.15f, 0, 1.05f };
	}

	inline bool equalsIgnoreCase(const char* a, const char* b) noexcept
	{
		if (!a || !b)
			return false;
		while (*a && *b)
		{
			if (std::tolower(static_cast<unsigned char>(*a)) != std::tolower(static_cast<unsigned char>(*b)))
				return false;
			++a;
			++b;
		}
		return *a == '\0' && *b == '\0';
	}

	inline int classifyBossSealTemplate(const char* templateName) noexcept
	{
		if (!templateName || !*templateName)
			return -1;
		if (equalsIgnoreCase(templateName, "Boss_ParticleCannonUplink"))
			return BOSS_SEAL_PARTICLE;
		if (equalsIgnoreCase(templateName, "Boss_NuclearMissileLauncher"))
			return BOSS_SEAL_NUKE;
		// Retail INIZH.big names Leang's SCUD Storm "Boss_ScudStorm"; also accept design alias.
		if (equalsIgnoreCase(templateName, "Boss_ScudStorm")
			|| equalsIgnoreCase(templateName, "Boss_GLAScudStorm"))
			return BOSS_SEAL_SCUD;
		return -1;
	}

	inline const char* sealDisplayName(int slot) noexcept
	{
		switch (slot)
		{
		case BOSS_SEAL_PARTICLE: return "Particle Cannon";
		case BOSS_SEAL_NUKE: return "Nuclear Missile";
		case BOSS_SEAL_SCUD: return "SCUD Storm";
		default: return "Power Seal";
		}
	}

	inline const char* sealFactionLabel(int slot) noexcept
	{
		switch (slot)
		{
		case BOSS_SEAL_PARTICLE: return "USA";
		case BOSS_SEAL_NUKE: return "China";
		case BOSS_SEAL_SCUD: return "GLA";
		default: return "Boss";
		}
	}

	inline bool isEligibleBossMobileCombatUnit(
		bool isInfantry,
		bool isVehicle,
		bool isAircraft,
		bool isDozer,
		bool isHarvester,
		bool isStructure,
		bool isBaseDefense,
		bool isProjectile) noexcept
	{
		if (isDozer || isHarvester || isStructure || isBaseDefense || isProjectile)
			return false;
		return isInfantry || isVehicle || isAircraft;
	}

	inline int superweaponCapForCoalition(int slot, bool hasSubGeneralUnlocked) noexcept
	{
		switch (slot)
		{
		case BOSS_SEAL_PARTICLE: return hasSubGeneralUnlocked ? 3 : 1;
		case BOSS_SEAL_NUKE: return hasSubGeneralUnlocked ? 2 : 1;
		case BOSS_SEAL_SCUD: return 1;
		default: return 1;
		}
	}
}

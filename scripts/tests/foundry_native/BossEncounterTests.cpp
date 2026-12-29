#include "GameLogic/APBossEncounterLogic.h"
#include <cassert>
#include <cmath>
#include <cstdio>

static bool approxEq(float a, float b)
{
	return std::fabs(a - b) < 1e-4f;
}

int main()
{
	using namespace APBossEncounterLogic;

	// 1) Tier weakening progression: 3 -> 2 -> 1 -> 0
	const TierProfile t3 = getTierProfile(3);
	assert(t3.activeSeals == 3 && approxEq(t3.hpMult, 1.50f) && t3.vetLevel == 2 && approxEq(t3.damageScalar, 1.25f));
	const TierProfile t2 = getTierProfile(2);
	assert(t2.activeSeals == 2 && approxEq(t2.hpMult, 1.35f) && t2.vetLevel == 1 && approxEq(t2.damageScalar, 1.18f));
	const TierProfile t1 = getTierProfile(1);
	assert(t1.activeSeals == 1 && approxEq(t1.hpMult, 1.25f) && t1.vetLevel == 1 && approxEq(t1.damageScalar, 1.12f));
	const TierProfile t0 = getTierProfile(0);
	assert(t0.activeSeals == 0 && approxEq(t0.hpMult, 1.15f) && t0.vetLevel == 0 && approxEq(t0.damageScalar, 1.05f));

	// 2) Exact Boss Superweapon template classification (including retail Boss_ScudStorm & alias)
	assert(classifyBossSealTemplate("Boss_ParticleCannonUplink") == BOSS_SEAL_PARTICLE);
	assert(classifyBossSealTemplate("boss_particlecannonuplink") == BOSS_SEAL_PARTICLE);
	assert(classifyBossSealTemplate("Boss_NuclearMissileLauncher") == BOSS_SEAL_NUKE);
	assert(classifyBossSealTemplate("Boss_ScudStorm") == BOSS_SEAL_SCUD);
	assert(classifyBossSealTemplate("Boss_GLAScudStorm") == BOSS_SEAL_SCUD);
	assert(classifyBossSealTemplate("ChinaTankOverlord") == -1);
	assert(classifyBossSealTemplate("") == -1);
	assert(classifyBossSealTemplate(nullptr) == -1);

	// 3) Mobile-combat-only filter (zero anti-turret cheese, excludes dozers/harvesters/structures/projectiles)
	assert(isEligibleBossMobileCombatUnit(true, false, false, false, false, false, false, false));   // infantry
	assert(isEligibleBossMobileCombatUnit(false, true, false, false, false, false, false, false));   // vehicle
	assert(isEligibleBossMobileCombatUnit(false, false, true, false, false, false, false, false));   // aircraft
	assert(!isEligibleBossMobileCombatUnit(false, true, false, true, false, false, false, false));   // dozer
	assert(!isEligibleBossMobileCombatUnit(false, true, false, false, true, false, false, false));   // harvester
	assert(!isEligibleBossMobileCombatUnit(false, false, false, false, false, true, false, false));  // structure
	assert(!isEligibleBossMobileCombatUnit(false, false, false, false, false, false, true, false));  // base defense
	assert(!isEligibleBossMobileCombatUnit(false, false, false, false, false, false, false, true));  // projectile

	// 4) Sub-general Superweapon caps
	assert(superweaponCapForCoalition(BOSS_SEAL_PARTICLE, false) == 1);
	assert(superweaponCapForCoalition(BOSS_SEAL_PARTICLE, true) == 3);
	assert(superweaponCapForCoalition(BOSS_SEAL_NUKE, false) == 1);
	assert(superweaponCapForCoalition(BOSS_SEAL_NUKE, true) == 2);
	assert(superweaponCapForCoalition(BOSS_SEAL_SCUD, false) == 1);
	assert(superweaponCapForCoalition(BOSS_SEAL_SCUD, true) == 1);

	std::puts("BossEncounterTests PASS");
	return 0;
}

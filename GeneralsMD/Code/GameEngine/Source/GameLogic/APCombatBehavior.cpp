#include "PreRTS.h"
#include "GameLogic/APCombatBehavior.h"
#include "GameLogic/APCombatPolicy.h"
#include "GameLogic/APCampSetup.h"
#include "GameLogic/CampUnitModifiers.h"
#include "GameLogic/ArchipelagoState.h"
#include "GameLogic/ArchipelagoSlotData.h"
#include "Common/Team.h"
#include "GameLogic/UnlockableCheckSpawner.h"
#include "GameLogic/Object.h"
#include "GameLogic/GameLogic.h"
#include "GameLogic/Module/AIUpdate.h"
#include "GameLogic/AI.h"
#include "GameLogic/AIPathfind.h"
#include "GameLogic/AIStateMachine.h"
#include "GameLogic/Weapon.h"
#include "GameLogic/PartitionManager.h"
#include "Common/Player.h"
#include "Common/PlayerList.h"
#include "Common/ThingTemplate.h"

APCombatBehavior* getAPCombatBehavior()
{
    static APCombatBehavior behavior;
    return &behavior;
}

static Bool baseName(const Object* obj, const char* name)
{
    if (!obj || !obj->getTemplate()) return FALSE;
    const char* label = obj->getTemplate()->getName().str();
    const char* prefixes[] = {"AirF_", "Lazr_", "SupW_", "Tank_", "Nuke_", "Infa_", "Demo_", "Slth_", "Chem_", "Toxin_", "CombatLab_"};
    for (const char* prefix : prefixes) if (strncmp(label, prefix, strlen(prefix)) == 0) { label += strlen(prefix); break; }
    return strcmp(label, name) == 0;
}

Bool APCombatBehavior::enabled() const
{
    return TheArchipelagoState && TheArchipelagoState->hasVerifiedSlotData()
        && TheArchipelagoState->getSlotData()->isFoundry();
}
Bool APCombatBehavior::isPlayerUnit(const Object* obj) const
{
    if (!obj || obj->isDestroyed()) return FALSE;
    Player* local = ThePlayerList ? ThePlayerList->getLocalPlayer() : NULL;
    return APCombatPolicy::role(enabled(), TheAPCampSetup->owns(obj),
        local && obj->getControllingPlayer() == local) == APCombatPolicy::Player;
}
Bool APCombatBehavior::isCampUnit(const Object* obj) const
{
    return enabled() && TheAPCampSetup->owns(obj);
}
Bool APCombatBehavior::isWithinCampDefendRadius(const Object* obj) const
{
    if (!isCampUnit(obj)) return FALSE;
    const auto* camp = TheAPCampSetup->cluster(obj);
    if (!camp || camp->defendRadius <= 0.0f) return FALSE;
    // Hold the existing formation inside its authored area, not one shared point.
    const Coord3D* pos = obj->getPosition();
    const Real dx = pos->x - camp->center.x, dy = pos->y - camp->center.y;
    return dx * dx + dy * dy <= camp->defendRadius * camp->defendRadius;
}
Bool APCombatBehavior::isParticipant(const Object* obj) const
{
    return APCombatPolicy::mayUseCombatFixes(isCampUnit(obj) ? APCombatPolicy::Camp : isPlayerUnit(obj) ? APCombatPolicy::Player : APCombatPolicy::Ordinary);
}
Bool APCombatBehavior::isFixedArtillery(const Object* obj) const
{
    return isCampUnit(obj) && (baseName(obj, "AmericaVehicleTomahawk") || baseName(obj, "ChinaVehicleInfernoCannon")
        || baseName(obj, "ChinaVehicleNukeLauncher") || baseName(obj, "GLAVehicleScudLauncher"));
}
Bool APCombatBehavior::isCampPaladinPointDefense(const Object* obj, const AsciiString& weapon) const
{
    return isCampUnit(obj) && baseName(obj, "AmericaTankPaladin") && weapon.compareNoCase("PaladinPointDefenseLaser") == 0;
}
UnsignedInt APCombatBehavior::getPointDefenseRecoveryFrames(const Object* obj, const AsciiString& weapon, UnsignedInt frames) const
{
    return isCampPaladinPointDefense(obj, weapon) ? (UnsignedInt)ceil(frames * CampUnitModifiers::kPaladinPointDefenseRecoveryScalar) : frames;
}
void APCombatBehavior::reset() { m_released.clear(); m_approach.clear(); m_avoidance.clear(); m_crushCooldown.clear(); }
void APCombatBehavior::forgetObject(const Object* obj)
{
    if (!obj) return;
    const ObjectID id = obj->getID();
    m_released.erase(id); m_approach.erase(id); m_avoidance.erase(id); m_crushCooldown.erase(id);
}
Bool APCombatBehavior::shouldUseImmediateAttackMoveTargeting(const Object* obj) const { return isPlayerUnit(obj); }
Bool APCombatBehavior::shouldUseMobCombatTargeting(const Object* obj) const
{
    const AIUpdateInterface* ai = obj ? obj->getAIUpdateInterface() : NULL;
    if (isPlayerUnit(obj) && ai && ai->getLastCommandSource() == CMD_FROM_PLAYER
        && ai->getAIStateType() != AI_ATTACK_MOVE_TO && ai->getAIStateType() != AI_GUARD && !ai->isIdle())
        return FALSE;
    return isParticipant(obj) && !(isCampUnit(obj) && TheUnlockableCheckSpawner->isSpawnedUnitInForcedRetreat(obj));
}
Bool APCombatBehavior::shouldUseGuidedTomahawkForObject(const Object* obj) const { return isParticipant(obj); }
Bool APCombatBehavior::shouldUseWeaponRangeGuardScan(const Object* obj) const { return isCampUnit(obj) && baseName(obj, "GLAVehicleRocketBuggy"); }
Bool APCombatBehavior::shouldUseInfantryGuardAttack(const Object* obj) const { return isCampUnit(obj) && obj->isKindOf(KINDOF_INFANTRY); }
Bool APCombatBehavior::shouldPreserveReleasedPassengerOrders(const Object* obj) const
{
    if (!isPlayerUnit(obj) || !obj->isKindOf(KINDOF_INFANTRY) || obj->getContainedBy()) return FALSE;
    const auto entry = m_released.find(obj->getID());
    return entry != m_released.end() && entry->second.identity == obj && !entry->second.pending;
}
Bool APCombatBehavior::shouldStopReleasedPassengerApproachInRange(const Object* obj) const
{
    const AIUpdateInterface* ai = obj ? obj->getAIUpdateInterface() : NULL;
    return shouldPreserveReleasedPassengerOrders(obj) && !obj->isDisabled() && ai && ai->getAIStateType() == AI_ATTACK_MOVE_TO;
}
Bool APCombatBehavior::shouldUseWeaponRangeAttackMoveScan(const Object* obj) const
{
    return isPlayerUnit(obj) && !obj->getContainedBy() && !obj->isDisabled()
        && (shouldPreserveReleasedPassengerOrders(obj) || baseName(obj, "ChinaInfantryMiniGunner"));
}
void APCombatBehavior::onPassengerReleased(Object* passenger, const Object* carrier)
{
    if (isCampUnit(carrier) && passenger)
    {
        TheAPCampSetup->inherit(carrier, passenger);
        TheAPCampSetup->apply(passenger);
        const auto* camp = TheAPCampSetup->cluster(passenger);
        if (camp && passenger->getAIUpdateInterface())
            passenger->getAIUpdateInterface()->aiGuardPosition(&camp->center, GUARDMODE_NORMAL, CMD_FROM_SCRIPT);
        return;
    }
    Player* local = ThePlayerList ? ThePlayerList->getLocalPlayer() : NULL;
    // The carrier may already be dying during evacuation; ownership and its
    // existing order remain valid until the containing callback completes.
    const Bool playerCarrier = enabled() && carrier && local && carrier->getControllingPlayer() == local && !isCampUnit(carrier);
    if (!isPlayerUnit(passenger) || !playerCarrier || !passenger->isKindOf(KINDOF_INFANTRY)) return;
    const AIUpdateInterface* ai = carrier->getAIUpdateInterface();
    if (!APCombatPolicy::inheritsTransportOrder(isPlayerUnit(passenger), playerCarrier, ai && ai->getAIStateType() == AI_ATTACK_MOVE_TO)) return;
    Released& entry = m_released[passenger->getID()];
    entry.identity = passenger; entry.destination = *ai->getGoalPosition(); entry.pending = TRUE;
}
void APCombatBehavior::updateObject(Object* obj)
{
    if (!obj) return;
    auto entry = m_released.find(obj->getID());
    if (entry == m_released.end()) return;
    AIUpdateInterface* ai = obj->getAIUpdateInterface();
    if (entry->second.identity != obj || !isPlayerUnit(obj) || obj->isEffectivelyDead() || !ai)
    { m_released.erase(entry); m_approach.erase(obj->getID()); m_avoidance.erase(obj->getID()); return; }
    if (!entry->second.pending)
    {
        if (ai->getLastCommandSource() == CMD_FROM_PLAYER)
        { m_released.erase(entry); m_approach.erase(obj->getID()); m_avoidance.erase(obj->getID()); }
        return;
    }
    if (obj->getContainedBy() || ai->getTemporaryStateID() == AI_FOLLOW_EXITPRODUCTION_PATH
        || ai->getAIStateType() == AI_EXIT || ai->getAIStateType() == AI_EXIT_INSTANTLY
        || ai->getAIStateType() == AI_FOLLOW_PATH || ai->getAIStateType() == AI_MOVE_TO) return;
    // A subsequent explicit player order wins over the inherited transport order.
    if (ai->getLastCommandSource() == CMD_FROM_PLAYER) { m_released.erase(entry); return; }
    if (ai->getTemporaryStateID() == AI_MOVE_TO)
    {
        Object* carrier = TheGameLogic->findObjectByID(ai->getIgnoredObstacleID());
        if (carrier && !carrier->isEffectivelyDead())
        {
            const Real clearance = carrier->getGeometryInfo().getBoundingCircleRadius() + obj->getGeometryInfo().getBoundingCircleRadius();
            if (ThePartitionManager->getDistanceSquared(obj, carrier, FROM_CENTER_2D) < clearance * clearance) return;
        }
        ai->finishTemporaryFormationMove();
    }
    entry->second.pending = FALSE;
    entry->second.handoffFrame = TheGameLogic->getFrame();
    m_approach[obj->getID()] = Progress();
    ai->aiAttackMoveToPosition(&entry->second.destination, NO_MAX_SHOTS_LIMIT, CMD_FROM_AI);
}
Bool APCombatBehavior::consumePassengerAttackPathHandoff(const Object* obj)
{
    if (!shouldPreserveReleasedPassengerOrders(obj)) return FALSE;
    Released& entry = m_released[obj->getID()];
    const UnsignedInt now = TheGameLogic->getFrame(), frame = entry.handoffFrame;
    entry.handoffFrame = 0;
    return frame && now >= frame && now - frame <= 3u;
}
Bool APCombatBehavior::shouldFinishStalledPassengerAvoidance(Object* obj)
{
    if (!obj) return FALSE;
    AIUpdateInterface* ai = obj->getAIUpdateInterface();
    Weapon* weapon = obj->getCurrentWeapon();
    Object* victim = ai ? ai->getCurrentVictim() : NULL;
    if (!shouldPreserveReleasedPassengerOrders(obj) || obj->isDisabled() || !ai || ai->getAIStateType() != AI_ATTACK_MOVE_TO
        || ai->getTemporaryStateID() != AI_MOVE_OUT_OF_THE_WAY || !weapon || weapon->getStatus() != READY_TO_FIRE
        || !victim || victim->isEffectivelyDead() || !weapon->isWithinAttackRange(obj, victim))
    { m_avoidance.erase(obj->getID()); return FALSE; }
    const CanAttackResult possible = obj->getAbleToAttackSpecificObject(ATTACK_NEW_TARGET, victim, CMD_FROM_AI);
    PartitionFilterLineOfSight lineOfSight(obj);
    if ((possible != ATTACKRESULT_POSSIBLE && possible != ATTACKRESULT_POSSIBLE_AFTER_MOVING) || !lineOfSight.allow(victim))
    { m_avoidance.erase(obj->getID()); return FALSE; }
    Progress& progress = m_avoidance[obj->getID()];
    const UnsignedInt now = TheGameLogic->getFrame();
    const Coord3D& pos = *obj->getPosition();
    const Real dx = pos.x - progress.position.x, dy = pos.y - progress.position.y;
    if (progress.victimId != victim->getID() || progress.lastShotFrame != obj->getLastShotFiredFrame()
        || dx*dx + dy*dy > 1 || now < progress.sinceFrame)
    { progress.victimId = victim->getID(); progress.lastShotFrame = obj->getLastShotFiredFrame(); progress.position = pos; progress.sinceFrame = now; return FALSE; }
    if (now - progress.sinceFrame < 2u * LOGICFRAMES_PER_SECOND) return FALSE;
    m_avoidance.erase(obj->getID()); return TRUE;
}
Object* APCombatBehavior::findStalledPassengerAttackMoveTarget(Object* obj, Bool attacking)
{
    if (!obj) return NULL;
    m_avoidance.erase(obj->getID());
    auto entry = m_approach.find(obj->getID());
    if (entry == m_approach.end()) return NULL;
    Progress& progress = entry->second;
    AIUpdateInterface* ai = obj->getAIUpdateInterface();
    Weapon* weapon = obj->getCurrentWeapon();
    Object* victim = ai ? ai->getCurrentVictim() : NULL;
    if (!shouldPreserveReleasedPassengerOrders(obj) || !attacking || obj->isDisabled() || !ai
        || ai->getAIStateType() != AI_ATTACK_MOVE_TO || !weapon || weapon->getStatus() != READY_TO_FIRE
        || !victim || victim->isEffectivelyDead() || weapon->isWithinAttackRange(obj, victim))
    { progress = Progress(); return NULL; }
    const UnsignedInt now = TheGameLogic->getFrame();
    const Coord3D& pos = *obj->getPosition();
    const Real dx = pos.x - progress.position.x, dy = pos.y - progress.position.y;
    if (progress.victimId != victim->getID() || progress.lastShotFrame != obj->getLastShotFiredFrame()
        || dx*dx + dy*dy > 1 || now < progress.sinceFrame)
    { progress.victimId = victim->getID(); progress.lastShotFrame = obj->getLastShotFiredFrame(); progress.position = pos; progress.sinceFrame = now; return NULL; }
    if (now - progress.sinceFrame < 2u * LOGICFRAMES_PER_SECOND) return NULL;
    progress.sinceFrame = now;
    Object* candidate = ai->getNextMoodTarget(FALSE, FALSE);
    if (!candidate || candidate == victim || !weapon->isWithinAttackRange(obj, candidate)
        || TheAI->pathfinder()->isAttackViewBlockedByObstacle(obj, pos, candidate, *candidate->getPosition())) return NULL;
    progress = Progress(); return candidate;
}
Bool APCombatBehavior::canCrush(const Object* obj) const
{
    return isCampUnit(obj) && (obj->getCrusherLevel() > 0 || baseName(obj, "GLAVehicleCombatBike"))
        && !isFixedArtillery(obj) && !baseName(obj, "AmericaTankAvenger");
}
Bool APCombatBehavior::shouldSuppressInfantryCrushForObject(const Object* obj) const { return isCampUnit(obj); }
Bool APCombatBehavior::shouldProvideInfantryCrushCapabilityForObject(const Object* obj, const Object* victim) const
{
    return canCrush(obj) && isPlayerUnit(victim) && victim->isKindOf(KINDOF_INFANTRY);
}
Bool APCombatBehavior::shouldUseCloseRangeScorpionCannon(const Object* obj, const Object* victim) const
{
    if (!isCampUnit(obj) || !isPlayerUnit(victim) || !victim->isKindOf(KINDOF_INFANTRY) || !baseName(obj, "GLATankScorpion")) return FALSE;
    const Weapon* cannon = obj->getWeaponInWeaponSlot(PRIMARY_WEAPON);
    const Weapon* rocket = obj->getWeaponInWeaponSlot(SECONDARY_WEAPON);
    return cannon && rocket && rocket->isTooClose(obj, victim) && cannon->isWithinAttackRange(obj, victim);
}
Bool APCombatBehavior::shouldAllowInfantryCrushForObject(const Object* obj, const Object* victim) const
{
    if (!canCrush(obj) || !isPlayerUnit(victim) || !victim->isKindOf(KINDOF_INFANTRY)) return FALSE;
    auto found = m_crushCooldown.find(obj->getID());
    return found == m_crushCooldown.end() || APCombatPolicy::cooldownReady(TheGameLogic->getFrame(), found->second);
}
Bool APCombatBehavior::shouldDeferBlockedDefenderCrush(const Object* obj) const
{
    const AIUpdateInterface* ai = obj ? obj->getAIUpdateInterface() : NULL;
    return isCampUnit(obj) && ai && ai->isBlockedAndStuck();
}
Bool APCombatBehavior::shouldForceInfantryCrushForObject(const Object* obj, const Object* victim) const
{
    if (!shouldAllowInfantryCrushForObject(obj, victim) || !obj->getLastShotFiredFrame()) return FALSE;
    const Bool narrow = baseName(obj, "GLAVehicleCombatBike") || baseName(obj, "GLAVehicleRocketBuggy") || baseName(obj, "GLAVehicleTechnicalChassisOne");
    const Weapon* weapon = obj->getCurrentWeapon();
    return narrow && weapon && (weapon->getStatus() == BETWEEN_FIRING_SHOTS || weapon->getStatus() == RELOADING_CLIP
        || (weapon->getStatus() == READY_TO_FIRE && weapon->isTooClose(obj, victim)));
}
Bool APCombatBehavior::shouldBeginInfantryCrushPursuitForObject(const Object* obj, const Object* victim) const
{
    if (!shouldAllowInfantryCrushForObject(obj, victim) || shouldDeferBlockedDefenderCrush(obj) || !obj->getLastShotFiredFrame()) return FALSE;
    return !obj->isKindOf(KINDOF_DONT_AUTO_CRUSH_INFANTRY) || shouldForceInfantryCrushForObject(obj, victim);
}
void APCombatBehavior::notifyInfantryCrushedByObject(const Object* obj, const Object* victim)
{
    if (!shouldAllowInfantryCrushForObject(obj, victim)) return;
    // The per-root tier comes from the v3 record, never from the current mission.
    if (TheUnlockableCheckSpawner->getCampTier(obj).compareNoCase("easy") == 0)
        m_crushCooldown[obj->getID()] = TheGameLogic->getFrame() + APCombatPolicy::crushPauseFrames(true);
}

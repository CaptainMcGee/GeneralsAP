#pragma once
#include "Lib/BaseType.h"
#include "Common/GameType.h"
#include "Common/AsciiString.h"
#include "Common/Geometry.h"
#include "GameLogic/APCombatPolicy.h"
#include <map>

class Object;

// Gameplay policy only: no scenario runner, economy grants, traces or result IO.
class APCombatBehavior
{
public:
    Bool isPlayerUnit(const Object* obj) const;
    Bool isCampUnit(const Object* obj) const;
    Bool isParticipant(const Object* obj) const;
    Bool isFixedArtillery(const Object* obj) const;
    Bool isCampPaladinPointDefense(const Object* obj, const AsciiString& weapon) const;
    UnsignedInt getPointDefenseRecoveryFrames(const Object* obj, const AsciiString& weapon, UnsignedInt frames) const;
    Bool shouldSuppressPilotEjectionForObject(const Object* obj) const { return isCampUnit(obj); }
    void reset();
    void forgetObject(const Object* obj);
    void onPassengerReleased(Object* passenger, const Object* carrier);
    void updateObject(Object* obj);
    Bool consumePassengerAttackPathHandoff(const Object* obj);
    Bool shouldPreserveReleasedPassengerOrders(const Object* obj) const;
    Bool shouldUseWeaponRangeAttackMoveScan(const Object* obj) const;
    Bool shouldFinishStalledPassengerAvoidance(Object* obj);
    Bool shouldStopReleasedPassengerApproachInRange(const Object* obj) const;
    Object* findStalledPassengerAttackMoveTarget(Object* obj, Bool attacking);
    Bool shouldUseImmediateAttackMoveTargeting(const Object* obj) const;
    Bool shouldUseMobCombatTargeting(const Object* obj) const;
    Bool shouldUseGuidedTomahawkForObject(const Object* obj) const;
    Bool shouldIgnoreDefenderGuardLeash(const Object*) const { return APCombatPolicy::ignoreLeash(APCombatPolicy::Camp); }
    Bool isWithinCampDefendRadius(const Object* obj) const;
    Bool shouldUseWeaponRangeGuardScan(const Object* obj) const;
    Bool shouldUseInfantryGuardAttack(const Object* obj) const;
    Bool shouldDeferBlockedDefenderCrush(const Object* obj) const;
    Bool shouldBeginInfantryCrushPursuitForObject(const Object* obj, const Object* victim) const;
    Bool shouldForceInfantryCrushForObject(const Object* obj, const Object* victim) const;
    Bool shouldAllowInfantryCrushForObject(const Object* obj, const Object* victim) const;
    Bool shouldProvideInfantryCrushCapabilityForObject(const Object* obj, const Object* victim) const;
    Bool shouldUseCloseRangeScorpionCannon(const Object* obj, const Object* victim) const;
    Bool shouldSuppressInfantryCrushForObject(const Object* obj) const;
    void notifyInfantryCrushedByObject(const Object* obj, const Object* victim);
    // Donor instrumentation sites compile away; AP never records lab traces.
    template<class... T> void recordAttackMoveScan(T...) const {}
    template<class... T> void recordInfantryCrushAttackState(T...) const {}
    template<class... T> void recordGuardState(T...) const {}
    template<class... T> void recordAIUpdate(T...) const {}
    template<class... T> void recordPaladinPointDefenseRecovery(T...) const {}
    template<class... T> void recordPaladinInterception(T...) const {}
private:
    struct Progress
    {
        ObjectID victimId;
        UnsignedInt lastShotFrame, sinceFrame;
        Coord3D position;
        Progress() : victimId(INVALID_ID), lastShotFrame(0), sinceFrame(0) { position.zero(); }
    };
    struct Released
    {
        const Object* identity;
        Coord3D destination;
        Bool pending;
        UnsignedInt handoffFrame;
        Released() : identity(NULL), pending(FALSE), handoffFrame(0) { destination.zero(); }
    };
    Bool enabled() const;
    Bool canCrush(const Object* obj) const;
    std::map<ObjectID, Released> m_released;
    std::map<ObjectID, Progress> m_approach, m_avoidance;
    std::map<ObjectID, UnsignedInt> m_crushCooldown;
};
APCombatBehavior* getAPCombatBehavior();
#define TheAPCombatBehavior (getAPCombatBehavior())

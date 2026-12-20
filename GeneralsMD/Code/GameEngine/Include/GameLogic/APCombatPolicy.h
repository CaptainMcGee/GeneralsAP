#pragma once

// Pure policy used by gameplay and offline event-sequence tests.
namespace APCombatPolicy
{
    enum Role { Ordinary, Player, Camp };
    inline Role role(bool foundry, bool trackedCamp, bool localOwner)
    {
        return !foundry ? Ordinary : trackedCamp ? Camp : localOwner ? Player : Ordinary;
    }
    inline bool mayUseCombatFixes(Role value) { return value != Ordinary; }
    inline bool ignoreLeash(Role) { return false; }
    inline unsigned assistanceFrames(bool camp, unsigned scanFrames)
    {
        const unsigned acrossScans = 2u * scanFrames + 1u;
        return camp ? (acrossScans > 60u ? acrossScans : 60u) : 15u;
    }
    inline unsigned crushPauseFrames(bool easyCamp) { return easyCamp ? 60u : 0u; }
    inline bool cooldownReady(unsigned now, unsigned until) { return now >= until; }
    inline bool inheritsTransportOrder(bool playerPassenger, bool playerCarrier, bool carrierAttackMove)
    {
        return playerPassenger && playerCarrier && carrierAttackMove;
    }
}

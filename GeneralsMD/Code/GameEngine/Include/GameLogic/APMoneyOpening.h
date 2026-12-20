#pragma once
#include "GameLogic/APRewardFunds.h"
#include "GameLogic/APMapNames.h"
namespace APMoneyOpening {
// Source-reviewed Tank Player Bonuses actions. Other maps are not inferred from
// this table, and gameplay difficulty is not the camp's Easy/Medium/Hard tier.
inline bool knownTankAssignment(const std::string& script, unsigned amount) {
    return (script=="Give_Player $_EASY" && amount==16000)
        || (script=="Give_Player $_NORM" && amount==13000)
        || (script=="Give_Player $_HARD" && amount==10000);
}
struct Assignment {const char* map;const char* easy;const char* medium;const char* hard;};
inline bool knownAssignment(const std::string& leaf,const std::string& script,unsigned amount){
    static const Assignment rows[]={
        {"tank","Give_Player $_EASY","Give_Player $_NORM","Give_Player $_HARD"},
        {"air_force","Give Player $_EASY","Give Player $_MEDIUM","Give Player $_HARD"},
        {"toxin","Give Money - EASY","Give Money - MEDIUM","Give Money - HARD"},
        {"boss","Setup supply money (E)","Setup supply money (N)","Setup supply money (H)"},
        {"laser","Setup Docks E","Setup Docks N","Setup Docks H"},
        {"nuke","Give Player $_EASY","Give Player $_NORM","Give Player $_HARD"},
        {"stealth","Player_Staring Cash - EASY","Player_Staring Cash - MEDIUM","Player_Staring Cash - HARD"},
        {"superweapon","Player_Staring Cash - EASY","Player_Staring Cash - MEDIUM","Player_Staring Cash - HARD"}
    };
    for(const auto& r:rows)if(APMapNames::matches(r.map,leaf.c_str()))
        return (script==r.easy && amount==16000)||(script==r.medium && amount==13000)||(script==r.hard && amount==10000);
    return false;
}
inline bool apply(APRewardFunds::WalletState& wallet,bool& freshPending,
    const std::string& seed,const std::string& slot,const std::string& policy,
    bool context,const std::string& leaf,bool setAction,const std::string& script,
    unsigned& requested,int configuredCash)
{
    if(!freshPending || !context || !setAction || !knownAssignment(leaf,script,requested))return false;
    if(wallet.openingApplied){freshPending=false;return false;}
    int cash=(int)requested;
    // The configured base is a seed setting, not a receipt payout. Start with
    // zero credited bonus; only post-commit reconciliation may pay item rewards.
    if(!APRewardFunds::freshOpening(wallet,cash,seed,slot,policy,(int)requested,configuredCash,0))return false;
    requested=(unsigned)cash;freshPending=false;return true;
}
inline bool observe(APRewardFunds::WalletState& wallet, bool& freshPending,
    const std::string& seed,const std::string& slot,const std::string& policy,
    bool context,bool tankMap,bool setAction,const std::string& script,unsigned nativeCash)
{
    if(!freshPending || !context || !tankMap || !setAction || !knownTankAssignment(script,nativeCash)) return false;
    if(wallet.openingApplied) { freshPending=false; return false; }
    int unchanged=(int)nativeCash;
    // Observe the native opening with zero credited bonus, even if AP writes
    // are currently failing. The normal post-commit path alone pays rewards.
    if(!APRewardFunds::freshOpening(wallet,unchanged,seed,slot,policy,(int)nativeCash,-1,0)) return false;
    freshPending=false; return true;
}
}

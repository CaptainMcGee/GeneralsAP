#pragma once

#include <climits>
#include <string>

// These values travel with the wallet in a game save, not the AP receipt cursor.
// The durable AP ledger owns entitlements; an older wallet only receives its gap.
namespace APRewardFunds {
struct WalletState
{
    std::string seed, slot, policy;
    int creditedBonus;
    bool openingApplied;
    bool nativeOpeningAtCeiling;
    WalletState() : creditedBonus(0), openingApplied(false), nativeOpeningAtCeiling(false) {}
};

inline bool cappedNative(const std::string& policy) { return policy.compare(0,18,"starting-money-v3:")==0; }

// Extended limits are encoded in the admitted money-policy identity. Arbitrary
// legacy identities retain their original 6000 bound; the slot reader admits
// a cap above 6000 only alongside the versioned supply economy policy.
inline int creditLimit(const std::string& policy)
{
    if(cappedNative(policy))return 2000;
    if(policy.compare(0,18,"starting-money-v1:")!=0&&policy.compare(0,18,"starting-money-v2:")!=0)return 6000;
    const size_t stepEnd=policy.find(':',18);if(stepEnd==std::string::npos)return 6000;
    const size_t capEnd=policy.find(':',stepEnd+1);
    const std::string text=policy.substr(stepEnd+1,capEnd==std::string::npos?std::string::npos:capEnd-stepEnd-1);
    int cap=0;if(text.empty()||text.size()>5)return 6000;
    for(char c:text){if(c<'0'||c>'9')return 6000;cap=cap*10+c-'0';}
    return cap>=2000&&cap<=30000?cap:6000;
}

inline bool valid(const WalletState& wallet)
{
    if(wallet.nativeOpeningAtCeiling && (!wallet.openingApplied || !cappedNative(wallet.policy)))return false;
    if (!wallet.openingApplied)
        return wallet.seed.empty() && wallet.slot.empty() && wallet.policy.empty() && wallet.creditedBonus == 0;
    const std::string* parts[] = { &wallet.seed, &wallet.slot, &wallet.policy };
    for (int i = 0; i < 3; ++i)
        if (parts[i]->empty() || parts[i]->size() > 512 || parts[i]->find('\0') != std::string::npos)
            return false;
    return wallet.creditedBonus >= 0 && wallet.creditedBonus <= creditLimit(wallet.policy);
}

inline bool identity(const WalletState& wallet, const std::string& seed,
    const std::string& slot, const std::string& policy)
{
    return !seed.empty() && !slot.empty() && !policy.empty()
        && wallet.seed == seed && wallet.slot == slot && wallet.policy == policy;
}

inline bool freshOpening(WalletState& wallet, int& cash, const std::string& seed,
    const std::string& slot, const std::string& policy, int nativeCash,
    int configuredCash, int committedBonus)
{
    if (seed.empty() || slot.empty() || policy.empty() || wallet.openingApplied
        || nativeCash < 0 || nativeCash > 1000000 || committedBonus < 0 || committedBonus > creditLimit(policy)
        || (configuredCash != -1 && (configuredCash < 1000 || configuredCash > 10000)))
        return false;
    // Only a fresh-mission caller may replace the initial wallet. Never use this
    // for a restored wallet, an ordinary cash script or a repeated update tick.
    WalletState staged;
    staged.seed = seed; staged.slot = slot; staged.policy = policy;
    staged.creditedBonus = committedBonus; staged.openingApplied = true;
    // Audited native assignments are 16000, 13000 and 10000. Only Easy
    // exhausts the opening allowance before any of this seed's $2000 bonus.
    if(cappedNative(policy)){
        if(configuredCash!=-1 || (nativeCash!=16000 && nativeCash!=13000 && nativeCash!=10000))return false;
        staged.nativeOpeningAtCeiling = nativeCash>=15000;
    }
    if (!valid(staged)) return false;
    cash = (configuredCash == -1 ? nativeCash : configuredCash) + committedBonus;
    if(staged.nativeOpeningAtCeiling)cash=15000;
    wallet = staged;
    return true;
}

inline bool reconcile(WalletState& wallet, int& cash, const std::string& seed,
    const std::string& slot, const std::string& policy, int committedBonus,
    bool receiptCommitSucceeded)
{
    if (!receiptCommitSucceeded || !wallet.openingApplied || !valid(wallet) || !identity(wallet, seed, slot, policy)
        || cash < 0 || wallet.creditedBonus < 0 || committedBonus < wallet.creditedBonus
        || committedBonus > creditLimit(policy))
        return false;
    const int increase = wallet.nativeOpeningAtCeiling ? 0 : committedBonus - wallet.creditedBonus;
    if (cash > INT_MAX - increase) return false;
    cash += increase;
    wallet.creditedBonus = committedBonus;
    return true;
}

inline int refund(int paidPrice, int legacyCurrentPrice)
{
    return paidPrice >= 0 ? paidPrice : legacyCurrentPrice;
}

// The commit callback must durably store the validated receipt entitlement and
// its cursor together. Nothing in the live wallet changes on validation or IO
// failure. Publication after a successful commit is deliberately non-throwing.
template<class Commit> inline bool commitAndReconcile(WalletState& wallet, int& cash,
    const std::string& seed, const std::string& slot, const std::string& policy,
    int committedBonus, Commit commit)
{
    WalletState staged = wallet;
    int stagedCash = cash;
    if (!reconcile(staged, stagedCash, seed, slot, policy, committedBonus, true)) return false;
    if (!commit()) return false;
    cash = stagedCash;
    wallet.creditedBonus = staged.creditedBonus;
    return true;
}
}

#include "GameLogic/APRewardFunds.h"
#include <cassert>
#include <iostream>
#undef assert
#define assert(condition) do { if (!(condition)) { std::cerr << "Failed check at " << __LINE__ << '\n'; return 1; } } while (false)

int run()
{
    using namespace APRewardFunds;
    {
        const std::string p="starting-money-v2:500:12000:5000:1";
        WalletState high;int balance=0;
        assert(creditLimit(p)==12000&&creditLimit("policy")==6000);
        assert(freshOpening(high,balance,"seed","slot",p,13000,5000,8000));
        assert(balance==13000&&valid(high));const WalletState saved=high;
        assert(reconcile(high,balance,"seed","slot",p,8500,true)&&balance==13500);
        balance-=13000;assert(reconcile(high,balance,"seed","slot",p,8500,true)&&balance==500);
        high=saved;balance=7;assert(reconcile(high,balance,"seed","slot",p,8500,true)&&balance==507);
        assert(reconcile(high,balance,"seed","slot",p,12000,true)&&balance==4007);
        assert(!reconcile(high,balance,"seed","slot",p,12001,true));
        WalletState old;assert(!freshOpening(old,balance,"seed","slot","policy",13000,5000,6500));
        std::cout<<"Supply money wallet: 16 to 17 copies, replay, older save gap, 12000 bound and legacy cap passed.\n";
    }
    WalletState wallet;
    int cash = 10000;
    assert(freshOpening(wallet, cash, "seed", "slot", "policy", 10000, 2500, 1000));
    assert(cash == 3500 && wallet.creditedBonus == 1000);
    const WalletState earlierSave = wallet;
    const int earlierCash = cash;
    cash -= 3000;
    assert(!freshOpening(wallet, cash, "seed", "slot", "policy", 10000, 2500, 1000));
    assert(cash == 500); // No 90-second spending refill.
    assert(!reconcile(wallet, cash, "seed", "slot", "policy", 1500, false));
    assert(cash == 500 && wallet.creditedBonus == 1000); // Failed receipt commit.
    assert(reconcile(wallet, cash, "seed", "slot", "policy", 1500, true));
    assert(cash == 1000 && wallet.creditedBonus == 1500);
    cash -= 800;
    for (int i = 0; i < 100; ++i)
        assert(reconcile(wallet, cash, "seed", "slot", "policy", 1500, true));
    assert(cash == 200); // Reconnect/replayed receipt never refills spent money.
    wallet = earlierSave; cash = earlierCash;
    assert(reconcile(wallet, cash, "seed", "slot", "policy", 1500, true));
    assert(cash == earlierCash + 500); // Only the missing increase on an older save.
    assert(reconcile(wallet, cash, "seed", "slot", "policy", 1500, true));
    assert(cash == earlierCash + 500);
    const int before = cash;
    assert(!reconcile(wallet, cash, "wrong", "slot", "policy", 2000, true));
    assert(!reconcile(wallet, cash, "seed", "other", "policy", 2000, true));
    assert(!reconcile(wallet, cash, "seed", "slot", "new-policy", 2000, true));
    assert(!reconcile(wallet, cash, "seed", "slot", "policy", 500, true));
    assert(cash == before);
    cash = INT_MAX;
    assert(!reconcile(wallet, cash, "seed", "slot", "policy", 2000, true));
    assert(cash == INT_MAX && wallet.creditedBonus == 1500);
    WalletState mission;
    assert(freshOpening(mission, cash, "seed", "slot", "policy", 10000, -1, 1500));
    assert(cash == 11500); // New mission gets the owned bonus, no double payment.
    WalletState uninitialized;
    assert(!reconcile(uninitialized, cash, "seed", "slot", "policy", 1500, true));
    assert(refund(1000, 900) == 1000);
    assert(refund(900, 1000) == 900);
    assert(refund(0, 1000) == 0);
    assert(refund(-1, 1000) == 1000); // Identifiable legacy entry.
    std::cout << "Wallet arithmetic and paid-price refund checks passed; not game/save acceptance.\n";
    return 0;
}
int main() { try { return run(); } catch (...) { std::cerr << "Unhandled fixture exception\n"; return 2; } }

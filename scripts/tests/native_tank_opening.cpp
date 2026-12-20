#include "GameLogic/ArchipelagoProgress.h"
#include "GameLogic/FoundrySlotValidation.h"
#include "GameLogic/APRewardFunds.h"
#include <fstream>
#include <iostream>
#include <stdexcept>

using namespace ArchipelagoProgress;
static std::string bytes(const char* path) {
    std::ifstream file(path, std::ios::binary);
    if (!file) throw std::runtime_error("Missing private fixture");
    return std::string(std::istreambuf_iterator<char>(file), {});
}
static void require(bool value, const std::string& why) {
    if (!value) throw std::runtime_error(why);
}
int main(int argc, char** argv) {
    try {
        require(argc == 4, "Expected slot, initial inbound and staged inbound");
        JsonValue slot, initial, staged; std::string error;
        require(JsonParser(bytes(argv[1])).parse(slot, error) && FoundrySlotValidation::validate(slot, error), error);
        std::vector<Receipt> before, after;
        require(parseInbound(bytes(argv[2]), initial, before, error), error);
        require(parseInbound(bytes(argv[3]), staged, after, error), error);
        require(before.size() == 1 && after.size() == 2, "Wrong private receipt counts");
        for (const char* key : {"seedId", "slotName", "sessionNonce"})
            require(stringField(slot, key) == stringField(initial, key) && stringField(slot, key) == stringField(staged, key), "Fixture identity mismatch");
        APMoneyPolicy::Policy policy;
        require(APMoneyPolicy::read(slot, policy, error), error);
        require(policy.initialCash == 3000 && policy.step == 500 && policy.cap == 4000 && policy.rewardsEnabled, "Wrong cash settings");
        int cursor = -1, unlocks = 0; std::set<int> money;
        auto apply = [&](const std::vector<Receipt>& rows) {
            return applyReceipts(rows, cursor, [&](const std::string& key) { ++unlocks; return key == "Shared_RocketInfantry"; },
                [](const std::string&) { return false; }, [](const std::string&) { return false; },
                [&](const Receipt& r) { money.insert(r.sequence); return true; }, error);
        };
        require(apply(before) && cursor == 0 && unlocks == 1 && money.empty(), "Initial fixture granted money");
        require(apply(after) && cursor == 1 && unlocks == 1 && money.size() == 1, "Staged receipt did not append once");
        require(apply(after) && unlocks == 1 && money.size() == 1, "Receipt replay duplicated delivery");
        const auto seed = stringField(slot, "seedId"), player = stringField(slot, "slotName");
        APRewardFunds::WalletState wallet; int cash = 0;
        require(APRewardFunds::freshOpening(wallet, cash, seed, player, policy.id, 13000, policy.initialCash, 0), "Fresh opening refused");
        require(cash == 3000, "Native mission cash was not replaced by private policy");
        cash -= 2800; // Synthetic spending only; no construction or income is simulated.
        const int bonus = APMoneyPolicy::benefit(policy, money.size());
        require(!APRewardFunds::commitAndReconcile(wallet, cash, seed, player, policy.id, bonus, [] { return false; }) && cash == 200, "Failed commit paid cash");
        require(APRewardFunds::commitAndReconcile(wallet, cash, seed, player, policy.id, bonus, [] { return true; }) && cash == 700, "Committed receipt paid wrong amount");
        cash -= 50;
        require(APRewardFunds::reconcile(wallet, cash, seed, player, policy.id, bonus, true) && cash == 650, "Replay restored spent money");
        require(!APRewardFunds::reconcile(wallet, cash, "wrong", player, policy.id, bonus, true) && cash == 650, "Foreign seed changed wallet");
        std::cout << "Exact private slot, bridge receipts and native wallet checks passed; no game services or income proof.\n";
        return 0;
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}

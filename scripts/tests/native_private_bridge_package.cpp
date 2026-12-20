#define _WIN32_WINNT 0x0601
#include "GameLogic/APPrivateBridgeMenu.h"
#include <iostream>
int main()
{
    std::string hashes;
    const char* names[] = { "GeneralsAPBridge.exe", "GeneralsAPBridge.dll", "GeneralsAPBridge.deps.json", "GeneralsAPBridge.runtimeconfig.json" };
    for (int i = 0; i < 4; ++i)
    {
        if (i) hashes += ",";
        hashes += "\"" + std::string(names[i]) + "\":\"" + std::string(64, 'a') + "\"";
    }
    std::string valid = "{\"schemaVersion\":1,\"kind\":\"generalsap_private_bridge_package\",\"packageId\":\""
        + std::string(32, 'b') + "\",\"profileRelativePath\":\"UserData/Archipelago\",\"files\":{" + hashes + "}}";
    APPrivateBridgePackage::Contract contract;
    if (!APPrivateBridgePackage::parse(valid, valid, contract) || contract.hashes.size() != 4) return 1;
    if (APPrivateBridgePackage::parse(valid, valid + " ", contract) || !contract.hashes.empty()) return 2;
    std::string wrong = valid;
    wrong.replace(wrong.find("UserData/Archipelago"), 19, "../foreign-profile");
    if (APPrivateBridgePackage::parse(wrong, wrong, contract)) return 3;
    wrong = valid; wrong.insert(1, "\"schemaVersion\":1,");
    if (APPrivateBridgePackage::parse(wrong, wrong, contract)) return 4;
    if (APPrivateBridgePackage::parse(std::string(8193, ' '), std::string(8193, ' '), contract)) return 5;
    std::string synthetic = valid;
    const std::string original = "generalsap_private_bridge_package";
    synthetic.replace(synthetic.find(original), original.size(), "generalsap_synthetic_bridge_acceptance");
    if (APPrivateBridgePackage::parse(valid, valid, contract, true)) return 6;
    if (APPrivateBridgePackage::parse(synthetic, synthetic, contract, false)) return 7;
    if (!APPrivateBridgePackage::parse(synthetic, synthetic, contract, true)) return 8;
#ifdef GENERALS_AP_SYNTHETIC_CONNECTION_ACCEPTANCE
    if (!APPrivateBridgeMenu::ACTIONS_VERIFIED) return 9;
#else
    if (APPrivateBridgeMenu::ACTIONS_VERIFIED) return 10;
#endif
    std::cout << "Private package metadata: paired bytes, fixed paths, exact artifacts, duplicate/size rejection passed\n";
    return 0;
}

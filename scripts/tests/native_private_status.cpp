#include "GameLogic/APBridgeStatus.h"
#include <fstream>
#include <iterator>
#include <iostream>

static std::string read(const char* path)
{ std::ifstream file(path); return std::string(std::istreambuf_iterator<char>(file), std::istreambuf_iterator<char>()); }
int main(int argc, char** argv)
{
    if (argc != 3) return 1;
    std::string bytes = read(argv[1]), error;
    ArchipelagoJson::JsonValue root;
    if (!ArchipelagoJson::JsonParser(bytes).parse(root, error)) return 2;
    double now = root.get("updatedAtUnixSeconds")->numberValue + 1;
    APBridgeStatus::Identity identity;
    identity.bridgeInstance = "0123456789abcdef0123456789abcdef";
    if (APBridgeStatus::parse(bytes, identity, now).state != "connecting") return 3;
    identity.bridgeInstance = "other-instance";
    if (APBridgeStatus::parse(bytes, identity, now).state != "error") return 4;
    identity.bridgeInstance.clear();
    if (APBridgeStatus::parse(bytes, identity, now).state != "error") return 5;
    bytes = read(argv[2]);
    if (!ArchipelagoJson::JsonParser(bytes).parse(root, error)) return 6;
    now = root.get("updatedAtUnixSeconds")->numberValue + 1;
    if (APBridgeStatus::parse(bytes, identity, now).state != "connecting") return 7;
    identity.bridgeInstance = "0123456789abcdef0123456789abcdef";
    if (APBridgeStatus::parse(bytes, identity, now).state != "error") return 8;
    std::cout << "Native status v2: matching instance, wrong instance, legacy monitor and legacy-supervised rejection passed\n";
    return 0;
}

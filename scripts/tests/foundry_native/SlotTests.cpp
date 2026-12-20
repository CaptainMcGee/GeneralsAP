#include "GameLogic/FoundrySlotValidation.h"
#include "GameLogic/APCombatPolicy.h"
#include "GameLogic/APCampProfile.h"
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>

int main(int argc, char** argv)
{
    try
    {
        if (argc < 2 || argc > 4) throw std::runtime_error("Expected isolated v3 input, optional loadouts and expected first-camp root count");
        using namespace APCombatPolicy;
        auto check = [](bool value) { if (!value) throw std::runtime_error("Combat scope/event policy regression"); };
        check(APCampProfile::health(100, 1.75f, false, false) == 175);
        check(APCampProfile::health(100, 3, true, false) == 375);
        check(APCampProfile::health(100, 5, false, true) == 375);
        check(APCampProfile::damage(2, "Tank_ChinaTankEmperor", "hard") == 1.5f);
        check(APCampProfile::damage(1.25f, "Lazr_AmericaTankCrusader", "medium") == .9375f);
        check(APCampProfile::damage(2, "Lazr_AmericaTankCrusader", "hard") == 2);
        check(APCampProfile::weaponFlag("CRATEUPGRADE_TWO") == 2 && !APCampProfile::weaponFlag("unknown"));
        for (bool applied : {false, true}) for (bool restoring : {false, true}) for (bool projectile : {false, true})
            check(APCampProfile::needsSetup(applied, restoring, projectile) == (!applied && !restoring && !projectile));
        check(APCampProfile::ownsStamp(true, true, 2, 2));
        check(!APCampProfile::ownsStamp(true, true, 2, 1));
        check(!APCampProfile::ownsStamp(false, true, 2, 2));
        check(!APCampProfile::ownsStamp(true, false, 2, 2));
        check(!APCampProfile::ownsStamp(true, true, -1, -1));
        check(APCampProfile::unrankedHealth(150, 1.5f) == 100);
        check(APCampProfile::health(APCampProfile::unrankedHealth(150, 1.5f), 5, false, false) == 500);
        check(APCampProfile::correctionBytes("a\nb\n") == "a\r\nb\r\n");
        ArchipelagoJson::JsonValue profile; std::string profileError, protection;
        check(ArchipelagoJson::JsonParser(FoundryCombatProfile::Json).parse(profile, profileError));
        check(APCampProfile::protectionIni(profile, protection));
        check(protection.find("DamageMultiplier=0.8") != std::string::npos
            && protection.find("DamageMultiplier=0.025") != std::string::npos
            && protection.find("DamageMultiplier=0.33") != std::string::npos);
        for (bool camp : {false, true}) for (bool local : {false, true})
            check(!mayUseCombatFixes(role(false, camp, local)));
        check(role(true, false, false) == Ordinary && role(true, false, true) == Player && role(true, true, false) == Camp);
        check(!ignoreLeash(Camp) && !ignoreLeash(Player) && !ignoreLeash(Ordinary));
        check(assistanceFrames(true, 45) == 91 && assistanceFrames(true, 5) == 60 && assistanceFrames(false, 45) == 15);
        unsigned until = 100 + crushPauseFrames(true);
        check(!cooldownReady(100, until) && !cooldownReady(159, until) && cooldownReady(160, until));
        until = 161 + crushPauseFrames(true);
        check(!cooldownReady(200, until) && cooldownReady(221, until));
        check(cooldownReady(100, 100 + crushPauseFrames(false)));
        check(inheritsTransportOrder(true, true, true) && !inheritsTransportOrder(true, false, true) && !inheritsTransportOrder(true, true, false));
        std::ifstream input(argv[1]); std::ostringstream data; data << input.rdbuf();
        const std::string bytes = data.str();
        ArchipelagoJson::JsonValue root; std::string error;
        if (!ArchipelagoJson::JsonParser(bytes).parse(root, error) || !FoundrySlotValidation::validate(root, error)) throw std::runtime_error(error);
        auto reject = [&](ArchipelagoJson::JsonValue changed) {
            if (FoundrySlotValidation::validate(changed, error)) throw std::runtime_error("Invalid v3 fixture admitted");
        };
        auto bad = root; bad.objectValue["version"].numberValue = 4; reject(bad);
        bad = root; bad.objectValue["version"].numberValue = 2; reject(bad);
        bad = root; bad.objectValue.erase("version"); reject(bad);
        bad = root; bad.objectValue["combatProfileHash"].stringValue = "wrong"; reject(bad);
        bad = root; bad.objectValue["combatProfile"].objectValue["gameDifficulty"].stringValue = "hard"; reject(bad);
        auto& original = root.objectValue["maps"].objectValue["air_force"].objectValue["clusters"].arrayValue[0];
        const unsigned expectedRoots = argc == 4 ? std::stoul(argv[3]) : 6;
        if (original.objectValue["units"].arrayValue.size() != expectedRoots) throw std::runtime_error("Count expansion was lost");
        for (const char* field : {"apLocationId", "unitKey", "rootId", "upgrades", "weaponSetFlags"})
        {
            bad = root;
            auto& unit = bad.objectValue["maps"].objectValue["air_force"].objectValue["clusters"].arrayValue[0].objectValue["units"].arrayValue[0];
            unit.objectValue.erase(field); reject(bad);
        }
        bad = root;
        auto& camp = bad.objectValue["maps"].objectValue["air_force"].objectValue["clusters"].arrayValue[0];
        camp.objectValue["tierScaling"].objectValue["hpMult"].numberValue = 3; reject(bad);
        bad = root;
        auto& repeated = bad.objectValue["maps"].objectValue["air_force"].objectValue["clusters"].arrayValue[0].objectValue["units"].arrayValue;
        repeated.push_back(repeated[0]); reject(bad);
        bad = root;
        bad.objectValue["maps"].objectValue["air_force"].objectValue["clusters"].arrayValue[0].objectValue["maxChaseRadius"].numberValue = 1; reject(bad);
        bad = root;
        auto& unsupported = bad.objectValue["maps"].objectValue["air_force"].objectValue["clusters"].arrayValue[0].objectValue["units"].arrayValue[0];
        ArchipelagoJson::JsonValue unknown; unknown.type = ArchipelagoJson::JsonValue::JSON_STRING; unknown.stringValue = "Upgrade_Unknown";
        unsupported.objectValue["upgrades"].arrayValue.push_back(unknown); reject(bad);
        bad = root;
        auto& supported = bad.objectValue["maps"].objectValue["air_force"].objectValue["clusters"].arrayValue[0].objectValue["units"].arrayValue[0];
        supported.objectValue["defenderTemplate"].stringValue = "GLATankMarauder";
        supported.objectValue["upgrades"].arrayValue.clear();
        unknown.stringValue = "CRATEUPGRADE_TWO";
        supported.objectValue["weaponSetFlags"].arrayValue.push_back(unknown);
        check(FoundrySlotValidation::validate(bad, error));
        if (argc >= 3)
        {
            std::ifstream vectors(argv[2]); std::ostringstream text; text << vectors.rdbuf();
            ArchipelagoJson::JsonValue rows; const std::string encoded = text.str();
            check(ArchipelagoJson::JsonParser(encoded).parse(rows, error));
            for (const auto& row : rows.arrayValue)
            {
                std::vector<std::string> upgrades, flags;
                for (const auto& value : FoundrySlotValidation::field(row, "upgrades").arrayValue) upgrades.push_back(value.stringValue);
                for (const auto& value : FoundrySlotValidation::field(row, "flags").arrayValue) flags.push_back(value.stringValue);
                const bool actual = APCampLoadout::validate(FoundrySlotValidation::field(row, "template").stringValue, upgrades, flags);
                check(actual == FoundrySlotValidation::field(row, "expected").boolValue);
            }
            std::cout << "PASS: " << rows.arrayValue.size() << " shared Python/native loadout cases\n";
        }
        std::cout << "PASS: production native v3 validation, exact profile, " << expectedRoots << " roots, loadout fields, identities, scaling and leash rejection\n";
        return 0;
    }
    catch (const std::exception& error) { std::cerr << error.what() << '\n'; return 1; }
}

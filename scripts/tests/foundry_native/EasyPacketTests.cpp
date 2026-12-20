#include "GameLogic/FoundrySlotValidation.h"
#include "GameLogic/APMapNames.h"
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>

int main(int argc, char** argv)
{
    try {
        if (argc != 2) throw std::runtime_error("Expected isolated Easy fixture");
        const char* keys[] = {"air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin", "boss"};
        const char* retail[] = {"GC_AirGeneral", "GC_LaserGeneral", "GC_SuperWeaponsGeneral", "GC_TankGeneral", "GC_NukeGeneral", "GC_Stealth", "GC_ChemGeneral", "GC_ChinaBoss"};
        for (int i = 0; i < 8; ++i) {
            if (!APMapNames::equal(APMapNames::retailLeaf(keys[i]), retail[i]) || !APMapNames::matches(keys[i], retail[i])) throw std::runtime_error("Retail map identity mismatch");
            for (int j = 0; j < 8; ++j) if (i != j && APMapNames::matches(keys[i], retail[j])) throw std::runtime_error("Cross-mission alias");
        }
        if (!APMapNames::matches("toxin", "gc_toxingeneral") || !APMapNames::matches("TOXIN", "gc_chemgeneral")
            || APMapNames::matches("toxin", "GC_ChemGeneralExtra") || APMapNames::matches("unknown", "GC_ChemGeneral")) throw std::runtime_error("Map alias regression");
        std::ifstream input(argv[1]); std::ostringstream text; text << input.rdbuf();
        ArchipelagoJson::JsonValue root; std::string error;
        if (!ArchipelagoJson::JsonParser(text.str()).parse(root, error)
            || !FoundrySlotValidation::validate(root, error)) throw std::runtime_error(error);
        const auto& maps = root.objectValue.at("maps");
        size_t camps = 0;
        for (const auto& pair : maps.objectValue) camps += pair.second.objectValue.at("clusters").arrayValue.size();
        auto& camp = root.objectValue.at("maps").objectValue.at("toxin").objectValue.at("clusters").arrayValue.at(0);
        if (camps != 1 || camp.objectValue.at("units").arrayValue.size() != 3) throw std::runtime_error("Expected one camp / three roots");
        for (const auto& unit : camp.objectValue.at("units").arrayValue)
            if (unit.objectValue.at("defenderTemplate").stringValue != "Chem_GLAVehicleTechnical") throw std::runtime_error("Wrong variant");
        auto bad = root;
        bad.objectValue["combatProfileHash"].stringValue = "wrong";
        if (FoundrySlotValidation::validate(bad, error)) throw std::runtime_error("Wrong profile accepted");
        bad = root;
        auto& units = bad.objectValue.at("maps").objectValue.at("toxin").objectValue.at("clusters").arrayValue.at(0).objectValue.at("units").arrayValue;
        units[1].objectValue["runtimeKey"] = units[0].objectValue.at("runtimeKey");
        if (FoundrySlotValidation::validate(bad, error)) throw std::runtime_error("Duplicate identity accepted");
        bad = root;
        bad.objectValue.at("maps").objectValue.at("toxin").objectValue.at("clusters").arrayValue.at(0).objectValue.at("tierScaling").objectValue.at("hpMult").numberValue = 9;
        if (FoundrySlotValidation::validate(bad, error)) throw std::runtime_error("Altered stats accepted");
        std::cout << "Production native validator: one Easy camp, three exact roots; malformed profile/identity/stats refused.\n";
        return 0;
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}

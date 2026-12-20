#include "GameLogic/FoundrySlotValidation.h"
#include "GameLogic/APMapNames.h"
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>

using ArchipelagoJson::JsonValue;
JsonValue read(const char* path) {
    std::ifstream file(path); std::ostringstream text; text << file.rdbuf();
    JsonValue value; std::string error;
    if (!file || !ArchipelagoJson::JsonParser(text.str()).parse(value, error)) throw std::runtime_error(error);
    return value;
}
bool same(const JsonValue& a, const JsonValue& b) {
    if (a.type != b.type) return false;
    switch (a.type) {
    case JsonValue::JSON_NULL: return true;
    case JsonValue::JSON_BOOL: return a.boolValue == b.boolValue;
    case JsonValue::JSON_NUMBER: return a.numberValue == b.numberValue;
    case JsonValue::JSON_STRING: return a.stringValue == b.stringValue;
    case JsonValue::JSON_ARRAY:
        if (a.arrayValue.size() != b.arrayValue.size()) return false;
        for (size_t i = 0; i < a.arrayValue.size(); ++i) if (!same(a.arrayValue[i], b.arrayValue[i])) return false;
        return true;
    case JsonValue::JSON_OBJECT:
        if (a.objectValue.size() != b.objectValue.size()) return false;
        for (const auto& pair : a.objectValue) {
            const auto it = b.objectValue.find(pair.first);
            if (it == b.objectValue.end() || !same(pair.second, it->second)) return false;
        }
        return true;
    }
    return false;
}
int main(int argc, char** argv) {
    try {
        if (argc != 3) throw std::runtime_error("Expected bridge payload and original exporter payload");
        auto actual = read(argv[1]), expected = read(argv[2]); std::string error;
        if (!FoundrySlotValidation::validate(actual, error)) throw std::runtime_error(error);
        for (const char* key : {"version", "logicModel", "seedId", "slotName", "sessionNonce", "sourceHash", "combatProfileHash", "combatProfile", "starterGenerals", "maps"}) {
            if (!actual.get(key) || !expected.get(key) || !same(*actual.get(key), *expected.get(key))) throw std::runtime_error(std::string("Data path changed ") + key);
        }
        const auto& camp = actual.objectValue.at("maps").objectValue.at("tank").objectValue.at("clusters").arrayValue.at(0);
        if (camp.objectValue.at("units").arrayValue.size() != 6 || camp.objectValue.at("requiredMissionGate").stringValue != "hold") throw std::runtime_error("Wrong roots or mission gate");
        if (!APMapNames::matches("tank", "GC_TankGeneral") || APMapNames::matches("toxin", "GC_TankGeneral")) throw std::runtime_error("Wrong retail map mapping");
        auto bad = actual; bad.objectValue["combatProfileHash"].stringValue = "wrong";
        if (FoundrySlotValidation::validate(bad, error)) throw std::runtime_error("Wrong profile accepted");
        bad = actual;
        bad.objectValue.at("maps").objectValue.at("tank").objectValue.at("clusters").arrayValue[0].objectValue.at("tierScaling").objectValue.at("hpMult").numberValue = 999;
        if (FoundrySlotValidation::validate(bad, error)) throw std::runtime_error("Changed stats accepted");
        bad = actual;
        bad.objectValue.at("maps").objectValue.at("tank").objectValue.at("clusters").arrayValue[0].objectValue.at("units").arrayValue[0].objectValue.at("upgrades").arrayValue.push_back(JsonValue());
        if (FoundrySlotValidation::validate(bad, error)) throw std::runtime_error("Invalid loadout accepted");
        std::cout << "Native production JSON/contract reader preserved six exact Tank roots, placements, gates, loadouts, frozen profile and session; negative cases refused.\n";
        return 0;
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}

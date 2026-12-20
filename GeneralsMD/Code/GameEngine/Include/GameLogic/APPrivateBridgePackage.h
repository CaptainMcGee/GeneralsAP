#pragma once
#include "GameLogic/ArchipelagoJson.h"
#include <string>
#include <map>

namespace APPrivateBridgePackage
{
    struct Contract
    {
        std::string packageId;
        std::map<std::string, std::string> hashes;
    };
    inline bool hex(const std::string& value, size_t length)
    {
        if (value.size() != length) return false;
        for (size_t i = 0; i < value.size(); ++i)
            if (!((value[i] >= '0' && value[i] <= '9') || (value[i] >= 'a' && value[i] <= 'f'))) return false;
        return true;
    }
    inline bool parse(const std::string& launchBytes, const std::string& packageBytes, Contract& result, bool syntheticOnly = false)
    {
        result = Contract();
        if (launchBytes.empty() || launchBytes.size() > 8192 || launchBytes != packageBytes) return false;
        ArchipelagoJson::JsonValue root;
        std::string error;
        if (!ArchipelagoJson::JsonParser(launchBytes).parse(root, error)
            || root.type != ArchipelagoJson::JsonValue::JSON_OBJECT || root.objectValue.size() != 5) return false;
        const ArchipelagoJson::JsonValue* schema = root.get("schemaVersion");
        const ArchipelagoJson::JsonValue* kind = root.get("kind");
        const ArchipelagoJson::JsonValue* id = root.get("packageId");
        const ArchipelagoJson::JsonValue* profile = root.get("profileRelativePath");
        const ArchipelagoJson::JsonValue* files = root.get("files");
        if (!schema || schema->type != ArchipelagoJson::JsonValue::JSON_NUMBER || schema->numberValue != 1
            || !kind || kind->type != ArchipelagoJson::JsonValue::JSON_STRING
            || kind->stringValue != (syntheticOnly ? "generalsap_synthetic_bridge_acceptance" : "generalsap_private_bridge_package")
            || !id || id->type != ArchipelagoJson::JsonValue::JSON_STRING || !hex(id->stringValue, 32)
            || !profile || profile->type != ArchipelagoJson::JsonValue::JSON_STRING || profile->stringValue != "UserData/Archipelago"
            || !files || files->type != ArchipelagoJson::JsonValue::JSON_OBJECT || files->objectValue.size() != 4) return false;
        Contract checked;
        checked.packageId = id->stringValue;
        const char* names[] = { "GeneralsAPBridge.exe", "GeneralsAPBridge.dll", "GeneralsAPBridge.deps.json", "GeneralsAPBridge.runtimeconfig.json" };
        for (size_t i = 0; i < 4; ++i)
        {
            const ArchipelagoJson::JsonValue* digest = files->get(names[i]);
            if (!digest || digest->type != ArchipelagoJson::JsonValue::JSON_STRING || !hex(digest->stringValue, 64)) return false;
            checked.hashes[names[i]] = digest->stringValue;
        }
        result = checked;
        return true;
    }
}

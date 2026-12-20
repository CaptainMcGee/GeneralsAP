#pragma once
#include "GameLogic/APPromotionRegistry.h"
#include "GameLogic/ArchipelagoJson.h"
#include <set>

namespace APPromotionPolicy {
using ArchipelagoJson::JsonValue;

inline bool isShuffled(const std::string& mode)
{ return mode == "shuffled" || mode == "shuffled_optional"; }

inline bool accepts(const std::string& mode, const APPromotionRegistry::Entry* row)
{ return row && (mode == "shuffled_optional" || (mode == "shuffled" && !row->optionalOnly)); }

inline const char* permissionText(const std::string& key) { return key.c_str(); }
template<class String> inline const char* permissionText(const String& key) { return key.str(); }

inline bool readMode(const JsonValue& root, std::string& mode, std::string& error)
{
    const JsonValue* policy = root.get("promotionPolicy");
    mode = "earned"; // Legacy v3 exports preserve native purchases, never shuffled grants.
    if (!policy) return true;
    const JsonValue* version = policy->get("schemaVersion");
    const JsonValue* value = policy->get("mode");
    if (policy->type != JsonValue::JSON_OBJECT || policy->objectValue.size() != 2
        || !version || version->type != JsonValue::JSON_NUMBER
        || !value || value->type != JsonValue::JSON_STRING
        || !((version->numberValue == 1 && (value->stringValue == "earned" || value->stringValue == "shuffled"))
             || (version->numberValue == 2 && value->stringValue == "shuffled_optional")))
    { error = "unsupported promotion policy"; return false; }
    mode = value->stringValue;
    return true;
}

template<class String> inline bool readSaved(const JsonValue& root, std::set<String>& permissions,
    std::string& mode, std::string& error)
{
    mode = "earned";
    const JsonValue* value = root.get("promotionMode");
    if (value)
    {
        if (value->type != JsonValue::JSON_STRING || (value->stringValue != "earned" && !isShuffled(value->stringValue)))
        { error = "invalid saved promotion mode"; return false; }
        mode = value->stringValue;
    }
    std::set<String> staged;
    const JsonValue* array = root.get("receivedPromotions");
    if (array)
    {
        if (array->type != JsonValue::JSON_ARRAY || array->arrayValue.size() > APPromotionRegistry::Count)
        { error = "invalid saved promotions"; return false; }
        for (const auto& key : array->arrayValue)
            if (key.type != JsonValue::JSON_STRING || !accepts(mode, APPromotionRegistry::find(key.stringValue))
                || !staged.insert(String(key.stringValue.c_str())).second)
            { error = "invalid or duplicate saved promotion"; return false; }
    }
    if (!isShuffled(mode) && !staged.empty())
    { error = "earned profile contains shuffled promotions"; return false; }
    for (const auto& key : staged)
    {
        const auto* entry = APPromotionRegistry::find(permissionText(key));
        if (entry && entry->previousKey[0] && !staged.count(String(entry->previousKey)))
        { error = "saved promotion is missing an earlier level"; return false; }
    }
    permissions.swap(staged);
    return true;
}
}

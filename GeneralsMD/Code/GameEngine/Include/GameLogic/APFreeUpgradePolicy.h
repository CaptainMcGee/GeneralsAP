#pragma once
#include "GameLogic/APFreeUpgradeRegistry.h"
#include "GameLogic/APRosterPolicy.h"
#include "GameLogic/ArchipelagoJson.h"
#include <set>

namespace APFreeUpgradePolicy {
using ArchipelagoJson::JsonValue;
inline int catalogVersion(const std::string& mode) { return APRosterPolicy::modern(mode)?4:mode == "free-v3" ? 3 : mode == "free-v2" ? 2 : mode == "free" ? 1 : 0; }
inline bool accepts(const std::string& mode, const APFreeUpgradeRegistry::Entry* entry)
{ return !APRosterPolicy::modern(mode) && entry && catalogVersion(mode) >= entry->catalogVersion; }
inline bool acceptsReceipt(const std::string& mode, const APFreeUpgradeRegistry::Entry* entry)
{ return accepts(mode, entry) && !entry->requiredGroup[0]; }
inline bool readMode(const JsonValue& root, std::string& mode, std::string& error)
{
    mode = "legacy"; // Compatibility only, not an exposed paid-research option.
    const JsonValue* p = root.get("upgradePolicy");
    if (!p) return true;
    if(APRosterPolicy::integer(p->get("schemaVersion"),4,4)){
        if(!APRosterPolicy::validate(root,error))return false;mode=APRosterPolicy::mode(root);return true;
    }
    const JsonValue* v = p->get("schemaVersion"), *d = p->get("delivery");
    if (p->type != JsonValue::JSON_OBJECT || p->objectValue.size() != 2
        || !v || v->type != JsonValue::JSON_NUMBER || (v->numberValue != 1 && v->numberValue != 2 && v->numberValue != 3)
        || !d || d->type != JsonValue::JSON_STRING || d->stringValue != "free")
    { error = "unsupported free upgrade policy"; return false; }
    mode = v->numberValue == 3 ? "free-v3" : v->numberValue == 2 ? "free-v2" : "free";
    return true;
}
template<class String> inline bool readSaved(const JsonValue& root, std::set<String>& received,
    std::string& mode, std::string& error)
{
    mode = "legacy";
    const JsonValue* p = root.get("upgradeMode");
    if (p)
    {
        if (p->type != JsonValue::JSON_STRING || (p->stringValue != "legacy" && !catalogVersion(p->stringValue)))
        { error = "invalid saved upgrade delivery"; return false; }
        mode = p->stringValue;
    }
    std::set<String> staged;
    const JsonValue* a = root.get("receivedUpgrades");
    if (a)
    {
        if (a->type != JsonValue::JSON_ARRAY || a->arrayValue.size() > (APRosterPolicy::modern(mode)?sizeof(APRosterCatalog::Upgrades)/sizeof(APRosterCatalog::Upgrades[0]):sizeof(APFreeUpgradeRegistry::Entries)/sizeof(APFreeUpgradeRegistry::Entries[0])))
        { error = "invalid saved upgrade entitlements"; return false; }
        for (const auto& k : a->arrayValue)
            if (k.type != JsonValue::JSON_STRING || (APRosterPolicy::modern(mode)?!APRosterPolicy::receipt(mode,k.stringValue):!acceptsReceipt(mode, APFreeUpgradeRegistry::find(k.stringValue)))
                || !staged.insert(String(k.stringValue.c_str())).second)
            { error = "unknown or duplicate saved upgrade entitlement"; return false; }
    }
    if (!catalogVersion(mode) && !staged.empty())
    { error = "legacy profile contains free upgrades"; return false; }
    if(APRosterPolicy::modern(mode)&&a)for(const auto& k:a->arrayValue){
        const std::string key=k.stringValue;
        if(key.size()>7&&key.substr(key.size()-7)==".level2"&&!staged.count(String((key.substr(0,key.size()-1)+"1").c_str()))){error="missing previous research level";return false;}
        if(root.get("startingGenerals")){
            bool applicable=false;for(const auto& r:APRosterCatalog::Upgrades)if(key==r.key&&APRosterPolicy::selected(root,r.general))applicable=true;
            if(!applicable){error="saved research outside selected generals";return false;}
        }
    }
    received.swap(staged);
    return true;
}
inline const char* model(bool free, bool shuffled)
{
    return free ? (shuffled ? "generalszh-foundry-free-upgrades-promotions-v1" : "generalszh-foundry-free-upgrades-v1")
        : (shuffled ? "generalszh-foundry-promotions-v1" : "generalszh-foundry-v1");
}
inline const char* model(const std::string& mode, bool shuffled)
{
    return mode == "free-v3" ? (shuffled ? "generalszh-foundry-free-upgrades-promotions-v3" : "generalszh-foundry-free-upgrades-v3")
        : mode == "free-v2" ? (shuffled ? "generalszh-foundry-free-upgrades-promotions-v2" : "generalszh-foundry-free-upgrades-v2")
        : model(mode == "free", shuffled);
}
}

#pragma once

#include "GameLogic/ArchipelagoJson.h"
#include "GameLogic/APPromotionPolicy.h"
#include "GameLogic/APFreeUpgradePolicy.h"
#include "GameLogic/APMoneyPolicy.h"
#include "GameLogic/APIndividualUnits.h"
#include "GameLogic/APWorkRewards.h"
#include "GameLogic/APSupplyEconomy.h"
#include "GameLogic/APUnitSupport.h"
#include "GameLogic/APSequentialTraps.h"
#include "GameLogic/APReinforcements.h"
#include "GameLogic/APMissionEntry.h"
#include "GameLogic/APExpandedRewards.h"
#include "GameLogic/APFillerPolicy.h"
#include <algorithm>
#include <climits>
#include <fstream>
#include <iomanip>
#include <set>
#include <sstream>
#include <windows.h>

// The engine and isolated tests share these admission, receipt and file operations.
namespace ArchipelagoProgress {
using ArchipelagoJson::JsonValue;
using ArchipelagoJson::JsonParser;

struct Identity
{
    std::string seed, slot;
    Identity(const std::string& s = "", const std::string& p = "") : seed(s), slot(p) {}
    bool bound() const { return !seed.empty() && !slot.empty(); }
};

inline bool admitIdentity(const Identity& current, const Identity& incoming, bool unboundProgress, std::string& error)
{
    if (!incoming.bound()) { error = "missing stable seed/slot identity"; return false; }
    if (current.bound())
    {
        if (current.seed != incoming.seed || current.slot != incoming.slot)
        { error = "seed/slot mismatch; existing progress preserved"; return false; }
    }
    else if (!current.seed.empty() || !current.slot.empty() || unboundProgress)
    { error = "unbound legacy progress requires explicit migration"; return false; }
    return true;
}

inline bool admitSeedStarters(const std::set<int>& currentStarters, const std::set<int>& unlocked,
    const std::set<int>& selected, bool bound, std::string& error)
{
    if (selected.empty() || (bound && currentStarters != selected)
        || !std::includes(selected.begin(), selected.end(), currentStarters.begin(), currentStarters.end())
        || !std::includes(selected.begin(), selected.end(), unlocked.begin(), unlocked.end()))
    {
        error = "seed starter selection conflicts with existing generals; use an explicitly fresh profile";
        return false;
    }
    return true;
}

inline bool isString(const JsonValue* v) { return v && v->type == JsonValue::JSON_STRING && v->stringValue.find('\0') == std::string::npos; }
inline bool isInt(const JsonValue* v, double low = INT_MIN, double high = INT_MAX)
{ return v && v->type == JsonValue::JSON_NUMBER && std::isfinite(v->numberValue) && v->numberValue >= low && v->numberValue <= high && std::floor(v->numberValue) == v->numberValue; }
inline const std::string& stringField(const JsonValue& v, const char* key) { return v.get(key)->stringValue; }
inline int intField(const JsonValue& v, const char* key) { return (int)v.get(key)->numberValue; }

inline void writeEscaped(std::ostream& out, const std::string& s)
{
    const char* hex = "0123456789abcdef";
    for (size_t i = 0; i < s.size(); ++i)
    {
        const unsigned char c = (unsigned char)s[i];
        if (c == '"' || c == '\\') out << '\\' << (char)c;
        else if (c < 0x20) out << "\\u00" << hex[c >> 4] << hex[c & 15];
        else out << (char)c;
    }
}

inline void writeJson(std::ostream& out, const JsonValue& value)
{
    switch (value.type)
    {
    case JsonValue::JSON_NULL: out << "null"; break;
    case JsonValue::JSON_BOOL: out << (value.boolValue ? "true" : "false"); break;
    case JsonValue::JSON_NUMBER: out << std::setprecision(17) << value.numberValue; break;
    case JsonValue::JSON_STRING: out << '"'; writeEscaped(out, value.stringValue); out << '"'; break;
    case JsonValue::JSON_ARRAY:
        out << '[';
        for (size_t i = 0; i < value.arrayValue.size(); ++i) { if (i) out << ','; writeJson(out, value.arrayValue[i]); }
        out << ']'; break;
    case JsonValue::JSON_OBJECT:
        out << '{';
        for (std::map<std::string, JsonValue>::const_iterator it = value.objectValue.begin(); it != value.objectValue.end(); ++it)
        { if (it != value.objectValue.begin()) out << ','; out << '"'; writeEscaped(out, it->first); out << "\":"; writeJson(out, it->second); }
        out << '}'; break;
    }
}
inline std::string jsonText(const JsonValue& v) { std::ostringstream out; writeJson(out, v); return out.str(); }

template<class String> inline void stringSet(const JsonValue& doc, const char* key, std::set<String>& out)
{
    std::set<String> staged;
    const std::vector<JsonValue>& values = doc.get(key)->arrayValue;
    for (size_t i = 0; i < values.size(); ++i) staged.insert(String(values[i].stringValue.c_str()));
    out.swap(staged);
}

template<class String> inline bool parseSmokeChecks(const std::string& text, std::set<String>& out, std::string& error)
{
    JsonValue doc;
    if (!JsonParser(text).parse(doc, error)) return false;
    const JsonValue* checks = doc.get("completedChecks");
    if (!checks || checks->type != JsonValue::JSON_ARRAY)
    { error = "smoke completedChecks must be a top-level array"; return false; }
    for (size_t i = 0; i < checks->arrayValue.size(); ++i)
        if (!isString(&checks->arrayValue[i]) || checks->arrayValue[i].stringValue.empty())
        { error = "smoke completedChecks entries must be non-empty strings without NUL"; return false; }
    stringSet(doc, "completedChecks", out);
    return true;
}

inline void intSet(const JsonValue& doc, const char* key, std::set<int>& out)
{
    std::set<int> staged;
    const std::vector<JsonValue>& values = doc.get(key)->arrayValue;
    for (size_t i = 0; i < values.size(); ++i) staged.insert((int)values[i].numberValue);
    out.swap(staged);
}

inline bool isVictoryMedalKey(const std::string& key)
{
    return key == "air_force" || key == "laser" || key == "superweapon" || key == "tank"
        || key == "nuke" || key == "stealth" || key == "toxin";
}

template<class String> inline bool readVictoryMedals(const JsonValue& doc, std::set<String>& out, std::string& error)
{
    std::set<String> staged;
    const JsonValue* values = doc.get("receivedVictoryMedals");
    if (values)
    {
        if (values->type != JsonValue::JSON_ARRAY || values->arrayValue.size() > 7)
        { error = "invalid receivedVictoryMedals array"; return false; }
        for (size_t i = 0; i < values->arrayValue.size(); ++i)
        {
            const JsonValue& value = values->arrayValue[i];
            if (!isString(&value) || !isVictoryMedalKey(value.stringValue)
                || !staged.insert(String(value.stringValue.c_str())).second)
            { error = "invalid or duplicate victory medal"; return false; }
        }
    }
    out.swap(staged); // Optional in older bridge sessions and version-5 saves.
    return true;
}

template<class String> inline bool hasAllVictoryMedals(const std::set<String>& medals, int required = 7)
{
    const char* keys[] = { "air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin" };
    const int target = required <= 0 ? 7 : (required > 7 ? 7 : required);
    int owned = 0;
    for (size_t i = 0; i < 7; ++i)
        if (medals.find(String(keys[i])) != medals.end()) ++owned;
    return owned >= target;
}

inline bool validateProgress(const JsonValue& doc, bool saved, std::string& error)
{
    if (doc.type != JsonValue::JSON_OBJECT) { error = "progress must be a JSON object"; return false; }
    APMissionEntry::Policy entryPolicy;std::set<std::string> missionEntries;
    if(!APMissionEntry::read(doc,entryPolicy,error)||!APMissionEntry::readEntries(doc,entryPolicy,missionEntries,error))return false;
    APMoneyPolicy::Policy money;
    std::set<int> moneyIds;
    if (!(saved ? APMoneyPolicy::saved(doc,money,moneyIds,error) : APMoneyPolicy::read(doc,money,error))) return false;
    APIndividualUnits::Policy unitPolicy;
    APReinforcements::Policy reinforcementPolicy;APReinforcements::State reinforcementState;
    if(!APReinforcements::read(doc,reinforcementPolicy,error)
       ||(saved&&!APReinforcements::saved(doc,reinforcementPolicy,reinforcementState,error)))return false;
    if(!saved&&doc.get("receivedReinforcements")){error="Inbound cannot assert saved reinforcement ownership";return false;}
    if(!APReinforcements::selection(reinforcementPolicy,[&](int g){return APIndividualUnits::selected(doc,g);})){error="Wrong-general reinforcement policy";return false;}
    std::set<std::string> unitItems;
    if(!APIndividualUnits::read(doc,unitPolicy,error)
        || (saved && !APIndividualUnits::saved(doc,unitPolicy,unitItems,error))) return false;
    if(!saved && doc.get("receivedUnitItems")) {error="Inbound cannot assert saved individual-unit ownership";return false;}
    APSupplyEconomy::Policy supply;std::set<int> supplyYield,supplyReserve;
    if(!APSupplyEconomy::read(doc,supply,error)||(saved&&!APSupplyEconomy::saved(doc,supply,supplyYield,supplyReserve,error)))return false;
    if(!saved&&doc.get("receivedSupplyEconomy")){error="Inbound cannot assert supply ownership";return false;}
    APWorkRewards::Policy work;std::set<int> production,repairs;
    if(!APWorkRewards::read(doc,work,error) || (saved && !APWorkRewards::saved(doc,work,production,repairs,error)))return false;
    if(!saved && doc.get("receivedWorkRewards")){error="Inbound cannot assert saved work reward ownership";return false;}
    APUnitSupport::Policy support;std::set<int> supportIds[4];
    if(!APUnitSupport::read(doc,support,error)||(saved&&!APUnitSupport::saved(doc,support,supportIds,error)))return false;
    if(!saved&&doc.get("receivedUnitSupport")){error="Inbound cannot assert saved support ownership";return false;}
    APSequentialTraps::Policy traps;APSequentialTraps::State trapState;
    if(!APSequentialTraps::read(doc,traps,error))return false;
    if(!saved&&doc.get("trapState")){error="Inbound cannot assert saved trap timing";return false;}
    APExpandedRewards::Policy expandedRewards;std::set<int> expandedIds[3];
    if(!APExpandedRewards::read(doc,expandedRewards,error)||(saved&&!APExpandedRewards::saved(doc,expandedRewards,expandedIds,error)))return false;
    if(!saved&&doc.get("receivedExpandedRewards")){error="Inbound cannot assert saved expanded reward ownership";return false;}
    APFillerPolicy::Policy fillerPolicy;std::set<int> fillerCashIds,fillerXpIds;
    if(!APFillerPolicy::read(doc,fillerPolicy,error)||(saved&&!APFillerPolicy::saved(doc,fillerPolicy,fillerCashIds,fillerXpIds,error)))return false;
    if(!saved&&doc.get("receivedFillerRewards")){error="Inbound cannot assert saved filler ownership";return false;}
    std::set<std::string> medals;
    if (!readVictoryMedals(doc, medals, error)) return false;
    std::set<std::string> promotions;
    std::string promotionMode;
    if (!APPromotionPolicy::readSaved(doc, promotions, promotionMode, error)) return false;
    std::set<std::string> upgrades;
    std::string upgradeMode;
    if (!APFreeUpgradePolicy::readSaved(doc, upgrades, upgradeMode, error)) return false;
    const char* strings[] = { "seedId", "slotName", saved ? "lastImportedSessionNonce" : "sessionNonce" };
    for (size_t i = 0; i < 3; ++i)
        if (!isString(doc.get(strings[i]))) { error = std::string("invalid string: ") + strings[i]; return false; }
    if (stringField(doc, "seedId").empty() != stringField(doc, "slotName").empty())
    { error = "incomplete seed/slot identity"; return false; }
    if (!saved && stringField(doc, "seedId").empty()) { error = "inbound identity is required"; return false; }
    const char* stringArrays[] = { "unlockedUnits", "unlockedBuildings", "unlockedGroupIds", "completedChecks" };
    for (size_t i = 0; i < 4; ++i)
    {
        const JsonValue* a = doc.get(stringArrays[i]);
        if (!a || a->type != JsonValue::JSON_ARRAY) { error = std::string("invalid array: ") + stringArrays[i]; return false; }
        for (size_t j = 0; j < a->arrayValue.size(); ++j)
            if (!isString(&a->arrayValue[j]) || a->arrayValue[j].stringValue.empty()) { error = "invalid string array entry"; return false; }
    }
    const char* intArrays[] = { "unlockedGenerals", "startingGenerals", "completedLocations" };
    for (size_t i = 0; i < 3; ++i)
    {
        const JsonValue* a = doc.get(intArrays[i]);
        if (!a || a->type != JsonValue::JSON_ARRAY) { error = std::string("invalid array: ") + intArrays[i]; return false; }
        for (size_t j = 0; j < a->arrayValue.size(); ++j)
            if (!isInt(&a->arrayValue[j], 0, i < 2 ? 8 : INT_MAX)) { error = "invalid integer array entry"; return false; }
    }
    const char* futureArrays[] = { "capturedBuildingState", "supplyPileState" };
    for (size_t i = 0; i < 2; ++i)
        if (!doc.get(futureArrays[i]) || doc.get(futureArrays[i])->type != JsonValue::JSON_ARRAY)
        { error = "missing future-state array"; return false; }
    const JsonValue* options = doc.get("sessionOptions");
    if (!options || options->type != JsonValue::JSON_OBJECT || !isInt(options->get("startingCashBonus"), 0)
        || !options->get("productionMultiplier") || options->get("productionMultiplier")->type != JsonValue::JSON_NUMBER
        || options->get("productionMultiplier")->numberValue <= 0 || options->get("productionMultiplier")->numberValue > 1000
        || !options->get("disableZoomLimit") || options->get("disableZoomLimit")->type != JsonValue::JSON_BOOL
        || !options->get("starterGenerals") || options->get("starterGenerals")->type != JsonValue::JSON_ARRAY)
    { error = "invalid session options"; return false; }
    const std::vector<JsonValue>& starters = options->get("starterGenerals")->arrayValue;
    for (size_t i = 0; i < starters.size(); ++i)
        if (!isInt(&starters[i], 0, 8)) { error = "invalid starter general"; return false; }
    if (!saved && doc.get("seedStarterGenerals"))
    {
        const JsonValue* selected = doc.get("seedStarterGenerals");
        if (selected->type != JsonValue::JSON_ARRAY || selected->arrayValue.empty())
        { error = "invalid seed starter selection"; return false; }
        std::set<int> seedStarters;
        for (size_t i = 0; i < selected->arrayValue.size(); ++i)
        {
            const JsonValue& id = selected->arrayValue[i];
            if (!isInt(&id, 0, 8) || !seedStarters.insert((int)id.numberValue).second)
            { error = "invalid or duplicate seed starter ID"; return false; }
        }
        std::set<int> optionStarters, starting, unlocked;
        intSet(*options, "starterGenerals", optionStarters);
        intSet(doc, "startingGenerals", starting);
        intSet(doc, "unlockedGenerals", unlocked);
        if (optionStarters != seedStarters || starting != seedStarters || (!entryPolicy.enabled() && unlocked != seedStarters))
        { error = "seed starter selection disagrees with inbound grants/options"; return false; }
    }
    if(entryPolicy.enabled()) {
        std::set<int> starting,unlocked,optionStarters;
        intSet(doc,"startingGenerals",starting);intSet(doc,"unlockedGenerals",unlocked);intSet(*options,"starterGenerals",optionStarters);
        if(starting!=entryPolicy.startingGenerals||optionStarters!=starting
            ||!std::includes(unlocked.begin(),unlocked.end(),entryPolicy.startingGenerals.begin(),entryPolicy.startingGenerals.end())
            ||!std::includes(entryPolicy.enabledGenerals.begin(),entryPolicy.enabledGenerals.end(),unlocked.begin(),unlocked.end())
            ||stringField(doc,"seedId").empty()) {error="Mission entry ownership/starter mismatch";return false;}
    }
    if (saved)
    {
        const int expectedVersion = (expandedRewards.enabled()||fillerPolicy.enabled())?14:(supply.enabled()?13:entryPolicy.enabled()?12:reinforcementPolicy.enabled()?11:traps.enabled()?10:support.enabled()?9:work.enabled()?8:unitPolicy.enabled()?7:money.enabled() ? 6 : 5);
        if (!isInt(doc.get("version")) || intField(doc, "version") != expectedVersion)
        { error = "legacy/unknown save version: preserve file, explicit migration required"; return false; }
        if (!isInt(doc.get("lastAppliedReceivedItemSequence"), -1)
            || !isInt(doc.get("localFallbackUnlockSeed"), 0, UINT_MAX)
            || !isInt(doc.get("localFallbackConsumedCount"), 0)
            || !doc.get("missionStartOptionsApplied") || doc.get("missionStartOptionsApplied")->type != JsonValue::JSON_BOOL)
        { error = "invalid saved cursor/options"; return false; }
    }
    if(saved && !moneyIds.empty() && *moneyIds.rbegin()>intField(doc,"lastAppliedReceivedItemSequence"))
    {error="Money receipt exceeds saved cursor";return false;}
    if(saved && !unitItems.empty() && intField(doc,"lastAppliedReceivedItemSequence")<0)
    {error="Individual-unit items require a saved receipt cursor";return false;}
    if(money.enabled() && intField(*options,"startingCashBonus")!=0)
    {error="New money policy cannot use legacy cash total";return false;}
    if(money.enabled() && stringField(doc,"seedId").empty())
    {error="Money policy requires a bound seed/player";return false;}
    if(unitPolicy.enabled() && stringField(doc,"seedId").empty())
    {error="Individual-unit policy requires a bound seed/player";return false;}
    if(work.enabled() && (stringField(doc,"seedId").empty() || options->get("productionMultiplier")->numberValue!=1))
    {error="Work policy requires bound seed/player and neutral legacy production total";return false;}
    if(saved && ((!production.empty() && *production.rbegin()>intField(doc,"lastAppliedReceivedItemSequence"))
        || (!repairs.empty() && *repairs.rbegin()>intField(doc,"lastAppliedReceivedItemSequence"))))
    {error="Work reward exceeds saved receipt cursor";return false;}
    for(int n:production)if(moneyIds.count(n)){error="Money/work receipt identity collision";return false;}
    for(int n:repairs)if(moneyIds.count(n)){error="Money/work receipt identity collision";return false;}
    if(support.enabled()&&stringField(doc,"seedId").empty()){error="Support policy requires a bound seed/player";return false;}
    if(saved)for(int i=0;i<4;++i)for(int n:supportIds[i])
        if(n>intField(doc,"lastAppliedReceivedItemSequence")||moneyIds.count(n)||production.count(n)||repairs.count(n)){
            error="Support receipt exceeds cursor or conflicts with another reward";return false;
        }
    if(traps.enabled()&&stringField(doc,"seedId").empty()){error="Traps require bound seed/player";return false;}
    if(saved){
        if(!APSequentialTraps::saved(doc,traps,stringField(doc,"seedId"),stringField(doc,"slotName"),trapState,error))return false;
        for(const auto& e:trapState){
            bool collision=moneyIds.count(e.sequence)||production.count(e.sequence)||repairs.count(e.sequence);
            for(int i=0;i<4;++i)collision|=supportIds[i].count(e.sequence)!=0;
            if(collision||e.sequence>intField(doc,"lastAppliedReceivedItemSequence")){error="Trap receipt conflicts with saved cursor/history";return false;}
        }
    }
    if(reinforcementPolicy.enabled()&&stringField(doc,"seedId").empty()){error="Reinforcements require a bound seed/player";return false;}
    if(saved)for(const auto& r:reinforcementState){
        bool collision=moneyIds.count(r.first)||production.count(r.first)||repairs.count(r.first);
        for(int i=0;i<4;++i)collision|=supportIds[i].count(r.first)!=0;
        for(const auto& t:trapState)collision|=t.sequence==r.first;
        if(collision||r.first>intField(doc,"lastAppliedReceivedItemSequence")){error="Reinforcement conflicts with saved history/cursor";return false;}
    }
    if(supply.enabled()&&stringField(doc,"seedId").empty()){error="Supply requires bound identity";return false;}
    if(saved)for(const auto* ids:{&supplyYield,&supplyReserve})for(int n:*ids){
        bool collision=moneyIds.count(n)||production.count(n)||repairs.count(n)||reinforcementState.count(n);
        for(int i=0;i<4;++i)collision|=supportIds[i].count(n)!=0;
        for(const auto& t:trapState)collision|=t.sequence==n;
        if(collision||n>intField(doc,"lastAppliedReceivedItemSequence")){error="Supply receipt conflicts with history/cursor";return false;}
    }
    if((expandedRewards.enabled()||fillerPolicy.enabled())&&stringField(doc,"seedId").empty()){error="Expanded/filler policies require bound identity";return false;}
    if(saved){
        auto checkSeq=[&](int n){
            bool collision=moneyIds.count(n)||production.count(n)||repairs.count(n)||reinforcementState.count(n)||supplyYield.count(n)||supplyReserve.count(n);
            for(int i=0;i<4;++i)collision|=supportIds[i].count(n)!=0;
            for(const auto& t:trapState)collision|=t.sequence==n;
            return !collision&&n<=intField(doc,"lastAppliedReceivedItemSequence");
        };
        for(int i=0;i<3;++i)for(int n:expandedIds[i]){
            if(!checkSeq(n)||fillerCashIds.count(n)||fillerXpIds.count(n)){error="Expanded receipt conflicts with history/cursor";return false;}
        }
        for(int n:fillerCashIds)if(!checkSeq(n)){error="Filler cash receipt conflicts with history/cursor";return false;}
        for(int n:fillerXpIds)if(!checkSeq(n)){error="Filler xp receipt conflicts with history/cursor";return false;}
    }
    return true;
}

struct Receipt { int sequence; std::string kind, groupId; };
inline bool parseInbound(const std::string& text, JsonValue& out, std::vector<Receipt>& receipts, std::string& error)
{
    JsonValue staged;
    if (!JsonParser(text).parse(staged, error) || !validateProgress(staged, false, error)) return false;
    if (!isInt(staged.get("bridgeVersion")) || intField(staged, "bridgeVersion") != 1
        || !isInt(staged.get("slotDataVersion"), 0) || !isString(staged.get("slotDataPath")) || !isString(staged.get("slotDataHash")))
    { error = "invalid bridge/slot-data metadata"; return false; }
    const JsonValue* items = staged.get("receivedItems");
    if (!items || items->type != JsonValue::JSON_ARRAY) { error = "invalid receivedItems"; return false; }
    std::vector<Receipt> parsed;
    APMissionEntry::Policy entryPolicy;
    if(!APMissionEntry::read(staged,entryPolicy,error))return false;
    std::set<int> entryGenerals;std::set<std::string> entryKeys;
    if(entryPolicy.enabled()){
        entryGenerals=entryPolicy.startingGenerals;
        for(const auto& pr:entryPolicy.startingPairs)entryKeys.insert(APMissionEntry::entryKey(entryPolicy,pr.general,pr.opponent));
    }
    std::set<int> indices;
    const std::string promotionMode = isString(staged.get("promotionMode")) ? stringField(staged, "promotionMode") : "earned";
    const std::string upgradeMode = isString(staged.get("upgradeMode")) ? stringField(staged, "upgradeMode") : "legacy";
    for (size_t i = 0; i < items->arrayValue.size(); ++i)
    {
        const JsonValue& item = items->arrayValue[i];
        if (!isInt(item.get("sequence"), 0) || !isString(item.get("kind")) || !isString(item.get("groupId")))
        { error = "invalid receipt"; return false; }
        Receipt r = { intField(item, "sequence"), stringField(item, "kind"), stringField(item, "groupId") };
        if(r.kind=="unlock_general"||r.kind=="unlock_entry"){
            int id=APMissionEntry::itemId(entryPolicy,r.kind,r.groupId);
            if(id<0||!isInt(item.get("apItemId"),id,id)){error="Invalid seed-bound mission entry receipt";return false;}
            if(r.kind=="unlock_general")entryGenerals.insert(APMissionEntry::generalIndex(r.groupId));else entryKeys.insert(r.groupId);
        }
        if(r.kind=="grant_reinforcement"){
            APReinforcements::Policy p;
            if(!APReinforcements::read(staged,p,error)||!APReinforcements::receipt(item,p)){
                error="Invalid seed-bound reinforcement receipt";return false;
            }
        }
        if(r.kind=="queue_trap"){
            APSequentialTraps::Policy traps;
            if(!APSequentialTraps::read(staged,traps,error)||!APSequentialTraps::receipt(item,traps)){error="Invalid seed-bound trap receipt";return false;}
        }
        if(r.kind=="grant_support"){
            APUnitSupport::Policy support;
            if(!APUnitSupport::read(staged,support,error)||!APUnitSupport::receipt(item,support)){error="Invalid seed-bound discount/capture receipt";return false;}
        }
        if(r.kind=="grant_supply"){
            APSupplyEconomy::Policy p;if(!APSupplyEconomy::read(staged,p,error)||!APSupplyEconomy::receipt(item,p)){
                error="Invalid supply receipt";return false;}
        }
        if(r.kind=="grant_expanded"){
            APExpandedRewards::Policy p;if(!APExpandedRewards::read(staged,p,error)||!APExpandedRewards::receipt(item,p)){
                error="Invalid expanded reward receipt";return false;}
        }
        if(r.kind=="grant_filler"){
            APFillerPolicy::Policy p;if(!APFillerPolicy::read(staged,p,error)||!APFillerPolicy::receipt(item,p)){
                error="Invalid filler reward receipt";return false;}
        }
        if(r.kind=="grant_work"){
            APWorkRewards::Policy work;
            if(!APWorkRewards::read(staged,work,error) || !APWorkRewards::receipt(item,work)){
                error="Invalid seed-bound work reward receipt";return false;
            }
        }
        if(r.kind=="unlock_unit"){
            APIndividualUnits::Policy policy;
            if(!APIndividualUnits::read(staged,policy,error)
                || !APIndividualUnits::available(policy,r.groupId,[&](int g){return APIndividualUnits::selected(staged,g);})
                || !isInt(item.get("apItemId"),APIndividualUnits::itemId(policy,r.groupId),APIndividualUnits::itemId(policy,r.groupId))){
                error="Invalid seed-bound individual-unit receipt";return false;
            }
        }
        if(r.kind=="grant_money") {
            APMoneyPolicy::Policy money;
            if(!APMoneyPolicy::read(staged,money,error) || !APMoneyPolicy::receipt(item,money))
            {error="Invalid seed-bound money receipt";return false;}
        }
        if (r.kind == "grant_promotion" && (!isString(staged.get("promotionMode"))
            || !APPromotionPolicy::accepts(promotionMode, APPromotionRegistry::find(r.groupId))
            || (promotionMode == "shuffled_optional"
                && (!isInt(item.get("apItemId"), 0) || intField(item, "apItemId") != APPromotionRegistry::find(r.groupId)->itemId))))
        { error = "unsupported promotion receipt"; return false; }
        if (r.kind == "grant_upgrade" && APRosterPolicy::modern(upgradeMode)) {
            const auto* row=APRosterPolicy::receipt(upgradeMode,r.groupId);
            bool selected=false;for(const auto& e:APRosterCatalog::Upgrades)if(e.key==r.groupId&&APRosterPolicy::selected(staged,e.general))selected=true;
            if(!row||!selected||!isInt(item.get("apItemId"),row->itemId,row->itemId)){error="unsupported scoped research receipt";return false;}
        }
        else if (r.kind == "grant_upgrade" && (!APFreeUpgradePolicy::acceptsReceipt(upgradeMode, APFreeUpgradeRegistry::find(r.groupId))
            || !isString(staged.get("upgradeMode"))
            || !isInt(item.get("apItemId"), 0) || intField(item, "apItemId") != APFreeUpgradeRegistry::find(r.groupId)->itemId))
        { error = "unsupported free upgrade receipt"; return false; }
        if (!indices.insert(r.sequence).second) { error = "duplicate receipt sequence"; return false; }
        parsed.push_back(r);
    }
    std::sort(parsed.begin(), parsed.end(), [](const Receipt& a, const Receipt& b) { return a.sequence < b.sequence; });
    if(entryPolicy.enabled()){
        std::set<int> declared;std::set<std::string> declaredEntries;
        intSet(staged,"unlockedGenerals",declared);
        if(!APMissionEntry::readEntries(staged,entryPolicy,declaredEntries,error)||declared!=entryGenerals||declaredEntries!=entryKeys){error="Mission entry snapshot disagrees with AP receipts";return false;}
    }
    APReinforcements::Policy reinforcementPolicy;APReinforcements::State reinforcementState;
    if(!APReinforcements::read(staged,reinforcementPolicy,error))return false;
    for(const auto& r:parsed)if(r.kind=="grant_reinforcement"&&!APReinforcements::receive(reinforcementPolicy,reinforcementState,r.sequence,r.groupId)){
        error="Reinforcement copy limit exceeded";return false;
    }
    APSupplyEconomy::Policy supply;std::set<int> yields,reserves;
    if(!APSupplyEconomy::read(staged,supply,error))return false;
    for(const auto& r:parsed)if(r.kind=="grant_supply"&&!APSupplyEconomy::receive(supply,yields,reserves,r.sequence,r.groupId)){
        error="Supply copy limit exceeded";return false;
    }
    if(APRosterPolicy::modern(upgradeMode)){
        std::set<std::string> seen;
        for(const auto& r:parsed)if(r.kind=="grant_upgrade"){
            if(!seen.insert(r.groupId).second||(r.groupId.size()>7&&r.groupId.substr(r.groupId.size()-7)==".level2"&&!seen.count(r.groupId.substr(0,r.groupId.size()-1)+"1"))){error="duplicated or unordered research level";return false;}
        }
    }
    if (promotionMode == "shuffled_optional")
    {
        std::set<std::string> permissions;
        for (const auto& receipt : parsed)
            if (receipt.kind == "grant_promotion")
            {
                const auto* row = APPromotionRegistry::find(receipt.groupId);
                if (!permissions.insert(receipt.groupId).second
                    || (row->previousKey[0] && !permissions.count(row->previousKey)))
                { error = "optional promotion levels are duplicated or out of order"; return false; }
            }
    }
    out = staged;
    receipts.swap(parsed);
    return true;
}

template<class Apply, class Promote, class Upgrade, class Money, class Unit, class Work, class Support, class Trap, class Reinforcement, class Entry, class Supply, class Expanded, class Filler> inline bool applyReceipts(const std::vector<Receipt>& receipts, int& watermark, Apply apply, Promote promote, Upgrade upgrade, Money money, Unit unit, Work work, Support support, Trap trap, Reinforcement reinforcement, Entry entry, Supply supply, Expanded expanded, Filler filler, std::string& error)
{
    for (size_t i = 0; i < receipts.size(); ++i)
    {
        const Receipt& r = receipts[i];
        if (r.sequence <= watermark) continue;
        if (r.groupId.empty() || !(r.kind == "unlock_group" ? apply(r.groupId)
            : r.kind == "grant_promotion" ? APPromotionRegistry::find(r.groupId) && promote(r.groupId)
            : r.kind == "grant_money" ? money(r)
            : r.kind == "unlock_unit" ? (APIndividualCatalog::find(r.groupId) || APSharedCatalog::find(r.groupId) || APRosterCatalog::category(r.groupId)) && unit(r.groupId)
            : r.kind == "grant_supply" ? supply(r)
            : r.kind == "grant_expanded" ? expanded(r)
            : r.kind == "grant_filler" ? filler(r)
            : r.kind == "grant_work" ? work(r)
            : r.kind == "grant_support" ? support(r)
            : r.kind == "queue_trap" ? trap(r)
            : r.kind == "grant_reinforcement" ? reinforcement(r)
            : r.kind == "unlock_general" || r.kind == "unlock_entry" ? entry(r)
            : r.kind == "grant_upgrade" && (APFreeUpgradeRegistry::find(r.groupId)||APRosterCatalog::upgrade(r.groupId)) && upgrade(r.groupId)))
        { error = "receipt grant failed; cursor retained for replay"; return false; }
        watermark = r.sequence; // Sparse AP indices are expected after bridge filtering.
    }
    return true;
}

template<class Apply, class Promote, class Upgrade, class Money, class Unit, class Work, class Support, class Trap, class Reinforcement, class Entry, class Supply> inline bool applyReceipts(const std::vector<Receipt>& receipts, int& watermark, Apply apply, Promote promote, Upgrade upgrade, Money money, Unit unit, Work work, Support support, Trap trap, Reinforcement reinforcement, Entry entry, Supply supply, std::string& error)
{return applyReceipts(receipts,watermark,apply,promote,upgrade,money,unit,work,support,trap,reinforcement,entry,supply,[](const Receipt&){return false;},[](const Receipt&){return false;},error);}

template<class Apply, class Promote, class Upgrade, class Money, class Unit, class Work, class Support, class Trap, class Reinforcement, class Entry> inline bool applyReceipts(const std::vector<Receipt>& receipts,int& watermark,Apply apply,Promote promote,Upgrade upgrade,Money money,Unit unit,Work work,Support support,Trap trap,Reinforcement reinforcement,Entry entry,std::string& error)
{return applyReceipts(receipts,watermark,apply,promote,upgrade,money,unit,work,support,trap,reinforcement,entry,[](const Receipt&){return false;},error);}

template<class Apply, class Promote, class Upgrade, class Money, class Unit, class Work, class Support, class Trap, class Reinforcement> inline bool applyReceipts(const std::vector<Receipt>& receipts,int& watermark,Apply apply,Promote promote,Upgrade upgrade,Money money,Unit unit,Work work,Support support,Trap trap,Reinforcement reinforcement,std::string& error)
{return applyReceipts(receipts,watermark,apply,promote,upgrade,money,unit,work,support,trap,reinforcement,[](const Receipt&){return false;},error);}

template<class Apply, class Promote, class Upgrade, class Money, class Unit, class Work, class Support, class Trap> inline bool applyReceipts(const std::vector<Receipt>& receipts, int& watermark, Apply apply, Promote promote, Upgrade upgrade, Money money, Unit unit, Work work, Support support, Trap trap, std::string& error)
{return applyReceipts(receipts,watermark,apply,promote,upgrade,money,unit,work,support,trap,[](const Receipt&){return false;},error);}

template<class Apply, class Promote, class Upgrade, class Money, class Unit, class Work, class Support> inline bool applyReceipts(const std::vector<Receipt>& receipts, int& watermark, Apply apply, Promote promote, Upgrade upgrade, Money money, Unit unit, Work work, Support support, std::string& error)
{return applyReceipts(receipts,watermark,apply,promote,upgrade,money,unit,work,support,[](const Receipt&){return false;},error);}

template<class Apply, class Promote, class Upgrade, class Money, class Unit, class Work> inline bool applyReceipts(const std::vector<Receipt>& receipts, int& watermark, Apply apply, Promote promote, Upgrade upgrade, Money money, Unit unit, Work work, std::string& error)
{return applyReceipts(receipts,watermark,apply,promote,upgrade,money,unit,work,[](const Receipt&){return false;},error);}

template<class Apply, class Promote, class Upgrade, class Money, class Unit> inline bool applyReceipts(const std::vector<Receipt>& receipts, int& watermark, Apply apply, Promote promote, Upgrade upgrade, Money money, Unit unit, std::string& error)
{return applyReceipts(receipts,watermark,apply,promote,upgrade,money,unit,[](const Receipt&){return false;},error);}

template<class Apply, class Promote, class Upgrade, class Money> inline bool applyReceipts(const std::vector<Receipt>& receipts, int& watermark, Apply apply, Promote promote, Upgrade upgrade, Money money, std::string& error)
{return applyReceipts(receipts,watermark,apply,promote,upgrade,money,[](const std::string&){return false;},error);}

template<class Apply, class Promote, class Upgrade> inline bool applyReceipts(const std::vector<Receipt>& receipts, int& watermark, Apply apply, Promote promote, Upgrade upgrade, std::string& error)
{return applyReceipts(receipts,watermark,apply,promote,upgrade,[](const Receipt&){return false;},error);}

template<class Apply, class Promote> inline bool applyReceipts(const std::vector<Receipt>& receipts, int& watermark, Apply apply, Promote promote, std::string& error)
{ return applyReceipts(receipts, watermark, apply, promote, [](const std::string&) { return false; }, error); }

template<class Apply> inline bool applyReceipts(const std::vector<Receipt>& receipts, int& watermark, Apply apply, std::string& error)
{ return applyReceipts(receipts, watermark, apply, [](const std::string&) { return false; }, error); }

inline bool stageSave(const std::string& text, const Identity& current, JsonValue& out, std::string& error)
{
    JsonValue staged;
    if (!JsonParser(text).parse(staged, error) || !validateProgress(staged, true, error)) return false;
    const Identity incoming(stringField(staged, "seedId"), stringField(staged, "slotName"));
    if (current.bound() && !admitIdentity(current, incoming, false, error)) return false;
    out = staged;
    return true;
}

inline bool loadSave(const std::string& path, const Identity& current, JsonValue& out, std::string& error)
{
    std::ifstream file(path.c_str(), std::ios::binary);
    if (!file) { error = "cannot open save"; return false; }
    std::ostringstream bytes;
    bytes << file.rdbuf();
    if (file.bad() || bytes.bad()) { error = "save read failed"; return false; }
    return stageSave(bytes.str(), current, out, error);
}

inline bool writeAndFlush(HANDLE file, const std::string& bytes)
{
    size_t pos = 0;
    while (pos < bytes.size())
    {
        const DWORD count = (DWORD)((bytes.size() - pos) > 65536 ? 65536 : bytes.size() - pos);
        DWORD written = 0;
        if (!WriteFile(file, bytes.data() + pos, count, &written, NULL) || written != count) return false;
        pos += written;
    }
    return FlushFileBuffers(file) != FALSE;
}
inline bool replaceFile(const char* temporary, const char* destination)
{ return MoveFileExA(temporary, destination, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH) != FALSE; }

struct WriteHooks
{
    bool (*write)(HANDLE, const std::string&);
    bool (*replace)(const char*, const char*);
    WriteHooks() : write(writeAndFlush), replace(replaceFile) {}
};

inline bool atomicWrite(const std::string& path, const std::string& bytes, std::string& error, const WriteHooks& hooks = WriteHooks())
{
    static LONG serial = 0;
    std::ostringstream name;
    name << path << ".tmp." << GetCurrentProcessId() << '.' << InterlockedIncrement(&serial);
    const std::string temporary = name.str();
    HANDLE file = CreateFileA(temporary.c_str(), GENERIC_WRITE, 0, NULL, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE) { error = "cannot create exclusive temporary save"; return false; }
    const bool written = hooks.write(file, bytes);
    const bool closed = CloseHandle(file) != FALSE;
    if (!written || !closed || !hooks.replace(temporary.c_str(), path.c_str()))
    {
        DeleteFileA(temporary.c_str()); // Only this call's newly created temporary file.
        error = "save write/flush/close/replace failed; previous file preserved";
        return false;
    }
    return true;
}

inline bool commitSave(const std::string& path, const std::string& bytes, std::string& error,
    bool explicitReset = false, const WriteHooks& hooks = WriteHooks(), const Identity* expectedDestination = NULL)
{
    JsonValue incoming;
    if (!stageSave(bytes, Identity(), incoming, error)) return false;
    const DWORD attributes = GetFileAttributesA(path.c_str());
    if (attributes == INVALID_FILE_ATTRIBUTES)
    {
        const DWORD failure = GetLastError();
        if (failure != ERROR_FILE_NOT_FOUND && failure != ERROR_PATH_NOT_FOUND)
        { error = "cannot inspect destination save; file preserved"; return false; }
    }
    else if (!explicitReset)
    {
        JsonValue previous;
        if (!loadSave(path, Identity(), previous, error)) return false;
        // First binding may change a previously loaded unbound profile's identity.
        const Identity expected = expectedDestination ? *expectedDestination
            : Identity(stringField(incoming, "seedId"), stringField(incoming, "slotName"));
        if (stringField(previous, "seedId") != expected.seed
            || stringField(previous, "slotName") != expected.slot)
        { error = "destination save identity changed; file preserved"; return false; }
        APMissionEntry::Policy oldEntry,newEntry;
        if(!APMissionEntry::read(previous,oldEntry,error)||!APMissionEntry::read(incoming,newEntry,error))return false;
        if(!stringField(previous,"seedId").empty()&&!(oldEntry==newEntry)){error="Mission entry policy replacement refused";return false;}
        if(oldEntry.enabled()){
            std::set<std::string> beforeEntries,afterEntries;std::set<int> beforeGenerals,afterGenerals;
            if(!APMissionEntry::readEntries(previous,oldEntry,beforeEntries,error)||!APMissionEntry::readEntries(incoming,newEntry,afterEntries,error))return false;
            intSet(previous,"unlockedGenerals",beforeGenerals);intSet(incoming,"unlockedGenerals",afterGenerals);
            if(!std::includes(afterEntries.begin(),afterEntries.end(),beforeEntries.begin(),beforeEntries.end())
                ||!std::includes(afterGenerals.begin(),afterGenerals.end(),beforeGenerals.begin(),beforeGenerals.end())
                ||intField(incoming,"lastAppliedReceivedItemSequence")<intField(previous,"lastAppliedReceivedItemSequence")){
                error="Mission entry ownership/cursor rollback refused";return false;
            }
        }
        APMoneyPolicy::Policy oldMoney,newMoney;
        if(!APMoneyPolicy::read(previous,oldMoney,error) || !APMoneyPolicy::read(incoming,newMoney,error)) return false;
        if(!stringField(previous,"seedId").empty() && oldMoney.id!=newMoney.id)
        {error="Money policy replacement refused; previous file preserved";return false;}
        APIndividualUnits::Policy oldUnits,newUnits;
        if(!APIndividualUnits::read(previous,oldUnits,error) || !APIndividualUnits::read(incoming,newUnits,error)) return false;
        if(!stringField(previous,"seedId").empty() && oldUnits.id!=newUnits.id)
        {error="Individual-unit policy replacement refused; previous file preserved";return false;}
        APReinforcements::Policy oldReinforcements,newReinforcements;
        APReinforcements::State beforeReinforcements,afterReinforcements;
        if(!APReinforcements::read(previous,oldReinforcements,error)||!APReinforcements::read(incoming,newReinforcements,error))return false;
        if(!stringField(previous,"seedId").empty()&&oldReinforcements.id!=newReinforcements.id){error="Reinforcement policy replacement refused";return false;}
        if(oldReinforcements.enabled()){
            if(!APReinforcements::saved(previous,oldReinforcements,beforeReinforcements,error)
               ||!APReinforcements::saved(incoming,newReinforcements,afterReinforcements,error))return false;
            for(const auto& r:beforeReinforcements){const auto found=afterReinforcements.find(r.first);
                if(found==afterReinforcements.end()||found->second!=r.second){error="Reinforcement history rollback refused";return false;}}
        }
        APSupplyEconomy::Policy oldSupply,newSupply;std::set<int> oldYield,oldReserve,newYield,newReserve;
        if(!APSupplyEconomy::read(previous,oldSupply,error)||!APSupplyEconomy::read(incoming,newSupply,error)
            ||!APSupplyEconomy::saved(previous,oldSupply,oldYield,oldReserve,error)||!APSupplyEconomy::saved(incoming,newSupply,newYield,newReserve,error))return false;
        if((!stringField(previous,"seedId").empty()&&oldSupply.id!=newSupply.id)
            ||(oldSupply.enabled()&&intField(incoming,"lastAppliedReceivedItemSequence")<intField(previous,"lastAppliedReceivedItemSequence"))
            ||!std::includes(newYield.begin(),newYield.end(),oldYield.begin(),oldYield.end())
            ||!std::includes(newReserve.begin(),newReserve.end(),oldReserve.begin(),oldReserve.end())){
            error="Supply policy/history replacement refused";return false;}
        APWorkRewards::Policy oldWork,newWork;
        if(!APWorkRewards::read(previous,oldWork,error) || !APWorkRewards::read(incoming,newWork,error))return false;
        if(!stringField(previous,"seedId").empty() && oldWork.id!=newWork.id)
        {error="Work policy replacement refused; previous file preserved";return false;}
        APUnitSupport::Policy oldSupport,newSupport;
        if(!APUnitSupport::read(previous,oldSupport,error)||!APUnitSupport::read(incoming,newSupport,error))return false;
        if(!stringField(previous,"seedId").empty()&&oldSupport.id!=newSupport.id){error="Discount/capture policy replacement refused";return false;}
        APSequentialTraps::Policy oldTraps,newTraps;APSequentialTraps::State beforeTraps,afterTraps;
        if(!APSequentialTraps::read(previous,oldTraps,error)||!APSequentialTraps::read(incoming,newTraps,error))return false;
        if(!stringField(previous,"seedId").empty()&&oldTraps.id!=newTraps.id){error="Trap policy replacement refused";return false;}
        if(oldTraps.enabled()&&(!APSequentialTraps::saved(previous,oldTraps,stringField(previous,"seedId"),stringField(previous,"slotName"),beforeTraps,error)
            ||!APSequentialTraps::saved(incoming,newTraps,stringField(incoming,"seedId"),stringField(incoming,"slotName"),afterTraps,error)
            ||!APSequentialTraps::follows(beforeTraps,afterTraps))){error="Trap history/timing rollback refused";return false;}
        APExpandedRewards::Policy oldExpanded,newExpanded;std::set<int> oldExpIds[3],newExpIds[3];
        if(!APExpandedRewards::read(previous,oldExpanded,error)||!APExpandedRewards::read(incoming,newExpanded,error)
            ||!APExpandedRewards::saved(previous,oldExpanded,oldExpIds,error)||!APExpandedRewards::saved(incoming,newExpanded,newExpIds,error))return false;
        if(!stringField(previous,"seedId").empty()&&oldExpanded.id!=newExpanded.id){error="Expanded reward policy replacement refused";return false;}
        for(int i=0;i<3;++i)if(!std::includes(newExpIds[i].begin(),newExpIds[i].end(),oldExpIds[i].begin(),oldExpIds[i].end())){error="Expanded reward history rollback refused";return false;}
        APFillerPolicy::Policy oldFiller,newFiller;std::set<int> oldCash,oldXp,newCash,newXp;
        if(!APFillerPolicy::read(previous,oldFiller,error)||!APFillerPolicy::read(incoming,newFiller,error)
            ||!APFillerPolicy::saved(previous,oldFiller,oldCash,oldXp,error)||!APFillerPolicy::saved(incoming,newFiller,newCash,newXp,error))return false;
        if(!stringField(previous,"seedId").empty()&&oldFiller.id!=newFiller.id){error="Filler policy replacement refused";return false;}
        if(!std::includes(newCash.begin(),newCash.end(),oldCash.begin(),oldCash.end())
            ||!std::includes(newXp.begin(),newXp.end(),oldXp.begin(),oldXp.end())){error="Filler history rollback refused";return false;}
    }
    return atomicWrite(path, bytes, error, hooks);
}
}

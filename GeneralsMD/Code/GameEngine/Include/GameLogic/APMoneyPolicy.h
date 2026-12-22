#pragma once
#include "GameLogic/ArchipelagoJson.h"
#include <set>
#include <sstream>
namespace APMoneyPolicy {
struct Policy { int step = 0, cap = 0; std::string id; int initialCash=-1; bool rewardsEnabled=true;
    bool cappedNative=false;
    bool enabled() const { return !id.empty(); } };
inline bool number(const ArchipelagoJson::JsonValue* v, int low, int high) {
    return v && v->type == ArchipelagoJson::JsonValue::JSON_NUMBER && std::isfinite(v->numberValue)
        && v->numberValue >= low && v->numberValue <= high && std::floor(v->numberValue) == v->numberValue;
}
inline bool read(const ArchipelagoJson::JsonValue& root, Policy& out, std::string& error) {
    Policy p; const auto* v = root.get("startingMoneyPolicy");
    if (!v) { out = p; return true; }
    using J = ArchipelagoJson::JsonValue;
    const bool custom=number(v->get("schemaVersion"),2,2);
    const bool cappedNative=number(v->get("schemaVersion"),3,3);
    const auto* supply=root.get("supplyEconomyPolicy");
    const int maximumCap=supply?(number(supply->get("schemaVersion"),2,2)?30000:12000):6000;
    if (v->type != J::JSON_OBJECT || v->objectValue.size() != (custom||cappedNative?size_t(6):size_t(4)) || !number(v->get("schemaVersion"),1,3)
        || !number(v->get("step"),250,1000) || !number(v->get("cap"),2000,maximumCap)
        || !v->get("id") || v->get("id")->type != J::JSON_STRING) { error="Invalid starting-money policy"; return false; }
    p.step=(int)v->get("step")->numberValue; p.cap=(int)v->get("cap")->numberValue;
    p.id="starting-money-v1:"+std::to_string(p.step)+":"+std::to_string(p.cap);
    if(cappedNative){
        if(!supply || !number(supply->get("schemaVersion"),2,2) || p.cap!=2000
            || !number(v->get("openingCeiling"),15000,15000)
            || !v->get("rewardsEnabled") || v->get("rewardsEnabled")->type!=J::JSON_BOOL){
            error="Invalid capped native starting cash";return false;}
        p.cappedNative=true;p.rewardsEnabled=v->get("rewardsEnabled")->boolValue;
        p.id="starting-money-v3:"+std::to_string(p.step)+":2000:15000:"+(p.rewardsEnabled?"1":"0");
    }else if(custom){
        if(!number(v->get("initialCash"),1000,10000) || !v->get("rewardsEnabled")
            || v->get("rewardsEnabled")->type!=J::JSON_BOOL){error="Invalid custom opening policy";return false;}
        p.initialCash=(int)v->get("initialCash")->numberValue;p.rewardsEnabled=v->get("rewardsEnabled")->boolValue;
        p.id="starting-money-v2:"+std::to_string(p.step)+":"+std::to_string(p.cap)+":"
            +std::to_string(p.initialCash)+":"+(p.rewardsEnabled?"1":"0");
    }
    if(v->get("id")->stringValue != p.id) { error="Starting-money policy identity mismatch"; return false; }
    out=p; return true;
}
inline void write(std::ostream& out, const Policy& p) {
    if(p.enabled()){
        out << "\"startingMoneyPolicy\":{\"schemaVersion\":"<<(p.cappedNative?3:p.initialCash==-1?1:2)<<",\"step\":"<<p.step<<",\"cap\":"<<p.cap;
        if(p.cappedNative)out<<",\"openingCeiling\":15000,\"rewardsEnabled\":"<<(p.rewardsEnabled?"true":"false");
        if(p.initialCash!=-1)out<<",\"initialCash\":"<<p.initialCash<<",\"rewardsEnabled\":"<<(p.rewardsEnabled?"true":"false");
        out<<",\"id\":\""<<p.id<<"\"},";
    }
}
inline bool receipt(const ArchipelagoJson::JsonValue& item, const Policy& p) {
    return p.enabled() && p.rewardsEnabled && number(item.get("sequence"),0,2147483647)
        && number(item.get("apItemId"),270100006,270100006)
        && item.get("groupId") && item.get("groupId")->stringValue=="starting_money";
}
inline bool saved(const ArchipelagoJson::JsonValue& root, Policy& p, std::set<int>& ids, std::string& error) {
    if(!read(root,p,error)) return false;
    const auto* a=root.get("receivedMoneySequences"); ids.clear();
    if(!p.enabled()) { if(a) {error="Money receipts without policy";return false;} return true; }
    if(!a || a->type!=ArchipelagoJson::JsonValue::JSON_ARRAY || a->arrayValue.size()>100000) {error="Missing money receipt IDs";return false;}
    for(const auto& v:a->arrayValue) if(!number(&v,0,2147483647) || !ids.insert((int)v.numberValue).second) {error="Invalid money receipt IDs";return false;}
    if(!p.rewardsEnabled && !ids.empty()){error="Money receipts in disabled family";return false;}
    return true;
}
inline int benefit(const Policy& p, size_t count) { return !p.enabled() || !p.rewardsEnabled || p.step<=0 ? 0 : count>(size_t)(p.cap/p.step) ? p.cap : (int)count*p.step; }
}

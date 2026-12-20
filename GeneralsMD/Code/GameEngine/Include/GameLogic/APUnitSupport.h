#pragma once
#include "GameLogic/APWorkRewards.h"
namespace APUnitSupport {
using ArchipelagoJson::JsonValue;
static const char* const Keys[]={"infantry_discount","vehicle_discount","aircraft_discount","capture"};
struct Policy{APWorkRewards::Family families[4];std::string id;bool enabled()const{return !id.empty();}};
inline int index(const std::string& key){for(int i=0;i<4;++i)if(key==Keys[i])return i;return -1;}
inline bool read(const JsonValue& doc,Policy& out,std::string& error){
    Policy p;const auto* v=doc.get("unitSupportPolicy");if(!v){out=p;return true;}
    if(v->type!=JsonValue::JSON_OBJECT || v->objectValue.size()!=6 || !APMoneyPolicy::number(v->get("schemaVersion"),1,1)
        || !v->get("id") || v->get("id")->type!=JsonValue::JSON_STRING){error="Invalid unit support policy";return false;}
    p.id="unit-support-v1";
    for(int i=0;i<4;++i){if(!APWorkRewards::readFamily(v->get(Keys[i]),p.families[i],i==3?5:2,i==3?10:5,i==3?20:5,i==3?25:10)){
        error="Invalid bounded discount/capture family";return false;}
        p.id+=":"+APWorkRewards::familyId(Keys[i],p.families[i]);
    }
    if(p.id!=v->get("id")->stringValue){error="Unit support policy identity mismatch";return false;}out=p;return true;
}
inline void write(std::ostream& out,const Policy& p){if(!p.enabled())return;
    out<<"\"unitSupportPolicy\":{\"schemaVersion\":1,";
    for(int i=0;i<4;++i){APWorkRewards::writeFamily(out,Keys[i],p.families[i]);out<<',';}
    out<<"\"id\":\""<<p.id<<"\"},";
}
inline bool receipt(const JsonValue& item,const Policy& p){
    const auto* k=item.get("groupId");int i=k&&k->type==JsonValue::JSON_STRING?index(k->stringValue):-1;
    return p.enabled() && i>=0 && p.families[i].enabled && APMoneyPolicy::number(item.get("apItemId"),270100401+i,270100401+i);
}
inline bool saved(const JsonValue& doc,const Policy& p,std::set<int> (&out)[4],std::string& error){
    std::set<int> staged[4],all;const auto* v=doc.get("receivedUnitSupport");
    if(!p.enabled()){if(v){error="Unit support receipts without policy";return false;}for(int i=0;i<4;++i)out[i].clear();return true;}
    if(!v||v->type!=JsonValue::JSON_OBJECT||v->objectValue.size()!=4){error="Missing unit support receipt history";return false;}
    for(int i=0;i<4;++i){const auto* a=v->get(Keys[i]);
        if(!a||a->type!=JsonValue::JSON_ARRAY||a->arrayValue.size()>100000||(!p.families[i].enabled&&!a->arrayValue.empty())){error="Invalid unit support history";return false;}
        for(const auto& n:a->arrayValue){if(!APMoneyPolicy::number(&n,0,2147483647)||!all.insert((int)n.numberValue).second){error="Duplicate or invalid support receipt ID";return false;}staged[i].insert((int)n.numberValue);}
    }
    for(int i=0;i<4;++i)out[i].swap(staged[i]);return true;
}
inline int discountCost(int nativeCost,int percent){
    return nativeCost<=0||percent<=0||percent>10?nativeCost:(int)(((unsigned long long)nativeCost*(100-percent)+99)/100);
}
inline unsigned captureFrames(unsigned nativeFrames,int percent){
    return percent<=0||percent>25?nativeFrames:(unsigned)(((unsigned long long)nativeFrames*(100-percent)+99)/100);
}
}

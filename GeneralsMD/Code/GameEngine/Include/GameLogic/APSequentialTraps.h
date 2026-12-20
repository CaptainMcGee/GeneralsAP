#pragma once
#include "GameLogic/APMoneyPolicy.h"
#include <algorithm>
#include <cstdint>
#include <ostream>
#include <set>
#include <vector>

// Pure saved state. No orders, wall clock, RNG mutation, radar toggles or audio.
namespace APSequentialTraps {
using ArchipelagoJson::JsonValue;
static const char* const Keys[]={"production_delay","radar_interference"};
struct Policy {
    std::string id;std::set<std::string> types;int low=5,high=15,duration=30,slowdown=25;
    bool enabled()const{return !id.empty();}
};
struct Entry {int sequence=-1,kind=0,delay=0,wait=0,left=0,phase=0;};
using State=std::vector<Entry>;
inline int index(const std::string& key){for(int i=0;i<2;++i)if(key==Keys[i])return i;return -1;}
inline bool read(const JsonValue& doc,Policy& out,std::string& error){
    Policy p;const auto* v=doc.get("trapPolicy");if(!v){out=p;return true;}
    if(v->type!=JsonValue::JSON_OBJECT||v->objectValue.size()!=7
        ||!APMoneyPolicy::number(v->get("schemaVersion"),1,1)
        ||!APMoneyPolicy::number(v->get("delayMinMinutes"),5,15)
        ||!APMoneyPolicy::number(v->get("delayMaxMinutes"),5,15)
        ||!APMoneyPolicy::number(v->get("durationSeconds"),15,45)
        ||!APMoneyPolicy::number(v->get("productionSlowdownPercent"),10,25)
        ||!v->get("types")||v->get("types")->type!=JsonValue::JSON_ARRAY
        ||!v->get("id")||v->get("id")->type!=JsonValue::JSON_STRING){error="Invalid sequential trap policy";return false;}
    p.low=(int)v->get("delayMinMinutes")->numberValue;p.high=(int)v->get("delayMaxMinutes")->numberValue;
    p.duration=(int)v->get("durationSeconds")->numberValue;p.slowdown=(int)v->get("productionSlowdownPercent")->numberValue;
    if(p.low>p.high){error="Reversed trap delay bounds";return false;}
    for(const auto& k:v->get("types")->arrayValue)
        if(k.type!=JsonValue::JSON_STRING||index(k.stringValue)<0||!p.types.insert(k.stringValue).second){error="Unknown or duplicate trap type";return false;}
    if(p.types.empty()){error="Empty trap policy";return false;}
    p.id="sequential-traps-v1:"+std::to_string(p.low)+":"+std::to_string(p.high)+":"+std::to_string(p.duration)+":"+std::to_string(p.slowdown)+":";
    for(const auto& k:p.types){if(p.id.back()!=':')p.id+=',';p.id+=k;}
    if(p.id!=v->get("id")->stringValue){error="Trap policy identity mismatch";return false;}out=p;return true;
}
inline int delay(const Policy& p,const std::string& seed,const std::string& slot,int sequence,int kind){
    uint32_t value=2166136261u;
    for(const std::string& part:{seed,slot,std::to_string(sequence),std::string(Keys[kind])}){
        const std::string bytes=std::to_string(part.size())+":"+part;
        for(unsigned char c:bytes)value=(value^c)*16777619u;
    }
    return (p.low*60+(int)(value%(unsigned)((p.high-p.low)*60+1)))*30;
}
inline bool receive(const Policy& p,State& state,const std::string& seed,const std::string& slot,int sequence,const std::string& key){
    const int kind=index(key);
    if(!p.enabled()||seed.empty()||slot.empty()||sequence<0||kind<0||!p.types.count(key))return false;
    for(const auto& e:state)if(e.sequence==sequence)return e.kind==kind;
    if(state.size()>=100000||(!state.empty()&&sequence<=state.back().sequence))return false;
    Entry e;e.sequence=sequence;e.kind=kind;e.delay=e.wait=delay(p,seed,slot,sequence,kind);state.push_back(e);return true;
}
inline int active(const State& state){for(const auto& e:state)if(e.phase!=2)return e.phase==1?e.kind:-1;return -1;}
inline bool follows(const State& before,const State& after){
    if(after.size()<before.size())return false;
    for(size_t i=0;i<before.size();++i){const auto& a=before[i];const auto& b=after[i];
        if(a.sequence!=b.sequence||a.kind!=b.kind||a.delay!=b.delay||b.phase<a.phase
            ||(a.phase==b.phase&&(b.wait>a.wait||b.left>a.left)))return false;
    }
    return true;
}
inline bool advance(const Policy& p,State& state,unsigned frames){
    if(!p.enabled()||!frames||frames>30)return false;
    for(auto& e:state)if(e.phase!=2){
        if(e.phase==0){e.wait=(std::max)(0,e.wait-(int)frames);if(!e.wait){e.phase=1;e.left=p.duration*30;}}
        else {e.left=(std::max)(0,e.left-(int)frames);if(!e.left)e.phase=2;}
        return true; // Never spend the same elapsed frame on another trap.
    }
    return false;
}
inline bool receipt(const JsonValue& item,const Policy& p){
    const auto* k=item.get("groupId");int i=k&&k->type==JsonValue::JSON_STRING?index(k->stringValue):-1;
    return p.enabled()&&i>=0&&p.types.count(Keys[i])&&APMoneyPolicy::number(item.get("apItemId"),270100405+i,270100405+i);
}
inline bool saved(const JsonValue& doc,const Policy& p,const std::string& seed,const std::string& slot,State& out,std::string& error){
    const auto* v=doc.get("trapState");State staged;
    if(!p.enabled()){if(v){error="Trap state without policy";return false;}out.clear();return true;}
    if(seed.empty()||slot.empty()||!v||v->type!=JsonValue::JSON_ARRAY||v->arrayValue.size()>100000){error="Invalid bound trap state";return false;}
    bool unfinished=false;
    for(const auto& row:v->arrayValue){
        if(row.type!=JsonValue::JSON_OBJECT||row.objectValue.size()!=6
            ||!APMoneyPolicy::number(row.get("sequence"),0,2147483647)
            ||!APMoneyPolicy::number(row.get("kind"),0,1)||!APMoneyPolicy::number(row.get("phase"),0,2)
            ||!APMoneyPolicy::number(row.get("delay"),9000,27000)
            ||!APMoneyPolicy::number(row.get("wait"),0,27000)||!APMoneyPolicy::number(row.get("left"),0,1350)){
            error="Malformed saved trap";return false;
        }
        Entry e;e.sequence=(int)row.get("sequence")->numberValue;e.kind=(int)row.get("kind")->numberValue;
        e.phase=(int)row.get("phase")->numberValue;e.delay=(int)row.get("delay")->numberValue;
        e.wait=(int)row.get("wait")->numberValue;e.left=(int)row.get("left")->numberValue;
        if(!p.types.count(Keys[e.kind])||(!staged.empty()&&e.sequence<=staged.back().sequence)
            ||e.delay!=delay(p,seed,slot,e.sequence,e.kind)||e.wait>e.delay||e.left>p.duration*30
            ||(e.phase==0&&(!e.wait||e.left))||(e.phase==1&&(e.wait||!e.left))
            ||(e.phase==2&&(e.wait||e.left))
            ||(unfinished&&(e.phase!=0||e.wait!=e.delay))){error="Inconsistent sequential trap state";return false;}
        if(e.phase!=2)unfinished=true;staged.push_back(e);
    }
    out.swap(staged);return true;
}
inline void write(std::ostream& out,const Policy& p,const State& state){if(!p.enabled())return;
    out<<"\"trapPolicy\":{\"schemaVersion\":1,\"delayMinMinutes\":"<<p.low<<",\"delayMaxMinutes\":"<<p.high
        <<",\"durationSeconds\":"<<p.duration<<",\"productionSlowdownPercent\":"<<p.slowdown<<",\"types\":[";
    bool first=true;for(const auto& k:p.types){if(!first)out<<',';out<<'"'<<k<<'"';first=false;}
    out<<"],\"id\":\""<<p.id<<"\"},\"trapState\":[";first=true;
    for(const auto& e:state){if(!first)out<<',';first=false;out<<"{\"sequence\":"<<e.sequence<<",\"kind\":"<<e.kind
        <<",\"delay\":"<<e.delay<<",\"wait\":"<<e.wait<<",\"left\":"<<e.left<<",\"phase\":"<<e.phase<<'}';}
    out<<"],";
}
inline bool workFrame(unsigned frame,int slowdown){
    const unsigned rate=100-(unsigned)slowdown;
    return (uint64_t(frame+uint64_t(1))*rate/100)!=(uint64_t(frame)*rate/100);
}
}

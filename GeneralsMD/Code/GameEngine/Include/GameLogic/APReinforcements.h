#pragma once
#include "GameLogic/APReinforcementCatalog.h"
#include "GameLogic/APMoneyPolicy.h"
#include "GameLogic/APIndividualUnits.h"
#include <map>
#include <vector>
#include <ostream>

namespace APReinforcements {
using ArchipelagoJson::JsonValue;
struct Policy {std::string id;std::vector<int> counts;bool enabled()const{return !id.empty();}};
using State=std::map<int,std::string>;
inline size_t size(){return sizeof(APReinforcementCatalog::Entries)/sizeof(APReinforcementCatalog::Entries[0]);}
inline bool read(const JsonValue& doc,Policy& out,std::string& error){
    Policy p;const auto* v=doc.get("reinforcementPolicy");if(!v){out=p;return true;}
    const auto* counts=v->get("counts");
    if(v->type!=JsonValue::JSON_OBJECT||v->objectValue.size()!=4||!APMoneyPolicy::number(v->get("schemaVersion"),1,1)
       ||!APIndividualUnits::text(v->get("catalogHash"))||v->get("catalogHash")->stringValue!=APReinforcementCatalog::Hash
       ||!counts||counts->type!=JsonValue::JSON_ARRAY||counts->arrayValue.size()!=size()){
        error="Unsupported reinforcement policy/catalog";return false;
    }
    p.id=std::string("reinforcements-v1:")+APReinforcementCatalog::Hash+":";int total=0;
    for(size_t i=0;i<size();++i){
        const auto& n=counts->arrayValue[i];
        if(!APMoneyPolicy::number(&n,0,APReinforcementCatalog::Entries[i].copies)){error="Invalid reinforcement limit";return false;}
        int count=(int)n.numberValue;p.counts.push_back(count);total+=count;p.id+=std::to_string(count);
    }
    if(!total||!APIndividualUnits::text(v->get("id"))||v->get("id")->stringValue!=p.id){error="Reinforcement identity mismatch";return false;}
    out=p;return true;
}
inline int limit(const Policy& p,const std::string& key){
    if(!p.enabled())return 0;
    for(size_t i=0;i<size();++i)if(key==APReinforcementCatalog::Entries[i].key)return p.counts[i];
    return 0;
}
template<class Selected>inline bool selection(const Policy& p,Selected selected){
    for(size_t i=0;i<p.counts.size();++i)if(p.counts[i]&&!selected(APReinforcementCatalog::Entries[i].general))return false;
    return true;
}
inline bool receipt(const JsonValue& v,const Policy& p){
    const auto* key=v.get("groupId");if(!APIndividualUnits::text(key)||!limit(p,key->stringValue))return false;
    const auto* r=APReinforcementCatalog::find(key->stringValue);
    return r&&APMoneyPolicy::number(v.get("apItemId"),r->itemId,r->itemId);
}
inline int owned(const State& state,const std::string& key){int n=0;for(const auto& r:state)if(r.second==key)++n;return n;}
inline bool receive(const Policy& p,State& state,int sequence,const std::string& key){
    if(sequence<0||!limit(p,key))return false;
    const auto found=state.find(sequence);if(found!=state.end())return found->second==key;
    if(owned(state,key)>=limit(p,key))return false;
    state[sequence]=key;return true;
}
inline void write(std::ostream& out,const Policy& p,const State* state=nullptr){
    if(!p.enabled())return;
    out<<"\"reinforcementPolicy\":{\"schemaVersion\":1,\"catalogHash\":\""<<APReinforcementCatalog::Hash<<"\",\"counts\":[";
    for(size_t i=0;i<p.counts.size();++i){if(i)out<<',';out<<p.counts[i];}
    out<<"],\"id\":\""<<p.id<<"\"},";
    if(state){out<<"\"receivedReinforcements\":[";bool first=true;for(const auto& r:*state){if(!first)out<<',';first=false;
        out<<"{\"sequence\":"<<r.first<<",\"key\":\""<<r.second<<"\"}";}out<<"],";}
}
inline bool saved(const JsonValue& doc,const Policy& p,State& out,std::string& error){
    State state;const auto* a=doc.get("receivedReinforcements");
    if(!p.enabled()){if(a){error="Reinforcements without policy";return false;}out.swap(state);return true;}
    if(!a||a->type!=JsonValue::JSON_ARRAY||a->arrayValue.size()>155){error="Missing or oversized reinforcement history";return false;}
    for(const auto& r:a->arrayValue){
        if(r.type!=JsonValue::JSON_OBJECT||r.objectValue.size()!=2||!APMoneyPolicy::number(r.get("sequence"),0,2147483647)
            ||!APIndividualUnits::text(r.get("key"))||state.count((int)r.get("sequence")->numberValue)
            ||!receive(p,state,(int)r.get("sequence")->numberValue,r.get("key")->stringValue)){
            error="Invalid saved reinforcement history";return false;
        }
    }
    out.swap(state);return true;
}
template<class Group,class Science>bool expression(const JsonValue& n,Group group,Science science){
    if(n.type!=JsonValue::JSON_OBJECT||n.objectValue.size()!=1)return false;
    if(const auto* v=n.get("item"))return APIndividualUnits::text(v)&&group(v->stringValue);
    if(const auto* v=n.get("science"))return APIndividualUnits::text(v)&&science(v->stringValue);
    if(const auto* v=n.get("all")){if(v->type!=JsonValue::JSON_ARRAY)return false;
        for(const auto& c:v->arrayValue)if(!expression(c,group,science))return false;return true;}
    if(const auto* v=n.get("any")){if(v->type!=JsonValue::JSON_ARRAY)return false;
        for(const auto& c:v->arrayValue)if(expression(c,group,science))return true;}
    return false;
}
// Engine state only arms on a fresh challenge start. Loading a game never arms,
// even if this older save predates a newly received reinforcement item.
struct Opening {
    bool armed=false,sealed=true;int cursor=-1;std::string seed,slot,policy;
    void arm(bool loading){armed=!loading;sealed=loading;cursor=-1;seed.clear();slot.clear();policy.clear();}
    bool seal(const Policy& p,const std::string& s,const std::string& t,int watermark){
        if(!armed||sealed||!p.enabled()||s.empty()||t.empty()||watermark< -1)return false;
        seed=s;slot=t;policy=p.id;cursor=watermark;sealed=true;armed=false;return true;
    }
};
template<class Eligible>std::vector<const APReinforcementCatalog::Entry*> army(const Policy& p,const State& state,int general,int cursor,Eligible eligible){
    std::vector<const APReinforcementCatalog::Entry*> out;
    for(const auto& r:APReinforcementCatalog::Entries){
        if(r.general!=general||!limit(p,r.key)||!eligible(r))continue;
        int count=0;for(const auto& receipt:state)if(receipt.first<=cursor&&receipt.second==r.key)++count;
        for(int i=0;i<count&&i<limit(p,r.key);++i)out.push_back(&r);
    }
    return out;
}
}

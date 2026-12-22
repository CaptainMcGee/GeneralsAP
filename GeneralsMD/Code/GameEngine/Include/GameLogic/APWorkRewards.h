#pragma once
#include "GameLogic/APMoneyPolicy.h"
#include <set>
namespace APWorkRewards {
using ArchipelagoJson::JsonValue;
struct Family {bool enabled=false;int step=0,cap=0;};
struct Policy {Family production,repairs;std::string id;bool enabled()const{return !id.empty();}};
inline bool readFamily(const JsonValue* v,Family& f,int stepLow,int stepHigh,int capLow,int capHigh){
    if(!v || v->type!=JsonValue::JSON_OBJECT || v->objectValue.size()!=3 || !v->get("enabled")
        || v->get("enabled")->type!=JsonValue::JSON_BOOL || !APMoneyPolicy::number(v->get("step"),stepLow,stepHigh)
        || !APMoneyPolicy::number(v->get("cap"),capLow,capHigh))return false;
    f.enabled=v->get("enabled")->boolValue;f.step=(int)v->get("step")->numberValue;f.cap=(int)v->get("cap")->numberValue;return true;
}
inline std::string familyId(const char* key,const Family& f){
    return std::string(key)+":"+(f.enabled?"1":"0")+":"+std::to_string(f.step)+":"+std::to_string(f.cap);
}
inline bool read(const JsonValue& doc,Policy& out,std::string& error){
    Policy p;const auto* v=doc.get("workRewardPolicy");if(!v){out=p;return true;}
    if(v->type!=JsonValue::JSON_OBJECT || v->objectValue.size()!=4 || !APMoneyPolicy::number(v->get("schemaVersion"),1,1)
        || !readFamily(v->get("production"),p.production,10,25,50,150) || !readFamily(v->get("repairs"),p.repairs,5,10,25,50)
        || !v->get("id") || v->get("id")->type!=JsonValue::JSON_STRING){error="Invalid bounded production/repair policy";return false;}
    p.id="work-rewards-v1:"+familyId("production",p.production)+":"+familyId("repairs",p.repairs);
    if(p.id!=v->get("id")->stringValue){error="Work reward policy identity mismatch";return false;}
    out=p;return true;
}
inline const Family* family(const Policy& p,const std::string& key){return key=="production"?&p.production:key=="repairs"?&p.repairs:nullptr;}
inline int bonus(const Family& f,size_t copies){return !f.enabled || f.step<=0?0:copies>(size_t)(f.cap/f.step)?f.cap:(int)copies*f.step;}
inline float multiplier(const Family& f,size_t copies){return 1.0f+bonus(f,copies)/100.0f;}
inline bool receipt(const JsonValue& item,const Policy& p){
    const auto* k=item.get("groupId");if(!p.enabled() || !k || k->type!=JsonValue::JSON_STRING)return false;
    const auto* f=family(p,k->stringValue);
    int id=k->stringValue=="production"?270100007:270100400;
    return f && f->enabled && APMoneyPolicy::number(item.get("apItemId"),id,id);
}
inline void writeFamily(std::ostream& out,const char* key,const Family& f){out<<'"'<<key<<"\":{\"enabled\":"<<(f.enabled?"true":"false")<<",\"step\":"<<f.step<<",\"cap\":"<<f.cap<<'}';}
inline void write(std::ostream& out,const Policy& p){if(!p.enabled())return;
    out<<"\"workRewardPolicy\":{\"schemaVersion\":1,";writeFamily(out,"production",p.production);out<<',';
    writeFamily(out,"repairs",p.repairs);out<<",\"id\":\""<<p.id<<"\"},";
}
inline bool saved(const JsonValue& doc,const Policy& p,std::set<int>& production,std::set<int>& repairs,std::string& error){
    std::set<int> a,b,all;const auto* v=doc.get("receivedWorkRewards");
    if(!p.enabled()){if(v){error="Work reward receipts without policy";return false;}production.swap(a);repairs.swap(b);return true;}
    if(!v || v->type!=JsonValue::JSON_OBJECT || v->objectValue.size()!=2){error="Missing work reward receipt history";return false;}
    auto parse=[&](const char* key,const Family& f,std::set<int>& ids){
        const auto* entries=v->get(key);if(!entries || entries->type!=JsonValue::JSON_ARRAY || entries->arrayValue.size()>100000 || (!f.enabled && !entries->arrayValue.empty()))return false;
        for(const auto& n:entries->arrayValue)if(!APMoneyPolicy::number(&n,0,2147483647) || !all.insert((int)n.numberValue).second)return false;else ids.insert((int)n.numberValue);
        return true;
    };
    if(!parse("production",p.production,a) || !parse("repairs",p.repairs,b)){error="Invalid or duplicate work reward receipts";return false;}
    production.swap(a);repairs.swap(b);return true;
}
}

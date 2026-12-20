#pragma once
#include "GameLogic/APMoneyPolicy.h"
#include <set>
#include <climits>
namespace APSupplyEconomy {
using ArchipelagoJson::JsonValue;
struct Policy {
    std::string id;
    int schemaVersion=0,yieldStepPercent=0,yieldCapPercent=0,reserveBoxes=0,reserveCapBoxes=0;
    bool enabled()const{return !id.empty();}
};
inline bool validV2(int yieldStep,int yieldCap,int reserveStep,int reserveCap){
    return (yieldStep==5||yieldStep==10||yieldStep==15)
        &&yieldCap>=0&&yieldCap<=30&&yieldCap%5==0
        &&reserveStep>=20&&reserveStep<=80&&reserveCap>=0&&reserveCap<=160;
}
inline std::string identity(int yieldStep,int yieldCap,int reserveStep,int reserveCap){
    return "supply-economy-v2:"+std::to_string(yieldStep)+":"+std::to_string(yieldCap)
        +":"+std::to_string(reserveStep)+":"+std::to_string(reserveCap);
}
// Player snapshots already store the policy identity. Parse it without changing
// their version10 byte layout, including the earliest valid v2 snapshots.
inline bool fromId(const std::string& id,Policy& out){
    Policy p;
    if(id=="supply-economy-v1"){
        p.id=id;p.schemaVersion=1;p.yieldStepPercent=10;p.yieldCapPercent=20;p.reserveBoxes=40;p.reserveCapBoxes=80;
    }else{
        const std::string prefix="supply-economy-v2:";
        if(id.compare(0,prefix.size(),prefix)!=0)return false;
        size_t pos=prefix.size();int values[4]={0,0,0,0};
        for(int i=0;i<4;++i){
            const size_t end=id.find(':',pos);
            if((i<3&&end==std::string::npos)||(i==3&&end!=std::string::npos))return false;
            const std::string token=id.substr(pos,end==std::string::npos?std::string::npos:end-pos);
            if(token.empty()||token.size()>3)return false;
            for(char c:token){if(c<'0'||c>'9')return false;values[i]=values[i]*10+c-'0';}
            if(i<3)pos=end+1;
        }
        if(!validV2(values[0],values[1],values[2],values[3])||identity(values[0],values[1],values[2],values[3])!=id)return false;
        p.id=id;p.schemaVersion=2;p.yieldStepPercent=values[0];p.yieldCapPercent=values[1];p.reserveBoxes=values[2];p.reserveCapBoxes=values[3];
    }
    out=p;return true;
}
inline bool read(const JsonValue& doc,Policy& out,std::string& error){
    Policy p;const auto* v=doc.get("supplyEconomyPolicy");if(!v){out=p;return true;}
    if(v->type!=JsonValue::JSON_OBJECT||v->objectValue.size()!=6
        ||!v->get("id")||v->get("id")->type!=JsonValue::JSON_STRING){error="Invalid supply economy policy";return false;}
    if(APMoneyPolicy::number(v->get("schemaVersion"),1,1)){
        if(!APMoneyPolicy::number(v->get("yieldStepPercent"),10,10)||!APMoneyPolicy::number(v->get("yieldCopies"),2,2)
            ||!APMoneyPolicy::number(v->get("reserveBoxes"),40,40)||!APMoneyPolicy::number(v->get("reserveCopies"),2,2)
            ||v->get("id")->stringValue!="supply-economy-v1"){
            error="Invalid fixed supply economy policy";return false;}
        fromId("supply-economy-v1",p);
    }else{
        if(!APMoneyPolicy::number(v->get("schemaVersion"),2,2)
            ||!APMoneyPolicy::number(v->get("yieldStepPercent"),5,15)||!APMoneyPolicy::number(v->get("yieldCapPercent"),0,30)
            ||!APMoneyPolicy::number(v->get("reserveBoxes"),20,80)||!APMoneyPolicy::number(v->get("reserveCapBoxes"),0,160)
            ||!fromId(v->get("id")->stringValue,p)||p.schemaVersion!=2
            ||p.yieldStepPercent!=(int)v->get("yieldStepPercent")->numberValue||p.yieldCapPercent!=(int)v->get("yieldCapPercent")->numberValue
            ||p.reserveBoxes!=(int)v->get("reserveBoxes")->numberValue||p.reserveCapBoxes!=(int)v->get("reserveCapBoxes")->numberValue){
            error="Invalid bounded v2 supply economy policy or identity";return false;}
    }
    out=p;return true;
}
inline int itemId(const std::string& key){return key=="supply_yield"?270100407:key=="supply_reserve"?270100408:-1;}
inline bool familyEnabled(const Policy& p,const std::string& key){
    return p.enabled()&&(key=="supply_yield"?p.yieldCapPercent>0:key=="supply_reserve"&&p.reserveCapBoxes>0);
}
inline bool receipt(const JsonValue& item,const Policy& p){const auto* k=item.get("groupId");
    if(!k||k->type!=JsonValue::JSON_STRING||!familyEnabled(p,k->stringValue))return false;int id=itemId(k->stringValue);
    return id>=0&&APMoneyPolicy::number(item.get("apItemId"),id,id);
}
inline bool receive(const Policy& p,std::set<int>& yields,std::set<int>& reserves,int sequence,const std::string& key){
    if(!familyEnabled(p,key)||sequence<0)return false;
    auto& ids=key=="supply_yield"?yields:reserves;const auto& other=key=="supply_yield"?reserves:yields;
    if(other.count(sequence))return false;if(ids.count(sequence))return true;
    if(ids.size()>=100000)return false;ids.insert(sequence);return true;
}
inline bool saved(const JsonValue& doc,const Policy& p,std::set<int>& yields,std::set<int>& reserves,std::string& error){
    std::set<int> a,b;const auto* v=doc.get("receivedSupplyEconomy");
    if(!p.enabled()){if(v){error="Supply receipts without policy";return false;}yields.swap(a);reserves.swap(b);return true;}
    if(!v||v->type!=JsonValue::JSON_OBJECT||v->objectValue.size()!=2){error="Missing supply receipt history";return false;}
    for(const char* key:{"supply_yield","supply_reserve"}){const auto* entries=v->get(key);
        if(!entries||entries->type!=JsonValue::JSON_ARRAY||entries->arrayValue.size()>100000){error="Invalid supply receipt history";return false;}
        for(const auto& n:entries->arrayValue)if(!APMoneyPolicy::number(&n,0,INT_MAX)
            ||a.count((int)n.numberValue)||b.count((int)n.numberValue)||!receive(p,a,b,(int)n.numberValue,key)){
            error="Invalid or duplicate supply receipt";return false;}}
    yields.swap(a);reserves.swap(b);return true;
}
inline void write(std::ostream& out,const Policy& p){
    if(!p.enabled())return;
    if(p.schemaVersion==1){
        // Exact v1 field order and fixed values are retained for archived contracts.
        out<<"\"supplyEconomyPolicy\":{\"schemaVersion\":1,\"id\":\"supply-economy-v1\",\"yieldStepPercent\":10,\"yieldCopies\":2,\"reserveBoxes\":40,\"reserveCopies\":2},";
    }else{
        out<<"\"supplyEconomyPolicy\":{\"schemaVersion\":2,\"id\":\""<<p.id<<"\",\"yieldStepPercent\":"<<p.yieldStepPercent
            <<",\"yieldCapPercent\":"<<p.yieldCapPercent<<",\"reserveBoxes\":"<<p.reserveBoxes<<",\"reserveCapBoxes\":"<<p.reserveCapBoxes<<"},";
    }
}
inline int capped(int step,int cap,size_t copies){
    return step<=0||cap<=0?0:copies>=(size_t)((cap+step-1)/step)?cap:(int)copies*step;
}
inline size_t reserveCopies(const Policy& p){return p.enabled()&&p.reserveCapBoxes>0?(size_t)((p.reserveCapBoxes+p.reserveBoxes-1)/p.reserveBoxes):0;}
// Original receipt indices determine the partial last copy. History beyond the
// cap is still consumed, while an older mission save receives only its gap.
inline bool reservePlan(const Policy& p,const std::set<int>& received,const std::set<int>& applied,std::set<int>& entitled,int& delta){
    std::set<int> staged;int amount=0;size_t rank=0,limit=reserveCopies(p);
    for(int id:received){if(rank>=limit)break;staged.insert(id);
        if(!applied.count(id))amount+=capped(p.reserveBoxes,p.reserveCapBoxes,rank+1)-capped(p.reserveBoxes,p.reserveCapBoxes,rank);
        ++rank;
    }
    for(int id:applied)if(!staged.count(id))return false;
    entitled.swap(staged);delta=amount;return true;
}
// Player-level hundredths survive deliveries of any cargo size. Only base cargo enters here.
inline unsigned int bonus(const Policy& p,unsigned int base,size_t copies,unsigned int& carry){
    if(carry>=100)return 0;
    const int percent=p.enabled()?capped(p.yieldStepPercent,p.yieldCapPercent,copies):0;
    unsigned long long n=(unsigned long long)base*percent+carry;
    unsigned int result=(unsigned int)(n/100);carry=(unsigned int)(n%100);return result;
}
// Retain the original fixed-v1 helper API and arithmetic for existing callers.
inline unsigned int bonus(unsigned int base,size_t copies,unsigned int& carry){
    Policy p;fromId("supply-economy-v1",p);return bonus(p,base,copies,carry);
}
}

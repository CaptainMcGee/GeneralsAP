#pragma once
#include "GameLogic/APIndividualCatalog.h"
#include "GameLogic/APSharedCatalog.h"
#include "GameLogic/APRosterCatalog.h"
#include "GameLogic/ArchipelagoJson.h"
#include "GameLogic/APMissionEntry.h"
#include <set>
#include <ostream>

namespace APIndividualUnits {
using ArchipelagoJson::JsonValue;
struct Policy {std::string id; bool enabled() const{return !id.empty();}
    bool categories() const{return id.find("category-units-v1:")==0;}
    bool shared() const{return id.find("individual-units-v2:individual_shared:")==0;}};
inline bool text(const JsonValue* v){return v && v->type==JsonValue::JSON_STRING;}
inline std::string identity(){return std::string("individual-units-v1:individual_general:")+APIndividualCatalog::Hash;}
inline std::string sharedIdentity(){return std::string("individual-units-v2:individual_shared:")+APSharedCatalog::Hash;}
inline bool read(const JsonValue& doc,Policy& out,std::string& error){
    Policy p;const auto* v=doc.get("unitUnlockPolicy");
    if(!v){out=p;return true;}
    if(text(v->get("mode"))&&v->get("mode")->stringValue=="grouped_per_general"){
        if(v->type!=JsonValue::JSON_OBJECT||v->objectValue.size()!=4||!v->get("schemaVersion")||v->get("schemaVersion")->type!=JsonValue::JSON_NUMBER||v->get("schemaVersion")->numberValue!=3
           ||!text(v->get("catalogHash"))||v->get("catalogHash")->stringValue!=APRosterCatalog::Hash||!text(v->get("id"))||v->get("id")->stringValue!=std::string("category-units-v1:")+APRosterCatalog::Hash){error="unsupported category policy";return false;}
        p.id=std::string("category-units-v1:")+APRosterCatalog::Hash;out=p;return true;
    }
    const bool shared=text(v->get("mode")) && v->get("mode")->stringValue=="individual_shared";
    if(v->type!=JsonValue::JSON_OBJECT || v->objectValue.size()!=4 || !v->get("schemaVersion")
        || v->get("schemaVersion")->type!=JsonValue::JSON_NUMBER || v->get("schemaVersion")->numberValue!=(shared?2:1)
        || !text(v->get("mode")) || v->get("mode")->stringValue!=(shared?"individual_shared":"individual_general")
        || !text(v->get("catalogHash")) || v->get("catalogHash")->stringValue!=(shared?APSharedCatalog::Hash:APIndividualCatalog::Hash)
        || !text(v->get("id")) || v->get("id")->stringValue!=(shared?sharedIdentity():identity())){
        error="Unsupported individual-unit policy/catalog";return false;
    }
    p.id=shared?sharedIdentity():identity();out=p;return true;
}
inline void write(std::ostream& out,const Policy& p){
    if(p.categories()){out<<"\"unitUnlockPolicy\":{\"schemaVersion\":3,\"mode\":\"grouped_per_general\",\"catalogHash\":\""<<APRosterCatalog::Hash<<"\",\"id\":\""<<p.id<<"\"},";return;}
    if(p.enabled())out<<"\"unitUnlockPolicy\":{\"schemaVersion\":"<<(p.shared()?2:1)
        <<",\"mode\":\""<<(p.shared()?"individual_shared":"individual_general")<<"\",\"catalogHash\":\""
        <<(p.shared()?APSharedCatalog::Hash:APIndividualCatalog::Hash)<<"\",\"id\":\""<<p.id<<"\"},";
}
inline bool selected(const JsonValue& doc,int general){
    if(doc.get("missionEntryPolicy")){APMissionEntry::Policy p;std::string error;return APMissionEntry::read(doc,p,error)&&p.enabledGenerals.count(general)!=0;}
    const auto* a=doc.get("startingGenerals");if(!a || a->type!=JsonValue::JSON_ARRAY)return false;
    for(const auto& v:a->arrayValue)if(v.type==JsonValue::JSON_NUMBER && v.numberValue==general)return true;
    return false;
}
inline int itemId(const Policy& p,const std::string& key){
    if(!p.enabled())return -1;
    if(p.categories()){const auto* r=APRosterCatalog::category(key);return r?r->itemId:-1;}
    if(p.shared()){const auto* r=APSharedCatalog::find(key);return r?r->itemId:-1;}
    const auto* r=APIndividualCatalog::find(key);return r?r->itemId:-1;
}
template<class Selected> inline bool available(const Policy& p,const std::string& key,Selected choose){
    if(itemId(p,key)<0)return false;
    if(p.categories())return choose(APRosterCatalog::category(key)->general);
    if(!p.shared())return choose(APIndividualCatalog::find(key)->general);
    for(const auto& r:APIndividualCatalog::Entries)
        if(key==APSharedCatalog::permission(r.key) && choose(r.general))return true;
    return false;
}
template<class String> inline bool saved(const JsonValue& doc,const Policy& p,std::set<String>& out,std::string& error){
    std::set<String> staged;const auto* a=doc.get("receivedUnitItems");
    if(!p.enabled()){if(a){error="Individual unit items without policy";return false;}out.swap(staged);return true;}
    if(!a || a->type!=JsonValue::JSON_ARRAY || a->arrayValue.size()>sizeof(APIndividualCatalog::Entries)/sizeof(APIndividualCatalog::Entries[0])){
        error="Missing or oversized saved individual-unit items";return false;
    }
    for(const auto& v:a->arrayValue){
        if(!text(&v) || !available(p,v.stringValue,[&](int g){return selected(doc,g);})
            || !staged.insert(String(v.stringValue.c_str())).second){
            error="Invalid, wrong-general or duplicate individual-unit item";return false;
        }
    }
    out.swap(staged);return true;
}
inline const char* side(int general){
    static const char* const sides[]={"FactionAmericaAirForceGeneral","FactionAmericaLaserGeneral","FactionAmericaSuperWeaponGeneral",
        "FactionChinaTankGeneral","FactionChinaInfantryGeneral","FactionChinaNukeGeneral","FactionGLAToxinGeneral","FactionGLADemolitionGeneral","FactionGLAStealthGeneral"};
    return general>=0 && general<9?sides[general]:"";
}
template<class String> inline bool owns(const std::set<String>& items,const APIndividualCatalog::Entry* row,const std::string& playerSide,bool ready){
    return ready && row && playerSide==side(row->general) && items.count(String(row->key));
}
inline bool hasCategoryMember(const APIndividualCatalog::Entry* row){
    if(!row)return false;
    for(const auto& r:APRosterCatalog::Members)if(std::string(r.unit)==row->key)return true;
    return false;
}
template<class String> inline bool owns(const Policy& p,const std::set<String>& items,const APIndividualCatalog::Entry* row,const std::string& playerSide,bool ready){
    if(p.categories()){
        if(!ready||!row||playerSide!=side(row->general))return false;
        bool found=false;for(const auto& r:APRosterCatalog::Members)if(std::string(r.unit)==row->key){found=true;if(!items.count(String(r.category)))return false;}
        return found;
    }
    return ready && row && playerSide==side(row->general)
        && items.count(String(p.shared()?APSharedCatalog::permission(row->key):row->key));
}
}

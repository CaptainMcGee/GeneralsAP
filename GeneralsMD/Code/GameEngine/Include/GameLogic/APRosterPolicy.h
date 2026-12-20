#pragma once
#include "GameLogic/APRosterCatalog.h"
#include "GameLogic/ArchipelagoJson.h"
#include "GameLogic/APMissionEntry.h"
#include <set>
#include <cmath>

namespace APRosterPolicy {
using ArchipelagoJson::JsonValue;
inline bool text(const JsonValue* v,const char* value){return v&&v->type==JsonValue::JSON_STRING&&v->stringValue==value;}
inline bool integer(const JsonValue* v,int low,int high){return v&&v->type==JsonValue::JSON_NUMBER&&std::isfinite(v->numberValue)&&v->numberValue==std::floor(v->numberValue)&&v->numberValue>=low&&v->numberValue<=high;}
inline bool modern(const std::string& mode){return mode=="free-v4-shared"||mode=="free-v4-per_general";}
inline bool scoped(const std::string& mode){return mode=="free-v4-per_general";}
inline bool selected(const JsonValue& doc,int g,const char* field="startingGenerals"){
    if(doc.get("missionEntryPolicy")){APMissionEntry::Policy p;std::string error;return APMissionEntry::read(doc,p,error)&&p.enabledGenerals.count(g)!=0;}
    const auto* a=doc.get(field);if(!a||a->type!=JsonValue::JSON_ARRAY)return false;
    for(const auto& v:a->arrayValue)if(integer(&v,0,8)&&v.numberValue==g)return true;
    return false;
}
inline const APRosterCatalog::Upgrade* receipt(const std::string& mode,const std::string& key){
    const auto* r=APRosterCatalog::upgrade(key);return modern(mode)&&r&&r->scoped==scoped(mode)?r:nullptr;
}
inline bool validate(const JsonValue& root,std::string& error){
    const auto* p=root.get("rosterScopePolicy");
    if(!p){error="missing explicit roster scope";return false;}
    if(p->type!=JsonValue::JSON_OBJECT||p->objectValue.size()!=6||!integer(p->get("schemaVersion"),1,1)
       ||!text(p->get("catalogHash"),APRosterCatalog::Hash)||!integer(p->get("campsPerMission"),6,9)
       ||(!text(p->get("roster"),"one_per_faction")&&!text(p->get("roster"),"all_nine"))
       ||(!text(p->get("units"),"grouped")&&!text(p->get("units"),"grouped_per_general")&&!text(p->get("units"),"individual_general")&&!text(p->get("units"),"individual_shared"))
       ||(!text(p->get("upgrades"),"shared")&&!text(p->get("upgrades"),"per_general"))){error="unsupported roster scope";return false;}
    const auto* a=root.get("starterGenerals");std::set<int> ids,factions;
    if(!a||a->type!=JsonValue::JSON_ARRAY){error="missing selected roster";return false;}
    for(const auto& v:a->arrayValue){if(!integer(&v,0,8)||!ids.insert((int)v.numberValue).second){error="invalid roster IDs";return false;}factions.insert((int)v.numberValue/3);}
    if(text(p->get("roster"),"all_nine")?ids.size()!=9:ids.size()!=3||factions.size()!=3){error="roster selection mismatch";return false;}
    const auto* u=root.get("upgradePolicy");
    if(!u||u->type!=JsonValue::JSON_OBJECT||u->objectValue.size()!=4||!integer(u->get("schemaVersion"),4,4)
       ||!text(u->get("delivery"),"free")||!text(u->get("catalogHash"),APRosterCatalog::Hash)
       ||!text(u->get("scope"),p->get("upgrades")->stringValue.c_str())){error="research scope mismatch";return false;}
    const auto* unit=root.get("unitUnlockPolicy");
    if(text(p->get("units"),"grouped")?unit!=nullptr:!unit||!text(unit->get("mode"),p->get("units")->stringValue.c_str())){error="unit scope mismatch";return false;}
    return true;
}
inline const char* mode(const JsonValue& root){const auto* p=root.get("rosterScopePolicy");return p&&text(p->get("upgrades"),"per_general")?"free-v4-per_general":"free-v4-shared";}
}

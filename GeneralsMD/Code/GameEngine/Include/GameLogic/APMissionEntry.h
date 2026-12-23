#pragma once
#include "GameLogic/ArchipelagoJson.h"
#include "GameLogic/APMapNames.h"
#include <set>
#include <vector>
#include <ostream>

// Versioned AP admission permissions. Combat readiness and location completion
// deliberately do not participate in this contract.
namespace APMissionEntry {
using ArchipelagoJson::JsonValue;
inline const char* generalKey(int g) {
    static const char* keys[]={"air_force","laser","superweapon","tank","infantry","nuke","toxin","demolition","stealth"};
    return g>=0&&g<9?keys[g]:"";
}
inline int generalIndex(const std::string& key) {for(int g=0;g<9;++g)if(key==generalKey(g))return g;return -1;}
inline int mapSlot(const std::string& key) {
    static const char* keys[]={"air_force","laser","superweapon","tank","nuke","stealth","toxin","boss"};
    for(int i=0;i<8;++i)if(key==keys[i])return i;return -1;
}
inline bool number(const JsonValue* v,int lo,int hi) {return v&&v->type==JsonValue::JSON_NUMBER&&std::isfinite(v->numberValue)&&v->numberValue>=lo&&v->numberValue<=hi&&std::floor(v->numberValue)==v->numberValue;}
inline bool text(const JsonValue* v) {return v&&v->type==JsonValue::JSON_STRING&&v->stringValue.find('\0')==std::string::npos;}
struct StartingPair {
    int general = -1;
    std::string opponent;
    bool operator==(const StartingPair& o) const { return general == o.general && opponent == o.opponent; }
    bool operator<(const StartingPair& o) const { return general != o.general ? general < o.general : opponent < o.opponent; }
};
struct Policy {
    int schemaVersion = 0;
    std::string mode,startingOpponent;
    int startingGeneral=-1;
    std::set<int> startingGenerals;
    std::vector<StartingPair> startingPairs;
    std::set<int> enabledGenerals;
    bool enabled()const{return !mode.empty();}
    bool operator==(const Policy& p)const{
        return schemaVersion==p.schemaVersion&&mode==p.mode&&startingOpponent==p.startingOpponent
            &&startingGeneral==p.startingGeneral&&startingGenerals==p.startingGenerals
            &&startingPairs==p.startingPairs&&enabledGenerals==p.enabledGenerals;
    }
};
inline bool legal(int general,const std::string& map) {return general>=0&&general<9&&mapSlot(map)>=0&&map!=generalKey(general);}
inline std::string entryKey(const Policy& p,int general,const std::string& map) {return p.mode=="pair_specific"?std::string(generalKey(general))+":"+map:map;}
inline bool read(const JsonValue& doc,Policy& out,std::string& error) {
    Policy p;const auto* v=doc.get("missionEntryPolicy");if(!v){out=p;return true;}
    if(v->type!=JsonValue::JSON_OBJECT||!number(v->get("schemaVersion"),1,2)||!text(v->get("mode"))
       ||!number(v->get("startingGeneral"),0,8)||!text(v->get("startingOpponent"))) {error="Invalid mission entry policy";return false;}
    p.schemaVersion=(int)v->get("schemaVersion")->numberValue;
    p.mode=v->get("mode")->stringValue;p.startingGeneral=(int)v->get("startingGeneral")->numberValue;p.startingOpponent=v->get("startingOpponent")->stringValue;
    const auto* generals=v->get("enabledGenerals");
    if((p.mode!="shared"&&p.mode!="pair_specific")||!generals||generals->type!=JsonValue::JSON_ARRAY||generals->arrayValue.empty()) {error="Unsupported mission entry mode/roster";return false;}
    for(const auto& g:generals->arrayValue)if(!number(&g,0,8)||!p.enabledGenerals.insert((int)g.numberValue).second){error="Invalid mission entry roster";return false;}
    if(!p.enabledGenerals.count(p.startingGeneral)||!legal(p.startingGeneral,p.startingOpponent)||p.startingOpponent=="boss") {error="Invalid starting mission pair";return false;}
    if(p.schemaVersion==1){
        p.startingGenerals.insert(p.startingGeneral);
        p.startingPairs.push_back(StartingPair{p.startingGeneral,p.startingOpponent});
    }else{
        const auto* sg=v->get("startingGenerals");
        const auto* sp=v->get("startingPairs");
        if(!sg||sg->type!=JsonValue::JSON_ARRAY||sg->arrayValue.empty()
           ||!sp||sp->type!=JsonValue::JSON_ARRAY||sp->arrayValue.empty()){error="Invalid v2 mission entry starting pairs";return false;}
        for(const auto& g:sg->arrayValue)if(!number(&g,0,8)||!p.enabledGenerals.count((int)g.numberValue)||!p.startingGenerals.insert((int)g.numberValue).second){
            error="Invalid v2 startingGenerals";return false;}
        std::set<StartingPair> seenPairs;
        std::set<int> pairGenerals;
        for(const auto& pairObj:sp->arrayValue){
            if(pairObj.type!=JsonValue::JSON_OBJECT||!number(pairObj.get("general"),0,8)||!text(pairObj.get("opponent"))){
                error="Invalid v2 starting pair entry";return false;}
            StartingPair pr{(int)pairObj.get("general")->numberValue,pairObj.get("opponent")->stringValue};
            if(!p.enabledGenerals.count(pr.general)||!legal(pr.general,pr.opponent)||pr.opponent=="boss"||!seenPairs.insert(pr).second){
                error="Illegal or duplicate v2 starting pair";return false;}
            pairGenerals.insert(pr.general);
            p.startingPairs.push_back(pr);
        }
        if(p.startingPairs[0].general!=p.startingGeneral||p.startingPairs[0].opponent!=p.startingOpponent||pairGenerals!=p.startingGenerals){
            error="v2 starting pair metadata mismatch";return false;}
    }
    out=p;return true;
}
inline int itemId(const Policy& p,const std::string& kind,const std::string& key) {
    if(!p.enabled())return -1;
    if(kind=="unlock_general"){int g=generalIndex(key);return p.enabledGenerals.count(g)?270190000+g:-1;}
    if(kind!="unlock_entry")return -1;
    if(p.mode=="shared"){int m=mapSlot(key);return m>=0&&m<7?270190100+m:-1;}
    size_t colon=key.find(':');if(colon==std::string::npos)return -1;
    int g=generalIndex(key.substr(0,colon));std::string map=key.substr(colon+1);int m=mapSlot(map);
    return p.enabledGenerals.count(g)&&m>=0&&m<7&&legal(g,map)?270190200+g*8+m:-1;
}
template<class String> inline bool readEntries(const JsonValue& doc,const Policy& p,std::set<String>& out,std::string& error) {
    std::set<String> staged;const auto* v=doc.get("receivedMissionEntries");
    if(!p.enabled()){if(v){error="Mission entries require a policy";return false;}out.swap(staged);return true;}
    if(!v||v->type!=JsonValue::JSON_ARRAY){error="Missing mission entries";return false;}
    for(const auto& key:v->arrayValue)if(!text(&key)||itemId(p,"unlock_entry",key.stringValue)<0||!staged.insert(String(key.stringValue.c_str())).second){error="Invalid or duplicate mission entry";return false;}
    for(const auto& pr:p.startingPairs)if(!staged.count(String(entryKey(p,pr.general,pr.opponent).c_str()))){error="Missing starting mission entry";return false;}
    out.swap(staged);return true;
}
template<class String> inline bool canEnter(const Policy& p,int general,const std::string& map,const std::set<int>& owned,const std::set<String>& entries,bool medals) {
    return p.enabled()&&p.enabledGenerals.count(general)&&owned.count(general)&&legal(general,map)
        &&(map=="boss"?medals:entries.count(String(entryKey(p,general,map).c_str()))!=0);
}
inline void write(std::ostream& out,const Policy& p) {
    if(!p.enabled())return;
    const int sv=p.schemaVersion>=2?2:1;
    out<<"  \"missionEntryPolicy\": {\"schemaVersion\":"<<sv<<",\"mode\":\""<<p.mode<<"\",\"startingGeneral\":"<<p.startingGeneral<<",\"startingOpponent\":\""<<p.startingOpponent<<"\",";
    if(sv==2){
        out<<"\"startingGenerals\":[";
        bool c1=false;for(int g:p.startingGenerals){if(c1)out<<',';out<<g;c1=true;}
        out<<"],\"startingPairs\":[";
        bool c2=false;for(const auto& pr:p.startingPairs){if(c2)out<<',';out<<"{\"general\":"<<pr.general<<",\"opponent\":\""<<pr.opponent<<"\"}";c2=true;}
        out<<"],";
    }
    out<<"\"enabledGenerals\":[";
    bool comma=false;for(int g:p.enabledGenerals){if(comma)out<<',';out<<g;comma=true;}out<<"]},\n";
}
inline int templateGeneral(const char* name) {
    static const char* names[]={"FactionAmericaAirForceGeneral","FactionAmericaLaserGeneral","FactionAmericaSuperWeaponGeneral","FactionChinaTankGeneral","FactionChinaInfantryGeneral","FactionChinaNukeGeneral","FactionGLAToxinGeneral","FactionGLADemolitionGeneral","FactionGLAStealthGeneral"};
    for(int g=0;g<9;++g)if(APMapNames::equal(name,names[g]))return g;return -1;
}
inline int campaignGeneral(const char* name) {
    // Reviewed native Campaign.ini identities, not sorted UI button indices.
    static const char* names[]={"CHALLENGE_0","CHALLENGE_5","CHALLENGE_3","CHALLENGE_4","CHALLENGE_7","CHALLENGE_2","CHALLENGE_1","CHALLENGE_8","CHALLENGE_6"};
    for(int g=0;g<9;++g)if(APMapNames::equal(name,names[g]))return g;return -1;
}
}

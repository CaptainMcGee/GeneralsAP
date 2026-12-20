#include "GameLogic/ArchipelagoProgress.h"
#include "GameLogic/FoundrySlotValidation.h"
#include <filesystem>
#include <iostream>
#include <stdexcept>
using ArchipelagoJson::JsonValue;
static int checks=0;
static void check(bool yes,const std::string& why){if(!yes)throw std::runtime_error(why);++checks;}
static std::string read(const std::filesystem::path& p){std::ifstream f(p,std::ios::binary);if(!f)throw std::runtime_error("Missing fixture");return {std::istreambuf_iterator<char>(f),{}};}
static JsonValue number(int n){JsonValue v;v.type=JsonValue::JSON_NUMBER;v.numberValue=n;return v;}
int main(int argc,char**argv){try{
    check(argc==2,"Explicit isolated fixtures required");
    for(const auto& file:std::filesystem::directory_iterator(argv[1])){
        auto path=file.path();const auto name=path.filename().string();
        if(name.find("slot-")!=0||name.find(".inbound.json")==std::string::npos)continue;
        JsonValue inbound;std::vector<ArchipelagoProgress::Receipt> receipts;std::string error;
        check(ArchipelagoProgress::parseInbound(read(path),inbound,receipts,error),error);
        auto slotPath=path;slotPath.replace_filename(name.substr(0,name.find(".inbound.json"))+".json");
        JsonValue slot;check(ArchipelagoJson::JsonParser(read(slotPath)).parse(slot,error),error);
        check(FoundrySlotValidation::validate(slot,error),error);
        APReinforcements::Policy policy;APReinforcements::State state;
        check(APReinforcements::read(inbound,policy,error),error);
        int cursor=-1;
        auto apply=[&]{return ArchipelagoProgress::applyReceipts(receipts,cursor,[](const std::string&){return false;},
            [](const std::string&){return false;},[](const std::string&){return false;},
            [](const auto&){return false;},[](const std::string&){return false;},[](const auto&){return false;},
            [](const auto&){return false;},[](const auto&){return false;},
            [&](const auto& r){return APReinforcements::receive(policy,state,r.sequence,r.groupId);},error);};
        check(apply(),error);check(state.size()==receipts.size(),"Dropped reinforcement entitlement");
        auto before=state;check(apply()&&state==before,"Replay changed starting force");
        for(int g=0;g<9;g++){
            APReinforcements::Opening opening;opening.arm(false);
            check(opening.seal(policy,"seed","slot",cursor),"Fresh start not sealed");
            check(!opening.seal(policy,"seed","slot",cursor),"Duplicate opening deployment admitted");
            auto army=APReinforcements::army(policy,state,g,cursor,[](const auto&){return true;});
            int expected=0;for(const auto& r:APReinforcementCatalog::Entries)if(r.general==g)expected+=APReinforcements::limit(policy,r.key);
            check(army.size()==expected,"Incorrect general/count army");
            check(APReinforcements::army(policy,state,g,cursor,[](const auto&){return false;}).empty(),"Missing unlock/promotion bypassed");
            check(APReinforcements::army(policy,state,g,-1,[](const auto&){return true;}).empty(),"Late receipts entered frozen opening");
            opening.arm(true);check(!opening.seal(policy,"seed","slot",cursor),"Loading a save respawned units");
        }
        // Round-trip the production policy/history writer through the native reader.
        std::ostringstream out;out<<'{';APReinforcements::write(out,policy,&state);out<<"\"end\":0}";
        JsonValue saved;check(ArchipelagoJson::JsonParser(out.str()).parse(saved,error),error);
        APReinforcements::Policy restored;APReinforcements::State restoredState;
        check(APReinforcements::read(saved,restored,error)&&APReinforcements::saved(saved,restored,restoredState,error)&&restoredState==state,error);
        auto corrupt=saved;corrupt.objectValue["receivedReinforcements"].arrayValue.push_back(corrupt.get("receivedReinforcements")->arrayValue[0]);
        check(!APReinforcements::saved(corrupt,restored,restoredState,error),"Duplicate saved receipt accepted");
        check(restoredState==state,"Failed restore overwrote intact ownership");
        std::ostringstream full;full<<'{';APReinforcements::write(full,policy,&state);
        full<<"\"version\":11,\"seedId\":\"test-seed\",\"slotName\":\"test-slot\",\"lastImportedSessionNonce\":\"nonce\","
            "\"unlockedUnits\":[],\"unlockedBuildings\":[],\"unlockedGroupIds\":[],\"completedChecks\":[],\"completedLocations\":[],"
            "\"capturedBuildingState\":[],\"supplyPileState\":[],\"localFallbackUnlockSeed\":0,\"localFallbackConsumedCount\":0,"
            "\"missionStartOptionsApplied\":false,\"startingGenerals\":"<<ArchipelagoProgress::jsonText(*inbound.get("startingGenerals"))
            <<",\"unlockedGenerals\":"<<ArchipelagoProgress::jsonText(*inbound.get("startingGenerals"))
            <<",\"lastAppliedReceivedItemSequence\":"<<cursor
            <<",\"sessionOptions\":{\"startingCashBonus\":0,\"productionMultiplier\":1,\"disableZoomLimit\":false,\"starterGenerals\":"
            <<ArchipelagoProgress::jsonText(*inbound.get("startingGenerals"))<<"}}";
        auto savePath=path;savePath.replace_extension("saved-progress.json");
        check(ArchipelagoProgress::commitSave(savePath.string(),full.str(),error),error);
        JsonValue loaded;check(ArchipelagoProgress::loadSave(savePath.string(),{"test-seed","test-slot"},loaded,error),error);
        auto priorBytes=read(savePath);
        auto rollback=loaded;rollback.objectValue["receivedReinforcements"].arrayValue.pop_back();
        check(!ArchipelagoProgress::commitSave(savePath.string(),ArchipelagoProgress::jsonText(rollback),error)&&read(savePath)==priorBytes,"Rollback lost saved troops");
        auto wrong=loaded;wrong.objectValue["slotName"].stringValue="wrong-slot";
        check(!ArchipelagoProgress::commitSave(savePath.string(),ArchipelagoProgress::jsonText(wrong),error)&&read(savePath)==priorBytes,"Wrong seed replaced progress");
        auto replacement=loaded;replacement.objectValue.erase("reinforcementPolicy");replacement.objectValue.erase("receivedReinforcements");replacement.objectValue["version"]=number(5);
        check(!ArchipelagoProgress::commitSave(savePath.string(),ArchipelagoProgress::jsonText(replacement),error)&&read(savePath)==priorBytes,"Policy removal replaced progress");
        ArchipelagoProgress::WriteHooks failWrite;failWrite.write=[](HANDLE,const std::string&){return false;};
        check(!ArchipelagoProgress::commitSave(savePath.string(),full.str(),error,false,failWrite)&&read(savePath)==priorBytes,"Interrupted write destroyed progress");
        ArchipelagoProgress::WriteHooks failReplace;failReplace.replace=[](const char*,const char*){return false;};
        check(!ArchipelagoProgress::commitSave(savePath.string(),full.str(),error,false,failReplace)&&read(savePath)==priorBytes,"Failed publication destroyed progress");
        corrupt=slot;corrupt.objectValue["logicModel"].stringValue="generalszh-foundry-roster-scope-v1";
        check(!FoundrySlotValidation::validate(corrupt,error),"Legacy reader model admitted new semantics");
        auto bad=receipts;bad[0].groupId="unknown";int mark=-1;check(!ArchipelagoProgress::applyReceipts(bad,mark,
            [](const std::string&){return false;},[](const std::string&){return false;},[](const std::string&){return false;},
            [](const auto&){return false;},[](const std::string&){return false;},[](const auto&){return false;},[](const auto&){return false;},[](const auto&){return false;},
            [&](const auto& r){return APReinforcements::receive(policy,state,r.sequence,r.groupId);},error)&&mark==-1,"Failed grant advanced cursor");
    }
    JsonValue expression;std::string error;
    check(ArchipelagoJson::JsonParser("{\"all\":[{\"item\":\"factory\"},{\"science\":\"promotion\"}]}").parse(expression,error),error);
    check(!APReinforcements::expression(expression,[](auto){return true;},[](auto){return false;}),"Separate promotion bypassed");
    check(!APReinforcements::expression(expression,[](auto){return false;},[](auto){return true;}),"Building permission bypassed");
    check(APReinforcements::expression(expression,[](auto){return true;},[](auto){return true;}),"Legal permissions rejected");
    check(checks>500,"Incomplete native matrix");std::cout<<"PASS "<<checks<<" native reinforcement checks; no engine/game\n";return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}

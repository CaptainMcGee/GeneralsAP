#include "GameLogic/FoundrySlotValidation.h"
#include <fstream>
#include <sstream>
#include <iostream>
int main(int argc,char** argv){
 if(argc<2||argc>3)return 2;std::ifstream input(argv[1]);std::ostringstream bytes;bytes<<input.rdbuf();
 ArchipelagoJson::JsonValue root;std::string error;const std::string text=bytes.str();
 if(!ArchipelagoJson::JsonParser(text).parse(root,error)||!FoundrySlotValidation::validate(root,error)){std::cerr<<error<<'\n';return 1;}
 APSupplyEconomy::Policy supply;APMoneyPolicy::Policy money;
 if(!APSupplyEconomy::read(root,supply,error)||!supply.enabled()||!APMoneyPolicy::read(root,money,error)||money.cap!=(argc==3?std::stoi(argv[2]):8500))return 1;
 auto bad=root;bad.objectValue["supplyEconomyPolicy"].objectValue["reserveBoxes"].numberValue=41;
 if(FoundrySlotValidation::validate(bad,error))return 1;
 if(money.cappedNative){
    bad=root;bad.objectValue["startingMoneyPolicy"].objectValue["openingCeiling"].numberValue=15500;
    if(FoundrySlotValidation::validate(bad,error))return 1;
    std::ostringstream saved;saved<<"{";APMoneyPolicy::write(saved,money);APSupplyEconomy::write(saved,supply);saved<<"\"saved\":true}";
    ArchipelagoJson::JsonValue restored;APMoneyPolicy::Policy decoded;
    const std::string encoded=saved.str();
    if(!ArchipelagoJson::JsonParser(encoded).parse(restored,error) || !APMoneyPolicy::read(restored,decoded,error)
        || !decoded.cappedNative || decoded.id!=money.id)return 1;
 }
 bad=root;bad.objectValue.erase("supplyEconomyPolicy");if(FoundrySlotValidation::validate(bad,error))return 1;
 bad=root;bad.objectValue["combatProfileHash"].stringValue="wrong";if(FoundrySlotValidation::validate(bad,error))return 1;
 bad=root;bad.objectValue["logicModel"].stringValue="generalszh-foundry-v1";if(FoundrySlotValidation::validate(bad,error))return 1;
 bad=root;bad.objectValue["logicModel"].stringValue=supply.schemaVersion==2?"generalszh-foundry-supply-economy-v1":"generalszh-foundry-supply-economy-v2";if(FoundrySlotValidation::validate(bad,error))return 1;
 unsigned roots=0;for(const auto& camp:root.get("maps")->get("tank")->get("clusters")->arrayValue)roots+=(unsigned)camp.get("units")->arrayValue.size();
 if(roots!=24)return 1;
 std::cout<<"PASS: actual Python supply slot "<<supply.id<<", money cap"<<money.cap<<",24 Tank roots; native rejected mutated/missing supply, old/v1-v2 model mismatch and wrong combat hash\n";return 0;
}

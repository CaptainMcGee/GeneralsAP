#include "GameLogic/ArchipelagoProgress.h"
#include <iostream>
#include <stdexcept>

using namespace ArchipelagoProgress;

static void check(bool ok, const char* message)
{
    if (!ok) throw std::runtime_error(message);
}

static std::string snapshot()
{
    return R"({"version":5,"seedId":"seed-a","slotName":"Tester",
"lastImportedSessionNonce":"connection-old","lastAppliedReceivedItemSequence":2,
"unlockedUnits":[],"unlockedBuildings":[],"unlockedGroupIds":["Shared_Tanks"],
"unlockedGenerals":[2],"startingGenerals":[2],"completedLocations":[270000003],
"completedChecks":["mission.tank.victory"],"capturedBuildingState":[],"supplyPileState":[],
"sessionOptions":{"startingCashBonus":2000,"productionMultiplier":1.25,"disableZoomLimit":false,"starterGenerals":[2]},
"missionStartOptionsApplied":true,"localFallbackUnlockSeed":4294967295,"localFallbackConsumedCount":0})";
}

static JsonValue number(double n) { JsonValue v; v.type = JsonValue::JSON_NUMBER; v.numberValue = n; return v; }
static JsonValue string(const std::string& s) { JsonValue v; v.type = JsonValue::JSON_STRING; v.stringValue = s; return v; }
static bool partialWrite(HANDLE file, const std::string& bytes)
{
    DWORD written = 0;
    check(WriteFile(file, bytes.data(), 9, &written, NULL) && written == 9, "partial-write injection failed");
    return false;
}
static bool failedFlush(HANDLE file, const std::string& bytes)
{
    DWORD written = 0;
    check(WriteFile(file, bytes.data(), (DWORD)bytes.size(), &written, NULL) && written == bytes.size(), "flush injection failed");
    return false;
}
static bool failedReplace(const char*, const char*) { return false; }
static std::string readBytes(const std::string& path)
{
    std::ifstream f(path.c_str(), std::ios::binary);
    std::ostringstream out; out << f.rdbuf(); return out.str();
}

int main(int argc, char** argv)
{
    check(sizeof(void*) == 8, "helper test must run as x64; engine objects are checked separately");
    char base[MAX_PATH];
    check(GetTempPathA(MAX_PATH, base) != 0, "temporary path unavailable");
    std::ostringstream folderName; folderName << base << "generalsap-progress-test-" << GetCurrentProcessId();
    const std::string folder = folderName.str();
    check(CreateDirectoryA(folder.c_str(), NULL) != 0, "exclusive test directory unavailable");
    const std::string path = folder + "\\ArchipelagoState.json";
    int status = 0;
    try
    {
        std::string error;
        {
            JsonValue doc;check(JsonParser(R"({"supplyEconomyPolicy":{"schemaVersion":1,"id":"supply-economy-v1","yieldStepPercent":10,"yieldCopies":2,"reserveBoxes":40,"reserveCopies":2}})").parse(doc,error),"supply fixture");
            APSupplyEconomy::Policy policy;check(APSupplyEconomy::read(doc,policy,error)&&policy.enabled(),"fixed supply policy refused");
            JsonValue malformed=doc;malformed.objectValue["supplyEconomyPolicy"].objectValue["reserveBoxes"]=number(41);
            check(!APSupplyEconomy::read(malformed,policy,error),"supply arbitrary reserve accepted");
            check(APSupplyEconomy::read(doc,policy,error),"supply restore policy");
            std::set<int> yields,reserves;
            check(APSupplyEconomy::receive(policy,yields,reserves,1,"supply_yield"),"supply receive");
            check(APSupplyEconomy::receive(policy,yields,reserves,1,"supply_yield")&&yields.size()==1,"supply replay");
            check(!APSupplyEconomy::receive(policy,yields,reserves,1,"supply_reserve"),"supply cross family collision");
            for(int i=2;i<6;++i)check(APSupplyEconomy::receive(policy,yields,reserves,i,"supply_yield"),"supply excess receipt stalled");
            unsigned int carry=0,total=0;for(int i=0;i<7;++i)total+=APSupplyEconomy::bonus(1,1,carry);
            check(total==0&&carry==70,"supply fractional carry");
            total+=APSupplyEconomy::bonus(3,1,carry);check(total==1&&carry==0,"supply aggregate rounding");
            check(APSupplyEconomy::bonus(75,yields.size(),carry)==15&&carry==0,"supply effect cap");
            JsonValue receipt;check(JsonParser(R"({"groupId":"supply_yield","apItemId":270100407})").parse(receipt,error),"receipt fixture");
            check(APSupplyEconomy::receipt(receipt,policy),"supply exact item refused");receipt.objectValue["apItemId"]=number(270100408);
            check(!APSupplyEconomy::receipt(receipt,policy),"supply wrong identity accepted");
            JsonValue savedSupply;check(JsonParser(snapshot()).parse(savedSupply,error),"supply save fixture");
            savedSupply.objectValue["version"]=number(13);savedSupply.objectValue["lastAppliedReceivedItemSequence"]=number(9);
            savedSupply.objectValue["supplyEconomyPolicy"]=*doc.get("supplyEconomyPolicy");
            JsonValue history;check(JsonParser(R"({"supply_yield":[1,4,7],"supply_reserve":[2,9]})").parse(history,error),"supply history fixture");
            savedSupply.objectValue["receivedSupplyEconomy"]=history;
            check(validateProgress(savedSupply,true,error),"version13 sparse supply save refused");
            auto wrongSave=savedSupply;wrongSave.objectValue["version"]=number(12);
            check(!validateProgress(wrongSave,true,error),"supply legacy version accepted");
            wrongSave=savedSupply;wrongSave.objectValue["lastAppliedReceivedItemSequence"]=number(8);
            check(!validateProgress(wrongSave,true,error),"supply receipt beyond cursor accepted");
            wrongSave=savedSupply;wrongSave.objectValue["receivedSupplyEconomy"].objectValue["supply_reserve"].arrayValue[0]=number(1);
            check(!validateProgress(wrongSave,true,error),"saved cross-family supply collision accepted");
            std::cout<<"PASS: fixed supply policy, exact receipt identity, replay, cross-family collision, excess receipt progress, additive base-only integer carry/cap\n";
        }
        {
            using namespace APSupplyEconomy;
            Policy v1,v2;check(fromId("supply-economy-v1",v1)&&fromId("supply-economy-v2:5:30:40:80",v2),"supply version identities");
            std::ostringstream archived;write(archived,v1);
            check(archived.str()==R"("supplyEconomyPolicy":{"schemaVersion":1,"id":"supply-economy-v1","yieldStepPercent":10,"yieldCopies":2,"reserveBoxes":40,"reserveCopies":2},)","v1 supply serialization bytes changed");
            auto document=[&](const Policy& p){std::ostringstream encoded;write(encoded,p);std::string text="{"+encoded.str();text.back()='}';JsonValue d;check(JsonParser(text).parse(d,error),"supply encoded policy fixture");return d;};
            JsonValue defaults=document(v2);Policy restored;check(read(defaults,restored,error)&&restored.id==v2.id,"v2 supply writer/reader roundtrip");
            const char* invalidIds[]={"supply-economy-v2:6:30:40:80","supply-economy-v2:5:7:40:80","supply-economy-v2:5:35:40:80","supply-economy-v2:5:30:19:80","supply-economy-v2:5:30:81:80","supply-economy-v2:5:30:40:161","supply-economy-v2:05:30:40:80","supply-economy-v2:5:30:40:80:0","supply-economy-v2:5:30:40:-1"};
            for(const char* id:invalidIds)check(!fromId(id,restored),"invalid/noncanonical v2 supply identity admitted");
            auto malformed=defaults;malformed.objectValue["supplyEconomyPolicy"].objectValue["yieldStepPercent"]=number(10);
            check(!read(malformed,restored,error),"v2 parameter/identity mismatch admitted");
            malformed=defaults;malformed.objectValue["supplyEconomyPolicy"].objectValue["yieldCopies"]=number(2);
            check(!read(malformed,restored,error),"v2 accepted obsolete/extra fields");
            for(int step:{5,10,15})for(int cap=0;cap<=30;cap+=5){
                Policy p;check(fromId(identity(step,cap,40,80),p),"valid yield policy refused");
                for(int copies=0;copies<=10;++copies){unsigned int carry=0,total=0;
                    for(int delivery=0;delivery<4;++delivery)total+=bonus(p,75,(size_t)copies,carry);
                    check(total==(unsigned int)(3*(std::min)(step*copies,cap))&&carry==0,"v2 yield cap/partial/fractional mismatch");
                }
            }
            // Every approved integer reserve step/cap, including cap<step and partial final copies.
            const std::set<int> ledger={1,4,7,10,13,16,19,22,25,28};
            for(int step=20;step<=80;++step)for(int cap=0;cap<=160;++cap){
                Policy p;check(fromId(identity(5,30,step,cap),p),"valid reserve policy refused");
                for(size_t oldCount=0;oldCount<=reserveCopies(p);++oldCount){
                    std::set<int> applied,entitled;auto it=ledger.begin();for(size_t i=0;i<oldCount;++i)applied.insert(*it++);
                    int delta=-1;check(reservePlan(p,ledger,applied,entitled,delta),"v2 reserve plan refused old save");
                    check(entitled.size()==reserveCopies(p)&&delta==cap-(std::min)((int)oldCount*step,cap),"v2 reserve cap/partial/old-save delta");
                    int replay=-1;std::set<int> repeated;check(reservePlan(p,ledger,entitled,repeated,replay)&&replay==0&&repeated==entitled,"v2 reserve replay replenished stock");
                }
            }
            Policy partial;check(fromId("supply-economy-v2:15:5:24:50",partial),"smaller-than-step policy refused");
            unsigned int carry=0;check(bonus(partial,100,1,carry)==5,"yield cap smaller than step");
            std::set<int> entitled;int delta=0;check(reservePlan(partial,{1,4,7,10},{1,4},entitled,delta)&&delta==2&&entitled==std::set<int>({1,4,7}),"partial last reserve grant");
            check(!reservePlan(partial,{1,4,7,10},{1,4,7,10},entitled,delta),"saved excess application admitted");
            Policy disabled;check(fromId("supply-economy-v2:5:0:40:0",disabled),"zero-family policy refused");
            std::set<int> yields,reserves;check(!receive(disabled,yields,reserves,0,"supply_yield")&&!receive(disabled,yields,reserves,1,"supply_reserve"),"disabled supply family accepted receipt");
            for(int i=0;i<20;++i)check(receive(v2,yields,reserves,i,"supply_yield"),"v2 excess yield receipt stalled later AP history");
            check(yields.size()==20,"v2 excess receipt history lost");
            JsonValue save;check(JsonParser(snapshot()).parse(save,error),"v2 progress fixture");
            save.objectValue["version"]=number(13);save.objectValue["lastAppliedReceivedItemSequence"]=number(28);
            save.objectValue["supplyEconomyPolicy"]=*defaults.get("supplyEconomyPolicy");
            JsonValue history;check(JsonParser(R"({"supply_yield":[0,3,6,9,12,15,18],"supply_reserve":[1,4,7,10,13,16,19,22]})").parse(history,error),"v2 sparse history fixture");
            save.objectValue["receivedSupplyEconomy"]=history;check(validateProgress(save,true,error),"v2 save13 sparse/excess history refused");
            save.objectValue["supplyEconomyPolicy"]=*document(disabled).get("supplyEconomyPolicy");
            check(!validateProgress(save,true,error),"v2 disabled family restored owned receipts");
            auto moneyDoc=defaults;
            auto money=[&](int cap){JsonValue value;const std::string encoded=R"({"schemaVersion":2,"step":500,"cap":)"+std::to_string(cap)+R"(,"initialCash":5000,"rewardsEnabled":true,"id":"starting-money-v2:500:)"+std::to_string(cap)+R"(:5000:1"})";check(JsonParser(encoded).parse(value,error),"supply money fixture");return value;};
            APMoneyPolicy::Policy funds;moneyDoc.objectValue["startingMoneyPolicy"]=money(30000);
            check(APMoneyPolicy::read(moneyDoc,funds,error)&&funds.cap==30000,"v2 maximum money cap refused");
            moneyDoc.objectValue["startingMoneyPolicy"]=money(30001);check(!APMoneyPolicy::read(moneyDoc,funds,error),"v2 money above bound admitted");
            moneyDoc.objectValue["supplyEconomyPolicy"]=*document(v1).get("supplyEconomyPolicy");moneyDoc.objectValue["startingMoneyPolicy"]=money(12000);
            check(APMoneyPolicy::read(moneyDoc,funds,error),"v1 money12000 changed");moneyDoc.objectValue["startingMoneyPolicy"]=money(12500);check(!APMoneyPolicy::read(moneyDoc,funds,error),"v1 gained v2 money cap");
            moneyDoc.objectValue.erase("supplyEconomyPolicy");moneyDoc.objectValue["startingMoneyPolicy"]=money(6000);check(APMoneyPolicy::read(moneyDoc,funds,error),"legacy money6000 changed");
            moneyDoc.objectValue["startingMoneyPolicy"]=money(6500);check(!APMoneyPolicy::read(moneyDoc,funds,error),"legacy gained extended money cap");
            std::cout<<"PASS: v1 exact bytes; v2 bounded identities/disabled/excess receipts, all yield steps/caps and integer reserve20..80/cap0..160, partial last copies, old-save/replay, save13 and money6000/12000/30000 boundaries\n";
        }
        std::set<std::string> smokeChecks;
        check(parseSmokeChecks(std::string(R"({"metadata":{"completedChecks":["ignored"]},"completedChecks":["mission\u002etank\u002evictory","cluster.tank.c02.u01","mission.tank.victory"]})"), smokeChecks, error), "escaped smoke check rejected");
        check(smokeChecks == std::set<std::string>{"mission.tank.victory", "cluster.tank.c02.u01"}, "smoke check decoding, top-level selection or deduplication failed");
        check(parseSmokeChecks(std::string(R"({"completedChecks":["quote\"slash\\bracket]","\uD83D\uDE00"]})"), smokeChecks, error), "JSON string escapes rejected");
        check(smokeChecks.count("quote\"slash\\bracket]") == 1 && smokeChecks.count("\xF0\x9F\x98\x80") == 1, "escaped JSON string was changed");
        const std::set<std::string> beforeSmoke = smokeChecks;
        const char* badSmoke[] = {
            R"({"metadata":{"completedChecks":["nested.only"]}})",
            R"({"completedChecks":"mission.tank.victory"})",
            R"({"completedChecks":["mission.tank.victory",1]})",
            R"({"completedChecks":["mission.tank.victory",null]})",
            R"({"completedChecks":["mission.tank.victory",""]})",
            R"({"completedChecks":["mission\u0000.tank.victory"]})",
            R"({"completedChecks":["bad\qescape"]})",
            R"({"completedChecks":["mission.tank.victory"])",
            R"({"completedChecks":[],"completedChecks":["duplicate.key"]})",
            R"({"completedChecks":[]} trailing)",
        };
        for (const char* invalid : badSmoke)
        {
            check(!parseSmokeChecks(std::string(invalid), smokeChecks, error), "malformed smoke command admitted");
            check(smokeChecks == beforeSmoke, "invalid smoke command partially mutated requested checks");
        }
        check(parseSmokeChecks(std::string(R"({"completedChecks":[]})"), smokeChecks, error) && smokeChecks.empty(), "empty smoke command not preserved");
        const Identity owner("seed-a", "Tester");
        check(admitIdentity(Identity(), owner, false, error), "fresh binding refused");
        check(admitIdentity(owner, owner, true, error), "same-seed reconnect refused");
        check(!admitIdentity(owner, Identity("seed-b", "Tester"), true, error), "other seed admitted");
        check(!admitIdentity(owner, Identity("seed-a", "Other"), true, error), "other slot admitted");
        check(!admitIdentity(Identity(), owner, true, error), "ambiguous legacy progress adopted");
        check(!admitIdentity(owner, Identity(), false, error), "missing identity admitted");
        check(admitSeedStarters({}, {}, {6}, false, error), "fresh explicit starters refused");
        check(admitSeedStarters({2}, {2}, {2, 5, 6}, false, error), "compatible default starter refused");
        check(!admitSeedStarters({2}, {2}, {6}, false, error), "default Superweapons leaked into Toxin-only seed");
        check(!admitSeedStarters({6}, {2, 6}, {6}, true, error), "incompatible unlocked general admitted");
        check(!admitSeedStarters({6}, {6}, {6, 7}, true, error), "bound seed silently changed starter selection");
        check(admitSeedStarters({6}, {6}, {6}, true, error), "same-seed starter replay refused");

        JsonValue saved;
        check(stageSave(snapshot(), owner, saved, error), "valid snapshot rejected");
        check(GetFileAttributesA(path.c_str()) == INVALID_FILE_ATTRIBUTES && GetLastError() == ERROR_FILE_NOT_FOUND,
            "initial destination must genuinely be absent");
        check(commitSave(path, snapshot(), error), "initial save failed");
        JsonValue loaded;
        check(loadSave(path, owner, loaded, error), "restart load failed");
        check(jsonText(saved) == jsonText(loaded), "restart changed progress");
        const std::string before = jsonText(loaded);
        check(!loadSave(path, Identity("seed-b", "Tester"), loaded, error), "cross-seed load accepted");
        check(jsonText(loaded) == before, "cross-seed load mutated staged state");

        // Feed the real inbound parser with the bridge's structure and sparse AP indices.
        JsonValue inbound = saved;
        inbound.objectValue["bridgeVersion"] = number(1);
        inbound.objectValue["sessionNonce"] = string("connection-new");
        inbound.objectValue["slotDataVersion"] = number(2);
        inbound.objectValue["slotDataPath"] = string("Seed-Slot-Data.json");
        inbound.objectValue["slotDataHash"] = string("test-hash");
        JsonValue items;
        check(JsonParser(R"([{"sequence":2,"kind":"unlock_group","groupId":"Shared_Tanks"},{"sequence":7,"kind":"unlock_group","groupId":"Missing_Group"},{"sequence":12,"kind":"unlock_group","groupId":"Shared_Artillery"}])").parse(items, error), "receipt fixture parse failed");
        inbound.objectValue["receivedItems"] = items;
        JsonValue parsedInbound;
        std::vector<Receipt> receipts;
        check(parseInbound(jsonText(inbound), parsedInbound, receipts, error), "valid inbound rejected");
        JsonValue selectedInbound = inbound;
        selectedInbound.objectValue["seedStarterGenerals"] = *inbound.get("startingGenerals");
        check(parseInbound(jsonText(selectedInbound), parsedInbound, receipts, error), "consistent explicit starters rejected");
        selectedInbound.objectValue["seedStarterGenerals"].arrayValue[0] = number(6);
        check(!parseInbound(jsonText(selectedInbound), parsedInbound, receipts, error), "starter serialization mismatch accepted");
        selectedInbound.objectValue["seedStarterGenerals"] = *inbound.get("startingGenerals");
        selectedInbound.objectValue["seedStarterGenerals"].arrayValue.push_back(number(2));
        check(!parseInbound(jsonText(selectedInbound), parsedInbound, receipts, error), "duplicate explicit starter accepted");
        check(parseInbound(jsonText(inbound), parsedInbound, receipts, error), "legacy fixture shape rejected");
        const std::string goodInbound = jsonText(parsedInbound);
        JsonValue duplicateInbound = inbound;
        duplicateInbound.objectValue["receivedItems"].arrayValue.push_back(items.arrayValue[0]);
        check(!parseInbound(jsonText(duplicateInbound), parsedInbound, receipts, error), "duplicate sequence accepted");
        check(jsonText(parsedInbound) == goodInbound && receipts.size() == 3, "invalid inbound mutated staged history");
        int cursor = intField(loaded, "lastAppliedReceivedItemSequence");
        std::set<std::string> granted;
        stringSet(loaded, "unlockedGroupIds", granted);
        int calls = 0;
        check(!applyReceipts(receipts, cursor, [&](const std::string& id) {
            ++calls;
            if (id == "Missing_Group") return false;
            granted.insert(id); return true;
        }, error), "failed grant consumed");
        check(cursor == 2 && calls == 1 && granted.size() == 1, "failure skipped ahead or replayed success");
        check(applyReceipts(receipts, cursor, [&](const std::string& id) { ++calls; granted.insert(id); return true; }, error), "fixed grant not replayable");
        check(cursor == 12 && calls == 3 && granted.size() == 3, "sparse receipts not granted once");
        check(applyReceipts(receipts, cursor, [&](const std::string&) { ++calls; return true; }, error), "replay failed");
        check(calls == 3, "successful receipt callback replayed");
        std::vector<Receipt> unsupported(1, Receipt{20, "unsupported", "Shared_Tanks"});
        check(!applyReceipts(unsupported, cursor, [&](const std::string&) { ++calls; return true; }, error), "unsupported kind consumed");
        check(cursor == 12 && calls == 3, "unsupported receipt advanced cursor");

        JsonValue next = loaded;
        next.objectValue["lastAppliedReceivedItemSequence"] = number(cursor);
        next.objectValue["lastImportedSessionNonce"] = string("connection-new");
        JsonValue groups; groups.type = JsonValue::JSON_ARRAY;
        for (std::set<std::string>::const_iterator it = granted.begin(); it != granted.end(); ++it) groups.arrayValue.push_back(string(*it));
        next.objectValue["unlockedGroupIds"] = groups;
        const std::string nextBytes = jsonText(next);
        const std::string originalBytes = readBytes(path);
        WriteHooks hooks;
        hooks.write = partialWrite;
        check(!commitSave(path, nextBytes, error, false, hooks), "partial write reported success");
        check(readBytes(path) == originalBytes, "partial write damaged last good file");
        hooks.write = failedFlush;
        check(!commitSave(path, nextBytes, error, false, hooks), "failed flush reported success");
        check(readBytes(path) == originalBytes, "failed flush damaged last good file");
        hooks.write = writeAndFlush; hooks.replace = failedReplace;
        check(!commitSave(path, nextBytes, error, false, hooks), "failed replacement reported success");
        check(readBytes(path) == originalBytes, "failed replacement damaged last good file");
        HANDLE held = CreateFileA(path.c_str(), GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
        check(held != INVALID_HANDLE_VALUE, "cannot inject Windows sharing failure");
        const bool replacedWhileHeld = commitSave(path, nextBytes, error);
        CloseHandle(held);
        check(!replacedWhileHeld && readBytes(path) == originalBytes, "Windows sharing failure did not preserve old file");
        held = CreateFileA(path.c_str(), GENERIC_READ, 0, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
        check(held != INVALID_HANDLE_VALUE, "cannot inject unreadable destination");
        const bool replacedUnreadable = commitSave(path, nextBytes, error);
        const bool rejectedRead = error == "cannot open save";
        CloseHandle(held);
        check(!replacedUnreadable && rejectedRead && readBytes(path) == originalBytes,
            "unreadable destination was not refused before replacement");
        check(commitSave(path, nextBytes, error), "retry after replacement failure failed");
        check(loadSave(path, owner, loaded, error), "committed save failed to load");
        check(intField(loaded, "lastAppliedReceivedItemSequence") == 12, "cursor not committed with grants");
        check(loaded.get("unlockedGroupIds")->arrayValue.size() == 3, "grants lost on restart");
        check(loaded.get("missionStartOptionsApplied")->boolValue, "reconnect rearmed saved starting options");
        check(loaded.get("completedChecks")->arrayValue.size() == 1 && loaded.get("completedLocations")->arrayValue.size() == 1, "completed checks lost");
        cursor = intField(loaded, "lastAppliedReceivedItemSequence");
        check(applyReceipts(receipts, cursor, [&](const std::string&) { ++calls; return true; }, error) && calls == 3, "restart replay granted twice");

        // A dirty retry must inspect the destination before it can overwrite it.
        JsonValue otherSeed = next;
        otherSeed.objectValue["seedId"] = string("seed-b");
        const std::string otherSeedBytes = jsonText(otherSeed);
        check(atomicWrite(path, otherSeedBytes, error), "other-seed fixture write failed");
        check(!commitSave(path, nextBytes, error), "dirty retry overwrote a replaced seed snapshot");
        check(readBytes(path) == otherSeedBytes, "other seed's bytes were changed");
        otherSeed = next; otherSeed.objectValue["slotName"] = string("Other");
        check(atomicWrite(path, jsonText(otherSeed), error), "other-slot fixture write failed");
        check(!commitSave(path, nextBytes, error) && readBytes(path) == jsonText(otherSeed), "dirty retry overwrote another slot");
        check(commitSave(path, nextBytes, error, true), "explicit reset path refused valid replacement");

        JsonValue unbound = next;
        unbound.objectValue["seedId"] = string("");
        unbound.objectValue["slotName"] = string("");
        const Identity unboundOwner;
        check(atomicWrite(path, jsonText(unbound), error), "unbound destination fixture failed");
        hooks = WriteHooks(); hooks.replace = failedReplace;
        check(!commitSave(path, nextBytes, error, false, hooks, &unboundOwner)
            && readBytes(path) == jsonText(unbound), "failed first binding changed disk identity");
        check(commitSave(path, nextBytes, error, false, WriteHooks(), &unboundOwner), "first binding retry refused");
        check(!commitSave(path, nextBytes, error, false, WriteHooks(), &unboundOwner)
            && readBytes(path) == nextBytes, "stale unbound destination admitted a bound file");
        check(commitSave(path, nextBytes, error, false, WriteHooks(), &owner), "bound destination retry refused");

        const std::string goodState = jsonText(loaded);
        JsonValue invalid = next;
        invalid.objectValue["version"] = number(4);
        check(atomicWrite(path, jsonText(invalid), error), "legacy fixture write failed");
        check(!loadSave(path, owner, loaded, error), "legacy save silently migrated");
        check(readBytes(path) == jsonText(invalid) && jsonText(loaded) == goodState, "legacy file or live state changed");
        check(!commitSave(path, nextBytes, error) && readBytes(path) == jsonText(invalid), "dirty retry overwrote legacy save");
        check(atomicWrite(path, nextBytes.substr(0, nextBytes.size() / 2), error), "truncated fixture write failed");
        check(!loadSave(path, owner, loaded, error) && jsonText(loaded) == goodState, "truncated load mutated live state");
        check(!commitSave(path, nextBytes, error) && readBytes(path) == nextBytes.substr(0, nextBytes.size() / 2), "dirty retry overwrote invalid save");
        invalid = next; invalid.objectValue["completedLocations"] = string("wrong type");
        check(!stageSave(jsonText(invalid), owner, loaded, error) && jsonText(loaded) == goodState, "invalid schema mutated live state");
        invalid = next; invalid.objectValue["lastAppliedReceivedItemSequence"] = number(3.5);
        check(!stageSave(jsonText(invalid), owner, loaded, error), "fractional watermark accepted");
        check(!stageSave(nextBytes + "garbage", owner, loaded, error), "trailing garbage accepted");
        check(!stageSave("{}", owner, loaded, error), "empty save accepted");
        check(!JsonParser("{\"a\":1,\"a\":2}").parse(invalid, error), "duplicate JSON key accepted");
        check(!JsonParser("1e+").parse(invalid, error), "malformed number accepted");
        check(JsonParser("\"\\u0041\\u00e9\\ud83d\\ude00\"").parse(invalid, error), "unicode parse failed");
        check(invalid.stringValue == "A\xc3\xa9\xf0\x9f\x98\x80", "unicode identity decoded incorrectly");
        if (argc == 2)
        {
            JsonValue bridgeDoc;
            std::vector<Receipt> bridgeReceipts;
            check(parseInbound(readBytes(argv[1]), bridgeDoc, bridgeReceipts, error), "actual bridge producer inbound rejected");
            check(!bridgeReceipts.empty(), "actual bridge history contained no runtime grants");
            std::cout << "PASS: actual bridge producer inbound schema and " << bridgeReceipts.size() << " runtime receipts\n";
        }
        std::cout << "PASS: production smoke JSON decoding/atomic rejection, identity, staged load, sparse/replayed/failed receipts, same-seed restart, partial write, flush, replace, Windows sharing failure, dirty-retry destination identity, explicit reset, legacy refusal\n";
    }
    catch (const std::exception& e) { std::cerr << "FAIL: " << e.what() << '\n'; status = 1; }
    DeleteFileA(path.c_str());
    if (!RemoveDirectoryA(folder.c_str())) { std::cerr << "FAIL: temporary files remain in " << folder << '\n'; status = 1; }
    return status;
}

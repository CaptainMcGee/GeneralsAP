#include "GameLogic/TankOpeningObservation.h"
#include <filesystem>
#include <iostream>
#include <stdexcept>

namespace fs = std::filesystem;
static unsigned checks = 0;
static void require(bool value, const char* message) {
    ++checks;
    if (!value) throw std::runtime_error(message);
}
static std::string read(const fs::path& path) {
    std::ifstream file(path, std::ios::binary);
    return std::string(std::istreambuf_iterator<char>(file), {});
}
static void put(const fs::path& path, const std::string& value) {
    std::ofstream file(path, std::ios::binary);
    file << value;
    if (!file) throw std::runtime_error("fixture write failed");
}
static const std::string config = "{\"schemaVersion\":1,\"enabled\":true,\"runId\":\"0123456789abcdef0123456789abcdef\","
    "\"caseId\":\"opening-fixture\",\"seedId\":\"seed\",\"slotName\":\"slot\","
    "\"sessionNonce\":\"opening-fixture-not-live\",\"sourceHash\":\"source\",\"combatProfileHash\":\"profile\"}";
static void begin(TankOpeningObservation& recorder, const fs::path& root,
                  const std::string& seed = "seed", const std::string& slot = "slot",
                  const std::string& nonce = "opening-fixture-not-live", const std::string& source = "source",
                  const std::string& profile = "profile") {
    recorder.begin(root.string() + "\\", seed, slot, nonce, source, profile);
}
static ArchipelagoJson::JsonValue readStatus(const fs::path& root) {
    auto raw = read(root / "TankOpeningObservation.status.json");
    ArchipelagoJson::JsonValue doc; std::string error;
    require(ArchipelagoJson::JsonParser(raw).parse(doc, error), "status JSON must be complete");
    require(doc.get("closed") && doc.get("closed")->boolValue, "status must be closed");
    require(doc.get("runId") && doc.get("runId")->stringValue == "0123456789abcdef0123456789abcdef", "run binding");
    require(doc.get("caseId") && doc.get("caseId")->stringValue == "opening-fixture", "case binding");
    return doc;
}
static int run(const fs::path& root) {
    require(!fs::exists(root), "fresh fixture output required");
    fs::create_directory(root);
    unsigned index = 0;
    auto directory = [&]() { auto path = root / std::to_string(++index); fs::create_directory(path); return path; };
    auto prepared = [&]() { auto path = directory(); put(path / "TankOpeningObservation.json", config); return path; };
    {
        auto path = directory(); TankOpeningObservation recorder; begin(recorder, path);
        require(!recorder.active(), "no config must stay disabled"); recorder.write("{}"); recorder.finish();
        require(!fs::exists(path / "TankOpeningObservation.ndjson"), "disabled must not create output");
    }
    for (const auto& raw : {std::string("{"), config + "false", std::string(4097,'x'),
                           std::string("{\"schemaVersion\":1,\"schemaVersion\":1}")}) {
        auto path = directory(); put(path / "TankOpeningObservation.json", raw);
        TankOpeningObservation recorder; begin(recorder,path); require(!recorder.active(), "malformed config rejected");
    }
    for (const auto& pair : {std::make_pair(std::string("true"),std::string("false")),
                            std::make_pair(std::string("\"schemaVersion\":1"),std::string("\"schemaVersion\":2")),
                            std::make_pair(std::string("opening-fixture\""),std::string("wrong-case\"")),
                            std::make_pair(std::string("0123456789abcdef0123456789abcdef"),std::string("INVALID"))}) {
        auto path = directory(); auto raw = config; raw.replace(raw.find(pair.first),pair.first.size(),pair.second);
        put(path / "TankOpeningObservation.json",raw); TankOpeningObservation recorder; begin(recorder,path);
        require(!recorder.active(), "disabled/version/run/case mismatch rejected");
    }
    for (unsigned binding = 0; binding < 5; ++binding) {
        auto path = prepared(); TankOpeningObservation recorder;
        begin(recorder,path,binding == 0 ? "other" : "seed",binding == 1 ? "other" : "slot",
              binding == 2 ? "other" : "opening-fixture-not-live",binding == 3 ? "other" : "source",
              binding == 4 ? "other" : "profile");
        require(!recorder.active(), "each wrong context binding rejected");
    }
    {
        auto path = prepared();
        { TankOpeningObservation recorder; begin(recorder,path); require(recorder.active(), "valid config active");
          recorder.write("{\"sequence\":0}"); recorder.write("{\"sequence\":1}");
          require(recorder.sequence() == 2, "sequence increments only after complete write");
          require(read(path / "TankOpeningObservation.ndjson") == "{\"sequence\":0}\n{\"sequence\":1}\n",
              "flushed starting records readable while writer remains active");
          int other = -1;
          require(_sopen_s(&other,(path / "TankOpeningObservation.ndjson").string().c_str(),
              _O_WRONLY | _O_BINARY, _SH_DENYNO, 0) != 0 && other == -1,
              "active writer still denies another writer");
          require(!fs::exists(path / "TankOpeningObservation.status.json"), "running stream unsealed"); }
        auto doc = readStatus(path); require(!doc.get("failed")->boolValue && doc.get("records")->numberValue == 2, "normal destructor seals exact count");
        const auto previous = read(path / "TankOpeningObservation.ndjson");
        TankOpeningObservation second; begin(second,path); require(!second.active(), "completed run cannot reopen");
        second.finish(); require(read(path / "TankOpeningObservation.ndjson") == previous, "completed evidence preserved");
    }
    {
        auto path = prepared(); put(path / "TankOpeningObservation.ndjson","interrupted");
        TankOpeningObservation recorder; begin(recorder,path); require(!recorder.active(), "partial stream cannot reopen");
        recorder.finish(); require(read(path / "TankOpeningObservation.ndjson") == "interrupted", "partial evidence preserved");
        require(!fs::exists(path / "TankOpeningObservation.status.json"), "non-owner must not seal partial stream");
    }
    for (unsigned failure = 0; failure < 5; ++failure) {
        auto path = prepared(); TankOpeningObservation recorder; begin(recorder,path); recorder.write("{}");
        if (failure == 0) recorder.fail();
        if (failure == 1) recorder.write(std::string(16384,'x'));
        if (failure == 2) recorder.write("a\nb");
        if (failure == 3) recorder.write("");
        if (failure == 4) begin(recorder,path,"different-seed");
        require(!recorder.active(), "fault must disable writes"); recorder.write("{}"); recorder.finish();
        auto doc = readStatus(path); require(doc.get("failed")->boolValue && doc.get("records")->numberValue == 1, "failure is durable and count unchanged");
    }
    {
        auto path = prepared(); TankOpeningObservation recorder; begin(recorder,path);
        for (unsigned i=0; i<256; ++i) recorder.write("{}");
        require(recorder.active() && recorder.sequence() == 256, "exact row budget allowed");
        recorder.write("{}"); require(!recorder.active(), "row overflow fails closed"); recorder.finish();
        auto doc = readStatus(path); require(doc.get("failed")->boolValue && doc.get("records")->numberValue == 256, "overflow preserved");
    }
    {
        auto path = prepared(); TankOpeningObservation recorder; begin(recorder,path); recorder.write("{}");
        put(path / "TankOpeningObservation.status.pending","earlier partial finalization"); recorder.finish();
        require(!fs::exists(path / "TankOpeningObservation.status.json"), "blocked finalization cannot appear closed");
        require(read(path / "TankOpeningObservation.status.pending") == "earlier partial finalization", "pending evidence preserved");
    }
    std::cout << checks << " passive recorder checks passed; no game linked or launched.\n";
    return 0;
}
int main(int argc, char** argv) {
    try { if (argc != 2) throw std::runtime_error("fresh output path required"); return run(argv[1]); }
    catch (const std::exception& error) { std::cerr << error.what() << '\n'; return 1; }
}

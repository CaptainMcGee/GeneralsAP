#pragma once
#include "GameLogic/ArchipelagoJson.h"
#include <cstdio>
#include <fstream>
#include <sstream>
#include <fcntl.h>
#include <io.h>
#include <share.h>
#include <sys/stat.h>

// Private diagnostic output only. Failure never changes game state or AP progress.
class TankOpeningObservation {
    std::FILE* file = nullptr;
    bool attempted = false, failed = false, started = false;
    unsigned count = 0;
    std::string id, caseName, directory, seedBinding, slotBinding, nonceBinding, sourceBinding, profileBinding;
    static std::FILE* exclusive(const std::string& path) {
        int fd = -1;
        // Permit passive readers after each flushed row, never another writer.
        if (_sopen_s(&fd, path.c_str(), _O_CREAT | _O_EXCL | _O_WRONLY | _O_BINARY,
                     _SH_DENYWR, _S_IREAD | _S_IWRITE) != 0) return nullptr;
        std::FILE* result = _fdopen(fd, "wb");
        if (!result) _close(fd);
        return result;
    }
public:
    TankOpeningObservation() = default;
    TankOpeningObservation(const TankOpeningObservation&) = delete;
    TankOpeningObservation& operator=(const TankOpeningObservation&) = delete;
    ~TankOpeningObservation() { finish(); }
    bool active() const { return file && !failed; }
    unsigned sequence() const { return count; }
    const std::string& runId() const { return id; }
    const std::string& caseId() const { return caseName; }
    void fail() noexcept { failed = true; }
    void begin(const std::string& path, const std::string& seed, const std::string& slot,
               const std::string& nonce, const std::string& source, const std::string& profile) {
        if (attempted) {
            if (started && (path != directory || seed != seedBinding || slot != slotBinding
                || nonce != nonceBinding || source != sourceBinding || profile != profileBinding)) fail();
            return;
        }
        attempted = true;
        std::ifstream input(path + "TankOpeningObservation.json", std::ios::binary);
        std::string raw(4097, '\0'); input.read(&raw[0], raw.size()); raw.resize(input.gcount());
        if (raw.empty() || raw.size() > 4096) return;
        ArchipelagoJson::JsonValue doc; std::string error;
        if (!ArchipelagoJson::JsonParser(raw).parse(doc, error)
            || doc.type != ArchipelagoJson::JsonValue::JSON_OBJECT || doc.objectValue.size() != 9) return;
        auto number = doc.get("schemaVersion"), enabled = doc.get("enabled"), run = doc.get("runId");
        if (!number || number->type != ArchipelagoJson::JsonValue::JSON_NUMBER || number->numberValue != 1
            || !enabled || enabled->type != ArchipelagoJson::JsonValue::JSON_BOOL || !enabled->boolValue
            || !run || run->type != ArchipelagoJson::JsonValue::JSON_STRING || run->stringValue.size() != 32) return;
        for (char c : run->stringValue) if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return;
        auto caseValue = doc.get("caseId");
        if (!caseValue || caseValue->type != ArchipelagoJson::JsonValue::JSON_STRING
            || caseValue->stringValue.empty() || caseValue->stringValue.size() > 128
            || nonce != caseValue->stringValue + "-not-live") return;
        for (char c : caseValue->stringValue)
            if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '-' || c == '_')) return;
        const char* keys[] = {"seedId", "slotName", "sessionNonce", "sourceHash", "combatProfileHash"};
        const std::string values[] = {seed, slot, nonce, source, profile};
        for (unsigned i=0; i<5; ++i) {
            auto value = doc.get(keys[i]);
            if (!value || value->type != ArchipelagoJson::JsonValue::JSON_STRING || value->stringValue != values[i]) return;
        }
        if (std::ifstream(path + "TankOpeningObservation.status.json").good()) return;
        directory = path; id = run->stringValue; caseName = caseValue->stringValue;
        seedBinding = seed; slotBinding = slot; nonceBinding = nonce; sourceBinding = source; profileBinding = profile;
        file = exclusive(path + "TankOpeningObservation.ndjson"); started = file != nullptr;
    }
    void write(const std::string& row) noexcept {
        if (!active()) return;
        if (count >= 256 || row.empty() || row.size() > 16383 || row.find('\n') != std::string::npos
            || row.find('\r') != std::string::npos
            || std::fwrite(row.data(), 1, row.size(), file) != row.size()
            || std::fputc('\n', file) == EOF || std::fflush(file) != 0) { failed = true; return; }
        ++count;
    }
    void finish() noexcept {
        if (!started) return;
        started = false;
        if (file && std::fclose(file) != 0) failed = true;
        file = nullptr;
        try {
            std::ostringstream out;
            out << "{\"schemaVersion\":1,\"runId\":\"" << id << "\",\"caseId\":\"" << caseName << "\",\"records\":" << count
                << ",\"failed\":" << (failed ? "true" : "false") << ",\"closed\":true}\n";
            const std::string pending = directory + "TankOpeningObservation.status.pending";
            const std::string complete = directory + "TankOpeningObservation.status.json";
            const std::string value = out.str();
            std::FILE* status = exclusive(pending);
            if (!status) return;
            bool ok = std::fwrite(value.data(), 1, value.size(), status) == value.size();
            if (std::fflush(status) != 0 || _commit(_fileno(status)) != 0) ok = false;
            if (std::fclose(status) != 0) ok = false;
            // On Windows rename refuses an existing destination; never replace earlier evidence.
            if (ok) std::rename(pending.c_str(), complete.c_str());
        } catch (...) {} // Missing/partial final status cannot qualify a recording.
    }
};

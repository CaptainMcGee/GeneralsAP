#pragma once

#include "GameLogic/ArchipelagoJson.h"
#include <set>
#include <string>

// Read-only connection telemetry. Never used to grant access, items or checks.
namespace APBridgeStatus
{
    const size_t MAX_BYTES = 1024 * 1024;
    const double MAX_AGE_SECONDS = 30;

    struct Identity
    {
        std::string seed, slot, nonce, sourceHash, combatHash;
        std::string bridgeInstance;
        std::set<int> selectedLocations;
    };

    struct Snapshot
    {
        std::string state, message;
        std::set<int> acknowledged;
        Snapshot() : state("disconnected"), message("Bridge not running") {}
    };

    inline bool text(const ArchipelagoJson::JsonValue& root, const char* key, std::string& value)
    {
        const ArchipelagoJson::JsonValue* field = root.get(key);
        if (!field || field->type != ArchipelagoJson::JsonValue::JSON_STRING) return false;
        value = field->stringValue;
        return true;
    }

    inline bool flag(const ArchipelagoJson::JsonValue& root, const char* key, bool& value)
    {
        const ArchipelagoJson::JsonValue* field = root.get(key);
        if (!field || field->type != ArchipelagoJson::JsonValue::JSON_BOOL) return false;
        value = field->boolValue;
        return true;
    }

    inline Snapshot unavailable()
    {
        Snapshot result;
        result.state = "error";
        result.message = "Bridge status unavailable";
        return result;
    }

    inline Snapshot requireOwnedState(const Snapshot& status, bool live, bool starting, bool stopping)
    {
        if (live) return status;
        Snapshot result;
        result.state = starting ? "connecting" : "disconnected";
        result.message = starting ? "Connecting" : (stopping ? "Disconnecting" : "Bridge not running");
        return result; // No file-derived acknowledgments after owned child exit.
    }

    inline Snapshot parse(const std::string& bytes, const Identity& expected, double now)
    {
        Snapshot result;
        if (bytes.empty()) return result;
        if (bytes.size() > MAX_BYTES) return unavailable();
        ArchipelagoJson::JsonValue root;
        std::string error, kind, state, seed, slot, nonce, source, combat, code;
        if (!ArchipelagoJson::JsonParser(bytes).parse(root, error)
            || root.type != ArchipelagoJson::JsonValue::JSON_OBJECT)
            return unavailable();
        const ArchipelagoJson::JsonValue* version = root.get("schemaVersion");
        const ArchipelagoJson::JsonValue* updated = root.get("updatedAtUnixSeconds");
        const ArchipelagoJson::JsonValue* ids = root.get("acknowledgedLocations");
        bool transport = false, authenticated = false, synced = false;
        if (!version || version->type != ArchipelagoJson::JsonValue::JSON_NUMBER)
            return unavailable();
        bool supervised = !expected.bridgeInstance.empty();
        std::string instance;
        if (supervised)
        {
            if (version->numberValue != 2 || root.objectValue.size() != 15
                || !text(root, "bridgeInstanceId", instance) || instance != expected.bridgeInstance)
                return unavailable();
        }
        else if (version->numberValue != 1 || root.objectValue.size() != 14) return unavailable();
        if (
            !updated || updated->type != ArchipelagoJson::JsonValue::JSON_NUMBER
            || !std::isfinite(updated->numberValue) || updated->numberValue != std::floor(updated->numberValue)
            || !ids || ids->type != ArchipelagoJson::JsonValue::JSON_ARRAY
            || !text(root, "kind", kind) || kind != "generalsap_bridge_status"
            || !text(root, "state", state) || !text(root, "seedId", seed) || !text(root, "slotName", slot)
            || !text(root, "sessionNonce", nonce) || !text(root, "sourceHash", source)
            || !text(root, "combatProfileHash", combat) || !text(root, "errorCode", code)
            || !flag(root, "transportOpen", transport) || !flag(root, "authenticated", authenticated)
            || !flag(root, "itemHistorySynced", synced)
            || (code != "" && code != "connection_failed"))
            return unavailable();
        if (state != "connecting" && state != "syncing" && state != "connected"
            && state != "reconnecting" && state != "disconnected" && state != "error")
            return unavailable();
        if (!std::isfinite(now) || updated->numberValue <= 0 || now < updated->numberValue
            || now - updated->numberValue > MAX_AGE_SECONDS)
        {
            result.message = "Bridge not responding";
            return result;
        }
        // Startup/error telemetry may be unbound; it must never show online or
        // carry progress. Authenticated telemetry must match the current session.
        const bool unbound = seed.empty() && slot.empty() && nonce.empty() && source.empty() && combat.empty();
        if (unbound)
        {
            if (authenticated || synced || !ids->arrayValue.empty()
                || (state != "connecting" && state != "reconnecting" && state != "disconnected" && state != "error"))
                return unavailable();
        }
        else if (expected.seed.empty() || seed != expected.seed || slot != expected.slot || nonce != expected.nonce
            || source != expected.sourceHash || combat != expected.combatHash)
        {
            result.message = "Different AP session";
            return result;
        }
        if (state == "connected" && (!transport || !authenticated || !synced || unbound))
            return unavailable();
        if (!authenticated && !ids->arrayValue.empty()) return unavailable();
        for (size_t i = 0; i < ids->arrayValue.size(); ++i)
        {
            const ArchipelagoJson::JsonValue& id = ids->arrayValue[i];
            if (id.type != ArchipelagoJson::JsonValue::JSON_NUMBER || id.numberValue <= 0
                || id.numberValue > 2147483647.0 || id.numberValue != std::floor(id.numberValue)
                || !expected.selectedLocations.count(static_cast<int>(id.numberValue))
                || !result.acknowledged.insert(static_cast<int>(id.numberValue)).second)
                return unavailable();
        }
        result.state = state;
        result.message = state == "connected" ? "Connected" : state == "connecting" ? "Connecting"
            : state == "syncing" ? "Syncing items" : state == "reconnecting" ? "Reconnecting"
            : state == "error" ? "Connection failed" : "Disconnected";
        return result;
    }
}

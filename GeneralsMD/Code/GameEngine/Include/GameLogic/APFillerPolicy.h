#pragma once
#include "GameLogic/APMoneyPolicy.h"
#include <climits>
#include <set>
#include <string>

namespace APFillerPolicy {
using ArchipelagoJson::JsonValue;

static const char* const Keys[] = { "cash_crate", "xp_crate" };
static const int ItemIds[] = { 270100412, 270100413 };

struct Policy {
    std::string id;
    int cashCrateAmount = 0;
    int xpCrateAmount = 0;
    bool enabled() const { return !id.empty(); }
};

inline bool readCrateObj(const JsonValue* v, int expectedItemId, const char* expectedName, int expectedAmount) {
    if (!v || v->type != JsonValue::JSON_OBJECT || v->objectValue.size() != 3
        || !APMoneyPolicy::number(v->get("apItemId"), expectedItemId, expectedItemId)
        || !v->get("itemName") || v->get("itemName")->type != JsonValue::JSON_STRING
        || v->get("itemName")->stringValue != expectedName
        || !APMoneyPolicy::number(v->get("amount"), expectedAmount, expectedAmount))
        return false;
    return true;
}

inline bool read(const JsonValue& doc, Policy& out, std::string& error) {
    Policy p;
    const auto* v = doc.get("fillerPolicy");
    if (!v) { out = p; return true; }
    const auto* lm = v->get("logicModel");
    const auto* idVal = v->get("id");
    if (v->type != JsonValue::JSON_OBJECT || v->objectValue.size() != 7
        || !APMoneyPolicy::number(v->get("schemaVersion"), 1, 1)
        || !lm || lm->type != JsonValue::JSON_STRING || lm->stringValue != "persistent_repeatable_filler"
        || !idVal || idVal->type != JsonValue::JSON_STRING
        || !APMoneyPolicy::number(v->get("cashCrateAmount"), 1, 10000)
        || !APMoneyPolicy::number(v->get("xpCrateAmount"), 1, 10000)) {
        error = "Invalid filler policy";
        return false;
    }
    p.cashCrateAmount = (int)v->get("cashCrateAmount")->numberValue;
    p.xpCrateAmount = (int)v->get("xpCrateAmount")->numberValue;
    if (!readCrateObj(v->get("cashCrate"), 270100412, "Supply Drop Cash Crate", p.cashCrateAmount)
        || !readCrateObj(v->get("xpCrate"), 270100413, "General Experience Crate", p.xpCrateAmount)) {
        error = "Invalid filler crate specification";
        return false;
    }
    p.id = "filler-policy-v1:cash:" + std::to_string(p.cashCrateAmount) + ":xp:" + std::to_string(p.xpCrateAmount);
    if (p.id != idVal->stringValue) {
        error = "Filler policy identity mismatch";
        return false;
    }
    out = p;
    return true;
}

inline void write(std::ostream& out, const Policy& p) {
    if (!p.enabled()) return;
    out << "\"fillerPolicy\":{\"schemaVersion\":1,\"id\":\"" << p.id
        << "\",\"logicModel\":\"persistent_repeatable_filler\""
        << ",\"cashCrate\":{\"apItemId\":270100412,\"itemName\":\"Supply Drop Cash Crate\",\"amount\":" << p.cashCrateAmount << "}"
        << ",\"xpCrate\":{\"apItemId\":270100413,\"itemName\":\"General Experience Crate\",\"amount\":" << p.xpCrateAmount << "}"
        << ",\"cashCrateAmount\":" << p.cashCrateAmount
        << ",\"xpCrateAmount\":" << p.xpCrateAmount << "},";
}

inline bool receipt(const JsonValue& item, const Policy& p) {
    const auto* k = item.get("groupId");
    if (!p.enabled() || !k || k->type != JsonValue::JSON_STRING) return false;
    if (k->stringValue == "cash_crate") return APMoneyPolicy::number(item.get("apItemId"), 270100412, 270100412);
    if (k->stringValue == "xp_crate") return APMoneyPolicy::number(item.get("apItemId"), 270100413, 270100413);
    return false;
}

inline bool saved(const JsonValue& doc, const Policy& p, std::set<int>& cashSeqs, std::set<int>& xpSeqs, std::string& error) {
    std::set<int> a, b, all;
    const auto* v = doc.get("receivedFillerRewards");
    if (!p.enabled()) {
        if (v) { error = "Filler receipts without policy"; return false; }
        cashSeqs.swap(a);
        xpSeqs.swap(b);
        return true;
    }
    if (!v || v->type != JsonValue::JSON_OBJECT || v->objectValue.size() != 2) {
        error = "Missing filler reward receipt history";
        return false;
    }
    auto parse = [&](const char* key, std::set<int>& ids) {
        const auto* entries = v->get(key);
        if (!entries || entries->type != JsonValue::JSON_ARRAY || entries->arrayValue.size() > 100000) return false;
        for (const auto& n : entries->arrayValue) {
            if (!APMoneyPolicy::number(&n, 0, INT_MAX) || !all.insert((int)n.numberValue).second) return false;
            ids.insert((int)n.numberValue);
        }
        return true;
    };
    if (!parse("cash_crate", a) || !parse("xp_crate", b)) {
        error = "Invalid or duplicate filler reward receipts";
        return false;
    }
    cashSeqs.swap(a);
    xpSeqs.swap(b);
    return true;
}
}

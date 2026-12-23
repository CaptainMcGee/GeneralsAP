#pragma once
#include "GameLogic/APMoneyPolicy.h"
#include <climits>
#include <set>
#include <string>

namespace APExpandedRewards {
using ArchipelagoJson::JsonValue;

static const char* const Keys[] = {
    "extra_starting_builder",
    "secondary_income_boost",
    "cooldown_reduction"
};
static const int ItemIds[] = { 270100409, 270100410, 270100411 };

struct Family {
    bool enabled = false;
    int step = 0;
    int cap = 0;
    int apItemId = 0;
};

struct Policy {
    Family families[3];
    std::string id;
    bool enabled() const { return !id.empty(); }
};

inline int index(const std::string& key) {
    for (int i = 0; i < 3; ++i)
        if (key == Keys[i]) return i;
    return -1;
}

inline bool readFamily(const JsonValue* v, Family& f, int expectedItemId, int expectedStep, int capLow, int capHigh) {
    if (!v || v->type != JsonValue::JSON_OBJECT || v->objectValue.size() != 4
        || !APMoneyPolicy::number(v->get("apItemId"), expectedItemId, expectedItemId)
        || !v->get("enabled") || v->get("enabled")->type != JsonValue::JSON_BOOL
        || !APMoneyPolicy::number(v->get("step"), expectedStep, expectedStep)
        || !APMoneyPolicy::number(v->get("cap"), capLow, capHigh))
        return false;
    f.apItemId = expectedItemId;
    f.enabled = v->get("enabled")->boolValue;
    f.step = (int)v->get("step")->numberValue;
    f.cap = (int)v->get("cap")->numberValue;
    if (f.cap % f.step != 0) return false;
    if (f.enabled && f.cap < f.step) return false;
    return true;
}

inline std::string familyId(const char* key, const Family& f) {
    return std::string(key) + ":" + (f.enabled ? "1" : "0") + ":" + std::to_string(f.step) + ":" + std::to_string(f.cap);
}

inline bool read(const JsonValue& doc, Policy& out, std::string& error) {
    Policy p;
    const auto* v = doc.get("expandedRewardsPolicy");
    if (!v) { out = p; return true; }
    const auto* lm = v->get("logicModel");
    const auto* idVal = v->get("id");
    if (v->type != JsonValue::JSON_OBJECT || v->objectValue.size() != 6
        || !APMoneyPolicy::number(v->get("schemaVersion"), 1, 1)
        || !lm || lm->type != JsonValue::JSON_STRING || lm->stringValue != "useful_only_non_required"
        || !idVal || idVal->type != JsonValue::JSON_STRING) {
        error = "Invalid expanded rewards policy";
        return false;
    }
    const int capHighs[3] = { 2, 30, 20 };
    const int steps[3] = { 1, 10, 5 };
    p.id = "expanded-rewards-v1";
    for (int i = 0; i < 3; ++i) {
        if (!readFamily(v->get(Keys[i]), p.families[i], ItemIds[i], steps[i], 0, capHighs[i])) {
            error = "Invalid expanded reward family";
            return false;
        }
        p.id += ":" + familyId(Keys[i], p.families[i]);
    }
    if (p.id != idVal->stringValue) {
        error = "Expanded rewards policy identity mismatch";
        return false;
    }
    out = p;
    return true;
}

inline void writeFamily(std::ostream& out, const char* key, const Family& f) {
    out << '"' << key << "\":{\"apItemId\":" << f.apItemId
        << ",\"enabled\":" << (f.enabled ? "true" : "false")
        << ",\"step\":" << f.step << ",\"cap\":" << f.cap << '}';
}

inline void write(std::ostream& out, const Policy& p) {
    if (!p.enabled()) return;
    out << "\"expandedRewardsPolicy\":{\"schemaVersion\":1,\"id\":\"" << p.id
        << "\",\"logicModel\":\"useful_only_non_required\",";
    for (int i = 0; i < 3; ++i) {
        writeFamily(out, Keys[i], p.families[i]);
        if (i < 2) out << ',';
    }
    out << "},";
}

inline bool receipt(const JsonValue& item, const Policy& p) {
    const auto* k = item.get("groupId");
    const int i = k && k->type == JsonValue::JSON_STRING ? index(k->stringValue) : -1;
    return p.enabled() && i >= 0 && p.families[i].enabled
        && APMoneyPolicy::number(item.get("apItemId"), ItemIds[i], ItemIds[i]);
}

inline bool saved(const JsonValue& doc, const Policy& p, std::set<int>(&out)[3], std::string& error) {
    std::set<int> staged[3], all;
    const auto* v = doc.get("receivedExpandedRewards");
    if (!p.enabled()) {
        if (v) { error = "Expanded reward receipts without policy"; return false; }
        for (int i = 0; i < 3; ++i) out[i].clear();
        return true;
    }
    if (!v || v->type != JsonValue::JSON_OBJECT || v->objectValue.size() != 3) {
        error = "Missing expanded reward receipt history";
        return false;
    }
    for (int i = 0; i < 3; ++i) {
        const auto* a = v->get(Keys[i]);
        if (!a || a->type != JsonValue::JSON_ARRAY || a->arrayValue.size() > 100000
            || (!p.families[i].enabled && !a->arrayValue.empty())) {
            error = "Invalid expanded reward history";
            return false;
        }
        for (const auto& n : a->arrayValue) {
            if (!APMoneyPolicy::number(&n, 0, INT_MAX) || !all.insert((int)n.numberValue).second) {
                error = "Duplicate or invalid expanded reward receipt ID";
                return false;
            }
            staged[i].insert((int)n.numberValue);
        }
    }
    for (int i = 0; i < 3; ++i) out[i].swap(staged[i]);
    return true;
}

inline int value(const Family& f, size_t copies) {
    if (!f.enabled || f.step <= 0 || f.cap <= 0) return 0;
    const size_t maxCopies = (size_t)(f.cap / f.step);
    return copies >= maxCopies ? f.cap : (int)(copies * (size_t)f.step);
}
}

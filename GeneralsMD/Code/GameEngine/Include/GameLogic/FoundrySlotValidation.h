#pragma once
#include "GameLogic/APMissionEntry.h"
#include "GameLogic/APSupplyEconomy.h"
#include "GameLogic/APMoneyPolicy.h"
#include "GameLogic/APIndividualUnits.h"
#include "GameLogic/APWorkRewards.h"
#include "GameLogic/APUnitSupport.h"
#include "GameLogic/APSequentialTraps.h"
#include "GameLogic/APReinforcements.h"
#include "GameLogic/APExpandedRewards.h"
#include "GameLogic/APFillerPolicy.h"

#include "GameLogic/ArchipelagoJson.h"
#include "GameLogic/FoundryCombatProfile.h"
#include "GameLogic/APCampLoadout.h"
#include "GameLogic/APPromotionPolicy.h"
#include "GameLogic/APFreeUpgradePolicy.h"
#include <cmath>
#include <set>

// Shared by the production reader and the standalone offline reader tests.
namespace FoundrySlotValidation
{
    using ArchipelagoJson::JsonValue;
    inline const JsonValue& field(const JsonValue& v, const char* key)
    {
        static const JsonValue missing;
        const JsonValue* value = v.get(key);
        return value ? *value : missing;
    }
    inline bool text(const JsonValue& v) { return v.type == JsonValue::JSON_STRING && !v.stringValue.empty(); }
    inline bool integer(const JsonValue& v, double low, double high)
    {
        return v.type == JsonValue::JSON_NUMBER && std::isfinite(v.numberValue)
            && v.numberValue >= low && v.numberValue <= high && std::floor(v.numberValue) == v.numberValue;
    }
    inline bool positive(const JsonValue& v)
    {
        return v.type == JsonValue::JSON_NUMBER && std::isfinite(v.numberValue) && v.numberValue > 0;
    }
    inline bool hash(const JsonValue& v)
    {
        if (!text(v) || v.stringValue.size() != 64) return false;
        return v.stringValue.find_first_not_of("0123456789abcdef") == std::string::npos;
    }
    inline bool equal(const JsonValue& a, const JsonValue& b)
    {
        if (a.type != b.type) return false;
        switch (a.type)
        {
        case JsonValue::JSON_STRING: return a.stringValue == b.stringValue;
        case JsonValue::JSON_NUMBER: return a.numberValue == b.numberValue;
        case JsonValue::JSON_BOOL: return a.boolValue == b.boolValue;
        case JsonValue::JSON_ARRAY:
            if (a.arrayValue.size() != b.arrayValue.size()) return false;
            for (size_t i = 0; i < a.arrayValue.size(); ++i) if (!equal(a.arrayValue[i], b.arrayValue[i])) return false;
            return true;
        case JsonValue::JSON_OBJECT:
            if (a.objectValue.size() != b.objectValue.size()) return false;
            for (const auto& pair : a.objectValue)
            {
                const JsonValue* v = b.get(pair.first.c_str());
                if (!v || !equal(pair.second, *v)) return false;
            }
            return true;
        default: return true;
        }
    }
    inline bool strings(const JsonValue& v, size_t minimum = 0, size_t maximum = 64)
    {
        if (v.type != JsonValue::JSON_ARRAY || v.arrayValue.size() < minimum || v.arrayValue.size() > maximum) return false;
        std::set<std::string> seen;
        for (const auto& value : v.arrayValue) if (!text(value) || !seen.insert(value.stringValue).second) return false;
        return true;
    }
    inline bool validate(const JsonValue& root, std::string& error)
    {
        auto fail = [&](const std::string& message) { error = "Foundry v3: " + message; return false; };
        std::string promotionMode;
        if (!APPromotionPolicy::readMode(root, promotionMode, error)) return false;
        std::string upgradeMode;
        if (!APFreeUpgradePolicy::readMode(root, upgradeMode, error)) return false;
        const bool scoped=APRosterPolicy::modern(upgradeMode);
        if(root.get("rosterScopePolicy")&&!scoped)return fail("roster policy without current research contract");
        std::string expectedModel = promotionMode == "shuffled_optional"
            ? (upgradeMode == "free-v3" ? "generalszh-foundry-optional-promotions-v1" : "unsupported")
            : APFreeUpgradePolicy::model(upgradeMode, promotionMode == "shuffled");
        APMoneyPolicy::Policy money;
        if(!APMoneyPolicy::read(root,money,error)) return false;
        if(money.enabled()) {
            if(upgradeMode!="free-v3"&&!scoped) return fail("money delivery requires current upgrade catalog");
            expectedModel="generalszh-foundry-money-v1";
        }
        APIndividualUnits::Policy unitPolicy;
        if(!APIndividualUnits::read(root,unitPolicy,error)) return false;
        if(unitPolicy.categories()&&!scoped)return fail("categories require explicit roster contract");
        if(unitPolicy.enabled()){
            if(upgradeMode!="free-v3"&&!scoped) return fail("individual units require current upgrade catalog");
            expectedModel="generalszh-foundry-individual-units-v1";
        }
        APWorkRewards::Policy work;
        if(!APWorkRewards::read(root,work,error))return false;
        if(work.enabled()){
            if(upgradeMode!="free-v3"&&!scoped)return fail("work rewards require current upgrade catalog");
            expectedModel="generalszh-foundry-work-rewards-v1";
        }
        APUnitSupport::Policy support;
        if(!APUnitSupport::read(root,support,error))return false;
        if(support.enabled()){
            if(upgradeMode!="free-v3"&&!scoped)return fail("unit support requires current upgrade catalog");
            expectedModel="generalszh-foundry-unit-support-v1";
        }
        APSequentialTraps::Policy traps;
        if(!APSequentialTraps::read(root,traps,error))return false;
        if(traps.enabled()){
            if(upgradeMode!="free-v3"&&!scoped)return fail("traps require current upgrade catalog");
            expectedModel="generalszh-foundry-sequential-traps-v1";
        }
        if(unitPolicy.shared() || money.initialCash!=-1){
            if(upgradeMode!="free-v3"&&!scoped)return fail("shared units/custom cash require current upgrade catalog");
            expectedModel="generalszh-foundry-shared-cash-v1";
        }
        if(scoped)expectedModel="generalszh-foundry-roster-scope-v1";
        APReinforcements::Policy reinforcements;
        if(!APReinforcements::read(root,reinforcements,error))return false;
        if(reinforcements.enabled()){
            if(upgradeMode!="free-v3"&&!scoped)return fail("reinforcements require current delivery");
            expectedModel="generalszh-foundry-starting-reinforcements-v1";
        }
        APMissionEntry::Policy entryPolicy;
        if(!APMissionEntry::read(root,entryPolicy,error))return false;
        if(entryPolicy.enabled())expectedModel="generalszh-foundry-mission-entry-v1";
        APSupplyEconomy::Policy supplyEconomy;
        if(!APSupplyEconomy::read(root,supplyEconomy,error)) return false;
        if(supplyEconomy.enabled()){
            if(!work.enabled() || !support.enabled())return fail("supply economy requires permanent reward delivery");
            expectedModel=supplyEconomy.schemaVersion==2?"generalszh-foundry-supply-economy-v2":"generalszh-foundry-supply-economy-v1";
        }
        APExpandedRewards::Policy expandedRewards;
        if(!APExpandedRewards::read(root,expandedRewards,error)) return false;
        APFillerPolicy::Policy fillerPolicy;
        if(!APFillerPolicy::read(root,fillerPolicy,error)) return false;

        int medalsRequiredForBoss = 7;
        if(const JsonValue* mrb = root.get("medalsRequiredForBoss")) {
            if(!integer(*mrb, 4, 7)) return fail("invalid medalsRequiredForBoss");
            medalsRequiredForBoss = (int)mrb->numberValue;
        }
        std::string campCheckGranularity = "per_unit";
        if(const JsonValue* ccg = root.get("campCheckGranularity")) {
            if(!text(*ccg) || (ccg->stringValue != "per_unit" && ccg->stringValue != "per_camp"))
                return fail("invalid campCheckGranularity");
            campCheckGranularity = ccg->stringValue;
        }
        bool pairSpecificCamps = false;
        if(const JsonValue* psc = root.get("pairSpecificCamps")) {
            if(psc->type != JsonValue::JSON_BOOL) return fail("invalid pairSpecificCamps");
            pairSpecificCamps = psc->boolValue;
        }
        bool techBuildingChecksEnabled = false;
        if(const JsonValue* tbce = root.get("techBuildingChecksEnabled")) {
            if(tbce->type != JsonValue::JSON_BOOL) return fail("invalid techBuildingChecksEnabled");
            techBuildingChecksEnabled = tbce->boolValue;
        }
        bool perGeneralVictoriesEnabled = false;
        if(const JsonValue* pgve = root.get("perGeneralVictoriesEnabled")) {
            if(pgve->type != JsonValue::JSON_BOOL) return fail("invalid perGeneralVictoriesEnabled");
            perGeneralVictoriesEnabled = pgve->boolValue;
        }
        if(const JsonValue* warns = root.get("warnings")) {
            if(warns->type != JsonValue::JSON_ARRAY) return fail("invalid warnings array");
            for(const auto& w : warns->arrayValue)
                if(!text(w)) return fail("invalid warning entry");
        }
        const bool hasV2Expanded = expandedRewards.enabled() || fillerPolicy.enabled()
            || pairSpecificCamps || techBuildingChecksEnabled || perGeneralVictoriesEnabled
            || campCheckGranularity == "per_camp" || medalsRequiredForBoss != 7;
        if(hasV2Expanded)
            expectedModel = "generalszh-foundry-v2-expanded-v1";
        if (!integer(field(root, "version"), 3, 3) || field(root, "logicModel").stringValue != expectedModel)
            return fail("version/model mismatch");
        if (!hash(field(root, "sourceHash")) || field(root, "combatProfileHash").stringValue != FoundryCombatProfile::Hash)
            return fail("source or combat profile identity mismatch");
        JsonValue profile;
        if (!ArchipelagoJson::JsonParser(FoundryCombatProfile::Json).parse(profile, error)
            || !equal(profile, field(root, "combatProfile"))) return fail("combat profile contents differ from compiled settings");
        for (const char* name : {"seedId", "slotName", "sessionNonce"})
            if (!text(field(root, name))) return fail(std::string("missing ") + name);
        const JsonValue& starters = field(root, "starterGenerals");
        if(entryPolicy.enabled()){
            std::set<int> eligible;
            if(starters.type!=JsonValue::JSON_ARRAY)return fail("entry roster missing");
            for(const auto& g:starters.arrayValue)if(!integer(g,0,8)||!eligible.insert((int)g.numberValue).second)return fail("invalid entry roster");
            if(eligible!=entryPolicy.enabledGenerals)return fail("entry roster differs from eligible generals");
        }
        if(scoped){if(!APRosterPolicy::validate(root,error))return false;}
        else if (!entryPolicy.enabled() && (starters.type != JsonValue::JSON_ARRAY || starters.arrayValue.size() != 3)) return fail("three resolved starting generals required");
        std::set<int> factions;
        std::set<int> starterSet;
        for (const auto& general : starters.arrayValue) {
            if (!integer(general, 0, 8) || (!entryPolicy.enabled()&&!scoped&&!factions.insert((int)general.numberValue / 3).second)) return fail("starting general faction mismatch");
            starterSet.insert((int)general.numberValue);
        }
        if(!APReinforcements::selection(reinforcements,[&](int g){return starterSet.count(g)!=0;}))return fail("wrong-general reinforcement policy");
        const char* maps[] = {"air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin", "boss"};
        const JsonValue& allMaps = field(root, "maps");
        if (allMaps.type != JsonValue::JSON_OBJECT || allMaps.objectValue.size() != 8) return fail("exactly eight maps required");
        std::set<std::string> runtimeKeys;
        std::set<int> locationIds;
        const std::set<std::string> tags = {"anti_air", "anti_rifle_infantry", "anti_rocket_infantry", "anti_tank", "anti_light_vehicle", "anti_elite"};
        for (int slot = 0; slot < 8; ++slot)
        {
            const JsonValue& map = field(allMaps, maps[slot]);
            if (!integer(field(map, "mapSlot"), slot, slot)) return fail("map slot mismatch");
            const JsonValue& victory = field(map, "missionVictory");
            if (field(victory, "runtimeKey").stringValue != std::string("mission.") + maps[slot] + ".victory"
                || !integer(field(victory, "apLocationId"), 270000000 + slot, 270000000 + slot)) return fail("mission identity mismatch");
            runtimeKeys.insert(field(victory, "runtimeKey").stringValue);
            locationIds.insert(270000000 + slot);

            const JsonValue& supplyThresholds = field(map, "supplyPileThresholds");
            if (supplyThresholds.type != JsonValue::JSON_ARRAY || !supplyThresholds.arrayValue.empty())
                return fail("future location families are not enabled");

            const JsonValue& capturedBuildings = field(map, "capturedBuildings");
            if (capturedBuildings.type != JsonValue::JSON_ARRAY)
                return fail("capturedBuildings must be an array");
            if (!techBuildingChecksEnabled) {
                if (!capturedBuildings.arrayValue.empty())
                    return fail("future location families are not enabled");
            } else {
                if (capturedBuildings.arrayValue.empty() && slot != 7)
                    return fail("techBuildingChecksEnabled requires capturedBuildings");
                std::set<std::string> bKeys;
                for (const auto& cb : capturedBuildings.arrayValue) {
                    const std::string bk = field(cb, "buildingKey").stringValue;
                    if (bk.size() != 4 || bk[0] != 'b' || bk.find_first_not_of("0123456789", 1) != std::string::npos
                        || !bKeys.insert(bk).second) return fail("invalid or duplicate captured building key");
                    const int bi = (bk[1] - '0') * 100 + (bk[2] - '0') * 10 + (bk[3] - '0');
                    const int bid = 270090000 + slot * 500 + bi;
                    const std::string brk = std::string("capture.") + maps[slot] + "." + bk;
                    if (bi < 1 || bi > 499 || !integer(field(cb, "apLocationId"), bid, bid)
                        || field(cb, "runtimeKey").stringValue != brk
                        || !text(field(cb, "label")) || !text(field(cb, "template"))
                        || !runtimeKeys.insert(brk).second || !locationIds.insert(bid).second)
                        return fail("captured building identity mismatch");
                    const JsonValue& pos = field(cb, "position");
                    if (pos.type != JsonValue::JSON_OBJECT
                        || pos.get("x") == nullptr || pos.get("x")->type != JsonValue::JSON_NUMBER || !std::isfinite(pos.get("x")->numberValue) || pos.get("x")->numberValue < 0
                        || pos.get("y") == nullptr || pos.get("y")->type != JsonValue::JSON_NUMBER || !std::isfinite(pos.get("y")->numberValue) || pos.get("y")->numberValue < 0)
                        return fail("captured building missing valid position");
                }
            }

            if (const JsonValue* pgvArr = map.get("perGeneralVictories")) {
                if (pgvArr->type != JsonValue::JSON_ARRAY) return fail("perGeneralVictories must be an array");
                if (!perGeneralVictoriesEnabled || slot == 7) {
                    if (!pgvArr->arrayValue.empty()) return fail("unexpected perGeneralVictories entries");
                } else {
                    if (pgvArr->arrayValue.empty()) return fail("perGeneralVictoriesEnabled requires entries on main maps");
                    std::set<int> pgvGens;
                    for (const auto& pgv : pgvArr->arrayValue) {
                        if (!integer(field(pgv, "general"), 0, 8)) return fail("invalid perGeneralVictory general");
                        const int gi = (int)field(pgv, "general").numberValue;
                        const std::string gk = APMissionEntry::generalKey(gi);
                        if (!starterSet.count(gi) || gk == maps[slot] || !pgvGens.insert(gi).second)
                            return fail("illegal or duplicate perGeneralVictory general");
                        if (field(pgv, "generalKey").stringValue != gk) return fail("perGeneralVictory generalKey mismatch");
                        const int pid = 270001000 + slot * 10 + gi;
                        const std::string prk = std::string("mission.") + maps[slot] + ".g" + gk + ".victory";
                        if (!integer(field(pgv, "apLocationId"), pid, pid) || field(pgv, "runtimeKey").stringValue != prk
                            || !runtimeKeys.insert(prk).second || !locationIds.insert(pid).second)
                            return fail("perGeneralVictory identity mismatch");
                    }
                }
            } else if (perGeneralVictoriesEnabled && slot != 7) {
                return fail("missing perGeneralVictories array");
            }

            const JsonValue& camps = field(map, "clusters");
            if (scoped)
            {
                if (!root.get("rosterScopePolicy") || camps.type != JsonValue::JSON_ARRAY)
                    return fail("camp count differs from policy");
                const size_t expectedCamps = (size_t)field(*root.get("rosterScopePolicy"), "campsPerMission").numberValue;
                const bool validCampCount = (camps.arrayValue.size() == expectedCamps)
                    || (slot == 7 && camps.arrayValue.size() == 0);
                if (!validCampCount)
                    return fail("camp count differs from policy");
            }
            if (camps.type != JsonValue::JSON_ARRAY || camps.arrayValue.size() > 100) return fail("invalid camp list");
            const bool isPairMap = pairSpecificCamps && slot != 7;
            std::set<std::string> campKeys;
            for (const auto& camp : camps.arrayValue)
            {
                const std::string key = field(camp, "clusterKey").stringValue;
                if (key.size() != 3 || key[0] != 'c' || key.find_first_not_of("0123456789", 1) != std::string::npos
                    || !campKeys.insert(key).second) return fail("invalid or duplicate camp key");
                const int ci = (key[1] - '0') * 10 + key[2] - '0';
                std::string clusterCheckMode = campCheckGranularity;
                if (const JsonValue* cm = camp.get("checkMode")) {
                    if (!text(*cm) || (cm->stringValue != "per_unit" && cm->stringValue != "per_camp")
                        || cm->stringValue != campCheckGranularity)
                        return fail("cluster checkMode mismatch");
                    clusterCheckMode = cm->stringValue;
                }
                const bool isPerCamp = (clusterCheckMode == "per_camp");
                if (!isPairMap && isPerCamp) {
                    const int cid = 270010000 + slot * 10000 + ci * 100;
                    const std::string crk = std::string("cluster.") + maps[slot] + "." + key + ".clear";
                    if (field(camp, "clearRuntimeKey").stringValue != crk
                        || !integer(field(camp, "clearApLocationId"), cid, cid)
                        || !runtimeKeys.insert(crk).second || !locationIds.insert(cid).second)
                        return fail("per_camp clear identity mismatch");
                }

                const std::string tier = field(camp, "tier").stringValue;
                const int rank = tier == "easy" ? 1 : tier == "medium" ? 2 : tier == "hard" ? 3 : 0;
                if (!rank) return fail("unknown tier");
                const JsonValue& scaling = field(camp, "tierScaling");
                const JsonValue& expected = field(field(field(field(profile, "scaling"), "gameDifficulty"), "medium"), tier.c_str());
                if (!equal(scaling, expected)) return fail("camp scaling differs from frozen tier");
                const JsonValue& required = field(camp, "requiredWeaknesses");
                if (!strings(required, rank == 3 ? 2 : 1, rank == 1 ? 1 : 2)) return fail("invalid tier weaknesses");
                for (const auto& tag : required.arrayValue) if (!tags.count(tag.stringValue)) return fail("unknown combat weakness");
                if (field(camp, "primaryRequirement").stringValue != required.arrayValue[0].stringValue
                    || field(camp, "clusterClass").stringValue != required.arrayValue[0].stringValue) return fail("primary weakness differs");
                const std::string gate = field(camp, "requiredMissionGate").stringValue;
                if (gate != (rank == 1 ? "none" : rank == 2 ? "hold" : "win")) return fail("wrong mission gate");
                const JsonValue& center = field(camp, "center");
                for (const char* axis : {"x", "y"})
                {
                    const JsonValue& coord = field(center, axis);
                    if (coord.type != JsonValue::JSON_NUMBER || !std::isfinite(coord.numberValue) || coord.numberValue < 0) return fail("invalid coordinate");
                }
                if (!positive(field(center, "radius")) || !positive(field(camp, "defendRadius"))
                    || !positive(field(camp, "maxChaseRadius"))
                    || field(camp, "maxChaseRadius").numberValue < field(camp, "defendRadius").numberValue) return fail("invalid authored leash");
                const JsonValue& units = field(camp, "units");
                if (units.type != JsonValue::JSON_ARRAY || units.arrayValue.empty() || units.arrayValue.size() > 99) return fail("invalid root count");
                std::set<std::string> roots;
                std::set<std::string> unitKeysInCamp;
                for (const auto& unit : units.arrayValue)
                {
                    const std::string uk = field(unit, "unitKey").stringValue;
                    if (uk.size() != 3 || uk[0] != 'u' || uk.find_first_not_of("0123456789", 1) != std::string::npos
                        || !unitKeysInCamp.insert(uk).second) return fail("invalid or duplicate unit key");
                    const int ui = (uk[1] - '0') * 10 + uk[2] - '0';
                    const int id = 270010000 + slot * 10000 + ci * 100 + ui;
                    const std::string runtime = std::string("cluster.") + maps[slot] + "." + key + "." + uk;
                    if (!ui || !integer(field(unit, "apLocationId"), id, id)
                        || field(unit, "runtimeKey").stringValue != runtime) return fail("root identity mismatch");
                    if (!isPairMap && !isPerCamp) {
                        if (!runtimeKeys.insert(runtime).second || !locationIds.insert(id).second)
                            return fail("duplicate root identity");
                    }
                    if (!text(field(unit, "defenderTemplate")) || !text(field(unit, "rootId")) || !roots.insert(field(unit, "rootId").stringValue).second
                        || !strings(field(unit, "upgrades")) || !strings(field(unit, "weaponSetFlags"))
                        || unit.get("count")) return fail("invalid explicit root/loadout");
                    std::vector<std::string> upgrades, flags;
                    for (const auto& value : field(unit, "upgrades").arrayValue) upgrades.push_back(value.stringValue);
                    for (const auto& value : field(unit, "weaponSetFlags").arrayValue) flags.push_back(value.stringValue);
                    if (!APCampLoadout::validate(field(unit, "defenderTemplate").stringValue, upgrades, flags)) return fail("unsupported native loadout");
                }

                if (isPairMap) {
                    const JsonValue& pairChecks = field(camp, "pairChecks");
                    if (pairChecks.type != JsonValue::JSON_OBJECT || pairChecks.objectValue.empty())
                        return fail("pairSpecificCamps requires non-empty pairChecks on main maps");
                    for (const auto& pcEntry : pairChecks.objectValue) {
                        const std::string& gk = pcEntry.first;
                        const JsonValue& pcObj = pcEntry.second;
                        const int gi = APMissionEntry::generalIndex(gk);
                        if (gi < 0 || !starterSet.count(gi) || gk == maps[slot] || pcObj.type != JsonValue::JSON_OBJECT
                            || !integer(field(pcObj, "general"), gi, gi) || field(pcObj, "generalKey").stringValue != gk)
                            return fail("invalid pairChecks general entry");
                        if (isPerCamp) {
                            const int pid = 270200000 + gi * 100000 + slot * 10000 + ci * 100;
                            const std::string prk = std::string("cluster.") + maps[slot] + ".g" + gk + "." + key + ".clear";
                            if (field(pcObj, "clearRuntimeKey").stringValue != prk
                                || !integer(field(pcObj, "clearApLocationId"), pid, pid)
                                || !runtimeKeys.insert(prk).second || !locationIds.insert(pid).second)
                                return fail("pairChecks per_camp identity mismatch");
                        } else {
                            const JsonValue& pcUnits = field(pcObj, "units");
                            if (pcUnits.type != JsonValue::JSON_ARRAY || pcUnits.arrayValue.size() != units.arrayValue.size())
                                return fail("pairChecks per_unit array size mismatch");
                            for (size_t uIdx = 0; uIdx < pcUnits.arrayValue.size(); ++uIdx) {
                                const JsonValue& pu = pcUnits.arrayValue[uIdx];
                                const std::string uk = field(units.arrayValue[uIdx], "unitKey").stringValue;
                                const int ui = (uk[1] - '0') * 10 + uk[2] - '0';
                                const int pid = 270200000 + gi * 100000 + slot * 10000 + ci * 100 + ui;
                                const std::string prk = std::string("cluster.") + maps[slot] + ".g" + gk + "." + key + "." + uk;
                                if (field(pu, "unitKey").stringValue != uk
                                    || field(pu, "runtimeKey").stringValue != prk
                                    || !integer(field(pu, "apLocationId"), pid, pid)
                                    || !runtimeKeys.insert(prk).second || !locationIds.insert(pid).second)
                                    return fail("pairChecks per_unit identity mismatch");
                            }
                        }
                    }
                } else if (const JsonValue* pairChecks = camp.get("pairChecks")) {
                    if (pairChecks->type != JsonValue::JSON_OBJECT || !pairChecks->objectValue.empty())
                        return fail("unexpected pairChecks on shared/boss map");
                }
            }
        }
        return true;
    }
}

#pragma once
#include "GameLogic/FoundrySlotValidation.h"
#include "GameLogic/CampUnitModifiers.h"
#include <sstream>

// Data-only decisions shared by gameplay and the offline executable tests.
namespace APCampProfile
{
    inline std::string correctionBytes(const std::string& text)
    {
        // This compiled profile pins the donor's CRLF file, not read_text's LF.
        std::string bytes;
        for (char value : text) { if (value == '\r') continue; if (value == '\n') bytes += '\r'; bytes += value; }
        return bytes;
    }
    inline bool overlord(const std::string& name)
    {
        for (const char* prefix : {"Tank_", "Nuke_", "Infa_"})
            if (name == std::string(prefix) + "ChinaTankOverlord" || name == std::string(prefix) + "ChinaTankEmperor") return true;
        return name == "ChinaTankOverlord" || name == "ChinaTankEmperor";
    }
    inline float health(float base, float tier, bool aircraft, bool isOverlord)
    {
        return base * tier * CampUnitModifiers::healthScalar(aircraft, isOverlord);
    }
    inline float damage(float tier, const std::string& rootTemplate, const std::string& campTier)
    {
        return tier * (overlord(rootTemplate) ? CampUnitModifiers::kOverlordDamageScalar : 1.0f)
            * CampUnitModifiers::laserTankDamageScalar(rootTemplate == "Lazr_AmericaTankCrusader", campTier == "medium");
    }
    inline int weaponFlag(const std::string& flag)
    {
        // Return an engine-independent index, not a WeaponSetType enum value.
        if (flag == "CRATEUPGRADE_ONE") return 1;
        if (flag == "CRATEUPGRADE_TWO") return 2;
        if (flag == "PLAYER_UPGRADE") return 3;
        return 0;
    }
    inline bool needsSetup(bool applied, bool restoring, bool projectile) { return !applied && !restoring && !projectile; }
    inline bool ownsStamp(bool ready, bool registered, int owner, int currentOwner)
    {
        return ready && registered && owner >= 0 && owner == currentOwner;
    }
    inline float unrankedHealth(float currentMax, float rankBonus) { return currentMax / (rankBonus > 0 ? rankBonus : 1.0f); }
    inline bool protectionIni(const ArchipelagoJson::JsonValue& profile, std::string& result)
    {
        using namespace FoundrySlotValidation;
        std::ostringstream out;
        const auto& protection = field(profile, "protection");
        if (protection.type != ArchipelagoJson::JsonValue::JSON_OBJECT) return false;
        unsigned index = 0;
        for (const auto& bucket : protection.objectValue)
        {
            if (bucket.second.type != ArchipelagoJson::JsonValue::JSON_ARRAY) return false;
            for (const auto& rule : bucket.second.arrayValue)
            {
                const auto& labels = field(rule, "internal_labels");
                if (!strings(labels, 1)) return false;
                const auto effect = field(rule, "effect").stringValue;
                const auto kind = field(rule, "match_kind").stringValue;
                if (kind != "weapon" && kind != "object" && kind != "special_power" && kind != "damage_type" && kind != "disabled_type" && kind != "action_type") return false;
                out << "[ProtectionRule" << ++index << "]\nBucket=" << bucket.first << "\nPlayerName=" << field(rule, "player_name").stringValue
                    << "\nPlayerCategory=" << field(rule, "player_category").stringValue << "\nMatchKind=" << kind << "\nInternalLabels=";
                for (size_t i = 0; i < labels.arrayValue.size(); ++i) out << (i ? "," : "") << labels.arrayValue[i].stringValue;
                if (effect == "immunity") out << "\nEffectKind=immunity\n";
                else if (effect.compare(0, 18, "damage_multiplier:") == 0) out << "\nEffectKind=damage_multiplier\nDamageMultiplier=" << effect.substr(18) << '\n';
                else return false;
            }
        }
        result = out.str(); return index > 0;
    }
}

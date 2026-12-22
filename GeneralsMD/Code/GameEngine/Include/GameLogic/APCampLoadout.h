#pragma once
#include <string>
#include <vector>
#include <set>

// Only the loadouts implemented in the preserved lab. Unknown research and
// unfinished requests (Hellfire Drone/neutron mode) fail instead of being guessed.
namespace APCampLoadout
{
    inline std::string core(std::string name)
    {
        for (const char* prefix : {"AirF_", "Lazr_", "SupW_", "Tank_", "Nuke_", "Infa_", "Demo_", "Slth_", "Chem_", "Toxin_", "CombatLab_"})
            if (name.compare(0, std::string(prefix).size(), prefix) == 0) return name.substr(std::string(prefix).size());
        return name;
    }
    inline bool allowsUpgrade(const std::string& name, const std::string& upgrade)
    {
        const std::string unit = core(name);
        if (upgrade == "Upgrade_AmericaCountermeasures") return unit == "AmericaVehicleComanche";
        if (upgrade == "Upgrade_AmericaBattleDrone") return unit == "AmericaTankCrusader" || unit == "AmericaTankPaladin";
        if (upgrade == "Tank_Upgrade_ChinaTankAutoLoader") return name == "Tank_ChinaTankBattleMaster";
        if (upgrade == "Upgrade_ChinaBlackNapalm") return unit == "ChinaTankDragon" || unit == "ChinaVehicleInfernoCannon";
        if (upgrade == "Upgrade_GLAScorpionRocket") return unit == "GLATankScorpion";
        if (upgrade == "Upgrade_GLAToxinShells" || upgrade == "Upgrade_GLAAnthraxBeta") return unit == "GLATankScorpion" || unit == "GLATankMarauder";
        if (upgrade == "Upgrade_GLABuggyAmmo") return unit == "GLAVehicleRocketBuggy";
        if (upgrade == "Upgrade_GLAArmTheMob") return unit == "GLAInfantryAngryMobNexus";
        if (upgrade == "Upgrade_ChinaOverlordGattlingCannon") return unit == "ChinaTankOverlord" || unit == "ChinaTankEmperor";
        if (upgrade == "Upgrade_ChinaOverlordPropagandaTower") return unit == "ChinaTankOverlord";
        return false;
    }
    inline bool validate(const std::string& name, const std::vector<std::string>& upgrades, const std::vector<std::string>& flags)
    {
        std::set<std::string> seen;
        for (const auto& upgrade : upgrades) if (!allowsUpgrade(name, upgrade) || !seen.insert(upgrade).second) return false;
        if (seen.count("Upgrade_GLAToxinShells") != seen.count("Upgrade_GLAAnthraxBeta")) return false;
        if (seen.count("Upgrade_ChinaOverlordGattlingCannon") && seen.count("Upgrade_ChinaOverlordPropagandaTower")) return false;
        if (flags.size() > 1) return false;
        if (!flags.empty())
        {
            const auto unit = core(name);
            if (flags[0] == "CRATEUPGRADE_ONE") return unit == "GLAVehicleTechnical";
            if (flags[0] == "CRATEUPGRADE_TWO") return unit == "GLAVehicleTechnical" || unit == "GLATankMarauder";
            return false;
        }
        return true;
    }
}

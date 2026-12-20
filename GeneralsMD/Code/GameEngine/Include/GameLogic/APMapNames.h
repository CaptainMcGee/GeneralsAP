#pragma once

#include <string>

// Retail Campaign.ini identities. Legacy AP leaf names remain accepted so old
// saved contracts do not need to be renamed or assigned different check IDs.
namespace APMapNames
{
    inline std::string leafFromPath(const char* path)
    {
        if (!path) return std::string();
        std::string leaf(path);
        const size_t slash = leaf.find_last_of("/\\");
        if (slash != std::string::npos) leaf.erase(0, slash + 1);
        // Only strip the known map extension; do not guess names or prefixes.
        if (leaf.size() >= 4) {
            std::string extension = leaf.substr(leaf.size() - 4);
            for (char& c : extension) if (c >= 'A' && c <= 'Z') c += 'a' - 'A';
            if (extension == ".map") leaf.resize(leaf.size() - 4);
        }
        return leaf;
    }

    inline bool equal(const char* a, const char* b)
    {
        if (!a || !b) return false;
        while (*a && *b) {
            const char x = *a >= 'A' && *a <= 'Z' ? static_cast<char>(*a + ('a' - 'A')) : *a;
            const char y = *b >= 'A' && *b <= 'Z' ? static_cast<char>(*b + ('a' - 'A')) : *b;
            if (x != y) return false;
            ++a; ++b;
        }
        return *a == *b;
    }
    struct Entry { const char* key; const char* retail; const char* legacy; };
    inline const Entry* entry(const char* key)
    {
        static const Entry names[] = {
            {"air_force", "GC_AirGeneral", "GC_AirForceGeneral"},
            {"laser", "GC_LaserGeneral", "GC_LaserGeneral"},
            {"superweapon", "GC_SuperWeaponsGeneral", "GC_SuperweaponGeneral"},
            {"tank", "GC_TankGeneral", "GC_TankGeneral"},
            {"nuke", "GC_NukeGeneral", "GC_NukeGeneral"},
            {"stealth", "GC_Stealth", "GC_StealthGeneral"},
            {"toxin", "GC_ChemGeneral", "GC_ToxinGeneral"},
            {"boss", "GC_ChinaBoss", "GC_BossGeneral"}
        };
        for (const auto& value : names) if (equal(value.key, key)) return &value;
        return nullptr;
    }
    inline const char* retailLeaf(const char* key)
    {
        const Entry* value = entry(key);
        return value ? value->retail : "";
    }
    inline bool matches(const char* key, const char* leaf)
    {
        const Entry* value = entry(key);
        return value && (equal(value->retail, leaf) || equal(value->legacy, leaf));
    }
}

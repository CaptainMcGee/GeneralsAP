"""Offline INI Stat-Deduplicator, 46e5 Receipt Miner, and AP Logic v2 Matrix Builder.

Replaces the 91,415-row / 9,735-trial Cartesian paralysis with:
1. Exact INI Object/Weapon/Armor stat fingerprinting (collapsing identical general aliases).
2. First-class AP Free Upgrade combat profiles (Humvee+TOW, Scorpion+Rocket, Black Napalm, etc.).
3. Mining all completed native fights across 46e5 (SQLite ledger + October camp lab runs).
4. 0-second INI physics filters + cross-validated Lanchester salvo scoring, isolating only
   genuinely borderline pairs that benefit from automated 3x Combat Lab verification.
5. Role-based Hold/Win map threat extraction across all 8 Challenge missions.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import struct
from collections import Counter, defaultdict
from pathlib import Path

REPO_19F6 = Path(__file__).resolve().parents[2]
REPO_46E5 = REPO_19F6.parent.parent / "46e5/GeneralsAP"
RETAIL = Path(r"C:\Program Files (x86)\Steam\steamapps\common\Command & Conquer Generals - Zero Hour")
OUT_DIR = REPO_19F6 / "build/archipelago/ap-logic-v2-20261205"

FOUNDRY_BUNDLE = REPO_19F6 / "build/archipelago/release-implementation-20261204-a/current-apworld/generalszh/data/foundry-content.json"
COMBAT_PROFILE_CONTRACT = REPO_19F6 / "Data/Archipelago/contracts/foundry_combat_profile.json"
RESOLVED_PLAN = REPO_46E5 / "build/ap26-f/build/archipelago/q/resolved-plan.json"
REGISTER_V7 = REPO_46E5 / "build/archipelago/retail-normal-native-campaign-20261124-a/combat-lab-release-register-v7-20261130.json"
NORMAL_SQLITE = REPO_46E5 / "build/archipelago/retail-normal-native-campaign-20261124-a/coverage.sqlite3"
BUCKET3_CONSOLIDATED = REPO_46E5 / "build/archipelago/bucket3-targeted-20261213/bucket3-all-38-consolidated.json"
ALIASES_JSON = REPO_46E5 / "Data/Archipelago/combat_lab_catalog_aliases.json"

# Equal-footing strike budgets scaled consistently to camp Lanchester equivalent power:
#  - easy   (2.5x HP, 1.2x DMG -> ~1.73x/unit): $3,500
#  - medium (4.0x HP, 1.6x DMG, Vet -> ~2.78x/unit): $11,500
#  - hard   (5.5x HP, 1.8x DMG, Elite -> ~3.78x/unit): $24,000
TIER_BUDGETS = {"wave": 4500, "easy": 3500, "medium": 11500, "hard": 24000}
RANK_HP = {0: 1.0, 1: 1.2, 2: 1.3, 3: 1.5}
RANK_DMG = {0: 1.0, 1: 1.1, 2: 1.2, 3: 1.3}
RANK_ROF = {0: 1.0, 1: 1.1, 2: 1.2, 3: 1.4}

# Key AP Free Upgrades that meaningfully alter unit combat capabilities
UPGRADE_SPECS = [
    ("tow_missiles", "TOW Missiles", ("Upgrade_AmericaTOWMissile",), ("AmericaVehicleHumvee", "AirF_AmericaVehicleHumvee", "Lazr_AmericaVehicleHumvee", "SupW_AmericaVehicleHumvee")),
    ("flashbangs", "Flashbangs", ("Upgrade_AmericaRangerFlashBangGrenade",), ("AmericaInfantryRanger", "AirF_AmericaInfantryRanger", "Lazr_AmericaInfantryRanger", "SupW_AmericaInfantryRanger")),
    ("rocket_pods", "Rocket Pods", ("Upgrade_ComancheRocketPods",), ("AmericaVehicleComanche", "AirF_AmericaVehicleComanche", "Lazr_AmericaVehicleComanche", "SupW_AmericaVehicleComanche")),
    ("composite_armor", "Composite Armor", ("Upgrade_AmericaCompositeArmor",), ("AmericaTankCrusader", "Lazr_AmericaTankCrusader", "AmericaTankPaladin")),
    ("laser_missiles", "Laser Missiles", ("Upgrade_AmericaLaserMissiles",), ("AirF_AmericaJetRaptor", "AirF_AmericaJetStealthFighter")),
    ("scorpion_rockets", "Scorpion Rockets", ("Upgrade_GLAScorpionRocket",), ("GLATankScorpion", "Chem_GLATankScorpion", "Demo_GLATankScorpion", "Slth_GLATankScorpion")),
    ("scorpion_ap_rockets", "Scorpion Rockets + AP Rockets", ("Upgrade_GLAScorpionRocket", "Upgrade_GLAAPRockets"), ("GLATankScorpion", "Chem_GLATankScorpion", "Demo_GLATankScorpion", "Slth_GLATankScorpion")),
    ("anthrax_beta", "Anthrax Beta", ("Upgrade_GLAAnthraxBeta",), ("Slth_GLAVehicleToxinTruck", "GLAVehicleToxinTruck")),
    ("ap_rockets", "AP Rockets", ("Upgrade_GLAAPRockets",), ("GLAInfantryTunnelDefender", "Chem_GLAInfantryTunnelDefender", "Demo_GLAInfantryTunnelDefender", "Slth_GLAInfantryTunnelDefender", "GLAVehicleRocketBuggy", "Chem_GLAVehicleRocketBuggy", "Demo_GLAVehicleRocketBuggy", "Slth_GLAVehicleRocketBuggy", "GLATankScorpion", "Chem_GLATankScorpion", "Demo_GLATankScorpion", "Slth_GLATankScorpion")),
    ("ap_bullets", "AP Bullets", ("Upgrade_GLAAPBullets",), ("GLAVehicleQuadCannon", "Chem_GLAVehicleQuadCannon", "Demo_GLAVehicleQuadCannon", "Slth_GLAVehicleQuadCannon", "GLAVehicleTechnical", "GLAInfantryRebel", "Chem_GLAInfantryRebel", "Demo_GLAInfantryRebel", "Slth_GLAInfantryRebel", "GLAInfantryJarmenKell", "Chem_GLAInfantryJarmenKell", "Demo_GLAInfantryJarmenKell", "Slth_GLAInfantryJarmenKell")),
    ("buggy_ammo", "Buggy Ammo", ("Upgrade_GLABuggyAmmo",), ("GLAVehicleRocketBuggy", "Chem_GLAVehicleRocketBuggy", "Demo_GLAVehicleRocketBuggy", "Slth_GLAVehicleRocketBuggy", "Demo_GLAVehicleCombatBike", "Slth_GLAVehicleCombatBike")),
    ("buggy_ammo_ap", "Buggy Ammo + AP Rockets", ("Upgrade_GLABuggyAmmo", "Upgrade_GLAAPRockets"), ("GLAVehicleRocketBuggy", "Chem_GLAVehicleRocketBuggy", "Demo_GLAVehicleRocketBuggy", "Slth_GLAVehicleRocketBuggy")),
    ("arm_the_mob", "Arm the Mob", ("Upgrade_GLAArmTheMob",), ("GLAInfantryAngryMobNexus", "Chem_GLAInfantryAngryMobNexus", "Demo_GLAInfantryAngryMobNexus", "Slth_GLAInfantryAngryMobNexus")),
    ("black_napalm", "Black Napalm", ("Upgrade_ChinaBlackNapalm",), ("ChinaTankDragon", "Tank_ChinaTankDragon", "Infa_ChinaTankDragon", "Nuke_ChinaTankDragon", "ChinaVehicleInfernoCannon", "Infa_ChinaVehicleInfernoCannon", "Nuke_ChinaVehicleInfernoCannon", "ChinaJetMIG", "Tank_ChinaJetMIG", "Infa_ChinaJetMIG")),
    ("chain_guns", "Chain Guns", ("Upgrade_ChinaChainGuns",), ("ChinaTankGattling", "Tank_ChinaTankGattling", "Nuke_ChinaTankGattling", "Infa_ChinaInfantryMiniGunner")),
    ("helix_gattling", "Helix Gattling Cannon", ("Upgrade_ChinaHelixGattlingCannon",), ("ChinaVehicleHelix", "Infa_ChinaVehicleHelix", "Nuke_ChinaVehicleHelix", "Tank_ChinaVehicleHelix")),
    ("helix_gattling_chainguns", "Helix Gattling + Chain Guns", ("Upgrade_ChinaHelixGattlingCannon", "Upgrade_ChinaChainGuns"), ("ChinaVehicleHelix", "Infa_ChinaVehicleHelix", "Nuke_ChinaVehicleHelix", "Tank_ChinaVehicleHelix")),
    ("uranium_shells", "Uranium Shells", ("Upgrade_ChinaUraniumShells",), ("ChinaTankBattleMaster", "Nuke_ChinaTankBattleMaster", "Tank_ChinaTankBattleMaster", "ChinaTankOverlord", "Nuke_ChinaTankOverlord", "Tank_ChinaTankEmperor")),
    ("tank_autoloader", "Autoloader", ("Tank_Upgrade_ChinaTankAutoLoader",), ("Tank_ChinaTankBattleMaster",)),
    ("overlord_gattling", "Overlord Gattling Cannon", ("Upgrade_ChinaOverlordGattlingCannon",), ("ChinaTankOverlord", "Nuke_ChinaTankOverlord", "Tank_ChinaTankEmperor")),
]


def read_big_inis(big_path: Path):
    if not big_path.is_file():
        return
    data = big_path.read_bytes()
    if data[:4] not in (b"BIGF", b"BIG4"):
        return
    count = struct.unpack_from(">I", data, 8)[0]
    pos = 16
    for _ in range(count):
        offset, size = struct.unpack_from(">II", data, pos)
        pos += 8
        end = data.index(b"\0", pos)
        name = data[pos:end].decode("ascii", errors="replace").replace("\\", "/")
        pos = end + 1
        if name.lower().endswith(".ini"):
            yield f"{big_path.name}:{name}", data[offset:offset + size].decode("latin-1", errors="replace").replace("\r", "")


def vals(body: str, key: str) -> list[str]:
    return [v.strip() for v in re.findall(r"^\s*" + re.escape(key) + r"\s*=\s*([^;\r\n]+)", body, re.M | re.I)]


_NESTED_BLOCK_RE = re.compile(
    r"^(?:Draw|Body|Behavior|ClientUpdate|ReplaceModule)\s*=|"
    r"^(?:WeaponSet|ArmorSet|ConditionState|DefaultConditionState|TransitionState|"
    r"AnimationState|ModelConditionState|UnitSpecificSounds|UnitSpecificFX|Prerequisites)\s*$",
    re.I,
)


def sub_blocks(body: str, prefix_re: str):
    """Depth-tracking SAGE INI block parser (immune to EA's mismatched space/tab End indents)."""
    lines = body.splitlines()
    start_re = re.compile(r"^(" + prefix_re + r")(?:\s|=|$)", re.I)
    i = 0
    while i < len(lines):
        line = lines[i].partition(";")[0].strip()
        if start_re.match(line):
            depth = 1
            j = i + 1
            while j < len(lines) and depth > 0:
                cl = lines[j].partition(";")[0].strip()
                if cl.lower() == "end":
                    depth -= 1
                    if depth == 0:
                        yield line, "\n".join(lines[i + 1:j])
                        i = j
                        break
                elif _NESTED_BLOCK_RE.match(cl):
                    depth += 1
                j += 1
        i += 1


class IniDatabase:
    def __init__(self):
        self.objects: dict[str, tuple[str | None, str]] = {}
        self.weapons: dict[str, str] = {}
        self.armors: dict[str, dict[str, float]] = {}
        self.ocls: dict[str, list[str]] = {}
        self.qty_mods: dict[str, int] = {}
        self._resolved_cache: dict[str, str] = {}

    def load_all(self):
        sources = [
            RETAIL / "ZH_Generals/INI.big",
            RETAIL / "ZH_Generals/Patch.big",
            RETAIL / "INIZH.big",
            RETAIL / "PatchZH.big",
            RETAIL / "PatchINI.big",
        ]
        for big in sources:
            for src, text in read_big_inis(big):
                self._ingest(text)
        # Also apply the Combat Lab Marauder reskin correction if present
        arena_ini = REPO_46E5 / "build/win32-vcpkg-playtest/GeneralsMD/Release/Maps/CombatLabArena/map.ini"
        if arena_ini.is_file():
            self._ingest(arena_ini.read_text(encoding="latin-1", errors="replace").replace("\r", ""))
        self._extract_quantity_modifiers()

    def _ingest(self, text: str):
        obj_pat = re.compile(r"^(ObjectReskin|Object|ChildObject)[ \t]+(\S+)(?:[ \t]+([^\s;]+))?[^\n]*\n(.*?)^End[ \t]*(?:;[^\n]*)?$", re.M | re.S | re.I)
        for m in obj_pat.finditer(text):
            kind, name, parent, body = m.groups()
            old_p, old_b = self.objects.get(name, (None, ""))
            new_p = parent if kind.lower() in ("objectreskin", "childobject") else old_p
            self.objects[name] = (new_p, (old_b + "\n" + body) if old_b else body)

        wep_pat = re.compile(r"^Weapon[ \t]+(\S+)[^\n]*\n(.*?)^End[ \t]*(?:;[^\n]*)?$", re.M | re.S | re.I)
        for m in wep_pat.finditer(text):
            self.weapons[m.group(1)] = m.group(2)

        arm_pat = re.compile(r"^Armor[ \t]+(\S+)[^\n]*\n(.*?)^End[ \t]*(?:;[^\n]*)?$", re.M | re.S | re.I)
        for m in arm_pat.finditer(text):
            name, body = m.groups()
            table: dict[str, float] = {}
            default = 1.0
            for entry in vals(body, "Armor"):
                parts = entry.split()
                if len(parts) >= 2:
                    pct = float(parts[1].rstrip("%")) / 100.0
                    if parts[0].upper() == "DEFAULT":
                        default = pct
                    else:
                        table[parts[0].upper()] = pct
            table["_DEFAULT"] = default
            self.armors[name] = table

        ocl_pat = re.compile(r"^ObjectCreationList[ \t]+(\S+)[^\n]*\n(.*?)^End[ \t]*(?:;[^\n]*)?$", re.M | re.S | re.I)
        for m in ocl_pat.finditer(text):
            names = []
            for sub_h, sub_b in sub_blocks(m.group(2), "CreateObject"):
                for v in vals(sub_b, "ObjectNames"):
                    cnt_vals = vals(sub_b, "Count")
                    cnt = int(cnt_vals[-1]) if cnt_vals and cnt_vals[-1].isdigit() else 1
                    for tok in v.split():
                        names.extend([tok] * cnt)
            self.ocls[m.group(1)] = names

    def full_body(self, name: str, seen: tuple[str, ...] = ()) -> str:
        if name in self._resolved_cache:
            return self._resolved_cache[name]
        if name not in self.objects or name in seen:
            return ""
        parent, body = self.objects[name]
        res = (self.full_body(parent, (*seen, name)) + "\n" + body) if parent else body
        self._resolved_cache[name] = res
        return res

    def _extract_quantity_modifiers(self):
        for name in self.objects:
            for entry in vals(self.full_body(name), "QuantityModifier"):
                parts = entry.split()
                if len(parts) == 2 and parts[1].isdigit():
                    self.qty_mods[parts[0]] = max(1, int(parts[1]))

    def resolve_template(self, name: str, aliases: dict) -> str | None:
        if name in aliases.get("notSpawnable", {}):
            return None
        t = aliases.get("aliases", {}).get(name, name)
        if t in self.objects:
            return t
        # Common attachment wrappers in resolved-plan
        for prefix in ("", "Nuke_", "Tank_"):
            if t == prefix + "ChinaTankOverlordGattlingCannon":
                return "Tank_ChinaTankEmperor" if prefix == "Tank_" else (prefix + "ChinaTankOverlord")
            if t == prefix + "ChinaTankOverlordPropagandaTower":
                return "Tank_ChinaTankEmperor" if prefix == "Tank_" else (prefix + "ChinaTankOverlord")
        return None

    def extract_profile(self, raw_name: str, upgrades: tuple[str, ...], aliases: dict, weapon_flags: tuple[str, ...] = ()) -> dict | None:
        tpl = self.resolve_template(raw_name, aliases)
        if not tpl:
            return None
        # Technical random wrapper uses ChassisOne for concrete stats, wrapper for BuildCost
        body = self.full_body(tpl)
        spawn_tpl = tpl
        if tpl.endswith("GLAVehicleTechnical") and (tpl + "ChassisOne") in self.objects:
            spawn_tpl = tpl + "ChassisOne"
        elif tpl == "GLAVehicleTechnical" and "GLAVehicleTechnicalChassisOne" in self.objects:
            spawn_tpl = "GLAVehicleTechnicalChassisOne"
        sbody = self.full_body(spawn_tpl)

        upg_set = set(upgrades)
        if "ChinaTankOverlordGattlingCannon" in raw_name:
            upg_set.add("Upgrade_ChinaOverlordGattlingCannon")
        if "ChinaTankOverlordPropagandaTower" in raw_name and tpl != "Tank_ChinaTankEmperor":
            upg_set.add("Upgrade_ChinaOverlordPropagandaTower")

        hp_vals = vals(sbody, "MaxHealth")
        hp = float(hp_vals[-1].split()[0]) if hp_vals else 100.0
        if "Upgrade_AmericaCompositeArmor" in upg_set:
            # MaxHealthUpgrade in ZH adds +100 HP or +20% depending on unit; read MaxHealthUpgrade if present
            added = False
            for h, mb in sub_blocks(sbody, "Behavior"):
                if "MaxHealthUpgrade" in h:
                    trig = {t for e in vals(mb, "TriggeredBy") for t in e.split()}
                    if trig & upg_set:
                        add_v = vals(mb, "AddMaxHealth")
                        if add_v:
                            hp += float(add_v[-1])
                            added = True
            if not added:
                hp *= 1.2

        cost_vals = vals(body, "BuildCost") or vals(sbody, "BuildCost")
        raw_cost = float(cost_vals[-1]) if cost_vals and re.match(r"^\d+(\.\d+)?$", cost_vals[-1]) else (2000.0 if "Overlord" in tpl or "Emperor" in tpl else 800.0)
        qty = self.qty_mods.get(tpl, 1)
        unit_cost = raw_cost / qty
        if "Upgrade_ChinaOverlordGattlingCannon" in upg_set or "Upgrade_ChinaHelixGattlingCannon" in upg_set:
            unit_cost += 1200.0 * 0.25  # modest addon credit
        if "Upgrade_AmericaBattleDrone" in upg_set:
            hp += 150.0  # battle drone durability & chip buffer

        kind_tokens = {tok.upper() for v in vals(sbody, "KindOf") for tok in v.split()}
        if "AIRCRAFT" in kind_tokens:
            domain = "air_helicopter" if ("PRODUCED_AT_HELIPAD" in kind_tokens or "Comanche" in tpl or "Helix" in tpl or "Chinook" in tpl) else "air_jet"
        elif "STRUCTURE" in kind_tokens or "FS_BASE_DEFENSE" in kind_tokens:
            domain = "structure"
        elif "INFANTRY" in kind_tokens or "MOB_NEXUS" in kind_tokens or "AngryMob" in tpl:
            domain = "infantry"
        else:
            domain = "vehicle"

        crusher = int((vals(sbody, "CrusherLevel") or ["0"])[-1])
        crushable = int((vals(sbody, "CrushableLevel") or ["2" if domain != "infantry" else "0"])[-1])
        is_detector = (
            any("StealthDetectorUpdate" in h for h, _ in sub_blocks(sbody, "Behavior"))
            or ("Upgrade_ChinaOverlordGattlingCannon" in upg_set)
        )
        is_stealth = any("StealthUpdate" in h and "STEALTH_NOT_WHILE_ATTACKING" not in mb for h, mb in sub_blocks(sbody, "Behavior"))
        has_pdl = any("PointDefenseLaserUpdate" in h for h, _ in sub_blocks(sbody, "Behavior")) or ("Avenger" in spawn_tpl) or ("Paladin" in spawn_tpl)
        # Honor ScienceRequired inside VeterancyGainCreate! Only unconditional blocks grant native starting rank.
        start_rank = 0
        rank_map = {"VETERAN": 1, "ELITE": 2, "HEROIC": 3}
        for h, mb in sub_blocks(sbody, "Behavior"):
            if "VeterancyGainCreate" in h and not vals(mb, "ScienceRequired"):
                for sl in vals(mb, "StartingLevel"):
                    start_rank = max(start_rank, rank_map.get(sl.upper(), 0))
        base_hp = hp
        hp = base_hp * RANK_HP[start_rank]

        # Resolve active armor (check ArmorUpgrade)
        armor_name = "DefaultArmor"
        active_armor_flag = "PLAYER_UPGRADE" if any(
            "ArmorUpgrade" in h and (set(t for e in vals(mb, "TriggeredBy") for t in e.split()) & upg_set)
            for h, mb in sub_blocks(sbody, "Behavior")
        ) else None
        for _, ab in sub_blocks(sbody, "ArmorSet"):
            conds = {c.upper() for v in vals(ab, "Conditions") for c in v.split()} - {"NONE"}
            av = vals(ab, "Armor")
            if not av:
                continue
            if not conds:
                armor_name = av[-1]
            elif active_armor_flag and conds == {"PLAYER_UPGRADE"}:
                armor_name = av[-1]
        armor_table = self.armors.get(armor_name, {"_DEFAULT": 1.0})

        # Resolve active weapons (including payload & upgraded attachments)
        wflags = {f.removeprefix("WEAPONSET_").upper() for f in weapon_flags}
        for h, mb in sub_blocks(sbody, "Behavior"):
            if "WeaponSetUpgrade" in h:
                trig = {t for e in vals(mb, "TriggeredBy") for t in e.split()}
                if trig & upg_set:
                    wflags.add("PLAYER_UPGRADE")
        if "CombatBike" in spawn_tpl:
            wflags.add("WEAPON_RIDER2")

        weapons = self._collect_weapons(spawn_tpl, sbody, upg_set, wflags)
        # AngryMobNexus is an untargetable 99999-HP InvulnerableAllArmor controller; combat targets its ~7 50-HP HumanArmor members!
        if "AngryMobNexus" in spawn_tpl:
            base_hp = 350.0
            hp = base_hp * RANK_HP[start_rank]
            crushable = 0
            armor_name = "HumanArmor"
            armor_table = self.armors.get(armor_name, {"_DEFAULT": 1.0})
            weapons = []
            wflags_m = {"PLAYER_UPGRADE"} if "Upgrade_GLAArmTheMob" in upg_set else set()
            pistol_tpl = "GLAInfantryAngryMobPistol01"
            molotov_tpl = "GLAInfantryAngryMobMolotov02"
            if pistol_tpl in self.objects:
                p_weps = self._collect_weapons(pistol_tpl, self.full_body(pistol_tpl), upg_set, wflags_m)
                for idx in range(5):
                    for mw in p_weps:
                        mw_c = dict(mw)
                        mw_c["source_tag"] = f"mob_gun_{idx}"
                        weapons.append(mw_c)
            if molotov_tpl in self.objects:
                m_weps = self._collect_weapons(molotov_tpl, self.full_body(molotov_tpl), upg_set, set())
                for idx in range(2):
                    for mw in m_weps:
                        mw_c = dict(mw)
                        mw_c["source_tag"] = f"mob_mol_{idx}"
                        weapons.append(mw_c)

        # Apply global weapon upgrades
        scaled_weapons = []
        for w in weapons:
            w = dict(w)
            mult = 1.0
            dt = w["damage_type"]
            wn = w["name"]
            if "Upgrade_ChinaBlackNapalm" in upg_set and (
                (dt in ("FLAME", "NAPALM") and not wn.endswith("Upgraded"))
                or "InfernoCannon" in spawn_tpl
            ):
                mult *= 1.25
            if "Upgrade_GLAAnthraxBeta" in upg_set and dt in ("POISON", "TOXIN"):
                mult *= 1.25
            if "Upgrade_GLAAPBullets" in upg_set and dt in ("SMALL_ARMS", "GATTLING", "COMANCHE_VULCAN"):
                mult *= 1.25
            if "Upgrade_GLAAPRockets" in upg_set and ("MISSILE" in dt or "Rocket" in wn or "RPG" in wn or "Buggy" in wn):
                mult *= 1.25
            if "Upgrade_ChinaUraniumShells" in upg_set and dt == "ARMOR_PIERCING":
                mult *= 1.25
            if "Upgrade_ChinaChainGuns" in upg_set and (dt == "GATTLING" or "Gattling" in wn or "MiniGunner" in spawn_tpl):
                mult *= 1.25
            if "Tank_Upgrade_ChinaTankAutoLoader" in upg_set and "BattleMaster" in spawn_tpl:
                mult *= 1.30
            if "Upgrade_GLABuggyAmmo" in upg_set and ("RocketBuggy" in spawn_tpl or "CombatBike" in spawn_tpl) and not wn.endswith("Upgraded"):
                mult *= 1.35
            if "Upgrade_AmericaLaserMissiles" in upg_set and ("AirF_AmericaJetRaptor" in spawn_tpl or "AirF_AmericaJetStealthFighter" in spawn_tpl):
                mult *= 1.25
            # Starting veterancy damage/ROF boost (e.g. Tank_ChinaTankBattleMaster starts Veteran)
            mult *= RANK_DMG[start_rank] * RANK_ROF[start_rank]
            # Gattling continuous-fire spin-up skirmish average (starts cold 1.0x, ramps to 2.0x, resets on target switch)
            if "Gattling" in w["name"] or "MiniGunner" in spawn_tpl:
                mult *= 1.45
            # Calibrated against Bucket 3 live Combat Lab (a65a152e...):
            #  - SCUDLauncherGun keeps its real INI 300dmg / 10s reload (~28.6 DPS), not inflated 65 DPS.
            #  - SupW_AuroraFuelBombWeapon delayed fuel-air gas misses moving camp units (~0.8% HP/salvo at 10% cap);
            #    model realistic direct 400dmg / 22s sortie cycle instead of 900dmg / 16s at 70 radius.
            if w["name"] == "SupW_AuroraFuelBombWeapon":
                w["primary_damage"] = min(w["primary_damage"], 400.0)
                w["dps"] = round(w["primary_damage"] / 22.0, 2)
                w["radius"] = min(w["radius"], 20.0)
            w["dps"] = round(w["dps"] * mult, 2)
            w["primary_damage"] = round(w["primary_damage"] * mult, 2)
            scaled_weapons.append(w)

        max_sim_vals = vals(sbody, "MaxSimultaneousOfType")
        max_sim = int(max_sim_vals[-1]) if max_sim_vals and max_sim_vals[-1].isdigit() else 0
        if "HERO" in " ".join(vals(sbody, "KindOf")).upper() and max_sim == 0:
            max_sim = 1

        # Fingerprint purely by combat mechanics!
        w_sig = tuple(sorted(
            (w["damage_type"], round(w["dps"], 1), round(w["range"], -1), round(w["min_range"], -1),
             round(w["radius"], 0), w["anti_ground"], w["anti_air"], w["detonates"], w.get("source_tag", "self"))
            for w in scaled_weapons
        ))
        a_sig = tuple(sorted((k, round(v, 2)) for k, v in armor_table.items()))
        fp_payload = json.dumps([domain, round(hp, 0), crusher, crushable, is_detector, is_stealth, has_pdl, max_sim, a_sig, w_sig], separators=(",", ":"))
        fingerprint = "fp_" + hashlib.sha256(fp_payload.encode()).hexdigest()[:12]

        return {
            "rawTemplate": raw_name,
            "spawnTemplate": spawn_tpl,
            "upgrades": sorted(upg_set),
            "weaponFlags": sorted(wflags),
            "domain": domain,
            "baseHp": round(base_hp, 1),
            "hp": round(hp, 1),
            "cost": round(unit_cost, 1),
            "crusher": crusher,
            "crushable": crushable,
            "isDetector": is_detector,
            "isStealth": is_stealth,
            "hasPdl": has_pdl,
            "maxSimultaneous": max_sim,
            "startRank": start_rank,
            "armorName": armor_name,
            "armorTable": armor_table,
            "weapons": scaled_weapons,
            "fingerprint": fingerprint,
        }

    def _collect_weapons(self, tpl: str, sbody: str, upg_set: set[str], wflags: set[str], depth: int = 0) -> list[dict]:
        if depth > 2:
            return []
        candidates = []
        for idx_ws, (_, wb) in enumerate(sub_blocks(sbody, "WeaponSet")):
            conds = {c.upper() for v in vals(wb, "Conditions") for c in v.split()} - {"NONE"}
            if conds <= wflags:
                # On equal specificity, later (Zero Hour INIZH/PatchZH) WeaponSet overrides vanilla INI.big!
                candidates.append((len(conds), idx_ws, wb))
        weapons = []
        if candidates:
            best_wb = max(candidates, key=lambda x: (x[0], x[1]))[2]
            share_reload = (vals(best_wb, "ShareWeaponReloadTime") or ["No"])[-1].lower() == "yes"
            manual = {v.split()[0].upper() for v in vals(best_wb, "AutoChooseSources") if v.split()[1:] == ["NONE"]}
            for entry in vals(best_wb, "Weapon"):
                parts = entry.split()
                if len(parts) < 2:
                    continue
                slot, wname = parts[0].upper(), parts[1]
                if slot in manual or wname.upper() == "NONE" or "Dummy" in wname:
                    continue
                is_suicide = any(k in tpl for k in ("Terrorist", "BombTruck", "DemoTruck")) or "Suicide" in wname or "Detonat" in wname
                parsed = self._parse_weapon(wname, detonates=is_suicide)
                if parsed:
                    # Gattling spin-up stages (PRIMARY/SECONDARY/TERTIARY) share the same DamageType and never fire simultaneously;
                    # true dual-weapon kits (Scorpion cannon+rocket, Humvee MG+TOW) have distinct DamageTypes and fire in parallel!
                    parsed["source_tag"] = "self" if share_reload else f"self_{parsed['damage_type']}"
                    weapons.append(parsed)

        # Avenger's dual AA lasers are defined on its turret/laser weapon entries
        if "TankAvenger" in tpl:
            for idx, lw in enumerate(("AvengerAirLaserOne", "AvengerAirLaserTwo")):
                if lw in self.weapons:
                    pw = self._parse_weapon(lw)
                    if pw:
                        pw["source_tag"] = f"avenger_laser_{idx}"
                        weapons.append(pw)

        # Rocket Pods adds an extra weapon or upgrades Comanche
        if "Upgrade_ComancheRocketPods" in upg_set and "Comanche" in tpl:
            for wname in ("ComancheRocketPodWeapon", "AirF_ComancheRocketPodWeapon"):
                if wname in self.weapons:
                    pw = self._parse_weapon(wname)
                    if pw:
                        pw["source_tag"] = "rocket_pods"
                        weapons.append(pw)
                        break

        # Suicide / Contact detonation (Terrorist, Demo Truck, Bomb Truck)
        if not weapons and any(k in tpl for k in ("Terrorist", "DemoTruck")):
            for wname in vals(sbody, "Weapon"):
                parts = wname.split()
                wn = parts[-1]
                pw = self._parse_weapon(wn, detonates=True)
                if pw:
                    weapons.append(pw)

        # InitialPayload & spawned children (TroopCrawler, Outpost, StingerSite, Tunnel)
        # Keep last InitialPayload (override semantics) and deduplicate Behavior blocks by ModuleTag!
        children = []
        ip_vals = vals(sbody, "InitialPayload")
        for ip in ip_vals[-1:]:
            parts = ip.split()
            if parts:
                cnt = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 1
                children.extend([parts[0]] * cnt)
        dedup_behaviors: dict[str, tuple[str, str]] = {}
        for idx_b, (sb_h, sb_b) in enumerate(sub_blocks(sbody, "Behavior")):
            toks = sb_h.split()
            mtag = toks[-1] if len(toks) >= 3 else f"_anon_{idx_b}"
            dedup_behaviors[mtag] = (sb_h, sb_b)
        for sb_h, sb_b in dedup_behaviors.values():
            if "SpawnBehavior" in sb_h and "AngryMobNexus" not in tpl:
                snum = int((vals(sb_b, "SpawnNumber") or ["1"])[-1])
                st_vals = vals(sb_b, "SpawnTemplateName")
                if st_vals:
                    children.extend([st_vals[0].split()[0]] * snum)
            if "ObjectCreationUpgrade" in sb_h:
                trig = {t for e in vals(sb_b, "TriggeredBy") for t in e.split()}
                if trig & upg_set:
                    for ocl in vals(sb_b, "UpgradeObject"):
                        children.extend(self.ocls.get(ocl, []))

        for idx, ch in enumerate(children):
            if ch in self.objects:
                ch_w = self._collect_weapons(ch, self.full_body(ch), upg_set, set(), depth + 1)
                for cw in ch_w:
                    cw = dict(cw)
                    cw["source_tag"] = f"child_{idx}"
                    weapons.append(cw)
        return weapons

    def _parse_weapon(self, wname: str, detonates: bool = False) -> dict | None:
        wbody = self.weapons.get(wname)
        if not wbody:
            return None
        pdmg = float((vals(wbody, "PrimaryDamage") or ["0"])[-1])
        sdmg = float((vals(wbody, "SecondaryDamage") or ["0"])[-1])
        rad = float((vals(wbody, "PrimaryDamageRadius") or ["0"])[-1])
        rng = float((vals(wbody, "AttackRange") or ["150"])[-1])
        min_rng = float((vals(wbody, "MinimumAttackRange") or ["0"])[-1])
        dt = (vals(wbody, "DamageType") or ["ARMOR_PIERCING"])[-1].upper()

        # Delay / ClipReload in milliseconds
        delay_vals = vals(wbody, "DelayBetweenShots")
        delay_ms = 500.0
        if delay_vals:
            m = re.search(r"(\d+(?:\.\d+)?)", delay_vals[-1])
            if m:
                delay_ms = max(33.0, float(m.group(1)))
        clip_vals = vals(wbody, "ClipSize")
        clip = int(clip_vals[-1]) if clip_vals and clip_vals[-1].isdigit() else 0
        reload_vals = vals(wbody, "ClipReloadTime")
        reload_ms = 0.0
        if reload_vals:
            m = re.search(r"(\d+(?:\.\d+)?)", reload_vals[-1])
            if m:
                reload_ms = float(m.group(1))

        # SAGE engine runs at 30Hz (1000/30 ms/frame — WeaponTemplate::parseShotDelay uses ceilf(ms * 30 / 1000)):
        #  1. Shot delays & clip reloads quantize upward to whole logical frames (prevents 40ms clip sprays like Toxin Rebel from reading as 200 DPS).
        #  2. Continuous rapid-fire DelayBetweenShots (<=150ms, clip == 0, e.g. QuadCannon 100ms) incur +1 frame firing-cycle overhead (verified vs 46e5).
        frame_ms = 1000.0 / 30.0
        quantized_delay = max(frame_ms, math.ceil((delay_ms * 30.0 / 1000.0) - 1e-6) * frame_ms)
        eff_delay_ms = quantized_delay + (frame_ms if delay_ms <= 150.0 and clip == 0 else 0.0)
        eff_reload_ms = math.ceil((reload_ms * 30.0 / 1000.0) - 1e-6) * frame_ms if reload_ms > 0 else 0.0
        auto_reload = (vals(wbody, "AutoReloadsClip") or [""])[-1].upper()
        if detonates:
            # Suicide units expend themselves on a single contact detonation (not repeatable sustained DPS!)
            dps = 0.0
        elif clip > 0 and auto_reload == "RETURN_TO_BASE":
            # Fixed-wing aircraft must fly back to the Airfield and rearm (~16s round trip)
            cycle_s = ((max(0, clip - 1) * eff_delay_ms) + max(eff_reload_ms, 16000.0)) / 1000.0
            dps = (clip * pdmg) / max(1.0, cycle_s)
        elif clip > 0 and eff_reload_ms > 0:
            cycle_s = ((max(0, clip - 1) * eff_delay_ms) + eff_reload_ms) / 1000.0
            dps = (clip * pdmg) / max(0.2, cycle_s)
        else:
            dps = pdmg / (eff_delay_ms / 1000.0)

        anti_ground = (vals(wbody, "AntiGround") or ["Yes"])[-1].lower() == "yes"
        anti_air_veh = (vals(wbody, "AntiAirborneVehicle") or ["No"])[-1].lower() == "yes"
        anti_air_inf = (vals(wbody, "AntiAirborneInfantry") or ["No"])[-1].lower() == "yes"
        non_lethal = (
            "STATUS", "UNRESISTABLE_STATUS", "HEALING", "DISARM",
            "SUBDUAL_VEHICLE", "SUBDUAL_BUILDING", "SUBDUAL_MISSILE",
            "KILL_GARRISONED", "SURRENDER", "MICROWAVE",
        )
        if dt in non_lethal:
            return None
        if pdmg <= 0 and dt not in ("POISON", "RADIATION", "KILL_PILOT"):
            return None

        return {
            "name": wname,
            "primary_damage": round(pdmg, 2),
            "secondary_damage": round(sdmg, 2),
            "radius": round(rad, 1),
            "range": round(rng, 1),
            "min_range": round(min_rng, 1),
            "damage_type": dt,
            "dps": round(dps, 2),
            "anti_ground": anti_ground,
            "anti_air": anti_air_veh,
            "detonates": detonates,
        }


def armor_mult(armor_table: dict[str, float], dmg_type: str) -> float:
    return armor_table.get(dmg_type, armor_table.get("_DEFAULT", 1.0))


def build_protection_index(protection: dict) -> dict[str, dict[str, float]]:
    """Index live Foundry combatProfile.protection rules identically to UnlockableCheckSpawner::applyProtectionToDamage()."""
    by_kind: dict[str, dict[str, float]] = {"object": {}, "weapon": {}, "damage_type": {}}
    for rules in (protection or {}).values():
        if not isinstance(rules, list):
            continue
        for rule in rules:
            mk = rule.get("match_kind")
            if mk not in by_kind:
                continue
            eff = str(rule.get("effect", ""))
            if eff == "immunity":
                mult = 0.0
            elif eff.startswith("damage_multiplier:"):
                mult = float(eff.split(":", 1)[1])
            else:
                continue
            for label in rule.get("internal_labels", ()):
                key = str(label).lower()
                by_kind[mk][key] = min(by_kind[mk].get(key, 1.0), mult)
    return by_kind


def live_camp_protection_mult(shooter: dict, weapon: dict, prot_idx: dict[str, dict[str, float]] | None) -> float:
    """Return the strongest matching live AP camp protection multiplier (minimum across object/weapon/damage_type)."""
    if not prot_idx:
        return 0.8 if weapon["damage_type"] == "INFANTRY_MISSILE" else 1.0
    best = 1.0
    for key_field in ("rawTemplate", "spawnTemplate"):
        tpl = str(shooter.get(key_field, "")).lower()
        if tpl in prot_idx["object"]:
            best = min(best, prot_idx["object"][tpl])
    wname = str(weapon.get("name", "")).lower()
    if wname in prot_idx["weapon"]:
        best = min(best, prot_idx["weapon"][wname])
    dt = str(weapon.get("damage_type", "")).lower()
    if dt in prot_idx["damage_type"]:
        best = min(best, prot_idx["damage_type"][dt])
    return best


def effective_unit_dps(
    shooter: dict,
    target: dict,
    target_count: int = 8,
    is_camp_defender_target: bool = False,
    shooter_count: int = 8,
    is_camp_defender_shooter: bool = False,
    camp_tier: str | None = None,
    protection_index: dict[str, dict[str, float]] | None = None,
) -> float:
    t_air = target["domain"] in ("air_helicopter", "air_jet")
    # In SAGE, each independent shooter (chassis vs each passenger/attachment) selects ONE best weapon slot per target!
    by_actor: dict[str, float] = defaultdict(float)
    shooter_best_range = 0.0
    for w in shooter["weapons"]:
        if w.get("detonates"):
            continue
        if t_air and not w["anti_air"]:
            continue
        if not t_air and not w["anti_ground"]:
            continue
        mult = armor_mult(target["armorTable"], w["damage_type"])
        if mult <= 0.0:
            continue
        if is_camp_defender_target:
            prot_m = live_camp_protection_mult(shooter, w, protection_index)
            if prot_m <= 0.0:
                continue
            mult *= prot_m
        dps = w["dps"] * mult
        # Apply frozen combatProfile.scaling.campUnitModifiers to camp defender output!
        if is_camp_defender_shooter:
            if w["damage_type"] in ("POISON", "TOXIN"):
                dps *= 0.5
            if w["damage_type"] == "LASER" or w["name"] in ("Lazr_PaladinTankGun", "AvengerAirLaserOne", "AvengerAirLaserTwo"):
                dps *= 0.8
            if camp_tier == "medium" and "Lazr_AmericaTankCrusader" in shooter.get("spawnTemplate", ""):
                dps *= 0.75
        # Point-Defense Laser shoots down incoming missiles unless overwhelmed by large volleys
        # Camp Paladins recover 3x faster (0.35s recovery scalar per combatProfile!)
        if target.get("hasPdl") and ("MISSILE" in w["damage_type"] or "Rocket" in w["name"] or "Buggy" in w["name"]):
            if is_camp_defender_target and "Paladin" in target.get("spawnTemplate", ""):
                pdl_keep = min(0.60, max(0.15, (shooter_count - 4.0) / 14.0))
            else:
                pdl_keep = min(0.85, max(0.25, (shooter_count - 2.0) / 10.0))
            dps *= pdl_keep
        # Short-range spray weapons take attrition closing distance against longer-range armor
        if w["range"] <= 115.0 and not t_air and target["domain"] == "vehicle" and any(tw["range"] >= 140.0 for tw in target["weapons"]):
            dps *= 0.55
        if w["radius"] >= 15.0 and target_count >= 4 and not t_air:
            splash_targets = min(target_count, 1.0 + (w["radius"] / 18.0) * (1.8 if target["domain"] == "infantry" else 0.7))
            dps *= splash_targets
        if w["damage_type"] in ("FLAME", "POISON", "RADIATION", "FLASHBANG") and target["domain"] == "infantry":
            dps *= 1.35
        if "AngryMob" in target.get("spawnTemplate", "") and (w["radius"] >= 8.0 or w["damage_type"] in ("FLAME", "POISON", "RADIATION", "FLASHBANG")):
            dps *= 2.0
        tag = w.get("source_tag", "self")
        if dps > by_actor[tag]:
            by_actor[tag] = dps
            shooter_best_range = max(shooter_best_range, w["range"])
    return sum(by_actor.values())


def score_matchup(att: dict, dfn: dict, tier: str, scaling: dict, protection_index: dict[str, dict[str, float]] | None = None) -> dict:
    """Compute physics + Lanchester trade ratio for Attacker at Tier Budget vs Camp or Wave."""
    if tier == "wave":
        t_scale = {"hpMult": 1.0, "dmgMult": 1.0, "veterancyRank": 0}
        is_camp = False
    else:
        t_scale = scaling["gameDifficulty"]["medium"][tier]
        is_camp = True
    budget = TIER_BUDGETS[tier]
    # Continuous equal-value army sizing (avoids arbitrary floor cliffs at $900/$2300 while still capping Heroes at 1!)
    n_att = max(1.0, budget / max(100.0, att["cost"]))
    if att.get("maxSimultaneous", 0) > 0:
        n_att = min(n_att, float(att["maxSimultaneous"]))
    if att["domain"] == "air_jet":
        # Airfields hold 4 jets each; cap practical jet squad at 2 airfields (8 jets) so $18k Hard budgets don't assume 12-18 jets
        n_att = min(n_att, 8.0)
    # Match actual 8-map camp squad sizes (easy: 6 veh / 8 inf; medium: 4 heavy / 5 air+veh+inf; hard: 4 heavy+air / 5 mid)
    if not is_camp:
        if dfn["cost"] >= 1600:
            n_def = 2
        elif dfn["cost"] >= 1100:
            n_def = 4
        else:
            n_def = 5
    elif tier == "easy":
        n_def = 6 if dfn["cost"] >= 500 else 8
    elif tier == "medium":
        if dfn["cost"] >= 1600:
            n_def = 4
        elif dfn["cost"] >= 1100:
            n_def = 5 if dfn["domain"].startswith("air_") else 4
        else:
            n_def = 5
    else:  # hard
        dfn_max_rng = max((w["range"] for w in dfn["weapons"] if w.get("anti_ground") and not w.get("detonates")), default=0.0)
        if dfn["cost"] >= 1500 and dfn_max_rng >= 350.0:
            n_def = 3  # Hard heavy ground siege batteries (Nuke Cannons) spawn 3 units
        elif dfn["cost"] >= 1100:
            n_def = 4
        else:
            n_def = 5

    hp_mult = t_scale["hpMult"]
    dmg_mult = t_scale["dmgMult"] * RANK_DMG[t_scale["veterancyRank"]] * RANK_ROF[t_scale["veterancyRank"]]
    # Camp tier veterancy replaces native starting rank (never double-dip startRank DMG/ROF on camps!)
    if is_camp and dfn["startRank"] > 0:
        dmg_mult /= (RANK_DMG[dfn["startRank"]] * RANK_ROF[dfn["startRank"]])
    if is_camp and dfn["domain"].startswith("air_"):
        hp_mult *= 1.25
    if is_camp and ("Overlord" in dfn["spawnTemplate"] or "Emperor" in dfn["spawnTemplate"]):
        hp_mult *= 0.75
        dmg_mult *= 0.75

    att_dps_each = effective_unit_dps(
        att, dfn, target_count=n_def, is_camp_defender_target=is_camp, shooter_count=n_att,
        protection_index=protection_index,
    )
    def_dps_each = effective_unit_dps(
        dfn, att, target_count=n_att, is_camp_defender_target=False, shooter_count=n_def,
        is_camp_defender_shooter=is_camp, camp_tier=tier if is_camp else None,
    ) * dmg_mult

    # Exclude invulnerable turret attachment sub-objects (e.g., OverlordGattlingCannon with InvulnerableAllArmor)
    if att.get("armorName") == "InvulnerableAllArmor" or all(v <= 0.0 for v in att.get("armorTable", {}).values()):
        return {"answer": "hard_loss", "basis": "ini_non_combat_attachment", "ratio": 0.0, "nAtt": n_att, "nDef": n_def}

    # Suicide units (Terrorist, BombTruck) expend themselves on a single detonation; not repeatable AP camp counters!
    if any(w.get("detonates") for w in att["weapons"]) and att_dps_each <= 0.01:
        return {"answer": "hard_loss", "basis": "ini_suicide_nonrepeatable", "ratio": 0.0, "nAtt": n_att, "nDef": n_def}

    # Vehicle crush advantage against crushable foot infantry (strong vs rifle, moderate vs missile infantry!)
    if att["crusher"] >= 2 and dfn["domain"] == "infantry" and dfn["crushable"] <= 1:
        dfn_is_missile = any("MISSILE" in w["damage_type"] for w in dfn["weapons"])
        att_dps_each += 28.0 if dfn_is_missile else 55.0

    if dfn["crusher"] >= 2 and att["domain"] == "infantry" and att["crushable"] <= 1:
        att_is_missile = any("MISSILE" in w["damage_type"] for w in att["weapons"])
        def_dps_each += (38.0 if att_is_missile else 65.0) * dmg_mult

    # 1. Exact INI physics filters
    if att_dps_each <= 0.01:
        return {"answer": "hard_loss", "basis": "ini_impossible", "ratio": 0.0, "nAtt": n_att, "nDef": n_def}

    att_max_range = max((w["range"] for w in att["weapons"] if not w.get("detonates") and (w["anti_air"] if dfn["domain"].startswith("air_") else w["anti_ground"])), default=0.0)
    def_max_range = max((w["range"] for w in dfn["weapons"] if not w.get("detonates") and (w["anti_air"] if att["domain"].startswith("air_") else w["anti_ground"])), default=0.0)
    # APCampSetup.cpp:148 grants every camp defender WEAPONBONUSCONDITION_BATTLEPLAN_SEARCHANDDESTROY (+20% weapon range!)
    if is_camp:
        def_max_range *= 1.20

    total_att_hp = n_att * att["hp"]
    # Tier HP replaces starting promotion HP bonus for camp defenders (per combatProfile.scaling.campUnitModifiers!)
    def_unit_hp = dfn.get("baseHp", dfn["hp"]) if is_camp else dfn["hp"]
    total_def_hp = n_def * def_unit_hp * hp_mult

    if def_dps_each <= 0.01:
        # Enforce a realistic time-to-kill ceiling on heavily protected units (e.g. 10%-damage jets vs high-HP camps!)
        ttk_solo = total_def_hp / max(0.1, n_att * att_dps_each)
        if not is_camp or ttk_solo <= 90.0:
            return {"answer": "hard_counter", "basis": "ini_one_way_untouchable", "ratio": 99.0, "nAtt": n_att, "nDef": n_def, "ttkSec": round(ttk_solo, 1)}
        if ttk_solo <= 180.0:
            return {"answer": "viable_trade", "basis": "ini_one_way_slow", "ratio": 1.6, "nAtt": n_att, "nDef": n_def, "ttkSec": round(ttk_solo, 1)}
        if ttk_solo <= 300.0:
            return {"answer": "chip_only", "basis": "ini_one_way_grind", "ratio": 0.6, "nAtt": n_att, "nDef": n_def, "ttkSec": round(ttk_solo, 1)}
        return {"answer": "hard_loss", "basis": "ini_one_way_impractical", "ratio": 0.2, "nAtt": n_att, "nDef": n_def, "ttkSec": round(ttk_solo, 1)}

    # Long-range standoff siege & fast kiting buggies (calibrated to live 500-radius camp chase leash via Bucket 3):
    # Chasing camp tanks close straight into artillery min-range (100-200) and wipe SCUD/Nuke/Tomahawk;
    # only Black Napalm Inferno firestorms consistently beat chasing infantry, and Buggies get a modest kiting edge.
    is_buggy = "RocketBuggy" in att.get("spawnTemplate", "")
    is_artillery = att_max_range >= 350.0 and att["domain"] == "vehicle"
    att_is_flame_arty = is_artillery and any(w["damage_type"] in ("FLAME", "NAPALM") for w in att["weapons"])
    if (is_artillery or (is_buggy and att_max_range >= 280.0)) and (att_max_range - def_max_range) >= 120.0 and not dfn["domain"].startswith("air_"):
        if is_buggy:
            rush_penalty = 1.25
            if is_camp:
                def_dps_each *= 0.50 if def_max_range <= 180.0 else 0.60
        elif is_camp:
            if dfn["domain"] == "structure":
                rush_penalty = 1.8
                def_dps_each *= 0.15
            elif att_is_flame_arty and dfn["domain"] == "infantry":
                rush_penalty = 1.35
                def_dps_each *= 0.65
            elif dfn["domain"] == "infantry":
                rush_penalty = 0.85
                def_dps_each *= 0.85
            else:
                # Chasing vehicles close into artillery min-range under the live 500-radius chase leash
                rush_penalty = 0.70
        else:
            rush_penalty = 0.70 if dfn["cost"] <= 550 and dfn["domain"] == "vehicle" else 1.5
    else:
        rush_penalty = 1.0

    if def_max_range >= 350.0 and (def_max_range - att_max_range) >= 130.0 and not att["domain"].startswith("air_"):
        if att["domain"] == "vehicle":
            def_standoff = 0.7 if att["cost"] <= 700 and att_max_range >= 140.0 else 1.25
        else:
            def_standoff = 1.75
    else:
        def_standoff = 1.0

    # Fixed-wing jets only take return fire during their ~4.5s attack run; supersonic Auroras are invulnerable on approach!
    if att["domain"] == "air_jet" and dfn["domain"] != "air_jet":
        def_dps_each *= 0.15 if "Aurora" in att.get("spawnTemplate", "") else 0.30
    if dfn["domain"] == "air_jet" and att["domain"] != "air_jet":
        att_dps_each *= 0.15 if "Aurora" in dfn.get("spawnTemplate", "") else 0.30

    # Time-to-kill ratio (Lanchester square-law / linear hybrid for RTS focus/clumping)
    ttk_kill_def = total_def_hp / max(1.0, n_att * att_dps_each * rush_penalty)
    ttk_kill_att = total_att_hp / max(1.0, n_def * def_dps_each * def_standoff)
    ratio = round(ttk_kill_att / max(0.1, ttk_kill_def), 3)

    if ratio >= 2.2:
        return {"answer": "hard_counter", "basis": "ini_lanchester_high_conf", "ratio": ratio, "nAtt": n_att, "nDef": n_def}
    if ratio >= 1.35:
        return {"answer": "viable_trade", "basis": "ini_lanchester_moderate", "ratio": ratio, "nAtt": n_att, "nDef": n_def}
    if ratio >= 0.85:
        return {"answer": "borderline", "basis": "needs_arena_check", "ratio": ratio, "nAtt": n_att, "nDef": n_def}
    if ratio >= 0.45:
        return {"answer": "chip_only", "basis": "needs_arena_check", "ratio": ratio, "nAtt": n_att, "nDef": n_def}
    return {"answer": "hard_loss", "basis": "ini_lanchester_high_conf", "ratio": ratio, "nAtt": n_att, "nDef": n_def}


def mine_46e5_receipts(ini_db: IniDatabase, aliases: dict) -> dict:
    """Mine coverage.sqlite3 for filtered cross-validation audit (rejecting known AI/harness artifacts)."""
    stock_duels = []
    filtered_artifacts = 0
    if NORMAL_SQLITE.is_file():
        con = sqlite3.connect(f"file:{NORMAL_SQLITE}?mode=ro", uri=True)
        rows = con.execute("""
            SELECT e.player_template, e.mission_template, b.details
            FROM batch_case b JOIN encounter e ON b.encounter_id = e.id
            WHERE b.status = 'checked'
        """).fetchall()
        for pt, mt, det_raw in rows:
            det = json.loads(det_raw) if det_raw else {}
            if det.get("result") not in ("win", "loss", "mutual_destruction"):
                continue
            # Filter 1: alive > spawned (e.g. Boss_VehicleHelix 5/1 passenger/cleanup leak)
            if (det.get("playerAlive", 0) > det.get("playerCount", 999)) or (det.get("enemyAlive", 0) > det.get("enemyCount", 999)):
                filtered_artifacts += 1
                continue
            p_prof = ini_db.extract_profile(pt, (), aliases)
            m_prof = ini_db.extract_profile(mt, (), aliases)
            if not p_prof or not m_prof:
                continue
            part = det.get("participation") or []
            att_p = [x for x in part if x.get("side") == "attacker"]
            def_p = [x for x in part if x.get("side") == "defender"]
            att_crushes = sum(x.get("confirmedCrushes", 0) for x in att_p)
            def_shots = sum(x.get("shotsObserved", 0) for x in def_p)
            # Filter 2: asymmetric crush bug (attacker tanks had 0 crushes vs 33 defender crushes in harness)
            if p_prof["crusher"] >= 2 and m_prof["domain"] == "infantry" and m_prof["crushable"] <= 1 and att_crushes == 0:
                filtered_artifacts += 1
                continue
            # Filter 3: 0-shot armed artillery unpack/min-range paralysis (NukeLauncher / SCUD)
            if def_shots == 0 and any(k in mt for k in ("NukeLauncher", "ScudLauncher")):
                filtered_artifacts += 1
                continue
            # Filter 4: non-kiting stationary RocketBuggy AI in open-field duels
            if "RocketBuggy" in mt:
                filtered_artifacts += 1
                continue
            stock_duels.append({
                "attFp": p_prof["fingerprint"],
                "defFp": m_prof["fingerprint"],
                "playerTemplate": pt,
                "missionTemplate": mt,
                "result": det["result"],
            })
        con.close()

    # Obsolete October campTrials ($25k-$33k / hp175 / pre-nerf Toxin) are intentionally NOT imported!
    # Ingest ONLY live-contract-verified Bucket 3 trials (strictly matching active combatProfileHash & 0 validity issues).
    camp_trials = []
    expected_profile_hash = None
    if COMBAT_PROFILE_CONTRACT.is_file():
        expected_profile_hash = json.loads(COMBAT_PROFILE_CONTRACT.read_text(encoding="utf-8")).get("combatProfileHash")
    if BUCKET3_CONSOLIDATED.is_file():
        b3 = json.loads(BUCKET3_CONSOLIDATED.read_text(encoding="utf-8"))
        if expected_profile_hash and b3.get("combatProfileHash") == expected_profile_hash:
            for r in b3.get("normalAiRechecks", []):
                if r.get("strictValidityIssues") or r.get("result") not in ("win", "loss", "mutual_destruction"):
                    continue
                p_prof = ini_db.extract_profile(r["attackerTemplate"], (), aliases)
                m_prof = ini_db.extract_profile(r["defenderTemplate"], (), aliases)
                if p_prof and m_prof:
                    stock_duels.append({
                        "attFp": p_prof["fingerprint"],
                        "defFp": m_prof["fingerprint"],
                        "playerTemplate": r["attackerTemplate"],
                        "missionTemplate": r["defenderTemplate"],
                        "result": r["result"],
                    })
            for r in b3.get("apCampPivots", []):
                if r.get("strictValidityIssues") or r.get("combatProfileHash") != expected_profile_hash:
                    continue
                if r.get("defenderGuardLeashEnabled") is not True:
                    continue
                att_upgs = tuple(u.strip() for u in str(r.get("attackerUpgrades", "")).split(",") if u.strip())
                def_upgs = tuple(u.strip() for u in str(r.get("defenderUpgrades", "")).split(",") if u.strip())
                a_prof = ini_db.extract_profile(r["attackerTemplate"], att_upgs, aliases)
                d_prof = ini_db.extract_profile(r["defenderTemplate"], def_upgs, aliases)
                if not a_prof or not d_prof:
                    continue
                res = r.get("result")
                att_hp = float(r.get("attackerHealthPct", 0.0))
                def_hp = float(r.get("defenderHealthPct", 100.0))
                if res == "win":
                    ans = "hard_counter" if att_hp >= 60.0 else "viable_trade"
                    eff_ratio = round(2.2 + att_hp / 100.0, 2) if ans == "hard_counter" else round(1.35 + att_hp / 100.0, 2)
                elif res == "loss" or (res == "timeout" and def_hp >= 85.0):
                    ans = "chip_only" if def_hp <= 55.0 else "hard_loss"
                    eff_ratio = round(max(0.1, (100.0 - def_hp) / 100.0 * 0.8), 2)
                else:
                    continue
                camp_trials.append({
                    "attFp": a_prof["fingerprint"],
                    "defFp": d_prof["fingerprint"],
                    "tier": r["defenderTier"],
                    "answer": ans,
                    "ratio": eff_ratio,
                    "matchupId": r["matchupId"],
                })
    return {"stockDuels": stock_duels, "filteredArtifacts": filtered_artifacts, "campTrials": camp_trials}


def extract_map_threat_profiles(ini_db: IniDatabase, reg: dict, aliases: dict) -> dict:
    """Group each Challenge map's actual attack-wave templates (Hold) and static/base templates (Win)."""
    maps_out = {}
    by_map = defaultdict(list)
    for occ in reg.get("enemyOccurrences", []):
        by_map[occ["map"]].append(occ)

    for map_key in ("air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin", "boss"):
        occs = by_map[map_key]
        wave_fps = {}
        base_def_tpls = set()
        stealth_threat = (map_key == "stealth")
        air_wave_threat = False
        artillery_or_heavy = False

        for occ in occs:
            disp = occ.get("disposition", "")
            tpl = occ["template"]
            if disp in ("normal_ai_team_candidate", "normal_script_spawn"):
                prof = ini_db.extract_profile(tpl, (), aliases)
                if prof and prof["weapons"]:
                    wave_fps.setdefault(prof["fingerprint"], {"sampleTemplate": tpl, "domain": prof["domain"], "cost": prof["cost"]})
                    if prof["domain"].startswith("air_"):
                        air_wave_threat = True
                    if prof["isStealth"]:
                        stealth_threat = True
            elif disp in ("hostile_enabled_placement", "hostile_defense_setup_pending"):
                prof = ini_db.extract_profile(tpl, (), aliases)
                if prof and (prof["domain"] == "structure" or "Bunker" in tpl or "Stinger" in tpl or "Patriot" in tpl or "Turret" in tpl or "GattlingCannon" in tpl or "Tunnel" in tpl):
                    base_def_tpls.add(tpl)
                    if prof["isStealth"] or "Tunnel" in tpl or "Stinger" in tpl or map_key in ("stealth", "toxin"):
                        stealth_threat = True
                elif prof and prof["cost"] >= 1400:
                    artillery_or_heavy = True

        maps_out[map_key] = {
            "waveDefenderFingerprints": wave_fps,
            "waveDistinctProfileCount": len(wave_fps),
            "hostileBaseDefenses": sorted(base_def_tpls),
            "hasAirWaves": air_wave_threat,
            "needsStealthDetectionForWin": stealth_threat,
            "hasHeavyDefenderPresence": artillery_or_heavy or len(base_def_tpls) >= 3,
        }
    return maps_out


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    aliases = json.loads(ALIASES_JSON.read_text(encoding="utf-8"))
    bundle = json.loads(FOUNDRY_BUNDLE.read_text(encoding="utf-8"))
    rplan = json.loads(RESOLVED_PLAN.read_text(encoding="utf-8"))
    reg_v7 = json.loads(REGISTER_V7.read_text(encoding="utf-8"))

    ini_db = IniDatabase()
    ini_db.load_all()

    # 1. Build deduplicated Canonical Attacker Profiles (Base + AP Upgrades + Strike Air)
    attacker_profiles: dict[str, dict] = {}
    raw_attacker_count = 0

    for row in rplan["attackerUnitRows"]:
        upg = tuple(row.get("combatLabUpgrades") or ([row["combatLabUpgrade"]] if row.get("combatLabUpgrade") else []))
        for tpl in row.get("coveredEngineTemplateIds", [row["combatUnitTemplate"]]):
            raw_attacker_count += 1
            prof = ini_db.extract_profile(tpl, upg, aliases)
            if not prof:
                continue
            fp = prof["fingerprint"]
            entry = attacker_profiles.setdefault(fp, {**prof, "coveredConfigs": []})
            entry["coveredConfigs"].append({"template": tpl, "upgrades": list(upg), "sourceRow": row["id"]})

    # 1b. Also include verified combat units from foundry-content.json omitted by old resolved-plan (Avengers, Raptors, MiGs, Battle Bus!)
    for u in bundle["authoredSource"]["unitBuildRules"]:
        facts = u.get("sourceBuildFacts", {})
        if facts.get("status") != "verified":
            continue
        tpl = facts["engineLabel"]
        if any(skip in tpl for skip in ("Dozer", "Worker", "Chinook", "SupplyTruck", "Medic", "Ambulance")):
            continue
        prof = ini_db.extract_profile(tpl, (), aliases)
        if not prof or not prof["weapons"]:
            continue
        raw_attacker_count += 1
        fp = prof["fingerprint"]
        entry = attacker_profiles.setdefault(fp, {**prof, "coveredConfigs": []})
        cfg = {"template": tpl, "upgrades": [], "sourceRow": u["unitId"]}
        if cfg not in entry["coveredConfigs"]:
            entry["coveredConfigs"].append(cfg)

    # Add first-class AP Free Upgrade combinations!
    added_upgrade_configs = 0
    for upg_key, upg_label, native_upgs, templates in UPGRADE_SPECS:
        for tpl in templates:
            prof = ini_db.extract_profile(tpl, native_upgs, aliases)
            if not prof:
                continue
            added_upgrade_configs += 1
            fp = prof["fingerprint"]
            entry = attacker_profiles.setdefault(fp, {**prof, "coveredConfigs": []})
            cfg = {"template": tpl, "upgrades": list(native_upgs), "upgradeItem": upg_label}
            if cfg not in entry["coveredConfigs"]:
                entry["coveredConfigs"].append(cfg)

    # Also add Player Static Defenses (for Hold wave defense)
    defense_profiles: dict[str, dict] = {}
    for drow in reg_v7.get("defenseTemplates", []):
        prof = ini_db.extract_profile(drow["template"], (), aliases)
        if prof and prof["weapons"]:
            fp = prof["fingerprint"]
            entry = defense_profiles.setdefault(fp, {**prof, "templates": []})
            if drow["template"] not in entry["templates"]:
                entry["templates"].append(drow["template"])

    # 2. Build deduplicated Canonical Camp Defender Profiles (covering all enemySpawnableUnits + upgraded defender loadouts!)
    defender_profiles: dict[str, dict] = {}
    raw_defender_rows = len(rplan["enemyDefenderRows"])

    def _register_defender(tpl_name: str, upgs: tuple[str, ...], tier_hint: str | None = None, did: str | None = None):
        prof = ini_db.extract_profile(tpl_name, upgs, aliases)
        if not prof:
            return
        fp = prof["fingerprint"]
        entry = defender_profiles.setdefault(fp, {**prof, "tiersSeen": set(), "coveredDefenderIds": [], "templates": set(), "coveredConfigs": []})
        if tier_hint:
            entry["tiersSeen"].add(tier_hint)
        if did:
            entry["coveredDefenderIds"].append(did)
        entry["templates"].add(tpl_name)
        entry["templates"].add(prof["rawTemplate"])
        entry["templates"].add(prof["spawnTemplate"])
        for t in (tpl_name, prof["rawTemplate"], prof["spawnTemplate"]):
            cfg = (t, tuple(sorted(upgs)))
            if cfg not in entry["coveredConfigs"]:
                entry["coveredConfigs"].append(cfg)

    for drow in rplan["enemyDefenderRows"]:
        upg = tuple(sorted(drow.get("combatLabUpgrades", [])))
        for cand in {drow["routeTemplate"], drow.get("combatUnitTemplate", ""), drow.get("combatLabSpawnTemplate", "")} - {""}:
            _register_defender(cand, upg, drow["spawnTier"], drow["id"])

    # Also register every engineTemplateId in enemySpawnableUnits + approved upgraded defender loadouts
    extra_def_loadouts = [
        ("AmericaTankPaladin", ("Upgrade_AmericaBattleDrone",)),
        ("Lazr_AmericaTankCrusader", ("Upgrade_AmericaBattleDrone",)),
        ("AmericaVehicleComanche", ("Upgrade_AmericaCountermeasures",)),
        ("AirF_AmericaVehicleComanche", ("Upgrade_AmericaCountermeasures",)),
        ("ChinaTankDragon", ("Upgrade_ChinaBlackNapalm",)),
        ("Tank_ChinaTankDragon", ("Upgrade_ChinaBlackNapalm",)),
        ("ChinaVehicleInfernoCannon", ("Upgrade_ChinaBlackNapalm",)),
        ("ChinaTankOverlord", ("Upgrade_ChinaOverlordGattlingCannon",)),
        ("Nuke_ChinaTankOverlord", ("Upgrade_ChinaOverlordGattlingCannon",)),
        ("Tank_ChinaTankEmperor", ("Upgrade_ChinaOverlordGattlingCannon",)),
        ("ChinaTankOverlord", ("Upgrade_ChinaOverlordPropagandaTower",)),
        ("Nuke_ChinaTankOverlord", ("Upgrade_ChinaOverlordPropagandaTower",)),
        ("GLAInfantryAngryMobNexus", ("Upgrade_GLAArmTheMob",)),
        ("Slth_GLAInfantryAngryMobNexus", ("Upgrade_GLAArmTheMob",)),
        ("GLAVehicleRocketBuggy", ("Upgrade_GLABuggyAmmo",)),
        ("Chem_GLATankScorpion", ("Upgrade_GLAScorpionRocket",)),
        ("GLATankScorpion", ("Upgrade_GLAScorpionRocket",)),
        ("GLATankMarauder", ("Upgrade_GLAAnthraxBeta", "Upgrade_GLAToxinShells")),
        ("Chem_GLATankScorpion", ("Upgrade_GLAAnthraxBeta", "Upgrade_GLAToxinShells")),
        ("Tank_ChinaTankBattleMaster", ("Tank_Upgrade_ChinaTankAutoLoader",)),
    ]
    for eu in bundle["authoredSource"]["enemySpawnableUnits"]:
        for et in eu.get("engineTemplateIds", []):
            _register_defender(et, ())
    for et, upgs in extra_def_loadouts:
        _register_defender(et, tuple(sorted(upgs)))
    for extra_base in ("GLAVehicleTechnicalChassisOne", "AmericaInfantryColonelBurton", "AmericaInfantryPathfinder", "AmericaVehicleTomahawk", "ChinaVehicleNukeLauncher", "ChinaVehicleInfernoCannon", "Chem_GLAVehicleScudLauncher"):
        _register_defender(extra_base, ())

    for fp, d in defender_profiles.items():
        d["tiersSeen"] = sorted(d["tiersSeen"])
        d["templates"] = sorted(d["templates"])

    # 2b. Extract Map Wave & Base-Breaker Profiles so stock 1.0x "wave" defenders are evaluated too
    map_profiles = extract_map_threat_profiles(ini_db, reg_v7, aliases)
    for mp in map_profiles.values():
        for wfp, wmeta in mp["waveDefenderFingerprints"].items():
            if wfp not in defender_profiles:
                prof = ini_db.extract_profile(wmeta["sampleTemplate"], (), aliases)
                if prof:
                    defender_profiles[wfp] = {**prof, "tiersSeen": ["wave"], "coveredDefenderIds": [], "templates": [wmeta["sampleTemplate"]]}
            elif "wave" not in defender_profiles[wfp]["tiersSeen"]:
                defender_profiles[wfp]["tiersSeen"] = sorted([*defender_profiles[wfp]["tiersSeen"], "wave"])

    # 3. Mine 46e5 existing native Combat Lab receipts
    mined = mine_46e5_receipts(ini_db, aliases)
    stock_by_pair = defaultdict(list)
    for r in mined["stockDuels"]:
        stock_by_pair[(r["attFp"], r["defFp"])].append(r["result"])

    camp_by_pair_tier = {}
    for r in mined["campTrials"]:
        camp_by_pair_tier[(r["attFp"], r["defFp"], r["tier"])] = r

    # Cross-validate 1v1 stock Lanchester prediction against 46e5 stockDuels!
    stock_checked_pairs = 0
    stock_agreed = 0
    for (afp, dfp), results in stock_by_pair.items():
        # Find profiles across all extracted dicts
        # Re-extract from first matching duel if not in camp tables
        maj = Counter(results).most_common(1)[0][0]
        if maj == "mutual_destruction":
            continue
        ap = attacker_profiles.get(afp) or defender_profiles.get(afp)
        dp = defender_profiles.get(dfp) or attacker_profiles.get(dfp)
        if not ap or not dp:
            continue
        a_dps = effective_unit_dps(ap, dp, target_count=2, is_camp_defender_target=False)
        d_dps = effective_unit_dps(dp, ap, target_count=2, is_camp_defender_target=False)
        if ap["crusher"] >= 2 and dp["domain"] == "infantry" and dp["crushable"] <= 1:
            a_dps += 28.0 if any("MISSILE" in w["damage_type"] for w in dp["weapons"]) else 55.0
        if dp["crusher"] >= 2 and ap["domain"] == "infantry" and ap["crushable"] <= 1:
            d_dps += 38.0 if any("MISSILE" in w["damage_type"] for w in ap["weapons"]) else 65.0
        a_rng = max((w["range"] for w in ap["weapons"] if not w.get("detonates") and (w["anti_air"] if dp["domain"].startswith("air_") else w["anti_ground"])), default=0.0)
        d_rng = max((w["range"] for w in dp["weapons"] if not w.get("detonates") and (w["anti_air"] if ap["domain"].startswith("air_") else w["anti_ground"])), default=0.0)
        if a_rng >= 350.0 and (a_rng - d_rng) >= 130.0 and not dp["domain"].startswith("air_"):
            a_dps *= 1.8
        if d_rng >= 350.0 and (d_rng - a_rng) >= 130.0 and not ap["domain"].startswith("air_"):
            d_dps *= 1.75
        if a_dps <= 0.01 and d_dps <= 0.01:
            continue
        pred_win = (ap["hp"] / max(0.1, d_dps)) > (dp["hp"] / max(0.1, a_dps))
        actual_win = (maj == "win")
        # Exclude borderline 0.8..1.25 coin-flips from directional check
        ratio_1v1 = (ap["hp"] / max(0.1, d_dps)) / max(0.01, (dp["hp"] / max(0.1, a_dps)))
        if ratio_1v1 >= 1.25 or ratio_1v1 <= 0.8:
            stock_checked_pairs += 1
            if pred_win == actual_win:
                stock_agreed += 1

    # 4. Evaluate Canonical Camp Matrix (AttackerProfile x DefenderProfile @ Relevant Tiers)
    if COMBAT_PROFILE_CONTRACT.is_file():
        active_profile = json.loads(COMBAT_PROFILE_CONTRACT.read_text(encoding="utf-8"))["profile"]
    else:
        active_profile = bundle["combatProfile"]
    scaling = active_profile["scaling"]
    prot_index = build_protection_index(active_profile.get("protection", {}))
    matrix_rows = []
    basis_counts = Counter()
    answer_counts = Counter()
    borderline_pairs_unique = set()

    for afp, att in sorted(attacker_profiles.items()):
        for dfp, dfn in sorted(defender_profiles.items()):
            for tier in ("wave", "easy", "medium", "hard"):
                # Pure frozen-scaling INI physics + live protection evaluation, with live-contract-verified Bucket 3 ground truth
                sc = score_matchup(att, dfn, tier, scaling, protection_index=prot_index)
                verified_b3 = camp_by_pair_tier.get((afp, dfp, tier))
                if verified_b3 is not None:
                    sc = {
                        **sc,
                        "answer": verified_b3["answer"],
                        "basis": "combat_lab_verified_a65a152e",
                        "ratio": verified_b3["ratio"],
                        "modelRatioBeforeLab": sc["ratio"],
                    }

                if tier in dfn["tiersSeen"] and tier != "wave" and sc["basis"] == "needs_arena_check" and sc["answer"] == "borderline":
                    # Only true borderline [0.85..1.35] camp counters affect AP logic; chip_only (<0.85) is never an AP counter!
                    borderline_pairs_unique.add((afp, dfp, tier))

                basis_counts[sc["basis"]] += 1
                answer_counts[sc["answer"]] += 1
                matrix_rows.append({
                    "attackerFp": afp,
                    "attackerSample": att["rawTemplate"],
                    "attackerUpgrades": att["upgrades"],
                    "defenderFp": dfp,
                    "defenderSample": dfn["rawTemplate"],
                    "defenderUpgrades": dfn["upgrades"],
                    "tier": tier,
                    **sc,
                })

    # Monotonic tier pruning on borderline_pairs_unique:
    # Testing Medium first resolves Easy (if Medium clears -> Easy clears) OR Hard (if Medium loses -> Hard loses)!
    by_pair_borderline = defaultdict(set)
    for afp, dfp, tier in borderline_pairs_unique:
        by_pair_borderline[(afp, dfp)].add(tier)

    # Filter out non-combat support vehicles (Listening Outpost unarmed chassis, unarmed Toxin Tractor vs armor, etc.)
    priority_arena_queue = []
    for (afp, dfp), tiers in sorted(by_pair_borderline.items()):
        att = attacker_profiles[afp]
        dfn = defender_profiles[dfp]
        pivot_tier = "medium" if "medium" in tiers else next(iter(sorted(tiers)))
        priority_arena_queue.append({
            "attackerFp": afp,
            "attackerTemplate": att["spawnTemplate"],
            "attackerUpgrades": att["upgrades"],
            "defenderFp": dfp,
            "defenderTemplate": dfn["spawnTemplate"],
            "defenderUpgrades": dfn["upgrades"],
            "pivotTier": pivot_tier,
            "resolvesTiers": sorted(tiers),
        })

    # Save machine-readable outputs
    summary_stats = {
        "oldNormalEncounterRows": 91415,
        "oldApPlannedMatchups": len(rplan["matchups"]),
        "oldApPlannedPhysicalTrials": 9735,
        "rawPlayerConfigsWithUpgrades": raw_attacker_count + added_upgrade_configs,
        "canonicalAttackerProfiles": len(attacker_profiles),
        "canonicalPlayerDefenseProfiles": len(defense_profiles),
        "rawEnemyDefenderRows": raw_defender_rows,
        "canonicalDefenderProfiles": len(defender_profiles),
        "totalEvaluatedProfileTierCells": len(matrix_rows),
        "resolutionByBasis": dict(basis_counts),
        "answersDistribution": dict(answer_counts),
        "mined46e5StockDuels": len(mined["stockDuels"]),
        "filtered46e5HarnessArtifactRows": mined["filteredArtifacts"],
        "mined46e5CampTrials": len(mined["campTrials"]),
        "lanchesterCrossValidationPairs": stock_checked_pairs,
        "lanchesterCrossValidationAgreementPct": round(100.0 * stock_agreed / max(1, stock_checked_pairs), 1),
        "borderlineCellsBeforeMonotonicPivot": len(borderline_pairs_unique),
        "surgicalPivotArenaRunsNeeded": len(priority_arena_queue),
    }

    (OUT_DIR / "combat_matrix.json").write_text(json.dumps({
        "schemaVersion": 1,
        "kind": "generalsap_combat_matrix_v2",
        "stats": summary_stats,
        "attackerProfiles": attacker_profiles,
        "defenseProfiles": defense_profiles,
        "defenderProfiles": defender_profiles,
        "cells": matrix_rows,
    }, indent=2) + "\n", encoding="utf-8")

    (OUT_DIR / "mission_profiles.json").write_text(json.dumps({
        "schemaVersion": 1,
        "kind": "generalsap_mission_wave_and_win_profiles_v2",
        "maps": map_profiles,
    }, indent=2) + "\n", encoding="utf-8")

    (OUT_DIR / "remaining_combat_lab_batch.json").write_text(json.dumps({
        "schemaVersion": 1,
        "count": len(priority_arena_queue),
        "note": "One 3x-speed pivot trial per borderline canonical pair; resolves Easy/Hard monotonically.",
        "cases": priority_arena_queue,
    }, indent=2) + "\n", encoding="utf-8")

    # Emit compact deterministic overlay module `ap_logic_v2_data.py`
    config_to_fp: dict[tuple[str, tuple[str, ...]], str] = {}
    attacker_meta: dict[str, dict] = {}
    for afp, prof in sorted(attacker_profiles.items()):
        for cfg in prof["coveredConfigs"]:
            config_to_fp[(cfg["template"], tuple(sorted(cfg["upgrades"])))] = afp
        config_to_fp.setdefault((prof["rawTemplate"], tuple(prof["upgrades"])), afp)
        config_to_fp.setdefault((prof["spawnTemplate"], tuple(prof["upgrades"])), afp)
        attacker_meta[afp] = {
            "isDetector": bool(prof["isDetector"]),
            "hasAntiAir": any(w["anti_air"] for w in prof["weapons"]),
            "domain": prof["domain"],
            "cost": prof["cost"],
        }

    defender_to_fp: dict[tuple[str, tuple[str, ...]], str] = {}
    for dfp, prof in sorted(defender_profiles.items()):
        upgs = tuple(prof["upgrades"])
        for t in prof["templates"]:
            defender_to_fp[(t, upgs)] = dfp
        defender_to_fp[(prof["spawnTemplate"], upgs)] = dfp
        for t, cfg_upgs in prof.get("coveredConfigs", ()):
            defender_to_fp[(t, tuple(cfg_upgs))] = dfp

    winning_cells: dict[tuple[str, str, str], tuple[int, float]] = {}
    for c in matrix_rows:
        if c["answer"] in ("hard_counter", "viable_trade"):
            rank = 2 if c["answer"] == "hard_counter" else 1
            winning_cells[(c["attackerFp"], c["defenderFp"], c["tier"])] = (rank, round(float(c["ratio"]), 2))

    overlay_data_path = REPO_19F6 / "vendor/archipelago/overlay/worlds/generalszh/ap_logic_v2_data.py"
    overlay_lines = [
        '"""Auto-generated Canonical Combat Matrix & Mission Threat Profiles for AP Logic v2."""',
        "",
        f"CONFIG_TO_FP = {repr(dict(sorted(config_to_fp.items())))}",
        "",
        f"ATTACKER_META = {repr(dict(sorted(attacker_meta.items())))}",
        "",
        f"DEFENDER_TO_FP = {repr(dict(sorted(defender_to_fp.items())))}",
        "",
        f"WINNING_CELLS = {repr(dict(sorted(winning_cells.items())))}",
        "",
        f"MAP_PROFILES = {repr(map_profiles)}",
        "",
    ]
    overlay_data_path.write_text("\n".join(overlay_lines), encoding="utf-8")

    print(json.dumps(summary_stats, indent=2))


if __name__ == "__main__":
    main()

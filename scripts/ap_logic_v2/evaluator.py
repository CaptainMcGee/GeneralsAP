"""Clean, Human-Intuitive AP Logic v2 Evaluator for Generals: Zero Hour.

Evaluates Opening, Hold, Win, Camp Access, and Auto-Derived Item Classifications
directly from:
  1. Same-general native build-tree legality (CommandSet/Facility/Upgrade rules).
  2. Canonical Combat Matrix (INI physics + 46e5 arena trades + AP upgrades).
  3. Challenge Map wave & base-defense profiles (from actual map scripts/placements).

Zero frame-by-frame priority heaps, zero global tag universal-quantifiers, and
zero manual per-route qualification chores.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

REPO_19F6 = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_19F6 / "build/archipelago/ap-logic-v2-20261205"
FOUNDRY_BUNDLE = REPO_19F6 / "build/archipelago/release-implementation-20261204-a/current-apworld/generalszh/data/foundry-content.json"

GENERAL_ROUTES = {
    "air_force": ("USA", "Air Force"), "laser": ("USA", "Laser"), "superweapon": ("USA", "Superweapon"),
    "tank": ("China", "Tank"), "nuke": ("China", "Nuke"), "infantry": ("China", "Infantry"),
    "stealth": ("GLA", "Stealth"), "toxin": ("GLA", "Toxin"), "demolition": ("GLA", "Demolition"),
}

# Native Challenge exclusion: a general does not fight their own mirror Challenge map (except Boss)
CHALLENGE_SELF_MAP = {
    "air_force": "air_force", "laser": "laser", "superweapon": "superweapon",
    "tank": "tank", "nuke": "nuke", "stealth": "stealth", "toxin": "toxin",
}

BY_NATIVE_UPG = {
    "Upgrade_AmericaTOWMissile": "TOW Missiles",
    "Upgrade_AmericaRangerFlashBangGrenade": "Flashbangs",
    "Upgrade_ComancheRocketPods": "Rocket Pods",
    "Upgrade_AmericaCompositeArmor": "Composite Armor",
    "Upgrade_AmericaLaserMissiles": "Laser Missiles",
    "Upgrade_AmericaBattleDrone": "Battle Drones",
    "Upgrade_GLAScorpionRocket": "Scorpion Rockets",
    "Upgrade_GLAToxinShells": "Anthrax Beta",
    "Upgrade_GLAAnthraxBeta": "Anthrax Beta",
    "Upgrade_GLAAPRockets": "AP Rockets",
    "Upgrade_GLAAPBullets": "AP Bullets",
    "Upgrade_GLABuggyAmmo": "Buggy Ammo",
    "Upgrade_GLAArmTheMob": "Arm the Mob",
    "Upgrade_ChinaBlackNapalm": "Black Napalm",
    "Upgrade_ChinaChainGuns": "Chain Guns",
    "Upgrade_ChinaUraniumShells": "Uranium Shells",
    "Tank_Upgrade_ChinaTankAutoLoader": "Autoloader",
    "Upgrade_ChinaOverlordGattlingCannon": "Overlord Gattling Cannon",
}


def general_key(value: str | None) -> str:
    return "".join(c for c in (value or "Base").lower() if c.isalnum())


def expr_met(node: dict, has_fn, starting: set[str], earned_sciences: bool) -> bool:
    if "all" in node:
        return all(expr_met(n, has_fn, starting, earned_sciences) for n in node["all"])
    if "any" in node:
        return any(expr_met(n, has_fn, starting, earned_sciences) for n in node["any"])
    if "item" in node:
        return node["item"] in starting or has_fn(node["item"])
    if "science" in node:
        return earned_sciences
    return False

# Strike aircraft & mobile detectors from verified unitBuildRules (for Base-Breaker / Stealth gates)
STRIKE_AIR_KEYWORDS = ("JetRaptor", "JetStealthFighter", "JetAurora", "JetMiG", "VehicleHelix", "VehicleComanche")
SIEGE_KEYWORDS = ("VehicleTomahawk", "VehicleNukeLauncher", "VehicleInfernoCannon", "VehicleScudLauncher")
HEAVY_ASSAULT_KEYWORDS = ("TankOverlord", "TankEmperor", "TankPaladin", "TankMarauder", "VehicleBattleBus")


class ApLogicV2:
    def __init__(self, bundle: dict, matrix_doc: dict, mission_doc: dict):
        self.bundle = bundle
        self.source = bundle["authoredSource"]
        self.units = self.source["unitBuildRules"]
        self.matrix_doc = matrix_doc
        self.maps = mission_doc["maps"]

        # Map (template, sorted_upgrades_tuple) -> attackerFp
        self.config_to_fp: dict[tuple[str, tuple[str, ...]], str] = {}
        for fp, prof in matrix_doc["attackerProfiles"].items():
            for cfg in prof["coveredConfigs"]:
                self.config_to_fp[(cfg["template"], tuple(sorted(cfg["upgrades"])))] = fp
            self.config_to_fp.setdefault((prof["rawTemplate"], tuple(prof["upgrades"])), fp)
            self.config_to_fp.setdefault((prof["spawnTemplate"], tuple(prof["upgrades"])), fp)

        self.defender_to_fp: dict[tuple[str, tuple[str, ...]], str] = {}
        for fp, prof in matrix_doc["defenderProfiles"].items():
            upgs = tuple(prof["upgrades"])
            for t in prof["templates"]:
                self.defender_to_fp[(t, upgs)] = fp
            self.defender_to_fp[(prof["spawnTemplate"], upgs)] = fp

        # Lookup cell: (attFp, defFp, tier) -> cell
        self.cells: dict[tuple[str, str, str], dict] = {}
        for c in matrix_doc["cells"]:
            self.cells[(c["attackerFp"], c["defenderFp"], c["tier"])] = c

    def legal_kit(self, general: str, owned_items: set[str], earned_sciences: bool = True) -> dict:
        """Return every buildable unit, upgraded unit profile, detector, siege, and defense for `general`."""
        faction, gen_label = GENERAL_ROUTES[general]
        bindings = self.bundle["itemBindings"]

        def state_has(internal_or_ap_name: str) -> bool:
            if internal_or_ap_name in owned_items:
                return True
            if internal_or_ap_name in bindings:
                return bindings[internal_or_ap_name]["name"] in owned_items
            return False

        buildable_fps: set[str] = set()
        buildable_labels: set[str] = set()
        has_mobile_detector = False
        has_siege = False
        has_heavy_or_air_breaker = False

        for u in self.units:
            facts = u.get("sourceBuildFacts", {})
            if facts.get("status") != "verified" or u["faction"] != faction:
                continue
            matching_paths = [p for p in facts.get("paths", []) if general_key(p["general"]) in (general_key(gen_label), "base")]
            if not matching_paths:
                continue
            starting = set(facts.get("startingItemIds", []))
            req_ids = set(u.get("allRequiredItemIds", []))
            if facts.get("alwaysUnlocked"):
                req_ids -= set(u.get("sourceUnlockGroupIds", []))
            if not all(r in starting or state_has(r) for r in req_ids):
                continue
            if not any(expr_met(p["requirements"], state_has, starting, earned_sciences) for p in matching_paths):
                continue

            tpl = facts["engineLabel"]
            buildable_labels.add(tpl)
            base_fp = self.config_to_fp.get((tpl, ()))
            if base_fp:
                buildable_fps.add(base_fp)
                prof = self.matrix_doc["attackerProfiles"][base_fp]
                if prof.get("isDetector"):
                    has_mobile_detector = True

            # Check any upgraded profiles unlocked by owned AP Free Upgrades!
            for (cfg_tpl, cfg_upgs), u_fp in self.config_to_fp.items():
                if cfg_tpl == tpl and cfg_upgs:
                    if all(BY_NATIVE_UPG.get(nu) in owned_items for nu in cfg_upgs):
                        buildable_fps.add(u_fp)

            if any(k in tpl for k in ("RadarVan", "SentryDrone", "Outpost", "Comanche", "Helix")) or (
                faction == "USA" and "Scout Drones" in owned_items and any(k in tpl for k in ("Humvee", "Avenger", "Crusader", "Paladin", "Tomahawk"))
            ):
                has_mobile_detector = True
            if any(k in tpl for k in SIEGE_KEYWORDS):
                has_siege = True
            if any(k in tpl for k in (*HEAVY_ASSAULT_KEYWORDS, *STRIKE_AIR_KEYWORDS)):
                has_heavy_or_air_breaker = True

        has_base_defenses = state_has("Shared_BaseDefenses")
        has_economy = True  # Native starting Command Center + Supply Center + Collector are startingItemIds; comfortable $5k floor
        has_tech_tier = state_has("Shared_StrategyBuildings")
        return {
            "fps": buildable_fps,
            "templates": buildable_labels,
            "hasMobileDetector": has_mobile_detector,
            "hasSiege": has_siege,
            "hasHeavyOrAirBreaker": has_heavy_or_air_breaker,
            "hasBaseDefenses": has_base_defenses,
            "hasEconomy": has_economy,
            "hasTechTier": has_tech_tier,
        }

    def can_answer_defender(self, kit: dict, def_fp: str, tier: str, strict_hard: bool = False) -> bool:
        for afp in kit["fps"]:
            cell = self.cells.get((afp, def_fp, tier))
            if not cell:
                continue
            if cell["answer"] == "hard_counter":
                return True
            if cell["answer"] == "viable_trade" and (not strict_hard or cell["ratio"] >= 1.45):
                return True
        return False

    def can_open(self, map_key: str, general: str, owned_items: set[str], initial_cash: int = 5000) -> bool:
        if CHALLENGE_SELF_MAP.get(general) == map_key:
            return False
        effective_cash = initial_cash + (500 * sum(1 for x in owned_items if x == "Starting Cash"))
        return effective_cash >= 3500 and bool(self.legal_kit(general, owned_items)["fps"])

    def can_hold(self, map_key: str, general: str, owned_items: set[str], initial_cash: int = 5000) -> bool:
        """Sustainable base under pressure: $5k+ comfort economy + answers to map's wave domains."""
        if not self.can_open(map_key, general, owned_items, initial_cash):
            return False
        effective_cash = initial_cash + (500 * sum(1 for x in owned_items if x == "Starting Cash"))
        if effective_cash < 5000:
            return False

        kit = self.legal_kit(general, owned_items)
        mprof = self.maps[map_key]

        # Must have genuine Anti-Air if map sends air waves (Base Defenses count!)
        if mprof["hasAirWaves"]:
            has_aa = kit["hasBaseDefenses"] or any(
                any(w["anti_air"] for w in self.matrix_doc["attackerProfiles"][fp]["weapons"])
                for fp in kit["fps"]
            )
            if not has_aa:
                return False

        # Must comfortably answer >= 75% of the enemy general's ground wave profiles at stock 1.0x wave stats
        ground_waves = [
            fp for fp, meta in mprof["waveDefenderFingerprints"].items()
            if not meta["domain"].startswith("air_") and fp in self.matrix_doc["defenderProfiles"]
        ]
        if ground_waves:
            answered = sum(1 for wfp in ground_waves if self.can_answer_defender(kit, wfp, "wave"))
            needed = max(1, int(len(ground_waves) * (0.6 if kit["hasBaseDefenses"] else 0.75)))
            if answered < needed:
                return False
        return True

    def can_win(self, map_key: str, general: str, owned_items: set[str], initial_cash: int = 5000) -> bool:
        """Win strictly extends Hold + requires Base-Breaker (Siege or Tech Heavy/Strike) + Detection where needed."""
        if not self.can_hold(map_key, general, owned_items, initial_cash):
            return False
        kit = self.legal_kit(general, owned_items)
        mprof = self.maps[map_key]

        if not (kit["hasSiege"] or (kit["hasHeavyOrAirBreaker"] and kit["hasTechTier"])):
            return False
        if mprof["needsStealthDetectionForWin"] and not kit["hasMobileDetector"]:
            return False
        if map_key == "boss":
            # Boss requires BOTH Tech Tier AND BOTH Siege + Heavy/Air punch so solo play isn't a misery slog
            if not (kit["hasTechTier"] and kit["hasSiege"] and kit["hasHeavyOrAirBreaker"]):
                return False
        return True

    def can_clear_camp(self, camp: dict, general: str, owned_items: set[str], initial_cash: int = 5000) -> bool:
        tier = camp["tier"]
        map_key = camp["mapKey"]
        if tier == "easy" and not self.can_open(map_key, general, owned_items, initial_cash):
            return False
        if tier == "medium" and not self.can_hold(map_key, general, owned_items, initial_cash):
            return False
        if tier == "hard" and not self.can_win(map_key, general, owned_items, initial_cash):
            return False

        kit = self.legal_kit(general, owned_items)
        distinct_def_fps = set()
        for root in camp["units"]:
            fp = self.defender_to_fp.get((root["defenderTemplate"], tuple(sorted(root.get("upgrades", [])))))
            if fp is None:
                fp = self.defender_to_fp.get((root["defenderTemplate"], ()))
            if fp is None:
                return False
            distinct_def_fps.add(fp)

        strict = (tier == "hard")
        return all(self.can_answer_defender(kit, dfp, tier, strict_hard=strict) for dfp in distinct_def_fps)


def demo_report():
    bundle = json.loads(FOUNDRY_BUNDLE.read_text(encoding="utf-8"))
    matrix_doc = json.loads((OUT_DIR / "combat_matrix.json").read_text(encoding="utf-8"))
    mission_doc = json.loads((OUT_DIR / "mission_profiles.json").read_text(encoding="utf-8"))
    logic = ApLogicV2(bundle, matrix_doc, mission_doc)

    # Show intuitive progression milestones for Toxin, Air Force, and Tank across key maps & Tank's 3 placed camps!
    kits = [
        ("Starter Only (Barracks + Rifle/Base)", set()),
        ("+ Rocket Infantry", {"Rocket Infantry"}),
        ("+ War Factory + Scorpions/Tanks", {"Rocket Infantry", "War Factories and Arms Dealers", "Main Battle Tanks"}),
        ("+ Scorpion Rockets + Quad/AA Vehicles", {"Rocket Infantry", "War Factories and Arms Dealers", "Main Battle Tanks", "Scorpion Rockets", "Anti-Air and Gattling Vehicles"}),
        ("+ Palace/Tech + Siege + Radar Van Detector", {"Rocket Infantry", "War Factories and Arms Dealers", "Main Battle Tanks", "Scorpion Rockets", "Anti-Air and Gattling Vehicles", "Strategy Centers, Palaces, and Propaganda", "Artillery and Long-Range Siege", "Light and Recon Vehicles", "Heavy Assault Vehicles", "Strike and Bomber Aircraft"}),
    ]
    bind_names = {k: v["name"] for k, v in bundle["itemBindings"].items()}
    milestones = [
        ("1. Bare Starter ($5k, Barracks + Rifle)", set()),
        ("2. + Rocket Infantry", {bind_names["Shared_RocketInfantry"]}),
        ("3. + Factory + Tanks + Light/AA Vehicles", {bind_names["Shared_RocketInfantry"], bind_names["Shared_WarFactoriesArmsDealers"], bind_names["Shared_Tanks"], bind_names["Shared_MachineGunVehicles"], bind_names["Shared_InfantryVehicles"]}),
        ("4. + Key Free Upgrades (TOW / Scorpion Rockets / Flashbangs / Black Napalm)", {bind_names["Shared_RocketInfantry"], bind_names["Shared_WarFactoriesArmsDealers"], bind_names["Shared_Tanks"], bind_names["Shared_MachineGunVehicles"], bind_names["Shared_InfantryVehicles"], "TOW Missiles", "Scorpion Rockets", "Autoloader", "Black Napalm", "Flashbangs"}),
        ("5. + Tech Building + Artillery + Helicopters/Misc Vehicles", {
            bind_names["Shared_RocketInfantry"],
            bind_names["Shared_WarFactoriesArmsDealers"],
            bind_names["Shared_Tanks"],
            bind_names["Shared_MachineGunVehicles"],
            "TOW Missiles", "Scorpion Rockets", "Autoloader", "Black Napalm",
            bind_names["Shared_StrategyBuildings"],
            bind_names["Shared_Artillery"],
            bind_names["Shared_MiscVehicles"],
            bind_names["Shared_ComanchesHelixes"],
            bind_names["Shared_AirFields"],
            bind_names["Shared_PlaneTypeAircraft"],
            bind_names["Shared_BaseDefenses"],
            "Upgrade Radar",
        }),
    ]

    tank_camps = bundle["camps"]
    demo_rows = []
    for label, items in milestones:
        row = {"milestone": label, "routes": {}}
        for gen in ("toxin", "air_force", "laser"):
            c_res = {c["clusterId"]: logic.can_clear_camp(c, gen, items) for c in tank_camps}
            row["routes"][gen] = {
                "tank_open": logic.can_open("tank", gen, items),
                "tank_hold": logic.can_hold("tank", gen, items),
                "tank_win": logic.can_win("tank", gen, items),
                "tank_camps": c_res,
                "air_force_hold": logic.can_hold("air_force", gen, items) if gen != "air_force" else None,
                "stealth_win": logic.can_win("stealth", gen, items),
                "boss_win": logic.can_win("boss", gen, items),
            }
        demo_rows.append(row)

    (OUT_DIR / "logic_progression_walkthrough.json").write_text(json.dumps(demo_rows, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(demo_rows, indent=2))


if __name__ == "__main__":
    demo_report()

#!/usr/bin/env python3
"""Reusable parameterized headless balance sweep harness for GeneralsAP (9 generals x 8 maps).

Promotes the proven Stealth vs. Superweapon helpers (run_sweep.py, run_breach_probes.py,
analyze_sweep.py) into a single CLI tool supporting:
- All 9 playable generals (USA / China / GLA) with retail sub-general roster exclusions.
- All 8 Challenge maps with enemy-facing placement vectors and dry-land cluster centers.
- Automatic Boss General victory-medal injection (receivedVictoryMedals) so GC_ChinaBoss loads.
- Canonical v2 and v3 (shuffled_optional) Seed-Slot-Data.json via initialSeedSlotDataFile.
- Dynamic optional-promotion apItemId lookup from optional_promotion_catalog.CATALOG.
- Atomic step-control.json writer with 80-attempt WinError 5 retry loop and 25s stall bailout.
- Faction-aware transport/breach probes (USA Chinook, China Helix, GLA Sneak Attack) with
  5-frame settle before enter and distinct home-garrison templates.
- Automatic per-map and per-general rollup sweep_summary.json + REPORT.md generation.
"""

from __future__ import annotations

import argparse
import base64
import concurrent.futures
import copy
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import types
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ap_headless_fixture as fixture  # noqa: E402

fixture._install_archipelago_import_stubs()
from worlds.generalszh import ap_logic_v2  # noqa: E402
from worlds.generalszh import free_upgrades as ap_free_upgrades  # noqa: E402
from worlds.generalszh import item_groups as ap_item_groups  # noqa: E402
from worlds.generalszh import reinforcements as ap_reinforcements  # noqa: E402
from worlds.generalszh import roster_catalog as ap_roster_catalog  # noqa: E402
from worlds.generalszh.constants import build_slot_data_shell  # noqa: E402
from worlds.generalszh.foundry_source import GENERAL_ROUTES as AP_GENERAL_ROUTES, Route as APRoute  # noqa: E402
from worlds.generalszh.optional_promotion_catalog import CATALOG as OPTIONAL_PROMO_CATALOG  # noqa: E402
from worlds.generalszh.permanent_rewards import REWARD_ITEMS as AP_REWARD_ITEMS, RewardPolicy as APRewardPolicy  # noqa: E402
from worlds.generalszh.slot_data import (  # noqa: E402
    build_testing_slot_data,
    canonical_slot_data_json,
)
from worlds.generalszh.testing_catalog import MAP_CLUSTER_CENTERS, all_testing_clusters  # noqa: E402
from ap_bot import MacroBotV2Controller  # noqa: E402
from ap_bot.army import ArmyManager as _BaseBotArmyManager  # noqa: E402
from ap_bot.config import MAP_LANDMARKS as _BOT_MAP_LANDMARKS, cc_offset as _bot_cc_offset, distance as _bot_distance  # noqa: E402
from ap_bot.defense import DefenseManager as _BaseBotDefenseManager  # noqa: E402
from ap_bot.economy import EconomyManager as _BaseBotEconomyManager  # noqa: E402
from ap_bot.tactics import TacticsManager as _BaseBotTacticsManager  # noqa: E402

ALL_MAP_KEYS: tuple[str, ...] = (
    "air_force",
    "laser",
    "superweapon",
    "tank",
    "nuke",
    "stealth",
    "toxin",
    "boss",
)

ALL_VICTORY_MEDALS: list[str] = [
    "air_force",
    "laser",
    "superweapon",
    "tank",
    "nuke",
    "stealth",
    "toxin",
]

# Dynamic promotion key -> apItemId and itemName lookups from optional_promotion_catalog.
PROMO_ITEM_IDS: dict[str, int] = {
    str(row["key"]): int(row["id"])
    for row in OPTIONAL_PROMO_CATALOG.get("families", [])
}
PROMO_ITEM_NAMES: dict[str, str] = {
    str(row["key"]): str(row["itemName"])
    for row in OPTIONAL_PROMO_CATALOG.get("families", [])
    if row.get("itemName")
}
FREE_UPGRADE_ITEM_NAMES: dict[str, str] = {
    str(row.key): str(row.item_name)
    for row in (*ap_free_upgrades.UPGRADES, *ap_free_upgrades.GROUP_EFFECTS)
}
_V4_SHARED_UPGRADES_BY_ID: dict[int, dict[str, Any]] = {
    int(row["id"]): row
    for row in ap_roster_catalog.CATALOG.get("upgrades", [])
    if row.get("scope") == "shared"
}
_V4_SHARED_GENS_BY_ID: dict[int, set[int]] = {}
for _eff in ap_roster_catalog.CATALOG.get("effects", []):
    if _eff.get("scope") == "shared":
        _V4_SHARED_GENS_BY_ID.setdefault(int(_eff["itemId"]), set()).add(int(_eff["general"]))
for _uid, _urow in _V4_SHARED_UPGRADES_BY_ID.items():
    FREE_UPGRADE_ITEM_NAMES[f"{_urow['key']}.level1"] = str(_urow["name"])

# Verified 9 playable general profiles (exact templates checked against individual_unit_catalog.py,
# always_unlocked.json, and Data/INI/Archipelago.ini).
GENERAL_PROFILES: dict[str, dict[str, Any]] = {
    "air_force": {
        "id": 0,
        "key": "air_force",
        "label": "USA Air Force General",
        "faction": "usa",
        "prefix": "AirF_",
        "builder": "AirF_AmericaVehicleDozer",
        "builderCost": 1000,
        "power": "AirF_AmericaPowerPlant",
        "powerCost": 800,
        "rax": "AirF_AmericaBarracks",
        "raxCost": 600,
        "supply": "AirF_AmericaSupplyCenter",
        "supplyCost": 2000,
        "factory": "AirF_AmericaWarFactory",
        "factoryCost": 2000,
        "airfield": "AirF_AmericaAirfield",
        "airfieldCost": 800,
        "strategy": "AirF_AmericaStrategyCenter",
        "strategyCost": 2500,
        "altMoney": "AirF_AmericaSupplyDropZone",
        "altMoneyCost": 2500,
        "defAA": "AirF_AmericaPatriotBattery",
        "defAACost": 1000,
        "defSec": "AirF_AmericaFireBase",
        "defSecCost": 1000,
        "superweapon": "AirF_AmericaParticleCannonUplink",
        "superweaponCost": 5000,
        "superweaponPower": "SuperweaponParticleUplinkCannon",
        "rifle": "AirF_AmericaInfantryRanger",
        "rifleCost": 225,
        "rocket": "AirF_AmericaInfantryMissileDefender",
        "rocketCost": 300,
        "mobileAA": "AirF_AmericaTankAvenger",
        "mobileAACost": 2000,
        "mobileAAReqStrat": True,
        "frontline": "AirF_AmericaVehicleHumvee",
        "frontlineCost": 800,
        "siege": "AirF_AmericaVehicleTomahawk",
        "siegeCost": 1300,
        "heli": "AirF_AmericaVehicleComanche",
        "heliCost": 1200,
        "transport": "AirF_AmericaVehicleChinook",
        "hero": "AirF_AmericaInfantryColonelBurton",
        "garrisonUnit": "AirF_AmericaInfantryRanger",
        "probeStrike": [
            ("AirF_AmericaInfantryMissileDefender", 6, ["Upgrade_AmericaRangerFlashBangGrenade"]),
            ("AirF_AmericaVehicleHumvee", 2, ["Upgrade_AmericaTOWMissile"]),
        ],
        "promotions": [
            "air_force:SCIENCE_AirF_CarpetBomb",
            "air_force:Early_SCIENCE_EmergencyRepair1",
            "air_force:SCIENCE_Pathfinder",
            "air_force:AirF_SCIENCE_A10ThunderboltMissileStrike1",
            "air_force:SCIENCE_SpectreGunship1",
            "air_force:SCIENCE_DaisyCutter",
        ],
        "upgrades": [
            ("Upgrade_AmericaTOWMissile", 800, "Upgrade_Vehicles", "fac"),
        ],
    },
    "laser": {
        "id": 1,
        "key": "laser",
        "label": "USA Laser General",
        "faction": "usa",
        "prefix": "Lazr_",
        "builder": "Lazr_AmericaVehicleDozer",
        "builderCost": 1000,
        "power": "Lazr_AmericaPowerPlant",
        "powerCost": 700,
        "rax": "Lazr_AmericaBarracks",
        "raxCost": 600,
        "supply": "Lazr_AmericaSupplyCenter",
        "supplyCost": 2000,
        "factory": "Lazr_AmericaWarFactory",
        "factoryCost": 2000,
        "airfield": "Lazr_AmericaAirfield",
        "airfieldCost": 1000,
        "strategy": "Lazr_AmericaStrategyCenter",
        "strategyCost": 2500,
        "altMoney": "Lazr_AmericaSupplyDropZone",
        "altMoneyCost": 2500,
        "defAA": "Lazr_AmericaPatriotBattery",
        "defAACost": 1000,
        "defSec": "Lazr_AmericaFireBase",
        "defSecCost": 1000,
        "superweapon": "Lazr_AmericaParticleCannonUplink",
        "superweaponCost": 5000,
        "superweaponPower": "SuperweaponParticleUplinkCannon",
        "rifle": "Lazr_AmericaInfantryRanger",
        "rifleCost": 225,
        "rocket": "Lazr_AmericaInfantryMissileDefender",
        "rocketCost": 300,
        "mobileAA": "Lazr_AmericaTankAvenger",
        "mobileAACost": 1500,
        "mobileAAReqStrat": True,
        "frontline": "Lazr_AmericaTankCrusader",  # Laser Tank (no Tomahawk/Paladin)
        "frontlineCost": 900,
        "siege": "Lazr_AmericaVehicleComanche",
        "siegeCost": 1500,
        "heli": "Lazr_AmericaVehicleComanche",
        "heliCost": 1500,
        "transport": "Lazr_AmericaVehicleChinook",
        "hero": "Lazr_AmericaInfantryColonelBurton",
        "garrisonUnit": "Lazr_AmericaInfantryRanger",
        "probeStrike": [
            ("Lazr_AmericaInfantryMissileDefender", 6, []),
            ("Lazr_AmericaVehicleHumvee", 2, ["Upgrade_AmericaTOWMissile"]),
        ],
        "promotions": [
            "laser:SCIENCE_StealthFighter",
            "laser:SCIENCE_SpyDrone",
            "laser:SCIENCE_Pathfinder",
            "laser:SCIENCE_A10ThunderboltMissileStrike1",
            "laser:SCIENCE_EmergencyRepair1",
            "laser:SCIENCE_SpectreGunshipSolo",
            "laser:SCIENCE_DaisyCutter",
        ],
        "upgrades": [
            ("Upgrade_AmericaTOWMissile", 800, "Upgrade_Vehicles", "fac"),
            ("Upgrade_AmericaCompositeArmor", 2000, "Upgrade_Vehicles", "strat"),
        ],
    },
    "superweapon": {
        "id": 2,
        "key": "superweapon",
        "label": "USA Superweapon General",
        "faction": "usa",
        "prefix": "SupW_",
        "builder": "SupW_AmericaVehicleDozer",
        "builderCost": 1000,
        "power": "SupW_AmericaPowerPlant",
        "powerCost": 900,
        "rax": "SupW_AmericaBarracks",
        "raxCost": 600,
        "supply": "SupW_AmericaSupplyCenter",
        "supplyCost": 2000,
        "factory": "SupW_AmericaWarFactory",
        "factoryCost": 2000,
        "airfield": "SupW_AmericaAirfield",
        "airfieldCost": 1000,
        "strategy": "SupW_AmericaStrategyCenter",
        "strategyCost": 2500,
        "altMoney": "SupW_AmericaSupplyDropZone",
        "altMoneyCost": 2500,
        "defAA": "SupW_AmericaPatriotBattery",
        "defAACost": 900,
        "defSec": "SupW_AmericaFireBase",
        "defSecCost": 1000,
        "superweapon": "SupW_AmericaParticleCannonUplink",
        "superweaponCost": 2500,
        "superweaponPower": "SupW_SuperweaponParticleUplinkCannon",
        "rifle": "SupW_AmericaInfantryRanger",
        "rifleCost": 225,
        "rocket": "SupW_AmericaInfantryMissileDefender",
        "rocketCost": 300,
        "mobileAA": "SupW_AmericaTankAvenger",
        "mobileAACost": 2000,
        "mobileAAReqStrat": True,
        "frontline": "SupW_AmericaVehicleHumvee",  # No Crusader/Paladin
        "frontlineCost": 850,
        "siege": "SupW_AmericaVehicleTomahawk",
        "siegeCost": 1400,
        "heli": "SupW_AmericaVehicleComanche",
        "heliCost": 1800,
        "transport": "SupW_AmericaVehicleChinook",
        "hero": "SupW_AmericaInfantryColonelBurton",
        "garrisonUnit": "SupW_AmericaInfantryRanger",
        "probeStrike": [
            ("SupW_AmericaInfantryMissileDefender", 6, []),
            ("SupW_AmericaVehicleHumvee", 2, ["Upgrade_AmericaTOWMissile"]),
        ],
        "promotions": [
            "superweapon:SCIENCE_StealthFighter",
            "superweapon:SCIENCE_SpyDrone",
            "superweapon:SCIENCE_Pathfinder",
            "superweapon:SCIENCE_A10ThunderboltMissileStrike1",
            "superweapon:SCIENCE_SpectreGunship1",
            "superweapon:SCIENCE_EmergencyRepair1",
            "superweapon:SCIENCE_DaisyCutter",
        ],
        "upgrades": [
            ("Upgrade_AmericaTOWMissile", 800, "Upgrade_Vehicles", "fac"),
        ],
    },
    "tank": {
        "id": 3,
        "key": "tank",
        "label": "China Tank General",
        "faction": "china",
        "prefix": "Tank_",
        "builder": "Tank_ChinaVehicleDozer",
        "builderCost": 1000,
        "power": "Tank_ChinaPowerPlant",
        "powerCost": 1000,
        "rax": "Tank_ChinaBarracks",
        "raxCost": 500,
        "supply": "Tank_ChinaSupplyCenter",
        "supplyCost": 1500,
        "factory": "Tank_ChinaWarFactory",
        "factoryCost": 2000,
        "airfield": "Tank_ChinaAirfield",
        "airfieldCost": 1000,
        "strategy": "Tank_ChinaPropagandaCenter",
        "strategyCost": 2000,
        "altMoney": "Tank_ChinaInternetCenter",
        "altMoneyCost": 2500,
        "defAA": "Tank_ChinaGattlingCannon",
        "defAACost": 1200,
        "defSec": "Tank_ChinaBunker",
        "defSecCost": 400,
        "superweapon": "Tank_ChinaNuclearMissileLauncher",
        "superweaponCost": 5000,
        "superweaponPower": "SuperweaponNeutronMissile",
        "rifle": "Tank_ChinaInfantryRedguard",
        "rifleCost": 375,
        "rocket": "Tank_ChinaInfantryTankHunter",
        "rocketCost": 375,
        "mobileAA": "Tank_ChinaTankGattling",
        "mobileAACost": 700,
        "frontline": "Tank_ChinaTankBattleMaster",
        "frontlineCost": 700,
        "siege": "Tank_ChinaTankEmperor",  # Tank uses Emperor (no Overlord/Inferno/Nuke Cannon)
        "siegeCost": 1900,
        "heli": "Tank_ChinaVehicleHelix",
        "heliCost": 2000,
        "transport": "Tank_ChinaVehicleHelix",
        "hero": "Tank_ChinaInfantryBlackLotus",
        "garrisonUnit": "Tank_ChinaInfantryRedguard",
        "probeStrike": [
            ("Tank_ChinaInfantryTankHunter", 5, []),
            ("Tank_ChinaTankGattling", 1, ["Upgrade_ChinaChainGuns"]),
        ],
        "promotions": [
            "tank:SCIENCE_BattlemasterTraining",
            "tank:SCIENCE_RedGuardTraining",
            "tank:Early_SCIENCE_EmergencyRepair1",
            "tank:SCIENCE_ArtilleryBarrage1",
            "tank:SCIENCE_ClusterMines",
            "tank:SCIENCE_ChinaCarpetBomb",
            "tank:SCIENCE_EMPPulse",
        ],
        "upgrades": [
            ("Upgrade_ChinaChainGuns", 1500, "Upgrade_Vehicles", "fac"),
            ("Upgrade_ChinaUraniumShells", 2500, "Upgrade_Vehicles", "sw"),
        ],
    },
    "infantry": {
        "id": 4,
        "key": "infantry",
        "label": "China Infantry General",
        "faction": "china",
        "prefix": "Infa_",
        "builder": "Infa_ChinaVehicleDozer",
        "builderCost": 1000,
        "power": "Infa_ChinaPowerPlant",
        "powerCost": 1000,
        "rax": "Infa_ChinaBarracks",
        "raxCost": 500,
        "supply": "Infa_ChinaSupplyCenter",
        "supplyCost": 1500,
        "factory": "Infa_ChinaWarFactory",
        "factoryCost": 2000,
        "airfield": "Infa_ChinaAirfield",
        "airfieldCost": 1000,
        "strategy": "Infa_ChinaPropagandaCenter",
        "strategyCost": 2000,
        "altMoney": "Infa_ChinaInternetCenter",
        "altMoneyCost": 2500,
        "defAA": "Infa_ChinaGattlingCannon",
        "defAACost": 1200,
        "defSec": "Infa_ChinaBunker",
        "defSecCost": 700,
        "superweapon": "Infa_ChinaNuclearMissileLauncher",
        "superweaponCost": 5000,
        "superweaponPower": "SuperweaponNeutronMissile",
        "rifle": "Infa_ChinaInfantryMiniGunner",  # AlwaysUnlocked! Replaces Red Guard
        "rifleCost": 350,
        "rocket": "Infa_ChinaInfantryTankHunter",
        "rocketCost": 300,
        "mobileAA": "Infa_ChinaVehicleListeningOutpost",  # No Gattling Tank/BattleMaster/Overlord
        "mobileAACost": 1000,
        "frontline": "Infa_ChinaVehicleTroopCrawler",
        "frontlineCost": 2400,
        "siege": "Infa_ChinaVehicleInfernoCannon",
        "siegeCost": 1100,
        "heli": "Infa_ChinaVehicleHelix",
        "heliCost": 1500,
        "transport": "Infa_ChinaVehicleHelix",
        "hero": "Infa_ChinaInfantryBlackLotus",
        "garrisonUnit": "Infa_ChinaInfantryMiniGunner",
        "probeStrike": [
            ("Infa_ChinaInfantryTankHunter", 5, []),
            ("Infa_ChinaInfantryTankHunter", 3, []),
        ],
        "promotions": [
            "infantry:Infa_SCIENCE_RedGuardTraining",
            "infantry:Early_SCIENCE_Frenzy1",
            "infantry:SCIENCE_ArtilleryTraining",
            "infantry:SCIENCE_ArtilleryBarrage1",
            "infantry:Early_SCIENCE_ChinaCarpetBomb",
            "infantry:SCIENCE_ClusterMines",
            "infantry:SCIENCE_EMPPulse",
        ],
        "upgrades": [
            ("Upgrade_ChinaBlackNapalm", 2000, "Upgrade_Vehicles", "fac"),
        ],
    },
    "nuke": {
        "id": 5,
        "key": "nuke",
        "label": "China Nuke General",
        "faction": "china",
        "prefix": "Nuke_",
        "builder": "Nuke_ChinaVehicleDozer",
        "builderCost": 1000,
        "power": "Nuke_ChinaPowerPlant",
        "powerCost": 1200,
        "rax": "Nuke_ChinaBarracks",
        "raxCost": 500,
        "supply": "Nuke_ChinaSupplyCenter",
        "supplyCost": 1500,
        "factory": "Nuke_ChinaWarFactory",
        "factoryCost": 2000,
        "airfield": "Nuke_ChinaAirfield",
        "airfieldCost": 1000,
        "strategy": "Nuke_ChinaPropagandaCenter",
        "strategyCost": 2000,
        "altMoney": "Nuke_ChinaInternetCenter",
        "altMoneyCost": 2500,
        "defAA": "Nuke_ChinaGattlingCannon",
        "defAACost": 1200,
        "defSec": "Nuke_ChinaBunker",
        "defSecCost": 400,
        "superweapon": "Nuke_ChinaNuclearMissileLauncher",
        "superweaponCost": 4500,
        "superweaponPower": "Nuke_SuperweaponNeutronMissile",
        "rifle": "Nuke_ChinaInfantryRedguard",
        "rifleCost": 350,
        "rocket": "Nuke_ChinaInfantryTankHunter",
        "rocketCost": 350,
        "mobileAA": "Nuke_ChinaTankGattling",
        "mobileAACost": 800,
        "frontline": "Nuke_ChinaTankBattleMaster",
        "frontlineCost": 800,
        "siege": "Nuke_ChinaVehicleNukeLauncher",
        "siegeCost": 1600,
        "heli": "Nuke_ChinaVehicleHelix",
        "heliCost": 1750,
        "transport": "Nuke_ChinaVehicleHelix",
        "hero": "Nuke_ChinaInfantryBlackLotus",
        "garrisonUnit": "Nuke_ChinaInfantryRedguard",
        "probeStrike": [
            ("Nuke_ChinaInfantryTankHunter", 5, []),
            ("Nuke_ChinaTankGattling", 1, ["Upgrade_ChinaChainGuns"]),
        ],
        "promotions": [
            "nuke:SCIENCE_RedGuardTraining",
            "nuke:SCIENCE_ArtilleryTraining",
            "nuke:Early_SCIENCE_EmergencyRepair1",
            "nuke:SCIENCE_ArtilleryBarrage1",
            "nuke:Nuke_SCIENCE_ChinaCarpetBomb",
            "nuke:SCIENCE_ClusterMines",
            "nuke:SCIENCE_EMPPulse",
        ],
        "upgrades": [
            ("Upgrade_ChinaChainGuns", 1500, "Upgrade_Vehicles", "fac"),
            ("Upgrade_ChinaUraniumShells", 2500, "Upgrade_Vehicles", "sw"),
        ],
    },
    "toxin": {
        "id": 6,
        "key": "toxin",
        "label": "GLA Toxin General",
        "faction": "gla",
        "prefix": "Chem_",
        "builder": "Chem_GLAInfantryWorker",
        "builderCost": 200,
        "power": "",
        "powerCost": 0,
        "rax": "Chem_GLABarracks",
        "raxCost": 500,
        "supply": "Chem_GLASupplyStash",
        "supplyCost": 1500,
        "factory": "Chem_GLAArmsDealer",
        "factoryCost": 2500,
        "airfield": "",
        "airfieldCost": 0,
        "strategy": "Chem_GLAPalace",
        "strategyCost": 2500,
        "altMoney": "Chem_GLABlackMarket",
        "altMoneyCost": 2500,
        "defAA": "Chem_GLAStingerSite",
        "defAACost": 900,
        "defSec": "Chem_GLATunnelNetwork",
        "defSecCost": 800,
        "superweapon": "Chem_GLAScudStorm",
        "superweaponCost": 5000,
        "superweaponPower": "SuperweaponScudStorm",
        "rifle": "Chem_GLAInfantryRebel",
        "rifleCost": 200,
        "rocket": "Chem_GLAInfantryTunnelDefender",
        "rocketCost": 300,
        "mobileAA": "Chem_GLAVehicleQuadCannon",
        "mobileAACost": 750,
        "frontline": "Chem_GLATankScorpion",
        "frontlineCost": 650,
        "siege": "Chem_GLAVehicleRocketBuggy",
        "siegeCost": 1100,
        "radar": "Chem_GLAVehicleRadarVan",
        "radarCost": 550,
        "transport": "GLASneakAttackTunnelNetwork",
        "hero": "Chem_GLAInfantryJarmenKell",
        "garrisonUnit": "Chem_GLAInfantryTunnelDefender",
        "probeStrike": [
            ("Chem_GLAVehicleRocketBuggy", 6, ["Upgrade_GLABuggyAmmo", "Upgrade_GLAAPRockets"]),
            ("Chem_GLAVehicleQuadCannon", 4, ["Upgrade_GLAAPBullets"]),
        ],
        "promotions": [
            "toxin:SCIENCE_MarauderTank",
            "toxin:SCIENCE_TechnicalTraining",
            "toxin:SCIENCE_CashBounty1",
            "toxin:SCIENCE_RebelAmbush1",
            "toxin:SCIENCE_AnthraxBomb",
            "toxin:SCIENCE_SneakAttack",
        ],
        "upgrades": [
            ("Upgrade_GLABuggyAmmo", 1200, "Upgrade_Vehicles", "alt"),
            ("Upgrade_GLAAPRockets", 2000, "Upgrade_Vehicles", "alt"),
            ("Upgrade_GLAAPBullets", 2000, "Upgrade_Vehicles", "alt"),
            ("Upgrade_GLAJunkRepair", 2000, "Upgrade_Vehicles", "alt"),
        ],
    },
    "demolition": {
        "id": 7,
        "key": "demolition",
        "label": "GLA Demolition General",
        "faction": "gla",
        "prefix": "Demo_",
        "builder": "Demo_GLAInfantryWorker",
        "builderCost": 200,
        "power": "",
        "powerCost": 0,
        "rax": "Demo_GLABarracks",
        "raxCost": 500,
        "supply": "Demo_GLASupplyStash",
        "supplyCost": 1500,
        "factory": "Demo_GLAArmsDealer",
        "factoryCost": 2500,
        "airfield": "",
        "airfieldCost": 0,
        "strategy": "Demo_GLAPalace",
        "strategyCost": 2500,
        "altMoney": "Demo_GLABlackMarket",
        "altMoneyCost": 2500,
        "defAA": "Demo_GLAStingerSite",
        "defAACost": 900,
        "defSec": "Demo_GLATunnelNetwork",
        "defSecCost": 800,
        "superweapon": "Demo_GLAScudStorm",
        "superweaponCost": 5000,
        "superweaponPower": "SuperweaponScudStorm",
        "rifle": "Demo_GLAInfantryRebel",
        "rifleCost": 150,
        "rocket": "Demo_GLAInfantryTunnelDefender",
        "rocketCost": 300,
        "mobileAA": "Demo_GLAVehicleQuadCannon",
        "mobileAACost": 750,
        "frontline": "Demo_GLATankScorpion",
        "frontlineCost": 650,
        "siege": "Demo_GLAVehicleRocketBuggy",
        "siegeCost": 1000,
        "radar": "Demo_GLAVehicleRadarVan",
        "radarCost": 500,
        "transport": "GLASneakAttackTunnelNetwork",
        "hero": "Demo_GLAInfantryJarmenKell",
        "garrisonUnit": "Demo_GLAInfantryTunnelDefender",
        "probeStrike": [
            ("Demo_GLAVehicleRocketBuggy", 6, ["Upgrade_GLABuggyAmmo", "Upgrade_GLAAPRockets"]),
            ("Demo_GLAVehicleQuadCannon", 4, ["Upgrade_GLAAPBullets"]),
        ],
        "promotions": [
            "demolition:SCIENCE_MarauderTank",
            "demolition:SCIENCE_TechnicalTraining",
            "demolition:SCIENCE_CashBounty1",
            "demolition:SCIENCE_RebelAmbush1",
            "demolition:SCIENCE_AnthraxBomb",
            "demolition:SCIENCE_SneakAttack",
        ],
        "upgrades": [
            ("Upgrade_GLABuggyAmmo", 1200, "Upgrade_Vehicles", "alt"),
            ("Upgrade_GLAAPRockets", 2000, "Upgrade_Vehicles", "alt"),
            ("Upgrade_GLAAPBullets", 2000, "Upgrade_Vehicles", "alt"),
            ("Upgrade_GLAJunkRepair", 2000, "Upgrade_Vehicles", "alt"),
        ],
    },
    "stealth": {
        "id": 8,
        "key": "stealth",
        "label": "GLA Stealth General",
        "faction": "gla",
        "prefix": "Slth_",
        "builder": "Slth_GLAInfantryWorker",
        "builderCost": 200,
        "power": "",
        "powerCost": 0,
        "rax": "Slth_GLABarracks",
        "raxCost": 500,
        "supply": "Slth_GLASupplyStash",
        "supplyCost": 1500,
        "factory": "Slth_GLAArmsDealer",
        "factoryCost": 2500,
        "airfield": "",
        "airfieldCost": 0,
        "strategy": "Slth_GLAPalace",
        "strategyCost": 2500,
        "altMoney": "Slth_GLABlackMarket",
        "altMoneyCost": 2500,
        "defAA": "Slth_GLAStingerSite",
        "defAACost": 900,
        "defSec": "Slth_GLATunnelNetwork",
        "defSecCost": 800,
        "superweapon": "Slth_GLAScudStorm",
        "superweaponCost": 5000,
        "superweaponPower": "SuperweaponScudStorm",
        "rifle": "Slth_GLAInfantryRebel",
        "rifleCost": 200,
        "rocket": "Slth_GLAInfantryTunnelDefender",
        "rocketCost": 300,
        "mobileAA": "Slth_GLAVehicleQuadCannon",
        "mobileAACost": 700,
        "frontline": "Slth_GLAVehicleTechnical",  # No Scorpion/Marauder/SCUD Launcher
        "frontlineCost": 500,
        "siege": "Slth_GLAVehicleRocketBuggy",
        "siegeCost": 900,
        "radar": "Slth_GLAVehicleRadarVan",
        "radarCost": 500,
        "transport": "GLASneakAttackTunnelNetwork",
        "hero": "Slth_GLAInfantryJarmenKell",
        "garrisonUnit": "Slth_GLAInfantryTunnelDefender",
        "probeStrike": [
            ("Slth_GLAVehicleRocketBuggy", 6, ["Upgrade_GLABuggyAmmo", "Upgrade_GLAAPRockets"]),
            ("Slth_GLAVehicleQuadCannon", 4, ["Upgrade_GLAAPBullets"]),
        ],
        "promotions": [
            "stealth:SCIENCE_TechnicalTraining",
            "stealth:Early_SCIENCE_EmergencyRepair1",
            "stealth:SCIENCE_CashBounty1",
            "stealth:Slth_SCIENCE_GPSScrambler",
            "stealth:SCIENCE_RebelAmbush1",
            "stealth:SCIENCE_AnthraxBomb",
            "stealth:SCIENCE_SneakAttack",
        ],
        "gpsPower": "Slth_SuperweaponGPSScrambler",
        "upgrades": [
            ("Upgrade_GLABuggyAmmo", 1200, "Upgrade_Vehicles", "alt"),
            ("Upgrade_GLAAPRockets", 2000, "Upgrade_Vehicles", "alt"),
            ("Upgrade_GLAAPBullets", 2000, "Upgrade_Vehicles", "alt"),
            ("Upgrade_GLAJunkRepair", 2000, "Upgrade_Vehicles", "alt"),
        ],
    },
}

# Verified 8 Challenge map profiles (coordinates from tools/cluster-editor/public/maps/*.map).
MAP_PROFILES: dict[str, dict[str, Any]] = {
    "air_force": {
        "mapName": "GC_AirGeneral",
        "pStart": (268.0, 456.0),
        "primaryDock": (108.0, 304.0),
        "secondaryDock": (1149.0, 361.0),
        "enemyCenter": (1722.0, 2293.0),
        "waterBarrier": False,
        "breachDropPos": (1178.0, 1058.0),
        "openingStrikeDockHazard": False,
    },
    "laser": {
        "mapName": "GC_LaserGeneral",
        "pStart": (468.0, 283.0),
        "primaryDock": (559.0, 509.0),
        "secondaryDock": (1632.0, 1646.0),
        "enemyCenter": (1383.0, 2018.0),
        "waterBarrier": False,
        "breachDropPos": (1797.0, 873.0),
        "openingStrikeDockHazard": False,
    },
    "superweapon": {
        "mapName": "GC_SuperWeaponsGeneral",
        "pStart": (920.0, 474.0),
        "primaryDock": (657.0, 406.0),
        "secondaryDock": (1500.0, 814.0),
        "enemyCenter": (2031.0, 2390.0),
        "waterBarrier": True,
        "breachDropPos": (1175.0, 1425.0),
        "glaBreachDropPos": (960.0, 1520.0),
        "openingStrikeDockHazard": True,
    },
    "tank": {
        "mapName": "GC_TankGeneral",
        "pStart": (422.0, 433.0),
        "primaryDock": (238.0, 253.0),
        "secondaryDock": (829.0, 680.0),
        "enemyCenter": (3384.0, 2319.0),
        "waterBarrier": False,
        "breachDropPos": (1515.0, 1820.0),
        "openingStrikeDockHazard": False,
    },
    "nuke": {
        "mapName": "GC_NukeGeneral",
        "pStart": (307.0, 320.0),
        "primaryDock": (122.0, 124.0),
        "secondaryDock": (122.0, 965.0),
        "enemyCenter": (1900.0, 2900.0),
        "waterBarrier": False,
        "breachDropPos": (593.0, 2677.0),
        "openingStrikeDockHazard": False,
    },
    "stealth": {
        "mapName": "GC_Stealth",
        "pStart": (2516.0, 579.0),
        "primaryDock": (2695.0, 425.0),
        "secondaryDock": (2620.0, 392.0),
        "enemyCenter": (803.0, 1355.0),
        "waterBarrier": False,
        "breachDropPos": (1883.0, 1317.0),
        "openingStrikeDockHazard": False,
    },
    "toxin": {
        "mapName": "GC_ChemGeneral",
        "pStart": (298.0, 306.0),
        "primaryDock": (127.0, 144.0),
        "secondaryDock": (2286.0, 209.0),
        "enemyCenter": (1445.0, 2261.0),
        "waterBarrier": False,
        "breachDropPos": (593.0, 837.0),
        "openingStrikeDockHazard": False,
    },
    "boss": {
        "mapName": "GC_ChinaBoss",
        "pStart": (349.0, 316.0),
        "primaryDock": (176.0, 551.0),
        "secondaryDock": (1089.0, 1413.0),
        "enemyCenter": (940.0, 3416.0),
        "waterBarrier": False,
        "breachDropPos": (547.0, 1455.0),
        "openingStrikeDockHazard": False,
    },
}


def _resolve_general(spec: str) -> dict[str, Any]:
    idx = fixture._parse_general_index(spec)
    for prof in GENERAL_PROFILES.values():
        if prof["id"] == idx:
            return prof
    raise ValueError(f"Unsupported general spec: {spec!r}")


def _starter_triplet(gen_id: int) -> list[int]:
    """Return 3 starter generals (one per faction) including gen_id."""
    usa = gen_id if 0 <= gen_id <= 2 else 2
    china = gen_id if 3 <= gen_id <= 5 else 3
    gla = gen_id if 6 <= gen_id <= 8 else 8
    return sorted({usa, china, gla})


def _basis_vectors(map_prof: dict[str, Any]) -> tuple[tuple[float, float], tuple[float, float]]:
    """Return (forward, right) unit vectors pointing from pStart toward enemyCenter."""
    px, py = map_prof["pStart"]
    ex, ey = map_prof["enemyCenter"]
    dx, dy = ex - px, ey - py
    dist = math.hypot(dx, dy)
    if dist < 1.0:
        return (1.0, 0.0), (0.0, 1.0)
    fx, fy = dx / dist, dy / dist
    rx, ry = -fy, fx
    return (fx, fy), (rx, ry)


def _cc_offset(map_prof: dict[str, Any], fwd: float, right: float) -> dict[str, Any]:
    (fx, fy), (rx, ry) = _basis_vectors(map_prof)
    return {
        "anchor": "local_cc",
        "dx": round(fx * fwd + rx * right, 1),
        "dy": round(fy * fwd + ry * right, 1),
    }


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}.{threading.get_ident()}")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    for attempt in range(80):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 79:
                raise
            time.sleep(0.005)


def _read_status(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    for attempt in range(5):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (PermissionError, OSError, json.JSONDecodeError):
            if attempt < 4:
                time.sleep(0.005)
    return None


def _map_clusters_v3(map_key: str, profile_obj: dict[str, Any]) -> list[dict[str, Any]]:
    """Build valid Foundry v3 clusters for map_key from testing_catalog."""
    base_clusters = all_testing_clusters()[map_key]
    med_scaling = profile_obj["scaling"]["gameDifficulty"]["medium"]
    weak_by_tier = {
        "easy": ["anti_rifle_infantry"],
        "medium": ["anti_light_vehicle"],
        "hard": ["anti_light_vehicle", "anti_tank"],
    }
    out: list[dict[str, Any]] = []
    for c in base_clusters:
        idx = int(c["clusterIndex"])
        tier = str(c["tier"])
        ck = f"c{idx:02d}"
        wlist = list(weak_by_tier.get(tier, ["anti_light_vehicle"]))
        slot_units: list[dict[str, Any]] = []
        for u in c["units"]:
            ui = int(u["unitIndex"])
            uk = f"u{ui:02d}"
            # Compute deterministic unique AP location ID matching constants.py
            from worlds.generalszh.constants import cluster_runtime_key, cluster_unit_location_id

            slot_units.append(
                {
                    "unitKey": uk,
                    "rootId": f"{ck}.{uk}",
                    "runtimeKey": cluster_runtime_key(map_key, idx, ui),
                    "apLocationId": cluster_unit_location_id(map_key, idx, ui),
                    "defenderTemplate": u["defenderTemplate"],
                    "displayName": u.get("displayName", u["defenderTemplate"]),
                    "upgrades": [],
                    "weaponSetFlags": [],
                }
            )
        out.append(
            {
                "clusterKey": ck,
                "label": c["label"],
                "tier": tier,
                "clusterClass": wlist[0],
                "primaryRequirement": wlist[0],
                "requiredWeaknesses": wlist,
                "yellowRequirement": None,
                "requiredMissionGate": c.get("requiredMissionGate", "none"),
                "center": copy.deepcopy(c["center"]),
                "defendRadius": 375.0,
                "maxChaseRadius": 500.0,
                "tierScaling": copy.deepcopy(med_scaling[tier]),
                "units": slot_units,
            }
        )
    return out


def _map_clusters_v4(
    map_key: str,
    profile_obj: dict[str, Any],
    *,
    target_count: int = 6,
) -> tuple[list[dict[str, Any]], list[str], list[int]]:
    """Build valid Foundry v4 clusters (exact campsPerMission count) and return padded completion keys.

    Extra padding clusters beyond testing_catalog's base camps are returned as
    (padded_runtime_keys, padded_location_ids) so callers can pre-mark them completed in
    Bridge-Inbound.json and keep active map spawns 100% identical to v3 sweeps.
    """
    from worlds.generalszh.constants import cluster_runtime_key, cluster_unit_location_id

    clusters = _map_clusters_v3(map_key, profile_obj)
    if len(clusters) >= target_count:
        return clusters[:target_count], [], []

    med_scaling = profile_obj["scaling"]["gameDifficulty"]["medium"]
    used_indices = {int(c["clusterKey"][1:]) for c in clusters}
    template_cluster = clusters[0]
    pad_template = template_cluster["units"][0]["defenderTemplate"]
    padded_keys: list[str] = []
    padded_locs: list[int] = []
    next_ci = 0
    while len(clusters) < target_count:
        while next_ci in used_indices:
            next_ci += 1
        used_indices.add(next_ci)
        ck = f"c{next_ci:02d}"
        rk = cluster_runtime_key(map_key, next_ci, 1)
        loc_id = cluster_unit_location_id(map_key, next_ci, 1)
        padded_keys.append(rk)
        padded_locs.append(loc_id)
        clusters.append(
            {
                "clusterKey": ck,
                "label": f"{map_key} v4 padding camp {ck}",
                "tier": "easy",
                "clusterClass": "anti_rifle_infantry",
                "primaryRequirement": "anti_rifle_infantry",
                "requiredWeaknesses": ["anti_rifle_infantry"],
                "yellowRequirement": None,
                "requiredMissionGate": "none",
                "center": copy.deepcopy(template_cluster["center"]),
                "defendRadius": 375.0,
                "maxChaseRadius": 500.0,
                "tierScaling": copy.deepcopy(med_scaling["easy"]),
                "units": [
                    {
                        "unitKey": "u01",
                        "rootId": f"{ck}.u01",
                        "runtimeKey": rk,
                        "apLocationId": loc_id,
                        "defenderTemplate": pad_template,
                        "displayName": pad_template,
                        "upgrades": [],
                        "weaponSetFlags": [],
                    }
                ],
            }
        )
    return clusters, padded_keys, padded_locs


def _map_clusters_foundry_pool(
    map_key: str,
    *,
    camps_per_mission: int,
    foundry_seed: int = 0,
) -> list[dict[str, Any]]:
    """Select real non-conflicting camps from the 82-camp Foundry v3 bundle (0 on Boss) via select_camps_v2."""
    bundle = _load_logic_v2_bundle()
    selected_bundle = ap_logic_v2.select_camps_v2(
        bundle,
        int(camps_per_mission),
        rng=random.Random(int(foundry_seed)),
    )
    return [copy.deepcopy(c) for c in selected_bundle.get("camps", []) if c.get("mapKey") == map_key]


def _sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _read_json_file_strict(
    path: Path,
    *,
    is_jsonl: bool = False,
    retry_delay_sec: float = 0.05,
    max_retries: int = 1,
) -> tuple[Any, dict[str, Any]]:
    """Read UTF-8 JSON/JSONL strictly with SHA-256 receipt logging and loud single retry.

    Retries at most `max_retries` times (default: 1) on transient decode/control-char/bit-flip
    errors, logging loudly to stderr and returning exact `retryCount` + `sha256` so hardware
    flips are never silently hidden.
    """
    if not path.is_file():
        return ([] if is_jsonl else {}), {
            "sha256": "",
            "retryCount": 0,
            "ok": True,
            "error": "",
            "lineCount": 0,
        }
    last_error = ""
    last_sha = ""
    retries_used = 0
    for attempt in range(max_retries + 1):
        try:
            raw_bytes = path.read_bytes()
            last_sha = _sha256_bytes(raw_bytes)
            text = raw_bytes.decode("utf-8")
            if is_jsonl:
                rows: list[Any] = []
                for idx, line in enumerate(text.splitlines(), start=1):
                    if not line.strip():
                        continue
                    try:
                        rows.append(fixture.loads_strict_unique_keys(line))
                    except (ValueError, json.JSONDecodeError) as exc:
                        raise ValueError(f"{path.name}:{idx}: {exc}") from exc
                if retries_used > 0:
                    print(
                        f"[JSON-INTEGRITY-RECOVERED] {path}: recovered after {retries_used} retry "
                        f"(sha256={last_sha[:12]})",
                        file=sys.stderr,
                        flush=True,
                    )
                return rows, {
                    "sha256": last_sha,
                    "retryCount": retries_used,
                    "ok": True,
                    "error": "",
                    "lineCount": len(rows),
                }
            parsed = fixture.loads_strict_unique_keys(text)
            if retries_used > 0:
                print(
                    f"[JSON-INTEGRITY-RECOVERED] {path}: recovered after {retries_used} retry "
                    f"(sha256={last_sha[:12]})",
                    file=sys.stderr,
                    flush=True,
                )
            return parsed, {
                "sha256": last_sha,
                "retryCount": retries_used,
                "ok": True,
                "error": "",
                "lineCount": 1,
            }
        except (OSError, UnicodeDecodeError, ValueError, json.JSONDecodeError) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt < max_retries:
                retries_used += 1
                print(
                    f"[JSON-INTEGRITY-RETRY] {path}: {last_error} (attempt {attempt + 1} failed; "
                    f"retrying readback once)",
                    file=sys.stderr,
                    flush=True,
                )
                if retry_delay_sec > 0:
                    time.sleep(retry_delay_sec)
            else:
                print(
                    f"[JSON-INTEGRITY-FAIL] {path}: {last_error} after {retries_used} retry "
                    f"(sha256={last_sha[:12] if last_sha else 'none'})",
                    file=sys.stderr,
                    flush=True,
                )
    return ([] if is_jsonl else {}), {
        "sha256": last_sha,
        "retryCount": retries_used,
        "ok": False,
        "error": last_error,
        "lineCount": 0,
    }


def _short_template_label(template: str) -> str:
    """Shorten verbose engine template names for compact peak-wave summaries."""
    name = str(template)
    for prefix in ("AirF_", "Lazr_", "SupW_", "Tank_", "Infa_", "Nuke_", "Chem_", "Demo_", "Slth_", "Toxin_", "Boss_"):
        if name.startswith(prefix):
            name = name[len(prefix):]
            break
    for tok in ("AmericaInfantry", "AmericaVehicle", "AmericaTank", "AmericaJet",
                "ChinaInfantry", "ChinaVehicle", "ChinaTank", "ChinaJet",
                "GLAInfantry", "GLAVehicle", "GLATank"):
        if name.startswith(tok):
            name = name[len(tok):]
            break
    return name


def _format_peak_wave_cell(peak_cost: int, peak_units: int, top_templates: list[dict[str, Any]]) -> str:
    base = f"${peak_cost:,} ({peak_units}u)"
    if not top_templates:
        return base
    tpl_txt = ", ".join(f"{_short_template_label(str(t['template']))}:{int(t['count'])}" for t in top_templates[:3])
    return f"{base} [{tpl_txt}]"


# Verified free-v3 upgrade receipts from APFreeUpgradeRegistry.h (group -> [(key, apItemId, applicable_generals)]).
FREE_V3_UPGRADE_RECEIPTS: dict[str, list[tuple[str, int, set[int]]]] = {
    "Upgrade_CaptureBuilding": [
        ("capture_building", 270100321, set(range(9))),
    ],
    "Upgrade_Vehicles": [
        ("tow_missiles", 270100307, {0, 1, 2}),
        ("composite_armor", 270100305, {1}),
        ("chain_guns", 270100310, {3, 5}),
        ("black_napalm", 270100309, {3, 4, 5}),
        ("uranium_shells", 270100313, {3}),
        ("nuclear_tanks", 270100311, {3}),
        ("buggy_ammo", 270100303, {6, 7, 8}),
        ("ap_rockets", 270100316, {6, 7, 8}),
        ("ap_bullets", 270100315, {6, 7, 8}),
        ("anthrax_beta", 270100317, {8}),
        ("junk_repair", 270100319, {6, 7, 8}),
        ("scorpion_rockets", 270100320, {6, 7}),
    ],
}

FREE_V3_UPGRADE_BY_KEY: dict[str, tuple[int, set[int]]] = {
    ukey: (uid, set(gens))
    for rows in FREE_V3_UPGRADE_RECEIPTS.values()
    for ukey, uid, gens in rows
}
FREE_V3_UPGRADE_BY_KEY.update({
    "tank_autoloader": (270100300, {3}),
    "battle_drones": (270100302, {0, 1, 2}),
    "flashbangs": (270100306, {0, 1, 2}),
    "scout_drones": (270100326, {0, 1, 2}),
    "overlord_gattling": (270100328, {3, 5}),
})

# Additional v4-only shared free upgrades (require free-v4-shared rosterScopePolicy).
V4_EXTRA_UPGRADE_BY_KEY: dict[str, tuple[int, set[int]]] = {
    "stealth_comanche": (270100330, {0}),
    "anthrax_gamma": (270100331, {6}),
    "demolition_upgrade": (270100332, {7}),
    "helix_nuke_bomb": (270100333, {5}),
    "advanced_control_rods": (270100334, {0, 1, 2}),
    "bunker_busters": (270100335, {0, 1, 2}),
    "chemical_suits": (270100336, {0, 1, 2}),
    "hellfire_drones": (270100337, {0, 1, 2}),
    "supply_lines": (270100340, {0, 1, 2}),
    "helix_bunker": (270100342, {3, 4, 5}),
    "helix_gattling": (270100343, {3, 5}),
    "helix_tower": (270100344, {3, 5}),
    "isotope_stability": (270100345, {5}),
    "tactical_nuke_mig": (270100348, {5}),
    "fortified_structures": (270100352, {6, 7, 8}),
    "worker_shoes": (270100353, {6, 7, 8}),
    "helix_napalm_bomb": (270100354, {3, 4}),
}


def _resolve_upgrade_spec(ukey: str, *, use_v4: bool) -> tuple[str, int, set[int]]:
    """Resolve short or v4-canonical upgrade key into (receipt_group_id, apItemId, applicable_generals)."""
    if ukey in FREE_V3_UPGRADE_BY_KEY:
        uid, gens = FREE_V3_UPGRADE_BY_KEY[ukey]
        if not use_v4:
            return ukey, uid, set(gens)
        row = _V4_SHARED_UPGRADES_BY_ID.get(uid)
        if row is None:
            raise ValueError(f"Upgrade {ukey!r} (id={uid}) missing from v4 shared catalog")
        return f"{row['key']}.level1", uid, set(_V4_SHARED_GENS_BY_ID.get(uid, gens))
    if ukey in V4_EXTRA_UPGRADE_BY_KEY:
        uid, gens = V4_EXTRA_UPGRADE_BY_KEY[ukey]
        row = _V4_SHARED_UPGRADES_BY_ID.get(uid)
        if row is None:
            raise ValueError(f"v4 upgrade {ukey!r} (id={uid}) missing from v4 shared catalog")
        return f"{row['key']}.level1", uid, set(_V4_SHARED_GENS_BY_ID.get(uid, gens))
    # Also accept direct canonical v4 keys (research.shared.all.<Family>.level1).
    for uid, row in _V4_SHARED_UPGRADES_BY_ID.items():
        if ukey == f"{row['key']}.level1" or ukey == row["key"]:
            return f"{row['key']}.level1", uid, set(_V4_SHARED_GENS_BY_ID.get(uid, set()))
    raise ValueError(f"Unknown free upgrade key: {ukey!r}")


def _hold_economy_credit_for_kit(
    map_key: str,
    *,
    supply_yield_copies: int = 0,
    has_free_capture: bool = False,
    supply_reserve_copies: int = 0,
    has_supply_lines: bool = False,
    has_worker_shoes: bool = False,
    faction: str = "",
    stage: str = "hold",
) -> int:
    """Compute bounded Hold/Win economy substitute credit directly from ap_logic_v2 constants."""
    if stage == "opening":
        return 0
    credit = 0
    if map_key != "superweapon":
        if supply_yield_copies > 0:
            credit += min(
                int(ap_logic_v2.SUPPLY_YIELD_HOLD_CREDIT_MAX),
                int(supply_yield_copies) * int(ap_logic_v2.SUPPLY_YIELD_HOLD_CREDIT_PER_COPY),
            )
        if has_free_capture and int(ap_logic_v2.PLAYER_SIDE_OIL_COUNTS.get(map_key, 0)) >= 2:
            credit += int(ap_logic_v2.FREE_CAPTURE_OIL_HOLD_CREDIT)
        fac = faction.lower()
        if has_supply_lines and fac == "usa":
            credit += int(ap_logic_v2.SUPPLY_LINES_HOLD_CREDIT)
        elif has_worker_shoes and fac == "gla":
            credit += int(ap_logic_v2.WORKER_SHOES_HOLD_CREDIT)
    if (stage == "win" or map_key == "boss") and supply_reserve_copies > 0:
        credit += min(
            int(ap_logic_v2.SUPPLY_RESERVE_WIN_CREDIT_MAX),
            int(supply_reserve_copies) * int(ap_logic_v2.SUPPLY_RESERVE_WIN_CREDIT_PER_COPY),
        )
    return min(int(ap_logic_v2.HOLD_ECONOMY_CREDIT_CAP), credit)


def build_bridge_payloads(
    *,
    gen_prof: dict[str, Any],
    map_key: str,
    seed_id: str,
    nonce: str,
    unlocked_groups: list[str],
    promotion_mode: str = "earned",
    grant_promotions: list[str] | None = None,
    starting_cash_bonus: int = 0,
    initial_cash: int | None = None,
    supply_yield_copies: int = 0,
    supply_reserve_copies: int = 0,
    discount_copies: int = 0,
    capture_copies: int = 0,
    reinforcement_keys: list[str] | None = None,
    free_upgrade_keys: list[str] | None = None,
    extra_free_upgrade_keys: list[str] | None = None,
    force_v3_free_upgrades: bool = False,
    foundry_camps_per_mission: int = 0,
    foundry_seed: int = 0,
) -> tuple[dict[str, Any], dict[str, Any]]:
    gen_id = int(gen_prof["id"])
    has_supply_econ = (supply_yield_copies > 0) or (supply_reserve_copies > 0)
    has_unit_support = (discount_copies > 0) or (capture_copies > 0)
    reinf_keys = [k.strip() for k in (reinforcement_keys or []) if k.strip()]
    has_reinf = bool(reinf_keys)
    explicit_free_upgs = [k.strip() for k in (free_upgrade_keys or []) if k.strip()]
    has_explicit_free_upgs = bool(explicit_free_upgs)
    extra_free_upgs = [k.strip() for k in (extra_free_upgrade_keys or []) if k.strip()]
    use_v4_upgrades = any(
        k not in FREE_V3_UPGRADE_BY_KEY for k in (*explicit_free_upgs, *extra_free_upgs)
    )
    use_foundry_pool = int(foundry_camps_per_mission) > 0
    use_v3 = (
        (promotion_mode == "shuffled_optional")
        or (initial_cash is not None)
        or has_supply_econ
        or has_unit_support
        or has_reinf
        or has_explicit_free_upgs
        or bool(extra_free_upgs)
        or bool(force_v3_free_upgrades)
        or use_v4_upgrades
        or use_foundry_pool
    )
    money_policy: dict[str, Any] | None = None
    work_policy: dict[str, Any] | None = None
    supply_policy: dict[str, Any] | None = None
    support_policy: dict[str, Any] | None = None
    reinf_policy: dict[str, Any] | None = None
    v4_padded_checks: list[str] = []
    v4_padded_locs: list[int] = []

    if use_v3:
        starters = _starter_triplet(gen_id)
        profile_hash, profile_obj = fixture._load_compiled_foundry_combat_profile()
        slot_payload = build_slot_data_shell(
            seed_id=seed_id,
            slot_name="FixturePlayer",
            session_nonce=nonce,
            unlock_preset="default",
        )
        slot_payload["version"] = 3
        slot_payload["sourceHash"] = hashlib.sha256(profile_hash.encode("utf-8")).hexdigest()
        slot_payload["combatProfileHash"] = profile_hash
        slot_payload["combatProfile"] = profile_obj
        slot_payload["candidateOnly"] = True
        slot_payload["starterGenerals"] = starters
        promo_schema = 2 if promotion_mode == "shuffled_optional" else 1
        slot_payload["promotionPolicy"] = {"schemaVersion": promo_schema, "mode": promotion_mode}
        if use_v4_upgrades:
            cat_hash = str(ap_roster_catalog.CATALOG["catalogHash"])
            cpm = int(foundry_camps_per_mission) if use_foundry_pool else 6
            slot_payload["rosterScopePolicy"] = {
                "schemaVersion": 1,
                "roster": "one_per_faction",
                "units": "grouped",
                "upgrades": "shared",
                "campsPerMission": cpm,
                "catalogHash": cat_hash,
            }
            slot_payload["upgradePolicy"] = {
                "schemaVersion": 4,
                "delivery": "free",
                "scope": "shared",
                "catalogHash": cat_hash,
            }
            for mk in ALL_MAP_KEYS:
                if use_foundry_pool:
                    slot_payload["maps"][mk]["clusters"] = _map_clusters_foundry_pool(
                        mk, camps_per_mission=cpm, foundry_seed=foundry_seed
                    )
                else:
                    mk_clusters, pad_keys, pad_locs = _map_clusters_v4(mk, profile_obj, target_count=6)
                    slot_payload["maps"][mk]["clusters"] = mk_clusters
                    if mk == map_key:
                        v4_padded_checks = pad_keys
                        v4_padded_locs = pad_locs
        else:
            slot_payload["upgradePolicy"] = {"schemaVersion": 3, "delivery": "free"}
            if use_foundry_pool:
                for mk in ALL_MAP_KEYS:
                    slot_payload["maps"][mk]["clusters"] = _map_clusters_foundry_pool(
                        mk, camps_per_mission=int(foundry_camps_per_mission), foundry_seed=foundry_seed
                    )
            else:
                slot_payload["maps"][map_key]["clusters"] = _map_clusters_v3(map_key, profile_obj)
        if initial_cash is not None:
            ic = int(initial_cash)
            money_policy = {
                "schemaVersion": 2,
                "step": 500,
                "cap": 6000,
                "initialCash": ic,
                "rewardsEnabled": False,
                "id": f"starting-money-v2:500:6000:{ic}:0",
            }
            slot_payload["startingMoneyPolicy"] = money_policy
            slot_payload["logicModel"] = "generalszh-foundry-shared-cash-v1"
        else:
            if promotion_mode == "shuffled_optional":
                slot_payload["logicModel"] = "generalszh-foundry-optional-promotions-v1"
            elif promotion_mode == "shuffled":
                slot_payload["logicModel"] = "generalszh-foundry-free-upgrades-promotions-v3"
            else:
                slot_payload["logicModel"] = "generalszh-foundry-free-upgrades-v3"
        if has_unit_support or has_supply_econ:
            work_policy = {
                "schemaVersion": 1,
                "production": {"enabled": False, "step": 25, "cap": 100},
                "repairs": {"enabled": False, "step": 10, "cap": 50},
                "id": "work-rewards-v1:production:0:25:100:repairs:0:10:50",
            }
            slot_payload["workRewardPolicy"] = work_policy
            support_policy = {
                "schemaVersion": 1,
                "infantry_discount": {"enabled": True, "step": 5, "cap": 10},
                "vehicle_discount": {"enabled": True, "step": 5, "cap": 10},
                "aircraft_discount": {"enabled": True, "step": 5, "cap": 10},
                "capture": {"enabled": True, "step": 5, "cap": 20},
                "id": "unit-support-v1:infantry_discount:1:5:10:vehicle_discount:1:5:10:aircraft_discount:1:5:10:capture:1:5:20",
            }
            slot_payload["unitSupportPolicy"] = support_policy
            if not has_supply_econ and initial_cash is None:
                slot_payload["logicModel"] = "generalszh-foundry-unit-support-v1"
        if use_v4_upgrades:
            slot_payload["logicModel"] = "generalszh-foundry-roster-scope-v1"
        if has_reinf:
            reinf_policy = ap_reinforcements.policy(starters, budget=0)
            slot_payload["reinforcementPolicy"] = reinf_policy
            if not has_supply_econ:
                slot_payload["logicModel"] = "generalszh-foundry-starting-reinforcements-v1"
        if has_supply_econ:
            supply_policy = {
                "schemaVersion": 2,
                "id": "supply-economy-v2:5:30:40:80",
                "yieldStepPercent": 5,
                "yieldCapPercent": 30,
                "reserveBoxes": 40,
                "reserveCapBoxes": 80,
            }
            slot_payload["supplyEconomyPolicy"] = supply_policy
            slot_payload["logicModel"] = "generalszh-foundry-supply-economy-v2"
    else:
        starters = [gen_id]
        slot_payload = build_testing_slot_data(
            seed_id=seed_id,
            slot_name="FixturePlayer",
            session_nonce=nonce,
            unlock_preset="default",
            starter_generals=(gen_id,),
        )

    raw_slot_bytes = canonical_slot_data_json(slot_payload).encode("utf-8")
    slot_hash = "sha256:" + hashlib.sha256(raw_slot_bytes).hexdigest()

    received_items: list[dict[str, Any]] = []
    seq = 0
    for gid in unlocked_groups:
        seq += 1
        received_items.append({"sequence": seq, "kind": "unlock_group", "groupId": gid})
    if use_v3:
        seen_upg_keys: set[str] = set()
        if has_explicit_free_upgs:
            # Explicit free upgrade list isolates individual transformative upgrades
            # without auto-expanding unrelated Upgrade_Vehicles entries.
            for ukey in explicit_free_upgs:
                rec_gid, u_item_id, gens = _resolve_upgrade_spec(ukey, use_v4=use_v4_upgrades)
                if gen_id in gens and rec_gid not in seen_upg_keys:
                    seen_upg_keys.add(rec_gid)
                    seq += 1
                    received_items.append(
                        {"sequence": seq, "kind": "grant_upgrade", "groupId": rec_gid, "apItemId": u_item_id}
                    )
        else:
            for gid in unlocked_groups:
                for ukey, _, _ in FREE_V3_UPGRADE_RECEIPTS.get(gid, []):
                    rec_gid, u_item_id, gens = _resolve_upgrade_spec(ukey, use_v4=use_v4_upgrades)
                    if gen_id in gens and rec_gid not in seen_upg_keys:
                        seen_upg_keys.add(rec_gid)
                        seq += 1
                        received_items.append(
                            {"sequence": seq, "kind": "grant_upgrade", "groupId": rec_gid, "apItemId": u_item_id}
                        )
        for ukey in extra_free_upgs:
            rec_gid, u_item_id, gens = _resolve_upgrade_spec(ukey, use_v4=use_v4_upgrades)
            if gen_id in gens and rec_gid not in seen_upg_keys:
                seen_upg_keys.add(rec_gid)
                seq += 1
                received_items.append(
                    {"sequence": seq, "kind": "grant_upgrade", "groupId": rec_gid, "apItemId": u_item_id}
                )
    for pkey in (grant_promotions or []):
        seq += 1
        rec: dict[str, Any] = {"sequence": seq, "kind": "grant_promotion", "groupId": pkey}
        if pkey in PROMO_ITEM_IDS:
            rec["apItemId"] = PROMO_ITEM_IDS[pkey]
        received_items.append(rec)
    for _ in range(max(0, min(6, int(supply_yield_copies)))):
        seq += 1
        received_items.append({"sequence": seq, "kind": "grant_supply", "groupId": "supply_yield", "apItemId": 270100407})
    for _ in range(max(0, min(2, int(supply_reserve_copies)))):
        seq += 1
        received_items.append({"sequence": seq, "kind": "grant_supply", "groupId": "supply_reserve", "apItemId": 270100408})
    for _ in range(max(0, min(2, int(discount_copies)))):
        for ukey, uid in (
            ("infantry_discount", 270100401),
            ("vehicle_discount", 270100402),
            ("aircraft_discount", 270100403),
        ):
            seq += 1
            received_items.append({"sequence": seq, "kind": "grant_support", "groupId": ukey, "apItemId": uid})
    for _ in range(max(0, min(4, int(capture_copies)))):
        seq += 1
        received_items.append({"sequence": seq, "kind": "grant_support", "groupId": "capture", "apItemId": 270100404})
    if has_reinf:
        for rk in reinf_keys:
            row = ap_reinforcements.BY_KEY.get(rk)
            if row is None:
                raise ValueError(f"Unknown reinforcement key: {rk!r}")
            seq += 1
            received_items.append(
                {"sequence": seq, "kind": "grant_reinforcement", "groupId": rk, "apItemId": int(row["id"])}
            )

    eff_cash_bonus = 0 if money_policy is not None else int(starting_cash_bonus)
    inbound_payload: dict[str, Any] = {
        "bridgeVersion": 1,
        "seedId": seed_id,
        "slotName": "FixturePlayer",
        "sessionNonce": nonce,
        "slotDataVersion": int(slot_payload["version"]),
        "slotDataPath": "Seed-Slot-Data.json",
        "slotDataHash": slot_hash,
        "unlockedUnits": [],
        "unlockedBuildings": [],
        "unlockedGroupIds": list(unlocked_groups),
        "completedChecks": list(v4_padded_checks),
        "unlockedGenerals": list(starters),
        "startingGenerals": list(starters),
        "seedStarterGenerals": list(starters),
        "completedLocations": list(v4_padded_locs),
        "capturedBuildingState": [],
        "supplyPileState": [],
        "sessionOptions": {
            "startingCashBonus": eff_cash_bonus,
            "productionMultiplier": 1.0,
            "disableZoomLimit": False,
            "starterGenerals": list(starters),
        },
        "receivedItems": received_items,
    }
    if use_v3:
        inbound_payload["promotionMode"] = promotion_mode
        inbound_payload["upgradeMode"] = "free-v4-shared" if use_v4_upgrades else "free-v3"
    if money_policy is not None:
        inbound_payload["startingMoneyPolicy"] = copy.deepcopy(money_policy)
    if work_policy is not None:
        inbound_payload["workRewardPolicy"] = copy.deepcopy(work_policy)
    if support_policy is not None:
        inbound_payload["unitSupportPolicy"] = copy.deepcopy(support_policy)
    if supply_policy is not None:
        inbound_payload["supplyEconomyPolicy"] = copy.deepcopy(supply_policy)
    if reinf_policy is not None:
        inbound_payload["reinforcementPolicy"] = copy.deepcopy(reinf_policy)
    if map_key == "boss":
        inbound_payload["receivedVictoryMedals"] = list(ALL_VICTORY_MEDALS)
    return slot_payload, inbound_payload


def _ap_hold_exact_groups(gen_prof: dict[str, Any], map_key: str) -> list[str]:
    """Return the exact capability groups ap_logic_v2.py requires for Hold on (gen_prof, map_key)."""
    faction = gen_prof["faction"]
    groups = [
        "Shared_BaseDefenses",
        "Shared_WarFactoriesArmsDealers",
        "Shared_MachineGunVehicles",
        "Shared_InfantryVehicles",
        "Shared_Tanks",
        "Shared_RocketInfantry",
        "Upgrade_CaptureBuilding",
        "Upgrade_Vehicles",
    ]
    if faction == "usa":
        groups.append("Shared_MiscVehicles")
        # USA Avenger / Strategy Center unlocks + reliable Hold tools
        groups.append("Shared_StrategyBuildings")
    if map_key in ("air_force", "laser", "stealth", "toxin", "boss"):
        groups.append("Upgrade_Radar")
    if map_key in ("superweapon", "boss"):
        groups.append("Shared_AltMoneyBuildings")
        if faction in ("usa", "gla"):
            groups.append("Shared_StrategyBuildings")
        elif faction == "china":
            groups.append("Shared_MiscInfantry")
    return list(dict.fromkeys(groups))


def _ap_hold_mobile_exact_groups(gen_prof: dict[str, Any], map_key: str) -> tuple[list[str], str | None]:
    """Return turret-less mobile Hold groups satisfying ap_logic_v2 Hold without Shared_BaseDefenses.

    Returns (groups, fallback_reason). Only China on superweapon/boss requires Shared_BaseDefenses
    because ChinaPropagandaCenter (SecondaryIncome prereq) lives inside Shared_BaseDefenses.
    """
    faction = gen_prof["faction"]
    gen_key = gen_prof["key"]
    fallback_reason: str | None = None
    groups = [
        "Shared_WarFactoriesArmsDealers",
        "Shared_MachineGunVehicles",
        "Shared_InfantryVehicles",
        "Shared_Tanks",
        "Shared_RocketInfantry",
        "Upgrade_CaptureBuilding",
        "Upgrade_Vehicles",
    ]
    if faction == "usa":
        # USA Avenger / Strategy Center + Scout Drones (via extraFreeUpgradeKeys) satisfy mobile AA & BaseDetect.
        groups.extend(["Shared_MiscVehicles", "Shared_StrategyBuildings"])
    elif faction == "gla":
        # GLA RadarVan (Shared_MiscVehicles) supplies BaseDetect; Stealth needs Palace (Battle Bus) for AntiArmor_Hold/AntiHeavyArmor.
        groups.append("Shared_MiscVehicles")
        if gen_key == "stealth":
            groups.append("Shared_StrategyBuildings")
    if map_key in ("air_force", "laser", "stealth", "toxin", "boss"):
        groups.append("Upgrade_Radar")
    if map_key in ("superweapon", "boss"):
        groups.append("Shared_AltMoneyBuildings")
        if faction in ("usa", "gla"):
            groups.append("Shared_StrategyBuildings")
        elif faction == "china":
            groups.extend(["Shared_BaseDefenses", "Shared_MiscInfantry"])
            fallback_reason = "China SecondaryIncome requires ChinaPropagandaCenter (Shared_BaseDefenses)"
    return list(dict.fromkeys(groups)), fallback_reason


_LOGIC_V2_BUNDLE_CACHE: dict[str, Any] | None = None


def _load_logic_v2_bundle() -> dict[str, Any]:
    """Load verified unitBuildRules bundle for ap_logic_v2.explain_mission() self-contained inside repo."""
    global _LOGIC_V2_BUNDLE_CACHE
    if _LOGIC_V2_BUNDLE_CACHE is not None:
        return _LOGIC_V2_BUNDLE_CACHE
    for cand in (
        REPO_ROOT / "build" / "archipelago" / "v2-8map-candidate-20261205" / "foundry-content-v2-8maps.json",
        REPO_ROOT / "vendor" / "archipelago" / "overlay" / "worlds" / "generalszh" / "data" / "foundry-content.json",
    ):
        if cand.is_file():
            _LOGIC_V2_BUNDLE_CACHE = json.loads(cand.read_text(encoding="utf-8"))
            return _LOGIC_V2_BUNDLE_CACHE
    cs_path = REPO_ROOT / "tools" / "bridge" / "GeneralsAPBridge" / "LogicV2Catalog.g.cs"
    if not cs_path.is_file():
        raise FileNotFoundError(f"No foundry bundle or LogicV2Catalog.g.cs found under {REPO_ROOT}")
    cs_text = cs_path.read_text(encoding="utf-8")
    hash_m = re.search(r'Hash\s*=\s*"([^"]+)"', cs_text)
    source_hash = hash_m.group(1) if hash_m else "logic-v2-catalog-cs"
    b64_part = cs_text.split("GzipBase64 =", 1)[1].split(";", 1)[0]
    b64_raw = "".join(re.findall(r'"([A-Za-z0-9+/=]+)"', b64_part))
    cat = json.loads(gzip.decompress(base64.b64decode(b64_raw)).decode("utf-8"))
    rules = [
        {
            "faction": u["faction"],
            "displayName": u["displayName"],
            "sourceUnlockGroupIds": list(u["sourceUnlockGroupIds"]),
            "allRequiredItemIds": list(u["allRequiredItemIds"]),
            "sourceBuildFacts": {
                "status": "verified",
                "engineLabel": u["engineLabel"],
                "alwaysUnlocked": bool(u["alwaysUnlocked"]),
                "startingItemIds": list(u["startingItemIds"]),
                "paths": [
                    {"general": p["generalKey"], "requirements": p["requirements"]}
                    for p in u["paths"]
                ],
            },
        }
        for u in cat["units"]
    ]
    _LOGIC_V2_BUNDLE_CACHE = {
        "sourceHash": source_hash,
        "authoredSource": {"unitBuildRules": rules},
    }
    return _LOGIC_V2_BUNDLE_CACHE


class _SweepLogicState:
    def __init__(self, items: list[str]):
        self._counts: dict[str, int] = {}
        for item in items:
            self._counts[item] = self._counts.get(item, 0) + 1

    def has(self, item: str, player: int = 1) -> bool:
        return self._counts.get(item, 0) > 0

    def has_all(self, items: Any, player: int = 1) -> bool:
        return all(self._counts.get(i, 0) > 0 for i in items)

    def count(self, item: str, player: int = 1) -> int:
        return self._counts.get(item, 0)


class _SweepLogicWorld:
    uses_foundry = True
    uses_ap_logic_v2 = True

    def __init__(
        self,
        *,
        initial_cash: int,
        promotion_mode: str = "earned",
        comfort: str = "standard",
        supply_economy_enabled: bool = False,
    ):
        self.player = 1
        promo_map = {"earned": 0, "shuffled": 1, "shuffled_optional": 2}
        comfort_map = {"standard": 0, "tight": 1, "comfortable": 2}
        self.options = types.SimpleNamespace(
            content_mode=types.SimpleNamespace(value=4),
            logic_comfort=types.SimpleNamespace(value=comfort_map.get(comfort, 0)),
            reward_mode=types.SimpleNamespace(value=1),
            general_promotions=types.SimpleNamespace(value=promo_map.get(promotion_mode, 0)),
            initial_cash=types.SimpleNamespace(value=initial_cash),
            unit_unlock_mode=types.SimpleNamespace(value=0),
            general_roster=types.SimpleNamespace(value=0),
            upgrade_unlock_mode=types.SimpleNamespace(value=0),
            camps_per_mission=types.SimpleNamespace(value=0),
            starting_reinforcements=types.SimpleNamespace(value=0),
            trap_percent=types.SimpleNamespace(value=0),
        )
        self._reward_configuration_locked = False
        self._locked_reward_policy = None

    def scope_policy(self) -> None:
        return None


def _evaluate_run_logic_v2(
    *,
    general_key: str,
    map_key: str,
    mode: str,
    groups: list[str],
    granted_upgrade_keys: list[str],
    grant_promotions: list[str],
    promotion_mode: str,
    cash_mode: str,
    configured_initial_cash: int | None,
    supply_yield_copies: int,
    supply_reserve_copies: int,
    outcome: str,
    is_victory: bool,
    comfort: str = "standard",
) -> dict[str, Any]:
    """Evaluate ap_logic_v2.explain_mission() for a run and score its confusion-matrix cell."""
    if general_key not in AP_GENERAL_ROUTES or map_key not in MAP_PROFILES:
        return {
            "logicLegal": False,
            "logicTargetStage": "none",
            "logicExpectedOpening": None,
            "logicExpectedHold": None,
            "logicExpectedWin": None,
            "logicHoldEconomyCredit": 0,
            "logicMissing": {},
            "logicVerdictClass": "N/A (unknown)",
        }

    bundle = _load_logic_v2_bundle()
    route = APRoute(*AP_GENERAL_ROUTES[general_key])
    items: list[str] = []
    for gid in groups:
        binding = ap_item_groups.ITEM_BINDINGS.get(gid)
        if binding is not None:
            items.append(str(binding[0]))
    for ukey in granted_upgrade_keys:
        uname = FREE_UPGRADE_ITEM_NAMES.get(ukey)
        if uname:
            items.append(uname)
    for pkey in grant_promotions:
        pname = PROMO_ITEM_NAMES.get(pkey)
        if pname:
            items.append(pname)
    if supply_yield_copies > 0:
        items.extend([AP_REWARD_ITEMS["supply_yield"][0]] * int(supply_yield_copies))
    if supply_reserve_copies > 0:
        items.extend([AP_REWARD_ITEMS["supply_reserve"][0]] * int(supply_reserve_copies))

    eff_cash = -1 if cash_mode == "retail" or configured_initial_cash is None else int(configured_initial_cash)
    has_sy = (supply_yield_copies > 0) or (supply_reserve_copies > 0)
    world = _SweepLogicWorld(
        initial_cash=eff_cash,
        promotion_mode=promotion_mode,
        comfort=comfort,
        supply_economy_enabled=has_sy,
    )
    info = ap_logic_v2.explain_mission(world, bundle, map_key, route, _SweepLogicState(items))
    legal = bool(info.get("legal", False))
    exp_open = bool(info.get("opening", False))
    exp_hold = bool(info.get("hold", False))
    exp_win = bool(info.get("win", False))

    if mode in ("smoke", "breach_probe", "breach_probe_sw"):
        stage = "none"
        verdict = "N/A (non-macro)"
    elif not legal:
        stage = "win" if mode in ("win_no_sw", "win_full", "win_sw") else "hold"
        verdict = "N/A (mirror)"
    else:
        if mode in ("win_no_sw", "win_full", "win_sw"):
            stage = "win"
            expected = exp_win
            actual = bool(is_victory)
        else:
            stage = "hold"
            expected = exp_hold
            actual = bool(outcome == "HELD_HORIZON" or is_victory)
        if expected and actual:
            verdict = "TRUE_POSITIVE"
        elif (not expected) and (not actual):
            verdict = "TRUE_NEGATIVE"
        elif expected and (not actual):
            verdict = "LOGIC_FALSE_POSITIVE"
        else:
            verdict = "LOGIC_FALSE_NEGATIVE"

    return {
        "logicLegal": legal,
        "logicTargetStage": stage,
        "logicExpectedOpening": exp_open,
        "logicExpectedHold": exp_hold,
        "logicExpectedWin": exp_win,
        "logicHoldEconomyCredit": int(info.get("holdEconomyCredit", 0)),
        "logicMissing": dict(info.get("missing") or {}),
        "logicVerdictClass": verdict,
    }


def _tally_confusion_matrix(rows: list[dict[str, Any]]) -> dict[str, int]:
    counts = {
        "TRUE_POSITIVE": 0,
        "TRUE_NEGATIVE": 0,
        "LOGIC_FALSE_POSITIVE": 0,
        "LOGIC_FALSE_NEGATIVE": 0,
        "NA": 0,
    }
    for r in rows:
        vc = str(r.get("logicVerdictClass") or "")
        if vc in counts:
            counts[vc] += 1
        else:
            counts["NA"] += 1
    return counts


def _kit_defs(
    gen_prof: dict[str, Any],
    horizon_override: int | None = None,
    horizon_hold: int = 27000,
    horizon_win: int = 54000,
) -> list[dict[str, Any]]:
    faction = gen_prof["faction"]
    hold_h = horizon_override if horizon_override is not None else int(horizon_hold)
    win_h = horizon_override if horizon_override is not None else int(horizon_win)

    base_hold = [
        "Shared_BaseDefenses",
        "Shared_WarFactoriesArmsDealers",
        "Shared_MachineGunVehicles",
        "Shared_InfantryVehicles",
    ]
    if faction == "usa":
        base_hold += ["Shared_MiscVehicles", "Shared_Tanks"]
    elif faction == "china":
        base_hold += ["Shared_Tanks"]
    elif faction == "gla":
        base_hold += ["Shared_Tanks"]

    win_groups = list(dict.fromkeys(base_hold + [
        "Shared_RocketInfantry",
        "Shared_MiscInfantry",
        "Shared_Artillery",
        "Shared_StrategyBuildings",
        "Shared_AltMoneyBuildings",
        "Upgrade_CaptureBuilding",
        "Upgrade_Vehicles",
        "Upgrade_Radar",
    ]))
    if faction in ("usa", "china"):
        win_groups = list(dict.fromkeys(win_groups + ["Shared_AirFields", "Shared_ComanchesHelixes", "Shared_PlaneTypeAircraft"]))

    win_sw_groups = list(dict.fromkeys(win_groups + ["Shared_Superweapons"]))
    promos = list(gen_prof.get("promotions", []))

    return [
        {
            "id": "00_default_catalog_smoke",
            "desc": "Default v2 catalog spawn smoke (verifies dry-land cluster spawn with windows=0).",
            "kind": "smoke",
            "groups": [],
            "horizon": 300,
            "mode": "smoke",
        },
        {
            "id": "01_baseline_always_unlocked",
            "desc": "Always-unlocked baseline only.",
            "kind": "macro",
            "groups": [],
            "horizon": hold_h,
            "mode": "baseline",
        },
        {
            "id": "02_hold_base_defenses",
            "desc": "Early Hold kit: BaseDefenses only.",
            "kind": "macro",
            "groups": ["Shared_BaseDefenses"],
            "horizon": hold_h,
            "mode": "def_only",
        },
        {
            "id": "03_hold_defenses_rpg",
            "desc": "Early Hold kit: BaseDefenses + RocketInfantry.",
            "kind": "macro",
            "groups": ["Shared_BaseDefenses", "Shared_RocketInfantry"],
            "horizon": hold_h,
            "mode": "def_rpg",
        },
        {
            "id": "04_hold_mobile_aa",
            "desc": "Early Hold kit (no static defenses): Factory + Mobile AA / InfantryVehicles.",
            "kind": "macro",
            "groups": [g for g in base_hold if g != "Shared_BaseDefenses"],
            "horizon": hold_h,
            "mode": "mobile_only",
        },
        {
            "id": "04b_ap_hold_mobile_exact",
            "desc": "Exact ap_logic_v2.py turret-less mobile Hold kit (no Shared_BaseDefenses unless China SecondaryIncome mandates Propaganda Center).",
            "kind": "macro",
            "groups": list(dict.fromkeys([g for g in base_hold if g != "Shared_BaseDefenses"] + ["Shared_RocketInfantry", "Upgrade_CaptureBuilding", "Upgrade_Vehicles"])),
            "horizon": hold_h,
            "mode": "mobile_only",
            "dynamicMobileHoldGroups": True,
            "forceV3FreeUpgrades": True,
            "extraFreeUpgradeKeys": ["scout_drones"] if faction == "usa" else [],
            "optInOnly": True,
        },
        {
            "id": "05_hold_combined",
            "desc": "Combined Hold kit: Defenses + Factory + Mobile AA / Frontline.",
            "kind": "macro",
            "groups": base_hold,
            "horizon": hold_h,
            "mode": "hold_combined",
        },
        {
            "id": "06_hold_tech",
            "desc": "Hold + Tech/Misc kit: Defenses + Factory + Mobile AA + MiscInfantry + Strategy.",
            "kind": "macro",
            "groups": list(dict.fromkeys(base_hold + ["Shared_MiscInfantry", "Shared_StrategyBuildings", "Upgrade_CaptureBuilding"])),
            "horizon": hold_h,
            "mode": "hold_tech",
        },
        {
            "id": "06b_ap_hold_exact",
            "desc": "Exact ap_logic_v2.py Hold kit (+RocketInfantry, Free Upgrades, Radar/SecondaryIncome where required).",
            "kind": "macro",
            "groups": list(dict.fromkeys(base_hold + ["Shared_RocketInfantry", "Upgrade_CaptureBuilding", "Upgrade_Vehicles"])),
            "horizon": hold_h,
            "mode": "hold_tech",
            "dynamicHoldGroups": True,
            "forceV3FreeUpgrades": True,
            "optInOnly": True,
        },
        {
            "id": "06c_ap_hold_exact_eco",
            "desc": "Exact ap_logic_v2.py Hold kit with bounded economy credits (Supply Income + free Capture Building deducted from Hold floor).",
            "kind": "macro",
            "groups": list(dict.fromkeys(base_hold + ["Shared_RocketInfantry", "Upgrade_CaptureBuilding", "Upgrade_Vehicles"])),
            "horizon": hold_h,
            "mode": "hold_tech",
            "dynamicHoldGroups": True,
            "forceV3FreeUpgrades": True,
            "applyHoldEconomyCredit": True,
            "defaultSupplyYieldCopies": 4,
            "optInOnly": True,
        },
        {
            "id": "07_win_siege_no_sw",
            "desc": "Full Ground/Eco Siege without Superweapon.",
            "kind": "macro",
            "groups": win_groups,
            "horizon": win_h,
            "mode": "win_no_sw",
        },
        {
            "id": "08_win_full_v3",
            "desc": "Full Win/Siege (v3 shuffled_optional with transport/promotions).",
            "kind": "macro",
            "groups": win_groups,
            "promotionMode": "shuffled_optional",
            "grantPromotions": promos,
            "horizon": win_h,
            "mode": "win_full",
        },
        {
            "id": "09_win_superweapon_v3",
            "desc": "Full Late-Game Win with Superweapon (v3 shuffled_optional).",
            "kind": "macro",
            "groups": win_sw_groups,
            "promotionMode": "shuffled_optional",
            "grantPromotions": promos,
            "horizon": win_h,
            "mode": "win_sw",
        },
        {
            "id": "08b_breach_probe",
            "desc": "Faction transport/breach probe (Chinook / Helix / Sneak Attack) against Hard camp.",
            "kind": "probe",
            "groups": win_groups,
            "promotionMode": "shuffled_optional",
            "grantPromotions": promos,
            "withSuperweapon": False,
            "horizon": 5400,
            "mode": "breach_probe",
        },
        {
            "id": "09b_superweapon_breach_probe",
            "desc": "Faction transport/breach probe + Superweapon against enemy base.",
            "kind": "probe",
            "groups": win_sw_groups,
            "promotionMode": "shuffled_optional",
            "grantPromotions": promos,
            "withSuperweapon": True,
            "horizon": 5400,
            "mode": "breach_probe_sw",
        },
    ]


class FactionMacroController:
    """Adaptive step_pause macro controller supporting USA, China, and GLA."""

    def __init__(self, gen_prof: dict[str, Any], map_prof: dict[str, Any], map_key: str, kit: dict[str, Any]):
        self.g = gen_prof
        self.m = map_prof
        self.map_key = map_key
        self.faction = gen_prof["faction"]
        self.kit = kit
        self.groups = set(kit["groups"])
        self.mode = kit["mode"]
        self.horizon = int(kit["horizon"])
        self.seq = 0
        self.log: list[dict[str, Any]] = []

        self.built: dict[str, int] = {}
        self.built_frame: dict[str, int] = {}
        self.built_expected_prod: dict[str, int] = {}
        self.done_buildings: set[str] = set()
        self.did_upgrades: set[str] = set()
        self.last_build_frame = -9999
        self.last_stash_attempt_frame = -9999
        self.last_rax_unit_frame = -9999
        self.last_fac_unit_frame = -9999
        self.last_cc_unit_frame = -9999
        self.last_prod_count = 0
        self.queued_builders = 0
        self.sent_c00_frame = -9999
        self.sent_c01_frame = -9999
        self.sent_c00_tries = 0
        self.sent_c01_tries = 0
        self.sw_loss_hit = False

        centers = MAP_CLUSTER_CENTERS[map_key]
        self.c00_pos = {"x": centers[0][0], "y": centers[0][1]}
        self.c01_pos = {"x": centers[1][0], "y": centers[1][1]} if len(centers) > 1 else None

    def _note(self, frame: int, msg: str) -> None:
        self.log.append({"frame": frame, "min": round(frame / 1800.0, 2), "action": msg})

    def _count_alive_checks(self, status: dict[str, Any], tier: str) -> int:
        sc = status.get("spawnedChecks") or {}
        return sum(1 for u in (sc.get("units") or []) if u.get("tier") == tier)

    def next_command(self, status: dict[str, Any] | None) -> dict[str, Any]:
        self.seq += 1
        if status is None:
            return {"sequence": self.seq, "command": "step", "frames": 15}

        frame = int(status.get("logicFrame", 0))
        cash = int(status.get("cash", 0))
        cc_cnt = int(status.get("commandCenterCount", 0))
        prod_cnt = int(status.get("productionBuildingCount", 0))
        prod_hp = float(status.get("productionBuildingHpPct", 0.0))
        army_cnt = int(status.get("armyCount", 0))
        wave_u = int((status.get("enemyWavePressureNearBase") or {}).get("unitCount", 0))
        counters = status.get("counters") or {}
        all_structs = status.get("localStructures") or {}
        done_structs = status.get("localCompletedStructures") or {}
        army_tmpls = status.get("localArmyTemplates") or {}
        builder_cnt = int(status.get("builderCount", 1 if cc_cnt > 0 else 0))

        if counters.get("victory") or counters.get("defeat"):
            self._note(frame, f"mission_ended victory={counters.get('victory')} defeat={counters.get('defeat')}")
            return {"sequence": self.seq, "command": "quit"}
        if frame >= self.horizon:
            self._note(frame, "reached_horizon")
            return {"sequence": self.seq, "command": "quit"}
        if frame > 120 and cc_cnt == 0 and prod_cnt == 0:
            self._note(frame, "base_wiped_defeat")
            return {"sequence": self.seq, "command": "quit"}

        actions: list[dict[str, Any]] = []
        step_frames = 300
        g = self.g
        m = self.m

        # Reconcile tracked building counts downward when structures are destroyed mid-game.
        for bk in ("power", "supply", "rax", "fac", "air", "strat", "alt", "sw", "defAA", "defSec"):
            tmpl = g.get("factory" if bk == "fac" else ("airfield" if bk == "air" else ("strategy" if bk == "strat" else ("altMoney" if bk == "alt" else ("superweapon" if bk == "sw" else bk)))))
            if not tmpl:
                continue
            if all_structs and self.built.get(bk, 0) > 0 and frame > (self.built_frame.get(bk, -9999) + 60):
                live_cnt = int(all_structs.get(tmpl, 0))
                if live_cnt < self.built.get(bk, 0):
                    self._note(frame, f"struct_lost {bk} ({tmpl}) {self.built[bk]}->{live_cnt}")
                    self.built[bk] = live_cnt
                    if live_cnt == 0:
                        self.built_frame.pop(bk, None)
                        self.done_buildings.discard(bk)
                        if bk == "supply":
                            self.last_stash_attempt_frame = -9999

        # Detect scripted opening dock strike on GC_SuperWeaponsGeneral
        if self.m.get("openingStrikeDockHazard") and self.built.get("supply", 0) > 0 and prod_cnt < self.last_prod_count and 700 <= frame <= 1100:
            self._note(frame, f"detected_opening_strike_loss prod {self.last_prod_count}->{prod_cnt}")
            self.built["supply"] = 0
            self.built_frame.pop("supply", None)
            self.done_buildings.discard("supply")
            self.last_stash_attempt_frame = -9999
            self.last_build_frame = -9999

        if frame >= 9000 and prod_cnt < self.last_prod_count:
            self.sw_loss_hit = True
            self._note(frame, f"late_prod_loss prod {self.last_prod_count}->{prod_cnt}")

        # USA/China single Dozer must finish the current structure before taking another build order;
        # keep GLA's multi-worker timing intact.
        if self.faction in ("usa", "china"):
            can_build_struct = (self.last_build_frame < 0) or (
                (frame - self.last_build_frame) >= 600
                and (prod_cnt == 0 or prod_hp >= 95.0 or (frame - self.last_build_frame) >= 1500)
            )
        else:
            extra_builder_out = (self.queued_builders >= 1) and (frame - self.last_cc_unit_frame >= 600)
            build_gap = 600 if extra_builder_out else 1050
            can_build_struct = (self.last_build_frame < 0) or ((frame - self.last_build_frame) >= build_gap)
        if self.mode == "baseline" and wave_u >= 3 and self.built.get("defAA", 0) == 0:
            can_build_struct = False

        # Prefer exact engine completion counts from localCompletedStructures when available.
        has_struct_tel = ("localCompletedStructures" in status)

        def _bld_ready(bk: str, tmpl: str, min_frames: int) -> bool:
            if not tmpl:
                return False
            if has_struct_tel:
                return int(done_structs.get(tmpl, 0)) >= 1
            if bk not in self.built_frame or (frame - self.built_frame[bk]) < min_frames:
                return False
            if prod_cnt < self.built_expected_prod.get(bk, 1):
                return False
            if self.faction in ("usa", "china"):
                return prod_hp >= 95.0 or (frame - self.built_frame[bk]) >= (min_frames + 900)
            return True

        power_done = (not g["power"]) or _bld_ready("power", g["power"], 600)
        supply_done = _bld_ready("supply", g["supply"], 1100)
        rax_done = _bld_ready("rax", g["rax"], 1200)
        fac_done = _bld_ready("fac", g["factory"], 1800)
        air_done = bool(g.get("airfield")) and _bld_ready("air", g["airfield"], 1200)
        strat_done = _bld_ready("strat", g["strategy"], 2700)
        alt_done = _bld_ready("alt", g["altMoney"], 1800)
        sw_done = _bld_ready("sw", g["superweapon"], 2700)
        for bk, done in (("power", power_done), ("supply", supply_done), ("rax", rax_done), ("fac", fac_done), ("air", air_done), ("strat", strat_done), ("alt", alt_done), ("sw", sw_done)):
            if done:
                self.done_buildings.add(bk)
            elif has_struct_tel:
                self.done_buildings.discard(bk)

        def bld_struct(key: str, template: str, pos: dict[str, Any], cost: int, tag: str = "") -> bool:
            nonlocal cash, can_build_struct
            if not template or not can_build_struct or builder_cnt <= 0 or cash < cost:
                return False
            if pos.get("anchor") == "local_cc" and cc_cnt <= 0:
                return False
            act: dict[str, Any] = {
                "type": "build",
                "template": template,
                "pos": pos,
                "instantComplete": False,
                "autoFindLocation": True,
            }
            if tag:
                act["tag"] = tag
            actions.append(act)
            cash -= cost
            self.built[key] = self.built.get(key, 0) + 1
            if key not in self.built_frame:
                self.built_frame[key] = frame
                self.built_expected_prod[key] = prod_cnt + 1
            self.last_build_frame = frame
            can_build_struct = False
            self._note(frame, f"build_struct {template} (#{self.built[key]})")
            return True

        def bld_unit(template: str, cost: int, count: int = 1) -> int:
            nonlocal cash
            if not template:
                return 0
            made = 0
            for _ in range(count):
                if cash < cost:
                    break
                actions.append({"type": "build", "template": template})
                cash -= cost
                made += 1
            if made:
                self._note(frame, f"train {made}x {template}")
            return made

        pdx, pdy = m["primaryDock"]
        sdx, sdy = m["secondaryDock"]
        dock_hazard = bool(m.get("openingStrikeDockHazard"))

        # --- Phase 1: Builders & Economy ---
        if frame <= 60 and self.queued_builders == 0:
            cnt = 2 if self.faction == "gla" else 1
            made = bld_unit(g["builder"], g["builderCost"], count=cnt)
            self.queued_builders += made
            if made:
                self.last_cc_unit_frame = frame
        elif builder_cnt == 0 and cc_cnt > 0 and cash >= g["builderCost"] and (frame - self.last_cc_unit_frame >= 300):
            made = bld_unit(g["builder"], g["builderCost"], count=1)
            if made:
                self.queued_builders += made
                self.last_cc_unit_frame = frame

        if self.faction in ("usa", "china"):
            # USA/China: Power Plant -> Supply Center (gated on completed Power Plant) -> Barracks -> DefAA -> War Factory
            if self.built.get("power", 0) == 0:
                bld_struct("power", g["power"], _cc_offset(m, -80, -160), g["powerCost"], tag="pp_1")
            elif self.built.get("supply", 0) == 0 and power_done and (not dock_hazard or frame >= 900) and (frame - self.last_stash_attempt_frame >= 300):
                if bld_struct("supply", g["supply"], {"x": pdx, "y": pdy}, g["supplyCost"], tag="supply_main"):
                    self.last_stash_attempt_frame = frame
            elif self.built.get("rax", 0) == 0 and power_done:
                bld_struct("rax", g["rax"], _cc_offset(m, -20, 200), g["raxCost"], tag="rax_1")
            elif self.built.get("power", 0) == 1 and (self.built.get("fac", 0) >= 1 or self.built.get("defAA", 0) >= 1):
                bld_struct("power", g["power"], _cc_offset(m, -140, -240), g["powerCost"], tag="pp_2")
        else:
            # GLA: Barracks first on dock-hazard maps (placed behind CC out of opening strike zone), Supply Stash after f>=900
            rax_offset = _cc_offset(m, -40, -180) if dock_hazard else _cc_offset(m, 140, 80)
            if self.mode == "baseline":
                if self.built.get("supply", 0) == 0 and (frame - self.last_stash_attempt_frame >= 300):
                    if bld_struct("supply", g["supply"], {"x": pdx, "y": pdy}, g["supplyCost"], tag="supply_main"):
                        self.last_stash_attempt_frame = frame
                elif self.built.get("rax", 0) == 0 and frame >= 900:
                    bld_struct("rax", g["rax"], rax_offset, g["raxCost"], tag="rax_1")
            else:
                if self.built.get("rax", 0) == 0:
                    bld_struct("rax", g["rax"], rax_offset, g["raxCost"], tag="rax_1")
                elif self.built.get("supply", 0) == 0 and (not dock_hazard or frame >= 900) and (frame - self.last_stash_attempt_frame >= 300):
                    if bld_struct("supply", g["supply"], {"x": pdx, "y": pdy}, g["supplyCost"], tag="supply_main"):
                        self.last_stash_attempt_frame = frame

        # Extra workers for GLA
        if self.faction == "gla" and supply_done and self.queued_builders < 5 and frame >= 1500 and prod_cnt >= 1 and wave_u == 0 and (frame - self.last_cc_unit_frame >= 600):
            made = bld_unit(g["builder"], g["builderCost"], count=min(2, 5 - self.queued_builders))
            if made:
                self.queued_builders += made
                self.last_cc_unit_frame = frame

        # --- Phase 2: Base Defenses (oriented toward enemyCenter!) ---
        if "Shared_BaseDefenses" in self.groups and rax_done:
            def_goal = 3 if self.mode in ("def_only", "def_rpg") else 2
            sec_goal = 2 if self.mode in ("def_only", "def_rpg") else 1
            aa_offsets = [(220, -110), (220, 120), (280, 0)]
            sec_offsets = [(150, -160), (150, 170)]
            if self.built.get("defAA", 0) < min(2, def_goal):
                fwd, rgt = aa_offsets[self.built.get("defAA", 0)]
                bld_struct("defAA", g["defAA"], _cc_offset(m, fwd, rgt), g["defAACost"], tag=f"def_aa_{self.built.get('defAA', 0) + 1}")
            elif self.built.get("defSec", 0) < sec_goal:
                fwd, rgt = sec_offsets[self.built.get("defSec", 0)]
                bld_struct("defSec", g["defSec"], _cc_offset(m, fwd, rgt), g["defSecCost"], tag=f"def_sec_{self.built.get('defSec', 0) + 1}")
            elif self.built.get("defAA", 0) < def_goal and (self.built.get("fac", 0) >= 1 or "Shared_WarFactoriesArmsDealers" not in self.groups):
                fwd, rgt = aa_offsets[self.built.get("defAA", 0)]
                bld_struct("defAA", g["defAA"], _cc_offset(m, fwd, rgt), g["defAACost"], tag=f"def_aa_{self.built.get('defAA', 0) + 1}")

        # --- Phase 3: Factory, Airfield (if siege==heli), Tech, Alt Money, Expansion, Superweapon ---
        if "Shared_WarFactoriesArmsDealers" in self.groups and supply_done:
            if self.built.get("fac", 0) == 0:
                bld_struct("fac", g["factory"], _cc_offset(m, -20, 220), g["factoryCost"], tag="fac_1")

        if (
            "Shared_AirFields" in self.groups
            and supply_done
            and g.get("airfield")
            and g.get("siege") == g.get("heli")
            and int(all_structs.get(g["airfield"], 0)) == 0
            and self.built.get("air", 0) == 0
        ):
            bld_struct("air", g["airfield"], _cc_offset(m, -100, 220), g["airfieldCost"], tag="air_1")

        # China Propaganda Center is unlocked by Shared_BaseDefenses; USA Strategy Center & GLA Palace by Shared_StrategyBuildings
        strat_req = "Shared_BaseDefenses" if self.faction == "china" else "Shared_StrategyBuildings"
        if not self.sw_loss_hit and strat_req in self.groups and fac_done and self.built.get("strat", 0) == 0:
            bld_struct("strat", g["strategy"], _cc_offset(m, -140, -140), g["strategyCost"], tag="strat_1")

        if not self.sw_loss_hit and "Shared_AltMoneyBuildings" in self.groups and strat_done and self.built.get("alt", 0) == 0:
            bld_struct("alt", g["altMoney"], _cc_offset(m, -220, 60), g["altMoneyCost"], tag="alt_1")

        if self.mode in ("hold_combined", "hold_tech", "win_no_sw", "win_full", "win_sw"):
            if (
                self.built.get("supply", 0) == 1
                and power_done
                and frame >= 4500
                and cash >= g["supplyCost"] + 1000
                and math.hypot(sdx - m["pStart"][0], sdy - m["pStart"][1]) <= 1050.0
            ):
                bld_struct("supply", g["supply"], {"x": sdx, "y": sdy}, g["supplyCost"], tag="supply_2")

        if "Shared_Superweapons" in self.groups and strat_done and self.built.get("sw", 0) == 0 and cash >= g["superweaponCost"]:
            bld_struct("sw", g["superweapon"], _cc_offset(m, -260, -100), g["superweaponCost"], tag="sw_1")

        # --- Phase 4: Upgrades (skip in free-v3 / shuffled_optional where AP manages upgrades) ---
        if self.kit.get("promotionMode") != "shuffled_optional" and not self.sw_loss_hit and strat_done and prod_hp >= 85.0:
            prod_ready_map = {
                "fac": fac_done,
                "strat": strat_done,
                "alt": alt_done and "Shared_AltMoneyBuildings" in self.groups,
                "sw": sw_done and "Shared_Superweapons" in self.groups,
            }
            for upg, cost, req_grp, prod_key in g.get("upgrades", []):
                if upg in self.did_upgrades:
                    continue
                if req_grp in self.groups and prod_ready_map.get(prod_key, False):
                    if cash >= cost:
                        actions.append({"type": "upgrade", "upgrade": upg})
                        self.did_upgrades.add(upg)
                        cash -= cost
                        self._note(frame, f"upgrade {upg}")
                        break

        # --- Phase 5: Army Production (per-producer cooldown + exact prerequisite checks) ---
        safe_prod = not self.sw_loss_hit
        rax_ready = safe_prod and rax_done and (frame - self.last_rax_unit_frame >= 450)
        fac_ready = safe_prod and fac_done and (frame - self.last_fac_unit_frame >= 600)

        if rax_ready and army_cnt < 16:
            made = 0
            if self.mode in ("baseline", "def_only"):
                made = bld_unit(g["rifle"], g["rifleCost"], count=1)
                if made:
                    self.built["rifle"] = self.built.get("rifle", 0) + 1
            elif self.mode == "def_rpg" and "Shared_RocketInfantry" in self.groups:
                made = bld_unit(g["rocket"], g["rocketCost"], count=1)
                if made:
                    self.built["rocket"] = self.built.get("rocket", 0) + 1
            elif "Shared_RocketInfantry" in self.groups and self.built.get("rocket", 0) < 4:
                made = bld_unit(g["rocket"], g["rocketCost"], count=1)
                if made:
                    self.built["rocket"] = self.built.get("rocket", 0) + 1
            elif self.built.get("rifle", 0) < 4:
                made = bld_unit(g["rifle"], g["rifleCost"], count=1)
                if made:
                    self.built["rifle"] = self.built.get("rifle", 0) + 1
            if made:
                self.last_rax_unit_frame = frame

        if fac_ready and army_cnt < 20:
            made = 0
            mobile_aa_ok = (not g.get("mobileAAReqStrat") or strat_done)
            frontline_is_tank = "Tank" in g["frontline"]
            frontline_ok = ("Shared_Tanks" in self.groups) if frontline_is_tank else ("Shared_InfantryVehicles" in self.groups)
            siege_is_heli = (g.get("siege") == g.get("heli"))
            siege_ok = air_done if (siege_is_heli and "Shared_ComanchesHelixes" in self.groups) else (
                (not siege_is_heli) and strat_done and "Shared_Artillery" in self.groups
            )
            if mobile_aa_ok and self.built.get("mobileAA", 0) < 3 and (
                "Shared_MachineGunVehicles" in self.groups
                or "Shared_MiscVehicles" in self.groups
                or "Shared_InfantryVehicles" in self.groups
            ):
                made = bld_unit(g["mobileAA"], g["mobileAACost"], count=1)
                if made:
                    self.built["mobileAA"] = self.built.get("mobileAA", 0) + 1
            elif siege_ok and self.built.get("siege", 0) < 3:
                made = bld_unit(g["siege"], g["siegeCost"], count=1)
                if made:
                    self.built["siege"] = self.built.get("siege", 0) + 1
            elif frontline_ok and self.built.get("frontline", 0) < 4:
                made = bld_unit(g["frontline"], g["frontlineCost"], count=1)
                if made:
                    self.built["frontline"] = self.built.get("frontline", 0) + 1
            if made:
                self.last_fac_unit_frame = frame

        # --- Phase 6: Opportunistic Check Clearing (on-island Easy/Medium, alive-only selector) ---
        c00_alive = self._count_alive_checks(status, "easy")
        c01_alive = self._count_alive_checks(status, "medium")

        if c00_alive > 0 and wave_u == 0 and self.sent_c00_tries < 2 and (frame - self.sent_c00_frame >= 1800) and frame >= 2700:
            atk = None
            for role, min_cnt in (("mobileAA", 2), ("frontline", 2), ("rocket", 4), ("rifle", 4)):
                tmpl = g.get(role)
                if tmpl and int(army_tmpls.get(tmpl, 0)) >= min_cnt:
                    atk = tmpl
                    break
            if atk:
                actions.append({"type": "command", "verb": "attack_move", "template": atk, "pos": self.c00_pos, "allowEmptySelector": True})
                self.sent_c00_frame = frame
                self.sent_c00_tries += 1
                self._note(frame, f"attack_move c00 with {atk} (try {self.sent_c00_tries})")

        if self.c01_pos and c00_alive == 0 and c01_alive > 0 and wave_u == 0 and self.sent_c01_tries < 2 and (frame - self.sent_c01_frame >= 2100) and frame >= 4500:
            atk = None
            for role, min_cnt in (("siege", 2), ("mobileAA", 2), ("frontline", 3)):
                tmpl = g.get(role)
                if tmpl and int(army_tmpls.get(tmpl, 0)) >= min_cnt:
                    atk = tmpl
                    break
            if atk:
                actions.append({"type": "command", "verb": "attack_move", "template": atk, "pos": self.c01_pos, "allowEmptySelector": True})
                self.sent_c01_frame = frame
                self.sent_c01_tries += 1
                self._note(frame, f"attack_move c01 with {atk} (try {self.sent_c01_tries})")

        self.last_prod_count = prod_cnt
        cmd: dict[str, Any] = {"sequence": self.seq, "command": "step", "frames": step_frames}
        if actions:
            cmd["appendActions"] = actions
        return cmd


def _stage_smoke_run(gen_prof: dict[str, Any], map_key: str, map_prof: dict[str, Any], map_out: Path) -> tuple[Path, Path]:
    kit_id = "00_default_catalog_smoke"
    expected = 2 if map_key == "boss" else 6
    slot_payload, inbound_payload = build_bridge_payloads(
        gen_prof=gen_prof,
        map_key=map_key,
        seed_id=f"{gen_prof['key']}-{map_key}-smoke",
        nonce=f"nonce-{gen_prof['key']}-{map_key}-smoke",
        unlocked_groups=[],
        promotion_mode="earned",
    )
    staged = map_out / "staged" / kit_id
    staged.mkdir(parents=True, exist_ok=True)
    slot_file = staged / "Seed-Slot-Data.json"
    inbound_file = staged / "Bridge-Inbound.json"
    slot_file.write_bytes(canonical_slot_data_json(slot_payload).encode("utf-8"))
    inbound_file.write_text(json.dumps(inbound_payload, indent=2) + "\n", encoding="utf-8")

    sc_doc = {
        "scenarioId": kit_id,
        "description": f"Default v2 catalog spawn smoke ({gen_prof['key']} on {map_prof['mapName']})",
        "map": map_prof["mapName"],
        "playerGeneral": gen_prof["key"],
        "difficulty": "normal",
        "telemetryIntervalFrames": 15,
        "maxFrames": 300,
        "maxWallClockSeconds": 60,
        "initialSeedSlotDataFile": str(slot_file),
        "initialBridgeInboundFile": str(inbound_file),
        "actions": [
            {"type": "fast_forward", "frames": 15, "untilSpawnedChecksMin": expected, "maxFrames": 240},
            {"type": "assert", "label": f"spawned_{expected}", "spawnedChecksAliveEquals": expected},
        ],
    }
    sc_path = map_out / "scenarios" / f"{kit_id}.json"
    sc_path.parent.mkdir(parents=True, exist_ok=True)
    sc_path.write_text(json.dumps(sc_doc, indent=2) + "\n", encoding="utf-8")
    return sc_path, map_out / kit_id


def _stage_breach_probe(
    gen_prof: dict[str, Any],
    map_key: str,
    map_prof: dict[str, Any],
    kit: dict[str, Any],
    difficulty: str,
    map_out: Path,
) -> tuple[Path, Path]:
    kit_id = kit["id"]
    with_sw = bool(kit.get("withSuperweapon", False))
    faction = gen_prof["faction"]
    centers = MAP_CLUSTER_CENTERS[map_key]
    target_center = centers[-1]  # c02 Hard on main maps, c00 Hard on boss
    target_pos = {"x": float(target_center[0]), "y": float(target_center[1])}

    if faction == "gla" and map_prof.get("glaBreachDropPos"):
        drop_x, drop_y = map_prof["glaBreachDropPos"]
    elif map_prof.get("breachDropPos"):
        drop_x, drop_y = map_prof["breachDropPos"]
    else:
        (fx, fy), _ = _basis_vectors(map_prof)
        drop_x = round(float(target_center[0]) - fx * 240.0, 1)
        drop_y = round(float(target_center[1]) - fy * 240.0, 1)
    drop_pos = {"x": float(drop_x), "y": float(drop_y)}
    expected_checks = 2 if map_key == "boss" else 6

    slot_payload, inbound_payload = build_bridge_payloads(
        gen_prof=gen_prof,
        map_key=map_key,
        seed_id=f"{gen_prof['key']}-{map_key}-{kit_id}",
        nonce=f"nonce-{gen_prof['key']}-{map_key}-{kit_id}",
        unlocked_groups=kit["groups"],
        promotion_mode=kit.get("promotionMode", "shuffled_optional"),
        grant_promotions=kit.get("grantPromotions"),
        starting_cash_bonus=10000 if with_sw else 0,
    )
    staged = map_out / "staged" / kit_id
    staged.mkdir(parents=True, exist_ok=True)
    slot_file = staged / "Seed-Slot-Data.json"
    inbound_file = staged / "Bridge-Inbound.json"
    slot_file.write_bytes(canonical_slot_data_json(slot_payload).encode("utf-8"))
    inbound_file.write_text(json.dumps(inbound_payload, indent=2) + "\n", encoding="utf-8")

    # Build base + distinct home garrison so attack_move / enter never pulls defenders.
    actions: list[dict[str, Any]] = [
        {"type": "fast_forward", "frames": 15, "untilSpawnedChecksMin": expected_checks, "maxFrames": 240},
    ]
    pdx, pdy = map_prof["primaryDock"]
    if faction == "gla":
        actions += [
            {"type": "build", "template": gen_prof["supply"], "pos": {"x": pdx, "y": pdy}, "instantComplete": True, "tag": "supply"},
            {"type": "build", "template": gen_prof["rax"], "pos": _cc_offset(map_prof, 140, 80), "instantComplete": True, "tag": "rax"},
            {"type": "build", "template": gen_prof["defSec"], "pos": _cc_offset(map_prof, 160, -140), "instantComplete": True, "tag": "home_tunnel"},
            {"type": "build", "template": gen_prof["factory"], "pos": _cc_offset(map_prof, -20, 220), "instantComplete": True, "tag": "fac"},
            {"type": "build", "template": gen_prof["strategy"], "pos": _cc_offset(map_prof, -140, -140), "instantComplete": True, "tag": "strat"},
            {"type": "spawn_unit", "template": gen_prof["garrisonUnit"], "owner": "local", "count": 6, "pos": _cc_offset(map_prof, 140, 0), "tag": "home_def"},
        ]
        if with_sw:
            actions.append({"type": "build", "template": gen_prof["superweapon"], "pos": _cc_offset(map_prof, -240, -100), "instantComplete": True, "tag": "sw"})
        else:
            actions.append({"type": "build", "template": gen_prof["defAA"], "pos": _cc_offset(map_prof, 220, -60), "instantComplete": True, "tag": "def_aa"})

        strike_templates: list[str] = []
        for idx, (tmpl, cnt, upgs) in enumerate(gen_prof["probeStrike"]):
            strike_templates.append(tmpl)
            act: dict[str, Any] = {
                "type": "spawn_unit",
                "template": tmpl,
                "owner": "local",
                "count": cnt,
                "pos": {"anchorTag": "home_tunnel", "dx": 55 * (idx - 1), "dy": 0},
                "tag": f"strike_{idx}",
            }
            if upgs:
                act["upgrades"] = list(upgs)
            actions.append(act)

        # 5-frame settle before enter so partition/shroud registration completes
        actions.append({"type": "fast_forward", "frames": 5})
        for tmpl in strike_templates:
            actions.append({"type": "command", "verb": "enter", "template": tmpl, "targetTag": "home_tunnel"})
        actions += [
            {"type": "fast_forward", "frames": 300},
            {"type": "command", "verb": "special_power", "specialPower": "SuperweaponSneakAttack", "pos": drop_pos, "force": True},
            {"type": "fast_forward", "frames": 210},
        ]
        if gen_prof.get("gpsPower"):
            actions.append({"type": "command", "verb": "special_power", "specialPower": gen_prof["gpsPower"], "pos": drop_pos, "force": True})
        actions += [
            {"type": "command", "verb": "evacuate", "template": "GLASneakAttackTunnelNetwork", "all": True},
            {"type": "fast_forward", "frames": 180},
        ]
        for tmpl in dict.fromkeys(strike_templates):
            actions.append({
                "type": "command",
                "verb": "attack",
                "template": tmpl,
                "targetTemplate": "AmericaVehicleTomahawk",
                "targetOwner": "enemy",
                "allowEmptySelector": True,
                "allowMissingTarget": True,
            })
        actions.append({"type": "fast_forward", "frames": 450})
        for tmpl in dict.fromkeys(strike_templates):
            actions.append({"type": "command", "verb": "attack_move", "template": tmpl, "pos": target_pos, "allowEmptySelector": True})
        if with_sw:
            ex, ey = map_prof["enemyCenter"]
            actions += [
                {"type": "command", "verb": "special_power", "specialPower": gen_prof["superweaponPower"], "pos": {"x": float(ex), "y": float(ey)}, "force": True},
                {"type": "fast_forward", "frames": 240},
            ]
        actions.append({"type": "fast_forward", "frames": 1800, "maxFrames": 1800, "failOnPredicateTimeout": False})

    elif faction == "usa":
        actions += [
            {"type": "build", "template": gen_prof["power"], "pos": _cc_offset(map_prof, -120, -140), "instantComplete": True, "tag": "pp_1"},
            {"type": "build", "template": gen_prof["power"], "pos": _cc_offset(map_prof, -200, -140), "instantComplete": True, "tag": "pp_2"},
            {"type": "build", "template": gen_prof["supply"], "pos": {"x": pdx, "y": pdy}, "instantComplete": True, "tag": "supply"},
            {"type": "build", "template": gen_prof["rax"], "pos": _cc_offset(map_prof, 140, 80), "instantComplete": True, "tag": "rax"},
            {"type": "build", "template": gen_prof["factory"], "pos": _cc_offset(map_prof, -20, 220), "instantComplete": True, "tag": "fac"},
            {"type": "build", "template": gen_prof["defAA"], "pos": _cc_offset(map_prof, 220, -80), "instantComplete": True, "tag": "def_aa"},
            {"type": "spawn_unit", "template": gen_prof["garrisonUnit"], "owner": "local", "count": 6, "pos": _cc_offset(map_prof, 140, 0), "tag": "home_def"},
        ]
        if with_sw:
            actions += [
                {"type": "build", "template": gen_prof["power"], "pos": _cc_offset(map_prof, -280, -140), "instantComplete": True, "tag": "pp_3"},
                {"type": "build", "template": gen_prof["strategy"], "pos": _cc_offset(map_prof, -140, -140), "instantComplete": True, "tag": "strat"},
                {"type": "build", "template": gen_prof["superweapon"], "pos": _cc_offset(map_prof, -220, 120), "instantComplete": True, "tag": "sw"},
            ]
        # Airlift: 2 Chinooks (separate drop staging near local_cc)
        actions += [
            {"type": "spawn_unit", "template": gen_prof["transport"], "owner": "local", "count": 1, "pos": _cc_offset(map_prof, 60, -240), "tag": "trans_1"},
            {"type": "spawn_unit", "template": gen_prof["transport"], "owner": "local", "count": 1, "pos": _cc_offset(map_prof, -40, -240), "tag": "trans_2"},
        ]
        strike_templates = []
        for idx, (tmpl, cnt, upgs) in enumerate(gen_prof["probeStrike"]):
            strike_templates.append(tmpl)
            act = {
                "type": "spawn_unit",
                "template": tmpl,
                "owner": "local",
                "count": cnt,
                "pos": {"anchorTag": f"trans_{(idx % 2) + 1}", "dx": 45, "dy": 45},
                "tag": f"strike_{idx}",
            }
            if upgs:
                act["upgrades"] = list(upgs)
            actions.append(act)

        actions.append({"type": "fast_forward", "frames": 5})
        # Load infantry into trans_1 and vehicles into trans_2 (each Chinook holds 8 infantry slots or 2 Humvees)
        for idx, tmpl in enumerate(strike_templates):
            actions.append({"type": "command", "verb": "enter", "template": tmpl, "targetTag": f"trans_{(idx % 2) + 1}"})
        actions += [
            {"type": "fast_forward", "frames": 300},
        ]
        if map_key == "superweapon":
            actions += [
                {"type": "command", "verb": "move", "tag": "trans_1", "pos": {"x": 1300.0, "y": 950.0}},
                {"type": "command", "verb": "move", "tag": "trans_2", "pos": {"x": 1360.0, "y": 950.0}},
                {"type": "fast_forward", "frames": 160},
            ]
        trans2_drop = (
            {"x": 1125.0, "y": 1425.0}
            if map_key == "superweapon"
            else {"x": drop_pos["x"] + 60.0, "y": drop_pos["y"] + 40.0}
        )
        actions += [
            {"type": "command", "verb": "move", "tag": "trans_1", "pos": drop_pos},
            {"type": "command", "verb": "move", "tag": "trans_2", "pos": trans2_drop},
            {"type": "fast_forward", "frames": 180},
            {"type": "command", "verb": "evacuate", "tag": "trans_1"},
            {"type": "command", "verb": "evacuate", "tag": "trans_2"},
            {"type": "fast_forward", "frames": 30},
        ]
        for tmpl in dict.fromkeys(strike_templates):
            actions.append({
                "type": "command",
                "verb": "attack",
                "template": tmpl,
                "targetTemplate": "AmericaVehicleTomahawk",
                "targetOwner": "enemy",
                "allowEmptySelector": True,
                "allowMissingTarget": True,
            })
        actions.append({"type": "fast_forward", "frames": 450})
        for tmpl in dict.fromkeys(strike_templates):
            actions.append({"type": "command", "verb": "attack_move", "template": tmpl, "pos": target_pos, "allowEmptySelector": True})
        if with_sw:
            ex, ey = map_prof["enemyCenter"]
            actions += [
                {"type": "command", "verb": "special_power", "specialPower": gen_prof["superweaponPower"], "pos": {"x": float(ex), "y": float(ey)}, "force": True},
                {"type": "fast_forward", "frames": 240},
            ]
        actions.append({"type": "fast_forward", "frames": 1350, "maxFrames": 1350, "failOnPredicateTimeout": False})

    else:  # china
        actions += [
            {"type": "build", "template": gen_prof["power"], "pos": _cc_offset(map_prof, -120, -140), "instantComplete": True, "tag": "pp_1"},
            {"type": "build", "template": gen_prof["power"], "pos": _cc_offset(map_prof, -200, -140), "instantComplete": True, "tag": "pp_2"},
            {"type": "build", "template": gen_prof["supply"], "pos": {"x": pdx, "y": pdy}, "instantComplete": True, "tag": "supply"},
            {"type": "build", "template": gen_prof["rax"], "pos": _cc_offset(map_prof, 140, 80), "instantComplete": True, "tag": "rax"},
            {"type": "build", "template": gen_prof["airfield"], "pos": _cc_offset(map_prof, -20, 220), "instantComplete": True, "tag": "air"},
            {"type": "build", "template": gen_prof["defAA"], "pos": _cc_offset(map_prof, 220, -80), "instantComplete": True, "tag": "def_aa"},
            {"type": "spawn_unit", "template": gen_prof["garrisonUnit"], "owner": "local", "count": 6, "pos": _cc_offset(map_prof, 140, 0), "tag": "home_def"},
        ]
        if with_sw:
            actions += [
                {"type": "build", "template": gen_prof["power"], "pos": _cc_offset(map_prof, -280, -140), "instantComplete": True, "tag": "pp_3"},
                {"type": "build", "template": gen_prof["factory"], "pos": _cc_offset(map_prof, -100, 220), "instantComplete": True, "tag": "fac"},
                {"type": "build", "template": gen_prof["strategy"], "pos": _cc_offset(map_prof, -140, -140), "instantComplete": True, "tag": "strat"},
                {"type": "build", "template": gen_prof["superweapon"], "pos": _cc_offset(map_prof, -220, 120), "instantComplete": True, "tag": "sw"},
            ]
        # Airlift: 2 Helixes (5 slots each -> 5 Tank Hunters in trans_1, 1 Gattling Tank or 3 Tank Hunters in trans_2)
        actions += [
            {"type": "spawn_unit", "template": gen_prof["transport"], "owner": "local", "count": 1, "pos": _cc_offset(map_prof, 60, -240), "tag": "trans_1"},
            {"type": "spawn_unit", "template": gen_prof["transport"], "owner": "local", "count": 1, "pos": _cc_offset(map_prof, -40, -240), "tag": "trans_2"},
        ]
        strike_templates = []
        for idx, (tmpl, cnt, upgs) in enumerate(gen_prof["probeStrike"]):
            t_tag = f"trans_{(idx % 2) + 1}"
            strike_templates.append(tmpl)
            act = {
                "type": "spawn_unit",
                "template": tmpl,
                "owner": "local",
                "count": cnt,
                "pos": {"anchorTag": t_tag, "dx": 45, "dy": 45},
                "tag": f"strike_{idx}",
            }
            if upgs:
                act["upgrades"] = list(upgs)
            actions.append(act)
            actions.append({"type": "fast_forward", "frames": 5})
            actions.append({
                "type": "command",
                "verb": "enter",
                "template": tmpl,
                "near": {"anchorTag": t_tag},
                "radius": 220.0,
                "excludeGarrisoned": True,
                "maxCount": cnt,
                "targetTag": t_tag,
            })
        actions += [
            {"type": "fast_forward", "frames": 300},
        ]
        if map_key == "superweapon":
            actions += [
                {"type": "command", "verb": "move", "tag": "trans_1", "pos": {"x": 1300.0, "y": 950.0}},
                {"type": "command", "verb": "move", "tag": "trans_2", "pos": {"x": 1360.0, "y": 950.0}},
                {"type": "fast_forward", "frames": 160},
            ]
        if map_key == "superweapon" and gen_prof["key"] == "infantry":
            trans1_drop = {"x": 920.0, "y": 1540.0}
            trans2_drop = {"x": 960.0, "y": 1580.0}
        else:
            trans1_drop = drop_pos
            trans2_drop = (
                {"x": 1125.0, "y": 1425.0}
                if map_key == "superweapon"
                else {"x": drop_pos["x"] + 60.0, "y": drop_pos["y"] + 40.0}
            )
        actions += [
            {"type": "command", "verb": "move", "tag": "trans_1", "pos": trans1_drop},
            {"type": "command", "verb": "move", "tag": "trans_2", "pos": trans2_drop},
            {"type": "fast_forward", "frames": 300},
            {"type": "command", "verb": "evacuate", "tag": "trans_1"},
            {"type": "command", "verb": "evacuate", "tag": "trans_2"},
            {"type": "fast_forward", "frames": 30},
        ]
        for tmpl in dict.fromkeys(strike_templates):
            actions.append({
                "type": "command",
                "verb": "attack",
                "template": tmpl,
                "targetTemplate": "AmericaVehicleTomahawk",
                "targetOwner": "enemy",
                "allowEmptySelector": True,
                "allowMissingTarget": True,
            })
        actions.append({"type": "fast_forward", "frames": 450})
        for tmpl in dict.fromkeys(strike_templates):
            actions.append({"type": "command", "verb": "attack_move", "template": tmpl, "pos": target_pos, "allowEmptySelector": True})
        if with_sw:
            ex, ey = map_prof["enemyCenter"]
            actions += [
                {"type": "command", "verb": "special_power", "specialPower": gen_prof["superweaponPower"], "pos": {"x": float(ex), "y": float(ey)}, "force": True},
                {"type": "fast_forward", "frames": 240},
            ]
        actions.append({"type": "fast_forward", "frames": 1350, "maxFrames": 1350, "failOnPredicateTimeout": False})

    scenario = {
        "scenarioId": kit_id,
        "description": f"{gen_prof['label']} {faction.upper()} breach probe on {map_prof['mapName']} ({'with SW' if with_sw else 'no SW'}).",
        "map": map_prof["mapName"],
        "playerGeneral": gen_prof["key"],
        "difficulty": difficulty,
        "telemetryIntervalFrames": 30,
        "maxFrames": 12000,
        "maxWallClockSeconds": 180,
        "initialSeedSlotDataFile": str(slot_file),
        "initialBridgeInboundFile": str(inbound_file),
        "actions": actions,
    }
    sc_path = map_out / "scenarios" / f"{kit_id}.json"
    sc_path.parent.mkdir(parents=True, exist_ok=True)
    sc_path.write_text(json.dumps(scenario, indent=2) + "\n", encoding="utf-8")
    return sc_path, map_out / kit_id


class SweepHardenedEconomyManager(_BaseBotEconomyManager):
    """Pure Zero Hour macro economy hardening for ap_balance_sweep v2 runs.

    Fixes four pure-Zero-Hour opening/macro failure modes diagnosed in F5-01:
    1. Air Force Combat Chinook (`AirF_AmericaVehicleChinook`) requires a completed
       `AirF_AmericaWarFactory` in retail Zero Hour before `SupplyCenter` can queue
       extra Chinooks; queueing before `fac_done` soft-fails in C++ while draining
       $1,200 phantom cash from `ctx['cash']` and starving `WarFactory` placement.
    2. `supply_main` pending-placement cooldown raised from 240f (8s) to 1050f (35s)
       while builders exist so a Dozer driving to the primary dock never triggers a
       second $2,000 `supply_main` placement at f+300.
    3. `emergency_reserve` protects `factoryCost` as soon as `supply_cnt >= 1` (while
       `supply_main` is still constructing), preventing Barracks spam from draining the
       opening $6,000 bank before `WarFactory`/`ArmsDealer` can be placed.
    4. `safe_to_save` counts half of garrisoned defensive infantry toward the 6-defender
       safety floor so garrisoning 4 Missile Defenders in a Fire Base does not block
       saving $2,000 for `supply_2`.
    """

    def __init__(self, g: dict[str, Any], m: dict[str, Any], groups: set[str], mode: str, upgrade_mode: str):
        super().__init__(g, m, groups, mode, upgrade_mode)
        self.last_any_capture_frame = -9999

    def _harvester_prereq_ready(self, fac_done: bool) -> bool:
        if self.g.get("key") == "air_force" or self.g.get("harvester") == "AirF_AmericaVehicleChinook":
            return fac_done
        return True

    def _next_power_offset(self, count: int) -> dict[str, Any]:
        ring = [
            (-110, -160),
            (-190, -210),
            (-260, -160),
            (-110, -260),
            (-240, -270),
            (-320, -210),
            (-320, -120),
            (-200, -320),
        ]
        fwd, rgt = ring[count % len(ring)]
        pstart = (float(self.m["pStart"][0]), float(self.m["pStart"][1]))
        abs_pos = _bot_cc_offset(self.m, fwd, rgt, anchor_xy=pstart, use_absolute=True)
        if float(abs_pos["x"]) < 185.0 or float(abs_pos["y"]) < 185.0:
            flipped = _bot_cc_offset(self.m, fwd, -rgt, anchor_xy=pstart, use_absolute=True)
            if min(float(flipped["x"]), float(flipped["y"])) > min(float(abs_pos["x"]), float(abs_pos["y"])):
                rgt = -rgt
                abs_pos = flipped
        if float(abs_pos["x"]) < 185.0 or float(abs_pos["y"]) < 185.0:
            return {
                "x": round(max(185.0, float(abs_pos["x"])), 1),
                "y": round(max(185.0, float(abs_pos["y"])), 1),
            }
        return _bot_cc_offset(self.m, fwd, rgt)

    def maybe_core_infra(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        g = self.g
        m = self.m
        frame = ctx["frame"]
        cash = ctx["cash"]
        builder_cnt = ctx["builder_cnt"]
        idle_builders = ctx["idle_builders"]
        cc_cnt = ctx["cc_cnt"]
        all_s = ctx["all_structs"]
        done_s = ctx["done_structs"]
        wave_u = ctx["wave_u"]
        income = ctx["supply_income"]
        is_hold_only = self.mode in ("baseline", "def_only", "def_rpg")

        power_cnt = int(all_s.get(g["power"], 0)) if g.get("power") else 1
        power_done = True if not g.get("power") else int(done_s.get(g["power"], 0)) >= 1
        supply_cnt = int(all_s.get(g["supply"], 0))
        supply_done_cnt = int(done_s.get(g["supply"], 0))
        supply_done = supply_done_cnt >= 1
        rax_cnt = int(all_s.get(g["rax"], 0))
        rax_done = int(done_s.get(g["rax"], 0)) >= 1
        fac_cnt = int(all_s.get(g["factory"], 0))
        fac_done = int(done_s.get(g["factory"], 0)) >= 1
        strat_cnt = int(all_s.get(g["strategy"], 0))
        strat_done = int(done_s.get(g["strategy"], 0)) >= 1
        alt_cnt = int(all_s.get(g["altMoney"], 0))
        alt_done = int(done_s.get(g["altMoney"], 0)) >= 1
        sw_cnt = int(all_s.get(g["superweapon"], 0))

        pdx, pdy = m["primaryDock"]
        sdx, sdy = m["secondaryDock"]
        dock_hazard = bool(m.get("openingStrikeDockHazard"))
        tight_opening = (frame < 1800 and ctx["initial_cash"] < 8000)
        core_defenses_up = bool(ctx["has_core_defenses"])
        status_doc = ctx.get("status") or {}
        home_boxes = int(status_doc.get("homeSupplyBoxesRemaining", 400))

        need_home_supply = (
            supply_cnt == 0
            and power_done
            and (
                frame < 3600
                or home_boxes > 0
                or ("Shared_WarFactoriesArmsDealers" in self.groups and fac_cnt == 0)
            )
        )
        build_gap = 210 if idle_builders >= 2 else 300
        gla_borrow_missing_core = (
            self.faction == "gla"
            and idle_builders == 0
            and (frame - self.last_build_frame) >= 600
            and (
                (need_home_supply and frame >= 1200 and builder_cnt >= 2)
                or (
                    supply_done
                    and builder_cnt >= 2
                    and (rax_cnt == 0 or ("Shared_WarFactoriesArmsDealers" in self.groups and fac_cnt == 0))
                )
            )
        )
        # In Win mode, also borrow a busy Dozer if core Barracks/Factory was destroyed mid-game.
        usa_china_borrow_missing_core = (
            self.faction in ("usa", "china")
            and (not is_hold_only)
            and idle_builders == 0
            and builder_cnt >= 1
            and frame >= 2400
            and (frame - self.last_build_frame) >= 480
            and (rax_cnt == 0 or ("Shared_WarFactoriesArmsDealers" in self.groups and fac_cnt == 0))
        )
        can_build_struct = (
            (idle_builders > 0 and ((frame - self.last_build_frame) >= build_gap))
            or gla_borrow_missing_core
            or usa_china_borrow_missing_core
        )
        supply_retry_gap = 450 if builder_cnt > 0 else 240
        harv_tmpl = g.get("harvester", "")
        harv_cost = int(g.get("harvesterCost", 0))
        harv_prereq_ok = self._harvester_prereq_ready(fac_done)

        sd_dist = _bot_distance(sdx, sdy, m["pStart"][0], m["pStart"][1])
        sd_enemy_dist = _bot_distance(sdx, sdy, m["enemyCenter"][0], m["enemyCenter"][1])
        pd_sd_dist = _bot_distance(sdx, sdy, pdx, pdy)
        map_has_safe_second_dock = (
            not bool(m.get("waterBarrier"))
            and pd_sd_dist >= 220.0
            and 220.0 <= sd_dist <= 1550.0
            and sd_enemy_dist >= 900.0
        )
        is_single_dock_layout = not map_has_safe_second_dock

        # Seed opening/emergency reserve upfront so early returns in steps 1..4 still protect
        # Supply/Barracks/WarFactory cash in APM slot #2 (ArmyManager / DefenseManager),
        # plus a $200 single-dock GLA worker-lifeline reserve after f=4500 so an Anthrax Bomb / A-10
        # wipe of fragile infantry workers never leaves <$200 for urgent_rebuild_builder.
        initial_emergency_reserve = 0
        if harv_tmpl and harv_prereq_ok and supply_done_cnt >= 1 and ctx["harvester_cnt"] == 0 and harv_cost > 0:
            initial_emergency_reserve = harv_cost
        elif need_home_supply:
            initial_emergency_reserve = g["supplyCost"]
        elif rax_cnt == 0 and power_done:
            initial_emergency_reserve = g["raxCost"]
        elif "Shared_WarFactoriesArmsDealers" in self.groups and fac_cnt == 0 and supply_cnt >= 1:
            initial_emergency_reserve = g["factoryCost"]
        elif self.faction == "gla" and is_single_dock_layout and frame >= 4500 and builder_cnt > 0 and cc_cnt > 0:
            initial_emergency_reserve = int(g["builderCost"])
        ctx["emergency_reserve"] = initial_emergency_reserve
        ctx.setdefault("save_reserve", 0)
        ctx["save_for_second_def"] = False

        def emit_struct(tmpl: str, pos: dict[str, Any], cost: int, label: str, tag: str = "") -> dict[str, Any]:
            self.last_build_frame = frame
            ctx["cash"] -= cost
            ctx["idle_builders"] = max(0, ctx["idle_builders"] - 1)
            self.build_slots += 1
            eff_pos = pos
            if eff_pos.get("anchor") == "local_cc" and ctx["cc_cnt"] <= 0:
                ax, ay = ctx["base_anchor"]
                eff_pos = {
                    "x": round(ax + float(eff_pos.get("dx", 0.0)), 1),
                    "y": round(ay + float(eff_pos.get("dy", 0.0)), 1),
                }
            req_idle = not (
                (gla_borrow_missing_core or usa_china_borrow_missing_core)
                and tag in ("supply_main", "rax_1", "fac_1")
            )
            act: dict[str, Any] = {
                "type": "build",
                "template": tmpl,
                "pos": eff_pos,
                "instantComplete": False,
                "autoFindLocation": True,
                "requireIdleBuilder": req_idle,
                "softFailOnPlacement": True,
            }
            if tag:
                act["tag"] = tag
            ctx["note"](f"build {label} ({tmpl})")
            return act

        # 1. Opening Power / Supply / Barracks
        sup_pos = (
            {"x": 394.0, "y": 509.0}
            if m.get("mapName") == "GC_LaserGeneral"
            else {"x": pdx, "y": pdy}
        )
        if self.faction in ("usa", "china"):
            if can_build_struct and power_cnt == 0 and cash >= g["powerCost"]:
                return emit_struct(g["power"], self._next_power_offset(0), g["powerCost"], "pp_1", tag="pp_1")
            if (
                can_build_struct
                and need_home_supply
                and (not dock_hazard or frame >= 900)
                and (frame - self.last_supply_attempt_frame >= supply_retry_gap)
                and cash >= g["supplyCost"]
            ):
                self.last_supply_attempt_frame = frame
                return emit_struct(g["supply"], sup_pos, g["supplyCost"], "supply_main", tag="supply_main")
            if can_build_struct and rax_cnt == 0 and power_done and cash >= g["raxCost"]:
                return emit_struct(g["rax"], _bot_cc_offset(m, -20, 200), g["raxCost"], "rax_1", tag="rax_1")
        else:
            if not self.did_initial_dozer_order and builder_cnt < 3 and cc_cnt > 0 and cash >= g["builderCost"] + 500:
                self.did_initial_dozer_order = True
                self.last_builder_train_frame = frame
                ctx["cash"] -= g["builderCost"]
                ctx["note"](f"train opening worker ({g['builder']})")
                return {"type": "build", "template": g["builder"], "softFailOnQueue": True}
            is_laser_map = m.get("mapName") == "GC_LaserGeneral"
            if (
                is_laser_map
                and can_build_struct
                and need_home_supply
                and (frame - self.last_supply_attempt_frame >= supply_retry_gap)
                and cash >= g["supplyCost"]
            ):
                self.last_supply_attempt_frame = frame
                return emit_struct(g["supply"], sup_pos, g["supplyCost"], "supply_main", tag="supply_main")
            rax_pos = (
                _bot_cc_offset(m, -20, 200)
                if is_laser_map
                else (_bot_cc_offset(m, -40, -180) if dock_hazard else _bot_cc_offset(m, 140, 80))
            )
            if can_build_struct and rax_cnt == 0 and cash >= g["raxCost"]:
                return emit_struct(g["rax"], rax_pos, g["raxCost"], "rax_1", tag="rax_1")
            if (
                can_build_struct
                and need_home_supply
                and (not dock_hazard or frame >= 900)
                and (frame - self.last_supply_attempt_frame >= supply_retry_gap)
                and cash >= g["supplyCost"]
            ):
                self.last_supply_attempt_frame = frame
                return emit_struct(g["supply"], sup_pos, g["supplyCost"], "supply_main", tag="supply_main")

        # 2. Extra builders (2 Dozers for USA/China once core defenses + 2 harvesters are online on tight AP cash floors;
        #    6-7 Workers for GLA + dedicated CommandCenter builder when all workers are ferrying supplies)
        gla_needs_dedicated_builder = (
            self.faction == "gla"
            and supply_done
            and idle_builders == 0
            and int(ctx.get("harvester_cnt", 0)) >= 4
        )
        target_builders = (
            2
            if self.faction in ("usa", "china")
            else (9 if gla_needs_dedicated_builder else (7 if not is_hold_only else 6))
        )
        usa_china_dozer2_ready = (
            ctx["initial_cash"] >= 8000
            or builder_cnt < 1
            or (
                core_defenses_up
                and (fac_done or "Shared_WarFactoriesArmsDealers" not in self.groups)
                and (int(ctx.get("harvester_cnt", 0)) >= 2 or income >= 4500)
            )
            or cash >= 2600
        )
        builder_cash_pad = 150 if gla_needs_dedicated_builder else (900 if tight_opening else 200)
        allow_extra_builder = (
            cc_cnt > 0
            and builder_cnt < target_builders
            and (frame - self.last_builder_train_frame) >= (210 if self.faction == "gla" else 450)
            and cash >= g["builderCost"] + builder_cash_pad
            and supply_done
            and (self.faction == "gla" or usa_china_dozer2_ready)
            and (
                self.faction == "gla"
                or (not tight_opening and rax_cnt >= 1)
                or income >= 2000
                or cash >= 2200
            )
        )
        if allow_extra_builder and (wave_u == 0 or builder_cnt < 2 or gla_needs_dedicated_builder):
            self.last_builder_train_frame = frame
            ctx["cash"] -= g["builderCost"]
            ctx["note"](f"train builder #{builder_cnt + 1} ({g['builder']})")
            b_act: dict[str, Any] = {"type": "build", "template": g["builder"], "softFailOnQueue": True}
            if gla_needs_dedicated_builder and cc_cnt > 0:
                b_act["producerTemplate"] = f"{g['prefix']}GLACommandCenter"
            return b_act

        # 3. Harvester saturation (only when faction prerequisite is actually satisfied!)
        # Mandatory first 2 harvesters on supply_main train with zero excess buffer so Air Force Chinook #2
        # never gets starved by continuous Humvee/infantry spending once WarFactory completes.
        harv_tmpl = g.get("harvester", "")
        harv_cost = int(g.get("harvesterCost", 0))
        harv_prereq_ok = self._harvester_prereq_ready(fac_done)
        max_harv = 4 if self.faction == "usa" else 5
        target_harv = min(max_harv, 2 * supply_done_cnt) if (harv_tmpl and harv_prereq_ok and supply_done_cnt >= 1 and harv_cost > 0) else 0
        if target_harv > 0 and ctx["harvester_cnt"] < target_harv:
            under_two_harv = ctx["harvester_cnt"] < min(2, target_harv)
            harv_gap = 270 if under_two_harv else 420
            harv_pad = 0 if under_two_harv else (500 if tight_opening else 250)
            if (
                (frame - self.last_harvester_train_frame) >= harv_gap
                and cash >= harv_cost + harv_pad
                and (wave_u == 0 or under_two_harv)
            ):
                self.last_harvester_train_frame = frame
                ctx["cash"] -= harv_cost
                ctx["note"](f"train harvester #{ctx['harvester_cnt'] + 1}/{target_harv} ({harv_tmpl})")
                return {"type": "build", "template": harv_tmpl, "softFailOnQueue": True}

        # 4. Proactive Power Plants (USA/China) — never double-queue while a PP is already building unless in active brownout!
        sw_margin = 10 if ("Shared_Superweapons" in self.groups and strat_done and sw_cnt == 0) else 2
        unfinished_pp = max(0, power_cnt - int(done_s.get(g["power"], 0))) if g.get("power") else 0
        in_brownout = not bool(status_doc.get("hasSufficientPower", True))
        if (
            can_build_struct
            and self.faction in ("usa", "china")
            and power_done
            and supply_cnt >= 1
            and (in_brownout or unfinished_pp == 0)
            and self._power_deficit_risk(all_s, status=ctx.get("status"), extra_margin=sw_margin)
        ):
            avail_pp = cash if in_brownout else max(0, cash - initial_emergency_reserve - int(ctx.get("save_reserve", 0)))
            if avail_pp >= g["powerCost"] + (0 if in_brownout else 150) and power_cnt < 14:
                return emit_struct(g["power"], self._next_power_offset(power_cnt), g["powerCost"], f"pp_{power_cnt + 1}")

        # Continuous opening & emergency reserve: keep factoryCost protected even while supply_main is still under construction!
        emergency_reserve = 0
        if harv_tmpl and harv_prereq_ok and supply_done_cnt >= 1 and ctx["harvester_cnt"] == 0 and harv_cost > 0:
            emergency_reserve = harv_cost
            if cash >= harv_cost and (frame - self.last_harvester_train_frame) >= 240:
                self.last_harvester_train_frame = frame
                ctx["cash"] -= harv_cost
                ctx["emergency_reserve"] = emergency_reserve
                ctx["save_reserve"] = 0
                ctx["note"](f"emergency_harvester ({harv_tmpl})")
                return {"type": "build", "template": harv_tmpl, "softFailOnQueue": True}
        elif need_home_supply:
            emergency_reserve = g["supplyCost"]
        elif rax_cnt == 0 and power_done:
            emergency_reserve = g["raxCost"]
        elif "Shared_WarFactoriesArmsDealers" in self.groups and fac_cnt == 0 and supply_cnt >= 1:
            emergency_reserve = g["factoryCost"]
        elif self.faction == "gla" and is_single_dock_layout and frame >= 4500 and builder_cnt > 0 and cc_cnt > 0:
            emergency_reserve = int(g["builderCost"])

        supply_2_eligible = (
            not is_hold_only
            and map_has_safe_second_dock
            and (supply_cnt == 1 or (supply_cnt == 0 and frame >= 3600 and home_boxes <= 0))
            and power_done
            and self.expand_attempts < 2
        )

        save_reserve = 0
        ground_siege_cnt = int(ctx.get("ground_siege_cnt", 0))
        mobile_cnt = int(ctx.get("mobile_combat_cnt", ctx["army_cnt"]))
        garr_inf_cnt = int(ctx.get("garrisoned_inf_cnt", 0))
        def_sec_cnt = int(all_s.get(g["defSec"], 0)) if g.get("defSec") else 1
        def_aa_cnt = int(all_s.get(g["defAA"], 0)) if g.get("defAA") else 1
        turret_cnt = (int(done_s.get(g["defSec"], 0)) if g.get("defSec") else 0) + (
            int(done_s.get(g["defAA"], 0)) if g.get("defAA") else 0
        )
        effective_defenders = mobile_cnt + garr_inf_cnt + (2 * turret_cnt)
        cc_hp_pct = float(ctx.get("cc_hp_pct", float(status_doc.get("commandCenterHpPct", 100.0))))
        single_dock_map = (not supply_2_eligible) and (supply_cnt <= 1)
        safe_to_save = (wave_u == 0) and (cc_hp_pct >= 90.0) and (effective_defenders >= 6)

        # Priority save #0: mandatory 2nd harvester on home Supply Center once prerequisite is online!
        # Priority save #1: keep at least 1 defSec + 1 defAA alive (including rebuilding a destroyed StingerSite / Patriot!).
        need_core_def_save = (
            "Shared_BaseDefenses" in self.groups
            and rax_done
            and (fac_cnt >= 1 or "Shared_WarFactoriesArmsDealers" not in self.groups)
            and (def_sec_cnt < 1 or def_aa_cnt < 1)
        )
        gla_lifeline_only = (
            self.faction == "gla"
            and is_single_dock_layout
            and frame >= 4500
            and builder_cnt > 0
            and cc_cnt > 0
            and emergency_reserve == int(g["builderCost"])
        )
        no_blocking_emerg = (emergency_reserve == 0) or gla_lifeline_only
        if (
            no_blocking_emerg
            and target_harv >= 2
            and ctx["harvester_cnt"] < 2
            and cc_hp_pct >= 70.0
            and wave_u <= 3
        ):
            save_reserve = harv_cost
        elif (
            no_blocking_emerg
            and need_core_def_save
            and cc_hp_pct >= 65.0
            and wave_u <= 3
        ):
            save_reserve = (g["defSecCost"] + 50) if def_sec_cnt < 1 else (g["defAACost"] + 50)
        elif (
            no_blocking_emerg
            and not is_hold_only
            and core_defenses_up
            and supply_2_eligible
            and fac_done
            and (self.faction == "gla" or ctx["harvester_cnt"] >= 2)
            and (
                safe_to_save
                or (home_boxes <= 110 and wave_u <= 1 and cc_hp_pct >= 75.0 and effective_defenders >= 5)
            )
        ):
            save_reserve = g["supplyCost"]
        elif (
            no_blocking_emerg
            and self.mode == "win_sw"
            and "Shared_Superweapons" in self.groups
            and strat_done
            and sw_cnt < 1
            and wave_u <= 2
            and cc_hp_pct >= 75.0
            and effective_defenders >= 6
            and (alt_done or "Shared_AltMoneyBuildings" not in self.groups or cash >= 2500 or supply_cnt >= 2)
        ):
            save_reserve = g["superweaponCost"]
        elif no_blocking_emerg and not is_hold_only and core_defenses_up and safe_to_save:
            strat_req_g = "Shared_BaseDefenses" if self.faction == "china" else "Shared_StrategyBuildings"
            target_alt = 1 if self.faction == "china" else 3
            hacker_tmpl_m = g.get("hacker", "")
            hacker_cnt_m = int(ctx["army_tmpls"].get(hacker_tmpl_m, 0)) if hacker_tmpl_m else 0
            china_hackers_ok = (self.faction != "china") or (not hacker_tmpl_m) or (hacker_cnt_m >= 4)
            siege_ready = (
                ground_siege_cnt >= 2
                or g.get("siege") == g.get("heli")
                or ("Shared_Artillery" not in self.groups and "Tank" not in str(g.get("siege", "")))
            )
            sw_army_ready = (
                (mobile_cnt >= 12 and (ground_siege_cnt >= 3 or g.get("siege") == g.get("heli")))
                or cash >= int(g["superweaponCost"] * 0.65)
            )
            need_gla_second_def_save = (
                self.faction == "gla"
                and is_single_dock_layout
                and "Shared_BaseDefenses" in self.groups
                and rax_done
                and fac_done
                and mobile_cnt >= 7
                and (def_sec_cnt < 2 or def_aa_cnt < 2)
            )
            if supply_2_eligible and fac_done:
                save_reserve = g["supplyCost"]
            elif need_gla_second_def_save:
                save_reserve = (g["defSecCost"] + 250) if def_sec_cnt < 2 else (g["defAACost"] + 250)
                ctx["save_for_second_def"] = True
            elif fac_done and strat_cnt == 0 and strat_req_g in self.groups:
                save_reserve = g["strategyCost"]
            elif (
                strat_done
                and "Shared_AltMoneyBuildings" in self.groups
                and alt_cnt < min(2, target_alt)
                and (single_dock_map or siege_ready)
            ):
                save_reserve = g["altMoneyCost"]
            elif (
                strat_done
                and "Shared_Superweapons" in self.groups
                and sw_cnt < 1
                and (alt_done or "Shared_AltMoneyBuildings" not in self.groups)
                and china_hackers_ok
                and sw_army_ready
            ):
                save_reserve = g["superweaponCost"]

        ctx["emergency_reserve"] = emergency_reserve
        ctx["save_reserve"] = save_reserve

        # 5. War Factory / Arms Dealer (tucked slightly behind CC flank so forward bunkers/tunnels tank incoming waves first)
        if (
            can_build_struct
            and "Shared_WarFactoriesArmsDealers" in self.groups
            and supply_done
            and fac_cnt == 0
            and cash >= g["factoryCost"] + 100
        ):
            return emit_struct(g["factory"], _bot_cc_offset(m, -110, 190), g["factoryCost"], "fac_1", tag="fac_1")

        if not core_defenses_up and "Shared_BaseDefenses" in self.groups:
            return None

        # 6. Second Supply Dock expansion (only once standing army is solid so expansion never feeds an incoming wave!)
        expand_pad = 0 if home_boxes <= 110 else 150
        if (
            can_build_struct
            and supply_2_eligible
            and fac_done
            and (self.faction == "gla" or ctx["harvester_cnt"] >= 2)
            and (frame >= 1800 or cash >= 2200)
            and (frame - self.last_expand_attempt_frame) >= 600
            and (wave_u == 0 or (home_boxes <= 110 and wave_u <= 1))
            and effective_defenders >= 5
            and cash >= g["supplyCost"] + expand_pad
        ):
            self.last_expand_attempt_frame = frame
            self.expand_attempts += 1
            return emit_struct(g["supply"], {"x": sdx, "y": sdy}, g["supplyCost"], "supply_2", tag="supply_2")

        # 7. Tech / Strategy Center / Propaganda Center / Palace
        strat_req = "Shared_BaseDefenses" if self.faction == "china" else "Shared_StrategyBuildings"
        if (
            can_build_struct
            and strat_req in self.groups
            and fac_done
            and strat_cnt == 0
            and cash >= g["strategyCost"] + 150
        ):
            return emit_struct(g["strategy"], _bot_cc_offset(m, -140, -140), g["strategyCost"], "strat_1", tag="strat_1")

        # 8. Second War Factory / Arms Dealer (wait for sw_1 in win_sw mode so SW isn't delayed!)
        sw_pending = self.mode == "win_sw" and "Shared_Superweapons" in self.groups and strat_done and sw_cnt < 1
        if (
            can_build_struct
            and not is_hold_only
            and not sw_pending
            and "Shared_WarFactoriesArmsDealers" in self.groups
            and fac_done
            and fac_cnt == 1
            and frame >= 5400
            and wave_u <= 2
            and (supply_cnt >= 2 or income >= 10000 or cash >= g["factoryCost"] + 1200)
            and cash >= g["factoryCost"] + 600
        ):
            return emit_struct(g["factory"], _bot_cc_offset(m, -120, 310), g["factoryCost"], "fac_2", tag="fac_2")

        # 9. Secondary Income Buildings
        if can_build_struct and "Shared_AltMoneyBuildings" in self.groups and strat_done and not is_hold_only:
            target_alt = 1 if self.faction == "china" else 3
            pad = 150 if alt_cnt < min(2, target_alt) else 400
            if alt_cnt < target_alt and cash >= g["altMoneyCost"] + pad:
                return emit_struct(g["altMoney"], self._next_alt_offset(alt_cnt), g["altMoneyCost"], f"alt_{alt_cnt + 1}")

        # 10. Superweapon (allow under light trickle wave_u <= 2 in win_sw mode & rebuild promptly if lost!)
        sw_wave_ok = (wave_u <= 2) if self.mode == "win_sw" else (wave_u == 0)
        if can_build_struct and "Shared_Superweapons" in self.groups and strat_done and sw_wave_ok:
            sw_target = 2 if g["key"] == "superweapon" else 1
            pad = 100 if sw_cnt == 0 else 550
            if sw_cnt < sw_target and cash >= g["superweaponCost"] + pad:
                return emit_struct(
                    g["superweapon"],
                    _bot_cc_offset(m, -260 - (sw_cnt * 100), -100 - (sw_cnt * 80)),
                    g["superweaponCost"],
                    f"sw_{sw_cnt + 1}",
                    tag=f"sw_{sw_cnt + 1}",
                )

        # 11. China Hackers
        hacker_tmpl = g.get("hacker", "")
        if (
            self.faction == "china"
            and hacker_tmpl
            and "Shared_MiscInfantry" in self.groups
            and rax_done
            and strat_done
            and not is_hold_only
            and (alt_done or ctx["army_cnt"] >= 10)
        ):
            hacker_cnt = int(ctx["army_tmpls"].get(hacker_tmpl, 0))
            target_hackers = 8 if alt_done else 3
            h_pad = 150 if alt_done else 750
            if hacker_cnt < target_hackers and cash >= g["hackerCost"] + h_pad and (frame - self.last_hacker_frame) >= 360:
                self.last_hacker_frame = frame
                ctx["cash"] -= g["hackerCost"]
                ctx["note"](f"train hacker #{hacker_cnt + 1}")
                return {"type": "build", "template": hacker_tmpl, "softFailOnQueue": True}

        return None

    def maybe_urgent_builder(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        act = super().maybe_urgent_builder(ctx)
        if act is not None and self.faction == "gla" and int(ctx.get("cc_cnt", 0)) > 0:
            act = dict(act)
            act["producerTemplate"] = f"{self.g['prefix']}GLACommandCenter"
        return act

    def maybe_capture_or_hack(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        g = self.g
        frame = ctx["frame"]
        army_tmpls = ctx["army_tmpls"]
        wave_u = ctx["wave_u"]
        status_doc = ctx.get("status") or {}
        has_cap = bool(status_doc.get("hasCaptureUpgrade", False))
        live_rifle = int(army_tmpls.get(g["rifle"], 0))
        cap_cooldown = 900 if live_rifle <= 1 else 420
        if (
            has_cap
            and live_rifle > 0
            and ctx["ungarrisoned_inf"] >= 1
            and wave_u <= 4
            and frame >= 1500
            and (frame - self.last_any_capture_frame) >= cap_cooldown
        ):
            anchor = ctx["base_anchor"]
            wc = ctx.get("wave_centroid")
            oil_candidates = []
            other_candidates = []
            has_any_uncaptured_oil = False
            max_dist = 2400.0 if ctx.get("pushing") else 1600.0
            for tb in ctx.get("tech_buildings") or []:
                if tb.get("owner") not in ("neutral", "other"):
                    continue
                tx, ty = float(tb["x"]), float(tb["y"])
                d = _bot_distance(anchor[0], anchor[1], tx, ty)
                if d > max_dist:
                    continue
                is_oil = "Oil" in str(tb.get("template", ""))
                if is_oil:
                    has_any_uncaptured_oil = True
                tid = int(tb["objectId"])
                if self.capture_attempt_count.get(tid, 0) >= 2:
                    continue
                if (frame - self.last_capture_attempt.get(tid, -9999)) < 1500:
                    continue
                if wave_u > 0 and isinstance(wc, dict) and "x" in wc and "y" in wc:
                    if _bot_distance(float(wc["x"]), float(wc["y"]), tx, ty) < 450.0:
                        continue
                if is_oil:
                    oil_candidates.append((d, tb))
                else:
                    other_candidates.append((d, tb))
            chosen_pool = oil_candidates if oil_candidates else ([] if (has_any_uncaptured_oil and frame < 9000) else other_candidates)
            if chosen_pool:
                chosen_pool.sort(key=lambda item: item[0])
                _, tb = chosen_pool[0]
                tid = int(tb["objectId"])
                tx, ty = float(tb["x"]), float(tb["y"])
                self.last_any_capture_frame = frame
                self.last_capture_attempt[tid] = frame
                self.capture_attempt_count[tid] = self.capture_attempt_count.get(tid, 0) + 1
                ctx["note"](f"capture {tb['template']} id={tid}")
                return {
                    "type": "command",
                    "verb": "capture",
                    "template": g["rifle"],
                    "near": {"x": tx, "y": ty},
                    "idleOnly": True,
                    "excludeGarrisoned": True,
                    "canCaptureOnly": True,
                    "maxCount": 1,
                    "targetObjectId": tid,
                    "allowEmptySelector": True,
                    "allowMissingTarget": True,
                    "allowUnable": True,
                }
        # Only fall back to base Lotus/Hacker logic for China; never fall back to unguarded cross-map rifle captures!
        if self.faction == "china":
            return super().maybe_capture_or_hack(ctx)
        return None


def _count_uncaptured_nearby_tech(
    ctx: dict[str, Any],
    max_dist: float = 1600.0,
    attempt_counts: dict[int, int] | None = None,
) -> int:
    anchor = ctx.get("base_anchor")
    if not anchor:
        return 0
    cnt = 0
    for tb in ctx.get("tech_buildings") or []:
        if tb.get("owner") not in ("neutral", "other"):
            continue
        tid = int(tb.get("objectId", -1))
        if attempt_counts is not None and attempt_counts.get(tid, 0) >= 2:
            continue
        tx, ty = float(tb["x"]), float(tb["y"])
        if _bot_distance(anchor[0], anchor[1], tx, ty) <= max_dist:
            cnt += 1
    return cnt


class SweepHardenedDefenseManager(_BaseBotDefenseManager):
    """Enforces emergency_reserve on defenses, prioritizes USA FireBase / GLA TunnelNetwork, preserves capture rifle, and repairs under trickle."""

    def maybe_build_defense(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        if "Shared_BaseDefenses" not in self.groups:
            return None
        g = self.g
        m = self.m
        frame = ctx["frame"]
        cash = ctx["cash"]
        aa_cnt = int(ctx["all_structs"].get(g["defAA"], 0))
        sec_cnt = int(ctx["all_structs"].get(g["defSec"], 0))
        gla_borrow_missing_def1 = (
            self.faction == "gla"
            and ctx["idle_builders"] <= 0
            and int(ctx.get("builder_cnt", 0)) >= 5
            and int(ctx["done_structs"].get(g["supply"], 0)) >= 1
            and (sec_cnt < 1 or aa_cnt < 1)
            and (frame - self.last_def_build_frame) >= 600
        )
        if ctx["idle_builders"] <= 0 and not gla_borrow_missing_def1:
            return None
        if int(ctx["done_structs"].get(g["rax"], 0)) < 1:
            return None
        if (frame - self.last_def_build_frame) < 270:
            return None

        emerg = int(ctx.get("emergency_reserve", 0))
        avail_emerg = max(0, cash - emerg)
        spendable = max(0, cash - emerg - int(ctx.get("save_reserve", 0)))
        avail_def2 = avail_emerg if bool(ctx.get("save_for_second_def")) else spendable

        fac_up = int(ctx["all_structs"].get(g["factory"], 0)) >= 1 or "Shared_WarFactoriesArmsDealers" not in self.groups

        if self.mode in ("def_only", "def_rpg"):
            aa_goal, sec_goal = 7, 3
        elif self.mode in ("win_no_sw", "win_full", "win_sw"):
            # Cap Win-tier static defense drain so cash funds mobile siege army, tech & SWs.
            aa_goal, sec_goal = (2, 2) if self.faction == "gla" else (3, 2)
        else:
            aa_goal = 4 if self.faction == "usa" else (5 if frame < 9000 else 6)
            sec_goal = 3

        aa_offsets = [
            (230, -110),
            (230, 120),
            (290, 0),
            (250, -230),
            (250, 240),
            (180, -300),
            (340, -140),
            (340, 140),
        ]
        sec_offsets = [(160, -150), (160, 160), (240, 10)]

        def emit_def(tmpl: str, fwd: float, rgt: float, cost: int, label: str, *, req_idle: bool = True) -> dict[str, Any]:
            self.last_def_build_frame = frame
            ctx["cash"] -= cost
            ctx["idle_builders"] = max(0, ctx["idle_builders"] - 1)
            ctx["note"](f"build {label} ({tmpl})")
            return {
                "type": "build",
                "template": tmpl,
                "pos": _bot_cc_offset(m, fwd, rgt, anchor_xy=ctx["base_anchor"], use_absolute=(ctx["cc_cnt"] <= 0)),
                "instantComplete": False,
                "autoFindLocation": True,
                "requireIdleBuilder": req_idle,
                "softFailOnPlacement": True,
            }

        if self.faction in ("usa", "gla"):
            # USA FireBase (0 power + anti-infantry cannon + 4 protected Missile Defenders) and
            # GLA TunnelNetwork (heals + anti-ground gun + free RPGs) come FIRST to avoid USA
            # 2-Patriot low-power brown-outs and GLA Stinger infantry snipes!
            if sec_cnt < 1 and avail_emerg >= g["defSecCost"] + 50:
                fwd, rgt = sec_offsets[0]
                return emit_def(g["defSec"], fwd, rgt, g["defSecCost"], "defSec #1", req_idle=(not gla_borrow_missing_def1))
            if aa_cnt < 1 and avail_emerg >= g["defAACost"] + 50:
                fwd, rgt = aa_offsets[0]
                return emit_def(g["defAA"], fwd, rgt, g["defAACost"], "defAA #1", req_idle=(not gla_borrow_missing_def1))
            if gla_borrow_missing_def1:
                return None
            if not fac_up:
                return None
            if sec_cnt < 2 and avail_def2 >= g["defSecCost"] + 250:
                fwd, rgt = sec_offsets[1]
                return emit_def(g["defSec"], fwd, rgt, g["defSecCost"], "defSec #2")
            if aa_cnt < min(2, aa_goal) and avail_def2 >= g["defAACost"] + 250:
                fwd, rgt = aa_offsets[aa_cnt % len(aa_offsets)]
                return emit_def(g["defAA"], fwd, rgt, g["defAACost"], f"defAA #{aa_cnt + 1}")
            if sec_cnt < sec_goal and spendable >= g["defSecCost"] + 350:
                fwd, rgt = sec_offsets[sec_cnt % len(sec_offsets)]
                return emit_def(g["defSec"], fwd, rgt, g["defSecCost"], f"defSec #{sec_cnt + 1}")
            if aa_cnt < aa_goal and spendable >= g["defAACost"] + 450:
                fwd, rgt = aa_offsets[aa_cnt % len(aa_offsets)]
                return emit_def(g["defAA"], fwd, rgt, g["defAACost"], f"defAA #{aa_cnt + 1}")
            return None

        # China: Gattling Cannon shreds infantry & air; strictly respect avail_emerg!
        if aa_cnt < min(2, aa_goal) and avail_emerg >= g["defAACost"] + 100:
            fwd, rgt = aa_offsets[aa_cnt % len(aa_offsets)]
            return emit_def(g["defAA"], fwd, rgt, g["defAACost"], f"defAA #{aa_cnt + 1}")
        if sec_cnt < 1 and avail_emerg >= g["defSecCost"] + 100:
            fwd, rgt = sec_offsets[0]
            return emit_def(g["defSec"], fwd, rgt, g["defSecCost"], "defSec #1")
        if not fac_up:
            return None
        if aa_cnt < aa_goal and spendable >= g["defAACost"] + 450:
            fwd, rgt = aa_offsets[aa_cnt % len(aa_offsets)]
            return emit_def(g["defAA"], fwd, rgt, g["defAACost"], f"defAA #{aa_cnt + 1}")
        if sec_cnt < sec_goal and spendable >= g["defSecCost"] + 450:
            fwd, rgt = sec_offsets[sec_cnt % len(sec_offsets)]
            return emit_def(g["defSec"], fwd, rgt, g["defSecCost"], f"defSec #{sec_cnt + 1}")
        return None

    def maybe_garrison(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        status_doc = ctx.get("status") or {}
        has_cap = bool(status_doc.get("hasCaptureUpgrade", False))
        need_cap_rifle = has_cap and _count_uncaptured_nearby_tech(ctx) > 0
        if not need_cap_rifle:
            return super().maybe_garrison(ctx)
        live_rifle = int((ctx.get("army_tmpls") or {}).get(self.g["rifle"], 0))
        if live_rifle <= 0:
            return super().maybe_garrison(ctx)
        # Keep 1 rifle outside bunkers while nearby tech/oil buildings remain uncaptured.
        shadow_ctx = dict(ctx)
        shadow_tmpls = dict(ctx.get("army_tmpls") or {})
        shadow_tmpls[self.g["rifle"]] = max(0, live_rifle - 1)
        shadow_ctx["army_tmpls"] = shadow_tmpls
        shadow_ctx["ungarrisoned_inf"] = max(0, int(ctx["ungarrisoned_inf"]) - 1)
        return super().maybe_garrison(shadow_ctx)

    def maybe_repair(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        act = super().maybe_repair(ctx)
        if act is not None:
            return act
        # Allow repairing hurt structures (< 80% HP) even during light wave trickle (wave_u <= 3)
        # so continuous 1-2 unit pokes never prevent CommandCenter / Tunnel / ArmsDealer repairs.
        if ctx["idle_builders"] <= 0 or ctx["wave_u"] > 3:
            return None
        frame = ctx["frame"]
        if (frame - self.last_repair_frame) < 360:
            return None
        anchor = ctx["base_anchor"]
        damaged = []
        for s in ctx.get("damaged_structs") or []:
            tname = str(s.get("template", ""))
            if "SneakAttack" in tname or "Hole" in tname:
                continue
            if "x" in s and "y" in s and _bot_distance(anchor[0], anchor[1], float(s["x"]), float(s["y"])) > 1250.0:
                continue
            if float(s.get("hpPct", 100.0)) < 80.0:
                damaged.append(s)
        if not damaged:
            return None
        damaged.sort(key=lambda s: (0 if "CommandCenter" in str(s.get("template", "")) else 1, float(s.get("hpPct", 100.0))))
        tgt = damaged[0]
        tid = int(tgt["objectId"])
        if tid == self.last_repair_id and (frame - self.last_repair_frame) < 720:
            return None
        self.last_repair_frame = frame
        self.last_repair_id = tid
        ctx["idle_builders"] = max(0, ctx["idle_builders"] - 1)
        ctx["note"](f"repair {tgt['template']} id={tid} ({tgt['hpPct']:.0f}%)")
        return {
            "type": "command",
            "verb": "repair",
            "kindOf": "DOZER",
            "idleOnly": True,
            "maxCount": 1,
            "targetObjectId": tid,
            "allowEmptySelector": True,
            "allowMissingTarget": True,
            "allowUnable": True,
        }


class SweepHardenedArmyManager(_BaseBotArmyManager):
    """Prevents opening-bank infantry spam, prevents duplicate RadarVan queueing, and trains bounded capture rifles."""

    def __init__(
        self,
        g: dict[str, Any],
        m: dict[str, Any],
        groups: set[str],
        mode: str,
        upgrade_mode: str = "legacy",
        economy_ref: SweepHardenedEconomyManager | None = None,
    ):
        super().__init__(g, m, groups, mode, upgrade_mode)
        self.economy_ref = economy_ref
        self.last_detector_frame = -9999

    def _maybe_train_capture_rifle(self, ctx: dict[str, Any], spendable_cash: int) -> dict[str, Any] | None:
        g = self.g
        frame = ctx["frame"]
        if (frame - self.last_rax_frame) < 120:
            return None
        done_s = ctx["done_structs"]
        all_s = ctx["all_structs"]
        if int(done_s.get(g["rax"], 0)) < 1:
            return None
        fac_needed = "Shared_WarFactoriesArmsDealers" in self.groups
        if fac_needed and int(all_s.get(g["factory"], 0)) < 1:
            return None
        status_doc = ctx.get("status") or {}
        if not bool(status_doc.get("hasCaptureUpgrade", False)):
            return None
        attempt_counts = getattr(self.economy_ref, "capture_attempt_count", None)
        nearby_tech = _count_uncaptured_nearby_tech(ctx, attempt_counts=attempt_counts)
        if nearby_tech <= 0:
            return None
        want_rifles = 2 if nearby_tech >= 2 and frame >= 4500 else 1
        live_rifle = int((ctx.get("army_tmpls") or {}).get(g["rifle"], 0))
        if live_rifle >= want_rifles:
            return None
        if spendable_cash < int(g["rifleCost"]) + 50:
            return None
        self.last_rax_frame = frame
        ctx["cash"] -= int(g["rifleCost"])
        ctx["note"](f"train capture rifle ({live_rifle}/{want_rifles}) {g['rifle']}")
        return {"type": "build", "template": g["rifle"], "softFailOnQueue": True}

    def maybe_produce_ground(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        g = self.g
        frame = int(ctx["frame"])
        done_s = ctx["done_structs"]
        supply_done = int(done_s.get(g["supply"], 0)) >= 1
        fac_needed = "Shared_WarFactoriesArmsDealers" in self.groups
        fac_done = int(done_s.get(g["factory"], 0)) >= 1
        core_infra_online = supply_done and (fac_done or not fac_needed)

        raw_cash = int(ctx["cash"])
        emergency_reserve = int(ctx.get("emergency_reserve", 0))
        save_reserve = int(ctx.get("save_reserve", 0))
        avail = max(0, raw_cash - emergency_reserve - save_reserve)

        cap_act = self._maybe_train_capture_rifle(ctx, avail)
        if cap_act is not None:
            return cap_act

        # USA anti-armor priority: never let empty-Humvee WarFactory saving starve Missile Defenders below 4 + garrisoned!
        rax_done = int(done_s.get(g["rax"], 0)) >= 1
        live_rocket = int((ctx.get("army_tmpls") or {}).get(g["rocket"], 0))
        garr_inf = int(ctx.get("garrisoned_inf_cnt", 0))
        if (
            self.faction == "usa"
            and "Shared_RocketInfantry" in self.groups
            and rax_done
            and core_infra_online
            and (frame - self.last_rax_frame) >= 120
            and live_rocket < (4 + garr_inf)
            and avail >= int(g["rocketCost"]) + 100
        ):
            self.last_rax_frame = frame
            ctx["cash"] = max(0, raw_cash - int(g["rocketCost"]))
            ctx["note"](f"priority usa anti-tank rocket ({live_rocket}/{4 + garr_inf}) {g['rocket']}")
            return {"type": "build", "template": g["rocket"], "softFailOnQueue": True}

        radar_tmpl = g.get("radar", "") if self.faction == "gla" else g.get("detector", "")
        mask_pending_detector = bool(radar_tmpl) and (frame - self.last_detector_frame) < 900

        if core_infra_online:
            work_ctx = ctx
            if mask_pending_detector:
                work_ctx = dict(ctx)
                masked_tmpls = dict(ctx.get("army_tmpls") or {})
                masked_tmpls[radar_tmpl] = max(1, int(masked_tmpls.get(radar_tmpl, 0)))
                work_ctx["army_tmpls"] = masked_tmpls
            act = super().maybe_produce_ground(work_ctx)
            if work_ctx is not ctx and act is not None:
                ctx["cash"] = work_ctx["cash"]
            if act is not None and radar_tmpl and act.get("template") == radar_tmpl:
                self.last_detector_frame = frame
            return act

        # Before Supply + Factory complete, enforce opening reserves and suppress the $2,200 surplus-cash boost
        # by passing spendable cash capped below 2200 to the base standing-army replenisher.
        capped_avail = min(avail, 2100)
        shadow_ctx = dict(ctx)
        shadow_ctx["cash"] = capped_avail
        shadow_ctx["emergency_reserve"] = 0
        shadow_ctx["save_reserve"] = 0
        if mask_pending_detector:
            masked_tmpls = dict(ctx.get("army_tmpls") or {})
            masked_tmpls[radar_tmpl] = max(1, int(masked_tmpls.get(radar_tmpl, 0)))
            shadow_ctx["army_tmpls"] = masked_tmpls
        act = super().maybe_produce_ground(shadow_ctx)
        if act is not None:
            spent = max(0, capped_avail - int(shadow_ctx["cash"]))
            ctx["cash"] = max(0, raw_cash - spent)
            if radar_tmpl and act.get("template") == radar_tmpl:
                self.last_detector_frame = frame
        return act


class SweepHardenedTacticsManager(_BaseBotTacticsManager):
    """Keeps the standing defensive army guarding home in Hold kits and protects in-flight Oil Derrick captures."""

    def __init__(
        self,
        g: dict[str, Any],
        m: dict[str, Any],
        map_key: str,
        groups: set[str],
        mode: str,
        economy_ref: SweepHardenedEconomyManager | None = None,
    ):
        super().__init__(g, m, map_key, groups, mode)
        self.economy_ref = economy_ref

    def maybe_defend_base(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        act = super().maybe_defend_base(ctx)
        if act is None:
            return None
        last_cap = getattr(self.economy_ref, "last_any_capture_frame", -9999)
        if (int(ctx["frame"]) - int(last_cap)) < 1100 and int(ctx.get("wave_u", 0)) <= 6:
            # Keep active Oil Derrick capture infantry on their capture mission instead of yanking them mid-walk.
            act = dict(act)
            act["idleOnly"] = True
        return act

    def maybe_push_or_ferry(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        # Hold-tier kits (Win == False: no Siege, Strategy/Palace, Air, or SW) hold the home perimeter for 15m
        # instead of suiciding all 18 base defenders across 7-9 mid-map camps into enemy base defenses.
        if self.mode not in ("win_no_sw", "win_full", "win_sw"):
            return None
        return super().maybe_push_or_ferry(ctx)

    def maybe_mid_map_patrol(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        if self.pushing or ctx["wave_u"] > 0:
            return None
        if self.mode in ("baseline", "def_only", "def_rpg"):
            return None
        if not ctx.get("has_core_defenses"):
            return None
        frame = ctx["frame"]
        if frame < 9000:
            return None
        mob = int(ctx.get("mobile_combat_cnt", 0))
        # Require a true home-defense surplus (12+ mobile units) so at least 10 mobile defenders remain home.
        if mob < 12:
            return None
        if (frame - self.last_patrol_frame) < 1800:
            return None
        pts = _BOT_MAP_LANDMARKS.get(self.map_key, {}).get("midMapPatrols")
        if not pts:
            return None
        raw_px, raw_py = pts[self.patrol_idx % len(pts)]
        self.patrol_idx += 1
        self.last_patrol_frame = frame
        ax, ay = ctx["base_anchor"]
        dx = float(raw_px) - float(ax)
        dy = float(raw_py) - float(ay)
        dist = math.hypot(dx, dy)
        is_win_mode = self.mode in ("win_no_sw", "win_full", "win_sw")
        max_perimeter_dist = 550.0 if is_win_mode else 320.0
        if dist > max_perimeter_dist and dist > 1e-6:
            scale = max_perimeter_dist / dist
            px = float(ax) + dx * scale
            py = float(ay) + dy * scale
        else:
            px = float(ax) + dx * 0.45
            py = float(ay) + dy * 0.45
        ctx["note"](f"mid_map_patrol ({mob}mob,2scout) -> ({px:.0f},{py:.0f})")
        return {
            "type": "command",
            "verb": "attack_move",
            "combatOnly": True,
            "groundOnly": True,
            "idleOnly": True,
            "excludeGarrisoned": True,
            "maxCount": 2,
            "pos": {"x": round(px, 1), "y": round(py, 1)},
            "allowEmptySelector": True,
        }


class SweepHardenedMacroBotV2Controller(MacroBotV2Controller):
    """MacroBotV2Controller wired with pure-Zero-Hour opening & home-defense hardening."""

    def __init__(
        self,
        gen_prof: dict[str, Any],
        map_prof: dict[str, Any],
        map_key: str,
        kit: dict[str, Any],
        upgrade_mode: str = "legacy",
        promotion_mode: str = "earned",
    ):
        super().__init__(
            gen_prof,
            map_prof,
            map_key,
            kit,
            upgrade_mode=upgrade_mode,
            promotion_mode=promotion_mode,
        )
        self.economy = SweepHardenedEconomyManager(self.g, self.m, self.groups, self.mode, upgrade_mode)
        self.defense = SweepHardenedDefenseManager(self.g, self.m, self.groups, self.mode)
        self.army = SweepHardenedArmyManager(
            self.g, self.m, self.groups, self.mode, upgrade_mode, economy_ref=self.economy
        )
        self.tactics = SweepHardenedTacticsManager(
            self.g, self.m, map_key, self.groups, self.mode, economy_ref=self.economy
        )

    def next_command(self, status: dict[str, Any] | None) -> dict[str, Any]:
        if status is not None and self.g.get("faction") in ("usa", "gla"):
            all_s = status.get("localStructures") or {}
            if (
                int(all_s.get(self.g["defAA"], 0)) >= 1
                and int(all_s.get(self.g["defSec"], 0)) >= 1
            ):
                self.reached_core_defenses = True
        return super().next_command(status)


def _run_macro_kit(
    gen_prof: dict[str, Any],
    map_key: str,
    map_prof: dict[str, Any],
    kit: dict[str, Any],
    difficulty: str,
    map_out: Path,
    timeout_sec: float,
    stall_timeout_sec: float = 90.0,
    bot_mode: str = "v2",
    initial_cash: int | None = None,
    record_spatial: bool = False,
    telemetry_interval: int = 30,
    supply_yield_copies: int = 0,
    supply_reserve_copies: int = 0,
    discount_copies: int = 0,
    capture_copies: int = 0,
    reinforcement_keys: list[str] | None = None,
    free_upgrade_keys: list[str] | None = None,
    extra_free_upgrade_keys: list[str] | None = None,
    extra_groups: list[str] | None = None,
    force_v3_free_upgrades: bool = False,
    foundry_camps_per_mission: int = 0,
    foundry_seed: int = 0,
) -> dict[str, Any]:
    kit_id = kit["id"]
    eff_kit = dict(kit)
    mobile_hold_fallback: str | None = None
    if kit.get("dynamicMobileHoldGroups"):
        eff_kit["groups"], mobile_hold_fallback = _ap_hold_mobile_exact_groups(gen_prof, map_key)
    elif kit.get("dynamicHoldGroups"):
        eff_kit["groups"] = _ap_hold_exact_groups(gen_prof, map_key)
    else:
        eff_kit["groups"] = list(eff_kit["groups"])
    if extra_groups:
        eff_kit["groups"] = list(dict.fromkeys(eff_kit["groups"] + [g.strip() for g in extra_groups if g.strip()]))
    if force_v3_free_upgrades:
        eff_kit["forceV3FreeUpgrades"] = True
    out_dir = map_out / kit_id
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    scenario_path = map_out / "scenarios" / f"{kit_id}.json"
    scenario_path.parent.mkdir(parents=True, exist_ok=True)

    merged_extra_free_upgs = list(
        dict.fromkeys(
            list(eff_kit.get("extraFreeUpgradeKeys") or [])
            + [k.strip() for k in (extra_free_upgrade_keys or []) if k.strip()]
        )
    )
    promo_mode = eff_kit.get("promotionMode", "earned")
    slot_payload, inbound_payload = build_bridge_payloads(
        gen_prof=gen_prof,
        map_key=map_key,
        seed_id=f"{gen_prof['key']}-{map_key}-{kit_id}-{'ap' if initial_cash is not None else 'retail'}",
        nonce=f"nonce-{gen_prof['key']}-{map_key}-{kit_id}-{'ap' if initial_cash is not None else 'retail'}",
        unlocked_groups=eff_kit["groups"],
        promotion_mode=promo_mode,
        grant_promotions=eff_kit.get("grantPromotions"),
        initial_cash=initial_cash,
        supply_yield_copies=supply_yield_copies,
        supply_reserve_copies=supply_reserve_copies,
        discount_copies=discount_copies,
        capture_copies=capture_copies,
        reinforcement_keys=reinforcement_keys,
        free_upgrade_keys=free_upgrade_keys,
        extra_free_upgrade_keys=merged_extra_free_upgs,
        force_v3_free_upgrades=bool(eff_kit.get("forceV3FreeUpgrades", False)),
        foundry_camps_per_mission=int(foundry_camps_per_mission),
        foundry_seed=int(foundry_seed),
    )
    upgrade_mode = str(inbound_payload.get("upgradeMode", "legacy"))
    granted_upgrade_keys = [
        str(r["groupId"]) for r in inbound_payload.get("receivedItems", []) if r.get("kind") == "grant_upgrade"
    ]

    staged_dir = out_dir / "staged"
    staged_dir.mkdir(parents=True, exist_ok=True)
    slot_file = staged_dir / "Seed-Slot-Data.json"
    inbound_file = staged_dir / "Bridge-Inbound.json"
    slot_file.write_bytes(canonical_slot_data_json(slot_payload).encode("utf-8"))
    inbound_file.write_text(json.dumps(inbound_payload, indent=2) + "\n", encoding="utf-8")

    scenario_doc: dict[str, Any] = {
        "scenarioId": kit_id,
        "description": kit["desc"],
        "map": map_prof["mapName"],
        "playerGeneral": gen_prof["key"],
        "difficulty": difficulty,
        "executionMode": "step_pause",
        "startPaused": True,
        "telemetryIntervalFrames": int(telemetry_interval),
        "maxFrames": int(kit["horizon"]) + 1200,
        "maxWallClockSeconds": int(timeout_sec),
        "initialSeedSlotDataFile": str(slot_file),
        "initialBridgeInboundFile": str(inbound_file),
        "actions": [],
    }
    if record_spatial:
        scenario_doc["recordSpatialTelemetry"] = True
    scenario_path.write_text(json.dumps(scenario_doc, indent=2) + "\n", encoding="utf-8")

    user_data_dir = out_dir / "UserData"
    (user_data_dir / "Save").mkdir(parents=True, exist_ok=True)
    (user_data_dir / "Archipelago").mkdir(parents=True, exist_ok=True)

    exe_path = fixture.DEFAULT_RUNTIME_DIR / "generalszh.exe"
    cmd = [
        str(exe_path),
        "-headless",
        "-noFPSLimit",
        "-userDataDir",
        str(user_data_dir),
        "-apTestFixture",
        str(scenario_path),
        "-apTestOutputDir",
        str(out_dir),
    ]

    stdout_path = out_dir / "process-stdout.log"
    stderr_path = out_dir / "process-stderr.log"
    ctrl_path = out_dir / "step-control.json"
    status_path = out_dir / "step-status.json"

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = 0

    if bot_mode == "v2":
        ctrl: Any = SweepHardenedMacroBotV2Controller(
            gen_prof, map_prof, map_key, eff_kit, upgrade_mode=upgrade_mode, promotion_mode=promo_mode
        )
    else:
        ctrl = FactionMacroController(gen_prof, map_prof, map_key, eff_kit)
    _write_json_atomic(ctrl_path, ctrl.next_command(None))

    observed_windows: list[dict[str, Any]] = []
    seen_hwnds: set[int] = set()
    timed_out = False
    last_ack = 0
    last_status_time = time.monotonic()
    t0 = time.monotonic()

    with stdout_path.open("wb") as out_f, stderr_path.open("wb") as err_f:
        proc = subprocess.Popen(
            cmd,
            cwd=str(fixture.DEFAULT_RUNTIME_DIR),
            stdin=subprocess.DEVNULL,
            stdout=out_f,
            stderr=err_f,
            creationflags=creationflags,
            startupinfo=startupinfo,
        )
        try:
            while True:
                for win in fixture.count_top_level_windows_for_pid(proc.pid):
                    if win["hwnd"] not in seen_hwnds:
                        seen_hwnds.add(win["hwnd"])
                        observed_windows.append(win)

                rc = proc.poll()
                if rc is not None:
                    break
                if (time.monotonic() - t0) > timeout_sec:
                    timed_out = True
                    proc.kill()
                    proc.wait(timeout=10)
                    break

                status = _read_status(status_path)
                if status is not None and bool(status.get("paused")):
                    ack = int(status.get("acknowledgedSequence", 0))
                    if ack == ctrl.seq and ack > last_ack:
                        last_ack = ack
                        last_status_time = time.monotonic()
                        _write_json_atomic(ctrl_path, ctrl.next_command(status))
                elif (time.monotonic() - last_status_time) > stall_timeout_sec:
                    timed_out = True
                    proc.kill()
                    proc.wait(timeout=5)
                    break
                time.sleep(0.02)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)

    elapsed_sec = round(time.monotonic() - t0, 3)
    exit_code = proc.returncode if proc.returncode is not None else -1
    (out_dir / "controller-log.json").write_text(json.dumps(ctrl.log, indent=2) + "\n", encoding="utf-8")
    decision_rows: list[dict[str, Any]]
    if hasattr(ctrl, "decisions"):
        decision_rows = list(ctrl.decisions)
    else:
        decision_rows = [
            {
                "frame": int(row.get("frame", 0)),
                "timeSec": round(int(row.get("frame", 0)) / 30.0, 2),
                "phase": "MACRO",
                "subsystem": "v1",
                "note": str(row.get("action", "")),
                "why": "",
                "actionType": "note",
                "verb": None,
                "template": None,
                "specialPower": None,
                "pos": None,
                "cash": None,
                "armyCount": None,
                "mobileCombatCount": None,
                "waveUnits": None,
                "realizedApm": None,
            }
            for row in ctrl.log
        ]
    with (out_dir / "bot_decisions.jsonl").open("w", encoding="utf-8") as df:
        for drow in decision_rows:
            df.write(json.dumps(drow) + "\n")
    perm_rewards = {
        "supplyYieldCopies": int(supply_yield_copies),
        "supplyReserveCopies": int(supply_reserve_copies),
        "discountCopies": int(discount_copies),
        "captureCopies": int(capture_copies),
        "reinforcementKeys": list(reinforcement_keys or []),
        "freeUpgradeKeys": list(free_upgrade_keys or []),
        "extraFreeUpgradeKeys": merged_extra_free_upgs,
        "extraGroups": list(extra_groups or []),
        "forceV3FreeUpgrades": bool(eff_kit.get("forceV3FreeUpgrades", False)),
    }
    match_meta = {
        "general": gen_prof["key"],
        "generalLabel": gen_prof["label"],
        "faction": gen_prof["faction"],
        "mapKey": map_key,
        "mapName": map_prof["mapName"],
        "kitId": kit_id,
        "kitDesc": eff_kit["desc"],
        "mode": eff_kit["mode"],
        "groups": list(eff_kit["groups"]),
        "promotionMode": promo_mode,
        "grantPromotions": list(eff_kit.get("grantPromotions") or []),
        "upgradeMode": upgrade_mode,
        "grantedUpgradeKeys": granted_upgrade_keys,
        "mobileHoldFallbackReason": mobile_hold_fallback,
        "difficulty": difficulty,
        "cashMode": "ap-floor" if initial_cash is not None else "retail",
        "configuredInitialCash": initial_cash if initial_cash is not None else 13000,
        "permanentRewards": perm_rewards,
        "horizon": int(eff_kit["horizon"]),
        "botVersion": bot_mode,
        "recordSpatialTelemetry": bool(record_spatial),
        "telemetryIntervalFrames": int(telemetry_interval),
    }
    (out_dir / "match_meta.json").write_text(json.dumps(match_meta, indent=2) + "\n", encoding="utf-8")
    if hasattr(ctrl, "stats"):
        stats_doc = dict(ctrl.stats)
        stats_doc["configuredInitialCash"] = initial_cash if initial_cash is not None else 13000
        stats_doc["cashMode"] = "ap-floor" if initial_cash is not None else "retail"
        stats_doc["permanentRewards"] = perm_rewards
        (out_dir / "controller-stats.json").write_text(json.dumps(stats_doc, indent=2) + "\n", encoding="utf-8")

    summary_path = out_dir / "summary.json"
    summary_raw, summary_meta = _read_json_file_strict(summary_path, is_jsonl=False)
    summary_data = summary_raw if isinstance(summary_raw, dict) else {}
    events_path = out_dir / "events.jsonl"
    events_rows, events_meta = _read_json_file_strict(events_path, is_jsonl=True)
    events_count = int(events_meta["lineCount"])
    events_sha256 = str(events_meta["sha256"])
    summary_sha256 = str(summary_meta["sha256"])
    json_retry_count = int(summary_meta["retryCount"]) + int(events_meta["retryCount"])
    json_retried_files = [
        name for name, m in (("summary.json", summary_meta), ("events.jsonl", events_meta))
        if int(m["retryCount"]) > 0
    ]
    unique_keys_ok = bool(summary_meta["ok"]) and bool(events_meta["ok"])
    json_key_error = "; ".join(
        msg for msg in (str(summary_meta["error"]), str(events_meta["error"])) if msg
    )
    purchased_sciences = [
        str(ev.get("detail", ""))[len("purchased science "):].strip()
        for ev in events_rows
        if isinstance(ev, dict)
        and ev.get("event") == "action_executed"
        and ev.get("ok") is True
        and str(ev.get("detail", "")).startswith("purchased science ")
    ]
    if json_retry_count > 0:
        print(
            f"[SWEEP-JSON-RETRY] {gen_prof['key']}:{map_key}:{kit_id} "
            f"jsonRetryCount={json_retry_count} files={json_retried_files} eventsSha256={events_sha256[:12]}",
            file=sys.stderr,
            flush=True,
        )

    # Evaluate opening base-ring (750u) clearance and live opening aggro-leak telemetry (f <= 3600).
    base_ring_u = 750.0
    opening_max_frame = 3600
    min_guard_dist: float | None = None
    min_live_opening_dist: float | None = None
    guards_inside_ring: dict[str, float] = {}
    opening_aggro_leaks: dict[str, dict[str, Any]] = {}
    for ev in events_rows:
        if not isinstance(ev, dict) or ev.get("event") != "telemetry":
            continue
        frame_i = int(ev.get("frame", -1))
        ba = ev.get("baseAnchor")
        if not isinstance(ba, dict) or "x" not in ba or "y" not in ba:
            continue
        bx, by = float(ba["x"]), float(ba["y"])
        units = ((ev.get("spawnedChecks") or {}).get("units")) or []
        for u in units:
            if not isinstance(u, dict):
                continue
            cid = str(u.get("checkId") or u.get("clusterId") or "")
            gx, gy = float(u.get("guardX", 0.0)), float(u.get("guardY", 0.0))
            ux, uy = float(u.get("x", gx)), float(u.get("y", gy))
            gd = math.hypot(gx - bx, gy - by)
            ld = math.hypot(ux - bx, uy - by)
            if min_guard_dist is None or gd < min_guard_dist:
                min_guard_dist = gd
            if gd < base_ring_u and cid not in guards_inside_ring:
                guards_inside_ring[cid] = round(gd, 1)
            if 0 <= frame_i <= opening_max_frame:
                if min_live_opening_dist is None or ld < min_live_opening_dist:
                    min_live_opening_dist = ld
                if ld < base_ring_u and cid not in opening_aggro_leaks:
                    opening_aggro_leaks[cid] = {
                        "frame": frame_i,
                        "clusterId": str(u.get("clusterId", "")),
                        "tier": str(u.get("tier", "")),
                        "liveDist": round(ld, 1),
                        "guardDist": round(gd, 1),
                        "driftFromGuard": round(math.hypot(ux - gx, uy - gy), 1),
                    }
    opening_aggro_check = {
        "baseRingRadius": base_ring_u,
        "openingMaxFrame": opening_max_frame,
        "foundryCampsPerMission": int(foundry_camps_per_mission),
        "foundrySeed": int(foundry_seed),
        "configuredCampsOnMap": len(slot_payload["maps"][map_key]["clusters"]),
        "minGuardDistFromBase": round(min_guard_dist, 1) if min_guard_dist is not None else None,
        "minLiveOpeningDistFromBase": round(min_live_opening_dist, 1) if min_live_opening_dist is not None else None,
        "guardsInsideBaseRing": guards_inside_ring,
        "openingAggroLeakCount": len(opening_aggro_leaks),
        "openingAggroLeaks": opening_aggro_leaks,
    }

    receipt = {
        "scenarioId": kit_id,
        "scenarioPath": str(scenario_path),
        "outputDir": str(out_dir),
        "userDataDir": str(user_data_dir),
        "passed": (not timed_out and exit_code == 0 and bool(summary_data.get("passed")) and len(observed_windows) == 0 and unique_keys_ok),
        "exitCode": exit_code,
        "timedOut": timed_out,
        "wallClockSeconds": elapsed_sec,
        "observedTopLevelWindows": len(observed_windows),
        "observedWindowsDetail": observed_windows,
        "eventsLineCount": events_count,
        "eventsSha256": events_sha256,
        "summarySha256": summary_sha256,
        "jsonRetryCount": json_retry_count,
        "jsonRetriedFiles": json_retried_files,
        "uniqueJsonKeysVerified": unique_keys_ok,
        "jsonKeyError": json_key_error,
        "sciencesPurchased": len(purchased_sciences),
        "purchasedSciences": purchased_sciences,
        "mobileHoldFallbackReason": mobile_hold_fallback,
        "openingAggroCheck": opening_aggro_check,
        "summary": summary_data,
    }
    (out_dir / "runner-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def _score_medium_camp_reach(
    map_key: str | None,
    medium_reach: dict[str, Any] | None,
    outcome: str,
) -> dict[str, Any]:
    raw = medium_reach if isinstance(medium_reach, dict) else {}
    raw_clusters = raw.get("clusters") or []
    clusters_out: list[dict[str, Any]] = []
    on_total = 0
    on_reached = 0
    off_total = 0
    off_reached = 0
    on_dists: list[float] = []
    mk = (map_key or "").strip().lower()
    for c in raw_clusters:
        if not isinstance(c, dict):
            continue
        cy = float(c.get("y", 0.0))
        is_off_island = (mk == "superweapon" and cy > 1340.0)
        is_reached = bool(c.get("reached", False))
        min_d = c.get("minDist")
        if is_off_island:
            off_total += 1
            if is_reached:
                off_reached += 1
        else:
            on_total += 1
            if is_reached:
                on_reached += 1
            if min_d is not None:
                on_dists.append(float(min_d))
        item = dict(c)
        item["onIsland"] = not is_off_island
        clusters_out.append(item)

    total = on_total + off_total
    reached = on_reached + off_reached
    all_reached = (total == 0 or reached == total)
    if on_total == 0:
        all_on_island: bool | None = None
        hold_reach = False
        hold_score = "N/A (0 med)" if outcome == "HELD_HORIZON" else outcome
    else:
        all_on_island = (on_reached == on_total)
        hold_reach = bool(outcome == "HELD_HORIZON" and all_on_island)
        hold_score = "HOLD_REACH" if hold_reach else ("HELD_ONLY" if outcome == "HELD_HORIZON" else outcome)
    return {
        "total": total,
        "reached": reached,
        "allReached": all_reached,
        "threshold": float(raw.get("threshold", 300.0)),
        "onIslandTotal": on_total,
        "onIslandReached": on_reached,
        "allOnIslandReached": all_on_island,
        "offIslandTotal": off_total,
        "offIslandReached": off_reached,
        "offIslandRequiresWaterCross": off_total > 0,
        "minOnIslandDist": round(min(on_dists), 1) if on_dists else None,
        "holdReach": hold_reach,
        "holdScore": hold_score,
        "clusters": clusters_out,
    }


def _analyze_run_dir(run_dir: Path, label: str, map_key: str | None = None) -> dict[str, Any] | None:
    events_p = run_dir / "events.jsonl"
    if not events_p.is_file():
        return None
    receipt_p = run_dir / "runner-receipt.json"
    summary_p = run_dir / "summary.json"
    meta_p = run_dir / "match_meta.json"
    receipt = json.loads(receipt_p.read_text(encoding="utf-8")) if receipt_p.is_file() else {}
    summary_raw, summary_meta = _read_json_file_strict(summary_p, is_jsonl=False)
    summary = summary_raw if isinstance(summary_raw, dict) else {}
    meta = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.is_file() else {}
    events_raw, events_meta = _read_json_file_strict(events_p, is_jsonl=True)
    events = [e for e in events_raw if isinstance(e, dict)]
    stats_p = run_dir / "controller-stats.json"
    ctrl_stats = json.loads(stats_p.read_text(encoding="utf-8")) if stats_p.is_file() else {}

    events_sha256 = str(receipt.get("eventsSha256") or events_meta["sha256"])
    json_retry_count = int(receipt.get("jsonRetryCount", 0)) + int(summary_meta["retryCount"]) + int(events_meta["retryCount"])
    # If receipt recorded a digest, never silently ignore post-write drift.
    if receipt.get("eventsSha256") and events_meta["sha256"] and receipt["eventsSha256"] != events_meta["sha256"]:
        print(
            f"[JSON-INTEGRITY-MISMATCH] {events_p}: receipt={receipt['eventsSha256'][:12]} "
            f"actual={events_meta['sha256'][:12]}",
            file=sys.stderr,
            flush=True,
        )

    tel = [e for e in events if e.get("event") == "telemetry"]
    kills = [e for e in events if e.get("event") == "check_kill"]
    actions = [e for e in events if e.get("event") == "action_executed"]
    end_ev = next((e for e in reversed(events) if e.get("event") == "scenario_end"), {})
    in_game_tel = [e for e in tel if int(e.get("frame", 0)) >= 30]
    first_tel = in_game_tel[0] if in_game_tel else (tel[0] if tel else {})
    initial_cash_obs = ctrl_stats.get("initialCashObserved")
    if initial_cash_obs is None and first_tel:
        initial_cash_obs = int(first_tel.get("cash", 0))
    is_victory = bool(
        end_ev.get("victorious") is True
        or ((end_ev.get("counters") or {}).get("victory") is True)
        or (((summary.get("telemetry") or {}).get("counters") or {}).get("victory") is True)
    )
    is_defeat = bool(
        end_ev.get("victorious") is False
        or ((end_ev.get("counters") or {}).get("defeat") is True)
        or (((summary.get("telemetry") or {}).get("counters") or {}).get("defeat") is True)
    )

    first_pressure = next(
        (int(e["frame"]) for e in in_game_tel if int((e.get("enemyWavePressureNearBase") or {}).get("unitCount", 0)) > 0),
        None,
    )
    peak_wave_u = max(
        ((int((e.get("enemyWavePressureNearBase") or {}).get("unitCount", 0)),
          int((e.get("enemyWavePressureNearBase") or {}).get("totalCost", 0)),
          int(e["frame"])) for e in in_game_tel),
        default=(0, 0, 0),
    )
    wave_templates_peak: dict[str, int] = {}
    for e in in_game_tel:
        tmap = (e.get("enemyWavePressureNearBase") or {}).get("templates") or {}
        if isinstance(tmap, dict):
            for tname, tcnt in tmap.items():
                ci = int(tcnt)
                if ci > wave_templates_peak.get(tname, 0):
                    wave_templates_peak[tname] = ci
    end_tel = end_ev if "commandCenterCount" in end_ev else (summary.get("telemetry") or {})
    final_snap = end_tel if end_tel else (in_game_tel[-1] if in_game_tel else {})
    final_frame = int(summary.get("finalFrame", end_ev.get("frame", 0)))
    all_tel_with_end = [*in_game_tel, final_snap] if end_tel else in_game_tel
    min_cc_hp = min((float(e.get("commandCenterHpPct", 0.0)) for e in all_tel_with_end), default=0.0)
    final_cc_hp = float(final_snap.get("commandCenterHpPct", 0.0))
    cc_dead_frame = next(
        (int(e["frame"]) for e in in_game_tel if int(e.get("commandCenterCount", 1)) == 0),
        None,
    )
    if cc_dead_frame is None and final_snap and int(final_snap.get("commandCenterCount", 1)) == 0:
        cc_dead_frame = int(final_snap.get("logicFrame", final_snap.get("frame", final_frame)))
    final_prod_cnt = int(final_snap.get("productionBuildingCount", 0))
    supply_income = int(final_snap.get("supplyIncomeTotal", 0))
    money_spent = int(final_snap.get("moneySpentTotal", 0))
    cash_final = int(final_snap.get("cash", 0))
    min_cash = min((int(e.get("cash", 0)) for e in all_tel_with_end), default=None)
    peak_army_cnt = max((int(e.get("armyCount", 0)) for e in in_game_tel), default=0)
    peak_army_cost = max((int(e.get("armyTotalCost", 0)) for e in in_game_tel), default=0)
    peak_mobile_cnt = max((int(e.get("mobileCombatCount", 0)) for e in in_game_tel), default=0)
    peak_mobile_cost = max((int(e.get("mobileCombatCost", 0)) for e in in_game_tel), default=0)
    peak_wave_top_templates = [
        {"template": tname, "count": int(tcnt)}
        for tname, tcnt in sorted(wave_templates_peak.items(), key=lambda kv: (-int(kv[1]), kv[0]))[:5]
    ]
    configured_initial_cash = meta.get("configuredInitialCash", ctrl_stats.get("configuredInitialCash", 13000))
    initial_cash_match = (
        int(configured_initial_cash) == int(initial_cash_obs)
        if configured_initial_cash is not None and initial_cash_obs is not None
        else None
    )
    win_30m = bool(is_victory and final_frame <= 54000)
    oil_captures = int(ctrl_stats.get("techCaptureOrders", 0))
    oil_captures_executed = sum(
        1 for a in actions
        if a.get("ok") is True and str(a.get("verb", "")).lower() == "capture"
    )
    garrisons = int(ctrl_stats.get("garrisonOrders", 0))
    repairs = int(ctrl_stats.get("repairOrders", 0))
    powers_fired = int(ctrl_stats.get("superweaponOrPowerOrders", 0))
    purchased_sciences = [
        str(a.get("detail", ""))[len("purchased science "):].strip()
        for a in actions
        if a.get("ok") is True and str(a.get("detail", "")).startswith("purchased science ")
    ]
    sciences_purchased = len(purchased_sciences) if purchased_sciences else int(receipt.get("sciencesPurchased", 0))
    observed_windows = int(receipt.get("observedTopLevelWindows", 0))

    tier_kills = {"easy": 0, "medium": 0, "hard": 0}
    for k in kills:
        t = str(k.get("tier", "medium")).lower()
        if t in tier_kills:
            tier_kills[t] += 1

    hard_hps: list[float] = []
    for e in in_game_tel:
        for u in (e.get("spawnedChecks") or {}).get("units") or []:
            if str(u.get("tier", "")).lower() == "hard":
                hard_hps.append(float(u.get("hpPct", 100.0)))
    min_hard_hp_pct = round(min(hard_hps), 1) if hard_hps else (0.0 if tier_kills["hard"] > 0 else None)

    sc_final = (final_snap or (tel[-1] if tel else {})).get("spawnedChecks") or {}
    rid = run_dir.name

    # Extract enter/evacuate transport diagnostics for breach probes
    transport_notes = [
        {"frame": int(a.get("frame", 0)), "detail": str(a.get("detail", ""))}
        for a in actions
        if str(a.get("detail", "")).startswith(("enter issued", "evacuate issued"))
    ]

    if is_victory:
        outcome = f"VICTORY ({final_frame/1800:.2f}m)"
    elif is_defeat:
        outcome = f"DEFEAT ({final_frame/1800:.2f}m)"
    elif cc_dead_frame is not None and final_prod_cnt == 0:
        outcome = f"BASE_WIPED ({cc_dead_frame/1800:.2f}m)"
    elif cc_dead_frame is not None:
        outcome = f"CC_LOST ({cc_dead_frame/1800:.2f}m)"
    elif receipt.get("passed") and "smoke" in rid:
        outcome = "SMOKE_OK"
    elif receipt.get("passed") and "probe" in rid:
        outcome = "PROBE_OK"
    elif receipt.get("passed") and final_cc_hp > 0:
        outcome = "HELD_HORIZON"
    elif receipt.get("timedOut"):
        outcome = "TIMED_OUT"
    else:
        outcome = "FAILED"

    eff_map_key = map_key or meta.get("mapKey") or meta.get("map")
    if not eff_map_key:
        ms = str(summary.get("mapSpec") or meta.get("mapName") or "").strip().lower()
        for mk_cand, mp_cand in MAP_PROFILES.items():
            if ms in (mk_cand, str(mp_cand.get("mapName", "")).lower()):
                eff_map_key = mk_cand
                break
    raw_med_reach = summary.get("mediumCampReach") or end_ev.get("mediumCampReach") or {}
    med_reach = _score_medium_camp_reach(eff_map_key, raw_med_reach, outcome)
    held_only = bool(
        outcome == "HELD_HORIZON"
        and not med_reach["holdReach"]
        and int(med_reach.get("onIslandTotal", 0)) > 0
    )

    # Reconstruct exact staged items/groups for ap_logic_v2.explain_mission() confusion matrix.
    eff_gen_key = str(meta.get("general") or "")
    if not eff_gen_key and summary.get("playerGeneral") is not None:
        pg = int(summary["playerGeneral"])
        for gk, gp in GENERAL_PROFILES.items():
            if gp["id"] == pg:
                eff_gen_key = gk
                break
    eff_mode = str(meta.get("mode") or ("smoke" if "smoke" in rid else ("breach_probe" if "probe" in rid else "hold_combined")))
    eff_groups = list(meta.get("groups") or [])
    eff_upgs = list(meta.get("grantedUpgradeKeys") or [])
    eff_promos = list(meta.get("grantPromotions") or [])
    eff_promo_mode = str(meta.get("promotionMode") or "earned")
    eff_perm = meta.get("permanentRewards") or ctrl_stats.get("permanentRewards") or {}
    eff_sy = int(eff_perm.get("supplyYieldCopies", 0))
    eff_sr = int(eff_perm.get("supplyReserveCopies", 0))
    staged_in_p = run_dir / "staged" / "Bridge-Inbound.json"
    if (not eff_groups or (not eff_upgs and not eff_promos)) and staged_in_p.is_file():
        try:
            staged_in = json.loads(staged_in_p.read_text(encoding="utf-8"))
            if not eff_groups:
                eff_groups = list(staged_in.get("unlockedGroupIds") or [])
            rec_items = staged_in.get("receivedItems") or []
            if not eff_upgs:
                eff_upgs = [str(r["groupId"]) for r in rec_items if r.get("kind") == "grant_upgrade"]
            if not eff_promos:
                eff_promos = [str(r["groupId"]) for r in rec_items if r.get("kind") == "grant_promotion"]
            if "promotionMode" in staged_in:
                eff_promo_mode = str(staged_in["promotionMode"])
            if eff_sy == 0:
                eff_sy = sum(1 for r in rec_items if r.get("kind") == "grant_supply" and r.get("groupId") == "supply_yield")
            if eff_sr == 0:
                eff_sr = sum(1 for r in rec_items if r.get("kind") == "grant_supply" and r.get("groupId") == "supply_reserve")
        except (OSError, json.JSONDecodeError, ValueError):
            pass
    eff_cash_mode = str(ctrl_stats.get("cashMode", meta.get("cashMode", "retail")))
    logic_eval = _evaluate_run_logic_v2(
        general_key=eff_gen_key,
        map_key=str(eff_map_key or ""),
        mode=eff_mode,
        groups=eff_groups,
        granted_upgrade_keys=eff_upgs,
        grant_promotions=eff_promos,
        promotion_mode=eff_promo_mode,
        cash_mode=eff_cash_mode,
        configured_initial_cash=int(configured_initial_cash) if configured_initial_cash is not None else None,
        supply_yield_copies=eff_sy,
        supply_reserve_copies=eff_sr,
        outcome=outcome,
        is_victory=is_victory,
    )

    return {
        "runId": rid,
        "label": label,
        "passed": bool(receipt.get("passed")),
        "victory": is_victory,
        "win30m": win_30m,
        "defeat": is_defeat,
        "exitCode": receipt.get("exitCode"),
        "timedOut": bool(receipt.get("timedOut")),
        "observedTopLevelWindows": observed_windows,
        "windowsZero": observed_windows == 0,
        "wallClockSeconds": receipt.get("wallClockSeconds"),
        "finalFrame": final_frame,
        "durationMinutes": round(final_frame / 1800.0, 2),
        "telemetryIntervalFrames": int(meta.get("telemetryIntervalFrames", summary.get("telemetryIntervalFrames", 30))),
        "outcome": outcome,
        "holdReach": med_reach["holdReach"],
        "heldOnly": held_only,
        "holdScore": med_reach["holdScore"],
        "mediumCampReach": med_reach,
        "cashMode": eff_cash_mode,
        "configuredInitialCash": configured_initial_cash,
        "initialCashObserved": initial_cash_obs,
        "initialCashMatch": initial_cash_match,
        "realizedApm": ctrl_stats.get("realizedApm"),
        "totalOrders": ctrl_stats.get("totalOrders"),
        "techCaptureOrders": oil_captures,
        "oilCaptures": oil_captures,
        "oilCapturesExecuted": oil_captures_executed,
        "repairOrders": repairs,
        "repairs": repairs,
        "garrisonOrders": garrisons,
        "garrisons": garrisons,
        "superweaponOrPowerOrders": powers_fired,
        "powersFired": powers_fired,
        "sciencesPurchased": sciences_purchased,
        "purchasedSciences": purchased_sciences,
        "mobileHoldFallbackReason": meta.get("mobileHoldFallbackReason", receipt.get("mobileHoldFallbackReason")),
        "logicLegal": logic_eval["logicLegal"],
        "logicTargetStage": logic_eval["logicTargetStage"],
        "logicExpectedOpening": logic_eval["logicExpectedOpening"],
        "logicExpectedHold": logic_eval["logicExpectedHold"],
        "logicExpectedWin": logic_eval["logicExpectedWin"],
        "logicHoldEconomyCredit": logic_eval["logicHoldEconomyCredit"],
        "logicMissing": logic_eval["logicMissing"],
        "logicVerdictClass": logic_eval["logicVerdictClass"],
        "scoutScanOrders": ctrl_stats.get("scoutScanOrders", 0),
        "patrolOrders": ctrl_stats.get("patrolOrders", 0),
        "firstWaveMin": round(first_pressure / 1800.0, 2) if first_pressure is not None else None,
        "peakWaveUnits": peak_wave_u[0],
        "peakWaveCost": peak_wave_u[1],
        "peakWaveTopTemplates": peak_wave_top_templates,
        "enemyWaveTemplatesPeak": dict(sorted(wave_templates_peak.items())),
        "minCash": min_cash,
        "minCcHpPct": round(min_cc_hp, 1),
        "finalCcHpPct": round(final_cc_hp, 1),
        "finalProdCount": final_prod_cnt,
        "supplyIncomeTotal": supply_income,
        "moneySpentTotal": money_spent,
        "cashFinal": cash_final,
        "peakArmyCount": peak_army_cnt,
        "peakArmyCost": peak_army_cost,
        "peakMobileCombatCount": peak_mobile_cnt,
        "peakMobileCombatCost": peak_mobile_cost,
        "spawnedChecksTotal": int(sc_final.get("total", 0)),
        "spawnedChecksAlive": int(sc_final.get("alive", 0)),
        "killsByTier": tier_kills,
        "killsTotal": len(kills),
        "minHardCheckHpPct": min_hard_hp_pct,
        "jsonRetryCount": json_retry_count,
        "eventsSha256": events_sha256,
        "transportNotes": transport_notes,
        "failedActions": [
            {"frame": int(a.get("frame", 0)), "type": a.get("actionType"), "detail": a.get("detail")}
            for a in actions if a.get("ok") is False
        ],
    }


def _write_map_report(gen_prof: dict[str, Any], map_key: str, map_prof: dict[str, Any], difficulty: str, kits: list[dict[str, Any]], map_out: Path) -> dict[str, Any]:
    rows = []
    seen_ids: set[str] = set()
    # Merge any previously completed kit subdirs in canonical _kit_defs order so partial re-runs preserve full tables.
    ordered_kits = list(_kit_defs(gen_prof))
    kit_desc_by_id = {k["id"]: k["desc"] for k in ordered_kits}
    for k in kits:
        kit_desc_by_id[k["id"]] = k["desc"]
    for k in ordered_kits:
        kid = k["id"]
        if kid in seen_ids:
            continue
        row = _analyze_run_dir(map_out / kid, kit_desc_by_id.get(kid, kid), map_key=map_key)
        if row is not None:
            rows.append(row)
            seen_ids.add(kid)
    max_windows = max((int(r["observedTopLevelWindows"] or 0) for r in rows), default=0)
    total_json_retries = sum(int(r.get("jsonRetryCount", 0)) for r in rows)
    cash_mismatches = sum(1 for r in rows if r.get("initialCashMatch") is False)
    all_passed = bool(rows) and all(r["passed"] for r in rows)
    telemetry_intervals = sorted({int(r.get("telemetryIntervalFrames", 30)) for r in rows})
    confusion = _tally_confusion_matrix(rows)
    summary_obj = {
        "general": gen_prof["key"],
        "generalLabel": gen_prof["label"],
        "faction": gen_prof["faction"],
        "map": map_key,
        "mapName": map_prof["mapName"],
        "difficulty": difficulty,
        "passed": all_passed,
        "totalRuns": len(rows),
        "maxObservedTopLevelWindows": max_windows,
        "totalJsonRetryCount": total_json_retries,
        "initialCashMismatches": cash_mismatches,
        "telemetryIntervalsFrames": telemetry_intervals,
        "logicConfusionMatrix": confusion,
        "runs": rows,
    }
    (map_out / "sweep_summary.json").write_text(json.dumps(summary_obj, indent=2) + "\n", encoding="utf-8")

    ti_label = ",".join(f"{t}f" for t in telemetry_intervals) if telemetry_intervals else "-"
    cm_txt = (
        f"TP={confusion['TRUE_POSITIVE']} TN={confusion['TRUE_NEGATIVE']} "
        f"**FP={confusion['LOGIC_FALSE_POSITIVE']}** FN={confusion['LOGIC_FALSE_NEGATIVE']} NA={confusion['NA']}"
    )
    lines = [
        f"# Headless Balance Sweep: {gen_prof['label']} (`{gen_prof['key']}`) vs. `{map_prof['mapName']}` (`{map_key}`)",
        "",
        f"- **Difficulty**: `{difficulty}` | **Telemetry Interval**: `{ti_label}` *(pass `--telemetry-interval 90` for leaner 72/72 sweeps; zero AI/sim speed change)*",
        f"- **Runs**: {len(rows)} | **All Passed**: `{all_passed}` | **Max OS Windows**: `{max_windows}` | **JSON Retries**: `{total_json_retries}` | **InitCash Mismatches**: `{cash_mismatches}`",
        f"- **Logic v2 Confusion Matrix**: {cm_txt}",
        "",
        "| Run | Outcome | `HOLD_REACH` | `HELD_ONLY` | `Win30m` | `VICTORY` | Logic (O/H/W) | `logicVerdictClass` | AP kills (E/M/H) | `oilCaptures` | `garrisons` | `repairs` | `powersFired` | `sciencesPurchased` | `peakWaveCost` + top templates | `realizedApm` | `minCash` | `initCash` | `jsonRetryCount` | `eventsSha256` | `windows==0` |",
        "| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :--- | :---: | ---: | ---: | ---: | ---: | ---: | :--- | ---: | ---: | :---: | ---: | :--- | :---: |",
    ]
    for r in rows:
        k = r["killsByTier"]
        mr = r.get("mediumCampReach") or {}
        if r["outcome"] == "HELD_HORIZON":
            on_r = int(mr.get("onIslandReached", 0))
            on_t = int(mr.get("onIslandTotal", 0))
            off_r = int(mr.get("offIslandReached", 0))
            off_t = int(mr.get("offIslandTotal", 0))
            off_txt = f" (+{off_r}/{off_t} off-isl)" if off_t > 0 else ""
            if on_t == 0:
                hold_cell = f"N/A (0 med){off_txt}"
            else:
                md = mr.get("minOnIslandDist")
                md_txt = f", {md:.0f}u" if md is not None else ""
                hold_cell = f"{mr.get('holdScore', 'HELD_ONLY')} ({on_r}/{on_t}{md_txt}){off_txt}"
        elif int(mr.get("onIslandTotal", 0)) == 0 and r.get("victory"):
            hold_cell = "N/A (0 med)"
        else:
            hold_cell = "-"
        held_only_cell = "YES" if r.get("heldOnly") else "NO"
        win30_cell = "YES" if r.get("win30m") else "NO"
        vic_cell = "YES" if r.get("victory") else "NO"
        wave_cell = _format_peak_wave_cell(
            int(r.get("peakWaveCost", 0)),
            int(r.get("peakWaveUnits", 0)),
            list(r.get("peakWaveTopTemplates") or []),
        )
        apm_val = r.get("realizedApm")
        apm_cell = f"{float(apm_val):.2f}" if apm_val is not None else "-"
        min_cash_val = r.get("minCash")
        min_cash_cell = f"${int(min_cash_val):,}" if min_cash_val is not None else "-"
        cfg_c = r.get("configuredInitialCash")
        obs_c = r.get("initialCashObserved")
        if r.get("initialCashMatch") is True:
            ic_cell = f"OK (${int(obs_c):,})"
        elif r.get("initialCashMatch") is False:
            ic_cell = f"MISMATCH ({cfg_c}!={obs_c})"
        else:
            ic_cell = "-"
        sha_val = str(r.get("eventsSha256") or "")
        sha_cell = f"`{sha_val[:12]}`" if sha_val else "-"
        win0_cell = "OK (0)" if r.get("windowsZero") else f"FAIL ({r.get('observedTopLevelWindows')})"
        eo = "Y" if r.get("logicExpectedOpening") else ("N" if r.get("logicExpectedOpening") is False else "-")
        eh = "Y" if r.get("logicExpectedHold") else ("N" if r.get("logicExpectedHold") is False else "-")
        ew = "Y" if r.get("logicExpectedWin") else ("N" if r.get("logicExpectedWin") is False else "-")
        logic_ohw = f"{eo}/{eh}/{ew}"
        verdict_cell = str(r.get("logicVerdictClass") or "-")
        if verdict_cell == "LOGIC_FALSE_POSITIVE":
            verdict_cell = "**LOGIC_FALSE_POSITIVE**"
        lines.append(
            f"| `{r['runId']}` | {r['outcome']} | {hold_cell} | {held_only_cell} | {win30_cell} | {vic_cell} | "
            f"{logic_ohw} | {verdict_cell} | "
            f"{k['easy']}/{k['medium']}/{k['hard']} | {int(r.get('oilCaptures', 0))} | "
            f"{int(r.get('garrisons', 0))} | {int(r.get('repairs', 0))} | {int(r.get('powersFired', 0))} | "
            f"{int(r.get('sciencesPurchased', 0))} | "
            f"{wave_cell} | {apm_cell} | {min_cash_cell} | {ic_cell} | {int(r.get('jsonRetryCount', 0))} | "
            f"{sha_cell} | {win0_cell} |"
        )
    for r in rows:
        if r["transportNotes"] or r["failedActions"] or r.get("mobileHoldFallbackReason"):
            lines.append("")
            lines.append(f"### `{r['runId']}` Diagnostics")
            if r.get("mobileHoldFallbackReason"):
                lines.append(f"- Mobile Hold fallback: {r['mobileHoldFallbackReason']}")
            for tn in r["transportNotes"]:
                lines.append(f"- `f={tn['frame']}` {tn['detail']}")
            for fa in r["failedActions"][:3]:
                lines.append(f"- FAIL `f={fa['frame']}` {fa['type']}: {fa['detail']}")
    (map_out / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary_obj


def _write_general_rollup(gen_prof: dict[str, Any], difficulty: str, map_summaries: list[dict[str, Any]], out_dir: Path) -> dict[str, Any]:
    max_windows = max((int(m["maxObservedTopLevelWindows"] or 0) for m in map_summaries), default=0)
    total_runs = sum(int(m["totalRuns"]) for m in map_summaries)
    passed_runs = sum(sum(1 for r in m["runs"] if r["passed"]) for m in map_summaries)
    total_json_retries = sum(int(m.get("totalJsonRetryCount", 0)) for m in map_summaries)
    cash_mismatches = sum(int(m.get("initialCashMismatches", 0)) for m in map_summaries)
    all_rows = [r for m in map_summaries for r in m.get("runs", [])]
    confusion = _tally_confusion_matrix(all_rows)
    rollup = {
        "general": gen_prof["key"],
        "generalLabel": gen_prof["label"],
        "faction": gen_prof["faction"],
        "difficulty": difficulty,
        "mapsCompleted": len(map_summaries),
        "totalRuns": total_runs,
        "passedRuns": passed_runs,
        "maxObservedTopLevelWindows": max_windows,
        "totalJsonRetryCount": total_json_retries,
        "initialCashMismatches": cash_mismatches,
        "logicConfusionMatrix": confusion,
        "maps": map_summaries,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "sweep_summary.json").write_text(json.dumps(rollup, indent=2) + "\n", encoding="utf-8")

    cm_txt = (
        f"TP={confusion['TRUE_POSITIVE']} TN={confusion['TRUE_NEGATIVE']} "
        f"**FP={confusion['LOGIC_FALSE_POSITIVE']}** FN={confusion['LOGIC_FALSE_NEGATIVE']} NA={confusion['NA']}"
    )
    lines = [
        f"# Per-General Rollup: {gen_prof['label']} (`{gen_prof['key']}`)",
        "",
        f"- **Difficulty**: `{difficulty}` | **Maps**: {len(map_summaries)} | **Runs Passed**: `{passed_runs}/{total_runs}` | **Max OS Windows**: `{max_windows}` | **JSON Retries**: `{total_json_retries}` | **InitCash Mismatches**: `{cash_mismatches}`",
        f"- **Logic v2 Confusion Matrix**: {cm_txt}",
        "",
        "| Map | Runs | Passed | Max Win | Logic FP | JSON Retries | InitCash Mismatches | Outcomes |",
        "| :--- | ---: | :---: | ---: | ---: | ---: | ---: | :--- |",
    ]
    for m in map_summaries:
        p = sum(1 for r in m["runs"] if r["passed"])
        fp_cnt = int((m.get("logicConfusionMatrix") or {}).get("LOGIC_FALSE_POSITIVE", 0))
        outs = ", ".join(
            f"`{r['runId']}`:{r['holdScore'] if r.get('holdReach') else r['outcome']}"
            for r in m["runs"]
        )
        lines.append(
            f"| `{m['map']}` (`{m['mapName']}`) | {m['totalRuns']} | {p}/{m['totalRuns']} | "
            f"{m['maxObservedTopLevelWindows']} | {fp_cnt} | {int(m.get('totalJsonRetryCount', 0))} | "
            f"{int(m.get('initialCashMismatches', 0))} | {outs} |"
        )
    (out_dir / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return rollup


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Parameterized 9x8 headless balance sweep harness for GeneralsAP")
    parser.add_argument("--general", required=True, help="Player general key (air_force..stealth or 0..8)")
    parser.add_argument("--maps", default="all", help="Comma-separated map keys or 'all'")
    parser.add_argument("--difficulty", choices=("easy", "normal", "hard"), default="normal")
    parser.add_argument("--workers", type=int, default=2, help="Parallel worker count (default: 2)")
    parser.add_argument("--out-dir", type=Path, default=None, help="Output root (default: build/headless-fixture/runs/<general>)")
    parser.add_argument("--kits", default="all", help="'all', 'smoke', or comma-separated kit IDs")
    parser.add_argument("--horizon", type=int, default=None, help="Override both hold and win macro kit frame horizons")
    parser.add_argument("--horizon-hold", type=int, default=27000, help="Hold kit frame horizon (default: 27000 = 15m)")
    parser.add_argument("--horizon-win", type=int, default=54000, help="Win kit frame horizon (default: 54000 = 30m)")
    parser.add_argument("--bot", choices=("v2", "v1"), default="v2", help="Macro bot version (default: v2)")
    parser.add_argument("--cash-mode", choices=("retail", "ap-floor", "both"), default="retail", help="Starting cash mode (default: retail $13,000)")
    parser.add_argument("--timeout", type=float, default=420.0, help="Per-run wall-clock timeout in seconds")
    parser.add_argument("--stall-timeout", type=float, default=90.0, help="Per-step status stall timeout in seconds")
    parser.add_argument("--include-breach-probes", dest="breach_probes", action="store_true", default=None)
    parser.add_argument("--no-breach-probes", dest="breach_probes", action="store_false")
    parser.add_argument("--record-spatial", action="store_true", default=False, help="Enable opt-in per-tick spatial telemetry in events.jsonl")
    parser.add_argument("--telemetry-interval", type=int, default=30, help="Frames between telemetry/spatial snapshots (default: 30; recommend 90 for full 72/72 sweeps — no AI/sim speed change)")
    parser.add_argument("--supply-yield-copies", type=int, default=0, help="Inject Progressive Supply Income copies (0..6, +5%% each)")
    parser.add_argument("--supply-reserve-copies", type=int, default=0, help="Inject Progressive Supply Reserve copies (0..2, +40 boxes each)")
    parser.add_argument("--discount-copies", type=int, default=0, help="Inject Infantry/Vehicle/Aircraft Discount copies (0..2, 5%% each)")
    parser.add_argument("--capture-copies", type=int, default=0, help="Inject Capture Training copies (0..4, 5%% each)")
    parser.add_argument("--reinforcement-keys", default="", help="Comma-separated reinforcement keys from reinforcement_catalog.py")
    parser.add_argument("--free-upgrades", default="", help="Comma-separated free upgrade keys (isolates exact upgrades without expanding Upgrade_Vehicles)")
    parser.add_argument("--extra-free-upgrades", default="", help="Comma-separated extra free upgrade keys (including v4 keys like supply_lines,worker_shoes) appended to kit defaults")
    parser.add_argument("--extra-groups", default="", help="Comma-separated extra AP groupIds to inject alongside kit groups")
    parser.add_argument("--force-free-v3-upgrades", action="store_true", default=False, help="Enable free-v3 upgrade receipts for unlocked upgrade groups")
    parser.add_argument("--initial-cash-override", type=int, default=None, help="Explicit starting cash override (takes precedence over --cash-mode)")
    parser.add_argument("--foundry-camps-per-mission", type=int, choices=(0, 6, 7, 8, 9), default=0, help="Use real 82-camp Foundry v3 pool at N camps/main-map, 0 on Boss (0 = legacy testing_catalog)")
    parser.add_argument("--foundry-seed", type=int, default=0, help="RNG seed for select_camps_v2 when --foundry-camps-per-mission > 0")
    parser.add_argument("--skip-stage", action="store_true")
    args = parser.parse_args(argv)

    gen_prof = _resolve_general(args.general)
    if args.maps.strip().lower() == "all":
        map_keys = list(ALL_MAP_KEYS)
    else:
        map_keys = [m.strip().lower() for m in args.maps.split(",") if m.strip()]
        for mk in map_keys:
            if mk not in MAP_PROFILES:
                raise ValueError(f"Unknown map key {mk!r}; expected one of {list(MAP_PROFILES)}")

    out_dir = args.out_dir.resolve() if args.out_dir else (REPO_ROOT / "build" / "headless-fixture" / "runs" / gen_prof["key"])
    out_dir.mkdir(parents=True, exist_ok=True)

    if not args.skip_stage:
        fixture.stage_runtime()

    all_kits = _kit_defs(
        gen_prof,
        horizon_override=args.horizon,
        horizon_hold=args.horizon_hold,
        horizon_win=args.horizon_win,
    )
    kits_arg = args.kits.strip().lower()
    if kits_arg == "smoke":
        wanted = {"00_default_catalog_smoke", "05_hold_combined", "08b_breach_probe"}
        selected_kits = [k for k in all_kits if k["id"] in wanted]
    elif kits_arg == "all":
        selected_kits = [k for k in all_kits if not k.get("optInOnly")]
    else:
        aliases = {
            "ap_hold_exact": "06b_ap_hold_exact",
            "ap_hold_exact_eco": "06c_ap_hold_exact_eco",
            "ap_hold_mobile_exact": "04b_ap_hold_mobile_exact",
        }
        wanted = {aliases.get(x.strip(), x.strip()) for x in args.kits.split(",") if x.strip()}
        selected_kits = [k for k in all_kits if k["id"] in wanted]
        if not selected_kits:
            raise ValueError(f"No matching kits for {args.kits!r}")

    cash_modes = ["retail", "ap-floor"] if args.cash_mode == "both" else [args.cash_mode]
    overall_ok = True
    workers = max(1, int(args.workers))
    mode_rollups: dict[str, dict[str, Any]] = {}

    for cm in cash_modes:
        cm_out = (out_dir / cm.replace("-", "_")) if len(cash_modes) > 1 else out_dir
        cm_out.mkdir(parents=True, exist_ok=True)
        map_summaries: list[dict[str, Any]] = []

        for mk in map_keys:
            map_prof = MAP_PROFILES[mk]
            map_out = cm_out / mk
            map_out.mkdir(parents=True, exist_ok=True)

            # Apply breach probe filtering per map when --include/--no-breach-probes not explicitly set
            map_kits = []
            for k in selected_kits:
                if k["kind"] == "probe" and kits_arg == "all":
                    if args.breach_probes is False:
                        continue
                    if args.breach_probes is None and not map_prof.get("waterBarrier"):
                        continue
                map_kits.append(k)

            print(f"[SWEEP] {gen_prof['key']} vs {mk} ({map_prof['mapName']}) bot={args.bot} cash={cm}: {len(map_kits)} kit(s), workers={workers}", flush=True)

            def _exec_kit(kit: dict[str, Any], _cm: str = cm, _mk: str = mk, _mp: dict[str, Any] = map_prof, _mo: Path = map_out) -> dict[str, Any]:
                if kit["kind"] == "smoke":
                    sp, od = _stage_smoke_run(gen_prof, _mk, _mp, _mo)
                    rec = fixture.run_scenario(sp, runtime_dir=fixture.DEFAULT_RUNTIME_DIR, out_dir=od, timeout_sec=min(args.timeout, 90.0))
                elif kit["kind"] == "probe":
                    sp, od = _stage_breach_probe(gen_prof, _mk, _mp, kit, args.difficulty, _mo)
                    rec = fixture.run_scenario(sp, runtime_dir=fixture.DEFAULT_RUNTIME_DIR, out_dir=od, timeout_sec=args.timeout)
                else:
                    eff_sy = int(args.supply_yield_copies)
                    if kit.get("applyHoldEconomyCredit") and eff_sy == 0 and _mk != "superweapon":
                        eff_sy = int(kit.get("defaultSupplyYieldCopies", 4))
                    ic: int | None = None
                    if args.initial_cash_override is not None:
                        ic = int(args.initial_cash_override)
                    elif _cm == "ap-floor":
                        is_win = kit["mode"] in ("win_no_sw", "win_full", "win_sw")
                        base_floor = int(ap_logic_v2.cash_floor(_mk, "win" if is_win else "hold", "standard"))
                        if kit.get("applyHoldEconomyCredit"):
                            credit = _hold_economy_credit_for_kit(
                                _mk,
                                supply_yield_copies=eff_sy,
                                has_free_capture=True,
                                supply_reserve_copies=int(args.supply_reserve_copies),
                                faction=gen_prof["faction"],
                                stage="win" if is_win else "hold",
                            )
                            ic = max(int(ap_logic_v2.cash_floor(_mk, "opening", "standard")), base_floor - credit)
                        else:
                            ic = base_floor
                    return _run_macro_kit(
                        gen_prof,
                        _mk,
                        _mp,
                        kit,
                        args.difficulty,
                        _mo,
                        args.timeout,
                        stall_timeout_sec=args.stall_timeout,
                        bot_mode=args.bot,
                        initial_cash=ic,
                        record_spatial=bool(args.record_spatial),
                        telemetry_interval=max(1, int(args.telemetry_interval)),
                        supply_yield_copies=eff_sy,
                        supply_reserve_copies=int(args.supply_reserve_copies),
                        discount_copies=int(args.discount_copies),
                        capture_copies=int(args.capture_copies),
                        reinforcement_keys=[x.strip() for x in args.reinforcement_keys.split(",") if x.strip()],
                        free_upgrade_keys=[x.strip() for x in args.free_upgrades.split(",") if x.strip()],
                        extra_free_upgrade_keys=[x.strip() for x in args.extra_free_upgrades.split(",") if x.strip()],
                        extra_groups=[x.strip() for x in args.extra_groups.split(",") if x.strip()],
                        force_v3_free_upgrades=bool(args.force_free_v3_upgrades),
                        foundry_camps_per_mission=int(args.foundry_camps_per_mission),
                        foundry_seed=int(args.foundry_seed),
                    )
                if "eventsSha256" not in rec:
                    _, emeta = _read_json_file_strict(od / "events.jsonl", is_jsonl=True)
                    _, smeta = _read_json_file_strict(od / "summary.json", is_jsonl=False)
                    rec["eventsSha256"] = emeta["sha256"]
                    rec["summarySha256"] = smeta["sha256"]
                    rec["jsonRetryCount"] = int(emeta["retryCount"]) + int(smeta["retryCount"])
                    rec["uniqueJsonKeysVerified"] = bool(emeta["ok"]) and bool(smeta["ok"])
                    if not rec["uniqueJsonKeysVerified"]:
                        rec["passed"] = False
                    (od / "runner-receipt.json").write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
                return rec

            with concurrent.futures.ThreadPoolExecutor(max_workers=min(workers, max(1, len(map_kits)))) as pool:
                futs = {pool.submit(_exec_kit, k): k for k in map_kits}
                for fut in concurrent.futures.as_completed(futs):
                    k = futs[fut]
                    rec = fut.result()
                    s = rec.get("summary") or {}
                    tel = s.get("telemetry") or {}
                    sc = tel.get("spawnedChecks") or {}
                    vic = bool((tel.get("counters") or {}).get("victory"))
                    print(
                        f"  -> {cm}:{mk}:{k['id']:30s} pass={str(rec['passed']):5s} vic={str(vic):5s} exit={rec['exitCode']} "
                        f"win={rec['observedTopLevelWindows']} f={s.get('finalFrame','?')} t={rec['wallClockSeconds']}s "
                        f"alive={sc.get('alive','?')}/{sc.get('total','?')} kills={((tel.get('counters') or {}).get('checkKills',0))} "
                        f"reason={s.get('failureReason') or s.get('completionReason') or ''}",
                        flush=True,
                    )
                    if not rec["passed"]:
                        overall_ok = False

            ms = _write_map_report(gen_prof, mk, map_prof, args.difficulty, map_kits, map_out)
            map_summaries.append(ms)

        rollup = _write_general_rollup(gen_prof, args.difficulty, map_summaries, cm_out)
        mode_rollups[cm] = rollup
        print(
            f"[SWEEP] Rollup written to {cm_out / 'REPORT.md'} "
            f"({rollup['passedRuns']}/{rollup['totalRuns']} passed, maxWindows={rollup['maxObservedTopLevelWindows']})",
            flush=True,
        )

    if len(cash_modes) > 1:
        combined = {
            "general": gen_prof["key"],
            "bot": args.bot,
            "difficulty": args.difficulty,
            "modes": mode_rollups,
        }
        (out_dir / "sweep_summary.json").write_text(json.dumps(combined, indent=2) + "\n", encoding="utf-8")
    return 0 if overall_ok else 1


if __name__ == "__main__":
    sys.exit(main())

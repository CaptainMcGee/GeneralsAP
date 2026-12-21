"""Retail-verified Zero Hour unit/structure/power metadata for the v2 macro bot.

Strictly contains Zero Hour faction data and static map landmarks (supply docks,
enemy base direction/area, water-crossing beachheads). Zero AP camp coordinates,
check IDs, or cash-floor metadata live here.
"""

from __future__ import annotations

import math
from typing import Any

# Retail-verified extra unit metadata layered onto GENERAL_PROFILES from ap_balance_sweep.py.
BOT_EXTRA_GENERAL_DATA: dict[str, dict[str, Any]] = {
    "air_force": {
        "jet": "AirF_AmericaJetRaptor",
        "jetCost": 1100,
        "altJet": "AirF_AmericaJetStealthFighter",
        "altJetCost": 1250,
        "hacker": "",
        "hackerCost": 0,
        "harvester": "AirF_AmericaVehicleChinook",
        "harvesterCost": 1200,
        "detector": "AirF_AmericaVehicleComanche",
        "powerOutput": 5,
        "captureUpgrade": "Upgrade_InfantryCaptureBuilding",
        "scoutPowers": ["SuperweaponCIAIntelligence", "SpecialPowerSpySatellite"],
        "offensivePowers": [
            "SuperweaponParticleUplinkCannon",
            "AirF_SuperweaponA10ThunderboltMissileStrike",
            "SuperweaponA10ThunderboltMissileStrike",
            "AirF_SuperweaponCarpetBomb",
            "SuperweaponCarpetBomb",
            "AirF_SuperweaponSpectreGunship",
            "SuperweaponSpectreGunship",
            "AirF_SuperweaponDaisyCutter",
            "SuperweaponDaisyCutter",
        ],
    },
    "laser": {
        "jet": "Lazr_AmericaJetRaptor",
        "jetCost": 1400,
        "altJet": "",
        "altJetCost": 0,
        "hacker": "",
        "hackerCost": 0,
        "harvester": "Lazr_AmericaVehicleChinook",
        "harvesterCost": 1200,
        "detector": "Lazr_AmericaTankAvenger",
        "powerOutput": 5,
        "captureUpgrade": "Upgrade_InfantryCaptureBuilding",
        "scoutPowers": ["SuperweaponCIAIntelligence", "SpecialPowerSpySatellite"],
        "offensivePowers": [
            "SuperweaponParticleUplinkCannon",
            "SuperweaponA10ThunderboltMissileStrike",
            "SuperweaponSpectreGunship",
            "SuperweaponDaisyCutter",
        ],
    },
    "superweapon": {
        "jet": "SupW_AmericaJetRaptor",
        "jetCost": 1400,
        "altJet": "SupW_AmericaJetAurora",
        "altJetCost": 2000,
        "hacker": "",
        "hackerCost": 0,
        "harvester": "SupW_AmericaVehicleChinook",
        "harvesterCost": 1200,
        "detector": "SupW_AmericaTankAvenger",
        "powerOutput": 7,  # Cold Fusion reactor output after upgrade / baseline
        "captureUpgrade": "Upgrade_InfantryCaptureBuilding",
        "scoutPowers": ["SuperweaponCIAIntelligence", "SpecialPowerSpySatellite"],
        "offensivePowers": [
            "SupW_SuperweaponParticleUplinkCannon",
            "SuperweaponParticleUplinkCannon",
            "SuperweaponA10ThunderboltMissileStrike",
            "SuperweaponSpectreGunship",
            "SuperweaponDaisyCutter",
        ],
    },
    "tank": {
        "jet": "Tank_ChinaJetMIG",
        "jetCost": 1600,
        "altJet": "",
        "altJetCost": 0,
        "hacker": "Tank_ChinaInfantryHacker",
        "hackerCost": 780,
        "harvester": "Tank_ChinaVehicleSupplyTruck",
        "harvesterCost": 600,
        "detector": "Tank_ChinaTankGattling",
        "powerOutput": 10,
        "captureUpgrade": "Upgrade_InfantryCaptureBuilding",
        "scoutPowers": [],
        "offensivePowers": [
            "SuperweaponNeutronMissile",
            "SuperweaponArtilleryBarrage",
            "SuperweaponChinaCarpetBomb",
            "SuperweaponClusterMines",
            "SuperweaponEMPPulse",
        ],
    },
    "infantry": {
        "jet": "Infa_ChinaJetMIG",
        "jetCost": 1200,
        "altJet": "",
        "altJetCost": 0,
        "hacker": "Infa_ChinaInfantryHacker",
        "hackerCost": 625,
        "harvester": "Infa_ChinaVehicleSupplyTruck",
        "harvesterCost": 600,
        "detector": "Infa_ChinaVehicleListeningOutpost",
        "powerOutput": 10,
        "captureUpgrade": "Upgrade_InfantryCaptureBuilding",
        "scoutPowers": [],
        "offensivePowers": [
            "SuperweaponNeutronMissile",
            "SuperweaponArtilleryBarrage",
            "Early_SuperweaponChinaCarpetBomb",
            "SuperweaponChinaCarpetBomb",
            "SuperweaponClusterMines",
            "SuperweaponEMPPulse",
        ],
    },
    "nuke": {
        "jet": "Nuke_ChinaJetMIG",
        "jetCost": 1400,
        "altJet": "",
        "altJetCost": 0,
        "hacker": "Nuke_ChinaInfantryHacker",
        "hackerCost": 625,
        "harvester": "Nuke_ChinaVehicleSupplyTruck",
        "harvesterCost": 600,
        "detector": "Nuke_ChinaTankGattling",
        "powerOutput": 12,
        "captureUpgrade": "Upgrade_InfantryCaptureBuilding",
        "scoutPowers": [],
        "offensivePowers": [
            "Nuke_SuperweaponNeutronMissile",
            "SuperweaponNeutronMissile",
            "SuperweaponArtilleryBarrage",
            "Nuke_SuperweaponChinaCarpetBomb",
            "SuperweaponChinaCarpetBomb",
            "SuperweaponClusterMines",
            "SuperweaponEMPPulse",
        ],
    },
    "toxin": {
        "jet": "",
        "jetCost": 0,
        "altJet": "",
        "altJetCost": 0,
        "hacker": "",
        "hackerCost": 0,
        "harvester": "",
        "harvesterCost": 0,
        "detector": "Chem_GLAVehicleRadarVan",
        "powerOutput": 0,
        "captureUpgrade": "Upgrade_InfantryCaptureBuilding",
        "scoutPowers": ["SpecialPowerRadarVanScan"],
        "offensivePowers": [
            "SuperweaponScudStorm",
            "SuperweaponAnthraxBomb",
            "Chem_SuperweaponRebelAmbush",
            "SuperweaponRebelAmbush",
        ],
    },
    "demolition": {
        "jet": "",
        "jetCost": 0,
        "altJet": "",
        "altJetCost": 0,
        "hacker": "",
        "hackerCost": 0,
        "harvester": "",
        "harvesterCost": 0,
        "detector": "Demo_GLAVehicleRadarVan",
        "powerOutput": 0,
        "captureUpgrade": "Upgrade_InfantryCaptureBuilding",
        "scoutPowers": ["SpecialPowerRadarVanScan"],
        "offensivePowers": [
            "SuperweaponScudStorm",
            "SuperweaponAnthraxBomb",
            "SuperweaponRebelAmbush",
        ],
    },
    "stealth": {
        "jet": "",
        "jetCost": 0,
        "altJet": "",
        "altJetCost": 0,
        "hacker": "",
        "hackerCost": 0,
        "harvester": "",
        "harvesterCost": 0,
        "detector": "Slth_GLAVehicleRadarVan",
        "powerOutput": 0,
        "captureUpgrade": "Upgrade_InfantryCaptureBuilding",
        "scoutPowers": ["SpecialPowerRadarVanScan"],
        "offensivePowers": [
            "SuperweaponScudStorm",
            "SuperweaponAnthraxBomb",
            "SuperweaponRebelAmbush",
        ],
    },
}

# Static map landmarks for genuine human-style map knowledge (no AP check data).
MAP_LANDMARKS: dict[str, dict[str, Any]] = {
    "superweapon": {
        "airTransitWaypoints": [(1300.0, 950.0)],
        "beachheadPos": (1175.0, 1425.0),
        "glaSneakPos": (960.0, 1520.0),
        "midMapPatrols": [
            (1500.0, 820.0),
            (1600.0, 1150.0),
            (2050.0, 820.0),
        ],
        "enemyPerimeter": [
            (1500.0, 1750.0),
            (1950.0, 1950.0),
            (2031.0, 2390.0),
            (2350.0, 2450.0),
            (2400.0, 2000.0),
            (1700.0, 2550.0),
            (2250.0, 2700.0),
        ],
    },
    "air_force": {
        "midMapPatrols": [
            (1150.0, 420.0),
            (1050.0, 1100.0),
            (650.0, 1150.0),
        ],
        "enemyPerimeter": [
            (1100.0, 1200.0),
            (1450.0, 1850.0),
            (1722.0, 2293.0),
            (2050.0, 2450.0),
            (1400.0, 2450.0),
            (2150.0, 2050.0),
            (1700.0, 2650.0),
        ],
    },
    "laser": {
        "midMapPatrols": [
            (1400.0, 500.0),
            (1650.0, 1600.0),
            (2400.0, 2650.0),
        ],
        "enemyPerimeter": [
            (1200.0, 1150.0),
            (1350.0, 1650.0),
            (1383.0, 2018.0),
            (1650.0, 2150.0),
            (1100.0, 2150.0),
            (1700.0, 1800.0),
        ],
    },
    "tank": {
        "midMapPatrols": [
            (850.0, 720.0),
            (1350.0, 800.0),
            (900.0, 1300.0),
        ],
        "enemyPerimeter": [
            (1800.0, 1300.0),
            (2700.0, 1900.0),
            (3384.0, 2319.0),
            (3100.0, 2650.0),
            (3600.0, 2150.0),
            (3000.0, 2050.0),
            (3550.0, 2600.0),
            (2650.0, 2450.0),
        ],
    },
    "nuke": {
        "midMapPatrols": [
            (220.0, 1000.0),
            (300.0, 1750.0),
            (320.0, 2350.0),
        ],
        "enemyPerimeter": [
            (900.0, 1500.0),
            (1400.0, 2300.0),
            (1900.0, 2900.0),
            (2200.0, 2600.0),
            (1650.0, 3100.0),
            (2250.0, 3050.0),
        ],
    },
    "stealth": {
        "midMapPatrols": [
            (2550.0, 1200.0),
            (1950.0, 1350.0),
            (2100.0, 850.0),
        ],
        "enemyPerimeter": [
            (1650.0, 950.0),
            (1150.0, 1150.0),
            (803.0, 1355.0),
            (550.0, 1550.0),
            (950.0, 1650.0),
            (600.0, 1100.0),
            (1150.0, 1550.0),
        ],
    },
    "toxin": {
        "midMapPatrols": [
            (1200.0, 400.0),
            (2150.0, 240.0),
            (450.0, 1200.0),
        ],
        "enemyPerimeter": [
            (800.0, 1100.0),
            (1200.0, 1750.0),
            (1445.0, 2261.0),
            (1750.0, 2400.0),
            (1200.0, 2500.0),
            (1800.0, 2000.0),
        ],
    },
    "boss": {
        "midMapPatrols": [
            (750.0, 950.0),
            (1100.0, 1420.0),
            (500.0, 1750.0),
        ],
        "enemyPerimeter": [
            (650.0, 1650.0),
            (850.0, 2650.0),
            (940.0, 3416.0),
            (1250.0, 3300.0),
            (650.0, 3300.0),
            (1050.0, 3700.0),
        ],
    },
}


def merge_general_config(gen_prof: dict[str, Any]) -> dict[str, Any]:
    out = dict(gen_prof)
    extra = BOT_EXTRA_GENERAL_DATA.get(gen_prof["key"], {})
    out.update(extra)
    return out


def basis_vectors(map_prof: dict[str, Any]) -> tuple[tuple[float, float], tuple[float, float]]:
    px, py = map_prof["pStart"]
    ex, ey = map_prof["enemyCenter"]
    dx, dy = ex - px, ey - py
    dist = math.hypot(dx, dy)
    if dist < 1.0:
        return (1.0, 0.0), (0.0, 1.0)
    fx, fy = dx / dist, dy / dist
    rx, ry = -fy, fx
    return (fx, fy), (rx, ry)


def cc_offset(
    map_prof: dict[str, Any],
    fwd: float,
    right: float,
    anchor_xy: tuple[float, float] | None = None,
    use_absolute: bool = False,
) -> dict[str, Any]:
    (fx, fy), (rx, ry) = basis_vectors(map_prof)
    dx = round(fx * fwd + rx * right, 1)
    dy = round(fy * fwd + ry * right, 1)
    if use_absolute and anchor_xy is not None:
        return {"x": round(anchor_xy[0] + dx, 1), "y": round(anchor_xy[1] + dy, 1)}
    return {
        "anchor": "local_cc",
        "dx": dx,
        "dy": dy,
    }


def distance(ax: float, ay: float, bx: float, by: float) -> float:
    return math.hypot(ax - bx, ay - by)

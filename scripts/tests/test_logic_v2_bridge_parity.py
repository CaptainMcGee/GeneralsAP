"""Differential parity test: C# LogicV2Evaluator vs Python ap_logic_v2.py.

Runs 1,032 inventories (1,020 randomized across all unit unlock modes, upgrade
scopes, promotion modes, comfort presets, and cash policies, plus 12 staged
V2-Playtest-2026120601 progression steps) comparing Python `explain_mission()`
and `camp_access()` byte-for-byte against `GeneralsAPBridge --eval-logic-batch`.
"""

from __future__ import annotations

import json
import os
import random
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
OVERLAY_ROOT = REPO_ROOT / "vendor" / "archipelago" / "overlay"
BRIDGE_DLL = (
    REPO_ROOT
    / "tools"
    / "bridge"
    / "GeneralsAPBridge"
    / "bin"
    / "Release"
    / "net8.0"
    / "GeneralsAPBridge.dll"
)
SLOT_DATA_PATH = (
    REPO_ROOT
    / "build"
    / "archipelago"
    / "v2-playtest-20261206-a"
    / "Seed-Slot-Data.generated.json"
)
BUNDLE_PATH = (
    REPO_ROOT
    / "build"
    / "archipelago"
    / "v2-8map-candidate-20261205"
    / "foundry-content-v2-8maps.json"
)
DOTNET_EXE = Path(r"C:\Program Files\dotnet\dotnet.exe")


def _import_world_modules():
    if "BaseClasses" not in sys.modules:
        bc = types.ModuleType("BaseClasses")

        class _IC:
            progression = 1
            useful = 2
            filler = 0
            trap = 4
            skip_balancing = 8

        class _Item:
            pass

        bc.Item = _Item
        bc.ItemClassification = _IC
        bc.Region = _Item
        bc.Location = _Item
        bc.Entrance = _Item
        bc.CollectionState = _Item
        bc.Tutorial = _Item
        sys.modules["BaseClasses"] = bc

    if "worlds" not in sys.modules:
        w = types.ModuleType("worlds")
        w.__path__ = [str(OVERLAY_ROOT / "worlds")]
        sys.modules["worlds"] = w
    if "worlds.generic" not in sys.modules:
        wg = types.ModuleType("worlds.generic")
        wgr = types.ModuleType("worlds.generic.Rules")
        wgr.set_rule = lambda *a, **k: None
        wgr.add_rule = lambda *a, **k: None
        wg.Rules = wgr
        sys.modules["worlds.generic"] = wg
        sys.modules["worlds.generic.Rules"] = wgr
    if "worlds.generalszh" not in sys.modules:
        g = types.ModuleType("worlds.generalszh")
        g.__path__ = [str(OVERLAY_ROOT / "worlds" / "generalszh")]
        sys.modules["worlds.generalszh"] = g

    from worlds.generalszh import ap_logic_v2 as lv2
    from worlds.generalszh import free_upgrades as fu
    from worlds.generalszh import individual_unit_catalog as iuc
    from worlds.generalszh import mission_entries as me
    from worlds.generalszh import permanent_rewards as pmr
    from worlds.generalszh import promotions as pr
    from worlds.generalszh import reward_pool as rp
    from worlds.generalszh import roster_scope as rs
    from worlds.generalszh import shared_unit_catalog as suc
    from worlds.generalszh.constants import VICTORY_MEDAL_ITEM_NAMES
    from worlds.generalszh.foundry_source import GENERAL_ROUTES
    from worlds.generalszh.production import GENERAL_KEYS

    return lv2, fu, iuc, suc, pmr, pr, rp, rs, VICTORY_MEDAL_ITEM_NAMES, GENERAL_ROUTES, GENERAL_KEYS, me


class FakeCollectionState:
    def __init__(self, counts: dict[str, int]):
        self._counts = dict(counts)
        self.prog_items = {1: dict(counts)}

    def has(self, item: str, player: int, count: int = 1) -> bool:
        return self._counts.get(item, 0) >= count

    def count(self, item: str, player: int) -> int:
        return self._counts.get(item, 0)


class FakeOption:
    def __init__(self, value):
        self.value = value


def _make_scope_dict(roster: str, units: str, upgrades: str) -> dict:
    return {"roster": roster, "units": units, "upgrades": upgrades}


def _make_fake_policy(case: dict, pmr_mod):
    has_cash = case["initialCash"] >= 0
    init_c = case["initialCash"] if has_cash else -1
    step = case["cashStep"]
    cap = case["cashCap"]
    rew_en = has_cash and case["cashRewardsEnabled"]
    umode = case["unitUnlockMode"]
    sep = case.get("supplyEconomyPolicy")
    se_en = sep is not None
    se_ver = int(sep.get("schemaVersion", 1)) if se_en else 1
    pol = pmr_mod.RewardPolicy(
        unit_unlock_mode=umode,
        initial_cash=init_c if init_c in (-1, 3000, 3500, 4000, 5000, 7500) else 5000,
        starting_money_enabled=rew_en,
        starting_money_step=step if step in (500, 1000) else 500,
        starting_money_cap=min(cap, 6000),
        supply_economy_enabled=se_en,
        supply_economy_version=se_ver,
        supply_yield_step=int(sep.get("yieldStepPercent", 5)) if se_ver == 2 else 5,
        supply_yield_cap=int(sep.get("yieldCapPercent", 30)) if se_ver == 2 else 30,
        supply_reserve_step=int(sep.get("reserveBoxes", 40)) if se_ver == 2 else 40,
        supply_reserve_cap=int(sep.get("reserveCapBoxes", 80)) if se_ver == 2 else 80,
    )
    if cap != pol.starting_money_cap:
        object.__setattr__(pol, "starting_money_cap", cap)
    if init_c != pol.initial_cash:
        object.__setattr__(pol, "initial_cash", init_c)
    return pol


def _make_fake_world(case: dict, pmr_mod):
    promo_map = {"earned": 0, "shuffled": 1, "shuffled_optional": 2}
    w = types.SimpleNamespace()
    w.player = 1
    w.uses_foundry = True
    w.options = types.SimpleNamespace(
        logic_comfort=FakeOption(case["comfort"]),
        general_promotions=FakeOption(promo_map[case["promotionMode"]]),
        reward_mode=FakeOption(1 if case["initialCash"] >= 0 or case["unitUnlockMode"] != "grouped" or case.get("supplyEconomyPolicy") is not None else 0),
    )
    sc = case.get("scope")
    if sc is not None:
        scope_dict = dict(sc)
        w.scope_policy = lambda: scope_dict
    else:
        w.scope_policy = lambda: None
    if case.get("hasMissionEntry"):
        start_gen = case["enabledGenerals"][0]
        entry_pol = {
            "schemaVersion": 1,
            "mode": case["entryMode"],
            "startingGeneral": start_gen,
            "startingOpponent": "laser" if start_gen == 0 else "air_force",
            "enabledGenerals": list(case["enabledGenerals"]),
        }
        w.mission_entry_policy = lambda ep=entry_pol: ep
    w._test_policy = _make_fake_policy(case, pmr_mod) if (case["initialCash"] >= 0 or case["unitUnlockMode"] != "grouped" or case.get("supplyEconomyPolicy") is not None) else None
    return w


def main() -> int:
    if not BRIDGE_DLL.exists():
        print(f"ERROR: Bridge DLL missing: {BRIDGE_DLL}", file=sys.stderr)
        return 2

    lv2, fu, iuc, suc, pmr, pr, rp, rs, medal_names, gen_routes, gen_keys, me = _import_world_modules()
    bundle = json.loads(BUNDLE_PATH.read_text(encoding="utf-8"))
    slot_data = json.loads(SLOT_DATA_PATH.read_text(encoding="utf-8"))

    # Also double-check how Python's _effective_cash & buildable_kit read `policy`
    orig_selected_policy = rp.selected_policy
    rp.selected_policy = lambda world: world._test_policy

    all_camps: list[dict] = []
    # Load all camps from the refreshed 8-map bundle (authoritative Sync Point 1 camps + weaponSetFlags)
    for cl in bundle.get("camps", []):
        all_camps.append(
            {
                "mapKey": cl["mapKey"],
                "clusterKey": cl.get("clusterKey") or cl.get("clusterId") or cl.get("id", ""),
                "tier": cl["tier"],
                "y": float(cl["center"]["y"]),
                "units": [
                    {
                        "defenderTemplate": u["defenderTemplate"],
                        "upgrades": list(u.get("upgrades") or []),
                        "weaponSetFlags": list(u.get("weaponSetFlags") or []),
                    }
                    for u in cl["units"]
                ],
            }
        )
    if not all_camps:
        for mk, mdata in slot_data["maps"].items():
            for cl in mdata["clusters"]:
                all_camps.append(
                    {
                        "mapKey": mk,
                        "clusterKey": cl["clusterKey"],
                        "tier": cl["tier"],
                        "y": float(cl["center"]["y"]),
                        "units": [
                            {
                                "defenderTemplate": u["defenderTemplate"],
                                "upgrades": list(u.get("upgrades") or []),
                                "weaponSetFlags": list(u.get("weaponSetFlags") or []),
                            }
                            for u in cl["units"]
                        ],
                    }
                )

    all_gen_keys = list(gen_keys)
    all_map_keys = list(slot_data["maps"].keys())

    grouped_items = sorted({v[0] if isinstance(v, (tuple, list)) else v for v in lv2.ITEM_BINDINGS.values()})
    shared_upgrade_items = sorted(fu.BY_ITEM.keys())
    per_gen_cat_items = sorted({r["name"] for r in rs.CATALOG["categories"]})
    per_gen_upg_items = sorted({r["name"] for r in rs.CATALOG["upgrades"] if r["scope"] == "per_general"})
    shared_research_items = sorted({r["name"] for r in rs.CATALOG["upgrades"] if r["scope"] == "shared"})
    indiv_gen_items = sorted({r[4] for r in iuc.UNITS})
    indiv_shared_items = sorted({r[2] for r in suc.UNITS})
    promo_items = sorted(pr.BY_ITEM.keys())
    gla_sneak_items = sorted(lv2.GLA_SNEAK_ATTACK_ITEM.values())
    medal_items = sorted(medal_names.values())
    route_objs = {gk: lv2.Route(gen_routes[gk][0], gen_routes[gk][1]) for gk in all_gen_keys}

    rng = random.Random(20261208)
    cases: list[dict] = []

    modes = [
        ("grouped", None),
        ("grouped", _make_scope_dict("one_per_faction", "grouped", "shared")),
        ("grouped", _make_scope_dict("one_per_faction", "grouped", "per_general")),
        ("grouped_per_general", _make_scope_dict("one_per_faction", "grouped_per_general", "shared")),
        ("grouped_per_general", _make_scope_dict("all_generals", "grouped_per_general", "per_general")),
        ("individual_shared", _make_scope_dict("one_per_faction", "individual_shared", "shared")),
        ("individual_shared", _make_scope_dict("all_generals", "individual_shared", "per_general")),
        ("individual_general", _make_scope_dict("one_per_faction", "individual_general", "shared")),
        ("individual_general", _make_scope_dict("all_generals", "individual_general", "per_general")),
    ]
    promo_modes = ["earned", "shuffled", "shuffled_optional"]
    comforts = ["tight", "standard", "comfortable"]

    for i in range(1020):
        umode, scope = modes[i % len(modes)]
        pmode = promo_modes[(i // len(modes)) % len(promo_modes)]
        comfort = comforts[(i // (len(modes) * len(promo_modes))) % len(comforts)]

        if scope is not None and scope["roster"] == "one_per_faction":
            enabled = [rng.choice([0, 1, 2]), rng.choice([3, 4, 5]), rng.choice([6, 7, 8])]
        else:
            enabled = sorted(rng.sample(range(len(all_gen_keys)), rng.randint(1, min(6, len(all_gen_keys)))))
        enabled_keys = [all_gen_keys[g] for g in enabled]

        density = rng.choice([0.0, 0.15, 0.35, 0.6, 0.85, 1.0])
        items: dict[str, int] = {}

        pool = list(grouped_items)
        if umode == "grouped_per_general":
            pool += per_gen_cat_items
        elif umode == "individual_shared":
            pool += indiv_shared_items
        elif umode == "individual_general":
            pool += indiv_gen_items

        if scope is not None and scope["upgrades"] == "per_general":
            pool += per_gen_upg_items
        elif scope is not None:
            pool += shared_research_items + shared_upgrade_items
        else:
            pool += shared_upgrade_items

        if pmode == "shuffled":
            pool += promo_items
        elif pmode == "shuffled_optional":
            pool += gla_sneak_items

        per_gen_or_shared_res = set(per_gen_upg_items) | set(shared_research_items)
        for name in pool:
            if rng.random() < density:
                items[name] = rng.choice([1, 2]) if (scope and name in per_gen_or_shared_res) else 1

        if rng.random() < 0.7:
            items["Progressive Starting Money"] = rng.randint(0, 14)
        if rng.random() < 0.6:
            items["Progressive Supply Income"] = rng.randint(0, 6)
        if rng.random() < 0.6:
            items["Progressive Supply Reserve"] = rng.randint(0, 3)

        for m in medal_items:
            if rng.random() < (0.95 if density > 0.7 else density):
                items[m] = 1

        has_cash_policy = rng.random() < 0.85
        initial_cash = rng.choice([2500, 3500, 5000, 7500]) if has_cash_policy else -1
        cash_step = rng.choice([500, 1000])
        cash_cap = rng.choice([4000, 6000, 10000])
        cash_enabled = rng.random() < 0.9
        supply_econ_pol = rng.choice([
            None,
            {"schemaVersion": 1, "yieldStepPercent": 10, "yieldCopies": 2, "reserveBoxes": 40, "reserveCopies": 2},
            {"schemaVersion": 2, "yieldStepPercent": 5, "yieldCapPercent": 30, "reserveBoxes": 40, "reserveCapBoxes": 80},
            {"schemaVersion": 2, "yieldStepPercent": 10, "yieldCapPercent": 20, "reserveBoxes": 40, "reserveCapBoxes": 40},
        ])

        sample_maps = rng.sample(all_map_keys, k=3)
        mission_queries = [
            {"mapKey": mk, "general": gk}
            for mk in sample_maps
            for gk in enabled_keys[:3]
        ]
        sample_camps = rng.sample(all_camps, k=4)
        camp_queries = [
            {
                "mapKey": c["mapKey"],
                "tier": c["tier"],
                "y": c["y"],
                "units": c["units"],
                "activeGenerals": enabled_keys[:3],
            }
            for c in sample_camps
        ]
        all_tech_buildings = bundle.get("techBuildings", [])
        tech_queries = [
            {
                "mapKey": tb["mapKey"],
                "safetyTier": tb.get("safetyTier", "Opening"),
                "y": float(tb.get("position", tb).get("y", 0.0)),
                "islandRestricted": bool(tb.get("islandRestricted", False)),
                "activeGenerals": enabled_keys[:3],
            }
            for tb in (rng.sample(all_tech_buildings, k=min(4, len(all_tech_buildings))) if all_tech_buildings else [])
        ]

        cases.append(
            {
                "unitUnlockMode": umode,
                "promotionMode": pmode,
                "comfort": comfort,
                "scope": scope,
                "initialCash": initial_cash,
                "cashStep": cash_step,
                "cashCap": cash_cap,
                "cashRewardsEnabled": cash_enabled,
                "supplyEconomyPolicy": supply_econ_pol,
                "hasMissionEntry": False,
                "entryMode": "shared",
                "enabledGenerals": enabled,
                "items": items,
                "missionQueries": mission_queries,
                "campQueries": camp_queries,
                "techQueries": tech_queries,
            }
        )

    # Exact V2-Playtest-2026120601 Sphere 0..12 progression across ALL 8 maps x 3 generals and ALL 24 camps
    mep = slot_data.get("missionEntryPolicy") or {}
    seed_gens = list(slot_data.get("starterGenerals") or mep.get("enabledGenerals") or [0, 3, 6])
    seed_gen_keys = [all_gen_keys[g] for g in seed_gens]
    smp = slot_data["startingMoneyPolicy"]
    prog_steps = [
        [],
        ["Shared Rocket Infantry"],
        ["Shared War Factories and Arms Dealers", "Shared Tanks"],
        ["Shared Base Defenses", "Shared Machine Gun Vehicles"],
        ["Progressive Starting Money"] * 4,
        ["Shared Strategy Buildings", "Shared Artillery"],
        ["Shared Airfields", "Shared Helicopters", "Shared Planes"],
        ["Income Buildings", "Shared Miscellaneous Infantry"],
        ["Superweapon Buildings", "Upgrade Radar"],
        ["Progressive Starting Money"] * 10,
        list(medal_items),
        list(shared_upgrade_items),
    ]
    running_items: dict[str, int] = {}
    for step in prog_steps:
        for nm in step:
            running_items[nm] = running_items.get(nm, 0) + 1
        cases.append(
            {
                "unitUnlockMode": "grouped",
                "promotionMode": slot_data.get("promotionMode", "earned"),
                "comfort": "standard",
                "scope": slot_data.get("rosterScopePolicy"),
                "initialCash": smp["initialCash"],
                "cashStep": smp.get("step", 500),
                "cashCap": smp.get("cap", 10000),
                "cashRewardsEnabled": smp.get("rewardsEnabled", True),
                "hasMissionEntry": False,
                "entryMode": "shared",
                "enabledGenerals": seed_gens,
                "items": dict(running_items),
                "missionQueries": [
                    {"mapKey": mk, "general": gk}
                    for mk in all_map_keys
                    for gk in seed_gen_keys
                ],
                "campQueries": [
                    {
                        "mapKey": c["mapKey"],
                        "tier": c["tier"],
                        "y": c["y"],
                        "units": c["units"],
                        "activeGenerals": seed_gen_keys,
                    }
                    for c in all_camps
                ],
            }
        )

    # Targeted Sync Point 1 edge-case suite (deterministic verification of every new rule delta)
    sw_off_island = next(c for c in all_camps if c["mapKey"] == "superweapon" and c["y"] > 1340.0)
    sw_mainland = next(c for c in all_camps if c["mapKey"] == "superweapon" and c["y"] <= 1340.0)
    base_items_all = {k: 1 for k in grouped_items}
    base_items_all["Progressive Starting Money"] = 14
    for m in medal_items:
        base_items_all[m] = 1

    # 1) Superweapon-only USA/China: Win=True on superweapon map, off-island camp=False
    sw_only_items = dict(base_items_all)
    for k in ("Shared Airfields", "Shared Helicopters", "Shared Planes"):
        sw_only_items.pop(k, None)
    cases.append(
        {
            "unitUnlockMode": "grouped",
            "promotionMode": "earned",
            "comfort": "standard",
            "scope": _make_scope_dict("one_per_faction", "grouped", "shared"),
            "initialCash": 3500,
            "cashStep": 500,
            "cashCap": 10000,
            "cashRewardsEnabled": True,
            "hasMissionEntry": False,
            "entryMode": "shared",
            "enabledGenerals": [0, 3, 6],
            "items": sw_only_items,
            "missionQueries": [
                {"mapKey": "superweapon", "general": "air_force"},
                {"mapKey": "superweapon", "general": "tank"},
                {"mapKey": "superweapon", "general": "toxin"},
            ],
            "campQueries": [
                {"mapKey": "superweapon", "tier": sw_off_island["tier"], "y": sw_off_island["y"], "units": sw_off_island["units"], "activeGenerals": ["air_force"]},
                {"mapKey": "superweapon", "tier": sw_off_island["tier"], "y": sw_off_island["y"], "units": sw_off_island["units"], "activeGenerals": ["tank"]},
                {"mapKey": "superweapon", "tier": sw_mainland["tier"], "y": sw_mainland["y"], "units": sw_mainland["units"], "activeGenerals": ["tank"]},
            ],
        }
    )

    # 2) GLA shuffled_optional: SCUD+Radar+RadarVan without vs with Sneak Attack (Toxin)
    for has_sneak in (False, True):
        gla_items = dict(sw_only_items)
        if has_sneak:
            gla_items["Sneak Attack (Toxin)"] = 1
        cases.append(
            {
                "unitUnlockMode": "grouped",
                "promotionMode": "shuffled_optional",
                "comfort": "standard",
                "scope": _make_scope_dict("one_per_faction", "grouped", "shared"),
                "initialCash": 3500,
                "cashStep": 500,
                "cashCap": 10000,
                "cashRewardsEnabled": True,
                "hasMissionEntry": False,
                "entryMode": "shared",
                "enabledGenerals": [6],
                "items": gla_items,
                "missionQueries": [{"mapKey": "superweapon", "general": "toxin"}],
                "campQueries": [
                    {"mapKey": "superweapon", "tier": sw_off_island["tier"], "y": sw_off_island["y"], "units": sw_off_island["units"], "activeGenerals": ["toxin"]},
                ],
            }
        )

    # 3) Fail-closed weaponSetFlags & unknown defender upgrades
    full_items = dict(base_items_all)
    for u in shared_upgrade_items:
        full_items[u] = 1
    cases.append(
        {
            "unitUnlockMode": "grouped",
            "promotionMode": "earned",
            "comfort": "standard",
            "scope": None,
            "initialCash": -1,
            "cashStep": 500,
            "cashCap": 10000,
            "cashRewardsEnabled": True,
            "hasMissionEntry": False,
            "entryMode": "shared",
            "enabledGenerals": [0, 3, 6],
            "items": full_items,
            "missionQueries": [{"mapKey": "tank", "general": "air_force"}],
            "campQueries": [
                {
                    "mapKey": "tank",
                    "tier": "easy",
                    "y": 500.0,
                    "units": [{"defenderTemplate": "AmericaInfantryRanger", "upgrades": [], "weaponSetFlags": ["PLAYER_UPGRADE"]}],
                    "activeGenerals": ["air_force", "toxin"],
                },
                {
                    "mapKey": "tank",
                    "tier": "easy",
                    "y": 500.0,
                    "units": [{"defenderTemplate": "AmericaInfantryRanger", "upgrades": ["Upgrade_FakeUnhandled"], "weaponSetFlags": []}],
                    "activeGenerals": ["air_force", "toxin"],
                },
            ],
        }
    )

    # 4) TankEmperor OverlordGattling + ATTACHMENT_ROOTS skip + USA/GLA tech prereqs + grouped_per_general GLA Radar Van + DroneArmor
    cases.append(
        {
            "unitUnlockMode": "grouped_per_general",
            "promotionMode": "earned",
            "comfort": "standard",
            "scope": _make_scope_dict("all_generals", "grouped_per_general", "per_general"),
            "initialCash": -1,
            "cashStep": 500,
            "cashCap": 10000,
            "cashRewardsEnabled": True,
            "hasMissionEntry": False,
            "entryMode": "shared",
            "enabledGenerals": [0, 3, 6],
            "items": {
                "Shared War Factories and Arms Dealers": 1,
                "Shared Strategy Buildings": 1,
                "Income Buildings": 1,
                "Upgrade Radar": 1,
                "Drone Armor (Air Force)": 1,
                "Shared Tanks (Tank)": 1,
            },
            "missionQueries": [
                {"mapKey": "stealth", "general": "toxin"},
                {"mapKey": "boss", "general": "air_force"},
                {"mapKey": "air_force", "general": "tank"},
                {"mapKey": "stealth", "general": "tank"},
            ],
            "campQueries": [],
        }
    )
    cases.append(
        {
            "unitUnlockMode": "grouped",
            "promotionMode": "earned",
            "comfort": "standard",
            "scope": _make_scope_dict("all_generals", "grouped", "shared"),
            "initialCash": -1,
            "cashStep": 500,
            "cashCap": 10000,
            "cashRewardsEnabled": True,
            "hasMissionEntry": False,
            "entryMode": "shared",
            "enabledGenerals": [0, 3, 6],
            "items": {
                "Shared Strategy Buildings": 1,
                "Income Buildings": 1,
                "Shared Rocket Infantry": 1,
                "Shared Tanks": 1,
            },
            "missionQueries": [
                {"mapKey": "superweapon", "general": "air_force"},
                {"mapKey": "superweapon", "general": "toxin"},
                {"mapKey": "boss", "general": "air_force"},
                {"mapKey": "boss", "general": "toxin"},
            ],
            "campQueries": [],
        }
    )

    # 5) Locked v2.3 parity suite: tank mobile producer, nuke & China air_force exemptions,
    #    superweapon $0 Hold + Win Supply Reserve credit, v4 per_general economy & HelixGattling/ChainGuns/LaserMissiles/BuggyAmmo
    cases.append(
        {
            "unitUnlockMode": "grouped",
            "promotionMode": "earned",
            "comfort": "standard",
            "scope": _make_scope_dict("all_generals", "grouped", "per_general"),
            "initialCash": 5000,
            "cashStep": 500,
            "cashCap": 10000,
            "cashRewardsEnabled": True,
            "supplyEconomyPolicy": {"schemaVersion": 2, "yieldStepPercent": 5, "yieldCapPercent": 30, "reserveBoxes": 40, "reserveCapBoxes": 80},
            "hasMissionEntry": False,
            "entryMode": "shared",
            "enabledGenerals": [0, 1, 3, 4, 5, 6, 7, 8],
            "items": {
                "Shared Base Defenses": 1,
                "Shared Rocket Infantry": 1,
                "Shared Airfields": 1,
                "Shared Helicopters": 1,
                "Shared Planes": 1,
                "Shared War Factories and Arms Dealers": 1,
                "Shared Tanks": 1,
                "Shared Machine Gun Vehicles": 1,
                "Capture Building (Air Force General)": 1,
                "Supply Lines (Air Force General)": 1,
                "Worker Shoes (Toxin General)": 1,
                "Helix Gattling Cannon (Tank General)": 1,
                "Helix Gattling Cannon (Nuke General)": 1,
                "Chain Guns (Infantry General)": 1,
                "Chain Guns (Nuke General)": 1,
                "Chain Guns (Tank General)": 1,
                "Laser Missiles (Laser General)": 1,
                "Buggy Ammo (Demolition General)": 1,
                "Progressive Supply Income": 4,
                "Progressive Supply Reserve": 2,
            },
            "missionQueries": [
                {"mapKey": "tank", "general": "air_force"},
                {"mapKey": "tank", "general": "toxin"},
                {"mapKey": "air_force", "general": "tank"},
                {"mapKey": "air_force", "general": "air_force"},
                {"mapKey": "nuke", "general": "toxin"},
                {"mapKey": "superweapon", "general": "air_force"},
                {"mapKey": "superweapon", "general": "toxin"},
                {"mapKey": "boss", "general": "air_force"},
                {"mapKey": "stealth", "general": "tank"},
                {"mapKey": "stealth", "general": "nuke"},
            ],
            "campQueries": [],
        }
    )
    cases.append(
        {
            "unitUnlockMode": "grouped",
            "promotionMode": "earned",
            "comfort": "comfortable",
            "scope": _make_scope_dict("all_generals", "grouped", "shared"),
            "initialCash": 5000,
            "cashStep": 500,
            "cashCap": 10000,
            "cashRewardsEnabled": True,
            "supplyEconomyPolicy": {"schemaVersion": 1, "yieldStepPercent": 10, "yieldCopies": 2, "reserveBoxes": 40, "reserveCopies": 2},
            "hasMissionEntry": False,
            "entryMode": "shared",
            "enabledGenerals": [0, 3, 6],
            "items": {
                "Shared War Factories and Arms Dealers": 1,
                "Shared Tanks": 1,
                "Shared Machine Gun Vehicles": 1,
                "Shared Artillery": 1,
                "Shared Rocket Infantry": 1,
                "Shared Airfields": 1,
                "Capture Building": 1,
                "Supply Lines": 1,
                "Worker Shoes": 1,
                "Progressive Supply Income": 2,
                "Progressive Supply Reserve": 2,
            },
            "missionQueries": [
                {"mapKey": "nuke", "general": "toxin"},
                {"mapKey": "air_force", "general": "tank"},
                {"mapKey": "air_force", "general": "air_force"},
                {"mapKey": "tank", "general": "toxin"},
                {"mapKey": "superweapon", "general": "air_force"},
            ],
            "campQueries": [],
            "techQueries": [],
        }
    )

    # 6) R4/R5 parity: all 46 Tech Buildings + per_general Capture Building + expanded/filler items ignored in logic
    all_tbs = bundle.get("techBuildings", [])
    for has_cap in (False, True):
        t_items = {
            "Shared War Factories and Arms Dealers": 1,
            "Shared Tanks": 1,
            "Shared Machine Gun Vehicles": 1,
            "Shared Base Defenses": 1,
            "Shared Strategy Buildings": 1,
            "Shared Artillery": 1,
            "Income Buildings": 1,
            "Upgrade Radar": 1,
            "Progressive Production": 4,
            "Vehicle Discount": 2,
            "Extra Starting Dozer / Worker": 2,
            "Secondary Income Boost": 3,
            "Superweapon & General Power Cooldown Reduction": 4,
            "Supply Drop Cash Crate": 10,
            "General Experience Crate": 10,
            **{m: 1 for m in medal_items},
        }
        if has_cap:
            t_items["Capture Building (Air Force General)"] = 1
        cases.append(
            {
                "unitUnlockMode": "grouped",
                "promotionMode": "earned",
                "comfort": "standard",
                "scope": _make_scope_dict("one_per_faction", "grouped", "per_general"),
                "initialCash": 5000,
                "cashStep": 500,
                "cashCap": 10000,
                "cashRewardsEnabled": True,
                "hasMissionEntry": False,
                "entryMode": "shared",
                "enabledGenerals": [0, 3, 6],
                "items": t_items,
                "missionQueries": [{"mapKey": "tank", "general": "air_force"}, {"mapKey": "superweapon", "general": "air_force"}],
                "campQueries": [],
                "techQueries": [
                    {
                        "mapKey": tb["mapKey"],
                        "safetyTier": tb.get("safetyTier", "Opening"),
                        "y": float(tb.get("position", tb).get("y", 0.0)),
                        "islandRestricted": bool(tb.get("islandRestricted", False)),
                        "activeGenerals": ["air_force", "tank", "toxin"],
                    }
                    for tb in all_tbs
                ],
            }
        )

    # 7) Pair-specific Mission Entry guard on campQueries (guards LogicV2Evaluator campQueries entry gating)
    tank_easy_camp = next(c for c in all_camps if c["mapKey"] == "tank" and c["tier"] == "easy")
    for grant_pair_ticket in (False, True):
        pair_items = {
            "Shared War Factories and Arms Dealers": 1,
            "Shared Airfields": 1,
            "Shared Helicopters": 1,
            "Shared Planes": 1,
            "Shared Strategy Buildings": 1,
            "Shared Base Defenses": 1,
            "Shared Tanks": 1,
            "Shared Machine Gun Vehicles": 1,
            "Income Buildings": 1,
            "Upgrade Radar": 1,
            me.general_item("air_force"): 1,
        }
        if grant_pair_ticket:
            pair_items[me.entry_item("tank", "air_force")] = 1
        cases.append(
            {
                "unitUnlockMode": "grouped",
                "promotionMode": "earned",
                "comfort": "standard",
                "scope": _make_scope_dict("one_per_faction", "grouped", "shared"),
                "initialCash": 5000,
                "cashStep": 500,
                "cashCap": 10000,
                "cashRewardsEnabled": True,
                "hasMissionEntry": True,
                "entryMode": "pair_specific",
                "enabledGenerals": [0, 3, 6],
                "items": pair_items,
                "missionQueries": [{"mapKey": "tank", "general": "air_force"}],
                "campQueries": [
                    {
                        "mapKey": "tank",
                        "tier": tank_easy_camp["tier"],
                        "y": tank_easy_camp["y"],
                        "units": tank_easy_camp["units"],
                        "activeGenerals": ["air_force"],
                    }
                ],
                "techQueries": [],
            }
        )

    # 8) Coalition Union Boss parity across partial rosters, comfort modes, and medal gating
    coal_base_items = {
        "Shared War Factories and Arms Dealers": 1,
        "Shared Base Defenses": 1,
        "Shared Strategy Buildings": 1,
        "Shared Airfields": 1,
        "Shared Planes": 1,
        "Shared Helicopters": 1,
        "Shared Rocket Infantry": 1,
        "Shared Artillery": 1,
        "Shared Tanks": 1,
        "Shared Machine Gun Vehicles": 1,
        "Income Buildings": 1,
        "Superweapon Buildings": 1,
        "Scout Drones": 1,
        "Upgrade Radar": 1,
    }
    for gen_set, has_all_medals, comfort in (
        ([0], True, "standard"),
        ([0, 6], True, "standard"),
        ([0, 6], False, "tight"),
        ([0, 3, 6], True, "comfortable"),
        (list(range(9)), True, "standard"),
    ):
        c_items = dict(coal_base_items)
        if has_all_medals:
            c_items.update({m: 1 for m in medal_items})
        else:
            for m in list(medal_items)[:4]:
                c_items[m] = 1
        cases.append(
            {
                "unitUnlockMode": "grouped",
                "promotionMode": "earned",
                "comfort": comfort,
                "scope": _make_scope_dict("all_nine" if len(gen_set) == 9 else "one_per_faction", "grouped", "shared"),
                "initialCash": 8500 if comfort != "comfortable" else 9000,
                "cashStep": 500,
                "cashCap": 10000,
                "cashRewardsEnabled": True,
                "hasMissionEntry": False,
                "entryMode": "shared",
                "enabledGenerals": gen_set,
                "items": c_items,
                "missionQueries": [],
                "campQueries": [],
                "techQueries": [],
                "coalitionBossQueries": [{"comfort": comfort}],
            }
        )

    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf:
        json.dump({"cases": cases}, tf)
        tmp_path = tf.name

    try:
        proc = subprocess.run(
            [str(DOTNET_EXE), str(BRIDGE_DLL), "--eval-logic-batch", tmp_path],
            capture_output=True,
            text=True,
            check=True,
        )
    finally:
        os.unlink(tmp_path)

    cs_out = json.loads(proc.stdout)
    cs_results = cs_out["results"]
    assert len(cs_results) == len(cases), f"Expected {len(cases)} results, got {len(cs_results)}"

    mission_checks = 0
    camp_checks = 0
    tech_checks = 0
    mismatches: list[str] = []

    try:
        for ci, (case, cres) in enumerate(zip(cases, cs_results)):
            world = _make_fake_world(case, pmr)
            state = FakeCollectionState(case["items"])

            def _make_route(gk: str, st=state, pm=case["promotionMode"]):
                if pm == "shuffled":
                    def _sci(sci: str, _gk=gk, _st=st) -> bool:
                        row = pr.BY_GENERAL_SCIENCE.get((_gk, sci))
                        return bool(row is not None and _st.has(row.item_name, 1))
                    return lv2.Route(gen_routes[gk][0], gen_routes[gk][1], native_science_has=_sci)
                return route_objs[gk]

            for mq in case["missionQueries"]:
                mk = mq["mapKey"]
                gk = mq["general"]
                route = _make_route(gk)
                mission_checks += 1
                py_ev = lv2.explain_mission(world, bundle, mk, route, state)
                cs_ev = cres["missions"][f"{mk}:{gk}"]
                py_miss = py_ev.get("missing") or {}
                py_mo = list(py_miss.get("opening", []))
                py_mh = list(py_miss.get("hold", []))
                py_mw = list(py_miss.get("win", []))
                if (
                    bool(py_ev["legal"]) != bool(cs_ev["legal"])
                    or bool(py_ev["opening"]) != bool(cs_ev["opening"])
                    or bool(py_ev["hold"]) != bool(cs_ev["hold"])
                    or bool(py_ev["win"]) != bool(cs_ev["win"])
                    or (
                        py_ev["legal"]
                        and (
                            int(py_ev.get("holdEconomyCredit", 0)) != int(cs_ev.get("holdEconomyCredit", 0))
                            or int(py_ev.get("winEconomyCredit", 0)) != int(cs_ev.get("winEconomyCredit", 0))
                            or py_mo != list(cs_ev["missingOpening"])
                            or py_mh != list(cs_ev["missingHold"])
                            or py_mw != list(cs_ev["missingWin"])
                        )
                    )
                ):
                    if len(mismatches) < 25:
                        mismatches.append(
                            f"MISSION case={ci} mode={case['unitUnlockMode']} scope={case['scope']} "
                            f"promo={case['promotionMode']} comfort={case['comfort']} cash={case['initialCash']} {mk}:{gk}\n"
                            f"  PY: legal={py_ev['legal']} O={py_ev['opening']} H={py_ev['hold']} W={py_ev['win']} "
                            f"hCr={py_ev.get('holdEconomyCredit', 0)} wCr={py_ev.get('winEconomyCredit', 0)} "
                            f"mO={py_mo} mH={py_mh} mW={py_mw}\n"
                            f"  CS: legal={cs_ev['legal']} O={cs_ev['opening']} H={cs_ev['hold']} W={cs_ev['win']} "
                            f"hCr={cs_ev.get('holdEconomyCredit', 0)} wCr={cs_ev.get('winEconomyCredit', 0)} "
                            f"mO={cs_ev['missingOpening']} mH={cs_ev['missingHold']} mW={cs_ev['missingWin']}"
                        )

            for qi, cq in enumerate(case["campQueries"]):
                camp_checks += 1
                camp = {
                    "mapKey": cq["mapKey"],
                    "tier": cq["tier"],
                    "center": {"y": cq["y"]},
                    "units": cq["units"],
                }
                entry_pol = world.mission_entry_policy() if hasattr(world, "mission_entry_policy") else None
                if entry_pol is not None:
                    routes = tuple(
                        _make_route(gk)
                        for gk in cq["activeGenerals"]
                        if me.can_enter(entry_pol, state, world.player, gk, cq["mapKey"])
                    )
                else:
                    routes = tuple(_make_route(gk) for gk in cq["activeGenerals"])
                py_ok = lv2.camp_access(world, bundle, camp, state, routes=routes)
                cs_ok = bool(cres["camps"][qi])
                if py_ok != cs_ok:
                    if len(mismatches) < 25:
                        mismatches.append(
                            f"CAMP case={ci} q={qi} mode={case['unitUnlockMode']} scope={case['scope']} "
                            f"promo={case['promotionMode']} comfort={case['comfort']} "
                            f"map={cq['mapKey']} tier={cq['tier']} y={cq['y']} gens={cq['activeGenerals']}\n"
                            f"  PY={py_ok} CS={cs_ok}"
                        )

            for ti, tq in enumerate(case.get("techQueries", ())):
                tech_checks += 1
                tb = {
                    "mapKey": tq["mapKey"],
                    "safetyTier": tq["safetyTier"],
                    "position": {"x": 0.0, "y": tq["y"]},
                    "islandRestricted": tq["islandRestricted"],
                }
                boss_admitted = tq["mapKey"] != "boss" or sum(1 for m in medal_names.values() if state.has(m, 1)) >= 7
                routes = tuple(_make_route(gk) for gk in tq["activeGenerals"]) if boss_admitted else ()
                py_ok = lv2.tech_building_access(world, bundle, tb, state, routes=routes)
                cs_ok = bool(cres["techBuildings"][ti])
                if py_ok != cs_ok:
                    if len(mismatches) < 25:
                        mismatches.append(
                            f"TECH case={ci} q={ti} mode={case['unitUnlockMode']} scope={case['scope']} "
                            f"map={tq['mapKey']} tier={tq['safetyTier']} y={tq['y']} isl={tq['islandRestricted']} "
                            f"gens={tq['activeGenerals']}\n"
                            f"  PY={py_ok} CS={cs_ok}"
                        )
            for bi, bq in enumerate(case.get("coalitionBossQueries", ())):
                py_b = lv2.explain_coalition_boss(
                    world, bundle, state,
                    routes=tuple(_make_route(gk) for gk in [rp.GENERAL_KEYS[i] for i in case["enabledGenerals"]]),
                    comfort_override=bq.get("comfort"),
                )
                cs_b = cres["coalitionBoss"][bi]
                py_miss_o = list(py_b["missing"]["opening"])
                py_miss_h = list(py_b["missing"]["hold"])
                py_miss_w = list(py_b["missing"]["win"])
                if (
                    bool(py_b["legal"]) != bool(cs_b["legal"])
                    or bool(py_b["entryAllowed"]) != bool(cs_b["entryAllowed"])
                    or bool(py_b["opening"]) != bool(cs_b["opening"])
                    or bool(py_b["hold"]) != bool(cs_b["hold"])
                    or bool(py_b["win"]) != bool(cs_b["win"])
                    or list(py_b["unlockedGenerals"]) != list(cs_b["unlockedGenerals"])
                    or list(py_b["pillars"]) != list(cs_b["pillars"])
                    or int(py_b["holdEconomyCredit"]) != int(cs_b["holdEconomyCredit"])
                    or int(py_b["winEconomyCredit"]) != int(cs_b["winEconomyCredit"])
                    or py_miss_o != list(cs_b["missingOpening"])
                    or py_miss_h != list(cs_b["missingHold"])
                    or py_miss_w != list(cs_b["missingWin"])
                    or dict(py_b["attribution"]) != dict(cs_b["attribution"])
                ):
                    if len(mismatches) < 25:
                        mismatches.append(
                            f"COALITION_BOSS case={ci} q={bi} gens={case['enabledGenerals']} comfort={bq.get('comfort')}\n"
                            f"  PY: {py_b}\n  CS: {cs_b}"
                        )
    finally:
        rp.selected_policy = orig_selected_policy

    print(
        f"LogicV2 Bridge parity: {len(cases)} cases, {mission_checks} mission evals, "
        f"{camp_checks} camp evals, {tech_checks} tech evals, catalog={cs_out['hash']}, mismatches={len(mismatches)}"
    )
    if mismatches:
        print("\nFirst mismatches:")
        for m in mismatches:
            print(m)
        return 1
    return 0


class LogicV2BridgeParityTests(unittest.TestCase):
    def test_parity_batch(self):
        self.assertEqual(main(), 0)


if __name__ == "__main__":
    raise SystemExit(main())

"""Real headless engine regression proofs for Phase B Camp Anti-Cheese & Full EMP/Disable Immunity.

Runs real Foundry v3 scenarios against the rebuilt headless `generalszh.exe` binary
(`observedTopLevelWindows == 0` asserted on every scenario) proving:
  (a) Active-camp base-defense exclusion ring:
      - Shrouded tile < 750u of living camp returns LBC_SHROUD (never leaks camp location).
      - Revealed KINDOF_FS_BASE_DEFENSE (Patriot/Gattling/Bunker/Stinger/Tunnel) and
        KINDOF_DEMOTRAP (GLADemoTrap) blocked < 750u of living camp (LBC_GENERIC_FAILURE +
        buildObjectNow == nullptr), while ChinaPropagandaCenter is NEVER blocked (LBC_OK).
      - Home-base safe harbor <= 450u of starting CC (Player_1_Start) is ALWAYS allowed
        even when a living camp is < 750u away.
      - Exclusion ring clears automatically as soon as the camp is wiped.
  (b) Outgoing 3.5x camp-vs-base-defense damage multiplier vs 1.0x ordinary enemy damage
      measured via 4 live weapon shots in the real engine.
  (c) Full EMP & Microwave subdual immunity on airborne camp aircraft (no airborne
      EMPUpdate::doDisableAttack one-shot kill!), ground camp roots, camp Battle Drone
      children, and camp Angry Mob / passenger children — paired with live positive-control
      checks proving the exact same EMP Pulse kills normal airborne enemy aircraft and
      disables normal ground tanks, and Microwave Tank subdues normal enemy tanks.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ap_headless_fixture as fixture  # noqa: E402


def _import_world_helpers():
    """Import worlds.generalszh helpers lazily without polluting sys.modules across unittest discover."""
    saved = {
        k: v
        for k, v in sys.modules.items()
        if k in ("BaseClasses", "Options") or k == "worlds" or k.startswith("worlds.")
    }
    had_real_bc = hasattr(sys.modules.get("BaseClasses"), "MultiWorld")
    had_real_aw = hasattr(getattr(sys.modules.get("worlds.AutoWorld"), "World", None), "get_region")
    try:
        fixture._install_archipelago_import_stubs()
        from worlds.generalszh.constants import (
            build_slot_data_shell,
            cluster_runtime_key,
            cluster_unit_location_id,
        )
        from worlds.generalszh.slot_data import canonical_slot_data_json

        return build_slot_data_shell, cluster_runtime_key, cluster_unit_location_id, canonical_slot_data_json
    finally:
        if not (had_real_bc and had_real_aw):
            for k in [
                m for m in list(sys.modules.keys())
                if m in ("BaseClasses", "Options") or m == "worlds" or m.startswith("worlds.")
            ]:
                sys.modules.pop(k, None)
            sys.modules.update(saved)


def _make_foundry_v3_slot_and_inbound(
    *,
    seed_id: str,
    nonce: str,
    starter_generals: list[int],
    map_key: str,
    clusters_spec: list[dict],
    unlocked_groups: list[str],
    initial_cash: int = 10000,
    promotion_mode: str = "earned",
    grant_promotions: list[tuple[str, int]] | None = None,
) -> tuple[dict, dict]:
    """Build a verified Foundry v3 Seed-Slot-Data.json + Bridge-Inbound.json."""
    build_slot_data_shell, cluster_runtime_key, cluster_unit_location_id, canonical_slot_data_json = _import_world_helpers()
    profile_hash, profile_obj = fixture._load_compiled_foundry_combat_profile()
    med_scaling = profile_obj["scaling"]["gameDifficulty"]["medium"]
    weak_by_tier = {
        "easy": ["anti_rifle_infantry"],
        "medium": ["anti_light_vehicle"],
        "hard": ["anti_light_vehicle", "anti_tank"],
    }
    gate_by_tier = {"easy": "none", "medium": "hold", "hard": "win"}

    slot = build_slot_data_shell(
        seed_id=seed_id,
        slot_name="FixturePlayer",
        session_nonce=nonce,
        unlock_preset="default",
    )
    slot["version"] = 3
    slot["sourceHash"] = hashlib.sha256(profile_hash.encode("utf-8")).hexdigest()
    slot["combatProfileHash"] = profile_hash
    slot["combatProfile"] = profile_obj
    slot["candidateOnly"] = True
    slot["starterGenerals"] = list(starter_generals)
    promo_schema = 2 if promotion_mode == "shuffled_optional" else 1
    slot["promotionPolicy"] = {"schemaVersion": promo_schema, "mode": promotion_mode}
    slot["upgradePolicy"] = {"schemaVersion": 3, "delivery": "free"}
    money_policy = {
        "schemaVersion": 2,
        "step": 500,
        "cap": 6000,
        "initialCash": int(initial_cash),
        "rewardsEnabled": False,
        "id": f"starting-money-v2:500:6000:{int(initial_cash)}:0",
    }
    slot["startingMoneyPolicy"] = money_policy
    slot["logicModel"] = "generalszh-foundry-shared-cash-v1"

    built_clusters = []
    for cspec in clusters_spec:
        ci = int(cspec["clusterIndex"])
        tier = str(cspec["tier"])
        ck = f"c{ci:02d}"
        wlist = list(weak_by_tier[tier])
        units = []
        for uspec in cspec["units"]:
            ui = int(uspec["unitIndex"])
            uk = f"u{ui:02d}"
            units.append(
                {
                    "unitKey": uk,
                    "rootId": f"{ck}.{uk}",
                    "runtimeKey": cluster_runtime_key(map_key, ci, ui),
                    "apLocationId": cluster_unit_location_id(map_key, ci, ui),
                    "defenderTemplate": uspec["defenderTemplate"],
                    "displayName": uspec.get("displayName", uspec["defenderTemplate"]),
                    "upgrades": list(uspec.get("upgrades", [])),
                    "weaponSetFlags": list(uspec.get("weaponSetFlags", [])),
                }
            )
        built_clusters.append(
            {
                "clusterKey": ck,
                "label": cspec.get("label", f"{map_key}_{ck}"),
                "tier": tier,
                "clusterClass": wlist[0],
                "primaryRequirement": wlist[0],
                "requiredWeaknesses": wlist,
                "yellowRequirement": None,
                "requiredMissionGate": gate_by_tier[tier],
                "center": copy.deepcopy(cspec["center"]),
                "defendRadius": float(cspec.get("defendRadius", 375.0)),
                "maxChaseRadius": float(cspec.get("maxChaseRadius", 500.0)),
                "tierScaling": copy.deepcopy(med_scaling[tier]),
                "units": units,
            }
        )
    slot["maps"][map_key]["clusters"] = built_clusters

    raw_slot_bytes = canonical_slot_data_json(slot).encode("utf-8")
    slot_hash = "sha256:" + hashlib.sha256(raw_slot_bytes).hexdigest()

    received = [
        {"sequence": idx + 1, "kind": "unlock_group", "groupId": gid}
        for idx, gid in enumerate(unlocked_groups)
    ]
    for pkey, pid in (grant_promotions or []):
        received.append(
            {
                "sequence": len(received) + 1,
                "kind": "grant_promotion",
                "groupId": pkey,
                "apItemId": int(pid),
            }
        )
    inbound = {
        "bridgeVersion": 1,
        "seedId": seed_id,
        "slotName": "FixturePlayer",
        "sessionNonce": nonce,
        "slotDataVersion": 3,
        "slotDataPath": "Seed-Slot-Data.json",
        "slotDataHash": slot_hash,
        "unlockedUnits": [],
        "unlockedBuildings": [],
        "unlockedGroupIds": list(unlocked_groups),
        "completedChecks": [],
        "unlockedGenerals": list(starter_generals),
        "startingGenerals": list(starter_generals),
        "seedStarterGenerals": list(starter_generals),
        "completedLocations": [],
        "capturedBuildingState": [],
        "supplyPileState": [],
        "promotionMode": promotion_mode,
        "upgradeMode": "free-v3",
        "startingMoneyPolicy": copy.deepcopy(money_policy),
        "sessionOptions": {
            "startingCashBonus": 0,
            "productionMultiplier": 1.0,
            "disableZoomLimit": False,
            "starterGenerals": list(starter_generals),
        },
        "receivedItems": received,
    }
    return slot, inbound


def _run_foundry_scenario(
    *,
    scenario_id: str,
    player_general: str,
    starter_generals: list[int],
    map_name: str,
    map_key: str,
    clusters_spec: list[dict],
    unlocked_groups: list[str],
    actions: list[dict],
    promotion_mode: str = "earned",
    grant_promotions: list[tuple[str, int]] | None = None,
    max_frames: int = 3600,
    timeout_sec: float = 90.0,
) -> dict:
    with tempfile.TemporaryDirectory(prefix=f"ap_{scenario_id}_") as td:
        root = Path(td)
        staged = root / "staged"
        staged.mkdir(parents=True, exist_ok=True)
        out_dir = root / "out"
        slot, inbound = _make_foundry_v3_slot_and_inbound(
            seed_id=f"seed-{scenario_id}",
            nonce=f"nonce-{scenario_id}",
            starter_generals=starter_generals,
            map_key=map_key,
            clusters_spec=clusters_spec,
            unlocked_groups=unlocked_groups,
            promotion_mode=promotion_mode,
            grant_promotions=grant_promotions,
        )
        _, _, _, canonical_slot_data_json = _import_world_helpers()
        slot_file = staged / "Seed-Slot-Data.json"
        inbound_file = staged / "Bridge-Inbound.json"
        slot_file.write_bytes(canonical_slot_data_json(slot).encode("utf-8"))
        inbound_file.write_text(json.dumps(inbound, indent=2) + "\n", encoding="utf-8")

        scenario_doc = {
            "scenarioId": scenario_id,
            "description": scenario_id,
            "map": map_name,
            "playerGeneral": player_general,
            "difficulty": "normal",
            "telemetryIntervalFrames": 15,
            "maxFrames": max_frames,
            "maxWallClockSeconds": int(timeout_sec),
            "initialSeedSlotDataFile": str(slot_file),
            "initialBridgeInboundFile": str(inbound_file),
            "actions": actions,
        }
        sc_path = root / f"{scenario_id}.json"
        sc_path.write_text(json.dumps(scenario_doc, indent=2) + "\n", encoding="utf-8")
        receipt = fixture.run_scenario(
            scenario_path=sc_path,
            runtime_dir=fixture.DEFAULT_RUNTIME_DIR,
            out_dir=out_dir,
            timeout_sec=timeout_sec,
        )
        # Preserve diagnostic snippet on failure before TemporaryDirectory cleans up.
        if not receipt.get("passed"):
            ev_path = out_dir / "events.jsonl"
            tail = ev_path.read_text(encoding="utf-8", errors="replace").splitlines()[-20:] if ev_path.is_file() else []
            receipt["_eventsTail"] = tail
        return receipt


class TestCampAntiCheeseAndEmpHeadless(unittest.TestCase):
    """Real headless engine verification for Phase B C++ guarantees."""

    @classmethod
    def setUpClass(cls) -> None:
        exe = fixture.DEFAULT_RUNTIME_DIR / "generalszh.exe"
        if not exe.is_file():
            raise unittest.SkipTest(f"Staged headless binary missing at {exe}")

    def test_a1_exclusion_ring_shroud_safe_harbor_propaganda_and_wipe_clear(self) -> None:
        """Prove exclusion ring (<750u), shroud-first check, <=450u CC safe harbor, Propaganda exempt, and post-wipe clear."""
        # GC_TankGeneral Player_1_Start = (422.1, 432.9).
        # Camp c00 at (1320, 760) => dist(CC, camp) = 955.6u; exclusion radius = 500 + 250 = 750u.
        # Safe harbor spot (740, 560) => dist(CC) = 342.4u <= 450u AND dist(camp) = 613.5u < 750u!
        # Camp-ring spot (1100, 760) => dist(CC) = 752.7u > 450u AND dist(camp) = 220.0u < 750u!
        clusters = [
            {
                "clusterIndex": 0,
                "tier": "easy",
                "center": {"x": 1320.0, "y": 760.0, "radius": 150.0},
                "defendRadius": 375.0,
                "maxChaseRadius": 500.0,
                "units": [
                    {"unitIndex": 1, "defenderTemplate": "GLATankScorpion"},
                ],
            }
        ]
        actions = [
            {"type": "fast_forward", "frames": 15, "untilSpawnedChecksMin": 1, "maxFrames": 240},
            # Wait for GC_TankGeneral's opening scripted full-map intro reveal to expire (~10-12s) so outside-base tiles are shrouded/fogged.
            {"type": "fast_forward", "frames": 450},
            # Build prerequisites (Power + Barracks + Supply + WarFactory) so Gattling, Bunker, and PropagandaCenter are makeable.
            {
                "type": "build",
                "template": "Nuke_ChinaPowerPlant",
                "pos": {"anchor": "local_cc", "dx": -140, "dy": -120},
                "instantComplete": True,
                "autoFindLocation": True,
            },
            {
                "type": "build",
                "template": "Nuke_ChinaBarracks",
                "pos": {"anchor": "local_cc", "dx": -160, "dy": 100},
                "instantComplete": True,
                "autoFindLocation": True,
            },
            {
                "type": "build",
                "template": "Nuke_ChinaSupplyCenter",
                "pos": {"anchor": "local_cc", "dx": 140, "dy": -140},
                "instantComplete": True,
                "autoFindLocation": True,
            },
            {
                "type": "build",
                "template": "Nuke_ChinaWarFactory",
                "pos": {"anchor": "local_cc", "dx": -20, "dy": 220},
                "instantComplete": True,
                "autoFindLocation": True,
            },
            # 1. Safe-harbor carve-out: <= 450u from starting CC AND < 750u from living camp -> MUST SUCCEED (LBC_OK).
            {
                "type": "build",
                "template": "Nuke_ChinaGattlingCannon",
                "pos": {"x": 740.0, "y": 560.0},
                "expectPlacementCode": "ok",
                "autoFindLocation": False,
                "skipClearPath": True,
                "dryRun": True,
            },
            # 2. Shroud-first check: shrouded cell < 750u of living camp -> MUST return LBC_SHROUD (never leaks camp!).
            {
                "type": "build",
                "template": "Nuke_ChinaGattlingCannon",
                "pos": {"x": 1160.0, "y": 820.0},
                "expectPlacementCode": "shroud",
                "autoFindLocation": False,
                "skipClearPath": True,
            },
            # Reveal around (1160, 820) using an unarmed local Radar Van offset from footprint so (1160, 820) is clear & unobstructed.
            {
                "type": "spawn_unit",
                "template": "GLAVehicleRadarVan",
                "owner": "local",
                "tag": "scout_offset",
                "holdPosition": True,
                "pos": {"x": 1000.0, "y": 820.0},
            },
            {"type": "fast_forward", "frames": 10},
            {
                "type": "assert",
                "label": "camp_ring_spot_clear_shroud",
                "positionRevealed": {"x": 1160.0, "y": 820.0},
            },
            # 3. Living camp exclusion ring: Gattling & Bunker MUST return LBC_GENERIC_FAILURE + buildObjectNow==nullptr!
            {
                "type": "build",
                "template": "Nuke_ChinaGattlingCannon",
                "pos": {"x": 1160.0, "y": 820.0},
                "expectPlacementCode": "generic_failure",
                "autoFindLocation": False,
                "skipClearPath": True,
            },
            {
                "type": "build",
                "template": "Nuke_ChinaBunker",
                "pos": {"x": 1160.0, "y": 820.0},
                "expectPlacementCode": "generic_failure",
                "autoFindLocation": False,
                "skipClearPath": True,
            },
            # 4. ChinaPropagandaCenter (in Shared_BaseDefenses, NOT KINDOF_FS_BASE_DEFENSE) MUST NEVER BE BLOCKED!
            {
                "type": "build",
                "template": "Nuke_ChinaPropagandaCenter",
                "pos": {"x": 1160.0, "y": 820.0},
                "expectPlacementCode": "ok",
                "autoFindLocation": False,
                "skipClearPath": True,
                "dryRun": True,
            },
            # 5. Wipe the camp cleanly, then re-test exact same (1160, 820) coordinates -> MUST NOW BE LBC_OK & BUILD!
            {
                "type": "spawn_unit",
                "template": "ChinaTankOverlord",
                "owner": "local",
                "count": 3,
                "veterancy": 3,
                "tag": "camp_killer",
                "pos": {"anchorCheckId": "cluster.tank.c00.u01", "dx": -90, "dy": 0},
            },
            {
                "type": "command",
                "verb": "attack",
                "template": "ChinaTankOverlord",
                "targetCheckId": "cluster.tank.c00.u01",
            },
            {"type": "fast_forward", "untilCheckComplete": "cluster.tank.c00.u01", "maxFrames": 600},
            {"type": "command", "verb": "despawn", "template": "ChinaTankOverlord"},
            {"type": "fast_forward", "frames": 5},
            {
                "type": "build",
                "template": "Nuke_ChinaGattlingCannon",
                "tag": "post_wipe_gattling",
                "pos": {"x": 1160.0, "y": 820.0},
                "expectPlacementCode": "ok",
                "autoFindLocation": False,
                "skipClearPath": True,
                "instantComplete": True,
            },
            {
                "type": "assert",
                "label": "post_wipe_gattling_built_cleanly",
                "checkComplete": "cluster.tank.c00.u01",
                "tagConstructed": "post_wipe_gattling",
            },
        ]
        receipt = _run_foundry_scenario(
            scenario_id="phase_b_exclusion_ring_china",
            player_general="nuke",
            starter_generals=[0, 5, 6],
            map_name="GC_TankGeneral",
            map_key="tank",
            clusters_spec=clusters,
            unlocked_groups=[
                "Shared_BaseDefenses",
                "Shared_WarFactoriesArmsDealers",
                "Shared_TechBuildings",
            ],
            actions=actions,
        )
        self.assertEqual(receipt["observedTopLevelWindows"], 0)
        self.assertTrue(receipt["passed"], f"Failed: {receipt.get('summary', {}).get('failureReason')} tail={receipt.get('_eventsTail')}")

    def test_a2_gla_demo_trap_and_tunnel_blocked_near_camp_allowed_after_wipe(self) -> None:
        """Prove GLA Demo Trap (KINDOF_DEMOTRAP) and Tunnel Network are blocked <750u and allowed post-wipe."""
        clusters = [
            {
                "clusterIndex": 0,
                "tier": "easy",
                "center": {"x": 1320.0, "y": 760.0, "radius": 150.0},
                "defendRadius": 375.0,
                "maxChaseRadius": 500.0,
                "units": [
                    {"unitIndex": 1, "defenderTemplate": "GLATankScorpion"},
                ],
            }
        ]
        actions = [
            {"type": "fast_forward", "frames": 15, "untilSpawnedChecksMin": 1, "maxFrames": 240},
            # Prerequisites: Barracks (for TunnelNetwork) + SupplyStash -> ArmsDealer (for DemoTrap).
            {
                "type": "build",
                "template": "Chem_GLABarracks",
                "pos": {"anchor": "local_cc", "dx": -140, "dy": 100},
                "instantComplete": True,
                "autoFindLocation": True,
            },
            {
                "type": "build",
                "template": "Chem_GLASupplyStash",
                "pos": {"anchor": "local_cc", "dx": 140, "dy": -140},
                "instantComplete": True,
                "autoFindLocation": True,
            },
            {
                "type": "build",
                "template": "Chem_GLAArmsDealer",
                "pos": {"anchor": "local_cc", "dx": -40, "dy": 220},
                "instantComplete": True,
                "autoFindLocation": True,
            },
            {
                "type": "spawn_unit",
                "template": "GLAVehicleRadarVan",
                "owner": "local",
                "tag": "gla_scout",
                "holdPosition": True,
                "pos": {"x": 960.0, "y": 760.0},
            },
            {"type": "fast_forward", "frames": 10},
            # Demo Trap & Tunnel Network blocked < 750u of living camp.
            {
                "type": "build",
                "template": "Chem_GLADemoTrap",
                "pos": {"x": 1100.0, "y": 760.0},
                "expectPlacementCode": "generic_failure",
                "autoFindLocation": False,
                "skipClearPath": True,
            },
            {
                "type": "build",
                "template": "Chem_GLATunnelNetwork",
                "pos": {"x": 1100.0, "y": 760.0},
                "expectPlacementCode": "generic_failure",
                "autoFindLocation": False,
                "skipClearPath": True,
            },
            # Demo Trap allowed inside <= 450u home-base safe harbor.
            {
                "type": "build",
                "template": "Chem_GLADemoTrap",
                "pos": {"x": 740.0, "y": 560.0},
                "expectPlacementCode": "ok",
                "autoFindLocation": False,
                "skipClearPath": True,
                "dryRun": True,
            },
            # Wipe camp -> Demo Trap now allowed at (1100, 760).
            {
                "type": "spawn_unit",
                "template": "ChinaTankOverlord",
                "owner": "local",
                "count": 3,
                "veterancy": 3,
                "pos": {"anchorCheckId": "cluster.tank.c00.u01", "dx": -90, "dy": 0},
            },
            {
                "type": "command",
                "verb": "attack",
                "template": "ChinaTankOverlord",
                "targetCheckId": "cluster.tank.c00.u01",
            },
            {"type": "fast_forward", "untilCheckComplete": "cluster.tank.c00.u01", "maxFrames": 600},
            {"type": "command", "verb": "despawn", "template": "ChinaTankOverlord"},
            {"type": "fast_forward", "frames": 5},
            {
                "type": "build",
                "template": "Chem_GLADemoTrap",
                "tag": "post_wipe_demotrap",
                "pos": {"x": 1100.0, "y": 760.0},
                "expectPlacementCode": "ok",
                "autoFindLocation": False,
                "skipClearPath": True,
                "instantComplete": True,
            },
            {
                "type": "assert",
                "label": "post_wipe_demotrap_built",
                "tagConstructed": "post_wipe_demotrap",
            },
        ]
        receipt = _run_foundry_scenario(
            scenario_id="phase_b_exclusion_ring_gla_demotrap",
            player_general="toxin",
            starter_generals=[0, 5, 6],
            map_name="GC_TankGeneral",
            map_key="tank",
            clusters_spec=clusters,
            unlocked_groups=["Shared_BaseDefenses", "Shared_WarFactoriesArmsDealers"],
            actions=actions,
        )
        self.assertEqual(receipt["observedTopLevelWindows"], 0)
        self.assertTrue(receipt["passed"], f"Failed: {receipt.get('summary', {}).get('failureReason')} tail={receipt.get('_eventsTail')}")

    def test_b_camp_vs_base_defense_3_5x_damage_multiplier(self) -> None:
        """Prove exact 3.5x outgoing camp damage vs KINDOF_FS_BASE_DEFENSE while normal enemy AI stays 1.0x."""
        # Two identical easy-tier ChinaTankBattleMaster camps (DelayBetweenShots=2000ms=60f, PrimaryDamage=60)
        # + two identical normal non-camp enemy ChinaTankBattleMasters firing EXACTLY 1 shot each in a 45-frame window.
        clusters = [
            {
                "clusterIndex": 0,
                "tier": "easy",
                "center": {"x": 1380.0, "y": 790.0, "radius": 150.0},
                "defendRadius": 375.0,
                "maxChaseRadius": 500.0,
                "units": [
                    {"unitIndex": 1, "defenderTemplate": "ChinaTankBattleMaster"},
                ],
            },
            {
                "clusterIndex": 1,
                "tier": "easy",
                "center": {"x": 1380.0, "y": 1350.0, "radius": 150.0},
                "defendRadius": 375.0,
                "maxChaseRadius": 500.0,
                "units": [
                    {"unitIndex": 1, "defenderTemplate": "ChinaTankBattleMaster"},
                ],
            },
        ]
        actions = [
            {"type": "fast_forward", "frames": 15, "untilSpawnedChecksMin": 2, "maxFrames": 240},
            # Pair 1 (camp): c00.u01 vs Patriot (KINDOF_FS_BASE_DEFENSE, unpowered), c01.u01 vs Barracks (control).
            # Place targets directly EAST (+X, default tank facing) within 110u (<150u AttackRange) so turrets aim immediately
            # and fire cleanly within 45 frames (< 60-frame reload -> mathematically guaranteed 1 shot each).
            {
                "type": "spawn_unit",
                "template": "AmericaPatriotBattery",
                "owner": "local",
                "tag": "patriot_vs_camp",
                "pos": {"anchorCheckId": "cluster.tank.c00.u01", "dx": 100, "dy": 0},
            },
            {
                "type": "spawn_unit",
                "template": "AmericaBarracks",
                "owner": "local",
                "tag": "barracks_vs_camp",
                "pos": {"anchorCheckId": "cluster.tank.c01.u01", "dx": 100, "dy": 0},
            },
            # Pair 2 (normal non-camp enemy AI): two isolated ChinaTankBattleMasters vs Patriot & Barracks.
            {
                "type": "spawn_unit",
                "template": "ChinaTankBattleMaster",
                "owner": "enemy",
                "tag": "norm_bm_def",
                "holdPosition": True,
                "pos": {"x": 820.0, "y": 1360.0},
            },
            {
                "type": "spawn_unit",
                "template": "AmericaPatriotBattery",
                "owner": "local",
                "tag": "patriot_vs_normal",
                "pos": {"x": 920.0, "y": 1360.0},
            },
            {
                "type": "spawn_unit",
                "template": "ChinaTankBattleMaster",
                "owner": "enemy",
                "tag": "norm_bm_ctrl",
                "holdPosition": True,
                "pos": {"x": 820.0, "y": 1680.0},
            },
            {
                "type": "spawn_unit",
                "template": "AmericaBarracks",
                "owner": "local",
                "tag": "barracks_vs_normal",
                "pos": {"x": 920.0, "y": 1680.0},
            },
            # Fire 1 shot from each of the 4 tanks simultaneously; 45 frames < 60-frame reload guarantees exactly 1 hit each!
            {
                "type": "command",
                "verb": "fire_weapon",
                "owner": "enemy",
                "actorCheckId": "cluster.tank.c00.u01",
                "weaponSlot": "primary",
                "maxShots": 1,
                "targetTag": "patriot_vs_camp",
            },
            {
                "type": "command",
                "verb": "fire_weapon",
                "owner": "enemy",
                "actorCheckId": "cluster.tank.c01.u01",
                "weaponSlot": "primary",
                "maxShots": 1,
                "targetTag": "barracks_vs_camp",
            },
            {
                "type": "command",
                "verb": "fire_weapon",
                "owner": "enemy",
                "tag": "norm_bm_def",
                "weaponSlot": "primary",
                "maxShots": 1,
                "targetTag": "patriot_vs_normal",
            },
            {
                "type": "command",
                "verb": "fire_weapon",
                "owner": "enemy",
                "tag": "norm_bm_ctrl",
                "weaponSlot": "primary",
                "maxShots": 1,
                "targetTag": "barracks_vs_normal",
            },
            {"type": "fast_forward", "frames": 45},
            {
                "type": "assert",
                "label": "camp_vs_defense_exact_3_5x_multiplier",
                "damageRatioCheck": {
                    "campDefenseTag": "patriot_vs_camp",
                    "campControlTag": "barracks_vs_camp",
                    "normalDefenseTag": "patriot_vs_normal",
                    "normalControlTag": "barracks_vs_normal",
                    "expectedRatio": 3.5,
                    "tolerance": 0.02,
                },
            },
        ]
        receipt = _run_foundry_scenario(
            scenario_id="phase_b_camp_vs_defense_3_5x",
            player_general="superweapon",
            starter_generals=[2, 5, 6],
            map_name="GC_TankGeneral",
            map_key="tank",
            clusters_spec=clusters,
            unlocked_groups=[],
            actions=actions,
        )
        self.assertEqual(receipt["observedTopLevelWindows"], 0)
        self.assertTrue(receipt["passed"], f"Failed: {receipt.get('summary', {}).get('failureReason')} tail={receipt.get('_eventsTail')}")

    def test_c_full_emp_and_microwave_immunity_on_airborne_roots_drones_and_children(self) -> None:
        """Prove airborne camp Comanche, ground camp Crusader root, Battle Drone child, and Mob children are immune to EMP & Microwave."""
        clusters = [
            {
                "clusterIndex": 0,
                "tier": "medium",
                "center": {"x": 1380.0, "y": 790.0, "radius": 150.0},
                "defendRadius": 375.0,
                "maxChaseRadius": 500.0,
                "units": [
                    {"unitIndex": 1, "defenderTemplate": "AmericaVehicleComanche"},
                    {
                        "unitIndex": 2,
                        "defenderTemplate": "AmericaTankCrusader",
                        "upgrades": ["Upgrade_AmericaBattleDrone"],
                    },
                ],
            },
            {
                "clusterIndex": 1,
                "tier": "easy",
                "center": {"x": 820.0, "y": 1360.0, "radius": 150.0},
                "defendRadius": 375.0,
                "maxChaseRadius": 500.0,
                "units": [
                    {"unitIndex": 1, "defenderTemplate": "GLAInfantryAngryMobNexus"},
                    {"unitIndex": 2, "defenderTemplate": "ChinaVehicleListeningOutpost"},
                ],
            },
        ]
        actions = [
            {"type": "fast_forward", "frames": 45, "untilSpawnedChecksMin": 4, "maxFrames": 300},
            # Verify camp Comanche is genuinely airborne and camp Crusader (Battle Drone), Angry Mob, and Listening Outpost (TankHunter passengers) have living camp children.
            {
                "type": "assert",
                "label": "pre_emp_camp_airborne_and_children_ready",
                "checkAirborne": "cluster.tank.c00.u01",
                "checkNotDisabled": [
                    "cluster.tank.c00.u01",
                    "cluster.tank.c00.u02",
                    "cluster.tank.c01.u01",
                    "cluster.tank.c01.u02",
                ],
                "checkChildrenNotDisabled": [
                    "cluster.tank.c00.u02",
                    "cluster.tank.c01.u01",
                    "cluster.tank.c01.u02",
                ],
            },
            # Spawn normal non-camp enemy controls right at camp c00 so the EXACT same EMP Pulse hits both camp and controls!
            {
                "type": "spawn_unit",
                "template": "AmericaVehicleComanche",
                "owner": "enemy",
                "tag": "ctrl_air_comanche",
                "pos": {"anchorCheckId": "cluster.tank.c00.u01", "dx": 40, "dy": 0},
            },
            {
                "type": "command",
                "verb": "move",
                "owner": "enemy",
                "tag": "ctrl_air_comanche",
                "pos": {"anchorCheckId": "cluster.tank.c00.u01", "dx": 20, "dy": 0},
            },
            {
                "type": "spawn_unit",
                "template": "AmericaTankCrusader",
                "owner": "enemy",
                "tag": "ctrl_ground_crusader",
                "holdPosition": True,
                "pos": {"anchorCheckId": "cluster.tank.c00.u02", "dx": 40, "dy": 0},
            },
            {"type": "fast_forward", "frames": 45},
            # Fire China EMP Pulse directly onto camp c00 (hits airborne camp Comanche, camp Crusader + Drone, AND both normal controls!).
            {
                "type": "command",
                "verb": "special_power",
                "specialPower": "SuperweaponEMPPulse",
                "force": True,
                "pos": {"anchorCheckId": "cluster.tank.c00.u01", "dx": 0, "dy": 0},
            },
            {"type": "fast_forward", "frames": 180},
            # Fire EMP Pulse directly onto c00.u02 (Crusader + Battle Drone) and c01.u02 (Listening Outpost + TankHunter passengers + Mob children).
            {
                "type": "command",
                "verb": "special_power",
                "specialPower": "SuperweaponEMPPulse",
                "force": True,
                "pos": {"anchorCheckId": "cluster.tank.c00.u02", "dx": 0, "dy": 0},
            },
            {"type": "fast_forward", "frames": 180},
            {
                "type": "command",
                "verb": "special_power",
                "specialPower": "SuperweaponEMPPulse",
                "force": True,
                "pos": {"anchorCheckId": "cluster.tank.c01.u02", "dx": 0, "dy": 0},
            },
            {"type": "fast_forward", "frames": 180},
            # Assert:
            # - Normal control airborne Comanche WAS killed by EMP!
            # - Normal control ground Crusader WAS EMP-disabled!
            # - Camp airborne Comanche is STILL ALIVE, STILL AIRBORNE, and NOT DISABLED!
            # - Camp ground Crusader root, Battle Drone child, Angry Mob children, and Listening Outpost + TankHunter passengers are NOT DISABLED!
            {
                "type": "assert",
                "label": "emp_pulse_kills_normal_air_and_disables_normal_tank_but_camp_100pct_immune",
                "tagDead": "ctrl_air_comanche",
                "tagDisabledEmp": "ctrl_ground_crusader",
                "checkAlive": [
                    "cluster.tank.c00.u01",
                    "cluster.tank.c00.u02",
                    "cluster.tank.c01.u01",
                    "cluster.tank.c01.u02",
                ],
                "checkAirborne": "cluster.tank.c00.u01",
                "checkNotDisabled": [
                    "cluster.tank.c00.u01",
                    "cluster.tank.c00.u02",
                    "cluster.tank.c01.u01",
                    "cluster.tank.c01.u02",
                ],
                "checkChildrenNotDisabled": [
                    "cluster.tank.c00.u02",
                    "cluster.tank.c01.u01",
                    "cluster.tank.c01.u02",
                ],
            },
            # Subdual immunity test (ChinaTankECM uses DAMAGE_SUBDUAL_VEHICLE -> ActiveBody::canBeSubdued + setDisabledUntil(DISABLED_SUBDUED)):
            # 1) Normal non-camp enemy tank MUST become DISABLED_SUBDUED (positive control).
            {
                "type": "spawn_unit",
                "template": "AmericaTankCrusader",
                "owner": "enemy",
                "tag": "ctrl_subdual_tank_victim",
                "holdPosition": True,
                "pos": {"x": 1850.0, "y": 500.0},
            },
            {
                "type": "spawn_unit",
                "template": "ChinaTankECM",
                "owner": "local",
                "tag": "local_ecm_ctrl",
                "pos": {"x": 1720.0, "y": 500.0},
            },
            {
                "type": "command",
                "verb": "attack",
                "tag": "local_ecm_ctrl",
                "targetTag": "ctrl_subdual_tank_victim",
            },
            # 2) ECM Tanks firing continuously at camp Crusader root, Battle Drone child, AND Listening Outpost!
            {
                "type": "spawn_unit",
                "template": "ChinaTankECM",
                "owner": "local",
                "tag": "local_ecm_camp_root",
                "pos": {"anchorCheckId": "cluster.tank.c00.u02", "dx": -120, "dy": 0},
            },
            {
                "type": "command",
                "verb": "attack",
                "tag": "local_ecm_camp_root",
                "targetCheckId": "cluster.tank.c00.u02",
            },
            {
                "type": "spawn_unit",
                "template": "ChinaTankECM",
                "owner": "local",
                "tag": "local_ecm_camp_drone",
                "pos": {"anchorCheckId": "cluster.tank.c00.u02", "dx": -120, "dy": 60},
            },
            {
                "type": "command",
                "verb": "attack",
                "tag": "local_ecm_camp_drone",
                "targetCheckChild": "cluster.tank.c00.u02",
            },
            {
                "type": "spawn_unit",
                "template": "ChinaTankECM",
                "owner": "local",
                "tag": "local_ecm_camp_outpost",
                "pos": {"anchorCheckId": "cluster.tank.c01.u02", "dx": -120, "dy": 0},
            },
            {
                "type": "command",
                "verb": "attack",
                "tag": "local_ecm_camp_outpost",
                "targetCheckId": "cluster.tank.c01.u02",
            },
            {"type": "fast_forward", "frames": 180},
            {
                "type": "assert",
                "label": "ecm_subdues_normal_tank_but_camp_root_drone_and_passengers_have_zero_subdual",
                "tagDisabledSubdued": "ctrl_subdual_tank_victim",
                "checkNotDisabled": [
                    "cluster.tank.c00.u01",
                    "cluster.tank.c00.u02",
                    "cluster.tank.c01.u01",
                    "cluster.tank.c01.u02",
                ],
                "checkChildrenNotDisabled": [
                    "cluster.tank.c00.u02",
                    "cluster.tank.c01.u01",
                    "cluster.tank.c01.u02",
                ],
            },
        ]
        receipt = _run_foundry_scenario(
            scenario_id="phase_b_emp_and_microwave_immunity",
            player_general="tank",
            starter_generals=[0, 3, 6],
            map_name="GC_TankGeneral",
            map_key="tank",
            clusters_spec=clusters,
            unlocked_groups=[],
            actions=actions,
            promotion_mode="shuffled_optional",
            grant_promotions=[("tank:SCIENCE_EMPPulse", 270101027)],
            max_frames=3600,
        )
        self.assertEqual(receipt["observedTopLevelWindows"], 0)
        self.assertTrue(receipt["passed"], f"Failed: {receipt.get('summary', {}).get('failureReason')} tail={receipt.get('_eventsTail')}")

    def test_c2_emp_patriot_and_orphaned_drone_crash_clears_ring(self) -> None:
        """Prove SupW EMP Patriot cannot EMP-kill airborne camp Comanche AND killing a drone-bearing camp unit crashes its orphaned drone and clears the exclusion ring."""
        # Player_1_Start = (422.1, 432.9).
        # Camp c00 at (1040, 440):
        #   - Safe-harbor EMP Patriots at (760, 390) & (760, 490) => dist(CC) <= 343u <= 450u (legal to build!)
        #     and dist(Patriot, camp) = 284u < 360u VisionRange / 400u AA range (outside camp Comanche 200u gun range!).
        #   - Ring test spot (1160, 820) => dist(CC) = 833u > 450u AND dist(camp) = 398u < 750u!
        clusters = [
            {
                "clusterIndex": 0,
                "tier": "medium",
                "center": {"x": 1040.0, "y": 440.0, "radius": 150.0},
                "defendRadius": 375.0,
                "maxChaseRadius": 500.0,
                "units": [
                    {"unitIndex": 1, "defenderTemplate": "AmericaVehicleComanche"},
                    {
                        "unitIndex": 2,
                        "defenderTemplate": "AmericaTankCrusader",
                        "upgrades": ["Upgrade_AmericaBattleDrone"],
                    },
                ],
            }
        ]
        actions = [
            {"type": "fast_forward", "frames": 45, "untilSpawnedChecksMin": 2, "maxFrames": 300},
            # Build prerequisites + power so SupW EMP Patriots are legitimately constructed & powered.
            {
                "type": "build",
                "template": "SupW_AmericaPowerPlant",
                "pos": {"anchor": "local_cc", "dx": -140, "dy": -120},
                "instantComplete": True,
                "autoFindLocation": True,
            },
            {
                "type": "build",
                "template": "SupW_AmericaPowerPlant",
                "pos": {"anchor": "local_cc", "dx": -220, "dy": -120},
                "instantComplete": True,
                "autoFindLocation": True,
            },
            # Spawn normal airborne enemy Comanche right beside camp Comanche as live EMP Patriot positive control.
            {
                "type": "spawn_unit",
                "template": "AmericaVehicleComanche",
                "owner": "enemy",
                "tag": "ctrl_patriot_air_comanche",
                "pos": {"anchorCheckId": "cluster.tank.c00.u01", "dx": -40, "dy": -30},
            },
            {
                "type": "command",
                "verb": "move",
                "owner": "enemy",
                "tag": "ctrl_patriot_air_comanche",
                "pos": {"anchorCheckId": "cluster.tank.c00.u01", "dx": -20, "dy": -30},
            },
            {"type": "fast_forward", "frames": 30},
            # Reveal camp area so both SupW EMP Patriots have clear target vision.
            {
                "type": "spawn_unit",
                "template": "GLAVehicleRadarVan",
                "owner": "local",
                "tag": "ring_scout",
                "holdPosition": True,
                "pos": {"x": 1000.0, "y": 820.0},
            },
            {"type": "fast_forward", "frames": 15},
            # Legitimately construct two powered SupW EMP Patriots inside the <= 450u safe harbor!
            {
                "type": "build",
                "template": "SupW_AmericaPatriotBattery",
                "tag": "emp_patriot_ctrl",
                "pos": {"x": 760.0, "y": 390.0},
                "instantComplete": True,
                "autoFindLocation": False,
                "skipClearPath": True,
            },
            {
                "type": "build",
                "template": "SupW_AmericaPatriotBattery",
                "tag": "emp_patriot_camp",
                "pos": {"x": 760.0, "y": 490.0},
                "instantComplete": True,
                "autoFindLocation": False,
                "skipClearPath": True,
            },
            {
                "type": "command",
                "verb": "fire_weapon",
                "tag": "emp_patriot_ctrl",
                "weaponSlot": "tertiary",
                "maxShots": 4,
                "targetTag": "ctrl_patriot_air_comanche",
            },
            {
                "type": "command",
                "verb": "fire_weapon",
                "tag": "emp_patriot_camp",
                "weaponSlot": "tertiary",
                "maxShots": 4,
                "targetCheckId": "cluster.tank.c00.u01",
            },
            {"type": "fast_forward", "frames": 120},
            # Despawn Patriots after first EMP salvo so pure explosive missile damage doesn't whittle down camp Comanche later.
            {"type": "command", "verb": "despawn", "tag": "emp_patriot_ctrl", "allowEmptyActor": True},
            {"type": "command", "verb": "despawn", "tag": "emp_patriot_camp", "allowEmptyActor": True},
            {"type": "fast_forward", "frames": 30},
            # Normal airborne Comanche WAS killed by EMP Patriot; camp airborne Comanche is STILL ALIVE, AIRBORNE, NOT DISABLED!
            {
                "type": "assert",
                "label": "emp_patriot_kills_normal_air_but_camp_comanche_survives_airborne_not_disabled",
                "tagDead": "ctrl_patriot_air_comanche",
                "checkAlive": ["cluster.tank.c00.u01", "cluster.tank.c00.u02"],
                "checkAirborne": "cluster.tank.c00.u01",
                "checkNotDisabled": ["cluster.tank.c00.u01", "cluster.tank.c00.u02"],
                "checkChildrenNotDisabled": ["cluster.tank.c00.u02"],
            },
            # Verify exclusion ring is currently active at (1160, 820) while camp + Battle Drone are alive.
            {
                "type": "build",
                "template": "SupW_AmericaPatriotBattery",
                "pos": {"x": 1160.0, "y": 820.0},
                "expectPlacementCode": "generic_failure",
                "autoFindLocation": False,
                "skipClearPath": True,
            },
            # Kill BOTH camp roots (Comanche + Crusader with Battle Drone) -> Battle Drone MUST crash via DISABLED_UNMANNED
            # instead of hovering immortal forever and locking the exclusion ring!
            {
                "type": "spawn_unit",
                "template": "ChinaTankGattling",
                "owner": "local",
                "count": 6,
                "veterancy": 3,
                "pos": {"anchorCheckId": "cluster.tank.c00.u01", "dx": -120, "dy": -60},
            },
            {
                "type": "spawn_unit",
                "template": "ChinaTankOverlord",
                "owner": "local",
                "count": 4,
                "veterancy": 3,
                "pos": {"anchorCheckId": "cluster.tank.c00.u02", "dx": -120, "dy": 60},
            },
            {
                "type": "command",
                "verb": "attack",
                "template": "ChinaTankGattling",
                "targetCheckId": "cluster.tank.c00.u01",
            },
            {
                "type": "command",
                "verb": "attack",
                "template": "ChinaTankOverlord",
                "targetCheckId": "cluster.tank.c00.u02",
            },
            {"type": "fast_forward", "untilCheckComplete": "cluster.tank.c00.u01", "maxFrames": 600},
            {"type": "fast_forward", "untilCheckComplete": "cluster.tank.c00.u02", "maxFrames": 600},
            {"type": "command", "verb": "despawn", "template": "ChinaTankGattling"},
            {"type": "command", "verb": "despawn", "template": "ChinaTankOverlord"},
            # Allow orphaned Battle Drone to finish crashing via SlavedUpdate -> setDisabled(DISABLED_UNMANNED).
            {"type": "fast_forward", "frames": 90},
            {
                "type": "build",
                "template": "SupW_AmericaPatriotBattery",
                "tag": "post_drone_crash_patriot",
                "pos": {"x": 1160.0, "y": 820.0},
                "expectPlacementCode": "ok",
                "autoFindLocation": False,
                "skipClearPath": True,
                "instantComplete": True,
            },
            {
                "type": "assert",
                "label": "orphaned_drone_crashed_and_ring_cleared",
                "checkComplete": "cluster.tank.c00.u02",
                "tagConstructed": "post_drone_crash_patriot",
            },
        ]
        receipt = _run_foundry_scenario(
            scenario_id="phase_b_emp_patriot_and_drone_crash",
            player_general="superweapon",
            starter_generals=[2, 5, 6],
            map_name="GC_TankGeneral",
            map_key="tank",
            clusters_spec=clusters,
            unlocked_groups=["Shared_BaseDefenses"],
            actions=actions,
            max_frames=3600,
        )
        self.assertEqual(receipt["observedTopLevelWindows"], 0)
        self.assertTrue(receipt["passed"], f"Failed: {receipt.get('summary', {}).get('failureReason')} tail={receipt.get('_eventsTail')}")

    def test_a3_ocl_fields_and_debris_never_lock_exclusion_ring_after_wipe(self) -> None:
        """Prove death/weapon OCL hazards (Nuke RadiationField, Toxin PoisonField, debris) never lock the ring after wipe."""
        for label, defender in (
            ("nuke_bm_radiation_ocl", "Nuke_ChinaTankBattleMaster"),
            ("toxin_truck_poison_ocl", "GLAVehicleToxinTruck"),
        ):
            with self.subTest(defender=defender):
                clusters = [
                    {
                        "clusterIndex": 0,
                        "tier": "easy",
                        "center": {"x": 1320.0, "y": 760.0, "radius": 150.0},
                        "defendRadius": 375.0,
                        "maxChaseRadius": 500.0,
                        "units": [{"unitIndex": 1, "defenderTemplate": defender}],
                    }
                ]
                actions = [
                    {"type": "fast_forward", "frames": 30, "untilSpawnedChecksMin": 1, "maxFrames": 240},
                    {
                        "type": "build",
                        "template": "Tank_ChinaPowerPlant",
                        "pos": {"anchor": "local_cc", "dx": -140, "dy": -120},
                        "instantComplete": True,
                        "autoFindLocation": True,
                    },
                    {
                        "type": "spawn_unit",
                        "template": "GLAVehicleRadarVan",
                        "owner": "local",
                        "holdPosition": True,
                        "pos": {"x": 1000.0, "y": 820.0},
                    },
                    {"type": "fast_forward", "frames": 10},
                    {
                        "type": "build",
                        "template": "Tank_ChinaGattlingCannon",
                        "pos": {"x": 1160.0, "y": 820.0},
                        "expectPlacementCode": "generic_failure",
                        "autoFindLocation": False,
                        "skipClearPath": True,
                    },
                    {
                        "type": "spawn_unit",
                        "template": "ChinaTankOverlord",
                        "owner": "local",
                        "count": 4,
                        "veterancy": 3,
                        "pos": {"anchorCheckId": "cluster.tank.c00.u01", "dx": -90, "dy": 0},
                    },
                    {
                        "type": "command",
                        "verb": "attack",
                        "template": "ChinaTankOverlord",
                        "targetCheckId": "cluster.tank.c00.u01",
                    },
                    {"type": "fast_forward", "untilCheckComplete": "cluster.tank.c00.u01", "maxFrames": 600},
                    {"type": "command", "verb": "despawn", "template": "ChinaTankOverlord"},
                    # Only 15 frames after wipe: RadiationFieldSmall / PoisonField OCL is still actively lingering!
                    # Placement MUST already be LBC_OK because zero living camp combatants remain.
                    {"type": "fast_forward", "frames": 15},
                    {
                        "type": "build",
                        "template": "Tank_ChinaGattlingCannon",
                        "pos": {"x": 1160.0, "y": 820.0},
                        "expectPlacementCode": "ok",
                        "autoFindLocation": False,
                        "skipClearPath": True,
                        "dryRun": True,
                    },
                ]
                receipt = _run_foundry_scenario(
                    scenario_id=f"phase_b_{label}",
                    player_general="tank",
                    starter_generals=[0, 3, 6],
                    map_name="GC_TankGeneral",
                    map_key="tank",
                    clusters_spec=clusters,
                    unlocked_groups=["Shared_BaseDefenses"],
                    actions=actions,
                )
                self.assertEqual(receipt["observedTopLevelWindows"], 0)
                self.assertTrue(
                    receipt["passed"],
                    f"{defender} failed: {receipt.get('summary', {}).get('failureReason')} tail={receipt.get('_eventsTail')}",
                )

    def test_a4_exact_boundaries_multiunit_and_toxin_safe_harbor(self) -> None:
        """Prove 445u/455u safe-harbor and 745u/755u ring boundaries, 2-unit partial wipe retention, and GC_ChemGeneral safe harbor."""
        # GC_TankGeneral Player_1_Start = (422.07, 432.92). Camp c00 at (1320, 760):
        #   (867, 433): dist(CC)=445u <= 450u, dist(camp)=559u < 750u -> OK (safe harbor)
        #   (877, 433): dist(CC)=455u > 450u, dist(camp)=551u < 750u -> BLOCKED
        #   (1320, 1505): dist(CC)=1397u > 450u, dist(camp)=745u < 750u -> BLOCKED
        #   (1320, 1515): dist(CC)=1405u > 450u, dist(camp)=755u >= 750u -> OK
        clusters = [
            {
                "clusterIndex": 0,
                "tier": "easy",
                "center": {"x": 1320.0, "y": 760.0, "radius": 150.0},
                "defendRadius": 375.0,
                "maxChaseRadius": 500.0,
                "units": [
                    {"unitIndex": 1, "defenderTemplate": "GLATankScorpion"},
                    {"unitIndex": 2, "defenderTemplate": "ChinaTankBattleMaster"},
                ],
            }
        ]
        actions = [
            {"type": "fast_forward", "frames": 30, "untilSpawnedChecksMin": 2, "maxFrames": 240},
            {
                "type": "build",
                "template": "Tank_ChinaPowerPlant",
                "pos": {"anchor": "local_cc", "dx": -140, "dy": -120},
                "instantComplete": True,
                "autoFindLocation": True,
            },
            {
                "type": "spawn_unit",
                "template": "GLAVehicleRadarVan",
                "owner": "local",
                "holdPosition": True,
                "pos": {"x": 700.0, "y": 430.0},
            },
            {
                "type": "spawn_unit",
                "template": "GLAVehicleRadarVan",
                "owner": "local",
                "holdPosition": True,
                "pos": {"x": 1150.0, "y": 1510.0},
            },
            {"type": "fast_forward", "frames": 10},
            {"type": "build", "template": "Tank_ChinaGattlingCannon", "pos": {"x": 867.0, "y": 433.0}, "expectPlacementCode": "ok", "autoFindLocation": False, "skipClearPath": True, "dryRun": True},
            {"type": "build", "template": "Tank_ChinaGattlingCannon", "pos": {"x": 877.0, "y": 433.0}, "expectPlacementCode": "generic_failure", "autoFindLocation": False, "skipClearPath": True},
            {"type": "build", "template": "Tank_ChinaGattlingCannon", "pos": {"x": 1320.0, "y": 1505.0}, "expectPlacementCode": "generic_failure", "autoFindLocation": False, "skipClearPath": True},
            {"type": "build", "template": "Tank_ChinaGattlingCannon", "pos": {"x": 1320.0, "y": 1515.0}, "expectPlacementCode": "ok", "autoFindLocation": False, "skipClearPath": True, "dryRun": True},
            # Kill ONLY u01 while u02 remains alive -> ring MUST stay blocked!
            {
                "type": "spawn_unit",
                "template": "ChinaTankOverlord",
                "owner": "local",
                "count": 4,
                "veterancy": 3,
                "pos": {"anchorCheckId": "cluster.tank.c00.u01", "dx": -90, "dy": 0},
            },
            {"type": "command", "verb": "attack", "template": "ChinaTankOverlord", "targetCheckId": "cluster.tank.c00.u01"},
            {"type": "fast_forward", "untilCheckComplete": "cluster.tank.c00.u01", "maxFrames": 600},
            {"type": "command", "verb": "despawn", "template": "ChinaTankOverlord"},
            {"type": "fast_forward", "frames": 10},
            {"type": "build", "template": "Tank_ChinaGattlingCannon", "pos": {"x": 1320.0, "y": 1505.0}, "expectPlacementCode": "generic_failure", "autoFindLocation": False, "skipClearPath": True},
            # Kill final unit u02 -> ring MUST clear!
            {
                "type": "spawn_unit",
                "template": "ChinaTankOverlord",
                "owner": "local",
                "count": 4,
                "veterancy": 3,
                "pos": {"anchorCheckId": "cluster.tank.c00.u02", "dx": -90, "dy": 0},
            },
            {"type": "command", "verb": "attack", "template": "ChinaTankOverlord", "targetCheckId": "cluster.tank.c00.u02"},
            {"type": "fast_forward", "untilCheckComplete": "cluster.tank.c00.u02", "maxFrames": 600},
            {"type": "command", "verb": "despawn", "template": "ChinaTankOverlord"},
            {"type": "fast_forward", "frames": 10},
            {"type": "build", "template": "Tank_ChinaGattlingCannon", "pos": {"x": 1320.0, "y": 1505.0}, "expectPlacementCode": "ok", "autoFindLocation": False, "skipClearPath": True, "dryRun": True},
        ]
        receipt = _run_foundry_scenario(
            scenario_id="phase_b_boundaries_multiunit",
            player_general="tank",
            starter_generals=[0, 3, 6],
            map_name="GC_TankGeneral",
            map_key="tank",
            clusters_spec=clusters,
            unlocked_groups=["Shared_BaseDefenses"],
            actions=actions,
        )
        self.assertEqual(receipt["observedTopLevelWindows"], 0)
        self.assertTrue(receipt["passed"], f"Failed: {receipt.get('summary', {}).get('failureReason')} tail={receipt.get('_eventsTail')}")

        # Also verify GC_ChemGeneral (toxin, nearest camp 959.3u from Player_1_Start=(298.2, 306.3)):
        toxin_clusters = [
            {
                "clusterIndex": 0,
                "tier": "easy",
                "center": {"x": 1000.0, "y": 450.0, "radius": 150.0},
                "defendRadius": 375.0,
                "maxChaseRadius": 500.0,
                "units": [{"unitIndex": 1, "defenderTemplate": "GLATankScorpion"}],
            }
        ]
        toxin_actions = [
            {"type": "fast_forward", "frames": 30, "untilSpawnedChecksMin": 1, "maxFrames": 240},
            {"type": "build", "template": "Tank_ChinaPowerPlant", "pos": {"anchor": "local_cc", "dx": -140, "dy": -120}, "instantComplete": True, "autoFindLocation": True},
            {"type": "spawn_unit", "template": "GLAVehicleRadarVan", "owner": "local", "holdPosition": True, "pos": {"x": 580.0, "y": 470.0}},
            {"type": "spawn_unit", "template": "GLAVehicleRadarVan", "owner": "local", "holdPosition": True, "pos": {"x": 820.0, "y": 520.0}},
            {"type": "fast_forward", "frames": 10},
            # Safe harbor <= 450u from starting CC AND < 750u from camp -> OK; outside 450u -> BLOCKED.
            {"type": "build", "template": "Tank_ChinaGattlingCannon", "pos": {"x": 580.0, "y": 350.0}, "expectPlacementCode": "ok", "autoFindLocation": False, "skipClearPath": True, "dryRun": True},
            {"type": "build", "template": "Tank_ChinaGattlingCannon", "pos": {"x": 820.0, "y": 400.0}, "expectPlacementCode": "generic_failure", "autoFindLocation": False, "skipClearPath": True},
        ]
        r_tx = _run_foundry_scenario(
            scenario_id="phase_b_toxin_safe_harbor",
            player_general="tank",
            starter_generals=[0, 3, 6],
            map_name="GC_ChemGeneral",
            map_key="toxin",
            clusters_spec=toxin_clusters,
            unlocked_groups=["Shared_BaseDefenses"],
            actions=toxin_actions,
        )
        self.assertEqual(r_tx["observedTopLevelWindows"], 0)
        self.assertTrue(r_tx["passed"], f"Toxin safe harbor failed: {r_tx.get('summary', {}).get('failureReason')} tail={r_tx.get('_eventsTail')}")

    def test_b2_camp_vs_firebase_hive_body_3_5x_damage_multiplier(self) -> None:
        """Prove HiveStructureBody base defenses (AmericaFireBase) also receive exact 3.5x outgoing camp damage vs 1.0x normal AI."""
        clusters = [
            {
                "clusterIndex": 0,
                "tier": "easy",
                "center": {"x": 1380.0, "y": 790.0, "radius": 150.0},
                "defendRadius": 375.0,
                "maxChaseRadius": 500.0,
                "units": [{"unitIndex": 1, "defenderTemplate": "ChinaTankBattleMaster"}],
            },
            {
                "clusterIndex": 1,
                "tier": "easy",
                "center": {"x": 1380.0, "y": 1350.0, "radius": 150.0},
                "defendRadius": 375.0,
                "maxChaseRadius": 500.0,
                "units": [{"unitIndex": 1, "defenderTemplate": "ChinaTankBattleMaster"}],
            },
        ]
        actions = [
            {"type": "fast_forward", "frames": 15, "untilSpawnedChecksMin": 2, "maxFrames": 240},
            {"type": "spawn_unit", "template": "AmericaFireBase", "owner": "local", "tag": "fb_vs_camp", "pos": {"anchorCheckId": "cluster.tank.c00.u01", "dx": 100, "dy": 0}},
            {"type": "spawn_unit", "template": "AmericaBarracks", "owner": "local", "tag": "brx_vs_camp", "pos": {"anchorCheckId": "cluster.tank.c01.u01", "dx": 100, "dy": 0}},
            {"type": "spawn_unit", "template": "ChinaTankBattleMaster", "owner": "enemy", "tag": "norm_fb", "holdPosition": True, "pos": {"x": 820.0, "y": 1360.0}},
            {"type": "spawn_unit", "template": "AmericaFireBase", "owner": "local", "tag": "fb_vs_norm", "pos": {"x": 920.0, "y": 1360.0}},
            {"type": "spawn_unit", "template": "ChinaTankBattleMaster", "owner": "enemy", "tag": "norm_brx", "holdPosition": True, "pos": {"x": 820.0, "y": 1680.0}},
            {"type": "spawn_unit", "template": "AmericaBarracks", "owner": "local", "tag": "brx_vs_norm", "pos": {"x": 920.0, "y": 1680.0}},
            {"type": "command", "verb": "fire_weapon", "owner": "enemy", "actorCheckId": "cluster.tank.c00.u01", "weaponSlot": "primary", "maxShots": 1, "targetTag": "fb_vs_camp"},
            {"type": "command", "verb": "fire_weapon", "owner": "enemy", "actorCheckId": "cluster.tank.c01.u01", "weaponSlot": "primary", "maxShots": 1, "targetTag": "brx_vs_camp"},
            {"type": "command", "verb": "fire_weapon", "owner": "enemy", "tag": "norm_fb", "weaponSlot": "primary", "maxShots": 1, "targetTag": "fb_vs_norm"},
            {"type": "command", "verb": "fire_weapon", "owner": "enemy", "tag": "norm_brx", "weaponSlot": "primary", "maxShots": 1, "targetTag": "brx_vs_norm"},
            {"type": "fast_forward", "frames": 45},
            {
                "type": "assert",
                "label": "camp_vs_firebase_hive_body_exact_3_5x",
                "damageRatioCheck": {
                    "campDefenseTag": "fb_vs_camp",
                    "campControlTag": "brx_vs_camp",
                    "normalDefenseTag": "fb_vs_norm",
                    "normalControlTag": "brx_vs_norm",
                    "expectedRatio": 3.5,
                    "tolerance": 0.02,
                },
            },
        ]
        receipt = _run_foundry_scenario(
            scenario_id="phase_b_camp_vs_firebase_3_5x",
            player_general="superweapon",
            starter_generals=[2, 5, 6],
            map_name="GC_TankGeneral",
            map_key="tank",
            clusters_spec=clusters,
            unlocked_groups=[],
            actions=actions,
        )
        self.assertEqual(receipt["observedTopLevelWindows"], 0)
        self.assertTrue(receipt["passed"], f"Failed: {receipt.get('summary', {}).get('failureReason')} tail={receipt.get('_eventsTail')}")

    def test_c3_leaflet_drop_evacuated_passengers_and_battlebus_immunity(self) -> None:
        """Prove LeafletDrop spares camp roots/drones/evacuated ListeningOutpost TankHunters (while disabling normal control), and BattleBus stays immune to EMP/ECM."""
        clusters = [
            {
                "clusterIndex": 0,
                "tier": "medium",
                "center": {"x": 1380.0, "y": 790.0, "radius": 150.0},
                "defendRadius": 375.0,
                "maxChaseRadius": 500.0,
                "units": [
                    {"unitIndex": 1, "defenderTemplate": "AmericaTankCrusader", "upgrades": ["Upgrade_AmericaBattleDrone"]},
                    {"unitIndex": 2, "defenderTemplate": "ChinaVehicleListeningOutpost"},
                ],
            }
        ]
        actions = [
            {"type": "fast_forward", "frames": 45, "untilSpawnedChecksMin": 2, "maxFrames": 300},
            # Destroy ListeningOutpost so its 2 camp TankHunter passengers evacuate BEFORE Leaflet Drop hits!
            {
                "type": "spawn_unit",
                "template": "ChinaTankOverlord",
                "owner": "local",
                "count": 4,
                "veterancy": 3,
                "pos": {"anchorCheckId": "cluster.tank.c00.u02", "dx": -90, "dy": 0},
            },
            {"type": "command", "verb": "attack", "template": "ChinaTankOverlord", "targetCheckId": "cluster.tank.c00.u02"},
            {"type": "fast_forward", "untilCheckComplete": "cluster.tank.c00.u02", "maxFrames": 600},
            {"type": "command", "verb": "despawn", "template": "ChinaTankOverlord"},
            {"type": "fast_forward", "frames": 15},
            # Spawn positive-control normal enemy Crusader right beside camp Crusader within LeafletDrop AffectRadius (110u).
            {
                "type": "spawn_unit",
                "template": "AmericaTankCrusader",
                "owner": "enemy",
                "tag": "ctrl_leaf_tank",
                "holdPosition": True,
                "pos": {"anchorCheckId": "cluster.tank.c00.u01", "dx": 30, "dy": 0},
            },
            {"type": "fast_forward", "frames": 5},
            {
                "type": "command",
                "verb": "special_power",
                "specialPower": "SuperweaponLeafletDrop",
                "force": True,
                "pos": {"anchorCheckId": "cluster.tank.c00.u01", "dx": 0, "dy": 0},
            },
            {"type": "fast_forward", "frames": 480},
            {
                "type": "assert",
                "label": "leaflet_drop_disables_ctrl_not_camp_or_evac_passengers",
                "tagDisabledEmp": "ctrl_leaf_tank",
                "checkAlive": ["cluster.tank.c00.u01"],
                "checkNotDisabled": ["cluster.tank.c00.u01"],
                "checkChildrenNotDisabled": ["cluster.tank.c00.u01", "cluster.tank.c00.u02"],
            },
        ]
        receipt = _run_foundry_scenario(
            scenario_id="phase_b_leaflet_drop_and_evac_passengers",
            player_general="air_force",
            starter_generals=[0, 3, 6],
            map_name="GC_TankGeneral",
            map_key="tank",
            clusters_spec=clusters,
            unlocked_groups=[],
            actions=actions,
            promotion_mode="shuffled_optional",
            grant_promotions=[("air_force:SCIENCE_LeafletDrop", 270101004)],
        )
        self.assertEqual(receipt["observedTopLevelWindows"], 0)
        self.assertTrue(receipt["passed"], f"LeafletDrop failed: {receipt.get('summary', {}).get('failureReason')} tail={receipt.get('_eventsTail')}")

        # BattleBus EMP + ECM immunity & wipe ring clearing:
        bus_clusters = [
            {
                "clusterIndex": 0,
                "tier": "easy",
                "center": {"x": 1320.0, "y": 760.0, "radius": 150.0},
                "defendRadius": 375.0,
                "maxChaseRadius": 500.0,
                "units": [{"unitIndex": 1, "defenderTemplate": "GLAVehicleBattleBus"}],
            }
        ]
        bus_actions = [
            {"type": "fast_forward", "frames": 45, "untilSpawnedChecksMin": 1, "maxFrames": 240},
            {"type": "build", "template": "Tank_ChinaPowerPlant", "pos": {"anchor": "local_cc", "dx": -140, "dy": -120}, "instantComplete": True, "autoFindLocation": True},
            {"type": "spawn_unit", "template": "GLAVehicleRadarVan", "owner": "local", "holdPosition": True, "pos": {"x": 1000.0, "y": 820.0}},
            {"type": "fast_forward", "frames": 10},
            {"type": "spawn_unit", "template": "ChinaTankECM", "owner": "local", "tag": "ecm_bus", "pos": {"anchorCheckId": "cluster.tank.c00.u01", "dx": -120, "dy": 0}},
            {"type": "command", "verb": "attack", "tag": "ecm_bus", "targetCheckId": "cluster.tank.c00.u01"},
            {"type": "command", "verb": "special_power", "specialPower": "SuperweaponEMPPulse", "force": True, "pos": {"anchorCheckId": "cluster.tank.c00.u01", "dx": 0, "dy": 0}},
            {"type": "fast_forward", "frames": 150},
            {"type": "assert", "label": "battlebus_survives_emp_and_ecm", "checkAlive": ["cluster.tank.c00.u01"], "checkNotDisabled": ["cluster.tank.c00.u01"]},
            {"type": "command", "verb": "despawn", "tag": "ecm_bus"},
            {"type": "spawn_unit", "template": "ChinaTankOverlord", "owner": "local", "count": 4, "veterancy": 3, "pos": {"anchorCheckId": "cluster.tank.c00.u01", "dx": -90, "dy": 0}},
            {"type": "command", "verb": "attack", "template": "ChinaTankOverlord", "targetCheckId": "cluster.tank.c00.u01"},
            {"type": "fast_forward", "untilCheckComplete": "cluster.tank.c00.u01", "maxFrames": 600},
            {"type": "command", "verb": "despawn", "template": "ChinaTankOverlord"},
            {"type": "fast_forward", "frames": 20},
            {"type": "build", "template": "Tank_ChinaGattlingCannon", "pos": {"x": 1160.0, "y": 820.0}, "expectPlacementCode": "ok", "autoFindLocation": False, "skipClearPath": True, "dryRun": True},
        ]
        r_bus = _run_foundry_scenario(
            scenario_id="phase_b_battlebus_emp_ecm_and_wipe",
            player_general="tank",
            starter_generals=[0, 3, 6],
            map_name="GC_TankGeneral",
            map_key="tank",
            clusters_spec=bus_clusters,
            unlocked_groups=["Shared_BaseDefenses"],
            actions=bus_actions,
            promotion_mode="shuffled_optional",
            grant_promotions=[("tank:SCIENCE_EMPPulse", 270101027)],
        )
        self.assertEqual(r_bus["observedTopLevelWindows"], 0)
        self.assertTrue(r_bus["passed"], f"BattleBus failed: {r_bus.get('summary', {}).get('failureReason')} tail={r_bus.get('_eventsTail')}")


if __name__ == "__main__":
    unittest.main()

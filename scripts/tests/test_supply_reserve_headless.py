"""Real headless regression proof for ArchipelagoState::reconcileSupplyReserve().

Proves that Progressive Supply Reserve (+40 boxes/copy, capped at +80 boxes)
actually adds stock to retail Challenge home SupplyDocks across all three
non-combatant civilian dock team styles found in MapsZH.big:
  - `air_force`   (GC_AirGeneral)           -> teamCivilianPlayer (unnamed)
  - `superweapon` (GC_SuperWeaponsGeneral)  -> teamCivilian ("Supply 1")
  - `boss`        (GC_ChinaBoss)            -> teamPlyrCivilian ("SUPPLY - initial",
                                               with delay-zero scripted cash write)

Also asserts idempotency (delta stays +80 at later % 30 == 0 ticks) and
strictly headless execution (observedTopLevelWindows == 0 on every run).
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


SUPPLY_POLICY = {
    "schemaVersion": 2,
    "id": "supply-economy-v2:5:30:40:80",
    "yieldStepPercent": 5,
    "yieldCapPercent": 30,
    "reserveBoxes": 40,
    "reserveCapBoxes": 80,
}

WORK_POLICY = {
    "schemaVersion": 1,
    "production": {"enabled": False, "step": 25, "cap": 100},
    "repairs": {"enabled": False, "step": 10, "cap": 50},
    "id": "work-rewards-v1:production:0:25:100:repairs:0:10:50",
}

UNIT_SUPPORT_POLICY = {
    "schemaVersion": 1,
    "infantry_discount": {"enabled": True, "step": 5, "cap": 10},
    "vehicle_discount": {"enabled": True, "step": 5, "cap": 10},
    "aircraft_discount": {"enabled": True, "step": 5, "cap": 10},
    "capture": {"enabled": True, "step": 5, "cap": 20},
    "id": "unit-support-v1:infantry_discount:1:5:10:vehicle_discount:1:5:10:aircraft_discount:1:5:10:capture:1:5:20",
}

ALL_NON_BOSS_MEDALS = [
    "air_force",
    "laser",
    "superweapon",
    "tank",
    "nuke",
    "stealth",
    "toxin",
]


def _import_world_helpers():
    fixture._install_archipelago_import_stubs()
    from worlds.generalszh.constants import build_slot_data_shell
    from worlds.generalszh.slot_data import canonical_slot_data_json

    return build_slot_data_shell, canonical_slot_data_json


def _run_reserve_probe(
    *,
    scenario_id: str,
    map_name: str,
    map_key: str,
    player_general: str,
    starter_general_id: int,
    reserve_copies: int,
    max_frames: int = 210,
) -> tuple[dict, dict[int, dict]]:
    build_slot_data_shell, canonical_slot_data_json = _import_world_helpers()
    profile_hash, profile_obj = fixture._load_compiled_foundry_combat_profile()
    seed_id = f"seed-{scenario_id}"
    nonce = f"nonce-{scenario_id}"
    money_policy = {
        "schemaVersion": 2,
        "step": 500,
        "cap": 6000,
        "initialCash": 5000,
        "rewardsEnabled": False,
        "id": "starting-money-v2:500:6000:5000:0",
    }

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
    slot["starterGenerals"] = [0, 3, 6]
    slot["promotionPolicy"] = {"schemaVersion": 1, "mode": "earned"}
    slot["upgradePolicy"] = {"schemaVersion": 3, "delivery": "free"}
    slot["startingMoneyPolicy"] = copy.deepcopy(money_policy)
    slot["workRewardPolicy"] = copy.deepcopy(WORK_POLICY)
    slot["unitSupportPolicy"] = copy.deepcopy(UNIT_SUPPORT_POLICY)
    slot["supplyEconomyPolicy"] = copy.deepcopy(SUPPLY_POLICY)
    slot["logicModel"] = "generalszh-foundry-supply-economy-v2"

    raw_slot_bytes = canonical_slot_data_json(slot).encode("utf-8")
    slot_hash = "sha256:" + hashlib.sha256(raw_slot_bytes).hexdigest()

    received = [
        {
            "sequence": idx + 1,
            "kind": "grant_supply",
            "groupId": "supply_reserve",
            "apItemId": 270100408,
        }
        for idx in range(reserve_copies)
    ]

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
        "unlockedGroupIds": [],
        "completedChecks": [],
        "unlockedGenerals": [0, 3, 6],
        "startingGenerals": [0, 3, 6],
        "seedStarterGenerals": [0, 3, 6],
        "completedLocations": [],
        "capturedBuildingState": [],
        "supplyPileState": [],
        "promotionMode": "earned",
        "upgradeMode": "free-v3",
        "startingMoneyPolicy": copy.deepcopy(money_policy),
        "workRewardPolicy": copy.deepcopy(WORK_POLICY),
        "unitSupportPolicy": copy.deepcopy(UNIT_SUPPORT_POLICY),
        "supplyEconomyPolicy": copy.deepcopy(SUPPLY_POLICY),
        "receivedVictoryMedals": list(ALL_NON_BOSS_MEDALS) if map_key == "boss" else [],
        "sessionOptions": {
            "startingCashBonus": 0,
            "productionMultiplier": 1.0,
            "disableZoomLimit": False,
            "starterGenerals": [0, 3, 6],
        },
        "receivedItems": received,
    }

    with tempfile.TemporaryDirectory(prefix=f"ap_{scenario_id}_") as td:
        root = Path(td)
        staged = root / "staged"
        staged.mkdir(parents=True, exist_ok=True)
        out_dir = root / "out"
        slot_file = staged / "Seed-Slot-Data.json"
        inbound_file = staged / "Bridge-Inbound.json"
        slot_file.write_bytes(raw_slot_bytes)
        inbound_file.write_text(json.dumps(inbound, indent=2) + "\n", encoding="utf-8")

        scenario_doc = {
            "scenarioId": scenario_id,
            "description": f"Supply reserve headless probe ({map_key}, copies={reserve_copies})",
            "map": map_name,
            "playerGeneral": player_general,
            "difficulty": "normal",
            "telemetryIntervalFrames": 30,
            "maxFrames": max_frames + 60,
            "maxWallClockSeconds": 60,
            "initialSeedSlotDataFile": str(slot_file),
            "initialBridgeInboundFile": str(inbound_file),
            "actions": [
                {"type": "fast_forward", "frames": max_frames},
            ],
        }
        sc_path = root / f"{scenario_id}.json"
        sc_path.write_text(json.dumps(scenario_doc, indent=2) + "\n", encoding="utf-8")
        receipt = fixture.run_scenario(
            scenario_path=sc_path,
            runtime_dir=fixture.DEFAULT_RUNTIME_DIR,
            out_dir=out_dir,
            timeout_sec=60.0,
        )
        telemetry_by_frame: dict[int, dict] = {}
        ev_path = out_dir / "events.jsonl"
        events_tail: list[str] = []
        if ev_path.exists():
            lines = ev_path.read_text(encoding="utf-8").splitlines()
            events_tail = lines[-10:]
            for line in lines:
                if not line.strip():
                    continue
                ev = json.loads(line)
                if ev.get("event") == "telemetry":
                    telemetry_by_frame[int(ev["frame"])] = ev
        receipt["_eventsTail"] = events_tail
        return receipt, telemetry_by_frame


class SupplyReserveHeadlessTests(unittest.TestCase):
    def _assert_reserve_applied(
        self,
        *,
        map_key: str,
        map_name: str,
        player_general: str,
        starter_general_id: int,
    ) -> None:
        base_receipt, base_tel = _run_reserve_probe(
            scenario_id=f"sr_{map_key}_base",
            map_name=map_name,
            map_key=map_key,
            player_general=player_general,
            starter_general_id=starter_general_id,
            reserve_copies=0,
        )
        plus2_receipt, plus2_tel = _run_reserve_probe(
            scenario_id=f"sr_{map_key}_plus2",
            map_name=map_name,
            map_key=map_key,
            player_general=player_general,
            starter_general_id=starter_general_id,
            reserve_copies=2,
        )

        for label, rec in (("base", base_receipt), ("plus2", plus2_receipt)):
            self.assertTrue(rec.get("passed"), f"{map_key}/{label} failed: {rec}")
            self.assertEqual(
                rec.get("observedTopLevelWindows"),
                0,
                f"{map_key}/{label} created visible windows: {rec}",
            )

        for frame in (90, 180):
            self.assertIn(frame, base_tel, f"{map_key} base missing frame {frame}")
            self.assertIn(frame, plus2_tel, f"{map_key} plus2 missing frame {frame}")
            base_boxes = int(base_tel[frame]["supplyBoxesRemaining"])
            plus2_boxes = int(plus2_tel[frame]["supplyBoxesRemaining"])
            self.assertEqual(
                plus2_boxes - base_boxes,
                80,
                f"{map_key} frame {frame}: expected +80 reserve boxes, got {plus2_boxes} - {base_boxes} = {plus2_boxes - base_boxes}",
            )
            base_val = int(base_tel[frame]["supplyValueRemaining"])
            plus2_val = int(plus2_tel[frame]["supplyValueRemaining"])
            self.assertEqual(
                plus2_val - base_val,
                6000,
                f"{map_key} frame {frame}: expected +$6,000 raw stock, got {plus2_val - base_val}",
            )

    def test_air_force_team_civilian_player_home_dock_receives_reserve(self) -> None:
        self._assert_reserve_applied(
            map_key="air_force",
            map_name="GC_AirGeneral",
            player_general="air_force",
            starter_general_id=0,
        )

    def test_superweapon_team_civilian_home_dock_receives_reserve(self) -> None:
        self._assert_reserve_applied(
            map_key="superweapon",
            map_name="GC_SuperWeaponsGeneral",
            player_general="air_force",
            starter_general_id=0,
        )

    def test_boss_team_plyr_civilian_scripted_home_dock_receives_reserve(self) -> None:
        self._assert_reserve_applied(
            map_key="boss",
            map_name="GC_ChinaBoss",
            player_general="tank",
            starter_general_id=3,
        )


if __name__ == "__main__":
    unittest.main()

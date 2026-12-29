#!/usr/bin/env python3
"""Pure-Python unit tests for scripts/ap_boss_requirements_sweep.py."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ap_boss_requirements_sweep as sweep  # noqa: E402


class TestBossRequirementsSweep(unittest.TestCase):
    def test_profile_catalog_and_sw_caps(self) -> None:
        for pid in sweep.DEFAULT_CORE_PROFILES:
            self.assertIn(pid, sweep.BOSS_PROFILES)
            prof = sweep.BOSS_PROFILES[pid]
            self.assertGreaterEqual(prof["initialCash"], 7500)
            for g in prof["unlockedGenerals"]:
                self.assertIn(g, range(9))
            for grp in prof["groups"]:
                self.assertIn(grp, sweep.ALL_17_GROUPS)
            # Enforce exact APExpandedRewards / APWorkRewards / APUnitSupport copy caps
            self.assertLessEqual(prof.get("extraBuilders", 0), 2)
            self.assertLessEqual(prof.get("secondaryIncomeCopies", 0), 3)
            self.assertLessEqual(prof.get("cooldownReductionCopies", 0), 4)
            self.assertLessEqual(prof.get("productionCopies", 0), 4)
            self.assertLessEqual(prof.get("vehicleDiscountCopies", 0), 2)

        self.assertEqual(
            sweep.superweapon_caps_for_generals([0, 3, 6]),
            {"particle": 1, "nuke": 1, "scud": 1},
        )
        self.assertEqual(
            sweep.superweapon_caps_for_generals(list(range(9))),
            {"particle": 3, "nuke": 2, "scud": 1},
        )

    def test_artifacts_pure_finale_and_all9(self) -> None:
        art = sweep.build_boss_artifacts(sweep.BOSS_PROFILES["all9_full_coalition_13000"])
        slot = json.loads(art["slotBytes"].decode("utf-8"))
        # FoundrySlotValidation requires canonical 3-starter triplet in standard mode,
        # or full enabledGenerals matching missionEntryPolicy for all-9.
        self.assertEqual(slot["starterGenerals"], list(range(9)))
        self.assertEqual(slot["missionEntryPolicy"]["enabledGenerals"], list(range(9)))
        self.assertEqual(slot["maps"]["boss"]["clusters"], [])
        self.assertEqual(slot["maps"]["boss"]["capturedBuildings"], [])
        # Retail $13,000 omits startingMoneyPolicy (APMoneyPolicy v2 caps initialCash at 10,000)
        self.assertNotIn("startingMoneyPolicy", slot)
        # Bridge-Inbound unlocks all 9 generals + 7 medals + 7 mission entries
        self.assertEqual(art["inbound"]["unlockedGenerals"], list(range(9)))
        self.assertEqual(art["inbound"]["startingGenerals"], [0, 3, 6])
        self.assertEqual(art["inbound"]["receivedMissionEntries"], ["air_force", "laser", "tank"])
        self.assertEqual(len(art["inbound"]["receivedVictoryMedals"]), 7)
        kinds = [r["kind"] for r in art["inbound"]["receivedItems"]]
        self.assertIn("grant_expanded", kinds)
        self.assertIn("grant_work", kinds)
        self.assertIn("grant_support", kinds)
        self.assertIn("unlock_general", kinds)

    def test_pick_boss_target_prioritizes_seals_then_cc(self) -> None:
        vis = [
            {"objectId": 1, "template": "Boss_CommandCenter", "x": 900.0, "y": 3740.0, "hpPct": 90.0, "shroud": "clear", "countsForVictory": True},
            {"objectId": 2, "template": "Boss_GattlingCannon", "x": 850.0, "y": 2900.0, "hpPct": 100.0, "shroud": "clear", "isDefense": True},
            {"objectId": 3, "template": "Boss_ParticleCannonUplink", "x": 750.0, "y": 3450.0, "hpPct": 100.0, "shroud": "fogged", "isSuperweapon": True},
            {"objectId": 4, "template": "Boss_ScudStorm", "x": 1150.0, "y": 3450.0, "hpPct": 55.0, "shroud": "clear", "isSuperweapon": True},
        ]
        t1 = sweep.pick_boss_target(vis, (349.0, 316.0), prefer_seals=True)
        self.assertIsNotNone(t1)
        self.assertEqual(t1["objectId"], 4)  # Clear + lowest-HP Seal first

        # Once all Seals are gone, Boss CommandCenter is prioritized over intact defense
        no_seals = [s for s in vis if s["objectId"] not in (3, 4)]
        t2 = sweep.pick_boss_target(no_seals, (349.0, 316.0), prefer_seals=True)
        self.assertIsNotNone(t2)
        self.assertEqual(t2["objectId"], 1)

    def test_bot_uses_producer_templates_and_fires_sw_at_seal(self) -> None:
        bot = sweep.CoalitionBossBot(sweep.BOSS_PROFILES["all9_full_coalition_13000"], horizon_frames=27000)
        cmd0 = bot.next_command(None)
        self.assertEqual(cmd0["command"], "step")

        status = {
            "logicFrame": 120,
            "cash": 13000,
            "commandCenterCount": 1,
            "commandCenterHpPct": 100.0,
            "productionBuildingCount": 2,
            "builderCount": 3,
            "harvesterCount": 0,
            "armyCount": 0,
            "mobileCombatCount": 0,
            "powerProduction": 10,
            "powerConsumption": 2,
            "hasSufficientPower": True,
            "sciencePurchasePoints": 1,
            "rankLevel": 1,
            "localStructures": {"AP_CoalitionCommandCenter": 1},
            "localCompletedStructures": {"AP_CoalitionCommandCenter": 1},
            "localUnfinishedStructures": [],
            "localArmyTemplates": {},
            "localDamagedStructures": [],
            "enemyWavePressureNearBase": {"unitCount": 0, "centroid": None},
            "readySpecialPowers": ["SupW_SuperweaponParticleUplinkCannon", "SpecialPowerSpyDrone"],
            "visibleEnemyStructures": [
                {"objectId": 99, "template": "Boss_NuclearMissileLauncher", "x": 1000.0, "y": 3500.0, "hpPct": 100.0, "shroud": "clear", "isSuperweapon": True},
            ],
            "baseAnchor": {"x": 349.0, "y": 316.0},
            "counters": {"victory": False, "defeat": False},
        }
        cmd = bot.next_command(status)
        actions = cmd.get("appendActions", [])
        self.assertTrue(any(a.get("verb") == "special_power" and a.get("specialPower") == "SupW_SuperweaponParticleUplinkCannon" and a["pos"]["x"] == 1000.0 for a in actions))
        self.assertTrue(any(a.get("type") == "upgrade" and a.get("science") == "SCIENCE_SpyDrone" for a in actions))
        # Any structure build must carry producerTemplate so the wrong Coalition builder isn't chosen
        for a in actions:
            if a.get("type") == "build" and a.get("pos"):
                self.assertIn(a.get("producerTemplate"), (bot.USA_BUILDER, bot.CHINA_BUILDER, bot.GLA_BUILDER))

    def test_canmake_prereq_backoff_and_repair_syntax(self) -> None:
        bot = sweep.CoalitionBossBot(sweep.BOSS_PROFILES["standard_sw_8500"], horizon_frames=27000)
        bot.ingest_events(
            [{"event": "action_executed", "detail": "soft-skipped structure build (canMake=1) for AmericaSupplyCenter"}],
            current_frame=1000,
        )
        self.assertEqual(bot.stats["blockedPrereqTemplates"], ["AmericaSupplyCenter"])
        self.assertEqual(bot.prereq_retry_after["AmericaSupplyCenter"], 6400)

        status = {
            "logicFrame": 1200,
            "cash": 5000,
            "commandCenterCount": 1,
            "commandCenterHpPct": 100.0,
            "productionBuildingCount": 2,
            "builderCount": 3,
            "harvesterCount": 0,
            "armyCount": 0,
            "mobileCombatCount": 0,
            "powerProduction": 10,
            "powerConsumption": 2,
            "hasSufficientPower": True,
            "sciencePurchasePoints": 0,
            "rankLevel": 1,
            "localStructures": {"AP_CoalitionCommandCenter": 1, "SupW_AmericaPowerPlant": 1},
            "localCompletedStructures": {"AP_CoalitionCommandCenter": 1, "SupW_AmericaPowerPlant": 1},
            "localUnfinishedStructures": [],
            "localArmyTemplates": {},
            "localDamagedStructures": [{"objectId": 55, "template": "SupW_AmericaPowerPlant", "hpPct": 50.0}],
            "enemyWavePressureNearBase": {"unitCount": 0, "centroid": None},
            "readySpecialPowers": [],
            "visibleEnemyStructures": [],
            "baseAnchor": {"x": 349.0, "y": 316.0},
            "counters": {"victory": False, "defeat": False},
        }
        actions = bot.next_command(status).get("appendActions", [])
        repairs = [a for a in actions if a.get("verb") == "repair"]
        self.assertEqual(len(repairs), 1)
        self.assertEqual(repairs[0]["kindOf"], "DOZER")
        self.assertEqual(repairs[0]["targetObjectId"], 55)

    def test_summarize_and_markdown_rollup(self) -> None:
        events = [
            {
                "event": "telemetry",
                "frame": 300,
                "commandCenterCount": 1,
                "commandCenterHpPct": 95.0,
                "productionBuildingCount": 2,
                "supplyIncomeTotal": 4500,
                "mobileCombatCount": 14,
                "localStructures": {"AP_CoalitionCommandCenter": 1, "SupW_AmericaParticleCannonUplink": 2},
                "bossEncounter": {"active": True, "activeSeals": 3, "tierName": "TIER III"},
                "visibleEnemyStructures": [{"objectId": 1, "template": "Boss_CommandCenter", "hpPct": 100.0}],
                "counters": {"victory": False, "defeat": False},
            },
            {
                "event": "action_executed",
                "frame": 360,
                "ok": True,
                "detail": "executed special_power SupW_SuperweaponParticleUplinkCannon",
            },
            {
                "event": "telemetry",
                "frame": 3600,
                "commandCenterCount": 1,
                "commandCenterHpPct": 88.0,
                "productionBuildingCount": 3,
                "supplyIncomeTotal": 12000,
                "mobileCombatCount": 22,
                "localStructures": {"AP_CoalitionCommandCenter": 1, "SupW_AmericaParticleCannonUplink": 2},
                "bossEncounter": {"active": True, "activeSeals": 1, "tierName": "TIER I"},
                "visibleEnemyStructures": [{"objectId": 1, "template": "Boss_CommandCenter", "hpPct": 62.5}],
                "counters": {"victory": True, "defeat": False},
            },
        ]
        receipt = {
            "outputDir": "C:/fake/out",
            "exitCode": 0,
            "timedOut": False,
            "wallClockSeconds": 42.3,
            "observedTopLevelWindows": 0,
            "summary": {"finalFrame": 3600},
        }
        row = sweep.summarize_boss_run(sweep.BOSS_PROFILES["all9_full_coalition_13000"], receipt, events, horizon_frames=27000)
        self.assertTrue(row["passed"])
        self.assertEqual(row["outcome"], "VICTORY")
        self.assertEqual(row["sealsBroken"], 2)
        self.assertEqual(row["minSealCountReached"], 1)
        self.assertEqual(row["firstSealBreakMinute"], 2.0)
        self.assertEqual(row["enemyCcHpPctEnd"], 0.0)
        self.assertEqual(row["swsFired"], 1)
        self.assertEqual(row["incomeEarned"], 12000)
        self.assertEqual(row["armyPeak"], 22)

        md = sweep.render_markdown_report([row], horizon_minutes=15.0, runtime_dir=Path("C:/rt"))
        self.assertIn("all9_full_coalition_13000", md)
        self.assertIn("VICTORY", md)
        self.assertIn("PASS (0 across all runs)", md)


if __name__ == "__main__":
    unittest.main()

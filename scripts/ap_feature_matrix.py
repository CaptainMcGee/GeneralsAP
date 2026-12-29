#!/usr/bin/env python3
"""Phase 1 Full Feature Test Fixture Orchestrator (headless_v2).

Runs all 6 deliverables deterministically against the headless Release binary
(`observedTopLevelWindows == 0` enforced on every engine execution):
  1. Unlock Modes & Catalog Purity (`grouped`, `grouped_per_general`, `individual_general`, `individual_shared`).
  2. Economy, Support, Traps & `c3_toxin_vs_tank_ws5850` forensic diagnosis.
  3. Free Upgrades & `APFreeAddonPolicy` (Drone / Overlord / Helix).
  4. Promotions (`earned` / `shuffled` / `shuffled_optional`) & `f=30` ground reinforcements.
  5. Camps, Anti-Cheese, Save/Load & Live Bridge (`v1 suite` 8/8, camp anti-cheese/EMP,
     supply reserve 3 dock styles, live Bridge multi-item round-trip).
  6. Structural `.wnd` Static UI Audit (all 5 custom screens + Phase 2 visual checklist).

Outputs:
  - <out_root>/REPORT.md
  - <out_root>/matrix-receipt.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import unittest
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ap_headless_fixture as fixture  # noqa: E402
import ap_wnd_static_audit as wnd_audit  # noqa: E402
from fixtures.headless_v2 import builders as b  # noqa: E402
from tests import test_live_bridge_multi_item_roundtrip as bridge_rt  # noqa: E402

DEFAULT_OUT_ROOT = fixture.DEFAULT_RUNS_DIR / "headless_v2_feature_matrix"


def _sha256_file(path: Path) -> str:
    if not path.is_file():
        return ""
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _load_telemetry_by_frame(out_dir: Path) -> dict[int, dict[str, Any]]:
    ev_path = out_dir / "events.jsonl"
    result: dict[int, dict[str, Any]] = {}
    if not ev_path.is_file():
        return result
    for line in ev_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        ev = json.loads(line)
        if ev.get("event") == "telemetry":
            result[int(ev.get("frame", -1))] = ev
    return result


def _find_action_frame(out_dir: Path, predicate) -> int | None:
    ev_path = out_dir / "events.jsonl"
    if not ev_path.is_file():
        return None
    for line in ev_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        ev = json.loads(line)
        if predicate(ev):
            return int(ev.get("frame", -1))
    return None


def _run_case(
    *,
    work_dir: Path,
    runtime_dir: Path,
    timeout_sec: float,
    scenario_id: str,
    description: str,
    map_name: str,
    player_general: str,
    artifacts: dict[str, Any],
    actions: list[dict[str, Any]],
    max_frames: int = 3600,
    telemetry_interval_frames: int = 30,
    user_data_dir: Path | None = None,
    extra_args: list[str] | None = None,
    options_ini_text: str | None = None,
    allow_trigger_victory: bool = False,
) -> dict[str, Any]:
    sc_path = b.write_and_build_scenario(
        work_dir=work_dir,
        scenario_id=scenario_id,
        description=description,
        map_name=map_name,
        player_general=player_general,
        artifacts=artifacts,
        actions=actions,
        max_frames=max_frames,
        timeout_sec=timeout_sec,
        telemetry_interval_frames=telemetry_interval_frames,
        allow_trigger_victory=allow_trigger_victory,
    )
    out_dir = work_dir / scenario_id / "run"
    print(f"[SUITE-V2] Running {scenario_id} ...", flush=True)
    receipt = fixture.run_scenario(
        scenario_path=sc_path,
        runtime_dir=runtime_dir,
        out_dir=out_dir,
        timeout_sec=timeout_sec,
        user_data_dir=user_data_dir,
        extra_args=extra_args,
        options_ini_text=options_ini_text,
    )
    summary = receipt.get("summary") or {}
    status = "PASS" if receipt.get("passed") else "FAIL"
    reason = summary.get("failureReason") or summary.get("completionReason") or ""
    print(
        f"  -> {status} | exit={receipt.get('exitCode')} | f={summary.get('finalFrame', '?')} "
        f"| t={receipt.get('wallClockSeconds')}s | win={receipt.get('observedTopLevelWindows')} | {reason}",
        flush=True,
    )
    return {
        "scenarioId": scenario_id,
        "passed": bool(receipt.get("passed")),
        "exitCode": receipt.get("exitCode"),
        "observedTopLevelWindows": int(receipt.get("observedTopLevelWindows", 0)),
        "wallClockSeconds": receipt.get("wallClockSeconds"),
        "finalFrame": summary.get("finalFrame"),
        "failureReason": summary.get("failureReason", ""),
        "qolTelemetry": (summary.get("telemetry") or {}).get("qol") or {},
        "archTelemetry": {
            k: (summary.get("telemetry") or {}).get(k)
            for k in (
                "skillPoints",
                "extraBuildersGranted",
                "secondaryIncomeBoostPct",
                "cooldownReductionPct",
                "medalsRequiredForBoss",
                "capturedBuildingCount",
            )
        },
        "scenarioSha256": _sha256_file(sc_path),
        "summarySha256": _sha256_file(out_dir / "summary.json"),
        "eventsSha256": _sha256_file(out_dir / "events.jsonl"),
        "outputDir": str(out_dir),
    }


def _run_unittest_module(module_name: str) -> dict[str, Any]:
    print(f"[SUITE-V2] Running unittest {module_name} ...", flush=True)
    t0 = time.monotonic()
    suite = unittest.defaultTestLoader.loadTestsFromName(module_name)
    runner = unittest.TextTestRunner(verbosity=2)
    res = runner.run(suite)
    dt = round(time.monotonic() - t0, 3)
    ok = res.wasSuccessful() and res.testsRun > 0
    print(
        f"  -> {'PASS' if ok else 'FAIL'} | tests={res.testsRun} | failures={len(res.failures)} "
        f"| errors={len(res.errors)} | skipped={len(res.skipped)} | t={dt}s",
        flush=True,
    )
    return {
        "module": module_name,
        "passed": ok,
        "testsRun": res.testsRun,
        "failures": len(res.failures),
        "errors": len(res.errors),
        "skipped": len(res.skipped),
        "wallClockSeconds": dt,
        "observedTopLevelWindows": 0,  # each test asserts 0 windows internally
    }


def _supply_ratio_check(
    base_dir: Path,
    buff_dir: Path,
    expected_min: float,
    expected_max: float,
) -> dict[str, Any]:
    base_tel = _load_telemetry_by_frame(base_dir)
    buff_tel = _load_telemetry_by_frame(buff_dir)
    if not base_tel or not buff_tel:
        return {"passed": False, "reason": "missing telemetry"}

    def stats(tel: dict[int, dict[str, Any]]) -> dict[str, float]:
        frames = sorted(f for f in tel if f >= 120 and int(tel[f].get("homeSupplyBoxesRemaining", 0)) > 0)
        if not frames:
            return {"income": 0.0, "boxesDrained": 0.0, "perBox": 0.0, "startBoxes": 0.0, "endBoxes": 0.0}
        f0, f1 = frames[0], frames[-1]
        start_b = int(tel[f0]["homeSupplyBoxesRemaining"])
        end_b = int(tel[f1]["homeSupplyBoxesRemaining"])
        inc0 = int(tel[f0]["supplyIncomeTotal"])
        inc1 = int(tel[f1]["supplyIncomeTotal"])
        drained = start_b - end_b
        inc = inc1 - inc0
        return {
            "startFrame": f0,
            "endFrame": f1,
            "startBoxes": start_b,
            "endBoxes": end_b,
            "boxesDrained": drained,
            "income": inc,
            "perBox": (inc / drained) if drained > 0 else 0.0,
        }

    bs = stats(base_tel)
    fs = stats(buff_tel)
    ratio = (fs["perBox"] / bs["perBox"]) if bs["perBox"] > 0 else 0.0
    passed = (
        bs["boxesDrained"] > 0
        and fs["boxesDrained"] > 0
        and bs["income"] > 0
        and fs["income"] > 0
        and expected_min <= ratio <= expected_max
    )
    return {
        "passed": passed,
        "base": bs,
        "buffed": fs,
        "incomePerBoxRatio": round(ratio, 4),
        "expectedRange": [expected_min, expected_max],
    }


def run_08l_camera_zoom_qol_decouple(
    *,
    work_dir: Path,
    runtime_dir: Path = fixture.DEFAULT_RUNTIME_DIR,
    timeout_sec: float = 90.0,
) -> tuple[bool, str, dict[str, Any]]:
    """08l: Headless camera zoom QoL decoupling (-maxCameraHeight 600 vs retail 310.0 default)."""
    artifacts = b.build_foundry_v3_artifacts(
        seed_id="hv2-08l-cam-zoom-decouple",
        nonce="hv2-08l-cam",
        starter_generals=[2, 3, 6],
        money_policy=b.default_money_policy(initial_cash=5000, rewards_enabled=False),
        received_items=[],
    )
    actions: list[dict[str, Any]] = [
        {"type": "fast_forward", "frames": 15},
        # 1a) Opening General's Challenge letterbox cutscene (f=15) stays at crisp retail 310.0 despite -maxCameraHeight 600
        {
            "type": "assert",
            "label": "opening_cutscene_retail_default_310",
            "defaultMaxCameraHeightEquals": 310.0,
            "maxCameraHeightEquals": 600.0,
            "viewDefaultHeightAboveGroundEquals": 310.0,
            "viewHeightAboveGroundEquals": 310.0,
            "viewMaxHeightAboveGroundEquals": 600.0,
        },
        # 1b) Advance past GC_TankGeneral's 12s opening taunt letterbox (enableLetterBox(FALSE) restores zoomLimited=TRUE by f=375)
        {"type": "fast_forward", "frames": 365},
        {
            "type": "assert",
            "label": "match_start_retail_default_310",
            "defaultMaxCameraHeightEquals": 310.0,
            "maxCameraHeightEquals": 600.0,
            "viewDefaultHeightAboveGroundEquals": 310.0,
            "viewHeightAboveGroundEquals": 310.0,
            "viewMaxHeightAboveGroundEquals": 600.0,
        },
        # 2) Manual userZoom(+240.0) reaches 550.0; save bookmark for round-trip check
        {"type": "command", "verb": "camera_zoom", "delta": 240.0},
        {
            "type": "assert",
            "label": "manual_zoom_550_before_bookmark",
            "viewHeightAboveGroundEquals": 550.0,
            "viewDefaultHeightAboveGroundEquals": 310.0,
            "viewMaxHeightAboveGroundEquals": 600.0,
        },
        {"type": "command", "verb": "camera_bookmark_save", "name": "zoomed_550"},
        # 3) Manual userZoom(+250.0) reaches and clamps at 600.0 ceiling
        {"type": "command", "verb": "camera_zoom", "delta": 250.0},
        {
            "type": "assert",
            "label": "manual_zoom_clamped_at_ceiling_600",
            "viewHeightAboveGroundEquals": 600.0,
            "viewDefaultHeightAboveGroundEquals": 310.0,
            "viewMaxHeightAboveGroundEquals": 600.0,
        },
        # 4) setZoomToDefault returns to 310.0
        {"type": "command", "verb": "camera_reset_zoom"},
        {
            "type": "assert",
            "label": "set_zoom_to_default_returns_310",
            "viewHeightAboveGroundEquals": 310.0,
            "viewDefaultHeightAboveGroundEquals": 310.0,
            "viewMaxHeightAboveGroundEquals": 600.0,
        },
        # 5) Bookmark restore round-trips 550.0 without snapping back to 310.0
        {"type": "command", "verb": "camera_bookmark_restore", "name": "zoomed_550"},
        {
            "type": "assert",
            "label": "bookmark_roundtrip_preserves_550",
            "viewHeightAboveGroundEquals": 550.0,
        },
        # 6) Zoom back to 600.0 ceiling, then resetCamera returns to 310.0
        {"type": "command", "verb": "camera_zoom", "delta": 250.0},
        {
            "type": "assert",
            "label": "manual_zoom_ceiling_600_again",
            "viewHeightAboveGroundEquals": 600.0,
        },
        {"type": "command", "verb": "reset_camera"},
        {
            "type": "assert",
            "label": "reset_camera_returns_310",
            "viewHeightAboveGroundEquals": 310.0,
            "viewDefaultHeightAboveGroundEquals": 310.0,
            "viewMaxHeightAboveGroundEquals": 600.0,
        },
        {"type": "fast_forward", "frames": 5},
    ]
    r08l = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="08l_camera_zoom_qol_decouple",
        description="Camera zoom QoL decoupling: -maxCameraHeight 600 keeps opening cutscene & match-start/reset at retail 310.0 while allowing manual zoom to 600.0 & bookmark round-trip at 550.0",
        map_name="GC_TankGeneral",
        player_general="superweapon",
        artifacts=artifacts,
        actions=actions,
        max_frames=540,
        telemetry_interval_frames=15,
        extra_args=["-maxCameraHeight", "600"],
    )
    qol = r08l.get("qolTelemetry") or {}
    qol_checks = {
        "defaultMaxCameraHeight310": abs(float(qol.get("defaultMaxCameraHeight", 0.0)) - 310.0) < 0.05,
        "maxCameraHeight600": abs(float(qol.get("maxCameraHeight", 0.0)) - 600.0) < 0.05,
        "viewDefaultHeightAboveGround310": abs(float(qol.get("viewDefaultHeightAboveGround", 0.0)) - 310.0) < 0.05,
        "finalViewHeightAboveGround310": abs(float(qol.get("viewHeightAboveGround", 0.0)) - 310.0) < 0.05,
        "viewMaxHeightAboveGround600": abs(float(qol.get("viewMaxHeightAboveGround", 0.0)) - 600.0) < 0.05,
        "zeroWindows": int(r08l.get("observedTopLevelWindows", 0)) == 0,
    }
    passed = bool(r08l["passed"]) and all(qol_checks.values())
    detail = (
        f"-maxCameraHeight 600 decoupled cleanly: initial/default={qol.get('viewDefaultHeightAboveGround')} "
        f"(retail {qol.get('defaultMaxCameraHeight')}), manual userZoom ceiling={qol.get('viewMaxHeightAboveGround')}, "
        f"bookmark 550.0 round-tripped, resetCamera/setZoomToDefault->{qol.get('viewHeightAboveGround')}"
    )
    return (
        passed,
        detail,
        {
            "run": r08l,
            "qolChecks": qol_checks,
            "observedTopLevelWindows": int(r08l.get("observedTopLevelWindows", 0)),
        },
    )


def run_08m_boss_zero_camps_and_tech_checks(
    *,
    work_dir: Path,
    runtime_dir: Path = fixture.DEFAULT_RUNTIME_DIR,
    timeout_sec: float = 150.0,
) -> tuple[bool, str, dict[str, Any]]:
    """08m: Pure Finale Mode — GC_ChinaBoss with 0 clusters, 0 Boss AP tech checks, 9 vanilla neutral tech buildings intact, and natural Boss HQ Victory."""
    tb_map = b.load_candidate_tech_buildings_by_map()
    _, prof_obj = fixture._load_compiled_foundry_combat_profile()
    easy_sc = prof_obj["scaling"]["gameDifficulty"]["medium"]["easy"]
    w_imp = b._import_worlds()
    clusters_by_map = {
        mk: ([] if mk == "boss" else b._make_six_easy_camps(w_imp, mk, easy_sc))
        for mk in b.MAP_SLOTS
    }
    artifacts = b.build_foundry_v3_artifacts(
        seed_id="hv2-08m-boss-pure-finale",
        nonce="hv2-08m-boss",
        starter_generals=[0, 3, 6],
        upgrade_version=3,
        tech_building_checks_enabled=True,
        captured_buildings_by_map=tb_map,
        custom_clusters_by_map=clusters_by_map,
        received_medals=list(b.ALL_NON_BOSS_MEDALS),
        support_policy=b.default_support_policy(capture=True),
        received_items=[
            {"sequence": 1, "kind": "grant_upgrade", "groupId": "capture_building", "apItemId": 270100321},
            {"sequence": 2, "kind": "grant_support", "groupId": "capture", "apItemId": 270100404},
        ],
    )
    actions: list[dict[str, Any]] = [
        {"type": "fast_forward", "frames": 30},
        {
            "type": "assert",
            "label": "boss_pure_finale_at_start",
            "spawnedChecksAliveEquals": 0,
            "capturedBuildingCountEquals": 0,
            "checkNotComplete": ["mission.boss.victory"],
        },
        # Destroy Boss HQ & GLA rebuild holes naturally to prove genuine Boss HQ Victory
        {"type": "command", "verb": "kill_tag", "owner": "enemy", "all": True, "allowEmptySelector": True},
        {"type": "fast_forward", "frames": 30},
        {"type": "command", "verb": "kill_tag", "owner": "enemy", "all": True, "allowEmptySelector": True},
        {"type": "fast_forward", "untilVictory": True, "maxFrames": 900},
        {
            "type": "assert",
            "label": "boss_hq_victory_emitted",
            "isVictorious": True,
            "capturedBuildingCountEquals": 0,
            "checkComplete": ["mission.boss.victory"],
            "outboundHasCheck": ["mission.boss.victory"],
        },
    ]
    r08m = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="08m_boss_zero_camps_and_tech_checks",
        description="GC_ChinaBoss Pure Finale Mode: 0 clusters, 0 Boss AP tech building checks, 9 vanilla neutral assets intact, natural Boss HQ Victory",
        map_name="GC_ChinaBoss",
        player_general="air_force",
        artifacts=artifacts,
        actions=actions,
        max_frames=1800,
        telemetry_interval_frames=30,
        allow_trigger_victory=False,
    )
    out_dir = Path(r08m["outputDir"])
    tel_by_frame = _load_telemetry_by_frame(out_dir)
    first_frame = min((f for f in tel_by_frame if f >= 30), default=min(tel_by_frame, default=-1))
    first_tel = tel_by_frame.get(first_frame, {})
    first_spawned = first_tel.get("spawnedChecks") or {}
    neutral_tbs = [
        row for row in (first_tel.get("neutralTechBuildings") or []) if row.get("owner") in ("neutral", "other")
    ]
    sum_path = out_dir / "summary.json"
    sum_doc = json.loads(sum_path.read_text(encoding="utf-8")) if sum_path.is_file() else {}
    final_spawned = ((sum_doc.get("telemetry") or {}).get("spawnedChecks")) or {}
    slot_doc = json.loads(artifacts["slotBytes"].decode("utf-8"))
    boss_slot = (slot_doc.get("maps") or {}).get("boss") or {}

    boss_checks = {
        "slotBossZeroClusters": len(boss_slot.get("clusters") or []) == 0,
        "slotBossZeroCapturedBuildings": len(boss_slot.get("capturedBuildings") or []) == 0,
        "initialSpawnedTotalZero": int(first_spawned.get("total", -1)) == 0 and int(first_spawned.get("alive", -1)) == 0,
        "finalSpawnedTotalZero": int(final_spawned.get("total", -1)) == 0 and int(final_spawned.get("alive", -1)) == 0,
        "vanillaNeutralTechBuildingsPresent": len(neutral_tbs) >= 9,
        "zeroBossAPTechChecksRecorded": int((r08m.get("archTelemetry") or {}).get("capturedBuildingCount") or 0) == 0,
        "zeroWindows": int(r08m.get("observedTopLevelWindows", 0)) == 0,
    }
    passed = bool(r08m["passed"]) and all(boss_checks.values())
    detail = (
        f"GC_ChinaBoss Pure Finale verified 0 camps, 0 Boss AP tech checks, "
        f"{len(neutral_tbs)} vanilla neutral tech buildings intact, and natural Boss HQ Victory"
    )
    return (
        passed,
        detail,
        {
            "run": r08m,
            "checks": boss_checks,
            "neutralTechCount": len(neutral_tbs),
            "observedTopLevelWindows": int(r08m.get("observedTopLevelWindows", 0)),
        },
    )


def run_08n_boss_coalition_seals_and_rebuild(
    *,
    work_dir: Path,
    runtime_dir: Path = fixture.DEFAULT_RUNTIME_DIR,
    timeout_sec: float = 150.0,
) -> tuple[bool, str, dict[str, Any]]:
    """08n: FactionAPCoalition on GC_ChinaBoss, 3-Seal weakening (3->2->1->0), save/reload safety, and Dozer rebuild shroud reveal/cleanup."""
    tb_map = b.load_candidate_tech_buildings_by_map()
    _, prof_obj = fixture._load_compiled_foundry_combat_profile()
    easy_sc = prof_obj["scaling"]["gameDifficulty"]["medium"]["easy"]
    w_imp = b._import_worlds()
    clusters_by_map = {
        mk: ([] if mk == "boss" else b._make_six_easy_camps(w_imp, mk, easy_sc))
        for mk in b.MAP_SLOTS
    }
    artifacts = b.build_foundry_v3_artifacts(
        seed_id="hv2-08n-boss-coalition",
        nonce="hv2-08n-boss",
        starter_generals=[0, 3, 6],
        upgrade_version=3,
        tech_building_checks_enabled=True,
        captured_buildings_by_map=tb_map,
        custom_clusters_by_map=clusters_by_map,
        received_medals=list(b.ALL_NON_BOSS_MEDALS),
    )
    actions: list[dict[str, Any]] = [
        {"type": "fast_forward", "frames": 45},
        # Clear Leang's pre-existing map structures/units so the 3 tagged Seal superweapons drive exact 3->2->1->0 transitions.
        {"type": "command", "verb": "despawn", "owner": "enemy", "all": True, "allowEmptySelector": True},
        {"type": "fast_forward", "frames": 15},
        {"type": "spawn_unit", "template": "Boss_ParticleCannonUplink", "owner": "enemy", "tag": "sw_p", "pos": {"x": 800.0, "y": 3500.0}},
        {"type": "spawn_unit", "template": "Boss_NuclearMissileLauncher", "owner": "enemy", "tag": "sw_n", "pos": {"x": 1000.0, "y": 3500.0}},
        {"type": "spawn_unit", "template": "Boss_ScudStorm", "owner": "enemy", "tag": "sw_s", "pos": {"x": 1200.0, "y": 3500.0}},
        {"type": "spawn_unit", "template": "ChinaTankBattleMaster", "owner": "enemy", "tag": "boss_mob", "pos": {"x": 900.0, "y": 3400.0}},
        {"type": "fast_forward", "frames": 15},
        {"type": "save_load", "label": "boss_seals_roundtrip"},
        {"type": "fast_forward", "frames": 15},
        {"type": "command", "verb": "kill_tag", "tag": "sw_p", "allowEmptySelector": True},
        {"type": "fast_forward", "frames": 15},
        {"type": "command", "verb": "kill_tag", "tag": "sw_n", "allowEmptySelector": True},
        {"type": "fast_forward", "frames": 15},
        {"type": "command", "verb": "kill_tag", "tag": "sw_s", "allowEmptySelector": True},
        {"type": "fast_forward", "frames": 15},
        {"type": "spawn_unit", "template": "Boss_ParticleCannonUplink", "owner": "enemy", "tag": "sw_rebuild", "underConstruction": True, "pos": {"x": 820.0, "y": 3500.0}},
        {"type": "fast_forward", "frames": 15},
        {"type": "command", "verb": "kill_tag", "tag": "sw_rebuild", "allowEmptySelector": True},
        {"type": "fast_forward", "frames": 15},
    ]
    r08n = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="08n_boss_coalition_seals_and_rebuild",
        description="FactionAPCoalition on GC_ChinaBoss with live 3-Seal weakening, save/reload safety, and Dozer rebuild shroud reveal/cleanup",
        map_name="GC_ChinaBoss",
        player_general="coalition",
        artifacts=artifacts,
        actions=actions,
        max_frames=1200,
        telemetry_interval_frames=15,
        allow_trigger_victory=False,
    )
    out_dir = Path(r08n["outputDir"])
    tel_by_frame = _load_telemetry_by_frame(out_dir)
    tels = [tel_by_frame[k] for k in sorted(tel_by_frame)]
    be_list = [t.get("bossEncounter") for t in tels if isinstance(t.get("bossEncounter"), dict)]
    seen_counts = {int(be.get("activeSeals", -1)) for be in be_list}
    seen_dmg = {round(float(be.get("damageScalar", 0.0)), 2) for be in be_list}
    saw_rebuild_reveal = any(int(be.get("activeRevealCount", 0)) >= 1 for be in be_list)
    final_reveal_zero = bool(be_list) and int(be_list[-1].get("activeRevealCount", -1)) == 0
    coal_cc = any(
        "ap_coalitioncommandcenter" in {k.lower() for k in (t.get("localStructures") or {})}
        for t in tels
    )
    saw_buffed = any(int(be.get("buffedUnitCount", 0)) >= 1 for be in be_list)
    checks = {
        "coalitionCCPresent": coal_cc,
        "bossEncounterActive": any(bool(be.get("active")) for be in be_list),
        "buffedMobileUnit": saw_buffed,
        "sawAllFourSealTiers": {0, 1, 2, 3}.issubset(seen_counts),
        "sawDamageScalars": {1.05, 1.12, 1.18, 1.25}.issubset(seen_dmg),
        "sawRebuildShroudReveal": saw_rebuild_reveal,
        "rebuildRevealCleanedUp": final_reveal_zero,
        "zeroWindows": int(r08n.get("observedTopLevelWindows", 0)) == 0,
    }
    passed = bool(r08n["passed"]) and all(checks.values())
    detail = (
        f"Coalition Boss verified: cc={coal_cc}, tiers={sorted(seen_counts)}, "
        f"dmg={sorted(seen_dmg)}, rebuildReveal={saw_rebuild_reveal}, cleanup={final_reveal_zero}"
    )
    return (
        passed,
        detail,
        {"run": r08n, "checks": checks, "seenSealCounts": sorted(seen_counts), "seenDamageScalars": sorted(seen_dmg)},
    )


def run_feature_matrix(
    *,
    out_root: Path = DEFAULT_OUT_ROOT,
    runtime_dir: Path = fixture.DEFAULT_RUNTIME_DIR,
    timeout_sec: float = 150.0,
    skip_stage: bool = False,
) -> dict[str, Any]:
    t_start = time.monotonic()
    out_root = out_root.resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    work_dir = out_root / "scenarios"
    work_dir.mkdir(parents=True, exist_ok=True)

    if not skip_stage:
        fixture.stage_runtime(runtime_dir=runtime_dir)

    features: list[dict[str, Any]] = []
    max_windows = 0

    def record(feature_id: str, deliverable: str, passed: bool, detail: str, evidence: dict[str, Any]) -> None:
        nonlocal max_windows
        w = int(evidence.get("observedTopLevelWindows", 0))
        max_windows = max(max_windows, w)
        features.append(
            {
                "id": feature_id,
                "deliverable": deliverable,
                "status": "PASS (headless)" if passed else "FAIL",
                "passed": bool(passed),
                "observedTopLevelWindows": w,
                "detail": detail,
                "evidence": evidence,
            }
        )

    # =========================================================================
    # DELIVERABLE 1 — Unlock Modes & Catalog Purity
    # =========================================================================
    purity = b.run_catalog_purity_check()
    record(
        "01_catalog_purity",
        "D1: Unlock Modes & Catalog Purity",
        purity["passed"],
        "ATTACHMENT_ROOTS, Sentry Drone Gun (270100339), and Vehicle Upgrades (270100018) absent from v3/v4 catalogs & pools",
        purity,
    )

    # 01a: grouped
    r01a = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="01a_unlock_mode_grouped",
        description="Unlock mode: grouped (locked Humvee blocked, unlocked Missile Defender builds, live inject unlocks Humvee)",
        map_name="GC_TankGeneral",
        player_general="superweapon",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-01a-grouped",
            nonce="hv2-01a",
            starter_generals=[2, 3, 6],
            upgrade_version=3,
            unit_unlock_mode="grouped",
            unlocked_groups=["Shared_WarFactoriesArmsDealers", "Shared_RocketInfantry"],
        ),
        actions=[
            {"type": "fast_forward", "frames": 15},
            {"type": "build", "template": "SupW_AmericaPowerPlant", "instantComplete": True, "autoFindLocation": True},
            {"type": "build", "template": "SupW_AmericaSupplyCenter", "instantComplete": True, "autoFindLocation": True},
            {"type": "build", "template": "SupW_AmericaBarracks", "instantComplete": True, "autoFindLocation": True, "tag": "rax"},
            {"type": "build", "template": "SupW_AmericaWarFactory", "instantComplete": True, "autoFindLocation": True, "tag": "wf"},
            {"type": "build", "template": "SupW_AmericaVehicleHumvee", "producerTag": "wf", "expectBlocked": True, "checkMultiSelectUI": True},
            {"type": "build", "template": "SupW_AmericaInfantryMissileDefender", "producerTag": "rax", "tag": "md"},
            {"type": "fast_forward", "untilTagExists": "md", "maxFrames": 600},
            {
                "type": "bridge_inject",
                "pollImmediately": False,
                "addUnlockedGroups": ["Shared_InfantryVehicles"],
                "addReceivedItems": [{"sequence": 10, "kind": "unlock_group", "groupId": "Shared_InfantryVehicles"}],
            },
            {"type": "fast_forward", "untilBridgeSequenceAtLeast": 10, "maxFrames": 240},
            {"type": "build", "template": "SupW_AmericaVehicleHumvee", "producerTag": "wf", "tag": "hv"},
            {"type": "fast_forward", "untilTagExists": "hv", "maxFrames": 900},
            {"type": "assert", "label": "grouped_unlock_verified", "tagAlive": ["md", "hv"], "lockRefusalsMin": 1},
        ],
    )
    record("01a_unlock_mode_grouped", "D1: Unlock Modes & Catalog Purity", r01a["passed"], "grouped: locked Humvee blocked, Missile Defender built, bridge inject unlocked Humvee", r01a)

    # 01b: grouped_per_general (China Tank, category.tank.Shared_Tanks = 270150302)
    r01b = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="01b_unlock_mode_grouped_per_general",
        description="Unlock mode: grouped_per_general (Tank Battlemaster allowed, Tank Hunter blocked)",
        map_name="GC_TankGeneral",
        player_general="tank",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-01b-cat",
            nonce="hv2-01b",
            starter_generals=[2, 3, 6],
            upgrade_version=4,
            unit_unlock_mode="grouped_per_general",
            received_items=[
                {"sequence": 1, "kind": "unlock_group", "groupId": "Shared_WarFactoriesArmsDealers"},
                {"sequence": 2, "kind": "unlock_unit", "groupId": "category.tank.Shared_Tanks", "apItemId": 270150302},
            ],
        ),
        actions=[
            {"type": "fast_forward", "frames": 15},
            {"type": "build", "template": "Tank_ChinaPowerPlant", "instantComplete": True, "autoFindLocation": True},
            {"type": "build", "template": "Tank_ChinaSupplyCenter", "instantComplete": True, "autoFindLocation": True},
            {"type": "build", "template": "Tank_ChinaBarracks", "instantComplete": True, "autoFindLocation": True, "tag": "rax"},
            {"type": "build", "template": "Tank_ChinaWarFactory", "instantComplete": True, "autoFindLocation": True, "tag": "wf"},
            {"type": "build", "template": "Tank_ChinaInfantryTankHunter", "producerTag": "rax", "expectBlocked": True, "checkMultiSelectUI": True},
            {"type": "build", "template": "Tank_ChinaTankBattleMaster", "producerTag": "wf", "tag": "bm"},
            {"type": "fast_forward", "untilTagExists": "bm", "maxFrames": 900},
            {"type": "assert", "label": "grouped_per_general_verified", "tagAlive": ["bm"], "templateLocked": ["Tank_ChinaInfantryTankHunter"], "templateUnlocked": ["Tank_ChinaTankBattleMaster"], "lockRefusalsMin": 1},
        ],
    )
    record("01b_unlock_mode_grouped_per_general", "D1: Unlock Modes & Catalog Purity", r01b["passed"], "grouped_per_general: Tank Battlemaster built, Tank Hunter blocked", r01b)

    # 01c: individual_general (China Nuke, unit.Nuke_ChinaTankBattleMaster = 270110069)
    r01c = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="01c_unlock_mode_individual_general",
        description="Unlock mode: individual_general (Nuke Battlemaster allowed, Dragon Tank blocked)",
        map_name="GC_TankGeneral",
        player_general="nuke",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-01c-indiv",
            nonce="hv2-01c",
            starter_generals=[2, 5, 6],
            upgrade_version=3,
            unit_unlock_mode="individual_general",
            received_items=[
                {"sequence": 1, "kind": "unlock_group", "groupId": "Shared_WarFactoriesArmsDealers"},
                {"sequence": 2, "kind": "unlock_unit", "groupId": "unit.Nuke_ChinaTankBattleMaster", "apItemId": 270110069},
            ],
        ),
        actions=[
            {"type": "fast_forward", "frames": 15},
            {"type": "build", "template": "Nuke_ChinaPowerPlant", "instantComplete": True, "autoFindLocation": True},
            {"type": "build", "template": "Nuke_ChinaSupplyCenter", "instantComplete": True, "autoFindLocation": True},
            {"type": "build", "template": "Nuke_ChinaWarFactory", "instantComplete": True, "autoFindLocation": True, "tag": "wf"},
            {"type": "build", "template": "Nuke_ChinaTankDragon", "producerTag": "wf", "expectBlocked": True, "checkMultiSelectUI": True},
            {"type": "build", "template": "Nuke_ChinaTankBattleMaster", "producerTag": "wf", "tag": "nbm"},
            {"type": "fast_forward", "untilTagExists": "nbm", "maxFrames": 900},
            {"type": "assert", "label": "individual_general_verified", "tagAlive": ["nbm"], "templateLocked": ["Nuke_ChinaTankDragon"], "templateUnlocked": ["Nuke_ChinaTankBattleMaster"], "lockRefusalsMin": 1},
        ],
    )
    record("01c_unlock_mode_individual_general", "D1: Unlock Modes & Catalog Purity", r01c["passed"], "individual_general: Nuke Battlemaster built, Dragon Tank blocked", r01c)

    # 01d: individual_shared (GLA Toxin, shared.f0dab99ae02cfa2589ab21ef = 270120017 Scorpion)
    r01d = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="01d_unlock_mode_individual_shared",
        description="Unlock mode: individual_shared (Toxin Scorpion allowed, Quad Cannon blocked)",
        map_name="GC_TankGeneral",
        player_general="toxin",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-01d-shared",
            nonce="hv2-01d",
            starter_generals=[2, 5, 6],
            upgrade_version=3,
            unit_unlock_mode="individual_shared",
            received_items=[
                {"sequence": 1, "kind": "unlock_group", "groupId": "Shared_WarFactoriesArmsDealers"},
                {"sequence": 2, "kind": "unlock_unit", "groupId": "shared.f0dab99ae02cfa2589ab21ef", "apItemId": 270120017},
            ],
        ),
        actions=[
            {"type": "fast_forward", "frames": 15},
            {"type": "build", "template": "Chem_GLASupplyStash", "instantComplete": True, "autoFindLocation": True},
            {"type": "build", "template": "Chem_GLAArmsDealer", "instantComplete": True, "autoFindLocation": True, "tag": "ad"},
            {"type": "build", "template": "Chem_GLAVehicleQuadCannon", "producerTag": "ad", "expectBlocked": True, "checkMultiSelectUI": True},
            {"type": "build", "template": "Chem_GLATankScorpion", "producerTag": "ad", "tag": "scorp"},
            {"type": "fast_forward", "untilTagExists": "scorp", "maxFrames": 900},
            {"type": "assert", "label": "individual_shared_verified", "tagAlive": ["scorp"], "templateLocked": ["Chem_GLAVehicleQuadCannon"], "templateUnlocked": ["Chem_GLATankScorpion"], "lockRefusalsMin": 1},
        ],
    )
    record("01d_unlock_mode_individual_shared", "D1: Unlock Modes & Catalog Purity", r01d["passed"], "individual_shared: Toxin Scorpion built, Quad Cannon blocked", r01d)

    # =========================================================================
    # DELIVERABLE 2 — Economy, Support, Traps & ws5850 Forensic Diagnosis
    # =========================================================================
    # 02a: Progressive Starting Money (initial=$4,000, bonus step=$500, bonus cap=$2,000 -> total cap=$6,000)
    money_runs = []
    money_ok = True
    for copies, expected_cash in ((0, 4000), (2, 5000), (8, 6000)):
        mp = b.default_money_policy(step=500, cap=2000, initial_cash=4000, rewards_enabled=True)
        items = [{"sequence": i + 1, "kind": "grant_money", "groupId": "starting_money", "apItemId": 270100006} for i in range(copies)]
        rc = _run_case(
            work_dir=work_dir,
            runtime_dir=runtime_dir,
            timeout_sec=timeout_sec,
            scenario_id=f"02a_starting_money_c{copies}",
            description=f"Progressive Starting Money copies={copies} expected=${expected_cash}",
            map_name="GC_TankGeneral",
            player_general="superweapon",
            artifacts=b.build_foundry_v3_artifacts(
                seed_id=f"hv2-02a-c{copies}",
                nonce=f"hv2-02a-c{copies}",
                starter_generals=[2, 3, 6],
                money_policy=mp,
                received_items=items,
            ),
            actions=[
                {"type": "fast_forward", "frames": 45},
                {"type": "assert", "label": f"starting_money_c{copies}_equals_{expected_cash}", "cashEquals": expected_cash},
            ],
            max_frames=180,
        )
        money_runs.append(rc)
        money_ok = money_ok and rc["passed"]
    record(
        "02a_progressive_starting_money",
        "D2: Economy, Support & Traps",
        money_ok,
        "Tiered caps verified: 0->$4,000, 2->$5,000, 8->$6,000 (cap=6000)",
        {"runs": money_runs, "observedTopLevelWindows": max(r["observedTopLevelWindows"] for r in money_runs)},
    )

    # 02b: Progressive Supply Income (+30% yield bump without extra box drain)
    sy_runs = {}
    for label, copies in (("base", 0), ("plus6", 6)):
        sp = b.default_supply_policy(yield_step=5, yield_cap=30, reserve_boxes=40, reserve_cap=80)
        items = [{"sequence": i + 1, "kind": "grant_supply", "groupId": "supply_yield", "apItemId": 270100407} for i in range(copies)]
        sy_runs[label] = _run_case(
            work_dir=work_dir,
            runtime_dir=runtime_dir,
            timeout_sec=timeout_sec,
            scenario_id=f"02b_supply_income_{label}",
            description=f"Progressive Supply Income ({label}, copies={copies})",
            map_name="GC_TankGeneral",
            player_general="tank",
            artifacts=b.build_foundry_v3_artifacts(
                seed_id=f"hv2-02b-{label}",
                nonce=f"hv2-02b-{label}",
                starter_generals=[2, 3, 6],
                money_policy=b.default_money_policy(initial_cash=5000, rewards_enabled=False),
                supply_policy=sp,
                received_items=items,
            ),
            actions=[
                {"type": "fast_forward", "frames": 15},
                {"type": "build", "template": "Tank_ChinaPowerPlant", "instantComplete": True, "autoFindLocation": True},
                {"type": "build", "template": "Tank_ChinaSupplyCenter", "pos": {"x": 238.0, "y": 253.0}, "instantComplete": True, "autoFindLocation": True},
                {"type": "fast_forward", "frames": 1500},
                {"type": "assert", "label": f"supply_income_{label}_positive", "supplyIncomeMin": 300},
            ],
            max_frames=2100,
            telemetry_interval_frames=30,
        )
    ratio_info = _supply_ratio_check(Path(sy_runs["base"]["outputDir"]), Path(sy_runs["plus6"]["outputDir"]), 1.24, 1.36)
    sy_ok = sy_runs["base"]["passed"] and sy_runs["plus6"]["passed"] and ratio_info["passed"]
    record(
        "02b_progressive_supply_income",
        "D2: Economy, Support & Traps",
        sy_ok,
        f"income/box ratio={ratio_info.get('incomePerBoxRatio')} (expected ~1.30x without extra box drain)",
        {
            "ratio": ratio_info,
            "runs": sy_runs,
            "observedTopLevelWindows": max(sy_runs["base"]["observedTopLevelWindows"], sy_runs["plus6"]["observedTopLevelWindows"]),
        },
    )

    # 02c: Progressive Supply Reserve (all 3 civilian dock styles via existing test_supply_reserve_headless)
    sr_res = _run_unittest_module("scripts.tests.test_supply_reserve_headless")
    record(
        "02c_progressive_supply_reserve",
        "D2: Economy, Support & Traps",
        sr_res["passed"],
        "All 3 civilian dock styles (air_force, superweapon, boss) verified +80 boxes (+$6,000 raw) idempotently",
        sr_res,
    )

    # 02d: Infantry/Aircraft Discounts + Capture Training (with negative control)
    disc_runs = {}
    for label, with_items in (("control", False), ("buffed", True)):
        sup_pol = b.default_support_policy(infantry_discount=True, aircraft_discount=True, capture=True)
        items = [{"sequence": 1, "kind": "unlock_group", "groupId": "Shared_AirFields"}, {"sequence": 2, "kind": "unlock_group", "groupId": "Shared_ComanchesHelixes"}]
        if with_items:
            items.extend([
                {"sequence": 3, "kind": "grant_support", "groupId": "infantry_discount", "apItemId": 270100401},
                {"sequence": 4, "kind": "grant_support", "groupId": "infantry_discount", "apItemId": 270100401},
                {"sequence": 5, "kind": "grant_support", "groupId": "aircraft_discount", "apItemId": 270100403},
                {"sequence": 6, "kind": "grant_support", "groupId": "aircraft_discount", "apItemId": 270100403},
                {"sequence": 7, "kind": "grant_support", "groupId": "capture", "apItemId": 270100404},
                {"sequence": 8, "kind": "grant_support", "groupId": "capture", "apItemId": 270100404},
                {"sequence": 9, "kind": "grant_support", "groupId": "capture", "apItemId": 270100404},
                {"sequence": 10, "kind": "grant_support", "groupId": "capture", "apItemId": 270100404},
            ])
        exp_ranger = 203 if with_items else 225
        exp_comanche = 1080 if with_items else 1200
        exp_cap = 240 if with_items else 300
        disc_runs[label] = _run_case(
            work_dir=work_dir,
            runtime_dir=runtime_dir,
            timeout_sec=timeout_sec,
            scenario_id=f"02d_discounts_capture_{label}",
            description=f"Infantry/Aircraft discounts + Capture Training ({label})",
            map_name="GC_TankGeneral",
            player_general="air_force",
            artifacts=b.build_foundry_v3_artifacts(
                seed_id=f"hv2-02d-{label}",
                nonce=f"hv2-02d-{label}",
                starter_generals=[0, 3, 6],
                support_policy=sup_pol,
                money_policy=b.default_money_policy(initial_cash=8000, rewards_enabled=False),
                received_items=items,
            ),
            actions=[
                {"type": "fast_forward", "frames": 15},
                {"type": "build", "template": "AirF_AmericaPowerPlant", "instantComplete": True, "autoFindLocation": True},
                {"type": "build", "template": "AirF_AmericaSupplyCenter", "instantComplete": True, "autoFindLocation": True},
                {"type": "build", "template": "AirF_AmericaBarracks", "instantComplete": True, "autoFindLocation": True, "tag": "rax"},
                {"type": "build", "template": "AirF_AmericaAirfield", "instantComplete": True, "autoFindLocation": True, "tag": "af"},
                {
                    "type": "assert",
                    "label": f"discounts_quotes_{label}",
                    "templatePurchaseCostEquals": {
                        "AirF_AmericaInfantryRanger": exp_ranger,
                        "AirF_AmericaVehicleComanche": exp_comanche,
                        "AirF_AmericaVehicleDozer": 1000,
                    },
                },
                {"type": "record_snapshot", "name": "pre_ranger"},
                {"type": "build", "template": "AirF_AmericaInfantryRanger", "producerTag": "rax", "tag": "ranger"},
                {"type": "assert", "label": f"ranger_paid_{exp_ranger}", "cashRef": "pre_ranger", "cashDeltaEquals": -exp_ranger},
                {"type": "record_snapshot", "name": "pre_comanche"},
                {"type": "build", "template": "AirF_AmericaVehicleComanche", "producerTag": "af"},
                {"type": "assert", "label": f"comanche_paid_{exp_comanche}", "cashRef": "pre_comanche", "cashDeltaEquals": -exp_comanche},
                {"type": "fast_forward", "untilTagExists": "ranger", "maxFrames": 600},
                {
                    "type": "assert",
                    "label": f"capture_frames_{exp_cap}",
                    "capturePreparationFramesEquals": {"tag": "ranger", "nativeFrames": 300, "expectedFrames": exp_cap},
                },
            ],
            max_frames=1800,
        )
    disc_ok = disc_runs["control"]["passed"] and disc_runs["buffed"]["passed"]
    record(
        "02d_discounts_and_capture_training",
        "D2: Economy, Support & Traps",
        disc_ok,
        "Ranger $225->$203, Comanche $1200->$1080, Dozer $1000 unchanged, Capture frames 300->240",
        {"runs": disc_runs, "observedTopLevelWindows": max(disc_runs["control"]["observedTopLevelWindows"], disc_runs["buffed"]["observedTopLevelWindows"])},
    )

    # 02e: Supply Lines, Worker Shoes (+ ws5850 regression), and AltMoneyBuildings
    sl_runs = {}
    for label, with_sl in (("control", False), ("buffed", True)):
        items = [{"sequence": 1, "kind": "unlock_group", "groupId": "Shared_StrategyBuildings"}]
        if with_sl:
            items.append({"sequence": 2, "kind": "grant_upgrade", "groupId": "research.shared.all.Upgrade_AmericaSupplyLines.level1", "apItemId": 270100340})
        sl_runs[label] = _run_case(
            work_dir=work_dir,
            runtime_dir=runtime_dir,
            timeout_sec=timeout_sec,
            scenario_id=f"02e_supply_lines_{label}",
            description=f"Supply Lines ({label})",
            map_name="GC_TankGeneral",
            player_general="superweapon",
            artifacts=b.build_foundry_v3_artifacts(
                seed_id=f"hv2-02e-sl-{label}",
                nonce=f"hv2-02e-sl-{label}",
                starter_generals=[2, 3, 6],
                upgrade_version=4,
                money_policy=b.default_money_policy(initial_cash=6000, rewards_enabled=False),
                received_items=items,
            ),
            actions=[
                {"type": "fast_forward", "frames": 15},
                {"type": "build", "template": "SupW_AmericaPowerPlant", "instantComplete": True, "autoFindLocation": True},
                {"type": "build", "template": "SupW_AmericaSupplyCenter", "pos": {"x": 238.0, "y": 253.0}, "instantComplete": True, "autoFindLocation": True},
                {
                    "type": "assert",
                    "label": f"supply_lines_state_{label}",
                    "upgradeComplete" if with_sl else "upgradeNotComplete": "Upgrade_AmericaSupplyLines",
                },
                {"type": "fast_forward", "frames": 1500},
                {"type": "assert", "label": f"supply_lines_income_{label}", "supplyIncomeMin": 300},
            ],
            max_frames=2100,
        )
    sl_ratio = _supply_ratio_check(Path(sl_runs["control"]["outputDir"]), Path(sl_runs["buffed"]["outputDir"]), 1.05, 1.15)
    record(
        "02e_supply_lines",
        "D2: Economy, Support & Traps",
        sl_runs["control"]["passed"] and sl_runs["buffed"]["passed"] and sl_ratio["passed"],
        f"Upgrade_AmericaSupplyLines income/box ratio={sl_ratio.get('incomePerBoxRatio')} (expected ~1.10x)",
        {"ratio": sl_ratio, "runs": sl_runs, "observedTopLevelWindows": max(sl_runs["control"]["observedTopLevelWindows"], sl_runs["buffed"]["observedTopLevelWindows"])},
    )

    ws_runs = {}
    for label, with_shoes in (("control", False), ("shoes_ws5850_repro", True)):
        items = [{"sequence": 1, "kind": "unlock_group", "groupId": "Shared_BaseDefenses"}]
        if with_shoes:
            items.append({"sequence": 2, "kind": "grant_upgrade", "groupId": "research.shared.all.Upgrade_GLAWorkerShoes.level1", "apItemId": 270100353})
        ws_runs[label] = _run_case(
            work_dir=work_dir,
            runtime_dir=runtime_dir,
            timeout_sec=timeout_sec,
            scenario_id=f"02e_worker_shoes_{label}",
            description=f"Worker Shoes + ws5850 GLA harvesting regression ({label})",
            map_name="GC_TankGeneral",
            player_general="toxin",
            artifacts=b.build_foundry_v3_artifacts(
                seed_id=f"hv2-02e-ws-{label}",
                nonce=f"hv2-02e-ws-{label}",
                starter_generals=[2, 3, 6],
                upgrade_version=4,
                money_policy=b.default_money_policy(initial_cash=5850, rewards_enabled=False),
                received_items=items,
            ),
            actions=[
                {"type": "fast_forward", "frames": 15},
                {"type": "spawn_unit", "template": "Chem_GLAInfantryWorker", "owner": "local", "tag": "w1", "pos": {"anchor": "local_cc", "dx": -60, "dy": -60}},
                {"type": "build", "template": "Chem_GLABarracks", "instantComplete": True, "autoFindLocation": True},
                {"type": "build", "template": "Chem_GLASupplyStash", "pos": {"x": 238.0, "y": 253.0}, "instantComplete": True, "autoFindLocation": True, "tag": "stash"},
                {"type": "build", "template": "Chem_GLAInfantryWorker"},
                {"type": "build", "template": "Chem_GLAInfantryWorker"},
                {"type": "fast_forward", "frames": 300},
                # Build Stinger Site using requireIdleBuilder:true to prove harvesting workers are NOT yanked!
                {"type": "build", "template": "Chem_GLAStingerSite", "pos": {"anchor": "local_cc", "dx": 220, "dy": 40}, "requireIdleBuilder": True, "instantComplete": False, "autoFindLocation": True},
                {"type": "fast_forward", "frames": 1500},
                {
                    "type": "assert",
                    "label": f"worker_shoes_and_income_{label}",
                    "upgradeComplete" if with_shoes else "upgradeNotComplete": "Upgrade_GLAWorkerShoes",
                    "workerSupplyBoostEquals": {"tag": "w1", "expectedBoost": 8 if with_shoes else 0},
                    "supplyIncomeMin": 150,
                },
            ],
            max_frames=2400,
        )
    record(
        "02e_worker_shoes_and_ws5850_fix",
        "D2: Economy, Support & Traps",
        ws_runs["control"]["passed"] and ws_runs["shoes_ws5850_repro"]["passed"],
        "Worker Shoes boost 0->8 verified; GLA SupplyStash at $5,850 harvests income >$0 despite requireIdleBuilder builds",
        {"runs": ws_runs, "observedTopLevelWindows": max(ws_runs["control"]["observedTopLevelWindows"], ws_runs["shoes_ws5850_repro"]["observedTopLevelWindows"])},
    )

    alt_run = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="02e_alt_money_buildings",
        description="AltMoneyBuildings negative control (blocked) + unlocked SupplyDropZone build",
        map_name="GC_TankGeneral",
        player_general="superweapon",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-02e-alt",
            nonce="hv2-02e-alt",
            starter_generals=[2, 3, 6],
            unlocked_groups=["Shared_StrategyBuildings", "Shared_WarFactoriesArmsDealers"],
        ),
        actions=[
            {"type": "fast_forward", "frames": 15},
            {"type": "build", "template": "SupW_AmericaPowerPlant", "instantComplete": True, "autoFindLocation": True},
            {"type": "build", "template": "SupW_AmericaBarracks", "instantComplete": True, "autoFindLocation": True},
            {"type": "build", "template": "SupW_AmericaSupplyCenter", "instantComplete": True, "autoFindLocation": True},
            {"type": "build", "template": "SupW_AmericaWarFactory", "instantComplete": True, "autoFindLocation": True},
            {"type": "build", "template": "SupW_AmericaStrategyCenter", "instantComplete": True, "autoFindLocation": True},
            {"type": "build", "template": "SupW_AmericaSupplyDropZone", "expectBlocked": True, "checkMultiSelectUI": True},
            {
                "type": "bridge_inject",
                "pollImmediately": False,
                "addUnlockedGroups": ["Shared_AltMoneyBuildings"],
                "addReceivedItems": [
                    {"sequence": 3, "kind": "unlock_group", "groupId": "Shared_AltMoneyBuildings"},
                ],
            },
            {"type": "fast_forward", "untilBridgeSequenceAtLeast": 3, "maxFrames": 240},
            {"type": "build", "template": "SupW_AmericaSupplyDropZone", "instantComplete": True, "autoFindLocation": True, "tag": "dz"},
            {"type": "assert", "label": "alt_money_built_after_unlock", "tagConstructed": "dz", "lockRefusalsMin": 1},
        ],
    )
    record("02e_alt_money_buildings", "D2: Economy, Support & Traps", alt_run["passed"], "SupplyDropZone blocked without Shared_AltMoneyBuildings, built cleanly after unlock", alt_run)

    # 02f: Sequential Traps (Production Delay + Radar Interference)
    tp = b.default_trap_policy(low_min=5, high_min=15, duration_sec=15, slowdown_pct=25)
    t_seed, t_slot, t_nonce = "hv2-02f-prod", "FixturePlayer", "hv2-02f-prod"
    d1 = b.trap_delay_frames(t_seed, t_slot, 1, "production_delay", 5, 15)
    d2 = b.trap_delay_frames(t_seed, t_slot, 2, "radar_interference", 5, 15)
    prod_trap_base = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="02f_trap_prod_baseline",
        description="Production Delay baseline (untrapped unit build time)",
        map_name="GC_TankGeneral",
        player_general="superweapon",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-02f-base",
            nonce="hv2-02f-base",
            starter_generals=[2, 3, 6],
            trap_policy=tp,
        ),
        actions=[
            {"type": "fast_forward", "frames": 60},
            {"type": "build", "template": "SupW_AmericaPowerPlant", "instantComplete": True, "autoFindLocation": True},
            {"type": "build", "template": "SupW_AmericaBarracks", "instantComplete": True, "autoFindLocation": True, "tag": "rax"},
            {"type": "build", "template": "SupW_AmericaInfantryRanger", "producerTag": "rax", "tag": "u1"},
            {"type": "fast_forward", "untilTagExists": "u1", "maxFrames": 600},
            {"type": "assert", "label": "ranger_ready", "tagAlive": "u1"},
            {"type": "assert", "label": "base_no_trap", "productionDelayActive": False, "radarInterferenceActive": False, "tagAlive": "u1"},
        ],
        max_frames=1200,
        telemetry_interval_frames=15,
    )
    prod_trap_run = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="02f_trap_prod_delay_and_queue",
        description="Production Delay active + sequential queue isolation + expiration",
        map_name="GC_TankGeneral",
        player_general="superweapon",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id=t_seed,
            nonce=t_nonce,
            starter_generals=[2, 3, 6],
            trap_policy=tp,
            unlocked_groups=["Upgrade_Radar"],
            received_items=[
                {"sequence": 1, "kind": "queue_trap", "groupId": "production_delay", "apItemId": 270100405},
                {"sequence": 2, "kind": "queue_trap", "groupId": "radar_interference", "apItemId": 270100406},
            ],
            pre_seed_trap_state=[
                {"sequence": 1, "kind": 0, "delay": d1, "wait": 30, "left": 0, "phase": 0},
                {"sequence": 2, "kind": 1, "delay": d2, "wait": d2, "left": 0, "phase": 0},
            ],
            pre_seed_trap_watermark=2,
        ),
        actions=[
            {"type": "fast_forward", "frames": 15},
            {"type": "assert", "label": "prod_trap_not_yet_active", "productionDelayActive": False, "radarInterferenceActive": False},
            {"type": "build", "template": "SupW_AmericaPowerPlant", "instantComplete": True, "autoFindLocation": True},
            {"type": "build", "template": "SupW_AmericaBarracks", "instantComplete": True, "autoFindLocation": True, "tag": "rax"},
            {"type": "fast_forward", "frames": 45},
            {"type": "assert", "label": "prod_trap_active_radar_queued", "productionDelayActive": True, "radarInterferenceActive": False},
            {"type": "build", "template": "SupW_AmericaInfantryRanger", "producerTag": "rax", "tag": "u1"},
            {"type": "fast_forward", "untilTagExists": "u1", "maxFrames": 600},
            {"type": "assert", "label": "ranger_ready", "tagAlive": "u1"},
            {"type": "fast_forward", "frames": 480},
            {"type": "assert", "label": "prod_trap_expired_radar_still_waiting", "productionDelayActive": False, "radarInterferenceActive": False, "tagAlive": "u1"},
        ],
        max_frames=1500,
        telemetry_interval_frames=15,
    )
    def _build_duration(run_dict: dict[str, Any]) -> int | None:
        od = Path(run_dict["outputDir"])
        f_q = _find_action_frame(od, lambda e: e.get("event") == "action_executed" and e.get("subject") == "SupW_AmericaInfantryRanger")
        f_d = _find_action_frame(od, lambda e: e.get("event") == "assert_result" and e.get("label") == "ranger_ready")
        if f_q is None or f_d is None:
            return None
        return f_d - f_q

    base_dur = _build_duration(prod_trap_base)
    trap_dur = _build_duration(prod_trap_run)
    slowdown_ok = base_dur is not None and trap_dur is not None and trap_dur > base_dur
    record(
        "02f_production_delay_trap",
        "D2: Economy, Support & Traps",
        prod_trap_base["passed"] and prod_trap_run["passed"] and slowdown_ok,
        f"Production Delay slowed Ranger build ({base_dur}f -> {trap_dur}f), kept Radar queued, expired cleanly",
        {
            "baseBuildFrames": base_dur,
            "trappedBuildFrames": trap_dur,
            "runs": {"base": prod_trap_base, "trapped": prod_trap_run},
            "observedTopLevelWindows": max(prod_trap_base["observedTopLevelWindows"], prod_trap_run["observedTopLevelWindows"]),
        },
    )

    r_seed, r_slot, r_nonce = "hv2-02f-radar", "FixturePlayer", "hv2-02f-radar"
    dr = b.trap_delay_frames(r_seed, r_slot, 1, "radar_interference", 5, 15)
    radar_trap_run = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="02f_trap_radar_interference",
        description="Radar Interference active suppresses hasRadar and recovers cleanly on expiry",
        map_name="GC_TankGeneral",
        player_general="superweapon",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id=r_seed,
            nonce=r_nonce,
            starter_generals=[2, 3, 6],
            trap_policy=tp,
            unlocked_groups=["Upgrade_Radar"],
            received_items=[{"sequence": 1, "kind": "queue_trap", "groupId": "radar_interference", "apItemId": 270100406}],
            pre_seed_trap_state=[{"sequence": 1, "kind": 1, "delay": dr, "wait": 30, "left": 0, "phase": 0}],
            pre_seed_trap_watermark=1,
        ),
        actions=[
            {"type": "fast_forward", "frames": 15},
            {"type": "build", "template": "SupW_AmericaPowerPlant", "instantComplete": True, "autoFindLocation": True},
            {"type": "assert", "label": "radar_on_before_trap", "hasRadar": True, "radarInterferenceActive": False},
            {"type": "fast_forward", "frames": 45},
            {"type": "assert", "label": "radar_suppressed_during_trap", "hasRadar": False, "radarInterferenceActive": True},
            {"type": "fast_forward", "frames": 540},
            {"type": "assert", "label": "radar_restored_after_trap", "hasRadar": True, "radarInterferenceActive": False},
        ],
        max_frames=1200,
        telemetry_interval_frames=15,
    )
    record(
        "02f_radar_interference_trap",
        "D2: Economy, Support & Traps",
        radar_trap_run["passed"],
        "hasRadar verified True -> False (during trap) -> True (after expiry)",
        radar_trap_run,
    )

    ws5850_diag = b.diagnose_ws5850_artifact()
    record(
        "02g_ws5850_forensic_diagnosis",
        "D2: Economy, Support & Traps",
        bool(ws5850_diag.get("found")),
        "c3_toxin_vs_tank_ws5850 diagnosed from live artifacts (Stash WAS built at f=391..1260; APTestFixture yanked harvesting workers)",
        ws5850_diag,
    )

    # =========================================================================
    # DELIVERABLE 3 — Free Upgrades & APFreeAddonPolicy
    # =========================================================================
    u_usa = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="03a_free_upgrades_usa",
        description="USA free-v4-shared: TOW + Scout Drones auto-equipped; Composite Armor negative control",
        map_name="GC_TankGeneral",
        player_general="superweapon",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-03a-usa",
            nonce="hv2-03a-usa",
            starter_generals=[2, 3, 6],
            upgrade_version=4,
            received_items=[
                {"sequence": 1, "kind": "unlock_group", "groupId": "Shared_WarFactoriesArmsDealers"},
                {"sequence": 2, "kind": "unlock_group", "groupId": "Shared_InfantryVehicles"},
                {"sequence": 3, "kind": "grant_upgrade", "groupId": "research.shared.all.Upgrade_AmericaTOWMissile.level1", "apItemId": 270100307},
                {"sequence": 4, "kind": "grant_upgrade", "groupId": "research.shared.all.Upgrade_AmericaScoutDrone.level1", "apItemId": 270100326},
            ],
        ),
        actions=[
            {"type": "fast_forward", "frames": 15},
            {"type": "build", "template": "SupW_AmericaPowerPlant", "instantComplete": True, "autoFindLocation": True},
            {"type": "build", "template": "SupW_AmericaSupplyCenter", "instantComplete": True, "autoFindLocation": True},
            {"type": "build", "template": "SupW_AmericaWarFactory", "instantComplete": True, "autoFindLocation": True, "tag": "wf"},
            {"type": "build", "template": "SupW_AmericaVehicleHumvee", "producerTag": "wf", "tag": "hv"},
            {"type": "fast_forward", "untilTagExists": "hv", "maxFrames": 900},
            {"type": "fast_forward", "frames": 45},
            {
                "type": "assert",
                "label": "usa_tow_and_scout_drone_free_upgrades",
                "upgradeComplete": ["Upgrade_AmericaTOWMissile"],
                "upgradeNotComplete": ["Upgrade_AmericaCompositeArmor"],
                "tagHasUpgrade": {"tag": "hv", "upgrade": "Upgrade_AmericaScoutDrone"},
            },
        ],
    )
    u_china = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="03a_free_upgrades_china",
        description="China free-v4-shared: Chain Guns + Helix Gattling auto-equipped",
        map_name="GC_TankGeneral",
        player_general="nuke",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-03a-china",
            nonce="hv2-03a-china",
            starter_generals=[2, 5, 6],
            upgrade_version=4,
            received_items=[
                {"sequence": 1, "kind": "unlock_group", "groupId": "Shared_AirFields"},
                {"sequence": 2, "kind": "unlock_group", "groupId": "Shared_ComanchesHelixes"},
                {"sequence": 3, "kind": "grant_upgrade", "groupId": "research.shared.all.Upgrade_ChinaChainGuns.level1", "apItemId": 270100310},
                {"sequence": 4, "kind": "grant_upgrade", "groupId": "research.shared.all.Upgrade_ChinaHelixGattlingCannon.level1", "apItemId": 270100343},
            ],
        ),
        actions=[
            {"type": "fast_forward", "frames": 15},
            {"type": "build", "template": "Nuke_ChinaPowerPlant", "instantComplete": True, "autoFindLocation": True},
            {"type": "build", "template": "Nuke_ChinaSupplyCenter", "instantComplete": True, "autoFindLocation": True},
            {"type": "build", "template": "Nuke_ChinaAirfield", "instantComplete": True, "autoFindLocation": True, "tag": "af"},
            {"type": "build", "template": "Nuke_ChinaVehicleHelix", "producerTag": "af", "tag": "hx"},
            {"type": "fast_forward", "untilTagExists": "hx", "maxFrames": 1200},
            {"type": "fast_forward", "frames": 45},
            {
                "type": "assert",
                "label": "china_chain_guns_and_helix_gattling",
                "upgradeComplete": ["Upgrade_ChinaChainGuns"],
                "tagHasUpgrade": {"tag": "hx", "upgrade": "Upgrade_ChinaHelixGattlingCannon"},
            },
        ],
    )
    u_gla_demo = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="03a_free_upgrades_gla_demo",
        description="GLA Demolition free-v4-shared: Scorpion Rockets granted free",
        map_name="GC_TankGeneral",
        player_general="demolition",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-03a-gla-demo",
            nonce="hv2-03a-gla-demo",
            starter_generals=[2, 5, 7],
            upgrade_version=4,
            received_items=[
                {"sequence": 1, "kind": "grant_upgrade", "groupId": "research.shared.all.Upgrade_GLAScorpionRocket.level1", "apItemId": 270100320},
            ],
        ),
        actions=[
            {"type": "fast_forward", "frames": 45},
            {
                "type": "assert",
                "label": "gla_demo_scorpion_rockets",
                "upgradeComplete": ["Upgrade_GLAScorpionRocket"],
                "upgradeNotComplete": ["Upgrade_GLABuggyAmmo"],
            },
        ],
        max_frames=240,
    )
    u_gla_stealth = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="03a_free_upgrades_gla_stealth",
        description="GLA Stealth free-v4-shared: Anthrax Beta granted free",
        map_name="GC_TankGeneral",
        player_general="stealth",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-03a-gla-stealth",
            nonce="hv2-03a-gla-stealth",
            starter_generals=[2, 5, 8],
            upgrade_version=4,
            received_items=[
                {"sequence": 1, "kind": "grant_upgrade", "groupId": "research.shared.all.Upgrade_GLAAnthraxBeta.level1", "apItemId": 270100317},
            ],
        ),
        actions=[
            {"type": "fast_forward", "frames": 45},
            {
                "type": "assert",
                "label": "gla_stealth_anthrax_beta",
                "upgradeComplete": ["Upgrade_GLAAnthraxBeta"],
                "upgradeNotComplete": ["Upgrade_GLABuggyAmmo"],
            },
        ],
        max_frames=240,
    )
    record(
        "03a_free_upgrades_player_and_object",
        "D3: Free Upgrades & Addon Policy",
        u_usa["passed"] and u_china["passed"] and u_gla_demo["passed"] and u_gla_stealth["passed"],
        "TOW, Scout Drones, Chain Guns, Helix Gattling, Scorpion Rockets (Demo), Anthrax Beta (Stealth) verified + negative controls",
        {
            "usa": u_usa,
            "china": u_china,
            "gla_demo": u_gla_demo,
            "gla_stealth": u_gla_stealth,
            "observedTopLevelWindows": max(
                u_usa["observedTopLevelWindows"],
                u_china["observedTopLevelWindows"],
                u_gla_demo["observedTopLevelWindows"],
                u_gla_stealth["observedTopLevelWindows"],
            ),
        },
    )

    # 03b: APFreeAddonPolicy (count == 1 auto-equip vs count >= 2 manual choice + lockout) on Drone, Overlord, Helix
    addon_drone = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="03b_addon_drone_count2",
        description="Drone family count=2: neither auto-equips; manual BattleDrone $0 installs and locks ScoutDrone",
        map_name="GC_TankGeneral",
        player_general="superweapon",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-03b-drone",
            nonce="hv2-03b-drone",
            starter_generals=[2, 3, 6],
            upgrade_version=4,
            received_items=[
                {"sequence": 1, "kind": "unlock_group", "groupId": "Shared_WarFactoriesArmsDealers"},
                {"sequence": 2, "kind": "unlock_group", "groupId": "Shared_InfantryVehicles"},
                {"sequence": 3, "kind": "grant_upgrade", "groupId": "research.shared.all.Upgrade_AmericaScoutDrone.level1", "apItemId": 270100326},
                {"sequence": 4, "kind": "grant_upgrade", "groupId": "research.shared.all.Upgrade_AmericaBattleDrone.level1", "apItemId": 270100302},
            ],
        ),
        actions=[
            {"type": "fast_forward", "frames": 15},
            {"type": "build", "template": "SupW_AmericaPowerPlant", "instantComplete": True, "autoFindLocation": True},
            {"type": "build", "template": "SupW_AmericaSupplyCenter", "instantComplete": True, "autoFindLocation": True},
            {"type": "build", "template": "SupW_AmericaWarFactory", "instantComplete": True, "autoFindLocation": True, "tag": "wf"},
            {"type": "build", "template": "SupW_AmericaVehicleHumvee", "producerTag": "wf", "tag": "hv"},
            {"type": "fast_forward", "untilTagExists": "hv", "maxFrames": 900},
            {"type": "fast_forward", "frames": 45},
            {
                "type": "assert",
                "label": "drone_count2_no_auto_equip",
                "tagLacksUpgrade": [
                    {"tag": "hv", "upgrade": "Upgrade_AmericaScoutDrone"},
                    {"tag": "hv", "upgrade": "Upgrade_AmericaBattleDrone"},
                ],
            },
            {"type": "record_snapshot", "name": "pre_addon"},
            {"type": "upgrade", "upgrade": "Upgrade_AmericaBattleDrone", "producerTag": "hv"},
            {"type": "fast_forward", "frames": 15},
            {"type": "upgrade", "upgrade": "Upgrade_AmericaScoutDrone", "producerTag": "hv", "expectBlocked": True, "checkMultiSelectUI": True},
            {
                "type": "assert",
                "label": "drone_manual_choice_zero_cost_locked_second",
                "tagHasUpgrade": {"tag": "hv", "upgrade": "Upgrade_AmericaBattleDrone"},
                "tagLacksUpgrade": {"tag": "hv", "upgrade": "Upgrade_AmericaScoutDrone"},
                "cashRef": "pre_addon",
                "cashDeltaEquals": 0,
                "lockRefusalsMin": 1,
            },
        ],
    )
    addon_overlord_auto = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="03b_addon_overlord_count1",
        description="Overlord family count=1: auto-equips GattlingCannon",
        map_name="GC_TankGeneral",
        player_general="nuke",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-03b-ov1",
            nonce="hv2-03b-ov1",
            starter_generals=[2, 5, 6],
            upgrade_version=4,
            received_items=[
                {"sequence": 1, "kind": "grant_upgrade", "groupId": "research.shared.all.Upgrade_ChinaOverlordGattlingCannon.level1", "apItemId": 270100328},
            ],
        ),
        actions=[
            {"type": "fast_forward", "frames": 15},
            {"type": "spawn_unit", "template": "Nuke_ChinaTankOverlord", "owner": "local", "tag": "ov", "pos": {"anchor": "local_cc", "dx": 140, "dy": 0}},
            {"type": "fast_forward", "frames": 45},
            {"type": "assert", "label": "overlord_count1_auto_gattling", "tagHasUpgrade": {"tag": "ov", "upgrade": "Upgrade_ChinaOverlordGattlingCannon"}},
        ],
        max_frames=240,
    )
    addon_overlord_manual = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="03b_addon_overlord_count2",
        description="Overlord family count=2: neither auto-equips; manual PropagandaTower $0 installs and locks Gattling",
        map_name="GC_TankGeneral",
        player_general="nuke",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-03b-ov2",
            nonce="hv2-03b-ov2",
            starter_generals=[2, 5, 6],
            upgrade_version=4,
            received_items=[
                {"sequence": 1, "kind": "grant_upgrade", "groupId": "research.shared.all.Upgrade_ChinaOverlordGattlingCannon.level1", "apItemId": 270100328},
                {"sequence": 2, "kind": "grant_upgrade", "groupId": "research.shared.all.Upgrade_ChinaOverlordPropagandaTower.level1", "apItemId": 270100329},
            ],
        ),
        actions=[
            {"type": "fast_forward", "frames": 15},
            {"type": "spawn_unit", "template": "Nuke_ChinaTankOverlord", "owner": "local", "tag": "ov", "pos": {"anchor": "local_cc", "dx": 140, "dy": 0}},
            {"type": "fast_forward", "frames": 45},
            {
                "type": "assert",
                "label": "overlord_count2_no_auto_equip",
                "tagLacksUpgrade": [
                    {"tag": "ov", "upgrade": "Upgrade_ChinaOverlordGattlingCannon"},
                    {"tag": "ov", "upgrade": "Upgrade_ChinaOverlordPropagandaTower"},
                ],
            },
            {"type": "record_snapshot", "name": "pre_ov"},
            {"type": "upgrade", "upgrade": "Upgrade_ChinaOverlordPropagandaTower", "producerTag": "ov"},
            {"type": "fast_forward", "frames": 15},
            {"type": "upgrade", "upgrade": "Upgrade_ChinaOverlordGattlingCannon", "producerTag": "ov", "expectBlocked": True, "checkMultiSelectUI": True},
            {
                "type": "assert",
                "label": "overlord_manual_choice_zero_cost",
                "tagHasUpgrade": {"tag": "ov", "upgrade": "Upgrade_ChinaOverlordPropagandaTower"},
                "tagLacksUpgrade": {"tag": "ov", "upgrade": "Upgrade_ChinaOverlordGattlingCannon"},
                "cashRef": "pre_ov",
                "cashDeltaEquals": 0,
                "lockRefusalsMin": 1,
            },
        ],
        max_frames=300,
    )
    addon_helix_manual = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="03b_addon_helix_count2",
        description="Helix family count=2: neither auto-equips; manual GattlingCannon $0 installs and locks PropagandaTower",
        map_name="GC_TankGeneral",
        player_general="nuke",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-03b-hx2",
            nonce="hv2-03b-hx2",
            starter_generals=[2, 5, 6],
            upgrade_version=4,
            received_items=[
                {"sequence": 1, "kind": "grant_upgrade", "groupId": "research.shared.all.Upgrade_ChinaHelixGattlingCannon.level1", "apItemId": 270100343},
                {"sequence": 2, "kind": "grant_upgrade", "groupId": "research.shared.all.Upgrade_ChinaHelixPropagandaTower.level1", "apItemId": 270100344},
            ],
        ),
        actions=[
            {"type": "fast_forward", "frames": 15},
            {"type": "spawn_unit", "template": "Nuke_ChinaVehicleHelix", "owner": "local", "tag": "hx", "pos": {"anchor": "local_cc", "dx": 140, "dy": 0}},
            {"type": "fast_forward", "frames": 45},
            {
                "type": "assert",
                "label": "helix_count2_no_auto_equip",
                "tagLacksUpgrade": [
                    {"tag": "hx", "upgrade": "Upgrade_ChinaHelixGattlingCannon"},
                    {"tag": "hx", "upgrade": "Upgrade_ChinaHelixPropagandaTower"},
                ],
            },
            {"type": "record_snapshot", "name": "pre_hx"},
            {"type": "upgrade", "upgrade": "Upgrade_ChinaHelixGattlingCannon", "producerTag": "hx"},
            {"type": "fast_forward", "frames": 15},
            {"type": "upgrade", "upgrade": "Upgrade_ChinaHelixPropagandaTower", "producerTag": "hx", "expectBlocked": True, "checkMultiSelectUI": True},
            {
                "type": "assert",
                "label": "helix_manual_choice_zero_cost",
                "tagHasUpgrade": {"tag": "hx", "upgrade": "Upgrade_ChinaHelixGattlingCannon"},
                "tagLacksUpgrade": {"tag": "hx", "upgrade": "Upgrade_ChinaHelixPropagandaTower"},
                "cashRef": "pre_hx",
                "cashDeltaEquals": 0,
                "lockRefusalsMin": 1,
            },
        ],
        max_frames=300,
    )
    addon_all = [addon_drone, addon_overlord_auto, addon_overlord_manual, addon_helix_manual]
    record(
        "03b_addon_policy_drone_overlord_helix",
        "D3: Free Upgrades & Addon Policy",
        all(r["passed"] for r in addon_all),
        "count==1 auto-equip (Scout Drone in 03a, Helix Gattling in 03a, Overlord Gattling in 03b) and count>=2 manual $0 choice + lockout verified on all 3 families",
        {"runs": addon_all, "observedTopLevelWindows": max(r["observedTopLevelWindows"] for r in addon_all)},
    )

    # =========================================================================
    # DELIVERABLE 4 — Promotions & f=30 Reinforcements
    # =========================================================================
    p_earned = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="04a_promotions_earned",
        description="Promotions mode=earned: GLA Toxin buys SCIENCE_MarauderTank with Rank 1 point",
        map_name="GC_TankGeneral",
        player_general="toxin",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-04a-earned",
            nonce="hv2-04a-earned",
            starter_generals=[2, 3, 6],
            promotion_mode="earned",
        ),
        actions=[
            {"type": "fast_forward", "frames": 30},
            {"type": "upgrade", "science": "SCIENCE_MarauderTank"},
            {"type": "assert", "label": "earned_promotion_purchased", "hasScience": "SCIENCE_MarauderTank", "sciencePurchasePointsEquals": 0},
        ],
        max_frames=180,
    )
    p_shuffled = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="04a_promotions_shuffled",
        description="Promotions mode=shuffled: purchase blocked; grant_promotion delivers SCIENCE_MarauderTank",
        map_name="GC_TankGeneral",
        player_general="toxin",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-04a-shuf",
            nonce="hv2-04a-shuf",
            starter_generals=[2, 3, 6],
            promotion_mode="shuffled",
            received_items=[{"sequence": 1, "kind": "grant_promotion", "groupId": "toxin:SCIENCE_MarauderTank", "apItemId": 270100204}],
        ),
        actions=[
            {"type": "fast_forward", "frames": 45},
            {"type": "upgrade", "science": "SCIENCE_ScudLauncher", "expectBlocked": True},
            {"type": "assert", "label": "shuffled_promotion_granted_and_locked", "hasScience": "SCIENCE_MarauderTank", "lacksScience": "SCIENCE_ScudLauncher", "lockRefusalsMin": 1},
        ],
        max_frames=180,
    )
    p_opt = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="04a_promotions_shuffled_optional",
        description="Promotions mode=shuffled_optional: Sneak Attack granted free while managed promotion purchase is blocked",
        map_name="GC_TankGeneral",
        player_general="toxin",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-04a-opt",
            nonce="hv2-04a-opt",
            starter_generals=[2, 3, 6],
            promotion_mode="shuffled_optional",
            received_items=[{"sequence": 1, "kind": "grant_promotion", "groupId": "toxin:SCIENCE_SneakAttack", "apItemId": 270101053}],
        ),
        actions=[
            {"type": "fast_forward", "frames": 45},
            {"type": "upgrade", "science": "SCIENCE_MarauderTank", "expectBlocked": True},
            {"type": "assert", "label": "shuffled_optional_sneak_and_earned_guard", "hasScience": "SCIENCE_SneakAttack", "lacksScience": "SCIENCE_MarauderTank", "lockRefusalsMin": 1},
        ],
        max_frames=180,
    )
    promo_all = [p_earned, p_shuffled, p_opt]
    record(
        "04a_promotions_modes",
        "D4: Promotions & f=30 Reinforcements",
        all(r["passed"] for r in promo_all),
        "earned (live purchase_science), shuffled (AP grant + purchase lock), and shuffled_optional (GLA Sneak Attack free + AP purchase lock) verified",
        {"runs": promo_all, "observedTopLevelWindows": max(r["observedTopLevelWindows"] for r in promo_all)},
    )

    # 04b: f=30 Reinforcements (unlocked $0, locked withheld, science-gated withheld/granted, passenger-gated Outpost withheld/granted)
    rp_tank = b.make_reinforcement_policy(
        {
            "reinforcement.Tank_ChinaInfantryRedguard": 1,
            "reinforcement.Tank_ChinaTankBattleMaster": 1,
            "reinforcement.Tank_ChinaTankGattling": 1,
            "reinforcement.Tank_ChinaVehicleListeningOutpost": 1,
        }
    )
    reinf_locked = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="04b_reinforcements_tank_gates_locked",
        description="f=30 reinforcements: RedGuard+BattleMaster spawn at $0; locked Gattling & passenger-gated Outpost withheld",
        map_name="GC_TankGeneral",
        player_general="tank",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-04b-t1",
            nonce="hv2-04b-t1",
            starter_generals=[2, 3, 6],
            reinforcement_policy=rp_tank,
            money_policy=b.default_money_policy(initial_cash=5000, rewards_enabled=False),
            received_items=[
                {"sequence": 1, "kind": "unlock_group", "groupId": "Shared_WarFactoriesArmsDealers"},
                {"sequence": 2, "kind": "unlock_group", "groupId": "Shared_Tanks"},
                {"sequence": 3, "kind": "grant_reinforcement", "groupId": "reinforcement.Tank_ChinaInfantryRedguard", "apItemId": 270160301},
                {"sequence": 4, "kind": "grant_reinforcement", "groupId": "reinforcement.Tank_ChinaTankBattleMaster", "apItemId": 270160313},
                {"sequence": 5, "kind": "grant_reinforcement", "groupId": "reinforcement.Tank_ChinaTankGattling", "apItemId": 270160315},
                {"sequence": 6, "kind": "grant_reinforcement", "groupId": "reinforcement.Tank_ChinaVehicleListeningOutpost", "apItemId": 270160330},
            ],
        ),
        actions=[
            {"type": "fast_forward", "frames": 60},
            {
                "type": "assert",
                "label": "reinf_tank_withheld_and_free_spawn",
                "cashEquals": 5000,
                "localTemplateCountEquals": {
                    "Tank_ChinaInfantryRedguard": 1,
                    "Tank_ChinaTankBattleMaster": 1,
                    "Tank_ChinaTankGattling": 0,
                    "Tank_ChinaVehicleListeningOutpost": 0,
                },
            },
        ],
        max_frames=180,
    )
    reinf_outpost = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="04b_reinforcements_outpost_with_passengers",
        description="f=30 reinforcements: Outpost spawns WITH 2 TankHunter passengers when Shared_RocketInfantry unlocked",
        map_name="GC_TankGeneral",
        player_general="tank",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-04b-t2",
            nonce="hv2-04b-t2",
            starter_generals=[2, 3, 6],
            reinforcement_policy=rp_tank,
            money_policy=b.default_money_policy(initial_cash=5000, rewards_enabled=False),
            received_items=[
                {"sequence": 1, "kind": "unlock_group", "groupId": "Shared_WarFactoriesArmsDealers"},
                {"sequence": 2, "kind": "unlock_group", "groupId": "Shared_InfantryVehicles"},
                {"sequence": 3, "kind": "unlock_group", "groupId": "Shared_RocketInfantry"},
                {"sequence": 4, "kind": "grant_reinforcement", "groupId": "reinforcement.Tank_ChinaVehicleListeningOutpost", "apItemId": 270160330},
            ],
        ),
        actions=[
            {"type": "fast_forward", "frames": 60},
            {
                "type": "assert",
                "label": "reinf_outpost_with_2_tank_hunters",
                "cashEquals": 5000,
                "localTemplateCountEquals": {
                    "Tank_ChinaVehicleListeningOutpost": 1,
                    "Tank_ChinaInfantryTankHunter": 2,
                },
            },
        ],
        max_frames=180,
    )
    rp_chem = b.make_reinforcement_policy({"reinforcement.Chem_GLATankMarauder": 1})
    reinf_sci_locked = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="04b_reinforcements_science_withheld",
        description="f=30 reinforcements: science-gated Marauder Tank withheld without SCIENCE_MarauderTank",
        map_name="GC_TankGeneral",
        player_general="toxin",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-04b-c1",
            nonce="hv2-04b-c1",
            starter_generals=[2, 3, 6],
            promotion_mode="shuffled",
            reinforcement_policy=rp_chem,
            money_policy=b.default_money_policy(initial_cash=5000, rewards_enabled=False),
            received_items=[
                {"sequence": 1, "kind": "unlock_group", "groupId": "Shared_WarFactoriesArmsDealers"},
                {"sequence": 2, "kind": "unlock_group", "groupId": "Shared_Tanks"},
                {"sequence": 3, "kind": "grant_reinforcement", "groupId": "reinforcement.Chem_GLATankMarauder", "apItemId": 270160619},
            ],
        ),
        actions=[
            {"type": "fast_forward", "frames": 60},
            {"type": "assert", "label": "reinf_marauder_withheld", "cashEquals": 5000, "localTemplateCountEquals": {"Chem_GLATankMarauder": 0}},
        ],
        max_frames=180,
    )
    reinf_sci_granted = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="04b_reinforcements_science_granted",
        description="f=30 reinforcements: science-gated Marauder Tank spawns at $0 when SCIENCE_MarauderTank owned",
        map_name="GC_TankGeneral",
        player_general="toxin",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-04b-c2",
            nonce="hv2-04b-c2",
            starter_generals=[2, 3, 6],
            promotion_mode="shuffled",
            reinforcement_policy=rp_chem,
            money_policy=b.default_money_policy(initial_cash=5000, rewards_enabled=False),
            received_items=[
                {"sequence": 1, "kind": "unlock_group", "groupId": "Shared_WarFactoriesArmsDealers"},
                {"sequence": 2, "kind": "unlock_group", "groupId": "Shared_Tanks"},
                {"sequence": 3, "kind": "grant_promotion", "groupId": "toxin:SCIENCE_MarauderTank", "apItemId": 270100204},
                {"sequence": 4, "kind": "grant_reinforcement", "groupId": "reinforcement.Chem_GLATankMarauder", "apItemId": 270160619},
            ],
        ),
        actions=[
            {"type": "fast_forward", "frames": 60},
            {"type": "assert", "label": "reinf_marauder_spawned", "cashEquals": 5000, "localTemplateCountEquals": {"Chem_GLATankMarauder": 1}},
        ],
        max_frames=180,
    )
    reinf_all = [reinf_locked, reinf_outpost, reinf_sci_locked, reinf_sci_granted]
    record(
        "04b_reinforcements_f30",
        "D4: Promotions & f=30 Reinforcements",
        all(r["passed"] for r in reinf_all),
        "Unlocked spawned at $0, locked Gattling withheld, science-gated Marauder withheld/spawned, passenger-gated Outpost withheld/spawned(+2 TankHunter)",
        {"runs": reinf_all, "observedTopLevelWindows": max(r["observedTopLevelWindows"] for r in reinf_all)},
    )

    # =========================================================================
    # DELIVERABLE 5 — Camps, Anti-Cheese, Save/Load & Live Bridge Rollups
    # =========================================================================
    print("[SUITE-V2] Running v1 suite (8/8) ...", flush=True)
    v1_summary = fixture.run_suite(
        fixtures_dir=fixture.DEFAULT_FIXTURES_DIR,
        runtime_dir=runtime_dir,
        out_root=out_root / "v1_suite",
        timeout_sec=timeout_sec,
    )
    record(
        "05a_v1_headless_suite",
        "D5: Camps, Anti-Cheese, Save/Load & Live Bridge",
        bool(v1_summary.get("passed")) and int(v1_summary.get("passedCount", 0)) == int(v1_summary.get("scenarioCount", -1)),
        f"v1 suite: {v1_summary.get('passedCount')}/{v1_summary.get('scenarioCount')} passed",
        {
            "passedCount": v1_summary.get("passedCount"),
            "scenarioCount": v1_summary.get("scenarioCount"),
            "observedTopLevelWindows": int(v1_summary.get("maxObservedTopLevelWindows", 0)),
            "outputRoot": v1_summary.get("outputRoot"),
        },
    )

    camp_res = _run_unittest_module("scripts.tests.test_camp_anti_cheese_and_emp_headless")
    record(
        "05b_camp_anti_cheese_and_emp",
        "D5: Camps, Anti-Cheese, Save/Load & Live Bridge",
        camp_res["passed"],
        f"test_camp_anti_cheese_and_emp_headless: {camp_res['testsRun']} tests passed",
        camp_res,
    )

    print("[SUITE-V2] Running live Bridge multi-item round-trip ...", flush=True)
    rt_res = bridge_rt.run_multi_item_roundtrip()
    record(
        "05c_live_bridge_multi_item_roundtrip",
        "D5: Camps, Anti-Cheese, Save/Load & Live Bridge",
        bool(rt_res.get("passed")),
        f"Live Bridge 7-item batch + LocationChecks ack ({rt_res.get('targetLocationId')}) + engine import passed",
        rt_res,
    )

    # =========================================================================
    # DELIVERABLE 6 — Structural .wnd Static UI Audit
    # =========================================================================
    wnd_res = wnd_audit.run_wnd_static_audit()
    (out_root / "wnd-static-audit.json").write_text(json.dumps(wnd_res, indent=2) + "\n", encoding="utf-8")
    record(
        "06_wnd_static_ui_audit",
        "D6: Structural .wnd UI Audit",
        bool(wnd_res.get("passedStatic")),
        f"5/5 custom .wnd screens passed static audit (0 hard failures, {wnd_res['warningCount']} warnings, {wnd_res['phase2VisualCheckCount']} Phase 2 visual checks)",
        {
            "passedStatic": wnd_res["passedStatic"],
            "screenCount": wnd_res["screenCount"],
            "hardFailureCount": wnd_res["hardFailureCount"],
            "warningCount": wnd_res["warningCount"],
            "phase2VisualCheckCount": wnd_res["phase2VisualCheckCount"],
            "observedTopLevelWindows": 0,
        },
    )

    # =========================================================================
    # DELIVERABLE 7 — SuperHackers 8ff13aa92 M2 Cherry-Picks & Native QoL
    # =========================================================================
    qol_artifacts = b.build_foundry_v3_artifacts(
        seed_id="hv2-07a-qol",
        nonce="hv2-07a-qol",
        starter_generals=[2, 3, 6],
        money_policy=b.default_money_policy(initial_cash=5000, rewards_enabled=False),
        received_items=[],
    )
    qol_noop_actions = [
        {"type": "fast_forward", "frames": 45},
        {"type": "assert", "label": "qol_engine_alive", "cashEquals": 5000},
    ]
    qol_ini_opts = (
        "BorderlessWindow = yes\n"
        "DisableZoomLimit = yes\n"
        "MaxCameraHeight = 1400\n"
        "PlayAudioInBackground = yes\n"
        "RenderFpsFontSize = 8\n"
    )
    qol_ini_run = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="07a_qol_options_ini",
        description="Native QoL runtime state from Options.ini (headless forces background audio off)",
        map_name="GC_TankGeneral",
        player_general="superweapon",
        artifacts=qol_artifacts,
        actions=qol_noop_actions,
        max_frames=120,
        options_ini_text=qol_ini_opts,
    )
    qol_cli_run = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="07a_qol_cli_precedence",
        description="Native QoL CLI precedence over Options.ini (-maxCameraHeight 1800 -noAudioInBackground)",
        map_name="GC_TankGeneral",
        player_general="superweapon",
        artifacts=qol_artifacts,
        actions=qol_noop_actions,
        max_frames=120,
        options_ini_text=qol_ini_opts,
        extra_args=["-maxCameraHeight", "1800", "-noAudioInBackground"],
    )
    qol_clamp_run = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="07a_qol_clamp_upper",
        description="Native QoL MaxCameraHeight upper bound clamping (-maxCameraHeight 9999 -> 5000)",
        map_name="GC_TankGeneral",
        player_general="superweapon",
        artifacts=qol_artifacts,
        actions=qol_noop_actions,
        max_frames=120,
        extra_args=["-maxCameraHeight", "9999"],
    )
    qol_invalid_run = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="07a_qol_invalid_rejected",
        description="Native QoL invalid MaxCameraHeight inputs (nan, invalid, -50) safely rejected",
        map_name="GC_TankGeneral",
        player_general="superweapon",
        artifacts=qol_artifacts,
        actions=qol_noop_actions,
        max_frames=120,
        options_ini_text="MaxCameraHeight = nan\n",
        extra_args=["-maxCameraHeight", "invalid", "-maxCameraHeight", "-50"],
    )

    q_ini = qol_ini_run["qolTelemetry"]
    q_cli = qol_cli_run["qolTelemetry"]
    q_clamp = qol_clamp_run["qolTelemetry"]
    q_inv = qol_invalid_run["qolTelemetry"]
    qol_runtime_checks = {
        "iniLoadedBorderless": q_ini.get("borderlessWindow") is True,
        "iniLoadedDisableZoomLimit": q_ini.get("disableZoomLimit") is True,
        "iniLoadedMaxCameraHeight1400": abs(float(q_ini.get("maxCameraHeight", 0.0)) - 1400.0) < 0.5,
        "headlessForcedBgAudioFalse": q_ini.get("playAudioInBackground") is False,
        "winCursorsDefaultTrue": q_ini.get("winCursors") is True,
        "cliPrecedenceMaxCameraHeight1800": abs(float(q_cli.get("maxCameraHeight", 0.0)) - 1800.0) < 0.5,
        "cliPrecedenceAudioOverrideOff": q_cli.get("playAudioInBackgroundOverride") == 0,
        "clampUpperBound5000": abs(float(q_clamp.get("maxCameraHeight", 0.0)) - 5000.0) < 0.5,
        "invalidMaxCameraHeightSafeDefault": (
            float(q_inv.get("minCameraHeight", 100.0)) <= float(q_inv.get("maxCameraHeight", 0.0)) <= 5000.0
            and float(q_inv.get("maxCameraHeight", 0.0)) > 0.0
        ),
    }
    qol_runs = [qol_ini_run, qol_cli_run, qol_clamp_run, qol_invalid_run]
    qol_runtime_ok = all(r["passed"] for r in qol_runs) and all(qol_runtime_checks.values())
    record(
        "07a_qol_runtime_options_and_precedence",
        "D7: SuperHackers 8ff13aa92 M2 & Native QoL",
        qol_runtime_ok,
        (
            f"Live engine QoL telemetry verified: Options.ini (Borderless={q_ini.get('borderlessWindow')}, "
            f"DisableZoom={q_ini.get('disableZoomLimit')}, MaxH={q_ini.get('maxCameraHeight')}, "
            f"HeadlessBgAudio={q_ini.get('playAudioInBackground')}), CLI override MaxH={q_cli.get('maxCameraHeight')}, "
            f"clamp 9999->{q_clamp.get('maxCameraHeight')}, invalid->safe {q_inv.get('maxCameraHeight')}"
        ),
        {
            "checks": qol_runtime_checks,
            "runs": qol_runs,
            "observedTopLevelWindows": max(r["observedTopLevelWindows"] for r in qol_runs),
        },
    )

    m2_artifacts = b.build_foundry_v3_artifacts(
        seed_id="hv2-07b-m2",
        nonce="hv2-07b-m2",
        starter_generals=[2, 3, 6],
        money_policy=b.default_money_policy(initial_cash=5000, rewards_enabled=False),
        received_items=[],
    )
    m2_run = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="07b_m2_cherry_picks_runtime",
        description="Live headless engine verification of M2 cherry-picks #3780 (attack priority save/load), #3820 (PDL ignores dead units), and #3823 (docking ignores mines)",
        map_name="GC_TankGeneral",
        player_general="superweapon",
        artifacts=m2_artifacts,
        actions=[
            {"type": "fast_forward", "frames": 45},
            # 1) #3780 — AIUpdateInterface attack priority info survives full save/load
            {
                "type": "spawn_unit",
                "template": "SupW_AmericaInfantryRanger",
                "owner": "local",
                "tag": "prio_unit",
                "pos": {"anchor": "local_cc", "dx": 100, "dy": 0},
            },
            {
                "type": "command",
                "verb": "set_attack_priority",
                "tag": "prio_unit",
                "priorityName": "APFixturePriorityTest",
                "priorityTemplate": "Tank_ChinaTankBattlemaster",
                "priorityValue": 50,
            },
            {
                "type": "assert",
                "label": "m2_3780_priority_before_save",
                "tagAttackPriorityEquals": {"tag": "prio_unit", "name": "APFixturePriorityTest"},
            },
            {"type": "save_load", "filename": "APFixtureM2Priority.sav"},
            {
                "type": "assert",
                "label": "m2_3780_priority_restored_after_load",
                "tagAttackPriorityEquals": {"tag": "prio_unit", "name": "APFixturePriorityTest"},
            },
            # 2) #3820 — PointDefenseLaserUpdate targets live infantry, then ignores it once dead
            {
                "type": "spawn_unit",
                "template": "AmericaTankPaladin",
                "owner": "local",
                "tag": "pdl_paladin",
                "pos": {"anchor": "local_cc", "dx": 180, "dy": 80},
            },
            {
                "type": "spawn_unit",
                "template": "ChinaInfantryRedguard",
                "owner": "enemy",
                "tag": "pdl_target",
                "pos": {"anchor": "local_cc", "dx": 225, "dy": 80},
            },
            {"type": "fast_forward", "frames": 2},
            {
                "type": "assert",
                "label": "m2_3820_pdl_targets_live_infantry",
                "pdlIgnoresDeadTarget": {
                    "pdlTag": "pdl_paladin",
                    "targetTag": "pdl_target",
                    "expectTargeted": True,
                    "requireTargetDead": False,
                },
            },
            {
                "type": "command",
                "verb": "kill_tag",
                "owner": "enemy",
                "tag": "pdl_target",
            },
            {
                "type": "assert",
                "label": "m2_3820_pdl_ignores_dead_infantry",
                "pdlIgnoresDeadTarget": {
                    "pdlTag": "pdl_paladin",
                    "targetTag": "pdl_target",
                    "expectTargeted": False,
                    "requireTargetDead": True,
                },
            },
            # 3) #3823 — Units ignore KINDOF_MINE when computing docking approach positions
            {
                "type": "spawn_unit",
                "template": "Tank_ChinaSupplyCenter",
                "owner": "local",
                "tag": "dock_center",
                "pos": {"anchor": "local_cc", "dx": 0, "dy": 160},
            },
            {
                "type": "spawn_unit",
                "template": "Tank_ChinaVehicleSupplyTruck",
                "owner": "local",
                "tag": "dock_truck",
                "pos": {"anchor": "local_cc", "dx": 70, "dy": 160},
            },
            {
                "type": "spawn_unit",
                "template": "ChinaStandardMine",
                "owner": "local",
                "tag": "dock_mine",
                "pos": {"anchor": "local_cc", "dx": 115, "dy": 160},
            },
            {"type": "fast_forward", "frames": 2},
            {
                "type": "assert",
                "label": "m2_3823_dock_approach_ignores_mine",
                "dockApproachIgnoresMine": {
                    "dockTag": "dock_center",
                    "actorTag": "dock_truck",
                    "mineTag": "dock_mine",
                },
            },
        ],
        max_frames=240,
    )
    record(
        "07b_m2_cherry_picks_runtime",
        "D7: SuperHackers 8ff13aa92 M2 & Native QoL",
        m2_run["passed"],
        "Live engine verified #3780 (attack priority restored across save/load), #3820 (Paladin PDL targets live infantry then skips dead), and #3823 (KINDOF_MINE ignored during dock approach)",
        m2_run,
    )

    qol_unit_res = _run_unittest_module("scripts.tests.test_qol_options")
    record(
        "07c_qol_unit_contract_suite",
        "D7: SuperHackers 8ff13aa92 M2 & Native QoL",
        qol_unit_res["passed"],
        f"test_qol_options: {qol_unit_res['testsRun']} tests passed (borderless, zoom math, audio preservation, cursor/FPS defaults, packager flags)",
        qol_unit_res,
    )

    # =========================================================================
    # DELIVERABLE 8 — R3-R5 Dynamic Camps, Tech Buildings, Expanded Items & Persistent Filler
    # =========================================================================
    exp_pol = b.default_expanded_policy()
    fill_pol = b.default_filler_policy()

    # 08a: Extra Starting Dozer / Worker (270100409, cap +2, exact general-prefixed builder + save/load guard)
    r08a_tank = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="08a_extra_builder_tank",
        description="Extra Starting Dozer (2 copies -> +2 Tank_ChinaVehicleDozer at f>=30, save/load never duplicates)",
        map_name="GC_TankGeneral",
        player_general="tank",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-08a-tank",
            nonce="hv2-08a-tank",
            starter_generals=[0, 3, 6],
            expanded_policy=exp_pol,
            received_items=[
                {"sequence": 1, "kind": "grant_expanded", "groupId": "extra_starting_builder", "apItemId": 270100409},
                {"sequence": 2, "kind": "grant_expanded", "groupId": "extra_starting_builder", "apItemId": 270100409},
            ],
        ),
        actions=[
            {"type": "fast_forward", "frames": 45},
            {
                "type": "assert",
                "label": "tank_two_extra_dozers",
                "extraBuildersGrantedEquals": 2,
                "localTemplateCountEquals": {"Tank_ChinaVehicleDozer": 3},
            },
            {"type": "save_load", "filename": "APFixtureExtraBuilder.sav"},
            {"type": "fast_forward", "frames": 30},
            {
                "type": "assert",
                "label": "tank_no_duplicate_after_save_load",
                "localTemplateCountEquals": {"Tank_ChinaVehicleDozer": 3},
            },
        ],
        max_frames=240,
    )
    r08a_gla = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="08a_extra_builder_gla_cap",
        description="Extra Starting Worker (3 copies capped at +2 -> Chem_GLAInfantryWorker)",
        map_name="GC_TankGeneral",
        player_general="toxin",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-08a-gla",
            nonce="hv2-08a-gla",
            starter_generals=[0, 3, 6],
            expanded_policy=exp_pol,
            received_items=[
                {"sequence": i, "kind": "grant_expanded", "groupId": "extra_starting_builder", "apItemId": 270100409}
                for i in (1, 2, 3)
            ],
        ),
        actions=[
            {"type": "fast_forward", "frames": 45},
            {
                "type": "assert",
                "label": "gla_capped_at_plus_two_workers",
                "extraBuildersGrantedEquals": 2,
                "localTemplateCountEquals": {"Chem_GLAInfantryWorker": 3},
            },
        ],
        max_frames=180,
    )
    record(
        "08a_extra_starting_builder",
        "D8: R3-R5 Expanded Items, Filler, Tech & Camps",
        r08a_tank["passed"] and r08a_gla["passed"],
        "Extra Starting Dozer / Worker (+2 cap, exact Tank_ChinaVehicleDozer & Chem_GLAInfantryWorker, save/load idempotent)",
        {"tank": r08a_tank, "gla": r08a_gla, "observedTopLevelWindows": max(r08a_tank["observedTopLevelWindows"], r08a_gla["observedTopLevelWindows"])},
    )

    # 08b: Secondary Income Boost (270100410, +30% on Oil Derrick, Black Market, Hacker, SupplyDropZoneCrate; AI excluded)
    r08b_runs = {}
    for label, copies, expected_pct, want_crate, want_bm, want_oil, want_hacker in (
        ("control", 0, 0, 250, 100, 200, 25),
        ("boost30", 3, 30, 325, 130, 260, 32),
    ):
        items = [
            {"sequence": i, "kind": "grant_expanded", "groupId": "secondary_income_boost", "apItemId": 270100410}
            for i in range(1, copies + 1)
        ]
        r08b_runs[label] = _run_case(
            work_dir=work_dir,
            runtime_dir=runtime_dir,
            timeout_sec=timeout_sec,
            scenario_id=f"08b_secondary_income_{label}",
            description=f"Secondary Income Boost ({label}, +{expected_pct}%) across SupplyDropZoneCrate, Black Market, Oil Derrick, Hacker",
            map_name="GC_TankGeneral",
            player_general="superweapon",
            artifacts=b.build_foundry_v3_artifacts(
                seed_id=f"hv2-08b-{label}",
                nonce=f"hv2-08b-{label}",
                starter_generals=[2, 3, 6],
                expanded_policy=exp_pol,
                money_policy=b.default_money_policy(initial_cash=5000, rewards_enabled=False),
                received_items=items,
            ),
            actions=[
                {"type": "fast_forward", "frames": 15},
                {"type": "assert", "label": f"sec_pct_{label}", "secondaryIncomeBoostPctEquals": expected_pct},
                # 1) SupplyDropZoneCrate (MoneyCrateCollide: $250 -> $325)
                {"type": "record_snapshot", "name": "pre_crate"},
                {"type": "spawn_unit", "template": "SupplyDropZoneCrate", "owner": "neutral", "pos": {"anchor": "local_cc", "dx": 0, "dy": 0}},
                {"type": "fast_forward", "frames": 10},
                {"type": "assert", "label": f"crate_delta_{want_crate}", "cashRef": "pre_crate", "cashDeltaEquals": want_crate},
                # 2) Black Market (AutoDepositUpdate: $20/60f * 5 ticks = $100 -> $130 in 310f)
                {"type": "spawn_unit", "template": "Chem_GLABlackMarket", "owner": "local", "tag": "bm", "pos": {"anchor": "local_cc", "dx": 140, "dy": 0}},
                {"type": "record_snapshot", "name": "pre_bm"},
                {"type": "fast_forward", "frames": 305},
                {"type": "assert", "label": f"bm_delta_{want_bm}", "cashRef": "pre_bm", "cashDeltaEquals": want_bm},
                {"type": "command", "verb": "kill_tag", "owner": "local", "tag": "bm"},
                # 3) Oil Derrick (AutoDepositUpdate: $200/360f = $200 -> $260 in 370f)
                {"type": "spawn_unit", "template": "TechOilDerrick", "owner": "local", "tag": "oil", "pos": {"anchor": "local_cc", "dx": -140, "dy": 0}},
                {"type": "record_snapshot", "name": "pre_oil"},
                {"type": "fast_forward", "frames": 370},
                {"type": "assert", "label": f"oil_delta_{want_oil}", "cashRef": "pre_oil", "cashDeltaEquals": want_oil},
                {"type": "command", "verb": "kill_tag", "owner": "local", "tag": "oil"},
                # 4) Hacker (HackInternetAIUpdate: 5 cash ticks * $5 = $25 -> $32 with +30% & carry in 470f)
                {"type": "spawn_unit", "template": "Tank_ChinaInfantryHacker", "owner": "local", "tag": "hk", "pos": {"anchor": "local_cc", "dx": 0, "dy": 140}},
                {"type": "command", "verb": "hack_internet", "owner": "local", "tag": "hk"},
                {"type": "record_snapshot", "name": "pre_hk"},
                {"type": "fast_forward", "frames": 470},
                {"type": "assert", "label": f"hacker_delta_{want_hacker}", "cashRef": "pre_hk", "cashDeltaEquals": want_hacker},
                {"type": "command", "verb": "kill_tag", "owner": "local", "tag": "hk"},
                # 5) AI/enemy negative control: enemy-owned secondary income structures never trigger local boost/bleed
                {"type": "spawn_unit", "template": "TechOilDerrick", "owner": "enemy", "tag": "enemy_oil", "pos": {"anchor": "local_cc", "dx": -260, "dy": -120}},
                {"type": "spawn_unit", "template": "Chem_GLABlackMarket", "owner": "enemy", "tag": "enemy_bm", "pos": {"anchor": "local_cc", "dx": -260, "dy": 120}},
                {"type": "record_snapshot", "name": "pre_enemy_sec"},
                {"type": "fast_forward", "frames": 370},
                {"type": "assert", "label": "enemy_secondary_zero_local_bleed", "cashRef": "pre_enemy_sec", "cashDeltaEquals": 0},
            ],
            max_frames=1900,
        )
    arch_state_cpp = (REPO_ROOT / "GeneralsMD" / "Code" / "GameEngine" / "Source" / "GameLogic" / "ArchipelagoState.cpp").read_text(encoding="utf-8", errors="ignore")
    local_player_gate_ok = "player != ThePlayerList->getLocalPlayer()" in arch_state_cpp and "if (!expandedRewardsReady(player))" in arch_state_cpp
    record(
        "08b_secondary_income_boost",
        "D8: R3-R5 Expanded Items, Filler, Tech & Camps",
        r08b_runs["control"]["passed"] and r08b_runs["boost30"]["passed"] and local_player_gate_ok,
        "Secondary Income Boost (+30%) exact deltas verified (Crate $250->$325, BM $100->$130, Oil $200->$260, Hacker $25->$32) + AI/enemy negative control (0% boost/bleed)",
        {"runs": r08b_runs, "localPlayerGateVerified": local_player_gate_ok, "observedTopLevelWindows": max(r08b_runs["control"]["observedTopLevelWindows"], r08b_runs["boost30"]["observedTopLevelWindows"])},
    )

    # 08c: Superweapon & General Power Cooldown Reduction (270100411, 4 copies -> -20%: 7200f -> 5760f)
    r08c_ctrl = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="08c_cooldown_reduction_control",
        description="Cooldown Reduction control (0% -> SuperweaponParticleUplinkCannon reload = 7200f)",
        map_name="GC_TankGeneral",
        player_general="superweapon",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-08c-ctrl",
            nonce="hv2-08c-ctrl",
            starter_generals=[2, 3, 6],
            expanded_policy=exp_pol,
            received_items=[],
        ),
        actions=[
            {"type": "fast_forward", "frames": 30},
            {
                "type": "assert",
                "label": "cooldown_0pct_7200f",
                "cooldownReductionPctEquals": 0,
                "specialPowerReloadFramesEquals": {"specialPower": "SuperweaponParticleUplinkCannon", "expectedFrames": 7200},
            },
            {"type": "command", "verb": "start_power_recharge", "specialPower": "SpecialPowerSpySatellite"},
            {"type": "command", "verb": "start_power_recharge", "specialPower": "SuperweaponCrateDrop"},
            {"type": "fast_forward", "frames": 30},
            {
                "type": "assert",
                "label": "spy_sat_recharging_0pct",
                "specialPowerModuleState": {
                    "specialPower": "SpecialPowerSpySatellite",
                    "isReady": False,
                    "minReadyFrame": 1825,
                    "maxReadyFrame": 1850,
                    "minPercentReady": 0.0,
                    "maxPercentReady": 0.05,
                },
            },
            {
                "type": "assert",
                "label": "crate_drop_recharging_0pct",
                "specialPowerModuleState": {
                    "specialPower": "SuperweaponCrateDrop",
                    "isReady": False,
                    "minReadyFrame": 18025,
                    "maxReadyFrame": 18050,
                    "minPercentReady": 0.0,
                    "maxPercentReady": 0.01,
                },
            },
        ],
        max_frames=180,
    )
    r08c_red = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="08c_cooldown_reduction_20pct",
        description="Cooldown Reduction (4 copies -> -20% -> SuperweaponParticleUplinkCannon reload = 5760f)",
        map_name="GC_TankGeneral",
        player_general="superweapon",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-08c-red",
            nonce="hv2-08c-red",
            starter_generals=[2, 3, 6],
            expanded_policy=exp_pol,
            received_items=[
                {"sequence": i, "kind": "grant_expanded", "groupId": "cooldown_reduction", "apItemId": 270100411}
                for i in (1, 2, 3, 4)
            ],
        ),
        actions=[
            {"type": "fast_forward", "frames": 30},
            {
                "type": "assert",
                "label": "cooldown_20pct_5760f",
                "cooldownReductionPctEquals": 20,
                "specialPowerReloadFramesEquals": {"specialPower": "SuperweaponParticleUplinkCannon", "expectedFrames": 5760},
            },
            {"type": "command", "verb": "start_power_recharge", "specialPower": "SpecialPowerSpySatellite"},
            {"type": "command", "verb": "start_power_recharge", "specialPower": "SuperweaponCrateDrop"},
            {"type": "fast_forward", "frames": 30},
            {
                "type": "assert",
                "label": "spy_sat_recharging_20pct",
                "specialPowerModuleState": {
                    "specialPower": "SpecialPowerSpySatellite",
                    "isReady": False,
                    "minReadyFrame": 1465,
                    "maxReadyFrame": 1490,
                    "minPercentReady": 0.0,
                    "maxPercentReady": 0.05,
                },
            },
            {
                "type": "assert",
                "label": "crate_drop_recharging_20pct",
                "specialPowerModuleState": {
                    "specialPower": "SuperweaponCrateDrop",
                    "isReady": False,
                    "minReadyFrame": 14425,
                    "maxReadyFrame": 14450,
                    "minPercentReady": 0.0,
                    "maxPercentReady": 0.01,
                },
            },
        ],
        max_frames=180,
    )
    r08c_mid = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="08c_cooldown_reduction_mid_recharge",
        description="Cooldown Reduction applied mid-recharge preserves SpecialPowerModule::getPercentReady() >= 0.0f",
        map_name="GC_TankGeneral",
        player_general="superweapon",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-08c-mid",
            nonce="hv2-08c-mid",
            starter_generals=[2, 3, 6],
            expanded_policy=exp_pol,
            received_items=[],
        ),
        actions=[
            {"type": "fast_forward", "frames": 30},
            {"type": "command", "verb": "start_power_recharge", "specialPower": "SpecialPowerSpySatellite"},
            {"type": "fast_forward", "frames": 60},
            {
                "type": "bridge_inject",
                "pollImmediately": True,
                "addReceivedItems": [
                    {"sequence": i, "kind": "grant_expanded", "groupId": "cooldown_reduction", "apItemId": 270100411}
                    for i in (1, 2, 3, 4)
                ],
            },
            {"type": "fast_forward", "untilBridgeSequenceAtLeast": 4, "maxFrames": 240},
            {"type": "fast_forward", "frames": 5},
            {
                "type": "assert",
                "label": "mid_recharge_percent_ready_non_negative",
                "cooldownReductionPctEquals": 20,
                "specialPowerReloadFramesEquals": {"specialPower": "SuperweaponParticleUplinkCannon", "expectedFrames": 5760},
                "specialPowerModuleState": {
                    "specialPower": "SpecialPowerSpySatellite",
                    "minPercentReady": 0.0,
                    "maxPercentReady": 1.0,
                },
            },
        ],
        max_frames=420,
    )

    def _extract_power_ready_frames(run_dict: dict[str, Any]) -> dict[str, int]:
        rr_path = Path(run_dict["outputDir"]) / "runner-receipt.json"
        if not rr_path.is_file():
            return {}
        rr = json.loads(rr_path.read_text(encoding="utf-8"))
        timers = (rr.get("summary") or {}).get("telemetry", {}).get("specialPowerTimers") or []
        out: dict[str, int] = {}
        for t in timers:
            p = str(t.get("power") or "")
            rf = int(t.get("readyFrame", 0))
            if p and rf > 0:
                out[p] = rf
        return out

    ctrl_rf = _extract_power_ready_frames(r08c_ctrl)
    red_rf = _extract_power_ready_frames(r08c_red)
    spy_delta = ctrl_rf.get("SpecialPowerSpySatellite", 0) - red_rf.get("SpecialPowerSpySatellite", 0)
    crate_delta = ctrl_rf.get("SuperweaponCrateDrop", 0) - red_rf.get("SuperweaponCrateDrop", 0)
    ready_frame_deltas_ok = (350 <= spy_delta <= 370) and (3590 <= crate_delta <= 3610)

    mid_rr = json.loads((Path(r08c_mid["outputDir"]) / "runner-receipt.json").read_text(encoding="utf-8"))
    mid_timers = (mid_rr.get("summary") or {}).get("telemetry", {}).get("specialPowerTimers") or []
    spy_timers = [t for t in mid_timers if t.get("power") == "SpecialPowerSpySatellite"]
    timers_ok = (
        ready_frame_deltas_ok
        and bool(spy_timers)
        and all(0.0 <= float(t.get("percentReady", -1.0)) <= 1.0 and int(t.get("readyFrame", 0)) > 0 for t in spy_timers)
    )
    record(
        "08c_cooldown_reduction",
        "D8: R3-R5 Expanded Items, Filler, Tech & Camps",
        r08c_ctrl["passed"] and r08c_red["passed"] and r08c_mid["passed"] and timers_ok,
        (
            f"Cooldown Reduction (-20% cap): reload 7200f->5760f + readyFrame deltas verified "
            f"(SpySat -{spy_delta}f, CrateDrop -{crate_delta}f) + mid-recharge percentReady >= 0.0f"
        ),
        {
            "control": r08c_ctrl,
            "reduced20": r08c_red,
            "midRecharge": r08c_mid,
            "controlReadyFrames": ctrl_rf,
            "reduced20ReadyFrames": red_rf,
            "spySatelliteReadyFrameDelta": spy_delta,
            "crateDropReadyFrameDelta": crate_delta,
            "specialPowerTimersSample": spy_timers,
            "observedTopLevelWindows": max(
                r08c_ctrl["observedTopLevelWindows"],
                r08c_red["observedTopLevelWindows"],
                r08c_mid["observedTopLevelWindows"],
            ),
        },
    )

    # 08d: Persistent Repeatable Filler (Supply Drop Cash Crate +$125 & General Experience Crate +200 XP)
    # Run Mission 1 (initial 1+1 + mid-match bridge_inject 1+1) -> Mission 2 restart on SAME user_data_dir!
    filler_udir = work_dir / "08d_persistent_filler_udir"
    if filler_udir.exists():
        import shutil as _shutil
        _shutil.rmtree(filler_udir)
    (filler_udir / "Save").mkdir(parents=True, exist_ok=True)
    (filler_udir / "Archipelago").mkdir(parents=True, exist_ok=True)

    filler_m1_items = [
        {"sequence": 1, "kind": "grant_filler", "groupId": "cash_crate", "apItemId": 270100412},
        {"sequence": 2, "kind": "grant_filler", "groupId": "xp_crate", "apItemId": 270100413},
    ]
    filler_m2_items = [
        *filler_m1_items,
        {"sequence": 3, "kind": "grant_filler", "groupId": "cash_crate", "apItemId": 270100412},
        {"sequence": 4, "kind": "grant_filler", "groupId": "xp_crate", "apItemId": 270100413},
    ]
    r08d_m1 = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="08d_persistent_filler_m1",
        description="Persistent Filler M1: starting +$125/+200XP, then mid-match bridge_inject +$125/+200XP",
        map_name="GC_TankGeneral",
        player_general="superweapon",
        user_data_dir=filler_udir,
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-08d-filler",
            nonce="hv2-08d-m1",
            starter_generals=[2, 3, 6],
            filler_policy=fill_pol,
            money_policy=b.default_money_policy(initial_cash=4000, rewards_enabled=False),
            received_items=filler_m1_items,
        ),
        actions=[
            {"type": "fast_forward", "frames": 45},
            {"type": "assert", "label": "filler_m1_start", "cashEquals": 4125, "skillPointsEquals": 201},
            {
                "type": "bridge_inject",
                "pollImmediately": False,
                "addReceivedItems": filler_m2_items[2:],
            },
            {"type": "fast_forward", "untilBridgeSequenceAtLeast": 4, "maxFrames": 240},
            {"type": "fast_forward", "frames": 5},
            {"type": "assert", "label": "filler_m1_midmatch", "cashEquals": 4250, "skillPointsEquals": 402},
        ],
        max_frames=360,
    )
    r08d_m2 = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="08d_persistent_filler_m2_restart",
        description="Persistent Filler M2 restart: preserves 2x Cash Crate ($4250) + 2x XP Crate (402 XP via ZH REAL_TO_INT_CEIL) across fresh mission start",
        map_name="GC_TankGeneral",
        player_general="superweapon",
        user_data_dir=filler_udir,
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-08d-filler",
            nonce="hv2-08d-m2",
            starter_generals=[2, 3, 6],
            filler_policy=fill_pol,
            money_policy=b.default_money_policy(initial_cash=4000, rewards_enabled=False),
            received_items=filler_m2_items,
        ),
        actions=[
            {"type": "fast_forward", "frames": 45},
            {"type": "assert", "label": "filler_m2_restarted_persisted", "cashEquals": 4250, "skillPointsEquals": 402},
        ],
        max_frames=180,
    )
    record(
        "08d_persistent_filler_crates",
        "D8: R3-R5 Expanded Items, Filler, Tech & Camps",
        r08d_m1["passed"] and r08d_m2["passed"],
        "Cash Crate (+$125) & XP Crate (+200 XP) verified at start, mid-match immediate once, and persisted across fresh mission restart",
        {"m1": r08d_m1, "m2": r08d_m2, "observedTopLevelWindows": max(r08d_m1["observedTopLevelWindows"], r08d_m2["observedTopLevelWindows"])},
    )

    # 08e: per_camp clear check + mid-mission save/load persistence
    _, prof_obj = fixture._load_compiled_foundry_combat_profile()
    easy_sc = prof_obj["scaling"]["gameDifficulty"]["medium"]["easy"]
    w_imp = b._import_worlds()
    custom_per_camp_tank = [
        {
            "clusterKey": "c00",
            "label": "tank_c00_per_camp",
            "tier": "easy",
            "clusterClass": "anti_rifle_infantry",
            "primaryRequirement": "anti_rifle_infantry",
            "requiredWeaknesses": ["anti_rifle_infantry"],
            "yellowRequirement": None,
            "requiredMissionGate": "none",
            "center": {"x": 2000.0, "y": 1500.0, "radius": 120.0},
            "defendRadius": 300.0,
            "maxChaseRadius": 450.0,
            "tierScaling": dict(easy_sc),
            "units": [
                {
                    "unitKey": f"u{ui:02d}",
                    "rootId": f"c00.u{ui:02d}",
                    "runtimeKey": w_imp["cluster_runtime_key"]("tank", 0, ui),
                    "apLocationId": w_imp["cluster_unit_location_id"]("tank", 0, ui),
                    "defenderTemplate": "ChinaInfantryRedguard",
                    "displayName": "ChinaInfantryRedguard",
                    "upgrades": [],
                    "weaponSetFlags": [],
                }
                for ui in (1, 2)
            ],
        }
    ]
    r08e = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="08e_per_camp_save_load",
        description="per_camp clear check: partial kill + save/load + remaining kill emits cluster.tank.c00.clear",
        map_name="GC_TankGeneral",
        player_general="air_force",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-08e-percamp",
            nonce="hv2-08e",
            starter_generals=[0, 3, 6],
            camp_check_granularity="per_camp",
            custom_clusters_by_map={"tank": custom_per_camp_tank},
        ),
        actions=[
            {"type": "fast_forward", "frames": 30},
            {"type": "spawn_unit", "template": "ChinaTankOverlord", "owner": "local", "count": 4, "veterancy": 3, "pos": {"anchorCheckId": "cluster.tank.c00.u01", "dx": -120, "dy": 0}},
            {"type": "command", "verb": "force_attack", "combatOnly": True, "targetCheckId": "cluster.tank.c00.u01"},
            {"type": "fast_forward", "frames": 240},
            {"type": "assert", "label": "partial_kill_not_clear", "checkNotComplete": "cluster.tank.c00.clear"},
            {"type": "save_load", "filename": "APFixturePerCamp.sav"},
            {"type": "command", "verb": "force_attack", "combatOnly": True, "targetCheckId": "cluster.tank.c00.u02", "allowMissingTarget": True},
            {"type": "fast_forward", "untilCheckComplete": "cluster.tank.c00.clear", "maxFrames": 600},
            {"type": "assert", "label": "full_clear_recorded", "checkComplete": "cluster.tank.c00.clear", "outboundHasCheck": "cluster.tank.c00.clear"},
        ],
        max_frames=1200,
    )
    r08e_collateral = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="08e_per_camp_engaged_collateral",
        description="per_camp active-engagement regression: killing u01 then unattributed kill_tag on u02 still completes cluster.tank.c00.clear",
        map_name="GC_TankGeneral",
        player_general="air_force",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-08e-collat",
            nonce="hv2-08e-col",
            starter_generals=[0, 3, 6],
            camp_check_granularity="per_camp",
            custom_clusters_by_map={"tank": custom_per_camp_tank},
        ),
        actions=[
            {"type": "fast_forward", "frames": 30},
            {"type": "spawn_unit", "template": "ChinaTankOverlord", "owner": "local", "count": 4, "veterancy": 3, "pos": {"anchorCheckId": "cluster.tank.c00.u01", "dx": -120, "dy": 0}},
            {"type": "command", "verb": "force_attack", "combatOnly": True, "targetCheckId": "cluster.tank.c00.u01"},
            {"type": "fast_forward", "frames": 240},
            {"type": "assert", "label": "partial_kill_not_clear", "checkNotComplete": "cluster.tank.c00.clear"},
            {"type": "command", "verb": "kill_tag", "owner": "enemy", "actorCheckId": "cluster.tank.c00.u02", "allowMissingTarget": True},
            {"type": "fast_forward", "untilCheckComplete": "cluster.tank.c00.clear", "maxFrames": 180},
            {"type": "assert", "label": "engaged_collateral_clears_camp", "checkComplete": "cluster.tank.c00.clear", "outboundHasCheck": "cluster.tank.c00.clear"},
        ],
        max_frames=600,
    )
    r08e_unengaged = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="08e_per_camp_unengaged_negative",
        description="per_camp negative control: unengaged unattributed kill_tag on u02 is not credited before local engagement",
        map_name="GC_TankGeneral",
        player_general="air_force",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-08e-uneng",
            nonce="hv2-08e-un",
            starter_generals=[0, 3, 6],
            camp_check_granularity="per_camp",
            custom_clusters_by_map={"tank": custom_per_camp_tank},
        ),
        actions=[
            {"type": "fast_forward", "frames": 30},
            {"type": "command", "verb": "kill_tag", "owner": "enemy", "actorCheckId": "cluster.tank.c00.u02"},
            {"type": "fast_forward", "frames": 15},
            {"type": "spawn_unit", "template": "ChinaTankOverlord", "owner": "local", "count": 4, "veterancy": 3, "pos": {"anchorCheckId": "cluster.tank.c00.u01", "dx": -120, "dy": 0}},
            {"type": "command", "verb": "force_attack", "combatOnly": True, "targetCheckId": "cluster.tank.c00.u01"},
            {"type": "fast_forward", "frames": 240},
            {"type": "assert", "label": "unengaged_kill_not_credited", "checkNotComplete": "cluster.tank.c00.clear"},
        ],
        max_frames=600,
    )
    r08e_runs = [r08e, r08e_collateral, r08e_unengaged]
    record(
        "08e_per_camp_and_save_load",
        "D8: R3-R5 Expanded Items, Filler, Tech & Camps",
        all(r["passed"] for r in r08e_runs),
        "per_camp clear check deferred on partial kill, preserved across mid-mission save/load, completed on engaged collateral death, and denied on unengaged negative control",
        {"runs": r08e_runs, "observedTopLevelWindows": max(r["observedTopLevelWindows"] for r in r08e_runs)},
    )

    # 08f: pair_specific_camps + medals_required_for_boss (4 medals -> Boss victory!)
    r08f = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="08f_pair_specific_camps_and_boss4",
        description="pair_specific_camps emits cluster.tank.gair_force.c00.clear & medalsRequiredForBoss=4",
        map_name="GC_TankGeneral",
        player_general="air_force",
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-08f-pair",
            nonce="hv2-08f",
            starter_generals=[0, 3, 6],
            medals_required_for_boss=4,
            camp_check_granularity="per_camp",
            pair_specific_camps=True,
            custom_clusters_by_map={"tank": custom_per_camp_tank},
            received_medals=["air_force", "laser", "superweapon", "tank"],
        ),
        actions=[
            {"type": "fast_forward", "frames": 30},
            {"type": "spawn_unit", "template": "ChinaTankOverlord", "owner": "local", "count": 4, "veterancy": 3, "pos": {"anchorCheckId": "cluster.tank.gair_force.c00.u01", "dx": -120, "dy": 0}},
            {"type": "command", "verb": "force_attack", "combatOnly": True, "targetCheckId": "cluster.tank.gair_force.c00.u01"},
            {"type": "command", "verb": "force_attack", "combatOnly": True, "targetCheckId": "cluster.tank.gair_force.c00.u02", "allowMissingTarget": True},
            {"type": "fast_forward", "untilCheckComplete": "cluster.tank.gair_force.c00.clear", "maxFrames": 600},
            {
                "type": "assert",
                "label": "pair_camp_clear_isolated",
                "checkComplete": "cluster.tank.gair_force.c00.clear",
                "checkNotComplete": ["cluster.tank.c00.clear", "cluster.tank.gtoxin.c00.clear"],
                "outboundHasCheck": "cluster.tank.gair_force.c00.clear",
            },
        ],
        max_frames=900,
    )
    r08f_denied = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="08f_boss_denied_3_medals",
        description="Boss negative control: denied admission when medalsRequiredForBoss=4 and only 3 medals owned",
        map_name="GC_ChinaBoss",
        player_general="air_force",
        allow_trigger_victory=True,
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-08f-boss-denied",
            nonce="hv2-08f-boss3",
            starter_generals=[0, 3, 6],
            medals_required_for_boss=4,
            received_medals=["air_force", "laser", "superweapon"],
        ),
        actions=[
            {"type": "fast_forward", "frames": 15},
            {"type": "trigger_victory", "quick": True},
            {"type": "fast_forward", "untilVictory": True, "maxFrames": 180},
            {"type": "assert", "label": "boss_3_medals_unexpected", "isVictorious": True},
        ],
        max_frames=300,
    )
    r08f_admitted = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="08f_boss_admitted_4_medals",
        description="Boss admission granted at 4/4 medals when medalsRequiredForBoss=4",
        map_name="GC_ChinaBoss",
        player_general="air_force",
        allow_trigger_victory=True,
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-08f-boss-admitted",
            nonce="hv2-08f-boss4",
            starter_generals=[0, 3, 6],
            medals_required_for_boss=4,
            received_medals=["air_force", "laser", "superweapon", "tank"],
        ),
        actions=[
            {"type": "fast_forward", "frames": 15},
            {"type": "assert", "label": "boss_not_complete_before_victory", "checkNotComplete": "mission.boss.victory"},
            {"type": "trigger_victory", "quick": True},
            {"type": "fast_forward", "untilVictory": True, "maxFrames": 180},
            {
                "type": "assert",
                "label": "boss_4_medals_victory",
                "isVictorious": True,
                "checkComplete": "mission.boss.victory",
                "outboundHasCheck": "mission.boss.victory",
            },
        ],
        max_frames=300,
    )
    medals_qol_ok = (
        int((r08f.get("archTelemetry") or {}).get("medalsRequiredForBoss") or -1) == 4
        and int((r08f_admitted.get("archTelemetry") or {}).get("medalsRequiredForBoss") or -1) == 4
    )
    boss_gate_ok = (not r08f_denied["passed"]) and r08f_admitted["passed"]
    record(
        "08f_pair_specific_camps_and_boss_medals",
        "D8: R3-R5 Expanded Items, Filler, Tech & Camps",
        r08f["passed"] and medals_qol_ok and boss_gate_ok,
        "pair_specific_camps emitted cluster.tank.gair_force.c00.clear (isolated) + Boss denied at 3/4 medals & admitted at 4/4 medals (medalsRequiredForBoss=4)",
        {
            "pairCamps": r08f,
            "bossDenied3Medals": r08f_denied,
            "bossAdmitted4Medals": r08f_admitted,
            "observedTopLevelWindows": max(
                r08f["observedTopLevelWindows"],
                r08f_denied["observedTopLevelWindows"],
                r08f_admitted["observedTopLevelWindows"],
            ),
        },
    )

    # 08g: tech_building_capture_checks + per_general_victories
    tb_map = b.load_candidate_tech_buildings_by_map()
    tank_tb0 = tb_map["tank"][1]
    r08g = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="08g_tech_building_and_per_general_victory",
        description="Tech Building capture (Object::onCapture) + per_general_victories additive victory emission",
        map_name="GC_TankGeneral",
        player_general="air_force",
        allow_trigger_victory=True,
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-08g-tech",
            nonce="hv2-08g",
            starter_generals=[0, 3, 6],
            upgrade_version=4,
            tech_building_checks_enabled=True,
            per_general_victories_enabled=True,
            captured_buildings_by_map=tb_map,
            received_items=[
                {"sequence": 1, "kind": "grant_upgrade", "groupId": "research.shared.all.Upgrade_InfantryCaptureBuilding.level1", "apItemId": 270100321},
            ],
        ),
        actions=[
            {"type": "fast_forward", "frames": 30},
            {
                "type": "spawn_unit",
                "template": "AirF_AmericaInfantryRanger",
                "owner": "local",
                "tag": "cap_ranger",
                "pos": {"x": float(tank_tb0["position"]["x"]) - 40.0, "y": float(tank_tb0["position"]["y"])},
            },
            {"type": "fast_forward", "frames": 600},
            {
                "type": "command",
                "verb": "capture",
                "owner": "local",
                "tag": "cap_ranger",
                "targetNearestTechBuilding": True,
                "near": {"x": float(tank_tb0["position"]["x"]), "y": float(tank_tb0["position"]["y"])},
            },
            {"type": "fast_forward", "untilCheckComplete": tank_tb0["runtimeKey"], "maxFrames": 900},
            {
                "type": "assert",
                "label": "tech_building_captured",
                "capturedBuildingCountEquals": 1,
                "capturedBuildingComplete": tank_tb0["runtimeKey"],
                "outboundHasCheck": tank_tb0["runtimeKey"],
            },
            {"type": "trigger_victory", "quick": True},
            {"type": "fast_forward", "untilVictory": True, "maxFrames": 180},
            {
                "type": "assert",
                "label": "shared_and_per_general_victories_emitted",
                "isVictorious": True,
                "checkComplete": ["mission.tank.victory", "mission.tank.gair_force.victory"],
                "outboundHasCheck": ["mission.tank.victory", "mission.tank.gair_force.victory"],
            },
        ],
        max_frames=2200,
    )
    record(
        "08g_tech_building_and_per_general_victories",
        "D8: R3-R5 Expanded Items, Filler, Tech & Camps",
        r08g["passed"],
        f"Captured {tank_tb0['runtimeKey']} via Object::onCapture + emitted mission.tank.victory & mission.tank.gair_force.victory",
        r08g,
    )

    # 08h: Unpaused Progressive Production (+25%/copy) & Vehicle Discount (-5%/copy) end-to-end runtime verification
    prod_veh_runs: dict[str, Any] = {}
    for label, with_buffs in (("control", False), ("buffed", True)):
        work_pol = b.default_work_policy(production=True, repairs=False)
        sup_pol = b.default_support_policy(vehicle_discount=True)
        items: list[dict[str, Any]] = [
            {"sequence": 1, "kind": "unlock_group", "groupId": "Shared_WarFactoriesArmsDealers"},
            {"sequence": 2, "kind": "unlock_group", "groupId": "Shared_Tanks"},
        ]
        if with_buffs:
            items.extend([
                {"sequence": 3, "kind": "grant_work", "groupId": "production", "apItemId": 270100007},
                {"sequence": 4, "kind": "grant_support", "groupId": "vehicle_discount", "apItemId": 270100402},
            ])
        exp_mult = 1.25 if with_buffs else 1.0
        exp_bm_cost = 665 if with_buffs else 700
        actions_08h: list[dict[str, Any]] = [
            {"type": "fast_forward", "frames": 15},
            {"type": "build", "template": "Tank_ChinaPowerPlant", "instantComplete": True, "autoFindLocation": True},
            {"type": "build", "template": "Tank_ChinaSupplyCenter", "instantComplete": True, "autoFindLocation": True},
            {"type": "build", "template": "Tank_ChinaWarFactory", "instantComplete": True, "autoFindLocation": True, "tag": "wf"},
            {
                "type": "assert",
                "label": f"unpaused_rewards_quotes_{label}",
                "productionMultiplierEquals": exp_mult,
                "templatePurchaseCostEquals": {
                    "Tank_ChinaTankBattleMaster": exp_bm_cost,
                    "Tank_ChinaVehicleDozer": 1000,
                },
            },
            {"type": "record_snapshot", "name": "pre_bm1"},
            {"type": "build", "template": "Tank_ChinaTankBattleMaster", "producerTag": "wf", "tag": "bm1"},
            {"type": "assert", "label": f"bm1_paid_{exp_bm_cost}", "cashRef": "pre_bm1", "cashDeltaEquals": -exp_bm_cost},
            {"type": "fast_forward", "untilTagExists": "bm1", "maxFrames": 900},
            {"type": "assert", "label": "bm1_ready", "tagAlive": "bm1"},
        ]
        if with_buffs:
            actions_08h.extend([
                {
                    "type": "bridge_inject",
                    "pollImmediately": True,
                    "addReceivedItems": [
                        {"sequence": 5, "kind": "grant_work", "groupId": "production", "apItemId": 270100007},
                        {"sequence": 6, "kind": "grant_support", "groupId": "vehicle_discount", "apItemId": 270100402},
                    ],
                },
                {"type": "fast_forward", "untilBridgeSequenceAtLeast": 6, "maxFrames": 240},
                {
                    "type": "assert",
                    "label": "unpaused_rewards_stacked_copy2",
                    "productionMultiplierEquals": 1.5,
                    "templatePurchaseCostEquals": {
                        "Tank_ChinaTankBattleMaster": 630,
                        "Tank_ChinaVehicleDozer": 1000,
                    },
                },
                {"type": "record_snapshot", "name": "pre_bm2"},
                {"type": "build", "template": "Tank_ChinaTankBattleMaster", "producerTag": "wf", "tag": "bm2"},
                {"type": "assert", "label": "bm2_paid_630", "cashRef": "pre_bm2", "cashDeltaEquals": -630},
                {"type": "fast_forward", "untilTagExists": "bm2", "maxFrames": 900},
                {"type": "assert", "label": "bm2_ready", "tagAlive": "bm2"},
            ])
        prod_veh_runs[label] = _run_case(
            work_dir=work_dir,
            runtime_dir=runtime_dir,
            timeout_sec=timeout_sec,
            scenario_id=f"08h_unpaused_prod_veh_{label}",
            description=f"Unpaused Progressive Production (+25%) + Vehicle Discount (-5%) ({label})",
            map_name="GC_TankGeneral",
            player_general="tank",
            artifacts=b.build_foundry_v3_artifacts(
                seed_id=f"hv2-08h-{label}",
                nonce=f"hv2-08h-{label}",
                starter_generals=[2, 3, 6],
                work_policy=work_pol,
                support_policy=sup_pol,
                money_policy=b.default_money_policy(initial_cash=8000, rewards_enabled=False),
                received_items=items,
            ),
            actions=actions_08h,
            max_frames=2400,
            telemetry_interval_frames=15,
        )

    def _bm_build_duration(run_dict: dict[str, Any], assert_label: str, occurrence: int = 0) -> int | None:
        od = Path(run_dict["outputDir"])
        ev_path = od / "events.jsonl"
        if not ev_path.is_file():
            return None
        q_frames: list[int] = []
        done_frame: int | None = None
        for line in ev_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            ev = json.loads(line)
            if ev.get("event") == "action_executed" and ev.get("subject") == "Tank_ChinaTankBattleMaster":
                q_frames.append(int(ev.get("frame", -1)))
            elif ev.get("event") == "assert_result" and ev.get("label") == assert_label:
                done_frame = int(ev.get("frame", -1))
        if done_frame is None or occurrence >= len(q_frames):
            return None
        return done_frame - q_frames[occurrence]

    bm_ctrl_f = _bm_build_duration(prod_veh_runs["control"], "bm1_ready", 0)
    bm_buff1_f = _bm_build_duration(prod_veh_runs["buffed"], "bm1_ready", 0)
    bm_buff2_f = _bm_build_duration(prod_veh_runs["buffed"], "bm2_ready", 1)
    speedup_ok = (
        bm_ctrl_f is not None
        and bm_buff1_f is not None
        and bm_buff2_f is not None
        and bm_buff1_f < bm_ctrl_f
        and bm_buff2_f < bm_buff1_f
    )
    record(
        "08h_unpaused_production_and_vehicle_discount",
        "D8: R3-R5 Expanded Items, Filler, Tech & Camps",
        prod_veh_runs["control"]["passed"] and prod_veh_runs["buffed"]["passed"] and speedup_ok,
        f"Battlemaster cost $700->$665 (-5%)->$630 (-10%) (Dozer $1000 unchanged) & training frames {bm_ctrl_f}f->{bm_buff1_f}f (+25%)->{bm_buff2_f}f (+50%)",
        {
            "controlBuildFrames": bm_ctrl_f,
            "buffedCopy1BuildFrames": bm_buff1_f,
            "buffedCopy2BuildFrames": bm_buff2_f,
            "runs": prod_veh_runs,
            "observedTopLevelWindows": max(
                prod_veh_runs["control"]["observedTopLevelWindows"],
                prod_veh_runs["buffed"]["observedTopLevelWindows"],
            ),
        },
    )

    # 08i: Runtime F9 -> JUMP Terrain-Height Camera Verification on elevated Challenge maps (Tank, Nuke, Laser, Superweapon)
    cand_bundle = json.loads(
        (REPO_ROOT / "build" / "archipelago" / "v2-8map-candidate-20261205" / "foundry-content-v2-8maps.json").read_text(
            encoding="utf-8"
        )
    )
    map_geom_doc = json.loads(
        (REPO_ROOT / "Data" / "Archipelago" / "UI" / "Maps" / "map_geometry.json").read_text(encoding="utf-8")
    )
    logic_map_src = (
        REPO_ROOT / "GeneralsMD" / "Code" / "GameEngine" / "Source" / "GameClient" / "GUI" / "GUICallbacks" / "Menus" / "APLogicMapView.cpp"
    ).read_text(encoding="utf-8", errors="replace")
    jump_block_idx = logic_map_src.find("case HIT_JUMP_CAMERA:")
    jump_block = logic_map_src[jump_block_idx : jump_block_idx + 2400] if jump_block_idx >= 0 else ""
    source_ground_height_ok = (
        jump_block.count("TheTerrainLogic->getGroundHeight(pos.x, pos.y)") >= 4
        and "TheTacticalView->lookAt(&pos)" in jump_block
    )

    jump_map_specs = (
        ("tank", "GC_TankGeneral", "air_force"),
        ("nuke", "GC_NukeGeneral", "air_force"),
        ("laser", "GC_LaserGeneral", "air_force"),
        ("superweapon", "GC_SuperWeaponsGeneral", "air_force"),
    )
    jump_runs: dict[str, Any] = {}
    jump_samples: dict[str, list[dict[str, Any]]] = {}
    for mk, map_name, pgen in jump_map_specs:
        mk_camps = [c for c in cand_bundle.get("camps", []) if c.get("mapKey") == mk]
        mk_tbs = tb_map.get(mk, [])
        mk_geom = (map_geom_doc.get("maps") or {}).get(mk) or {}
        enemy_hq_xy = mk_geom.get("enemyBase")
        min_camp_z = 0.0 if mk == "superweapon" else 1.0
        probe_specs: list[dict[str, Any]] = [
            {"label": f"{mk}_player_start", "anchor": "Player_1_Start", "minGroundHeight": 1.0, "invokeLookAt": True},
        ]
        if isinstance(enemy_hq_xy, list) and len(enemy_hq_xy) >= 2:
            probe_specs.append(
                {
                    "label": f"{mk}_enemy_hq",
                    "x": float(enemy_hq_xy[0]),
                    "y": float(enemy_hq_xy[1]),
                    "minGroundHeight": 1.0,
                    "invokeLookAt": True,
                }
            )
        if mk_camps:
            c0 = mk_camps[0]
            probe_specs.append(
                {
                    "label": f"{mk}_{c0['clusterKey']}",
                    "x": float(c0["center"]["x"]),
                    "y": float(c0["center"]["y"]),
                    "minGroundHeight": min_camp_z,
                    "invokeLookAt": True,
                }
            )
            c_last = mk_camps[-1]
            if c_last is not c0:
                # Some canyon/valley/coastal camps (e.g. nuke_c11, coastal superweapon) sit at real terrain z=0.0; verify finite lookAt.
                probe_specs.append(
                    {
                        "label": f"{mk}_{c_last['clusterKey']}",
                        "x": float(c_last["center"]["x"]),
                        "y": float(c_last["center"]["y"]),
                        "minGroundHeight": 0.0,
                        "invokeLookAt": True,
                    }
                )
        if mk_tbs:
            tb0 = mk_tbs[0]
            probe_specs.append(
                {
                    "label": f"{mk}_{tb0['buildingKey']}",
                    "x": float(tb0["position"]["x"]),
                    "y": float(tb0["position"]["y"]),
                    "minGroundHeight": min_camp_z,
                    "invokeLookAt": True,
                }
            )
        jr = _run_case(
            work_dir=work_dir,
            runtime_dir=runtime_dir,
            timeout_sec=timeout_sec,
            scenario_id=f"08i_jump_camera_height_{mk}",
            description=f"F9 -> JUMP terrain-height lookup & lookAt verification on {map_name}",
            map_name=map_name,
            player_general=pgen,
            artifacts=b.build_foundry_v3_artifacts(
                seed_id=f"hv2-08i-{mk}",
                nonce=f"hv2-08i-{mk}",
                starter_generals=[0, 3, 6],
            ),
            actions=[
                {"type": "fast_forward", "frames": 15},
                {"type": "assert", "label": f"jump_camera_elevation_{mk}", "jumpCameraGroundHeight": probe_specs},
            ],
            max_frames=120,
        )
        jump_runs[mk] = jr
        ev_path = Path(jr["outputDir"]) / "events.jsonl"
        samples = []
        if ev_path.is_file():
            for line in ev_path.read_text(encoding="utf-8", errors="replace").splitlines():
                if not line.strip():
                    continue
                ev = json.loads(line)
                if ev.get("event") == "jump_camera_check":
                    samples.append(
                        {
                            "label": ev.get("label"),
                            "x": ev.get("x"),
                            "y": ev.get("y"),
                            "groundHeightZ": ev.get("groundHeightZ"),
                            "lookAtInvoked": ev.get("lookAtInvoked"),
                        }
                    )
        jump_samples[mk] = samples

    jump_map_keys = tuple(mk for mk, _, _ in jump_map_specs)
    jump_all_ok = (
        source_ground_height_ok
        and all(r["passed"] for r in jump_runs.values())
        and all(
            sum(1 for s in jump_samples[mk] if float(s.get("groundHeightZ", 0.0)) >= 1.0)
            >= (2 if mk == "superweapon" else 3)
            and any(str(s.get("label", "")).endswith("_enemy_hq") for s in jump_samples[mk])
            and all(s.get("lookAtInvoked") is True for s in jump_samples[mk])
            for mk in jump_map_keys
        )
    )
    sample_summary = ", ".join(
        f"{mk}:z=[{','.join(str(s['groundHeightZ']) for s in jump_samples[mk])}]"
        for mk in jump_map_keys
    )
    record(
        "08i_jump_camera_terrain_elevation",
        "D8: R3-R5 Expanded Items, Filler, Tech & Camps",
        jump_all_ok,
        f"HIT_JUMP_CAMERA getGroundHeight + lookAt resolved elevated terrain incl. enemy_hq on Tank/Nuke/Laser/Superweapon ({sample_summary})",
        {
            "sourceGroundHeightContractOk": source_ground_height_ok,
            "samples": jump_samples,
            "runs": jump_runs,
            "observedTopLevelWindows": max(r["observedTopLevelWindows"] for r in jump_runs.values()),
        },
    )

    # 08j: In-mission .sav Xfer v11 reload verification across Expanded Rewards, Tech Building capture, and Repeatable Filler
    laser_repair_tb = next(
        (tb for tb in tb_map["laser"] if "Repair" in str(tb.get("template", ""))),
        tb_map["laser"][1],
    )
    xfer_v11_initial_items = [
        {"sequence": 1, "kind": "unlock_group", "groupId": "Shared_WarFactoriesArmsDealers"},
        {"sequence": 2, "kind": "unlock_group", "groupId": "Shared_Tanks"},
        {"sequence": 3, "kind": "grant_expanded", "groupId": "extra_starting_builder", "apItemId": 270100409},
        {"sequence": 4, "kind": "grant_expanded", "groupId": "secondary_income_boost", "apItemId": 270100410},
        {"sequence": 5, "kind": "grant_expanded", "groupId": "secondary_income_boost", "apItemId": 270100410},
        {"sequence": 6, "kind": "grant_work", "groupId": "production", "apItemId": 270100007},
        {"sequence": 7, "kind": "grant_support", "groupId": "vehicle_discount", "apItemId": 270100402},
        {"sequence": 8, "kind": "grant_upgrade", "groupId": "research.shared.all.Upgrade_InfantryCaptureBuilding.level1", "apItemId": 270100321},
        {"sequence": 9, "kind": "grant_filler", "groupId": "cash_crate", "apItemId": 270100412},
        {"sequence": 10, "kind": "grant_filler", "groupId": "xp_crate", "apItemId": 270100413},
    ]
    xfer_v11_mid_crates = [
        {"sequence": 11, "kind": "grant_filler", "groupId": "cash_crate", "apItemId": 270100412},
        {"sequence": 12, "kind": "grant_filler", "groupId": "xp_crate", "apItemId": 270100413},
    ]
    xfer_v11_postload_new_crates = [
        {"sequence": 13, "kind": "grant_filler", "groupId": "cash_crate", "apItemId": 270100412},
        {"sequence": 14, "kind": "grant_filler", "groupId": "xp_crate", "apItemId": 270100413},
    ]
    r08j = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="08j_xfer_v11_filler_and_expanded_save_reload",
        description="In-mission .sav Xfer v11 reload: zero double-grant on Extra Builder, Secondary Income, Tech Capture, & Filler Crates; clean post-load new crate grant",
        map_name="GC_LaserGeneral",
        player_general="tank",
        telemetry_interval_frames=5,
        artifacts=b.build_foundry_v3_artifacts(
            seed_id="hv2-08j-xfer-v11",
            nonce="hv2-08j-xfer",
            starter_generals=[2, 3, 6],
            upgrade_version=4,
            tech_building_checks_enabled=True,
            captured_buildings_by_map=tb_map,
            expanded_policy=exp_pol,
            filler_policy=fill_pol,
            work_policy=b.default_work_policy(production=True, repairs=False),
            support_policy=b.default_support_policy(vehicle_discount=True),
            money_policy=b.default_money_policy(initial_cash=4000, rewards_enabled=False),
            received_items=xfer_v11_initial_items,
        ),
        actions=[
            {"type": "fast_forward", "frames": 45},
            {
                "type": "assert",
                "label": "xfer_v11_initial_grants",
                "cashEquals": 4125,
                "skillPointsEquals": 201,
                "extraBuildersGrantedEquals": 1,
                "localTemplateCountEquals": {"Tank_ChinaVehicleDozer": 2},
                "secondaryIncomeBoostPctEquals": 20,
                "productionMultiplierEquals": 1.25,
                "templatePurchaseCostEquals": {
                    "Tank_ChinaTankBattleMaster": 665,
                    "Tank_ChinaVehicleDozer": 1000,
                },
            },
            # Mid-mission crate bundle (seq 11..12) + Secondary Income Boost crate verification ($250 * 1.20 = $300)
            {
                "type": "bridge_inject",
                "pollImmediately": True,
                "addReceivedItems": xfer_v11_mid_crates,
            },
            {"type": "fast_forward", "untilBridgeSequenceAtLeast": 12, "maxFrames": 240},
            {"type": "fast_forward", "frames": 5},
            {
                "type": "assert",
                "label": "xfer_v11_mid_crates_granted",
                "cashEquals": 4250,
                "skillPointsEquals": 402,
            },
            {"type": "spawn_unit", "template": "SupplyDropZoneCrate", "owner": "neutral", "pos": {"anchor": "local_cc", "dx": 0, "dy": 0}},
            {"type": "fast_forward", "frames": 10},
            {"type": "assert", "label": "xfer_v11_boosted_crate_300", "cashEquals": 4550},
            # Capture non-cash TechRepairbay check prior to in-mission .sav save/load
            {
                "type": "spawn_unit",
                "template": "Tank_ChinaInfantryRedguard",
                "owner": "local",
                "tag": "xfer_cap_ranger",
                "pos": {"x": float(laser_repair_tb["position"]["x"]) - 35.0, "y": float(laser_repair_tb["position"]["y"])},
            },
            {"type": "fast_forward", "frames": 600},
            {
                "type": "command",
                "verb": "capture",
                "owner": "local",
                "tag": "xfer_cap_ranger",
                "targetNearestTechBuilding": True,
                "near": {"x": float(laser_repair_tb["position"]["x"]), "y": float(laser_repair_tb["position"]["y"])},
            },
            {"type": "fast_forward", "untilCheckComplete": laser_repair_tb["runtimeKey"], "maxFrames": 900},
            {"type": "fast_forward", "frames": 10},
            {
                "type": "assert",
                "label": "xfer_v11_pre_save_state",
                "cashEquals": 4550,
                "skillPointsMin": 402,
                "capturedBuildingCountEquals": 1,
                "capturedBuildingComplete": laser_repair_tb["runtimeKey"],
                "outboundHasCheck": laser_repair_tb["runtimeKey"],
                "localTemplateCountEquals": {"Tank_ChinaVehicleDozer": 2},
            },
            # Execute in-mission .sav save & reload (Xfer v11 Player/ArchipelagoState persistence)
            {"type": "save_load", "filename": "APFixtureMidFight.sav"},
            {"type": "fast_forward", "frames": 30},
            # Re-inject the EXACT same sequence 1..12 history and force bridge poll: MUST produce ZERO double-grants
            {
                "type": "bridge_inject",
                "pollImmediately": True,
                "addReceivedItems": [],
            },
            {"type": "fast_forward", "frames": 45},
            {
                "type": "assert",
                "label": "xfer_v11_post_reload_zero_double_grant",
                "cashEquals": 4550,
                "skillPointsMin": 402,
                "extraBuildersGrantedEquals": 1,
                "localTemplateCountEquals": {"Tank_ChinaVehicleDozer": 2},
                "secondaryIncomeBoostPctEquals": 20,
                "productionMultiplierEquals": 1.25,
                "templatePurchaseCostEquals": {
                    "Tank_ChinaTankBattleMaster": 665,
                    "Tank_ChinaVehicleDozer": 1000,
                },
                "capturedBuildingCountEquals": 1,
                "capturedBuildingComplete": laser_repair_tb["runtimeKey"],
                "outboundHasCheck": laser_repair_tb["runtimeKey"],
            },
            # Inject ONE new post-load crate sequence pair (seq 13..14): MUST grant cleanly once (+$125, +201 XP)
            {
                "type": "bridge_inject",
                "pollImmediately": True,
                "addReceivedItems": xfer_v11_postload_new_crates,
            },
            {"type": "fast_forward", "untilBridgeSequenceAtLeast": 14, "maxFrames": 240},
            {"type": "fast_forward", "frames": 10},
            {
                "type": "assert",
                "label": "xfer_v11_post_reload_new_crate_single_grant",
                "cashEquals": 4675,
                "skillPointsMin": 603,
                "localTemplateCountEquals": {"Tank_ChinaVehicleDozer": 2},
                "capturedBuildingCountEquals": 1,
                "capturedBuildingComplete": laser_repair_tb["runtimeKey"],
            },
        ],
        max_frames=2600,
    )
    r08j_sum_path = Path(r08j["outputDir"]) / "summary.json"
    r08j_sum_doc = (
        json.loads(r08j_sum_path.read_text(encoding="utf-8"))
        if r08j_sum_path.is_file()
        else {}
    )
    r08j_counters = (
        ((r08j_sum_doc.get("telemetry") or {}).get("counters"))
        or r08j_sum_doc.get("counters")
        or {}
    )
    r08j_ev_path = Path(r08j["outputDir"]) / "events.jsonl"
    r08j_sp_by_label: dict[str, int] = {}
    if r08j_ev_path.is_file():
        last_sp = 0
        for line in r08j_ev_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            ev = json.loads(line)
            if "skillPoints" in ev:
                last_sp = int(ev["skillPoints"])
            if ev.get("event") == "assert_result" and ev.get("label") in (
                "xfer_v11_pre_save_state",
                "xfer_v11_post_reload_zero_double_grant",
                "xfer_v11_post_reload_new_crate_single_grant",
            ):
                r08j_sp_by_label[str(ev["label"])] = last_sp
    sp_pre_save = r08j_sp_by_label.get("xfer_v11_pre_save_state", -1)
    sp_post_reload = r08j_sp_by_label.get("xfer_v11_post_reload_zero_double_grant", -2)
    sp_post_new = r08j_sp_by_label.get("xfer_v11_post_reload_new_crate_single_grant", -3)
    r08j_xp_idempotent_ok = (sp_pre_save >= 402) and (sp_post_reload == sp_pre_save) and (sp_post_new == sp_pre_save + 201)
    r08j_saves_ok = int(r08j_counters.get("saves", 0)) >= 1 and int(r08j_counters.get("loads", 0)) >= 1
    record(
        "08j_xfer_v11_filler_and_expanded_save_reload",
        "D8: R3-R5 Expanded Items, Filler, Tech & Camps",
        r08j["passed"] and r08j_saves_ok and r08j_xp_idempotent_ok,
        (
            f"Xfer v11 .sav reload (saves={r08j_counters.get('saves', 0)}, loads={r08j_counters.get('loads', 0)}): "
            f"zero double-grant across Cash/XP Crates ({sp_pre_save}->{sp_post_reload} XP), Extra Dozer, Secondary Income (+20%), "
            f"Vehicle Discount (-5%), & {laser_repair_tb['runtimeKey']}; post-load crate seq 13..14 granted once ($4550->$4675, {sp_post_reload}->{sp_post_new} XP)"
        ),
        {
            "run": r08j,
            "counters": r08j_counters,
            "skillPointsAtAssertions": r08j_sp_by_label,
            "observedTopLevelWindows": r08j["observedTopLevelWindows"],
        },
    )

    # 08k: pair_specific_camps + per_unit runtime + C# Bridge verification across two unlocked generals without cross-general leakage
    import os as _os
    import shutil as _shutil
    import subprocess as _subprocess

    pair_unit_udir = work_dir / "08k_pair_per_unit_udir"
    if pair_unit_udir.exists():
        _shutil.rmtree(pair_unit_udir)
    (pair_unit_udir / "Save").mkdir(parents=True, exist_ok=True)
    (pair_unit_udir / "Archipelago").mkdir(parents=True, exist_ok=True)

    pair_per_unit_artifacts = b.build_foundry_v3_artifacts(
        seed_id="hv2-08k-pair-perunit",
        nonce="hv2-08k-session",
        starter_generals=[0, 4, 6],
        camp_check_granularity="per_unit",
        pair_specific_camps=True,
        custom_clusters_by_map={"tank": custom_per_camp_tank},
    )
    pair_slot_doc = json.loads(pair_per_unit_artifacts["slotBytes"].decode("utf-8"))
    pair_checks_c00 = pair_slot_doc["maps"]["tank"]["clusters"][0]["pairChecks"]
    af_units = pair_checks_c00["air_force"]["units"]
    inf_units = pair_checks_c00["infantry"]["units"]
    tox_units = pair_checks_c00["toxin"]["units"]
    af_u1_key, af_u1_id = af_units[0]["runtimeKey"], int(af_units[0]["apLocationId"])
    af_u2_key, af_u2_id = af_units[1]["runtimeKey"], int(af_units[1]["apLocationId"])
    inf_u1_key, inf_u1_id = inf_units[0]["runtimeKey"], int(inf_units[0]["apLocationId"])
    tox_u1_key, tox_u1_id = tox_units[0]["runtimeKey"], int(tox_units[0]["apLocationId"])
    tox_u2_key, tox_u2_id = tox_units[1]["runtimeKey"], int(tox_units[1]["apLocationId"])

    def _run_bridge_once_08k(arch_dir: Path) -> dict[str, Any]:
        startupinfo = None
        cflags = getattr(_subprocess, "CREATE_NO_WINDOW", 0x08000000 if _os.name == "nt" else 0)
        if _os.name == "nt":
            startupinfo = _subprocess.STARTUPINFO()
            startupinfo.dwFlags |= _subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = 0
        proc = _subprocess.run(
            [str(bridge_rt.DOTNET_EXE), str(bridge_rt.BRIDGE_DLL), "--archipelago-dir", str(arch_dir), "--once"],
            cwd=str(REPO_ROOT),
            stdin=_subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30.0,
            creationflags=cflags,
            startupinfo=startupinfo,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"08k GeneralsAPBridge --once failed: {proc.stderr or proc.stdout}")
        return json.loads((arch_dir / "Bridge-Inbound.json").read_text(encoding="utf-8"))

    r08k_af = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="08k_pair_specific_per_unit_air_force",
        description="pair_specific_camps + per_unit (General 1: air_force) emits individual gair_force unit runtimeKeys without cross-general leakage",
        map_name="GC_TankGeneral",
        player_general="air_force",
        user_data_dir=pair_unit_udir,
        artifacts=pair_per_unit_artifacts,
        actions=[
            {"type": "fast_forward", "frames": 30},
            {"type": "spawn_unit", "template": "ChinaTankOverlord", "owner": "local", "count": 4, "veterancy": 3, "pos": {"anchorCheckId": af_u1_key, "dx": -120, "dy": 0}},
            {"type": "command", "verb": "force_attack", "combatOnly": True, "targetCheckId": af_u1_key},
            {"type": "fast_forward", "untilCheckComplete": af_u1_key, "maxFrames": 360},
            {
                "type": "assert",
                "label": "af_u01_isolated_per_unit",
                "checkComplete": af_u1_key,
                "outboundHasCheck": af_u1_key,
                "checkNotComplete": [
                    af_u2_key,
                    tox_u1_key,
                    tox_u2_key,
                    inf_u1_key,
                    "cluster.tank.c00.u01",
                    "cluster.tank.gair_force.c00.clear",
                ],
            },
            {"type": "command", "verb": "force_attack", "combatOnly": True, "targetCheckId": af_u2_key, "allowMissingTarget": True},
            {"type": "fast_forward", "untilCheckComplete": af_u2_key, "maxFrames": 420},
            {
                "type": "assert",
                "label": "af_u01_and_u02_complete_other_generals_untouched",
                "checkComplete": [af_u1_key, af_u2_key],
                "outboundHasCheck": [af_u1_key, af_u2_key],
                "checkNotComplete": [tox_u1_key, tox_u2_key, inf_u1_key, "cluster.tank.gair_force.c00.clear"],
            },
        ],
        max_frames=1000,
    )

    inb_after_af = _run_bridge_once_08k(pair_unit_udir / "Archipelago")
    af_locs_after_bridge = sorted(int(x) for x in inb_after_af.get("completedLocations", []))
    af_bridge_ok = af_locs_after_bridge == sorted([af_u1_id, af_u2_id])

    pair_per_unit_artifacts_tox = dict(pair_per_unit_artifacts)
    pair_per_unit_artifacts_tox["inbound"] = inb_after_af

    r08k_tox = _run_case(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
        scenario_id="08k_pair_specific_per_unit_toxin",
        description="pair_specific_camps + per_unit (General 2: toxin) spawns fresh gtoxin defenders while preserving gair_force locations",
        map_name="GC_TankGeneral",
        player_general="toxin",
        user_data_dir=pair_unit_udir,
        artifacts=pair_per_unit_artifacts_tox,
        actions=[
            {"type": "fast_forward", "frames": 30},
            {
                "type": "assert",
                "label": "toxin_pair_units_alive_while_af_persisted",
                "checkAlive": [tox_u1_key, tox_u2_key],
                "locationComplete": [af_u1_id, af_u2_id],
                "locationNotComplete": [tox_u1_id, tox_u2_id, inf_u1_id],
            },
            {"type": "spawn_unit", "template": "ChinaTankOverlord", "owner": "local", "count": 4, "veterancy": 3, "pos": {"anchorCheckId": tox_u1_key, "dx": -120, "dy": 0}},
            {"type": "command", "verb": "force_attack", "combatOnly": True, "targetCheckId": tox_u1_key},
            {"type": "fast_forward", "untilCheckComplete": tox_u1_key, "maxFrames": 360},
            {
                "type": "assert",
                "label": "toxin_u01_emitted_u02_and_infantry_isolated",
                "checkComplete": [af_u1_key, af_u2_key, tox_u1_key],
                "outboundHasCheck": [af_u1_key, af_u2_key, tox_u1_key],
                "checkNotComplete": [tox_u2_key, inf_u1_key, "cluster.tank.gtoxin.c00.clear"],
                "locationNotComplete": [tox_u2_id, inf_u1_id],
            },
        ],
        max_frames=900,
    )

    inb_after_tox = _run_bridge_once_08k(pair_unit_udir / "Archipelago")
    tox_locs_after_bridge = sorted(int(x) for x in inb_after_tox.get("completedLocations", []))
    tox_bridge_ok = tox_locs_after_bridge == sorted([af_u1_id, af_u2_id, tox_u1_id])

    record(
        "08k_pair_specific_camps_per_unit",
        "D8: R3-R5 Expanded Items, Filler, Tech & Camps",
        r08k_af["passed"] and af_bridge_ok and r08k_tox["passed"] and tox_bridge_ok,
        (
            f"pair_specific_camps + per_unit verified across air_force ({af_u1_id}, {af_u2_id}) and "
            f"toxin ({tox_u1_id}; {tox_u2_id} & infantry {inf_u1_id} untouched) via C++ runtime + C# Bridge --once with zero cross-general leakage"
        ),
        {
            "airForceRun": r08k_af,
            "airForceBridgeLocations": af_locs_after_bridge,
            "toxinRun": r08k_tox,
            "toxinBridgeLocations": tox_locs_after_bridge,
            "observedTopLevelWindows": max(r08k_af["observedTopLevelWindows"], r08k_tox["observedTopLevelWindows"]),
        },
    )

    # 08l: Camera Zoom QoL Decoupling (-maxCameraHeight 600 vs retail 310.0 default)
    r08l_ok, r08l_detail, r08l_ev = run_08l_camera_zoom_qol_decouple(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
    )
    record(
        "08l_camera_zoom_qol_decouple",
        "D7: SuperHackers 8ff13aa92 M2 & Native QoL",
        r08l_ok,
        r08l_detail,
        r08l_ev,
    )

    # 08m: Boss General 0 camps + all 9 capturable Boss Tech Buildings + natural Boss HQ Victory
    r08m_ok, r08m_detail, r08m_ev = run_08m_boss_zero_camps_and_tech_checks(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
    )
    record(
        "08m_boss_zero_camps_and_tech_checks",
        "D8: R3-R5 Expanded Items, Filler, Tech & Camps",
        r08m_ok,
        r08m_detail,
        r08m_ev,
    )

    # 08n: Coalition Boss Finale (FactionAPCoalition, 3-Seal weakening, save/reload safety, Dozer rebuild reveal)
    r08n_ok, r08n_detail, r08n_ev = run_08n_boss_coalition_seals_and_rebuild(
        work_dir=work_dir,
        runtime_dir=runtime_dir,
        timeout_sec=timeout_sec,
    )
    record(
        "08n_boss_coalition_seals_and_rebuild",
        "D9: Boss Finale Coalition & Power Seals",
        r08n_ok,
        r08n_detail,
        r08n_ev,
    )

    all_passed = all(f["passed"] for f in features) and max_windows == 0
    total_sec = round(time.monotonic() - t_start, 3)

    exe_on = REPO_ROOT / "build" / "headless-fixture" / "GeneralsMD" / "Release" / "generalszh.exe"
    exe_off = REPO_ROOT / "build" / "headless-fixture-off" / "GeneralsMD" / "Release" / "generalszh.exe"

    receipt = {
        "schemaVersion": 1,
        "kind": "generalsap_headless_v2_feature_matrix",
        "passed": all_passed,
        "totalFeatures": len(features),
        "passedFeatures": sum(1 for f in features if f["passed"]),
        "failedFeatures": sum(1 for f in features if not f["passed"]),
        "maxObservedTopLevelWindows": max_windows,
        "totalWallClockSeconds": total_sec,
        "binaries": {
            "fixtureOnPath": str(exe_on),
            "fixtureOnSha256": _sha256_file(exe_on),
            "fixtureOffPath": str(exe_off),
            "fixtureOffSha256": _sha256_file(exe_off),
            "stagedExeSha256": _sha256_file(runtime_dir / "generalszh.exe"),
        },
        "features": features,
        "ws5850Diagnosis": ws5850_diag,
        "phase2VisualChecklist": wnd_res.get("phase2VisualChecklist", []),
    }

    receipt_path = out_root / "matrix-receipt.json"
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")

    # Write human-readable REPORT.md cleanly separating PASS (headless) vs NEEDS PHASE 2 VISUAL CHECK.
    lines = [
        "# Phase 1 — Full Feature Test Fixture Report (`headless_v2`)",
        "",
        f"- **Overall Result**: `{'PASS' if all_passed else 'FAIL'}` ({receipt['passedFeatures']}/{receipt['totalFeatures']} features passed)",
        f"- **Max OS Top-Level Windows**: `{max_windows}` (requirement: `0`)",
        f"- **Total Wall Clock**: `{total_sec}s`",
        f"- **Fixture ON SHA-256**: `{receipt['binaries']['fixtureOnSha256']}`",
        f"- **Fixture OFF SHA-256**: `{receipt['binaries']['fixtureOffSha256']}`",
        f"- **Receipt JSON**: `{receipt_path}`",
        "",
        "## PASS (headless) / Feature Matrix",
        "",
        "| Feature ID | Deliverable | Status | Windows | Evidence Summary |",
        "| :--- | :--- | :---: | ---: | :--- |",
    ]
    for f in features:
        lines.append(
            f"| `{f['id']}` | {f['deliverable']} | **{f['status']}** | `{f['observedTopLevelWindows']}` | {f['detail']} |"
        )

    lines.extend(
        [
            "",
            "## Forensic Diagnosis: `c3_toxin_vs_tank_ws5850`",
            "",
        ]
    )
    if ws5850_diag.get("found"):
        lines.append(f"- **Artifact**: `{ws5850_diag['artifactPath']}`")
        lines.append(f"- **events.jsonl SHA-256**: `{ws5850_diag['eventsSha256']}`")
        lines.append(f"- **Root Cause**: {ws5850_diag['rootCause']}")
        lines.append(f"- **Fix Applied**: {ws5850_diag['fixApplied']}")
        lines.append("")
        lines.append("| Frame | Cash | Supply Income | Spent | Builders | Idle | Harvesters | Stash Done |")
        lines.append("| ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |")
        for fk, row in ws5850_diag["keyFrames"].items():
            lines.append(
                f"| `{fk}` | ${row['cash']} | ${row['supplyIncomeTotal']} | ${row['moneySpentTotal']} | "
                f"{row['builderCount']} | {row['idleBuilderCount']} | {row['harvesterCount']} | {row['supplyStashCompleted']} |"
            )
    else:
        lines.append(f"- Artifact not found at `{ws5850_diag.get('path')}`.")

    lines.extend(
        [
            "",
            "## NEEDS PHASE 2 VISUAL CHECK",
            "",
            "Static structural checks passed (`0` hard failures across all 5 custom `.wnd` files). "
            "The exact controls below require visual inspection in Phase 2 (live rendered screenshots):",
            "",
            "| Screen | Control | Reason | Detail |",
            "| :--- | :--- | :--- | :--- |",
        ]
    )
    for item in wnd_res.get("phase2VisualChecklist", []):
        lines.append(f"| `{item['screen']}` | `{item['control']}` | `{item['reason']}` | {item['detail']} |")

    report_path = out_root / "REPORT.md"
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[SUITE-V2] Wrote {report_path} and {receipt_path}", flush=True)
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run full Phase 1 headless_v2 feature matrix")
    parser.add_argument("--out-root", type=Path, default=DEFAULT_OUT_ROOT)
    parser.add_argument("--runtime-dir", type=Path, default=fixture.DEFAULT_RUNTIME_DIR)
    parser.add_argument("--timeout", type=float, default=150.0)
    parser.add_argument("--skip-stage", action="store_true")
    args = parser.parse_args(argv)
    res = run_feature_matrix(
        out_root=args.out_root,
        runtime_dir=args.runtime_dir,
        timeout_sec=args.timeout,
        skip_stage=args.skip_stage,
    )
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())

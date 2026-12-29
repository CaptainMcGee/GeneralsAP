"""Top-level MacroBotV2Controller coordinating pure Zero Hour subsystems under an APM governor."""

from __future__ import annotations

from typing import Any

from .air_powers import AirAndPowersManager
from .apm import ApmGovernor
from .army import ArmyManager
from .config import merge_general_config
from .defense import DefenseManager
from .economy import EconomyManager
from .tactics import TacticsManager


class MacroBotV2Controller:
    """Pure Zero Hour Medium-Player Macro Bot (~25-45 APM, zero AP-specific logic).

    Never reads `spawnedChecks` or AP camp coordinates. Drives genuine Zero Hour
    Hold (15m) and Win (30m) play under both retail $13k and AP cash-floor banks.
    """

    def __init__(
        self,
        gen_prof: dict[str, Any],
        map_prof: dict[str, Any],
        map_key: str,
        kit: dict[str, Any],
        upgrade_mode: str = "legacy",
        promotion_mode: str = "earned",
    ):
        self.g = merge_general_config(gen_prof)
        self.m = map_prof
        self.map_key = map_key
        self.kit = kit
        self.groups = set(kit["groups"])
        self.mode = str(kit["mode"])
        self.horizon = int(kit["horizon"])
        self.upgrade_mode = upgrade_mode
        self.promotion_mode = promotion_mode

        self.seq = 0
        self.initial_cash_observed: int | None = None
        self.reached_core_defenses = False
        self.apm = ApmGovernor(max_orders_per_step=2, combat_step_frames=75, macro_step_frames=90)
        self.economy = EconomyManager(self.g, self.m, self.groups, self.mode, upgrade_mode)
        self.defense = DefenseManager(self.g, self.m, self.groups, self.mode, map_key=self.map_key)
        self.army = ArmyManager(self.g, self.m, self.groups, self.mode, upgrade_mode, map_key=self.map_key)
        self.air_powers = AirAndPowersManager(
            self.g, self.m, map_key, self.groups, self.mode, promotion_mode=promotion_mode
        )
        self.tactics = TacticsManager(self.g, self.m, map_key, self.groups, self.mode)

        self.log: list[dict[str, Any]] = []
        self.decisions: list[dict[str, Any]] = []
        self.stats: dict[str, Any] = {
            "botVersion": "v2",
            "totalOrders": 0,
            "realizedApm": 0.0,
            "techCaptureOrders": 0,
            "repairOrders": 0,
            "garrisonOrders": 0,
            "superweaponOrPowerOrders": 0,
            "scoutScanOrders": 0,
            "patrolOrders": 0,
            "sciencesPurchased": 0,
            "initialCashObserved": None,
        }

    def _note(self, frame: int, msg: str) -> None:
        self.log.append({"frame": frame, "min": round(frame / 1800.0, 2), "action": msg})
        if msg.startswith("capture "):
            self.stats["techCaptureOrders"] += 1
        elif msg.startswith("repair "):
            self.stats["repairOrders"] += 1
        elif msg.startswith("garrison "):
            self.stats["garrisonOrders"] += 1
        elif msg.startswith("fire "):
            self.stats["superweaponOrPowerOrders"] += 1
        elif msg.startswith("scout_scan "):
            self.stats["scoutScanOrders"] += 1
        elif msg.startswith("mid_map_patrol "):
            self.stats["patrolOrders"] += 1
        elif msg.startswith("purchase_science "):
            self.stats["sciencesPurchased"] += 1

    def next_command(self, status: dict[str, Any] | None) -> dict[str, Any]:
        self.seq += 1
        if status is None:
            return {"sequence": self.seq, "command": "step", "frames": 15}

        frame = int(status.get("logicFrame", 0))
        cash = int(status.get("cash", 0))
        if self.initial_cash_observed is None and frame >= 1:
            self.initial_cash_observed = cash
            self.stats["initialCashObserved"] = cash

        cc_cnt = int(status.get("commandCenterCount", 0))
        prod_cnt = int(status.get("productionBuildingCount", 0))
        counters = status.get("counters") or {}
        wave = status.get("enemyWavePressureNearBase") or {}
        wave_u = int(wave.get("unitCount", 0))

        if counters.get("victory") or counters.get("defeat"):
            msg = f"mission_ended victory={counters.get('victory')} defeat={counters.get('defeat')}"
            self._note(frame, msg)
            self._record_decision(
                frame=frame,
                phase="END",
                subsystem="controller",
                note=msg,
                why=f"victory={counters.get('victory')} defeat={counters.get('defeat')}",
                action=None,
                cash=cash,
                army_cnt=int(status.get("armyCount", 0)),
                mobile_combat_cnt=int(status.get("mobileCombatCount", status.get("armyCount", 0))),
                wave_u=wave_u,
            )
            self._sync_stats(frame)
            return {"sequence": self.seq, "command": "quit"}
        if frame >= self.horizon:
            self._note(frame, "reached_horizon")
            self._record_decision(
                frame=frame,
                phase="END",
                subsystem="controller",
                note="reached_horizon",
                why=f"horizon={self.horizon / 1800.0:.1f}m",
                action=None,
                cash=cash,
                army_cnt=int(status.get("armyCount", 0)),
                mobile_combat_cnt=int(status.get("mobileCombatCount", status.get("armyCount", 0))),
                wave_u=wave_u,
            )
            self._sync_stats(frame)
            return {"sequence": self.seq, "command": "quit"}
        if frame > 120 and cc_cnt == 0 and prod_cnt == 0:
            self._note(frame, "base_wiped_defeat")
            self._record_decision(
                frame=frame,
                phase="END",
                subsystem="controller",
                note="base_wiped_defeat",
                why="cc=0 prod=0",
                action=None,
                cash=cash,
                army_cnt=int(status.get("armyCount", 0)),
                mobile_combat_cnt=int(status.get("mobileCombatCount", status.get("armyCount", 0))),
                wave_u=wave_u,
            )
            self._sync_stats(frame)
            return {"sequence": self.seq, "command": "quit"}

        anchor_raw = status.get("baseAnchor")
        base_anchor = (
            (float(anchor_raw["x"]), float(anchor_raw["y"]))
            if isinstance(anchor_raw, dict) and "x" in anchor_raw and "y" in anchor_raw
            else tuple(self.m["pStart"])
        )

        all_structs = status.get("localStructures") or {}
        done_structs = status.get("localCompletedStructures") or {}
        army_tmpls = status.get("localArmyTemplates") or {}
        garrisonable = status.get("garrisonableBuildings") or []
        garrisoned_inf_cnt = sum(
            int(b.get("count", 0))
            for b in garrisonable
            if b.get("owner") == "local" and "InternetCenter" not in str(b.get("template", ""))
        )
        live_inf = int(army_tmpls.get(self.g["rifle"], 0)) + int(army_tmpls.get(self.g["rocket"], 0))
        ungarrisoned_inf = max(0, live_inf - garrisoned_inf_cnt)
        ground_siege = int(army_tmpls.get(self.g["siege"], 0)) if self.g.get("siege") != self.g.get("heli") else 0
        veh_combat_cnt = (
            int(army_tmpls.get(self.g["mobileAA"], 0))
            + int(army_tmpls.get(self.g["frontline"], 0))
            + ground_siege
        )
        if (
            "Shared_BaseDefenses" not in self.groups
            or (
                int(all_structs.get(self.g["defAA"], 0)) >= 2
                and int(all_structs.get(self.g["defSec"], 0)) >= 1
            )
            or (
                frame >= 4500
                and (int(all_structs.get(self.g["defAA"], 0)) + int(all_structs.get(self.g["defSec"], 0))) >= 2
            )
        ):
            self.reached_core_defenses = True
        has_core_defenses = self.reached_core_defenses

        hacker_tmpl = self.g.get("hacker", "")
        hacker_cnt = int(army_tmpls.get(hacker_tmpl, 0)) if hacker_tmpl else 0
        fallback_mobile = max(0, int(status.get("armyCount", 0)) - garrisoned_inf_cnt - hacker_cnt)
        mobile_combat_cnt = int(status.get("mobileCombatCount", fallback_mobile))
        mobile_combat_cost = int(status.get("mobileCombatCost", int(status.get("armyTotalCost", 0))))
        builder_cnt = int(status.get("builderCount", 1 if cc_cnt > 0 else 0))

        # Legal own-army stealth detector count (used for stealth-map escort discipline).
        det_tmpls: set[str] = set()
        if self.g.get("detector"):
            det_tmpls.add(str(self.g["detector"]))
        if self.g["faction"] == "usa" and self.g.get("mobileAA"):
            det_tmpls.add(str(self.g["mobileAA"]))
        elif self.g["faction"] == "china" and self.g.get("mobileAA"):
            det_tmpls.add(str(self.g["mobileAA"]))
        elif self.g["faction"] == "gla" and self.g.get("radar"):
            det_tmpls.add(str(self.g["radar"]))
        detector_alive = sum(int(army_tmpls.get(t, 0)) for t in det_tmpls)
        home_supply_boxes = int(status.get("homeSupplyBoxesRemaining", -1))
        alt_done = int(done_structs.get(self.g.get("altMoney", ""), 0)) >= 1 if self.g.get("altMoney") else False
        strat_done = int(done_structs.get(self.g.get("strategy", ""), 0)) >= 1 if self.g.get("strategy") else False

        ctx: dict[str, Any] = {
            "status": status,
            "frame": frame,
            "cash": cash,
            "initial_cash": self.initial_cash_observed if self.initial_cash_observed is not None else cash,
            "supply_income": int(status.get("supplyIncomeTotal", 0)),
            "home_supply_boxes": home_supply_boxes,
            "alt_done": alt_done,
            "strat_done": strat_done,
            "detector_alive": detector_alive,
            "cc_cnt": cc_cnt,
            "cc_hp_pct": float(status.get("commandCenterHpPct", 100.0)),
            "prod_cnt": prod_cnt,
            "science_points": int(status.get("sciencePurchasePoints", 0)),
            "rank_level": int(status.get("rankLevel", 1)),
            "builder_cnt": builder_cnt,
            "idle_builders": int(status.get("idleBuilderCount", builder_cnt)),
            "harvester_cnt": int(status.get("harvesterCount", 0)),
            "army_cnt": int(status.get("armyCount", 0)),
            "army_cost": int(status.get("armyTotalCost", 0)),
            "all_structs": all_structs,
            "done_structs": done_structs,
            "unfinished_structs": status.get("localUnfinishedStructures") or [],
            "army_tmpls": army_tmpls,
            "garrisoned_inf_cnt": garrisoned_inf_cnt,
            "ungarrisoned_inf": ungarrisoned_inf,
            "veh_combat_cnt": veh_combat_cnt,
            "mobile_combat_cnt": mobile_combat_cnt,
            "mobile_combat_cost": mobile_combat_cost,
            "ground_siege_cnt": ground_siege,
            "emergency_reserve": 0,
            "save_reserve": 0,
            "has_core_defenses": has_core_defenses,
            "wave_u": wave_u,
            "wave_centroid": wave.get("centroid"),
            "tech_buildings": status.get("neutralTechBuildings") or [],
            "garrisonable": garrisonable,
            "damaged_structs": status.get("localDamagedStructures") or [],
            "visible_enemy": status.get("visibleEnemyStructures") or [],
            "ready_powers": set(status.get("readySpecialPowers") or []),
            "base_anchor": base_anchor,
            "pushing": self.tactics.pushing,
            "econ_last_build_frame": self.economy.last_build_frame,
            "note": lambda m: self._note(frame, m),
        }

        # Strict priority queue capped by ApmGovernor (max 2 orders/step -> ~25-40 APM).
        candidates = (
            ("ECON", "economy.urgent_builder", self.economy.maybe_urgent_builder),
            ("DEFEND", "tactics.defend_base", self.tactics.maybe_defend_base),
            ("ECON", "economy.core_infra", self.economy.maybe_core_infra),
            ("DEFENSE", "defense.build_defense", self.defense.maybe_build_defense),
            ("AIR", "air_powers.build_airfield", self.air_powers.maybe_build_airfield),
            ("TECH", "army.upgrade", self.army.maybe_upgrade),
            ("PROMO", "air_powers.purchase_science", self.air_powers.maybe_purchase_science),
            ("POWER", "air_powers.fire_offensive_power", self.air_powers.maybe_fire_offensive_power),
            ("SCOUT", "air_powers.scout_scan", self.air_powers.maybe_scout_scan),
            ("ARMY", "army.produce_ground", self.army.maybe_produce_ground),
            ("AIR", "air_powers.produce_aircraft", self.air_powers.maybe_produce_aircraft),
            ("DEFENSE", "defense.garrison", self.defense.maybe_garrison),
            ("ECON", "economy.capture_or_hack", self.economy.maybe_capture_or_hack),
            ("DEFENSE", "defense.repair", self.defense.maybe_repair),
            ("AIR", "air_powers.air_strike", self.air_powers.maybe_air_strike),
            ("STAGE", "tactics.stage_forward", self.tactics.maybe_stage_forward),
            ("SCOUT", "tactics.scout_probe", self.tactics.maybe_scout_probe),
            ("PUSH", "tactics.push_or_ferry", self.tactics.maybe_push_or_ferry),
            ("PATROL", "tactics.mid_map_patrol", self.tactics.maybe_mid_map_patrol),
        )

        actions: list[dict[str, Any]] = []
        for phase, subsystem, fn in candidates:
            if len(actions) >= self.apm.max_orders_per_step:
                break
            log_before = len(self.log)
            cash_before = int(ctx["cash"])
            act = fn(ctx)
            if act is not None:
                actions.append(act)
                new_notes = [str(entry["action"]) for entry in self.log[log_before:]]
                note_text = new_notes[-1] if new_notes else f"{act.get('type', 'action')} {act.get('verb') or act.get('template') or ''}".strip()
                why = self._build_decision_why(ctx, status, cash_before, phase, subsystem, note_text)
                self._record_decision(
                    frame=frame,
                    phase=phase,
                    subsystem=subsystem,
                    note=note_text,
                    why=why,
                    action=act,
                    cash=cash_before,
                    army_cnt=int(ctx["army_cnt"]),
                    mobile_combat_cnt=int(ctx["mobile_combat_cnt"]),
                    wave_u=wave_u,
                )

        self.apm.commit_orders(len(actions))
        self._sync_stats(frame)
        step_frames = self.apm.next_step_frames(frame, in_combat=(wave_u > 0), pushing=self.tactics.pushing)

        cmd: dict[str, Any] = {"sequence": self.seq, "command": "step", "frames": step_frames}
        if actions:
            cmd["appendActions"] = actions
        return cmd

    def _build_decision_why(
        self,
        ctx: dict[str, Any],
        status: dict[str, Any],
        cash_before: int,
        phase: str,
        subsystem: str,
        note: str,
    ) -> str:
        parts = [f"cash=${cash_before}"]
        if ctx["wave_u"] > 0:
            parts.append(f"wave={ctx['wave_u']}u")
        if subsystem == "economy.core_infra" or phase in ("ECON", "DEFENSE"):
            parts.append(f"idle_b={ctx['idle_builders']}")
            if self.g["faction"] != "gla" and "powerProduction" in status and "powerConsumption" in status:
                parts.append(f"pwr={status['powerProduction']}/{status['powerConsumption']}")
            if int(ctx.get("emergency_reserve", 0)) > 0:
                parts.append(f"emerg=${int(ctx['emergency_reserve'])}")
            elif int(ctx.get("save_reserve", 0)) > 0:
                parts.append(f"save=${int(ctx['save_reserve'])}")
        else:
            parts.append(f"army={ctx['army_cnt']}(mob={ctx['mobile_combat_cnt']})")
        if ctx.get("pushing") or note.startswith(("push ", "push_hole ", "push_focus ", "regroup_pullback ", "blacklist_stuck_target ")):
            parts.append(f"push={'on' if ctx.get('pushing') else 'off'}")
        return " ".join(parts)

    def _record_decision(
        self,
        *,
        frame: int,
        phase: str,
        subsystem: str,
        note: str,
        why: str,
        action: dict[str, Any] | None,
        cash: int,
        army_cnt: int,
        mobile_combat_cnt: int,
        wave_u: int,
    ) -> None:
        self.decisions.append(
            {
                "frame": frame,
                "timeSec": round(frame / 30.0, 2),
                "phase": phase,
                "subsystem": subsystem,
                "note": note,
                "why": why,
                "actionType": action.get("type") if action else "quit",
                "verb": action.get("verb") if action else None,
                "template": action.get("template") if action else None,
                "specialPower": action.get("specialPower") if action else None,
                "pos": action.get("pos") if action else None,
                "cash": cash,
                "armyCount": army_cnt,
                "mobileCombatCount": mobile_combat_cnt,
                "waveUnits": wave_u,
                "realizedApm": self.apm.realized_apm(frame),
            }
        )

    def _sync_stats(self, frame: int) -> None:
        self.stats["totalOrders"] = self.apm.total_orders
        self.stats["realizedApm"] = self.apm.realized_apm(frame)

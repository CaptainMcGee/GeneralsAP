"""Economy, builders, harvesters, power, expansions, secondary income & tech capture."""

from __future__ import annotations

from typing import Any

from .config import cc_offset, distance


class EconomyManager:
    """Steady macro controller matching a relaxed Medium-AI human player."""

    def __init__(self, g: dict[str, Any], m: dict[str, Any], groups: set[str], mode: str, upgrade_mode: str):
        self.g = g
        self.m = m
        self.faction = g["faction"]
        self.groups = groups
        self.mode = mode
        self.upgrade_mode = upgrade_mode

        self.last_build_frame = -9999
        self.last_builder_train_frame = -9999
        self.last_harvester_train_frame = -9999
        self.last_supply_attempt_frame = -9999
        self.last_expand_attempt_frame = -9999
        self.expand_attempts = 0
        self.last_hacker_frame = -9999
        self.last_hack_order_frame = -9999
        self.last_capture_attempt: dict[int, int] = {}
        self.capture_attempt_count: dict[int, int] = {}
        self.capture_upgrade_queued = False
        self.did_initial_dozer_order = False
        self.build_slots = 0
        self.build_retry_idx: dict[str, int] = {}

    def _pick_offset(self, key: str, ring: list[tuple[float, float]]) -> dict[str, Any]:
        idx = self.build_retry_idx.get(key, 0)
        self.build_retry_idx[key] = idx + 1
        fwd, rgt = ring[idx % len(ring)]
        return cc_offset(self.m, fwd, rgt)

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
        return cc_offset(self.m, fwd, rgt)

    def _next_alt_offset(self, count: int) -> dict[str, Any]:
        ring = [(-220, 90), (-290, 140), (-220, 210), (-300, 20)]
        fwd, rgt = ring[count % len(ring)]
        return cc_offset(self.m, fwd, rgt)

    def _power_deficit_risk(
        self,
        all_structs: dict[str, int],
        status: dict[str, Any] | None = None,
        extra_margin: int = 2,
    ) -> bool:
        if self.faction == "gla":
            return False
        g = self.g
        pp_cnt = int(all_structs.get(g["power"], 0))
        if pp_cnt == 0:
            return True
        if status is not None and "powerProduction" in status and "powerConsumption" in status:
            return (
                (not bool(status.get("hasSufficientPower", True)))
                or (int(status["powerProduction"]) <= int(status["powerConsumption"]) + extra_margin)
            )
        draw = 0
        draw += int(all_structs.get(g["supply"], 0)) * 1
        draw += int(all_structs.get(g["rax"], 0)) * 1
        draw += int(all_structs.get(g["factory"], 0)) * 2
        draw += int(all_structs.get(g["airfield"], 0)) * 1 if g.get("airfield") else 0
        draw += int(all_structs.get(g["strategy"], 0)) * 2
        draw += int(all_structs.get(g["altMoney"], 0)) * 2
        draw += int(all_structs.get(g["defAA"], 0)) * 3
        draw += int(all_structs.get(g["defSec"], 0)) * 1 if self.faction == "usa" else 0
        draw += int(all_structs.get(g["superweapon"], 0)) * 10
        cap_per_pp = 5 if self.faction == "usa" else 8
        if self.g["key"] == "superweapon":
            cap_per_pp = 6
        return (pp_cnt * cap_per_pp) <= (draw + extra_margin)

    def maybe_urgent_builder(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        g = self.g
        frame = ctx["frame"]
        if ctx["builder_cnt"] > 0 or ctx["cc_cnt"] <= 0:
            return None
        if ctx["cash"] < g["builderCost"] or (frame - self.last_builder_train_frame) < 210:
            return None
        self.last_builder_train_frame = frame
        ctx["cash"] -= g["builderCost"]
        ctx["note"](f"urgent_rebuild_builder {g['builder']}")
        return {"type": "build", "template": g["builder"], "softFailOnQueue": True}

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

        # Strict idle-builder gate prevents interrupting Dozers/Workers mid-construction.
        build_gap = 210 if idle_builders >= 2 else 300
        can_build_struct = idle_builders > 0 and ((frame - self.last_build_frame) >= build_gap)

        def emit_struct(tmpl: str, pos: dict[str, Any], cost: int, label: str, tag: str = "") -> dict[str, Any]:
            self.last_build_frame = frame
            ctx["cash"] -= cost
            ctx["idle_builders"] = max(0, ctx["idle_builders"] - 1)
            self.build_slots += 1
            eff_pos = pos
            if eff_pos.get("anchor") == "local_cc" and ctx["cc_cnt"] <= 0:
                ax, ay = ctx["base_anchor"]
                eff_pos = {"x": round(ax + float(eff_pos.get("dx", 0.0)), 1), "y": round(ay + float(eff_pos.get("dy", 0.0)), 1)}
            act: dict[str, Any] = {
                "type": "build",
                "template": tmpl,
                "pos": eff_pos,
                "instantComplete": False,
                "autoFindLocation": True,
                "requireIdleBuilder": True,
                "softFailOnPlacement": True,
            }
            if tag:
                act["tag"] = tag
            ctx["note"](f"build {label} ({tmpl})")
            return act

        # 1. Opening Power / Supply / Barracks
        if self.faction in ("usa", "china"):
            if can_build_struct and power_cnt == 0 and cash >= g["powerCost"]:
                return emit_struct(g["power"], self._next_power_offset(0), g["powerCost"], "pp_1", tag="pp_1")
            if (
                can_build_struct
                and supply_cnt == 0
                and power_done
                and (not dock_hazard or frame >= 900)
                and (frame - self.last_supply_attempt_frame >= 240)
                and cash >= g["supplyCost"]
            ):
                self.last_supply_attempt_frame = frame
                return emit_struct(g["supply"], {"x": pdx, "y": pdy}, g["supplyCost"], "supply_main", tag="supply_main")
            if can_build_struct and rax_cnt == 0 and power_done and cash >= g["raxCost"]:
                return emit_struct(g["rax"], cc_offset(m, -20, 200), g["raxCost"], "rax_1", tag="rax_1")
        else:
            if not self.did_initial_dozer_order and builder_cnt < 3 and cc_cnt > 0 and cash >= g["builderCost"] + 500:
                self.did_initial_dozer_order = True
                self.last_builder_train_frame = frame
                ctx["cash"] -= g["builderCost"]
                ctx["note"](f"train opening worker ({g['builder']})")
                return {"type": "build", "template": g["builder"], "softFailOnQueue": True}
            # Mid-game GLA recovery: if SupplyStash AND Barracks are both lost after a raid,
            # rebuild SupplyStash first so Workers immediately resume income instead of retrying rax_1.
            if (
                can_build_struct
                and supply_cnt == 0
                and frame >= 3600
                and (frame - self.last_supply_attempt_frame >= 240)
                and cash >= g["supplyCost"]
            ):
                self.last_supply_attempt_frame = frame
                return emit_struct(g["supply"], {"x": pdx, "y": pdy}, g["supplyCost"], "supply_main", tag="supply_main")
            rax_ring = (
                [(-40, -180), (-140, -120), (80, -210), (-180, 40)]
                if dock_hazard
                else [(140, 80), (40, -190), (-140, 140), (190, -80), (-80, 220)]
            )
            if can_build_struct and rax_cnt == 0 and cash >= g["raxCost"]:
                return emit_struct(g["rax"], self._pick_offset("rax_1", rax_ring), g["raxCost"], "rax_1", tag="rax_1")
            if (
                can_build_struct
                and supply_cnt == 0
                and (not dock_hazard or frame >= 900)
                and (frame - self.last_supply_attempt_frame >= 240)
                and cash >= g["supplyCost"]
            ):
                self.last_supply_attempt_frame = frame
                return emit_struct(g["supply"], {"x": pdx, "y": pdy}, g["supplyCost"], "supply_main", tag="supply_main")

        # 2. Extra builders (2 Dozers for USA/China, 6-7 Workers for GLA)
        target_builders = 2 if self.faction in ("usa", "china") else (7 if not is_hold_only else 6)
        allow_extra_builder = (
            cc_cnt > 0
            and builder_cnt < target_builders
            and (frame - self.last_builder_train_frame) >= (210 if self.faction == "gla" else 450)
            and cash >= g["builderCost"] + (900 if tight_opening else 200)
            and supply_done
            and (
                self.faction == "gla"
                or (not tight_opening and rax_cnt >= 1)
                or income >= 2000
                or cash >= 2200
            )
        )
        if allow_extra_builder and (wave_u == 0 or builder_cnt < 2):
            self.last_builder_train_frame = frame
            ctx["cash"] -= g["builderCost"]
            ctx["note"](f"train builder #{builder_cnt + 1} ({g['builder']})")
            return {"type": "build", "template": g["builder"], "softFailOnQueue": True}

        # 3. Harvester saturation (USA Chinooks / China Supply Trucks)
        harv_tmpl = g.get("harvester", "")
        harv_cost = int(g.get("harvesterCost", 0))
        if harv_tmpl and supply_done_cnt >= 1 and harv_cost > 0:
            max_harv = 4 if self.faction == "usa" else 5
            target_harv = min(max_harv, 2 * supply_done_cnt)
            if (
                ctx["harvester_cnt"] < target_harv
                and (frame - self.last_harvester_train_frame) >= 420
                and cash >= harv_cost + (500 if tight_opening else 250)
                and (wave_u == 0 or ctx["harvester_cnt"] < 2)
            ):
                self.last_harvester_train_frame = frame
                ctx["cash"] -= harv_cost
                ctx["note"](f"train harvester #{ctx['harvester_cnt'] + 1}/{target_harv} ({harv_tmpl})")
                return {"type": "build", "template": harv_tmpl, "softFailOnQueue": True}

        # 4. Proactive Power Plants (USA/China) using real Energy telemetry when available.
        sw_margin = 10 if ("Shared_Superweapons" in self.groups and strat_done and sw_cnt == 0) else 2
        if can_build_struct and self.faction in ("usa", "china") and power_done and self._power_deficit_risk(all_s, status=ctx.get("status"), extra_margin=sw_margin):
            if cash >= g["powerCost"] + 150 and power_cnt < 14:
                return emit_struct(g["power"], self._next_power_offset(power_cnt), g["powerCost"], f"pp_{power_cnt + 1}")

        # Emergency economic lifeline: ALWAYS enforced unconditionally in army/defense/air_powers.
        # Separates mandatory rebuilds from optional milestone saving so lost ArmsDealers/Harvesters
        # never get starved by cheap infantry spam.
        harv_tmpl = g.get("harvester", "")
        harv_cost = int(g.get("harvesterCost", 0))
        emergency_reserve = 0
        if harv_tmpl and supply_done_cnt >= 1 and ctx["harvester_cnt"] == 0 and harv_cost > 0:
            emergency_reserve = harv_cost
            if cash >= harv_cost and (frame - self.last_harvester_train_frame) >= 240:
                self.last_harvester_train_frame = frame
                ctx["cash"] -= harv_cost
                ctx["emergency_reserve"] = emergency_reserve
                ctx["save_reserve"] = 0
                ctx["note"](f"emergency_harvester ({harv_tmpl})")
                return {"type": "build", "template": harv_tmpl, "softFailOnQueue": True}
        elif supply_cnt == 0 and power_done:
            emergency_reserve = g["supplyCost"]
        elif rax_cnt == 0 and power_done:
            emergency_reserve = g["raxCost"]
        elif supply_done and "Shared_WarFactoriesArmsDealers" in self.groups and fac_cnt == 0:
            emergency_reserve = g["factoryCost"]

        sd_dist = distance(sdx, sdy, m["pStart"][0], m["pStart"][1])
        sd_enemy_dist = distance(sdx, sdy, m["enemyCenter"][0], m["enemyCenter"][1])
        pd_sd_dist = distance(sdx, sdy, pdx, pdy)
        supply_2_eligible = (
            not is_hold_only
            and not bool(m.get("waterBarrier"))
            and supply_cnt == 1
            and power_done
            and self.expand_attempts < 2
            and pd_sd_dist >= 220.0
            and sd_dist >= 220.0
            and sd_dist <= 1550.0
            and sd_enemy_dist >= 900.0
        )

        # Milestone saving: separate single-dock urgency from 2-dock Tier-2 siege buildup so
        # Strategy + AltMoney complete before dry docks starve, and Siege tanks/artillery field
        # before saving $5,000 for a Superweapon.
        # Guard: NEVER hold save_reserve > 0 while under attack (wave_u > 0), when CC is hurt
        # (< 90% HP), or when mobile combat force is thin (< 6) — prevents single-dock maps from
        # starving base/army rebuilds during active waves.
        save_reserve = 0
        is_win_mode = self.mode in ("win_no_sw", "win_full", "win_sw")
        veh_combat_cnt = int(ctx.get("veh_combat_cnt", 0))
        ground_siege_cnt = int(ctx.get("ground_siege_cnt", 0))
        mobile_cnt = int(ctx.get("mobile_combat_cnt", ctx["army_cnt"]))
        cc_hp_pct = float(ctx.get("cc_hp_pct", float((ctx.get("status") or {}).get("commandCenterHpPct", 100.0))))
        home_boxes = int(ctx.get("home_supply_boxes", -1))
        home_supply_low = (0 <= home_boxes <= 140)
        single_dock_map = (not supply_2_eligible) and (supply_cnt <= 1)
        safe_to_save = (wave_u == 0) and (cc_hp_pct >= 90.0) and (mobile_cnt >= 6)
        if emergency_reserve == 0 and not is_hold_only and core_defenses_up and safe_to_save:
            strat_req_g = "Shared_BaseDefenses" if self.faction == "china" else "Shared_StrategyBuildings"
            target_alt = 1 if self.faction == "china" else 3
            hacker_tmpl_m = g.get("hacker", "")
            hacker_cnt_m = int(ctx["army_tmpls"].get(hacker_tmpl_m, 0)) if hacker_tmpl_m else 0
            china_hackers_ok = (self.faction != "china") or (not hacker_tmpl_m) or (hacker_cnt_m >= 4)
            alt_urgent = is_win_mode and (home_supply_low or (single_dock_map and frame >= 7200))
            siege_ready = (
                ground_siege_cnt >= 2
                or g.get("siege") == g.get("heli")
                or ("Shared_Artillery" not in self.groups and "Tank" not in str(g.get("siege", "")))
            )
            sw_army_ready = (
                (mobile_cnt >= 12 and (ground_siege_cnt >= 3 or g.get("siege") == g.get("heli")))
                or cash >= int(g["superweaponCost"] * 0.65)
            )
            if supply_2_eligible and fac_done:
                save_reserve = g["supplyCost"]
            elif (
                fac_done
                and strat_cnt == 0
                and strat_req_g in self.groups
            ):
                save_reserve = g["strategyCost"]
            elif (
                strat_done
                and "Shared_AltMoneyBuildings" in self.groups
                and alt_cnt < (target_alt if alt_urgent else min(2, target_alt))
                and (single_dock_map or alt_urgent or siege_ready)
            ):
                save_reserve = g["altMoneyCost"]
            elif (
                strat_done
                and "Shared_Superweapons" in self.groups
                and sw_cnt < 1
                and (alt_done or "Shared_AltMoneyBuildings" not in self.groups)
                and (not (alt_urgent and alt_cnt < target_alt and "Shared_AltMoneyBuildings" in self.groups))
                and china_hackers_ok
                and sw_army_ready
            ):
                save_reserve = g["superweaponCost"]

        ctx["emergency_reserve"] = emergency_reserve
        ctx["save_reserve"] = save_reserve

        # 5. War Factory / Arms Dealer (build 1st once supply is done; defense-first gate holds tech/expansion after)
        fac_1_ring = [(-20, 230), (120, 220), (-140, 220), (-40, -240), (160, -180)]
        if (
            can_build_struct
            and "Shared_WarFactoriesArmsDealers" in self.groups
            and supply_done
            and fac_cnt == 0
            and cash >= g["factoryCost"] + 100
        ):
            return emit_struct(g["factory"], self._pick_offset("fac_1", fac_1_ring), g["factoryCost"], "fac_1", tag="fac_1")

        # Defense-first gate: ensure core turrets + bunker/firebase/tunnel are placed before expansion/tech/alt money.
        if not core_defenses_up and "Shared_BaseDefenses" in self.groups:
            return None

        # 6. Second Supply Dock expansion (BEFORE StrategyCenter on safe land maps for early $4,800+/min)
        if (
            can_build_struct
            and supply_2_eligible
            and fac_done
            and (frame >= 1800 or cash >= 2200)
            and (frame - self.last_expand_attempt_frame) >= 600
            and wave_u == 0
            and cash >= g["supplyCost"] + 150
        ):
            self.last_expand_attempt_frame = frame
            self.expand_attempts += 1
            return emit_struct(g["supply"], {"x": sdx, "y": sdy}, g["supplyCost"], "supply_2", tag="supply_2")

        # 7. Tech / Strategy Center / Propaganda Center / Palace
        strat_req = "Shared_BaseDefenses" if self.faction == "china" else "Shared_StrategyBuildings"
        strat_ring = [(-140, -140), (-220, -40), (-80, -250), (-250, 90)]
        if (
            can_build_struct
            and strat_req in self.groups
            and fac_done
            and strat_cnt == 0
            and cash >= g["strategyCost"] + 150
        ):
            return emit_struct(g["strategy"], self._pick_offset("strat_1", strat_ring), g["strategyCost"], "strat_1", tag="strat_1")

        # 8. Second War Factory / Arms Dealer for faster replenishment in mid/late game
        fac_2_ring = [(-120, 310), (40, 320), (-240, 260), (140, 260)]
        if (
            can_build_struct
            and not is_hold_only
            and "Shared_WarFactoriesArmsDealers" in self.groups
            and fac_done
            and fac_cnt == 1
            and frame >= 5400
            and wave_u == 0
            and cash >= g["factoryCost"] + 1500
        ):
            return emit_struct(g["factory"], self._pick_offset("fac_2", fac_2_ring), g["factoryCost"], "fac_2", tag="fac_2")

        # 9. Secondary Income Buildings (3 Drop Zones / 3 Black Markets / 1 Internet Center)
        if can_build_struct and "Shared_AltMoneyBuildings" in self.groups and strat_done and not is_hold_only:
            target_alt = 1 if self.faction == "china" else 3
            alt_urgent = is_win_mode and (home_supply_low or (single_dock_map and frame >= 7200))
            pad = 150 if (alt_urgent or alt_cnt < min(2, target_alt)) else 400
            if alt_cnt < target_alt and cash >= g["altMoneyCost"] + pad:
                alt_ring = [(-220, 90), (-290, 140), (-220, 210), (-300, 20), (-340, -140), (-160, 260)]
                return emit_struct(g["altMoney"], self._pick_offset(f"alt_{alt_cnt + 1}", alt_ring), g["altMoneyCost"], f"alt_{alt_cnt + 1}")

        # 10. Superweapon (2 Particle Cannons for USA superweapon general, 1 for others)
        sw_ring = [(-260, -100), (-360, -180), (-310, 60), (-220, -240), (-390, -40)]
        if (
            can_build_struct
            and "Shared_Superweapons" in self.groups
            and strat_done
            and wave_u == 0
        ):
            sw_target = 2 if g["key"] == "superweapon" else 1
            pad = 150 if sw_cnt == 0 else 700
            if sw_cnt < sw_target and cash >= g["superweaponCost"] + pad:
                return emit_struct(g["superweapon"], self._pick_offset(f"sw_{sw_cnt + 1}", sw_ring), g["superweaponCost"], f"sw_{sw_cnt + 1}", tag=f"sw_{sw_cnt + 1}")

        # 11. China Hackers (priority boost once InternetCenter is up so hackers print cash permanently!)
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
            target_hackers = (10 if (is_win_mode and home_supply_low) else 8) if alt_done else 3
            h_gap = 240 if (is_win_mode and home_supply_low and alt_done) else 360
            h_pad = 150 if alt_done else 750
            if hacker_cnt < target_hackers and cash >= g["hackerCost"] + h_pad and (frame - self.last_hacker_frame) >= h_gap:
                self.last_hacker_frame = frame
                ctx["cash"] -= g["hackerCost"]
                ctx["note"](f"train hacker #{hacker_cnt + 1}")
                return {"type": "build", "template": hacker_tmpl, "softFailOnQueue": True}

        return None

    def maybe_capture_or_hack(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        g = self.g
        frame = ctx["frame"]
        rax_done = int(ctx["done_structs"].get(g["rax"], 0)) >= 1
        army_tmpls = ctx["army_tmpls"]
        wave_u = ctx["wave_u"]

        hacker_tmpl = g.get("hacker", "")
        if self.faction == "china" and hacker_tmpl and int(army_tmpls.get(hacker_tmpl, 0)) > 0:
            garrisoned_hackers = sum(
                int(b.get("count", 0))
                for b in ctx["garrisonable"]
                if b.get("owner") == "local" and "InternetCenter" in str(b.get("template", ""))
            )
            loose_hackers = max(0, int(army_tmpls.get(hacker_tmpl, 0)) - garrisoned_hackers)
            if loose_hackers > 0 and (frame - self.last_hack_order_frame) >= 900:
                ic = next(
                    (
                        b for b in ctx["garrisonable"]
                        if b.get("owner") == "local"
                        and "InternetCenter" in str(b.get("template", ""))
                        and int(b.get("openSlots", 0)) > 0
                    ),
                    None,
                )
                self.last_hack_order_frame = frame
                if ic is not None:
                    ctx["note"](f"hackers enter InternetCenter id={ic['objectId']}")
                    return {
                        "type": "command",
                        "verb": "enter",
                        "template": hacker_tmpl,
                        "excludeGarrisoned": True,
                        "maxCount": int(ic["openSlots"]),
                        "targetObjectId": int(ic["objectId"]),
                        "allowEmptySelector": True,
                        "allowMissingTarget": True,
                    }
                ctx["note"]("hackers hack_internet")
                return {
                    "type": "command",
                    "verb": "hack_internet",
                    "template": hacker_tmpl,
                    "excludeGarrisoned": True,
                    "idleOnly": True,
                    "allowEmptySelector": True,
                    "allowUnable": True,
                }

        has_cap = bool(ctx["status"].get("hasCaptureUpgrade", False))
        if (
            not has_cap
            and not self.capture_upgrade_queued
            and self.upgrade_mode == "legacy"
            and "Upgrade_CaptureBuilding" in self.groups
            and rax_done
            and wave_u == 0
            and frame >= 2400
            and ctx["cash"] >= 1300
        ):
            has_target = any(tb.get("owner") != "local" for tb in ctx["tech_buildings"])
            if has_target:
                self.capture_upgrade_queued = True
                ctx["cash"] -= 1000
                ctx["note"]("upgrade Upgrade_InfantryCaptureBuilding")
                return {"type": "upgrade", "upgrade": "Upgrade_InfantryCaptureBuilding"}

        if has_cap and int(army_tmpls.get(g["rifle"], 0)) > 0 and ctx["ungarrisoned_inf"] >= 1 and wave_u == 0 and frame >= 2100:
            anchor = ctx["base_anchor"]
            max_dist = 2400.0 if ctx["pushing"] else 1600.0
            candidates = []
            for tb in ctx["tech_buildings"]:
                if tb.get("owner") not in ("neutral", "other"):
                    continue
                tid = int(tb["objectId"])
                if self.capture_attempt_count.get(tid, 0) >= 2:
                    continue
                if (frame - self.last_capture_attempt.get(tid, -9999)) < 1800:
                    continue
                d = distance(anchor[0], anchor[1], float(tb["x"]), float(tb["y"]))
                if d <= max_dist:
                    candidates.append((d, tb))
            if candidates:
                candidates.sort(key=lambda item: item[0])
                _, tb = candidates[0]
                tid = int(tb["objectId"])
                self.last_capture_attempt[tid] = frame
                self.capture_attempt_count[tid] = self.capture_attempt_count.get(tid, 0) + 1
                ctx["note"](f"capture {tb['template']} id={tid}")
                return {
                    "type": "command",
                    "verb": "capture",
                    "template": g["rifle"],
                    "excludeGarrisoned": True,
                    "canCaptureOnly": True,
                    "maxCount": 1,
                    "targetObjectId": tid,
                    "allowEmptySelector": True,
                    "allowMissingTarget": True,
                    "allowUnable": True,
                }
        return None

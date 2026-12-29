"""Live standing-army replenishment & combat upgrades (never lifetime caps)."""

from __future__ import annotations

from typing import Any


class ArmyManager:
    """Continuously replenishes live standing army templates up to balanced targets."""

    def __init__(
        self,
        g: dict[str, Any],
        m: dict[str, Any],
        groups: set[str],
        mode: str,
        upgrade_mode: str,
        map_key: str = "",
    ):
        self.g = g
        self.m = m
        self.map_key = map_key
        self.faction = g["faction"]
        self.groups = groups
        self.mode = mode
        self.upgrade_mode = upgrade_mode

        self.last_rax_frame = -9999
        self.last_fac_frame = -9999
        self.did_upgrades: set[str] = set()

    def maybe_upgrade(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        if self.upgrade_mode != "legacy":
            return None
        g = self.g
        done_s = ctx["done_structs"]
        if int(done_s.get(g["strategy"], 0)) < 1 or ctx["wave_u"] > 0:
            return None
        prod_ready = {
            "fac": int(done_s.get(g["factory"], 0)) >= 1,
            "strat": int(done_s.get(g["strategy"], 0)) >= 1,
            "alt": int(done_s.get(g["altMoney"], 0)) >= 1 and "Shared_AltMoneyBuildings" in self.groups,
            "sw": int(done_s.get(g["superweapon"], 0)) >= 1 and "Shared_Superweapons" in self.groups,
        }
        for upg, cost, req_grp, prod_key in g.get("upgrades", []):
            if upg in self.did_upgrades:
                continue
            if req_grp in self.groups and prod_ready.get(prod_key, False) and ctx["cash"] >= cost + 250:
                self.did_upgrades.add(upg)
                ctx["cash"] -= cost
                ctx["note"](f"upgrade {upg}")
                return {"type": "upgrade", "upgrade": upg}
        return None

    def maybe_produce_ground(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        g = self.g
        frame = ctx["frame"]
        cash = ctx["cash"]
        done_s = ctx["done_structs"]
        army = ctx["army_tmpls"]
        is_hold_only = self.mode in ("baseline", "def_only", "def_rpg")
        is_win_mode = self.mode in ("win_no_sw", "win_full", "win_sw")
        buffer = 150

        rax_done = int(done_s.get(g["rax"], 0)) >= 1
        fac_done = int(done_s.get(g["factory"], 0)) >= 1
        strat_done = int(done_s.get(g["strategy"], 0)) >= 1

        live_rifle = int(army.get(g["rifle"], 0))
        live_rocket = int(army.get(g["rocket"], 0))
        live_aa = int(army.get(g["mobileAA"], 0))
        live_front = int(army.get(g["frontline"], 0))
        live_siege = int(army.get(g["siege"], 0)) if g.get("siege") != g.get("heli") else 0
        radar_tmpl = g.get("radar", "")
        live_radar = int(army.get(radar_tmpl, 0)) if radar_tmpl else 0
        garrisoned_inf = int(ctx["garrisoned_inf_cnt"])

        if self.mode == "baseline":
            rifle_tgt, rocket_tgt, aa_tgt, front_tgt, siege_tgt = 12, 0, 0, 0, 0
        elif self.mode == "def_only":
            rifle_tgt, rocket_tgt, aa_tgt, front_tgt, siege_tgt = 10 + garrisoned_inf, 0, 0, 0, 0
        elif self.mode == "def_rpg":
            rifle_tgt, rocket_tgt, aa_tgt, front_tgt, siege_tgt = 3, 12 + garrisoned_inf, 0, 0, 0
        elif is_win_mode:
            rifle_tgt, rocket_tgt, aa_tgt, front_tgt, siege_tgt = 4, 8 + garrisoned_inf, 5, 10, 7
        else:
            rifle_tgt, rocket_tgt, aa_tgt, front_tgt, siege_tgt = 4, 7 + garrisoned_inf, 3, 6, 3

        # Surplus-cash boost so rich mid/late economies convert cash into overwhelming army mass.
        if cash >= 2200 and not is_hold_only:
            rocket_tgt = max(rocket_tgt, 12 + garrisoned_inf)
            aa_tgt = max(aa_tgt, 7)
            front_tgt = max(front_tgt, 16)
            siege_tgt = max(siege_tgt, 10)

        emergency_reserve = int(ctx.get("emergency_reserve", 0))
        save_reserve = int(ctx.get("save_reserve", 0))
        spendable_cash = max(0, cash - emergency_reserve - save_reserve)

        if fac_done and (frame - self.last_fac_frame) >= 105 and not is_hold_only:
            mobile_aa_ok = (not g.get("mobileAAReqStrat") or strat_done) and (
                "Shared_MachineGunVehicles" in self.groups
                or "Shared_MiscVehicles" in self.groups
                or "Shared_InfantryVehicles" in self.groups
            )
            front_is_tank = "Tank" in g["frontline"]
            front_ok = ("Shared_Tanks" in self.groups) if front_is_tank else ("Shared_InfantryVehicles" in self.groups)
            siege_is_ground = (g.get("siege") != g.get("heli"))
            siege_grp = "Shared_Tanks" if "Tank" in str(g.get("siege", "")) else "Shared_Artillery"
            siege_ok = siege_is_ground and strat_done and (siege_grp in self.groups)

            det_tmpl = radar_tmpl if self.faction == "gla" else g.get("detector", "")
            det_is_veh = bool(det_tmpl) and det_tmpl not in (g.get("heli"), g.get("jet"), g.get("altJet"))
            det_live = int(army.get(det_tmpl, 0)) if det_tmpl else 0
            det_cost = int(g.get("radarCost", 550) if self.faction == "gla" else g.get("mobileAACost", 1500))
            against_stealth = is_win_mode and self.map_key == "stealth"
            det_goal = 2 if (against_stealth and self.faction == "gla") else 1
            det_unlocked = (
                (self.faction == "gla" and "Upgrade_Radar" in self.groups and (live_aa >= 1 or frame >= 2100))
                or (self.faction != "gla" and strat_done and det_tmpl == g.get("mobileAA") and mobile_aa_ok)
            )
            if det_is_veh and det_unlocked and det_live < det_goal and spendable_cash >= det_cost + buffer:
                self.last_fac_frame = frame
                ctx["cash"] -= det_cost
                ctx["note"](f"train detector {det_tmpl}")
                return {"type": "build", "template": det_tmpl, "softFailOnQueue": True}

            # Balanced War Factory order so mobileAA never starves frontline tanks/siege:
            # 1) minimum AA/detector floor (3 vs stealth in Win mode, else 2), 2) minimum frontline floor (4),
            # 3) anti-defense siege units (boosted in Win mode so armies bring artillery), 4) rest of frontline/AA.
            aa_floor = 3 if (against_stealth and self.faction in ("china", "usa") and mobile_aa_ok) else 2
            if mobile_aa_ok and live_aa < min(aa_floor, aa_tgt) and spendable_cash >= g["mobileAACost"] + buffer:
                self.last_fac_frame = frame
                ctx["cash"] -= g["mobileAACost"]
                ctx["note"](f"replenish mobileAA ({live_aa}/{aa_tgt}) {g['mobileAA']}")
                return {"type": "build", "template": g["mobileAA"], "softFailOnQueue": True}
            front_floor = 2 if (is_win_mode and siege_ok and live_siege < 2) else 4
            if front_ok and live_front < min(front_floor, front_tgt) and spendable_cash >= g["frontlineCost"] + buffer:
                self.last_fac_frame = frame
                ctx["cash"] -= g["frontlineCost"]
                ctx["note"](f"replenish frontline ({live_front}/{front_tgt}) {g['frontline']}")
                return {"type": "build", "template": g["frontline"], "softFailOnQueue": True}
            if siege_ok and live_siege < siege_tgt and (live_front >= (2 if is_win_mode else 3) or spendable_cash >= g["siegeCost"] + 300):
                if spendable_cash >= g["siegeCost"] + buffer:
                    self.last_fac_frame = frame
                    ctx["cash"] -= g["siegeCost"]
                    ctx["note"](f"replenish siege ({live_siege}/{siege_tgt}) {g['siege']}")
                    return {"type": "build", "template": g["siege"], "softFailOnQueue": True}
                if live_front >= 8:
                    return None
            if front_ok and live_front < front_tgt and spendable_cash >= g["frontlineCost"] + buffer:
                self.last_fac_frame = frame
                ctx["cash"] -= g["frontlineCost"]
                ctx["note"](f"replenish frontline ({live_front}/{front_tgt}) {g['frontline']}")
                return {"type": "build", "template": g["frontline"], "softFailOnQueue": True}
            if mobile_aa_ok and live_aa < aa_tgt and spendable_cash >= g["mobileAACost"] + buffer:
                self.last_fac_frame = frame
                ctx["cash"] -= g["mobileAACost"]
                ctx["note"](f"replenish mobileAA ({live_aa}/{aa_tgt}) {g['mobileAA']}")
                return {"type": "build", "template": g["mobileAA"], "softFailOnQueue": True}

        # Don't let cheap Barracks infantry starve tanks/vehicles or eco saving once Factory is up!
        inf_save_for_veh = (
            fac_done
            and not is_hold_only
            and (live_aa + live_front + live_siege) < 6
            and (live_rocket + live_rifle) >= 5
            and spendable_cash < max(g["frontlineCost"], g["mobileAACost"]) + 200
        )
        if rax_done and (frame - self.last_rax_frame) >= 120 and not inf_save_for_veh:
            if (
                "Shared_RocketInfantry" in self.groups
                and live_rocket < rocket_tgt
                and spendable_cash >= g["rocketCost"] + buffer
            ):
                self.last_rax_frame = frame
                ctx["cash"] -= g["rocketCost"]
                ctx["note"](f"replenish rocket ({live_rocket}/{rocket_tgt}) {g['rocket']}")
                return {"type": "build", "template": g["rocket"], "softFailOnQueue": True}
            if live_rifle < rifle_tgt and spendable_cash >= g["rifleCost"] + buffer:
                self.last_rax_frame = frame
                ctx["cash"] -= g["rifleCost"]
                ctx["note"](f"replenish rifle ({live_rifle}/{rifle_tgt}) {g['rifle']}")
                return {"type": "build", "template": g["rifle"], "softFailOnQueue": True}

        return None

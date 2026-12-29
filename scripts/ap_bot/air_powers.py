"""Airfield/Aircraft management, honest shroud scans & non-forced Superweapon/General Powers."""

from __future__ import annotations

from typing import Any

from .config import MAP_LANDMARKS, cc_offset


class AirAndPowersManager:
    """Uses Airfields, Helis/Jets, scouting scans, and offensive powers honestly."""

    def __init__(
        self,
        g: dict[str, Any],
        m: dict[str, Any],
        map_key: str,
        groups: set[str],
        mode: str,
        promotion_mode: str = "earned",
    ):
        self.g = g
        self.m = m
        self.map_key = map_key
        self.faction = g["faction"]
        self.groups = groups
        self.mode = mode
        self.promotion_mode = promotion_mode

        self.last_airfield_frame = -9999
        self.last_aircraft_frame = -9999
        self.last_scan_frame = -9999
        self.last_power_frame = -9999
        self.last_sw_frame = -9999
        self.last_jet_strike_frame = -9999
        self.last_science_frame = -9999
        self.attempted_sciences: set[str] = set()
        self.scan_idx = 0
        self.airfield_retry_idx = 0
        self.current_power_target_id: int | None = None
        self.current_sw_target_id: int | None = None

    def maybe_purchase_science(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        """Spend earned General Promotion points on practical Rank 1-5 sciences (earned mode only)."""
        if self.promotion_mode != "earned":
            return None
        sci_pts = int(ctx.get("science_points", 0))
        if sci_pts < 1:
            return None
        frame = int(ctx["frame"])
        if frame < 90 or (frame - self.last_science_frame) < 240:
            return None
        rank_level = int(ctx.get("rank_level", 1))
        for min_rank, sci_name in self.g.get("earnedSciences", []):
            if sci_name in self.attempted_sciences:
                continue
            if int(min_rank) > rank_level:
                continue
            self.attempted_sciences.add(sci_name)
            self.last_science_frame = frame
            ctx["note"](f"purchase_science {sci_name}")
            return {
                "type": "upgrade",
                "science": sci_name,
                "softFailIfUnavailable": True,
            }
        return None

    def maybe_build_airfield(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        if self.faction not in ("usa", "china"):
            return None
        if "Shared_AirFields" not in self.groups:
            return None
        g = self.g
        if not g.get("airfield"):
            return None
        if ctx["idle_builders"] <= 0 or int(ctx["done_structs"].get(g["supply"], 0)) < 1:
            return None
        if not ctx["has_core_defenses"] and "Shared_BaseDefenses" in self.groups and g.get("siege") != g.get("heli") and not self.m.get("waterBarrier"):
            return None
        frame = ctx["frame"]
        if (frame - self.last_airfield_frame) < 420:
            return None
        air_cnt = int(ctx["all_structs"].get(g["airfield"], 0))
        want_air = 2 if (self.m.get("waterBarrier") and self.mode in ("win_no_sw", "win_full", "win_sw")) else 1
        if air_cnt >= want_air:
            return None
        fac_up = int(ctx["all_structs"].get(g["factory"], 0)) >= 1 or "Shared_WarFactoriesArmsDealers" not in self.groups
        if air_cnt == 0 and not fac_up:
            return None
        spendable = max(0, ctx["cash"] - int(ctx.get("emergency_reserve", 0)) - int(ctx.get("save_reserve", 0)))
        if air_cnt == 0 and not self.m.get("waterBarrier") and g.get("siege") != g.get("heli") and ctx["army_cnt"] < 10 and spendable < g["airfieldCost"] + 1200:
            return None
        if air_cnt == 1 and (frame < 7200 or spendable < g["airfieldCost"] + 1500):
            return None
        if spendable < g["airfieldCost"] + 250:
            return None
        self.last_airfield_frame = frame
        ctx["cash"] -= g["airfieldCost"]
        ctx["idle_builders"] = max(0, ctx["idle_builders"] - 1)
        air_ring = [
            (-100, 220),
            (-230, 280),
            (60, 290),
            (-280, -140),
            (-160, -280),
            (-360, 120),
        ]
        fwd, rgt = air_ring[(air_cnt + self.airfield_retry_idx) % len(air_ring)]
        self.airfield_retry_idx += 1
        off = cc_offset(self.m, fwd, rgt, anchor_xy=ctx["base_anchor"], use_absolute=(ctx["cc_cnt"] <= 0))
        ctx["note"](f"build airfield #{air_cnt + 1} ({g['airfield']})")
        return {
            "type": "build",
            "template": g["airfield"],
            "pos": off,
            "instantComplete": False,
            "autoFindLocation": True,
            "requireIdleBuilder": True,
            "softFailOnPlacement": True,
        }

    def maybe_produce_aircraft(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        if self.faction not in ("usa", "china"):
            return None
        g = self.g
        air_tmpl = g.get("airfield", "")
        if not air_tmpl:
            return None
        air_done_cnt = int(ctx["done_structs"].get(air_tmpl, 0))
        if air_done_cnt < 1:
            return None
        frame = ctx["frame"]
        if (frame - self.last_aircraft_frame) < 240:
            return None
        army = ctx["army_tmpls"]
        cash = max(0, ctx["cash"] - int(ctx.get("emergency_reserve", 0)) - int(ctx.get("save_reserve", 0)))
        is_win_mode = self.mode in ("win_no_sw", "win_full", "win_sw")
        on_water = bool(self.m.get("waterBarrier"))

        heli_tmpl = g.get("heli", "")
        if heli_tmpl and "Shared_ComanchesHelixes" in self.groups:
            live_heli = int(army.get(heli_tmpl, 0))
            heli_tgt = (6 if on_water else 4) if is_win_mode else 2
            if live_heli < heli_tgt and cash >= g["heliCost"] + 250:
                self.last_aircraft_frame = frame
                ctx["cash"] -= g["heliCost"]
                ctx["note"](f"train heli ({live_heli}/{heli_tgt}) {heli_tmpl}")
                return {"type": "build", "template": heli_tmpl, "softFailOnQueue": True}

        if "Shared_PlaneTypeAircraft" in self.groups:
            jet_tmpl = g.get("jet", "")
            alt_jet_tmpl = g.get("altJet", "")
            live_jets = int(army.get(jet_tmpl, 0)) + (int(army.get(alt_jet_tmpl, 0)) if alt_jet_tmpl else 0)
            pad_cap = air_done_cnt * 4
            want_jets = min(pad_cap, 6 if is_win_mode else 3)
            if live_jets < want_jets:
                strat_done = int(ctx["done_structs"].get(g["strategy"], 0)) >= 1
                if alt_jet_tmpl and strat_done and int(army.get(alt_jet_tmpl, 0)) < 2 and cash >= g["altJetCost"] + 300:
                    self.last_aircraft_frame = frame
                    ctx["cash"] -= g["altJetCost"]
                    ctx["note"](f"train altJet {alt_jet_tmpl}")
                    return {"type": "build", "template": alt_jet_tmpl, "softFailOnQueue": True}
                if jet_tmpl and cash >= g["jetCost"] + 250:
                    self.last_aircraft_frame = frame
                    ctx["cash"] -= g["jetCost"]
                    ctx["note"](f"train jet ({live_jets}/{want_jets}) {jet_tmpl}")
                    return {"type": "build", "template": jet_tmpl, "softFailOnQueue": True}
        return None

    def maybe_scout_scan(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        """Fire honest Spy Satellite / CIA Intelligence / Radar Van Scan to reveal enemy base."""
        frame = ctx["frame"]
        if (frame - self.last_scan_frame) < 900:
            return None
        ready = ctx["ready_powers"]
        if not ready:
            return None
        for sp in self.g.get("scoutPowers", []):
            if sp not in ready:
                continue
            if sp == "SpecialPowerRadarVanScan":
                det_tmpl = self.g.get("detector", "")
                if not det_tmpl or int(ctx["army_tmpls"].get(det_tmpl, 0)) <= 0:
                    continue
            lm = MAP_LANDMARKS.get(self.map_key, {})
            # On GLA water map, periodically scan sneak-attack beachhead first!
            if self.faction == "gla" and lm.get("glaSneakPos") and self.scan_idx % 3 == 0:
                sx, sy = lm["glaSneakPos"]
            else:
                pts = lm.get("enemyPerimeter") or [self.m["enemyCenter"]]
                sx, sy = pts[self.scan_idx % len(pts)]
            self.scan_idx += 1
            self.last_scan_frame = frame
            ctx["note"](f"scout_scan {sp} -> ({sx:.0f},{sy:.0f})")
            return {
                "type": "command",
                "verb": "special_power",
                "specialPower": sp,
                "pos": {"x": float(sx), "y": float(sy)},
                "softFailIfUnavailable": True,
            }
        return None

    def maybe_fire_offensive_power(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        """Fire unlocked, ready Superweapons & General Powers ONLY on revealed enemy structures (no force).

        Superweapons bypass the minor-power cooldown so a ready Particle Cannon, Nuke, or SCUD Storm
        never waits behind a Cluster Mines / Artillery Barrage call.
        """
        frame = ctx["frame"]
        ready = ctx["ready_powers"]
        vis_enemy = ctx["visible_enemy"]
        if not ready or not vis_enemy:
            return None

        for sp in self.g.get("offensivePowers", []):
            if sp not in ready:
                continue
            is_sw = ("ParticleUplinkCannon" in sp or "NeutronMissile" in sp or "ScudStorm" in sp)
            if is_sw:
                if (frame - self.last_sw_frame) < 90:
                    continue
                sticky = self.current_sw_target_id
            else:
                if (frame - self.last_power_frame) < 240:
                    continue
                sticky = self.current_power_target_id
            target = _pick_priority_enemy_structure(
                vis_enemy,
                is_superweapon=is_sw,
                sticky_target_id=sticky,
            )
            if target is None:
                return None
            tid = int(target["objectId"]) if "objectId" in target else None
            if is_sw:
                self.current_sw_target_id = tid
                self.last_sw_frame = frame
            else:
                self.current_power_target_id = tid
                self.last_power_frame = frame
            tx, ty = float(target["x"]), float(target["y"])
            ctx["note"](f"fire {sp} -> {target['template']} ({tx:.0f},{ty:.0f}, {target['shroud']})")
            return {
                "type": "command",
                "verb": "special_power",
                "specialPower": sp,
                "pos": {"x": tx, "y": ty},
                "softFailIfUnavailable": True,
            }
        return None

    def maybe_air_strike(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        """Send fixed-wing jets to strike revealed enemy structures or incoming heavy waves."""
        if self.faction not in ("usa", "china"):
            return None
        frame = ctx["frame"]
        is_win_mode = self.mode in ("win_no_sw", "win_full", "win_sw")
        strike_gap = 450 if is_win_mode else 750
        if (frame - self.last_jet_strike_frame) < strike_gap:
            return None
        army = ctx["army_tmpls"]
        jet_tmpl = self.g.get("jet", "")
        alt_jet_tmpl = self.g.get("altJet", "")
        if not jet_tmpl or (int(army.get(jet_tmpl, 0)) == 0 and int(army.get(alt_jet_tmpl, 0)) == 0):
            return None

        # Prefer defending base wave if under attack, otherwise strike revealed enemy structure.
        centroid = ctx["wave_centroid"]
        if ctx["wave_u"] >= 2 and centroid is not None:
            pos = {"x": float(centroid["x"]), "y": float(centroid["y"])}
            label = f"wave({pos['x']:.0f},{pos['y']:.0f})"
        else:
            target = _pick_priority_enemy_structure(
                ctx["visible_enemy"],
                is_superweapon=is_win_mode,
                sticky_target_id=self.current_power_target_id,
                min_y=(1650.0 if self.map_key == "superweapon" else None),
            )
            if target is None:
                return None
            self.current_power_target_id = int(target["objectId"]) if "objectId" in target else None
            pos = {"x": float(target["x"]), "y": float(target["y"])}
            label = f"{target['template']}"

        tmpl = alt_jet_tmpl if (alt_jet_tmpl and int(army.get(alt_jet_tmpl, 0)) >= 1) else jet_tmpl
        self.last_jet_strike_frame = frame
        ctx["note"](f"air_strike {tmpl} -> {label}")
        return {
            "type": "command",
            "verb": "attack_move",
            "template": tmpl,
            "pos": pos,
            "allowEmptySelector": True,
        }


def _pick_priority_enemy_structure(
    vis_enemy: list[dict[str, Any]],
    is_superweapon: bool = False,
    sticky_target_id: int | None = None,
    min_y: float | None = None,
) -> dict[str, Any] | None:
    eligible = [
        s for s in vis_enemy
        if float(s.get("hpPct", 0.0)) > 0.5
        and (
            s.get("countsForVictory", True)
            or s.get("isSuperweapon")
            or s.get("isProducer")
            or s.get("isDefense")
            or s.get("isRebuildHole")
        )
    ]
    if min_y is not None:
        island_eligible = [s for s in eligible if float(s.get("y", 0.0)) >= min_y]
        if island_eligible:
            eligible = island_eligible
    if not eligible:
        return None
    if sticky_target_id is not None:
        for s in eligible:
            if int(s.get("objectId", -1)) == sticky_target_id and (
                s.get("isSuperweapon")
                or "CommandCenter" in str(s.get("template", ""))
                or s.get("isProducer")
            ):
                return s

    def rank(s: dict[str, Any]) -> tuple[int, int, float]:
        shroud_rank = 0 if s.get("shroud") == "clear" else 1
        tname = str(s.get("template", ""))
        hp = float(s.get("hpPct", 100.0))
        is_cc = "CommandCenter" in tname
        is_soft_val = any(k in tname for k in ("SupplyCenter", "Airfield", "PowerPlant", "DropZone", "BlackMarket"))
        is_prod_struct = any(k in tname for k in ("WarFactory", "ArmsDealer", "Barracks", "Airfield", "SupplyCenter"))

        if is_superweapon:
            if s.get("isSuperweapon"):
                cat = 0
            elif is_prod_struct and not is_cc:
                cat = 1
            elif is_cc:
                cat = 2
            elif s.get("isDefense"):
                cat = 3
            elif s.get("countsForVictory", False):
                cat = 4
            else:
                cat = 5
            return (cat, shroud_rank, hp)

        # Tactical General Powers: finish wounded targets, crack turrets, hit soft eco/air structures.
        if hp < 85.0:
            cat = 0
        elif s.get("isDefense"):
            cat = 1
        elif is_soft_val:
            cat = 2
        elif is_prod_struct and not is_cc:
            cat = 3
        elif is_cc:
            cat = 4
        elif s.get("isRebuildHole"):
            cat = 5
        else:
            cat = 6
        return (cat, shroud_rank, hp)

    return min(eligible, key=rank)

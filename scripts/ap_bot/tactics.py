"""Pure Zero Hour tactical state machine: box-select defense, honest scout, full-army push & water ferry."""

from __future__ import annotations

from typing import Any

from .air_powers import _pick_priority_enemy_structure
from .config import MAP_LANDMARKS, cc_offset, distance


def _eligible_enemy_structures(vis_enemy: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep only living enemy faction buildings, defenses, producers, superweapons, and GLA holes."""
    return [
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


def _pick_front_to_back_enemy_structure(
    vis_enemy: list[dict[str, Any]],
    base_anchor: tuple[float, float],
    ignored_ids: set[int] | None = None,
    sticky_target_id: int | None = None,
) -> dict[str, Any] | None:
    """Select the nearest revealed outer enemy structure (sticky once engaged to avoid ping-pong)."""
    eligible = _eligible_enemy_structures(vis_enemy)
    if ignored_ids:
        eligible = [s for s in eligible if int(s["objectId"]) not in ignored_ids]
    if not eligible:
        return None
    if sticky_target_id is not None:
        for s in eligible:
            if int(s["objectId"]) == sticky_target_id:
                return s

    def score(s: dict[str, Any]) -> float:
        d = distance(base_anchor[0], base_anchor[1], float(s["x"]), float(s["y"]))
        hp = float(s.get("hpPct", 100.0))
        if hp <= 65.0 and s.get("shroud") == "clear":
            d -= 1400.0
        elif hp < 98.0 and s.get("shroud") == "clear":
            d -= 700.0
        if s.get("isRebuildHole") and s.get("shroud") == "clear":
            d -= 350.0
        elif s.get("isSuperweapon"):
            d -= 800.0
        elif s.get("isProducer"):
            d -= 480.0
        elif s.get("isDefense"):
            d -= 300.0
        if "CommandCenter" in str(s.get("template", "")):
            d -= 550.0 if (hp < 95.0 and s.get("shroud") == "clear") else 300.0
        if s.get("countsForVictory"):
            d -= 160.0
        if s.get("shroud") == "clear":
            d -= 350.0
        elif s.get("shroud") == "fogged":
            d += 250.0
        return d

    return min(eligible, key=score)


class TacticsManager:
    """Relaxed human tactical orders: zero kiting, zero splitting, honest fog-of-war."""

    def __init__(self, g: dict[str, Any], m: dict[str, Any], map_key: str, groups: set[str], mode: str):
        self.g = g
        self.m = m
        self.map_key = map_key
        self.faction = g["faction"]
        self.groups = groups
        self.mode = mode

        self.last_defend_frame = -9999
        self.last_stage_frame = -9999
        self.last_scout_frame = -9999
        self.last_push_frame = -9999
        self.last_reinforce_frame = -9999
        self.last_patrol_frame = -9999
        self.patrol_idx = 0
        self.current_push_target_id: int | None = None
        self.push_target_started_frame = -9999
        self.push_target_best_hp = 100.0
        self.ignored_target_ids: dict[int, int] = {}
        self.regroup_until_frame = -9999
        self.consecutive_blacklists = 0
        self.pushing = False
        self.sweep_idx = 0

        # Water-barrier ferry state (for GC_SuperWeaponsGeneral).
        self.ferry_stage = "idle"  # idle | build_trans | loading | crossing | unloaded
        self.ferry_stage_frame = -9999
        self.ferry_cycles = 0

    def maybe_defend_base(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        """Box-select ungarrisoned mobile combat units near base and attack-move wave centroid.

        While pushing, keep light-wave defense strictly local (1100u) so 1 stray plane/scout
        never yanks the entire 35-unit siege army back across the map!
        """
        frame = ctx["frame"]
        centroid = ctx["wave_centroid"]
        wave_u = int(ctx["wave_u"])
        if wave_u <= 0 or centroid is None:
            return None
        if (frame - self.last_defend_frame) < 180:
            return None
        if ctx["army_cnt"] <= 0:
            return None
        cc_hp = float(ctx.get("cc_hp_pct", 100.0))
        if self.pushing and wave_u <= 5 and cc_hp >= 70.0:
            radius = 1050.0
            label = "defend_home_local"
        else:
            radius = 2200.0
            label = "defend_base"
            if self.pushing and (wave_u >= 6 or cc_hp < 70.0):
                self.pushing = False
                self.current_push_target_id = None
                self.regroup_until_frame = frame + 600
        self.last_defend_frame = frame
        ctx["note"](f"{label} ({wave_u}u, r={radius:.0f}) -> ({centroid['x']:.0f},{centroid['y']:.0f})")
        return {
            "type": "command",
            "verb": "attack_move",
            "near": {"anchor": "local_cc"},
            "radius": radius,
            "combatOnly": True,
            "includeSupport": True,
            "excludeGarrisoned": True,
            "pos": {"x": float(centroid["x"]), "y": float(centroid["y"])},
            "allowEmptySelector": True,
        }

    def maybe_stage_forward(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        """Rally idle ungarrisoned ground units to the front lip of the base between waves."""
        if self.pushing or ctx["wave_u"] > 0:
            return None
        frame = ctx["frame"]
        if frame < 1800 or ctx["army_cnt"] < 3:
            return None
        if (frame - self.last_stage_frame) < 240:
            return None
        self.last_stage_frame = frame
        pos = cc_offset(self.m, 200, 0, anchor_xy=ctx["base_anchor"], use_absolute=(ctx["cc_cnt"] <= 0))
        ctx["note"](f"stage_forward (army={ctx['army_cnt']})")
        return {
            "type": "command",
            "verb": "attack_move",
            "near": {"anchor": "local_cc"},
            "radius": 750.0,
            "idleOnly": True,
            "groundOnly": True,
            "combatOnly": True,
            "includeSupport": True,
            "excludeGarrisoned": True,
            "pos": pos,
            "allowEmptySelector": True,
        }

    def maybe_scout_probe(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        """When enemy base isn't revealed yet, send 1 cheap ungarrisoned combat unit to scout."""
        if _eligible_enemy_structures(ctx["visible_enemy"]):
            return None
        if self.mode in ("baseline", "def_only", "def_rpg"):
            return None
        if self.m.get("waterBarrier"):
            return None
        frame = ctx["frame"]
        if frame < 5400 or ctx["wave_u"] > 0 or ctx["army_cnt"] < 6:
            return None
        if (frame - self.last_scout_frame) < 3600:
            return None
        self.last_scout_frame = frame
        pts = MAP_LANDMARKS.get(self.map_key, {}).get("enemyPerimeter") or [self.m["enemyCenter"]]
        sx, sy = pts[0]
        ctx["note"](f"scout_probe -> ({sx:.0f},{sy:.0f})")
        return {
            "type": "command",
            "verb": "attack_move",
            "near": {"anchor": "local_cc"},
            "radius": 900.0,
            "combatOnly": True,
            "groundOnly": True,
            "excludeGarrisoned": True,
            "maxCount": 1,
            "pos": {"x": float(sx), "y": float(sy)},
            "allowEmptySelector": True,
        }

    def _active_ignored_ids(self, frame: int) -> set[int]:
        expired = [tid for tid, until in self.ignored_target_ids.items() if frame >= until]
        for tid in expired:
            del self.ignored_target_ids[tid]
        return set(self.ignored_target_ids.keys())

    def _pick_push_target(
        self,
        ctx: dict[str, Any],
        *,
        min_y: float | None = None,
    ) -> tuple[dict[str, Any], int | None, dict[str, Any] | None]:
        ignored = self._active_ignored_ids(ctx["frame"])
        vis = ctx["visible_enemy"]
        if min_y is not None:
            island_vis = [s for s in vis if float(s.get("y", 0.0)) >= min_y]
            if island_vis:
                vis = island_vis
        target = _pick_front_to_back_enemy_structure(
            vis,
            ctx["base_anchor"],
            ignored_ids=ignored,
            sticky_target_id=self.current_push_target_id,
        )
        if target is not None:
            return {"x": float(target["x"]), "y": float(target["y"])}, int(target["objectId"]), target
        pts = MAP_LANDMARKS.get(self.map_key, {}).get("enemyPerimeter") or [self.m["enemyCenter"]]
        if min_y is not None:
            island_pts = [p for p in pts if float(p[1]) >= min_y]
            if island_pts:
                pts = island_pts
        px, py = pts[self.sweep_idx % len(pts)]
        self.sweep_idx += 1
        return {"x": float(px), "y": float(py)}, None, None

    def maybe_push_or_ferry(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        """Launch honest massed combined-arms pushes with regroup hysteresis (or water ferries)."""
        if self.mode in ("baseline", "def_only", "def_rpg"):
            return None
        frame = ctx["frame"]
        is_win_mode = self.mode in ("win_no_sw", "win_full", "win_sw")
        on_water = bool(self.m.get("waterBarrier"))
        if on_water:
            min_army = 8 if is_win_mode else 14
            min_cost = 10000 if is_win_mode else 15000
            min_frame = 6300 if is_win_mode else 12600
        elif is_win_mode:
            min_army = 16
            min_cost = 14500
            min_frame = 9600
        else:
            min_army = 18
            min_cost = 16000
            min_frame = 16200
        ungarr_combat = int(ctx.get("mobile_combat_cnt", max(0, ctx["army_cnt"] - ctx["garrisoned_inf_cnt"])))
        mobile_cost = int(ctx.get("mobile_combat_cost", ctx["army_cost"]))

        # Win-mode siege readiness: wait for stealth detection vs Stealth General (up to 11m)
        # and prefer bringing >=2 siege units when unlocked & strat center is done (up to 22u).
        stealth_wait = (
            is_win_mode
            and not on_water
            and self.map_key == "stealth"
            and frame < 19800
            and int(ctx.get("detector_alive", 1)) == 0
            and (
                (self.faction == "gla" and "Upgrade_Radar" in self.groups)
                or (self.faction in ("china", "usa") and bool(ctx.get("strat_done", False)))
            )
        )
        siege_wait = (
            is_win_mode
            and not on_water
            and frame < 18000
            and ungarr_combat < 22
            and self.g.get("siege") != self.g.get("heli")
            and bool(ctx.get("strat_done", False))
            and ("Shared_Artillery" in self.groups or "Tank" in str(self.g.get("siege", "")))
            and int(ctx.get("ground_siege_cnt", 2)) < 2
        )

        ready_to_push = (
            self.pushing
            or (
                frame >= max(min_frame, self.regroup_until_frame)
                and ctx["wave_u"] <= 2
                and (ungarr_combat >= min_army or mobile_cost >= min_cost)
                and not stealth_wait
                and not siege_wait
            )
        )
        if not ready_to_push:
            return None

        self.pushing = True
        if on_water:
            return self._water_barrier_step(ctx)

        if ctx["wave_u"] > 3:
            return None
        pullback_floor = 5 if is_win_mode else 7
        if ungarr_combat < pullback_floor or (self.consecutive_blacklists >= 3 and (not is_win_mode or ungarr_combat < 10)):
            reason = f"army={ungarr_combat}" if ungarr_combat < pullback_floor else f"blacklists={self.consecutive_blacklists}"
            self.pushing = False
            self.current_push_target_id = None
            self.consecutive_blacklists = 0
            self.regroup_until_frame = frame + (900 if is_win_mode else 1800)
            pos = cc_offset(self.m, 200, 0, anchor_xy=ctx["base_anchor"], use_absolute=(ctx["cc_cnt"] <= 0))
            ctx["note"](f"regroup_pullback ({reason}) until f={self.regroup_until_frame}")
            return {
                "type": "command",
                "verb": "attack_move",
                "combatOnly": True,
                "includeSupport": True,
                "excludeGarrisoned": True,
                "pos": pos,
                "allowEmptySelector": True,
            }

        eligible = _eligible_enemy_structures(ctx["visible_enemy"])
        vis_by_id = {int(s["objectId"]): s for s in eligible}
        target_gone = (self.current_push_target_id is None) or (self.current_push_target_id not in vis_by_id)
        if target_gone and self.current_push_target_id is not None:
            self.consecutive_blacklists = 0
        if not target_gone and self.current_push_target_id is not None:
            tgt_now = vis_by_id[self.current_push_target_id]
            cur_hp = float(tgt_now.get("hpPct", 100.0))
            is_high_value = (
                bool(tgt_now.get("isSuperweapon"))
                or "CommandCenter" in str(tgt_now.get("template", ""))
                or cur_hp < 80.0
            )
            patience = (3600 if is_high_value else 2100) if is_win_mode else 1500
            if cur_hp < self.push_target_best_hp - 1.0:
                self.push_target_best_hp = cur_hp
                self.push_target_started_frame = frame
                self.consecutive_blacklists = 0
            elif cur_hp < self.push_target_best_hp:
                self.push_target_best_hp = cur_hp
                self.push_target_started_frame = frame
            elif (frame - self.push_target_started_frame) >= patience:
                bl_dur = 7200 if (is_win_mode and cur_hp >= 95.0) else 3600
                self.ignored_target_ids[self.current_push_target_id] = frame + bl_dur
                self.consecutive_blacklists += 1
                ctx["note"](f"blacklist_stuck_target tid={self.current_push_target_id} hp={cur_hp:.1f}% streak={self.consecutive_blacklists}")
                self.current_push_target_id = None
                if is_win_mode and self.consecutive_blacklists >= 3 and ungarr_combat >= 10:
                    self.consecutive_blacklists = 0
                target_gone = True

        push_reissue_gap = 750 if is_win_mode else 450
        if target_gone or (frame - self.last_push_frame) >= push_reissue_gap:
            self.last_push_frame = frame
            pos, tid, tgt_obj = self._pick_push_target(ctx)
            if tid is None and eligible and self.ignored_target_ids:
                # All visible structures blacklisted: expire the oldest blacklist instead of stalling.
                oldest_tid = min(self.ignored_target_ids, key=self.ignored_target_ids.get)
                del self.ignored_target_ids[oldest_tid]
                pos, tid, tgt_obj = self._pick_push_target(ctx)
            if tid != self.current_push_target_id:
                self.current_push_target_id = tid
                self.push_target_started_frame = frame
                self.push_target_best_hp = float(tgt_obj.get("hpPct", 100.0)) if tgt_obj is not None else 100.0
            if tgt_obj is not None and tgt_obj.get("isRebuildHole") and tgt_obj.get("shroud") == "clear":
                ctx["note"](f"push_hole (army={ctx['army_cnt']}, tid={tid}) -> ({pos['x']:.0f},{pos['y']:.0f})")
                return {
                    "type": "command",
                    "verb": "attack",
                    "combatOnly": True,
                    "includeSupport": True,
                    "excludeGarrisoned": True,
                    "targetObjectId": tid,
                    "allowEmptySelector": True,
                    "allowMissingTarget": True,
                }
            # In Win mode, use focused `attack` on revealed wounded targets or already-damaged CC/SW
            # so units finish the structure instead of wandering onto spawning Rangers/PowerPlants.
            tgt_hp = float(tgt_obj.get("hpPct", 100.0)) if tgt_obj is not None else 100.0
            focus_finish = (
                is_win_mode
                and tgt_obj is not None
                and tid is not None
                and tgt_obj.get("shroud") == "clear"
                and (
                    tgt_hp <= 75.0
                    or (
                        ungarr_combat >= 12
                        and tgt_hp < 98.0
                        and (bool(tgt_obj.get("isSuperweapon")) or "CommandCenter" in str(tgt_obj.get("template", "")))
                    )
                )
            )
            if focus_finish:
                ctx["note"](f"push_focus (army={ctx['army_cnt']}, tid={tid}, hp={float(tgt_obj.get('hpPct', 100.0)):.0f}%) -> ({pos['x']:.0f},{pos['y']:.0f})")
                return {
                    "type": "command",
                    "verb": "attack",
                    "combatOnly": True,
                    "includeSupport": True,
                    "excludeGarrisoned": True,
                    "targetObjectId": tid,
                    "allowEmptySelector": True,
                    "allowMissingTarget": True,
                }
            label = "front_to_back" if tid is not None else "perimeter_sweep"
            ctx["note"](f"push ({label}, army={ctx['army_cnt']}, tid={tid}) -> ({pos['x']:.0f},{pos['y']:.0f})")
            return {
                "type": "command",
                "verb": "attack_move",
                "combatOnly": True,
                "includeSupport": True,
                "excludeGarrisoned": True,
                "pos": pos,
                "allowEmptySelector": True,
            }

        reinf_min = 12 if is_win_mode else 8
        reinf_gap = 600 if is_win_mode else 360
        if ungarr_combat >= reinf_min and (frame - self.last_reinforce_frame) >= reinf_gap:
            self.last_reinforce_frame = frame
            pos, _, _ = self._pick_push_target(ctx)
            ctx["note"](f"reinforce_push -> ({pos['x']:.0f},{pos['y']:.0f})")
            return {
                "type": "command",
                "verb": "attack_move",
                "near": {"anchor": "local_cc"},
                "radius": 1100.0,
                "combatOnly": True,
                "includeSupport": True,
                "excludeGarrisoned": True,
                "pos": pos,
                "allowEmptySelector": True,
            }
        return None

    def maybe_mid_map_patrol(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        """Between waves, send a mobile squad across pure Zero Hour mid-map control points."""
        if self.pushing or ctx["wave_u"] > 0:
            return None
        if self.mode in ("baseline", "def_only", "def_rpg"):
            return None
        if not ctx.get("has_core_defenses"):
            return None
        frame = ctx["frame"]
        if frame < 7200:
            return None
        mob = int(ctx.get("mobile_combat_cnt", 0))
        mob_cost = int(ctx.get("mobile_combat_cost", 0))
        if mob < 5 and mob_cost < 3500:
            return None
        if (frame - self.last_patrol_frame) < 900:
            return None
        pts = MAP_LANDMARKS.get(self.map_key, {}).get("midMapPatrols")
        if not pts:
            return None
        px, py = pts[self.patrol_idx % len(pts)]
        self.patrol_idx += 1
        self.last_patrol_frame = frame
        ctx["note"](f"mid_map_patrol ({mob}mob) -> ({px:.0f},{py:.0f})")
        return {
            "type": "command",
            "verb": "attack_move",
            "combatOnly": True,
            "groundOnly": True,
            "includeSupport": True,
            "excludeGarrisoned": True,
            "maxCount": 6,
            "pos": {"x": float(px), "y": float(py)},
            "allowEmptySelector": True,
        }

    def _water_barrier_step(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        """Cross-water air push + Chinook/Helix/SneakAttack ferry for GC_SuperWeaponsGeneral."""
        g = self.g
        frame = ctx["frame"]
        lm = MAP_LANDMARKS.get("superweapon", {})
        bx, by = lm.get("beachheadPos", (1175.0, 1425.0))
        gx, gy = lm.get("glaSneakPos", (960.0, 1520.0))
        # Always target the Enemy NE Island (y >= 1650) so ferried/air armies never turn back toward mainland Patriots!
        pos, _, _ = self._pick_push_target(ctx, min_y=1650.0)
        # Stuck-state watchdog so lost Chinooks/Helixes/Tunnels never freeze ferrying forever.
        if self.ferry_stage != "idle" and (frame - self.ferry_stage_frame) >= 1200:
            self.ferry_stage = "idle"
            self.ferry_stage_frame = frame
            ctx["note"]("ferry_watchdog_reset -> idle")

        # 1. Helicopters cross water directly!
        heli_tmpl = g.get("heli", "")
        heli_gap = 360 if self.mode in ("win_no_sw", "win_full", "win_sw") else 450
        if self.faction in ("usa", "china") and heli_tmpl and int(ctx["army_tmpls"].get(heli_tmpl, 0)) >= 2:
            if (frame - self.last_push_frame) >= heli_gap:
                self.last_push_frame = frame
                ctx["note"](f"heli_push {heli_tmpl} -> ({pos['x']:.0f},{pos['y']:.0f})")
                return {
                    "type": "command",
                    "verb": "attack_move",
                    "template": heli_tmpl,
                    "pos": pos,
                    "allowEmptySelector": True,
                }

        # 2. GLA Sneak Attack ferry (load tunnel with vehicles first, then scan + open + evacuate + push).
        if self.faction == "gla":
            if self.ferry_stage == "idle" and "SuperweaponSneakAttack" in ctx["ready_powers"] and (frame - self.ferry_stage_frame) >= 600:
                if int(ctx["all_structs"].get(g["defSec"], 0)) >= 1:
                    self.ferry_stage = "gla_loading"
                    self.ferry_stage_frame = frame
                    ctx["note"]("gla_sneak_load vehicles into tunnel")
                    return {
                        "type": "command",
                        "verb": "enter",
                        "near": {"anchor": "local_cc"},
                        "radius": 1000.0,
                        "kindOf": "VEHICLE",
                        "combatOnly": True,
                        "excludeGarrisoned": True,
                        "maxCount": 6,
                        "targetTemplate": g["defSec"],
                        "targetOwner": "local",
                        "allowEmptySelector": True,
                        "allowMissingTarget": True,
                    }
            if self.ferry_stage == "gla_loading" and (frame - self.ferry_stage_frame) >= 210:
                # Target the revealed enemy NE island directly when safe/visible; else (1700, 2550) dry shore.
                sx, sy = (pos["x"], pos["y"]) if pos["y"] >= 1900.0 else (1700.0, 2550.0)
                self.ferry_stage = "sneak_open"
                self.ferry_stage_frame = frame
                ctx["note"](f"sneak_attack -> ({sx:.0f},{sy:.0f})")
                return {
                    "type": "command",
                    "verb": "special_power",
                    "specialPower": "SuperweaponSneakAttack",
                    "pos": {"x": float(sx), "y": float(sy)},
                    "softFailIfUnavailable": True,
                }
            if self.ferry_stage == "sneak_open" and (frame - self.ferry_stage_frame) >= 180:
                self.ferry_stage = "sneak_push"
                self.ferry_stage_frame = frame
                ctx["note"]("evacuate GLASneakAttackTunnelNetwork")
                return {
                    "type": "command",
                    "verb": "evacuate",
                    "template": "GLASneakAttackTunnelNetwork",
                    "all": True,
                    "allowEmptySelector": True,
                }
            if self.ferry_stage == "sneak_push" and (frame - self.ferry_stage_frame) >= 180:
                self.ferry_stage = "idle"
                self.ferry_stage_frame = frame
                ctx["note"](f"mainland_push -> ({pos['x']:.0f},{pos['y']:.0f})")
                return {
                    "type": "command",
                    "verb": "attack_move",
                    "near": {"x": 1700.0, "y": 2550.0},
                    "radius": 1400.0,
                    "combatOnly": True,
                    "excludeGarrisoned": True,
                    "pos": pos,
                    "allowEmptySelector": True,
                }
            return None

        # 3. China Helix transport ferry across the harbor.
        # NEVER hijack USA's Supply Chinooks off the dock! USA projects across water with
        # Comanches + Raptors/Auroras + Particle Cannons + A-10/Spectre Gunship.
        if self.faction == "usa":
            supply_done_cnt = int(ctx["done_structs"].get(g["supply"], 0))
            if int(ctx["harvester_cnt"]) <= (2 * max(1, supply_done_cnt)):
                return None
        trans_tmpl = g.get("transport", "")
        if not trans_tmpl:
            return None
        if self.faction == "china" and "Shared_ComanchesHelixes" not in self.groups:
            return None

        # Advance any already-landed mainland troops first.
        if self.ferry_stage == "unloaded" and (frame - self.ferry_stage_frame) >= 120:
            self.ferry_stage = "idle"
            self.ferry_stage_frame = frame
            ctx["note"](f"mainland_push -> ({pos['x']:.0f},{pos['y']:.0f})")
            return {
                "type": "command",
                "verb": "attack_move",
                "near": {"x": float(bx), "y": float(by)},
                "radius": 900.0,
                "combatOnly": True,
                "excludeGarrisoned": True,
                "pos": pos,
                "allowEmptySelector": True,
            }
        if self.ferry_stage == "crossing" and (frame - self.ferry_stage_frame) >= 360:
            self.ferry_stage = "unloaded"
            self.ferry_stage_frame = frame
            ctx["note"](f"ferry_evacuate {trans_tmpl}")
            return {
                "type": "command",
                "verb": "evacuate",
                "template": trans_tmpl,
                "all": True,
                "allowEmptySelector": True,
            }
        if self.ferry_stage == "loading" and (frame - self.ferry_stage_frame) >= 240:
            self.ferry_stage = "crossing"
            self.ferry_stage_frame = frame
            ctx["note"](f"ferry_cross {trans_tmpl} -> ({bx:.0f},{by:.0f})")
            return {
                "type": "command",
                "verb": "move",
                "template": trans_tmpl,
                "maxCount": 1,
                "pos": {"x": float(bx), "y": float(by)},
                "allowEmptySelector": True,
            }
        if self.ferry_stage == "idle" and (frame - self.ferry_stage_frame) >= 600 and ctx["army_cnt"] >= 6:
            # Start a ferry load if we have a transport unit (China Helix or USA Chinook).
            if int(ctx["army_tmpls"].get(trans_tmpl, 0)) >= 1 or (self.faction == "usa" and int(ctx["done_structs"].get(g["supply"], 0)) >= 1):
                self.ferry_stage = "loading"
                self.ferry_stage_frame = frame
                self.ferry_cycles += 1
                ctx["note"](f"ferry_load cycle={self.ferry_cycles}")
                return {
                    "type": "command",
                    "verb": "enter",
                    "near": {"anchor": "local_cc"},
                    "radius": 900.0,
                    "kindOf": "INFANTRY",
                    "excludeGarrisoned": True,
                    "maxCount": 5,
                    "targetTemplate": trans_tmpl,
                    "targetOwner": "local",
                    "allowEmptySelector": True,
                    "allowMissingTarget": True,
                }
        return None

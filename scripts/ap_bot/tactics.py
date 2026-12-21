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
) -> dict[str, Any] | None:
    """Select the nearest revealed outer enemy structure so armies peel bases front-to-back."""
    eligible = _eligible_enemy_structures(vis_enemy)
    if ignored_ids:
        eligible = [s for s in eligible if int(s["objectId"]) not in ignored_ids]
    if not eligible:
        return None

    def score(s: dict[str, Any]) -> float:
        d = distance(base_anchor[0], base_anchor[1], float(s["x"]), float(s["y"]))
        if s.get("isRebuildHole") and s.get("shroud") == "clear":
            d -= 350.0
        elif s.get("isDefense") or s.get("isSuperweapon") or s.get("isProducer"):
            d -= 220.0
        if s.get("countsForVictory"):
            d -= 160.0
        if s.get("shroud") == "fogged":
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
        """Box-select ungarrisoned mobile combat units near base and attack-move wave centroid."""
        frame = ctx["frame"]
        centroid = ctx["wave_centroid"]
        if ctx["wave_u"] <= 0 or centroid is None:
            return None
        if (frame - self.last_defend_frame) < 180:
            return None
        if ctx["army_cnt"] <= 0:
            return None
        self.last_defend_frame = frame
        ctx["note"](f"defend_base ({ctx['wave_u']}u) -> ({centroid['x']:.0f},{centroid['y']:.0f})")
        return {
            "type": "command",
            "verb": "attack_move",
            "near": {"anchor": "local_cc"},
            "radius": 2200.0,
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

    def _pick_push_target(self, ctx: dict[str, Any]) -> tuple[dict[str, Any], int | None, dict[str, Any] | None]:
        ignored = self._active_ignored_ids(ctx["frame"])
        target = _pick_front_to_back_enemy_structure(ctx["visible_enemy"], ctx["base_anchor"], ignored_ids=ignored)
        if target is not None:
            return {"x": float(target["x"]), "y": float(target["y"])}, int(target["objectId"]), target
        pts = MAP_LANDMARKS.get(self.map_key, {}).get("enemyPerimeter") or [self.m["enemyCenter"]]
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
            min_army = 10 if is_win_mode else 14
            min_cost = 12000 if is_win_mode else 15000
            min_frame = 7200 if is_win_mode else 12600
        elif is_win_mode:
            min_army = 16
            min_cost = 16000
            min_frame = 10800
        else:
            min_army = 18
            min_cost = 16000
            min_frame = 16200
        ungarr_combat = int(ctx.get("mobile_combat_cnt", max(0, ctx["army_cnt"] - ctx["garrisoned_inf_cnt"])))
        mobile_cost = int(ctx.get("mobile_combat_cost", ctx["army_cost"]))

        ready_to_push = (
            self.pushing
            or (
                frame >= max(min_frame, self.regroup_until_frame)
                and ctx["wave_u"] == 0
                and (ungarr_combat >= min_army or mobile_cost >= min_cost)
            )
        )
        if not ready_to_push:
            return None

        self.pushing = True
        if on_water:
            return self._water_barrier_step(ctx)

        if ctx["wave_u"] > 0:
            return None
        if ungarr_combat < 7 or self.consecutive_blacklists >= 3:
            reason = f"army={ungarr_combat}" if ungarr_combat < 7 else f"blacklists={self.consecutive_blacklists}"
            self.pushing = False
            self.current_push_target_id = None
            self.consecutive_blacklists = 0
            self.regroup_until_frame = frame + 1800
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
            cur_hp = float(vis_by_id[self.current_push_target_id].get("hpPct", 100.0))
            if cur_hp < self.push_target_best_hp - 1.0:
                self.push_target_best_hp = cur_hp
                self.push_target_started_frame = frame
                self.consecutive_blacklists = 0
            elif cur_hp < self.push_target_best_hp:
                self.push_target_best_hp = cur_hp
                self.push_target_started_frame = frame
            elif (frame - self.push_target_started_frame) >= 1500:
                self.ignored_target_ids[self.current_push_target_id] = frame + 3600
                self.consecutive_blacklists += 1
                ctx["note"](f"blacklist_stuck_target tid={self.current_push_target_id} hp={cur_hp:.1f}% streak={self.consecutive_blacklists}")
                self.current_push_target_id = None
                target_gone = True

        if target_gone or (frame - self.last_push_frame) >= 450:
            self.last_push_frame = frame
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

        if ungarr_combat >= 11 and (frame - self.last_reinforce_frame) >= 450:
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
        pos, _, _ = self._pick_push_target(ctx)

        # 1. Helicopters cross water directly!
        heli_tmpl = g.get("heli", "")
        if self.faction in ("usa", "china") and heli_tmpl and int(ctx["army_tmpls"].get(heli_tmpl, 0)) >= 2:
            if (frame - self.last_push_frame) >= 600:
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
                self.ferry_stage = "sneak_open"
                self.ferry_stage_frame = frame
                ctx["note"](f"sneak_attack -> ({gx:.0f},{gy:.0f})")
                return {
                    "type": "command",
                    "verb": "special_power",
                    "specialPower": "SuperweaponSneakAttack",
                    "pos": {"x": float(gx), "y": float(gy)},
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
                    "near": {"x": float(gx), "y": float(gy)},
                    "radius": 900.0,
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

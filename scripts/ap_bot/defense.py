"""Layered static defenses, garrisoning (own + neutral chokes), orphaned-scaffold recovery & repairs."""

from __future__ import annotations

from typing import Any

from .config import cc_offset, distance


class DefenseManager:
    """Builds layered static defenses, fills bunkers/chokes, and resumes/repairs structures."""

    def __init__(
        self,
        g: dict[str, Any],
        m: dict[str, Any],
        groups: set[str],
        mode: str,
        map_key: str = "",
    ):
        self.g = g
        self.m = m
        self.map_key = map_key
        self.faction = g["faction"]
        self.groups = groups
        self.mode = mode

        self.last_def_build_frame = -9999
        self.last_garrison_frame: dict[int, int] = {}
        self.last_repair_frame = -9999
        self.last_repair_id = -1
        self.last_resume_frame: dict[int, int] = {}
        self.def_aa_attempts = 0
        self.def_sec_attempts = 0
        self._last_aa_cnt = -1
        self._last_sec_cnt = -1

    def _win_defense_goals(self, ctx: dict[str, Any]) -> tuple[int, int]:
        """Threat-adaptive Win-mode static defense caps (lean early, scaled with economy & threat)."""
        frame = int(ctx["frame"])
        mk = self.map_key
        # Early game stays lean to get factory/mobile army/tech online quickly,
        # with extra early coverage only against extreme air-rush / stealth-infiltration maps.
        if frame < 7200:
            if mk == "air_force":
                return (4, 2)
            if mk == "stealth":
                return (4, 3)
            return (3, 2)

        econ_online = (
            bool(ctx.get("alt_done", False))
            or int(ctx.get("supply_income", 0)) >= 22000
            or int(ctx.get("cash", 0)) >= 1600
            or int(ctx.get("mobile_combat_cnt", ctx.get("army_cnt", 0))) >= 10
            or int(ctx.get("wave_u", 0)) >= 3
        )
        if not econ_online:
            if mk in ("air_force", "stealth"):
                return (4, 3) if mk == "stealth" else (4, 2)
            return (3, 2)

        profiles: dict[str, tuple[int, int]] = {
            "air_force": (5, 2),
            "stealth": (5, 4),
            "nuke": (5, 3),
            "toxin": (5, 3),
            "laser": (4, 3),
            "tank": (4, 3),
            "superweapon": (4, 2),
        }
        return profiles.get(mk, (4, 3))

    def maybe_build_defense(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        if "Shared_BaseDefenses" not in self.groups:
            return None
        g = self.g
        m = self.m
        frame = ctx["frame"]
        cash = ctx["cash"]
        if ctx["idle_builders"] <= 0:
            return None
        if int(ctx["done_structs"].get(g["rax"], 0)) < 1:
            return None
        if (frame - self.last_def_build_frame) < 270:
            return None

        aa_cnt = int(ctx["all_structs"].get(g["defAA"], 0))
        sec_cnt = int(ctx["all_structs"].get(g["defSec"], 0))
        fac_up = int(ctx["all_structs"].get(g["factory"], 0)) >= 1 or "Shared_WarFactoriesArmsDealers" not in self.groups

        # Detect failed placement retries so offsets rotate instead of piling onto a blocked spot.
        if aa_cnt > self._last_aa_cnt:
            self.def_aa_attempts = 0
        self._last_aa_cnt = aa_cnt
        if sec_cnt > self._last_sec_cnt:
            self.def_sec_attempts = 0
        self._last_sec_cnt = sec_cnt

        is_win_mode = self.mode in ("win_no_sw", "win_full", "win_sw")
        if self.mode in ("def_only", "def_rpg"):
            aa_goal, sec_goal = 7, 3
        elif is_win_mode:
            aa_goal, sec_goal = self._win_defense_goals(ctx)
        else:
            aa_goal = 5 if frame < 9000 else 6
            sec_goal = 2 if frame < 10800 else 3

        aa_offsets = [
            (230, -110),
            (230, 120),
            (290, 0),
            (250, -230),
            (250, 240),
            (180, -300),
            (340, -140),
            (340, 140),
        ]
        sec_offsets = [(160, -150), (160, 160), (260, -70), (260, 80), (190, -240)]

        def emit_def(tmpl: str, fwd: float, rgt: float, cost: int, label: str, is_aa: bool) -> dict[str, Any]:
            self.last_def_build_frame = frame
            if is_aa:
                self.def_aa_attempts += 1
            else:
                self.def_sec_attempts += 1
            ctx["cash"] -= cost
            ctx["idle_builders"] = max(0, ctx["idle_builders"] - 1)
            ctx["note"](f"build {label} ({tmpl})")
            return {
                "type": "build",
                "template": tmpl,
                "pos": cc_offset(m, fwd, rgt, anchor_xy=ctx["base_anchor"], use_absolute=(ctx["cc_cnt"] <= 0)),
                "instantComplete": False,
                "autoFindLocation": True,
                "requireIdleBuilder": True,
                "softFailOnPlacement": True,
            }

        # Priority: 2 turrets + 1 Bunker/Firebase/Tunnel right after Barracks/Factory.
        if aa_cnt < min(2, aa_goal) and cash >= g["defAACost"] + 100:
            fwd, rgt = aa_offsets[(aa_cnt + self.def_aa_attempts) % len(aa_offsets)]
            return emit_def(g["defAA"], fwd, rgt, g["defAACost"], f"defAA #{aa_cnt + 1}", True)
        if sec_cnt < 1 and cash >= g["defSecCost"] + 100:
            fwd, rgt = sec_offsets[self.def_sec_attempts % len(sec_offsets)]
            return emit_def(g["defSec"], fwd, rgt, g["defSecCost"], "defSec #1", False)
        if not fac_up:
            return None
        # Once core defenses (2 turrets + 1 bunker/tunnel) are up, respect economy emergency & milestone saving
        # so extra turrets don't starve rebuilds, Propaganda/Strategy/Palace, AltMoney, or Superweapons.
        spendable = max(0, cash - int(ctx.get("emergency_reserve", 0)) - int(ctx.get("save_reserve", 0)))
        wave_u = int(ctx.get("wave_u", 0))
        extra_aa_pad = 250 if (is_win_mode and wave_u >= 3 and aa_cnt < 4) else (550 if (is_win_mode and aa_cnt >= 3) else 450)
        extra_sec_pad = 250 if (is_win_mode and wave_u >= 3 and sec_cnt < 3) else (550 if (is_win_mode and sec_cnt >= 2) else 450)
        if aa_cnt < aa_goal and spendable >= g["defAACost"] + extra_aa_pad:
            fwd, rgt = aa_offsets[(aa_cnt + self.def_aa_attempts) % len(aa_offsets)]
            return emit_def(g["defAA"], fwd, rgt, g["defAACost"], f"defAA #{aa_cnt + 1}", True)
        if sec_cnt < sec_goal and spendable >= g["defSecCost"] + extra_sec_pad:
            fwd, rgt = sec_offsets[(sec_cnt + self.def_sec_attempts) % len(sec_offsets)]
            return emit_def(g["defSec"], fwd, rgt, g["defSecCost"], f"defSec #{sec_cnt + 1}", False)
        return None

    def maybe_garrison(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        """Fill own Bunkers/Firebases/Tunnels first, only when ungarrisoned infantry actually exist."""
        g = self.g
        frame = ctx["frame"]
        if ctx["ungarrisoned_inf"] < 1:
            return None
        army_tmpls = ctx["army_tmpls"]
        has_rocket = "Shared_RocketInfantry" in self.groups and int(army_tmpls.get(g["rocket"], 0)) >= 1
        has_rifle = int(army_tmpls.get(g["rifle"], 0)) >= 1
        if not has_rocket and not has_rifle:
            return None

        anchor = ctx["base_anchor"]
        enemy = self.m["enemyCenter"]
        base_to_enemy = max(distance(anchor[0], anchor[1], enemy[0], enemy[1]), 1.0)

        is_win_mode = self.mode in ("win_no_sw", "win_full", "win_sw")
        if is_win_mode and ctx["wave_u"] >= 4 and ctx["garrisoned_inf_cnt"] >= 3:
            return None
        garr_cooldown = 1500 if is_win_mode else 600
        for b in ctx["garrisonable"]:
            if b.get("owner") != "local":
                continue
            tname = str(b.get("template", ""))
            if "InternetCenter" in tname:
                continue
            bid = int(b["objectId"])
            open_slots = int(b.get("openSlots", 0))
            if open_slots <= 0:
                continue
            if b.get("isTunnel") and int(b.get("count", 0)) >= 5:
                continue
            if (frame - self.last_garrison_frame.get(bid, -9999)) < garr_cooldown:
                continue
            tmpl = g["rocket"] if has_rocket else g["rifle"]
            want = min(open_slots, ctx["ungarrisoned_inf"], 3 if b.get("isTunnel") else open_slots)
            if want < 1:
                continue
            self.last_garrison_frame[bid] = frame
            ctx["note"](f"garrison own {tname} id={bid} with up to {want}x {tmpl}")
            return {
                "type": "command",
                "verb": "enter",
                "template": tmpl,
                "excludeGarrisoned": True,
                "maxCount": want,
                "targetObjectId": bid,
                "allowEmptySelector": True,
                "allowMissingTarget": True,
            }

        if is_win_mode and ctx.get("pushing"):
            return None
        choke_candidates = []
        for b in ctx["garrisonable"]:
            if b.get("owner") != "neutral":
                continue
            bid = int(b["objectId"])
            if int(b.get("openSlots", 0)) <= 0 or int(b.get("count", 0)) >= 3:
                continue
            if (frame - self.last_garrison_frame.get(bid, -9999)) < 1500:
                continue
            bx, by = float(b["x"]), float(b["y"])
            d_base = distance(anchor[0], anchor[1], bx, by)
            d_enemy = distance(bx, by, enemy[0], enemy[1])
            if 180.0 <= d_base <= 1150.0 and d_enemy < base_to_enemy:
                choke_candidates.append((d_base, b))

        if choke_candidates and ctx["wave_u"] == 0 and ctx["ungarrisoned_inf"] >= 2:
            choke_candidates.sort(key=lambda item: item[0])
            _, b = choke_candidates[0]
            bid = int(b["objectId"])
            tmpl = g["rocket"] if has_rocket else g["rifle"]
            want = min(int(b.get("openSlots", 2)), 2, ctx["ungarrisoned_inf"])
            self.last_garrison_frame[bid] = frame
            ctx["note"](f"garrison choke {b['template']} id={bid} with up to {want}x {tmpl}")
            return {
                "type": "command",
                "verb": "enter",
                "template": tmpl,
                "excludeGarrisoned": True,
                "maxCount": want,
                "targetObjectId": bid,
                "allowEmptySelector": True,
                "allowMissingTarget": True,
            }
        return None

    def maybe_repair(self, ctx: dict[str, Any]) -> dict[str, Any] | None:
        """Resume orphaned unfinished scaffolds first; otherwise repair damaged structures between waves."""
        frame = ctx["frame"]
        idle_builders = ctx["idle_builders"]
        if idle_builders <= 0:
            return None

        # 1. Resume any orphaned construction scaffold (no busy builder covering it).
        # Never send home Workers across the map/water to repair remote SneakAttack tunnels or GLA holes.
        anchor = ctx["base_anchor"]

        def _is_repairable_home_struct(s: dict[str, Any]) -> bool:
            tname = str(s.get("template", ""))
            if "SneakAttack" in tname or "Hole" in tname:
                return False
            if "x" in s and "y" in s:
                return distance(anchor[0], anchor[1], float(s["x"]), float(s["y"])) <= 1250.0
            return True

        unfinished = [u for u in ctx["unfinished_structs"] if _is_repairable_home_struct(u)]
        busy_builders = max(0, ctx["builder_cnt"] - idle_builders)
        if unfinished and len(unfinished) > busy_builders:
            for u in unfinished:
                uid = int(u["objectId"])
                if (frame - self.last_resume_frame.get(uid, -9999)) < 360:
                    continue
                self.last_resume_frame[uid] = frame
                ctx["idle_builders"] = max(0, ctx["idle_builders"] - 1)
                ctx["note"](f"resume_build {u['template']} id={uid} ({u.get('hpPct', 0):.0f}%)")
                return {
                    "type": "command",
                    "verb": "repair",
                    "kindOf": "DOZER",
                    "idleOnly": True,
                    "maxCount": 1,
                    "targetObjectId": uid,
                    "allowEmptySelector": True,
                    "allowMissingTarget": True,
                    "allowUnable": True,
                }

        # 2. Between-wave repairs of completed damaged structures.
        if ctx["wave_u"] > 0 or (frame - self.last_repair_frame) < 480:
            return None
        damaged = [s for s in ctx["damaged_structs"] if _is_repairable_home_struct(s)]
        if not damaged:
            return None

        def priority(s: dict[str, Any]) -> tuple[int, float]:
            t = str(s.get("template", ""))
            hp = float(s.get("hpPct", 100.0))
            if "CommandCenter" in t:
                return (0, hp)
            if "ParticleCannon" in t or "NuclearMissile" in t or "ScudStorm" in t:
                return (1, hp)
            if "WarFactory" in t or "ArmsDealer" in t or "Supply" in t:
                return (2, hp)
            if "Patriot" in t or "Gattling" in t or "Stinger" in t or "Tunnel" in t:
                return (3, hp)
            return (4, hp)

        worst = [s for s in damaged if float(s.get("hpPct", 100.0)) < 90.0]
        if not worst:
            return None
        worst.sort(key=priority)
        tgt = worst[0]
        tid = int(tgt["objectId"])
        if tid == self.last_repair_id and (frame - self.last_repair_frame) < 960:
            return None
        self.last_repair_frame = frame
        self.last_repair_id = tid
        ctx["idle_builders"] = max(0, ctx["idle_builders"] - 1)
        ctx["note"](f"repair {tgt['template']} id={tid} ({tgt['hpPct']:.0f}%)")
        return {
            "type": "command",
            "verb": "repair",
            "kindOf": "DOZER",
            "idleOnly": True,
            "maxCount": 1,
            "targetObjectId": tid,
            "allowEmptySelector": True,
            "allowMissingTarget": True,
            "allowUnable": True,
        }

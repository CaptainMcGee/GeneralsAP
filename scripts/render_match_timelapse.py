#!/usr/bin/env python3
"""Offline headless MP4 renderer for GeneralsAP match timelapses & bot decisions.

Reads a spatial headless run directory (`events.jsonl`, optional `bot_decisions.jsonl`,
`match_meta.json`, `runner-receipt.json`, `summary.json`) plus the corresponding Zero Hour
`.map` file and renders three synchronized H.264/MPEG-4 (`mp4v`) videos:
  1. `map_timelapse.mp4`  (1080x1080) — full-map tactical replay with real terrain/water,
     role-colored structures/units, HP bars, garrisons, oil flips, AP camps, wave highlights,
     and decaying order vectors / superweapon rings.
  2. `decisions_hud.mp4`  (840x1080) — live macro dashboard with scrolling bot decisions,
     cash/income/spent and army-vs-wave curves, power bar, army/structure counts, and APM.
  3. `combined.mp4`       (1920x1080) — side-by-side composite of both panels.

Also saves `keyframe_early.png`, `keyframe_mid.png`, `keyframe_late.png`, and
`render_manifest.json` containing verified `cv2.VideoCapture` readback metadata.
"""

from __future__ import annotations

import argparse
from bisect import bisect_right
from dataclasses import dataclass
import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MAPS_DIR = REPO_ROOT / "tools" / "cluster-editor" / "public" / "maps"
MAP_XY_FACTOR = 10.0
MAP_HEIGHT_SCALE = MAP_XY_FACTOR / 16.0  # 0.625 world units per uint8 height step
LOGIC_FPS = 30.0

MAP_W, MAP_H = 1080, 1080
HUD_W, HUD_H = 840, 1080
COMB_W, COMB_H = MAP_W + HUD_W, 1080

# Colors in BGR for OpenCV
C_BG_DARK = (20, 22, 26)
C_PANEL = (28, 31, 38)
C_BORDER = (58, 64, 78)
C_TEXT = (232, 236, 242)
C_MUTED = (146, 156, 174)
C_GOLD = (72, 200, 245)
C_AMBER = (40, 165, 240)
C_CYAN = (235, 205, 80)
C_BLUE = (245, 165, 65)
C_GREEN = (95, 210, 110)
C_LIME = (100, 240, 165)
C_TEAL = (200, 215, 70)
C_RED = (70, 72, 238)
C_ORANGE = (60, 140, 245)
C_MAGENTA = (225, 105, 245)
C_LAVENDER = (218, 152, 185)
C_GRAY = (130, 136, 148)

LOCAL_BLD_COLORS_BGR: dict[str, tuple[int, int, int]] = {
    "cc": (255, 210, 70),
    "power": (90, 235, 250),
    "supply": (55, 190, 250),
    "income": (120, 225, 255),
    "production": (240, 160, 60),
    "defense": (225, 220, 90),
    "tech": (245, 145, 190),
    "superweapon": (220, 90, 255),
    "hole": (105, 155, 215),
    "other": (175, 185, 200),
}

PHASE_COLORS_RGB: dict[str, tuple[int, int, int]] = {
    "ECON": (245, 190, 65),
    "DEFEND": (245, 92, 92),
    "DEFENSE": (88, 205, 215),
    "ARMY": (92, 175, 250),
    "AIR": (135, 225, 250),
    "TECH": (210, 145, 248),
    "POWER": (250, 105, 225),
    "SCOUT": (140, 220, 165),
    "STAGE": (170, 185, 205),
    "PUSH": (255, 135, 70),
    "PATROL": (100, 220, 210),
    "END": (145, 235, 140),
    "MACRO": (180, 195, 215),
}

DEFAULT_FFMPEG_FALLBACK = Path(r"C:\Tools\filediver\ffmpeg.exe")
CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def find_ffmpeg() -> Path | None:
    found = shutil.which("ffmpeg")
    if found:
        return Path(found)
    if DEFAULT_FFMPEG_FALLBACK.is_file():
        return DEFAULT_FFMPEG_FALLBACK
    return None


def transcode_to_h264(
    src_mp4: Path,
    dst_mp4: Path,
    ffmpeg_path: Path | None = None,
) -> tuple[bool, str]:
    ff = ffmpeg_path if ffmpeg_path is not None else find_ffmpeg()
    if ff is None or not Path(ff).is_file():
        return False, "mp4v"
    cmd = [
        str(ff),
        "-y",
        "-i",
        str(src_mp4),
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-crf",
        "23",
        "-preset",
        "fast",
        "-movflags",
        "+faststart",
        "-an",
        str(dst_mp4),
    ]
    res = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        creationflags=CREATE_NO_WINDOW,
    )
    if res.returncode == 0 and dst_mp4.is_file() and dst_mp4.stat().st_size > 0:
        return True, "h264"
    if dst_mp4.exists():
        try:
            dst_mp4.unlink()
        except OSError:
            pass
    return False, "mp4v"

ORDER_STYLES: dict[str, tuple[tuple[int, int, int], float, str]] = {
    "attack_move": ((85, 120, 255), 110.0, "AMV"),
    "attack": ((60, 80, 255), 110.0, "ATK"),
    "force_attack": ((60, 80, 255), 110.0, "FATK"),
    "move": ((235, 215, 90), 95.0, "MOV"),
    "guard": ((210, 210, 130), 90.0, "GRD"),
    "build_structure": ((110, 235, 255), 125.0, "BLD"),
    "capture": ((100, 245, 160), 155.0, "CAP"),
    "garrison": ((225, 220, 75), 125.0, "GAR"),
    "enter": ((225, 220, 75), 115.0, "ENT"),
    "evacuate": ((180, 235, 255), 110.0, "EVC"),
    "repair": ((75, 235, 250), 120.0, "REP"),
    "combat_drop": ((245, 175, 110), 140.0, "DRP"),
    "special_power": ((235, 95, 255), 195.0, "PWR"),
}


def bgr_to_rgb(c: tuple[int, int, int]) -> tuple[int, int, int]:
    return (c[2], c[1], c[0])


def _load_font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates: list[str] = []
    if mono:
        candidates = [
            r"C:\Windows\Fonts\consolab.ttf" if bold else r"C:\Windows\Fonts\consola.ttf",
            r"C:\Windows\Fonts\courbd.ttf" if bold else r"C:\Windows\Fonts\cour.ttf",
        ]
    else:
        candidates = [
            r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
            r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
        ]
    for path in candidates:
        p = Path(path)
        if p.is_file():
            try:
                return ImageFont.truetype(str(p), size)
            except OSError:
                pass
    return ImageFont.load_default()


def format_clock(frame: float) -> str:
    sec = max(0, int(round(frame / LOGIC_FPS)))
    m, s = divmod(sec, 60)
    return f"{m:02d}:{s:02d}"


def clean_template_name(name: str) -> str:
    for prefix in ("AirF_", "Lazr_", "SupW_", "Tank_", "Infa_", "Nuke_", "Chem_", "Demo_", "Slth_"):
        if name.startswith(prefix):
            name = name[len(prefix) :]
            break
    for prefix in (
        "AmericaInfantry",
        "AmericaVehicle",
        "AmericaTank",
        "AmericaJet",
        "America",
        "ChinaInfantry",
        "ChinaVehicle",
        "ChinaTank",
        "ChinaJet",
        "China",
        "GLAInfantry",
        "GLAVehicle",
        "GLATank",
        "GLA",
        "Superweapon",
        "SpecialPower",
    ):
        if name.startswith(prefix):
            name = name[len(prefix) :]
            break
    return name


def shorten_text(text: str, max_len: int) -> str:
    if len(text) <= max_len:
        return text
    return text[: max(1, max_len - 1)] + "…"


# ---------------------------------------------------------------------------
# Self-contained Zero Hour .map (RefPack + CkMp) parser
# ---------------------------------------------------------------------------

def decompress_ear(raw: bytes) -> bytes:
    """Decompress EA RefPack (`EAR\\x00`) container bytes, or return raw bytes if uncompressed."""
    if len(raw) < 12 or raw[:4] != b"EAR\x00":
        return raw
    pos = 8
    flags = struct.unpack_from(">H", raw, pos)[0]
    pos += 2
    if flags & 0x8000:
        out_len = struct.unpack_from(">I", raw, pos)[0]
        pos += 4
    else:
        out_len = (raw[pos] << 16) | (raw[pos + 1] << 8) | raw[pos + 2]
        pos += 3
    out = bytearray()
    n = len(raw)
    while pos < n:
        b0 = raw[pos]
        pos += 1
        if not (b0 & 0x80):
            b1 = raw[pos]
            pos += 1
            lit = b0 & 3
            copy_len = ((b0 >> 2) & 7) + 3
            dist = ((b0 & 0x60) << 3) + b1 + 1
        elif not (b0 & 0x40):
            b1 = raw[pos]
            b2 = raw[pos + 1]
            pos += 2
            lit = b1 >> 6
            copy_len = (b0 & 0x3F) + 4
            dist = ((b1 & 0x3F) << 8) + b2 + 1
        elif not (b0 & 0x20):
            b1 = raw[pos]
            b2 = raw[pos + 1]
            b3 = raw[pos + 2]
            pos += 3
            lit = b0 & 3
            copy_len = ((b0 & 0x0C) << 6) + b3 + 5
            dist = ((b0 & 0x10) << 12) + (b1 << 8) + b2 + 1
        else:
            lit = ((b0 & 0x1F) + 1) * 4
            if lit > 0x70:
                lit = b0 & 3
                if lit:
                    out.extend(raw[pos : pos + lit])
                break
            copy_len = 0
            dist = 0
        if lit:
            out.extend(raw[pos : pos + lit])
            pos += lit
        if copy_len:
            for _ in range(copy_len):
                out.append(out[-dist])
    if out_len and len(out) != out_len:
        # Preserve decompressed bytes if header mismatch is benign; sanity-check non-empty.
        if not out:
            raise ValueError("RefPack decompression produced empty output")
    return bytes(out)


@dataclass
class ParsedMapTerrain:
    map_width: float
    map_height: float
    heights_playable: np.ndarray  # shape (play_h, play_w), uint8
    water_polygons: list[tuple[list[tuple[float, float]], float]]  # ([(wx, wy)], avg_water_z)


def parse_map_terrain(map_path: Path) -> ParsedMapTerrain:
    """Parse playable heightmap and water polygons from a Zero Hour `.map` file."""
    data = decompress_ear(map_path.read_bytes())
    if data[:4] != b"CkMp":
        raise ValueError(f"Unsupported map header in {map_path}: {data[:4]!r}")

    p = 4
    n_syms = struct.unpack_from("<I", data, p)[0]
    p += 4
    syms: dict[int, str] = {}
    for _ in range(n_syms):
        sl = data[p]
        p += 1
        name = data[p : p + sl].decode("ascii", errors="replace")
        p += sl
        sid = struct.unpack_from("<I", data, p)[0]
        p += 4
        syms[sid] = name

    hm_heights: np.ndarray | None = None
    border = 0
    play_w = 0
    play_h = 0
    water_polys: list[tuple[list[tuple[float, float]], float]] = []

    while p + 10 <= len(data):
        cid, ver, clen = struct.unpack_from("<IHI", data, p)
        p += 10
        cname = syms.get(cid, "")
        end = p + clen

        if cname == "HeightMapData":
            hp = p
            w = struct.unpack_from("<I", data, hp)[0]
            h = struct.unpack_from("<I", data, hp + 4)[0]
            hp += 8
            if ver >= 3:
                border = struct.unpack_from("<I", data, hp)[0]
                hp += 4
            else:
                border = 0
            play_w = max(1, w - 2 * border)
            play_h = max(1, h - 2 * border)
            if ver >= 4:
                nb = struct.unpack_from("<I", data, hp)[0]
                hp += 4
                if nb > 0:
                    bw, bh = struct.unpack_from("<II", data, hp)
                    if bw > 0 and bh > 0:
                        play_w, play_h = bw, bh
                hp += nb * 8
            area = struct.unpack_from("<I", data, hp)[0]
            hp += 4
            arr = np.frombuffer(data, dtype=np.uint8, count=area, offset=hp)
            if arr.size == w * h:
                grid = arr.reshape((h, w))
                y0 = min(border, max(0, h - 1))
                x0 = min(border, max(0, w - 1))
                y1 = min(h, y0 + play_h)
                x1 = min(w, x0 + play_w)
                hm_heights = grid[y0:y1, x0:x1].copy()
                play_h, play_w = hm_heights.shape
        elif cname == "PolygonTriggers":
            tp = p
            cnt = struct.unpack_from("<i", data, tp)[0]
            tp += 4
            for _ in range(max(0, cnt)):
                nlen = struct.unpack_from("<H", data, tp)[0]
                tp += 2 + nlen
                if ver >= 4:
                    llen = struct.unpack_from("<H", data, tp)[0]
                    tp += 2 + llen
                _tid = struct.unpack_from("<i", data, tp)[0]
                tp += 4
                is_water = bool(data[tp]) if ver >= 2 else False
                tp += 1 if ver >= 2 else 0
                if ver >= 3:
                    tp += 5  # isRiver (u8) + riverStart (i32)
                npts = struct.unpack_from("<i", data, tp)[0]
                tp += 4
                pts: list[tuple[float, float]] = []
                zs: list[float] = []
                for _i in range(max(0, npts)):
                    px, py, pz = struct.unpack_from("<iii", data, tp)
                    tp += 12
                    pts.append((float(px), float(py)))
                    zs.append(float(pz))
                if is_water and len(pts) >= 3:
                    avg_z = sum(zs) / len(zs)
                    water_polys.append((pts, avg_z))
        p = end

    if hm_heights is None:
        raise ValueError(f"HeightMapData chunk not found in {map_path}")

    return ParsedMapTerrain(
        map_width=float(play_w) * MAP_XY_FACTOR,
        map_height=float(play_h) * MAP_XY_FACTOR,
        heights_playable=hm_heights,
        water_polygons=water_polys,
    )


# ---------------------------------------------------------------------------
# Coordinate projection & static background builder
# ---------------------------------------------------------------------------

@dataclass
class Viewport:
    left: int
    top: int
    width: int
    height: int
    map_w: float
    map_h: float

    def to_px(self, wx: float, wy: float) -> tuple[int, int]:
        u = max(-0.02, min(1.02, wx / max(self.map_w, 1.0)))
        v = max(-0.02, min(1.02, wy / max(self.map_h, 1.0)))
        px = int(round(self.left + u * (self.width - 1)))
        py = int(round(self.top + (1.0 - v) * (self.height - 1)))
        return px, py

    def radius_px(self, world_r: float) -> int:
        scale = min(self.width / max(self.map_w, 1.0), self.height / max(self.map_h, 1.0))
        return max(1, int(round(world_r * scale)))


def make_map_viewport(map_w: float, map_h: float) -> Viewport:
    area_left, area_top = 20, 62
    area_w, area_h = MAP_W - 40, MAP_H - 52 - 74 - 18
    aspect = max(0.25, min(4.0, map_w / max(map_h, 1.0)))
    if area_w / area_h >= aspect:
        vh = area_h
        vw = int(round(vh * aspect))
    else:
        vw = area_w
        vh = int(round(vw / aspect))
    vx = area_left + (area_w - vw) // 2
    vy = area_top + (area_h - vh) // 2
    return Viewport(left=vx, top=vy, width=vw, height=vh, map_w=map_w, map_h=map_h)


def build_terrain_background(
    vp: Viewport,
    terrain: ParsedMapTerrain | None,
    p_start: tuple[float, float] | None,
    enemy_center: tuple[float, float] | None,
    water_barrier: bool,
) -> np.ndarray:
    canvas = np.full((MAP_H, MAP_W, 3), C_BG_DARK, dtype=np.uint8)
    cv2.rectangle(canvas, (vp.left - 2, vp.top - 2), (vp.left + vp.width + 1, vp.top + vp.height + 1), C_BORDER, 2)

    if terrain is not None and terrain.heights_playable.size > 0:
        h_world = terrain.heights_playable.astype(np.float32) * MAP_HEIGHT_SCALE
        # Flip vertically so world y=0 is at the bottom (South) and y=map_h is at top (North).
        h_disp = np.flipud(h_world)
        h_resized = cv2.resize(h_disp, (vp.width, vp.height), interpolation=cv2.INTER_LINEAR)

        # Directional NW hillshade
        dy, dx = np.gradient(h_resized)
        lx, ly, lz = -0.60, -0.50, 0.62
        nx, ny, nz = -dx * 0.45, -dy * 0.45, np.ones_like(h_resized)
        norm = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
        shade = np.clip((nx * lx + ny * ly + nz * lz) / norm, 0.25, 1.18)

        h_min = float(np.percentile(h_resized, 2))
        h_max = max(h_min + 1.0, float(np.percentile(h_resized, 98)))
        hn = np.clip((h_resized - h_min) / (h_max - h_min), 0.0, 1.0)

        # Muted tactical terrain ramp (dark olive-slate lowlands -> muted khaki-stone highlands)
        r = np.interp(hn, [0.0, 0.35, 0.7, 1.0], [52, 74, 102, 128])
        g = np.interp(hn, [0.0, 0.35, 0.7, 1.0], [64, 80, 98, 118])
        b = np.interp(hn, [0.0, 0.35, 0.7, 1.0], [52, 62, 76, 94])
        rgb = np.stack([b, g, r], axis=-1) * shade[..., None]  # BGR
        bgr = np.clip(rgb, 14, 215).astype(np.uint8)

        # Water polygon mask (inside polygon AND terrain below water_z)
        water_mask = np.zeros((vp.height, vp.width), dtype=np.uint8)
        for pts, wz in terrain.water_polygons:
            poly_px = np.array(
                [[int(round((x / max(vp.map_w, 1.0)) * (vp.width - 1))),
                  int(round((1.0 - y / max(vp.map_h, 1.0)) * (vp.height - 1)))] for x, y in pts],
                dtype=np.int32,
            )
            pmask = np.zeros((vp.height, vp.width), dtype=np.uint8)
            cv2.fillPoly(pmask, [poly_px], 255)
            submerged = (pmask > 0) & (h_resized < wz + 0.5)
            water_mask[submerged] = 255
            if np.any(submerged):
                depth = np.clip((wz - h_resized[submerged]) / 25.0, 0.0, 1.0)
                bgr[submerged, 0] = np.clip(118 + (1.0 - depth) * 30, 80, 160).astype(np.uint8)
                bgr[submerged, 1] = np.clip(72 + (1.0 - depth) * 28, 45, 115).astype(np.uint8)
                bgr[submerged, 2] = np.clip(32 + (1.0 - depth) * 18, 20, 62).astype(np.uint8)

        # Subtle shoreline highlight
        if np.any(water_mask):
            edges = cv2.Canny(water_mask, 50, 150)
            bgr[edges > 0] = (178, 142, 92)

        canvas[vp.top : vp.top + vp.height, vp.left : vp.left + vp.width] = bgr
    else:
        canvas[vp.top : vp.top + vp.height, vp.left : vp.left + vp.width] = (38, 44, 42)

    # Subtle 500-unit tactical grid
    overlay = canvas.copy()
    step = 500.0
    gx = step
    while gx < vp.map_w:
        x_px, _ = vp.to_px(gx, 0.0)
        cv2.line(overlay, (x_px, vp.top), (x_px, vp.top + vp.height), (82, 90, 96), 1)
        gx += step
    gy = step
    while gy < vp.map_h:
        _, y_px = vp.to_px(0.0, gy)
        cv2.line(overlay, (vp.left, y_px), (vp.left + vp.width, y_px), (82, 90, 96), 1)
        gy += step
    cv2.addWeighted(overlay, 0.25, canvas, 0.75, 0.0, canvas)

    # Static anchor labels
    if p_start is not None:
        px, py = vp.to_px(p_start[0], p_start[1])
        cv2.circle(canvas, (px, py), 16, (230, 195, 85), 1, cv2.LINE_AA)
        cv2.putText(canvas, "P1", (px - 10, py - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.44, (240, 220, 130), 1, cv2.LINE_AA)
    if enemy_center is not None:
        ex, ey = vp.to_px(enemy_center[0], enemy_center[1])
        cv2.circle(canvas, (ex, ey), 20, (80, 95, 220), 1, cv2.LINE_AA)
        cv2.putText(canvas, "ENEMY", (ex - 22, ey - 24), cv2.FONT_HERSHEY_SIMPLEX, 0.44, (130, 140, 240), 1, cv2.LINE_AA)
    if water_barrier:
        cv2.putText(
            canvas,
            "WATER BARRIER MAP",
            (vp.left + 12, vp.top + 22),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.46,
            (215, 195, 110),
            1,
            cv2.LINE_AA,
        )

    # Bottom compact legend bar
    leg_y = MAP_H - 72
    cv2.rectangle(canvas, (0, leg_y), (MAP_W, MAP_H), (22, 25, 31), -1)
    cv2.line(canvas, (0, leg_y), (MAP_W, leg_y), C_BORDER, 1)
    legend_rows = [
        [
            ("sq", LOCAL_BLD_COLORS_BGR["cc"], "CC"),
            ("sq", LOCAL_BLD_COLORS_BGR["power"], "Power"),
            ("sq", LOCAL_BLD_COLORS_BGR["supply"], "Supply/Inc"),
            ("sq", LOCAL_BLD_COLORS_BGR["production"], "Prod"),
            ("sq", LOCAL_BLD_COLORS_BGR["defense"], "Def"),
            ("sq", LOCAL_BLD_COLORS_BGR["tech"], "Tech"),
            ("sq", LOCAL_BLD_COLORS_BGR["superweapon"], "SW"),
            ("dot", C_BLUE, "Veh"),
            ("dot", C_CYAN, "Inf"),
            ("tri", C_GOLD, "Harv"),
            ("sq_s", (90, 245, 255), "Bld"),
            ("chev", (245, 250, 255), "Air"),
        ],
        [
            ("hex", C_GRAY, "Oil:N"),
            ("hex", C_GREEN, "Oil:Own"),
            ("sq", C_RED, "Enemy Clear"),
            ("sq", (75, 108, 175), "Fog"),
            ("sq", (68, 72, 118), "Shroud"),
            ("ring", C_LAVENDER, "AP Camp"),
            ("ring", C_RED, "Wave"),
            ("arr", (85, 120, 255), "AtkMove"),
            ("arr", C_LIME, "Capture"),
            ("arr", C_TEAL, "Garr"),
            ("arr", C_MAGENTA, "Power"),
        ],
    ]
    for r_idx, items in enumerate(legend_rows):
        x = 22
        y = leg_y + 21 + r_idx * 29
        for shape, col, label in items:
            if shape == "sq":
                cv2.rectangle(canvas, (x, y - 5), (x + 10, y + 5), col, -1)
            elif shape == "sq_s":
                cv2.rectangle(canvas, (x + 1, y - 4), (x + 9, y + 4), col, -1)
            elif shape == "dot":
                cv2.circle(canvas, (x + 5, y), 4, col, -1, cv2.LINE_AA)
            elif shape == "tri":
                pts = np.array([[x + 5, y - 5], [x, y + 5], [x + 10, y + 5]], np.int32)
                cv2.fillPoly(canvas, [pts], col)
            elif shape == "chev":
                pts = np.array([[x + 5, y - 5], [x + 10, y + 5], [x + 5, y + 2], [x, y + 5]], np.int32)
                cv2.fillPoly(canvas, [pts], col)
            elif shape == "hex":
                pts = np.array([[x + 5, y - 6], [x + 10, y - 3], [x + 10, y + 3], [x + 5, y + 6], [x, y + 3], [x, y - 3]], np.int32)
                cv2.fillPoly(canvas, [pts], col)
            elif shape == "ring":
                cv2.circle(canvas, (x + 5, y), 5, col, 2, cv2.LINE_AA)
            elif shape == "arr":
                cv2.arrowedLine(canvas, (x - 2, y), (x + 12, y), col, 2, tipLength=0.45)
            cv2.putText(canvas, label, (x + 15, y + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.39, C_TEXT, 1, cv2.LINE_AA)
            x += 18 + int(len(label) * 7.8) + (18 if r_idx == 1 else 8)

    return canvas


# ---------------------------------------------------------------------------
# Event loading & interpolation helpers
# ---------------------------------------------------------------------------

def load_match_data(run_dir: Path) -> dict[str, Any]:
    events_path = run_dir / "events.jsonl"
    if not events_path.is_file():
        raise FileNotFoundError(f"events.jsonl not found in {run_dir}")

    scenario_start: dict[str, Any] = {}
    scenario_end: dict[str, Any] = {}
    telemetry: list[dict[str, Any]] = []
    spatial: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []
    check_kills: list[dict[str, Any]] = []

    with events_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            ev = json.loads(line)
            etype = ev.get("event")
            if etype == "scenario_start":
                scenario_start = ev
            elif etype == "scenario_end":
                scenario_end = ev
            elif etype == "telemetry":
                telemetry.append(ev)
            elif etype == "spatial":
                spatial.append(ev)
            elif etype == "action_executed":
                actions.append(ev)
            elif etype == "check_kill":
                check_kills.append(ev)

    decisions: list[dict[str, Any]] = []
    dec_path = run_dir / "bot_decisions.jsonl"
    if dec_path.is_file():
        with dec_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    decisions.append(json.loads(line))
    else:
        log_path = run_dir / "controller-log.json"
        if log_path.is_file():
            for row in json.loads(log_path.read_text(encoding="utf-8")):
                decisions.append(
                    {
                        "frame": int(row.get("frame", 0)),
                        "timeSec": round(int(row.get("frame", 0)) / LOGIC_FPS, 2),
                        "phase": "MACRO",
                        "subsystem": "bot",
                        "note": str(row.get("action", "")),
                        "why": "",
                    }
                )

    meta_path = run_dir / "match_meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
    summary_path = run_dir / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else {}
    receipt_path = run_dir / "runner-receipt.json"
    receipt = json.loads(receipt_path.read_text(encoding="utf-8")) if receipt_path.is_file() else {}

    telemetry.sort(key=lambda r: int(r.get("frame", 0)))
    spatial.sort(key=lambda r: int(r.get("frame", 0)))
    actions.sort(key=lambda r: int(r.get("frame", 0)))
    decisions.sort(key=lambda r: int(r.get("frame", 0)))

    # Pre-index oil derrick ownership flips across telemetry frames.
    oil_flips: list[tuple[int, float, float, str]] = []
    prev_oil_owner: dict[int, str] = {}
    for t in telemetry:
        tf = int(t.get("frame", 0))
        for tb in t.get("neutralTechBuildings") or []:
            oid = int(tb.get("objectId", -1))
            owner = str(tb.get("owner", "neutral"))
            if oid in prev_oil_owner and prev_oil_owner[oid] != owner:
                oil_flips.append((tf, float(tb.get("x", 0.0)), float(tb.get("y", 0.0)), owner))
            prev_oil_owner[oid] = owner

    # Map check kills to their last known guard coordinates.
    check_coords: dict[str, tuple[float, float]] = {}
    for t in telemetry:
        for u in ((t.get("spawnedChecks") or {}).get("units") or []):
            cid = str(u.get("checkId", ""))
            if cid and cid not in check_coords:
                check_coords[cid] = (float(u.get("guardX", 0.0)), float(u.get("guardY", 0.0)))
    kill_pulses: list[tuple[int, float, float, str]] = []
    for k in check_kills:
        cid = str(k.get("checkId", ""))
        if cid in check_coords:
            kx, ky = check_coords[cid]
            kill_pulses.append((int(k.get("frame", 0)), kx, ky, str(k.get("tier", "medium"))))

    return {
        "scenarioStart": scenario_start,
        "scenarioEnd": scenario_end,
        "telemetry": telemetry,
        "telemetryFrames": [int(t.get("frame", 0)) for t in telemetry],
        "spatial": spatial,
        "spatialFrames": [int(s.get("frame", 0)) for s in spatial],
        "actions": actions,
        "decisions": decisions,
        "decisionFrames": [int(d.get("frame", 0)) for d in decisions],
        "oilFlips": oil_flips,
        "killPulses": kill_pulses,
        "meta": meta,
        "summary": summary,
        "receipt": receipt,
    }


def _interp_list(
    prev_items: list[dict[str, Any]],
    next_items: list[dict[str, Any]],
    alpha: float,
    max_jump: float = 420.0,
) -> list[dict[str, Any]]:
    if not prev_items:
        return next_items
    if alpha <= 0.001 or not next_items:
        return prev_items
    next_by_id = {int(it["id"]): it for it in next_items if "id" in it}
    out: list[dict[str, Any]] = []
    for p in prev_items:
        pid = p.get("id")
        if pid is not None and int(pid) in next_by_id:
            n = next_by_id[int(pid)]
            px, py = float(p["x"]), float(p["y"])
            nx, ny = float(n["x"]), float(n["y"])
            if math.hypot(nx - px, ny - py) <= max_jump:
                q = dict(p)
                q["x"] = px + (nx - px) * alpha
                q["y"] = py + (ny - py) * alpha
                q["hpPct"] = float(p.get("hpPct", 100.0)) + (float(n.get("hpPct", 100.0)) - float(p.get("hpPct", 100.0))) * alpha
                out.append(q)
                continue
        out.append(p)
    return out


def _draw_dashed_line(
    img: np.ndarray,
    p1: tuple[int, int],
    p2: tuple[int, int],
    color: tuple[int, int, int],
    thickness: int = 1,
    dash_px: int = 10,
) -> None:
    x1, y1 = p1
    x2, y2 = p2
    dist = math.hypot(x2 - x1, y2 - y1)
    if dist < 1.0:
        return
    steps = max(1, int(dist / dash_px))
    for i in range(0, steps, 2):
        t0 = i / steps
        t1 = min(1.0, (i + 1) / steps)
        a = (int(round(x1 + (x2 - x1) * t0)), int(round(y1 + (y2 - y1) * t0)))
        b = (int(round(x1 + (x2 - x1) * t1)), int(round(y1 + (y2 - y1) * t1)))
        cv2.line(img, a, b, color, thickness, cv2.LINE_AA)


def _compute_outcome_label(data: dict[str, Any], final_frame: int) -> tuple[str, tuple[int, int, int]]:
    end = data["scenarioEnd"]
    tel = data["telemetry"]
    last_t = tel[-1] if tel else {}
    counters = end.get("counters") or last_t.get("counters") or {}
    if end.get("victorious") is True or counters.get("victory") is True:
        return f"VICTORY ({format_clock(final_frame)})", C_LIME
    if end.get("victorious") is False or counters.get("defeat") is True:
        return f"DEFEAT ({format_clock(final_frame)})", C_RED
    cc_dead = next((int(t.get("frame", 0)) for t in tel if int(t.get("frame", 0)) >= 120 and int(t.get("commandCenterCount", 1)) == 0), None)
    last_prod = int(last_t.get("productionBuildingCount", 0))
    if cc_dead is not None and last_prod == 0:
        return f"BASE WIPED ({format_clock(cc_dead)})", C_RED
    if cc_dead is not None:
        return f"CC LOST ({format_clock(cc_dead)})", C_ORANGE
    horizon = int(data["meta"].get("horizon", 0))
    if horizon and final_frame >= horizon - 120:
        tag = "HELD" if horizon <= 28000 else "SURVIVED"
        return f"{tag} ({format_clock(final_frame)})", C_GREEN
    return f"ENDED ({format_clock(final_frame)})", C_CYAN


def _put_text_halo(
    img: np.ndarray,
    text: str,
    org: tuple[int, int],
    scale: float,
    color: tuple[int, int, int],
    thickness: int = 1,
) -> None:
    cv2.putText(img, text, org, cv2.FONT_HERSHEY_SIMPLEX, scale, (14, 16, 20), thickness + 2, cv2.LINE_AA)
    cv2.putText(img, text, org, cv2.FONT_HERSHEY_SIMPLEX, scale, color, thickness, cv2.LINE_AA)


def _draw_hp_bar(img: np.ndarray, cx: int, top_y: int, w: int, hp_pct: float) -> None:
    hp = max(0.0, min(100.0, hp_pct))
    x0 = cx - w // 2
    cv2.rectangle(img, (x0, top_y), (x0 + w, top_y + 3), (15, 18, 22), -1)
    fill_w = max(1, int(round(w * (hp / 100.0))))
    col = C_GREEN if hp >= 60.0 else (C_AMBER if hp >= 30.0 else C_RED)
    cv2.rectangle(img, (x0, top_y), (x0 + fill_w, top_y + 3), col, -1)


# ---------------------------------------------------------------------------
# Per-frame tactical map renderer
# ---------------------------------------------------------------------------

def render_map_frame(
    bg: np.ndarray,
    vp: Viewport,
    data: dict[str, Any],
    cur_frame: float,
    tel: dict[str, Any],
    sp_prev: dict[str, Any] | None,
    sp_next: dict[str, Any] | None,
    alpha: float,
    speed: float,
    phase_label: str,
    outcome_banner: tuple[str, tuple[int, int, int]] | None,
    title: str,
    cash_badge: str,
) -> np.ndarray:
    canvas = bg.copy()
    t_frame = int(round(cur_frame))

    # Top header bar
    cv2.rectangle(canvas, (0, 0), (MAP_W, 54), (20, 23, 30), -1)
    cv2.line(canvas, (0, 54), (MAP_W, 54), C_BORDER, 1)
    cv2.putText(canvas, shorten_text(title, 48), (18, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.60, C_TEXT, 1, cv2.LINE_AA)

    # Cash mode pill
    cv2.rectangle(canvas, (MAP_W - 395, 14), (MAP_W - 268, 40), (42, 48, 62), -1)
    cv2.rectangle(canvas, (MAP_W - 395, 14), (MAP_W - 268, 40), C_AMBER if "AP" in cash_badge else C_CYAN, 1)
    cv2.putText(canvas, cash_badge, (MAP_W - 384, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.44, C_TEXT, 1, cv2.LINE_AA)

    # Speed badge
    cv2.putText(canvas, f"{speed:.0f}x", (MAP_W - 252, 33), cv2.FONT_HERSHEY_SIMPLEX, 0.50, C_MUTED, 1, cv2.LINE_AA)

    # Active phase tag
    p_rgb = PHASE_COLORS_RGB.get(phase_label, (190, 200, 215))
    p_bgr = (p_rgb[2], p_rgb[1], p_rgb[0])
    cv2.rectangle(canvas, (MAP_W - 208, 14), (MAP_W - 118, 40), (36, 40, 50), -1)
    cv2.rectangle(canvas, (MAP_W - 208, 14), (MAP_W - 118, 40), p_bgr, 1)
    cv2.putText(canvas, phase_label, (MAP_W - 196, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.44, p_bgr, 1, cv2.LINE_AA)

    # Big game clock
    cv2.putText(canvas, format_clock(cur_frame), (MAP_W - 102, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.80, (255, 255, 255), 2, cv2.LINE_AA)

    # 1. AP check camp faint legend markers (grouped around guard positions)
    ap_units = ((tel.get("spawnedChecks") or {}).get("units") or [])
    if ap_units:
        ap_overlay = canvas.copy()
        drawn_clusters: dict[str, tuple[float, float, int, str]] = {}
        for u in ap_units:
            cid = str(u.get("clusterId", "c"))
            gx, gy = float(u.get("guardX", 0.0)), float(u.get("guardY", 0.0))
            tier = str(u.get("tier", "medium"))[:1].upper()
            if cid not in drawn_clusters:
                drawn_clusters[cid] = (gx, gy, 1, tier)
            else:
                ox, oy, oc, ot = drawn_clusters[cid]
                drawn_clusters[cid] = (ox + gx, oy + gy, oc + 1, ot)
        for cid, (sx, sy, cnt, tier) in drawn_clusters.items():
            cx, cy = vp.to_px(sx / cnt, sy / cnt)
            cv2.circle(ap_overlay, (cx, cy), max(12, vp.radius_px(90.0)), C_LAVENDER, 1, cv2.LINE_AA)
            _put_text_halo(ap_overlay, f"AP:{tier}({cnt})", (cx - 22, cy - 15), 0.34, C_LAVENDER, 1)
        cv2.addWeighted(ap_overlay, 0.72, canvas, 0.28, 0.0, canvas)

    # 2. Supply docks (filled amber diamond so distinct from under-construction building outlines)
    docks = (sp_prev or {}).get("supplyDocks") or []
    for dk in docks:
        dx, dy = vp.to_px(float(dk["x"]), float(dk["y"]))
        boxes = int(dk.get("boxes", 0))
        col = C_AMBER if boxes > 0 else (78, 82, 90)
        pts = np.array([[dx, dy - 6], [dx + 6, dy], [dx, dy + 6], [dx - 6, dy]], np.int32)
        cv2.fillPoly(canvas, [pts], col)
        cv2.polylines(canvas, [pts], True, (24, 24, 26), 1, cv2.LINE_AA)
        if boxes > 0:
            pct = min(100.0, (boxes / 400.0) * 100.0)
            bw = max(2, int(round(12 * pct / 100.0)))
            cv2.rectangle(canvas, (dx - 6, dy + 8), (dx - 6 + bw, dy + 10), C_GOLD, -1)

    # 3. Neutral/captured oil derricks & tech buildings
    for tb in (tel.get("neutralTechBuildings") or []):
        ox, oy = vp.to_px(float(tb["x"]), float(tb["y"]))
        owner = str(tb.get("owner", "neutral"))
        col = C_GREEN if owner == "local" else (C_RED if owner == "enemy" else C_GRAY)
        pts = np.array([[ox, oy - 9], [ox + 8, oy - 4], [ox + 8, oy + 4], [ox, oy + 9], [ox - 8, oy + 4], [ox - 8, oy - 4]], np.int32)
        cv2.fillPoly(canvas, [pts], col)
        cv2.polylines(canvas, [pts], True, (22, 24, 28), 1, cv2.LINE_AA)
        cv2.putText(canvas, "OIL", (ox - 10, oy + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.30, col, 1, cv2.LINE_AA)

    # Ownership flip pulses
    for ff, fx, fy, fowner in data["oilFlips"]:
        age = cur_frame - ff
        if 0.0 <= age <= 160.0:
            prog = age / 160.0
            px, py = vp.to_px(fx, fy)
            col = C_GREEN if fowner == "local" else (C_RED if fowner == "enemy" else C_GRAY)
            rad = int(12 + prog * 36)
            cv2.circle(canvas, (px, py), rad, col, 2, cv2.LINE_AA)

    # 4. Neutral garrisoned buildings
    for gb in (tel.get("garrisonableBuildings") or []):
        if gb.get("owner") != "neutral":
            continue
        cnt = int(gb.get("count", 0))
        if cnt <= 0:
            continue
        gx, gy = vp.to_px(float(gb["x"]), float(gb["y"]))
        mx = int(gb.get("max", 0))
        cv2.rectangle(canvas, (gx - 6, gy - 6), (gx + 6, gy + 6), (70, 150, 140), -1)
        cv2.rectangle(canvas, (gx - 6, gy - 6), (gx + 6, gy + 6), C_TEAL, 1)
        cv2.putText(canvas, f"{cnt}/{mx}", (gx - 9, gy - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.32, C_TEAL, 1, cv2.LINE_AA)

    # 5. Incoming enemy wave pressure ring + centroid reticle
    wave = tel.get("enemyWavePressureNearBase") or {}
    wave_u = int(wave.get("unitCount", 0))
    wave_cost = int(wave.get("totalCost", 0))
    base_anchor = tel.get("baseAnchor")
    if wave_u > 0 and isinstance(base_anchor, dict):
        ax, ay = vp.to_px(float(base_anchor["x"]), float(base_anchor["y"]))
        rad = vp.radius_px(float(wave.get("radius", 600.0)))
        pulse = 0.5 + 0.5 * math.sin(cur_frame * 0.14)
        ov = canvas.copy()
        cv2.circle(ov, (ax, ay), rad, C_RED, 2, cv2.LINE_AA)
        cv2.addWeighted(ov, 0.35 + 0.35 * pulse, canvas, 0.65 - 0.35 * pulse, 0.0, canvas)
        cent = wave.get("centroid")
        if isinstance(cent, dict):
            wx, wy = vp.to_px(float(cent["x"]), float(cent["y"]))
            cv2.circle(canvas, (wx, wy), 10 + int(6 * pulse), C_RED, 2, cv2.LINE_AA)
            cv2.line(canvas, (wx - 14, wy), (wx + 14, wy), C_RED, 1)
            cv2.line(canvas, (wx, wy - 14), (wx, wy + 14), C_RED, 1)
            _put_text_halo(canvas, f"WAVE {wave_u}u (${wave_cost})", (wx + 14, wy - 12), 0.42, (150, 155, 255), 1)

    # 6. Enemies (structures first, then units)
    enemies = _interp_list(
        (sp_prev or {}).get("enemies") or [],
        (sp_next or {}).get("enemies") or [],
        alpha,
    )
    fog_overlay = canvas.copy()
    has_fog = False
    for e in enemies:
        if e.get("isApCheck"):
            continue
        ex, ey = vp.to_px(float(e["x"]), float(e["y"]))
        shroud = str(e.get("shroud", "shrouded"))
        is_struct = bool(e.get("isStructure"))
        hp_pct = float(e.get("hpPct", 100.0))
        cat = str(e.get("category", "other"))
        if shroud == "clear":
            col = (210, 60, 250) if cat == "superweapon" else (C_RED if is_struct else (90, 95, 255))
            if is_struct:
                s = 8 if cat in ("cc", "superweapon") else (6 if cat in ("production", "defense", "tech") else 5)
                cv2.rectangle(canvas, (ex - s, ey - s), (ex + s, ey + s), col, -1)
                cv2.rectangle(canvas, (ex - s, ey - s), (ex + s, ey + s), (28, 22, 24), 1)
                if hp_pct < 95.0:
                    _draw_hp_bar(canvas, ex, ey - s - 6, 16, hp_pct)
            else:
                if cat == "air":
                    pts = np.array([[ex, ey - 5], [ex + 5, ey + 4], [ex, ey + 1], [ex - 5, ey + 4]], np.int32)
                    cv2.fillPoly(canvas, [pts], (120, 125, 255))
                elif cat == "infantry":
                    cv2.circle(canvas, (ex, ey), 3, (110, 115, 250), -1, cv2.LINE_AA)
                else:
                    cv2.rectangle(canvas, (ex - 4, ey - 4), (ex + 4, ey + 4), col, -1)
        else:
            has_fog = True
            col = (75, 108, 175) if shroud == "fogged" else (68, 72, 118)
            if is_struct:
                s = 6 if cat in ("cc", "superweapon", "production") else 4
                cv2.rectangle(fog_overlay, (ex - s, ey - s), (ex + s, ey + s), col, -1)
            else:
                cv2.circle(fog_overlay, (ex, ey), 2, col, -1)
    if has_fog:
        cv2.addWeighted(fog_overlay, 0.52, canvas, 0.48, 0.0, canvas)

    # 7. Local buildings
    local_blds = (sp_prev or {}).get("localBuildings") or []
    for b in local_blds:
        bx, by = vp.to_px(float(b["x"]), float(b["y"]))
        cat = str(b.get("category", "other"))
        under_con = bool(b.get("isUnderConstruction"))
        hp_pct = float(b.get("hpPct", 100.0))
        col = LOCAL_BLD_COLORS_BGR.get(cat, LOCAL_BLD_COLORS_BGR["other"])
        s = 10 if cat in ("cc", "superweapon") else (8 if cat in ("production", "supply", "tech", "income") else 6)
        if under_con:
            cv2.rectangle(canvas, (bx - s, by - s), (bx + s, by + s), col, 1, cv2.LINE_AA)
            cv2.line(canvas, (bx - s, by - s), (bx + s, by + s), col, 1, cv2.LINE_AA)
        else:
            cv2.rectangle(canvas, (bx - s, by - s), (bx + s, by + s), col, -1)
            cv2.rectangle(canvas, (bx - s, by - s), (bx + s, by + s), (18, 22, 26), 1)
        if hp_pct < 95.0:
            _draw_hp_bar(canvas, bx, by - s - 6, 18, hp_pct)
        if "garrisonMax" in b and int(b.get("garrisonMax", 0)) > 0:
            gc = int(b.get("garrisonCount", 0))
            gm = int(b.get("garrisonMax", 0))
            if gc > 0:
                cv2.putText(canvas, f"{gc}/{gm}", (bx - 9, by + s + 10), cv2.FONT_HERSHEY_SIMPLEX, 0.31, (255, 255, 255), 1, cv2.LINE_AA)

    # 8. Local units (interpolated smoothly)
    local_units = _interp_list(
        (sp_prev or {}).get("localUnits") or [],
        (sp_next or {}).get("localUnits") or [],
        alpha,
    )
    for u in local_units:
        cat = str(u.get("category", "vehicle"))
        if cat == "garrisoned":
            continue
        ux, uy = vp.to_px(float(u["x"]), float(u["y"]))
        hp_pct = float(u.get("hpPct", 100.0))
        if cat == "builder":
            cv2.rectangle(canvas, (ux - 4, uy - 4), (ux + 4, uy + 4), (90, 245, 255), -1)
            cv2.rectangle(canvas, (ux - 4, uy - 4), (ux + 4, uy + 4), (20, 24, 28), 1)
        elif cat == "harvester":
            pts = np.array([[ux, uy - 5], [ux - 5, uy + 4], [ux + 5, uy + 4]], np.int32)
            cv2.fillPoly(canvas, [pts], C_GOLD)
        elif cat == "air":
            pts = np.array([[ux, uy - 6], [ux + 5, ey := uy + 5], [ux, uy + 2], [ux - 5, ey]], np.int32)
            cv2.fillPoly(canvas, [pts], (245, 250, 255))
            cv2.polylines(canvas, [pts], True, C_BLUE, 1, cv2.LINE_AA)
        elif cat == "infantry":
            cv2.circle(canvas, (ux, uy), 3, C_CYAN, -1, cv2.LINE_AA)
        else:
            tname = str(u.get("template", ""))
            big = any(k in tname for k in ("Emperor", "Overlord", "Tomahawk", "NukeLauncher", "RocketBuggy", "Scud"))
            s = 5 if big else 4
            cv2.rectangle(canvas, (ux - s, uy - s), (ux + s, uy + s), C_BLUE, -1)
            cv2.rectangle(canvas, (ux - s, uy - s), (ux + s, uy + s), (245, 245, 255), 1)
        if hp_pct < 65.0:
            _draw_hp_bar(canvas, ux, uy - 9, 10, hp_pct)

    # 9. Check kill bursts
    for kf, kx, ky, tier in data["killPulses"]:
        age = cur_frame - kf
        if 0.0 <= age <= 120.0:
            prog = age / 120.0
            px, py = vp.to_px(kx, ky)
            rad = int(8 + prog * 34)
            cv2.circle(canvas, (px, py), rad, C_LAVENDER, 2, cv2.LINE_AA)
            cv2.putText(canvas, f"AP+{tier[:1].upper()}", (px + 10, py - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.36, C_LAVENDER, 1, cv2.LINE_AA)

    # 10. Decaying order arrows & superweapon strike rings
    for act in data["actions"]:
        af = int(act.get("frame", 0))
        if af > t_frame:
            break
        if act.get("ok") is False or "targetX" not in act or "targetY" not in act:
            continue
        verb = str(act.get("verb") or act.get("actionType") or "")
        style = ORDER_STYLES.get(verb)
        if style is None or verb == "build_unit":
            continue
        col, ttl, tag = style
        age = cur_frame - af
        if age < 0.0 or age > ttl:
            continue
        tx, ty = vp.to_px(float(act["targetX"]), float(act["targetY"]))
        prog = age / ttl
        fade = 1.0 - prog

        if verb == "special_power":
            r1 = int(12 + prog * 54)
            r2 = max(4, int(r1 * 0.58))
            ov = canvas.copy()
            cv2.circle(ov, (tx, ty), r1, col, 3, cv2.LINE_AA)
            cv2.circle(ov, (tx, ty), r2, C_GOLD, 2, cv2.LINE_AA)
            subj = clean_template_name(str(act.get("subject", "POWER")))
            _put_text_halo(ov, shorten_text(subj, 20), (tx + 12, ty - 14), 0.46, col, 1)
            cv2.addWeighted(ov, 0.88 * fade, canvas, 1.0 - 0.88 * fade, 0.0, canvas)
            continue

        ov = canvas.copy()
        if "originX" in act and "originY" in act and verb != "build_structure":
            ox, oy = vp.to_px(float(act["originX"]), float(act["originY"]))
            if math.hypot(tx - ox, ty - oy) > 12.0:
                if verb in ("move", "capture", "garrison", "enter"):
                    _draw_dashed_line(ov, (ox, oy), (tx, ty), col, 2, dash_px=10)
                    cv2.circle(ov, (tx, ty), 7, col, 2, cv2.LINE_AA)
                else:
                    cv2.arrowedLine(ov, (ox, oy), (tx, ty), col, 2, cv2.LINE_AA, tipLength=0.06)
        if verb == "build_structure":
            cv2.rectangle(ov, (tx - 11, ty - 11), (tx + 11, ty + 11), col, 2)
        elif verb == "repair":
            cv2.line(ov, (tx - 8, ty), (tx + 8, ty), col, 2)
            cv2.line(ov, (tx, ty - 8), (tx, ty + 8), col, 2)
        else:
            cv2.circle(ov, (tx, ty), 6, col, 1, cv2.LINE_AA)
        _put_text_halo(ov, tag, (tx + 9, ty + 4), 0.34, col, 1)
        cv2.addWeighted(ov, 0.78 * fade, canvas, 1.0 - 0.78 * fade, 0.0, canvas)

    # Outcome overlay banner during final hold
    if outcome_banner is not None:
        text, col = outcome_banner
        bw, bh = 460, 62
        x0 = (MAP_W - bw) // 2
        y0 = vp.top + (vp.height - bh) // 2
        ov = canvas.copy()
        cv2.rectangle(ov, (x0, y0), (x0 + bw, y0 + bh), (16, 18, 24), -1)
        cv2.addWeighted(ov, 0.86, canvas, 0.14, 0.0, canvas)
        cv2.rectangle(canvas, (x0, y0), (x0 + bw, y0 + bh), col, 2)
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.92, 2)
        cv2.putText(canvas, text, ((MAP_W - tw) // 2, y0 + (bh + th) // 2 - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.92, col, 2, cv2.LINE_AA)

    return canvas


# ---------------------------------------------------------------------------
# Per-frame decisions & macro HUD renderer
# ---------------------------------------------------------------------------

def _draw_curve_chart(
    canvas: np.ndarray,
    rect: tuple[int, int, int, int],
    title: str,
    series: list[tuple[str, list[float], tuple[int, int, int]]],
    frames: list[int],
    cur_frame: float,
    max_frame: int,
    max_y: float,
    fonts: dict[str, Any],
) -> None:
    x0, y0, w, h = rect
    cv2.rectangle(canvas, (x0, y0), (x0 + w, y0 + h), C_PANEL, -1)
    cv2.rectangle(canvas, (x0, y0), (x0 + w, y0 + h), C_BORDER, 1)

    px0, py0 = x0 + 48, y0 + 34
    pw, ph = w - 60, h - 54
    cv2.rectangle(canvas, (px0, py0), (px0 + pw, py0 + ph), (20, 22, 28), -1)
    for frac in (0.25, 0.5, 0.75):
        gy = int(round(py0 + ph * (1.0 - frac)))
        cv2.line(canvas, (px0, gy), (px0 + pw, gy), (44, 48, 58), 1)
    max_f = max(1, max_frame)
    max_val = max(1000.0, max_y)

    # Current-time guide line
    cx = px0 + int(round(min(1.0, max(0.0, cur_frame / max_f)) * pw))
    cv2.line(canvas, (cx, py0), (cx, py0 + ph), (70, 78, 92), 1)

    end_idx = bisect_right(frames, int(round(cur_frame)))
    if end_idx >= 1:
        for _label, vals, col in series:
            pts = []
            # Subsample smoothly if huge
            stride = max(1, end_idx // 180)
            for i in range(0, end_idx, stride):
                vx = px0 + int(round((frames[i] / max_f) * pw))
                vy = py0 + ph - int(round(min(1.0, max(0.0, vals[i] / max_val)) * ph))
                pts.append([vx, vy])
            last_i = end_idx - 1
            vx = px0 + int(round((frames[last_i] / max_f) * pw))
            vy = py0 + ph - int(round(min(1.0, max(0.0, vals[last_i] / max_val)) * ph))
            pts.append([vx, vy])
            if len(pts) >= 2:
                cv2.polylines(canvas, [np.array(pts, dtype=np.int32)], False, col, 2, cv2.LINE_AA)
            cv2.circle(canvas, (vx, vy), 3, col, -1, cv2.LINE_AA)

    # Overlay crisp labels
    cv2.putText(canvas, title, (x0 + 12, y0 + 21), cv2.FONT_HERSHEY_SIMPLEX, 0.46, C_TEXT, 1, cv2.LINE_AA)
    cv2.putText(canvas, f"${max_val / 1000.0:.0f}k", (x0 + 6, py0 + 10), cv2.FONT_HERSHEY_SIMPLEX, 0.36, C_MUTED, 1, cv2.LINE_AA)
    cv2.putText(canvas, f"${max_val / 2000.0:.0f}k", (x0 + 6, py0 + ph // 2 + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.36, C_MUTED, 1, cv2.LINE_AA)
    cv2.putText(canvas, "$0", (x0 + 22, py0 + ph), cv2.FONT_HERSHEY_SIMPLEX, 0.36, C_MUTED, 1, cv2.LINE_AA)
    lx = px0
    for label, _vals, col in series:
        cv2.line(canvas, (lx, y0 + h - 10), (lx + 14, y0 + h - 10), col, 2)
        cv2.putText(canvas, label, (lx + 18, y0 + h - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.36, C_MUTED, 1, cv2.LINE_AA)
        lx += 28 + int(len(label) * 7.2)


def render_hud_frame(
    data: dict[str, Any],
    cur_frame: float,
    tel: dict[str, Any],
    tel_idx: int,
    max_frame: int,
    charts: dict[str, Any],
    fonts: dict[str, Any],
    title: str,
    subtitle: str,
    phase_label: str,
) -> np.ndarray:
    canvas = np.full((HUD_H, HUD_W, 3), C_BG_DARK, dtype=np.uint8)

    # Charts drawn directly via cv2 for speed & sharpness
    _draw_curve_chart(
        canvas,
        (16, 200, 396, 232),
        "ECONOMY ($)",
        [("Cash", charts["cash"], C_GOLD), ("Income", charts["income"], C_GREEN), ("Spent", charts["spent"], C_BLUE)],
        charts["frames"],
        cur_frame,
        max_frame,
        charts["maxEcon"],
        fonts,
    )
    _draw_curve_chart(
        canvas,
        (428, 200, 396, 232),
        "ARMY VALUE VS WAVE ($)",
        [("Army", charts["armyCost"], C_CYAN), ("Mobile", charts["mobileCost"], C_BLUE), ("Wave", charts["waveCost"], C_RED)],
        charts["frames"],
        cur_frame,
        max_frame,
        charts["maxCombat"],
        fonts,
    )

    # Convert to PIL for crisp typography on header, KPIs, composition cards, and decision feed.
    pil_img = Image.fromarray(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(pil_img)

    # 1. Header bar
    draw.rectangle([0, 0, HUD_W, 64], fill=(20, 23, 30))
    draw.line([0, 64, HUD_W, 64], fill=bgr_to_rgb(C_BORDER), width=1)
    draw.text((18, 10), shorten_text(title, 44), font=fonts["h1"], fill=(242, 245, 250))
    draw.text((18, 38), shorten_text(subtitle, 82), font=fonts["sm"], fill=bgr_to_rgb(C_MUTED))

    # APM & phase on right
    dec_idx = bisect_right(data["decisionFrames"], int(round(cur_frame)))
    orders_so_far = sum(1 for d in data["decisions"][:dec_idx] if d.get("actionType") not in (None, "quit"))
    minutes = max(cur_frame / 1800.0, 1.0 / 60.0)
    apm_now = orders_so_far / minutes
    p_rgb = PHASE_COLORS_RGB.get(phase_label, (190, 200, 215))
    draw.rounded_rectangle([HUD_W - 220, 12, HUD_W - 126, 38], radius=4, fill=(36, 42, 54), outline=p_rgb, width=1)
    draw.text((HUD_W - 208, 16), phase_label, font=fonts["sm_b"], fill=p_rgb)
    draw.text((HUD_W - 110, 12), format_clock(cur_frame), font=fonts["clock"], fill=(255, 255, 255))
    draw.text((HUD_W - 220, 42), f"{apm_now:4.1f} APM  |  {orders_so_far} orders", font=fonts["xs_mono"], fill=bgr_to_rgb(C_MUTED))

    # 2. KPI strip + Power bar
    cash = int(tel.get("cash", 0))
    income = int(tel.get("supplyIncomeTotal", 0))
    spent = int(tel.get("moneySpentTotal", 0))
    army_cnt = int(tel.get("armyCount", 0))
    army_cost = int(tel.get("armyTotalCost", 0))
    wave = tel.get("enemyWavePressureNearBase") or {}
    wave_u = int(wave.get("unitCount", 0))
    wave_cost = int(wave.get("totalCost", 0))

    kpis = [
        ("CASH", f"${cash:,}", bgr_to_rgb(C_GOLD)),
        ("INCOME", f"${income:,}", bgr_to_rgb(C_GREEN)),
        ("SPENT", f"${spent:,}", bgr_to_rgb(C_BLUE)),
        ("ARMY", f"{army_cnt}u  ${army_cost / 1000:.1f}k", bgr_to_rgb(C_CYAN)),
        ("WAVE", f"{wave_u}u  ${wave_cost / 1000:.1f}k", bgr_to_rgb(C_RED if wave_u > 0 else C_MUTED)),
    ]
    kw = (HUD_W - 32 - 32) // 5
    for i, (lbl, val, col) in enumerate(kpis):
        kx = 16 + i * (kw + 8)
        draw.rectangle([kx, 76, kx + kw, 138], fill=bgr_to_rgb(C_PANEL), outline=bgr_to_rgb(C_BORDER))
        draw.text((kx + 10, 84), lbl, font=fonts["xs"], fill=bgr_to_rgb(C_MUTED))
        draw.text((kx + 10, 104), val, font=fonts["kpi"], fill=col)

    # Power bar
    draw.rectangle([16, 148, HUD_W - 16, 188], fill=bgr_to_rgb(C_PANEL), outline=bgr_to_rgb(C_BORDER))
    faction = str(data["meta"].get("faction", "")).lower()
    if faction == "gla":
        draw.text((28, 159), "POWER", font=fonts["xs_b"], fill=bgr_to_rgb(C_MUTED))
        draw.rectangle([94, 158, HUD_W - 190, 178], fill=(38, 44, 52), outline=(72, 82, 92))
        draw.text((HUD_W - 176, 159), "GLA  (No Power Req)", font=fonts["xs_mono"], fill=(165, 225, 165))
    else:
        pp = int(tel.get("powerProduction", 0))
        pc = int(tel.get("powerConsumption", 0))
        p_ok = bool(tel.get("hasSufficientPower", True))
        draw.text((28, 159), "POWER", font=fonts["xs_b"], fill=bgr_to_rgb(C_MUTED))
        bx0, bx1 = 94, HUD_W - 190
        draw.rectangle([bx0, 158, bx1, 178], fill=(22, 25, 32), outline=(66, 74, 88))
        denom = max(1, pp, pc)
        prod_w = int((bx1 - bx0) * min(1.0, pp / denom))
        cons_x = bx0 + int((bx1 - bx0) * min(1.0, pc / denom))
        fill_col = (72, 200, 102) if p_ok else (238, 72, 72)
        if prod_w > 0:
            draw.rectangle([bx0 + 1, 159, bx0 + prod_w, 177], fill=fill_col)
        draw.line([cons_x, 155, cons_x, 181], fill=(255, 235, 130), width=2)
        status_txt = f"{pp}/{pc}  OK" if p_ok else f"{pp}/{pc}  LOW!"
        draw.text((HUD_W - 176, 159), status_txt, font=fonts["xs_mono"], fill=fill_col)

    # 3. Standing Army & Structure Composition cards
    draw.rectangle([16, 444, 412, 652], fill=bgr_to_rgb(C_PANEL), outline=bgr_to_rgb(C_BORDER))
    draw.text((28, 452), "STANDING ARMY COMPOSITION", font=fonts["xs_b"], fill=bgr_to_rgb(C_TEXT))
    army_tmpls = tel.get("localArmyTemplates") or {}
    sorted_army = sorted(army_tmpls.items(), key=lambda kv: (-int(kv[1]), kv[0]))[:8]
    yy = 474
    if not sorted_army:
        draw.text((28, yy), "(no combat units yet)", font=fonts["xs_mono"], fill=bgr_to_rgb(C_MUTED))
    else:
        for tname, cnt in sorted_army:
            short = shorten_text(clean_template_name(tname), 22)
            draw.text((28, yy), f"{short:<22s} {int(cnt):>3d}", font=fonts["xs_mono"], fill=(212, 224, 240))
            bar_w = min(132, int(cnt) * 9)
            draw.rectangle([258, yy + 3, 258 + bar_w, yy + 13], fill=bgr_to_rgb(C_BLUE))
            yy += 18
    builders = int(tel.get("builderCount", 0))
    idle_b = int(tel.get("idleBuilderCount", 0))
    harv = int(tel.get("harvesterCount", 0))
    garr_inf = sum(int(b.get("count", 0)) for b in (tel.get("garrisonableBuildings") or []) if b.get("owner") == "local" and "InternetCenter" not in str(b.get("template", "")))
    draw.text((28, 626), f"Builders:{builders} (idle {idle_b})  Harv:{harv}  Garr:{garr_inf}", font=fonts["xs_mono"], fill=bgr_to_rgb(C_GOLD))

    draw.rectangle([428, 444, 824, 652], fill=bgr_to_rgb(C_PANEL), outline=bgr_to_rgb(C_BORDER))
    draw.text((440, 452), "BASE STRUCTURES & STATUS", font=fonts["xs_b"], fill=bgr_to_rgb(C_TEXT))
    all_s = tel.get("localStructures") or {}
    done_s = tel.get("localCompletedStructures") or {}
    sorted_s = sorted(all_s.items(), key=lambda kv: (-int(kv[1]), kv[0]))[:7]
    yy = 474
    if not sorted_s:
        draw.text((440, yy), "(no structures)", font=fonts["xs_mono"], fill=bgr_to_rgb(C_MUTED))
    else:
        for tname, total_cnt in sorted_s:
            dc = int(done_s.get(tname, 0))
            uc = max(0, int(total_cnt) - dc)
            short = shorten_text(clean_template_name(tname), 21)
            uc_tag = f" (+{uc})" if uc > 0 else ""
            draw.text((440, yy), f"{short:<21s} {dc:>2d}{uc_tag}", font=fonts["xs_mono"], fill=(212, 224, 240))
            yy += 18
    oils_owned = sum(1 for tb in (tel.get("neutralTechBuildings") or []) if tb.get("owner") == "local")
    oils_total = len(tel.get("neutralTechBuildings") or [])
    sc = tel.get("spawnedChecks") or {}
    ck_kills = int((tel.get("counters") or {}).get("checkKills", 0))
    ck_tot = int(sc.get("total", 0))
    ready_sp = [clean_template_name(s) for s in (tel.get("readySpecialPowers") or [])]
    draw.text((440, 608), f"Oil:{oils_owned}/{oils_total}  AP Kills:{ck_kills}/{ck_tot}  VisEnemy:{len(tel.get('visibleEnemyStructures') or [])}", font=fonts["xs_mono"], fill=bgr_to_rgb(C_LIME))
    draw.text((440, 626), shorten_text("Ready: " + (", ".join(ready_sp) if ready_sp else "none"), 48), font=fonts["xs_mono"], fill=bgr_to_rgb(C_MAGENTA))

    # 4. Live scrolling bot decisions feed
    draw.rectangle([16, 664, HUD_W - 16, HUD_H - 16], fill=bgr_to_rgb(C_PANEL), outline=bgr_to_rgb(C_BORDER))
    draw.text((28, 672), "LIVE BOT DECISIONS FEED", font=fonts["xs_b"], fill=bgr_to_rgb(C_TEXT))
    draw.line([16, 694, HUD_W - 16, 694], fill=bgr_to_rgb(C_BORDER), width=1)

    recent = data["decisions"][max(0, dec_idx - 14) : dec_idx]
    fy = 702
    if not recent:
        draw.text((28, fy + 8), "(waiting for first bot decision...)", font=fonts["xs_mono"], fill=bgr_to_rgb(C_MUTED))
    else:
        for i, d in enumerate(recent):
            is_newest = (i == len(recent) - 1)
            df = int(d.get("frame", 0))
            ph = str(d.get("phase", "MACRO"))
            note = str(d.get("note", ""))
            why = str(d.get("why", ""))
            col_ph = PHASE_COLORS_RGB.get(ph, (190, 200, 215))
            if is_newest:
                draw.rectangle([22, fy - 2, HUD_W - 22, fy + 22], fill=(42, 48, 62))
            draw.text((28, fy + 3), f"[{format_clock(df)}]", font=fonts["feed_mono"], fill=bgr_to_rgb(C_MUTED))
            draw.text((82, fy + 3), f"[{ph:<7s}]", font=fonts["feed_mono"], fill=col_ph)
            body = f"{note} — {why}" if why else note
            draw.text((160, fy + 3), shorten_text(body, 94), font=fonts["feed_mono"], fill=(248, 250, 255) if is_newest else (202, 212, 226))
            fy += 26

    return cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)


def verify_mp4(path: Path, exp_w: int, exp_h: int) -> dict[str, Any]:
    if not path.is_file() or path.stat().st_size == 0:
        raise RuntimeError(f"Output MP4 missing or empty: {path}")
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise RuntimeError(f"cv2.VideoCapture failed to open {path}")
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        reported_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        ok0, _ = cap.read()
        if not ok0:
            raise RuntimeError(f"Failed to decode first frame of {path}")
        if reported_frames > 2:
            cap.set(cv2.CAP_PROP_POS_FRAMES, reported_frames // 2)
            okm, _ = cap.read()
            if not okm:
                raise RuntimeError(f"Failed to decode middle frame of {path}")
            cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, reported_frames - 1))
            okl, _ = cap.read()
            if not okl:
                raise RuntimeError(f"Failed to decode final frame of {path}")
    finally:
        cap.release()
    if w != exp_w or h != exp_h:
        raise RuntimeError(f"Unexpected dimensions for {path}: got {w}x{h}, expected {exp_w}x{exp_h}")
    duration = round(reported_frames / fps, 2) if fps > 0 else 0.0
    return {
        "path": str(path),
        "fileBytes": path.stat().st_size,
        "width": w,
        "height": h,
        "fps": round(fps, 2),
        "frameCount": reported_frames,
        "durationSec": duration,
        "decodable": True,
    }


def render_match(
    run_dir: Path,
    out_dir: Path,
    *,
    speed: str = "auto",
    fps: int = 20,
    map_file: Path | None = None,
    hold_end_sec: float = 2.0,
    h264: bool = True,
) -> dict[str, Any]:
    run_dir = run_dir.resolve()
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    data = load_match_data(run_dir)
    if not data["telemetry"]:
        raise RuntimeError(f"No telemetry events found in {run_dir / 'events.jsonl'}")

    meta = data["meta"]
    sc_start = data["scenarioStart"]
    tel_list = data["telemetry"]
    tel_frames = data["telemetryFrames"]
    sp_list = data["spatial"]
    sp_frames = data["spatialFrames"]
    final_frame = max(tel_frames[-1], sp_frames[-1] if sp_frames else 0)
    game_sec = final_frame / LOGIC_FPS

    if speed == "auto":
        eff_speed = 20.0 if game_sec >= 840.0 else 15.0
    else:
        eff_speed = max(1.0, float(speed))

    # Locate .map file
    map_name = str(meta.get("mapName") or Path(str(sc_start.get("resolvedMap", ""))).stem or sc_start.get("mapSpec", ""))
    terrain: ParsedMapTerrain | None = None
    chosen_map = map_file
    if chosen_map is None and map_name:
        cand = DEFAULT_MAPS_DIR / f"{map_name}.map"
        if cand.is_file():
            chosen_map = cand
    if chosen_map is not None and chosen_map.is_file():
        terrain = parse_map_terrain(chosen_map)

    map_w = float(terrain.map_width if terrain else (sc_start.get("mapWidth") or (sp_list[0].get("mapWidth") if sp_list else 3000.0)))
    map_h = float(terrain.map_height if terrain else (sc_start.get("mapHeight") or (sp_list[0].get("mapHeight") if sp_list else 3000.0)))
    if map_w <= 0.0:
        map_w = 3000.0
    if map_h <= 0.0:
        map_h = 3000.0

    # Derive static anchors from telemetry/meta
    p_start = None
    first_anchor = next((t.get("baseAnchor") for t in tel_list if isinstance(t.get("baseAnchor"), dict)), None)
    if first_anchor:
        p_start = (float(first_anchor["x"]), float(first_anchor["y"]))
    enemy_center = None
    # Rough enemy anchor from early shrouded enemy structures (visual guide only)
    if sp_list:
        es = [e for e in (sp_list[0].get("enemies") or []) if e.get("isStructure") and not e.get("isApCheck")]
        if es:
            enemy_center = (
                sum(float(e["x"]) for e in es) / len(es),
                sum(float(e["y"]) for e in es) / len(es),
            )
    water_barrier = (map_name.lower() == "gc_superweaponsgeneral")

    vp = make_map_viewport(map_w, map_h)
    bg = build_terrain_background(vp, terrain, p_start, enemy_center, water_barrier)

    # Precompute chart arrays
    c_cash = [float(t.get("cash", 0)) for t in tel_list]
    c_inc = [float(t.get("supplyIncomeTotal", 0)) for t in tel_list]
    c_spent = [float(t.get("moneySpentTotal", 0)) for t in tel_list]
    c_army = [float(t.get("armyTotalCost", 0)) for t in tel_list]
    c_mob = [float(t.get("mobileCombatCost", t.get("armyTotalCost", 0))) for t in tel_list]
    c_wave = [float((t.get("enemyWavePressureNearBase") or {}).get("totalCost", 0)) for t in tel_list]
    charts = {
        "frames": tel_frames,
        "cash": c_cash,
        "income": c_inc,
        "spent": c_spent,
        "armyCost": c_army,
        "mobileCost": c_mob,
        "waveCost": c_wave,
        "maxEcon": max(5000.0, max(c_cash, default=0.0), max(c_inc, default=0.0), max(c_spent, default=0.0)) * 1.12,
        "maxCombat": max(4000.0, max(c_army, default=0.0), max(c_mob, default=0.0), max(c_wave, default=0.0)) * 1.18,
    }

    gen_label = str(meta.get("generalLabel") or f"General {sc_start.get('playerGeneral', '?')}")
    kit_id = str(meta.get("kitId") or sc_start.get("scenarioId", "match"))
    cash_mode = str(meta.get("cashMode") or "retail")
    init_cash = int(meta.get("configuredInitialCash") or (tel_list[0].get("cash", 13000) if tel_list else 13000))
    cash_badge = f"AP ${init_cash:,}" if cash_mode == "ap-floor" else f"RETAIL ${init_cash:,}"
    title = f"{gen_label} vs {map_name}"
    subtitle = f"Kit: {kit_id}  |  {cash_mode.upper()} (${init_cash:,})  |  bot={meta.get('botVersion', 'v2')}  |  {eff_speed:.0f}x speed"
    outcome = _compute_outcome_label(data, final_frame)

    fonts = {
        "h1": _load_font(20, bold=True),
        "sm": _load_font(13, bold=False),
        "sm_b": _load_font(13, bold=True),
        "xs": _load_font(11, bold=False),
        "xs_b": _load_font(12, bold=True),
        "xs_mono": _load_font(12, mono=True),
        "feed_mono": _load_font(11, mono=True),
        "kpi": _load_font(17, bold=True),
        "clock": _load_font(22, bold=True, mono=True),
    }

    # Build frame schedule
    play_frames = max(1, int(round((game_sec / eff_speed) * fps)))
    hold_frames = max(0, int(round(hold_end_sec * fps)))
    total_frames = play_frames + hold_frames
    key_indices = {
        "keyframe_early.png": max(0, int(round(play_frames * 0.15))),
        "keyframe_mid.png": max(0, int(round(play_frames * 0.50))),
        "keyframe_late.png": max(0, int(round(play_frames * 0.90))),
    }

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    map_mp4 = out_dir / "map_timelapse.mp4"
    hud_mp4 = out_dir / "decisions_hud.mp4"
    comb_mp4 = out_dir / "combined.mp4"

    ffmpeg_path = find_ffmpeg() if h264 else None
    use_tmp = ffmpeg_path is not None
    raw_map_mp4 = (out_dir / "._raw_map_timelapse.mp4") if use_tmp else map_mp4
    raw_hud_mp4 = (out_dir / "._raw_decisions_hud.mp4") if use_tmp else hud_mp4
    raw_comb_mp4 = (out_dir / "._raw_combined.mp4") if use_tmp else comb_mp4

    w_map = cv2.VideoWriter(str(raw_map_mp4), fourcc, float(fps), (MAP_W, MAP_H))
    w_hud = cv2.VideoWriter(str(raw_hud_mp4), fourcc, float(fps), (HUD_W, HUD_H))
    w_comb = cv2.VideoWriter(str(raw_comb_mp4), fourcc, float(fps), (COMB_W, COMB_H))
    if not (w_map.isOpened() and w_hud.isOpened() and w_comb.isOpened()):
        w_map.release()
        w_hud.release()
        w_comb.release()
        raise RuntimeError("Failed to open one or more cv2.VideoWriter streams with mp4v codec")

    saved_keyframes: dict[str, str] = {}
    try:
        for fi in range(total_frames):
            is_hold = fi >= play_frames
            if is_hold:
                cur_frame = float(final_frame)
            else:
                cur_frame = (fi / max(1, play_frames - 1)) * float(final_frame)

            t_idx = max(0, min(len(tel_list) - 1, bisect_right(tel_frames, int(round(cur_frame))) - 1))
            tel = tel_list[t_idx]

            sp_prev: dict[str, Any] | None = None
            sp_next: dict[str, Any] | None = None
            alpha = 0.0
            if sp_list:
                si = max(0, min(len(sp_list) - 1, bisect_right(sp_frames, int(round(cur_frame))) - 1))
                sp_prev = sp_list[si]
                if si + 1 < len(sp_list):
                    sp_next = sp_list[si + 1]
                    span = max(1, sp_frames[si + 1] - sp_frames[si])
                    alpha = max(0.0, min(1.0, (cur_frame - sp_frames[si]) / span))

            dec_idx = bisect_right(data["decisionFrames"], int(round(cur_frame)))
            phase_label = str(data["decisions"][dec_idx - 1].get("phase", "MACRO")) if dec_idx > 0 else "OPENING"

            map_bgr = render_map_frame(
                bg,
                vp,
                data,
                cur_frame,
                tel,
                sp_prev,
                sp_next,
                alpha,
                eff_speed,
                phase_label,
                outcome if is_hold else None,
                title,
                cash_badge,
            )
            hud_bgr = render_hud_frame(
                data,
                cur_frame,
                tel,
                t_idx,
                final_frame,
                charts,
                fonts,
                title,
                subtitle,
                phase_label,
            )
            comb_bgr = np.hstack([map_bgr, hud_bgr])

            w_map.write(map_bgr)
            w_hud.write(hud_bgr)
            w_comb.write(comb_bgr)

            for kf_name, kf_i in key_indices.items():
                if fi == kf_i:
                    kf_path = out_dir / kf_name
                    cv2.imwrite(str(kf_path), comb_bgr)
                    saved_keyframes[kf_name] = str(kf_path)
    finally:
        w_map.release()
        w_hud.release()
        w_comb.release()

    codecs: dict[str, str] = {}
    for key, raw_p, dst_p in (
        ("map_timelapse", raw_map_mp4, map_mp4),
        ("decisions_hud", raw_hud_mp4, hud_mp4),
        ("combined", raw_comb_mp4, comb_mp4),
    ):
        if use_tmp:
            ok_h264, codec = transcode_to_h264(raw_p, dst_p, ffmpeg_path=ffmpeg_path)
            if ok_h264:
                try:
                    raw_p.unlink()
                except OSError:
                    pass
            else:
                if dst_p.exists():
                    dst_p.unlink()
                raw_p.replace(dst_p)
            codecs[key] = codec
        else:
            codecs[key] = "mp4v"

    map_info = verify_mp4(map_mp4, MAP_W, MAP_H)
    hud_info = verify_mp4(hud_mp4, HUD_W, HUD_H)
    comb_info = verify_mp4(comb_mp4, COMB_W, COMB_H)
    map_info["codec"] = codecs["map_timelapse"]
    hud_info["codec"] = codecs["decisions_hud"]
    comb_info["codec"] = codecs["combined"]

    manifest = {
        "runDir": str(run_dir),
        "outDir": str(out_dir),
        "mapFile": str(chosen_map) if chosen_map else None,
        "mapName": map_name,
        "mapSizeWorld": [round(map_w, 1), round(map_h, 1)],
        "finalFrame": final_frame,
        "gameDurationSec": round(game_sec, 2),
        "speedMultiplier": eff_speed,
        "outcome": outcome[0],
        "spatialSnapshots": len(sp_list),
        "telemetrySnapshots": len(tel_list),
        "decisionRows": len(data["decisions"]),
        "h264Requested": bool(h264),
        "ffmpegPath": str(ffmpeg_path) if ffmpeg_path is not None else None,
        "videos": {
            "map_timelapse": map_info,
            "decisions_hud": hud_info,
            "combined": comb_info,
        },
        "keyframes": saved_keyframes,
    }
    (out_dir / "render_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render headless MP4 match timelapses & bot decision HUDs")
    parser.add_argument("--run-dir", required=True, type=Path, help="Match run directory containing events.jsonl")
    parser.add_argument("--out-dir", type=Path, default=None, help="Output directory for MP4s & keyframes (default: --run-dir)")
    parser.add_argument("--speed", default="auto", help="Playback speed multiplier ('auto', '15', '20', etc.)")
    parser.add_argument("--fps", type=int, default=20, help="Output video framerate (default: 20)")
    parser.add_argument("--map-file", type=Path, default=None, help="Explicit path to Zero Hour .map file")
    parser.add_argument("--hold-end-sec", type=float, default=2.0, help="Seconds to hold final outcome frame")
    parser.add_argument("--no-h264", dest="h264", action="store_false", default=True, help="Skip automatic ffmpeg H.264 transcoding")
    args = parser.parse_args(argv)

    out_dir = args.out_dir if args.out_dir is not None else args.run_dir
    manifest = render_match(
        args.run_dir,
        out_dir,
        speed=args.speed,
        fps=max(5, int(args.fps)),
        map_file=args.map_file,
        hold_end_sec=max(0.0, float(args.hold_end_sec)),
        h264=bool(args.h264),
    )
    print(json.dumps(
        {
            "outDir": manifest["outDir"],
            "outcome": manifest["outcome"],
            "speed": manifest["speedMultiplier"],
            "combined": manifest["videos"]["combined"],
            "map_timelapse": manifest["videos"]["map_timelapse"],
            "decisions_hud": manifest["videos"]["decisions_hud"],
        },
        indent=2,
    ))
    return 0


if __name__ == "__main__":
    sys.exit(main())

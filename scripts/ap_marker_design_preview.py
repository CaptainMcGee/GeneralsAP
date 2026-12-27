#!/usr/bin/env python3
"""AP Logic Map camp-marker design preview (offline mock of APLogicMapView.cpp drawToken geometry).

Renders candidate pip-replacement treatments without launching the game so the marker grammar can be
reviewed at 800x600 / 1280x720 / 1440p.  Geometry mirrors the engine: uiScale()/sc() scaling, tier
silhouettes (circle / diamond / hexagon / square-check), white enamel rim, halo and logic-state face.
No anti-aliasing is applied on purpose (the engine draws aliased scanlines).

Usage: python scripts/ap_marker_design_preview.py [--out DIR] [--candidates old,A,B,C]
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = REPO_ROOT / "build" / "visual-audit" / "design_preview"

RESOLUTIONS = {"800x600": (800, 600), "1280x720": (1280, 720), "1440p": (2560, 1440)}

C_GREEN_STRONG = (94, 238, 138)
C_YELLOW = (244, 200, 66)
C_RED = (238, 96, 92)
C_DONE_CONF = (138, 154, 170)
C_HALO = (4, 6, 10)
C_RIM = (232, 238, 246)
C_GLYPH = (8, 11, 16)
C_LOCKED_FACE = (28, 13, 15)
C_HINT = (180, 156, 236)
C_AMBER = (255, 214, 120)
C_WHITE_OK = (238, 246, 240)
BG = (52, 66, 44)

STATES = [
    ("In Logic", "green_strong"),
    ("Hard Logic", "yellow"),
    ("Locked", "red"),
    ("Cleared", "cleared_confirmed"),
    ("Hinted", "green_strong+hint"),
]
TIERS = ["easy", "medium", "hard"]


def ui_scale(w: int, h: int) -> float:
    h = max(h, 480)
    w = max(w, 640)
    sy = h / 1080.0
    sx = w / 1920.0
    s = min(sy, sx * 1.12) if sy < 1.0 else sy
    return max(0.48, s)


class Ctx:
    def __init__(self, res: str):
        self.res = res
        self.w, self.h = RESOLUTIONS[res]
        self.s = ui_scale(self.w, self.h)
        self.u = max(1, int(math.floor(self.s + 0.5)))

    def sc(self, v: float, mn: int = 1) -> int:
        return max(mn, int(math.floor(v * self.s + 0.5)))


def font(px: int, bold: bool = True):
    for name in ("arialbd.ttf" if bold else "arial.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, max(7, px))
        except OSError:
            continue
    return ImageFont.load_default()


def shape_pts(shape: str, cx: int, cy: int, r: int):
    if shape == "medium":
        return [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
    if shape == "hard":
        hh = r * 0.866
        return [(cx - r, cy), (cx - r / 2, cy - hh), (cx + r / 2, cy - hh), (cx + r, cy), (cx + r / 2, cy + hh), (cx - r / 2, cy + hh)]
    if shape == "square":
        return [(cx - r, cy - r), (cx + r, cy - r), (cx + r, cy + r), (cx - r, cy + r)]
    return None


def fill_shape(d, shape, cx, cy, r, col):
    p = shape_pts(shape, cx, cy, r)
    if p is None:
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col)
    else:
        d.polygon(p, fill=col)


def outline_shape(d, shape, cx, cy, r, w, col, dashed=False):
    p = shape_pts(shape, cx, cy, r)
    if p is None:
        if dashed:
            for i in range(0, 360, 30):
                d.arc((cx - r, cy - r, cx + r, cy + r), i, i + 15, fill=col, width=max(1, int(w)))
        else:
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=col, width=max(1, int(w)))
        return
    for i in range(len(p)):
        a, b = p[i], p[(i + 1) % len(p)]
        if dashed:
            n = 6
            for k in range(0, n, 2):
                x0 = a[0] + (b[0] - a[0]) * k / n
                y0 = a[1] + (b[1] - a[1]) * k / n
                x1 = a[0] + (b[0] - a[0]) * (k + 1) / n
                y1 = a[1] + (b[1] - a[1]) * (k + 1) / n
                d.line((x0, y0, x1, y1), fill=col, width=max(1, int(w)))
        else:
            d.line((a, b), fill=col, width=max(1, int(w)))


def is_cleared(st: str) -> bool:
    return st.startswith("cleared")


def state_color(st: str):
    base = st.split("+")[0]
    return {"green_strong": C_GREEN_STRONG, "yellow": C_YELLOW, "red": C_RED, "cleared_confirmed": C_DONE_CONF}.get(base, C_GREEN_STRONG)


def draw_token(d, ctx: Ctx, cx, cy, r, tier, st, hatch=False, glyph_text=None, glyph_font=None, hint=False):
    """Mirror of drawToken(); `hatch` = new colour-blind cue for Hard Logic (diagonal stripes)."""
    base = st.split("+")[0]
    cleared = is_cleared(base)
    locked = base == "red"
    shape = "square" if cleared else tier
    rr = max(3, (r * 72) // 100) if cleared else (r + 1 if tier == "medium" else r)
    edge = ctx.sc(4, 2)
    halo = ctx.sc(3, 2)
    col = state_color(base)
    rim_r = rr + edge
    if shape == "square":
        rim_r = rim_r  # engine: radius*1.414 rotated 45deg == axis aligned half-size rr+edge
    outline_shape(d, shape, cx, cy, rim_r, ctx.u, C_RIM, dashed=(base == "yellow"))
    fill_shape(d, shape, cx, cy, rr + halo, C_HALO)
    if locked:
        fill_shape(d, shape, cx, cy, rr, C_LOCKED_FACE)
        outline_shape(d, shape, cx, cy, rr - 1, max(2, int(2.5 * ctx.u)), col)
    else:
        fill_shape(d, shape, cx, cy, rr, col)
        if hatch and base == "yellow" and not cleared:
            # diagonal hatch clipped to the face: build on a mask
            m = Image.new("L", (rr * 2 + 3, rr * 2 + 3), 0)
            md = ImageDraw.Draw(m)
            fill_shape(md, shape, rr + 1, rr + 1, rr, 255)
            st_img = Image.new("L", m.size, 0)
            sd = ImageDraw.Draw(st_img)
            step = max(4, ctx.sc(6, 4))
            for k in range(-m.size[1], m.size[0], step):
                sd.line((k, m.size[1], k + m.size[1], 0), fill=255, width=max(1, ctx.u))
            from PIL import ImageChops
            mask = ImageChops.multiply(m, st_img)
            d._image.paste(Image.new("RGB", m.size, (92, 62, 8)), (cx - rr - 1, cy - rr - 1), mask)
        if base == "green_strong" and not cleared and rr >= 6:
            outline_shape(d, shape, cx, cy, rr - 3.5 * ctx.s, max(1, ctx.u), (8, 12, 18))
    if cleared:
        q = rr * 0.6
        ck = C_WHITE_OK
        w = max(2, 2 * ctx.u)
        d.line((cx - q, cy, cx - q * 0.25, cy + q * 0.7), fill=ck, width=w)
        d.line((cx - q * 0.25, cy + q * 0.7, cx + q, cy - q * 0.65), fill=ck, width=w)
    elif glyph_text is not None:
        gcol = col if locked else C_GLYPH
        d.text((cx, cy), glyph_text, font=glyph_font, fill=gcol, anchor="mm")
    if hint and not cleared:
        bx = cx + (rr * 78) // 100 + ctx.sc(3, 2)
        by = cy - (rr * 78) // 100 - ctx.sc(3, 2)
        br = ctx.sc(6, 4)
        fill_shape(d, "medium", bx, by, br + ctx.sc(2, 1), C_HALO)
        fill_shape(d, "medium", bx, by, br, C_HINT)
        d.text((bx, by), "!", font=font(ctx.sc(11, 7)), fill=C_GLYPH, anchor="mm")
    return rr


# ----------------------------------------------------------------------------------------------
# Progress treatments
# ----------------------------------------------------------------------------------------------
def arc_segments(d, cx, cy, R, thick, n, done, done_col, rem_col, track_col, gap_deg=None, solid=False):
    """Segmented radial ring: n segments clockwise from 12 o'clock; first `done` are filled."""
    if n <= 0:
        return
    # dark underlay for contrast against any map terrain
    d.ellipse((cx - R - thick / 2 - 1, cy - R - thick / 2 - 1, cx + R + thick / 2 + 1, cy + R + thick / 2 + 1), outline=C_HALO, width=int(thick + 2))
    if solid or n == 1:
        col = done_col if done >= n else rem_col
        d.ellipse((cx - R - thick / 2, cy - R - thick / 2, cx + R + thick / 2, cy + R + thick / 2), outline=col, width=int(thick))
        return
    if gap_deg is None:
        gap_deg = max(7.0, min(18.0, 360.0 / n * 0.22 if n > 6 else 360.0 / n * 0.12 + 5))
    span = 360.0 / n
    for i in range(n):
        a0 = -90 + i * span + gap_deg / 2
        a1 = -90 + (i + 1) * span - gap_deg / 2
        col = done_col if i < done else rem_col
        box = (cx - R - thick / 2, cy - R - thick / 2, cx + R + thick / 2, cy + R + thick / 2)
        d.arc(box, a0, a1, fill=col, width=int(thick))


def chip(d, ctx: Ctx, cx, top, text, frac, col_bar, col_done, per_camp=False, w=None):
    f = font(ctx.sc(15, 8))
    tw = d.textlength(text, font=f)
    cw = int(max(tw + ctx.sc(14, 8), ctx.sc(46, 26))) if w is None else w
    ch = ctx.sc(26, 13) if not per_camp else ctx.sc(26, 13)
    x0 = cx - cw // 2
    d.rectangle((x0, top, x0 + cw, top + ch), fill=(6, 8, 12), outline=(88, 100, 120), width=1)
    d.text((cx, top + ch * 0.40), text, font=f, fill=(236, 242, 250), anchor="mm")
    bh = max(2, ctx.sc(4, 2))
    by = top + ch - bh - 2
    bx0, bx1 = x0 + 3, x0 + cw - 3
    d.rectangle((bx0, by, bx1, by + bh - 1), fill=(34, 40, 52))
    if frac > 0:
        d.rectangle((bx0, by, bx0 + int((bx1 - bx0) * frac), by + bh - 1), fill=col_done)
    elif per_camp:
        pass
    return ch


def chip2(d, ctx: Ctx, cx, top, text, segs, done, col_rem, col_done, solid=False, cleared=False):
    """B2: count chip + segmented progress bar (<=12 segments, solid single block for per-camp)."""
    f = font(ctx.sc(15, 8))
    tw = d.textlength(text, font=f)
    cw = int(max(tw + ctx.sc(14, 8), ctx.sc(46, 28)))
    ch = ctx.sc(28, 15)
    x0 = cx - cw // 2
    d.rectangle((x0, top, x0 + cw, top + ch), fill=(6, 8, 12), outline=(110, 122, 142), width=1)
    d.text((cx, top + ch * 0.38), text, font=f, fill=(236, 242, 250), anchor="mm")
    bh = max(3, ctx.sc(5, 3))
    by = top + ch - bh - 2
    bx0, bx1 = x0 + 3, x0 + cw - 3
    d.rectangle((bx0, by, bx1, by + bh - 1), fill=(24, 28, 38))
    if solid:
        d.rectangle((bx0, by, bx1, by + bh - 1), fill=col_done if done else col_rem)
        d.line((bx0, by - 1, bx0, by + bh), fill=(236, 242, 250), width=1)
        d.line((bx1, by - 1, bx1, by + bh), fill=(236, 242, 250), width=1)
        return ch
    if segs <= 12:
        gap = 1 if bh <= 4 else 2
        w = (bx1 - bx0 + 1 - gap * (segs - 1)) / segs
        for i in range(segs):
            xa = bx0 + i * (w + gap)
            d.rectangle((xa, by, xa + w - 1, by + bh - 1), fill=col_done if i < done else col_rem)
    else:
        d.rectangle((bx0, by, bx1, by + bh - 1), fill=col_rem)
        d.rectangle((bx0, by, bx0 + int((bx1 - bx0) * done / segs), by + bh - 1), fill=col_done)
        for k in range(1, 4):
            xx = bx0 + (bx1 - bx0) * k // 4
            d.line((xx, by, xx, by + bh - 1), fill=(6, 8, 12), width=1)
    return ch


def treat(cand: str, d, ctx: Ctx, cx, cy, tier, st, defenders, checks, done, per_camp, hint):
    """Draw one camp marker with candidate treatment. Returns nothing."""
    base = st.split("+")[0]
    cleared = is_cleared(base)
    r = ctx.sc(21, 12)
    f_body = font(ctx.sc(21, 11))
    rem = max(0, checks - done)
    col = state_color(base)
    if cand == "old":
        rr = draw_token(d, ctx, cx, cy, r, tier, st, glyph_text=str(rem), glyph_font=f_body, hint=hint)
        if not cleared:
            # old pip box
            ps = max(ctx.sc(4), ctx.sc(7, 4))
            n = 1 if per_camp else min(checks, 8)
            fw, fh = ctx.sc(48, 32), ctx.sc(34, 22)
            top = cy + rr + ctx.sc(7)
            d.rectangle((cx - fw // 2, top, cx + fw // 2, top + fh), fill=(6, 8, 12), outline=(70, 80, 100))
            slots = {1: [(0, 0)], 2: [(-.56, 0), (.56, 0)], 3: [(0, -.58), (-.64, .46), (.64, .46)], 4: [(-.56, -.52), (.56, -.52), (-.56, .52), (.56, .52)]}
            pts = slots.get(n)
            if pts is None:
                pts = [(math.cos(2 * math.pi * i / n) * .8, math.sin(2 * math.pi * i / n) * .7) for i in range(n)]
            rx = (fw - ps - ctx.sc(6)) / 2
            ry = (fh - ps - ctx.sc(4)) / 2
            for i, (fx, fy) in enumerate(pts):
                px, py = cx + fx * rx - ps / 2, top + fh / 2 + fy * ry - ps / 2
                if not per_camp and i < done:
                    c2 = (70, 80, 94)
                elif base == "red":
                    d.rectangle((px, py, px + ps, py + ps), outline=col)
                    continue
                else:
                    c2 = col
                d.rectangle((px, py, px + ps, py + ps), fill=c2)
        return

    hatch = True
    glyph = str(rem) if not cleared else None
    if cand in ("A", "C") and per_camp and not cleared:
        glyph = f"x{defenders}" if defenders > 1 else "1"
    rr = draw_token(d, ctx, cx, cy, r, tier, st, hatch=hatch, glyph_text=glyph, glyph_font=f_body if len(glyph or "") < 3 else font(ctx.sc(16, 9)), hint=hint)
    edge = ctx.sc(4, 2)
    thick = max(3, ctx.sc(5, 3))
    ringR = rr + edge + ctx.sc(3, 2) + thick // 2 + 1
    done_col = C_AMBER if base == "cleared_saved" else C_WHITE_OK
    rem_col = tuple(int(v * 0.5 + 6) for v in col) if base != "red" else (120, 52, 50)
    if cleared:
        rem_col = done_col

    if cand == "A":
        n = checks if per_camp else max(defenders, 1)
        arc_segments(d, cx, cy, ringR, thick, min(n, 16) if n <= 16 else n, done if not cleared else n, done_col, rem_col, None, solid=per_camp and n == 1)
        if per_camp and not cleared:
            # defender count tag on lower-right: "N" shield pill
            tag = f"{defenders}"
            tf = font(ctx.sc(14, 8))
            tx, ty = cx + ringR, cy + ringR
            tw = int(d.textlength(tag, font=tf)) + ctx.sc(8, 5)
            th = ctx.sc(15, 9)
            d.rectangle((tx - tw // 2, ty - th // 2, tx + tw // 2, ty + th // 2), fill=(6, 8, 12), outline=(150, 160, 178))
            d.text((tx, ty), tag, font=tf, fill=(236, 242, 250), anchor="mm")
    elif cand == "B":
        top = cy + rr + edge + ctx.sc(6)
        if cleared:
            chip(d, ctx, cx, top, f"{defenders}/{defenders}" if not per_camp else f"x{defenders}", 1.0, done_col, done_col, per_camp)
        elif per_camp:
            chip(d, ctx, cx, top, f"x{defenders} / 1 CHK", 0.0, rem_col, done_col, True)
        else:
            chip(d, ctx, cx, top, f"{done}/{defenders}", (done / defenders) if defenders else 0, rem_col, done_col)
        d.text((cx, cy), "", font=f_body)
    elif cand == "B2":
        top = cy + rr + edge + ctx.sc(5)
        if not cleared:
            if per_camp:
                chip2(d, ctx, cx, top, f"x{defenders} = {checks} check" + ("s" if checks != 1 else ""), checks, done, rem_col2(col, base), done_col, solid=True)
            else:
                chip2(d, ctx, cx, top, f"{done}/{defenders}", defenders, done, rem_col2(col, base), done_col)
    elif cand == "C":
        # hybrid: ring up to 8 segments; >8 -> continuous proportional arc with quarter ticks + count chip
        n = checks if per_camp else defenders
        if per_camp:
            arc_segments(d, cx, cy, ringR, thick, max(1, checks), done if not cleared else checks, done_col, rem_col, None, solid=checks == 1)
        elif n <= 8 or cleared:
            arc_segments(d, cx, cy, ringR, thick, max(n, 1), done if not cleared else n, done_col, rem_col, None)
        else:
            # continuous ring with proportional fill
            d.ellipse((cx - ringR - thick / 2 - 1, cy - ringR - thick / 2 - 1, cx + ringR + thick / 2 + 1, cy + ringR + thick / 2 + 1), outline=C_HALO, width=thick + 2)
            box = (cx - ringR - thick / 2, cy - ringR - thick / 2, cx + ringR + thick / 2, cy + ringR + thick / 2)
            d.ellipse(box, outline=rem_col, width=thick)
            if done:
                d.arc(box, -90, -90 + 360.0 * done / n, fill=done_col, width=thick)
            for k in range(4):
                a = math.radians(-90 + 90 * k)
                d.line((cx + math.cos(a) * (ringR - thick), cy + math.sin(a) * (ringR - thick), cx + math.cos(a) * (ringR + thick), cy + math.sin(a) * (ringR + thick)), fill=C_HALO, width=max(1, ctx.u))
        if not cleared and (per_camp or defenders > 6):
            top = cy + ringR + thick // 2 + ctx.sc(4)
            if per_camp:
                chip(d, ctx, cx, top, f"x{defenders} / 1 CHK" if defenders > 1 else "1 CHK", 0.0, rem_col, done_col, True)
            else:
                chip(d, ctx, cx, top, f"{done}/{defenders}", done / defenders, rem_col, done_col)


def rem_col2(col, base):
    return (150, 64, 62) if base == "red" else tuple(int(v * 0.62) for v in col)


def render_sheet(cand: str, res: str, out: Path):
    ctx = Ctx(res)
    counts = [3, 6, 8, 9, 14]
    cell_w = ctx.sc(21, 12) * 2 + ctx.sc(70)
    cell_h = ctx.sc(21, 12) * 2 + ctx.sc(86)
    lab_w = int(ctx.sc(130, 76))
    head = ctx.sc(54, 28)
    cols_per_mode = len(counts)
    W = lab_w + 2 * cols_per_mode * cell_w + ctx.sc(30)
    H = head + len(STATES) * cell_h + ctx.sc(12)
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    hf = font(ctx.sc(24, 11))
    lf = font(ctx.sc(20, 9))
    # subtle terrain noise so rim/halo contrast is judged on a busy map
    import random
    rnd = random.Random(7)
    for _ in range(W * H // 70):
        x, y = rnd.randrange(W), rnd.randrange(H)
        v = rnd.randint(-14, 14)
        d.point((x, y), fill=(BG[0] + v, BG[1] + v, BG[2] + v))
    d.text((8, 4), f"candidate {cand}  @{res}  (uiScale {ctx.s:.2f})", font=hf, fill=(255, 255, 255))
    for mi, mode in enumerate(("per_unit", "per_camp")):
        x0 = lab_w + mi * cols_per_mode * cell_w
        d.text((x0 + 6, head - ctx.sc(24, 12)), f"mode: {mode}", font=lf, fill=(255, 220, 140))
        for ci, n in enumerate(counts):
            d.text((x0 + ci * cell_w + cell_w // 2, head - ctx.sc(8, 4)), f"{n} def", font=lf, fill=(220, 230, 240), anchor="mm")
    for ri, (lab, st) in enumerate(STATES):
        y = head + ri * cell_h + cell_h // 2 - ctx.sc(6)
        d.text((6, y), lab, font=lf, fill=(236, 240, 246), anchor="lm")
        for mi, mode in enumerate(("per_unit", "per_camp")):
            x0 = lab_w + mi * cols_per_mode * cell_w
            for ci, n in enumerate(counts):
                tier = TIERS[(ci + ri) % 3]
                per_camp = mode == "per_camp"
                checks = 1 if per_camp else n
                base = st.split("+")[0]
                done = 0
                if base.startswith("cleared"):
                    done = checks
                elif not per_camp and base != "red":
                    done = (n * (ci + 1)) // 6 if ri in (0, 1) else 0
                    done = min(done, n - 1)
                hint = "+hint" in st
                cx = x0 + ci * cell_w + cell_w // 2
                cy = head + ri * cell_h + ctx.sc(21, 12) + ctx.sc(24)
                treat(cand, d, ctx, cx, cy, tier, st, n, checks, done, per_camp, hint)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--candidates", default="old,A,B,C,B2")
    args = ap.parse_args()
    out = Path(args.out)
    for cand in args.candidates.split(","):
        for res in RESOLUTIONS:
            p = render_sheet(cand, res, out / f"cand_{cand}_{res}.png")
            print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

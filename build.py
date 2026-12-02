#!/usr/bin/env python3
"""
NeonNorrath — a modern neon UI skin for EverQuest (Legends client), in eight colour themes,
as the bag-views edition or the Classic edition (--classic: the game's own
inventory and bank windows).

How EQ skins work
-----------------
* Every skin is a folder in  <game>/uifiles/<SkinName>/ .
* Window layouts live in EQUI_*.xml. Every visual piece is a "Ui2DAnimation"
  (EQUI_Animations.xml) = a rectangle cut out of a texture atlas (TGA/DDS).
* Any file missing from a custom skin falls back to uifiles/default.
* Load in game with  /loadskin NeonNorrath 1   (or Options > General > Load UI Skin).

What this script does
---------------------
1. Copies the base skin (default_modern) into the new skin folder, so all
   modern layouts keep working.
2. Recolors the UI-chrome atlases (greys -> deep violet / neon gradient map,
   gold accents -> magenta-violet; functional reds/greens/blues are kept).
3. Repaints the core chrome procedurally at the exact atlas rectangles the
   game uses: window frame, title bar, buttons, scrollbars, gauges, inner
   frames, close/minimize glyphs and the window background tile.
4. Remaps gauge fill tints in the XML to a neon palette.

Usage (re-run any time, e.g. after a game patch updates default_modern):
    python3 build.py "/path/to/EverQuest"                    # NeonNorrath
    python3 build.py "/path/to/EverQuest" --theme cyan       # NeonNorrathCyan
    python3 build.py "/path/to/EverQuest" --theme cyan --classic   # NeonNorrathCyanClassic
    python3 build.py "/path/to/EverQuest" --out somewhere/   # build outside the game
"""
import argparse
import fnmatch
import os
import re
import shutil
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import theme

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))

SKIN_NAME = "NeonNorrath"

# ----------------------------------------------------------------- palette --
VOID3 = (36, 17, 62)
DEEP = (62, 28, 110)
NEON = (168, 85, 255)       # primary neon violet
NEON_LT = (206, 150, 255)   # light lavender neon
HOT = (255, 70, 214)        # hot magenta accent
HOT_LT = (255, 150, 236)
WHITE = (246, 236, 255)

# Neutral grey -> violet gradient map (luminance stops)
GMAP = [
    (0.00, (3, 1, 7)),
    (0.07, (10, 5, 19)),
    (0.16, (24, 11, 44)),
    (0.30, (52, 24, 98)),
    (0.48, (112, 56, 204)),
    (0.66, (170, 100, 255)),
    (0.84, (218, 176, 255)),
    (1.00, (250, 244, 255)),
]

# Atlases that are pure UI chrome (safe to recolor). Icons, portraits, spell
# art, logos and item art are left untouched.
RECOLOR = [
    "window_pieces*.tga", "window_pieces*.dds",
    "window_br_pieces*.tga", "window_fg_pieces*.tga",
    "wnd_bg_*.tga", "rounded_br_tooltip.tga", "border-rounded-tooltip.tga",
    "scrollbar_*.tga", "Achievement_Title*.tga", "Achievement_subcat_*.tga",
    "stoneui_*.tga", "TargetRole.dds", "grouprole.dds",
]
# Art that keeps its luminance but is hue-shifted into the violet range
# (text drawn on it stays readable).
HUESHIFT = ["default_spellbook*.tga"]

# Animation names whose pixels must keep their original colors.
PROTECT = re.compile(r"Coin|Crystal|Logo|Portrait|BookBtn|Krono|Station", re.I)

# Labels forced to a text color (+ stronger shadow) for readability.
LABEL_COLORS = {
    "PW_HPNumbers": (255, 255, 255),   # player HP / mana / endurance numbers:
    "PW_MPNumbers": (255, 255, 255),   # white when unbuffed (client still
    "PW_ENNumbers": (255, 255, 255),   # turns them green when buffed)
}

# Gauge types that should use the HP colour whatever their stock tint
# (pet HP: 16, party pets 17-21, group window pets 1301-1311).
HP_GAUGE_TYPES = {16, 17, 18, 19, 20, 21} | set(range(1301, 1312))
HP_RED = (200, 40, 40)          # the game's own HP red: matches the pet window, whose bar colour is fixed

# Gauge fill tints: original (R,G,B) -> neon (R,G,B)
TINT_MAP = {
    (150, 0, 0): HP_RED, (220, 0, 0): HP_RED,            # HP / target HP: one red everywhere
    (0, 100, 200): (28, 118, 236),                       # mana (deep electric blue)
    (100, 100, 0): (228, 138, 22),                       # endurance (deep amber)
    (220, 150, 0): (186, 96, 255), (230, 160, 0): (186, 96, 255),  # XP
    (51, 150, 51): (52, 232, 178),                       # AA xp / pet hp
    (130, 0, 130): (255, 76, 236), (170, 0, 170): (255, 76, 236),  # casting
    (200, 0, 200): (255, 96, 242),                       # memorize
    (0, 240, 240): (70, 240, 255),                       # breath
    (0, 100, 60): (44, 210, 150),
    (214, 85, 0): (255, 128, 48), (176, 64, 0): (255, 128, 48),
    (108, 40, 108): (204, 88, 255),
    (90, 0, 90): (176, 64, 228),
    (250, 0, 250): (255, 96, 250),
    (220, 220, 0): (255, 214, 64), (240, 240, 0): (255, 214, 64),
}


# ================================================================ helpers ===
def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def gradient_map(l):
    xs = np.array([s[0] for s in GMAP])
    cs = np.array([s[1] for s in GMAP], dtype=np.float32)
    out = np.empty(l.shape + (3,), np.float32)
    for c in range(3):
        out[..., c] = np.interp(l, xs, cs[:, c])
    return out


def rgb_to_hsv(rgb):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx = rgb.max(-1)
    mn = rgb.min(-1)
    d = mx - mn
    s = np.where(mx > 1e-6, d / np.maximum(mx, 1e-6), 0)
    h = np.zeros_like(mx)
    m = d > 1e-6
    rc = np.where(m, (mx - r) / np.maximum(d, 1e-6), 0)
    gc = np.where(m, (mx - g) / np.maximum(d, 1e-6), 0)
    bc = np.where(m, (mx - b) / np.maximum(d, 1e-6), 0)
    h = np.where(r == mx, bc - gc, np.where(g == mx, 2.0 + rc - bc, 4.0 + gc - rc))
    h = (h / 6.0) % 1.0
    h = np.where(m, h, 0)
    return h, s, mx


def hsv_to_rgb(h, s, v):
    i = np.floor(h * 6).astype(int) % 6
    f = h * 6 - np.floor(h * 6)
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    sel = [
        (v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)
    ]
    out = np.zeros(h.shape + (3,), np.float32)
    for k, (a, b, c) in enumerate(sel):
        mk = i == k
        out[mk, 0], out[mk, 1], out[mk, 2] = a[mk], b[mk], c[mk]
    return out


def recolor(arr):
    """arr: uint8 RGBA HxWx4 -> recolored uint8 RGBA."""
    a = arr.astype(np.float32) / 255.0
    rgb = a[..., :3]
    h, s, v = rgb_to_hsv(rgb)
    lum = 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]
    l = 0.55 * lum + 0.45 * v

    neutral = gradient_map(l) / 255.0
    wn = 1.0 - smoothstep(0.10, 0.30, s)

    # gold / amber / brown (hue ~ 15..70 deg) -> magenta-violet
    hd = h * 360
    wg = smoothstep(30, 40, hd) * (1 - smoothstep(54, 62, hd)) * smoothstep(0.10, 0.26, s)
    wg = wg * (1 - wn)
    gh = (285 + (hd - 45) * 0.35) / 360.0 % 1.0
    gs = np.clip(s * 0.9 + 0.22, 0, 1)
    gv = np.clip(v * 1.05, 0, 1)
    gold = hsv_to_rgb(gh, gs, gv)

    keep = 1 - wn - wg
    out = rgb * keep[..., None] + neutral * wn[..., None] + gold * wg[..., None]
    res = arr.copy()
    res[..., :3] = np.clip(out * 255 + 0.5, 0, 255).astype(np.uint8)
    return res


def hue_shift(arr, target=0.76, spread=0.25, sat_mul=0.85):
    """Rotate all hues into a narrow violet band, keeping value."""
    a = arr.astype(np.float32) / 255.0
    h, s, v = rgb_to_hsv(a[..., :3])
    nh = (target + (h - 0.09) * spread) % 1.0
    out = hsv_to_rgb(nh, np.clip(s * sat_mul, 0, 1), v)
    res = arr.copy()
    res[..., :3] = np.clip(out * 255 + 0.5, 0, 255).astype(np.uint8)
    return res


def ss(w, h, fn, k=4):
    """Supersampled drawing: fn(draw, k) draws on a (w*k,h*k) RGBA canvas."""
    im = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
    fn(ImageDraw.Draw(im), k, im)
    im = im.convert("RGBa").resize((w, h), Image.BOX).convert("RGBA")
    return np.array(im)


def over(dst, src):
    """Alpha-composite src over dst (both uint8 RGBA arrays, same shape)."""
    d = Image.fromarray(dst)
    d.alpha_composite(Image.fromarray(src))
    return np.array(d)


def glow(alpha_img, color, radius, strength=1.0):
    """alpha_img: PIL 'L'. Returns PIL RGBA glow layer."""
    b = alpha_img.filter(ImageFilter.GaussianBlur(radius))
    b = b.point(lambda p: min(255, int(p * strength)))
    layer = Image.new("RGBA", alpha_img.size, color + (0,))
    layer.putalpha(b)
    return layer


def lerp(c1, c2, t):
    return tuple(int(round(a + (b - a) * t)) for a, b in zip(c1, c2))


def vgrad(w, h, top, bot, alpha=255):
    t = np.linspace(0, 1, h)[:, None, None]
    c = np.array(top, np.float32) * (1 - t) + np.array(bot, np.float32) * t
    out = np.zeros((h, w, 4), np.uint8)
    out[..., :3] = np.repeat(c, w, axis=1).astype(np.uint8)
    out[..., 3] = alpha
    return out


def rgba(c, a=255):
    return tuple(c) + (a,)


# ======================================================= texture painters ===
def paint_button(w, h, state):
    """Neon glass button. state: normal/flyby/pressed/pflyby/disabled."""
    sty = {
        "normal":   (VOID3, (18, 8, 33), (112, 58, 206), (84, 48, 150), 0.0),
        "flyby":    ((58, 27, 102), (30, 13, 56), (206, 120, 255), (130, 80, 220), 0.55),
        "pressed":  ((118, 30, 168), (58, 12, 98), HOT, (255, 120, 230), 0.45),
        "pflyby":   ((146, 40, 196), (72, 16, 118), HOT_LT, (255, 170, 240), 0.7),
        "disabled": ((24, 19, 31), (15, 12, 20), (52, 42, 66), (38, 32, 48), 0.0),
    }[state]
    top, bot, border, hilite, glow_amt = sty
    k = 4
    W, H = w * k, h * k
    r = min(3, h // 6) * k
    bw = max(1, round(1.5 * k)) if min(w, h) >= 16 else k

    base = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    grad = Image.fromarray(vgrad(W, H, top, bot))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, H - 1], r, fill=255)
    base.paste(grad, (0, 0), mask)

    # inner glow from the border
    if glow_amt > 0:
        ring = Image.new("L", (W, H), 0)
        ImageDraw.Draw(ring).rounded_rectangle([0, 0, W - 1, H - 1], r, outline=255, width=bw * 2)
        g = glow(ring, border, 3 * k, glow_amt * 1.6)
        gm = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gm.paste(g, (0, 0), mask)
        base.alpha_composite(gm)

    # glossy top sheen
    sheen = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh = np.zeros((H, W, 4), np.uint8)
    sh[..., :3] = 255
    t = np.linspace(1, 0, H // 2)
    sh[: H // 2, :, 3] = (t * (34 if state != "disabled" else 8)).astype(np.uint8)[:, None]
    sheen = Image.fromarray(sh)
    sm = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sm.paste(sheen, (0, 0), mask)
    base.alpha_composite(sm)

    d = ImageDraw.Draw(base)
    d.rounded_rectangle([0, 0, W - 1, H - 1], r, outline=rgba(border), width=bw)
    # top inner highlight line
    d.line([(r, bw + k // 2), (W - r, bw + k // 2)], fill=rgba(hilite, 150), width=max(1, k // 2))
    out = base.convert("RGBa").resize((w, h), Image.BOX).convert("RGBA")
    return np.array(out)


def paint_glyph_btn(w, h, glyph, state):
    """Small title-bar buttons (close/minimize/etc.)."""
    col = {"normal": NEON_LT, "flyby": HOT_LT, "pressed": WHITE, "disabled": (70, 58, 90)}[state]
    bg = {"normal": None, "flyby": (255, 70, 214, 60), "pressed": (255, 70, 214, 170),
          "disabled": None}[state]

    def fn(d, k, im):
        W, H = w * k, h * k
        if bg:
            d.rounded_rectangle([0, 0, W - 1, H - 1], 2 * k, fill=bg)
        p = 3.2 * k
        lw = round(1.4 * k)
        if glyph == "x":
            d.line([(p, p), (W - p, H - p)], fill=rgba(col), width=lw)
            d.line([(p, H - p), (W - p, p)], fill=rgba(col), width=lw)
        elif glyph == "min":
            d.line([(p, H - p - k), (W - p, H - p - k)], fill=rgba(col), width=lw)
        elif glyph == "max":
            d.rectangle([p, p, W - p, H - p], outline=rgba(col), width=lw)
    return ss(w, h, fn)


def paint_chevron_btn(w, h, direction, state):
    """Scrollbar arrow buttons."""
    fill = {"normal": (24, 11, 44), "flyby": (46, 20, 84), "pressed": (104, 30, 156),
            "disabled": (16, 12, 22)}[state]
    border = {"normal": (82, 40, 148), "flyby": (190, 110, 255), "pressed": HOT,
              "disabled": (40, 32, 52)}[state]
    col = {"normal": NEON, "flyby": NEON_LT, "pressed": WHITE, "disabled": (64, 52, 82)}[state]

    def fn(d, k, im):
        W, H = w * k, h * k
        d.rounded_rectangle([k, k, W - k - 1, H - k - 1], 2 * k, fill=rgba(fill),
                            outline=rgba(border), width=k)
        cx, cy = W / 2, H / 2
        s = min(W, H) * 0.22
        if direction == "up":
            pts = [(cx - s, cy + s * 0.5), (cx, cy - s * 0.6), (cx + s, cy + s * 0.5)]
        elif direction == "down":
            pts = [(cx - s, cy - s * 0.5), (cx, cy + s * 0.6), (cx + s, cy - s * 0.5)]
        elif direction == "left":
            pts = [(cx + s * 0.5, cy - s), (cx - s * 0.6, cy), (cx + s * 0.5, cy + s)]
        else:
            pts = [(cx - s * 0.5, cy - s), (cx + s * 0.6, cy), (cx - s * 0.5, cy + s)]
        d.line(pts, fill=rgba(col), width=round(1.5 * k), joint="curve")
    return ss(w, h, fn)


def paint_thumb(length, thick, vertical):
    """A full neon pill thumb; caller slices it."""
    w, h = (thick, length) if vertical else (length, thick)

    def fn(d, k, im):
        W, H = w * k, h * k
        if vertical:
            box = [3 * k, k, W - 3 * k - 1, H - k - 1]
        else:
            box = [k, 3 * k, W - k - 1, H - 3 * k - 1]
        rr = (min(box[2] - box[0], box[3] - box[1])) // 2
        m = Image.new("L", (W, H), 0)
        ImageDraw.Draw(m).rounded_rectangle(box, rr, fill=255)
        im.alpha_composite(glow(m, NEON, 1.5 * k, 1.0))
        d.rounded_rectangle(box, rr, fill=rgba(NEON))
        # bright core
        if vertical:
            c = [W / 2 - k * 0.6, box[1] + rr * 0.6, W / 2 + k * 0.6, box[3] - rr * 0.6]
        else:
            c = [box[0] + rr * 0.6, H / 2 - k * 0.6, box[2] - rr * 0.6, H / 2 + k * 0.6]
        d.rounded_rectangle(c, k, fill=rgba(NEON_LT))
    return ss(w, h, fn)


def periodic_noise(n, beta, seed):
    rng = np.random.default_rng(seed)
    fx = np.fft.fftfreq(n)[:, None]
    fy = np.fft.fftfreq(n)[None, :]
    f = np.sqrt(fx * fx + fy * fy)
    f[0, 0] = 1
    amp = 1.0 / f ** beta
    amp[0, 0] = 0
    ph = rng.uniform(0, 2 * np.pi, (n, n))
    z = np.real(np.fft.ifft2(amp * np.exp(1j * ph)))
    z = (z - z.min()) / (z.max() - z.min())
    return z


def _splat(img, x, y, sigma, rgb, peak):
    """Add a soft gaussian star (wraps around the edges -> seamless tile)."""
    n = img.shape[0]
    r = int(max(2, sigma * 4))
    ys = np.arange(-r, r + 1)
    g = np.exp(-(ys[:, None] ** 2 + ys[None, :] ** 2) / (2 * sigma * sigma)) * peak
    yy = (int(y) + ys) % n
    xx = (int(x) + ys) % n
    img[np.ix_(yy, xx)] += g[..., None] * np.array(rgb, np.float32)


def _glint(img, x, y, length, rgb, peak):
    n = img.shape[0]
    for d in range(1, length + 1):
        f = peak * (1 - d / (length + 1)) ** 2
        for dx, dy in ((d, 0), (-d, 0), (0, d), (0, -d)):
            img[(int(y) + dy) % n, (int(x) + dx) % n] += np.array(rgb, np.float32) * f


def paint_background(n=512, variant="main"):
    """Seamless nebula-galaxy tile: layered violet/magenta/blue clouds, dark
    dust lanes, soft glowing cores and a sparse baked-in starfield."""
    amt = {"main": 1.0, "mid": 0.8, "dark": 0.55}[variant]
    star_amt = {"main": 1.0, "mid": 0.7, "dark": 0.4}[variant]
    rng = np.random.default_rng(1234)
    mask = B_smooth(periodic_noise(n, 2.2, 5), 0.30, 0.78)          # where the nebula lives
    c1 = periodic_noise(n, 1.9, 11)                                  # violet body
    c2 = periodic_noise(n, 2.1, 22)                                  # magenta wisps
    c3 = periodic_noise(n, 2.3, 33)                                  # deep blue
    lanes = 1 - np.abs(2 * periodic_noise(n, 1.5, 44) - 1)           # dust filaments
    fine = periodic_noise(n, 1.0, 55)
    wisp = B_smooth(periodic_noise(n, 1.6, 66), 0.58, 0.9)         # fine glowing wisps
    base = np.array([5, 3, 11], np.float32)
    img = np.zeros((n, n, 3), np.float32) + base
    violet = B_smooth(c1, 0.40, 0.85)[..., None] * np.array([46, 16, 86])
    magenta = B_smooth(c2, 0.55, 0.92)[..., None] * np.array([62, 8, 52])
    blue = B_smooth(c3, 0.55, 0.90)[..., None] * np.array([10, 18, 58])
    cloud = (violet + magenta + blue) * (0.35 + 0.65 * mask[..., None])
    cloud *= (0.85 + 0.3 * fine[..., None])
    cloud *= (1 - 0.55 * (lanes ** 6))[..., None]                    # dark dust lanes
    cores = B_smooth(c1 * c2, 0.42, 0.62)[..., None] * np.array([40, 22, 58]) * mask[..., None]
    cloud += wisp[..., None] * np.array([34, 12, 48]) * (0.3 + 0.7 * mask[..., None])
    img += (cloud + cores) * amt
    # starfield (wrap-around splats so the tile stays seamless)
    stars = np.zeros_like(img)
    palette = [(220, 210, 255), (255, 200, 240), (190, 215, 255), (235, 225, 255)]
    k = (n / 512) ** 2                                               # keep density per area
    for _ in range(int(150 * star_amt * k)):                         # faint pinpoints
        _splat(stars, rng.uniform(0, n), rng.uniform(0, n), rng.uniform(0.45, 0.7),
               palette[rng.integers(0, 4)], rng.uniform(0.18, 0.45))
    for _ in range(int(22 * star_amt * k)):                          # medium stars
        _splat(stars, rng.uniform(0, n), rng.uniform(0, n), rng.uniform(0.8, 1.2),
               palette[rng.integers(0, 4)], rng.uniform(0.35, 0.6))
    for _ in range(max(1, int(4 * star_amt * k))):                   # bright, with glints
        x, y = rng.uniform(0, n), rng.uniform(0, n)
        col = palette[rng.integers(0, 4)]
        _splat(stars, x, y, 1.1, col, 0.85)
        _splat(stars, x, y, 3.5, col, 0.10)
        _glint(stars, x, y, int(rng.integers(5, 9)), col, 0.55)
    img += stars
    img += rng.normal(0, 1.0, (n, n, 1))
    out = np.zeros((n, n, 4), np.uint8)
    out[..., :3] = np.clip(img, 0, 255).astype(np.uint8)
    out[..., 3] = 255
    return out


def B_smooth(x, e0, e1):
    return smoothstep(e0, e1, x)


def paint_gauge_fill(w, h):
    """White/grey glossy fill — the game multiplies it by the gauge tint."""
    rows = np.interp(np.arange(h), [0, 1, 2, h * 0.5, h - 2, h - 1],
                     [255, 255, 236, 222, 168, 128])
    out = np.zeros((h, w, 4), np.uint8)
    out[..., :3] = rows[:, None, None].astype(np.uint8)
    out[..., 3] = 255
    # subtle energy segments every 10 px
    for x in range(9, w, 10):
        out[1:h - 1, x, :3] = (out[1:h - 1, x, :3] * 0.82).astype(np.uint8)
    return out


def paint_gauge_bg(w, h, dark=False):
    top = (6, 3, 11) if dark else (12, 6, 22)
    bot = (14, 7, 26) if dark else (24, 11, 42)
    out = vgrad(w, h, top, bot)
    edge = (46, 22, 82) if dark else (78, 38, 138)
    out[0, :, :3] = edge
    out[-1, :, :3] = edge
    out[:, 0, :3] = edge
    out[:, -1, :3] = edge
    for x in range(9, w - 1, 10):
        out[1:h - 1, x, :3] = np.minimum(255, out[1:h - 1, x, :3].astype(int) + 8)
    return out


# ============================================================ main build ===
class Atlas:
    def __init__(self, path):
        self.path = path
        self.ext = os.path.splitext(path)[1].lower()
        im = Image.open(path)
        self.orig_mode = im.mode
        self.a = np.array(im.convert("RGBA"))
        self.orig = self.a.copy()
        self.dirty = False

    def put(self, x, y, arr):
        h, w = arr.shape[:2]
        H, W = self.a.shape[:2]
        if x >= W or y >= H or w == 0 or h == 0:
            return
        w2, h2 = min(w, W - x), min(h, H - y)
        self.a[y:y + h2, x:x + w2] = arr[:h2, :w2]
        self.dirty = True

    def save(self):
        if not self.dirty:
            return
        a = self.a
        if theme.active() and not theme.EXCLUDE_TEX.search(os.path.basename(self.path)):
            changed = (self.a != self.orig).any(-1) if self.a.shape == self.orig.shape else None
            a = theme.remap_rgba(self.a, changed)      # only what the build painted
        im = Image.fromarray(a, "RGBA")
        if self.ext == ".tga":
            im.save(self.path, format="TGA", rle=False, orientation=1)
        elif self.ext == ".dds":
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as t:
                tmp = t.name
            im.save(tmp)
            subprocess.run(["magick", tmp, "-define", "dds:compression=none",
                            "-define", "dds:mipmaps=0", self.path], check=True)
            os.unlink(tmp)


class Builder:
    def __init__(self, src, dst):
        self.src, self.dst = src, dst
        self.atlases = {}
        self.anims = {}
        self.claimed = set()   # rects already painted: first paint wins

    def atlas(self, name):
        key = name.lower()
        if key not in self.atlases:
            p = self.find(name)
            self.atlases[key] = Atlas(p) if p else None
        return self.atlases[key]

    def find(self, name):
        p = os.path.join(self.dst, name)
        if os.path.exists(p):
            return p
        low = name.lower()
        for f in os.listdir(self.dst):
            if f.lower() == low:
                return os.path.join(self.dst, f)
        return None

    def rect(self, anim, frame=0):
        a = self.anims.get(anim)
        if not a or len(a["frames"]) <= frame:
            return None
        fr = a["frames"][frame]
        return fr["tex"], fr["x"], fr["y"], fr["w"], fr["h"]

    def put_anim(self, anim, arr, frame=0):
        r = self.rect(anim, frame)
        if not r or r[3] == 0 or r[4] == 0:
            return False
        tex, x, y, w, h = r
        at = self.atlas(tex)
        if at is None:
            return False
        key = (tex.lower(), x, y, w, h)
        if key in self.claimed:
            return False
        self.claimed.add(key)
        if arr.shape[0] != h or arr.shape[1] != w:
            arr = np.array(Image.fromarray(arr).resize((w, h), Image.LANCZOS))
        at.put(x, y, arr)
        return True

    # ---------------------------------------------------------------- steps
    def copy_base(self):
        if os.path.exists(self.dst):
            shutil.rmtree(self.dst)
        os.makedirs(self.dst)
        n = 0
        for f in os.listdir(self.src):
            if f.endswith(":crc"):
                continue
            s = os.path.join(self.src, f)
            if os.path.isdir(s):
                shutil.copytree(s, os.path.join(self.dst, f),
                                ignore=shutil.ignore_patterns("*:crc"))
            else:
                shutil.copy2(s, os.path.join(self.dst, f))
            n += 1
        print(f"  copied {n} base files")

    def parse_anims(self):
        import anims as A
        self.anims = A.parse(self.dst)
        print(f"  parsed {len(self.anims)} animations")

    def recolor_pass(self):
        files = [f for f in os.listdir(self.dst)
                 if any(fnmatch.fnmatch(f.lower(), p.lower()) for p in RECOLOR)]
        # rectangles to protect, per texture
        prot = {}
        for name, a in self.anims.items():
            if PROTECT.search(name):
                for fr in a["frames"]:
                    if fr["tex"] and fr["w"] > 0:
                        prot.setdefault(fr["tex"].lower(), []).append(fr)
        for f in sorted(files):
            at = self.atlas(f)
            if at is None:
                continue
            at.a = recolor(at.a)
            for fr in prot.get(f.lower(), []):
                x, y, w, h = fr["x"], fr["y"], fr["w"], fr["h"]
                at.a[y:y + h, x:x + w] = at.orig[y:y + h, x:x + w]
            at.dirty = True
        print(f"  recolored {len(files)} chrome atlases")
        hs = [f for f in os.listdir(self.dst)
              if any(fnmatch.fnmatch(f.lower(), p.lower()) for p in HUESHIFT)]
        for f in hs:
            at = self.atlas(f)
            if at is not None:
                at.a = hue_shift(at.a)
                at.dirty = True
        print(f"  hue-shifted {len(hs)} art textures")

    def paint_frame(self):
        """Main window border (2px neon edge) + 16px title bar."""
        OUT, IN = (150, 72, 250), (54, 24, 98)
        ACC, ACC_IN = HOT, (120, 30, 110)

        def hline(w, outer_top=True, accent=0):
            a = np.zeros((2, w, 4), np.uint8)
            a[..., 3] = 255
            o, i = (0, 1) if outer_top else (1, 0)
            a[o, :, :3] = OUT
            a[i, :, :3] = IN
            if accent:
                a[o, :accent, :3] = ACC
                a[i, :accent, :3] = ACC_IN
            return a

        def vline(h, w, outer_left=True, accent=0, from_bottom=False):
            a = np.zeros((h, w, 4), np.uint8)
            # keep modern's transparent first column on 3-wide left pieces
            cols = list(range(w))
            if w == 3:
                a[:, 0, 3] = 0
                cols = [1, 2]
            o, i = (cols[0], cols[1]) if outer_left else (cols[1], cols[0])
            a[:, cols, 3] = 255
            a[:, o, :3] = OUT
            a[:, i, :3] = IN
            if accent:
                sl = slice(h - accent, h) if from_bottom else slice(0, accent)
                a[sl, o, :3] = ACC
                a[sl, i, :3] = ACC_IN
            return a

        P = self.put_anim
        r = self.rect
        # top edge: magenta corner brackets
        P("A_BorderFrameTopLeft", hline(r("A_BorderFrameTopLeft")[3], True, accent=13))
        P("A_BorderFrameTop", hline(r("A_BorderFrameTop")[3], True))
        tr = hline(r("A_BorderFrameTopRight")[3], True)
        tr[0, -13:, :3] = ACC
        tr[1, -13:, :3] = ACC_IN
        P("A_BorderFrameTopRight", tr)
        P("A_BorderFrameBottom", hline(r("A_BorderFrameBottom")[3], False))
        P("A_BorderFrameBottomLeft", hline(r("A_BorderFrameBottomLeft")[3], False))
        P("A_BorderFrameBottomRight", hline(r("A_BorderFrameBottomRight")[3], False))

        lt = r("A_BorderFrameLeftTop")
        P("A_BorderFrameLeftTop", vline(lt[4], lt[3], True, accent=12))
        rt = r("A_BorderFrameRightTop")
        P("A_BorderFrameRightTop", vline(rt[4], rt[3], False, accent=12))
        for nm, left in (("A_BorderFrameLeft", True), ("A_BorderFrameLeftBottom", True),
                         ("A_BorderFrameRight", False), ("A_BorderFrameRightBottom", False)):
            q = r(nm)
            if q:
                P(nm, vline(q[4], q[3], left))

        # ---- title bar
        def title(w, h, cap=None):
            a = vgrad(w, h, (40, 17, 72), (14, 6, 27))
            a[0, :, :3] = (58, 28, 100)                    # top sheen
            a[h - 2, :, :3] = (96, 44, 176)                # glow under-line
            a[h - 1, :, :3] = NEON                         # neon base line
            for y in range(1, h - 2, 2):                   # scanlines
                a[y, :, :3] = (a[y, :, :3] * 0.9).astype(np.uint8)
            if cap == "left":
                # magenta accent pip + fading neon base
                a[4:h - 4, 2, :3] = HOT
                a[4:h - 4, 3, :3] = (150, 40, 130)
                a[h - 1, :, :3] = np.array([lerp(HOT, NEON, t) for t in np.linspace(0, 1, w)])
            if cap == "right":
                # diagonal chevron hint at far right
                for i in range(4):
                    yy = 4 + i
                    a[yy, w - 4 - i, :3] = (90, 40, 160)
                    a[h - 4 - i - 1, w - 4 - i, :3] = (90, 40, 160)
            return a
        q = r("A_WindowTitleLeft")
        P("A_WindowTitleLeft", title(q[3], q[4], "left"))
        q = r("A_WindowTitleMiddle")
        P("A_WindowTitleMiddle", title(q[3], q[4]))
        q = r("A_WindowTitleRight")
        P("A_WindowTitleRight", title(q[3], q[4], "right"))

    def paint_inner_frames(self):
        for suffix, (o, i) in (("", ((92, 44, 164), (34, 15, 60))),
                                ("Black", ((70, 32, 124), (8, 4, 14)))):
            for part in ("TopLeft", "Top", "TopRight", "Left", "Right",
                         "BottomLeft", "Bottom", "BottomRight"):
                nm = f"A_InnerFrame{part}{suffix}"
                q = self.rect(nm)
                if not q or q[3] == 0:
                    continue
                w, h = q[3], q[4]
                a = np.zeros((h, w, 4), np.uint8)
                a[..., 3] = 255
                a[..., :3] = i
                if "Top" in part:
                    a[0, :, :3] = o
                if "Bottom" in part:
                    a[-1, :, :3] = o
                if "Left" in part:
                    a[:, 0, :3] = o
                if "Right" in part:
                    a[:, -1, :3] = o
                self.put_anim(nm, a)

    def paint_buttons(self):
        states = {"Normal": "normal", "Flyby": "flyby", "Pressed": "pressed",
                  "PressedFlyby": "pflyby", "Disabled": "disabled"}
        for fam in ("A_Btn", "A_BigBtn", "A_SquareBtn", "A_SmallBtn"):
            for st, key in states.items():
                q = self.rect(fam + st)
                if q and q[3] > 0:
                    self.put_anim(fam + st, paint_button(q[3], q[4], key))
        # title-bar glyph buttons
        # Minimize and Maximize share atlas rects in this client; first wins.
        gmap = {"Close": "x", "Minimize": "min", "Maximize": "max"}
        for nm, g in gmap.items():
            for st, key in (("Normal", "normal"), ("Flyby", "flyby"), ("Pressed", "pressed"),
                            ("PressedFlyby", "pressed"), ("Disabled", "disabled")):
                a = f"A_{nm}Btn{st}"
                q = self.rect(a)
                if q and q[3] > 0:
                    self.put_anim(a, paint_glyph_btn(q[3], q[4], g, key))

    def paint_scrollbars(self):
        st = {"Normal": "normal", "Flyby": "flyby", "Pressed": "pressed",
              "PressedFlyby": "pressed", "Disabled": "disabled"}
        for base, d in (("A_VSBUp", "up"), ("A_VSBDown", "down"),
                        ("A_HSBLeft", "left"), ("A_HSBRight", "right")):
            for s, key in st.items():
                q = self.rect(base + s)
                if q and q[3] > 0:
                    self.put_anim(base + s, paint_chevron_btn(q[3], q[4], d, key))
        # vertical thumb: Top / Middle / Bottom
        t, m, b = self.rect("A_VSBThumbTop"), self.rect("A_VSBThumbMiddle"), self.rect("A_VSBThumbBottom")
        if t and m and b:
            w = t[3]
            full = paint_thumb(t[4] + b[4] + 8, w, True)
            self.put_anim("A_VSBThumbTop", full[: t[4]])
            mid = full[t[4] + 2: t[4] + 2 + m[4]]
            self.put_anim("A_VSBThumbMiddle", mid)
            self.put_anim("A_VSBThumbBottom", full[-b[4]:])
        l, m, rr = self.rect("A_HSBThumbLeft"), self.rect("A_HSBThumbMiddle"), self.rect("A_HSBThumbRight")
        if l and m and rr:
            h = l[4]
            full = paint_thumb(l[3] + rr[3] + 8, h, False)
            self.put_anim("A_HSBThumbLeft", full[:, : l[3]])
            self.put_anim("A_HSBThumbMiddle", full[:, l[3] + 2: l[3] + 2 + m[3]])
            self.put_anim("A_HSBThumbRight", full[:, -rr[3]:])
        # gutters (game tints them with 128 grey -> half brightness)
        for fn, vertical in (("scrollbar_gutter.tga", True), ("scrollbar_Hgutter.tga", False)):
            at = self.atlas(fn)
            if not at:
                continue
            H, W = at.a.shape[:2]
            a = np.zeros((H, W, 4), np.uint8)
            a[..., :3] = (40, 18, 72)
            a[..., 3] = 90
            if vertical:
                a[:, W // 2 - 1: W // 2 + 1, :3] = (150, 80, 250)
                a[:, W // 2 - 1: W // 2 + 1, 3] = 200
            else:
                a[H // 2 - 1: H // 2 + 1, :, :3] = (150, 80, 250)
                a[H // 2 - 1: H // 2 + 1, :, 3] = 200
            at.a = a
            at.dirty = True

    def paint_gauges(self):
        q = self.rect("A_GaugeFill")
        if q:
            self.put_anim("A_GaugeFill", paint_gauge_fill(q[3], q[4]))
        q = self.rect("A_GaugeFill_transparent")
        if q:
            f = paint_gauge_fill(q[3], q[4])
            at = self.atlas(q[0])
            if at is not None:
                orig_a = at.orig[q[2]:q[2] + q[4], q[1]:q[1] + q[3], 3]
                f[..., 3] = orig_a
            self.put_anim("A_GaugeFill_transparent", f)
        for nm, dark in (("A_GaugeBackground", False), ("A_GaugeBackgroundDark", True)):
            q = self.rect(nm)
            if q:
                self.put_anim(nm, paint_gauge_bg(q[3], q[4], dark))

    def paint_backgrounds(self):
        for fn, var in (("wnd_bg_light_rock.tga", "main"), ("wnd_bg_mid_rock.tga", "mid"),
                        ("wnd_bg_dark_rock.tga", "dark"), ("wnd_bg_light_rock_inner.tga", "mid"),
                        ("wnd_fg_dark_rock.tga", "dark")):
            at = self.atlas(fn)
            if not at:
                continue
            bg = theme.grey_background(paint_background(1024, var))
            bg[..., 3] = int(round(float(at.orig[..., 3].mean())))    # keep the tile's opacity
            at.a = bg
            at.dirty = True

    def remap_tints(self):
        rx = re.compile(r"(<FillTint>\s*(?:<Alpha>\d+</Alpha>\s*)?<R>)(\d+)(</R>\s*<G>)(\d+)(</G>\s*<B>)(\d+)(</B>)")
        files = changed = 0
        for f in os.listdir(self.dst):
            if not f.lower().endswith(".xml"):
                continue
            p = os.path.join(self.dst, f)
            raw = open(p, "rb").read()
            t = raw.decode("latin-1")
            n = [0]

            def sub(m):
                key = (int(m[2]), int(m[4]), int(m[6]))
                if key in TINT_MAP:
                    r, g, b = TINT_MAP[key]
                    n[0] += 1
                    return f"{m[1]}{r}{m[3]}{g}{m[5]}{b}{m[7]}"
                return m[0]
            t2 = rx.sub(sub, t)
            if n[0]:
                open(p, "wb").write(t2.encode("latin-1"))
                files += 1
                changed += n[0]
        print(f"  remapped {changed} gauge tints in {files} XML files")

    def label_colors(self):
        """Force readable colors on labels the client would otherwise draw grey."""
        n = 0
        for f in os.listdir(self.dst):
            if not f.lower().endswith(".xml"):
                continue
            p = os.path.join(self.dst, f)
            t = open(p, "rb").read().decode("latin-1")
            nl = "\r\n" if "\r\n" in t else "\n"
            orig = t
            for item, (r, g, b) in LABEL_COLORS.items():
                rx = re.compile(r'(<Label item\s*=\s*"%s"\s*>)(.*?)(</Label>)' % re.escape(item), re.S)

                def fix(m):
                    body = m.group(2)
                    if "<TextColor>" in body:
                        body = re.sub(r"<TextColor>.*?</TextColor>",
                                      f"<TextColor>{nl}\t\t\t<R>{r}</R>{nl}\t\t\t<G>{g}</G>{nl}"
                                      f"\t\t\t<B>{b}</B>{nl}\t\t</TextColor>", body, flags=re.S)
                    else:
                        body = re.sub(r"(</Font>)",
                                      rf"\1{nl}\t\t<TextColor>{nl}\t\t\t<R>{r}</R>{nl}\t\t\t<G>{g}</G>{nl}"
                                      rf"\t\t\t<B>{b}</B>{nl}\t\t</TextColor>", body, count=1)
                    # (no extra shadow offset: a 2px shadow doubles up on the
                    #  small font used for mana/endurance and hurts legibility)
                    return m.group(1) + body + m.group(3)
                t, k = rx.subn(fix, t)
                n += k
            if t != orig:
                open(p, "wb").write(t.encode("latin-1"))
        print(f"  recolored {n} labels")

    def hp_gauge_types(self):
        """Pet health bars use the same red as player / target HP."""
        rx = re.compile(r'(<Gauge\s+item\s*=\s*"[^"]+"\s*>)(.*?)(</Gauge>)', re.S)
        n = 0
        for f in os.listdir(self.dst):
            if not f.lower().endswith(".xml"):
                continue
            p = os.path.join(self.dst, f)
            t = open(p, "rb").read().decode("latin-1")

            def fix(m):
                nonlocal n
                body = m.group(2)
                e = re.search(r"<EQType>(\d+)</EQType>", body)
                if not e or int(e[1]) not in HP_GAUGE_TYPES or "<FillTint>" not in body:
                    return m.group(0)
                n += 1
                body = re.sub(r"(<FillTint>\s*(?:<Alpha>\d+</Alpha>\s*)?<R>)\d+(</R>\s*<G>)\d+(</G>\s*<B>)\d+(</B>)",
                              rf"\g<1>{HP_RED[0]}\g<2>{HP_RED[1]}\g<3>{HP_RED[2]}\g<4>", body, count=1)
                return m.group(1) + body + m.group(3)
            t2 = rx.sub(fix, t)
            if t2 != t:
                open(p, "wb").write(t2.encode("latin-1"))
        print(f"  pet health bars -> HP red ({n} gauges)")

    def save_all(self):
        n = 0
        for at in self.atlases.values():
            if at and at.dirty:
                at.save()
                n += 1
        print(f"  wrote {n} textures")

    def write_readme(self):
        with open(os.path.join(self.dst, "NeonNorrath_README.txt"), "w") as fh:
            fh.write(
                "NeonNorrath UI skin - modern purple neon\n"
                "========================================\n"
                "Fresh layout:  /loadskin NeonNorrath 0   (designed HUD layout)\n"
                "Keep layout:   /loadskin NeonNorrath 1\n"
                "Back to stock: /loadskin default_modern 1\n\n"
                "Features: neon frames with outer glow, textured title bars, "
                + ("the game's own\ninventory and bank windows in neon, " if self.classic else
                   "bag bar\ninventory, bag-bar bank, ") +
                "compass with zone + loc, neon cursors,\n"
                "plasma target ring (con colored), liquid gauge bars with bubbles, neon\n"
                "hotbuttons / spell gems / slot labels / toolbar icons.\n\n"
                "Rebuild after a patch with build.py from the eq-neon-skin project.\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("game", nargs="?", help="your EverQuest folder (the one containing eqgame.exe and uifiles)")
    ap.add_argument("--game", dest="game_opt", help=argparse.SUPPRESS)
    ap.add_argument("--base", default="default_modern")
    ap.add_argument("--name", default=None)
    ap.add_argument("--out", default=None, help="write the skin here instead of <game>/uifiles/<name>")
    ap.add_argument("--theme", choices=list(theme.THEMES), default="purple",
                    help="colour theme (purple is the original NeonNorrath)")
    ap.add_argument("--classic", action="store_true",
                    help="keep the game's own inventory and bank windows (themed only, no bag "
                         "customizer); folder name gets 'Classic' on the end")
    args = ap.parse_args()
    args.game = args.game or args.game_opt
    if not args.game:
        ap.error('give your EverQuest folder, e.g.  python3 build.py "/path/to/EverQuest"')
    if not os.path.isdir(os.path.join(args.game, "uifiles")):
        sys.exit(f"no 'uifiles' folder in {args.game} - is that your EverQuest folder?")
    theme.set_theme(args.theme)
    if not args.name:
        args.name = SKIN_NAME + theme.SUFFIX[args.theme] + ("Classic" if args.classic else "")
    src = os.path.join(args.game, "uifiles", args.base)
    dst = args.out or os.path.join(args.game, "uifiles", args.name)
    if not os.path.isdir(src):
        sys.exit(f"base skin not found: {src}")
    b = Builder(src, dst)
    print(f"Building {args.name} from {args.base}")
    b.copy_base()
    b.parse_anims()
    b.recolor_pass()
    b.paint_backgrounds()
    b.paint_frame()
    b.paint_inner_frames()
    b.paint_buttons()
    b.paint_scrollbars()
    b.paint_gauges()
    b.name = args.name
    b.classic = args.classic
    import extras
    extras.run(b)
    b.save_all()
    b.remap_tints()
    b.hp_gauge_types()
    b.label_colors()
    if theme.active():
        print(f"  theme '{args.theme}': {theme.apply_xml(dst)} XML colours re-themed")
    if not args.classic:
        extras.write_horder_kit(b)
    b.write_readme()
    print(f"Done -> {dst}")


if __name__ == "__main__":
    main()

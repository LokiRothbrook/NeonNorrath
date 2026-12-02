"""
Colour themes.

Every texture and colour in the skin is designed in the purple palette. A theme
re-maps the violet..magenta hue band to its own main..accent colours as the
build writes things out (atlas pixels the build changed, new textures, cursors
and XML colours), so nothing has to be repainted per theme.

Colours outside the band keep their meaning in every theme: HP red, mana
blue, endurance orange, con colours, and the colour-coded bag columns (those
are excluded by name below).
"""
import os
import re

import numpy as np

# hue anchors of the purple design palette (degrees)
VIOLET = 270.0   # NEON / NEON_LT / DEEP
MAGENTA = 310.0  # HOT / HOT_LT
BAND_LO, BAND_LO_FADE = 246.0, 230.0   # full effect from 246, gone by 230 (con blue 226, mana 214)
BAND_HI, BAND_HI_FADE = 330.0, 338.0   # full effect to 330, gone by 338 (reds and pinks past it stay put)

# name: (main hue, main sat x, main value x), (accent hue, accent sat x, accent value x)
THEMES = {
    "purple": None,                                  # the design palette itself
    "cyan": ((186, 1.00, 1.00), (214, 1.00, 1.00)),   # electric cyan + electric blue
    "toxic": ((112, 1.00, 1.00), (66, 1.00, 1.00)),   # acid green + lime yellow
    "crimson": ((356, 1.05, 0.95), (26, 1.00, 1.00)),  # blood red + orange
    "gold": ((40, 1.00, 1.00), (46, 0.35, 1.00)),     # amber + warm white
    "frost": ((200, 0.90, 1.00), (190, 0.25, 1.00)),  # ice blue + white
    "black": ((0, 0.00, 0.62), (0, 0.00, 1.00)),      # graphite + white (greyscale)
    "white": ((0, 0.00, 1.00), (0, 0.00, 0.85)),      # white + silver (greyscale)
}
# greyscale themes with light window backgrounds: (darkest grey, gain). The
# nebula's 0..255 brightness becomes darkest + v * gain, so White gets a light
# grey nebula (about 112..160) that the game's white text still reads on.
LIGHT_BG = {"white": (112, 0.8)}

# folder-name suffix for each theme (purple is the original NeonNorrath)
SUFFIX = {"purple": "", "cyan": "Cyan", "toxic": "Toxic", "crimson": "Crimson",
          "gold": "Gold", "frost": "Frost", "black": "Black", "white": "White"}

# textures / XML items that carry the bag colour code: never re-themed
EXCLUDE_TEX = re.compile(r"^neon_bagcol", re.I)
EXCLUDE_ITEM = re.compile(r"^NN_.*(Lbl|Bag\d)", re.I)

current = "purple"


def set_theme(name):
    global current
    if name not in THEMES:
        raise SystemExit(f"unknown theme {name!r}; choose from {', '.join(THEMES)}")
    current = name


def active():
    return THEMES[current] is not None


# ------------------------------------------------------------------ core
def _hsv(rgb):
    mx, mn = rgb.max(-1), rgb.min(-1)
    d = mx - mn
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    h = np.zeros_like(mx)
    nz = d > 1e-6
    rm = nz & (mx == r)
    gm = nz & (mx == g) & ~rm
    bm = nz & ~rm & ~gm
    h[rm] = ((g - b)[rm] / d[rm]) % 6
    h[gm] = (b - r)[gm] / d[gm] + 2
    h[bm] = (r - g)[bm] / d[bm] + 4
    s = np.where(mx > 1e-6, d / np.maximum(mx, 1e-6), 0)
    return h * 60.0, s, mx


def _rgb(h, s, v):
    h = (h % 360.0) / 60.0
    i = np.floor(h).astype(int) % 6
    f = h - np.floor(h)
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    out = np.stack([np.choose(i, [v, q, p, p, t, v]),
                    np.choose(i, [t, v, v, q, p, p]),
                    np.choose(i, [p, p, t, v, v, q])], -1)
    return out


def _smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def remap_float(rgb, text=False):
    """rgb: float array (...,3) in 0..1 -> themed copy."""
    th = THEMES[current]
    if th is None:
        return rgb
    (hm, sm, vm), (ha, sa, va) = th
    if ha < hm - 180:                  # unwrap so the main->accent path is the short one
        ha += 360
    elif ha > hm + 180:
        ha -= 360
    h, s, v = _hsv(rgb)
    w = _smooth(BAND_LO_FADE, BAND_LO, h) * (1 - _smooth(BAND_HI, BAND_HI_FADE, h))
    w = w * _smooth(0.02, 0.10, s)     # greys have no real hue
    t = np.clip((h - VIOLET) / (MAGENTA - VIOLET), 0, 1)
    nh = hm + (ha - hm) * t
    nh = nh + np.where(h < VIOLET, (h - VIOLET) * 0.5, 0) + np.where(h > MAGENTA, (h - MAGENTA) * 0.5, 0)
    smul = sm + (sa - sm) * t
    vmul = vm + (va - vm) * t
    ns = np.clip(s * smul, 0, 1)
    if text and max(sm, sa) > 0.1:     # keep themed text visibly coloured (not in greyscale themes)
        ns = np.where(s > 0.3, np.maximum(ns, 0.38), ns)
    nv = np.clip(v * vmul, 0, 1)
    new = _rgb(nh, ns, nv)
    return rgb * (1 - w[..., None]) + new * w[..., None]


def remap_rgba(arr, mask=None):
    """uint8 RGBA array -> themed copy. mask: bool HxW of pixels to touch."""
    if not active():
        return arr
    out = arr.copy()
    rgb = arr[..., :3].astype(np.float32) / 255.0
    if mask is not None:
        if not mask.any():
            return out
        sel = rgb[mask]
        out[..., :3][mask] = np.clip(remap_float(sel) * 255 + 0.5, 0, 255).astype(np.uint8)
        return out
    out[..., :3] = np.clip(remap_float(rgb) * 255 + 0.5, 0, 255).astype(np.uint8)
    return out


def greyscale():
    th = THEMES[current]
    return th is not None and max(th[0][1], th[1][1]) <= 0.1


def grey_background(arr):
    """Greyscale themes: the nebula backgrounds (window, title bars, spellbook)
    also carry blues outside the theme band; turn the whole image grey, at the
    theme's main brightness. Other themes: unchanged."""
    if not greyscale():
        return arr
    out = arr.copy()
    rgb = arr[..., :3].astype(np.float32)
    v = rgb.max(-1) * 0.55 + rgb.mean(-1) * 0.45        # keep the nebula's light and dark
    if current in LIGHT_BG:
        lo, gain = LIGHT_BG[current]
        v = np.clip(lo + v * gain, 0, 255)
    else:
        v = np.clip(v * THEMES[current][0][2], 0, 255)
    out[..., :3] = (v + 0.5).astype(np.uint8)[..., None]
    return out


def remap_color(rgb, text=False):
    if not active():
        return tuple(rgb)
    a = np.array(rgb, np.float32)[None] / 255.0
    return tuple(int(c) for c in np.clip(remap_float(a, text)[0] * 255 + 0.5, 0, 255))


# ------------------------------------------------------------------- XML
_COLOR = re.compile(r"(<R>\s*)(\d+)(\s*</R>\s*<G>\s*)(\d+)(\s*</G>\s*<B>\s*)(\d+)(\s*</B>)")
_ITEM = re.compile(r'<(\w+)\s+item\s*=\s*"([^"]+)"\s*>.*?</\1>', re.S)


def apply_xml(folder):
    """Re-theme every R/G/B colour in the skin's XML (bag colour code excluded)."""
    if not active():
        return 0
    n = 0
    for f in os.listdir(folder):
        if not f.lower().endswith(".xml"):
            continue
        p = os.path.join(folder, f)
        t = open(p, "rb").read().decode("latin-1")

        def col(m):
            nonlocal n
            old = (int(m.group(2)), int(m.group(4)), int(m.group(6)))
            new = remap_color(old, text=True)
            if new != old:
                n += 1
            return f"{m.group(1)}{new[0]}{m.group(3)}{new[1]}{m.group(5)}{new[2]}{m.group(7)}"

        def item(m):
            if EXCLUDE_ITEM.search(m.group(2)):
                return m.group(0)
            return _COLOR.sub(col, m.group(0))

        t2 = _ITEM.sub(item, t)
        if t2 != t:
            open(p, "wb").write(t2.encode("latin-1"))
    return n

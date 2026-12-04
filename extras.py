"""
NeonNorrath extras: everything beyond the base recolor/paint pass.

  * XML editing helpers (element blocks by item name, anim retargeting,
    new textures registered via TextureInfo)
  * Rounded window frames with an outer neon glow + textured title bars
  * Liquid gauge bars, neon hotbuttons, spell-gem frames, item-slot frames, labelled equipment
    slots, line-art toolbar icons
  * Slow-moving liquid on every gauge fill (sloshing surface, swirling currents, rising bubbles)
  * Neon cursors, plasma target ring with neon con colors
  * Bag bar in the inventory window, bag-bar bank window
  * Compass with zone name + live loc
  * A designed default HUD layout for 720p / 1080p / 1440p / 4K
"""
import math
import os
import re
import shutil
import struct

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import build as B  # palette + helpers
import theme

FONT_BOLD = next((p for p in ["/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
                               "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
                               "/usr/share/fonts/noto/NotoSans-Bold.ttf"] if os.path.exists(p)), None)


# =========================================================== XML editing ===
class XFile:
    """Minimal, comment-aware, formatting-preserving editor for EQUI XML."""

    def __init__(self, path):
        self.path = path
        self.t = open(path, "rb").read().decode("latin-1")
        self.nl = "\r\n" if "\r\n" in self.t else "\n"
        self.dirty = False

    def _masked(self):
        return re.sub(r"<!--.*?-->", lambda m: " " * len(m.group(0)), self.t, flags=re.S)

    def span(self, item, tag=None):
        tg = re.escape(tag) if tag else r"\w+"
        m = re.search(r'<(%s)\s+item\s*=\s*"%s"\s*>(.*?)</\1>' % (tg, re.escape(item)),
                      self._masked(), re.S)
        if not m:
            raise KeyError(f"{item} not found in {os.path.basename(self.path)}")
        return m.start(2), m.end(2)

    def has(self, item):
        try:
            self.span(item)
            return True
        except KeyError:
            return False

    def body(self, item):
        s, e = self.span(item)
        return self.t[s:e]

    def _put_body(self, item, body):
        s, e = self.span(item)
        self.t = self.t[:s] + body + self.t[e:]
        self.dirty = True

    def set(self, item, tag, value):
        b = self.body(item)
        rx = re.compile(r"<%s>[^<]*</%s>" % (tag, tag))
        if rx.search(b):
            b = rx.sub(f"<{tag}>{value}</{tag}>", b, count=1)
        else:
            b = b.rstrip() + f"{self.nl}\t\t<{tag}>{value}</{tag}>{self.nl}\t"
        self._put_body(item, b)

    def remove(self, item, tag):
        b = self.body(item)
        b2 = re.sub(r"[ \t]*<%s>.*?</%s>[ \t]*(\r?\n)?" % (tag, tag), "", b, flags=re.S)
        if b2 != b:
            self._put_body(item, b2)

    def _compound(self, item, tag, a, b_, va, vb):
        nl = self.nl
        new = f"<{tag}>{nl}\t\t\t<{a}>{va}</{a}>{nl}\t\t\t<{b_}>{vb}</{b_}>{nl}\t\t</{tag}>"
        body = self.body(item)
        rx = re.compile(r"<%s>.*?</%s>" % (tag, tag), re.S)
        if rx.search(body):
            body = rx.sub(new, body, count=1)
        else:
            body = body.rstrip() + f"{nl}\t\t{new}{nl}\t"
        self._put_body(item, body)

    def set_loc(self, item, x, y):
        self._compound(item, "Location", "X", "Y", x, y)

    def set_size(self, item, w, h):
        self._compound(item, "Size", "CX", "CY", w, h)

    def anchors(self, item, top, bottom, left, right,
                top_to_top, bottom_to_top, left_to_left=True, right_to_left=False):
        self.set(item, "AutoStretch", "true")
        self.set(item, "TopAnchorToTop", str(top_to_top).lower())
        self.set(item, "BottomAnchorToTop", str(bottom_to_top).lower())
        self.set(item, "LeftAnchorToLeft", str(left_to_left).lower())
        self.set(item, "RightAnchorToLeft", str(right_to_left).lower())
        self.set(item, "TopAnchorOffset", top)
        self.set(item, "BottomAnchorOffset", bottom)
        self.set(item, "LeftAnchorOffset", left)
        self.set(item, "RightAnchorOffset", right)

    def insert_before_item(self, item, snippet):
        m = re.search(r'<\w+\s+item\s*=\s*"%s"\s*>' % re.escape(item), self._masked())
        i = m.start()
        # back up to start of line
        ls = self.t.rfind("\n", 0, i) + 1
        self.t = self.t[:ls] + snippet + self.t[ls:]
        self.dirty = True

    def add_piece(self, screen, piece):
        b = self.body(screen)
        b = b.rstrip() + f"{self.nl}\t\t<Pieces>{piece}</Pieces>{self.nl}\t"
        self._put_body(screen, b)

    def save(self):
        if self.dirty:
            open(self.path, "wb").write(self.t.encode("latin-1"))


class Xml:
    """Cache of open XFiles for a builder."""

    def __init__(self, builder):
        self.b = builder
        self.files = {}

    def __call__(self, name):
        p = self.b.find(name)
        if p not in self.files:
            self.files[p] = XFile(p)
        return self.files[p]

    def save(self):
        for f in self.files.values():
            f.save()


def frames_xml(frames, nl):
    out = []
    for tex, x, y, w, h, dur in frames:
        out.append(
            f"\t\t<Frames>{nl}\t\t\t<Texture>{tex}</Texture>{nl}"
            f"\t\t\t<Location>{nl}\t\t\t\t<X>{x}</X>{nl}\t\t\t\t<Y>{y}</Y>{nl}\t\t\t</Location>{nl}"
            f"\t\t\t<Size>{nl}\t\t\t\t<CX>{w}</CX>{nl}\t\t\t\t<CY>{h}</CY>{nl}\t\t\t</Size>{nl}"
            f"\t\t\t<Hotspot>{nl}\t\t\t\t<X>0</X>{nl}\t\t\t\t<Y>0</Y>{nl}\t\t\t</Hotspot>{nl}"
            f"\t\t\t<Duration>{dur}</Duration>{nl}\t\t</Frames>")
    return nl.join(out)


def retarget(b, xml, name, frames):
    """Point animation `name` at new frames [(tex,x,y,w,h,duration_ms), ...]."""
    a = b.anims.get(name)
    if not a:
        return False
    xf = xml(a["file"])
    nl = xf.nl
    body = f"{nl}\t\t<Cycle>true</Cycle>{nl}{frames_xml(frames, nl)}{nl}\t"
    xf._put_body(name, body)
    b.anims[name]["frames"] = [dict(tex=t, x=x, y=y, w=w, h=h) for t, x, y, w, h, _ in frames]
    return True


def register_texture(b, xml, name, arr):
    """Create a new texture file in the skin and declare it in EQUI_Animations."""
    p = os.path.join(b.dst, name)
    if not theme.EXCLUDE_TEX.search(name):
        arr = theme.remap_rgba(arr)
    Image.fromarray(arr, "RGBA").save(p, format="TGA", rle=False, orientation=1)
    xf = xml("EQUI_Animations.xml")
    if f'TextureInfo item="{name}"' in xf.t:
        return
    nl = xf.nl
    m = re.search(r"<TextureInfo item=", xf._masked())
    snippet = (f'\t<TextureInfo item="{name}">{nl}\t\t<Size>{nl}\t\t\t<CX>{arr.shape[1]}</CX>{nl}'
               f'\t\t\t<CY>{arr.shape[0]}</CY>{nl}\t\t</Size>{nl}\t</TextureInfo>{nl}')
    ls = xf.t.rfind("\n", 0, m.start()) + 1
    xf.t = xf.t[:ls] + snippet + xf.t[ls:]
    xf.dirty = True


# ====================================================== frames + titles ===
OUT = (150, 72, 250)
IN = (54, 24, 98)

SIDES = ["TopLeft", "TopRight", "BottomLeft", "BottomRight", "LeftTop", "LeftBottom",
         "RightTop", "RightBottom", "Top", "Bottom", "Left", "Right"]


def side_of(name):
    core = name.replace("A_RoundedFrame", "").replace("WithTitle", "").replace("Tooltip", "")
    return core if core in SIDES else None


def depth_map(side, w, h):
    ys, xs = np.mgrid[0:h, 0:w]
    if side == "Top":
        return ys
    if side == "Bottom":
        return h - 1 - ys
    if side.startswith("Left"):
        return xs
    if side.startswith("Right"):
        return w - 1 - xs
    if side == "TopLeft":
        return np.minimum(xs, ys)
    if side == "TopRight":
        return np.minimum(w - 1 - xs, ys)
    if side == "BottomLeft":
        return np.minimum(xs, h - 1 - ys)
    if side == "BottomRight":
        return np.minimum(w - 1 - xs, h - 1 - ys)


def paint_rounded_frames(b):
    n = 0
    for name in list(b.anims):
        if not name.startswith("A_RoundedFrame") or "Trans" in name or "Title" in name.replace("WithTitle", ""):
            continue
        side = side_of(name)
        if not side:
            continue
        fr = b.anims[name]["frames"][0]
        if fr["w"] <= 0 or fr["h"] <= 0:
            continue
        at = b.atlas(fr["tex"])
        if at is None:
            continue
        x, y, w, h = fr["x"], fr["y"], fr["w"], fr["h"]
        orig_a = at.orig[y:y + h, x:x + w, 3]
        mask = orig_a > 0
        if not mask.any():
            continue
        d = depth_map(side, w, h)
        start = int(d[mask].min())
        reg = at.a[y:y + h, x:x + w].copy()
        for yy in range(h):
            for xx in range(w):
                dd = d[yy, xx]
                if mask[yy, xx]:
                    if dd == start:
                        reg[yy, xx] = B.rgba(OUT)
                    elif dd == start + 1:
                        reg[yy, xx] = B.rgba(IN)
                elif dd < start:
                    a = int(160 * ((dd + 1) / (start + 1)) ** 1.6)
                    reg[yy, xx] = B.rgba(B.NEON, a)
        if name.endswith("WithTitleLeftTop") or name.endswith("WithTitleRightTop"):
            # connect the side line to the title bar's top neon line
            col = start + 1 if name.endswith("LeftTop") else w - 2 - start
            if 0 <= col < w:
                reg[0, col] = B.rgba(OUT)
        at.a[y:y + h, x:x + w] = reg
        at.dirty = True
        n += 1
    # the 1px transparent strip above titled windows -> soft glow row
    for name in ("A_RoundedFrameWithTitleTopLeft", "A_RoundedFrameWithTitleTop",
                 "A_RoundedFrameWithTitleTopRight"):
        fr = b.anims.get(name, {}).get("frames", [None])[0]
        if fr and fr["w"] > 0:
            at = b.atlas(fr["tex"])
            at.a[fr["y"]:fr["y"] + fr["h"], fr["x"]:fr["x"] + fr["w"]] = B.rgba(B.NEON, 70)
            at.dirty = True
    print(f"  painted {n} rounded frame pieces (with outer glow)")


def title_band(w=256, h=16, top_line=True, seed=11):
    noise = B.periodic_noise(256, 1.7, seed)[:h, :w]
    noise2 = B.periodic_noise(256, 2.2, seed + 7)[:h, :w]
    t = np.linspace(0, 1, h)[:, None]
    top, bot = np.array([50, 22, 92], np.float32), np.array([15, 7, 29], np.float32)
    img = top * (1 - t[..., None]) + bot * t[..., None]
    img = np.repeat(img, w, axis=1)
    e1 = B.smoothstep(0.42, 0.85, noise)[..., None]
    e2 = B.smoothstep(0.55, 0.9, noise2)[..., None]
    img = img + np.array([30, 8, 46]) * e1 + np.array([30, 0, 22]) * e2
    rng = np.random.default_rng(seed)
    for _ in range(int(w * 0.08)):
        sx, sy = rng.integers(0, w), rng.integers(3, h - 3)
        img[sy, sx] += rng.uniform(30, 90)
    img[1:h - 2:2] *= 0.9                         # scanlines
    if top_line:
        img[0] = OUT
        img[1] = img[1] * 0.5 + np.array(B.NEON) * 0.25
    img[h - 2] = (96, 44, 176)
    img[h - 1] = B.NEON
    out = np.zeros((h, w, 4), np.uint8)
    out[..., :3] = np.clip(img, 0, 255).astype(np.uint8)
    out[..., 3] = 255
    return out


def right_cap(band, cw):
    cap = band[:, :cw].copy()
    h = cap.shape[0]
    for i in range(3):
        cap[5 + i, cw - 4 - i, :3] = (110, 52, 196)
        cap[h - 6 - i, cw - 4 - i, :3] = (110, 52, 196)
    return cap


TITLE_FRAMES, TITLE_STEP, TITLE_MS = 128, 2, 110     # 2px every 110ms -> ~18px/s drift


def _cap_frames(band, cw, n, step):
    """Left caps that always continue the scrolling middle seamlessly."""
    out = []
    for i in range(n):
        off = (i * step - cw) % 256
        cols = [(off + c) % 256 for c in range(cw)]
        cap = band[:, cols].copy()
        h = cap.shape[0]
        cap[4:h - 4, 2, :3] = B.HOT
        cap[4:h - 4, 3, :3] = (150, 40, 130)
        cap[h - 1, :, :3] = np.array([B.lerp(B.HOT, B.NEON, t) for t in np.linspace(0, 1, cw)])
        out.append(cap)
    return out


def paint_titles(b, xml):
    """Title bars whose nebula + stars slowly drift sideways (multi-frame anims).
    Frame 0 is a complete static title bar, so a client that doesn't animate
    template pieces still looks right."""
    T = "neon_titles.tga"
    tex = np.zeros((256, 512, 4), np.uint8)
    rounded = title_band(256, 16, True, 11)
    plain = title_band(256, 16, False, 23)
    tex[0:16] = np.concatenate([rounded, rounded], axis=1)
    tex[16:32] = np.concatenate([plain, plain], axis=1)
    n, st, ms = TITLE_FRAMES, TITLE_STEP, TITLE_MS
    caps = {}
    for key, band, cw, y0 in (("r", rounded, 14, 32), ("p", plain, 13, 96)):
        per_row = 512 // cw
        pos = []
        for i, cap in enumerate(_cap_frames(band, cw, n, st)):
            x, y = (i % per_row) * cw, y0 + (i // per_row) * 16
            tex[y:y + 16, x:x + cw] = cap
            pos.append((x, y))
        caps[key] = (cw, pos)
    tex[160:176, 0:14] = right_cap(rounded, 14)
    tex[160:176, 16:29] = right_cap(plain, 13)
    register_texture(b, xml, T, theme.grey_background(tex))
    retarget(b, xml, "A_RoundedFrameTitleMiddle", [(T, i * st, 0, 256, 16, ms) for i in range(n)])
    retarget(b, xml, "A_WindowTitleMiddle", [(T, i * st, 16, 256, 16, ms) for i in range(n)])
    cw, pos = caps["r"]
    retarget(b, xml, "A_RoundedFrameTitleLeft", [(T, x, y, cw, 16, ms) for x, y in pos])
    cw, pos = caps["p"]
    retarget(b, xml, "A_WindowTitleLeft", [(T, x, y, cw, 16, ms) for x, y in pos])
    retarget(b, xml, "A_RoundedFrameTitleRight", [(T, 0, 160, 14, 16, 1000)])
    retarget(b, xml, "A_WindowTitleRight", [(T, 16, 160, 13, 16, 1000)])
    print(f"  drifting nebula title bars ({n} frames, {st}px / {ms}ms)")


BG_TILE = 1024
BG_FILES = ("wnd_bg_light_rock.tga", "wnd_bg_dark_rock.tga", "wnd_bg_light_rock_inner.tga",
            "wnd_fg_dark_rock.tga", "wnd_bg_mid_rock.tga")


def bg_texture_info(xml):
    """Background tiles are painted at 512px now; declare the new size."""
    xf = xml("EQUI_Animations.xml")
    for fn in BG_FILES:
        rx = re.compile(r'(<TextureInfo item="%s">\s*<Size>\s*<CX>)\d+(</CX>\s*<CY>)\d+(</CY>)' % re.escape(fn))
        xf.t, k = rx.subn(r"\g<1>%d\g<2>%d\g<3>" % (BG_TILE, BG_TILE), xf.t)
        if k:
            xf.dirty = True
    print(f"  background tiles declared at {BG_TILE}px")


def pulse_borders(b, xml):
    """Breathing neon: window frame pieces cycle through brightness levels."""
    at = b.atlas("window_br_pieces.tga")
    src = at.a.astype(np.float32)
    levels = [0.80 + 0.30 * j / 7 for j in range(8)]
    tex = np.zeros((512, 1024, 4), np.uint8)
    for j, f in enumerate(levels):
        v = src.copy()
        v[..., :3] = np.clip(v[..., :3] * f, 0, 255)
        semi = v[..., 3] < 255
        v[..., 3] = np.where(semi, np.clip(v[..., 3] * f, 0, 255), v[..., 3])
        cx, cy = (j % 4) * 256, (j // 4) * 256
        tex[cy:cy + 256, cx:cx + 256] = v.astype(np.uint8)
    register_texture(b, xml, "neon_pulse.tga", tex)
    seq = [5, 6, 7, 6, 5, 4, 3, 2, 1, 0, 1, 2, 3, 4]   # starts ~1.0 = static look
    n = 0
    for name in list(b.anims):
        if not (name.startswith("A_RoundedFrame") or name.startswith("A_BorderFrame")):
            continue
        if "Trans" in name or "Tooltip" in name or "Title" in name.replace("WithTitle", ""):
            continue
        fr = b.anims[name]["frames"][0]
        if (fr["tex"] or "").lower() != "window_br_pieces.tga" or fr["w"] <= 0:
            continue
        frames = [("neon_pulse.tga", fr["x"] + (j % 4) * 256, fr["y"] + (j // 4) * 256, fr["w"], fr["h"], 260)
                  for j in seq]
        retarget(b, xml, name, frames)
        n += 1
    print(f"  breathing neon borders ({n} frame pieces, 3.6s cycle)")




# ================================================= slots, gems, hotbuttons ===
def frame_square(w, h, fill=None, border=None, bw=1.0, brackets=None, blen=5,
                 glow_c=None, glow_s=0.0, x_mark=None, label=None, label_c=None):
    k = 4
    W, H = w * k, h * k
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    inset = k  # 1px inset
    box = [inset, inset, W - inset - 1, H - inset - 1]
    if fill:
        d.rectangle(box, fill=fill)
    if glow_c and glow_s > 0:
        ring = Image.new("L", (W, H), 0)
        ImageDraw.Draw(ring).rectangle(box, outline=255, width=int(2 * k))
        g = B.glow(ring, glow_c, 3 * k, glow_s)
        im.alpha_composite(g)
        d = ImageDraw.Draw(im)
    if border:
        d.rectangle(box, outline=border, width=max(1, int(bw * k)))
    if brackets:
        L = blen * k
        lw = int(1.5 * k)
        x0, y0, x1, y1 = box
        for (cx, cy, sx, sy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
            d.line([(cx, cy), (cx + sx * L, cy)], fill=brackets, width=lw)
            d.line([(cx, cy), (cx, cy + sy * L)], fill=brackets, width=lw)
    if x_mark:
        p = 11 * k
        d.line([(p, p), (W - p, H - p)], fill=x_mark, width=int(1.5 * k))
        d.line([(p, H - p), (W - p, p)], fill=x_mark, width=int(1.5 * k))
    if label and FONT_BOLD:
        size = 8 * k if len(label) <= 4 else 7 * k
        f = ImageFont.truetype(FONT_BOLD, size)
        tw = d.textlength(label, font=f)
        tx, ty = (W - tw) / 2, (H - size) / 2 - k
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(lay).text((tx, ty), label, font=f, fill=label_c)
        im.alpha_composite(B.glow(lay.getchannel("A"), B.NEON, 2 * k, 0.8))
        im.alpha_composite(lay)
    return np.array(im.convert("RGBa").resize((w, h), Image.BOX).convert("RGBA"))


SLOT_LABELS = {
    "A_InvEar": "EAR", "A_InvNeck": "NECK", "A_InvHead": "HEAD", "A_InvFace": "FACE",
    "A_InvChest": "CHEST", "A_InvSecondary": "OFF", "A_InvAboutBody": "BACK",
    "A_InvArms": "ARMS", "A_InvShoulders": "SHLD", "A_InvWrist": "WRIST",
    "A_InvWaist": "WAIST", "A_InvRange": "RANGE", "A_InvHands": "HANDS",
    "A_InvRing": "RING", "A_InvLegs": "LEGS", "A_InvFeet": "FEET",
    "A_InvPrimary": "MAIN", "A_InvAmmo": "AMMO", "A_InvCharm": "CHARM",
    "A_InvPowerSource": "POWER",
}


def paint_slots(b):
    slot_fill = (9, 4, 16, 170)
    for nm, lab in SLOT_LABELS.items():
        q = b.rect(nm)
        if q and q[3] > 0:
            b.put_anim(nm, frame_square(q[3], q[4], fill=slot_fill, border=(58, 28, 104, 255),
                                        brackets=(150, 82, 250, 255), blen=5,
                                        label=lab, label_c=(176, 132, 255, 235)))
    # generic recessed item boxes (bags, bank, loot, trade...)
    for nm in ("A_RecessedBox", "A_RecessedBox_merge"):
        q = b.rect(nm)
        if q and q[3] > 0:
            b.put_anim(nm, frame_square(q[3], q[4], fill=slot_fill, border=(64, 30, 112, 255),
                                        brackets=(150, 82, 250, 255), blen=5))
    # spell gem frames (transparent centre)
    q = b.rect("A_SpellGemBackground")
    if q:
        b.put_anim("A_SpellGemBackground", frame_square(q[3], q[4], border=(110, 56, 200, 255),
                                                        brackets=(206, 150, 255, 255), blen=6,
                                                        glow_c=B.NEON, glow_s=0.5))
    q = b.rect("A_SpellGemHolder")
    if q:
        b.put_anim("A_SpellGemHolder", frame_square(q[3], q[4], border=(70, 34, 124, 255),
                                                    brackets=(130, 70, 230, 255), blen=5))
    # hotbuttons 1..12. The game draws EMPTY slots with the "Pressed" art (stock
    # Pressed is the dark recessed box), so Normal and Pressed both use the empty
    # spell gem frame: no fill, thin violet border, corner marks. Hover is violet.
    gem = dict(border=(70, 34, 124, 255), brackets=(130, 70, 230, 255), blen=5)
    hover = dict(fill=(30, 13, 56, 215), border=(160, 90, 255, 255), brackets=B.rgba(B.NEON_LT),
                 glow_c=B.NEON, glow_s=0.7)
    st = {
        "Normal": gem,
        "Pressed": gem,
        "Flyby": hover,
        "PressedFlyby": hover,
        "Disabled": dict(fill=(9, 5, 13, 225), border=(40, 32, 52, 255), x_mark=(170, 30, 70, 230)),
    }
    for i in range(1, 13):
        for s_, kw in st.items():
            nm = f"A_HotButton{i}{s_}"
            q = b.rect(nm)
            if q and q[3] > 0:
                b.put_anim(nm, frame_square(q[3], q[4], **kw))
    print("  neon slots, spell gems, hotbuttons")


def slider_fill(b):
    """Slider value bar (options, quantity window...): the stock green gradient,
    moved to the design violet with its shading kept (the theme re-colours it)."""
    q = b.rect("A_SliderBackground")
    if not q or q[3] == 0:
        return
    tex, x, y, w, h = q
    at = b.atlas(tex)
    if at is None:
        return
    tile = at.a[y:y + h, x:x + w].astype(np.float32) / 255.0
    hh, s, v = B.rgb_to_hsv(tile[..., :3])
    rgb = B.hsv_to_rgb(np.full_like(hh, 270 / 360.0), s, v)
    out = tile.copy()
    out[..., :3] = rgb
    if b.put_anim("A_SliderBackground", np.clip(out * 255 + 0.5, 0, 255).astype(np.uint8)):
        print("  slider bars: neon instead of stock green")


# ------------------------------------------------------------ toolbar icons
def _glyph(d, kind, k, W, col, lw):
    c = W / 2
    s = W / 26.0  # design grid = 26px

    def P(x, y):
        return (x * s, y * s)
    if kind == "Inventory":            # backpack
        d.rounded_rectangle([P(8, 9), P(18, 20)], radius=2 * s, outline=col, width=lw)
        d.line([P(8, 13), P(18, 13)], fill=col, width=lw)
        d.arc([P(10, 5.5), P(16, 11)], 180, 360, fill=col, width=lw)
        d.rectangle([P(12, 14.5), P(14, 16)], fill=col)
    elif kind == "PetInfo":            # paw
        d.ellipse([P(9.5, 13), P(16.5, 19)], fill=col)
        for (x, y) in ((8, 10.5), (11, 8), (15, 8), (18, 10.5)):
            d.ellipse([P(x - 1.6, y - 1.6), P(x + 1.6, y + 1.6)], fill=col)
    elif kind == "Options":            # gear
        r1, r2 = 4.2 * s, 6.4 * s
        pts = []
        for i in range(16):
            ang = i * math.pi / 8
            r = r2 if i % 2 == 0 else r1
            pts.append((c + r * math.cos(ang), c + r * math.sin(ang)))
        d.polygon(pts, outline=col, width=lw)
        d.ellipse([c - 2 * s, c - 2 * s, c + 2 * s, c + 2 * s], outline=col, width=lw)
    elif kind == "Hotbox":             # 2x2 grid
        for (x, y) in ((8, 8), (14, 8), (8, 14), (14, 14)):
            d.rounded_rectangle([P(x, y), P(x + 4.5, y + 4.5)], radius=s, outline=col, width=lw)
    elif kind == "Buff":               # 4-point sparkle
        pts = [P(13, 6), P(14.6, 11.4), P(20, 13), P(14.6, 14.6), P(13, 20), P(11.4, 14.6), P(6, 13), P(11.4, 11.4)]
        d.polygon(pts, fill=col)
    elif kind == "Actions":            # lightning bolt
        pts = [P(14.5, 5.5), P(8.5, 14), P(12.5, 14), P(11, 20.5), P(17.5, 11.5), P(13.5, 11.5)]
        d.polygon(pts, fill=col)
    elif kind == "CastSpell":          # open book
        d.line([P(13, 9), P(13, 19)], fill=col, width=lw)
        d.polygon([P(13, 9), P(7, 7.5), P(7, 17.5), P(13, 19)], outline=col, width=lw)
        d.polygon([P(13, 9), P(19, 7.5), P(19, 17.5), P(13, 19)], outline=col, width=lw)
    elif kind == "Friends":            # two people
        for (x, sc) in ((10, 1.0), (16, 0.85)):
            d.ellipse([P(x - 2.2 * sc, 7.5), P(x + 2.2 * sc, 7.5 + 4.4 * sc)], outline=col, width=lw)
            d.arc([P(x - 4 * sc, 13), P(x + 4 * sc, 21)], 180, 360, fill=col, width=lw)
    elif kind == "Help":
        if FONT_BOLD:
            f = ImageFont.truetype(FONT_BOLD, int(14 * s))
            tw = d.textlength("?", font=f)
            d.text((c - tw / 2, c - 9 * s), "?", font=f, fill=col)


def paint_toolbar(b):
    kinds = ["Inventory", "PetInfo", "Options", "Hotbox", "Buff", "Actions", "CastSpell", "Friends", "Help"]
    styles = {
        "Normal": ((20, 9, 38), (110, 56, 200), B.NEON_LT, 0.0),
        "Flyby": ((40, 18, 72), B.NEON_LT, B.WHITE, 0.8),
        "Pressed": ((118, 30, 168), B.HOT, B.WHITE, 0.6),
        "PressedFlyby": ((146, 40, 196), B.HOT_LT, B.WHITE, 0.9),
        "Disabled": ((16, 12, 22), (50, 40, 64), (74, 62, 94), 0.0),
    }
    n = 0
    for state in ("Normal", "Flyby", "Pressed", "PressedFlyby", "Disabled"):  # priority order
        fill, border, gcol, gl = styles[state]
        for kind in kinds:
            nm = f"A_{kind}Btn{state}"
            q = b.rect(nm)
            if not q or q[3] == 0:
                continue
            w, h = q[3], q[4]
            k = 4
            W = w * k
            im = Image.new("RGBA", (W, h * k), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            box = [k, k, W - k - 1, h * k - k - 1]
            if gl:
                m = Image.new("L", im.size, 0)
                ImageDraw.Draw(m).ellipse(box, outline=255, width=2 * k)
                im.alpha_composite(B.glow(m, border, 2 * k, gl))
                d = ImageDraw.Draw(im)
            d.ellipse(box, fill=B.rgba(fill), outline=B.rgba(border), width=int(1.4 * k))
            lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
            _glyph(ImageDraw.Draw(lay), kind, k, W, B.rgba(gcol), int(1.5 * k))
            if state != "Disabled":
                im.alpha_composite(B.glow(lay.getchannel("A"), B.NEON, 1.5 * k, 0.7))
            im.alpha_composite(lay)
            arr = np.array(im.convert("RGBa").resize((w, h), Image.BOX).convert("RGBA"))
            if b.put_anim(nm, arr):
                n += 1
    print(f"  painted {n} toolbar icon states")


# ============================================================ animation ===
def liquid_assets():
    """[(anim name, texture name, texture array, frames)] for the liquid bars:
    A_GaugeFill plus out-of-step copies A_NNLiquid1..4, each with its own
    texture (own bubbles, later start) and its own frame speed."""
    W, H = LIQUID_W, LIQUID_H
    TW, TH = 1024, 1024
    rows = TH // (H + 2)
    assert LIQUID_FRAMES <= (TW // W) * rows

    def pack(frames, name, k):
        tex = np.zeros((TH, TW, 4), np.uint8)
        fr = []
        for i, f in enumerate(frames):
            cx, cy = (i // rows) * W, (i % rows) * (H + 2)
            tex[cy:cy + H, cx:cx + W] = f
            fr.append((name, cx, cy, W, H, LIQUID_COPY_MS[k]))
        return tex, fr
    out = []
    for k in range(LIQUID_VARIANTS):
        anim = "A_GaugeFill" if k == 0 else f"A_NNLiquid{k}"
        name = LIQUID_TEX if k == 0 else LIQUID_TEX.replace(".tga", f"{k}.tga")
        tex, fr = pack(paint_liquid_frames(variant=k), name, k)
        out.append((anim, name, tex, fr))
    return out


def gauge_liquid(b, xml):
    """Multi-frame A_GaugeFill (+ out-of-step copies): slow-moving liquid in
    every bar the game tints (HP, mana, endurance, XP, casting...)."""
    if not b.rect("A_GaugeFill"):
        return
    assets = liquid_assets()
    xa = xml("EQUI_Animations.xml")
    extra = []
    for anim, name, tex, fr in assets:
        register_texture(b, xml, name, tex)
        if anim == "A_GaugeFill":
            retarget(b, xml, anim, fr)
        else:
            extra.append(f'\t<Ui2DAnimation item="{anim}">{xa.nl}\t\t<Cycle>true</Cycle>{xa.nl}'
                         + frames_xml(fr, xa.nl) + f"{xa.nl}\t</Ui2DAnimation>{xa.nl}")
    k = xa.t.rfind("</XML>")
    xa.t = xa.t[:k] + "".join(extra) + xa.t[k:]
    xa.dirty = True
    print(f"  liquid gauge bars ({LIQUID_FRAMES} frames, ~{LIQUID_FRAMES * LIQUID_COPY_MS[0] / 1000:.1f} s loop, "
          f"{len(assets)} out-of-step copies with their own bubbles)")


def desync_gauge_fills(folder):
    """Give the bars in each window different liquid copies (in document order:
    0, 1, 2, ... wrapping), so neighbouring bars never ripple in step."""
    n_total = 0
    for f in sorted(os.listdir(folder)):
        if not (f.startswith("EQUI_") and f.lower().endswith(".xml")):
            continue
        p = os.path.join(folder, f)
        t = open(p, "rb").read().decode("latin-1")
        if "<Fill>A_GaugeFill</Fill>" not in t:
            continue
        i = 0

        def fix(m):
            nonlocal i, n_total
            body = m.group(2)
            if "<Fill>A_GaugeFill</Fill>" not in body:
                return m.group(0)
            k = i % LIQUID_VARIANTS
            i += 1
            if k:
                body = body.replace("<Fill>A_GaugeFill</Fill>", f"<Fill>A_NNLiquid{k}</Fill>", 1)
                n_total += 1
            return m.group(1) + body + m.group(3)
        t2 = re.sub(r'(<Gauge\s+item\s*=\s*"[^"]+"\s*>)(.*?)(</Gauge>)', fix, t, flags=re.S)
        if t2 != t:
            open(p, "wb").write(t2.encode("latin-1"))
    return n_total


LIQUID_W, LIQUID_H = 256, 32     # painted large: the game stretches gauge art pixel-for-pixel
LIQUID_FRAMES = 96                # one loop: 9.6 s at 100 ms per frame
LIQUID_CYCLES = 2                 # liquid flow cycles per loop (one every ~4.8 s)
LIQUID_COPY_MS = (100, 104, 108, 112, 116)   # ms per frame for each copy: bars drift apart
LIQUID_VARIANTS = len(LIQUID_COPY_MS)        # A_GaugeFill + A_NNLiquid1..4
LIQUID_TEX = "neon_liquid.tga"
LIQUID_WAVE = 1.4                 # surface wave height
LIQUID_LINE = 0.85                # brightness of the surface line
LIQUID_ABOVE = 0.70               # brightness of the glassy strip above the surface
BUBBLES = (5, 8)                  # bubbles per copy (random in this range, random spots)
BUBBLE_RISE = (6.0, 8.0)          # seconds for one bubble to rise (random per bubble)
BUBBLE_SIZE, BUBBLE_BRIGHT = 1.05, 1.55
BUBBLE_RIM, BUBBLE_EDGE = 0.45, 0.16   # rim strength; faint dark edge outside it for contrast


def paint_liquid_frames(variant=0, w=LIQUID_W, h=LIQUID_H, nfr=LIQUID_FRAMES):
    """Frames of a liquid gauge fill (white/grey: the game tints it per bar).
    A sloshing surface line near the top, swirling currents that bend as they
    drift, soft caustic light inside, deeper colour toward the bottom.
    Everything is smooth (the game scales gauge art without filtering), every
    pattern repeats every w pixels and every time term makes whole cycles per
    loop, so the animation is seamless. `variant` is the out-of-step copy:
    its liquid starts later in the loop and it has its own bubbles."""
    u = (np.arange(w)[None, :] / w).astype(np.float32)         # 0..1 along the bar (wraps)
    v = ((np.arange(h)[:, None] + 0.5) / h).astype(np.float32)  # 0 top .. 1 bottom
    tau = 2 * np.pi
    cycles = LIQUID_CYCLES                                                  # liquid cycles per loop
    rng = np.random.default_rng(11 if variant == 0 else 11 + 97 * variant)   # own bubbles per copy
    off = round(variant * nfr / LIQUID_VARIANTS)                            # liquid starts later per copy
    # random count and spots (with a minimum gap), each bubble rising over its own
    # time and then resting unseen until its next turn
    lo, hi = BUBBLES
    nb = int(rng.integers(lo, hi + 1))
    loop_s = nfr * LIQUID_COPY_MS[variant] / 1000
    spots = []
    for _ in range(400):
        if len(spots) == nb:
            break
        c = rng.uniform(0, 1)
        if all(min(abs(c - q), 1 - abs(c - q)) > 0.55 / nb for q in spots):
            spots.append(c)
    bubbles = [(u0, rng.uniform(0, 1), rng.uniform(3.4, 5.2), rng.uniform(0.006, 0.016),
                rng.uniform(0.40, 0.55), rng.uniform(*BUBBLE_RISE) / loop_s) for u0 in spots]
    px = np.arange(w)[None, :].astype(np.float32)
    py = np.arange(h)[:, None].astype(np.float32) + 0.5
    frames = []
    for i in range(nfr):
        t_b = i / nfr                                    # bubble clock
        t = ((i + off) % nfr) / nfr * cycles             # liquid clock (shifted per copy)
        # surface: two waves running opposite ways -> a gentle slosh
        surf = 0.21 + LIQUID_WAVE * (0.045 * np.sin(tau * (2 * u - t)) + 0.025 * np.sin(tau * (3 * u + t) + 1.7))
        depth = np.clip((v - surf) / (1 - surf), 0, 1)
        dv = v - surf
        above = np.clip(0.5 - dv / 0.09, 0, 1)                   # soft edge, no stair steps
        above = above * above * (3 - 2 * above)
        # liquid body: bright under the surface, deeper toward the bottom
        lum = 0.97 - 0.45 * depth ** 1.25
        # swirling currents: a warped coordinate makes the bands bend and roll
        wu = u + 0.06 * np.sin(tau * (u - t) + 2.6 * v) + 0.03 * np.sin(tau * (2 * u + t) + 4.0 * v)
        flow = 0.6 * np.sin(tau * (2 * wu - t) + 3.0 * v) + 0.4 * np.sin(tau * (3 * wu - 2 * t) - 2.2 * v + 1.1)
        lum = lum * (1 + 0.15 * flow * (0.35 + 0.65 * depth))
        # caustics: soft bright patches where two warped waves overlap
        c = np.sin(tau * (4 * wu - 2 * t) + 5.0 * v) * np.sin(tau * (3 * wu + t) - 3.0 * v + 0.6)
        lum = lum + (1 - lum) * 0.30 * np.clip(c, 0, 1) ** 3 * (0.3 + 0.7 * depth)
        # bubbles rise from the bottom to just under the surface, swaying, fading in and out
        b_size, b_bright = BUBBLE_SIZE, BUBBLE_BRIGHT
        b_rim, b_edge = BUBBLE_RIM, BUBBLE_EDGE
        for u0, ph, ry, sway, br, dur in bubbles:
            ry, br = ry * b_size, br * b_bright
            rel = (t_b - ph) % 1.0                           # rises over part of the loop, then rests
            if rel >= dur:
                continue
            prog = rel / dur
            fade = np.sin(np.pi * prog) ** 1.5
            bu = (u0 + sway * np.sin(tau * (2 * t_b + ph))) % 1.0
            by = (0.90 - prog * 0.58) * h
            rx = ry * 0.6                                   # the game squashes bars vertically
            dx = (px - bu * w + w / 2) % w - w / 2
            d = np.sqrt((dx / rx) ** 2 + ((py - by) / ry) ** 2)
            disc = np.exp(-(d / 0.9) ** 2)                  # soft round body
            ring = np.exp(-((d - 0.8) / 0.35) ** 2)          # faint rim
            hi = np.exp(-(((dx + 0.3 * rx) / (0.45 * rx)) ** 2 + ((py - by + 0.3 * ry) / (0.45 * ry)) ** 2))
            if b_edge:                                       # faint dark edge: makes them pop
                lum = lum * (1 - b_edge * fade * np.exp(-((d - 1.25) / 0.25) ** 2))
            lum = lum + (1 - lum) * min(br, 0.95) * fade * (0.55 * disc + b_rim * ring + 0.45 * hi)
        # above the surface: glassy, a little dimmer (blended, not cut)
        lum = lum * (1 - above) + (LIQUID_ABOVE + 0.08 * (v / np.maximum(surf, 1e-3))) * above
        # the surface line itself, with a soft glow just beneath it
        lum = lum + (1 - lum) * (LIQUID_LINE * np.exp(-(dv / 0.055) ** 2) + 0.22 * np.exp(-((dv - 0.10) / 0.08) ** 2))
        # faint light along the bottom of the tube
        lum = lum + 0.08 * np.exp(-((v - 0.97) / 0.045) ** 2)
        f = np.zeros((h, w, 4), np.uint8)
        f[..., :3] = np.clip(lum * 255, 0, 255)[..., None].astype(np.uint8)
        f[..., 3] = 255
        frames.append(f)
    return frames


# ============================================================== cursors ===
def write_cur(path, rgba, hot):
    h, w = rgba.shape[:2]
    bgra = rgba[::-1, :, [2, 1, 0, 3]].tobytes()
    mask_rows = []
    for row in rgba[::-1]:
        bits = 0
        for x in range(w):
            if row[x, 3] == 0:
                bits |= 1 << (31 - x)
        mask_rows.append(struct.pack(">I", bits))
    mask = b"".join(mask_rows)
    bih = struct.pack("<IiiHHIIiiII", 40, w, h * 2, 1, 32, 0, len(bgra) + len(mask), 0, 0, 0, 0)
    img = bih + bgra + mask
    hdr = struct.pack("<HHH", 0, 2, 1) + struct.pack("<BBBBHHII", w, h, 0, 0, hot[0], hot[1], len(img), 22)
    open(path, "wb").write(hdr + img)


def _cursor(draw_fn, glow_col=B.NEON):
    k = 4
    im = Image.new("RGBA", (32 * k, 32 * k), (0, 0, 0, 0))
    shape = Image.new("RGBA", im.size, (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(shape), k)
    im.alpha_composite(B.glow(shape.getchannel("A"), glow_col, 2.2 * k, 0.9))
    im.alpha_composite(shape)
    arr = np.array(im.convert("RGBa").resize((32, 32), Image.BOX).convert("RGBA"))
    arr[arr[..., 3] < 8] = 0
    return arr


ARROW = [(1, 1), (1, 21), (6, 16.5), (9.6, 24.5), (12.6, 23.2), (9.2, 15.4), (15.5, 15.4)]


def _arrow(d, k, fill, outline):
    pts = [(x * k, y * k) for x, y in ARROW]
    d.polygon(pts, fill=fill)
    d.line(pts + [pts[0]], fill=outline, width=int(1.3 * k), joint="curve")


def _sword(d, k, ox, oy, col, dark):
    def P(x, y):
        return ((ox + x) * k, (oy + y) * k)
    d.line([P(0, 12), P(11, 1)], fill=dark, width=int(3.4 * k))
    d.line([P(0, 12), P(11, 1)], fill=col, width=int(1.7 * k))
    d.line([P(1.5, 6.5), P(5.5, 10.5)], fill=col, width=int(1.7 * k))  # guard
    d.line([P(-1.5, 13.5), P(1.2, 10.8)], fill=col, width=int(2.2 * k))  # grip


def _double_arrow(d, k, p0, p1, fill, outline):
    (x0, y0), (x1, y1) = p0, p1
    ang = math.atan2(y1 - y0, x1 - x0)
    L = 4.2
    def head(xt, yt, a):
        l = (xt - L * math.cos(a - 0.6), yt - L * math.sin(a - 0.6))
        r = (xt - L * math.cos(a + 0.6), yt - L * math.sin(a + 0.6))
        return [(xt * k, yt * k), (l[0] * k, l[1] * k), (r[0] * k, r[1] * k)]
    for wdt, col in ((3.6, outline), (1.6, fill)):
        d.line([(x0 * k, y0 * k), (x1 * k, y1 * k)], fill=col, width=int(wdt * k))
    for (xt, yt, a) in ((x1, y1, ang), (x0, y0, ang + math.pi)):
        hp = head(xt, yt, a)
        d.polygon(hp, fill=fill, outline=outline)


def make_cursors(b):
    DARK = (14, 5, 28, 255)
    specs = {
        "arrow": ((1, 1), lambda d, k: _arrow(d, k, (30, 11, 56, 255), B.rgba(B.NEON_LT))),
        "attack": ((1, 1), lambda d, k: (_arrow(d, k, (120, 18, 92, 255), B.rgba(B.HOT_LT)),
                                         _sword(d, k, 16, 16, B.rgba(B.HOT_LT), DARK))),
        "attacktoofar": ((1, 1), lambda d, k: (_arrow(d, k, (40, 34, 52, 255), (130, 118, 150, 255)),
                                               _sword(d, k, 16, 16, (130, 118, 150, 255), DARK))),
        "ew": ((10, 4), lambda d, k: _double_arrow(d, k, (1.5, 4), (18.5, 4), B.rgba(B.NEON_LT), DARK)),
        "ns": ((4, 10), lambda d, k: _double_arrow(d, k, (4, 1.5), (4, 18.5), B.rgba(B.NEON_LT), DARK)),
        "nesw": ((7, 7), lambda d, k: _double_arrow(d, k, (1.5, 12.5), (12.5, 1.5), B.rgba(B.NEON_LT), DARK)),
        "nwse": ((7, 7), lambda d, k: _double_arrow(d, k, (1.5, 1.5), (12.5, 12.5), B.rgba(B.NEON_LT), DARK)),
        "move": ((10, 10), lambda d, k: (_double_arrow(d, k, (1.5, 10), (18.5, 10), B.rgba(B.NEON_LT), DARK),
                                         _double_arrow(d, k, (10, 1.5), (10, 18.5), B.rgba(B.NEON_LT), DARK))),
    }

    def ibeam(d, k):
        for wdt, col in ((3.2, DARK), (1.4, B.rgba(B.NEON_LT))):
            d.line([(4 * k, 1 * k), (4 * k, 19 * k)], fill=col, width=int(wdt * k))
            d.line([(1 * k, 1 * k), (7 * k, 1 * k)], fill=col, width=int(wdt * k))
            d.line([(1 * k, 19 * k), (7 * k, 19 * k)], fill=col, width=int(wdt * k))
    specs["ibeam"] = ((4, 10), ibeam)
    for name, (hot, fn) in specs.items():
        arr = theme.remap_rgba(_cursor(fn, B.HOT if name == "attack" else B.NEON))
        write_cur(os.path.join(b.dst, name + ".cur"), arr, hot)
    # keep a preview sheet for humans
    print(f"  wrote {len(specs)} neon cursors")


# ========================================================== target ring ===
CON_COLORS = {
    "Trivial": (214, 196, 255), "VeryEasy": (40, 255, 150), "Easy": (40, 200, 255),
    "FairlyEasy": (80, 120, 255), "FairMatch": (255, 255, 255), "Difficult": (255, 214, 40),
    "Deadly": (255, 34, 84),
}
# One plasma texture flowing slowly inward. (Swapping animation frames made the
# ring look like it was flickering - the game doesn't blend between frames.)
RING_SETTINGS = {"FrameCount": 0, "Duration": 0, "TextureScale": 0.35,
                 "TextureSpeed": 0.0012, "Alpha": 255}


def ring_frame(k, n):
    """RGBA plasma: bright neon filaments + inward pulse bands, dark rim for
    contrast on bright ground (alpha-blend mode)."""
    N = 256
    a1, a2 = B.periodic_noise(N, 1.9, 101), B.periodic_noise(N, 1.9, 303)
    c1, c2 = B.periodic_noise(N, 1.5, 202), B.periodic_noise(N, 1.5, 404)
    t = 2 * np.pi * k / n
    a = a1 * np.cos(t) + a2 * np.sin(t)
    c = c1 * np.cos(t) + c2 * np.sin(t)
    a = (a - a.min()) / (a.max() - a.min())
    c = (c - c.min()) / (c.max() - c.min())
    ridge = (1 - np.abs(2 * a - 1)) ** 7
    ridge2 = (1 - np.abs(2 * c - 1)) ** 12
    v = np.arange(N)[:, None] / N
    bands = np.clip(np.cos(2 * np.pi * (v * 4 + k / n)) * 0.5 + 0.5, 0, 1) ** 6
    I = np.clip(0.18 + 0.95 * ridge + 0.6 * ridge2 + 0.45 * bands, 0, 1)
    rgb = np.clip(0.03 + 1.05 * I ** 1.35, 0, 1)           # dark smoky body, bright filaments
    alpha = np.clip(0.58 + 0.42 * I, 0, 1)
    out = np.zeros((N, N, 4), np.uint8)
    out[..., :3] = (rgb[..., None] * 255).astype(np.uint8)
    out[..., 3] = (alpha * 255).astype(np.uint8)
    return out


def target_ring(b):
    p = os.path.join(b.dst, "TargetIndicator.ini")
    if os.path.exists(p):
        t = open(p, "rb").read().decode("latin-1")
        nl = "\r\n" if "\r\n" in t else "\n"
        out, sec = [], None
        for line in t.split(nl):
            m = re.match(r"\[(.*)\]", line.strip())
            if m:
                sec = m[1]
            elif "=" in line and not line.startswith(("\t", " ")):
                k = line.split("=", 1)[0].strip()
                if sec == "TargetIndicator" and k == "Additive":
                    line = "Additive=0"                     # alpha blend: visible on bright ground
                elif sec in CON_COLORS:
                    idx = {"Red": 0, "Green": 1, "Blue": 2}.get(k)
                    if idx is not None:
                        line = f"{k}={CON_COLORS[sec][idx]}"
                    elif k in RING_SETTINGS:
                        line = f"{k}={RING_SETTINGS[k]}"
            out.append(line)
        open(p, "wb").write(nl.join(out).encode("latin-1"))
    tp = b.find("TargetIndicator.tga") or os.path.join(b.dst, "TargetIndicator.tga")
    Image.fromarray(ring_frame(0, 1), "RGBA").save(tp, format="TGA", rle=False, orientation=1)
    print("  target ring: alpha-blended plasma, slow smooth inward flow, neon con colors")


# =========================================================== bag bars ===
INV_S = 36
INV_W = 4 * 2 + 11 * (INV_S + 5) + INV_S + 4 + 115 + 10 + 8   # tab area + right column + frame


STOCK_INV_W = 504                       # stock inventory window width
TAB_W = INV_W - 10 - 115                # our tab area (window frame + right column)
STOCK_TAB_W = STOCK_INV_W - 10 - 115


def _shift_piece(xf, item, dx):
    """Move a piece right by dx, whatever way it is positioned."""
    body = xf.body(item)
    if "<AutoStretch>true" in body:
        l2l = re.search(r"<LeftAnchorToLeft>(\w+)", body)
        r2l = re.search(r"<RightAnchorToLeft>(\w+)", body)
        l2l = (l2l[1] if l2l else "true") == "true"
        r2l = (r2l[1] if r2l else "false") == "true"
        lo = int((re.search(r"<LeftAnchorOffset>(-?\d+)", body) or [0, 0])[1])
        ro = int((re.search(r"<RightAnchorOffset>(-?\d+)", body) or [0, 0])[1])
        # Offsets measured from the right edge already moved right by 2*dx when the
        # window widened, so they get +dx to land at stock + dx (centred).
        xf.set(item, "LeftAnchorOffset", lo + dx)
        xf.set(item, "RightAnchorOffset", ro + dx)
        return True
    m = re.search(r"<Location>\s*<X>(-?\d+)</X>\s*<Y>(-?\d+)</Y>", body)
    if m:
        xf.set_loc(item, int(m[1]) + dx, int(m[2]))
        return True
    return False


def center_inventory_tabs(b, xml):
    """Our window is wider than stock (for the bag columns); move the contents
    of the stock tabs over so they sit centred instead of hugging the left."""
    xf = xml("EQUI_InventoryWindow.xml")
    dx = (TAB_W - STOCK_TAB_W) // 2
    n = 0
    for page in ("IW_InvPage", "IW_PetInvPage", "IW_LoadoutPage"):
        if not xf.has(page):
            continue
        for p in re.findall(r"<Pieces>([^<]*)</Pieces>", xf.body(page)):
            item = p.split(":")[-1]
            if item.startswith("NN_") or not xf.has(item):
                continue
            n += _shift_piece(xf, item, dx)
    print(f"  inventory: Equipment / Pet / Loadout tabs centered ({n} pieces moved {dx}px)")


def bag_bar_inventory(b, xml):
    """Inventory layout: coins move to the right column; the stock bag tile is
    collapsed to 0x0 (the client still needs those InvSlot23-34 controls) because
    every bag now sits on top of its column in the Bags tab."""
    xf = xml("EQUI_InventoryWindow.xml")
    xf.set_size("InventoryWindow", INV_W, 495)     # wide enough for 12 bag columns
    xf.set("IW_Subwindows", "BottomAnchorOffset", 4)
    xf.set_size("InvSlot23", 0, 0)                  # template size for all 12
    tl = "IW_Slots"
    for tag in ("AutoStretch", "TopAnchorToTop", "BottomAnchorToTop", "LeftAnchorToLeft",
                "RightAnchorToLeft", "TopAnchorOffset", "BottomAnchorOffset",
                "LeftAnchorOffset", "RightAnchorOffset"):
        xf.remove(tl, tag)
    xf.set_loc(tl, 0, 0)
    xf.set_size(tl, 0, 0)
    for i in range(4):
        xf.anchors(f"IW_Money{i}", top=138 + i * 24, bottom=160 + i * 24, left=113, right=2,
                   top_to_top=True, bottom_to_top=True, left_to_left=False, right_to_left=False)
    print("  inventory: coins in right column, bottom bag bar removed (bags are in the Bags tab)")


BANK_S, BANK_PITCH, BANK_X0, BANK_COLS_Y = 36, 41, 6, 24
BANK_W = BANK_X0 * 2 + 23 * BANK_PITCH + BANK_S + 4 + 12
BANK_H = BANK_COLS_Y + (BANK_S + 1 + 11 + 3) + 10 * (BANK_S + 1) + 4 + 6 + 28 + 22 + 6 + 23


def bank_controls(xf, p, client_w, y1):
    """Bank control strip, two rows:
         [coins x4][Change] ........................................ [Auto-Bank]
         [Shrouds][Find Item][Dragon's Hoard][Tradeskill Depot] ....... [ Done ]
    p = control prefix ("BW" classic bank, "BIGB" big bank). Returns row-2 y."""
    right = client_w - 6
    y2 = y1 + 28
    for k in range(4):
        it = f"{p}_Money{k}"
        if xf.has(it):
            xf.set_loc(it, 6 + k * 96, y1)
            xf.set_size(it, 92, 24)
            # amount sits right after its own coin (stock: right-aligned, which put
            # it next to the following coin)
            xf.set(it, "TextAlignCenter", "false")
            xf.set(it, "TextAlignRight", "false")
            xf.set(it, "TextOffsetX", 24)
    row2 = ((f"{p}_AltStorageButton", 100), (f"{p}_FindItemButton", 100),
            (f"{p}_DragonHoard", 130), (f"{p}_TradeskillDepot", 140))
    row2_end = 6 + sum(w for _, w in row2) + 6 * (len(row2) - 1)   # Tradeskill Depot's right edge
    coins_end = 6 + 3 * 96 + 92
    change_x = coins_end + 6                            # Change ends flush with Tradeskill Depot
    for it, x, w in ((f"{p}_ChangeButton", change_x, row2_end - change_x), (f"{p}_AutoButton", right - 100, 100)):
        if xf.has(it):
            xf.set_loc(it, x, y1 + 1)
            xf.set_size(it, w, 22)
    x = 6                                               # left group
    for it, w in row2:
        if xf.has(it):
            xf.set_loc(it, x, y2)
            xf.set_size(it, w, 22)
        x += w + 6
    if xf.has(f"{p}_DoneButton"):                       # Done alone on the right, under Auto-Bank
        xf.set_loc(f"{p}_DoneButton", right - 100, y2)
        xf.set_size(f"{p}_DoneButton", 100, 22)
    return y2


def bag_bar_bank(b, xml):
    """Single-screen bank: bag bar + slot grid (added by horder_banks),
    banker name on top, coins + buttons in a strip along the bottom. The stock
    bank-bag slots and the (non-existent in EQL) shared bank are kept but 0x0."""
    xf = xml("EQUI_BigBankWnd.xml")
    xf.set_size("BigBankWnd", BANK_W, BANK_H)
    xf.set_loc("BIGB_BankerName", 0, 2)
    xf.set_size("BIGB_BankerName", BANK_W - 14, 20)
    hidden = (["BIGB_SharedBankLabel", "BIGB_SharedMoney0"] + [f"BIGB_SharedBankSlot{j}" for j in range(6)]
              + [f"BIGB_BankSlot{i}" for i in range(24)])
    for it in hidden:
        if xf.has(it):
            xf.set_loc(it, 0, 0)
            xf.set_size(it, 0, 0)
    bank_controls(xf, "BIGB", BANK_W - 10, BANK_COLS_Y + col_height(BANK_S) + 6)
    print(f"  bank: single screen {BANK_W}x{BANK_H} (no shared bank in EQL)")


# ============================================================ compass ===
# compass sizes. The stock window is 98 wide with a 5 px frame; the strip art is
# 180 px for the full circle and the centre-tick overlay 98 px. Min/Max sizes
# count the INSIDE of a window (frame excluded): tested, a 102 max with a 7 px
# frame let the window grow to 116. So these stay the same whatever the frame.
# The width is fixed (min = max, which also overrides a width saved from before):
# labels can't measure their text, so a glued 'X: 12  Y: 34' row only lines up
# at one width. Only the height changes (rows can be hidden with the toggles).
COMPASS_IN_W = 180        # the whole strip art; also fits the widest zones' locations
COMPASS_STRIP_H = 24
COMPASS_ROWS = (12, 13, 12, 16)   # location, zone, Norrath time, local time (bigger text)
COMPASS_IN_H = COMPASS_STRIP_H + 1 + sum(COMPASS_ROWS)
COMPASS_START_H = COMPASS_STRIP_H + 1 + COMPASS_ROWS[3]   # default: the strip + the local time only


def compass_readout(b, xml):
    """Compass with (top to bottom) the live location (X / Y / Z), the zone name,
    Norrath time and local time (in bigger text). Each row has a right-click toggle (the rows below move up), the
    height can be dragged down to fit, and it can be dragged from anywhere."""
    xf = xml("EQUI_CompassWindow.xml")
    nl = xf.nl
    pfx = "NN"
    zone_c, cap_c, time_c = (226, 206, 255), (226, 206, 255), (236, 228, 255)
    loc_c = {"X": (150, 200, 255), "Y": (255, 150, 236), "Z": (190, 160, 255)}
    W = COMPASS_IN_W

    def label(item, eq, text, left, right, align, color, h=12, font=1):
        al = {"L": "AlignLeft", "C": "AlignCenter", "R": "AlignRight"}[align]
        eqt = f"\t\t<EQType>{eq}</EQType>{nl}" if eq else ""
        return (f'\t<Label item = "{item}">{nl}\t\t<ScreenID>{item}</ScreenID>{nl}{eqt}'
                f'\t\t<Font>{font}</Font>{nl}\t\t<RelativePosition>true</RelativePosition>{nl}'
                f'\t\t<Location>{nl}\t\t\t<X>{left}</X>{nl}\t\t\t<Y>0</Y>{nl}\t\t</Location>{nl}'
                f'\t\t<Size>{nl}\t\t\t<CX>{right - left}</CX>{nl}\t\t\t<CY>{h}</CY>{nl}\t\t</Size>{nl}'
                f'\t\t<Text>{text}</Text>{nl}'
                f'\t\t<TextColor>{nl}\t\t\t<R>{color[0]}</R>{nl}\t\t\t<G>{color[1]}</G>{nl}\t\t\t<B>{color[2]}</B>{nl}'
                f'\t\t</TextColor>{nl}\t\t<NoWrap>true</NoWrap>{nl}\t\t<{al}>true</{al}>{nl}'
                f'\t\t<AlignVCenter>true</AlignVCenter>{nl}'
                f'\t\t<FontShadow>true</FontShadow>{nl}\t</Label>{nl}')

    def row(item, h, pieces):            # one row of the info box (hidden as a whole by its toggle)
        return (f'\t<Screen item = "{item}">{nl}\t\t<ScreenID>{item}</ScreenID>{nl}'
                f'\t\t<RelativePosition>true</RelativePosition>{nl}'
                f'\t\t<Location>{nl}\t\t\t<X>0</X>{nl}\t\t\t<Y>0</Y>{nl}\t\t</Location>{nl}'
                f'\t\t<Size>{nl}\t\t\t<CX>{W}</CX>{nl}\t\t\t<CY>{h}</CY>{nl}\t\t</Size>{nl}'
                f'\t\t<Style_Transparent>true</Style_Transparent>{nl}\t\t<Style_Border>false</Style_Border>{nl}'
                f'\t\t<Style_TransparentControl>true</Style_TransparentControl>{nl}'
                + "".join(f"\t\t<Pieces>{p}</Pieces>{nl}" for p in pieces) + f"\t</Screen>{nl}")

    def box(kind, item, top, bottom, inner):
        return (f'\t<{kind} item = "{item}">{nl}\t\t<ScreenID>{item}</ScreenID>{nl}'
                f'\t\t<RelativePosition>true</RelativePosition>{nl}'
                f'\t\t<Location>{nl}\t\t\t<X>0</X>{nl}\t\t\t<Y>{top}</Y>{nl}\t\t</Location>{nl}'
                f'\t\t<Size>{nl}\t\t\t<CX>{W}</CX>{nl}\t\t\t<CY>{bottom - top}</CY>{nl}\t\t</Size>{nl}'
                f'\t\t<Style_Transparent>true</Style_Transparent>{nl}{inner}\t</{kind}>{nl}')

    rows = {k: f"{pfx}_Cmp{k}" for k in ("Loc", "Zone", "Norrath", "Local")}     # top to bottom
    defs = label(f"{pfx}_ZoneLabel", 1020, "", 0, W, "C", zone_c, 13)
    # location: 'X: -1234  Y: -567  Z: 12' - each number glued one space after its
    # caption, in a slot that fits the widest zones (6 / 6 / 5 characters), the
    # whole run centred
    CAP, GAP, slots = 11, 6, (("X", 1021, 30), ("Y", 1022, 30), ("Z", 1023, 25))
    x = (W - sum(CAP + s for _, _, s in slots) - GAP * (len(slots) - 1)) // 2
    loc = []
    for axis, eq, slot in slots:
        colr = loc_c[axis]
        defs += label(f"{pfx}_Loc{axis}Cap", None, f"{axis}:", x, x + CAP, "L", cap_c)
        defs += label(f"{pfx}_Loc{axis}", eq, "", x + CAP, x + CAP + slot, "L", colr)
        loc += [f"{pfx}_Loc{axis}Cap", f"{pfx}_Loc{axis}"]
        x += CAP + slot + GAP
    # times: no captions, one full-width label each, centred like the zone name
    # (the local time is the big one)
    times = {}
    for key, eq, h, font in (("Norrath", 1025, COMPASS_ROWS[2], 1), ("Local", 1024, COMPASS_ROWS[3], 3)):
        defs += label(f"{pfx}_{key}Time", eq, "", 0, W, "C", time_c, h, font)
        times[key] = [f"{pfx}_{key}Time"]
    defs += (row(rows["Loc"], COMPASS_ROWS[0], loc) + row(rows["Zone"], COMPASS_ROWS[1], [f"{pfx}_ZoneLabel"])
             + row(rows["Norrath"], COMPASS_ROWS[2], times["Norrath"]) + row(rows["Local"], COMPASS_ROWS[3], times["Local"]))
    defs += box("VerticalLayoutBox", f"{pfx}_CmpInfo", COMPASS_STRIP_H + 1, COMPASS_IN_H,
                f"\t\t<Style_Border>false</Style_Border>{nl}\t\t<Style_VScroll>false</Style_VScroll>{nl}"
                f"\t\t<Style_Dividers>false</Style_Dividers>{nl}\t\t<Style_TransparentControl>true</Style_TransparentControl>{nl}"
                f"\t\t<ResizeLast>false</ResizeLast>{nl}\t\t<Spacing>0</Spacing>{nl}"
                + "".join(f"\t\t<Pieces>Screen:{r}</Pieces>{nl}" for r in rows.values()))
    # on top of everything: grab the compass anywhere to move it
    defs += box("DragBox", f"{pfx}_CmpDrag", 0, COMPASS_IN_H, "")
    xf.insert_before_item("CompassWindow", defs)
    # the centre-tick overlay spans the strip, so the tick sits in the middle
    xf.anchors("CMPW_Overlay", 0, COMPASS_STRIP_H, 0, 0, True, True)
    # opens just tall enough for the strip and the local time (the default rows);
    # stock 5 px frame, skins grow it; drag it taller after turning rows on
    xf.set_size("CompassWindow", W + 10, COMPASS_START_H + 10)
    xf.set("CompassWindow", "Style_Sizable", "true")
    for tag, v in (("MinHSize", W), ("MaxHSize", W), ("MinVSize", COMPASS_STRIP_H), ("MaxVSize", COMPASS_IN_H)):
        xf.set("CompassWindow", tag, v)
    xf.add_piece("CompassWindow", f"VerticalLayoutBox:{pfx}_CmpInfo")
    xf.add_piece("CompassWindow", f"DragBox:{pfx}_CmpDrag")
    # default: only the local time shows; the others are one right-click away
    menus = "".join(f"\t\t<Menus>{nl}\t\t\t<ID>{i}</ID>{nl}\t\t\t<Pieces>{rows[k]}</Pieces>{nl}\t\t\t<Text>{t}</Text>{nl}"
                    f"\t\t\t<Default>{on}</Default>{nl}\t\t</Menus>{nl}"
                    for i, k, t, on in ((1, "Loc", "Show location", "false"), (2, "Zone", "Show zone name", "false"),
                                        (3, "Norrath", "Show Norrath time", "false"), (4, "Local", "Show local time", "true")))
    xf._put_body("CompassWindow", xf.body("CompassWindow").rstrip() + nl + menus + "\t")
    print(f"  compass: zone, X / Y / Z, local + Norrath time (toggles), {W} wide, height adjustable, drag anywhere")


# ============================================================= layout ===
PET_W = 280                    # pet window width (stock 140 is cramped)


def pet_window_width(b, xml):
    n = 0
    for f in sorted(os.listdir(b.dst)):
        if re.fullmatch(r"EQUI_PetInfoWindow\d*\.xml", f):
            xf = xml(f)
            if xf.has("PetInfoWindow"):
                sz = re.search(r"<Size>\s*<CX>(\d+)</CX>\s*<CY>(\d+)</CY>", xf._masked()[slice(*xf.span("PetInfoWindow"))])
                xf.set_size("PetInfoWindow", PET_W, int(sz.group(2)))
                n += 1
    print(f"  pet window: {PET_W}px wide by default ({n} layouts)")


RES = {"default720.ini": (1280, 720), "default1080.ini": (1920, 1080),
       "default1440.ini": (2560, 1440), "default4k.ini": (3840, 2160)}


def hud_plan(sw, sh, inv_w=INV_W, bank_w=None, bigbank_w=BANK_W):
    """Window placements in pixels: name -> (xref, yref, x, y, w, h, show)."""
    hb_w, hb_h = 525, 52
    pw, ph = 336, 193
    gap = 8
    p = {}
    p["HotButtonWnd"] = ("center", "bottom", 0, gap, hb_w, hb_h, 1)
    p["HotButtonWnd2"] = ("center", "bottom", 0, gap + hb_h + 4, hb_w, hb_h, 1)
    # stance window: between the hotbars and the player / target windows
    st_h = 53
    st_y = gap + 2 * hb_h + 4 + 6
    for v in ["", "_1", "_2"]:
        p["StanceWnd" + v] = ("center", "bottom", 0, st_y, hb_w, st_h, None)
    bar_top = st_y + st_h + 6
    for v in [""] + [f"_{i}" for i in range(1, 7)]:
        p["PlayerWindow" + v] = ("center", "bottom", -(pw // 2 + 14), bar_top, None, None, None)
        p["TargetWindow" + v] = ("center", "bottom", pw // 2 + 14, bar_top, None, None, None)
    for v in ["", "_1"]:
        p["CastingWindow" + v] = ("center", "bottom", 0, bar_top + ph + 12, None, None, None)
        p["TargetOfTargetWindow" + v] = ("center", "bottom", pw + 140, bar_top + 40, None, None, None)
    p["MainChat"] = ("left", "bottom", 0, 0, 540, 250, None)
    p["CastSpellWnd"] = ("left", "center", 0, -40, 52, 624, 1)
    for v in ["_1", "_2", "_3"]:
        p["CastSpellWnd" + v] = ("left", "center", 0, -40, 52, 624, None)
    p["GroupWindow"] = ("left", "top", 60, int(sh * 0.16), None, None, 1)
    p["ExtendedTargetWnd"] = ("left", "top", 60, int(sh * 0.16) + 270, None, None, None)
    for v in ["", "_1", "_2", "_3"]:
        p["PetInfoWindow" + v] = ("left", "top", 236, int(sh * 0.16), PET_W, None, None)
    p["CompassWindow"] = ("center", "top", 0, 6, None, None, 1)
    for v in [""] + [f"_{i}" for i in range(1, 9)]:
        p["MapViewWnd" + v] = ("right", "top", 8, 70, 380, 380, None)
    p["InventoryWindow"] = ("center", "center", -int(sw * 0.17), -20, None, None, None)
    for v in ["_1", "_2"]:
        p["InventoryWindow" + v] = p["InventoryWindow"]
    # bag windows in a tidy 6x2 grid right of the inventory
    inv_right = sw // 2 - int(sw * 0.17) + inv_w // 2
    for i in range(12):
        cx = inv_right + 14 + 48 + (i % 6) * 100
        cy = sh // 2 - 230 + 97 + (i // 6) * 202
        p[f"BagInv{i + 1}"] = ("center", "center", cx - sw // 2, cy - sh // 2, 96, 194, None)
    # bank on the left, bank bags 6 wide to its right
    # (both bank windows share one left edge; bags sit right of the 16-bag bank
    # EQL actually opens)
    bank_left = sw // 2 - int(sw * 0.24) - bigbank_w // 2
    bank_w = bank_w or bank_window_width(16)
    p["BigBankWnd"] = ("center", "center", -int(sw * 0.24), -int(sh * 0.12), None, None, None)
    p["BankWnd"] = ("center", "center", bank_left + bank_w // 2 - sw // 2, -int(sh * 0.12), None, None, None)
    bank_right = bank_left + bank_w
    for i in range(24):
        cx = bank_right + 14 + 48 + (i % 6) * 100
        cy = 60 + 97 + (i // 6) * 202
        p[f"BagBank{i + 1}"] = ("center", "center", cx - sw // 2, cy - sh // 2, 96, 194, None)
    return p


_SCREEN_SIZE = re.compile(r'<Screen\s+item\s*=\s*"([^"]+)"\s*>(.*?)</Screen>', re.S)


def _window_sizes(folder):
    """{(file lower, screen item): (w, h)} for every top-level Screen."""
    out = {}
    for f in os.listdir(folder):
        if not (f.startswith("EQUI_") and f.lower().endswith(".xml")):
            continue
        t = re.sub(r"<!--.*?-->", "", open(os.path.join(folder, f), "rb").read().decode("latin-1"), flags=re.S)
        for m in _SCREEN_SIZE.finditer(t):
            sz = re.search(r"<Size>\s*<CX>(\d+)</CX>\s*<CY>(\d+)</CY>", m.group(2))
            if sz and "<RelativePosition>true" not in m.group(2):
                out[(f.lower(), m.group(1))] = (int(sz.group(1)), int(sz.group(2)))
    return out


def _section_size(sizes, sec):
    """Window size for an ini section: 'PlayerWindow_3' -> EQUI_PlayerWindow3.xml / PlayerWindow,
    'HotButtonWnd2' -> the HotButtonWnd2 screen wherever it is defined."""
    base, _, num = sec.partition("_")
    if num.isdigit():
        r = sizes.get((f"equi_{base}{num}.xml".lower(), base))
        if r:
            return r
    r = sizes.get((f"equi_{sec}.xml".lower(), sec))
    if r:
        return r
    hits = [v for (f, it), v in sizes.items() if it == sec]
    return hits[0] if len(hits) == 1 else None


def write_layouts(b):
    """Designed HUD layout in default<res>.ini. Every window is written as its
    top-left corner in plain screen % (XRef=left, YRef=top: the one form the
    client reads unambiguously) plus its real size from the skin's XML, so
    nothing opens at the stock layout file's sizes (400x300 player window...)."""
    ours = _window_sizes(b.dst)
    stock = _window_sizes(b.src)
    for fn, (sw, sh) in RES.items():
        path = os.path.join(b.dst, fn)
        if not os.path.exists(path):
            continue
        t = open(path, "rb").read().decode("latin-1")
        nl = "\r\n" if "\r\n" in t else "\n"
        lines = t.split(nl)
        sz = lambda sec, d: (_section_size(ours, sec) or (d,))[0]
        plan = hud_plan(sw, sh, inv_w=sz("InventoryWindow", INV_W), bank_w=sz("BankWnd", None),
                        bigbank_w=sz("BigBankWnd", BANK_W))
        secs, cur = {}, None
        for i, line in enumerate(lines):
            m = re.match(r"\[(.*)\]\s*$", line.strip())
            if m:
                cur = m[1]
                secs[cur] = [i, i]
            elif cur:
                secs[cur][1] = i

        def getkv(sec, key):
            if sec not in secs:
                return None
            s_, e_ = secs[sec]
            for j in range(s_ + 1, e_ + 1):
                k, _, v = lines[j].partition("=")
                if k == key:
                    return v
            return None

        def setkv(sec, key, val):
            if sec not in secs:
                lines.append(f"[{sec}]")
                secs[sec] = [len(lines) - 1, len(lines) - 1]
            s_, e_ = secs[sec]
            for j in range(s_ + 1, e_ + 1):
                if lines[j].split("=", 1)[0] == key:
                    lines[j] = f"{key}={val}"
                    return
            lines.insert(e_ + 1, f"{key}={val}")
            for k2, v2 in secs.items():
                if v2[0] > e_:
                    v2[0] += 1
                    v2[1] += 1
            secs[sec][1] = e_ + 1

        setkv("Main", "UISkin", b.name)
        placed = {}
        for sec, (xr, yr, x, y, w, h, show) in plan.items():
            real = _section_size(ours, sec)
            w = w or (real[0] if real else None)
            h = h or (real[1] if real else None)
            if not (w and h):
                continue
            left = {"left": x, "right": sw - x - w, "center": sw / 2 + x - w / 2}[xr]
            top = {"top": y, "bottom": sh - y - h, "center": sh / 2 + y - h / 2}[yr]
            left = max(0, min(sw - w, left))
            top = max(0, min(sh - h, top))
            setkv(sec, "XRef", "left")
            setkv(sec, "YRef", "top")
            setkv(sec, "XPos", f"{left / sw * 100:.6f}%")
            setkv(sec, "YPos", f"{top / sh * 100:.6f}%")
            setkv(sec, "Width", w)
            setkv(sec, "Height", h)
            if show is not None:
                setkv(sec, "Show", show)
            placed[sec] = (left, top, w, h)
        # windows the skin re-sized (but doesn't place): use the new size too
        for sec in list(secs):
            if sec in placed or getkv(sec, "Width") is None:
                continue
            real = _section_size(ours, sec)
            old = _section_size(stock, sec)
            if real and old and real != old:
                setkv(sec, "Width", real[0])
                setkv(sec, "Height", real[1])
        if fn == "default1080.ini":
            b.layout_1080 = placed
        open(path, "wb").write(nl.join(lines).encode("latin-1"))
    print("  designed HUD layout written for 720p/1080p/1440p/4K (top-left anchored, real sizes)")


# ================================================================ run ===
def run(b):
    """b.classic: keep the game's own inventory and bank windows (themed only):
    no bag views, no customizer kit."""
    xml = Xml(b)
    classic = getattr(b, "classic", False)
    if not classic:
        inventory_layout_names(b, xml)             # before any inventory edits
    paint_rounded_frames(b)
    paint_titles(b, xml)
    paint_slots(b)
    slider_fill(b)
    paint_toolbar(b)
    gauge_liquid(b, xml)
    make_cursors(b)
    target_ring(b)
    if not classic:
        bag_bar_inventory(b, xml)
        center_inventory_tabs(b, xml)
        bag_bar_bank(b, xml)
    compass_readout(b, xml)
    pet_window_width(b, xml)
    galaxy_spellbook(b, xml)
    neon_page_arrows(b)
    neon_checkboxes(b)
    neon_menu_buttons(b)
    neon_difficulty(b)
    percent_suffixes(b, xml)                       # first: pet_hp_numbers sits left of the pet's moved HP %
    pet_hp_numbers(b, xml)
    if classic:
        print("  classic: the game's own inventory and bank windows (themed only)")
    else:
        bag_column_assets(b, xml)
        print(f"  default bag sizes: inventory {HORDER_DEFAULT_INV}, bank {HORDER_DEFAULT_BANK}")
        horder_inventory(b, xml, list(HORDER_DEFAULT_INV))
        horder_banks(b, xml, list(HORDER_DEFAULT_BANK))
    pulse_borders(b, xml)
    bg_texture_info(xml)
    xml.save()
    neon_tab_colors(b)
    checkbox_text_colors(b)
    hotbutton_text_colors(b)
    print(f"  liquid bars out of step: {desync_gauge_fills(b.dst)} bars moved to other copies")
    button_hover_colors(b)
    write_layouts(b)


# ================================================= inventory layouts ===
INV_MENU_ONEBAG = "Default - One Bag View"
INV_MENU_EQL = "Default - EQL"


def inventory_layout_names(b, xml):
    """Right-click layouts for the inventory: ours is 'Default - One Bag View';
    the stock 'Default Layout, No Name' slot becomes 'Default - EQL', the stock
    default inventory (with the name) for players who prefer EQL's own bags."""
    src = os.path.join(b.dst, "EQUI_InventoryWindow.xml")
    eql = os.path.join(b.dst, "EQUI_InventoryWindow1.xml")
    shutil.copyfile(src, eql)                   # still untouched by our bag edits
    xf = XFile(eql)
    _set_field(xf, "InventoryWindow", "MenuName", INV_MENU_EQL)
    xf.save()
    _set_field(xml("EQUI_InventoryWindow.xml"), "InventoryWindow", "MenuName", INV_MENU_ONEBAG)
    print(f"  inventory layouts: '{INV_MENU_ONEBAG}' (ours), '{INV_MENU_EQL}' (stock, with name)")
def _set_field(xf, item, path, value):
    """Set a leaf (or Parent/Leaf) inside item, ignoring commented-out copies."""
    s, e = xf.span(item)
    masked = xf._masked()[s:e]
    if "/" in path:
        parent, tag = path.split("/")
        pm = re.search(r"<%s>.*?</%s>" % (parent, parent), masked, re.S)
        if not pm:
            return False
        m = re.search(r"<%s>[^<]*</%s>" % (tag, tag), masked[pm.start():pm.end()])
        if not m:
            return False
        a, z = s + pm.start() + m.start(), s + pm.start() + m.end()
    else:
        m = re.search(r"<%s>[^<]*</%s>" % (path, path), masked)
        if not m:                                  # absent (maybe only in a comment): append
            b = xf.body(item)
            xf._put_body(item, b.rstrip() + f"{xf.nl}\t\t<{path}>{value}</{path}>{xf.nl}\t")
            return True
        a, z = s + m.start(), s + m.end()
    xf.t = xf.t[:a] + f"<{path.split('/')[-1]}>{value}</{path.split('/')[-1]}>" + xf.t[z:]
    xf.dirty = True
    return True


def add_missing_tab_colors(b):
    n = 0
    for f in os.listdir(b.dst):
        if not (f.startswith("EQUI_") and f.lower().endswith(".xml")):
            continue
        p = os.path.join(b.dst, f)
        t = open(p, "rb").read().decode("latin-1")
        nl = "\r\n" if "\r\n" in t else "\n"
        add = (f"<TabTextActiveColor>{nl}\t\t\t<R>255</R>{nl}\t\t\t<G>150</G>{nl}\t\t\t<B>236</B>{nl}"
               f"\t\t</TabTextActiveColor>")

        def fix(m):
            nonlocal n
            body = m.group(2)
            if "<TabTextActiveColor>" in body:
                return m.group(0)
            n += 1
            return m.group(1) + body.rstrip() + f"{nl}\t\t{add}{nl}\t" + m.group(3)
        t2 = re.sub(r'(<Page\s+item\s*=\s*"[^"]+"\s*>)(.*?)(</Page>)', fix, t, flags=re.S)
        if t2 != t:
            open(p, "wb").write(t2.encode("latin-1"))
    print(f"  selected-tab color added to {n} tab pages that had none")


# ================================================== all-in-one bag tabs ===
BAG_COLORS = [
    (168, 85, 255), (255, 70, 214), (40, 200, 255), (52, 232, 178),
    (255, 184, 48), (255, 46, 110), (70, 110, 255), (160, 255, 60),
    (255, 128, 48), (206, 150, 255), (40, 230, 230), (255, 120, 170),
]
PARTS = ["TopLeft", "Top", "TopRight", "RightTop", "Right", "RightBottom",
         "BottomRight", "Bottom", "BottomLeft", "LeftTop", "Left", "LeftBottom"]
BAGTEX = "neon_bagcols.tga"


def _frame_part(part, bright, dim):
    a = np.zeros((2, 2, 4), np.uint8)
    a[..., 3] = 255
    a[..., :3] = dim
    if part in ("Top", "TopLeft", "TopRight"):
        a[0, :, :3] = bright
    if part in ("Bottom", "BottomLeft", "BottomRight"):
        a[1, :, :3] = bright
    if part.startswith("Left") or part in ("TopLeft", "BottomLeft"):
        a[:, 0, :3] = bright
    if part.startswith("Right") or part in ("TopRight", "BottomRight"):
        a[:, 1, :3] = bright
    return a


def _slot_bg(color, s=36):
    dim = tuple(int(c * 0.5) for c in color)
    return frame_square(s, s, fill=(10, 5, 18, 150), border=dim + (230,), bw=1.6,
                        brackets=tuple(color) + (255,), blen=4)


def _slot_fill(color, s=36):
    """Slot filled with a tint of its bag color (for the continuous bank flow)."""
    fill = tuple(int(c * 0.30) for c in color) + (200,)
    edge = tuple(int(c * 0.75) for c in color) + (255,)
    return frame_square(s, s, fill=fill, border=edge, bw=1.6, brackets=tuple(color) + (255,), blen=4)


def bag_column_assets(b, xml):
    """Texture, animations and one WindowDrawTemplate per bag color."""
    tex = np.zeros((128, 512, 4), np.uint8)
    for i, col in enumerate(BAG_COLORS):
        x0 = i * 42
        dim = tuple(int(c * 0.35) for c in col)
        for p, part in enumerate(PARTS):
            tex[0:2, x0 + p * 3:x0 + p * 3 + 2] = _frame_part(part, col, dim)
        tex[4:40, x0:x0 + 36] = _slot_bg(col)
        tex[44:80, x0:x0 + 36] = _slot_fill(col)
    register_texture(b, xml, BAGTEX, tex)
    for i, col in enumerate(BAG_COLORS):
        bg = np.zeros((16, 16, 4), np.uint8)
        bg[..., :3] = np.array([9, 4, 16]) + np.array(col) * 0.06
        bg[..., 3] = 170
        register_texture(b, xml, f"neon_bagcolbg{i}.tga", bg)

    # animations
    xa = xml("EQUI_Animations.xml")
    nl = xa.nl
    out = []
    for i in range(len(BAG_COLORS)):
        x0 = i * 42
        for p, part in enumerate(PARTS):
            out.append(f'\t<Ui2DAnimation item="A_NNBag{i}{part}">{nl}\t\t<Cycle>true</Cycle>{nl}'
                       + frames_xml([(BAGTEX, x0 + p * 3, 0, 2, 2, 1000)], nl) + f"{nl}\t</Ui2DAnimation>{nl}")
        out.append(f'\t<Ui2DAnimation item="A_NNSlot{i}">{nl}\t\t<Cycle>true</Cycle>{nl}'
                   + frames_xml([(BAGTEX, x0, 4, 36, 36, 1000)], nl) + f"{nl}\t</Ui2DAnimation>{nl}")
        out.append(f'\t<Ui2DAnimation item="A_NNSlotFill{i}">{nl}\t\t<Cycle>true</Cycle>{nl}'
                   + frames_xml([(BAGTEX, x0, 44, 36, 36, 1000)], nl) + f"{nl}\t</Ui2DAnimation>{nl}")
    k = xa.t.rfind("</XML>")
    xa.t = xa.t[:k] + "".join(out) + xa.t[k:]
    xa.dirty = True
    for i in range(len(BAG_COLORS)):
        b.anims[f"A_NNSlot{i}"] = dict(file="EQUI_Animations.xml",
                                       frames=[dict(tex=BAGTEX, x=i * 42, y=4, w=36, h=36)])

    # templates: clone WDT_Inner with our border + background
    xt = xml("EQUI_Templates.xml")
    src = re.search(r'\t?<WindowDrawTemplate item="WDT_Inner">.*?</WindowDrawTemplate>', xt._masked(), re.S)
    base = xt.t[src.start():src.end()]
    tpls = []
    for i in range(len(BAG_COLORS)):
        t = base.replace('item="WDT_Inner"', f'item="WDT_NNBag{i}"')
        t = re.sub(r"<Background>[^<]*</Background>", f"<Background>neon_bagcolbg{i}.tga</Background>", t)
        t = re.sub(r"A_InnerFrame(\w+?)(</)", lambda m: f"A_NNBag{i}{m.group(1)}{m.group(2)}", t)
        tpls.append(t.strip() + xt.nl)
    k = xt.t.rfind("</XML>")
    xt.t = xt.t[:k] + "\t" + ("\t".join(tpls)) + xt.t[k:]
    xt.dirty = True
    print(f"  bag column frames: {len(BAG_COLORS)} neon colors")


def _invslot(name, eq, x, y, s, bg, nl):
    return (f'\t<InvSlot item="{name}">{nl}\t\t<ScreenID>{name}</ScreenID>{nl}'
            f'\t\t<RelativePosition>true</RelativePosition>{nl}'
            f'\t\t<Location>{nl}\t\t\t<X>{x}</X>{nl}\t\t\t<Y>{y}</Y>{nl}\t\t</Location>{nl}'
            f'\t\t<Size>{nl}\t\t\t<CX>{s}</CX>{nl}\t\t\t<CY>{s}</CY>{nl}\t\t</Size>{nl}'
            f'\t\t<Background>{bg}</Background>{nl}\t\t<EQType>{eq}</EQType>{nl}'
            f'\t\t<ItemOffsetX>1</ItemOffsetX>{nl}\t\t<ItemOffsetY>1</ItemOffsetY>{nl}\t</InvSlot>{nl}')


def _label(name, text, x, y, w, h, color, nl, font=1):
    return (f'\t<Label item="{name}">{nl}\t\t<ScreenID>{name}</ScreenID>{nl}\t\t<Font>{font}</Font>{nl}'
            f'\t\t<RelativePosition>true</RelativePosition>{nl}'
            f'\t\t<Location>{nl}\t\t\t<X>{x}</X>{nl}\t\t\t<Y>{y}</Y>{nl}\t\t</Location>{nl}'
            f'\t\t<Size>{nl}\t\t\t<CX>{w}</CX>{nl}\t\t\t<CY>{h}</CY>{nl}\t\t</Size>{nl}'
            f'\t\t<Text>{text}</Text>{nl}\t\t<TextColor>{nl}\t\t\t<R>{color[0]}</R>{nl}'
            f'\t\t\t<G>{color[1]}</G>{nl}\t\t\t<B>{color[2]}</B>{nl}\t\t</TextColor>{nl}'
            f'\t\t<NoWrap>true</NoWrap>{nl}\t\t<AlignCenter>true</AlignCenter>{nl}'
            f'\t\t<FontShadow>true</FontShadow>{nl}\t</Label>{nl}')


def col_height(s, n=10):
    return (s + 1 + 11 + 3) + n * (s + 1) + 4


def _bag_columns(prefix, bags, nl, s, pitch_x, x0, y0, label_fmt):
    """bags: list of (bag_eqtype, [10 content eqtypes]). Returns (defs_xml, [screen names])."""
    defs, cols = [], []
    for c, (bag_eq, slot_eqs, num) in enumerate(bags):
        ci = (num - 1) % len(BAG_COLORS)
        col = BAG_COLORS[ci]
        names = []
        # bag slot on top, then the bag number, then its contents
        bn = f"{prefix}Bag{num}"
        defs.append(_invslot(bn, bag_eq, 0, 0, s, "A_RecessedBox", nl))
        names.append(bn)
        lab = f"{prefix}Lbl{num}"
        defs.append(_label(lab, label_fmt.format(num), 0, s + 1, s, 11, col, nl))
        names.append(lab)
        top = s + 1 + 11 + 3
        for k, eq in enumerate(slot_eqs):
            sn = f"{prefix}Bag{num}S{k}"
            defs.append(_invslot(sn, eq, 0, top + k * (s + 1), s, f"A_NNSlot{ci}", nl))
            names.append(sn)
        h = top + len(slot_eqs) * (s + 1) + 4
        scr = f"{prefix}Col{num}"
        pieces = "".join(f"\t\t<Pieces>{n}</Pieces>{nl}" for n in names)
        defs.append(
            f'\t<Screen item="{scr}">{nl}\t\t<ScreenID>{scr}</ScreenID>{nl}'
            f'\t\t<RelativePosition>true</RelativePosition>{nl}'
            f'\t\t<Location>{nl}\t\t\t<X>{x0 + c * pitch_x}</X>{nl}\t\t\t<Y>{y0}</Y>{nl}\t\t</Location>{nl}'
            f'\t\t<Size>{nl}\t\t\t<CX>{s + 4}</CX>{nl}\t\t\t<CY>{h}</CY>{nl}\t\t</Size>{nl}'
            f'\t\t<DrawTemplate>WDT_NNBag{ci}</DrawTemplate>{nl}'
            f'\t\t<Style_Titlebar>false</Style_Titlebar>{nl}\t\t<Style_Closebox>false</Style_Closebox>{nl}'
            f'\t\t<Style_Minimizebox>false</Style_Minimizebox>{nl}\t\t<Style_Border>true</Style_Border>{nl}'
            f'\t\t<Style_Transparent>false</Style_Transparent>{nl}{pieces}\t</Screen>{nl}')
        cols.append(scr)
    return "".join(defs), cols


def _page(name, text, pieces, nl, template="WDT_Inner"):
    p = "".join(f"\t\t<Pieces>{x}</Pieces>{nl}" for x in pieces)
    return (f'\t<Page item="{name}">{nl}\t\t<ScreenID>{name}</ScreenID>{nl}'
            f'\t\t<RelativePosition>true</RelativePosition>{nl}\t\t<DrawTemplate>{template}</DrawTemplate>{nl}'
            f'\t\t<TabText>{text}</TabText>{nl}\t\t<TabTextColor>{nl}\t\t\t<R>220</R>{nl}\t\t\t<G>206</G>{nl}'
            f'\t\t\t<B>244</B>{nl}\t\t</TabTextColor>{nl}\t\t<TabTextActiveColor>{nl}\t\t\t<R>255</R>{nl}'
            f'\t\t\t<G>150</G>{nl}\t\t\t<B>236</B>{nl}\t\t</TabTextActiveColor>{nl}{p}\t</Page>{nl}')


def inv_bag_eq(bag, k):
    # bags 23-32, slots 0-9: legacy numbering (proven on the modern client);
    # everything else: modern "inventory/Equip <bag>/<slot>" form.
    if 23 <= bag <= 32 and k < 10:
        return str(32 + bag * 10 + k)
    return f"inventory/Equip {bag}/{k}"


def neon_tab_colors(b):
    """Selected-tab text: stock yellow -> hot pink, and add the pink to the tab
    pages that never set one (e.g. the Actions window)."""
    add_missing_tab_colors(b)
    rx = re.compile(r"(<TabTextActiveColor>\s*<R>)255(</R>\s*<G>)255(</G>\s*<B>)0(</B>)")
    n = 0
    for f in os.listdir(b.dst):
        if not f.lower().endswith(".xml"):
            continue
        p = os.path.join(b.dst, f)
        t = open(p, "rb").read().decode("latin-1")
        t2, k = rx.subn(r"\g<1>255\g<2>150\g<3>236\g<4>", t)
        if k:
            open(p, "wb").write(t2.encode("latin-1"))
            n += k
    print(f"  active tab text -> neon pink ({n})")


# ===================================================== HORDER bag views ===
# Any bag size: coloured bag bar on top + one scrolling, colour-coded flow of
# every bag's slots (sized by customize_bags.sh / .bat).
HORDER_S = 36


def _horder_bank(xml, fn, screen, prefix_bw, n_bags, names, sizes, per_band=2, grid_s=None, W=None):
    """Bag bar on top (spread to the grid's width), scrolling grid below with
    `per_band` bags side by side, coins + buttons strip at the bottom."""
    xf = xml(fn)
    nl = xf.nl
    s, x0, cy = HORDER_S, 6, 24
    if grid_s is None:                                  # bag bar packed like the inventory's Bags
        grid_s = HORDER_S                               # tab; window and grid sized to the bar
        W = bank_window_width(n_bags)
        pitch = s + 5
    else:
        gw = grid_width(grid_s, per_band)
        pitch = max(s + 5, (gw - (s + 4)) // (n_bags - 1))
    bar_h = col_height(s, 0)
    scroll_y, scroll_h = cy + bar_h + 6, 330
    y1 = scroll_y + scroll_h + 6
    H = y1 + 28 + 22 + 6 + 23
    xf.set_size(screen, W, H)
    xf.set_loc(names["banker"], 0, 2)
    xf.set_size(names["banker"], W - 14, 20)
    for it in names["hidden"]:
        if xf.has(it):
            xf.set_loc(it, 0, 0)
            xf.set_size(it, 0, 0)
    bank_controls(xf, names["prefix"], W - 10, y1)
    bar = [(f"inventory/Bank {i}", [], i + 1) for i in range(n_bags)]
    bar_defs, bar_cols = _bag_columns(prefix_bw + "B", bar, nl, s=s, pitch_x=pitch, x0=x0, y0=cy, label_fmt="{}")
    sizes = sizes[:n_bags]
    bags = [(i + 1, (lambda n: (lambda k: f"inventory/Bank {n}/{k}"))(i), sizes[i]) for i in range(n_bags)]
    grid, gpieces, nslots = _framed_flow(prefix_bw + "Grid", bags, nl, grid_s, (x0, scroll_y),
                                         (W - 2 * x0 - 12, scroll_h), prefix_bw + "G", define_max=HORDER_MAX)
    xf.insert_before_item(screen, bar_defs + grid)
    for c in bar_cols:
        xf.add_piece(screen, f"Screen:{c}")
    for gp in gpieces:
        xf.add_piece(screen, gp)
    print(f"  {screen}: {n_bags}-bag bar + continuous color-coded flow ({nslots} slots, {grid_s}px), {W}x{H}")


def bank_window_width(n_bags, s=HORDER_S, x0=6):
    """Window width whose grid frame is exactly as wide as a packed bag bar."""
    return x0 * 2 + (n_bags - 1) * (s + 5) + s + 4 + 12


def horder_banks(b, xml, sizes):
    _horder_bank(xml, "EQUI_BankWnd.xml", "BankWnd", "NN_WCB", 16, per_band=2, sizes=sizes, names=dict(
        banker="BW_BankerName", prefix="BW",
        hidden=["BW_SharedBankLabel", "BW_SharedMoney0", "BW_SharedBankSlot0", "BW_SharedBankSlot1"]
               + [f"BW_BankSlot{i}" for i in range(16)]))
    _horder_bank(xml, "EQUI_BigBankWnd.xml", "BigBankWnd", "NN_WBB", 24, per_band=2,
                grid_s=grid_slot_for(1007 - 24, 2), W=1007, sizes=sizes, names=dict(
        banker="BIGB_BankerName", prefix="BIGB",
        hidden=["BIGB_SharedBankLabel", "BIGB_SharedMoney0"] + [f"BIGB_SharedBankSlot{j}" for j in range(6)]
               + [f"BIGB_BankSlot{i}" for i in range(24)]))





GRID_COLS = 10            # slots per row; +1 number column on the left


def _framed_flow(name, bags, nl, s, frame_loc, frame_size, prefix, define_max=0, scrollbar=18, border=2):
    """A bordered frame (full width, lined up with the bag bar) with the slot
    grid centred inside it: equal space left and right, and the scrollbar uses
    the right-hand margin when it appears. Returns (defs, [pieces], slot count)."""
    fx, fy = frame_loc
    fw, fh = frame_size
    inner = fw - 2 * border
    cols = max(1, (inner - 2 * scrollbar + 1) // (s + 1))
    cells = cols * (s + 1) - 1
    pad = (inner - cells) // 2
    frame = f"{name}Frame"
    defs = (f'\t<Screen item="{frame}">{nl}\t\t<ScreenID>{frame}</ScreenID>{nl}'
            f'\t\t<RelativePosition>true</RelativePosition>{nl}'
            f'\t\t<Location>{nl}\t\t\t<X>{fx}</X>{nl}\t\t\t<Y>{fy}</Y>{nl}\t\t</Location>{nl}'
            f'\t\t<Size>{nl}\t\t\t<CX>{fw}</CX>{nl}\t\t\t<CY>{fh}</CY>{nl}\t\t</Size>{nl}'
            f'\t\t<DrawTemplate>WDT_Inner</DrawTemplate>{nl}\t\t<Style_Border>true</Style_Border>{nl}'
            f'\t\t<Style_Transparent>true</Style_Transparent>{nl}\t</Screen>{nl}')
    grid, n = _flow_grid(name, bags, nl, s, (fx + border + pad, fy + border + 3),
                         (cells + scrollbar, fh - 2 * border - 6), prefix, define_max=define_max)
    return defs + grid, [f"Screen:{frame}", f"TileLayoutBox:{name}"], n


def _flow_grid(name, bags, nl, s, loc, size, prefix, define_max=0):
    """All bags' slots in one continuous flow (no numbers, no padding); each
    slot tinted with its bag's color so bag boundaries stay obvious."""
    defs, kids = [], []
    for num, eq_fn, n in bags:
        ci = (num - 1) % len(BAG_COLORS)
        for k in range(max(n, define_max)):
            sn = f"{prefix}B{num}S{k}"
            defs.append(_invslot(sn, eq_fn(k), 0, 0, s, f"A_NNSlotFill{ci}", nl))
            if k < n:
                kids.append(sn)
    p = "".join(f"\t\t<Pieces>{k}</Pieces>{nl}" for k in kids)
    defs.append(f'\t<TileLayoutBox item="{name}">{nl}\t\t<ScreenID>{name}</ScreenID>{nl}'
                f'\t\t<RelativePosition>true</RelativePosition>{nl}'
                f'\t\t<Location>{nl}\t\t\t<X>{loc[0]}</X>{nl}\t\t\t<Y>{loc[1]}</Y>{nl}\t\t</Location>{nl}'
                f'\t\t<Size>{nl}\t\t\t<CX>{size[0]}</CX>{nl}\t\t\t<CY>{size[1]}</CY>{nl}\t\t</Size>{nl}'
                f'\t\t<DrawTemplate>WDT_Inner</DrawTemplate>{nl}'
                f'\t\t<Style_Border>false</Style_Border>{nl}'
                f'\t\t<Style_Transparent>true</Style_Transparent>{nl}'
                f'\t\t<Style_VScroll>true</Style_VScroll>{nl}\t\t<Style_AutoVScroll>true</Style_AutoVScroll>{nl}'
                f'\t\t<Spacing>1</Spacing>{nl}\t\t<SecondarySpacing>1</SecondarySpacing>{nl}'
                f'\t\t<HorizontalFirst>true</HorizontalFirst>{nl}\t\t<AnchorToTop>true</AnchorToTop>{nl}'
                f'\t\t<AnchorToLeft>true</AnchorToLeft>{nl}\t\t<FirstPieceTemplate>true</FirstPieceTemplate>{nl}'
                f'{p}\t</TileLayoutBox>{nl}')
    return "".join(defs), len(kids)


def grid_width(s, per_band=1):
    return (GRID_COLS + 1) * per_band * (s + 1) - 1 + 6 + 18     # cells + border + scrollbar


def grid_slot_for(avail, per_band=1, cap=48):
    """Largest slot size whose grid fits `avail` pixels."""
    return min(cap, (avail - 24 + 1) // ((GRID_COLS + 1) * per_band) - 1)


def horder_inventory(b, xml, sizes):
    xf = xml("EQUI_InventoryWindow.xml")
    nl = xf.nl
    s = HORDER_S
    bar = [(f"inventory/Equip {23 + i}", [], i + 1) for i in range(12)]
    bar_defs, bar_cols = _bag_columns("NN_WIB", bar, nl, s=s, pitch_x=s + 5, x0=4, y0=4, label_fmt="{}")
    top = 4 + col_height(s, 0) + 6
    bags = [(i + 1, (lambda bag: (lambda k: inv_bag_eq(bag, k)))(23 + i), sizes[i]) for i in range(12)]
    bar_w = 11 * (s + 5) + s + 4                        # the bag bar's span
    gs = grid_slot_for(bar_w)                           # grid as wide as the bar
    grid, gpieces, nslots = _framed_flow("NN_WIGrid", bags, nl, gs, (4, top), (bar_w, 370), "NN_WIG",
                                         define_max=HORDER_MAX)
    defs = bar_defs + grid + _page("NN_InvBagsPage", "Bags", [f"Screen:{c}" for c in bar_cols] + gpieces, nl)
    xf.insert_before_item("IW_Subwindows", defs)
    body = xf.body("IW_Subwindows")
    body = body.replace("<Pages>Page:IW_InvPage</Pages>",
                        f"<Pages>Page:IW_InvPage</Pages>{nl}\t\t<Pages>Page:NN_InvBagsPage</Pages>", 1)
    xf._put_body("IW_Subwindows", body)
    print(f"  inventory Bags tab: bag bar + continuous color-coded flow, bag sizes {sizes}")



# ============================================ bag views (any bag size) ===
HORDER_MAX = 50                                   # slots defined per bag: the largest bags sold
HORDER_DEFAULT_INV = [10] * 10 + [0] * 2          # 10 base pack slots, 2 perk slots
HORDER_DEFAULT_BANK = [10] * 16 + [0] * 8         # classic 16-slot bank
HORDER_GRIDS = [  # key, file, grid item, slot-name prefix, config prefix, bag count
    ("inv", "EQUI_InventoryWindow.xml", "NN_WIGrid", "NN_WIGB", "INV", 12),
    ("bank", "EQUI_BankWnd.xml", "NN_WCBGrid", "NN_WCBGB", "BANK", 16),
    ("bigbank", "EQUI_BigBankWnd.xml", "NN_WBBGrid", "NN_WBBGB", "BANK", 24),
]


def write_horder_kit(b):
    """Split the three bag windows around their grid's <Pieces> list so the
    customize scripts can rebuild just that list, and drop in the config,
    scripts and README. Runs after every other XML edit."""
    kit = os.path.join(b.dst, "horder")
    os.makedirs(kit, exist_ok=True)
    for key, fn, grid, _prefix, _cfg, _n in HORDER_GRIDS:
        t = open(os.path.join(b.dst, fn), "rb").read().decode("latin-1")
        m = re.search(r'<TileLayoutBox item="%s">.*?</TileLayoutBox>' % grid, t, re.S)
        block = m.group(0)
        first = block.index("<Pieces>")
        first = block.rfind("\n", 0, first) + 1            # start of that line
        last = block.rindex("</Pieces>") + len("</Pieces>")
        last = block.index("\n", last) + 1                   # end of that line
        a = t[:m.start() + first]
        z = t[m.start() + last:]
        open(os.path.join(kit, f"{key}_a.xml"), "wb").write(a.encode("latin-1"))
        open(os.path.join(kit, f"{key}_b.xml"), "wb").write(z.encode("latin-1"))
    here = os.path.dirname(os.path.abspath(__file__))
    for src, dst, crlf in (("scripts/customize_bags.sh", "customize_bags.sh", False),
                           ("scripts/customize_bags.bat", "customize_bags.bat", True)):
        txt = open(os.path.join(here, src), "rb").read().decode("latin-1").replace("\r\n", "\n")
        if crlf:
            txt = txt.replace("\n", "\r\n")
        p = os.path.join(b.dst, dst)
        open(p, "wb").write(txt.encode("latin-1"))
        os.chmod(p, 0o755)
    print(f"  bag kit: templates + customize_bags.sh/.bat (max {HORDER_MAX} slots/bag)")


# ========================================================== spellbook ===
SB_W, SB_H = 397, 363          # book canvas; the window's client area is ~397 x 348
SB_VIS_H = 348                 # visible height under the title bar
SB_TEXT = (228, 214, 255)      # spell names
SB_ICON = 36                   # spell button size in the Classic layout (fits inside its ring)
SB_NAME_DROP = 2               # move spell names down to sit centred in their plates
SB_PAGENUM = (255, 150, 236)   # page numbers


def _sb_layout(xf):
    """Button + text rectangles from the spellbook XML (variant 0)."""
    rects = {}
    for m in re.finditer(r'<(StaticText|Button)\s+item\s*=\s*"(SBW_[^"]+)"\s*>(.*?)</\1>', xf._masked(), re.S):
        b = m.group(3)
        loc = re.search(r"<X>(-?\d+)</X>\s*<Y>(-?\d+)</Y>", b)
        sz = re.search(r"<CX>(\d+)</CX>\s*<CY>(\d+)</CY>", b)
        if loc and sz:
            rects[m.group(2)] = tuple(map(int, loc.groups())) + tuple(map(int, sz.groups()))
    return rects


def paint_spellbook_canvas(rects):
    k = 2                                           # supersample
    W, H = 512, SB_H
    rng = np.random.default_rng(404)
    # --- cover + pages base -------------------------------------------------
    img = Image.new("RGBA", (W * k, H * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cover = [0, 0, (SB_W - 1) * k, (SB_VIS_H - 1) * k]
    d.rounded_rectangle(cover, 10 * k, fill=(10, 5, 20, 255))
    spine = 203
    pages = [(6, 6, spine - 3, 308), (spine + 3, 6, SB_W - 7, 308)]
    neb = B.periodic_noise(512, 1.8, 77)
    neb2 = B.periodic_noise(512, 2.2, 78)
    page_layer = np.zeros((H, W, 4), np.float32)
    ys, xs = np.mgrid[0:H, 0:W]
    for (x0, y0, x1, y1) in pages:
        m = (xs >= x0) & (xs <= x1) & (ys >= y0) & (ys <= y1)
        t = (ys - y0) / max(1, (y1 - y0))
        base = np.stack([16 + 6 * t, 9 + 2 * t, 32 + 4 * t], -1)
        e1 = B.smoothstep(0.45, 0.85, neb[:H, :W])[..., None] * np.array([34, 12, 60])
        e2 = B.smoothstep(0.55, 0.9, neb2[:H, :W])[..., None] * np.array([40, 6, 34])
        col = base + e1 + e2
        # inner vignette toward the spine and edges
        dx = np.minimum(xs - x0, x1 - xs) / 40.0
        dy = np.minimum(ys - y0, y1 - ys) / 40.0
        vig = np.clip(np.minimum(dx, dy), 0, 1)[..., None]
        col = col * (0.65 + 0.35 * vig)
        page_layer[m, :3] = col[m]
        page_layer[m, 3] = 255
    pl = Image.fromarray(np.clip(page_layer, 0, 255).astype(np.uint8), "RGBA").resize((W * k, H * k), Image.LANCZOS)
    img.alpha_composite(pl)
    d = ImageDraw.Draw(img)
    # --- constellation lines + stars -----------------------------------------
    for (x0, y0, x1, y1) in pages:
        pts = [(rng.uniform(x0 + 12, x1 - 12), rng.uniform(y0 + 12, y1 - 12)) for _ in range(9)]
        for a_, b_ in zip(pts, pts[1:]):
            if rng.random() < 0.7:
                d.line([(a_[0] * k, a_[1] * k), (b_[0] * k, b_[1] * k)], fill=(150, 110, 230, 40), width=k)
        for x, y in pts:
            d.ellipse([(x - 1.6) * k, (y - 1.6) * k, (x + 1.6) * k, (y + 1.6) * k], fill=(220, 200, 255, 150))
        for _ in range(70):
            x, y = rng.uniform(x0 + 3, x1 - 3), rng.uniform(y0 + 3, y1 - 3)
            r = rng.choice([0.5, 0.5, 0.8, 1.1])
            a = int(rng.uniform(60, 200))
            col = [(226, 210, 255), (255, 180, 240), (180, 210, 255)][rng.integers(0, 3)]
            d.ellipse([(x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k], fill=col + (a,))
    # --- arcane rings behind spell icons, plates behind names ------------------
    for name, (x, y, w, h) in rects.items():
        if re.fullmatch(r"SBW_Spell\d+", name):
            cx, cy, r = x + w / 2, y + h / 2, max(w, h) * 0.62
            ring = Image.new("L", img.size, 0)
            ImageDraw.Draw(ring).ellipse([(cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k],
                                         outline=255, width=int(1.5 * k))
            img.alpha_composite(B.glow(ring, B.NEON, 3 * k, 0.6))
            d = ImageDraw.Draw(img)
            d.ellipse([(cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k], outline=(150, 90, 240, 150), width=k)
            for i in range(8):                            # rune ticks
                ang = i * math.pi / 4
                x1_, y1_ = cx + (r + 2) * math.cos(ang), cy + (r + 2) * math.sin(ang)
                x2_, y2_ = cx + (r + 5) * math.cos(ang), cy + (r + 5) * math.sin(ang)
                d.line([(x1_ * k, y1_ * k), (x2_ * k, y2_ * k)], fill=(200, 150, 255, 120), width=k)
        elif re.fullmatch(r"SBW_SpellName\d+", name):
            d.rounded_rectangle([x * k, (y + 1) * k, (x + w) * k, (y + h - 1) * k], 4 * k, fill=(6, 3, 12, 150),
                                outline=(110, 60, 190, 90), width=k)
        elif name in ("SBW_LeftPageNum", "SBW_RightPageNum"):
            d.rounded_rectangle([(x - 2) * k, y * k, (x + w + 2) * k, (y + h) * k], 5 * k, fill=(30, 10, 46, 230),
                                outline=B.rgba(B.HOT, 220), width=k)
    # --- page frames, corner sigils, spine, footer ----------------------------
    for (x0, y0, x1, y1) in pages:
        frame = Image.new("L", img.size, 0)
        ImageDraw.Draw(frame).rectangle([x0 * k, y0 * k, x1 * k, y1 * k], outline=255, width=k)
        img.alpha_composite(B.glow(frame, B.NEON, 3 * k, 0.9))
        d = ImageDraw.Draw(img)
        d.rectangle([x0 * k, y0 * k, x1 * k, y1 * k], outline=(168, 100, 255, 255), width=k)
        for (cx, cy, sx, sy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
            L = 16
            d.line([(cx * k, (cy + sy * 3) * k), ((cx + sx * L) * k, (cy + sy * 3) * k)], fill=B.rgba(B.HOT, 230), width=k)
            d.line([((cx + sx * 3) * k, cy * k), ((cx + sx * 3) * k, (cy + sy * L) * k)], fill=B.rgba(B.HOT, 230), width=k)
            dd = 5
            d.polygon([((cx + sx * 9) * k, (cy + sy * (9 - dd)) * k), ((cx + sx * (9 + dd)) * k, (cy + sy * 9) * k),
                       ((cx + sx * 9) * k, (cy + sy * (9 + dd)) * k), ((cx + sx * (9 - dd)) * k, (cy + sy * 9) * k)],
                      outline=(220, 170, 255, 220))
    sp = Image.new("L", img.size, 0)
    ImageDraw.Draw(sp).line([(spine * k, 4 * k), (spine * k, 310 * k)], fill=255, width=2 * k)
    img.alpha_composite(B.glow(sp, B.HOT, 4 * k, 1.0))
    d = ImageDraw.Draw(img)
    d.line([(spine * k, 4 * k), (spine * k, 310 * k)], fill=(255, 170, 240, 255), width=k)
    d.rounded_rectangle([4 * k, 313 * k, (SB_W - 5) * k, (SB_VIS_H - 4) * k], 6 * k, fill=(16, 7, 30, 255),
                        outline=(110, 56, 200, 255), width=k)
    d.line([(14 * k, 314 * k), ((SB_W - 15) * k, 314 * k)], fill=(168, 85, 255, 160), width=k)
    # outer neon edge of the whole book
    edge = Image.new("L", img.size, 0)
    ImageDraw.Draw(edge).rounded_rectangle(cover, 10 * k, outline=255, width=2 * k)
    img.alpha_composite(B.glow(edge, B.NEON, 3 * k, 0.8))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(cover, 10 * k, outline=(150, 72, 250, 255), width=k)
    return np.array(img.convert("RGBa").resize((W, H), Image.BOX).convert("RGBA"))


def paint_page_arrow(w, h, direction, state):
    """Spellbook page-turn button: dark glass, bright neon border + glow, chevron."""
    fill, border, col, gl = {
        "normal": ((22, 10, 40), B.NEON, B.NEON_LT, 0.9),
        "flyby": ((46, 20, 84), B.NEON_LT, B.WHITE, 1.3),
        "pressed": ((110, 28, 160), B.HOT, B.WHITE, 1.1),
        "disabled": ((14, 10, 20), (60, 48, 78), (72, 60, 92), 0.0),
    }[state]

    def fn(d, k, im):
        W, H = w * k, h * k
        box = [k, k, W - k - 1, H - k - 1]
        if gl:
            ring = Image.new("L", im.size, 0)
            ImageDraw.Draw(ring).rounded_rectangle(box, 3 * k, outline=255, width=2 * k)
            im.alpha_composite(B.glow(ring, border, 1.6 * k, gl))
            d = ImageDraw.Draw(im)
        d.rounded_rectangle(box, 3 * k, fill=B.rgba(fill), outline=B.rgba(border), width=int(1.6 * k))
        cx, cy, sz = W / 2, H / 2, W * 0.26
        if direction == "left":
            pts = [(cx + sz * 0.55, cy - sz * 1.3), (cx - sz * 0.65, cy), (cx + sz * 0.55, cy + sz * 1.3)]
        else:
            pts = [(cx - sz * 0.55, cy - sz * 1.3), (cx + sz * 0.65, cy), (cx - sz * 0.55, cy + sz * 1.3)]
        lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ImageDraw.Draw(lay).line(pts, fill=B.rgba(col), width=int(2.2 * k), joint="curve")
        if state != "disabled":
            im.alpha_composite(B.glow(lay.getchannel("A"), border, 1.2 * k, 0.8))
        im.alpha_composite(lay)
    return B.ss(w, h, fn)


def neon_page_arrows(b):
    n = 0
    for side, direction in (("Left", "left"), ("Right", "right")):
        for st, key in (("Normal", "normal"), ("Flyby", "flyby"), ("Pressed", "pressed"),
                        ("PressedFlyby", "flyby"), ("Disabled", "disabled")):
            nm = f"SBW_{side}SplBkBtn{st}"
            q = b.rect(nm)
            if q and q[3] > 0 and b.put_anim(nm, paint_page_arrow(q[3], q[4], direction, key)):
                n += 1
    print(f"  spellbook page arrows: {n} neon button states")


def galaxy_spellbook(b, xml):
    xf = xml("EQUI_SpellBookWnd.xml")
    rects = _sb_layout(xf)
    canvas = theme.grey_background(paint_spellbook_canvas(rects))   # rings use the original centres
    # Classic layout: smaller spell buttons around the same centre, names lowered
    for name, (x, y, w, h) in rects.items():
        if re.fullmatch(r"SBW_Spell\d+", name) and w > SB_ICON:
            off = (w - SB_ICON) // 2
            xf.set_loc(name, x + off, y + off)
            xf.set_size(name, SB_ICON, SB_ICON)
            xf._compound(name, "DecalOffset", "X", "Y", 2, 2)
            xf._compound(name, "DecalSize", "CX", "CY", SB_ICON - 4, SB_ICON - 4)
        elif re.fullmatch(r"SBW_SpellName\d+", name):
            xf.set_loc(name, x, y + SB_NAME_DROP)
    pieces = (("default_spellbook01.tga", 0, 0, 256, 256, 0, 0),
              ("default_spellbook02.tga", 256, 0, 256, 256, 0, 0),
              ("default_spellbook03.tga", 0, 256, 256, 107, 0, 1),     # anim reads tex (0,1)
              ("default_spellbook04.tga", 256, 256, 255, 107, 1, 1))   # anim reads tex (1,1)
    for fn, cx, cy, w, h, tx, ty in pieces:
        at = b.atlas(fn)
        if at is None:
            continue
        a = np.zeros_like(at.a)
        a[ty:ty + h, tx:tx + w] = canvas[cy:cy + h, cx:cx + w]
        at.a = a
        at.dirty = True
    # The modern skin ships the book art switched off (TextureInfo size 0x0).
    # Declare the real sizes in the Classic layout (variant 0, which this art is
    # drawn for); the other layouts keep the plain nebula window background.
    for fn in ("default_spellbook01.tga", "default_spellbook02.tga", "default_spellbook03.tga",
               "default_spellbook04.tga", "default_spellbook05.tga"):
        at = b.atlas(fn)
        if at is None:
            continue
        hh, ww = at.a.shape[:2]
        rx = re.compile(r'(<TextureInfo item="%s">\s*<Size>\s*<CX>)\d+(</CX>\s*<CY>)\d+(</CY>)' % re.escape(fn))
        xf.t, k = rx.subn(r"\g<1>%d\g<2>%d\g<3>" % (ww, hh), xf.t)
        if k:
            xf.dirty = True
    # readable text on the dark pages, in every spellbook layout variant
    n = 0
    for f in sorted(os.listdir(b.dst)):
        if not re.fullmatch(r"EQUI_SpellBookWnd\d*\.xml", f):
            continue
        x2 = xml(f)
        items = re.findall(r'<StaticText\s+item\s*=\s*"(SBW_(?:SpellName\d+|LeftPageNum|RightPageNum))"', x2._masked())
        for item in items:
            col = SB_PAGENUM if "PageNum" in item else SB_TEXT
            body = x2.body(item)
            tc = (f"<TextColor>{x2.nl}\t\t\t<R>{col[0]}</R>{x2.nl}\t\t\t<G>{col[1]}</G>{x2.nl}"
                  f"\t\t\t<B>{col[2]}</B>{x2.nl}\t\t</TextColor>")
            if "<TextColor>" in body:
                body = re.sub(r"<TextColor>.*?</TextColor>", tc, body, flags=re.S)
            else:
                body = body.rstrip() + f"{x2.nl}\t\t{tc}{x2.nl}\t"
            x2._put_body(item, body)
            n += 1
    print(f"  galaxy spellbook: custom art + readable text ({n} labels)")


# ========================================================== checkboxes ===
CHECK_TEXT = (255, 150, 236)   # label colour while a checkbox is ticked (stock: yellow)


def paint_checkbox(w, h, checked, disabled=False):
    """Neon checkbox: dark glass box with a neon border; hot-pink tick when checked.
    The box is centred vertically (the *_Double variants are 34px tall)."""
    border = (60, 48, 78) if disabled else B.NEON
    tick = (110, 60, 120) if disabled else B.HOT_LT

    def fn(d, k, im):
        side = min(w, 14) * k
        x0 = (w * k - side) / 2
        y0 = (h * k - side) / 2
        box = [x0, y0, x0 + side - 1, y0 + side - 1]
        if not disabled:
            ring = Image.new("L", im.size, 0)
            ImageDraw.Draw(ring).rounded_rectangle(box, 2 * k, outline=255, width=2 * k)
            im.alpha_composite(B.glow(ring, B.NEON, 1.4 * k, 0.8 if checked else 0.5))
            d = ImageDraw.Draw(im)
        d.rounded_rectangle(box, 2 * k, fill=(14, 7, 26, 235) if not disabled else (12, 9, 16, 220),
                            outline=B.rgba(border), width=int(1.4 * k))
        if checked:
            pts = [(x0 + side * 0.22, y0 + side * 0.52), (x0 + side * 0.42, y0 + side * 0.72),
                   (x0 + side * 0.80, y0 + side * 0.28)]
            lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
            ImageDraw.Draw(lay).line(pts, fill=B.rgba(tick), width=int(2.2 * k), joint="curve")
            if not disabled:
                im.alpha_composite(B.glow(lay.getchannel("A"), B.HOT, 1.4 * k, 1.0))
            im.alpha_composite(lay)
    return B.ss(w, h, fn)


def neon_checkboxes(b):
    n = 0
    for nm, checked, dis in (("A_CheckBoxNormal", False, False), ("A_CheckBoxPressed", True, False),
                             ("A_CheckBoxNormalDisabled", False, True), ("A_CheckBoxPressedDisabled", True, True),
                             ("A_CheckBoxNormal_Double", False, False), ("A_CheckBoxPressed_Double", True, False),
                             ("A_CheckBoxNormalDisabled_Double", False, True),
                             ("A_CheckBoxPressedDisabled_Double", True, True),
                             ("A_TransparentCheckBoxNormal", False, False), ("A_TransparentCheckBoxPressed", True, False)):
        q = b.rect(nm)
        if q and q[3] > 0 and b.put_anim(nm, paint_checkbox(q[3], q[4], checked, dis)):
            n += 1
    print(f"  neon checkboxes: {n} states (pink tick)")


def checkbox_text_colors(b):
    """Ticked checkbox labels: the game uses PressedColor when UseCustomPressedColor
    is on (otherwise its built-in yellow). Checkboxes that already pick their own
    pressed colour keep it."""
    n = 0
    for f in os.listdir(b.dst):
        if not (f.startswith("EQUI_") and f.lower().endswith(".xml")):
            continue
        p = os.path.join(b.dst, f)
        t = open(p, "rb").read().decode("latin-1")
        nl = "\r\n" if "\r\n" in t else "\n"
        add = (f"<UseCustomPressedColor>true</UseCustomPressedColor>{nl}\t\t<PressedColor>{nl}"
               f"\t\t\t<R>{CHECK_TEXT[0]}</R>{nl}\t\t\t<G>{CHECK_TEXT[1]}</G>{nl}"
               f"\t\t\t<B>{CHECK_TEXT[2]}</B>{nl}\t\t</PressedColor>")

        def fix(m):
            nonlocal n
            body = m.group(2)
            if "<Style_Checkbox>true" not in body or "UseCustomPressedColor" in body:
                return m.group(0)
            n += 1
            return m.group(1) + body.rstrip() + f"{nl}\t\t{add}{nl}\t" + m.group(3)
        t2 = re.sub(r'(<Button\s+item\s*=\s*"[^"]+"\s*>)(.*?)(</Button>)', fix, t, flags=re.S)
        if t2 != t:
            open(p, "wb").write(t2.encode("latin-1"))
    print(f"  ticked checkbox labels -> neon pink ({n} checkboxes)")



def hotbutton_text_colors(b):
    """Hotbutton labels: the active/toggled text (stock: yellow) and the hover text
    use the skin's colours; the theme pass re-colours them per theme."""
    n = 0
    for f in os.listdir(b.dst):
        if not (f.startswith("EQUI_") and f.lower().endswith(".xml")):
            continue
        p = os.path.join(b.dst, f)
        t = open(p, "rb").read().decode("latin-1")
        if "<HotButton" not in t:
            continue
        nl = "\r\n" if "\r\n" in t else "\n"

        def col(tag, c):
            return (f"<{tag}>{nl}\t\t\t<R>{c[0]}</R>{nl}\t\t\t<G>{c[1]}</G>{nl}"
                    f"\t\t\t<B>{c[2]}</B>{nl}\t\t</{tag}>")
        add = (f"<UseCustomPressedColor>true</UseCustomPressedColor>{nl}\t\t{col('PressedColor', CHECK_TEXT)}{nl}"
               f"\t\t<UseCustomMouseoverColor>true</UseCustomMouseoverColor>{nl}\t\t{col('MouseoverColor', HOVER_TEXT)}")

        def fix(m):
            nonlocal n
            body = m.group(2)
            if "UseCustomPressedColor" in body:
                return m.group(0)
            n += 1
            return m.group(1) + body.rstrip() + f"{nl}\t\t{add}{nl}\t" + m.group(3)
        t2 = re.sub(r'(<HotButton\s+item\s*=\s*"[^"]+"\s*>)(.*?)(</HotButton>)', fix, t, flags=re.S)
        if t2 != t:
            open(p, "wb").write(t2.encode("latin-1"))
    print(f"  hotbutton text: active + hover colors ({n} hotbuttons)")


# ================================================ EQ menu bar buttons ===
def _neon_icon_button(w, h, state, draw_icon):
    """42px menu-bar button: dark glass, neon border + glow, neon line icon.
    draw_icon(layer_draw, k, W, H, col, accent, lw) draws the icon strokes."""
    border, col, accent, glow_amt, fill = {
        "normal": (B.NEON, B.NEON_LT, B.HOT_LT, 0.8, (16, 7, 30)),
        "flyby": (B.NEON_LT, B.WHITE, B.HOT_LT, 1.3, (34, 14, 62)),
        "pressed": (B.HOT, B.WHITE, B.WHITE, 1.1, (80, 18, 100)),
        "pflyby": (B.HOT_LT, B.WHITE, B.WHITE, 1.5, (100, 26, 124)),
        "disabled": ((58, 48, 74), (82, 70, 102), (96, 80, 116), 0.0, (12, 9, 16)),
    }[state]
    k = 4
    W, H = w * k, h * k
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    box = [k, k, W - k - 1, H - k - 1]
    # glass body with a soft violet gradient
    body = Image.fromarray(B.vgrad(W, H, tuple(min(255, c + 14) for c in fill), fill))
    m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m).rounded_rectangle(box, 6 * k, fill=255)
    im.paste(body, (0, 0), m)
    if glow_amt:
        ring = Image.new("L", (W, H), 0)
        ImageDraw.Draw(ring).rounded_rectangle(box, 6 * k, outline=255, width=2 * k)
        g = B.glow(ring, border, 3 * k, glow_amt)
        gm = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gm.paste(g, (0, 0), m)
        im.alpha_composite(gm)
    ImageDraw.Draw(im).rounded_rectangle(box, 6 * k, outline=B.rgba(border), width=int(1.6 * k))
    # icon strokes on their own layer so they can glow
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_icon(ImageDraw.Draw(lay), k, W, H, B.rgba(col), B.rgba(accent), int(1.8 * k))
    if glow_amt:
        im.alpha_composite(B.glow(lay.getchannel("A"), B.HOT if state.startswith("p") else B.NEON,
                                  2.2 * k, 1.1 * glow_amt))
    im.alpha_composite(lay)
    return np.array(im.convert("RGBa").resize((w, h), Image.BOX).convert("RGBA"))


def _icon_eql(d, k, W, H, col, accent, lw):
    """Neon-tube 'EQL': outlined letters (stroke only) like a neon sign."""
    if not FONT_BOLD:
        return
    txt = "EQL"
    size = int(H * 0.36)
    f = ImageFont.truetype(FONT_BOLD, size)
    while d.textlength(txt, font=f) > W * 0.62 and size > 8:      # keep clear of the frame
        size -= 1
        f = ImageFont.truetype(FONT_BOLD, size)
    tw = d.textlength(txt, font=f)
    x, y = (W - tw) / 2, (H - size) / 2 - H * 0.04
    d.text((x, y), txt, font=f, fill=(0, 0, 0, 0), stroke_width=max(2, lw // 2 + 1), stroke_fill=col)
    # little neon underline accent
    d.line([(W * 0.30, H * 0.76), (W * 0.70, H * 0.76)], fill=accent, width=max(2, lw // 2))


def _icon_bag(d, k, W, H, col, accent, lw, sale=False):
    """Neon shopping bag: body outline, folded top edge, pink handles."""
    s = W / 42.0

    def P(x, y):
        return (x * s, y * s)
    body = [P(11, 16), P(31, 16), P(33, 34), P(9, 34)]
    d.line(body + [body[0]], fill=col, width=lw, joint="curve")
    d.line([P(11, 19.5), P(31, 19.5)], fill=col, width=max(2, lw // 2))
    d.arc([P(15, 7.5), P(27, 22)], 195, 345, fill=accent, width=lw)     # one rope handle
    d.ellipse([P(15.4, 15.4), P(17.4, 17.4)], fill=accent)               # handle rivets
    d.ellipse([P(24.6, 15.4), P(26.6, 17.4)], fill=accent)
    if sale:                                                             # starburst tag
        cx, cy, r1, r2 = 30.5, 11, 6.5, 3.4
        pts = []
        for i in range(16):
            ang = -math.pi / 2 + i * math.pi / 8
            r = r1 if i % 2 == 0 else r2
            pts.append(P(cx + r * math.cos(ang), cy + r * math.sin(ang)))
        d.polygon(pts, fill=B.rgba(B.HOT), outline=B.rgba(B.WHITE))
        d.text(P(cx - 2.4, cy - 4.2), "%", fill=B.rgba(B.WHITE),
               font=ImageFont.truetype(FONT_BOLD, int(7 * s)) if FONT_BOLD else None)


def neon_menu_buttons(b):
    """EQ menu button -> neon 'EQL' sign; Marketplace -> neon shopping bag."""
    n = 0
    for nm, st in (("A_EQBtnNormal", "normal"), ("A_EQBtnFlyby", "flyby"), ("A_EQBtnPressed", "pressed"),
                   ("A_EQBtnPressedFlyby", "pflyby"), ("A_EQBtnDisabled", "disabled")):
        q = b.rect(nm)
        if q and q[3] > 0 and b.put_anim(nm, _neon_icon_button(q[3], q[4], st, _icon_eql)):
            n += 1
    for base, sale in (("A_SCBtn", False), ("A_SCBtnFlashSale", True)):
        for suf, st in (("Normal", "normal"), ("Flyby", "flyby"), ("Pressed", "pressed"), ("Disabled", "disabled")):
            nm = base + suf
            q = b.rect(nm)
            if q and q[3] > 0:
                icon = (lambda d, k, W, H, c, a, lw, _s=sale: _icon_bag(d, k, W, H, c, a, lw, _s))
                if b.put_anim(nm, _neon_icon_button(q[3], q[4], st, icon)):
                    n += 1
    print(f"  menu bar: neon EQL sign + neon shopping bag ({n} button states)")



# ===================================================== pet HP numbers ===
PET_HP_CUR, PET_HP_MAX = 338, 339     # pet current / max HP readouts (used by the inventory Pet tab)
PET_TARGET_HP = 301                   # the pet's target's health % (blank when the pet has no target)
CLICK_THROUGH = "Style_TransparentControl"   # clicks go to the bar underneath (the stock pet labels have it)


def _bar_label(nl, item, eq, text, top, bottom, left, right, l2l, r2l, align, font=2, colr=(255, 255, 255),
               screen_id=None, vcenter=True):
    eqt = f"\t\t<EQType>{eq}</EQType>{nl}" if eq else ""
    return (f'\t<Label item="{item}">{nl}\t\t<ScreenID>{screen_id or item}</ScreenID>{nl}{eqt}'
            f'\t\t<Font>{font}</Font>{nl}\t\t<RelativePosition>true</RelativePosition>{nl}'
            f'\t\t<AutoStretch>true</AutoStretch>{nl}\t\t<TopAnchorToTop>true</TopAnchorToTop>{nl}'
            f'\t\t<BottomAnchorToTop>true</BottomAnchorToTop>{nl}'
            f'\t\t<LeftAnchorToLeft>{str(l2l).lower()}</LeftAnchorToLeft>{nl}'
            f'\t\t<RightAnchorToLeft>{str(r2l).lower()}</RightAnchorToLeft>{nl}'
            f'\t\t<TopAnchorOffset>{top}</TopAnchorOffset>{nl}\t\t<BottomAnchorOffset>{bottom}</BottomAnchorOffset>{nl}'
            f'\t\t<LeftAnchorOffset>{left}</LeftAnchorOffset>{nl}\t\t<RightAnchorOffset>{right}</RightAnchorOffset>{nl}'
            f'\t\t<Text>{text}</Text>{nl}\t\t<TextColor>{nl}\t\t\t<R>{colr[0]}</R>{nl}\t\t\t<G>{colr[1]}</G>{nl}'
            f'\t\t\t<B>{colr[2]}</B>{nl}\t\t</TextColor>{nl}\t\t<NoWrap>true</NoWrap>{nl}'
            f'\t\t<{align}>true</{align}>{nl}' + (f'\t\t<AlignVCenter>true</AlignVCenter>{nl}' if vcenter else '') +
            f'\t\t<FontShadow>true</FontShadow>{nl}\t\t<{CLICK_THROUGH}>true</{CLICK_THROUGH}>{nl}\t</Label>{nl}')


def pet_hp_numbers(b, xml):
    """'current/max' on the pet's health bar, glued to the '/' (current right-
    aligned up to it, max left-aligned after it). The pet window resizes, so the
    group is anchored from the right, just left of the pet's own HP %, away
    from its name. The pet's target's health % on the target bar (number only:
    nothing can hide a '%' when the pet has no target). Both click-through and
    the HP numbers with a toggle in the pet window's right-click menu."""
    n = 0
    for f in sorted(os.listdir(b.dst)):
        if not re.fullmatch(r"EQUI_PetInfoWindow\d*\.xml", f):
            continue
        xf = xml(f)
        if not (xf.has("PIW_PetStatus") and xf.has("PIW_PetRowGauge")):
            continue
        nl = xf.nl
        g = xf.body("PIW_PetRowGauge")
        top = int((re.search(r"<TopAnchorOffset>(-?\d+)", g) or [0, 2])[1])
        bottom = int((re.search(r"<BottomAnchorOffset>(-?\d+)", g) or [0, 16])[1])
        # the pet's own HP % sits at the bar's right end: start left of it
        pct = xf.body("PIW_PetCellPct") if xf.has("PIW_PetCellPct") else ""
        edge = int((re.search(r"<LeftAnchorOffset>(-?\d+)", pct) or [0, 50])[1]) + 4
        MAXW, SL, CURW = 40, 6, 44
        defs = (_bar_label(nl, "NN_PetHPMax", PET_HP_MAX, "", top, bottom, edge + MAXW, edge, False, False, "AlignLeft")
                + _bar_label(nl, "NN_PetHPSlash", None, "/", top, bottom, edge + MAXW + SL, edge + MAXW, False, False,
                             "AlignCenter")
                + _bar_label(nl, "NN_PetHPCur", PET_HP_CUR, "", top, bottom, edge + MAXW + SL + CURW, edge + MAXW + SL,
                             False, False, "AlignRight"))
        items = ["NN_PetHPCur", "NN_PetHPSlash", "NN_PetHPMax"]
        tgt = []
        if xf.has("PIW_PetCellTarget"):
            t_ = xf.body("PIW_PetCellTarget")
            tt = int((re.search(r"<TopAnchorOffset>(-?\d+)", t_) or [0, 19])[1])
            tb = int((re.search(r"<BottomAnchorOffset>(-?\d+)", t_) or [0, 32])[1])
            # right-aligned on the bar's right end, exactly where the pet's own HP
            # number sits on the bar above (number only, see PET_TARGET_HP)
            pl = int((re.search(r"<LeftAnchorOffset>(-?\d+)", pct) or [0, 50])[1])
            pr = int((re.search(r"<RightAnchorOffset>(-?\d+)", pct) or [0, 14])[1])
            pfont = (re.search(r"<Font>(\d+)</Font>", pct) or [0, "3"])[1]
            defs += _bar_label(nl, "NN_PetTargetHP", PET_TARGET_HP, "", tt, tb, pl, pr, False, False, "AlignRight", pfont)
            # its '%', where the pet's own '%' sits on the bar above (always shown)
            ppct = xf.body("NN_Pct_PIW_PetCellPct") if xf.has("NN_Pct_PIW_PetCellPct") else ""
            ql = int((re.search(r"<LeftAnchorOffset>(-?\d+)", ppct) or [0, pr])[1])
            qr = int((re.search(r"<RightAnchorOffset>(-?\d+)", ppct) or [0, 2])[1])
            defs += _bar_label(nl, "NN_PetTargetPct", None, "%", tt, tb, ql, qr, False, False, "AlignLeft", pfont,
                               vcenter="<AlignVCenter>true" in pct)
            tgt = ["NN_PetTargetHP", "NN_PetTargetPct"]
        xf.insert_before_item("PIW_PetStatus", defs)
        for it in items + tgt:
            xf.add_piece("PIW_PetStatus", it)
        # toggles (the pet window honours them: stock 'Show Pet Info' is ID 1)
        win = next((w for w in ("PetInfoWindow",) if xf.has(w)), None)
        if win:
            menus = (f"\t\t<Menus>{nl}\t\t\t<ID>2</ID>{nl}" + "".join(f"\t\t\t<Pieces>{i}</Pieces>{nl}" for i in items)
                     + f"\t\t\t<Text>Show pet HP numbers</Text>{nl}\t\t\t<Default>true</Default>{nl}\t\t</Menus>{nl}")
            # (no toggle for the pet's target's health: always shown - user's call, 2026-12-04)
            xf._put_body(win, xf.body(win).rstrip() + nl + menus + "\t")
        n += 1
    print(f"  pet window: HP current/max glued to the '/', pet's target health %, toggles ({n} layouts)")


# ============================================================= "%" signs ===
# The game has its own '%' pieces in these windows (the modern UI keeps them
# empty and size 0): the window code knows them by ScreenID, so e.g. the
# target's '%' goes away with the target and an empty group slot shows none.
GAME_PCT = {  # file pattern -> (number label, the game's own % piece)
    r"EQUI_PlayerWindow\d*\.xml": [("Player_HPLabel", "Player_HPPercLabel"),
                                    ("Player_ManaLabel", "Player_ManaPercLabel"),
                                    ("Player_FatigueLabel", "Player_FatiguePercLabel")],
    r"EQUI_TargetOfTargetWindow\d*\.xml": [("TargetOfTarget_HPLabel", "TargetOfTarget_HPPercLabel")],
    r"EQUI_GroupWindow\d*\.xml": [(f"GW_HPLabel{i}", f"GW_HPPercLabel{i}") for i in range(1, 12)],
}
# (tested 2026-12-04: a second label borrowing the target window's 'HPPercLabel'
# name is NOT shown / hidden by the window - it only knows its own piece)
SHARED_PCT = {}
# our own '%' only where its number is always there (the pet's own HP %)
OWN_PCT = {r"EQUI_PetInfoWindow\d*\.xml": ["PIW_PetCellPct"],
           # the target window: our own '%' on all four, always shown (user's choice,
           # 2026-12-04: consistent, and the game's piece only exists for health)
           r"EQUI_TargetWindow\d*\.xml": ["Target_HPLabel", "Target_MPNumbers", "Target_FatigueLabel",
                                          "TTargetOfTarget_HPLabel"],
           r"EQUI_PlayerWindow\d*\.xml": ["PW_ExpLabel", "PW_AltAdvLabel"]}       # your own XP / AA %
PCT_W = 12


def _holder(m_all, item):
    for hm in re.finditer(r'<(Screen|Page)\s+item\s*=\s*"([^"]+)"\s*>(.*?)</\1>', m_all, re.S):
        if re.search(r"<Pieces>\s*%s\s*</Pieces>" % re.escape(item), hm.group(3)):
            return hm.group(2)
    return None


def _make_room(xf, item):
    """Move the number box PCT_W left (keeping its width, so '100' still fits)
    and return the % box geometry right after it, or None."""
    body = xf.body(item)
    if "<AlignRight>true" not in body or "<AutoStretch>true" not in body or "<RightAnchorToLeft>true" in body:
        return None
    g = lambda t, d: int((re.search(r"<%s>(-?\d+)" % t, body) or [0, d])[1])
    ro, lo = g("RightAnchorOffset", 0), g("LeftAnchorOffset", 0)
    xf.set(item, "RightAnchorOffset", ro + PCT_W)
    if "<LeftAnchorToLeft>false" in body:            # left edge measured from the right: move it too
        xf.set(item, "LeftAnchorOffset", lo + PCT_W)
    elif lo >= PCT_W:
        xf.set(item, "LeftAnchorOffset", lo - PCT_W)
    xf.set(item, CLICK_THROUGH, "true")
    t2t = re.search(r"<TopAnchorToTop>(\w+)", body)
    b2t = re.search(r"<BottomAnchorToTop>(\w+)", body)
    font = (re.search(r"<Font>(\d+)</Font>", body) or [0, "2"])[1]
    col = re.search(r"<TextColor>\s*(?:<Alpha>\d+</Alpha>\s*)?<R>(\d+)</R>\s*<G>(\d+)</G>\s*<B>(\d+)", body)
    return dict(top=g("TopAnchorOffset", 0), bottom=g("BottomAnchorOffset", 14),
                t2t=(t2t[1] if t2t else "true") == "true", b2t=(b2t[1] if b2t else "true") == "true",
                left=ro + PCT_W, right=ro, font=font, vcenter="<AlignVCenter>true" in body,
                col=tuple(map(int, col.groups())) if col else (240, 240, 240))


def _style_pct(xf, pct, geo):
    xf.anchors(pct, geo["top"], geo["bottom"], geo["left"], geo["right"], geo["t2t"], geo["b2t"], False, False)
    for tag, v in (("Text", "%"), ("Font", geo["font"]), ("NoWrap", "true"), ("AlignLeft", "true"),
                   ("FontShadow", "true"), (CLICK_THROUGH, "true")):
        xf.set(pct, tag, v)
    if geo["vcenter"]:
        xf.set(pct, "AlignVCenter", "true")
    nl, c = xf.nl, geo["col"]
    body = re.sub(r"\s*<TextColor>.*?</TextColor>", "", xf.body(pct), flags=re.S)
    xf._put_body(pct, body.rstrip() + f"{nl}\t\t<TextColor>{nl}\t\t\t<R>{c[0]}</R>{nl}\t\t\t<G>{c[1]}</G>{nl}"
                 f"\t\t\t<B>{c[2]}</B>{nl}\t\t</TextColor>{nl}\t")


def percent_suffixes(b, xml):
    """'%' after percentage readouts: the game's own % pieces where they exist
    (sized, placed after the number, text '%'), our own label for the pet's HP
    %, nothing for the rest (target mana / endurance, target of target: a '%'
    of ours would stay up with no target). Number boxes move left instead of
    shrinking; numbers and '%' let clicks through to the bar."""
    n_game = n_own = 0
    for f in sorted(os.listdir(b.dst)):
        pairs = next((v for k, v in GAME_PCT.items() if re.fullmatch(k, f)), None)
        own = next((v for k, v in OWN_PCT.items() if re.fullmatch(k, f)), None)
        shared = next((v for k, v in SHARED_PCT.items() if re.fullmatch(k, f)), None)
        if not (pairs or own or shared):
            continue
        xf = xml(f)
        nl = xf.nl
        for num, pct in pairs or []:
            if not (xf.has(num) and xf.has(pct)):
                continue
            m_all = xf._masked()
            hn, hp = _holder(m_all, num), _holder(m_all, pct)
            if not hn:
                continue
            geo = _make_room(xf, num)
            if not geo:
                continue
            _style_pct(xf, pct, geo)
            if hp != hn:                                  # the % must live beside its number
                if hp:
                    hb = xf.body(hp)
                    xf._put_body(hp, re.sub(r"[ \t]*<Pieces>\s*%s\s*</Pieces>[ \t]*\r?\n" % re.escape(pct), "", hb))
                xf.add_piece(hn, pct)
            n_game += 1
        for num, sid in shared or []:                   # TEST: borrowed game name
            if not xf.has(num):
                continue
            holder = _holder(xf._masked(), num)
            geo = _make_room(xf, num) if holder else None
            if not geo:
                continue
            pct = f"NN_Pct_{num}"
            xf.insert_before_item(holder, _bar_label(nl, pct, None, "%", geo["top"], geo["bottom"], geo["left"],
                                                     geo["right"], False, False, "AlignLeft", geo["font"], geo["col"],
                                                     screen_id=sid))
            xf.add_piece(holder, pct)
            n_own += 1
        for num in own or []:
            if not xf.has(num):
                continue
            holder = _holder(xf._masked(), num)
            if not holder:
                continue
            geo = _make_room(xf, num)
            if not geo:
                continue
            pct = f"NN_Pct_{num}"
            xf.insert_before_item(holder, _bar_label(nl, pct, None, "%", geo["top"], geo["bottom"], geo["left"],
                                                     geo["right"], False, False, "AlignLeft", geo["font"], geo["col"],
                                                     vcenter=geo["vcenter"]))     # same height as its number
            xf.add_piece(holder, pct)
            n_own += 1
    print(f"  '%': the game's own % pieces on {n_game} readouts (player, group, target of target window), "
          f"ours on {n_own} (target window, pet, XP, AA)")



# ======================================================== hover colour ===
HOVER_TEXT = (206, 150, 255)   # light neon violet: distinct from white text and pink "selected"


def button_hover_colors(b):
    """Clickable text turns light neon violet on mouseover (stock: yellow)."""
    n = 0
    for f in os.listdir(b.dst):
        if not (f.startswith("EQUI_") and f.lower().endswith(".xml")):
            continue
        p = os.path.join(b.dst, f)
        t = open(p, "rb").read().decode("latin-1")
        nl = "\r\n" if "\r\n" in t else "\n"
        add = (f"<UseCustomMouseoverColor>true</UseCustomMouseoverColor>{nl}\t\t<MouseoverColor>{nl}"
               f"\t\t\t<R>{HOVER_TEXT[0]}</R>{nl}\t\t\t<G>{HOVER_TEXT[1]}</G>{nl}"
               f"\t\t\t<B>{HOVER_TEXT[2]}</B>{nl}\t\t</MouseoverColor>")

        def fix(m):
            nonlocal n
            body = m.group(2)
            if "UseCustomMouseoverColor" in body:
                return m.group(0)
            n += 1
            return m.group(1) + body.rstrip() + f"{nl}\t\t{add}{nl}\t" + m.group(3)
        t2 = re.sub(r'(<Button\s+item\s*=\s*"[^"]+"\s*>)(.*?)(</Button>)', fix, t, flags=re.S)
        if t2 != t:
            open(p, "wb").write(t2.encode("latin-1"))
    print(f"  hover text -> light neon violet ({n} buttons)")


# =================================================== difficulty selector ===
DIFF_TEXT = ["0", "I", "II", "III", "IV", "V"]


def _icon_difficulty(level):
    """Lightning ring (broken, forking electric arcs) around a neon-tube numeral."""
    def draw(d, k, W, H, col, accent, lw):
        rng = np.random.default_rng(700 + level)          # same bolts in every state of a level
        cx, cy, R = W / 2, H / 2, W * 0.36
        thin = max(2, int(lw * 0.6))
        for arc in range(3):                               # three bolts with gaps between them
            a0 = arc * 2 * math.pi / 3 + rng.uniform(-0.25, 0.25)
            span = rng.uniform(1.5, 1.8)
            n = int(span / 0.24)
            pts = []
            for i in range(n + 1):                         # hard zig-zag: alternate in / out
                ang = a0 + span * i / n + rng.uniform(-0.05, 0.05)
                kink = (1 if i % 2 else -1) * rng.uniform(0.035, 0.075) * W
                if i in (0, n):
                    kink *= 0.3
                r = R + kink
                pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
            d.line(pts, fill=col, width=max(2, int(lw * 0.85)))          # sharp corners (no joint)
            for _ in range(2):                             # jagged forks
                j = int(rng.integers(1, n))
                bx, by = pts[j]
                out = rng.choice([-1, 1])
                ang = math.atan2(by - cy, bx - cx)
                L = W * rng.uniform(0.08, 0.12)
                p1 = (bx + out * L * 0.45 * math.cos(ang - 0.5), by + out * L * 0.45 * math.sin(ang - 0.5))
                p2 = (bx + out * L * 0.7 * math.cos(ang + 0.45), by + out * L * 0.7 * math.sin(ang + 0.45))
                p3 = (bx + out * L * math.cos(ang - 0.2), by + out * L * math.sin(ang - 0.2))
                d.line([(bx, by), p1, p2, p3], fill=col, width=max(1, int(lw * 0.55)))
                d.ellipse([p3[0] - k, p3[1] - k, p3[0] + k, p3[1] + k], fill=accent)   # spark
        if FONT_BOLD:                                      # numeral, outlined like the EQL sign
            txt = DIFF_TEXT[level]
            size = int(H * 0.40)
            f = ImageFont.truetype(FONT_BOLD, size)
            while d.textlength(txt, font=f) > W * 0.44 and size > 8:
                size -= 1
                f = ImageFont.truetype(FONT_BOLD, size)
            tw = d.textlength(txt, font=f)
            d.text(((W - tw) / 2, (H - size) / 2 - H * 0.05), txt, font=f, fill=(0, 0, 0, 0),
                   stroke_width=max(2, lw // 2 + 1), stroke_fill=col)
    return draw


def neon_difficulty(b):
    """Difficulty selector in the menu-bar button style (dark glass, neon purple,
    lightning ring). Grid in window_pieces11b: 6 levels x 3 states (normal, hover, pressed)."""
    at = b.atlas("window_pieces11b.dds")
    if at is None:
        return
    states = ["normal", "flyby", "pressed"]
    for row, st in enumerate(states):
        for level in range(6):
            at.put(level * 40, 40 + row * 40, _neon_icon_button(40, 40, st, _icon_difficulty(level)))
    print("  difficulty selector: purple neon + lightning rings, 6 levels x 3 states")



#!/usr/bin/env python3
"""
Build release zips:

    python3 package.py "/path/to/EverQuest" --version 1.1.0

  dist/NeonNorrath[Theme]-v<ver>.zip         per color theme: the skin (bag views
                                             for any bag size) + bag customize scripts
  dist/NeonNorrath[Theme]Classic-v<ver>.zip  per color theme: the same skin with the
                                             game's own inventory and bank windows
  (themes: purple = plain "NeonNorrath", Cyan, Toxic, Crimson, Gold, Frost, Black, White)

Skins are built fresh into dist/build (neutral default bag sizes, not yours),
then every file that is byte-identical to the game's own uifiles/default is
left out -- the game falls back to those automatically -- so the zips stay
small and don't redistribute unmodified game files.
"""
import argparse
import filecmp
import os
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import theme  # noqa: E402

THEME_DESC = {
    "purple": "Purple - violet neon with hot pink accents (the original)",
    "cyan": "Cyan - electric cyan neon with electric blue accents",
    "toxic": "Toxic - acid green neon with lime yellow accents",
    "crimson": "Crimson - blood red neon with orange accents",
    "gold": "Gold - amber neon with warm white accents",
    "frost": "Frost - ice blue neon with white accents",
    "black": "Black - graphite neon with white accents on near-black windows",
    "white": "White - white neon with silver accents on light gray windows",
}

COMMON_INSTALL = r"""INSTALL
-------
1. Find your EverQuest folder (the one that contains eqgame.exe).
     Windows example:  C:\Users\Public\Daybreak Game Company\Installed Games\EverQuest
     Linux (Lutris/Wine/Proton): inside the prefix, e.g. .../drive_c/.../EverQuest
2. Open the "uifiles" folder inside it.
3. Copy the "{name}" folder from this zip into "uifiles".
   You should end up with:   EverQuest\uifiles\{name}\EQUI_Animations.xml

ACTIVATE (type in the game's chat box)
--------------------------------------
   /loadskin {name} 1     keep your current window positions
   /loadskin {name} 0     use the skin's designed HUD layout

   Then turn the target indicator off and back on to see the new neon
   target ring (the game keeps the old ring until you do):
   /indicator off
   /indicator on
"""

FEATURES = """FEATURES
--------
- Neon window frames with an outer glow that slowly "breathes"
- Title bars with a drifting nebula, starfield window backgrounds
- Glossy neon buttons, hotbuttons, spell gems, scrollbars, cursors
- Liquid gauge bars: sloshing surface, swirling currents, rising bubbles;
  readable white HP/mana/endurance numbers
- Plasma target ring in neon con colors (visible on snow too)
- Compass with your local time and Norrath time, your location (X: Y: Z:)
  and the zone name. Right-click it to pick which lines show (out of the box:
  the compass and your local time); drag it from anywhere; drag its bottom
  edge to fit the lines you show. (EverQuest's /loc prints Y, X, Z.)
- Pet window: pet health as current/max (right-click the pet window to hide
  it) and your pet's target's health
- HP / mana / endurance numbers with % signs; clicking a number or % on a bar
  targets just like clicking the bar
- Galaxy spellbook with star-chart pages and easy-to-read spell names
- Labelled equipment slots and line-art toolbar icons
"""
FEATURES_BAGS = FEATURES + """- Inventory right-click layouts: "Default - One Bag View" (this skin's bag
  view) or "Default - EQL" (the game's own inventory, in this theme)
"""
FEATURES_CLASSIC = FEATURES + """- Classic edition: the inventory and bank are the game's own windows (same
  layout and buttons), just in neon. No bag scripts, nothing to set up.
  Want the any-bag-size bag views? Get the same theme without "Classic".
"""

FOOTER = """TIPS
----
- Target ring settings live in TargetIndicator.ini. Toggle /indicator off and
  /indicator on in game to reload it after an edit.
- After a game patch, if a window looks wrong, reload the skin. If it is still
  broken, switch back with  /loadskin default_modern 1  and check for an update.

UNINSTALL
---------
   /loadskin default_modern 1     then delete the {name} folder from uifiles.

EverQuest is a registered trademark of Daybreak Game Company LLC. This is a
free fan-made UI skin and is not affiliated with or endorsed by Daybreak.
Licensed under the MIT License (see the project page).
"""

README = ("{name} v{ver} - NeonNorrath, a modern neon UI skin for EverQuest\n"
          "Theme: {theme_desc}\n"
          "======================================================================\n"
          "Made for the EverQuest Legends client (modern UI). Inventory and bank bag\n"
          "views fit your real bags (0-50 slots each): a color-coded bag bar on top\n"
          "and one scrolling, color-coded flow of every bag's slots below.\n\n"
          + COMMON_INSTALL + r"""
FIT IT TO YOUR BAGS (do this once, and again whenever you change bags)
---------------------------------------------------------------------
Out of the box the bag views assume 10-slot bags. To match your real bags:
1. In game type:   /outputfile inventory
   (EverQuest writes  <Character>_<server>-Inventory.txt  in your EverQuest folder)
2. Run the customizer that is INSIDE the {name} folder:
     Windows : double-click  customize_bags.bat
     Linux   : bash customize_bags.sh
   If you have several characters it asks which one. It only reads that file -
   nothing to type, and anything odd in it is safely ignored.
3. Camp to character select and log back in (or type  /loadskin {name} 1 ).

""" + FEATURES_BAGS + "\n" + FOOTER)

README_CLASSIC = ("{name} v{ver} - NeonNorrath Classic, a modern neon UI skin for EverQuest\n"
                  "Theme: {theme_desc}\n"
                  "======================================================================\n"
                  "Made for the EverQuest Legends client (modern UI). Classic edition: the\n"
                  "inventory and bank keep the game's own layout, themed to match.\n\n"
                  + COMMON_INSTALL + "\n" + FEATURES_CLASSIC + "\n" + FOOTER)

def crlf(t):
    return t.replace("\r\n", "\n").replace("\n", "\r\n")


def prune_identical(folder, default_dir):
    """Delete files (recursively) that are byte-identical to the same path in
    the game's default folder; drop folders that end up empty."""
    removed = 0
    for dp, dn, fn in os.walk(folder, topdown=False):
        rel = os.path.relpath(dp, folder)
        ref_dir = default_dir if rel == "." else os.path.join(default_dir, rel)
        ref = {f.lower(): os.path.join(ref_dir, f) for f in os.listdir(ref_dir)} if os.path.isdir(ref_dir) else {}
        for f in fn:
            p = os.path.join(dp, f)
            r = ref.get(f.lower())
            if r and os.path.isfile(r) and filecmp.cmp(p, r, shallow=False):
                os.remove(p)
                removed += 1
        if dp != folder and not os.listdir(dp):
            os.rmdir(dp)
    return removed


def zip_dir(zpath, root, readme_text, folder_name):
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.writestr("README.txt", crlf(readme_text))
        base = os.path.join(root, folder_name)
        for dp, dn, fn in os.walk(base):
            dn.sort()
            for f in sorted(fn):
                full = os.path.join(dp, f)
                arc = os.path.relpath(full, root)
                info = zipfile.ZipInfo.from_file(full, arc)
                if f.endswith((".sh", ".bat")):
                    info.external_attr = (0o755 << 16)
                with open(full, "rb") as fh:
                    z.writestr(info, fh.read(), zipfile.ZIP_DEFLATED)
    return os.path.getsize(zpath)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="1.1.0")
    ap.add_argument("--themes", default="", help="comma list (default: all): " + ",".join(theme.THEMES))
    ap.add_argument("--editions", default="bags,classic", help="comma list: bags (bag views), classic")
    ap.add_argument("game", help="your EverQuest folder (the one containing eqgame.exe and uifiles)")
    a = ap.parse_args()
    if not os.path.isdir(os.path.join(a.game, "uifiles")):
        sys.exit(f"no 'uifiles' folder in {a.game} - is that your EverQuest folder?")
    dist = os.path.join(HERE, "dist")
    stage = os.path.join(dist, "build")
    if os.path.exists(stage):
        shutil.rmtree(stage)
    os.makedirs(stage)
    default_dir = os.path.join(a.game, "uifiles", "default")
    out = []
    themes = a.themes.split(",") if a.themes else list(theme.THEMES)
    # per theme: the bag-view skin and/or the Classic edition
    editions = a.editions.split(",")
    jobs = []
    for t in themes:
        if "bags" in editions:
            jobs.append((t, "NeonNorrath" + theme.SUFFIX[t], README, []))
        if "classic" in editions:
            jobs.append((t, "NeonNorrath" + theme.SUFFIX[t] + "Classic", README_CLASSIC, ["--classic"]))
    for th, name, readme, extra in jobs:
        print(f"building {name} ...", flush=True)
        target = os.path.join(stage, name)
        subprocess.run([sys.executable, os.path.join(HERE, "build.py"), a.game, "--theme", th,
                        "--out", target] + extra, check=True, stdout=subprocess.DEVNULL)
        n = prune_identical(target, default_dir)
        text = readme.format(ver=a.version, name=name, theme_desc=THEME_DESC[th])
        old = os.path.join(target, "NeonNorrath_README.txt")
        if os.path.exists(old):
            os.remove(old)
        open(os.path.join(target, f"{name}_README.txt"), "wb").write(crlf(text).encode("utf-8"))
        z = os.path.join(dist, f"{name}-v{a.version}.zip")
        size = zip_dir(z, stage, text, name)
        files = sum(len(f) for _, _, f in os.walk(target))
        out.append((z, size, files, n))
    for z, size, files, pruned in out:
        print(f"{os.path.basename(z):40s} {size / 1e6:6.1f} MB   {files} files" + (f" ({pruned} identical to default left out)" if pruned else ""))


if __name__ == "__main__":
    main()

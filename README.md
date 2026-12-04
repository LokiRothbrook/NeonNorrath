# NeonNorrath

**A modern neon UI skin for EverQuest, in eight color themes and two editions** — a reimagining of Norrath with glowing neon frames, a drifting nebula, starfield windows and smarter bag views. Made for the **EverQuest Legends** client (modern UI).

![NeonNorrath in game: the bank and inventory bag views, liquid gauge bars and neon hotbars](docs/images/ui-overview.png)

## Downloads

Grab the zip for your favorite theme from the **[Releases](../../releases/latest)** page. Every theme comes in two editions:

- **Bag views**: inventory and bank bag views that fit any bag size, with a one-click customizer.
- **Classic**: the game's own inventory and bank windows, themed to match. Nothing to set up.

| Theme | Bag views | Classic |
|---|---|---|
| Purple: violet + hot pink (the original) | `NeonNorrath` | `NeonNorrathClassic` |
| Cyan: electric cyan + electric blue | `NeonNorrathCyan` | `NeonNorrathCyanClassic` |
| Toxic: acid green + lime yellow | `NeonNorrathToxic` | `NeonNorrathToxicClassic` |
| Crimson: blood red + orange | `NeonNorrathCrimson` | `NeonNorrathCrimsonClassic` |
| Gold: amber + warm white | `NeonNorrathGold` | `NeonNorrathGoldClassic` |
| Frost: ice blue + white | `NeonNorrathFrost` | `NeonNorrathFrostClassic` |
| Black: graphite + white on near-black windows | `NeonNorrathBlack` | `NeonNorrathBlackClassic` |
| White: white + silver on light gray windows | `NeonNorrathWhite` | `NeonNorrathWhiteClassic` |

![The inventory window in all eight themes](docs/images/themes.png)

HP, mana and endurance bars, con colors and the color-coded bag columns look the same in every theme, because their colors carry meaning.

Each zip has a `README.txt` with step-by-step instructions. *(The green "Code → Download ZIP" button gives you the generator source code, not the skin.)*

## Features

- Neon window frames with an outer glow that slowly breathes, plus textured title bars with a drifting nebula
- Seamless nebula-galaxy window backgrounds with a sparse starfield
- Glossy neon buttons, hotbuttons, spell gems, scrollbars, tabs and toolbar icons
- Liquid gauge bars: a slowly sloshing surface, swirling currents and bubbles drifting up through every bar, each bar moving on its own, with white HP/mana/endurance numbers that are easy to read
- An alpha-blended plasma target ring in neon con colors that stays visible on snow
- Neon cursors
- A compass with your **local time** and **Norrath time**, your location (`X: Y: Z:`) and the zone name. Pick which lines show from its right-click menu, drag it from anywhere, and drag its bottom edge to fit
- HP, mana and endurance numbers with **%** signs that line up with their numbers and never get in the way of clicking a bar to target
- Pet window: your pet's health as `current/max` (hide it from the pet window's right-click menu), plus your pet's target's health
- A galaxy spellbook: star-chart pages, glowing spell rings and readable names
- Labelled equipment slots and a designed HUD layout for 720p, 1080p, 1440p and 4K
- **Bag views edition:** inventory and bank bag views that fit **any bag size (0–50 slots)**: a color-coded bag bar plus one scrolling, color-coded grid of every slot, sized to your real bags by a one-click customizer. Pick the inventory style from its right-click menu: **Default - One Bag View** (this skin's bag view) or **Default - EQL** (the game's own inventory, themed)
- **Classic edition:** the game's own inventory and bank windows, same layout and buttons, in neon

### See it in motion

| Liquid gauge bars | Plasma target ring |
|:---:|:---:|
| ![Liquid HP, mana and endurance bars with a sloshing surface and rising bubbles](docs/images/liquid-bars.gif) | ![The neon plasma target ring flowing around a target](docs/images/target-ring.gif) |

| Galaxy spellbook | Bag views for any bag size |
|:---:|:---:|
| ![The galaxy spellbook](docs/images/spellbook.png) | The bank and inventory *Bags* tab at the top of this page show every bag's slots in one color-coded grid, sized to your real bags. |

### Classic edition

The same skin with the game's own inventory and bank windows:

![NeonNorrath Classic: the game's own bank and inventory windows in neon](docs/images/classic.png)

### Neon cursors, in every theme

![Every cursor in all eight themes](docs/images/cursors.png)

## Install

1. Open your EverQuest folder (the one with `eqgame.exe`) and go into **`uifiles`**.
2. Copy the skin folder from the zip into `uifiles`, for example `uifiles\NeonNorrath\`. You can install several themes side by side.
3. In game type `/loadskin NeonNorrath 1` (use your theme's folder name) to keep your window positions, or `/loadskin NeonNorrath 0` to use the designed layout.
4. To see the new neon target ring, type `/indicator off` and then `/indicator on`. The game keeps the old ring until you do.

To uninstall, type `/loadskin default_modern 1` and delete the folder.

### Fit the bag views to your bags

*(Bag views edition only. Classic needs no setup.)*

Out of the box the bag views assume 10-slot bags. To match your real bags:

1. In game type **`/outputfile inventory`**. EverQuest writes `<Character>_<server>-Inventory.txt` in your EverQuest folder.
2. Run the customizer inside your skin folder:
   - **Windows:** double-click `customize_bags.bat`
   - **Linux / Steam Deck:** `bash customize_bags.sh`
3. Camp to character select and log back in (or type `/loadskin NeonNorrath 1` with your theme's folder name).

The customizer only reads EverQuest's own inventory dump, so there is nothing to type and odd values are safely ignored. Run it again whenever you change bags.

## Building from source

The skins are generated, not hand-edited. Every texture is painted procedurally and every layout change is made by the scripts, so the skin can be rebuilt after a game patch.

Requirements: Python 3.9+, [Pillow](https://pypi.org/project/pillow/), NumPy, and ImageMagick (`magick`, used for DDS textures).

```bash
# build straight into your game (uses the game's stock default_modern skin as the base)
python3 build.py "/path/to/EverQuest"                    # NeonNorrath
python3 build.py "/path/to/EverQuest" --theme cyan       # NeonNorrathCyan
python3 build.py "/path/to/EverQuest" --theme cyan --classic   # NeonNorrathCyanClassic
python3 build.py "/path/to/EverQuest" --out somewhere/   # build outside the game

# build every release zip (both editions of every theme) into dist/
python3 package.py "/path/to/EverQuest" --version 1.1.0
```

`/path/to/EverQuest` is the folder that contains `eqgame.exe` and `uifiles`.

| File | Purpose |
|---|---|
| `build.py` | Base pass: copies `default_modern`, recolors the chrome, paints the frames, buttons, gauges and backgrounds |
| `extras.py` | Everything else: glow frames, titles, bag views, spellbook, cursors, target ring, compass, layouts, animations |
| `theme.py` | Color themes: re-maps the purple design palette to each theme as files are written (Black and White also turn the nebula gray) |
| `package.py` | Builds the release zips (leaves out files identical to the game's own) |
| `scripts/` | The bag customizer scripts shipped in every skin |
| `tools/anims.py` | Reads the game's UI animation atlas definitions |

## Changes

See [CHANGELOG.md](CHANGELOG.md) for what changed in each release.

## License

[MIT](LICENSE) for this project's scripts and original artwork. EverQuest and its UI assets belong to Daybreak Game Company LLC. This is a free fan project, not affiliated with or endorsed by Daybreak.

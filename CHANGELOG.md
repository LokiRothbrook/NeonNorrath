# Changelog

## v1.1.0

### Bug fixes
- Clicking your **pet's health bar** targets your pet again. The health numbers we added on top of it were catching the click.
- Clicking **your own health bar** targets you again. The **%** sign was catching the click. The same fix covers every number and % on the target, group and pet bars.
- Target of target health no longer cut off at 100 (it showed `10`).
- Your pet's health reads `2891/2891`, without the gaps around the `/`.
- % signs line up with their numbers (some sat a little low).

### Compass
- Shows your **local time** (in bigger text) and **Norrath time**, as well as your location and the zone name.
- Location reads `X: … Y: … Z: …`, centered under the compass, with room for the biggest zones' coordinates. (EverQuest's `/loc` prints Y, X, Z.)
- Right-click the compass to pick which lines show: location, zone name, Norrath time, local time. Out of the box it shows the compass and your local time.
- Drag the compass from anywhere on it, and drag its bottom edge to fit the lines you show.
- Wider, so the compass's center mark is in the middle.

### Health numbers and %
- Pet window: your pet's health now sits at the right of the bar, clear of the pet's name.
- Pet window: your pet's target's health % on its bar.
- Pet window right-click menu: **Show pet HP numbers**, to hide the health numbers on a narrow pet window.
- Group window: a % after each member's health; empty slots show none.
- % after your XP and AA percentages in the player window.

## v1.0.1
- Two new themes: Black and White.
- New Classic edition of every theme: the game's own inventory and bank windows, themed to match.
- Narrower bank window in the bag-views edition.

## v1.0.0
- First release: six color themes with bag views for any bag size.

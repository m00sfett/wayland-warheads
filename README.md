# Wayland Warheads

<img src="assets/wayland-warheads.png" width="96" align="right" alt="Wayland Warheads icon">

A tiny retro artillery game that lives on top of your taskbar. Tanks sit on a destructible
landscape, drawn as a transparent Wayland overlay right above the panel, and take turns lobbing
shells at each other across your desktop. Play against the CPU, with up to four tanks in any mix of
humans at one keyboard and CPU players from Rookie to Ace, or roll through a six-chapter story
campaign.

The rest of your desktop stays usable: only the ground, the tanks and the HUD bar take clicks.

## Requirements

- A Wayland compositor with `wlr-layer-shell` support: KDE Plasma (KWin), Hyprland, Sway.
  GNOME is not supported.
- Python 3.11+ with PySide6 and numpy, plus layer-shell-qt and Qt Multimedia. On Arch/CachyOS:

```bash
sudo pacman -S pyside6 python-numpy layer-shell-qt qt6-multimedia
```

## Installation

### Arch Linux / CachyOS package

Builds a pacman package from the checkout and installs it, dependencies included:

```bash
git clone https://github.com/m00sfett/wayland-warheads.git
cd wayland-warheads/packaging/arch
makepkg -si
```

Remove it again with `sudo pacman -R wayland-warheads`. To update, pull and run `makepkg -si`
again.

### Any distribution

Install the requirements with your package manager, then:

```bash
make install PREFIX="$HOME/.local"   # just for you
sudo make install                    # system-wide, below /usr/local
```

Both add `wayland-warheads` to `PREFIX/bin` and an entry to the application menu. `make uninstall`
with the same `PREFIX` removes everything again.

### Straight from the clone

No installation needed: the launcher in the repository root works as is, also through a symlink.

```bash
./wayland-warheads
```

## Running

```bash
wayland-warheads                 # you vs. the CPU
wayland-warheads --demo          # CPU vs. CPU
wayland-warheads --screen DP-1   # pick a screen (default: the largest one)
```

The menu entry has a Demo action too. More players, teams, snow and the story campaign are set up
in the options (Esc).

If the keys don't respond, click the ground once. On KDE Plasma the game follows a floating panel
and sits right on top of it.

## Controls

| Key | Action |
|---|---|
| ← / → | barrel angle (0° at the horizon to 90° straight up, down to −15°) |
| ↑ / ↓ | shot power (hold Shift for faster) |
| A / D | drive (limited fuel per turn); player 2 – 4: J / L, F / H, , / . |
| 1 – 9, Tab | weapon: Mini Shell, Shell, Triple Shot, Big Bertha, Quake, Laser, Quake L, Nuke, Interceptors |
| Space / Enter | fire |
| Esc / O | options (pauses the game) |
| M | mute |
| N | new round (story: restart the chapter) |
| S | fast-forward once only CPUs are left |
| B | minimize to the tray |
| Q | quit (asks first) |

All keys except Esc and 1 – 9 can be changed under Options → Controls, several per action.

## How it plays

### Weapons

The bigger weapons unlock after a few rounds (by rounds, by wins, or all open; see Options).

- **Mini Shell** does 100 damage with a direct hit. **Shell**, **Triple Shot** and **Big Bertha**
  hit a little harder the faster they land, and a little harder again when they come down steeply.
  Big Bertha has four shots per round.
- **Quake** and **Quake L** send a wave through the ground that cracks it and lets it sink;
  everyone on it takes fall damage, you too. They only work where they hit the ground: a Quake on a
  tank does nothing, a Quake L on a tank does 3 damage and no wave.
- **Laser** (three shots per round, 70 damage) fires dead straight along the barrel, ignores wind and
  gravity and goes through every tank on its line.
- **Nuke** is armed, not fired: Fire locks angle and power and ends your turn, and on your next turn
  Fire launches it, nothing else. An armed tank can't move, and any hit on it sets the nuke off
  where it stands.
- **Interceptors** (once per round) take a turn too: until your next turn they shoot down the first
  foreign shell that comes close. The Laser gets through.

Damage weakens a tank: its shots reach less far the fewer hit points it has left, down to half the
reach at 0 HP. The Laser keeps its range and loses damage instead, down to half. Armor protects the
hit points and with them the shot strength.

Craters stay, tunnels and overhangs too, and ground with nothing below it falls down after every
blast. The whole flight path stays visible, with a dashed ghost trail of each tank's last shot in
that tank's colour, the Laser's straight beam included; the wind label above it has the same colour.
The HUD shows angle, power and wind of your last shot in small type under the current values.
The other tanks show their fuel left under their health bar.

### Armor

Options → Armor gives every tank extra hit points for a whole match, at the price of weapons:
+50 with either the Nuke or the Interceptors kept, or +100 without both. Armor takes damage before
the hit points and does not come back between rounds; the hit points do. A change waits for the
next match. The HUD shows armor as `+N` next to the hit points, the field as a steel strip above the
health bar. Story mode has its own armor upgrades instead.

### Wind

The wind holds until every tank has had its turn, then changes by at most 2. The HUD shows the
range for the next cycle.

### Driving and dodging

Tanks pick up speed for a moment and roll out when you let go. A run-up gets them over higher
steps, like the rim of a crater, than a standing start. Uphill costs more fuel.

While another tank's shot is in the air you can dodge with your drive keys, using the fuel left
from your turn. Fuel burned dodging is missing from your next turn.

Options → Driving sets how far a tank gets in its turn: Off, Short, Medium (the default) or Long.
Options → Dodging sets the dodge: Turn fuel (as above, the default), Off, or a budget of its own
(Short, Medium, Long) that is full again for every enemy shot and leaves your turn's fuel alone. With
Driving off nobody dodges either. CPU tanks follow the same rules. Options → CPU dodging and
Player dodging (both On by default) switch dodging off for the CPU tanks or for the human players
alone. Story mode keeps its own fuel.

CPU tanks feel out a target with plain shells before they spend the limited weapons, and they drive
under an incoming Quake when they can get there in time, so it lands on the hull. A Quake L they
catch only when the shaking field would cost their side more than the other one.

### Players and teams

Options → Players sets each of the four slots to Human, a CPU level (Rookie to Ace) or Off, and
renames it. Humans take turns at one keyboard, each with their own drive keys.

With three or four tanks you can play in teams (Options → Teams, then pick A or B per player on the
Players page): 2 against 1, 3 against 1 or 2 against 2, humans and CPUs mixed. The teams take turns,
shells hurt teammates too, and the round goes to the last team standing.

### Snow

Snow (Options → Snow) falls with the game's wind and piles up as real ground: explosions throw it
into the air, tracks press it flat, and swinging the barrel wipes it off your tank. Deep snow slows
you down; a drift higher than your tank stops you. Lower the barrel below the horizon towards where
you drive and it works as a plow: it throws the snow above it out of the way. Lower is better, but
on a rise the barrel can dig into the ground and stop you, so raise it a little.

## Story mode

Options → Mode → Story starts a campaign of six chapters on fields three to four screens wide. You
roll in from the left and drive freely in real time, without a fuel limit, towards the flag at the
far end. An enemy that sees you starts a fight in turns as in a battle, and it shoots first. Hills
hide you, so you can sneak up: shoot an enemy that hasn't seen you and it is an ambush, your shot
was the first turn. Anyone else who sees you joins the fight. It ends when the enemies in it are
destroyed, or when you stay out of their sight for two of your turns.

Each chapter has goals, shown at the top: reach the flag, push the supply truck to the depot,
topple the radio masts, destroy every enemy. On the way:

- Crates and fences: drive over them. Rocks and stone walls: shoot them. Barrels: push them, and
  they go up when shot.
- The supply truck: push it, with the barrel kept low on it while you drive.
- Trees and masts: drive into them with the barrel tip high on them, at about 25 to 40 degrees. A
  felled tree bridges a gap.
- Holes are no trap: a barrel dug into a rise rides up instead of stopping you, and after a short
  push the tracks bite over a dirt wall as high as the hull. Rocks, stone walls and taller walls
  need a shell.
- Mines hide under the snow until your plow uncovers them.
- Pickups: repair kit, ammo, armor plate (halves the next two hits), snow chains and scrap.

Enemies: scouts, tanks, patrols that drive back and forth, mortars, bunkers that never move and
the fortress at the end. Wrecks give scrap; between chapters the workshop turns it into a better
engine, armor, fuel tank and plow blade (keys 1 – 4). Every chapter unlocks another weapon (the
last one two).

Options → Story level picks Easy, Medium or Hard. Progress, scrap and upgrades are saved; if your
tank is wrecked, the chapter starts over. N restarts the chapter.

## Options

Esc opens the options and pauses the game. Besides players, teams, snow and the mode there are:
difficulty, terrain (Flat to Insane), pixel level (Fine, Retro, Chunky), how weapons unlock, side
walls, driving, dodging, armor, the ghost trail, effects ("Reduced" turns off flash and screen
shake, for when you are reading or in a call) and the volume.

## Hiding and settings

Click the tray icon to hide the game and click it again to bring it back; the game pauses while it
is hidden. The minimize button in the HUD and B hide it too.

Settings live in `~/.config/wayland-warheads/settings.json`. The sounds are synthesized on first
start, no samples, and cached in `~/.cache/wayland-warheads/`.

## Development

```bash
python3 -m unittest discover -s tests
bin/release-notes --self-test
```

The game logic is Qt-free and covered by the tests; the UI is QML plus a QPainter playfield. Changes
go into [CHANGELOG.md](CHANGELOG.md), and `bin/release-notes <tag>` builds the text of a GitHub
release from it, covering every version since the previous release.

## Status

Releases are on GitHub: the [latest release](https://github.com/m00sfett/wayland-warheads/releases/latest)
is the stable one, betas for testing come as pre-releases.

## License

[GNU Affero General Public License v3.0](LICENSE) or, at your option, any later version. The
bundled Fira Sans Condensed font is under the [SIL Open Font License](assets/fonts/OFL.txt).

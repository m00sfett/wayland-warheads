# Wayland Warheads

<img src="assets/wayland-warheads.png" width="96" align="right" alt="Wayland Warheads icon">

A tiny retro artillery game that sits on top of your taskbar. Two tanks sit on a destructible
landscape drawn as a transparent Wayland overlay right above your taskbar and take turns lobbing
shells at each other, right across your desktop. Play against the CPU, or with up to four tanks
in any mix of humans taking turns at one keyboard and CPU players from Rookie to Ace.

## Requirements

- A Wayland compositor with `wlr-layer-shell` support (KDE Plasma/KWin, Hyprland, Sway).
  GNOME is not supported.
- Python 3.11+, PySide6, numpy and layer-shell-qt. On Arch/CachyOS:

```bash
sudo pacman -S pyside6 python-numpy layer-shell-qt qt6-multimedia
```

## Running

```bash
./wayland-warheads                 # you vs. the CPU (more players under Options → Players,
                                   # the campaign under Options → Mode)
./wayland-warheads --demo          # CPU vs. CPU
./wayland-warheads --screen DP-1   # pick a screen (default: the largest one)
```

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

Tanks pick up speed for a moment and roll out when you let go. A run-up gets them over higher
steps, like the rim of a crater, than a standing start.

While another tank's shot is in the air you can dodge with your drive keys, using the fuel left
from your turn. Fuel burned dodging is missing from your next turn.

The wind holds until every tank has had its turn, then changes by at most 2; the HUD shows the
range for the next cycle. The Nuke is not fired but armed: Fire locks angle and power and ends
your turn, and on your next turn Fire launches it, nothing else. An armed tank can't move, and any
hit on it sets the nuke off where it stands. Interceptors (once per round) also take a turn: until
your next turn they shoot down the first foreign shell that comes close. The Laser gets through.

Shells, Triple Shots and Big Berthas hit a little harder the faster they land, and a little harder
again when they come down steeply.

Quakes only work where they hit the ground. A Quake that lands on a tank does nothing; a Quake L
that lands on one does 3 damage and no wave.

If the keys don't respond, click the ground once. Only the ground, the tanks and the HUD bar take
clicks; everything above stays click-through, so you can keep using your desktop. On KDE Plasma
the game follows a floating panel and sits right on top of it.

With three or four tanks you can play in teams (Options → Teams, then pick A or B per player on the
Players page): 2 against 1, 3 against 1 or 2 against 2, humans and CPUs mixed. The teams take turns,
shells hurt teammates too, and the round goes to the last team standing.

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
topple the radio masts, destroy every enemy. In the way are crates and fences (drive over them),
rocks and stone walls (shoot them), barrels (push them, and they go up when shot) and a truck to
push: keep the barrel low on it while you drive. To topple a tree or a mast, drive into it with
the barrel tip high on it, at about 25 to 40 degrees; a felled tree bridges a gap. Holes are no trap:
a barrel dug into a rise rides up instead of stopping you, and after a short push the tracks bite
over a dirt wall as high as the hull. Rocks, stone walls and taller walls need a shell. Mines hide
under the snow until your plow uncovers them. Pickups: repair kit, ammo, armor plate (halves the next two
hits), snow chains and scrap.

Enemies: scouts, tanks, patrols that drive back and forth, mortars, bunkers that never move and
the fortress at the end. Wrecks give scrap; between chapters the workshop turns it into a better
engine, armor, fuel tank and plow blade (keys 1 – 4). Every chapter unlocks another weapon (the last one two).
Options → Story level picks Easy, Medium or Hard. Progress, scrap and upgrades are saved; if your
tank is wrecked, the chapter starts over. N restarts the chapter.

## Hiding and settings

Click the tray icon to hide the game and click it again to bring it back; the game pauses
while it is hidden. The minimize button in the HUD and B hide it too.

Settings live in `~/.config/wayland-warheads/settings.json`, generated sounds in
`~/.cache/wayland-warheads/`.

## Tests

```bash
python3 -m unittest discover -s tests
bin/release-notes --self-test
```

## Status

Beta.

Release notes are built from [CHANGELOG.md](CHANGELOG.md): `bin/release-notes <tag>` prints the
text for a GitHub release, covering every version since the previous release.

## License

[GNU Affero General Public License v3.0](LICENSE). The bundled Fira Sans Condensed font is under
the [SIL Open Font License](assets/fonts/OFL.txt).

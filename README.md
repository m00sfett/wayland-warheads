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
./wayland-warheads                 # you vs. the CPU (more players under Options → Players)
./wayland-warheads --demo          # CPU vs. CPU
./wayland-warheads --screen DP-1   # pick a screen (default: the largest one)
```

## Controls

| Key | Action |
|---|---|
| ← / → | barrel angle |
| ↑ / ↓ | shot power (hold Shift for faster) |
| A / D | drive (limited fuel per turn); player 2 – 4: J / L, F / H, , / . |
| 1 – 8, Tab | weapon: Mini Shell, Shell, Triple Shot, Big Bertha, Quake, Quake L, Laser, Nuke |
| Space / Enter | fire |
| Esc / O | options (pauses the game) |
| M | mute |
| N | new round |
| Q | quit |

All keys except Esc and 1 – 8 can be changed under Options → Controls, several per action.

While another tank's shot is in the air you can dodge with your drive keys, using the fuel left
from your turn. Fuel burned dodging is missing from your next turn.

If the keys don't respond, click the ground once. Only the ground, the tanks and the HUD bar take
clicks; everything above stays click-through, so you can keep using your desktop. On KDE Plasma
the game follows a floating panel and sits right on top of it.

Settings live in `~/.config/wayland-warheads/settings.json`, generated sounds in
`~/.cache/wayland-warheads/`.

## Tests

```bash
python3 -m unittest discover -s tests
```

## Status

Beta.

## License

[GNU Affero General Public License v3.0](LICENSE). The bundled Fira Sans Condensed font is under
the [SIL Open Font License](assets/fonts/OFL.txt).

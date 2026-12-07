# Wayland Warheads

<img src="assets/wayland-warheads.png" width="96" align="right" alt="Wayland Warheads icon">

A tiny retro artillery game that sits on top of your taskbar. Two pixel tanks sit on a
destructible hill profile drawn as a transparent Wayland overlay right above your taskbar and take turns lobbing shells at each other. Your opponent is the CPU.

## Requirements

- A Wayland compositor with `wlr-layer-shell` support (KDE Plasma/KWin, Hyprland, Sway).
  GNOME is not supported.
- Python 3.11+, PySide6, numpy and layer-shell-qt. On Arch/CachyOS:

```bash
sudo pacman -S pyside6 python-numpy layer-shell-qt
```

## Running

```bash
./wayland-warheads                 # you vs. the CPU
./wayland-warheads --hard          # a sharper-shooting CPU
./wayland-warheads --demo          # CPU vs. CPU
./wayland-warheads --screen DP-1   # pick a screen (default: the largest one)
```

## Controls

| Key | Action |
|---|---|
| ← / → | barrel angle |
| ↑ / ↓ | shot power (hold Shift for faster) |
| A / D | drive (limited fuel per turn) |
| 1 / 2 / 3 | weapon: Shell, Big Bertha, Triple Shot |
| Space | fire |
| N | new round |
| Esc / Q | quit |

If the keys don't respond, click the hill strip once. The strip docks right on top of your
taskbar (it respects the panel's reserved space), so the taskbar stays usable; windows behind
the strip can't be clicked while the game is running.

## Tests

```bash
python3 -m unittest discover -s tests
```

## Status

Beta. No sound yet.

## License

[GNU Affero General Public License v3.0](LICENSE)

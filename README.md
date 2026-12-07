# Wayland Warheads

Kleines Retro-Artilleriespiel für zwischendurch: Zwei Pixel-Panzer stehen auf einem
zerstörbaren Hügelprofil, das als durchsichtiges Overlay direkt über der Taskleiste liegt,
und beschießen sich abwechselnd. Gegner ist die CPU.

*A tiny retro artillery game that lives on top of your KDE Plasma taskbar (Wayland layer-shell).*

## Voraussetzungen

- Wayland-Compositor mit `wlr-layer-shell` (KDE Plasma/KWin, Hyprland, Sway). GNOME geht nicht.
- Python 3.11+, PySide6, numpy, layer-shell-qt. Auf Arch/CachyOS:

```bash
sudo pacman -S pyside6 python-numpy layer-shell-qt
```

## Starten

```bash
./wayland-warheads            # du gegen die CPU
./wayland-warheads --hard     # treffsicherere CPU
./wayland-warheads --demo     # CPU gegen CPU
./wayland-warheads --screen DP-1   # Bildschirm wählen (Standard: der größte)
```

## Steuerung

| Taste | Wirkung |
|---|---|
| ← / → | Rohrwinkel |
| ↑ / ↓ | Schusskraft (Shift = schneller) |
| A / D | fahren (begrenzter Sprit pro Zug) |
| 1 / 2 / 3 | Waffe: Bombe, Dicke Berta, Dreier |
| Leertaste | Feuer |
| N | neue Runde |
| Esc / Q | beenden |

Falls die Tasten nicht reagieren: einmal auf den Hügelstreifen klicken. Solange das Spiel
läuft, verdeckt der Streifen die Taskleiste und nimmt deren Klicks an.

## Tests

```bash
python3 -m unittest discover -s tests
```

Status: Beta. Kein Sound.

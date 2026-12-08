# Changelog

## 0.2.0 — 2026-12-08 (beta)

- Up to four tanks per match. A new options page, Players, sets each slot to Human, a CPU level
  (Rookie to Ace) or Off, and lets you rename it. Changes start with the next match.
- Local hot-seat: several humans take turns at the same keyboard. Each player has their own pair
  of drive keys (P1 A/D, P2 J/L, P3 F/H, P4 , and .), all rebindable.
- Dodging: while someone else's shot is in the air, every other tank may drive out of the way with
  the fuel left from its own turn. Whatever you burn dodging is missing from your next turn; the
  turn after that starts with a full tank again. CPU tanks dodge too, more often the better they are.
- New weapon: Laser (key 7, one per round, from round 4). It fires dead straight along the barrel,
  ignores wind and gravity, stops at the ground without hurting it and goes through tanks:
  60 damage on a hit, 30 on a graze, for every tank on its line. The Nuke moves to key 8.
- Wind holds for a whole turn cycle (until every tank has had its turn) and then changes by at most
  2. The HUD shows the possible range for the next cycle.
- The Nuke is armed, not fired: Fire locks angle and power and ends your turn; on your next turn
  you can only launch it, by hand. An armed tank can't drive or dodge and shows a warning, and any
  hit on it sets the nuke off where it stands.
- New: Interceptors (key 9, one per round, from round 6). Raising them takes your turn; until your
  next turn they shoot down the first foreign shell that comes within blast range. Lasers get
  through. CPUs raise them against an armed nuke.
- The barrel aims up to 15° below the horizon. The angle reads 0° at the horizon and 90° straight
  up on either side, negative below.
- Shell, Triple Shot and Big Bertha hit harder the faster they land (×0.85 to ×1.15) and up to
  12 % harder again when they come down steeply.
- Once no human is left alive, S fast-forwards the rest of the round at six times the speed.
- The ground around each starting spot now eases into the landscape instead of ending in a step,
  so you can drive off it.
- Trails of knocked-out tanks disappear.
- The HUD shows the tank whose turn it is (or your own) on the left and everyone else on the right,
  each with health, CPU level and wins. The last tank standing wins the round.

## 0.1.0 — 2026-12-08 (beta)

- Full-screen battlefield: shells fly across the whole monitor. Only the ground, the tanks and the
  HUD catch clicks; the sky stays click-through. Shots above the screen get a marker on the top edge.
- Follows Plasma's floating panel live (KWin script over D-Bus) and always sits right on top of it.
- New HUD bar under the battlefield and an options panel (difficulty, terrain, pixel level, unlocks,
  side walls, ghost trail, effects, volume); settings are saved in `~/.config/wayland-warheads/`.
- Five CPU levels from Rookie to Ace. Even Ace never hits for sure.
- Real bitmap terrain: craters remove the ground and its grass, tunnels and overhangs stay.
  Four terrain styles from Flat to Insane.
- Seven weapons: Mini Shell (one-shot kill on a direct hit), Shell, Triple Shot, Big Bertha,
  Quake and Quake L (a wave runs through the ground, cracks it and lets it sink; everyone on it
  takes fall damage, you too) and the Nuke.
  Bigger weapons unlock after a few rounds (by rounds, by wins or all open).
- The whole flight path stays visible, plus a faint ghost trail of your last shot with the wind
  it was fired in.
- Ground that has nothing left below it falls down after every blast.
- Every weapon looks and sounds different in flight and on impact; weapons are on keys 1–7.
- Free key bindings in the options (Controls), several keys per action. Space and Enter fire by
  default; Esc always opens the options.
- Bigger tanks with a longer barrel; three pixel levels (Fine, Retro, Chunky).
- Tanks climb steps and steep slopes (uphill costs more fuel) instead of getting stuck.
- Fixed: a tank sometimes refused to drive after switching windows (a key release got lost).
- Effects: muzzle flash, smoke, sparks, burning wrecks, screen shake, dust, and a nuke with flash,
  mushroom cloud, fireball, shock wave and falling ash. "Reduced" turns off flash and shake.
- Sound: every effect is synthesized at start-up, no samples. Volume slider and mute (M).
- Removed `--hard`; pick the difficulty in the options panel.

## 0.0.4 — 2026-12-07 (beta)

- Bigger, more detailed tanks (15 × 7 px with wheels, shaded hull and a thicker barrel); hit box, blast reach and muzzle position scale with them.
- Health bar and turn marker moved above the barrel so they never overlap it.

## 0.0.3 — 2026-12-07 (beta)

- The battlefield now sits on top of the taskbar instead of covering it; the taskbar stays visible and usable.
- Finer pixels (2× instead of 3× scaling), taller and wider playfield, slightly stronger shots to cover it.
- Larger HUD font.

## 0.0.2 — 2026-12-07 (beta)

- Everything is in English now: in-game HUD, messages, weapon names, README.
- Licensed under the GNU AGPL v3.
- Pixel-art app icon (`assets/wayland-warheads.png`).

## 0.0.1 — 2026-12-07 (beta)

- First playable version: Wayland layer-shell overlay sitting on top of the taskbar.
- Destructible pixel terrain, wind, fall damage, three weapons (Shell, Big Bertha, Triple Shot).
- CPU opponent that simulates its shots and gets more accurate with every shot; `--hard`, `--demo`, `--screen`.

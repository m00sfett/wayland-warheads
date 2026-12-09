# Changelog

## 0.7.0 — 2026-12-09

- Mini Shell: a direct or near-direct hit now does 100 damage instead of 999, so it still kills a
  plain 100-HP tank but not an armored one or a big story enemy (#25).
- Laser: 70 damage on a direct hit instead of 60, and three shots per round instead of one, in
  battles and in story mode (#26).
- Big Bertha: four shots per round instead of two, in battles and in story mode.
- Ghost trails and the wind label above them take the colour of the tank that fired, so several
  trails on the field can be told apart (#22). The Laser leaves its straight beam as a dashed trail
  in the same way (#27).
- The HUD shows angle, power and wind of your last shot under the current values, also after a
  new round (#23).
- The other tanks in the HUD show how much fuel they have left, under their health bar.
- Damaged tanks shoot weaker: the reach of every projectile shrinks with the tank's health, down
  to half at 0 HP. The Laser keeps its speed and loses damage instead, down to half at 0 HP.
  Health counts against the tank's own maximum, armor does not count. Applies in battles and in
  story mode, and the CPU aims with it (#29).
- New options Driving (Off, Short, Medium, Long: 40, 80 or 160 px of fuel per turn) and Dodging
  (Turn fuel, Off, or an own Short, Medium or Long budget per enemy shot). The defaults keep the old
  behaviour; CPU tanks follow the same rules; story mode keeps its own fuel (#20).
- New options CPU dodging and Player dodging (On/Off, both On by default) switch dodging off for
  CPU tanks or for human players alone, in battles (#32).
- New option Armor: +50 extra hit points for the whole match, keeping either the Nuke or the
  Interceptors, or +100 with neither. Armor takes damage first and does not come back between
  rounds. Battle mode only (#21).
- CPU tanks feel out a target with plain shells first and spend their limited weapons only once a
  shell has landed, chosen by how close it came, the hit points and the distance (#18).
- CPU tanks drive under an incoming Quake when they can get there in time, so it lands on the hull;
  a Quake L they catch only when the shaking field would hurt their side more, or kill them (#24).

## 0.6.1 — 2026-12-09

- License clarified: AGPL-3.0 or, at your option, any later version (README and the Arch package
  metadata).

## 0.6.0 — 2026-12-09

- Installation: `make install` puts the game, a `wayland-warheads` command, a menu entry with a Demo
  action and the icon below `PREFIX` (default `/usr/local`, `PREFIX="$HOME/.local"` for one user);
  `make uninstall` removes them again.
- Arch Linux / CachyOS: `packaging/arch/PKGBUILD` builds a pacman package from the checkout
  (`makepkg -si`), with all dependencies.
- The README is rewritten: installation, how the weapons, wind, teams and snow work, the story mode
  and all options in one place.
- The header of beta release notes points to the installation options in the README instead of
  only the launcher in the clone.

## 0.5.1 — 2026-12-09

- Holding Tab or Shift+Tab no longer spins through the weapon list: each press switches one weapon
  (#9).
- The click-through area of the overlay can no longer keep the shape of an earlier battlefield
  after a new round or chapter (#10).
- A test now pins down that stone stays impassable when the tracks bite over a dirt wall (#8, not
  reproducible).

## 0.5.0 — 2026-12-08

- Story mode (Options → Mode): a campaign of six chapters on fields three to four screens wide. You
  drive freely in real time; an enemy that sees you starts a fight in turns, and shooting one that
  hasn't seen you is an ambush. Fights end when the enemies in them are gone or you stay out of
  their sight for two turns.
- Chapter goals: reach the flag, push the supply truck to the depot, topple radio masts, destroy
  every enemy. Crates and fences break under the tracks, rocks and walls need shells, barrels go
  up, trees and masts topple when you push the barrel high against them, and a felled tree bridges
  a gap. Mines hide under the snow until the plow uncovers them.
- Enemies: scouts, tanks, patrols, mortars, bunkers and a fortress. Pickups: repair kit, ammo,
  armor plate, snow chains and scrap. Scrap from wrecks buys engine, armor, fuel tank and plow
  blade upgrades in the workshop between chapters. Every chapter unlocks another weapon,
  the last one two.
- Story level Easy, Medium or Hard; progress, scrap and upgrades are saved.
- Holes are no trap in the story: a barrel dug into a rise rides up instead of stopping the tank, and
  after a short push the tracks bite over a dirt wall as high as the hull. Rocks, stone walls and
  anything taller still need a shell, and the game says so.

## 0.4.0 — 2026-12-08

- Driving gets easier: tanks speed up over a fraction of a second and roll out briefly when you let
  go. With a run-up they climb steps up to half a tank high, so they get out of craters; from a
  standing start the old limit applies.
- Snow no longer traps you: the tracks push through snow up to the top of the hull, which slows the
  tank and costs a little fuel. Only a drift higher than the tank stops it.
- The barrel plows: aim it below the horizon towards where you drive and it throws the snow above
  it out of the way. On a rise its tip can dig into the ground and stop the tank until you raise it.

## 0.3.1 — 2026-12-08

- CPUs no longer freeze the game for a moment when their turn starts: the search for their shot is
  spread over the thinking pause instead of running in one frame.
- New round (N) during a running round no longer counts as a played round, so it can't be used to
  unlock weapons early.
- CPUs check every shell of their shot against their own tank too, not only against teammates: the
  outer shells of a Triple Shot and aim noise no longer land on the shooter itself.
- Snowflakes are drawn in one call per frame instead of one per flake.
- Internal: the code is split into modules (world, weapons, snow, cpu, combat, controls, settings,
  render, sound, panel) and the QML into components (HUD, options pages, quit dialog); the tests
  are sorted by topic. No change in how the game plays.

## 0.3.0 — 2026-12-08 (beta)

- Team matches: under Options → Teams choose Sides (team A starts on the left, team B on the right) or
  Mixed. Every player slot gets team A or B on the Players page (click or T): 2 against 1, 3 against 1,
  2 against 2. Teams need at least three tanks and both teams filled, otherwise it is everyone for
  themselves. The teams take turns, and within a team its tanks take turns. The round ends when only
  one team is left, and every member of that team scores.
- Friendly fire is on: shells hurt teammates like anyone else. Interceptors only stop enemy shells.
  CPUs only aim at enemies, avoid shots that would land next to a teammate and don't fire the laser
  through one. Tanks show an A or B badge next to their health bar, and the HUD lists them by team.
- Snow (Options → Snow: Off, Light, Medium, Heavy). It falls with the game's wind: calm air lets it
  drop straight, strong wind brings gusts, slanting flakes and blows snow off the crests. Each round
  starts with a thin layer that keeps growing, up to about one tank height. Snow is real ground:
  shells stop on it, and explosions throw it into the air, from where it drifts back down. Tracks
  press it flat, the laser melts it, earth from craters leaves it brown, and it falls with the ground
  when that caves in. Snow settles on the tanks too; swinging the barrel wipes it off.
- Quitting asks first: Q and Quit game show Keep playing / Quit, and the game pauses meanwhile.
  Enter or Q quits, Esc or a click on the battlefield keeps playing.
- Weapon keys reordered: Laser moves from key 7 to key 6, Quake L from key 6 to key 7.
- Quake L unlocks in round 5 instead of round 6; Nuke and Interceptors stay together in round 6.
- A quake only works where it hits the ground. On a tank, Quake does nothing and Quake L does 3
  damage. The CPU aims its quakes beside the target instead of onto it.
- Minimize: a tray icon shows and hides the game with one click; the new HUD button and B (rebindable)
  hide it too. The game pauses while hidden.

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
- Wind holds for a whole turn cycle (until every tank has had its turn) and then changes by
  at most 2. The HUD shows the possible range for the next cycle.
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

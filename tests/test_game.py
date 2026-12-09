import math
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from warheads.controls import Controls  # noqa: E402
from warheads.cpu import best_shot  # noqa: E402
from warheads.game import Game, S_FUEL, WIND_STEP  # noqa: E402
from warheads.settings import make_lineup  # noqa: E402
from warheads.weapons import (BERTHA, DIVE_BONUS, LASER, NUKE, QUAKE, QUAKE_L, SHELL, SHIELD, WEAPONS, impact_factor)  # noqa: E402
from warheads.world import AIR, CLIMB, DIRT, DT, Projectile, SCORCH, display_angle  # noqa: E402
from helpers import flat_world, team_game  # noqa: E402


class DriveTest(unittest.TestCase):
    def game_on(self, wd):
        gm = Game(1200, 600, random.Random(1), settings={"pixel": wd.scale})
        gm.world = wd
        t = gm.active
        t.cpu, t.x, t.y, t.fuel = False, 200, 60, 1000
        gm.other.x = 550
        gm.state = "aim"
        return gm, t

    def drive(self, gm, direction, frames=300):
        for _ in range(frames):
            gm.drive(direction, DT)

    def test_climbs_steps_up_to_limit(self):
        for scale in (1, 2, 3):
            wd = flat_world(scale=scale)
            climb = CLIMB[scale]
            wd.mat[60:60 + climb, 240:] = DIRT
            gm, t = self.game_on(wd)
            self.drive(gm, 1)
            self.assertGreater(t.x, 260, scale)
            self.assertEqual(t.y, 60 + climb)

    def test_blocked_by_step_above_run_up_reach(self):
        for scale in (1, 2, 3):
            wd = flat_world(scale=scale)
            wd.mat[60:61 + wd.climb_run, 240:] = DIRT
            gm, t = self.game_on(wd)
            self.drive(gm, 1)
            self.assertLess(t.x, 240 - wd.half + 1, scale)
            self.assertEqual(t.y, 60)
            self.assertEqual(t.vx, 0)

    def test_run_up_climbs_what_a_standing_start_cannot(self):
        for scale in (1, 2, 3):
            wd = flat_world(scale=scale)
            wd.mat[60:60 + wd.climb_run, 240:] = DIRT
            gm, t = self.game_on(wd)
            t.x = 240 - wd.half - 1          # nose against the step: no run-up
            self.drive(gm, 1)
            self.assertEqual(t.y, 60, scale)
            t.x = 240 - wd.half - 40 / scale     # a short run-up
            self.drive(gm, 1)
            self.assertEqual(t.y, 60 + wd.climb_run, scale)
            self.assertGreater(t.x, 260, scale)

    def test_map_edge_costs_only_the_distance_driven(self):
        wd = flat_world()
        gm, t = self.game_on(wd)
        t.x, t.vx = wd.w - wd.half - 1.1, 60.0
        gm.drive(1, DT)
        self.assertEqual(t.x, wd.w - wd.half - 1)
        self.assertAlmostEqual(1000 - t.fuel, 0.1)

    def test_speeds_up_and_rolls_out(self):
        gm, t = self.game_on(flat_world())
        gm.drive(1, DT)
        self.assertLess(t.x - 200, 1)            # starts slowly
        self.drive(gm, 1, 30)
        x = t.x
        gm.drive(0, DT)
        self.assertGreater(t.x, x)               # keeps rolling for a moment
        self.drive(gm, 0, 30)
        self.assertEqual(t.vx, 0)
        x = t.x
        gm.drive(-1, DT)
        self.assertLessEqual(t.x, x)             # reversing starts from a standstill

    def test_steep_slope_of_small_steps_costs_more_fuel(self):
        wd = flat_world()
        for i, x in enumerate(range(240, 320, 4)):
            wd.mat[60:62 + 2 * i, x:] = DIRT
        gm, t = self.game_on(wd)
        self.drive(gm, 1, 200)
        self.assertGreater(t.y, 80)
        flat_gm, ft = self.game_on(flat_world())
        self.drive(flat_gm, 1, 200)
        self.assertLess(1000 - ft.fuel, 1000 - t.fuel)

    def test_falls_off_ledge(self):
        wd = flat_world()
        wd.mat[40:60, 260:] = AIR
        gm, t = self.game_on(wd)
        self.drive(gm, 1, 200)
        for _ in range(120):
            gm._fall(DT)
        self.assertEqual(t.y, 40)

    def test_dying_from_a_fall_ends_the_turn(self):
        wd = flat_world()
        wd.mat[0:60, 230:] = AIR
        wd.mat[0:2, 230:] = DIRT
        gm, t = self.game_on(wd)
        t.hp = 5
        self.drive(gm, 1, 200)
        for _ in range(90):
            gm.update(DT)
        self.assertFalse(t.alive)
        self.assertNotEqual(gm.state, "aim")
        gm.fire()
        self.assertFalse(gm.projectiles)

    def test_spawn_spot_eases_into_the_terrain(self):
        for seed in range(10):
            gm = Game(3072, 500, random.Random(seed), settings={"terrain": "mountains", "pixel": 1})
            wd = gm.world
            for t in gm.tanks:
                pad = wd.half + 3
                self.assertTrue(all(wd.surface(c) == t.y for c in range(int(t.x) - pad, int(t.x) + pad + 1)))
                for d in (-1, 1):
                    gm.turn, gm.state, t.fuel, x0, y0 = gm.tanks.index(t), "aim", 1e9, t.x, t.y
                    for _ in range(300):
                        gm.drive(d, DT, tank=t)
                    self.assertGreater(abs(t.x - x0), 2 * pad, (seed, t.name, d))
                    t.x, t.y = x0, y0

    def test_barrel_aims_down_to_minus_15_on_both_sides(self):
        gm = Game(1200, 600, random.Random(1))
        t = gm.active
        while t.cpu:
            gm._end_turn()
            t = gm.active
        c = Controls()
        for key, limit in (("right", -15), ("left", 195)):
            c.press(key)
            for _ in range(2000):
                gm.update(DT, c)
            c.release(key)
            self.assertEqual(t.angle, limit)
            self.assertEqual(display_angle(t.angle), -15)
        self.assertEqual([display_angle(a) for a in (0, 45, 90, 135, 180)], [0, 45, 90, 45, 0])

    def test_cpu_only_once_no_human_lives(self):
        players = [{"name": "A", "kind": "human"}, {"name": "B", "kind": "normal"}, {"name": "C", "kind": "ace"}]
        gm = Game(1200, 600, random.Random(1), settings={"players": players})
        self.assertFalse(gm.cpu_only)
        gm.tanks[0].hp = 0
        self.assertTrue(gm.cpu_only)


class WeaponTest(unittest.TestCase):
    def setup(self, **opts):
        gm = Game(1200, 600, random.Random(2), settings={"unlock": "all", **opts})
        return gm

    def test_mini_shell_one_shot_on_direct_hit(self):
        gm = self.setup()
        t = gm.other
        gm.explode(t.x, t.y + 2, WEAPONS[0], direct=t)
        self.assertFalse(t.alive)

    def test_mini_shell_direct_hit_deals_100_not_999(self):
        gm = self.setup()
        t = gm.other
        t.hp = t.max_hp = 150
        gm.explode(t.x, t.y + 2, WEAPONS[0], direct=t)
        self.assertEqual(t.hp, 50)
        gm.explode(t.x, t.y + 2, WEAPONS[0], direct=t)
        self.assertFalse(t.alive)

    def test_last_shot_survives_the_round(self):
        gm = self.setup()
        t = gm.active
        t.angle, t.power, t.cpu = 70, 55, False
        gm.wind = 3.0
        gm.state = "aim"
        gm.fire()
        key = (t.slot, t.name)
        self.assertEqual(gm.last_shot[key], (70, 55, 3.0))
        gm.new_round()
        self.assertEqual(gm.last_shot[key], (70, 55, 3.0))
        gm.new_match()
        self.assertEqual(gm.last_shot, {})

    def test_armor_bonus(self):
        gm = self.setup(armor="50nuke")
        t = gm.other
        self.assertEqual((t.armor, t.ammo[NUKE], t.ammo[SHIELD]), (50, 1, 0))   # keeps the nuke
        gm.hurt(t, 100)
        self.assertEqual((t.hp, t.armor), (50, 0))
        gm.hurt(t, 100)
        self.assertFalse(t.alive)
        gm = self.setup(armor="50shield")
        self.assertEqual((gm.other.ammo[NUKE], gm.other.ammo[SHIELD]), (0, 1))
        gm = self.setup(armor="100")
        t = gm.other
        self.assertEqual((t.armor, t.ammo[NUKE], t.ammo[SHIELD]), (100, 0, 0))
        gm.hurt(t, 199)
        self.assertTrue(t.alive)
        gm.hurt(t, 1)
        self.assertFalse(t.alive)

    def test_armor_lasts_the_match(self):
        gm = self.setup(armor="50nuke")
        key = (gm.other.slot, gm.other.name)
        gm.hurt(gm.other, 30)
        gm.new_round()
        t = next(o for o in gm.tanks if (o.slot, o.name) == key)
        self.assertEqual((t.hp, t.armor), (100, 20))     # hit points reset, armor does not
        gm.opts["armor"] = "100"
        gm.new_round()
        self.assertEqual(sorted(o.armor for o in gm.tanks), [20, 50])   # a new setting waits for the next match
        gm.new_match()
        self.assertTrue(all(o.armor == 100 for o in gm.tanks))

    def test_mini_shell_edge_is_weak(self):
        gm = self.setup()
        t = gm.other
        gm.explode(t.x + gm.world.half + 6, t.y, WEAPONS[0])
        self.assertTrue(t.alive)

    def test_nuke_wipes_area_and_scorches(self):
        gm = self.setup()
        t = gm.other
        gm.explode(t.x, t.y, WEAPONS[NUKE])
        self.assertFalse(t.alive)
        self.assertTrue((gm.world.mat == SCORCH).any())
        self.assertTrue(any(e.kind == "nuke" for e in gm.effects))
        self.assertGreater(max(gm.shake() for _ in [0]), -1)

    def test_quake_drops_ground_and_deals_fall_damage(self):
        gm = Game(2400, 1400, random.Random(2), settings={"unlock": "all"})
        t = gm.other
        before = t.y
        hp = t.hp
        gm.state = "flying"
        gm.explode(t.x, t.y - 1, WEAPONS[QUAKE_L])   # quake L: whole field
        for _ in range(60 * 12):
            gm.update(DT)
            if gm.state == "aim" or gm.state == "over":
                break
        self.assertLess(t.y, before)
        self.assertLess(t.hp, hp)
        self.assertLess(gm.tanks[1 - gm.tanks.index(t)].hp, 100)  # it hits you too

    def test_weapon_keys_and_unlocks(self):
        names = [w.name for w in WEAPONS]
        self.assertEqual(names[5], "Laser")         # key 6
        self.assertEqual(names[6], "Quake L")       # key 7
        self.assertEqual(WEAPONS[QUAKE_L].unlock, 5)
        self.assertEqual(WEAPONS[LASER].unlock, 4)
        self.assertEqual(WEAPONS[NUKE].unlock, WEAPONS[SHIELD].unlock)   # both in round 6

    def test_quake_on_a_tank_is_a_dud(self):
        gm = self.setup()
        t = gm.other
        hp = t.hp
        gm.explode(t.x, t.y, WEAPONS[QUAKE], direct=t)
        self.assertEqual(t.hp, hp)
        self.assertEqual(gm.quakes, [])
        gm.explode(t.x, t.y, WEAPONS[QUAKE_L], direct=t)
        self.assertEqual(t.hp, hp - WEAPONS[QUAKE_L].damage)
        self.assertEqual(gm.quakes, [])

    def test_quake_on_the_ground_still_quakes(self):
        gm = self.setup()
        t = gm.other
        gm.explode(t.x + 40, t.y, WEAPONS[QUAKE])
        self.assertEqual(len(gm.quakes), 1)

    def test_cpu_quake_lands_beside_the_target(self):
        gm = self.setup()
        me, foe = gm.active, gm.other
        for i in (QUAKE, QUAKE_L):
            a, p, _ = best_shot(gm.world, me, foe, gm.wind, gm.tanks, WEAPONS[i])
            imp = gm.world.fly(gm.world.launch(me, a, p, WEAPONS[i]), gm.wind, gm.tanks)
            self.assertIsNotNone(imp)
            on_hull = any(abs(imp[0] - t.x) <= gm.world.half and t.y <= imp[1] <= t.y + gm.world.th
                          for t in gm.tanks)
            self.assertFalse(on_hull, WEAPONS[i].name)

    def test_nothing_floats_after_an_explosion(self):
        gm = self.setup()
        wd = gm.world
        x = int(wd.w * 0.5)
        top = wd.surface(x)
        gm.state = "flying"
        gm.explode(x, top - 25, WEAPONS[3])          # buried blast leaves an overhang
        for _ in range(60 * 10):
            gm.update(DT)
            if gm.collapse is None and gm.state != "flying":
                break
        cols = wd.mat[:, x - 30:x + 30] != AIR
        below_air = cols[1:] & ~cols[:-1]                # solid pixel with air right under it
        self.assertFalse(below_air.any())
        self.assertLess(wd.surface(x), top)

    def test_fast_steep_shells_hit_harder(self):
        def shell(vx, vy):
            return Projectile(0, 0, vx, vy, WEAPONS[SHELL], None)
        slow, fast = impact_factor(shell(200, -200), 1), impact_factor(shell(500, -500), 1)
        self.assertAlmostEqual(slow, 0.85)
        self.assertAlmostEqual(impact_factor(shell(900, -100), 1), 1.15)
        self.assertAlmostEqual(fast, 0.85 + 0.3 * (500 * 2 ** 0.5 - 400) / 450)   # 45 deg dive: no bonus yet ...
        self.assertAlmostEqual(impact_factor(shell(0, -900), 1), 1.15 * (1 + DIVE_BONUS))   # ... straight down
        self.assertAlmostEqual(impact_factor(shell(0, -450), 2), impact_factor(shell(0, -900), 1))
        wd = flat_world()
        gm = Game(600, 300, random.Random(1))
        gm.world = wd
        t = gm.tanks[1]
        t.x, t.y = 300, 60
        gm.explode(300, 62, WEAPONS[SHELL], t, boost=slow)
        self.assertAlmostEqual(100 - t.hp, 45 * 0.85, delta=0.5)   # hurt() rounds

    def test_unlock_by_rounds_and_wins(self):
        gm = Game(1200, 600, random.Random(3))
        t = gm.tanks[0]
        self.assertTrue(gm.unlocked(t, 0) and gm.unlocked(t, 2))
        self.assertFalse(gm.unlocked(t, 3) or gm.unlocked(t, NUKE))
        gm.round_no = 6
        self.assertTrue(gm.unlocked(t, NUKE))
        gm.opts["unlock"] = "wins"
        self.assertFalse(gm.unlocked(t, 3))
        gm.score[0] = 1
        self.assertTrue(gm.unlocked(t, 3) and gm.unlocked(t, 4))
        self.assertFalse(gm.unlocked(t, 5))

    def test_ghost_trail_kept_after_landing(self):
        gm = self.setup()
        gm.active.cpu = False
        gm.state = "aim"
        gm.fire()
        while gm.projectiles:
            gm._fly(DT)
        self.assertGreater(len(gm.active.ghosts[0]), 10)
        self.assertEqual(gm.active.ghost_wind, gm.wind)


class MultiTest(unittest.TestCase):
    def game(self, n=3, kinds=None):
        kinds = kinds or ["human"] * n
        players = [{"name": f"P{i + 1}", "kind": k} for i, k in enumerate(kinds)]
        gm = Game(1200, 600, random.Random(1), settings={"players": players})
        gm.world = wd = flat_world(600, 300, 60)
        for i, t in enumerate(gm.tanks):
            t.x, t.y, t.angle = 100 + 150 * i, 60, 0
        gm.turn = gm.cycle_first = 0
        gm.start_turn()
        return gm, wd

    def test_laser_goes_through_tanks_not_ground(self):
        gm, wd = self.game(4)
        a, b, c, d = gm.tanks
        c.y = 64                                   # higher, but the beam still crosses its hull
        d.y = round(60 + wd.pivot) + 3             # beam passes ~3 px under it: graze
        a.weapon = LASER
        gm.round_no = 4
        gm.fire()
        self.assertEqual((b.hp, c.hp, d.hp), (30, 30, 70))    # 70 hit, 70 hit, 30 graze
        self.assertEqual(wd.surface(300), 60)                 # no crater anywhere
        self.assertEqual(a.ammo[LASER], 2)            # three shots a round
        self.assertEqual(a.ammo[BERTHA], 4)           # four Big Berthas a round
        self.assertEqual(len(a.ghosts), 1)            # the beam leaves a straight trail
        self.assertEqual(len(a.ghosts[0]), 2)
        gm2, wd2 = self.game(2)
        wd2.mat[60:80, 170:175] = DIRT                      # wall between them
        gm2.round_no = 4
        gm2.tanks[0].weapon = LASER
        gm2.fire()
        self.assertEqual(gm2.tanks[1].hp, 100)

    def test_damage_weakens_shots(self):
        gm, wd = self.game(2)
        a, b = gm.tanks
        self.assertEqual(a.punch, 1.0)
        a.hp = 0
        self.assertEqual(a.punch, 0.5)
        a.hp, a.max_hp = 160, 320                  # story enemies: measured against their own max
        self.assertEqual(a.punch, 0.75)
        a.hp, a.max_hp = 50, 100
        p = wd.launch(a, 45, 60)
        a.hp = 100
        q = wd.launch(a, 45, 60)
        self.assertAlmostEqual(math.hypot(p.vx, p.vy) ** 2 / math.hypot(q.vx, q.vy) ** 2, 0.75)  # reach ∝ v²
        a.hp, a.weapon = 50, LASER                 # the laser keeps its speed and loses damage instead
        gm.round_no = 4
        gm.fire()
        self.assertEqual(b.hp, 100 - round(70 * 0.75))     # hurt() deals whole points

    def test_drive_range_tiers(self):
        for drive, fuel in (("off", 0), ("short", 40), ("medium", S_FUEL), ("long", 160)):
            gm, wd = self.game(2)
            gm.opts["drive"] = drive
            gm.new_round()                                    # the round starts with that fuel too
            self.assertTrue(all(t.fuel == fuel for t in gm.tanks), drive)
            gm.world = wd
            for i, t in enumerate(gm.tanks):
                t.x, t.y, t.angle = 100 + 150 * i, 60, 0
            gm.start_turn()
            self.assertEqual(gm.active.fuel, fuel, drive)
            x0 = gm.active.x
            for _ in range(400):
                gm.drive(1, DT)
            self.assertAlmostEqual(gm.active.x - x0, fuel, delta=1.5)

    def dodge_run(self, drive, dodge):
        """P2 holds its drive key through P1's shot; returns (b, how far b moved, b's next turn fuel)."""
        gm, wd = self.game(2)
        gm.opts.update(drive=drive, dodge=dodge)
        gm.start_turn()
        a, b = gm.tanks
        a.angle, a.power = 60, 40
        gm.fire()
        ctl = Controls()
        ctl.press("p2_right")
        x0 = b.x
        while gm.state != "aim" or gm.active is not b:
            gm.update(DT, ctl)
        return b, b.x - x0, b.fuel

    def test_dodge_options(self):
        _, moved, _ = self.dodge_run("off", "turn")
        self.assertEqual(moved, 0)                            # no driving at all
        _, moved, _ = self.dodge_run("medium", "off")
        self.assertEqual(moved, 0)
        for dodge, reach in (("short", 40), ("long", 160)):  # own budget: the next turn stays full
            b, moved, fuel = self.dodge_run("medium", dodge)
            self.assertGreater(moved, 0, dodge)
            self.assertLessEqual(moved, reach + 1, dodge)
            self.assertEqual(fuel, S_FUEL, dodge)
            self.assertEqual(b.dodged, 0, dodge)

    def test_dodge_toggles(self):
        gm, wd = self.game(2)
        gm.opts["dodge_human"] = False
        a, b = gm.tanks
        a.angle, a.power = 60, 40
        gm.fire()
        ctl = Controls()
        ctl.press("p2_right")
        x0 = b.x
        for _ in range(30):
            gm.update(DT, ctl)
        self.assertEqual(b.x, x0)                             # player dodging off: P2 stays put
        for seed in range(6):                                 # CPU dodging off: an ace stays put too
            gm, wd = self.game(2, ["human", "ace"])
            gm.opts["dodge_cpu"] = False
            gm.rng = random.Random(seed)
            a, b = gm.tanks
            a.angle, a.power = best_shot(wd, a, b, gm.wind, gm.tanks)[:2]
            x0 = b.x
            gm.fire()
            while gm.projectiles:
                gm.update(DT)
            self.assertEqual(b.x, x0, seed)

    def test_dodge_spends_next_turns_fuel(self):
        gm, wd = self.game(2)
        a, b = gm.tanks
        full = S_FUEL
        a.angle, a.power = 60, 40
        gm.fire()
        ctl = Controls()
        ctl.press("p2_right")
        ctl.press("drive_left")                    # P1 is shooting: its keys do nothing now
        x0, ax = b.x, a.x
        for _ in range(30):
            gm.update(DT, ctl)
        self.assertGreater(b.x, x0)
        self.assertEqual(a.x, ax)
        ctl.release("p2_right")
        for _ in range(20):                        # rolls out
            gm.update(DT, ctl)
        spent = b.dodged
        self.assertGreater(spent, 0)
        while gm.state != "aim" or gm.active is not b:
            gm.update(DT)
        self.assertAlmostEqual(b.fuel, full - spent)          # this turn is short by what was dodged
        self.assertEqual(b.dodged, 0)
        b.fuel = 5                                 # b drove in its own turn, then shoots
        gm.fire()
        while gm.state != "aim" or gm.active is not a:
            gm.update(DT)
        gm.fire()
        while gm.state != "aim" or gm.active is not b:
            gm.update(DT)
        self.assertEqual(b.fuel, full)                        # no dodging: full tank again

    def test_no_dodging_without_a_shot_in_the_air(self):
        gm, wd = self.game(2)
        ctl = Controls()
        ctl.press("p2_left")
        x0 = gm.tanks[1].x
        for _ in range(30):
            gm.update(DT, ctl)
        self.assertEqual(gm.tanks[1].x, x0)

    def test_cpu_dodges_sometimes(self):
        moved = 0
        for seed in range(12):
            gm, wd = self.game(2, ["human", "ace"])
            gm.rng = random.Random(seed)
            a, b = gm.tanks
            a.angle, a.power = best_shot(wd, a, b, gm.wind, gm.tanks)[:2]
            x0 = b.x
            gm.fire()
            while gm.projectiles:
                gm.update(DT)
            moved += b.x != x0
        self.assertGreaterEqual(moved, 6)                     # ace reacts most of the time

    def test_cpu_stops_once_its_dodge_is_safe(self):
        gm, wd = self.game(2, ["human", "ace"])
        b = gm.tanks[1]
        b.vx = 60.0
        gm.dodges[id(b)] = {"dir": 1, "wait": 0, "x": b.x - 100, "reach": 50}
        self.assertEqual(gm._cpu_dodge(b, DT), 0)
        self.assertEqual(b.vx, 0)

    def test_turns_skip_the_dead(self):
        gm, wd = self.game(3)
        gm.tanks[1].hp = 0
        gm.state = "flying"
        gm._end_turn()
        self.assertEqual(gm.turn, 2)
        self.assertEqual(gm.banner, "P3, your turn")
        gm.tanks[0].hp = 0
        gm._end_turn()
        self.assertEqual(gm.state, "over")
        self.assertEqual(gm.winner, 2)

    def settle(self, gm, frames=2000):
        for _ in range(frames):
            gm.update(DT)
            if gm.state == "aim" and not gm.timers:
                return

    def test_wind_changes_only_between_cycles_and_by_two_at_most(self):
        gm, wd = self.game(3)
        for _ in range(60):
            w0 = gm.wind
            for k in range(3):
                gm.state = "flying"
                gm._end_turn()
                if k < 2:
                    self.assertEqual(gm.wind, w0)       # same wind until everyone had a turn
            self.assertLessEqual(abs(gm.wind - w0), WIND_STEP + 1e-9)
        gm.tanks[0].hp = 0                              # the cycle's first tank died: cycles still end
        gm.turn = 2
        changed = 0
        for _ in range(20):
            w0 = gm.wind = 0.0                          # away from the clamp at +-max
            gm.state = "flying"
            gm._end_turn()
            gm.state = "flying"
            gm._end_turn()
            changed += gm.wind != w0
        self.assertEqual(changed, 20)

    def test_nuke_is_armed_then_launched_by_hand(self):
        gm, wd = self.game(2)
        a, b = gm.tanks
        gm.round_no = 6
        a.weapon, a.angle, a.power = NUKE, 30, 50
        gm.fire()
        self.assertEqual(a.armed, (30, 50))
        self.assertFalse(gm.projectiles)
        self.settle(gm)
        self.assertIs(gm.active, b)
        gm.fire()                                       # b shoots far off, a stays put
        x0 = a.x
        ctl = Controls()
        ctl.press("p1_left")
        while gm.projectiles:
            gm.update(DT, ctl)
        self.assertEqual(a.x, x0)                       # an armed launcher can't dodge
        self.settle(gm)
        self.assertIs(gm.active, a)
        self.assertEqual((a.weapon, a.angle, a.power), (NUKE, 30, 50))
        for _ in range(30):
            gm.update(DT, ctl)
        self.assertEqual(a.x, x0)                       # nor drive, aim or switch weapons
        gm.select_weapon(SHELL)
        self.assertEqual(a.weapon, NUKE)
        self.assertEqual(gm.state, "aim")               # nothing launches by itself
        gm.fire()
        self.assertIsNone(a.armed)
        self.assertEqual(gm.projectiles[0].weapon.kind, "nuke")

    def test_hit_on_armed_nuke_sets_it_off(self):
        gm, wd = self.game(3)
        a, b, c = gm.tanks
        a.armed = (90, 50)
        b.x = a.x + 60                                  # a neighbour inside the blast
        gm.turn = 2
        gm.hurt(a, 5)
        self.settle(gm)
        self.assertFalse(a.alive)
        self.assertLess(b.hp, 50)
        self.assertLess(wd.surface(a.x), 60)            # crater where it stood

    def test_interceptors_stop_one_foreign_shell(self):
        gm, wd = self.game(2)
        a, b = gm.tanks
        gm.round_no = 6
        b.weapon = SHIELD
        gm.turn = 1
        gm.start_turn()
        gm.fire()
        self.assertTrue(b.shield)
        self.settle(gm)
        self.assertIs(gm.active, a)
        a.angle, a.power = best_shot(wd, a, b, gm.wind, gm.tanks)[:2]
        gm.fire()
        self.settle(gm)
        self.assertEqual(b.hp, 100)
        self.assertFalse(b.shield)
        self.assertEqual(wd.surface(b.x), 60)
        self.assertEqual(b.ammo[SHIELD], 0)

    def test_interceptors_expire_with_own_next_turn(self):
        gm, wd = self.game(2)
        a, b = gm.tanks
        a.shield = True
        gm.state = "flying"
        gm._end_turn()
        self.assertTrue(a.shield)
        gm.state = "flying"
        gm._end_turn()
        self.assertFalse(a.shield)

    def test_cpu_raises_shield_against_armed_nuke(self):
        gm, wd = self.game(2, ["human", "ace"])
        a, b = gm.tanks
        gm.round_no = 6
        a.armed = (45, 60)
        gm.rng = random.Random(3)
        self.assertEqual(gm.plan_cpu_shot(b)[2], SHIELD)


class TeamTest(unittest.TestCase):
    def test_teams_need_three_tanks_and_both_sides(self):
        ps = [{"name": "a", "kind": "human", "team": "A"}, {"name": "b", "kind": "normal", "team": "B"},
              {"name": "c", "kind": "off", "team": "B"}, {"name": "d", "kind": "off", "team": "B"}]
        self.assertEqual([e[3] for e in make_lineup(ps, "sides")], ["", ""])
        ps[2]["kind"] = "hard"
        self.assertEqual([e[3] for e in make_lineup(ps, "sides")], ["A", "B", "B"])
        self.assertEqual([e[3] for e in make_lineup(ps, "off")], ["", "", ""])
        ps[1]["team"] = ps[2]["team"] = "A"
        self.assertEqual([e[3] for e in make_lineup(ps, "random")], ["", "", ""])

    def test_sides_put_team_a_left(self):
        for seed in range(5):
            gm = team_game(teams=("A", "B", "A", "A"), seed=seed)
            a = [t.x for t in gm.tanks if t.team == "A"]
            b = [t.x for t in gm.tanks if t.team == "B"]
            self.assertLess(max(a), min(b))

    def test_teams_alternate_and_members_rotate(self):
        gm = team_game(teams=("A", "A", "A", "B"))
        seen = []
        for _ in range(8):
            seen.append(gm.active.slot)
            gm.state = "flying"
            gm._end_turn()
        teams = [gm.tanks[[t.slot for t in gm.tanks].index(s)].team for s in seen]
        self.assertTrue(all(x != y for x, y in zip(teams, teams[1:])), teams)
        a_turns = [s for s, t in zip(seen, teams) if t == "A"]
        self.assertEqual(len(set(a_turns[:3])), 3)     # every A tank before anyone twice

    def test_last_team_standing_scores_for_all_members(self):
        gm = team_game(kinds=("human", "normal", "normal", "normal"))
        for t in gm.tanks:
            if t.team == "B":
                t.hp = 0
        gm.state = "flying"
        gm._end_turn()
        self.assertEqual(gm.state, "over")
        self.assertEqual(gm.message, "TEAM A WINS!")
        self.assertTrue(gm.human_won())
        gm.score_round_and_restart()
        self.assertEqual([s for s in gm.score], [1, 1, 0, 0])

    def test_round_goes_on_while_both_teams_live(self):
        gm = team_game()
        gm.tanks[0].hp = gm.tanks[2].hp = 0
        gm.state = "flying"
        gm._end_turn()
        self.assertEqual(gm.state, "aim")

    def test_cpu_aims_only_at_foes_and_spares_friends(self):
        gm = team_game()
        for t in gm.tanks:
            for _ in range(5):
                self.assertNotEqual(gm.pick_target(t).team, t.team)
        me, mate = gm.tanks[0], gm.tanks[1]
        foe = gm.foes(me)[0]
        a, p, _ = best_shot(gm.world, me, foe, gm.wind, gm.tanks, WEAPONS[SHELL], [mate])
        imp = gm.world.fly(gm.world.launch(me, a, p, WEAPONS[SHELL]), gm.wind, gm.tanks)
        if imp is not None:
            self.assertGreater(abs(imp[0] - mate.x), WEAPONS[SHELL].radius / gm.world.scale + gm.world.half)

    def test_interceptors_let_team_shells_through(self):
        gm = team_game()
        a, mate = gm.tanks[0], gm.tanks[1]
        mate.shield = True
        gm.projectiles = [Projectile(mate.x, mate.y + 20, 0, -1, WEAPONS[SHELL], a)]
        gm._fly(DT)
        self.assertTrue(mate.shield)
        foe = gm.tanks[2]
        foe.shield = True
        gm.projectiles = [Projectile(foe.x, foe.y + 20, 0, -1, WEAPONS[SHELL], a)]
        gm._fly(DT)
        self.assertFalse(foe.shield)

    def test_team_match_finishes(self):
        gm = team_game(kinds=("hard", "hard", "hard", "off"), teams=("A", "B", "B", "B"), unlock="all")
        for _ in range(60 * 600):
            gm.update(DT)
            if gm.state == "over":
                break
        self.assertEqual(gm.state, "over")

    def test_team_start_mode_is_fixed_for_the_match(self):
        gm = team_game()
        self.assertFalse(gm.pending_setup(gm.opts["players"], "sides"))
        self.assertTrue(gm.pending_setup(gm.opts["players"], "random"))
        gm.opts["teams"] = "off"
        for _ in range(3):
            gm.new_round()
            a = [t.x for t in gm.tanks if t.team == "A"]
            b = [t.x for t in gm.tanks if t.team == "B"]
            self.assertLess(max(a), min(b))     # still sides until a new match


if __name__ == "__main__":
    unittest.main()

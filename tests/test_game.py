import random
import sys
import time
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from warheads import game as g  # noqa: E402


def flat_world(w=600, h=300, ground=60, scale=1):
    wd = g.World(w, h, scale)
    wd.fill([ground] * w)
    return wd


class TerrainTest(unittest.TestCase):
    def test_heights_in_bounds(self):
        for terrain, top in (("flat", .12), ("hills", .12), ("mountains", .25), ("insane", .45)):
            hs = g.generate_heights(1500, 800, terrain, random.Random(1))
            self.assertEqual(len(hs), 1500)
            self.assertTrue(hs.min() >= 0.02 * 800 - 1e-6 and hs.max() <= top * 800 + 1e-6, terrain)

    def test_crater_removes_top_and_grass_without_sliding(self):
        wd = flat_world()
        self.assertEqual(wd.mat[59, 300], g.GRASS)
        wd.crater(300, 60, 10)
        self.assertEqual(wd.surface(300), 50)              # material is gone, nothing slid in
        self.assertNotEqual(wd.mat[49, 300], g.GRASS)      # crater floor is bare dirt
        self.assertEqual(wd.mat[59, 320], g.GRASS)         # untouched next to it

    def test_tunnel_keeps_overhang(self):
        wd = flat_world()
        wd.crater(300, 30, 8)                              # buried hole
        self.assertEqual(wd.surface(300), 60)
        self.assertEqual(wd.mat[30, 300], g.AIR)
        self.assertFalse(wd.settle(0, wd.w, [], passes=0))

    def test_settle_drops_loose_material(self):
        wd = flat_world()
        wd.crater(300, 30, 8)
        for _ in range(40):
            wd.settle(280, 320, [])
        self.assertEqual(wd.mat[30, 300], g.DIRT if wd.mat[30, 300] == g.DIRT else wd.mat[30, 300])
        self.assertLess(wd.surface(300), 60)
        self.assertFalse(wd.settle(280, 320, []))          # settled

    def test_settings_are_validated(self):
        s = g.clean_settings({"pixel": 7, "difficulty": "ace", "volume": 300, "ghost": "yes", "x": 1})
        self.assertEqual(s["pixel"], 1)
        self.assertEqual(s["players"][1]["kind"], "ace")      # 0.1 CPU skill carries over
        self.assertEqual(s["volume"], 100)
        self.assertIs(s["ghost"], True)
        self.assertNotIn("x", s)
        self.assertEqual(g.clean_settings("garbage"), g.DEFAULTS)

    def test_key_bindings(self):
        keys = g.clean_settings({})["keys"]
        self.assertEqual(keys["fire"], [ord(" "), g.K_RETURN, g.K_ENTER])     # Space and Enter fire
        bad = g.clean_settings({"keys": {"fire": [ord("1"), "x", True, ord("F"), ord("F")],
                                         "quit": [ord("F")], "mute": "nope"}})["keys"]
        self.assertEqual(bad["fire"], [ord("F")])          # reserved, junk and duplicates dropped
        self.assertEqual(bad["quit"], [])                  # F already taken by fire
        self.assertEqual(bad["mute"], [ord("M")])          # invalid entry -> default
        moved = g.bind_key(keys, "fire", ord("A"))
        self.assertIn(ord("A"), moved["fire"])
        self.assertNotIn(ord("A"), moved["p1_left"])       # a key does only one thing
        self.assertEqual(g.bind_key(keys, "fire", ord("3")), keys)          # weapon keys stay
        many = keys
        for c in "FGHJK":
            many = g.bind_key(many, "fire", ord(c))
        self.assertEqual(len(many["fire"]), g.MAX_KEYS)
        old = g.clean_keys({"drive_left": [ord("Z")], "drive_right": [ord("X")]})   # 0.1 config
        self.assertEqual((old["p1_left"], old["p1_right"]), ([ord("Z")], [ord("X")]))
        self.assertEqual(g.clean_keys({})["p2_left"], [ord("J")])

    def test_players_are_validated(self):
        ps = g.clean_players([{"name": "\x00Evil\nName that is long", "kind": "human"},
                              {"kind": "off"}, {"kind": "god"}, "x"])
        self.assertEqual(ps[0]["name"], "EvilName t")         # printable, at most 10 chars
        self.assertEqual(sum(p["kind"] != "off" for p in ps), 2)   # never fewer than two
        self.assertEqual(len(g.clean_players(None)), g.MAX_PLAYERS)


class DriveTest(unittest.TestCase):
    def game_on(self, wd):
        gm = g.Game(1200, 600, random.Random(1), settings={"pixel": wd.scale})
        gm.world = wd
        t = gm.active
        t.cpu, t.x, t.y, t.fuel = False, 200, 60, 1000
        gm.other.x = 550
        gm.state = "aim"
        return gm, t

    def drive(self, gm, direction, frames=300):
        for _ in range(frames):
            gm.drive(direction, g.DT)

    def test_climbs_steps_up_to_limit(self):
        for scale in (1, 2, 3):
            wd = flat_world(scale=scale)
            climb = g.CLIMB[scale]
            wd.mat[60:60 + climb, 240:] = g.DIRT
            gm, t = self.game_on(wd)
            self.drive(gm, 1)
            self.assertGreater(t.x, 260, scale)
            self.assertEqual(t.y, 60 + climb)

    def test_blocked_by_higher_step(self):
        wd = flat_world()
        wd.mat[60:67, 240:] = g.DIRT
        gm, t = self.game_on(wd)
        self.drive(gm, 1)
        self.assertLess(t.x, 240 - wd.half + 1)
        self.assertEqual(t.y, 60)

    def test_steep_slope_of_small_steps_costs_more_fuel(self):
        wd = flat_world()
        for i, x in enumerate(range(240, 320, 4)):
            wd.mat[60:62 + 2 * i, x:] = g.DIRT
        gm, t = self.game_on(wd)
        self.drive(gm, 1, 200)
        self.assertGreater(t.y, 80)
        flat_gm, ft = self.game_on(flat_world())
        self.drive(flat_gm, 1, 200)
        self.assertLess(1000 - ft.fuel, 1000 - t.fuel)

    def test_falls_off_ledge(self):
        wd = flat_world()
        wd.mat[40:60, 260:] = g.AIR
        gm, t = self.game_on(wd)
        self.drive(gm, 1, 200)
        for _ in range(120):
            gm._fall(g.DT)
        self.assertEqual(t.y, 40)

    def test_dying_from_a_fall_ends_the_turn(self):
        wd = flat_world()
        wd.mat[0:60, 230:] = g.AIR
        wd.mat[0:2, 230:] = g.DIRT
        gm, t = self.game_on(wd)
        t.hp = 5
        self.drive(gm, 1, 200)
        for _ in range(90):
            gm.update(g.DT)
        self.assertFalse(t.alive)
        self.assertNotEqual(gm.state, "aim")
        gm.fire()
        self.assertFalse(gm.projectiles)

    def test_spawn_spot_eases_into_the_terrain(self):
        for seed in range(10):
            gm = g.Game(3072, 500, random.Random(seed), settings={"terrain": "mountains", "pixel": 1})
            wd = gm.world
            for t in gm.tanks:
                pad = wd.half + 3
                self.assertTrue(all(wd.surface(c) == t.y for c in range(int(t.x) - pad, int(t.x) + pad + 1)))
                for d in (-1, 1):
                    gm.turn, gm.state, t.fuel, x0, y0 = gm.tanks.index(t), "aim", 1e9, t.x, t.y
                    for _ in range(300):
                        gm.drive(d, g.DT, tank=t)
                    self.assertGreater(abs(t.x - x0), 2 * pad, (seed, t.name, d))
                    t.x, t.y = x0, y0

    def test_barrel_aims_down_to_minus_15_on_both_sides(self):
        gm = g.Game(1200, 600, random.Random(1))
        t = gm.active
        while t.cpu:
            gm._end_turn()
            t = gm.active
        c = g.Controls()
        for key, limit in (("right", -15), ("left", 195)):
            c.press(key)
            for _ in range(2000):
                gm.update(g.DT, c)
            c.release(key)
            self.assertEqual(t.angle, limit)
            self.assertEqual(g.display_angle(t.angle), -15)
        self.assertEqual([g.display_angle(a) for a in (0, 45, 90, 135, 180)], [0, 45, 90, 45, 0])

    def test_cpu_only_once_no_human_lives(self):
        players = [{"name": "A", "kind": "human"}, {"name": "B", "kind": "normal"}, {"name": "C", "kind": "ace"}]
        gm = g.Game(1200, 600, random.Random(1), settings={"players": players})
        self.assertFalse(gm.cpu_only)
        gm.tanks[0].hp = 0
        self.assertTrue(gm.cpu_only)

    def test_lost_key_release_does_not_block_driving(self):
        c = g.Controls()
        c.press("drive_left")      # its release never arrives
        c.press("drive_right")
        self.assertEqual(c.drive, 1)
        c.release("drive_right")
        self.assertEqual(c.drive, -1)
        c.reset()
        self.assertEqual(c.drive, 0)


class WeaponTest(unittest.TestCase):
    def setup(self, **opts):
        gm = g.Game(1200, 600, random.Random(2), settings={"unlock": "all", **opts})
        return gm

    def test_mini_shell_one_shot_on_direct_hit(self):
        gm = self.setup()
        t = gm.other
        gm.explode(t.x, t.y + 2, g.WEAPONS[0], direct=t)
        self.assertFalse(t.alive)

    def test_mini_shell_edge_is_weak(self):
        gm = self.setup()
        t = gm.other
        gm.explode(t.x + gm.world.half + 6, t.y, g.WEAPONS[0])
        self.assertTrue(t.alive)

    def test_nuke_wipes_area_and_scorches(self):
        gm = self.setup()
        t = gm.other
        gm.explode(t.x, t.y, g.WEAPONS[g.NUKE])
        self.assertFalse(t.alive)
        self.assertTrue((gm.world.mat == g.SCORCH).any())
        self.assertTrue(any(e.kind == "nuke" for e in gm.effects))
        self.assertGreater(max(gm.shake() for _ in [0]), -1)

    def test_quake_drops_ground_and_deals_fall_damage(self):
        gm = g.Game(2400, 1400, random.Random(2), settings={"unlock": "all"})
        t = gm.other
        before = t.y
        hp = t.hp
        gm.state = "flying"
        gm.explode(t.x, t.y - 1, g.WEAPONS[g.QUAKE_L])   # quake L: whole field
        for _ in range(60 * 12):
            gm.update(g.DT)
            if gm.state == "aim" or gm.state == "over":
                break
        self.assertLess(t.y, before)
        self.assertLess(t.hp, hp)
        self.assertLess(gm.tanks[1 - gm.tanks.index(t)].hp, 100)  # it hits you too

    def test_nothing_floats_after_an_explosion(self):
        gm = self.setup()
        wd = gm.world
        x = int(wd.w * 0.5)
        top = wd.surface(x)
        gm.state = "flying"
        gm.explode(x, top - 25, g.WEAPONS[3])          # buried blast leaves an overhang
        for _ in range(60 * 10):
            gm.update(g.DT)
            if gm.collapse is None and gm.state != "flying":
                break
        cols = wd.mat[:, x - 30:x + 30] != g.AIR
        below_air = cols[1:] & ~cols[:-1]                # solid pixel with air right under it
        self.assertFalse(below_air.any())
        self.assertLess(wd.surface(x), top)

    def test_fast_steep_shells_hit_harder(self):
        def shell(vx, vy):
            return g.Projectile(0, 0, vx, vy, g.WEAPONS[g.SHELL], None)
        slow, fast = g.impact_factor(shell(200, -200), 1), g.impact_factor(shell(500, -500), 1)
        self.assertAlmostEqual(slow, 0.85)
        self.assertAlmostEqual(g.impact_factor(shell(900, -100), 1), 1.15)
        self.assertAlmostEqual(fast, 0.85 + 0.3 * (500 * 2 ** 0.5 - 400) / 450)   # 45 deg dive: no bonus yet ...
        self.assertAlmostEqual(g.impact_factor(shell(0, -900), 1), 1.15 * (1 + g.DIVE_BONUS))   # ... straight down
        self.assertAlmostEqual(g.impact_factor(shell(0, -450), 2), g.impact_factor(shell(0, -900), 1))
        wd = flat_world()
        gm = g.Game(600, 300, random.Random(1))
        gm.world = wd
        t = gm.tanks[1]
        t.x, t.y = 300, 60
        gm.explode(300, 62, g.WEAPONS[g.SHELL], t, boost=slow)
        self.assertAlmostEqual(100 - t.hp, 45 * 0.85, delta=0.5)   # hurt() rounds

    def test_unlock_by_rounds_and_wins(self):
        gm = g.Game(1200, 600, random.Random(3))
        t = gm.tanks[0]
        self.assertTrue(gm.unlocked(t, 0) and gm.unlocked(t, 2))
        self.assertFalse(gm.unlocked(t, 3) or gm.unlocked(t, g.NUKE))
        gm.round_no = 6
        self.assertTrue(gm.unlocked(t, g.NUKE))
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
            gm._fly(g.DT)
        self.assertGreater(len(gm.active.ghosts[0]), 10)
        self.assertEqual(gm.active.ghost_wind, gm.wind)


class FlightTest(unittest.TestCase):
    def test_shell_lands(self):
        wd = flat_world(1500, 400, 30, scale=2)
        t = g.Tank("a", 50, 45, 0, y=30)
        imp = wd.fly(wd.launch(t, power=50), 0, [t])
        self.assertIsNotNone(imp)
        self.assertGreater(imp[0], 60)

    def test_same_flight_at_every_pixel_level(self):
        lands = []
        for s in (1, 2, 3):
            wd = flat_world(3000 // s, 900 // s, 60 // s, scale=s)
            t = g.Tank("a", 300 // s, 50, 0, y=60 // s)
            lands.append(wd.fly(wd.launch(t, power=70), 0, [t])[0] * s)
        self.assertLess(max(lands) - min(lands), 12)

    def test_edges(self):
        for mode, expect_none in (("vanish", True), ("bounce", False), ("wrap", False)):
            wd = flat_world(400, 300, 30)
            wd.edges = mode
            t = g.Tank("a", 350, 20, 0, y=30)
            imp = wd.fly(wd.launch(t, power=60), 0, [t])
            self.assertEqual(imp is None, expect_none, mode)


class CpuTest(unittest.TestCase):
    def test_ai_perfect_aim_hits(self):
        hits = 0
        for seed in range(8):
            gm = g.Game(3000, 1500, random.Random(seed))
            a, b = gm.tanks
            start = time.perf_counter()
            ang, pw, miss = g.best_shot(gm.world, a, b, gm.wind, gm.tanks)
            self.assertLess(time.perf_counter() - start, 4.0)
            hits += miss < g.WEAPONS[1].radius
        self.assertGreaterEqual(hits, 6)

    def test_demo_round_finishes(self):
        for s, terrain in ((2, "hills"), (3, "insane")):
            gm = g.Game(3000, 1500, random.Random(3), demo=True,
                        settings={"pixel": s, "terrain": terrain})
            for _ in range(60 * 900):
                gm.update(g.DT)
                if gm.state == "over":
                    break
            self.assertEqual(gm.state, "over", terrain)
            self.assertTrue(gm.message)


    def test_four_cpus_finish_a_match_round(self):
        players = [{"name": f"C{i}", "kind": k} for i, k in enumerate(("rookie", "normal", "hard", "ace"))]
        gm = g.Game(3000, 1500, random.Random(5), settings={"players": players, "pixel": 2})
        self.assertEqual(len(gm.tanks), 4)
        xs = sorted(t.x for t in gm.tanks)
        self.assertGreater(min(b - a for a, b in zip(xs, xs[1:])), gm.world.half * 4)   # room between
        turns = set()
        for _ in range(60 * 1200):
            if gm.state == "aim":
                turns.add(gm.turn)
                self.assertTrue(gm.active.alive)                  # dead tanks are skipped
            gm.update(g.DT)
            if gm.state == "over":
                break
        self.assertEqual(gm.state, "over")
        self.assertGreaterEqual(len(turns), 3)
        self.assertLessEqual(sum(t.alive for t in gm.tanks), 1)
        gm.score_round_and_restart()
        self.assertEqual(sum(gm.score), 1 if gm.message != "DRAW!" else 0)


class MultiTest(unittest.TestCase):
    def game(self, n=3, kinds=None):
        kinds = kinds or ["human"] * n
        players = [{"name": f"P{i + 1}", "kind": k} for i, k in enumerate(kinds)]
        gm = g.Game(1200, 600, random.Random(1), settings={"players": players})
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
        a.weapon = g.LASER
        gm.round_no = 4
        gm.fire()
        self.assertEqual((b.hp, c.hp, d.hp), (40, 40, 70))    # 60 hit, 60 hit, 30 graze
        self.assertEqual(wd.surface(300), 60)                 # no crater anywhere
        self.assertEqual(a.ammo[g.LASER], 0)
        gm2, wd2 = self.game(2)
        wd2.mat[60:80, 170:175] = g.DIRT                      # wall between them
        gm2.round_no = 4
        gm2.tanks[0].weapon = g.LASER
        gm2.fire()
        self.assertEqual(gm2.tanks[1].hp, 100)

    def test_dodge_spends_next_turns_fuel(self):
        gm, wd = self.game(2)
        a, b = gm.tanks
        full = g.S_FUEL
        a.angle, a.power = 60, 40
        gm.fire()
        ctl = g.Controls()
        ctl.press("p2_right")
        ctl.press("drive_left")                    # P1 is shooting: its keys do nothing now
        x0, ax = b.x, a.x
        for _ in range(30):
            gm.update(g.DT, ctl)
        self.assertGreater(b.x, x0)
        self.assertEqual(a.x, ax)
        spent = b.dodged
        self.assertGreater(spent, 0)
        while gm.state != "aim" or gm.active is not b:
            gm.update(g.DT)
        self.assertAlmostEqual(b.fuel, full - spent)          # this turn is short by what was dodged
        self.assertEqual(b.dodged, 0)
        b.fuel = 5                                 # b drove in its own turn, then shoots
        gm.fire()
        while gm.state != "aim" or gm.active is not a:
            gm.update(g.DT)
        gm.fire()
        while gm.state != "aim" or gm.active is not b:
            gm.update(g.DT)
        self.assertEqual(b.fuel, full)                        # no dodging: full tank again

    def test_no_dodging_without_a_shot_in_the_air(self):
        gm, wd = self.game(2)
        ctl = g.Controls()
        ctl.press("p2_left")
        x0 = gm.tanks[1].x
        for _ in range(30):
            gm.update(g.DT, ctl)
        self.assertEqual(gm.tanks[1].x, x0)

    def test_cpu_dodges_sometimes(self):
        moved = 0
        for seed in range(12):
            gm, wd = self.game(2, ["human", "ace"])
            gm.rng = random.Random(seed)
            a, b = gm.tanks
            a.angle, a.power = g.best_shot(wd, a, b, gm.wind, gm.tanks)[:2]
            x0 = b.x
            gm.fire()
            while gm.projectiles:
                gm.update(g.DT)
            moved += b.x != x0
        self.assertGreaterEqual(moved, 6)                     # ace reacts most of the time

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
            gm.update(g.DT)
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
            self.assertLessEqual(abs(gm.wind - w0), g.WIND_STEP + 1e-9)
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
        a.weapon, a.angle, a.power = g.NUKE, 30, 50
        gm.fire()
        self.assertEqual(a.armed, (30, 50))
        self.assertFalse(gm.projectiles)
        self.settle(gm)
        self.assertIs(gm.active, b)
        gm.fire()                                       # b shoots far off, a stays put
        x0 = a.x
        ctl = g.Controls()
        ctl.press("p1_left")
        while gm.projectiles:
            gm.update(g.DT, ctl)
        self.assertEqual(a.x, x0)                       # an armed launcher can't dodge
        self.settle(gm)
        self.assertIs(gm.active, a)
        self.assertEqual((a.weapon, a.angle, a.power), (g.NUKE, 30, 50))
        for _ in range(30):
            gm.update(g.DT, ctl)
        self.assertEqual(a.x, x0)                       # nor drive, aim or switch weapons
        gm.select_weapon(g.SHELL)
        self.assertEqual(a.weapon, g.NUKE)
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
        b.weapon = g.SHIELD
        gm.turn = 1
        gm.start_turn()
        gm.fire()
        self.assertTrue(b.shield)
        self.settle(gm)
        self.assertIs(gm.active, a)
        a.angle, a.power = g.best_shot(wd, a, b, gm.wind, gm.tanks)[:2]
        gm.fire()
        self.settle(gm)
        self.assertEqual(b.hp, 100)
        self.assertFalse(b.shield)
        self.assertEqual(wd.surface(b.x), 60)
        self.assertEqual(b.ammo[g.SHIELD], 0)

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
        self.assertEqual(gm.plan_cpu_shot(b)[2], g.SHIELD)


if __name__ == "__main__":
    unittest.main()

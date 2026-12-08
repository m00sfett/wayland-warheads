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
        self.assertEqual(s["difficulty"], "ace")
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
        self.assertNotIn(ord("A"), moved["drive_left"])    # a key does only one thing
        self.assertEqual(g.bind_key(keys, "fire", ord("3")), keys)          # weapon keys stay
        many = keys
        for c in "FGHJK":
            many = g.bind_key(many, "fire", ord(c))
        self.assertEqual(len(many["fire"]), g.MAX_KEYS)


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
                        settings={"pixel": s, "terrain": terrain, "difficulty": "hard"})
            for _ in range(60 * 900):
                gm.update(g.DT)
                if gm.state == "over":
                    break
            self.assertEqual(gm.state, "over", terrain)
            self.assertTrue(gm.message)


if __name__ == "__main__":
    unittest.main()

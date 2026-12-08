import random
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from warheads.game import Game  # noqa: E402
from warheads.weapons import SHELL, WEAPONS  # noqa: E402
from warheads.world import AIR, DIRT, DT, PACKED, SLUSH, SNOW, SNOWY  # noqa: E402
from helpers import flat_world  # noqa: E402


class SnowTest(unittest.TestCase):
    def game(self, snow="heavy", seed=3):
        return Game(1200, 600, random.Random(seed), settings={"snow": snow})

    def snow_px(self, gm):
        return int(np.isin(gm.world.mat, SNOWY).sum())

    def test_round_starts_white_and_snow_piles_up(self):
        gm = self.game()
        start = self.snow_px(gm)
        self.assertGreater(start, gm.world.w)              # a layer on every column
        for t in gm.tanks:
            self.assertTrue(gm.world.body_free(t.x, t.y))  # tanks stand on it, not in it
        gm.state = "over"
        gm.timer = 1e9
        for _ in range(60 * 40):
            gm.snow.update(DT)
        self.assertGreater(self.snow_px(gm), start)
        self.assertGreater(len(gm.snow.x), 0)

    def test_snow_never_deeper_than_a_tank(self):
        gm = self.game()
        sn = gm.snow
        for c in range(0, gm.world.w, 7):
            sn.pending[c] = 500
        sn._flush()
        for c in range(0, gm.world.w, 7):
            self.assertLessEqual(sn._depth(c, gm.world.surface(c)), sn.cap)

    def test_off_means_no_flakes_and_no_snow(self):
        gm = self.game("off")
        gm.snow.update(DT)
        self.assertEqual(len(gm.snow.x), 0)
        self.assertEqual(self.snow_px(gm), 0)

    def test_blast_throws_snow_up_and_it_comes_back(self):
        gm = self.game()
        t = gm.other
        x = t.x + 120
        before = self.snow_px(gm)
        n = len(gm.snow.x)
        gm.explode(x, gm.world.surface(x), WEAPONS[SHELL])
        self.assertLess(self.snow_px(gm), before)
        self.assertGreater(len(gm.snow.x), n)

    def test_tracks_press_snow_flat(self):
        gm = self.game()
        sn, wd = gm.snow, gm.world
        for c in range(wd.w):
            sn.pending[c] = 12
        sn._flush()
        t = gm.active
        c = int(t.x + wd.half + 3)
        top = wd.surface(c)
        d = sn._depth(c, top)
        self.assertFalse(sn.press(c, c + 1, 0))      # out of reach of the tracks
        self.assertTrue(sn.press(c, c + 1, wd.h))
        self.assertLess(wd.surface(c), top)
        self.assertEqual(wd.mat[wd.surface(c) - 1, c], PACKED)
        self.assertLessEqual(sn._depth(c, wd.surface(c)), max(1, d // 3))

    def drift(self, depth, angle=60):
        """A flat field, a tank at x=200 and a snow drift of `depth` px from x=240 on."""
        gm = self.game()
        gm.world = wd = flat_world()
        wd.mat[60:60 + depth, 240:] = SNOW
        t = gm.active
        t.cpu, t.x, t.y, t.fuel, t.angle = False, 200, 60, 1e9, angle
        gm.other.x = 550
        gm.state = "aim"
        return gm, wd, t

    def test_tracks_push_through_snow_below_the_hull_top_but_slower(self):
        gm, wd, t = self.drift(18)
        for _ in range(240):
            gm.drive(1, DT)
        self.assertGreater(t.x, 300)
        self.assertTrue(wd.body_free(t.x, t.y))
        bare, _, bt = self.drift(0)
        for _ in range(240):
            bare.drive(1, DT)
        self.assertLess(t.x, bt.x - 20)          # the snow held it back

    def test_snow_on_a_step_does_not_block_more_than_the_bare_step(self):
        for scale in (1, 2):
            gm = self.game()
            gm.world = wd = flat_world(scale=scale)
            wd.mat[60:60 + wd.climb, 240:] = DIRT
            wd.mat[60 + wd.climb:60 + wd.th, 240:] = SNOW      # snow up to the hull top
            t = gm.active
            t.cpu, t.x, t.y, t.fuel, t.angle = False, 240 - wd.half - 1, 60, 1e9, 60   # no run-up
            gm.other.x = 550
            gm.state = "aim"
            for _ in range(240):
                gm.drive(1, DT)
            self.assertGreater(t.x, 260, scale)

    def test_snow_holds_the_speed_down_from_the_start(self):
        gm, wd, t = self.drift(3)
        t.x = 240 + wd.half + 2                 # already in the snow
        x0 = t.x
        for _ in range(60):
            gm.drive(1, DT)
        self.assertLess(t.x - x0, 60 * 0.5 + 1)

    def test_snow_holds_the_speed_down_at_every_pixel_level(self):
        for scale in (1, 2, 3):
            gm = self.game()
            gm.world = wd = flat_world(w=900, scale=scale)
            wd.mat[60:63, 100:] = SNOW
            t = gm.active
            t.cpu, t.x, t.y, t.fuel, t.angle = False, 60, 60, 1e9, 60
            gm.other.x = 880
            gm.state = "aim"
            for _ in range(120):
                gm.drive(1, DT)
            x0 = t.x
            for _ in range(60):
                gm.drive(1, DT)
            self.assertLessEqual((t.x - x0) * scale, 60 * 0.5 + 0.5, scale)

    def test_blocked_tank_leaves_its_own_ground_alone(self):
        gm, wd, t = self.drift(0)
        wd.mat[60:62, :] = SNOW
        wd.mat[60:120, 230:] = DIRT                  # a wall right ahead
        t.x, t.y = 230 - wd.half - 1, 62
        before = wd.mat.copy()
        for _ in range(60):
            gm.drive(1, DT)
        self.assertLess(t.x, 230 - wd.half)
        self.assertTrue((wd.mat[:, :230] == before[:, :230]).all())

    def test_tracks_leave_the_snow_under_another_tank_alone(self):
        gm, wd, t = self.drift(12)
        o = gm.other
        o.x, o.y = 240 + wd.half + 10, 72          # parked on the drift
        before = wd.mat.copy()
        for _ in range(120):
            gm.drive(1, DT)
        lo, hi = int(o.x) - wd.half, int(o.x) + wd.half + 1
        self.assertTrue((wd.mat[:, lo:hi] == before[:, lo:hi]).all())

    def test_plow_cuts_mirrored_on_mirrored_ground(self):
        cuts = []
        for d, angle in ((1, -15), (-1, 195)):
            gm = self.game()
            gm.world = wd = flat_world(w=601)
            wd.mat[60:90, :] = SNOW
            t = gm.active
            t.x, t.y, t.angle = 300.5, 60, angle
            self.assertTrue(gm.snow.plow(t, d))
            cuts.append(wd.mat == AIR)
        self.assertTrue(cuts[0].any())
        self.assertTrue((cuts[0] == cuts[1][:, ::-1]).all())

    def test_snow_above_the_hull_blocks_without_the_plow(self):
        gm, wd, t = self.drift(30)
        for _ in range(240):
            gm.drive(1, DT)
        self.assertLess(t.x, 240 - wd.half + 1)

    def test_lowered_barrel_plows_a_way_through(self):
        for angle in (-15, -1):
            gm, wd, t = self.drift(30, angle)
            flakes = len(gm.snow.x)
            for _ in range(240):
                gm.drive(1, DT)
            self.assertGreater(t.x, 300, angle)
            self.assertGreater(len(gm.snow.x), flakes)       # the snow flies ahead
        gm, wd, t = self.drift(30, 180 + 15)                 # lowered, but facing backwards
        for _ in range(240):
            gm.drive(1, DT)
        self.assertLess(t.x, 240 - wd.half + 1)

    def test_barrel_digs_into_a_rise_and_stops_the_tank(self):
        gm, wd, t = self.drift(0, -15)
        wd.mat[60:68, 240:] = DIRT          # too high for the barrel tip, low enough for the tracks
        for _ in range(240):
            gm.drive(1, DT)
        self.assertLess(t.x, 240 - wd.half - 1)
        self.assertEqual(t.vx, 0)
        t.angle = 10                        # raised: free again
        for _ in range(240):
            gm.drive(1, DT)
        self.assertGreater(t.x, 240)

    def test_barrel_wipes_hull_snow(self):
        gm = self.game()
        t = gm.active
        t.snow = gm.snow.hull_cap
        gm.snow._hulls()
        t.angle += 30
        gm.snow._hulls()
        self.assertLess(t.snow, gm.snow.hull_cap * 0.2)

    def test_crater_dirt_soils_snow(self):
        gm = self.game()
        wd = gm.world
        c = int(gm.other.x + 150)
        top = wd.surface(c)
        gm.snow.soil(c + 0.5, top - 0.5)
        self.assertEqual(wd.mat[top - 1, c], SLUSH)

    def test_blast_without_snow_only_loosens_its_crater(self):
        gm = Game(1200, 600, random.Random(2), settings={"snow": "off"})
        gm.explode(600, gm.world.surface(600), WEAPONS[SHELL])
        r = WEAPONS[SHELL].radius
        self.assertLessEqual(gm.collapse["x1"] - gm.collapse["x0"], 2 * r + 6)


if __name__ == "__main__":
    unittest.main()

import random
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from warheads.game import Game  # noqa: E402
from warheads.weapons import SHELL, WEAPONS  # noqa: E402
from warheads.world import DT, PACKED, SLUSH, SNOWY  # noqa: E402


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
        self.assertFalse(sn.press(t.x + wd.half + 3, 0))      # out of reach of the tracks
        self.assertTrue(sn.press(t.x + wd.half + 3, wd.h))
        self.assertLess(wd.surface(c), top)
        self.assertEqual(wd.mat[wd.surface(c) - 1, c], PACKED)
        self.assertLessEqual(sn._depth(c, wd.surface(c)), max(1, d // 3))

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

import random
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from warheads import game as g  # noqa: E402


class GameTest(unittest.TestCase):
    def test_terrain_in_bounds(self):
        hs = g.generate_terrain(1536, random.Random(1))
        self.assertEqual(len(hs), 1536)
        self.assertTrue(all(8 <= h <= 85 for h in hs))

    def test_crater_lowers_ground(self):
        hs = [40.0] * 100
        g.crater(hs, 50, 40, 8)
        self.assertAlmostEqual(hs[50], 32.0)
        self.assertEqual(hs[40], 40.0)

    def test_shell_lands(self):
        hs = [30.0] * 500
        t = g.Tank("a", 50, 45, 0, y=30)
        imp = g.fly(g.launch(t, power=50), 0, hs, [t])
        self.assertIsNotNone(imp)
        self.assertGreater(imp[0], 60)

    def test_ai_perfect_aim_hits(self):
        hits = 0
        for seed in range(8):
            gm = g.Game(1536, random.Random(seed))
            a, b = gm.tanks
            start = time.perf_counter()
            ang, pw, miss = g.best_shot(a, b, gm.wind, gm.heights, gm.tanks)
            self.assertLess(time.perf_counter() - start, 3.0)
            hits += miss < g.WEAPONS[0].radius
        self.assertGreaterEqual(hits, 6)

    def test_demo_round_finishes(self):
        gm = g.Game(1536, random.Random(3), demo=True)
        for _ in range(60 * 600):  # ten simulated minutes max
            gm.update(g.DT)
            if gm.state == "over":
                break
        self.assertEqual(gm.state, "over")
        self.assertTrue(gm.message)


if __name__ == "__main__":
    unittest.main()

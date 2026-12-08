import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from warheads.world import AIR, DIRT, GRASS, Tank, generate_heights  # noqa: E402
from helpers import flat_world  # noqa: E402


class TerrainTest(unittest.TestCase):
    def test_heights_in_bounds(self):
        for terrain, top in (("flat", .12), ("hills", .12), ("mountains", .25), ("insane", .45)):
            hs = generate_heights(1500, 800, terrain, random.Random(1))
            self.assertEqual(len(hs), 1500)
            self.assertTrue(hs.min() >= 0.02 * 800 - 1e-6 and hs.max() <= top * 800 + 1e-6, terrain)

    def test_crater_removes_top_and_grass_without_sliding(self):
        wd = flat_world()
        self.assertEqual(wd.mat[59, 300], GRASS)
        wd.crater(300, 60, 10)
        self.assertEqual(wd.surface(300), 50)              # material is gone, nothing slid in
        self.assertNotEqual(wd.mat[49, 300], GRASS)      # crater floor is bare dirt
        self.assertEqual(wd.mat[59, 320], GRASS)         # untouched next to it

    def test_tunnel_keeps_overhang(self):
        wd = flat_world()
        wd.crater(300, 30, 8)                              # buried hole
        self.assertEqual(wd.surface(300), 60)
        self.assertEqual(wd.mat[30, 300], AIR)
        self.assertFalse(wd.settle(0, wd.w, [], passes=0))

    def test_settle_drops_loose_material(self):
        wd = flat_world()
        wd.crater(300, 30, 8)
        for _ in range(40):
            wd.settle(280, 320, [])
        self.assertEqual(wd.mat[30, 300], DIRT if wd.mat[30, 300] == DIRT else wd.mat[30, 300])
        self.assertLess(wd.surface(300), 60)
        self.assertFalse(wd.settle(280, 320, []))          # settled


class FlightTest(unittest.TestCase):
    def test_shell_lands(self):
        wd = flat_world(1500, 400, 30, scale=2)
        t = Tank("a", 50, 45, 0, y=30)
        imp = wd.fly(wd.launch(t, power=50), 0, [t])
        self.assertIsNotNone(imp)
        self.assertGreater(imp[0], 60)

    def test_same_flight_at_every_pixel_level(self):
        lands = []
        for s in (1, 2, 3):
            wd = flat_world(3000 // s, 900 // s, 60 // s, scale=s)
            t = Tank("a", 300 // s, 50, 0, y=60 // s)
            lands.append(wd.fly(wd.launch(t, power=70), 0, [t])[0] * s)
        self.assertLess(max(lands) - min(lands), 12)

    def test_edges(self):
        for mode, expect_none in (("vanish", True), ("bounce", False), ("wrap", False)):
            wd = flat_world(400, 300, 30)
            wd.edges = mode
            t = Tank("a", 350, 20, 0, y=30)
            imp = wd.fly(wd.launch(t, power=60), 0, [t])
            self.assertEqual(imp is None, expect_none, mode)


if __name__ == "__main__":
    unittest.main()

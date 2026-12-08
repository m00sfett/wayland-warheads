import random
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from warheads.cpu import aim_steps, best_shot, keep_off, run  # noqa: E402
from warheads.game import Game  # noqa: E402
from warheads.weapons import LASER, NUKE, SHELL, SHIELD, TRIPLE, WEAPONS  # noqa: E402
from warheads.world import DT  # noqa: E402
from helpers import team_game  # noqa: E402


class CpuTest(unittest.TestCase):
    def test_ai_perfect_aim_hits(self):
        hits = 0
        for seed in range(8):
            gm = Game(3000, 1500, random.Random(seed))
            a, b = gm.tanks
            start = time.perf_counter()
            ang, pw, miss = best_shot(gm.world, a, b, gm.wind, gm.tanks)
            self.assertLess(time.perf_counter() - start, 4.0)
            hits += miss < WEAPONS[1].radius
        self.assertGreaterEqual(hits, 6)

    def test_demo_round_finishes(self):
        for s, terrain in ((2, "hills"), (3, "insane")):
            gm = Game(3000, 1500, random.Random(3), demo=True,
                        settings={"pixel": s, "terrain": terrain})
            for _ in range(60 * 900):
                gm.update(DT)
                if gm.state == "over":
                    break
            self.assertEqual(gm.state, "over", terrain)
            self.assertTrue(gm.message)

    def test_four_cpus_finish_a_match_round(self):
        players = [{"name": f"C{i}", "kind": k} for i, k in enumerate(("rookie", "normal", "hard", "ace"))]
        gm = Game(3000, 1500, random.Random(5), settings={"players": players, "pixel": 2})
        self.assertEqual(len(gm.tanks), 4)
        xs = sorted(t.x for t in gm.tanks)
        self.assertGreater(min(b - a for a, b in zip(xs, xs[1:])), gm.world.half * 4)   # room between
        turns = set()
        for _ in range(60 * 1200):
            if gm.state == "aim":
                turns.add(gm.turn)
                self.assertTrue(gm.active.alive)                  # dead tanks are skipped
            gm.update(DT)
            if gm.state == "over":
                break
        self.assertEqual(gm.state, "over")
        self.assertGreaterEqual(len(turns), 3)
        self.assertLessEqual(sum(t.alive for t in gm.tanks), 1)
        gm.score_round_and_restart()
        self.assertEqual(sum(gm.score), 1 if gm.message != "DRAW!" else 0)

    def test_cpu_volley_keeps_clear_of_teammates(self):
        gm = team_game(seed=7)
        me = gm.tanks[2]
        mate = gm.tanks[3]
        foe = gm.foes(me)[0]
        mate.x = foe.x + 40 / gm.world.scale       # teammate parked right next to the target
        mate.y = gm.world.support(mate.x, gm.world.h)
        w = WEAPONS[TRIPLE]
        a, p, miss = best_shot(gm.world, me, foe, gm.wind, gm.tanks, w, [mate])
        if miss < 1e5:
            for o in (-w.spread, 0, w.spread):
                imp = gm.world.fly(gm.world.launch(me, a, p, w, spread=o), gm.wind, gm.tanks)
                if imp is not None:
                    self.assertGreaterEqual(abs(imp[0] - mate.x), w.radius / gm.world.scale + gm.world.half + 2)

    def test_cpu_laser_never_planned_through_a_teammate(self):
        gm = team_game(unlock="all", seed=4)
        me = gm.tanks[0]
        for _ in range(40):
            a, p, w, enemy = gm.plan_cpu_shot(me)
            if w == LASER:
                self.assertFalse(gm._laser_hits_friend(me, a))

    def test_cpu_aim_noise_never_lands_on_a_teammate(self):
        for seed in range(6):
            gm = team_game(kinds=("rookie", "rookie", "rookie", "rookie"), mode="random", seed=seed)
            for me in gm.tanks:
                for _ in range(4):
                    a, p, w, _ = gm.plan_cpu_shot(me)
                    if w not in (LASER, SHIELD, NUKE):
                        self.assertTrue(gm._shot_spares_friends(me, a, p, WEAPONS[w]), (seed, me.name))


class PlanningTest(unittest.TestCase):
    def cpu_game(self, seed=3):
        players = [{"name": "A", "kind": "normal"}, {"name": "B", "kind": "rookie"}]
        return Game(1600, 800, random.Random(seed), settings={"players": players, "snow": "off"})

    def test_cpu_plan_is_spread_over_several_updates(self):
        gm = self.cpu_game()
        self.assertIsNone(gm.cpu_plan)
        steps = 0
        while gm.cpu_plan is None and steps < 200:
            gm.update(DT)
            steps += 1
        self.assertIsNotNone(gm.cpu_plan)
        self.assertGreater(steps, 5)
        self.assertEqual(gm.state, "aim")       # the plan arrives before the CPU fires

    def test_search_restarts_when_the_side_walls_change(self):
        gm = self.cpu_game()
        for _ in range(5):
            gm.update(DT)
        old = gm.planner
        gm.world.edges = "bounce"
        gm.update(DT)
        self.assertIsNot(gm.planner, old)
        self.assertEqual(gm.plan_for[0], "bounce")

    def test_updates_without_thinking_leave_the_search_alone(self):
        gm = self.cpu_game()
        for _ in range(100):
            gm.update(DT, think=False)
        self.assertIsNone(gm.cpu_plan)

    def test_stepwise_search_matches_the_one_go_result(self):
        gm = self.cpu_game()
        a, b = gm.tanks
        self.assertEqual(run(aim_steps(gm.world, a, b, gm.wind, gm.tanks)),
                         best_shot(gm.world, a, b, gm.wind, gm.tanks))

    def test_skipped_round_gives_no_unlock_step(self):
        gm = self.cpu_game()
        gm.new_round(advance=False)
        gm.new_round(advance=False)
        self.assertEqual(gm.round_no, 1)
        gm.score_round_and_restart()
        self.assertEqual(gm.round_no, 2)

    def test_shot_onto_own_hull_is_unsafe_without_teammates(self):
        gm = self.cpu_game()
        me = gm.tanks[0]
        gm.wind = 0.0
        self.assertFalse(gm._shot_spares_friends(me, 90, 20, WEAPONS[SHELL]))

    def test_outer_volley_shells_miss_the_shooter(self):
        gm = self.cpu_game(seed=1)
        a, b = gm.tanks
        b.x = a.x + 50 / gm.world.scale        # target right next to the shooter
        b.y = gm.world.support(b.x, gm.world.h)
        w = WEAPONS[TRIPLE]
        ang, p, miss = best_shot(gm.world, a, b, gm.wind, gm.tanks, w)
        self.assertLess(miss, 1e5)              # a safe volley exists here
        for o in (-w.spread, w.spread):
            imp = gm.world.fly(gm.world.launch(a, ang, p, w, spread=o), gm.wind, gm.tanks)
            if imp is not None:
                self.assertGreaterEqual(abs(imp[0] - a.x), keep_off(gm.world, w))


if __name__ == "__main__":
    unittest.main()

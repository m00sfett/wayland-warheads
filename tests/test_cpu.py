import random
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from warheads.cpu import aim_steps, best_shot, keep_off, run  # noqa: E402
from warheads.game import Game  # noqa: E402
from warheads.weapons import (BERTHA, LASER, MINI, NUKE, QUAKE, QUAKE_L, SHELL, SHIELD, TRIPLE,  # noqa: E402
                              WEAPONS)
from warheads.world import DT, Projectile  # noqa: E402
from helpers import flat_world, team_game  # noqa: E402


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


class CpuWarheadTest(unittest.TestCase):
    """The CPU feels out a target with shells before it spends limited warheads (#18)."""

    def game(self, level="ace", seed=0):
        players = [{"name": "A", "kind": level}, {"name": "B", "kind": "human"}]
        gm = Game(1200, 600, random.Random(seed), settings={"players": players, "unlock": "all", "snow": "off"})
        gm.world = flat_world(600, 300, 60)
        a, b = gm.tanks
        a.x, b.x = 100, 450
        a.y = b.y = 60
        b.hp = 40                     # a big lead: every warhead is tempting
        return gm, a, b

    def test_first_shot_is_a_probe(self):
        for level in ("rookie", "normal", "ace"):
            for seed in range(20):
                gm, a, b = self.game(level, seed)
                self.assertEqual(gm._pick_weapon(a, b), SHELL, (level, seed))

    def test_warheads_after_a_close_probe(self):
        picks = set()
        for seed in range(40):
            gm, a, b = self.game("ace", seed)
            a.misses[b.slot] = 2       # the last shell landed right next to it
            picks.add(gm._pick_weapon(a, b))
        self.assertTrue(picks & {QUAKE_L, BERTHA, MINI, LASER}, picks)
        far = set()
        for seed in range(40):
            gm, a, b = self.game("ace", seed)
            a.misses[b.slot] = 200     # way off: no nuke, Quake L or Bertha yet
            far.add(gm._pick_weapon(a, b))
        self.assertFalse(far & {NUKE, QUAKE_L, BERTHA}, far)

    def test_landing_shell_is_remembered(self):
        gm, a, b = self.game("ace")
        gm.turn = 0
        gm.start_turn()
        gm.cpu_plan = (60, 50, SHELL, b)
        a.angle, a.power, a.weapon = 60, 50, SHELL
        gm.fire()
        self.assertNotIn(b.slot, a.misses)
        while gm.projectiles:
            gm.update(DT)
        self.assertIn(b.slot, a.misses)


class CpuQuakeCatchTest(unittest.TestCase):
    """The CPU drives under an incoming quake, so it lands on the hull (#24)."""

    def game(self, weapon, land_x, b_hp=100, a_hp=100):
        players = [{"name": "A", "kind": "human"}, {"name": "B", "kind": "ace"}]
        gm = Game(1200, 600, random.Random(1), settings={"players": players, "snow": "off"})
        gm.world = wd = flat_world(600, 300, 60)
        a, b = gm.tanks
        a.x, b.x = 100, 400
        a.y = b.y = 60
        a.hp, b.hp = a_hp, b_hp
        gm.turn = 0
        gm.start_turn()
        b.fuel = 80
        gm.rng.random = lambda: 0.0          # always reacts
        gm.projectiles = [Projectile(land_x, 280, 0, 0, WEAPONS[weapon], a)]   # falls straight down
        gm.state = "flying"
        gm._plan_dodges()
        return gm, a, b, wd

    def test_drives_under_a_plain_quake(self):
        gm, a, b, wd = self.game(QUAKE, 430)
        self.assertTrue(gm.dodges[id(b)].get("catch"))
        while gm.projectiles:
            gm.update(DT)
        self.assertEqual(b.hp, 100)
        self.assertEqual(gm.quakes, [])                     # a dud on the hull: no wave
        self.assertLessEqual(abs(b.x - 430), wd.half)

    def test_quake_l_weighing(self):
        gm, a, b, wd = self.game(QUAKE_L, 430)              # equal sides: the wave hurts it as much
        self.assertTrue(gm.dodges[id(b)].get("catch"))
        while gm.projectiles:
            gm.update(DT)
        self.assertEqual(b.hp, 100 - WEAPONS[QUAKE_L].damage)
        self.assertEqual(gm.quakes, [])
        gm, a, b, wd = self.game(QUAKE_L, 430, a_hp=20)    # the wave would finish the shooter: let it land
        self.assertNotIn(id(b), gm.dodges)
        gm, a, b, wd = self.game(QUAKE_L, 430, b_hp=50, a_hp=20)   # but not at the price of its own life
        self.assertTrue(gm.dodges[id(b)].get("catch"))

    def test_out_of_reach_or_no_fuel(self):
        gm, a, b, wd = self.game(QUAKE, 560)                # too far to get there in time
        self.assertFalse(gm.dodges.get(id(b), {}).get("catch"))
        gm, a, b, wd = self.game(QUAKE, 430)
        b.fuel = 0
        gm.dodges = {}
        gm._plan_dodges()
        self.assertNotIn(id(b), gm.dodges)

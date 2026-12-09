import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from warheads.settings import clean_settings, clean_story  # noqa: E402
from warheads.snow import Snow  # noqa: E402
from warheads.story import CHAPTERS, UPGRADE_COST, Item, Prop, Story  # noqa: E402
from warheads.weapons import SHELL, WEAPONS  # noqa: E402
from warheads.world import AIR, DIRT, DT, SNOW, STONE, WOOD, World  # noqa: E402


class Ctl:
    left = right = up = down = fast = False

    def __init__(self, drive=0):
        self.drive = drive


def story(chapter=0, seed=1, **opts):
    return Story(1200, 600, random.Random(seed), settings={"snow": "off", "story": {"chapter": chapter}, **opts})


class FuelTest(unittest.TestCase):
    def test_a_bigger_tank_is_full_on_the_start_card(self):
        gm = Story(1200, 600, random.Random(1), settings={"snow": "off", "story": {"up": {"tank": 3}}})
        self.assertEqual(gm.player.fuel, gm.fuel_full(gm.player))


def flat(gm, ground=60, enemies=()):
    """Swap the chapter's field for a flat one: the player at x=100, the given enemies at (x, kind),
    the others far off and out of sight behind a wall."""
    wd = gm.world = World(gm.world.w, gm.world.h, gm.world.scale, "vanish")
    wd.fill([ground] * wd.w)
    gm.props, gm.items = [], []
    me = gm.player
    me.x, me.y, me.angle = 100.0, ground, 45
    for o in gm.enemies:
        o.x, o.y, o.span, o.hp = wd.w - 30.0, ground, 0, 0     # out of the way
    for o, (x, kind) in zip(gm.enemies, enemies):
        o.x, o.hp, o.kind, o.cool = float(x), 100.0, kind, 0.0
    gm.snow = Snow(gm)
    gm.card_confirm()
    gm.roll = 0.0
    return wd, me


def run(gm, frames, ctl=None):
    for _ in range(frames):
        gm.update(DT, ctl)


def finish_turn(gm, frames=60 * 30):
    """Let the shot in the air land and the turn end."""
    for _ in range(frames):
        gm.update(DT)
        if gm.state not in ("flying",):
            return


class StoryTest(unittest.TestCase):
    def test_every_chapter_builds_wide_and_starts_with_its_card(self):
        for ch in range(len(CHAPTERS)):
            gm = story(ch)
            wd = gm.world
            self.assertEqual(wd.w, gm.view_w * CHAPTERS[ch]["screens"])
            self.assertEqual(gm.state, "card")
            self.assertEqual(gm.card["kind"], "intro")
            for t in gm.tanks:
                self.assertTrue(wd.body_free(t.x, t.y), (ch, t.name))
                self.assertLessEqual(t.y, wd.support(t.x, wd.h) + 0.01)
            gm.card_confirm()
            self.assertEqual(gm.state, "roam")
            self.assertTrue(gm.objective)

    def test_free_drive_has_no_fuel_limit_and_the_camera_follows(self):
        gm = story()
        wd, me = flat(gm)
        run(gm, 60 * 12, Ctl(1))
        self.assertGreater(me.x, 600)
        self.assertGreater(gm.cam, 0)
        self.assertEqual(gm.state, "roam")

    def test_an_enemy_that_sees_you_starts_the_fight_and_shoots_first(self):
        gm = story()
        wd, me = flat(gm, enemies=[(400, "tank")])
        foe = gm.enemies[0]
        foe.sight = 400
        run(gm, 2)
        self.assertEqual(gm.state, "aim")
        self.assertIs(gm.active, foe)
        self.assertEqual(gm.engaged, [foe])

    def test_after_the_enemy_shot_it_is_your_turn_with_fuel(self):
        gm = story()
        wd, me = flat(gm, enemies=[(400, "tank")])
        gm.enemies[0].sight = 400
        for _ in range(60 * 40):
            gm.update(DT)
            if gm.state == "aim" and gm.active is me:
                break
        self.assertIs(gm.active, me)
        self.assertGreater(me.fuel, 0)
        self.assertEqual(gm.banner, "Your turn")

    def test_dying_on_a_mine_while_spotted_shows_the_wreck_card(self):
        gm = story()
        wd, me = flat(gm, enemies=[(400, "tank")])
        gm.enemies[0].sight = 400
        me.hp = 1
        gm.items = [Item("mine", me.x, 60.0)]
        run(gm, 60 * 5)
        self.assertEqual(gm.card["kind"], "wrecked")

    def test_weapon_choice_on_the_free_drive(self):
        gm = story(1)
        flat(gm)
        gm.select_weapon(3)
        self.assertEqual(gm.player.weapon, 3)
        self.assertEqual(gm.state, "roam")

    def test_an_enemy_that_joins_gets_its_turn_before_you(self):
        gm = story()
        wd, me = flat(gm, enemies=[(400, "tank"), (500, "tank")])
        a, b = gm.enemies[:2]
        a.sight, b.sight = 400, 10
        run(gm, 2)
        self.assertEqual(gm.engaged, [a])
        gm.alerted.add(id(b))         # a's shot woke b
        gm.state = "flying"
        finish_turn(gm)
        self.assertIs(gm.active, b)

    def test_two_mines_set_off_together_each_blow_where_they_lie(self):
        gm = story()
        wd, me = flat(gm)
        gm.items = [Item("mine", 400.0, 60.0), Item("mine", 430.0, 60.0)]
        blasts = []
        orig = Story.explode
        gm.explode = lambda x, y, w, *a: (blasts.append(round(x)), orig(gm, x, y, w, *a))
        gm.explode(415, 61, WEAPONS[SHELL])
        run(gm, 30)
        self.assertIn(400, blasts)
        self.assertIn(430, blasts)

    def test_ground_between_you_hides_you(self):
        gm = story()
        wd, me = flat(gm, enemies=[(400, "tank")])
        gm.enemies[0].sight = 1000
        wd.mat[60:200, 250:270] = STONE
        run(gm, 2)
        self.assertEqual(gm.state, "roam")

    def test_a_free_shot_that_hurts_an_unaware_enemy_is_an_ambush(self):
        gm = story()
        wd, me = flat(gm, enemies=[(700, "tank")])
        foe = gm.enemies[0]
        foe.sight = 100
        gm.explode(foe.x, foe.y + 2, WEAPONS[SHELL])      # as if the free shot landed
        gm.state = "flying"
        finish_turn(gm)
        self.assertIs(gm.active, foe)
        self.assertIn(foe, gm.engaged)
        self.assertLess(foe.hp, 100)

    def test_out_of_sight_for_two_turns_ends_the_fight(self):
        gm = story()
        wd, me = flat(gm, enemies=[(400, "tank")])
        foe = gm.enemies[0]
        foe.sight = 400
        run(gm, 2)
        foe.sight = 10            # you got away behind something
        for _ in range(2):
            gm.turn = 0
            gm.start_turn()
            gm.state = "flying"
            finish_turn(gm)
            if gm.state == "roam":
                break
            self.assertIs(gm.active, foe)
        self.assertEqual(gm.state, "roam")
        self.assertEqual(gm.engaged, [])

    def test_a_cleared_fight_goes_back_to_the_free_drive(self):
        gm = story()
        wd, me = flat(gm, enemies=[(400, "tank")])
        foe = gm.enemies[0]
        foe.sight = 400
        run(gm, 2)
        scrap = gm.scrap
        gm.turn = 0
        gm.start_turn()
        gm.hurt(foe, 999)
        gm.state = "flying"
        finish_turn(gm)
        self.assertEqual(gm.state, "roam")
        self.assertEqual(gm.scrap, scrap + 2)

    def test_barrel_low_on_the_truck_pushes_it_high_is_blocked(self):
        for angle, pushed in ((-5, True), (45, False)):
            gm = story(1)
            wd, me = flat(gm)
            truck = Prop("truck", 220.0, 60.0, 30.0, 24.0)
            gm.props = [truck]
            me.angle = angle
            run(gm, 60 * 4, Ctl(1))
            if pushed:
                self.assertGreater(truck.x, 260, angle)
            else:
                self.assertEqual(truck.x, 220.0)
                self.assertLess(me.x, 220 - 30 - wd.half + 1)

    def test_pushing_the_truck_to_the_depot_completes_the_goal(self):
        gm = story(1)
        wd, me = flat(gm)
        truck = Prop("truck", 220.0, 60.0, 30.0, 24.0)
        gm.props, gm.depot_x = [truck], 400
        me.angle = -5
        run(gm, 60 * 10, Ctl(1))
        self.assertEqual(gm.goal_i, 1)

    def test_barrel_high_on_a_mast_topples_it_into_a_stone_beam(self):
        gm = story(2)
        wd, me = flat(gm)
        mast = Prop("mast", 160.0, 60.0, 3.0, 140.0, 70)
        gm.props = [mast]
        me.angle = 30
        run(gm, 60 * 3, Ctl(1))
        self.assertNotIn(mast, gm.props)
        self.assertTrue((wd.mat[60:66, 170:290] == STONE).any())
        self.assertEqual(gm.goal_i, 1)

    def test_barrel_low_on_a_mast_does_not_move_it(self):
        gm = story(2)
        wd, me = flat(gm)
        mast = Prop("mast", 160.0, 60.0, 3.0, 140.0, 70)
        gm.props = [mast]
        me.angle = 5
        run(gm, 60 * 3, Ctl(1))
        self.assertEqual(mast.fall, -1.0)
        self.assertLess(me.x, 160)

    def test_a_felled_tree_bridges_a_gap(self):
        gm = story(2)
        wd, me = flat(gm)
        wd.mat[10:60, 200:300] = AIR       # a gap 100 px wide
        tree = Prop("tree", 180.0, 60.0, 3.0, 190.0, 40)
        gm.props = [tree]
        gm._topple(tree, 1)
        run(gm, 60)
        me.angle = 45
        run(gm, 60 * 8, Ctl(1))
        self.assertGreater(me.x, 320)
        self.assertGreaterEqual(me.y, 59)

    def test_tracks_crush_crates(self):
        gm = story()
        wd, me = flat(gm)
        gm._stamp_prop("crate", 200)
        self.assertTrue((wd.mat == WOOD).any())
        run(gm, 60 * 4, Ctl(1))
        self.assertGreater(me.x, 230)

    def test_a_rock_needs_shooting(self):
        gm = story()
        wd, me = flat(gm)
        gm._stamp_prop("rock", 200)
        run(gm, 60 * 4, Ctl(1))
        self.assertLess(me.x, 200)

    def test_standing_props_stop_shells(self):
        gm = story()
        wd, me = flat(gm)
        gm.props = [Prop("truck", 300.0, 60.0, 30.0, 24.0)]
        gm._sync_boxes()
        shell = wd.launch(me, 0, 30)
        hit = wd.fly(shell, 0, gm.tanks)
        self.assertIsNotNone(hit)
        self.assertLess(hit[0], 271)

    def test_mine_under_snow_is_hidden_and_goes_off_under_a_tank(self):
        gm = story()
        wd, me = flat(gm)
        mine = Item("mine", 200.0, 60.0)
        gm.items = [mine]
        wd.mat[60:63, :] = SNOW
        self.assertTrue(gm.hidden_mine(mine))
        hp = me.hp
        run(gm, 60 * 4, Ctl(1))
        self.assertFalse(mine.alive)
        self.assertLess(me.hp, hp)

    def test_pickups(self):
        gm = story()
        wd, me = flat(gm)
        me.hp = 50
        gm.items = [Item("repair", 160.0, 60.0), Item("chains", 220.0, 60.0), Item("scrap", 280.0, 60.0)]
        run(gm, 60 * 5, Ctl(1))
        self.assertEqual(me.hp, 50 + gm.level["heal"])
        self.assertEqual(me.grip, 1.0)
        self.assertEqual(gm.scrap, 3)

    def test_reaching_the_flag_wins_and_the_workshop_buys_upgrades(self):
        gm = story(0)
        wd, me = flat(gm)
        gm.scrap = 4
        me.x = gm.exit_x + 1
        run(gm, 1)
        self.assertEqual(gm.card["kind"], "won")
        self.assertIn(("save", {"chapter": 1, "scrap": 8, "up": gm.up, "shop": True}), gm.events)
        again = story(seed=2, story=gm.opts["story"])     # quit in the workshop and come back
        self.assertEqual(again.card["kind"], "workshop")
        gm.card_confirm()
        self.assertEqual(gm.card["kind"], "workshop")
        self.assertTrue(gm.buy(0))
        self.assertEqual(gm.scrap, 8 - UPGRADE_COST[0])
        self.assertEqual(gm.up["engine"], 1)
        self.assertFalse(gm.buy(3) and gm.buy(3))     # not enough scrap for both
        gm.card_confirm()
        self.assertEqual(gm.chapter, 1)
        self.assertAlmostEqual(gm.player.speed, 1.15)
        self.assertEqual(gm.card["kind"], "intro")

    def test_the_last_chapter_ends_the_campaign_and_starts_over(self):
        gm = story(len(CHAPTERS) - 1)
        wd, me = flat(gm)
        for o in gm.enemies:
            o.hp = 0
        run(gm, 1)
        self.assertEqual(gm.card["kind"], "end")
        gm.card_confirm()
        self.assertEqual(gm.chapter, 0)
        self.assertEqual(gm.opts["story"]["chapter"], 0)

    def test_wrecked_shows_the_card_and_retries_the_chapter(self):
        gm = story(1)
        wd, me = flat(gm)
        gm.hurt(me, 999)
        run(gm, 60 * 3)
        self.assertEqual(gm.card["kind"], "wrecked")
        gm.card_confirm()
        self.assertEqual(gm.chapter, 1)
        self.assertEqual(gm.player.hp, 100)

    def test_weapons_unlock_by_chapter_and_enemies_use_their_own_ammo(self):
        gm = story(0)
        self.assertFalse(gm.unlocked(gm.player, 3))     # Big Bertha from chapter 2
        self.assertTrue(story(1).unlocked(story(1).player, 3))
        scout = gm.enemies[0]
        self.assertTrue(gm.usable(scout, SHELL))
        self.assertFalse(gm.usable(scout, 3))

    def test_bunkers_never_move(self):
        gm = story()
        wd, me = flat(gm, enemies=[(600, "bunker")])
        b = gm.enemies[0]
        self.assertFalse(gm.drive(-1, DT, tank=b, dodge=True))

    def test_saved_progress_is_validated(self):
        self.assertEqual(clean_story({"chapter": 99, "scrap": -5, "up": {"engine": 7, "armor": "x"}}),
                         {"chapter": len(CHAPTERS) - 1, "scrap": 0,
                          "up": {"engine": 3, "armor": 0, "tank": 0, "plow": 0}, "shop": False})
        self.assertEqual(clean_story("junk")["chapter"], 0)
        s = clean_settings({"mode": "story", "story_level": "nightmare"})
        self.assertEqual((s["mode"], s["story_level"]), ("story", "medium"))


class DrivingTest(unittest.TestCase):
    """A hole is no trap: a dug-in barrel rides up, and stalled tracks bite over a wall of hull height."""

    def bump(self, gm, wd, x0, x1, top):
        wd.mat[60:top, x0:x1] = DIRT       # on the flat ground at y=60
        wd.touch()

    def test_the_player_rides_over_a_rise_with_the_barrel_lifted(self):
        gm = story()
        self.assertTrue(gm.player.heave and gm.player.lift)
        wd, me = flat(gm, ground=60)
        self.bump(gm, wd, 128, 150, 67)    # at -15 degrees the muzzle lands in this rise
        me.angle = -15
        run(gm, 60, Ctl(1))
        self.assertEqual(me.angle, 0)
        self.assertGreater(me.x, 100)

    def test_a_battle_barrel_dug_into_a_rise_still_stops_the_tank(self):
        gm = story()
        wd, me = flat(gm, ground=60)
        me.lift = False
        self.bump(gm, wd, 128, 150, 67)
        me.angle = -15
        run(gm, 60, Ctl(1))
        self.assertEqual((me.angle, me.x), (-15, 100))

    def test_a_wall_one_hull_high_is_climbed_after_a_moment(self):
        gm = story()
        wd, me = flat(gm, ground=60)
        self.bump(gm, wd, 130, 140, 74)    # 14 px: too high from a standstill, lower than the hull
        while me.x < 106:                  # the hull reaches the wall at x=108
            gm.update(DT, Ctl(1))
        run(gm, 6, Ctl(1))                 # at most a tenth of a second against it: still on the ground
        self.assertEqual(me.y, 60)
        top = 0
        for _ in range(240):
            gm.update(DT, Ctl(1))
            top = max(top, me.y)
        self.assertGreaterEqual(top, 74)
        self.assertGreater(me.x, 140)

    def test_stone_on_a_dirt_step_is_not_heaved_over(self):
        gm = story()
        wd, me = flat(gm, ground=60)
        self.bump(gm, wd, 130, 160, 68)          # 8 px of dirt ...
        wd.mat[68:76, 130:160] = STONE           # ... capped with 8 px of stone: lower than the hull
        wd.touch()
        for _ in range(240):
            gm.update(DT, Ctl(1))
        self.assertLess(me.x, 130)
        self.assertEqual(me.y, 60)

    def test_a_wall_taller_than_the_hull_stops_you_and_says_so(self):
        gm = story()
        wd, me = flat(gm, ground=60)
        self.bump(gm, wd, 130, 140, 90)    # 30 px: shoot your way out
        said = False
        for _ in range(240):
            gm.update(DT, Ctl(1))
            said = said or "blocked" in gm.banner.lower()
        self.assertLess(me.x, 130)
        self.assertTrue(said)


if __name__ == "__main__":
    unittest.main()

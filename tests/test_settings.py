import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from warheads.controls import (Controls, K_ENTER, K_RETURN, MAX_KEYS, MAX_PLAYERS, bind_key, clean_keys)  # noqa: E402
from warheads.settings import DEFAULTS, clean_players, clean_settings  # noqa: E402


class SettingsTest(unittest.TestCase):
    """Options, players and key bindings from the config file."""

    def test_settings_are_validated(self):
        s = clean_settings({"pixel": 7, "difficulty": "ace", "volume": 300, "ghost": "yes", "x": 1})
        self.assertEqual(s["pixel"], 1)
        self.assertEqual(s["players"][1]["kind"], "ace")      # 0.1 CPU skill carries over
        self.assertEqual(s["volume"], 100)
        self.assertIs(s["ghost"], True)
        self.assertNotIn("x", s)
        self.assertEqual(clean_settings("garbage"), DEFAULTS)

    def test_drive_options(self):
        s = clean_settings({})
        self.assertEqual((s["drive"], s["dodge"]), ("medium", "turn"))     # as before 0.7
        self.assertEqual((s["dodge_cpu"], s["dodge_human"]), (True, True))
        s = clean_settings({"drive": "far", "dodge": "long"})
        self.assertEqual((s["drive"], s["dodge"]), ("medium", "long"))
        self.assertEqual(clean_settings({"armor": 50})["armor"], "off")
        self.assertEqual(clean_settings({"armor": "100"})["armor"], "100")

    def test_key_bindings(self):
        keys = clean_settings({})["keys"]
        self.assertEqual(keys["fire"], [ord(" "), K_RETURN, K_ENTER])     # Space and Enter fire
        bad = clean_settings({"keys": {"fire": [ord("1"), "x", True, ord("F"), ord("F")],
                                         "quit": [ord("F")], "mute": "nope"}})["keys"]
        self.assertEqual(bad["fire"], [ord("F")])          # reserved, junk and duplicates dropped
        self.assertEqual(bad["quit"], [])                  # F already taken by fire
        self.assertEqual(bad["mute"], [ord("M")])          # invalid entry -> default
        moved = bind_key(keys, "fire", ord("A"))
        self.assertIn(ord("A"), moved["fire"])
        self.assertNotIn(ord("A"), moved["p1_left"])       # a key does only one thing
        self.assertEqual(bind_key(keys, "fire", ord("3")), keys)          # weapon keys stay
        many = keys
        for c in "FGHJK":
            many = bind_key(many, "fire", ord(c))
        self.assertEqual(len(many["fire"]), MAX_KEYS)
        old = clean_keys({"drive_left": [ord("Z")], "drive_right": [ord("X")]})   # 0.1 config
        self.assertEqual((old["p1_left"], old["p1_right"]), ([ord("Z")], [ord("X")]))
        self.assertEqual(clean_keys({})["p2_left"], [ord("J")])

    def test_players_are_validated(self):
        ps = clean_players([{"name": "\x00Evil\nName that is long", "kind": "human"},
                              {"kind": "off"}, {"kind": "god"}, "x"])
        self.assertEqual(ps[0]["name"], "EvilName t")         # printable, at most 10 chars
        self.assertEqual(sum(p["kind"] != "off" for p in ps), 2)   # never fewer than two
        self.assertEqual(len(clean_players(None)), MAX_PLAYERS)

    def test_old_settings_get_teams_and_snow_defaults(self):
        s = clean_settings({"players": [{"name": "a", "kind": "human"}, {"name": "b", "kind": "hard"}],
                              "snow": "blizzard", "teams": 3})
        self.assertEqual([p["team"] for p in s["players"]], ["A", "A", "B", "B"])
        self.assertEqual((s["snow"], s["teams"]), ("light", "off"))
        self.assertEqual(clean_settings({"players": [{"team": "C"}]})["players"][0]["team"], "A")

    def test_lost_key_release_does_not_block_driving(self):
        c = Controls()
        c.press("drive_left")      # its release never arrives
        c.press("drive_right")
        self.assertEqual(c.drive, 1)
        c.release("drive_right")
        self.assertEqual(c.drive, -1)
        c.reset()
        self.assertEqual(c.drive, 0)


if __name__ == "__main__":
    unittest.main()

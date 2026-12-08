"""Shared fixtures for the tests."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from warheads.game import Game  # noqa: E402
from warheads.world import World  # noqa: E402


def flat_world(w=600, h=300, ground=60, scale=1):
    wd = World(w, h, scale)
    wd.fill([ground] * w)
    return wd


def team_game(kinds=("normal", "normal", "normal", "normal"), teams=("A", "A", "B", "B"), mode="sides",
              seed=5, **opts):
    players = [{"name": f"P{i + 1}", "kind": k, "team": t} for i, (k, t) in enumerate(zip(kinds, teams))]
    return Game(1600, 700, random.Random(seed), settings={"players": players, "teams": mode, "snow": "off", **opts})

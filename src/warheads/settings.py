"""Players and options, validated from an untrusted source (the config file)."""
from .controls import DEFAULT_KEYS, clean_keys


LEVELS = ["rookie", "normal", "hard", "veteran", "ace"]
KINDS = ["human"] + LEVELS + ["off"]
DEFAULT_PLAYERS = [{"name": "YOU", "kind": "human", "team": "A"}, {"name": "CPU", "kind": "normal", "team": "A"},
                   {"name": "CPU 3", "kind": "off", "team": "B"}, {"name": "CPU 4", "kind": "off", "team": "B"}]
TEAMS = ("A", "B")
# story difficulty: CPU skill, enemy hit points, damage you take, hit points a repair kit gives back
STORY_LEVELS = {"easy": {"cpu": "rookie", "hp": 0.75, "taken": 0.7, "heal": 50},
                "medium": {"cpu": "normal", "hp": 1.0, "taken": 1.0, "heal": 40},
                "hard": {"cpu": "veteran", "hp": 1.3, "taken": 1.25, "heal": 30}}
STORY_UPGRADES = ("engine", "armor", "tank", "plow")
STORY_CHAPTERS = 6
UPGRADE_MAX = 3
DEFAULT_STORY = {"chapter": 0, "scrap": 0, "up": {k: 0 for k in STORY_UPGRADES}, "shop": False}
# armor bonus per match: extra hit points, and the weapons given up for it
ARMOR = {"off": (0, ()), "50nuke": (50, ("Interceptors",)), "50shield": (50, ("Nuke",)),
         "100": (100, ("Nuke", "Interceptors"))}
COLORS = (0xFF5CE65C, 0xFFF05050, 0xFF58A8FF, 0xFFE8C440)
NAME_LEN = 10
DEFAULTS = {"players": DEFAULT_PLAYERS, "terrain": "hills", "pixel": 1, "unlock": "rounds",
            "edges": "vanish", "ghost": True, "effects": "full", "volume": 70, "mute": False,
            "teams": "off", "snow": "light", "keys": DEFAULT_KEYS, "drive": "medium", "dodge": "turn",
            "armor": "off", "dodge_cpu": True, "dodge_human": True,
            "mode": "battle", "story_level": "medium", "story": DEFAULT_STORY}
CHOICES = {"terrain": ["flat", "hills", "mountains", "insane"],
           "pixel": [1, 2, 3],
           "unlock": ["rounds", "wins", "all"],
           "edges": ["vanish", "bounce", "wrap"],
           "drive": ["off", "short", "medium", "long"],     # how far a tank drives in its turn
           "dodge": ["turn", "off", "short", "medium", "long"],   # dodging: fuel left from the turn, or own budget
           "armor": list(ARMOR),
           "dodge_cpu": [True, False],     # CPU tanks may dodge a shot in the air
           "dodge_human": [True, False],   # human players may too
           "ghost": [True, False],
           "effects": ["full", "reduced"],
           "teams": ["off", "sides", "random"],
           "snow": ["off", "light", "medium", "heavy"],
           "mute": [False, True],
           "mode": ["battle", "story"],
           "story_level": list(STORY_LEVELS)}


def clean_name(v, fallback):
    name = "".join(c for c in v if c.isprintable()).strip()[:NAME_LEN] if isinstance(v, str) else ""
    return name or fallback


def clean_players(raw, difficulty=None):
    """Four player slots; at least two are always in play."""
    raw = raw if isinstance(raw, list) else []
    out = []
    for i, d in enumerate(DEFAULT_PLAYERS):
        p = raw[i] if i < len(raw) and isinstance(raw[i], dict) else {}
        kind = p.get("kind")
        if kind not in KINDS:
            kind = difficulty if i == 1 and difficulty in LEVELS else d["kind"]
        team = p.get("team") if p.get("team") in TEAMS else d["team"]
        out.append({"name": clean_name(p.get("name"), d["name"]), "kind": kind, "team": team})
    for p in out:
        if sum(q["kind"] != "off" for q in out) >= 2:
            break
        if p["kind"] == "off":
            p["kind"] = "normal"
    return out


def make_lineup(players, teams):
    """(slot, name, kind, team) of every tank in play. Teams need three tanks and both teams
    filled; otherwise everyone plays for themselves (team "")."""
    on = [(i + 1, p["name"], p["kind"], p["team"]) for i, p in enumerate(players) if p["kind"] != "off"]
    if teams == "off" or len(on) < 3 or len({e[3] for e in on}) < 2:
        return [e[:3] + ("",) for e in on]
    return on


def _count(v, hi):
    return int(min(hi, max(0, v))) if isinstance(v, int) and not isinstance(v, bool) else 0


def clean_story(raw):
    """Saved campaign progress: chapter, scrap and upgrade levels."""
    raw = raw if isinstance(raw, dict) else {}
    up = raw.get("up") if isinstance(raw.get("up"), dict) else {}
    return {"chapter": _count(raw.get("chapter"), STORY_CHAPTERS - 1), "scrap": _count(raw.get("scrap"), 9999),
            "up": {k: _count(up.get(k), UPGRADE_MAX) for k in STORY_UPGRADES}, "shop": raw.get("shop") is True}


def clean_settings(raw):
    """Validate settings from an untrusted source (config file); unknown keys are dropped."""
    out = dict(DEFAULTS)
    raw_d = raw if isinstance(raw, dict) else {}
    out["keys"] = clean_keys(raw_d.get("keys"))
    out["players"] = clean_players(raw_d.get("players"), raw_d.get("difficulty"))   # 0.1: one CPU skill
    out["story"] = clean_story(raw_d.get("story"))
    if not isinstance(raw, dict):
        return out
    for k, v in raw.items():
        if k in ("keys", "players", "story"):
            continue
        if k == "volume":
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out[k] = int(min(100, max(0, v)))
        elif k in CHOICES and v in CHOICES[k] and type(v) is type(CHOICES[k][0]):
            out[k] = v
    return out

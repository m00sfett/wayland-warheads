"""Story mode: a campaign of chapters on fields wider than the screen, with hybrid rules.

You drive freely in real time. An enemy that sees you starts a fight in turns, as in a battle, and
shoots first. Shoot an enemy that has not seen you and it is an ambush: your shot was the first turn.
Anyone who sees you during a fight joins it; it ends when the enemies in it are gone, or when you
stay out of their sight for two of your turns. Props stand in the way (crush, shoot, push or topple
them), pickups help, and every chapter has goals. Scrap from wrecks buys upgrades between chapters.
"""
import math
from dataclasses import dataclass

import numpy as np

from .game import S_DRIVE_SPEED, S_FUEL, Game
from .settings import COLORS, STORY_LEVELS
from .snow import Snow
from .weapons import BERTHA, QUAKE, SHELL, TRIPLE, WEAPONS
from .world import AIR, S_WIND, SNOWY, STONE, WOOD, Tank, World, generate_heights


# enemies: hit points, extra ammo (Shell is always unlimited), sight in screen widths, patrol range
ENEMIES = {
    "scout": dict(name="Scout", hp=70, ammo={}, sight=0.55, color=0xFFB8A890),
    "tank": dict(name="Tank", hp=100, ammo={TRIPLE: 2}, sight=0.65, color=0xFFC0786A),
    "patrol": dict(name="Patrol", hp=80, ammo={TRIPLE: 1}, sight=0.6, patrol=240, color=0xFFC89A5A),
    "mortar": dict(name="Mortar", hp=80, ammo={BERTHA: 2, TRIPLE: 2}, sight=0.75, color=0xFFA890B8),
    "bunker": dict(name="Bunker", hp=160, ammo={TRIPLE: 3}, sight=0.7, color=0xFF9A9A90, kind="bunker"),
    "fortress": dict(name="Fortress", hp=320, ammo={BERTHA: 4, QUAKE: 2, TRIPLE: 3}, sight=0.75,
                     color=0xFF8A7F78, kind="fortress"),
}
SCRAP = {"fortress": 8, "bunker": 3}      # scrap per wreck, 2 for the rest
# props in screen px: half width, height, hit points. Stamped ones become terrain (wood: the tracks
# crush it, stone: only blasts remove it); the others are objects you push or topple with the barrel.
STAMPED = {"crate": (9, 18, WOOD), "fence": (16, 14, WOOD), "rock": (15, 32, STONE), "wall": (9, 72, STONE)}
PUSH = {"barrel": (6, 14, 1), "truck": (30, 24, 0)}
TOPPLE = {"tree": (3, 190, 40), "mast": (3, 140, 70)}
S_LEVER = 26.0           # screen px above its foot the barrel tip must push a tree or mast to topple it
UPGRADES = (("engine", "Engine", "drives faster"), ("armor", "Armor", "takes less damage"),
            ("tank", "Fuel tank", "more fuel in a fight"), ("plow", "Plow blade", "less drag in snow"))
UPGRADE_COST = (3, 5, 8)
RETREAT_TURNS = 2
ROAM_BOOST = 1.8        # top speed factor on the free drive: the fields are long

CHAPTERS = (
    dict(title="The Road East", screens=3, terrain="hills", snow="light",
         text=("Command lost contact with the outpost beyond the ridge.",
               "Drive east, clear the road and find out why."),
         hint="A/D drive · lower the barrel to plow snow · a rock too high to climb wants a shell",
         enemies=(("scout", 0.42), ("tank", 0.8)),
         props=(("crate", 0.2), ("fence", 0.26), ("rock", 0.6), ("crate", 0.67)),
         items=(("ammo", 0.33), ("repair", 0.52), ("scrap", 0.9)),
         goals=(("reach",),)),
    dict(title="Supply Run", screens=3, terrain="hills", snow="medium", depot=0.8,
         text=("The outpost is empty, but its supply truck still stands by the road.",
               "Push it to the depot with your barrel before the patrols find it."),
         hint="Keep the barrel low on the truck to push it · mines hide under the snow, plow them free",
         enemies=(("patrol", 0.5), ("tank", 0.88)),
         props=(("truck", 0.12), ("crate", 0.33), ("barrel", 0.6), ("fence", 0.7)),
         items=(("chains", 0.24), ("mine", 0.41), ("repair", 0.55), ("mine", 0.66)),
         goals=(("push",), ("reach",))),
    dict(title="Radio Silence", screens=3, terrain="mountains", snow="medium", gaps=((0.5, 120),),
         text=("Enemy masts jam our radios across the valley.",
               "Topple both of them. A felled tree makes a fine bridge."),
         hint="To topple a tree or mast, drive into it with the barrel tip high on it (about 25-40°)",
         enemies=(("mortar", 0.36), ("patrol", 0.62), ("bunker", 0.74)),
         props=(("mast", 0.3), ("rock", 0.57), ("mast", 0.84)),
         items=(("repair", 0.25), ("plate", 0.6), ("ammo", 0.7)),
         goals=(("topple",), ("reach",))),
    dict(title="White Silence", screens=3, terrain="flat", snow="heavy",
         text=("A minefield lies under the fresh snow before the enemy line.",
               "Plow your way through and break the line."),
         hint="Mines show once the snow is off them · Shift aims faster",
         enemies=(("tank", 0.4), ("mortar", 0.62), ("patrol", 0.76), ("tank", 0.9)),
         props=(("fence", 0.14), ("crate", 0.5)),
         items=(("mine", 0.2), ("mine", 0.245), ("mine", 0.29), ("mine", 0.335), ("repair", 0.37),
                ("ammo", 0.45), ("mine", 0.48), ("mine", 0.53), ("mine", 0.57), ("scrap", 0.6),
                ("repair", 0.7)),
         goals=(("destroy",), ("reach",))),
    dict(title="The Ice Wall", screens=3, terrain="mountains", snow="heavy",
         text=("A wall of stone closes the pass, with guns behind it.",
               "Blast a way through and take down their mast."),
         hint="Barrels go up when shot: push one to the wall first",
         enemies=(("patrol", 0.35), ("bunker", 0.56), ("mortar", 0.7), ("bunker", 0.8)),
         props=(("crate", 0.2), ("barrel", 0.44), ("wall", 0.5), ("barrel", 0.63), ("mast", 0.9)),
         items=(("chains", 0.15), ("repair", 0.3), ("plate", 0.42), ("ammo", 0.6), ("repair", 0.75)),
         goals=(("topple",), ("reach",))),
    dict(title="The Fortress", screens=4, terrain="hills", snow="light",
         text=("The jamming came from the fortress on the hill.",
               "Break its walls and destroy it. Then the valley is ours."),
         hint="The fortress hides behind stone: blast the walls or lob shells over them",
         enemies=(("tank", 0.3), ("patrol", 0.5), ("bunker", 0.68), ("fortress", 0.88)),
         props=(("rock", 0.2), ("crate", 0.4), ("barrel", 0.62), ("wall", 0.845), ("wall", 0.915)),
         items=(("repair", 0.25), ("ammo", 0.45), ("scrap", 0.55), ("plate", 0.6), ("repair", 0.76)),
         goals=(("destroy",),)),
)
GOAL_TEXT = {"reach": "Reach the flag", "destroy": "Destroy every enemy",
             "push": "Push the truck to the depot", "topple": "Topple the masts"}


@dataclass
class Prop:
    kind: str
    x: float
    y: float
    w: float            # half width, game px
    h: float
    hp: float = 0.0
    vy: float = 0.0
    fall: float = -1.0  # topple progress 0..1, -1 while standing
    dir: int = 1


@dataclass
class Item:
    kind: str
    x: float
    y: float
    alive: bool = True


class Story(Game):
    """The campaign. Reuses the battle's turns, CPU and combat; adds the free drive in between."""

    def __init__(self, width, height, rng=None, settings=None):
        self.card = None
        super().__init__(width, height, rng, settings=settings)

    # --- campaign ------------------------------------------------------
    def new_match(self):
        """(Re)start the saved chapter."""
        p = self.opts["story"]
        self.chapter = min(p["chapter"], len(CHAPTERS) - 1)
        self.scrap, self.up = p["scrap"], dict(p["up"])
        self.lineup, self.match_teams, self.round_no = [], "off", 0
        self.new_round()
        if p["shop"]:
            self.card = self._workshop()     # quit in the workshop: it waits there

    def pending_setup(self, players, teams):
        return False

    def _save(self, shop=False):
        self.opts["story"] = p = {"chapter": self.chapter, "scrap": self.scrap, "up": dict(self.up), "shop": shop}
        self.events.append(("save", p))

    @property
    def level(self):
        return STORY_LEVELS[self.opts["story_level"]]

    def snow_level(self):
        return "off" if self.opts["snow"] == "off" else CHAPTERS[self.chapter]["snow"]

    def unlocked(self, tank, i):
        """Enemies carry only their own ammo; you get a weapon more with every chapter."""
        return tank.cpu or WEAPONS[i].unlock <= self.chapter + 1

    @property
    def player(self):
        return self.tanks[0]

    @property
    def enemies(self):
        return self.tanks[1:]

    def S(self, v):
        """Screen px to game px."""
        return v / self.world.scale

    # --- building a chapter ------------------------------------------------
    def new_round(self, advance=True):
        ch = CHAPTERS[self.chapter]
        r, s = self.rng, self.opts["pixel"]
        self.round_no += advance
        self.round_opts = {"terrain": self.opts["terrain"], "pixel": s}
        self.view_w = self.sw // s
        w, h = self.view_w * ch["screens"], self.sh // s
        self.world = wd = World(w, h, s, "vanish")
        hs = generate_heights(w, h, ch["terrain"], r, span=ch["screens"])
        start = min(w - 1, int(self.S(160)))
        hs[:start] = hs[start]          # a flat start to roll in on
        self.props, self.items = [], []
        for f, width in ch.get("gaps", ()):     # a gap in a plateau, a tree beside it to fell across
            c, half, rim = int(f * w), int(self.S(width) / 2), int(self.S(150))
            lo, hi = max(1, c - half - rim), min(w - 1, c + half + rim)
            top = float(hs[lo:hi].mean())
            hs[lo:hi] = top
            ramp = int(self.S(90))
            for k in range(1, ramp + 1):      # ease the plateau into the hills around
                f = k / (ramp + 1)
                for j in (lo - k, hi - 1 + k):
                    if 0 <= j < w:
                        hs[j] = hs[j] * f + top * (1 - f)
            hs[c - half:c + half] = max(2.0, top - self.S(70))
            self._add_prop("tree", c - half - self.S(26))
        wd.fill(hs)
        me = Tank(self._player_name(), wd.half + 2, 45, COLORS[0], slot=1, fuel=S_FUEL / s)
        me.speed = 1 + 0.15 * self.up["engine"]
        me.grip = 0.5 + 0.15 * self.up["plow"]
        me.heave = me.lift = True      # no hole is a trap: see Game.drive
        self.tanks = [me]
        me.fuel = self.fuel_full(me)
        lvl = self.level
        for k, (kind, f) in enumerate(ch["enemies"]):
            e = ENEMIES[kind]
            hp = round(e["hp"] * lvl["hp"])
            t = Tank(e["name"], f * w, 135, e["color"], cpu=True, level=lvl["cpu"], slot=10 + k, team="E",
                     fuel=S_FUEL / s, kind=e.get("kind", "tank"), hp=hp, max_hp=hp)
            t.ammo = [0] * len(WEAPONS)
            t.ammo[SHELL] = -1
            for i, n in e["ammo"].items():
                t.ammo[i] = n
            t.role, t.home, t.pdir, t.cool = kind, t.x, -1, 0.0
            t.span = self.S(e.get("patrol", 0))
            t.sight = e["sight"] * self.view_w
            if t.span:
                t.speed = 0.45
            self.tanks.append(t)
        for t in self.tanks:
            self._level(t)
        self.score = [0] * len(self.tanks)
        for kind, f in ch["props"]:
            if kind in STAMPED:
                self._stamp_prop(kind, f * w)
            else:
                self._add_prop(kind, f * w)
        for kind, f in ch["items"]:     # mines go in before the snow, so it covers them
            if kind == "mine":
                self.items.append(Item(kind, f * w, wd.surface(f * w)))
        self.snow = Snow(self)
        for kind, f in ch["items"]:
            if kind != "mine":
                self.items.append(Item(kind, f * w, wd.surface(f * w)))
        for t in self.tanks:
            t.y = wd.support(t.x, wd.h)
        for p in self.props:
            p.y = wd.support(p.x, wd.h, int(p.w))
        wd.touch()
        self.exit_x = w - self.S(70)
        self.depot_x = ch.get("depot", 0) * w
        self.wind = r.uniform(-0.3, 0.3) * S_WIND
        self._clear_air()
        self.turn = self.cycle_first = 0
        self.message, self.banner, self.banner_t = "", "", 0.0
        self.winner, self.winner_team = None, ""
        self.team_last, self.cycle_seen = {}, set()
        self.timer = 0.0
        self.cpu_plan = self.planner = None
        self.engaged, self.alerted, self.hidden = [], set(), 0
        self.goal_i, self.chains_t, self.roll, self.plate = 0, 0.0, 0.0, 0
        self.cam = 0.0
        self.state = "card"
        self.card = {"kind": "intro", "title": f"Chapter {self.chapter + 1}: {ch['title']}",
                     "lines": list(ch["text"]), "hint": ch["hint"], "prompt": "Enter to start"}
        self._sync_boxes()

    def _player_name(self):
        p = self.opts["players"][0]
        return p["name"] if p["kind"] == "human" else "YOU"

    def _add_prop(self, kind, x):
        hw, ht, hp = PUSH.get(kind) or TOPPLE[kind]
        self.props.append(Prop(kind, x, 0.0, self.S(hw), self.S(ht), hp))

    def _stamp_prop(self, kind, x):
        wd = self.world
        hw, ht, mat = STAMPED[kind]
        hw, ht = self.S(hw), self.S(ht)
        for c in range(max(0, int(x - hw)), min(wd.w, int(x + hw) + 1)):
            base = wd.surface(c)
            u = (c - x) / hw
            top = ht * (math.sqrt(max(0.0, 1 - u * u)) * 0.5 + 0.5) if kind == "rock" else ht
            col = wd.mat[:, c]
            for y in range(base, min(wd.h, base + int(top))):
                if kind == "fence" and int(c - x) % max(2, int(self.S(8))) and (y - base) % max(2, int(self.S(6))) > 1:
                    continue        # posts and rails, not a solid block
                col[y] = mat
        wd.touch(x - hw - 1, x + hw + 2)

    # --- cards -------------------------------------------------------------
    def card_confirm(self):
        c = self.card
        if c is None:
            return
        kind, self.card = c["kind"], None
        if kind == "intro":
            self.state, self.roll = "roam", 0.9      # roll in from the left
        elif kind == "won":
            self.card = self._workshop()
        elif kind == "workshop":
            self._save()
            self.new_round()
        elif kind == "wrecked":
            self.new_round(advance=False)
        elif kind == "end":
            self.chapter = 0
            self._save()
            self.new_round()

    def buy(self, i):
        if self.card is None or self.card["kind"] != "workshop" or not 0 <= i < len(UPGRADES):
            return False
        key = UPGRADES[i][0]
        lv = self.up[key]
        if lv >= len(UPGRADE_COST) or self.scrap < UPGRADE_COST[lv]:
            return False
        self.scrap -= UPGRADE_COST[lv]
        self.up[key] = lv + 1
        self._save(shop=True)
        self.events.append(("buy", 1.0))
        self.card = self._workshop()
        return True

    def _workshop(self):
        rows = []
        for i, (key, name, what) in enumerate(UPGRADES):
            lv = self.up[key]
            cost = UPGRADE_COST[lv] if lv < len(UPGRADE_COST) else None
            rows.append({"key": str(i + 1), "name": name, "what": what, "level": lv, "max": len(UPGRADE_COST),
                         "cost": cost, "affordable": cost is not None and cost <= self.scrap})
        return {"kind": "workshop", "title": "Workshop", "lines": [f"{self.scrap} scrap to spend"],
                "rows": rows, "hint": "1-4 buy an upgrade", "prompt": "Enter for the next chapter"}

    def _won(self):
        last = self.chapter == len(CHAPTERS) - 1
        self.scrap += 4
        self.chapter = 0 if last else self.chapter + 1
        self._save(shop=not last)
        self.state = "card"
        self.events.append(("chapter", True))
        if last:
            self.chapter = len(CHAPTERS) - 1     # keep the last field on screen behind the card
            self.card = {"kind": "end", "title": "The valley is free", "hint": "",
                         "lines": ["The fortress is rubble and the radios speak again.",
                                   "Your upgrades and scrap stay for another run."],
                         "prompt": "Enter to play the campaign again"}
        else:
            self.card = {"kind": "won", "title": "Chapter complete", "hint": "",
                         "lines": [f"+4 scrap · {self.scrap} in total"], "prompt": "Enter for the workshop"}

    def _wrecked(self):
        self.state = "card"
        self.engaged = []
        self.events.append(("chapter", False))
        self.card = {"kind": "wrecked", "title": "Your tank is wrecked", "hint": "",
                     "lines": ["The chapter starts over; your saved scrap is kept."],
                     "prompt": "Enter to try again"}

    # --- goals -------------------------------------------------------------
    def goal_done(self, g):
        if g[0] == "reach":
            return self.player.x >= self.exit_x
        if g[0] == "destroy":
            return not any(o.alive for o in self.enemies)
        if g[0] == "push":
            return any(p.kind == "truck" and p.x >= self.depot_x for p in self.props)
        if g[0] == "topple":
            return not any(p.kind == "mast" and p.fall < 0 for p in self.props)
        return True

    @property
    def objective(self):
        goals = CHAPTERS[self.chapter]["goals"]
        if self.goal_i >= len(goals):
            return ""
        g = goals[self.goal_i]
        txt = GOAL_TEXT[g[0]]
        if g[0] == "topple":
            n = sum(1 for k, _ in CHAPTERS[self.chapter]["props"] if k == "mast")
            left = sum(1 for p in self.props if p.kind == "mast")
            txt += f" ({n - left}/{n})"
        elif g[0] == "destroy":
            left = sum(o.alive for o in self.enemies)
            txt += f" ({left} left)"
        return txt

    def _advance_goals(self):
        goals = CHAPTERS[self.chapter]["goals"]
        while self.goal_i < len(goals) and self.goal_done(goals[self.goal_i]):
            self.goal_i += 1
            if self.goal_i < len(goals):
                self.banner, self.banner_t = "Objective complete", 1.8
        return self.goal_i >= len(goals)

    # --- the free drive --------------------------------------------------------
    def update(self, dt, ctl=None, think=True):
        me = self.player
        if self.state == "aim" and not me.alive:
            self.state = "flying"     # nobody left to shoot at: end the turn, then the card
        super().update(dt, ctl if self.state != "card" else None, think)
        if self.state == "roam":
            self._roam(dt, ctl)
            if not me.alive:
                self.state = "flying"     # a mine or a fall: wait for things to settle, then the card
            elif self._advance_goals():
                self._won()
        elif self.state in ("aim", "flying"):
            self._advance_goals()
        self._props(dt)
        self._items()
        if self.chains_t > 0:
            self.chains_t -= dt
            if self.chains_t <= 0:
                me.grip = 0.5 + 0.15 * self.up["plow"]
        self._sync_boxes()
        self._camera(dt)

    def _roam(self, dt, ctl):
        me, s = self.player, self.world.scale
        me.fuel = self.fuel_full(me)       # no fuel limit between fights
        d = 0
        if ctl is not None:
            k = 3 if ctl.fast else 1
            me.angle = min(195.0, max(-15.0, me.angle + (ctl.left - ctl.right) * 40 * k * dt))
            me.power = min(100, max(5, me.power + (ctl.up - ctl.down) * 25 * k * dt))
            d = ctl.drive_of(me.slot) if hasattr(ctl, "drive_of") else getattr(ctl, "drive", 0)
        if self.roll > 0:
            self.roll -= dt
            d = d or 1
        self.driving = self.drive(d, dt)
        if me.alive and me.stall >= 1.5 and self.banner_t <= 0:     # a wall even the tracks cannot climb
            self.banner, self.banner_t = "Blocked ahead: shoot a way through", 2.0
        for o in self.enemies:
            o.cool = max(0.0, o.cool - dt)
            if o.alive and o.span and o.fall_from is None:     # patrols drive back and forth
                o.fuel = S_FUEL / s
                if not self.drive(o.pdir, dt, tank=o) or abs(o.x - o.home) > o.span and (o.x - o.home) * o.pdir > 0:
                    o.pdir = -o.pdir
                    o.vx = 0.0
        self.alerted.clear()
        spotter = None if not me.alive else \
            next((o for o in self.enemies if o.alive and not o.cool and self.sees(o, me)), None)
        if spotter is not None:
            self._start_fight(spotter, f"Spotted by the {spotter.name.lower()}!")

    def drive(self, direction, dt, tank=None, dodge=False):
        t = tank or self.active
        if t.kind != "tank":
            return False          # bunkers and the fortress stay put
        if self.state != "roam" or t is not self.player:
            return super().drive(direction, dt, tank, dodge)
        base = t.speed
        t.speed = base * ROAM_BOOST
        try:
            return super().drive(direction, dt, tank, dodge)
        finally:
            t.speed = base

    def sees(self, o, t):
        """o has t in sight: close enough and no ground between their turrets."""
        wd = self.world
        if abs(o.x - t.x) > o.sight:
            return False
        y0, y1 = o.y + wd.th * 0.9, t.y + wd.th * 0.9
        n = int(max(abs(t.x - o.x), abs(y1 - y0)) / 2) + 2
        xs = np.linspace(o.x, t.x, n).astype(int).clip(0, wd.w - 1)
        ys = np.linspace(y0, y1, n).astype(int)
        inside = (ys >= 0) & (ys < wd.h)
        return not (wd.mat[ys[inside], xs[inside]] != AIR).any()

    # --- fights ------------------------------------------------------------
    def fire(self):
        if self.state == "roam":
            self.state = "aim"        # a free shot is a turn of its own
            self.alerted.clear()
            super().fire()
            if self.state == "aim":
                self.state = "roam"
            return
        super().fire()

    def select_weapon(self, i):
        if self.state == "roam":
            self.state = "aim"        # you may pick a weapon on the free drive too
            super().select_weapon(i)
            self.state = "roam"
            return
        super().select_weapon(i)

    def drive_rules(self):
        return "medium", "turn"       # the drive options are for battles; the story keeps its own fuel

    def may_dodge(self, t):
        return True

    def fuel_full(self, t):
        return super().fuel_full(t) * ((1 + 0.3 * self.up["tank"]) if t is self.player else 1)

    def _start_fight(self, first, banner):
        me = self.player
        self.engaged = [first] + [o for o in self.enemies if o is not first and o.alive and self.sees(o, me)]
        self.hidden = 0
        self.turn = self.tanks.index(first)
        self.start_turn()
        self.banner, self.banner_t = banner, 1.8

    def start_turn(self):
        t = self.active
        spent = t.dodged
        super().start_turn()
        if t is self.player:
            t.fuel = max(0.0, self.fuel_full(t) - spent)
            self.banner, self.banner_t = "Your turn", 1.2

    def _end_turn(self):
        me, cur = self.player, self.active
        if not me.alive:
            self._wrecked()
            return
        fight = bool(self.engaged)
        order = [me] + self.engaged
        joined = [o for o in self.enemies if o.alive and o not in self.engaged
                  and (id(o) in self.alerted or self.sees(o, me))]
        self.alerted.clear()
        self.engaged = [o for o in self.engaged if o.alive] + joined
        if not self.engaged:
            if fight:
                self.banner, self.banner_t = "Area clear", 1.8
            self._roam_on()
            return
        if not fight:            # the free shot woke them: an ambush, they answer
            self._next(self.engaged[0], banner=f"Ambush! The {self.engaged[0].name.lower()} answers")
            return
        if cur is me:
            self.hidden = 0 if any(self.sees(o, me) for o in self.engaged) else self.hidden + 1
            if self.hidden >= RETREAT_TURNS:
                for o in self.engaged:
                    o.cool = 6.0
                self.engaged = []
                self.banner, self.banner_t = "You slipped away", 1.8
                self._roam_on()
                return
        i = order.index(cur) if cur in order else 0
        rest = [o for o in order[i + 1:] if o in self.engaged] + joined    # newcomers shoot last
        nxt = rest[0] if rest else me
        if nxt is me:
            self.wind = self.next_wind()     # every enemy in the fight had its turn
        self._next(nxt)

    def _next(self, t, banner=""):
        self.turn = self.tanks.index(t)
        self.start_turn()
        if banner:
            self.banner, self.banner_t = banner, 1.8

    def _roam_on(self):
        self.state, self.turn = "roam", 0
        self.cpu_plan = self.planner = None
        self.dodges = {}

    def hurt(self, t, dmg):
        if not t.alive:
            return
        if t is self.player:
            dmg *= self.level["taken"] * (1 - 0.12 * self.up["armor"])
            if self.plate > 0 and dmg > 0:
                dmg *= 0.5
                self.plate -= 1
        elif t not in self.engaged:
            self.alerted.add(id(t))
        super().hurt(t, dmg)
        if not t.alive and t is not self.player:
            n = SCRAP.get(t.kind, 2)
            self.scrap += n
            self._particle(t.x, t.y + self.world.th * 2.4, 0, 10, 1.6, 0xFFFFC24A, "text", text=f"+{n} scrap")

    # --- props and pickups --------------------------------------------------
    def _sync_boxes(self):
        """Standing props stop shells like the ground does."""
        # shortcut: shells are checked once per step (up to 14 screen px), so thin props get a wider box
        half = [max(p.w, self.S(8)) for p in self.props]
        self.world.boxes = [(p.x - w, p.y, p.x + w, p.y + p.h + self.S(8)) for p, w in zip(self.props, half)
                            if p.fall < 0]

    def _obstacle(self, t, nx, ny, d):
        wd = self.world
        me = t is self.player
        a = math.radians(t.angle)
        mx, my = nx + wd.barrel * math.cos(a), ny + wd.pivot + wd.barrel * math.sin(a)
        for p in self.props:
            if p.fall >= 0:
                continue
            if me and (mx - nx) * d > 0 and p.x - p.w <= mx <= p.x + p.w and p.y <= my <= p.y + p.h:
                if p.kind in TOPPLE:
                    if my >= p.y + self.S(S_LEVER):
                        self._topple(p, d)
                        continue
                    self.banner, self.banner_t = "It won't budge: push it higher up", 1.2
                    return True
                if not self._push(p, nx - t.x, t):
                    return True
                if p.kind == "truck":     # heavy: half speed while pushing
                    t.vx = math.copysign(min(abs(t.vx), S_DRIVE_SPEED * t.speed / wd.scale * 0.5), t.vx)
                continue
            if abs(p.x - nx) < p.w + wd.half and ny < p.y + p.h and p.y < ny + wd.th:
                return True
        return False

    def _push(self, p, dx, pusher):
        wd = self.world
        x = p.x + dx
        if x - p.w < 0 or x + p.w >= wd.w - 1:
            return False
        x0, x1 = max(0, int(x - p.w)), min(wd.w, int(x + p.w) + 1)
        box = wd.mat[max(0, int(p.y)):int(p.y + p.h) + wd.climb_run, x0:x1]
        snow = np.isin(box, SNOWY)
        if snow.any():
            box[snow] = AIR       # it shoves the snow aside
            wd.touch(x0, x1)
        y = wd.support(x, int(p.y + wd.climb_run), int(p.w))
        if y < p.y - wd.climb:
            y = p.y               # over an edge: it falls from there
        if not wd.body_free(x, y, int(p.w), int(p.h)):
            return False
        for o in self.tanks:
            if o is not pusher and o.alive and abs(o.x - x) < p.w + wd.half and y < o.y + wd.th and o.y < y + p.h:
                return False
        for q in self.props:
            if q is not p and q.fall < 0 and abs(q.x - x) < p.w + q.w and y < q.y + q.h and q.y < y + p.h:
                return False
        p.x, p.y = x, y
        return True

    def _topple(self, p, d):
        if p.fall < 0:
            p.fall, p.dir = 0.0, d
            self.events.append(("thud", 0.4))

    def _props(self, dt):
        wd = self.world
        for p in list(self.props):
            if p.fall >= 0:
                p.fall += dt / 0.8
                if p.fall >= 1:
                    self.props.remove(p)
                    self._lay(p)
                continue
            g = wd.support(p.x, p.y + 0.5, int(p.w))
            if p.y > g + 0.01:
                p.vy -= wd.g * dt
                p.y = max(g, p.y + p.vy * dt)
            else:
                p.vy = 0.0

    def _lay(self, p):
        """A toppled tree or mast becomes a beam in the terrain: a bridge where it spans a gap."""
        wd = self.world
        mat = WOOD if p.kind == "tree" else STONE
        thick = max(2, round(self.S(6)))
        y0 = int(p.y)
        xs = range(int(p.x), int(p.x + p.dir * p.h), p.dir)
        for c in xs:
            if not 0 <= c < wd.w:
                break
            if any(o.alive and abs(o.x - c) <= wd.half and o.y < y0 + thick and y0 < o.y + wd.th for o in self.tanks):
                continue          # never inside a tank
            col = wd.mat[y0:min(wd.h, y0 + thick), c]
            col[col == AIR] = mat
        lo, hi = sorted((int(p.x), int(p.x + p.dir * p.h)))
        wd.touch(lo - 1, hi + 2)
        self.events.append(("thud", 0.8))
        for _ in range(14):
            x = p.x + p.dir * self.rng.uniform(0, p.h)
            self._particle(x, y0 + thick, self.rng.uniform(-6, 6), self.rng.uniform(2, 10), 1.4,
                           0xFFE6EDF5, "dust", self.rng.uniform(5, 10))

    def _items(self):
        wd, me = self.world, self.player
        for it in self.items:
            if not it.alive:
                continue
            top = wd.surface(it.x)
            if it.kind == "mine":
                it.y = min(it.y, top)      # the ground under it was blown away: it drops
                for t in self.tanks:
                    if t.alive and abs(t.x - it.x) <= wd.half and t.y <= it.y + self.S(4):
                        self._detonate(it)
                        break
                continue
            it.y = top
            if me.alive and abs(me.x - it.x) <= wd.half + self.S(4) and abs(me.y - it.y) < wd.th:
                it.alive = False
                self._pick(it.kind)

    def hidden_mine(self, it):
        """Snow lies on the mine: you can't see it."""
        return self.world.surface(it.x) > it.y + 1

    def _detonate(self, it):
        if it.alive:
            it.alive = False
            self.explode(it.x, it.y + 1, WEAPONS[SHELL])

    def _pick(self, kind):
        me, wd = self.player, self.world
        if kind == "repair":
            n = int(min(me.max_hp - me.hp, self.level["heal"]))
            me.hp += n
            txt = f"+{n} HP"
        elif kind == "ammo":
            me.ammo[TRIPLE] = max(0, me.ammo[TRIPLE]) + 2
            me.ammo[BERTHA] = max(0, me.ammo[BERTHA]) + 1
            txt = "Ammo"
        elif kind == "plate":
            self.plate += 2
            txt = "Armor plate"
        elif kind == "chains":
            me.grip, self.chains_t = 1.0, 45.0
            txt = "Snow chains"
        else:
            self.scrap += 3
            txt = "+3 scrap"
        self._particle(me.x, me.y + wd.th * 2.4, 0, 10, 1.6, 0xFFFFFFFF, "text", text=txt)
        self.events.append(("pickup", 1.0))

    def explode(self, x, y, weapon, direct=None, boost=1.0):
        super().explode(x, y, weapon, direct, boost)
        if weapon.kind == "quake":
            return
        reach = weapon.radius / self.world.scale + self.S(4)
        for p in list(self.props):
            if p.fall >= 0:
                continue
            d = math.hypot(max(0.0, abs(p.x - x) - p.w), max(0.0, p.y - y, y - p.y - p.h))
            if d > reach:
                continue
            if p.kind == "barrel":
                self.props.remove(p)
                bx, by = p.x, p.y + p.h / 2
                self.timers.append([0.12, lambda bx=bx, by=by: self.explode(bx, by, WEAPONS[BERTHA])])
            elif p.kind in TOPPLE:
                p.hp -= weapon.damage * boost * (1 - 0.6 * d / reach)
                if p.hp <= 0:
                    self._topple(p, 1 if p.x >= x else -1)
        for it in self.items:
            if it.alive and it.kind == "mine" and math.hypot(it.x - x, it.y - y) < reach + self.S(6):
                it.alive = False
                mx, my = it.x, it.y + 1
                self.timers.append([0.15, lambda mx=mx, my=my: self.explode(mx, my, WEAPONS[SHELL])])

    # --- camera --------------------------------------------------------------
    def _camera(self, dt):
        me, vw, wd = self.player, self.view_w, self.world
        if self.projectiles:
            focus = self.projectiles[0].x
        elif self.state in ("aim", "flying") and self.engaged:
            a = self.active
            mate = me if a is not me else min(self.engaged, key=lambda o: abs(o.x - me.x))
            focus = (a.x + mate.x) / 2
        else:
            focus = me.x + vw * 0.25     # you sit left of the middle: see what comes before it sees you
        goal = min(wd.w - vw, max(0.0, focus - vw / 2))
        self.cam += (goal - self.cam) * min(1.0, dt * 3)

"""Key bindings and held keys. Qt key codes as plain ints, so this stays Qt-free."""

# Key bindings use Qt key codes (plain ints, so this module stays Qt-free).
K_ESC, K_TAB, K_BACKTAB, K_RETURN, K_ENTER = 0x01000000, 0x01000001, 0x01000002, 0x01000004, 0x01000005
K_LEFT, K_UP, K_RIGHT, K_DOWN = 0x01000012, 0x01000013, 0x01000014, 0x01000015
MAX_PLAYERS = 4
KEY_ACTIONS = (("aim_left", "Aim left"), ("aim_right", "Aim right"), ("power_up", "Power up"),
               ("power_down", "Power down"), ("fire", "Fire"), ("next_weapon", "Next weapon"),
               ("prev_weapon", "Previous weapon"),
               *((f"p{n}_{d}", f"P{n} drive {d}") for n in range(1, MAX_PLAYERS + 1) for d in ("left", "right")),
               ("menu", "Options"), ("mute", "Mute"), ("new_round", "New round"),
               ("fast_forward", "Fast-forward (CPUs only)"), ("minimize", "Minimize to tray"), ("quit", "Quit"))
# P1 drives with A/D; the others need their own pair to dodge while someone else is shooting
DRIVE_KEYS = {1: "AD", 2: "JL", 3: "FH", 4: ",."}
DEFAULT_KEYS = {"aim_left": [K_LEFT], "aim_right": [K_RIGHT], "power_up": [K_UP], "power_down": [K_DOWN],
                "fire": [ord(" "), K_RETURN, K_ENTER], "next_weapon": [K_TAB], "prev_weapon": [K_BACKTAB],
                **{f"p{n}_{d}": [ord(ks[i])] for n, ks in DRIVE_KEYS.items() for i, d in enumerate(("left", "right"))},
                "menu": [ord("O")], "mute": [ord("M")], "new_round": [ord("N")],
                "fast_forward": [ord("S")], "minimize": [ord("B")], "quit": [ord("Q")]}
MAX_KEYS = 4
KEY_LIMIT = 0x01FFFFFF       # Qt.Key_unknown and above are not real keys
# Esc always opens the menu and 1-9 pick weapons; modifiers (Shift = fine/fast aim) can't be bound
RESERVED_KEYS = {K_ESC} | {ord(str(i)) for i in range(1, 10)}
MODIFIER_KEYS = {0x01000020, 0x01000021, 0x01000022, 0x01000023, 0x01000024, 0x01001103}


def clean_keys(raw):
    """Validate key bindings. An action missing from `raw` (or not a list) gets its defaults; an
    explicit empty list stays empty. Explicit keys win over defaults of other actions."""
    out, used = {}, set()
    raw = dict(raw) if isinstance(raw, dict) else {}
    for d in ("left", "right"):        # 0.1 had one drive pair
        if f"drive_{d}" in raw and f"p1_{d}" not in raw:
            raw[f"p1_{d}"] = raw[f"drive_{d}"]
    for action, _ in KEY_ACTIONS:
        vals = raw.get(action)
        if not isinstance(vals, list):
            continue
        keys = out[action] = []
        for k in vals:
            if isinstance(k, int) and not isinstance(k, bool) and 0 < k < KEY_LIMIT \
                    and k not in RESERVED_KEYS | MODIFIER_KEYS and k not in used and len(keys) < MAX_KEYS:
                keys.append(k)
                used.add(k)
    for action, _ in KEY_ACTIONS:
        if action not in out:
            out[action] = [k for k in DEFAULT_KEYS[action] if k not in used]
            used.update(out[action])
    return {a: out[a] for a, _ in KEY_ACTIONS}


def bind_key(keys, action, key):
    """Return new bindings with `key` added to `action` (and taken away from any other action)."""
    if key in RESERVED_KEYS or key in MODIFIER_KEYS or action not in keys:
        return keys
    new = {a: [k for k in ks if k != key] for a, ks in keys.items()}
    new[action] = (new[action] + [key])[-MAX_KEYS:]
    return new


class Controls:
    """Held keys. Each player's drive direction is the most recently pressed of their pair, so a key
    whose release got lost (focus change) can't block driving the other way; reset() clears all."""
    NAMES = ("left", "right", "up", "down", "fast")

    def __init__(self):
        self.reset()

    def reset(self):
        for n in self.NAMES:
            setattr(self, n, False)
        self._drive = {}

    @staticmethod
    def _split(name):
        if name in ("drive_left", "drive_right"):
            name = "p1_" + name[6:]
        if name[:1] == "p" and name[1:2].isdigit() and name[2:] in ("_left", "_right"):
            return int(name[1]), name[3:]
        return None

    def press(self, name):
        d = self._split(name)
        if d:
            held = self._drive.setdefault(d[0], [])
            if d[1] in held:
                held.remove(d[1])
            held.append(d[1])
        else:
            setattr(self, name, True)

    def release(self, name):
        d = self._split(name)
        if d:
            held = self._drive.get(d[0], [])
            if d[1] in held:
                held.remove(d[1])
        else:
            setattr(self, name, False)

    def drive_of(self, slot):
        held = self._drive.get(slot)
        if not held:
            return 0
        return -1 if held[-1] == "left" else 1

    @property
    def drive(self):
        return self.drive_of(1)

"""Qt-free sound synthesis: every effect is generated with numpy and written as a WAV file.

No samples are shipped; `build(dir)` renders all sounds once and caches them per VERSION.
"""
import wave
from pathlib import Path

import numpy as np

VERSION = 4
RATE = 44100


def _t(sec):
    return np.arange(int(sec * RATE)) / RATE


def _noise(sec, rng):
    return rng.uniform(-1, 1, int(sec * RATE))


def _band(x, lo, hi):
    """Static band-pass via FFT (lo/hi in Hz, 0 = open)."""
    f = np.fft.rfftfreq(len(x), 1 / RATE)
    spec = np.fft.rfft(x)
    gain = np.ones_like(f)
    if hi:
        gain *= 1 / (1 + (f / hi) ** 4)
    if lo:
        gain *= 1 / (1 + (lo / np.maximum(f, 1e-3)) ** 4)
    return np.fft.irfft(spec * gain, len(x))


def _sweep(f0, f1, sec, curve=1.0):
    k = np.linspace(0, 1, int(sec * RATE)) ** curve
    freq = f0 + (f1 - f0) * k
    return np.sin(2 * np.pi * np.cumsum(freq) / RATE)


def _env(n, attack, decay, sustain=0.0):
    """Attack (s) then exponential decay with time constant `decay` (s)."""
    t = np.arange(n) / RATE
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    d = np.exp(-np.maximum(0, t - attack) / decay)
    return a * (sustain + (1 - sustain) * d)


def _fit(x, n):
    out = np.zeros(n)
    out[:min(n, len(x))] = x[:n]
    return out


def _master(x, peak=0.89, drive=1.6):
    """Soft limiter: tanh saturation, then normalize so nothing clips."""
    x = np.tanh(x * drive)
    m = np.max(np.abs(x)) or 1
    return x / m * peak


def boom(size, rng):
    """Explosion; size 0..1 from mini shell to Big Bertha."""
    sec = 0.6 + 1.6 * size
    n = int(sec * RATE)
    crack = _band(_noise(sec, rng), 300, 6000) * _env(n, 0.002, 0.04 + 0.05 * size)
    body = _band(_noise(sec, rng), 0, 500 + 900 * (1 - size)) * _env(n, 0.005, 0.15 + 0.5 * size)
    sub = _sweep(90 - 30 * size, 35, sec, 0.5) * _env(n, 0.004, 0.12 + 0.35 * size)
    return _master(0.5 * crack + 1.4 * body + (0.6 + 0.8 * size) * sub, drive=1.4 + size)


def fire_triple(rng):
    sec = 0.6
    out = np.zeros(int(sec * RATE))
    for i in range(3):     # three quick pops, slightly different pitch
        at = int(i * 0.075 * RATE)
        x = fire("mini", rng) * (0.9 - 0.1 * i)
        out[at:at + len(x)] += x[:len(out) - at]
    return _master(out, peak=0.8)


def fire(kind, rng):
    sec = 0.5 if kind not in ("nuke", "heavy") else 0.9
    n = int(sec * RATE)
    pop = _band(_noise(sec, rng), 200, 3000) * _env(n, 0.001, 0.03)
    thump = _sweep(160 if kind != "heavy" else 110, 40, sec, 0.4) * _env(n, 0.002, 0.08 if kind not in ("nuke", "heavy") else 0.2)
    hiss = _band(_noise(sec, rng), 2000, 9000) * _env(n, 0.01, 0.12) * 0.3
    gain = {"mini": 0.6, "quake": 1.1, "nuke": 1.3, "heavy": 1.3}.get(kind, 0.9)
    return _master((pop + thump + hiss) * gain) * (0.7 if kind == "mini" else 1)


def laser(rng):
    """Short falling zap with a crackling tail; mid-range on purpose, no long high whine."""
    sec = 0.55
    n = int(sec * RATE)
    zap = _sweep(1500, 160, sec, 0.35)
    buzz = np.sign(_sweep(220, 70, sec, 0.6)) * 0.25
    crackle = _band(_noise(sec, rng), 800, 4000) * (rng.uniform(0, 1, n) > 0.97) * 1.5
    return _master((zap * 0.8 + buzz + crackle) * _env(n, 0.003, 0.14) * 0.7) * 0.75


def _loop(x, sec=0.05):
    """Crossfade the tail into the head so the sound loops without a click."""
    fade = int(sec * RATE)
    x = x.copy()
    x[:fade] = x[:fade] * np.linspace(0, 1, fade) + x[-fade:] * np.linspace(1, 0, fade)
    return x[:-fade]


def flight(kind, rng):
    """Seamless 2 s loop of the air a shell pushes, no tones: lighter shells sound higher and
    thinner, heavy ones rumble. Kept below ~1.4 kHz so nothing whines."""
    sec = 2.0
    t = _t(sec)
    lo, hi, gain, wobble = {"mini": (450, 1000, 0.22, 0.0), "shell": (250, 900, 0.32, 0.0),
                            "triple": (350, 1100, 0.3, 0.0), "heavy": (70, 380, 0.45, 0.0),
                            "quake": (50, 260, 0.45, 6.0), "nuke": (35, 200, 0.5, 0.0)}[kind]
    air = _band(_noise(sec, rng), lo, hi) * (0.75 + 0.25 * np.sin(2 * np.pi * 1.0 * t))
    if wobble:
        air *= 0.6 + 0.4 * np.sin(2 * np.pi * wobble * t)
    if kind == "nuke":       # low drone under the rush
        air += 0.5 * np.sin(2 * np.pi * 55 * t) * (0.8 + 0.2 * np.sin(2 * np.pi * 0.5 * t))
    return _master(_loop(air), peak=gain)


def engine(rng):
    sec = 1.0
    t = _t(sec)
    base = 46
    saw = 2 * ((base * t) % 1) - 1
    rumble = _band(_noise(sec, rng), 30, 220)
    x = 0.6 * saw * (0.7 + 0.3 * np.sin(2 * np.pi * 8 * t)) + 0.8 * rumble
    return _master(_loop(_band(x, 25, 700), 0.1), peak=0.4)


def quake(size, rng):
    sec = 2.2 + 2.5 * size
    n = int(sec * RATE)
    t = _t(sec)
    rumble = _band(_noise(sec, rng), 20, 140) * (0.7 + 0.3 * np.sin(2 * np.pi * 3 * t))
    crackles = np.zeros(n)
    for _ in range(int(14 + 30 * size)):
        at = rng.integers(0, int(n * 0.7))
        ln = int(RATE * rng.uniform(0.05, 0.2))
        seg = _band(rng.uniform(-1, 1, ln), 80, 1200) * np.exp(-np.arange(ln) / (ln / 4))
        crackles[at:at + ln] += seg[:n - at] * rng.uniform(0.3, 0.9)
    env = np.clip(t / 0.35, 0, 1) * np.exp(-np.maximum(0, t - sec * 0.35) / (sec * 0.3))
    return _master((1.6 * rumble + 0.5 * crackles) * env, drive=1.8)


def thud(rng):
    sec = 0.45
    n = int(sec * RATE)
    x = _sweep(110, 40, sec, 0.5) * _env(n, 0.002, 0.07) + 0.6 * _band(_noise(sec, rng), 0, 400) * _env(n, 0.001, 0.05)
    return _master(x, peak=0.8)


def wreck(rng):
    sec = 2.0
    n = int(sec * RATE)
    x = boom(0.8, rng)
    clank = np.zeros(n)
    t = _t(sec)
    for f, d in ((523, 0.25), (787, 0.18), (1240, 0.12)):
        clank += np.sin(2 * np.pi * f * t) * np.exp(-t / d)
    return _master(_fit(x, n) + 0.25 * clank, peak=0.9)


def click(rng):
    sec = 0.05
    n = int(sec * RATE)
    return _master(np.sin(2 * np.pi * 1800 * _t(sec)) * _env(n, 0.0005, 0.008), peak=0.4)


def jingle(win, rng):
    notes = (523, 659, 784, 1047) if win else (392, 349, 311, 233)
    out = []
    for i, f in enumerate(notes):
        sec = 0.14 if i < 3 else 0.5
        t = _t(sec)
        sq = np.sign(np.sin(2 * np.pi * f * t)) * 0.5 + np.sin(2 * np.pi * f * t) * 0.5
        out.append(sq * _env(len(t), 0.005, sec * 0.5))
    return _master(_band(np.concatenate(out), 0, 4000), peak=0.5)


def nuke(rng):
    """Timed to the visuals: crack with the flash (0 s), indrawn breath while the cloud
    builds (0.15-1.4 s), sub-bass thunder with the quake (1.4-1.9 s onset) that rolls on
    for a long time. Peaks are soft-limited, not clipped."""
    sec = 9.0
    n = int(sec * RATE)
    t = _t(sec)
    out = np.zeros(n)
    # 1) the crack
    c = int(0.25 * RATE)
    out[:c] += 1.6 * _band(rng.uniform(-1, 1, c), 150, 9000) * _env(c, 0.001, 0.05)
    out[:c] += 1.2 * _sweep(140, 45, 0.25, 0.4) * _env(c, 0.001, 0.08)
    # 2) suck-in: rising filtered noise swell, cut right before the blast
    s0, s1 = int(0.15 * RATE), int(1.4 * RATE)
    k = np.linspace(0, 1, s1 - s0)
    swell = _band(rng.uniform(-1, 1, s1 - s0), 60, 900) * (k ** 2.5) * 0.9
    swell += 0.35 * _sweep(30, 55, (s1 - s0) / RATE, 2.0) * k ** 2
    out[s0:s1] += swell
    # 3) the thunder
    b = int(1.4 * RATE)
    m = n - b
    tb = np.arange(m) / RATE
    onset = np.clip(tb / 0.5, 0, 1) ** 2                       # fast progressive onset
    tail = np.where(tb < 0.5, 1.0, np.exp(-(tb - 0.5) / 2.2))  # long slow decay
    sub = _sweep(58, 24, m / RATE, 0.35)
    low = _band(rng.uniform(-1, 1, m), 15, 160)
    mid = _band(rng.uniform(-1, 1, m), 120, 1500) * np.exp(-tb / 0.9)
    roll = 0.75 + 0.25 * np.sin(2 * np.pi * 1.7 * tb + 2 * np.sin(2 * np.pi * 0.4 * tb))
    thunder = (2.4 * sub + 2.6 * low * roll + 0.9 * mid) * onset * tail
    for _ in range(40):                                        # debris crackling in the roll
        at = rng.integers(int(0.3 * RATE), int(m * 0.6))
        ln = int(RATE * rng.uniform(0.04, 0.25))
        seg = _band(rng.uniform(-1, 1, ln), 60, 900) * np.exp(-np.arange(ln) / (ln / 5))
        thunder[at:at + ln] += seg[:m - at] * rng.uniform(0.2, 0.7) * tail[at]
    out[b:] += thunder
    return _master(out, peak=0.97, drive=1.3)


def alarm(rng):
    """Two-tone warning as the nuke is armed."""
    out = []
    for f in (880, 660, 880, 660):
        t = _t(0.12)
        out.append((np.sign(np.sin(2 * np.pi * f * t)) * 0.4 + np.sin(2 * np.pi * f * t) * 0.6)
                   * _env(len(t), 0.004, 0.1, 0.6))
    return _master(_band(np.concatenate(out), 0, 3500), peak=0.45)


def shield(rng):
    """Interceptors coming online: a rising hum."""
    sec = 0.5
    n = int(sec * RATE)
    return _master((_sweep(220, 660, sec, 1.5) + 0.3 * _sweep(440, 1320, sec, 1.5)) * _env(n, 0.05, 0.3), peak=0.4)


def intercept(rng):
    """Interceptor launch hiss and a sharp crack in the air."""
    sec = 0.4
    n = int(sec * RATE)
    hiss = _band(_noise(sec, rng), 1500, 7000) * _env(n, 0.005, 0.08) * 0.5
    crack = _fit(boom(0.08, rng), n)
    return _master(hiss + crack, peak=0.7)


SOUNDS = {
    "arm": alarm,
    "shield": shield,
    "intercept": intercept,
    "fire_mini": lambda r: fire("mini", r),
    "fire_shell": lambda r: fire("shell", r),
    "fire_quake": lambda r: fire("quake", r),
    "fire_triple": fire_triple,
    "fire_heavy": lambda r: fire("heavy", r),
    "fire_nuke": lambda r: fire("nuke", r),
    "fire_laser": laser,
    "boom_mini": lambda r: boom(0.02, r),
    "boom_s": lambda r: boom(0.15, r),
    "boom_m": lambda r: boom(0.5, r),
    "boom_l": lambda r: boom(0.95, r),
    "quake_s": lambda r: quake(0.2, r),
    "quake_l": lambda r: quake(0.9, r),
    "nuke": nuke,
    "fly_mini": lambda r: flight("mini", r),
    "fly_shell": lambda r: flight("shell", r),
    "fly_triple": lambda r: flight("triple", r),
    "fly_heavy": lambda r: flight("heavy", r),
    "fly_quake": lambda r: flight("quake", r),
    "fly_nuke": lambda r: flight("nuke", r),
    "engine": engine,
    "thud": thud,
    "wreck": wreck,
    "click": click,
    "win": lambda r: jingle(True, r),
    "lose": lambda r: jingle(False, r),
}


def write_wav(path, x):
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())


def build(directory):
    """Render all sounds into directory/v<VERSION>/ (once) and return {name: path}."""
    d = Path(directory) / f"v{VERSION}"
    d.mkdir(parents=True, exist_ok=True)
    paths = {}
    for i, (name, make) in enumerate(SOUNDS.items()):
        p = d / f"{name}.wav"
        if not p.exists():
            tmp = p.with_suffix(".tmp")
            write_wav(tmp, make(np.random.default_rng(1000 + i)))
            tmp.replace(p)
        paths[name] = p
    return paths

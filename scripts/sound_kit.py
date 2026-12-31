"""Builds game sounds from layers: UI, coins, rewards, rare pulls, hits, steps, magic, creatures, ambience.

    python sound_kit.py --list                                  all sounds by pack
    python sound_kit.py ui coins rewards --key D --out sounds   whole packs, tuned to one key
    python sound_kit.py coin hit step_grass --n 6               single sounds, six variations each
    python sound_kit.py my_sounds.py --out sounds               your own recipes (see the end of this text)

Writes WAV and, with ffmpeg, OGG at the right loudness for each job, and sounds.json for the game and for sound_check.py.
Run sound_check.py on the folder afterwards. Needs numpy and scipy.

Your own recipe, using the same blocks:

    from sound_kit import *

    @sound("crystal_hit", "hit", n=4)
    def crystal_hit(s):
        f = s.note(2, 5) * s.wobble(0.5)
        return room(layers(
            (0, 0.5, click(s, 3, 2500, 9000)),             # what touches
            (0, 1.0, ring(s, f, "glass", 0.6)),            # what it is made of
            (0, 0.4, drop(260, 110, 0.12)),                # how heavy it is
            (0.03, 0.2, sparkle(s, 5, 0.3))), 0.8, 0.12)   # what is special about it
"""
import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys

import numpy as np
from scipy import ndimage, signal

from sound_check import JOBS, SR, loudness, phone, store, true_peak

BOOK = {}  # name: (job, number of variations, function, pack)
PACK = ["own"]
KEYS = {n: i for i, n in enumerate(["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"])}


def sound(name, job, n=1):
    def keep(f):
        BOOK[name] = (job, n, f, PACK[0])
        return f
    return keep


class Session:
    """What a recipe gets: chance (r), the key of the game and the number of the variation (i)."""

    def __init__(self, key="C", seed=0, i=0, name=""):
        self.r = np.random.default_rng([seed, i, *name.encode()])
        self.key, self.i = key, i

    def note(self, step, octave=5):
        """Step of the major pentatonic scale in Hz. Everything built from these steps fits together."""
        up, step = divmod(int(step), 5)
        home = (KEYS[self.key] + 6) % 12 - 6  # G is below C, so that no key ends up shrill
        return 440 * 2 ** ((home + (0, 2, 4, 7, 9)[step] - 9) / 12 + octave + up - 4)

    def wobble(self, semitones=0.6):
        return 2 ** (self.r.uniform(-semitones, semitones) / 12)

    def between(self, a, b):
        return self.r.uniform(a, b)


# blocks -----------------------------------------------------------------------------------------------------------
def span(seconds):
    return np.arange(max(int(seconds * SR), 1)) / SR


def fall(seconds, silent=None, attack=0.001):
    """Rises in `attack` seconds, then dies away like real things do; `silent` is the time until -60 dB."""
    t = span(seconds)
    a = max(attack, 0.0003)
    return np.where(t < a, 0.5 - 0.5 * np.cos(np.pi * np.minimum(t / a, 1)), np.exp(-6.91 * np.maximum(t - a, 0) / (silent or seconds)))


def swell(seconds, top=0.6, sharp=2.0):
    """Up and down again, for whooshes. `top` is where the loudest point lies (0 to 1)."""
    t = span(seconds) / seconds
    return np.where(t < top, (t / top) ** sharp, np.maximum((1 - t) / (1 - top), 0) ** (sharp * 0.8))


def glide(a, b, seconds, fast=None):
    """Pitch from a to b: exponential with `fast` as time constant, or even over the whole time."""
    t = span(seconds)
    return b + (a - b) * np.exp(-t / fast) if fast else a * (b / a) ** (t / seconds)


def tone(freq, seconds=None, shape="sine", phase=0.0):
    """Sine, tri, saw or square without the harsh mirror tones that naive waves have."""
    f = np.asarray(freq, float) if np.ndim(freq) else np.full(len(span(seconds)), float(freq))
    d = np.clip(f / SR, 1e-7, 0.45)
    p = (np.cumsum(d) + phase) % 1

    def edge(p):
        return np.where(p < d, -((p / d - 1) ** 2), 0) + np.where(p > 1 - d, ((p - 1) / d + 1) ** 2, 0)
    if shape == "sine":
        return np.sin(2 * np.pi * p)
    if shape == "tri":
        return 1 - 4 * np.abs(p - 0.5)
    if shape == "saw":
        return 2 * p - 1 - edge(p)
    q = (p + 0.5) % 1
    return (2 * p - 1 - edge(p)) - (2 * q - 1 - edge(q))


def noise(s, seconds, colour="white"):
    n = len(span(seconds))
    if colour == "white":
        return s.r.standard_normal(n) * 0.33
    f = np.fft.rfftfreq(n, 1 / SR)
    tilt = np.maximum(f, 20) ** (-0.5 if colour == "pink" else -1.0) * (f > 15)
    x = np.fft.irfft(np.fft.rfft(s.r.standard_normal(n)) * tilt, n)
    return x / max(x.std(), 1e-9) * 0.33


def low(x, f, order=2):
    return signal.sosfilt(signal.butter(order, min(f, SR * 0.45), fs=SR, output="sos"), x, axis=0)


def high(x, f, order=2):
    return signal.sosfilt(signal.butter(order, f, "highpass", fs=SR, output="sos"), x, axis=0)


def band(x, a, b, order=2):
    return signal.sosfilt(signal.butter(order, [a, min(b, SR * 0.45)], "bandpass", fs=SR, output="sos"), x, axis=0)


def bell_eq(x, f, db, q=1.0):
    """Lifts or cuts around f, for example bell_eq(x, 3200, -4) against shrillness."""
    a, w = 10 ** (db / 40), 2 * np.pi * f / SR
    k = np.sin(w) / (2 * q)
    return signal.lfilter([1 + k * a, -2 * np.cos(w), 1 - k * a], [1 + k / a, -2 * np.cos(w), 1 - k / a], x, axis=0)


def sweep(x, cutoff, q=0.8, kind="low"):
    """Filter whose cutoff moves, `cutoff` is a curve from glide(). kind: low, band, high."""
    g = np.tan(np.pi * np.clip(np.broadcast_to(cutoff, x.shape), 20, SR * 0.45) / SR)
    k = 1 / q
    a1 = 1 / (1 + g * (g + k))
    a2 = g * a1
    out, u, v = [0.0] * len(x), 0.0, 0.0
    for i, (x0, b1, b2, b3) in enumerate(zip(x.tolist(), a1.tolist(), a2.tolist(), (g * a2).tolist())):
        w = x0 - v
        m = b1 * u + b2 * w
        n = v + b2 * u + b3 * w
        u, v = 2 * m - u, 2 * n - v
        out[i] = n if kind == "low" else m * k if kind == "band" else x0 - k * m - n
    return np.array(out)


def drive(x, amount=2.0):
    """Warm distortion. Gives deep sounds the overtones that make them audible on phones."""
    y = np.tanh(signal.resample_poly(x, 4, 1, axis=0) * amount) / np.tanh(amount)
    return signal.resample_poly(y, 1, 4, axis=0)[:len(x)]


def layers(*parts):
    """Adds (start in seconds, volume, sound). Mono and stereo can be mixed."""
    wide = any(np.ndim(x) > 1 for _, _, x in parts)
    n = max(int(at * SR) + len(x) for at, _, x in parts)
    out = np.zeros((n, 2) if wide else n)
    for at, gain, x in parts:
        a = int(at * SR)
        out[a:a + len(x)] += gain * (x[:, None] if wide and x.ndim == 1 else x)
    return out


def click(s, ms=3, a=1500, b=8000):
    """The first contact. Without it a sound feels late and weak."""
    x = band(s.r.standard_normal(int(0.03 * SR) + 200), a, b, 1)[200:]
    x = x * fall(0.03, ms / 1000 * 2.2, 0.0004)[:len(x)]
    return x / np.abs(x).max()


def drop(start, end, seconds, fast=None, shape="sine"):
    """Weight: a deep tone that falls in pitch."""
    return tone(glide(start, end, seconds * 1.1, fast or seconds * 0.18), shape=shape) * fall(seconds * 1.1, seconds, 0.0015)


def thump(start, end, seconds, hard=2.0, knock=0.9):
    """Weight that also arrives on a phone: drop() with distortion plus a short knock at 300-700 Hz, where small speakers begin."""
    return layers((0, 0.6, drive(drop(start, end, seconds, seconds * 0.15), hard)), (0, knock, drop(start * 3.4, max(end * 4.5, 260), min(seconds * 0.5, 0.12), 0.012)))


# partials, their volume, ringing time compared with the base, how much faster high ones die, pairs that beat
MATERIAL = {
    "wood": ([1, 2.57, 4.95, 7.8], [1, 0.45, 0.22, 0.1], 0.16, 0.8, 0),
    "marimba": ([1, 3.98, 9.9], [1, 0.28, 0.09], 0.5, 1.1, 0),
    "stone": ([1, 1.62, 2.41, 3.7, 5.2], [1, 0.7, 0.5, 0.3, 0.2], 0.09, 0.5, 0),
    "plastic": ([1, 1.9, 3.1, 4.4], [1, 0.4, 0.2, 0.1], 0.08, 0.6, 0),
    "glass": ([1, 2.32, 4.25, 6.63], [1, 0.6, 0.35, 0.2], 0.55, 0.5, 0.001),
    "coin": ([1, 1.73, 2.33, 3.91, 4.8], [1, 0.55, 0.45, 0.25, 0.12], 0.45, 0.35, 0.0018),
    "metal": ([1, 2.756, 5.404, 1.48, 3.9, 7.2], [1, 0.7, 0.45, 0.6, 0.4, 0.25], 1.1, 0.45, 0.0025),
    "bell": ([0.5, 1, 1.2, 1.5, 2, 2.67, 3.01, 4.1], [0.35, 1, 0.5, 0.35, 0.6, 0.25, 0.2, 0.12], 1.8, 0.7, 0.0008),
}


def ring(s, freq, material="wood", seconds=0.0, bright=1.0):
    """Something struck: `freq` is its lowest tone, `material` decides how it rings, `bright` how hard it was hit."""
    ratios, gains, base, damp, beat = MATERIAL[material]
    long = seconds or base
    t = span(long * 1.05)
    out = np.zeros(len(t))
    for k, (ratio, gain) in enumerate(zip(ratios, gains)):
        f = freq * ratio * (1 if k == 0 or material in ("bell", "marimba") else 1 + s.r.normal(0, 0.004))
        if f > 17000:
            continue
        level = gain * (bright ** k) * s.r.uniform(0.8, 1.2)
        decay = np.exp(-6.91 * t / (long / max(ratio, 1) ** damp))
        for side in ((-1, 1) if beat else (0,)):
            out += level / (2 if beat else 1) * np.sin(2 * np.pi * f * (1 + side * beat) * t + s.r.uniform(0, 0.6)) * decay
    out[:24] *= np.linspace(0, 1, 24)
    return out / np.sum(gains)


def fm(freq, ratio, index, seconds, silent=None):
    """Bell, glass and electric tones: one sine bends another. `index` 1-6, dies away first."""
    t = span(seconds)
    e = fall(seconds, silent)
    return np.sin(2 * np.pi * freq * t + index * e ** 1.5 * np.sin(2 * np.pi * freq * ratio * t)) * e


def pluck(s, freq, seconds=0.8, soft=0.5):
    """String or harp."""
    n = max(int(SR / freq), 2)
    x = np.zeros(int(seconds * SR))
    x[:n] = low(s.r.uniform(-1, 1, n), 9000 - 7000 * soft)
    a = np.zeros(n + 2)
    a[0], a[n], a[n + 1] = 1, -0.498, -0.498
    y = signal.lfilter([1], a, x)
    return y / max(np.abs(y).max(), 1e-9) * fall(seconds, seconds * 1.2)


VOWEL = {"a": (800, 1200, 2700), "e": (500, 1800, 2600), "i": (300, 2300, 3000), "o": (500, 900, 2500), "u": (300, 800, 2300)}


def voice(s, pitch, vowels="ao", size=1.0, breath=0.05, rough=0.0):
    """Creature voice. `pitch` is a curve from glide(), `vowels` the way of the mouth, `size` below 1 for small animals."""
    n = len(pitch)
    shake = low(s.r.standard_normal(n), 30) * (0.4 + rough * 6) + np.sin(2 * np.pi * 5.5 * np.arange(n) / SR) * 0.012
    source = tone(pitch * (1 + np.clip(shake * 0.4, -0.3, 0.3)), shape="saw") * 0.6 + s.r.standard_normal(n) * (breath + rough * 0.15)
    if rough:
        source = source * (1 - rough * 0.6 * (tone(pitch * 0.5) > 0))
    at = np.linspace(0, len(vowels) - 1, n) if len(vowels) > 1 else np.zeros(n)
    out = low(source, 500) * 0.12
    for k, gain in enumerate((1.0, 0.7, 0.3)):
        curve = np.interp(at, np.arange(len(vowels)), [VOWEL[v][k] for v in vowels]) / size
        out += gain * sweep(source, curve, 7 - k, "band")
    return out


def bubble(s, freq, seconds=0.05, rise=0.5):
    """Water drop or pop: a sine that rises while it dies."""
    return tone(freq * (1 + rise * span(seconds * 1.2) / seconds)) * fall(seconds * 1.2, seconds, 0.002)


def grains(s, seconds, count, make, spread=1.0, wrap=False):
    """Many small events: `make(k)` gives (sound, volume), `spread` above 1 puts more of them at the start."""
    n = int(seconds * SR)
    out = np.zeros((n, 2) if wrap else n + SR)
    for k in range(count):
        x, gain = make(k)
        a = int(s.r.random() ** spread * (n - 1))
        if wrap:
            side = s.r.uniform(0.2, 0.8)
            index = (a + np.arange(len(x))) % n
            np.add.at(out, index, x[:, None] * gain * np.array([np.sqrt(1 - side), np.sqrt(side)]))
        else:
            out[a:a + len(x)] += (x * gain)[:len(out) - a]
    return out


def sparkle(s, count=12, seconds=0.6, octave=7):
    """Tiny bells of the scale in random order: magic, value, rarity."""
    return grains(s, seconds, count, lambda k: (fm(s.note(s.r.integers(0, 8), octave), 3.5, 0.8, 0.35), s.between(0.2, 0.7)), 1.3)


def whoosh(s, seconds=0.25, start=500, mid=1800, end=600, top=0.55, air=0.3):
    """Air that something fast pushes away. Start it 50-100 ms before the hit."""
    t = span(seconds) / seconds
    curve = np.interp(t, [0, top, 1], [start, mid, end])
    x = noise(s, seconds, "pink")
    body = sweep(x, curve, 1.4, "band") + 0.5 * sweep(x, curve * 0.45, 1.0, "band")
    return (body + air * high(noise(s, seconds), 5000)) * swell(seconds, top, 2.2)


def riser(s, seconds=1.2, octaves=2.0, note=None):
    """Tension before something big. Leave 0.15-0.3 s of near silence after it."""
    t = span(seconds) / seconds
    f = note or s.note(0, 4)
    up = f * 2 ** (octaves * t ** 1.6)
    saws = sum(tone(up * d, shape="saw", phase=s.r.random()) for d in (0.995, 1.004, 1.5)) / 3
    x = 0.5 * sweep(saws, 300 + 6000 * t ** 2, 0.9) + sweep(noise(s, seconds), 400 * 22 ** t, 1.6, "band") * 1.3
    beat = 0.72 + 0.28 * np.sin(2 * np.pi * np.cumsum(4 + 20 * t ** 2) / SR)
    x = x * beat * (0.06 + t ** 2.2)
    x[-240:] *= np.linspace(1, 0, 240)
    return x


def pad(s, steps, seconds, octave=4, bright=2500, attack=0.05, silent=None):
    """Warm chord from detuned saws, filter opens and closes."""
    n = len(span(seconds))
    x = np.zeros((n, 2))
    for step in steps:
        for side, d in ((0, 0.996), (1, 1.004), (0, 1.002), (1, 0.998)):
            x[:, side] += tone(s.note(step, octave) * d, seconds, "saw", s.r.random())
    curve = 250 + bright * fall(seconds, seconds * 1.4, attack * 1.5)
    x = np.stack([sweep(x[:, c], curve, 0.8) for c in (0, 1)], 1) / (2.2 * len(steps) ** 0.7)
    return x * fall(seconds, silent or seconds, attack)[:, None]


def chime(s, freq, seconds=0.9, hard=0.5):
    """The clean, expensive reward tone: marimba for the hit, bell for the tail, sine for the warmth."""
    x = layers((0, 0.10 + 0.15 * hard, click(s, 2, 2500, 8000)), (0, 0.8, ring(s, freq, "marimba", min(seconds, 0.5))),
               (0, 0.32, fm(freq, 2.0, 1.6 * hard, seconds)), (0, 0.16, fm(freq * 2, 1.4, 1.0, seconds * 0.6)), (0, 0.35, tone(freq / 2, seconds) * fall(seconds, seconds * 0.5, 0.003)))
    return x


def room(x, size=0.6, wet=0.15, dark=0.6, wide=1.0):
    """Puts a dry sound into a space and makes it stereo. size = seconds until silence, wet 0.05-0.4."""
    x = x if x.ndim > 1 else np.stack([x, x], 1)
    r = np.random.default_rng(int(size * 1000))
    n = int(size * SR * 1.1)
    t = np.arange(n) / SR
    tail = np.zeros((n, 2))
    for a, b, share in ((120, 700, 1.0), (700, 3000, 1 - 0.3 * dark), (3000, 11000, 1 - 0.65 * dark)):
        tail += band(r.standard_normal((n, 2)), a, b, 1) * np.exp(-6.91 * t / (size * share))[:, None]
    tail *= np.minimum(t / 0.012, 1)[:, None] ** 2
    for k in range(6):  # first echoes from the walls
        at = int((0.006 + 0.05 * size * r.random()) * SR)
        if at < n:
            tail[at, k % 2] += r.choice([-1, 1]) * 6 * 0.75 ** k
    tail /= np.sqrt((tail ** 2).sum(0))
    m = tail.mean(1, keepdims=True)
    tail = m + (tail - m) * wide
    wetter = signal.fftconvolve(np.vstack([x, np.zeros((n, 2))]), tail, axes=0)[:len(x) + n]
    out = wet * wetter * 2.0
    out[:len(x)] += x
    return out


# loops without a seam: everything here is a circle, the end already fits the start -----------------------------------
def bed(s, seconds, shape):
    """Endless stereo noise. `shape` is a list of (frequency, volume in dB), joined on a log scale."""
    n = int(seconds * SR)
    f = np.maximum(np.fft.rfftfreq(n, 1 / SR), 1)
    gain = 10 ** (np.interp(np.log(f), np.log([p[0] for p in shape]), [p[1] for p in shape], left=-90, right=-90) / 20) / np.sqrt(f)
    x = np.stack([np.fft.irfft(np.fft.rfft(s.r.standard_normal(n)) * gain, n) for _ in (0, 1)], 1)
    x[:, 1] = x[:, 0] * 0.45 + x[:, 1] * 0.89
    return x / x.std() * 0.2


def drift(s, seconds, slow=4.0, a=0.0, b=1.0):
    """Slow random curve from a to b that also ends where it starts."""
    n = int(seconds * SR)
    m = max(int(seconds / slow), 1)
    t = np.arange(n) / n
    x = sum(s.r.normal() / k ** 0.5 * np.sin(2 * np.pi * (k * t + s.r.random())) for k in range(1, m + 1))
    return a + (b - a) * (x - x.min()) / max(np.ptp(x), 1e-9)


def ring_room(x, size=2.5, wet=0.3):
    """room() for loops."""
    y = room(x, size, wet)
    out = y[:len(x)].copy()
    rest = y[len(x):]
    for i in range(0, len(rest), len(x)):
        out[:len(rest[i:i + len(x)])] += rest[i:i + len(x)]
    return out


def close_loop(x, fade=0.15):
    """For loops that were not built as a circle: cross-fades the end into the start."""
    n = int(fade * SR)
    t = np.linspace(0, np.pi / 2, n)
    t = t[:, None] if x.ndim > 1 else t
    out = x[:-n].copy()
    out[:n] = out[:n] * np.sin(t) + x[-n:] * np.cos(t)
    return out


# finishing --------------------------------------------------------------------------------------------------------
def limit(x, top):
    """Holds peaks under `top` dB without cutting them off."""
    ceiling = 10 ** (top / 20)
    peaks = np.abs(signal.resample_poly(x, 4, 1, axis=0)).max(1)
    peaks = peaks[:len(peaks) // 4 * 4].reshape(-1, 4).max(1)[:len(x)]
    peaks = np.pad(peaks, (0, len(x) - len(peaks)))
    need = np.minimum(1, ceiling / np.maximum(peaks, 1e-9))
    need = ndimage.uniform_filter1d(ndimage.minimum_filter1d(need, 145), 97)
    return x * need[:, None]


def lighten(x, loop):
    """Lowers the bass just until the sound survives a phone speaker (it may lose 6 dB there). Returns how much."""
    f = np.fft.rfftfreq(len(x), 1 / SR)[:, None]
    for db in range(0, 13):
        g = 10 ** (-db / 20)
        w = (f / 230) ** 2
        y = np.fft.irfft(np.fft.rfft(x, axis=0) * (g + w) / (1 + w), len(x), axis=0) if db else x
        if loudness(y, loop) - loudness(phone(y), loop) <= 6:
            break
    return y, db


CUT = {}  # name of the sound: how much bass lighten() had to take away. Above 6 the recipe itself lacks middle


def finish(x, job, loop=False, name=""):
    x = np.atleast_2d(np.asarray(x, float).T).T
    want, top = JOBS[job][:2]
    top = min(top, -1) - 0.8  # OGG adds a little to sharp peaks
    if not loop:
        x = high(np.vstack([x, np.zeros((200, x.shape[1]))]), 28)
        level = np.abs(x).max(1)
        loud = np.nonzero(level > level.max() * 10 ** (-36 / 20))[0]
        last = np.nonzero(level > level.max() * 10 ** (-52 / 20))[0][-1]
        start = 0 if job == "riser" else max(loud[0] - 24, 0)
        x, CUT[name] = lighten(x[start:last + 1], False)
        n = min(48, len(x) // 8)
        x[:n] *= np.linspace(0, 1, n)[:, None]
        n = min(int((0.004 if job == "riser" else 0.03) * SR), len(x) // 3)
        x[-n:] *= np.cos(np.linspace(0, np.pi / 2, n))[:, None] ** 2
    else:
        x, CUT[name] = lighten(x, True)
    x = x * 10 ** ((want - loudness(x, loop)) / 20)
    for _ in range(3):
        if loop:  # one gain for everything, or the seam would come back
            x = x * 10 ** (-max(true_peak(x) - top, 0) / 20)
            break
        x = limit(x, top)
        x = x * 10 ** (min(want - loudness(x), 3) / 20)
    if not loop:
        x = limit(x, top)
        x = x * 10 ** (-max(true_peak(x) - top, 0) / 20)
    return x


# == ui ============================================================================================================
PACK[0] = "ui"


@sound("ui_click", "ui", 3)
def _(s):
    k = s.wobble(0.4)
    return layers((0, 1.0, click(s, 3, 2200, 9000)), (0, 0.8, drop(1900 * k, 1250 * k, 0.04, 0.006)), (0, 0.5, ring(s, 2900 * k, "plastic", 0.03)), (0, 0.45, drop(420, 260, 0.04)))


@sound("ui_hover", "hover", 3)
def _(s):
    f = 1500 * s.wobble(0.5)
    return layers((0, 0.35, click(s, 2, 1500, 6000)), (0, 1, tone(f, 0.04) * fall(0.04, 0.035, 0.002)), (0, 0.3, tone(f / 2, 0.05) * fall(0.05, 0.05, 0.003)))


@sound("ui_toggle", "ui", 2)
def _(s):
    k = s.wobble(0.3)
    return layers((0, 0.7, click(s, 2, 2000, 8000)), (0, 0.8, ring(s, 1150 * k, "plastic", 0.05)), (0.045, 0.8, click(s, 2, 2500, 9000)), (0.045, 1, ring(s, 1720 * k, "plastic", 0.06)))


@sound("ui_type", "hover", 5)
def _(s):
    return layers((0, 0.9, click(s, 1.5, 2000, 8000)), (0, 0.9, ring(s, 1500 * s.wobble(2), "plastic", 0.03)))


@sound("ui_count", "hover", 1)
def _(s):
    return layers((0, 0.7, click(s, 1.5, 2500, 8000)), (0, 1, ring(s, s.note(3, 6), "marimba", 0.07)))


@sound("ui_confirm", "ui")
def _(s):
    return room(layers((0, 0.8, chime(s, s.note(3, 5), 0.2)), (0.075, 1, chime(s, s.note(5, 5), 0.36))), 0.35, 0.10)


@sound("ui_deny", "ui")
def _(s):
    def thud(f):
        return layers((0, 0.3, click(s, 3, 700, 2500)), (0, 1, low(tone(glide(f * 1.06, f, 0.13), shape="square"), 1300) * fall(0.13, 0.22, 0.003)), (0, 0.6, drop(f * 1.2, f * 0.7, 0.1)))
    return layers((0, 0.9, thud(s.note(0, 3) * 2 ** (3 / 12))), (0.1, 1, thud(s.note(0, 3))))


@sound("ui_open", "ui")
def _(s):
    return room(layers((0, 1.0, click(s, 4, 1200, 6000)), (0, 0.7, ring(s, s.note(0, 5), "marimba", 0.1)), (0, 0.6, whoosh(s, 0.17, 500, 2600, 3200, 0.75, 0.25)), (0.02, 0.35, tone(glide(s.note(0, 4), s.note(3, 4), 0.14)) * swell(0.14, 0.7)), (0.12, 0.6, ring(s, s.note(3, 5), "marimba", 0.2))), 0.3, 0.08)


@sound("ui_close", "ui")
def _(s):
    return room(layers((0, 0.35, ring(s, s.note(3, 5), "marimba", 0.12)), (0, 0.9, whoosh(s, 0.17, 3000, 1500, 400, 0.25, 0.2)), (0.01, 0.4, tone(glide(s.note(3, 4), s.note(0, 4), 0.14)) * swell(0.14, 0.25)), (0.12, 0.5, drop(260, 140, 0.06))), 0.3, 0.06)


# == coins =========================================================================================================
PACK[0] = "coins"


def clink(s, f, seconds=0.4):
    return layers((0, 0.35, click(s, 1.5, 3000, 9000)), (0, 1, ring(s, f, "coin", seconds, 0.85)), (0, 0.35, ring(s, f / 2, "plastic", 0.05)))


@sound("coin", "coin", 5)
def _(s):
    k = s.wobble(0.25)
    two = layers((0, 0.7, clink(s, s.note(3, 6) * k, 0.2)), (s.between(0.05, 0.065), 1, clink(s, s.note(5, 6) * k, 0.4)))
    return room(bell_eq(two, 3300, -5, 0.8), 0.3, 0.07)


@sound("coin_burst", "coin", 3)
def _(s):
    rain = grains(s, 0.5, 14, lambda k: (clink(s, s.note(s.r.integers(0, 7), 6) * s.wobble(0.2), 0.25), s.between(0.3, 0.8)), 1.7)
    return room(layers((0, 0.9, drop(300, 140, 0.1)), (0, 0.8, rain)), 0.4, 0.1)


@sound("gem", "coin", 3)
def _(s):
    top = [(0.035 * k, 0.7 + 0.15 * k, layers((0, 0.6, ring(s, s.note(k * 2 + s.i, 6), "glass", 0.4)), (0, 0.5, fm(s.note(k * 2 + s.i, 6), 1.41, 1.2, 0.45)))) for k in range(3)]
    return room(layers((0, 0.25, click(s, 2, 3000, 9000)), *top, (0, 0.5, tone(s.note(0, 5), 0.2) * fall(0.2)), (0.08, 0.25, sparkle(s, 6, 0.25))), 0.7, 0.16)


@sound("pickup", "coin", 4)
def _(s):
    f = s.note(0, 4) * s.wobble(0.4)
    return layers((0, 0.25, click(s, 2, 1500, 6000)), (0, 1, tone(glide(f, f * 2.0, 0.1)) * fall(0.1, 0.14, 0.002)), (0, 0.35, tone(glide(f * 2, f * 4, 0.1), shape="tri") * fall(0.1, 0.09)), (0.05, 0.5, ring(s, f * 3, "marimba", 0.15)))


@sound("purchase", "reward")
def _(s):
    ka = layers((0, 1, click(s, 5, 900, 5000)), (0, 0.8, ring(s, 420, "wood", 0.08)), (0.03, 0.5, click(s, 8, 1500, 6000)))
    ching = layers((0, 0.4, click(s, 2, 3000, 9000)), (0, 1, ring(s, s.note(2, 6), "bell", 1.1, 0.8)), (0.0, 0.7, ring(s, s.note(4, 6) * 2 ** (-2 / 12), "bell", 0.9, 0.8)))
    rain = grains(s, 0.35, 8, lambda k: (clink(s, s.note(s.r.integers(1, 7), 6), 0.22), s.between(0.2, 0.5)), 1.2)
    return room(layers((0, 0.9, ka), (0.09, 0.8, ching), (0.16, 0.7, rain), (0.09, 0.9, drop(190, 85, 0.18))), 0.7, 0.12)


@sound("sell", "reward")
def _(s):
    rain = grains(s, 0.3, 9, lambda k: (clink(s, s.note(s.r.integers(0, 6), 6), 0.22), s.between(0.3, 0.7)), 1.0)
    return room(layers((0, 1.4, click(s, 6, 700, 4500)), (0, 0.8, ring(s, 420, "wood", 0.08)), (0, 0.8, whoosh(s, 0.16, 400, 1500, 900, 0.7, 0.1)), (0.08, 0.9, rain), (0.36, 0.9, chime(s, s.note(3, 5), 0.5)), (0.36, 0.6, drop(200, 100, 0.12))), 0.5, 0.1)


# == rewards =======================================================================================================
PACK[0] = "rewards"


def arpeggio(s, steps, gap, octave=5, last=1.0):
    return [(gap * k, 0.7 + 0.3 * k / max(len(steps) - 1, 1), chime(s, s.note(n, octave), last if k == len(steps) - 1 else 0.45, 0.6)) for k, n in enumerate(steps)]


@sound("reward", "reward")
def _(s):
    return room(layers(*arpeggio(s, [0, 2, 3, 5], 0.075), (0.225, 0.45, chime(s, s.note(2, 5), 0.9)), (0.225, 0.8, drop(150, 65, 0.22)), (0.24, 0.35, sparkle(s, 10, 0.5))), 0.9, 0.16)


@sound("quest_done", "reward")
def _(s):
    return room(layers(*arpeggio(s, [3, 5, 7], 0.13, 4), (0.26, 0.5, pad(s, [0, 2, 3], 1.1, 4, 1800, 0.02)), (0.26, 0.7, drop(140, 65, 0.25)), (0.3, 0.25, sparkle(s, 8, 0.5))), 1.0, 0.16)


@sound("level_up", "reward")
def _(s):
    run = arpeggio(s, [0, 1, 2, 3, 4], 0.065, 5)
    end = layers(*[(0.0, 0.6, chime(s, s.note(n, 5), 1.3, 0.7)) for n in (5, 7, 8)], (0, 0.9, pad(s, [0, 2, 3, 5], 1.4, 4, 3500, 0.015)), (0, 1, drop(170, 55, 0.35)), (0, 0.35, high(noise(s, 0.9), 6000) * fall(0.9, 0.8)), (0.05, 0.4, sparkle(s, 18, 0.9)))
    return room(layers((0, 0.6, whoosh(s, 0.42, 400, 3000, 5000, 0.92, 0.3)), *run, (0.40, 1.1, end)), 1.3, 0.2)


@sound("unlock", "reward")
def _(s):
    lock = layers((0, 1, click(s, 4, 1200, 6000)), (0, 0.8, ring(s, 620, "metal", 0.14)), (0.07, 1, click(s, 5, 900, 4500)), (0.07, 0.9, ring(s, 410, "metal", 0.2)), (0.07, 0.9, drop(220, 110, 0.12)))
    return room(layers((0, 0.8, lock), (0.24, 0.9, pad(s, [0, 3, 5, 7], 1.2, 4, 3000, 0.06)), *[(0.24 + 0.05 * k, 0.4, chime(s, s.note(k * 2, 5), 0.9)) for k in range(4)], (0.3, 0.4, sparkle(s, 14, 0.7))), 1.2, 0.2)


@sound("star", "reward", 3)
def _(s):
    n = [0, 2, 5][s.i % 3]  # first, second and third star climb
    return room(layers((0, 0.9, drop(220 + 40 * s.i, 90, 0.14)), (0, 1, chime(s, s.note(n, 5), 0.7, 0.8)), (0, 0.6, chime(s, s.note(n + 3, 5), 0.6, 0.6)), (0.02, 0.3 + 0.12 * s.i, sparkle(s, 5 + 5 * s.i, 0.3 + 0.1 * s.i))), 0.7, 0.15)


@sound("riser", "riser")
def _(s):
    return room(riser(s, 1.4), 0.2, 0.05)


def pull(s, tier):
    """0 common to 3 legendary: longer build-up, more notes, more layers. The silence before the hit makes it big."""
    build = (0.0, 0.45, 0.95, 1.7)[tier]
    quiet = (0.0, 0.08, 0.16, 0.26)[tier]
    steps = ([0, 3], [0, 2, 5], [0, 2, 3, 5], [0, 2, 3, 5, 7])[tier]
    long = (0.7, 1.1, 1.8, 2.8)[tier]
    hit = [(0.028 * k, 0.75, chime(s, s.note(n, 5), long * 0.8, 0.5 + 0.15 * tier)) for k, n in enumerate(steps)]
    hit += [(0, 1.0 + 0.25 * tier, drive(drop(150 + 20 * tier, 48, 0.25 + 0.2 * tier), 1.5 + 0.5 * tier)), (0, 0.5, click(s, 6, 800, 7000))]
    if tier:
        hit += [(0.03, 0.3 + 0.08 * tier, sparkle(s, 8 + 9 * tier, 0.5 + 0.4 * tier)), (0, 0.18 * tier, high(noise(s, long), 4500) * fall(long, long * 0.7, 0.002))]
    if tier > 1:
        hit += [(0, 0.55 * tier, pad(s, steps[:4], long, 4, 1500 + 1300 * tier, 0.012)), (0, 0.35, drive(low(noise(s, 0.6, "brown"), 700) * fall(0.6, 0.5), 2))]
    if tier > 2:  # a second wave answers, one step higher
        hit += [(0.42, 0.8, pad(s, [3, 5, 7, 10], long - 0.4, 4, 5200, 0.02)), *[(0.42 + 0.07 * k, 0.55, chime(s, s.note(5 + n, 5), 1.4, 0.8)) for k, n in enumerate((0, 2, 3, 5))], (0.42, 0.9, drop(130, 42, 0.5))]
    x = layers(*hit)
    if build:
        x = layers((0, 0.33 + 0.05 * tier, riser(s, build, 1 + tier * 0.6)), (build + quiet, 1, x))
    return room(x, 0.6 + 0.5 * tier, 0.12 + 0.03 * tier)


for _tier, (_name, _job) in enumerate((("pull_common", "reward"), ("pull_rare", "reward"), ("pull_epic", "sting"), ("pull_legendary", "sting"))):
    sound(_name, _job)(lambda s, tier=_tier: pull(s, tier))


# == fight =========================================================================================================
PACK[0] = "fight"


@sound("hit", "hit", 5)
def _(s):
    k = s.wobble(1.2)
    slap = band(noise(s, 0.12), 700 * k, 2600 * k, 1) * fall(0.12, 0.09)
    return room(layers((0, 0.6, click(s, 3, 1000, 7000)), (0, 2.2, slap), (0, 1.0, thump(200 * k, 72 * k, 0.24, 2.2, 1.0)), (0.004, 0.6, ring(s, 430 * k, "wood", 0.08))), 0.25, 0.07)


@sound("hit_heavy", "hit", 4)
def _(s):
    k = s.wobble(1)
    crunch = grains(s, 0.09, 9, lambda i: (click(s, 4, 500, 4000), s.between(0.2, 0.7)), 1.6)
    return room(layers((0, 0.7, click(s, 5, 700, 6000)), (0, 1.0, thump(170 * k, 52 * k, 0.34, 3, 1.3)), (0, 2.4, band(noise(s, 0.25), 350, 2200, 1) * fall(0.25, 0.2)), (0.008, 1.3, crunch)), 0.5, 0.12)


@sound("swing", "whoosh", 5)
def _(s):
    k = s.wobble(2)
    return whoosh(s, s.between(0.2, 0.26), 400 * k, 1500 * k, 500 * k, 0.55, 0.25)


@sound("slash", "hit", 4)
def _(s):
    k = s.wobble(1.5)
    blade = sweep(noise(s, 0.16), glide(5200 * k, 1300 * k, 0.16), 1.6, "band") * fall(0.16, 0.16, 0.002)
    return room(layers((0, 0.6, click(s, 3, 1500, 8000)), (0, 2.4, blade), (0, 0.4, ring(s, 1500 * k, "metal", 0.25)), (0, 0.5, thump(230 * k, 95, 0.1)), (0.02, 0.5, whoosh(s, 0.16, 2600, 1500, 700, 0.2, 0.3))), 0.3, 0.07)


@sound("clash", "hit", 4)
def _(s):
    k = s.wobble(1.5)
    steel = layers((0, 1, ring(s, 640 * k, "metal", 1.0, 0.9)), (0, 0.7, ring(s, 975 * k, "metal", 0.8, 0.9)), (0, 0.4, ring(s, 1430 * k, "metal", 0.6, 0.8)))
    return room(layers((0, 0.8, click(s, 4, 1200, 9000)), (0, 1.1, steel), (0, 0.7, drive(drop(300, 130, 0.07), 2))), 0.6, 0.12)


@sound("shoot", "hit", 4)
def _(s):
    k = s.wobble(0.8)
    crack = drive(noise(s, 0.05) * fall(0.05, 0.03, 0.0004) * 3, 3)
    body = drive(sweep(noise(s, 0.32), glide(5000 * k, 300, 0.32, 0.04), 0.8) * fall(0.32, 0.22), 2.5)
    return room(layers((0, 0.8, crack), (0, 1.1, body), (0, 1, drive(drop(190 * k, 55, 0.18), 2.5)), (0.11, 0.12, ring(s, 1300, "metal", 0.08))), 0.7, 0.16)


@sound("laser", "hit", 4)
def _(s):
    k = s.wobble(1.5)
    f = glide(2600 * k, 260 * k, 0.24, 0.045)
    zap = tone(f, shape="saw") * 0.5 + tone(f * 1.5) * 0.4 + np.sin(2 * np.pi * np.cumsum(f) / SR + 2.5 * tone(f * 0.5))
    return room(layers((0, 0.4, click(s, 3, 1500, 8000)), (0, 0.9, low(zap, 7000) * fall(0.24, 0.26)), (0, 0.8, drop(280, 80, 0.12))), 0.4, 0.1)


@sound("explosion", "boom", 3)
def _(s):
    k = s.wobble(1.5)
    fire = sweep(noise(s, 2.0, "pink") * 2, glide(6000, 160, 2.0, 0.22), 0.7) * fall(2.0, 1.7, 0.004) * (1 + 0.5 * low(s.r.standard_normal(2 * SR), 18) * 6)
    stones = grains(s, 1.3, 34, lambda i: (ring(s, s.between(180, 900), "stone", s.between(0.04, 0.1)), s.between(0.05, 0.35)), 1.5)
    return room(layers((0, 0.9, drive(noise(s, 0.06) * fall(0.06, 0.04, 0.0005) * 3, 3)), (0, 1.5, drive(fire, 2.2)), (0, 1.3, drive(drop(120 * k, 34 * k, 0.9, 0.09), 3)), (0, 0.7, drive(drop(330 * k, 110 * k, 0.22), 2)), (0.15, 0.9, stones)), 1.8, 0.2)


@sound("explosion_small", "hit", 4)
def _(s):
    k = s.wobble(1.5)
    fire = sweep(noise(s, 0.6, "pink") * 2, glide(5000, 260, 0.6, 0.08), 0.7) * fall(0.6, 0.5, 0.002)
    return room(layers((0, 0.8, click(s, 6, 700, 8000)), (0, 1.3, drive(fire, 2.2)), (0, 1.1, drive(drop(190 * k, 55, 0.3, 0.04), 3))), 0.8, 0.14)


@sound("hurt", "voice", 4)
def _(s):
    f = 230 * s.wobble(1.5)
    n = 0.2
    return layers((0, 1, voice(s, glide(f * 1.25, f * 0.75, n), "ao", 0.9, 0.12) * fall(n, 0.26, 0.012)), (0, 0.35, click(s, 4, 500, 3000)))


# == break =========================================================================================================
PACK[0] = "break"


@sound("break_glass", "world", 3)
def _(s):
    rain = grains(s, 0.6, 34, lambda i: (ring(s, s.between(1300, 5200), "glass", s.between(0.08, 0.35)), s.between(0.1, 0.6)), 2.4)
    return room(layers((0, 0.8, high(noise(s, 0.12), 2500) * fall(0.12, 0.1, 0.0006)), (0, 0.6, ring(s, 900 * s.wobble(2), "glass", 0.2)), (0, 0.6, drop(420, 200, 0.05)), (0.005, 1, rain)), 0.6, 0.12)


@sound("break_wood", "world", 3)
def _(s):
    k = s.wobble(2)
    cracks = grains(s, 0.13, 8, lambda i: (layers((0, 1, click(s, 5, 500, 5000)), (0, 0.8, ring(s, s.between(280, 900) * k, "wood", 0.08))), s.between(0.3, 1)), 1.4)
    bits = grains(s, 0.5, 9, lambda i: (ring(s, s.between(350, 1100) * k, "wood", 0.07), s.between(0.08, 0.3)), 1.2)
    return room(layers((0, 1, cracks), (0, 1, drive(drop(190 * k, 85, 0.14), 2)), (0.1, 0.9, bits)), 0.5, 0.1)


@sound("break_stone", "world", 3)
def _(s):
    k = s.wobble(2)
    gravel = grains(s, 0.7, 42, lambda i: (ring(s, s.between(300, 1700) * k, "stone", s.between(0.02, 0.07)), s.between(0.06, 0.45)), 2.0)
    return room(layers((0, 0.9, click(s, 7, 400, 5000)), (0, 0.8, thump(150 * k, 60, 0.24, 2.5)), (0, 1.6, band(noise(s, 0.3), 350, 2500, 1) * fall(0.3, 0.25)), (0.01, 1.7, gravel)), 0.6, 0.12)


# == moves =========================================================================================================
PACK[0] = "moves"


def step(s, heel, texture, toe=0.55):
    """Heel, a little rolling, ball of the foot."""
    gap = s.between(0.055, 0.08)
    thud = drop(130 * s.wobble(2), 70, 0.07)
    tap = click(s, 5, 250, 2600)
    return layers((0, 0.8, thud), (0, 0.55, tap), (0, 1, heel()), (0.003, 0.55, texture(0.06)), (gap, toe * 0.4, thud), (gap, toe * 0.35, tap), (gap, toe * 0.7, heel()), (gap - 0.01, toe * 0.55, texture(0.08)))


def dust(s, a, b, count, ms=3):
    return lambda t: grains(s, t, count, lambda i: (click(s, ms * s.between(0.5, 1.6), a, b), s.between(0.05, 0.4)), 1.2)[:int((t + 0.05) * SR)]


def rub(s, a, b, gain=1.0):
    return lambda t: gain * band(noise(s, t), a, b, 1) * swell(t, 0.3, 1.2)


GROUND = {
    "grass": lambda s: step(s, lambda: 0.2 * click(s, 6, 300, 1500), lambda t: layers((0, 0.8, dust(s, 900, 4200, 22, 3)(t)), (0, 1.3, rub(s, 600, 3800)(t)))),
    "wood": lambda s: step(s, lambda: layers((0, 0.8, ring(s, 260 * s.wobble(2), "wood", 0.11)), (0, 0.8, ring(s, 460 * s.wobble(2), "wood", 0.07)), (0, 0.3, click(s, 3, 800, 4000))), rub(s, 600, 3000, 0.2)),
    "stone": lambda s: step(s, lambda: layers((0, 0.7, click(s, 3, 1200, 6000)), (0, 0.9, ring(s, 520 * s.wobble(2), "stone", 0.05))), rub(s, 1500, 6000, 0.45)),
    "metal": lambda s: step(s, lambda: layers((0, 0.4, click(s, 3, 1000, 6000)), (0, 0.8, ring(s, 310 * s.wobble(1.5), "metal", 0.3, 0.75))), rub(s, 1200, 5000, 0.2)),
    "sand": lambda s: step(s, lambda: 0.1 * click(s, 8, 300, 1500), lambda t: layers((0, 2.4, rub(s, 500, 3600)(t * 1.4)), (0, 0.4, dust(s, 1200, 4500, 26, 2)(t)))),
    "snow": lambda s: step(s, lambda: 0.2 * click(s, 8, 300, 1200), lambda t: layers((0, 1.3, dust(s, 350, 2200, 30, 5)(t * 1.3)), (0, 0.8, rub(s, 500, 2800)(t * 1.3)))),
    "water": lambda s: step(s, lambda: 0.2 * click(s, 6, 500, 2500), lambda t: layers((0, 1.4, rub(s, 700, 5000)(t * 1.7)), (0, 1, grains(s, t * 2, 9, lambda i: (bubble(s, s.between(450, 1500), s.between(0.02, 0.06)), s.between(0.1, 0.4)))[:int(0.3 * SR)]))),
}
for _name, _f in GROUND.items():
    sound("step_" + _name, "step", 6)(_f)


@sound("jump", "whoosh", 3)
def _(s):
    f = 300 * s.wobble(1)
    up = glide(f, f * 2.1, 0.15)
    return layers((0, 0.8, (tone(up) + 0.3 * tone(up * 2)) * fall(0.15, 0.2, 0.006)), (0, 1.4, whoosh(s, 0.18, 500, 1800, 1400, 0.35, 0.15)), (0, 0.4, drop(190, 110, 0.05)))


@sound("land", "step", 4)
def _(s):
    k = s.wobble(2)
    return layers((0, 0.4, click(s, 6, 400, 3000)), (0, 0.7, thump(160 * k, 70, 0.14)), (0, 1.8, band(noise(s, 0.12), 300, 1900, 1) * fall(0.12, 0.12)), (0.03, 0.4, dust(s, 900, 4000, 12)(0.08)))


@sound("dash", "whoosh", 3)
def _(s):
    k = s.wobble(1.5)
    return room(layers((0, 1.3, whoosh(s, 0.32, 700 * k, 2600 * k, 350, 0.22, 0.4)), (0, 0.5, tone(glide(520 * k, 170, 0.25)) * swell(0.25, 0.15)), (0, 0.5, drive(drop(200, 80, 0.12), 2))), 0.4, 0.1)


# == world =========================================================================================================
PACK[0] = "world"


def creak(s, seconds, a=38, b=85):
    """Dry hinge: it sticks and slips in small jerks, wood and metal ring with it."""
    f = np.interp(span(seconds) / seconds, np.linspace(0, 1, 7), [s.between(a, b) for _ in range(7)])
    p = np.cumsum(f / SR)
    jerks = np.zeros(len(f))
    at = np.nonzero(np.diff(np.floor(p)))[0]
    jerks[at] = s.r.uniform(0.4, 1.0, len(at))
    body = sum(g * band(jerks, c * 0.93, c * 1.07, 1) for c, g in ((410, 1.0), (760, 0.9), (1290, 0.7), (2100, 0.4)))
    return body / max(np.abs(body).max(), 1e-9) * swell(seconds, 0.5, 0.7)


@sound("door_open", "world", 2)
def _(s):
    latch = layers((0, 1, click(s, 4, 1000, 5000)), (0, 0.8, ring(s, 540, "metal", 0.1)), (0.06, 0.7, click(s, 5, 700, 3500)))
    return room(layers((0, 0.9, latch), (0.12, 0.7, creak(s, 0.65)), (0.74, 1.1, ring(s, 290, "wood", 0.16)), (0.74, 0.7, thump(150, 75, 0.13)), (0.745, 0.3, click(s, 6, 500, 3000))), 0.7, 0.14)


@sound("chest_open", "world")
def _(s):
    lid = layers((0, 0.8, click(s, 5, 800, 4500)), (0, 1, ring(s, 240, "wood", 0.18)), (0, 0.5, ring(s, 480, "metal", 0.25)))
    glow = layers((0, 0.9, pad(s, [0, 3, 5], 1.0, 4, 2600, 0.15)), (0.05, 0.5, sparkle(s, 14, 0.6)))
    return room(layers((0, 0.9, lid), (0.07, 0.5, creak(s, 0.4, 45, 110)), (0.35, 0.9, glow), (0.44, 0.7, ring(s, 170, "wood", 0.16))), 0.9, 0.16)


@sound("lever", "world", 2)
def _(s):
    teeth = [(0.045 * k, 0.45, layers((0, 0.7, click(s, 2, 1500, 6000)), (0, 0.6, ring(s, 800 * s.wobble(1), "metal", 0.06)))) for k in range(5)]
    return room(layers(*teeth, (0.26, 1, click(s, 5, 600, 4000)), (0.26, 1.3, ring(s, 410, "metal", 0.3, 0.8)), (0.26, 0.6, thump(170, 80, 0.13))), 0.6, 0.12)


@sound("splash", "world", 3)
def _(s):
    k = s.wobble(2)
    drops = grains(s, 0.7, 40, lambda i: (bubble(s, s.between(350, 1900) * k, s.between(0.02, 0.09)), s.between(0.08, 0.4)), 1.5)
    return room(layers((0, 1.3, sweep(noise(s, 0.6), glide(6000, 900, 0.6, 0.12), 0.8) * fall(0.6, 0.6, 0.008)), (0, 0.9, drive(drop(210 * k, 90, 0.16), 2)), (0.04, 1.1, drops)), 0.5, 0.1)


@sound("pop", "ui", 4)
def _(s):
    k = s.wobble(1.8)
    return layers((0, 0.3, click(s, 2, 900, 5000)), (0, 1, bubble(s, 430 * k, 0.07, 1.3)), (0, 0.3, bubble(s, 900 * k, 0.035, 1.0)))


@sound("balloon_pump", "world", 4)
def _(s):
    f = 620 * 1.12 ** s.i  # tighter with every pump
    air = band(noise(s, 0.28), 700, 4200, 1) * swell(0.28, 0.35, 1.3)
    rubber = tone(glide(f, f * 1.35, 0.2) * (1 + 0.02 * low(s.r.standard_normal(len(span(0.2))), 60) * 8), shape="tri") * swell(0.2, 0.6)
    return layers((0, 0.4, ring(s, 260, "plastic", 0.06)), (0.01, 1.4, air), (0.05, 0.3, band(rubber, 400, 3500, 1)), (0.27, 0.35, ring(s, 340, "plastic", 0.05)))


@sound("balloon_pop", "hit", 3)
def _(s):
    k = s.wobble(1.5)
    return room(layers((0, 1.2, drive(noise(s, 0.05) * fall(0.05, 0.035, 0.0004) * 3, 3)), (0, 0.9, band(noise(s, 0.12), 500 * k, 1900 * k, 1) * fall(0.12, 0.09)), (0, 0.8, drive(drop(360 * k, 140, 0.06), 2)), (0.03, 0.15, rub(s, 1000, 5000)(0.12))), 0.6, 0.16)


@sound("can_open", "world", 3)
def _(s):
    tab = layers((0, 1, click(s, 3, 1500, 8000)), (0, 0.7, ring(s, 1250 * s.wobble(1), "metal", 0.09)), (0, 0.6, ring(s, 430, "metal", 0.08)))
    gas = high(noise(s, 0.55), 2600) * fall(0.55, 0.6, 0.004) + 0.5 * sweep(noise(s, 0.55), glide(5000, 1500, 0.55), 1.2, "band") * fall(0.55, 0.35, 0.003)
    foam = grains(s, 1.1, 130, lambda i: (bubble(s, s.between(1500, 5200), s.between(0.004, 0.014)), s.between(0.03, 0.16)), 1.4)
    return layers((0, 0.9, tab), (0.035, 0.9, gas), (0.035, 0.5, drop(330, 160, 0.06)), (0.2, 0.8, tab * 0.5), (0.15, 0.9, foam))


# == magic =========================================================================================================
PACK[0] = "magic"


@sound("cast", "reward", 3)
def _(s):
    run = [(0.03 * k, 0.5, fm(s.note(k + s.i, 5), 3.0, 1.5, 0.5)) for k in range(6)]
    return room(layers((0, 0.9, whoosh(s, 0.35, 400, 2800, 4200, 0.75, 0.4)), *run, (0.2, 0.9, pad(s, [0, 3, 5], 0.8, 4, 3000, 0.01)), (0.2, 0.9, drive(drop(210, 70, 0.22), 2)), (0.2, 0.35, sparkle(s, 14, 0.6))), 1.0, 0.2)


@sound("heal", "reward")
def _(s):
    return room(layers((0, 0.9, pad(s, [0, 2, 3, 5], 1.3, 4, 1500, 0.15)), *[(0.09 * k, 0.55, chime(s, s.note(n, 5), 0.9, 0.2)) for k, n in enumerate((0, 2, 3, 5, 7))], (0.3, 0.25, sparkle(s, 12, 0.8))), 1.4, 0.25)


@sound("shield", "world")
def _(s):
    f = s.note(0, 3)
    hum = sum(g * tone(f * m * (1 + 0.004 * np.sin(2 * np.pi * 6 * span(0.9))), shape="sine") for m, g in ((1, 0.7), (2, 0.6), (3, 0.5), (4.02, 0.3), (6.01, 0.2)))
    return room(layers((0, 0.6, whoosh(s, 0.25, 300, 1600, 900, 0.6, 0.2)), (0.1, 0.5, hum * fall(0.9, 0.9, 0.04)), (0.1, 0.5, fm(f * 4, 1.5, 3, 0.8)), (0.1, 0.8, drive(drop(180, 80, 0.2), 2))), 0.9, 0.18)


@sound("teleport", "world")
def _(s):
    away = sweep(noise(s, 0.4), glide(500, 7000, 0.4), 2, "band") * (span(0.4) / 0.4) ** 2.5 + 0.4 * tone(glide(220, 1800, 0.4)) * (span(0.4) / 0.4) ** 2
    back = layers((0, 1, drive(drop(420, 60, 0.3, 0.05), 2)), (0, 0.8, sweep(noise(s, 0.5), glide(7000, 500, 0.5, 0.1), 1.5, "band") * fall(0.5, 0.5)), (0.02, 0.5, sparkle(s, 10, 0.4)))
    return room(layers((0, 0.9, away), (0.42, 1, back)), 1.0, 0.2)


@sound("freeze", "world", 2)
def _(s):
    ice = grains(s, 0.55, 30, lambda i: (ring(s, s.between(1100, 3800), "glass", s.between(0.05, 0.25)), s.between(0.08, 0.4)), 0.8)
    cracks = grains(s, 0.5, 14, lambda i: (click(s, 4, 800, 5000), s.between(0.1, 0.5)), 0.7)
    return room(layers((0, 0.8, sweep(noise(s, 0.6), glide(1200, 6500, 0.6), 1.2, "band") * swell(0.6, 0.7, 1.4)), (0.02, 0.9, ice), (0.05, 0.7, cracks), (0.5, 0.8, ring(s, 700, "glass", 0.5)), (0.5, 0.6, drop(260, 110, 0.12))), 0.9, 0.18)


@sound("zap", "hit", 4)
def _(s):
    n = 0.35
    gate = np.repeat(s.r.random(int(n * 90) + 1) ** 2, SR // 90 + 1)[:len(span(n))]
    buzz = drive(tone(110 * s.wobble(1), n, "saw") * 0.6 + noise(s, n), 3) * low(gate, 400)
    return room(layers((0, 0.9, click(s, 4, 1200, 9000)), (0, 1.0, bell_eq(band(buzz, 300, 7500, 1), 1400, 6)  * fall(n, 0.4)), (0, 0.7, drive(drop(260, 80, 0.12), 2))), 0.5, 0.12)


# == creatures =====================================================================================================
PACK[0] = "creatures"


@sound("pet_happy", "voice", 4)
def _(s):
    f = 520 * s.wobble(2)
    one = voice(s, glide(f, f * 1.45, 0.12), "ui", 0.62, 0.03) * fall(0.12, 0.2, 0.012)
    two = voice(s, glide(f * 1.25, f * 1.9, 0.17), "ai", 0.62, 0.03) * fall(0.17, 0.26, 0.012)
    return room(layers((0, 0.8, one), (s.between(0.13, 0.16), 1, two)), 0.3, 0.07)


@sound("pet_sad", "voice", 3)
def _(s):
    f = 560 * s.wobble(1.5)
    return room(voice(s, glide(f * 1.15, f * 0.72, 0.42), "iu", 0.65, 0.05) * swell(0.42, 0.25, 0.8), 0.4, 0.09)


@sound("growl", "voice", 4)
def _(s):
    f = 78 * s.wobble(2)
    n = s.between(0.7, 0.9)
    x = voice(s, np.interp(span(n) / n, [0, 0.3, 1], [f, f * 1.35, f * 0.8]), "uoau", 1.25, 0.15, 0.6)
    return room(drive(x / np.abs(x).max() * swell(n, 0.35, 0.9), 2.5), 0.7, 0.12)


@sound("slime", "world", 4)
def _(s):
    k = s.wobble(3)
    wet = grains(s, 0.22, 10, lambda i: (bubble(s, s.between(180, 620) * k, s.between(0.03, 0.08), s.between(0.4, 1.4)), s.between(0.3, 0.9)), 1.0)
    return layers((0, 1, wet), (0, 0.9, sweep(noise(s, 0.25), np.interp(span(0.25), [0, 0.08, 0.25], [500, 2200, 400]) * k, 3, "band") * swell(0.25, 0.35, 1.2)))


# == cartoon =======================================================================================================
PACK[0] = "cartoon"


@sound("boing", "world", 3)
def _(s):
    n, f = 0.7, 190 * s.wobble(2)
    t = span(n)
    bend = f * (1 + 0.55 * np.exp(-t * 5) * np.sin(2 * np.pi * (9 * t + 5 * t ** 2)) + 0.25 * t)
    return layers((0, 0.4, click(s, 4, 500, 3500)), (0, 1, (tone(bend) + 0.45 * tone(bend * 2.01) + 0.25 * tone(bend * 3.4)) * fall(n, 0.8, 0.003)))


@sound("slide_up", "world")
def _(s):
    f = glide(420, 1500, 0.5) * (1 + 0.012 * np.sin(2 * np.pi * 7 * span(0.5)))
    return room(layers((0, 1, (tone(f) + 0.18 * tone(2 * f) + 0.08 * tone(3 * f)) * swell(0.5, 0.75, 0.5)), (0, 0.5, band(noise(s, 0.5), 900, 4000, 1) * swell(0.5, 0.7, 0.8))), 0.3, 0.08)


@sound("slide_down", "world")
def _(s):
    f = glide(1400, 260, 0.6) * (1 + 0.015 * np.sin(2 * np.pi * 7 * span(0.6)))
    return room(layers((0, 1, (tone(f) + 0.18 * tone(2 * f) + 0.08 * tone(3 * f)) * swell(0.6, 0.2, 0.6)), (0, 0.5, band(noise(s, 0.6), 700, 3500, 1) * swell(0.6, 0.3, 0.8)), (0.6, 0.7, drive(drop(170, 70, 0.1), 2))), 0.3, 0.08)


# == ambience (loops) ==============================================================================================
PACK[0] = "ambience"
LONG = [24.0]


@sound("wind", "bed")
def _(s):
    n = LONG[0]
    return sum(bed(s, n, p) * drift(s, n, slow, 0.15, 1)[:, None] ** 1.5 for p, slow in (([(60, -20), (180, 0), (420, -4), (900, -28)], 5), ([(300, -40), (600, 0), (1100, -10), (2400, -40)], 3), ([(1200, -40), (2600, -12), (6000, -24), (12000, -50)], 2.5)))


@sound("rain", "bed")
def _(s):
    n = LONG[0]
    drops = grains(s, n, int(n * 70), lambda i: (layers((0, 0.5, click(s, 2, 1500, 7000)), (0, 1, bubble(s, s.between(600, 3200), s.between(0.008, 0.03)))), s.between(0.02, 0.22) ** 1.3), wrap=True)
    return bed(s, n, [(80, -26), (400, -10), (1500, -2), (5000, 0), (11000, -8), (16000, -30)]) * drift(s, n, 5, 0.8, 1)[:, None] + drops * 1.2


@sound("sea", "bed")
def _(s):
    n = LONG[0]
    waves = max(round(n / 8), 1)
    t = np.arange(int(n * SR)) / SR * waves / n
    roll = np.clip(np.sin(2 * np.pi * t) * 0.5 + 0.5, 0, 1) ** 2.2
    wash = np.roll(roll, int(0.9 * SR))
    return bed(s, n, [(40, -10), (120, 0), (500, -14), (1500, -40)]) * (0.35 + 0.9 * roll)[:, None] + bed(s, n, [(300, -30), (900, -2), (2500, -6), (7000, -14), (14000, -34)]) * (0.10 + 0.9 * wash)[:, None]


@sound("stream", "bed")
def _(s):
    n = LONG[0]
    gurgle = grains(s, n, int(n * 85), lambda i: (bubble(s, s.between(320, 1700), s.between(0.02, 0.09), s.between(0.1, 0.7)), s.between(0.05, 0.35)), wrap=True)
    return bed(s, n, [(100, -30), (500, -8), (1500, 0), (4500, -8), (10000, -26)]) * 0.55 + gurgle


@sound("fire", "bed")
def _(s):
    n = LONG[0]
    crackle = grains(s, n, int(n * 13), lambda i: (click(s, s.between(1, 7), s.between(500, 1500), s.between(3000, 9000)), 0.06 + 0.9 * s.r.random() ** 5), wrap=True)
    return bed(s, n, [(50, -14), (150, -3), (420, 0), (1100, -9), (3000, -20), (6000, -28), (12000, -50)]) * drift(s, n, 0.5, 0.5, 1)[:, None] + crackle * 0.7


def bird(s):
    f = s.between(2100, 3900)
    parts = []
    at = 0.0
    kind = s.r.integers(0, 3)
    for _ in range(s.r.integers(2, 6)):
        d = s.between(0.05, 0.14)
        a, b = (f, f * s.between(1.1, 1.35)) if kind == 0 else (f * 1.25, f) if kind == 1 else (f, f * 1.02)
        w = 1 + (0.05 if kind == 2 else 0.01) * np.sin(2 * np.pi * s.between(18, 45) * span(d))
        parts.append((at, s.between(0.6, 1), tone(glide(a, b, d) * w) * swell(d, 0.4, 0.8)))
        at += d + s.between(0.03, 0.09)
    return layers(*parts)


@sound("forest", "bed")
def _(s):
    n = LONG[0]
    birds = grains(s, n, int(n * 0.7), lambda i: (bird(s), s.between(0.05, 0.4) ** 1.5), wrap=True)
    leaves = bed(s, n, [(90, -16), (300, -8), (1200, -6), (4000, 0), (9000, -10), (15000, -34)]) * drift(s, n, 4, 0.25, 0.9)[:, None]
    return leaves * 0.6 + ring_room(birds, 1.6, 0.35) * 1.1


@sound("night", "bed")
def _(s):
    n = LONG[0]
    t = np.arange(int(n * SR)) / SR
    out = bed(s, n, [(60, -6), (200, 0), (700, -14), (2500, -26), (8000, -40)]) * 0.5 * drift(s, n, 5, 0.6, 1)[:, None]
    for k in range(3):  # each cricket chirps in its own time
        f = round((3500 + 480 * k) * n) / n
        rate = round((2.1 + 0.37 * k) * n) / n
        on = np.clip(np.sin(2 * np.pi * rate * t + k * 2) * 4 - 1.2, 0, 1) * (0.5 + 0.5 * np.sin(2 * np.pi * round(34 * n) / n * t))
        chirp = np.sin(2 * np.pi * f * t) * on * drift(s, n, 6, 0.2, 1)
        side = (0.25, 0.75, 0.5)[k]
        out += chirp[:, None] * np.array([1 - side, side]) * 0.09
    return ring_room(out, 1.0, 0.15)


@sound("cave", "bed")
def _(s):
    n = LONG[0]
    drips = grains(s, n, int(n * 0.55), lambda i: (bubble(s, s.between(700, 1900), 0.06, 0.6), s.between(0.15, 0.6)), wrap=True)
    return bed(s, n, [(40, -12), (90, -6), (260, 0), (700, -12), (1500, -24), (3000, -40)]) * drift(s, n, 6, 0.5, 1)[:, None] + ring_room(drips, 3.2, 0.8)


@sound("engine", "machine")
def _(s):
    n = 4.0
    t = np.arange(int(n * SR)) / SR
    f = 34.0  # change the speed of the loop in the game: 0.8 idle, 2.2 full speed
    fire = sum(g * np.sin(2 * np.pi * f * m * t + 2 * np.pi * s.r.random()) for m, g in ((1, 0.3), (2, 0.7), (3, 0.35), (4, 0.7), (6, 0.6), (8, 0.55), (10, 0.45), (12, 0.45), (14, 0.35), (16, 0.35), (20, 0.25), (26, 0.18), (34, 0.1)))
    puff = (0.5 + 0.5 * np.sin(2 * np.pi * f * 2 * t)) ** 3
    air = bed(s, n, [(80, -18), (400, 0), (1200, -3), (3500, -18), (9000, -44)])
    return np.tanh(fire * 0.9)[:, None] * 0.35 + air * puff[:, None] * 0.7


@sound("machine_hum", "machine")
def _(s):
    n = 6.0
    t = np.arange(int(n * SR)) / SR
    hum = sum(g * np.sin(2 * np.pi * 60 * m * t + 2 * np.pi * s.r.random()) for m, g in ((1, 0.6), (2, 1), (3, 0.3), (4, 0.5), (6, 0.3), (8, 0.2), (12, 0.12)))
    return hum[:, None] * drift(s, n, 1.5, 0.85, 1)[:, None] * 0.25 + bed(s, n, [(200, -14), (700, 0), (2200, -8), (7000, -30)]) * 0.35


# ------------------------------------------------------------------------------------------------------------------
LOOPS = ("bed", "machine", "music")


def make(name, n=None, key="C", seed=0):
    """Finished variations of one sound as arrays (samples, channels) at 48 kHz."""
    job, usual, f, _ = BOOK[name]
    return [finish(f(Session(key, seed, i, name)), job, job in LOOPS, name) for i in range(n or usual)]


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("what", nargs="*", help="packs, sounds or a .py file with your own recipes")
    cli.add_argument("--list", action="store_true")
    cli.add_argument("--out", default="sounds")
    cli.add_argument("--n", type=int, help="variations per sound")
    cli.add_argument("--key", default="C", choices=list(KEYS))
    cli.add_argument("--seed", type=int, default=0, help="another number gives other versions of everything")
    cli.add_argument("--seconds", type=float, default=24, help="length of ambience loops")
    cli.add_argument("--wav-only", action="store_true")
    a = cli.parse_args()
    LONG[0] = a.seconds
    packs = {}
    for name, (job, n, _, pack) in BOOK.items():
        packs.setdefault(pack, []).append(name)
    if a.list or not a.what:
        for pack, names in packs.items():
            print(f"{pack:10} " + ", ".join(names))
        return
    names = []
    for w in a.what:
        if w.endswith(".py"):
            before = set(BOOK)
            PACK[0] = "own"
            sys.modules["sound_kit"] = sys.modules[__name__]
            spec = importlib.util.spec_from_file_location("own_sounds", w)
            spec.loader.exec_module(importlib.util.module_from_spec(spec))
            names += [n for n in BOOK if n not in before]
        elif w in packs:
            names += packs[w]
        elif w == "all":
            names += list(BOOK)
        elif w in BOOK:
            names.append(w)
        else:
            sys.exit(f"'{w}' is neither a pack nor a sound, see --list")
    os.makedirs(a.out, exist_ok=True)
    about = os.path.join(a.out, "sounds.json")
    book = json.load(open(about, encoding="utf8")) if os.path.exists(about) else {"sounds": {}}
    book["key"] = a.key
    ogg = shutil.which("ffmpeg") and not a.wav_only
    files = 0
    for name in dict.fromkeys(names):
        job = BOOK[name][0]
        entry = {"job": job, "loop": job in LOOPS, "files": []}
        for i, x in enumerate(make(name, a.n, a.key, a.seed)):
            file = f"{name}_{i + 1}" if (a.n or BOOK[name][1]) > 1 else name
            path = os.path.join(a.out, file + ".wav")
            store(path, x)
            if ogg:
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-c:a", "libvorbis", "-q:a", "6", path[:-3] + "ogg"], check=True)
            entry["files"].append(file)
            entry["seconds"] = round(len(x) / SR, 2)
            files += 1
        book["sounds"][name] = entry
    json.dump(book, open(about, "w", encoding="utf8"), indent=1)
    print(f"{files} files for {len(dict.fromkeys(names))} sounds in {a.out}/ (WAV{' and OGG' if ogg else ''}), key {a.key}")
    print(f"next: python sound_check.py {a.out}")


if __name__ == "__main__":
    main()

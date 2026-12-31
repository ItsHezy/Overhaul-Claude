"""Writes simple background music by rule: bar-exact loops without a seam, with separate tracks for layering.

    python music_kit.py --list
    python music_kit.py cozy --key D --out sounds              16 bars, whole mix and one file per track
    python music_kit.py action --bars 8 --bpm 150 --seed 3     another seed is another tune

Every version of one mood in the same key and tempo fits on top of the others. Use the key of your sound effects.
All tracks have the same length and start together, so the game can fade drums in when it gets exciting.
It is solid filler, not a hit: for the main theme of a game take a licensed track or a composer.
Needs numpy and scipy; ffmpeg for OGG. Check the result with sound_check.py.
"""
import argparse
import json
import os
import shutil
import subprocess

import numpy as np

from sound_check import JOBS, SR, loudness, store, true_peak
from sound_kit import KEYS, Session, band, click, drive, drop, fall, fm, high, layers, low, pluck, ring, ring_room, span, tone

# chords are steps of the scale (0 = home). Two progressions: one for the A parts, one for B
MOODS = {
    "cozy": dict(bpm=84, minor=False, a=[0, 4, 5, 3], b=[3, 4, 2, 5], swing=0.14, drums="soft", bass="round", chords="keys", lead="pluck", feel="calm", space=1.4),
    "tycoon": dict(bpm=108, minor=False, a=[0, 5, 3, 4], b=[3, 0, 3, 4], swing=0.06, drums="bounce", bass="bounce", chords="offbeat", lead="marimba", feel="bouncy", space=0.7),
    "menu": dict(bpm=96, minor=False, a=[0, 2, 3, 4], b=[5, 4, 3, 4], swing=0.0, drums="light", bass="round", chords="keys", lead="bell", feel="calm", space=1.6),
    "adventure": dict(bpm=116, minor=False, a=[0, 4, 3, 4], b=[5, 3, 0, 4], swing=0.0, drums="four", bass="drive", chords="strings", lead="flute", feel="bouncy", space=1.3),
    "action": dict(bpm=140, minor=True, a=[0, 5, 2, 6], b=[3, 5, 0, 6], swing=0.0, drums="drive", bass="drive", chords="stabs", lead="saw", feel="driving", space=0.8),
    "boss": dict(bpm=152, minor=True, a=[0, 0, 5, 6], b=[3, 3, 5, 4], swing=0.0, drums="toms", bass="drive", chords="stabs", lead="saw", feel="sparse", space=1.1),
    "mystery": dict(bpm=72, minor=True, a=[0, 5, 3, 0], b=[5, 6, 3, 4], swing=0.0, drums="none", bass="long", chords="strings", lead="bell", feel="sparse", space=3.0),
    "night": dict(bpm=66, minor=False, a=[0, 2, 5, 3], b=[3, 2, 1, 4], swing=0.1, drums="none", bass="long", chords="keys", lead="flute", feel="sparse", space=2.4),
}
# sixteen steps to the bar: x loud, o soft
DRUMS = {
    "none": {}, "soft": {"kick": "x.......o..x....", "rim": "....x.......x...", "shaker": "o.x.o.x.o.x.o.x."},
    "light": {"kick": "x.........x.....", "rim": "....x.......x...", "hat": "..o...o...o...o."},
    "bounce": {"kick": "x.....x.x.......", "clap": "....x.......x...", "hat": "..x...x...x...xo", "shaker": "oooooooooooooooo"},
    "four": {"kick": "x...x...x...x...", "clap": "....x.......x...", "hat": "..x...x...x...x.", "shaker": "o.o.o.o.o.o.o.o."},
    "drive": {"kick": "x..x..x.x..x....", "snare": "....x.......x..o", "hat": "x.x.x.x.x.x.x.x.", "shaker": "oooooooooooooooo"},
    "toms": {"kick": "x...x...x...x...", "snare": "....x.......x...", "tom": "..xo..xx..xo.xxx", "hat": "x...x...x...x..."},
}
# (start, length) in sixteenths over two bars
CELLS = {
    "calm": [[(0, 4), (4, 2), (6, 2), (8, 6), (16, 4), (20, 4), (24, 8)], [(0, 6), (6, 2), (8, 4), (12, 4), (16, 12)], [(2, 2), (4, 4), (8, 4), (14, 2), (16, 6), (22, 2), (24, 6)]],
    "bouncy": [[(0, 2), (3, 1), (4, 2), (6, 2), (10, 2), (12, 4), (16, 2), (19, 1), (20, 2), (22, 2), (24, 6)], [(0, 3), (3, 3), (6, 2), (8, 3), (11, 3), (14, 2), (16, 4), (20, 2), (24, 6)], [(2, 2), (4, 2), (6, 2), (8, 4), (14, 2), (16, 3), (19, 3), (22, 2), (24, 6)]],
    "driving": [[(0, 3), (3, 3), (6, 2), (8, 2), (10, 2), (12, 4), (16, 3), (19, 3), (22, 2), (24, 8)], [(0, 2), (2, 2), (4, 2), (8, 6), (16, 2), (18, 2), (20, 2), (24, 8)]],
    "sparse": [[(0, 8), (8, 4), (12, 4), (16, 14)], [(4, 4), (8, 8), (20, 4), (24, 8)], [(0, 6), (6, 10), (16, 6), (22, 8)]],
}


class Song:
    def __init__(self, mood, key, bars, bpm, seed):
        self.m = dict(MOODS[mood])
        self.bpm = bpm or self.m["bpm"]
        self.bars, self.key = bars, key
        self.s = Session(key, seed, 0, mood)
        self.r = self.s.r
        self.step = 60 / self.bpm / 4
        self.n = round(bars * 16 * self.step * SR)  # exactly on the bar
        self.scale = (0, 2, 3, 5, 7, 8, 10) if self.m["minor"] else (0, 2, 4, 5, 7, 9, 11)
        self.home = 48 + KEYS[key] - (12 if KEYS[key] > 7 else 0)
        self.track = {}

    def pitch(self, degree, octave=0):
        up, d = divmod(degree, 7)
        return self.home + 12 * (up + octave) + self.scale[d]

    @staticmethod
    def hz(midi):
        return 440 * 2 ** ((midi - 69) / 12)

    def put(self, name, at, x, gain=1.0, pan=0.0):
        """`at` in sixteenths. What rings over the end continues at the start, so the loop has no seam."""
        t = self.track.setdefault(name, np.zeros((self.n, 2)))
        odd = int(at) % 2
        a = int((at + self.m["swing"] * 2 * odd) * self.step * SR + self.r.normal(0, 0.003) * SR * (name != "drums"))
        x = x[:, None] if x.ndim == 1 else x
        side = np.array([np.sqrt(0.5 - pan / 2), np.sqrt(0.5 + pan / 2)]) * 1.414
        np.add.at(t, (a + np.arange(len(x))) % self.n, x * gain * side)

    def chord_at(self, bar):
        part = bar * 4 // self.bars  # A A B A
        return self.m["b" if part == 2 else "a"][bar % 4]

    def voicing(self, degree, last):
        """The same chord in the position closest to the previous one: hands move little, it sounds played."""
        best = None
        for turn in range(3):
            for octave in (0, 1, 2):
                tones = sorted(self.pitch(degree + k + (7 if i < turn else 0), octave) for i, k in enumerate((0, 2, 4)))
                middle = sum(tones) / 3
                cost = abs(middle - (sum(last) / 3 if last else 64)) + abs(middle - 64) * 0.4 + max(0, 56 - tones[0]) * 2
                if best is None or cost < best[0]:
                    best = (cost, tones)
        return best[1]

    # instruments
    def keys(self, f, long, loud):
        x = fm(f, 1.0, 1.1 * loud, long, long * 1.6)
        tine = fm(f * 4, 3.5, 0.6, min(long, 0.35))
        x[:len(tine)] += 0.07 * loud * tine
        return low(x, 3800)

    def strings(self, f, long):
        n = long * 1.15
        x = np.zeros((len(span(n)), 2))
        for side, d in ((0, 0.997), (1, 1.003), (0, 1.0015), (1, 0.9985)):
            x[:, side] += tone(f * d * (1 + 0.002 * np.sin(2 * np.pi * 4.7 * span(n) + 9 * d)), shape="saw", phase=self.r.random())
        t = span(n)
        env = np.minimum(t / (0.18 * long), 1) * np.minimum((n - t) / (0.2 * long), 1)
        return low(x, min(f * 5, 2600)) * env[:, None] * 0.4

    def lead(self, f, long, loud):
        kind = self.m["lead"]
        if kind == "pluck":
            x = pluck(self.s, f, max(long * 1.6, 0.6), 0.55)
            return x + 0.25 * tone(f, len(x) / SR)[:len(x)] * fall(len(x) / SR, 0.5)[:len(x)]
        if kind == "marimba":
            return ring(self.s, f, "marimba", 0.55) * 1.4
        if kind == "bell":
            return fm(f, 2.0, 1.2 * loud, max(long * 2, 1.4)) * 0.7
        t = span(long * 1.05)
        shake = 1 + 0.006 * np.sin(2 * np.pi * 5.2 * t) * np.clip(t / 0.25 - 0.6, 0, 1)
        env = np.minimum(t / (0.05 if kind == "flute" else 0.012), 1) * np.minimum((t[-1] - t) / 0.05, 1) * (0.75 + 0.25 * np.exp(-t * 5))
        if kind == "flute":
            air = band(self.r.standard_normal(len(t)), f * 0.9, f * 3) * 0.05
            return (tone(f * shake) + 0.25 * tone(2 * f * shake) + 0.08 * tone(3 * f * shake) + air) * env * 0.8
        return low(tone(f * shake, shape="saw") + tone(f * shake * 1.006, shape="saw"), 3200) * env * 0.4

    def drum(self, kind, loud):
        s = self.s
        noise = self.r.standard_normal(int(0.4 * SR)) * 0.33
        if kind == "kick":
            return layers((0, 0.9, drive(drop(150, 48, 0.24, 0.028), 1.8)), (0, 0.3, click(s, 3, 1200, 5000)), (0, 0.4, drop(420, 260, 0.04)))
        if kind == "snare":
            return layers((0, 1.3, high(noise, 1400) * fall(0.4, 0.17)), (0, 0.6, drop(240, 170, 0.12)))
        if kind == "clap":
            env = sum(np.roll(fall(0.4, 0.012 if k < 3 else 0.16), int(k * 0.011 * SR)) * (np.arange(len(noise)) >= int(k * 0.011 * SR)) for k in range(4))
            return band(noise, 900, 4200, 1) * env * 1.5
        if kind == "rim":
            return ring(s, 820, "wood", 0.06)
        if kind == "tom":
            return drive(drop(190 * (1 + 0.3 * self.r.random()), 85, 0.3), 1.6)
        if kind == "hat":
            return high(noise, 7000)[:int(0.12 * SR)] * fall(0.12, 0.06 if loud < 1 else 0.09)
        return band(noise, 4500, 9500, 1)[:int(0.09 * SR)] * fall(0.09, 0.07, 0.012)  # shaker

    # parts
    def play_drums(self):
        gain = {"kick": 0.75, "snare": 0.6, "clap": 0.45, "rim": 0.32, "tom": 0.5, "hat": 0.3, "shaker": 0.16}
        for kind, pattern in DRUMS[self.m["drums"]].items():
            for bar in range(self.bars):
                for i, c in enumerate(pattern):
                    last = bar % 8 == 7 and i >= 12 and kind in ("snare", "clap", "rim", "tom")  # a small fill every eight bars
                    if c == "." and not last:
                        continue
                    loud = (1.0 if c == "x" else 0.45) * self.r.uniform(0.85, 1.0)
                    self.put("drums", bar * 16 + i, self.drum(kind, loud), gain[kind] * loud * (0.5 + 0.12 * (i - 12) if last and c == "." else 1), {"hat": 0.25, "shaker": -0.3, "tom": 0.1}.get(kind, 0))

    def play_bass(self):
        kind = self.m["bass"]
        for bar in range(self.bars):
            root = self.pitch(self.chord_at(bar))
            root -= 12 if root > 53 else 0
            five = self.pitch(self.chord_at(bar) + 4)
            five -= 12 if five > 57 else 0
            hits = {"long": [(0, 15, root)], "round": [(0, 6, root), (8, 4, root), (12, 3, five)], "bounce": [(0, 3, root), (6, 2, root), (8, 3, five), (14, 2, root + 12)],
                    "drive": [(i, 2, root) for i in range(0, 14, 2)] + [(14, 2, five)]}[kind]
            for at, long, note in hits:
                n = long * self.step * 0.95
                f = self.hz(note - 12 if note > 47 else note)
                t = span(n)
                env = np.minimum(t / 0.006, 1) * np.minimum((n - t) / 0.025, 1) * np.exp(-t * (0.6 if kind == "long" else 2.2))
                x = drive(tone(f, n, "tri") * 0.9 + 0.35 * low(tone(f, n, "saw"), 700), 2.0) * env  # the overtones carry it on phones
                self.put("bass", bar * 16 + at, x, 0.5)

    def play_chords(self):
        last = None
        for bar in range(self.bars):
            last = tones = self.voicing(self.chord_at(bar), last)
            kind = self.m["chords"]
            for k, note in enumerate(tones):
                pan = (k - 1) * 0.3
                f = self.hz(note)
                if kind == "keys":
                    for at, long, loud in ((0, 10, 1.0), (10 if bar % 2 else 8, 6, 0.7)):
                        self.put("chords", bar * 16 + at + k * 0.12, self.keys(f, long * self.step * 1.2, loud), 0.17 * loud, pan)
                elif kind == "offbeat":
                    for at in (2, 6, 10, 14):
                        self.put("chords", bar * 16 + at, self.keys(f, 0.22, 1.2), 0.20, pan)
                elif kind == "stabs":
                    for at, loud in ((0, 1.0), (3, 0.8), (6, 0.9), (11, 0.7)):
                        x = low(tone(f, 0.22, "saw") + tone(f * 1.007, 0.22, "saw"), 2600) * fall(0.22, 0.26, 0.004)
                        self.put("chords", bar * 16 + at, x, 0.12 * loud, pan)
                if kind == "strings" or kind == "stabs":
                    self.put("chords", bar * 16, self.strings(f, 16 * self.step), 0.16 if kind == "strings" else 0.09, 0)

    def play_melody(self):
        """AABA from two short ideas. Strong beats land on notes of the chord, steps are small, one leap at most."""
        five = [0, 2, 3, 4, 6] if self.m["minor"] else [0, 1, 2, 4, 5]
        ladder = [d + 7 * o for o in range(-1, 3) for d in five]
        home = ladder.index(7)
        cells = CELLS[self.m["feel"]]

        def place(idea, bar):
            """The idea over the chords of this bar: what is long or on the beat moves to the nearest note of the chord."""
            out = []
            for (start, long), rung in idea:
                chord = [(self.chord_at(bar + start // 16) + k) % 7 for k in (0, 2, 4)]
                if start % 8 == 0 or long >= 6:
                    rung = min(range(len(ladder)), key=lambda i: (ladder[i] % 7 not in chord, abs(i - rung)))
                if bar + 2 == self.bars and start >= 24:  # the last note leads back to the start
                    rung = min((i for i, d in enumerate(ladder) if d % 7 == 4), key=lambda i: abs(i - rung))
                out.append((start, long, rung))
            return out

        def singable(notes):
            """Few repeated notes, small steps, one clear highest note."""
            line = [n[2] for n in notes]
            steps = [abs(p - q) for p, q in zip(line, line[1:])]
            again = sum(p == q == r for p, q, r in zip(line, line[1:], line[2:]))
            return len(set(line)) + 2 * (line.count(max(line)) == 1) - 3 * again - steps.count(0) - 2 * sum(max(0, d - 2) for d in steps)

        def idea(shift, bar):
            best = None
            for _ in range(80):
                cell = cells[self.r.integers(len(cells))]
                walk, at = [], home + shift + int(self.r.integers(-1, 3))
                for _ in cell:
                    walk.append(at)
                    at = int(np.clip(at + self.r.choice([-2, -1, -1, 1, 1, 2]), home - 2 + shift, home + 5 + shift))
                new = list(zip(cell, walk))
                worth = singable(place(new, bar)) + self.r.random()
                if best is None or worth > best[0]:
                    best = (worth, new)
            return best[1]
        half = self.bars // 2
        ideas = {"a": [idea(0, 0), idea(0, 2)], "b": [idea(2, half), idea(2, half + 2 if self.bars > 8 else half)]}
        for pair in range(half):
            bar = pair * 2
            part = "b" if bar * 4 // self.bars == 2 else "a"
            for start, long, rung in place(ideas[part][pair % 2], bar):
                loud = self.r.uniform(0.75, 1) * (1 if start % 4 == 0 else 0.8)
                self.put("melody", bar * 16 + start, self.lead(self.hz(self.pitch(ladder[rung], 1)), long * self.step, loud), 0.33 * loud, 0.08)

    def render(self):
        self.play_drums(), self.play_bass(), self.play_chords(), self.play_melody()
        space = self.m["space"]
        wet = {"drums": 0.05, "bass": 0.0, "chords": 0.18, "melody": 0.22}
        out = {k: ring_room(t, space, wet[k]) if wet[k] else t for k, t in self.track.items()}
        for k in out:
            out[k] = np.fft.irfft(np.fft.rfft(out[k], axis=0) * (np.fft.rfftfreq(self.n, 1 / SR) > 32)[:, None], self.n, axis=0)
        # each track at its place, measured, not guessed
        level = {"drums": -5, "bass": -6, "chords": -7, "melody": -2.5}
        for k in out:
            out[k] = out[k] * 10 ** ((level[k] - loudness(out[k], True)) / 20)
        mix = sum(out.values())
        want, top = JOBS["music"][:2]
        gain = 10 ** ((want - loudness(mix, True)) / 20)
        gain *= 10 ** (-max(true_peak(mix * gain) - (top - 0.2), 0) / 20)
        return mix * gain, {k: v * gain for k, v in out.items()}


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("mood", nargs="*", help="one or more moods, see --list")
    cli.add_argument("--list", action="store_true")
    cli.add_argument("--out", default="sounds")
    cli.add_argument("--key", default="C", choices=list(KEYS))
    cli.add_argument("--bars", type=int, default=16, choices=(4, 8, 16, 32))
    cli.add_argument("--bpm", type=float)
    cli.add_argument("--seed", type=int, default=0)
    cli.add_argument("--mix-only", action="store_true")
    a = cli.parse_args()
    if a.list or not a.mood:
        for name, m in MOODS.items():
            print(f"{name:10} {m['bpm']} bpm, {'minor' if m['minor'] else 'major'}, {m['chords']}, {m['lead']}, drums: {m['drums']}")
        return
    for mood in a.mood:
        if mood not in MOODS:
            cli.error(f"'{mood}' is not a mood, choose from {', '.join(MOODS)}")
    os.makedirs(a.out, exist_ok=True)
    about = os.path.join(a.out, "sounds.json")
    book = json.load(open(about, encoding="utf8")) if os.path.exists(about) else {"sounds": {}}
    for mood in a.mood:
        song = Song(mood, a.key, a.bars, a.bpm, a.seed)
        mix, tracks = song.render()
        for name, x in [(f"music_{mood}", mix)] + ([] if a.mix_only else [(f"track_{mood}_{k}", v) for k, v in tracks.items()]):
            path = os.path.join(a.out, name + ".wav")
            store(path, x)
            if shutil.which("ffmpeg"):
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-c:a", "libvorbis", "-q:a", "5", path[:-3] + "ogg"], check=True)
            book["sounds"][name] = {"job": "music" if name.startswith("music") else "track", "loop": True, "files": [name], "seconds": round(song.n / SR, 4), "bpm": song.bpm, "bars": a.bars, "key": a.key}
        print(f"music_{mood}: {a.bars} bars at {song.bpm:g} bpm in {a.key} {'minor' if song.m['minor'] else 'major'}, {song.n / SR:.3f} s" + ("" if a.mix_only else f", tracks: {', '.join(tracks)}"))
    json.dump(book, open(about, "w", encoding="utf8"), indent=1)
    print(f"next: python sound_check.py {a.out}")


if __name__ == "__main__":
    main()

"""Listens for you: measures sounds, says what is wrong with them and draws them into one picture.

    python sound_check.py sounds/                          every file in the folder
    python sound_check.py sounds/ --table                  with all numbers
    python sound_check.py mine.wav --ref good_coin.ogg     compared with a sound you like
    python sound_check.py sounds/ --fix                    writes trimmed copies at the right loudness into sounds/fixed

Finds: wrong loudness for the job, clipping, silence at the start, clicks at the ends and in loops, bare beeps, shrill sounds
that repeat often, sounds that vanish on phone speakers, variations that are all the same.
It cannot tell whether a sound is beautiful or fits. For that somebody has to listen.

The job comes from sounds.json (written by sound_kit.py) or from the name: ui_, coin, step_, hit, explosion, music_, wind ...
Reads WAV by itself, everything else through ffmpeg. Needs numpy, scipy and Pillow.
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys

import numpy as np
from scipy import signal
from scipy.io import wavfile

SR = 48000
# job: loudness (loudest 0.4 s, for beds the mean), highest peak, slowest start in ms (0 = any), longest length in s, plays often
JOBS = {
    "ui": (-22, -3, 40, 0.6, True), "hover": (-30, -8, 12, 0.3, True), "coin": (-20, -2, 12, 1.2, True),
    "reward": (-15, -1, 100, 6, False), "sting": (-13, -1, 0, 7, False), "riser": (-17, -1, 0, 6, False),
    "hit": (-16, -1, 8, 2.5, True), "boom": (-12, -1, 25, 6, False), "whoosh": (-22, -2, 0, 1.5, True),
    "step": (-27, -6, 12, 0.6, True), "world": (-20, -2, 0, 4, False), "voice": (-19, -2, 90, 4, True),
    "bed": (-30, -6, 0, 0, False), "machine": (-26, -4, 0, 0, False), "music": (-23, -2, 0, 0, False),
}
NAMES = [  # the name is cut into words first: CoinPickup_2 becomes _coin_pickup_
    (r"_hover", "hover"), (r"_(ui|click|toggle|confirm|deny|error|tab|button|type|pop)_", "ui"), (r"_(coin|gem|pickup|collect)", "coin"),
    (r"_(sting|jackpot|legend|epic)", "sting"), (r"_(riser|buildup)", "riser"), (r"_(level|reward|quest|unlock|purchase|win|star|stars|victory|respawn)_", "reward"),
    (r"_(explo|boom|blast)", "boom"), (r"_(whoosh|swing|dash|swoosh|jump)", "whoosh"), (r"_(step|foot|land_)", "step"),
    (r"_(hit|punch|impact|clash|slash|shot|shoot|laser|gun|zap)", "hit"), (r"_(music|theme|song)", "music"), (r"_(engine|motor|machine|hum_|propeller)", "machine"),
    (r"_(wind|rain|sea|ocean|stream|waterfall|fire|campfire|birds|crickets|cave|crowd|ambience|ambient|forest|night)_", "bed"), (r"_(voice|pet|creature|monster|growl|hurt)_", "voice"),
]


# files ------------------------------------------------------------------------------------------------------------
def load(path):
    """Samples as (n, channels) between -1 and 1, at 48 kHz."""
    if path.lower().endswith(".wav"):
        try:
            rate, data = wavfile.read(path)
            if data.dtype.kind in "iu":
                data = (data.astype(np.float64) - (128 if data.dtype == np.uint8 else 0)) / {1: 128, 2: 32768, 4: 2147483648}[data.dtype.itemsize]
            data = np.atleast_2d(data.astype(np.float64).T).T
            if rate != SR:
                g = math.gcd(rate, SR)
                data = signal.resample_poly(data, SR // g, rate // g, axis=0)
            return data
        except ValueError:
            pass
    run = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True)
    if run.returncode:
        raise ValueError(run.stderr.decode()[:200])
    data = np.frombuffer(run.stdout, np.float32).reshape(-1, 2).astype(np.float64)
    return data[:, :1] if np.abs(data[:, 0] - data[:, 1]).max() < 1e-4 else data


def store(path, data):
    data = np.asarray(data, np.float64)
    noise = (np.random.default_rng(0).random(data.shape) - np.random.default_rng(1).random(data.shape)) / 32768
    wavfile.write(path, SR, (np.clip(data + noise * (np.abs(data) > 0), -1, 1) * 32767).astype(np.int16))


# numbers ----------------------------------------------------------------------------------------------------------
def weighted(x):
    """K weighting of ITU-R BS.1770 at 48 kHz: roughly how loud the ear finds each frequency."""
    y = signal.lfilter([1.53512485958697, -2.69169618940638, 1.19839281085285], [1, -1.69065929318241, 0.73248077421585], x, axis=0)
    return signal.lfilter([1, -2, 1], [1, -1.99004745483398, 0.99007225036621], y, axis=0)


def momentary(x, window=0.4):
    """Loudness of every 0.4 s window in LUFS. Short sounds are filled up with silence, as the ear does."""
    n = int(window * SR)
    power = (weighted(np.vstack([np.zeros((n, x.shape[1])), x, np.zeros((n, x.shape[1]))])) ** 2).sum(1)
    if x.shape[1] == 1:
        power = power * 2  # one channel comes out of both speakers
    total = np.concatenate([[0], np.cumsum(power)])
    at = np.arange(0, len(total) - n, SR // 100)
    return -0.691 + 10 * np.log10(np.maximum((total[at + n] - total[at]) / n, 1e-12))


def loudness(x, bed=False):
    m = momentary(x)
    if not bed:
        return float(m.max())
    n = 40
    m = m[n:-n] if len(m) > 3 * n else m
    m = m[m > -70] if (m > -70).any() else m
    return float(10 * np.log10(np.mean(10 ** (m / 10))))


def true_peak(x):
    return float(20 * np.log10(max(np.abs(signal.resample_poly(x, 4, 1, axis=0)).max(), np.abs(x).max(), 1e-9)))


def phone(x):
    """What a small speaker leaves over: nearly nothing below 350 Hz."""
    return signal.sosfilt(signal.butter(3, [350, 10000], "bandpass", fs=SR, output="sos"), x, axis=0)


def spectrum(x):
    mono = x.mean(1)
    n = max(4096, 2 ** math.ceil(math.log2(max(len(mono), 2))))
    return np.fft.rfftfreq(n, 1 / SR), np.abs(np.fft.rfft(mono, n)) ** 2


def band(f, p, low, high):
    return float(p[(f >= low) & (f < high)].sum() / max(p.sum(), 1e-20))


def mel_shape(x, bands=40):
    f, p = spectrum(x)
    edges = np.geomspace(60, 16000, bands + 1)
    e = np.array([p[(f >= a) & (f < b)].sum() for a, b in zip(edges, edges[1:])])
    n = 24
    mono = np.abs(x.mean(1))
    env = np.array([c.max() if len(c) else 0 for c in np.array_split(mono, n)])
    return 10 * np.log10(e / max(e.max(), 1e-20) + 1e-5), env / max(env.max(), 1e-9)


def measure(x, bed=False):
    mono = x.mean(1)
    level = np.abs(x).max(1)
    top = level.max()
    if top < 1e-5:
        return {"silent": True}
    soft = signal.sosfilt(signal.butter(2, 400, fs=SR, output="sos"), level)
    soft_top = soft.max()
    first = int(np.argmax(level > top * 10 ** (-40 / 20)))
    rise = int(np.argmax(soft > soft_top * 0.35)) - int(np.argmax(soft > soft_top * 0.1))  # until the first real hit, not the loudest
    after = soft[int(np.argmax(soft)):]
    fall = np.nonzero(after > soft_top * 0.1)[0]
    f, p = spectrum(x)
    loud = 1.0 / (1 + (f / 60 + 1e-9) ** -4) * (f < 16000)
    q = p * loud
    peak_at = f[np.argmax(q)]
    m = {
        "silent": False, "length": len(x) / SR, "loud": loudness(x, bed), "peak": true_peak(x), "head": first / SR * 1000, "attack": rise / SR * 1000,
        "decay": (fall[-1] if len(fall) else 0) / SR * 1000, "centre": float((f * q).sum() / max(q.sum(), 1e-20)), "dc": float(abs(mono.mean())),
        "sub": band(f, p, 0, 90), "low": band(f, p, 90, 350), "mid": band(f, p, 350, 2000), "shrill": band(f, p, 2300, 5500), "air": band(f, p, 5500, 20000),
        "one_tone": band(f, q, peak_at * 0.97, peak_at * 1.03) if q.sum() else 0, "tone_at": float(peak_at),
        "phone_loss": loudness(x, bed) - loudness(phone(x), bed),
        "start_step": float(np.abs(x[:3]).max()), "end_step": float(np.abs(x[-3:]).max()),
    }
    if x.shape[1] > 1:
        m["mono_loss"] = float(10 * np.log10(max((x ** 2).mean(), 1e-12) / max((mono ** 2).mean(), 1e-12)))
    return m


def seam(x):
    """How much louder the jump from the end to the start is than the usual step from sample to sample."""
    d = np.abs(np.diff(x[:, 0]))
    usual = np.percentile(d, 99.5)
    a, b = x[-int(0.2 * SR):], x[:int(0.2 * SR)]
    level = 10 * np.log10(max((a ** 2).mean(), 1e-12) / max((b ** 2).mean(), 1e-12))
    alive = np.nonzero(np.abs(x).max(1) > 1e-4)[0]
    gap = (alive[0] + len(x) - 1 - alive[-1]) / SR * 1000 if len(alive) else 0
    return float(abs(x[0, 0] - x[-1, 0]) / max(usual, 1e-6)), float(level), float(gap)


def job_of(name):
    words = "_" + re.sub(r"[^a-z]+", "_", re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", name).lower()).strip("_") + "_"
    for pattern, job in NAMES:
        if re.search(pattern, words):
            return job
    return "world"


def judge(m, job, x, loops):
    if m["silent"]:
        return ["silent, there is nothing in this file"]
    want, top, attack, longest, often = JOBS[job]
    out = []
    say = out.append
    off = m["loud"] - want
    if abs(off) > (5 if loops else 3.5):
        say(f"{abs(off):.0f} dB too {'loud' if off > 0 else 'quiet'} for this job ({m['loud']:.0f} instead of {want})")
    if m["peak"] > max(top, -1) + 0.6:
        say(f"peak at {m['peak']:.1f} dB, it can distort. Keep it below {top}")
    if m["head"] > 12 and not loops and job != "riser":
        say(f"{m['head']:.0f} ms of silence before it starts, the player feels that as delay")
    if attack and m["attack"] > attack:
        say(f"slow start ({m['attack']:.0f} ms), it has no hit. Add a short noise or click in front")
    if longest and m["length"] > longest * 1.6:
        say(f"{m['length']:.1f} s long, more than {longest:g} s gets in the way")
    if not loops and m["start_step"] > 0.05:
        say("starts with a jump, that clicks. Fade in over 1 ms")
    if not loops and m["end_step"] > 0.01:
        say("cut off at the end, that clicks. Fade out over 10-30 ms")
    if m["dc"] > 0.004:
        say("shifted away from zero (DC), high-pass it at 25 Hz")
    if m["one_tone"] > 0.93 and job not in ("bed", "machine", "music", "hover"):
        say(f"a bare beep: {m['one_tone']:.0%} of it is one tone at {m['tone_at']:.0f} Hz. Add a click, overtones and a tail")
    if often and m["shrill"] > 0.72:
        say(f"shrill: {m['shrill']:.0%} lies at 2.3-5.5 kHz, where the ear hurts first. Lower it or cut 3 dB at 3.2 kHz")
    if m["phone_loss"] > 7:
        say(f"loses {m['phone_loss']:.0f} dB on a phone speaker. Add overtones or a knock at 400-900 Hz")
    if m.get("mono_loss", 0) > 3:
        say("left and right cancel each other in mono, make it narrower")
    if loops:
        jump, step, gap = seam(x)
        if jump > 3 or (abs(step) > 4 and job != "music"):  # music may start with a loud first beat
            say(f"the loop has a seam (jump {jump:.0f} times the usual step, {step:+.0f} dB). Cross-fade the end into the start")
        if gap > 15:
            say(f"{gap:.0f} ms of silence between end and start, MP3 does that. Use OGG or WAV and cut on the beat")
    return out


# picture ----------------------------------------------------------------------------------------------------------
def heat(v):
    """Dark blue, violet, orange, light yellow."""
    stops = np.array([[8, 8, 26], [70, 22, 110], [190, 55, 84], [249, 142, 40], [252, 252, 190]], float)
    v = np.clip(v, 0, 1) * 4
    i = np.minimum(v.astype(int), 3)
    return stops[i] + (stops[i + 1] - stops[i]) * (v - i)[..., None]


def tile(x, w, h):
    """Upper third: outline over time. Below: which frequencies sound when, 60 Hz at the bottom, 16 kHz at the top."""
    mono = x.mean(1)
    up = h // 3
    out = np.full((h, w, 3), 18.0)
    parts = np.array_split(mono, w)
    top = max(np.abs(mono).max(), 1e-6)
    for i, c in enumerate(parts):
        if len(c):
            a, b = int(up / 2 - c.max() / top * (up / 2 - 2)), int(up / 2 - c.min() / top * (up / 2 - 2))
            out[a:b + 1, i] = (120, 210, 230)
    size = 2048 if len(mono) > SR * 0.5 else 1024
    pad = np.pad(mono, (size // 2, size // 2))
    at = np.linspace(0, max(len(mono) - 1, 1), w).astype(int)
    frames = np.stack([pad[i:i + size] for i in at]) * np.hanning(size)
    p = np.abs(np.fft.rfft(frames, axis=1)) ** 2
    f = np.fft.rfftfreq(size, 1 / SR)
    rows = np.geomspace(16000, 60, h - up - 1)
    pick = np.array([p[:, max(1, np.searchsorted(f, r / 1.03)):max(2, np.searchsorted(f, r * 1.03) + 1)].max(1) for r in rows])
    db = 10 * np.log10(pick / max(pick.max(), 1e-20) + 1e-9)
    out[up + 1:] = heat(1 + db / 70)
    for r in (200, 1000, 5000):
        y = up + 1 + int(np.argmin(np.abs(rows - r)))
        out[y, ::6] = (150, 150, 170)
    return out


def sheet(items, path, cols=None):
    from PIL import Image, ImageDraw
    cols = cols or min(6, max(1, math.ceil(math.sqrt(len(items) * 1.3))))
    w, h, text = 176, 120, 24
    rows = math.ceil(len(items) / cols)
    picture = Image.new("RGB", (cols * (w + 6) + 6, rows * (h + text + 6) + 6), (34, 36, 44))
    pen = ImageDraw.Draw(picture)
    for i, (name, x, m, bad) in enumerate(items):
        px, py = 6 + i % cols * (w + 6), 6 + i // cols * (h + text + 6)
        picture.paste(Image.fromarray(tile(x, w, h).astype(np.uint8)), (px, py + text))
        pen.text((px, py), name[:28], fill=(255, 150, 120) if bad else (235, 235, 240))
        if not m["silent"]:
            pen.text((px, py + 11), f"{m['length']:.2f}s {m['loud']:.0f}LU {m['centre'] / 1000:.1f}k", fill=(160, 165, 180))
    picture.save(path)
    return picture.size


# ------------------------------------------------------------------------------------------------------------------
def collect(target):
    if os.path.isfile(target):
        return [target], {}
    files = sorted(os.path.join(target, f) for f in os.listdir(target) if f.lower().endswith((".wav", ".ogg", ".mp3", ".flac", ".opus")))
    stems = {}
    for f in files:  # the same sound as WAV and OGG is checked once
        stems.setdefault(os.path.splitext(f)[0], f)
    about = os.path.join(target, "sounds.json")
    return list(stems.values()), json.load(open(about, encoding="utf8")).get("sounds", {}) if os.path.exists(about) else {}


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("target")
    cli.add_argument("--ref")
    cli.add_argument("--table", action="store_true")
    cli.add_argument("--fix", action="store_true")
    cli.add_argument("--job", choices=sorted(JOBS), help="for all files, if the names say nothing")
    cli.add_argument("--picture", default="")
    a = cli.parse_args()
    files, about = collect(a.target)
    if not files:
        sys.exit("no sounds found")
    items, groups, problems = [], {}, 0
    print("== SOUNDS ==")
    lines = []
    for path in files:
        name = os.path.splitext(os.path.basename(path))[0]
        base = re.sub(r"_\d+$", "", name)
        info = about.get(base, {})
        job = a.job or info.get("job") or job_of(base)
        if job == "track" or base.startswith("track_"):
            continue  # one track alone is meant to be quieter, music_... is the whole
        loops = info.get("loop", job in ("bed", "machine", "music"))
        try:
            x = load(path)
        except (ValueError, OSError) as problem:
            lines.append(f"- {name}: cannot be read, {problem}")
            problems += 1
            continue
        m = measure(x, bed=loops)
        bad = judge(m, job, x, loops)
        problems += len(bad)
        items.append((name, x, m, bad))
        groups.setdefault(base, []).append((name, x, job))
        lines += [f"- {name} ({job}): {b}" for b in bad]
        if a.table and not m["silent"]:
            print(f"  {name:22} {job:8} {m['length']:5.2f}s {m['loud']:6.1f} LUFS peak {m['peak']:5.1f} attack {m['attack']:4.0f}ms centre {m['centre']:5.0f}Hz "
                  f"sub {m['sub']:3.0%} low {m['low']:3.0%} mid {m['mid']:3.0%} shrill {m['shrill']:3.0%} air {m['air']:3.0%} phone -{m['phone_loss']:.0f}")
        if a.fix and not m["silent"]:
            want, top = JOBS[job][:2]
            y = x if loops else x[max(0, int(m["head"] / 1000 * SR) - 48):]
            y = y - y.mean(0)
            y = y * 10 ** ((want - loudness(y, loops)) / 20)
            over = true_peak(y) - max(top, -1)
            y = y * 10 ** (-max(over, 0) / 20)
            if not loops:
                n = min(48, len(y) // 4)
                y[:n] *= np.linspace(0, 1, n)[:, None]
                n = min(960, len(y) // 4)
                y[-n:] *= np.linspace(1, 0, n)[:, None] ** 2
            os.makedirs(os.path.join(os.path.dirname(path), "fixed"), exist_ok=True)
            store(os.path.join(os.path.dirname(path), "fixed", name + ".wav"), y)
    for base, group in groups.items():
        job = group[0][2]
        if len(group) > 1:
            shapes = [mel_shape(x) for _, x, _ in group]
            gaps = [np.abs(p[0] - q[0]).mean() + np.abs(p[1] - q[1]).mean() * 20 for i, p in enumerate(shapes) for q in shapes[i + 1:]]
            if min(gaps) < 0.35:
                lines.append(f"- {base}: at least two of the {len(group)} variations are practically the same")
                problems += 1
            elif max(gaps) > 16:
                lines.append(f"- {base}: the variations differ so much that they sound like different things")
                problems += 1
        elif JOBS[job][4] and job in ("step", "coin", "hit", "whoosh") and len(files) > 1:
            lines.append(f"- {base}: only one version of a sound that plays all the time. Make 3-6")
            problems += 1
    print(f"{len(items)} files, {len(groups)} sounds, " + (f"{problems} things to look at:" if problems else "nothing wrong in the numbers"))
    if lines:
        print("\n".join(lines[:40]) + (f"\n- and {len(lines) - 40} more" if len(lines) > 40 else ""))
    if a.ref:
        good = load(a.ref)
        for name, x, m, _ in items[:6]:
            r = measure(good)
            print(f"{name} against {os.path.basename(a.ref)}:")
            for key, unit, scale in (("length", "s", 1), ("attack", "ms", 1), ("decay", "ms", 1), ("centre", "Hz", 1), ("sub", "%", 100), ("low", "%", 100), ("mid", "%", 100), ("shrill", "%", 100), ("air", "%", 100)):
                u, v = m[key] * scale, r[key] * scale
                far = abs(u - v) > (12 if unit == "%" else 0.35 * max(v, 1e-6))
                print(f"  {key:7} {u:8.2f} {unit:2} reference {v:8.2f}{'   <- ' + ('more' if u < v else 'less') if far else ''}")
    path = a.picture or os.path.join(a.target if os.path.isdir(a.target) else os.path.dirname(a.target) or ".", "sound_sheet.png")
    size = sheet(items[:48], path)
    print(f"picture: {path} ({size[0]}x{size[1]}, about {math.ceil(size[0] / 28) * math.ceil(size[1] / 28)} tokens)" + (" with the first 48" if len(items) > 48 else ""))


if __name__ == "__main__":
    main()

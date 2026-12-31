"""Skies as pictures: makes HDRI panoramas, cuts them into the six Roblox faces, takes the sun out as a real light, checks them.

    python sky_tools.py make sky.hdr --time golden --clouds 0.4          noon, morning, golden, sunset, dusk, night, overcast
    python sky_tools.py make sky.hdr --time noon --look clean            painted style for stud, pixel and stylized games
    python sky_tools.py faces sky.hdr --out faces --size 1024            six PNG for the Roblox Sky object. --layout cube for other engines
    python sky_tools.py sun studio.hdr --out studio_nosun.hdr            sun out of the picture, its direction, colour and strength as numbers
    python sky_tools.py check any.hdr                                    range, burnt sun, seam, poles, sharpness, sun direction

Values are scaled so that 1.0 is a white sheet lying in the open. Reads .hdr, .png, .jpg. Needs numpy and Pillow.
In a panorama the middle of the picture is "ahead", right of it is right. Numbers for the light are given for the common engines.
"""
import argparse
import math
import os

import numpy as np
from PIL import Image

LUMA = np.array([0.2126, 0.7152, 0.0722])


# files ------------------------------------------------------------------------------------------------------------
def write_hdr(path, rgb, look="real"):
    """Radiance RGBE, one format every engine reads. Runs are not packed, that keeps it simple and safe."""
    h, w = rgb.shape[:2]
    rgb = np.maximum(rgb, 0).astype(np.float64)
    top = rgb.max(2)
    mantissa, power = np.frexp(top)
    scale = np.where(top > 1e-32, mantissa * 256 / np.maximum(top, 1e-32), 0)
    out = np.zeros((h, w, 4), np.uint8)
    out[..., :3] = np.clip(rgb * scale[..., None], 0, 255)
    out[..., 3] = np.where(top > 1e-32, power + 128, 0)
    with open(path, "wb") as f:
        f.write(f"#?RADIANCE\n# look={look}\nFORMAT=32-bit_rle_rgbe\n\n".encode() + f"-Y {h} +X {w}\n".encode())
        f.write(out.tobytes())


def _read_hdr(path):
    data = open(path, "rb").read()
    head, _, rest = data.partition(b"\n\n")
    line, _, body = rest.partition(b"\n")
    parts = line.split()
    h, w = int(parts[1]), int(parts[3])
    raw = np.frombuffer(body, np.uint8)
    if len(raw) == h * w * 4 and not (raw[0] == 2 and raw[1] == 2 and raw[2] * 256 + raw[3] == w):
        px = raw.reshape(h, w, 4)
    else:
        px = np.zeros((h, w, 4), np.uint8)
        at = 0
        for y in range(h):
            at += 4
            for c in range(4):
                x = 0
                while x < w:
                    n = int(raw[at])
                    if n > 128:
                        px[y, x:x + n - 128, c] = raw[at + 1]
                        x += n - 128
                        at += 2
                    else:
                        px[y, x:x + n, c] = raw[at + 1:at + 1 + n]
                        x += n
                        at += n + 1
    e = px[..., 3].astype(int)
    return px[..., :3] * np.where(e > 0, np.ldexp(1.0, e - 136), 0)[..., None]


def read(path):
    """Linear light. Ordinary pictures come back between 0 and 1."""
    if path.lower().endswith(".hdr"):
        return _read_hdr(path), True
    x = np.asarray(Image.open(path).convert("RGB"), float) / 255
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4), False


def to_screen(rgb, exposure=0.0):
    """Soft shoulder, so that the glow around the sun does not turn into a white hole."""
    x = np.maximum(rgb, 0) * 2 ** exposure
    y = (x @ LUMA)[..., None]
    squeezed = y * (1 + y / 9.0) / (1 + y)
    x = x / np.maximum(y, 1e-9) * squeezed
    over = np.maximum(x.max(-1, keepdims=True), 1)
    x = np.clip(x / over + (1 - 1 / over) * 0.35, 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)


def auto(rgb):
    """Exposure for a pleasant background. The .hdr keeps its real values."""
    y = rgb[: rgb.shape[0] // 2] @ LUMA
    return float(np.clip(math.log2(0.62 / max(np.percentile(y, 55), 1e-4)), -2.0, 2.2))


def painted(path):
    """Skies in the clean look have their colours on purpose, they go into the PNG as they are."""
    return path.lower().endswith(".hdr") and b"look=clean" in open(path, "rb").read(200)


def write_png(path, rgb, exposure=0.0, seed=0, flat=False):
    if flat:
        x = np.clip(np.asarray(rgb, float) * 2 ** exposure, 0, 1)
        x = np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055) * 255
    else:
        x = to_screen(rgb, exposure) * 255
    x += np.random.default_rng(seed).triangular(-1, 0, 1, x.shape[:2])[..., None]  # noise of one step, or the sky shows stripes
    Image.fromarray(np.clip(np.round(x), 0, 255).astype(np.uint8)).save(path)


# directions: x right, y up, z ahead -------------------------------------------------------------------------------
def directions(w, h):
    side = (np.arange(w) + 0.5) / w * 2 * np.pi - np.pi
    up = np.pi / 2 - (np.arange(h) + 0.5) / h * np.pi
    return np.stack([np.sin(side)[None] * np.cos(up)[:, None], np.repeat(np.sin(up)[:, None], w, 1), np.cos(side)[None] * np.cos(up)[:, None]], 2)


def lookup(picture, d):
    h, w = picture.shape[:2]
    x = (np.arctan2(d[..., 0], d[..., 2]) / (2 * np.pi) + 0.5) * w - 0.5
    y = (0.5 - np.arcsin(np.clip(d[..., 1], -1, 1)) / np.pi) * h - 0.5
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    ya, yb = np.clip(y0, 0, h - 1), np.clip(y0 + 1, 0, h - 1)
    a, b = picture[ya, x0 % w], picture[ya, (x0 + 1) % w]
    c, e = picture[yb, x0 % w], picture[yb, (x0 + 1) % w]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + e * fx) * fy


# air: Rayleigh, Mie and ozone, second and later bounces as in Hillaire 2020 -----------------------------------------
EARTH, TOP = 6360e3, 6460e3
RAYLEIGH, OZONE = np.array([5.802e-6, 13.558e-6, 33.1e-6]), np.array([0.650e-6, 1.881e-6, 0.085e-6])


def _air(height, dust):
    r = np.exp(-height / 8000)[..., None] * RAYLEIGH
    m = (np.exp(-height / 1200) * 3.996e-6 * dust)[..., None]
    o = np.maximum(0, 1 - np.abs(height - 25000) / 15000)[..., None] * OZONE
    return r, m, r + m * 1.11 + o


def _way(height, up):
    """Length of the path to the top of the air, or to the ground."""
    r = EARTH + height
    b = r * up
    top = -b + np.sqrt(np.maximum(b * b - r * r + TOP * TOP, 0))
    ground = b * b - r * r + EARTH * EARTH
    hits = (ground >= 0) & (b < 0)
    return np.where(hits, -b - np.sqrt(np.maximum(ground, 0)), top), hits


def _clear(height, up, dust, steps=32):
    """How much sunlight gets through from the top."""
    length, hits = _way(height, up)
    out = np.zeros((*np.broadcast(height, up).shape, 3))
    for i in range(steps):
        t = length * (i + 0.5) / steps
        h = np.sqrt((EARTH + height) ** 2 + t * t + 2 * (EARTH + height) * t * up) - EARTH
        out += _air(np.maximum(h, 0), dust)[2] * (length / steps)[..., None]
    return np.exp(-out) * (~hits)[..., None]


class Air:
    def __init__(self, dust):
        self.dust = dust
        self.hs = np.linspace(0, 1, 32) ** 2 * (TOP - EARTH)
        self.ups = np.linspace(-0.3, 1, 96)
        self.table = _clear(self.hs[:, None] + 1.0, self.ups[None], dust)
        # what bounces more than once, nearly even from all sides
        self.sh, self.su = np.linspace(0, 1, 10) ** 2 * (TOP - EARTH) * 0.999, np.linspace(-0.3, 1, 28)
        n = 64
        k = np.arange(n) + 0.5
        cos, turn = 1 - 2 * k / n, np.pi * (1 + 5 ** 0.5) * k
        second, again = np.zeros((10, 28, 3)), np.zeros((10, 28, 3))
        for c, t in zip(cos, turn):
            s = math.sqrt(1 - c * c)
            length, hits = _way(self.sh[:, None] + 1.0, np.full((10, 28), c))
            through = np.ones((10, 28, 3))
            for i in range(16):
                step = length / 16
                at = step * (i + 0.5)
                r0 = EARTH + self.sh[:, None] + 1.0
                h = np.sqrt(r0 ** 2 + at ** 2 + 2 * r0 * at * c) - EARTH
                sun = (r0 * self.su[None] + at * (c * self.su[None] + s * math.cos(t) * np.sqrt(np.maximum(1 - self.su[None] ** 2, 0)))) / (h + EARTH)
                r, m, lost = _air(np.maximum(h, 0), dust)
                part = (1 - np.exp(-lost * step[..., None])) / np.maximum(lost, 1e-12)
                second += through * (r + m) * part * self.sun(h, sun) / (4 * np.pi) / n
                again += through * (r + m) * part / n
                through = through * np.exp(-lost * step[..., None])
            lit = np.maximum(self.su[None], 0)[..., None] * self.sun(np.zeros((10, 28)), np.broadcast_to(self.su, (10, 28)))
            second += through * hits[..., None] * lit * 0.3 / np.pi / n
        self.many = second / (1 - np.minimum(again, 0.95))

    def sun(self, h, up):
        a = np.sqrt(np.clip(h / (TOP - EARTH), 0, 1)) * 31
        b = np.clip((up + 0.3) / 1.3, 0, 1) * 95
        return _grid(self.table, a, b)

    def sky(self, d, sun, steps=40):
        up = d[..., 1]
        towards = d @ sun
        length, _ = _way(np.full(up.shape, 200.0), up)
        out, through = np.zeros((*up.shape, 3)), np.ones((*up.shape, 3))
        phase_r = 3 / (16 * np.pi) * (1 + towards ** 2)
        g = 0.8
        phase_m = 3 / (8 * np.pi) * (1 - g * g) * (1 + towards ** 2) / ((2 + g * g) * (1 + g * g - 2 * g * towards) ** 1.5)
        last = np.zeros(up.shape)
        for i in range(steps):
            now = length * ((i + 1) / steps) ** 2
            step, at = now - last, (now + last) / 2
            last = now
            r0 = EARTH + 200.0
            h = np.sqrt(r0 ** 2 + at ** 2 + 2 * r0 * at * up) - EARTH
            su = (r0 * sun[1] + at * towards) / (h + EARTH)
            r, m, lost = _air(np.maximum(h, 0), self.dust)
            many = _grid(self.many, np.sqrt(np.clip(h / (TOP - EARTH), 0, 1)) * 9, np.clip((su + 0.3) / 1.3, 0, 1) * 27)
            glow = self.sun(h, su) * (r * phase_r[..., None] + m * phase_m[..., None]) + many * (r + m)
            out += through * glow * (1 - np.exp(-lost * step[..., None])) / np.maximum(lost, 1e-12)
            through *= np.exp(-lost * step[..., None])
        return out


def _grid(t, a, b):
    a0, b0 = np.clip(a.astype(int), 0, t.shape[0] - 2), np.clip(b.astype(int), 0, t.shape[1] - 2)
    fa, fb = (a - a0)[..., None], (b - b0)[..., None]
    return (t[a0, b0] * (1 - fb) + t[a0, b0 + 1] * fb) * (1 - fa) + (t[a0 + 1, b0] * (1 - fb) + t[a0 + 1, b0 + 1] * fb) * fa


# clouds -----------------------------------------------------------------------------------------------------------
class Noise:
    def __init__(self, seed):
        r = np.random.default_rng(seed)
        self.p = np.tile(r.permutation(256), 3)
        a = r.random(256) * 2 * np.pi
        self.g = np.stack([np.cos(a), np.sin(a)], 1)

    def at(self, x, y):
        xi, yi = np.floor(x).astype(int), np.floor(y).astype(int)
        fx, fy = x - xi, y - yi
        u, v = fx ** 3 * (fx * (fx * 6 - 15) + 10), fy ** 3 * (fy * (fy * 6 - 15) + 10)

        def corner(i, j):
            g = self.g[self.p[self.p[(xi + i) & 255] + ((yi + j) & 255)]]
            return g[..., 0] * (fx - i) + g[..., 1] * (fy - j)
        return ((corner(0, 0) * (1 - u) + corner(1, 0) * u) * (1 - v) + (corner(0, 1) * (1 - u) + corner(1, 1) * u) * v) * 1.4

    def layers(self, x, y, n=5, soft=0.5):
        out, k, total = 0, 1.0, 0
        for i in range(n):
            out = out + self.at(x * 2 ** i + 17 * i, y * 2 ** i - 9 * i) * k
            total += k
            k *= soft
        return out / total


def clouds(d, sun, cover, seed, clean=False):
    """Thickness and light of one layer of clouds. Seen flat at the horizon and round overhead, like real ones."""
    n = Noise(seed)
    up = d[..., 1]
    see = up > 0.015
    reach = 1 / np.maximum(up + 0.055, 0.03)                    # the layer bends down with the earth
    x, y = d[..., 0] * reach * 0.62, d[..., 2] * reach * 0.62
    wx, wy = n.layers(x * 0.7 + 40, y * 0.7, 3) * 0.55, n.layers(x * 0.7, y * 0.7 + 40, 3) * 0.55
    detail = 3 if clean else 6

    def body(ax, ay, k):
        big = n.layers(ax + wx, ay + wy, k, 0.52 if not clean else 0.4)
        puffs = 1 - np.abs(n.layers(ax * 2.3 + wx, ay * 2.3 + wy, max(k - 2, 2), 0.5)) * 1.7
        return big * 0.75 + puffs * 0.25
    raw = body(x, y, detail)
    edge = np.quantile(raw[see & (up < 0.9)][::37], 1 - np.clip(cover, 0.02, 0.98))
    sharp = 14 if clean else 4.2
    thick = np.clip((raw - edge) * sharp, 0, 1)
    flat = np.array([sun[0], sun[2]]) / max(np.hypot(sun[0], sun[2]), 1e-3) * (0.07 + 0.10 * (1 - max(sun[1], 0)))
    shade = np.zeros_like(raw)
    for i in range(1, 5):                                      # how much cloud lies between here and the sun
        shade += np.clip((body(x + flat[0] * i * 0.7, y + flat[1] * i * 0.7, max(detail - 2, 2)) - edge) * sharp, 0, 1) / 4
    alpha = thick ** (0.6 if clean else 0.9) * np.clip((up - 0.015) / 0.05, 0, 1) * see
    return alpha, np.exp(-2.4 * shade * (0.6 + 0.4 * thick)), thick


def puffs(d, sun, cover, seed):
    """Painted heaps for stylized games: round tops, flat base, three soft tones. Rows get smaller and paler towards the horizon."""
    r = np.random.default_rng(seed + 11)
    az, el = np.arctan2(d[..., 0], d[..., 2]), np.arcsin(np.clip(d[..., 1], -1, 1))
    high = np.full(az.shape, -1.0)
    tone, pale, alpha = np.zeros(az.shape), np.zeros(az.shape), np.zeros(az.shape)
    sun_az, sun_el = math.atan2(sun[0], sun[2]), math.asin(sun[1])
    rows = [(4, 0.36, 26), (9, 0.68, 16), (17, 1.05, 10), (30, 1.45, 6)]
    for base, scale, count in rows:                              # far rows first, near ones cover them
        for k in range(max(1, round(count * cover * 1.7))):
            ca = (k + r.uniform(-0.38, 0.38)) / max(1, round(count * cover * 1.7)) * 2 * np.pi - np.pi
            ce = math.radians(base + r.uniform(-1.5, 3.5) * scale)
            wide = math.radians(r.uniform(9, 19)) * scale
            x = ((az - ca + np.pi) % (2 * np.pi) - np.pi) * math.cos(ce)
            y = el - ce
            near = (np.abs(x) < wide * 0.95) & (y > -wide * 0.1) & (y < wide)
            if not near.any():
                continue
            px, py = x[near], y[near]
            top, nx, ny = np.full(px.shape, -1.0), np.zeros(px.shape), np.zeros(px.shape)
            n = int(r.integers(6, 10))
            for i in range(n):
                t = (i + 0.5) / n * 2 - 1
                size = wide * (0.13 + 0.17 * (1 - t * t)) * r.uniform(0.8, 1.2)
                bx, by = t * wide * 0.62 + r.uniform(-0.03, 0.03) * wide, size * r.uniform(0.35, 0.8) + (1 - abs(t)) * wide * r.uniform(0.0, 0.16)
                q = size * size - (px - bx) ** 2 - (py - by) ** 2
                z = np.where(q > 0, np.sqrt(np.maximum(q, 0)), -1)
                better = z > top
                nx, ny, top = np.where(better, (px - bx) / size, nx), np.where(better, (py - by) / size, ny), np.maximum(top, z)
            mask = np.clip(top / (wide * 0.02), 0, 1) * np.clip(py / (wide * 0.03) + 1, 0, 1)
            lx, ly = (sun_az - ca + np.pi) % (2 * np.pi) - np.pi, sun_el - ce
            length = math.hypot(lx, ly) + 1e-6
            lit = (nx * lx + ny * ly) / length * 0.45 + ny * 0.55 + np.clip(py / wide, 0, 1) * 0.9
            step = np.clip((lit - 0.05) * 7, 0, 1) * 0.55 + np.clip((lit - 0.55) * 7, 0, 1) * 0.45
            tone[near] = tone[near] * (1 - mask) + step * mask
            pale[near] = pale[near] * (1 - mask) + max(0.0, 1 - scale) * mask
            alpha[near] = alpha[near] + mask - alpha[near] * mask
    return alpha, tone, pale


# make -------------------------------------------------------------------------------------------------------------
TIMES = {"noon": (50, 1.0), "morning": (14, 2.0), "golden": (9, 2.6), "sunset": (1.5, 3.2), "dusk": (-4, 2.0), "night": (-30, 1.0), "overcast": (38, 6.0)}
# zenith, horizon, sunlight for the painted look, the same as in references/air.md
PAINT = {
    "morning": ("4a7fc4", "ffd9b0", "ffd9a8"), "noon": ("1f6fd6", "bfe3f7", "fff4dc"), "golden": ("3f6fb5", "ffc27a", "ffb35c"), "sunset": ("2c3f7d", "ff7a4a", "ff7a3c"),
    "dusk": ("1a2458", "b0689a", "c07ab0"), "night": ("0b1638", "2a3f6e", "9db8ff"), "overcast": ("8fa0b3", "c3ccd4", "d8dee4"),
}


def _hex(c):
    x = np.array([int(c[i:i + 2], 16) for i in (0, 2, 4)]) / 255
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def make(width=2048, time="noon", look="real", cover=None, height=None, side=35.0, dust=None, seed=0, disc=False):
    """Panorama and the light that belongs to it."""
    h = width // 2
    d = directions(width, h)
    el, usual = TIMES[time]
    el = height if height is not None else el
    dust = dust if dust is not None else usual
    cover = cover if cover is not None else {"overcast": 0.97, "noon": 0.35, "night": 0.2}.get(time, 0.4)
    light_el = el if el > -6 else 35                             # at night the moon gives the light
    a, e = math.radians(side), math.radians(light_el)
    sun = np.array([math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e)])
    towards = d @ sun
    ground = d[..., 1] < 0
    night = time == "night" or el <= -6
    if look == "clean":
        zenith, horizon, glow = (_hex(c) for c in PAINT[time])
        t = np.clip(d[..., 1], 0, 1)[..., None] ** 0.55
        sky = horizon * (1 - t) + zenith * t
        sky = sky + glow * (np.clip(towards, 0, 1)[..., None] ** 14 * 0.35 + np.clip(towards, 0, 1)[..., None] ** 220 * 0.8) * (0.25 if night else 1)
        beam = glow * (0.35 if night else 1.0)
    elif night:
        t = np.clip(d[..., 1], 0, 1)[..., None] ** 0.5
        sky = _hex("22345c") * (1 - t) + _hex("070d22") * t + _hex("9db8ff") * (np.clip(towards, 0, 1) ** 60 * 0.25)[..., None]
        beam = _hex("9db8ff") * 0.5
    else:
        air = Air(dust)
        small = directions(256, 256)
        small_sky = air.sky(small, np.array([math.sin(a) * math.cos(math.radians(el)), math.sin(math.radians(el)), math.cos(a) * math.cos(math.radians(el))]))
        sky = lookup(small_sky, d)
        beam = air.sun(np.array([200.0]), np.array([math.sin(math.radians(el))]))[0]
        if el < 0:
            beam = beam * 0
        if time == "overcast":
            beam = beam * 0.03                                  # nothing of the disc gets through
    solid = (np.pi / h) * (2 * np.pi / width) * np.cos(np.pi / 2 - (np.arange(h) + 0.5) / h * np.pi)[:, None]
    from_sky = (sky * (np.maximum(d[..., 1], 0) * solid)[..., None]).sum((0, 1))
    if look != "clean" and not night:                            # 1.0 = white paper in the open
        paper = float((from_sky + beam * max(sun[1], 0)) @ LUMA) / np.pi
        sky, beam, from_sky = sky / paper, beam / paper, from_sky / paper
    if time == "overcast" and look != "clean":                  # the layer is closed, nothing of the blue or the glow shows
        a_grey = from_sky / np.pi
        sky = np.repeat((a_grey * 0.25 + float(a_grey @ LUMA) * 0.75)[None, None], h, 0) * ((1 + 2 * np.clip(d[..., 1], 0, 1)) / 2.3)[..., None]
    if cover > 0.01 and look == "clean" and time != "overcast":
        alpha, tone, pale = puffs(d, sun, cover, seed)
        white = np.array([1.0, 1.0, 1.0]) * 0.80 + beam * 0.20 if not night else _hex("6d86bd")
        if time in ("golden", "sunset", "dusk", "morning"):
            white = white * 0.45 + horizon * 0.35 + beam * 0.30
        shade = (zenith * 0.35 + horizon * 0.65) * (0.86 if not night else 0.8) + white * 0.12
        colour = shade * (1 - tone[..., None]) + white * tone[..., None]
        colour = colour * (1 - pale[..., None] * 0.8) + sky * pale[..., None] * 0.8
        sky = sky * (1 - alpha[..., None]) + colour * alpha[..., None]
        clear = 1 - alpha
    elif cover > 0.01:
        alpha, light, thick = clouds(d, sun, cover, seed, look == "clean")
        ambient = from_sky / np.pi
        grey = float(ambient @ LUMA)
        if time == "overcast":                                  # three times as bright overhead as at the horizon
            colour = (ambient * 0.25 + grey * 0.75) * ((1 + 2 * np.clip(d[..., 1], 0, 1)) / 2.3 * (0.72 + 0.5 * light))[..., None]
            alpha = np.where(ground, 0, np.maximum(alpha, np.clip(0.80 + d[..., 1] * 2, 0, 0.96)))
        else:
            rim = np.clip(towards, 0, 1) ** 12 * 1.6 * (1 - thick) + 0.9
            colour = beam / np.pi * (light * rim * 0.85)[..., None] + ambient * (0.75 + 0.25 * light)[..., None]
            most = 1.5 * np.percentile(sky[(d[..., 1] > 0) & (d[..., 1] < 0.12)] @ LUMA, 90)
            y = colour @ LUMA
            colour = colour * (np.minimum(y, most * (0.35 + 0.65 * light)) / np.maximum(y, 1e-9))[..., None]
        far = np.clip((0.22 - d[..., 1]) / 0.22, 0, 1)[..., None] ** 1.5 * 0.75   # paler towards the horizon
        colour = colour * (1 - far) + sky * far
        sky = sky * (1 - alpha[..., None]) + colour * alpha[..., None]
        clear = 1 - alpha
    else:
        clear = np.ones(d.shape[:2])
    if night:
        r = np.random.default_rng(seed + 5)
        n = 2600
        z, turn = r.uniform(0.02, 1, n), r.uniform(0, 2 * np.pi, n)
        size = r.random(n) ** 7
        xs = (turn / (2 * np.pi) * width).astype(int)
        ys = ((0.5 - np.arcsin(z) / np.pi) * h).astype(int)
        tint = np.stack([r.uniform(0.75, 1, n), r.uniform(0.8, 0.95, n), r.uniform(0.85, 1, n)], 1)
        for x, y, s, t in zip(xs, ys, size, tint):
            sky[y, x] += t * (0.10 + 2.2 * s) * clear[y, x]
            if s > 0.35:
                sky[y, (x + 1) % width] += t * 0.5 * s * clear[y, x]
                sky[min(y + 1, h - 1), x] += t * 0.5 * s * clear[y, x]
        moon = np.clip((towards - math.cos(math.radians(1.6))) / 4e-5, 0, 1) * clear
        sky = sky * (1 - moon[..., None]) + np.array([0.95, 0.97, 1.0]) * 1.6 * moon[..., None]
    row = np.argmin(np.abs(d[:, 0, 1] - 0.01))
    edge = sky[row]
    around = np.abs((np.arange(width) + width // 2) % width - width // 2) / width * 360    # degrees along the horizon
    soft = np.exp(-(around / 9) ** 2)
    calm = np.fft.irfft(np.fft.rfft(edge, axis=0) * np.fft.rfft(soft / soft.sum())[:, None], width, axis=0)
    even = np.clip(-d[..., 1] * 1.3, 0, 1)[..., None]            # the same all round at the bottom, or lines run together there
    soil = (calm[None] * (1 - even) + calm.mean(0) * even) * 0.8
    fade = np.clip(-d[..., 1] * 5, 0, 1)[..., None]
    close = np.clip(-d[..., 1] * 60, 0, 1)[..., None]            # one degree below the horizon the clouds of that row are gone, no bars
    sky = np.where(ground[..., None], (edge[None] * (1 - close) + calm[None] * close) * (1 - fade) + soil * fade, sky)
    from_sky = (sky * (np.maximum(d[..., 1], 0) * solid)[..., None]).sum((0, 1))
    if disc and not night and sun[1] > 0:
        r = max(math.radians(0.45), math.sqrt(float(beam.max()) / np.pi / 40000))  # engines store half floats, above 65504 the sun turns black
        spot = towards > math.cos(max(r, 1.3 * np.pi / h))
        sky[spot] = beam / float((solid * spot).sum())
    return sky, {"sun": sun, "beam": beam, "sky": from_sky / np.pi}


# measure ----------------------------------------------------------------------------------------------------------
def horizon(sky, info=None, flat=False, exposure=None):
    """Colours for haze and fog, as they appear in the PNG: the usual one, towards the sun and away from it."""
    h, w = sky.shape[:2]
    band = sky[int(h * 0.485): max(int(h * 0.485) + 1, h // 2)].mean(0)
    exposure = exposure if exposure is not None else 0.0 if flat else auto(sky)

    def shown(c):
        c = np.where(c <= 0.0031308, c * 12.92, 1.055 * np.maximum(c, 1e-9) ** (1 / 2.4) - 0.055) if flat else to_screen(c[None], exposure)[0]
        return "#" + "".join(f"{int(round(v * 255)):02x}" for v in np.clip(c, 0, 1))
    text = f"  colour at the horizon for haze and fog: {shown(np.median(band, 0))}"
    if info is not None:
        v = info["dir"] if "dir" in info else info["sun"]
        side = np.cos(np.arange(w) / w * 2 * np.pi - np.pi - math.atan2(v[0], v[2]))
        text += f", towards the sun {shown(np.median(band[side > 0.9], 0))}, away from it {shown(np.median(band[side < -0.9], 0))}"
    print(text)


def find_sun(sky):
    """Brightest spot, its light and its size. Works on photographs too, as long as the sun is not burnt out."""
    h, w = sky.shape[:2]
    y = sky @ LUMA
    d = directions(w, h)
    solid = (np.pi / h) * (2 * np.pi / w) * np.sqrt(np.maximum(1 - d[..., 1] ** 2, 0))
    top = y.max()
    peak = d[np.unravel_index(np.argmax(y), y.shape)]
    near = d @ peak > math.cos(math.radians(6))
    around = np.median(y[(d @ peak > math.cos(math.radians(14))) & ~near]) if (~near).any() else 0
    spot = near & (y > max(around * 6, top * 0.08))
    if top < around * 8 or not spot.any():
        return None
    weight = (y * solid)[spot]
    middle = (d[spot] * weight[:, None]).sum(0)
    middle /= np.linalg.norm(middle)
    ring = (d @ middle > math.cos(math.radians(14))) & ~(d @ middle > math.cos(math.radians(7)))
    beam = ((sky - np.median(sky[ring], 0)) * solid[..., None])[spot].sum(0)
    flat = (y[spot] > top * 0.98).sum()
    size = math.degrees(math.sqrt(solid[spot].sum() / np.pi)) * 2
    return {"dir": middle, "beam": np.maximum(beam, 0), "spot": spot, "ring": ring, "flat": int(flat), "size": size, "top": top}


def engines(v):
    """The way TO the sun in the axes of each engine, if the panorama is used without rotation."""
    x, y, z = v
    return {"Blender": (z, -x, y), "Godot": (-x, y, z), "three.js": (z, y, x)}


def tell(info, sky_light=None):
    v = info["dir"] if "dir" in info else info["sun"]
    beam = info["beam"]
    strength = float(beam @ LUMA)
    colour = beam / max(beam.max(), 1e-9)
    shown = np.where(colour <= 0.0031308, colour * 12.92, 1.055 * colour ** (1 / 2.4) - 0.055)
    print(f"  light: {math.degrees(math.asin(v[1])):.0f} degrees high, {math.degrees(math.atan2(v[0], v[2])):+.0f} degrees beside the middle of the picture")
    if strength > 1e-4:
        print(f"  colour #{''.join(f'{int(round(c * 255)):02x}' for c in shown)}, strength {strength:.2f} (1.0 lights white paper to {1 / math.pi:.2f}; three.js and Godot use this number directly)")
    for name, way in engines(v).items():
        print(f"  towards the sun in {name}: ({', '.join(f'{c:.3f}' for c in way)})")
    if sky_light is not None:
        s = float(sky_light @ LUMA) * math.pi
        if strength > 1e-4:
            print(f"  sun to sky {strength * max(v[1], 0) / max(s, 1e-6):.1f} to 1 on the ground" + (", hard shadows" if strength * max(v[1], 0) > 2 * s else ", soft shadows"))


# faces ------------------------------------------------------------------------------------------------------------
def faces(sky, size=1024, layout="roblox", yaw=0.0):
    """Six pictures that meet without a seam. Layout of the official Roblox sheet: Lf, Bk, Rt, Ft from left to right, Up above Lf, Dn below Lf."""
    k = (np.arange(size) + 0.5) / size * 2 - 1
    u, v = np.meshgrid(k, -k)
    out = {}

    def shot(ahead, right, up):
        total = 0
        for ox, oy in ((-0.25, -0.25), (0.25, -0.25), (-0.25, 0.25), (0.25, 0.25)):  # four samples per pixel against flicker
            uu, vv = u + ox * 2 / size, v + oy * 2 / size
            d = ahead + uu[..., None] * right + vv[..., None] * up
            total = total + lookup(sky, d / np.linalg.norm(d, axis=-1, keepdims=True))
        return total / 4
    top = np.array([0.0, 1, 0])

    def turned(deg):
        a = math.radians(deg + yaw)
        return np.array([math.sin(a), 0, math.cos(a)]), np.array([math.cos(a), 0, -math.sin(a)])
    if layout == "roblox":
        for name, deg in (("Lf", 0), ("Bk", 90), ("Rt", 180), ("Ft", 270)):
            ahead, right = turned(deg)
            out[name] = shot(ahead, right, top)
        ahead, right = turned(0)
        out["Up"] = shot(top, right, -ahead)
        out["Dn"] = shot(-top, right, ahead)
        return out
    # usual cube order seen from the outside (left-handed), as three.js CubeTextureLoader, KTX and DDS expect it
    ahead, right = turned(0)
    out["px"], out["nx"] = shot(right, -ahead, top), shot(-right, ahead, top)
    out["py"], out["ny"] = shot(top, right, -ahead), shot(-top, right, ahead)
    out["pz"], out["nz"] = shot(ahead, right, top), shot(-ahead, -right, top)
    return out


def check(path):
    sky, real = read(path)
    h, w = sky.shape[:2]
    y = sky @ LUMA
    bad = []
    print("== SKY ==")
    low, high = np.percentile(y[y > 0], 1), y.max()
    print(f"  {w}x{h}, {'HDR' if real else 'ordinary picture'}, {math.log2(high / max(low, 1e-9)):.0f} stops between dark and bright")
    if w != 2 * h:
        bad.append(f"{w}x{h} is not a panorama, it has to be twice as wide as high")
    if not real:
        bad.append("no HDR: fine as a background, but as light it gives flat scenes without a sun. Add a directional light, or use the .hdr")
    s = find_sun(sky)
    if s:
        strength = float(s["beam"] @ LUMA)
        print(f"  brightest spot {s['size']:.1f} degrees wide")
        tell(s)
        if real and s["flat"] > max(12, (w / 360 * 0.6) ** 2 * 4):
            bad.append(f"the sun is burnt out ({s['flat']} pixels at the same value), shadows will be too weak. Take it out with 'sun' and set a directional light by hand")
        elif real and strength > 0.3:
            bad.append("the sun is in the picture. For games run 'sun': background and reflections from the picture, the sun as a directional light, or it counts twice and sparkles")
    horizon(sky, s, not real or painted(path))
    seam = np.abs(sky[:, 0] - sky[:, -1]).mean() / max(np.abs(np.diff(sky[:, ::max(1, w // 256)], axis=1)).mean(), 1e-9)
    usual = np.abs(np.diff(sky, axis=1)).mean()
    jump = np.abs(sky[:, 0] - sky[:, -1]).mean() / max(usual, 1e-9)
    if jump > 6 and seam > 1:
        bad.append(f"left and right edge do not meet, a vertical line will show ({jump:.0f} times the usual step)")
    for name, row in (("top", sky[: max(1, h // 200)]), ("bottom", sky[-max(1, h // 200):])):
        if row.std(1).mean() > 0.18 * max(row.mean(), 1e-6):
            bad.append(f"the {name} pole is not smooth, lines run together there like in a star")
    if sky.max() > 65000:
        bad.append(f"brightest value {sky.max():.0f}: engines store half floats up to 65504, above that the sun turns black or burns out. Take the sun out")
    need = 1920 / 90 * 360
    print(f"  as background on a 1920 screen with 90 degrees: {w / need:.0%} of full sharpness")
    if w / need < 0.25:
        bad.append("too small for a background, enough for light and reflections (512-1024). Show another sky behind it or blur it on purpose")
    if w > 4096:
        bad.append("larger than 4096: use a 1024 copy for light and reflections, the big one only as background")
    for b in bad or ["ok"]:
        print("- " + b)
    return bad


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("job", choices=("make", "faces", "sun", "check"))
    cli.add_argument("file")
    cli.add_argument("--out", default="")
    cli.add_argument("--time", default="noon", choices=list(TIMES))
    cli.add_argument("--look", default="real", choices=("real", "clean"))
    cli.add_argument("--clouds", type=float, help="0 to 1")
    cli.add_argument("--sun-height", type=float, help="degrees")
    cli.add_argument("--sun-side", type=float, default=35, help="degrees to the right of the middle")
    cli.add_argument("--dust", type=float, help="1 clear, 3 hazy, 8 desert")
    cli.add_argument("--with-sun", action="store_true", help="paint the disc into the picture, for Blender and film. Games use a directional light")
    cli.add_argument("--width", type=int, default=2048)
    cli.add_argument("--size", type=int, default=1024, help="edge of a face")
    cli.add_argument("--layout", default="roblox", choices=("roblox", "cube"))
    cli.add_argument("--yaw", type=float, default=0, help="turns the sky, degrees")
    cli.add_argument("--exposure", type=float, help="for the PNG files, otherwise measured")
    cli.add_argument("--seed", type=int, default=0)
    a = cli.parse_args()
    if a.job == "make":
        sky, info = make(a.width, a.time, a.look, a.clouds, a.sun_height, a.sun_side, a.dust, a.seed, a.with_sun)
        base = os.path.splitext(a.file)[0]
        flat = a.look == "clean"
        write_hdr(base + ".hdr", sky, a.look)
        write_png(base + "_preview.png", sky, a.exposure if a.exposure is not None else 0.0 if flat else auto(sky), flat=flat)
        print(f"{base}.hdr ({a.width}x{a.width // 2}) and {base}_preview.png")
        tell(info, info["sky"])
        s = info["sky"]
        print(f"  light from the sky alone: {', '.join(f'{c:.2f}' for c in s)} (red, green, blue on white paper)")
        horizon(sky, info, flat, a.exposure)
    elif a.job == "check":
        check(a.file)
    elif a.job == "sun":
        sky, _ = read(a.file)
        s = find_sun(sky)
        if not s:
            print("no sun found, nothing sticks out of its surroundings")
            return
        tell(s)
        h, w = sky.shape[:2]
        d = directions(w, h) @ s["dir"]
        fill = np.median(sky[s["ring"]], 0)
        soft = np.clip((d - math.cos(math.radians(7))) / (math.cos(math.radians(2.5)) - math.cos(math.radians(7))), 0, 1)[..., None]
        out = np.minimum(sky, sky * (1 - soft) + fill * 1.3 * soft)
        name = a.out or os.path.splitext(a.file)[0] + "_nosun.hdr"
        write_hdr(name, out)
        print(f"{name}: background and reflections. The sun is now your directional light")
    else:
        sky, real = read(a.file)
        folder = a.out or "faces"
        os.makedirs(folder, exist_ok=True)
        base = os.path.splitext(os.path.basename(a.file))[0]
        flat = not real or painted(a.file)                      # ordinary pictures and painted skies keep their colours
        exposure = a.exposure if a.exposure is not None else 0.0 if flat else auto(sky)
        for i, (name, x) in enumerate(faces(sky, a.size, a.layout, a.yaw).items()):
            write_png(os.path.join(folder, f"{base}_{name}.png"), x, exposure, i, flat)
        print(f"six pictures {a.size}x{a.size} in {folder}/")
        if a.layout == "roblox":
            print("  names are the endings of the Sky properties: _Lf is SkyboxLf and so on. Turn it with SkyboxOrientation, Y in degrees, until the glow lies behind the sun")


if __name__ == "__main__":
    main()

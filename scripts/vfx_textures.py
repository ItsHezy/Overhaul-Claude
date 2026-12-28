"""Draws stylized particle textures for any engine: white and grey on transparent, ready to tint.

    python vfx_textures.py out/                     all of them
    python vfx_textures.py out/ slash puff ring     only some
    python vfx_textures.py out/ --look hard         crisp edges, for stud and toy styles
    python vfx_textures.py out/ --look pixel --pixels 32

Single images: glow, flare, ring, streak, shard, rays, crack, trail, noise
Flipbooks (4x4, 16 frames, played once): slash, puff, burst, dissolve

Needs numpy and Pillow. Also writes _preview.png: look at it before you upload anything.
Change --seed for other shapes. Treat the result as a base: a drawing made for the effect is better.
"""
import argparse
import os

import numpy as np
from PIL import Image, ImageDraw

rng = np.random.default_rng(7)


def grid(n):
    """x, y from -1 to 1 with y up, plus radius and angle."""
    axis = (np.arange(n) + 0.5) / n * 2 - 1
    x, y = np.meshgrid(axis, -axis)
    return x, y, np.hypot(x, y), np.arctan2(y, x)


def step(low, high, value):
    gap = np.where(np.abs(np.subtract(high, low)) < 1e-6, 1e-6, np.subtract(high, low))
    t = np.clip((value - low) / gap, 0, 1)
    return t * t * (3 - 2 * t)


def noise(n, cells, octaves=2, seed=0):
    """Smooth noise from 0 to 1 that repeats at the borders, built from waves in random directions."""
    r = np.random.default_rng(seed)
    axis = np.arange(n) / n * 2 * np.pi
    total = np.zeros((n, n))
    for o in range(octaves):
        for _ in range(26):
            way, size = r.random() * 6.283, cells * 2 ** o * r.uniform(0.55, 1.1)
            kx, ky = round(size * np.cos(way)), round(size * np.sin(way))
            if kx or ky:
                total += 0.55 ** o * np.cos(kx * axis[None, :] + ky * axis[:, None] + r.random() * 6.283)
    order = np.sort(total.ravel())  # even spread of values, so erosion runs at a steady pace
    return np.searchsorted(order, total) / total.size


def wobble(angle, count, seed):
    """Uneven value around a circle, -1 to 1."""
    r = np.random.default_rng(seed)
    return sum(np.sin(angle * k + r.random() * 6.28) / k ** 0.6 for k in range(2, 2 + count)) / 2


# Every function returns brightness and alpha, both 0 to 1. ------------------------------------

def glow(n):
    _, _, r, _ = grid(n)
    a = 0.75 * np.clip(1 - r, 0, 1) ** 2.2 + 0.5 * step(0.34, 0.2, r)
    return np.ones((n, n)), np.clip(a, 0, 1)


def flare(n):
    x, y, r, _ = grid(n)
    def beam(u, v, long, wide):
        return step(1, 0.35, np.abs(v) / (wide * np.clip(1 - np.abs(u) / long, 1e-3, 1) ** 1.6)) * (np.abs(u) < long)
    d, e = (x + y) / 1.414, (x - y) / 1.414
    a = np.maximum.reduce([beam(x, y, 0.95, 0.11), beam(y, x, 0.95, 0.11), 0.8 * beam(d, e, 0.45, 0.07),
                           0.8 * beam(e, d, 0.45, 0.07), step(0.2, 0.1, r)])
    return np.ones((n, n)), np.clip(a + 0.25 * np.clip(1 - r / 0.6, 0, 1) ** 2, 0, 1)


def ring(n):
    _, _, r, t = grid(n)
    edge = 0.88 + 0.02 * wobble(t, 5, 3)
    width = 0.17 + 0.07 * wobble(t, 4, 9)
    a = step(edge, edge - 0.025, r) * step(edge - width * 1.6, edge - 0.03, r) ** 1.4
    return 0.75 + 0.25 * step(edge - 0.09, edge - 0.04, r), a


def streak(n):
    x, y, _, _ = grid(n)
    body = np.clip(1 - np.abs(y) / 0.93, 1e-3, 1)
    wide = 0.2 * body ** 0.7 * step(-0.95, -0.2, y) + 0.004
    return np.ones((n, n)), step(1, 0.4, np.abs(x) / wide) * (np.abs(y) < 0.93)


def polygon(n, points, scale=4):
    image = Image.new("L", (n * scale, n * scale))
    ImageDraw.Draw(image).polygon([((x + 1) / 2 * n * scale, (1 - y) / 2 * n * scale) for x, y in points], fill=255)
    return np.asarray(image.resize((n, n), Image.LANCZOS), dtype=float) / 255


def shard(n):
    outline = [(-0.62, -0.5), (-0.2, 0.78), (0.32, 0.86), (0.7, -0.1), (0.2, -0.82)]
    # The facets reach past the outline, so the soft edge keeps their tone
    dark = polygon(n, [(-1.29, -1.1), (0.05, 0.1), (1.35, -0.3), (0.3, -1.6)])
    light = polygon(n, [(-0.36, 1.21), (0.5, 1.36), (0.05, 0.1)])
    return np.clip(0.82 - 0.3 * dark + 0.18 * light, 0, 1), polygon(n, outline)


def rays(n):
    _, _, r, t = grid(n)
    a = np.zeros((n, n))
    for i in range(14):
        at = i / 14 * 2 * np.pi + rng.uniform(-0.1, 0.1)
        half, long = rng.uniform(0.07, 0.17), rng.uniform(0.7, 0.98)
        off = np.abs((t - at + np.pi) % (2 * np.pi) - np.pi)
        a = np.maximum(a, step(half, half * 0.7, off) * np.clip(1 - r / long, 0, 1) ** 0.8)
    return np.ones((n, n)), np.clip(a + 0.9 * np.clip(1 - r / 0.35, 0, 1) ** 1.5, 0, 1) * step(0.99, 0.9, r)


def crack(n):
    big = n * 3
    image = Image.new("L", (big, big))
    draw = ImageDraw.Draw(image)

    def branch(x, y, angle, width, length, depth):
        for _ in range(int(length / 0.09)):
            angle += rng.uniform(-0.55, 0.55)
            nx, ny = x + 0.09 * np.cos(angle), y + 0.09 * np.sin(angle)
            side = np.array([-np.sin(angle), np.cos(angle)])
            thin = width * 0.8
            quad = [(x + side[0] * width, y + side[1] * width), (nx + side[0] * thin, ny + side[1] * thin),
                    (nx - side[0] * thin, ny - side[1] * thin), (x - side[0] * width, y - side[1] * width)]
            draw.polygon([((px + 1) / 2 * big, (py + 1) / 2 * big) for px, py in quad], fill=255)
            if depth and rng.random() < 0.35:
                branch(nx, ny, angle + rng.choice([-1, 1]) * rng.uniform(0.5, 1), thin * 0.75, length * 0.45, depth - 1)
            x, y, width = nx, ny, thin
    for i in range(7):
        branch(0, 0, i / 7 * 6.283 + rng.uniform(-0.25, 0.25), 0.075, rng.uniform(0.6, 0.85), 2)
    a = np.asarray(image.resize((n, n), Image.LANCZOS), dtype=float) / 255
    _, _, r, _ = grid(n)
    return np.ones((n, n)), np.maximum(a, step(0.14, 0.09, r)) * step(1, 0.85, r)


def trail(n):
    """Bright leading edge at the top, torn streaks below. The length fades from left to right."""
    x, y, _, _ = grid(n)
    lanes = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, 15), rng.uniform(0.35, 1, 15))[:, None]
    grain = np.roll(noise(n, 5, 2, 5), 0)[:, (np.arange(n) // 6) % n]  # stretched along the trail
    reach = (0.25 + 0.75 * step(-1, 0.85, y)) * lanes ** 0.6
    far = (x + 1) / 2
    a = step(reach, reach * 0.55, far + 0.22 * (grain - 0.5)) * step(0.99, 0.93, np.abs(y))
    a = np.maximum(a * (0.35 + 0.65 * step(-0.9, 0.6, y)), step(0.74, 0.8, y) * step(0.97, 0.93, y) * step(1, 0.55, far))
    return 0.72 + 0.28 * step(0.45, 0.8, y), a


def cloud(n):
    """Repeats at the borders. For scrolling, warping and dissolving."""
    v = noise(n, 3, 3, 11)
    return v, np.ones((n, n))


def slash(n, frames=16):
    """A crescent that sweeps open in three frames, then tears into streaks from its tail."""
    _, _, r, t = grid(n)
    along = (np.pi * 0.92 - t) / (np.pi * 1.04)  # 0 at the tail, 1 at the tip
    flow = noise(n, 5, 2, 21)
    outer = 0.92
    rows = np.clip(((outer - r) / 0.42 * n).astype(int), 0, n - 1)  # noise stretched along the arc
    cols = np.clip((np.clip(along, 0, 1) * n * 0.16).astype(int), 0, n - 1)
    streaks = flow[rows, cols]
    out = []
    for i in range(frames):
        p = i / (frames - 1)
        head = 1 - (1 - min(1, (i + 1) / 4)) ** 2.2
        fade = step(0.24, 1.12, p) * 1.04
        u = np.clip(along / head, 0, 1)
        thick = 0.42 * np.sin(np.pi * u ** 1.5) ** 0.75 * (1 - 0.35 * fade)
        shape = step(outer, outer - 0.015, r) * step(outer - thick, outer - thick * 0.6, r) * (along > 0) * (along < head)
        life = 0.5 * streaks + 0.5 * u - 0.25 * np.clip((outer - r) / 0.42, 0, 1) + 0.22
        a = shape * step(fade * 1.18 - 0.05, fade * 1.18 + 0.03, life)
        out.append((0.66 + 0.18 * step(outer - thick * 0.62, outer - thick * 0.55, r) + 0.16 * step(outer - thick * 0.3, outer - thick * 0.24, r), a))
    return out


def puff(n, frames=16):
    """Round smoke lumps with painted light from above. Grows fast, drifts apart, breaks into holes."""
    x, y, _, _ = grid(n)
    lumps = [(0, 0, 0.46)] + [(np.cos(a) * d, np.sin(a) * d, s) for a, d, s in
                              zip(np.arange(7) / 7 * 6.283 + rng.uniform(-0.3, 0.3, 7), rng.uniform(0.3, 0.44, 7), rng.uniform(0.22, 0.34, 7))]
    grain = noise(n, 5, 2, 33)
    out = []
    for i in range(frames):
        p = i / (frames - 1)
        size = 0.42 + 0.48 * (1 - (1 - p) ** 3)
        field, light = np.zeros((n, n)), np.zeros((n, n))
        for k, (cx, cy, s) in enumerate(lumps):
            spread = 1 + 0.35 * p
            px, py = cx * size * spread * 1.15, cy * size * spread * 1.15 + 0.06 * p
            rad = s * size * 1.3 * (1 - 0.35 * step(0.35, 1, p) * (k % 3 != 0))
            d = np.hypot(x - px, y - py) / rad
            shape = np.clip(1.12 - d, 0, 1)
            shade = 1 - np.hypot(x - px + 0.3 * rad, y - py - 0.36 * rad) / rad  # a rounder light spot, up left
            light = np.where(shape > field, shade, light)
            field = np.maximum(field, shape)
        cut = step(0.3, 1.0, p) * 1.05
        a = step(0.1, 0.16, field) * step(cut - 0.1, cut + 0.04, 0.55 * grain + 0.45 * np.clip(field * 1.4, 0, 1) + 0.02)
        tone = 0.6 + 0.22 * step(-0.12, -0.06, light) + 0.18 * step(0.42, 0.48, light)
        out.append((tone, a * step(0.99, 0.94, np.maximum(np.abs(x), np.abs(y)))))
    return out


def burst(n, frames=16):
    """Impact star: full size after two frames, then the spikes come off as shards."""
    _, _, r, t = grid(n)
    spikes = []
    for i in range(13):
        spikes.append((i / 13 * 6.283 + rng.uniform(-0.17, 0.17), rng.uniform(0.09, 0.2), rng.uniform(0.55, 0.96)))
    out = []
    for i in range(frames):
        p = i / (frames - 1)
        grow = 1 - (1 - min(1, (i + 1) / 3)) ** 2
        leave = step(0.1, 1, p) ** 0.8
        a = np.zeros((n, n))
        for at, half, long in spikes:
            off = np.abs((t - at + np.pi) % (2 * np.pi) - np.pi)
            tip = long * (0.55 + 0.45 * grow + 0.02 * p)
            back = tip * leave * 0.96
            u = np.clip((r - back) / max(tip - back, 1e-3), 0, 1)
            wide = half * (1 - 0.75 * p) * np.where(leave > 0.03, np.sin(np.pi * np.clip(u, 0, 1) ** 0.55), 1 - u)
            a = np.maximum(a, step(wide, wide * 0.8, off) * (r < tip) * (r >= back) * (wide > 1e-3))
        core = 0.36 * grow * (1 - step(0.08, 0.38, p))
        a = np.maximum(a, step(core, core * 0.9, r) * (core > 0.01))
        out.append((0.86 + 0.14 * step(0.6, 0.3, r), a))
    return out


def dissolve(n, frames=16):
    """A soft ball of energy that is eaten away by noise."""
    _, _, r, _ = grid(n)
    grain = noise(n, 5, 3, 44)
    out = []
    for i in range(frames):
        p = i / (frames - 1)
        size = 0.55 + 0.35 * (1 - (1 - p) ** 2)
        body = np.clip(1 - r / size, 0, 1)
        cut = p ** 1.25 * 1.06
        level = 0.62 * grain + 0.38 * body ** 0.5
        a = step(cut - 0.03, cut + 0.05, level) * step(0, 0.18, body)
        rim = step(cut + 0.16, cut + 0.05, level) * step(0.05, 0.15, p)
        out.append((np.clip(0.72 + 0.28 * np.maximum(rim, body), 0, 1), a))
    return out


SINGLE = {"glow": glow, "flare": flare, "ring": ring, "streak": streak, "shard": shard, "rays": rays, "crack": crack,
          "trail": trail, "noise": cloud}
FLIPBOOK = {"slash": slash, "puff": puff, "burst": burst, "dissolve": dissolve}


def finish(tone, alpha, look, pixels, size):
    """Apply the look and scale to the final frame size."""
    work = tone.shape[0]
    target = pixels if look == "pixel" else size
    k = work // target
    a = alpha.reshape(target, k, target, k).mean(axis=(1, 3))
    weight = np.maximum(alpha, 1e-4)
    v = (tone * weight).reshape(target, k, target, k).sum(axis=(1, 3)) / weight.reshape(target, k, target, k).sum(axis=(1, 3))
    if look == "hard":
        a = np.clip((a - 0.5) * 6 + 0.5, 0, 1)
        v = np.round(v * 4) / 4
    if look == "pixel":
        a = (a > 0.45).astype(float)
        v = np.round(v * 4) / 4
        a, v = (m.repeat(size // pixels, axis=0).repeat(size // pixels, axis=1) for m in (a, v))
    return v, a


def pack(tone, alpha):
    """RGBA. The tone runs on under the transparent pixels, so no dark or light rim can appear."""
    known = alpha > 0.004
    tone = np.where(known, tone, 0.0)
    for _ in range(12):
        total, count = np.zeros_like(tone), np.zeros_like(tone)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            near = np.roll(known, (dy, dx), (0, 1))
            total, count = total + np.roll(tone, (dy, dx), (0, 1)) * near, count + near
        new = ~known & (count > 0)
        tone = np.where(new, total / np.maximum(count, 1), tone)
        known = known | new
    tone = np.where(known, tone, 1)
    return np.dstack([tone, tone, tone, alpha])


def save(path, data):
    Image.fromarray(np.round(np.clip(data, 0, 1) * 255).astype(np.uint8), "RGBA").save(path)


def main():
    global rng
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("folder")
    cli.add_argument("names", nargs="*", help="default: all")
    cli.add_argument("--look", choices=["painted", "hard", "pixel"], default="painted")
    cli.add_argument("--pixels", type=int, default=32, choices=[16, 32, 64], help="drawn size of a frame in pixel look")
    cli.add_argument("--seed", type=int, default=7)
    args = cli.parse_args()
    os.makedirs(args.folder, exist_ok=True)
    names = args.names or [*SINGLE, *FLIPBOOK]
    cells = []
    for name in names:
        rng = np.random.default_rng(args.seed)
        if name in SINGLE:
            frame = pack(*finish(*SINGLE[name](512), args.look if name != "noise" else "painted", args.pixels, 256))
            save(os.path.join(args.folder, name + ".png"), frame)
            shown = [frame]
        elif name in FLIPBOOK:
            frames = [pack(*finish(t, a, args.look, args.pixels, 256)) for t, a in FLIPBOOK[name](512)]
            save(os.path.join(args.folder, name + "_4x4.png"),
                 np.vstack([np.hstack(frames[i:i + 4]) for i in range(0, 16, 4)]))
            shown = [frames[i] for i in (0, 2, 4, 7, 10, 13)]
        else:
            raise SystemExit(f"unknown name {name}, choose from {', '.join([*SINGLE, *FLIPBOOK])}")
        cells += [f[::2, ::2] for f in shown]
        print(name)
    # preview: tinted, on a dark and on a bright background
    wide = 9
    rows = []
    for start in range(0, len(cells), wide):
        for back, tint in (((0.12, 0.14, 0.2), (1, 0.78, 0.35)), ((0.55, 0.8, 0.45), (1, 1, 1))):
            row = np.ones((128, 128 * wide, 3)) * back
            for i, f in enumerate(cells[start:start + wide]):
                a = f[..., 3:]
                row[:, i * 128:(i + 1) * 128] = f[..., :3] * tint * a + row[:, i * 128:(i + 1) * 128] * (1 - a)
            rows.append(row)
    Image.fromarray(np.round(np.vstack(rows) * 255).astype(np.uint8)).save(os.path.join(args.folder, "_preview.png"))
    print("look at", os.path.join(args.folder, "_preview.png"))


if __name__ == "__main__":
    main()

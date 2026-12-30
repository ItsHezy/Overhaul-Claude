"""Draws smoke, clouds, steam and explosions as real volumes: light falls in from above, thick places are dark, edges fray.

    python volume_flipbook.py smoke.png --kind puff                      one burst that rolls apart, 4x4 frames on 1024
    python volume_flipbook.py cloud.png --kind cloud --look painted      16 different clouds for a stylized sky
    python volume_flipbook.py steam.png --kind steam                     loops without a jump
    python volume_flipbook.py boom.png --kind explosion --grid 8 --size 2048
    python volume_flipbook.py smoke.png --kind puff --sixway             two maps for six-way lighting in Unity and Unreal

--look soft     smooth light (default)     --look painted   light in three soft steps, firmer edges, for stylized games
--colour        #ffffff keeps it white, so that the particle colour can tint it

A flipbook costs one particle where a cloud of small puffs costs twenty. Use few big frames with a random start and turn.
Play: puff and explosion once over the whole life of the particle, steam in a loop, cloud as a fixed random frame.
Needs numpy and Pillow. Writes a preview next to the sheet.
"""
import argparse
import math
import os

import numpy as np
from PIL import Image


CELLS, FINE = 6, 16  # the table holds 6 lumps per side with 16 samples each and repeats


def lumps(seed):
    """Distance to the nearest of many scattered points, turned round: soft balls next to each other, like cauliflower."""
    rng = np.random.default_rng(seed)
    points = rng.random((CELLS, CELLS, CELLS, 3), np.float32)
    n = CELLS * FINE
    at = (np.arange(n, dtype=np.float32) + 0.5) / FINE
    z, y, x = np.meshgrid(at, at, at, indexing="ij")
    cz, cy, cx = (np.floor(a).astype(np.int32) for a in (z, y, x))
    best = np.full((n, n, n), 9.0, np.float32)
    for dz in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                p = points[(cz + dz) % CELLS, (cy + dy) % CELLS, (cx + dx) % CELLS]
                best = np.minimum(best, (cx + dx + p[..., 0] - x) ** 2 + (cy + dy + p[..., 1] - y) ** 2 + (cz + dz + p[..., 2] - z) ** 2)
    return np.clip(1 - np.sqrt(best), 0, 1)


def noise(table, x, y, z):
    n = table.shape[0]
    x, y, z = x * FINE, y * FINE, z * FINE
    xi, yi, zi = (np.floor(a).astype(np.int32) for a in (x, y, z))
    fx, fy, fz = x - xi, y - yi, z - zi
    x0, y0, z0 = xi % n, yi % n, zi % n
    x1, y1, z1 = (x0 + 1) % n, (y0 + 1) % n, (z0 + 1) % n
    a = table[z0, y0, x0] * (1 - fx) + table[z0, y0, x1] * fx
    b = table[z0, y1, x0] * (1 - fx) + table[z0, y1, x1] * fx
    c = table[z1, y0, x0] * (1 - fx) + table[z1, y0, x1] * fx
    d = table[z1, y1, x0] * (1 - fx) + table[z1, y1, x1] * fx
    return (a * (1 - fy) + b * fy) * (1 - fz) + (c * (1 - fy) + d * fy) * fz


def billow(table, x, y, z, octaves):
    """Big balls carry small balls. Every layer is turned, so that no straight lines show up."""
    total, amount, norm = 0, 1.0, 0
    for i in range(octaves):
        total = total + amount * noise(table, x + i * 2.7, y - i * 1.1, z + i * 3.3)
        norm += amount
        amount *= 0.5
        x, y, z = (0.80 * x + 0.60 * z) * 2.1, (0.36 * x + 0.80 * y - 0.48 * z) * 2.1, (-0.48 * x + 0.60 * y + 0.64 * z) * 2.1
    return total / norm


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def density(kind, t, index, table, X, Y, Z, octaves):
    """How thick the smoke is everywhere, and how hot. X right, Y up, Z towards the viewer, all -1 to 1."""
    if kind == "cloud":
        rng = np.random.default_rng(1000 + index)
        body = np.full_like(X, 9.0)
        count = int(rng.integers(6, 10))
        for i in range(count):  # a flat base, high in the middle, low at the ends
            cx = (i / (count - 1) - 0.5) * 1.25 + rng.uniform(-0.08, 0.08)
            r = 0.17 + 0.2 * (1 - (abs(cx) / 0.72) ** 1.6) * rng.uniform(0.7, 1.1)
            cz = rng.uniform(-0.18, 0.18)
            for lift in (0.55, 1.35 * rng.uniform(0.6, 1.0)):
                body = np.minimum(body, np.sqrt((X - cx) ** 2 + (Y + 0.34 - r * lift) ** 2 + (Z - cz) ** 2) - r * (1 if lift < 0.6 else 0.72))
        n = billow(table, X * 2.6 + index * 5, Y * 2.6, Z * 2.6 + index * 3, octaves)
        d = np.clip((0.02 - body) * 7 + (n - 0.42) * 2.6, 0, 1) * smooth(-0.44, -0.34, Y)
        return d, None
    if kind == "steam":  # two copies that fade into each other, so that the end meets the beginning
        out = 0
        for shift, weight in ((t, 1 - t), (t - 1, t)):
            n = billow(table, X * 2.3 + np.sin(Y * 3 + shift * 4) * 0.3, Y * 1.7 - shift * 2.2, Z * 2.3, octaves)
            wide = 0.2 + 0.34 * smooth(-0.95, 0.9, Y)
            out = out + weight * np.clip(1.0 - np.sqrt(X ** 2 + Z ** 2) / wide + (n - 0.45) * 3.2, 0, 1)
        return out * smooth(-0.98, -0.8, Y) * smooth(0.96, 0.25, Y) * 0.8, None
    grow = 1 - (1 - t) ** 3  # fast start, slow end
    size = 0.3 + 0.52 * grow
    rise = -0.12 + 0.26 * t
    y = Y - rise
    r = np.sqrt(X ** 2 + y ** 2 + Z ** 2) + 1e-6
    roll = 0.55 * (1 - t) + 0.35  # the noise is pulled outwards with the smoke, so it rolls instead of flickering
    n = billow(table, X / size * roll * 1.9 + 3, y / size * roll * 1.9 - t * 1.1, Z / size * roll * 1.9 + t * 0.4, octaves)
    tear = 0.4 + 0.3 * t
    d = np.clip((1 - r / size) * (2.4 - 1.2 * t) + (n - tear) * (3.0 + 1.2 * t), 0, 1) * smooth(1.04, 0.72, t)
    d = d * smooth(0.98, 0.8, np.maximum(np.abs(X), np.abs(Y)))  # nothing may be cut off by the frame
    heat = None
    if kind == "explosion":
        heat = np.clip((1 - r / (size * 1.05)) * 1.5 + (n - 0.42) * 2.2 - t * 2.2 + 0.35, 0, 1) * smooth(0.5, 0.15, t)
        d = np.clip(d * 1.3, 0, 1)
    return d, heat


def shift(a, dx, dy, dz):
    """Copy moved by whole cells, empty from outside."""
    out = np.zeros_like(a)
    if abs(dz) >= a.shape[0] or abs(dy) >= a.shape[1] or abs(dx) >= a.shape[2]:
        return out
    src, dst = [], []
    for step, n in ((dz, a.shape[0]), (dy, a.shape[1]), (dx, a.shape[2])):
        src.append(slice(max(0, step), n + min(0, step)))
        dst.append(slice(max(0, -step), n - max(0, step)))
    out[tuple(dst)] = a[tuple(src)]
    return out


def shadow(d, direction, cell, thick, steps=9):
    """How much light still arrives after the way through the smoke towards the lamp."""
    total, at = 0, 0.0
    for i in range(steps):
        length = 0.045 * 1.32 ** i
        at += length
        total = total + shift(d, *(int(round(c * at / cell)) for c in direction)) * length
    return np.exp(-total * thick)


def render(d, heat, args, cell, flat):
    """Marches from the viewer into the smoke. Returns colour, coverage and the amount of light."""
    ahead = np.cumsum(d[::-1], axis=0) - d[::-1]  # smoke between the viewer and this place
    seen = np.exp(-ahead * cell * args.thick)
    here = (1 - np.exp(-d[::-1] * cell * args.thick)) * seen
    cover = here.sum(0)

    def look(volume):
        return (volume[::-1] * here).sum(0) / np.maximum(cover, 1e-5)

    if args.sixway:
        ways = [look(shadow(d, v, cell, args.thick)) for v in ((1, 0, 0), (0, -1, 0), (0, 0, -1), (-1, 0, 0), (0, 1, 0), (0, 0, 1))]
        return ways, cover, look(heat) if heat is not None else np.zeros_like(cover)
    key = shadow(d, (-0.45, -0.75, 0.48), cell, args.thick)  # rows count downwards, so up is minus
    sky = shadow(d, (0.1, -0.95, 0.1), cell, args.thick * 0.5)
    light = look(0.62 * key + 0.38 * sky)
    if args.look == "painted":
        s = np.clip(light, 0, 1) * 3
        light = (np.floor(s) + smooth(0.3, 0.7, s - np.floor(s))) / 3
        cover = smooth(0.18, 0.62, cover)
    low, high = np.array([0.36, 0.38, 0.47]), np.array([1.0, 0.985, 0.95])  # shadows are cool, light is warm
    colour = low + (high - low) * np.clip(light * 1.12, 0, 1)[..., None] ** 0.85
    colour = colour * flat
    if heat is not None:
        glow = look(heat)[..., None]
        fire = np.where(glow > 0.5, np.array([1, 0.62, 0.16]) + (np.array([1, 0.97, 0.8]) - np.array([1, 0.62, 0.16])) * (glow - 0.5) * 2,
                        np.array([0.62, 0.1, 0.03]) + (np.array([1, 0.62, 0.16]) - np.array([0.62, 0.1, 0.03])) * glow * 2)
        colour = colour * 0.55 * (1 - smooth(0.06, 0.4, glow)) + fire * smooth(0.06, 0.4, glow)
    return colour, cover, None


def spread(colour, cover, rounds=10):
    """Gives empty pixels the colour of their neighbours, so that no dark rim appears."""
    weight = (cover > 0.02).astype(np.float32)[..., None]
    out = colour * weight
    for _ in range(rounds):
        total, count = out * weight, weight.copy()
        for axis in (0, 1):
            for step in (-1, 1):
                w = np.roll(weight, step, axis)
                total += np.roll(out, step, axis) * w
                count += np.roll(weight, step, axis)
        out = np.where(weight > 0, out, total / np.maximum(count, 1e-6))
        weight = (count > 0).astype(np.float32)
    return np.where(weight > 0, out, out.sum((0, 1)) / max((out.sum(-1) > 0).sum(), 1))


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("out")
    cli.add_argument("--kind", choices=["puff", "cloud", "steam", "explosion"], default="puff")
    cli.add_argument("--look", choices=["soft", "painted"], default="soft")
    cli.add_argument("--grid", type=int, default=4, help="frames per side: 4 or 8, in Roblox also 2")
    cli.add_argument("--size", type=int, default=1024, help="pixels per side of the whole sheet")
    cli.add_argument("--colour", default="#ffffff")
    cli.add_argument("--thick", type=float, default=0.0, help="how hard it is to look through. Without it the kind decides")
    cli.add_argument("--seed", type=int, default=1)
    cli.add_argument("--sixway", action="store_true")
    a = cli.parse_args()
    a.thick = a.thick or {"puff": 9, "cloud": 16, "steam": 5, "explosion": 12}[a.kind]
    frame = a.size // a.grid
    n = min(128, max(48, frame // 2 if frame > 128 else frame))
    deep = int(n * 0.62)
    cell = 2 / n
    axis = (np.arange(n, dtype=np.float32) + 0.5) * cell - 1
    Z, Y, X = np.meshgrid((np.arange(deep, dtype=np.float32) + 0.5 - deep / 2) * cell, -axis, axis, indexing="ij")
    X, Y, Z = X * 1.04, Y * 1.04, Z * 1.04  # a little air around every frame
    table = lumps(a.seed)
    flat = np.array([int(a.colour.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)])
    count = a.grid ** 2
    sheets = [np.zeros((a.size, a.size, 4), np.uint8) for _ in range(2 if a.sixway else 1)]
    edge, share = 0, []
    for i in range(count):
        t = i / count if a.kind == "steam" else i / max(count - 1, 1)
        d, heat = density(a.kind, t, i, table, X, Y, Z, 4)
        colour, cover, extra = render(d, heat, a, cell, flat)
        edge = max(edge, cover[0].max(), cover[-1].max(), cover[:, 0].max(), cover[:, -1].max())
        share.append((cover > 0.05).mean())
        y, x = divmod(i, a.grid)
        spot = (slice(y * frame, y * frame + frame), slice(x * frame, x * frame + frame))
        if a.sixway:
            packs = [np.dstack(colour[:3] + [cover]), np.dstack(colour[3:] + [extra])]
        else:
            packs = [np.dstack([spread(colour, cover), cover])]
        for sheet, pack in zip(sheets, packs):
            channels = [Image.fromarray(np.clip(pack[..., c] * 255, 0, 255).astype(np.uint8)).resize((frame, frame), Image.BICUBIC) for c in range(4)]
            sheet[spot] = np.dstack([np.asarray(c) for c in channels])
    stem, end = os.path.splitext(a.out)
    names = [a.out] if not a.sixway else [stem + "_RTBA" + (end or ".png"), stem + "_LBFE" + (end or ".png")]
    for name, sheet in zip(names, sheets):
        Image.fromarray(sheet, "RGBA").save(name)
    if not a.sixway:
        shown = Image.fromarray(sheets[0], "RGBA").resize((512, 512), Image.LANCZOS)
        both = Image.new("RGB", (1032, 512), (24, 26, 32))
        for x, tone in ((0, (74, 116, 168)), (520, (34, 32, 40))):
            ground = Image.new("RGBA", (512, 512), tone + (255,))
            ground.alpha_composite(shown)
            both.paste(ground.convert("RGB"), (x, 0))
        both.save(stem + "_preview.png")
    print("== VOLUME ==")
    print(f"- {', '.join(names)}: {count} frames of {frame} px, {a.kind}, on average {np.mean(share):.0%} of a frame is covered")
    if edge > 0.06:
        print("- it touches the edge of the frame, players will see a straight cut. Lower --thick or make it smaller")
    if a.sixway:
        print("- first map: light from right, top, back and coverage. Second: left, bottom, front and glow. Import both without sRGB")
    else:
        print(f"- look at {os.path.basename(stem)}_preview.png")


if __name__ == "__main__":
    main()

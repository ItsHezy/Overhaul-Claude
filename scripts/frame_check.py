"""Reads screenshots from the running game and finds problems of light, colour, smoothing and flicker. Any engine.

    python frame_check.py shot1.png shot2.png --preview check.png
    python frame_check.py before.png after.png --compare
    python frame_check.py frames/ --sequence --fps 60

--style     smooth (default), stud or pixel. In pixel style hard edges are right and soft ones are wrong
--preview   sheet with picture, grey values, clipping (red = burnt out, blue = black), blurred view and thumbnail
--compare   what changed between two pictures
--sequence  pictures in a row: finds flashes that can trigger seizures, and flicker while the camera stands still

Take the pictures from the real game camera, without menus, at the size players see.
The numbers only point at places. Whether it looks good is decided by looking. Needs numpy and Pillow.
"""
import argparse
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

WEIGHTS = np.array([0.2126, 0.7152, 0.0722], np.float32)


def load(path):
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.float32) / 255


def linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def grey(rgb):
    """Brightness as the eye sees it, 0 to 1."""
    return np.cbrt(linear(rgb) @ WEIGHTS) * 1.16 - 0.16 if rgb.size else rgb


def smooth(a, n):
    small = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).resize((max(1, a.shape[1] // n), max(1, a.shape[0] // n)), Image.BOX)
    return np.asarray(small.resize((a.shape[1], a.shape[0]), Image.BILINEAR), dtype=np.float32) / 255


def edges(g):
    """Stairs: places where a hard edge moves over by one pixel from one row to the next, per 10000 edge pixels."""
    stairs = total = 0
    for a in (g, g.T):
        before, one, two, after = a[:, :-3], a[:, 1:-2], a[:, 2:-1], a[:, 3:]
        step = after - before
        hard = (np.abs(step) > 0.12) & (np.abs(one - before) < 0.08 * np.abs(step)) & (np.abs(two - after) < 0.08 * np.abs(step))
        side = np.sign(step)
        for shift in (slice(2, None), slice(None, -2)):
            moved = hard[:-1, 1:-1] & hard[1:, shift] & ~hard[1:, 1:-1] & (side[:-1, 1:-1] == side[1:, shift])
            stairs += int(moved.sum())
        total += int((np.abs(step) > 0.12).sum())
    return 1e4 * stairs / max(1, total), stairs


def sharpness(g):
    """Finest detail compared with the detail one step coarser. Low means soft or upscaled."""
    fine = np.abs(g[1:-1, 1:-1] * 4 - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:])
    half = g[: g.shape[0] // 2 * 2, : g.shape[1] // 2 * 2].reshape(g.shape[0] // 2, 2, g.shape[1] // 2, 2).mean(axis=(1, 3))
    coarse = np.abs(half[1:-1, 1:-1] * 4 - half[:-2, 1:-1] - half[2:, 1:-1] - half[1:-1, :-2] - half[1:-1, 2:])
    top = np.percentile(coarse, 98)
    return float(np.percentile(fine, 98) / top) if top > 0.02 else None


def measure(rgb):
    g = grey(rgb)
    top, bottom = rgb.max(axis=2), rgb.min(axis=2)
    chroma = top - bottom
    m = {
        "dark": float(np.percentile(g, 5)), "middle": float(np.median(g)), "light": float(np.percentile(g, 95)),
        "burnt": float((bottom > 0.985).mean()), "black": float((top < 0.02).mean()),
        "channel": float(((top > 0.996) & (chroma > 0.35)).mean()),
        "colour": float(chroma.mean()), "loud": float((chroma > 0.8).mean()),
    }
    neutral = (chroma < 0.12) & (top > 0.25) & (top < 0.9)
    m["cast"] = (rgb[neutral].mean(axis=0) - rgb[neutral].mean()) if neutral.mean() > 0.03 else None
    m["jaggies"], m["stairs"] = edges(g)
    m["sharp"] = sharpness(g)
    big = np.asarray(Image.fromarray((np.clip(g, 0, 1) * 255).astype(np.uint8)).resize((16, 9), Image.BOX), dtype=np.float32) / 255
    m["masses"] = float(big.std())
    return m


def judge(m, style):
    notes = []
    if m["burnt"] > 0.02:
        notes.append(f"{100 * m['burnt']:.1f}% is burnt out to pure white. Lower exposure or bloom, or use a tone mapper that rolls off")
    if m["channel"] > 0.03:
        notes.append(f"{100 * m['channel']:.1f}% of the picture has a colour channel at its limit. Colours turn there: less light, or a tone mapper")
    if m["black"] > 0.05:
        notes.append(f"{100 * m['black']:.1f}% is pure black. Lift the ambient light, tinted, or add bounce light")
    span = m["light"] - m["dark"]
    if span < 0.35:
        notes.append(f"flat: brightness only goes from {m['dark']:.2f} to {m['light']:.2f}. Stronger main light, darker shadows, less fog")
    if m["dark"] > 0.36 and span < 0.5:
        notes.append("milky: nothing is really dark. Usually too much fog, bloom or ambient light")
    if m["middle"] < 0.22:
        notes.append(f"dark overall (middle {m['middle']:.2f}). Hard to see on a phone in daylight")
    if m["middle"] > 0.8:
        notes.append(f"bright overall (middle {m['middle']:.2f}). Effects and interface have nothing to stand out against")
    if m["masses"] < 0.07:
        notes.append("no large light and dark areas. From far away everything is the same grey, so nothing leads the eye")
    if m["loud"] > 0.25:
        notes.append(f"{100 * m['loud']:.0f}% of the picture is fully saturated. Calm the ground and the background")
    if m["colour"] < 0.08:
        notes.append("hardly any colour")
    if m["cast"] is not None and np.abs(m["cast"]).max() > 0.045:
        names = "red green blue".split()
        notes.append(f"grey surfaces look {names[int(np.argmax(m['cast']))]}. Fine as a mood, wrong if colours must be recognised")
    if style == "pixel":
        if m["sharp"] is not None and m["sharp"] < 0.35:
            notes.append("soft picture. Pixel style needs nearest filtering, no temporal smoothing and no scaled resolution")
    else:
        if m["stairs"] > 100 and m["jaggies"] > 25:
            notes.append(f"edges are stairs in {m['stairs']} places. Turn on anti-aliasing")
        if m["sharp"] is not None and m["sharp"] < 0.42:
            notes.append("soft picture. Temporal smoothing, upscaling or blur is too strong")
    return notes


def describe(m):
    text = f"dark {m['dark']:.2f}, middle {m['middle']:.2f}, light {m['light']:.2f}, colour {m['colour']:.2f}"
    text += f", stairs {m['jaggies']:.0f}"
    return text + (f", sharpness {m['sharp']:.2f}" if m["sharp"] is not None else "")


def sheet(paths, target):
    wide, rows = 300, []
    for path in paths:
        rgb = load(path)
        g = grey(rgb)
        clip = np.repeat((g * 0.6)[..., None], 3, axis=2)
        clip[rgb.min(axis=2) > 0.985] = (1, 0.1, 0.1)
        clip[(rgb.max(axis=2) > 0.996) & (rgb.max(axis=2) - rgb.min(axis=2) > 0.35)] = (1, 0.7, 0)
        clip[rgb.max(axis=2) < 0.02] = (0.1, 0.4, 1)
        blurred = np.dstack([smooth(rgb[..., c], max(8, rgb.shape[1] // 40)) for c in range(3)])
        tall = round(wide * rgb.shape[0] / rgb.shape[1])
        row = Image.new("RGB", (wide * 4 + 40 + wide // 3, tall + 10), "white")
        for i, view in enumerate((rgb, np.repeat(g[..., None], 3, axis=2), clip, blurred, rgb)):
            tile = Image.fromarray((np.clip(view, 0, 1) * 255).astype(np.uint8))
            tile = tile.resize((wide // 3, tall // 3), Image.LANCZOS) if i == 4 else tile.resize((wide, tall), Image.LANCZOS)
            row.paste(tile, (i * (wide + 10), 0))
        rows.append(row)
    out = Image.new("RGB", (rows[0].width, sum(r.height for r in rows) + 16), "white")
    for i, title in enumerate(("picture", "grey values", "clipping", "blurred", "thumbnail")):
        ImageDraw.Draw(out).text((i * (wide + 10) + 2, 2), title, fill="black")
    y = 16
    for r in rows:
        out.paste(r, (0, y))
        y += r.height
    out.save(target)


def sequence(paths, fps):
    """Flashes after WCAG 2.3.1: opposing changes of 10% relative luminance over a quarter of the view, more than 3 per second."""
    cells, reds, still, moved, last, wobble, count = [], [], None, [], None, None, 0
    for path in paths:
        rgb = load(path)
        light = linear(rgb)
        block = lambda a: np.asarray(Image.fromarray(a.astype(np.float32)).resize((32, 18), Image.BOX))
        cells.append(block(light @ WEIGHTS))
        total = light.sum(axis=2) + 1e-4
        reds.append(block(np.where(light[..., 0] / total > 0.8, np.maximum(0, light[..., 0] - light[..., 1] - light[..., 2]), 0)))
        g = grey(rgb)
        if last is not None:
            moved.append(float((np.abs(block(g) - block(last)) > 0.02).mean()))
            if still is not None:  # up and down again between three pictures is flicker, movement goes one way
                turn = (np.abs(g - last) > 0.03) & (np.abs(last - still) > 0.03) & (np.sign(g - last) != np.sign(last - still))
                wobble = turn.astype(np.float32) if wobble is None else wobble + turn
                count += 1
        still, last = last, g
    print(f"== SEQUENCE == {len(paths)} pictures, {len(paths) / fps:.1f} s at {fps:g} per second")

    def flashes(series, step):
        series = np.stack(series)
        times = [[] for _ in range(series[0].size)]
        for c, line in enumerate(series.reshape(len(series), -1).T):
            low = high = line[0]
            direction = 0
            for t, v in enumerate(line):
                low, high = min(low, v), max(high, v)
                if v - low >= step and low < 0.8 and direction <= 0:
                    times[c].append((t, 1)); direction = 1; low = high = v
                elif high - v >= step and v < 0.8 and direction >= 0:
                    times[c].append((t, -1)); direction = -1; low = high = v
                elif direction == 1:
                    high = max(high, v); low = v if v > low and v >= high else low
                elif direction == -1:
                    low = min(low, v); high = v if v < high and v <= low else high
        worst, window = 0, max(1, round(fps))
        for start in range(0, max(1, len(series) - window + 1)):
            pairs = np.array([sum(1 for t, _ in line if start <= t < start + window) // 2 for line in times])
            for n in range(int(pairs.max(initial=0)), worst, -1):
                if (pairs >= n).mean() >= 0.25:
                    worst = n
                    break
        return worst

    notes = []
    for name, series, step in (("", cells, 0.1), ("red ", reds, 0.05)):
        n = flashes(series, step)
        if n > 3:
            notes.append(f"DANGER: {n} {name}flashes within one second over a quarter of the picture. More than 3 can trigger seizures")
        elif n == 3:
            notes.append(f"3 {name}flashes within one second, that is the limit")
    if count:
        share = float((wobble / count > 0.25).mean())
        calm = float(np.median(moved)) < 0.02
        if share > 0.005 and calm:
            notes.append(f"{100 * share:.1f}% of the pixels flicker although the camera stands still: noisy global illumination, thin geometry, "
                         "specular sparkle or surfaces in the same place")
        print("- info: camera " + ("stands still" if calm else "moves, flicker is only measured with a still camera"))
    for n in notes or ["ok"]:
        print("- " + n)


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("paths", nargs="+")
    cli.add_argument("--style", choices=["smooth", "stud", "pixel"], default="smooth")
    cli.add_argument("--preview", default="")
    cli.add_argument("--compare", action="store_true")
    cli.add_argument("--sequence", action="store_true")
    cli.add_argument("--fps", type=float, default=60)
    args = cli.parse_args()
    paths = []
    for p in args.paths:
        paths += [os.path.join(p, f) for f in sorted(os.listdir(p)) if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))] if os.path.isdir(p) else [p]
    if not paths:
        sys.exit("No pictures found")
    if args.sequence:
        return sequence(paths, args.fps)
    print("== FRAMES ==")
    results = []
    for path in paths:
        m = measure(load(path))
        notes = judge(m, args.style)
        results.append(m)
        print(f"{os.path.basename(path)}: {describe(m)}" + (", ok" if not notes else ""))
        for n in notes:
            print("  - " + n)
    if args.compare and len(results) == 2:
        a, b = results
        print("== CHANGE ==")
        for key, name in (("dark", "shadows"), ("middle", "middle"), ("light", "lights"), ("colour", "colour"), ("jaggies", "stairs"), ("sharp", "sharpness"), ("masses", "large contrasts")):
            if a[key] is not None and b[key] is not None and abs(b[key] - a[key]) > 0.015:
                print(f"- {name}: {a[key]:.2f} to {b[key]:.2f}")
    if args.preview:
        sheet(paths, args.preview)
        print(f"Preview: {args.preview}, open it and look")


if __name__ == "__main__":
    main()

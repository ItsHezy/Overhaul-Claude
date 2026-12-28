"""Checks texture images before they go into the game. It never changes your files.

    python texture_check.py textures/ --studs 8 --tile --style smooth --preview preview.png
    python texture_check.py leaf.png --bleed

Needs numpy plus Pillow. Without Pillow, run it inside Blender: fill in FILES below.
Every finding is a question: fix it, or say why it is on purpose.

--studs    width of the surface in studs that the image covers once, to judge sharpness
--metres   the same in metres, for engines that measure in metres
--engine   roblox (default), unreal, unity, godot or web. Decides which way the green of a normal map points
--tile     the image repeats, so check seams and spots that stand out
--style    smooth, stud or pixel
--particle for effect images and icons on transparent ground. Flipbooks: --particle 4 for a 4x4 sheet
--preview  writes one picture to look at: 3x3 repeat or full image, greyscale, seen from far away
--bleed    writes name_bleed.png with colours extended under the transparent pixels
"""
import os
import re
import sys

import numpy as np

FILES = []          # images or folders, used inside Blender
STUDS = None
METRES = None
ENGINE = "roblox"
TILE = False
STYLE = "smooth"
PREVIEW = ""
BLEED = False
PARTICLE = 0        # 1 = single effect image, 4 = 4x4 flipbook

KINDS = {
    "normal": r"normal|nrm|_n$|nor$",
    "roughness": r"rough",
    "metalness": r"metal",
    "emissive": r"emissi|glow",
    "colour": r"colou?r|albedo|diffuse|base",
}


def load(path):
    """Image as an array height x width x 4, values 0-255, top row first."""
    try:
        from PIL import Image
    except ImportError:
        import bpy
        image = bpy.data.images.load(os.path.abspath(path), check_existing=False)
        w, h = image.size
        data = np.empty(w * h * 4, dtype=np.float32)
        image.pixels.foreach_get(data)
        bpy.data.images.remove(image)
        return data.reshape(h, w, 4)[::-1] * 255
    with Image.open(path) as image:
        return np.asarray(image.convert("RGBA"), dtype=np.float32)


def save(path, data):
    data = np.clip(data, 0, 255)
    if data.shape[2] == 3:
        data = np.dstack([data, np.full(data.shape[:2], 255, dtype=np.float32)])
    try:
        from PIL import Image
    except ImportError:
        import bpy
        h, w = data.shape[:2]
        image = bpy.data.images.new("check_tmp", w, h, alpha=True)
        image.pixels.foreach_set((data[::-1] / 255).astype(np.float32).ravel())
        image.filepath_raw, image.file_format = os.path.abspath(path), "PNG"
        image.save()
        bpy.data.images.remove(image)
        return
    Image.fromarray(np.round(data).astype(np.uint8), "RGBA" if data.shape[2] == 4 else "RGB").save(path)


def kind_of(path, rgb):
    name = os.path.splitext(os.path.basename(path))[0].lower()
    for kind, pattern in KINDS.items():
        if re.search(pattern, name):
            return kind
    mean = rgb.reshape(-1, 3).mean(axis=0)
    return "normal" if mean[2] > 200 and abs(mean[0] - 128) < 25 and abs(mean[1] - 128) < 25 else "colour"


def shrink(data, factor):
    h, w = (s // factor * factor for s in data.shape[:2])
    cut = data[:h, :w]
    return cut.reshape(h // factor, factor, w // factor, factor, -1).mean(axis=(1, 3))


def grow(data, factor):
    return data.repeat(factor, axis=0).repeat(factor, axis=1)


def luma(rgb):
    return rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32)


def hexes(rgb, mask, count=6):
    """Most common colours, close shades merged."""
    flat = rgb[mask]
    if not len(flat):
        return "none"
    keys, where, n = np.unique((flat // 24).astype(int), axis=0, return_inverse=True, return_counts=True)
    where = where.ravel()
    best = np.argsort(-n)[:count]
    return ", ".join("#%02x%02x%02x %d%%" % (*flat[where == i].mean(axis=0).astype(int), round(100 * n[i] / len(flat)))
                     for i in best)


def check_size(rgba, kind, notes):
    h, w = rgba.shape[:2]
    if any(s & (s - 1) for s in (w, h)):
        notes.append("size is not a power of two (64, 128, 256, 512, 1024)")
    if max(w, h) > 1024:
        notes.append("larger than 1024, only worth it for big surfaces seen up close")
    if STUDS or METRES:
        density, unit, low, high = (w / METRES, "metre", 100, 1100) if METRES else (w / STUDS, "stud", 24, 160)
        notes.append(f"info: {density:.0f} pixels per {unit}")
        if STYLE == "pixel":
            if abs(density - round(density)) > 0.01:
                notes.append(f"pixels per {unit} is not a whole number")
        elif density < low:
            notes.append(f"below {low} pixels per {unit}, looks blurry up close")
        elif density > high:
            notes.append(f"above {high} pixels per {unit}, a smaller image looks the same in the game")
    if STYLE == "pixel":
        for k in (32, 16, 8, 4, 2):
            if min(w, h) // k >= 8 and w % k == 0 and h % k == 0 and np.array_equal(grow(rgba[::k, ::k], k), rgba):
                notes.append(f"enlarged {k}x, upload the original {w // k}x{h // k} and set ResampleMode to Pixelated")
                break
    elif kind == "colour" and min(w, h) >= 128:
        half = shrink(rgba[..., :3], 2)
        lost = np.abs(grow(half, 2) - rgba[..., :3]).max(axis=2)
        if np.percentile(lost, 99.5) < 3:
            notes.append("no fine detail, half the size would look the same")


def check_colour(rgba, notes):
    rgb, alpha = rgba[..., :3], rgba[..., 3]
    seen = (alpha > 127) & (rgb.sum(axis=2) > 0 if has_gaps(rgb) else True)
    light = luma(rgb)
    if seen.any():
        lit = light[seen]
        notes.append("info: main colours " + hexes(rgb, seen))
        if PARTICLE:
            if (rgb.max(axis=2) - rgb.min(axis=2))[seen].max() < 12 and lit.max() < 200:
                notes.append("grey image without white, tinted colours will look dull")
            return
        if (lit < 8).mean() > 0.02:
            notes.append(f"{100 * (lit < 8).mean():.0f}% nearly black, shadows should keep a colour")
        if (lit > 250).mean() > 0.02 and STYLE != "stud":
            notes.append(f"{100 * (lit > 250).mean():.0f}% nearly white, highlights are burnt out")
        low, high = np.percentile(lit, [5, 95])
        if high - low < 8 and STYLE != "stud":
            notes.append(f"almost one flat tone (brightness {low:.0f} to {high:.0f} of 255)")
        rich = rgb.max(axis=2) - rgb.min(axis=2)
        if (rich[seen] > 215).mean() > 0.4:
            notes.append("more than 40% at full saturation, keep that for small accents")
    if STYLE == "pixel":
        count = len(np.unique(rgb[alpha > 0].astype(int), axis=0))
        if count > 48:
            notes.append(f"{count} colours, pixel art needs a small palette")
    elif min(light.shape) >= 128 and light.std() > 4:
        kept = shrink(light[..., None], 8).std() / light.std()
        if kept < 0.4:
            notes.append("most of the contrast is fine noise, it turns into flat grey from a distance")


def has_gaps(rgb):
    """Baked model textures leave pure black between the UV islands."""
    return not TILE and (rgb.sum(axis=2) == 0).mean() > 0.005


def check_alpha(rgba, notes):
    rgb, alpha = rgba[..., :3], rgba[..., 3]
    if alpha.min() > 254:
        return
    clear, soft = alpha < 1, (alpha > 8) & (alpha < 247)
    notes.append(f"info: {100 * clear.mean():.0f}% transparent, {100 * soft.mean():.0f}% half transparent")
    if STYLE == "pixel" and soft.any():
        notes.append("half transparent pixels, pixel art uses only 0 or 255")
    near, weight = np.zeros_like(rgb), np.zeros(alpha.shape, dtype=np.float32)
    solid = alpha > 127
    for dy in range(-3, 4):
        for dx in range(-3, 4):
            here = np.roll(solid, (dy, dx), (0, 1))
            near += np.roll(rgb, (dy, dx), (0, 1)) * here[..., None]
            weight += here
    ring = clear & (weight > 0)
    if ring.any():
        gap = np.abs(rgb[ring] - near[ring] / weight[ring][:, None]).mean()
        if gap > 30:
            notes.append("wrong colour hidden under the transparent edge, gives a dark or light rim (use --bleed)")
    if PARTICLE:
        size = min(alpha.shape) // PARTICLE
        rows, cols = np.arange(alpha.shape[0]) % size, np.arange(alpha.shape[1]) % size
        rim = (rows < 2) | (rows >= size - 2)
        if max(alpha[rim].max(), alpha[:, (cols < 2) | (cols >= size - 2)].max()) > 40:
            notes.append("touches the border of the " + ("frame, shows up in the next one" if PARTICLE > 1 else "image, gives a hard cut (fine for trails and beams)"))
    elif clear.mean() > 0.6:
        notes.append("more than 60% empty, crop it or cut the mesh closer to the shape")


def check_tile(data, kind, notes):
    for axis, side in ((0, "top and bottom"), (1, "left and right")):
        inside = np.abs(np.diff(data, axis=axis)).mean(axis=(1 - axis, 2))
        wrap = np.abs(np.take(data, 0, axis) - np.take(data, -1, axis)).mean()
        if wrap > 1.5 and wrap > 1.35 * np.percentile(inside, 99):
            notes.append(f"visible seam between {side}")
    if kind != "colour":
        return
    light = luma(data)
    h, w = light.shape
    y, x = np.mgrid[0:h, 0:w]
    plane = np.c_[x.ravel() / w - 0.5, y.ravel() / h - 0.5, np.ones(h * w)]
    slope = np.linalg.lstsq(plane, light.ravel(), rcond=None)[0][:2]
    if np.abs(slope).max() > 14:
        notes.append("one side is brighter than the other, repeats as stripes")
    if min(h, w) >= 64:
        cells = shrink(light[..., None], min(h, w) // 8)[..., 0]
        off = np.abs(cells - np.median(cells))
        if off.max() > 14 and off.max() > 3.6 * np.median(off) + 6:
            row, col = np.unravel_index(off.argmax(), off.shape)
            notes.append(f"one spot stands out ({100 * (col + .5) / cells.shape[1]:.0f}% from the left, "
                         f"{100 * (row + .5) / cells.shape[0]:.0f}% from the top), the eye will find it in every repeat")


def check_normal(rgb, notes):
    n = rgb / 127.5 - 1
    used = np.abs(np.linalg.norm(n, axis=2) - 1) < 0.15
    gaps = rgb.sum(axis=2) == 0
    if (used | gaps).mean() < 0.9:
        notes.append("not a clean normal map, maybe saved with colour correction (needs Non-Color)")
        return
    n = n[..., :2] / np.maximum(n[..., 2:], 0.2)
    if np.abs(n[used]).max() < 0.03:
        notes.append("completely flat, leave it out")
        return
    if np.abs(n[used].mean(axis=0)).max() > 0.12:
        notes.append("leans to one side, the whole surface will be lit wrong")
    if np.percentile(np.abs(n[used]), 98) > 2.5:
        notes.append("very strong relief, will look noisy and too realistic")
    # A height field has no curl. With OpenGL green the two mixed derivatives match.
    dx, dy = n[..., 0], n[..., 1]
    a = -(np.roll(dx, -1, 0) - np.roll(dx, 1, 0))[2:-2, 2:-2]  # rows go down, so flip to y up
    b = (np.roll(dy, -1, 1) - np.roll(dy, 1, 1))[2:-2, 2:-2]
    ok = used[2:-2, 2:-2]
    good, bad = np.square(a - b)[ok].mean(), np.square(a + b)[ok].mean()
    if ENGINE == "unreal" and bad > 1.5 * good:
        notes.append("green channel looks like OpenGL. Unreal expects DirectX: flip green, or tick Flip Green Channel on the texture")
    elif ENGINE != "unreal" and good > 1.5 * bad:
        notes.append(f"green channel looks inverted (DirectX). {ENGINE.capitalize()} needs OpenGL: flip green")
    elif max(good, bad) <= 1.5 * min(good, bad):
        notes.append("info: could not tell OpenGL from DirectX, check in the game that bumps stick out")


def check_mask(rgb, kind, notes):
    if np.abs(rgb - rgb.mean(axis=2, keepdims=True)).max() > 6:
        notes.append("contains colour, this map must be greyscale")
    value = rgb.mean(axis=2) / 255
    if value.max() - value.min() < 0.02:
        notes.append(f"the same value everywhere ({value.mean():.2f})"
                     + (", 64 px is enough" if min(value.shape) > 64 else ""))
    painted = value[value > 0] if has_gaps(rgb) else value
    if kind == "roughness" and np.median(painted) < 0.2:
        notes.append("almost a mirror")
    if kind == "metalness" and ((value > 0.2) & (value < 0.8)).mean() > 0.25:
        notes.append("many values between metal and not metal, use close to 0 or 1")
    if kind == "emissive" and (value > 0.5).mean() > 0.5:
        notes.append("more than half of the surface glows, glow works as an accent")


def bleed(rgba):
    """Spread the edge colours outwards under the transparent pixels. Alpha stays the same."""
    out, filled = rgba.copy(), rgba[..., 3] > 0
    if not filled.any():
        return out
    for _ in range(max(out.shape[:2])):
        if filled.all():
            break
        total, weight = np.zeros_like(out[..., :3]), np.zeros(filled.shape, dtype=np.float32)
        padded, mask = np.pad(out[..., :3], ((1, 1), (1, 1), (0, 0))), np.pad(filled, 1)
        for dy in range(3):
            for dx in range(3):
                part = mask[dy:dy + filled.shape[0], dx:dx + filled.shape[1]]
                total += padded[dy:dy + filled.shape[0], dx:dx + filled.shape[1]] * part[..., None]
                weight += part
        new = ~filled & (weight > 0)
        out[new, :3] = total[new] / weight[new][:, None]
        filled |= new
    return out


def fit(data, side=384):
    """Nearest-neighbour resize, averaging first when it gets smaller."""
    while min(data.shape[:2]) >= side * 2:
        data = shrink(data, 2)
    y = np.arange(side) * data.shape[0] // side
    x = np.arange(side) * data.shape[1] // side
    return data[y][:, x]


def panels(rgba):
    rgb, alpha = rgba[..., :3], rgba[..., 3:] / 255
    if alpha.min() < 0.99:
        views = [rgb * alpha + 20 * (1 - alpha), rgb * alpha + 235 * (1 - alpha), rgb]
    else:
        small = rgba[..., :3] if min(rgba.shape[:2]) <= 256 else shrink(rgb, min(rgba.shape[:2]) // 256)
        first = np.tile(small, (3, 3, 1)) if TILE else rgb
        far = shrink(first, max(1, min(first.shape[:2]) // 48))
        views = [first, luma(first)[..., None].repeat(3, axis=2), far]
    line = np.full((384, 8, 3), 255, dtype=np.float32)
    row = []
    for view in views:
        row += [fit(view), line]
    return np.hstack(row[:-1])


def collect(paths):
    files = []
    for path in paths:
        if os.path.isdir(path):
            files += [os.path.join(path, f) for f in sorted(os.listdir(path))
                      if f.lower().endswith((".png", ".jpg", ".jpeg", ".tga", ".bmp"))]
        else:
            files.append(path)
    return files


def main(paths):
    files, rows = collect(paths), []
    print(f"== TEXTURES ({STYLE} style) ==")
    for path in files:
        rgba = load(path)
        rgb, notes = rgba[..., :3], []
        kind = kind_of(path, rgb)
        check_size(rgba, kind, notes)
        if kind == "colour":
            check_colour(rgba, notes)
            check_alpha(rgba, notes)
        elif kind == "normal":
            check_normal(rgb, notes)
        else:
            check_mask(rgb, kind, notes)
        if TILE:
            check_tile(rgb, kind, notes)
        problems = sum(not n.startswith("info") for n in notes)
        print(f"{os.path.basename(path)}: {kind}, {rgba.shape[1]}x{rgba.shape[0]}, "
              + (f"{problems} to look at" if problems else "ok"))
        for note in notes:
            print("  - " + note)
        if BLEED and rgba[..., 3].min() < 255:
            target = os.path.splitext(path)[0] + "_bleed.png"
            save(target, bleed(rgba))
            print("  - info: wrote " + target)
        rows.append(panels(rgba))
    if not files:
        print("no images found")
    if PREVIEW and rows:
        gap = np.full((8, rows[0].shape[1], 3), 255, dtype=np.float32)
        save(PREVIEW, np.vstack([part for row in rows for part in (row, gap)][:-1]))
        print(f"preview: {PREVIEW} (each row: {'3x3 repeat' if TILE else 'image'}, greyscale, far away; "
              "with transparency: on dark, on light, hidden colours)")


if __name__ == "__main__":
    if FILES or "bpy" in sys.modules:
        main(FILES)
    else:
        import argparse
        cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
        cli.add_argument("paths", nargs="+")
        cli.add_argument("--studs", type=float)
        cli.add_argument("--metres", "--meters", type=float)
        cli.add_argument("--engine", choices=["roblox", "unreal", "unity", "godot", "web"], default="roblox")
        cli.add_argument("--tile", action="store_true")
        cli.add_argument("--style", choices=["smooth", "stud", "pixel"], default="smooth")
        cli.add_argument("--particle", type=int, nargs="?", const=1, default=0)
        cli.add_argument("--preview", default="")
        cli.add_argument("--bleed", action="store_true")
        args = cli.parse_args()
        STUDS, TILE, STYLE, PREVIEW, BLEED = args.studs, args.tile, args.style, args.preview, args.bleed
        PARTICLE, METRES, ENGINE = args.particle, args.metres, args.engine
        main(args.paths)

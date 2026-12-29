"""Makes, checks and packs the maps of a PBR material, for any engine.

    python pbr_maps.py check textures/                      reads every material set, changes nothing
    python pbr_maps.py make Bricks_Height.png --depth 0.03  normal, ambient occlusion, edge and cavity masks from a height map
    python pbr_maps.py pack textures/ --engine unreal       writes the files that engine wants into textures/unreal/

A set is a group of files with the same start: Bricks_Color.png, Bricks_Normal.png, Bricks_Roughness.png,
Bricks_Metalness.png, Bricks_AO.png, Bricks_Height.png, Bricks_Emissive.png. Other common endings work too.

--depth   real depth of the relief as a part of the image width: bricks 2 m wide with 4 cm joints = 0.02
--engine  unreal, unity, godot, web or roblox
--dx      the normal maps in the folder are DirectX (green down). Without it: OpenGL (green up)
--tile    for make: the image repeats, so it is wrapped at the border
--ao      for roblox: how strongly AO is painted into the colour, because there is no slot for it (0 to 1)

Needs numpy and Pillow. Originals are never changed.
"""
import argparse
import os
import re
import sys

import numpy as np
from PIL import Image

KINDS = {
    "color": "basecolor|base_color|albedo|diffuse|color|colour|diff|col",
    "normal": "normal_opengl|normal_directx|normalgl|normaldx|normal|nor_gl|nor_dx|nrm|nor",
    "roughness": "roughness|rough|rgh",
    "metalness": "metalness|metallic|metal|met",
    "ao": "ambientocclusion|ambient_occlusion|occlusion|ao",
    "height": "height|displacement|disp|bump",
    "emissive": "emissivemask|emissive|emission|glow",
}
NAME = re.compile(r"^(.*?)[_\-. ](" + "|".join(KINDS.values()) + r")$", re.I)

WHERE = {
    "unreal": "colour: sRGB on. ORM and normal: sRGB off, compression Masks and Normalmap. R = occlusion, G = roughness, B = metallic",
    "unity": "colour: sRGB on. MaskMap: sRGB off, goes into both Metallic Map and Occlusion Map (URP) or Mask Map (HDRP). Normal: texture type Normal map",
    "godot": "ORMMaterial3D: ORM into the ORM slot, normal into Normal Map. The import sets the colour space when a texture is used in its slot",
    "web": "MeshStandardMaterial: ORM into aoMap, roughnessMap and metalnessMap (same texture). colorSpace = SRGBColorSpace only for the colour map",
    "roblox": "SurfaceAppearance or MaterialVariant: ColorMap, NormalMap, RoughnessMap, MetalnessMap, emissive as mask",
}


def load(path):
    """0 to 1, height x width x channels. 16-bit images keep their precision."""
    image = Image.open(path)
    if image.mode in ("I;16", "I", "F"):
        data = np.asarray(image, dtype=np.float32)
        return (data / (65535 if data.max() > 255 else 255))[..., None]
    if image.mode == "P":
        image = image.convert("RGBA")
    data = np.asarray(image, dtype=np.float32) / 255
    return data[..., None] if data.ndim == 2 else data


def grey(data):
    return data[..., 0] if data.shape[2] < 3 else data[..., :3].mean(axis=2)


def save(path, data):
    data = (np.clip(data, 0, 1) * 255 + 0.5).astype(np.uint8)
    Image.fromarray(data[..., 0] if data.ndim == 3 and data.shape[2] == 1 else data).save(path)
    return path


def fitted(data, size):
    if data.shape[:2] == size:
        return data
    planes = [np.asarray(Image.fromarray(data[..., c]).resize((size[1], size[0]), Image.BICUBIC)) for c in range(data.shape[2])]
    return np.clip(np.dstack(planes), 0, 1)


def sets(folder):
    found = {}
    files = [folder] if os.path.isfile(folder) else [os.path.join(folder, f) for f in sorted(os.listdir(folder))]
    for path in files:
        stem, ending = os.path.splitext(os.path.basename(path))
        hit = NAME.match(stem)
        if ending.lower() not in (".png", ".jpg", ".jpeg", ".tga", ".tif", ".tiff", ".webp") or not hit:
            continue
        kind = next(k for k, names in KINDS.items() if re.fullmatch(names, hit.group(2), re.I))
        found.setdefault(hit.group(1), {}).setdefault(kind, path)
    return found


# Check ------------------------------------------------------------------------

def check(name, files):
    notes, info = [], []
    data = {k: load(p) for k, p in files.items()}
    sizes = {k: d.shape[:2] for k, d in data.items()}
    if "color" not in data:
        return ["no colour map found, only: " + ", ".join(files)], info
    colour = data["color"][..., :3] if data["color"].shape[2] >= 3 else np.repeat(data["color"][..., :1], 3, axis=2)
    size = colour.shape[:2]
    used = data["color"][..., 3] > 0.5 if data["color"].shape[2] == 4 else np.ones(size, bool)
    used &= colour.max(axis=2) > 0  # pure black is the empty space between baked UV islands
    if not used.any():
        return ["the colour map is empty"], info
    metal = grey(fitted(data["metalness"], size)) if "metalness" in data else np.zeros(size, np.float32)
    level = 255 * (colour @ np.array([0.2126, 0.7152, 0.0722], np.float32))
    plain, bare = used & (metal < 0.5), used & (metal > 0.5)

    if plain.any():
        dark, bright = (level[plain] < 30).mean(), (level[plain] > 243).mean()
        if dark > 0.05:
            notes.append(f"{100 * dark:.0f}% of the colour is darker than 30 of 255. No light can make it readable, lift it to 40-60")
        if bright > 0.02:
            notes.append(f"{100 * bright:.0f}% of the colour is brighter than 243 of 255. It will glow in the sun, stay below 240")
        strong = (colour.max(axis=2) - colour.min(axis=2))[plain]
        if (strong > 0.92).mean() > 0.1:
            notes.append(f"{100 * (strong > 0.92).mean():.0f}% of the colour is pure and fully saturated. Light has nothing left to add, take it back to about 85%")
    if bare.any():
        weak = (colour.max(axis=2)[bare] < 0.6).mean()
        if weak > 0.2:
            notes.append(f"{100 * weak:.0f}% of the bare metal has a dark colour. Raw metal reflects 70% or more: at least 180 of 255. Rust, paint and dirt are not metal")
    if "metalness" in data:
        between = ((metal > 0.2) & (metal < 0.8))[used].mean()
        if between > 0.1:
            notes.append(f"{100 * between:.0f}% of the metalness lies between metal and not metal. Use 0 or 1, greys only at borders")
        if metal[used].max() < 0.02:
            info.append("no metal in it, the metalness map can go")
    if "roughness" in data:
        rough = grey(fitted(data["roughness"], size))
        low, high, middle = np.percentile(rough[used], [2, 98, 50])
        info.append(f"roughness {low:.2f} to {high:.2f}, middle {middle:.2f}")
        if high - low < 0.04:
            notes.append("roughness is the same everywhere. A number does that without a texture. If it is a real surface, vary it by 0.1 to 0.2")
        if low < 0.04:
            notes.append("roughness close to 0: perfect mirror, flickers in the distance. Start at 0.05-0.1 for polished surfaces")
        if bare.any() and plain.any():
            if abs(np.median(rough[bare]) - np.median(rough[plain])) < 0.08:
                notes.append("metal and the rest have the same roughness. They separate far better with different values")
    else:
        notes.append("no roughness map. It separates materials more than colour does")
    if "ao" in data:
        ao = grey(data["ao"])
        if ao.min() < 0.05 and (ao < 0.15).mean() > 0.05:
            notes.append("ambient occlusion is almost black in places, soften it to at least 0.2-0.3")
        if ao.mean() < 0.6:
            notes.append(f"ambient occlusion darkens everything (average {ao.mean():.2f}). It belongs into gaps only")
        small = fitted(data["ao"][..., :1], size)[..., 0]
        if small.std() > 0.03 and level.std() > 1 and abs(np.corrcoef(small[used], level[used])[0, 1]) > 0.75:
            notes.append("the colour map already contains this occlusion. Use it in one place, or gaps get double shadows")
    if "normal" in data and data["normal"].shape[2] >= 3:
        n = data["normal"][..., :3] * 2 - 1
        length = np.linalg.norm(n, axis=2)
        if (np.abs(length - 1) > 0.15).mean() > 0.1:
            notes.append("normal map is not clean, probably saved or resized with colour correction")
    for k, s in sizes.items():
        if k != "color" and (s[0] > size[0] or s[1] > size[1]):
            notes.append(f"{k} is larger than the colour map ({s[1]}x{s[0]} against {size[1]}x{size[0]})")
        if any(v & (v - 1) for v in s):
            notes.append(f"{k} is {s[1]}x{s[0]}, not a power of two")
    return notes, info


# Make -------------------------------------------------------------------------

def shifted(h, dy, dx, tile):
    if tile:
        return np.roll(h, (-dy, -dx), (0, 1))
    y = np.clip(np.arange(h.shape[0]) + dy, 0, h.shape[0] - 1)
    x = np.clip(np.arange(h.shape[1]) + dx, 0, h.shape[1] - 1)
    return h[y][:, x]


def blurred(h, radius, tile):
    for axis in (0, 1):  # three box blurs look like a Gaussian
        for _ in range(3):
            pad = [(0, 0), (0, 0)]
            pad[axis] = (radius + 1, radius)
            sums = np.cumsum(np.pad(h, pad, mode="wrap" if tile else "edge"), axis=axis, dtype=np.float64)
            upper = sums.take(range(2 * radius + 1, sums.shape[axis]), axis=axis)
            lower = sums.take(range(0, sums.shape[axis] - 2 * radius - 1), axis=axis)
            h = ((upper - lower) / (2 * radius + 1)).astype(np.float32)
    return h


def make(path, depth, tile, dx):
    height = grey(load(path))
    rows, cols = height.shape
    h = height * depth * cols  # relief in pixels, so slopes are real slopes
    gx = (shifted(h, 0, 1, tile) - shifted(h, 0, -1, tile)) / 2
    gy = (shifted(h, 1, 0, tile) - shifted(h, -1, 0, tile)) / 2  # rows go down
    normal = np.dstack([-gx, gy, np.ones_like(h)])
    if dx:
        normal[..., 1] *= -1
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)

    # Occlusion: how much of the sky is hidden by higher ground in 12 directions
    hidden = np.zeros_like(h)
    reach = max(6, int(0.06 * cols))
    steps = np.unique(np.geomspace(1, reach, 9).astype(int))
    for angle in np.arange(12) * np.pi / 6:
        rise = np.zeros_like(h)
        for s in steps:
            y, x = int(round(np.sin(angle) * s)), int(round(np.cos(angle) * s))
            if y or x:
                rise = np.maximum(rise, (shifted(h, y, x, tile) - h) / np.hypot(y, x))
        hidden += np.square(rise / np.sqrt(1 + rise * rise))
    ao = 1 - hidden / 12

    detail = height - blurred(height, max(2, cols // 128), tile)
    span = max(np.percentile(np.abs(detail), 99), 1e-4)
    base = NAME.match(os.path.splitext(os.path.basename(path))[0])
    start = os.path.join(os.path.dirname(path) or ".", base.group(1) if base else os.path.splitext(os.path.basename(path))[0])
    print("== PBR MAPS ==")
    for ending, data in (("Normal", normal / 2 + 0.5), ("AO", ao), ("Edges", detail / span), ("Cavity", -detail / span)):
        target = f"{start}_{ending}.png"
        if os.path.exists(target):
            target = f"{start}_{ending}_new.png"
        print("- " + save(target, data))
    slope = np.degrees(np.arctan(np.percentile(np.hypot(gx, gy), 95)))
    print(f"- steep parts lean by {slope:.0f} degrees" + (". Very strong, lower --depth" if slope > 60 else ". Hardly visible, raise --depth" if slope < 8 else ""))
    print("- Edges is for light wear, Cavity for dirt. Mix them into the colour gently, 10 to 25%")


# Pack -------------------------------------------------------------------------

def pack(name, files, out, engine, dx, ao_strength):
    data = {k: load(p) for k, p in files.items()}
    largest = max((d.shape[:2] for k, d in data.items() if k in ("roughness", "metalness", "ao")), default=None)
    done, notes = [], []

    def channel(kind, empty):
        if kind in data:
            return fitted(data[kind], largest)[..., 0] if data[kind].shape[2] < 3 else grey(fitted(data[kind], largest))
        notes.append(f"no {kind} map, {empty} used")
        return np.full(largest, empty, np.float32)

    if "color" in data:
        colour = data["color"]
        if engine == "roblox" and "ao" in data and ao_strength > 0:
            ao = grey(fitted(data["ao"], colour.shape[:2]))
            colour = colour.copy()
            shade = 1 - ao_strength * (1 - ao)
            colour[..., 0] *= shade
            colour[..., 1] *= shade ** 0.95
            colour[..., 2] *= shade ** 0.8  # shadows lean towards blue instead of black
            notes.append(f"AO painted into the colour at {ao_strength:.0%}")
        done.append(save(os.path.join(out, f"{name}_Color.png"), colour))
    if largest:
        if engine in ("unreal", "godot", "web"):
            packed = np.dstack([channel("ao", 1.0), channel("roughness", 0.8), channel("metalness", 0.0)])
            done.append(save(os.path.join(out, f"{name}_ORM.png"), packed))
        elif engine == "unity":
            packed = np.dstack([channel("metalness", 0.0), channel("ao", 1.0), np.zeros(largest, np.float32), 1 - channel("roughness", 0.8)])
            done.append(save(os.path.join(out, f"{name}_MaskMap.png"), packed))
        else:
            for kind, ending in (("roughness", "Roughness"), ("metalness", "Metalness")):
                if kind in data:
                    done.append(save(os.path.join(out, f"{name}_{ending}.png"), grey(data[kind])))
    if "normal" in data:
        normal = data["normal"][..., :3].copy()
        if dx != (engine == "unreal"):
            normal[..., 1] = 1 - normal[..., 1]
            notes.append("green of the normal map flipped")
        done.append(save(os.path.join(out, f"{name}_Normal.png"), normal))
    if "emissive" in data:
        done.append(save(os.path.join(out, f"{name}_Emissive.png"), data["emissive"]))
    return done, notes


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("task", choices=["check", "make", "pack"])
    cli.add_argument("path")
    cli.add_argument("--engine", choices=list(WHERE))
    cli.add_argument("--depth", type=float, default=0.02)
    cli.add_argument("--dx", action="store_true")
    cli.add_argument("--tile", action="store_true")
    cli.add_argument("--ao", type=float, default=0.6)
    args = cli.parse_args()
    if args.task == "make":
        return make(args.path, args.depth, args.tile, args.dx)
    found = sets(args.path)
    if not found:
        sys.exit("No material sets found. Names must end in _Color, _Normal, _Roughness, _Metalness, _AO, _Height or _Emissive")
    if args.task == "pack":
        if not args.engine:
            sys.exit("pack needs --engine")
        out = os.path.join(args.path if os.path.isdir(args.path) else os.path.dirname(args.path), args.engine)
        os.makedirs(out, exist_ok=True)
        print(f"== PACKED FOR {args.engine.upper()} ==")
        for name, files in found.items():
            done, notes = pack(name, files, out, args.engine, args.dx, args.ao)
            print(name + ": " + ", ".join(os.path.basename(d) for d in done))
            for n in notes:
                print("  - " + n)
        print(f"Folder: {out}\n{WHERE[args.engine]}")
        return
    print("== PBR SETS ==")
    for name, files in found.items():
        notes, info = check(name, files)
        print(f"{name}: {', '.join(files)}" + (", ok" if not notes else f", {len(notes)} to look at"))
        for n in notes:
            print("  - " + n)
        for n in info:
            print("  - info: " + n)


if __name__ == "__main__":
    main()

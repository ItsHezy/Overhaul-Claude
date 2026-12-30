"""Makes a landscape from rules: big shape, warped noise, rain erosion, flat places, paths, materials, plants.

    python terrain_gen.py out/ --kind hills --size 1024 --height 120 --engine roblox
    python terrain_gen.py out/ --kind island --size 800 --height 90 --water 12 --flat 400,400,60 --path 400,400 640,250
    python terrain_gen.py out/ --kind mountains --size 2000 --height 500 --res 1009 --engine unreal --plants 3000

Sizes are world units: studs in Roblox, metres elsewhere. The same --seed gives the same landscape again.
--flat x,z,radius   a level place for a spawn, a village, a fight. Can be repeated
--path x,z x,z ...  a walkable way through these points. Can be repeated
--steps 6           clear steps for a stylized look, with soft edges
--plants 800        about so many plants and rocks in families, away from paths, flat places, water and cliffs

Always written: terrain_preview.png (look at it first), height.png (16 bit), masks.png (R rock, G wet, B shore, A walkable).
roblox: terrain_1.luau ... to run one after the other in Edit mode. unity: height.raw. unreal: scale values for the import.
godot, web: terrain.glb in pieces with vertex colours, and height.f32 (raw floats, for collision and placing things).
Needs numpy and Pillow. Nothing is changed in your project.
"""
import argparse
import json
import math
import os
import struct
from collections import deque

import numpy as np
from PIL import Image

MATERIALS = [  # name in Roblox, colour in the preview and in vertex colours
    ("Grass", (108, 158, 72)), ("LeafyGrass", (84, 134, 62)), ("Rock", (128, 122, 118)), ("Ground", (134, 104, 74)),
    ("Sand", (222, 200, 146)), ("Snow", (240, 244, 250)), ("Mud", (98, 80, 60)),
]
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"


# noise ------------------------------------------------------------------------------------------------------------
def noise(x, y, seed):
    """Gradient noise, about -1 to 1."""
    xi, yi = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    xf, yf = x - xi, y - yi
    u, v = xf ** 3 * (xf * (xf * 6 - 15) + 10), yf ** 3 * (yf * (yf * 6 - 15) + 10)

    def corner(dx, dy):
        h = ((xi + dx) * 374761393 + (yi + dy) * 668265263 + seed * 1274126177) & 0xFFFFFFFF
        h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
        angle = ((h ^ (h >> 16)) & 0xFFFF) / 65536 * 2 * math.pi
        return np.cos(angle) * (xf - dx) + np.sin(angle) * (yf - dy)

    top = corner(0, 0) * (1 - u) + corner(1, 0) * u
    bottom = corner(0, 1) * (1 - u) + corner(1, 1) * u
    return (top * (1 - v) + bottom * v) * 1.5


def fbm(x, y, seed, octaves=6, gain=0.5, ridged=False):
    total, size, amount, norm = 0, 1.0, 1.0, 0
    for i in range(octaves):
        n = noise(x * size + i * 17.3, y * size - i * 9.1, seed + i)
        total = total + amount * ((1 - np.abs(n)) ** 2 if ridged else n)
        norm += amount
        size, amount = size * 2.03, amount * gain
    return total / norm


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def base_shape(kind, u, v, seed):
    """Height 0 to 1. The big form decides, the fine noise only decorates."""
    wx = fbm(u * 2.5 + 31, v * 2.5, seed + 50, 4) * 0.22  # bending the coordinates makes shapes look grown, not random
    wy = fbm(u * 2.5, v * 2.5 + 57, seed + 60, 4) * 0.22
    x, y = u + wx, v + wy
    soft = fbm(x * 3.2, y * 3.2, seed, 6) * 0.5 + 0.5
    if kind == "mountains":
        ridges = fbm(x * 2.4, y * 2.4, seed + 7, 7, 0.52, ridged=True)
        mask = smooth(0.32, 0.72, fbm(u * 1.6 + 9, v * 1.6, seed + 3, 3) * 0.5 + 0.5)
        return 0.16 * soft + 0.84 * ridges * (0.18 + 0.82 * mask)
    if kind == "canyon":
        river = np.abs(v - 0.5 - 0.16 * np.sin(u * 5 + seed) - wy * 0.7)
        wall = smooth(0.03, 0.17, river)
        return 0.05 + 0.1 * soft * wall + 0.72 * wall + 0.13 * fbm(x * 4, y * 4, seed + 5, 5) * wall
    if kind == "island":
        away = np.sqrt((u - 0.5) ** 2 + (v - 0.5) ** 2) * 2 + wx * 1.2
        return np.clip(smooth(1.0, 0.25, away) * (0.32 + 0.75 * soft), 0, None)
    if kind == "plateau":
        return smooth(0.38, 0.42, soft) * 0.32 + smooth(0.53, 0.57, soft) * 0.32 + smooth(0.66, 0.7, soft) * 0.24 + soft * 0.12
    return soft  # hills


# shaping ----------------------------------------------------------------------------------------------------------
def sample(h, x, y):
    n = h.shape[0]
    xi, yi = np.clip(x.astype(int), 0, n - 2), np.clip(y.astype(int), 0, n - 2)
    fx, fy = x - xi, y - yi
    a, b, c, d = h[yi, xi], h[yi, xi + 1], h[yi + 1, xi], h[yi + 1, xi + 1]
    height = a * (1 - fx) * (1 - fy) + b * fx * (1 - fy) + c * (1 - fx) * fy + d * fx * fy
    gx = (b - a) * (1 - fy) + (d - c) * fy
    gy = (c - a) * (1 - fx) + (d - b) * fx
    return height, gx, gy, xi, yi, fx, fy


def erode(h, amount, rng, life=48):
    """Rain drops run downhill, take soil where they are fast and leave it where they are slow. h in cells."""
    n = h.shape[0]
    flow = np.zeros_like(h)
    drops = int(n * n * 0.9 * amount)
    batch = max(256, n * n // 60)
    for start in range(0, drops, batch):
        count = min(batch, drops - start)
        x, y = rng.uniform(1, n - 2.01, count), rng.uniform(1, n - 2.01, count)
        dx, dy = np.zeros(count), np.zeros(count)
        speed, water, soil = np.ones(count), np.ones(count), np.zeros(count)
        for _ in range(life):
            height, gx, gy, xi, yi, fx, fy = sample(h, x, y)
            dx, dy = dx * 0.08 - gx * 0.92, dy * 0.08 - gy * 0.92
            length = np.hypot(dx, dy) + 1e-9
            dx, dy = dx / length, dy / length
            nx, ny = x + dx, y + dy
            alive = (nx > 1) & (nx < n - 2.01) & (ny > 1) & (ny < n - 2.01) & (water > 0.02)
            if not alive.any():
                break
            x, y, nx, ny, dx, dy, speed, water, soil, height, xi, yi, fx, fy = (
                a[alive] for a in (x, y, nx, ny, dx, dy, speed, water, soil, height, xi, yi, fx, fy))
            drop = sample(h, nx, ny)[0] - height
            room = np.maximum(-drop, 0.01) * speed * water * 5
            give = np.where(drop > 0, np.minimum(drop, soil), np.where(soil > room, (soil - room) * 0.3, 0))
            take = np.where((drop <= 0) & (soil <= room), np.minimum((room - soil) * 0.25, -drop * 0.8), 0)
            change = give - take
            soil = soil - change
            for ox, oy, w in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
                np.add.at(h, (yi + oy, xi + ox), np.clip(change * w, -0.12, 0.12))
            np.add.at(flow, (yi, xi), water)
            speed = np.sqrt(np.maximum(speed ** 2 - drop * 4, 0.01))
            water = water * 0.97
            x, y = nx, ny
    return h, flow


def slide(h, limit, rounds):
    """Slopes steeper than the limit crumble. Keeps cliffs from becoming needles. limit = height per cell."""
    for _ in range(rounds):
        move = np.zeros_like(h)
        for axis in (0, 1):
            d = np.diff(h, axis=axis)
            over = np.sign(d) * np.maximum(np.abs(d) - limit, 0) * 0.22
            low = [slice(None)] * 2
            high = [slice(None)] * 2
            low[axis], high[axis] = slice(0, -1), slice(1, None)
            move[tuple(low)] += over
            move[tuple(high)] -= over
        h = h + move
    return h


def blur(a, times=1):
    for _ in range(times):
        p = np.pad(a, 1, mode="edge")
        a = (p[1:-1, 1:-1] * 4 + (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) * 2
             + p[:-2, :-2] + p[:-2, 2:] + p[2:, :-2] + p[2:, 2:]) / 16
    return a


def path_line(points, cell, n):
    """Points along a smooth curve through the given ones."""
    p = np.array(points, float) / cell
    if len(p) < 3:
        return np.array([p[0] + (p[-1] - p[0]) * t for t in np.linspace(0, 1, int(np.hypot(*(p[-1] - p[0])) * 2) + 2)])
    q = np.vstack([p[0] * 2 - p[1], p, p[-1] * 2 - p[-2]])
    out = []
    for i in range(1, len(q) - 2):
        a, b, c, d = q[i - 1:i + 3]
        for t in np.linspace(0, 1, int(np.hypot(*(c - b)) * 2) + 2):
            out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return np.clip(np.array(out), 0, n - 1.01)


def carve(h, line, half, cell, bank):
    """Lays a way into the ground: even across, gentle along, cut in uphill and filled downhill."""
    n = h.shape[0]
    along = sample(h, line[:, 0], line[:, 1])[0]
    width = max(5, int(len(along) * 0.12) | 1)
    padded = np.pad(along, width // 2, mode="edge")
    along = np.convolve(padded, np.ones(width) / width, "valid")
    yy, xx = np.mgrid[0:n, 0:n]
    best, level = np.full((n, n), 1e9), np.zeros((n, n))
    for (px, py), z in zip(line, along):
        reach = int(half + bank) + 2
        x0, x1 = max(0, int(px) - reach), min(n, int(px) + reach + 2)
        y0, y1 = max(0, int(py) - reach), min(n, int(py) + reach + 2)
        d = np.hypot(xx[y0:y1, x0:x1] - px, yy[y0:y1, x0:x1] - py)
        near = d < best[y0:y1, x0:x1]
        best[y0:y1, x0:x1] = np.where(near, d, best[y0:y1, x0:x1])
        level[y0:y1, x0:x1] = np.where(near, z, level[y0:y1, x0:x1])
    w = 1 - smooth(half, half + bank, best)
    return h * (1 - w) + level * w, best <= half


# plants -----------------------------------------------------------------------------------------------------------
def plants(h, size, cell, allowed, damp, amount, rng):
    """Families instead of a carpet: a big tree, small ones around it, bushes at the edge, flowers in the gap."""
    n = h.shape[0]
    group = smooth(-0.12, 0.3, fbm(*np.meshgrid(np.linspace(0, 5, n), np.linspace(0, 5, n)), 991, 4))
    placed, grid, out = {}, 4.0, []
    unit = size / 1000 if size > 1000 else 1

    def put(kind, x, z, space, scale):
        if not (0 <= x < size - cell and 0 <= z < size - cell) or not allowed[int(z / cell), int(x / cell)]:
            return False
        gx, gz, reach = int(x // grid), int(z // grid), int(space // grid) + 1
        for i in range(gx - reach, gx + reach + 1):
            for j in range(gz - reach, gz + reach + 1):
                for ox, oz, os in placed.get((i, j), ()):
                    if (ox - x) ** 2 + (oz - z) ** 2 < ((space + os) / 2) ** 2:
                        return False
        placed.setdefault((gx, gz), []).append((x, z, space))
        y = float(sample(h, np.array([x / cell]), np.array([z / cell]))[0][0]) * cell
        out.append({"kind": kind, "x": round(x, 2), "y": round(y, 2), "z": round(z, 2), "turn": int(rng.integers(0, 360)),
                    "scale": round(scale, 2), "lean": round(float(rng.uniform(0, 5)), 1), "tint": round(float(rng.uniform(-1, 1)), 2)})
        return True

    tries = 0
    while len(out) < amount and tries < amount * 12:
        tries += 1
        x, z = rng.uniform(0, size, 2)
        thick = group[min(n - 1, int(z / cell)), min(n - 1, int(x / cell))]
        if rng.random() > thick ** 1.5 + 0.02:
            continue
        if thick < 0.25 or not put("tree_big", x, z, 15 * unit, rng.uniform(0.9, 1.2)):
            put(rng.choice(["rock", "bush", "flower"]), x, z, 4, rng.uniform(0.8, 1.2))
            continue
        for kind, low, high, near, far, space in (("tree_small", 2, 5, 11, 26, 8), ("bush", 2, 5, 8, 30, 4), ("flower", 3, 8, 5, 24, 1.5), ("rock", 0, 3, 5, 28, 4)):
            for _ in range(int(rng.integers(low, high + 1))):
                a, d = rng.uniform(0, 2 * math.pi), rng.uniform(near, far) * unit
                put(kind, x + math.cos(a) * d, z + math.sin(a) * d, space, rng.uniform(0.8, 1.2))
    return out


# output -----------------------------------------------------------------------------------------------------------
ROBLOX = '''-- Part {part} of {parts}. Run in Edit mode. Writes terrain only inside its own area, {width} x {depth} studs.
-- Undo with Ctrl+Z, or clear the area with workspace.Terrain:FillBlock(..., Enum.Material.Air).
local X, Y, Z = {x}, {y}, {z}          -- lower corner in studs, multiples of 4
local NX, NZ = {nx}, {nz}              -- columns of 4 studs
local STEP = {step}                    -- studs per height unit
local WATER = {water}                  -- water level above Y in studs, 0 = none
local NAMES = {{ {names} }}
local DATA = [[{data}]]
local LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
local value = {{}}
for i = 1, 64 do value[string.byte(LETTERS, i)] = i - 1 end
local terrain = workspace.Terrain
local TILE = 32
for x0 = 0, NX - 1, TILE do
	for z0 = 0, NZ - 1, TILE do
		local wide, deep, top = math.min(TILE, NX - x0), math.min(TILE, NZ - z0), WATER
		local height, kind = {{}}, {{}}
		for x = 1, wide do
			height[x], kind[x] = {{}}, {{}}
			for z = 1, deep do
				local at = ((x0 + x - 1) * NZ + z0 + z - 1) * 3
				local a, b, c = string.byte(DATA, at + 1, at + 3)
				height[x][z] = (value[a] * 64 + value[b]) * STEP
				kind[x][z] = Enum.Material[NAMES[value[c] + 1]]
				top = math.max(top, height[x][z])
			end
		end
		local layers = math.ceil(top / 4) + 1
		local materials, fill = table.create(wide), table.create(wide)
		for x = 1, wide do
			materials[x], fill[x] = table.create(layers), table.create(layers)
			for y = 1, layers do
				local m, f = table.create(deep), table.create(deep)
				local bottom = (y - 1) * 4
				for z = 1, deep do
					local solid = math.clamp((height[x][z] - bottom) / 4, 0, 1)
					if solid > 0 then
						m[z], f[z] = kind[x][z], solid
					elseif bottom < WATER then
						m[z], f[z] = Enum.Material.Water, math.clamp((WATER - bottom) / 4, 0, 1)
					else
						m[z], f[z] = Enum.Material.Air, 0
					end
				end
				materials[x][y], fill[x][y] = m, f
			end
		end
		local corner = Vector3.new(X + x0 * 4, Y, Z + z0 * 4)
		terrain:WriteVoxels(Region3.new(corner, corner + Vector3.new(wide, layers, deep) * 4), 4, materials, fill)
	end
	task.wait()
end
print("terrain part {part} of {parts} done")
'''


def write_roblox(out, h, material, water, thick):
    n = h.shape[0]
    low, high = h.min(), h.max()
    step = (high - low + thick) / 4095
    code = np.round((h - low + thick) / step).astype(int)
    block, files = 128, []
    starts = [(x, z) for x in range(0, n, block) for z in range(0, n, block)]
    for i, (x0, z0) in enumerate(starts):
        nx, nz = min(block, n - x0), min(block, n - z0)
        rows = []
        for x in range(x0, x0 + nx):
            for z in range(z0, z0 + nz):
                c = code[z, x]
                rows.append(LETTERS[c >> 6] + LETTERS[c & 63] + LETTERS[material[z, x]])
        name = f"terrain_{i + 1}.luau"
        with open(os.path.join(out, name), "w", encoding="utf8") as f:
            f.write(ROBLOX.format(part=i + 1, parts=len(starts), width=nx * 4, depth=nz * 4, x=(x0 - n // 2) * 4, y=-int(thick), z=(z0 - n // 2) * 4,
                                  nx=nx, nz=nz, step=f"{step:.6f}", water=f"{water - low + thick:.2f}" if water > low else 0,
                                  names=", ".join(f'"{m[0]}"' for m in MATERIALS), data="".join(rows)))
        files.append(name)
    return files, low


def write_glb(path, h, colour, cell, size, pieces):
    """One node per piece, so that pieces outside the view are not drawn."""
    n = h.shape[0]
    gy, gx = np.gradient(h, cell)
    normal = np.dstack([-gx, np.ones_like(h), -gy])
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    linear = ((colour / 255) ** 2.2).astype(np.float32)
    blob, views, accessors, meshes, nodes = bytearray(), [], [], [], []

    def add(array, target, kind, component, bounds=False):
        data = array.tobytes()
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data), "target": target})
        blob.extend(data + b"\0" * (-len(data) % 4))
        item = {"bufferView": len(views) - 1, "componentType": component, "count": len(array), "type": kind}
        if bounds:
            item["min"], item["max"] = array.min(0).tolist(), array.max(0).tolist()
        accessors.append(item)
        return len(accessors) - 1

    edges = np.linspace(0, n - 1, pieces + 1).astype(int)
    for i in range(pieces):
        for j in range(pieces):
            zs, xs = np.arange(edges[i], edges[i + 1] + 1), np.arange(edges[j], edges[j + 1] + 1)
            zz, xx = np.meshgrid(zs, xs, indexing="ij")
            points = np.stack([xx * cell - size / 2, h[zz, xx], zz * cell - size / 2], -1).reshape(-1, 3).astype(np.float32)
            a = (np.arange(len(zs) - 1)[:, None] * len(xs) + np.arange(len(xs) - 1)[None]).ravel()
            b, c, d = a + 1, a + len(xs), a + len(xs) + 1
            faces = np.stack([a, c, b, b, c, d], 1).ravel().astype(np.uint32)
            meshes.append({"primitives": [{"attributes": {
                "POSITION": add(points, 34962, "VEC3", 5126, True),
                "NORMAL": add(normal[zz, xx].reshape(-1, 3).astype(np.float32), 34962, "VEC3", 5126),
                "COLOR_0": add(linear[zz, xx].reshape(-1, 3), 34962, "VEC3", 5126)},
                "indices": add(faces, 34963, "SCALAR", 5125), "material": 0}]})
            nodes.append({"mesh": len(meshes) - 1, "name": f"terrain_{i}_{j}"})
    doc = {"asset": {"version": "2.0", "generator": "overhaul terrain_gen"}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": meshes,
           "materials": [{"name": "terrain", "pbrMetallicRoughness": {"metallicFactor": 0, "roughnessFactor": 0.9}}],
           "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(text) + len(blob)) + struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(blob), 0x004E4942) + blob)


def biggest_area(mask):
    n, seen, best = mask.shape[0], ~mask, 0
    seen = seen.copy()
    for sy, sx in zip(*np.nonzero(mask)):
        if seen[sy, sx]:
            continue
        seen[sy, sx], queue, count = True, deque([(sy, sx)]), 0
        while queue:
            y, x = queue.popleft()
            count += 1
            for a, b in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= a < n and 0 <= b < n and not seen[a, b]:
                    seen[a, b] = True
                    queue.append((a, b))
        best = max(best, count)
    return best


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("out")
    cli.add_argument("--kind", choices=["hills", "mountains", "island", "canyon", "plateau"], default="hills")
    cli.add_argument("--engine", choices=["roblox", "unity", "unreal", "godot", "web"], default="roblox")
    cli.add_argument("--size", type=float, default=1024, help="side length in world units")
    cli.add_argument("--height", type=float, default=120, help="from the lowest to the highest point")
    cli.add_argument("--res", type=int, default=0, help="samples per side")
    cli.add_argument("--seed", type=int, default=1)
    cli.add_argument("--erosion", type=float, default=None, help="0 = none, 1 = strong, 2 = old and worn. Without it the kind decides")
    cli.add_argument("--steps", type=int, default=0)
    cli.add_argument("--water", type=float, default=None, help="water level above the lowest point")
    cli.add_argument("--snow", type=float, default=None, help="snow from this height on")
    cli.add_argument("--flat", action="append", default=[], metavar="x,z,radius")
    cli.add_argument("--path", action="append", nargs="+", default=[], metavar="x,z")
    cli.add_argument("--path-width", type=float, default=0)
    cli.add_argument("--plants", type=int, default=0)
    a = cli.parse_args()
    if a.erosion is None:
        a.erosion = {"hills": 0.7, "mountains": 1.0, "island": 0.6, "canyon": 0.4, "plateau": 0.2}[a.kind] * (0.4 if a.steps else 1)

    usual = {"roblox": int(a.size // 4), "unity": 513, "unreal": 505, "godot": 257, "web": 257}[a.engine]
    n = int(a.size // 4) if a.engine == "roblox" else (a.res or usual)
    cell = 4.0 if a.engine == "roblox" else a.size / (n - 1)
    a.size = cell * (n if a.engine == "roblox" else n - 1)
    rng = np.random.default_rng(a.seed)
    os.makedirs(a.out, exist_ok=True)

    v, u = np.mgrid[0:n, 0:n] / (n - 1)
    h = base_shape(a.kind, u, v, a.seed)
    h = (h - h.min()) / (h.max() - h.min()) * a.height / cell  # from here on in cells, so that slopes are real
    flow = np.zeros_like(h)
    if a.erosion > 0:
        h, flow = erode(h, a.erosion, rng)
        h = slide(h, math.tan(math.radians(62)), 20)
        h = blur(h)
    if a.steps:
        s = (h - h.min()) / (h.max() - h.min()) * a.steps
        part = s - np.floor(s)
        h = (np.floor(s) + 0.12 * part + 0.88 * smooth(0.72, 0.98, part)) / a.steps * a.height / cell
    h = h - h.min()

    flat, way = np.zeros((n, n), bool), np.zeros((n, n), bool)
    yy, xx = np.mgrid[0:n, 0:n]
    for text in a.flat:
        x, z, r = (float(k) / cell for k in text.split(","))
        d = np.hypot(xx - x, yy - z)
        level = float(np.median(h[d <= max(r, 1.5)]))
        if a.water is not None:
            level = max(level, a.water / cell + 1.5)
        w = 1 - smooth(r, r * 1.7 + 3, d)
        h = h * (1 - w) + level * w
        flat |= d <= r
    character = 5 if a.engine == "roblox" else 1.8
    width = a.path_width or character * 2.4
    for points in a.path:
        line = path_line([[float(k) for k in p.split(",")] for p in points], cell, n)
        h, on = carve(h, line, width / 2 / cell, cell, max(3, character * 2 / cell))
        way |= on
    h = h - h.min()  # the lowest point is 0, in every file
    real = h * cell

    gy, gx = np.gradient(h)
    slope = np.degrees(np.arctan(np.hypot(gx, gy)))
    wet = np.clip(blur(flow, 1) / max(np.percentile(flow, 99.3), 1e-6), 0, 1) if a.erosion > 0 else np.zeros_like(h)
    water = a.water if a.water is not None else -1.0
    shore = (real < water + character * 0.8) & (a.water is not None)
    wobble = fbm(u * 24, v * 24, a.seed + 200, 3) * 6  # no ruler lines between materials
    material = np.zeros((n, n), int)
    material[fbm(u * 9, v * 9, a.seed + 210, 3) > 0.12] = 1
    material[(wet > 0.62) & (slope < 30)] = 3
    if a.snow is not None:
        material[(real + wobble > a.snow) & (slope < 48)] = 5
    material[slope + wobble > 40] = 2
    material[shore & (slope < 40)] = 4
    material[way] = 3
    under = real < water
    material[under & (slope < 40)] = 4
    colour = np.array([m[1] for m in MATERIALS], float)[material]
    walk = (slope < 32) & ~under

    done = []
    Image.fromarray((np.clip((real - real.min()) / max(np.ptp(real), 1e-6), 0, 1) * 65535).astype(np.uint16)).save(os.path.join(a.out, "height.png"))
    Image.fromarray((np.dstack([np.clip((slope - 25) / 25, 0, 1), wet, shore & ~under, walk]) * 255).astype(np.uint8), "RGBA").save(os.path.join(a.out, "masks.png"))
    done += ["height.png", "masks.png"]
    grown = []
    if a.plants:
        clear = blur((way | flat).astype(float), max(1, int(round(character * 0.8 / cell)))) > 0.02
        grown = plants(h, a.size, cell, walk & (slope < 28) & ~clear & ~shore, wet, a.plants, rng)
        for p in grown:  # same origin as the terrain: the middle of the map
            p["x"], p["z"] = round(p["x"] - a.size / 2, 2), round(p["z"] - a.size / 2, 2)
        with open(os.path.join(a.out, "plants.json"), "w") as f:
            json.dump(grown, f, separators=(",", ":"))
        done.append("plants.json")
    if a.engine == "roblox":
        names, low = write_roblox(a.out, real, material, water, 64)
        done += names
        if grown:
            with open(os.path.join(a.out, "plants.luau"), "w") as f:
                f.write("-- kind, x, y, z, turn in degrees, scale, lean in degrees, tint -1 to 1. Clone your own models at these places.\nreturn {\n")
                f.writelines(f'\t{{ "{p["kind"]}", {p["x"]}, {p["y"]}, {p["z"]}, {p["turn"]}, {p["scale"]}, {p["lean"]}, {p["tint"]} }},\n' for p in grown)
                f.write("}\n")
            done.append("plants.luau")
    elif a.engine == "unity":
        (np.clip((real - real.min()) / max(np.ptp(real), 1e-6), 0, 1) * 65535).astype("<u2").tofile(os.path.join(a.out, "height.raw"))
        done.append("height.raw")
    elif a.engine in ("godot", "web"):
        write_glb(os.path.join(a.out, "terrain.glb"), real, colour, cell, a.size, max(1, round(n / 64)))
        real.astype("<f4").tofile(os.path.join(a.out, "height.f32"))
        done += ["terrain.glb", "height.f32"]

    # preview
    light = np.array([-0.55, 0.62, -0.55]) / np.linalg.norm([-0.55, 0.62, -0.55])
    normal = np.dstack([-gx, np.ones_like(h), -gy]) / np.sqrt(1 + gx ** 2 + gy ** 2)[..., None]
    shade = np.clip((normal * light).sum(2), 0, 1)
    view = colour * (0.42 + 0.78 * shade[..., None])
    deep = np.clip((water - real) / max(a.height * 0.12, 1e-6), 0, 1)[..., None]
    view = np.where(under[..., None], (1 - deep) * (view * 0.35 + np.array([70, 175, 190]) * 0.65) + deep * np.array([24, 84, 140]), view)
    side = 640
    big = Image.fromarray(np.clip(view, 0, 255).astype(np.uint8)).resize((side, side), Image.BICUBIC)
    dots = {"tree_big": (24, 70, 30, 5), "tree_small": (38, 96, 40, 3), "bush": (60, 120, 50, 2), "flower": (240, 120, 150, 1), "rock": (90, 90, 96, 2)}
    pixels = big.load()
    for p in grown:
        r, g, b, s = dots[p["kind"]]
        px, pz = int((p["x"] / a.size + 0.5) * side), int((p["z"] / a.size + 0.5) * side)
        for i in range(-s, s + 1):
            for j in range(-s, s + 1):
                if i * i + j * j <= s * s and 0 <= px + i < side and 0 <= pz + j < side:
                    pixels[px + i, pz + j] = (r, g, b)
    warm = np.dstack([np.clip(slope / 60, 0, 1), np.clip(1 - np.abs(slope - 25) / 25, 0, 1) * 0.8, walk * 0.55]) * 255
    sheet = Image.new("RGB", (side + side // 2 + 8, side), (20, 20, 24))
    sheet.paste(big, (0, 0))
    sheet.paste(Image.fromarray(warm.astype(np.uint8)).resize((side // 2, side // 2 - 4)), (side + 8, 0))
    sheet.paste(Image.fromarray((wet * 255).astype(np.uint8)).resize((side // 2, side // 2 - 4)), (side + 8, side // 2 + 4))
    sheet.save(os.path.join(a.out, "terrain_preview.png"))

    land = max((~under).sum(), 1)
    share, joined = walk.sum() / land, biggest_area(walk) / max(walk.sum(), 1)
    print("== TERRAIN ==")
    print(f"- {a.kind}, {a.size:g} x {a.size:g}, {np.ptp(real):.0f} high, one sample every {cell:.3g}, seed {a.seed}")
    print(f"- walkable (below 32 degrees): {share:.0%} of the land, the largest connected part has {joined:.0%} of it")
    if share < 0.35:
        print("  little room to play: lower --height, add --flat and --path, or use --steps")
    if joined < 0.8:
        print("  separate areas: connect them with --path")
    if a.water is not None:
        print(f"- under water: {under.mean():.0%}")
    if grown:
        print("- plants: " + ", ".join(f"{sum(p['kind'] == k for p in grown)} {k}" for k in dots))
    if a.engine == "unreal":
        print(f"- Landscape import: height.png, scale X and Y {cell * 100:.4g}, Z {np.ptp(real) * 100 / 512:.4g}. Good sizes for --res: 505, 1009, 2017, 4033")
    if a.engine == "unity":
        print(f"- Terrain: import height.raw, 16 bit, Windows byte order, resolution {n}, size {a.size:g} x {np.ptp(real):.4g} x {a.size:g}. Good sizes for --res: 257, 513, 1025, 2049")
    print("- written: " + ", ".join(done + ["terrain_preview.png"]))
    print("- terrain_preview.png: map, on the right the slopes (red = too steep, blue tint = walkable) and where water runs. Look at it before you import anything")


if __name__ == "__main__":
    main()

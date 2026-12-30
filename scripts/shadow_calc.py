"""Works out sharp and stable sun shadows: how to split the distance, how big one shadow pixel gets, which bias fits.

    python shadow_calc.py --distance 80 --engine unity
    python shadow_calc.py --distance 60 --cascades 4 --map 4096 --fov 70 --engine godot

--distance  how far from the camera shadows are drawn, in metres (Unreal too, the output is converted)
--map       size of the shadow map. Unity and Godot cut it into tiles: with 2 to 4 cascades each one only gets half the side
--mix       0 = equal steps, 1 = logarithmic. Without it the best value is searched

The number to watch is "screen pixels per shadow pixel". 1-3 looks sharp, above 6 you see steps and crawling edges.
"""
import argparse
import math


def splits(near, far, count, mix):
    return [mix * near * (far / near) ** (i / count) + (1 - mix) * (near + (far - near) * i / count) for i in range(1, count + 1)]


def radius(a, b, wide):
    """Smallest ball around a slice of the view. A ball keeps its size when the camera turns, so the shadow does not crawl."""
    z = min((a + b) / 2 * (1 + wide * wide), b)
    return math.sqrt((b * wide) ** 2 + (b - z) ** 2)


def rows(near, far, count, mix, tile, fov, aspect, height):
    tall = math.tan(math.radians(fov) / 2)
    wide = tall * math.hypot(1, aspect)
    out, start = [], near
    for end in splits(near, far, count, mix):
        texel = 2 * radius(start, end, wide) / tile
        seen = lambda z: 2 * z * tall / height  # size of one screen pixel at this distance
        out.append((start, end, texel, texel / seen(max(start, 2.0)), texel / seen(end)))
        start = end
    return out


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--distance", type=float, default=60)
    cli.add_argument("--near", type=float, default=0.3)
    cli.add_argument("--cascades", type=int, default=4)
    cli.add_argument("--map", type=int, default=0)
    cli.add_argument("--fov", type=float, default=60, help="vertical")
    cli.add_argument("--aspect", type=float, default=16 / 9)
    cli.add_argument("--height", type=int, default=1080, help="pixels of the screen")
    cli.add_argument("--mix", type=float, default=-1)
    cli.add_argument("--engine", choices=["unity", "unreal", "godot", "web"], default="unity")
    a = cli.parse_args()
    a.cascades = max(1, min(a.cascades, 10 if a.engine == "unreal" else 4))
    size = a.map or {"unity": 4096, "unreal": 2048, "godot": 4096, "web": 2048}[a.engine]
    tiled = a.engine in ("unity", "godot") and a.cascades > 1
    tile = size // 2 if tiled else size
    make = lambda mix: rows(a.near, a.distance, a.cascades, mix, tile, a.fov, a.aspect, a.height)
    mix = a.mix if a.mix >= 0 else min((m / 50 for m in range(0, 51)), key=lambda m: max(r[3] for r in make(m)))
    table = make(mix)
    print("== SUN SHADOWS ==")
    print(f"- {a.cascades} cascades to {a.distance:g} m, {tile} px each" + (f" (a {size} map cut into tiles)" if tiled else "") + f", mix {mix:.2f}")
    print("  from     to       one shadow pixel   screen pixels per shadow pixel, at the start and the end")
    for start, end, texel, first, last in table:
        print(f"  {start:6.1f}  {end:6.1f} m   {texel * 100:6.1f} cm          {first:5.1f}   {last:5.1f}")
    worst = max(r[3] for r in table)
    if worst > 6:
        print(f"- too coarse ({worst:.1f}). Shorter distance first, then one more cascade, then a bigger map")
    ends = [r[1] / a.distance for r in table[:-1]]
    print(f"- normal bias about {table[0][2] * 1.5:.3f} m near the camera (1-2 shadow pixels). Smaller = stripes, bigger = shadows leave the feet")
    if a.engine == "unity":
        print(f"- URP asset: Max Distance {a.distance:g}, Cascade Count {a.cascades}, splits " + " / ".join(f"{e:.3f}" for e in ends) + ", Normal Bias 1, Depth Bias 1, Soft Shadows on")
    elif a.engine == "godot":
        print(f"- DirectionalLight3D: directional_shadow_max_distance {a.distance:g}" + "".join(f", directional_shadow_split_{i + 1} {e:.3f}" for i, e in enumerate(ends)) + ", directional_shadow_blend_splits on")
        print(f"- project setting rendering/lights_and_shadows/directional_shadow/size = {size}")
    elif a.engine == "unreal":
        first = table[0][1] / a.distance
        exponent = 1.0
        for i in range(10, 41):  # each cascade is this many times longer than the one before
            e = i / 10
            if 1 / sum(e ** k for k in range(a.cascades)) >= first * 0.98:
                exponent = e
        print(f"- only without Virtual Shadow Maps. Directional light: Dynamic Shadow Distance {a.distance * 100:g}, Num Dynamic Shadow Cascades {a.cascades}, Distribution Exponent {exponent:.1f}, Transition Fraction 0.1")
        print(f"- r.Shadow.MaxCSMResolution {size}")
    else:
        print(f"- CSMShadowNode(light, {{ cascades: {a.cascades}, maxFar: {a.distance:g}, mode: 'custom', customSplitsCallback: (n, near, far, out) => out.push({', '.join(f'{r[1] / a.distance:.3f}' for r in table)}) }})")
        print(f"- light.shadow.mapSize.set({size}, {size}); light.shadow.normalBias = {table[0][2] * 1.5:.3f}")


if __name__ == "__main__":
    main()

"""Designs water waves that roll like real ones (Gerstner waves) and writes them for your engine.

    python waves.py out/ --length 40 --height 3 --engine godot
    python waves.py out/ --length 12 --height 0.5 --choppy 0.4 --engine web       a calm lake
    python waves.py out/ --length 90 --height 9 --choppy 0.9 --engine unreal      a storm

--length   distance between two crests of the biggest wave, in world units
--height   from trough to crest in a normal moment, same unit
--choppy   0 = round and soft, 1 = as sharp as possible without the surface folding over itself
--wind     direction the waves travel to, in degrees. 0 = +X, 90 = +Z
--unit     m (default) or stud. Only changes gravity, that means how fast waves of a size move

Long waves travel faster than short ones. That is what makes water believable, so the speeds are calculated, not chosen.
All waves repeat together after --loop seconds. Send the time modulo that number, then nothing jumps or gets jerky.

Written: waves_preview.png, waves.json, and godot: water.gdshader + waves.gd, web: water.js (three.js, TSL),
unity and unreal: waves.hlsl. For Roblox use waves.luau, it calculates the same waves by itself.
Needs numpy and Pillow.
"""
import argparse
import json
import math
import os

import numpy as np
from PIL import Image, ImageDraw

SHRINK = [1, 0.77, 0.52, 0.35, 0.23, 0.15, 0.1, 0.065]  # wavelengths compared to the longest one
TURN = [8, -26, 31, -52, 44, -9, 68, -75]                # degrees away from the wind. Two long waves that cross break up the straight rows


def design(length, height, choppy=0.6, wind=0.0, spread=1.0, count=6, gravity=9.81, speed=1.0, loop=120.0):
    waves = []
    share = sum(s ** 1.1 for s in SHRINK[:count])
    for i in range(count):
        wave = length * SHRINK[i]
        k = 2 * math.pi / wave
        omega = max(1, round(math.sqrt(gravity * k) * speed * loop / (2 * math.pi))) * 2 * math.pi / loop
        angle = math.radians(wind + TURN[i] * spread)
        waves.append({"x": math.cos(angle), "z": math.sin(angle), "k": k, "omega": omega, "a": height * 0.72 * SHRINK[i] ** 1.1 / share, "phase": (i * 2.399) % (2 * math.pi)})
    slope = sum(w["k"] * w["a"] for w in waves)
    q = min(choppy * 1.3 / slope, 1.8)  # all crests hardly ever meet in one point, so a little more than the safe limit
    for w in waves:
        w["q"] = q * w["a"]  # sideways movement
    return waves


def surface(waves, x, z, t):
    """Displaced position, normal and how much the surface is squeezed (1 = calm, 0 = about to fold)."""
    px, py, pz = np.array(x, float), np.zeros_like(x, float), np.array(z, float)
    xx, xz, zz, yx, yz = np.ones_like(px), np.zeros_like(px), np.ones_like(px), np.zeros_like(px), np.zeros_like(px)
    for w in waves:
        a = w["k"] * (w["x"] * x + w["z"] * z) - w["omega"] * t + w["phase"]
        s, c = np.sin(a), np.cos(a)
        px, pz, py = px + w["q"] * w["x"] * c, pz + w["q"] * w["z"] * c, py + w["a"] * s
        squeeze = w["q"] * w["k"] * s
        xx, zz, xz = xx - squeeze * w["x"] ** 2, zz - squeeze * w["z"] ** 2, xz - squeeze * w["x"] * w["z"]
        yx, yz = yx + w["a"] * w["k"] * w["x"] * c, yz + w["a"] * w["k"] * w["z"] * c
    n = np.stack([yz * xz - zz * yx, zz * xx - xz * xz, yx * xz - xx * yz], -1)
    return px, py, pz, n / np.linalg.norm(n, axis=-1, keepdims=True), xx * zz - xz * xz


def height_at(waves, x, z, t, rounds=4):
    """Height of the water above a fixed point. The surface moves sideways too, so look for the point that lands here."""
    sx, sz = np.array(x, float), np.array(z, float)
    for _ in range(rounds):
        px, py, pz, _, _ = surface(waves, sx, sz, t)
        sx, sz = sx - (px - x), sz - (pz - z)
    return surface(waves, sx, sz, t)[1]


def numbers(waves):
    f = lambda v: f"{v:.6g}" if "." in f"{v:.6g}" or "e" in f"{v:.6g}" else f"{v:.6g}.0"
    return ([[f(w["x"]), f(w["z"]), f(w["k"]), f(w["omega"])] for w in waves], [[f(w["a"]), f(w["q"]), f(w["phase"]), "0.0"] for w in waves])


BODY = """
	{v3} p = {v3}({x}, 0.0, {z}); {f} xx = 1.0, xz = 0.0, zz = 1.0, yx = 0.0, yz = 0.0;
	for (int i = 0; i < WAVES; i++) {{
		{f} angle = WAVE_A[i].z * dot(WAVE_A[i].xy, {at}) - WAVE_A[i].w * t + WAVE_B[i].z, s = sin(angle), c = cos(angle);
		p += {v3}(WAVE_B[i].y * WAVE_A[i].x * c, WAVE_B[i].x * s, WAVE_B[i].y * WAVE_A[i].y * c);
		{f} squeeze = WAVE_B[i].y * WAVE_A[i].z * s, slope = WAVE_B[i].x * WAVE_A[i].z * c;
		xx -= squeeze * WAVE_A[i].x * WAVE_A[i].x; zz -= squeeze * WAVE_A[i].y * WAVE_A[i].y; xz -= squeeze * WAVE_A[i].x * WAVE_A[i].y;
		yx += slope * WAVE_A[i].x; yz += slope * WAVE_A[i].y;
	}}
	{normal} = normalize({v3}(yz * xz - zz * yx, zz * xx - xz * xz, yx * xz - xx * yz));
	{squeezed} = xx * zz - xz * xz;
"""


def godot(waves, loop):
    a, b = numbers(waves)
    rows = lambda t: ", ".join(f"vec4({', '.join(r)})" for r in t)
    body = BODY.format(v3="vec3", f="float", x="at.x", z="at.y", at="at", normal="normal", squeezed="squeezed")
    shader = f"""shader_type spatial;
render_mode cull_disabled, depth_draw_always;
// Water with rolling waves. On a PlaneMesh with a cell size below a sixth of the shortest wave you want to see as shape.
// Set wave_time from waves.gd, so that picture and floating things use the same clock.
const int WAVES = {len(waves)};
const vec4 WAVE_A[WAVES] = {{ {rows(a)} }}; // direction, 2 pi / length, speed
const vec4 WAVE_B[WAVES] = {{ {rows(b)} }}; // height, sideways, phase
uniform float wave_time = 0.0;
uniform vec3 shallow : source_color = vec3(0.20, 0.72, 0.70);
uniform vec3 deep : source_color = vec3(0.02, 0.17, 0.32);
uniform vec3 foam_colour : source_color = vec3(0.95, 0.98, 1.0);
uniform float clear_depth = 6.0;       // how deep you can see
uniform float shore_foam = 0.7;        // width of the foam where water meets land
uniform float crest_foam : hint_range(0.0, 1.0) = 0.45;
uniform sampler2D foam_texture : repeat_enable, filter_linear_mipmap, hint_default_white;
uniform sampler2D ripples : repeat_enable, filter_linear_mipmap, hint_normal;
uniform float ripple_size = 7.0;
uniform float ripple_strength = 0.35;
uniform sampler2D depth_texture : hint_depth_texture, repeat_disable, filter_nearest;
uniform sampler2D screen_texture : hint_screen_texture, repeat_disable, filter_linear_mipmap;
varying vec2 rest; // position before the waves move it

vec3 waves(vec2 at, float t, out vec3 normal, out float squeezed) {{{body}	return p;
}}

void vertex() {{
	rest = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xz;
	vec3 n; float squeezed;
	vec3 p = waves(rest, wave_time, n, squeezed);
	VERTEX = (inverse(MODEL_MATRIX) * vec4(p.x, p.y + MODEL_MATRIX[3].y, p.z, 1.0)).xyz;
	NORMAL = n;
}}

float behind(vec2 uv, mat4 inverse_projection) {{ // distance to what lies behind the water
	vec4 v = inverse_projection * vec4(uv * 2.0 - 1.0, texture(depth_texture, uv).r, 1.0);
	return -v.z / v.w;
}}

void fragment() {{
	vec3 n; float squeezed;
	waves(rest, wave_time, n, squeezed); // again per pixel: small waves shade correctly on a coarse mesh
	vec2 drift = wave_time * vec2(0.05, 0.03);
	vec2 small = texture(ripples, rest / ripple_size + drift).xy + texture(ripples, rest.yx / (ripple_size * 0.63) - drift * 1.3).xy - 1.0;
	n = normalize(n + vec3(small.x, 0.0, small.y) * ripple_strength);
	NORMAL = normalize((VIEW_MATRIX * vec4(FRONT_FACING ? n : -n, 0.0)).xyz);
	float here = -VERTEX.z;
	vec2 bent = SCREEN_UV + NORMAL.xy * 0.03;
	if (behind(bent, INV_PROJECTION_MATRIX) < here) bent = SCREEN_UV; // do not show things in front of the water
	float thick = max(behind(bent, INV_PROJECTION_MATRIX) - here, 0.0);
	float edge = behind(SCREEN_UV, INV_PROJECTION_MATRIX) - here;
	if (edge < -0.02) edge = 1000.0; // something in front of the water is not a shore
	float dark = 1.0 - exp(-thick * 2.0 / clear_depth);
	vec3 body_colour = mix(shallow, deep, dark);
	float pattern = texture(foam_texture, rest * 0.13 + drift).r * 0.6 + texture(foam_texture, rest * 0.31 - drift).r * 0.4;
	float foam = smoothstep(1.0, 0.0, max(edge, 0.0) / shore_foam) + smoothstep(0.7, 0.2, squeezed) * crest_foam * 2.4;
	foam = smoothstep(0.45, 0.75, foam * (0.45 + pattern * 0.8));
	vec3 seen = textureLod(screen_texture, bent, dark * 3.0).rgb;
	ALBEDO = mix(body_colour * (0.25 + 0.75 * dark), foam_colour, foam);
	EMISSION = seen * mix(vec3(1.0), shallow, 0.5) * (1.0 - dark) * (1.0 - foam);
	ROUGHNESS = mix(0.06, 0.8, foam);
	SPECULAR = 0.5;
}}
"""
    gd = f"""extends MeshInstance3D
# On the water mesh. Moves the clock of the shader and tells other nodes how high the water is.
const LOOP := {loop:g}
const A := [{", ".join("[" + ", ".join(r) + "]" for r in a)}]
const B := [{", ".join("[" + ", ".join(r) + "]" for r in b)}]
var time := 0.0

func _process(delta: float) -> void:
	time = fmod(time + delta, LOOP)
	var m := get_active_material(0) as ShaderMaterial
	if m: m.set_shader_parameter("wave_time", time)

func moved(x: float, z: float) -> Vector3:
	var p := Vector3(x, 0.0, z)
	for i in A.size():
		var angle: float = A[i][2] * (A[i][0] * x + A[i][1] * z) - A[i][3] * time + B[i][2]
		p += Vector3(B[i][1] * A[i][0] * cos(angle), B[i][0] * sin(angle), B[i][1] * A[i][1] * cos(angle))
	return p

func height_at(x: float, z: float) -> float: # world height of the water above this point
	var sx := x
	var sz := z
	for i in 4:
		var p := moved(sx, sz)
		sx -= p.x - x
		sz -= p.z - z
	return moved(sx, sz).y + global_position.y
"""
    return {"water.gdshader": shader, "waves.gd": gd}


def web(waves, loop):
    a, b = numbers(waves)
    return {"water.js": f"""// Rolling waves for three.js (TSL, WebGPURenderer). const water = createWater({{ size: 400, cells: 256 }}); scene.add(water.mesh);
// every frame: water.update(seconds);   floating things: water.heightAt(x, z)
import * as THREE from 'three/webgpu';
import {{ Fn, uniform, positionLocal, varying, vec2, vec3, float, sin, cos, dot, mix, smoothstep, normalize, transformNormalToView, mx_noise_float }} from 'three/tsl';

export const LOOP = {loop:g};
export const WAVES = [ // direction x, z, 2 pi / length, speed, height, sideways, phase
{chr(10).join("  [" + ", ".join(p + q[:3]) + "]," for p, q in zip(a, b))}
];

export function createWater({{ size = 400, cells = 256, shallow = '#33b8b3', deep = '#052b52', foam = '#f2faff' }} = {{}}) {{
  const time = uniform(0);
  const at = positionLocal.xz;
  let p = vec3(at.x, 0, at.y), xx = float(1), xz = float(0), zz = float(1), yx = float(0), yz = float(0);
  const rest = varying(at);
  for (const [dx, dz, k, w, h, q, phase] of WAVES) {{
    const angle = dot(vec2(dx, dz), at).mul(k).sub(time.mul(w)).add(phase);
    p = p.add(vec3(cos(angle).mul(q * dx), sin(angle).mul(h), cos(angle).mul(q * dz)));
    const pixel = dot(vec2(dx, dz), rest).mul(k).sub(time.mul(w)).add(phase); // per pixel, so small waves shade well on a coarse mesh
    const squeeze = sin(pixel).mul(q * k), slope = cos(pixel).mul(h * k);
    xx = xx.sub(squeeze.mul(dx * dx)); zz = zz.sub(squeeze.mul(dz * dz)); xz = xz.sub(squeeze.mul(dx * dz));
    yx = yx.add(slope.mul(dx)); yz = yz.add(slope.mul(dz));
  }}
  const normal = normalize(vec3(yz.mul(xz).sub(zz.mul(yx)), zz.mul(xx).sub(xz.mul(xz)), yx.mul(xz).sub(xx.mul(yz))));
  const squeezed = xx.mul(zz).sub(xz.mul(xz));
  const height = varying(p.y);
  const material = new THREE.MeshStandardNodeMaterial({{ roughness: 0.08, metalness: 0 }});
  material.positionNode = p;
  const crest = smoothstep(0.7, 0.2, squeezed.add(mx_noise_float(rest.mul(1.7)).mul(0.25)));
  const reach = WAVES.reduce((sum, w) => sum + w[4], 0);
  material.normalNode = transformNormalToView(normal);
  material.colorNode = mix(mix(new THREE.Color(deep), new THREE.Color(shallow), smoothstep(-reach, reach, height).mul(0.55)), new THREE.Color(foam), crest);
  material.roughnessNode = mix(0.08, 0.8, crest);
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(size, size, cells, cells).rotateX(-Math.PI / 2), material);
  mesh.frustumCulled = false; // the waves leave the box of the flat plane
  const moved = (x, z, out) => {{
    out[0] = x; out[1] = 0; out[2] = z;
    for (const [dx, dz, k, w, h, q, phase] of WAVES) {{
      const angle = k * (dx * x + dz * z) - w * time.value + phase;
      out[0] += q * dx * Math.cos(angle); out[1] += h * Math.sin(angle); out[2] += q * dz * Math.cos(angle);
    }}
    return out;
  }};
  const o = [0, 0, 0];
  return {{
    mesh, material,
    update(seconds) {{ time.value = seconds % LOOP; }},
    heightAt(x, z) {{
      let sx = x, sz = z;
      for (let i = 0; i < 4; i++) {{ moved(sx, sz, o); sx -= o[0] - x; sz -= o[2] - z; }}
      return moved(sx, sz, o)[1] + mesh.position.y;
    }},
  }};
}}
"""}


def hlsl(waves, loop):
    a, b = numbers(waves)
    rows = lambda t: ",\n\t".join(f"float4({', '.join(r)})" for r in t)
    body = BODY.format(v3="float3", f="float", x="At.x", z="At.y", at="At", normal="Normal", squeezed="Squeezed")
    return {"waves.hlsl": f"""// Rolling waves. Y is up here. Send the time modulo {loop:g}.
// Unity: Custom Function node, file, name Waves. Outputs into Position and Normal of the vertex stage, world space.
// Unreal: Custom node, include this file, call Waves_float(...). There Z is up: swap Y and Z of Offset and Normal, and multiply
// sizes by 100 if the waves were designed in metres (At / 100, Offset * 100).
#ifndef OVERHAUL_WAVES
#define OVERHAUL_WAVES
#define WAVES {len(waves)}
static const float4 WAVE_A[WAVES] = {{ // direction, 2 pi / length, speed
	{rows(a)} }};
static const float4 WAVE_B[WAVES] = {{ // height, sideways, phase
	{rows(b)} }};
void Waves_float(float2 At, float t, out float3 Offset, out float3 Normal, out float Squeezed)
{{{body}	Offset = p - float3(At.x, 0.0, At.y); // add to the world position. Foam where Squeezed is below about 0.4
}}
#endif
"""}


def preview(waves, args, path):
    span = args.length * 4
    n = 520
    z, x = np.mgrid[0:n, 0:n] / n * span
    # draw from above: look up which point of the calm surface lies under every pixel
    sx, sz = x.copy(), z.copy()
    for _ in range(4):
        px, _, pz, _, _ = surface(waves, sx, sz, 3.0)
        sx, sz = sx - (px - x), sz - (pz - z)
    _, y, _, normal, squeezed = surface(waves, sx, sz, 3.0)
    light = np.array([-0.5, 0.62, -0.6])
    light /= np.linalg.norm(light)
    lit = np.clip((normal * light).sum(-1), 0, 1)
    half = light + np.array([0, 1, 0])
    shine = np.clip((normal * half / np.linalg.norm(half)).sum(-1), 0, 1) ** 220
    tall = np.clip(y / max(args.height, 1e-6) + 0.5, 0, 1)[..., None]
    colour = (np.array([8, 60, 100]) * (1 - tall) + np.array([60, 175, 185]) * tall) * (0.35 + 0.8 * lit[..., None]) + shine[..., None] * 160
    foam = np.clip((0.6 - squeezed) * 2.2, 0, 1)[..., None]
    picture = Image.fromarray(np.clip(colour * (1 - foam) + 245 * foam, 0, 255).astype(np.uint8))
    sheet = Image.new("RGB", (n, n + 200), (18, 22, 30))
    sheet.paste(picture, (0, 0))
    pen = ImageDraw.Draw(sheet)
    for row, t in enumerate((3.0, 3.6)):  # cut along the wind, true proportions
        line = np.linspace(-span * 0.1, span * 1.1, 900)
        wx, wz = math.cos(math.radians(args.wind)), math.sin(math.radians(args.wind))
        px, py, pz, _, _ = surface(waves, line * wx, line * wz, t)
        points = [((a * wx + c * wz) / span * n, n + 55 + row * 90 - b / span * n) for a, b, c in zip(px, py, pz)]
        pen.line(points, fill=(120, 210, 220), width=2)
    sheet.save(path)


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("out")
    cli.add_argument("--length", type=float, default=30)
    cli.add_argument("--height", type=float, default=1.6)
    cli.add_argument("--choppy", type=float, default=0.6)
    cli.add_argument("--wind", type=float, default=20)
    cli.add_argument("--spread", type=float, default=1.0, help="0 = all in one direction, 1 = open sea")
    cli.add_argument("--count", type=int, default=6, help="3-4 for phones, 6-8 for close looks")
    cli.add_argument("--unit", choices=["m", "stud"], default="m")
    cli.add_argument("--speed", type=float, default=1.0)
    cli.add_argument("--loop", type=float, default=120)
    cli.add_argument("--engine", choices=["godot", "web", "unity", "unreal", "none"], default="none")
    a = cli.parse_args()
    a.count = max(1, min(a.count, len(SHRINK)))
    a.choppy = max(0.0, min(a.choppy, 1.0))
    waves = design(a.length, a.height, a.choppy, a.wind, a.spread, a.count, 9.81 if a.unit == "m" else 27.0, a.speed, a.loop)
    os.makedirs(a.out, exist_ok=True)
    files = {"waves.json": json.dumps({"loop": a.loop, "unit": a.unit, "waves": waves}, indent=1)}
    files.update({"godot": godot, "web": web, "unity": hlsl, "unreal": hlsl}[a.engine](waves, a.loop) if a.engine != "none" else {})
    for name, text in files.items():
        with open(os.path.join(a.out, name), "w", encoding="utf8") as f:
            f.write(text)
    preview(waves, a, os.path.join(a.out, "waves_preview.png"))

    rng = np.random.default_rng(1)
    x, z = rng.uniform(0, a.length * 20, 40000), rng.uniform(0, a.length * 20, 40000)
    parts = [surface(waves, x, z, t) for t in (0.0, 7.3, 31.7)]
    y, squeezed = np.concatenate([p[1] for p in parts]), np.concatenate([p[4] for p in parts])
    first = waves[0]
    speed = first["omega"] / first["k"]
    print("== WAVES ==")
    print(f"- {a.count} waves, normal height {4 * y.std():.2f}, highest crest {y.max():.2f}, deepest trough {y.min():.2f}")
    print(f"- the big wave travels {speed:.1f} per second and passes every {2 * math.pi / first['omega']:.1f} s")
    print(f"- tightest place {squeezed.min():.2f}" + ("  <- the surface folds over itself, lower --choppy" if squeezed.min() < 0 else " (below 0 would fold), foam on " + f"{(squeezed < 0.45).mean():.1%} of the water"))
    steep = a.height / a.length
    if steep > 0.12:
        print(f"- height is {steep:.0%} of the length. Real waves break at about 14%, so this looks like jelly. Make them longer")
    print(f"- mesh cells no bigger than {a.length * SHRINK[min(a.count - 1, 3)] / 6:.2g}, smaller waves only need the normal")
    print("- written: " + ", ".join(list(files) + ["waves_preview.png"]) + ". Look at the preview")


if __name__ == "__main__":
    main()

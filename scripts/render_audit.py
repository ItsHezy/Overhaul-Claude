"""Reads the project files of a game and reports the settings that decide how the picture looks. Changes nothing.

    python render_audit.py path/to/project --style smooth

Finds the engine by itself: Unreal (*.uproject), Unity (ProjectSettings), Godot (project.godot), web (package.json).
Roblox places are not files in a folder, use light_audit.luau in Studio there.

--style   smooth (default), stud or pixel. Pixel style wants other smoothing and filtering

It sees settings, not the picture. Settings made by code at runtime or in binary files (Unreal levels and materials)
stay invisible, so take a screenshot as well and run frame_check.py on it.
"""
import argparse
import json
import os
import re
import sys

SKIP = {"node_modules", ".git", ".godot", "Library", "Temp", "Logs", "obj", "Binaries", "Intermediate", "Saved", "DerivedDataCache", "dist", "build", ".next"}
facts, notes = [], []


def fact(name, value):
    facts.append(f"{name}: {value}")


def note(text):
    if text not in notes:
        notes.append(text)


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def files(root, endings, limit=4000):
    found = []
    for folder, inner, names in os.walk(root):
        inner[:] = [d for d in inner if d not in SKIP]
        found += [os.path.join(folder, n) for n in names if n.lower().endswith(endings)]
        if len(found) > limit:
            note(f"more than {limit} files, only the first ones were read")
            return found[:limit]
    return found


def some(paths, root):
    names = [os.path.relpath(p, root) for p in paths]
    return ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")


# Godot --------------------------------------------------------------------------

def godot(root, style):
    text = read(os.path.join(root, "project.godot"))
    setting = lambda key, empty: (re.search(r"^" + re.escape(key) + r"=(.+)$", text, re.M) or [None, empty])[1].strip('" ')
    features = re.search(r'config/features=PackedStringArray\("([\d.]+)"', text)
    method = setting("renderer/rendering_method", "forward_plus")
    fact("engine", "Godot " + (features[1] if features else "4"))
    fact("renderer", method)
    msaa, screen, taa = (setting("anti_aliasing/quality/" + k, "0") for k in ("msaa_3d", "screen_space_aa", "use_taa"))
    scale = float(setting("scaling_3d/scale", "1.0"))
    fact("smoothing", ", ".join(x for x in (f"MSAA {2 ** int(msaa)}x" if msaa != "0" else "", {"1": "FXAA", "2": "SMAA"}.get(screen, ""), "TAA" if taa == "true" else "") if x) or "none")
    scenes = files(root, (".tscn", ".tres"))
    blocks, suns, dark_suns, probes, gi = [], 0, [], 0, set()
    for path in scenes:
        body = read(path)
        for part in re.split(r"\n(?=\[)", body):
            head = part.split("\n", 1)[0]
            if 'type="Environment"' in head or (part.startswith("[resource]") and 'gd_resource type="Environment"' in body):
                blocks.append((path, dict(re.findall(r"^(\w+) = (.+)$", part, re.M))))
            if 'type="DirectionalLight3D"' in head:
                suns += 1
                if "shadow_enabled = true" not in part:
                    dark_suns.append(path)
            probes += 'type="ReflectionProbe"' in head
            gi.update(k for k in ("LightmapGI", "VoxelGI") if f'type="{k}"' in head)
    if suns or blocks:
        if style != "pixel" and msaa == "0" and screen == "0" and taa != "true":
            note("no anti-aliasing. MSAA 4x for clean edges" + (", plus SMAA on weak devices instead" if method != "gl_compatibility" else ""))
        if not blocks:
            note("no Environment in any scene: grey default sky, no tone mapping, no ambient colour. Create one")
    if style == "pixel" and (taa == "true" or screen != "0" or scale != 1):
        note("pixel style with " + ("TAA" if taa == "true" else "screen-space smoothing" if screen != "0" else "scaled 3D resolution") + ": smears the pixels")
    for path, env in blocks:
        where = os.path.relpath(path, root)
        mode = {"0": "Linear", "1": "Reinhard", "2": "Filmic", "3": "ACES", "4": "AgX"}.get(env.get("tonemap_mode", "0"), "?")
        on = [k[:-8] for k in env if k.endswith("_enabled") and env[k] == "true"]
        fact(where, f"tone mapping {mode}, " + (", ".join(on) or "no effects"))
        gi.update({"SDFGI"} if "sdfgi" in on else set())
        if mode == "Linear" and style != "pixel":
            note(f"{where}: Linear tone mapping cuts off bright light hard and turns its colour. AgX with tonemap_agx_contrast 1.3-1.5 and a little saturation, or Filmic with tonemap_white 6")
        if mode in ("Reinhard", "Filmic", "ACES") and float(env.get("tonemap_white", "1")) <= 1:
            note(f"{where}: tonemap_white is 1, so {mode} has no room for highlights. Set it to 4-8")
        if method != "forward_plus":
            lost = [k for k in ("sdfgi", "ssao", "ssil", "ssr", "volumetric_fog") if k in on]
            if lost:
                note(f"{where}: {', '.join(lost)} may not work with the renderer {method}. Look at the picture on that renderer")
        if "glow" in on and float(env.get("glow_hdr_threshold", "1")) < 0.9:
            note(f"{where}: glow already starts at {env['glow_hdr_threshold']}, normal white surfaces will glow")
        if env.get("background_mode", "0") in ("0", "1") and env.get("ambient_light_source", "0") == "0":
            note(f"{where}: background is one colour and gives the ambient light too. A sky gives light from above and below different colours")
    fact("bounce light", ", ".join(sorted(gi)) or "none")
    if suns and not gi:
        note("no bounce light. Forward+: SDFGI for large open levels, VoxelGI for rooms. Any renderer: LightmapGI for levels that do not change")
    if dark_suns:
        note(f"sun without shadows in {some(dark_suns, root)}")
    if suns and not probes:
        note("no ReflectionProbe. Metal and smooth surfaces only mirror the sky")
    raw = []
    for path in files(root, (".png.import", ".jpg.import", ".webp.import", ".tga.import")):
        body = read(path)
        name = os.path.basename(path).lower()
        if "compress/mode=0" in body and re.search(r"normal|rough|metal|orm|albedo|basecolor|_color|diffuse", name) and style != "pixel":
            raw.append(path)
    if raw:
        note(f"material textures without VRAM compression ({some(raw, root)}). They use about four times the memory")


# Unity --------------------------------------------------------------------------

def unity(root, style):
    version = re.search(r"m_EditorVersion: (\S+)", read(os.path.join(root, "ProjectSettings", "ProjectVersion.txt")))
    fact("engine", "Unity " + (version[1] if version else "?"))
    player = read(os.path.join(root, "ProjectSettings", "ProjectSettings.asset"))
    if "m_ActiveColorSpace: 0" in player:
        note("colour space is Gamma. Light and PBR materials are only right in Linear (Player Settings). Switching changes every scene, so ask first")
    assets = files(os.path.join(root, "Assets"), (".asset", ".unity", ".prefab"))
    pipelines = 0
    for path in assets:
        body = read(path)
        where = os.path.relpath(path, root)
        value = lambda key, empty=None: (re.search(r"^\s*" + key + r": (\S+)", body, re.M) or [None, empty])[1]
        if value("m_RenderScale") and value("m_MSAA"):
            pipelines += 1
            fact(where, f"URP, MSAA {value('m_MSAA')}x, render scale {value('m_RenderScale')}, HDR {'on' if value('m_SupportsHDR') == '1' else 'off'}, shadows up to {value('m_ShadowDistance', '?')} m")
            if value("m_SupportsHDR") == "0":
                note(f"{where}: HDR is off. Bloom and tone mapping have nothing to work with")
            if style == "pixel" and float(value("m_RenderScale")) != 1:
                note(f"{where}: render scale {value('m_RenderScale')} smears pixel art")
            if float(value("m_ShadowDistance", "50")) > 120:
                note(f"{where}: shadow distance {value('m_ShadowDistance')} m makes close shadows blocky. 40-80 m fits most games")
        for block in re.split(r"\n(?=--- )", body):
            name = re.search(r"m_Name: (\w+)", block)
            inner = lambda key: (re.search(key + r":\s*\n\s*m_OverrideState: 1\s*\n\s*m_Value: (\S+)", block) or [None, None])[1]
            if name and name[1] == "Tonemapping" and inner("mode"):
                mode = {"0": "None", "1": "Neutral", "2": "ACES"}.get(inner("mode"), "?")
                fact(where, "tone mapping " + mode)
                if mode == "ACES":
                    note(f"{where}: ACES darkens and shifts strong colours. For colourful games Neutral keeps them")
            if name and name[1] == "Bloom" and inner("threshold") and float(inner("threshold")) < 0.8:
                note(f"{where}: bloom starts at {inner('threshold')}, ordinary bright surfaces will glow")
            if "m_Antialiasing:" in block and "m_RenderPostProcessing:" in block:
                kind = {"0": "none", "1": "FXAA", "2": "SMAA", "3": "TAA"}.get(re.search(r"m_Antialiasing: (\d)", block)[1], "?")
                fact(where, f"camera smoothing {kind}, post-processing {'on' if 'm_RenderPostProcessing: 1' in block else 'off'}")
                if "m_RenderPostProcessing: 0" in block:
                    note(f"{where}: a camera has post-processing switched off, volumes have no effect there")
                if style == "pixel" and kind != "none":
                    note(f"{where}: camera smoothing {kind} smears pixel art")
    if not pipelines:
        note("no URP asset found: Built-in or HDRP. New features only come to URP. Do not switch the pipeline without asking")
    linear, plain, soft = [], [], []
    for path in files(os.path.join(root, "Assets"), (".png.meta", ".jpg.meta", ".tga.meta", ".psd.meta", ".tif.meta", ".exr.meta")):
        body, name = read(path), os.path.basename(path).lower()
        if re.search(r"(_n|_nrm|normal)[._]", name) and "textureType: 1" not in body:
            plain.append(path)
        elif re.search(r"(_orm|_mask|maskmap|rough|metal|_ao|occlusion|_height|smooth)[._]", name) and "sRGBTexture: 1" in body:
            linear.append(path)
        if style == "pixel" and re.search(r"filterMode: [12]", body):
            soft.append(path)
    if plain:
        note(f"normal maps not imported as Normal map: {some(plain, root)}")
    if linear:
        note(f"data maps with sRGB switched on, their values are wrong: {some(linear, root)}")
    if soft:
        note(f"pixel textures with smooth filtering, set Point: {some(soft, root)}")


# Unreal -------------------------------------------------------------------------

def unreal(root, style):
    project = next(f for f in os.listdir(root) if f.endswith(".uproject"))
    try:
        fact("engine", "Unreal " + str(json.loads(read(os.path.join(root, project))).get("EngineAssociation", "?")))
    except ValueError:
        fact("engine", "Unreal")
    text = read(os.path.join(root, "Config", "DefaultEngine.ini"))
    device = read(os.path.join(root, "Config", "DefaultDeviceProfiles.ini"))
    value = lambda key, empty: (re.findall(r"^\s*\+?" + re.escape(key) + r"\s*=\s*(\S+)", text, re.M | re.I) or [empty])[-1]
    true = lambda key, empty: value(key, empty).lower() in ("1", "true")
    smoothing = {"0": "none", "1": "FXAA", "2": "TAA", "3": "MSAA", "4": "TSR"}.get(value("r.AntiAliasingMethod", "4"), "?")
    light = {"0": "none", "1": "Lumen", "2": "screen space", "3": "plugin"}.get(value("r.DynamicGlobalIlluminationMethod", "0"), "?")
    mirror = {"0": "none", "1": "Lumen", "2": "screen space"}.get(value("r.ReflectionMethod", "2"), "?")
    fact("smoothing", smoothing)
    fact("bounce light", light)
    fact("reflections", mirror)
    fact("Substrate", "on" if true("r.Substrate", "0") else "off")
    if style == "pixel" and smoothing in ("TSR", "TAA", "FXAA"):
        note(f"pixel style with {smoothing}: smears the pixels. Use none, or MSAA with forward shading")
    if style != "pixel" and smoothing == "none":
        note("no anti-aliasing (r.AntiAliasingMethod=0)")
    if smoothing == "MSAA" and not true("r.ForwardShading", "0"):
        note("MSAA only works with forward shading (r.ForwardShading=1), which has no Lumen")
    if light == "none" and not true("r.AllowStaticLighting", "1"):
        note("neither Lumen nor baked light. Shadows will only get the sky light")
    if light == "Lumen" and not true("r.GenerateMeshDistanceFields", "0") and not true("r.RayTracing", "0"):
        note("Lumen without mesh distance fields and without hardware ray tracing: it has nothing to trace against")
    if true("r.DefaultFeature.AutoExposure", "1") and style != "smooth":
        note("automatic exposure is on by default. Flat bright styles change colour with it. Fix the exposure in the post process volume")
    elif true("r.DefaultFeature.AutoExposure", "1"):
        note("automatic exposure is on by default. Limit its range in the post process volume, or colours drift when the player turns around")
    if true("r.DefaultFeature.MotionBlur", "1"):
        note("motion blur is on by default. For fast or stylized games off, and always as an option for the player")
    if os.path.isdir(os.path.join(root, "Config", "Android")) or "Android" in device:
        fact("phone", f"MSAA {value('r.MobileMSAA', value('r.MSAACount', '?'))}, mobile HDR {'on' if true('r.MobileHDR', '1') else 'off'}")
    note("info: post process volumes, lights and materials are binary. Read them through the editor or its Python")


# Web ----------------------------------------------------------------------------

def web(root, style):
    package = json.loads(read(os.path.join(root, "package.json")) or "{}")
    needs = {**package.get("devDependencies", {}), **package.get("dependencies", {})}
    engine = next((n for n in ("three", "@babylonjs/core", "babylonjs", "playcanvas", "phaser", "pixi.js") if n in needs), None)
    fact("engine", f"{engine} {needs[engine]}" if engine else "web, no known 3D library in package.json")
    if engine and needs[engine][:1] in "^~*":
        note(f"{engine} {needs[engine]} is not pinned. three.js changes light and colour between releases, an update can change the look") if engine == "three" else None
    if engine != "three":
        return
    code = {p: read(p) for p in files(root, (".js", ".ts", ".jsx", ".tsx", ".mjs", ".vue", ".svelte", ".html")) if os.path.getsize(p) < 600000}
    code = {p: t for p, t in code.items() if "three" in t}
    everything = "\n".join(code.values())
    has = lambda pattern: re.search(pattern, everything)
    fact("renderer", "WebGPURenderer" if has(r"WebGPURenderer") else "WebGLRenderer")
    tone = has(r"(\w+)ToneMapping\b(?!Exposure)")
    fact("tone mapping", tone[1] if tone else "none")
    if not tone:
        note("no tone mapping. Bright light is cut off hard and turns its colour. NeutralToneMapping keeps strong colours")
    if tone and tone[1] == "ACESFilmic":
        note("ACESFilmicToneMapping darkens and shifts strong colours. For colourful games NeutralToneMapping")
    if not has(r"\.environment\s*=|<Environment|environmentNode") and has(r"MeshStandardMaterial|MeshPhysicalMaterial|GLTFLoader|useGLTF"):
        note("PBR materials without an environment map. Metal looks black, everything else flat. Set scene.environment")
    if style != "pixel" and not has(r"antialias|smaa|fxaa|traa|samples"):
        note("no anti-aliasing. antialias: true, or with post-processing a target with samples: 4")
    if style == "pixel" and has(r"traa\(|TAARenderPass|fxaa\(|smaa\("):
        note("pixel style with screen smoothing: smears the pixels")
    if style == "pixel" and not has(r"NearestFilter"):
        note("pixel style without NearestFilter")
    if not has(r"castShadow") and has(r"DirectionalLight"):
        note("sun without shadows")
    if not has(r"setPixelRatio|dpr"):
        note("no limit for the pixel density. setPixelRatio(Math.min(devicePixelRatio, 2)), otherwise blurry on phones or far too slow")
    for old, new in (("outputEncoding", "outputColorSpace"), ("sRGBEncoding", "SRGBColorSpace"), ("PCFSoftShadowMap", "PCFShadowMap, soft since r186"),
                     ("physicallyCorrectLights", "nothing, it is the standard now")):
        where = [p for p, t in code.items() if old in t]
        if where:
            note(f"{old} is outdated, use {new} ({some(where, root)})")
    folder = os.path.join(root, "node_modules", "three", "examples", "jsm")
    if os.path.isdir(folder):
        for name in sorted(set(re.findall(r"three/(?:addons|examples/jsm)/([\w/]+\.js)", everything))):
            if not os.path.exists(os.path.join(folder, name)):
                note(f"{name} does not exist in the installed three.js. Many WebGL passes were removed, the replacements are nodes for WebGPURenderer in three/addons/tsl/display")


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("project")
    cli.add_argument("--style", choices=["smooth", "stud", "pixel"], default="smooth")
    args = cli.parse_args()
    root = os.path.abspath(args.project)
    if not os.path.isdir(root):
        sys.exit("No such folder: " + root)
    if os.path.exists(os.path.join(root, "project.godot")):
        godot(root, args.style)
    elif os.path.exists(os.path.join(root, "ProjectSettings", "ProjectVersion.txt")):
        unity(root, args.style)
    elif any(f.endswith(".uproject") for f in os.listdir(root)):
        unreal(root, args.style)
    elif os.path.exists(os.path.join(root, "package.json")):
        web(root, args.style)
    else:
        sys.exit("No Unreal, Unity, Godot or web project in this folder")
    print(f"== PICTURE SETTINGS ({args.style} style) ==")
    for f in facts[:30]:
        print("  " + f)
    for n in notes or ["ok"]:
        print("- " + n)


if __name__ == "__main__":
    main()

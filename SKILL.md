---
name: overhaul
description: Raises how good games look and sound in any engine - Roblox, Unreal, Unity, Godot, three.js, web - for VFX, particles, destruction, animation, motion design, cutscenes, 3D models, realistic renders, PBR materials, textures, lighting, global illumination, reflections, shadows, sky, clouds, post-processing, terrain, foliage, water, maps, characters, HUD, menus, sound effects, music, ambience, in stud, pixel, voxel, smooth stylized or realistic style. Use it whenever a task makes or changes something players see or hear, such as an effect, walk cycle, attack, rare pull, mesh, shader, light, landscape, shop, pet, vehicle, HUD or click sound, or when the user says something looks or sounds bad, cheap, flat, blurry, AI-made or stiff, even if they never ask for quality. Also triggers on German requests such as "bessere Effekte", "Soundeffekte", "Animation", "krasser Pull", "3D-Modell", "Beleuchtung" or "HUD bauen". Not for pure gameplay scripts, data storage, bug fixes nobody sees or hears, or normal websites.
---

# Overhaul: how good a game looks and sounds

The user decides what to build and in which style. This skill decides how good it has to be. The usual failure is not broken code but default-looking work: stock particles, stiff movement, a few primitives stuck together, blurry textures, colours that do not belong together, a beep where a sound should be. The cure is always the same: look at the game first, plan, build with the right technique, then look at the result and fix what is weak.

**Six habits decide more than any technique.** They are what models like you get wrong most often, and tests confirm the first three:

1. **Look at every object you will touch before the first change.** What you assume about it is often wrong.
2. **No claim without a picture.** Capture, name the weakest places, repair. "Done" without a capture means "not checked".
3. **Numbers next to the picture.** Floating parts, sizes, burnt areas and distances are measured with the scripts in section 4, because they are easy to miss by eye.
4. **Look up names and IDs, never guess them.** Ask for the engine version first.
5. **Small steps, and only what was asked.** No giant script, no redesign of things nobody mentioned.
6. **Not the first idea.** Even spacing, perfect symmetry, wear on every edge, glow on everything and purple gradients are the average. Take a concrete model from the real world or from the game.

The full list by topic, with the check for each mistake: `references/mistakes.md`. Read its table for your topic before you build.

## 1. Pick the references

First find out the engine, then settle the style, then read only the files the task needs, before you start building.

**Engine** - look at the project files or the connected tools. The task files hold for every engine in shape, timing, colour and composition; their tool names, sizes and limits are Roblox. **For Unreal, Unity, Godot, web or any other engine, also read `references/engines.md`.** It converts sizes and lenses, names the matching tools and says what does not apply. Ask only if nothing shows which engine it is.

**Style** - one per game, for the world, the effects and the HUD alike:

| Style | How to recognise it | Read |
|---|---|---|
| Stud | Studded plastic, "Grow a Garden type" | `references/stud-style.md` |
| Pixel | Pixel-art textures on 3D models, or voxels | `references/pixel-3d-style.md` |
| Smooth | Clean stylized 3D without studs or pixels | no extra file, the others assume it |
| Realistic | Looks like a photo | values from `references/materials.md`, for pictures of objects `references/realistic-renders.md` |

If the user names no style, match the existing game. Ask only if there is no game to look at.

**Task:**

| The task involves | Read |
|---|---|
| Particles, beams, trails, auras, impacts, transformations | `references/vfx.md` |
| Something breaks: crates, walls, glass, vases, boss armour | `references/destruction.md` |
| Anything that moves: characters, pets, doors, attacks, hits, openings, rare pulls, camera | `references/animation.md` |
| Moving layouts: screen transitions, headlines, counters, title cards, logo stings, trailers | `references/motion-design.md` |
| Scenes that take over the camera: intros, boss entrances, fly-throughs, dialogue, endings | `references/cutscenes.md` |
| **Anything built in Blender: how to work there.** Connection, build file, checks, cost, errors. Read before the first call | `references/blender-workflow.md` |
| Any mesh, prop, building, pet or character made in Blender: how it should look | `references/blender-models.md` |
| **"Make a realistic X" as a picture:** real objects, products, props in Blender | `references/realistic-renders.md` |
| **A detailed model for a game:** triangle budget, light version, baking the detail into textures, comparing both | `references/game-ready.md` |
| Machines, vehicles, weapons, tech, furniture: cuts, bevels, panel lines, greebles, relief and displacement from height maps | `references/hard-surface.md` |
| The mesh behind it: shading, bevels and normals, modular kits, LOD, instancing, collision, leaves, cleaning generated meshes | `references/meshes.md` |
| Painting and baking textures, signs, decals, UVs, seamless patterns, colour variants | `references/textures.md` |
| PBR materials: colour, roughness and metal values, all maps, packing, car paint and clear coat, brushed metal and hair (anisotropy), skin and wax (subsurface), glass, large floors, material library | `references/materials.md` |
| Light, global illumination, reflections and mirrors, shadows and cascades, exposure, motion blur by camera and by object, tone mapping, HDR bloom, post-processing, anti-aliasing, quality levels | `references/rendering.md` |
| Sky, scattering, HDRI and skybox pictures, times of day, haze, shafts of light, clouds, smoke | `references/air.md` |
| Landscapes from rules, forests and grass, wind, waves and water | `references/nature.md` |
| A map, area, plot, lobby or the placing of many objects | `references/maps.md` |
| HUD, buttons, menus, shop windows, counters, icons, billboards | `references/hud.md` (contains all three styles, no style file needed) |
| Anything players hear: clicks, coins, hits, steps, rare pulls, ambience, music, mixing, asset IDs for sounds | `references/sound.md` |

A new model in Blender needs the workflow and the model file, and for more than plain colours the texture file, a landscape the map and the nature file, an attack or a reveal both the animation and the effects file, a cutscene with characters also the animation file. New buttons, attacks, rewards and reveals are only half done without sound: offer it, and read the sound file if it is wanted. Where two files disagree, the style file wins on surfaces, shapes, colour and resolution.

Never mix stud and pixel style on one object. In Roblox, studs run through `MaterialVariant`, and the sharp-pixel setting does not work there. If the user asks for both in one game, say so and ask which one leads.

## 2. Work in this order

1. **Look first.** Take a screenshot from the real player camera, and list the objects you are going to touch with position, size and material. Note the style, background brightness, main colours (hex), material names, stud or pixel size, and bevel size. New work must look like it came from the same game.
2. **Write a short brief.** For a model first settle: only a picture, or for a game? If the request does not say it, ask, because a game model needs a budget for the whole object and a second, light version. Then for each asset or effect: what the player should feel or recognise, the main shape, 3-5 colours, the size next to a character, every other size it will appear in (growth stages, giant variants, bosses), and a budget.
3. **Build big to small.** Main shape and timing first, detail last. A weak base does not get better with more detail. With many assets, finish one completely, check it, and use it as the standard for the rest.
4. **Check with your eyes.** Capture it as listed in the reference file, from two sides if it is a thing in space, and look at one detail at full size. Name the 3 weakest things you see, fix them, capture again. Next to a reference you see more than alone.
5. **Run the check script** (section 4) and fix or justify every finding.
6. **Stop after 2-3 rounds.** More rounds rarely help and can make things worse. The exception: the user sets no time limit and wants the best. Then go on, detail by detail, until a whole round finds nothing to name. If one part is still weak, rebuild that part instead of tweaking numbers.
7. **Report honestly.** Show the final captures and say what is still weak. If you could not see the result, say that plainly instead of claiming it looks good. Sounds you can only measure, never hear: say so and ask the user to listen.

## 3. Rules that always apply

- Use the user's references and existing assets before inventing a look.
- Never change global lighting, tone mapping, bloom, anti-aliasing or colour correction to rescue one asset unless the user asks. It changes everything else in the game. When you do change it, write down the old values first and show before and after.
- **Never make a textured object bigger by scaling it.** Its texture has a fixed number of pixels, so they grow with it and it turns coarse or blurry next to everything else. This includes scripts: `ScaleTo`, size tweens, growing pets, giant variants. Make a proper version for each size (`pixel-3d-style.md` for pixels, `textures.md` section 2 for the rest). Only short pops up to 15% and differences within 10% are fine.
- Never delete or overwrite work you did not make. Edit existing objects, or build next to them.
- Assume many players are on phones: low particle counts, few large transparent layers, textures no bigger than needed.
- Never invent asset IDs. Use the project's own assets or make new ones, and confirm that each one loads.
- Engines change quickly. If a property or limit here does not match what the editor shows, trust the editor and the current documentation. If it offers its own guides for a technical step, follow them for the step and this skill for the look.
- Numbers in the references are good starting values, not laws. The existing game and the user's request win.

## 4. Scripts

Each script has its settings at the top: read the file, adjust them, then run its content. The `.luau` scripts are for Roblox. The Python scripts work for every engine: set `ENGINE` in the Blender ones, `--engine` in the others.

**Checks.** They read and leave your work as it is.

| Script | Where | What it finds |
|---|---|---|
| `scripts/roblox_audit.luau` | Studio, in Edit mode. Set `STYLE`, and add the folder with your effect templates to `ROOTS` | The same mesh uploaded many times, expensive collision, mixed stud sizes, models that were scaled up so their texture looks coarse, scripts that scale models, big plain surfaces, stretched meshes, lost import colours, loose parts, too many colours, weak particle settings, blurry pixel textures, patterns that repeat too often, needless image copies, expensive transparency |
| `scripts/light_audit.luau` | Studio, in Edit mode. Set `STYLE` | Weak light and shadow colours, bloom and grading that are too strong, missing sky or atmosphere, haze settings without effect, metal with nothing to mirror, too many or too bright lamps |
| `scripts/render_audit.py` | On the folder of an Unreal, Unity, Godot or web project, `--style` | Picture settings that hurt: missing or wrong anti-aliasing, tone mapping, HDR, bounce light, exposure, motion blur, wrong import of normal and data maps, outdated calls |
| `scripts/frame_check.py` | On screenshots from the game. `--compare` two, `--sequence` for pictures in a row, `--preview` for a sheet to look at | Burnt or black areas, flat or milky pictures, colour cast, stairs, softness, dangerous flashes, flicker |
| `scripts/hud_audit.luau` | Studio, on the client during a playtest, with a phone in the device emulator. Set `STYLE` | Mixed fonts, outlines and tile sizes, buttons too small to tap or under the thumbs, tiny or cut text, missing safe area, blurry pixel images |
| `scripts/blender_check.py` | Inside Blender. Checks the selected meshes, or all of them. Set `BUDGET` for the whole model, `PIXELS_PER_STUD` for pixel style | Triangles of all parts together and who wastes them, flat pieces without thickness, loose bits, black splinters beside cuts, holes, flipped normals, loose and doubled vertices, light that bends on flat faces, needle triangles, unapplied scale, materials, UVs, sharpness per stud, texture wasted on hidden faces, uneven or stretched pixels |
| `scripts/texture_check.py` | On image files, before the upload. `--studs` or `--metres` for sharpness, `--tile` for repeating ones, `--particle` for effects and icons, `--preview` for a picture to look at | Seams, spots that stand out, noise, flat or burnt colours, wrong normal map direction, wasted size, dark rims around transparency |
| `scripts/sound_check.py` | On a folder of sounds or one file. `--job`, `--ref` to compare with a sound you like, `--fix` for trimmed copies at the right loudness | Bare beeps, wrong loudness, delay at the start, clicks, seams in loops, shrill sounds, bass that phones cannot play, variations that are all the same. Draws every sound into one picture |
| `scripts/sound_audit.luau` | Studio, in Edit mode. `IDS` to measure candidates from the Creator Store. It adds silent players for a moment and removes them | Sounds that do not load, start late, are far too loud or quiet, are heard across the map, or repeat without variation |
| `scripts/pbr_maps.py check` | On a folder with material sets (`Name_Color`, `Name_Roughness` ...) | Colours outside the physical range, half metals, dark metal, equal roughness, double occlusion |

A finding is a question, not a verdict. A cloud without studs or a leaf plane with open edges is fine if it is on purpose.

**Builders.** They work on copies or make new things and leave your objects as they are. What they produce is a strong start, not the end: adapt it to the game.

| Script | Where | What it makes |
|---|---|---|
| `scripts/animation_tools.luau` | Studio, in Edit mode. Load once, then short calls | Character clips from poses in plain words, walk and run cycles without sliding feet, a film strip to look at, and a check for any `KeyframeSequence` |
| `scripts/vfx_kit.luau` | Studio, as a ModuleScript | Layered effect templates (impact, slash, charge, reveal, land, pickup, aura) and a timeline with freeze, flash, shake, zoom |
| `scripts/cutscene.luau` | Studio, as a ModuleScript | Scenes from a shot list in plain words: framing, lens, camera moves, text, skipping, clean return. Stills for screenshots and a check in Edit mode |
| `scripts/motion.luau`, `scripts/spring.mjs` | Studio, as a ModuleScript. Web, or Node for numbers | Springs that can change their goal, waves of cards, counters, headlines by letter, timelines in beats |
| `scripts/sound_kit.py` | Any Python with numpy and scipy. `--list`, `--key` | 79 finished game sounds with variations, and blocks for your own: interface, coins, rewards, rare pulls, fights, steps, doors, magic, creatures, ambience |
| `scripts/music_kit.py` | The same | Background music as clean loops with separate tracks, in eight moods, in the key of the sounds |
| `scripts/sound.luau`, `scripts/sound.mjs`, `scripts/sound.gd` | Studio as a ModuleScript, web, Godot as autoload | Sound manager: variations, combos that climb, voice limits, distance, music that cross-fades and steps back, volume sliders |
| `scripts/terrain_gen.py` | Any Python with numpy and Pillow, `--engine` | Landscapes with erosion, level places, paths, materials and plant families, ready to import, and a map to look at |
| `scripts/waves.py`, `scripts/waves.luau` | Python for all other engines, Studio as a ModuleScript | Water with rolling waves, and the height of the water at any place for boats |
| `scripts/volume_flipbook.py` | Any Python with numpy and Pillow | Smoke, steam, explosions and clouds rendered from real volumes, also as six-way light maps |
| `scripts/shadow_calc.py` | Any Python | Shadow distance, cascade splits and bias for the engine, and how sharp the result is |
| `scripts/blender_kit.py` | Blender, live or in background | The base for every model: soft bodies, lofts, turned shapes, tubes, tufts, faces that sit on the surface, reports in numbers, one picture with four views, comparison with a reference, palette texture, export |
| `scripts/hard_surface.py` | Blender | Cuts, wide and fine bevels, panel lines, vents, bolts, greebles, relief from a height map |
| `scripts/render_kit.py` | Blender, Cycles | Realistic pictures: measured steel and wood, wear in chosen places, floors from real boards or concrete, light for dark metal, camera, exposure, studio background. `contacts()` finds floating parts, leftovers and lines on every edge, `check()` measures the picture |
| `scripts/game_ready.py` | Blender, Cycles | A light copy of a detailed model for a budget, one set of UVs, colour, normal, roughness and metalness baked part by part, a picture with both side by side and the worst places enlarged |
| `scripts/fracture.py`, `scripts/fracture.luau` | Blender. Studio as a ModuleScript | Pieces of an object that break like stone, wood, glass, ceramic or ice (Voronoi). The swap, the flight and the clean-up in Roblox |
| `scripts/sky_tools.py` | Any Python with numpy and Pillow | Skies as HDRI for seven times of day, real or painted. The six pictures for a Roblox sky. Takes the sun out of a photo and gives the light for it. Checks sky pictures |
| `scripts/vfx_textures.py` | Any Python with numpy and Pillow | Particle textures and flipbooks: painted, hard-edged or pixel |
| `scripts/stylized_materials.py` | Blender | Starter materials: wood, stone, metal, plaster, cloth |
| `scripts/mesh_finish.py` | Blender, on selected models | Clean game copy: weighted normals, pivot, triangles, simpler versions with the distance from which they look the same, collision body |
| `scripts/pbr_maps.py make`, `pack` | Any Python with numpy and Pillow | Normal, occlusion, edge and cavity maps from a height map. Packed maps the way each engine wants them |
| `scripts/godot_shot.gd`, `scripts/web_shot.mjs` | Godot 4 or Node with Chrome, from the command line | Screenshots of the running game without clicking, in Godot also single views and draw calls |
| `scripts/pixel_resize.py` | Any Python with numpy and Pillow, `--was 6 --studs 12` | The base layer of a pixel texture for a bigger version of a model: more pixels of the same size, same palette. Has to be redrawn afterwards |
| `scripts/bake_textures.py` | Blender | Finished image maps from a model's materials, or a seamless pattern from modelled stones, planks or tiles |

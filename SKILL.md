---
name: overhaul
description: Raises the visual quality of games in any engine - Roblox, Unreal, Unity, Godot, three.js and other web games - for VFX and particles, animations, cutscenes, 3D models made in Blender, textures and materials, maps, buildings, props, pets, characters, HUD and menus, in stud style, 3D pixel or voxel style, or smooth stylized 3D. Use it whenever a task makes or changes something players will see, such as an effect, aura, explosion, walk cycle, attack, egg or crate opening, rare pull, boss intro, camera flight, mesh, pattern, PBR map, decal, map, shop, skin, icon, button or HUD, or when the user says something looks bad, cheap, flat, AI-made, stiff or not good enough, even if they never ask for quality. Also triggers on German requests such as "mach bessere Effekte", "Animation", "Cutscene", "krasser Pull", "3D-Modell", "Texturen", "Stud-Look", "Pixel-Style" or "HUD bauen". Not for pure gameplay scripts, data storage, bug fixes with no visual part, or normal websites.
---

# Overhaul: visual quality for games

The user decides what to build and in which style. This skill decides how good it has to be. The usual failure is not broken code but default-looking work: stock particles, stiff movement, a few primitives stuck together, blurry textures, colours that do not belong together. The cure is always the same: look at the game first, plan, build with the right technique, then look at the result and fix what is weak.

## 1. Pick the references

First find out the engine, then settle the style, then read only the files the task needs, before you start building.

**Engine** - look at the project files or the connected tools. The task files hold for every engine in shape, timing, colour and composition; their tool names, sizes and limits are Roblox. **For Unreal, Unity, Godot, web or any other engine, also read `references/engines.md`.** It converts sizes and lenses, names the matching tools and says what does not apply. Ask only if nothing shows which engine it is.

**Style** - one per game, for the world, the effects and the HUD alike:

| Style | How to recognise it | Read |
|---|---|---|
| Stud | Studded plastic, "Grow a Garden type" | `references/stud-style.md` |
| Pixel | Pixel-art textures on 3D models, or voxels | `references/pixel-3d-style.md` |
| Smooth | Clean stylized 3D without studs or pixels | no extra file, the others assume it |

If the user names no style, match the existing game. Ask only if there is no game to look at.

**Task:**

| The task involves | Read |
|---|---|
| Particles, beams, trails, auras, impacts, transformations | `references/vfx.md` |
| Anything that moves: characters, pets, doors, attacks, hits, openings, rare pulls, camera | `references/animation.md` |
| Scenes that take over the camera: intros, boss entrances, fly-throughs, dialogue, endings | `references/cutscenes.md` |
| Any mesh, prop, building, pet or character made in Blender | `references/blender-models.md` |
| Textures, materials, surfaces, signs, decals, UVs, baking, seamless patterns, colour variants | `references/textures.md` |
| A map, area, plot, lobby or the placing of many objects | `references/maps.md` |
| HUD, buttons, menus, shop windows, counters, icons, billboards | `references/hud.md` (contains all three styles, no style file needed) |

A new model usually needs both the model and the texture file, an attack or a reveal both the animation and the effects file, a cutscene with characters also the animation file. Where two files disagree, the style file wins on surfaces, shapes, colour and resolution.

Never mix stud and pixel style on one object. In Roblox, studs run through `MaterialVariant`, and the sharp-pixel setting does not work there. If the user asks for both in one game, say so and ask which one leads.

## 2. Work in this order

1. **Look first.** Take a screenshot from the real player camera. Note the style, background brightness, main colours (hex), material names, stud or pixel size, and bevel size. New work must look like it came from the same game.
2. **Write a short brief.** For each asset or effect: what the player should feel or recognise, the main shape, 3-5 colours, the size next to a character, and a budget.
3. **Build big to small.** Main shape and timing first, detail last. A weak base does not get better with more detail. With many assets, finish one completely, check it, and use it as the standard for the rest.
4. **Check with your eyes.** Capture it as listed in the reference file. Name the 3 weakest things you see, fix them, capture again.
5. **Run the check script** (section 4) and fix or justify every finding.
6. **Stop after 2-3 rounds.** More rounds rarely help and can make things worse. If one part is still weak, rebuild that part instead of tweaking numbers.
7. **Report honestly.** Show the final captures and say what is still weak. If you could not see the result, say that plainly instead of claiming it looks good.

## 3. Rules that always apply

- Use the user's references and existing assets before inventing a look.
- Never change global lighting, bloom or colour correction to rescue one asset unless the user asks. It changes everything else in the game.
- Never delete or overwrite work you did not make. Edit existing objects, or build next to them.
- Assume many players are on phones: low particle counts, few large transparent layers, textures no bigger than needed.
- Never invent asset IDs. Use the project's own assets or make new ones, and confirm that each one loads.
- Engines change quickly. If a property or limit here does not match what the editor shows, trust the editor and the current documentation. If it offers its own guides for a technical step, follow them for the step and this skill for the look.
- Numbers in the references are good starting values, not laws. The existing game and the user's request win.

## 4. Scripts

Each script has its settings at the top: read the file, adjust them, then run its content. The `.luau` scripts are for Roblox. The Python scripts work for every engine: set `ENGINE`, or `--engine` for `texture_check.py`.

**Checks.** They only read and change nothing.

| Script | Where | What it finds |
|---|---|---|
| `scripts/roblox_audit.luau` | Studio, in Edit mode. Set `STYLE`, and add the folder with your effect templates to `ROOTS` | Mixed stud sizes, big plain surfaces, stretched meshes, lost import colours, loose parts, too many colours, weak particle settings, blurry pixel textures, patterns that repeat too often, needless image copies, expensive transparency |
| `scripts/hud_audit.luau` | Studio, on the client during a playtest, with a phone in the device emulator. Set `STYLE` | Mixed fonts, outlines and tile sizes, buttons too small to tap or under the thumbs, tiny or cut text, missing safe area, blurry pixel images |
| `scripts/blender_check.py` | Inside Blender. Checks the selected meshes, or all of them. Set `PIXELS_PER_STUD` for pixel style | Triangle count, holes, flipped normals, loose and doubled vertices, unapplied scale, materials, UVs, sharpness per stud, texture wasted on hidden faces, uneven or stretched pixels |
| `scripts/texture_check.py` | On image files, before the upload. `--studs` or `--metres` for sharpness, `--tile` for repeating ones, `--particle` for effects and icons, `--preview` for a picture to look at | Seams, spots that stand out, noise, flat or burnt colours, wrong normal map direction, wasted size, dark rims around transparency |

A finding is a question, not a verdict. A cloud without studs or a leaf plane with open edges is fine if it is on purpose.

**Builders.** They work on copies or make new things and leave your objects as they are. What they produce is a strong start, not the end: adapt it to the game.

| Script | Where | What it makes |
|---|---|---|
| `scripts/animation_tools.luau` | Studio, in Edit mode. Load once, then short calls | Character clips from poses in plain words, walk and run cycles without sliding feet, a film strip to look at, and a check for any `KeyframeSequence` |
| `scripts/vfx_kit.luau` | Studio, as a ModuleScript | Layered effect templates (impact, slash, charge, reveal, land, pickup, aura) and a timeline with freeze, flash, shake, zoom |
| `scripts/cutscene.luau` | Studio, as a ModuleScript | Scenes from a shot list in plain words: framing, lens, camera moves, text, skipping, clean return. Stills for screenshots and a check in Edit mode |
| `scripts/vfx_textures.py` | Any Python with numpy and Pillow | Particle textures and flipbooks: painted, hard-edged or pixel |
| `scripts/stylized_materials.py` | Blender | Starter materials: wood, stone, metal, plaster, cloth |
| `scripts/bake_textures.py` | Blender | Finished image maps from a model's materials, or a seamless pattern from modelled stones, planks or tiles |

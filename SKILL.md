---
name: overhaul
description: Raises the visual quality of anything built for Roblox - VFX and particle effects, 3D models made in Blender, maps, buildings, props, pets, characters, HUD and menus - in the modern stud style, the 3D pixel or voxel style, or a smooth stylized 3D look. Use it whenever a task makes or changes something players will see in a Roblox game, such as an effect, aura, explosion, mesh, texture, map, plot, shop, pet, skin, icon, button, menu or HUD, or when the user says something looks bad, cheap, flat, AI-made or not good enough. Use it even if they never ask for quality. Also triggers on German requests such as "mach bessere Effekte", "3D-Modell für Roblox", "Stud-Look", "Pixel-Style" or "HUD bauen". Not for pure gameplay scripts, data stores or bug fixes with no visual part.
---

# Overhaul: Roblox visual quality

The user decides what to build and in which style. This skill decides how good it has to be. The usual failure is not broken code but default-looking work: stock particles, a few primitives stuck together, blurry textures, colours that do not belong together. The cure is always the same: look at the game first, plan, build with the right technique, then look at the result and fix what is weak.

## 1. Pick the references

Read only the files the task needs, before you start building.

| The task involves | Read |
|---|---|
| Particles, beams, trails, auras, impacts, transformations | `references/vfx.md` |
| Any mesh, prop, creature or texture made in Blender | `references/blender-models.md` |
| Stud look, studded plastic, "Grow a Garden type" | `references/stud-style.md` |
| Pixel-art textures on 3D models, or voxels | `references/pixel-3d-style.md` |
| HUD, buttons, menus, shop windows, counters, icons, billboards | `references/hud.md` (has a stud, a pixel and a 3D version) |

Combine them when the task needs it: a studded pet needs `blender-models.md` and `stud-style.md`. For a HUD, `hud.md` is enough on its own; add `blender-models.md` when icons are rendered from 3D models. Where two files disagree, the style file (stud or pixel) wins on surfaces, shapes, colour and resolution, because the general files assume a smooth stylized look.

The HUD uses the same style as the world, never a second one. Do not combine stud and pixel style on one object. Studs run through `MaterialVariant`, and Roblox's sharp-pixel setting does not work there. If the user asks for both, say so and ask which one leads.

If the style is unclear, look at the existing game and match it. Ask only if there is no game to look at and the request does not say.

## 2. Work in this order

1. **Look first.** Take a screenshot from the real player camera. Note the style, background brightness, main colours (hex), material names, stud or pixel size, and bevel size. New work must look like it came from the same game.
2. **Write a short brief.** For each asset or effect: what the player should feel or recognise, the main shape, 3-5 colours, the size next to a 5-stud character, and a budget.
3. **Build big to small.** Main shape and timing first, detail last. A weak base does not get better with more detail.
4. **Check with your eyes.** Capture it as listed in the reference file. Name the 3 weakest things you see, fix them, capture again.
5. **Run the check script** (below) and fix or justify every finding.
6. **Stop after 2-3 rounds.** More rounds rarely help and can make things worse. If one part is still weak, rebuild that part instead of tweaking numbers.
7. **Report honestly.** Show the final captures and say what is still weak. If you could not see the result, say that plainly instead of claiming it looks good.

## 3. Rules that always apply

- Use the user's references and existing assets before inventing a look.
- Never change global lighting, bloom or colour correction to rescue one asset unless the user asks. It changes everything else in the game.
- Never delete or overwrite work you did not make. Edit existing objects, or build next to them.
- Assume many players are on phones: low particle counts, few large transparent layers, textures no bigger than needed.
- Roblox changes quickly. If a property or limit here does not match what Studio shows, trust Studio and the current Roblox docs.
- Numbers in the references are good starting values, not laws. The existing game and the user's request win.

## 4. Check scripts

The scripts only read. They change nothing.

- `scripts/roblox_audit.luau` - run it in Studio (Command Bar or any tool that executes Luau). Set the switches at the top: `vfx`, `stud`, `pixel`. It lists stud sizes, big plain surfaces, stretched meshes, colour count, weak particle settings and blurry pixel textures.
- `scripts/hud_audit.luau` - run it in Studio, best on the client during a playtest with a phone in the device emulator. It lists fonts, outline widths and tile sizes in use, buttons too small to tap, tiny or cut text, buttons under the thumbs or outside the safe area, and blurry pixel images.
- `scripts/blender_check.py` - run it inside Blender. It checks the selected meshes, or all meshes if nothing is selected: triangle count, open edges, flipped normals, loose and doubled vertices, unapplied scale, materials and UVs. Set `PIXELS_PER_STUD` for pixel style to also check pixel density and grid.

A finding is a question, not a verdict. A cloud without studs or a leaf plane with open edges is fine if it is on purpose.

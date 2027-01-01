# Overhaul-Claude

A skill for Claude that raises the quality of everything players see and hear in a game. Made for Roblox first, and usable for Unreal, Unity, Godot and web games too.

| Part | What it covers |
|---|---|
| [What usually goes wrong](references/mistakes.md) | The typical mistakes of Claude in every area, what to do instead and how to check it. Marked by how well it is proven |
| [VFX](references/vfx.md) | Timing, layers, textures and settings for particles, beams, trails and mesh effects |
| [Breaking things](references/destruction.md) | Voronoi pieces for stone, wood, glass, ceramic and ice, the moment of the hit, every engine |
| [Motion design](references/motion-design.md) | Springs, order, transitions, moving headlines, counters, logo stings, trailers |
| [Cutscenes](references/cutscenes.md) | Shot lists, lenses, framing, camera moves, cuts, text and safe playback |
| [Animation](references/animation.md) | Walking, attacks, hits, idle, pets, objects, camera and the full sequence of a rare pull |
| [Working in Blender](references/blender-workflow.md) | How Claude builds with few calls: one build file, numbers first, one picture per round, when to stop, common errors |
| [Blender models](references/blender-models.md) | Shapes, bevels, limits and export settings |
| [Realistic pictures](references/realistic-renders.md) | Real objects as a photo: reference first, measured materials, wear in few places, real floors, light for dark metal, checks |
| [From detailed to game model](references/game-ready.md) | One budget for the whole model, what stays shape and what becomes texture, UVs, baking, comparing both versions |
| [Hard surface](references/hard-surface.md) | Machines, vehicles and tech: shapes, bevels, panel lines, greebles, displacement |
| [Meshes](references/meshes.md) | Shading, bevels, modular kits, LOD, GPU instancing and what breaks it, collision, leaves, cleaning generated meshes |
| [PBR materials](references/materials.md) | Real values for colour, roughness and metal, all maps, packing, car paint, brushed metal and hair (anisotropy), skin and wax (subsurface scattering), glass, large floors |
| [Light and picture](references/rendering.md) | Global illumination, reflections, mirrors, cascaded shadows, exposure, tone mapping, HDR bloom, motion blur by camera and by object, post-processing, anti-aliasing, quality levels |
| [Sky and air](references/air.md) | Atmospheric scattering, HDRI skies and skyboxes, times of day, haze, volumetric shafts of light, clouds, smoke |
| [Terrain, plants, water](references/nature.md) | Landscapes with erosion, instanced foliage, wind, Gerstner waves, floating things |
| [Textures](references/textures.md) | Painting, material recipes, seamless patterns, UVs, baking, transparency, colour variants and import |
| [Maps and places](references/maps.md) | Grey blocks, first view, paths, terrain, plants, decoration, areas, borders and performance |
| [Stud style](references/stud-style.md) | The modern studded plastic look: one stud size, shared palette, clean tiling |
| [3D pixel style](references/pixel-3d-style.md) | Low-poly models with sharp pixel-art textures, or voxels |
| [Sound](references/sound.md) | Effects, music and ambience: which sounds a game needs, how to build and measure them, licences, mixing, combos and rare pulls |
| [Other engines](references/engines.md) | Sizes, lenses, tools and settings for Unreal, Unity, Godot and the web |
| [HUD and menus](references/hud.md) | Layout, scaling, motion and three matching looks: stud HUD, pixel HUD and 3D HUD |

![The same cat as stacked primitives, as a soft model from the kit, and the sheet with four views that Claude checks](assets/blender-preview.jpg)

*Left: plain primitives. Middle: the same idea with `blender_kit.py`. Right: the picture Claude looks at once per round. Rendered in Blender.*

![The same hand plane twice: white dotted edges, blotchy metal and a smeared floor on the left, clean dark steel, real grain and real boards on the right](assets/realistic-preview.jpg)

*Same model. Left: the mistakes AI pictures usually have. Right: materials, wear, floor, light and camera from `render_kit.py`. Rendered in Blender.*

![A detailed radio with 256,832 triangles above, the light version with 3,488 below: they look the same](assets/game-ready-preview.jpg)

*The same radio before and after `game_ready.py`. The light one is made for a game, its detail sits in the textures. Below: the three places that differ most, found and enlarged by the script. Rendered in Blender.*

![An island with cliffs in steps, trees and blue waves](assets/nature-preview.jpg)

*Real picture from Godot 4.8. Land, plants and waves come from the scripts `terrain_gen.py` and `waves.py`.*

![The same courtyard twice: flat grey light on the left, warm sun, bounce light and shadows on the right](assets/rendering-preview.jpg)

*Real pictures from Godot 4.8. Same models, textures and camera. Left: standard settings. Right: light and picture settings from the guide.*

![The three HUD looks: stud, pixel and 3D](assets/hud-preview.png)

*Mock-up of the three HUD looks. Not a screenshot from a game.*

![The same chest and ground, plain colours on the left, textured on the right](assets/texture-preview.jpg)

*Same model, same light. Left: plain colours. Right: textured with the two builder scripts. Rendered in Blender, not a screenshot from Roblox.*

![A small pixel pet in front, behind it the same pet scaled up with huge pixels and a redrawn version with small pixels](assets/scaling-preview.jpg)

*Why big versions need their own texture. Left: the small pet, just scaled 3 times. Right: redrawn, its pixels are as small as those of the pet in front. Rendered in Blender, not a screenshot from Roblox.*

![A wall, a pane, a beam and a vase in pieces, below them three machines with technical details in a recess](assets/break-preview.jpg)

*Top: every material breaks in its own way, made by `fracture.py` and pulled apart to look inside. Bottom: three greeble recesses from `hard_surface.py`. Rendered in Blender.*

![Six skies: noon, golden hour and overcast, below them painted ones by day, at sunset and at night](assets/sky-preview.jpg)

*Skies from `sky_tools.py`, calculated on top, painted below. Also as the six pictures for a Roblox sky.*

![A machine as plain blocks and the same one with bevels, panel lines, vents and bolts, below it frames of smoke and an explosion](assets/craft-preview.jpg)

*Top: the same machine before and after the hard surface tools. Bottom: frames from the smoke renderer. Made in Blender and Python, not screenshots from a game.*

![Four sounds drawn as pictures: one beep is a single line, coin, heavy hit and legendary pull have many layers](assets/sound-preview.png)

*Claude cannot hear, so it looks: time runs to the right, low tones are at the bottom. Left the usual beep, then three sounds from `sound_kit.py`.*

It also has scripts. The Python ones work for every engine, the Luau ones only in Roblox. These check and leave your work as it is:

- [`roblox_audit.luau`](scripts/roblox_audit.luau) finds the same mesh uploaded many times, mixed stud sizes, models that were scaled up until their pixels got huge, scripts that do so, big plain surfaces, colours lost on import, too many colours, weak particle settings, blurry pixel textures and patterns that repeat too often in Studio.
- [`hud_audit.luau`](scripts/hud_audit.luau) finds buttons that are too small to tap, tiny or cut text, mixed fonts and outlines, and blurry pixel images in the interface.
- [`light_audit.luau`](scripts/light_audit.luau) finds weak light, wrong shadow colours, effects that are too strong and settings without effect in Studio.
- [`render_audit.py`](scripts/render_audit.py) reads an Unreal, Unity, Godot or web project and lists the settings that hurt the picture.
- [`frame_check.py`](scripts/frame_check.py) finds burnt or flat areas, stairs, softness, flicker and dangerous flashes in screenshots.
- [`sound_check.py`](scripts/sound_check.py) measures sounds and finds bare beeps, delay, clicks, wrong loudness, bad loops and bass that phones cannot play.
- [`sound_audit.luau`](scripts/sound_audit.luau) measures the sounds of a Roblox place and finds dead IDs, late starts and missing variations.
- [`pbr_maps.py`](scripts/pbr_maps.py) checks PBR sets. It can also make normal and occlusion maps from a height map and pack them for each engine.
- [`blender_check.py`](scripts/blender_check.py) finds holes, flipped normals, flat leftovers without thickness, black splinters beside cuts, parts that waste triangles, loose vertices, unapplied scale, wasted texture space and uneven or stretched pixels in Blender.
- [`texture_check.py`](scripts/texture_check.py) finds seams, noise, wrong normal maps, wasted size and dark rims in image files. It needs Python with numpy and Pillow, or it runs inside Blender.

![Film strips of a run and a punch, below them an impact, a slash and a rare pull](assets/motion-preview.jpg)

*Clips and effects made with the scripts below. Drawn by a small simulation of the same numbers, not screenshots from a game.*

![Four shots of a boss intro: wide, close, over the shoulder, medium](assets/cutscene-preview.jpg)

*Four shots framed by the cutscene script. Also a simulation, not a game.*

And builder scripts:

- [`animation_tools.luau`](scripts/animation_tools.luau) turns poses in plain words into R15 and R6 animations, makes walk and run cycles whose feet do not slide, shows a film strip and checks clips.
- [`cutscene.luau`](scripts/cutscene.luau) turns a shot list in plain words into a scene, finds jump cuts, crossed lines and blocked cameras, and always gives the camera back.
- [`vfx_kit.luau`](scripts/vfx_kit.luau) builds layered effects and plays them on a timeline with freeze, flash, shake and zoom.
- [`sound_kit.py`](scripts/sound_kit.py) builds 79 game sounds with variations, from a click to a legendary pull, and has the blocks for your own.
- [`music_kit.py`](scripts/music_kit.py) writes background loops in eight moods with separate tracks for drums, bass, chords and melody.
- [`sound.luau`](scripts/sound.luau), [`sound.mjs`](scripts/sound.mjs) and [`sound.gd`](scripts/sound.gd) play them in Roblox, on the web and in Godot: variations, combos, distance, cross-fades, volume sliders.
- [`vfx_textures.py`](scripts/vfx_textures.py) draws particle textures and flipbooks in a painted, hard-edged or pixel look.
- [`mesh_finish.py`](scripts/mesh_finish.py) makes clean game copies in Blender: normals, pivot, simpler versions, collision.
- [`godot_shot.gd`](scripts/godot_shot.gd) and [`web_shot.mjs`](scripts/web_shot.mjs) take screenshots of a running game from the command line.
- [`terrain_gen.py`](scripts/terrain_gen.py) makes landscapes with erosion, paths, materials and plants for all five engines.
- [`waves.py`](scripts/waves.py) and [`waves.luau`](scripts/waves.luau) make water that rolls like real waves and tell boats how high it is.
- [`volume_flipbook.py`](scripts/volume_flipbook.py) renders smoke, steam, explosions and clouds as flipbooks.
- [`motion.luau`](scripts/motion.luau) and [`spring.mjs`](scripts/spring.mjs) animate interfaces with springs, waves of cards, counters and moving headlines.
- [`shadow_calc.py`](scripts/shadow_calc.py) finds shadow distance and cascade splits.
- [`blender_kit.py`](scripts/blender_kit.py) is the base for models in Blender: soft bodies, faces, lofts, checks in numbers, one picture with four views, export.
- [`hard_surface.py`](scripts/hard_surface.py) cuts, bevels and adds panel lines, vents, bolts and greebles in Blender.
- [`render_kit.py`](scripts/render_kit.py) makes realistic pictures of objects in Blender: materials, wear, floor, light, camera, and a check that finds floating parts, burnt areas and tinted shadows.
- [`game_ready.py`](scripts/game_ready.py) turns a model with millions of triangles into a light one for games, bakes the detail into textures and shows both side by side.
- [`fracture.py`](scripts/fracture.py) breaks models into pieces that fit together, [`fracture.luau`](scripts/fracture.luau) lets them fly in Roblox and cleans up.
- [`sky_tools.py`](scripts/sky_tools.py) makes HDRI skies, cuts them into the six Roblox pictures and turns the sun of a photo into a real light.
- [`stylized_materials.py`](scripts/stylized_materials.py) makes starter materials in Blender for wood, stone, metal, plaster and cloth.
- [`pixel_resize.py`](scripts/pixel_resize.py) prepares the texture for a bigger version of a pixel model, so its pixels stay as small as everywhere else.
- [`bake_textures.py`](scripts/bake_textures.py) turns a model's materials into finished image maps, or modelled stones and planks into a seamless pattern.

## Install for Claude Code

Windows (PowerShell):

```powershell
git clone https://github.com/ItsHezy/Overhaul-Claude "$env:USERPROFILE\.claude\skills\overhaul"
```

macOS or Linux:

```bash
git clone https://github.com/ItsHezy/Overhaul-Claude ~/.claude/skills/overhaul
```

To update later, run `git pull` in that folder. Start a new session afterwards. Claude loads the skill by itself when you ask for effects, realistic renders, animations, cutscenes, models, materials, light, maps, sound or anything else players see or hear. To call it directly, type `/overhaul`.

## Use it with another AI

Paste the matching file from `references/` under your normal prompt. Use the stud file or the pixel file, not both. For menus, use the HUD file and name the style you want. For anything but Roblox, add `engines.md`.

## Good to know

The numbers (particle counts, bevel sizes, triangle targets, colours) are starting values. Your game and your references come first. Engines change often, so trust the editor when something here does not match.

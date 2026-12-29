# Modern stud style

Chunky toy-like shapes, clean studded plastic, punchy colours, readable from far away. Not a 2008 retro copy, and not smooth low poly with studs thrown on top.

Together with `blender-models.md`, this file replaces the rules on baked colour textures, bevel size and number of sides. Blockout, limits, import and checks still apply.

## Look first
- List the existing stud materials, stud sizes, main colours (hex), bevel size and lighting. Reuse those exact materials and colours. Only create new ones if none exist.
- In reference images check: stud shape, stud size next to the character, how much is studded and how much is smooth.

## The stud material
- Studs are a tiling material, never modelled geometry. Exception: a few giant studs as a design feature.
- One `MaterialVariant` on Plastic with `MaterialPattern = Regular`. Organic breaks the grid.
- Colour map: near-white, so the part's `Color` tints it. Rounded-square or round stud, soft bevelled rim, thin slightly darker outline. Low contrast: clear up close, calm from far away.
- Normal map in OpenGL format. If studs look like holes, flip the green channel.
- Slightly glossy plastic, never mirror-like.

Everything without studs (signs, faces, smooth hero parts, dirt and wear) follows `textures.md`, kept simple and clean.

## One stud size
- One main stud size for ground, walls, buildings and plots. If nothing exists yet, aim for about 0.5-1 stud per bump next to a 5-stud-tall character.
- One half-size version for small props and pets. Never mix sizes on one object or on surfaces that touch.
- Giant objects keep the main stud size. More studs is what makes them feel huge.
- Tiling starts from the middle of a mesh face, so the wrong size slices the outer studs. An even number of studs along each side is the safest choice. Neighbouring pieces continue the same grid.

## What gets studs
- Studs: ground, walls, roofs, platforms, crates, blocky bodies, all big flat faces including the sides.
- Smooth: faces and eyes, text, icons, glass, liquid, neon, drips, thin trim, very small parts, strongly curved surfaces.
- Every smooth part needs a reason. A large plain flat surface is a mistake.
- Neon only as thin accents, never as a body material.

## Shapes
- Build from boxes, slabs, steps and chamfered blocks. Prefer stepped roofs and terraces over smooth slopes.
- Exaggerate: thick frames, fat posts, oversized signs, few but bold details.
- Three levels of detail: big mass, medium parts (frames, ledges, trims that stick out 0.1-0.3 studs), a few small accents. Big flat walls get trims, pillars, steps or panels.
- Small consistent bevel (about 0.1-0.2 studs) on large and hero shapes so edges catch light. Tiny parts stay crisp.
- Trees, rocks, clouds and bushes are 2-5 chunky blocks at different sizes and angles, not smooth balls.

## Colour
- 5-8 colours per area: 2-3 main, 1-2 neutral, 1 accent. Exact shared hex values, no random near-duplicates.
- 2-3 shades per material: lighter top, main side, darker trim or base. Neighbouring parts differ clearly in brightness.
- Large areas slightly calmer, strongest colours on things players should notice.
- Ground: a soft checker made from two close shades or one faint tiled `Texture` (about 80% transparent). Never hundreds of coloured plates.

## Blender meshes with studs
- Roblox parts for simple boxes, Blender for shapes parts can't do.
- 1 unit = 1 stud. Model at final size and apply scale. Never stretch a stud mesh on one axis in Studio. If studs are modelled or painted on, do not scale it evenly either: the studs grow with it and no longer match the world. Studs from a `MaterialVariant` keep their size, but bevels and painted faces still get coarse, so build giants as their own model.
- Roblox projects materials onto a mesh from a box around it and ignores your UVs. Keep stud faces flat and close to the axes, and mark the bevel edges sharp.
- For the stud material, leave the mesh without `TextureID` or `SurfaceAppearance`. Split it by colour into separate parts and set `Color` in Studio.
- If a mesh really needs its own texture, add studs as `Texture` objects on its six faces, at the same stud spacing.
- Round objects: 8-12 flat sides if they need studs, or keep them smooth and put them on a studded base.

## Pets and characters
- Chamfered block body, big head, short block limbs, simple bold eyes, one signature feature readable as a silhouette. 2-3 colours plus one accent.
- Half-size studs on the body, smooth face. About 2,000-4,000 triangles.

## UI and effects
- UI: see the stud section in `hud.md`.
- Effects: chunky blocks, stars, rings and bubbles with hard edges, not realistic smoke (`--look hard` in `scripts/vfx_textures.py`).
- Animation: short, snappy, toy-like, with clear holds.

## Check
- Capture from the player camera, close up, and from far away.
- Look for: mixed stud sizes, cut or stretched studs, inverted studs, large plain faces, flickering overlapping surfaces, gaps, noisy studs in the distance, colours outside the palette.
- Run `scripts/roblox_audit.luau` with `STYLE = "stud"`.
- Done when a new object looks like it came from the same toy box as the rest.

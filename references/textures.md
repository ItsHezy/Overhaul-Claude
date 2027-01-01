# Textures

Work like a senior texture artist for stylized games. One flat colour, random noise, a photo stuck on a mesh and an obvious repeat are failures.

This file covers how to paint, model, bake and import images for parts, meshes and terrain. Physical values, packing and special surfaces such as glass and water: `materials.md`. Particle images: `vfx.md`. Interface images: `hud.md`. In pixel style, `pixel-3d-style.md` replaces sections 2 to 5. In stud style, the stud material from `stud-style.md` covers the big faces and this file covers the rest: signs, faces, marks, smooth hero parts.

Contents: 1 Choose the method, 2 Size and sharpness, 3 Paint the colour map, 4 Material recipes, 5 The other maps, 6 Repeating textures, 7 UVs, 8 Bake in Blender, 9 Transparency, 10 Colour variants, 11 AI generators, 12 Into Roblox, 13 Check

## 1. Choose the method

| Surface | Use | Good to know |
|---|---|---|
| Floors, walls, simple parts, terrain | `MaterialVariant` | Cheapest. Tinted by the part's `Color`. Ignores the UVs of a mesh |
| Repeating pattern on one face, or at an exact position | `Texture` object | Set `StudsPerTileU/V`. Each one costs an extra draw call |
| One mark: sign, crack, moss, dirt, poster | `Decal` | Can also carry normal, roughness, metalness and glow maps |
| Hero object, pet, tool, anything seen up close | `SurfaceAppearance` with baked maps | One set per mesh |
| Many small props | One shared gradient palette or atlas | See below |
| Modular buildings, frames, rails | One trim sheet for the whole set | See section 6 |

**Gradient palette:** a 64-128 px image made of vertical colour ramps, one per material, light at the top and dark at the bottom. Lay each part's UVs over a ramp. Dozens of props share one tiny image and still get a gradient.

Put things into one atlas only when they appear together and share a material. Roblox streams textures by need, and one close object forces the whole atlas to load sharp.

## 2. Size and sharpness
- Aim for about 50 pixels per stud on normal objects: 256 px for 5 studs, 512 for 10, 1024 for 20. Hero objects and things held in front of the camera get up to 100-128.
- From the normal camera, 15 studs away, one stud is about 50 pixels tall on a 1080p screen. More pixels per stud than that only show up close, and shapes smaller than about 0.1 stud are lost.
- Neighbouring objects have the same sharpness. A crisp crate on a blurry floor looks broken.
- **Scaling an object scales its texture.** At 3 times the size, 50 pixels per stud become 17, and brush strokes, seams and dirt get 3 times as thick. A giant pet made with `ScaleTo` looks blurry and like a toy held too close. Decide the final sizes before you texture. In pixel style the limit is 10%, see `pixel-3d-style.md`. In smooth style about 1.5 times is the limit, then use one of these:
  - A new bake or a new painting from the same model at the bigger size, with finer strokes and more small shapes.
  - A pattern that repeats (`MaterialVariant`, or `Texture` objects with the normal `StudsPerTile`) for the body, and an own texture only for face and markings.
  - Flat colours, gradients and real geometry. They stay clean at any size, so plan things that grow a lot this way from the start.
- Pixels per stud a big object needs = 770 / the nearest distance in studs from which players normally see it (1080p, field of view 70). Seen from 40 studs that is about 20, so a 60-stud pet needs about 1200 pixels over its height, not 3000.
- Always powers of two. Doubling the size costs four times the memory. File size and format do not matter for memory, only pixels.
- Most images need 512 or less, small props 256 or less. Roblox can show up to 4096, but that only pays off on huge surfaces seen up close.

## 3. Paint the colour map
Add layers from big to small and stop when it reads. Every layer has a job:

1. **Flat colours.** Neighbouring materials differ clearly in brightness. Check in greyscale.
2. **Height gradient.** Top lighter and warmer, bottom darker and cooler, about 15-25%. It leads the eye to the top.
3. **Contact shadows** in corners, under rims and where parts touch. Tint them towards blue or purple, never towards black.
4. **Large soft patches** in the same colour family, about 8-15% lighter or darker, so big areas are not one tone.
5. **Material pattern** (section 4): few, bold, deliberate shapes in three related tones.
6. **Light edges** on outward corners, thin and slightly warm. This makes a shape readable from far away.
7. **Wear where it would happen:** handles, corners, feet, below the bolts. 3-6 places with a reason, the rest whole. The same light line on every edge is the clearest sign of a machine at work. The table of places is in `realistic-renders.md`, section 5.
8. **One focal point** with the strongest contrast and the richest colour.

- Keep about 70% calm. The contrast between big areas is stronger than the contrast inside them.
- Shift the hue along with the brightness. Only adding black or white looks dead.
- Save full saturation for small areas.
- Soft shading without a direction is fine. Never paint a cast shadow or a sun highlight from one side, because the real light in the game will contradict it.
- Vary the hardness: crisp edges on cracks and chips, soft ones on patches.
- Do not cover weak shapes with detail. Fix the model first.

## 4. Material recipes

| Material | Shapes that sell it | Roughness | Typical mistake |
|---|---|---|---|
| Wood | Long flowing bands along the plank, a few dark lines, a knot or two, end grain on cut faces, each plank its own tone | 0.75-0.85 | Same grain on all planks, grain running across |
| Stone | Big flat facets in 2-3 tones, light chipped edges, few cracks that start at an edge | 0.85-0.95 | Even speckle noise |
| Metal, clean | Broad soft tone changes, bright edges, roughness that varies a little | 0.3-0.45 | Grey without reflections |
| Metal, worn | Paint chipped at corners showing bare metal, dirt under bolts and seams | 0.5-0.7 | Rust spread evenly |
| Plastic, toy | Almost flat colour, crisp light edge | 0.4-0.55 | Too much texture |
| Plaster, paint | Large cloudy patches, few brush strokes, bricks showing at a corner | 0.9 | Visible canvas noise |
| Cloth | Soft folds, seams, stitched border, slight wear at the hem | 0.9-1 | Tiny weave that flickers |
| Grass, leaves | Clumps of blades or leaves in 3 tones, dark gaps, light tips | 0.85-0.95 | Single hairs, one green |
| Sand, dirt, snow | Soft waves, a few pebbles or tracks, coloured shadows | 0.9-1 | Grain noise |
| Ice, crystal | Sharp facets, light core, dark rim, thin white cracks | 0.1-0.25 | Plain transparency |
| Lava, magic | Dark crust with a glowing network, brightest in the middle of each line | crust 0.9 | Glow everywhere |
| Skin, fur of pets | Lighter belly and muzzle, darker back, soft blush, 3-6 fur tufts at the edges | 0.7-0.85 | Hair by hair |

In Blender, `scripts/stylized_materials.py` gives you an underpainting for wood, stone, metal, plaster and cloth. Adjust it to the game and add the special details yourself.

## 5. The other maps
- **Roughness** (greyscale, white = matt) separates materials more than colour does. Give every material its own value and vary it slightly. In Roblox go about 0.1 higher than in other programs, or it looks wet.
- **Metalness** (greyscale) is 0 or 1. Painted, rusty or dirty spots on metal are 0. Metal needs a bright colour in the colour map and something to reflect.
- **Normal map** (OpenGL, green points up) is for bevels, grooves, bolts, planks and stone relief. Shapes that change the silhouette belong in the mesh. Leave the map out if it is almost flat.
- **Glow mask** (`EmissiveMaskContent`) with `EmissiveStrength` and `EmissiveTint`. The glow is multiplied by the colour map, so a glowing spot must also be bright there. Black does not glow.
- There is no slot for ambient occlusion or height. Contact shadows go into the colour map.
- Save the colour map as sRGB, all others as Non-Color. A greyscale map can be half the size of the colour map.

## 6. Repeating textures
**Model it instead of drawing noise.** This gives the best result: build 8-20 stones, planks or tiles in Blender inside a square and run `scripts/bake_textures.py` with `MODE = "tile"`. It copies the pieces around the square, so the seams vanish, and it bakes colour, roughness and normal map together. Let pieces stick out over the border, so no straight line gives the square away. No piece is longer than the square, rows add up to its exact size, and a ground plane fills the gaps.

- If you paint or generate an image instead: shift it by half its width and height, repair the cross in the middle, keep the new edges untouched.
- No spot stands out. One bright stone or flower becomes a grid of dots. Put special pieces on a decal or a separate mesh.
- Light must be even. A tile that is brighter on one side turns into stripes.
- The pattern has the right scale next to a 5-stud character: bricks about 1 x 0.5 studs, planks 0.75-1.5 wide, cobbles 1-2.
- Large areas: one tile covers 8-16 studs. If it repeats more than about 8 times in one view, break it up.

**Break up the repeat:** `MaterialPattern = Organic` for grass, dirt and rock without a grid (never for bricks, planks or studs). Large faint dirt or moss decals on top, at a different size from the tile. Two or three related variants in patches. Trims, posts, kerbs, plants and changes in height where the eye would follow the repeat.

**Trim sheet:** one image of horizontal strips that repeat to the left and right: plank, moulding, bolted metal band, rope, plain strip. Lay the UVs of frames, beams and rails along the strips. Keep the strip height at the same pixels per stud, leave some room for later, and give all modules the same sheet.

## 7. UVs
- One UV map, inside 0-1, no accidental overlap. Same pixels per stud everywhere, except more for faces and focal points and less for undersides.
- **Do not spend texture on hidden faces.** Parts stuck into each other often hide half of the surface. Shrink their islands. Deleting the faces is riskier, because some still show at an angle and leave a hole. `scripts/blender_check.py` tells you the share.
- Cut seams where materials change, along hard edges, or where nobody looks. Straighten islands of planks, frames and straps so lines stay straight.
- Mirror or stack identical parts to win sharpness, but not where text, damage or the focal point is.
- Leave space around islands: about 8 px at 512, 16 px at 1024. Fill it with the island's own colour, or coloured lines show at the seams from a distance.

## 8. Bake in Blender
1. Finish the model and the UVs. Triangulate before baking a normal map and export the same triangles.
2. Give every material area its own shader with colour, roughness and metalness. Procedural nodes are fine here, they get baked.
3. Run `scripts/bake_textures.py`. It works on a copy: packs new UVs with little space for hidden faces, adds gradient, contact shadows and light edges, writes the maps and places a finished object `<name>_textured` with one material. The strengths are settings at the top. If you made good UVs yourself, set `UNWRAP = False`.
4. Read the pixels per stud it prints. Below about 40 the pattern you see in Blender turns to mush: raise `SIZE` or split off parts, do not add more detail.
5. Look at the result, change materials or strengths, bake again. Paint the special details on the baked colour map or as separate geometry.

**From a detailed model to a light one** use `scripts/game_ready.py` and read `game-ready.md`: it bakes part by part, four times bigger, and compares both. `HIGH_POLY` in this script is only for one simple pair in a painted style. Edges of the detailed model must be rounder than in reality, or they vanish in the map.

## 9. Transparency
- Leaves, grass, chains, lace: `SurfaceAppearance.AlphaMode = Transparency` with `MeshPart.Transparency = 0` for clean cut-outs. Soft half-transparent edges need at least 0.02.
- **The colour under transparent pixels counts.** If it is black or white, every edge gets a dark or light rim. `scripts/texture_check.py --bleed` writes a repaired copy.
- Cut the mesh close to the shape. Empty transparent area costs as much as visible area, and stacked layers multiply it.
- `DoubleSided` only where the back is really seen.

## 10. Colour variants
Do not make one image per colour. It costs memory and every fix has to be repeated.
- Whole object: light, nearly neutral colour map, then tint with `SurfaceAppearance.Color`. A script can change it while the game runs.
- Only some areas: `AlphaMode = TintMask`. Opaque alpha gets the tint, transparent alpha keeps the painted colour.
- Show the part's own colour: `AlphaMode = Overlay` (the default). Transparent alpha shows `MeshPart.Color`. This is also why a colour map with accidental transparency looks wrong.
- Rare versions get more than a new colour: other roughness, a glow mask or an extra pattern.
- Other maps of a `SurfaceAppearance` cannot be swapped while playing. Prepare several and switch the object. Decals can change their image at runtime.

## 11. AI generators
Studio can generate materials and textures, and some sessions offer this as a tool. Good for first drafts and repeating surfaces, weak for faces, text and clean shapes.
- Work on a copy: generating a texture replaces the original.
- Use a screenshot of the game as reference. Ask for "stylized, hand-painted, flat even lighting, no shadows, large simple shapes" and name the colours. For later tinting, ask for greyscale.
- Never use the first result unchecked. Compare with existing assets, then fix baked light, seams, sharpness, palette and roughness.
- One generator and one wording for a whole set. Mixed sources show immediately.
- Only use images the user owns or that are free for this use. No textures from other games.

## 12. Into Roblox
- `MeshPart` gets a `SurfaceAppearance`. After every import, check each slot, since an image can end up in `TextureID` or go missing. With a `SurfaceAppearance` in place, clear `TextureID`.
- `MaterialVariant`: put it in `MaterialService`, pick the matching `BaseMaterial` for sound and physics, set `StudsPerTile` to the size the tile was built for. Terrain uses it through the override in the Material Manager.
- Upload each image once and reuse its ID. Uploads are permanent, so check first. Upload under the same owner as the game, or the image may not load.
- Do not preload every texture. It works against Roblox's own streaming.
- As of late 2026, interface images, `SurfaceGui` images and terrain are not streamed, so their size matters most.

## 13. Check
1. `python scripts/texture_check.py <folder> --preview preview.png`, plus `--tile` for repeating textures, `--studs` with the width one image covers, and `--style`. Then **open the preview and look**: repeat, greyscale, far away.
2. `scripts/blender_check.py` for sharpness per stud and hidden faces, `scripts/roblox_audit.luau` for the finished place.
3. In Studio, in the game's own lighting: up close, from the player camera, from 80 studs away, next to an existing asset and once at low graphics quality.
4. Ask: Can you name every material without its colour? Does the focal point win? Do you see a grid, a seam, a rim, flicker? Do the bumps stick out, or are they inverted?

If a texture is still weak, go back to layers 1 to 3. More detail does not save a weak base. Done when it looks hand-made and belongs next to the best asset in the game.

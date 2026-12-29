# 3D pixel style

Two modes. **Mode A** (default): low-poly 3D models with crisp pixel-art textures. **Mode B**: voxel models made of equal cubes, used when the user says voxel, cubes or blocks like MagicaVoxel. Never mix both on one object.

Work like a senior pixel artist who also models in 3D. Blurry textures, random noise, or a normal model with a downscaled photo on it are failures.

Together with `blender-models.md`, this file replaces the rules on bevels, smooth shading, number of sides, baked gradients and texture size. Blockout, limits, import and checks still apply.

## One pixel size for everything
- One density for the whole game, written down. Default: 8 pixels per stud (a 5-stud character is 40 pixels tall). Chunkier: 4. More detailed: 16. If the game already has one, measure it and match it.
- Every object, prop, character and effect uses that density. Big and small pixels next to each other ruin the style.
- Model on the pixel grid: at 8 px per stud, all sizes are multiples of 0.125 studs. No geometry thinner than one pixel.
- Never scale a finished object to resize it, not in Blender, not in the editor, not in a script. See the next section.

## The same thing in several sizes
A texture has a fixed number of pixels. Make a pet 3 times as big and every pixel on it is 3 times as big: a giant with four squares for an eye, standing on ground with fine pixels. It looks like a cheap blow-up, and it is the most common way to ruin this style. It usually happens late and in a script: pets that grow, giant or rare variants, bosses made from normal enemies, eggs, trophies, shop displays.

![Small pet, the same pet scaled 3 times with huge pixels, and a version redrawn with small pixels](../assets/scaling-preview.jpg)

**Before painting, list every size the object will ever have**, including growth stages and rare giants. Ask if the plan does not say. Then:

| New size compared to the drawn one | What to do |
|---|---|
| 0.9 to 1.1 times | Scaling is fine, nobody sees it |
| Up to 4 times | Same mesh, own texture: old image size times the factor, then redraw. 2 and 4 are the easiest, because the image stays at 64, 128, 256 and every UV edge stays on a pixel. With 3 the script fills the image up to the next such size and prints how to shrink the UVs |
| More than 4 times | Own model. The body gets small repeating patterns at the normal density, only the face gets its own texture. What used to be three pixels (eyes, buttons, claws, teeth) becomes real geometry |
| Smaller | Own, simpler texture with fewer pixels. Keep the silhouette, the eyes and one marking, drop the rest. A shrunk texture flickers |
| Stretched on one axis | Never. Pixels turn into rectangles. Change the mesh and its UVs |

**Making the bigger texture**
1. `python scripts/pixel_resize.py Cat_Color.png --was 6 --studs 12` makes the base layer: right number of pixels, stair steps rounded, same palette. Enlarging it with nearest neighbour instead changes nothing at all, it only looks like more pixels in the file.
2. Redraw it. This is the actual work: eyes with pupil, light and rim, a real mouth, ragged edges between two colours, clusters of fur, scales or cracks, a shadow under the chin. Outlines and highlights are 1-2 pixels thick again, not 3 or 6.
3. Large calm areas now need some life, but the clusters have the same size in pixels as on the small version and on the ground.
4. Put the small one, the big one and the ground into one picture. All pixels have the same size, or it is not finished.

**Growing in the game**
- A short pop is fine: up to about 15% for less than half a second, then back.
- Lasting growth runs in stages. Each stage is its own finished model. Swap them behind a flash, a poof or a white frame (`animation.md`, section 7). Never let `ScaleTo` or a size tween do the growing.
- Random weights and sizes stay within 10% of a stage. The next stage takes over above that.
- `Model:ScaleTo()` also scales the effects inside the model, so their pixels grow too. Give each stage its own effects.
- `Texture` objects are stretched along by `ScaleTo`. Compare `StudsPerTileU/V` afterwards and set the normal value again.
- Voxel models (mode B): scaling makes bigger cubes. Build the big version again on the same grid, with more cubes.

If a finished game already has scaled models, find them with `scripts/roblox_audit.luau` (section SIZES), start with the ones players see biggest and most often, and show the list before rebuilding everything.

## Plan
- Brief: silhouette, main shapes, texture size, palette (hex), light direction.
- Block out first and check it as a black silhouette. It must be recognisable without texture.

## Shapes, mode A
- Few, clear, chunky shapes with exaggerated proportions. The silhouette comes from geometry, small detail from the texture.
- Hard edges, flat shading, no bevels or subdivision. Round things use 6-10 sides.
- Thin complex parts (leaves, grass, chains) are flat planes with cut-out pixels.
- Usually 50-800 triangles for props, up to about 2,000 for characters and hero objects.

## Shapes, mode B
- One fixed voxel size for the whole game (start with 0.25 studs). Every cube sits on the grid.
- Build only outer surfaces and merge flat areas into large faces. Put colour in a texture with 1 pixel per voxel. Never one part per cube.
- Moving parts are separate objects with clean pivots.

## Palette
- One shared palette, about 24-48 colours for the game, 8-16 per object.
- 3-5 shades per material. Shift the hue as well as brightness: shadows cooler, highlights warmer, up to about 20 degrees per step. Lower the saturation in the brightest shades.
- Neighbouring materials differ clearly in brightness. Check in greyscale.

## Pixel textures
- Draw them on purpose, pixel by pixel, by hand or with code, using palette colours only. Never downscale a photo or a generated image and call it pixel art.
- Work in clusters: clean groups of pixels that describe a form. No lone stray pixels, no random noise.
- Paint the light in: top faces lightest, sides medium, underside darkest. 1-pixel highlights on upper edges, 1-2 pixel shadow steps where parts touch.
- Avoid pillow shading (dark outline fading to a bright centre), banding, jagged lines and heavy dithering.
- Give each material its own pattern: long broken lines for wood, sharp diagonal highlights for metal, soft clusters for cloth, bright streaks for glass.
- About 70% calm areas, 30% detail, strongest contrast at the focal point.
- Tiling textures: test 3x3. If a repeat stands out, fix it and add 2-3 variants.

## Blender
- Use Blender. 1 unit = 1 stud. Apply scale.
- Image interpolation = Closest. View transform = Standard, so colours match.
- UVs are straight rectangles snapped to the pixel grid, never rotated at odd angles or stretched. Every face has the same pixel density.
- Extend colours past each UV island, by 2-4 pixels where there is room and at least 1 on tiny textures, because Roblox blends textures at a distance.
- Export textures as PNG at original size, only fully opaque or fully transparent pixels.

## Roblox setup
Roblox added sharp pixels for 3D surfaces on 24 November 2026. Older habits (upscaling every texture to 1024) are outdated.

- Put a `SurfaceAppearance` in the MeshPart, set its `ColorMap`, and set `ResampleMode = Enum.ResamplerMode.Pixelated`. `Decal` and `Texture` have the same setting.
- It does not work with `MeshPart.TextureID`, `MaterialVariant` or Terrain. Do not use those for pixel art.
- The importer likes to put a colour texture into `TextureID`, where it stays blurry. After every import, move that image into a `SurfaceAppearance` with `Pixelated` and clear `TextureID`.
- Older projects often use enlarged textures in `TextureID`. They look sharp too, but need far more memory. Build new assets the new way, and suggest converting the old ones instead of doing it unasked.
- Upload at original size (e.g. 32x32 or 64x64). Never upscale these: an enlarged copy costs far more memory and adds nothing.
- Flat, matte look: no normal map, no metal, high roughness. If you add other maps, make them the same size as the colour map.
- Ground and walls: `Texture` objects with `StudsPerTileU/V` = tile pixels / density (32 px at 8 px per stud = 4 studs).
- Unique hero objects get their own texture, small props share one.

## Pixel effects
This replaces the soft textures, glows and fades from `vfx.md`. Its timing, layering and performance rules still apply.

- `ParticleEmitter`, `Beam` and `Trail` have no Pixelated setting. For these only, draw the sprite small and enlarge it by a whole number with nearest neighbour (32x32 drawn, x8 = 256 per frame, 4x4 frames on a 1024 sheet).
- Particle size in studs = drawn pixels / density, so effect pixels match the world. Keep `Size` constant; growing and shrinking happens in the drawn frames.
- `scripts/vfx_textures.py --look pixel --pixels 32` draws a base set in this form. In the kit, set `look = "pixel"`: it stops rotation and cross-fading.
- Play like hand-drawn animation at about 12 fps: `OneShot` flipbook with `Lifetime` = frames / 12. Strong first frames, then break apart.
- Hard edges, no soft glow, no smooth alpha fade, no free rotation. Shapes vanish by breaking into smaller clusters. `FlipbookBlendFrames` off.
- Small cubes in palette colours work well as debris.

## UI
See the pixel section in `hud.md`. World and HUD share the palette and the light direction.

## Check
- Capture from the player camera, close up and far away, next to a character and an existing asset.
- Look for: blur, different pixel sizes (above all on big versions of small things), slanted or stretched pixels, colour bleeding at seams, noise, flat unshaded faces, flicker in the distance.
- Run `scripts/texture_check.py` with `--style pixel`, `scripts/blender_check.py` with `PIXELS_PER_STUD` set, and `scripts/roblox_audit.luau` with `STYLE = "pixel"`.
- If a texture is still weak, redraw it instead of adding detail.
- Done when it looks hand-made and belongs to the same game as everything else.

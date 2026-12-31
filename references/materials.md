# PBR materials

PBR means: a material describes what a surface **is**, and the light does the rest. Done right, it looks right by day, at night and in every room. Done wrong, no lighting can save it.

This file is about the values and maps. How to paint, model or bake them: `textures.md`. PBR is not a style: stylized games use the same rules with simpler shapes. In pixel style, keep the values and leave out normal maps and fine roughness.

Contents: 1 The five questions, 2 Values, 3 Maps, 4 Packing, 5 Special surfaces, 6 Large surfaces, 7 Stylized PBR, 8 Structure, 9 Per engine, 10 Check

## 1. The five questions
Answer them for every material before opening any tool.

1. **Metal or not?** There is nothing in between. Rust, paint, dirt and dust on metal are not metal.
2. **What colour without any light?** No shadows, no highlights in the colour map.
3. **How rough?** The most important map. It decides whether something feels wet, new, old, soft or cheap.
4. **What relief is too small for the mesh?**
5. **What happened to it?** Edges, feet, handles, rain, sun. That is where values change.

## 2. Values
Colour as 0-255, as in every colour picker.

- **Not metal: between 30 and 240**, better 50 to 230. Nothing in nature is pure black or pure white. Coal is about 55, fresh asphalt 55, worn asphalt 100, soil 115, grass 135, sand 170, concrete 195, fresh snow 235.
- **Metal: 180 to 255**, because it reflects 70% and more. The colour of metal is the colour of its reflection.
- Reflection of everything that is not metal: 4%. Leave the specular value at its default (0.5 in Unreal). Exceptions: water a little less, gems more.
- Saturation up to about 85%. Pure 255, 0, 0 cannot react to light any more.

| Material | Colour | Metal | Roughness |
|---|---|---|---|
| Gold | 255, 220, 157 | 1 | 0.15-0.35 |
| Silver | 250, 249, 245 | 1 | 0.1-0.3 |
| Copper | 251, 216, 184 | 1 | 0.2-0.45 |
| Brass | 244, 228, 173 | 1 | 0.2-0.4 |
| Iron, steel | 192, 189, 186 | 1 | 0.3-0.6 |
| Aluminium | 244, 245, 245 | 1 | 0.25-0.5 |
| Painted metal | free | **0** | 0.3-0.6 |
| Rust | 120, 65, 40 | **0** | 0.85-1 |
| Plastic, shiny / matt | free | 0 | 0.2-0.35 / 0.5-0.7 |
| Rubber | 45-60 | 0 | 0.8-0.95 |
| Wood, raw / varnished | 130-190 | 0 | 0.7-0.9 / 0.25-0.45 |
| Stone, concrete | 110-195 | 0 | 0.75-0.95 |
| Polished marble | 200-230 | 0 | 0.1-0.25 |
| Brick, clay | 130-170 | 0 | 0.8-0.95 |
| Cloth | free | 0 | 0.8-1 |
| Leather | 70-140 | 0 | 0.4-0.65 |
| Skin | 170-225 | 0 | 0.4-0.6 |
| Leaves | 70-140 | 0 | 0.5-0.75 |
| Glazed ceramic | free | 0 | 0.05-0.2 |
| Glass, water | nearly white / dark | 0 | 0-0.1 |
| **Anything wet** | 20-40% darker | same | 0.05-0.25 |

The bright gold and copper values are measured. For a colourful look take more saturation (gold around 255, 200, 90), but stay bright.

## 3. Maps

| Map | Colour space | What it does | Leave it out when |
|---|---|---|---|
| Base colour | sRGB | Colour of a surface, or of the reflection for metal | never |
| Normal | linear | Direction of small relief | the surface is flat |
| Roughness | linear | Blurs the reflection | it is the same everywhere, then use a number |
| Metalness | linear | 0 or 1 | nothing or everything is metal |
| Ambient occlusion | linear | Darkens ambient light in gaps | the engine calculates it and the object is small |
| Height | linear, 16 bit | Real relief by parallax or displacement (`hard-surface.md`, section 7), clean transitions between two materials | seen from far away |
| Emissive | sRGB | Own light. In HDR 2-10 times brighter than white, so that bloom catches it | |
| Opacity | linear | Cut out or half transparent | |
| Detail normal, detail colour | linear | Fine structure up close, repeats 5-20 times faster | nobody gets closer than 2 m |

- **Roughness carries the story.** Fingerprints, worn steps, puddles, polished edges. Vary it by 0.1-0.2 inside a material, and by at least 0.15 between neighbouring materials.
- The relief in normal, height, occlusion and roughness comes from the same source, otherwise light and dirt do not fit. `python scripts/pbr_maps.py make Name_Height.png --depth 0.02` derives normal, occlusion, edge and cavity masks from one height map. `--depth` is the real depth divided by the real width.
- Occlusion once only: in its map or in the colour, not both. Never darker than about 0.2.
- Photos and AI pictures contain light. Take it out before use: even brightness across the image, shadows lifted, highlights removed.
- Two normal maps are not mixed like colours. Use the blend function of the engine (whiteout or reoriented normal mapping).

## 4. Packing
Three grey maps fit into one image. It saves memory and texture lookups.

| Engine | Red | Green | Blue | Alpha |
|---|---|---|---|---|
| Unreal, Godot (`ORMMaterial3D`), glTF and three.js | Occlusion | Roughness | Metalness | free |
| Unity mask map (URP and HDRP) | Metalness | Occlusion | detail mask | **Smoothness** = 1 - roughness |
| Roblox | separate images, no occlusion slot | | | |

`python scripts/pbr_maps.py pack <folder> --engine unreal` writes the right files, turns the green of the normal map where needed, and paints occlusion into the colour for Roblox. Packed maps are always linear (sRGB off).

## 5. Special surfaces

| Surface | What sells it |
|---|---|
| **Clear coat** (car paint, varnish, candy) | Two highlights at once: a small sharp one on the lacquer, a wide soft one on the colour below. Details under this table |
| **Glass** | Reflection stronger at the edge than in the middle, slight tint, thickness visible at the rim. Fake it as opaque with a strong reflection where nobody looks through |
| **Water** | Depth colour (clear at the shore, dark in the middle), two normal maps moving in different directions, foam where it touches something, reflection |
| **Skin, wax, leaves, slime** | Light shines through: warm edge in the shadow, bright from behind. Details at the end of this section |
| **Cloth, velvet** | Bright edge at a flat angle (sheen) |
| **Hair, brushed metal, satin** | Highlight stretched **across** the strands or brush lines (anisotropy). Details at the end of this section |
| **Ice, crystal, gems** | Inner structure painted or as parallax, bright core, sharp edges, glow at the rim |
| **Lava, magic, screens** | Emissive map with real gradients: hottest spot nearly white, then colour, then dark crust |

Each special model costs extra. Use it for heroes, not for props.

**Clear coat and car paint**

| Paint | Colour layer | Lacquer | Extra |
|---|---|---|---|
| Solid | metal 0, roughness 0.4-0.5 | weight 1, roughness 0.02-0.05 | |
| Metallic | metal 0.6-0.9, roughness 0.35-0.45, bright colour | same | Flakes: tiny normals, each spot tilted 10-20 degrees at random, only visible up close |
| Candy | silver or gold, metal 1, roughness 0.3 | tinted in the strong colour | Darker and richer at the rim |
| Pearl | light colour, roughness 0.4 | same | Second hue at a flat angle: thin film or a mix by view angle |
| Matt | roughness 0.5-0.6 | none, or roughness 0.45 | |
| Old | faded, roughness 0.6 | roughness 0.15-0.3, missing at edges and on the roof | |

- **Paint shows its surroundings.** Without a bright sky, a dark ground and a clear horizon line in the reflection, even perfect values look like plastic. First the environment, then the paint.
- The reflection bends along the body, so the mesh decides: even curves, weighted normals, no dents. Test with a striped environment.
- Lacquer reflects 4% from the front and nearly everything at a flat angle. Very slight waves in its normal map (orange peel, strength 0.02-0.05) keep it from looking like a mirror.
- Flakes shimmer in the distance: fade them out after a few metres. Panel gaps, rubber, chrome and black plastic next to it make the paint look like paint.
- **Slots:** Unreal shading model Clear Coat, or a coat slab above the base in Substrate. Unity URP Complex Lit, HDRP Lit coat mask. Godot `clearcoat_enabled` (its `clearcoat_roughness` starts at 0.5, set 0.03). three.js `MeshPhysicalMaterial`: `clearcoat`, `clearcoatRoughness`, `clearcoatNormalMap`, `iridescence`. Blender Principled: Coat Weight, Roughness, IOR 1.5, Tint.
- **Roblox:** `SurfaceAppearance` gets `CoatWeight`, `CoatRoughness`, `CoatColor`, `CoatFlattenNormal` and `CoatDarkening`. Since 11 December 2026 as Early Access: such places cannot be published yet, and it only shows on strong computers. Look up whether that has changed. Until then: metalness 0.3-0.6 and roughness 0.15-0.25 in the maps, `EnvironmentSpecularScale` 1, a sky with a clear horizon, and light stripes painted softly along the upper edges.

**Stretched highlights (anisotropy)**

Fine parallel lines pull the reflection apart at right angles to them. A pot turned on a lathe has rings, so its highlight is a fan from the middle to the rim. Hair falls down, so its highlight is a band around the head.

| | Strength | Roughness |
|---|---|---|
| Brushed metal, lathe | 0.5-0.8 | 0.2-0.4 |
| Hair | 0.8-0.95 | 0.25-0.4 |
| Satin, silk | 0.3-0.5 | 0.3-0.5 |

- **Direction:** measured in Blender, Godot and three.js: without rotation the highlight runs along the horizontal of the texture (U). So lay the brush lines along V, or turn it by 90 degrees (Blender `Anisotropic Rotation` 0.25, three.js `anisotropyRotation = Math.PI / 2`, a flow map in Godot).
- It needs UVs and tangents that run cleanly. A flipped UV island turns the highlight there: turn the light and watch the seams.
- Not seen on rough (above 0.6) or mirror-smooth surfaces, on small things and without a bright, small light or a sky with contrast.
- Draw the lines into the roughness too, faintly. Highlight and lines belong together.
- **Slots:** Unreal inputs `Anisotropy` and `Tangent`. Unity HDRP Lit, material type Anisotropy. URP Lit has none. Godot `anisotropy_enabled`, `anisotropy`, `anisotropy_flowmap`. three.js `MeshPhysicalMaterial.anisotropy`, `anisotropyRotation`, `anisotropyMap`. Blender Principled `Anisotropic`, for round things a Tangent node set to Radial.
- **Roblox has none.** Fake: very fine lines in the normal map and streaks in the roughness map, both in the direction of the brushing. For hair a painted, wavy light band in the colour.

**Light that goes inside (subsurface scattering)**

Skin, wax, marble, milk, snow, jelly, fruit, leaves: light enters, spreads and comes out somewhere else. What you see: the border between light and shadow is soft and coloured, small dents fill up, thin parts glow when the light is behind them.

| | How far, red / green / blue | |
|---|---|---|
| Skin | 3.7 / 1.4 / 1.1 mm | red goes furthest, hence the warm border |
| Wax, soap | 5-10 mm | warm |
| Marble | 5-8 mm | nearly neutral |
| Jelly, slime | 1-3 cm | in its own colour, plus gloss |
| Leaves, paper, cloth | thin: light passes through | yellow-green from behind, no spreading needed |

- **The unit decides.** Real sizes on a character that is ten times too big or in the wrong unit: a wax doll or no effect at all. Set the scale until ear and fingers glow, but the nose does not.
- Test: light from behind. Ears, fingers, leaf edges glow, thick parts stay dark.
- Not for stone, wood, plastic, nor for anything in the distance.
- **Slots:** Unreal shading models Subsurface Profile (skin), Subsurface (wax), Two Sided Foliage (leaves). Unity HDRP diffusion profiles, material types Subsurface Scattering and Translucent. URP: own shader with soft light border. Godot `subsurf_scatter_enabled`, `subsurf_scatter_strength`, `subsurf_scatter_skin_mode`, `subsurf_scatter_transmittance_enabled` for thin parts, `backlight` for leaves. three.js `MeshSSSNodeMaterial` (`thicknessColorNode` and others) or `transmission` with `thickness` and `attenuationColor`. Blender `Subsurface Weight` 1, `Subsurface Scale` in metres (skin about 0.004 with radius 1 / 0.38 / 0.3).
- **Fake for Roblox, phones and stylized looks, often enough:** thin parts painted warmer and brighter (ears, fingers, nose tip, leaf edges), shadows of the skin towards red instead of grey, a soft warm `PointLight` or glow map inside wax, slime and crystals, a second, bigger, half transparent body around a dark core for jelly.

## 6. Large surfaces
A floor of 50 m with a 2 m texture shows 25 repeats. Build it in layers:

1. **Base texture** with one repeat every 2-4 m.
2. **The same or another one, 6-10 times larger**, as a gentle change of brightness and roughness. Kills the grid.
3. **A second material in patches** (moss, dirt, sand), blended by height, so it fills the gaps first and not like a soft brush:

```
a = height1 + (1 - mask);  b = height2 + mask;  m = max(a, b) - softness      // softness 0.05-0.2
w1 = max(a - m, 0);  w2 = max(b - m, 0);  result = (tex1 * w1 + tex2 * w2) / (w1 + w2)
```

4. **Wetness:** a mask lowers roughness to 0.1 and darkens the colour in hollows, flattens the normal map in puddles.
5. **Decals:** leaves, cracks, tracks, marks.

- The mask comes from vertex colours, a painted map, the slope (steep = rock, flat = grass) or the height above ground.
- **World-aligned (triplanar)** projection for rocks, cliffs, terrain and generated levels: no UVs, no stretching. Costs three times the lookups, so not on everything.

## 7. Stylized PBR
- Correct values, simplified shapes: few large forms in the normal map, no pores, no noise.
- Stronger colour, but inside the ranges of section 2. A gradient from dark at the bottom to light at the top is allowed, sun shadows are not.
- Roughness in clear steps. Three or four values for the whole game are a style.
- Edges lighter and a little smoother, gaps darker and rougher.
- Comic shading in steps works with the same maps: the light becomes two or three bands with a colour ramp, the shadow gets its own hue, metal and gloss stay visible as a clear shape.

## 8. Structure
- **One parent material per family** (opaque, cut-out, transparent, effect, terrain) with switches and parameters. Everything else is an instance. Never copy a graph for a new colour.
- Library first: 10-20 tested materials that all assets share. One test scene with a sphere, a cube and a character per material, in three lights.
- Names: `Object_Color`, `_Normal`, `_ORM`, `_Height`, `_Emissive`. The scripts find sets by these endings.
- Tint, dirt, wetness and wear as numbers per object, so ten crates need one material.

## 9. Per engine

**Roblox** - `SurfaceAppearance` or `MaterialVariant` with colour, normal, roughness, metalness and glow mask. Slightly rougher values than elsewhere. Metal needs `EnvironmentSpecularScale`. No own shaders, no occlusion slot, no blending by height: patches are separate parts, terrain or decals.

**Unreal** - New projects since 5.7 use Substrate, upgraded ones the old path until it is switched on. The rules here hold for both: a slab with the old inputs is the simple case. sRGB off and compression Masks for ORM, Normalmap for normals. Quality Switch for phones, no more than 3-4 textures there.

**Unity** - URP Lit: mask map into **both** Metallic and Occlusion. Smoothness source is the metallic alpha. sRGB off for it. Normal maps with texture type Normal map. Own looks with Shader Graph. Graphs and VFX graphs cannot be created reliably by script, so duplicate a prepared one and set its parameters, or write HLSL.

**Godot** - `ORMMaterial3D` for packed maps, `StandardMaterial3D` for separate ones. Triplanar, clear coat, rim, subsurface, height and detail are switches there. In own shaders, mark colour textures with `source_color`, normal maps with `hint_normal`.

**three.js** - `MeshStandardMaterial`, `MeshPhysicalMaterial` for clear coat, sheen, glass and anisotropy. `texture.colorSpace = SRGBColorSpace` for colour and emissive only. Occlusion needs `aoMap`, which can be the same ORM texture. Turn green with `normalScale.y = -1`.

## 10. Check
1. `python scripts/pbr_maps.py check <folder>`: colours outside the range, half metals, dark metal, equal roughness, double occlusion.
2. `texture_check.py` for sharpness, seams and normal direction.
3. In the engine, look at single channels: only colour (is there light painted in?), only roughness (can you tell the materials apart?), only normals (do bumps point outwards?). Godot: `godot_shot.gd --views albedo,light,normals`. Unreal and Unity have the same views in the viewport.
4. Turn the light once around the object. Every material must react differently.
5. Sun, shade, room at night. A material that only works in one of them has light painted in or wrong values.

Typical signs: everything looks like plastic (same roughness), metal looks grey or black (dark colour or nothing to mirror), surface sparkles from afar (roughness too low, no mipmaps), everything looks dusty (occlusion or roughness too strong).

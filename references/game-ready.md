# From the detailed model to the game model

A realistic model with every screw has a million triangles and more. In a game the same object gets a few thousand and looks nearly the same, because the detail moves into textures. This file is about that step: what stays shape, how to build the light version, how to bake, how to check.

Making the detailed model: `realistic-renders.md`, `hard-surface.md`. Clean meshes in general: `meshes.md`. Values of materials: `materials.md`. For stud, pixel and simple stylized models none of this is needed: build them light from the start (`blender-models.md`).

Contents: 1 Ask first, 2 The budget, 3 Shape or texture, 4 The light model, 5 UVs, 6 Bake, 7 What goes wrong, 8 Compare, 9 Into the engine, 10 Check

## 1. Ask first
**Picture or game?** One question at the start, if the request does not say it. "Make a realistic X in Blender" can be either, and the answer changes the plan:

- **Picture only:** no limit but the memory of the computer. Still, a smooth curved shape does not get better above one triangle per two pixels.
- **Game:** plan both versions from the beginning. Build with parameters (`segments`, `levels`, a switch for small parts), so that the same build file makes the light one.
- **Not said and nobody to ask:** make the picture, keep the parts separate and named, and offer the light version.

## 2. The budget
**It counts for the whole model, after all modifiers.** A limit per mesh, such as the 20,000 triangles of Roblox, is no goal: thirty parts with 19,000 each are half a million. Models with a limit "per mesh" on their mind walk into this trap.

| | Whole model, triangles |
|---|---|
| Small prop, seen from some metres | 300-1,500 |
| Middle prop, furniture | 1,500-5,000 |
| Held in the hand of the player, hero object | 5,000-15,000 |
| PC and console only, close to the camera | up to 40,000 |

- A closed mesh has about twice as many triangles as vertices. "2,000 vertices" are about 4,000 triangles.
- Subdivision multiplies by four with every level. A part that looks solid black in the wireframe view is wasting.
- Usual wasters: smooth curved parts with Subdivision on top (magazines, handles, cushions), round things with 128 sides, engraved text, threads, knurling.
- `blender_check.py` prints the sum and the greediest parts. Set `BUDGET`.

## 3. Shape or texture
The eye reads two things: the **outline** and the **way light runs over the surface**. Only the first one needs triangles.

| Stays shape | Goes into the texture |
|---|---|
| Everything that changes the outline from a normal view | Engravings, letters, logos, scratches |
| Holes one can look through, gaps with real depth | Flat screws, rivets, pins, panel lines |
| Parts that move, parts that cast a visible shadow | Rounded edges (as normals), knurling, fine ribs, seams |
| Anything higher than about 3 pixels in the closest view | Everything below that |

The closest view decides. An object in the hand of the player is about 1100 pixels long, so 3 pixels are 0.3% of its length. The same object on a table 5 m away: 2% of its length.

## 4. The light model
**Best: build it a second time** with your own build file. Same positions, fewer segments, no small parts. Edges run where they belong, and every triangle has a reason. Then `adopt(parts, light)` tells which detailed part belongs to which light one.

**Quick: `lighten()`** in `scripts/game_ready.py`. It removes everything flat, then thins out with **one tolerance for all parts**, so triangles collect where the outline needs them. Handles and rims get many, plates nearly none. It says how many pixels the outline is off.

```python
import sys; sys.path.insert(0, "<skill>/scripts")
from game_ready import *
parts = [body, knob, handle, screw1, screw2]
light = lighten(parts, budget=8000)                        # or your own light parts and adopt(parts, light)
unfold(light, size=1024, important={"Body": 1.4, "Feet": 0.5})
bake(parts, light, "out/radio", size=1024, over=1)         # quick look
compare(parts, light, "compare.png")
bake(parts, light, "out/radio", size=1024)                 # final: 4096, shrunk to 1024
save(light, "out/radio.fbx")
```

- Round things: 12-16 sides for finger-thick, 24-32 for what is held to the eye. In the outline one sees corners first at rims, handles and tubes.
- The light surface lies **on** the detailed one or slightly outside, never deep inside.
- Faces nobody can ever see go: insides, undersides of plates, ends of pins inside of other parts. Typically 5-15% of all triangles.
- Hard edges (above 50 degrees) are also borders in the UVs, everything else is shaded round.

## 5. UVs
- All parts share **one picture and one material**. That is one draw call.
- **Long pieces lie straight**, parallel to the border of the picture. A thin groove that runs slightly tilted over the pixels turns into a dashed line.
- What the player looks at gets 1.3-1.5 times the space, undersides half.
- Left and right the same? Then both may use the same place, but no letters there: they would be mirrored.
- 3-6 pixels between the pieces at 1024. The space is filled with the colour of the neighbours.
- Sharp enough? Pixels along the model should be about as many as it gets on the screen. 1024 is fine for props, an object in front of the camera wants 2048 or two materials.

## 6. Bake
Each point of the light model sends a ray to the detailed one and writes down what it hits: colour, roughness, metalness, and the direction of the surface (**normal map**). The last one does the magic: a flat face reflects light as if the groove were there.

- **Four times bigger, then shrunk.** Baked at 4096 and averaged to 1024. Lines thinner than a pixel become a soft line instead of a dotted one.
- **Part by part.** Otherwise the ray of the housing hits the lever in front of it, and the lever is printed on the housing.
- **Rays straight from the face.** Blender averages the directions at corners. Measured on a 2 m box: details near the edge move by 3 cm. `bake()` cuts the light mesh open at hard edges first, then nothing moves.
- Take the materials as values, never the finished light. No sun and no shadow in the colour.
- Bumps that get lost while shrinking make the surface rougher, or it glitters from afar. `bake()` does it.
- Export exactly the triangles you baked with.
- Normal maps: OpenGL for Roblox, Unity, Godot, three.js. `normal="directx"` for Unreal.

The clock: seconds to a few minutes with a graphics card, on a processor 5-15 minutes for the final size. Always look at `over=1` first.

## 7. What goes wrong

| You see | Reason | Repair |
|---|---|---|
| Dashed or dotted lines along grooves and edges | thinner than a pixel, or tilted in the UVs | bake 4 times bigger, `unfold()` for straight pieces, make the groove in the detailed model 1.5 times wider |
| Part of a neighbour printed on the surface | rays hit the wrong part | part by part, shorter rays |
| Dark or white line at hard edges | hard edge without a UV border | border there, or shade it round |
| Details slanted, letters leaning | averaged directions | straight rays, or one more edge loop near the border |
| Bent, wavy light on flat faces | other triangles or normals than in the bake | triangulate before baking, do not touch the mesh afterwards |
| Wood and leather look flat and plastic | pores and fine grain got lost | more pixels for these parts, or a repeating detail texture in the engine |
| Corners in the outline | too few sides at rims and handles | more there, less on flat parts |
| Everything black or empty in places | light surface too far away or inside | move it onto the detailed one |

## 8. Compare
**Same camera, same light, next to each other.** From memory both look fine. `compare()` renders both, writes the triangle counts into the picture, measures the difference and enlarges the three worst places with the name of the part.

Look for dashes, printed neighbours, corners. Then repair the worst place and compare again. Two or three rounds, the first one brings most. Also once from the distance of the game and once as close as the player gets.

## 9. Into the engine

| | |
|---|---|
| Roblox | One `MeshPart` with `SurfaceAppearance`: `ColorMap`, `NormalMap`, `RoughnessMap`, `MetalnessMap`. At most 20,000 triangles per mesh, 1024 is a good size. Metal needs a sky and `EnvironmentSpecularScale` |
| Unreal | `normal="directx"`, roughness and metalness into one image (`pbr_maps.py pack`), sRGB off for them. With Nanite the detailed model can stay heavier, textures are still needed |
| Unity | Mask map with smoothness (`pbr_maps.py pack --engine unity`), normal map marked as such |
| Godot, three.js | `save(light, "x.glb")` carries everything in one file |

Moving parts (lever, lid, wheel) stay separate meshes with their own pivot. Save them one by one, the picture is the same for all.

## 10. Check
1. The sum of all triangles after modifiers, against the budget.
2. `compare()`: worst place below about 3% difference, no dashes, no strangers on a surface.
3. Wireframe: dense at rims, empty on plates.
4. In the engine next to a character, in the real light, at the distance of the game.
5. Tell the user both numbers, before and after, and what is only in the texture now.

![A radio with 256,832 triangles above, the same one with 3,488 below, and the three places that differ most](../assets/game-ready-preview.jpg)

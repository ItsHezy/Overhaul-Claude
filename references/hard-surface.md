# Hard surface: machines, vehicles, weapons, tech, furniture

Everything that was built instead of grown. Work like a product designer who models: every part has a job, every edge catches light. Boxes with random lines on them are a failure.

General modelling, limits and export: `blender-models.md`. Clean meshes and normals: `meshes.md`. Paint and metal: `materials.md`.

Contents: 1 Order of work, 2 Shapes, 3 Edges, 4 Panel lines and details, 5 Tools in Blender, 6 Mesh or texture, 7 Relief from height maps, 8 Limits per engine, 9 Check

## 1. Order of work
1. **Say how it works.** What does it do, how does it open, where is the motor, where do hands go, how is it repaired? One sentence each. The details come from these answers.
2. **Silhouette from 3-6 big bodies.** Nothing else until it reads as a black shape.
3. **Big cuts:** bevelled corners, wheel arches, openings, handles.
4. **Wide bevels** on the big shape.
5. **Panel lines, vents, recesses,** where parts would be separate in reality.
6. **Small parts:** bolts, hinges, cables, lamps, labels. In groups.
7. **Fine bevels and normals,** then UVs, then paint.

Keep a copy after step 4. Everything later is quick to redo, the base is not.

## 2. Shapes
- **70 / 20 / 10:** big calm forms, middle forms that break them, small details. Details cover a tenth and sit in two or three places, not everywhere.
- Contrast: thick next to thin, round next to straight, long calm line next to a busy spot.
- One idea repeats: the same corner angle, the same radius, the same slot shape on the whole object and the whole set.
- Things carry weight: thick at the bottom, struts where force runs, gaps where things move.
- Not symmetrical in everything: hatch on one side, antenna on the other.
- Rarely exactly 90 degrees: slightly tapered sides (2-5 degrees) look designed, straight boxes look like placeholders.
- Stylized: fewer, thicker parts, details 1.5 to 2 times their real size, no gap thinner than the outline style of the game.

## 3. Edges
- No edge is sharp. Three widths are enough for one object: **wide** (2-4% of the size) on the outer form, **middle** (about 1%) on added parts, **fine** (0.3-0.5%) on cuts.
- A bevel must be seen: at the usual distance at least 2 pixels wide, a panel line at least 3. One pixel = `2 * distance * tan(view angle / 2) / screen height`. At 8 studs and 70 degrees that is 0.01 studs. `report()` calculates it.
- Wide bevels with 2-3 segments, fine ones with one. Weighted normals keep big faces flat, so a few triangles look like many (`meshes.md`, section 3).
- **Bevel before small cuts.** The shortest edge in a mesh limits all bevels that are made together. After fine cuts, wide ones no longer work.
- **Black splinters in the corners of cuts** come from bevels that run into each other, mostly where a cut goes into a round body or ends almost at the same height as another shape. Switching off Clamp Overlap makes them appear, switching it on makes all bevels vanish. `finish()` gives each edge the width it has room for and leaves only the tight places sharp. Better still: move the cut a little, so that its floor does not lie 0.1 mm beside another surface.
- Leftovers of cuts: flat triangles without thickness, tiny loose bits. Look from below and behind, or let `contacts()` and `blender_check.py` find them.

## 4. Panel lines and details
- A line separates two plates. It goes all the way round or ends at another line, a corner or a hatch. Lines that end somewhere are scratches.
- Width and depth about equal, dark at the bottom.
- They follow the shape: parallel to edges, around openings, across where a plate would be too big to press.
- Lines close together at joints, wide apart on big plates.
- Bolts where plates are held: at corners, evenly spaced, never next to a line without reason. Six at a round flange.
- Vents near heat, handles at hand height, lamps where one looks, warning marks where one gets hurt.

**Greebles** are small technical parts that make a machine look big and complicated. They work by contrast, so where they are **not** matters more:

- Only inside recesses, between plates, around engines and joints. One or two such places per object, a third of the place itself stays empty.
- **Three sizes,** about 1 to 0.3 to 0.1: one or two big blocks that lead, some middle ones, few tiny ones. One size everywhere is a city map, not a machine.
- Everything on one grid and in one direction, and connected: pipes from block to block, cables that end somewhere. Each part could have a name (pump, filter, fuse box).
- Equal height is flat. Depth differs as much as size, nothing sticks out over the frame.
- They tell the size: many tiny parts make a ship huge, few thick ones make a toy.
- **Leave them out** in stud, pixel and very simple styles, on small props, and wherever nobody comes closer than 20 m. There a trim sheet or a normal map does the same.
- Repeated kits are one mesh many times (`meshes.md`, section 6), not one giant mesh. Far away they are the first thing to go.

## 5. Tools in Blender
`scripts/hard_surface.py` works without clicking, also in background mode, and applies everything cleanly:

```python
from hard_surface import *
cut(body, cutter)                                            # subtract, fast solver for closed bodies
soften(body, 0.07)                                           # wide bevels on the big shape
panel_line(body, at=(0, 0, 0.5), axis="Z", width=0.035)      # groove all the way round, follows every bend
vent(body, at=(-0.9, -0.85, 1.3), facing="-Y", size=(0.8, 0.5), slats=5)
bolts(body, places, facing="-Y", size=0.045)                 # separate object
greebles(body, at=(0, -0.85, 1), facing="-Y", size=(1.2, 0.6), triangles=900, seed=3)     # recess with machinery, separate object
finish(body, 0.008)                                          # fine bevels, normals
report(body, distance=8)
```

By hand or in own scripts (Blender 4.5 to 5.3):
- Boolean solvers are `MANIFOLD` (fast and clean, only closed bodies), `EXACT` (everything) and `FLOAT` (formerly `FAST`).
- Auto Smooth is gone since 4.1. `bpy.ops.object.shade_smooth_by_angle(angle=...)`, or weighted normals after a bevel with `face_strength_mode = "FSTR_ALL"` and `use_face_influence = True`.
- Order of modifiers: mirror, boolean, bevel, weighted normals.
- After a boolean: remove doubled points, dissolve edges on flat faces, then bevel. Cutters go slightly beyond the body, never exactly flush with it.
- Round bodies get their final number of sides before anything is cut into them.

## 6. Mesh or texture

| Detail | As |
|---|---|
| Changes the outline, casts a shadow, moves | geometry |
| Visible from the usual distance, on a big face | geometry, or a normal map if the engine has many of them |
| Lines, bolts and labels that repeat in the set | trim sheet or decals (`textures.md`) |
| Scratches, dirt, wear at edges | colour and roughness |

- Wear on edges: in few places with a reason, never on all of them (`realistic-renders.md`, section 5).
- **Mid-poly** (bevels in the mesh, no baked normals) fits Roblox, web and stylized games: sharp at every distance, no extra texture, small file.
- **Baked** from a detailed model fits hero objects up close: `game-ready.md` has the whole way.

## 7. Relief from height maps
Displacement moves the surface itself, everything else only changes the shading:

| Method | Outline changes | Cost | Good for |
|---|---|---|---|
| Normal map | no | tiny | fine structure |
| Parallax (bump offset, occlusion mapping) | no | per pixel, 8-32 steps | bricks, cobbles, cracks seen from the front |
| Displacement with tessellation | yes | many triangles | ground, rock, snow with tracks on strong devices |
| **Baked into the mesh** | yes | normal mesh | everything else, and the only way in Roblox |

`relief(plane, "Bricks_Height.png", 0.08, triangles=4000)` subdivides, pushes and removes every triangle that is not needed.

- Height range as in reality: bricks 1-2 cm, cobbles 3-5, rock 5-20. Too much makes parallax swim and displacement tear.
- **16 bit,** or slopes turn into terraces. Grey 0.5 is the untouched surface, or things float above their neighbours or sink in.
- Move along smoothed normals. At hard edges with split normals the surface tears open.
- Where it is worth it: outline or contact with the ground is seen from the side (cobbles, tree roots, snow, rock). A wall seen from the front needs only parallax or a normal map.
- **Cracks:** the height must be the same on both sides of a UV seam. Seams into gaps, height 0.5 at the border, or world-aligned projection.
- Parallax ends flat at the outline. Hide it with real edge stones, corners and frames.
- Always together with the matching normal map, and fade it out: parallax to 15-20 m, tessellation to 20-50 m.
- Engines: Unreal has displacement for Nanite meshes and Landscape (`r.Nanite.AllowTessellation=1` and `r.Nanite.Tessellation=1` in the project, tessellation on in the material, fade by distance on. Check its state in your version), `BumpOffset` and `ParallaxOcclusionMapping` in the material. Unity HDRP has tessellation and parallax in the Lit shader, URP a simple parallax. Godot: `heightmap_enabled`, `heightmap_deep_parallax`, 8-32 layers, no tessellation. three.js: `displacementMap` moves only existing points, so the mesh must be fine. Roblox: none of it, bake it into the mesh.
- Blender for pictures: `material.displacement_method = "DISPLACEMENT"` (or `"BOTH"`), a Displacement node with height in metres and midlevel 0.5, and a fine mesh. Adaptive subdivision in Cycles is a switch on the Subdivision modifier in 5.x (`use_adaptive_subdivision`), in 4.5 on the object (`ob.cycles.use_adaptive_subdivision`).

## 8. Limits per engine
Roblox: 20,000 triangles per mesh, targets in `blender-models.md`. Split large machines by material and by moving part. Bolts and cables as their own mesh, so that they can be left out far away. Other engines: table in `meshes.md`, section 1.

## 9. Check
1. Black shape: what is it, which side is the front?
2. Shiny grey material, one light, turn it: every edge shows a line of light, big faces stay calm, no dents beside the cuts.
3. Picture at the usual game distance: which details disappeared? Make them bigger or delete them.
4. Every line and every part: what is it for? No answer, no line.
5. `report()` and `blender_check.py`: no open edges, no needle triangles, triangles in the budget.

# Meshes

What a good shape looks like is in `blender-models.md`, machines and other built things in `hard-surface.md`. This file is about the mesh behind it: how it catches light, how it runs, and how it fits together with others. A clean mesh with 800 triangles beats a dirty one with 20,000.

Contents: 1 Where triangles belong, 2 Clean surface, 3 Normals and bevels, 4 Modular kits, 5 Simpler versions, 6 Many objects, 7 Collision, 8 Hidden data, 9 Things that bend, 10 Leaves and grass, 11 Meshes from generators and scans, 12 Export, 13 Check

## 1. Where triangles belong
- **Silhouette first.** Triangles that do not change the outline, a bevel, a bend or a fold are wasted. A flat wall needs two.
- A round thing is round when you cannot see corners from the usual distance: 8-12 sides for small things, 16-24 for barrels and columns, 32-48 for what stands next to the camera.
- No triangle smaller than about 10 pixels on the screen. Smaller ones cost a lot, flicker and show nothing.
- Same density next to each other. A 5000-triangle mug on a 200-triangle table shows no plan.

Rules of thumb, triangles per object. Measure in the project, it depends on how many are in view:

| Object | Phone, Roblox | PC, console |
|---|---|---|
| Small prop | 50-500 | 300-2000 |
| Furniture, crate, tool | 300-1500 | 1000-8000 |
| Hero object | 2000-8000 | 10,000-60,000 |
| Character | 3000-10,000 | 20,000-80,000 |
| Building module | 50-800 | 300-5000 |
| Tree | 300-1500 | 2000-15,000 |

With Nanite (Unreal), solid scenery may be much denser. Then disk size and shadows are the limit. Cut-out leaves and glass still follow the old rules.

## 2. Clean surface
- No holes, doubled points, inner walls, faces inside other parts, faces turned the wrong way.
- Parts may stick into each other. Joining everything into one skin only pays off for things that bend, melt or are seen through.
- **Needle triangles** flicker and waste power. Turn the inner edges, close round caps with a grid or a ring instead of a fan.
- Faces with many corners are fine on flat parts, never where light curves or something bends.
- Nothing is infinitely thin: cloth, leaves and paper get thickness or a double-sided material on purpose.
- Two surfaces never lie in the same place. Leave at least 0.5 cm, more for things far away, or they flicker.
- Delete what nobody will ever see: undersides, backs against walls. Not in Roblox and other games where players build or fly.

## 3. Normals and bevels
This is what makes simple shapes look expensive.

- Real edges are never perfectly sharp. A bevel of 1-3% of the object's size catches a line of light and draws the shape. One or two segments are enough.
- **Bevel plus weighted normals:** big flat faces stay perfectly flat, the whole curve lies in the bevel. Looks like a high-detail model for a few more triangles. `scripts/mesh_finish.py` does it.
- Smooth everything without sharp edges, and light smears across flat faces. That is the most common mistake in generated models. `blender_check.py` finds it.
- Every hard edge of a mesh with a normal map is also a UV seam. Not every seam has to be a hard edge.
- Hard edges and seams double the points. A completely faceted look costs up to three times the points, which is fine for small things.
- Triangulate before baking and export the same triangles. Otherwise faces are split differently and the normal map gets crosses.
- Tangents: MikkTSpace everywhere (Blender, Unity, Godot, glTF, Unreal on import). If shading only looks wrong in the engine, look there first.

## 4. Modular kits
For buildings, dungeons, streets, plots.

- **Grid first:** wall width and height in one basic size that divides evenly (Unreal 400 cm wide, 300 high; Unity and Godot 4 m and 3 m; Roblox 12 and 12 studs or the size of the game). Stairs, doors and characters fit into it.
- Pivot at a corner or at the bottom centre, the same for the whole set. Modules snap without typing numbers.
- Start with 8-12 parts: wall, wall with window, wall with door, inner corner, outer corner, floor, ceiling, stairs, column, trim, roof, end piece. Build a complete house from grey blocks, only then make them beautiful.
- Edges that meet other modules stay on the grid and flat. Decoration ends before the edge or runs exactly through.
- **Hide the seams:** columns at corners, trims at floor and ceiling, beams between floors.
- Against repetition: 2-3 versions of the wall, props, light, dirt decals, changing tint. Not more modules.
- One material set for the kit, one trim sheet (`textures.md`), same texture sharpness on every part.

## 5. Simpler versions
- Each step has 40-50% of the triangles of the one before, and appears when nobody sees it. `mesh_finish.py` prints the distance from which the difference is smaller than a pixel.
- What must survive: silhouette, colour areas, size. What goes first: bevels, back sides, small parts, inner edges.
- Below about 1% of the screen height: hide it, or for trees and houses a flat picture (impostor).
- No visible jump: fade over a short distance.

| Engine | How |
|---|---|
| Roblox | Automatic. `RenderFidelity = Automatic`, `Precise` only for a few hero objects |
| Unreal | Nanite for solid scenery, otherwise LODs generated on import. HLOD for whole districts |
| Unity | Mesh LOD (since 6.2) by import setting, or files with `_LOD0`, `_LOD1` for an LOD Group |
| Godot | Automatic on import. `visibility_range` for hiding and for groups |
| three.js | `LOD` object with files from `mesh_finish.py` |

## 6. Many objects
- The number of **draw calls** often limits the frame, not triangles. Every different mesh, material and shadow light multiplies them.
- **Same mesh and same material, many times: instancing.** The graphics card gets the mesh once plus a list of places, turns, sizes and tints. Worth it from about 50 copies.

| Engine | How | What silently breaks it |
|---|---|---|
| Roblox | By itself, for parts with the same mesh **and** the same `SurfaceAppearance` or texture | **Every copy imported as its own mesh** (a scene from Blender brings a new `MeshId` per object): import once, duplicate in Studio. Own appearance per copy, decals, transparency. `roblox_audit.luau` finds equal meshes with different IDs |
| Unreal | Nanite does it. Otherwise instanced static meshes, foliage tool, PCG. Tint through custom data per instance | Own material instance per copy |
| Unity | GPU Resident Drawer: Forward+ or Deferred+, `BatchRendererGroup Variants` on Keep All, SRP Batcher on. In the Frame Debugger as "Hybrid Batch Group" | `MaterialPropertyBlock`, own shaders without support for it. Can cost more where the graphics card is the limit |
| Godot | `MultiMeshInstance3D`, `use_colors`, `use_custom_data` | One MultiMesh for the whole map: it is drawn whole or not at all |
| three.js | `InstancedMesh` with `setMatrixAt`, `setColorAt`. `BatchedMesh` for different shapes with one material | Forgotten `instanceMatrix.needsUpdate = true`, outdated bounds (`computeBoundingSphere()` after moving) |
| Blender | Linked data (Alt+D), Instance on Points | Realize Instances, Shift+D |

- **In squares of 30-60 m,** so that what is behind the camera drops out.
- 2-4 different meshes, turn at random, size and tint plus or minus 20%: nobody sees the copies.
- Tiny instances cast no shadow. Shadows draw everything a second time.
- Small static things that always appear together become one mesh. Large ones are split so that parts outside the view disappear: roughly 10-30 m per piece.
- Same material across a set matters more than the last triangle.

## 7. Collision
- Players never collide with the visible mesh. Boxes, capsules, or a hull with less than about 50 points.
- Collision is simpler and slightly smoother than the picture: no small steps, no gaps that catch a foot. Ramps instead of stairs under the visible stairs.
- Hollow things (arches, tables, rings) are made of several bodies. One hull closes them.
- Small decoration has none.
- `mesh_finish.py` builds a hull or box and names it for the engine: `UCX_...` for Unreal, `...-convcolonly` for Godot. In Roblox choose `CollisionFidelity` instead: `Box` or `Hull`, `PreciseConvexDecomposition` only where it is really needed.

## 8. Hidden data
- **Vertex colours** cost almost nothing: red for wear, green for moss or wind strength, blue for baked occlusion, alpha for a mask between two materials.
- **Second UV set:** without overlap for baked light. Engines can create it on import.
- **Pivot and random value per object:** different sway, tint and age for each instance of the same mesh.

## 9. Things that bend
- Joints need at least three rings: one before, one on and one behind the fold. Elbows and knees get more on the outside.
- Rings follow the muscles or folds. Triangles only where nothing bends.
- At most 4 bones per point, weights add up to 1. No single points stuck to a wrong bone: move every joint to its limit and look.
- Twisting forearms and thighs need an extra bone, or they pinch like a candy wrapper.
- Hidden skin under clothes is removed, otherwise it pokes through.
- Mouth, eyelids and brows need rings around them if the face moves.

## 10. Leaves and grass
- **Take the normals from a simple ball or dome** around the crown and copy them to the leaves (Blender: Data Transfer, custom normals). The crown then shades like one soft volume instead of a pile of cards. This is the biggest single improvement for trees and bushes.
- Grass normals point straight up like the ground below. Then meadow and ground have the same brightness.
- Leaf clusters instead of single leaves, cut close to the shape to avoid empty transparent area.
- Three brightness steps: inside dark, outside light, tips lightest, as vertex colour.
- Wind: trunk hardly, branches a little, leaf tips most, with an offset per position. Strength in the vertex colour. Formula and numbers: `nature.md`, section 4.
- Stylized: chunky solid shapes with few triangles are cheaper than cards and often look better.

## 11. Meshes from generators and scans
AI generators and scans give a shape, not a game mesh. Typical: hundreds of thousands of equal triangles, melted details, light baked into the colour, no straight edges, no order in the UVs.

1. Use it as a sketch: proportions, idea, silhouette. For simple shapes it is faster to build it clean by hand with bevels.
2. If it stays: scale and rotate it, remove loose bits, close holes, make it symmetrical if it should be.
3. New low mesh: remesh and simplify for rocks and organic things, by hand for everything with straight edges.
4. Clean UVs, then bake colour, normals and roughness from the original (`game_ready.py`, `game-ready.md`).
5. Remove light from the colour, set real roughness and metalness.
6. Check that it is allowed to be used, and that it does not copy a known character or product.

## 12. Export
- Format: glTF or GLB for Godot and web, FBX or GLB for Roblox, Unity and Unreal.
- Finished: modifiers applied, scale 1, rotation 0, pivot right, names clear, one material slot per material, triangulated.
- Only what is needed: no lights, cameras, helpers or hidden objects.
- Import one test cube of 1 m with an arrow on its front first. Size and direction are settled before the hundredth model.
- File sizes on the web: Meshopt or Draco, textures as KTX2 or WebP.

## 13. Check
1. `scripts/blender_check.py` (set `ENGINE`): holes, normals, needles, bent light, UVs, limits.
2. `scripts/mesh_finish.py`: finished copy with normals, pivot, simpler versions and collision. Look at the copies from the usual distance.
3. In Blender with a shiny grey material and one light: turn it. Highlights run cleanly, no dents, no crosses, no smeared faces.
4. In the engine: wireframe from the player camera. No dark clumps of lines far away. Godot: `godot_shot.gd --views wire,overdraw` also prints draw calls and triangles.
5. Black silhouette: still recognisable?

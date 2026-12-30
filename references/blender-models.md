# Blender models

**How to work in Blender** (one build file, numbers, one picture per round, ready-made functions for soft bodies, faces and lofts): `blender-workflow.md`. Read it first, it saves most of the calls.

Shading, simpler versions, collision and kits: `meshes.md`. Vehicles, weapons, machines and furniture: also `hard-surface.md`.

Use Blender. Work like a senior stylized game prop and creature artist. A few primitives stuck together is a failure, even if it is recognisable.

## Plan
- Study the references and the existing game assets. Match their proportions, bevel size, colours and detail level.
- Brief: silhouette in one sentence, real proportions as numbers, primary/secondary/tertiary shapes, 3-5 hex colours, triangle budget, which parts must move.

## Blockout
- Build only the big shapes and fix proportions first. Exaggerate: thicker, chunkier, clearer than real life.
- Render it as a flat black silhouette from the front, side and 3/4. If it isn't recognisable, fix it before adding detail.

## Build it properly
- Right technique for each shape: revolve a profile for cans, bottles and wheels; curves for tubes and straws; subdivision for smooth forms; sculpt or remesh, then clean up, for organic shapes; mirror for symmetry.
- Add taper, bend, bulge and slight asymmetry. Perfect straight boxes and cylinders look like AI.
- Bevel every visible edge: about 2-4% of the object's size, 2-3 segments, consistent across the model. Then smooth shading with weighted normals.
- Round shapes need enough sides: 24-32 for large ones, 12-16 for small ones.
- Parts connect believably with overlaps, seams, rims or brackets. Nothing floats, nothing z-fights.
- About 70% calm surface, 30% detail, with detail grouped at the focal point.
- Creatures: big head, large low-set eyes with a highlight, short limbs, clear expression, one memorable feature.

## Colour and material
- Clear light/dark difference between neighbouring parts. No single flat colour across the whole model.
- Subtle gradient (darker at the bottom), soft contact shadows and lighter edges, baked into the colour texture. Vary roughness between materials.
- Blender shader nodes do not transfer to a game engine, only images do. `textures.md` covers painting, UVs and baking, and `scripts/bake_textures.py` does the bake.

## Limits
These are the numbers for Roblox. Other engines: `engines.md`.
- Hard limit 20,000 triangles per mesh. Targets: small prop 300-1,500, medium 1,500-5,000, hero 5,000-15,000. Spend them on silhouette and bevels.
- Closed geometry with real thickness, normals facing out, no loose or duplicate vertices, quads where possible.
- One material per mesh, one UV set, UVs inside 0-1. About 50 texture pixels per stud, usually 256-1024 px. Normal maps in OpenGL format.
- Work at 1 Blender unit = 1 stud, so a Roblox character is about 5 units tall. Put a 5-unit block next to the model as a size reference.
- Apply rotation and scale. Origin at the base centre, or at the hinge for moving parts. Moving parts are separate objects with clear names.
- Decorative and small parts get `CollisionFidelity = Box`. Repeat the same mesh with the same texture instead of making near-copies; Roblox can then draw them together.

## Export and import
- GLB (one file with textures inside) or FBX. FBX settings: Path Mode Copy + Embed Textures, Apply Scalings = FBX Unit Scale, Add Leaf Bones off, Bake Animation off unless it is animated.
- Export copies or only the selected meshes, without cameras and lights. Uploads to Roblox are permanent, so check the file before sending it.
- If Studio offers its own import guide or skill, follow it for the technical steps.

The importer often changes things on the way in. Check each of these every time:
1. **Size.** Unit conversion differs by format and is often wrong. Measure the height in studs and compare it with the plan. If the whole import is off by one unit factor, correct it once with `Model:ScaleTo()` to the size it was modelled and textured for. To get a bigger or smaller version, never scale: the texture gets coarse or blurry with it (`textures.md`, section 2, and `pixel-3d-style.md`).
2. **Colour.** Plain material colours can get lost, which leaves default grey (`#a3a2a5`). Set `Color` from the plan again.
3. **Texture.** A colour texture may arrive in `MeshPart.TextureID` instead of a `SurfaceAppearance`, or not at all.
4. **Anchoring.** Imported parts can arrive unanchored and fall apart in the playtest.
5. **Direction.** Check with an asymmetric feature which side is the front.

## Work safely
Name every object clearly. Edit existing objects instead of rebuilding everything. Never clear the scene or delete objects you didn't make. Save a version before big changes (`K.save()`).

## Check
- After each stage `report()` and one `look()` from `scripts/blender_kit.py`: four views in one picture, in colour and grey. Before the export once more with top, back and `game30` for the real distance.
- Compare with the reference side by side and fix the biggest differences first.
- Run `scripts/blender_check.py` before exporting.
- After the import, take a screenshot in Studio next to a player character in the real lighting. Check size, textures, shading and collision.
- Done when it looks as good as the best asset already in the game.

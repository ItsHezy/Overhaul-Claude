# Maps and places

Work like a senior environment artist. A flat field with models scattered on it is a failure, even if every model is good. This file covers the whole place. Surfaces and shapes come from the style file, single models from `blender-models.md`, kits and instancing from `meshes.md`, light from `rendering.md`.

Sizes are in studs, next to a character of 5 studs. One stud is about 36 cm in other engines (`engines.md`).

Contents: 1 Plan, 2 Grey blocks, 3 First view, 4 Guiding the player, 5 Depth and rhythm, 6 Terrain, 7 Plants and scattering, 8 Set dressing, 9 Areas, colour and light, 10 Water and edges, 11 Performance, 12 Tools per engine, 13 Check

## 1. Plan
- Write down what the player does here, in which order, and where they look first. Every area gets one job.
- Make a flat top-down sketch: spawn, main places, paths, plots, borders.
- A path through the map is a curve of tension: quiet, build-up, highlight, rest. Not every place is loud.
- Loops instead of dead ends. From every main place at least two ways lead on.

## 2. Grey blocks
Build everything in plain grey blocks first and walk through it. Fix distances and sightlines now, it gets expensive later. Three brightness values are enough: ground, buildings, goals.

| Thing | Size in studs |
|---|---|
| Main path / side path | 16-24 / 8-12 |
| Door | at least 2 times the character's height, 1.5 for homes in a tight style |
| Ceiling inside | 12-16, the camera needs room behind the player |
| Step / ramp | up to 1 high / up to 30 degrees |
| Safe jump, across / up | test with the real character, use 70% of the maximum |
| Cover | 3 (crouch) or 6 (stand) |
| Between two points of interest | 5-10 seconds of walking. Normal speed is 16 studs per second |

Only when the grey version is fun and easy to read, replace blocks by art, one area completely first as the standard for all others.

## 3. First view
- The view from the spawn is the most important picture in the game. Within three seconds it shows where to go and what is fun here.
- Compose it like a poster: something close at the side as a frame, the main place in the middle distance, a skyline behind.
- One landmark is visible from almost everywhere and differs from the rest in height, shape and colour.

## 4. Guiding the player
- Paths, fences, light and rows of objects point at the next goal. Paths differ clearly from the ground in brightness.
- What players do most often is reached in under 10 seconds.
- Interactive things look different from decoration: brighter, on a pad or pedestal, with a clear front. One signal colour for the whole game, used for nothing else.
- Show the goal, hide it for a moment, show it again closer and bigger.
- Narrow, then wide: a gate or tunnel before a big place makes it feel bigger.

## 5. Depth and rhythm
- Three layers: foreground, playable area, background. Simple large shapes behind the border hide the empty horizon.
- Vary height with steps, platforms and hills. Even 1-2 studs help. A map on one level looks like a table.
- **Big, medium, small** in about 60, 30 and 10% of the area. Only medium things look like a toy box, only small ones like rubbish.
- Group decoration in clusters of three to five with calm space between them. Edges and corners get more, the middle of a path gets none.
- The place where an object meets the ground is never bare: a base, a kerb, grass, stones or a darker strip.

## 6. Terrain
Generated landscapes with erosion, paths and plants, and how they get into each engine: `nature.md`. These rules hold for all of them:

- Shape large forms first: where is the valley, where the ridge, where does water run? Then medium steps and slopes, bumps last.
- Real slopes are not even: steep at the top, flat at the foot, with rubble below cliffs. Paths cut into the hill and leave a bank.
- Material follows the form: steep is rock, flat is grass, hollows are damp, much-used places are bare earth. Transitions by height, not as a soft brush (section 6 in `materials.md`).
- Set cliffs and rocks as meshes into the terrain. Sink them by a third, turn them, let the layers all run in the same direction.
- Playable ground stays calm. No bumps where people run, fight or build.
- Stylized terrain: fewer, clearer steps and edges, large clean colour areas.

## 7. Plants and scattering
Nature follows reasons, chance does not. Scatter by rules:

1. **Where:** slope, height, distance to water and path, light and shade. A mask, not the whole area.
2. **Families:** one big tree, 3-5 small ones around it, bushes at the edge, flowers in the gap, stones between. Then nothing for a while.
3. **Density falls off** from the middle of a cluster outwards, and towards the path.
4. **Variation:** turn at random, size 80-120%, lean up to 5 degrees, slight tint per plant. 2-4 models per kind are enough. In pixel style keep the size within 10% and use 3-5 models of different height instead of scaling.
5. **Keep free:** paths plus 2 studs, doors, sightlines to landmarks, places where people fight.

- Smallest distance between trunks instead of pure chance, otherwise trees grow into each other.
- Big trees are placed by hand. They are architecture.
- Rows, grids and equal distances only where people planted them.

## 8. Set dressing
- Every place answers: who was here, what did they do, what happened last? An open crate, tools, one missing cup.
- Work from use: chairs stand crooked, things lie where hands reach, wear is where feet walk.
- Hero prop in the middle of attention, helpers around it, filler at the edge. One hero per view.
- Combine existing assets before building new ones: turned, half sunk, stacked, in another tint, scaled up to about 130% if they have no pixel texture and no studs. A rock at 3 times its size is a blurry rock, not a cliff: big things need their own model.
- Leave a third of every surface empty.

## 9. Areas, colour and light
- One main colour, one shape and one light mood per area, so players know where they are. The ground is calmer than everything standing on it.
- Keep the strongest contrast for goals, shops and rewards.
- Transitions between areas over 20-40 studs: first single plants and stones of the next one, then ground, then light and fog.
- If the lighting is yours to set, choose it before the details (`rendering.md`): sun from the side, tinted shadows, light fog towards the horizon. If it already exists, leave it alone.
- Dark is never empty: a lamp, a window or a glowing plant every 30-50 studs shows the way at night.

## 10. Water and edges
- Waves, water colour and floating things: `nature.md`, sections 5 to 7.
- Water needs a shore: a wet strip, foam, stones, reeds, and it gets darker towards the middle.
- Borders have a reason: cliff, fence, sea, dense forest, houses, fog. No invisible wall in open country.
- Beyond the border the world goes on in simple shapes, two layers deep, paler with distance.

## 11. Performance
- Big surfaces need a repeat that nobody notices: section 6 in `textures.md` and `materials.md`.
- Reuse the same meshes and textures. Small decoration: simple or no collision, no shadow for tiny and far objects.
- Large single meshes are hard to hide. Split long walls and big floors into pieces of 30-80 studs.
- **Block the view:** hills, buildings and bends every 100-200 studs hide what lies behind. Good for looks and speed.
- Hide small things early: stones at 100-150 studs, bushes at 200-300, trees become simple. Landmarks never.
- Dense places are not next to each other. Measure at the worst spot, not at the spawn.
- Keep moving parts and effects near the player.

## 12. Tools per engine

| | Terrain | Scattering | Large worlds | Hiding |
|---|---|---|---|---|
| Roblox | Terrain with `MaterialVariant`, or meshes. `terrain_gen.py` writes it | `plants.luau` from `terrain_gen.py`, or an own script with a fixed random seed in Edit mode | `StreamingEnabled`, `ModelStreamingMode` for important models. Players see at least 500 studs | automatic |
| Unreal | Landscape. Mesh Terrain is experimental | **PCG** with rules for slope and distance, foliage paint for corrections | World Partition, HLOD | automatic, Nanite |
| Unity | Terrain, or meshes | Terrain details, own script | Several scenes, loaded by distance | GPU Resident Drawer, baked occlusion |
| Godot | Meshes, `GridMap`, terrain add-ons | `MultiMeshInstance3D` filled by a tool script | Scenes loaded in the background | `OccluderInstance3D`, `visibility_range` |
| three.js | Meshes | `InstancedMesh` | Load GLB pieces by distance | View culling per piece |

Generated layouts: fixed random seed, so the same map comes back. Put the result into its own folder, so that it can be thrown away and made again without touching handmade things.

## 13. Check
- Capture the spawn view, each main place at eye level, one view from above and one towards the border.
- Shrink the spawn view to the size of a thumbnail: can you still see where to go? `scripts/frame_check.py --preview` makes this view, a grey one and a blurred one.
- Walk the whole map as a player: gaps, floating objects, flickering surfaces, places where you get stuck, views into nothing.
- View from above: do you see clusters and calm areas, or an even carpet?
- Roblox: `scripts/roblox_audit.luau`. Others: draw calls and frame time at the worst spot.
- Done when every view a normal player sees has a focus, and no corner looks forgotten.

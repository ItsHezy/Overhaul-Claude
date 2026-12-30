# Terrain, plants and water

Work like an environment artist who knows how nature is made: water shapes the land, land decides where plants grow, wind moves everything in the same direction. Rolling noise hills with evenly spread trees and a flat blue plane are a failure.

Planning a map, paths, first view: `maps.md`. Leaves, normals and simpler versions: `meshes.md`. Sky, haze and distance: `air.md`. Sizes are in studs, in brackets metres for other engines.

Contents: 1 Terrain from rules, 2 Terrain per engine, 3 Many plants, 4 Wind, 5 Waves, 6 What water looks like, 7 Water per engine, 8 Check

## 1. Terrain from rules
`python scripts/terrain_gen.py out/ --kind hills --size 1024 --height 120 --engine roblox --flat 512,512,70 --path 512,512 700,400 --plants 700`

It makes the whole chain below and a picture of the map. **Look at `terrain_preview.png` first**, change numbers, run again. A new `--seed` costs a second, a badly placed mountain costs the evening.

1. **Big shape first:** valley, ridge, coast. `--kind hills, mountains, island, canyon, plateau`. Noise on its own has no plan.
2. **Bent noise.** Shift the coordinates with a second slow noise before you read the first (about a fifth of the map). Straight noise looks like foam, bent noise like something that grew.
3. **Several sizes:** 5-7 layers, each twice as fine and half as strong. For ridges take `(1 - |noise|)^2`.
4. **Rain:** drops run downhill, take soil where they are fast and drop it where they are slow. That makes gullies, fans and flat valley floors, and it is the step everybody can see. Too much of it (`--erosion 2`) turns everything into ribs.
5. **Sliding:** nothing but bare rock stays steeper than about 60 degrees.
6. **Steps for stylized games:** `--steps 4` to `6`. Flat tops to play on, clear walls, soft lower edge.
7. **Room to play:** level places and paths are cut in after the rain, with a soft bank around them. Paths follow the height gently and cut through bumps.
8. **Material from the shape:** steep = rock, flat = grass, where water runs = bare earth, at the water = sand, high up = snow. The borders wobble a little.

Good values: walkable part above 50% for a game with much running, height about a tenth of the width for hills, a quarter for mountains. The script prints how much is walkable and whether it is connected.

**Looks cheap:** same bumps everywhere, one material on all slopes, no flat place, paths that go straight over hills, walls you slide down slowly.

## 2. Terrain per engine

| Engine | How | Good to know |
|---|---|---|
| Roblox | Run `terrain_1.luau`, `terrain_2.luau` ... in Edit mode. Lowest point at height 0, middle of the map at 0, 0 | Voxels of 4 studs: nothing finer than about 6 studs survives. Keep the ground at least 64 studs thick, thin layers can vanish while streaming. Own looks: `MaterialVariant`, and since October 2026 up to 62 own materials with `Workspace.ExpandedTerrain` and `Terrain:SetMaterialSlot` |
| Unreal | Landscape import of `height.png`, sizes 505, 1009, 2017, 4033. The script prints the scale | Layers by slope and height in the material. Mesh Terrain (since 5.8) is experimental |
| Unity | Terrain, import `height.raw`, sizes 257, 513, 1025, 2049 | `masks.png` as a start for the layers |
| Godot | `terrain.glb` in pieces, or a terrain add-on | `height.f32` for a `HeightMapShape3D` and for placing things |
| three.js | `terrain.glb`, vertex colours are inside | Read `height.f32` to put things on the ground |

- Cliffs, caves and overhangs are meshes set into the terrain (`maps.md`, section 6).
- Large ground needs the layers from `materials.md`, section 6, or every tile repeats visibly.
- Smooth terrain does not belong into a pixel or voxel game: round heights to the block size, one block type per step.

## 3. Many plants
`--plants 700` places families: a big tree, small ones around it, bushes at the edge, flowers in the gap, stones between, then a clearing. Nothing on paths, level places, steep slopes and in water. `plants.json` or `plants.luau` holds kind, place, turn, size, lean and tint. Clone your own 2-4 models per kind there.

**Instancing** draws the same mesh with the same material hundreds of times in one go:

| Engine | How |
|---|---|
| Roblox | Automatic for the same `MeshId` with the same texture and material. `Color` per part may differ. `CastShadow` off for grass and flowers, `CanCollide`, `CanQuery` and `CanTouch` off, folder per area for streaming |
| Unreal | Foliage tool or PCG with instanced meshes. Nanite Foliage and Dynamic Wind are new (5.7, 5.9), wind is an experimental plugin |
| Unity | GPU Resident Drawer (URP, Forward+), terrain details for grass, `Graphics.RenderMeshIndirect` for own systems |
| Godot | `MultiMeshInstance3D` per 30-60 m square, so that squares outside the view are skipped. `use_custom_data` for a random number per plant |
| three.js | `InstancedMesh`, one per kind and square |

- **Distances:** flowers and grass until 80-120 studs (30-40 m), bushes 250 (90 m), small trees 500 (180 m), then a simple version. Fade over the last 10-15% instead of popping.
- **Grass is not plants.** It is a surface: same colour and brightness as the ground below, normals straight up, blades of 1-2 studs in tufts of 3-7. Roblox: `Terrain.Decoration` with `GrassLength`, for own grass a few hundred tufts around the player.
- **Trees are lit like one ball** (`meshes.md`, section 10). Dark inside, light on top, 5-10% different tint per tree.
- Sink trunks a little into the ground, with a darker spot, roots or stones at the foot.
- Phones: half the density and distance before you touch the models.

## 4. Wind
One wind for the whole game: grass, trees, smoke, flags, waves and clouds move in the same direction. Three movements on top of each other, stronger at the top, different for every plant:

```
gust    = 0.5 + 0.5 * sin(dot(root, wind) * 0.06 - time * 0.9)              // a wave of wind that crosses the forest
sway    = (0.6 + 0.5 * sin(time * 1.3 + random * 6.28)) * gust * h * h      // whole plant, h = 0 at the ground, 1 at the top
branch  = sin(time * 2.4 + random * 6.28 + distance_from_trunk) * red       // vertex colour red: how far out on the branch
flutter = sin(time * 6 + random * 6.28 + dot(point, (1.7, 2.3, 1.1))) * green   // leaves only, very small
point  += wind * (sway * 0.35 + branch * 0.08) + normal * flutter * 0.05
```

- Calm day: tree tops move by 1-3% of their height. Everything moving at the same time and strength looks like seaweed.
- The gust is what people notice: a visible wave through grass and trees every 5-10 s.
- Players walking through push grass away: send their position to the shader, bend away within 2-3 studs.
- **Roblox** has no own shaders. `workspace.GlobalWind` moves terrain grass, clouds and particles with `WindAffectsDrag`, but no meshes. Near the player, turn treetops as separate parts by 1-2 degrees on the client, for at most 30-50 trees at a time (`RunService.PreRender`, random phase per tree). Everything further away stands still, nobody sees it.

## 5. Waves
A plane that moves up and down by a sine looks like a cloth. In real waves every point of water runs in a circle, which gives sharp crests and wide troughs. That is the Gerstner formula:

```
k = 2 pi / length      w = sqrt(gravity * k)      angle = k * dot(direction, rest) - w * time + phase
x += side * direction.x * cos(angle)    z += side * direction.z * cos(angle)    y += height * sin(angle)
```

`python scripts/waves.py out/ --length 40 --height 3 --engine godot` designs the set, checks it and writes a finished shader. `scripts/waves.luau` does the same in Roblox.

| Sea | Length | Height | Choppy | |
|---|---|---|---|---|
| Pond, pool | 6-10 | 0.1-0.2 | 0.3 | 3 waves are enough |
| Lake | 15-25 | 0.5-1 | 0.5 | |
| Open sea, friendly | 40-70 | 2-4 | 0.6 | |
| Storm | 90-150 | 8-14 | 0.9 | foam streaks, dark colour, spray |

(m or studs, the script knows both.)

- **Long waves are faster than short ones.** The script calculates the speeds. The same speed for all is the most common reason for fake water.
- 4-8 waves, each about 0.7 times the one before, in directions up to 50 degrees beside the wind. Two long ones that cross break up the straight rows.
- Height at most an eighth of the length, or it looks like jelly.
- **Sideways movement has a limit.** Above it the surface folds over itself and shows loops. The script measures it.
- Small waves belong into the normals, not into the mesh. Mesh cells: a sixth of the shortest wave that should have a real shape.
- All waves repeat together after 120 s. Pass the time modulo 120, or it starts to jerk after an hour.
- **Waves end at the shore.** Lower their height with the depth (`height * clamp(depth / (length / 2))`), or they cut through the beach.

**Floating things:** ask for the height at their place with `height_at` / `sea:height`. The surface also moves sideways, so reading the formula at x, z directly is wrong; the functions search for the right point. Sample 3-4 points of a boat, take the mean for the height and the differences for the tilt, follow softly (big ships slowly, small boats quickly). Physics boats: push up at each point by how deep it is under water, plus strong damping.

## 6. What water looks like
1. **Colour by depth:** clear at the shore, turquoise, then dark. `1 - exp(-depth * 2 / visible_depth)`. The biggest effect of all.
2. **Reflection by angle:** at your feet you look in, far away it is a mirror of the sky. So the sky decides what the sea looks like.
3. **Foam** where water touches something (thin, with a wobbling edge), on squeezed crests, behind boats. Never evenly.
4. **Small ripples:** two normal maps in different sizes that drift in different directions.
5. **Bent view** of the ground below, less than you think. Do not bend things that stand in front of the water.
6. **Sun glitter** in one stripe towards the sun, roughness 0.05-0.1.
7. **Traces:** wet dark strip on sand and stones, rings under rain, splashes when something falls in.

- Stylized: two or three flat colour bands by depth, foam as clear white shapes, no fine ripples.
- Pixel style: move the pattern in whole pixels at 6-8 frames per second. Real waves only in steps of one pixel.
- Rivers: the pattern flows along the bed, faster in narrow places, foam behind stones. Waterfalls: three layers of stretched streaks at different speeds, mist at the foot.
- Calm water with a mirror: `rendering.md`, section 4.

## 7. Water per engine

| Engine | Take | Good to know |
|---|---|---|
| Roblox | Lakes and swimming: terrain water with `WaterWaveSize`, `WaterWaveSpeed`, `WaterColor`, `WaterTransparency`, `WaterReflectance`. Waves that really move: `waves.luau`, an `EditableMesh` on the client | Terrain waves are only paint, a boat cannot follow them. The mesh: 48 cells at 30 updates per second is a good start, 32 on phones. It needs the Mesh and Image APIs switched on. No own shaders: depth colour through a second, darker plane below or a painted sea floor, foam as decals and particles |
| Unreal | Water plugin, or `waves.hlsl` in a Custom node | Look up its state in your version first |
| Unity | HDRP: water system. URP: `waves.hlsl` in a Custom Function node | |
| Godot | `water.gdshader` and `waves.gd` | Tested in 4.8. Set `foam_texture` and `ripples` to seamless noise |
| three.js | `water.js` | Tested in r188. `Water` and `WaterMesh` for flat mirrors, `Water2` for WebGL is gone |

## 8. Check
1. `terrain_preview.png` from above: a clear main shape, calm and busy places, one connected walkable area.
2. Walk from the spawn to every goal. No place where you slide, no step you cannot see.
3. Ten seconds of video with wind: do two neighbouring trees move the same way? Then the random value is missing.
4. Walk backwards from plants: no ring where they appear, no jump between versions.
5. Water: a ball on the surface stays half in the water, also on crests. The horizon shows no pattern of rows. The shore has foam and a wet strip.
6. Draw calls at the densest place: instancing works when many plants cost few calls.

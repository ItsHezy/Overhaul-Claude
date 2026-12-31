# Breaking things

Crates, walls, glass, vases, ice, rocks, boss armour. Good destruction answers three questions in a tenth of a second: what was it made of, where was it hit, how hard? A box that disappears, or falls apart into equal cubes, answers none.

Dust, sparks, freeze and shake: `vfx.md`. Sound: `sound.md`. Building and cutting in Blender: `blender-workflow.md`, `hard-surface.md`.

Contents: 1 How it works, 2 Every material breaks differently, 3 Make the pieces, 4 The moment of the hit, 5 Per engine, 6 Limits, 7 Pixel, stud and voxel, 8 Check

## 1. How it works
Nobody breaks the visible object. It is **swapped** for prepared pieces that together look exactly the same, in the frame of the hit, hidden by flash and dust.

The pieces come from a **Voronoi pattern:** scatter points in the body, and give every spot of the material to its nearest point. This makes closed, convex pieces that fit together without gaps. Where the points are dense, the pieces are small.

- **Prepared** (made in Blender) is the standard: full control, no cost at the hit, works everywhere.
- **At run time** only where the place of the hit really matters and the object is big, for example walls to shoot through.
- Nothing at all for small stuff: a plate the size of a hand is 4 pieces and a particle burst.

## 2. Every material breaks differently
Equal pieces are the most common mistake. Points close together at the hit, wide apart elsewhere, sizes differ by at least 1 to 5.

| | Pattern | Pieces | Inside | Flight | Dust and sound |
|---|---|---|---|---|---|
| **Stone, brick** | lumps, rough break | 10-25 | lighter and rougher than outside | short, heavy, falls | much grey dust, low thud, rattle after it |
| **Wood** | long splinters along the grain, 1 to 6 | 8-16 | pale, fibres | spins, bounces | few chips, dry crack |
| **Glass** | cracks run away from the hit, rings across | 15-30, thin | bright edge, tinted | bursts, then rains | no dust, sparkle, high ring |
| **Ceramic** | curved shells, clean edges | 8-18 | white or raw clay | jumps apart | little dust, bright clink |
| **Ice, crystal** | big sharp blocks and small splinters | 10-20 | brighter than outside, glows | slides | cold mist, crack and tinkle |
| **Metal** | does not shatter: bends, tears at seams | 3-6 panels | bare edge | heavy, clanging | sparks |
| **Magic, enemies** | any of these, pieces dissolve upwards | 10-20 | glowing core colour | floats, then goes | light instead of dust |

The colour of the break is what sells it. A fresh break is lighter, cleaner and rougher than the old surface.

## 3. Make the pieces
In Blender, `scripts/fracture.py`:

```python
from fracture import *
pieces = fracture(crate, "wood", hit=(0, -0.5, 0.8), count=14)      # stone, wood, glass, ceramic, ice
report(crate, pieces)          # volume together, biggest and smallest, holes, triangles
explode(pieces, 0.3)           # look at it from outside and inside, then explode(pieces, 0)
save(pieces, "crate_broken.fbx")
```

- The object must be closed. Hollow things need real walls with a thickness: a crate from one solid block breaks like a stone.
- Objects from several parts (planks and frame) are taken apart first: boards come loose at the nails, then two or three of them splinter.
- The inside faces have their own material. Give them a colour or a texture, never leave them as they are.
- Two or three patterns per object that appears often, plus a random turn by 90 or 180 degrees where the shape allows it.
- Pieces carry the number `wave` (0, 1, 2) for objects that lose parts with every hit: cracks as a decal, then a corner, then the rest.

## 4. The moment of the hit

| Time | What |
|---|---|
| 0 | Swap. Flash or dust exactly at the place, sound, freeze of 0.04-0.1 s, small shake |
| 0-0.1 s | Pieces near the hit fly fast, away from it and along the blow. Far ones hardly move |
| 0.1-1 s | Gravity. Dust slows down, small bits by particles, not by bodies |
| 1-3 s | Rolls out, last clicks and rattles |
| 3-10 s | Pieces shrink, sink or fade, one after the other. Never all at once |

- Speed falls with the distance from the hit: `speed = push / (1 + (distance / reach)^2)`, each piece 30% more or less.
- Direction = away from the hit + direction of the blow + a little upwards. Without the blow it looks like a bomb.
- Twice as strong in the first moment, then braked by heavier gravity: this feels better than real physics.
- Leave something behind: a stump, a frame with shards, a mark on the ground. It tells the player what was here.
- Loot appears after the pieces, not between them.

## 5. Per engine
**Roblox.** `scripts/fracture.luau`, a ModuleScript on the player's side. The server decides that something breaks and tells everybody:

```lua
local Break = require(script.Parent.Break)
Break.shatter(crate, ReplicatedStorage.CrateBroken, { hit = p, force = direction * 45, on = playDust })
```

It swaps, throws, reuses the pieces, anchors what lies still, and keeps a limit (`Break.limit`, 60, for phones 30). Pieces: `Hull` collision, no `Touched`, a collision group that ignores characters.
Cutting at run time: `GeometryService:GenerateFragmentSites` and `FragmentAsync` give Voronoi pieces of a part or a closed mesh. State December 2026: a Studio beta, so not for a live game yet. It takes time, so call it before the hit (`Break.prepare`), and never with a tiny `SiteSpacing`.

| Engine | How |
|---|---|
| Unreal | Chaos: Geometry Collection from the mesh in Fracture mode, clusters for breaking in steps, damage threshold per level. Fields for the push. Or the prepared pieces as Rigid Bodies in Niagara |
| Unity | Nothing built in. Prefab with the pieces as Rigidbodies with convex colliders, switched off. At the hit: swap, `AddExplosionForce` plus the direction of the blow |
| Godot | Nothing built in. Scene with `RigidBody3D` per piece, `freeze` until the hit, `apply_impulse` at the place. Collision shapes come from the import with `-convcolonly` or as convex shapes |
| three.js | GLB with pieces and a physics library (Rapier), or without physics: throw them by formula and let them bounce once. Nobody notices for 1 second |

## 6. Limits
- Moving pieces at the same time: 30 on phones, 60-100 elsewhere. The oldest heap makes room.
- A piece has 50-300 triangles. The rough inside is the first thing to simplify.
- Physics for the biggest 10-20, particles for the rest.
- Pieces are made once and reused. Creating 20 bodies at the moment of the hit is the stutter everybody knows.
- After 10 seconds nothing moves any more: anchored, asleep or gone.
- Never block the way: no collision with players, or gone quickly.

## 7. Pixel, stud and voxel
- **Voxel, pixel:** breaks into cubes and small groups of cubes of the same grid. No diagonal cuts.
- **Stud:** comes apart into the bricks it was built from. Bricks stay whole.
- **Smooth stylized:** fewer, bigger, slightly rounded pieces, 5-10, with a clear light inside colour.

## 8. Check
1. Picture directly before and after the swap: identical, except for the cracks. No jump, no other colour.
2. Slow motion at 0.15: where was it hit? You can tell from the pieces alone.
3. A piece from close up: inside its own material, no hole.
4. Break ten at once on the weakest device, watch the frame time.
5. Wait 10 seconds: number of moving bodies is 0.

![A wall, a pane, a beam and a vase in pieces](../assets/break-preview.jpg)

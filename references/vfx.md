# VFX

Work like a senior stylized game VFX artist. Default-looking particles are a failure, even if the code works.

Movement of characters, objects and the camera, and the full sequence of a rare pull: `animation.md`.

## Quick start
1. `python scripts/vfx_textures.py out/` draws a matching set: glow, star, ring, streak, shard, rays, crack, trail, noise, and flipbooks for slash, smoke, impact and dissolving. `--look hard` for stud games, `--look pixel` for pixel games. Look at `_preview.png`.
2. Upload them (ask the user, uploads are permanent).
3. `scripts/vfx_kit.luau` as a ModuleScript: `Kit.make("impact", { colour = ..., textures = ... })` builds a layered template (`impact`, `slash`, `charge`, `reveal`, `land`, `pickup`, `aura`). `Kit.play` runs effects, freeze, flash, light and camera on one timeline.
4. Now make it yours: change shapes, counts and timing until it fits this game and this moment. The template is the base, not the result.

## Plan each effect
- **One thing leads.** The primary shape is the brightest, sharpest and most solid. Everything else is darker, softer or smaller. If all layers are equally loud, it is noise.
- One main shape, 1 dominant colour + 1 accent + 1 near-white core, a total duration, and an importance: small, medium or hero.
- List the layers with start time, duration and job. Small effects: 2-3 layers. Hero effects: 5-8.

## Timing
- Three phases: anticipation (0.1-0.3s, energy pulls in), impact (peaks within the first 25% of the effect), dissipation (slow, uneven fade).
- Offset layers by 0.02-0.1s so they don't all start together.
- No linear motion. Sizes burst out fast, then settle (e.g. 20% at t=0, 80% at t=0.12, 100% at t=1).
- Use `Emit()` bursts for events. Only ambient effects loop.

## Common jobs
- **Impact or reward:** the full three phases. One big shape carries it; everything else supports it.
- **Hit in a fight:** the animation is already the wind-up, so start at full strength in the frame of the contact: star or burst, white flash on the victim, freeze of 0.04-0.14 s, streaks in the direction of the force, small debris, dust. Heavy hits get longer freeze and bigger shapes, not more particles.
- **Slash:** starts when the blade gets fast. A crescent in the plane of the swing (flipbook or mesh, thick in the middle, thin at the ends), full size after 2-3 frames, then torn into streaks from the tail. A thin bright edge outside, darker inside. The impact is a separate effect at the target.
- **Build-up:** particles pull inward, a ring shrinks, a point gets brighter. Then a short pause before the burst.
- **Rare pull:** build-up, silence, burst, hero light. Beats and times per rarity are in section 7 of `animation.md`.
- **Footstep, landing:** flat dust to the sides, never a ball. Size follows the speed of the fall.
- **Aura or ambience:** 2-3 quiet layers with a low `Rate`, slow movement and soft fade in and out. It frames the object and never hides it. Switch it off when the player is far away. Many auras in view at once look messy and cost a lot, so keep strong ones for rare items.
- **Trail or projectile:** one `Trail` or `Beam` for the path, a few particles left behind, a small burst at the start and the end.
- **Something breaks:** swap for prepared pieces, throw them along the blow, dust and sound in the same frame. All of it in `destruction.md`.
- **Fast movement without motion blur** (Roblox, Godot, pixel style, phones). Draw the speed, by object:
  - Trail along the edge of the blade or behind the feet, 0.1-0.2 s long, thin at the end.
  - **Smear:** for 1-2 frames a stretched version of the thing along its path, up to 1.5 times as long, thinner across. A separate mesh or the slash mesh, shown and hidden.
  - 2-3 copies of the figure behind a dash, one colour, 60%, 35%, 15% visible, gone after 0.15 s.
  - Speed lines past the camera, stretched particles (`VelocityParallel`).
  - Wheels and rotors: above 8 turns per second a disc with a blurred texture instead of the spokes.
- **Transformation or reveal:** the object shakes and swells, the brightest moment covers the swap for 2-4 frames, the new object appears slightly too big and settles, then the leftovers fall away. The swap itself is never visible.

## With animation
- Fire effects from animation marks (`Kit.on(track, { Hit = ... })`), never from a guessed delay. Two frames too late already feels weak.
- Attach trails and slash effects to the weapon or hand. Impacts and dust stay in the world.
- Every impact, pickup and reveal needs its sound on the same mark. `sound.md` says which one.
- `Kit.play(steps, { speed = 0.15 })` shows the whole effect in slow motion.

## Layers to choose from
Flash core (1-3 frames), main shape, shockwave ring or ground mark, velocity streaks, chunky debris or droplets with gravity, soft puffs, a few late sparkles, short PointLight pulse, small camera shake for hero moments.

Mix ParticleEmitters, Beams, Trails and animated meshes (rings, swirls, crescents, splashes). Hero effects need at least one mesh or beam, because camera-facing particles alone look flat.

## Textures (the biggest quality factor)
- Never use the default sparkle or smoke textures. Make custom ones in white or greyscale with clean alpha and tint them with `Color`. Transparent pixels hold the same colour as the shape, or a dark rim appears (`scripts/texture_check.py --bleed` repairs it).
- Shapes are bold and look hand-painted, mixing hard and soft edges. No photo noise.
- Smoke, steam, clouds and explosions with real light and depth: `scripts/volume_flipbook.py`, background in `air.md`, section 6.
- Use flipbooks for smoke, splashes, fire and energy: 4x4 or 8x8 on a 1024x1024 sheet, padding between frames, `OneShot` mode for bursts. Framerate tops out at 30 fps, and `OneShot` ignores it and stretches the frames over the particle's lifetime.
- Let shapes erode and break apart instead of only fading.
- `FlipbookBlendFrames` is on by default and cross-fades the frames. Good for soft smoke, wrong for crisp cartoon or pixel frames: turn it off there.
- New in December 2026 as a Studio beta: `AlphaErosion` dissolves a texture along its own alpha, `Detail...` adds a second scrolling texture, `Warp...` distorts it. Check whether they are released before you use them in a live game. The fallback is a flipbook.
- Particles inside the interface: `ParticleEmitter2D`, released in December 2026.

## Particle settings
- `Drag` on nearly every burst (fast start, soft stop), `Acceleration` for weight.
- Random ranges for `Lifetime`, `Speed`, `Rotation`, `RotSpeed`.
- `Size` and `Transparency` are curves with 3+ keypoints. An impact may start instantly, but nothing vanishes from one frame to the next: it fades, shrinks or breaks apart.
- Colour shifts over life: bright core > saturated main colour > darker, hue-shifted end.
- `Squash` for stretch on impact. `VelocityParallel` for streaks, `VelocityPerpendicular` for rings. `ZOffset` to order layers.
- Additive light washes out on bright maps: keep `LightEmission` around 0-0.3 for the body and use high values only for the core. Give the body a darker, saturated edge so it reads against grass and sky.
- `Sphere` and `Cylinder` emitter shapes need a part as parent, not an Attachment.
- Flat ring of dust: `EmissionDirection = Front`, `SpreadAngle = (0, 360)`. Ring lying on the ground: `VelocityPerpendicular` with a tiny upward speed.

## Particle systems in depth
**Choose the kind of particle by its job.** Flat cards for smoke, glow and magic. Small meshes for debris, leaves, coins, ice. Ribbons for trails and lightning. Decals for what stays on the ground. A shader on a mesh for shields, slashes and tornados, because hundreds of particles never form a clean surface.

**One effect is several emitters in a chain:** flash, sparks, smoke, embers. Each has one job and its own start. Sparks that leave a thin trail and die in a small puff on the ground (sub-emitters, collision events) tell more than twice as many sparks.

| Job | Amount | Speed, brake | Life | Size |
|---|---|---|---|---|
| Hit sparks | 10-25 at once | 25-60 studs/s, brake 3-6, gravity | 0.15-0.4 s | thin, stretched along the flight |
| Debris | 5-12 meshes | 15-35, full gravity, spin | 0.6-1.2 | three sizes |
| Smoke puff | 4-10 | 6-15, brake 4-6, then rises | 1-2.5 | grows to 2-3 times |
| Embers, dust | 5-15 per second | 1-3, swirls | 2-4 | tiny, blinking |
| Magic, pickup | 12-30 | outwards, then curved to the player | 0.4-0.9 | shrinks at the end |
| Rain | near the camera only | 60-90, straight | short | long thin streaks, splashes as a second emitter |

- **Swirl** instead of straight flight: a noise that turns particles without pushing them together (curl noise), strength about the speed of the particles, size of the swirls about the size of the effect. Roblox has none: `WindAffectsDrag`, rotation, several emitters in different directions, or a flipbook that swirls inside.
- **Curves:** appear in the first 5-10% of the life, change in the middle, fade in the last 30%. Sizes and brightness differ by at least a factor of two between particles.
- **Sorting:** dark smoke first, light and glow on top. Glow is added to the picture and needs no sorting. Smoke that jumps in front of and behind itself needs fewer, bigger cards.
- **Soft where it touches:** fade cards that cut into the ground (depth fade, soft particles). Roblox has no such switch: `ZOffset`, and lift the emitter by half a particle.
- **Counting cost:** not particles but covered pixels. Ten smoke cards over half the screen cost more than a thousand sparks. Overdraw below 3-4 layers on average, 2 on phones.
- **Distance:** half the amount from the middle distance on, only the main shape far away, nothing behind the camera. Fixed bounds, or effects disappear when their centre leaves the picture.
- **Light from particles:** one short light for the whole effect, not one per spark.

| Engine | Notes |
|---|---|
| Roblox | `ParticleEmitter` runs on the player's device, amount falls with the quality level. `ShapeInOut`, `ShapePartial`, `Squash` curve, `FlipbookStartRandom`, `TimeScale`, `VelocityInheritance` and `LocalTransparencyModifier` are often overlooked. Mesh debris: own parts from a pool, moved on the client. No collisions, no sub-emitters: calculate where it lands with one ray and fire the second effect there |
| Unreal | Niagara. Lightweight emitters for many simple effects, GPU for thousands with collision against the depth, data channels when many small hits share one system. Effect type with limits per platform |
| Unity | VFX Graph for thousands (needs compute shaders), Particle System for phones and for anything that talks to physics. Sub-emitters and Noise module are built in |
| Godot | `GPUParticles3D` with `sub_emitter`, attractors, collision nodes, `turbulence_enabled`, trails. `Trail3D` for a moving object since 4.8. `amount_ratio` for quality levels, `fixed_fps` is 30 by default: 60 for fast sparks |
| three.js | Instanced quads, moved in a TSL compute shader (WebGPU) or by formula from start value and time in the vertex shader. The second one needs no memory of the last frame and runs everywhere |

## Readability
One clear focal point. Big, medium and small shapes, not everything the same size. Strongest contrast at the centre, quieter outside. It must read in greyscale and at real gameplay distance, and never hide the player or UI.

**Safety:** never more than three flashes per second, no large flickering areas, and no flashing in saturated red. One flash per event is enough. With `GuiService.ReducedMotionEnabled` leave out shake and zoom and soften flashes.

## Performance
- Play effects on the client; the server only triggers them. Reuse or clean up every instance, and do not remove an emitter before its last particle is gone.
- Particles alive at once: about 15-30 small, 40-80 medium, under 200 hero.
- One emitter reaches 400 particles per second on desktop but only 100 on mobile, so never rely on a high `Rate`.
- Many large overlapping transparent particles are the most expensive thing you can do.

## Check
- Add one speed value that slows the whole effect so you can capture it.
- Capture anticipation, impact, mid-fade and end, from the player camera and close up, over the brightest and the darkest place it can appear.
- Test at the lowest and highest graphics quality. Low quality thins out particles, so the main shape must survive without them.
- Run `scripts/texture_check.py --particle` on the images (`--particle 4` for a 4x4 flipbook) and `scripts/roblox_audit.luau` in Studio.
- Done when shape, timing, colour and fade all hold up in the captures.

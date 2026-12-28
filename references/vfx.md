# Roblox VFX

Work like a senior stylized game VFX artist. Default-looking particles are a failure, even if the code works.

## Plan each effect
- One main shape, 1 dominant colour + 1 accent + 1 near-white core, a total duration, and an importance: small, medium or hero.
- List the layers with start time, duration and job. Small effects: 2-3 layers. Hero effects: 5-8.

## Timing
- Three phases: anticipation (0.1-0.3s, energy pulls in), impact (peaks within the first 25% of the effect), dissipation (slow, uneven fade).
- Offset layers by 0.02-0.1s so they don't all start together.
- No linear motion. Sizes burst out fast, then settle (e.g. 20% at t=0, 80% at t=0.12, 100% at t=1).
- Use `Emit()` bursts for events. Only ambient effects loop.

## Common jobs
- **Impact or reward:** the full three phases. One big shape carries it; everything else supports it.
- **Aura or ambience:** 2-3 quiet layers with a low `Rate`, slow movement and soft fade in and out. It frames the object and never hides it. Switch it off when the player is far away. Many auras in view at once look messy and cost a lot, so keep strong ones for rare items.
- **Trail or projectile:** one `Trail` or `Beam` for the path, a few particles left behind, a small burst at the start and the end.
- **Transformation or reveal:** the object shakes and swells, the brightest moment covers the swap for 2-4 frames, the new object appears slightly too big and settles, then the leftovers fall away. The swap itself is never visible.

## Layers to choose from
Flash core (1-3 frames), main shape, shockwave ring or ground mark, velocity streaks, chunky debris or droplets with gravity, soft puffs, a few late sparkles, short PointLight pulse, small camera shake for hero moments.

Mix ParticleEmitters, Beams, Trails and animated meshes (rings, swirls, crescents, splashes). Hero effects need at least one mesh or beam, because camera-facing particles alone look flat.

## Textures (the biggest quality factor)
- Never use the default sparkle or smoke textures. Make custom ones in white or greyscale with clean alpha and tint them with `Color`. Transparent pixels hold the same colour as the shape, or a dark rim appears (`scripts/texture_check.py --bleed` repairs it).
- Shapes are bold and look hand-painted, mixing hard and soft edges. No photo noise.
- Use flipbooks for smoke, splashes, fire and energy: 4x4 or 8x8 on a 1024x1024 sheet, padding between frames, `OneShot` mode for bursts. Framerate tops out at 30 fps, and `OneShot` ignores it and stretches the frames over the particle's lifetime.
- Let shapes erode and break apart instead of only fading.

## Particle settings
- `Drag` on nearly every burst (fast start, soft stop), `Acceleration` for weight.
- Random ranges for `Lifetime`, `Speed`, `Rotation`, `RotSpeed`.
- `Size` and `Transparency` are curves with 3+ keypoints. An impact may start instantly, but nothing vanishes from one frame to the next: it fades, shrinks or breaks apart.
- Colour shifts over life: bright core > saturated main colour > darker, hue-shifted end.
- `Squash` for stretch on impact. `VelocityParallel` for streaks, `VelocityPerpendicular` for rings. `ZOffset` to order layers.
- Additive light washes out on bright maps: keep `LightEmission` around 0-0.3 for the body and use high values only for the core. Give the body a darker, saturated edge so it reads against grass and sky.
- `Sphere` and `Cylinder` emitter shapes need a part as parent, not an Attachment.

## Readability
One clear focal point. Big, medium and small shapes, not everything the same size. Strongest contrast at the centre, quieter outside. It must read in greyscale and at real gameplay distance, and never hide the player or UI.

## Performance
- Play effects on the client; the server only triggers them. Reuse or clean up every instance, and do not remove an emitter before its last particle is gone.
- Particles alive at once: about 15-30 small, 40-80 medium, under 200 hero.
- One emitter reaches 400 particles per second on desktop but only 100 on mobile, so never rely on a high `Rate`.
- Many large overlapping transparent particles are the most expensive thing you can do.

## Check
- Add one speed value that slows the whole effect so you can capture it.
- Capture anticipation, impact, mid-fade and end, from the player camera and close up, over the brightest and the darkest place it can appear.
- Test at the lowest and highest graphics quality. Low quality thins out particles, so the main shape must survive without them.
- Run `scripts/roblox_audit.luau`.
- Done when shape, timing, colour and fade all hold up in the captures.

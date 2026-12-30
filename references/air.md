# Air: sky, haze, clouds and smoke

Air is what makes a scene feel big. Work like a painter: every step into the distance is paler and closer to the colour of the horizon. A grey fog over everything, white puffs with hard cuts and a sky that has nothing to do with the light are failures.

Light, exposure and fog in general: `rendering.md`. Particle timing and layers: `vfx.md`.

Contents: 1 Why the sky is blue, 2 Times of day, 3 Distance, 4 Haze and shafts of light, 5 Clouds, 6 Smoke, 7 Per engine, 8 Check

## 1. Why the sky is blue
Tiny air molecules scatter blue light almost six times as much as red (Rayleigh). Dust and water drops scatter all colours, mostly forwards (Mie). From this follows everything you need:

- Overhead you look through little air: deep blue. At the horizon through a lot: pale, nearly white.
- Low sun: its light has lost the blue on the long way. The sun turns orange, the sky around it warm, the opposite side violet.
- Bright glow around the sun = dust. More dust: whiter sky, bigger glow, softer shadows.
- **Shadows are lit by the sky**, so they carry its colour. Blue sky with grey shadows is wrong.

For calculated skies, per metre at sea level: Rayleigh 5.8 / 13.6 / 33.1 x 10^-6 for red, green, blue, thinning out by half every 5.5 km (scale height 8 km). Mie 4 x 10^-6, scale height 1.2 km, forward factor 0.8. Ozone 0.65 / 1.9 / 0.085 x 10^-6 keeps the zenith blue at dusk. The common method stores this in small tables (Hillaire 2020): transmittance 256x64, sky 192x108, distance 32x32x32.

## 2. Times of day
Start values for colourful games. Sky, sun, ambient and haze always change together. Interpolate between these, never only the brightness.

| | Sun height | Zenith | Horizon | Sunlight | Shadows, ambient | Haze |
|---|---|---|---|---|---|---|
| Morning | 12 | `#4a7fc4` | `#ffd9b0` | `#ffd9a8` | `#8fa3cc` | much, low over the ground |
| Noon | 50 | `#1f6fd6` | `#bfe3f7` | `#fff4dc` | `#8fb4e0` | little |
| Golden hour | 10 | `#3f6fb5` | `#ffc27a` | `#ffb35c` | `#7d86b8` | medium, glow towards the sun |
| Sunset | 2 | `#2c3f7d` | `#ff7a4a` | `#ff7a3c` | `#5c5a94` | medium, violet opposite the sun |
| Night | moon 35 | `#0b1638` | `#2a3f6e` | `#9db8ff`, weak | `#24345e` | little, blue |
| Overcast | - | `#8fa0b3` | `#c3ccd4` | none, soft light from above | `#9aa8b5` | grey-blue |

- Night is blue and readable, not black. Contrast comes from lamps.
- The sky picture, the sun direction and the reflections must show the same moment.
- Moving day and night: slow, 10-20 minutes per day. Change the shadow direction in small steps when nobody looks, or fade it. Rebuild sky reflections every few seconds, not every frame.

## 3. Distance
Three rules that give depth without cost:

1. Colour moves towards the **horizon colour in that direction**: warm towards the sun, cool on the other side.
2. **Contrast falls first in the dark parts.** Far shadows turn blue-grey while far lights stay bright.
3. The place where the game happens stays clear. Haze starts behind it: 100-200 studs (40-70 m), at the far mountains 60-80%.

`amount = 1 - exp(-density * max(distance - start, 0))`. Thicker near the ground: multiply by `exp(-height / 15 m)`. Two or three flat rows of hills behind each other, each paler, are enough for "endless".

## 4. Haze and shafts of light
- Shafts exist only where light comes through a gap: window, leaves, clouds, a broken roof. Dark around them, sun roughly in front of the camera or beside it, never behind.
- Volumetric fog is a place, not a setting: forest, cave, church, stage. Density outside 0.002-0.01 per metre, inside 0.02-0.05. Above that everything turns to milk.
- Forward factor (anisotropy) 0.2-0.4 for general haze, 0.6-0.8 for glowing shafts towards the sun.
- **Black must stay dark.** Compare the picture with and without: the darkest parts near the camera may get at most a little brighter.
- Give the shaft something that moves: slow dust specks, 20-40 small particles, or a noise that drifts through.
- Cheap version, works everywhere: a cone or a few crossed cards with a gradient (bright at the opening, zero at the end, soft at the sides), additive, 5-12% visible, no shadow. Fade it out when the camera gets close or looks along it.

## 5. Clouds
- A cloud has a flat dark base, round towers, a bright rim towards the sun and frayed edges. Big shapes first.
- Clouds in groups with free sky between them, bigger overhead, flatter and denser towards the horizon.
- `python scripts/volume_flipbook.py cloud.png --kind cloud --look painted` draws 16 different ones as images, for cards in the sky or a sky texture.
- Stylized 3D clouds: 5-9 stretched balls with a cut-off base, white with a coloured lower side, unlit or with much ambient light, no hard shadow on themselves, slow drift. In stud and pixel games built from blocks.
- Fly-through clouds are real volumes: 32-64 steps through a 3D noise, 6 steps towards the sun, start every ray at a random offset and smooth over several frames. Only for strong devices.

## 6. Smoke
Smoke is lit. That separates it from a grey blob: bright on the side of the light, dark inside and below, thin edges let light through.

`python scripts/volume_flipbook.py smoke.png --kind puff` renders a real volume into frames, `--kind steam` loops, `--kind explosion` starts as fire. `--sixway` writes the two maps that let Unity and Unreal light it from any side at run time.

- **Few big puffs, not many small ones.** 6-12 particles with a flipbook look better than 100 soft dots, and cost a tenth.
- Timing: fast out, strongly braked, then slow rise and drift with the wind. It gets bigger, thinner and lighter, and tears into pieces instead of fading evenly.
- Every particle starts at a random frame or turn, half of them mirrored. Turn slowly, 5-15 degrees per second.
- Fade in over the first 10% of the life. Soft edges where it touches the ground (soft particles), or lift it.
- Colour: never pure grey. Wood smoke blue-white, burning oil brown-black with orange from below, magic in the colour of the spell with a dark core.
- Loops: steam and chimneys at 12-16 frames per second, large and slow. Small smoke moves fast, big smoke slowly. That tells the size.
- Smoke over the whole screen is the most expensive picture there is. When the player walks in, fade the close particles and use a coloured fog instead.

**Own volume shader, in short:** `through = exp(-density * step * thickness)` per step. Light at a point = sun x phase x `exp(-smoke between here and the sun)` plus sky light. Phase = mix of strong forward (0.8) and weak backward (-0.3) scattering, that gives the bright rim against the sun.

## 7. Per engine

| | Sky and distance | Shafts, volumetric fog | Clouds and smoke |
|---|---|---|---|
| **Roblox** | `Sky` plus `Atmosphere`: `Density` 0.25-0.4, `Offset` 0-0.25, `Color` = horizon, `Decay` = side away from the sun, `Haze` 0-2.5, `Glare` 0-1 (`Glare` needs `Haze`, `Decay` needs both). `StartDistance` (since December 2026) keeps the near area clear: 100-250 | No volumetric light. `SunRaysEffect` 0.05-0.15 for the sun, shafts as `Beam` or mesh cards with `LightEmission` | `Clouds` under `Terrain`: `Cover` 0.4-0.6, `Density` 0.3-0.7. Smoke as a flipbook in a `ParticleEmitter`, `WindAffectsDrag` for the drift. `Detail`, `Warp` and `AlphaErosion` are only a Studio beta (state December 2026) |
| **Unreal** | Sky Atmosphere, Sky Light with real time capture, Exponential Height Fog | Volumetric Fog in the height fog, per light `Volumetric Scattering Intensity`. Multiple scattering in the fog is experimental since 5.8 | Volumetric Clouds for the sky, Niagara with six-way maps, Niagara Fluids and sparse volumes only for hero shots |
| **Unity** | HDRP: Physically Based Sky. URP: gradient or procedural sky, plus fog | HDRP: volumetric fog and local volumes. URP: cards, or a renderer feature | VFX Graph with six-way lighting in both, Particle System with flipbooks for phones |
| **Godot** | `ProceduralSkyMaterial` for clean stylized colours, `PhysicalSkyMaterial` (`rayleigh_coefficient` 2, `mie_coefficient` 0.005, `turbidity` 2-10) looks pale with AgX. `fog_aerial_perspective` 0.3-0.8 takes the haze colour from the sky | `volumetric_fog_density` is 0.05 by default, far too thick outside: 0.003-0.015. `volumetric_fog_length` 64, `anisotropy` 0.2. `FogVolume` for one place. Forward+ only | `FogVolume` with a shader, or flipbooks in `GPUParticles3D` |
| **three.js** | `SkyMesh` (WebGPU, has clouds: `cloudCoverage`) or `Sky`: `turbidity` 2-10, `rayleigh` 1-3 | `GodraysNode`, or cards | `Raymarching` helper in `three/addons/tsl/utils`, or flipbooks |

On phones: distance haze and cards only. Volumetric fog, volume clouds and full-screen smoke go first.

## 8. Check
1. Squint, or look at the small view of `frame_check.py --preview`: can you tell front, middle and back apart by brightness alone?
2. Pick the colour of the sky at the horizon and of the most distant hill. Nearly the same? Then it is right.
3. Haze off and on: does the place where people play keep its dark parts?
4. Look towards the sun and away from it. The two pictures differ in colour.
5. Smoke next to a lamp and over a bright and a dark ground. No cut edges, no visible square, no repeating frame.
6. Overdraw view in the thickest smoke: on average below 4 layers.

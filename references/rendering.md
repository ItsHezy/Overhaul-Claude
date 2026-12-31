# Light and picture

Work like a lighting artist. The same models look like a school project or like a finished game, depending only on light, bounce light, exposure, colour handling and smoothing. Engine defaults are made to work everywhere, not to look good.

Surfaces: `materials.md`. Sky, haze, clouds: `air.md`. Light in a cutscene: section 7 in `cutscenes.md`. Interface: never affected by any of this, draw it after the effects.

Contents: 1 Order of work, 2 Direct light, 3 Global illumination, 4 Reflections, 5 Shadows and occlusion, 6 Fog and air, 7 Exposure and tone mapping, 8 Post-processing, 9 Anti-aliasing, 10 Styles, 11 Quality levels, 12 Settings per engine, 13 Check

**Before changing anything:** `python scripts/render_audit.py <project>` (Roblox: `scripts/light_audit.luau`) lists what is set now. Lighting changes the whole game. If the user only asked for one object or effect, leave it alone and mention what you found.

## 1. Order of work
Each step is judged with all later ones switched off. The order matters, because every step hides mistakes of the one before.

1. **Materials** correct (`pbr_maps.py check`). Wrong colours cannot be lit.
2. **Tone mapping and exposure** fixed first, because they change how every light looks.
3. **Sun or main light:** direction, colour, strength.
4. **Sky and ambient:** the colour of the shadows.
5. **Bounce light**, then **reflections**, then **occlusion**.
6. **Lamps** for places that matter.
7. **Fog.**
8. **Bloom, grading**, rest. If the picture is not good before this step, go back.
9. **Smoothing, quality levels, measuring.**

## 2. Direct light
- The sun comes from the side: 30-50 degrees high and 30-60 degrees beside the usual view. Every shape gets a light face, a dark face and a shadow. From behind the camera or straight above, everything is flat.
- **Warm light, cool shadows**, or the reverse. Sun slightly yellow, sky blue. Never both the same grey.
- Lit areas are about 2 to 4 times as bright as shadows. Below that it looks flat, above that details vanish.
- One main light. A second sun or strong fill from all sides destroys form.
- Lamps mark what matters: doors, shops, rewards, paths. Small range, warm, with a visible source. A light without a lamp looks wrong.
- Lights that only fill cast no shadows. Shadow-casting lamps are expensive, 1-4 in view on phones, more on PC only after measuring.
- Interiors: the light comes from windows and lamps. Do not raise the ambient light until everything is visible, add a source instead.

## 3. Global illumination
Light that bounces: the red wall tints the floor, the area under a roof is soft instead of black. This is the biggest difference between "engine" and "world".

**Choose by the level, not by taste:**

| Situation | Method |
|---|---|
| Level never changes, must run on phones | **Baked** light maps plus light probes for moving things. Best looking per millisecond |
| Player builds, day and night, doors, generated levels, strong devices | **Dynamic** GI |
| Same, but weak devices | Sky light with different colours above and below, plus a few fill lights without shadows where bounce would be |
| Small gaps and contact | Occlusion on top. It does not replace GI |

- Fake it well: a weak large light without shadows in the colour of the sunny floor, pointing up at the ceiling, and one in the colour of a big wall. Two or three of them carry a room.
- Thin walls leak light. Walls at least 20-30 cm thick, floors closed, no gaps between modules.
- Dynamic GI needs a moment after a cut or a teleport. Hide it behind a fade.
- Strong colours bounce strongly. If the whole room turns orange, take the saturation out of the wall, not out of the light.
- Baked maps need a second UV set without overlap, 10-40 light map pixels per metre, and denoising.

| | Methods | Good to know |
|---|---|---|
| Roblox | None to switch on. `EnvironmentDiffuseScale` near 1 takes light from the sky, `OutdoorAmbient` and `Ambient` colour the shadows | Fake bounce with `SurfaceLight` or `PointLight` without shadows |
| Unreal | **Lumen**. High targets 60 fps on current consoles, Epic 30. **Lumen Lite** (Medium, since 5.8) for weak PCs and handhelds. Low has no Lumen | Baked light still works for phones. `r.GenerateMeshDistanceFields` or hardware ray tracing must be on |
| Unity (URP) | Baked light maps with **Adaptive Probe Volumes**. Since 6.7: **Surface Cache GI**, dynamic | Surface Cache needs compute shaders, replaces the baked indirect light on opaque surfaces, treats cut-out leaves as solid, and gives no reflections |
| Godot | `LightmapGI` (every renderer, up to 16 bounces), `VoxelGI` (rooms, moving lights), `SDFGI` (large open levels, automatic), `SSIL` as an extra | The last three need Forward+. `SDFGI` with `use_occlusion` leaks less |
| three.js | Environment map always. `LightProbeGrid` bakes probes in the browser, `SSGINode` and VXGI for strong devices | The new ones only work with `WebGPURenderer` |

## 4. Reflections
- Metal, water and polished things show their surroundings. With nothing to show they turn black or plastic.
- Every room and every distinct place gets its own reflection probe, placed at eye height in the middle, with the box fitted to the walls.
- Screen-space reflections only know what is on the screen. Good for wet floors and water as an extra on top of probes.
- **Real mirrors (planar reflections)** draw the scene a second time from below the surface: floor in a palace, calm lake, bathroom mirror. One in view at most.
  - The camera is mirrored at the plane, and everything behind the plane is cut away. Without that cut, things below the floor appear in the mirror.
  - Half the resolution is enough, a quarter for rough floors. Leave out small things, grass, particles and far shadows.
  - Blur it by roughness, and mix it by angle: weak when you look down, strong when you look flat. A floor that mirrors everything equally looks like glass.
  - Water bends it with its ripples. Real waves (`nature.md`) have no plane any more: use probes and screen-space reflections there.
  - Roblox has no mirrors. Cheapest good fake for a fixed place: a copy of the room, flipped, below a floor with `Transparency` 0.15-0.3, without collisions and shadows, moving characters left out. A `ViewportFrame` on a `SurfaceGui` works for a small wall mirror, with cloned figures only.
  - Unreal: the Planar Reflection actor is skipped while Lumen does the reflections, so make the floor smooth and use Lumen. Unity: HDRP Planar Reflection Probe, in URP a second camera with a mirrored matrix or the new screen-space reflections. Godot: no ready node, a `SubViewport` with a mirrored camera, or `ReflectionProbe` plus SSR. three.js: `Reflector` (WebGL), `reflector()` from TSL with `resolutionScale`, `Water` and `WaterMesh`.
- A detailed sky or environment picture matters more than its resolution: a bright side, a dark side, a horizon.

## 5. Shadows and occlusion
- Sharp near the contact, softer further away. Give the sun a size instead of blurring everything.
- Limit the shadow distance: 40-80 m in most games. The same resolution spread over 300 m turns into blocks.
- **Floating objects:** contact shadows, a little occlusion, or a soft dark decal below. Every object touches the ground visibly.
- Stripes on lit surfaces: raise the bias a little. Shadow detached from the object: lower it.
- **Cascades** share the distance out over 2-4 shadow maps, the near one fine, the far ones coarse. `python scripts/shadow_calc.py --distance 60 --engine unity` finds the best split for your distance and prints the values for the engine.
  - What counts: how many screen pixels one shadow pixel covers. 1-3 looks sharp, above 6 you see steps and crawling edges. Double the distance and it gets twice as coarse everywhere.
  - Unity and Godot cut **one** map into tiles. 2048 with four cascades is 1024 each, so 4096 is no luxury there.
  - First make the distance shorter, then add a cascade, then enlarge the map. Phones: one or two cascades, 25-40 m.
  - Visible border between two cascades: switch on blending (costs a little) and use the same softness.
  - **Crawling edges** while the camera moves: the shadow map has to move in whole shadow pixels and keep its size when the camera turns. Engines do that by themselves as long as the distance and the sun do not change every frame. Move the sun in small steps.
  - Fade the shadow out over the last 10-20% of the distance. Beyond it, baked occlusion and dark spots under trees and houses carry on.
  - Normal bias about 1-2 shadow pixels. Thin walls that let light through get thickness or a hidden shadow box.
  - Unreal has Virtual Shadow Maps instead: no splits to set, but every moving or swaying thing costs. Keep wind out of the shadows of far trees. Roblox shows no cascade settings: `CastShadow` off for small and far decoration, `ShadowSoftness`, a sun that is not too flat, no single parts of several hundred studs.
- Occlusion radius about a tenth to a quarter of a character's height, strength so that you miss it when it is off but do not see it when it is on. Dark outlines around everything are too much.
- It affects ambient light only. If sunny places get dirty, it is applied wrongly.

## 6. Fog and air
`air.md` covers sky, times of day, haze, clouds and smoke in full. The short version:

- Distance fog in the colour of the horizon separates foreground, middle and background. It starts behind the playable area.
- Slightly bluer and brighter with distance. The silhouette of the landmark stays readable.
- Volumetric light for one place: a window, a forest, a treasure room. Everywhere it costs a lot and turns milky.

## 7. Exposure and tone mapping
Light in the game has no upper limit, the screen has. The tone mapper decides what happens to everything bright, and it changes all colours.

Measured with eight strong colours in Godot 4.8 and three.js r188. Colour kept at normal brightness and at four times the light, and how far the hue turns there:

| Tone mapper | Colour, normal | Colour, 4x light | Hue turns by | Character |
|---|---|---|---|---|
| None, Linear | 100% | 77% | 23 degrees | Exact, but bright red turns orange and blue turns cyan |
| Neutral (three.js) | 103% | 67% | 5 | **Keeps colours best.** First choice for colourful games |
| AgX | 57-67% | 38-40% | 7-9 | Softest highlights, pale. Needs more contrast and saturation |
| AgX, contrast 1.45, saturation 1.15 (Godot) | 80% | 43% | 9 | Good all-round choice in Godot |
| Filmic, white 6 (Godot) | 83% | 71% | 17 | Strong colours, warm highlights |
| ACES | 82-86% | 24-37% | 18-30 | High contrast, fire turns yellow to white. For dark, realistic scenes |

Neutral in Unity is a different curve with the same intention.

- Choose it **before** colours and effects are tuned. Changing it later means redoing everything.
- Interface colours do not go through it.
- In Godot, `tonemap_white` is 1 by default. Reinhard then does nothing at all, Filmic and ACES get much brighter. Set 4-8.
- **Exposure is fixed** for stylized games. Automatic exposure only with a narrow range, for example between a cave and daylight, and slowly.
- The brightest normal surface in the sun lands at about 80-85% on the screen. Above that is room for lamps, magic and sparkle.

## 8. Post-processing
Less than you think. Switch each effect off and on: if nobody would miss it, leave it out.

| Effect | Use | Good start | Typical mistake |
|---|---|---|---|
| Bloom | Lamps, magic, sun on metal | Threshold 1-1.5 in HDR, low strength, wide | Threshold below 1: white walls and sky glow, the picture turns milky |
| Colour grading | One mood per area | Contrast +5-10%, saturation +5-15%, shadows a little cooler | Rescuing wrong light with it |
| Vignette | Draws the eye to the middle | Hardly visible | Black corners |
| Depth of field | Menus, dialogue, cutscenes, photo mode | Only the background | On during play |
| Motion blur | Fast realistic games | Off, or short and optional | On by default in Unreal |
| Chromatic aberration, grain, lens dirt | A moment such as a hit or a camera view | Off | On all the time, looks cheap and makes people sick |
| Sharpening | After upscaling | Light | White edges |
| Outlines | Comic look, selected objects | 1-2 pixels, coloured dark, thinner with distance | Black lines on everything |

The order is usually handled by the engine: occlusion and bounce light, fog, depth of field, motion blur, bloom, tone mapping, grading, smoothing, sharpening, interface.

Players can switch off: camera shake, motion blur, flashes, bloom strength.

**Bloom** in detail. A camera or an eye lets very bright light spill over its edge. Bloom draws this, so it only looks right when bright things really are brighter than white:

- **HDR first.** The picture is calculated with values above 1 and squeezed at the end. Order: bloom, then tone mapping. In a picture that is cut off at 1, a lamp and a white wall are the same, and both glow.
- **Set the light, not the glow.** White paper in the sun = 1. Lamp 2-10, neon 5-20, magic core 5-15. Then a low strength of bloom is enough, and white walls stay clean.
- Two kinds: **without threshold** (Unreal: threshold -1, strength 0.675, HDRP the same idea): everything spreads a little, bright things visibly. Natural, for realistic and smooth looks. **With threshold** 1-1.5: only lamps and magic. For stylized games and phones.
- Wide and weak beats narrow and strong. A lamp keeps its own shape and colour, the glow around it is under 5% of the picture width.
- White core, coloured glow: the colour sits in the glow. A lamp that is one flat colour looks like a sticker.
- **Always too much at first.** Set it until you like it, then halve it. Under 2% burnt pixels outside of lamps (`frame_check.py`).
- Single flashing dots come from tiny hard highlights: raise the roughness there, or limit the brightest value.
- Not for the interface, not for pixel style (a drawn glow in whole pixels instead).
- Only some things shall glow? By their brightness, not by layers. three.js can do it with the emissive output: `bloom(emissivePass, strength, radius, threshold)`.
- Roblox: `BloomEffect` on the whole picture, with `Neon` or `EmissiveStrength` in the `SurfaceAppearance` for the source. Sources disagree about its default values, so read them in Studio and set all three. Godot: `glow_hdr_threshold` 1, `glow_intensity` 0.3 by default, HDR in 2D is a separate switch. Unity: Bloom with `Threshold` 1, `Scatter` 0.6-0.7, HDR on. Blender: Glare node of type Bloom in the compositor, Eevee has no own switch any more.

**Motion blur** in detail:
- **Two kinds. By camera:** the whole picture smears when the view turns. **By object:** every thing by its own speed, calculated from where each pixel was in the last picture (motion vectors). The second one is what makes a swinging sword or a wheel look like film.
- It helps at 30 frames per second and for fast vehicles. At 60 and more, leave it away or at a quarter of the frame, at 120 off.
- Length = speed on the screen x shutter: 180 degrees is half the way between two frames, the usual film look. In games 90-120. Never longer than 3-5% of the screen width, 8-16 samples.
- **What breaks it:** things that jump (teleport, respawn, cut) leave a streak across the screen unless their last position is reset. Characters with bones and grass that is moved in the shader need motion vectors of their own. Transparent things mostly have none and stay sharp. The interface is drawn afterwards.
- By object is good (wheels, swords, passing cars), for the whole picture while the player turns the camera it makes people sick. Off at cuts, teleports, and for the player's own hands and vehicle.
- **Stylized games draw it instead:** smear frames (the arm is stretched for 1-2 frames), trails, speed lines at the edge, 2-3 fading copies behind a dash, stretched particles. This also works on phones and in pixel style.
- Wheels, propellers, saw blades: above about 8 turns per second swap to a blurred disc texture, or they seem to stand still or run backwards.
- Roblox and Godot (4.8) have none built in. Roblox: `BlurEffect` up to size 6 for 0.1-0.2 s on a dash, plus trails, and the ways to draw it in `vfx.md`. Godot: only through an own `CompositorEffect` with `needs_motion_vectors`. three.js: `motionBlur(colour, velocity, 16)` from `three/addons/tsl/display/MotionBlur.js`, with `velocity` as second output of the scene pass. Unity URP: Motion Blur in the volume, Mode `Camera and Objects` (the manual also says that only the camera is blurred, so try it in your version), `Clamp` 0.05. HDRP: by object. Unreal: on by default, amount 0.5, set it on purpose. Blender: `render.use_motion_blur`, `motion_blur_shutter` 0.5, in Eevee `eevee.motion_blur_steps` 4 or more for anything that turns.

## 9. Anti-aliasing
Compared in the same scene: without smoothing 1481 stair steps, with MSAA 4x 85, with FXAA, SMAA or TAA below 20. The price is sharpness: MSAA keeps 91%, SMAA 87%, FXAA 80%, TAA 75% of the finest detail in a still picture, TAA less in motion.

| Method | Smooths | Weak at | Take it for |
|---|---|---|---|
| **MSAA 2-4x** | Edges of models, perfectly sharp | Shimmer inside textures, cut-out leaves (use alpha to coverage) | Stylized games with clear shapes, phones without much post-processing, VR |
| **SMAA** | All edges | Fine shimmer in motion | When MSAA is too expensive or not available |
| **FXAA** | All edges | Softens textures and text | Weakest devices |
| **TAA, TSR, STP, FSR, DLSS** | Everything, also shimmer and noise from bounce light | Trails behind fast things, softness | Realistic detail, dynamic GI, rendering at lower resolution |
| **Supersampling** | Everything | Costs double to four times | Screenshots, trailers |

- **Pixel style:** none of the screen methods. MSAA only for the outer edges of 3D blocks. No scaled resolution except whole steps.
- Shimmer often has another cause: missing mipmaps, roughness near 0, noise in the normal map, geometry thinner than a pixel, two surfaces in the same place. Fix that first.
- Thin wires, fences and grass need more thickness with distance, or a simpler version.
- Upscaling: not below 67% of the resolution for a stylized game, text and interface always at full resolution.
- Trails behind characters: moving things need motion vectors, including particles and scrolling materials.

## 10. Styles

| | Smooth stylized | Stud | Pixel 3D |
|---|---|---|---|
| Light | Clear sun, coloured shadows | Bright and friendly, soft shadows | Simple: sun, sky, few lamps |
| GI | Yes, very visible gain | Mild | Mild or baked per block |
| Reflections | Metal, water, gems | Weak, every stud would sparkle | Nearly none, or in steps |
| Occlusion | Fine | Small, only between bricks | In whole pixels or painted |
| Tone mapping | Colour keeping | Colour keeping | Linear or colour keeping, colours of the palette must survive |
| Bloom | A little | A little | Rare, or as a pixel glow |
| Smoothing | MSAA or SMAA | MSAA | None or MSAA |

## 11. Quality levels
- Design for the middle device. Then add for strong ones and remove for weak ones, in this order: volumetric fog, screen-space reflections, dynamic GI (to probes), shadow lamps, occlusion, shadow resolution and distance, bloom quality, resolution. **Last of all:** sun shadow, tone mapping, sky colours. They are the look.
- Every level is a finished picture. Compare them side by side.
- Changing a level never changes what players can see of each other. Fog and grass are not hiding places for strong devices only.
- Measure frame time, not only frames per second: 33 ms for 30, 16.6 ms for 60, 8.3 ms for 120. Leave a tenth free.
- Fullscreen effects cost per pixel. On a phone with a high-resolution screen, lower the 3D resolution before removing the look.

## 12. Settings per engine
Names as of December 2026. Read the current state first, and write down old values before changing them.

**Roblox**
- `LightingStyle = Realistic` for form and reflections, `Soft` for the flat classic look. `PrioritizeLightingQuality = true` if the light carries the look.
- `EnvironmentDiffuseScale` and `EnvironmentSpecularScale` 0.6-1. `ShadowSoftness` 0.1-0.3. `ClockTime` 9-10 or 14-16.
- `Atmosphere` density 0.2-0.35 with the colour of the sky at the horizon. Own `Sky`.
- `BloomEffect` threshold 1-2, intensity 0.2-0.6. `ColorCorrectionEffect` contrast 0.05-0.15, saturation 0.05-0.2. `ColorGradingEffect.TonemapperPreset`: `Default` is vivid, `Retro` paler. Only one of them counts, and it must be in `Lighting`.
- Effects in `Lighting` are for everybody, in the `Camera` for one player.
- Anti-aliasing cannot be set. It depends on the player's quality level and is missing on low ones. So: no thin lines, clear thick shapes, and a look at levels 1, 8 and 21 in Studio.

**Unreal**
- Project: `r.DynamicGlobalIlluminationMethod=1`, `r.ReflectionMethod=1` for Lumen, `r.AntiAliasingMethod` 0 none, 1 FXAA, 2 TAA, 3 MSAA (only with `r.ForwardShading=1`, then no Lumen), 4 TSR.
- Quality groups: `sg.GlobalIlluminationQuality` and `sg.ReflectionQuality` 1 Medium, 2 High, 3 Epic. Set them per platform in the device profiles.
- One unbound post process volume: exposure metering Manual, or minimum and maximum close together. Motion blur 0. Bloom on intensity, not on threshold tricks.
- The filmic tone mapper pulls strong colours back. Light and base colour a little below what you want, or adjust the tone curve amount in the volume.
- Many shadow lamps: MegaLights, ready for production since 5.8.

**Unity (URP)**
- Linear colour space, HDR on in the URP asset, post-processing on in the camera, one global volume.
- Tonemapping Neutral for colourful games. Bloom threshold 1 or more.
- MSAA in the URP asset, FXAA, SMAA and TAA on the camera. MSAA and TAA exclude each other. STP as upscaler switches TAA on. On phones, MSAA is the cheapest choice as long as there is no post-processing, otherwise FXAA.
- Surface Cache GI: Static Batching off, Default Mesh Buffer Target to Raw, add the renderer feature, then the volume override with a small size first. Work on a copy of the project, baked indirect light no longer counts while it is on.
- HDRP is only being maintained, new features come to URP.

**Godot**
- A `WorldEnvironment` with a sky. Tested base for a bright courtyard: AgX, exposure 0.9, contrast 1.45, saturation 1.12, `ssao_radius` 0.7, `ssil` on, `sdfgi` with occlusion and cell size 0.1, `glow_hdr_threshold` 1.3, `fog_density` 0.004 with `fog_sky_affect` 0. Sun energy 1.75, colour 1 / 0.92 / 0.79, `light_angular_distance` 1, shadow distance 40.
- Project settings: MSAA 3D 4x, or SMAA on weak devices. On Mobile and Compatibility no SDFGI, VoxelGI, SSIL and TAA. Compatibility has neither FXAA nor SMAA, only MSAA.
- A `ReflectionProbe` with `box_projection` per room.
- Glow changed in 4.6. Old projects need new values.

**three.js (r188)**
- `renderer.toneMapping = NeutralToneMapping`, `scene.environment` from a sky through `PMREMGenerator`, shadows with `PCFShadowMap`, `normalBias` 0.02-0.05, shadow camera fitted tightly around the scene.
- Occlusion, SSR, SSGI and temporal smoothing only exist as nodes for `WebGPURenderer` now. Several old WebGL passes are gone. Without WebGPU it falls back to WebGL2 by itself.

```js
const prePass = pass(scene, camera); prePass.setMRT(mrt({ output: normalView }));
const occlusion = ao(prePass.getTextureNode('depth'), prePass.getTextureNode(), camera);
const scenePass = pass(scene, camera, { samples: 4 }); // 4 = MSAA
scenePass.contextNode = builtinAOContext(occlusion.getTextureNode().sample(screenUV).r);
const colour = scenePass.getTextureNode('output');
const pipeline = new THREE.RenderPipeline(renderer);
pipeline.outputNode = colour.add(bloom(colour, 0.16, 0.4, 1.1)); // then pipeline.render() instead of renderer.render()
```

Glow only on things that shine by themselves, and blur by object. Tested: a white wall next to the lamp stays clean. The blur stays inside the outline of the moving thing, so for a real smear add a trail or a stretched mesh.

```js
import { bloom } from 'three/addons/tsl/display/BloomNode.js';
import { motionBlur } from 'three/addons/tsl/display/MotionBlur.js';
scenePass.setMRT(mrt({ output, emissive, velocity }));           // from 'three/tsl'
const sharp = scenePass.getTextureNode('output');
const moved = motionBlur(sharp, scenePass.getTextureNode('velocity'), 16);
pipeline.outputNode = vec4(moved).add(bloom(scenePass.getTextureNode('emissive'), 0.4, 0.5, 0));
```

## 13. Check
1. Screenshot from the real game camera, once in the sun, once in the shade, once inside, at noon and at night if there is one.
2. `python scripts/frame_check.py <pictures> --preview check.png`. Then open the sheet: Are there large light and dark areas in the blurred view? Does the most important thing stand out in the grey view? Is red only on lamps in the clipping view?
3. Same picture before and after with `--compare`. Every change must be visible and wanted.
4. Camera still for a second, pictures in a row, `--sequence`: finds flicker from GI, thin geometry and dangerous flashes.
5. Grey and chrome ball next to a character: the grey one shows the light, the chrome one the reflections.
6. Weakest device or lowest quality level: still the same mood?

If it still looks cheap, it is usually one of these: sun behind the camera, grey shadows, no bounce light, glow on everything, fog over everything.

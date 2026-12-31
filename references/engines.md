# Other engines: Unreal, Unity, Godot, web

Read this together with the task and style files whenever the game is not made in Roblox. What looks good is the same everywhere: shape, timing, colour, contrast, framing. What changes is the tool, the size of a unit and the limits.

Contents: 1 How to use the other files, 2 Units, axes and lenses, 3 Which tool for what, 4 See the picture without clicking, 5 Unreal, 6 Unity, 7 Godot, 8 Web, 9 Pixel and stud look, 10 Check

Light, bounce light, smoothing and post-processing per engine: `rendering.md`. Material slots: `materials.md`. Simpler versions, instancing, collision: `meshes.md`.

**Which engine is it?** `*.uproject`: Unreal. `ProjectSettings/ProjectVersion.txt`: Unity, with the version inside. `project.godot`: Godot. `package.json` with three, phaser or pixi.js: web. `default.project.json` or `*.rbxlx`: Roblox. Written with Unreal 5.9, Unity 6.7 LTS, Godot 4.8 and three.js r188 in December 2026.

## 1. How to use the other files

| Holds everywhere | Holds only in Roblox |
|---|---|
| Timing tables, poses, phases of an effect, layers, colour, silhouettes, bevels, texture painting, composition, shot lists, cuts, HUD layout, comfort rules | Property names, triangle and image limits, `MaterialVariant`, `SurfaceAppearance`, `CollisionFidelity`, uploads, `PolicyService`, everything in the sections "Into Roblox", "Build it in Roblox", "Roblox setup" |

- Budgets in the files are meant for phones. For PC and console, models and textures may be two to four times as detailed. Transparent layers stay expensive everywhere.
- The Python scripts work for every engine: set `ENGINE` at the top or `--engine` on the command line. The `.luau` scripts only run in Roblox. Use them as a description of layers, times and framing, and build the same with the tools of the engine.
- Look at the project before choosing a tool. Use the version, render pipeline and packages that are already there. Never switch them for one asset.
- Names and menus change between versions. If something here does not match the project, the engine and its current documentation win.
- **Paid random items** (crates, eggs, wheels for real money or bought currency): Apple and Google want the odds shown before the purchase, Brazil has banned them for minors since March 2026, and PEGI rates new games with them at 16. Rules change, so look up the platforms of the project. A reveal animation for earned rewards is no problem anywhere.

## 2. Units, axes and lenses

| | Roblox | Unreal | Unity | Godot | three.js |
|---|---|---|---|---|---|
| Unit | stud | centimetre | metre | metre | metre by habit |
| Grown character | 5 | 180 | 1.8 | 1.8 | 1.8 |
| **5 studs in these files are** | 5 | 180 | 1.8 | 1.8 | 1.8 |
| Up | Y | Z | Y | Y | Y |
| Front of a character | -Z | +X, character meshes often +Y | +Z | -Z by habit, imported models +Z | +Z for models, cameras look along -Z |
| Normal map | OpenGL | **DirectX** | OpenGL | OpenGL | OpenGL |
| Field of view means | vertical | **horizontal** | vertical | vertical | vertical |

- Convert sizes and speeds through the character: 1 stud = 36 cm. A 16-stud path is about 6 m wide.
- Lenses in `cutscenes.md` are vertical. For Unreal at 16:9: 18 becomes 31, 27 becomes 46, 38 becomes 63, 50 becomes 79. On a cine camera with a filmback 36 mm wide that is 64, 42, 29 and 22 mm.
- Blender: 1 unit = 1 metre for all of them, apply scale and rotation, then check size and direction with a character next to it.

## 3. Which tool for what

| Job | Unreal | Unity | Godot | Web (three.js) |
|---|---|---|---|---|
| Particles | Niagara | Particle System, VFX Graph for huge amounts on strong devices | `GPUParticles3D`, `CPUParticles3D` for old devices | Instanced quads with a small shader, or a maintained particle library |
| Trails, slashes | Niagara ribbon, mesh with scrolling material | Trail Renderer, mesh with scrolling shader | `Trail3D` (since 4.8), mesh with scrolling shader | Mesh strip with shader |
| Effect shader | Material Editor | Shader Graph | Shader or VisualShader | ShaderMaterial or node materials |
| Clips and blending | Animation Blueprint, Blend Space, Montage | Animator, Blend Tree, Avatar Mask | `AnimationPlayer`, `AnimationTree` | `AnimationMixer` with fades |
| Marks in a clip | Anim Notify | Animation Event | Method track | Compare the time of the action |
| Look at, feet on ground | Control Rig, IK | Animation Rigging | `SkeletonModifier3D` nodes, IK from version 4.6 on | IK helper or own code |
| Moving objects | Timeline, curves | Tween library of the project, coroutine with curve | `Tween` | Tween library or own easing |
| Cutscene | Sequencer with cine cameras | Timeline with Cinemachine | `AnimationPlayer` that moves camera and actors | Own timeline with a camera |
| Camera shake | Camera Shake class | Cinemachine Impulse | Noise on the camera offset | Noise on a parent of the camera |
| Hit-stop | Slow only the two fighters (custom time dilation) | Speed of both animators | `speed_scale` of both players | Time scale of both mixers |
| HUD | UMG, CommonUI for gamepad | Canvas (uGUI) or UI Toolkit, whichever the project has | `Control` nodes with a `Theme` | HTML and CSS above the canvas |
| Breaking things | Chaos Geometry Collection | Prefab with pieces | Scene with `RigidBody3D` pieces | GLB with pieces, physics library or formula |
| Repeating ground without repetition | Material layers, macro variation | Terrain layers, shader with detail map | Shader with two scales | Shader with two scales |

## 4. See the picture without clicking
Without a picture there is no quality. Get this running before you build anything.

| Engine | How |
|---|---|
| **Godot** | `scripts/godot_shot.gd`: pictures from any camera, single views (colour, light, occlusion, bounce light, overdraw, wireframe), draw calls, and another anti-aliasing for comparison. `--headless` draws nothing, use a screen or `xvfb-run` |
| **Web** | `scripts/web_shot.mjs`: picture, page errors, series for flicker. Works without a graphics card |
| **Unreal** | Editor connection (MCP plugin, experimental since 5.8) if there is one. Otherwise the console command `HighResShot 1920x1080` in a running game or through Python, result in `Saved/Screenshots` |
| **Unity** | Unity CLI with `unity mcp` if there is one. Otherwise an editor method that renders the game camera into a `RenderTexture` and saves it, started with `-batchmode -executeMethod`. **Not** with `-nographics`, that draws nothing |

Then `scripts/frame_check.py` on the picture, and look at it yourself. `scripts/render_audit.py <project>` reads the picture settings of all four.

**What scripts cannot do well:** node graphs. Unreal materials, Niagara modules and Blueprints, and Unity's Shader Graph and VFX Graph, are hard or impossible to wire from outside. Duplicate a prepared asset and set its parameters, write the shader as text, or give the user exact steps. Godot scenes, materials and shaders are text files, and three.js is all code, so everything is possible there.

## 5. Unreal
- Models: static mesh with proper collision, **Nanite** for dense scenery if the project uses it, otherwise LODs. Reduce slots, every material is drawn separately.
- Textures: `sRGB` on for colour, off for roughness, metalness, masks and normal maps. Pack roughness, metalness and occlusion into one image. Bake with `ENGINE = "unreal"` for the DirectX normal map.
- One master material per surface family, everything else as instances with parameters.
- Default Lumen lighting, automatic exposure and motion blur change stylized colours strongly. Set exposure deliberately before judging colours, and only change it for the whole game if the user wants that.
- Niagara: burst for events, scalability settings per platform, fixed bounds for GPU emitters, soft particles through depth fade.
- Imported animations: same skeleton, root motion only when the movement comes from the clip. Attacks as montages, with a slot for the upper body.
- Sequencer: one level sequence per scene with one shot track, state is restored at the end, skipping jumps to the last frame so that all events have happened.
- UMG: anchors and a safe zone, scale by DPI curve, no logic that runs every frame.

## 6. Unity
- Find the pipeline first (URP, HDRP or Built-in). A shader for the wrong one shows up pink.
- Import: scale factor 1, check materials, `Normal map` as texture type, colour space linear, compression per platform. Mobile: ASTC.
- Draw calls: same shader and few material variants, in URP and HDRP separate materials instead of a `MaterialPropertyBlock`, which switches off the SRP Batcher.
- Particles: `Stop Action`, pooling instead of instantiating, soft particles need the depth texture.
- Animator: transitions of attacks 0.05 s, `Has Exit Time` off for everything the player triggers.
- Cinemachine: one camera per shot, cuts in Timeline, damping instead of hard following. Class names differ between versions 2 and 3.
- UI: `Canvas Scaler` with a reference resolution, safe area from `Screen.safeArea`, split canvases that change often from those that do not, 9-slice sprites, TextMesh Pro.

## 7. Godot
- Find the renderer (Forward+, Mobile, Compatibility). Compatibility lacks several effects, so check them there.
- Import GLB. The import dock decides on materials, collision, LOD and loops. Do not edit the imported scene, inherit from it.
- `StandardMaterial3D` is enough for most things, `ORMMaterial3D` for packed maps. Particles: `ParticleProcessMaterial`, `one_shot` with `restart()`, and a sensible `visibility_aabb`.
- `Tween` with `set_trans` and `set_ease`, `TRANS_BACK` for pops. Kill a running tween on the same property first.
- `AnimationTree`: state machine for movement, one-shot node for attacks with a filter for the upper body.
- UI: containers and anchors, one `Theme` for everything, stretch mode `canvas_items`, `StyleBoxTexture` for 9-slice.

## 8. Web
- three.js: correct colour spaces (colour textures sRGB, the rest none), a tone mapping chosen on purpose, and one environment map. Without it metal looks black.
- Models as GLB, compressed with Meshopt or Draco, textures as KTX2 or WebP. Aim at a few megabytes until the first picture.
- Few draw calls: `InstancedMesh` for repeated things, merged static scenery. Limit the pixel ratio to 2, on phones less.
- Free geometries, materials and textures that are no longer needed.
- HUD in HTML: keep the browser's font scaling, buttons at least 44 px, respect `prefers-reduced-motion` and the safe area insets.
- Sound starts only after the first tap. `scripts/sound.mjs` handles that, see `sound.md`, section 11.
- 2D games (Phaser, PixiJS, canvas): timing, layers, colour, HUD and pixel rules hold unchanged. Draw at whole multiples of the pixel size.

## 9. Pixel and stud look
- **Pixel:** the look lives in the files, the sharpness in the engine. Unreal: filter `Nearest`, no mipmaps or the 2D pixel group, compression for user interface. Unity: `Point`, no compression. Godot: texture filter `Nearest` in the material, `Nearest Mipmap` against flicker. three.js: `NearestFilter` for magnification. Turn off temporal smoothing if it smears the pixels.
- Same pixels per metre on every object: 8 per stud correspond to about 22 per metre. Choose 16 or 32.
- A transform scale on a textured object scales its pixels: `localScale`, `scale`, `Transform` and size tweens alike. Leave it at 1 and give every size its own texture or model (`pixel-3d-style.md`). Unity also resizes images like 192x192 to 256 on import unless `Non-Power of 2` is `None`, which breaks the pixels.
- **Studs:** outside Roblox there is no material for it. Make one stud as a repeating normal and shading map, aligned to the world grid, one size everywhere, and follow `stud-style.md` for the rest. Toy bricks of a known brand are not the goal: no logos, own proportions.

## 10. Check
1. Screenshot from the real game camera in the real light, not from the preview window of an asset.
2. Next to a character: size, direction, contact with the ground.
3. On the weakest target device: frame time with the effect on, not only frames per second.
4. Python checks with the right engine setting. For everything the Roblox audits would find, go through the check section of the task file by hand.
5. If you cannot run the engine, say so, and name what the user has to look at.

# What usually goes wrong

The mistakes Claude and other models make again and again in games, and what to do instead. Read sections 1 and 2 once per project, and the table of your topic before you start and again before you say "done".

Contents: 1 Eight habits, 2 Judging your own picture, 3 Mistakes by topic, 4 Names that no longer exist, 5 Long sessions, 6 Where this comes from

How sure is it? **(M)** measured in a published test, **(S)** seen in reported or own work, no mark: experience and craft knowledge. The marks say how good the proof is, not how much it matters.

## 1. Eight habits
Most failures are not missing knowledge. They come from the way of working, so these eight bring more than any single setting.

1. **Look at every object you are about to touch, before the first change.** Position, size, material, children, scripts on it. In Roblox tasks, attempts that did this passed clearly more often, 13 points for scenes (M). The guess about what is there is wrong more often than it feels.
2. **No picture, no claim.** "Looks great" without a capture is a guess. Tools that showed the model its own result raised the success of an earlier Claude from 33% to 48% (M). Capture, name faults, repair.
3. **Numbers next to the picture.** Models see badly how things lie in space: 40% right against 97% for people when several views are involved (M). Whether a part floats, how big it is, how much is burnt out: calculate it, with the check scripts.
4. **Look up names before you use them.** Invented functions, properties and asset IDs sound right and fail (S). Check the class in the documentation of the installed version, load every ID once. Section 4 lists frequent ones.
5. **Small steps.** One part per call. Giant scripts run into time limits, and a blind second run leaves everything twice (S). After a timeout, look at the scene first, then continue.
6. **Change only what was asked.** "Make the handle thicker" is no invitation for a new cup (S). List what you changed, and compare the rest with before.
7. **Repair locally.** One dark object needs light or another material, not a brighter world.
8. **Leave the average.** The first idea is the one everybody gets. Forbidding it only brings the second most common one (S), so name a concrete model instead: a game, an era, a material, a real object. Then break the regularity: no even spacing, no perfect symmetry, no three equal things in a row.

## 2. Judging your own picture
Without help from outside, models hardly find their own mistakes and sometimes make the answer worse (M). So do not ask yourself "is it good?", ask questions that have an answer:

- **What are the three weakest places?** Always three, with their position. "None" means you have not looked.
- **Would I notice it if it were broken?** A knob that floats 5 cm in front of its housing is invisible from the front (S). Two views at right angles, plus a number for the distance.
- **Zoom in.** At thumbnail size, noise, smears and gaps disappear. One crop at full size of an edge, a border between two materials, the contact with the ground.
- **Compare instead of rating.** Next to the reference, next to an existing asset of the game, next to the version before.
- **Good numbers do not mean a good picture, and the other way round.** A repair can report "no holes, no errors" and still have closed the window it should have cut. Both have to agree.
- **"Dark and moody" is usually just too dark, "glowing" too bright.** Read the share of black and white pixels.

## 3. Mistakes by topic

### Effects
| What goes wrong | Instead | Check |
|---|---|---|
| All layers start at the same moment, one puff, over | Flash, main shape, debris, smoke, each with its own start and length | Slow motion: when does which layer begin? |
| Bigger numbers for "more epic": rate, size, glow | One clear shape, fewer particles, glow only in the core | Under 5% white pixels at the brightest moment |
| Flipbook with a guessed grid | Read the size of the image, then set the layout | Image size divides evenly by the grid |
| Everything in one colour and brightness | Bright core, saturated middle, dark smoke, one accent | Grey picture: does the main shape still stand out? |
| Things just vanish when they break | Pieces, dust, sound (`destruction.md`) | Freeze the picture 0.1 s after the hit |

### Animation, cutscenes, motion design
| What goes wrong | Instead | Check |
|---|---|---|
| Even keys, linear, robot | Slow out of and into the extremes, hold them, fast in between | Film strip: distances between pictures differ |
| **Joints turn around the wrong axis** | Turn one joint by 30 degrees, look, then write the rest | Front and side view of every key pose |
| Feet slide, no weight | Contact, down, passing, up first. Speed from the length of the step | Foot on the ground moves 0 |
| Attack without wind-up and freeze | Wind-up longer than the strike, 2-6 frames of freeze | |
| One long orbit as a cutscene | Shot list first: wide, medium, close, reaction | |
| Close-up with the 70 degree lens of the game | 20-35 degrees | |
| Figures swap sides, camera does not come back | One side of the line, restore everything, skip at any time | Skip in every shot once |
| Everything fades in with the same time | One leading movement, the rest follows in a wave, leaving is quicker | |

### Models in Blender
| What goes wrong | Instead | Check |
|---|---|---|
| **Parts float or cut into each other** (S) | Attach parts with a calculated position on the surface, not with a guessed one | `contacts()` in `render_kit.py`, `K.report()` |
| Balls and cylinders stuck together (S) | One continuous body from rings, then details. Organic things need soft bodies | Black silhouette |
| Head, limbs, wheels in wrong proportion | Table with shares of the height before building | Measure against the table |
| Sharp edges that never catch light (S) | Bevels everywhere, 0.5-2% of the size, weighted normals | One light, shiny grey |
| Details spread evenly over everything | Few busy places, a third or more completely calm | Blur the picture: 2-3 big shapes must remain |
| Second face at the back, left and right mixed up (S) | Say which axis is the front, picture of the back too | Four views |
| Scale not applied, wrong axis or unit in the game | Apply, export, import next to a character | Size in the engine against the plan |
| Measured from a photo with perspective (S) | Straight front and side view with a known length | |
| **Millions of triangles for one object** (S) | Ask first: picture or game? Subdivision only where the outline needs it | Sum after modifiers, wireframe |
| The limit of the engine per mesh taken as the goal for each part | One budget for the whole model (`game-ready.md`) | `BUDGET` in `blender_check.py` |
| Flat triangles without thickness left over from cuts (S) | Delete them, look from below and behind too | `contacts()`, `blender_check.py` |
| **Black splinters in the corners of cuts** (S) | Bevels ran into each other: `finish()`, or move the cut | `contacts()`, `blender_check.py` |

### Materials and textures
| What goes wrong | Instead | Check |
|---|---|---|
| Metal at 0.5, pure black, pure white | 0 or 1. Dark things at least 30 of 255, dark metal lives from its reflection | `pbr_maps.py check` |
| The same roughness everywhere | At least 0.15 apart between neighbours | View of roughness only |
| **Wear on every edge** (S) | 3-6 places that were really used, the rest whole | Can you say for each place what happened? |
| Light line painted along all edges, on top of real bevels (S) | The bevel catches the light by itself | `contacts()` names the material |
| Light patches with hard borders on wood (S) | Varnish gets thinner softly, along the grain | Crop at full size |
| Baked detail turns into dashed lines (S) | Bake four times bigger and shrink, straight UVs | `compare()` in `game_ready.py` |
| Noise as a material: blotchy steel, smeared floor (S) | Structure of the real thing: boards, joints, grain, scratches | Crop at full size |
| Data maps as colour, normal map upside down | Linear, right direction for the engine | Light from the side |
| Sharp next to blurry, scaled pixels | One number of pixels per stud or metre | `blender_check.py`, `texture_check.py` |
| Brushed metal with the highlight along the lines | The highlight stretches **across** the lines (`materials.md`, section 5) | Turn the light |

### Light and picture
| What goes wrong | Instead | Check |
|---|---|---|
| **Bloom and exposure too strong** (S) | Under 2% burnt pixels outside of lamps | `frame_check.py` |
| Grey or violet shadows by accident | Shadow colour is the colour of the sky, on purpose | Pick the colour in the shadow |
| Light from behind the camera | From the side or half behind the object | |
| Sun, sky picture and reflections show different times | One direction for all three (`air.md`, section 8) | Chrome ball |
| Tone mapping by default or changed late | Choose first, then colours | |
| Object in front of a wall with three blurred shadows (S) | A background only the camera sees: `backdrop()` | |
| Fog that swallows the landmark | The most important shape stays readable at full distance | |

### Maps and nature
| What goes wrong | Instead | Check |
|---|---|---|
| Grids, mirror symmetry, equal gaps | Groups of 3, 5, 7, one big and several small, free space between | Seen from above |
| Everything equally important | One landmark, visible from the start, paths and light lead to it | First view |
| Doors, steps, tables in the wrong size | Measure with a character first | |
| Trees all alike and swaying together | 2-4 variants, turn, size 0.8-1.25, wind with an offset by position | |
| Plants scattered evenly like salt | Clumps, clearings, denser at water and edges | |
| Water as a blue plate | Clear at the shore, dark in the middle, foam, reflection | |
| Every copy imported as its own mesh, slow (S) | Import once, duplicate in the engine (`meshes.md`, section 6) | `roblox_audit.luau`, draw calls |

### HUD and menus
| What goes wrong | Instead | Check |
|---|---|---|
| **The AI look** (S): purple gradient, Inter or the font everybody takes instead, glass, three equal rounded cards | Take shapes and materials from the world of the game | Next to a screenshot of the game |
| Fixed pixels, broken on phones, under the notch | Relative sizes, aspect ratio, safe area | `hud_audit.luau`, three screen sizes |
| Ten things equally loud | One main button, at most three others | Squint |
| Thin text on a moving world | Outline or plate, contrast at least 4.5 to 1 | Over snow and over night |

### Sound
| What goes wrong | Instead | Check |
|---|---|---|
| **One bare tone as an effect** (S) | Click, body, tail, a little noise | `sound_check.py` |
| Everything equally loud, the same sound every time | Levels by importance, 3-5 variations | |
| IDs that are private, deleted or invented (S) | Only what loads for this game, or own files | `sound_audit.luau` |
| Heard across the whole map | Set the distance on purpose | |
| "Done", but silent | Read length and play state after loading | |
| Old `Sound` and the new audio objects mixed in Roblox | One system per project. In the new one every link needs its `Wire` | |

### Whole project
| What goes wrong | Instead |
|---|---|
| Overwrites work of the user, or builds a second one next to it | Search first, then edit what is there |
| Sizes in the wrong unit: studs, metres, centimetres | Write the unit behind every number (`engines.md`, section 2) |
| Global light changed for one object | See habit 7. Old values written down before |
| Blog articles written by machines believed (S) | Official documentation, then test |
| Stops at the first version that runs | Three passes: rough shape, readable, polish. With all the time in the world: until a whole round finds nothing (S) |

## 4. Names that no longer exist
Models learned mostly from older versions. Ask for the version first (`bpy.app.version`, `Engine.get_version_info()`, `THREE.REVISION`, `ProjectVersion.txt`), then write code for it. Checked in December 2026:

| Where | Not any more | Now |
|---|---|---|
| Blender 5 | sky `NISHITA`, `dust_density` | `MULTIPLE_SCATTERING`, `aerosol_density` |
| | looks like `"Medium High Contrast"` | `"AgX - Medium High Contrast"` |
| | `scene.eevee.use_bloom` | Glare node in the compositor |
| | `ob.cycles.use_adaptive_subdivision` | the same switch on the Subdivision modifier itself |
| | more in `blender-workflow.md`, section 11 | |
| three.js | `PostProcessing`, `RGBELoader` | `RenderPipeline`, `HDRLoader` |
| | `import { bloom } from "three/tsl"` | `three/addons/tsl/display/BloomNode.js` |
| Roblox | `GeometryService:CreateFragment` (never existed) | `FragmentAsync`, Studio beta |
| | `FogEnd` while an `Atmosphere` exists: no effect | `Atmosphere.Density`, `StartDistance` |
| Godot 4.8 | glow values from before 4.6 | the same names, new effect: tune again |
| Unity | documentation for another pipeline | check URP or HDRP first |

An error message is the best documentation there is. Read it, it often lists the allowed values.

## 5. Long sessions
Quality falls when the conversation gets long: contradicting changes, forgotten sizes, colours that drift (S).

- Decisions belong in a file, not in the memory: palette, sizes, style, what is finished, what the user rejected.
- Save a numbered copy after every good state.
- After about 20 rounds on one thing, or when repairs undo each other: write down the state, start fresh with it.
- After the third failed repair of one place, throw this place away and build it differently.

## 6. Where this comes from
**Measured:** OpenGameEval (Roblox, arXiv 2610.02563): the best model solved about half of 84 Studio tasks at the first try, two fifths reliably. GameDevBench (Godot, arXiv 2602.11103). BlenderGym (CVPR 2025, arXiv 2504.01786): more effort for checking brings more than more attempts. MMSI-Bench (arXiv 2505.23764) for space. Huang et al. (arXiv 2310.01798) for self-correction.

**Seen:** public reports about Blender through MCP and about Roblox, Anthropic's text on frontend design, and mistakes found while building this skill. Single cases, no statistics.

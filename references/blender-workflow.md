# Working in Blender

How to build a model with few calls, few tokens and a result that does not look like stacked balls. What a good model looks like is in `blender-models.md` and the style file; this file is about the way there.

**The idea in three sentences.** A model is one Python file on disk that you edit and run again, not a chain of small calls. Numbers find mistakes that pictures hide, so check numbers first and look second. One small picture with four views per round is enough, and after three rounds per stage you stop.

Contents: 1 The loop, 2 Connect, 3 The build file, 4 Which shape for what, 5 Creatures and faces, 6 Numbers first, 7 Look properly, 8 From a reference picture, 9 When to stop, 10 What it costs, 11 Errors, 12 Safety, 13 Many assets, 14 AI mesh generators, 15 Hand over

## 1. The loop

| Step | Do | Go on when |
|---|---|---|
| **Brief** | Style, engine, height, triangles, 3-5 colours, 5-8 proportions as numbers. Ask only if style, engine or size is missing and the game does not show it | the numbers are written down |
| **Rough shape** | Only the big bodies. `K.report()`, then `K.look(("front/black", "right/black"), size=512)` | the outline alone tells what it is |
| **Show it** | One picture to the user if the model is big or the brief was vague. A wrong idea costs least here | |
| **Form** | Melt, taper, bend, exaggerate. Report, then `K.look()` | no `WRONG`, no `FLOATS`, form reads in the clay view |
| **Details** | Face, seams, small parts, in two or three places | everything holds on to something |
| **Colour** | Plain colours, then `K.palette()`, or real textures (`textures.md`) | reads at game distance: view `game30` |
| **Check** | `blender_check.py`, fresh eyes (section 9) | |
| **Hand over** | `K.export(...)`, import, look at it in the engine | |

## 2. Connect

| Way | Take it for |
|---|---|
| **Blender connector** of the Blender developers (Blender 5.1 or newer) | Working in the open Blender while the user watches. `execute_blender_code` runs code. `get_objects_summary` and `get_object_detail_summary` show what is there. `search_api_docs`, `get_python_api_docs` and `search_manual_docs` answer questions about names, far better than guessing. The `..._for_cli` versions work on a file in the background |
| **MCP for Blender** (community, formerly blender-mcp) | The same job with other tools: `execute_blender_code`, `look`, `generate_3d`, asset libraries |
| **Background:** `blender -b --factory-startup --python build_cat.py` | Batches, exports, long renders, or when nothing is connected. Needs no window |

- Look at which tools are there and take what you find. Only one of the two servers at a time, both use port 9876.
- Load the kit with the full path of this skill's `scripts` folder. If your code runs on another computer than your files, send `blender_kit.py` once, write it to a file there, and import it from then on.
- If printed text does not come back, put it into the variable the tool asks for: `result = K.run(path)`.

## 3. The build file
`scripts/blender_kit.py` replaces the many operators that fail with "context is incorrect". Tested in 5.3 and 4.5.

```python
import sys, importlib
sys.path.insert(0, r"PATH/overhaul/scripts")
import blender_kit as K; importlib.reload(K)
P = dict(head=0.98, leg=0.24, eye=(0.40, 1.95), fur="#f08a3c", light="#ffe3bd", dark="#8a3f1e")

K.start("Cat", triangles=5500)                    # own collection, replaces only its own last build
K.blob("Body", [K.ball((0, 0.18, 0.92), (0.66, 0.80, 0.60), P["fur"]),
                K.ball((0, -0.16, 0.86), (0.46, 0.56, 0.46), P["light"], join=0.12),
                K.limb((0.36, -0.34, 0.7), (0.38, -0.40, 0.2), P["leg"], 0.23, P["fur"]),
                K.limb((0.40, 0.58, 0.7), (0.42, 0.60, 0.2), 0.30, 0.24, P["fur"])], join=0.22, triangles=1700)
K.blob("Head", [K.ball((0, -0.55, 1.95), (P["head"], 0.80, 0.78), P["fur"]),
                K.limb((0.60, -0.42, 2.45), (0.78, -0.36, 3.02), 0.30, 0.07, P["fur"], join=0.12)], join=0.2, triangles=2000)
K.oval("Eye", (0.40, 0.18, 0.50), "#231c2b");  K.place("Eye", on="Head", at=P["eye"], sink=0.45, mirror=True)
K.draw("Mouth", "Head", [(0, 1.72), (0.09, 1.60), (0.20, 1.63)], 0.022, mirror=True)
K.stand()
K.report(targets={"Head.height": 0.6, "Head.width / Body.width": 1.4, "Eye.L.z": 0.63})
K.look()
```

- Run it in the open Blender with one line: `print(K.run(r"PATH/build_cat.py"))`. If something fails, you get the line and the message, nothing else.
- Next round: change `P` or one line in the file, run the same line again. Do not send the whole file again.
- 1 unit = 1 stud for Roblox, 1 metre elsewhere. Z up, front to -Y, left side of a character = +X.
- Everything the kit makes is an ordinary mesh with an ordinary name. `hard_surface.py`, modifiers and handwork go on top.

## 4. Which shape for what

| You need | Take | Not |
|---|---|---|
| Bodies, heads, food, cushions, clouds, treetops, rocks | `blob` from `ball`, `limb`, `slab`. They melt into each other, `join` decides how softly, `cut=True` hollows out (ears, eye sockets, bites) | balls that stick into each other |
| Cars, boats, fish, shoes, bags, helmets | `loft` with 5-8 cross sections | a box with bevels |
| Bottles, wheels, cakes, mushrooms, hats, columns | `lathe` with a profile of 5-10 points | cylinders on top of each other |
| Tails, horns, handles, cables, branches | `tube` with a thickness per point | straight cylinders |
| Machines, furniture, buildings | `box` with `top=0.9`, then `hard_surface.py` | cubes without bevels |
| Eyes, buttons, badges, lamps, windows | model small, then `place` on the surface | guessed coordinates |
| Mouths, brows, stripes, seams | `draw` along the surface | thin boxes in front of the face |
| Hair, fur, feathers, leaves | `spikes` in 1-3 groups, 3-9 big ones | hundreds of small ones |

**So that it does not look glued together:**
- Every body gets narrower somewhere. No constant thickness, no perfect ball: squash by 10-20%.
- Tilt, bend, lean: ears outwards, tail in a curve, trunk slightly crooked (`bend`, `taper`).
- One size dominates. Head clearly bigger than the body, or the other way round, never equal.
- Neighbouring parts sink into each other by a third (`sink=0.35`).
- One small thing breaks the symmetry: a tuft, a patch, a lifted ear.
- Rocks, wood, cloth: `jitter` with 1-3% of the size.

## 5. Creatures and faces
1. Body and head are two blobs: 2-4 balls each, plus limbs. A chest patch or a belly in a lighter colour is a slightly shifted ball with a small `join`.
2. **The face decides everything.** Eyes at half the height of the head or below, wide apart (gap about one eye width), high rather than round, 20-30% of the head height for cute ones. A white spot at the upper inner or outer side, the same side on both eyes.
3. Snout, nose and mouth close together between and just below the eyes. The less distance, the cuter.
4. Cheeks: a wide, low ball in the head blob makes the face pear-shaped instead of round.
5. Feet slightly bigger than the legs, in another shade. They give weight.
6. Ears hollow (`cut=True`), tail with a coloured tip, one tuft.
7. Separate parts that will move: head, ears, tail, legs. Put the pivot where they turn, before the export.

Exaggerate by a quarter more than looks right in the picture. In the game the model is as big as a thumbnail.

## 6. Numbers first
`K.report()` prints about 15 lines. If it finds something, repair that and do not render.

- `WRONG` compares with your brief. Everything is a share of the total height: `"Head.height": 0.5`, `"Eye.L.z": 0.6`, `"Head.width / Body.width": 1.3`.
- `FLOATS` a part touches nothing. The most common mistake in models built by code, and invisible from most angles.
- `HIDDEN` completely inside another part, `thin` only just touches, `FLICKER` two faces in the same place.

Pictures do not replace this. Models judge left and right, distances and small gaps badly from an image, and looking again does not make it better. Measured values do.

## 7. Look properly
`K.look()` puts four views into one picture with fixed light, fixed camera and a floor with squares of one unit. It does not touch the scene, the view or the selection of the user. Open the file it prints.

- Views: `three front back left right top three_back low`. After a slash: `/clay` for form, `/black` for the outline, `/parts` one colour per part, `/wire` for the triangles.
- `game30` shows the model as small as it really is from 30 units away. Whatever you cannot recognise there needs to be bigger or go.
- `figure=5` puts a Roblox character next to it, `1.8` a person in metres.
- `ref="photo.png"` adds the reference as the first tile.
- Screenshots of the Blender window cost three to four times as much and show buttons. Use them only to see what the user sees.

**Ask yourself questions with an answer,** not "does it look good?":
1. What is it, judging only by the outline?
2. Which part is out of proportion the most? Bigger or smaller, by how much?
3. Where do two parts meet without a transition?
4. Which area is empty although the eye goes there, which is busy although it should be calm?
5. What would a player see from 30 units away?

Write down one to three changes with numbers, make them all in one edit, run once.

## 8. From a reference picture
**For anything that exists in reality this is not optional:** a gun, a car, a radio, a building. People notice wrong parts at once. No picture from the user? Look for a free one, or say that you build a general version. Parts list and table of shares first, see `realistic-renders.md`, section 3.

1. Read numbers from it before you model: at which share of the height are top of the head, eyes, chin, widest place, feet? How wide is it there?
2. Put them into `P` and into `targets`.
3. `K.compare("ref.png", "front")` lays the outlines on top of each other and says per tenth of the height where the model is too wide or too narrow. The reference needs a plain or transparent background and the same side view.
4. Above about 90% the outline is right. The rest is face and colour.
5. A picture shows one side. Decide the depth yourself and say so. Do not copy known characters or products, take the proportions and the mood.

## 9. When to stop
- At most three rounds with pictures per stage. After that, further rounds change things instead of improving them.
- Stop earlier when the report is clean and the biggest remaining point is a matter of taste.
- Two rounds without a clear gain: the base is wrong. Go back to the rough shape instead of tweaking.
- **Fresh eyes.** Whoever built it finds it good. For important models give another agent only the picture and the brief, not the history: "Name the three biggest problems, with place and size. Do not praise." Without a second agent: compare with the best existing asset of the game side by side.
- Fix the top one or two points, then finish.
- **Unless the user gives you all the time and wants the best.** Then finish means: a whole round over a fixed list of details finds nothing any more. The list is in `realistic-renders.md`, section 9.

## 10. What it costs
One picture costs about `(width / 28) x (height / 28)` tokens, and it stays in the conversation:

| Picture | Tokens |
|---|---|
| `look(size=512)`, outline or one detail | 360 |
| `look()`, 768, four views | 780 |
| 1024, last check or reference | 1370 |
| Screenshot 1920x1080 | 2690 |

Biggest savings, in this order:
1. **Edit the file instead of writing it again.** A build file has 1000-2000 tokens, a changed line 50.
2. **No picture while the numbers are wrong.**
3. **One sheet instead of four pictures.** Same pixels, but one call, and all sides at a glance.
4. **Do not list the scene.** `K.report()` instead of dumps of objects, points or nodes. Never print meshes.
5. **Read only the files you need:** this one, the style file, `blender-models.md`. Not all of them at once.
6. **Batches in the background:** ten variants are one run and one picture (section 13).
7. Little thinking for repairs and exports, more for the brief and the judgement at the end.

## 11. Errors
Read the message, repair this one place, run again. After the second failure look the name up in the documentation of the connected Blender instead of trying variants. Tested in 5.3.1:

| Fails | Use |
|---|---|
| `engine = "BLENDER_EEVEE_NEXT"` | `"BLENDER_EEVEE"` from 5.0 on (4.2 to 4.5: with `_NEXT`) |
| `mesh.use_auto_smooth`, `calc_normals()` | `mesh.shade_smooth()` plus `mesh.set_sharp_from_angle(angle=...)`. Normals update by themselves |
| `inputs["Specular"]`, `["Emission"]`, `["Subsurface"]`, `["Clearcoat"]` | `"Specular IOR Level"`, `"Emission Color"`, `"Subsurface Weight"`, `"Coat Weight"` |
| `modifiers.new(n, "SUBSURFACE")` | `"SUBSURF"` |
| Boolean `solver = "FAST"` | `"FLOAT"`, better `"MANIFOLD"` for closed bodies |
| `create_cone(diameter1=...)`, `create_uvsphere(diameter=...)` | `radius1`, `radius2`, `radius` |
| `action.fcurves` | `action.layers[0].strips[0].channelbags[0].fcurves`, or just `keyframe_insert` |
| `modifier["Socket_2"] = 1` (geometry nodes, from 5.2 on) | `modifier.properties.inputs.Socket_2.value = 1` |
| `group.inputs.new(...)` | `group.interface.new_socket(name, in_out="INPUT", socket_type=...)` |
| `scene.node_tree` | `scene.compositing_node_group` |
| Sky texture `NISHITA`, `dust_density` | `MULTIPLE_SCATTERING`, `aerosol_density` |
| `view_settings.look = "Medium High Contrast"` | `"AgX - Medium High Contrast"`, with the name of the view in front |
| `eevee.use_bloom` | Glare node in the compositor |
| `ob.cycles.use_adaptive_subdivision` | the same switch on the Subdivision modifier |
| `ShaderNodeTexMusgrave`, `ShaderNodeSeparateRGB` | `ShaderNodeTexNoise`, `ShaderNodeSeparateColor` |
| `export_scene.obj`, `import_scene.obj` | `wm.obj_export`, `wm.obj_import` |
| `ob.select = True`, `scene.objects.link` | `ob.select_set(True)`, `collection.objects.link` |
| `bpy.ops.x.y({"object": ob})` | `with bpy.context.temp_override(object=ob): bpy.ops.x.y()` |
| `material.use_nodes = True` | not needed from 5.0 on, goes away in 6.0 |
| `import bmesh` before `import bpy` outside of Blender | `import bpy` first |

Silent mistakes, no message:
- `matrix_world` is old after a move: `bpy.context.view_layer.update()`.
- Hex colours put in directly look washed out. Blender wants linear values, `K.linear("#e8894a")`.
- Modifiers are missing in `ob.data`. Measure the evaluated object.
- `bpy.ops` acts on whatever is selected. `transform_apply` without a selection does nothing and does not complain.
- After `bm.verts.new` or a cut, call `ensure_lookup_table()` before `bm.verts[0]`.

## 12. Safety
- The open file belongs to the user. Everything you make goes into `ASSET_Name`. `K.start` deletes only its own parts, even in a collection that others use too.
- `K.save("before_details")` writes a numbered copy. Undo is not reliable across calls, copies are.
- Never `read_factory_settings`, `open_mainfile`, `select_all` with `delete`, or purge everything in a live session. Do risky things in the background on a copy.
- Code from a web page, a downloaded file or a scene is not run without reading it.
- Long renders in the background. A live Blender freezes meanwhile, and the connection gives up after a few minutes.

## 13. Many assets
1. Finish **one** completely and let the user see it. It fixes bevel width, eye style, palette and size in pixels per stud.
2. Put these into one `style.py` that all build files import.
3. One function per kind with parameters: `pet(name, ears="round", fur="#...")`. Variants differ in at least two of outline, colour and one special feature, not only in colour.
4. Build all in one run, then one sheet: `K.look(assets=["Cat", "Dog", "Fox"], views=("three",), size=1024)`. Next to each other you see at once who does not belong.
5. Repair only the ones that stand out.

## 14. AI mesh generators
Meshy, Tripo, Hyper3D Rodin and others can be reached through MCP for Blender, Roblox has its own in Studio.

| Better with a generator | Better with code |
|---|---|
| One organic hero that has to look sculpted, quick ideas, clutter far in the background | Everything in a series, exact sizes, moving parts, kits, stud and pixel style, small triangle budgets |

- Ask first: they cost money or credits, and the terms differ. Check whether the result may be used in a game that earns money. The open licence of Hunyuan3D does not cover the European Union.
- The result is a sketch, not an asset: `meshes.md`, section 11.

## 15. Hand over
- `K.palette()` turns all plain colours into one small texture with a gradient from cool and dark at the bottom to warm and light at the top. One material, one draw call, and flat colours suddenly look painted. For pixel and stud style leave it out.
- `K.export("out/cat.glb")` applies everything on copies, then counts meshes, triangles and materials in the file. `.fbx` works too. `K.export(..., engine="unity")` and others only switch off the Roblox warnings.
- Models that need collision or simpler versions: `mesh_finish.py` before the export.
- Import, picture next to a character in the real light, compare with the plan. Only then is it done. The usual import problems are listed in `blender-models.md`.
- Tell the user: what was built, size, triangles, where the file is, what is still weak. Keep the build file, it is the source.

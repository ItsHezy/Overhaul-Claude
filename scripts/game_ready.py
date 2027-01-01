"""From a detailed model to a light one for games: same look, a hundredth of the triangles. For Blender 4.5 and newer.

    import sys; sys.path.insert(0, "<skill>/scripts")
    from game_ready import *
    parts = [body, knob, handle, screw1, ...]                  the finished detailed model, with its materials
    light = lighten(parts, budget=12000)                       light copy. Small parts go into the texture, hidden faces go away
    unfold(light, size=1024, important={"Body": 1.4})          one set of UVs for all, islands straight in the picture
    maps = bake(parts, light, "out/radio", size=1024)          colour, normal, roughness, metalness. Four times bigger, then shrunk
    compare(parts, light, "compare.png")                       same camera, same light, and the three worst places enlarged
    save(light, "out/radio.fbx")                               one mesh, one material. Or .glb

The budget counts for the WHOLE model, after all modifiers. The detailed parts stay untouched, the light ones get "_light" behind their name.
Best quality: build the light parts yourself with your own build file (fewer segments, no small parts), then
`adopt(parts, light)` tells which detailed parts belong to which light one, and unfold, bake, compare go on as above.
What stays real geometry: everything you can see in the outline. The rest is light on a surface, and a normal map can do that.
"""
import math
import os

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

SHARP = 50          # degrees. Harder edges get a hard edge and a border in the UVs, softer ones are shaded round
PIXEL_VIEW = 1150   # the model fills this many pixels when it is seen big. 1150 of 1920 is an object in the hand of the player
NEW = bpy.app.version >= (5, 0)


# small helpers ----------------------------------------------------------------------------------------------------
def _world_mesh(ob):
    """What the object really looks like, with all modifiers, in world space."""
    graph = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
    me.transform(ob.matrix_world)
    if ob.matrix_world.determinant() < 0:
        me.flip_normals()
    return me


def _count(me):
    me.calc_loop_triangles()
    return len(me.loop_triangles)


def _points(me):
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)


def _tree(me):
    me.calc_loop_triangles()
    tri = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", tri)
    return BVHTree.FromPolygons(_points(me).tolist(), tri.reshape(-1, 3).tolist())


def _sample(me, most=2500):
    co = _points(me)
    return co[:: max(1, len(co) // most)]


def _far(points, tree, share=0.985):
    """Distance that nearly all points keep to a surface."""
    if not len(points):
        return 0.0
    d = [tree.find_nearest(Vector(p))[3] for p in points]
    return float(np.quantile([x if x is not None else 0.0 for x in d], share))


def _length(parts):
    pts = np.concatenate([np.array([o.matrix_world @ Vector(c) for c in o.bound_box]) for o in parts])
    return float((pts.max(0) - pts.min(0)).max())


def _collection(name):
    c = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(c)
    return c


# 1 the light model ------------------------------------------------------------------------------------------------
def _steps(me, length):
    """The same part with fewer and fewer triangles, and how far each version is away from the original."""
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=length * 2e-6)
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(0.8), verts=bm.verts, edges=bm.edges)   # flat faces cost nothing
    bmesh.ops.triangulate(bm, faces=bm.faces)
    base = bpy.data.meshes.new("step")
    bm.to_mesh(base)
    bm.free()
    points, original = _sample(me), _tree(me)
    n = _count(base)
    out = [(n, _far(_sample(base), original), base)]
    ob = bpy.data.objects.new("step", base)
    bpy.context.scene.collection.objects.link(ob)
    m = ob.modifiers.new("less", "DECIMATE")
    m.use_collapse_triangulate = True
    want = min(n, 60000) / 1.5
    while want >= 12:
        m.ratio = want / n
        bpy.context.view_layer.update()
        less = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        got = _count(less)
        if got < 4 or (len(out) > 1 and got >= out[-1][0]):
            bpy.data.meshes.remove(less)
            break
        out.append((got, max(_far(points, _tree(less)), _far(_sample(less), original)), less))
        want /= 1.35
    bpy.data.objects.remove(ob)
    return out


def _stands_out(me, others):
    """How high a part rises above everything else. A flat screw head hardly does, a lever does."""
    best = 0.0
    for p in _sample(me, 400):
        near = min((t.find_nearest(Vector(p)) for t in others), key=lambda r: r[3] if r[3] is not None else 9e9, default=(None,) * 4)
        if near[3] is None:
            return 9e9
        if (Vector(p) - near[0]).dot(near[1]) > 0:
            best = max(best, near[3])
    return best


def lighten(parts, budget=12000, keep=(), pixels=3.0):
    """Light copy of the model. All parts share one tolerance, so triangles go where the outline needs them.

    `pixels`: parts that rise less than this above their neighbours become texture. `keep`: names that always stay geometry.
    """
    parts = [o for o in parts if o.type == "MESH"]
    length = _length(parts)
    meshes = {o: _world_mesh(o) for o in parts}
    heavy = {o: _count(meshes[o]) for o in parts}
    trees = {o: _tree(meshes[o]) for o in parts}
    limit = pixels * length / PIXEL_VIEW
    flat = []
    for o in sorted(parts, key=lambda o: max(o.dimensions)):
        if o.name in keep or max(o.dimensions) > length * 0.12:
            continue
        rest = [trees[p] for p in parts if p != o and p not in flat and max(p.dimensions) > max(o.dimensions)]
        if rest and _stands_out(meshes[o], rest) < limit:
            flat.append(o)
    solid = [o for o in parts if o not in flat]
    steps = {o: _steps(meshes[o], length) for o in solid}

    def choose(error):
        return {o: min((s for s in steps[o] if s[1] <= error), key=lambda s: s[0], default=steps[o][0]) for o in solid}
    low, high = 0.0, length * 0.1
    for _ in range(40):
        middle = (low + high) / 2
        if sum(s[0] for s in choose(middle).values()) > budget * 1.03:                       # hidden faces still go away
            low = middle
        else:
            high = middle
    picked = choose(high)
    home, light = _collection("light"), []
    for o in solid:
        n, error, me = picked[o]
        ob = bpy.data.objects.new(o.name + "_light", me.copy())
        home.objects.link(ob)
        ob["from"] = o.name
        ob["error"] = error
        light.append(ob)
    adopt(parts, light, quiet=True)
    gone = drop_hidden(light)
    for ob in light:
        _shade(ob.data)
    print("== LIGHT MODEL ==")
    total = sum(_count(o.data) for o in light)
    print(f"  {sum(heavy.values()):,} triangles -> {total:,} of {budget:,}. Outline off by at most {high * PIXEL_VIEW / length:.1f} pixels when seen big")
    for ob in sorted(light, key=lambda o: -_count(o.data))[:14]:
        src = bpy.data.objects[ob["from"].split("|")[0]]
        print(f"  {src.name}: {heavy[src]:,} -> {_count(ob.data):,}, off by {ob['error'] * PIXEL_VIEW / length:.1f} px")
    if flat:
        print(f"  only in the texture ({len(flat)}): {', '.join(o.name for o in flat[:16])}{' ...' if len(flat) > 16 else ''}")
    if gone:
        print(f"  {gone} triangles removed that nobody can see")
    if high * PIXEL_VIEW / length > 4:
        print("- the budget is too tight for this shape, the outline gets corners. Raise it, or rebuild the worst parts by hand")
    for o in solid:
        for s in steps[o]:
            bpy.data.meshes.remove(s[2])
    for me in meshes.values():
        bpy.data.meshes.remove(me)
    return light


def adopt(parts, light, quiet=False):
    """Decides which detailed parts are baked onto which light one. Needed when you built the light parts yourself."""
    trees = {l: _tree(_world_mesh(l)) for l in light}
    lists = {l: [n for n in str(l.get("from", "")).split("|") if n] for l in light}
    taken = {n for v in lists.values() for n in v}
    for o in parts:
        if o.type != "MESH" or o.name in taken:
            continue
        points = _sample(_world_mesh(o), 200)
        near = {l: float(np.mean([t.find_nearest(Vector(p))[3] or 0 for p in points])) for l, t in trees.items()}
        lists[min(near, key=near.get)].append(o.name)
    for l, names in lists.items():
        l["from"] = "|".join(names)
        if not quiet:
            print(f"  {l.name} <- {', '.join(names) or 'NOTHING, this part stays without detail'}")


def drop_hidden(light, rays=40):
    """Removes faces that cannot be seen from anywhere outside, such as those inside of other parts."""
    trees = [_tree(_world_mesh(o)) for o in light]
    length = _length(light)
    lift = length * 2e-4
    sphere = []
    for i in range(rays):
        z = 1 - (i + 0.5) / rays
        ring = math.sqrt(1 - z * z)
        sphere.append(Vector((ring * math.cos(i * 2.399963), ring * math.sin(i * 2.399963), z)))
    gone = 0
    for ob in light:
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bm.faces.ensure_lookup_table()
        dead = []
        for f in bm.faces:
            turn = f.normal.to_track_quat("Z", "Y")
            spots = [f.calc_center_median()] + [f.calc_center_median().lerp(v.co, 0.85) for v in f.verts]
            if all(any(t.ray_cast(ob.matrix_world @ s + f.normal * lift, turn @ ray)[0] for t in trees) for s in spots for ray in sphere):
                dead.append(f)
        if len(dead) < len(bm.faces):
            gone += len(dead)
            bmesh.ops.delete(bm, geom=dead, context="FACES")
            bm.to_mesh(ob.data)
        bm.free()
    return gone


def _shade(me):
    for p in me.polygons:
        p.use_smooth = True
    me.set_sharp_from_angle(angle=math.radians(SHARP))


# 2 UVs ------------------------------------------------------------------------------------------------------------
def unfold(light, size=1024, important=None, gap=None):
    """One UV layout for all parts. Long islands lie straight, because a thin line that runs slightly tilted across pixels turns into dashes.

    `important`: more pixels for what the player looks at, {"Body": 1.4}, less for the underside, {"Feet": 0.5}.
    """
    gap = gap or max(3, size // 170)
    view = bpy.context.view_layer
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for ob in light:
        me = ob.data
        while len(me.uv_layers) > 1:
            me.uv_layers.remove(me.uv_layers[-1])
        if not me.uv_layers:
            me.uv_layers.new(name="UVMap")
        ob.select_set(True)
    view.objects.active = light[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(62), island_margin=0.0)
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode="OBJECT")
    for name, factor in (important or {}).items():
        for ob in light:
            if ob.name.startswith(name):
                uv = np.empty(len(ob.data.loops) * 2, np.float32)
                ob.data.uv_layers.active.data.foreach_get("uv", uv)
                ob.data.uv_layers.active.data.foreach_set("uv", uv * factor)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(rotate=True, rotate_method="AXIS_ALIGNED", scale=True, margin_method="FRACTION", margin=gap / size, shape_method="CONCAVE")
    bpy.ops.object.mode_set(mode="OBJECT")
    flat = real = 0.0
    for ob in light:
        me = ob.data
        _hard_borders(me)
        me.calc_loop_triangles()
        uv = np.empty(len(me.loops) * 2, np.float32)
        me.uv_layers.active.data.foreach_get("uv", uv)
        t = np.array([t.loops for t in me.loop_triangles])
        if len(t):
            a, b, c = (uv.reshape(-1, 2)[t[:, k]] for k in range(3))
            flat += float(np.abs((b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0]).sum() / 2)
            real += sum(t.area for t in me.loop_triangles)
    length = _length(light)
    dense = size * math.sqrt(flat / max(real, 1e-12))
    print(f"== UV ==\n  {flat:.0%} of the picture used, {dense * length:.0f} pixels along the whole model")
    if dense * length < PIXEL_VIEW * 0.4:
        print(f"- fine from a few metres, soft when the player holds it in front of the camera ({PIXEL_VIEW} pixels there). For that size={size * 2}, or two materials")
    return light


def _hard_borders(me):
    """A hard edge without a UV border gives a dark line. So only edges that are borders may stay hard."""
    uv = me.uv_layers.active.data
    sides = {}
    for p in me.polygons:
        loops = list(p.loop_indices)
        for i, l in enumerate(loops):
            n = loops[(i + 1) % len(loops)]
            a, b = me.loops[l].vertex_index, me.loops[n].vertex_index
            pair = (uv[l].uv.to_tuple(5), uv[n].uv.to_tuple(5))
            sides.setdefault((min(a, b), max(a, b)), []).append(pair if a < b else pair[::-1])
    sharp = me.attributes.get("sharp_edge")
    for e in me.edges:
        s = sides.get(tuple(sorted(e.vertices)), [])
        border = len(s) != 2 or s[0] != s[1]
        e.use_seam = border
        if sharp and e.use_edge_sharp and not border:
            e.use_edge_sharp = False


# 3 bake -----------------------------------------------------------------------------------------------------------
def _output(tree):
    return tree.get_output_node("CYCLES") or next((n for n in tree.nodes if n.type == "OUTPUT_MATERIAL"), None)


def _channel(mat, what):
    """Copy of a material that shines with one of its own values, so the bake is exact and has no light in it."""
    m = mat.copy() if mat else bpy.data.materials.new("empty")
    if not m.node_tree:
        m.use_nodes = True
    t = m.node_tree
    out = _output(t) or t.nodes.new("ShaderNodeOutputMaterial")
    shader = out.inputs["Surface"].links[0].from_node if out.inputs["Surface"].links else None
    if shader and shader.type != "BSDF_PRINCIPLED":
        shader = next((n for n in t.nodes if n.type == "BSDF_PRINCIPLED"), shader)
    glow = t.nodes.new("ShaderNodeEmission")

    def feed(names, to, rest):
        s = next((shader.inputs[n] for n in names if shader and n in shader.inputs), None)
        if s is None:
            to.default_value = rest
        elif s.is_linked:
            t.links.new(s.links[0].from_socket, to)
        else:
            to.default_value = s.default_value
    if what == "Color":
        feed(("Base Color", "Color"), glow.inputs["Color"], (0.5, 0.5, 0.5, 1))
    elif what == "Data":                                                    # roughness, metalness, and 1 = the ray has found something
        c = t.nodes.new("ShaderNodeCombineColor")
        feed(("Roughness",), c.inputs[0], 0.6)
        feed(("Metallic",), c.inputs[1], 0.0)
        c.inputs[2].default_value = 1
        t.links.new(c.outputs[0], glow.inputs["Color"])
    else:
        glow.inputs["Color"].default_value = (1, 1, 1, 1)
    t.links.new(glow.outputs[0], out.inputs["Surface"])
    return m


def _groups(light, reach):
    """Parts whose boxes do not touch are baked together, neighbours one after the other. So no ray catches the wrong part."""
    boxes = {}
    for o in light:
        p = np.array([o.matrix_world @ Vector(c) for c in o.bound_box])
        boxes[o] = (p.min(0) - reach, p.max(0) + reach)
    groups = []
    for o in sorted(light, key=lambda o: -max(o.dimensions)):
        for g in groups:
            if all((boxes[o][0] > boxes[q][1]).any() or (boxes[q][0] > boxes[o][1]).any() for q in g):
                g.append(o)
                break
        else:
            groups.append([o])
    return groups


def _joined(objects, home):
    """One mesh from several light parts, cut open at hard edges. Then rays start straight from every face and details stay where they are."""
    bm = bmesh.new()
    for o in objects:
        me = _world_mesh(o)
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
    bmesh.ops.triangulate(bm, faces=bm.faces, quad_method="BEAUTY", ngon_method="BEAUTY")
    bm.verts.ensure_lookup_table()
    bm.normal_update()
    even = [v.normal.copy() for v in bm.verts]
    mark = bm.verts.layers.int.new("origin")
    for i, v in enumerate(bm.verts):
        v[mark] = i
    hard = [e for e in bm.edges if not e.smooth]
    if hard:
        bmesh.ops.split_edges(bm, edges=hard)
    bm.verts.index_update()
    origin = [v[mark] for v in bm.verts]
    me = bpy.data.meshes.new("bake")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("bake", me)
    home.objects.link(ob)
    return ob, [even[i] for i in origin]


def bake(parts, light, path, size=1024, over=None, samples=None, normal="opengl"):
    """Maps of the detailed parts on the UVs of the light ones. `path` without ending: out/radio gives radio_Color.png and so on.

    Bakes `over` times bigger and shrinks, or fine lines become dashed: over=1 for a first look, 4 for the final one.
    Every part gets rays only against its own detail, straight from its faces, so nothing moves sideways.
    `normal="directx"` for Unreal.
    """
    over = over or max(1, min(4, 4096 // size))
    big = size * over
    samples = samples or {1: 6, 2: 2}.get(over, 1)                          # `over` already averages up to 16 points per pixel
    path = bpy.path.abspath(str(path))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    length = _length(parts)
    for l in light:
        if "from" not in l:
            adopt(parts, light)
            break
    home_scene = bpy.context.window.scene if bpy.context.window else bpy.context.scene
    before = {k: set(getattr(bpy.data, k)) for k in ("meshes", "materials", "images", "objects", "node_groups")}
    sc = bpy.data.scenes.new("bake_tmp")
    layer = sc.view_layers[0]
    sc.render.engine = "CYCLES"
    sc.cycles.use_denoising = False
    sc.render.use_persistent_data = True
    if home_scene.render.engine == "CYCLES":
        sc.cycles.device = home_scene.cycles.device
    sc.view_settings.view_transform = "Standard"
    names = {n for l in light for n in str(l["from"]).split("|") if n}
    detail = {}
    for n in names:                                                         # copies stay in place: wear zones and dirt in corners need that
        src = bpy.data.objects[n]
        graph = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(src.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
        c = bpy.data.objects.new("detail_" + n, me)
        c.matrix_world = src.matrix_world.copy()
        sc.collection.objects.link(c)
        detail[n] = (c, list(me.materials))
    for o in home_scene.objects:                                            # empties that materials point to
        if o.type == "EMPTY":
            sc.collection.objects.link(o)
    trees = {n: _tree(_world_mesh(bpy.data.objects[n])) for n in names}
    total = {k: np.zeros((big, big, 3), np.float32) for k in ("Color", "Data", "Normal")}
    island = np.zeros((big, big), bool)
    owner = np.full((big, big), -1, np.int16)
    miss = {}
    groups = _groups(light, length * 0.004)

    def picture(ob, noncolour=True):
        im = bpy.data.images.new("bake", big, big, alpha=False, float_buffer=True)
        im.colorspace_settings.name = "Non-Color"
        m = bpy.data.materials.new("bake")
        if not m.node_tree:
            m.use_nodes = True
        node = m.node_tree.nodes.new("ShaderNodeTexImage")
        node.image = im
        m.node_tree.nodes.active = node
        return im, m

    def run(ob, sources, what, cage=None, reach=0.0):
        im, m = picture(ob)
        ob.data.materials.clear()
        ob.data.materials.append(m)
        ob.data.polygons.foreach_set("material_index", np.zeros(len(ob.data.polygons), np.int32))
        sc.cycles.samples = 1 if what == "Normal" else samples
        for o in sc.objects:
            o.select_set(o == ob or o in sources, view_layer=layer)
        layer.objects.active = ob
        settings = dict(type="NORMAL" if what == "Normal" else "EMIT", margin=0, use_clear=True, target="IMAGE_TEXTURES")
        if what == "Normal":
            settings.update(normal_space="TANGENT", normal_r="POS_X", normal_g="POS_Y", normal_b="POS_Z")
        if sources:
            settings.update(use_selected_to_active=True, cage_extrusion=reach, max_ray_distance=reach * 2.5, use_cage=bool(cage), cage_object=cage.name if cage else "")
        chosen = [*sources, ob]
        with bpy.context.temp_override(scene=sc, view_layer=layer, object=ob, active_object=ob, selected_objects=chosen, selected_editable_objects=chosen):
            bpy.ops.object.bake(**settings)
        px = np.empty(big * big * 4, np.float32)
        im.pixels.foreach_get(px)
        bpy.data.images.remove(im)
        return px.reshape(big, big, 4)[..., :3]

    def dress(what):
        made = {}
        for c, mats in detail.values():
            index = np.empty(len(c.data.polygons), np.int32)
            c.data.polygons.foreach_get("material_index", index)
            c.data.materials.clear()
            for m in mats or [None]:
                if m not in made:
                    made[m] = _channel(m, what) if what != "Normal" else (m.copy() if m else bpy.data.materials.new("empty"))
                c.data.materials.append(made[m])
            c.data.polygons.foreach_set("material_index", index)

    try:
        work = []
        for k, g in enumerate(groups):
            ob, even = _joined(g, sc.collection)
            src = [detail[n][0] for l in g for n in str(l["from"]).split("|") if n]
            reach = 0.0
            for l in g:
                own = [n for n in str(l["from"]).split("|") if n]
                pts = _sample(_world_mesh(l), 600)
                away = [min((trees[n].find_nearest(Vector(p))[3] or 0) for n in own) for p in pts] if own else [0]
                reach = max(reach, float(np.quantile(away, 0.99)))
                for n in own[1:]:                                           # screws and other parts that only live in the texture
                    t = _tree(_world_mesh(l))
                    reach = max(reach, max((t.find_nearest(Vector(p))[3] or 0) for p in _sample(_world_mesh(bpy.data.objects[n]), 200)))
            reach = reach * 1.4 + length * 0.0015
            cage = bpy.data.objects.new("cage", ob.data.copy())
            sc.collection.objects.link(cage)
            for v, n in zip(cage.data.vertices, even):
                v.co += n * reach
            cage.hide_render = True
            for o in (ob, cage):
                o.visible_shadow = o.visible_diffuse = o.visible_glossy = False
            mask = _covered(ob.data, big)
            island |= mask
            owner[mask] = k
            work.append((g, ob, cage, src, reach, mask))
        found, left = [None] * len(work), [None] * len(work)
        for what in ("Data", "Color", "Normal"):
            dress(what)
            for k, (g, ob, cage, src, reach, mask) in enumerate(work):
                others = [w[1] for w in work if w[1] != ob] + [w[2] for w in work]
                for o in others:
                    o.hide_render = True
                ob.hide_render = False
                straight = run(ob, src, what, None, reach)                  # straight from the face: nothing moves
                if what == "Data":
                    found[k] = straight[..., 2] > 0.5
                    holes = mask & ~found[k]                                # rays past a rounded edge, a thin strip beside hard edges
                    left[k] = holes & ~_grow(found[k] & mask, over * 5)
                holes = mask & ~found[k]
                if left[k].sum() > 0.003 * mask.sum():                      # more than a strip: a second time from an even cage
                    round_ = run(ob, src, what, cage, reach)
                    straight[holes] = round_[holes]
                    if what == "Data":
                        lost = holes & ~(round_[..., 2] > 0.5)
                        miss[k] = (lost.sum() / max(mask.sum(), 1), [l.name for l in g])
                        straight[lost] = (0.6, 0, 0)
                elif holes.any():
                    straight = _fill(straight, found[k] & mask, holes, over * 5)
                total[what][mask] = straight[mask]
    finally:
        for o in list(sc.collection.objects):
            sc.collection.objects.unlink(o)
        bpy.data.scenes.remove(sc)
        for k, old in before.items():
            for item in [i for i in getattr(bpy.data, k) if i not in old]:
                getattr(bpy.data, k).remove(item)

    weight = _shrink(island[..., None].astype(np.float32), over)
    cover = weight[..., 0] > 1e-4
    colour = _shrink(total["Color"] * island[..., None], over) / np.maximum(weight, 1e-6)
    data = _shrink(total["Data"] * island[..., None], over) / np.maximum(weight, 1e-6)
    n = (total["Normal"] * 2 - 1) * island[..., None]
    n = _shrink(n, over)
    long = np.linalg.norm(n, axis=-1, keepdims=True)
    flat = 1 - np.clip(long / np.maximum(weight, 1e-6), 0, 1)               # lost bumps make a surface rougher, or it glitters from afar
    n = np.where(long > 1e-5, n / np.maximum(long, 1e-6), (0, 0, 1))
    rough = np.clip(np.sqrt(np.clip(data[..., :1], 0, 1) ** 2 + 0.35 * flat), 0, 1)
    if normal == "directx":
        n[..., 1] *= -1
    maps = {}
    encoded = np.where(colour <= 0.0031308, colour * 12.92, 1.055 * np.maximum(colour, 1e-9) ** (1 / 2.4) - 0.055)
    for name, px in (("Color", encoded), ("Normal", n * 0.5 + 0.5), ("Roughness", rough.repeat(3, -1)), ("Metalness", data[..., 1:2].repeat(3, -1))):
        maps[name] = _write_map(f"{path}_{name}.png", _bleed(np.clip(px, 0, 1), cover), name == "Color")
    print("== BAKE ==")
    print(f"  {big} pixels shrunk to {size}, {len(groups)} rounds for {len(light)} parts, maps in {os.path.dirname(os.path.abspath(path))}")
    for share, who in sorted(miss.values(), reverse=True)[:4]:
        if share > 0.004:
            print(f"- {share:.1%} of {', '.join(who[:4])} found no detail behind it and stays plain: a light part is bigger than the detailed one there")
    _wear(light, maps, os.path.basename(path))
    return maps


def _covered(me, side):
    """Which pixels of the picture belong to this mesh."""
    me.calc_loop_triangles()
    uv = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers.active.data.foreach_get("uv", uv)
    out = np.zeros((side, side), bool)
    for t in uv.reshape(-1, 2)[np.array([t.loops for t in me.loop_triangles])] * side:
        (ax, ay), (bx, by), (cx, cy) = t.tolist()
        area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
        x0, x1 = max(0, int(min(ax, bx, cx))), min(side, math.ceil(max(ax, bx, cx)))
        y0, y1 = max(0, int(min(ay, by, cy))), min(side, math.ceil(max(ay, by, cy)))
        if abs(area) < 1e-9 or x1 <= x0 or y1 <= y0:
            continue
        x, y = np.arange(x0, x1)[None] + 0.5, np.arange(y0, y1)[:, None] + 0.5
        u = ((x - ax) * (cy - ay) - (y - ay) * (cx - ax)) / area
        v = ((bx - ax) * (y - ay) - (by - ay) * (x - ax)) / area
        out[y0:y1, x0:x1] |= (u >= 0) & (v >= 0) & (u + v <= 1)
    return out


def _shrink(a, k):
    return a.reshape(a.shape[0] // k, k, a.shape[1] // k, k, -1).mean((1, 3)) if k > 1 else a


def _spread(px, done, steps, stop=None):
    """Lets colours grow into the pixels around them."""
    for _ in range(steps):
        s, n = np.zeros_like(px), np.zeros(done.shape, np.float32)
        for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
            d = np.roll(done, step, axis)
            s += np.roll(px, step, axis) * d[..., None]
            n += d
        new = ~done & (n > 0)
        if not new.any() or (stop is not None and not (stop & ~done).any()):
            break
        px[new] = s[new] / n[new][:, None]
        done |= new
    return px, done


def _grow(mask, steps):
    m = mask.copy()
    for _ in range(steps):
        m[1:] |= m[:-1].copy()
        m[:-1] |= m[1:].copy()
        m[:, 1:] |= m[:, :-1].copy()
        m[:, :-1] |= m[:, 1:].copy()
    return m


def _fill(px, known, holes, steps):
    """Thin strips without a hit take over what lies next to them. Works in pieces, the pictures are large."""
    rows = np.flatnonzero(holes.any(1))
    if not len(rows):
        return px
    y0, y1 = max(0, rows[0] - steps), rows[-1] + steps + 1
    cols = np.flatnonzero(holes.any(0))
    x0, x1 = max(0, cols[0] - steps), cols[-1] + steps + 1
    part, _ = _spread(px[y0:y1, x0:x1].copy(), known[y0:y1, x0:x1].copy(), steps, holes[y0:y1, x0:x1])
    h = holes[y0:y1, x0:x1]
    px[y0:y1, x0:x1][h] = part[h]
    return px


def _bleed(px, cover):
    """Fills the space around the islands with their own colours, or seams shine through from a distance."""
    px, done = _spread(px.copy(), cover.copy(), max(8, px.shape[0] // 48))
    if cover.any():
        px[~done] = px[cover].mean(0)
    return px


def _write_map(path, px, colour):
    h, w = px.shape[:2]
    im = bpy.data.images.new(os.path.basename(path), w, h, alpha=False)
    im.colorspace_settings.name = "sRGB" if colour else "Non-Color"
    out = np.ones((h, w, 4), np.float32)
    out[..., :3] = px
    im.pixels.foreach_set(out.ravel())
    im.filepath_raw, im.file_format = path, "PNG"
    im.save()
    bpy.data.images.remove(im)
    return path


def _wear(light, maps, name):
    """The light parts put on their new material: one for all."""
    m = bpy.data.materials.new(name + "_game")
    if not m.node_tree:
        m.use_nodes = True
    t = m.node_tree
    b = next(n for n in t.nodes if n.type == "BSDF_PRINCIPLED")
    for key, to in (("Color", "Base Color"), ("Roughness", "Roughness"), ("Metalness", "Metallic"), ("Normal", "Normal")):
        node = t.nodes.new("ShaderNodeTexImage")
        node.image = bpy.data.images.load(maps[key], check_existing=False)
        node.image.colorspace_settings.name = "sRGB" if key == "Color" else "Non-Color"
        value = node.outputs["Color"]
        if key == "Normal":
            bump = t.nodes.new("ShaderNodeNormalMap")
            t.links.new(value, bump.inputs["Color"])
            value = bump.outputs["Normal"]
        t.links.new(value, b.inputs[to])
    for l in light:
        l.data.materials.clear()
        l.data.materials.append(m)
        l.data.polygons.foreach_set("material_index", np.zeros(len(l.data.polygons), np.int32))
    return m


# 4 compare --------------------------------------------------------------------------------------------------------
def compare(parts, light, path, samples=64, worst=3):
    """Both models with the same camera and the same light in one picture, below them the places where they differ most, enlarged.

    Uses the camera and the light of the scene. Without them render_kit.py sets up a neutral studio.
    """
    import render_kit as R
    from blender_kit import _write
    sc = bpy.context.scene
    lamps = any(o.type == "LIGHT" for o in sc.objects)
    if not sc.camera or not lamps:
        for l in light:
            l.hide_render = True
        R.studio(1600, 900)
        R.backdrop()
        R.camera(parts, "hero", fill=0.8)
        R.lights("hero")
        R.expose()
    sc.cycles.samples, sc.cycles.use_denoising = samples, True
    sc.render.resolution_percentage = 100
    path = os.path.abspath(bpy.path.abspath(str(path)))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    hidden = {o: o.hide_render for o in (*parts, *light)}
    shots = []
    for show, hide in ((parts, light), (light, parts)):
        for o in show:
            o.hide_render = False
        for o in hide:
            o.hide_render = True
        sc.render.image_settings.file_format = "PNG"
        sc.render.filepath = path + ".part.png"
        bpy.ops.render.render(write_still=True)
        shots.append(R._pixels(path + ".part.png")[::-1, :, :3].copy())
    os.remove(path + ".part.png")
    for o, was in hidden.items():
        o.hide_render = was
    a, b = shots
    h, w = a.shape[:2]

    def soft(x):
        for axis in (0, 1):
            x = (np.roll(x, 1, axis) + x + np.roll(x, -1, axis)) / 3
        return x
    d = np.abs(soft(a) - soft(b)).mean(-1)
    box = max(16, w // 22)
    rows, cols = h // box, w // box
    blocks = d[: rows * box, : cols * box].reshape(rows, box, cols, box).mean((1, 3))
    print("== COMPARE ==")
    heavy_n = sum(_count(_world_mesh(o)) for o in parts)
    light_n = sum(_count(_world_mesh(o)) for o in light)
    print(f"  {heavy_n:,} against {light_n:,} triangles ({heavy_n / max(light_n, 1):.0f} times fewer), mean difference {d.mean() * 100:.2f}%")
    trees = {l: _tree(_world_mesh(l)) for l in light}
    places, left = [], blocks.copy()
    for _ in range(worst):
        r, c = np.unravel_index(np.argmax(left), left.shape)
        places.append((r, c, blocks[r, c]))
        left[max(0, r - 2): r + 3, max(0, c - 2): c + 3] = 0
    frame = [sc.camera.matrix_world @ v for v in sc.camera.data.view_frame(scene=sc)]
    eye = sc.camera.matrix_world.translation
    crop = box
    zoom = max(1, (w // worst - 8) // (crop * 2))
    strip = np.full((crop * zoom + 22, w, 3), 0.05, np.float32)
    for i, (r, c, v) in enumerate(places):
        u, t = (c + 0.5) * box / w, (r + 0.5) * box / h
        aim = frame[3].lerp(frame[0], u).lerp(frame[2].lerp(frame[1], u), t)
        hits = [(x[3], l.name) for l, tree in trees.items() for x in [tree.ray_cast(eye, (aim - eye).normalized())] if x[0]]
        who = min(hits)[1].replace("_light", "") if hits else "outline"
        print(f"- worst {i + 1}: {who}, at {u:.0%} from the left and {t:.0%} from the top, difference {v * 100:.0f}%")
        y0, x0 = int(np.clip((r + 0.5) * box - crop / 2, 0, h - crop)), int(np.clip((c + 0.5) * box - crop / 2, 0, w - crop))
        left_at = i * (w // worst)
        for k, s in enumerate((a, b)):
            big = s[y0:y0 + crop, x0:x0 + crop].repeat(zoom, 0).repeat(zoom, 1)
            strip[18:18 + crop * zoom, left_at + k * (crop * zoom + 2): left_at + k * (crop * zoom + 2) + crop * zoom] = big
        _write(strip, left_at + 2, 4, f"{who}: detailed / light")
    side = h > w * 0.8
    line = np.full((h, 4, 3) if side else (4, w, 3), 0.5, np.float32)
    for s, text in ((a, f"DETAILED {heavy_n} TRIANGLES"), (b, f"LIGHT {light_n} TRIANGLES")):
        _write(s, 14, 12, text, (1, 1, 1), 2)
    both = np.concatenate([a, line, b], 1 if side else 0)
    if strip.shape[1] != both.shape[1]:
        strip = np.concatenate([strip, np.full((strip.shape[0], both.shape[1] - strip.shape[1], 3), 0.05, np.float32)], 1)
    sheet = np.concatenate([both, strip], 0)
    im = bpy.data.images.new("compare", sheet.shape[1], sheet.shape[0], alpha=False)
    out = np.ones((*sheet.shape[:2], 4), np.float32)
    out[..., :3] = sheet[::-1]
    im.pixels.foreach_set(out.ravel())
    im.filepath_raw, im.file_format = path, "PNG"
    im.save()
    bpy.data.images.remove(im)
    if places[0][2] < 0.02:
        print("  no place stands out in numbers")
    print(f"  {path}. Look at it, above all at dashed lines, smears and corners in the outline")
    return places


# 5 file -----------------------------------------------------------------------------------------------------------
def save(light, path, limit=20000):
    """One mesh with one material. `limit` 20000 is what Roblox takes per mesh, 0 switches the warning off."""
    path = os.path.abspath(bpy.path.abspath(str(path)))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bm = bmesh.new()
    for l in light:
        me = _world_mesh(l)
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
    bmesh.ops.triangulate(bm, faces=bm.faces, quad_method="BEAUTY", ngon_method="BEAUTY")      # the same triangles as in the bake
    me = bpy.data.meshes.new(os.path.splitext(os.path.basename(path))[0])
    bm.to_mesh(me)
    bm.free()
    if light[0].data.materials:
        me.materials.append(light[0].data.materials[0])
    ob = bpy.data.objects.new(me.name, me)
    _collection("light").objects.link(ob)
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    if path.lower().endswith(".fbx"):
        bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"MESH"}, apply_scale_options="FBX_SCALE_UNITS", path_mode="COPY", embed_textures=True, bake_anim=False, add_leaf_bones=False, mesh_smooth_type="FACE")
    else:
        bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True, export_animations=False)
    n = _count(me)
    print(f"{path}: {n:,} triangles, {len(me.vertices):,} vertices, one material")
    if limit and n > limit:
        print(f"- over {limit:,} triangles in one mesh, Roblox refuses that. Split it or lighten() with a smaller budget")
    bpy.data.objects.remove(ob)
    return path

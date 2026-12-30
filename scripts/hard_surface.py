"""Hard surface tools for Blender 4.5 and newer: clean cuts, panel lines, vents, bolts, finish, relief from a height map.

Run the file once in Blender, or in background with a script that imports it, then use short calls:

    cut(body, cutter)                               subtract, "UNION" and "INTERSECT" too. Repairs nothing, says what is wrong
    panel_line(body, at=(0, 0, 1.2), axis="Z")      a groove all the way round, follows every bend of the body
    vent(body, at=(0, -1, 1), facing="-Y", size=(0.8, 0.4), slats=5)
    bolts(body, [(x, y, z), ...], facing="-Y", size=0.05)
    soften(body, 0.05)                              wide bevels on the big shape. Before panel lines and vents
    finish(body)                                    small bevels on all cuts, and normals. Last step before UVs
    relief(plane, "bricks_Height.png", 0.08, triangles=4000)     real geometry from a height map, for engines without displacement
    report(body, distance=6)                        widths in pixels at the usual distance, open edges, triangles

Sizes are Blender units: 1 = 1 stud for Roblox, 1 metre elsewhere. Order: big shapes, big cuts, soften, panel lines and vents, small parts, finish.
Wide bevels come before the small cuts, because the shortest edge in the mesh limits the width of all bevels made together.
Cutters are deleted after use, set KEEP_CUTTERS to look at them. Work on a copy if the original matters.
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

KEEP_CUTTERS = False
AXES = {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1), "-X": (-1, 0, 0), "-Y": (0, -1, 0), "-Z": (0, 0, -1)}


def _new(name, bm, like=None):
    mesh = bpy.data.meshes.new(name)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    ob = bpy.data.objects.new(name, mesh)
    (like.users_collection[0] if like and like.users_collection else bpy.context.scene.collection).objects.link(ob)
    if like and like.data.materials:
        mesh.materials.append(like.data.materials[0])
    return ob


def _apply(ob, modifier):
    """Applies one modifier without operators, so it also works in background mode and in any context."""
    others = [(m, m.show_viewport) for m in ob.modifiers if m != modifier]
    for m, _ in others:
        m.show_viewport = False
    graph = bpy.context.evaluated_depsgraph_get()
    graph.update()
    mesh = bpy.data.meshes.new_from_object(ob.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
    old = ob.data
    ob.modifiers.remove(modifier)
    ob.data = mesh
    mesh.name = old.name
    for m, shown in others:
        m.show_viewport = shown
    if old.users == 0:
        bpy.data.meshes.remove(old)


def _open_edges(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bad = sum(not e.is_manifold for e in bm.edges)
    bm.free()
    return bad


def _basis(facing):
    """Matrix whose Z looks along the given direction and whose Y is as upright as possible."""
    z = Vector(AXES[facing] if isinstance(facing, str) else facing).normalized()
    up = Vector((0, 0, 1)) if abs(z.z) < 0.9 else Vector((0, 1, 0))
    x = up.cross(z).normalized()
    return Matrix((x, z.cross(x), z)).transposed()


def cut(target, cutter, operation="DIFFERENCE", keep=None):
    """Closed bodies use the fast Manifold solver, everything else the exact one."""
    closed = not _open_edges(target) and not _open_edges(cutter)
    before = len(target.data.polygons)
    m = target.modifiers.new("cut", "BOOLEAN")
    m.operation, m.object = operation, cutter
    m.solver = "MANIFOLD" if closed else "EXACT"
    _apply(target, m)
    if not closed:
        print(f"- {target.name}: {_open_edges(target)} open edges, used the slow solver. Close the body first for clean cuts")
    if len(target.data.polygons) == before and operation == "DIFFERENCE":
        print(f"- {target.name}: the cut changed nothing. Does {cutter.name} touch it?")
    if not (KEEP_CUTTERS if keep is None else keep):
        bpy.data.objects.remove(cutter, do_unlink=True)
    else:
        cutter.display_type = "WIRE"
        cutter.hide_render = True
    return target


def _size(ob):
    corners = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    low = Vector(min(c[i] for c in corners) for i in range(3))
    high = Vector(max(c[i] for c in corners) for i in range(3))
    return low, high


def panel_line(target, at=(0, 0, 0), axis="Z", width=None, depth=None):
    """A slab minus a slightly thinner copy of the body leaves a ring. Subtracted, the ring becomes a groove of even depth."""
    low, high = _size(target)
    big = max(high - low)
    width = width or big * 0.012
    depth = depth or width * 1.2
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(Vector(at)) @ _basis(axis).to_4x4() @ Matrix.Diagonal((big * 3, big * 3, width, 1)), verts=bm.verts)
    slab = _new("panel_cutter", bm, target)
    bm = bmesh.new()
    bm.from_mesh(target.data)
    bm.transform(target.matrix_world)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=big * 1e-5)
    bm.normal_update()
    moves = []
    for v in bm.verts:  # inwards so far that every touching face moves by exactly the depth
        n = v.normal.copy()
        reach = min((max(n.dot(f.normal), 0.35) for f in v.link_faces), default=1)
        moves.append((v, n * (depth / reach)))
    for v, move in moves:
        v.co -= move
    core = _new("panel_core", bm, target)
    cut(slab, core, keep=False)
    return cut(target, slab)


def vent(target, at, facing="-Y", size=(1.0, 0.5), slats=5, depth=None):
    """A recess with slanted slats that belong to the same mesh."""
    basis = Matrix.Translation(Vector(at)) @ _basis(facing).to_4x4()
    wide, tall = size
    depth = depth or min(size) * 0.35
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.transform(bm, matrix=basis @ Matrix.Diagonal((wide, tall, depth * 2, 1)), verts=bm.verts)
    cut(target, _new("vent_cutter", bm, target))
    bm = bmesh.new()
    gap = tall / slats
    for i in range(slats):
        made = bmesh.ops.create_cube(bm, size=1)["verts"]
        place = Matrix.Translation((0, -tall / 2 + gap * (i + 0.5), -depth * 0.52)) @ Matrix.Rotation(math.radians(38), 4, "X")
        bmesh.ops.transform(bm, matrix=basis @ place @ Matrix.Diagonal((wide * 1.02, gap * 0.95, gap * 0.22, 1)), verts=made)
    return cut(target, _new("vent_slats", bm, target), "UNION")


def bolts(target, places, facing="-Y", size=0.05, sides=6):
    """Hexagon heads as one separate object. They sit on the surface, so they need no cut and can be left out far away."""
    bm = bmesh.new()
    turn = _basis(facing).to_4x4()
    for i, p in enumerate(places):
        made = bmesh.ops.create_cone(bm, cap_ends=True, segments=sides, radius1=size, radius2=size * 0.82, depth=size * 0.9)["verts"]
        bmesh.ops.transform(bm, matrix=Matrix.Translation(Vector(p)) @ turn @ Matrix.Rotation(i * 0.7, 4, "Z") @ Matrix.Translation((0, 0, size * 0.25)), verts=made)
    return _new(target.name + "_bolts", bm, target)


def _tidy(ob, big):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=big * 1e-5)
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(0.5), verts=bm.verts, edges=bm.edges)  # cuts leave pointless edges
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(ob.data)
    bm.free()


def soften(ob, width=None, segments=3, angle=30):
    """The bevels everybody sees. Without a value 2% of the size."""
    low, high = _size(ob)
    width = width or max(high - low) * 0.02
    _tidy(ob, max(high - low))
    b = ob.modifiers.new("Bevel", "BEVEL")
    b.width, b.segments, b.limit_method, b.angle_limit = width, segments, "ANGLE", math.radians(angle)
    b.use_clamp_overlap = True
    shortest = min((e.calc_length() for e in _edges(ob)), default=0)
    if shortest < width:
        print(f"- {ob.name}: an edge is only {shortest:.3f} long, so the bevels stay narrower than {width:.3f}. Soften before small cuts")
    _apply(ob, b)
    return ob


def finish(ob, width=None, segments=1, angle=30, apply=True):
    """Edges that catch light, big faces that stay flat. Without a value 0.5% of the size."""
    low, high = _size(ob)
    width = width or max(high - low) * 0.005
    _tidy(ob, max(high - low))
    b = ob.modifiers.new("Bevel", "BEVEL")
    b.width, b.segments, b.limit_method, b.angle_limit = width, segments, "ANGLE", math.radians(angle)
    b.miter_outer, b.harden_normals, b.use_clamp_overlap = "MITER_ARC", False, True
    b.face_strength_mode = "FSTR_ALL"  # tells the next modifier which faces are the real ones
    w = ob.modifiers.new("Normals", "WEIGHTED_NORMAL")
    w.mode, w.weight, w.keep_sharp, w.use_face_influence = "FACE_AREA", 100, False, True
    if apply:
        _apply(ob, b)
        _apply(ob, w)
    return ob


def relief(ob, image, height, triangles=4000, middle=0.5, uv=True):
    """Pushes a surface out by a height map and then removes every triangle that is not needed."""
    picture = bpy.data.images.load(image) if isinstance(image, str) else image
    if picture.colorspace_settings.name != "Non-Color" and picture.source == "FILE":
        picture.colorspace_settings.name = "Non-Color"  # heights are numbers, not colours
    texture = bpy.data.textures.new("relief", "IMAGE")
    texture.image, texture.extension = picture, "REPEAT"
    want = max(triangles * 12, 60000)
    have = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    s = ob.modifiers.new("Fine", "SUBSURF")
    s.subdivision_type = "SIMPLE"
    s.levels = s.render_levels = max(1, min(9, math.ceil(math.log(want / max(have, 1), 4))))
    _apply(ob, s)
    d = ob.modifiers.new("Push", "DISPLACE")
    d.texture, d.strength, d.mid_level = texture, height, middle
    d.texture_coords = "UV" if uv and ob.data.uv_layers else "LOCAL"
    _apply(ob, d)
    now = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    if now > triangles:
        r = ob.modifiers.new("Less", "DECIMATE")
        r.ratio, r.use_collapse_triangulate = triangles / now, True
        _apply(ob, r)
    for p in ob.data.polygons:
        p.use_smooth = True
    bpy.data.textures.remove(texture)
    print(f"- {ob.name}: {now} triangles for the relief, {sum(len(p.vertices) - 2 for p in ob.data.polygons)} left")
    return ob


def report(ob, distance=6.0, fov=70.0, pixels=1080):
    """Is the bevel visible at all from where the player stands?"""
    one = 2 * distance * math.tan(math.radians(fov) / 2) / pixels
    triangles = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    low, high = _size(ob)
    lengths = sorted(e.calc_length() for e in _edges(ob))
    thin = lengths[len(lengths) // 10] if lengths else 0
    print("== HARD SURFACE ==")
    print(f"- {ob.name}: {triangles} triangles, {_open_edges(ob)} open edges, size {', '.join(f'{v:.2f}' for v in high - low)}")
    print(f"- at {distance:g} units one pixel is {one:.4f}. A bevel needs {one * 2:.3f} or more, a panel line {one * 3:.3f} or more")
    print(f"- a tenth of the edges is shorter than {thin / one:.1f} pixels" + ("  <- lost at this distance: wider bevels or fewer segments" if thin < one * 0.7 else ""))


def _edges(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.transform(ob.matrix_world)
    for e in bm.edges:
        yield e
    bm.free()

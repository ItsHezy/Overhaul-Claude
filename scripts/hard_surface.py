"""Hard surface tools for Blender 4.5 and newer: clean cuts, panel lines, vents, bolts, finish, relief from a height map.

Run the file once in Blender, or in background with a script that imports it, then use short calls:

    cut(body, cutter)                               subtract, "UNION" and "INTERSECT" too. Repairs nothing, says what is wrong
    panel_line(body, at=(0, 0, 1.2), axis="Z")      a groove all the way round, follows every bend of the body
    vent(body, at=(0, -1, 1), facing="-Y", size=(0.8, 0.4), slats=5)
    bolts(body, [(x, y, z), ...], facing="-Y", size=0.05)
    greebles(body, at=(0, -1, 1), facing="-Y", size=(1.2, 0.6), triangles=900)     small technical parts for one recess
    soften(body, 0.05)                              wide bevels on the big shape. Before panel lines and vents
    finish(body)                                    small bevels on all cuts, and normals. Last step before UVs
    relief(plane, "bricks_Height.png", 0.08, triangles=4000)     real geometry from a height map, for engines without displacement
    report(body, distance=6)                        widths in pixels at the usual distance, open edges, triangles

Sizes are Blender units: 1 = 1 stud for Roblox, 1 metre elsewhere. Order: big shapes, big cuts, soften, panel lines and vents, small parts, finish.
Wide bevels come before the small cuts, because the shortest edge in the mesh limits the width of all bevels made together.
Cutters are deleted after use, set KEEP_CUTTERS to look at them. Work on a copy if the original matters.
"""
import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector, geometry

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


def greebles(target, at, facing="-Y", size=(1.0, 0.6), depth=None, triangles=1200, calm=0.35, recess=True, seed=0):
    """Machinery behind a cover: a few big blocks, some middle ones, little small stuff, connected by pipes. One separate object.

    The area is split like a real machine room: big parts first, the rest fills what is left, everything on one grid and one direction.
    `calm` is the share that stays empty or flat. More than two such places on one object and none of them is special any more.
    """
    r = random.Random(seed)
    wide, tall = size
    depth = depth or min(size) * 0.22
    basis = Matrix.Translation(Vector(at)) @ _basis(facing).to_4x4()
    if recess:
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1)
        bmesh.ops.transform(bm, matrix=basis @ Matrix.Diagonal((wide, tall, depth * 2, 1)), verts=bm.verts)
        cut(target, _new("greeble_cutter", bm, target))
    unit = min(size) / 24                                      # everything snaps to this, that is what makes it look built
    cells, open_cells = [], [(0.0, 0.0, wide, tall, 0)]
    while open_cells:
        x, y, w, h, level = open_cells.pop(0)
        limit = (0.62, 0.34, 0.17)[min(level, 2)] * min(size)
        if (max(w, h) > limit and level < 5 and min(w, h) > unit * 3) or level == 0:
            t = r.choice((0.32, 0.38, 0.5, 0.62, 0.68))        # uneven thirds, rarely halves
            if w * r.uniform(0.8, 1.2) > h:
                a = max(unit * 2, round(w * t / unit) * unit)
                open_cells += [(x, y, a, h, level + 1), (x + a, y, w - a, h, level + 1)]
            else:
                a = max(unit * 2, round(h * t / unit) * unit)
                open_cells += [(x, y, w, a, level + 1), (x, y + a, w, h - a, level + 1)]
        else:
            cells.append((x, y, w, h))
    cells.sort(key=lambda c: -c[2] * c[3])
    bm = bmesh.new()
    floor = -depth if recess else 0.0
    count = 0

    def body(x, y, w, h, high, top=0.86, base=0.0):
        """Box with slanted sides, stands on the floor of the recess."""
        nonlocal count
        made = bmesh.ops.create_cube(bm, size=1)["verts"]
        for v in made:
            up = v.co.z > 0
            slope = min(w, h) * (1 - top) if up else 0
            v.co = Vector((x + w / 2 + v.co.x * (w - slope) - wide / 2, y + h / 2 + v.co.y * (h - slope) - tall / 2, floor + base + (high if up else -unit * 0.1)))
        count += 12

    def drum(x, y, radius, high, base=0.0, sides=12):
        nonlocal count
        made = bmesh.ops.create_cone(bm, cap_ends=True, segments=sides, radius1=radius, radius2=radius * 0.93, depth=high)["verts"]
        bmesh.ops.translate(bm, verts=made, vec=Vector((x - wide / 2, y - tall / 2, floor + base + high / 2 - unit * 0.05)))
        count += sides * 4 - 4

    ports, empty, area = [], 0.0, wide * tall
    for i, (x, y, w, h) in enumerate(cells):
        left = sum(c[2] * c[3] for c in cells[i:]) / area
        if count > triangles * 0.8:
            empty += left
            break
        gap = unit * 0.45
        x, y, w, h = x + gap, y + gap, w - 2 * gap, h - 2 * gap
        big = w * h / area
        if i > 0 and r.random() < (calm - empty) / left * 1.2:       # rises until the share is reached
            empty += big                                       # calm place, only a plate
            if r.random() < 0.5:
                body(x, y, w, h, depth * 0.12, 0.97)
            continue
        high = depth * (r.uniform(0.62, 0.85) if big > 0.08 else r.uniform(0.35, 0.6) if big > 0.02 else r.uniform(0.2, 0.35))
        kind = r.random()
        if big > 0.02 and 0.6 < w / h < 1.7 and kind < 0.35:   # motor or tank from the front
            drum(x + w / 2, y + h / 2, min(w, h) * 0.46, high, sides=16)
            drum(x + w / 2, y + h / 2, min(w, h) * 0.24, high * 0.22, high, 10)
        elif big > 0.012 and kind < 0.65:                      # cooler: ribs across the short side
            body(x, y, w, h, high * 0.55, 0.96)
            n = max(3, min(9, round(max(w, h) / (unit * 1.7))))
            for k in range(n):
                s = max(w, h) / n
                if w > h:
                    body(x + s * (k + 0.22), y + h * 0.06, s * 0.5, h * 0.88, high * 0.45, 0.95, high * 0.5)
                else:
                    body(x + w * 0.06, y + s * (k + 0.22), w * 0.88, s * 0.5, high * 0.45, 0.95, high * 0.5)
        else:                                                  # box with a smaller lid
            body(x, y, w, h, high)
            if big > 0.006:
                body(x + w * 0.16, y + h * 0.16, w * 0.68, h * 0.5, high * 0.22, 0.9, high)
        if big > 0.012:
            ports.append((Vector((x + w * 0.5, y + h * 0.5, 0)), high * 0.45))
    for a, b in list(zip(ports, ports[1:]))[:3 if triangles > 600 else 1]:     # pipes run in right angles between the big parts
        level = floor + max(a[1], b[1])
        corner = Vector((b[0].x, a[0].y, 0)) if r.random() < 0.5 else Vector((a[0].x, b[0].y, 0))
        for p, q in ((a[0], corner), (corner, b[0])):
            run = q - p
            if run.length < unit:
                continue
            made = bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=unit * 0.62, radius2=unit * 0.62, depth=run.length + unit * 0.9)["verts"]
            turn = run.to_track_quat("Z", "Y").to_matrix().to_4x4()
            middle = (p + q) / 2 - Vector((wide / 2, tall / 2, 0)) + Vector((0, 0, level))
            bmesh.ops.transform(bm, matrix=Matrix.Translation(middle) @ turn, verts=made)
            count += 28
    bm.transform(basis)
    ob = _new(target.name + "_greebles", bm, target)
    print(f"- {ob.name}: {len(cells)} fields, {sum(len(p.vertices) - 2 for p in ob.data.polygons)} triangles, {empty:.0%} calm")
    return ob


def _overlaps(ob, small=None):
    """Faces that overlap themselves. They show up as thin dark wedges beside cuts."""
    me = ob.data
    me.calc_loop_triangles()
    small = small or max(ob.dimensions) ** 2 * 5e-5  # tiny ones hide inside vents and corners
    return {t.polygon_index for t in me.loop_triangles if t.area > small and t.normal.dot(me.polygons[t.polygon_index].normal) < 0}


def _refill(ob, small=None):
    """Fills flat areas again whose helper edges were folded over by a bevel. The outline and the holes stay as they are."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.normal_update()
    bm.faces.ensure_lookup_table()
    todo = _overlaps(ob, small)
    area = max((f.calc_area() for f in bm.faces), default=0)
    done = set()
    for first in [bm.faces[i] for i in todo]:
        if not first.is_valid or first in done:
            continue
        # its normal can be wrong because it is folded, so the largest neighbour in the same plane decides
        near = [f for e in first.edges for f in e.link_faces if f is not first]
        normal = max(near + [first], key=lambda f: f.calc_area()).normal.copy() if near else first.normal.copy()
        origin = first.verts[0].co.copy()
        region, line = {first}, [first]
        while line:
            for e in line.pop().edges:
                for f in e.link_faces:
                    if f not in region and all(abs((v.co - origin).dot(normal)) < 1e-5 for v in f.verts) and (f.normal.dot(normal) > 0.999 or f.calc_area() < area * 0.02):
                        region.add(f)
                        line.append(f)
        rim = [e for f in region for e in f.edges if sum(k in region for k in e.link_faces) == 1]
        points = list({v for e in rim for v in e.verts})
        if len(points) < 3:
            continue
        side = normal.orthogonal().normalized()
        up = normal.cross(side)
        flat = [Vector(((v.co - origin).dot(side), (v.co - origin).dot(up))) for v in points]
        number = {v: k for k, v in enumerate(points)}
        lines = [(number[e.verts[0]], number[e.verts[1]]) for e in rim]
        new, _, faces, source, _, _ = geometry.delaunay_2d_cdt(flat, lines, [], 0, 1e-7)
        if len(new) != len(points) or not faces:
            continue  # the outline crosses itself, a bevel wider than the gap: finish() says so

        def within(p):  # counts how often a line to the right crosses the outline, so holes stay holes
            n = 0
            for a, b in lines:
                a, b = flat[a], flat[b]
                if (a.y > p.y) != (b.y > p.y) and p.x < a.x + (p.y - a.y) / (b.y - a.y) * (b.x - a.x):
                    n += 1
            return n % 2 == 1
        faces = [f for f in faces if within(sum((new[k] for k in f), Vector((0, 0))) / 3)]
        size = sum(abs((new[b] - new[a]).cross(new[c] - new[a])) / 2 for a, b, c in faces)
        if abs(size - sum(f.calc_area() for f in region)) > area * 0.02:
            continue
        like = max(region, key=lambda f: f.calc_area())
        made = []
        for face in faces:
            corners = [points[source[k][0]] for k in face]
            there = bm.faces.get(corners)
            if there is None:
                made.append(bm.faces.new(corners, like))
            else:
                region.discard(there)
        for f in made:
            f.normal_update()
            if f.normal.dot(normal) < 0:
                f.normal_flip()
        bmesh.ops.delete(bm, geom=[f for f in region if f.is_valid], context="FACES_KEEP_BOUNDARY")
        done |= set(made)
    bmesh.ops.delete(bm, geom=[e for e in bm.edges if not e.link_faces], context="EDGES")
    bm.to_mesh(ob.data)
    bm.free()


def _tidy(ob, big):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=big * 1e-5)
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(0.5), verts=bm.verts, edges=bm.edges)  # cuts leave pointless edges
    # A face with a hole needs helper edges. Long flat ones fold over as soon as a bevel moves their ends, so they become short ones
    many = [f for f in bm.faces if len(f.verts) > 4 and not all(c.is_convex for c in f.loops)]
    if many:
        bmesh.ops.triangulate(bm, faces=many)
        bm.normal_update()
        flat = [e for e in bm.edges if len(e.link_faces) == 2 and e.link_faces[0].normal.dot(e.link_faces[1].normal) > 0.99999 and all(len(f.verts) == 3 for f in e.link_faces)]
        bmesh.ops.beautify_fill(bm, faces=list({f for e in flat for f in e.link_faces}), edges=flat, use_restrict_tag=False, method="ANGLE")
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(ob.data)
    bm.free()


def _weld(ob, width, angle=30):
    """Makes room for a bevel. Where a cut crosses the side of a round body it leaves points close to each other, and the shortest edge
    limits the bevel of all others. Points that are no real corner slide into their neighbour."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    before = abs(bm.calc_volume())
    limit = math.cos(math.radians(angle))
    moved = 0
    for _ in range(4):
        bm.normal_update()
        hard = {e for e in bm.edges if len(e.link_faces) != 2 or e.link_faces[0].normal.dot(e.link_faces[1].normal) < limit}

        def corner(v):  # where hard edges end, meet or turn
            own = [e for e in v.link_edges if e in hard]
            if len(own) != 2:
                return 2 if own else 0
            a, b = ((e.other_vert(v).co - v.co).normalized() for e in own)
            return 2 if a.dot(b) > -0.92 else 1
        into, busy = {}, set()
        for e in sorted(bm.edges, key=lambda e: e.calc_length()):
            if e.calc_length() > width * 1.6:
                break
            a, b = e.verts
            if a in busy or b in busy:
                continue
            ca, cb = corner(a), corner(b)
            if max(ca, cb) == 0 or (ca == cb == 2 and e.calc_length() > width * 0.35) or (ca and cb and e not in hard):
                continue
            into[a if ca < cb else b] = b if ca < cb else a
            busy |= {v for k in (a, b) for f in k.link_faces for v in f.verts}
        if not into:
            break
        moved += len(into)
        bmesh.ops.weld_verts(bm, targetmap=into)
        bmesh.ops.dissolve_degenerate(bm, dist=width * 1e-3, edges=bm.edges)
    if moved and abs(abs(bm.calc_volume()) - before) < before * 0.004 and sum(len(e.link_faces) != 2 for e in bm.edges) <= _open_edges(ob):
        bent = [f for f in bm.faces if len(f.verts) > 3 and max(abs((v.co - f.verts[0].co).dot(f.normal)) for v in f.verts) > width * 0.02]
        if bent:
            bmesh.ops.triangulate(bm, faces=bent)
        for f in bm.faces:
            f.smooth = True
        bm.to_mesh(ob.data)
    bm.free()


def _room(ob, width, angle=30, share=1.0):
    """Gives every hard edge the bevel it has room for, as a weight from 0 to 1. Blender's own limit makes ALL bevels as narrow as the
    tightest place, and without a limit they run into each other: the black splinters in the corners of small cuts."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    layer = bm.edges.layers.float.get("bevel_weight_edge") or bm.edges.layers.float.new("bevel_weight_edge")
    bm.normal_update()
    limit = math.cos(math.radians(angle))
    hard = [e for e in bm.edges if len(e.link_faces) == 2 and e.link_faces[0].normal.dot(e.link_faces[1].normal) < limit]
    own = {}
    for e in hard:
        for v in e.verts:
            own.setdefault(v, []).append(e)
    chain = {e: e for e in hard}

    def root(e):
        while chain[e] is not e:
            chain[e] = chain[chain[e]]
            e = chain[e]
        return e
    after = {e: [] for e in hard}                                           # edges that go on in the same direction
    for v, es in own.items():
        for i, a in enumerate(es):
            for b in es[i + 1:]:
                if (a.other_vert(v).co - v.co).normalized().dot((b.other_vert(v).co - v.co).normalized()) < -0.9:
                    chain[root(a)] = root(b)
                    after[a].append(b)
                    after[b].append(a)
    line = {}
    for e in hard:
        for v in e.verts:
            line.setdefault(v, set()).add(root(e))
    space = {}
    for e in hard:
        a, b = e.verts
        along = (b.co - a.co)
        long = along.length
        along = along / max(long, 1e-12)
        free = 9e9
        if not after[e]:                                                    # ends in corners on both sides: they share its length
            free = long * 0.42
        elif len(after[e]) == 1:
            free = long * 0.9
        for f in e.link_faces:
            for v in f.verts:
                if v in (a, b):
                    continue
                d = v.co - a.co
                t = d.dot(along)
                if root(e) in line.get(v, ()) and not 0.02 * long < t < 0.98 * long:
                    continue                                                # further along the same rounded line, not beside it
                free = min(free, (d - along * max(0.0, min(long, t))).length * (0.42 if v in own else 0.85))
        space[e] = free
    for _ in range(12):                                                     # gets wider slowly along the edge, no steps
        for e in hard:
            for k in after[e]:
                space[e] = min(space[e], space[k] + 0.35 * (e.calc_length() + k.calc_length()))
    tight = 0
    for e in bm.edges:
        e[layer] = 0.0
    for e in hard:
        w = min(1.0, space[e] * share / width)
        e[layer] = w if w > 0.25 else 0.0                                   # no room at all: better a sharp edge than a crumpled one
        tight += w < 0.35
    bm.to_mesh(ob.data)
    bm.free()
    return tight, len(hard)


def _bevel(ob, width, segments, angle, **more):
    """Bevel with its own width for every edge. Where something still folds over, only the edges right there get narrower or stay sharp."""
    tight, count = _room(ob, width, angle)
    start = ob.data.copy()
    speck = 0.05 * width * width

    def attempt(far):
        """far: when shrinking beside the fold does not help, shrink around the whole broken face."""
        whole = start.copy()
        weight = whole.attributes["bevel_weight_edge"].data
        careful, sharp = False, 0
        for turn in range(9):
            careful = careful or turn >= 7                                  # last way out: Blender's own limit, narrow everywhere
            old, ob.data = ob.data, whole.copy()
            bpy.data.meshes.remove(old)
            b = ob.modifiers.new("Bevel", "BEVEL")
            b.width, b.segments, b.angle_limit = width, segments, math.radians(angle)
            b.limit_method, b.use_clamp_overlap = ("ANGLE", True) if careful else ("WEIGHT", False)
            for k, v in more.items():
                setattr(b, k, v)
            _apply(ob, b)
            _smooth_out(ob, speck)
            ob.data.set_sharp_from_angle(angle=math.radians(50))            # what stayed without a bevel is shaded as a clean hard edge
            broken = set() if careful else _overlaps(ob, speck) | _black(ob, speck)
            if not broken:
                break
            near = 0
            for spots in ([ob.data.polygons[i].center for i in broken], [ob.data.vertices[k].co for i in broken for k in ob.data.polygons[i].vertices] if far else []):
                if near:
                    break
                for e in whole.edges:
                    if not weight[e.index].value:
                        continue
                    p, q = (whole.vertices[k].co for k in e.vertices)
                    for c in spots:
                        foot, t = geometry.intersect_point_line(c, p, q)
                        if ((p if t < 0 else q if t > 1 else foot) - c).length < width * 1.3:
                            weight[e.index].value = weight[e.index].value * 0.5 if turn < 2 else 0.0
                            near += 1
                            break
            if not near:
                if not _overlaps(ob):
                    break
                careful = True
            sharp = near if turn >= 2 else sharp
        bpy.data.meshes.remove(whole)
        worst, area, _ = _turned(ob)
        return {"careful": careful, "sharp": sharp, "score": float(area[worst < 0.1].sum() / max(area.sum(), 1e-20)) * 1500 + _still_sharp(ob)}
    done = attempt(False)
    if done["careful"]:
        first = ob.data.copy()
        other = attempt(True)
        if other["score"] < done["score"]:
            done = other
        else:
            old, ob.data = ob.data, first.copy()
            bpy.data.meshes.remove(old)
        bpy.data.meshes.remove(first)
    bpy.data.meshes.remove(start)
    weight = ob.data.attributes.get("bevel_weight_edge")
    if weight:
        ob.data.attributes.remove(weight)
    if done["careful"]:
        print(f"- {ob.name}: edges are too close together for {width:.4f}, all bevels got narrower. Move the cuts apart or bevel in two steps")
    elif done["sharp"] or tight > 0.25 * count:
        print(f"- {ob.name}: {max(done['sharp'], tight)} of {count} edges have no room for {width:.4f}, they stay narrower or sharp. A cut that ends almost where another shape begins? Move it a little")


def _still_sharp(ob):
    """Length of all edges above 60 degrees, measured in lengths of the object."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.normal_update()
    out = sum(e.calc_length() for e in bm.edges if len(e.link_faces) == 2 and e.link_faces[0].normal.dot(e.link_faces[1].normal) < 0.5)
    bm.free()
    return out / max(max(ob.dimensions), 1e-9)


def _smooth_out(ob, small=None):
    """_refill with a way back: never trade a dark wedge for a hole."""
    before, whole = _open_edges(ob), ob.data.copy()
    _refill(ob, small)
    if _open_edges(ob) > before:
        ob.data, whole = whole, ob.data
    bpy.data.meshes.remove(whole)


def _turned(ob):
    """Every triangle: how far its shading points away from the surface itself (1 = not at all, below 0.17 = black), its area, its face."""
    me = ob.data
    me.calc_loop_triangles()
    n = len(me.loop_triangles)
    loops, points, face = np.empty(n * 3, np.int32), np.empty(n * 3, np.int32), np.empty(n, np.int32)
    me.loop_triangles.foreach_get("loops", loops)
    me.loop_triangles.foreach_get("vertices", points)
    me.loop_triangles.foreach_get("polygon_index", face)
    light, co = np.empty(len(me.loops) * 3, np.float32), np.empty(len(me.vertices) * 3, np.float32)
    me.corner_normals.foreach_get("vector", light)
    me.vertices.foreach_get("co", co)
    a, b, c = (co.reshape(-1, 3)[points.reshape(-1, 3)[:, k]] for k in range(3))
    flat = np.cross(b - a, c - a)
    area = np.linalg.norm(flat, axis=1)
    flat = flat / np.maximum(area[:, None], 1e-20)
    light = light.reshape(-1, 3)
    empty = (light * light).sum(1) < 0.1                                    # Blender gives no direction where a corner is nearly straight
    worst = np.min([np.where(empty[loops.reshape(-1, 3)[:, k]], 1.0, (light[loops.reshape(-1, 3)[:, k]] * flat).sum(1)) for k in range(3)], 0) if n else np.zeros(0)
    return worst, area / 2, face


def _straighten(ob):
    """Corners whose shading leans more than 60 degrees away from their own face get the direction of the face. Small mistakes there darken a whole side."""
    me = ob.data
    light = np.empty(len(me.loops) * 3, np.float32)
    me.corner_normals.foreach_get("vector", light)
    light = light.reshape(-1, 3)
    flat = np.empty(len(me.polygons) * 3, np.float32)
    me.polygons.foreach_get("normal", flat)
    count = np.empty(len(me.polygons), np.int32)
    me.polygons.foreach_get("loop_total", count)
    flat = np.repeat(flat.reshape(-1, 3), count, 0)
    bad = (light * flat).sum(1) < 0.5
    if bad.any():
        light[bad] = flat[bad]
        me.normals_split_custom_set(light.tolist())


def _black(ob, small):
    worst, area, face = _turned(ob)
    return set(face[(worst < 0.05) & (area > small)].tolist())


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
    _weld(ob, width, angle)
    if apply:
        _bevel(ob, width, segments, angle, miter_outer="MITER_ARC", harden_normals=False, face_strength_mode="FSTR_ALL")   # marks which faces are the real ones
    else:
        b = ob.modifiers.new("Bevel", "BEVEL")
        b.width, b.segments, b.limit_method, b.angle_limit = width, segments, "ANGLE", math.radians(angle)
        b.miter_outer, b.harden_normals, b.use_clamp_overlap, b.face_strength_mode = "MITER_ARC", False, True, "FSTR_ALL"
    w = ob.modifiers.new("Normals", "WEIGHTED_NORMAL")
    w.mode, w.weight, w.keep_sharp, w.use_face_influence = "FACE_AREA", 100, True, True
    if apply:
        _apply(ob, w)
        _straighten(ob)
        worst, area, _ = _turned(ob)
        black = area[worst < 0.1].sum() / max(area.sum(), 1e-20)
        if black > 0.002:
            print(f"- {ob.name}: {black:.1%} of the surface is shaded the wrong way, look for black splinters beside cuts. A cut there is too close to another edge")
        if _overlaps(ob):
            print(f"- {ob.name}: {len(_overlaps(ob))} faces overlap themselves beside a cut, they show as dark wedges. Smaller width, or more distance between cut and edge")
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
    if _overlaps(ob):
        print(f"- {len(_overlaps(ob))} faces overlap themselves, look for dark wedges beside the cuts")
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

"""Building kit for game models in Blender by script. Blender 4.2 to 5.3, live or in background. No clicking, no operators
that depend on the window, so it does not fail with "context is incorrect".

A model is one file on disk that is edited and run again, not a chain of small calls:

    import sys, importlib; sys.path.insert(0, r"PATH/overhaul/scripts")
    import blender_kit as K; importlib.reload(K)
    P = dict(head=0.95, leg=0.16, eye=0.24)                      # all numbers in one place, change them here
    K.start("Cat", triangles=4000)                               # own collection, removes only the last build of the same name
    K.blob("Body", [K.ball((0, 0, 1), (0.6, 0.8, 0.55), "#e8894a"), K.limb((0.35, -0.4, 0.8), (0.4, -0.45, 0), P["leg"], 0.18)], join=0.2)
    K.oval("Eye", (P["eye"], 0.12, 0.34), "#221a22");  K.place("Eye", on="Body", at=(0.28, 1.6), sink=0.4, mirror=True)
    K.report(targets={"Eye.L.z": 0.6})                           # numbers first
    K.look()                                                     # then one picture with four views

In an open Blender run the file with one line: print(K.run(r"PATH/build_cat.py")). In background: blender -b --python build_cat.py

Units: 1 = 1 stud for Roblox, 1 metre elsewhere. Z is up, the front looks to -Y, the left side of a character is +X.
Every function prints one or a few lines and returns something useful. Parts are called by their short name ("Eye.L").

shapes    blob (ball, limb, slab)  oval  box  lathe  loft  tube  spikes  draw (lines on a surface: mouth, brows, stripes)
change    place  mirror  bend  taper  jitter  paint  soft  join  stand
check     run  report  measure  contacts  look  compare
finish    palette  save  export
"""
import contextlib
import io
import json
import logging
import math
import os
import struct
import sys
import tempfile
import traceback

import bpy  # first, the next ones only exist after it
import bmesh
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

NOW = sys.__dict__.setdefault("_overhaul_now", {"asset": None, "triangles": 0})  # survives a reload and separate calls
OWN = "overhaul_part"
SIDES = {"front": (0, -1, 0), "back": (0, 1, 0), "left": (1, 0, 0), "right": (-1, 0, 0), "top": (0, 0, 1), "bottom": (0, 0, -1)}


# asset ------------------------------------------------------------------------------------------------------------
def start(name, triangles=5000):
    """Own collection for this asset. Running the file again replaces the last build, nothing else is touched."""
    NOW.update(asset=name, triangles=triangles)
    group = bpy.data.collections.get("ASSET_" + name)
    if not group:
        group = bpy.data.collections.new("ASSET_" + name)
        bpy.context.scene.collection.children.link(group)
    old = [o for o in group.objects if o.get(OWN)]
    meshes = {o.data for o in old if o.type == "MESH"}
    for o in old:
        bpy.data.objects.remove(o, do_unlink=True)
    for m in meshes:
        if not m.users:
            bpy.data.meshes.remove(m)
    print(f"start {name}: Blender {bpy.app.version_string}, {'background' if bpy.app.background else 'live'}, {len(old)} old parts removed, {len(group.objects)} foreign objects kept")
    return group


def _group(name=None):
    group = bpy.data.collections.get("ASSET_" + (name or NOW["asset"] or ""))
    if not group:
        raise RuntimeError("call start(name) first")
    return group


def parts(asset=None):
    return [o for o in _group(asset).objects if o.type == "MESH" and not o.hide_render]


def part(name):
    if not isinstance(name, str):
        return name
    for o in _group().objects:
        if o.get(OWN) == name:
            return o
    raise KeyError(f"no part {name}. There are: " + ", ".join(sorted(o.get(OWN, o.name) for o in _group().objects)))


def _add(name, points, faces, colour=None, smooth=True, at=None):
    """New part from raw numbers. at = where its pivot goes, otherwise the middle of its box."""
    points = np.asarray(points, float)
    pivot = np.asarray(at, float) if at is not None else (points.min(0) + points.max(0)) / 2
    mesh = bpy.data.meshes.new(f"{NOW['asset']}_{name}")
    mesh.from_pydata((points - pivot).tolist(), [], [list(map(int, f)) for f in faces])
    mesh.validate()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    for old in [o for o in _group().objects if o.get(OWN) == name]:
        bpy.data.objects.remove(old, do_unlink=True)
    ob = bpy.data.objects.new(mesh.name, mesh)
    ob[OWN] = name
    ob.location = pivot
    _group().objects.link(ob)
    if smooth:
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    if colour:
        paint(ob, colour)
    bpy.context.view_layer.update()
    return ob


def _world(ob):
    """Points and faces of a part with all modifiers, in world space."""
    graph = bpy.context.evaluated_depsgraph_get()
    graph.update()
    done = ob.evaluated_get(graph)
    mesh = done.to_mesh()
    points = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", points)
    m = np.array(ob.matrix_world)
    points = points.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
    faces = [tuple(p.vertices) for p in mesh.polygons]
    done.to_mesh_clear()
    return points, faces


def _apply(ob, *modifiers):
    graph = bpy.context.evaluated_depsgraph_get()
    graph.update()
    mesh = bpy.data.meshes.new_from_object(ob.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
    old, name = ob.data, ob.data.name
    for m in modifiers:
        ob.modifiers.remove(m)
    ob.data = mesh
    if not old.users:
        bpy.data.meshes.remove(old)
    mesh.name = name


# colour -----------------------------------------------------------------------------------------------------------
def linear(hex_colour):
    """Blender wants linear colours. A hex value put in directly comes out washed out."""
    h = hex_colour.lstrip("#")
    h = "".join(k * 2 for k in h) if len(h) == 3 else h
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c)


def material(hex_colour, rough=0.6, metal=0.0, coat=0.0, glow=0.0):
    name = f"K_{hex_colour.lstrip('#').lower()}_{rough:g}_{metal:g}" + (f"_c{coat:g}" if coat else "") + (f"_g{glow:g}" if glow else "")
    mat = bpy.data.materials.get(name)
    if mat:
        return mat
    mat = bpy.data.materials.new(name)
    if bpy.app.version < (5, 0, 0):
        mat.use_nodes = True
    colour = (*linear(hex_colour), 1)
    mat.diffuse_color = colour
    shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    values = {"Base Color": colour, "Roughness": rough, "Metallic": metal, "Coat Weight": coat, "Emission Color": colour, "Emission Strength": glow}
    for key, value in values.items():
        if key in shader.inputs:
            shader.inputs[key].default_value = value
    return mat


def paint(ob, colour, where=None, **look):
    """Whole part, or only faces where a function of (centre, normal) in world space is true: paint("Body", "#fff", lambda c, n: c.z < 0.4)"""
    ob = part(ob)
    mat = colour if isinstance(colour, bpy.types.Material) else material(colour, **look)
    mesh = ob.data
    if where is None:
        mesh.materials.clear()
        mesh.materials.append(mat)
        return ob
    if mat.name not in mesh.materials:
        mesh.materials.append(mat)
    slot, turn = mesh.materials.find(mat.name), ob.matrix_world.to_3x3()
    for f in mesh.polygons:
        if where(ob.matrix_world @ f.center, turn @ f.normal):
            f.material_index = slot
    return ob


# soft bodies from distance fields -----------------------------------------------------------------------------------
def ball(at, size, colour=None, turn=(0, 0, 0), join=None, cut=False):
    """Ellipsoid. size = radius or three radii, turn in degrees, cut = takes away instead of adding."""
    size = (size,) * 3 if isinstance(size, (int, float)) else size
    return dict(kind="ball", at=at, size=size, colour=colour, turn=turn, join=join, cut=cut)


def limb(a, b, thick_a, thick_b=None, colour=None, join=None, cut=False):
    """Rounded cone from a to b: legs, arms, necks, tails, snouts."""
    return dict(kind="limb", at=a, to=b, size=(thick_a, thick_b if thick_b is not None else thick_a), colour=colour, turn=(0, 0, 0), join=join, cut=cut)


def slab(at, size, rounding=0.1, colour=None, turn=(0, 0, 0), join=None, cut=False):
    """Block with round edges, size = full width, depth, height."""
    return dict(kind="slab", at=at, size=size, round=rounding, colour=colour, turn=turn, join=join, cut=cut)


def _distance(s, p):
    if s["kind"] == "limb":
        a, b = np.array(s["at"], float), np.array(s["to"], float)
        way = b - a
        h = np.clip(((p - a) @ way) / max(way @ way, 1e-12), 0, 1)
        return np.linalg.norm(p - a - h[..., None] * way, axis=-1) - (s["size"][0] * (1 - h) + s["size"][1] * h)
    q = p - np.array(s["at"], float)
    if any(s["turn"]):
        m = np.array(Matrix.Rotation(math.radians(s["turn"][2]), 3, "Z") @ Matrix.Rotation(math.radians(s["turn"][1]), 3, "Y") @ Matrix.Rotation(math.radians(s["turn"][0]), 3, "X"))
        q = q @ m
    size = np.array(s["size"], float)
    if s["kind"] == "ball":
        k0 = np.linalg.norm(q / size, axis=-1)
        k1 = np.linalg.norm(q / size ** 2, axis=-1)
        return np.where(k0 < 1e-6, -size.min(), k0 * (k0 - 1) / np.maximum(k1, 1e-9))
    r = min(s["round"], size.min() / 2 * 0.98)
    d = np.abs(q) - (size / 2 - r)
    return np.linalg.norm(np.maximum(d, 0), axis=-1) + np.minimum(d.max(-1), 0) - r


def _field(shapes, p, join):
    total = None
    for s in shapes:
        d, k = _distance(s, p), max(s["join"] if s["join"] is not None else join, 1e-6)
        if total is None:
            total = d
        elif s["cut"]:
            h = np.maximum(k - np.abs(total + d), 0) / k
            total = np.maximum(total, -d) + h * h * k / 4
        else:
            h = np.maximum(k - np.abs(total - d), 0) / k
            total = np.minimum(total, d) - h * h * k / 4
    return total


def _skin(f, low, cell):
    """Surface nets: one point per cell that the surface crosses, four cells around a crossed edge make a face."""
    inside = f < 0
    shape = tuple(n - 1 for n in f.shape)
    total, count = np.zeros(shape + (3,)), np.zeros(shape, int)
    for axis in range(3):
        for u in (0, 1):
            for v in (0, 1):
                corner = [0, 0, 0]
                corner[(axis + 1) % 3], corner[(axis + 2) % 3] = u, v
                other = list(corner)
                other[axis] = 1
                cut = lambda c: tuple(slice(c[i], c[i] + shape[i]) for i in range(3))
                a, b = f[cut(corner)], f[cut(other)]
                hit = inside[cut(corner)] != inside[cut(other)]
                t = np.where(hit, a / np.where(hit, a - b, 1), 0)
                for i in range(3):
                    total[..., i] += hit * (corner[i] + (t if i == axis else 0))
                count += hit
    used = count > 0
    index = np.full(shape, -1)
    index[used] = np.arange(used.sum())
    points = low + (np.argwhere(used) + total[used] / count[used][:, None]) * cell
    faces = []
    for axis in range(3):
        u, v = (axis + 1) % 3, (axis + 2) % 3
        a = [slice(None)] * 3
        b = [slice(None)] * 3
        a[axis], b[axis] = slice(0, -1), slice(1, None)
        for i in (u, v):
            a[i] = b[i] = slice(1, -1)
        first, second = inside[tuple(a)], inside[tuple(b)]
        at = np.argwhere(first != second)
        flip = first[tuple(at.T)]
        at[:, u] += 1
        at[:, v] += 1
        ring = []
        for du, dv in ((1, 1), (0, 1), (0, 0), (1, 0)):
            c = at.copy()
            c[:, u] -= du
            c[:, v] -= dv
            ring.append(index[tuple(c.T)])
        ring = np.stack(ring, 1)
        faces.append(np.where(flip[:, None], ring, ring[:, ::-1]))
    return points, np.concatenate(faces)


def _split_borders(mesh, reach, field):
    """Cuts the triangles where two colours meet, so that the border is a clean curve and not a saw."""
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.verts.ensure_lookup_table()
    values = reach(np.array([v.co for v in bm.verts]))
    label = values.argmin(-1)
    marked = set()
    for e in list(bm.edges):
        a, b = e.verts
        i, j = a.index, b.index
        if i < 0 or j < 0 or label[i] == label[j]:
            continue
        ga, gb = values[i][label[j]] - values[i][label[i]], values[j][label[j]] - values[j][label[i]]
        t = ga / max(ga - gb, 1e-9)
        if t < 0.18:
            marked.add(a)
        elif t > 0.82:
            marked.add(b)
        else:
            _, v = bmesh.utils.edge_split(e, a, t)
            v.index = -1
            marked.add(v)
    bmesh.ops.connect_verts(bm, verts=list(marked))
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bm.to_mesh(mesh)
    bm.free()


def blob(name, shapes, join=0.15, triangles=2500, detail=72, mirror=True, colour="#cccccc", smooth=True):
    """One soft body from balls, limbs and slabs that melt into each other. For creatures, food, cushions, clouds, plants.

    join = how far the shapes flow into each other. mirror = every shape beside the middle also appears on the other side.
    Colours of the shapes become material areas. detail = cells along the longest side, only decides how fine the start is."""
    if mirror:
        for s in list(shapes):
            if abs(s["at"][0]) > 1e-6 or (s["kind"] == "limb" and abs(s["to"][0]) > 1e-6):
                twin = dict(s, at=(-s["at"][0], *s["at"][1:]), turn=(s["turn"][0], -s["turn"][1], -s["turn"][2]))
                if s["kind"] == "limb":
                    twin["to"] = (-s["to"][0], *s["to"][1:])
                shapes = shapes[:shapes.index(s) + 1] + [twin] + shapes[shapes.index(s) + 1:]
    shapes = [s for s in shapes if not s["cut"]] + [s for s in shapes if s["cut"]]
    corners = []
    for s in shapes:
        if s["cut"]:
            continue
        reach = max(s["size"]) * (0.9 if s["kind"] == "slab" else 1)
        corners += [np.array(q, float) + k for q in (s["at"], s.get("to", s["at"])) for k in (-reach, reach)]
    low, high = np.min(corners, 0), np.max(corners, 0)
    cell = (high - low).max() / detail
    low, high = low - cell * 2.5, high + cell * 2.5
    size = np.ceil((high - low) / cell).astype(int)
    if mirror:  # the grid sits evenly on both sides of x = 0
        half = int(np.ceil(max(-low[0], high[0]) / cell)) + 1
        low[0], size[0] = -(half - 0.5) * cell, half * 2 - 1
    grid = np.stack(np.meshgrid(*(low[i] + np.arange(size[i] + 1) * cell for i in range(3)), indexing="ij"), -1)
    field = lambda p: _field(shapes, p, join)
    points, faces = _skin(field(grid), low, cell)
    if not len(faces):
        raise ValueError(f"{name}: nothing left, do the cuts remove everything?")
    e = cell * 0.25
    for _ in range(2):  # pull every point exactly onto the surface
        slope = np.stack([field(points + np.eye(3)[i] * e) - field(points - np.eye(3)[i] * e) for i in range(3)], -1)
        slope /= np.maximum(np.linalg.norm(slope, axis=1, keepdims=True), 1e-9)
        points = points - slope * np.clip(field(points), -cell, cell)[:, None]
    ob = _add(name, points, faces, colour, smooth, at=(0, 0, 0))
    have = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    if have > triangles:
        m = ob.modifiers.new("less", "DECIMATE")
        m.ratio, m.use_collapse_triangulate = triangles / have, True
        m.use_symmetry, m.symmetry_axis = mirror, "X"
        _apply(ob, m)
    solid = [s for s in shapes if not s["cut"]]
    tones = list(dict.fromkeys(s["colour"] or colour for s in solid))
    if len(tones) > 1:
        reach = lambda p: np.stack([np.min([_distance(s, p) for s in solid if (s["colour"] or colour) == t], 0) for t in tones], -1)
        _split_borders(ob.data, reach, field)
        ob.data.materials.clear()
        for t in tones:
            ob.data.materials.append(material(t))
        nearest = reach(np.array([p.center for p in ob.data.polygons])).argmin(-1)
        ob.data.polygons.foreach_set("material_index", nearest.astype(np.int32))
    else:
        paint(ob, tones[0])
    ob.data.polygons.foreach_set("use_smooth", [smooth] * len(ob.data.polygons))
    return ob


# single shapes -----------------------------------------------------------------------------------------------------
def oval(name, size, colour=None, at=(0, 0, 0), sides=12):
    """Ellipsoid with full width, depth and height. Eyes, noses, buttons, berries."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=sides, v_segments=max(6, sides // 2), radius=0.5)
    points = [Vector(at) + Vector(v.co[i] * size[i] for i in range(3)) for v in bm.verts]
    faces = [[v.index for v in f.verts] for f in bm.faces]
    bm.free()
    return _add(name, points, faces, colour)


def box(name, size, at=(0, 0, 0), bevel=None, colour=None, top=1.0, segments=2):
    """Block with soft edges. top < 1 makes the upper side smaller, straight boxes look like placeholders."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts:
        k = top if v.co.z > 0 else 1
        v.co = Vector((v.co.x * size[0] * k, v.co.y * size[1] * k, v.co.z * size[2])) + Vector(at)
    bevel = min(size) * 0.08 if bevel is None else bevel
    if bevel:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bevel, segments=segments, profile=0.5, affect="EDGES", clamp_overlap=True)
    bm.verts.index_update()
    points, faces = [v.co.copy() for v in bm.verts], [[v.index for v in f.verts] for f in bm.faces]
    bm.free()
    ob = _add(name, points, faces, colour)
    m = ob.modifiers.new("flat faces", "WEIGHTED_NORMAL")
    m.weight = 100
    _apply(ob, m)
    return ob


def lathe(name, profile, colour=None, at=(0, 0, 0), sides=24):
    """Turned shape from (radius, height) points, bottom to top. Bottles, wheels, cakes, trunks, hats. Radius 0 closes it."""
    points, rows = [], []
    for r, z in profile:
        if r <= 1e-6:
            rows.append([len(points)] * sides)
            points.append((0, 0, z))
        else:
            rows.append(list(range(len(points), len(points) + sides)))
            points += [(r * math.cos(2 * math.pi * i / sides), r * math.sin(2 * math.pi * i / sides), z) for i in range(sides)]
    return _add(name, np.array(points) + np.array(at), _rows(rows), colour)


def _rows(rows):
    """Connects rings of points and closes the ends."""
    n, faces = len(rows[0]), []
    for a, b in zip(rows, rows[1:]):
        for i in range(n):
            j = (i + 1) % n
            ring = []
            for v in (a[i], a[j], b[j], b[i]):
                if v not in ring:
                    ring.append(v)
            if len(ring) > 2:
                faces.append(ring)
    for end in (rows[0], rows[-1]):
        if len(set(end)) > 2:
            faces.append(list(end) if end is rows[-1] else list(end)[::-1])
    return faces


def loft(name, sections, colour=None, sides=20):
    """Skin over cross sections along Y: (y, z of the middle, width, height, corners). corners 2 = ellipse, 4 = soft box, 8 = box.
    Cars, boats, fish, shoes, bags, helmets. Five to eight sections are enough."""
    points, rows = [], []
    for y, z, wide, tall, corners in sections:
        rows.append(list(range(len(points), len(points) + sides)))
        for i in range(sides):
            a = 2 * math.pi * (i + 0.5) / sides
            c, s = math.cos(a), math.sin(a)
            r = (abs(c) ** corners + abs(s) ** corners) ** (-1 / corners)
            points.append((c * r * wide / 2, y, z + s * r * tall / 2))
    return _add(name, points, _rows(rows), colour)


def tube(name, points, thick, colour=None, sides=8, smooth_steps=4, round_ends=True):
    """Round tube through points, thick = one radius or one per point. Tails, handles, cables, horns, branches."""
    p = [Vector(q) for q in points]
    r = [thick] * len(p) if isinstance(thick, (int, float)) else list(thick)
    line, radii = [], []
    for i in range(len(p) - 1):
        a, b, c, d = p[max(i - 1, 0)], p[i], p[i + 1], p[min(i + 2, len(p) - 1)]
        for k in range(smooth_steps):
            t = k / smooth_steps
            line.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
            radii.append(r[i] * (1 - t) + r[i + 1] * t)
    line.append(p[-1])
    radii.append(r[-1])
    if round_ends:
        for end in (0, -1):
            out_way = (line[end] - line[1 if end == 0 else -2]).normalized()
            q, k = line[end], radii[end]
            if k > 1e-5:
                cap = [(q + out_way * k * math.sin(a), k * math.cos(a)) for a in (0.6, 1.1)] + [(q + out_way * k, 0.0)]
                line = [c[0] for c in reversed(cap)] + line if end == 0 else line + [c[0] for c in cap]
                radii = [c[1] for c in reversed(cap)] + radii if end == 0 else radii + [c[1] for c in cap]
    way = (line[1] - line[0]).normalized()
    side = way.orthogonal().normalized()
    out, rows = [], []
    for i, q in enumerate(line):
        now = (line[min(i + 1, len(line) - 1)] - line[max(i - 1, 0)]).normalized()
        side = (way.rotation_difference(now) @ side).normalized()
        way = now
        up = way.cross(side)
        if radii[i] < 1e-5:
            rows.append([len(out)] * sides)
            out.append(q)
            continue
        rows.append(list(range(len(out), len(out) + sides)))
        out += [q + (side * math.cos(2 * math.pi * k / sides) + up * math.sin(2 * math.pi * k / sides)) * radii[i] for k in range(sides)]
    return _add(name, out, _rows(rows), colour, at=p[0])


def spikes(name, on, count, length, thick, colour=None, where=None, lean=(0, 0, -0.5), seed=1, sides=5):
    """Tufts of hair, fur, feathers, leaves or grass that grow out of a part. where = function of (point, normal) that allows a place."""
    points, faces = _world(part(on))
    rng = np.random.default_rng(seed)
    places = []
    for f in faces:
        q = [Vector(points[i]) for i in f]
        n = (q[1] - q[0]).cross(q[2] - q[0])
        c = sum(q, Vector()) / len(q)
        if n.length > 1e-12 and (where is None or where(c, n.normalized())):
            places.append((n.length, c, n.normalized()))
    if not places:
        raise ValueError(f"{name}: no face fits the rule in where")
    share = np.array([w for w, _, _ in places])
    chosen, taken = [], []
    for i in rng.choice(len(places), min(len(places), count * 12), replace=False, p=share / share.sum()):
        _, c, n = places[i]
        if all((c - t).length > thick * 1.3 for t in taken):
            taken.append(c)
            chosen.append((c, n))
        if len(chosen) == count:
            break
    out, skin = [], []
    for c, n in chosen:
        tall = length * rng.uniform(0.75, 1.2)
        tip = (n + Vector(lean)).normalized()
        side = n.orthogonal().normalized()
        side = Quaternion(n, rng.uniform(0, 6.28)) @ side
        up = n.cross(side)
        rows = []
        for t, w in ((-0.25, 0.9), (0.35, 0.8), (1, 0)):
            mid = c + n * tall * min(t, 0.45) + tip * tall * max(t - 0.45, 0)
            if w == 0:
                rows.append([len(out)] * sides)
                out.append(mid)
            else:
                rows.append(list(range(len(out), len(out) + sides)))
                out += [mid + (side * math.cos(2 * math.pi * k / sides) + up * math.sin(2 * math.pi * k / sides)) * thick * w for k in range(sides)]
        skin += _rows(rows)
    print(f"{name}: {len(chosen)} pieces")
    return _add(name, out, skin, colour)


# change -----------------------------------------------------------------------------------------------------------
def _tree(names):
    points, faces = [], []
    for n in ([names] if not isinstance(names, (list, tuple)) else names):
        p, f = _world(part(n))
        faces += [[i + len(points) for i in q] for q in f]
        points += p.tolist()
    return BVHTree.FromPolygons(points, faces)


def _mirrored(ob, name):
    m = ob.matrix_world
    points = [m @ v.co for v in ob.data.vertices]
    twin = _add(name, [(-p.x, p.y, p.z) for p in points], [tuple(reversed(f.vertices)) for f in ob.data.polygons], at=(-m.translation.x, m.translation.y, m.translation.z))
    twin.data.materials.clear()
    for mat in ob.data.materials:
        twin.data.materials.append(mat)
    for a, b in zip(twin.data.polygons, ob.data.polygons):
        a.material_index, a.use_smooth = b.material_index, b.use_smooth
    return twin


def _rename(ob, name):
    ob[OWN] = name
    ob.name = ob.data.name = f"{NOW['asset']}_{name}"


def place(name, on, at, side="front", sink=0.35, follow=1.0, roll=0.0, mirror=False):
    """Sets a part onto the surface of others, so that nothing floats. Model the part facing front (-Y), around its middle.

    at = the two coordinates you see from that side: front and back (x, z), left and right (y, z), top and bottom (x, y).
    sink = how much of its thickness disappears inside. follow = 0 keeps it upright, 1 leans it with the surface.
    mirror=True makes name.L (at +X) and name.R."""
    ob = part(name)
    out = Vector(SIDES[side])
    if side in ("front", "back"):
        start_at = Vector((at[0], 0, at[1]))
    elif side in ("left", "right"):
        start_at = Vector((0, at[0], at[1]))
    else:
        start_at = Vector((at[0], at[1], 0))
    hit, normal, _, _ = _tree(on).ray_cast(start_at + out * 1000, -out)
    if hit is None:
        raise ValueError(f"{name}: at {at} there is nothing of {on} when you look from {side}")
    if normal.dot(out) < 0:
        normal = -normal
    look = out.lerp(normal, follow).normalized()
    front = Vector((0, -1, 0))
    turn = front.rotation_difference(out) if abs(front.dot(out)) < 0.999 else (Quaternion() if front.dot(out) > 0 else Quaternion((0, 0, 1), math.pi))
    turn = out.rotation_difference(look) @ turn @ Quaternion((0, -1, 0), math.radians(roll))
    ob.data.transform(turn.to_matrix().to_4x4())
    depth = [v.co.dot(look) for v in ob.data.vertices]
    ob.location = hit + look * (-min(depth) - sink * (max(depth) - min(depth)))
    bpy.context.view_layer.update()
    if mirror:
        if ob.location.x < 0:
            twin = _mirrored(ob, name + ".L")
            _rename(ob, name + ".R")
        else:
            twin = _mirrored(ob, name + ".R")
            _rename(ob, name + ".L")
        return ob, twin
    return ob


def draw(name, on, points, thick, colour="#2a1c22", side="front", lift=0.35, mirror=False):
    """A line that lies on the surface: mouths, brows, whiskers, stripes, seams. points = what you see from that side, like in place."""
    tree, out = _tree(on), Vector(SIDES[side])
    q = [np.array(p, float) for p in points]
    flat = []
    for i in range(len(q) - 1):
        a, b, c, d = q[max(i - 1, 0)], q[i], q[i + 1], q[min(i + 2, len(q) - 1)]
        for t in np.arange(0, 1, 0.25):
            flat.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    flat.append(q[-1])
    r = [thick] * len(q) if isinstance(thick, (int, float)) else list(thick)
    line, radii = [], []
    for i, (u, v) in enumerate(flat):
        base = Vector((u, 0, v)) if side in ("front", "back") else Vector((0, u, v)) if side in ("left", "right") else Vector((u, v, 0))
        hit, normal, _, _ = tree.ray_cast(base + out * 1000, -out)
        if hit is None:
            raise ValueError(f"{name}: the line leaves {on} at {u:.2f}, {v:.2f}")
        w = np.interp(i / 4, range(len(r)), r)
        line.append(hit + (normal if normal.dot(out) > 0 else -normal) * w * (lift * 2 - 1))
        radii.append(w)
    ob = tube(name, line, radii, colour, sides=6, smooth_steps=1)
    if mirror:
        twin = _mirrored(ob, name + ".R")
        _rename(ob, name + ".L")
        return ob, twin
    return ob


def stand(height=0.0):
    """Puts the whole asset onto the ground."""
    low, _ = bounds(parts())
    for o in _group().objects:
        if not o.parent:
            o.location.z += height - low.z
    bpy.context.view_layer.update()


def mirror(name):
    """Copy of a part on the other side. Names become .L and .R, left is +X."""
    ob = part(name)
    here = ".L" if (ob.matrix_world @ (sum((Vector(c) for c in ob.bound_box), Vector()) / 8)).x >= 0 else ".R"
    twin = _mirrored(ob, name + (".R" if here == ".L" else ".L"))
    _rename(ob, name + here)
    return ob, twin


def _shape(name, change):
    ob = part(name)
    m = ob.matrix_world
    back = m.inverted()
    low, high = bounds([ob])
    for v in ob.data.vertices:
        v.co = back @ change(m @ v.co, low, high)
    ob.data.update()
    bpy.context.view_layer.update()
    return ob


def taper(name, top=0.8, axis="z"):
    """Gets narrower (or wider, above 1) towards the upper end of the axis."""
    i = "xyz".index(axis)

    def change(p, low, high):
        t = (p[i] - low[i]) / max(high[i] - low[i], 1e-9)
        mid = (low + high) / 2
        return Vector(p[k] if k == i else mid[k] + (p[k] - mid[k]) * (1 + (top - 1) * t) for k in range(3))
    return _shape(name, change)


def bend(name, degrees, towards="front"):
    """Bends an upright part, the lower end stays where it is."""
    side = Vector(SIDES[towards])

    def change(p, low, high):
        tall = max(high.z - low.z, 1e-9)
        angle = math.radians(degrees)
        if abs(angle) < 1e-4:
            return p
        r = tall / angle
        mid = (low + high) / 2
        t = (p.z - low.z) / tall * angle
        d = (p - mid).dot(side)
        rest = p - side * d
        return Vector((rest.x, rest.y, low.z)) + side * (r - (r - d) * math.cos(t)) + Vector((0, 0, (r - d) * math.sin(t)))
    return _shape(name, change)


def jitter(name, amount, seed=1):
    """Moves points a little at random. Rocks, wood, cloth: enough to look made by hand, 1-4% of the size."""
    rng = np.random.default_rng(seed)
    ob = part(name)
    room = np.full(len(ob.data.vertices), np.inf)
    for e in ob.data.edges:  # never further than a quarter of the shortest edge, or triangles fold over
        a, b = e.vertices
        d = (ob.data.vertices[a].co - ob.data.vertices[b].co).length / 4
        room[a], room[b] = min(room[a], d), min(room[b], d)
    move = rng.normal(0, amount, (len(room), 3))
    length = np.linalg.norm(move, axis=1)
    move *= np.minimum(1, room / np.maximum(length, 1e-9))[:, None]
    for v, d in zip(ob.data.vertices, move):
        v.co += Vector(d)
    ob.data.update()
    return ob


def soft(name, levels=1):
    """Rounds a coarse shape by subdivision."""
    ob = part(name)
    m = ob.modifiers.new("soft", "SUBSURF")
    m.levels = m.render_levels = levels
    _apply(ob, m)
    return ob


def join(name, *others):
    """Several parts become one object. They stay separate shells, which is fine for everything that does not bend."""
    obs = [part(n) for n in others]
    points, faces, mats, slots, smooth = [], [], [], [], []
    for ob in obs:
        m, base = ob.matrix_world, len(points)
        points += [tuple(m @ v.co) for v in ob.data.vertices]
        for f in ob.data.polygons:
            faces.append([i + base for i in f.vertices])
            mat = ob.data.materials[f.material_index] if ob.data.materials else None
            if mat not in mats:
                mats.append(mat)
            slots.append(mats.index(mat))
            smooth.append(f.use_smooth)
    at = tuple(obs[0].matrix_world.translation)
    for ob in obs:
        bpy.data.objects.remove(ob, do_unlink=True)
    new = _add(name, points, faces, at=at)
    for mat in mats:
        new.data.materials.append(mat)
    new.data.polygons.foreach_set("material_index", slots)
    new.data.polygons.foreach_set("use_smooth", smooth)
    return new


# numbers ----------------------------------------------------------------------------------------------------------
def bounds(obs):
    corners = [o.matrix_world @ Vector(c) for o in obs for c in o.bound_box]
    return Vector(min(c[i] for c in corners) for i in range(3)), Vector(max(c[i] for c in corners) for i in range(3))


def _triangles(ob):
    points, faces = _world(ob)
    return sum(len(f) - 2 for f in faces)


def _value(text, low, tall):
    """Head.height, Eye.L.z, Body.width / Head.width. Lengths and heights are shares of the total height."""
    if "/" in text:
        a, b = (_value(t.strip(), low, tall) for t in text.split("/"))
        return a / b
    name, _, what = text.strip().rpartition(".")
    a, b = bounds(parts() if name == "all" else [part(name)])
    if what in ("width", "depth", "height"):
        return (b - a)["width depth height".split().index(what)] / tall
    if what in ("x", "y"):
        return ((a + b) / 2)["xy".index(what)] / tall
    return {"z": ((a + b) / 2).z, "top": b.z, "bottom": a.z}[what] - low.z if tall == 0 else ({"z": ((a + b) / 2).z, "top": b.z, "bottom": a.z}[what] - low.z) / tall


def measure(targets=None, limit=12):
    """Sizes and proportions. targets = {"Head.height": 0.45, "Head.width / Body.width": 1.2}, heights as shares of the whole."""
    obs = parts()
    low, high = bounds(obs)
    size = high - low
    count = {o: _triangles(o) for o in obs}
    total = sum(count.values())
    print(f"size {size.x:.2f} wide, {size.y:.2f} deep, {size.z:.2f} high | lowest point {low.z:+.3f} | {len(obs)} parts, {total} triangles"
          + (f" of {NOW['triangles']}" + ("  <- too many" if total > NOW["triangles"] else "") if NOW["triangles"] else ""))
    for o in sorted(obs, key=lambda o: -max(bounds([o])[1] - bounds([o])[0]))[:limit]:
        a, b = bounds([o])
        print(f"  {o.get(OWN, o.name):14} {b.x - a.x:5.2f} x {b.y - a.y:5.2f} x {b.z - a.z:5.2f}   from {(a.z - low.z) / size.z:4.0%} to {(b.z - low.z) / size.z:4.0%} of the height   {count[o]} tris")
    if len(obs) > limit:
        print(f"  and {len(obs) - limit} smaller parts")
    if abs(low.z) > size.z * 0.01:
        print("  the asset does not stand on height 0, call stand() at the end of the build")
    off = 0
    for text, goal in (targets or {}).items():
        now = _value(text, low, size.z)
        wrong = abs(now - goal) > max(abs(goal) * 0.08, 0.01)
        off += wrong
        print(f"  {'WRONG' if wrong else 'ok   '} {text}: {now:.2f}, wanted {goal:.2f}")
    return {"size": tuple(size), "triangles": total, "wrong": off}


def contacts(gap=0.004):
    """Finds what pictures hide: parts that float, only just touch, sit completely inside others, or flicker on the same plane."""
    obs = parts()
    low, high = bounds(obs)
    big = max(high - low)
    data = {}
    for o in obs:
        points, faces = _world(o)
        data[o] = (points, faces, BVHTree.FromPolygons(points.tolist(), faces), *bounds([o]))
    near = {o: set() for o in obs}
    found = []
    name = lambda o: o.get(OWN, o.name)

    def inside(point, tree):  # odd number of walls on the way out
        hits, at = 0, Vector(point)
        for _ in range(24):
            hit, _, _, _ = tree.ray_cast(at, Vector((0.577, 0.211, 0.789)))
            if hit is None:
                break
            hits += 1
            at = hit + Vector((0.577, 0.211, 0.789)) * big * 1e-5
        return hits % 2 == 1

    distance, hold = {}, {}
    for i, a in enumerate(obs):
        for b in obs[i + 1:]:
            if any(data[a][4][k] + big * 0.02 < data[b][3][k] or data[b][4][k] + big * 0.02 < data[a][3][k] for k in range(3)):
                continue
            small, large = sorted((a, b), key=lambda o: (data[o][4] - data[o][3]).length)
            points = data[small][0][:: max(1, len(data[small][0]) // 400)]
            tested = points[:: max(1, len(points) // 60)]
            deep = [inside(p, data[large][2]) for p in tested]
            crossed = bool(data[a][2].overlap(data[b][2]))
            if crossed or any(deep):
                near[a].add(b)
                near[b].add(a)
                share = sum(deep) / len(deep)
                if share == 1 and not crossed:
                    found.append(f"HIDDEN  {name(small)} is completely inside {name(large)}, nobody sees it")
                depth = max((data[large][2].find_nearest(Vector(p))[3] for p, d in zip(tested, deep) if d), default=0)
                back = data[large][0][:: max(1, len(data[large][0]) // 200)]
                depth = max([depth] + [data[small][2].find_nearest(Vector(p))[3] for p in back if inside(p, data[small][2])])
                depth /= max((data[small][4] - data[small][3]).length, 1e-9)
                hold[small] = max(hold.get(small, (0, large)), (depth, large), key=lambda t: t[0])
                same = 0
                for f in data[small][1][:: max(1, len(data[small][1]) // 300)]:
                    q = [Vector(data[small][0][k]) for k in f[:3]]
                    n = (q[1] - q[0]).cross(q[2] - q[0])
                    c = sum((Vector(data[small][0][k]) for k in f), Vector()) / len(f)
                    _, m, _, d = data[large][2].find_nearest(c)
                    if d is not None and d < big * 2e-4 and n.length > (big * 0.02) ** 2 and abs(n.normalized().dot(m)) > 0.999:
                        same += 1
                if same:
                    found.append(f"FLICKER {name(small)} and {name(large)} have {same} faces in the same place, move one by 1%")
            else:
                d = min(data[large][2].find_nearest(Vector(p))[3] for p in points)
                distance[a, b] = distance[b, a] = d
                if d <= gap * big:
                    near[a].add(b)
                    near[b].add(a)
    found += [f"thin    {name(o)} only just touches {name(b)}, push it in deeper" for o, (depth, b) in hold.items() if depth < 0.015]
    seen, islands = set(), []
    for o in obs:
        if o in seen:
            continue
        todo, island = [o], []
        while todo:
            q = todo.pop()
            if q in seen:
                continue
            seen.add(q)
            island.append(q)
            todo += near[q] - seen
        islands.append(island)
    islands.sort(key=lambda g: -sum((data[o][4] - data[o][3]).length for o in g))
    for island in islands[1:]:
        gaps = [(d, name(b)) for (a, b), d in distance.items() if a in island and b not in island]
        far = f", {min(gaps)[0]:.3f} away from {min(gaps)[1]}" if gaps else ""
        ground = abs(min(data[o][3].z for o in island) - low.z) < big * 0.005
        found.append(f"{'apart  ' if ground else 'FLOATS '} {', '.join(name(o) for o in island[:5])}{far}")
    for line in found[:12] or ["contacts: every part holds on to another one"]:
        print(line)
    if len(found) > 12:
        print(f"and {len(found) - 12} more")
    return found


def run(path):
    """Runs a build file in the open Blender and gives back only what matters: the printed lines, or the line that failed."""
    out = io.StringIO()
    with open(path, encoding="utf8") as f:
        source = f.read()
    try:
        with contextlib.redirect_stdout(out):
            exec(compile(source, path, "exec"), {"__name__": "__main__", "__file__": path})
    except Exception as problem:
        lines = source.splitlines()
        steps = [s for s in traceback.extract_tb(problem.__traceback__) if s.filename == path]
        where = f"line {steps[-1].lineno}: {lines[steps[-1].lineno - 1].strip()[:160]}" if steps else ""
        out.write(f"FAILED {where}\n{type(problem).__name__}: {problem}\n")
    return out.getvalue().strip()


def report(targets=None):
    """measure and contacts together. If something here is wrong, repair it before you look at a picture."""
    result = measure(targets)
    found = contacts()
    bad = result["wrong"] + sum(f.startswith(("FLOATS", "HIDDEN", "FLICKER")) for f in found)
    print("numbers are fine, now look()" if not bad else f"to repair first: {bad}")
    return bad == 0


# pictures ---------------------------------------------------------------------------------------------------------
LETTERS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ.:%-+/"
FONT = "00001e66cdbb366ccf0000003c183060c1831f8000003e060c3041041f8000003e060ce03060df000000061c78b267e1830000003f60c1f03060df0000001e30c1f3366ccf0000003f061830e1830c0000001e66cc63366ccf0000001e66cd99f0618f0000000c1878f123ccd98000003e66cde3366cdf0000000e32c1830606470000003e64cd9b366c9f0000003f60c1f3060c1f8000003f60c1f3060c180000000e32c1837666c78000003366cdfb366cd98000003f183060c1831f8000000f060c183068cf000000336cd1e3c6ccd98000003060c183060c1f8000002166fdfbf66cd98000003376eddb76edd98000001e66cd9b366ccf0000003e66cd9be60c180000001e66cd9b366ccf0200003e66cd9bc64cd88000001e62c1e0f068cf0000003f183060c183060000003366cd9b366ccf00000033664891e3c30600000063c7af5b66cd9b00000033247860c3c499800000332478f0c183060000003f061860830c1f8000000000000000060c000000000060c000060c00000070a1c8610dc28700000000000001c3800000000000002043e102000000000208104081040820"
VIEWS = {"front": (0, 0), "back": (180, 0), "left": (90, 0), "right": (-90, 0), "top": (0, 90), "bottom": (0, -90), "three": (35, 18), "three_back": (-145, 22), "low": (30, -8)}


def _write(picture, x, y, text, colour=(1, 1, 1), size=1):
    """picture = rows from top to bottom."""
    for c in str(text).upper():
        i = LETTERS.find(c)
        if i >= 0:
            bits = int(FONT[i * 20:i * 20 + 20], 16)
            glyph = np.array([(bits >> (76 - k)) & 1 for k in range(77)], bool).reshape(11, 7).repeat(size, 0).repeat(size, 1)
            h, w = glyph.shape
            spot = picture[y:y + h, x:x + w]
            spot[glyph[:spot.shape[0], :spot.shape[1]]] = colour
        x += 7 * size


def _load(path):
    image = bpy.data.images.load(os.path.abspath(bpy.path.abspath(path)), check_existing=False)
    w, h = image.size
    data = np.empty(w * h * image.channels, np.float32)
    image.pixels.foreach_get(data)
    data = data.reshape(h, w, image.channels)[::-1]
    bpy.data.images.remove(image)
    if data.shape[2] < 3:
        data = np.repeat(data[..., :1], 3, 2)
    return data if data.shape[2] == 4 else np.dstack([data, np.ones((h, w), np.float32)])


def _store(picture, path):
    h, w = picture.shape[:2]
    image = bpy.data.images.new("overhaul_sheet", w, h, alpha=False)
    image.pixels.foreach_set(np.dstack([np.clip(picture, 0, 1), np.ones((h, w))])[::-1].astype(np.float32).ravel())
    image.filepath_raw, image.file_format = path, "PNG"
    image.save()
    bpy.data.images.remove(image)


def _fit(picture, w, h, back=0.16):
    """Scales a picture into a tile without stretching it."""
    ph, pw = picture.shape[:2]
    k = min(w / pw, h / ph)
    nw, nh = max(1, int(pw * k)), max(1, int(ph * k))
    ys, xs = (np.arange(nh) + 0.5) / k, (np.arange(nw) + 0.5) / k
    if k < 1:  # mean of the covered area, so that thin lines survive
        table = np.pad(picture[..., :3].cumsum(0).cumsum(1), ((1, 0), (1, 0), (0, 0)))
        y0, y1 = np.floor(np.arange(nh) / k).astype(int), np.minimum(np.ceil((np.arange(nh) + 1) / k).astype(int), ph)
        x0, x1 = np.floor(np.arange(nw) / k).astype(int), np.minimum(np.ceil((np.arange(nw) + 1) / k).astype(int), pw)
        area = ((y1 - y0)[:, None] * (x1 - x0)[None])[..., None]
        small = (table[y1][:, x1] - table[y0][:, x1] - table[y1][:, x0] + table[y0][:, x0]) / area
    else:
        small = picture[np.minimum(ys.astype(int), ph - 1)][:, np.minimum(xs.astype(int), pw - 1), :3]
    out = np.full((h, w, 3), back, np.float32)
    y, x = (h - nh) // 2, (w - nw) // 2
    out[y:y + nh, x:x + nw] = small
    return out


def _folder():
    base = os.path.dirname(bpy.data.filepath) if bpy.data.filepath else tempfile.gettempdir()
    path = os.path.join(base, "overhaul_check")
    os.makedirs(path, exist_ok=True)
    return path


def _override(kind):
    name = "K_view_" + kind
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    if bpy.app.version < (5, 0, 0):
        mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.clear()
    end = tree.nodes.new("ShaderNodeOutputMaterial")
    if kind == "black":
        shader = tree.nodes.new("ShaderNodeEmission")
        shader.inputs[0].default_value = (0, 0, 0, 1)
    else:
        shader = tree.nodes.new("ShaderNodeBsdfPrincipled")
        shader.inputs["Base Color"].default_value = (0.42, 0.42, 0.44, 1)
        shader.inputs["Roughness"].default_value = 0.38
        if kind == "parts":
            info, hue = tree.nodes.new("ShaderNodeObjectInfo"), tree.nodes.new("ShaderNodeHueSaturation")
            hue.inputs["Color"].default_value = (0.75, 0.12, 0.1, 1)
            tree.links.new(info.outputs["Random"], hue.inputs["Hue"])
            tree.links.new(hue.outputs[0], shader.inputs["Base Color"])
        if kind == "wire":
            wire, mix = tree.nodes.new("ShaderNodeWireframe"), tree.nodes.new("ShaderNodeMixRGB")
            wire.use_pixel_size = True
            wire.inputs[0].default_value = 1.1
            mix.inputs[1].default_value, mix.inputs[2].default_value = (0.5, 0.5, 0.52, 1), (0.01, 0.02, 0.05, 1)
            tree.links.new(wire.outputs[0], mix.inputs[0])
            tree.links.new(mix.outputs[0], shader.inputs["Base Color"])
    tree.links.new(shader.outputs[0], end.inputs[0])
    return mat


class _quiet:
    """Blender and its exporters write dozens of lines per picture. Nobody needs them, and an agent pays for every one."""

    def __enter__(self):
        sys.stdout.flush()
        self.keep, self.none = [os.dup(1), os.dup(2)], os.open(os.devnull, os.O_WRONLY)
        os.dup2(self.none, 1)
        os.dup2(self.none, 2)
        self.out = contextlib.redirect_stdout(io.StringIO())
        self.out.__enter__()
        logging.disable(logging.INFO)

    def __exit__(self, *problem):
        logging.disable(logging.NOTSET)
        self.out.__exit__(*problem)
        for i, k in zip((1, 2), self.keep):
            os.dup2(k, i)
            os.close(k)
        os.close(self.none)


class _Studio:
    """Own scene with own camera, light and ground. The user's scene, view and selection stay as they are."""

    def __init__(self, obs, figure=0.0, samples=10):
        self.obs = obs
        self.low, self.high = bounds(obs)
        self.size = self.high - self.low
        self.big = max(self.size)
        self.scene = s = bpy.data.scenes.new("overhaul_studio")
        self.own = []
        for o in obs:
            s.collection.objects.link(o)
        s.render.engine = "CYCLES"  # the same picture everywhere, also without a window or graphics card
        s.cycles.device, s.cycles.samples, s.cycles.max_bounces = "CPU", samples, 3
        try:
            s.cycles.use_denoising = True
            s.cycles.denoiser = "OPENIMAGEDENOISE"
        except (AttributeError, TypeError):
            pass
        s.render.use_persistent_data = True
        s.render.resolution_percentage = 100
        s.render.image_settings.file_format = "PNG"
        s.view_settings.view_transform = "Standard"
        world = bpy.data.worlds.new("overhaul_studio")
        if bpy.app.version < (5, 0, 0):
            world.use_nodes = True
        self.back = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
        s.world = self.world = world
        self.camera = self._object("camera", bpy.data.cameras.new("overhaul_studio"))
        s.camera = self.camera
        self.sun = self._object("sun", bpy.data.lights.new("overhaul_studio", "SUN"))
        self.sun.data.energy, self.sun.data.angle = 2.6, 0.15
        ground = bpy.data.meshes.new("overhaul_studio")
        self.floor = self.low.z if abs(self.low.z) > self.size.z * 0.25 else 0.0
        r = self.big * 40
        ground.from_pydata([(-r, -r, self.floor), (r, -r, self.floor), (r, r, self.floor), (-r, r, self.floor)], [], [(0, 1, 2, 3)])
        self.ground = self._object("ground", ground)
        mat = bpy.data.materials.new("overhaul_studio")
        if bpy.app.version < (5, 0, 0):
            mat.use_nodes = True
        t = mat.node_tree
        shader = next(n for n in t.nodes if n.type == "BSDF_PRINCIPLED")
        shader.inputs["Roughness"].default_value = 1
        check, place_ = t.nodes.new("ShaderNodeTexChecker"), t.nodes.new("ShaderNodeNewGeometry")
        check.inputs["Scale"].default_value = 1.0  # one square = one unit
        check.inputs["Color1"].default_value, check.inputs["Color2"].default_value = (0.40, 0.42, 0.45, 1), (0.33, 0.35, 0.38, 1)
        t.links.new(place_.outputs["Position"], check.inputs["Vector"])
        t.links.new(check.outputs["Color"], shader.inputs["Base Color"])
        ground.materials.append(mat)
        self.ground_mat = mat
        self.figure = None
        if figure:
            k = figure / 5
            bm = bmesh.new()
            for size, at in (((2, 1, 2), (0, 0, 3)), ((1.2, 1.2, 1.1), (0, 0, 4.5)), ((0.95, 1, 2), (0.5, 0, 1)), ((0.95, 1, 2), (-0.5, 0, 1)), ((0.95, 1, 2), (1.5, 0, 3)), ((0.95, 1, 2), (-1.5, 0, 3))):
                made = bmesh.ops.create_cube(bm, size=1)["verts"]
                bmesh.ops.transform(bm, matrix=Matrix.Translation(Vector(at) * k) @ Matrix.Diagonal((*(v * k for v in size), 1)), verts=made)
            mesh = bpy.data.meshes.new("overhaul_studio")
            bm.to_mesh(mesh)
            bm.free()
            self.figure = self._object("figure", mesh)
            self.figure.location = (self.low.x - 2.4 * k, (self.low.y + self.high.y) / 2, self.floor)

    def _object(self, name, data):
        ob = bpy.data.objects.new("overhaul_" + name, data)
        self.scene.collection.objects.link(ob)
        self.own.append(ob)
        return ob

    def shot(self, view, w, h, path):
        """view: a name from VIEWS or gameNN for the size on the screen from NN units away, plus /clay /parts /black /wire."""
        name, _, kind = view.partition("/")
        s, camera = self.scene, self.camera
        far = float(name[4:] or 25) if name.startswith("game") else 0
        yaw, pitch = VIEWS["three" if far else name]
        yaw, pitch = math.radians(yaw), math.radians(pitch)
        toward = Vector((math.sin(yaw) * math.cos(pitch), -math.cos(yaw) * math.cos(pitch), math.sin(pitch)))
        middle = (self.low + self.high) / 2
        with_figure = self.figure is not None and name == "front" and not kind == "black"
        low = Vector(self.low)
        if with_figure:
            low.x = self.figure.location.x - self.figure.dimensions.x / 2
            high = Vector((self.high.x, self.high.y, max(self.high.z, self.floor + self.figure.dimensions.z)))
            middle = (low + high) / 2
        else:
            high = self.high
        turn = (-toward).to_track_quat("-Z", "Y")
        camera.rotation_mode = "QUATERNION"
        camera.rotation_quaternion = turn
        camera.data.clip_start, camera.data.clip_end = self.big * 0.01, self.big * 200
        right, up = turn @ Vector((1, 0, 0)), turn @ Vector((0, 1, 0))
        corners = [Vector((x, y, z)) - middle for x in (low.x, high.x) for y in (low.y, high.y) for z in (low.z, high.z)]
        wide, tall = (2 * max(abs(c.dot(a)) for c in corners) for a in (right, up))
        if pitch and abs(pitch) < 1.5 or far:
            camera.data.type, camera.data.angle = "PERSP", math.radians(28)
            camera.data.sensor_fit = "AUTO"
            space = max(wide / min(1, w / h), tall * max(1, w / h)) * 1.12
            camera.location = middle + toward * (space / 2 / math.tan(math.radians(14)) + max(c.dot(toward) for c in corners) * 0.6)
        else:
            camera.data.type = "ORTHO"
            camera.data.ortho_scale = max(wide / min(1, w / h), tall * max(1, w / h)) * 1.14
            camera.location = middle + toward * self.big * 20
        light = Vector((math.sin(yaw - 0.75), -math.cos(yaw - 0.75), 0.95 if pitch > -0.05 else 0.4))  # always from the upper left of the picture
        self.sun.rotation_euler = (-light).to_track_quat("-Z", "Y").to_euler()
        black = kind == "black"
        s.view_layers[0].material_override = _override(kind) if kind in ("clay", "parts", "black", "wire") else None
        self.ground.hide_render = black or abs(pitch) > 1.5 or pitch < 0
        self.sun.hide_render = black
        if self.figure:
            self.figure.hide_render = not with_figure
        self.back.inputs[0].default_value = (1, 1, 1, 1) if black else (0.50, 0.56, 0.64, 1)
        self.back.inputs[1].default_value = 1.0 if black else 0.75
        if far:  # as many pixels as on a 1080p screen with a field of view of 70 degrees
            pixels = max(12, int(self.big * 1.25 / (2 * far * math.tan(math.radians(35))) * 1080))
            w = h = min(pixels, w, h)
        s.render.resolution_x, s.render.resolution_y = w, h
        s.render.filepath = path
        with _quiet():
            bpy.ops.render.render(write_still=True, scene=s.name)
        return _load(path)[..., :3], (max(wide, tall) * 1.14 / max(w, h) if not far else 0)

    def close(self):
        for o in self.own:
            data = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            for store in (bpy.data.meshes, bpy.data.cameras, bpy.data.lights):
                if data.name in store and store.get(data.name) is data:
                    store.remove(data)
                    break
        bpy.data.scenes.remove(self.scene)
        bpy.data.worlds.remove(self.world)
        bpy.data.materials.remove(self.ground_mat)
        for m in [m for m in bpy.data.materials if m.name.startswith("K_view_")]:
            bpy.data.materials.remove(m)


def look(views=("three", "front", "right", "three_back/clay"), size=768, ref=None, figure=0.0, assets=None, path=None, samples=10):
    """One picture with several views. Costs about size x size / 784 tokens, so one per round is enough.

    views: front back left right top three three_back low, or game25 = as small as it really is from 25 units away.
    Add /clay for form, /black for the outline, /parts for one colour per part, /wire for the triangles.
    ref = reference picture as the first tile. figure = height of a person next to it, 5 for Roblox, 1.8 in metres.
    assets = ["Cat", "Dog"]: one tile per asset, for a whole collection."""
    tiles = []
    jobs = [(a, v) for a in assets for v in (views if len(views) == 1 else ("three",))] if assets else [(None, v) for v in views]
    count = len(jobs) + bool(ref)
    cols = math.ceil(math.sqrt(count))
    rows = math.ceil(count / cols)
    w = size // cols
    h = w
    folder = _folder()
    studio, last = None, object()
    try:
        for asset, view in jobs:
            if asset != last or studio is None:
                if studio:
                    studio.close()
                studio, last = _Studio(parts(asset), figure, samples), asset
            picture, _ = studio.shot(view, w, h, os.path.join(folder, "_tile.png"))
            tile = _fit(picture, w, h) if picture.shape[0] == h else np.full((h, w, 3), 0.62, np.float32)
            if picture.shape[0] != h:  # real size in the middle
                y, x = (h - picture.shape[0]) // 2, (w - picture.shape[1]) // 2
                tile[y:y + picture.shape[0], x:x + picture.shape[1]] = picture
            tiles.append((asset or view, tile))
    finally:
        if studio:
            studio.close()
    if ref:
        tiles.insert(0, ("reference", _fit(_load(ref)[..., :3], w, h)))
    sheet = np.full((rows * h, cols * w, 3), 0.16, np.float32)
    for i, (label, tile) in enumerate(tiles):
        y, x = i // cols * h, i % cols * w
        sheet[y:y + h, x:x + w] = tile
        sheet[y:y + 15, x:x + len(label) * 7 + 6] = 0.08
        _write(sheet, x + 3, y + 2, label)
        sheet[y + h - 1, x:x + w] = 0.08
        sheet[y:y + h, x + w - 1] = 0.08
    path = path or os.path.join(folder, f"{NOW['asset'] or 'look'}.png")
    _store(sheet, path)
    if os.path.exists(os.path.join(folder, "_tile.png")):
        os.remove(os.path.join(folder, "_tile.png"))
    print(f"look: {path} ({sheet.shape[1]}x{sheet.shape[0]}, about {math.ceil(sheet.shape[1] / 28) * math.ceil(sheet.shape[0] / 28)} tokens)")
    return path


def _mask(picture):
    """What belongs to the thing: alpha if there is any, otherwise everything that differs from the border."""
    e = max(1, min(picture.shape[:2]) // 60)
    picture = picture[e:-e, e:-e]  # frames and cut edges do not count
    if picture.shape[2] == 4 and picture[..., 3].min() < 0.5:
        return picture[..., 3] > 0.5
    c = picture[..., :3]
    rim = np.concatenate([c[0], c[-1], c[:, 0], c[:, -1]])
    return np.abs(c - np.median(rim, 0)).max(-1) > 0.10


def _cropped(mask, tall=400):
    if not mask.any():
        raise ValueError("nothing found in the picture, it needs a plain background")
    rows, cols = mask.sum(1), mask.sum(0)
    ys, xs = np.nonzero(rows > rows.max() * 0.01)[0], np.nonzero(cols > cols.max() * 0.01)[0]
    m = mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    k = m.shape[0] / tall
    wide = max(1, int(round(m.shape[1] / k)))
    return m[np.minimum(((np.arange(tall) + 0.5) * k).astype(int), m.shape[0] - 1)][:, np.minimum(((np.arange(wide) + 0.5) * k).astype(int), m.shape[1] - 1)]


def compare(ref, view="front", path=None):
    """Outline of the model against a reference picture from the same side, both scaled to the same height.
    Tells where it is too wide or too narrow. Red in the picture: missing, blue: too much."""
    studio = _Studio(parts(), samples=4)
    try:
        folder = _folder()
        picture, _ = studio.shot(view + "/black", 512, 512, os.path.join(folder, "_tile.png"))
    finally:
        studio.close()
    mine, theirs = _cropped(picture[..., :3].mean(-1) < 0.5), _cropped(_mask(_load(ref)))
    w = max(mine.shape[1], theirs.shape[1]) + 20
    a, b = np.zeros((400, w), bool), np.zeros((400, w), bool)
    for big, small in ((a, mine), (b, theirs)):
        x = (w - small.shape[1]) // 2
        big[:, x:x + small.shape[1]] = small
    same = (a & b).sum() / (a | b).sum()
    print(f"outline {view}: {same:.0%} the same. Width compared to height: {mine.shape[1] / 400:.2f}, reference {theirs.shape[1] / 400:.2f}")
    for i in range(10):
        band = slice(i * 40, i * 40 + 40)
        ma, mb = a[band].sum(1).mean() / 400, b[band].sum(1).mean() / 400
        if abs(ma - mb) > max(0.05 * mb, 0.02):
            print(f"  {90 - i * 10:3}-{100 - i * 10}% of the height: {ma:.2f} wide, reference {mb:.2f}  <- {'too wide' if ma > mb else 'too narrow'}")
    out = np.ones((400, w, 3), np.float32)
    out[a & b], out[b & ~a], out[a & ~b] = 0.55, (0.9, 0.15, 0.1), (0.15, 0.35, 0.95)
    path = path or os.path.join(folder, f"{NOW['asset']}_compare.png")
    _store(out, path)
    print(f"compare: {path}")
    return same


# finish -----------------------------------------------------------------------------------------------------------
def palette(gradient=0.22, path=None, share=0.5):
    """All plain colours of the asset become one small texture and one material: a column per colour, lighter and warmer
    towards the top, darker and cooler towards the bottom. One draw call, and nothing looks flat any more. Last step before export.
    share = how much of the gradient runs over the single part, the rest runs over the whole asset."""
    obs = parts()
    low, high = bounds(obs)
    plain = {}
    for o in obs:
        for slot in o.material_slots:
            m = slot.material
            shader = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if m and m.node_tree else None
            if shader and not shader.inputs["Base Color"].is_linked and shader.inputs["Metallic"].default_value < 0.5 and shader.inputs["Emission Strength"].default_value == 0:
                plain[m.name] = (tuple(shader.inputs["Base Color"].default_value)[:3], shader.inputs["Roughness"].default_value)
    if not plain:
        print("palette: no plain colours found")
        return None
    names = list(plain)
    wide = max(16, 2 ** math.ceil(math.log2(len(names) * 4)))
    tall, step = 64, wide // len(names)
    picture = np.zeros((tall, wide, 3), np.float32)
    t = np.linspace(1, 0, tall)[:, None]
    for i, n in enumerate(names):
        c = np.array(plain[n][0])
        c = np.where(c <= 0.0031308, c * 12.92, 1.055 * np.maximum(c, 1e-9) ** (1 / 2.4) - 0.055)
        dark = c * (1 - gradient * 1.1) * np.array([0.96, 0.97, 1.06])
        light = c + (1 - c) * gradient * 0.45 * np.array([1.0, 0.96, 0.82])
        column = np.where(t > 0.5, c + (light - c) * (t - 0.5) * 2, dark + (c - dark) * t * 2)
        picture[:, i * step:(i + 1) * step if i < len(names) - 1 else wide] = column[:, None]
    path = path or os.path.join(_folder(), f"{NOW['asset']}_Color.png")
    _store(picture, path)
    image = bpy.data.images.load(path, check_existing=False)
    image.name = f"{NOW['asset']}_Color"
    image.pack()
    name = f"{NOW['asset']}_Palette"
    if name in bpy.data.materials:
        bpy.data.materials.remove(bpy.data.materials[name])
    mat = material("#ffffff", rough=round(float(np.mean([v[1] for v in plain.values()])), 2)).copy()
    mat.name = name
    node = mat.node_tree.nodes.new("ShaderNodeTexImage")
    node.image, node.extension = image, "EXTEND"
    mat.node_tree.links.new(node.outputs["Color"], next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"])
    for o in obs:
        mesh, m = o.data, o.matrix_world
        a, b = bounds([o])
        uv = mesh.uv_layers.get("UVMap") or mesh.uv_layers.new(name="UVMap")
        old = [s.name if s else None for s in mesh.materials]
        rise = []
        for v in mesh.vertices:
            z = (m @ v.co).z
            rise.append(share * (z - a.z) / max(b.z - a.z, 1e-6) + (1 - share) * (z - low.z) / max(high.z - low.z, 1e-6))
        keep = [s for s in mesh.materials if s and s.name not in plain]
        slots = []
        for f in mesh.polygons:
            n = old[f.material_index] if old else None
            if n in plain:
                u = (names.index(n) + 0.5) * step / wide
                for k in f.loop_indices:
                    uv.data[k].uv = (u, 0.02 + 0.96 * rise[mesh.loops[k].vertex_index])
                slots.append(0)
            else:
                slots.append(1 + [s.name for s in keep].index(n) if n else 0)
        mesh.materials.clear()
        for s in [mat] + keep:
            mesh.materials.append(s)
        mesh.polygons.foreach_set("material_index", slots)
    print(f"palette: {len(names)} colours in one texture of {wide}x{tall}, {path}")
    return mat


def save(note=""):
    """Numbered copy next to the .blend file. The open file keeps its name. Do this before every big change."""
    base = os.path.splitext(bpy.data.filepath)[0] if bpy.data.filepath else os.path.join(_folder(), NOW["asset"] or "model")
    i = 1
    while any(f.startswith(os.path.basename(base) + f"_v{i:03}") for f in os.listdir(os.path.dirname(base))):
        i += 1
    path = f"{base}_v{i:03}{'_' + note if note else ''}.blend"
    with _quiet():
        bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    print(f"saved {path}")
    return path


def _export_file(path):
    if path.lower().endswith(".fbx"):
        bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"MESH"}, apply_scale_options="FBX_SCALE_UNITS", path_mode="COPY", embed_textures=True, bake_anim=False, add_leaf_bones=False, mesh_smooth_type="FACE")
    else:
        bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True, export_apply=False, export_animations=False)


def export(path, engine="roblox", names=None):
    """Finished copy of the asset as GLB or FBX. Applies modifiers, scale and rotation on copies, then reads the file and counts."""
    limit = 20000 if engine == "roblox" else 0
    path = os.path.abspath(bpy.path.abspath(path))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    graph = bpy.context.evaluated_depsgraph_get()
    group = bpy.data.collections.new("overhaul_export")
    bpy.context.scene.collection.children.link(group)
    before = [o for o in bpy.context.view_layer.objects if o.select_get()]
    active = bpy.context.view_layer.objects.active
    copies = []
    try:
        for o in ([part(n) for n in names] if names else parts()):
            mesh = bpy.data.meshes.new_from_object(o.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
            at = o.matrix_world.translation.copy()
            mesh.transform(Matrix.Translation(-at) @ o.matrix_world)
            if o.matrix_world.determinant() < 0:
                mesh.flip_normals()
            mesh.name = o.get(OWN, o.name).replace(".", "_")
            copy = bpy.data.objects.new(mesh.name, mesh)
            copy.location = at
            group.objects.link(copy)
            copies.append(copy)
            count = sum(len(p.vertices) - 2 for p in mesh.polygons)
            if limit and count > limit:
                print(f"  {mesh.name}: {count} triangles, Roblox takes {limit} per mesh")
            if engine == "roblox" and len({p.material_index for p in mesh.polygons}) > 1:
                print(f"  {mesh.name}: several materials in one mesh. Call palette() before, or bake them into one texture")
        for o in bpy.context.view_layer.objects:
            o.select_set(o in copies)
        bpy.context.view_layer.objects.active = copies[0]
        with _quiet():
            _export_file(path)
    finally:
        for c in copies:
            mesh = c.data
            bpy.data.objects.remove(c, do_unlink=True)
            bpy.data.meshes.remove(mesh)
        bpy.data.collections.remove(group)
        for o in before:
            o.select_set(True)
        bpy.context.view_layer.objects.active = active
    line = f"exported {path}, {os.path.getsize(path) / 1024:.0f} KB"
    if path.lower().endswith(".glb"):
        with open(path, "rb") as f:
            f.seek(12)
            length = struct.unpack("<I4x", f.read(8))[0]
            doc = json.loads(f.read(length))
        get = lambda i: doc["accessors"][i]
        prims = [p for m in doc.get("meshes", []) for p in m["primitives"]]
        line += f": {len(doc.get('meshes', []))} meshes, {sum(get(p['indices'])['count'] // 3 for p in prims)} triangles, {len(doc.get('materials', []))} materials"
    print(line)
    return path

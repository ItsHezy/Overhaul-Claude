"""Breaks a mesh into pieces that fit together like a puzzle (Voronoi), for Blender 4.5 and newer.

    from fracture import *
    pieces = fracture(crate, "wood", hit=(0, -0.5, 0.8), count=16)           wood, stone, glass, ceramic, ice
    report(crate, pieces)                                                    volume, sizes, triangles, what is wrong
    explode(pieces, 0.3)                                                     moves them apart to look at them, explode(pieces, 0) back
    save(pieces, "crate_broken.fbx")                                         or .glb. One object per piece, centre of mass as origin

The original stays and is only copied. `hit` is where it gets struck, in world space: small pieces there, big ones far away.
Inside faces get their own material ("<name> inside", or inside=material) and the attribute "inside" for a texture.
Pieces carry the property "wave": 0 breaks first, 2 last, for walls that crumble with every hit.
The mesh must be closed. Order in the game: show the whole object, swap at the moment of the hit, push the pieces (scripts/fracture.luau).
"""
import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector, noise

# stretch along the grain, how strongly pieces shrink near the hit, roughness of the break (share of the size), least share of the volume
KINDS = {
    "stone": (1.0, 1.6, 0.012, 0.004), "wood": (0.16, 1.0, 0.006, 0.004), "ceramic": (1.0, 2.0, 0.0, 0.004),
    "glass": (1.0, 0.0, 0.0, 0.001), "ice": (1.0, 1.2, 0.0, 0.004),
}


def _volume(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    v = abs(bm.calc_volume())
    bm.free()
    return v


def _closed(bm):
    return all(len(e.link_faces) == 2 for e in bm.edges)


def _inside(tree, p):
    """Rays in three directions vote, one alone can slip through an edge."""
    votes = 0
    for d in (Vector((0.31, 0.17, 0.93)), Vector((-0.87, 0.41, 0.27)), Vector((0.21, -0.95, 0.23))):
        n, at = 0, p.copy()
        while n < 64:
            hit = tree.ray_cast(at, d)
            if hit[0] is None:
                break
            n += 1
            at = hit[0] + d * 1e-5
        votes += n % 2
    return votes >= 2


def _seeds(r, tree, low, high, kind, hit, count, pull):
    size = high - low
    big = max(size)
    if kind == "glass":  # cracks run away from the hit, rings cross them
        thin = min(range(3), key=lambda i: size[i])
        a, b = [i for i in range(3) if i != thin]
        spokes = max(6, round(count ** 0.5 * 1.9))
        rings = max(2, round(count / spokes))
        out = []
        start = min(size[a], size[b]) * 0.07
        reach = max((Vector((x, y)) - Vector((hit[a], hit[b]))).length for x in (low[a], high[a]) for y in (low[b], high[b]))
        for k in range(rings + 1):
            radius = start * (reach / start) ** (k / max(rings, 1)) * 0.86
            turn = r.uniform(0, 1)
            n = max(4, round(spokes * (0.6 + 0.4 * k / max(rings, 1))))
            for i in range(n):
                angle = (i + turn + r.uniform(-0.28, 0.28)) / n * math.tau
                q = Vector((0, 0, 0))
                q[a], q[b], q[thin] = hit[a] + math.cos(angle) * radius * r.uniform(0.82, 1.2), hit[b] + math.sin(angle) * radius * r.uniform(0.82, 1.2), (low[thin] + high[thin]) / 2
                if low[a] <= q[a] <= high[a] and low[b] <= q[b] <= high[b]:
                    out.append(q)
        return out
    points = []
    tries = 0
    while len(points) < count and tries < count * 400:
        tries += 1
        if hit is not None and r.random() < 0.55 and pull:
            q = hit + Vector([r.gauss(0, 1) for _ in range(3)]) * big * 0.16
        else:
            q = Vector([r.uniform(low[i], high[i]) for i in range(3)])
        if any(not low[i] <= q[i] <= high[i] for i in range(3)) or not _inside(tree, q):
            continue
        far = (q - hit).length / big if hit is not None else 0.6
        room = big * (0.62 / count ** (1 / 3)) * (0.35 + pull * min(far, 0.8)) / (1 + 0.004 * tries)  # keeps the pieces apart
        if all((q - p).length > room for p in points):
            points.append(q)
    return points


def _cell(source, seeds, i):
    """The part of the mesh that lies closer to seed i than to any other: one straight cut per neighbour."""
    bm = source.copy()
    inner = bm.faces.layers.int["inside"]
    me = seeds[i]
    for other in sorted((s for k, s in enumerate(seeds) if k != i), key=lambda s: (s - me).length):
        if not bm.verts:
            break
        middle, away = (me + other) / 2, (other - me).normalized()
        reach = max((v.co - me).length for v in bm.verts)
        if (middle - me).length > reach:
            break  # sorted by distance: nothing further away can cut this piece
        if all((v.co - middle).dot(away) <= 1e-7 for v in bm.verts):
            continue
        cut = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-6, plane_co=middle, plane_no=away, clear_outer=True)
        rim = [e for e in cut["geom_cut"] if isinstance(e, bmesh.types.BMEdge) and e.is_valid and len(e.link_faces) == 1]
        if rim:
            made = bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=True, edges=rim, normal=away)
            for f in made["geom"]:
                if isinstance(f, bmesh.types.BMFace):
                    f[inner] = 1
                    f.smooth = False
                    if f.normal.dot(away) < 0:
                        f.normal_flip()
    return bm


def _rough(bm, inner, amount, detail):
    """Uneven break. The shift depends on the place in space only, so both sides of a crack still fit into each other."""
    faces = [f for f in bm.faces if f[inner]]
    if not faces:
        return
    bmesh.ops.triangulate(bm, faces=[f for f in faces if len(f.verts) > 4])
    edges = {e for f in bm.faces if f[inner] for e in f.edges}
    bmesh.ops.subdivide_edges(bm, edges=list(edges), cuts=detail, use_grid_fill=True)
    bm.normal_update()
    for v in bm.verts:
        kinds = [f for f in v.link_faces if f[inner]]
        if not kinds:
            continue
        shift = noise.noise_vector(v.co / (amount * 6)) * amount + noise.noise_vector(v.co / (amount * 2.2)) * amount * 0.4
        outer = [f.normal for f in v.link_faces if not f[inner]]
        for n in outer:  # the crack may wander on the surface, but the surface keeps its shape
            shift -= n * shift.dot(n)
        if len({tuple(round(c, 2) for c in n) for n in outer}) > 1:
            continue
        v.co += shift


def fracture(ob, kind="stone", hit=None, count=14, inside=None, grain=None, rough=None, seed=0, waves=3):
    """Makes the pieces and returns them. More than 30 pieces are rarely seen, small bits belong into a particle effect."""
    stretch, pull, bumpy, least = KINDS[kind]
    r = random.Random(seed)
    graph = bpy.context.evaluated_depsgraph_get()
    whole = bmesh.new()
    whole.from_object(ob, graph)
    whole.transform(ob.matrix_world)
    bmesh.ops.remove_doubles(whole, verts=whole.verts, dist=1e-6)
    if not _closed(whole):
        print(f"- {ob.name}: the mesh is not closed, pieces will have holes. Fill it first (blender_check.py shows where)")
    whole.faces.layers.int.new("inside")
    co = [v.co for v in whole.verts]
    low, high = Vector([min(c[i] for c in co) for i in range(3)]), Vector([max(c[i] for c in co) for i in range(3)])
    size = high - low
    axis = "xyz".index(grain) if grain else max(range(3), key=lambda i: size[i])
    squeeze = Matrix.Identity(4)
    if stretch != 1:  # splinters: measure distances along the grain as shorter than they are
        squeeze[axis][axis] = stretch
    whole.transform(squeeze)
    point = squeeze @ (Vector(hit) if hit is not None else (low + high) / 2 + Vector((0, 0, size.z / 2)))
    co = [v.co for v in whole.verts]
    low, high = Vector([min(c[i] for c in co) for i in range(3)]), Vector([max(c[i] for c in co) for i in range(3)])
    from mathutils.bvhtree import BVHTree
    seeds = _seeds(r, BVHTree.FromBMesh(whole), low, high, kind, point, count, pull)
    total = abs(whole.calc_volume())
    home = bpy.data.collections.new(f"{ob.name} broken")
    bpy.context.scene.collection.children.link(home)
    if inside is None:
        inside = bpy.data.materials.new(f"{ob.name} inside")
        if bpy.app.version < (5, 0, 0):
            inside.use_nodes = True
        base = ob.data.materials[0].diffuse_color if ob.data.materials and ob.data.materials[0] else (0.5, 0.5, 0.5, 1)
        inside.diffuse_color = [min(1, c * 1.25 + 0.03) for c in base[:3]] + [1]
        inside.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = inside.diffuse_color
        inside.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.85
    pieces, lost = [], 0.0
    back = squeeze.inverted()
    for i in range(len(seeds)):
        bm = _cell(whole, seeds, i)
        islands = _islands(bm)
        for part in islands:
            one = bm if len(islands) == 1 else _only(bm, part)
            if len(one.faces) < 4:
                continue
            share = abs(one.calc_volume()) / total
            if share < least:
                lost += share
                if one is not bm:
                    one.free()
                continue
            one.transform(back)
            layer = one.faces.layers.int["inside"]
            amount = (rough if rough is not None else bumpy) * max(size)
            if amount:
                _rough(one, layer, amount, 2)
            slots = [m for m in ob.data.materials] or [None]
            for f in one.faces:
                if f[layer]:
                    f.material_index = len(slots)
            bmesh.ops.triangulate(one, faces=[f for f in one.faces if len(f.verts) > 4])
            bmesh.ops.recalc_face_normals(one, faces=one.faces)
            middle = _mass(one)
            one.transform(Matrix.Translation(-middle))
            mesh = bpy.data.meshes.new(f"{ob.name}_{len(pieces) + 1:02d}")
            one.to_mesh(mesh)
            for m in slots:
                mesh.materials.append(m)
            mesh.materials.append(inside)
            new = bpy.data.objects.new(mesh.name, mesh)
            home.objects.link(new)
            new.location = middle
            new["share"] = share
            new["far"] = ((squeeze @ middle) - point).length
            pieces.append(new)
            if one is not bm:
                one.free()
        bm.free()
    whole.free()
    pieces.sort(key=lambda p: p["far"])
    for k, p in enumerate(pieces):
        p["wave"] = min(waves - 1, k * waves // max(len(pieces), 1))
    print(f"- {ob.name}: {len(pieces)} pieces" + (f", crumbs with {lost:.1%} of the volume left out, let particles do them" if lost > 0.0005 else ""))
    return pieces


def _islands(bm):
    """Hollow or bent things can fall into several bodies inside one cell."""
    bm.verts.index_update()
    left, out = set(bm.verts), []
    while left:
        todo, group = [left.pop()], []
        while todo:
            v = todo.pop()
            group.append(v)
            for e in v.link_edges:
                w = e.other_vert(v)
                if w in left:
                    left.remove(w)
                    todo.append(w)
        out.append({v.index for v in group})
    return out


def _only(bm, keep):
    new = bm.copy()
    new.verts.index_update()
    bmesh.ops.delete(new, geom=[v for v in new.verts if v.index not in keep], context="VERTS")
    return new


def _mass(bm):
    total, at = 0.0, Vector()
    for a, b, c in ((l[0].vert.co, l[1].vert.co, l[2].vert.co) for l in bm.calc_loop_triangles()):
        v = a.dot(b.cross(c)) / 6
        total += v
        at += (a + b + c) / 4 * v
    return at / total if abs(total) > 1e-12 else sum((v.co for v in bm.verts), Vector()) / max(len(bm.verts), 1)


def explode(pieces, amount=0.3):
    """Pulls the pieces apart from their common centre. 0 puts them back."""
    for p in pieces:
        if "home" not in p:
            p["home"] = p.location[:]
    centre = sum((Vector(p["home"]) for p in pieces), Vector()) / len(pieces)
    for p in pieces:
        p.location = centre + (Vector(p["home"]) - centre) * (1 + amount)


def report(ob, pieces, triangles=400):
    """What a game notices: gaps, equal sizes, too many triangles, holes."""
    print("== FRACTURE ==")
    bad = []
    shares = sorted((p["share"] for p in pieces), reverse=True)
    whole = bmesh.new()
    whole.from_object(ob, bpy.context.evaluated_depsgraph_get())
    whole.transform(ob.matrix_world)
    total = abs(whole.calc_volume())
    whole.free()
    got = sum(_volume(p) for p in pieces) / total
    tris = [sum(len(f.vertices) - 2 for f in p.data.polygons) for p in pieces]
    print(f"  {len(pieces)} pieces, biggest {shares[0]:.0%}, smallest {shares[-1]:.1%}, together {got:.1%} of the volume, {sum(tris)} triangles, {max(tris)} in one")
    if abs(got - 1) > 0.03:
        bad.append(f"the pieces have {got:.0%} of the volume. Open mesh, or many crumbs left out")
    if len(shares) > 5 and shares[0] / shares[len(shares) // 2] < 2:
        bad.append("all pieces are about equally big, that looks like a pattern. Set `hit`, or another seed")
    if max(tris) > triangles:
        bad.append(f"a piece has {max(tris)} triangles. rough=0, or a simpler mesh before breaking")
    if len(pieces) > 40:
        bad.append("more than 40 moving bodies per object. Fewer pieces, and particles for the rest")
    for p in pieces:
        bm = bmesh.new()
        bm.from_mesh(p.data)
        if not _closed(bm):
            bad.append(f"{p.name} is not closed")
        bm.free()
    for b in bad[:12] or ["ok"]:
        print("- " + b)
    return bad


def save(pieces, path):
    """One file with all pieces. For Roblox FBX with the pieces as separate MeshParts, collision `Hull`."""
    explode(pieces, 0)
    for o in bpy.context.scene.objects:
        o.select_set(o in pieces)
    bpy.context.view_layer.objects.active = pieces[0]
    if str(path).endswith(".glb"):
        bpy.ops.export_scene.gltf(filepath=str(path), use_selection=True, export_extras=True)
    else:
        bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True, object_types={"MESH"}, apply_scale_options="FBX_SCALE_UNITS", path_mode="COPY", embed_textures=True, bake_anim=False, mesh_smooth_type="FACE", use_custom_props=True)

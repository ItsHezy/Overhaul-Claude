"""Turns finished models into clean game meshes: shading, triangles, pivot, simpler versions, collision.

Run it inside Blender with the models selected. It works on copies in a new collection called "Game_<name>",
the originals stay as they are. Settings are below. It does not touch the look of the shape itself.

1. Applies modifiers, rotation and scale on the copy and puts the pivot at the bottom centre.
2. Marks sharp edges by angle and weights the normals by face size, so big flat faces shade flat and bevels catch light.
3. Triangulates, so every program shows the same surface.
4. Builds simpler versions (LODs) and says from which distance nobody can see the difference.
5. Builds a simple collision body.
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

ENGINE = "roblox"     # roblox: 1 unit = 1 stud. unreal, unity, godot, web: 1 unit = 1 metre
SHARP_ANGLE = 40      # edges sharper than this stay hard
WEIGHTED = True       # False for soft organic shapes without bevels
PIVOT = "bottom"      # bottom, centre or keep
LODS = None           # e.g. [0.5, 0.2]: part of the triangles that stays. None: what the engine needs. []: none
COLLISION = None      # "hull", "box" or "none". None: what the engine needs
FIELD_OF_VIEW = 60    # vertical, for the distances
SCREEN_HEIGHT = 1080

# Roblox and Godot simplify meshes by themselves. Unreal does with Nanite or its own LOD tools, but takes these too.
DEFAULT_LODS = {"roblox": [], "godot": [], "unity": [0.5, 0.2], "unreal": [0.5, 0.2], "web": [0.5, 0.2]}
DEFAULT_COLLISION = {"roblox": "none", "godot": "hull", "unity": "hull", "unreal": "hull", "web": "none"}
UNIT = "studs" if ENGINE == "roblox" else "m"


def triangles(mesh):
    return sum(len(p.vertices) - 2 for p in mesh.polygons)


def link(collection, name, mesh):
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj


def bounds(mesh):
    points = [v.co for v in mesh.vertices]
    return Vector(map(min, zip(*points))), Vector(map(max, zip(*points)))


def base_mesh(source, depsgraph):
    mesh = bpy.data.meshes.new_from_object(source.evaluated_get(depsgraph), preserve_all_data_layers=True, depsgraph=depsgraph)
    mesh.transform(source.matrix_world)
    if source.matrix_world.determinant() < 0:
        mesh.flip_normals()
    low, high = bounds(mesh)
    centre = (low + high) / 2
    if PIVOT == "bottom":
        origin = Vector((centre.x, centre.y, low.z))
    else:
        origin = centre if PIVOT == "centre" else source.matrix_world.translation.copy()
    mesh.transform(Matrix.Translation(-origin))
    return mesh, origin


def clean(mesh, notes):
    bm = bmesh.new()
    bm.from_mesh(mesh)
    size = max((v.co.length for v in bm.verts), default=1)
    before = len(bm.faces)
    bmesh.ops.dissolve_degenerate(bm, dist=size * 1e-5, edges=bm.edges[:])
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    if before != len(bm.faces) or loose:
        notes.append(f"removed {before - len(bm.faces)} collapsed faces and {len(loose)} loose points")
    bm.to_mesh(mesh)
    bm.free()


def shade(obj):
    """Hard edges by angle, normals weighted by face size, then triangles that keep them."""
    mesh = obj.data
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.set_sharp_from_angle(angle=math.radians(SHARP_ANGLE))
    if WEIGHTED:
        weighted = obj.modifiers.new("weighted", "WEIGHTED_NORMAL")
        weighted.mode, weighted.weight, weighted.keep_sharp = "FACE_AREA", 100, True
    flat = obj.modifiers.new("triangles", "TRIANGULATE")
    if hasattr(flat, "keep_custom_normals"):
        flat.keep_custom_normals = True
    freeze(obj)


def freeze(obj):
    """Applies all modifiers of a copy without needing operators or a selection."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(depsgraph), preserve_all_data_layers=True, depsgraph=depsgraph)
    old, name = obj.data, obj.data.name
    obj.modifiers.clear()
    obj.data = mesh
    if not old.users:
        bpy.data.meshes.remove(old)
    mesh.name = name


def difference(mesh, simple):
    """Largest distance between the two surfaces, measured in both directions."""
    def tree(m):
        return BVHTree.FromPolygons([v.co for v in m.vertices], [p.vertices[:] for p in m.polygons])

    worst = 0.0
    for a, b in ((mesh, tree(simple)), (simple, tree(mesh))):
        spots = [v.co for v in a.vertices] + [p.center for p in a.polygons]
        found = [d for d in (b.find_nearest(s)[3] for s in spots) if d is not None]
        found.sort()
        worst = max(worst, found[int(0.98 * (len(found) - 1))])
    return worst


def invisible_from(error):
    """Distance at which this error is smaller than one pixel."""
    return error * SCREEN_HEIGHT / (2 * math.tan(math.radians(FIELD_OF_VIEW) / 2))


def lods(collection, obj, name, shares, notes):
    for number, share in enumerate(shares, 1):
        copy = link(collection, f"{name}_LOD{number}", obj.data.copy())
        copy.data.name = copy.name
        simplify = copy.modifiers.new("simplify", "DECIMATE")
        simplify.ratio, simplify.use_collapse_triangulate = share, True
        freeze(copy)
        clean(copy.data, [])
        shade(copy)
        error = difference(obj.data, copy.data)
        notes.append(f"info: {copy.name}: {triangles(copy.data)} triangles, looks the same from about {invisible_from(error):.0f} {UNIT} away")


def collision(collection, obj, name, kind, notes):
    names = {"unreal": f"UCX_{name}_00", "godot": f"{name}-convcolonly"}
    body = link(collection, names.get(ENGINE, f"{name}_Collision"), bpy.data.meshes.new(name + "_collision"))
    bm = bmesh.new()
    if kind == "box":
        low, high = bounds(obj.data)
        bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Translation((low + high) / 2) @ Matrix.Diagonal((*(high - low), 1)))
    else:
        bm.from_mesh(obj.data)
        for face in bm.faces[:]:
            bm.faces.remove(face)
        for edge in bm.edges[:]:
            bm.edges.remove(edge)
        hull = bmesh.ops.convex_hull(bm, input=bm.verts[:])
        bmesh.ops.delete(bm, geom=list({g for g in hull["geom_interior"] + hull["geom_unused"] if isinstance(g, bmesh.types.BMVert)}), context="VERTS")
        low, high = bounds(obj.data)
        step = max(high - low) * 0.02
        while len(bm.verts) > 48 and step < max(high - low):  # merge neighbours until it is simple enough
            bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=step)
            again = bmesh.ops.convex_hull(bm, input=bm.verts[:])
            bmesh.ops.delete(bm, geom=list({g for g in again["geom_interior"] + again["geom_unused"] if isinstance(g, bmesh.types.BMVert)}), context="VERTS")
            step *= 1.4
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])

    def volume(b):
        return abs(b.calc_volume())

    solid = bmesh.new()
    solid.from_mesh(obj.data)
    if volume(bm) > 0 and volume(solid) / volume(bm) < 0.45 and not any(e.is_boundary for e in solid.edges):
        notes.append("the model fills less than half of its collision body. If players walk into or under it, build it from several bodies")
    solid.free()
    bm.to_mesh(body.data)
    bm.free()
    body.display_type = "WIRE"
    body.hide_render = True
    notes.append(f"info: {body.name}: {len(body.data.vertices)} points")


def finish(source, depsgraph):
    notes, name = [], source.name.replace(".", "_")
    old = bpy.data.collections.get("Game_" + name)
    if old:
        for obj in list(old.objects):
            data = obj.data
            bpy.data.objects.remove(obj)
            if data and not data.users:
                bpy.data.meshes.remove(data)
        bpy.data.collections.remove(old)
    collection = bpy.data.collections.new("Game_" + name)
    bpy.context.scene.collection.children.link(collection)

    mesh, origin = base_mesh(source, depsgraph)
    clean(mesh, notes)
    shares = DEFAULT_LODS[ENGINE] if LODS is None else LODS
    title = f"{name}_LOD0" if shares and ENGINE != "unreal" else f"{name}_game"
    obj = link(collection, title, mesh)
    mesh.name = title
    shade(obj)
    if len(obj.data.uv_layers) == 0:
        notes.append("no UV map")
    lods(collection, obj, name, shares, notes)
    kind = DEFAULT_COLLISION[ENGINE] if COLLISION is None else COLLISION
    if kind != "none":
        collision(collection, obj, name if ENGINE != "unreal" else title, kind, notes)
    # The copies go next to the original
    low, high = bounds(obj.data)
    for part in collection.objects:
        part.location = origin + Vector(((high.x - low.x) * 1.3, 0, 0))
    return title, triangles(obj.data), notes


def main():
    chosen = [o for o in bpy.context.view_layer.objects if o.select_get() and o.type == "MESH"]
    if not chosen:
        print("Select the finished models first")
        return
    depsgraph = bpy.context.evaluated_depsgraph_get()
    print("== GAME MESHES ==")
    for source in chosen:
        title, count, notes = finish(source, depsgraph)
        print(f"{title}: {count} triangles")
        for note in notes:
            print("  - " + note)
    print("The copies stand next to the originals. Move them to 0, 0, 0 for the export, look at the shading first.")


if __name__ == "__main__":
    main()

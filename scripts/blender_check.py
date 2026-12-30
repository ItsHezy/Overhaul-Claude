"""Mesh check for Blender, for Roblox and other engines. Read-only: it never changes the scene.

Run it inside Blender. It checks the selected meshes, or every mesh if none is selected.
Every finding is a question: fix it, or say why it is on purpose.
"""
import math

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ENGINE = "roblox"  # roblox: 1 Blender unit = 1 stud. unreal, unity, godot, web: 1 Blender unit = 1 metre
PIXELS_PER_STUD = None  # pixel style only: texture pixels per Blender unit, e.g. 8
TRIANGLE_LIMIT = 20000 if ENGINE == "roblox" else 100000  # Roblox: hard limit per mesh. Others: worth a second thought
MERGE_DISTANCE = 0.0001
UNIT = "stud" if ENGINE == "roblox" else "metre"


def linked_image(obj):
    """First image texture node found in the object's materials."""
    for slot in obj.material_slots:
        tree = slot.material.node_tree if slot.material else None
        for node in tree.nodes if tree else []:
            if node.type == "TEX_IMAGE" and node.image:
                return node
    return None


def check_transform(obj, notes):
    if any(abs(s - 1) > 0.001 for s in obj.scale):
        notes.append("scale not applied: " + ", ".join(f"{s:.3f}" for s in obj.scale))
    if any(s < 0 for s in obj.scale):
        notes.append("negative scale, normals will flip")
    if obj.rotation_mode == "QUATERNION":
        angle = obj.rotation_quaternion.angle
    elif obj.rotation_mode == "AXIS_ANGLE":
        angle = obj.rotation_axis_angle[0]
    else:
        angle = max(abs(a) for a in obj.rotation_euler)
    if abs(angle) > 0.001:
        notes.append("rotation not applied")


def check_geometry(bm, notes):
    open_edges = sum(1 for e in bm.edges if e.is_boundary)
    crowded = sum(1 for e in bm.edges if len(e.link_faces) > 2)
    loose = sum(1 for v in bm.verts if not v.link_faces)
    if open_edges:
        notes.append(f"{open_edges} open edges (holes or no thickness)")
    if crowded:
        notes.append(f"{crowded} edges shared by more than 2 faces")
    if loose:
        notes.append(f"{loose} loose vertices")
    doubles = len(bmesh.ops.find_doubles(bm, verts=bm.verts[:], dist=MERGE_DISTANCE)["targetmap"])
    if doubles:
        notes.append(f"{doubles} doubled vertices")
    uneven = sum(1 for e in bm.edges if e.is_manifold and not e.is_contiguous)
    if uneven:
        notes.append(f"{uneven} edges where neighbouring faces point opposite ways")
    elif bm.faces and not open_edges and not crowded and bm.calc_volume(signed=True) < 0:
        notes.append("normals point inward")


def check_uv(obj, bm, notes):
    layers = bm.loops.layers.uv
    if not layers:
        notes.append("no UV map (fine if a repeating material without UVs colours it)")
        return
    if len(layers) > 1 and ENGINE == "roblox":
        notes.append(f"{len(layers)} UV maps, Roblox uses one")
    uv = layers.active
    outside = sum(
        1 for f in bm.faces
        if any(not -0.001 <= c <= 1.001 for loop in f.loops for c in loop[uv].uv)
    )
    if outside:
        notes.append(f"{outside} faces with UVs outside 0-1")
    if PIXELS_PER_STUD:
        check_pixels(obj, bm, uv, notes)
    check_texture_space(obj, bm, notes)


def directions():
    """48 directions spread evenly over a half sphere around +Z, straight up first."""
    for i in range(48):
        z = 1 - (i + 0.5) / 48
        ring, angle = math.sqrt(1 - z * z), i * 2.399963
        yield Vector((ring * math.cos(angle), ring * math.sin(angle), z))


def hidden_triangles(bm):
    """Triangles that nothing outside can see, because parts are stuck into each other."""
    tree, rays = BVHTree.FromBMesh(bm), list(directions())
    lift = 0.0003 * max(max(v.co[i] for v in bm.verts) - min(v.co[i] for v in bm.verts) for i in range(3))
    grid = [(a / 4, b / 4, (4 - a - b) / 4) for a in range(5) for b in range(5 - a)]
    found = set()
    for face in bm.faces:
        turn, middle = face.normal.to_track_quat("Z", "Y"), face.calc_center_median()
        a, b, c = (middle.lerp(v.co, 0.94) for v in face.verts)
        if all(tree.ray_cast(a * u + b * v + c * w + face.normal * lift, turn @ ray)[0]
               for u, v, w in grid for ray in rays):
            found.add(face)
    return found


def check_texture_space(obj, bm, notes):
    """Sharpness per stud, wasted space and texture spent on faces nobody can see."""
    flat = bm.copy()  # triangles, because the middle of a bent quad does not lie on its surface
    bmesh.ops.triangulate(flat, faces=flat.faces[:])
    uv = flat.loops.layers.uv.active
    hidden = hidden_triangles(flat)
    rows, buried = [], 0.0
    for face in flat.faces:
        a, b, c = (loop[uv].uv for loop in face.loops)
        space, area = abs((b - a).cross(c - a)) / 2, face.calc_area()
        if face in hidden:
            buried += space
        elif area > 0:
            rows.append((space, area))
    flat.free()
    total = sum(space for space, _ in rows) + buried
    if total <= 0 or not rows:
        return
    if buried > 0.15 * total:
        notes.append(f"{100 * buried / total:.0f}% of the texture lies on faces hidden inside the model, "
                     "shrink their UV islands")
    if total > 1.02:
        notes.append("UVs overlap, only right for mirrored or repeated parts")
    node = linked_image(obj)
    if PIXELS_PER_STUD or not node or not node.image.size[0]:
        return
    if total < 0.5 and node.image.size[0] >= 256:
        notes.append(f"only {100 * total:.0f}% of the image is used, pack the UVs tighter")
    pixels = node.image.size[0] * node.image.size[1]
    ranked = sorted((math.sqrt(space * pixels / area), area) for space, area in rows)
    whole, seen, marks = sum(area for _, area in ranked), 0.0, {}
    for density, area in ranked:
        seen += area
        for share in (0.1, 0.5, 0.9):
            if seen >= whole * share:
                marks.setdefault(share, density)
    notes.append(f"info: about {marks[0.5]:.0f} texture pixels per {UNIT}")
    if marks[0.9] > 2 * max(marks[0.1], 0.01):
        notes.append(f"uneven sharpness, {marks[0.1]:.0f} to {marks[0.9]:.0f} pixels per {UNIT}")


def check_pixels(obj, bm, uv, notes):
    node = linked_image(obj)
    if node is None:
        notes.append("pixel check skipped: no image texture found")
        return
    width, height = node.image.size
    if not width or not height:
        notes.append("pixel check skipped: the image has no size (file missing?)")
        return
    if node.interpolation != "Closest":
        notes.append("image interpolation is not Closest")
    wrong, off_grid, stretched, slanted, low, high = 0, 0, 0, 0, math.inf, 0.0
    for face in bm.faces:
        points = [(l[uv].uv.x * width, l[uv].uv.y * height) for l in face.loops]
        area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))) / 2
        surface = face.calc_area()
        if surface <= 0:
            continue
        density = math.sqrt(area / surface)
        low, high = min(low, density), max(high, density)
        if abs(density - PIXELS_PER_STUD) > PIXELS_PER_STUD * 0.05:
            wrong += 1
        if any(abs(c - round(c)) > 0.05 for p in points for c in p):
            off_grid += 1
        edges = list(zip(points, points[1:] + points[:1]))
        ratios = [
            math.dist(a, b) / loop.edge.calc_length()
            for (a, b), loop in zip(edges, face.loops) if loop.edge.calc_length() > 0
        ]
        if ratios and min(ratios) >= 0 and max(ratios) > max(min(ratios), 1e-6) * 1.05:
            stretched += 1
        if len(points) == 4 and any(abs(a[0] - b[0]) > 0.5 and abs(a[1] - b[1]) > 0.5 for a, b in edges):
            slanted += 1
    if wrong:
        notes.append(f"{wrong} faces off {PIXELS_PER_STUD} px per {UNIT} (found {low:.1f} to {high:.1f})")
    if off_grid:
        notes.append(f"{off_grid} faces with UV corners off the pixel grid")
    if stretched:
        notes.append(f"{stretched} faces with stretched pixels")
    if slanted:
        notes.append(f"{slanted} faces with slanted pixels (UV island rotated)")
    if node.image.channels == 4:
        alpha = node.image.pixels[3::4]
        soft = sum(1 for a in alpha if 0.01 < a < 0.99)
        if soft:
            notes.append(f"{soft} half-transparent pixels")


def is_round(mesh):
    """No corner anywhere: balls and tubes are supposed to bend the light."""
    normals = {}
    for p in mesh.polygons:
        for key in p.edge_keys:
            normals.setdefault(key, []).append(p.normal)
    corners = sum(1 for n in normals.values() if len(n) == 2 and n[0].angle(n[1], 0) > math.radians(63))
    return corners < 0.06 * len(normals)


def check_shading(mesh, notes):
    """Bent light on flat faces, needle triangles and more detail than anybody can see."""
    total = sum(p.area for p in mesh.polygons) or 1
    corners = mesh.corner_normals
    bent = 0.0
    for p in mesh.polygons:
        if p.use_smooth and p.area > 0.01 * total and len(p.vertices) > 2:
            if max(p.normal.angle(corners[i].vector, 0) for i in p.loop_indices) > math.radians(12):
                bent += p.area
    if bent > 0.05 * total and len(mesh.polygons) < 3000 and not is_round(mesh):
        notes.append(f"light bends across {100 * bent / total:.0f}% of the surface although the faces are flat: mark sharp edges "
                     "or weight the normals by face size (mesh_finish.py does both). Fine for round shapes")
    mesh.calc_loop_triangles()
    size = max(max(v.co[i] for v in mesh.vertices) - min(v.co[i] for v in mesh.vertices) for i in range(3))
    needles = tiny = 0
    for t in mesh.loop_triangles:
        a, b, c = (mesh.vertices[i].co for i in t.vertices)
        longest = max((a - b).length, (b - c).length, (c - a).length)
        if longest > 0.05 * size and t.area < 0.02 * longest * longest:
            needles += 1
        tiny += longest < 0.012 * size
    count = len(mesh.loop_triangles)
    if needles > max(4, 0.15 * count):
        notes.append(f"{needles} long needle triangles, they flicker in the light and cost more than round ones")
    if tiny > 0.5 * count and count > 2000:
        notes.append(f"{100 * tiny / count:.0f}% of the triangles are smaller than 1% of the model, put that detail into a normal map")


def check(obj, depsgraph):
    notes = []
    check_transform(obj, notes)
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    bm = bmesh.new()
    try:
        if mesh.polygons:
            check_shading(mesh, notes)
        bm.from_mesh(mesh)
        bm.transform(obj.matrix_world)
        if obj.matrix_world.determinant() < 0:
            # mirrored objects look inside out only because of the scale, reported above
            bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
        triangles = sum(len(f.verts) - 2 for f in bm.faces)
        if triangles > TRIANGLE_LIMIT:
            notes.append(f"over {TRIANGLE_LIMIT} triangles" + (", the Roblox limit" if ENGINE == "roblox" else ""))
        check_geometry(bm, notes)
        check_uv(obj, bm, notes)
    finally:
        bm.free()
        evaluated.to_mesh_clear()
    materials = {s.material.name for s in obj.material_slots if s.material}
    if len(materials) > (1 if ENGINE == "roblox" else 2):
        notes.append(f"{len(materials)} materials, " + ("Roblox allows one per mesh" if ENGINE == "roblox" else "each one is drawn separately"))
    size = [round(d, 3) for d in obj.dimensions]
    return {"triangles": triangles, "size": size, "findings": notes}


def main():
    selected = [o for o in bpy.context.view_layer.objects if o.select_get() and o.type == "MESH"]
    targets = selected or [o for o in bpy.context.scene.objects if o.type == "MESH"]
    depsgraph = bpy.context.evaluated_depsgraph_get()
    report = {o.name: check(o, depsgraph) for o in targets}
    fine, shared = [], {}
    for name, info in report.items():
        notes = info["findings"]
        if all(n.startswith("info") for n in notes):
            fine.append(f"{name} ({info['triangles']})")
        for note in notes:  # the same finding on ten parts is printed once
            shared.setdefault("".join(c for c in note if not c.isdigit()), []).append((name, note))
    print(f"checked {len(report)} meshes, {sum(i['triangles'] for i in report.values())} triangles")
    if fine:
        print("ok: " + ", ".join(fine[:12]) + (f" and {len(fine) - 12} more" if len(fine) > 12 else ""))
    for found in shared.values():
        name, note = found[0]
        size = " x ".join(f"{v:g}" for v in report[name]["size"])
        print(f"- {name} ({report[name]['triangles']} triangles, {size}): {note}" + (f" | also {', '.join(n for n, _ in found[1:7])}" if len(found) > 1 else ""))
    return report


result = main()

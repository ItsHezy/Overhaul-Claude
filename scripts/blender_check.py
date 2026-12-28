"""Roblox mesh check for Blender. Read-only: it never changes the scene.

Run it inside Blender. It checks the selected meshes, or every mesh if none is selected.
Every finding is a question: fix it, or say why it is on purpose.
"""
import math

import bmesh
import bpy

PIXELS_PER_STUD = None  # pixel style only, e.g. 8 (1 Blender unit = 1 stud)
TRIANGLE_LIMIT = 20000  # Roblox limit per mesh
MERGE_DISTANCE = 0.0001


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
        notes.append("no UV map (fine if Roblox materials colour it)")
        return
    if len(layers) > 1:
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
        notes.append(f"{wrong} faces off {PIXELS_PER_STUD} px per stud (found {low:.1f} to {high:.1f})")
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


def check(obj, depsgraph):
    notes = []
    check_transform(obj, notes)
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bm.transform(obj.matrix_world)
        if obj.matrix_world.determinant() < 0:
            # mirrored objects look inside out only because of the scale, reported above
            bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
        triangles = sum(len(f.verts) - 2 for f in bm.faces)
        if triangles > TRIANGLE_LIMIT:
            notes.append(f"over the Roblox limit of {TRIANGLE_LIMIT} triangles")
        check_geometry(bm, notes)
        check_uv(obj, bm, notes)
    finally:
        bm.free()
        evaluated.to_mesh_clear()
    materials = {s.material.name for s in obj.material_slots if s.material}
    if len(materials) > 1:
        notes.append(f"{len(materials)} materials, Roblox allows one per mesh")
    size = [round(d, 3) for d in obj.dimensions]
    return {"triangles": triangles, "size": size, "findings": notes}


def main():
    selected = [o for o in bpy.context.view_layer.objects if o.select_get() and o.type == "MESH"]
    targets = selected or [o for o in bpy.context.scene.objects if o.type == "MESH"]
    depsgraph = bpy.context.evaluated_depsgraph_get()
    report = {o.name: check(o, depsgraph) for o in targets}
    for name, info in report.items():
        print(f"{name}: {info['triangles']} triangles, size {info['size']}")
        for note in info["findings"] or ["ok"]:
            print(f"  - {note}")
    return report


result = main()

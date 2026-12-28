"""Bakes game-ready stylized textures in Blender. Run it inside Blender.

MODE "model": bakes the materials of one mesh into images: colour with soft contact shadows,
    light edges, a height gradient and slight variation, plus roughness, metalness, glow mask and
    normal map where they carry information. UNWRAP makes fresh, tightly packed UVs on the copy.
MODE "tile": bakes modelled pieces (stones, planks, tiles) lying in a square on the XY plane into
    a texture that repeats without seams. Pieces may stick out over the border, but none is longer
    than the square. A ground plane of the same size fills the gaps.

It works on temporary copies and removes them again. Your objects, materials and render settings
stay as they are. New: PNG files in OUT (same names are replaced) and, in model mode, one extra
object "<name>_textured" that carries the finished material and is ready to export.
"""
import math
import os
import zlib

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ENGINE = "roblox"      # roblox: 1 unit = 1 stud. unreal, unity, godot, web: 1 unit = 1 metre. unreal also gets a DirectX normal map
MODE = "model"         # "model" or "tile"
TARGET = ""            # model: mesh to texture, empty = active object
HIGH_POLY = []         # model: names of detailed meshes to project onto the target
UNWRAP = True          # model: new UVs on the copy, False = keep the UVs of the target
PIECES = []            # tile: names of the pieces, empty = selected meshes
TILE_CENTRE = (0, 0)   # tile: middle of the square
TILE_SIZE = 8.0        # tile: side of the square in Blender units, for Roblox later StudsPerTile
SIZE = 512             # pixels, a power of two
OUT = "//textures"     # folder, // means next to the .blend file
NAME = ""              # file name, empty = object name
SAMPLES = 32           # more = less grain

# The look. 0 switches a layer off.
SHADOW = 0.65          # contact shadow strength
SHADOW_TINT = (0.30, 0.26, 0.48)  # shadows drift towards this colour, never to black
SHADOW_REACH = 0.12    # reach as a share of the object or tile size
EDGE = 0.6             # light edges
EDGE_WIDTH = 0.02      # as a share of the object or tile size
EDGE_TINT = (1.0, 0.93, 0.78)
GRADIENT = 0.22        # how much darker the bottom is than the top
VARIATION = 0.08       # large soft patches, stops big areas from looking flat
MARGIN = None          # pixels of colour around each UV island, None = SIZE / 64, at least 4


def principled(mat):
    """The shader that feeds the active material output."""
    tree = mat.node_tree
    if not tree:
        return None, None
    out = tree.get_output_node("CYCLES") or next((n for n in tree.nodes if n.type == "OUTPUT_MATERIAL"), None)
    link = out.inputs["Surface"].links[0] if out and out.inputs["Surface"].links else None
    return out, link.from_node if link else None


def socket_of(shader, names):
    for name in names:
        if shader and name in shader.inputs:
            return shader.inputs[name]
    return None


class Graph:
    """Small helper to write shader maths."""

    def __init__(self, tree):
        self.tree = tree

    def node(self, kind, **settings):
        n = self.tree.nodes.new(kind)
        for key, value in settings.items():
            setattr(n, key, value)
        return n

    def put(self, value, socket):
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, socket)
        elif socket.type == "RGBA":
            socket.default_value = (*value[:3], 1) if hasattr(value, "__len__") else (value, value, value, 1)
        else:
            socket.default_value = value

    def math(self, op, a, b=0.0, clamp=False):
        n = self.node("ShaderNodeMath", operation=op, use_clamp=clamp)
        self.put(a, n.inputs[0])
        self.put(b, n.inputs[1])
        return n.outputs[0]

    def mix(self, factor, a, b, blend="MIX"):
        n = self.node("ShaderNodeMix", data_type="RGBA", blend_type=blend)
        self.put(factor, n.inputs[0])
        self.put(a, n.inputs[6])
        self.put(b, n.inputs[7])
        return n.outputs[2]


def light_edge(g, size, edge_map):
    """1 on outward edges, 0 elsewhere."""
    if edge_map:
        return g.node("ShaderNodeTexImage", image=edge_map).outputs["Color"]
    rim = g.node("ShaderNodeAmbientOcclusion", samples=8, inside=True, only_local=True)
    rim.inputs["Distance"].default_value = EDGE_WIDTH * size
    return g.math("MULTIPLY", g.math("SUBTRACT", 1.0, rim.outputs["AO"]), 2.2, clamp=True)


def styled_colour(g, base, low, high, size, only_local, edge_map):
    """Base colour with variation, height gradient, contact shadow and light edges."""
    colour = base
    height = g.node("ShaderNodeSeparateXYZ")
    place = g.node("ShaderNodeNewGeometry")
    g.put(place.outputs["Position"], height.inputs[0])
    if VARIATION and only_local:  # world-space noise would not repeat, so tiles skip it
        noise = g.node("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 2.2 / size
        noise.inputs["Detail"].default_value = 1.0
        g.put(place.outputs["Position"], noise.inputs["Vector"])
        shift = g.math("MULTIPLY", g.math("SUBTRACT", noise.outputs[0], 0.5), VARIATION * 4)
        colour = g.mix(1.0, colour, g.math("ADD", shift, 1.0), "MULTIPLY")
    if GRADIENT and high - low > 1e-5:
        up = g.math("DIVIDE", g.math("SUBTRACT", height.outputs[2], low), high - low, clamp=True)
        dark = g.math("MULTIPLY", g.math("SUBTRACT", 1.0, up), GRADIENT)
        colour = g.mix(dark, colour, g.mix(1.0, colour, SHADOW_TINT, "MULTIPLY"))
    if SHADOW:
        ao = g.node("ShaderNodeAmbientOcclusion", samples=8, only_local=only_local)
        ao.inputs["Distance"].default_value = SHADOW_REACH * size
        hidden = g.math("MULTIPLY", g.math("SUBTRACT", 1.0, ao.outputs["AO"]), SHADOW * 1.6, clamp=True)
        colour = g.mix(hidden, colour, g.mix(1.0, colour, SHADOW_TINT, "MULTIPLY"))
    if EDGE:
        glint = g.mix(1.0, g.mix(1.0, colour, 1.8, "MULTIPLY"), tuple(0.07 * c for c in EDGE_TINT), "ADD")
        colour = g.mix(g.math("MULTIPLY", light_edge(g, size, edge_map), EDGE), colour, glint)
    return colour


def emit_version(mat, channel, bounds, only_local, edge_map):
    """Copy of a material that shows one channel as pure light, so it can be baked exactly."""
    copy = mat.copy() if mat else bpy.data.materials.new("bake_empty")
    if not copy.node_tree:
        copy.use_nodes = True
    g = Graph(copy.node_tree)
    out, shader = principled(copy)
    if out is None:
        out = g.node("ShaderNodeOutputMaterial")
    if channel == "Color":
        socket, fallback = socket_of(shader, ["Base Color", "Color"]), tuple(copy.diffuse_color)
    elif channel == "Roughness":
        socket, fallback = socket_of(shader, ["Roughness"]), 0.8
    elif channel == "Metalness":
        socket, fallback = socket_of(shader, ["Metallic"]), 0.0
    else:
        socket, fallback = None, 0.0
    if channel == "EmissiveMask":
        strength = socket_of(shader, ["Emission Strength", "Strength"])
        tint = socket_of(shader, ["Emission Color"])
        lit = strength is not None and (strength.is_linked or strength.default_value > 0)
        if lit and tint is not None and not tint.is_linked:
            lit = max(tint.default_value[:3]) > 0
        value = 1.0 if lit else 0.0
        if lit and strength.is_linked:
            value = g.math("MINIMUM", strength.links[0].from_socket, 1.0)
    elif socket is None:
        value = fallback
    elif socket.is_linked:
        value = socket.links[0].from_socket
    else:
        value = tuple(socket.default_value) if socket.type == "RGBA" else socket.default_value
    if channel == "Color":
        value = styled_colour(g, value, *bounds, only_local, edge_map)
    elif channel == "Edge":
        value = light_edge(g, bounds[2], None)
    light = g.node("ShaderNodeEmission")
    g.put(value, light.inputs["Color"])
    g.tree.links.new(light.outputs[0], out.inputs["Surface"])
    return copy


def pull_apart(mesh, step):
    """Move every loose piece away from the others, so pieces stuck into each other
    do not create false edges. The UVs stay the same."""
    parent = list(range(len(mesh.vertices)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for edge in mesh.edges:
        a, b = (root(v) for v in edge.vertices)
        parent[a] = b
    order = {}
    for v in mesh.vertices:
        n = order.setdefault(root(v.index), len(order))
        v.co.x += step * (n % 8)
        v.co.y += step * (n // 8 % 8)
        v.co.z += step * (n // 64)


def uses(materials, socket):
    """False if no material can put anything into this map, so the bake can be skipped."""
    for mat in materials:
        _, shader = principled(mat) if mat else (None, None)
        found = socket_of(shader, [socket])
        if found and (found.is_linked or found.default_value > 0):
            return True
    return False


def hidden_triangles(bm):
    """Triangles that nothing outside can see, because parts are stuck into each other."""
    tree, found = BVHTree.FromBMesh(bm), []
    points = np.array([v.co for v in bm.verts])
    lift = 0.0003 * float((points.max(axis=0) - points.min(axis=0)).max())
    rays = []
    for i in range(48):  # half sphere around +Z, straight up first
        z = 1 - (i + 0.5) / 48
        ring = math.sqrt(1 - z * z)
        rays.append(Vector((ring * math.cos(i * 2.399963), ring * math.sin(i * 2.399963), z)))
    grid = [(a / 4, b / 4, (4 - a - b) / 4) for a in range(5) for b in range(5 - a)]
    for face in bm.faces:
        turn, middle = face.normal.to_track_quat("Z", "Y"), face.calc_center_median()
        a, b, c = (middle.lerp(v.co, 0.94) for v in face.verts)
        if all(tree.ray_cast(a * u + b * v + c * w + face.normal * lift, turn @ ray)[0]
               for u, v, w in grid for ray in rays):
            found.append(face)
    return found


def fresh_uvs(job, obj):
    """Unwrap by angle, shrink what nobody sees, pack tightly."""
    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    hidden = {f.index for f in hidden_triangles(bm)}
    bm.to_mesh(mesh)
    bm.free()
    while len(mesh.uv_layers) > 1:
        mesh.uv_layers.remove(mesh.uv_layers[-1])
    if not mesh.uv_layers:
        mesh.uv_layers.new(name="UVMap")
    gap = max(4, SIZE // 64) / SIZE

    def pick(wanted):
        mesh.vertices.foreach_set("select", [False] * len(mesh.vertices))
        mesh.edges.foreach_set("select", [False] * len(mesh.edges))
        mesh.polygons.foreach_set("select", [i in wanted for i in range(len(mesh.polygons))])

    def edit(*steps):
        with job.focus(obj):
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.context.tool_settings.mesh_select_mode = (False, False, True)
            with bpy.context.temp_override(edit_object=obj):
                for step, settings in steps:
                    step(**settings)
            bpy.ops.object.mode_set(mode="OBJECT")

    everything = set(range(len(mesh.polygons)))
    for group in (everything - hidden, hidden):
        if group:
            pick(group)
            edit((bpy.ops.uv.smart_project, dict(angle_limit=math.radians(60), island_margin=0.0)))
    show = (bpy.ops.mesh.select_all, dict(action="SELECT"))
    chosen = (bpy.ops.uv.select_all, dict(action="SELECT"))
    edit(show, chosen, (bpy.ops.uv.average_islands_scale, {}))
    layer = mesh.uv_layers.active.data
    for i in hidden:
        for loop in mesh.polygons[i].loop_indices:
            layer[loop].uv *= 0.25
    edit(show, chosen, (bpy.ops.uv.pack_islands, dict(rotate=True, scale=True, margin_method="ADD",
                                                      margin=gap / 2, shape_method="CONCAVE")))
    return len(hidden)


def uv_use(mesh, side=256):
    """Share of the image covered by faces, share used by several faces, pixels per Blender unit."""
    mesh.calc_loop_triangles()
    uv = np.empty(len(mesh.loops) * 2, dtype=np.float32)
    mesh.uv_layers.active.data.foreach_get("uv", uv)
    corners = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int32)
    mesh.loop_triangles.foreach_get("loops", corners)
    tris = uv.reshape(-1, 2)[corners].reshape(-1, 3, 2) * side
    hits = np.zeros((side, side), dtype=np.int32)
    for a, b, c in tris:
        x0, y0 = np.maximum(np.floor(np.minimum(np.minimum(a, b), c)).astype(int), 0)
        x1, y1 = np.minimum(np.ceil(np.maximum(np.maximum(a, b), c)).astype(int), side)
        area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if x1 <= x0 or y1 <= y0 or abs(area) < 1e-9:
            continue
        x, y = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
        u = ((x - a[0]) * (c[1] - a[1]) - (y - a[1]) * (c[0] - a[0])) / area
        v = ((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])) / area
        hits[y0:y1, x0:x1] += (u > 0) & (v > 0) & (u + v < 1)
    edge1, edge2 = tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
    flat = np.abs(edge1[:, 0] * edge2[:, 1] - edge1[:, 1] * edge2[:, 0]) / 2 * (SIZE / side) ** 2
    real = np.array([t.area for t in mesh.loop_triangles])
    order = np.argsort(np.sqrt(flat / np.maximum(real, 1e-9)))
    weight = np.cumsum(real[order])
    density = np.sqrt(flat / np.maximum(real, 1e-9))[order][np.searchsorted(weight, weight[-1] / 2)]
    covered = hits > 0
    return covered.mean(), (hits > 1).sum() / max(covered.sum(), 1), density


def box_of(objects):
    points = np.array([o.matrix_world @ v.co for o in objects for v in o.data.vertices])
    return points.min(axis=0), points.max(axis=0)


class Job:
    """Temporary scene, removed completely at the end."""

    def __enter__(self):
        self.before = {kind: set(getattr(bpy.data, kind)) for kind in ("objects", "meshes", "materials", "images", "worlds")}
        self.home = bpy.context.window.scene if bpy.context.window else bpy.context.scene
        self.scene = bpy.data.scenes.new("bake_tmp")
        self.scene.render.engine = "CYCLES"
        self.scene.cycles.samples = SAMPLES
        self.scene.cycles.use_denoising = False
        self.scene.view_settings.view_transform = "Standard"
        self.scene.view_layers[0].use = True
        self.keep = set()
        return self

    def copy(self, obj, offset=(0, 0), mesh=None):
        if not mesh:
            graph = bpy.context.evaluated_depsgraph_get()
            mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
        new = bpy.data.objects.new("bake_" + obj.name, mesh)
        new.matrix_world = obj.matrix_world.copy()
        new["piece_tone"] = zlib.crc32(obj.name.encode()) % 997 / 997 if MODE == "tile" else 0.0
        new.location.x += offset[0]
        new.location.y += offset[1]
        self.scene.collection.objects.link(new)
        return new

    def dress(self, objects, channel, bounds, only_local, originals, edge_map=None):
        made = {}
        for obj in {o.data: o for o in objects}.values():  # repeated pieces share one mesh
            slots = originals[obj.name] or [None]
            index = [0] * len(obj.data.polygons)
            obj.data.polygons.foreach_get("material_index", index)
            obj.data.materials.clear()  # also resets the index of every face
            for mat in slots:
                if channel is None:
                    obj.data.materials.append(mat.copy() if mat else bpy.data.materials.new("bake_plain"))
                    continue
                if mat not in made:
                    made[mat] = emit_version(mat, channel, bounds, only_local, edge_map)
                obj.data.materials.append(made[mat])
            obj.data.polygons.foreach_set("material_index", index)

    def focus(self, obj, others=()):
        """Make operators act on objects of the temporary scene."""
        layer = self.scene.view_layers[0]
        for o in self.scene.objects:
            o.select_set(o == obj or o in others, view_layer=layer)
        layer.objects.active = obj
        chosen = [*others, obj]
        return bpy.context.temp_override(scene=self.scene, view_layer=layer, object=obj, active_object=obj,
                                         selected_objects=chosen, selected_editable_objects=chosen)

    def bake(self, target, sources, channel, reach):
        self.scene.cycles.samples = SAMPLES if channel in ("Color", "Edge") else 6
        image = bpy.data.images.new("bake_" + (channel or "Normal"), SIZE, SIZE, alpha=False)
        image.colorspace_settings.name = "sRGB" if channel == "Color" else "Non-Color"
        for slot in target.material_slots:
            nodes = slot.material.node_tree.nodes
            node = nodes.new("ShaderNodeTexImage")
            node.image = image
            nodes.active = node
        margin = MARGIN if MARGIN is not None else max(4, SIZE // 64)
        settings = dict(type="NORMAL" if channel is None else "EMIT", margin=0 if MODE == "tile" else margin,
                        margin_type="EXTEND", use_clear=True, target="IMAGE_TEXTURES")
        if channel is None:
            settings.update(normal_space="TANGENT", normal_r="POS_X", normal_g="POS_Y", normal_b="POS_Z")
        if sources:
            settings.update(use_selected_to_active=True, cage_extrusion=reach, max_ray_distance=reach * 4)
        with self.focus(target, sources):
            bpy.ops.object.bake(**settings)
        return image

    def __exit__(self, *_):
        bpy.data.scenes.remove(self.scene)
        for kind, old in self.before.items():
            store = getattr(bpy.data, kind)
            for item in [i for i in store if i not in old and i not in self.keep]:
                store.remove(item)


def pixels_of(image):
    data = np.empty(SIZE * SIZE * 4, dtype=np.float32)
    image.pixels.foreach_get(data)
    return data.reshape(SIZE, SIZE, 4)[..., :3]


def store(image, folder, name, channel, notes):
    """Save the map unless it carries nothing. Returns the path."""
    data = pixels_of(image)
    used = data[data.sum(axis=2) > 0] if data.any() else data.reshape(-1, 3)  # black = outside the UV islands
    spread = float((used.max(axis=0) - used.min(axis=0)).max())
    if channel == "Normal" and float(used.std(axis=0).max()) < 0.01:
        notes.append("normal map is flat, not saved")
        return None
    if channel in ("Metalness", "EmissiveMask") and float(data.max()) < 0.02:
        return None
    if channel in ("Roughness", "Metalness", "EmissiveMask") and spread < 0.01:
        notes.append(f"{channel} is {float(used.mean()):.2f} everywhere, saved at 64 px")
        image.scale(64, 64)
    path = os.path.join(folder, f"{name}_{channel}.png")
    image.filepath_raw = path
    image.file_format = "PNG"
    image.save()
    if channel == "Normal" and ENGINE == "unreal":  # Blender shows the OpenGL one, Unreal gets the other
        flipped = bpy.data.images.new("bake_directx", SIZE, SIZE, alpha=False)
        flipped.colorspace_settings.name = "Non-Color"
        values = np.empty(SIZE * SIZE * 4, dtype=np.float32)
        image.pixels.foreach_get(values)
        values = values.reshape(-1, 4)
        inside = values[:, :3].any(axis=1)
        values[inside, 1] = 1 - values[inside, 1]
        flipped.pixels.foreach_set(values.ravel())
        flipped.filepath_raw, flipped.file_format = os.path.join(folder, f"{name}_Normal_DirectX.png"), "PNG"
        flipped.save()
        notes.append(f"for Unreal use {name}_Normal_DirectX.png")
    return path


def finished_object(target, mesh, paths, name):
    """New object with the baked UVs and one clean material that uses the images."""
    mesh.name = name + "_textured"
    obj = bpy.data.objects.new(name + "_textured", mesh)
    obj.matrix_world = target.matrix_world.copy()
    (target.users_collection[0] if target.users_collection else bpy.context.scene.collection).objects.link(obj)
    mat, colour_node = bpy.data.materials.new(name + "_textured"), ""
    mat.use_backface_culling = True  # otherwise the export marks the mesh as double-sided
    if not mat.node_tree:
        mat.use_nodes = True
    g = Graph(mat.node_tree)
    _, shader = principled(mat)
    for channel, socket in (("Color", "Base Color"), ("Roughness", "Roughness"), ("Metalness", "Metallic"),
                            ("EmissiveMask", "Emission Strength"), ("Normal", "Normal")):
        if not paths.get(channel):
            continue
        node = g.node("ShaderNodeTexImage", image=bpy.data.images.load(paths[channel], check_existing=False))
        node.image.colorspace_settings.name = "sRGB" if channel == "Color" else "Non-Color"
        value = node.outputs["Color"]
        if channel == "Normal":
            bump = g.node("ShaderNodeNormalMap")
            g.put(value, bump.inputs["Color"])
            value = bump.outputs["Normal"]
        g.put(value, shader.inputs[socket])
        if channel == "EmissiveMask" and paths.get("Color"):
            g.put(g.tree.nodes[colour_node].outputs["Color"], shader.inputs["Emission Color"])
        if channel == "Color":
            colour_node = node.name
    mesh.materials.clear()
    mesh.materials.append(mat)
    mesh.polygons.foreach_set("material_index", [0] * len(mesh.polygons))
    return obj


def main():
    folder = bpy.path.abspath(OUT)
    if OUT.startswith("//") and not bpy.data.filepath:
        raise SystemExit("Save the .blend file first or set OUT to a full folder path.")
    if bpy.context.mode != "OBJECT":
        raise SystemExit("Switch to Object Mode first.")
    os.makedirs(folder, exist_ok=True)
    notes, paths = [], {}
    if MODE == "model":
        target = bpy.data.objects.get(TARGET) if TARGET else bpy.context.view_layer.objects.active
        if not target or target.type != "MESH":
            raise SystemExit("Set TARGET to a mesh or select one.")
        if not target.data.uv_layers and not UNWRAP:
            raise SystemExit(f"{target.name} has no UV map. Unwrap it or set UNWRAP = True.")
        pieces = [bpy.data.objects[n] for n in HIGH_POLY]
        name = NAME or target.name
    else:
        pieces = [bpy.data.objects[n] for n in PIECES] or [o for o in bpy.context.selected_objects if o.type == "MESH"]
        if not pieces:
            raise SystemExit("Set PIECES or select the pieces of the tile.")
        target, name = None, NAME or "Tile"

    low, high = box_of([target] if target else pieces)
    size = float(max(high - low)) if target else TILE_SIZE
    bounds = (float(low[2]), float(high[2]), size)
    with Job() as job:
        if target:
            work = job.copy(target)
            if UNWRAP:
                fresh_uvs(job, work)
            used, shared, density = uv_use(work.data)
            unit, least = ("stud", 40) if ENGINE == "roblox" else ("metre", 150)
            notes.append(f"{density:.0f} pixels per {unit}, {100 * used:.0f}% of the image used")
            if density < least:
                notes.append(f"below {least} pixels per {unit} looks blurry up close, SIZE = {SIZE * 2} would double it")
            if shared > 0.05:
                notes.append(f"{100 * shared:.0f}% of the UVs overlap, shadows of one face show up on others")
            sources = [job.copy(p) for p in pieces]
            originals = {o.name: list(s.data.materials) for o, s in zip([work, *sources], [target, *pieces])}
            reach = 0.03 * size
        else:
            steps = (-TILE_SIZE, 0, TILE_SIZE)
            sources, originals = [], {}
            for p in pieces:
                near, far = box_of([p])
                if max(far[:2] - near[:2]) > TILE_SIZE * 1.001:
                    notes.append(f"{p.name} is longer than the tile and overlaps its own copy")
                border = TILE_SIZE * (0.5 + SHADOW_REACH)
                first = None
                for x in steps:
                    for y in steps:
                        if any(near[i] + step > TILE_CENTRE[i] + border or far[i] + step < TILE_CENTRE[i] - border
                               for i, step in enumerate((x, y))):
                            continue  # too far away to matter
                        first = job.copy(p, (x, y), first.data if first else None)
                        sources.append(first)
                        originals[first.name] = list(p.data.materials)
            mesh = bpy.data.meshes.new("bake_plane")
            h, (cx, cy), top = TILE_SIZE / 2, TILE_CENTRE, float(high[2])
            mesh.from_pydata([(cx - h, cy - h, top), (cx + h, cy - h, top), (cx + h, cy + h, top), (cx - h, cy + h, top)],
                             [], [(0, 1, 2, 3)])
            mesh.uv_layers.new().data.foreach_set("uv", [0, 0, 1, 0, 1, 1, 0, 1])
            work = bpy.data.objects.new("bake_plane", mesh)
            job.scene.collection.objects.link(work)
            originals[work.name] = [None]
            reach = max(0.01 * TILE_SIZE, float(high[2] - low[2]))
        if sources:
            work.visible_shadow = False  # the target must not shade the pieces it copies
        shaded = sources or [work]
        edge_map = None
        if EDGE and not sources:
            apart = job.copy(target, mesh=work.data.copy())  # same UVs as the final bake
            pull_apart(apart.data, size * 2)
            originals[apart.name] = originals[work.name]
            job.dress([apart], "Edge", bounds, True, originals)
            edge_map = job.bake(apart, [], "Edge", 0)
            job.scene.collection.objects.unlink(apart)
        materials = {m for slots in originals.values() for m in slots}
        for channel in ("Color", "Roughness", "Metalness", "EmissiveMask", None):
            if channel == "Metalness" and not uses(materials, "Metallic"):
                continue
            if channel == "EmissiveMask" and not uses(materials, "Emission Strength"):
                continue
            job.dress(shaded, channel, bounds, bool(target), originals, edge_map)
            if sources:
                work.data.materials.clear()
                plain = bpy.data.materials.new("bake_plain")
                if not plain.node_tree:
                    plain.use_nodes = True
                work.data.materials.append(plain)
                work.data.polygons.foreach_set("material_index", [0] * len(work.data.polygons))
            image = job.bake(work, sources, channel, reach)
            if MODE == "tile" and channel == "Color":
                empty = float((pixels_of(image).sum(axis=2) == 0).mean())
                if empty > 0.002:
                    notes.append(f"{100 * empty:.0f}% is empty, put a ground plane of the tile's size under the pieces")
            path = store(image, folder, name, channel or "Normal", notes)
            if path:
                paths[channel or "Normal"] = path
        if target:
            job.keep.add(work.data)
            final = work.data

    print("== BAKE ==")
    for channel, path in paths.items():
        print(f"- {channel}: {path}")
    if target:
        print(f"- new object: {finished_object(target, final, paths, name).name}")
    elif ENGINE == "roblox":
        print(f"- set StudsPerTile to {TILE_SIZE:g}")
    else:
        print(f"- one repeat covers {TILE_SIZE:g} m")
    for note in notes:
        print("- note: " + note)
    print("Look at the images now, then run texture_check.py on the folder.")
    return paths


if __name__ == "__main__":
    main()

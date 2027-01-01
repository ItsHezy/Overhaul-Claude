"""Realistic pictures of props in Blender 4.5 and newer: measured materials, wear in the right places, a real floor, light, camera, checks.

    from render_kit import *
    studio()                                            Cycles, AgX, neutral surroundings
    planks((2.4, 1.8))                                  boards with gaps and their own grain. Or concrete((2.4, 1.8))
    put(body, steel("blued"))                           blued, black, phosphate, painted, bare, stainless, cast, brass, copper
    put(handle, wood("walnut"))                         grain follows the longest side of each part. Or axis="z"
    wear(body, [((0.1, 0.02, 0.03), 0.03), ...])        bare metal only near these places (point, radius), never everywhere
    camera([body, handle], "hero")                      hero, top, low. 85 mm, fills two thirds of the picture
    lights("dark_metal")                                hero, dark_metal, top, window
    expose()                                            sets the exposure by measuring
    drop([body, handle])                                sets the prop down on the floor as a whole
    contacts()                                          names parts that hang in the air
    shot("preview.png")                                 half size, seconds
    check("preview.png")                                black, burnt, tinted shadows, size in the picture, wear, in numbers
    shot("final.png", final=True)

Sizes are metres and real: a hand plane is 0.245 long, a radio 0.3. Apply scale before you start, or bevels and grain get the wrong size.
Edges need real bevels (scripts/hard_surface.py finish), 0.3-1.5 mm on metal, 1-3 mm on wood. The wear mask works in Cycles only.
"""
import math
import random

import bmesh
import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

NEW = bpy.app.version >= (5, 0, 0)
STATE = {"floor": None, "props": [], "wear": {}}


# nodes ------------------------------------------------------------------------------------------------------------
class Net:
    """Short way to write node trees: n.math("MULTIPLY", a, b) gives the output, numbers and outputs can be mixed."""

    def __init__(self, tree):
        self.t = tree

    def node(self, kind, **settings):
        n = self.t.nodes.new(kind)
        for k, v in settings.items():
            setattr(n, k, v)
        return n

    def plug(self, socket, value):
        if value is None:
            return
        if isinstance(value, bpy.types.NodeSocket):
            self.t.links.new(value, socket)
        else:
            socket.default_value = value

    def math(self, op, a, b=None, c=None, clamp=False):
        n = self.node("ShaderNodeMath", operation=op, use_clamp=clamp)
        for s, v in zip(n.inputs, (a, b, c)):
            self.plug(s, v)
        return n.outputs[0]

    def vector(self, op, a, b=None):
        n = self.node("ShaderNodeVectorMath", operation=op)
        self.plug(n.inputs[0], a)
        self.plug(n.inputs[1], b)
        return n.outputs["Value"] if op in ("LENGTH", "DOT_PRODUCT", "DISTANCE") else n.outputs["Vector"]

    def span(self, value, a, b, to_a=0.0, to_b=1.0, smooth=False):
        n = self.node("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP" if smooth else "LINEAR")
        for name, v in (("Value", value), ("From Min", a), ("From Max", b), ("To Min", to_a), ("To Max", to_b)):
            self.plug(n.inputs[name], v)
        return n.outputs["Result"]

    def noise(self, where, scale, detail=3.0, rough=0.5, warp=0.0):
        n = self.node("ShaderNodeTexNoise")
        self.plug(n.inputs["Vector"], where)
        for name, v in (("Scale", scale), ("Detail", detail), ("Roughness", rough), ("Distortion", warp)):
            n.inputs[name].default_value = v
        return n.outputs[0]

    def mix(self, factor, a, b, colour=True):
        n = self.node("ShaderNodeMix", data_type="RGBA" if colour else "FLOAT")
        kind = "RGBA" if colour else "VALUE"
        ins = [s for s in n.inputs if s.type == kind and s.name in "AB"]
        self.plug(n.inputs[0], factor)
        for s, v in zip(ins, (a, b)):
            self.plug(s, (*v, 1.0) if isinstance(v, tuple) and len(v) == 3 else v)
        return next(s for s in n.outputs if s.type == kind)

    def attribute(self, name, fac=False):
        n = self.node("ShaderNodeAttribute", attribute_name=name)
        return n.outputs["Fac" if fac else "Vector"]


def _material(name):
    m = bpy.data.materials.new(name)
    if not NEW:
        m.use_nodes = True  # always on since Blender 5
    return m, Net(m.node_tree), m.node_tree.nodes["Principled BSDF"]


# surfaces ---------------------------------------------------------------------------------------------------------
# colour (linear), metal, roughness, coat, how far the roughness drifts. Metals from measured data, dark finishes never below 0.02
STEEL = {
    "blued": ((0.050, 0.055, 0.066), 1.0, 0.30, 0.25, 0.05), "black": ((0.045, 0.045, 0.047), 1.0, 0.36, 0.1, 0.05),
    "phosphate": ((0.042, 0.044, 0.040), 0.0, 0.62, 0.0, 0.06), "painted": ((0.045, 0.085, 0.060), 0.0, 0.42, 0.1, 0.05),
    "bare": ((0.55, 0.53, 0.51), 1.0, 0.26, 0.0, 0.07), "stainless": ((0.669, 0.639, 0.598), 1.0, 0.24, 0.0, 0.05),
    "cast": ((0.33, 0.32, 0.31), 1.0, 0.44, 0.0, 0.08), "brass": ((0.80, 0.62, 0.30), 1.0, 0.28, 0.0, 0.08), "copper": ((0.88, 0.55, 0.44), 1.0, 0.30, 0.0, 0.08),
}


def steel(kind="blued", colour=None, rough=None, brushed=0.0):
    """Even colour, uneven polish. Blotches in the colour are what makes metal look computed. `brushed` 0.4-0.8 stretches the highlight across the hairlines."""
    base, metal, r, coat, drift = STEEL[kind]
    m, n, b = _material(f"steel {kind}")
    where = n.attribute("grain")
    big = n.noise(where, 14, 3)                                             # patches of 5-10 cm: handled, wiped, dry
    fine = n.noise(n.vector("MULTIPLY", where, (6.0, 160.0, 160.0)), 6, 2)  # hairlines along the part
    polish = n.math("ADD", n.span(big, 0.3, 0.7, -drift, drift), n.span(fine, 0.3, 0.7, -0.03, 0.03))
    n.plug(b.inputs["Base Color"], (*(colour or base), 1.0))
    b.inputs["Metallic"].default_value = metal
    n.plug(b.inputs["Roughness"], n.math("ADD", polish, rough or r, clamp=True))
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = 0.12
    b.inputs["Anisotropic"].default_value = brushed
    if brushed:                                                             # the highlight runs across the hairlines, on round parts too
        turn = n.node("ShaderNodeVectorTransform", vector_type="VECTOR", convert_from="OBJECT", convert_to="WORLD")
        n.plug(turn.inputs[0], n.attribute("along"))
        n.plug(b.inputs["Tangent"], n.vector("NORMALIZE", n.vector("CROSS_PRODUCT", n.node("ShaderNodeNewGeometry").outputs["Normal"], turn.outputs[0])))
    if kind in ("cast", "phosphate"):  # a skin like orange peel, only visible in the highlight
        bump = n.node("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.25 if kind == "cast" else 0.1
        bump.inputs["Distance"].default_value = 0.0004
        n.plug(bump.inputs["Height"], n.noise(where, 900 if kind == "cast" else 2500, 2))
        n.plug(b.inputs["Normal"], bump.outputs["Normal"])
    m["colour"], m["kind"] = base, kind
    return m


# light wood between the rings, dark wood in them, width of a ring in mm, roughness, coat
WOOD = {
    "walnut": ((0.150, 0.072, 0.036), (0.058, 0.026, 0.013), 3.0, 0.40, 0.15), "oak": ((0.330, 0.200, 0.100), (0.170, 0.090, 0.040), 2.6, 0.48, 0.0),
    "beech": ((0.480, 0.290, 0.160), (0.330, 0.180, 0.090), 2.2, 0.45, 0.05), "pine": ((0.560, 0.350, 0.160), (0.340, 0.165, 0.060), 4.0, 0.50, 0.0),
    "rosewood": ((0.130, 0.042, 0.022), (0.030, 0.011, 0.008), 2.4, 0.32, 0.3), "old": ((0.150, 0.110, 0.078), (0.062, 0.043, 0.030), 3.2, 0.72, 0.0),
}


def wood(kind="oak", rough=None, spread=0.0):
    """Rings around a core that lies beside the board, so the long sides show grain and the ends show rings, as in a tree."""
    light, dark, ring, r, coat = WOOD[kind]
    m, n, b = _material(f"wood {kind}")
    where = n.attribute("grain")
    slow = n.vector("MULTIPLY", where, (0.9, 7.0, 7.0))                     # everything is long along the fibre
    bent = n.node("ShaderNodeTexNoise")
    n.plug(bent.inputs["Vector"], slow)
    bent.inputs["Scale"].default_value, bent.inputs["Detail"].default_value = 1.6, 2.0
    push = n.vector("SCALE", n.vector("SUBTRACT", bent.outputs["Color"], (0.5, 0.5, 0.5)))
    push.node.inputs["Scale"].default_value = ring * 0.0022
    core = n.vector("MULTIPLY", n.vector("ADD", where, push), (0.0, 1.0, 1.0))
    far = n.vector("LENGTH", core)
    years = n.node("ShaderNodeTexNoise", noise_dimensions="1D")                 # wet years make wide rings, dry years narrow ones
    n.plug(years.inputs["W"], far)
    years.inputs["Scale"].default_value, years.inputs["Detail"].default_value = 260 / ring, 2.0
    turn = n.math("FRACT", n.math("ADD", n.math("DIVIDE", far, ring / 1000), n.math("MULTIPLY", years.outputs[0], 2.6)))
    late = n.math("MULTIPLY", n.math("POWER", turn, 2.2), n.span(turn, 0.93, 1.0, 1.0, 0.0))  # light spring wood grows dark, then a sharp border
    fibre = n.noise(n.vector("MULTIPLY", where, (0.02, 1.0, 1.0)), 1100, 3, 0.6)
    pores = n.span(n.noise(n.vector("MULTIPLY", where, (0.05, 1.0, 1.0)), 700, 1), 0.60, 0.72)
    tone = n.math("ADD", n.math("MULTIPLY", late, 0.75), n.span(fibre, 0.3, 0.7, -0.12, 0.22), clamp=True)
    paint = n.mix(tone, light, dark)
    paint = n.mix(n.math("MULTIPLY", pores, 0.45), paint, tuple(c * 0.45 for c in dark))
    shade = n.node("ShaderNodeHueSaturation")
    own = n.attribute("own", True)
    n.plug(shade.inputs["Value"], n.span(own, 0, 1, 1 - spread, 1 + spread * 0.7))
    n.plug(shade.inputs["Saturation"], n.span(own, 1, 0, 0.92, 1.06))
    n.plug(shade.inputs["Color"], paint)
    n.plug(b.inputs["Base Color"], shade.outputs[0])
    n.plug(b.inputs["Roughness"], n.math("ADD", n.math("MULTIPLY", tone, -0.08), n.span(fibre, 0.3, 0.7, (rough or r) - 0.02, (rough or r) + 0.1)))
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = 0.2
    bump = n.node("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.34 if kind == "old" else 0.2
    bump.inputs["Distance"].default_value = 0.0006 if kind == "old" else 0.0002
    n.plug(bump.inputs["Height"], n.math("SUBTRACT", n.math("MULTIPLY", tone, -0.5), pores))
    n.plug(b.inputs["Normal"], bump.outputs["Normal"])
    m["kind"] = kind
    return m


def plain(name, colour, rough=0.5, metal=0.0, **more):
    """Everything else: rubber (0.023 grey, 0.8), black plastic (0.035, 0.5), leather, paint. Linear colour. more: Coat_Weight=0.3 and so on."""
    m, n, b = _material(name)
    b.inputs["Base Color"].default_value = (*colour, 1.0)
    n.plug(b.inputs["Roughness"], n.span(n.noise(n.attribute("grain"), 18, 3), 0.3, 0.7, rough - 0.05, rough + 0.05))
    b.inputs["Metallic"].default_value = metal
    for k, v in more.items():
        b.inputs[k.replace("_", " ")].default_value = v
    return m


def _grain(ob, axis="auto", seed=None):
    """Gives every point its place in the raw piece of wood or metal: x along the fibre, in metres, core beside the part."""
    r = random.Random(seed if seed is not None else ob.name)
    size = Vector([d for d in ob.dimensions])
    i = "xyz".index(axis) if axis != "auto" else max(range(3), key=lambda k: size[k])
    order = (i, (i + 1) % 3, (i + 2) % 3)
    shift = Vector((r.uniform(-5, 5), r.choice((-1, 1)) * (0.02 + max(size) * 0.12 + r.random() * 0.03), r.uniform(-0.02, 0.02)))
    s = ob.scale
    me = ob.data
    for name, kind in (("grain", "FLOAT_VECTOR"), ("along", "FLOAT_VECTOR"), ("own", "FLOAT")):
        if name in me.attributes:
            me.attributes.remove(me.attributes[name])
        me.attributes.new(name, kind, "POINT")
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3) * np.array(s)
    me.attributes["grain"].data.foreach_set("vector", (co[:, order] + np.array(shift)).astype(np.float32).ravel())
    me.attributes["along"].data.foreach_set("vector", np.tile(np.eye(3, dtype=np.float32)[i], len(me.vertices)))
    me.attributes["own"].data.foreach_set("value", np.full(len(me.vertices), r.random(), np.float32))


def put(ob, material, axis="auto"):
    """One material on one or several objects, each with its own piece of grain."""
    for o in ob if isinstance(ob, (list, tuple)) else [ob]:
        if max(abs(v - 1) for v in o.scale) > 0.001:
            print(f"- {o.name}: scale {tuple(round(v, 2) for v in o.scale)} is not applied, bevels have the wrong width")
        o.data.materials.clear()
        o.data.materials.append(material)
        _grain(o, axis)
        if o not in STATE["props"]:
            STATE["props"].append(o)
    return ob


# wear -------------------------------------------------------------------------------------------------------------
def wear(ob, zones, to="bare", amount=0.5, reach=0.0025, dust=0.3):
    """Where things touch: (point in the space of the object, radius). Edges there lose their finish in chips, around it they only get lighter.

    Tell a story with 3-6 zones: where the hand is, what hits the table, what slides, where the screwdriver slips. Rest stays whole.
    On wood() the varnish gets thin there instead, softly and along the grain.
    """
    old = ob.data.materials[0]
    m = old.copy()
    ob.data.materials[0] = m
    n = Net(m.node_tree)
    b = m.node_tree.nodes["Principled BSDF"]
    place = None
    for k, (at, radius) in enumerate(zones):
        spot = bpy.data.objects.new(f"{ob.name} wear {k + 1}", None)
        spot.empty_display_size = radius
        bpy.context.scene.collection.objects.link(spot)
        spot.parent, spot.location = ob, at
        co = n.node("ShaderNodeTexCoord", object=spot)
        near = n.span(n.vector("LENGTH", co.outputs["Object"]), radius, radius * 0.25, 0.0, 1.0, smooth=True)
        place = near if place is None else n.math("MAXIMUM", place, near)
    inside = n.node("ShaderNodeAmbientOcclusion", samples=8, inside=True, only_local=True)
    inside.inputs["Distance"].default_value = reach
    edge = n.span(inside.outputs["AO"], 0.93, 0.55)                         # thin material behind the surface = an edge that sticks out
    where = n.attribute("grain")
    torn = n.math("ADD", n.math("MULTIPLY", n.noise(where, 60, 5, 0.65), 0.7), n.math("MULTIPLY", n.noise(where, 420, 3), 0.3))
    strength = n.math("MULTIPLY", edge, place)
    limit = 0.80 - 0.45 * amount
    chips = n.span(n.math("ADD", n.math("MULTIPLY", strength, 0.62), n.math("MULTIPLY", torn, 0.55)), limit, limit + 0.05)
    chips = n.math("MULTIPLY", chips, n.span(strength, 0.04, 0.12))
    halo = n.math("MULTIPLY", n.math("MULTIPLY", place, n.span(torn, 0.35, 0.65)), 0.35)   # rubbed smooth, not through
    timber = old.get("kind") in WOOD
    lost = STEEL.get(to, STEEL["bare"])

    def through(name, value, factor, colour=False):
        s = b.inputs[name]
        before = s.links[0].from_socket if s.is_linked else (tuple(s.default_value)[:3] if colour else s.default_value)
        n.plug(s, n.mix(factor, before, value, colour))
    if timber:
        # varnish gets thin where hands are: a soft change over centimetres that frays along the grain. A hard border looks like a sticker
        fibre = n.noise(n.vector("MULTIPLY", where, (5.0, 90.0, 90.0)), 1, 4, 0.6)
        soft = n.math("ADD", n.math("MULTIPLY", place, 0.95), n.math("MULTIPLY", n.math("SUBTRACT", fibre, 0.5), 0.9))
        thin = n.math("MULTIPLY", n.span(soft, 0.25, 0.95, 0.0, 1.0, smooth=True), min(1.0, amount * 1.3))
        s_ = b.inputs["Base Color"]
        before = s_.links[0].from_socket if s_.is_linked else tuple(s_.default_value)[:3]
        paler = n.node("ShaderNodeHueSaturation")
        paler.inputs["Saturation"].default_value, paler.inputs["Value"].default_value = 0.82, 1.55
        n.plug(paler.inputs["Color"], before)
        through("Base Color", paler.outputs[0], thin, True)
        through("Roughness", 0.62, thin)
        through("Coat Weight", 0.0, thin)
        halo = n.math("MULTIPLY", thin, 0.0)
        chips = n.math("MULTIPLY", chips, 0.8)
    through("Roughness", lost[2] - 0.04, halo)
    if dust:  # grey film in the corners that nobody wipes
        cave = n.node("ShaderNodeAmbientOcclusion", samples=8, only_local=False)
        cave.inputs["Distance"].default_value = 0.012
        up = n.node("ShaderNodeNewGeometry").outputs["Normal"]
        lying = n.span(n.vector("DOT_PRODUCT", up, (0, 0, 1)), -0.2, 0.8, 0.35, 1.0)
        film = n.math("MULTIPLY", n.math("MULTIPLY", n.span(cave.outputs["AO"], 0.75, 0.3), lying), dust)
        through("Base Color", (0.16, 0.14, 0.12), film, True)
        through("Roughness", 0.9, film)
        through("Metallic", 0.0, film)
    through("Base Color", tuple(min(0.75, 2.2 * c) for c in WOOD[old["kind"]][0]) if timber else lost[0], chips, True)
    through("Metallic", 0.0 if timber else 1.0, chips)
    through("Roughness", 0.75 if timber else lost[2], chips)
    through("Coat Weight", 0.0, chips)
    show = n.node("ShaderNodeEmission", name="wear mask")
    n.plug(show.inputs["Color"], n.mix(chips, (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)))
    STATE["wear"][ob.name] = m.name
    return m


# floors -----------------------------------------------------------------------------------------------------------
def _floor(name, bm, material):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    me.materials.append(material)
    STATE["floor"] = ob
    return ob


def planks(size=(2.4, 1.8), kind="old", wide=(0.11, 0.15), long=(0.9, 2.2), gap=0.003, turn=12, seed=3):
    """Real boards, one body each. A picture of boards from stretched noise looks smeared, because it has no gaps, ends or thickness."""
    r = random.Random(seed)
    bm = bmesh.new()
    grain, own = bm.verts.layers.float_vector.new("grain"), bm.verts.layers.float.new("own")
    y = -size[1] / 2
    while y < size[1] / 2:
        w = r.uniform(*wide)
        x = -size[0] / 2 - r.uniform(0, long[1])
        while x < size[0] / 2:
            length = r.uniform(*long)
            made = bmesh.ops.create_cube(bm, size=1)["verts"]
            bmesh.ops.transform(bm, matrix=Matrix.Diagonal((length - gap, w - gap, 0.022, 1)), verts=made)
            offset = Vector((r.uniform(-9, 9), r.uniform(-0.02, 0.02), r.choice((-1, 1)) * r.uniform(0.03, 0.11)))
            tone = r.random()
            bevelled = bmesh.ops.bevel(bm, geom=list({e for v in made for e in v.link_edges}), offset=r.uniform(0.0012, 0.0028), segments=2, affect="EDGES", profile=0.6)
            group = {v for v in bevelled["verts"]} | {v for v in made if v.is_valid}
            for v in group:
                v[grain], v[own] = v.co + offset, tone
            move = Matrix.Translation((x + length / 2, y + w / 2, -0.011 + r.uniform(-7e-4, 0))) @ Matrix.Rotation(r.uniform(-0.002, 0.002), 4, "Z") @ Matrix.Rotation(r.uniform(-0.004, 0.004), 4, "X")
            bmesh.ops.transform(bm, matrix=move, verts=list(group))
            x += length
        y += w
    for f in bm.faces:
        f.smooth = False
    ob = _floor("Floor", bm, wood(kind, spread=0.28))
    dark = bmesh.new()
    bmesh.ops.create_grid(dark, x_segments=1, y_segments=1, size=max(size))
    for v in dark.verts:
        v.co.z = -0.021
    under = _floor("Floor below", dark, plain("gap", (0.012, 0.010, 0.009), 0.95))
    ob.rotation_euler.z = under.rotation_euler.z = math.radians(turn)
    STATE["floor"] = ob
    return ob


def concrete(size=(2.4, 1.8), tone=0.24, cracks=0.5, seed=0):
    """Trowelled concrete: cloudy at 30 cm, sand up close, a few hairline cracks and pits. Not one noise at one size."""
    m, n, b = _material("concrete")
    geo = n.node("ShaderNodeNewGeometry")
    where = n.vector("ADD", geo.outputs["Position"], (seed * 3.1, seed * 1.7, 0))
    cloud, patch, sand = n.noise(where, 2.2, 5, 0.55, 0.3), n.noise(where, 11, 4, 0.6), n.noise(where, 900, 2)
    v = n.math("ADD", n.span(cloud, 0.3, 0.7, tone * 0.72, tone * 1.22), n.math("ADD", n.span(patch, 0.3, 0.7, -tone * 0.17, tone * 0.17), n.span(sand, 0.3, 0.7, -tone * 0.16, tone * 0.16)))
    bend = n.vector("ADD", where, n.vector("SCALE", n.node("ShaderNodeTexNoise").outputs["Color"]))
    bent = next(k for k in m.node_tree.nodes if k.type == "TEX_NOISE" and not k.inputs["Vector"].is_linked)
    n.plug(bent.inputs["Vector"], where)
    bent.inputs["Scale"].default_value, bent.inputs["Detail"].default_value = 5, 6
    next(k for k in m.node_tree.nodes if k.type == "VECT_MATH" and k.operation == "SCALE").inputs["Scale"].default_value = 0.22
    cell = n.node("ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE")
    n.plug(cell.inputs["Vector"], bend)
    cell.inputs["Scale"].default_value = 0.9
    line = n.math("MULTIPLY", n.span(cell.outputs["Distance"], 0.0016, 0.0004), n.span(n.noise(where, 1.7, 2), 0.62 - 0.2 * cracks, 0.70 - 0.2 * cracks))
    hole = n.node("ShaderNodeTexVoronoi")
    n.plug(hole.inputs["Vector"], where)
    hole.inputs["Scale"].default_value = 34
    pits = n.math("MULTIPLY", n.span(hole.outputs["Distance"], 0.10, 0.05), n.span(n.noise(where, 7, 2), 0.54, 0.60))
    colour = n.node("ShaderNodeCombineColor")
    for socket, k in zip(colour.inputs, (1.03, 1.0, 0.95)):
        n.plug(socket, n.math("MULTIPLY", v, k))
    n.plug(b.inputs["Base Color"], n.mix(n.math("MAXIMUM", line, n.math("MULTIPLY", pits, 0.6)), colour.outputs[0], (tone * 0.18,) * 3))
    n.plug(b.inputs["Roughness"], n.span(patch, 0.3, 0.7, 0.72, 0.9))
    bump = n.node("ShaderNodeBump")
    bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = 0.45, 0.0012
    n.plug(bump.inputs["Height"], n.math("SUBTRACT", n.math("ADD", n.math("MULTIPLY", sand, 0.25), n.math("MULTIPLY", patch, 0.9)), n.math("MULTIPLY", n.math("MAXIMUM", line, pits), 1.4)))
    n.plug(b.inputs["Normal"], bump.outputs["Normal"])
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=0.5)
    bmesh.ops.transform(bm, matrix=Matrix.Diagonal((*size, 1, 1)), verts=bm.verts)
    return _floor("Floor", bm, m)


def crumbs(around, count=26, size=(0.0008, 0.004), radius=0.35, seed=1, colour=(0.17, 0.14, 0.11)):
    """A few splinters and grains on the floor near the prop, never under it. They tell the eye how big everything is."""
    r = random.Random(seed)
    centre = sum((o.matrix_world @ Vector(c) for o in around for c in o.bound_box), Vector()) / (8 * len(around))
    graph = bpy.context.evaluated_depsgraph_get()
    trees = [BVHTree.FromObject(o, graph) for o in around]
    bm = bmesh.new()
    made = 0
    while made < count:
        a, d = r.uniform(0, math.tau), radius * r.random() ** 0.6
        p = Vector((centre.x + math.cos(a) * d, centre.y + math.sin(a) * d, 0))
        if any(t.ray_cast(o.matrix_world.inverted() @ (p + Vector((0, 0, 0.0005))), o.matrix_world.inverted().to_3x3() @ Vector((0, 0, 1)))[0] for o, t in zip(around, trees)):
            continue
        s = size[0] + (size[1] - size[0]) * r.random() ** 3
        v = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=s)["verts"]
        for q in v:
            q.co *= r.uniform(0.6, 1.1)
        flat = Matrix.Diagonal((r.uniform(0.7, 2.4), 1, r.uniform(0.35, 0.8), 1))
        bmesh.ops.transform(bm, matrix=Matrix.Translation(p + Vector((0, 0, s * 0.25))) @ Matrix.Rotation(r.uniform(0, 6), 4, "Z") @ flat, verts=v)
        made += 1
    keep = STATE["floor"]
    ob = _floor("Crumbs", bm, plain("crumbs", colour, 0.85))
    STATE["floor"] = keep
    return ob


# scene ------------------------------------------------------------------------------------------------------------
def studio(width=1920, height=1080, look="AgX - Base Contrast", exposure=0.0, world=0.03):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.render.resolution_x, sc.render.resolution_y = width, height
    c = sc.cycles
    gpu = False
    if "cycles" in bpy.context.preferences.addons:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for kind in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
            try:
                prefs.compute_device_type = kind
            except TypeError:
                continue
            prefs.get_devices()
            for d in prefs.devices:
                d.use = d.type == kind
            gpu = any(d.type == kind for d in prefs.devices)
            if gpu:
                break
    c.device = "GPU" if gpu else "CPU"
    c.use_adaptive_sampling = c.use_denoising = True
    c.denoiser, c.denoising_input_passes, c.denoising_prefilter = "OPENIMAGEDENOISE", "RGB_ALBEDO_NORMAL", "ACCURATE"
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.transmission_bounces = 8, 3, 4, 8
    c.caustics_reflective = c.caustics_refractive = False
    c.sample_clamp_indirect = 5
    sc.render.use_persistent_data = True
    v = sc.view_settings
    v.view_transform = "AgX"
    for name in (look, "None"):
        try:
            v.look = name
            break
        except TypeError:
            pass
    v.exposure = exposure
    w = bpy.data.worlds.new("Studio")
    if not NEW:
        w.use_nodes = True
    sc.world = w
    back = next((k for k in w.node_tree.nodes if k.type == "BACKGROUND"), None)
    back.inputs["Color"].default_value = (1, 1, 1, 1)      # neutral: the surroundings colour every shadow
    back.inputs["Strength"].default_value = world
    print(f"- Cycles on the {c.device}")


def backdrop(centre=(0.115, 0.130, 0.155), rim=(0.010, 0.012, 0.015), size=0.75):
    """Soft studio background for an object that hovers: bright behind it, dark at the borders. Only the camera sees it, so there are
    no shadows on a wall and the light does not change. Colours are linear."""
    t = bpy.context.scene.world.node_tree
    n = Net(t)
    out = next(k for k in t.nodes if k.type == "OUTPUT_WORLD")
    light = next(k for k in t.nodes if k.type == "BACKGROUND" and not k.name.startswith("backdrop"))
    for k in [k for k in t.nodes if k.name.startswith("backdrop")]:
        t.nodes.remove(k)
    first = set(t.nodes)
    place = n.vector("SUBTRACT", n.node("ShaderNodeTexCoord").outputs["Window"], (0.5, 0.5, 0.0))
    flat = n.vector("MULTIPLY", place, (1.0, 0.62, 0.0))
    away = n.span(n.vector("LENGTH", flat), 0.0, size, 0.0, 1.0, smooth=True)
    grain = n.math("MULTIPLY", n.math("SUBTRACT", n.node("ShaderNodeTexWhiteNoise").outputs[0], 0.5), 0.012)     # against stripes in dark gradients
    show = n.node("ShaderNodeBackground")
    n.plug(show.inputs["Color"], n.mix(n.math("ADD", away, grain, clamp=True), tuple(centre), tuple(rim)))
    both = n.node("ShaderNodeMixShader")
    n.plug(both.inputs[0], n.node("ShaderNodeLightPath").outputs["Is Camera Ray"])
    t.links.new(light.outputs[0], both.inputs[1])
    t.links.new(show.outputs[0], both.inputs[2])
    t.links.new(both.outputs[0], out.inputs["Surface"])
    for k in set(t.nodes) - first:
        k.name = "backdrop"
    STATE["floor"] = None


def _look_at(ob, target):
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()


def _box(obs):
    pts = [o.matrix_world @ Vector(c) for o in obs for c in o.bound_box]
    low, high = Vector([min(p[i] for p in pts) for i in range(3)]), Vector([max(p[i] for p in pts) for i in range(3)])
    return low, high


def drop(obs):
    """Moves the whole prop so that its lowest point touches the floor."""
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    low = min((o.matrix_world @ v.co).z for o in obs for v in o.evaluated_get(graph).data.vertices)
    tops = [o for o in obs if o.parent not in obs]
    for o in tops:
        o.matrix_world = Matrix.Translation((0, 0, -low)) @ o.matrix_world
    bpy.context.view_layer.update()
    return -low


VIEWS = {"hero": (-38, 27), "low": (-30, 11), "top": (0, 89.9), "side": (0, 14)}  # degrees to the side, degrees up


def camera(obs, view="hero", lens=85, fill=0.68, f=8.0, turn=None, up=None):
    """A long lens, far enough away that the prop fills `fill` of the picture. Focus on the nearest part."""
    sc = bpy.context.scene
    bpy.context.view_layer.update()
    low, high = _box(obs)
    middle = (low + high) / 2
    side, rise = VIEWS[view]
    side, rise = math.radians(turn if turn is not None else side), math.radians(up if up is not None else rise)
    away = Vector((math.sin(side) * math.cos(rise), -math.cos(side) * math.cos(rise), math.sin(rise)))
    d = bpy.data.cameras.new("Camera")
    d.lens, d.sensor_width, d.clip_start = lens, 36, 0.01
    ob = bpy.data.objects.new("Camera", d)
    sc.collection.objects.link(ob)
    sc.camera = ob
    far = max(high - low) * lens / 36 / fill
    pts = [o.matrix_world @ Vector(c) for o in obs for c in o.bound_box]
    for _ in range(6):
        ob.location = middle + away * far
        _look_at(ob, middle)
        bpy.context.view_layer.update()
        seen = [world_to_camera_view(sc, ob, p) for p in pts]
        w, h = (max(s[i] for s in seen) - min(s[i] for s in seen) for i in (0, 1))
        middle += ob.matrix_world.to_3x3() @ Vector(((max(s.x for s in seen) + min(s.x for s in seen) - 1) / 2 * 36 / lens * far, (max(s.y for s in seen) + min(s.y for s in seen) - 1) / 2 * 36 / lens * far * sc.render.resolution_y / sc.render.resolution_x, 0))
        far *= max(w, h) / fill
    d.dof.use_dof = True
    d.dof.aperture_fstop = f
    d.dof.focus_distance = far * 0.5 + 0.5 * min(-(ob.matrix_world.inverted() @ p).z for p in pts)
    STATE["shown"] = list(obs)
    return ob


def _area(name, w, h, watts, at, target, kelvin, spread=120):
    d = bpy.data.lights.new(name, "AREA")
    d.shape, d.size, d.size_y, d.energy, d.spread = "RECTANGLE", w, h, watts, math.radians(spread)
    if hasattr(d, "use_temperature"):
        d.use_temperature, d.temperature = True, kelvin
    ob = bpy.data.objects.new(name, d)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = at
    _look_at(ob, target)
    return ob


# kind: name, across, up (degrees seen from the camera), distance, size (both in lengths of the prop), share of light, kelvin
LIGHT = {
    "hero": (("Key", -55, 45, 1.6, (1.2, 0.9), 1.0, 5400), ("Fill", 70, 25, 2.0, (1.5, 1.5), 0.28, 6200), ("Rim", 160, 35, 1.5, (1.2, 0.18), 0.55, 5800)),
    "dark_metal": (("Card", 165, 58, 1.5, (2.2, 1.3), 1.0, 5600), ("Key", -70, 35, 1.7, (1.0, 1.0), 0.75, 5300), ("Edge", 100, 20, 1.5, (0.15, 1.2), 0.35, 6000), ("Front", -8, 9, 1.9, (2.4, 0.7), 0.30, 5800)),
    "top": (("Key", 170, 72, 1.7, (1.9, 1.4), 1.0, 5500), ("Fill", 0, 35, 2.2, (2.0, 0.8), 0.25, 6000)),
    "window": (("Window", -80, 30, 2.2, (0.9, 1.4), 1.0, 5900), ("Bounce", 90, 20, 2.4, (2.0, 1.6), 0.18, 5600), ("Lamp", 150, 30, 2.6, (0.3, 0.3), 0.25, 3200)),
}


def lights(kind="hero", power=1.0):
    """Big soft sources measured in lengths of the prop. Black metal shows its form only in what it mirrors, so it gets a wide card behind it."""
    for o in [o for o in bpy.data.objects if o.type == "LIGHT" and o.get("studio")]:
        bpy.data.objects.remove(o)
    low, high = _box(STATE.get("shown") or STATE["props"])
    middle, length = (low + high) / 2, max(high - low)
    cam = bpy.context.scene.camera
    face = cam.location - middle
    base = math.atan2(face.y, face.x) if abs(face.x) + abs(face.y) > 1e-3 else -math.pi / 2
    for name, across, up, far, size, share, kelvin in LIGHT[kind]:
        a, e = base + math.radians(across), math.radians(up)
        at = middle + Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e))) * far * length
        ob = _area(name, size[0] * length, size[1] * length, 34 * power * share * (length * far) ** 2, at, middle, kelvin)
        ob["studio"] = True


def expose(target=0.36):
    """Measures a tiny picture and sets the exposure, as a camera does. Afterwards change light by its direction and size, not by its power.

    Without a floor only the prop counts, or a dark background makes it burn out.
    """
    sc = bpy.context.scene
    alone = not STATE["floor"]
    grey = np.array([0.2126, 0.7152, 0.0722], np.float32)
    for _ in range(4):
        def small(sc):
            sc.render.resolution_percentage = 15
            sc.render.film_transparent = alone
            return lambda: None
        px = _aside(bpy.app.tempdir + "meter.png", small)
        y = px[..., :3] @ grey
        if alone and (px[..., 3] > 0.9).any():
            y = y[px[..., 3] > 0.9]
        step = math.log2(max(target, 0.02) / max(float(y.mean()), 0.004)) * 1.35
        sc.view_settings.exposure = max(-6, min(6, sc.view_settings.exposure + step))
        if abs(step) < 0.08:
            break
    print(f"- exposure {sc.view_settings.exposure:+.2f}")


def shot(path, final=False, crop=None, samples=None):
    """Preview: half size, coarse. `crop` (left, bottom, right, top from 0 to 1) shows a detail at full size."""
    sc = bpy.context.scene
    c = sc.cycles
    c.samples, c.adaptive_threshold = (samples or 400, 0.015) if final else (samples or 48, 0.08)
    sc.render.resolution_percentage = 100 if final or crop else 50
    sc.render.use_border = sc.render.use_crop_to_border = bool(crop)
    if crop:
        sc.render.border_min_x, sc.render.border_min_y, sc.render.border_max_x, sc.render.border_max_y = crop
    sc.render.image_settings.file_format = "PNG"
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    sc.render.use_border = sc.render.use_crop_to_border = False
    return path


# checks -----------------------------------------------------------------------------------------------------------
def _islands(me):
    """Number of the connected piece for every vertex, points in the same place count as one. Works on millions of points."""
    n = len(me.vertices)
    co = np.empty(n * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    step = max(float((co.max(0) - co.min(0)).max()) * 2e-5, 1e-9)
    _, same = np.unique(np.round((co - co.min(0)) / step).astype(np.int64) @ np.array([1, 1 << 20, 1 << 40]), return_inverse=True)
    label = np.arange(same.max() + 1)
    ends = np.empty(len(me.edges) * 2, np.int32)
    me.edges.foreach_get("vertices", ends)
    a, b = same[ends[::2]], same[ends[1::2]]
    while len(a):
        low = np.minimum(label[a], label[b])
        before = label.copy()
        np.minimum.at(label, a, low)
        np.minimum.at(label, b, low)
        label = label[label]
        if (label == before).all():
            break
    return label[same]


def _strays(me, most=60):
    """Loose pieces inside one mesh: sheets without thickness, and bits that touch nothing. (kind, faces, place, distance)"""
    n = len(me.polygons)
    if not n:
        return []
    label = _islands(me)
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    me.calc_loop_triangles()
    tri = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", tri)
    tri = tri.reshape(-1, 3)
    owner = label[tri[:, 0]]
    names, count = np.unique(owner, return_counts=True)
    big = float((co.max(0) - co.min(0)).max())
    main = names[np.argmax(count)]
    out = []
    small = [i for i in names[np.argsort(count)] if i != main or len(names) == 1][:most]
    for i in small:
        mine = tri[owner == i]
        pts = co[np.unique(mine)]
        cross = np.cross(co[mine[:, 1]] - co[mine[:, 0]], co[mine[:, 2]] - co[mine[:, 0]])
        area = float(np.linalg.norm(cross, axis=1).sum() / 2)
        inside = abs(float((co[mine[:, 0]] * cross).sum() / 6 - (pts.mean(0) * cross.sum(0)).sum() / 6))
        middle = pts.mean(0)
        far = np.linalg.svd(pts - middle, compute_uv=False)[-1] / max(len(pts), 1) ** 0.5 if len(pts) > 2 else 0.0
        keys = np.sort(np.concatenate([mine[:, [0, 1]], mine[:, [1, 2]], mine[:, [2, 0]]]), axis=1)
        _, twice = np.unique(keys[:, 0].astype(np.int64) * len(co) + keys[:, 1], return_counts=True)
        if (twice == 1).any() and far < area ** 0.5 * 0.03 and area > (big * 0.004) ** 2 and inside < area ** 1.5 * 0.05:
            out.append(("sheet", len(mine), tuple(middle), 0.0))
            continue
        if len(names) > 1:
            rest = tri[owner != i]
            tree = BVHTree.FromPolygons(co.tolist(), rest.tolist()) if len(rest) < 400000 else None
            if tree:
                own = BVHTree.FromPolygons(co.tolist(), mine.tolist())
                gap = 0.0 if own.overlap(tree) else min(tree.find_nearest(Vector(p))[3] for p in pts[:: max(1, len(pts) // 200)])
                if gap > big * 0.0015:
                    out.append(("loose", len(mine), tuple(middle), gap))
    return out


def _black(me):
    """Share of the surface whose shading points away from the surface itself. It shows as black splinters beside cuts."""
    me.calc_loop_triangles()
    n = len(me.loop_triangles)
    if not n:
        return 0.0, None
    loops, points = np.empty(n * 3, np.int32), np.empty(n * 3, np.int32)
    me.loop_triangles.foreach_get("loops", loops)
    me.loop_triangles.foreach_get("vertices", points)
    light, co = np.empty(len(me.loops) * 3, np.float32), np.empty(len(me.vertices) * 3, np.float32)
    me.corner_normals.foreach_get("vector", light)
    me.vertices.foreach_get("co", co)
    a, b, c = (co.reshape(-1, 3)[points.reshape(-1, 3)[:, k]] for k in range(3))
    flat = np.cross(b - a, c - a)
    area = np.linalg.norm(flat, axis=1)
    flat = flat / np.maximum(area[:, None], 1e-20)
    light = light.reshape(-1, 3)
    empty = (light * light).sum(1) < 0.1                                    # Blender gives no direction where a corner is nearly straight
    worst = np.min([np.where(empty[loops.reshape(-1, 3)[:, k]], 1.0, (light[loops.reshape(-1, 3)[:, k]] * flat).sum(1)) for k in range(3)], 0)
    bad = worst < 0.1
    where = (a + b + c)[bad][np.argmax(area[bad])] / 3 if bad.any() else None
    return float(area[bad].sum() / max(area.sum(), 1e-20)), where


def contacts(obs=None, touch=0.0004):
    """Parts of a prop hold on to each other and the whole stands on the floor. Names everything that does not."""
    obs = [o for o in (obs or STATE["props"]) if o.type == "MESH"]
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    data = {}
    for o in obs:
        bm = bmesh.new()
        bm.from_object(o, graph)
        bm.transform(o.matrix_world)
        data[o.name] = (BVHTree.FromBMesh(bm), [v.co.copy() for v in bm.verts])
        bm.free()
    names = list(data)
    group = {k: k for k in names}

    def root(k):
        while group[k] != k:
            k = group[k]
        return k
    gap = {k: (9.0, "") for k in names}
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            (ta, va), (tb, vb) = data[a], data[b]
            if ta.overlap(tb):
                d = 0.0
            else:
                d = min(min((t.find_nearest(p, 0.05)[3] or 9.0) for p in v[::max(1, len(v) // 2000)]) for t, v in ((tb, va), (ta, vb)))
            for k, other in ((a, b), (b, a)):
                gap[k] = min(gap[k], (d, other))
            if d <= touch:
                group[root(a)] = root(b)
    groups = {}
    for k in names:
        groups.setdefault(root(k), []).append(k)
    bad = 0
    print("== CONTACT ==")
    for members in sorted(groups.values(), key=len, reverse=True)[1:]:
        lowest = min(v.z for k in members for v in data[k][1])
        if abs(lowest) < 0.001:
            continue  # stands on the floor by itself
        bad += 1
        d, other = min(gap[k] for k in members)
        print(f"- {', '.join(members)}: hangs in the air" + (f", {d * 1000:.1f} mm from {other}" if d < 9 else ""))
    lowest = min(v.z for k in names for v in data[k][1])
    if STATE["floor"] and abs(lowest) > 0.0008:
        bad += 1
        print(f"- the prop {'floats' if lowest > 0 else 'sinks'} by {abs(lowest) * 1000:.1f} mm, drop() puts it down")
    total = 0
    for o in obs:
        me = bpy.data.meshes.new_from_object(o.evaluated_get(graph))
        me.transform(o.matrix_world)
        total += len(me.loops) - 2 * len(me.polygons)
        spot = lambda v: "(" + ", ".join(f"{c:.3f}" for c in v) + ")"
        for kind, faces, at, gap in _strays(me):
            alone = kind == "loose" and all(data[k][0].find_nearest(Vector(at), 0.02)[0] is None for k in names if k != o.name)
            if kind == "sheet":
                bad += 1
                print(f"- {o.name}: a flat piece without thickness at {spot(at)}, {faces} triangles. Left over from a cut? Delete it")
            elif alone:
                bad += 1
                print(f"- {o.name}: a piece of it hangs in the air at {spot(at)}, {gap * 1000:.1f} mm from the rest")
        share, where = _black(me)
        if share > 0.0015:
            bad += 1
            print(f"- {o.name}: {share:.1%} of it is shaded the wrong way, look for black splinters at {spot(where)}. A bevel ran into another edge beside a cut")
        bpy.data.meshes.remove(me)
        for m in o.data.materials:
            if m and m.node_tree and not m.node_tree.nodes.get("wear mask") and _edge_paint(m):
                bad += 1
                print(f"- {o.name}: {m.name} draws a line along EVERY edge ({_edge_paint(m)}). Real wear sits in 3-6 places: wear(ob, zones)")
    if total > 400000:
        print(f"- {total:,} triangles. Fine for one picture, heavy to work with. For a game make a light copy with game_ready.py")
    if not bad:
        print("- ok, everything holds")
    return bad


def _edge_paint(m):
    """An edge detector that feeds colour or metal without a place that limits it."""
    b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not b:
        return ""
    todo, seen, found, limited = [k.from_node for name in ("Base Color", "Metallic") if name in b.inputs for k in b.inputs[name].links], set(), "", False
    while todo:
        n = todo.pop()
        if n in seen:
            continue
        seen.add(n)
        if n.type == "BEVEL" or (n.type == "AMBIENT_OCCLUSION" and n.inside):
            found = "Bevel node" if n.type == "BEVEL" else "inner occlusion"
        if n.type == "NEW_GEOMETRY" and n.outputs["Pointiness"].is_linked:
            found = "Pointiness"
        if n.type == "TEX_COORD" and n.object or n.type in ("VERTEX_COLOR", "ATTRIBUTE"):
            limited = True                                                  # somebody chose places
        todo += [k.from_node for s in n.inputs for k in s.links]
    return "" if limited else found


def _pixels(path):
    image = bpy.data.images.load(str(path), check_existing=False)
    w, h = image.size
    px = np.empty(w * h * image.channels, np.float32)
    image.pixels.foreach_get(px)
    px = px.reshape(h, w, image.channels)
    bpy.data.images.remove(image)
    return px


def _aside(path, change):
    """A quick second render with something changed, and everything put back."""
    sc = bpy.context.scene
    keep = (sc.cycles.samples, sc.cycles.use_denoising, sc.render.resolution_percentage, sc.render.film_transparent, sc.view_settings.view_transform, sc.view_settings.look, sc.view_settings.exposure, sc.camera.data.dof.use_dof)
    sc.cycles.samples, sc.cycles.use_denoising, sc.render.resolution_percentage, sc.camera.data.dof.use_dof = 8, False, 50, False
    undo = change(sc)
    sc.render.image_settings.file_format = "PNG"
    try:
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        return _pixels(path)
    finally:
        undo()
        sc.view_settings.view_transform = keep[4]
        sc.view_settings.look = keep[5]
        sc.cycles.samples, sc.cycles.use_denoising, sc.render.resolution_percentage, sc.render.film_transparent, _, _, sc.view_settings.exposure, sc.camera.data.dof.use_dof = keep


def _silhouette(path):
    shown = STATE.get("shown") or STATE["props"]

    def change(sc):
        hidden = [(o, o.hide_render) for o in bpy.data.objects if o.type == "MESH" and o not in shown]
        for o, _ in hidden:
            o.hide_render = True
        sc.render.film_transparent = True
        return lambda: [setattr(o, "hide_render", was) for o, was in hidden]
    return _aside(path, change)[..., 3] > 0.5


def _worn(path):
    def change(sc):
        back, black = [], bpy.data.materials.new("no wear")
        if not NEW:
            black.use_nodes = True
        t = black.node_tree
        glow = t.nodes.new("ShaderNodeEmission")
        glow.inputs["Color"].default_value = (0, 0, 0, 1)
        t.links.new(glow.outputs[0], next(k for k in t.nodes if k.type == "OUTPUT_MATERIAL").inputs["Surface"])
        for m in bpy.data.materials:
            show = m.node_tree and m.node_tree.nodes.get("wear mask")
            if show:
                t, out = m.node_tree, next(k for k in m.node_tree.nodes if k.type == "OUTPUT_MATERIAL")
                was = out.inputs["Surface"].links[0].from_socket
                t.links.new(show.outputs[0], out.inputs["Surface"])
                back.append(lambda t=t, was=was, to=out.inputs["Surface"]: t.links.new(was, to))
        for o in [o for o in bpy.data.objects if o.type == "MESH"]:         # everything without wear turns black, parts without a material too
            if not o.data.materials:
                o.data.materials.append(black)
                back.append(lambda o=o: o.data.materials.clear())
            for slot in o.material_slots:
                m = slot.material
                if m != black and not (m and m.node_tree and m.node_tree.nodes.get("wear mask")):
                    slot.material = black
                    back.append(lambda slot=slot, m=m: setattr(slot, "material", m))
        sc.view_settings.view_transform, sc.view_settings.exposure = "Standard", 0

        def undo():
            for f in reversed(back):
                f()
            bpy.data.materials.remove(black)
        return undo
    return _aside(path, change)[..., 0]


def check(path, wear_too=True):
    """Numbers for a finished picture. They find what is broken, not what is beautiful."""
    px = _pixels(path)
    rgb = px[..., :3]
    y = rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    out, facts = [], []
    prop = _silhouette(str(path) + ".mask.png")
    if prop.shape != y.shape:
        rows = (np.arange(y.shape[0]) * prop.shape[0] / y.shape[0]).astype(int)
        cols = (np.arange(y.shape[1]) * prop.shape[1] / y.shape[1]).astype(int)
        prop = prop[rows][:, cols]
    on, off = y[prop], y[~prop]
    black, burnt = (on < 0.02).mean() * 100, (rgb.max(-1) > 0.985).mean() * 100
    facts.append(f"prop: {black:.1f}% black, brightness {on.mean():.2f}, floor {off.mean():.2f}, burnt in the picture {burnt:.2f}%")
    if black > 10:
        out.append(f"{black:.0f}% of the prop is black without detail. Wide card behind it (lights('dark_metal')), or a lighter finish, before you raise the exposure")
    if burnt > 0.6:
        out.append(f"{burnt:.1f}% burnt white. Less exposure, or a bigger lamp further away")
    if y.mean() > 0.68:
        out.append(f"the whole picture is washed out (average {y.mean():.2f}), expose() sets it")
    elif y.mean() < 0.12:
        out.append(f"the whole picture is too dark (average {y.mean():.2f}), expose() sets it")
    if on.std() < 0.07:
        out.append("the prop is evenly lit and looks flat. Key from the side, fill at a quarter of it")
    dark = (y > 0.04) & (y < 0.22) & ~prop
    if dark.mean() > 0.01:
        s, light = rgb[dark].mean(0), rgb[~prop & (y > np.percentile(off, 60))].mean(0)
        shift = (s / s.mean()) - (light / light.mean())
        facts.append(f"shadows against light: red {shift[0]:+.2f}, green {shift[1]:+.2f}, blue {shift[2]:+.2f}")
        if shift[2] > 0.16 and shift[0] > shift[1]:
            out.append("violet shadows. Neutral world, fill lamp at 5500-6500 K")
        elif np.abs(shift).max() > 0.25:
            out.append("shadows have a strong tint. Neutral world, fill close to the colour of the key")
    bare = [o.name for o in (STATE.get("shown") or STATE["props"]) if o.type == "MESH" and not any(m for m in o.data.materials)]
    if bare:
        out.append(f"no material: {', '.join(bare[:8])}. Grey plastic next to finished parts gives the picture away")
    grown = prop.copy()
    for _ in range(max(2, y.shape[1] // 160)):
        grown[1:] |= grown[:-1]
        grown[:-1] |= grown[1:]
        grown[:, 1:] |= grown[:, :-1]
        grown[:, :-1] |= grown[:, 1:]
    ring = grown & ~prop
    rows, cols = np.nonzero(prop)
    wide, tall = np.ptp(cols) / y.shape[1], np.ptp(rows) / y.shape[0]
    facts.append(f"prop fills {wide:.0%} of the width, {tall:.0%} of the height")
    if max(wide, tall) < 0.5:
        out.append("the prop is small in the picture, two thirds is a good size")
    if ring.any() and abs(y[ring].mean() - on.mean()) < 0.05 and on.std() < 0.12:
        out.append("the prop has the brightness of the floor. A rim light or another floor separates them")
    if wear_too and STATE["wear"]:
        worn = _worn(str(path) + ".wear.png") > 0.5
        share = worn[prop[:worn.shape[0], :worn.shape[1]]].mean() if worn.shape == prop.shape else worn.sum() / max(prop.sum() * worn.size / prop.size, 1)
        facts.append(f"bare metal on {share:.1%} of the prop")
        if share > 0.04:
            out.append(f"bare metal on {share:.0%} of the prop looks painted on. Fewer or smaller zones, 0.3-2% is plenty")
        elif share < 0.001:
            out.append("the wear cannot be seen. Are the zones on an edge that faces the camera?")
    print("== PICTURE ==")
    for f in facts:
        print("  " + f)
    for o in out or ["ok in numbers. Now look at three details at full size: an edge, a border between two materials, the line on the floor"]:
        print("- " + o)
    return out

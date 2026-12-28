"""Stylized starter materials for Blender: wood, stone, metal, plaster, cloth.

Load it inside Blender, then for example:
    make("wood", "ChestWood", "B5713C", grain="X", size=4)
    make("metal", "ChestGold", "F2B632", size=4)
It creates (or updates) materials it made itself and touches nothing else. Assign them, then run
bake_textures.py: no game engine can read Blender shader nodes.

Every material is a few broad shapes in three related tones, not noise. Treat it as an underpainting:
change colours, scale and contrast until it matches the game, then add what makes the object special.

size = longest side of the object in Blender units. The pattern scales with it.
"""
import colorsys

import bpy

KINDS = ("wood", "stone", "metal", "plaster", "cloth")


def linear(rgb):
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb)


def tones(hex_colour):
    """Shadow, base and light. Shadows drift to blue and get richer, lights drift to yellow."""
    h = hex_colour.lstrip("#")
    hue, sat, val = colorsys.rgb_to_hsv(*(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)))

    def drift(goal, step):
        way = (goal - hue + 0.5) % 1 - 0.5
        return (hue + max(-step, min(step, way))) % 1 if sat > 0.05 else goal

    dark = colorsys.hsv_to_rgb(drift(0.72, 0.035), min(1, sat * 1.12 + 0.03), val * 0.68)
    lite = colorsys.hsv_to_rgb(drift(0.13, 0.03), sat * 0.82, min(1, val * 1.2 + 0.03))
    return linear(dark), linear(colorsys.hsv_to_rgb(hue, sat, val)), linear(lite)


class Nodes:
    def __init__(self, tree):
        self.tree = tree

    def add(self, kind, **settings):
        node = self.tree.nodes.new(kind)
        for key, value in settings.items():
            setattr(node, key, value)
        return node

    def link(self, value, socket):
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, socket)
        elif socket.type == "RGBA":
            socket.default_value = (*value, 1)
        else:
            socket.default_value = value
        return socket

    def math(self, op, a, b=0.0):
        node = self.add("ShaderNodeMath", operation=op)
        self.link(a, node.inputs[0])
        self.link(b, node.inputs[1])
        return node.outputs[0]

    def mix(self, factor, a, b):
        node = self.add("ShaderNodeMix", data_type="RGBA")
        self.link(factor, node.inputs[0])
        self.link(a, node.inputs[6])
        self.link(b, node.inputs[7])
        return node.outputs[2]

    def step(self, value, low, high):
        """Soft threshold: 0 below low, 1 above high. A small gap gives a painted edge."""
        node = self.add("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
        self.link(value, node.inputs["Value"])
        node.inputs["From Min"].default_value, node.inputs["From Max"].default_value = low, high
        return node.outputs["Result"]

    def noise(self, vector, scale, detail=1.0, seed=0.0, warp=0.0):
        node = self.add("ShaderNodeTexNoise", noise_dimensions="4D")
        self.link(vector, node.inputs["Vector"])
        self.link(seed, node.inputs["W"])
        node.inputs["Scale"].default_value = scale
        node.inputs["Detail"].default_value = detail
        node.inputs["Distortion"].default_value = warp
        return node.outputs[0]

    def stretch(self, vector, factors):
        node = self.add("ShaderNodeVectorMath", operation="MULTIPLY")
        self.link(vector, node.inputs[0])
        node.inputs[1].default_value = factors
        return node.outputs[0]


def make(kind, name, hex_colour, grain="X", size=4.0, contrast=1.0):
    """kind: one of KINDS. grain: long direction of wood and brushed metal, X, Y or Z."""
    if kind not in KINDS:
        raise ValueError("kind must be one of " + ", ".join(KINDS))
    mat = bpy.data.materials.get(name)
    if mat and not mat.get("overhaul"):
        raise ValueError(f"A material called {name} already exists. Choose another name.")
    mat = mat or bpy.data.materials.new(name)
    mat["overhaul"] = kind
    if not mat.node_tree:
        mat.use_nodes = True
    mat.node_tree.nodes.clear()
    n = Nodes(mat.node_tree)
    out = n.add("ShaderNodeOutputMaterial")
    shader = n.add("ShaderNodeBsdfPrincipled")
    n.tree.links.new(shader.outputs[0], out.inputs["Surface"])

    dark, base, lite = tones(hex_colour)
    where = n.add("ShaderNodeTexCoord").outputs["Object"]
    # One random number per loose piece, so planks and stones differ. bake_textures.py sets
    # "piece_tone" on the separate pieces of a tile.
    piece = n.math("ADD", n.add("ShaderNodeNewGeometry").outputs["Random Per Island"],
                   n.add("ShaderNodeAttribute", attribute_type="OBJECT", attribute_name="piece_tone").outputs["Fac"])
    seed = n.math("MULTIPLY", n.math("FRACT", piece), 37.0)
    unit = 1.0 / size
    along = {"X": (0.16, 1, 1), "Y": (1, 0.16, 1), "Z": (1, 1, 0.16)}[grain]
    k = contrast
    rough, metal, height = 0.8, 0.0, None

    if kind == "wood":
        lane = n.stretch(where, along)
        flow = n.noise(lane, 7 * unit, 1.5, seed, 0.4)
        colour = n.mix(n.math("MULTIPLY", n.step(flow, 0.50, 0.40), 0.55 * k), base, dark)
        colour = n.mix(n.math("MULTIPLY", n.step(flow, 0.57, 0.63), 0.6 * k), colour, lite)
        line = n.math("ABSOLUTE", n.math("SUBTRACT", n.noise(lane, 11 * unit, 0.0, n.math("ADD", seed, 9.0), 0.6), 0.5))
        groove = n.step(line, 0.022, 0.008)
        colour = n.mix(n.math("MULTIPLY", groove, 0.8 * k), colour, dark)
        rough, height = 0.78, n.math("SUBTRACT", 1.0, groove)
    elif kind == "stone":
        patch = n.noise(where, 3.2 * unit, 1.0, seed, 0.5)
        colour = n.mix(n.math("MULTIPLY", n.step(patch, 0.49, 0.43), 0.45 * k), base, dark)
        colour = n.mix(n.math("MULTIPLY", n.step(patch, 0.56, 0.61), 0.5 * k), colour, lite)
        chip = n.step(n.noise(where, 13 * unit, 0.0, n.math("ADD", seed, 5.0)), 0.70, 0.73)
        colour = n.mix(n.math("MULTIPLY", chip, 0.6 * k), colour, dark)
        rough, height = 0.88, n.math("SUBTRACT", patch, n.math("MULTIPLY", chip, 0.5))
    elif kind == "metal":
        patch = n.noise(n.stretch(where, along), 4 * unit, 1.0, seed, 0.3)
        colour = n.mix(n.math("MULTIPLY", n.step(patch, 0.50, 0.42), 0.35 * k), base, dark)
        colour = n.mix(n.math("MULTIPLY", n.step(patch, 0.58, 0.62), 0.45 * k), colour, lite)
        rough = n.math("ADD", 0.34, n.math("MULTIPLY", n.step(patch, 0.58, 0.42), 0.18))
        metal = 1.0
    elif kind == "plaster":
        patch = n.noise(where, 2.6 * unit, 2.0, seed, 0.8)
        colour = n.mix(n.math("MULTIPLY", n.step(patch, 0.48, 0.40), 0.28 * k), base, dark)
        colour = n.mix(n.math("MULTIPLY", n.step(patch, 0.56, 0.62), 0.35 * k), colour, lite)
        rough, height = 0.92, patch
    else:
        fold = n.noise(where, 2.8 * unit, 0.5, seed, 0.9)
        colour = n.mix(n.math("MULTIPLY", n.step(fold, 0.52, 0.38), 0.5 * k), base, dark)
        colour = n.mix(n.math("MULTIPLY", n.step(fold, 0.56, 0.66), 0.45 * k), colour, lite)
        rough, height = 0.95, fold

    # Each piece a little lighter or darker than its neighbour.
    shade = n.math("ADD", 1.0 - 0.13 * k, n.math("MULTIPLY", n.math("FRACT", n.math("MULTIPLY", piece, 7.31)), 0.26 * k))
    scale = n.add("ShaderNodeVectorMath", operation="SCALE")
    n.link(colour, scale.inputs[0])
    n.link(shade, scale.inputs["Scale"])
    n.link(scale.outputs[0], shader.inputs["Base Color"])
    n.link(rough, shader.inputs["Roughness"])
    n.link(metal, shader.inputs["Metallic"])
    if height is not None:
        bump = n.add("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.35
        bump.inputs["Distance"].default_value = 0.01 * size
        n.link(height, bump.inputs["Height"])
        n.link(bump.outputs[0], shader.inputs["Normal"])
    mat.diffuse_color = (*base, 1)
    return mat

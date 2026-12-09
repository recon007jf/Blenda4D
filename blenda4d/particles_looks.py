# SPDX-License-Identifier: GPL-3.0-or-later
"""Render looks of a Particle Group beyond its spheres and its smoke: every particle as a flat card the camera always
sees (Sprites: pictures; Shapes: a soft dot, ring, star, spark or square drawn by the material), a streak stretched
along its flight (Streaks: a hot core inside a glow, as tracer rounds, sparks or rain), or all of them melted into one
surface (Blobs).

Cards and streaks are instances of one small square, so a million of them cost little memory; each carries its
particle's data (Color, which picture, its age) for the material to read. They are built for renders, and for the
viewport only when Show in Viewport is on (the viewport otherwise draws the particles as its Draw mode says).

Several pictures go into one sheet (an atlas): each particle shows one square of it, picked at random or in turn over
its life (a flipbook), so a sequence of frames plays per particle without Blender's one-frame-for-all image player."""
import math
import os

import bpy

CARDS = ("SPRITES", "SHAPES")
LOOKS = CARDS + ("STREAKS", "BLOBS")
MAX_SPRITES = 64


# --- the picture sheet -------------------------------------------------------------------------------------------

def grid_of(n):
    cols = max(1, math.ceil(math.sqrt(max(n, 1))))
    rows = max(1, math.ceil(max(n, 1) / cols))
    return cols, rows


def build_atlas(group):
    """One image holding every picked picture in a grid of equal squares (each fitted inside its square, keeping its
    shape, on clear). Returns the image, or None with no pictures. Kept inside the scene file (packed)."""
    import numpy as np
    pics = [s.image for s in group.b4d_pg_sprites if s.image is not None][:MAX_SPRITES]
    name = f"Blenda Sprites [{group.name}]"
    old = bpy.data.images.get(name)
    if not pics:
        group["b4d_sprite_grid"] = (1, 1, 0)
        return None
    cols, rows = grid_of(len(pics))
    big = max(max(p.size[0], p.size[1]) for p in pics) or 256
    cell = int(min(big, 1024 if cols == 1 else 512 if cols <= 4 else 256))
    W, H = cols * cell, rows * cell
    sheet = np.zeros((H, W, 4), np.float32)
    for i, p in enumerate(pics):
        w, h = p.size
        if not w or not h:
            continue
        s = cell / max(w, h)
        tw, th = max(1, int(round(w * s))), max(1, int(round(h * s)))
        tmp = p.copy()
        try:
            tmp.scale(tw, th)
            px = np.empty(tw * th * 4, np.float32)
            tmp.pixels.foreach_get(px)
        finally:
            bpy.data.images.remove(tmp)
        px = px.reshape(th, tw, 4)
        c, r = i % cols, rows - 1 - i // cols                   # the first picture top left (image rows start at the bottom)
        x0, y0 = c * cell + (cell - tw) // 2, r * cell + (cell - th) // 2
        sheet[y0:y0 + th, x0:x0 + tw] = px
    if old is not None and tuple(old.size) != (W, H):
        bpy.data.images.remove(old)
        old = None
    img = old or bpy.data.images.new(name, W, H, alpha=True)
    img.alpha_mode = "STRAIGHT"
    img.pixels.foreach_set(sheet.ravel())
    img.update()
    img.pack()
    img["b4d_owner"] = group.name
    group["b4d_sprite_grid"] = (cols, rows, len(pics))
    return img


def sheet_of(group):
    return bpy.data.images.get(f"Blenda Sprites [{group.name}]")


# --- the nodes -----------------------------------------------------------------------------------------------------

def _card(b, origin_x=0.0):
    """A square 1 across lying in XY, facing +Z, with its UV map (u along X, v along Y). origin_x shifts it along X."""
    g = b.new("GeometryNodeMeshGrid")
    g.inputs["Size X"].default_value = g.inputs["Size Y"].default_value = 1.0
    g.inputs["Vertices X"].default_value = g.inputs["Vertices Y"].default_value = 2
    st = b.new("GeometryNodeStoreNamedAttribute", data_type="FLOAT2", domain="CORNER")
    b.l.new(g.outputs["Mesh"], st.inputs["Geometry"]); st.inputs["Name"].default_value = "UVMap"
    b.l.new(g.outputs["UV Map"], st.inputs["Value"])
    geo = st.outputs[0]
    if origin_x:
        tr = b.new("GeometryNodeTransform"); b.l.new(geo, tr.inputs["Geometry"])
        tr.inputs["Translation"].default_value = (origin_x, 0.0, 0.0)
        geo = tr.outputs[0]
    return geo


def _to_camera(b):
    """From each particle to the scene's camera (in the group's own space)."""
    cam = b.new("GeometryNodeInputActiveCamera")
    oi = b.new("GeometryNodeObjectInfo"); oi.transform_space = "RELATIVE"
    b.l.new(cam.outputs[0], oi.inputs["Object"])
    return b.vmath("SUBTRACT", oi.outputs["Location"], b.new("GeometryNodeInputPosition").outputs[0])


def _rand(b, seed):
    r = b.new("FunctionNodeRandomValue", data_type="FLOAT")
    b.put(r.inputs["ID"], b.attr("id", "INT")); r.inputs["Seed"].default_value = seed
    return r.outputs["Value"]


def _life(b):
    """How far through its life each particle is, 0 to 1 (0 for a particle that lives forever)."""
    life = b.attr("lifetime", "FLOAT")
    return b.math("MULTIPLY", b.math("MINIMUM", b.math("DIVIDE", b.attr("age", "FLOAT"), b.math("MAXIMUM", life, 1e-6)), 0.9999),
                  b.math("GREATER_THAN", life, 0.0))


def _cell(b, group_ob):
    """Which picture of the sheet each particle shows: at random (by its id), over its life, or looping at a rate."""
    n = max(1, int(group_ob.get("b4d_sprite_grid", (1, 1, 1))[2]))
    how = group_ob.b4d_pg_sprite_order
    if how == "RANDOM":
        v = b.math("FLOOR", b.math("MULTIPLY", _rand(b, 7), n - 0.001))
    elif how == "LIFE":
        v = b.math("FLOOR", b.math("MULTIPLY", _life(b), n))
    else:
        f = b.math("FLOOR", b.math("MULTIPLY", b.attr("age", "FLOAT"), b.driven(group_ob, "b4d_pg_sprite_fps")))
        v = b.math("FLOORED_MODULO", b.math("ADD", f, b.math("FLOOR", b.math("MULTIPLY", _rand(b, 9), n))), n)
    return v


def cards(b, group_ob, pts):
    """Sprites and Shapes: a square on each particle, turned to face the camera, as wide as the particle times Size,
    turned about its middle by a random angle and Spin."""
    size = b.math("MULTIPLY", b.math("MULTIPLY", b.attr("radius", "FLOAT"), 2.0), b.driven(group_ob, "b4d_pg_size", "var / 100"))
    al = b.new("FunctionNodeAlignRotationToVector", axis="Z")
    b.put(al.inputs["Vector"], _to_camera(b))
    turn = b.math("ADD", b.math("MULTIPLY", _rand(b, 3), b.driven(group_ob, "b4d_pg_turn", "6.2832 * var / 100")),
                  b.math("MULTIPLY", b.math("MULTIPLY", b.attr("age", "FLOAT"), b.driven(group_ob, "b4d_pg_spin", "var * 0.017453")),
                         b.math("SUBTRACT", b.math("MULTIPLY", b.math("GREATER_THAN", _rand(b, 5), 0.5), 2.0), 1.0)))
    aa = b.new("FunctionNodeAxisAngleToRotation")
    aa.inputs["Axis"].default_value = (0.0, 0.0, 1.0)
    b.put(aa.inputs["Angle"], turn)
    rr = b.new("FunctionNodeRotateRotation", rotation_space="LOCAL")
    b.l.new(al.outputs[0], rr.inputs["Rotation"]); b.l.new(aa.outputs[0], rr.inputs["Rotate By"])
    data = b.store(pts, "b4d_cell", "FLOAT", _cell(b, group_ob)) if group_ob.b4d_pg_render == "SPRITES" else pts
    data = b.store(data, "b4d_life", "FLOAT", _life(b))
    return _instance(b, group_ob, data, _card(b), rr.outputs[0], size)


def streaks(b, group_ob, pts):
    """Streaks: a band from each particle back along its flight, as long as Length frames of travel (and at least as
    long as it is wide), as wide as the particle times Size, its flat side turned to the camera."""
    vel = b.attr("velocity", "FLOAT_VECTOR")
    ln = b.new("ShaderNodeVectorMath", operation="LENGTH"); b.put(ln.inputs[0], vel)
    width = b.math("MULTIPLY", b.math("MULTIPLY", b.attr("radius", "FLOAT"), 2.0), b.driven(group_ob, "b4d_pg_size", "var / 100"))
    travel = b.math("MULTIPLY", ln.outputs["Value"], b.driven(group_ob, "b4d_pg_length", "var / fps", extra=(b.fps(),)))
    length = b.math("MAXIMUM", travel, width)
    a1 = b.new("FunctionNodeAlignRotationToVector", axis="X"); b.put(a1.inputs["Vector"], vel)
    a2 = b.new("FunctionNodeAlignRotationToVector", axis="Z", pivot_axis="X")
    b.l.new(a1.outputs[0], a2.inputs["Rotation"]); b.put(a2.inputs["Vector"], _to_camera(b))
    sc = b.new("ShaderNodeCombineXYZ")
    b.put(sc.inputs[0], length); b.put(sc.inputs[1], width); sc.inputs[2].default_value = 1.0
    data = b.store(pts, "b4d_life", "FLOAT", _life(b))
    return _instance(b, group_ob, data, _card(b, -0.5), a2.outputs[0], sc.outputs[0])


def _instance(b, group_ob, pts, card, rotation, scale):
    from .particles_nodes import material
    sm = b.new("GeometryNodeSetMaterial"); b.l.new(card, sm.inputs["Geometry"])
    sm.inputs["Material"].default_value = material(group_ob)
    iop = b.new("GeometryNodeInstanceOnPoints")
    b.l.new(pts, iop.inputs["Points"]); b.l.new(sm.outputs[0], iop.inputs["Instance"])
    b.put(iop.inputs["Rotation"], rotation); b.put(iop.inputs["Scale"], scale)
    return iop.outputs[0]


def blobs(b, group_ob, pts):
    """Blobs: the particles melt into one surface (each a ball of its radius times Size; close ones flow together),
    coloured by the nearest particle. Detail is the size of its grid, in cm."""
    p2v = b.new("GeometryNodePointsToVolume")
    b.l.new(pts, p2v.inputs["Points"])
    p2v.inputs["Resolution Mode"].default_value = "Size"
    b.put(p2v.inputs["Voxel Size"], b.driven(group_ob, "b4d_pg_voxel", "max(var * 0.01, 0.0005)"))
    b.put(p2v.inputs["Radius"], b.math("MULTIPLY", b.attr("radius", "FLOAT"), b.driven(group_ob, "b4d_pg_size", "var / 100")))
    v2m = b.new("GeometryNodeVolumeToMesh")
    b.l.new(p2v.outputs[0], v2m.inputs["Volume"])
    v2m.inputs["Threshold"].default_value = 0.3
    near = b.new("GeometryNodeSampleNearest", domain="POINT")
    b.l.new(pts, near.inputs["Geometry"]); b.put(near.inputs["Sample Position"], b.new("GeometryNodeInputPosition").outputs[0])
    si = b.new("GeometryNodeSampleIndex", data_type="FLOAT_COLOR", domain="POINT")
    b.l.new(pts, si.inputs["Geometry"]); b.put(si.inputs["Value"], b.attr("Color", "FLOAT_COLOR"))
    b.l.new(near.outputs["Index"], si.inputs["Index"])
    st = b.new("GeometryNodeStoreNamedAttribute", data_type="FLOAT_COLOR", domain="POINT")
    b.l.new(v2m.outputs[0], st.inputs["Geometry"]); st.inputs["Name"].default_value = "Color"
    b.l.new(si.outputs[0], st.inputs["Value"])
    sv = b.new("GeometryNodeSampleIndex", data_type="FLOAT_VECTOR", domain="POINT")   # and moving with it, so motion
    b.l.new(pts, sv.inputs["Geometry"]); b.put(sv.inputs["Value"], b.attr("velocity", "FLOAT_VECTOR"))  # blur streaks it
    b.l.new(near.outputs["Index"], sv.inputs["Index"])
    stv = b.new("GeometryNodeStoreNamedAttribute", data_type="FLOAT_VECTOR", domain="POINT")
    b.l.new(st.outputs[0], stv.inputs["Geometry"]); stv.inputs["Name"].default_value = "velocity"
    b.l.new(sv.outputs[0], stv.inputs["Value"])
    sm = b.new("GeometryNodeShadeSmooth") if hasattr(bpy.types, "GeometryNodeShadeSmooth") else b.new("GeometryNodeSetShadeSmooth")
    b.l.new(stv.outputs[0], sm.inputs[0])
    return sm.outputs[0]


def look(b, group_ob, pts, shown):
    """The group's render look: built for renders (and the viewport if Show in Viewport is on); the viewport otherwise
    keeps `shown`. A Switch evaluates only the side it picks, so a viewport without it costs nothing."""
    mode = group_ob.b4d_pg_render
    made = cards(b, group_ob, pts) if mode in CARDS else streaks(b, group_ob, pts) if mode == "STREAKS" \
        else blobs(b, group_ob, pts)
    isv = b.new("GeometryNodeIsViewport").outputs[0]
    want = b.math("MAXIMUM", b.math("MAXIMUM", b.math("SUBTRACT", 1.0, isv), b.driven(group_ob, "b4d_pg_vol_view")),
                  b.driven(b.scene, "b4d_rendered_view"))       # a viewport showing the render (Rendered shading)
    sw = b.new("GeometryNodeSwitch", input_type="GEOMETRY")
    b.put(sw.inputs["Switch"], b.math("GREATER_THAN", want, 0.5))
    b.l.new(shown, sw.inputs["False"]); b.l.new(made, sw.inputs["True"])
    return sw.outputs[0]


# --- the material ----------------------------------------------------------------------------------------------------

def _inst(nt, name, kind="INSTANCER"):
    a = nt.nodes.new("ShaderNodeAttribute"); a.attribute_name = name; a.attribute_type = kind
    return a


def _uv(nt):
    a = nt.nodes.new("ShaderNodeAttribute"); a.attribute_name = "UVMap"
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(a.outputs["Vector"], sep.inputs[0])
    return sep.outputs[0], sep.outputs[1]


def _color_driven(nt, owner, path):
    rgb = nt.nodes.new("ShaderNodeRGB")
    for i in range(3):
        d = rgb.outputs[0].driver_add("default_value", i).driver
        d.type = "AVERAGE"
        v = d.variables.new(); v.type = "SINGLE_PROP"
        v.targets[0].id = owner; v.targets[0].data_path = f"{path}[{i}]"
    return rgb.outputs[0]


def _finish(nt, out, color, alpha, group_ob, mdriven, mmath, glow_extra=None):
    """Shade a look: Lit (takes the scene's light), Unlit (its colour as it is) or Glow (gives off light)."""
    how = group_ob.b4d_pg_shading if glow_extra is None else "GLOW"     # (streaks always give off light)
    if how == "LIT":
        surf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(color, surf.inputs["Base Color"])
    else:
        surf = nt.nodes.new("ShaderNodeEmission")
        nt.links.new(color, surf.inputs["Color"])
        if how == "GLOW":
            nt.links.new(glow_extra if glow_extra is not None else mdriven(nt, group_ob, "b4d_pg_glow"), surf.inputs["Strength"])
    clear = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(alpha, mix.inputs["Fac"])
    nt.links.new(clear.outputs[0], mix.inputs[1]); nt.links.new(surf.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])


def material_nodes(nt, out, group_ob, mdriven, mmath):
    """Build the look's material into nt (already cleared, with its Output node)."""
    mode = group_ob.b4d_pg_render
    pc = _inst(nt, "Color")
    fade = mmath(nt, "SUBTRACT", 1.0, _inst(nt, "transparency").outputs["Fac"])     # a Data Mapper on Opacity
    opacity = mmath(nt, "MULTIPLY", fade, mdriven(nt, group_ob, "b4d_pg_opacity", "var / 100"))
    if mode == "BLOBS":
        a = nt.nodes.new("ShaderNodeAttribute"); a.attribute_name = "Color"
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(a.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.25
        if group_ob.b4d_pg_clear:                     # water: light passes through and bends
            bsdf.inputs["Roughness"].default_value = 0.02
            bsdf.inputs["Transmission Weight"].default_value = 1.0
            bsdf.inputs["IOR"].default_value = 1.33
        nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
        return
    u, v = _uv(nt)
    if mode == "SPRITES":
        cols, rows, _n = group_ob.get("b4d_sprite_grid", (1, 1, 0))
        cell = _inst(nt, "b4d_cell").outputs["Fac"]
        col = mmath(nt, "FLOORED_MODULO", cell, float(cols))
        row = mmath(nt, "FLOOR", mmath(nt, "DIVIDE", cell, float(cols)))
        uu = mmath(nt, "DIVIDE", mmath(nt, "ADD", u, col), float(cols))
        vv = mmath(nt, "DIVIDE", mmath(nt, "ADD", v, mmath(nt, "SUBTRACT", float(rows - 1), row)), float(rows))
        cmb = nt.nodes.new("ShaderNodeCombineXYZ")
        nt.links.new(uu, cmb.inputs[0]); nt.links.new(vv, cmb.inputs[1])
        tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = sheet_of(group_ob)
        tex.extension = "CLIP"
        nt.links.new(cmb.outputs[0], tex.inputs["Vector"])
        color = tex.outputs["Color"]
        if group_ob.b4d_pg_tint:
            mul = nt.nodes.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"
            mul.inputs["Factor"].default_value = 1.0
            nt.links.new(color, mul.inputs["A"]); nt.links.new(pc.outputs["Color"], mul.inputs["B"])
            color = mul.outputs["Result"]
        alpha = mmath(nt, "MULTIPLY", tex.outputs["Alpha"], opacity)
        _finish(nt, out, color, alpha, group_ob, mdriven, mmath)
        return
    # x, y from -1 to 1 across the card; d: 0 in the middle, 1 at the edge's middle
    x = mmath(nt, "MULTIPLY_ADD", u, 2.0); x.node.inputs[2].default_value = -1.0
    y = mmath(nt, "MULTIPLY_ADD", v, 2.0); y.node.inputs[2].default_value = -1.0
    if mode == "STREAKS":
        across = mmath(nt, "SUBTRACT", 1.0, mmath(nt, "ABSOLUTE", y))                   # 1 on the centre line, 0 at the sides
        soft = mdriven(nt, group_ob, "b4d_pg_falloff")
        # along it: full at the head (a short round end), fading away toward the tail
        head = mmath(nt, "MINIMUM", mmath(nt, "MULTIPLY", mmath(nt, "SUBTRACT", 1.0, u), 14.0), 1.0)
        tail = mmath(nt, "POWER", u, 1.2)
        along = mmath(nt, "MULTIPLY", head, tail)
        core = mmath(nt, "MULTIPLY", mmath(nt, "POWER", across, mmath(nt, "MULTIPLY", soft, 5.0)), along)
        glow = mmath(nt, "MULTIPLY", mmath(nt, "MULTIPLY", mmath(nt, "POWER", across, soft), along), 0.7)
        cc = _color_driven(nt, group_ob, "b4d_pg_core")
        gc = _color_driven(nt, group_ob, "b4d_pg_glow_color")
        mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"
        nt.links.new(mmath(nt, "MINIMUM", mmath(nt, "MULTIPLY", core, 2.0), 1.0), mix.inputs["Factor"])
        nt.links.new(gc, mix.inputs["A"]); nt.links.new(cc, mix.inputs["B"])
        alpha = mmath(nt, "MULTIPLY", mmath(nt, "MINIMUM", mmath(nt, "ADD", core, glow), 1.0), opacity)
        strength = mmath(nt, "MULTIPLY", mdriven(nt, group_ob, "b4d_pg_glow"), mmath(nt, "ADD", 0.5, mmath(nt, "MULTIPLY", core, 4.0)))
        _finish(nt, out, mix.outputs["Result"], alpha, group_ob, mdriven, mmath, glow_extra=strength)
        return
    d = nt.nodes.new("ShaderNodeVectorMath"); d.operation = "LENGTH"
    cmb = nt.nodes.new("ShaderNodeCombineXYZ"); nt.links.new(x, cmb.inputs[0]); nt.links.new(y, cmb.inputs[1])
    nt.links.new(cmb.outputs[0], d.inputs[0])
    dist = d.outputs["Value"]
    inside = mmath(nt, "MAXIMUM", mmath(nt, "SUBTRACT", 1.0, dist), 0.0)
    soft = mdriven(nt, group_ob, "b4d_pg_falloff")
    shape = group_ob.b4d_pg_shape
    if shape == "DOT":
        a = mmath(nt, "POWER", inside, soft)
    elif shape == "RING":
        band = mmath(nt, "MAXIMUM", mmath(nt, "SUBTRACT", 1.0, mmath(nt, "DIVIDE", mmath(nt, "ABSOLUTE",
                     mmath(nt, "SUBTRACT", dist, 0.72)), 0.25)), 0.0)
        a = mmath(nt, "POWER", band, soft)
    elif shape == "STAR":
        arms = mmath(nt, "MAXIMUM", mmath(nt, "SUBTRACT", 1.0, mmath(nt, "MULTIPLY",
                     mmath(nt, "SQRT", mmath(nt, "ABSOLUTE", mmath(nt, "MULTIPLY", x, y))), 3.0)), 0.0)
        a = mmath(nt, "MULTIPLY", mmath(nt, "POWER", arms, soft), mmath(nt, "POWER", inside, 0.5))
    elif shape == "SPARK":
        a = mmath(nt, "MINIMUM", mmath(nt, "ADD", mmath(nt, "POWER", inside, mmath(nt, "MULTIPLY", soft, 3.0)),
                                       mmath(nt, "MULTIPLY", mmath(nt, "POWER", inside, soft), 0.35)), 1.0)
    else:                                                                                # SQUARE
        edge = mmath(nt, "SUBTRACT", 1.0, mmath(nt, "MAXIMUM", mmath(nt, "ABSOLUTE", x), mmath(nt, "ABSOLUTE", y)))
        a = mmath(nt, "MINIMUM", mmath(nt, "MULTIPLY", edge, mmath(nt, "DIVIDE", 8.0, soft)), 1.0)
    _finish(nt, out, pc.outputs["Color"], mmath(nt, "MULTIPLY", a, opacity), group_ob, mdriven, mmath)

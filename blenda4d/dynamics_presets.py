# SPDX-License-Identifier: GPL-3.0-or-later
"""Dynamics presets, from the Simulate menu: a ready-made scene to play.

- Falling Stack: a tower of boxes on a floor, knocked over by a ball thrown at it.
- Pillow Drop: a soft cushion (a Soft Body that is also a balloon) puffing up a little as it drops onto a floor.
- Cloth over Sphere: a square of cloth that falls onto a ball and drapes over it.

Each one is a Null (named after the preset) at the 3D cursor with its parts under it, every part carrying the tag
that makes it move, so each part's page has all its settings. A scene with no Gravity object gets one."""
import math

import bmesh
import bpy
from mathutils import Vector

from . import kinds

PRESETS = {
    "dyn_stack": ("Falling Stack", "MOD_EXPLODE", "A tower of boxes knocked over by a thrown ball"),
    "dyn_pillow": ("Pillow Drop", "MOD_SOFT", "A soft, puffed-up cushion dropped onto the floor"),
    "dyn_cloth": ("Cloth over Sphere", "MOD_CLOTH", "A square of cloth that drapes over a ball"),
}


def _mesh(name, build):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    build(bm)
    bm.to_mesh(me)
    bm.free()
    return me


def _part(context, root, name, me, location, scale=(1.0, 1.0, 1.0), rotation=(0.0, 0.0, 0.0)):
    from .primitives import tidy_name
    ob = bpy.data.objects.new(name, me)
    context.collection.objects.link(ob)
    tidy_name(ob)
    ob.parent = root
    ob.location = location
    ob.scale = scale
    ob.rotation_euler = rotation
    return ob


def _box(bm, size=1.0, cuts=0):
    bmesh.ops.create_cube(bm, size=size)
    if cuts:
        bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=cuts, use_grid_fill=True)


def _floor(context, root, size=12.0):
    me = _mesh("Floor", lambda bm: bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=size / 2))
    return _part(context, root, "Floor", me, (0.0, 0.0, 0.0))


def _tag(context, ob, key, **settings):
    from . import dynamics, om_menu
    om_menu.add(context, ob, key)
    dynamics._busy[0] = True
    try:
        for k, v in settings.items():
            setattr(ob.b4d_body, k, v)
    finally:
        dynamics._busy[0] = False
    dynamics.sync(ob, context.scene)


def _stack(context, root):
    floor = _floor(context, root)
    context.view_layer.update()
    _tag(context, floor, "COLLIDER")
    s = 0.5
    for level in range(6):
        for i in range(2):
            for j in range(2):
                me = _mesh("Box", lambda bm: _box(bm, s))
                ob = _part(context, root, "Box", me, ((i - 0.5) * s * 1.02, (j - 0.5) * s * 1.02, s / 2 + level * s * 1.001))
                context.view_layer.update()
                _tag(context, ob, "RIGID", friction=0.6, bounce=0.1)
    me = _mesh("Ball", lambda bm: bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=0.35))
    for f in me.polygons:
        f.use_smooth = True
    ball = _part(context, root, "Ball", me, (-4.0, 0.0, 1.2))
    context.view_layer.update()
    _tag(context, ball, "RIGID", shape="SPHERE", mass_use="DENSITY", density=8.0, use_velocity=True,
         direction=(9.0, 0.0, 2.0), speed=Vector((9.0, 0.0, 2.0)).length)
    context.scene.b4d_dyn_noise = 20.0


def _pillow(context, root):
    floor = _floor(context, root)
    context.view_layer.update()
    _tag(context, floor, "COLLIDER", k_friction=0.6, k_thickness=0.05)
    me = _mesh("Pillow", lambda bm: _box(bm, 1.0, cuts=7))
    for f in me.polygons:
        f.use_smooth = True
    ob = _part(context, root, "Pillow", me, (0.0, 0.0, 1.6), scale=(1.2, 0.8, 0.3),
               rotation=(math.radians(12), math.radians(-8), math.radians(20)))
    context.view_layer.update()
    _tag(context, ob, "SOFT", balloon=True, overpressure=1.3, expansion=10, softness=100.0, c_friction=0.6)


def _cloth(context, root):
    floor = _floor(context, root)
    me = _mesh("Ball", lambda bm: bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=0.8))
    for f in me.polygons:
        f.use_smooth = True
    ball = _part(context, root, "Ball", me, (0.0, 0.0, 0.8))
    me = _mesh("Cloth", lambda bm: bmesh.ops.create_grid(bm, x_segments=40, y_segments=40, size=1.5))
    for f in me.polygons:
        f.use_smooth = True
    cloth = _part(context, root, "Cloth", me, (0.0, 0.0, 2.2))
    context.view_layer.update()
    _tag(context, floor, "COLLIDER", k_friction=0.5)
    _tag(context, ball, "COLLIDER", k_friction=0.5)
    _tag(context, cloth, "CLOTH", bendiness=20.0, c_friction=0.5)


BUILDERS = {"dyn_stack": _stack, "dyn_pillow": _pillow, "dyn_cloth": _cloth}


def build(context, pid):
    """Make preset pid at the 3D cursor; returns its Null."""
    from . import dynamics
    from .primitives import tidy_name
    sc = context.scene
    root = bpy.data.objects.new(PRESETS[pid][0], None)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = 0.5
    context.collection.objects.link(root)
    tidy_name(root)
    root.location = sc.cursor.location
    context.view_layer.update()
    BUILDERS[pid](context, root)
    dynamics.ensure_gravity(context)
    dynamics._restart(sc)
    sc.frame_set(sc.frame_start)
    return root


def register():
    for pid, (label, icon, what) in PRESETS.items():
        kinds.add(pid, label, icon, create=(lambda pid: lambda context: build(context, pid))(pid), describe=what)
        kinds.menu_item("Simulate", label, pid)


def unregister():
    for pid in PRESETS:
        kinds.KINDS.pop(pid, None)
    for label, kind, _icon in list(kinds.menu_items("Simulate")):
        if kind in PRESETS:
            kinds._MENU["Simulate"].remove((label, kind, _icon))

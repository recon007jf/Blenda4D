# SPDX-License-Identifier: GPL-3.0-or-later
"""Jet Engine: a military afterburning turbofan with a rigged thrust-vectoring nozzle and a Jet Fire in it, from the
Asset Browser's Presets tab (Presets > Jet Fire > Jet Engine).

All of it is plain Blender data, so the file plays the same with no add-on:
  rig.py    the armature. One circle behind the nozzle is the controller: move it sideways and the nozzle aims at it
            (pitch and yaw, every flap, seal, outer flap and actuator following on bone constraints); scale it and the
            nozzle opens or closes, its flaps staying straight
  parts.py  the nozzle's parts, each a mesh parented to its bone
  body.py   the engine ahead of it: casings, intake, guide vanes, the fan (spins with Throttle), pipes, harness, boxes
  flame.py  an Afterburner hung on the nozzle's aim bone, so the flame vectors with the nozzle; its width follows the
            nozzle's opening and its Throttle the engine's
The rig object carries the engine's Throttle (0 off, 1 full afterburner; keyframe it). Every driver is a plain
expression that needs no Python."""
import math

import bpy

from . import rig as _rig, parts as _parts, body as _body, flame as _flame

KIND = "jet_engine"
LABEL = "Jet Engine"
ICON = "FORCE_WIND"
LIFT = 1.1                     # the engine's axis above the drop point, so it sits on the floor
OPEN_MIN = 0.5                 # the nozzle's scale when closed; fully open is one more


def _layer(lc, coll):
    if lc.collection == coll:
        return lc
    for c in lc.children:
        f = _layer(c, coll)
        if f is not None:
            return f
    return None


def _control(rig, coll):
    """The nozzle's control: an Empty drawn as a circle behind the nozzle, an object you click and move or scale with
    the gizmo. The rig's Controller bone copies it: move it sideways to aim the nozzle (along the engine it is locked,
    and it reaches as far as the nozzle can aim); scale it to open or close the nozzle (half size closed, one and a
    half fully open). The engine's Nozzle Opening (0 closed, 0.5 rest, 1 open; the page's slider) opens it too: it
    drives the bone's own scale, which the circle's multiplies, so either can be used and keyframed on its own, both
    plain stored values (the rig's limits keep the two together between closed and fully open)."""
    e = bpy.data.objects.new("Nozzle Control", None)
    coll.objects.link(e)
    e.empty_display_type = "CIRCLE"
    e.empty_display_size = 0.6
    e.show_in_front = True
    e.parent = rig
    e.location = (_rig.CTRL_X, 0.0, 0.0)
    e.rotation_euler = (0.0, math.pi / 2, 0.0)        # the circle round the engine's axis
    e.lock_location[0] = True                         # along the engine: fixed
    e.lock_rotation = (True, True, True)
    e["b4d_type"] = KIND
    e["b4d_jet_control"] = True
    ll = e.constraints.new("LIMIT_LOCATION")
    ll.owner_space = "LOCAL"
    for ax in "yz":
        setattr(ll, f"use_min_{ax}", True)
        setattr(ll, f"use_max_{ax}", True)
        setattr(ll, f"min_{ax}", -_rig.CTRL_RANGE)
        setattr(ll, f"max_{ax}", _rig.CTRL_RANGE)
    ll.use_transform_limit = True
    ls = e.constraints.new("LIMIT_SCALE")             # closed at half size, fully open at one and a half
    for ax in "xyz":
        setattr(ls, f"use_min_{ax}", True)
        setattr(ls, f"use_max_{ax}", True)
        setattr(ls, f"min_{ax}", OPEN_MIN)
        setattr(ls, f"max_{ax}", OPEN_MIN + 1.0)
    ls.use_transform_limit = True
    pb = rig.pose.bones["Controller"]
    rig["Nozzle Opening"] = 0.5
    rig.id_properties_ui("Nozzle Opening").update(min=0.0, max=1.0, soft_min=0.0, soft_max=1.0, subtype="FACTOR",
                                                  description="How open the nozzle is: 0 closed, 0.5 rest, 1 fully open")
    for i in range(3):
        d = pb.driver_add("scale", i).driver
        d.type = "SCRIPTED"
        v = d.variables.new()
        v.name = "o"
        v.targets[0].id, v.targets[0].data_path = rig, '["Nozzle Opening"]'
        d.expression = f"{OPEN_MIN} + o"
    cl = pb.constraints.new("COPY_LOCATION")
    cl.target = e
    cs = pb.constraints.new("COPY_SCALE")             # the circle's size times the Nozzle Opening's
    cs.target = e
    cs.use_offset = True
    cs.owner_space = cs.target_space = "LOCAL"
    n = len(pb.constraints)
    pb.constraints.move(n - 2, 0)                     # copy first; the bone's own limits apply after
    pb.constraints.move(n - 1, 1)
    return e


def _dress(rig, coll):
    """The bones stay out of the way (the Nozzle Control is what you move); the control drawn as a circle."""
    arm = rig.data
    hide = arm.collections.new("Mechanism")
    for b in arm.bones:
        hide.assign(b)
    hide.is_visible = False
    ctl = _control(rig, coll)
    keep = {rig, ctl, flame_of(rig)}
    for o in coll.all_objects:                        # the parts stay out of the Objects list (they ride on the rig)
        if o not in keep:
            o["b4d_internal"] = True
    return ctl


def control_of(ob):
    """The engine's Nozzle Control, from its rig or from the control itself."""
    if ob is None:
        return None
    if ob.get("b4d_jet_control"):
        return ob
    return next((c for c in ob.children if c.get("b4d_jet_control")), None)


def rig_of(ob):
    if ob is not None and ob.get("b4d_jet_control"):
        return ob.parent
    return ob


def _view3d(context):
    """A 3D Viewport to build in (the rig's bones are made in Edit Mode, which needs one; a drop runs in the Asset
    Browser's area)."""
    win = context.window
    for a in (win.screen.areas if win is not None else ()):
        if a.type == "VIEW_3D":
            r = next((r for r in a.regions if r.type == "WINDOW"), None)
            if r is not None:
                return {"window": win, "area": a, "region": r}
    return {}


def make(context, location=None):
    """A jet engine with its Afterburner at location (else the 3D cursor), its axis along X; returns the rig."""
    if context.area is not None and context.area.type != "VIEW_3D":
        over = _view3d(context)
        if over:
            with context.temp_override(**over):
                return make(bpy.context, location)
    if context.object is not None and context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    vl = context.view_layer
    host = vl.active_layer_collection.collection
    coll = bpy.data.collections.new(LABEL)
    coll["b4d_auto"] = True                 # Blenda's own: never listed in the Object Manager (nothing_hidden.AUTO_COLL)
    host.children.link(coll)
    keep = vl.active_layer_collection
    vl.active_layer_collection = _layer(vl.layer_collection, coll)
    try:
        rig = _rig.build(context, LABEL)
        rig["b4d_type"] = KIND
        _parts.parts(context, rig)
        _body.build(context, rig)
        _flame.hook(context, rig)
        _dress(rig, coll)
    except Exception:
        import traceback
        traceback.print_exc()
        if bpy.context.object is not None and bpy.context.object.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        for ob in list(coll.all_objects):             # leave nothing half built
            bpy.data.objects.remove(ob)
        for c in list(coll.children_recursive):
            bpy.data.collections.remove(c)
        bpy.data.collections.remove(coll)
        raise
    finally:
        if coll.name in bpy.data.collections:
            vl.active_layer_collection = keep
    where = location if location is not None else context.scene.cursor.location
    rig.location = (where[0], where[1], where[2] + LIFT)
    cy = getattr(context.scene, "cycles", None)
    if cy is not None and cy.transparent_max_bounces < 32:
        cy.transparent_max_bounces = 32
    vl.update()
    return rig


def flame_of(rig):
    from .. import jet_fire_presets as jf
    return next((o for o in rig.children if o.get("b4d_type") == jf.KIND), None)


def page(col, ob):
    c = col.column()
    rig = rig_of(ob)
    if rig is None:
        c.label(text="This control's engine was deleted", icon="ERROR")
        return
    if "Throttle" in rig.keys():
        c.prop(rig, '["Throttle"]', text="Throttle")
    ctl = control_of(rig)
    if ctl is None:
        c.label(text="This engine's Nozzle Control was deleted", icon="ERROR")
        return
    c.separator()
    c.prop(ctl, "location", index=1, text="Aim Sideways")
    c.prop(ctl, "location", index=2, text="Aim Up")
    if "Nozzle Opening" in rig.keys():
        c.prop(rig, '["Nozzle Opening"]', text="Nozzle Opening", slider=True)
    c.separator()
    fl = flame_of(rig)
    r = c.row()
    r.enabled = False
    r.label(text=f"Flame: {fl.name} (select it for its page)" if fl else "Flame: it was deleted",
            icon="INFO" if fl else "ERROR")
    r = c.row()
    r.enabled = False
    r.label(text="Circle behind the nozzle: move to aim, scale to open", icon="INFO")


def register():
    from .. import kinds
    kinds.add(KIND, LABEL, ICON, tabs=[("ENGINE", LABEL)], pages={"ENGINE": page}, titles={"ENGINE": LABEL},
              describe="A jet engine with a thrust-vectoring nozzle: aim and open it with the circle behind it")


def unregister():
    from .. import kinds
    kinds.KINDS.pop(KIND, None)

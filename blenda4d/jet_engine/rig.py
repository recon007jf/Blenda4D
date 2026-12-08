# SPDX-License-Identifier: GPL-3.0-or-later
# The vectoring nozzle's rig: an armature with one controller behind the nozzle. Move the controller
# sideways: the divergent flaps tilt so the exhaust aims at it. Scale it: the nozzle opens or closes, flaps staying
# straight. Every flap has an actuator (cylinder + rod, each Damped Track to the other). Plain constraints only.
# The engine axis is +X (the exhaust goes towards +X); the hinge ring sits at x = 0.
import math
import bmesh
import bpy
from mathutils import Vector, Matrix

N = 12                    # flaps (seals sit between them, so 2N plates)
R_HINGE = 0.55            # the convergent flaps' hinge ring
R_THROAT = 0.42
X_THROAT = 0.45
R_EXIT = 0.50
X_EXIT = 1.0
OPEN_DEG = 12.0           # how far the convergent flaps swing over the controller's scale range
CTRL_X = 3.05             # the controller's place behind the nozzle
CTRL_RANGE = 0.9          # how far it moves sideways
VEC_DEG = math.degrees(math.atan2(CTRL_RANGE, CTRL_X - X_THROAT))   # flaps tilt as far as the aim bone turns
SPREAD_L = 0.05           # the Spread bone's rest length; stretched to the controller its length is about the offset
SEAL_DROP = 0.42          # seals tilt inward by this share of the aim, so they stay under both neighbouring flaps
FLAP_W, SEAL_W = 0.62, 0.90   # each plate's half-width, as a share of the 15-degree pitch
X_OHINGE, R_OHINGE = 0.02, 0.645   # the outer flaps hinge at the band's back edge
OUT_GAP = {False: 0.045, True: 0.0}   # how far outside its divergent flap's tip each outer flap's tip rides
X_SYNC, SYNC_SLIDE, SYNC_TILT = -0.36, 0.06, 5.0   # the sync ring the actuators push: place, slide, tilt
N_ACT, R_ACT, X_ACT0 = 6, 0.70, -0.95              # actuators: count, radius, where the cylinders are anchored


def radial(t):
    return Vector((0.0, math.cos(t), math.sin(t)))


def build(context, name="Nozzle Rig"):
    arm = bpy.data.armatures.new(name)
    rig = bpy.data.objects.new(name, arm)
    context.collection.objects.link(rig)
    context.view_layer.objects.active = rig
    rig.select_set(True)
    arm.display_type = "STICK"
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.edit_bones

    def bone(n, head, tail, parent=None, z=None, deform=True):
        b = eb.new(n)
        b.head, b.tail = head, tail
        if z is not None:
            b.align_roll(z)
        if parent is not None:
            b.parent = eb[parent]
        b.use_deform = deform
        return b

    bone("Root", (-0.6, 0, 0), (-0.6, 0, -0.4), z=Vector((1, 0, 0)), deform=False)
    bone("Controller", (CTRL_X, 0, 0), (CTRL_X + 0.4, 0, 0), "Root", z=Vector((0, 0, 1)), deform=False)
    bone("Direction", (X_THROAT, 0, 0), (X_THROAT + 0.8, 0, 0), "Root", z=Vector((0, 0, 1)), deform=False)
    bone("Home", (CTRL_X, 0, 0), (CTRL_X + 0.2, 0, 0), "Root", z=Vector((0, 0, 1)), deform=False)
    bone("Spread", (CTRL_X - SPREAD_L, 0, 0), (CTRL_X, 0, 0), "Root", z=Vector((0, 0, 1)), deform=False)
    for i in range(2 * N):
        t = math.tau * i / (2 * N)
        seal = i % 2 == 1
        r = radial(t)
        inset = 0.96 if seal else 1.0
        h = Vector((0.0, 0, 0)) + r * R_HINGE * inset
        th = Vector((X_THROAT, 0, 0)) + r * R_THROAT * inset
        ex = Vector((X_EXIT, 0, 0)) + r * R_EXIT * inset
        bone(f"Conv.{i:02d}", h, th, "Root", z=r)
        bone(f"Div.{i:02d}", th, ex, f"Conv.{i:02d}", z=r)
        tip = ex + r * OUT_GAP[seal]
        bone(f"OuterTip.{i:02d}", tip, tip + Vector((0.05, 0, 0)), f"Div.{i:02d}", z=r, deform=False)
        hin = Vector((X_OHINGE, 0, 0)) + r * R_OHINGE * (0.975 if seal else 1.0)
        bone(f"Outer.{i:02d}", hin, tip, "Root", z=r)
    bone("SyncRing", (X_SYNC, 0, 0), (X_SYNC + 0.3, 0, 0), "Root", z=Vector((0, 0, 1)), deform=False)
    for k in range(N_ACT):
        t = math.tau * (k + 0.5) / N_ACT
        r = radial(t)
        a0 = Vector((X_ACT0, 0, 0)) + r * R_ACT
        a1 = Vector((X_SYNC, 0, 0)) + r * R_ACT
        mid = (a0 + a1) / 2
        bone(f"ActLug.{k}", a1, a1 + Vector((0.05, 0, 0)), "SyncRing", z=r, deform=False)
        bone(f"Cyl.{k}", a0, mid, "Root", z=r)
        bone(f"Rod.{k}", a1, mid, "SyncRing", z=r)
    bpy.ops.object.mode_set(mode="POSE")
    pb = rig.pose.bones

    c = pb["Controller"]
    c.rotation_mode = "XYZ"
    ll = c.constraints.new("LIMIT_LOCATION")
    ll.owner_space = "LOCAL"
    ll.use_min_y = ll.use_max_y = True                # along the engine: locked
    ll.use_transform_limit = True
    ld = c.constraints.new("LIMIT_DISTANCE")          # sideways: a round limit, as a real nozzle has
    ld.target, ld.subtarget = rig, "Home"
    ld.limit_mode = "LIMITDIST_INSIDE"
    ld.distance = CTRL_RANGE
    ld.use_transform_limit = True
    st = pb["Spread"].constraints.new("STRETCH_TO")
    st.target, st.subtarget = rig, "Controller"
    st.volume = "NO_VOLUME"
    st.rest_length = SPREAD_L
    ls = c.constraints.new("LIMIT_SCALE")
    ls.owner_space = "LOCAL"
    for ax in "xyz":
        setattr(ls, f"use_min_{ax}", True)
        setattr(ls, f"use_max_{ax}", True)
        setattr(ls, f"min_{ax}", 0.5)
        setattr(ls, f"max_{ax}", 1.5)
    ls.use_transform_limit = True
    c.lock_location[1] = True
    c.lock_rotation = (True, True, True)

    dt = pb["Direction"].constraints.new("DAMPED_TRACK")
    dt.target, dt.subtarget = rig, "Controller"

    def transform(p, src_axis, lo, hi, rot_lo, rot_hi, from_scale=False):
        k = p.constraints.new("TRANSFORM")
        k.target, k.subtarget = rig, "Controller"
        k.target_space = k.owner_space = "LOCAL"
        k.map_from = "SCALE" if from_scale else "LOCATION"
        k.map_to = "ROTATION"
        k.mix_mode_rot = "ADD"
        for ax in ("x", "y", "z"):
            suf = "_scale" if from_scale else ""
            setattr(k, f"from_min_{ax}{suf}", lo)
            setattr(k, f"from_max_{ax}{suf}", hi)
        k.map_to_x_from = src_axis.upper()
        k.to_min_x_rot = math.radians(rot_lo)
        k.to_max_x_rot = math.radians(rot_hi)
        return k

    for i in range(2 * N):
        t = math.tau * i / (2 * N)
        conv, div = pb[f"Conv.{i:02d}"], pb[f"Div.{i:02d}"]
        # opening: the convergent flap swings out as the controller grows; the divergent counter-swings, staying straight
        transform(conv, "x", 0.5, 1.5, -OPEN_DEG, OPEN_DEG, from_scale=True)
        transform(div, "x", 0.5, 1.5, OPEN_DEG, -OPEN_DEG, from_scale=True)
        # vectoring: each divergent flap tilts by its share of the controller's sideways offset (its radial component)
        # (the controller's local x is world -Y and its local z is world +Z; a flap's +X turn swings its tail outward)
        transform(div, "x", -CTRL_RANGE, CTRL_RANGE, VEC_DEG * math.cos(t), -VEC_DEG * math.cos(t))
        transform(div, "z", -CTRL_RANGE, CTRL_RANGE, -VEC_DEG * math.sin(t), VEC_DEG * math.sin(t))
        if i % 2:
            k = div.constraints.new("TRANSFORM")
            k.target, k.subtarget = rig, "Spread"
            k.target_space = k.owner_space = "LOCAL"
            k.map_from, k.map_to, k.mix_mode_rot = "SCALE", "ROTATION", "ADD"
            k.from_min_y_scale, k.from_max_y_scale = 1.0, math.hypot(SPREAD_L, CTRL_RANGE) / SPREAD_L
            k.map_to_x_from = "Y"
            k.to_min_x_rot, k.to_max_x_rot = 0.0, -math.radians(SEAL_DROP * VEC_DEG)
        for p in (conv, div):                         # a hinge turns on one axis only
            lr = p.constraints.new("LIMIT_ROTATION")
            lr.owner_space = "LOCAL"
            lr.use_limit_y = lr.use_limit_z = True
        o = pb[f"Outer.{i:02d}"].constraints.new("DAMPED_TRACK")   # the outer flap rides on its divergent flap's tip
        o.target, o.subtarget = rig, f"OuterTip.{i:02d}"
    sr = pb["SyncRing"]
    k = sr.constraints.new("TRANSFORM")          # opening: the ring slides back as the nozzle opens
    k.target, k.subtarget = rig, "Controller"
    k.target_space = k.owner_space = "LOCAL"
    k.map_from, k.map_to, k.mix_mode = "SCALE", "LOCATION", "ADD"
    for ax in "xyz":
        setattr(k, f"from_min_{ax}_scale", 0.5)
        setattr(k, f"from_max_{ax}_scale", 1.5)
    k.map_to_y_from = "X"                         # (every part reads the controller's X scale)
    k.to_min_y, k.to_max_y = -SYNC_SLIDE, SYNC_SLIDE
    for src, axis, sign in (("Z", "x", 1.0), ("X", "z", -1.0)):   # aiming: the ring tilts towards the aim
        k = sr.constraints.new("TRANSFORM")
        k.target, k.subtarget = rig, "Controller"
        k.target_space = k.owner_space = "LOCAL"
        k.map_from, k.map_to, k.mix_mode_rot = "LOCATION", "ROTATION", "ADD"
        for ax in "xyz":
            setattr(k, f"from_min_{ax}", -CTRL_RANGE)
            setattr(k, f"from_max_{ax}", CTRL_RANGE)
        setattr(k, f"map_to_{axis}_from", src)
        setattr(k, f"to_min_{axis}_rot", -sign * math.radians(SYNC_TILT))
        setattr(k, f"to_max_{axis}_rot", sign * math.radians(SYNC_TILT))
    for k_ in range(N_ACT):
        a = pb[f"Cyl.{k_}"].constraints.new("DAMPED_TRACK")
        a.target, a.subtarget = rig, f"ActLug.{k_}"
        r_ = pb[f"Rod.{k_}"].constraints.new("DAMPED_TRACK")
        r_.target, r_.subtarget = rig, f"Cyl.{k_}"
        r_.head_tail = 0.0
    bpy.ops.object.mode_set(mode="OBJECT")
    return rig



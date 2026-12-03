# SPDX-License-Identifier: GPL-3.0-or-later
"""Particle presets: ready-made effects that come in from the Asset Browser's Presets tab in one drag.

Each preset builds one top object (a Particle Effect) holding everything it needs: its emitter, its Particle Group
(with the forces and mappers that belong to it) and, for effects that aim, a Target. The top object's page shows only
the few controls that matter for that effect, each one a real setting of a part below it, so the parts' own pages
stay in step and Variations record them.

Dropped onto a model, an effect is attached to it there: its emitter rides along with the model (a Child Of
constraint), while the particles it has made stay where they were born. Attach To on its page does the same later."""
import math
import os

import bpy

from . import kinds

KIND = "pt_effect"
LABEL = "Particle Effect"
ICON = "PARTICLES"
FOLDER = "Presets/Particles"
LIBRARY = "@presets"
TYPE = "presets"
PREVIEWS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "presets")


# --- the presets --------------------------------------------------------------------------------------------------
# controls: (role of the part, its setting, the label on the top object's page); a role of "" is the top object.
# A row of None draws a small gap.

PRESETS = {
    "tracer_fire": {
        "name": "Tracer Fire",
        "description": "Glowing tracer rounds that fly at a target. Drop it on your model to attach it there; move "
                       "the Target, or pick something to aim at",
        "tags": ("weapon", "laser", "blaster", "gun", "bullets", "streaks"),
        "controls": [("", "b4d_fx_attach", "Attach To"), ("", "b4d_fx_aim", "Aim At"), None,
                     ("source", "b4d_pe_rate", "Rounds per Second"), ("source", "b4d_pe_speed", "Speed"),
                     ("source", "b4d_pe_spread", "Spread"), ("source", "b4d_pe_life", "Flight Time"), None,
                     ("group", "b4d_pg_core", "Core Color"), ("group", "b4d_pg_glow_color", "Glow Color"),
                     ("group", "b4d_pg_glow", "Glow"), ("group", "b4d_pg_length", "Length"),
                     ("group", "b4d_pg_size", "Thickness")],
    },
    "rocket_smoke": {
        "name": "Rocket Smoke Trail",
        "description": "Billowing smoke from a rocket's exhaust, hot and bright at the nozzle, then grey and spreading. "
                       "Drop it on your rocket to attach it there",
        "tags": ("smoke", "rocket", "missile", "exhaust", "trail", "launch"),
        "controls": [("", "b4d_fx_attach", "Attach To"), None,
                     ("source", "b4d_pe_rate", "Amount"), ("source", "b4d_pe_speed", "Exhaust Speed"),
                     ("source", "b4d_pe_spread", "Spread"), ("source", "b4d_pe_pradius", "Puff Size"),
                     ("source", "b4d_pe_life", "Trail Length"), None,
                     ("group", "b4d_pg_density", "Density"), ("group", "b4d_pg_vol_grow", "Billow"),
                     ("swirl", "b4d_pf_strength", "Turbulence"), ("fire", "b4d_pm_upper", "Fire Glow"),
                     ("heat", "@ramp", "Color over Life"), None,
                     ("group", "b4d_pg_vol_view", "Show in Viewport")],
    },
}


def rows():
    """The presets as Asset Browser entries."""
    out = []
    for pid, p in PRESETS.items():
        png = os.path.join(PREVIEWS, pid + ".png")
        out.append({"name": p["name"], "type": TYPE, "blend": LIBRARY, "library": LIBRARY, "catalog": FOLDER,
                    "tags": list(p["tags"]), "description": p["description"], "id": pid,
                    "preview": png if os.path.exists(png) else "", "mtime": 0})
    return out


def find(name):
    return next((r for r in rows() if r["name"] == name), None)


# --- the top object -----------------------------------------------------------------------------------------------

def part(root, role):
    if not role:
        return root
    return next((o for o in root.children_recursive if o.get("b4d_fx_role") == role), None)


def effect_of(ob):
    while ob is not None:
        if ob.get("b4d_type") == KIND:
            return ob
        ob = ob.parent
    return None


_quiet = [False]


def _attach_update(self, context):
    if not _quiet[0]:
        attach(self, self.b4d_fx_attach)


def _aim_update(self, context):
    src = part(self, "source")
    if src is None:
        return
    c = src.constraints.get("Aim")
    if c is not None:
        c.target = self.b4d_fx_aim


def attach(root, model, at=None):
    """Make the effect's emitter ride along with model (None: let go). at: where on the model it sits (world);
    else where it is now if it was already attached or placed, or else the model's centre."""
    src = part(root, "source")
    if src is None:
        return
    c = src.constraints.get("Attach")
    if model is None:
        if c is not None:
            mw = src.matrix_world.copy()
            src.constraints.remove(c)
            src.matrix_world = mw
        return
    if model == root or effect_of(model) == root:          # not onto itself: it stays as it was
        _set(root, c.target if c is not None else None)
        return
    if c is not None:
        src.constraints.remove(c)
    bpy.context.view_layer.update()
    if at is not None:
        src.matrix_world.translation = at
    elif not root.get("_b4d_fx_placed"):
        src.matrix_world.translation = model.matrix_world.translation
    bpy.context.view_layer.update()
    c = src.constraints.new("CHILD_OF")
    c.name = "Attach"
    c.target = model
    c.inverse_matrix = model.matrix_world.inverted()
    i = list(src.constraints).index(c)
    if i:
        src.constraints.move(i, 0)                   # first: the aim turns it after it has moved with the model
    if root.b4d_fx_attach != model:
        _set(root, model)


def _set(root, model):
    _quiet[0] = True
    try:
        root.b4d_fx_attach = model
    finally:
        _quiet[0] = False


def page(col, ob):
    pid = ob.get("b4d_effect")
    p = PRESETS.get(pid)
    if p is None:
        col.label(text="This effect's preset is not known", icon="ERROR")
        return
    c = col.column()
    for row in p["controls"]:
        if row is None:
            c.separator()
            continue
        role, prop, label = row
        owner = part(ob, role)
        if owner is None:
            r = c.row(); r.enabled = False; r.label(text=f"{label}: its part was deleted")
            continue
        if prop == "@ramp":
            g = bpy.data.node_groups.get(owner.get("b4d_ramp", ""))
            node = g.nodes.get("Gradient") if g is not None else None
            if node is not None:
                c.label(text=label)
                c.template_color_ramp(node, "color_ramp", expand=True)
            continue
        c.prop(owner, prop, text=label)
    c.separator()
    r = c.row(); r.enabled = False
    r.label(text="Every setting is on the parts below it too", icon="INFO")


# --- building ------------------------------------------------------------------------------------------------------

def _part(context, k, role, root, name):
    from . import particles
    ob = particles.make_group(context) if k == particles.GROUP else particles._new_empty(context, k)
    ob.name = name
    ob["b4d_fx_role"] = role
    ob.parent = root
    return ob


def build(context, pid, location=None, target=None):
    """Make preset pid at location (else the 3D cursor); attached to target if given. Returns the top object."""
    from mathutils import Vector
    from . import particles
    from .primitives import tidy_name
    p = PRESETS[pid]
    scene = context.scene
    where = Vector(location) if location is not None else scene.cursor.location.copy()
    root = bpy.data.objects.new(p["name"], None)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = 0.0001
    root["b4d_type"] = KIND
    root["b4d_effect"] = pid
    context.collection.objects.link(root)
    tidy_name(root)
    root.location = where
    particles._busy[0] = True                         # one rebuild at the end, not one per setting
    try:
        made = (_tracer if pid == "tracer_fire" else _smoke)(context, root)
    finally:
        particles._busy[0] = False
    context.view_layer.update()
    if target is not None and target.type in ("MESH", "CURVE", "SURFACE", "META", "FONT", "EMPTY") \
            and effect_of(target) is None and particles.kind(target) is None:
        root["_b4d_fx_placed"] = True
        attach(root, target, at=where)
    for g in made:
        particles.rebuild(g, scene)
    particles.sync(scene)
    for o in context.view_layer.objects.selected:
        o.select_set(False)
    root.select_set(True)
    context.view_layer.objects.active = root
    return root


def _tracer(context, root):
    from . import particles
    grp = _part(context, particles.GROUP, "group", root, "Tracer Rounds")
    src = _part(context, particles.EMITTER, "source", root, "Muzzle")
    tgt = bpy.data.objects.new("Target", None)
    tgt.empty_display_type = "SPHERE"
    tgt.empty_display_size = 0.5
    tgt["b4d_fx_role"] = "target"
    context.collection.objects.link(tgt)
    tgt.parent = root
    tgt.location = (0.0, 30.0, 0.0)                   # 30 m ahead, where the emitter's flight axis (Blender +Y) points
    src.b4d_pe_group = grp
    src.b4d_pe_shape = "POINT"
    src.b4d_pe_rate = 12.0
    src.b4d_pe_speed = 6000.0                         # 60 m a second
    src.b4d_pe_spread = math.radians(1.5)
    src.b4d_pe_life = 14.0
    src.b4d_pe_pradius = 8.0
    src.b4d_pe_color = (1.0, 0.45, 0.1)
    grp.b4d_pg_render = "STREAKS"
    grp.b4d_pg_draw = "ARROWS"
    grp.b4d_pg_core = (1.0, 0.95, 0.85)
    grp.b4d_pg_glow_color = (1.0, 0.25, 0.05)
    grp.b4d_pg_glow = 20.0
    grp.b4d_pg_length = 0.5
    aim = src.constraints.new("DAMPED_TRACK")
    aim.name = "Aim"
    aim.track_axis = "TRACK_Y"
    aim.target = tgt
    root.b4d_fx_aim = tgt
    return [grp]


def _smoke(context, root):
    from . import particles, particles_nodes as pn
    grp = _part(context, particles.GROUP, "group", root, "Smoke")
    src = _part(context, particles.EMITTER, "source", root, "Nozzle")
    src.rotation_euler = (-math.pi / 2, 0.0, 0.0)     # the flight axis (Blender +Y) turned to point down: exhaust
    src.b4d_pe_group = grp
    src.b4d_pe_shape = "CIRCLE"
    src.b4d_pe_radius = 15.0
    src.b4d_pe_rate = 300.0
    src.b4d_pe_speed = 400.0
    src.b4d_pe_speed_var = 200.0
    src.b4d_pe_spread = math.radians(20.0)
    src.b4d_pe_life = 90.0
    src.b4d_pe_life_var = 30.0
    src.b4d_pe_pradius = 20.0
    src.b4d_pe_pradius_var = 10.0
    src.b4d_pe_color = (0.6, 0.6, 0.6)
    grp.b4d_pg_render = "VOLUME"
    grp.b4d_pg_draw = "RADIUS"
    grp.b4d_pg_density = 6.0
    grp.b4d_pg_vol_size = 150.0
    grp.b4d_pg_vol_grow = 300.0
    grp.b4d_pg_voxel = 6.0
    grp.b4d_pg_noise = 90.0
    grp.b4d_pg_noise_scale = 25.0
    swirl = _part(context, "pt_turbulence", "swirl", grp, "Turbulence")
    swirl.b4d_pf_strength = 250.0
    swirl.b4d_pf_scale = 150.0
    drag = _part(context, "pt_friction", "drag", grp, "Friction")
    drag.b4d_pf_friction = 60.0
    heat = _part(context, "pt_colormapper", "heat", grp, "Smoke Color")
    els = pn.ramp_group(heat).nodes["Gradient"].color_ramp.elements
    els[0].color = (1.0, 0.75, 0.35, 1.0)             # white-hot at the nozzle
    els[0].position = 0.0
    els[1].color = (0.9, 0.89, 0.87, 1.0)            # pale grey smoke for the rest of its life
    els[1].position = 0.08
    mid = els.new(0.03)
    mid.color = (0.55, 0.45, 0.38, 1.0)               # a short sooty brown between
    fire = _part(context, "pt_datamapper", "fire", grp, "Fire")
    fire.b4d_pm_target = "LUMINANCE"                  # light from inside the smoke, only just out of the nozzle
    fire.b4d_pm_lower = 0.0
    fire.b4d_pm_upper = 8.0
    curve = pn.curve_group(fire).nodes["Curve"].mapping
    pts = curve.curves[0].points
    pts[0].location = (0.0, 1.0)
    pts[1].location = (0.04, 0.0)
    pts.new(0.015, 0.3)
    curve.update()
    fade = _part(context, "pt_datamapper", "fade", grp, "Fade Out")
    fade.b4d_pm_target = "OPACITY"
    fade.b4d_pm_lower = 0.0
    fade.b4d_pm_upper = 100.0
    curve = pn.curve_group(fade).nodes["Curve"].mapping
    pts = curve.curves[0].points
    pts[0].location = (0.0, 1.0)                      # full Opacity at birth, held a while...
    pts[1].location = (1.0, 0.0)                      # ...then thinning to clear at the end of its life
    pts.new(0.55, 0.8)
    curve.update()
    return [grp]


# --- the Asset Browser's side ----------------------------------------------------------------------------------------

def place(context, a, location=None, target=None):
    return build(context, a["id"], location=location, target=target)


def register():
    P = bpy.props
    O = bpy.types.Object
    O.b4d_fx_attach = P.PointerProperty(
        name="Attach To", type=bpy.types.Object, update=_attach_update,
        description="The model the effect rides along with; drop the preset on a model to attach it where you dropped it")
    O.b4d_fx_aim = P.PointerProperty(
        name="Aim At", type=bpy.types.Object, update=_aim_update,
        description="What the effect points at: its own Target, or any object, which it follows as it moves")
    kinds.add(KIND, LABEL, ICON, tabs=[("EFFECT", "Effect")], pages={"EFFECT": page}, titles={"EFFECT": LABEL},
              describe="A ready-made particle effect: its few main controls here, everything else on its parts")


def unregister():
    for n in ("b4d_fx_attach", "b4d_fx_aim"):
        if hasattr(bpy.types.Object, n):
            delattr(bpy.types.Object, n)
    kinds.KINDS.pop(KIND, None)

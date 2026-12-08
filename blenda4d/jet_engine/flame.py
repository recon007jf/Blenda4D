# SPDX-License-Identifier: GPL-3.0-or-later
# The Jet Fire on the nozzle: an Afterburner hung on the aim bone, so the flame vectors with the nozzle; its Width
# follows the nozzle opening and its Throttle follows the engine's, both by plain-expression drivers.
import math
import bpy
from mathutils import Matrix
from .. import jet_fire_presets as jf
from . import rig as nr

WIDTH, WIDTH_PER_OPEN = 1.0, 0.40        # the flame's radius at rest (a little past the nozzle exit), and its growth per unit of controller scale
LENGTH = 15.0                            # a bit over twice the engine's length


def _drive(ob, name, expr, variables):
    mod = jf.modifier(ob)
    owner, attr = jf.slot(mod, name)
    if attr == "value":
        fc = owner.driver_add("default_value") if False else owner.driver_add("value")
    else:
        fc = ob.driver_add(f'modifiers["{mod.name}"]{attr}')
    d = fc.driver
    d.type = "SCRIPTED"
    for vname, kind, setup in variables:
        v = d.variables.new()
        v.name, v.type = vname, kind
        setup(v)
    d.expression = expr
    return fc


def hook(context, rig):
    rig["Throttle"] = 1.0
    ui = rig.id_properties_ui("Throttle")
    ui.update(min=0.0, max=1.0, soft_min=0.0, soft_max=1.0, description="How hard the engine runs: 0 off, 1 full afterburner")
    ob = jf.make(context, "jet_afterburner", location=(0, 0, 0))
    ob.parent, ob.parent_type, ob.parent_bone = rig, "BONE", "Direction"
    context.view_layer.update()
    ob.matrix_world = rig.matrix_world @ Matrix.Translation((nr.X_EXIT - 0.03, 0, 0)) @ Matrix.Rotation(-math.pi / 2, 4, "Y")
    jf.set_value(ob, "Width", WIDTH)
    jf.set_value(ob, "Length", LENGTH)

    def thr(v):
        v.targets[0].id, v.targets[0].data_path = rig, '["Throttle"]'

    def scl(v):
        t = v.targets[0]
        t.id, t.bone_target, t.transform_type, t.transform_space = rig, "Controller", "SCALE_X", "LOCAL_SPACE"

    _drive(ob, "Throttle", "thr", [("thr", "SINGLE_PROP", thr)])
    _drive(ob, "Width", f"{WIDTH} + {WIDTH_PER_OPEN} * (s - 1)", [("s", "TRANSFORMS", scl)])
    return ob

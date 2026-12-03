# Headless test of moclone_field_layers.py, the effector's Fields list as a layer stack. A Linear Cloner of five clones
# in a row; a Plain effector lifts each clone by 50 cm times its weight, so the stack's value per clone reads straight
# off the clones' heights. Two Linear fields ramp in opposite directions (A and B). Every blend mode, the opacity, each
# layer and each of its settings, the list order, a stack of layers alone and the Blenda 4D | Blender switch must change
# the result as the rule says; a list from before the stack must give the same clones.
#   Blender -b --factory-startup --python tools/tests/moclone_field_layers_engine.py
import os
import sys
import traceback

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import blenda4d  # noqa: E402,F401
from blenda4d import generators as G, kinds, switch  # noqa: E402

switch._register_mode()
from blenda4d import moclone_field_layers as L, moclone_fx as fx, moclone_fx_ui as ui  # noqa: E402

fails = []
S = {}


def check(ok, msg):
    if not ok:
        fails.append(msg)
        print("FAIL", msg, flush=True)
    else:
        print("ok  ", msg, flush=True)


def near(a, b, tol=0.02):
    return len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))


def rebuild():
    ui._restructure(None, bpy.context)


def weights():
    """Each clone's lift / 50 cm, in the row's order."""
    for _ in range(2):
        G.sync_all()
        bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    pts = sorted((round(i.matrix_world.translation.x, 3), i.matrix_world.translation.z) for i in dg.object_instances
                 if i.is_instance and i.parent is not None and i.parent.original == S["gen"])
    return [round(z / 0.5, 3) for _x, z in pts]


def select(objs):
    for o in bpy.context.scene.objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


def setv(gen, name, value):
    owner, attr = G.slot(gen, name)
    setattr(owner, attr, value)
    gen.update_tag()


def scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    bpy.context.scene.frame_set(1)
    bpy.ops.mesh.primitive_cube_add(size=0.2)
    cube = bpy.context.object
    select([cube])
    gen = kinds.KINDS["cloner"]["create"](bpy.context)
    setv(gen, "Mode", "Linear")
    setv(gen, "Count", 5)
    setv(gen, "Position", (100.0, 0.0, 0.0))            # along Blender's X, 0 to 4 m
    select([gen])
    eff = ui.create(bpy.context, "fx_plain")            # lifts by P . Y 50 cm (Blender's Z)
    S.update(gen=gen, eff=eff)
    fields = []
    for turn in (-1.5708, 1.5708):                      # A ramps one way along the row, B the other
        select([eff])
        f = ui.create(bpy.context, "fd_linear")
        f.location = (2.0, 0.0, 0.0)
        f.rotation_euler = (0.0, 0.0, turn)
        f.b4d_fd_length = 400.0
        fields.append(f)
    rebuild()
    return gen, eff, fields


def entry(eff, field):
    return next(it for it in eff.b4d_field_list if it.obj == field)


def solo(eff, it):
    for other in eff.b4d_field_list:
        other.on = other == it


def add_layer(eff, kind):
    select([eff])
    assert bpy.ops.blenda4d.field_layer_add(owner=eff.name, kind=kind) == {"FINISHED"}
    return eff.b4d_field_list[0]


def test_registered():
    check(L.stack in fx.STACK and L.row in ui.FIELD_ROWS and L.extras in ui.FIELD_EXTRAS, "the hooks are in place")
    check(hasattr(ui.B4DFieldEntry, "b4d_blend") and hasattr(ui.B4DFieldEntry, "b4d_kind"), "the list entries have Blend and Kind")


def test_fields_and_blends():
    gen, eff, (fa, fb) = scene()
    ea, eb = entry(eff, fa), entry(eff, fb)
    solo(eff, ea)
    A = weights()
    solo(eff, eb)
    B = weights()
    check(len(A) == 5 and max(A) - min(A) > 0.5 and near(B, A[::-1], 0.05), f"field A ramps along the row, B the other way: {A} {B}")
    S.update(A=A, B=B)
    for it in eff.b4d_field_list:
        it.on = True
    both = weights()
    check(near(both, [max(a, b) for a, b in zip(A, B)]), f"Max (the default): the stronger of A and B: {both}")
    fx.STACK.clear()                                     # the list read as before the stack
    rebuild()
    old = weights()
    fx.STACK.append(L.stack)
    rebuild()
    check(near(old, both, 0.001), f"a list from before the stack gives the same clones: {old}")
    # A is on top (made first? the list order decides): make sure A is at the top
    if eff.b4d_field_list[0] != ea:
        eff.b4d_field_list.move(1, 0)
        rebuild()
    ea = eff.b4d_field_list[0]
    rules = {"ADD": lambda a, b: b + a, "SUBTRACT": lambda a, b: b - a, "MULTIPLY": lambda a, b: b * a,
             "MIN": lambda a, b: min(a, b), "OVER": lambda a, b: a, "MAX": lambda a, b: max(a, b)}
    for mode, rule in rules.items():
        ea.b4d_blend = mode
        got = weights()
        check(near(got, [rule(a, b) for a, b in zip(A, B)]), f"A over B, {mode}: {got}")
    ea.b4d_blend = "OVER"
    ea.opacity = 50.0
    got = weights()
    check(near(got, [b + 0.5 * (a - b) for a, b in zip(A, B)]), f"Over at 50% opacity: halfway between B and A: {got}")
    ea.opacity, ea.b4d_blend = 100.0, "MAX"
    eff.b4d_field_list.move(0, 1)                         # A below B now: B over A
    rebuild()
    eff.b4d_field_list[0].b4d_blend = "SUBTRACT"
    got = weights()
    check(near(got, [a - b for a, b in zip(A, B)]), f"order counts: B subtracted from A: {got}")


def test_layers():
    gen, eff, (fa, fb) = scene()
    eff.b4d_field_list.remove(next(j for j, it in enumerate(eff.b4d_field_list) if it.obj == fb))
    rebuild()
    A = weights()
    lay = add_layer(eff, "REMAP")
    check(eff.b4d_field_list[0] == lay and lay.b4d_blend == "OVER", "a new layer goes on top, set to Over")
    check(near(weights(), A), "Remap 0..100: no change")
    lay.b4d_lo, lay.b4d_hi = 25.0, 75.0
    got = weights()
    check(near(got, [min(max((a - 0.25) / 0.5, 0), 1) for a in A]), f"Remap 25..75 stretches the middle: {got}")
    lay.b4d_invert = True
    got = weights()
    check(near(got, [1 - min(max((a - 0.25) / 0.5, 0), 1) for a in A]), f"Remap Invert: {got}")
    lay.opacity = 50.0
    got = weights()
    check(near(got, [a + 0.5 * ((1 - min(max((a - 0.25) / 0.5, 0), 1)) - a) for a in A]), f"layer opacity 50%: {got}")
    lay.on = False
    check(near(weights(), A), "layer switched off: the field alone")
    eff.b4d_field_list.remove(0)
    lay = add_layer(eff, "STEP")
    lay.b4d_steps = 2
    got = weights()
    check(near(got, [int(a * 2 + 1e-6) / 2 for a in A], 0.03), f"Step 2: {got}")
    lay.b4d_steps = 4
    got4 = weights()
    check(near(got4, [int(a * 4 + 1e-6) / 4 for a in A], 0.03) and got4 != got, f"Step 4: {got4}")
    eff.b4d_field_list.remove(0)
    lay = add_layer(eff, "TIME")
    lay.b4d_start, lay.b4d_end = 1, 11
    bpy.context.scene.frame_set(6)
    got = weights()
    check(near(got, [a * 0.5 for a in A]), f"Time 1..11 at frame 6: half: {got}")
    bpy.context.scene.frame_set(16)
    check(near(weights(), A), "Time at frame 16: full")
    lay.b4d_loop = True
    check(near(weights(), [a * 0.5 for a in A]), "Time Loop at frame 16: half again")
    lay.b4d_end = 21
    lay.b4d_loop = False
    check(near(weights(), [a * 0.75 for a in A]), "Time End 21 at frame 16: three quarters")
    bpy.context.scene.frame_set(1)
    eff.b4d_field_list.remove(0)
    lay = add_layer(eff, "CURVE")
    check(lay.b4d_curve is not None and L.CURVE_NODE in lay.b4d_curve.nodes, "a Curve layer gets its own curve")
    check(near(weights(), A, 0.03), "Curve, straight: no change")
    cm = lay.b4d_curve.nodes[L.CURVE_NODE].mapping
    pts = cm.curves[0].points
    pts[0].location, pts[1].location = (0.0, 1.0), (1.0, 0.0)
    cm.update()
    lay.b4d_curve.update_tag()
    bpy.context.view_layer.update()
    got = weights()
    check(near(got, [1 - a for a in A], 0.03), f"Curve turned around: {got}")
    eff.b4d_field_list.move(0, 1)                         # the curve under the field: it changes nothing below it
    rebuild()
    check(near(weights(), A, 0.03), "the layer moved under the field: the field alone again")


def test_layers_alone():
    gen, eff, fields = scene()
    while len(eff.b4d_field_list):
        eff.b4d_field_list.remove(0)
    rebuild()
    check(near(weights(), [1.0] * 5), "no fields: full strength")
    lay = add_layer(eff, "TIME")
    lay.b4d_start, lay.b4d_end = 1, 11
    bpy.context.scene.frame_set(6)
    check(near(weights(), [0.5] * 5), "only a Time layer: everything fades in (half at frame 6)")
    bpy.context.scene.frame_set(1)


def test_duplicate():
    """A duplicated effector gets a curve of its own: turning the copy's curve leaves the first one as it was."""
    gen, eff, fields = scene()
    lay = add_layer(eff, "CURVE")
    select([eff])
    bpy.ops.object.duplicate()
    copy = bpy.context.active_object
    bpy.context.view_layer.update()
    t1, t2 = lay.b4d_curve, copy.b4d_field_list[0].b4d_curve
    check(copy != eff and t2 is not None and t1 != t2, f"the copy has its own curve: {t1.name} / {t2 and t2.name}")
    pts = t2.nodes[L.CURVE_NODE].mapping.curves[0].points
    pts[0].location = (0.0, 1.0)
    check(tuple(t1.nodes[L.CURVE_NODE].mapping.curves[0].points[0].location) == (0.0, 0.0),
          "turning the copy's curve leaves the first effector's curve alone")


def test_switch():
    gen, eff, (fa, fb) = scene()
    eff.b4d_field_list.remove(next(j for j, it in enumerate(eff.b4d_field_list) if it.obj == fb))
    rebuild()
    A = weights()
    lay = add_layer(eff, "STEP")
    lay.b4d_steps = 2
    stepped = weights()
    switch._unregister_mode()
    check(not fx.STACK and not ui.FIELD_ROWS and not hasattr(ui.B4DFieldEntry, "b4d_blend"), "Blenda mode off: hooks and settings gone")
    switch._register_mode()
    from blenda4d import moclone_field_layers as L2
    eff2 = bpy.data.objects[eff.name]
    check(eff2.b4d_field_list[0].b4d_kind == "STEP" and eff2.b4d_field_list[0].b4d_steps == 2, "on again: the layer and its settings are kept")
    rebuild()
    check(near(weights(), stepped), f"on again: the same clones ({A} stepped)")
    check(L2.stack in fx.STACK and fx.STACK.count(L2.stack) == 1, "on again: once")


for t in (test_registered, test_fields_and_blends, test_layers, test_layers_alone, test_duplicate, test_switch):
    try:
        t()
    except Exception:
        traceback.print_exc()
        fails.append("exception in " + t.__name__)
print("FIELD LAYERS RESULT", "PASS" if not fails else f"FAIL {len(fails)}: {fails}", flush=True)

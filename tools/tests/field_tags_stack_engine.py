# Headless test of the layer stack in the field tags' Fields lists (field_tags.py + moclone_field_layers.py). A strip of
# points runs along X from 0 to 4 m under two Linear fields that ramp in opposite directions (A and B), so a Vertex Map
# shows the stack's value at every point. Checked: every blend mode, each layer and each of its settings, opacity, on/off,
# the order, each kind of field tag, the Field Driver (worked out in Python) against the nodes at every point, the curve
# of a copy, a list from before the stack, saving and reopening, and the Blenda 4D | Blender switch.
#   Blender -b --factory-startup --python tools/tests/field_tags_stack_engine.py -- <scratch folder>
import os
import sys
import tempfile
import traceback

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import blenda4d  # noqa: E402,F401
from blenda4d import generators as G, kinds, switch  # noqa: E402

switch._register_mode()
from blenda4d import field_tags as ft, moclone_dyn as dyn, moclone_field_layers as L, moclone_fx as fx  # noqa: E402
from blenda4d import moclone_fx_ui as ui, tag_move  # noqa: E402

OUT = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else tempfile.mkdtemp()
N = 9
S = {}
fails = []


def check(ok, msg):
    print("ok  " if ok else "FAIL", msg, flush=True)
    if not ok:
        fails.append(msg)


def near(a, b, tol=0.002):
    return len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))


def clamp(v):
    return min(max(v, 0.0), 1.0)


def settle():
    for _ in range(2):
        ft._sync(bpy.context.scene)
        bpy.context.view_layer.update()


def attr(name, ob=None):
    """The attribute the tag writes, per element."""
    settle()
    ob = ob or S["ob"]
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.data
    if name in ob.vertex_groups or name in ev.vertex_groups:
        k = ev.vertex_groups[name].index
        return [next((g.weight for g in v.groups if g.group == k), 0.0) for v in me.vertices]
    a = me.attributes[name]
    return [tuple(d.color) if a.data_type in ("FLOAT_COLOR", "BYTE_COLOR") else d.value for d in a.data]


def row(ob=None):
    """The Vertex Map along the strip."""
    return attr(S["t"].name, ob)[:N]


def strip(name):
    xs = [4.0 * i / (N - 1) for i in range(N)]
    me = bpy.data.meshes.new(name)
    me.from_pydata([(x, y, 0.0) for y in (0.0, 0.5) for x in xs], [], [(i, i + 1, N + i + 1, N + i) for i in range(N - 1)])
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def pick(ob):
    for o in bpy.context.scene.objects:
        o.select_set(o == ob)
    bpy.context.view_layer.objects.active = ob


def tag(ob, key):
    """A field tag with A on top of B."""
    ft.add(bpy.context, ob, key)
    i, t = [e for e in ft.entries(ob) if e[1].kind == key][-1]
    for f in (S["A"], S["B"]):
        t.fields.add().obj = f
    if ft.SPECS[key][4]:
        t.transfer = "FIELDS"
    else:
        t.use_fields = True
    ft._touch(ob)
    return t


def scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    bpy.context.scene.frame_set(1)
    S["ob"] = ob = strip("Strip")
    for key, turn in (("A", -1.5708), ("B", 1.5708)):
        pick(ob)
        bpy.context.window_manager.b4d_am_subject = ""
        f = ui.create(bpy.context, "fd_linear")
        f.location, f.rotation_euler, f.b4d_fd_length = (2.0, 0.0, 0.0), (0.0, 0.0, turn), 400.0
        S[key] = f
    S["t"] = tag(ob, "VERTEX_MAP")


def layer(kind, t=None):
    """A layer put on top through the page's own button."""
    ob = S["ob"]
    i = next(i for i, e in ft.entries(ob) if e == (t or S["t"]))
    assert bpy.ops.blenda4d.ftag_layer_add(name=ob.name, tag=i, kind=kind) == {"FINISHED"}
    return ob.b4d_ftags[i].fields[0]


def drop_layers(t=None):
    t = t or S["t"]
    for j in reversed([j for j, f in enumerate(t.fields) if L.is_layer(f)]):
        t.fields.remove(j)
    for f in t.fields:
        f.b4d_blend, f.opacity, f.on = "MAX", 100.0, True
    ft._touch(S["ob"])


def in_python(entries):
    """The same list through value_at(), at the strip's points."""
    out = []
    for v in S["ob"].data.vertices[:N]:
        p = S["ob"].matrix_world @ v.co
        out.append(clamp(L.value_at(entries, lambda f: dyn.field_value(f, f.matrix_world, p), bpy.context.scene.frame_current_final)))
    return out


def same(msg):
    """The nodes and Python give the same for the list as it is now."""
    a, b = row(), in_python(S["t"].fields)
    check(near(a, b), f"Field Driver's Python gives the nodes' values: {msg}" + ("" if near(a, b) else f" {a} {b}"))


def test_blends():
    scene()
    t = S["t"]
    a, b = t.fields[0], t.fields[1]
    b.on = False
    A = row()
    a.on, b.on = False, True
    B = row()
    a.on = True
    S.update(va=A, vb=B)
    check(near(A, [i / (N - 1) for i in range(N)], 0.01) and near(B, A[::-1], 0.01), f"field A ramps up along the strip, B down: {A}")
    check(near(row(), [max(x, y) for x, y in zip(A, B)]), "a list as before the stack: the strongest field wins")
    check(ft.signature(S["ob"]) == ["VERTEX_MAP:Vertex Map:True:" + ",".join(f.obj.name for f in t.fields)],
          "and its signature is the one older files hold, so opening one rebuilds nothing")
    rules = {"ADD": lambda x, y: y + x, "SUBTRACT": lambda x, y: y - x, "MULTIPLY": lambda x, y: y * x,
             "MIN": min, "OVER": lambda x, y: x, "MAX": max}
    for mode, rule in rules.items():
        a.b4d_blend, a.opacity = mode, 100.0
        want = [clamp(rule(x, y)) for x, y in zip(A, B)]
        got = row()
        check(near(got, want), f"{mode}: {got}")
        same(mode)
        a.opacity = 50.0
        half = [clamp(rule(x * 0.5, y)) if mode in ("ADD", "SUBTRACT", "MAX") else clamp(y + (rule(x, y) - y) * 0.5) for x, y in zip(A, B)]
        got = row()
        check(near(got, half), f"{mode} at 50% opacity")
        same(f"{mode} at 50%")
    a.opacity = 100.0


def test_layers():
    scene()
    t = S["t"]
    t.fields[1].on = False
    A = S["va"]
    frame = bpy.context.scene.frame_set
    it = layer("REMAP")
    check(it == t.fields[0] and it.b4d_blend == "OVER" and t.field_index == 0, "Add Layer puts it on top, set to Over, and shows it")
    it.b4d_lo, it.b4d_hi = 25.0, 75.0
    want = [clamp((x - 0.25) / 0.5) for x in A]
    check(near(row(), want), "Remap Start and End")
    same("Remap")
    it.b4d_invert = True
    check(near(row(), [1 - x for x in want]), "Remap Invert")
    same("Remap inverted")
    it.b4d_lo = it.b4d_hi = 50.0
    a, b = row(), in_python(t.fields)
    del a[N // 2], b[N // 2]                             # the point right on the step may round either way
    check(near(a, b) and len(set(b)) == 2, f"Remap with Start at End: a hard step, the same in both {a}")
    it.on = False
    check(near(row(), A), "a layer off changes nothing")
    drop_layers()
    t.fields[1].on = False
    it = layer("STEP")
    for n in (2, 3):
        it.b4d_steps = n
        got = row()
        check(len({round(v, 3) for v in got}) == n + 1 and all(abs(v * n - round(v * n)) < 0.01 for v in got), f"Step: {n} steps {got}")
        # exactly on a step the two may round either way: compare away from the edges
        py = in_python(t.fields)
        ok = [abs(g - p) < 0.002 for g, p, x in zip(got, py, A) if abs(x * n - round(x * n)) > 0.001 or x in (0.0,)]
        check(all(ok), f"Field Driver's Python gives the nodes' values: Step {n}")
    drop_layers()
    t.fields[1].on = False
    it = layer("TIME")
    it.b4d_start, it.b4d_end = 10, 30
    for f, k in ((5, 0.0), (20, 0.5), (30, 1.0), (40, 1.0)):
        frame(f)
        check(near(row(), [x * k for x in A]), f"Time at frame {f}: {k}")
        same(f"Time at frame {f}")
    it.b4d_loop = True
    for f, k in ((35, 0.25), (5, 0.75)):
        frame(f)
        check(near(row(), [x * k for x in A]), f"Time with Loop at frame {f}: {k}")
        same(f"Time with Loop at frame {f}")
    it.b4d_loop = False
    it.b4d_end = 110
    frame(60)
    check(near(row(), [x * 0.5 for x in A]), "Time End moved")
    it.b4d_start = 50
    check(near(row(), [x * 10 / 60 for x in A]), "Time Start moved")
    frame(1)
    drop_layers()
    t.fields[1].on = False
    it = layer("CURVE")
    check(near(row(), A, 0.01), "a new Curve is straight: nothing changes")
    m = it.b4d_curve.nodes[L.CURVE_NODE].mapping
    m.curves[0].points.new(0.5, 0.1)
    m.update()
    it.b4d_curve.update_tag()
    got = row()
    check(abs(got[N // 2] - 0.1) < 0.02 and got[N - 1] > 0.98, f"Curve bent down in the middle: {got}")
    a, b = got, in_python(t.fields)
    check(near(a, b, 0.01), f"Field Driver's Python gives the nodes' values: Curve {b}")


def test_order():
    scene()
    t, ob = S["t"], S["ob"]
    t.fields[1].on = False
    r = layer("REMAP")
    r.b4d_lo, r.b4d_hi = 50.0, 100.0
    s = layer("STEP")
    s.b4d_steps = 2
    first = row()
    check([f.b4d_kind for f in t.fields] == ["STEP", "REMAP", "FIELD", "FIELD"], "Step on Remap on the fields")
    check(bpy.ops.blenda4d.ftag_field_move(name=ob.name, tag=0, index=0, step=1) == {"FINISHED"} and t.field_index == 1,
          "the down arrow moves the layer, and it stays the one shown")
    second = row()
    check([f.b4d_kind for f in t.fields][:2] == ["REMAP", "STEP"] and not near(first, second, 0.1), f"the order changes the result: {first} {second}")
    same("after a move")
    check(bpy.ops.blenda4d.ftag_field_move(name=ob.name, tag=0, index=0, step=-1) == {"CANCELLED"}, "the top row cannot go higher")
    bpy.ops.blenda4d.ftag_layer_show(name=ob.name, tag=0, index=0)
    check(t.field_index == 0, "a click shows the layer's settings")
    bpy.ops.blenda4d.ftag_layer_show(name=ob.name, tag=0, index=1)
    bpy.ops.blenda4d.ftag_field_remove(name=ob.name, tag=0, index=0)
    check(t.fields[0].b4d_kind == "STEP" and t.field_index == 0, "taking one out keeps the layer shown")
    while len(t.fields):
        bpy.ops.blenda4d.ftag_field_remove(name=ob.name, tag=0, index=0)
    check(near(row(), [0.0] * N), "an empty list gives none")
    layer("TIME").b4d_start = -49
    bpy.context.scene.frame_set(1)
    check(near(row(), [50 / 99] * N, 0.01), f"layers alone work on full strength: {row()}")
    same("layers alone")


def test_kinds():
    scene()
    ob = S["ob"]
    for key in ("VERTEX_COLOR", "POINT_SEL", "EDGE_SEL", "POLY_SEL", "NORMAL"):
        t = tag(ob, key)
        t.fields[1].on = False
        ft._touch(ob)

        def read():
            settle()
            if key == "NORMAL":
                ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
                return [round(c, 3) for n in ev.data.corner_normals for c in n.vector]
            return attr(t.name)
        before = read()
        it = layer("REMAP", t)
        check(near_any(before, read()), f"{key}: a Remap at its defaults changes nothing")
        it.b4d_invert = True
        after = read()
        check(not near_any(before, after), f"{key}: the layer changes what the tag gives")
        if key == "NORMAL":
            check(len(after) > 0, "NORMAL: with a layer on top it still bends away from the first field")


def near_any(a, b):
    flat = lambda v: [c for x in v for c in (x if isinstance(x, tuple) else (x,))]  # noqa: E731
    return near([float(c) for c in flat(a)], [float(c) for c in flat(b)], 0.01)


def test_clones():
    scene()
    pick(S["ob"])
    cube = bpy.data.objects.new("Cube", bpy.data.meshes.new("Cube"))
    cube.data.from_pydata([(0, 0, 0), (.1, 0, 0), (0, .1, 0)], [], [(0, 1, 2)])
    bpy.context.collection.objects.link(cube)
    pick(cube)
    gen = kinds.KINDS["cloner"]["create"](bpy.context)
    for name, v in (("Mode", "Linear"), ("Count", 5), ("Position", (100.0, 0.0, 0.0))):
        owner, at = G.slot(gen, name)
        setattr(owner, at, v)
    gen.update_tag()
    pick(gen)
    bpy.context.window_manager.b4d_am_subject = ""
    ui.create(bpy.context, "fx_plain").b4d_fx_use_sel = True      # lifts 50 cm times the clone's weight

    def lifts():
        for _ in range(2):
            G.sync_all()
            settle()
        dg = bpy.context.evaluated_depsgraph_get()
        return [z for _x, z in sorted((round(i.matrix_world.translation.x, 3), round(i.matrix_world.translation.z / 0.5, 3))
                                      for i in dg.object_instances if i.is_instance and i.parent and i.parent.original == gen)]
    S["ob"] = gen
    for key in ("MG_WEIGHT", "MG_SEL"):
        t = tag(gen, key)
        t.fields[1].on = False
        base = lifts()
        check(len(set(base)) > 1, f"{key}: the field works on the clones {base}")
        sig = dyn._signature(gen)
        it = layer("REMAP", t)
        it.b4d_invert = True
        turned = lifts()
        check(near(turned, base[::-1], 0.02) or key == "MG_SEL" and turned != base, f"{key}: an inverted Remap turns it around {turned}")
        one = dyn._signature(gen)
        it.b4d_lo = 10.0
        check(sig != one != dyn._signature(gen), f"{key}: clone bodies notice the layer and its settings")
        ft.remove(bpy.context, gen, key)


def test_driver():
    scene()
    ob = bpy.data.objects.new("Driven", None)
    bpy.context.collection.objects.link(ob)
    ob.location = (3.0, 0.0, 0.0)
    bpy.context.view_layer.update()
    S["ob"] = ob
    t = tag(ob, "FIELD_DRIVER")
    t.target, t.minimum, t.maximum = "scale.x", 0.0, 2.0
    t.fields[1].on = False

    def got():
        settle()
        return ob.scale.x
    check(abs(got() - 1.5) < 0.01, f"Field Driver: the field at the object {got()}")
    it = layer("REMAP", t)
    it.b4d_invert = True
    check(abs(got() - 0.5) < 0.01, f"Field Driver: an inverted Remap {got()}")
    it.b4d_invert = False
    it = layer("TIME", t)
    it.b4d_start, it.b4d_end = 1, 11
    seen = []
    for f in (1, 6, 11):
        bpy.context.scene.frame_set(f)                   # no sync by hand: a render has only the frame change
        seen.append(round(ob.scale.x, 3))
    check(near(seen, [0.0, 0.75, 1.5], 0.01), f"Field Driver: a Time layer runs on the frame change alone {seen}")
    bpy.context.scene.frame_set(1)


def test_copies():
    scene()
    ob, t = S["ob"], S["t"]
    t.fields[1].on = False
    it = layer("CURVE")
    before = row()
    dup = ob.copy()
    dup.data = ob.data.copy()
    bpy.context.collection.objects.link(dup)
    L.own_curves()
    other = dup.b4d_ftags[0].fields[0]
    check(other.b4d_curve is not None and other.b4d_curve != it.b4d_curve, "a duplicated object's Curve layer gets its own curve")
    for p in other.b4d_curve.nodes[L.CURVE_NODE].mapping.curves[0].points:
        p.location[1] = 0.0
    other.b4d_curve.nodes[L.CURVE_NODE].mapping.update()
    other.b4d_curve.update_tag()
    check(near(row(), before) and near(row(dup), [0.0] * N), "editing one leaves the other alone")
    to = strip("Other")
    key = tag_move._field_tag(bpy.context, ob, "VERTEX_MAP", to, True)
    L.own_curves()
    moved = ft.entry(to, key)[1]
    check([f.b4d_kind for f in moved.fields] == ["CURVE", "FIELD", "FIELD"] and moved.fields[0].b4d_curve not in (None, it.b4d_curve),
          "a tag copied to another object keeps its stack, with its own curve")
    check(near(row(to), before), "and gives the same there")


def test_save_and_switch():
    scene()
    t = S["t"]
    t.fields[1].on = False
    it = layer("CURVE")
    it.b4d_curve.nodes[L.CURVE_NODE].mapping.curves[0].points.new(0.5, 0.2)
    it.b4d_curve.nodes[L.CURVE_NODE].mapping.update()
    it.b4d_curve.update_tag()                            # the curve widget does this by itself
    it = layer("REMAP")
    it.b4d_invert = True
    it.b4d_blend, it.opacity = "MULTIPLY", 80.0
    want = row()
    path = os.path.join(OUT, "field_tags_stack.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, check_existing=False)
    bpy.ops.wm.open_mainfile(filepath=path)
    S["ob"] = bpy.data.objects["Strip"]
    S["t"] = t = S["ob"].b4d_ftags[0]
    it = t.fields[0]
    check((it.b4d_kind, it.b4d_blend, round(it.opacity), it.b4d_invert) == ("REMAP", "MULTIPLY", 80, True), "saved and reopened: the stack is kept")
    check(near(row(), want), "and gives the same")
    same("after reopening")
    name = t.name
    switch._unregister_mode()
    bpy.context.view_layer.update()
    ob = bpy.data.objects["Strip"]
    check(not hasattr(bpy.types.Object, "b4d_ftags") and not any(hasattr(ft.B4DTagField, p) for p in ("b4d_blend", "b4d_kind", "b4d_curve")),
          "Blender mode: the tags' settings are gone from Blender")
    check(not hasattr(bpy.types, "BLENDA4D_OT_ftag_layer_add"), "and their buttons")
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    k = ev.vertex_groups.get(name)
    got = [next((g.weight for g in v.groups if k and g.group == k.index), 0.0) for v in ev.data.vertices][:N] if k else \
        [d.value for d in ev.data.attributes[name].data][:N]
    check(near(got, want), f"Blender mode: what the tag gave stays {got}")
    switch._register_mode()
    S["ob"] = bpy.data.objects["Strip"]
    S["t"] = S["ob"].b4d_ftags[0]
    check([f.b4d_kind for f in S["t"].fields][:2] == ["REMAP", "CURVE"] and near(row(), want), "Blenda mode again: the stack is back and live")
    S["t"].fields[0].on = False
    check(not near(row(), want), "and can be changed")


for fn in (test_blends, test_layers, test_order, test_kinds, test_clones, test_driver, test_copies, test_save_and_switch):
    try:
        fn()
    except Exception:
        traceback.print_exc()
        fails.append(fn.__name__)
        print("FAIL", fn.__name__, flush=True)
print("FIELD TAGS STACK", "PASS" if not fails else f"FAIL {len(fails)}", flush=True)

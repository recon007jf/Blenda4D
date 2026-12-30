# Headless test of the Multi Shader's Fields and Modify Clone modes (moclone_multishader.py). A Linear Cloner of eight
# clones, 1 m apart, over two children (taking turns), and three materials. A Linear field ramps from none at the first
# clone to full at the last, so the material every clone must wear can be worked out by hand: floor(value x 3), at most
# the last (with eight clones none sits on the edge of a step). Checked: both modes, blends, every layer, moving and changing a field live, effectors moving clones into
# the field, the list's buttons, Sort with Modify Clone, clone physics' own field list left alone, copies, the old
# modes' nodes, saving and reopening, and the Blenda 4D | Blender switch.
#   Blender -b --factory-startup --python tools/tests/moclone_multishader_modes_engine.py -- <scratch folder>
import os
import sys
import tempfile
import traceback

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import blenda4d  # noqa: E402,F401
from blenda4d import generators as G, kinds, moclone_fx as fx, switch  # noqa: E402

switch._register_mode()
from blenda4d import moclone_field_layers as L, moclone_fx_ui as ui, moclone_multishader as M  # noqa: E402

OUT = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else tempfile.mkdtemp()
fails = []
SHAPE = {8: "cube", 12: "ico"}
NAMES = ("Red", "Green", "Blue")
N = 8
RAMP = [i / (N - 1) for i in range(N)]
S = {}


def check(ok, msg):
    print("ok  " if ok else "FAIL", msg, flush=True)
    if not ok:
        fails.append(msg)


def clones(gen=None):
    """[(child, material's number)] along the row."""
    gen = gen or S["gen"]
    for _ in range(2):
        G.sync_all()
        bpy.context.view_layer.update()
    out = []
    for i in bpy.context.evaluated_depsgraph_get().object_instances:
        if i.is_instance and i.parent is not None and i.parent.original == gen and i.object.type == "MESH":
            me = i.object.data
            m = me.materials[me.polygons[0].material_index]
            out.append((round(i.matrix_world.translation.x, 3), SHAPE.get(len(me.vertices), "?"), NAMES.index(m.name) if m.name in NAMES else m.name))
    return [(s, m) for _x, s, m in sorted(out)]


def mats(gen=None):
    return [m for _s, m in clones(gen)]


def want(values, n=3):
    return [min(int(min(max(v, 0.0), 1.0) * n + 1e-4), n - 1) for v in values]


def pick(*obs):
    for o in bpy.context.scene.objects:
        o.select_set(o in obs)
    bpy.context.view_layer.objects.active = obs[0]


def setv(gen, name, value):
    owner, attr = G.slot(gen, name)
    setattr(owner, attr, value)
    gen.update_tag()


def ramp(turn=-1.5708):
    """A Linear field along the row, none at the first clone and full at the last (turn the other way: reversed)."""
    pick(S["lone"])
    f = ui.create(bpy.context, "fd_linear")
    f.location, f.rotation_euler, f.b4d_fd_length = (3.5, 0.0, 0.0), (0.0, 0.0, turn), 700.0
    return f


def scene(mode="FIELDS"):
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    for m in list(bpy.data.materials):
        bpy.data.materials.remove(m)
    bpy.context.scene.frame_set(1)
    bpy.context.window_manager.b4d_am_subject = ""
    S["lone"] = bpy.data.objects.new("Lone", None)
    bpy.context.collection.objects.link(S["lone"])
    kids = []
    for name, add in (("A Cube", lambda: bpy.ops.mesh.primitive_cube_add(size=0.2)),
                      ("B Ico", lambda: bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.1))):
        add()
        bpy.context.object.name = name
        kids.append(bpy.context.object)
    pick(*kids)
    S["gen"] = gen = kinds.KINDS["cloner"]["create"](bpy.context)
    for k, v in (("Mode", "Linear"), ("Count", N), ("Position", (100.0, 0.0, 0.0))):
        setv(gen, k, v)
    for n in NAMES:
        bpy.ops.blenda4d.ms_edit(owner=gen.name, what="ADD")
        gen.b4d_ms_list[-1].material = bpy.data.materials.new(n)
    gen.b4d_ms_mode = mode
    return gen


def press(op, **kw):
    return getattr(bpy.ops.blenda4d, op)(name=S["gen"].name, path=M.STACK, **kw)


def test_fields():
    gen = scene()
    check(mats() == [0] * N, "Fields with an empty list: the first material")
    f = ramp()
    check(M._take(gen, f) and not M._take(gen, f), "a field joins the list once")
    got = clones()
    check([m for _s, m in got] == want(RAMP), f"Fields: first to last along the field {got}")
    check([s for s, _m in got] == ["cube", "ico"] * 4, "the children still take turns")
    f.location.x = 7.0
    check(mats() == want([v - 0.5 for v in RAMP]), f"moving the field moves the materials {mats()}")
    f.location.x = 3.5
    f.b4d_fd_invert = True
    check(mats() == want([1 - v for v in RAMP]), "the field's Invert turns them around")
    f.b4d_fd_invert = False
    f.b4d_fd_strength = 50.0
    check(mats() == want([v * .5 for v in RAMP]), "the field's Strength")
    f.b4d_fd_strength = 100.0
    it = gen.b4d_ms_stack.fields[0]
    it.opacity = 50.0
    check(mats() == want([v * .5 for v in RAMP]), "Opacity")
    it.opacity, it.on = 100.0, False
    check(mats() == [0] * N, "the entry off")
    it.on = True
    g = ramp(1.5708)
    M._take(gen, g)
    rules = {"MAX": max, "ADD": lambda x, y: y + x, "SUBTRACT": lambda x, y: y - x, "MULTIPLY": lambda x, y: y * x,
             "MIN": min, "OVER": lambda x, y: x}
    for mode, rule in rules.items():
        gen.b4d_ms_stack.fields[0].b4d_blend = mode
        check(mats() == want([rule(v, 1 - v) for v in RAMP]), f"two fields, {mode}: {mats()}")
    gen.b4d_ms_list[2].material = None
    gen.b4d_ms_stack.fields[0].b4d_blend = "OVER"
    check(mats() == want(RAMP, 2), f"two materials: two steps {mats()}")


def test_layers():
    gen = scene()
    st = gen.b4d_ms_stack
    M._take(gen, ramp())
    check(press("ftag_layer_add", kind="REMAP") == {"FINISHED"} and st.fields[0].b4d_kind == "REMAP" and st.field_index == 0,
          "Add Layer puts a layer on top")
    r = st.fields[0]
    r.b4d_lo, r.b4d_hi = 50.0, 100.0
    check(mats() == want([(v - .5) * 2 for v in RAMP]), f"Remap {mats()}")
    r.b4d_invert = True
    check(mats() == want([1 - max((v - .5) * 2, 0) for v in RAMP]), f"Remap Invert {mats()}")
    r.b4d_invert = False
    press("ftag_layer_add", kind="STEP")
    st.fields[0].b4d_steps = 1
    check(mats() == [0] * (N - 1) + [2], f"Step on top: only full counts {mats()}")
    press("ftag_field_move", index=0, step=1)
    check([x.b4d_kind for x in st.fields] == ["REMAP", "STEP", "FIELD"] and st.field_index == 1, "the arrows move it, and it stays shown")
    press("ftag_field_remove", index=0)
    press("ftag_field_remove", index=0)
    check([x.b4d_kind for x in st.fields] == ["FIELD"] and mats() == want(RAMP), "taken out again: the field alone")
    press("ftag_layer_add", kind="TIME")
    st.fields[0].b4d_start, st.fields[0].b4d_end = 1, 11
    seen = []
    for f in (1, 6, 11):
        bpy.context.scene.frame_set(f)
        seen.append(mats())
    check(seen == [[0] * N, want([v * .5 for v in RAMP]), want(RAMP)], f"Time fades the materials in {seen}")
    press("ftag_field_remove", index=0)
    press("ftag_layer_add", kind="CURVE")
    t = st.fields[0].b4d_curve
    for p in t.nodes[L.CURVE_NODE].mapping.curves[0].points:
        p.location[1] = 1.0
    t.nodes[L.CURVE_NODE].mapping.update()
    t.update_tag()
    check(mats() == [2] * N, f"a flat full Curve: the last material everywhere {mats()}")
    dup = gen.copy()
    bpy.context.collection.objects.link(dup)
    L.own_curves()
    check(dup.b4d_ms_stack.fields[0].b4d_curve not in (None, t), "a copied Cloner gets its own curve")


def test_after_effectors():
    gen = scene()
    M._take(gen, ramp())
    pick(gen)
    e = ui.create(bpy.context, "fx_plain")
    e.b4d_fx_pos = (350.0, 0.0, 0.0)
    check(mats() == want([v + .5 for v in RAMP]), f"the field is read where the effectors put the clones {mats()}")


def test_modify():
    gen = scene("MODIFY")
    check(mats() == [0] * N and not M._modifies(gen), "Modify Clone with no effector: the first material, and the tab says so")
    pick(gen)
    e = ui.create(bpy.context, "fx_plain")
    e.b4d_fx_pos = (0.0, 0.0, 0.0)
    check(not M._modifies(gen), "an effector without Modify Clone does not count")
    e.b4d_fx_modclone_on = True
    check(M._modifies(gen) and mats() == [2] * N, "Modify Clone at 100%: the last material")
    e.b4d_fx_modclone = 50.0
    check(mats() == [1] * N, "at 50%: the middle one")
    e.b4d_fx_modclone = 100.0
    f = ramp()
    ui.add_field(e, f)
    check(mats() == want(RAMP), f"through the effector's field: first to last {mats()}")
    setv(gen, "Clones", "Sort")
    got = clones()
    check([m for _s, m in got] == want(RAMP) and [s for s, _m in got] == ["cube"] * 4 + ["ico"] * 4, f"with Sort: child and material together {got}")
    M._take(gen, ramp(1.5708))
    gen.b4d_ms_mode = "FIELDS"
    got = clones()
    check([m for _s, m in got] == want(RAMP[::-1]) and [s for s, _m in got] == ["cube"] * 4 + ["ico"] * 4, f"Fields with Sort: each on its own {got}")


def test_lists_apart():
    gen = scene()
    f = ramp()
    ui.add_field(gen, f)                                  # the Cloner's other list: when its clone physics starts
    check(not len(gen.b4d_ms_stack.fields) and mats() == [0] * N, "the fields that start the physics do not colour the clones")
    M._take(gen, f)
    check(len(gen.b4d_field_list) == 1 and mats() == want(RAMP), "and each list keeps its own")

    class WM:
        b4d_am_tab, b4d_am_subject = "MULTISHADER", ""

    class C:
        window_manager = WM
    g = bpy.data.objects.new("G", None)
    g["b4d_type"] = "fd_box"
    M.new_field(C, g, [gen])
    check(gen.b4d_ms_stack.fields[-1].obj == g, "a field made on the tab joins its list")
    WM.b4d_am_tab = "EFFECTORS"
    h = bpy.data.objects.new("H", None)
    h["b4d_type"] = "fd_box"
    M.new_field(C, h, [gen])
    check(all(x.obj != h for x in gen.b4d_ms_stack.fields), "one made on another tab does not")


def test_old_modes():
    gen = scene("ITERATE")
    old = M.signature(gen)
    check(old == ["ms:Red,Green,Blue"], "Iterate, Random and Along keep the signature they had: no rebuild of older files")
    was = {}
    for m in ("ITERATE", "RANDOM", "ALONG"):
        gen.b4d_ms_mode = m
        was[m] = mats()
    check(was["ITERATE"] == [0, 1, 2, 0, 1, 2, 0, 1] and was["ALONG"] == sorted(was["ALONG"]), f"the old modes {was}")
    M._take(gen, ramp())
    gen.b4d_ms_mode = "FIELDS"
    check(M.signature(gen) != old and mats() == want(RAMP), "going to Fields builds its nodes")
    for m in was:
        gen.b4d_ms_mode = m
        check(mats() == was[m] and M.signature(gen) == old, f"back to {m}: as it was")


def test_save_and_switch():
    gen = scene()
    M._take(gen, ramp())
    press("ftag_layer_add", kind="REMAP")
    gen.b4d_ms_stack.fields[0].b4d_invert = True
    kept = mats()
    check(kept == want([1 - v for v in RAMP]), "a list to save")
    path = os.path.join(OUT, "multishader_modes.blend")
    name = gen.name
    bpy.ops.wm.save_as_mainfile(filepath=path, check_existing=False)
    bpy.ops.wm.open_mainfile(filepath=path)
    S["gen"] = gen = bpy.data.objects[name]
    check(gen.b4d_ms_mode == "FIELDS" and [f.b4d_kind for f in gen.b4d_ms_stack.fields] == ["REMAP", "FIELD"] and mats() == kept,
          "saved and reopened: the same list and materials")
    S["gen"] = gen = bpy.data.objects[name]
    switch._unregister_mode()
    check(not any(hasattr(bpy.types.Object, p) for p in ("b4d_ms_mode", "b4d_ms_stack")) and not hasattr(M.B4DShaderField, "b4d_blend")
          and not ui.FIELD_HOMES, "Blender mode: settings and hooks gone")
    bpy.context.view_layer.update()
    got = []
    for i in bpy.context.evaluated_depsgraph_get().object_instances:
        if i.is_instance and i.parent is not None and i.parent.original == gen and i.object.type == "MESH":
            me = i.object.data
            got.append((round(i.matrix_world.translation.x, 3), NAMES.index(me.materials[me.polygons[0].material_index].name)))
    check([m for _x, m in sorted(got)] == kept, f"Blender mode: the clones keep their materials {sorted(got)}")
    switch._register_mode()
    S["gen"] = bpy.data.objects[name]
    check(mats() == kept, "Blenda mode again: the same")
    S["gen"].b4d_ms_stack.fields[0].on = False
    check(mats() == want(RAMP), "and live")


for t in (test_fields, test_layers, test_after_effectors, test_modify, test_lists_apart, test_old_modes, test_save_and_switch):
    try:
        t()
    except Exception:
        traceback.print_exc()
        fails.append(t.__name__)
        print("FAIL", t.__name__, flush=True)
print("MULTI SHADER MODES RESULT", "PASS" if not fails else f"FAIL {len(fails)}", flush=True)

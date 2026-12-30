# Headless test of moclone_cache.py on the MoClone generators other than the Cloner: Matrix, Fracture, Voronoi
# Fracture, MoInstance, MoSpline and MoText. Each is made from a cube, with a Plain effector whose lift is keyframed
# from 0 (frame 1) to 100 cm (frame 11). For each: the Cache tab is there, the lift is live, Bake keeps it after the
# effector is turned off, Clear brings the live result back, and a custom range keeps only its frames (after it the
# last baked frame stays). Then: a rebuild leaves the cache behind, a MoText bakes all its Bake nodes and a saved copy
# keeps them after reopening, a cache recorded by the Cloner-only version still reads as cached, and switching Blenda
# mode off keeps what was baked.
#   Blender -b --factory-startup --python tools/tests/moclone_gens_cache_engine.py -- <scratch folder>
import os
import sys
import traceback

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
OUT = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else os.path.join(ROOT, "..", "scratch")
import blenda4d  # noqa: E402,F401
from blenda4d import generators as G, kinds, moclone_fx as fx, switch  # noqa: E402

switch._register_mode()
from blenda4d import moclone_cache as C, moclone_fx_ui as ui  # noqa: E402

KINDS = ("matrix", "fracture", "voronoi", "moinstance", "mospline", "motext")
fails = []
S = {}


def check(ok, msg):
    if not ok:
        fails.append(msg)
        print("FAIL", msg, flush=True)
    else:
        print("ok  ", msg, flush=True)


def gen():
    return bpy.data.objects[S["gen"]]


def eff():
    return bpy.data.objects[S["eff"]]


def top(frame):
    """The highest point (m) of what the generator makes at a frame: its mesh or curve, and its instances."""
    sc = bpy.context.scene
    sc.frame_set(frame)
    for _ in range(2):
        G.sync_all()
        bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    g = gen()
    ev = g.evaluated_get(dg)
    zs = [(ev.matrix_world @ Vector(c)).z for c in ev.bound_box]
    geom = ev.evaluated_geometry()                                    # kept while its curves are read
    curves = geom.curves                                              # a curve (MoSpline)
    if curves is not None:
        zs += [(ev.matrix_world @ p.vector).z for p in curves.attributes["position"].data]
    zs += [i.matrix_world.translation.z for i in dg.object_instances
           if i.is_instance and i.parent is not None and i.parent.original == g and i.object.type != "CURVE"]
    return round(max(zs), 4) if zs else None


def scene(kind):
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, 20
    sc.frame_set(1)
    bpy.ops.mesh.primitive_cube_add(size=0.5)
    cube = bpy.context.object
    for o in sc.objects:
        o.select_set(o == cube)
    bpy.context.view_layer.objects.active = cube
    g = kinds.KINDS[kind]["create"](bpy.context)
    for o in sc.objects:
        o.select_set(o == g)
    bpy.context.view_layer.objects.active = g
    e = ui.create(bpy.context, "fx_plain")
    for f, v in ((1, 0.0), (11, 100.0)):
        e.b4d_fx_pos = (0.0, v, 0.0)
        e.keyframe_insert("b4d_fx_pos", index=1, frame=f)
    for fc in e.animation_data.action.layers[0].strips[0].channelbags[0].fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
    ui._restructure(None, bpy.context)
    S.update(gen=g.name, eff=e.name, kind=kind)
    return g, e


def bake():
    return bpy.ops.blenda4d.clone_cache_bake(owner=S["gen"])


def near(a, b, tol=2e-3):
    return a is not None and b is not None and abs(a - b) < tol


def test_registered():
    check(all(C.TAB in kinds.KINDS[k]["tabs"] for k in KINDS + ("cloner",)) and C.effected_step in fx.EFFECTED
          and C.signature in fx.GEN_SIG, "every MoClone generator with effectors has a Cache tab, and the hooks are in place")
    check(C.TAB not in kinds.KINDS["tracer"]["tabs"], "the Tracer (no effectors) has no Cache tab")


def test_kind(kind):
    g, e = scene(kind)
    live = {f: top(f) for f in (1, 6, 8, 11, 15)}
    rise = None if live[1] is None or live[11] is None else live[11] - live[1]
    check(rise is not None and abs(rise - 1.0) < 0.02 and near(live[6] - live[1], 0.5, 0.02),
          f"{kind}: live, the effector lifts it by 0.5 m at frame 6 and 1 m at frame 11 ({live})")
    sig = fx.signature(g)
    check(bake() == {"CANCELLED"}, f"{kind}: Bake does nothing while the Cache is off")
    g.b4d_cache_on = True
    check(fx.signature(g) != sig and C.cached(g) is None and near(top(6), live[6]),
          f"{kind}: Cache on, nothing baked: still live")
    check(bake() == {"FINISHED"} and C.cached(g) == (1, 20), f"{kind}: Bake keeps frames 1 to 20 ({C.cached(g)})")
    e.b4d_fx_pos_on = False                                  # live, nothing would rise now
    got = {f: top(f) for f in (1, 6, 11, 15)}
    check(all(near(got[f], live[f]) for f in got), f"{kind}: the effector off, baked frames keep the lift ({got})")
    bpy.ops.blenda4d.clone_cache_clear(owner=g.name)
    check(C.cached(g) is None and near(top(6), live[1]), f"{kind}: Clear, live again (no lift: {top(6)})")
    e.b4d_fx_pos_on = True
    g.b4d_cache_scene = False
    g.b4d_cache_start, g.b4d_cache_end = 1, 8
    bake()
    e.b4d_fx_pos_on = False
    check(C.cached(g) == (1, 8) and near(top(6), live[6]) and near(top(15), live[8]),
          f"{kind}: a range of 1 to 8 keeps them, after it frame 8 stays ({top(6)}, {top(15)})")


def test_rebuild():
    g, e = scene("fracture")
    g.b4d_cache_on = True
    bake()
    e.b4d_fx_pos_on = False
    before = top(6)
    for o in bpy.context.scene.objects:
        o.select_set(o == g)
    bpy.context.view_layer.objects.active = g
    ui.create(bpy.context, "fx_plain").b4d_fx_pos_on = False           # another effector: the nodes are rebuilt
    ui._restructure(None, bpy.context)
    check(C.cached(g) is None and not near(top(6), before), "a rebuild leaves the cache behind: live again")


def test_motext_save():
    g, e = scene("motext")
    g.b4d_cache_on = True
    _mod, bks = C.bakes_of(g)
    check(len(bks) == 2 and {b.node.name for b in bks} == {C.NODE, C.NODE + " 2"},
          f"a MoText with effectors on two levels has two Bake nodes ({[b.node.name for b in bks]})")
    want = top(6)
    bake()
    e.b4d_fx_pos_on = False
    check(C.cached(g) == (1, 20) and near(top(6), want), "Bake fills them all: the MoText keeps its lift")
    path = os.path.join(OUT, "moclone_gens_cache_copy.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    bpy.ops.wm.open_mainfile(filepath=path)
    check(C.cached(gen()) == (1, 20) and near(top(6), want), f"reopened copy: the MoText's cache is still there ({top(6)})")


def test_old_record():
    g, e = scene("matrix")
    g.b4d_cache_on = True
    bake()
    _mod, bks = C.bakes_of(g)
    a, b = g[C.DONE]
    del g[C.IDS]
    g[C.DONE] = [bks[0].bake_id, a, b]                       # as the Cloner-only version wrote it
    check(C.cached(g) == (1, 20), "a cache recorded by the earlier version still reads as cached")


def test_switch():
    g, e = scene("voronoi")
    g.b4d_cache_on = True
    bake()
    e.b4d_fx_pos_on = False
    want = top(6)
    switch._unregister_mode()
    check(C.effected_step not in fx.EFFECTED and not hasattr(bpy.types.Object, "b4d_cache_on")
          and all(C.TAB not in kinds.KINDS.get(k, {"tabs": []})["tabs"] for k in KINDS),
          "Blenda mode off: no Cache tabs, hook or settings")
    bpy.context.scene.frame_set(6)
    bpy.context.view_layer.update()
    ev = g.evaluated_get(bpy.context.evaluated_depsgraph_get())
    z = round(max((ev.matrix_world @ Vector(c)).z for c in ev.bound_box), 4)
    check(near(z, want), f"Blenda mode off: the baked pieces still play ({z})")
    switch._register_mode()
    check(kinds.KINDS["voronoi"]["tabs"].count(C.TAB) == 1 and C.cached(g) == (1, 20) and near(top(6), want),
          "on again: the tab once, the same cache")


tests = [test_registered] + [(lambda k: lambda: test_kind(k))(k) for k in KINDS] + [test_rebuild, test_old_record, test_switch, test_motext_save]
for t in tests:
    try:
        t()
    except Exception:
        traceback.print_exc()
        fails.append("exception in " + getattr(t, "__name__", "test"))
print("MOCLONE GENS CACHE RESULT", "PASS" if not fails else f"FAIL {len(fails)}: {fails}", flush=True)

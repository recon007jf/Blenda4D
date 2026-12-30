# Headless test of moclone_cache.py: a Cloner keeps its clones frame by frame. A Linear Cloner of three clones and a
# Plain effector whose lift is keyframed from 0 (frame 1) to 100 cm (frame 11). After Bake, the effector is turned
# off: cached frames must still show the baked lift, frames after a custom range keep its last baked
# frame, Clear brings the live clones back, the range settings change what is kept, a saved copy keeps its
# cache after reopening, a rebuild leaves the cache behind, and switching Blenda mode off keeps the clones.
#   Blender -b --factory-startup --python tools/tests/moclone_cache_engine.py -- <scratch folder>
import os
import sys
import traceback

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
OUT = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else os.path.join(ROOT, "..", "scratch")
import blenda4d  # noqa: E402,F401
from blenda4d import generators as G, kinds, moclone_fx as fx, switch  # noqa: E402

switch._register_mode()
from blenda4d import moclone_cache as C, moclone_fx_ui as ui, moclone_nodes as mn  # noqa: E402

fails = []
S = {}


def check(ok, msg):
    if not ok:
        fails.append(msg)
        print("FAIL", msg, flush=True)
    else:
        print("ok  ", msg, flush=True)


def lift(frame):
    """The first clone's height (m) at a frame."""
    sc = bpy.context.scene
    sc.frame_set(frame)
    for _ in range(2):
        G.sync_all()
        bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    gen = bpy.data.objects[S["gen"]]
    pts = sorted((round(i.matrix_world.translation.x, 3), round(i.matrix_world.translation.z, 4)) for i in dg.object_instances
                 if i.is_instance and i.parent is not None and i.parent.original == gen)
    return pts[0][1] if pts else None


def gen():
    return bpy.data.objects[S["gen"]]


def eff():
    return bpy.data.objects[S["eff"]]


def setv(g, name, value):
    owner, attr = G.slot(g, name)
    setattr(owner, attr, value)
    g.update_tag()


def scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, 20
    bpy.ops.mesh.primitive_cube_add(size=0.2)
    cube = bpy.context.object
    for o in sc.objects:
        o.select_set(o == cube)
    bpy.context.view_layer.objects.active = cube
    g = kinds.KINDS["cloner"]["create"](bpy.context)
    setv(g, "Mode", "Linear")
    setv(g, "Count", 3)
    setv(g, "Position", (100.0, 0.0, 0.0))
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
    S.update(gen=g.name, eff=e.name)
    return g, e


def bake():
    return bpy.ops.blenda4d.clone_cache_bake(owner=S["gen"])


def test_registered():
    check(C.TAB in kinds.KINDS["cloner"]["tabs"] and C.effected_step in fx.EFFECTED and C.signature in fx.GEN_SIG,
          "the Cloner has a Cache tab and the hooks are in place")


def test_cache():
    g, e = scene()
    live = {f: lift(f) for f in (1, 6, 11, 15)}
    check(abs(live[6] - 0.5) < 1e-3 and abs(live[11] - 1.0) < 1e-3, f"live: the lift follows the keys: {live}")
    sig = fx.signature(g)
    check(bake() == {"CANCELLED"}, "Bake does nothing while the Cache is off")
    g.b4d_cache_on = True
    check(fx.signature(g) != sig, "the Cache switch changes the Cloner's nodes")
    check(abs(lift(6) - live[6]) < 1e-3, "Cache on, nothing baked: the clones are live")
    check(C.cached(g) is None, "nothing cached yet")
    check(bake() == {"FINISHED"} and C.cached(g) == (1, 20), f"Bake with Scene Range keeps frames 1 to 20: {C.cached(g)}")
    e.b4d_fx_pos_on = False                                # live, the clones would not lift at all
    check(all(abs(lift(f) - live[f]) < 1e-3 for f in (1, 6, 11, 15)), "the effector off: cached frames keep the baked lift")
    bpy.ops.blenda4d.clone_cache_clear(owner=g.name)
    check(C.cached(g) is None and abs(lift(6)) < 1e-3, "Clear: the clones are live again (no lift)")
    e.b4d_fx_pos_on = True
    g.b4d_cache_scene = False
    g.b4d_cache_start, g.b4d_cache_end = 1, 8
    bake()
    check(C.cached(g) == (1, 8), f"a custom range keeps frames 1 to 8: {C.cached(g)}")
    e.b4d_fx_pos_on = False
    check(abs(lift(6) - live[6]) < 1e-3, "inside the custom range: baked")
    last = lift(8)
    after = lift(15)
    check(abs(last - 0.7) < 1e-3 and abs(after - last) < 1e-3, f"after the range: the last baked frame stays ({after})")
    g.b4d_cache_start, g.b4d_cache_end = 1, 4
    bake()
    check(C.cached(g) == (1, 4) and abs(lift(6) - live[6]) > 1e-3, "a shorter range: frame 6 is no longer the baked lift")


def test_save_reload():
    g, e = scene()
    g.b4d_cache_on = True
    bake()
    e.b4d_fx_pos_on = False
    want = lift(6)
    path = os.path.join(OUT, "moclone_cache_copy.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    bpy.ops.wm.open_mainfile(filepath=path)
    check(C.cached(gen()) == (1, 20), f"reopened copy: the cache is still there: {C.cached(gen())}")
    check(abs(lift(6) - want) < 1e-3 and abs(want - 0.5) < 1e-3, f"reopened copy: the baked lift at frame 6 ({lift(6)})")


def test_rebuild():
    g, e = scene()
    g.b4d_cache_on = True
    bake()
    e.b4d_fx_pos_on = False
    check(abs(lift(6) - 0.5) < 1e-3, "baked lift before the rebuild")
    for o in bpy.context.scene.objects:
        o.select_set(o == g)
    bpy.context.view_layer.objects.active = g
    ui.create(bpy.context, "fx_plain").b4d_fx_pos_on = False           # another effector: the nodes are rebuilt
    ui._restructure(None, bpy.context)
    l6 = lift(6)
    check(C.cached(g) is None and abs(l6) < 1e-3, f"a rebuild leaves the cache behind: live again ({l6})")


def test_switch():
    g, e = scene()
    g.b4d_cache_on = True
    bake()
    e.b4d_fx_pos_on = False
    want = lift(6)
    switch._unregister_mode()
    check(C.TAB not in kinds.KINDS.get("cloner", {"tabs": []})["tabs"] and C.effected_step not in fx.EFFECTED and not hasattr(bpy.types.Object, "b4d_cache_on"),
          "Blenda mode off: no Cache tab, hooks or settings")
    bpy.context.scene.frame_set(6)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    pts = sorted((round(i.matrix_world.translation.x, 3), i.matrix_world.translation.z) for i in dg.object_instances
                 if i.is_instance and i.parent is not None and i.parent.original == g)
    check(pts and abs(pts[0][1] - want) < 1e-3, "Blenda mode off: the cached clones still play")
    switch._register_mode()
    check(kinds.KINDS["cloner"]["tabs"].count(C.TAB) == 1 and C.cached(g) == (1, 20), "on again: the tab once, the cache kept")
    check(abs(lift(6) - want) < 1e-3, "on again: the same clones")


for t in (test_registered, test_cache, test_rebuild, test_switch, test_save_reload):
    try:
        t()
    except Exception:
        traceback.print_exc()
        fails.append("exception in " + t.__name__)
print("MOCLONE CACHE RESULT", "PASS" if not fails else f"FAIL {len(fails)}: {fails}", flush=True)

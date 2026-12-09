# Headless test: Variations record particle settings like any other object's. Each variation keeps its own emitter,
# force and group settings, switching re-runs the particles with them, and Blenda's own bookkeeping on particle
# objects (rebuild signatures, objects shown by particles, push bodies) is never recorded as a change.
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/particles_variations.py
import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from blenda4d import bars, kinds, managers, menus, particles, variations as V  # noqa: E402

FAIL = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def tick():
    bpy.context.view_layer.update()
    V.sweep()


def make(kind):
    before = set(bpy.data.objects)
    bpy.ops.blenda4d.add_kind(kind=kind)
    return [o for o in bpy.data.objects if o not in before]


def play_to(frame):
    sc = bpy.context.scene
    for f in range(0, frame + 1):
        sc.frame_set(f)


def cloud(grp):
    geo = grp.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()
    pc = geo.pointcloud
    if pc is None:
        return 0, 0.0
    sp = [d.vector.length for d in pc.attributes["velocity"].data]
    return len(sp), (sum(sp) / len(sp) if sp else 0.0)


def changed_paths(sc, uid):
    return sorted(V.changes(V.find(sc, uid)).keys())


def main():
    menus.register(); bars.register(); managers.register()
    bpy.utils.register_class(kinds.BLENDA4D_OT_add_kind)
    particles.register(); V.register()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    sc = bpy.context.scene
    sc.render.fps = 30
    sc.frame_start, sc.frame_end = 0, 250
    em = next(o for o in make("pt_emitter") if particles.kind(o) == particles.EMITTER)
    grp = em.b4d_pe_group
    saved_shape, em_name = em.b4d_pe_shape, em.name
    em.b4d_pe_per, em.b4d_pe_rate, em.b4d_pe_speed, em.b4d_pe_spread = "SECOND", 300.0, 100.0, 0.0
    tick()
    play_to(20)
    n0, s0 = cloud(grp)
    check(n0 > 150 and abs(s0 - 1.0) < 0.01, f"Default: about 200 particles at 1 m/s ({n0}, {s0:.2f})")

    V.ensure(sc)
    fast = V.new(sc, name="Fast")
    V.activate(sc, fast)
    sc.b4d_var_record = True
    V.refresh()
    sc.frame_set(0)
    em.b4d_pe_speed = 300.0
    em.b4d_pe_rate = 900.0
    em.b4d_pe_shape = "SPHERE"
    grp.b4d_pg_draw = "TICKS"
    tick()
    keys = changed_paths(sc, fast)
    words = " ".join(keys)
    for p in ("b4d_pe_speed", "b4d_pe_rate", "b4d_pe_shape", "b4d_pg_draw"):
        check(p in words, f"Fast records {p}")
    junk = [k for k in keys if any(x in k for x in ("_sig", "b4d_pt_carried", "b4d_push", "b4d_baked", "hide_render",
                                                     "display_type", "modifiers["))]
    check(not junk, f"Fast records none of Blenda's own bookkeeping ({junk})")

    play_to(20)
    n1, s1 = cloud(grp)
    check(n1 > 2.5 * n0 and abs(s1 - 3.0) < 0.03, f"Fast: about 3 times as many particles at 3 m/s ({n1}, {s1:.2f})")

    # an object carried by the emitter under Fast: hiding it is Blenda's doing, not a change of the variation
    bpy.ops.mesh.primitive_cube_add(size=0.05)
    cube = bpy.context.object
    cube.parent = em
    tick()
    particles.sync(sc)
    tick()
    keys = changed_paths(sc, fast)
    mine = [k for k in keys if k.split("\t")[0] == V.ref_of(cube)]
    check(cube.hide_render and not mine, f"the carried cube is hidden by particles, and that is not recorded ({mine})")
    cube.parent = None
    particles.sync(sc)
    tick()
    bpy.data.objects.remove(cube)
    tick()

    V.activate(sc, V.DEFAULT)
    check((em.b4d_pe_speed, em.b4d_pe_rate, em.b4d_pe_shape, grp.b4d_pg_draw) == (100.0, 300.0, saved_shape, "DOTS"),
          f"Default puts the settings back ({em.b4d_pe_speed}, {em.b4d_pe_rate}, {em.b4d_pe_shape}, {grp.b4d_pg_draw})")
    play_to(20)
    n2, s2 = cloud(grp)
    check(abs(n2 - n0) <= 2 and abs(s2 - 1.0) < 0.01, f"Default plays as before ({n2}, {s2:.2f})")
    check(grp.get("b4d_pt_sig") and "draw:DOTS" in str(list(grp["b4d_pt_sig"])), "the group is rebuilt for Dots")

    V.activate(sc, fast)
    play_to(20)
    n3, s3 = cloud(grp)
    check(abs(n3 - n1) <= 3 and abs(s3 - 3.0) < 0.03 and grp.b4d_pg_draw == "TICKS", f"back to Fast plays fast again ({n3}, {s3:.2f})")

    # switching at a later frame: the shown particles follow at once, as for any edit
    sc.frame_set(20)
    V.activate(sc, V.DEFAULT)
    bpy.context.view_layer.update()
    n4, s4 = cloud(grp)
    print(f"     switched to Default at frame 20 without replaying: {n4} particles at {s4:.2f} m/s", flush=True)
    em.b4d_pe_speed = 150.0
    bpy.context.view_layer.update()
    n5, s5 = cloud(grp)
    print(f"     (an ordinary edit at frame 20, for comparison: {n5} particles at {s5:.2f} m/s)", flush=True)
    em.b4d_pe_speed = 100.0

    # Blenda's own notes on particle objects stay out of variations
    V.activate(sc, fast)
    V.refresh()
    for k in particles.BOOKKEEPING - {"b4d_pt_carried"}:    # (that one is the carried objects', tested above)
        grp[k] = 1
    tick()
    keys = changed_paths(sc, fast)
    check(not any(k.split("\t")[1].strip('[]"') in particles.BOOKKEEPING for k in keys), f"bake and push notes are not recorded ({keys})")
    for k in particles.BOOKKEEPING:
        grp.pop(k, None)
    tick()
    grp["b4d_baked"], grp["b4d_baked_var"] = True, "Fast"
    check(particles._variation_name(sc) == "Fast", "a bake made in Fast is marked as Fast's")
    V.activate(sc, V.DEFAULT)
    check(particles._variation_name(sc) == "" and grp.get("b4d_baked_var") == "Fast",
          "in Default the group page can warn that its bake was made in Fast")
    grp.pop("b4d_baked", None); grp.pop("b4d_baked_var", None)

    # save + reopen keeps the particle changes
    path = os.path.join(os.environ.get("B4D_OUT", "/tmp"), "pt_var.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    sc = bpy.context.scene
    em = bpy.data.objects[em_name]
    fast_uid = next(v.uid for v in V.items(sc) if v.name == "Fast")
    V.activate(sc, fast_uid)
    check(em.b4d_pe_speed == 300.0 and em.b4d_pe_rate == 900.0, "after save and reopen, Fast still has its emitter settings")
    print("PARTICLE VARIATIONS", "PASSED" if not FAIL else f"FAILED {len(FAIL)}: {FAIL}", flush=True)


try:
    main()
except Exception:
    import traceback
    traceback.print_exc()
    print("PARTICLE VARIATIONS CRASHED", flush=True)
sys.stdout.flush()
os._exit(0)

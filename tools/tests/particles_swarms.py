# Headless test of the Birds Flocking and School of Fish presets, and of swapping a preset's stand-in for your own
# model. Each flock is checked against its real-world reference (starling murmuration; sardine bait ball): it lines
# up, cruises near its Speed and keeps its spacing; dropped on a spline it follows the spline; its particles show the
# stand-in until a model of the user's is dragged onto the effect (or picked as Model), and the stand-in comes back
# when that model is taken out.
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/particles_swarms.py
import math
import os
import sys
import time

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from blenda4d import assets, assets_library as lib, bars, kinds, managers, menus, particles  # noqa: E402
from blenda4d import particles_presets as presets  # noqa: E402

FAIL = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)


def drop(name, target=None, at=(0.0, 0.0, 10.0)):
    a = lib.find(f"{presets.LIBRARY}|{presets.TYPE}|{name}")
    check(a is not None and a["catalog"] == presets.FOLDER, f"{name} is an Asset Browser entry under Presets/Particles")
    return assets.place(bpy.context, a, location=at, target=target)


def play(grp, frame):
    t = time.time()
    for f in range(1, frame + 1):
        bpy.context.scene.frame_set(f)
    ev = grp.evaluated_get(bpy.context.evaluated_depsgraph_get())
    geo = ev.evaluated_geometry()                     # (held: the point cloud lives as long as it does)
    pc = geo.pointcloud
    m = ev.matrix_world
    pos = [m @ Vector(p.vector) for p in pc.attributes["position"].data]
    vel = [m.to_3x3() @ Vector(p.vector) for p in pc.attributes["velocity"].data]
    return pos, vel, (time.time() - t) / frame


def flock_checks(label, root, frame, nn_lo, nn_hi):
    grp, fl = presets.part(root, "group"), presets.part(root, "flock")
    pos, vel, spf = play(grp, frame)
    n = len(pos)
    order = sum(vel, Vector()).length / sum(v.length for v in vel)
    speed = sum(v.length for v in vel) / n
    near = sorted(min((p - q).length for q in pos if q is not p) for p in pos[:200])[100]
    want = fl.b4d_fl_speed * 0.01
    print(f"     {label}: {n} at frame {frame}, {spf * 1000:.0f} ms a frame", flush=True)
    check(order > 0.85, f"{label} line up and travel together (heading order {order:.2f}; 1 is all one way)")
    check(abs(speed - want) < 0.25 * want, f"{label} cruise near Speed ({speed:.2f} m/s, Speed {want:.2f})")
    check(nn_lo <= near <= nn_hi, f"{label} keep the reference's spacing: median nearest {near:.2f} m (reference {nn_lo}-{nn_hi})")
    return pos, vel


def names_clean(root):
    bad = [o.name for o in [root, *root.children_recursive] if o.name.endswith((".001", ".002"))]
    check(not bad, f"{root.name}: no Blender-numbered names among its parts ({bad or 'none'})")


def birds():
    clear()
    root = drop("Birds Flocking")
    names_clean(root)
    src, grp = presets.part(root, "source"), presets.part(root, "group")
    stand = next((c for c in src.children if c.get("b4d_standin")), None)
    check(stand is not None, "the flock comes with a stand-in bird under its emitter")
    check(particles.carried(src) == [stand], "its particles show the stand-in bird")
    check([k for k, _o in particles.stages_of(grp, bpy.context.scene)] == ["pt_emitter", "pt_flock", "pt_followspline"],
          "its group: emitter, Flock, Follow Spline")
    # starling murmurations: about 1 m to the nearest bird (Ballerini et al. 2008: 0.7 to 1.5 m)
    pos, vel = flock_checks("the birds", root, 150, 0.6, 1.6)
    mid = sum(pos, Vector()) / len(pos)
    ext = [max(abs((p - mid)[i]) for p in pos) for i in range(3)]
    print(f"     flock extent (half, m): x {ext[0]:.1f}  y {ext[1]:.1f}  z {ext[2]:.1f}", flush=True)
    return root


def fish():
    clear()
    root = drop("School of Fish")
    names_clean(root)
    src = presets.part(root, "source")
    check(any(c.get("b4d_standin") for c in src.children), "the school comes with a stand-in fish")
    # schooling fish: under a body length to the nearest (~20 cm fish: 0.1 to 0.25 m)
    flock_checks("the fish", root, 150, 0.08, 0.3)
    return root


def spline():
    clear()
    bpy.ops.curve.primitive_bezier_circle_add(radius=6, location=(0, 0, 2))
    circ = bpy.context.active_object
    root = drop("School of Fish", target=circ, at=(6.0, 0.0, 2.0))
    fs = presets.part(root, "path")
    check(fs.b4d_fs_spline == circ, "dropped on a spline, the school follows that spline")
    check(root.b4d_fx_attach is None, "and is not attached to it as a model")
    fs.b4d_fs_speed = presets.part(root, "flock").b4d_fl_speed = 200.0
    fs.b4d_pf_response = 90.0
    particles.sync(bpy.context.scene)
    pos, vel, _spf = play(presets.part(root, "group"), 240)
    n = len(pos)
    rel = [p - Vector((0, 0, 2)) for p in pos]
    tangent = sum(abs(v.normalized().dot(Vector((-r.y, r.x, 0)).normalized())) for r, v in zip(rel, vel) if v.length and r.xy.length) / n
    d = sorted(math.hypot(r.xy.length - 6.0, r.z) for r in rel)
    check(tangent > 0.85, f"the fish swim along the circle ({tangent:.2f}; 1 is exactly along)")
    check(d[int(n * 0.9)] < 1.5, f"and stay near it: 90% within {d[int(n * 0.9)]:.2f} m")


def swap():
    clear()
    root = drop("Birds Flocking")
    src = presets.part(root, "source")
    stand = next(c for c in src.children if c.get("b4d_standin"))
    sc = bpy.context.scene
    check(stand.hide_render and stand.display_type == "WIRE", "the stand-in itself is a wireframe guide, out of renders")
    bpy.ops.mesh.primitive_monkey_add(location=(5, 5, 0))
    mine = bpy.context.active_object
    # a drag onto the top object in the Object Manager parents it there
    mw = mine.matrix_world.copy()
    mine.parent = root
    mine.matrix_world = mw
    particles.sync(sc)
    check(particles.carried(src) == [mine], "a model dragged onto the effect replaces the stand-in")
    check(stand.hide_viewport, "the stand-in hides while it is replaced")
    check(mine.hide_render and mine.display_type == "WIRE", "the user's model becomes the guide (wireframe, out of renders)")
    check("shows " + mine.name in "|".join(particles._signature(presets.part(root, "group"),
                                                                particles.stages_of(presets.part(root, "group"), sc))),
          "the flock is rebuilt to show it")
    mine.parent = None
    particles.sync(sc)
    check(particles.carried(src) == [stand] and not stand.hide_viewport, "taken out again: the stand-in is back")
    check(not mine.hide_render and mine.display_type != "WIRE", "and the user's model looks as it did")
    # dropped onto the emitter itself
    mine.parent = src
    particles.sync(sc)
    check(particles.carried(src) == [mine], "a model dragged onto the emitter replaces the stand-in too")
    mine.parent = None
    # the Model field
    root.b4d_fx_model = mine
    check(mine.parent == root and particles.carried(src) == [mine], "picking a Model puts it under the effect and shows it")
    check((mine.matrix_world.translation - Vector((5, 5, 0))).length < 1e-4, "the model stays where it was in the world")
    root.b4d_fx_model = None
    check(mine.parent is None and particles.carried(src) == [stand], "clearing Model gives the stand-in back")
    import inspect
    check("@model" in inspect.getsource(presets.page), "the effect page has the Model row")


def main():
    menus.register(); bars.register(); managers.register()
    bpy.utils.register_class(kinds.BLENDA4D_OT_add_kind)
    particles.register()
    presets.register()
    bpy.context.scene.render.fps = 24
    birds()
    fish()
    spline()
    swap()
    print("PARTICLE SWARMS", "PASSED" if not FAIL else f"FAILED {len(FAIL)}: {FAIL}", flush=True)


try:
    main()
except Exception:
    import traceback
    traceback.print_exc()
    print("PARTICLE SWARMS CRASHED", flush=True)
sys.stdout.flush()
os._exit(0)

# Headless test of the Light Streak presets (streak_presets.py): each preset drops in and lays its glowing boxes along a
# path, Travel moves them and is keyframed, Length runs past the path's end, strands add boxes, a linked copy (Alt+D) keeps
# its own colour and travel, dropping on a spline uses that spline, every page row changes the result, it renders in
# Cycles and EEVEE, and the saved file plays the same in plain Blender (no Blenda, no drivers, no handlers).
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/streak_presets_engine.py
import json
import os
import subprocess
import sys
import tempfile
import time

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from blenda4d import streak_presets as S  # noqa: E402

FAIL = []
TMP = tempfile.mkdtemp(prefix="b4d_streaks_")


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def fresh():
    bpy.ops.wm.read_homefile(use_empty=True)
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, 100
    return sc


def boxes(ob):
    """(count, centre, mean colour, total glow, shape) of the streak's evaluated boxes; shape sums their sizes and how
    far they are from their centre, so it changes when they get thicker or wind round differently."""
    dg = bpy.context.evaluated_depsgraph_get()
    geo = ob.evaluated_get(dg).evaluated_geometry()
    inst = geo.instances_pointcloud()
    if inst is None or len(inst.points) == 0:
        return 0, Vector(), Vector(), 0.0, 0.0
    n = len(inst.points)
    ms = [i.matrix_world.copy() for i in dg.object_instances if i.is_instance and i.parent and i.parent.original == ob]
    mats = [m.translation for m in ms]
    centre = sum(mats, Vector()) / max(len(mats), 1)
    shape = sum(m.to_scale().y for m in ms) + sum((p - centre).length for p in mats)
    cols = inst.attributes["b4d_color"].data
    glow = inst.attributes["b4d_glow"].data
    col = sum((Vector(c.color[:3]) for c in cols), Vector()) / n
    return n, centre, col, sum(g.value for g in glow), shape


def main():
    sc = fresh()
    C = bpy.context
    # every preset drops in and shows something halfway along
    sc.frame_set(60)                                       # the presets fly along over the frames
    for pid in S.PRESETS:
        ob = S.place(C, S.find(S.PRESETS[pid]["name"]), location=(0, 0, 0))
        n, *_ = boxes(ob)
        check(n > 10, f"{pid}: {n} boxes along the path")
        check(ob.get("b4d_type") == S.KIND, f"{pid}: it is a {S.LABEL}")
    check(len([r for r in S.rows() if r["catalog"] == S.FOLDER]) == len(S.PRESETS), "rows() lists every preset")
    check(all(os.path.exists(r["preview"]) for r in S.rows()), "every preset has a thumbnail")
    check(sc.cycles.volume_biased and sc.eevee.volumetric_tile_size == "2", "fast, sharp volume settings are on")

    sc = fresh()
    ob = S.create(C, "streak_comet", location=(0, 0, 0))
    ob.animation_data_clear()
    path = S.get_input(ob, "Path")
    check(path is not None and path.parent == ob, "into space it brings its own path, under the streak")
    # Travel
    S.set_input(ob, "Travel", 0.3)
    n1, c1, *_ = boxes(ob)
    S.set_input(ob, "Travel", 0.7)
    n2, c2, *_ = boxes(ob)
    check((c2 - c1).length > 0.5, f"Travel moves it along the path ({(c2 - c1).length:.2f} m)")
    S.set_input(ob, "Travel", 0.0)
    check(boxes(ob)[3] < 1e-6, "at Travel 0 nothing shows yet")
    S.set_input(ob, "Travel", 1.0)
    check(boxes(ob)[3] < 1e-6, "at Travel 1 it has left the path")
    # keyframed travel plays without Python
    ob = S.create(C, "streak_comet", location=(20, 0, 0))
    sc.frame_set(1)
    t1 = S.get_input(ob, "Travel")
    sc.frame_set(50)
    t50 = S.get_input(ob, "Travel")
    check(t1 < 0.01 and 0.4 < t50 < 0.6, f"Travel is keyframed over the frames ({t1:.2f} -> {t50:.2f})")
    ob.animation_data_clear()
    # Length past the end of the path
    S.set_input(ob, "Travel", 0.5)
    S.set_input(ob, "Length", 2.5)
    n, _c, _col, glow, _s = boxes(ob)
    check(n > 10 and glow > 0, "Length 2.5 (past both ends) still shows the part on the path")
    S.set_input(ob, "Length", 0.45)
    # every row on the page changes the result
    base = boxes(ob)
    changes = {"Head Fade": 0.9, "Tail Fade": 0.05, "End Fade": 0.5, "Thickness": 0.4, "Taper": 0.0,
               "Brightness": 60.0, "Head Color": (0, 1, 0, 1), "Middle Color": (0, 0, 1, 1), "Tail Color": (0, 1, 1, 1),
               "Strands": 5, "Strand Thickness": 0.02, "Strand Brightness": 3.0, "Spread": 0.6, "Twist": 7.0,
               "Curl": 0.5, "Wavelength": 0.3, "Smoothness": 3.0}
    for name, v in changes.items():
        old = S.get_input(ob, name)
        old = tuple(old) if hasattr(old, "__len__") else old
        S.set_input(ob, name, v)
        now = boxes(ob)
        moved = (now[0] != base[0] or (now[1] - base[1]).length > 1e-4 or (now[2] - base[2]).length > 1e-4
                 or abs(now[3] - base[3]) > 1e-4 or abs(now[4] - base[4]) > 1e-4)
        check(moved, f"page row {name} changes the streak")
        S.set_input(ob, name, old)
        # strand-only rows need strands to show
        if name == "Strands":
            S.set_input(ob, "Strands", 3)
            base = boxes(ob)
        if name == "Curl":                                 # the curls' length shows once there are curls
            S.set_input(ob, "Curl", 0.3)
            base = boxes(ob)
    # a linked copy keeps its own colour and travel, sharing the material
    S.set_input(ob, "Strands", 0)
    for o in C.view_layer.objects:
        o.select_set(False)
    ob.select_set(True)
    C.view_layer.objects.active = ob
    bpy.ops.object.duplicate(linked=True)
    cp = C.active_object
    S.set_input(cp, "Head Color", (0, 1, 0, 1))
    S.set_input(cp, "Middle Color", (0, 1, 0, 1))
    S.set_input(cp, "Tail Color", (0, 1, 0, 1))
    S.set_input(cp, "Travel", 0.8)
    a, b = boxes(ob), boxes(cp)
    check(cp.data == ob.data and cp.active_material == ob.active_material, "the copy shares its mesh and material")
    check(b[2].y > 0.9 and a[2].y < 0.9, "the copy has its own colour")
    check((a[1] - b[1]).length > 0.3, "the copy has its own travel")
    # dropped on a spline, it flies along that spline
    bpy.ops.curve.primitive_bezier_circle_add(radius=5, location=(10, 0, 0))
    ring = C.active_object
    st = S.place(C, S.find("Comet"), target=ring)
    S.set_input(st, "Travel", 0.6)
    _n, c, *_ = boxes(st)
    check(S.get_input(st, "Path") == ring and (c - Vector((10, 0, 0))).length < 6, "dropped on a spline, it uses it")
    # nothing Python at play time
    check(not any(o.animation_data and o.animation_data.drivers for o in bpy.data.objects), "no drivers")
    check(not any("streak" in getattr(h, "__module__", "") for h in bpy.app.handlers.frame_change_pre[:]
                  + bpy.app.handlers.frame_change_post[:] + bpy.app.handlers.depsgraph_update_post[:]),
          "no frame handlers")

    # renders: Cycles and EEVEE, timed
    sc = fresh()
    ob = S.create(C, "streak_energy_braid", location=(0, 0, 0))
    ob.animation_data_clear()
    S.set_input(ob, "Travel", 0.6)
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.location = (0, -8, 6.5)
    cam.rotation_euler = (Vector((0, 0, 1.3)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1920, 1080, 100
    times = {}
    for eng in ("CYCLES", "BLENDER_EEVEE"):
        sc.render.engine = eng
        if eng == "CYCLES":
            sc.cycles.samples = 64
            try:                                         # the GPU, as a user renders (Metal on a Mac)
                prefs = bpy.context.preferences.addons["cycles"].preferences
                prefs.compute_device_type = "METAL" if sys.platform == "darwin" else "OPTIX"
                prefs.get_devices()
                for d in prefs.devices:
                    d.use = True
                sc.cycles.device = "GPU"
            except Exception as ex:
                print("no GPU:", ex)
        sc.render.filepath = os.path.join(TMP, eng + ".png")
        bpy.ops.render.render(write_still=True)              # the first render compiles shaders
        t = time.time()
        bpy.ops.render.render(write_still=True)
        times[eng] = time.time() - t
        img = bpy.data.images.load(sc.render.filepath)
        px = img.pixels[:]
        lit = max(px[i] + px[i + 1] + px[i + 2] for i in range(0, len(px), 4))
        check(lit > 0.5, f"{eng} renders it ({times[eng]:.2f} s a frame at 1920x1080)")
    print("RENDER_TIMES", json.dumps(times))

    # plain Blender: the saved file shows the same boxes with Blenda nowhere
    sc = fresh()
    ob = S.create(C, "streak_plasma_swirl", location=(0, 0, 0))
    sc.frame_set(40)
    want = boxes(ob)
    blend = os.path.join(TMP, "streak.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend)
    probe = os.path.join(TMP, "probe.py")
    with open(probe, "w") as f:
        f.write(
            "import bpy, json, sys\n"
            "sc = bpy.context.scene; sc.frame_set(40)\n"
            "ob = next(o for o in bpy.data.objects if o.get('b4d_type') == 'light_streak')\n"
            "dg = bpy.context.evaluated_depsgraph_get()\n"
            "geo = ob.evaluated_get(dg).evaluated_geometry(); inst = geo.instances_pointcloud()\n"
            "g = sum(v.value for v in inst.attributes['b4d_glow'].data)\n"
            "print('PLAIN', json.dumps({'n': len(inst.points), 'glow': g,"
            " 'blenda': any('blenda' in m for m in sys.modules)}))\n")
    out = subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", blend, "--python", probe],
                         capture_output=True, text=True).stdout
    line = next((l for l in out.splitlines() if l.startswith("PLAIN")), None)
    got = json.loads(line[6:]) if line else {}
    check(got.get("n") == want[0] and abs(got.get("glow", -1) - want[3]) < 1e-3 and not got.get("blenda"),
          f"plain Blender plays it the same at frame 40 ({got.get('n')} boxes, want {want[0]})")

    print("RESULT", "FAIL" if FAIL else "PASS", len(FAIL))
    sys.stdout.flush()


try:
    main()
except Exception:
    import traceback
    traceback.print_exc()
    print("RESULT FAIL exception")

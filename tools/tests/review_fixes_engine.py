# Headless checks for four fixes from the outside review of 1.0.6 (Dec 11 2026):
#   plain Blender rigid-body scenes keep their gravity; Delete Unused Tracks removes only tracks with nothing in them;
#   moving a key onto a frame keeps a key between frames next to it; a failed layout step is not reported as done.
#   BLENDER_USER_CONFIG=<scratch> C4DKIT_NO_SESSION=1 Blender -b --factory-startup --python tools/tests/review_fixes_engine.py
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import blenda4d  # noqa: E402

blenda4d.register()
from blenda4d import anim, build, dynamics, timeline_edit  # noqa: E402

if not hasattr(bpy.types.Scene, "b4d_dyn_time_scale"):       # the Simulation settings (registered later in a window)
    dynamics.register()

fails = []


def check(ok, what, extra=""):
    print("REVIEW %s %s %s" % ("ok  " if ok else "FAIL", what, extra))
    if not ok:
        fails.append(what)


def _crashed(kind, value, tb):                               # an error in the test itself is a failure too
    import traceback
    traceback.print_exception(kind, value, tb)
    print("REVIEW RESULT crashed")
    sys.stdout.flush()
    os._exit(1)


sys.excepthook = _crashed
sc = bpy.context.scene

# 1. gravity
bpy.ops.mesh.primitive_cube_add()
cube = bpy.context.active_object
bpy.ops.rigidbody.world_add()
bpy.ops.rigidbody.object_add()
dynamics._on_update(sc)
check(abs(sc.gravity[2] + 9.81) < 1e-3, "a plain Blender rigid-body scene keeps its gravity", tuple(sc.gravity))
g = bpy.data.objects.new("Gravity", None)                     # a Blenda Gravity object, turned to pull along +Y
g["b4d_type"] = dynamics.GRAVITY
g.rotation_euler = (1.5707963, 0.0, 0.0)
sc.collection.objects.link(g)
bpy.context.view_layer.update()
dynamics._on_update(sc)
check(sc.gravity[1] > 9.0, "with a Gravity object, Blenda's gravity is used", tuple(sc.gravity))
bpy.data.objects.remove(g)
sc.gravity = (0.0, 0.0, -9.81)
dynamics.sync_world(sc)                                       # what changing a Simulation setting runs
check(abs(sc.gravity[2] + 9.81) < 1e-3, "changing a Simulation setting keeps a plain scene's gravity", tuple(sc.gravity))

# 2. Delete Unused Tracks
cube.keyframe_insert("location", index=0, frame=1)
cube.keyframe_insert("location", index=0, frame=10)          # flat: same value twice
cube.keyframe_insert("location", index=1, frame=1)
cube.location.y = 3.0
cube.keyframe_insert("location", index=1, frame=10)          # really animated
from bpy_extras import anim_utils  # noqa: E402
bag = anim_utils.animdata_get_channelbag_for_assigned_slot(cube.animation_data)
noise = bag.fcurves.new("location", index=2)                  # no keys, only a Noise modifier
noise.modifiers.new("NOISE")
baked = bag.fcurves.new("scale", index=0)                     # baked to samples
baked.keyframe_points.insert(1, 1.0)
baked.keyframe_points.insert(5, 2.0)
baked.convert_to_samples(1, 5)
empty = bag.fcurves.new("scale", index=1)                     # nothing at all
curves = [c for _folder, cs in anim.sources(cube) for c in cs]   # as the timeline gathers them
check(len(curves) == 5, "the timeline sees all five curves", len(curves))
n = timeline_edit.BLENDA4D_OT_tl_command._unused(bpy.context, curves)
left = {(fc.data_path, fc.array_index) for fc in bag.fcurves}
check(("location", 2) in left, "a curve with only a Noise modifier is kept")
check(("scale", 0) in left, "a baked curve is kept")
check(("location", 1) in left, "an animated curve is kept")
check(("location", 0) in left, "a curve that holds one value is kept")
check(("scale", 1) not in left, "an empty curve is still removed", "removed %d" % n)

# 3. moving a key onto a frame keeps a key between frames
fc = bag.fcurves.new("rotation_euler", index=0)
for f, v in ((5, 0.0), (10, 1.0), (10.25, 2.0), (20, 3.0)):
    fc.keyframe_points.insert(f, v)
for kp in fc.keyframe_points:
    kp.select_control_point = abs(kp.co.x - 5) < 1e-6
    if kp.select_control_point:
        kp.co.x = 10.0                                         # the moved key lands on frame 10
anim.drop_overlaid([(fc,)])
xs = sorted(round(kp.co.x, 3) for kp in fc.keyframe_points)
check(10.25 in xs, "the key at 10.25 stays", xs)
check(xs.count(10.0) == 1, "the old key on frame 10 is replaced by the moved one", xs)

# 4. a failed layout step
ticks, done = [], []
real = bpy.app.timers.register
bpy.app.timers.register = lambda fn, **kw: ticks.append(fn)


def steps():
    yield
    raise RuntimeError("window not ready")


build.curtain(True)                                           # a whole build hides the window while it runs
build.run_steps(steps(), lambda: done.append(1))
bpy.app.timers.register = real
t = ticks[0]
r = t()
r = t() if r is not None else r
r = t() if r is not None else r
check(not done, "a failed layout step does not report the layout as done")
check(build._active[0] == 0, "nothing is left marked busy", build._active[0])
check(build._curtain[0] == 0.0, "the window is shown again at once, not after 20 seconds", build._curtain[0])

print("REVIEW RESULT", "all passed" if not fails else "%d failed: %s" % (len(fails), fails))
sys.stdout.flush()
os._exit(1 if fails else 0)

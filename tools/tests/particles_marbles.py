# Headless test of the Marbles preset against its reference (glass marbles, 16 mm, dropped on a hard floor: they keep
# about 80% of their speed into the floor, so each bounce is about two thirds as high as the last): the marbles fall
# from a metre, land on the preset's Floor and bounce, each bounce lower, never through it; dropped on a model they
# land on the model instead (it gets a Collider Body tag, and the preset's own Floor is not made); they show the
# stand-in marbles, in turn.
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/particles_marbles.py
import os
import sys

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


def drop(target=None, at=(0.0, 0.0, 0.0)):
    a = lib.find(f"{presets.LIBRARY}|{presets.TYPE}|Marbles")
    check(a is not None and a["catalog"] == presets.FOLDER, "Marbles is an Asset Browser entry under Presets/Particles")
    return assets.place(bpy.context, a, location=at, target=target)


def heights(grp, frames):
    """Each frame's particle heights (world z)."""
    out = []
    for f in range(1, frames + 1):
        bpy.context.scene.frame_set(f)
        ev = grp.evaluated_get(bpy.context.evaluated_depsgraph_get())
        geo = ev.evaluated_geometry()
        pc = geo.pointcloud
        out.append([(ev.matrix_world @ Vector(p.vector)).z for p in pc.attributes["position"].data] if pc else [])
    return out


def main():
    menus.register(); bars.register(); managers.register()
    bpy.utils.register_class(kinds.BLENDA4D_OT_add_kind)
    particles.register()
    presets.register()
    sc = bpy.context.scene
    sc.render.fps = 24
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    root = drop()
    src, grp, floor = (presets.part(root, r) for r in ("source", "group", "floor"))
    check(floor is not None and floor.rigid_body is not None, "the preset brings a Floor with a Collider Body tag")
    shown = particles.carried(src)
    check(len(shown) == 4 and all(o.get("b4d_standin") for o in shown), "the marbles show four stand-in glass marbles, in turn")
    check(floor not in shown, "the Floor is not taken for a model to show")
    hs = heights(grp, 168)
    n = len(hs[-1])
    check(n == src.b4d_pe_count, f"one handful of {src.b4d_pe_count} marbles ({n})")
    low = min(min(h) for h in hs if h)
    check(low > -0.02, f"none falls through the floor (lowest {low * 100:.1f} cm)")
    # follow the middle marble's height: the first landing, then the top of its first bounce
    track = [sorted(h)[len(h) // 2] for h in hs if h]
    first = next(i for i in range(1, len(track) - 1) if track[i] < track[i - 1] and track[i] <= track[i + 1])
    top = max(track[first:first + 24])
    start = max(track[:first])
    ratio = (top - 0.008) / (start - 0.008)
    print(f"     dropped from {start:.2f} m, lands on frame {first + 1}, bounces back to {top:.2f} m", flush=True)
    check(0.45 < ratio < 0.8, f"the first bounce is about two thirds of the drop ({ratio:.2f}; glass on a hard floor 0.5-0.8)")
    # with 80% kept, a ball dropped a metre stops bouncing after about 4 s (0.45 s fall, then 1 + 2e/(1-e) times that)
    check(max(hs[-1]) < 0.03, f"by 7 s they have settled on the floor (highest {max(hs[-1]) * 100:.1f} cm)")
    # dropped on a model
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    bpy.ops.mesh.primitive_plane_add(size=4, location=(0, 0, 0.5))
    table = bpy.context.active_object
    root = drop(target=table, at=(0, 0, 0.5))
    check(presets.part(root, "floor") is None and table.rigid_body is not None,
          "dropped on a model: that model is what they land on (no Floor of its own)")
    hs = heights(presets.part(root, "group"), 60)
    check(min(min(h) for h in hs if h) > 0.48, "they land on the model, not below it")
    print("PARTICLE MARBLES", "PASSED" if not FAIL else f"FAILED {len(FAIL)}: {FAIL}", flush=True)


try:
    main()
except Exception:
    import traceback
    traceback.print_exc()
    print("PARTICLE MARBLES CRASHED", flush=True)
sys.stdout.flush()
os._exit(0)

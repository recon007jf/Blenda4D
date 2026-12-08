# Headless test of the Jet Engine preset (blenda4d/jet_engine/): it comes in from the Asset Browser's presets, every
# part hangs on the rig, moving the controller aims the nozzle and the flame with it, scaling it opens the nozzle and
# widens the flame, Throttle drives the flame, it renders in EEVEE and Cycles (no shader errors, and the flame glows in
# EEVEE as in Cycles), and the saved file has only plain-expression drivers and no scripts.
#   BLENDER_USER_CONFIG=<scratch> C4DKIT_NO_SESSION=1 Blender -b --factory-startup --python tools/tests/jet_engine_engine.py
# B4D_OUT=<folder>: where the renders and the saved .blend go (else a temporary folder).
# B4D_THUMBS=1: also render blenda4d/presets/jet_engine.png (256 x 256) for the Asset Browser.
import math
import os
import sys
import tempfile

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import blenda4d  # noqa: E402
from blenda4d import jet_fire_presets as jf  # noqa: E402
from blenda4d import particles_presets as pp  # noqa: E402
from blenda4d import jet_engine as je  # noqa: E402

OUT = os.environ.get("B4D_OUT") or tempfile.mkdtemp(prefix="b4d_jetengine_")
os.makedirs(OUT, exist_ok=True)
FAIL = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def fresh():
    bpy.ops.wm.read_homefile(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = 24
    sc.frame_start, sc.frame_end = 1, 96
    return sc


def render_errors(render):
    """Render, catching Blender's log (stdout, where the GPU backend reports shaders it can't build) and stderr; the
    lines that say a shader failed."""
    sys.stdout.flush()
    sys.stderr.flush()
    with tempfile.TemporaryFile(mode="w+b") as tmp:
        saved = {fd: os.dup(fd) for fd in (1, 2)}
        for fd in saved:
            os.dup2(tmp.fileno(), fd)
        try:
            render()
        finally:
            sys.stdout.flush()
            sys.stderr.flush()
            for fd, keep in saved.items():
                os.dup2(keep, fd)
                os.close(keep)
        tmp.seek(0)
        text = tmp.read().decode("utf-8", "replace")
    sys.stdout.write(text)
    sys.stdout.flush()
    return [ln for ln in text.splitlines() if "Failed to create PSO" in ln
            or ("shader" in ln.lower() and ("error" in ln.lower() or "failed" in ln.lower()))]


def plume_axis(fl):
    """Where the flame points (the Jet Fire's plume leaves along its local -Z)."""
    return (fl.matrix_world.to_3x3() @ Vector((0, 0, -1))).normalized()


def exit_radius(rig):
    """The nozzle's exit: the divergent flaps' tips, from the engine's axis."""
    mw = rig.matrix_world
    tips = [mw @ pb.tail for pb in rig.pose.bones if pb.name.startswith("Div.")]
    return sum(math.hypot(t.y - mw.translation.y, t.z - mw.translation.z) for t in tips) / len(tips)


def stage(sc, rig, engine, path, size=320, samples=16, thumb=False):
    cam = bpy.data.objects.get("JE Cam")
    if cam is None:
        cam = bpy.data.objects.new("JE Cam", bpy.data.cameras.new("JE Cam"))
        sc.collection.objects.link(cam)
    sc.camera = cam
    base = rig.matrix_world.translation
    tgt = base + Vector((-0.6, 0, 0) if thumb else (1.2, 0, 0))     # the picture: the engine, its flame going off
    eye = base + Vector((3.4, -6.2, 1.9) if thumb else (4.2, -9.0, 2.8))
    cam.location = eye
    cam.rotation_euler = (tgt - eye).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = 30
    w = sc.world or bpy.data.worlds.new("JE World")
    sc.world = w
    w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (0.06, 0.065, 0.07, 1) if thumb else (0.02, 0.022, 0.025, 1)
    sun = bpy.data.objects.get("JE Sun")
    if sun is None:
        sun = bpy.data.objects.new("JE Sun", bpy.data.lights.new("JE Sun", "SUN"))
        sc.collection.objects.link(sun)
        sun.data.energy = 2.0
        sun.rotation_euler = (math.radians(40), math.radians(-30), math.radians(70))
    sun.data.energy = 4.0 if thumb else 2.0
    r = sc.render
    r.engine = engine
    r.resolution_x = r.resolution_y = size
    r.resolution_percentage = 100
    r.filepath = path
    r.image_settings.file_format = "PNG"
    sc.view_settings.view_transform = "AgX"
    if engine == "CYCLES":
        sc.cycles.samples = samples
        sc.cycles.device = "CPU"
        sc.cycles.seed = 0
    else:
        sc.eevee.taa_render_samples = samples
    bpy.ops.render.render(write_still=True)


def glow(path):
    """The share of the picture that glows: hot pink-white, brighter than the lit metal."""
    img = bpy.data.images.load(path)
    px = list(img.pixels)
    bpy.data.images.remove(img)
    n = len(px) // 4
    hot = sum(1 for i in range(0, len(px), 4) if px[i] > 0.55 and px[i] > px[i + 1] * 1.15)
    return hot / n


def main():
    blenda4d.register()
    try:
        jf.register()
    except Exception as ex:                           # (already registered through the presets)
        print("register:", ex)
    from blenda4d import kinds
    sc = fresh()
    a = pp.find("Jet Engine")
    check(a is not None and a["catalog"] == jf.FOLDER, "Jet Engine is listed with the presets, in the Jet Fire folder")
    check("jet_engine" not in jf.FLAMES, "the plume-only checks leave the engine out")
    rig = pp.place(bpy.context, a, location=(0, 0, 0))
    check(rig is not None and rig.type == "ARMATURE" and rig.get("b4d_type") == je.KIND, "the drop makes the engine's rig")
    ctl = je.control_of(rig)
    check(ctl is not None and ctl.type == "EMPTY" and ctl.parent == rig, "it has a Nozzle Control, an object on the rig")
    check(bpy.context.view_layer.objects.active == ctl and ctl.select_get(), "the Nozzle Control is selected, ready to move")
    check(not ctl.hide_select and not ctl.hide_get() and ctl.visible_get(), "the Nozzle Control can be seen and clicked")
    check(kinds.kind_of(ctl) == je.KIND, "the Nozzle Control shows the Jet Engine page")
    check(kinds.kind_of(rig) == je.KIND and "ENGINE" in kinds.KINDS[je.KIND]["pages"], "it has its Jet Engine page")
    check(abs(rig.location.z - je.LIFT) < 1e-4, "it stands on the floor where it was dropped")
    coll = rig.users_collection[0]
    parts = [o for o in coll.all_objects if o != rig and o.type in ("MESH", "CURVE") and not o.hide_render]
    loose = [o.name for o in parts if o.parent != rig and (o.parent is None or o.parent.parent != rig)]
    check(len(parts) > 100 and not loose, f"every part hangs on the rig ({len(parts)} parts; loose: {loose[:5]})")
    fl = je.flame_of(rig)
    check(fl is not None and fl.get("b4d_type") == jf.KIND and fl.parent_bone == "Direction",
          "an Afterburner rides on the nozzle's aim bone")
    arm = rig.data
    check(all(not c.is_visible for c in arm.collections), "the bones are hidden (the Nozzle Control is what moves)")
    check(ctl.empty_display_type == "CIRCLE", "the Nozzle Control is drawn as a circle")
    check(not any(o.type == "MESH" and o.hide_viewport for o in coll.all_objects), "no hidden helper meshes")

    # the rig: move the Nozzle Control and the flame and every flap follow; scale it (or use the slider) and the exit
    # and the flame follow
    pc = ctl
    bpy.context.view_layer.update()
    rest_axis, rest_exit, rest_width = plume_axis(fl), exit_radius(rig), jf.get(fl, "Width")
    check(rest_axis.dot(Vector((1, 0, 0))) > 0.99, "at rest the flame goes straight back")
    home = pc.location.copy()
    pc.location = home + Vector((0.0, 0.0, 0.9))
    bpy.context.view_layer.update()
    up = plume_axis(fl)
    check(up.z > 0.2, f"aimed up, the flame points up ({up.z:.2f})")
    pc.location = home + Vector((0.0, 0.9, 0.0))
    bpy.context.view_layer.update()
    side = plume_axis(fl)
    check(abs(side.y) > 0.2 and abs(side.z) < 0.05, f"aimed sideways, the flame points sideways ({side.y:.2f})")
    pc.location = home + Vector((0.0, 3.0, 0.0))
    bpy.context.view_layer.update()
    far = plume_axis(fl)
    check(abs(far.y - side.y) < 0.02, f"pushed past its reach, the nozzle stops at its limit ({far.y:.2f})")
    pc.location = home
    def opening(op=None, size=None):
        if op is not None:
            rig["Nozzle Opening"] = op
            rig.update_tag()
        if size is not None:
            pc.scale = (size, size, size)
        bpy.context.view_layer.update()
        return jf.get(fl, "Width")

    for s, want in ((0.5, 0.8), (1.5, 1.2)):              # the circle alone (the slider at rest)
        opening(0.5, s)
        ex, wd = exit_radius(rig), jf.get(fl, "Width")
        check(abs(wd - want) < 0.01, f"the circle scaled to {s}: the flame's width is {wd:.2f} (want {want})")
        check((ex - rest_exit) * (s - 1) > 0.02, f"the circle scaled to {s}: the nozzle exit goes {rest_exit:.3f} -> {ex:.3f}")
        check(abs(wd / rest_width - ex / rest_exit) < 0.03,
              f"the flame widens with the exit ({wd / rest_width:.2f} / {ex / rest_exit:.2f})")
    for op, s, want in ((0.0, 0.5, 0.8), (1.0, 1.5, 1.2)):  # the slider alone (the circle at rest)
        opening(op, 1.0)
        ex, wd = exit_radius(rig), jf.get(fl, "Width")
        check(abs(wd - want) < 0.01, f"Nozzle Opening {op}: the flame's width is {wd:.2f} (want {want})")
        check((ex - rest_exit) * (s - 1) > 0.02, f"scaled to {s}, the nozzle exit goes {rest_exit:.3f} -> {ex:.3f}")
        check(abs(wd / rest_width - ex / rest_exit) < 0.03,
              f"the flame widens with the exit ({wd / rest_width:.2f} / {ex / rest_exit:.2f})")
    wd = opening(0.5, 2.5)
    check(abs(pc.matrix_world.to_scale().x - 1.5) < 1e-3 and abs(wd - 1.2) < 0.01,
          "scaled past fully open, the circle and the nozzle stop at fully open")
    wd = opening(1.0, 1.5)
    check(abs(wd - 1.2) < 0.01, f"both fully open together stay at fully open ({wd:.2f})")
    mid = opening(0.37, 1.0)                          # smooth: in between gives in between
    check(abs(mid - (1.0 + 0.4 * (0.87 - 1))) < 0.01, f"Nozzle Opening 0.37 gives a flame width in between ({mid:.3f})")
    mid = opening(0.5, 0.87)
    check(abs(mid - (1.0 + 0.4 * (0.87 - 1))) < 0.01, f"the circle at 0.87 gives a flame width in between ({mid:.3f})")
    # keyframes: each control animates the opening on its own
    opening(0.5, 1.0)
    for frames, label in (((1, 0.0), (21, 1.0)), "the Nozzle Opening"), (((1, 0.5), (21, 1.5)), "the circle's scale"):
        for f, v in frames:
            if label == "the Nozzle Opening":
                rig["Nozzle Opening"] = v
                rig.keyframe_insert('["Nozzle Opening"]', frame=f)
            else:
                pc.scale = (v, v, v)
                pc.keyframe_insert("scale", frame=f)
        got = []
        for f in (1, 11, 21):
            sc.frame_set(f)
            got.append(jf.get(fl, "Width"))
        check(abs(got[0] - 0.8) < 0.01 and 0.9 < got[1] < 1.1 and abs(got[2] - 1.2) < 0.01,
              f"keyframed, {label} animates the opening (frames 1, 11, 21: {', '.join(f'{w:.2f}' for w in got)})")
        for o in (rig, pc):
            if o.animation_data:
                o.animation_data.action = None            # (the keys only: the rig's drivers stay)
        opening(0.5, 1.0)
    shown = [o.name for o in coll.all_objects if not o.get("b4d_internal")]
    check(sorted(shown) == sorted([rig.name, ctl.name, fl.name]),
          f"the Objects list shows only the engine, its Nozzle Control and its flame ({len(shown)}: {shown[:6]})")
    rig["Throttle"] = 0.0
    rig.update_tag()                                  # (a property set from Python needs a nudge; the page's field does it)
    bpy.context.view_layer.update()
    check(abs(jf.get(fl, "Throttle")) < 1e-6, "the engine's Throttle drives the flame's")
    rig["Throttle"] = 1.0
    bpy.context.view_layer.update()

    # renders: no shader errors (Metal allows a shader 31 buffers), the flame glows in EEVEE as in Cycles
    sc.frame_set(24)
    hot = {}
    for eng in ("BLENDER_EEVEE", "CYCLES"):
        path = os.path.join(OUT, f"jet_engine_{eng.lower()}.png")
        bad = render_errors(lambda: stage(sc, rig, eng, path, samples=16 if eng == "CYCLES" else 32))
        check(not bad, f"no shader errors in {eng}" + (f" ({len(bad)}: {bad[0].strip()})" if bad else ""))
        hot[eng] = glow(path)
        check(hot[eng] > 0.01, f"the flame shows in {eng} ({hot[eng] * 100:.1f}% of the picture)")
    e, c = hot["BLENDER_EEVEE"], hot["CYCLES"]
    check(e > 0.7 * c, f"the flame glows in EEVEE as in Cycles ({e * 100:.2f}% / {c * 100:.2f}%)")
    if os.environ.get("B4D_THUMBS"):
        stage(sc, rig, "BLENDER_EEVEE", os.path.join(jf.PREVIEWS, "jet_engine.png"), size=256, samples=64, thumb=True)

    # the file: plain-expression drivers only, no scripts
    drv = [fc.driver for x in list(bpy.data.objects) + list(bpy.data.lights) if x.animation_data
           for fc in x.animation_data.drivers]
    check(drv and all(d.type == "SCRIPTED" and d.is_simple_expression for d in drv),
          f"only plain-expression drivers ({len(drv)}: {sorted({d.expression for d in drv})})")
    check(not bpy.data.texts, "no scripts")
    blend = os.path.join(OUT, "jet_engine_saved.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend, copy=True)
    print("saved", blend)
    print("JET ENGINE:", "FAILED " + "; ".join(FAIL) if FAIL else "all passed", flush=True)


try:
    main()
except Exception:
    import traceback
    traceback.print_exc()
    FAIL.append("crashed")
sys.exit(1 if FAIL else 0)

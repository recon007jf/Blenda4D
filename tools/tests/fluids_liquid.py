# Headless test of liquids the C4D way (fluids.py): a cup with a Collider tag and a Liquid Stream above it. The
# stream's Fluid Domain sizes itself round the stream and the cup, the stream pours from its Start to its End frame,
# the bake is timed, the liquid ends up in the cup, the clicks are counted, and plain Blender plays the baked file.
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/fluids_liquid.py
import os
import subprocess
import sys
import tempfile
import time

import bmesh
import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import blenda4d  # noqa: E402

FAIL = []
TMP = tempfile.mkdtemp(prefix="b4d_liquid_")
CLICKS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def cup(w=1.0, h=0.6, t=0.06):
    """An open box: a floor and four walls, each a closed slab."""
    bm = bmesh.new()
    for c, s in (((0, 0, t / 2), (w, w, t)), ((-(w - t) / 2, 0, h / 2), (t, w, h)), (((w - t) / 2, 0, h / 2), (t, w, h)),
                 ((0, -(w - t) / 2, h / 2), (w, t, h)), ((0, (w - t) / 2, h / 2), (w, t, h))):
        r = bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=s, verts=r["verts"])
        bmesh.ops.translate(bm, vec=c, verts=r["verts"])
    me = bpy.data.meshes.new("Cup")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("Cup", me)
    bpy.context.collection.objects.link(ob)
    return ob


def main():
    blenda4d.register()
    from blenda4d import switch
    switch._register_mode()
    from blenda4d import fluids, kinds, om_menu
    try:
        bpy.ops.wm.read_homefile(use_empty=True)
        sc = bpy.context.scene
        sc.render.fps = 24
        sc.frame_start, sc.frame_end = 1, 100
        c = cup()
        bpy.context.view_layer.objects.active = c
        om_menu.add(bpy.context, c, "COLLIDER")
        CLICKS.append((3, "select the cup, Simulate > Collider"))
        sc.cursor.location = (0.0, 0.0, 1.4)
        CLICKS.append((1, "place the 3D cursor above the cup"))
        bpy.ops.blenda4d.liquid_stream()
        CLICKS.append((2, "Simulate > Liquid Stream"))
        st = bpy.context.view_layer.objects.active
        f = fluids.flow(st)
        check(f.flow_type == "LIQUID" and f.flow_behavior == "INFLOW" and f.use_initial_velocity and
              st.b4d_liquid_mode == "STREAM", "Liquid Stream: a Fluid Flow, Liquid, Inflow, pouring along its normal")
        outs = fluids.outputs(sc, gas=False)
        check(len(outs) == 1 and kinds.kind_of(outs[0]) == fluids.LIQUID_DOMAIN, "it brings its Fluid Domain (Liquid)")
        out = outs[0]
        d = fluids.domain(out)
        check(fluids.fluid_mod(c, "EFFECTOR") is not None, "the cup's Collider tag holds liquid (Fluid Effector)")
        lo = out.location - out.scale
        hi = out.location + out.scale
        check(abs(lo.z) < 1e-4 and lo.x < -0.5 and hi.x > 0.5 and hi.z > 1.4,
              f"Auto Size: the box holds the cup and the stream, on the ground ({tuple(round(2 * s, 2) for s in out.scale)} m)")
        # pour for the first 50 frames only
        st.b4d_stream_start, st.b4d_stream_end = 1, 50
        sc.frame_set(30)
        on30 = f.use_inflow
        sc.frame_set(60)
        check(on30 and not f.use_inflow, "Start / End Frame: it pours until frame 50, then stops (Use Flow keyed)")
        sc.frame_set(1)
        d.cache_directory = os.path.join(TMP, "cup")
        t0 = time.time()
        r = bpy.ops.blenda4d.fluid_bake(name=out.name, what="BAKE")
        secs = time.time() - t0
        CLICKS.append((3, "select the Fluid Domain, Cache tab, Bake"))
        check(r == {"FINISHED"} and d.has_cache_baked_data and d.has_cache_baked_mesh, "Bake: liquid and its mesh baked")
        vs = max(fluids.box_size(out)) / d.resolution_max
        print(f"MEASURE bake {secs:.1f} s for {d.cache_frame_end - d.cache_frame_start + 1} frames at "
              f"{d.resolution_max} divisions (voxel {vs * 100:.1f} cm), box "
              f"{tuple(round(x, 2) for x in fluids.box_size(out))} m", flush=True)
        sc.frame_set(100)
        dg = bpy.context.evaluated_depsgraph_get()
        me = out.evaluated_get(dg).to_mesh()
        pts = [out.matrix_world @ v.co for v in me.vertices]
        out.evaluated_get(dg).to_mesh_clear()
        inside = [p for p in pts if abs(p.x) < 0.5 and abs(p.y) < 0.5 and p.z < 0.65]
        check(len(pts) > 50, f"frame 100: a liquid surface ({len(pts)} points)")
        check(len(pts) and len(inside) / len(pts) > 0.8, f"the liquid is in the cup ({len(inside)} of {len(pts)} points)")
        zs = sorted(p.z for p in inside) or [0]
        check(0.06 < zs[len(zs) // 2] < 0.6, f"resting on its floor, below its rim (median z {zs[len(zs) // 2]:.2f})")
        path = os.path.join(TMP, "cup.blend")
        bpy.ops.wm.save_as_mainfile(filepath=path)
        plain = ("import bpy\nsc = bpy.context.scene\nsc.frame_set(100)\n"
                 "out = next(o for o in sc.objects if any(m.type == 'FLUID' and m.fluid_type == 'DOMAIN' for m in o.modifiers))\n"
                 "me = out.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()\nprint('PLAIN', len(me.vertices))\n")
        rr = subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", path, "--python-expr", plain],
                            capture_output=True, text=True, timeout=600)
        line = next((l for l in rr.stdout.splitlines() if l.startswith("PLAIN")), "")
        check(line and int(line.split()[1]) > 50, f"plain Blender plays the baked file: {line or rr.stderr[-200:]}")
        print(f"MEASURE clicks from a cup to baked liquid in it: {sum(n for n, _ in CLICKS)}", flush=True)
        for n, what in CLICKS:
            print(f"   {n}  {what}", flush=True)
    finally:
        blenda4d.unregister()
        print("RESULT", "all passed" if not FAIL else f"{len(FAIL)} failed: {FAIL}", flush=True)


main()

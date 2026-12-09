# Headless test of the Rope, Rope Belt and Cloth Belt tags (ropes.py): a rope falls onto a Collider, a rope with one
# fixed end hangs from it, a belted rope end follows its moving object, a cloth's belted corner follows its object, the
# pages draw, plain Blender plays the saved file the same, and taking the tag off leaves the spline as it was.
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/ropes_engine.py
import math
import os
import subprocess
import sys
import tempfile

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import blenda4d  # noqa: E402

FAIL = []
TMP = tempfile.mkdtemp(prefix="b4d_rope_")


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


class Col:
    """Stands in for a UI layout: every call returns another, so pages can be drawn headless."""
    def __getattr__(self, name):
        return lambda *a, **k: Col()

    def __setattr__(self, name, value):
        pass


def fresh(end=60):
    bpy.ops.wm.read_homefile(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = 24
    sc.frame_start, sc.frame_end = 1, end
    return sc


def rope_curve(name, z=2.0, x=0.0):
    bpy.ops.curve.primitive_bezier_curve_add(location=(x, 0, z))
    c = bpy.context.active_object
    c.name = name
    return c


def play(sc, to):
    for f in range(sc.frame_start, to + 1):
        sc.frame_set(f)


def spline_points(c):
    dg = bpy.context.evaluated_depsgraph_get()
    e = c.evaluated_get(dg)
    me = e.to_mesh()
    pts = [c.matrix_world @ v.co for v in me.vertices]
    e.to_mesh_clear()
    return pts


def select_point(c, k):
    for i, p in enumerate(c.data.splines[0].bezier_points):
        p.select_control_point = p.select_left_handle = p.select_right_handle = (i == k)


def main():
    blenda4d.register()
    from blenda4d import switch
    switch._register_mode()
    from blenda4d import dynamics, om_menu, ropes, tag_pages
    try:
        # 1. a rope falls onto a Collider and rests on it
        sc = fresh()
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.25))
        floor = bpy.context.active_object
        floor.name = "Floor"
        floor.scale = (4, 2, 0.5)                              # top at 0.5
        om_menu.add(bpy.context, floor, "COLLIDER")
        c = rope_curve("Rope", z=2.0)
        rest = spline_points(c)
        check(om_menu.add(bpy.context, c, ropes.KEY) and om_menu.has(c, ropes.KEY),
              "Rope tag on a spline (through the tag list)")
        r = ropes.ribbon(c)
        n = len(r.data.vertices) // 2 if r else 0
        check(r is not None and any(m.type == "CLOTH" for m in r.modifiers) and n == len(rest),
              f"its rope is Blender cloth on a hidden ribbon, two points per spline point ({n})")
        check(any(m.type == "NODES" and m.node_group.name.startswith(ropes.GN) for m in c.modifiers),
              "the spline follows the rope through a node modifier")
        check(abs(sc.gravity[2] + 9.81) < 0.01, f"the tag brings Gravity ({sc.gravity[2]:.2f})")
        sc.frame_set(1)
        p1 = spline_points(c)
        check(len(p1) == len(rest) and max((a - b).length for a, b in zip(p1, rest)) < 1e-3,
              "at the first frame the spline is where it was drawn")
        play(sc, 60)
        p = spline_points(c)
        zs = sorted(q.z for q in p)
        check(0.45 < zs[len(zs) // 2] < 0.65, f"it fell and rests on the Collider (median z {zs[len(zs) // 2]:.2f}, "
                                               f"Collider top 0.5, start 2.0)")
        errs = []
        for key in (ropes.KEY,):
            for tab in [t[0] for t in ropes.TABS]:
                bpy.context.window_manager.b4d_dyn_tab = tab
                try:
                    tag_pages.EXTRA_PAGES[key](Col(), c)
                except Exception as e:                       # noqa: BLE001
                    errs.append(f"{tab}: {e}")
        check(not errs, f"every Rope tab draws {errs[:3] if errs else ''}")
        path = os.path.join(TMP, "rope.blend")
        dynamics_bake = bpy.ops.blenda4d.dyn_bake if hasattr(bpy.ops.blenda4d, "dyn_bake") else None
        sc.frame_set(1)
        bpy.ops.wm.save_as_mainfile(filepath=path)
        expect = [round(q.z, 2) for q in p]

        # 2. one end fixed: it hangs from that point
        sc = fresh()
        c = rope_curve("Hung", z=2.0)
        om_menu.add(bpy.context, c, ropes.KEY)
        select_point(c, 0)
        bpy.ops.blenda4d.rope_points(name=c.name, what="SET")
        end0 = c.matrix_world @ c.data.splines[0].bezier_points[0].co
        check(len(ropes.fixed(c)) == 1, "Fixed > Set holds the selected point")
        play(sc, 60)
        p = spline_points(c)
        check((p[0] - end0).length < 0.02, f"the fixed end stays put ({(p[0] - end0).length * 100:.1f} cm)")
        check(p[-1].z < end0.z - 1.0, f"the free end hangs below it (z {p[-1].z:.2f}, fixed at {end0.z:.2f})")
        sc.frame_set(1)
        select_point(c, 0)
        bpy.ops.blenda4d.rope_points(name=c.name, what="CLEAR")
        check(not ropes.fixed(c), "Fixed > Clear lets every point go")

        # 3. Rope Belt: an end held to a moving object
        sc = fresh()
        bpy.ops.mesh.primitive_cube_add(size=0.2, location=(-1, 0, 2))
        hand = bpy.context.active_object
        hand.name = "Hand"
        hand.keyframe_insert("location", frame=1)
        hand.location.x = 1.0
        hand.keyframe_insert("location", frame=40)
        sc.frame_set(1)                                       # the belt is set at the start, the object at its start
        c = rope_curve("Belted", z=2.0)
        om_menu.add(bpy.context, c, ropes.KEY)
        check(om_menu.add(bpy.context, c, ropes.BELT) and om_menu.has(c, ropes.BELT), "Rope Belt tag on the rope")
        bpy.ops.blenda4d.belt_object(name=c.name, key=ropes.BELT, object=hand.name)
        select_point(c, 0)
        bpy.ops.blenda4d.rope_points(name=c.name, what="BELT_SET")
        play(sc, 40)
        p = spline_points(c)
        hp = hand.matrix_world.translation
        check((p[0] - hp).length < 0.05, f"the belted end goes where the object goes ({(p[0] - hp).length * 100:.1f} cm "
                                          f"from it after it moved 2 m)")
        check(p[-1].z < 1.5, f"the rest swings below (z {p[-1].z:.2f})")
        try:
            ropes._belt_page(Col(), c, ropes.BELT)
            ok = True
        except Exception as e:                               # noqa: BLE001
            ok = str(e)
        check(ok is True, f"the Rope Belt page draws {'' if ok is True else ok}")

        # 4. Cloth Belt: a cloth's corner held to a moving object
        sc = fresh()
        bpy.ops.mesh.primitive_cube_add(size=0.2, location=(-1, -1, 2))
        hand = bpy.context.active_object
        hand.name = "Hand"
        hand.keyframe_insert("location", frame=1)
        hand.location.x = 0.0
        hand.keyframe_insert("location", frame=40)
        sc.frame_set(1)
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=10, y_subdivisions=10, size=2, location=(0, 0, 2))
        cl = bpy.context.active_object
        om_menu.add(bpy.context, cl, "CLOTH")
        check(om_menu.add(bpy.context, cl, ropes.CLOTH_BELT), "Cloth Belt tag on a cloth")
        bpy.ops.blenda4d.belt_object(name=cl.name, key=ropes.CLOTH_BELT, object=hand.name)
        corner = min(cl.data.vertices, key=lambda v: (cl.matrix_world @ v.co - hand.location).length).index
        for v in cl.data.vertices:
            v.select = v.index == corner
        bpy.ops.blenda4d.rope_points(name=cl.name, what="CLOTH_SET")
        play(sc, 40)
        dg = bpy.context.evaluated_depsgraph_get()
        me = cl.evaluated_get(dg).to_mesh()
        cp = cl.matrix_world @ me.vertices[corner].co
        low = min((cl.matrix_world @ v.co).z for v in me.vertices)
        cl.evaluated_get(dg).to_mesh_clear()
        hp = hand.matrix_world.translation
        check((cp - hp).length < 0.05, f"the belted corner goes where the object goes ({(cp - hp).length * 100:.1f} cm)")
        check(low < 1.0, f"the rest of the cloth falls and hangs (lowest z {low:.2f})")

        # 5. plain Blender plays the rope file the same
        plain = ("import bpy\nsc = bpy.context.scene\n"
                 "for f in range(sc.frame_start, 61): sc.frame_set(f)\n"
                 "c = bpy.data.objects['Rope']\ne = c.evaluated_get(bpy.context.evaluated_depsgraph_get())\n"
                 "me = e.to_mesh()\nprint('PLAIN', ' '.join(str(round((c.matrix_world @ v.co).z, 2)) for v in me.vertices))\n")
        rr = subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", path, "--python-expr", plain],
                            capture_output=True, text=True, timeout=600)
        line = next((l for l in rr.stdout.splitlines() if l.startswith("PLAIN")), "")
        got = [float(x) for x in line.split()[1:]]
        check(len(got) == len(expect) and max(abs(a - b) for a, b in zip(got, expect)) < 0.05,
              f"plain Blender plays the rope the same ({len(got)} points; median z "
              f"{sorted(got)[len(got) // 2] if got else '-'}) {'' if got else rr.stderr[-300:]}")

        # 6. taking the tag off: no ribbon, no modifier, the spline as it was drawn
        bpy.ops.wm.open_mainfile(filepath=path)
        c = bpy.data.objects["Rope"]
        check(om_menu.remove(bpy.context, c, ropes.KEY), "the Rope tag comes off")
        check(ropes.ribbon(c) is None and not any(m.type == "NODES" for m in c.modifiers),
              "its ribbon and node modifier go with it")
        bpy.context.scene.frame_set(30)
        p = spline_points(c)
        check(min(q.z for q in p) > 1.9, "the spline stays where it was drawn")
        # 7. a Sweep of a circle along the rope renders the rope (a spline renders only through a generator, as in C4D)
        sc = fresh()
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.25))
        floor = bpy.context.active_object
        floor.name = "Floor"
        floor.scale = (4, 2, 0.5)
        om_menu.add(bpy.context, floor, "COLLIDER")
        c = rope_curve("Rope", z=2.0)
        om_menu.add(bpy.context, c, ropes.KEY)
        sc.cursor.location = (0.0, 0.0, 0.0)
        bpy.ops.blenda4d.add_kind(kind="circle")             # Create > Circle: Blenda's own, upright, as C4D's
        prof = bpy.context.active_object
        prof.name = "Profile"
        from blenda4d import splines
        setattr(prof.b4d_spline, splines._attr("circle", "radius"), 4.0)    # Radius 4 cm, as typed on its page
        for o in bpy.context.view_layer.objects:
            o.select_set(o in (c, prof))
        bpy.context.view_layer.objects.active = c
        bpy.ops.blenda4d.add_kind(kind="sweep")
        sw = next((o for o in bpy.data.objects if o.get("b4d_type") == "sweep"), None)
        check(sw is not None and c.parent == sw and prof.parent == sw, "Sweep made over the rope and a circle")
        play(sc, 60)
        dg = bpy.context.evaluated_depsgraph_get()
        me = sw.evaluated_get(dg).to_mesh()
        zs = sorted((sw.matrix_world @ v.co).z for v in me.vertices)
        nf = len(me.polygons)
        sw.evaluated_get(dg).to_mesh_clear()
        check(nf > 50 and 0.45 < zs[len(zs) // 2] < 0.7 and zs[-1] - zs[0] > 0.05,
              f"the Sweep follows the rope down onto the Collider ({nf} faces, median z "
              f"{zs[len(zs) // 2] if zs else 0:.2f})")
        cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
        sc.collection.objects.link(cam)
        cam.location = (0.0, -5.0, 2.0)
        cam.rotation_euler = (math.radians(75), 0.0, 0.0)
        sc.camera = cam
        sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
        sc.collection.objects.link(sun)
        sun.rotation_euler = (math.radians(40), 0.0, math.radians(30))
        for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
            try:
                sc.render.engine = eng
                break
            except TypeError:
                pass
        sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 960, 540, 100
        sc.render.filepath = os.path.join(TMP, "rope_sweep_eevee.png")
        bpy.ops.render.render(write_still=True)
        print("RENDER", sc.render.filepath, flush=True)
        check(os.path.exists(sc.render.filepath), f"EEVEE renders the swept rope ({sc.render.engine}) -> {sc.render.filepath}")
    finally:
        blenda4d.unregister()
        print("RESULT", "all passed" if not FAIL else f"{len(FAIL)} failed: {FAIL}", flush=True)


main()

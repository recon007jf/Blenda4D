# UI run for the Rope, Rope Belt and Cloth Belt tags: in the try_ui sample scene the Floor gets a Collider tag, a
# spline 2 m up gets a Rope tag from the Object Manager's tag command, a click on its tag icon shows its page and every
# tab is shot; a Hand cube gets the rope's end through a Rope Belt tag (its page shot); the scene is played (the rope
# is carried by the Hand and hangs from it); the pages and the played scene again in the Modern style.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<folder> Blender --factory-startup --enable-event-simulate \
#       --window-geometry 100 60 1700 1000 --python tools/tests/ropes_ui.py
import importlib.util
import math
import os

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["B4D_STEPS"] = ""
spec = importlib.util.spec_from_file_location("try_ui", os.path.join(ROOT, "tools", "try_ui.py"))
ui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ui)
done = ui.PLAN.pop()
W = lambda: bpy.context.window_manager.windows[0]          # noqa: E731
FAIL = []
at = {"xy": (0, 0)}


def check(cond, what):
    print(("B4D ok   " if cond else "B4D FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def redraw():
    for a in W().screen.areas:
        a.tag_redraw()


def tag(name, key):
    ui.select(name)
    with bpy.context.temp_override(window=W()):
        bpy.ops.blenda4d.om_tag(key=key)
    from blenda4d import om_menu
    check(om_menu.has(bpy.data.objects[name], key), f"{name} has the {key} tag (Object Manager tag command)")
    redraw()


def click_tag(name, key):
    """A click on the tag's icon in the object's Object Manager row."""
    from blenda4d import managers
    ob = bpy.data.objects[name]
    k = [t[2] for t in managers._tags(ob)].index(key)
    r = ui.om_region()
    area = next(a for a in W().screen.areas if r in a.regions[:])
    with bpy.context.temp_override(window=W(), area=area, region=r):
        x0, x1 = managers.tag_cell(bpy.context, r, managers.visible_rows(bpy.context), ob, k)
    at["xy"] = (r.x + int((x0 + x1) / 2), ui.row_y(ui.row_index(name)))
    ui.ev("MOUSEMOVE", "NOTHING", *at["xy"])


def click_steps(name, key):
    return [lambda: click_tag(name, key), lambda: None, lambda: ui.ev("LEFTMOUSE", "PRESS", *at["xy"]),
            lambda: None, lambda: ui.ev("LEFTMOUSE", "RELEASE", *at["xy"])]


def subject(name, key):
    s = bpy.context.window_manager.b4d_am_subject
    check(s == f"OTAG:{name}:{key}", f"the click shows the {key} page of {name} ({s!r})")


def tab(t):
    bpy.context.window_manager.b4d_dyn_tab = t
    redraw()


def style(name):
    from blenda4d import style as st
    st.choose(name)
    redraw()


def scene():
    """The Floor, a Hand cube at the rope's left end, and a spline 2 m up."""
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, 80
    sc.frame_set(1)
    for o in list(bpy.data.objects):
        if o.type == "MESH" and o.name != "Floor":
            bpy.data.objects.remove(o)
    with bpy.context.temp_override(window=W()):
        bpy.ops.mesh.primitive_cube_add(size=0.2, location=(-1.0, 0.0, 2.0))
    hand = bpy.context.object
    hand.name = "Hand"
    hand.keyframe_insert("location", frame=1)
    hand.location = (1.5, 0.0, 2.6)
    hand.keyframe_insert("location", frame=50)
    sc.frame_set(1)
    with bpy.context.temp_override(window=W()):
        bpy.ops.curve.primitive_bezier_curve_add(location=(0.0, 0.0, 2.0))
    c = bpy.context.object
    c.name = "Rope"
    c.data.bevel_depth = 0.02                       # so the spline shows as a rope in the view
    redraw()


def menu():
    from blenda4d import om_menu, ropes
    keys = list(om_menu.TAGS)
    i = keys.index("COLLIDER")
    check(keys[i + 1:i + 4] == ["ROPE", "ROPE_BELT", "CLOTH_BELT"],
          f"the tag menu lists Rope, Rope Belt, Cloth Belt after Collider ({keys[i + 1:i + 4]})")
    check(all(om_menu.TAGS[k][1] == ropes.TAGS[k][1] for k in ("ROPE", "ROPE_BELT", "CLOTH_BELT")), "with their names")


def belt():
    c = bpy.data.objects["Rope"]
    with bpy.context.temp_override(window=W()):
        bpy.ops.blenda4d.belt_object(name=c.name, key="ROPE_BELT", object="Hand")
    for i, p in enumerate(c.data.splines[0].bezier_points):
        p.select_control_point = p.select_left_handle = p.select_right_handle = (i == 0)
    with bpy.context.temp_override(window=W()):
        bpy.ops.blenda4d.rope_points(name=c.name, what="BELT_SET")
    from blenda4d import ropes
    b, pts = ropes.belt_of(c)
    check(b is not None and b.name == "Hand" and len(pts) == 1, "Rope Belt: Object Hand, one point belted")
    redraw()


def frame_view():
    from mathutils import Euler
    for a in W().screen.areas:
        if a.type == "VIEW_3D":
            r3 = a.spaces.active.region_3d
            r3.view_perspective = "PERSP"
            r3.view_location = (0.3, 0.0, 1.2)
            r3.view_distance = 6.5
            r3.view_rotation = Euler((math.radians(75), 0.0, math.radians(15))).to_quaternion()
            a.spaces.active.shading.type = "SOLID"


def step():
    sc = bpy.context.scene
    sc.frame_set(sc.frame_current + 1)


def played():
    c = bpy.data.objects["Rope"]
    e = c.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = e.to_mesh()
    pts = [c.matrix_world @ v.co for v in me.vertices]
    e.to_mesh_clear()
    hp = bpy.data.objects["Hand"].matrix_world.translation
    near = min((p - hp).length for p in pts) if pts else 9
    low = min(p.z for p in pts) if pts else 9
    check(near < 0.05, f"playing, the rope's end goes with the Hand ({near * 100:.1f} cm)")
    check(low < hp.z - 1.0, f"and the rest of it hangs down from it (lowest z {low:.2f}, Hand at {hp.z:.2f})")


def finish():
    print("B4D RESULT", "all passed" if not FAIL else f"{len(FAIL)} failed: {FAIL}", flush=True)


N = lambda k=2: [lambda: None] * k                      # noqa: E731
ROPE_TABS = ("ROPE", "CACHE", "FORCES", "BASIC", "ROPE")   # see dynamics_ui.py: the shot after a click can lag a tab


def pages(prefix):
    out = [lambda: ui.select("Rope"), *N(10), *click_steps("Rope", "ROPE"), *N(4), lambda: subject("Rope", "ROPE")]
    for t in ROPE_TABS:
        out += [lambda t=t: tab(t), *N(4), lambda t=t, p=prefix: ui.shot(f"{p}_rope_{t.lower()}")]
    out += [*click_steps("Rope", "ROPE_BELT"), *N(4), lambda: subject("Rope", "ROPE_BELT"),
            *N(4), lambda p=prefix: ui.shot(f"{p}_rope_belt")]
    return out


steps = [scene, frame_view, *N(4), lambda: tag("Floor", "COLLIDER"), lambda: tag("Rope", "ROPE"), menu,
         lambda: tag("Rope", "ROPE_BELT"), belt, *N(4), lambda: ui.shot("classic_rope_start")]
steps += pages("classic")
steps += [step] * 70 + [*N(4), played, lambda: ui.select("Rope"), *N(4), lambda: ui.shot("classic_rope_played")]
steps += [lambda: style("MODERN"), *N(8), lambda: ui.shot("modern_rope_played"),
          lambda: bpy.context.scene.frame_set(1), *N(4)]
steps += pages("modern")
steps += [lambda: style("CLASSIC"), *N(4), finish]
ui.PLAN += steps + [done, lambda: bpy.ops.wm.quit_blender()]

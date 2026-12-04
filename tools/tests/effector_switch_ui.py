# The red X on a MoGraph effector: its effect on the clones stops, it stays in view, and it can still be picked and
# deleted from the Object Manager. The same for a field under it.
#   BLENDER_USER_CONFIG=<scratch> C4DKIT_NO_SESSION=1 Blender --factory-startup --enable-event-simulate \
#       --window-geometry 100 60 1700 1000 --python tools/tests/effector_switch_ui.py
import importlib.util, os, bpy
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["B4D_STEPS"] = ""
spec = importlib.util.spec_from_file_location("try_ui", os.path.join(ROOT, "tools", "try_ui.py"))
ui = importlib.util.module_from_spec(spec); spec.loader.exec_module(ui)
done = ui.PLAN.pop()
res, S = [], {}
W = lambda: bpy.context.window_manager.windows[0]        # noqa: E731


def ok(n, c):
    res.append(c); print("FXS", "ok  " if c else "FAIL", n, flush=True)


def lift():
    """Where the Cloner's clones sit on average (x, y, z)."""
    dg = bpy.context.evaluated_depsgraph_get()
    ps = [i.matrix_world.translation.copy() for i in dg.object_instances if i.is_instance and i.parent and i.parent.original.name == S["gen"]]
    if not ps:
        return None
    m = sum(ps, ps[0] * 0) / len(ps)
    return tuple(round(v, 3) for v in m)


def moved(a, b):
    return a is not None and b is not None and sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5 > 0.5


def build():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    with bpy.context.temp_override(window=W()):
        bpy.ops.mesh.primitive_cube_add(size=0.2)
        bpy.ops.blenda4d.add_kind(kind="cloner")
    gen = bpy.context.view_layer.objects.active
    S["gen"] = gen.name
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    gen.select_set(True); bpy.context.view_layer.objects.active = gen
    with bpy.context.temp_override(window=W()):
        bpy.ops.blenda4d.add_kind(kind="fx_plain")
    fx = bpy.context.view_layer.objects.active
    S["fx"] = fx.name
    fx.b4d_fx_pos = (0.0, 0.0, 100.0)                     # C4D Y up = Blender Z: one metre up
    print("FXS made", gen.name, fx.name, [e.obj.name for e in gen.b4d_fx_list], flush=True)


def s_on():
    S["base"] = lift(); print("FXS lift on", S["base"], flush=True)


def s_off():
    bpy.data.objects[S["fx"]].b4d_enabled = False


def s_off_check():
    fx = bpy.data.objects[S["fx"]]
    z = lift(); print("FXS lift off", z, flush=True)
    ok("switched off: clones go back (%s -> %s)" % (S["base"], z), moved(S["base"], z))
    ok("switched off: still in view, not hidden", not fx.hide_viewport and not fx.hide_get())
    ui.select(S["fx"])
    ok("switched off: can be selected", fx.select_get())
    S["off"] = z


def s_on_again():
    bpy.data.objects[S["fx"]].b4d_enabled = True


def s_on_check():
    z = lift()
    ok("on again: clones move again (%s)" % (z,), z is not None and not moved(z, S["base"]) and moved(z, S["off"]))
    bpy.data.objects[S["fx"]].b4d_enabled = False


def s_delete():
    from blenda4d import roles
    ui.select(S["fx"])
    a = roles.areas(W().screen, "OBJECTS")[0]; r = next(x for x in a.regions if x.type == "WINDOW")
    with bpy.context.temp_override(window=W(), area=a, region=r):
        bpy.ops.blenda4d.delete()
    ok("switched off: can be deleted", S["fx"] not in bpy.data.objects)
    ui.shot("effector_switched_off_deleted")
    print("FXS", "PASS" if all(res) else "FAILED", flush=True)


N = lambda k: [lambda: None] * k                       # noqa: E731
ui.PLAN += [build, *N(3), s_on, s_off, *N(2), s_off_check, s_on_again, *N(2), s_on_check, *N(2), s_delete, done,
            lambda: bpy.ops.wm.quit_blender()]

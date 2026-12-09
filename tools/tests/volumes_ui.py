# UI run of the Volume objects (volumes.py): made through the create-column operator, the Volume Shaper's page with its
# Objects list, a picked row's settings, a filter added from the page's button, then a Volume Skin over the Shaper.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 \
#       --python tools/tests/volumes_ui.py
# Prints "B4D VOL ok ..." per check and "B4D VOL FAIL ..." for every check that does not hold.
import os, runpy, bpy
os.environ["B4D_STEPS"] = "wait"
ns = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "try_ui.py"))
PLAN, _shot = ns["PLAN"], ns["shot"]
_k = {}


def w(): return bpy.context.window_manager.windows[0]


def shot(n):
    for a in w().screen.areas: a.tag_redraw()
    with bpy.context.temp_override(window=w()):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
    _shot(n)


def check(n, ok): print("B4D VOL", "ok" if ok else "FAIL", n, flush=True)


def only(objs):
    for o in bpy.context.scene.objects: o.select_set(False)
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0] if objs else None


def am(ob):
    only([ob]); bpy.context.window_manager.b4d_am_tab = "OBJECT"


def frame():
    area = max((a for a in w().screen.areas if a.type == "VIEW_3D"), key=lambda a: a.width * a.height)
    reg = next(r for r in area.regions if r.type == "WINDOW")
    only([_k["shaper"]])
    with bpy.context.temp_override(window=w(), screen=w().screen, area=area, region=reg):
        bpy.ops.view3d.view_selected()
    am(_k["skin"] if "skin" in _k else _k["shaper"])


def setup():
    from blenda4d import bars, kinds
    for ob in list(bpy.data.objects): bpy.data.objects.remove(ob)
    check("create column has the three Volume buttons",
          [m[0] for m in bars.GROUPS.get("volume", [])] == ["Volume Shaper", "Volume Skin", "Volume Filter"])
    check("Volume menu lists them", [e[1] for e in kinds.menu_items("Volume")] == ["volshaper", "volskin", "volfilter"])
    bpy.ops.blenda4d.add_primitive(kind="cube"); a = bpy.context.object; a.location = (0, 0, 1)
    bpy.ops.blenda4d.add_primitive(kind="sphere"); b = bpy.context.object; b.location = (1, 0, 1.5)
    bpy.ops.blenda4d.add_primitive(kind="cylinder"); c = bpy.context.object; c.location = (-0.5, 0, 1.6)
    bpy.context.view_layer.update()
    only([a, b, c])
    bpy.ops.blenda4d.add_kind(kind="volshaper")
    s = bpy.context.view_layer.objects.active
    _k["shaper"], _k["cyl"], _k["sph"] = s, c, b
    check("Shaper made with three children", s.get("b4d_type") == "volshaper" and len([o for o in s.children]) == 3)
    am(s)


def pick_and_set():
    from blenda4d import volumes
    bpy.ops.blenda4d.vol_pick(owner=_k["shaper"].name, name=_k["cyl"].name)
    _k["cyl"].b4d_vc_mode = "SUBTRACT"
    _k["sph"].b4d_vc_radius = 20.0
    check("picked row is the cylinder", _k["shaper"].b4d_vs_pick == _k["cyl"].name)


def add_filter():
    n = len(_k["shaper"].children)
    bpy.ops.blenda4d.vol_filter(owner=_k["shaper"].name, type="SMOOTH")
    f = [o for o in _k["shaper"].children if o.get("b4d_type") == "volfilter"]
    check("Add Smooth Filter adds a filter under the Shaper", len(_k["shaper"].children) == n + 1 and len(f) == 1)
    _k["filter"] = f[0] if f else None


def shaper_mesh():
    dg = bpy.context.evaluated_depsgraph_get()
    me = _k["shaper"].evaluated_get(dg).to_mesh()
    check("Shaper shows a preview surface", me is not None and len(me.vertices) > 100)
    _k["shaper"].evaluated_get(dg).to_mesh_clear()


def make_skin():
    only([_k["shaper"]])
    bpy.ops.blenda4d.add_kind(kind="volskin")
    sk = bpy.context.view_layer.objects.active
    _k["skin"] = sk
    check("Skin made over the Shaper", sk.get("b4d_type") == "volskin" and _k["shaper"].parent == sk)
    sk.b4d_vm_sharp = True


def skin_mesh():
    dg = bpy.context.evaluated_depsgraph_get()
    ob = _k["skin"].evaluated_get(dg)
    me = ob.to_mesh()
    check("Skin has polygons", me is not None and len(me.polygons) > 100)
    ob.to_mesh_clear()


def add_folder():
    from blenda4d import volumes
    sh = _k["shaper"]
    bpy.ops.blenda4d.vol_pick(owner=sh.name, name=_k["cyl"].name)
    bpy.ops.blenda4d.vol_folder(owner=sh.name)
    f = bpy.data.objects.get(sh.b4d_vs_pick)
    check("Add Folder puts the picked cylinder in a new folder under the Shaper",
          f is not None and volumes.kind(f) == volumes.FOLDER and _k["cyl"].parent == f and f.parent == sh)
    bpy.ops.blenda4d.vol_pick(owner=sh.name, name=_k["cyl"].name)


W = [lambda: None] * 5
PLAN += [setup] + W + [frame] + W + [lambda: shot("vol_shaper_page"), pick_and_set] + W + [lambda: shot("vol_shaper_picked"), add_filter] + W
PLAN += [add_folder] + W + [lambda: shot("vol_folder_rows")]
def add_field():
    flt = _k["filter"]
    bpy.ops.blenda4d.vol_field(owner=flt.name, kind="fd_sphere")
    f = flt.b4d_field_list[0].obj if len(flt.b4d_field_list) else None
    check("Add Field on the filter's Fields tab puts a field in its list", f is not None and f.get("b4d_type") == "fd_sphere")
    if f is not None:
        f.location = (1.0, 0, 1.5)
    only([flt])
    bpy.context.window_manager.b4d_am_tab = "FIELDS"


PLAN += [lambda: (only([_k["filter"]]), setattr(bpy.context.window_manager, "b4d_am_tab", "FILTER"))] + W + [lambda: shot("vol_filter_page"), add_field] + W + [
         lambda: shot("vol_filter_fields"), shaper_mesh, make_skin] + W * 2 + [frame] + W
def inputs_hidden():
    kids = [_k["cyl"], _k["sph"]]
    check("inputs hidden by default", all(o.hide_get() for o in kids))


def pick_sphere():
    only([_k["sph"]])         # as an Object Manager click does


def sphere_shown():
    check("a selected input shows as a wire", not _k["sph"].hide_get() and _k["sph"].display_type == "WIRE")
    check("the other inputs stay hidden", _k["cyl"].hide_get())


def press_c():
    am(_k["skin"])
    _k["n"] = len(bpy.data.objects)
    area = max((a for a in w().screen.areas if a.type == "VIEW_3D"), key=lambda a: a.width * a.height)
    x, y = area.x + area.width // 2, area.y + area.height // 2
    w().event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)
    w().event_simulate("C", "PRESS", x=x, y=y); w().event_simulate("C", "RELEASE", x=x, y=y)


def made_editable():
    ob = bpy.context.view_layer.objects.active
    check("C turns the Skin into a plain polygon object",
          ob is not None and ob.type == "MESH" and "b4d_type" not in ob and len(ob.data.polygons) > 100 and not ob.children)
    check("its inputs and folder are gone", len(bpy.data.objects) == _k["n"] - 6)


PLAN += [skin_mesh, inputs_hidden, lambda: shot("vol_skin_page"), pick_sphere] + W + [sphere_shown, lambda: shot("vol_input_selected"),
         lambda: (am(_k["shaper"]), setattr(_k["shaper"], "b4d_vs_show_inputs", True))] + W + [
         lambda: check("Show Input Objects draws them all", not _k["cyl"].hide_get()), lambda: shot("vol_show_inputs"),
         press_c] + W * 2 + [made_editable, lambda: shot("vol_after_c"), lambda: bpy.ops.wm.quit_blender()]

# Variations leak audit (Dec 9 2026). Runs in a real, windowed Blender 5.2 with Blenda 4D registered from this repo's
# working tree, in a scratch config. Every change is made while a NON-Default variation is shown, then every variation
# is visited in the order Default -> A -> B -> A -> Default -> C, the file is saved and reopened, every variation is
# visited again, the Render Queue renders the scene once per variation, and a last part checks switching with several
# objects selected. Results go to $B4D_OUT/results.json and screenshots to $B4D_OUT/shots.
#
#   BLENDER_USER_CONFIG=<scratch>/config B4D_OUT=<scratch>/out B4D_RQ_DIR=<scratch>/rq \
#     "/Applications/Blender 5.2.app/Contents/MacOS/Blender" --factory-startup --window-geometry 100 60 1700 1000 \
#     --python audit_variations/leak_audit.py
import json
import math
import os
import sys
import time
import traceback

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.environ["B4D_OUT"]
assert os.environ.get("B4D_RQ_DIR"), "point B4D_RQ_DIR at a scratch folder (never Joseph's queue)"
SHOTS = os.path.join(OUT, "shots")
os.makedirs(SHOTS, exist_ok=True)
BLEND = os.path.join(OUT, "audit.blend")
sys.path.insert(0, ROOT)
import blenda4d  # noqa: E402

blenda4d.register()
from blenda4d import generators as G, render_settings as RS, variations as V  # noqa: E402

LOG = []
RESULT = {"visits": [], "notes": [], "errors": [], "rq": {}, "select": {}}


def log(*a):
    s = " ".join(str(x) for x in a)
    print("AUDIT", s, flush=True)
    LOG.append(s)


def sc():
    return bpy.context.scene


def win():
    return bpy.context.window_manager.windows[0]


def v3d():
    w = win()
    a = next((a for a in w.screen.areas if a.type == "VIEW_3D"), None)
    r = next((r for r in a.regions if r.type == "WINDOW"), None) if a else None
    return w, a, r


def op(fn, **kw):
    w, a, r = v3d()
    with bpy.context.temp_override(window=w, area=a, region=r, screen=w.screen):
        return fn(**kw)


def ob(name):
    return bpy.data.objects.get(name)


def select_only(*names):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    last = None
    for n in names:
        o = ob(n)
        if o is not None:
            o.select_set(True)
            last = o
    bpy.context.view_layer.objects.active = last


def principled(mat):
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def uid_of(name):
    return next(v.uid for v in sc().b4d_variations if v.name == name)


def switch(name):
    """What a click on a variation's switch runs."""
    select_only()
    op(bpy.ops.blenda4d.var_switch, uid=uid_of(name))


def shot(name):
    w = win()
    with bpy.context.temp_override(window=w):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
        bpy.ops.screen.screenshot(filepath=os.path.join(SHOTS, name + ".png"))


# --- what the scene shows ---------------------------------------------------------------------------------------

def r3(v):
    return [round(float(x), 3) for x in v]


SOCKETS = {}          # our label -> the Cloner's input name, found at setup


def gval(o, label):
    name = SOCKETS.get(label)
    if o is None or name is None:
        return None
    x = G.gval(o, name)
    if isinstance(x, float):
        return round(x, 3)
    if hasattr(x, "__len__") and not isinstance(x, str):
        return r3(x)
    return x


def eval_verts(o):
    """How many clones the Cloner shows: instances it puts out, plus vertices of its own evaluated mesh."""
    if o is None:
        return None
    dg = bpy.context.evaluated_depsgraph_get()
    n = 0
    for inst in dg.object_instances:
        par = inst.parent.original if inst.parent is not None else None
        if inst.is_instance and par is not None and par.name == o.name:
            n += 1
    e = o.evaluated_get(dg)
    try:
        m = e.to_mesh()
        n += len(m.vertices) * 1000
        e.to_mesh_clear()
    except RuntimeError:
        pass
    return n


def geom(o):
    """How much the object puts into the evaluated scene: vertices of its own mesh, instances it makes, or 1 for a
    light or camera that is in the depsgraph at all."""
    dg = bpy.context.evaluated_depsgraph_get()
    n = 0
    for inst in dg.object_instances:
        src = inst.instance_object.original if inst.is_instance else inst.object.original
        par = inst.parent.original if inst.parent is not None else None
        if (not inst.is_instance and src.name == o.name) or (inst.is_instance and par is not None and par.name == o.name):
            if o.type == "MESH" and not inst.is_instance:
                try:
                    e = inst.object
                    n += len(e.data.vertices)
                except (AttributeError, RuntimeError):
                    n += 1
            else:
                n += 1
    return n


def vis(name):
    """(Enabled check, shown in the viewport, shown in renders, has evaluated geometry) or 'gone'."""
    o = ob(name)
    if o is None:
        return "gone"
    return [bool(getattr(o, "b4d_enabled", True)), bool(o.visible_get()), not o.hide_render, geom(o) > 0]


BORN = ("NewPrim", "NewCloner", "NewMoText", "NewLight", "NewCam", "DupSrc.001")


def observe():
    s = sc()
    logo, key, cl = ob("Logo"), ob("Key"), ob("ClonerD")
    red, green = bpy.data.materials["Red"], bpy.data.materials["Green"]
    o = {
        "Logo.location": r3(logo.location), "Logo.rotation": r3(logo.rotation_euler), "Logo.scale": r3(logo.scale),
        "Logo.material": logo.material_slots[0].material.name if logo.material_slots[0].material else None,
        "Cube2.material": ob("Cube2").material_slots[0].material.name if ob("Cube2").material_slots[0].material else None,
        "Green.base_color": r3(principled(green).inputs["Base Color"].default_value),
        "Red.base_color": r3(principled(red).inputs["Base Color"].default_value),
        "Key.location": r3(key.location), "Fill.location": r3(ob("Fill").location), "Key.energy": round(key.data.energy, 3), "Key.color": r3(key.data.color),
        "ClonerD.Mode": gval(cl, "Mode"), "ClonerD.Count": gval(cl, "Count"),
        "ClonerD.Position": gval(cl, "Position"), "ClonerD.Scale": gval(cl, "Scale"),
        "ClonerD.eval_verts": eval_verts(cl),
        "Box.visibility": vis("Box"), "Box3.visibility": vis("Box3"),
        "Box2.parent": ob("Box2").parent.name if ob("Box2").parent else None,
        "Box2.world_location": r3(ob("Box2").matrix_world.translation),
        "Logo2.world_location": r3(ob("Logo2").matrix_world.translation), "Logo2.visibility": vis("Logo2"),
        "DelMe.exists": ob("DelMe") is not None,
        "DupSrc.visibility": vis("DupSrc"),
        "scene.camera": s.camera.name if s.camera else None,
        "scene.render_setting": V._render_name(s),
        "scene.frame_end": s.frame_end, "scene.resolution_x": s.render.resolution_x,
    }
    for n in BORN:
        o[n + ".visibility"] = vis(n) if ob(n) is not None else "not made yet"
    return o


def same(a, b):
    if a == "OFF" or b == "OFF":
        x = b if a == "OFF" else a
        return isinstance(x, list) and x[0] is False and not (x[1] and x[2] and x[3])
    if a == "ON" or b == "ON":
        x = b if a == "ON" else a
        return isinstance(x, list) and all(x)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, float) or isinstance(b, float):
        try:
            return abs(float(a) - float(b)) < 2e-3
        except (TypeError, ValueError):
            return False
    return a == b


EXP = {}   # variation -> expected observation


def visit(label, name):
    o = observe()
    exp = EXP[name]
    rows = []
    for k, x in exp.items():
        got = o.get(k)
        rows.append({"key": k, "expected": x, "got": got, "ok": same(got, x)})
    RESULT["visits"].append({"label": label, "variation": name, "rows": rows,
                             "active": V.active(sc()).name})
    bad = [r for r in rows if not r["ok"]]
    log(f"VISIT {label} ({name}, shows {V.active(sc()).name}): {len(rows) - len(bad)} ok, {len(bad)} fail")
    for r in bad:
        log(f"   FAIL {r['key']}: expected {r['expected']} got {r['got']}")


# --- the steps ----------------------------------------------------------------------------------------------------

def setup():
    s = sc()
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    s.render.engine = "BLENDER_EEVEE" if "BLENDER_EEVEE" in [i.identifier for i in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items] else s.render.engine
    s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = 160, 90, 100
    try:
        s.eevee.taa_render_samples = 1
    except AttributeError:
        pass
    s.frame_start, s.frame_end = 1, 1
    red, green = bpy.data.materials.new("Red"), bpy.data.materials.new("Green")
    for m, c in ((red, (1, 0, 0, 1)), (green, (0, 1, 0, 1))):
        m.use_nodes = True
        principled(m).inputs["Base Color"].default_value = c
    s.cursor.location = (0, 0, 0)

    def prim(name, loc, kind="cube", mat=red):
        op(bpy.ops.blenda4d.add_primitive, kind=kind)
        o = bpy.context.view_layer.objects.active
        o.name = name
        o.location = loc
        if mat is not None and hasattr(o.data, "materials"):
            if len(o.material_slots):
                o.material_slots[0].material = mat
            else:
                o.data.materials.append(mat)
        return o

    prim("Logo", (0, 0, 0))
    prim("Logo2", (0, 4, 0))
    prim("Cube2", (-4, 0, 0))
    prim("Box", (3, 3, 0))
    prim("Box2", (-3, 3, 0))
    prim("Box3", (3, -3, 0))
    prim("DelMe", (-3, -3, 0))
    prim("DupSrc", (0, -4, 0))
    prim("S1", (6, 0, 0))
    prim("S2", (6, 2, 0))
    ball = prim("Ball", (0, 0, 3), kind="sphere")
    select_only("Ball")
    op(bpy.ops.blenda4d.add_kind, kind="cloner")
    c = bpy.context.view_layer.objects.active
    c.name = "ClonerD"
    fill = bpy.data.objects.new("Fill", bpy.data.lights.new("Fill", "AREA"))
    fill.location = (-2, 1, 3)
    s.collection.objects.link(fill)
    lamp = bpy.data.objects.new("Key", bpy.data.lights.new("Key", "POINT"))
    lamp.data.energy = 100.0
    lamp.location = (3, 0, 3)
    s.collection.objects.link(lamp)
    for n, loc in (("CamD", (0, -14, 6)), ("CamB", (14, 0, 6))):
        cam = bpy.data.objects.new(n, bpy.data.cameras.new(n))
        cam.location = loc
        s.collection.objects.link(cam)
        con = cam.constraints.new("TRACK_TO")
        con.target = ob("Logo")
    s.camera = ob("CamD")
    s.world = s.world or bpy.data.worlds.new("World")
    RS.ensure(s)
    r = s.b4d_rsets.add()
    r.name = "Preview"
    r.values = s.b4d_rsets[0].values
    s.b4d_rsets[0].name = "Final"
    ob("S2").b4d_enabled = False                       # for the selection part: S2 is off everywhere
    # the Cloner's inputs
    mod = G.gen_mod(c)
    names = [it.name for it in mod.node_group.interface.items_tree if getattr(it, "item_type", "") == "SOCKET" and it.in_out == "INPUT"]
    RESULT["notes"].append("Cloner inputs: " + ", ".join(names))
    for label, cands in (("Mode", ("Mode",)), ("Count", ("Count",)), ("Position", ("Position", "Offset")),
                         ("Scale", ("Scale %", "Scale"))):
        SOCKETS[label] = next((n for n in cands if n in names), None)
    log("sockets", SOCKETS)
    select_only()


def snapshot_default():
    d = observe()
    for n in BORN:
        d[n + ".visibility"] = "OFF"     # made in A: off in Default
    d.pop("DupSrc.001.visibility")
    d["DupSrc.001.visibility"] = "OFF"
    EXP["Default"] = d
    RESULT["D0"] = d
    log("Default snapshot", json.dumps(d))


def new_variation(child=False):
    if child:
        sc().b4d_var_index = V.index_of(sc(), uid_of("A"))
    op(bpy.ops.blenda4d.var_new, child=child)
    return V.active(sc())


def set_g(o, label, value):
    s = G.slot(o, SOCKETS[label]) if SOCKETS.get(label) else None
    if s is None:
        RESULT["notes"].append(f"no Cloner input for {label}")
        return
    cur = getattr(*s)
    if hasattr(cur, "__len__") and not isinstance(cur, str):
        setattr(s[0], s[1], value)
    else:
        setattr(s[0], s[1], value)


def mode_other(o):
    """A Cloner mode other than the current one, as its input takes it."""
    s = G.slot(o, SOCKETS["Mode"])
    cur = getattr(*s)
    if isinstance(cur, str):
        for m in ("Radial", "Grid", "Linear", "Honeycomb"):
            if m != cur:
                return m
    return (int(cur) + 1) if isinstance(cur, int) else cur


def steps():
    yield 16                                    # Blenda builds its layout
    setup()
    yield 6
    snapshot_default()
    shot("00_default_setup")

    # ---------------- A ----------------
    new_variation()
    V.active(sc()).name = "A"
    yield 4
    s = sc()
    log("A active, recording:", V.recording(s))
    A = {}
    sc().cursor.location = (2.5, -2.5, 1.0)
    op(bpy.ops.blenda4d.add_primitive, kind="cube"); bpy.context.view_layer.objects.active.name = "NewPrim"; yield 3
    select_only()
    op(bpy.ops.blenda4d.add_kind, kind="cloner"); bpy.context.view_layer.objects.active.name = "NewCloner"; yield 3
    select_only()
    op(bpy.ops.blenda4d.add_kind, kind="motext"); bpy.context.view_layer.objects.active.name = "NewMoText"; yield 3
    op(bpy.ops.object.light_add, type="POINT", location=(-3, 0, 2)); bpy.context.view_layer.objects.active.name = "NewLight"; yield 3
    op(bpy.ops.object.camera_add, location=(0, 10, 3)); bpy.context.view_layer.objects.active.name = "NewCam"; yield 3
    select_only("DupSrc")
    op(bpy.ops.object.duplicate); yield 3
    bpy.context.view_layer.objects.active.location.x += 1.5; yield 3
    RESULT["notes"].append("Duplicate made: " + bpy.context.view_layer.objects.active.name)
    select_only("DelMe")
    op(bpy.ops.object.delete); yield 3
    select_only()
    sc().cursor.location = (0, 0, 0)
    for n in BORN:
        A[n + ".visibility"] = "ON"
    A["NewCloner.visibility"] = [True, True, True, False]     # on, but a Cloner with no children makes no geometry
    A["DelMe.exists"] = False                   # deleted in A
    # As in C4D (Take Manager help: the Main take holds the elements and their relations, takes only vary the
    # properties of existing elements), deleting an object deletes it from the scene and from every variation.
    EXP["Default"]["DelMe.exists"] = False
    # generator settings
    cl = ob("ClonerD")
    select_only("ClonerD")
    newmode = mode_other(cl)
    set_g(cl, "Mode", newmode); yield 3
    A["ClonerD.Mode"] = newmode
    cnt = gval(cl, "Count")
    if cnt is not None:
        set_g(cl, "Count", int(cnt) + 4); yield 3
        A["ClonerD.Count"] = int(cnt) + 4
    pos = gval(cl, "Position")
    if pos is not None:
        set_g(cl, "Position", (0.0, 0.0, 7.0) if isinstance(pos, list) else float(pos) + 2.0); yield 3
        A["ClonerD.Position"] = [0.0, 0.0, 7.0] if isinstance(pos, list) else round(float(pos) + 2.0, 3)
    scl = gval(cl, "Scale")
    if scl is not None:
        set_g(cl, "Scale", (150.0, 150.0, 150.0) if isinstance(scl, list) else float(scl) + 50.0); yield 3
        A["ClonerD.Scale"] = [150.0] * 3 if isinstance(scl, list) else round(float(scl) + 50.0, 3)
    select_only()
    yield 3
    A["ClonerD.eval_verts"] = "OBSERVED"
    # transforms
    ob("Logo").location = (1, 2, 0); yield 2
    ob("Logo").rotation_euler = (0, 0, 0.5); yield 2
    ob("Logo").scale = (1.5, 1.5, 1.5); yield 2
    A.update({"Logo.location": [1, 2, 0], "Logo.rotation": [0, 0, 0.5], "Logo.scale": [1.5, 1.5, 1.5]})
    ob("Key").location = (-3, -3, 4); yield 2
    ob("Key").data.energy = 777.0; yield 2
    ob("Key").data.color = (1.0, 0.2, 0.2); yield 2
    A.update({"Key.location": [-3, -3, 4], "Key.energy": 777.0, "Key.color": [1.0, 0.2, 0.2]})
    # a light moved with the Move tool's operator (G in the viewport), then an undo and another move
    select_only("Fill")
    op(bpy.ops.transform.translate, value=(0, 0, 2)); yield 3
    bpy.ops.ed.undo_push(message="move fill"); yield 2
    op(bpy.ops.transform.translate, value=(1, 0, 0)); yield 3
    bpy.ops.ed.undo_push(message="move fill 2"); yield 2
    op(bpy.ops.ed.undo); yield 6
    op(bpy.ops.transform.translate, value=(0, 1, 0)); yield 3
    bpy.ops.ed.undo_push(message="move fill 3"); yield 2
    select_only()
    A["Fill.location"] = [-2, 2, 5]
    # materials
    ob("Logo").material_slots[0].material = bpy.data.materials["Green"]; yield 3
    principled(bpy.data.materials["Green"]).inputs["Base Color"].default_value = (0.0, 0.0, 1.0, 1.0); yield 3
    fresh = bpy.data.materials.new("Fresh"); fresh.use_nodes = True
    ob("Cube2").material_slots[0].material = fresh; yield 3
    A.update({"Logo.material": "Green", "Green.base_color": [0, 0, 1, 1], "Cube2.material": "Fresh"})
    # visibility and parenting
    ob("Box").b4d_enabled = False; yield 3
    ob("Box3").b4d_vis_render = "OFF"; yield 3
    A["Box.visibility"] = "OFF"
    A["Box3.visibility"] = [True, True, False, True]
    b2 = ob("Box2"); mw = b2.matrix_world.copy()
    b2.parent = ob("ClonerD"); b2.matrix_parent_inverse.identity(); b2.matrix_world = mw; yield 3
    A["Box2.parent"] = "ClonerD"
    # As in C4D (Take Manager help: the Main take holds the elements' relations, hierarchies included), a parent
    # change is the scene's own and shows in every variation.
    EXP["Default"]["Box2.parent"] = "ClonerD"
    A["Box2.world_location"] = "OBSERVED"
    select_only("Logo2")
    op(bpy.ops.blenda4d.add_kind, kind="cloner"); bpy.context.view_layer.objects.active.name = "WrapCloner"; yield 3
    select_only()
    A["Logo2.world_location"] = "OBSERVED"
    A["Logo2.visibility"] = "OBSERVED"
    # camera, render setting, frames, resolution
    sc().camera = ob("CamB"); yield 3
    sc().b4d_rs_index = 1; yield 3                  # Preview, as a click in the render-setting list does
    sc().frame_end = 2; yield 2
    sc().render.resolution_x = 120; yield 3
    A.update({"scene.camera": "CamB", "scene.render_setting": "Preview", "scene.frame_end": 2, "scene.resolution_x": 120})
    yield 4
    A0 = observe()
    RESULT["A0"] = A0
    EXP["A"] = dict(EXP["Default"])
    for k, x in A.items():
        EXP["A"][k] = A0.get(k) if x == "OBSERVED" else x
    # own change shows right after the edit
    RESULT["visits"].append({"label": "A right after its edits", "variation": "A", "active": "A", "rows": [
        {"key": k, "expected": EXP["A"][k], "got": A0.get(k), "ok": same(A0.get(k), EXP["A"][k])} for k in EXP["A"]]})
    shot("01_A_after_edits")

    # ---------------- B (sibling of A) ----------------
    select_only()
    new_variation()
    V.active(sc()).name = "B"
    yield 4
    B0_before = observe()
    RESULT["B_start"] = B0_before
    ob("Logo").location = (0, -3, 0); yield 2
    ob("Key").data.energy = 500.0; yield 2
    sc().render.resolution_x = 140; yield 3             # B uses Default's render setting (Final)
    EXP["B"] = dict(EXP["Default"])
    EXP["B"].update({"Logo.location": [0, -3, 0], "Key.energy": 500.0, "scene.resolution_x": 140})
    D_before_B = dict(EXP["Default"])
    # As in C4D, a render setting is one item that variations pick (Take Manager help: each take is given a render
    # setting); B uses Default's Final, so editing Final's resolution in B edits it for Default too.
    EXP["Default"]["scene.resolution_x"] = 140
    shot("02_B_after_edits")

    # ---------------- C (child of A) ----------------
    select_only()
    new_variation(child=True)
    V.active(sc()).name = "C"
    yield 4
    RESULT["C_start"] = observe()
    ob("Logo").scale = (3, 3, 3); yield 2
    ob("Key").data.color = (0.2, 0.2, 1.0); yield 2
    EXP["C"] = dict(EXP["A"])
    EXP["C"].update({"Logo.scale": [3, 3, 3], "Key.color": [0.2, 0.2, 1.0]})
    yield 3
    visit("C right after its edits", "C")
    # what C started with = A
    RESULT["visits"].append({"label": "C as created (inherits A)", "variation": "C", "active": "C", "rows": [
        {"key": k, "expected": EXP["A"][k], "got": RESULT["C_start"].get(k), "ok": same(RESULT["C_start"].get(k), EXP["A"][k])}
        for k in EXP["A"]]})
    RESULT["visits"].append({"label": "B as created (Default, nothing of A)", "variation": "B", "active": "B", "rows": [
        {"key": k, "expected": D_before_B[k], "got": B0_before.get(k), "ok": same(B0_before.get(k), D_before_B[k])}
        for k in D_before_B]})

    # an edit to A after C exists reaches C (C does not change the Key's energy)
    switch("A"); yield 5
    ob("Key").data.energy = 888.0; yield 4
    EXP["A"]["Key.energy"] = 888.0
    EXP["C"]["Key.energy"] = 888.0
    visit("A edited after C was made", "A")

    # ---------------- the round trip ----------------
    for label, name in (("1 Default", "Default"), ("2 A", "A"), ("3 B", "B"), ("4 A", "A"), ("5 Default", "Default"),
                        ("6 C", "C"), ("7 Default", "Default")):
        switch(name)
        yield 5
        visit(label, name)
        shot(f"10_{label.replace(' ', '_')}")

    # ---------------- save and reopen ----------------
    select_only()
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)
    yield 3
    bpy.ops.wm.open_mainfile(filepath=BLEND)
    yield 12
    visit("reopen (Default shown at save)", "Default")
    for label, name in (("reopen A", "A"), ("reopen B", "B"), ("reopen C", "C"), ("reopen Default", "Default")):
        switch(name)
        yield 5
        visit(label, name)
        shot(f"20_{label.replace(' ', '_')}")

    # ---------------- what each variation renders in Blenda itself ----------------
    for name in ("Default", "A", "B", "C"):
        switch(name)
        yield 4
        sc().render.filepath = os.path.join(OUT, "app", name + "_")
        sc().frame_set(1)
        bpy.ops.render.render()
        f = os.path.join(OUT, "app", name + "_0001.png")
        os.makedirs(os.path.dirname(f), exist_ok=True)
        bpy.data.images["Render Result"].save_render(f, scene=sc())
        RESULT["rq"].setdefault("app", {})[name] = {"file": f,
                                                    "res": [sc().render.resolution_x, sc().render.resolution_y],
                                                    "frames": [sc().frame_start, sc().frame_end],
                                                    "camera": sc().camera.name}
        yield 2
    switch("Default")
    yield 4
    bpy.ops.wm.save_mainfile()
    yield 3

    # ---------------- Render Queue: Add Current Scene with All Variations ----------------
    from blenda4d import render_queue as RQ
    RQ.S.jobs.clear()
    op(bpy.ops.blenda4d.rq_add_current, all_variations=True)
    t0 = time.time()
    while any(not j.get("probed") for j in RQ.S.jobs) and time.time() - t0 < 120:
        yield 4
    names = {u: n for u, n in (RQ.S.jobs[0]["variations"] if RQ.S.jobs else [])}
    os.makedirs(os.path.join(OUT, "rq_out"), exist_ok=True)
    for j in RQ.S.jobs:
        uid = j["variation"] if j["variation"] >= 0 else j["variation_default"]
        j["output"] = os.path.join(OUT, "rq_out", names.get(uid, str(uid)) + "_")
        j["_name"] = names.get(uid, str(uid))
    RESULT["rq"]["jobs_probe"] = [{k: j.get(k) for k in ("_name", "variation", "variation_default", "camera_default",
                                                         "rset_default", "frames", "by_variation", "status", "message")}
                                  for j in RQ.S.jobs]
    RQ.start()
    t0 = time.time()
    while time.time() - t0 < 600:
        yield 4
        if all(j["status"] in ("finished", "done", "error", "failed", "stopped") for j in RQ.S.jobs):
            break
    RESULT["rq"]["jobs"] = [{"name": j.get("_name"), "status": j["status"], "message": j.get("message"),
                             "output": j["output"], "frames": j.get("frames")} for j in RQ.S.jobs]
    compare_renders()

    # ---------------- several objects selected while switching ----------------
    switch("A")
    yield 4
    ob("S1").b4d_enabled = False                       # A: S1 off (S2 is off everywhere)
    yield 4
    switch("Default")
    yield 4
    sel = {"before": {"S1": vis("S1"), "S2": vis("S2")}}
    for name in ("A", "Default"):
        select_only("S1", "S2")                        # both selected, as a user may leave them
        op(bpy.ops.blenda4d.var_switch, uid=uid_of(name))
        yield 4
        sel[name] = {"S1": vis("S1"), "S2": vis("S2")}
    RESULT["select"] = sel
    log("selection part", json.dumps(sel))
    finish()


def pixels(path):
    img = bpy.data.images.load(path, check_existing=False)
    w, h = img.size
    buf = [0.0] * (w * h * 4)
    img.pixels.foreach_get(buf)
    bpy.data.images.remove(img)
    return (w, h), buf


def compare_renders():
    app = RESULT["rq"].get("app", {})
    out = {}
    for j in RESULT["rq"].get("jobs", []):
        name = j["name"]
        f = j["output"] + "0001.png"
        row = {"rq_file": f, "exists": os.path.exists(f)}
        if name in app and os.path.exists(f) and os.path.exists(app[name]["file"]):
            sa, pa = pixels(app[name]["file"])
            sb, pb = pixels(f)
            row["size_app"], row["size_rq"] = list(sa), list(sb)
            if sa == sb:
                row["mean_diff"] = round(sum(abs(x - y) for x, y in zip(pa, pb)) / len(pa), 4)
        out[name] = row
        # what the app and the queue each render, compared across variations
    RESULT["rq"]["compare"] = out
    # also: do the queue's renders of different variations differ from each other at all
    files = {n: r["rq_file"] for n, r in out.items() if r.get("exists")}
    pair = {}
    ns = sorted(files)
    for i, a in enumerate(ns):
        for b in ns[i + 1:]:
            sa, pa = pixels(files[a]); sb, pb = pixels(files[b])
            pair[f"{a}-{b}"] = round(sum(abs(x - y) for x, y in zip(pa, pb)) / len(pa), 4) if sa == sb else "size differs"
    RESULT["rq"]["rq_pairwise"] = pair
    log("RQ compare", json.dumps(out), json.dumps(pair))


def finish():
    with open(os.path.join(OUT, "results.json"), "w") as f:
        json.dump(RESULT, f, indent=1, default=str)
    with open(os.path.join(OUT, "log.txt"), "w") as f:
        f.write("\n".join(LOG))
    log("DONE")


_gen = [None]
_wait = [0]


def tick():
    if _wait[0] > 0:
        _wait[0] -= 1
        return 0.25
    try:
        if _gen[0] is None:
            _gen[0] = steps()
        n = next(_gen[0])
        _wait[0] = int(n or 1)
    except StopIteration:
        bpy.ops.wm.quit_blender()
        return None
    except Exception:
        RESULT["errors"].append(traceback.format_exc())
        traceback.print_exc()
        finish()
        bpy.ops.wm.quit_blender()
        return None
    return 0.25


bpy.app.timers.register(tick, first_interval=2, persistent=True)

# Do recorded stand-ins (get/set properties that write another setting) break round trips? Real, windowed Blender 5.2
# with Blenda 4D from this repo. Writes $B4D_OUT/proxy_roundtrip.json.
#   BLENDER_USER_CONFIG=<scratch>/config B4D_OUT=<scratch>/out \
#     "/Applications/Blender 5.2.app/Contents/MacOS/Blender" --factory-startup --window-geometry 100 60 1700 1000 \
#     --python audit_variations/proxy_roundtrip.py
import json
import math
import os
import sys
import traceback

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.environ["B4D_OUT"]
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, ROOT)
import blenda4d  # noqa: E402

blenda4d.register()
from blenda4d import variations as V  # noqa: E402

ROWS = []


def r3(v):
    return [round(float(x), 3) for x in v]


def check(case, what, got, exp):
    ok = (abs(got - exp) < 1e-3) if isinstance(exp, float) else got == exp
    ROWS.append({"case": case, "check": what, "expected": exp, "got": got, "ok": ok})
    print("RT", "ok  " if ok else "FAIL", case, what, "expected", exp, "got", got, flush=True)


def win():
    w = bpy.context.window_manager.windows[0]
    a = next(a for a in w.screen.areas if a.type == "VIEW_3D")
    return w, a, next(r for r in a.regions if r.type == "WINDOW")


def op(fn, **kw):
    w, a, r = win()
    with bpy.context.temp_override(window=w, area=a, region=r, screen=w.screen):
        return fn(**kw)


def sc():
    return bpy.context.scene


def uid(name):
    return next(v.uid for v in sc().b4d_variations if v.name == name)


def switch(name):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    op(bpy.ops.blenda4d.var_switch, uid=uid(name))


def prim(name):
    op(bpy.ops.blenda4d.add_primitive, kind="cube")
    o = bpy.context.view_layer.objects.active
    o.name = name
    return o


def changes_of(name, ob):
    v = V.find(sc(), uid(name))
    ref = V.ref_of(ob)
    return sorted(k.split("\t")[1] for k in V.changes(v) if k.startswith(ref + "\t"))


def steps():
    yield 16
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    P, Q, R = prim("P"), prim("Q"), prim("R")
    op(bpy.ops.object.text_add)
    T = bpy.context.view_layer.objects.active
    T.name = "T"
    op(bpy.ops.object.camera_add)
    C = bpy.context.view_layer.objects.active
    C.name = "C"
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    yield 4
    op(bpy.ops.blenda4d.var_new)
    V.active(sc()).name = "A"
    yield 4

    # 1. Record without Position/Rotation/Scale: scaling P should then belong to every variation
    sc().b4d_var_what = {w[0] for w in V.WHAT} - {"TRANSFORM"}
    yield 2
    P.scale = (1, 1, 3)
    yield 4
    sc().b4d_var_what = {w[0] for w in V.WHAT}
    yield 2
    check("1 scale with Transform not recorded", "changes A recorded for P", changes_of("A", P), [])
    switch("Default"); yield 4
    check("1 scale with Transform not recorded", "P.scale in Default", r3(P.scale), [1, 1, 3])
    switch("A"); yield 4
    check("1 scale with Transform not recorded", "P.scale back in A", r3(P.scale), [1, 1, 3])

    # 2. Scale Q in A (non-uniform), then Remove from Variation its Scale change
    Q.scale = (1, 1, 3)
    yield 4
    check("2 remove Scale from A", "changes A recorded for Q", changes_of("A", Q), ["scale"])
    V.remove_change(sc(), uid("A"), [V.make_key(Q, "scale")])
    yield 4
    check("2 remove Scale from A", "Q.scale in A right after removing", r3(Q.scale), [1, 1, 1])
    switch("Default"); yield 4
    switch("A"); yield 4
    check("2 remove Scale from A", "Q.scale in A after Default -> A", r3(Q.scale), [1, 1, 1])

    # 3. Rotate R a quarter turn about X in A, then Remove from Variation its Rotation change
    R.rotation_euler = (math.pi / 2, 0, 0)
    yield 4
    check("3 remove Rotation from A", "changes A recorded for R", changes_of("A", R), ["rotation_euler"])
    V.remove_change(sc(), uid("A"), [V.make_key(R, "rotation_euler")])
    yield 4
    switch("Default"); yield 4
    switch("A"); yield 4
    check("3 remove Rotation from A", "R.rotation in A after Default -> A", r3(R.rotation_euler), [0, 0, 0])

    # 4. Text size and alignment in A, then remove the real settings' changes
    T.data.size = 2.0
    T.data.align_x = "RIGHT"
    yield 4
    check("4 text size/align", "changes A recorded for the text's data", changes_of("A", T.data), ["align_x", "size"])
    V.remove_change(sc(), uid("A"), [V.make_key(T.data, "size"), V.make_key(T.data, "align_x")])
    yield 4
    switch("Default"); yield 4
    switch("A"); yield 4
    check("4 text size/align", "T size, align in A after removing", [round(T.data.size, 3), T.data.align_x], [1.0, "LEFT"])

    # 5. Camera tint opacity in A, then remove the real setting's change
    a0 = round(C.data.passepartout_alpha, 3)
    C.data.passepartout_alpha = 0.2
    yield 4
    check("5 camera tint opacity", "changes A recorded for the camera's data", changes_of("A", C.data), ["passepartout_alpha"])
    V.remove_change(sc(), uid("A"), [V.make_key(C.data, "passepartout_alpha")])
    yield 4
    switch("Default"); yield 4
    switch("A"); yield 4
    check("5 camera tint opacity", "opacity in A after removing", round(C.data.passepartout_alpha, 3), a0)

    with open(os.path.join(OUT, "proxy_roundtrip.json"), "w") as f:
        json.dump(ROWS, f, indent=1)
    print("RT DONE", flush=True)


_g = [None]
_w = [0]


def tick():
    if _w[0] > 0:
        _w[0] -= 1
        return 0.25
    try:
        if _g[0] is None:
            _g[0] = steps()
        _w[0] = next(_g[0]) or 1
    except StopIteration:
        bpy.ops.wm.quit_blender()
        return None
    except Exception:
        traceback.print_exc()
        with open(os.path.join(OUT, "proxy_roundtrip.json"), "w") as f:
            json.dump(ROWS + [{"error": traceback.format_exc()}], f, indent=1)
        bpy.ops.wm.quit_blender()
        return None
    return 0.25


bpy.app.timers.register(tick, first_interval=2, persistent=True)

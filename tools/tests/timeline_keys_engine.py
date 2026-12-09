# Headless test of timeline_keys.py, the Keys section of the right-click menu on any value: Previous and Next Key
# land on the right frames, each option (direction, whole vector, which keys to delete) changes the result, Show Track
# picks the track and opens its page, the section is drawn only for values with keys, it finds a node socket's keys,
# a linked object with the same name as a local one is told apart, and switching Blenda mode off leaves Blender's menu as it was.
#   Blender -b --factory-startup --python tools/tests/timeline_keys_engine.py -- <scratch folder>
import os
import sys
import traceback
from types import SimpleNamespace

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
OUT = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else os.path.join(ROOT, "..", "scratch")
MENU = bpy.types.UI_MT_button_context_menu
before = list(MENU._dyn_ui_initialize())        # Blender's own draw, and anything other add-ons added

import blenda4d  # noqa: E402,F401
from blenda4d import anim as A, switch, timeline_edit as E  # noqa: E402

switch._register_mode()
from blenda4d import timeline_keys as K  # noqa: E402

fails = []


def check(ok, msg):
    if not ok:
        fails.append(msg)
        print("FAIL", msg, flush=True)
    else:
        print("ok  ", msg, flush=True)


sc = bpy.context.scene
ob = bpy.data.objects["Cube"]
for o in sc.objects:
    o.select_set(o is ob)
bpy.context.view_layer.objects.active = ob
_aim = [None]                               # the value a right-click was on: (data-block, path, index)


def on(whole=False):
    """The settings the menu writes into its items for the aimed value."""
    b, p, i = _aim[0]
    return {"block": K.ref(b), "path": p, "index": i, "whole": whole}


def keys():
    """Fresh keys: Position X at 10 and 30, Position Y at 20, Rotation Z at 25; Position Z has none."""
    ob.animation_data_clear()
    for path, index, frames in (("location", 0, (10, 30)), ("location", 1, (20,)), ("rotation_euler", 2, (25,))):
        for f in frames:
            ob.keyframe_insert(path, index=index, frame=f)
    sc.frame_set(1)


def frames():
    """{(path, index): [frames]} of every track the cube has."""
    return {(fc.data_path, fc.array_index): sorted(round(k.co.x) for k in fc.keyframe_points) for fc in A.curves_of(ob)}


def go(forward=True, whole=False):
    r = bpy.ops.blenda4d.key_go(forward=forward, **on(whole))
    return r, sc.frame_current


def delete(span, whole=False, at=None):
    keys()
    if at is not None:
        sc.frame_set(at)
    bpy.ops.blenda4d.key_delete(span=span, **on(whole))
    return frames()


def test_registered():
    check(K._section in MENU.draw._draw_funcs, "the Keys section is in Blender's button menu while Blenda mode is on")
    check(all(hasattr(bpy.types, c.__name__) for c in K.classes), "the operators are registered")


def test_go():
    keys()
    _aim[0] = (ob, "location", 0)
    check(go() == ({"FINISHED"}, 10), "Next Key from frame 1 lands on Position X's first key (10)")
    check(go() == ({"FINISHED"}, 30), "Next Key again skips Position Y's key at 20 and lands on 30")
    check(go() == ({"CANCELLED"}, 30), "Next Key past the last key stays put")
    check(go(forward=False) == ({"FINISHED"}, 10), "Forward off: Previous Key goes back to 10")
    check(go(forward=True, whole=True) == ({"FINISHED"}, 20), "Whole Vector: Next Key from 10 stops at Y's key (20)")
    _aim[0] = (ob, "location", 2)
    sc.frame_set(1)
    check(go() == ({"CANCELLED"}, 1), "Position Z alone has no keys: nothing moves")
    check(go(whole=True) == ({"FINISHED"}, 10), "Position Z with Whole Vector follows X and Y's keys")
    _aim[0] = (ob, "rotation_euler", 2)
    sc.frame_set(1)
    check(go() == ({"FINISHED"}, 25), "another value (Rotation Z) has its own keys (25)")
    _aim[0] = (ob, "location", -1)
    sc.frame_set(1)
    check(go(whole=False) == ({"FINISHED"}, 10), "opened on the whole vector (index -1): every part counts")


def test_delete():
    _aim[0] = (ob, "location", 0)
    sc.frame_preview_end, sc.frame_preview_start = 35, 15     # the end first: Blender keeps the start below it
    rot = {("rotation_euler", 2): [25]}
    got = delete("FRAME", at=30)
    check(got == {("location", 0): [10], ("location", 1): [20], **rot}, f"This Frame at 30 takes X's key at 30 only: {got}")
    got = delete("FRAME", at=12)
    check(got == {("location", 0): [10, 30], ("location", 1): [20], **rot}, f"This Frame off a key deletes nothing: {got}")
    got = delete("PREVIEW")
    check(got == {("location", 0): [10], ("location", 1): [20], **rot}, f"Preview Range (15-35) takes X's 30: {got}")
    got = delete("PREVIEW", whole=True)
    check(got == {("location", 0): [10], **rot}, f"Preview Range with Whole Vector also takes Y, and its empty track: {got}")
    got = delete("ALL")
    check(got == {("location", 1): [20], **rot}, f"All takes every X key and X's track: {got}")
    got = delete("ALL", whole=True)
    check(got == rot, f"All with Whole Vector leaves only the rotation: {got}")


def test_track():
    keys()
    _aim[0] = (ob, "location", 1)
    E._picked.clear()
    r = bpy.ops.blenda4d.key_track(**on())
    wm = bpy.context.window_manager
    picked = set(E._picked)
    check(r == {"FINISHED"} and len(picked) == 1 and picked.pop().endswith(":location:1"), "Show Track picks Position Y")
    check(wm.b4d_am_subject == "TRACK:", "Show Track opens the Track page")
    bpy.ops.blenda4d.key_track(**on(True))
    check(len(E._picked) == 2, "Show Track with Whole Vector picks X and Y")
    _aim[0] = (ob, "scale", 0)
    check(bpy.ops.blenda4d.key_track(**on()) == {"CANCELLED"}, "a value with no keys has no track to show")


def drawn(aim):
    """The Keys section's items for a value: (operator, label, settings)."""
    return [(i, label, SimpleNamespace(**settings)) for i, label, _icon, settings in K.menu_items(aim)]


def test_section():
    keys()
    check(drawn((ob, "scale", 0)) == [], "a value with no keys gets no Keys section")
    check(drawn(None) == [], "a button that is not a value gets no Keys section")
    ops = drawn((ob, "location", 0))
    check(len(ops) == 6 and not any(o[2].whole for o in ops), f"Position X: six items on X alone ({len(ops)})")
    check(all(o[2].block == "objects|Cube||" and o[2].path == "location" and o[2].index == 0 for o in ops),
          "each item carries the value it was opened on")
    check([o[2].span for o in ops if o[0] == "blenda4d.key_delete"] == ["FRAME", "PREVIEW", "ALL"], "the three delete items")
    check(all(o[2].whole for o in drawn((ob, "location", 2))), "Position Z (no keys of its own): items act on X, Y and Z")
    check(all(o[2].whole for o in drawn((ob, "location", -1))), "opened on the vector: items act on every part")
    nxt = next(o for o in drawn((ob, "location", 0)) if o[1] == "Next Key")
    sc.frame_set(1)
    bpy.ops.blenda4d.key_go(**vars(nxt[2]))
    check(sc.frame_current == 10, "the Next Key item, run with the settings the menu gave it, goes to 10")


def test_under_mouse():
    keys()
    real = K.target
    K.target = lambda context: (ob, "location", 1)         # no value written: the one under the mouse
    try:
        sc.frame_set(1)
        bpy.ops.blenda4d.key_go()
        check(sc.frame_current == 20, "with no value written, the item uses the value under the mouse (Y: 20)")
    finally:
        K.target = real


def test_target():
    keys()
    t = K.target(SimpleNamespace(property=(ob, "location", 1)))
    check(t == (ob, "location", 1), f"a row of the object: {t}")
    t = K.target(SimpleNamespace(property=(ob, "b4d_pos", 1)))
    check(t == (ob, "location", 2), f"Coord. page P . Y (Y up) is Blender's Position Z: {t}")
    t = K.target(SimpleNamespace(property=(ob, "b4d_rot", 2)))
    check(t == (ob, "rotation_euler", 1), f"Coord. page R . Z is Blender's Rotation Y: {t}")
    t = K.target(SimpleNamespace(property=(ob, "b4d_scale", -1)))
    check(t == (ob, "scale", -1), f"the whole Coord. Scale vector: {t}")
    mat = bpy.data.materials.new("Keys Test")
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    sock = bsdf.inputs["Roughness"]
    sock.keyframe_insert("default_value", frame=40)
    block, path, index = K.target(SimpleNamespace(property=(sock, "default_value", -1)))
    check(block == mat.node_tree and path.endswith(".default_value"), f"a node socket gives its material's tree: {path}")
    check(K.ref(block) == "materials|Keys Test|node_tree|" and K.resolve(K.ref(block)) == mat.node_tree,
          f"a material's own nodes are written and found again: {K.ref(block)}")
    _aim[0] = (block, path, index)
    sc.frame_set(1)
    check(go() == ({"FINISHED"}, 40), "Next Key on a material value goes to its key")
    check(K.target(SimpleNamespace(property=None)) is None, "no value under the mouse: nothing")


def test_linked():
    """A linked object named like a local one: each is written and found again as itself."""
    path = os.path.join(OUT, "timeline_keys_lib.blend")
    src = bpy.data.objects.new("Twin", None)
    bpy.data.libraries.write(path, {src}, fake_user=True)
    bpy.data.objects.remove(src)
    local = bpy.data.objects.new("Twin", None)
    with bpy.data.libraries.load(path, link=True) as (_src, dst):
        dst.objects = ["Twin"]
    linked = dst.objects[0]
    check(linked is not None and linked.library is not None and local.library is None, "a local and a linked Twin")
    check(K.resolve(K.ref(local)) == local and K.resolve(K.ref(linked)) == linked and K.ref(local) != K.ref(linked),
          f"each Twin is found again as itself: {K.ref(local)} / {K.ref(linked)}")


def test_switch():
    switch._unregister_mode()
    after = list(getattr(MENU.draw, "_draw_funcs", []))
    check(after == before, "Blenda mode off: Blender's button menu is exactly as it was")
    check(not hasattr(bpy.types, "BLENDA4D_OT_key_go"), "Blenda mode off: the operators are gone")
    switch._register_mode()
    check(K._section in MENU.draw._draw_funcs and MENU.draw._draw_funcs.count(K._section) == 1, "on again: once")


for t in (test_registered, test_go, test_delete, test_track, test_section, test_under_mouse, test_target, test_linked, test_switch):
    try:
        t()
    except Exception:
        traceback.print_exc()
        fails.append("exception in " + t.__name__)
print("TIMELINE KEYS RESULT", "PASS" if not fails else f"FAIL {len(fails)}: {fails}", flush=True)

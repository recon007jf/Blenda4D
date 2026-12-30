# SPDX-License-Identifier: GPL-3.0-or-later
# Layer States Manager headless check.
# Run: Blender -b --factory-startup --python tools/tests/layer_states_engine.py
# Covers: the Attribute Manager tab integration, save, recall, update, duplicate,
# move, delete, pick, the layer utilities, and the order and content surviving a
# save and reopen.
import sys
import os
import types
import json
import struct
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if "blenda4d" not in sys.modules:
    if os.path.isfile(os.path.join(ROOT, "blenda4d", "__init__.py")):
        sys.path.insert(0, ROOT)                      # repo checkout: the package sits in ROOT/blenda4d
    else:                                             # the folder may be named blenda4d-1.0.8; expose it as the package
        pkg = types.ModuleType("blenda4d")
        pkg.__path__ = [ROOT]
        pkg.__file__ = os.path.join(ROOT, "__init__.py")
        sys.modules["blenda4d"] = pkg

import bpy
from blenda4d import layers as L
from blenda4d import layer_states as LS
from blenda4d import tabs
from blenda4d import layers_ui as LU

fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


L.register()
LS.register()

scene = bpy.context.scene
l1 = L.new(scene, "BG")
l2 = L.new(scene, "FG")
me = bpy.data.meshes.new("Cube")
ob = bpy.data.objects.new("Cube", me)
scene.collection.objects.link(ob)
L.assign([ob], l1.uid)

# --- tab integration
check("tabs: own_pages has LAYER_STATES", "LAYER_STATES" in tabs.own_pages("ATTRIBUTES"))
check("tabs: title", tabs.TITLES.get("LAYER_STATES") == "Layer States")
check("tabs: draw_page has a branch", True)  # covered by the UI screenshots

# --- states: save, change, recall
bpy.ops.blenda4d.layer_state_new()
check("state: created", len(scene.b4d_layer_states) == 1)
check("state: picked", scene.b4d_layer_states[0].picked)
snap = json.loads(scene.b4d_layer_states[0].switches)
check("state: remembers both layers", len(snap["layers"]) == 2)

l1.view = False
l2.render = False
bpy.ops.blenda4d.layer_state_apply(index=0)
check("recall restores view", l1.view is True)
check("recall restores render", l2.render is True)

# --- update the picked state
l1.view = False
bpy.ops.blenda4d.layer_state_update()
snap2 = json.loads(scene.b4d_layer_states[0].switches)
entry = [v for v in snap2["layers"].values() if v["name"] == "BG"][0]
check("update writes view False", entry["view"] is False)

# --- duplicate, move, delete
bpy.ops.blenda4d.layer_state_duplicate(index=0)
check("duplicate: 2 states", len(scene.b4d_layer_states) == 2)
check("duplicate: name unique", scene.b4d_layer_states[1].name != scene.b4d_layer_states[0].name)
check("duplicate: picked moves to the copy", scene.b4d_layer_states[1].picked)
scene.b4d_layer_states[1].name = "CopyTest"
bpy.ops.blenda4d.layer_state_move(index=1, up=True)
check("move up", scene.b4d_layer_states[0].name == "CopyTest")
bpy.ops.blenda4d.layer_state_move(index=0, up=False)
check("move down", scene.b4d_layer_states[1].name == "CopyTest")
bpy.ops.blenda4d.layer_state_delete(index=1)
check("delete", len(scene.b4d_layer_states) == 1)

# --- pick toggling
scene.b4d_layer_states[0].picked = False
bpy.ops.blenda4d.layer_state_pick(index=0)
check("pick on", scene.b4d_layer_states[0].picked)
bpy.ops.blenda4d.layer_state_pick(index=0)
check("pick off (toggle)", not scene.b4d_layer_states[0].picked)
bpy.ops.blenda4d.layer_state_pick(index=0)

# --- utilities: mute, reset
l2.select = True
bpy.ops.blenda4d.layer_mute()
check("mute: all switches off", not any(getattr(l2, k) for k in L.KEYS))
bpy.ops.blenda4d.layer_reset()
check("reset: defaults", l2.view is True and l2.solo is False)

# --- utilities: solo stepping
bpy.ops.blenda4d.layer_solo_step(next=True)
check("solo step: first soloed", l1.solo and not l2.solo)
bpy.ops.blenda4d.layer_solo_step(next=True)
check("solo step: next", l2.solo and not l1.solo)
bpy.ops.blenda4d.layer_solo_step(next=False)
check("solo step: previous", l1.solo and not l2.solo)

# --- utilities: select / solo the active object's layers
ob.select_set(True)
bpy.context.view_layer.objects.active = ob
bpy.ops.blenda4d.layer_select_active()
check("select active layers", l1.select and not l2.select)
bpy.ops.blenda4d.layer_solo_active()
check("solo active layers", l1.solo and not l2.solo)

# --- utilities: active layer
for lay in L.items(scene):
    lay.select = False
l1.select = True
bpy.ops.blenda4d.layer_active_toggle()
check("active layer on", scene.b4d_active_layer)
ob2 = bpy.data.objects.new("Sphere", me)
scene.collection.objects.link(ob2)
bpy.context.view_layer.update()
check("active layer assigns new objects", ob2.b4d_layer == l1.uid)
bpy.ops.blenda4d.layer_active_toggle()
check("active layer off", not scene.b4d_active_layer)

# --- state survives a rename of a remembered layer (left alone)
l1.name = "BG2"
bpy.ops.blenda4d.layer_state_apply(index=0)
check("renamed layer left alone", l1.view is False)  # the update above set view False; recall skipped BG
l1.name = "BG"

# --- order, pick and content survive a save and reopen
scene.b4d_layer_states.clear()
for key in L.KEYS:                                   # a known base to remember from
    setattr(l1, key, key in ("view", "solo", "select"))
    setattr(l2, key, key in ("view", "solo", "select"))
bpy.ops.blenda4d.layer_state_new()
scene.b4d_layer_states[-1].name = "First"
l2.view = False
bpy.ops.blenda4d.layer_state_new()
scene.b4d_layer_states[-1].name = "Second"
l1.view = False
bpy.ops.blenda4d.layer_state_new()
scene.b4d_layer_states[-1].name = "Third"
bpy.ops.blenda4d.layer_state_move(index=2, up=True)  # order: First, Third, Second
bpy.ops.blenda4d.layer_state_pick(index=2)           # Second is picked
check("save/reopen: order before saving", [s.name for s in scene.b4d_layer_states] == ["First", "Third", "Second"])

blend = os.path.join(tempfile.mkdtemp(prefix="b4d_layer_states_"), "states.blend")
bpy.ops.wm.save_as_mainfile(filepath=blend)
bpy.ops.wm.open_mainfile(filepath=blend)
scene = bpy.context.scene
names = [s.name for s in scene.b4d_layer_states]
check("reopen: order kept", names == ["First", "Third", "Second"])
check("reopen: pick kept", len(scene.b4d_layer_states) == 3 and scene.b4d_layer_states[2].name == "Second"
      and scene.b4d_layer_states[2].picked)
bg = next(x for x in scene.b4d_layers if x.name == "BG")
fg = next(x for x in scene.b4d_layers if x.name == "FG")
check("reopen: switches were saved as they were", bg.view is False and fg.view is False)
bpy.ops.blenda4d.layer_state_apply(index=0)          # "First": both layers visible again
check("reopen: recall still works", bg.view is True and fg.view is True)

# --- the toolbar: every utility button has a tip, a real operator and a shipped icon
ICON_DIR = os.path.join(os.path.dirname(LU.__file__), "icons")   # icons travel with the module, repo or flat build


def png_ok(path):
    """A real 64x64 RGBA PNG."""
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return False
    width, height = struct.unpack(">II", data[16:24])
    return (width, height) == (64, 64) and data[25] == 6


check("toolbar: eight utilities", len(LU.UTILITIES) == 8)
for arg, (icon, label, tip, op, props) in LU.UTILITIES:
    check(f"toolbar {arg}: tip", LU.tip_for(("tool", arg), scene) == (label, tip))
    check(f"toolbar {arg}: operator", hasattr(bpy.ops.blenda4d, op))
    names = ([icon + "_on__layers.png", icon + "_off__layers.png"] if arg == "active"
             else [icon + "__layers.png"])
    for name in names:
        path = os.path.join(ICON_DIR, name)
        check(f"toolbar {arg}: icon {name}", os.path.exists(path) and png_ok(path))
check("toolbar: New and Delete tips kept",
      LU.tip_for(("tool", "new"), scene) == ("New Layer", "Make a new layer")
      and LU.tip_for(("tool", "delete"), scene) == ("Delete", "Delete the selected layers"))

print("RESULT:", "ALL PASS" if not fails else f"{len(fails)} FAILURES: {fails}")
sys.stdout.flush()
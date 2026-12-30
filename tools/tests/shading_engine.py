# SPDX-License-Identifier: GPL-3.0-or-later
# Headless check of the Light Linking module (shading.py) — the review fixes.
# Run: Blender -b --factory-startup --python tools/tests/shading_engine.py
#
# Covers:
#   1. a duplicated light gets its own linking collection instead of editing the original's
#   2. Alt+R acts on the light whose page was drawn, not on the object a row click made active
#   3. the Shadow Linking list starts in Include, so the Shadow button casts a shadow as its
#      tooltip says, and an empty Shadow list leaves shadow linking off (no self-link)
import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from blenda4d import shading  # noqa: E402

FAIL = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def setup():
    if not hasattr(bpy.types.Object, "b4d_shading"):
        shading._register_data()


def clear():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    shading._AM_LIGHT[0] = None
    shading._SELECTED.clear()
    try:
        shading._PENDING.clear()
    except Exception:
        pass


def make_light(name):
    ob = bpy.data.objects.new(name, bpy.data.lights.new(name, "AREA"))
    bpy.context.scene.collection.objects.link(ob)
    return ob


def make_obj(name):
    ob = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    bpy.context.scene.collection.objects.link(ob)
    return ob


def states(coll):
    """{object name: link_state} for a linking collection, pairing objects with their entries by index."""
    return {o.name: co.light_linking.link_state
            for o, co in zip(coll.objects, coll.collection_objects)}


def test_defaults():
    clear()
    ob = make_light("Defaults")
    light_ch = shading._channel(ob, "LIGHT", create=True)
    shadow_ch = shading._channel(ob, "SHADOW", create=True)
    check(light_ch.mode == "EXCLUDE", "the Light Linking list starts in Exclude")
    check(shadow_ch.mode == "INCLUDE", "the Shadow Linking list starts in Include")


def test_empty_shadow_off():
    clear()
    ob = make_light("EmptyShadow")
    shading._channel(ob, "SHADOW", create=True)
    shading._reconcile(ob)
    check(ob.light_linking.blocker_collection is None,
          "an empty Shadow list leaves shadow linking off (no blocker collection)")


def test_empty_light_selflink():
    clear()
    ob = make_light("EmptyLight")
    ch = shading._channel(ob, "LIGHT", create=True)
    ch.mode = "INCLUDE"
    shading._reconcile(ob)
    coll = ob.light_linking.receiver_collection
    check(coll is not None, "an empty Include light list still creates a receiver collection")
    check(coll is not None and ob.name in [o.name for o in coll.objects],
          "the light self-links when its Include list is empty")


def test_light_exclude_default():
    clear()
    ob = make_light("LightExclude")
    wall = make_obj("Wall")
    err = shading._add(ob, "LIGHT", wall)
    check(err is None, "the light list accepts an object")
    coll = ob.light_linking.receiver_collection
    check(coll is not None and states(coll).get("Wall") == "EXCLUDE",
          "the light list defaults to Exclude")


def test_shadow_button_includes():
    clear()
    ob = make_light("ShadowButton")
    wall = make_obj("Wall")
    err = shading._add(ob, "SHADOW", wall)
    check(err is None, "the shadow list accepts an object")
    coll = ob.light_linking.blocker_collection
    check(coll is not None, "a shadow list with an entry creates a blocker collection")
    check(coll is not None and states(coll).get("Wall") == "INCLUDE",
          "the Shadow button links the object as Include, so it casts a shadow")


def test_duplicate_gets_own_collection():
    clear()
    key = make_light("Key")
    wall = make_obj("Wall")
    shading._add(key, "LIGHT", wall)
    coll_key = key.light_linking.receiver_collection
    check(coll_key is not None, "the original light has a receiver collection")

    dup = key.copy()
    dup.data = key.data.copy()
    bpy.context.scene.collection.objects.link(dup)
    shared_before = dup.light_linking.receiver_collection is coll_key
    # the duplicate points at the original's collection — Blender shares it on duplicate
    dup.light_linking.receiver_collection = coll_key

    fill = make_obj("Fill")
    shading._add(dup, "LIGHT", fill)
    coll_dup = dup.light_linking.receiver_collection
    check(coll_dup is not coll_key, "after a write the duplicate has its own collection")
    check(key.light_linking.receiver_collection is coll_key, "the original keeps its collection")
    check("Wall" in states(coll_key), "the original still lists its own object")
    check("Fill" not in states(coll_key), "the duplicate's object did not leak into the original")
    check(shared_before, "Blender's duplicate shares the linking collection (the premise of the fix)")


def test_alt_r_uses_last_drawn_light():
    clear()
    key = make_light("Key")
    wall = make_obj("Wall")
    shading._add(key, "LIGHT", wall)
    try:                                        # a row click makes the listed object the active one
        bpy.context.view_layer.objects.active = wall
    except (RuntimeError, ReferenceError):
        pass
    shading._AM_LIGHT[0] = key.name
    shading._SELECTED[key.name] = ("LIGHT", 0)
    ret = shading.B4D_OT_shading_toggle_row.execute(None, bpy.context)
    check(ret == {"FINISHED"}, "Alt+R finishes on the light whose page was drawn last")
    entry = shading._channel(key, "LIGHT").entries[0]
    check(not entry.on and entry.children, "the selected row toggled on the light, not the active object")


def main():
    setup()
    for fn in (test_defaults, test_empty_shadow_off, test_empty_light_selflink,
               test_light_exclude_default, test_shadow_button_includes,
               test_duplicate_gets_own_collection, test_alt_r_uses_last_drawn_light):
        print(f"--- {fn.__name__} ---", flush=True)
        fn()
    print(f"\n{len(FAIL)} failure(s): " + ", ".join(FAIL) if FAIL else "\nall checks passed", flush=True)
    if FAIL:
        raise SystemExit(1)


main()

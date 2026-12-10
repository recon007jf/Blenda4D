# Headless test: a Classic number slider's stand-in (sliders_classic.py) must never read a setting whose owner was freed. Two ways it
# happened: the owner was removed (a modifier deleted), or the object was deleted and another one made at the same
# address, which the stand-ins are looked up by (select a primitive's Object tab, delete it, add a Cloner: SIGBUS in
# multiedit._on_update -> sliders.get). Run it under Guard Malloc so a read of freed memory crashes every time:
#   DYLD_INSERT_LIBRARIES=/usr/lib/libgmalloc.dylib Blender -b --factory-startup --python tools/tests/sliders_stale_engine.py
import os
import sys

import bpy

ROOT = os.environ.get("B4D_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from blenda4d import sliders_classic as sliders  # noqa: E402  (Classic's stand-ins)

fails = []


def check(ok, msg):
    (fails.append(msg) if not ok else None)
    print("ok  " if ok else "FAIL", msg, flush=True)


print("sliders from", sliders.__file__, flush=True)
sliders.register()


def stand_in(ob):
    """A Subdivision modifier's Levels drawn as a slider: the stand-in on the object and its name."""
    mod = ob.modifiers.new("Subdivision", "SUBSURF")
    mod.levels = 3
    sliders.begin()
    name = sliders._stand_in(mod, "levels", -1, ob, "i", 0)
    return mod, name


bpy.ops.mesh.primitive_cube_add()
a = bpy.context.object
mod, name = stand_in(a)
check(name is not None and getattr(a, name) == 3, f"the stand-in reads the setting: {getattr(a, name)}")
setattr(a, name, 2)
check(mod.levels == 2, "the stand-in sets the setting")

a.modifiers.remove(mod)                          # the owner freed while the object lives
for _ in range(50):                              # reuse the freed memory
    a.modifiers.new("Wave", "WAVE")
print("reading the stand-in of a removed modifier", flush=True)
check(getattr(a, name) == 0, "a removed modifier's stand-in reads 0, no crash")
setattr(a, name, 1)
check(True, "setting it does nothing, no crash")

bpy.ops.mesh.primitive_cube_add()
b = bpy.context.object
mod_b, name_b = stand_in(b)
key = (b.as_pointer(), name_b)
entry = sliders._targets[key]
bpy.data.objects.remove(b)                       # the object deleted ...
bpy.ops.mesh.primitive_cube_add()
c = bpy.context.object                           # ... and another made, here at its address
sliders._targets[(c.as_pointer(), name_b)] = entry
print(f"a new object {'at' if c.as_pointer() == key[0] else 'given'} the deleted one's stand-in", flush=True)
check(getattr(c, name_b) == 0, "a deleted object's stand-in reads 0 on the new object, no crash")
for p in c.bl_rna.properties:                    # what the multi-edit handler does on every update
    if p.identifier.startswith("b4d_"):
        getattr(c, p.identifier)
check(True, "every b4d_ setting of the new object read, no crash")

print("SLIDERS STALE RESULT", "PASS" if not fails else f"FAIL {len(fails)}: {fails}", flush=True)

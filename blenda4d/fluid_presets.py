# SPDX-License-Identifier: GPL-3.0-or-later
"""Smoke and fire presets: ready-made fire and smoke from the Asset Browser's Presets tab (Presets > Smoke & Fire).

Dropped onto an object, a preset puts a Fluid Flow tag on it (or uses the one it has) and sets the tag, the Fluid
Domain and its Look for that effect. Dropped into empty space, it brings a simple stand-in to emit from (a rocket that
lifts off, a fire pit, a torch...), which you can swap for your own model by dropping the preset on it instead.
Everything a preset sets is one of Blender's own fluid settings or a node value in the Smoke & Fire material, so the result is
a plain Mantaflow set-up in plain Blender. These are fluid-simulation presets, apart from the particle presets."""
import math
import os

import bpy
from mathutils import Vector

from . import fluids

FOLDER = "Presets/Smoke & Fire"
LIBRARY = "@presets"
TYPE = "presets"
PREVIEWS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "presets")

# Each preset: what the emitter gives off (flow), the Fluid Domain's settings (domain), its look (the Smoke & Fire material's
# sliders), the stand-in it brings into empty space, and what more it needs (extra).
PRESETS = {
    "fire_rocket_launch": {
        "name": "Rocket Launch",
        "description": "A rocket engine's fire with billowing smoke rolling along the ground. Drop it on the engine "
                       "(or its nozzle); the box covers the whole flight",
        "tags": ("rocket", "launch", "engine", "fire", "smoke", "exhaust", "thrust"),
        "flow": {"flow_type": "BOTH", "fuel_amount": 1.5, "temperature": 2.0, "density": 1.0,
                 "smoke_color": (0.55, 0.55, 0.55), "use_plane_init": True, "surface_distance": 1.5, "subframes": 2,
                 "use_initial_velocity": True, "velocity_coord": (0.0, 0.0, -8.0)},
        "domain": {"resolution_max": 128, "cfl_condition": 4.0, "timesteps_max": 8, "adapt_margin": 2,
                   "alpha": 0.6, "beta": 1.2, "vorticity": 0.25, "burning_rate": 0.6, "flame_smoke": 1.5,
                   "flame_vorticity": 0.6, "flame_max_temp": 3.0, "use_dissolve_smoke": True, "dissolve_speed": 90,
                   "use_dissolve_smoke_log": True, "use_collision_border_bottom": True},
        "look": {"flame_length": 2.2, "contrast": 1.6, "detail": 0.5, "brightness": 80.0, "smoke_density": 3.0,
                 "smoke_color": (0.85, 0.85, 0.85, 1.0)},
        "standin": "rocket",
    },
    "fire_campfire": {
        "name": "Campfire",
        "description": "A steady wood fire with flickering flames and a thin smoke. Drop it on the logs or fire pit",
        "tags": ("campfire", "fire", "flames", "wood", "camp", "bonfire"),
        "flow": {"flow_type": "BOTH", "fuel_amount": 1.0, "temperature": 1.5, "density": 0.3,
                 "smoke_color": (0.35, 0.35, 0.35), "use_plane_init": False, "surface_distance": 1.0, "subframes": 1},
        "domain": {"resolution_max": 96, "vorticity": 0.4, "burning_rate": 0.75, "flame_smoke": 0.6,
                   "flame_vorticity": 0.9, "use_dissolve_smoke": True, "dissolve_speed": 40,
                   "use_dissolve_smoke_log": True},
        "look": {"flame_length": 1.8, "contrast": 1.4, "detail": 0.45, "brightness": 40.0, "smoke_density": 2.0,
                 "smoke_color": (0.4, 0.4, 0.4, 1.0)},
        "standin": "campfire",
    },
    "fire_torch": {
        "name": "Torch",
        "description": "A small, tall flame for a torch, a candle or a burner. Drop it on the torch head",
        "tags": ("torch", "flame", "candle", "burner", "fire"),
        "flow": {"flow_type": "FIRE", "fuel_amount": 1.2, "temperature": 1.0, "use_plane_init": False,
                 "surface_distance": 0.6, "subframes": 1},
        "domain": {"resolution_max": 64, "vorticity": 0.15, "burning_rate": 0.8, "flame_smoke": 0.3,
                   "flame_vorticity": 0.6, "use_dissolve_smoke": True, "dissolve_speed": 25},
        "look": {"flame_length": 2.4, "contrast": 1.2, "detail": 0.3, "brightness": 50.0, "smoke_density": 1.0,
                 "smoke_color": (0.3, 0.3, 0.3, 1.0)},
        "standin": "torch",
    },
    "fire_explosion": {
        "name": "Explosion",
        "description": "A fireball that bursts out and rolls up into dark smoke. Drop it where the blast should be",
        "tags": ("explosion", "blast", "fireball", "bomb", "boom", "fire", "smoke"),
        "flow": {"flow_type": "BOTH", "fuel_amount": 4.0, "temperature": 3.0, "density": 1.0,
                 "smoke_color": (0.2, 0.2, 0.2), "use_plane_init": False, "volume_density": 1.0,
                 "surface_distance": 1.0, "subframes": 2},
        "domain": {"resolution_max": 128, "cfl_condition": 4.0, "timesteps_max": 8, "vorticity": 0.6,
                   "burning_rate": 0.9, "flame_smoke": 2.0, "flame_vorticity": 1.0, "flame_max_temp": 3.5,
                   "use_dissolve_smoke": True, "dissolve_speed": 120, "use_dissolve_smoke_log": True},
        "look": {"flame_length": 1.6, "contrast": 1.8, "detail": 0.6, "brightness": 120.0, "smoke_density": 5.0,
                 "smoke_color": (0.45, 0.45, 0.45, 1.0)},
        "standin": "explosion",
        "burst": 5,                                   # the fuel goes in for 5 frames, then stops
        "push": 6,                                    # Mantaflow has no expanding pressure: a short outward push
    },
    "fire_smoke_plume": {
        "name": "Smoke Plume",
        "description": "A tall column of grey smoke, from a chimney, a wreck or a signal fire. Drop it on the source",
        "tags": ("smoke", "plume", "column", "chimney", "signal"),
        "flow": {"flow_type": "SMOKE", "density": 1.5, "temperature": 1.2, "smoke_color": (0.7, 0.7, 0.7),
                 "use_plane_init": False, "surface_distance": 1.0, "subframes": 1},
        "domain": {"resolution_max": 96, "vorticity": 0.3, "use_dissolve_smoke": True, "dissolve_speed": 150,
                   "use_dissolve_smoke_log": True},
        "look": {"smoke_density": 3.0, "smoke_color": (0.9, 0.9, 0.9, 1.0), "brightness": 0.0},
        "standin": "plume",
    },
}


def rows():
    """The presets as Asset Browser entries."""
    out = []
    for pid, p in PRESETS.items():
        png = os.path.join(PREVIEWS, pid + ".png")
        out.append({"name": p["name"], "type": TYPE, "blend": LIBRARY, "library": LIBRARY, "catalog": FOLDER,
                    "tags": list(p["tags"]), "description": p["description"], "id": pid,
                    "preview": png if os.path.exists(png) else "", "mtime": 0})
    return out


def find(name):
    return next((r for r in rows() if r["name"] == name), None)


def owns(a):
    return a.get("id") in PRESETS


# --- stand-ins (something to emit from when the preset is dropped into empty space) --------------------------------
def _mesh(context, name, kind, location, **kw):
    getattr(bpy.ops.mesh, "primitive_" + kind + "_add")(location=location, **kw)
    ob = context.active_object
    ob.name = name
    return ob


def _standin(context, kind, at):
    sc = context.scene
    at = Vector(at)
    if kind == "rocket":
        body = _mesh(context, "Rocket", "cylinder", at + Vector((0, 0, 4.0)), radius=0.5, depth=6.0, vertices=24)
        eng = _mesh(context, "Engine", "circle", at + Vector((0, 0, 0.95)), radius=0.45, vertices=24,
                    fill_type="NGON")
        eng.rotation_euler = (math.pi, 0.0, 0.0)      # the disc faces down
        eng.parent = body
        eng.matrix_parent_inverse = body.matrix_world.inverted()
        fs, fe = sc.frame_start, sc.frame_end
        body.keyframe_insert("location", frame=fs + 6)
        body.location.z += 14.0
        body.keyframe_insert("location", frame=fe)  # still for a moment, then it lifts off, slow at first
        return eng
    if kind == "campfire":
        return _mesh(context, "Fire Pit", "cylinder", at + Vector((0, 0, 0.08)), radius=0.45, depth=0.16, vertices=20)
    if kind == "torch":
        _mesh(context, "Torch Handle", "cylinder", at + Vector((0, 0, 0.75)), radius=0.04, depth=1.5, vertices=12)
        return _mesh(context, "Torch Head", "uv_sphere", at + Vector((0, 0, 1.55)), radius=0.1, segments=12,
                     ring_count=8)
    if kind == "explosion":
        return _mesh(context, "Blast", "ico_sphere", at + Vector((0, 0, 0.8)), radius=0.6, subdivisions=2)
    return _mesh(context, "Smoke Source", "cylinder", at + Vector((0, 0, 0.3)), radius=0.5, depth=0.6, vertices=20)


# --- applying a preset ---------------------------------------------------------------------------------------------
def _set_all(data, values):
    for k, v in values.items():
        setattr(data, k, v)


def apply(context, ob, pid):
    """Make ob a Fluid Flow with the preset's settings; returns the Fluid Domain."""
    from . import om_menu
    from . import gpu_smoke
    if gpu_smoke.on(context.scene):                   # the GPU engine: its own nearest ready-made set-up
        return gpu_smoke.apply_preset(context, ob, pid)
    p = PRESETS[pid]
    sc = context.scene
    if fluids.flow(ob) is None:
        om_menu.add(context, ob, "FLUID_FLOW")
    f = fluids.flow(ob)
    _set_all(f, p["flow"])
    out = fluids.outputs(sc, gas=True)[0]
    if out.get("b4d_auto_size"):
        fluids.auto_size(sc, out, keep_voxel=False)   # first the box round the emitters' whole animation...
    _set_all(fluids.domain(out), p["domain"])         # ...then the preset's own detail
    if not fluids.look_nodes(out):
        bpy.ops.blenda4d.smoke_fire_look(name=out.name)
    fluids.set_look(out, **p["look"])
    if p.get("burst"):
        _burst(f, ob, sc.frame_start, p["burst"])
    if p.get("push"):
        _push(context, ob, sc.frame_start, p["push"])
    ob["b4d_fluid_preset"] = pid
    return out


def _burst(f, ob, start, frames):
    """The fuel goes in for a few frames only: Emitting keyed on, then off (Blender: Use Flow, keyframed)."""
    f.use_inflow = True
    f.keyframe_insert("use_inflow", frame=start)
    f.use_inflow = False
    f.keyframe_insert("use_inflow", frame=start + frames)


def _push(context, ob, start, frames):
    """Mantaflow has no expanding pressure, so an Explosion pushes outward with a short Force field pulse."""
    bpy.ops.object.effector_add(type="FORCE", location=ob.matrix_world.translation)
    fx = context.active_object
    fx.name = f"{ob.name} Blast Push"
    fd = fx.field
    fd.shape = "POINT"
    fd.falloff_type = "SPHERE"
    fd.use_max_distance, fd.distance_max = True, max(ob.dimensions) * 3.0
    for fr, v in ((start, 0.0), (start + 1, 60.0), (start + frames, 0.0)):
        fd.strength = v
        fd.keyframe_insert("strength", frame=fr)
    fx["b4d_fluid_push"] = ob.name
    return fx


def place(context, a, location=None, target=None):
    """The Asset Browser's drop: onto an object, it becomes the emitter; into space, a stand-in comes with it."""
    pid = a["id"]
    targets = [target] if target is not None else []
    targets = [t for t in targets if t is not None and t.type == "MESH" and fluids.domain(t) is None]
    if targets:
        ob = targets[0]
    else:
        at = location if location is not None else context.scene.cursor.location
        ob = _standin(context, PRESETS[pid]["standin"], at)
    vl = context.view_layer
    out = apply(context, ob, pid)
    for o in vl.objects:
        o.select_set(False)
    ob.select_set(True)
    vl.objects.active = ob
    return out

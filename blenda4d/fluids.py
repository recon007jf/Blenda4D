# SPDX-License-Identifier: GPL-3.0-or-later
"""Smoke, fire and liquid (Simulate menu) on Blender's own fluid simulation (Mantaflow), laid out the Cinema 4D way.

Every row on these pages is one of Blender's own fluid settings, under Blender's own names for the parts, so a file
made here plays and bakes the same in plain Blender:
  - Fluid Flow tag: the object gives off smoke, fire or both, or liquid (a Fluid modifier, type Flow).
  - Fluid Domain: the box the gas or liquid is worked out in (a Fluid modifier, type Domain). The first Fluid Flow
    tag makes one round its object; every setting of the simulation is on its pages.
  - Fluid Effector tag: the object pushes gas and liquid aside, or steers it (a Fluid modifier, type Effector).
    Collider and Rigid Body tags get one by themselves while the scene has a Fluid Domain.
Blender's own name for each row is in its tooltip."""
import bpy
from mathutils import Vector

FLOW_MOD = DOMAIN_MOD = EFFECTOR_MOD = "Fluid"       # Blender's own name for the modifier
GAS_DOMAIN, LIQUID_DOMAIN = "fluid_gas", "fluid_liquid"
KEYS = ("FLUID_FLOW", "LIQUID", "FLUID_EFFECTOR")
TAGS = {"FLUID_FLOW": ("Simulation", "Fluid Flow", "FORCE_FORCE",
                       "Gives off smoke, fire or both (a Fluid modifier, type Flow)"),
        "LIQUID": ("Simulation", "Fluid Flow (Liquid)", "MOD_FLUIDSIM",
                   "Fills with, pours or drains liquid (a Fluid modifier, type Flow, Liquid)"),
        "FLUID_EFFECTOR": ("Simulation", "Fluid Effector", "MOD_PHYSICS",
                           "Pushes gas and liquid aside or steers it (a Fluid modifier, type Effector)")}


# --- the modifiers ---------------------------------------------------------------------------------------------------
def fluid_mod(ob, kind=None):
    """The object's Fluid modifier (of kind FLOW / DOMAIN / EFFECTOR, if given)."""
    for m in getattr(ob, "modifiers", ()):
        if m.type == "FLUID" and (kind is None or m.fluid_type == kind):
            return m
    return None


def flow(ob):
    m = fluid_mod(ob, "FLOW")
    return m.flow_settings if m else None


def domain(ob):
    m = fluid_mod(ob, "DOMAIN")
    return m.domain_settings if m else None


def outputs(scene, gas=None):
    """The scene's Fluid Domains (gas: only smoke and fire ones; False: only liquid ones)."""
    out = []
    for o in scene.objects:
        d = domain(o)
        if d is not None and (gas is None or (d.domain_type == "GAS") == gas):
            out.append(o)
    return out


def _new_mod(ob, name, kind):
    m = fluid_mod(ob)
    if m is None:
        m = ob.modifiers.new(name, "FLUID")
    if m.fluid_type != kind:
        m.fluid_type = kind
    m.name = name
    return m


# --- the Fluid Domain ------------------------------------------------------------------------------------------------
def _bounds(obs):
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for o in obs:
        for c in o.bound_box:
            p = o.matrix_world @ Vector(c)
            lo = Vector(map(min, lo, p))
            hi = Vector(map(max, hi, p))
    return lo, hi


def _material(ob, gas):
    if gas:
        mat = smoke_fire_material(ob)
        if not ob.data.materials:
            ob.data.materials.append(mat)
        return
    name = "Liquid"
    mat = bpy.data.materials.get(f"Blenda {name}")
    if mat is None:
        mat = bpy.data.materials.new(f"Blenda {name}")
        mat.use_nodes = True
        nt = mat.node_tree
        out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
        for n in [n for n in nt.nodes if n.type != "OUTPUT_MATERIAL"]:
            nt.nodes.remove(n)
        if gas:                                       # density from the smoke, light from the flames
            v = nt.nodes.new("ShaderNodeVolumePrincipled")
            v.inputs["Density"].default_value = 5.0
            v.inputs["Blackbody Intensity"].default_value = 1.0
            nt.links.new(v.outputs[0], out.inputs["Volume"])
        else:                                         # water
            b = nt.nodes.new("ShaderNodeBsdfPrincipled")
            b.inputs["Base Color"].default_value = (0.8, 0.9, 1.0, 1.0)
            b.inputs["Roughness"].default_value = 0.02
            b.inputs["IOR"].default_value = 1.33
            b.inputs["Transmission Weight"].default_value = 1.0
            nt.links.new(b.outputs[0], out.inputs["Surface"])
    if not ob.data.materials:
        ob.data.materials.append(mat)


def make_output(context, gas, around=()):
    """A Fluid Domain (gas or liquid) around the given objects: for gas, room to rise; for liquid, room to
    spread and a floor to land on."""
    from .primitives import tidy_name
    sc = context.scene
    lo, hi = _bounds(around) if around else (Vector((-1, -1, 0)), Vector((1, 1, 2)))
    size = hi - lo
    s = max(size.x, size.y, size.z, 0.5)
    if gas:
        lo2, hi2 = lo - Vector((s, s, 0.25 * s)), hi + Vector((s, s, 3 * s))
    else:
        lo2, hi2 = Vector((lo.x - s, lo.y - s, min(lo.z, 0.0))), hi + Vector((s, s, 0.5 * s))
    me = bpy.data.meshes.new("Fluid Domain")
    v = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    me.from_pydata(v, [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    ob = bpy.data.objects.new(me.name, me)
    context.collection.objects.link(ob)
    tidy_name(ob)
    ob.location = (lo2 + hi2) / 2
    ob.scale = (hi2 - lo2) / 2
    ob.display_type = "WIRE"
    m = _new_mod(ob, DOMAIN_MOD, "DOMAIN")
    d = m.domain_settings
    d.domain_type = "GAS" if gas else "LIQUID"
    d.resolution_max = 64
    d.cache_type = "REPLAY"                           # worked out as it plays, as a fresh scene in C4D
    d.cache_frame_start, d.cache_frame_end = sc.frame_start, sc.frame_end
    if gas:
        d.use_adaptive_domain = True
        d.adapt_margin = 2
        d.use_dissolve_smoke, d.dissolve_speed, d.use_dissolve_smoke_log = True, 60, True   # my choice: smoke thins
        d.cfl_condition = 4.0                                                                # as in rocket set-ups
        ob["b4d_auto_size"] = True
    else:
        d.use_mesh = True                             # the liquid is drawn as a surface
        d.use_collision_border_bottom = True
        ob["b4d_auto_size"] = True
    _material(ob, gas)
    for o in sc.objects:                              # what already collides with bodies collides with this too
        _auto_collider(o)
    context.view_layer.update()
    return ob


def _output_for(context, gas, ob):
    have = outputs(context.scene, gas)
    return have[0] if have else make_output(context, gas, [ob])


# --- the tags --------------------------------------------------------------------------------------------------------
def key_of(ob):
    from . import gpu_smoke
    k = gpu_smoke.key_of(ob)
    if k is not None:
        return k
    f = flow(ob)
    if f is not None:
        return "LIQUID" if f.flow_type == "LIQUID" else "FLUID_FLOW"
    return "FLUID_EFFECTOR" if fluid_mod(ob, "EFFECTOR") else None


def has(ob, key):
    if key == "FLUID_EFFECTOR":
        return fluid_mod(ob, "EFFECTOR") is not None or key_of(ob) == key
    return key_of(ob) == key


def _tag_add(context, ob, key):
    """A tag put on from the menus: smoke and fire go to the GPU engine when the scene uses it (gpu_smoke.py)."""
    from . import gpu_smoke
    if key in gpu_smoke.ROLES and gpu_smoke.on(context.scene):
        return gpu_smoke.add(context, ob, key)
    return add(context, ob, key)


def add(context, ob, key):
    if ob.type != "MESH" or has(ob, key) or domain(ob) is not None:
        return False
    if key == "FLUID_EFFECTOR":
        m = _new_mod(ob, EFFECTOR_MOD, "EFFECTOR")
        m.effector_settings.effector_type = "COLLISION"
        ob["b4d_fluid_collider"] = "own"
        return True
    m = _new_mod(ob, FLOW_MOD, "FLOW")
    f = m.flow_settings
    if key == "LIQUID":
        f.flow_type, f.flow_behavior = "LIQUID", "GEOMETRY"
    else:
        f.flow_type = "BOTH"                          # smoke and flames at first, as C4D's emitter gives
        f.flow_behavior = "INFLOW"
        f.temperature = 1.0
    f.flow_source = "MESH"
    if key != "LIQUID" and f.flow_type == "SMOKE":
        f.surface_distance = 1.0
    out = _output_for(context, key != "LIQUID", ob)
    if out.get("b4d_auto_size"):
        auto_size(context.scene, out)
    from . import dynamics                            # Blender's gas and liquid feel the scene's gravity: liquid falls
    dynamics.ensure_gravity(context)                  # and smoke rises against it. The first tag brings a Gravity
    dynamics.sync_gravity(context.scene)              # object, as the first Rigid Body tag does.
    return True


def remove(context, ob, key):
    from . import gpu_smoke
    if gpu_smoke.key_of(ob) == key:
        return gpu_smoke.remove(context, ob, key)
    if not has(ob, key):
        return False
    m = fluid_mod(ob, "EFFECTOR" if key == "FLUID_EFFECTOR" else "FLOW")
    ob.modifiers.remove(m)
    if key == "FLUID_EFFECTOR":
        ob["b4d_fluid_collider"] = "off"              # taken off by hand: not put back by itself
    return True


def _auto_collider(ob):
    """Collider and Rigid Body tags push gas and liquid aside too (as in C4D), while the scene has a Fluid Domain."""
    from . import dynamics
    if ob.type != "MESH" or fluid_mod(ob) is not None or ob.get("b4d_fluid_collider") == "off":
        return
    if dynamics.key_of(ob) in ("COLLIDER", "RIGID"):
        m = _new_mod(ob, EFFECTOR_MOD, "EFFECTOR")
        m.effector_settings.effector_type = "COLLISION"
        m.effector_settings.use_plane_init = False
        ob["b4d_fluid_collider"] = "auto"


# --- smoke and fire: the box sizes itself, the voxel size, the look, the render ------------------------------------------------
def emitters(scene, gas):
    return [o for o in scene.objects if flow(o) is not None and (flow(o).flow_type != "LIQUID") == gas]


def _sample_bounds(scene, obs):
    """The emitters' world bounds over the whole frame range (their animation), without running the simulation."""
    outs = outputs(scene)
    off = [m for o in outs for m in o.modifiers if m.type == "FLUID" and m.show_viewport]
    for m in off:
        m.show_viewport = False
    now = scene.frame_current
    fs, fe = scene.frame_start, scene.frame_end
    step = max(1, (fe - fs) // 24)
    lo, hi, size = Vector((1e9,) * 3), Vector((-1e9,) * 3), 0.0
    try:
        for f in list(range(fs, fe + 1, step)) + [fe]:
            scene.frame_set(f)
            dg = bpy.context.evaluated_depsgraph_get()
            for o in obs:
                ev = o.evaluated_get(dg)
                pts = [ev.matrix_world @ Vector(c) for c in ev.bound_box]
                for p in pts:
                    lo = Vector(map(min, lo, p))
                    hi = Vector(map(max, hi, p))
                size = max(size, max((ev.matrix_world.to_3x3() @ (Vector(ev.bound_box[6]) - Vector(ev.bound_box[0]))).length, 0.05))
    finally:
        for m in off:
            m.show_viewport = True
        scene.frame_set(now)
    return lo, hi, size


def box_size(ob):
    """The box's own size (its mesh times its scale): ob.dimensions follows the adaptive box, not the box."""
    if ob.data is None or not len(ob.data.vertices):
        return Vector(ob.dimensions)
    vs = [v.co for v in ob.data.vertices]
    span = Vector([max(v[i] for v in vs) - min(v[i] for v in vs) for i in range(3)])
    return Vector([abs(span[i] * ob.scale[i]) for i in range(3)])


def auto_size(scene, out, keep_voxel=None):
    """Auto Size: the box is fitted round every emitter over the whole animation, wide in X and Y for smoke that
    spreads, tall for smoke that rises, on the ground when the emitters are near it (then the ground is a wall). The
    voxel size follows the emitters' size. Written as the box's own place and size, so plain Blender has the same box."""
    d = domain(out)
    if d is None:
        return False
    gas = d.domain_type == "GAS"
    obs = emitters(scene, gas)
    if not obs:
        return False
    if keep_voxel is None:
        keep_voxel = bool(out.get("b4d_sized"))      # once sized, a refit keeps the voxel size the user has
    voxel = max(box_size(out)) / max(d.resolution_max, 1)
    lo, hi, e = _sample_bounds(scene, obs)
    if not gas:                                       # liquid lands in or on its containers: the box holds them too
        cont = [o for o in scene.objects if fluid_mod(o, "EFFECTOR") is not None and o.type == "MESH"]
        if cont:
            clo, chi, _ce = _sample_bounds(scene, cont)
            lo, hi = Vector(map(min, lo, clo)), Vector(map(max, hi, chi))
    if gas:
        side, up, down = 3.0 * e, 6.0 * e, 1.0 * e
    else:
        side, up, down = 1.5 * e, 1.0 * e, 3.0 * e
    lo2, hi2 = lo - Vector((side, side, down)), hi + Vector((side, side, up))
    ground = -0.5 * e <= lo.z <= 4.0 * e
    if ground:                                        # emitters near the ground: the box stands on it
        lo2.z = 0.0
    d.use_collision_border_bottom = ground or d.use_collision_border_bottom
    out.location = (lo2 + hi2) / 2
    out.rotation_euler = (0.0, 0.0, 0.0)
    out.scale = (hi2 - lo2) / 2
    longest = max(hi2 - lo2)
    if keep_voxel:
        d.resolution_max = int(min(max(round(longest / voxel), 6), 10000))
    else:
        d.resolution_max = int(min(max(longest / (e / 6.0), 48), 160))   # my choice: about six voxels across an emitter
    out["b4d_sized"] = True
    bpy.context.view_layer.update()
    return True


def _voxel_get(self):
    d = domain(self)
    if d is None:
        return 0.0
    return max(box_size(self)) / max(d.resolution_max, 1)


def _voxel_set(self, v):
    d = domain(self)
    if d is not None and v > 0:
        d.resolution_max = int(min(max(round(max(box_size(self)) / v), 6), 10000))


# The Fluid Flow tag's own switches, as C4D shows them; each one reads and writes the Fluid flow's own settings.
def _flow_bits(ob):
    f = flow(ob)
    t = f.flow_type if f else "SMOKE"
    return t in ("SMOKE", "BOTH"), t in ("FIRE", "BOTH")


def _set_bits(ob, density, fuel):
    f = flow(ob)
    if f is None:
        return
    if not density and not fuel:
        fuel = False
        density = True                                # Blender always emits something: density stays
    f.flow_type = "BOTH" if density and fuel else "FIRE" if fuel else "SMOKE"


def _dens_get(self):
    return _flow_bits(self)[0]


def _dens_set(self, v):
    _set_bits(self, v, _flow_bits(self)[1])


def _fuel_get(self):
    return _flow_bits(self)[1]


def _fuel_set(self, v):
    _set_bits(self, _flow_bits(self)[0], v)


def _temp_get(self):
    f = flow(self)
    return bool(f and f.temperature != 0.0)


def _temp_set(self, v):
    f = flow(self)
    if f is not None:
        f.temperature = (f.temperature or 1.0) if v else 0.0
        if v and f.temperature == 0.0:
            f.temperature = 1.0


_MODES = [("SURFACE", "Surface", "From a shell round the surface, as thick as Thickness (Blender: Surface Emission)"),
          ("VOLUME", "Volume", "From the whole inside of a closed shape (Blender: Volume Emission)"),
          ("POINTS", "Points", "From the particles of a particle system (Blender: Flow Source, Particle System)")]


def _mode_get(self):
    f = flow(self)
    if f is None:
        return 0
    if f.flow_source == "PARTICLES":
        return 2
    return 1 if f.volume_density > 0.0 and not f.use_plane_init else 0


def _mode_set(self, i):
    f = flow(self)
    if f is None:
        return
    if i == 2:
        f.flow_source = "PARTICLES"
        return
    f.flow_source = "MESH"
    if i == 1:
        f.use_plane_init = False
        f.volume_density = 1.0
    else:
        f.volume_density = 0.0
        f.surface_distance = f.surface_distance or 1.0


_LIQUID_MODES = [("FILL", "Fill", "Fills its shape with liquid once, at the start (Blender: Flow Behavior Geometry)"),
                 ("STREAM", "Stream", "Pours liquid out of its surface, along its normals, every frame it is on "
                                      "(Blender: Flow Behavior Inflow, Initial Velocity along Normals)"),
                 ("DRAIN", "Drain", "Takes liquid away where it touches (Blender: Flow Behavior Outflow)")]
_LIQ_IDS = {"GEOMETRY": 0, "INFLOW": 1, "OUTFLOW": 2}


def _liq_get(self):
    f = flow(self)
    return _LIQ_IDS.get(f.flow_behavior, 0) if f else 0


def _liq_set(self, i):
    f = flow(self)
    if f is None:
        return
    f.flow_behavior = ("GEOMETRY", "INFLOW", "OUTFLOW")[i]
    if i == 1:
        f.use_initial_velocity = True
        if f.velocity_normal == 0.0:
            f.velocity_normal = 1.5                   # my choice: a pour, 1.5 m/s


def stream_range(ob, start, end):
    """A stream pours from Start to End only: Emitting keyed on at Start and off after End (Blender: Use Flow,
    keyframed on the Fluid modifier, so plain Blender pours the same)."""
    f = flow(ob)
    if f is None:
        return
    m = fluid_mod(ob, "FLOW")
    path = f'modifiers["{m.name}"].flow_settings.use_inflow'
    ad = ob.animation_data
    if ad and ad.action:
        try:
            ob.keyframe_delete(path)
        except (RuntimeError, TypeError):
            pass
        for fr in range(int(min(start, end)) - 2, int(max(start, end)) + 3):
            try:
                ob.keyframe_delete(path, frame=fr)
            except (RuntimeError, TypeError):
                pass
    sc = bpy.context.scene
    if start > sc.frame_start:
        f.use_inflow = False
        ob.keyframe_insert(path, frame=start - 1)
    f.use_inflow = True
    ob.keyframe_insert(path, frame=start)
    if end < sc.frame_end:
        f.use_inflow = False
        ob.keyframe_insert(path, frame=end + 1)
    f.use_inflow = True


def _range_update(self, context):
    if self.b4d_stream_end < self.b4d_stream_start:
        self.b4d_stream_end = self.b4d_stream_start
        return
    stream_range(self, self.b4d_stream_start, self.b4d_stream_end)


_ADDS = [("ADD", "Add", "Adds every frame (Blender: Inflow)"),
         ("REMOVE", "Remove", "Takes away where it touches, as a negative amount does (Blender: Outflow)"),
         ("ONCE", "Once", "Fills its shape once at the start (Blender: Geometry)")]
_ADD_IDS = {"INFLOW": 0, "OUTFLOW": 1, "GEOMETRY": 2}


def _add_get(self):
    f = flow(self)
    return _ADD_IDS.get(f.flow_behavior, 0) if f else 0


def _add_set(self, i):
    f = flow(self)
    if f is not None:
        f.flow_behavior = ("INFLOW", "OUTFLOW", "GEOMETRY")[i]


# The Smoke & Fire material: Blender's Principled Volume, with the look as a few plain sliders. Each slider is a named Value
# (or Color) node in the material, so plain Blender shows and keeps the same controls.
LOOK = [("Flame Length", "Longer, brighter flames: how far the fire reaches before it cools", 1.6, 0.1, 6.0),
        ("Contrast", "Sharper edges between the hot core and the cooler flame", 1.4, 0.2, 5.0),
        ("Detail", "Breaks the flame up with the smoke's own detail", 0.4, 0.0, 1.0),
        ("Brightness", "How much light the fire gives", 30.0, 0.0, 500.0),
        ("Smoke Density", "How thick the smoke is", 4.0, 0.0, 100.0)]
LOOK_COLOR = ("Smoke Color", "The smoke's color", (0.8, 0.8, 0.8, 1.0))
FLAME_RAMP = [(0.0, (0.0, 0.0, 0.0, 1.0)), (0.3, (0.6, 0.06, 0.0, 1.0)), (0.65, (1.0, 0.35, 0.03, 1.0)),
              (1.0, (1.0, 0.85, 0.55, 1.0))]


def smoke_fire_material(ob=None, name="Smoke & Fire"):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    for n in [n for n in nt.nodes if n.type != "OUTPUT_MATERIAL"]:
        nt.nodes.remove(n)
    N, L = nt.nodes.new, nt.links.new
    vals = {}
    for i, (label, _tip, v, _lo, _hi) in enumerate(LOOK):
        n = N("ShaderNodeValue")
        n.name = n.label = label
        n.outputs[0].default_value = v
        n.location = (-1100, 300 - 90 * i)
        vals[label] = n.outputs[0]
    rgb = N("ShaderNodeRGB")
    rgb.name = rgb.label = LOOK_COLOR[0]
    rgb.outputs[0].default_value = LOOK_COLOR[2]
    rgb.location = (-1100, -200)
    info = N("ShaderNodeVolumeInfo")
    info.location = (-1100, 600)

    def math(op, a, b, clamp=False, x=0, y=0):
        m = N("ShaderNodeMath")
        m.operation = op
        m.use_clamp = clamp
        m.location = (x, y)
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                m.inputs[i].default_value = v
            else:
                L(v, m.inputs[i])
        return m.outputs[0]
    reach = math("MULTIPLY", info.outputs["Flame"], vals["Flame Length"], clamp=True, x=-850, y=500)
    dens01 = math("MINIMUM", info.outputs["Density"], 1.0, x=-850, y=350)
    mix = N("ShaderNodeMix")
    mix.data_type = "FLOAT"
    mix.location = (-650, 400)
    L(vals["Detail"], mix.inputs["Factor"])
    mix.inputs["A"].default_value = 1.0
    L(dens01, mix.inputs["B"])
    detail = math("MULTIPLY", reach, mix.outputs["Result"], x=-450, y=500)
    shaped = math("POWER", detail, vals["Contrast"], x=-300, y=500)
    ramp = N("ShaderNodeValToRGB")
    ramp.name = ramp.label = "Flame Colors"
    ramp.location = (-150, 550)
    els = ramp.color_ramp.elements
    while len(els) > 1:
        els.remove(els[-1])
    els[0].position, els[0].color = FLAME_RAMP[0]
    for pos, col in FLAME_RAMP[1:]:
        e = els.new(pos)
        e.color = col
    L(shaped, ramp.inputs["Fac"])
    glow = math("MULTIPLY", shaped, vals["Brightness"], x=-150, y=250)
    smoke = math("MULTIPLY", info.outputs["Density"], vals["Smoke Density"], x=-650, y=150)
    pv = N("ShaderNodeVolumePrincipled")
    pv.location = (200, 300)
    L(smoke, pv.inputs["Density"])
    L(rgb.outputs[0], pv.inputs["Color"])
    L(ramp.outputs["Color"], pv.inputs["Emission Color"])
    L(glow, pv.inputs["Emission Strength"])
    pv.inputs["Blackbody Intensity"].default_value = 0.0
    pv.inputs["Density Attribute"].default_value = ""
    out.location = (500, 300)
    L(pv.outputs[0], out.inputs["Volume"])
    mat["b4d_smoke_fire"] = True
    return mat


def look_nodes(ob):
    """The Smoke & Fire material's sliders on the Fluid Domain: [(label, socket, tip, lo, hi)]."""
    mat = ob.active_material if ob is not None else None
    if mat is None or not mat.use_nodes:
        return []
    out = []
    for label, tip, _v, lo, hi in LOOK:
        n = mat.node_tree.nodes.get(label)
        if n is not None and n.type == "VALUE":
            out.append((label, n.outputs[0], tip, lo, hi))
    n = mat.node_tree.nodes.get(LOOK_COLOR[0])
    if n is not None and n.type == "RGB":
        out.append((LOOK_COLOR[0], n.outputs[0], LOOK_COLOR[1], 0, 1))
    return out


def set_look(ob, **values):
    names = {label.replace(" ", "_").lower(): sock for label, sock, *_ in look_nodes(ob)}
    for k, v in values.items():
        if k in names:
            names[k].default_value = v


RENDER_SMOKE_FIRE = (("cycles", "samples", 32), ("cycles", "use_denoising", True), ("cycles", "denoiser", "OPENIMAGEDENOISE"),
               ("cycles", "use_light_tree", False), ("cycles", "volume_bounces", 4), ("cycles", "volume_step_rate", 2.0),
               ("cycles", "volume_max_steps", 512), ("render", "use_persistent_data", True))


def render_smoke_fire(scene):
    """Render Smoke & Fire: Cycles with the volume settings fire and smoke need, the world's light off (the fire lights
    it), and a sun named "Sun (for smoke)" when the scene has no light at all (delete it freely)."""
    scene.render.engine = "CYCLES"
    for owner, attr, v in RENDER_SMOKE_FIRE:
        setattr(getattr(scene, owner), attr, v)
    if not any(o.type == "LIGHT" for o in scene.objects):     # the smoke needs a light of its own
        sun = bpy.data.objects.new("Sun (for smoke)", bpy.data.lights.new("Sun (for smoke)", "SUN"))
        sun.data.energy = 4.0
        sun.rotation_euler = (0.87, 0.0, 0.61)
        scene.collection.objects.link(sun)
    w = scene.world
    if w is not None and w.use_nodes:
        bg = next((n for n in w.node_tree.nodes if n.type == "BACKGROUND"), None)
        if bg is not None:
            bg.inputs["Strength"].default_value = 0.0


def is_render_smoke_fire(scene):
    cy = getattr(scene, "cycles", None)
    if scene.render.engine != "CYCLES" or cy is None:
        return False
    return all(getattr(getattr(scene, o), a) == v for o, a, v in RENDER_SMOKE_FIRE)


def bake_progress(d):
    """How far the bake has got: frames written to the cache / frames to bake."""
    import os
    total = max(d.cache_frame_end - d.cache_frame_start + 1, 1)
    folder = bpy.path.abspath(os.path.join(d.cache_directory, "data"))
    try:
        n = len({f.rsplit("_", 1)[-1] for f in os.listdir(folder) if f.endswith((".vdb", ".uni", ".raw"))})
    except OSError:
        n = 0
    return min(n / total, 1.0), n, total


def _draw_render_smoke_fire(col, scene):
    if not outputs(scene, gas=True):
        return
    r = col.row()
    r.operator("blenda4d.render_smoke_fire", text="Render Smoke & Fire" + ("  (on)" if is_render_smoke_fire(scene) else ""),
               icon="VOLUME_DATA", depress=is_render_smoke_fire(scene))


# --- the rows (Blender's own settings) -------------------------------------------------------------------------------
# A row: (setting, label, shown) - shown(d) or None for always. A heading: ("", text, shown).
def H(text, shown=None):
    return ("", text, shown)


GAS = lambda d: d.domain_type == "GAS"            # noqa: E731
LIQ = lambda d: d.domain_type == "LIQUID"         # noqa: E731

OUTPUT_TABS = {
    "FLUID": ("Fluid", [
        H("Basic Settings"),
        ("@b4d_voxel_size", "Voxel Size", None),
        ("resolution_max", "Resolution Divisions", None),
        ("@b4d_auto_size", "Auto Size", None),
        ("use_adaptive_timesteps", "Adaptive Substeps", None),
        ("timesteps_min", "Min Substeps", lambda d: d.use_adaptive_timesteps),
        ("timesteps_max", "Max Substeps", lambda d: d.use_adaptive_timesteps),
        ("cfl_condition", "Expected Advect Distance (CFL)", None),
        ("time_scale", "Time Scale", None),
        H("Padding", GAS),
        ("use_adaptive_domain", "Grow with the Smoke", GAS),
        ("adapt_margin", "Margin (voxels)", lambda d: GAS(d) and d.use_adaptive_domain),
        ("adapt_threshold", "Threshold", lambda d: GAS(d) and d.use_adaptive_domain),
        ("additional_res", "Additional Divisions", lambda d: GAS(d) and d.use_adaptive_domain),
        H("Box Walls"),
        ("use_collision_border_bottom", "Bottom", None), ("use_collision_border_top", "Top", None),
        ("use_collision_border_left", "Left", None), ("use_collision_border_right", "Right", None),
        ("use_collision_border_front", "Front", None), ("use_collision_border_back", "Back", None),
        ("delete_in_obstacle", "Clear Inside Colliders", None),
        H("Precision"),
        ("openvdb_data_depth", "Precision", lambda d: d.cache_data_format == "OPENVDB"),
    ]),
    "FORCES_GAS": ("Forces", [
        H("Buoyancy"),
        ("alpha", "Density Buoyancy", None),
        ("beta", "Temperature Buoyancy", None),
        ("vorticity", "Vorticity Strength", None),
        H("Dissipation"),
        ("use_dissolve_smoke", "Density Dissipation", None),
        ("dissolve_speed", "Time (frames)", lambda d: d.use_dissolve_smoke),
        ("use_dissolve_smoke_log", "Relative", lambda d: d.use_dissolve_smoke),
        H("Turbulence"),
        ("use_noise", "Turbulence", None),
        ("noise_scale", "Upres Factor", lambda d: d.use_noise),
        ("noise_strength", "Strength", lambda d: d.use_noise),
        ("noise_pos_scale", "Scale", lambda d: d.use_noise),
        ("noise_time_anim", "Time", lambda d: d.use_noise),
        ("highres_sampling", "Emitter Sampling", lambda d: d.use_noise),
        H("Include"),
        ("force_collection", "Forces", None),
        ("effector_group", "Colliders", None),
        ("fluid_group", "Emitters", None),
    ]),
    "FUEL": ("Fuel Combustion", [
        ("burning_rate", "Fuel Burning Rate", None),
        ("flame_smoke", "Smoke per Fuel", None),
        ("flame_vorticity", "Flame Vorticity", None),
        ("flame_ignition", "Ignition Temperature", None),
        ("flame_max_temp", "Maximum Temperature", None),
        ("flame_smoke_color", "Smoke Color", None),
    ]),
    "LIQUID": ("Liquid", [
        ("simulation_method", "Method", None),
        ("flip_ratio", "FLIP Ratio", lambda d: d.simulation_method == "FLIP"),
        ("use_flip_particles", "Show Particles", None),
        H("Particles"),
        ("particle_radius", "Radius", None),
        ("particle_number", "Particles per Voxel", None),
        ("particle_randomness", "Randomness", None),
        ("particle_min", "Minimum", None),
        ("particle_max", "Maximum", None),
        ("particle_band_width", "Narrow Band Width", None),
        ("sys_particle_maximum", "Particle Limit", None),
        H("Colliders"),
        ("use_fractions", "Fractional Colliders", None),
        ("fractions_threshold", "Threshold", lambda d: d.use_fractions),
        ("fractions_distance", "Distance", lambda d: d.use_fractions),
    ]),
    "VISCOSITY": ("Viscosity", [
        ("use_viscosity", "Viscosity", None),
        ("viscosity_value", "Strength", lambda d: d.use_viscosity),
        H("Diffusion"),
        ("use_diffusion", "Diffusion", None),
        ("viscosity_base", "Base", lambda d: d.use_diffusion),
        ("viscosity_exponent", "Exponent", lambda d: d.use_diffusion),
        ("surface_tension", "Surface Tension", lambda d: d.use_diffusion),
    ]),
    "MESH": ("Mesh", [
        ("use_mesh", "Make Mesh", None),
        ("mesh_scale", "Upres Factor", lambda d: d.use_mesh),
        ("mesh_particle_radius", "Particle Radius", lambda d: d.use_mesh),
        ("mesh_generator", "Mesher", lambda d: d.use_mesh),
        ("mesh_smoothen_pos", "Smooth Positive", lambda d: d.use_mesh and d.mesh_generator == "IMPROVED"),
        ("mesh_smoothen_neg", "Smooth Negative", lambda d: d.use_mesh and d.mesh_generator == "IMPROVED"),
        ("mesh_concave_upper", "Upper Concavity", lambda d: d.use_mesh and d.mesh_generator == "IMPROVED"),
        ("mesh_concave_lower", "Lower Concavity", lambda d: d.use_mesh and d.mesh_generator == "IMPROVED"),
        ("use_speed_vectors", "Motion Vectors", lambda d: d.use_mesh),
    ]),
    "SPRAY": ("Spray and Foam", [
        ("use_spray_particles", "Spray", None), ("use_foam_particles", "Foam", None),
        ("use_bubble_particles", "Bubbles", None), ("use_tracer_particles", "Tracers", None),
        ("particle_scale", "Upres Factor", None),
        ("sndparticle_combined_export", "Combine", None),
        H("Emission"),
        ("sndparticle_sampling_wavecrest", "Wave Crest Sampling", None),
        ("sndparticle_sampling_trappedair", "Trapped Air Sampling", None),
        ("sndparticle_potential_min_wavecrest", "Min Wave Crest", None),
        ("sndparticle_potential_max_wavecrest", "Max Wave Crest", None),
        ("sndparticle_potential_min_trappedair", "Min Trapped Air", None),
        ("sndparticle_potential_max_trappedair", "Max Trapped Air", None),
        ("sndparticle_potential_min_energy", "Min Kinetic Energy", None),
        ("sndparticle_potential_max_energy", "Max Kinetic Energy", None),
        ("sndparticle_potential_radius", "Potential Radius", None),
        ("sndparticle_update_radius", "Particle Update Radius", None),
        H("Life"),
        ("sndparticle_life_min", "Min Lifetime", None),
        ("sndparticle_life_max", "Max Lifetime", None),
        ("sndparticle_bubble_buoyancy", "Bubble Buoyancy", None),
        ("sndparticle_bubble_drag", "Bubble Drag", None),
        ("sndparticle_boundary", "At the Walls", None),
    ]),
    "GUIDES": ("Guides", [
        ("use_guide", "Guides", None),
        ("guide_source", "Source", lambda d: d.use_guide),
        ("guide_parent", "Guide Domain", lambda d: d.use_guide and d.guide_source == "DOMAIN"),
        ("guide_alpha", "Weight", lambda d: d.use_guide),
        ("guide_beta", "Size", lambda d: d.use_guide),
        ("guide_vel_factor", "Velocity Factor", lambda d: d.use_guide),
    ]),
    "CACHE": ("Cache", [
        ("cache_type", "Mode", None),
        ("cache_directory", "Folder", None),
        ("cache_frame_start", "Start", None),
        ("cache_frame_end", "End", None),
        ("cache_frame_offset", "Offset", lambda d: d.cache_type != "REPLAY"),
        ("cache_resumable", "Resumable", lambda d: d.cache_type == "MODULAR"),
        ("cache_data_format", "Volume Format", None),
        ("cache_mesh_format", "Mesh Format", lambda d: LIQ(d) and d.use_mesh),
        ("cache_particle_format", "Particle Format", LIQ),
        ("cache_noise_format", "Turbulence Format", lambda d: GAS(d) and d.use_noise),
        ("openvdb_cache_compress_type", "Compression", lambda d: d.cache_data_format == "OPENVDB"),
        ("openvdb_data_depth", "Precision", lambda d: d.cache_data_format == "OPENVDB"),
        ("export_manta_script", "Export Script", None),
    ]),
    "DRAW": ("Draw", [
        ("display_thickness", "Density Multiplier", GAS),
        ("display_interpolation", "Interpolation", None),
        ("use_slice", "Slice", None),
        ("slice_axis", "Axis", lambda d: d.use_slice),
        ("slice_depth", "Position", lambda d: d.use_slice),
        ("slice_per_voxel", "Slices per Voxel", lambda d: not d.use_slice),
        ("show_gridlines", "Grid Lines", lambda d: d.use_slice),
        ("gridlines_color_field", "Grid Color", lambda d: d.use_slice and d.show_gridlines),
        ("gridlines_cell_filter", "Cell Type", lambda d: d.use_slice and d.show_gridlines),
        ("gridlines_lower_bound", "Lower Bound", lambda d: d.use_slice and d.show_gridlines and d.gridlines_color_field == "RANGE"),
        ("gridlines_upper_bound", "Upper Bound", lambda d: d.use_slice and d.show_gridlines and d.gridlines_color_field == "RANGE"),
        ("gridlines_range_color", "Range Color", lambda d: d.use_slice and d.show_gridlines and d.gridlines_color_field == "RANGE"),
        H("Velocity"),
        ("show_velocity", "Draw Velocity", None),
        ("vector_display_type", "Style", lambda d: d.show_velocity),
        ("vector_field", "Field", lambda d: d.show_velocity),
        ("vector_scale_with_magnitude", "Scale with Speed", lambda d: d.show_velocity),
        ("vector_scale", "Scale", lambda d: d.show_velocity),
        ("vector_show_mac_x", "X", lambda d: d.show_velocity and d.vector_display_type == "MAC"),
        ("vector_show_mac_y", "Y", lambda d: d.show_velocity and d.vector_display_type == "MAC"),
        ("vector_show_mac_z", "Z", lambda d: d.show_velocity and d.vector_display_type == "MAC"),
        H("Color Map"),
        ("use_color_ramp", "Color by Field", None),
        ("color_ramp_field", "Field", lambda d: d.use_color_ramp),
        ("color_ramp_field_scale", "Scale", lambda d: d.use_color_ramp),
    ]),
    "SCENE": ("Forces", [
        ("force_collection", "Forces", None),
        ("effector_group", "Colliders", None),
        ("fluid_group", "Emitters", None),
    ]),
}
OUTPUT_TABS["LOOK"] = ("Look", [])                # the Smoke & Fire material's sliders (drawn by _output_page)
GAS_TABS = ["FLUID", "FORCES_GAS", "FUEL", "LOOK", "CACHE", "DRAW", "GUIDES"]
OUTPUT_TABS["SPRAY"] = ("Spray, Foam and Bubbles", OUTPUT_TABS["SPRAY"][1])
OUTPUT_TABS["SCENE"] = ("Forces", OUTPUT_TABS["SCENE"][1])
LIQUID_TABS = ["FLUID", "LIQUID", "VISCOSITY", "MESH", "SPRAY", "SCENE", "CACHE", "DRAW", "GUIDES"]

GASF = lambda f: f.flow_type != "LIQUID"         # noqa: E731
MESH = lambda f: f.flow_source == "MESH"          # noqa: E731
FLOW_ROWS = [
    H("Emission"),
    ("@b4d_flow_mode", "Mode", GASF),
    ("@b4d_flow_add", "Emission", GASF),
    ("@b4d_liquid_mode", "Emission", lambda f: not GASF(f)),
    ("velocity_normal", "Speed (m/s)", lambda f: not GASF(f) and f.flow_behavior == "INFLOW"),
    ("@b4d_stream_start", "Start Frame", lambda f: not GASF(f) and f.flow_behavior == "INFLOW"),
    ("@b4d_stream_end", "End Frame", lambda f: not GASF(f) and f.flow_behavior == "INFLOW"),
    ("use_inflow", "Emitting", lambda f: f.flow_behavior != "GEOMETRY"),
    ("surface_distance", "Thickness", lambda f: MESH(f) and (not GASF(f) or f.volume_density == 0.0 or f.use_plane_init)),
    ("volume_density", "Volume Amount", lambda f: MESH(f) and not f.use_plane_init and (not GASF(f) or f.volume_density > 0)),
    ("use_plane_init", "Open Shape", lambda f: MESH(f)),
    ("subframes", "Object Fidelity", None),
    ("particle_system", "Particles", lambda f: f.flow_source == "PARTICLES"),
    ("use_particle_size", "Set Size", lambda f: f.flow_source == "PARTICLES"),
    ("particle_size", "Size", lambda f: f.flow_source == "PARTICLES" and f.use_particle_size),
    H("Density", GASF),
    ("@b4d_flow_density", "Density", GASF),
    ("density", "Amount", lambda f: f.flow_type in ("SMOKE", "BOTH")),
    ("smoke_color", "Color", lambda f: f.flow_type in ("SMOKE", "BOTH")),
    ("density_vertex_group", "Map", MESH),
    H("Temperature", GASF),
    ("@b4d_flow_temp", "Temperature", GASF),
    ("temperature", "Amount", lambda f: GASF(f) and f.temperature != 0.0),
    ("use_absolute", "Absolute", GASF),
    H("Fuel", GASF),
    ("@b4d_flow_fuel", "Fuel", GASF),
    ("fuel_amount", "Amount", lambda f: f.flow_type in ("FIRE", "BOTH")),
    H("Velocity"),
    ("use_initial_velocity", "Initial Velocity", None),
    ("velocity_factor", "Object Velocity", lambda f: f.use_initial_velocity),
    ("velocity_normal", "Along Normals", lambda f: f.use_initial_velocity and MESH(f)),
    ("velocity_random", "Random", lambda f: f.use_initial_velocity and f.flow_source == "PARTICLES"),
    ("velocity_coord", "Velocity", lambda f: f.use_initial_velocity),
    H("Texture", lambda f: GASF(f) and MESH(f)),
    ("use_texture", "Use Texture", lambda f: GASF(f) and MESH(f)),
    ("noise_texture", "Texture", lambda f: f.use_texture and GASF(f)),
    ("texture_map_type", "Mapping", lambda f: f.use_texture and GASF(f)),
    ("uv_layer", "UV Map", lambda f: f.use_texture and GASF(f) and f.texture_map_type == "UV"),
    ("texture_size", "Size", lambda f: f.use_texture and GASF(f) and f.texture_map_type == "AUTO"),
    ("texture_offset", "Offset", lambda f: f.use_texture and GASF(f)),
]
EFFECTOR_ROWS = [
    ("use_effector", "Enabled", None),
    ("effector_type", "Type", None),
    ("subframes", "Sampling Substeps", None),
    ("surface_distance", "Thickness", None),
    ("use_plane_init", "Flat Surface", lambda e: e.effector_type == "COLLISION"),
    ("guide_mode", "Guide Mode", lambda e: e.effector_type == "GUIDE"),
    ("velocity_factor", "Velocity Factor", lambda e: e.effector_type == "GUIDE"),
]


def draw_rows(col, data, rows):
    for name, label, shown in rows:
        if shown is not None and not shown(data):
            continue
        if not name:
            col.separator()
            col.label(text=label)
            continue
        if name.startswith("@"):
            col.prop(data.id_data, name[1:], text=label)
            continue
        if name == "density_vertex_group":
            ob = data.id_data
            if ob.vertex_groups:
                col.prop_search(data, name, ob, "vertex_groups", text=label)
            continue
        if name == "uv_layer":
            ob = data.id_data
            col.prop_search(data, name, ob.data, "uv_layers", text=label)
            continue
        col.prop(data, name, text=label)


# --- the pages -------------------------------------------------------------------------------------------------------
def _output_page(col, ob, tab):
    d = domain(ob)
    if d is None:
        col.label(text="No simulation box (its Fluid modifier was taken off)")
        return
    if tab == "LOOK":
        _look_page(col, ob)
        return
    draw_rows(col, d, OUTPUT_TABS[tab][1])
    if tab == "CACHE":
        _bake_buttons(col, ob, d)
    elif tab == "FLUID":
        col.separator()
        col.operator("blenda4d.fluid_fit", text="Fit to Emitters Now", icon="FULLSCREEN_ENTER").name = ob.name


def _look_page(col, ob):
    rows = look_nodes(ob)
    if not rows:
        col.label(text="The box's material has no Smoke & Fire sliders")
        col.operator("blenda4d.smoke_fire_look", text="Use the Smoke & Fire Material", icon="MATERIAL").name = ob.name
        return
    for label, sock, _tip, _lo, _hi in rows:
        col.prop(sock, "default_value", text=label)
    mat = ob.active_material
    ramp = mat.node_tree.nodes.get("Flame Colors") if mat else None
    if ramp is not None and ramp.type == "VALTORGB":
        col.separator()
        col.label(text="Flame Colors")
        col.template_color_ramp(ramp, "color_ramp", expand=False)
    col.separator()
    _draw_render_smoke_fire(col, bpy.context.scene)


def draw_sim_tab(col, context):
    """Project Settings > Simulation > Fluid: the scene's Fluid Domains, and the main rows of each one (the same
    settings as on the Domain's own Fluid tab; nothing is kept twice)."""
    sc = context.scene
    from . import gpu_smoke
    gpu_smoke.draw_engine(col, sc)
    obs = outputs(sc)
    if not obs and gpu_smoke.domains(sc):
        return
    if not obs:
        col.label(text="No Fluid Domain in the scene: put a Fluid Flow tag on an object")
        r = col.row(align=True)
        r.operator("blenda4d.fluid_output", text="Fluid Domain (Smoke & Fire)", icon="VOLUME_DATA").gas = True
        r.operator("blenda4d.fluid_output", text="Fluid Domain (Liquid)", icon="MOD_FLUIDSIM").gas = False
        return
    for ob in obs:
        d = domain(ob)
        col.separator()
        col.label(text=f"{ob.name} ({'Smoke & Fire' if d.domain_type == 'GAS' else 'Liquid'})",
                  icon="VOLUME_DATA" if d.domain_type == "GAS" else "MOD_FLUIDSIM")
        col.prop(ob, "b4d_voxel_size", text="Voxel Size")
        for name, label in (("resolution_max", "Resolution Divisions"), ("time_scale", "Time Scale"),
                            ("cfl_condition", "Expected Advect Distance (CFL)"), ("timesteps_min", "Min Substeps"),
                            ("timesteps_max", "Max Substeps"), ("use_adaptive_domain", "Grow with the Smoke")):
            if name == "use_adaptive_domain" and d.domain_type != "GAS":
                continue
            col.prop(d, name, text=label)
        if d.domain_type == "GAS":
            col.prop(ob, "b4d_auto_size", text="Auto Size")
        _bake_buttons(col, ob, d)


def _bake_buttons(col, ob, d):
    col.separator()
    busy = d.is_cache_baking_any
    if busy or d.has_cache_baked_any:
        f, n, total = bake_progress(d)
        r = col.row()
        r.progress(factor=f, type="BAR", text=f"{'Baking' if busy else 'Baked'}: {n} of {total} frames")
    r = col.row(align=True)
    if busy:
        _op(r, ob, "PAUSE", "Stop")
    else:
        _op(r, ob, "BAKE", "Bake")
    _op(r, ob, "FREE", "Clear Cache")
    if d.cache_type == "MODULAR" and not busy:
        col.separator()
        col.label(text="Parts")
        for what, label, has in (("DATA", "Simulation", d.has_cache_baked_data),
                                 ("NOISE", "Turbulence", d.has_cache_baked_noise),
                                 ("MESH", "Mesh", d.has_cache_baked_mesh),
                                 ("PARTICLES", "Spray and Foam", d.has_cache_baked_particles),
                                 ("GUIDES", "Guides", d.has_cache_baked_guide)):
            if what == "NOISE" and not (d.domain_type == "GAS" and d.use_noise):
                continue
            if what in ("MESH", "PARTICLES") and d.domain_type != "LIQUID":
                continue
            if what == "MESH" and not d.use_mesh:
                continue
            if what == "GUIDES" and not d.use_guide:
                continue
            r = col.row(align=True)
            if d.cache_resumable and has and what == "DATA":
                _op(r, ob, "RESUME", "Resume")
            _op(r, ob, "FREE_" + what if has else "BAKE_" + what, ("Clear " if has else "Bake ") + label)


def _op(col, ob, what, text):
    op = col.operator("blenda4d.fluid_bake", text=text)
    op.name, op.what = ob.name, what


def page_tag(col, ob, key):
    from . import gpu_smoke
    if gpu_smoke.key_of(ob) == key:
        gpu_smoke.page_tag(col, ob, key)
        return
    if key == "FLUID_EFFECTOR":
        m = fluid_mod(ob, "EFFECTOR")
        if m is not None:
            draw_rows(col, m.effector_settings, EFFECTOR_ROWS)
        return
    f = flow(ob)
    if f is None:
        return
    draw_rows(col, f, FLOW_ROWS)
    gas = f.flow_type != "LIQUID"
    outs = outputs(bpy.context.scene, gas)
    col.separator()
    r = col.row()
    r.label(text=("Fluid Domain: " + outs[0].name) if outs else "No Fluid Domain: it simulates nowhere",
            icon="CHECKMARK" if outs else "ERROR")


def _page_maker(tab):
    return lambda col, ob: _output_page(col, ob, tab)


# --- operators -------------------------------------------------------------------------------------------------------
_BAKE = {"ALL": "bake_all", "FREE": "free_all", "PAUSE": "pause_bake",
         "BAKE_DATA": "bake_data", "FREE_DATA": "free_data", "RESUME": "bake_data",
         "BAKE_NOISE": "bake_noise", "FREE_NOISE": "free_noise", "BAKE_MESH": "bake_mesh", "FREE_MESH": "free_mesh",
         "BAKE_PARTICLES": "bake_particles", "FREE_PARTICLES": "free_particles",
         "BAKE_GUIDES": "bake_guides", "FREE_GUIDES": "free_guides"}


class BLENDA4D_OT_fluid_bake(bpy.types.Operator):
    """Bake or clear the simulation's cache (Blender's own Bake and Free). Bake fits the box first when Auto Size is
    on, keeps every frame on disk, and shows its progress"""
    bl_idname = "blenda4d.fluid_bake"
    bl_label = "Bake"
    name: bpy.props.StringProperty(options={"SKIP_SAVE"})
    what: bpy.props.StringProperty(options={"SKIP_SAVE"})

    def _run(self, context, how):
        ob = bpy.data.objects.get(self.name)
        what = self.what
        d = domain(ob) if ob else None
        if d is None:
            return {"CANCELLED"}
        if what == "BAKE":
            if ob.get("b4d_auto_size"):
                auto_size(context.scene, ob)
            if d.cache_type == "REPLAY":
                d.cache_type = "ALL"                  # a bake keeps every frame (Replay only keeps what was played)
            d.cache_frame_start, d.cache_frame_end = context.scene.frame_start, context.scene.frame_end
            what = "ALL" if d.cache_type == "ALL" else "BAKE_DATA"
        op = _BAKE.get(what)
        if op is None:
            return {"CANCELLED"}
        with context.temp_override(object=ob, active_object=ob):
            if how == "INVOKE_DEFAULT" and op.startswith("bake"):
                getattr(bpy.ops.fluid, op)("INVOKE_DEFAULT")    # a job: Blender's progress bar, the UI stays live
            else:
                getattr(bpy.ops.fluid, op)()
        return {"FINISHED"}

    def invoke(self, context, _event):
        return self._run(context, "INVOKE_DEFAULT")

    def execute(self, context):
        return self._run(context, "EXEC_DEFAULT")


class BLENDA4D_OT_fluid_fit(bpy.types.Operator):
    """The box is fitted round every emitter of its kind over the whole animation, with room round them"""
    bl_idname = "blenda4d.fluid_fit"
    bl_label = "Fit to Emitters"
    bl_options = {"REGISTER", "UNDO"}
    name: bpy.props.StringProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        ob = bpy.data.objects.get(self.name)
        if ob is None or not auto_size(context.scene, ob):
            return {"CANCELLED"}
        return {"FINISHED"}


def make_stream(context, location=None, radius=0.08, speed=1.5):
    """A Liquid Stream: a small disc at the 3D cursor, facing down, pouring liquid along its normal."""
    from .primitives import tidy_name
    import bmesh
    me = bpy.data.meshes.new("Liquid Stream")
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=16, radius=radius)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("Liquid Stream", me)
    context.collection.objects.link(ob)
    tidy_name(ob)
    ob.location = location if location is not None else context.scene.cursor.location
    ob.rotation_euler = (3.14159265, 0.0, 0.0)        # its normal points down: it pours down
    context.view_layer.update()
    add(context, ob, "LIQUID")
    f = flow(ob)
    f.use_plane_init = True
    f.surface_distance = 1.5
    ob.b4d_liquid_mode = "STREAM"
    f.velocity_normal = speed
    sc = context.scene
    ob["b4d_stream_start"], ob["b4d_stream_end"] = sc.frame_start, sc.frame_end
    return ob


class BLENDA4D_OT_liquid_stream(bpy.types.Operator):
    """A small disc at the 3D cursor that pours liquid down (a Fluid Flow, Liquid, Inflow, with its speed along its
    normal); its Fluid Domain comes with it"""
    bl_idname = "blenda4d.liquid_stream"
    bl_label = "Liquid Stream"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        ob = make_stream(context)
        for o in context.view_layer.objects.selected:
            o.select_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        return {"FINISHED"}


class BLENDA4D_OT_render_smoke_fire(bpy.types.Operator):
    """Cycles with the settings fire and smoke need: 32 samples and denoising, more volume bounces, a finer volume
    step, no light tree, persistent data, and the world's light off so the fire lights the scene"""
    bl_idname = "blenda4d.render_smoke_fire"
    bl_label = "Render Smoke & Fire"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        render_smoke_fire(context.scene)
        return {"FINISHED"}


class BLENDA4D_OT_smoke_fire_look(bpy.types.Operator):
    """Give the box the Smoke & Fire material, with its look as a few sliders"""
    bl_idname = "blenda4d.smoke_fire_look"
    bl_label = "Smoke & Fire Material"
    bl_options = {"REGISTER", "UNDO"}
    name: bpy.props.StringProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        ob = bpy.data.objects.get(self.name)
        if ob is None or ob.type != "MESH":
            return {"CANCELLED"}
        mat = smoke_fire_material(ob)
        if ob.data.materials:
            ob.data.materials[0] = mat
        else:
            ob.data.materials.append(mat)
        return {"FINISHED"}


class BLENDA4D_OT_fluid_output(bpy.types.Operator):
    """Make a Fluid Domain (gas or liquid)"""
    bl_idname = "blenda4d.fluid_output"
    bl_label = "Fluid Domain"
    bl_options = {"REGISTER", "UNDO"}
    gas: bpy.props.BoolProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        ob = make_output(context, self.gas, [o for o in context.selected_objects if o.type == "MESH"])
        for o in context.view_layer.objects.selected:
            o.select_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        return {"FINISHED"}


def _resolve(ob):
    from . import kinds
    if ob.get("b4d_type") in kinds.KINDS or ob.type != "MESH":
        return None
    d = domain(ob)
    return None if d is None else (GAS_DOMAIN if d.domain_type == "GAS" else LIQUID_DOMAIN)


@bpy.app.handlers.persistent
def _on_update(scene, depsgraph=None):
    """A Collider or Rigid Body tag put on while the scene has a Fluid Domain: it pushes gas and liquid aside too."""
    if depsgraph is None or not any(isinstance(u.id, bpy.types.Object) for u in depsgraph.updates):
        return
    if not outputs(scene):
        return
    from . import dynamics
    want = [o.name for o in scene.objects if o.type == "MESH" and fluid_mod(o) is None
            and o.get("b4d_fluid_collider") != "off" and dynamics.key_of(o) in ("COLLIDER", "RIGID")]
    if want:
        def run(names=tuple(want)):
            for n in names:
                o = bpy.data.objects.get(n)
                if o is not None:
                    _auto_collider(o)
            return None
        bpy.app.timers.register(run, first_interval=0.0)


classes = (BLENDA4D_OT_liquid_stream, BLENDA4D_OT_fluid_bake, BLENDA4D_OT_fluid_fit, BLENDA4D_OT_fluid_output, BLENDA4D_OT_render_smoke_fire,
           BLENDA4D_OT_smoke_fire_look)
_OB_PROPS = ("b4d_liquid_mode", "b4d_stream_start", "b4d_stream_end", "b4d_voxel_size", "b4d_auto_size", "b4d_flow_density", "b4d_flow_temp", "b4d_flow_fuel", "b4d_flow_mode",
             "b4d_flow_add")
_saved = {}


def register():
    from . import kinds, om_menu, tag_pages
    for c in classes:
        bpy.utils.register_class(c)
    P, O = bpy.props, bpy.types.Object
    O.b4d_voxel_size = P.FloatProperty(
        name="Voxel Size", get=_voxel_get, set=_voxel_set, min=0.0001, soft_max=1.0, subtype="DISTANCE", unit="LENGTH",
        precision=3, description="The size of one cell of the simulation: smaller is finer and slower (Blender: "
                                 "Resolution Divisions = the box's longest side / voxel size)")
    O.b4d_auto_size = P.BoolProperty(
        name="Auto Size", default=False,
        description="The box fits itself round every emitter over the whole animation when a tag goes on and before "
                    "each bake (written as the box's own place and size)")
    O.b4d_flow_density = P.BoolProperty(name="Density", get=_dens_get, set=_dens_set,
                                        description="Gives off smoke (Blender: Flow Type Smoke or Fire + Smoke)")
    O.b4d_flow_temp = P.BoolProperty(name="Temperature", get=_temp_get, set=_temp_set,
                                     description="Gives off heat, which rises (Blender: Temperature Difference)")
    O.b4d_flow_fuel = P.BoolProperty(name="Fuel", get=_fuel_get, set=_fuel_set,
                                     description="Gives off fuel, which burns into fire (Blender: Flow Type Fire)")
    O.b4d_liquid_mode = P.EnumProperty(name="Emission", items=_LIQUID_MODES, get=_liq_get, set=_liq_set,
                                       description="Blender: Flow Behavior")
    O.b4d_stream_start = P.IntProperty(name="Start Frame", default=1, update=_range_update,
                                       description="The stream starts pouring here (keys Blender's Use Flow)")
    O.b4d_stream_end = P.IntProperty(name="End Frame", default=250, update=_range_update,
                                     description="The stream stops after here (keys Blender's Use Flow)")
    O.b4d_flow_mode = P.EnumProperty(name="Mode", items=_MODES, get=_mode_get, set=_mode_set)
    O.b4d_flow_add = P.EnumProperty(name="Emission", items=_ADDS, get=_add_get, set=_add_set,
                                    description="Blender: Flow Behavior")
    from . import render_settings
    if _draw_render_smoke_fire not in render_settings.ENGINE_EXTRA:
        render_settings.ENGINE_EXTRA.append(_draw_render_smoke_fire)
    for kind, label, tabs in ((GAS_DOMAIN, "Fluid Domain", GAS_TABS), (LIQUID_DOMAIN, "Fluid Domain", LIQUID_TABS)):
        kinds.add(kind, label, "VOLUME_DATA" if kind == GAS_DOMAIN else "MOD_FLUIDSIM",
                  create=(lambda gas: lambda context: make_output(context, gas))(kind == GAS_DOMAIN),
                  tabs=[("FL_" + t, OUTPUT_TABS[t][0]) for t in tabs],
                  pages={"FL_" + t: _page_maker(t) for t in tabs},
                  titles={"FL_" + t: OUTPUT_TABS[t][0] for t in tabs},
                  describe="The box the simulation is worked out in (a Fluid domain in Blender)")
    kinds.resolver(_resolve)
    tags, done = {}, False
    for k, t in om_menu.TAGS.items():               # after the other simulation tags
        if done is False and t[0] != "Simulation" and any(v[0] == "Simulation" for v in tags.values()):
            tags.update(TAGS)
            done = True
        tags[k] = t
    if not done:
        tags.update(TAGS)
    _saved.clear()
    _saved.update(om_menu.TAGS)
    om_menu.TAGS.clear()
    om_menu.TAGS.update(tags)
    for k in KEYS:
        om_menu.HOOKS[k] = (has, _tag_add, remove)
        tag_pages.EXTRA_PAGES[k] = (lambda k: lambda col, ob: page_tag(col, ob, k))(k)
    if _on_update not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_update)
    from . import gpu_smoke
    gpu_smoke.register()


def unregister():
    from . import kinds, om_menu, tag_pages, gpu_smoke
    gpu_smoke.unregister()
    if _on_update in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_update)
    for k in KEYS:
        om_menu.HOOKS.pop(k, None)
        tag_pages.EXTRA_PAGES.pop(k, None)
    if _saved:
        om_menu.TAGS.clear()
        om_menu.TAGS.update(_saved)
    if _resolve in kinds.RESOLVERS:
        kinds.RESOLVERS.remove(_resolve)
    kinds.KINDS.pop(GAS_DOMAIN, None)
    kinds.KINDS.pop(LIQUID_DOMAIN, None)
    from . import render_settings
    if _draw_render_smoke_fire in render_settings.ENGINE_EXTRA:
        render_settings.ENGINE_EXTRA.remove(_draw_render_smoke_fire)
    for n in _OB_PROPS:
        if hasattr(bpy.types.Object, n):
            delattr(bpy.types.Object, n)
    for c in reversed(classes):
        bpy.utils.unregister_class(c)

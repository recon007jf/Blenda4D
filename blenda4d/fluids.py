# SPDX-License-Identifier: GPL-3.0-or-later
"""Pyro and Liquids (Simulate menu): smoke, fire and liquid on Blender's own fluid simulation (Mantaflow).

Every row on these pages is one of Blender's own fluid settings, shown under a Cinema 4D-style name, so a file made
here plays and bakes the same in plain Blender:
  - Pyro tag / Pyro Fuel tag: the object gives off smoke and heat / fuel that burns (a Fluid modifier, Flow).
  - Liquid tag: the object fills with liquid, pours it out or drains it (a Fluid modifier, Flow, Liquid).
  - Pyro Output / Liquid Output: the box the gas / liquid is worked out in (a Fluid modifier, Domain). The first tag
    makes one around its object; every Pyro and Liquid row of the scene's simulation is on its pages.
  - Fluid Collider tag: the object pushes gas and liquid aside, or steers it (a Fluid modifier, Effector). Collider and
    Rigid Body tags get one by themselves while the scene has an Output.
Blender's names for each row are in its tooltip (they come from Blender's own descriptions)."""
import bpy
from mathutils import Vector

FLOW_MOD, DOMAIN_MOD, EFFECTOR_MOD = "Pyro / Liquid", "Simulation Output", "Fluid Collider"
PYRO_OUT, LIQUID_OUT = "pyro_output", "liquid_output"
KEYS = ("PYRO", "PYRO_FUEL", "LIQUID", "FLUID_COLLIDER")
TAGS = {"PYRO": ("Simulation", "Pyro", "FORCE_FORCE", "Gives off smoke and heat (a Fluid flow in Blender)"),
        "PYRO_FUEL": ("Simulation", "Pyro Fuel", "FORCE_FORCE", "Gives off fuel that burns (a Fluid flow, Fire)"),
        "LIQUID": ("Simulation", "Liquid", "MOD_FLUIDSIM", "Fills with, pours or drains liquid (a Fluid flow, Liquid)"),
        "FLUID_COLLIDER": ("Simulation", "Fluid Collider", "MOD_PHYSICS",
                           "Pushes gas and liquid aside or steers it (a Fluid effector)")}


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
    """The scene's Output boxes (gas: only Pyro ones; False: only Liquid ones)."""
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


# --- the Output boxes ------------------------------------------------------------------------------------------------
def _bounds(obs):
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for o in obs:
        for c in o.bound_box:
            p = o.matrix_world @ Vector(c)
            lo = Vector(map(min, lo, p))
            hi = Vector(map(max, hi, p))
    return lo, hi


def _material(ob, gas):
    name = "Pyro" if gas else "Liquid"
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
    """A Pyro Output (gas) or Liquid Output box around the given objects: for gas, room to rise; for liquid, room to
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
    me = bpy.data.meshes.new("Pyro Output" if gas else "Liquid Output")
    v = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    me.from_pydata(v, [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    ob = bpy.data.objects.new(me.name, me)
    ob["b4d_type"] = PYRO_OUT if gas else LIQUID_OUT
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
    else:
        d.use_mesh = True                             # the liquid is drawn as a surface
        d.use_collision_border_bottom = True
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
    f = flow(ob)
    if f is not None:
        return "LIQUID" if f.flow_type == "LIQUID" else "PYRO_FUEL" if f.flow_type == "FIRE" else "PYRO"
    return "FLUID_COLLIDER" if fluid_mod(ob, "EFFECTOR") else None


def has(ob, key):
    if key == "FLUID_COLLIDER":
        return fluid_mod(ob, "EFFECTOR") is not None
    return key_of(ob) == key


def add(context, ob, key):
    if ob.type != "MESH" or has(ob, key) or domain(ob) is not None:
        return False
    if key == "FLUID_COLLIDER":
        m = _new_mod(ob, EFFECTOR_MOD, "EFFECTOR")
        m.effector_settings.effector_type = "COLLISION"
        ob["b4d_fluid_collider"] = "own"
        return True
    m = _new_mod(ob, FLOW_MOD, "FLOW")
    f = m.flow_settings
    if key == "LIQUID":
        f.flow_type, f.flow_behavior = "LIQUID", "GEOMETRY"
    else:
        f.flow_type = "FIRE" if key == "PYRO_FUEL" else "SMOKE"
        f.flow_behavior = "INFLOW"
        f.temperature = 1.0
    f.flow_source = "MESH"
    if key != "LIQUID" and f.flow_type == "SMOKE":
        f.surface_distance = 1.0
    _output_for(context, key != "LIQUID", ob)
    from . import dynamics                            # Blender's gas and liquid feel the scene's gravity: liquid falls
    dynamics.ensure_gravity(context)                  # and smoke rises against it. The first tag brings a Gravity
    dynamics.sync_gravity(context.scene)              # object, as the first Rigid Body tag does.
    return True


def remove(context, ob, key):
    if not has(ob, key):
        return False
    m = fluid_mod(ob, "EFFECTOR" if key == "FLUID_COLLIDER" else "FLOW")
    ob.modifiers.remove(m)
    if key == "FLUID_COLLIDER":
        ob["b4d_fluid_collider"] = "off"              # taken off by hand: not put back by itself
    return True


def _auto_collider(ob):
    """Collider and Rigid Body tags push gas and liquid aside too (as in C4D), while the scene has an Output."""
    from . import dynamics
    if ob.type != "MESH" or fluid_mod(ob) is not None or ob.get("b4d_fluid_collider") == "off":
        return
    if dynamics.key_of(ob) in ("COLLIDER", "RIGID"):
        m = _new_mod(ob, EFFECTOR_MOD, "EFFECTOR")
        m.effector_settings.effector_type = "COLLISION"
        m.effector_settings.use_plane_init = False
        ob["b4d_fluid_collider"] = "auto"


# --- the rows (Blender's own settings) -------------------------------------------------------------------------------
# A row: (setting, label, shown) - shown(d) or None for always. A heading: ("", text, shown).
def H(text, shown=None):
    return ("", text, shown)


GAS = lambda d: d.domain_type == "GAS"            # noqa: E731
LIQ = lambda d: d.domain_type == "LIQUID"         # noqa: E731

OUTPUT_TABS = {
    "BASIC": ("Basic Settings", [
        ("domain_type", "Type", None),
        ("resolution_max", "Resolution Divisions", None),
        ("time_scale", "Time Scale", None),
        ("cfl_condition", "Expected Advect Distance (CFL)", None),
        ("use_adaptive_timesteps", "Adaptive Substeps", None),
        ("timesteps_min", "Min Substeps", lambda d: d.use_adaptive_timesteps),
        ("timesteps_max", "Max Substeps", lambda d: d.use_adaptive_timesteps),
        ("delete_in_obstacle", "Clear Inside Colliders", None),
        H("Box Walls"),
        ("use_collision_border_front", "Front", None), ("use_collision_border_back", "Back", None),
        ("use_collision_border_left", "Left", None), ("use_collision_border_right", "Right", None),
        ("use_collision_border_top", "Top", None), ("use_collision_border_bottom", "Bottom", None),
        H("Adaptive Box", GAS),
        ("use_adaptive_domain", "Adaptive Box", GAS),
        ("additional_res", "Additional Divisions", lambda d: GAS(d) and d.use_adaptive_domain),
        ("adapt_margin", "Margin", lambda d: GAS(d) and d.use_adaptive_domain),
        ("adapt_threshold", "Threshold", lambda d: GAS(d) and d.use_adaptive_domain),
    ]),
    "FORCES_GAS": ("Extra Forces", [
        ("alpha", "Density Buoyancy", None),
        ("beta", "Temperature Buoyancy", None),
        ("vorticity", "Vorticity Strength", None),
        H("Dissolve"),
        ("use_dissolve_smoke", "Dissolve", None),
        ("dissolve_speed", "Time", lambda d: d.use_dissolve_smoke),
        ("use_dissolve_smoke_log", "Slow Fade", lambda d: d.use_dissolve_smoke),
        H("Turbulence"),
        ("use_noise", "Turbulence", None),
        ("noise_scale", "Upres Factor", lambda d: d.use_noise),
        ("noise_strength", "Strength", lambda d: d.use_noise),
        ("noise_pos_scale", "Scale", lambda d: d.use_noise),
        ("noise_time_anim", "Time", lambda d: d.use_noise),
        ("highres_sampling", "Emitter Sampling", lambda d: d.use_noise),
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
        ("guide_parent", "Guide Output", lambda d: d.use_guide and d.guide_source == "DOMAIN"),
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
GAS_TABS = ["BASIC", "FORCES_GAS", "FUEL", "GUIDES", "CACHE", "DRAW", "SCENE"]
LIQUID_TABS = ["BASIC", "LIQUID", "VISCOSITY", "MESH", "SPRAY", "GUIDES", "CACHE", "DRAW", "SCENE"]

FLOW_ROWS = [
    ("flow_type", "Emits", lambda f: f.flow_type != "LIQUID"),
    ("flow_behavior", "Mode", None),
    ("use_inflow", "Emit", lambda f: f.flow_behavior != "GEOMETRY"),
    ("subframes", "Sampling Substeps", None),
    H("Pyro", lambda f: f.flow_type != "LIQUID"),
    ("density", "Density", lambda f: f.flow_type in ("SMOKE", "BOTH")),
    ("smoke_color", "Color", lambda f: f.flow_type in ("SMOKE", "BOTH")),
    ("temperature", "Temperature", lambda f: f.flow_type != "LIQUID"),
    ("fuel_amount", "Fuel", lambda f: f.flow_type in ("FIRE", "BOTH")),
    ("use_absolute", "Absolute Density", lambda f: f.flow_type != "LIQUID"),
    H("Source"),
    ("flow_source", "Source", lambda f: f.flow_type != "LIQUID"),
    ("particle_system", "Particles", lambda f: f.flow_source == "PARTICLES"),
    ("use_particle_size", "Set Size", lambda f: f.flow_source == "PARTICLES"),
    ("particle_size", "Size", lambda f: f.flow_source == "PARTICLES" and f.use_particle_size),
    ("use_plane_init", "Flat Surface", lambda f: f.flow_source == "MESH"),
    ("surface_distance", "Surface Emission", lambda f: f.flow_source == "MESH"),
    ("volume_density", "Volume Emission", lambda f: f.flow_source == "MESH" and not f.use_plane_init),
    ("density_vertex_group", "Map", lambda f: f.flow_source == "MESH"),
    H("Initial Velocity"),
    ("use_initial_velocity", "Initial Velocity", None),
    ("velocity_factor", "Object Velocity", lambda f: f.use_initial_velocity),
    ("velocity_normal", "Along Normals", lambda f: f.use_initial_velocity and f.flow_source == "MESH"),
    ("velocity_random", "Random", lambda f: f.use_initial_velocity and f.flow_source == "PARTICLES"),
    ("velocity_coord", "Velocity", lambda f: f.use_initial_velocity),
    H("Texture", lambda f: f.flow_type != "LIQUID" and f.flow_source == "MESH"),
    ("use_texture", "Use Texture", lambda f: f.flow_type != "LIQUID" and f.flow_source == "MESH"),
    ("noise_texture", "Texture", lambda f: f.use_texture and f.flow_type != "LIQUID"),
    ("texture_map_type", "Mapping", lambda f: f.use_texture and f.flow_type != "LIQUID"),
    ("uv_layer", "UV Map", lambda f: f.use_texture and f.texture_map_type == "UV"),
    ("texture_size", "Size", lambda f: f.use_texture and f.texture_map_type == "AUTO"),
    ("texture_offset", "Offset", lambda f: f.use_texture and f.flow_type != "LIQUID"),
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
    rows = OUTPUT_TABS[tab][1]
    if tab == "BASIC":
        r = col.row()
        size = max(ob.dimensions) / max(d.resolution_max, 1)
        r.label(text=f"Voxel Size: {size * 100:.2f} cm")
    draw_rows(col, d, rows)
    if tab == "CACHE":
        _bake_buttons(col, ob, d)
    elif tab == "BASIC":
        col.separator()
        col.operator("blenda4d.fluid_fit", text="Fit to Emitters").name = ob.name


def _bake_buttons(col, ob, d):
    col.separator()
    col.label(text="Bake")
    busy = d.is_cache_baking_any
    if d.cache_type == "REPLAY":
        col.label(text="Replay: worked out as it plays; free it to start again")
        _op(col, ob, "FREE", "Free All")
        return
    if d.cache_type == "ALL":
        r = col.row(align=True)
        _op(r, ob, "PAUSE" if busy else "ALL", "Pause" if busy else "Bake All")
        _op(r, ob, "FREE", "Free All")
        return
    for what, label, has in (("DATA", "Data", d.has_cache_baked_data),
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
            _op(r, ob, "RESUME", "Resume Data")
        _op(r, ob, "FREE_" + what if has else "BAKE_" + what, ("Free " if has else "Bake ") + label)


def _op(col, ob, what, text):
    op = col.operator("blenda4d.fluid_bake", text=text)
    op.name, op.what = ob.name, what


def page_tag(col, ob, key):
    if key == "FLUID_COLLIDER":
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
    r.label(text=("Output: " + outs[0].name) if outs else "No Output box: it simulates nowhere",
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
    """Bake or free the simulation's cache (Blender's own Bake and Free)"""
    bl_idname = "blenda4d.fluid_bake"
    bl_label = "Bake"
    name: bpy.props.StringProperty(options={"SKIP_SAVE"})
    what: bpy.props.StringProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        ob = bpy.data.objects.get(self.name)
        op = _BAKE.get(self.what)
        if ob is None or op is None or domain(ob) is None:
            return {"CANCELLED"}
        with context.temp_override(object=ob, active_object=ob):
            getattr(bpy.ops.fluid, op)()
        return {"FINISHED"}


class BLENDA4D_OT_fluid_fit(bpy.types.Operator):
    """The box grows or shrinks to hold every emitter of its kind, with room around them"""
    bl_idname = "blenda4d.fluid_fit"
    bl_label = "Fit to Emitters"
    bl_options = {"REGISTER", "UNDO"}
    name: bpy.props.StringProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        ob = bpy.data.objects.get(self.name)
        d = domain(ob) if ob else None
        if d is None:
            return {"CANCELLED"}
        gas = d.domain_type == "GAS"
        ems = [o for o in context.scene.objects if flow(o) is not None and (flow(o).flow_type != "LIQUID") == gas]
        if not ems:
            return {"CANCELLED"}
        tmp = make_output(context, gas, ems)
        ob.location, ob.scale = tmp.location, tmp.scale
        me = tmp.data
        bpy.data.objects.remove(tmp)
        bpy.data.meshes.remove(me)
        return {"FINISHED"}


class BLENDA4D_OT_fluid_output(bpy.types.Operator):
    """Make a Pyro Output or Liquid Output box"""
    bl_idname = "blenda4d.fluid_output"
    bl_label = "Output"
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
    if ob.get("b4d_type") or ob.type != "MESH":
        return None
    d = domain(ob)
    return None if d is None else (PYRO_OUT if d.domain_type == "GAS" else LIQUID_OUT)


@bpy.app.handlers.persistent
def _on_update(scene, depsgraph=None):
    """A Collider or Rigid Body tag put on while the scene has an Output: it pushes gas and liquid aside too."""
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


classes = (BLENDA4D_OT_fluid_bake, BLENDA4D_OT_fluid_fit, BLENDA4D_OT_fluid_output)
_saved = {}


def register():
    from . import kinds, om_menu, tag_pages
    for c in classes:
        bpy.utils.register_class(c)
    for kind, label, tabs in ((PYRO_OUT, "Pyro Output", GAS_TABS), (LIQUID_OUT, "Liquid Output", LIQUID_TABS)):
        kinds.add(kind, label, "VOLUME_DATA" if kind == PYRO_OUT else "MOD_FLUIDSIM",
                  create=(lambda gas: lambda context: make_output(context, gas))(kind == PYRO_OUT),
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
        om_menu.HOOKS[k] = (has, add, remove)
        tag_pages.EXTRA_PAGES[k] = (lambda k: lambda col, ob: page_tag(col, ob, k))(k)
    if _on_update not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_update)


def unregister():
    from . import kinds, om_menu, tag_pages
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
    kinds.KINDS.pop(PYRO_OUT, None)
    kinds.KINDS.pop(LIQUID_OUT, None)
    for c in reversed(classes):
        bpy.utils.unregister_class(c)

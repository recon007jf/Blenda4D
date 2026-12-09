# SPDX-License-Identifier: GPL-3.0-or-later
"""Particles: emitters, Particle Groups, forces and mappers in the Object Manager (Simulate menu).

How it works, as users expect it:
- An emitter only sets how a particle starts: where it is born, how fast and which way it goes, how long it lives,
  its radius and colour. Making the first emitter makes a Particle Group too and links the emitter to it.
- A Particle Group holds the particles. It is a mesh object with one Geometry Nodes simulation (particles_nodes.py)
  built from the emitters linked to it and the forces and mappers that act on it.
- Forces and mappers change the particles every frame, top to bottom in Object Manager order. At the top level they act
  on every group; under a Particle Group they act on that group only. A mapper above an emitter acts one frame late, as
  the particles that emitter makes don't exist yet when it runs.
- Particles draw as dots in the viewport and render as spheres of their radius; their colour is the "color" attribute,
  which the group's material reads and any material can read with an Attribute node.
sync() runs after scene updates and builds a group's nodes again only when its stages change."""
import math

import bpy
import gpu
from gpu_extras.batch import batch_for_shader
from mathutils import Vector

from . import kinds
from . import particles_nodes as pn

GROUP = "pt_group"
EMITTER = "pt_emitter"
MESH_EMITTER = "pt_meshemitter"
SPLINE_EMITTER = "pt_splineemitter"
EMITTERS = (EMITTER, MESH_EMITTER, SPLINE_EMITTER)
FORCES = ("pt_gravity", "pt_wind", "pt_turbulence", "pt_rotation", "pt_vortex", "pt_attractor", "pt_fieldforce", "pt_friction", "pt_flock", "pt_followspline", "pt_surfaceflow")
MAPPERS = ("pt_colormapper", "pt_datamapper")
CONDITIONS = pn.CONDITIONS
TAKES_FIELDS = FORCES + ("pt_fieldcondition",)          # these have a Fields tab
MOD = "Blenda Particles"
LABELS = {"pt_emitter": "Basic Emitter", "pt_meshemitter": "Mesh Emitter", "pt_splineemitter": "Spline Emitter", "pt_kill": "Kill", "pt_spin": "Spin", "pt_timecondition": "Time Condition",
          "pt_fieldcondition": "Field Condition", "pt_wind": "Wind", "pt_rotation": "Rotation",
          "pt_attractor": "Attractor", "pt_fieldforce": "Field Force", "pt_collide": "Collide", "pt_spawn": "Spawn", "pt_hitmarks": "Hit Marks", "pt_group": "Particle Group", "pt_gravity": "Gravity",
          "pt_turbulence": "Turbulence", "pt_friction": "Friction", "pt_flock": "Flock", "pt_followspline": "Follow Spline", "pt_surfaceflow": "Surface Flow", "pt_vortex": "Vortex", "pt_colormapper": "Color Mapper",
          "pt_datamapper": "Data Mapper", "pt_math": "Math", "pt_switchgroup": "Switch Group"}
TIPS = {"pt_emitter": "Makes particles: where they are born, how fast and which way they go, how long they live",
        "pt_meshemitter": "Makes particles from an object: on its surface, at its points or inside it",
        "pt_splineemitter": "Makes particles from a spline: at its points or anywhere along it",
        "pt_wind": "Blows particles along its Z axis: they take on the wind's speed",
        "pt_rotation": "Swirls particles round its Y axis, like a whirlpool",
        "pt_attractor": "Pulls particles towards its centre (or pushes them away)",
        "pt_fieldforce": "Pushes particles along its Z axis wherever its fields reach, as hard as they say",
        "pt_timecondition": "What you put under it acts only on particles of a certain age, or during certain frames",
        "pt_fieldcondition": "What you put under it acts only on particles where its fields reach",
        "pt_kill": "Removes particles: everywhere or inside its ball or box, at once or by a chance each second",
        "pt_spin": "Turns particles as they fly, so the clones or objects that follow them tumble",
        "pt_collide": "Particles bounce off any object with a Collider Body tag by themselves (as the tag's Bounciness and Friction say); a Collide sets its own Bounce and Friction for its group, or makes them die there",
        "pt_spawn": "Makes new particles where particles hit, die, or as they move: splashes, sparks, debris, trails",
        "pt_hitmarks": "Particles leave marks where they hit a surface: it darkens there and dents, more with every hit",
        "pt_group": "Holds particles: emitters linked to it fill it, forces and mappers under it act only on it",
        "pt_gravity": "Pulls particles down (along the Gravity object's -Y), faster and faster",
        "pt_turbulence": "Pushes particles around in a swirling noise",
        "pt_friction": "Slows particles down, as air does: it tames turbulence",
        "pt_flock": "Makes particles fly as a flock or swim as a school: they keep apart, turn together and stay together",
        "pt_vortex": "The air of a tornado or whirlpool: it turns round its Y axis, fastest at the edge of its core, "
                     "spirals in from outside and rises inside; particles are carried along",
        "pt_followspline": "Particles fly along a spline, heading the way it runs, and come back to it when they stray",
        "pt_surfaceflow": "Particles that reach a surface stay on it and flow along it, wherever they came from",
        "pt_colormapper": "Colours particles from a gradient, by their age or their speed; it can set their light too",
        "pt_datamapper": "Changes the particles' size, light, opacity or speed through a curve, by their age or their speed",
        "pt_math": "Works out one part of the particles' velocity (X, Y or Z): multiply it, add to it or set it; "
                   "multiply by -1 to send them back the other way",
        "pt_switchgroup": "Moves the particles it reaches into another Particle Group, where that group's forces and "
                          "modifiers act on them; they keep their place, speed, colour and age"}
ICONS = {"pt_emitter": "PARTICLES", "pt_meshemitter": "MOD_PARTICLES", "pt_splineemitter": "PARTICLE_PATH", "pt_wind": "FORCE_WIND", "pt_rotation": "FORCE_VORTEX", "pt_attractor": "FORCE_MAGNETIC",
         "pt_fieldforce": "FORCE_HARMONIC", "pt_timecondition": "TIME", "pt_fieldcondition": "MOD_MASK", "pt_kill": "X", "pt_spin": "DRIVER_ROTATIONAL_DIFFERENCE", "pt_collide": "MOD_PHYSICS", "pt_spawn": "MOD_EXPLODE", "pt_hitmarks": "MOD_DYNAMICPAINT", "pt_group": "PARTICLE_POINT", "pt_gravity": "FORCE_FORCE",
         "pt_turbulence": "FORCE_TURBULENCE", "pt_friction": "FORCE_DRAG", "pt_flock": "MOD_PARTICLE_INSTANCE", "pt_followspline": "CURVE_PATH", "pt_surfaceflow": "MOD_SHRINKWRAP", "pt_vortex": "MOD_SCREW", "pt_colormapper": "COLOR", "pt_datamapper": "FCURVE", "pt_math": "DRIVER_TRANSFORM", "pt_switchgroup": "UV_SYNC_SELECT"}
ORDER = ("pt_emitter", "pt_meshemitter", "pt_splineemitter", "pt_group", "pt_gravity", "pt_wind", "pt_turbulence", "pt_rotation", "pt_vortex",
         "pt_attractor", "pt_fieldforce", "pt_friction", "pt_flock", "pt_followspline", "pt_surfaceflow", "pt_colormapper", "pt_datamapper", "pt_math", "pt_switchgroup", "pt_spin", "pt_kill", "pt_collide", "pt_spawn", "pt_hitmarks", "pt_timecondition", "pt_fieldcondition")


def kind(ob):
    k = ob.get("b4d_type") if ob is not None else None
    return k if k in LABELS else None


def enabled(ob):
    return bool(ob.get("_b4d_enabled", True)) and not ob.hide_viewport


# --- settings ------------------------------------------------------------------------------------------------------

def _live(self, context):
    """A changed value reaches the particles through its driver; the simulation starts over from its first frame."""
    for g in groups(context.scene):
        g.update_tag()
    _restart_bodies(context.scene)


def _pushing(scene):
    return any(g.get("b4d_push_bodies") for g in groups(scene))


def _restart_bodies(scene, was_pushing=False):
    """Particles that push (or pushed) Rigid Bodies: when the particles start over, the bodies must too (their cached
    motion came from the old particles)."""
    rbw = scene.rigidbody_world if scene is not None else None
    if rbw is None or not (was_pushing or _pushing(scene)):
        return
    ts = rbw.time_scale                                 # a change to the world resets its cache (measured: a change
    rbw.time_scale = ts + 0.001                         # to the cache's own frame range leaves it current)
    rbw.time_scale = ts


def _is_domain(o):
    from . import fluids
    return fluids.domain(o) is not None


def _fluid_domains(scene):
    from . import fluids
    return [o for o in scene.objects if fluids.domain(o) is not None]


def _follow_fluid(self, context):
    """Follow Fluid ticked: the scene's fluid is picked if there is just one, and it is set up so particles can
    read it (its flow saved as OpenVDB, its box kept full size)."""
    if self.b4d_pe_ff and self.b4d_pe_fluid is None:
        doms = _fluid_domains(context.scene)
        if len(doms) == 1:
            self.b4d_pe_fluid = doms[0]                # (its own update runs this again, with the fluid set)
            return
    if self.b4d_pe_ff and self.b4d_pe_fluid is not None:
        pn.fluid_flow(self.b4d_pe_fluid, context.scene)
    _rebuild(self, context)


def _rebuild(self, context):
    """A changed mode changes the group's nodes: the next sync builds them again."""
    was = _pushing(bpy.context.scene)
    for g in groups(bpy.context.scene):
        g["b4d_pt_sig"] = []
    sync(bpy.context.scene)
    _restart_bodies(bpy.context.scene, was)


class BLENDA4D_PG_pt_sprite(bpy.types.PropertyGroup):
    image: bpy.props.PointerProperty(type=bpy.types.Image, name="Picture")


def _render_changed(self, context):
    """A look of its own (sprites, shapes, streaks, blobs) changes the group's nodes; the others only its material."""
    from . import particles_looks as looks
    if kind(self) != GROUP:
        return
    pn.material(self)
    if self.b4d_pg_render in looks.LOOKS or list(self.get("b4d_pt_sig", [])) != _signature(self, *plan(self, context.scene)):
        _rebuild(self, context)


def _material(self, context):
    """A new Render mode builds the group's material again; the simulation keeps its cache."""
    if kind(self) == GROUP:
        pn.material(self)


RANGES = {"RADIUS": (100.0, 300.0), "LUMINANCE": (0.0, 5.0), "OPACITY": (100.0, 0.0), "SPEED": (100.0, 0.0)}


def _target(self, context):
    """A new Parameter starts from a range that suits it (grow to 3x, light up, fade out, slow to a stop)."""
    self.b4d_pm_lower, self.b4d_pm_upper = RANGES[self.b4d_pm_target]
    _rebuild(self, context)


def _tag_names(src, keys):
    return [t.name for t in getattr(src, "b4d_ftags", ()) if getattr(t, "kind", "") in keys]


def _selections(self, context, edit_text):
    """Point and Polygon Selections of the emitter's object: its true/false point and face attributes."""
    src = self.b4d_pe_object if kind(self) == MESH_EMITTER else host(self)
    if src is None or src.type != "MESH":
        return []
    names = [a.name for a in src.data.attributes if a.data_type == "BOOLEAN" and a.domain in ("POINT", "FACE")
             and not a.name.startswith((".", "sharp_"))] + _tag_names(src, ("POINT_SEL", "POLY_SEL"))
    return sorted(n for n in set(names) if edit_text.lower() in n.lower())


def _maps(self, context, edit_text):
    """Vertex Maps of the emitter's object: its vertex groups."""
    src = self.b4d_pe_object if kind(self) == MESH_EMITTER else host(self)
    if src is None or src.type != "MESH":
        return []
    names = [g.name for g in src.vertex_groups] + _tag_names(src, ("VERTEX_MAP",))
    return sorted(n for n in set(names) if edit_text.lower() in n.lower())


# Spawn styles: each fills a Spawn's settings from a real-world reference (values refined against footage; see
# tools/tests/particles_spawn.py for the references). Keys: the b4d_sp_ settings they set.
def _style(name, tip, **kw):
    if "spread" in kw:
        kw["spread"] = math.radians(kw["spread"])
    base = dict(chance=100.0, count_var=50.0, inherit=0.0, speed_var=60.0, size_var=50.0, life_var=50.0,
                color_mode="KEEP")
    base.update(kw)
    return {"name": name, "tip": tip, "set": base}


SPAWN_STYLES = {
    "CUSTOM": {"name": "Custom", "tip": "Your own settings"},
    # raindrop splash on a hard surface (high-speed footage, MIT 2025; crown droplets a small fraction of the drop,
    # thrown low all round, landing within tens of cm)
    "RAIN": _style("Rain Splash", "A crown of small droplets thrown low and out all round where a drop lands",
                   when="HIT", dir="SURFACE", spread=50.0, count=8, speed=150.0, size=35.0, life=6.0),
    # a bullet on steel (ricochet studies): a flat, fast fan of white-hot specks round the way it bounces, gone in a
    # fraction of a second, skipping along the plate (each far smaller than the bullet in truth; drawn about its
    # size, as a glowing streak needs some width to show)
    "METAL": _style("Metal Sparks", "A fast fan of hot specks off a bullet or blade striking metal, round the way it bounces",
                    when="HIT", dir="BOUNCE", spread=40.0, count=40, speed=6000.0, speed_var=100.0, size=150.0,
                    life=0.25, life_var=80.0, color_mode="SET", color=(1.0, 0.72, 0.32)),
    # a blaster bolt's hit (film convention): sparks in the bolt's colour, out from the surface in a wide cone,
    # slower than metal sparks, fading over half a second
    "LASER": _style("Energy Sparks", "Sparks in the bolt's own colour where an energy bolt or beam hits, out from the surface",
                    when="HIT", dir="SURFACE", spread=90.0, count=25, speed=1000.0, speed_var=80.0, size=60.0,
                    life=0.4, life_var=60.0),
    # a bullet into concrete or brick (impact ejecta studies): a few chips, out from the hole in a cone, falling and
    # bouncing for about a second
    "DEBRIS": _style("Debris", "Chips knocked out of concrete, brick or stone, out from the hole, falling and bouncing",
                     when="HIT", dir="BOUNCE", spread=70.0, count=12, speed=2500.0, speed_var=80.0, size=100.0,
                     size_var=120.0, life=1.5, color_mode="SET", color=(0.55, 0.53, 0.5)),
    # the dust a hit kicks up (plaster, concrete, dirt): many small puffs thrown out fast, which the air stops within
    # a fraction of a second (give their group Friction); they linger a few seconds
    "DUST": _style("Dust Puff", "A puff of dust kicked up where something hits plaster, concrete or dirt",
                   when="HIT", dir="BOUNCE", spread=110.0, count=40, speed=800.0, speed_var=80.0, size=300.0,
                   life=2.0, color_mode="SET", color=(0.6, 0.57, 0.52)),
    # embers off a fire (wind-tunnel and field studies of lofted firebrands): now and then a burning speck carries
    # on up with the hot air, glowing orange for seconds
    "EMBERS": _style("Embers", "Now and then a glowing ember drifts on up out of a dying flame",
                     when="DEATH", dir="CARRY", spread=90.0, count=1, count_var=0.0, chance=15.0, speed=150.0,
                     inherit=50.0, size=40.0, life=4.0, life_var=60.0, color_mode="SET", color=(1.0, 0.45, 0.12)),
    # a firework star's glitter or willow tail: sparks shed behind it as it flies, falling and burning out
    "TRAIL": _style("Spark Trail", "Sparks shed along the way each particle goes: a firework star's glittering tail",
                    when="TRAIL", dir="ALL", rate=120.0, speed=50.0, speed_var=100.0, inherit=10.0, size=40.0,
                    life=1.5, life_var=60.0),
}


def _spawn_style(self, context):
    st = SPAWN_STYLES.get(self.b4d_sp_style, {})
    for k, v in st.get("set", {}).items():
        setattr(self, "b4d_sp_" + k, v)


def _props():
    O, P = bpy.types.Object, bpy.props
    live, rb = dict(update=_live), dict(update=_rebuild)
    # the project (Project page: nothing selected): Simulation
    Sc = bpy.types.Scene
    Sc.b4d_sim_substeps = P.IntProperty(name="Substeps", default=1, min=1, max=64, soft_max=16, **rb,
                                        description="Steps worked out within each frame: more follow fast particles "
                                                    "and strong forces more closely, and take longer")
    # replaced (Dec 3) by the one project Gravity shared with Dynamics (b4d_dyn_gravity, Project Settings >
    # Simulation, m/s per second); kept so files saved with it open the same (moved over on load, _carry_gravity)
    Sc.b4d_sim_gravity = P.FloatProperty(name="Gravity", default=0.0, options={"HIDDEN"},
                                         description="Not used: the project's Gravity is under Simulation")
    Sc.b4d_rendered_view = P.BoolProperty(name="Rendered Viewport", default=False, options={"SKIP_SAVE"},
                                          description="A 3D view shows the render (Rendered shading): the render "
                                                      "looks show there too (set by Blenda)")
    # emitter: Emission
    O.b4d_pe_group = P.PointerProperty(name="Group", type=bpy.types.Object, poll=lambda s, o: kind(o) == GROUP, **rb,
                                       description="The Particle Group this emitter fills")
    O.b4d_pe_mode = P.EnumProperty(name="Emission Mode", items=[
        ("CONSTANT", "Constant", "A steady stream: Rate particles every second"),
        ("SHOT", "Shot", "One burst of Count particles on the Start Frame"),
        ("PULSE", "Pulse", "A burst of Count particles every Interval frames from the Start Frame")], default="CONSTANT", **rb)
    O.b4d_pe_rate = P.FloatProperty(name="Rate", default=100.0, min=0.0, soft_max=100000.0,
                                    description="Particles made every second (or every frame)", **live)
    O.b4d_pe_per = P.EnumProperty(name="Rate Per", items=[("FRAME", "Per Frame", "Rate particles every frame"),
                                                          ("SECOND", "Per Second", "Rate particles every second")],
                                  default="SECOND", **rb)
    O.b4d_pe_count = P.IntProperty(name="Count", default=100, min=0, soft_max=100000, description="Particles in each burst", **live)
    O.b4d_pe_interval = P.IntProperty(name="Interval", default=10, min=1, description="Frames between bursts", **live)
    O.b4d_pe_start = P.IntProperty(name="Start Frame", default=0, description="The frame emission starts", **live)
    O.b4d_pe_stop = P.IntProperty(name="Stop Frame", default=0, min=0,
                                  description="The last frame a Constant emitter makes particles (0: it never stops)", **live)
    O.b4d_pe_seed = P.IntProperty(name="Seed", default=0, min=0, description="Change it for another random pattern", **live)
    O.b4d_pe_shape = P.EnumProperty(name="Shape", items=[
        ("RECTANGLE", "Rectangle", "Particles are born anywhere on a flat rectangle"),
        ("CIRCLE", "Circle", "Particles are born anywhere on a flat disc"),
        ("CUBE", "Cube", "Particles are born anywhere inside a box"),
        ("SPHERE", "Sphere", "Particles are born anywhere inside a ball"),
        ("POINT", "Point", "Particles are born at the emitter's centre")], default="RECTANGLE", **rb)
    O.b4d_pe_size = P.FloatVectorProperty(name="Size", size=3, default=(100.0, 100.0, 100.0), min=0.0,
                                          description="The shape's size in cm (X, Y, Z)", **live)
    O.b4d_pe_radius = P.FloatProperty(name="Radius", default=50.0, min=0.0, description="The circle's or ball's radius in cm", **live)
    # emitter: Properties
    O.b4d_pe_life = P.FloatProperty(name="Lifetime", default=0.0, min=0.0,
                                    description="Frames a particle lives (0: it lives forever)", **live)
    O.b4d_pe_life_var = P.FloatProperty(name="Variance", default=0.0, min=0.0,
                                        description="Spread of lifetimes in frames, half each way (50 with 20: 40 to 60)", **live)
    O.b4d_pe_speed = P.FloatProperty(name="Speed", default=100.0, min=0.0, description="How fast particles leave, in cm per second", **live)
    O.b4d_pe_speed_var = P.FloatProperty(name="Variance", default=0.0, min=0.0,
                                         description="Spread of speeds in cm per second, half each way (100 with 50: 75 to 125)", **live)
    O.b4d_pe_direction = P.EnumProperty(name="Direction", items=[
        ("AXIS", "Axis", "Along the emitter's Z axis, spread inside a cone"),
        ("RADIAL", "Radial", "Outward from the emitter's centre"),
        ("RANDOM", "Random", "Every way at random"),
        ("CUSTOM", "Custom", "Along the Vector below, spread inside a cone of the Spread angle")], default="AXIS", **rb)
    O.b4d_pe_vector = P.FloatVectorProperty(name="Vector", size=3, default=(0.0, 0.0, 1.0),
                                            description="The way particles leave (X, Y, Z); only its direction counts", **live)
    O.b4d_pe_vspace = P.EnumProperty(name="Space", items=[
        ("LOCAL", "Local", "The Vector turns with the emitter"),
        ("GLOBAL", "Global", "The Vector is in the scene's axes, however the emitter turns")], default="LOCAL", **rb)
    O.b4d_pe_ff = P.BoolProperty(name="Follow Fluid", default=False, update=_follow_fluid,
                                 description="The particles are carried along by a smoke, fire or liquid simulation, "
                                             "as dust or sparks drift in its flow")
    O.b4d_pe_fluid = P.PointerProperty(type=bpy.types.Object, name="Fluid", update=_follow_fluid,
                                       poll=lambda self, o: _is_domain(o),
                                       description="The fluid (its box: the Fluid Domain) whose flow carries them")
    O.b4d_pe_ff_strength = P.FloatProperty(name="Strength", default=100.0, min=0.0, soft_max=100.0, subtype="PERCENTAGE",
                                           description="100%: they move just as the fluid does; less: they drift "
                                                       "into its flow more slowly, keeping some of their own way", **live)
    O.b4d_pe_mdir = P.EnumProperty(name="Direction", items=[
        ("NORMAL", "Normal", "Straight out of the surface, spread inside a cone"),
        ("RANDOM", "Random", "Every way at random"),
        ("CUSTOM", "Custom", "All one way, along the Vector below (a surface it flows on keeps only the part along it)")],
        default="NORMAL", **rb)
    O.b4d_pe_object = P.PointerProperty(name="Object", type=bpy.types.Object, poll=lambda s, o: o.type == "MESH" and kind(o) is None,
                                        description="The object particles are made from", **rb)
    O.b4d_pe_source = P.EnumProperty(name="Emit From", items=[
        ("SURFACE", "Surface", "Anywhere on its faces, evenly by area"),
        ("POINTS", "Points", "At its points"),
        ("VOLUME", "Volume", "Anywhere inside it (it must be closed)")], default="SURFACE", **rb)
    O.b4d_pe_restrict = P.StringProperty(name="Restriction", default="", search=_selections, **rb,
                                         description="Only from this Point or Polygon Selection (empty: the whole object)")
    O.b4d_pe_map = P.StringProperty(name="Vertex Map", default="", search=_maps, **rb,
                                    description="Fewer particles where the map is weaker, none where it is 0 (empty: even everywhere)")
    # a Basic Emitter under an object emits from that object
    O.b4d_pe_osource = P.EnumProperty(name="Emit From", items=[
        ("SURFACE", "Surface", "Anywhere on its faces"),
        ("POINTS", "Points", "At its points"),
        ("POLYCENTER", "Polygon Center", "At the middle of its faces"),
        ("EDGES", "Edges", "Anywhere along its edges")], default="SURFACE", **rb)
    O.b4d_pe_density = P.EnumProperty(name="Density", items=[
        ("MATERIAL", "Material", "Brighter where the object's material texture is brighter, none where it is black (even with no image texture)"),
        ("TEXTURE", "Texture", "Brighter where the picked image is brighter, none where it is black, on the object's UVs"),
        ("EVEN", "Even", "Evenly by area")], default="MATERIAL", **rb)
    O.b4d_pe_image = P.PointerProperty(name="Texture", type=bpy.types.Image, description="The image whose brightness sets where particles are born", **rb)
    # Spline Emitter
    O.b4d_pe_spline = P.PointerProperty(name="Spline", type=bpy.types.Object, poll=lambda s, o: o.type == "CURVE" and kind(o) is None,
                                        description="The spline particles are made from", **rb)
    O.b4d_pe_ssource = P.EnumProperty(name="Emit From", items=[
        ("ALONG", "Along", "Anywhere along the spline"),
        ("POINTS", "Points", "At its points, the intermediate points too")], default="ALONG", **rb)
    O.b4d_pe_sdist = P.EnumProperty(name="Distribution", items=[
        ("RANDOM", "Random", "Anywhere along it, evenly by length"),
        ("INTERVAL", "Interval", "At spots every Interval along it, taking turns")], default="RANDOM", **rb)
    O.b4d_pe_sinterval = P.FloatProperty(name="Interval", default=10.0, min=0.01, description="The distance between spots, in cm", **live)
    O.b4d_pe_thick = P.FloatProperty(name="Thickness", default=0.0, min=0.0,
                                     description="How far from the spline particles are born, in cm (0: on it)", **live)
    O.b4d_pe_thick_var = P.FloatProperty(name="Thickness Variance", default=0.0, min=0.0,
                                         description="Spread of that distance in cm, half each way", **live)
    O.b4d_pe_sdir = P.EnumProperty(name="Direction", items=[
        ("TANGENT", "Along", "Along the spline, spread inside a cone"),
        ("OUTWARD", "Outward", "Straight away from the spline, spread inside a cone"),
        ("RANDOM", "Random", "Every way at random")], default="OUTWARD", **rb)
    # Collide
    O.b4d_pc_mode = P.EnumProperty(name="Mode", items=[
        ("BOUNCE", "Bounce", "Particles bounce off what they hit"),
        ("KILL", "Kill", "Particles die where they hit")], default="BOUNCE", **rb)
    O.b4d_pc_spawned = P.EnumProperty(name="Spawned Particles", items=[
        ("HIT", "Hit", "Particles a Spawn made hit what this Collide hits, as the others do"),
        ("PASS", "Pass Through", "Particles a Spawn made pass through: a Surface Flow can take them (rain droplets)")],
        default="HIT", **rb)
    O.b4d_pc_bounce = P.FloatProperty(name="Bounce", default=50.0, min=0.0, soft_max=100.0, subtype="PERCENTAGE",
                                      description="How much of its speed into the surface a particle keeps, coming back out", **live)
    O.b4d_pc_friction = P.FloatProperty(name="Friction", default=10.0, min=0.0, max=100.0, subtype="PERCENTAGE",
                                        description="How much of its speed along the surface a particle loses when it hits", **live)
    O.b4d_pc_push = P.BoolProperty(name="Push Objects", default=False,
                                   description="Particles push the Rigid Body objects they hit, by their mass and speed", **rb)
    # Conditions
    O.b4d_pt_mode = P.EnumProperty(name="Mode", items=[
        ("AGE", "Age", "Particles whose age, in frames, is from From to To"),
        ("FRAME", "Frame", "Every particle, but only on the frames from From to To"),
        ("PULSE", "Pulse", "In a rhythm: on for Duration frames, then off for Gap frames, from the Start Frame; on each pulse "
                           "every particle passes by Chance")], default="AGE", **rb)
    O.b4d_pt_start = P.IntProperty(name="Start Frame", default=0, description="The frame the first pulse begins", **live)
    O.b4d_pt_duration = P.IntProperty(name="Duration", default=1, min=1, description="How many frames each pulse lasts", **live)
    O.b4d_pt_gap = P.IntProperty(name="Gap", default=10, min=0, description="How many frames between pulses", **live)
    O.b4d_pt_chance = P.FloatProperty(name="Chance", default=100.0, min=0.0, max=100.0, subtype="PERCENTAGE",
                                      description="On each pulse, the share of particles that pass, picked anew every pulse "
                                                  "(Invert passes the ones not picked)", **live)
    O.b4d_pt_seed = P.IntProperty(name="Seed", default=0, description="Which particles the chance picks: two Pulse "
                                  "conditions with the same Seed pick the same ones, so one inverted takes the rest", **live)
    O.b4d_pt_from = P.IntProperty(name="From", default=0, description="The first frame (of age, or of the scene) it passes", **live)
    O.b4d_pt_to = P.IntProperty(name="To", default=30, description="The last frame (of age, or of the scene) it passes", **live)
    O.b4d_pt_threshold = P.FloatProperty(name="Threshold", default=50.0, min=0.0, max=100.0, subtype="PERCENTAGE",
                                         description="It passes particles where its fields are at least this strong", **live)
    O.b4d_pt_invert = P.BoolProperty(name="Invert", default=False, description="Pass the other particles instead", **live)
    # Switch Group
    O.b4d_sw_into = P.PointerProperty(name="Into", type=bpy.types.Object, poll=lambda s, o: kind(o) == GROUP, **rb,
                                      description="The Particle Group the particles move into")
    # Math
    O.b4d_mt_part = P.EnumProperty(name="Property", items=[
        ("VELOCITY", "Velocity", "Their speed and heading"),
        ("POSITION", "Position", "Where they are")], default="VELOCITY", **rb)
    O.b4d_mt_axis = P.EnumProperty(name="Component", items=[
        ("X", "X", "Only the X part"), ("Y", "Y", "Only the Y part"), ("Z", "Z", "Only the Z part"),
        ("ALL", "All", "All three parts")], default="Y", **rb)
    O.b4d_mt_op = P.EnumProperty(name="Operation", items=[
        ("MULTIPLY", "Multiply", "Times the Value (-1 turns it round)"),
        ("ADD", "Add", "Plus the Value (cm per second for velocity, cm for position)"),
        ("SET", "Set", "Made the Value (cm per second for velocity, cm for position)"),
        ("TURN", "Quarter Turn", "Velocity only: turns the heading a quarter turn in the plane of the surface it is on "
                                 "(a Surface Flow with Stick), left for a Value above 0, right below; off a surface, "
                                 "round the X axis")], default="MULTIPLY", **rb)
    O.b4d_mt_value = P.FloatProperty(name="Value", default=-1.0, description="The number it works with", **live)
    # Spawn
    O.b4d_sp_style = P.EnumProperty(name="Style", items=[(k, v["name"], v["tip"]) for k, v in SPAWN_STYLES.items()],
                                    default="CUSTOM", update=_spawn_style,
                                    description="Fills in the settings below from a real-world reference; change any of them after")
    O.b4d_sp_when = P.EnumProperty(name="When", items=[
        ("HIT", "Hit", "Where a particle hits something a Collide in its group hits"),
        ("DEATH", "Death", "Where a particle dies (its lifetime ends, a Kill or a Collide removes it)"),
        ("TRAIL", "Moving", "All the time, along the way each particle goes: a trail")], default="HIT", **rb)
    O.b4d_sp_into = P.PointerProperty(name="Into", type=bpy.types.Object, poll=lambda s, o: kind(o) == GROUP, **rb,
                                      description="The Particle Group the new particles go into, with its own look and "
                                                  "forces (empty: the same group)")
    O.b4d_sp_chance = P.FloatProperty(name="Chance", default=100.0, min=0.0, max=100.0, subtype="PERCENTAGE",
                                      description="How likely each hit or death is to spawn at all", **live)
    O.b4d_sp_count = P.IntProperty(name="Count", default=6, min=0, soft_max=100,
                                   description="How many particles each hit or death makes", **live)
    O.b4d_sp_count_var = P.FloatProperty(name="Count Variation", default=0.0, min=0.0, max=100.0, subtype="PERCENTAGE",
                                         description="Up to this much fewer, at random (100%: from none to Count)", **live)
    O.b4d_sp_rate = P.FloatProperty(name="Rate", default=30.0, min=0.0, soft_max=500.0,
                                    description="How many particles each moving particle leaves behind every second", **live)
    O.b4d_sp_dir = P.EnumProperty(name="Direction", items=[
        ("BOUNCE", "Bounce", "Off the surface the way the particle bounces, spread in a cone (sparks)"),
        ("SURFACE", "Up", "Up and out from the surface all round, as a splash's crown (spread: how steep it gets)"),
        ("CARRY", "Onward", "On the way the particle was going, spread in a cone (debris, trails)"),
        ("ALL", "Every Way", "Every way at random (bursts)")], default="BOUNCE", **rb)
    O.b4d_sp_spread = P.FloatProperty(name="Spread", default=math.radians(60.0), min=0.0, max=math.pi, subtype="ANGLE",
                                      description="The width of the cone they leave in (Up: how steeply up from the "
                                                  "surface they may go, the lowest about 20 degrees)", **live)
    O.b4d_sp_speed = P.FloatProperty(name="Speed", default=300.0, min=0.0, description="How fast they leave, in cm per second", **live)
    O.b4d_sp_speed_var = P.FloatProperty(name="Speed Variation", default=50.0, min=0.0, max=200.0, subtype="PERCENTAGE",
                                         description="Spread of the speed, half each way (50%: 75% to 125%)", **live)
    O.b4d_sp_inherit = P.FloatProperty(name="Inherit", default=0.0, min=0.0, soft_max=100.0, subtype="PERCENTAGE",
                                       description="How much of the particle's own speed they carry on with", **live)
    O.b4d_sp_size = P.FloatProperty(name="Size", default=30.0, min=0.0, soft_max=200.0, subtype="PERCENTAGE",
                                    description="Their radius, as a share of the particle's", **live)
    O.b4d_sp_size_var = P.FloatProperty(name="Size Variation", default=50.0, min=0.0, max=200.0, subtype="PERCENTAGE",
                                        description="Spread of the size, half each way", **live)
    O.b4d_sp_life = P.FloatProperty(name="Lifetime", default=1.0, min=0.0, unit="TIME_ABSOLUTE",
                                    description="Seconds they live (0: as long as they last)", **live)
    O.b4d_sp_life_var = P.FloatProperty(name="Lifetime Variation", default=50.0, min=0.0, max=200.0, subtype="PERCENTAGE",
                                        description="Spread of the lifetime, half each way", **live)
    O.b4d_sp_color_mode = P.EnumProperty(name="Color", items=[
        ("KEEP", "Keep", "The colour of the particle they came from"),
        ("SET", "Set", "The Color below")], default="KEEP", **rb)
    O.b4d_sp_color = P.FloatVectorProperty(name="Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                           default=(1.0, 0.6, 0.2), **live)
    # Hit Marks
    O.b4d_hm_object = P.PointerProperty(name="Surface", type=bpy.types.Object,
                                        poll=lambda s, o: o.type == "MESH" and kind(o) is None, **rb,
                                        description="The object that takes the marks (it needs a Collider Body tag, "
                                                    "and a Collide in the group, for particles to hit it)")
    O.b4d_hm_radius = P.FloatProperty(name="Radius", default=4.0, min=0.01, description="How far round each hit the mark "
                                      "reaches, in cm", **live)
    O.b4d_hm_strength = P.FloatProperty(name="Strength", default=10.0, min=0.0, max=100.0, subtype="PERCENTAGE",
                                        description="How much each hit adds, of a full mark", **live)
    O.b4d_hm_fade = P.FloatProperty(name="Fade", default=0.0, min=0.0, max=100.0, subtype="PERCENTAGE",
                                    description="How much of the mark goes each second (0: it stays)", **live)
    O.b4d_hm_darken = P.FloatProperty(name="Darken", default=85.0, min=0.0, max=100.0, subtype="PERCENTAGE",
                                      description="How far a full mark turns the surface to Scorch", **live)
    O.b4d_hm_color = P.FloatVectorProperty(name="Scorch", subtype="COLOR", size=3, min=0.0, max=1.0,
                                           default=(0.02, 0.016, 0.012), **live)
    O.b4d_hm_depth = P.FloatProperty(name="Depth", default=0.3, min=0.0, soft_max=10.0,
                                     description="How far a full mark pushes the surface in, in cm (a dent)", **live)
    # Kill
    O.b4d_pk_area = P.EnumProperty(name="Area", items=[
        ("EVERYWHERE", "Everywhere", "Every particle it acts on"),
        ("SPHERE", "Sphere", "Only inside a ball around the Kill object"),
        ("BOX", "Box", "Only inside a box around the Kill object")], default="EVERYWHERE", **rb)
    O.b4d_pk_radius = P.FloatProperty(name="Radius", default=50.0, min=0.0, description="The ball's radius in cm", **live)
    O.b4d_pk_size = P.FloatVectorProperty(name="Size", size=3, default=(100.0, 100.0, 100.0), min=0.0,
                                          description="The box's size in cm (X, Y, Z)", **live)
    O.b4d_pk_chance = P.FloatProperty(name="Chance", default=100.0, min=0.0, max=100.0, subtype="PERCENTAGE",
                                      description="How likely a particle is to die each second (100: at once)", **live)
    # Spin
    O.b4d_ps_time = P.FloatProperty(name="Time", default=1.0, min=0.01, unit="TIME_ABSOLUTE",
                                    description="Seconds for one full turn", **live)
    O.b4d_ps_var = P.FloatProperty(name="Variation", default=0.0, min=0.0, max=200.0, subtype="PERCENTAGE",
                                   description="Spread of the speed of turning, half each way (50%: 75% to 125%)", **live)
    O.b4d_ps_friction = P.FloatProperty(name="Friction", default=0.0, min=0.0, max=100.0, subtype="PERCENTAGE",
                                        description="How much of its turning a particle loses each second of its age", **live)
    O.b4d_ps_axis = P.EnumProperty(name="Axis", items=[
        ("RANDOM", "Random", "Each particle about an axis of its own"),
        ("TRAVEL", "Travel", "About the way the particle is going"),
        ("CUSTOM", "Custom", "About the axis set below")], default="RANDOM", **rb)
    O.b4d_ps_vector = P.FloatVectorProperty(name="Axis", size=3, default=(0.0, 0.0, 1.0),
                                            description="The axis particles turn about (X, Y, Z)", **live)
    O.b4d_pc_mass = P.FloatProperty(name="Particle Mass", default=5.0, min=0.0, soft_max=1000.0,
                                    description="Each particle's mass in grams: how hard it pushes what it hits", **live)
    O.b4d_pe_spread = P.FloatProperty(name="Spread", default=0.0, min=0.0, max=math.pi, subtype="ANGLE",
                                      description="The width of the cone particles leave in", **live)
    O.b4d_pe_pradius = P.FloatProperty(name="Radius", default=1.0, min=0.0, description="Each particle's radius in cm", **live)
    O.b4d_pe_pradius_var = P.FloatProperty(name="Variance", default=0.0, min=0.0,
                                           description="Spread of radii in cm, half each way", **live)
    O.b4d_pe_color_mode = P.EnumProperty(name="Color", items=[
        ("CONSTANT", "Constant", "Every particle the Color below"),
        ("RANDOM", "Random", "A random bright colour for each particle")], default="CONSTANT", **rb)
    O.b4d_pe_color = P.FloatVectorProperty(name="Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                           default=(0.35, 0.85, 0.35), **live)
    # group
    O.b4d_pg_draw = P.EnumProperty(name="Draw", items=[
        ("DOTS", "Dots", "Every particle as a dot of its own radius in the viewport, never smaller than Draw Size"),
        ("TICKS", "Ticks", "Every particle as a small star of lines in the viewport; renders still use its radius"),
        ("ARROWS", "Arrows", "Every particle as an arrow along its flight, as long as it is fast; renders still use its radius"),
        ("LINES", "Lines", "Every particle as a line along its flight, as long as it is fast: pale where the particle is, "
                           "full colour toward where it is heading"),
        ("HANDLES", "Handles", "Every particle as three small axes (X red, Y green, Z blue), so its turn can be read"),
        ("RADIUS", "Spheres", "Every particle as a ball of its own radius")], default="DOTS", **rb)
    O.b4d_pg_draw_radius = P.BoolProperty(name="Draw Radius", default=False, description="Also draw a circle of each "
                                          "particle's radius around it in the viewport, to see their sizes without rendering")
    O.b4d_pg_render = P.EnumProperty(name="Render", items=[
        ("SOLID", "Solid", "Every particle a solid ball"),
        ("SOFT", "Soft", "Every particle a soft ball: solid in the middle, fading to clear at its edge"),
        ("GLOW", "Glow", "Every particle a soft ball that gives off its own light"),
        ("VOLUME", "Smoke", "The particles become one cloud, as smoke: each fades from its middle to its edge"),
        ("SPRITES", "Sprites", "Every particle a picture that always faces the camera: one or several (picked at random, "
                               "or played in turn over its life)"),
        ("SHAPES", "Shapes", "Every particle a soft dot, ring, star, spark or square that always faces the camera"),
        ("STREAKS", "Streaks", "Every particle a streak along its flight, a hot core inside a glow: tracer rounds, "
                               "sparks, rain"),
        ("BLOBS", "Blobs", "The particles melt into one surface: liquid, goo, wax")],
        default="SOLID", update=_render_changed)
    O.b4d_pg_sprites = P.CollectionProperty(type=BLENDA4D_PG_pt_sprite)
    O.b4d_pg_sprite_order = P.EnumProperty(name="Pictures", items=[
        ("RANDOM", "Random", "Each particle shows one of the pictures, picked at random"),
        ("LIFE", "Over Life", "Each particle plays the pictures in turn over its life, first to last (a flipbook)"),
        ("LOOP", "Loop", "Each particle plays the pictures in turn, over and over, at Frame Rate")],
        default="RANDOM", update=_rebuild)
    O.b4d_pg_sprite_fps = P.FloatProperty(name="Frame Rate", default=24.0, min=0.1, soft_max=60.0,
                                          description="Pictures a second, when looping", **live)
    O.b4d_pg_size = P.FloatProperty(name="Size", default=100.0, min=0.0, soft_max=1000.0, subtype="PERCENTAGE",
                                    description="How big each one is, as a share of its particle's size", **live)
    O.b4d_pg_turn = P.FloatProperty(name="Random Angle", default=100.0, min=0.0, max=100.0, subtype="PERCENTAGE",
                                    description="How far each is turned at random: 0 keeps them all upright", **live)
    O.b4d_pg_spin = P.FloatProperty(name="Spin", default=0.0, soft_min=-720.0, soft_max=720.0,
                                    description="How fast each turns, in degrees a second (half of them the other way)", **live)
    O.b4d_pg_tint = P.BoolProperty(name="Tint by Color", default=True, update=_material,
                                   description="Multiply the pictures by each particle's colour (white leaves them as they are)")
    O.b4d_pg_shading = P.EnumProperty(name="Shading", items=[
        ("UNLIT", "Unlit", "Its colour as it is, whatever the lights"),
        ("LIT", "Lit", "Lit by the scene's lights, as any surface"),
        ("GLOW", "Glow", "Gives off its own light (Glow sets how bright)")], default="UNLIT", update=_material)
    O.b4d_pg_shape = P.EnumProperty(name="Shape", items=[
        ("DOT", "Dot", "A soft round dot"), ("RING", "Ring", "A ring"), ("STAR", "Star", "A four-pointed star"),
        ("SPARK", "Spark", "A hot point inside a wide glow"), ("SQUARE", "Square", "A square")],
        default="DOT", update=_material)
    O.b4d_pg_core = P.FloatVectorProperty(name="Core Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                          default=(1.0, 0.95, 0.8), description="The hot middle of each streak", **live)
    O.b4d_pg_glow_color = P.FloatVectorProperty(name="Glow Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                                default=(1.0, 0.35, 0.05), description="The glow around the core", **live)
    O.b4d_pg_length = P.FloatProperty(name="Length", default=1.0, min=0.0, soft_max=10.0,
                                      description="How long each streak is, in frames of its flight: 1 is as far as it "
                                                  "goes in one frame", **live)
    O.b4d_pg_density = P.FloatProperty(name="Density", default=5.0, min=0.0, soft_max=100.0,
                                       description="How thick the cloud is", **live)
    O.b4d_pg_vol_size = P.FloatProperty(name="Size", default=300.0, min=1.0, soft_max=2000.0, subtype="PERCENTAGE",
                                        description="Each particle's puff of smoke, as a share of its radius", **live)
    O.b4d_pg_vol_grow = P.FloatProperty(name="Grow", default=150.0, min=0.0, soft_max=1000.0, subtype="PERCENTAGE",
                                        description="How much each puff spreads over its life: 100% doubles its radius by the end", **live)
    O.b4d_pg_clear = P.BoolProperty(name="Clear", default=False, description="Blobs are see-through, as water "
                                    "(light passes through them and bends, as in water)", **rb)
    O.b4d_pg_voxel = P.FloatProperty(name="Voxel Size", default=2.0, min=0.05, soft_max=20.0,
                                     description="The cloud's detail, in cm: smaller is finer and slower to render", **live)
    O.b4d_pg_noise = P.FloatProperty(name="Noise", default=60.0, min=0.0, max=100.0, subtype="PERCENTAGE",
                                     description="How much a swirling noise breaks the cloud into wisps", **live)
    O.b4d_pg_noise_scale = P.FloatProperty(name="Noise Scale", default=20.0, min=0.1, soft_max=500.0,
                                           description="The size of the wisps, in cm", **live)
    O.b4d_pg_vol_view = P.BoolProperty(name="Show in Viewport", default=False, update=_live,
                                       description="Show the render look in the viewport too (slower); off, the "
                                                   "viewport shows the particles as Draw says")
    O.b4d_pg_falloff = P.FloatProperty(name="Falloff", default=2.0, min=0.05, soft_max=10.0,
                                       description="How quickly a soft particle fades toward its edge: higher is a smaller, "
                                                   "softer core, lower holds it solid nearly to the edge", **live)
    O.b4d_pg_opacity = P.FloatProperty(name="Opacity", default=100.0, min=0.0, max=100.0, subtype="PERCENTAGE",
                                       description="How solid a soft particle is at its middle", **live)
    O.b4d_pg_glow = P.FloatProperty(name="Glow", default=2.0, min=0.0, soft_max=50.0,
                                    description="How bright glowing particles are", **live)
    O.b4d_pg_dot = P.FloatProperty(name="Draw Size", default=0.5, min=0.01, soft_max=16.0,
                                   description="The smallest a dot is drawn in the viewport (dots follow each particle's radius), and how big ticks are, in cm; arrows scale with it too "
                                               "(at 0.5 an arrow is about as long as a frame's travel)", **live)
    # forces
    O.b4d_pf_accel = P.FloatProperty(name="Acceleration", default=981.0, description="How hard it pulls, in cm per second per second", **live)
    O.b4d_pf_strength = P.FloatProperty(name="Strength", default=100.0, description="How hard it pushes, in cm per second per second", **live)
    O.b4d_pf_wind = P.FloatProperty(name="Wind Speed", default=200.0, description="How fast the wind blows, in cm per second", **live)
    O.b4d_pf_response = P.FloatProperty(name="Response", default=50.0, min=0.0, max=100.0, subtype="PERCENTAGE",
                                        description="How quickly particles take on the wind's speed: the share of the difference each second", **live)
    O.b4d_pf_limit = P.FloatProperty(name="Speed Limit", default=0.0, min=0.0,
                                     description="The fastest it lets particles go, in cm per second (0: no limit)", **live)
    O.b4d_pf_scale = P.FloatProperty(name="Scale", default=100.0, min=0.01, description="The size of the swirls, in cm", **live)
    O.b4d_pf_frequency = P.FloatProperty(name="Frequency", default=1.0, min=0.0, description="How fast the swirls change over time", **live)
    O.b4d_vx_speed = P.FloatProperty(name="Speed", default=6000.0, min=0.0,
                                     description="How fast the air turns at the edge of the core, in cm per second", **live)
    O.b4d_vx_core = P.FloatProperty(name="Core Radius", default=3000.0, min=0.0,
                                    description="The core's radius at the bottom, in cm: the air turns fastest at its edge", **live)
    O.b4d_vx_top = P.FloatProperty(name="Top Radius", default=12000.0, min=0.0,
                                   description="The core's radius at Height, in cm: wider than the bottom makes a funnel", **live)
    O.b4d_vx_height = P.FloatProperty(name="Height", default=60000.0, min=0.0,
                                      description="How tall the vortex is, in cm; above it, it fades out", **live)
    O.b4d_vx_inflow = P.FloatProperty(name="Inflow", default=40.0, min=0.0, soft_max=100.0, subtype="PERCENTAGE",
                                      description="How fast the air outside the core spirals in, as a share of its turning speed", **live)
    O.b4d_vx_updraft = P.FloatProperty(name="Updraft", default=3000.0, min=0.0,
                                       description="How fast the air rises in the core, in cm per second", **live)
    O.b4d_fl_speed = P.FloatProperty(name="Speed", default=1000.0, min=0.0, description="The speed they cruise at, in cm per second", **live)
    O.b4d_fl_space = P.FloatProperty(name="Personal Space", default=40.0, min=0.0, description="How close a neighbour may come before it moves away, in cm", **live)
    O.b4d_fl_separate = P.FloatProperty(name="Separation", default=1500.0, min=0.0, description="How hard they keep apart, in cm per second per second", **live)
    O.b4d_fl_align = P.FloatProperty(name="Alignment", default=150.0, min=0.0, soft_max=1000.0, subtype="PERCENTAGE", description="How quickly they turn to their neighbours' heading (per second)", **live)
    O.b4d_fl_cohere = P.FloatProperty(name="Cohesion", default=60.0, min=0.0, soft_max=1000.0, subtype="PERCENTAGE", description="How strongly they move to their neighbours' middle (per second)", **live)
    O.b4d_fs_spline = P.PointerProperty(name="Spline", type=bpy.types.Object, poll=lambda s, o: o.type == "CURVE", **rb, description="The path they follow")
    O.b4d_fs_speed = P.FloatProperty(name="Speed", default=800.0, min=0.0, description="How fast they go along the spline, in cm per second", **live)
    O.b4d_sf_object = P.PointerProperty(name="Surface", type=bpy.types.Object,
                                         poll=lambda s, o: o.type in pn.SURFACE_TYPES and kind(o) is None,
                                         **rb, description="The object whose surface the particles flow along")
    O.b4d_sf_catch = P.FloatProperty(name="Catch Distance", default=5.0, min=0.0, description="Particles this close to "
                                     "the surface (in cm, beyond their own size) are caught and stay on it", **live)
    O.b4d_sf_offset = P.FloatProperty(name="Height", default=0.0, description="How far above the surface they flow, in cm", **live)
    O.b4d_sf_speed = P.FloatProperty(name="Flow Speed", default=0.0, min=0.0, description="Caught particles keep "
                                     "moving along the surface at least this fast, in cm per second; 0: only as the "
                                     "forces move them", **rb)
    O.b4d_sf_cling = P.FloatProperty(name="Surface Tension", default=0.0, min=0.0, max=100.0, subtype="PERCENTAGE",
                                     description="How much the surface holds them back, as surface tension holds water. "
                                                 "0: they slide freely; 50%: drops creep down a slope at some 25 cm/s, "
                                                 "as rivulets on a window", **live)
    O.b4d_sf_wrap = P.BoolProperty(name="Stick", default=False, **rb,
                                   description="Every particle lies on the surface all the time and keeps its heading, "
                                               "turned over each edge with the surface: for wrapping effects round a model")
    O.b4d_sf_square = P.BoolProperty(name="Square Paths", default=False, **rb,
                                     description="With Stick: each particle runs along one of the surface's own two "
                                                 "directions (a box face's edges; on a ball east-west or north-south), "
                                                 "so its turns are square to the surface")
    O.b4d_sf_drip = P.FloatProperty(name="Drip Angle", default=math.radians(60.0), min=0.0, max=math.pi, subtype="ANGLE",
                                    description="Where the surface turns away more sharply than this (a corner or "
                                                "edge), they let go and drip off; gentler bends they follow round. "
                                                "180: they never let go (open edges aside)", **live)
    O.b4d_fs_radius = P.FloatProperty(name="Path Radius", default=150.0, min=0.0, description="How far from the spline they may roam freely, in cm", **live)
    O.b4d_pf_friction = P.FloatProperty(name="Friction", default=50.0, min=0.0, max=100.0, subtype="PERCENTAGE",
                                        description="How much of its speed a particle loses every second", **live)
    # mappers
    O.b4d_pm_mode = P.EnumProperty(name="Mode", items=[
        ("AGE", "Age %", "From the gradient's left end at birth to its right end at the end of the lifetime"),
        ("SPEED", "Speed", "From the left end when still to the right end at Maximum Speed")], default="AGE", **rb)
    O.b4d_pm_max_speed = P.FloatProperty(name="Maximum Speed", default=500.0, min=0.0,
                                         description="The speed (cm per second) that takes the gradient's right end", **live)
    O.b4d_pm_strength = P.FloatProperty(name="Strength", default=100.0, min=0.0, max=100.0, subtype="PERCENTAGE",
                                        description="How much the mapper replaces what the particles had", **live)
    O.b4d_pm_into_color = P.BoolProperty(name="Color", default=True, description="The gradient sets the particles' colour", **rb)
    O.b4d_pm_into_lum = P.BoolProperty(name="Luminance", default=False,
                                       description="The gradient's brightness sets how much light the particles give off", **rb)
    O.b4d_pm_lum = P.FloatProperty(name="Luminance", default=5.0, min=0.0, soft_max=100.0,
                                   description="The light a particle gives off where the gradient is at its brightest", **live)
    O.b4d_pm_target = P.EnumProperty(name="Parameter", items=[
        ("RADIUS", "Radius", "The particles' size, as a share of the radius they were born with"),
        ("LUMINANCE", "Luminance", "How much light the particles give off"),
        ("OPACITY", "Opacity", "How solid the particles are: 0% is invisible"),
        ("SPEED", "Speed", "How fast the particles go (cm per second); they keep their direction")],
        default="RADIUS", update=_target)
    O.b4d_pm_lower = P.FloatProperty(name="Lower", default=100.0, description="The value where the curve is at its bottom", **live)
    O.b4d_pm_upper = P.FloatProperty(name="Upper", default=300.0, description="The value where the curve is at its top", **live)


SCENE_PROPS = ("b4d_sim_substeps", "b4d_sim_gravity", "b4d_rendered_view")
PROPS = ("b4d_pe_group", "b4d_pe_mode", "b4d_pe_rate", "b4d_pe_per", "b4d_pf_friction", "b4d_pe_count", "b4d_pe_interval", "b4d_pe_start", "b4d_pe_stop",
         "b4d_pe_seed", "b4d_pe_shape", "b4d_pe_size", "b4d_pe_radius", "b4d_pe_life", "b4d_pe_life_var", "b4d_pe_speed",
         "b4d_pe_speed_var", "b4d_pe_direction", "b4d_pe_spread", "b4d_pe_pradius", "b4d_pe_pradius_var",
         "b4d_pe_color_mode", "b4d_pe_color", "b4d_pg_draw", "b4d_pg_dot", "b4d_pg_draw_radius", "b4d_pg_render", "b4d_pg_sprites", "b4d_pg_sprite_order",
         "b4d_pg_sprite_fps", "b4d_pg_size", "b4d_pg_turn", "b4d_pg_spin", "b4d_pg_tint", "b4d_pg_shading", "b4d_pg_shape",
         "b4d_pg_core", "b4d_pg_glow_color", "b4d_pg_length", "b4d_pg_falloff", "b4d_pg_opacity", "b4d_pg_glow",
         "b4d_pg_density", "b4d_pg_vol_size", "b4d_pg_vol_grow", "b4d_pg_voxel", "b4d_pg_noise", "b4d_pg_noise_scale", "b4d_pg_vol_view", "b4d_pg_clear", "b4d_pf_accel", "b4d_pf_strength", "b4d_pf_wind", "b4d_pf_response", "b4d_pf_limit", "b4d_fl_speed", "b4d_fl_space", "b4d_fl_separate", "b4d_fl_align", "b4d_fl_cohere", "b4d_vx_speed", "b4d_vx_core", "b4d_vx_top", "b4d_vx_height", "b4d_vx_inflow", "b4d_vx_updraft", "b4d_fs_spline", "b4d_fs_speed", "b4d_fs_radius", "b4d_sf_object", "b4d_sf_wrap", "b4d_sf_square", "b4d_sf_catch", "b4d_sf_offset", "b4d_sf_speed", "b4d_sf_cling", "b4d_sf_drip",
         "b4d_pf_scale", "b4d_pf_frequency", "b4d_pm_mode", "b4d_pm_max_speed", "b4d_pm_strength",
         "b4d_pm_into_color", "b4d_pm_into_lum", "b4d_pm_lum", "b4d_pm_target", "b4d_pm_lower", "b4d_pm_upper",
         "b4d_pe_mdir", "b4d_pe_osource", "b4d_pe_density", "b4d_pe_image", "b4d_pe_object", "b4d_pe_source", "b4d_pe_restrict", "b4d_pe_map", "b4d_pe_spline", "b4d_pe_ssource",
         "b4d_pe_sdist", "b4d_pe_sinterval", "b4d_pe_thick", "b4d_pe_thick_var", "b4d_pe_sdir", "b4d_pc_mode", "b4d_pc_bounce", "b4d_pc_friction", "b4d_pc_push", "b4d_pc_mass", "b4d_pc_spawned", "b4d_sp_style", "b4d_sp_when", "b4d_sp_into", "b4d_sp_chance", "b4d_sp_count", "b4d_sp_count_var", "b4d_sp_rate", "b4d_sp_dir", "b4d_sp_spread", "b4d_sp_speed", "b4d_sp_speed_var", "b4d_sp_inherit", "b4d_sp_size", "b4d_sp_size_var", "b4d_sp_life", "b4d_sp_life_var", "b4d_sp_color_mode", "b4d_sp_color", "b4d_hm_object", "b4d_hm_radius", "b4d_hm_strength", "b4d_hm_fade", "b4d_hm_darken", "b4d_hm_color", "b4d_hm_depth",
         "b4d_pk_area", "b4d_pk_radius", "b4d_pk_size", "b4d_pk_chance", "b4d_ps_time", "b4d_ps_var", "b4d_ps_friction",
         "b4d_ps_axis", "b4d_ps_vector",
         "b4d_pt_mode", "b4d_pt_from", "b4d_pt_to", "b4d_pt_threshold", "b4d_pt_invert",
         "b4d_pt_start", "b4d_pt_duration", "b4d_pt_gap", "b4d_pt_chance", "b4d_pt_seed",
         "b4d_pe_vector", "b4d_pe_vspace", "b4d_pe_ff", "b4d_pe_fluid", "b4d_pe_ff_strength", "b4d_mt_part", "b4d_mt_axis", "b4d_mt_op", "b4d_mt_value", "b4d_sw_into")


# --- the stages of a group -----------------------------------------------------------------------------------------

def groups(scene):
    return [o for o in scene.objects if kind(o) == GROUP] if scene is not None else []


def _om_walk(scene):
    """Every object, depth first in Object Manager order: the order stages run in."""
    from .managers import om_key
    kids = {}
    for o in scene.objects:
        kids.setdefault(o.parent, []).append(o)
    out = []

    def walk(parent):
        for o in sorted(kids.get(parent, []), key=om_key):
            if o.get("b4d_internal"):
                continue
            out.append(o)
            walk(o)
    walk(None)
    return out


def host(e):
    """The object a Basic Emitter sits under, which it then emits from (a polygon or procedural object), or None."""
    p = e.parent if e is not None and kind(e) == EMITTER else None
    if p is None or p.type != "MESH" or kind(p) is not None or p.get("b4d_internal"):
        return None
    return p


def carried(e):
    """The objects under an emitter: its particles show them (in turn), instead of dots and spheres."""
    if e is None or kind(e) not in EMITTERS:
        return []
    from .managers import om_key
    kids = list(e.children)
    top = e.parent
    if e.get("b4d_fx_role") == "source" and top is not None and top.get("b4d_type") == "pt_effect":
        kids += list(top.children)                   # a model dropped on a preset's top object counts as its source's
    kids = sorted((c for c in kids if kind(c) is None and not c.get("b4d_internal") and not c.get("b4d_fx_role")
                   and c.type in ("MESH", "CURVE", "SURFACE", "META", "FONT")), key=om_key)
    own = [c for c in kids if not c.get("b4d_standin")]
    return own or kids                               # a preset's stand-in model gives way to any model of the user's


def standins_off(e):
    """A preset's stand-in models under emitter e that a model of the user's has replaced."""
    if e is None or kind(e) not in EMITTERS:
        return []
    shown = set(carried(e))
    return [c for c in e.children if c.get("b4d_standin") and c not in shown]


def host_image(e, h):
    """The image a host emitter's Surface density reads: the picked one, or the first image texture on the object's
    material (the one feeding Base Color first); None: even."""
    if e.b4d_pe_osource != "SURFACE" or e.b4d_pe_density == "EVEN":
        return None
    if e.b4d_pe_density == "TEXTURE":
        return e.b4d_pe_image
    for slot in h.material_slots:
        m = slot.material
        if m is None or not m.use_nodes or m.node_tree is None:
            continue
        imgs = [n for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image is not None]
        base = [n for n in imgs if any(l.to_socket.name == "Base Color" for o in n.outputs for l in o.links)]
        if base or imgs:
            return (base or imgs)[0].image
    return None


def uv_name(h):
    uv = h.data.uv_layers
    if not len(uv):
        return None
    act = next((u for u in uv if u.active_render), uv.active)
    return act.name if act else uv[0].name


def _owner_group(ob):
    p = ob.parent
    while p is not None:
        if kind(p) == GROUP:
            return p
        p = p.parent
    return None


def cluster(group, scene):
    """The Particle Groups Switch Groups join group to (it among them, in groups() order). They run as one
    simulation, the first one's, each particle carrying which of them it is in (b4d_grp): moving between them is then
    only a number, so two groups can hand particles back and forth (as two simulations, each reading the other, they
    would make a dependency loop)."""
    gs = groups(scene)
    near = {g: set() for g in gs}
    for o in _om_walk(scene):
        if kind(o) != "pt_switchgroup" or not enabled(o) or o.b4d_sw_into not in near:
            continue
        if not all(enabled(c) for c in pn.conditions_above(o)):
            continue
        owner = _owner_group(o)
        for g in (gs if owner is None else [owner] if owner in near else []):   # at the top: every group's particles
            if g != o.b4d_sw_into:
                near[g].add(o.b4d_sw_into)
                near[o.b4d_sw_into].add(g)
    seen, i = [group], 0
    while i < len(seen):
        for n in near.get(seen[i], ()):
            if n not in seen:
                seen.append(n)
        i += 1
    return [g for g in gs if g in seen]


def stages_of(group, scene, members=None):
    """[(kind, object)] that act on group, in Object Manager order: its emitters, and the forces and mappers at the
    top level or under it. members (a cluster): those acting on any of them."""
    members = members or [group]
    out = []
    for o in _om_walk(scene):
        k = kind(o)
        if k is None or k == GROUP or k in CONDITIONS or not enabled(o):
            continue
        if k not in EMITTERS and not all(enabled(c) for c in pn.conditions_above(o)):
            continue                                         # a Condition turned off turns off what is under it
        if k in EMITTERS:
            if o.b4d_pe_group in members:
                out.append((k, o))
        else:
            owner = _owner_group(o)
            if owner is None or owner in members:
                out.append((k, o))
    return out


def plan(group, scene):
    """(stages, members) for group's node tree: in a cluster the first group simulates every member's stages and
    the others only show their share of its particles (no stages of their own); alone, members is None."""
    members = cluster(group, scene)
    if len(members) < 2:
        return stages_of(group, scene), None
    return (stages_of(group, scene, members) if members[0] == group else []), members


def incoming(group, scene):
    """[(Spawn, source group)]: Spawns acting on another group that put their new particles into this one."""
    out = []
    for g in groups(scene):
        if g == group:
            continue
        for k, o in stages_of(g, scene):
            if k == "pt_spawn" and o.b4d_sp_into == group:
                out.append((o, g))
    return out


def _signature(group, stages, members=None):
    sc = group.users_scene[0] if group.users_scene else bpy.context.scene
    from . import particles_looks as looks
    rl = group.b4d_pg_render
    look = f"{rl}:{group.b4d_pg_sprite_order}:{tuple(group.get('b4d_sprite_grid', ()))}:{group.b4d_pg_clear}" if rl in looks.LOOKS else "-"
    sig = [f"draw:{group.b4d_pg_draw}", f"look:{look}", f"sim:{pn.substeps(sc)}:{bool(pn.project_gravity(sc))}",
           "in:" + ",".join(f"{o.name}<{g.name}" for o, g in incoming(group, sc)),
           "with:" + ",".join(g.name for g in members or ()),
           # with no Collide of its own, the group bounces off every Collider tag: which surfaces those are
           "tags:" + ("-" if any(k == "pt_collide" for k, _o in stages) else
                      ",".join(f"{c.name}{'~' if pn.solid(c) != c else ''}:{c.rigid_body is not None}" for c in pn.colliders(sc)))]
    for k, o in stages:
        extra = ""
        if k == EMITTER:
            extra = f"{o.b4d_pe_mode}:{o.b4d_pe_per}:{o.b4d_pe_shape}:{o.b4d_pe_direction}:{o.b4d_pe_vspace}:{o.b4d_pe_color_mode}"
        if k in EMITTERS:
            extra += f":ff{o.b4d_pe_ff and o.b4d_pe_fluid is not None and o.b4d_pe_fluid.name}"
            h = host(o)
            if h is not None:
                img = host_image(o, h)
                extra += (f":on {h.name}:{o.b4d_pe_osource}:{o.b4d_pe_density}:{o.b4d_pe_mdir}:{img.name if img else ''}:"
                          f"{uv_name(h)}:{o.b4d_pe_restrict}:{o.b4d_pe_map}")
        elif k == MESH_EMITTER:
            src = o.b4d_pe_object
            extra = (f"{o.b4d_pe_mode}:{o.b4d_pe_per}:{o.b4d_pe_source}:{o.b4d_pe_mdir}:{o.b4d_pe_color_mode}:"
                     f"{src.name if src else ''}:{o.b4d_pe_restrict}:{o.b4d_pe_map}")
        elif k == SPLINE_EMITTER:
            src = o.b4d_pe_spline
            extra = (f"{o.b4d_pe_mode}:{o.b4d_pe_per}:{o.b4d_pe_ssource}:{o.b4d_pe_sdist}:{o.b4d_pe_sdir}:{o.b4d_pe_color_mode}:"
                     f"{src.name if src else ''}")
        elif k == "pt_collide":
            extra = f"{o.b4d_pc_mode}:{o.b4d_pc_push}:{o.b4d_pc_spawned}:" + ",".join(
                f"{c.name}{'+' if pn.pushable(c) else ''}{'~' if pn.solid(c) != c else ''}" for c in pn.colliders(group.users_scene[0] if group.users_scene else bpy.context.scene))
        elif k == "pt_kill":
            extra = o.b4d_pk_area
        elif k == "pt_hitmarks":
            extra = o.b4d_hm_object.name if o.b4d_hm_object else ""
        elif k == "pt_spawn":
            into = o.b4d_sp_into
            extra = f"{o.b4d_sp_when}:{o.b4d_sp_dir}:{o.b4d_sp_color_mode}:{into.name if into else ''}"
        elif k == "pt_surfaceflow":
            src = o.b4d_sf_object
            extra = f"{src.name if src else ''}{'~' if src and pn.solid(src) != src else ''}:{o.b4d_sf_cling > 0}:{o.b4d_sf_speed > 0}:{o.animation_data is not None}:{o.b4d_sf_wrap}:{o.b4d_sf_square}"
        if k in EMITTERS:
            extra += "|shows " + ",".join(c.name for c in carried(o))
        conds = pn.conditions_above(o) if k not in EMITTERS else []
        if conds:
            from . import moclone_fx
            extra += "|if " + ",".join(f"{c.name}:{c['b4d_type']}:{c.b4d_pt_mode}:" + "+".join(
                f"{f.obj.name}:{f.obj['b4d_type']}" for _i, f in moclone_fx.fields_of(c)) for c in conds)
        if k in FORCES:
            from . import moclone_fx
            extra += "|" + ",".join(f"{f.obj.name}:{f.obj['b4d_type']}" for _i, f in moclone_fx.fields_of(o))
        elif k == "pt_spin":
            extra = o.b4d_ps_axis
        elif k == "pt_math":
            extra = f"{o.b4d_mt_part}:{o.b4d_mt_axis}:{o.b4d_mt_op}"
        elif k == "pt_switchgroup":
            extra = o.b4d_sw_into.name if o.b4d_sw_into else "-"
        elif k == "pt_colormapper":
            extra = f"{o.b4d_pm_mode}:{o.b4d_pm_into_color}:{o.b4d_pm_into_lum}"
        elif k == "pt_datamapper":
            extra = f"{o.b4d_pm_mode}:{o.b4d_pm_target}"
        sig.append(f"{k}:{o.name}:{extra}")
    return sig


def rebuild(group, scene):
    stages, members = plan(group, scene)
    mod = group.modifiers.get(MOD)
    if mod is None:
        mod = group.modifiers.new(MOD, "NODES")
    mod.node_group = pn.build(group, stages, scene, members)
    group["b4d_pt_sig"] = _signature(group, stages, members)
    for name in group.get("b4d_push_bodies", []):      # the fields exist before the bodies start moving
        if scene.objects.get(name) is not None:
            _push_field(scene, scene.objects[name])
    group.update_tag()


_busy = [False]


def _heal(scene):
    """A Particle Group that lost its kind (Make Editable did that) is a group again: its nodes name it as their owner."""
    for o in scene.objects:
        if o.type == "MESH" and "b4d_type" not in o:
            m = o.modifiers.get(MOD)
            if m is not None and m.node_group is not None and m.node_group.get("b4d_owner") == o.name:
                o["b4d_type"] = GROUP


def sync(scene):
    if _busy[0] or scene is None:
        return
    _busy[0] = True
    try:
        _heal(scene)
        from . import particles_marks
        particles_marks.sync(scene)                     # (first: a surface's unmarked stand-in, for the groups to hit)
        for g in groups(scene):
            mod = g.modifiers.get(MOD)
            stages, members = plan(g, scene)
            if g.get("b4d_baked") and mod is not None and mod.node_group is not None:
                continue                                # baked: it plays its cache until that is cleared
            if (mod is None or mod.node_group is None or mod.node_group.get("b4d_owner") != g.name
                    or list(g.get("b4d_pt_sig", [])) != _signature(g, stages, members)):
                rebuild(g, scene)
        _carry(scene)
    finally:
        _busy[0] = False


def _carry(scene):
    """Objects under an emitter are what its particles show: they go to wireframe and out of renders (as a Cloner's
    children do), and come back when moved out."""
    keep, touched = set(), []
    for e in scene.objects:
        if kind(e) in EMITTERS:
            for c in standins_off(e):                # replaced stand-ins hide; they come back when the model is taken out
                if not c.hide_viewport:
                    c.hide_viewport = True
                    touched.append(c)
            for c in e.children:
                if c.get("b4d_standin") and c.hide_viewport and c not in standins_off(e):
                    c.hide_viewport = False
                    touched.append(c)
        if kind(e) in EMITTERS and enabled(e):
            for c in carried(e):
                keep.add(c.name)
                if "b4d_pt_carried" not in c:
                    c["b4d_pt_carried"] = {"display": c.display_type, "render": int(c.hide_render)}
                    c.display_type = "WIRE"
                    c.hide_render = True
                    touched.append(c)
    for o in scene.objects:
        if "b4d_pt_carried" in o and o.name not in keep:
            try:
                display, render = str(o["b4d_pt_carried"].get("display", "TEXTURED")), bool(o["b4d_pt_carried"].get("render", 0))
            except (TypeError, AttributeError):
                display, render = "TEXTURED", False
            del o["b4d_pt_carried"]
            o.display_type, o.hide_render = display, render
            touched.append(o)
    _unrecorded(touched)


def _unrecorded(obs):
    """What particles change on their own (hiding the objects they show) is not an edit for Variations to record:
    their last look at those objects is taken again, after the change."""
    if not obs:
        return
    try:
        from . import variations as V
    except ImportError:
        return
    if not V._snap:
        return
    for o in obs:
        try:
            V._snap[o.as_pointer()] = V.snapshot(o)
        except Exception:
            pass


@bpy.app.handlers.persistent
def _on_update(scene, depsgraph=None):
    sync(scene)


# --- particles push Rigid Bodies ---------------------------------------------------------------------------------
# Blender's rigid bodies take outside forces only from force fields, at their centre. Each pushed body gets a hidden
# Wind field of its own, kept on its centre and reaching no further than 1 cm; before every frame it is set to the push
# the particles gave the body in the frame before (impulse J over one frame is a force J * fps; a field's Strength
# reaches a rigid body as Strength / fps newtons, measured in Blender 5.2).

PUSH = "Blenda Push"


def _new_field(scene):
    """A Wind field object. (Only Blender's own operator gives an object its force field settings; it selects what it
    makes, so the selection is put back.)"""
    vl = bpy.context.view_layer if bpy.context.scene == scene else scene.view_layers[0]
    active, sel = vl.objects.active, [o for o in vl.objects if o.select_get(view_layer=vl)]
    with bpy.context.temp_override(scene=scene, view_layer=vl):
        bpy.ops.object.effector_add(type="WIND", location=(0.0, 0.0, 0.0))
    f = vl.objects.active
    for c in list(f.users_collection):
        c.objects.unlink(f)
    scene.collection.objects.link(f)
    f.select_set(False, view_layer=vl)
    for o in sel:
        o.select_set(True, view_layer=vl)
    vl.objects.active = active
    return f


def _push_field(scene, body):
    name = f"{PUSH} [{body.name}]"
    f = bpy.data.objects.get(name)
    if f is None:
        f = _new_field(scene)
        f.name = name
        f.empty_display_size = 0.01
        f["b4d_internal"] = True
        f.field.type = "WIND"
        f.field.shape = "POINT"
        f.field.flow = 0.0
        f.field.use_max_distance = True
        f.field.distance_max = 0.01
        f.hide_set(True)                               # out of sight (hide_viewport would switch the field off)
        f.hide_render = True
        f.hide_select = True
    elif name not in scene.collection.objects and not f.users_collection:
        scene.collection.objects.link(f)
    f["b4d_push_body"] = body.name
    return f


@bpy.app.handlers.persistent
def _push_bodies(scene, depsgraph=None):
    """Before a frame is worked out: every pushed body's field gets last frame's push. Not while a bake job steps the
    frames on its own thread (asking for the evaluated scene there crashed Blender), nor once the bodies are baked:
    their saved motion already holds the pushes."""
    rbw = scene.rigidbody_world
    if rbw is None or (rbw.point_cache is not None and rbw.point_cache.is_baked):
        return
    import threading
    if threading.current_thread() is not threading.main_thread():
        return
    pushes = {}
    dg = bpy.context.evaluated_depsgraph_get()
    for g in groups(scene):
        names = list(g.get("b4d_push_bodies", []))
        if not names:
            continue
        mesh = g.evaluated_get(dg).data
        a = mesh.attributes.get("b4d_push") if mesh is not None else None
        if a is None or len(a.data) != len(names):
            continue
        for name, d in zip(names, a.data):
            j = pushes.setdefault(name, [0.0, 0.0, 0.0])
            for k in range(3):
                j[k] += d.vector[k]
    fps = scene.render.fps / scene.render.fps_base
    from mathutils import Vector
    for f in [o for o in scene.objects if o.get("b4d_push_body")]:
        if f["b4d_push_body"] not in pushes:
            f.field.strength = 0.0
    for name, j in pushes.items():
        body = scene.objects.get(name)
        if body is None:
            continue
        f = _push_field(scene, body)
        jv = Vector(j)
        f.location = body.evaluated_get(dg).matrix_world.translation
        if jv.length < 1e-12:
            f.field.strength = 0.0
            continue
        f.rotation_euler = jv.normalized().to_track_quat("Z", "Y").to_euler()
        f.field.strength = jv.length * fps * fps


# --- creating ------------------------------------------------------------------------------------------------------

def _new_empty(context, k, size=0.5):
    from .primitives import tidy_name
    ob = bpy.data.objects.new(LABELS[k], None)
    ob.empty_display_type = "PLAIN_AXES"
    ob.empty_display_size = 0.0001 if k == EMITTER else size     # the emitter draws its own shape (draw handler)
    ob["b4d_type"] = k
    context.collection.objects.link(ob)
    tidy_name(ob)
    return ob


def make_group(context):
    from .primitives import tidy_name
    ob = bpy.data.objects.new(LABELS[GROUP], bpy.data.meshes.new(LABELS[GROUP]))
    ob["b4d_type"] = GROUP
    context.collection.objects.link(ob)
    tidy_name(ob)
    rebuild(ob, context.scene)
    return ob


def create(context, k):
    picked = context.view_layer.objects.active
    if k == GROUP:
        ob = make_group(context)
    else:
        ob = _new_empty(context, k)
        ob.location = context.scene.cursor.location
    if k in EMITTERS:
        g = next(iter(groups(context.scene)), None) or make_group(context)
        ob.b4d_pe_group = g
        if k == MESH_EMITTER and picked is not None and picked.type == "MESH" and kind(picked) is None and picked.select_get():
            ob.b4d_pe_object = picked                  # made with an object selected: emit from it
            ob.location = picked.matrix_world.translation
        if k == SPLINE_EMITTER and picked is not None and picked.type == "CURVE" and kind(picked) is None and picked.select_get():
            ob.b4d_pe_spline = picked
            ob.location = picked.matrix_world.translation
    elif k != GROUP:
        if k == "pt_surfaceflow":
            ob.b4d_pf_response = 100.0                 # Grip: held firmly on the surface
        if k == "pt_hitmarks" and picked is not None and picked.type == "MESH" and kind(picked) is None and picked.select_get():
            ob.b4d_hm_object = picked                  # made with a model selected: it takes the marks
        if k == "pt_surfaceflow" and picked is not None and picked.type in pn.SURFACE_TYPES and kind(picked) is None \
                and picked.select_get():
            ob.b4d_sf_object = picked                  # made with a model selected: they flow along it
        sel = context.view_layer.objects.active
        if sel is not None and kind(sel) in (GROUP,) + CONDITIONS and sel.select_get():   # made with a group or condition selected: under it
            from . import managers
            managers.place([ob], sel, scene=context.scene)
    sync(context.scene)
    return ob


# --- Attribute Manager pages -------------------------------------------------------------------------------------

def _seg(c, ob, prop, text):
    """A label and the property's choices as side-by-side buttons."""
    r = c.split(factor=0.4, align=True)
    lab = r.row(); lab.alignment = "RIGHT"; lab.label(text=text)
    b = r.row(align=True)
    b.use_property_split = False                         # (split would repeat the property's name before the buttons)
    b.prop(ob, prop, expand=True)


def _section(c, ob, key, text):
    """A heading that folds its rows away (kept per object)."""
    open_ = ob.get(f"_b4d_pt_open_{key}", True)
    r = c.row()
    op = r.operator("blenda4d.pt_fold", text=text, icon="DOWNARROW_HLT" if open_ else "RIGHTARROW", emboss=False)
    op.owner, op.key = ob.name, key
    return open_


class BLENDA4D_OT_pt_fold(bpy.types.Operator):
    """Show or hide this section's settings"""
    bl_idname = "blenda4d.pt_fold"
    bl_label = "Fold"
    owner: bpy.props.StringProperty()
    key: bpy.props.StringProperty()

    def execute(self, context):
        ob = bpy.data.objects.get(self.owner)
        if ob is not None:
            ob[f"_b4d_pt_open_{self.key}"] = not ob.get(f"_b4d_pt_open_{self.key}", True)
        return {"FINISHED"}


class BLENDA4D_OT_pt_create_group(bpy.types.Operator):
    """Make a new Particle Group and link this emitter to it"""
    bl_idname = "blenda4d.pt_create_group"
    bl_label = "Create Group"
    bl_options = {"REGISTER", "UNDO"}
    owner: bpy.props.StringProperty()

    def execute(self, context):
        e = bpy.data.objects.get(self.owner)
        if e is None:
            return {"CANCELLED"}
        e.b4d_pe_group = make_group(context)
        sync(context.scene)
        return {"FINISHED"}


class BLENDA4D_OT_pt_switch_new_group(bpy.types.Operator):
    """Make a new Particle Group and have this Switch Group move particles into it"""
    bl_idname = "blenda4d.pt_switch_new_group"
    bl_label = "Create Group"
    bl_options = {"REGISTER", "UNDO"}
    owner: bpy.props.StringProperty()

    def execute(self, context):
        s = bpy.data.objects.get(self.owner) or context.view_layer.objects.active
        if s is None or kind(s) != "pt_switchgroup":
            return {"CANCELLED"}
        s.b4d_sw_into = make_group(context)
        sync(context.scene)
        return {"FINISHED"}


def page_emission(col, ob):
    c = col.column()
    if kind(ob) == MESH_EMITTER:
        c.prop(ob, "b4d_pe_object")
        _seg(c, ob, "b4d_pe_source", "Emit From")
        if ob.b4d_pe_object is None:
            _wrapped(c, "Pick the object to emit from (or select it before making the Mesh Emitter)")
        elif ob.b4d_pe_source != "VOLUME":
            c.prop(ob, "b4d_pe_restrict", icon="FACESEL")
            c.prop(ob, "b4d_pe_map", icon="GROUP_VERTEX")
    elif kind(ob) == SPLINE_EMITTER:
        c.prop(ob, "b4d_pe_spline")
        _seg(c, ob, "b4d_pe_ssource", "Emit From")
        if ob.b4d_pe_ssource == "ALONG":
            _seg(c, ob, "b4d_pe_sdist", "Distribution")
            if ob.b4d_pe_sdist == "INTERVAL":
                c.prop(ob, "b4d_pe_sinterval")
        r = c.column(align=True); r.prop(ob, "b4d_pe_thick"); r.prop(ob, "b4d_pe_thick_var")
        if ob.b4d_pe_spline is None:
            _wrapped(c, "Pick the spline to emit from (or select it before making the Spline Emitter)")
    elif host(ob) is not None:
        c.label(text=f"Emits from {host(ob).name}", icon="OUTLINER_OB_MESH")
        _seg(c, ob, "b4d_pe_osource", "Emit From")
        if ob.b4d_pe_osource == "SURFACE":
            _seg(c, ob, "b4d_pe_density", "Density")
            if ob.b4d_pe_density == "TEXTURE":
                c.template_ID(ob, "b4d_pe_image", open="image.open")
            if ob.b4d_pe_density != "EVEN":
                if uv_name(host(ob)) is None:
                    _wrapped(c, "The object has no UVs: particles are spread evenly")
                elif host_image(ob, host(ob)) is None:
                    _wrapped(c, "No image texture on the object's material: particles are spread evenly"
                             if ob.b4d_pe_density == "MATERIAL" else "Pick an image: until then particles are spread evenly")
        c.prop(ob, "b4d_pe_restrict", icon="FACESEL")
        c.prop(ob, "b4d_pe_map", icon="GROUP_VERTEX")
    else:
        c.prop(ob, "b4d_pe_shape")
    if carried(ob):
        c.label(text="Particles show " + ", ".join(o.name for o in carried(ob)), icon="OUTLINER_OB_GROUP_INSTANCE")
    if kind(ob) in (MESH_EMITTER, SPLINE_EMITTER) or host(ob) is not None:
        pass
    elif ob.b4d_pe_shape in ("RECTANGLE", "CUBE"):
        s = c.column(align=True)
        for i, a in enumerate("XYZ"):
            if ob.b4d_pe_shape == "RECTANGLE" and a == "Z":
                continue
            s.prop(ob, "b4d_pe_size", index=i, text=f"Size . {a}")
    elif ob.b4d_pe_shape in ("CIRCLE", "SPHERE"):
        c.prop(ob, "b4d_pe_radius")
    c.separator()
    c.prop(ob, "b4d_pe_start")
    _seg(c, ob, "b4d_pe_mode", "Emission Mode")
    if ob.b4d_pe_mode == "CONSTANT":
        c.prop(ob, "b4d_pe_rate")
        _seg(c, ob, "b4d_pe_per", "")
        c.prop(ob, "b4d_pe_stop")
    else:
        c.prop(ob, "b4d_pe_count")
    if ob.b4d_pe_mode == "PULSE":
        c.prop(ob, "b4d_pe_interval")
    c.prop(ob, "b4d_pe_seed")


def page_properties(col, ob):
    c = col.column()
    if _section(c, ob, "group", "Group"):
        r = c.row(align=True)
        r.prop(ob, "b4d_pe_group")
        r.operator("blenda4d.pt_create_group", text="", icon="ADD").owner = ob.name
        if not ob.b4d_pe_group:
            c.label(text="Link a Particle Group: without one nothing is made", icon="INFO")
    if _section(c, ob, "life", "Lifetime"):
        r = c.column(align=True); r.prop(ob, "b4d_pe_life"); r.prop(ob, "b4d_pe_life_var", text="Lifetime Variance")
    if _section(c, ob, "vel", "Velocity"):
        r = c.column(align=True); r.prop(ob, "b4d_pe_speed"); r.prop(ob, "b4d_pe_speed_var", text="Speed Variance")
        if kind(ob) == MESH_EMITTER or host(ob) is not None:
            c.prop(ob, "b4d_pe_mdir")
            if ob.b4d_pe_mdir == "NORMAL":
                c.prop(ob, "b4d_pe_spread")
            elif ob.b4d_pe_mdir == "CUSTOM":
                r = c.column(align=True)
                for i, a in enumerate("XYZ"):
                    r.prop(ob, "b4d_pe_vector", index=i, text=f"Vector . {a}")
        elif kind(ob) == SPLINE_EMITTER:
            c.prop(ob, "b4d_pe_sdir")
            if ob.b4d_pe_sdir != "RANDOM":
                c.prop(ob, "b4d_pe_spread")
        else:
            c.prop(ob, "b4d_pe_direction")
            if ob.b4d_pe_direction == "CUSTOM":
                r = c.column(align=True)
                for i, a in enumerate("XYZ"):
                    r.prop(ob, "b4d_pe_vector", index=i, text=f"Vector . {a}")
                _seg(c, ob, "b4d_pe_vspace", "Space")
            if ob.b4d_pe_direction in ("AXIS", "CUSTOM"):
                c.prop(ob, "b4d_pe_spread")
        c.prop(ob, "b4d_pe_ff")
        if ob.b4d_pe_ff:
            c.prop(ob, "b4d_pe_fluid")
            c.prop(ob, "b4d_pe_ff_strength")
            if ob.b4d_pe_fluid is None:
                _wrapped(c, "Pick the fluid (or drag its Fluid Domain here) whose flow carries them")
    if _section(c, ob, "color", "Color"):
        _seg(c, ob, "b4d_pe_color_mode", "Sample Mode")
        if ob.b4d_pe_color_mode == "CONSTANT":
            c.prop(ob, "b4d_pe_color")
    if _section(c, ob, "radius", "Radius"):
        r = c.column(align=True); r.prop(ob, "b4d_pe_pradius"); r.prop(ob, "b4d_pe_pradius_var")


def page_render(col, ob):
    from . import particles_lookbook
    particles_lookbook.page(col.column(), ob)


def page_render_settings(c, ob):
    """The render settings themselves: Custom shows them, a look keeps them under Advanced."""
    c.prop(ob, "b4d_pg_render")
    r = ob.b4d_pg_render
    if r in ("SPRITES", "SHAPES", "STREAKS", "BLOBS"):
        _page_look(c, ob)
        return
    if ob.b4d_pg_render == "VOLUME":
        c.prop(ob, "b4d_pg_density"); c.prop(ob, "b4d_pg_vol_size"); c.prop(ob, "b4d_pg_vol_grow"); c.prop(ob, "b4d_pg_falloff")
        c.prop(ob, "b4d_pg_noise"); c.prop(ob, "b4d_pg_noise_scale"); c.prop(ob, "b4d_pg_voxel")
        c.prop(ob, "b4d_pg_vol_view")
    elif ob.b4d_pg_render != "SOLID":
        c.prop(ob, "b4d_pg_falloff"); c.prop(ob, "b4d_pg_opacity")
    if ob.b4d_pg_render == "GLOW":
        c.prop(ob, "b4d_pg_glow")
    _wrapped(c, "Each particle's colour is the Color attribute: any material can read it")


def _page_look(c, ob):
    r = ob.b4d_pg_render
    if r == "SPRITES":
        n = len([x for x in ob.b4d_pg_sprites if x.image is not None])
        row = c.row(align=True)
        op = row.operator("blenda4d.pt_sprites", text=f"Pictures: {n}" if n else "Pick Pictures...", icon="IMAGE_DATA")
        op.group = ob.name
        if n:
            op = row.operator("blenda4d.pt_sprites", text="", icon="X"); op.group, op.clear = ob.name, True
            names = ", ".join(x.image.name for x in ob.b4d_pg_sprites if x.image is not None)
            _wrapped(c, names if len(names) < 120 else names[:117] + "...", icon="BLANK1")
        else:
            _wrapped(c, "Pick one picture, or several (hold Shift or Cmd): with a clear background (PNG) they show "
                        "as cut-outs")
        if n > 1:
            _seg(c, ob, "b4d_pg_sprite_order", "Pictures")
            if ob.b4d_pg_sprite_order == "LOOP":
                c.prop(ob, "b4d_pg_sprite_fps")
        c.prop(ob, "b4d_pg_tint")
    if r == "SHAPES":
        c.prop(ob, "b4d_pg_shape")
    if r == "STREAKS":
        c.prop(ob, "b4d_pg_core"); c.prop(ob, "b4d_pg_glow_color"); c.prop(ob, "b4d_pg_glow")
        c.prop(ob, "b4d_pg_length")
    c.prop(ob, "b4d_pg_size")
    if r in ("SPRITES", "SHAPES"):
        c.prop(ob, "b4d_pg_turn"); c.prop(ob, "b4d_pg_spin")
    if r in ("SHAPES", "STREAKS"):
        c.prop(ob, "b4d_pg_falloff", text="Softness")
    if r == "BLOBS":
        c.prop(ob, "b4d_pg_voxel", text="Detail (cm)")
        c.prop(ob, "b4d_pg_clear")
    else:
        if r != "STREAKS":
            _seg(c, ob, "b4d_pg_shading", "Shading")
            if ob.b4d_pg_shading == "GLOW":
                c.prop(ob, "b4d_pg_glow")
        c.prop(ob, "b4d_pg_opacity")
    c.prop(ob, "b4d_pg_vol_view")


def page_group(col, ob):
    c = col.column()
    c.prop(ob, "b4d_pg_draw")
    if ob.b4d_pg_draw != "RADIUS":
        c.prop(ob, "b4d_pg_dot")
    c.prop(ob, "b4d_pg_draw_radius")
    n = count(ob)
    c.label(text=f"Particles now: {n:,}", icon="PARTICLE_POINT")
    emitters = [o.name for k, o in stages_of(ob, bpy.context.scene) if k in EMITTERS]
    if not emitters:
        c.label(text="No emitter is linked to this group", icon="INFO")
    _cache(c, ob)


def count(group):
    try:
        dg = bpy.context.evaluated_depsgraph_get()
        geo = group.evaluated_get(dg).evaluated_geometry()        # (kept while read: its point cloud goes with it)
        pc = geo.pointcloud
        return len(pc.points) if pc is not None else 0
    except Exception:
        return 0


def page_gravity(col, ob):
    col.column().prop(ob, "b4d_pf_accel")


def page_wind(col, ob):
    c = col.column(); c.prop(ob, "b4d_pf_wind"); c.prop(ob, "b4d_pf_response")


def page_rotation(col, ob):
    col.column().prop(ob, "b4d_pf_strength")


def page_attractor(col, ob):
    c = col.column(); c.prop(ob, "b4d_pf_strength"); c.prop(ob, "b4d_pf_limit")
    _wrapped(c, "A negative Strength pushes particles away")


def page_fieldforce(col, ob):
    col.column().prop(ob, "b4d_pf_strength")
    if not len(ob.b4d_field_list):
        _wrapped(col, "Add fields on the Fields tab: it pushes only where they reach")


def page_condition(col, ob):
    c = col.column()
    if kind(ob) == "pt_timecondition":
        _seg(c, ob, "b4d_pt_mode", "Mode")
        if ob.b4d_pt_mode == "PULSE":
            r = c.column(align=True); r.prop(ob, "b4d_pt_start"); r.prop(ob, "b4d_pt_duration"); r.prop(ob, "b4d_pt_gap")
            r = c.column(align=True); r.prop(ob, "b4d_pt_chance"); r.prop(ob, "b4d_pt_seed")
        else:
            r = c.column(align=True); r.prop(ob, "b4d_pt_from"); r.prop(ob, "b4d_pt_to")
    else:
        c.prop(ob, "b4d_pt_threshold")
        if not len(ob.b4d_field_list):
            _wrapped(c, "Add fields on the Fields tab: with none, every particle passes")
    c.prop(ob, "b4d_pt_invert")
    under = [o.name for o in ob.children if kind(o) is not None]
    _wrapped(c, ("Acts through: " + ", ".join(under)) if under else
             "Put forces and modifiers under it: they act only on the particles it passes", icon="OUTLINER")


def page_force_fields(col, ob):
    from . import moclone_fx_ui
    moclone_fx_ui.page_fields(col, ob)
    _wrapped(col, "Works only where its fields reach, as strongly as they say; with none, everywhere")


def page_friction(col, ob):
    col.column().prop(ob, "b4d_pf_friction")


def page_vortex(col, ob):
    c = col.column()
    c.prop(ob, "b4d_vx_speed"); c.prop(ob, "b4d_vx_core"); c.prop(ob, "b4d_vx_top"); c.prop(ob, "b4d_vx_height")
    c.prop(ob, "b4d_vx_inflow"); c.prop(ob, "b4d_vx_updraft"); c.prop(ob, "b4d_pf_response")


def page_flock(col, ob):
    c = col.column()
    c.prop(ob, "b4d_fl_speed"); c.prop(ob, "b4d_fl_space")
    c.prop(ob, "b4d_fl_separate"); c.prop(ob, "b4d_fl_align"); c.prop(ob, "b4d_fl_cohere")


def page_surfaceflow(col, ob):
    c = col.column()
    c.prop(ob, "b4d_sf_object")
    c.prop(ob, "b4d_sf_wrap")
    if ob.b4d_sf_wrap:
        c.prop(ob, "b4d_sf_square"); c.prop(ob, "b4d_sf_offset"); c.prop(ob, "b4d_sf_speed")
    else:
        c.prop(ob, "b4d_sf_catch"); c.prop(ob, "b4d_sf_offset"); c.prop(ob, "b4d_sf_speed")
        c.prop(ob, "b4d_sf_cling"); c.prop(ob, "b4d_sf_drip")
        c.prop(ob, "b4d_pf_response", text="Grip")
    if ob.b4d_sf_object is None:
        _wrapped(c, "Pick the object (or drag it here) whose surface the particles flow along")


def page_followspline(col, ob):
    c = col.column()
    c.prop(ob, "b4d_fs_spline")
    c.prop(ob, "b4d_fs_speed"); c.prop(ob, "b4d_fs_radius"); c.prop(ob, "b4d_pf_response", text="Steering")
    if ob.b4d_fs_spline is None:
        _wrapped(c, "Drag a spline into Spline")


def page_turbulence(col, ob):
    c = col.column()
    c.prop(ob, "b4d_pf_strength"); c.prop(ob, "b4d_pf_scale"); c.prop(ob, "b4d_pf_frequency")


def _wrapped(col, text, icon="INFO", width=44):
    import textwrap
    for i, line in enumerate(textwrap.wrap(text, width)):
        col.label(text=line, icon=icon if i == 0 else "BLANK1")


def _map_source(c, ob):
    c.prop(ob, "b4d_pm_mode", text="Source")
    if ob.b4d_pm_mode == "SPEED":
        c.prop(ob, "b4d_pm_max_speed")


def page_colormapper(col, ob):
    c = col.column()
    _map_source(c, ob)
    r = c.split(factor=0.4, align=True)
    lab = r.row(); lab.alignment = "RIGHT"; lab.label(text="Map Into")
    b = r.row(align=True); b.use_property_split = False
    b.prop(ob, "b4d_pm_into_color", toggle=True); b.prop(ob, "b4d_pm_into_lum", toggle=True)
    if ob.b4d_pm_into_lum:
        c.prop(ob, "b4d_pm_lum")
    c.prop(ob, "b4d_pm_strength")
    g = bpy.data.node_groups.get(ob.get("b4d_ramp", ""))
    node = g.nodes.get("Gradient") if g is not None else None
    if node is not None:
        c.label(text="Gradient")
        c.template_color_ramp(node, "color_ramp", expand=True)


UNITS = {"RADIUS": "%", "LUMINANCE": "", "OPACITY": "%", "SPEED": " cm/s"}


def page_datamapper(col, ob):
    c = col.column()
    _seg(c, ob, "b4d_pm_target", "Parameter")
    _map_source(c, ob)
    u = UNITS[ob.b4d_pm_target]
    c.prop(ob, "b4d_pm_lower", text=f"Lower{' (' + u.strip() + ')' if u else ''}")
    c.prop(ob, "b4d_pm_upper", text=f"Upper{' (' + u.strip() + ')' if u else ''}")
    c.prop(ob, "b4d_pm_strength")
    g = bpy.data.node_groups.get(ob.get("b4d_curve", ""))
    node = g.nodes.get("Curve") if g is not None else None
    if node is not None:
        c.label(text="Curve: " + ("birth to end of life" if ob.b4d_pm_mode == "AGE" else "still to Maximum Speed"))
        c.template_curve_mapping(node, "mapping")


def page_collide(col, ob):
    c = col.column()
    _seg(c, ob, "b4d_pc_mode", "Mode")
    if ob.b4d_pc_mode == "BOUNCE":
        c.prop(ob, "b4d_pc_bounce"); c.prop(ob, "b4d_pc_friction")
    _seg(c, ob, "b4d_pc_spawned", "Spawned")
    c.prop(ob, "b4d_pc_push")
    if ob.b4d_pc_push:
        c.prop(ob, "b4d_pc_mass")
    hits = pn.colliders(bpy.context.scene)
    c.separator()
    if hits:
        _wrapped(c, "Hits: " + ", ".join(o.name for o in hits), icon="MOD_PHYSICS")
        moved = [o.name for o in hits if pn.pushable(o)]
        if ob.b4d_pc_push:
            _wrapped(c, ("Pushes: " + ", ".join(moved)) if moved else
                     "Nothing to push: only objects with a Rigid Body tag move", icon="FORCE_WIND")
    else:
        _wrapped(c, "Nothing to hit yet: give an object a Collider Body tag (Simulation tags)")


def page_spawn(col, ob):
    c = col.column()
    c.prop(ob, "b4d_sp_style")
    _seg(c, ob, "b4d_sp_when", "When")
    if ob.b4d_sp_when == "TRAIL":
        c.prop(ob, "b4d_sp_rate")
    else:
        r = c.column(align=True); r.prop(ob, "b4d_sp_count"); r.prop(ob, "b4d_sp_count_var")
        c.prop(ob, "b4d_sp_chance")
    c.prop(ob, "b4d_sp_into")
    c.separator()
    _seg(c, ob, "b4d_sp_dir", "Direction")
    if ob.b4d_sp_dir != "ALL":
        c.prop(ob, "b4d_sp_spread")
    r = c.column(align=True); r.prop(ob, "b4d_sp_speed"); r.prop(ob, "b4d_sp_speed_var")
    c.prop(ob, "b4d_sp_inherit")
    r = c.column(align=True); r.prop(ob, "b4d_sp_size"); r.prop(ob, "b4d_sp_size_var")
    r = c.column(align=True); r.prop(ob, "b4d_sp_life"); r.prop(ob, "b4d_sp_life_var")
    _seg(c, ob, "b4d_sp_color_mode", "Color")
    if ob.b4d_sp_color_mode == "SET":
        c.prop(ob, "b4d_sp_color")
    if ob.b4d_sp_when == "HIT" and not any(k == "pt_collide" for g in groups(bpy.context.scene)
                                           for k, _o in stages_of(g, bpy.context.scene)):
        _wrapped(c, "Hits come from a Collide: add one to the group", icon="ERROR")
    _wrapped(c, "New particles never spawn again from this Spawn (they can from another)")


def page_hitmarks(col, ob):
    c = col.column()
    c.prop(ob, "b4d_hm_object")
    c.prop(ob, "b4d_hm_radius"); c.prop(ob, "b4d_hm_strength"); c.prop(ob, "b4d_hm_fade")
    c.separator()
    c.prop(ob, "b4d_hm_darken"); c.prop(ob, "b4d_hm_color")
    c.prop(ob, "b4d_hm_depth")
    if ob.b4d_hm_object is None:
        _wrapped(c, "Pick the Surface that takes the marks (or make Hit Marks with it selected)", icon="ERROR")
    _wrapped(c, "The marks are a vertex map, b4d_hit_map, on the surface: a finer mesh shows finer marks")


def page_kill(col, ob):
    c = col.column()
    c.prop(ob, "b4d_pk_area")
    if ob.b4d_pk_area == "SPHERE":
        c.prop(ob, "b4d_pk_radius")
    elif ob.b4d_pk_area == "BOX":
        s = c.column(align=True)
        for i, a in enumerate("XYZ"):
            s.prop(ob, "b4d_pk_size", index=i, text=f"Size . {a}")
    c.prop(ob, "b4d_pk_chance")


def page_switchgroup(col, ob):
    c = col.column()
    r = c.row(align=True)
    r.prop(ob, "b4d_sw_into")
    r.operator("blenda4d.pt_switch_new_group", text="", icon="ADD").owner = ob.name
    if ob.b4d_sw_into is None:
        r = c.row(); r.enabled = False; r.label(text="Link a Particle Group, or press + to make one", icon="INFO")
    _wrapped(c, "Under a Particle Group it moves only that group's particles; at the top it moves every group's "
                "(but not the one it moves them into)")


def page_math(col, ob):
    c = col.column()
    _seg(c, ob, "b4d_mt_op", "Operation")
    if ob.b4d_mt_op != "TURN":
        _seg(c, ob, "b4d_mt_part", "Property")
        _seg(c, ob, "b4d_mt_axis", "Component")
    c.prop(ob, "b4d_mt_value")
    _wrapped(c, "Works once per frame on the particles it reaches: under a Pulse Time Condition, on each pulse")


def page_spin(col, ob):
    c = col.column()
    r = c.column(align=True); r.prop(ob, "b4d_ps_time"); r.prop(ob, "b4d_ps_var")
    c.prop(ob, "b4d_ps_friction")
    _seg(c, ob, "b4d_ps_axis", "Axis")
    if ob.b4d_ps_axis == "CUSTOM":
        s = c.column(align=True)
        for i, a in enumerate("XYZ"):
            s.prop(ob, "b4d_ps_vector", index=i, text=f"Axis . {a}")
    _wrapped(c, "Turns each particle's rotation: clones and objects placed on the particles show it")


def _scope_hint(col, ob):
    owner = _owner_group(ob)
    _wrapped(col, f"Acts on {owner.name} only" if owner else "Acts on every Particle Group (put it under one to limit it)")
    conds = pn.conditions_above(ob) if kind(ob) not in CONDITIONS else []
    if conds:
        _wrapped(col, "Only on the particles " + " and ".join(c.name for c in reversed(conds)) + " lets through", icon="FILTER")


def _with_scope(page):
    def p(col, ob):
        page(col, ob)
        col.separator()
        _scope_hint(col, ob)
    return p


# --- viewport: the emitter's shape and its direction ---------------------------------------------------------------

def emitter_lines(ob):
    """Line pairs for the emitter's shape and an arrow along its emission axis, in Blender space (none for an emitter
    under an object: it emits from that object, not its own shape)."""
    if host(ob) is not None:
        return []
    m = ob.matrix_world
    cm = 0.01
    shape = ob.b4d_pe_shape
    out = []

    def ring(r, plane="XZ", n=48):
        pts = []
        for i in range(n + 1):
            a = 2 * math.pi * i / n
            c, s = math.cos(a) * r, math.sin(a) * r
            pts.append(m @ Vector({"XZ": (c, 0, s), "XY": (c, s, 0), "YZ": (0, c, s)}[plane]))
        return [(pts[i], pts[i + 1]) for i in range(n)]
    if shape == "RECTANGLE":
        hx, hz = ob.b4d_pe_size[0] * cm / 2, ob.b4d_pe_size[1] * cm / 2
        c = [Vector((-hx, 0, -hz)), Vector((hx, 0, -hz)), Vector((hx, 0, hz)), Vector((-hx, 0, hz))]
        out += [(m @ c[i], m @ c[(i + 1) % 4]) for i in range(4)]
        length = max(hx, hz)
    elif shape == "CUBE":
        hx, hy, hz = ob.b4d_pe_size[0] * cm / 2, ob.b4d_pe_size[2] * cm / 2, ob.b4d_pe_size[1] * cm / 2
        c = [Vector((x, y, z)) for x in (-hx, hx) for y in (-hy, hy) for z in (-hz, hz)]
        e = [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7)]
        out += [(m @ c[a], m @ c[b]) for a, b in e]
        length = max(hx, hz)
    elif shape in ("CIRCLE", "SPHERE"):
        r = ob.b4d_pe_radius * cm
        out += ring(r)
        if shape == "SPHERE":
            out += ring(r, "XY") + ring(r, "YZ")
        length = r
    else:
        length = 0.25
    length = max(length, 0.25)
    tip = Vector((0, length, 0))
    out += [(m @ Vector((0, 0, 0)), m @ tip), (m @ tip, m @ Vector((0.06, length - 0.12, 0))),
            (m @ tip, m @ Vector((-0.06, length - 0.12, 0)))]
    return out


def kill_lines(ob):
    """Line pairs for the Kill object's ball or box."""
    m, cm = ob.matrix_world, 0.01
    if ob.b4d_pk_area == "SPHERE":
        r, out = ob.b4d_pk_radius * cm, []
        for plane in ("XZ", "XY", "YZ"):
            pts = []
            for i in range(49):
                a = 2 * math.pi * i / 48
                c, s = math.cos(a) * r, math.sin(a) * r
                pts.append(m @ Vector({"XZ": (c, 0, s), "XY": (c, s, 0), "YZ": (0, c, s)}[plane]))
            out += [(pts[i], pts[i + 1]) for i in range(48)]
        return out
    if ob.b4d_pk_area == "BOX":
        hx, hy, hz = ob.b4d_pk_size[0] * cm / 2, ob.b4d_pk_size[2] * cm / 2, ob.b4d_pk_size[1] * cm / 2
        c = [Vector((x, y, z)) for x in (-hx, hx) for y in (-hy, hy) for z in (-hz, hz)]
        e = [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7)]
        return [(m @ c[a], m @ c[b]) for a, b in e]
    return []


def force_lines(ob):
    """Wind and Field Force: an arrow along their Z (shown); Rotation: a ring round its Y with a heading tick."""
    m, k = ob.matrix_world, kind(ob)
    if k in ("pt_wind", "pt_fieldforce"):
        L = 0.6
        tip = Vector((0, L, 0))
        out = [(m @ Vector((0, 0, 0)), m @ tip)]
        for s in (-1, 1):
            out += [(m @ tip, m @ Vector((0.08 * s, L - 0.15, 0))), (m @ tip, m @ Vector((0, L - 0.15, 0.08 * s)))]
        if k == "pt_wind":
            for z in (-0.12, 0.12):
                out.append((m @ Vector((0, 0.1, z)), m @ Vector((0, 0.45, z))))
        return out
    if k == "pt_rotation":
        r, out, pts = 0.4, [], []
        for i in range(41):
            a = 2 * math.pi * i / 40
            pts.append(m @ Vector((math.cos(a) * r, math.sin(a) * r, 0)))
        out += [(pts[i], pts[i + 1]) for i in range(40)]
        tip = m @ Vector((r, 0, 0))
        out += [(tip, m @ Vector((r - 0.07, -0.09, 0))), (tip, m @ Vector((r + 0.07, -0.09, 0))),
                (m @ Vector((0, 0, -0.3)), m @ Vector((0, 0, 0.3)))]
        return out
    return []


def _lines(o):
    from . import particles_gizmos                 # every particle object draws as its own picture, in 3D
    return particles_gizmos.lines(o)


from .particles_gizmos import DRAWN                # noqa: E402


def outlines(context):
    return [(o, _lines(o)) for o in context.view_layer.objects if kind(o) in DRAWN and o.visible_get()]


_handle = None
LINE = (0.95, 0.75, 0.3, 0.9)
LINE_SEL = (1.0, 0.6, 0.1, 1.0)


MARKS = (0, {})                                   # (update count, {group name: (key, batch)})
_updates = [0]


def _bump(*_):
    _updates[0] += 1


def mark_lines(group):
    """Ticks and Arrows for a group, as line ends and their colours (numpy, two rows a line): each particle a star of
    three crossing lines Draw Size across (Ticks), or a line from it along its flight, as long as it is fast (at Draw
    Size 0.5 about one frame's travel), with a four-barbed head (Arrows); in its own colour."""
    import numpy as np
    geo = group.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()
    pc = geo.pointcloud
    n = len(pc.points) if pc is not None else 0
    if not n:
        return np.zeros((0, 3), np.float32), np.zeros((0, 4), np.float32)
    pos = np.empty(n * 3, np.float32); pc.attributes["position"].data.foreach_get("vector", pos); pos = pos.reshape(n, 3)
    col = np.ones((n, 4), np.float32)
    if "Color" in pc.attributes:
        c = np.empty(n * 4, np.float32); pc.attributes["Color"].data.foreach_get("color", c); col = c.reshape(n, 4).copy()
    col[:, 3] = 1.0
    mw = np.array(group.matrix_world, np.float32)
    size = group.b4d_pg_dot * 0.01
    if group.b4d_pg_draw == "HANDLES":
        q = np.zeros((n, 4), np.float32); q[:, 0] = 1.0
        if "rotation" in pc.attributes:
            r = np.empty(n * 4, np.float32); pc.attributes["rotation"].data.foreach_get("value", r); q = r.reshape(n, 4)
        w, x, y, z = q[:, 0], q[:, 1], q[:, 2], q[:, 3]
        ax = np.stack([1 - 2 * (y * y + z * z), 2 * (x * y + w * z), 2 * (x * z - w * y)], 1)
        ay = np.stack([2 * (x * y - w * z), 1 - 2 * (x * x + z * z), 2 * (y * z + w * x)], 1)
        az = np.stack([2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y)], 1)
        h = size * 4.0
        ends = np.stack([pos, pos + ax * h, pos, pos + ay * h, pos, pos + az * h], 1)
        rgb = np.array([[0.95, 0.25, 0.25, 1], [0.95, 0.25, 0.25, 1], [0.3, 0.9, 0.3, 1], [0.3, 0.9, 0.3, 1],
                        [0.3, 0.5, 1.0, 1], [0.3, 0.5, 1.0, 1]], np.float32)
        ends = ends.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
        return np.ascontiguousarray(ends, np.float32), np.ascontiguousarray(np.tile(rgb, (n, 1)), np.float32)
    if group.b4d_pg_draw == "LINES":
        vel = np.zeros((n, 3), np.float32)
        if "velocity" in pc.attributes:
            v = np.empty(n * 3, np.float32); pc.attributes["velocity"].data.foreach_get("vector", v); vel = v.reshape(n, 3)
        tip = pos + vel * (group.b4d_pg_dot * 0.08)
        mid = (pos + tip) * 0.5
        ends = np.stack([pos, mid, mid, tip], 1).reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
        pale = col.copy(); pale[:, :3] = pale[:, :3] * 0.45 + 0.55 * pale[:, :3].mean(1, keepdims=True) * 0.8
        cols = np.stack([pale, pale, col, col], 1).reshape(-1, 4)
        return np.ascontiguousarray(ends, np.float32), np.ascontiguousarray(cols, np.float32)
    if group.b4d_pg_draw == "TICKS":
        h = size * 0.5
        offs = np.array([[-h, 0, 0], [h, 0, 0], [0, -h, 0], [0, h, 0], [0, 0, -h], [0, 0, h]], np.float32)
        ends = pos[:, None, :] + offs[None]
        per = 6
    else:
        vel = np.zeros((n, 3), np.float32)
        if "velocity" in pc.attributes:
            v = np.empty(n * 3, np.float32); pc.attributes["velocity"].data.foreach_get("vector", v); vel = v.reshape(n, 3)
        shaft = vel * (group.b4d_pg_dot * 0.08)
        length = np.linalg.norm(shaft, axis=1)[:, None]
        d = shaft / np.maximum(length, 1e-9)
        ref = np.where(np.abs(d[:, 2:3]) > 0.9, np.array([[1, 0, 0]], np.float32), np.array([[0, 0, 1]], np.float32))
        u = np.cross(d, ref); u /= np.maximum(np.linalg.norm(u, axis=1)[:, None], 1e-9)
        w = np.cross(d, u)
        tip = pos + shaft
        back = tip - d * (0.22 * length)
        side = 0.18 * length
        ends = np.stack([pos, tip, tip, back + u * side, tip, back - u * side, tip, back + w * side, tip, back - w * side], 1)
        per = 10
    ends = ends.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
    return np.ascontiguousarray(ends, np.float32), np.ascontiguousarray(np.repeat(col, per, 0), np.float32)


def _fingerprint(group):
    """Something that changes whenever the group's evaluated particles do (a driver or a deformer can change them with
    no update the handlers hear): how many, and where the first and last are."""
    try:
        geo = group.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()
        pc = geo.pointcloud                              # (kept while read: its point cloud goes with it)
        n = len(pc.points) if pc is not None else 0
        if not n:
            return 0
        d = pc.attributes["position"].data
        return (n, tuple(d[0].vector), tuple(d[n - 1].vector), tuple(d[n // 2].vector))
    except Exception:
        return None


_BALL = None


def _ball():
    """A small round ball (an icosahedron split once): its corners, normals and triangles, made once."""
    global _BALL
    if _BALL is None:
        import numpy as np
        t = (1 + 5 ** 0.5) / 2
        v = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
             (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
        f = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
             (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
             (8, 6, 7), (9, 8, 1)]
        v = [np.array(p, np.float64) / np.linalg.norm(p) for p in v]
        mid, tris = {}, []

        def m(a, b):
            k = (min(a, b), max(a, b))
            if k not in mid:
                p = v[a] + v[b]; v.append(p / np.linalg.norm(p)); mid[k] = len(v) - 1
            return mid[k]
        for a, b, c in f:
            ab, bc, ca = m(a, b), m(b, c), m(c, a)
            tris += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        nv = np.array(v, np.float32)
        _BALL = (nv, np.array(tris, np.int32).reshape(-1))
    return _BALL


def dot_balls(group):
    """Dots and Draw Radius in Solid view, in each particle's own colour: a ball per particle at the size the viewport
    draws it (its radius), shaded lighter on top, as triangle corners and their colours (numpy). Blender's Solid view
    colours a point cloud by its material only, so without these every particle shows grey."""
    import numpy as np
    geo = group.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()
    pc = geo.pointcloud
    n = len(pc.points) if pc is not None else 0
    if not n or "Color" not in pc.attributes or "radius" not in pc.attributes:
        return np.zeros((0, 3), np.float32), np.zeros((0, 4), np.float32)
    pos = np.empty(n * 3, np.float32); pc.attributes["position"].data.foreach_get("vector", pos); pos = pos.reshape(n, 3)
    rad = np.empty(n, np.float32); pc.attributes["radius"].data.foreach_get("value", rad)
    c = np.empty(n * 4, np.float32); pc.attributes["Color"].data.foreach_get("color", c); col = c.reshape(n, 4)
    keep = rad > 0.0
    pos, rad, col = pos[keep], rad[keep], col[keep]
    if not len(pos):
        return np.zeros((0, 3), np.float32), np.zeros((0, 4), np.float32)
    nv, tri = _ball()
    corner = nv[tri]                                           # (k, 3) unit corners, three a triangle
    mw = np.array(group.matrix_world, np.float32)
    scale = float(np.cbrt(abs(np.linalg.det(mw[:3, :3])))) or 1.0
    centre = pos @ mw[:3, :3].T + mw[:3, 3]
    ends = centre[:, None, :] + corner[None] * (rad * scale * 1.01)[:, None, None]
    light = 0.55 + 0.45 * np.clip(corner @ np.array([0.3, -0.35, 0.89], np.float32), 0.0, 1.0)
    shade = col[:, None, :3] ** (1 / 2.2) * light[None, :, None]   # (the colour as seen: the overlay draws unmanaged)
    cols = np.concatenate([shade, np.ones(shade.shape[:2] + (1,), np.float32)], 2)
    return (np.ascontiguousarray(ends.reshape(-1, 3), np.float32),
            np.ascontiguousarray(np.clip(cols, 0.0, 1.0).reshape(-1, 4), np.float32))


BALLS = (0, {})


def _draw_balls(ctx):
    sd = getattr(ctx, "space_data", None)
    if sd is None or sd.type != "VIEW_3D" or sd.shading.type != "SOLID":
        return
    groups = [o for o in ctx.view_layer.objects if kind(o) == GROUP and o.b4d_pg_draw in ("DOTS", "RADIUS")
              and o.visible_get()]
    if not groups:
        return
    global BALLS
    if BALLS[0] != _updates[0]:
        BALLS = (_updates[0], {})
    sh = gpu.shader.from_builtin("SMOOTH_COLOR")
    gpu.state.depth_test_set("LESS_EQUAL")
    gpu.state.face_culling_set("BACK")
    for g in groups:
        key = (ctx.scene.frame_current, g.b4d_pg_draw, g.b4d_pg_dot, _fingerprint(g))
        hit = BALLS[1].get(g.name)
        if hit is None or hit[0] != key:
            try:
                pos, col = dot_balls(g)
            except Exception:
                continue
            hit = (key, batch_for_shader(sh, "TRIS", {"pos": pos, "color": col}) if len(pos) else None)
            BALLS[1][g.name] = hit
        if hit[1] is not None:
            hit[1].draw(sh)
    gpu.state.face_culling_set("NONE")
    gpu.state.depth_test_set("NONE")


CIRCLES = {}


def radius_circles(group, right, up):
    """Draw Radius: a circle of each particle's radius around it, facing the view (line ends and colours)."""
    import numpy as np
    geo = group.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()
    pc = geo.pointcloud                                  # (kept while read: its point cloud goes with it)
    n = len(pc.points) if pc is not None else 0
    name = "b4d_radius" if pc is not None and "b4d_radius" in pc.attributes else "radius"
    if not n or name not in pc.attributes:
        return np.zeros((0, 3), np.float32), np.zeros((0, 4), np.float32)
    pos = np.empty(n * 3, np.float32); pc.attributes["position"].data.foreach_get("vector", pos); pos = pos.reshape(n, 3)
    rad = np.empty(n, np.float32); pc.attributes[name].data.foreach_get("value", rad)
    col = np.ones((n, 4), np.float32)
    if "Color" in pc.attributes:
        c = np.empty(n * 4, np.float32); pc.attributes["Color"].data.foreach_get("color", c); col = c.reshape(n, 4).copy()
    col[:, :3] = np.clip(col[:, :3], 0.0, 1.0) ** (1 / 2.2); col[:, 3] = 1.0
    mw = np.array(group.matrix_world, np.float32)
    scale = float(np.cbrt(abs(np.linalg.det(mw[:3, :3])))) or 1.0
    centre = pos @ mw[:3, :3].T + mw[:3, 3]
    seg = 16
    a = np.linspace(0, 2 * np.pi, seg + 1, dtype=np.float32)
    ring = np.cos(a)[:, None] * np.array(right, np.float32)[None] + np.sin(a)[:, None] * np.array(up, np.float32)[None]
    idx = np.repeat(np.arange(seg), 2); idx[1::2] += 1                       # each segment's two ends
    ends = centre[:, None, :] + ring[idx][None] * (rad * scale * 1.12)[:, None, None]   # (just outside the ball)
    return (np.ascontiguousarray(ends.reshape(-1, 3), np.float32),
            np.ascontiguousarray(np.repeat(col, seg * 2, 0), np.float32))


def _draw_circles(ctx):
    rv = getattr(ctx, "region_data", None)
    if rv is None:
        return
    groups = [o for o in ctx.view_layer.objects if kind(o) == GROUP and o.b4d_pg_draw_radius and o.visible_get()]
    if not groups:
        return
    inv = rv.view_matrix.inverted()
    right, up = tuple(inv.col[0][:3]), tuple(inv.col[1][:3])
    sh = gpu.shader.from_builtin("FLAT_COLOR")
    gpu.state.depth_test_set("LESS_EQUAL")
    for g in groups:
        key = (ctx.scene.frame_current, _fingerprint(g), tuple(round(c, 4) for c in right + up))
        hit = CIRCLES.get((g.name, id(rv)))
        if hit is None or hit[0] != key:
            try:
                pos, col = radius_circles(g, right, up)
            except Exception:
                continue
            hit = (key, batch_for_shader(sh, "LINES", {"pos": pos, "color": col}) if len(pos) else None)
            CIRCLES[(g.name, id(rv))] = hit
        if hit[1] is not None:
            hit[1].draw(sh)
    gpu.state.depth_test_set("NONE")


def _draw_marks(ctx):
    groups = [o for o in ctx.view_layer.objects if kind(o) == GROUP and o.b4d_pg_draw in ("TICKS", "ARROWS", "LINES", "HANDLES")
              and o.visible_get()]
    if not groups:
        return
    global MARKS
    if MARKS[0] != _updates[0]:
        MARKS = (_updates[0], {})
    sh = gpu.shader.from_builtin("FLAT_COLOR")
    gpu.state.blend_set("ALPHA")
    gpu.state.depth_test_set("LESS_EQUAL")
    for g in groups:
        key = (ctx.scene.frame_current, g.b4d_pg_draw, g.b4d_pg_dot, _fingerprint(g))
        hit = MARKS[1].get(g.name)
        if hit is None or hit[0] != key:
            try:
                pos, col = mark_lines(g)
            except Exception:
                continue
            hit = (key, batch_for_shader(sh, "LINES", {"pos": pos, "color": col}) if len(pos) else None)
            MARKS[1][g.name] = hit
        if hit[1] is not None:
            hit[1].draw(sh)
    gpu.state.depth_test_set("NONE")
    gpu.state.blend_set("NONE")


def _draw():
    ctx = bpy.context
    try:
        _draw_marks(ctx)
    except Exception:
        pass
    try:
        _draw_balls(ctx)
    except Exception:
        pass
    try:
        _draw_circles(ctx)
    except Exception:
        pass
    try:
        objs = [o for o in ctx.view_layer.objects if kind(o) in DRAWN and o.visible_get()]
    except Exception:
        return
    if not objs:
        return
    from . import particles_gizmos
    particles_gizmos.draw(ctx, objs)


# --- registration ------------------------------------------------------------------------------------------------

class BLENDA4D_OT_pt_bake(bpy.types.Operator):
    """Save the group's simulation for every frame of the scene to disk, next to the scene file: it then plays from
    there, and renders (the Render Queue too) read it instead of working it out again"""
    bl_idname = "blenda4d.pt_bake"
    bl_label = "Bake"
    bl_options = {"REGISTER", "UNDO"}
    group: bpy.props.StringProperty()
    clear: bpy.props.BoolProperty(default=False)

    @classmethod
    def description(cls, context, props):
        return ("Throw the saved simulation away: it is worked out live again, with any changes" if props.clear
                else cls.__doc__)

    def execute(self, context):
        g = bpy.data.objects.get(self.group)
        mod = g.modifiers.get(MOD) if g is not None else None
        if mod is None:
            return {"CANCELLED"}
        # (in the window the bake runs as a job on its own thread; with pushed bodies that job crashed Blender, so it
        # runs here, as the Rigid Body World's bake does)
        how = "EXEC_DEFAULT" if bpy.app.background or g.get("b4d_push_bodies") else "INVOKE_DEFAULT"
        with context.temp_override(selected_objects=[g], selected_editable_objects=[g], active_object=g, object=g):
            if self.clear:
                bpy.ops.object.simulation_nodes_cache_delete(selected=True)
                _bodies_bake(context.scene, g, False)
                g["b4d_baked"] = False
                g["b4d_pt_sig"] = []
                sync(context.scene)
                return {"FINISHED"}
            if not bpy.data.is_saved:
                self.report({"WARNING"}, "Save the scene first: the bake is written next to it")
                return {"CANCELLED"}
            sync(context.scene)                         # (its nodes as they are now, before they are frozen)
            stem = bpy.path.display_name_from_filepath(bpy.data.filepath)
            mod.bake_target = "DISK"
            mod.bake_directory = f"//{stem}_cache/{bpy.path.clean_name(g.name)}/"
            g["b4d_baked"] = True
            g["b4d_baked_range"] = (context.scene.frame_start, context.scene.frame_end)
            g["b4d_baked_var"] = _variation_name(context.scene)
            _bodies_bake(context.scene, g, True)        # (first: it plays the particles live, frame by frame)
            bpy.ops.object.simulation_nodes_cache_bake(how, selected=True)
        return {"FINISHED"}


def _bodies_bake(scene, group, on):
    """Bodies the particles push move by a push Blenda works out as the scene plays, which plain Blender cannot do:
    baking the particles also bakes the Rigid Body World, so the file plays the same without Blenda. Clearing frees it."""
    rbw = scene.rigidbody_world
    if rbw is None or not group.get("b4d_push_bodies") or rbw.point_cache is None:
        return
    pc = rbw.point_cache
    with bpy.context.temp_override(scene=scene, point_cache=pc):
        if pc.is_baked:
            bpy.ops.ptcache.free_bake()
        if on:
            pc.frame_start, pc.frame_end = scene.frame_start, scene.frame_end
            frame = scene.frame_current
            scene.frame_set(scene.frame_start)
            bpy.ops.ptcache.bake(bake=True)
            scene.frame_set(frame)


def draw_sim_tab(layout, context):
    """The Particles tab of the project's Simulation settings (beside Scene and Simulation, as in C4D 2027; the tab
    row is Dynamics' page_project). Gravity is on the Scene tab: one setting for particles and bodies."""
    sc = context.scene
    c = layout.column()
    c.prop(sc, "b4d_sim_substeps")
    _wrapped(c, "These apply to every Particle Group in the scene")


def page_project(layout, context):
    """The Attribute Manager with nothing selected: the project's settings. Once the Simulation settings have a
    Particles tab (Dynamics draws it, with draw_sim_tab) this draws nothing, so the page has one Simulation heading."""
    sc = context.scene
    if not hasattr(sc, "b4d_sim_substeps"):
        return False
    try:
        from . import dynamics
        if any(t[0] == "PARTICLES" for t in getattr(dynamics, "SIM_TABS", ())):
            return False
    except ImportError:
        pass
    layout.label(text="Project", icon="SCENE_DATA")
    c = layout.column()
    c.label(text="Simulation")
    if hasattr(sc, "b4d_dyn_gravity"):               # the one project Gravity, shared with Dynamics
        c.prop(sc, "b4d_dyn_gravity", text="Gravity (m/s\u00b2)")
    draw_sim_tab(c, context)
    return True


def _variation_name(scene):
    """The active variation's name, or "" when the scene shows Default (or has no variations)."""
    try:
        from . import variations as V
        if len(V.items(scene)) > 1 and scene.b4d_var_active != V.DEFAULT:
            return V.active(scene).name
    except Exception:
        pass
    return ""


def _cache(c, ob):
    c.separator()
    c.label(text="Cache")
    if ob.get("b4d_baked"):
        a, b = ob.get("b4d_baked_range", (0, 0))
        c.label(text=f"Baked, frames {a} to {b}", icon="CHECKMARK")
        _wrapped(c, "It plays from the saved frames: changes show once the cache is cleared")
        made, now = ob.get("b4d_baked_var", ""), _variation_name(bpy.context.scene)
        if made != now:
            _wrapped(c, f"Baked in the variation {made or 'Default'}: {now or 'Default'} plays those same frames "
                        "until the cache is cleared", icon="ERROR")
        op = c.operator("blenda4d.pt_bake", text="Clear Cache", icon="TRASH"); op.group, op.clear = ob.name, True
    else:
        op = c.operator("blenda4d.pt_bake", text="Bake", icon="FILE_TICK"); op.group, op.clear = ob.name, False
        _wrapped(c, "Saves every frame to disk next to the scene, so renders read it instead of working it out again")


class BLENDA4D_OT_pt_sprites(bpy.types.Operator):
    """Pick the pictures the particles show: one, or several (each particle picks one at random, or plays them in turn
    over its life). The group renders as Sprites"""
    bl_idname = "blenda4d.pt_sprites"
    bl_label = "Pick Pictures"
    bl_options = {"REGISTER", "UNDO"}
    group: bpy.props.StringProperty(options={"SKIP_SAVE"})
    directory: bpy.props.StringProperty(subtype="DIR_PATH", options={"SKIP_SAVE"})
    files: bpy.props.CollectionProperty(type=bpy.types.OperatorFileListElement, options={"SKIP_SAVE"})
    filter_image: bpy.props.BoolProperty(default=True, options={"HIDDEN", "SKIP_SAVE"})
    filter_folder: bpy.props.BoolProperty(default=True, options={"HIDDEN", "SKIP_SAVE"})
    clear: bpy.props.BoolProperty(default=False, options={"SKIP_SAVE"})

    def _group(self, context):
        g = bpy.data.objects.get(self.group) if self.group else context.object
        return g if g is not None and kind(g) == GROUP else None

    def invoke(self, context, event):
        if self.clear:
            return self.execute(context)
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        g = self._group(context)
        if g is None:
            self.report({"WARNING"}, "Select a Particle Group")
            return {"CANCELLED"}
        if self.clear:
            g.b4d_pg_sprites.clear()
            from . import particles_looks as looks
            looks.build_atlas(g)
        else:
            import os
            names = sorted(f.name for f in self.files if f.name)
            paths = [os.path.join(self.directory, n) for n in names]
            if not paths:
                return {"CANCELLED"}
            set_sprites(g, paths)
        _rebuild(g, context)
        pn.material(g)
        return {"FINISHED"}


def set_sprites(group, paths):
    """Show these picture files on the group's particles (in this order) and render it as Sprites."""
    from . import particles_looks as looks
    group.b4d_pg_sprites.clear()
    for p in paths[:looks.MAX_SPRITES]:
        try:
            img = bpy.data.images.load(p, check_existing=True)
        except RuntimeError:
            continue
        group.b4d_pg_sprites.add().image = img
    looks.build_atlas(group)
    if group.b4d_pg_render != "SPRITES":
        group.b4d_pg_render = "SPRITES"
    group["b4d_pt_sig"] = []
    pn.material(group)


classes = (BLENDA4D_PG_pt_sprite, BLENDA4D_OT_pt_fold, BLENDA4D_OT_pt_create_group, BLENDA4D_OT_pt_switch_new_group, BLENDA4D_OT_pt_bake,
           BLENDA4D_OT_pt_sprites)


def _force(page):
    return ([("FORCE", "Force"), ("FIELDS", "Fields")], {"FORCE": _with_scope(page), "FIELDS": page_force_fields})


# Blenda's own notes on particle objects, which Variations never keep (rebuild signatures end in _sig already)
BOOKKEEPING = {"b4d_pt_carried", "b4d_push_body", "b4d_push_bodies", "b4d_baked", "b4d_baked_range", "b4d_baked_var",
               "b4d_ramp", "b4d_curve"}


def set_rendered_view(sc, on):
    """Show (or not) the render looks in the viewport; the drivers that read it are run again at once."""
    sc.b4d_rendered_view = on
    sc.update_tag()
    for g in groups(sc):
        mod = g.modifiers.get(MOD)
        if mod is not None and mod.node_group is not None:
            mod.node_group.update_tag()
        g.update_tag()


def _watch_shading():
    """Whether any 3D view shows the render (Rendered shading): smoke, sprites, streaks and the other render looks are
    built there too, as in a final render; Solid views keep the fast dots."""
    try:
        wm = bpy.context.window_manager
        on = any(sp.type == "VIEW_3D" and sp.shading.type == "RENDERED"
                 for w in wm.windows for a in w.screen.areas if a.type == "VIEW_3D" for sp in a.spaces)
        for sc in bpy.data.scenes:
            if sc.b4d_rendered_view != on and groups(sc):
                set_rendered_view(sc, on)
    except (AttributeError, ReferenceError):
        pass
    return 0.4


@bpy.app.handlers.persistent
def _carry_gravity(*_args):
    """A file saved with the particles' own project Gravity (cm/s per second, Dec 3 builds) opens the same: it moves
    to the one project Gravity (m/s per second), unless that is already set."""
    for sc in bpy.data.scenes:
        old = sc.get("b4d_sim_gravity", 0.0)
        if old and hasattr(sc, "b4d_dyn_gravity"):
            if not sc.b4d_dyn_gravity:
                sc.b4d_dyn_gravity = old / 100.0
            sc["b4d_sim_gravity"] = 0.0


def register():
    global _handle
    for c in classes:
        bpy.utils.register_class(c)
    _props()
    from . import particles_lookbook
    particles_lookbook.register()
    try:
        from . import variations as V
        V.BOOKKEEPING.update(BOOKKEEPING)
    except ImportError:
        pass
    pages = {"pt_emitter": ([("EMISSION", "Emission"), ("PROPERTIES", "Properties")],
                            {"EMISSION": page_emission, "PROPERTIES": page_properties}),
             "pt_meshemitter": ([("EMISSION", "Emission"), ("PROPERTIES", "Properties")],
                                {"EMISSION": page_emission, "PROPERTIES": page_properties}),
             "pt_splineemitter": ([("EMISSION", "Emission"), ("PROPERTIES", "Properties")],
                                  {"EMISSION": page_emission, "PROPERTIES": page_properties}),
             "pt_timecondition": ([("CONDITION", "Condition")], {"CONDITION": _with_scope(page_condition)}),
             "pt_fieldcondition": ([("CONDITION", "Condition"), ("FIELDS", "Fields")],
                                   {"CONDITION": _with_scope(page_condition), "FIELDS": page_force_fields}),
             "pt_kill": ([("KILL", "Kill")], {"KILL": _with_scope(page_kill)}),
             "pt_spin": ([("SPIN", "Spin")], {"SPIN": _with_scope(page_spin)}),
             "pt_math": ([("MATH", "Math")], {"MATH": _with_scope(page_math)}),
             "pt_switchgroup": ([("SWITCH", "Switch Group")], {"SWITCH": _with_scope(page_switchgroup)}),
             "pt_collide": ([("COLLIDE", "Collide")], {"COLLIDE": _with_scope(page_collide)}),
             "pt_spawn": ([("SPAWN", "Spawn")], {"SPAWN": _with_scope(page_spawn)}),
             "pt_hitmarks": ([("MARKS", "Hit Marks")], {"MARKS": _with_scope(page_hitmarks)}),
             "pt_group": ([("GROUP", "Group"), ("RENDER", "Render")], {"GROUP": page_group, "RENDER": page_render}),
             "pt_gravity": _force(page_gravity), "pt_wind": _force(page_wind), "pt_turbulence": _force(page_turbulence),
             "pt_rotation": _force(page_rotation), "pt_attractor": _force(page_attractor),
             "pt_fieldforce": _force(page_fieldforce), "pt_friction": _force(page_friction),
             "pt_flock": _force(page_flock), "pt_followspline": _force(page_followspline), "pt_surfaceflow": _force(page_surfaceflow), "pt_vortex": _force(page_vortex),
             "pt_colormapper": ([("MAPPER", "Mapper")], {"MAPPER": _with_scope(page_colormapper)}),
             "pt_datamapper": ([("MAPPER", "Mapper")], {"MAPPER": _with_scope(page_datamapper)})}
    from . import bars
    if "particles" in bars.GROUPS:
        bars.GROUPS["particles"][:] = []
    for k in ORDER:
        tabs, pg = pages[k]
        kinds.add(k, LABELS[k], ICONS[k], create=(lambda k: lambda context: create(context, k))(k), tabs=tabs, pages=pg,
                  titles={t: LABELS[k] if i == 0 else n for i, (t, n) in enumerate(tabs)}, describe=TIPS[k])
        kinds.menu_item("Simulate", LABELS[k], k)
        kinds.create_button("particles", LABELS[k], k)
    if _on_update not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_update)
    if _bump not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_bump)
    if _push_bodies not in bpy.app.handlers.frame_change_pre:
        bpy.app.handlers.frame_change_pre.append(_push_bodies)
    if _follow_marks not in bpy.app.handlers.frame_change_pre:
        bpy.app.handlers.frame_change_pre.append(_follow_marks)
    if _carry_gravity not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_carry_gravity)
    if _handle is None:
        _handle = bpy.types.SpaceView3D.draw_handler_add(_draw, (), "WINDOW", "POST_VIEW")
    if not bpy.app.background and not bpy.app.timers.is_registered(_watch_shading):
        bpy.app.timers.register(_watch_shading, first_interval=1.0, persistent=True)
    from . import handles
    handles.outlines(outlines)
    from . import plain_blender                         # saved scenes play the same in plain Blender (the kit's drivers)
    plain_blender.register()


@bpy.app.handlers.persistent
def _follow_marks(scene, *_a):
    from . import particles_marks
    particles_marks.follow(scene)


def unregister():
    global _handle
    if bpy.app.timers.is_registered(_watch_shading):
        bpy.app.timers.unregister(_watch_shading)
    if _on_update in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_update)
    if _bump in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_bump)
    if _push_bodies in bpy.app.handlers.frame_change_pre:
        bpy.app.handlers.frame_change_pre.remove(_push_bodies)
    if _follow_marks in bpy.app.handlers.frame_change_pre:
        bpy.app.handlers.frame_change_pre.remove(_follow_marks)
    if _carry_gravity in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_carry_gravity)
    from . import plain_blender
    plain_blender.unregister()
    if _handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handle, "WINDOW")
        _handle = None
    from . import handles
    if outlines in handles.OUTLINES:
        handles.OUTLINES.remove(outlines)
    from . import particles_lookbook
    particles_lookbook.unregister()
    for n in PROPS:
        if hasattr(bpy.types.Object, n):
            delattr(bpy.types.Object, n)
    for n in SCENE_PROPS:
        if hasattr(bpy.types.Scene, n):
            delattr(bpy.types.Scene, n)
    for c in reversed(classes):
        if getattr(c, "is_registered", False):
            bpy.utils.unregister_class(c)

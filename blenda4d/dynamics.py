# SPDX-License-Identifier: GPL-3.0-or-later
"""Simulation: the Rigid Body, Soft Body, Cloth, Balloon and Collider tags, and the project's Simulation settings.

The tags follow the current simulation system, tab for tab and row for row:
- Rigid Body: Basic, Dynamics, Collider, Mass, Forces, Cache.
- Soft Body, Cloth and Balloon are one tag in three starting states (Soft Body turns its inner poles on, Balloon its
  pressure); its tabs are Basic, Surface, Soft Body, Forces, Mix Animation, Plastic Deformation, Balloon, Cache.
- Collider: Basic, Tag.
The project's Simulation settings (the Project page with nothing selected) have the Scene and Simulation tabs.

Blender does the simulating; a tag only sets Blender's own physics up from its rows, so a saved file plays the same
with the add-on off:
- a Rigid Body or Collider is a body in the scene's Rigid Body World (a Collider is a passive one that follows its own
  animation), and gets a hidden stand-in with a Collision modifier so cloth and particles meet it;
- a Soft Body, Cloth or Balloon is a Cloth modifier named "Soft Body" (inner springs are the poles, pressure is the
  balloon, a pin group is Mix Animation);
- a starting speed is a push from a hidden Wind field of the body's own, keyed on for the one frame the body starts.

A row Blender's physics cannot do is still on its page, in its place, greyed out, and says so in its tooltip.
The tag's settings live on the object (b4d_body); sync() writes them into Blender whenever one changes."""
import math
import random

import bpy
from mathutils import Matrix, Vector

KEYS = ("RIGID", "SOFT", "CLOTH", "BALLOON", "COLLIDER")
CLOTHS = ("SOFT", "CLOTH", "BALLOON")             # one tag, three starting states
SOFT_MOD = "Soft Body"
HIT_MOD = "Dynamics Collision"
PIN = "b4d pin"
KICK = "Blenda Kick"
NO_LAYER = 18                                     # a collision layer only switched-off bodies are in
NA = " Blender's physics can't do this yet, so it has no effect"
_busy = [False]


# --- the rows --------------------------------------------------------------------------------------------------------
def _changed(self, context):
    ob = self.id_data
    if isinstance(ob, bpy.types.Object) and not _busy[0]:
        if is_cloner(ob):                         # a Cloner's tag: every clone body takes the new settings
            from . import moclone_dyn
            moclone_dyn.refresh(ob)
        else:
            sync(ob, context.scene)
        _keep_page(context, ob)


def is_cloner(ob):
    """A Cloner with a Rigid Body or Collider tag: each clone is a body, set up from the Cloner's tag."""
    return ob is not None and ob.get("b4d_type") == "cloner" and ob.get("b4d_dyn") in ("ACTIVE", "PASSIVE")


def _vgroups(self, context, edit_text):
    ob = self.id_data
    return [g.name for g in getattr(ob, "vertex_groups", ()) if not g.name.startswith("b4d ")]


TRIGGER = [("IMMEDIATELY", "Immediately", "Moves from the first frame"),
           ("COLLISION", "On Collision", "Waits where it is until something hits it (starts asleep in Blender)"),
           ("PEAK", "At Maximum Speed", "Follows its own animation until that is fastest, then carries on with that "
                                        "speed under the simulation")]
SHAPES = [("AUTO", "Auto", "Picks a shape that fits: a tight wrap round it (Convex Hull in Blender)"),
          ("BOX", "Box", "Its bounding box: the fastest"),
          ("SPHERE", "Sphere", "A ball round it"),
          ("HULL", "Convex Hulls", "A tight wrap with no hollows (one hull in Blender)"),
          ("MESH", "Triangle Mesh", "Its exact surface: slowest, for bowls and hollow things")]
COLLIDER_SHAPES = SHAPES[1:]
BLENDER_SHAPE = {"AUTO": "CONVEX_HULL", "BOX": "BOX", "SPHERE": "SPHERE", "HULL": "CONVEX_HULL", "MESH": "MESH"}
SIDES = [("FRONT", "Front", "Only the side its normals point to is solid"),
         ("BACK", "Back", "Only the side away from its normals is solid"),
         ("BOTH", "Both", "Both sides are solid")]
MASS_USE = [("DENSITY", "Custom Density", "Its volume times its Density"),
            ("MASS", "Custom Mass", "A mass of its own, whatever its size")]
IN_EX = [("INCLUDE", "Include", "Only the forces in the list push it"),
         ("EXCLUDE", "Exclude", "Every force but the ones in the list pushes it")]
CACHE_LOC = [("INTERNAL", "Internal", "Kept in the scene file"),
             ("EXTERNAL", "External", "Kept in files of their own next to the scene (Disk Cache in Blender)")]
PLAY = [("PLAY", "Play", ""), ("LOOP", "Loop", ""), ("PINGPONG", "Ping-Pong", "")]
DIAGONALS = [("NONE", "None", "No springs across its quads"),
             ("SINGLE", "Single", "One spring across each quad (Shear springs in Blender)"),
             ("DOUBLE", "Double", "Both diagonals: holds its shape more firmly")]
POLE_DRAW = [("SELECTED", "When Selected", ""), ("ALWAYS", "Always", ""), ("OFF", "Off", "")]
TEAR_DIR = [("STRETCH", "Stretch", ""), ("COMPRESS", "Compress", ""), ("BOTH", "Both", "")]
OPEN_GEO = [("OFF", "Off", "Open surfaces stay as thin as they are"),
            ("THICKEN", "Thickness", "Open surfaces get a wall as thick as Thickness (Outer/Inner Thickness in "
                                     "Blender)")]
# hidden (Blender can't do it): ("CLOSE", "Close Holes"), holes capped before it collides

# Each row: (name, label, kind, default, options, ok, description[, extra]).  kind: B bool, F float, P percent,
# L length, A angle, I int, E enum, V vector, S vertex group, O object.  ok False: Blender can't do it (greyed).
_SPEC = [
    # common
    ("enabled", "Enable", "B", True, None, True, "Off: it takes no part in the simulation"),
    ("expose", "Expose on Object", "B", False, None, False, "Show these tabs with the object's own"),
    ("priority", "Simulation", "I", 0, None, False, "When it is worked out relative to generators"),
    # Rigid Body > Dynamics
    ("trigger", "Trigger", "E", "IMMEDIATELY", TRIGGER, True, "When the simulation takes it over"),
    ("trigger_speed", "Trigger Velocity Threshold", "L", 0.0, None, False,
     "How fast a hit must be to wake it (in Blender any hit wakes it)"),
    ("use_velocity", "Custom Initial Velocity", "B", False, None, True, "Launch it with a speed of its own"),
    ("local_velocity", "Object Coordinates", "B", True, None, True,
     "Direction along its own axes (off: the world's)"),
    ("direction", "Direction", "V", (1.0, 0.0, 0.0), None, True, "Which way it is launched"),
    ("speed", "Speed", "L", 10.0, None, True, "How fast it is launched, per second"),
    ("shoot_at", "Shoot At", "O", None, None, True, "Launch it towards this object instead of along Direction"),
    ("use_spin", "Custom Initial Angular Velocity", "B", False, None, True,
     "Launch it spinning (in Blender a motor turns it up to speed in its first step, then lets go)"),
    ("local_spin", "Object Coordinates", "B", True, None, True, "Spin axis along its own axes (off: the world's)"),
    ("spin_axis", "Axis", "V", (0.0, 1.0, 0.0), None, True, "The axis it spins round"),
    ("spin_speed", "Speed", "A", math.radians(360.0), None, True, "How fast it spins, per second"),
    ("draw", "Draw", "B", True, None, True, "Draw the launch direction in the viewport before it starts"),
    ("sleep_linear", "Linear Velocity Threshold", "L", 0.1, None, True,
     "Below this speed it goes to sleep and stops being worked out (Deactivation in Blender)"),
    ("sleep_angular", "Angular Velocity Threshold", "A", math.radians(10.0), None, True,
     "Below this turning speed it goes to sleep"),
    ("sleep_strength", "Sleep Strength", "P", 100.0, None, False, "How hard a sleeping body is to wake"),
    ("sleep_timer", "Timer", "F", 0.0, None, False, "How long it must stay slow before it sleeps"),
    ("damping_override", "Override", "B", False, None, True, "Its own damping instead of the project's"),
    ("linear_damping", "Linear", "P", 2.0, None, True, "Speed it loses as if moving through something thick"),
    ("angular_damping", "Angular", "P", 10.0, None, True, "Spin it loses the same way"),
    ("init_velocity", "Velocity", "B", False, None, False, "Set also keeps how fast it was moving"),
    # Rigid Body > Collider
    ("friction", "Friction", "F", 0.5, None, True, "How much it grips what it slides on (Friction in Blender)"),
    ("bounce", "Bounciness", "F", 0.0, None, True, "How much it springs back on a hit (Restitution in Blender)"),
    ("stickiness", "Stickiness", "F", 0.0, None, False, "How much it clings to what it touches"),
    ("search_radius", "Search Radius", "L", 0.015, None, True,
     "The gap round its shape where contact begins (Collision Margin in Blender)"),
    ("shape", "Collision Shapes", "E", "AUTO", SHAPES, True, "The shape the simulation uses for it"),
    ("mesh_margin", "Margin", "P", 100.0, None, True, "Triangle Mesh: how much of the Search Radius it keeps"),
    ("side", "Collision Side", "E", "FRONT", SIDES, False, "Triangle Mesh: which side is solid"),
    ("accuracy", "Geometry Accuracy", "F", 5.0, None, False, "How many hulls wrap it: more fit closer"),
    ("merge_level", "Hierarchy Merge Level", "I", 0, None, True,
     "0: each child is a body of its own; 1 and up: it and its children are one body (Compound in Blender)"),
    ("use_deformed", "Use Deformed Object", "B", True, None, True,
     "Its shape after its deformers (Final source in Blender)"),
    # Rigid Body > Mass
    ("mass_use", "Use", "E", "DENSITY", MASS_USE, True, "Where its mass comes from"),
    ("mass", "Mass", "F", 1.0, None, True, "Its mass in kilograms"),
    ("density", "Density", "F", 1.0, None, True, "Kilograms per litre of its volume"),
    ("rotational_mass", "Rotational Mass", "P", 100.0, None, False, "How hard it is to set spinning or stop"),
    ("hollow", "Is Hollow", "B", False, None, False, "Treat it as a shell"),
    ("custom_center", "Custom Center", "B", False, None, False, "Put its centre of mass where you say"),
    ("center", "Center", "V", (0.0, 0.0, 0.0), None, False, "Where its centre of mass is, in its own space"),
    # Rigid Body > Forces
    ("follow_pos", "Follow Position", "F", 0.0, None, False, "How hard it is pulled back to its animated place"),
    ("follow_pos_damp", "Damping", "F", 0.0, None, False, "Calms that pull"),
    ("follow_pos_recoil", "Recoil", "F", 0.0, None, False, "Lets that pull overshoot"),
    ("follow_rot", "Follow Rotation", "F", 0.0, None, False, "How hard it is turned back to its animated angle"),
    ("follow_rot_damp", "Damping", "F", 0.0, None, False, "Calms that turn"),
    ("follow_rot_recoil", "Recoil", "F", 0.0, None, False, "Lets that turn overshoot"),
    ("drag", "Drag", "P", 0.0, None, True, "Air holding it back as it moves (on a rigid body: extra damping)"),
    ("lift", "Lift", "P", 0.0, None, False, "Air pushing faces sideways, like a wing"),
    ("use_forces", "Mode", "E", "EXCLUDE", IN_EX, True, "How the Objects list is read"),
    ("fluid_push", "Fluid Force", "B", False, None, False, "Smoke and fire push it"),
    # Cache (both)
    ("cache_location", "Cache Location", "E", "INTERNAL", CACHE_LOC, True, "Where the kept frames are stored"),
    ("cache_path", "Path to Alembic File", "S", "", None, False, "The file the frames go to"),
    ("cache_scale", "Scale", "F", 1.0, None, False, "Scale of the written file"),
    ("cache_use_anim", "Use Animation", "B", False, None, False, "Play the kept frames through Frame"),
    ("cache_frame", "Frame", "F", 0.0, None, False, "Which kept frame shows"),
    ("cache_offset", "Offset", "I", 0, None, False, "Shift the kept frames in time"),
    ("cache_speed", "Speed", "P", 100.0, None, False, "Play the kept frames faster or slower"),
    ("cache_mode", "Mode", "E", "PLAY", PLAY, False, "What happens after the last kept frame"),
    # Cloth > Surface
    ("bendiness", "Bendiness", "F", 10.0, None, True,
     "How freely it folds: 0 does not fold (Bending stiffness in Blender, turned round)"),
    ("bend_map", "Map", "S", "", None, True, "Where it folds more or less (Bending group in Blender)"),
    ("stretchiness", "Stretchiness", "F", 0.0, None, True,
     "How much it stretches: low for fabric, high for rubber (Tension and Compression in Blender, turned round)"),
    ("stretch_map", "Map", "S", "", None, True, "Where it stretches more or less (Structural group in Blender)"),
    ("c_bounce", "Bounciness", "F", 0.0, None, False, "How much it springs back on a hit"),
    ("c_friction", "Friction", "F", 0.5, None, True,
     "How much it grips itself where it folds (Self Friction in Blender; against other things the Collider's "
     "Friction counts)"),
    ("c_friction_map", "Map", "S", "", None, False, "Where it grips more or less"),
    ("c_sticky", "Stickiness", "F", 0.0, None, False, "How much it clings"),
    ("thickness", "Thickness", "L", 0.015, None, True,
     "How far from its surface contact begins (Distance in Blender)"),
    ("thick_map", "Map", "S", "", None, False, "Where it is thicker or thinner"),
    ("target", "Target Length", "P", 100.0, None, True,
     "The length its edges want to have, of their length now: below 100% it shrinks (Shrinking in Blender)"),
    ("target_map", "Map", "S", "", None, True, "Where Target Length applies (Shrinking group in Blender)"),
    ("target_min", "Min Target Length", "P", 100.0, None, True, "Target Length where the map is 0"),
    ("c_mass", "Mass", "F", 1.0, None, True,
     "How heavy its points are: 1 is ordinary cloth, more presses down and stretches more (0.3 kg a point in "
     "Blender at 1)"),
    ("mass_map", "Map", "S", "", None, False, "Where it is heavier"),
    ("mass_min", "Min Map", "P", 100.0, None, False, "Mass where the map is 0"),
    ("c_side", "Collision Side", "E", "BOTH", SIDES, False, "Which side of it collides"),
    ("diagonals", "Quad Diagonals", "E", "DOUBLE", DIAGONALS, True, "Springs across its quads, to hold its shape"),
    ("c_damp_override", "Override", "B", False, None, True, "Its own damping instead of the project's"),
    ("c_damp", "Strength", "P", 2.0, None, True, "Speed it loses as it moves (Air Damping in Blender)"),
    ("c_damp_map", "Map", "S", "", None, False, "Where it loses more"),
    ("c_damp_min", "Min Strength", "P", 0.0, None, False, "Damping where the map is 0"),
    ("tear", "Cloth Tearing", "B", False, None, False, "Edges tear when pulled too far"),
    ("tear_past", "Tear Past", "P", 150.0, None, False, "How far an edge stretches before it tears"),
    ("tear_map", "Map", "S", "", None, False, "Where it tears sooner"),
    ("tear_min", "Min Tear Past", "P", 120.0, None, False, "Tear Past where the map is 0"),
    ("tear_guide", "Tear Guiding", "A", 0.0, None, False, "Keeps a running tear on course"),
    # Cloth > Soft Body
    ("soft_body", "Soft Body", "B", False, None, True,
     "Inner poles across it keep its volume, so it squashes and springs back (Internal Springs in Blender)"),
    ("pole_draw", "Draw", "E", "SELECTED", POLE_DRAW, False, "Show the poles in the viewport"),
    ("softness", "Softness", "F", 100.0, None, True,
     "How much the poles give (Internal Spring stiffness in Blender, turned round)"),
    ("soft_map", "Map", "S", "", None, True, "Where it is firmer (Max Strength group in Blender)"),
    ("pole_target", "Target Length", "P", 100.0, None, False, "The length the poles want to have"),
    ("pole_target_map", "Map", "S", "", None, False, "Where that applies"),
    ("pole_target_min", "Min Target Length", "P", 100.0, None, False, "Pole length where the map is 0"),
    ("pole_tear", "Poles Tearing", "B", False, None, False, "Poles break when pulled or pushed too far"),
    ("pole_tear_dir", "Tear Direction", "E", "STRETCH", TEAR_DIR, False, "Which change breaks a pole"),
    ("pole_tear_past", "Tear Past", "P", 150.0, None, False, "How far a pole changes before it breaks"),
    ("pole_tear_map", "Map", "S", "", None, False, "Where poles break sooner"),
    ("pole_tear_min", "Min Tear Past", "P", 120.0, None, False, "Tear Past where the map is 0"),
    ("max_poles", "Max Poles Per Point", "I", 10, None, False, "Most poles from one point"),
    ("max_poles_map", "Map", "S", "", None, False, "Where that limit changes"),
    ("pole_min", "Min Length", "L", 0.0, None, False, "Shorter poles are left out"),
    ("pole_min_map", "Map", "S", "", None, False, "Where that applies"),
    ("pole_max", "Max Length", "L", 10.0, None, True,
     "Longer poles are left out; 0: no limit (Max Spring Creation Length in Blender)"),
    ("pole_max_map", "Map", "S", "", None, False, "Where that applies"),
    ("spread", "Spread", "A", math.radians(45.0), None, True,
     "How far a pole may lean from the point's normal (Max Creation Diversion in Blender)"),
    ("spread_map", "Map", "S", "", None, False, "Where that applies"),
    ("pole_density", "Density", "P", 100.0, None, False, "Leave some poles out at random"),
    ("pole_density_map", "Map", "S", "", None, False, "Where that applies"),
    ("shoot_side", "Shoot Side", "E", "BACK", SIDES, True,
     "Which side a pole leaves from (Check Surface Normals in Blender: Back on both sides only)"),
    ("hit_side", "Hit Side", "E", "BACK", SIDES, True, "Which side a pole must land on"),
    ("pole_seed", "Seed", "I", 0, None, False, "Another number, another random layout"),
    # Cloth > Forces
    ("c_drag", "Drag", "P", 0.0, None, True, "Air holding it back as it moves (Air Damping in Blender)"),
    ("c_lift", "Lift", "P", 0.0, None, False, "Air pushing its faces sideways"),
    ("c_use_forces", "Mode", "E", "EXCLUDE", IN_EX, True, "How the Objects list is read"),
    ("c_fluid_push", "Fluid Force", "B", False, None, False, "Smoke and fire push it"),
    # Cloth > Mix Animation
    ("pins", "With Pins", "B", False, None, True,
     "Points are pinned to where its animation has them (Pin group in Blender)"),
    ("influence", "Influence", "P", 100.0, None, True, "0: all simulation; 100%: all animation"),
    ("pin_map", "Map", "S", "", None, True, "Which points are pinned"),
    ("pin_map_scale", "Map Scale", "P", 100.0, None, True, "Scales the map"),
    ("pull", "With Force", "B", False, None, True,
     "Points are pulled towards where its animation has them (Pin Stiffness in Blender)"),
    ("pull_strength", "Strength", "F", 1.0, None, True, "How hard they are pulled"),
    ("pull_map", "Map", "S", "", None, True, "Which points are pulled"),
    ("pull_map_scale", "Map Scale", "P", 100.0, None, True, "Scales the map"),
    ("follow_shape", "Follow Shape", "B", False, None, True,
     "It keeps up with changes its deformers make to its shape (Dynamic Mesh in Blender)"),
    # Cloth > Plastic Deformation
    ("bend_deform", "Bend Deform", "B", False, None, False, "Bends that go far enough stay bent"),
    ("bend_past", "Deform Past", "A", math.radians(30.0), None, False, "How far it bends before that"),
    ("bend_past_map", "Map", "S", "", None, False, "Where that applies"),
    ("bend_strength", "Strength", "P", 50.0, None, False, "How much of the bend stays"),
    ("bend_strength_map", "Map", "S", "", None, False, "Where that applies"),
    ("bend_hard", "Hardening", "F", 0.0, None, False, "Bent places get firmer (or softer, below 0)"),
    ("bend_hard_map", "Map", "S", "", None, False, "Where that applies"),
    ("stretch_deform", "Stretch Deform", "B", False, None, False, "Stretches that go far enough stay"),
    ("stretch_past", "Deform Past", "P", 120.0, None, False, "How far it stretches before that"),
    ("stretch_past_map", "Map", "S", "", None, False, "Where that applies"),
    ("stretch_strength", "Strength", "P", 50.0, None, False, "How much of the stretch stays"),
    ("stretch_strength_map", "Map", "S", "", None, False, "Where that applies"),
    ("stretch_hard", "Hardening", "F", 0.0, None, False, "Stretched places get firmer (or softer, below 0)"),
    ("stretch_hard_map", "Map", "S", "", None, False, "Where that applies"),
    ("pole_deform", "Poles Deform", "B", False, None, False, "Poles keep a changed length"),
    ("pole_deform_dir", "Deform Direction", "E", "BOTH", TEAR_DIR, False, "Which change stays"),
    ("pole_past", "Deform Past", "P", 120.0, None, False, "How far a pole changes before that"),
    ("pole_past_map", "Map", "S", "", None, False, "Where that applies"),
    ("pole_strength", "Strength", "P", 50.0, None, False, "How much of the change stays"),
    ("pole_strength_map", "Map", "S", "", None, False, "Where that applies"),
    ("pole_hard", "Hardening", "F", 0.0, None, False, "Changed poles get firmer (or softer, below 0)"),
    ("pole_hard_map", "Map", "S", "", None, False, "Where that applies"),
    # Cloth > Balloon
    ("balloon", "Balloon", "B", False, None, True,
     "It holds the air inside, so a closed shape puffs up and keeps its volume (Pressure in Blender)"),
    ("overpressure", "Overpressure", "F", 1.0, None, True,
     "The volume it fills to, of its volume now: 2 is about twice (Target Volume in Blender)"),
    ("expansion", "Expansion Time", "I", 1, None, True, "Frames it takes to fill up"),
    ("pressure_map", "Map", "S", "", None, True, "Where the pressure pushes (Pressure group in Blender)"),
    ("stretch_influence", "Stretch Influence", "B", True, None, False, "Stretched places puff up sooner"),
    # Collider tag
    ("k_shape", "Collision Shape", "E", "MESH", COLLIDER_SHAPES, True, "The shape bodies meet"),
    ("k_accuracy", "Geometry Accuracy", "F", 5.0, None, False, "How many hulls wrap it"),
    ("k_bounce", "Bounciness", "F", 0.2, None, True,
     "How much bodies spring off it (Restitution in Blender; cloth does not bounce)"),
    ("k_friction", "Friction", "F", 0.2, None, True, "How much bodies grip it (Friction in Blender)"),
    ("k_sticky", "Stickiness", "F", 0.0, None, False, "How much bodies cling to it"),
    ("k_side", "Collision Side", "E", "FRONT", SIDES, True,
     "Which side of it cloth meets (Single Sided in Blender; Back works as Both)"),
    ("k_open", "On Open Geometry", "E", "THICKEN", OPEN_GEO, True, "Open surfaces get a wall to collide with"),
    ("k_thickness", "Thickness", "L", 0.01, None, True, "How thick that wall is"),
    ("k_position", "Position", "P", 0.0, None, True, "Moves the wall inwards (below 0) or outwards"),
    ("k_liquid_only", "Restrict To Liquid Collisions", "B", False, None, False, "The wall only for liquids"),
    ("k_draw_exclude", "Draw", "B", True, None, False, "Outline left-out polygons in the viewport"),
]
SPEC = {r[0]: r for r in _SPEC}
_KIND = {"B": "BoolProperty", "F": "FloatProperty", "P": "FloatProperty", "L": "FloatProperty", "A": "FloatProperty",
         "I": "IntProperty", "E": "EnumProperty", "V": "FloatVectorProperty", "S": "StringProperty",
         "O": "PointerProperty"}


def _prop(name, label, kind, default, options, ok, desc):
    P = bpy.props
    kw = dict(name=label, description=desc + ("" if ok else "." + NA), update=_changed)
    if kind == "P":
        kw.update(default=default, subtype="PERCENTAGE", soft_min=0.0, soft_max=200.0)
    elif kind == "L":
        kw.update(default=default, unit="LENGTH", step=0.1)
    elif kind == "A":
        kw.update(default=default, subtype="ANGLE")
    elif kind in ("F", "I", "B"):
        kw.update(default=default)
    elif kind == "E":
        kw.update(items=options, default=default)
    elif kind == "V":
        kw.update(default=default, size=3, subtype="XYZ")
    elif kind == "S":
        kw.update(default=default)
        if name.endswith("map"):
            kw.update(search=_vgroups)
    elif kind == "O":
        kw.update(type=bpy.types.Object)
    if kind in ("F", "L") and name not in ("follow_pos_recoil", "follow_rot_recoil", "bend_hard", "stretch_hard",
                                           "pole_hard"):
        kw.setdefault("min", 0.0)
    if kind == "I":
        kw["min"] = 0 if name != "expansion" else 1
    return getattr(P, _KIND[kind])(**kw)


class B4DBody(bpy.types.PropertyGroup):
    tagged: bpy.props.BoolProperty(default=False)
    role: bpy.props.EnumProperty(items=[("RIGID", "Rigid Body", ""), ("CLOTH", "Cloth", ""),
                                        ("COLLIDER", "Collider", ""), ("ROPE", "Rope", "")], default="RIGID")
    forces: bpy.props.StringProperty(default="", update=_changed)    # force field names, "\n"-separated
    init_state: bpy.props.StringProperty(default="")                 # "" or "Set"


for _r in _SPEC:
    B4DBody.__annotations__[_r[0]] = _prop(*_r[:7])


def tagged(ob):
    return ob is not None and getattr(ob, "b4d_body", None) is not None and ob.b4d_body.tagged


def key_of(ob):
    """Which tag the object shows (None: none). A cloth shows Soft Body, Balloon or Cloth by what it is set to do."""
    if tagged(ob):
        b = ob.b4d_body
        if b.role == "CLOTH":
            return "SOFT" if b.soft_body else "BALLOON" if b.balloon else "CLOTH"
        return b.role
    rb = getattr(ob, "rigid_body", None)
    if rb is not None:
        return "RIGID" if rb.type == "ACTIVE" else "COLLIDER"
    return None


# --- the project's Simulation settings -------------------------------------------------------------------------------
def world(scene):
    if scene.rigidbody_world is None:
        with bpy.context.temp_override(scene=scene):
            bpy.ops.rigidbody.world_add()
    w = scene.rigidbody_world
    if w.collection is None:
        w.collection = bpy.data.collections.get("RigidBodyWorld") or bpy.data.collections.new("RigidBodyWorld")
    return w


GRAVITY = "pt_gravity"                        # the Gravity object (Create > Particles > Gravity, particles.py)


def gravities(scene):
    return [o for o in scene.objects if o.get("b4d_type") == GRAVITY and not o.hide_viewport]


def gravity_vector(scene):
    """The project's Gravity (straight down) plus every Gravity object's pull down its own axis (as particles take
    it, Acceleration in cm/s per second). Blender's bodies feel one gravity for the whole scene, so a Gravity object's
    fields do not limit where it pulls bodies."""
    g = Vector((0.0, 0.0, -getattr(scene, "b4d_dyn_gravity", 0.0)))
    for o in gravities(scene):
        down = (o.matrix_world.to_3x3().normalized() @ Vector((0.0, 0.0, -1.0))).normalized()
        g += down * getattr(o, "b4d_pf_accel", 981.0) / 100.0
    return g


def owns_gravity(scene):
    """Blenda sets the scene's gravity only where its dynamics are in use."""
    return bool(getattr(scene, "b4d_dyn_gravity", 0.0) or gravities(scene) or any(tagged(o) for o in scene.objects))


def sync_gravity(scene):
    g = gravity_vector(scene)
    if not scene.use_gravity:
        scene.use_gravity = True
    if (Vector(scene.gravity) - g).length > 1e-6:
        scene.gravity = g


def ensure_gravity(context):
    """A body that should fall needs a Gravity object, as particles do: the first Rigid Body or cloth tag in a scene
    with neither one nor a project Gravity adds one to the Object Manager (the selection stays as it was)."""
    sc = context.scene
    from . import kinds
    if gravities(sc) or getattr(sc, "b4d_dyn_gravity", 0.0) or GRAVITY not in kinds.KINDS:
        return None
    from . import particles
    vl = context.view_layer
    active, sel = vl.objects.active, [o for o in vl.objects if o.select_get()]
    g = particles._new_empty(context, GRAVITY)
    g.location = (0.0, 0.0, 0.0)
    for o in vl.objects:
        o.select_set(o in sel)
    vl.objects.active = active
    particles.sync(sc)
    return g


def frame_range(scene):
    if scene.b4d_dyn_project_range:
        return scene.frame_start, scene.frame_end
    return scene.b4d_dyn_start, max(scene.b4d_dyn_end, scene.b4d_dyn_start)


def sync_world(scene):
    """The project's Simulation settings into Blender's Rigid Body World (every cloth reads them in _sync_cloth). The
    gravity only where Blenda's dynamics own it: a plain Blender rigid-body scene keeps its own."""
    if owns_gravity(scene):
        sync_gravity(scene)
    w = world(scene)
    w.enabled = True
    w.time_scale = scene.b4d_dyn_time_scale
    w.substeps_per_frame = scene.b4d_dyn_steps
    w.solver_iterations = max(scene.b4d_dyn_iterations, 1)
    pc = w.point_cache
    lo, hi = frame_range(scene)
    if not pc.is_baked and (pc.frame_start, pc.frame_end) != (lo, hi):
        pc.frame_start, pc.frame_end = lo, hi


def _volume(ob):
    """The object's volume in cubic metres, in world scale (its bounding box when the mesh is not closed). It reads the
    evaluated mesh as it is: to_mesh() / to_mesh_clear() here freed a mesh the rigid body world still pointed at."""
    import bmesh
    me = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    v = 0.0
    if me is not None and len(me.polygons):
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.transform(Matrix.Diagonal(ob.matrix_world.to_scale()).to_4x4())
        closed = all(e.is_manifold for e in bm.edges)
        v = abs(bm.calc_volume()) if closed else 0.0
        bm.free()
    if v <= 1e-9:
        d = ob.dimensions
        v = max(d.x, 1e-3) * max(d.y, 1e-3) * max(d.z, 1e-3)
    return v


def mass_of(ob, scene, b=None):
    """kg; b: the tag's settings when they are not ob's own (a clone body reads its Cloner's)."""
    b = b or ob.b4d_body
    if b.role == "CLOTH":
        return max(b.c_mass, 0.001)
    if b.mass_use == "MASS":
        return max(b.mass, 0.001)
    return max(_volume(ob) * b.density * 1000.0, 0.001)


def _noise(ob, scene, value):
    """Collision Noise: every body's bounce and grip a little different, the same each time it plays."""
    n = scene.b4d_dyn_noise / 100.0
    if n <= 0:
        return value
    r = random.Random(f"b4d:{ob.name}").uniform(-1.0, 1.0)
    return max(value * (1.0 + n * r), 0.0)


def _damping(b, scene, cloth=False):
    if cloth:
        return b.c_damp if b.c_damp_override else scene.b4d_dyn_damping
    return (b.linear_damping, b.angular_damping) if b.damping_override else (scene.b4d_dyn_damping,) * 2


def _rb_add(ob, scene):
    w = world(scene)
    if ob.rigid_body is None:
        vl = bpy.context.view_layer if bpy.context.scene == scene else scene.view_layers[0]
        with bpy.context.temp_override(scene=scene, view_layer=vl, object=ob, active_object=ob, selected_objects=[ob],
                                       selected_editable_objects=[ob]):
            bpy.ops.rigidbody.object_add()
    if ob.name not in w.collection.objects:
        w.collection.objects.link(ob)
    return ob.rigid_body


def _rb_remove(ob, scene):
    if ob.rigid_body is None:
        return
    vl = bpy.context.view_layer if bpy.context.scene == scene else scene.view_layers[0]
    with bpy.context.temp_override(scene=scene, view_layer=vl, object=ob, active_object=ob, selected_objects=[ob],
                                   selected_editable_objects=[ob]):
        bpy.ops.rigidbody.object_remove()


def _mod(ob, name, kind):
    m = ob.modifiers.get(name)
    if m is None or m.type != kind:
        m = ob.modifiers.new(name, kind)
    return m


def _drop_mod(ob, name):
    m = ob.modifiers.get(name)
    if m is not None:
        ob.modifiers.remove(m)


def _kids(ob):
    return [c for c in ob.children if c.type == "MESH" and not c.get("b4d_internal")]


# --- the start: trigger and launch -----------------------------------------------------------------------------------
def _speed(ob, frame, fps):
    """World velocity (m/s) of the object's own animation at a frame, from its keys."""
    from . import moclone_dyn
    a = moclone_dyn.matrix_at(ob, frame - 0.5).translation
    b = moclone_dyn.matrix_at(ob, frame + 0.5).translation
    return (b - a) * fps


def _peak(ob, scene):
    """The frame the object's own animation is fastest at, and its speed there; None when it is not animated."""
    from . import moclone_dyn
    if not moclone_dyn._fcurves(ob):
        return None
    fps = scene.render.fps / scene.render.fps_base
    lo, hi = frame_range(scene)
    best = max(range(lo, hi + 1), key=lambda f: _speed(ob, f, fps).length)
    v = _speed(ob, best, fps)
    return (best, v) if v.length > 1e-6 else None


def launch_vector(ob, frame=None, b=None):
    """Custom Initial Velocity as a world vector (m/s); b as in mass_of."""
    b = b or ob.b4d_body
    from . import moclone_dyn
    m = moclone_dyn.matrix_at(ob, frame if frame is not None else bpy.context.scene.frame_start)
    if b.shoot_at is not None:
        d = b.shoot_at.matrix_world.translation - m.translation
    else:
        d = Vector(b.direction)
        if b.local_velocity:
            d = m.to_quaternion() @ d
    return d.normalized() * b.speed if d.length > 1e-9 else Vector((0.0, 0.0, 0.0))


def spin_vector(ob, frame=None, b=None):
    """Custom Initial Angular Velocity as a world axis times its speed (radians a second); b as in mass_of."""
    b = b or ob.b4d_body
    from . import moclone_dyn
    d = Vector(b.spin_axis)
    if b.local_spin:
        d = moclone_dyn.matrix_at(ob, frame if frame is not None else bpy.context.scene.frame_start).to_quaternion() @ d
    return d.normalized() * b.spin_speed if d.length > 1e-9 else Vector((0.0, 0.0, 0.0))


SPIN = "b4d spin"


def _drop_spin(ob):
    m = bpy.data.objects.get(f"{SPIN} [{ob.name}]")
    if m is not None:
        bpy.data.objects.remove(m)


def _spin_motor(ob, scene, w, start):
    """A motor between the body and a still anchor turns it up to w (world axis x radians a second) in the step after
    start, then lets go: Blender's rigid bodies can't be given a starting spin of their own."""
    from . import moclone_dyn
    anchor = moclone_dyn._anchor(scene)
    name = f"{SPIN} [{ob.name}]"
    m = bpy.data.objects.get(name)
    if m is None:
        m = bpy.data.objects.new(name, None)
        m["b4d_internal"] = True
        m.hide_select = True
        m.hide_render = True
        m.empty_display_size = 0.001
        scene.collection.objects.link(m)
        m.hide_set(True)
        with bpy.context.temp_override(scene=scene, object=m, active_object=m, selected_objects=[m]):
            bpy.ops.rigidbody.constraint_add(type="MOTOR")
    pos = moclone_dyn.matrix_at(ob, start).translation
    m.matrix_world = Matrix.LocRotScale(pos, w.normalized().to_track_quat("X", "Z"), None)
    c = m.rigid_body_constraint
    c.type = "MOTOR"
    c.object1, c.object2 = anchor, ob
    c.use_motor_lin, c.use_motor_ang = False, True
    c.motor_ang_target_velocity = -w.length              # the body is the second object: it turns the other way
    c.motor_ang_max_impulse = 1e6
    if m.animation_data is not None:
        m.animation_data_clear()
    lo = frame_range(scene)[0]
    keys = ([(lo, False)] if start > lo else []) + [(start, True), (start + 1, True), (start + 2, False)]
    for frame, on in keys:
        c.enabled = on
        c.keyframe_insert("enabled", frame=frame)
    _constant(m, "rigid_body_constraint.enabled")


def _kick_field(ob, scene):
    name = f"{KICK} [{ob.name}]"
    f = bpy.data.objects.get(name)
    if f is None:
        from .particles import _new_field
        f = _new_field(scene)
        f.name = name
        f.empty_display_size = 0.01
        f["b4d_internal"] = True
        f.field.type = "WIND"
        f.field.shape = "POINT"
        f.field.flow = 0.0
        f.field.use_max_distance = True
        f.field.distance_max = 0.01
        f.hide_set(True)
        f.hide_render = True
        f.hide_select = True
    f["b4d_kick_body"] = ob.name
    return f


def _drop_kick(ob):
    f = bpy.data.objects.get(f"{KICK} [{ob.name}]")
    if f is not None:
        bpy.data.objects.remove(f)


def _sync_start(ob, b, scene, rb, mass):
    """When it starts and with what speed: kinematic keys (At Maximum Speed), sleeping (On Collision), the push."""
    _drop_fcurve(ob, "rigid_body.kinematic")
    rb.use_start_deactivated = b.trigger == "COLLISION"
    start, v = frame_range(scene)[0], Vector((0.0, 0.0, 0.0))
    if b.trigger == "PEAK":
        p = _peak(ob, scene)
        if p is not None:
            start, v = p
            rb.kinematic = True
            rb.keyframe_insert("kinematic", frame=frame_range(scene)[0])
            rb.keyframe_insert("kinematic", frame=start)
            rb.kinematic = False
            rb.keyframe_insert("kinematic", frame=start + 1)
            _constant(ob, "rigid_body.kinematic")
    w = spin_vector(ob, start, b) if b.use_spin else Vector((0.0, 0.0, 0.0))
    if w.length > 1e-6 and b.enabled:
        _spin_motor(ob, scene, w, start)
    else:
        _drop_spin(ob)
    if b.use_velocity:
        v = v + launch_vector(ob, start, b)
    if v.length < 1e-6 or not b.enabled:
        _drop_kick(ob)
        return
    f = _kick_field(ob, scene)
    from . import moclone_dyn
    f.location = moclone_dyn.matrix_at(ob, start).translation
    f.rotation_euler = v.normalized().to_track_quat("Z", "Y").to_euler()
    fps = scene.render.fps / scene.render.fps_base
    # the field reaches as far as the body travels in that frame (it would drop out of reach between substeps), but
    # not as far as a neighbour's centre
    reach = v.length / fps * 1.5 + 0.02
    f.field.distance_max = max(min(reach, 0.45 * min(ob.dimensions)), 0.01)
    if f.animation_data is not None:
        f.animation_data_clear()
    # the frame after the start is the first one the simulation steps into: the push is on for that step only
    for frame, s in ((start, 0.0), (start + 1, mass * v.length * fps * fps), (start + 2, 0.0)):
        f.field.strength = s
        f.field.keyframe_insert("strength", frame=frame)
    _constant(f, "field.strength")


def _drop_fcurve(ob, path):
    ad = ob.animation_data
    if ad is None or ad.action is None:
        return
    try:
        from bpy_extras import anim_utils
        bag = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
    except Exception:
        bag = None
    fcs = bag.fcurves if bag is not None else getattr(ad.action, "fcurves", None)
    if fcs is None:
        return
    for fc in [f for f in fcs if f.data_path == path]:
        fcs.remove(fc)


def _constant(ob, path):
    from . import moclone_dyn
    for fc in moclone_dyn._fcurves(ob):
        if fc.data_path == path:
            for k in fc.keyframe_points:
                k.interpolation = "CONSTANT"


# --- rigid bodies and colliders --------------------------------------------------------------------------------------
def _sync_rigid(ob, b, scene):
    _drop_mod(ob, SOFT_MOD)
    _drop_pin(ob)
    rb = _rb_add(ob, scene)
    collider = b.role == "COLLIDER"
    moving = b.enabled and not collider
    rb.type = "ACTIVE" if moving else "PASSIVE"
    rb.kinematic = not moving                               # a collider follows its own animation
    shape = BLENDER_SHAPE[b.k_shape if collider else b.shape]
    compound = not collider and b.merge_level > 0 and _kids(ob)
    if compound:
        shape = "COMPOUND"
    rb.collision_shape = shape
    # Final, not Deform: Blenda's primitives are built by nodes (their own mesh is empty), and in Blender 5.2 the
    # Deform source with a Collision modifier on the object reads a freed mesh now and then and crashes
    base_ok = len(ob.data.vertices) > 0
    rb.mesh_source = "FINAL" if (collider or b.use_deformed or not base_ok) else "BASE"
    rb.use_margin = True
    margin = b.search_radius * (b.mesh_margin / 100.0 if shape == "MESH" and not collider else 1.0)
    rb.collision_margin = max(margin, 0.0) if not collider else 0.0
    mass = mass_of(ob, scene, b) if not collider else 1.0
    rb.mass = mass
    bounce = b.k_bounce if collider else b.bounce
    friction = b.k_friction if collider else b.friction
    rb.restitution = min(_noise(ob, scene, bounce), 1.0)
    rb.friction = _noise(ob, scene, friction)
    lin, ang = _damping(b, scene)
    air = b.drag / 100.0 * scene.b4d_dyn_air * 0.1
    rb.linear_damping = min(lin / 100.0 + air, 1.0)
    rb.angular_damping = min(ang / 100.0 + air, 1.0)
    rb.use_deactivation = True
    rb.deactivate_linear_velocity = b.sleep_linear
    rb.deactivate_angular_velocity = b.sleep_angular
    rb.collision_collections = [i == (NO_LAYER if not b.enabled else 0) for i in range(20)]
    # the children of a merged body: part of its shape, nothing more
    for k in _kids(ob):
        if compound and b.enabled:
            krb = _rb_add(k, scene)
            krb.type = rb.type
            krb.collision_shape = BLENDER_SHAPE[b.shape] if b.shape != "AUTO" else "CONVEX_HULL"
            krb.collision_collections = rb.collision_collections[:]
            k["b4d_body_part"] = ob.name
        elif k.get("b4d_body_part") == ob.name:
            _rb_remove(k, scene)
            del k["b4d_body_part"]
    if collider:
        _drop_fcurve(ob, "rigid_body.kinematic")
        rb.use_start_deactivated = False
        _drop_kick(ob)
        _drop_spin(ob)
    else:
        _sync_start(ob, b, scene, rb, mass)
    return rb


PROXY = "Blenda Collider"
PROXY_NODES = "Blenda Collider Shape"


def _proxy_nodes():
    """A node group that shows another object's finished shape where that object is (Object Info, Relative)."""
    ng = bpy.data.node_groups.get(PROXY_NODES)
    if ng is not None:
        return ng
    ng = bpy.data.node_groups.new(PROXY_NODES, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Object", in_out="INPUT", socket_type="NodeSocketObject")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    gi = ng.nodes.new("NodeGroupInput")
    go = ng.nodes.new("NodeGroupOutput")
    info = ng.nodes.new("GeometryNodeObjectInfo")
    info.transform_space = "RELATIVE"
    ng.links.new(gi.outputs["Object"], info.inputs["Object"])
    ng.links.new(info.outputs["Geometry"], go.inputs["Geometry"])
    return ng


def proxy_of(ob):
    return bpy.data.objects.get(f"{PROXY} [{ob.name}]")


def _drop_proxy(ob):
    p = proxy_of(ob)
    if p is not None:
        me = p.data
        bpy.data.objects.remove(p)
        if me is not None and me.users == 0:
            bpy.data.meshes.remove(me)


def _sync_hit(ob, b, scene):
    """Cloth (and Blender's particles) meet a Rigid Body or Collider through a hidden stand-in that copies its shape
    where it is (moving with the simulation) and carries a Collision modifier. (Not the body itself: in Blender 5.2 a
    Collision modifier on a rigid body object now and then makes the rigid body world read a freed mesh and crash.)"""
    if not b.enabled or b.role == "CLOTH":
        _drop_proxy(ob)
        return
    p = proxy_of(ob)
    if p is None:
        p = bpy.data.objects.new(f"{PROXY} [{ob.name}]", bpy.data.meshes.new(f"{PROXY} [{ob.name}]"))
        p["b4d_internal"] = True
        p.hide_select = True
        p.hide_render = True
        p.display_type = "WIRE"
        g = p.modifiers.new("Shape", "NODES")
        g.node_group = _proxy_nodes()
        p.modifiers.new("Collision", "COLLISION")
    if p.name not in scene.collection.objects:
        scene.collection.objects.link(p)
    p.hide_set(True)
    g = p.modifiers["Shape"]
    from .primitives import input_slot, set_input
    owner, attr = input_slot(g, "Object")
    if (getattr(owner, attr, None) if attr == "value" else None) != ob:
        set_input(g, g.node_group.interface.items_tree["Object"].identifier, ob)
    p["b4d_collider_of"] = ob.name
    c = p.collision
    c.use = True
    if b.role == "COLLIDER":
        thick = {"OFF": 0.001, "THICKEN": b.k_thickness, "CLOSE": b.k_thickness}[b.k_open]
        out = max(thick * (1.0 + b.k_position / 100.0) / 2.0 if b.k_open != "OFF" else thick, 0.001)
        c.thickness_outer = out
        c.thickness_inner = max(thick - out, 0.0) if b.k_open != "OFF" else 0.0
        c.cloth_friction = min(b.k_friction * 80.0, 80.0)
        c.use_culling = b.k_side == "FRONT"
        c.use_normal = b.k_side == "FRONT"
    else:
        c.thickness_outer = max(b.search_radius, 0.001)
        c.cloth_friction = min(b.friction * 10.0, 80.0)
        c.use_culling = c.use_normal = False
    c.damping = 0.0
    _drop_mod(ob, HIT_MOD)                                 # an older Blenda put the modifier on the body itself


# --- cloth, soft bodies and balloons ---------------------------------------------------------------------------------
def _inv(k, base, cap=1000.0):
    """C4D's 'more is looser' turned into Blender's 'more is stiffer'."""
    return cap if k <= 1e-6 else min(base / k, cap)


def _weights(ob, group, scale):
    """Each point's weight in a vertex group (1.0 everywhere when there is none), times scale."""
    n = len(ob.data.vertices)
    g = ob.vertex_groups.get(group) if group else None
    if g is None:
        return [scale] * n
    w = [0.0] * n
    for v in ob.data.vertices:
        for e in v.groups:
            if e.group == g.index:
                w[v.index] = e.weight
    return [x * scale for x in w]


def _pin_group(ob, b):
    """Mix Animation: With Pins and With Force are Blender's pin group (points held to where the animation has them),
    weighted by Influence (or Strength), the map and its scale."""
    if not (b.pins or b.pull) or not len(ob.data.vertices):
        _drop_pin(ob)
        return "", 1.0
    a = _weights(ob, b.pin_map, b.influence / 100.0 * (b.pin_map_scale / 100.0 if b.pin_map else 1.0)) if b.pins \
        else [0.0] * len(ob.data.vertices)
    if b.pull:
        f = _weights(ob, b.pull_map, min(b.pull_strength, 1.0) * (b.pull_map_scale / 100.0 if b.pull_map else 1.0))
        a = [max(x, y) for x, y in zip(a, f)]
    g = ob.vertex_groups.get(PIN) or ob.vertex_groups.new(name=PIN)
    for i, w in enumerate(a):
        g.add([i], max(0.0, min(w, 1.0)), "REPLACE")
    stiff = 50.0 if b.pins else min(max(b.pull_strength, 0.01) * 5.0, 50.0)
    return PIN, stiff


def _drop_pin(ob):
    g = ob.vertex_groups.get(PIN) if hasattr(ob, "vertex_groups") else None
    if g is not None:
        ob.vertex_groups.remove(g)


def _group(ob, name):
    return name if name and name in ob.vertex_groups else ""


def _sync_cloth(ob, b, scene):
    _rb_remove(ob, scene)
    _drop_kick(ob)
    _drop_spin(ob)
    _drop_proxy(ob)
    m = _mod(ob, SOFT_MOD, "CLOTH")
    m.show_viewport = m.show_render = b.enabled
    s, c = m.settings, m.collision_settings
    n = None
    s.mass = 0.3 * max(b.c_mass, 0.001)              # Blender's cloth is steadiest near its own 0.3 kg a point
    del n
    s.quality = scene.b4d_dyn_steps
    s.time_scale = scene.b4d_dyn_time_scale
    # Surface
    s.bending_model = "ANGULAR"
    s.bending_stiffness = _inv(b.bendiness, 5.0, 20.0)     # 10 (a fresh Cloth tag) is Blender's own 0.5
    s.vertex_group_bending = _group(ob, b.bend_map)
    s.bending_stiffness_max = s.bending_stiffness
    if s.vertex_group_bending:                       # the map scales Bendiness: weight 0 is as stiff as it gets
        s.bending_stiffness, s.bending_stiffness_max = 1000.0, _inv(b.bendiness, 5.0, 20.0)
    t = 40.0 / (b.stretchiness + 2.0)                 # 0 (a fresh tag) is a firm 20; more is stretchier
    s.tension_stiffness = s.compression_stiffness = t
    s.vertex_group_structural_stiffness = _group(ob, b.stretch_map)
    s.tension_stiffness_max = s.compression_stiffness_max = t
    if s.vertex_group_structural_stiffness:
        s.tension_stiffness = s.compression_stiffness = 1000.0
    s.shear_stiffness = {"NONE": 0.0, "SINGLE": t / 3.0, "DOUBLE": t * 2.0 / 3.0}[b.diagonals]
    s.shear_stiffness_max = s.shear_stiffness
    damp = _damping(b, scene, cloth=True)
    s.tension_damping = s.compression_damping = s.shear_damping = 5.0
    # Blender's air damping holds a point back whatever it weighs: scaled by the point's mass (against Blender's own
    # 0.3 kg a point) so a light cloth still falls as a heavy one does
    s.air_damping = (damp / 3.0 + b.c_drag / 100.0 * scene.b4d_dyn_air * 10.0) * min(s.mass / 0.3, 10.0)
    s.vertex_group_shrink = _group(ob, b.target_map)
    if s.vertex_group_shrink:
        s.shrink_min, s.shrink_max = 1.0 - b.target_min / 100.0, 1.0 - b.target / 100.0
    else:
        s.shrink_min, s.shrink_max = 1.0 - b.target / 100.0, 0.0
    # Soft Body: the poles are Blender's internal springs
    s.use_internal_springs = b.soft_body
    s.internal_tension_stiffness = s.internal_compression_stiffness = _inv(b.softness, 1500.0)
    s.internal_tension_stiffness_max = s.internal_compression_stiffness_max = _inv(b.softness, 1500.0)
    s.vertex_group_intern = _group(ob, b.soft_map)
    s.internal_spring_max_length = b.pole_max
    s.internal_spring_max_diversion = min(b.spread, math.pi / 2)
    s.internal_spring_normal_check = b.shoot_side == "BACK" and b.hit_side == "BACK"
    # Balloon: Blender's pressure, holding the volume it starts with times Overpressure
    s.use_pressure = b.balloon
    s.use_pressure_volume = b.balloon
    s.uniform_pressure_force = 0.0
    s.pressure_factor = 1.0
    s.vertex_group_pressure = _group(ob, b.pressure_map)
    if b.balloon:
        rest = ob.get("b4d_rest_volume") or _volume(ob)
        ob["b4d_rest_volume"] = rest
        _balloon_keys(ob, m, rest, b, scene)
    else:
        _drop_fcurve(ob, f'modifiers["{m.name}"].settings.target_volume')
    # Mix Animation
    pin, stiff = _pin_group(ob, b)
    s.vertex_group_mass = pin
    s.pin_stiffness = stiff
    s.use_dynamic_mesh = b.follow_shape
    # Forces
    s.effector_weights.collection = _forces(ob, b.c_use_forces, scene)
    # collisions: the project's Passes (0: only colliders, no self collisions)
    c.use_collision = True
    c.collision_quality = max(scene.b4d_dyn_passes, 1)
    c.use_self_collision = scene.b4d_dyn_passes > 0
    c.distance_min = max(b.thickness, 0.001)
    c.self_distance_min = max(b.thickness, 0.001)
    c.self_friction = min(b.c_friction * 10.0, 80.0)
    c.friction = min(b.c_friction * 10.0, 80.0)
    pc = m.point_cache
    lo, hi = frame_range(scene)
    if not pc.is_baked:
        if (pc.frame_start, pc.frame_end) != (lo, hi):
            pc.frame_start, pc.frame_end = lo, hi
        pc.use_disk_cache = b.cache_location == "EXTERNAL"
    if ob.get("b4d_cloth_belt") is not None:
        from . import ropes
        ropes.sync_cloth_belt(ob, scene)
    return m


def _balloon_keys(ob, m, rest, b, scene):
    """Overpressure reached over Expansion Time frames (Target Volume keyed on the cloth)."""
    s = m.settings
    path = f'modifiers["{m.name}"].settings.target_volume'
    _drop_fcurve(ob, path)
    target = rest * b.overpressure
    lo = frame_range(scene)[0]
    if b.expansion <= 1:
        s.target_volume = target
        return
    s.target_volume = rest
    s.keyframe_insert("target_volume", frame=lo)
    s.target_volume = target
    s.keyframe_insert("target_volume", frame=lo + b.expansion)


def forces_list(ob):
    return [n for n in ob.b4d_body.forces.split("\n") if n and bpy.data.objects.get(n) is not None]


def _forces(ob, mode, scene):
    """The collection of force fields that push this cloth (None: every one)."""
    names = forces_list(ob)
    cname = f"b4d forces [{ob.name}]"
    if mode == "EXCLUDE" and not names:
        c = bpy.data.collections.get(cname)
        if c is not None:
            bpy.data.collections.remove(c)
        return None
    c = bpy.data.collections.get(cname) or bpy.data.collections.new(cname)
    c["b4d_auto"] = True                 # Blenda's own: never listed in the Object Manager (nothing_hidden.AUTO_COLL)
    want = [bpy.data.objects[n] for n in names] if mode == "INCLUDE" else \
        [o for o in scene.objects if o.field is not None and o.field.type != "NONE" and o.name not in names
         and not o.get("b4d_kick_body")]
    for o in list(c.objects):
        if o not in want:
            c.objects.unlink(o)
    for o in want:
        if o.name not in c.objects:
            c.objects.link(o)
    return c


def _sync_rigid_forces(scene):
    """Blender's rigid bodies all feel the same fields: those no Rigid Body's list leaves out (Include lists add up)."""
    w = scene.rigidbody_world
    if w is None:
        return
    bodies = [o for o in scene.objects if (tagged(o) and o.b4d_body.role == "RIGID") or
              (is_cloner(o) and o.get("b4d_dyn") == "ACTIVE")]
    inc = [o for o in bodies if o.b4d_body.use_forces == "INCLUDE"]
    exc = {n for o in bodies if o.b4d_body.use_forces == "EXCLUDE" for n in forces_list(o)}
    if not inc and not exc:
        if w.effector_weights.collection is not None and w.effector_weights.collection.name == "b4d forces [rigid]":
            w.effector_weights.collection = None
        return
    fields = [o for o in scene.objects if o.field is not None and o.field.type != "NONE"]
    want = [o for o in fields if (o.get("b4d_kick_body") or
                                  (any(o.name in forces_list(i) for i in inc) if inc else o.name not in exc))]
    c = bpy.data.collections.get("b4d forces [rigid]") or bpy.data.collections.new("b4d forces [rigid]")
    c["b4d_auto"] = True                 # Blenda's own: never listed in the Object Manager (nothing_hidden.AUTO_COLL)
    for o in list(c.objects):
        if o not in want:
            c.objects.unlink(o)
    for o in want:
        if o.name not in c.objects:
            c.objects.link(o)
    w.effector_weights.collection = c


def _sync_view(ob, b, scene):
    """Draw: the collision shape and the centre of mass of each body."""
    on = scene.b4d_dyn_show and b.enabled and b.role not in ("CLOTH", "ROPE")
    ob.show_bounds = on and scene.b4d_dyn_show_shapes
    if ob.show_bounds:
        sh = b.k_shape if b.role == "COLLIDER" else b.shape
        ob.display_bounds_type = {"BOX": "BOX", "SPHERE": "SPHERE"}.get(sh, "BOX")
    ob.show_axis = on and scene.b4d_dyn_show_centers


def sync(ob, scene=None):
    """Write the tag's rows into Blender's physics for this object (a rope: ropes.py)."""
    rope = tagged(ob) and ob.b4d_body.role == "ROPE" and ob.type == "CURVE"
    if not tagged(ob) or (ob.type != "MESH" and not rope):
        return
    scene = scene or bpy.context.scene
    if _busy[0]:
        return
    _busy[0] = True
    try:
        b = ob.b4d_body
        sync_world(scene)
        if rope:
            from . import ropes
            ropes.sync(ob, scene)
            _restart(scene)
            return
        if b.role == "CLOTH":
            _sync_cloth(ob, b, scene)
        else:
            _sync_rigid(ob, b, scene)
        _sync_hit(ob, b, scene)
        _sync_rigid_forces(scene)
        _sync_view(ob, b, scene)
        _restart(scene)
    finally:
        _busy[0] = False


def _restart(scene):
    """Settings changed: the simulation works itself out again from the start."""
    w = scene.rigidbody_world
    if w is not None and not w.point_cache.is_baked:
        w.point_cache.frame_start = w.point_cache.frame_start
    for o in scene.objects:
        m = o.modifiers.get(SOFT_MOD) if o.type == "MESH" else None
        if m is not None and m.type == "CLOTH" and not m.point_cache.is_baked:
            m.point_cache.frame_start = m.point_cache.frame_start


# --- tags ------------------------------------------------------------------------------------------------------------
def _preset(b, key):
    """What each tag starts as (the three cloth tags are one tag set up three ways)."""
    b.role = {"RIGID": "RIGID", "COLLIDER": "COLLIDER"}.get(key, "CLOTH")
    if key in CLOTHS:
        b.soft_body = key == "SOFT"
        b.balloon = key == "BALLOON"
        b.bendiness = 0.0 if key == "SOFT" else 10.0   # as a fresh Soft Body / Cloth tag in C4D
        if key == "CLOTH":
            b.c_side = "BOTH"
        else:                                           # closed shapes: only their outside meets things
            b.c_side = "FRONT"


def _plain_cloth(ob):
    return [m for m in getattr(ob, "modifiers", ()) if m.type == "CLOTH" and m.name != SOFT_MOD]


def has(ob, key):
    if ob.get("b4d_type") == "cloner":
        return key in ("RIGID", "COLLIDER") and ob.get("b4d_dyn") == ("ACTIVE" if key == "RIGID" else "PASSIVE")
    if key == "CLOTH" and not tagged(ob) and _plain_cloth(ob):
        return True                                     # a Cloth modifier Blender put on
    return key_of(ob) == key


def add(context, ob, key):
    if ob.get("b4d_type") == "cloner":
        if key not in ("RIGID", "COLLIDER") or has(ob, key):
            return False
        from . import moclone_dyn
        _busy[0] = True
        try:
            _preset(ob.b4d_body, key)
            ob["b4d_dyn_adopted"] = True              # its settings are the tag's own from the start
        finally:
            _busy[0] = False
        moclone_dyn.tag(context, ob, "ACTIVE" if key == "RIGID" else "PASSIVE")
        if key == "RIGID":
            ensure_gravity(context)
        return True
    if ob.type != "MESH" or key_of(ob) == key:
        return False
    b = ob.b4d_body
    _busy[0] = True
    try:
        if not b.tagged:                          # adopt a rigid body Blender made: keep its numbers
            rb = ob.rigid_body
            if rb is not None:
                b.bounce, b.friction = rb.restitution, rb.friction
                b.mass_use, b.mass = "MASS", rb.mass
        b.tagged = True
        _preset(b, key)
    finally:
        _busy[0] = False
    if key != "COLLIDER":
        ensure_gravity(context)
    sync(ob, context.scene)
    return True


def remove(context, ob, key):
    if ob.get("b4d_type") == "cloner":
        from . import moclone_dyn
        moclone_dyn.clear(ob)
        return True
    if not has(ob, key):
        return False
    if key == "CLOTH" and not tagged(ob):
        for m in _plain_cloth(ob):
            ob.modifiers.remove(m)
        return True
    scene = context.scene
    _rb_remove(ob, scene)
    for n in (SOFT_MOD, HIT_MOD):
        _drop_mod(ob, n)
    _drop_proxy(ob)
    _drop_pin(ob)
    _drop_kick(ob)
    _drop_spin(ob)
    for k in _kids(ob):
        if k.get("b4d_body_part") == ob.name:
            _rb_remove(k, scene)
            del k["b4d_body_part"]
    c = bpy.data.collections.get(f"b4d forces [{ob.name}]")
    if c is not None:
        bpy.data.collections.remove(c)
    ob.show_bounds = False
    ob.b4d_body.tagged = False
    _sync_rigid_forces(scene)
    return True


# Blender's Collision modifiers that are a body's own do not show as Cloth Collider tags too
def _collision_has(ob, key):
    return any(m.type == "COLLISION" and m.name != HIT_MOD for m in ob.modifiers)


def _collision_add(context, ob, key):
    if ob.type != "MESH" or _collision_has(ob, key):
        return False
    ob.modifiers.new("Collision", "COLLISION")
    return True


def _collision_remove(context, ob, key):
    for m in [m for m in ob.modifiers if m.type == "COLLISION" and m.name != HIT_MOD]:
        ob.modifiers.remove(m)
    return True


def _keep_page(context, ob):
    """The tag's page stays up when Soft Body or Balloon turns a cloth into another of the three."""
    wm = context.window_manager
    s = getattr(wm, "b4d_am_subject", "")
    if s.startswith(f"OTAG:{ob.name}:"):
        k = s.rpartition(":")[2]
        now = key_of(ob)
        if k in KEYS and now and now != k:
            wm.b4d_am_subject = f"OTAG:{ob.name}:{now}"


# --- the tag's pages -------------------------------------------------------------------------------------------------
RIGID_TABS = [("BASIC", "Basic", ""), ("DYNAMICS", "Dynamics", ""), ("COLLIDER", "Collision", ""),
              ("MASS", "Mass", ""), ("FORCES", "Forces", ""), ("CACHE", "Cache", "")]
# Plastic Deformation is hidden: Blender can do none of its rows (they stay in SPEC, and _cloth_page draws them, for
# the day it can: put the tab back here)
CLOTH_TABS = [("BASIC", "Basic", ""), ("SURFACE", "Surface", ""), ("BALLOON", "Balloon", ""), ("SOFT", "Soft Body", ""),
              ("MIX", "Mix Animation", ""), ("CACHE", "Cache", ""), ("FORCES", "Forces", "")]
COLLIDER_TABS = [("BASIC", "Basic", ""), ("TAG", "Tag", "")]
TABS = [(i, n, d) for i, n, d in dict.fromkeys(RIGID_TABS + CLOTH_TABS + COLLIDER_TABS + [("ROPE", "Tag", "")])]


# Rows a Cloner's tag leaves out (its own Trigger stands in for Trigger; the rest have no meaning per clone, or cloth
# does not meet clone colliders)
CLONER_HIDE = {"trigger", "merge_level", "use_deformed", "k_side", "k_open", "k_thickness", "k_position"}
_cloner_page = [False]


def _row(col, b, name, show=True, active=True, indent=False, **kw):
    """One row as its spec says; a row Blender can't do is hidden (every row on the page does something; the hidden
    ones are listed in the mapping notes, and come back by setting ok on their spec)."""
    spec = SPEC[name]
    if not show or not spec[5] or (_cloner_page[0] and name in CLONER_HIDE):
        return None
    r = col.row()
    if indent:
        r = r.split(factor=0.06)
        r.label(text="")
        r = r.row()
    r.active = active
    if spec[2] == "S" and name.endswith("map") and b.id_data.vertex_groups:
        r.prop_search(b, name, b.id_data, "vertex_groups", text=spec[1])
    else:
        kw.setdefault("text", spec[1])
        r.prop(b, name, **kw)
    return r


def _heading(col, text, *names):
    """A section heading; given the section's rows, only when one of them is shown."""
    if names and not any((SPEC.get(n) or SCENE_SPEC[n])[5] for n in names):
        return
    col.separator()
    col.label(text=text)


def _greyed_button(col, text, icon="NONE"):
    """A button Blender can't do: hidden, like such rows (Remapping Curve, Convert to Alembic, Direction (Fields))."""


def _forces_rows(col, ob, b, mode_prop):
    _row(col, b, mode_prop)
    box = col.column(align=True)
    for n in forces_list(ob):
        r = box.row(align=True)
        r.label(text=n, icon="FORCE_WIND")
        op = r.operator("blenda4d.dyn_force", text="", icon="X", emboss=False)
        op.name, op.field, op.drop = ob.name, n, True
    box.operator_menu_enum("blenda4d.dyn_force_add", "field", text="Objects: Add", icon="ADD")


def _cache_rows(col, ob, b, rigid):
    _heading(col, "Cache")
    baked = _baked(ob, bpy.context.scene)
    r = col.row()                            # a read-out, shown at full strength
    r.label(text="Cache Mode: on, plays the kept frames" if baked else "Cache Mode: off, worked out as it plays",
            icon="CHECKBOX_HLT" if baked else "CHECKBOX_DEHLT")
    _row(col, b, "cache_location", show=not rigid)           # rigid bodies keep their frames in the scene file
    _row(col, b, "cache_path")
    _row(col, b, "cache_scale")
    r = col.row(align=True)
    r.operator("blenda4d.dyn_bake", text="Cache Object").what = "OBJECT"
    r.operator("blenda4d.dyn_bake", text="Cache Scene").what = "ALL"
    r = col.row(align=True)
    r.operator("blenda4d.dyn_bake", text="Clear Object Cache").what = "CLEAR_OBJECT"
    r.operator("blenda4d.dyn_bake", text="Clear Scene Cache").what = "CLEAR_ALL"
    _heading(col, "Playback", "cache_use_anim", "cache_offset", "cache_speed", "cache_mode")
    _row(col, b, "cache_use_anim")
    _row(col, b, "cache_frame", show=b.cache_use_anim)
    _row(col, b, "cache_offset")
    _row(col, b, "cache_speed")
    _row(col, b, "cache_mode")
    _greyed_button(col, "Remapping Curve")
    _greyed_button(col, "Convert Object Cache to Alembic")
    _greyed_button(col, "Convert Scene Cache to Alembic")


def _basic_rows(col, ob, b, key):
    r = col.row()                            # a read-out, shown at full strength
    from . import ropes
    r.label(text=f"Name: {(NEW_TAGS.get(key) or ropes.TAGS[key])[1]}")
    _row(col, b, "expose")
    _row(col, b, "priority")
    _row(col, b, "enabled")


def page(col, ob, key):
    cloner = is_cloner(ob)
    if cloner:
        key = "RIGID" if ob["b4d_dyn"] == "ACTIVE" else "COLLIDER"      # (its settings: moclone_dyn.adopt_old)
    elif ob.get("b4d_type") == "cloner":
        return
    if not cloner and not tagged(ob):                            # Blender's own rigid body or cloth: show it as ours from now on
        col.operator("blenda4d.dyn_adopt", text="Use the Full Settings", icon=NEW_TAGS.get(key, ("",) * 3)[2]
                     or "PHYSICS").name = ob.name
        return
    b, wm, sc = ob.b4d_body, bpy.context.window_manager, bpy.context.scene
    role = key if cloner else b.role
    from . import ropes
    tabs = {"RIGID": RIGID_TABS, "COLLIDER": COLLIDER_TABS, "ROPE": ropes.TABS}.get(role, CLOTH_TABS)
    tab = wm.b4d_dyn_tab if wm.b4d_dyn_tab in [t[0] for t in tabs] else "BASIC"
    grid = col.grid_flow(row_major=True, columns=4 if len(tabs) > 6 else len(tabs), even_columns=True, align=True)
    grid.use_property_split = False                       # tab buttons, not label + value rows
    for t, label, _d in tabs:                     # the page shown stays pressed even when it came from a tag
        if t == tab and wm.b4d_dyn_tab != t:          # whose pages are named otherwise
            grid.operator("blenda4d.dyn_tab", text=label, depress=True).tab = t
        else:
            grid.prop_enum(wm, "b4d_dyn_tab", t, text=label)
    col.separator()
    _cloner_page[0] = cloner
    try:
        _page_rows(col, ob, b, sc, tab, key, cloner, role)
    finally:
        _cloner_page[0] = False


def _page_rows(col, ob, b, sc, tab, key, cloner, role):
    if tab == "BASIC":
        _basic_rows(col, ob, b, key)
    elif role == "ROPE":
        from . import ropes
        ropes.page_rows(col, ob, b, sc, tab)
    elif role == "COLLIDER":
        _row(col, b, "enabled", text="Use Collider")
        _row(col, b, "k_shape")
        _row(col, b, "k_accuracy", show=b.k_shape == "HULL")
        _row(col, b, "k_bounce")
        _row(col, b, "k_friction")
        _row(col, b, "k_sticky")
        _row(col, b, "k_side")
        if b.k_shape == "MESH" and not cloner:      # its rows are for a mesh shape, and cloth meets no clone
            _heading(col, "Preprocess")
        _row(col, b, "k_open", show=b.k_shape == "MESH")
        _row(col, b, "k_thickness", show=b.k_shape == "MESH", active=b.k_open != "OFF")
        _row(col, b, "k_position", show=b.k_shape == "MESH", active=b.k_open != "OFF")
        _row(col, b, "k_liquid_only", show=b.k_shape == "MESH")
        _heading(col, "Exclude Polygons", "k_draw_exclude")        # its Set / Clear / Show buttons: hidden too
        _row(col, b, "k_draw_exclude")
    elif role == "RIGID":
        _rigid_page(col, ob, b, sc, tab, cloner)
    else:
        _cloth_page(col, ob, b, sc, tab)


def _rigid_page(col, ob, b, sc, tab, cloner=False):
    if tab == "DYNAMICS":
        if cloner:                                # the clones' Trigger, with the field-driven starts
            from . import moclone_dyn
            moclone_dyn.trigger_rows(col, ob)
        _row(col, b, "trigger")
        _row(col, b, "trigger_speed", show=b.trigger == "COLLISION")
        _heading(col, "Custom Initial Velocity")
        _row(col, b, "use_velocity")
        for n in ("local_velocity", "direction", "speed", "shoot_at"):
            _row(col, b, n, indent=True, active=b.use_velocity and (n == "shoot_at" or b.shoot_at is None
                                                                    or n == "speed"))
        _row(col, b, "use_spin")
        for n in ("local_spin", "spin_axis", "spin_speed"):
            _row(col, b, n, indent=True, active=b.use_spin)
        _row(col, b, "draw")
        _heading(col, "Deactivation")
        for n in ("sleep_linear", "sleep_angular", "sleep_strength", "sleep_timer"):
            _row(col, b, n)
        _heading(col, "Damping")
        _row(col, b, "damping_override")
        _row(col, b, "linear_damping", active=b.damping_override)
        _row(col, b, "angular_damping", active=b.damping_override)
        if cloner:
            return
        _heading(col, "Init State")
        col.label(text=f"Init State: {'Set' if ob.get('b4d_dyn_initial') is not None else 'Not set'}")
        r = col.row(align=True)
        r.operator("blenda4d.dyn_initial", text="Set").clear = False
        r.operator("blenda4d.dyn_initial", text="Clear").clear = True
        _row(col, b, "init_velocity")
    elif tab == "COLLIDER":
        for n in ("friction", "bounce", "stickiness", "search_radius"):
            _row(col, b, n)
        _row(col, b, "shape")
        _row(col, b, "mesh_margin", show=b.shape == "MESH")
        _row(col, b, "side", show=b.shape == "MESH")
        _row(col, b, "accuracy", show=b.shape in ("AUTO", "HULL"))
        _row(col, b, "merge_level")
        _row(col, b, "use_deformed")
    elif tab == "MASS":
        _row(col, b, "mass_use")
        _row(col, b, "mass", show=b.mass_use == "MASS")
        _row(col, b, "density", show=b.mass_use == "DENSITY")
        _row(col, b, "rotational_mass")
        _row(col, b, "hollow")
        _row(col, b, "custom_center")
        _row(col, b, "center", indent=True, show=b.custom_center)
        r = col.row()                            # a read-out, shown at full strength
        if cloner:
            from . import moclone_dyn
            bs = moclone_dyn.bodies(ob)
            if bs:
                r.label(text=f"Mass now: {mass_of(bs[0], sc, b):,.2f} kg a clone")
        else:
            r.label(text=f"Mass now: {mass_of(ob, sc):,.2f} kg")
    elif tab == "FORCES":
        _row(col, b, "follow_pos")
        _row(col, b, "follow_pos_damp", indent=True)
        _row(col, b, "follow_pos_recoil", indent=True)
        _row(col, b, "follow_rot")
        _row(col, b, "follow_rot_damp", indent=True)
        _row(col, b, "follow_rot_recoil", indent=True)
        _heading(col, "Aerodynamics")
        _row(col, b, "drag")
        _row(col, b, "lift")
        col.separator()
        _forces_rows(col, ob, b, "use_forces")
        _row(col, b, "fluid_push")
    elif tab == "CACHE":
        _cache_rows(col, ob, b, True)


def _cloth_page(col, ob, b, sc, tab):
    if tab == "SURFACE":
        for n in ("bendiness", "bend_map", "stretchiness", "stretch_map", "c_bounce", "c_friction", "c_friction_map",
                  "c_sticky", "thickness", "thick_map", "target", "target_map", "target_min", "c_mass", "mass_map",
                  "mass_min", "c_side", "diagonals"):
            _row(col, b, n, indent=n.endswith("map"), active=n != "target_min" or bool(b.target_map))
        _heading(col, "Damping")
        _row(col, b, "c_damp_override")
        for n in ("c_damp", "c_damp_map", "c_damp_min"):
            _row(col, b, n, indent=n.endswith("map"), active=b.c_damp_override)
        _heading(col, "Tearing", "tear")
        _row(col, b, "tear")
        for n in ("tear_past", "tear_map", "tear_min", "tear_guide"):
            _row(col, b, n, indent=n.endswith("map"), active=b.tear)
    elif tab == "SOFT":
        _row(col, b, "soft_body")
        on = b.soft_body
        for n in ("pole_draw", "softness", "soft_map", "pole_target", "pole_target_map", "pole_target_min"):
            _row(col, b, n, indent=n.endswith("map"), active=on)
        _heading(col, "Tearing", "pole_tear")
        _row(col, b, "pole_tear", active=on)
        for n in ("pole_tear_dir", "pole_tear_past", "pole_tear_map", "pole_tear_min"):
            _row(col, b, n, indent=n.endswith("map"), active=on and b.pole_tear)
        _heading(col, "Create")
        r = col.row()
        r.active = on
        r.operator("blenda4d.dyn_refresh", text="Refresh")
        for n in ("max_poles", "max_poles_map", "pole_min", "pole_min_map", "pole_max", "pole_max_map", "spread",
                  "spread_map", "pole_density", "pole_density_map", "shoot_side", "hit_side", "pole_seed"):
            _row(col, b, n, indent=n.endswith("map"), active=on)
        _greyed_button(col, "Direction (Fields)")
    elif tab == "FORCES":
        _row(col, b, "c_drag")
        _row(col, b, "c_lift")
        col.separator()
        _forces_rows(col, ob, b, "c_use_forces")
        _row(col, b, "c_fluid_push")
    elif tab == "MIX":
        _row(col, b, "pins")
        for n in ("influence", "pin_map", "pin_map_scale"):
            _row(col, b, n, indent=n.endswith("map"), active=b.pins)
        _row(col, b, "pull")
        for n in ("pull_strength", "pull_map", "pull_map_scale"):
            _row(col, b, n, indent=n.endswith("map"), active=b.pull)
        _row(col, b, "follow_shape")
    elif tab == "PLASTIC":
        for grp in ("bend", "stretch"):
            _row(col, b, f"{grp}_deform")
            for n in (f"{grp}_past", f"{grp}_past_map", f"{grp}_strength", f"{grp}_strength_map", f"{grp}_hard",
                      f"{grp}_hard_map"):
                _row(col, b, n, indent=True)
        _heading(col, "Soft Body Pole Deformation", "pole_deform")
        _row(col, b, "pole_deform")
        for n in ("pole_deform_dir", "pole_past", "pole_past_map", "pole_strength", "pole_strength_map",
                  "pole_hard", "pole_hard_map"):
            _row(col, b, n, indent=True)
    elif tab == "BALLOON":
        _row(col, b, "balloon")
        for n in ("overpressure", "expansion", "pressure_map", "stretch_influence"):
            _row(col, b, n, active=b.balloon)
    elif tab == "CACHE":
        _cache_rows(col, ob, b, False)


def _baked(ob, scene):
    m = ob.modifiers.get(SOFT_MOD)
    if m is not None and m.type == "CLOTH":
        return m.point_cache.is_baked
    w = scene.rigidbody_world
    return bool(w and w.point_cache.is_baked)


# --- the project's Simulation settings: the page -------------------------------------------------------------------
def _world_changed(self, context):
    sc = context.scene
    if _busy[0]:
        return
    sync_world(sc)
    for ob in sc.objects:
        if tagged(ob):
            sync(ob, sc)
        elif is_cloner(ob):
            from . import moclone_dyn
            moclone_dyn.refresh(ob)


_SCENE = [
    # (name, label, kind, default, options, ok, description[, min, max])
    ("b4d_dyn_device", "Device", "E", "CPU", [("CPU", "CPU", ""), ("GPU", "GPU", "")], False,
     "What works the simulation out"),
    ("b4d_dyn_gravity", "Gravity", "F", 0.0, None, True,
     "A pull straight down for every body, on top of the Gravity objects' (m/s per second; Gravity in Blender)"),
    ("b4d_dyn_air", "Air Density", "F", 1.0, None, True, "How thick the air is: scales every body's Drag; 0: none"),
    ("b4d_dyn_time_scale", "Time Scale", "F", 1.0, None, True,
     "1: real time; below 1 slow motion (Speed in Blender)"),
    ("b4d_dyn_scale", "Scene Scale", "L", 1.0, None, False, "The size the simulation is tuned for"),
    ("b4d_dyn_before_gen", "Simulate Before Generators", "B", False, None, False,
     "Work it out before generators, so nothing lags a frame"),
    ("b4d_dyn_project_range", "Project Frame Range", "B", True, None, True,
     "Simulate over the project's frames (off: Start Frame to End Frame)"),
    ("b4d_dyn_start", "Start Frame", "I", 1, None, True, "The first frame simulated"),
    ("b4d_dyn_end", "End Frame", "I", 250, None, True, "The last frame simulated"),
    ("b4d_dyn_steps", "Substeps", "I", 5, None, True,
     "Steps in each frame: more for fast or small bodies and firmer cloth (Substeps and Quality in Blender)",
     1, 200),
    ("b4d_dyn_iterations", "Iterations", "I", 10, None, True,
     "How often each step settles its contacts: stacks hold firmer (Solver Iterations in Blender)", 0, 1000),
    ("b4d_dyn_smoothing", "Smoothing Iterations", "I", 0, None, False, "Extra passes that calm jitter", 0, 1000),
    ("b4d_dyn_damping", "Damping", "P", 2.0, None, True, "Speed every body loses as it moves (Damping in Blender)"),
    ("b4d_dyn_vclamp", "Velocity Clamp", "E", "OFF",
     [("OFF", "Off", ""), ("SCENE", "Scene Scaling", ""), ("ABSOLUTE", "Absolute", ""),
      ("RADIUS", "Collision Radius", "")], False, "Caps how fast points may move"),
    ("b4d_dyn_aclamp", "Acceleration Clamp", "E", "OFF", [("OFF", "Off", ""), ("SCENE", "Scene Scaling", "")], False,
     "Caps how sharply points may speed up"),
    ("b4d_dyn_passes", "Passes", "I", 1, None, True,
     "Collision checks in each frame; 0: cloth only meets colliders, never itself (Collision Quality in Blender)",
     0, 1000),
    ("b4d_dyn_extra", "Extra Iterations", "I", 0, None, False, "More settling of contacts already found", 0, 100),
    ("b4d_dyn_end_pass", "End Frame Pass", "I", 0, None, False, "One more collision check as each frame ends", 0, 10),
    ("b4d_dyn_restrict", "Restrict Movement On Contacts", "B", False, None, False,
     "Stop moves that would go through something"),
    ("b4d_dyn_priority", "Collision Priority", "E", "NONE",
     [("NONE", "None", ""), ("COLLIDERS", "Collision Objects", ""), ("DYNAMIC", "Dynamic Objects", "")], False,
     "Which contacts win when they disagree"),
    ("b4d_dyn_noise", "Collision Noise", "P", 0.0, None, True,
     "Every contact a little different, so alike bodies part ways"),
    ("b4d_dyn_show", "Enable", "B", False, None, True, "Draw the simulation's helpers"),
    ("b4d_dyn_show_particles", "Particles", "B", False, None, False, "Draw every simulated point"),
    ("b4d_dyn_show_radius", "Collision Radius", "B", False, None, False, "Draw each point's reach"),
    ("b4d_dyn_show_ropes", "Rope Orientations", "B", False, None, False, "Draw rope segments"),
    ("b4d_dyn_show_stretch", "Stretch Constraints", "B", False, None, False, "Draw edge springs"),
    ("b4d_dyn_show_bend", "Bend Constraints", "B", False, None, False, "Draw fold springs"),
    ("b4d_dyn_show_poles", "Pole Constraints", "B", False, None, False, "Draw Soft Body poles"),
    ("b4d_dyn_show_connectors", "Connectors", "B", False, None, False, "Draw connectors"),
    ("b4d_dyn_show_centers", "Rigid Body Centers", "B", False, None, True, "Draw each body's centre (its axes)"),
    ("b4d_dyn_show_shapes", "Rigid Body Shapes", "B", False, None, True,
     "Draw each body's collision shape (Bounds in Blender)"),
]
SCENE_SPEC = {r[0]: r for r in _SCENE}
SIM_TABS = [("SCENE", "Scene", ""), ("SIMULATION", "Simulation", ""), ("PARTICLES", "Particles", ""),
            ("FLUID", "Fluid", "")]


def _scene_prop(r):
    name, label, kind, default, options, ok, desc = r[:7]
    kw = dict(name=label, description=desc + ("" if ok else "." + NA), update=_world_changed)
    if kind == "E":
        kw.update(items=options, default=default)
    elif kind == "P":
        kw.update(default=default, subtype="PERCENTAGE", min=0.0, soft_max=100.0)
    elif kind == "L":
        kw.update(default=default, unit="LENGTH", min=0.0)
    else:
        kw.update(default=default)
    if kind == "I":
        kw.update(min=r[7] if len(r) > 7 else 0, max=r[8] if len(r) > 8 else 2 ** 31 - 1)
    if kind == "F":
        kw.update(min=0.0)
    return getattr(bpy.props, _KIND[kind])(**kw)


def _srow(col, sc, name, show=True, active=True, indent=False):
    if not show or not SCENE_SPEC[name][5]:                # Blender can't do it: hidden, as on the tags
        return
    r = col.row()
    if indent:
        r = r.split(factor=0.06)
        r.label(text="")
        r = r.row()
    r.active = active
    r.prop(sc, name)


def page_project(layout, context):
    """The Simulation part of the Project page (nothing selected): the Scene and Simulation tabs."""
    sc = context.scene
    if not hasattr(sc, "b4d_dyn_steps"):
        return False
    wm = context.window_manager
    c = layout.column()
    c.use_property_split = True
    c.separator()
    c.label(text="Simulation")
    r = c.row(align=True)
    r.use_property_split = False
    r.prop(wm, "b4d_sim_tab", expand=True)
    c.separator()
    if wm.b4d_sim_tab == "SCENE":
        _srow(c, sc, "b4d_dyn_device")
        _srow(c, sc, "b4d_dyn_gravity")
        n = len(gravities(sc))
        r = c.row()                            # a read-out, shown at full strength
        r.label(text=f"Plus {n} Gravity object{'s' if n != 1 else ''}" if n else
                "No Gravity object (Create > Particles > Gravity)", icon="FORCE_FORCE")
        for n in ("b4d_dyn_air", "b4d_dyn_time_scale", "b4d_dyn_scale", "b4d_dyn_before_gen",
                  "b4d_dyn_project_range"):
            _srow(c, sc, n)
        _srow(c, sc, "b4d_dyn_start", active=not sc.b4d_dyn_project_range)
        _srow(c, sc, "b4d_dyn_end", active=not sc.b4d_dyn_project_range)
        _heading(c, "Elements")
        els = [o for o in sc.objects if tagged(o)]
        for o in els[:12]:
            c.label(text=f"{o.name}: {NEW_TAGS[key_of(o)][1]}", icon=NEW_TAGS[key_of(o)][2])
        if len(els) > 12:
            c.label(text=f"and {len(els) - 12} more")
        if not els:
            c.label(text="No simulation tags in the scene")
        _heading(c, "Forces")
        fs = [o for o in sc.objects if (o.field is not None and o.field.type != "NONE" and not o.get("b4d_internal"))
              or o.get("b4d_type") == GRAVITY]
        for o in fs[:12]:
            c.label(text=o.name, icon="FORCE_FORCE")
        if not fs:
            c.label(text="No forces in the scene")
        _heading(c, "Cache")
        r = c.row(align=True)
        r.operator("blenda4d.dyn_bake", text="Cache Scene").what = "ALL"
        r.operator("blenda4d.dyn_bake", text="Clear Scene Cache").what = "CLEAR_ALL"
    elif wm.b4d_sim_tab == "FLUID":                    # smoke, fire and liquid: the Fluid Domain's own rows
        from . import fluids
        fluids.draw_sim_tab(c, context)
    elif wm.b4d_sim_tab == "PARTICLES":                # the particles' rows, drawn by Particles
        from . import particles
        particles.draw_sim_tab(c, context)
    else:
        for n in ("b4d_dyn_steps", "b4d_dyn_iterations", "b4d_dyn_smoothing", "b4d_dyn_damping", "b4d_dyn_vclamp",
                  "b4d_dyn_aclamp"):
            _srow(c, sc, n)
        _heading(c, "Collisions", "b4d_dyn_passes", "b4d_dyn_noise")
        for n in ("b4d_dyn_passes", "b4d_dyn_extra", "b4d_dyn_end_pass", "b4d_dyn_restrict", "b4d_dyn_priority",
                  "b4d_dyn_noise"):
            _srow(c, sc, n)
        _heading(c, "Draw")
        _srow(c, sc, "b4d_dyn_show")
        for n in ("b4d_dyn_show_particles", "b4d_dyn_show_radius", "b4d_dyn_show_ropes", "b4d_dyn_show_stretch",
                  "b4d_dyn_show_bend", "b4d_dyn_show_poles", "b4d_dyn_show_connectors", "b4d_dyn_show_centers",
                  "b4d_dyn_show_shapes"):
            _srow(c, sc, n, active=sc.b4d_dyn_show, indent=True)
    return True


# --- operators -------------------------------------------------------------------------------------------------------
class BLENDA4D_OT_dyn_bake(bpy.types.Operator):
    """Keep the simulation's frames so it plays (and renders) from them, or throw them away"""
    bl_idname = "blenda4d.dyn_bake"
    bl_label = "Cache Simulation"
    bl_options = {"REGISTER"}
    what: bpy.props.EnumProperty(items=[("ALL", "Cache Scene", ""), ("CLEAR_ALL", "Clear Scene Cache", ""),
                                        ("OBJECT", "Cache Object", ""), ("CLEAR_OBJECT", "Clear Object Cache", "")],
                                 options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        return {"ALL": "Work every simulation in the scene out and keep its frames (Bake All Dynamics in Blender)",
                "CLEAR_ALL": "Throw every kept frame away, so the simulation is worked out again as it plays",
                "OBJECT": "Keep this one's frames (Blender keeps every rigid body's frames together)",
                "CLEAR_OBJECT": "Throw this one's kept frames away"}.get(props.what, "")

    def execute(self, context):
        sc = context.scene
        sync_world(sc)
        ob = context.object
        m = ob.modifiers.get(SOFT_MOD) if ob is not None and self.what in ("OBJECT", "CLEAR_OBJECT") else None
        frame = sc.frame_current
        if self.what in ("OBJECT", "CLEAR_OBJECT") and (m is None or m.type != "CLOTH"):
            w = sc.rigidbody_world
            if w is None:
                return {"CANCELLED"}
            with context.temp_override(point_cache=w.point_cache):
                bpy.ops.ptcache.bake(bake=True) if self.what == "OBJECT" else bpy.ops.ptcache.free_bake()
        elif self.what == "ALL":
            bpy.ops.ptcache.bake_all(bake=True)
        elif self.what == "CLEAR_ALL":
            bpy.ops.ptcache.free_bake_all()
        else:
            with context.temp_override(point_cache=m.point_cache):
                bpy.ops.ptcache.bake(bake=True) if self.what == "OBJECT" else bpy.ops.ptcache.free_bake()
        sc.frame_set(frame)
        return {"FINISHED"}


class BLENDA4D_OT_dyn_initial(bpy.types.Operator):
    """Set: the selected bodies start where the simulation has them now (a stack that has settled, say).
    Clear: back to where they started before"""
    bl_idname = "blenda4d.dyn_initial"
    bl_label = "Init State"
    bl_options = {"REGISTER", "UNDO"}
    clear: bpy.props.BoolProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        sc = context.scene
        obs = [o for o in context.selected_objects if tagged(o)]
        for o in obs:
            if self.clear:
                old = o.get("b4d_dyn_initial")
                if old is not None:
                    o.matrix_basis = Matrix([list(old[i * 4:i * 4 + 4]) for i in range(4)])
                    del o["b4d_dyn_initial"]
            elif o.get("b4d_dyn_initial") is None:
                o["b4d_dyn_initial"] = [v for r in o.matrix_basis for v in r]
        if obs and not self.clear:                        # the place the simulation has them now becomes their own
            with context.temp_override(selected_objects=obs, selected_editable_objects=obs, active_object=obs[0],
                                       object=obs[0]):
                bpy.ops.object.visual_transform_apply()
        for o in obs:
            sync(o, sc)
        sc.frame_set(sc.frame_start)
        return {"FINISHED"}


class BLENDA4D_OT_dyn_adopt(bpy.types.Operator):
    """Show this with the tag's full settings (a rigid body keeps its mass, bounciness and friction)"""
    bl_idname = "blenda4d.dyn_adopt"
    bl_label = "Use the Full Settings"
    bl_options = {"REGISTER", "UNDO"}
    name: bpy.props.StringProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        ob = bpy.data.objects.get(self.name)
        if ob is None:
            return {"CANCELLED"}
        b = ob.b4d_body
        rb = ob.rigid_body
        _busy[0] = True
        if rb is not None:
            key = key_of(ob)
            b.bounce, b.friction, b.mass_use, b.mass = rb.restitution, rb.friction, "MASS", rb.mass
            b.k_bounce, b.k_friction = rb.restitution, rb.friction
        elif _plain_cloth(ob):
            key = "CLOTH"
            for m in _plain_cloth(ob):
                ob.modifiers.remove(m)
        else:
            _busy[0] = False
            return {"CANCELLED"}
        b.tagged = True
        _preset(b, key)
        _busy[0] = False
        sync(ob, context.scene)
        return {"FINISHED"}


class BLENDA4D_OT_dyn_refresh(bpy.types.Operator):
    """Build the poles again after the shape or the maps changed"""
    bl_idname = "blenda4d.dyn_refresh"
    bl_label = "Refresh"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        ob = context.object
        if not tagged(ob):
            return {"CANCELLED"}
        sync(ob, context.scene)
        return {"FINISHED"}


class BLENDA4D_OT_dyn_unavailable(bpy.types.Operator):
    """Blender's physics can't do this yet"""
    bl_idname = "blenda4d.dyn_unavailable"
    bl_label = "Not Available"

    @classmethod
    def poll(cls, context):
        return False

    def execute(self, context):
        return {"CANCELLED"}


class BLENDA4D_OT_dyn_tab(bpy.types.Operator):
    """Show this page of the tag"""
    bl_idname = "blenda4d.dyn_tab"
    bl_label = "Page"
    tab: bpy.props.StringProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        context.window_manager.b4d_dyn_tab = self.tab
        return {"FINISHED"}


def _field_items(self, context):
    ob = context.object
    have = set(forces_list(ob)) if tagged(ob) else set()
    out = [(o.name, o.name, "") for o in context.scene.objects
           if o.field is not None and o.field.type != "NONE" and not o.get("b4d_internal") and o.name not in have]
    return out or [("", "No force fields in the scene", "")]


class BLENDA4D_OT_dyn_force(bpy.types.Operator):
    """Take this force out of the list"""
    bl_idname = "blenda4d.dyn_force"
    bl_label = "Force List"
    bl_options = {"REGISTER", "UNDO"}
    name: bpy.props.StringProperty(options={"SKIP_SAVE"})
    field: bpy.props.StringProperty(options={"SKIP_SAVE"})
    drop: bpy.props.BoolProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        ob = bpy.data.objects.get(self.name)
        if not tagged(ob):
            return {"CANCELLED"}
        names = forces_list(ob)
        if self.drop and self.field in names:
            names.remove(self.field)
        elif not self.drop and self.field and self.field not in names:
            names.append(self.field)
        ob.b4d_body.forces = "\n".join(names)
        sync(ob, context.scene)
        return {"FINISHED"}


class BLENDA4D_OT_dyn_force_add(bpy.types.Operator):
    """Put a force from the scene in the list"""
    bl_idname = "blenda4d.dyn_force_add"
    bl_label = "Add Force"
    bl_options = {"REGISTER", "UNDO"}
    field: bpy.props.EnumProperty(items=_field_items)

    def execute(self, context):
        ob = context.object
        if not self.field or not tagged(ob):
            return {"CANCELLED"}
        return bpy.ops.blenda4d.dyn_force(name=ob.name, field=self.field, drop=False)


# --- registration ----------------------------------------------------------------------------------------------------
NEW_TAGS = {"RIGID": ("Simulation", "Rigid Body", "RIGID_BODY", "Rigid body, active"),
            "CLOTH": ("Simulation", "Cloth", "MOD_CLOTH", "Cloth modifier"),
            "SOFT": ("Simulation", "Soft Body", "MOD_SOFT", "Cloth modifier with internal springs"),
            "BALLOON": ("Simulation", "Balloon", "MESH_UVSPHERE", "Cloth modifier with pressure"),
            "COLLIDER": ("Simulation", "Collider", "RIGID_BODY_CONSTRAINT", "Rigid body, passive and animated")}
ROPE_ORDER = ("ROPE", "ROPE_BELT", "CLOTH_BELT")   # ropes.py: shown right after Collider
_saved_tags = {}

classes = (B4DBody, BLENDA4D_OT_dyn_bake, BLENDA4D_OT_dyn_initial, BLENDA4D_OT_dyn_adopt, BLENDA4D_OT_dyn_refresh,
           BLENDA4D_OT_dyn_unavailable, BLENDA4D_OT_dyn_tab, BLENDA4D_OT_dyn_force, BLENDA4D_OT_dyn_force_add)


@bpy.app.handlers.persistent
def _on_update(scene, depsgraph=None):
    """A Gravity object added, turned, changed or deleted: the bodies' gravity follows. Only in a scene Blenda's
    dynamics own (a Blenda body, a Gravity object or the project Gravity): a plain Blender rigid-body scene keeps the
    gravity it was given."""
    if _busy[0] or not owns_gravity(scene):
        return
    g = gravity_vector(scene)
    if (Vector(scene.gravity) - g).length > 1e-6 or not scene.use_gravity:
        _busy[0] = True
        try:
            sync_gravity(scene)
            _restart(scene)
        finally:
            _busy[0] = False


@bpy.app.handlers.persistent
def _on_load(*_args):
    for sc in bpy.data.scenes:
        for ob in sc.objects:
            if tagged(ob):
                _sync_view(ob, ob.b4d_body, sc)


# --- Draw (Dynamics tab): the launch speed as an arrow, at the start frame -----------------------------------------------
_handle = [None]


def launches(scene):
    """[(from, to)] in the world: each body with Custom Initial Velocity and Draw on, an arrow a quarter second long."""
    if scene.frame_current != frame_range(scene)[0]:
        return []
    out = []
    for ob in scene.objects:
        if tagged(ob):
            b, obs = ob.b4d_body, [ob]
        elif is_cloner(ob) and ob.get("b4d_dyn") == "ACTIVE":
            from . import moclone_dyn
            b, obs = ob.b4d_body, moclone_dyn.bodies(ob)[:500]
        else:
            continue
        if b.role != "RIGID" or not (b.enabled and b.use_velocity and b.draw):
            continue
        for o in obs:
            p = o.matrix_world.translation
            out.append((p.copy(), p + launch_vector(o, None, b) * 0.25))
    return out


def _draw_launch():
    import gpu
    from gpu_extras.batch import batch_for_shader
    ctx = bpy.context
    if ctx.scene is None:
        return
    lines = launches(ctx.scene)
    if not lines:
        return
    pts = []
    for a, z in lines:
        pts += [a, z]
        d = z - a
        if d.length > 1e-6:                              # two barbs at the tip
            side = d.cross(Vector((0.0, 0.0, 1.0)))
            if side.length < 1e-6:
                side = d.cross(Vector((1.0, 0.0, 0.0)))
            side = side.normalized() * d.length * 0.12
            for s_ in (side, -side):
                pts += [z, z - d * 0.2 + s_]
    sh = gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR")
    batch = batch_for_shader(sh, "LINES", {"pos": [tuple(p) for p in pts]})
    gpu.state.blend_set("ALPHA")
    sh.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
    sh.uniform_float("lineWidth", 2.0)
    sh.uniform_float("color", (1.0, 0.8, 0.1, 1.0))
    batch.draw(sh)
    gpu.state.blend_set("NONE")


def register():
    from . import om_menu, tag_pages
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Object.b4d_body = bpy.props.PointerProperty(type=B4DBody)
    for r in _SCENE:
        setattr(bpy.types.Scene, r[0], _scene_prop(r))
    WM = bpy.types.WindowManager
    WM.b4d_dyn_tab = bpy.props.EnumProperty(items=TABS, default="BASIC", options={"SKIP_SAVE"}, name="Page",
                                            description="The page of the tag's settings that is shown")
    WM.b4d_sim_tab = bpy.props.EnumProperty(items=SIM_TABS, default="SCENE", options={"SKIP_SAVE"}, name="Page",
                                            description="The page of the project's Simulation settings that is shown")
    _saved_tags.clear()
    _saved_tags.update(om_menu.TAGS)
    tags = {}
    for k, t in _saved_tags.items():              # the simulation tags in their menu order, before Cloth Collider
        if k in NEW_TAGS:
            continue
        if k == "COLLISION":
            tags.update(NEW_TAGS)
        tags[k] = t
    for k in NEW_TAGS:
        tags.setdefault(k, NEW_TAGS[k])
    from . import ropes
    ordered = {}
    for k, t in tags.items():                     # Rope, Cloth Belt and Rope Belt right after Collider
        ordered[k] = t
        if k == "COLLIDER":
            ordered.update({r: ropes.TAGS[r] for r in ROPE_ORDER})
    om_menu.TAGS.clear()
    om_menu.TAGS.update(ordered)
    for k in KEYS:
        om_menu.HOOKS[k] = (has, add, remove)
        tag_pages.EXTRA_PAGES[k] = (lambda k: lambda col, ob: page(col, ob, k))(k)
    for k in ROPE_ORDER:
        om_menu.HOOKS[k] = (ropes.has, ropes.add, ropes.remove)
    tag_pages.EXTRA_PAGES[ropes.KEY] = lambda col, ob: page(col, ob, ropes.KEY)
    for k in (ropes.BELT, ropes.CLOTH_BELT):
        tag_pages.EXTRA_PAGES[k] = (lambda k: lambda col, ob: ropes._belt_page(col, ob, k))(k)
    ropes.register()
    om_menu.HOOKS["COLLISION"] = (_collision_has, _collision_add, _collision_remove)
    if _on_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load)
    if _on_update not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_update)
    from . import dynamics_presets
    dynamics_presets.register()
    if _handle[0] is None and not bpy.app.background:
        _handle[0] = bpy.types.SpaceView3D.draw_handler_add(_draw_launch, (), "WINDOW", "POST_VIEW")


def unregister():
    from . import dynamics_presets, om_menu, ropes, tag_pages
    ropes.unregister()
    for k in ROPE_ORDER:
        om_menu.HOOKS.pop(k, None)
        tag_pages.EXTRA_PAGES.pop(k, None)
    dynamics_presets.unregister()
    if _handle[0] is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handle[0], "WINDOW")
        _handle[0] = None
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    if _on_update in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_update)
    for k in KEYS + ("COLLISION",):
        om_menu.HOOKS.pop(k, None)
        tag_pages.EXTRA_PAGES.pop(k, None)
    if _saved_tags:
        om_menu.TAGS.clear()
        om_menu.TAGS.update(_saved_tags)
    for r in _SCENE:
        if hasattr(bpy.types.Scene, r[0]):
            delattr(bpy.types.Scene, r[0])
    for n in ("b4d_dyn_tab", "b4d_sim_tab"):
        if hasattr(bpy.types.WindowManager, n):
            delattr(bpy.types.WindowManager, n)
    if hasattr(bpy.types.Object, "b4d_body"):
        del bpy.types.Object.b4d_body
    for c in reversed(classes):
        bpy.utils.unregister_class(c)

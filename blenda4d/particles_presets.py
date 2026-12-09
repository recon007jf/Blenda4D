# SPDX-License-Identifier: GPL-3.0-or-later
"""Particle presets: ready-made effects that come in from the Asset Browser's Presets tab in one drag.

Each preset builds one top object (a Particle Effect) holding everything it needs: its emitter, its Particle Group
(with the forces and mappers that belong to it) and, for effects that aim, a Target. The top object's page shows only
the few controls that matter for that effect, each one a real setting of a part below it, so the parts' own pages
stay in step and Variations record them.

Dropped onto a model, an effect is attached to it there: its emitter rides along with the model (a Child Of
constraint), while the particles it has made stay where they were born. Attach To on its page does the same later."""
import math
import os

import bpy

from . import kinds

KIND = "pt_effect"
LABEL = "Particle Effect"
ICON = "PARTICLES"
FOLDER = "Presets/Particles"
FOLDERS = (FOLDER, "Presets/Smoke & Fire", "Presets/Liquids")   # a preset's "folder", else FOLDER
OTHERS = ("fluid_presets", "jet_fire_presets", "streak_presets", "fractal_presets", "nebula_presets")
# Other preset modules shown with these: rows(), find(), place(), PRESETS and FOLDER each. A module not written yet is
# skipped (the 1.0 extras: jet fire, light streaks, fractals, nebulae).


def _others():
    import importlib
    out = []
    for name in OTHERS:
        try:
            out.append(importlib.import_module("." + name, __package__))
        except ImportError:
            pass
    return out


def folders():
    """Every Asset Browser folder the presets go in, these and the other modules'."""
    out = list(FOLDERS)
    for m in _others():
        f = getattr(m, "FOLDER", None)
        if f and f not in out:
            out.append(f)
    return out
LIBRARY = "@presets"
TYPE = "presets"
PREVIEWS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "presets")


# --- the presets --------------------------------------------------------------------------------------------------
# controls: (role of the part, its setting, the label on the top object's page); a role of "" is the top object.
# A row of None draws a small gap.

_BLAST_CONTROLS = [("", "b4d_fx_attach", "Attach To"), None,
                   ("source", "b4d_pe_start", "Detonation Frame"), ("source", "b4d_pe_count", "Amount"),
                   ("source", "b4d_pe_speed", "Blast Speed"), ("drag", "b4d_pf_friction", "Air Drag"),
                   ("rise", "b4d_pf_accel", "Rise"), ("swirl", "b4d_pf_strength", "Billows"),
                   ("source", "b4d_pe_life", "Duration"), None,
                   ("group", "b4d_pg_density", "Density"), ("spread", "b4d_pm_upper", "Swell"),
                   ("fire", "b4d_pm_upper", "Fire Glow"), ("heat", "@ramp", "Color over Life"), None,
                   ("group", "b4d_pg_vol_view", "Show in Viewport")]

_FLOW, _DOM = "@flow.", "@domain."                    # a setting of the part's Fluid Flow / Fluid Domain (fluids.py)

PRESETS = {
    "tracer_fire": {
        "name": "Tracer Fire",
        "description": "Glowing tracer rounds that fly at a target. Drop it on your model to attach it there; move "
                       "the Target, or pick something to aim at",
        "tags": ("weapon", "laser", "blaster", "gun", "bullets", "streaks"),
        "controls": [("", "b4d_fx_attach", "Attach To"), ("", "b4d_fx_aim", "Aim At"), None,
                     ("source", "b4d_pe_rate", "Rounds per Second"), ("source", "b4d_pe_speed", "Speed"),
                     ("source", "b4d_pe_spread", "Spread"), ("source", "b4d_pe_life", "Flight Time"), None,
                     ("group", "b4d_pg_core", "Core Color"), ("group", "b4d_pg_glow_color", "Glow Color"),
                     ("group", "b4d_pg_glow", "Glow"), ("group", "b4d_pg_length", "Length"),
                     ("group", "b4d_pg_size", "Thickness")],
    },
    "rocket_smoke": {
        "name": "Rocket Smoke Trail",
        "description": "Billowing smoke from a rocket's exhaust, hot and bright at the nozzle, then grey and spreading. "
                       "Drop it on your rocket to attach it there",
        "tags": ("smoke", "rocket", "missile", "exhaust", "trail", "launch"),
        "controls": [("", "b4d_fx_attach", "Attach To"), None,
                     ("source", "b4d_pe_rate", "Amount"), ("source", "b4d_pe_speed", "Exhaust Speed"),
                     ("source", "b4d_pe_spread", "Spread"), ("source", "b4d_pe_pradius", "Puff Size"),
                     ("source", "b4d_pe_life", "Trail Length"), None,
                     ("group", "b4d_pg_density", "Density"), ("spread", "b4d_pm_upper", "Billow Size"),
                     ("swirl", "b4d_pf_strength", "Turbulence"), ("drag", "b4d_pf_friction", "Air Drag"), ("fire", "b4d_pm_upper", "Fire Glow"),
                     ("heat", "@ramp", "Color over Life"), None,
                     ("group", "b4d_pg_vol_view", "Show in Viewport")],
    },
    "sparks": {
        "name": "Sparks",
        "description": "A shower of hot sparks that arc out, fall and fade: welding, grinding, an impact. Drop it on "
                       "your model to attach it there",
        "tags": ("sparks", "welding", "grinder", "impact", "fire", "streaks"),
        "controls": [("", "b4d_fx_attach", "Attach To"), None,
                     ("source", "b4d_pe_rate", "Amount"), ("source", "b4d_pe_speed", "Speed"),
                     ("source", "b4d_pe_spread", "Spread"), ("source", "b4d_pe_life", "Lifetime"),
                     ("fall", "b4d_pf_accel", "Gravity"), None,
                     ("group", "b4d_pg_core", "Core Color"), ("group", "b4d_pg_glow_color", "Glow Color"),
                     ("group", "b4d_pg_glow", "Glow"), ("group", "b4d_pg_length", "Length"),
                     ("group", "b4d_pg_size", "Thickness")],
    },
    "magic_dust": {
        "name": "Magic Dust",
        "description": "Glittering stars that drift and twinkle out: magic, fairy dust, a sparkle trail. Drop it on "
                       "your model to attach it there",
        "tags": ("magic", "glitter", "sparkle", "fairy", "stars", "dust"),
        "controls": [("", "b4d_fx_attach", "Attach To"), None,
                     ("source", "b4d_pe_rate", "Amount"), ("source", "b4d_pe_radius", "Area"),
                     ("source", "b4d_pe_life", "Lifetime"), ("swirl", "b4d_pf_strength", "Swirl"), None,
                     ("source", "b4d_pe_color", "Color"), ("group", "b4d_pg_shape", "Shape"),
                     ("group", "b4d_pg_glow", "Glow"), ("source", "b4d_pe_pradius", "Size"),
                     ("group", "b4d_pg_spin", "Spin")],
    },
    "confetti": {
        "name": "Confetti",
        "description": "A burst of coloured paper that flutters down: a party popper, a celebration. Drop it on "
                       "your model to attach it there",
        "tags": ("confetti", "party", "celebration", "burst", "paper"),
        "controls": [("", "b4d_fx_attach", "Attach To"), None,
                     ("source", "b4d_pe_count", "Pieces"), ("source", "b4d_pe_start", "Burst Frame"),
                     ("source", "b4d_pe_speed", "Speed"), ("source", "b4d_pe_spread", "Spread"), None,
                     ("source", "b4d_pe_pradius", "Size"), ("group", "b4d_pg_spin", "Spin"),
                     ("fall", "b4d_pf_accel", "Gravity"), ("swirl", "b4d_pf_strength", "Flutter"),
                     ("source", "b4d_pe_seed", "Colors (Seed)")],
    },
    "snow": {
        "name": "Snow",
        "description": "Soft flakes drifting down over an area, from above where you drop it",
        "tags": ("snow", "winter", "weather", "flakes", "christmas"),
        "attach": False,
        "controls": [("source", "b4d_pe_rate", "Amount"), ("source", "b4d_pe_size", "Area"),
                     ("source", "b4d_pe_speed", "Fall Speed"), ("source", "b4d_pe_life", "Lifetime"), None,
                     ("source", "b4d_pe_pradius", "Flake Size"), ("swirl", "b4d_pf_strength", "Drift"),
                     ("source", "b4d_pe_color", "Color")],
    },
    "rain": {
        "name": "Rain",
        "description": "Falling rain streaks over an area, from above where you drop it",
        "tags": ("rain", "storm", "weather", "drops", "streaks"),
        "attach": False,
        "controls": [("source", "b4d_pe_rate", "Amount"), ("source", "b4d_pe_size", "Area"),
                     ("source", "b4d_pe_speed", "Fall Speed"), ("source", "b4d_pe_spread", "Slant"), None,
                     ("group", "b4d_pg_core", "Color"), ("group", "b4d_pg_length", "Length"),
                     ("group", "b4d_pg_size", "Thickness"), ("group", "b4d_pg_opacity", "Opacity")],
    },
    "birds": {
        "name": "Birds Flocking",
        "description": "A murmuration: hundreds of small dark birds flying as one flowing flock. Drop it on a spline "
                       "and the flock follows the spline; drag your own bird model onto it to replace the stand-in",
        "tags": ("birds", "flock", "murmuration", "starlings", "swarm", "flying"),
        "attach": False,
        "controls": [("", "@model", "Model"), ("path", "b4d_fs_spline", "Follow Spline"), None,
                     ("source", "b4d_pe_count", "Birds"), ("flock", "b4d_fl_speed", "Speed"),
                     ("flock", "b4d_fl_space", "Personal Space"), ("flock", "b4d_fl_align", "Alignment"),
                     ("flock", "b4d_fl_cohere", "Cohesion"), None,
                     ("source", "b4d_pe_pradius", "Bird Size"), ("path", "b4d_fs_radius", "Path Width"),
                     ("path", "b4d_pf_response", "Path Steering")],
    },
    "fish": {
        "name": "School of Fish",
        "description": "A tight school of small silver fish swimming side by side, turning as one. Drop it on a "
                       "spline and the school follows the spline; drag your own fish model onto it to replace the stand-in",
        "tags": ("fish", "school", "shoal", "bait ball", "sardines", "underwater", "ocean"),
        "attach": False,
        "controls": [("", "@model", "Model"), ("path", "b4d_fs_spline", "Follow Spline"), None,
                     ("source", "b4d_pe_count", "Fish"), ("flock", "b4d_fl_speed", "Speed"),
                     ("flock", "b4d_fl_space", "Personal Space"), ("flock", "b4d_fl_align", "Alignment"),
                     ("flock", "b4d_fl_cohere", "Cohesion"), None,
                     ("source", "b4d_pe_pradius", "Fish Size"), ("path", "b4d_fs_radius", "Path Width"),
                     ("path", "b4d_pf_response", "Path Steering")],
    },
    "marbles": {
        "name": "Marbles",
        "description": "A handful of glass marbles dropped onto a hard floor: they bounce, scatter and settle. Drop "
                       "it on your model and the marbles land on it; drag your own model onto it to replace the marbles",
        "tags": ("marbles", "glass", "balls", "bounce", "drop", "toys"),
        "attach": False,
        "floor": True,
        "controls": [("", "@model", "Model"), None,
                     ("source", "b4d_pe_count", "Marbles"), ("source", "b4d_pe_start", "Drop Frame"),
                     ("source", "b4d_pe_radius", "Hand Size"), ("source", "b4d_pe_speed", "Throw Speed"), None,
                     ("source", "b4d_pe_pradius", "Marble Size"), ("hit", "b4d_pc_bounce", "Bounce"),
                     ("hit", "b4d_pc_friction", "Friction"), ("fall", "b4d_pf_accel", "Gravity")],
    },
    "fireworks": {
        "name": "Fireworks",
        "description": "An aerial shell: it climbs trailing sparks, then bursts into a ball of streaking stars that "
                       "slow, sag, twinkle and burn out. Drop it where it is launched from",
        "tags": ("fireworks", "shell", "burst", "celebration", "new year", "explosion", "stars"),
        "attach": False,
        "controls": [("burst", "b4d_pe_start", "Burst Frame"), ("burst", "b4d_pe_count", "Stars"),
                     ("burst", "b4d_pe_speed", "Burst Speed"), ("drag", "b4d_pf_friction", "Air Drag"),
                     ("burst", "b4d_pe_life", "Burn Time"), ("fall", "b4d_pf_accel", "Gravity"), None,
                     ("group", "b4d_pg_core", "Star Core"), ("group", "b4d_pg_glow_color", "Star Color"),
                     ("group", "b4d_pg_glow", "Glow"), ("group", "b4d_pg_length", "Streak Length"), None,
                     ("trail", "b4d_pg_glow_color", "Trail Color"), ("shell", "b4d_pe_rate", "Trail Sparks")],
    },
    "explosion_ground": {
        "name": "Ground Explosion",
        "description": "A fuel explosion on the ground: a flash of white vapour, then a yellow-white fireball that "
                       "rolls out and up, licks of flame, and black-grey smoke rising after. Drop it on your model to "
                       "set it off there",
        "tags": ("explosion", "fireball", "blast", "fire", "smoke", "propane", "gas"),
        "controls": _BLAST_CONTROLS,
    },
    "explosion_air": {
        "name": "Mid-Air Explosion",
        "description": "A fireball in the air: it swells to full size in a moment, burns for a second or two while "
                       "it rises, then turns to rolling dark smoke. Drop it on your model to set it off there; dropped "
                       "on the ground it goes off 15 m up",
        "tags": ("explosion", "fireball", "blast", "fire", "smoke", "air", "aerial"),
        "controls": _BLAST_CONTROLS,
    },
    "explosion_nuclear": {
        "name": "Nuclear Explosion",
        "folder": "Presets/Smoke & Fire",
        "description": "A mushroom cloud, simulated as the timeline plays: a blinding flash, a white-hot fireball "
                       "that rises, rolls over into a cap with fire still glowing inside it and cools from red-brown "
                       "to grey, a stem of dust drawn up under it and a skirt of dust rolling out along the ground",
        "tags": ("nuclear", "atomic", "mushroom cloud", "explosion", "blast", "bomb", "fireball", "simulation"),
        "attach": False,
        "controls": [("output", _DOM + "time_scale", "Speed"), ("source", _FLOW + "temperature", "Fireball Heat"),
                     ("output", _DOM + "beta", "Rise"), ("output", _DOM + "vorticity", "Billows"), None,
                     ("stem", _FLOW + "density", "Stem Dust"), ("skirt", _FLOW + "density", "Ground Skirt"), None,
                     ("output", _DOM + "resolution_max", "Detail"), ("output", _DOM + "noise_scale", "Fine Detail"),
                     ("output", _DOM + "cache_frame_end", "Last Frame")],
    },
    "rain_objects": {
        "name": "Rain on Objects",
        "description": "Rain falling on your model: each drop splashes where it hits into a few droplets that arc up and "
                       "land back, then they bead and run down its surface and drip from its edges and corners. Drop "
                       "it on your model (3D text works too) and the rain falls on it instead of the stand-in letters",
        "tags": ("rain", "water", "drops", "splash", "wet", "drip", "droplets", "letters", "surface"),
        "attach": False,
        "floor": True,
        "controls": [("source", "b4d_pe_rate", "Rain"), ("source", "b4d_pe_speed", "Fall Speed"),
                     ("source", "b4d_pe_pradius", "Drop Size"), None,
                     ("splash", "b4d_sp_count", "Droplets"), ("splash", "b4d_sp_speed", "Splash Speed"),
                     ("splash", "b4d_sp_spread", "Splash Angle"), None,
                     ("flow", "b4d_sf_cling", "Surface Tension"), ("flow", "b4d_sf_drip", "Drip Angle"), None,
                     ("group", "b4d_pg_size", "Blob Size"), ("group", "b4d_pg_vol_view", "Show in Viewport")],
    },
    "laser_bolts": {
        "name": "Laser Bolts",
        "description": "Glowing energy bolts fired at a wall: where each hits it throws sparks in its own colour and "
                       "leaves a scorch mark. Drop it on your model to fire at that instead of the stand-in wall",
        "tags": ("laser", "blaster", "bolts", "energy", "sci-fi", "weapon", "sparks", "scorch", "impact"),
        "attach": False,
        "floor": True,
        "controls": [("source", "b4d_pe_rate", "Shots per Second"), ("source", "b4d_pe_speed", "Bolt Speed"),
                     ("source", "b4d_pe_spread", "Spread"), None,
                     ("group", "b4d_pg_core", "Core Color"), ("group", "b4d_pg_glow_color", "Glow Color"),
                     ("group", "b4d_pg_length", "Bolt Length"), None,
                     ("burst", "b4d_sp_count", "Sparks per Hit"), ("burst", "b4d_sp_speed", "Spark Speed"), None,
                     ("marks", "b4d_hm_radius", "Scorch Size"), ("marks", "b4d_hm_strength", "Scorch per Hit"),
                     ("marks", "b4d_hm_depth", "Dent")],
    },
    "laser_beam": {
        "name": "Laser Beam",
        "description": "A continuous beam held on a wall: a steady shower of sparks where it touches, and the spot "
                       "burns darker and sinks in the longer it stays. Drop it on your model to burn that instead",
        "tags": ("laser", "beam", "energy", "cutting", "sci-fi", "weapon", "sparks", "burn", "scorch"),
        "attach": False,
        "floor": True,
        "controls": [("group", "b4d_pg_core", "Core Color"), ("group", "b4d_pg_glow_color", "Glow Color"),
                     ("group", "b4d_pg_size", "Thickness"), ("group", "b4d_pg_glow", "Glow"), None,
                     ("burst", "b4d_sp_chance", "Spark Amount"), ("burst", "b4d_sp_speed", "Spark Speed"), None,
                     ("marks", "b4d_hm_radius", "Burn Size"), ("marks", "b4d_hm_strength", "Burn Speed"),
                     ("marks", "b4d_hm_fade", "Cooling"), ("marks", "b4d_hm_depth", "Melt Depth")],
    },
    "gunfire_impacts": {
        "name": "Gunfire Impacts",
        "description": "Bullets striking a concrete wall: each hit kicks out a puff of dust, a few chips of concrete "
                       "and now and then a spark, and leaves a hole. Drop it on your model to hit that instead",
        "tags": ("gun", "bullets", "impact", "hits", "dust", "debris", "chips", "sparks", "wall", "action"),
        "attach": False,
        "floor": True,
        "controls": [("source", "b4d_pe_rate", "Rounds per Second"), ("source", "b4d_pe_spread", "Spread"), None,
                     ("puff", "b4d_sp_count", "Dust"), ("chips", "b4d_sp_count", "Chips"),
                     ("glint", "b4d_sp_chance", "Spark Chance"), None,
                     ("dust_group", "b4d_pg_density", "Dust Density"), ("marks", "b4d_hm_radius", "Hole Size")],
    },
    "grinder_sparks": {
        "name": "Grinder Sparks",
        "description": "The fan of sparks off an angle grinder cutting steel: fast, white-hot specks that cool to "
                       "orange, fork as they burn and skip along the floor",
        "tags": ("sparks", "grinder", "metal", "cutting", "workshop", "industrial", "hot", "steel"),
        "controls": [("", "b4d_fx_attach", "Attach To"), None,
                     ("source", "b4d_pe_rate", "Amount"), ("source", "b4d_pe_speed", "Speed"),
                     ("source", "b4d_pe_spread", "Fan Width"), ("source", "b4d_pe_life", "Burn Time"), None,
                     ("fork", "b4d_sp_chance", "Forking"), ("bounce", "b4d_pc_bounce", "Floor Bounce"), None,
                     ("group", "b4d_pg_core", "Core Color"), ("group", "b4d_pg_glow_color", "Glow Color"),
                     ("group", "b4d_pg_length", "Streak Length")],
    },
    "welding_sparks": {
        "name": "Welding Sparks",
        "description": "Spatter from an arc weld: glowing drops of metal thrown up and out from the weld, slower and "
                       "fatter than grinder sparks, glowing as they fall and roll on the floor",
        "tags": ("sparks", "welding", "spatter", "metal", "workshop", "industrial", "hot", "molten"),
        "controls": [("", "b4d_fx_attach", "Attach To"), None,
                     ("source", "b4d_pe_rate", "Amount"), ("source", "b4d_pe_speed", "Speed"),
                     ("source", "b4d_pe_life", "Glow Time"), ("source", "b4d_pe_pradius", "Drop Size"), None,
                     ("bounce", "b4d_pc_bounce", "Floor Bounce"), ("group", "b4d_pg_glow_color", "Glow Color")],
    },
    "tire_smoke": {
        "name": "Tire Smoke",
        "description": "A burnout: a spinning tire throwing out dense white smoke from where it meets the road, "
                       "billowing back and rolling out low along the ground, with bits of rubber first. Drop it on "
                       "your wheel (or car) where the tire meets the road: it rides along, without turning as the "
                       "wheel spins. The smoke goes out backward (the emitter's arrow)",
        "tags": ("tire", "tyre", "smoke", "burnout", "drift", "car", "wheel", "skid", "peel out"),
        "no_spin": True,
        "controls": [("", "b4d_fx_attach", "Attach To"), None,
                     ("source", "b4d_pe_rate", "Amount"), ("source", "b4d_pe_speed", "Throw Speed"),
                     ("source", "b4d_pe_life", "Linger"), ("source", "b4d_pe_pradius", "Puff Size"), None,
                     ("group", "b4d_pg_density", "Density"), ("spread", "b4d_pm_upper", "Billow Size"),
                     ("swirl", "b4d_pf_strength", "Turbulence"), ("drag", "b4d_pf_friction", "Air Drag"),
                     ("heat", "@ramp", "Color over Life"), None,
                     ("bits_source", "b4d_pe_rate", "Rubber Bits"),
                     ("group", "b4d_pg_vol_view", "Show in Viewport")],
    },
    "tornado": {
        "name": "Tornado",
        "description": "A tornado: a dark funnel of cloud turning down from the cloud base, the air in it racing "
                       "round and up, debris whirling round its foot. At its real size (some 600 m to the cloud base); "
                       "move or animate it to make it travel. Reshape Funnel Shape to change the funnel",
        "tags": ("tornado", "twister", "storm", "vortex", "funnel", "weather", "wind"),
        "attach": False,
        "controls": [("vortex", "b4d_vx_speed", "Wind Speed"), ("vortex", "b4d_vx_updraft", "Updraft"),
                     ("vortex", "b4d_vx_core", "Core Radius"), ("vortex", "b4d_vx_top", "Top Radius"),
                     ("vortex", "b4d_vx_inflow", "Inflow"), None,
                     ("source", "b4d_pe_rate", "Funnel Cloud"), ("group", "b4d_pg_density", "Density"),
                     ("source", "b4d_pe_color", "Cloud Color"), ("dust_source", "b4d_pe_rate", "Dust"), None,
                     ("debris_source", "b4d_pe_rate", "Debris"), ("debris_source", "b4d_pe_pradius", "Debris Size"),
                     ("group", "b4d_pg_vol_view", "Show in Viewport")],
    },
    "sorcerer_portal": {
        "name": "Sorcerer's Portal",
        "description": "A spinning ring of white-hot sparks that opens from a point, flings sparks off its rim that "
                       "fall and cool, and glows across its window. It opens on Open Frame and, if Close Frame is set, "
                       "shrinks shut there. Scale it for a bigger portal",
        "tags": ("portal", "magic", "sorcerer", "ring", "sparks", "spell", "gateway", "teleport"),
        "attach": False,
        "controls": [("source", "b4d_pe_start", "Open Frame"), ("source", "b4d_pe_stop", "Close Frame"), None,
                     ("source", "b4d_pe_rate", "Sparks"), ("source", "b4d_pe_speed", "Spin Speed"),
                     ("source", "b4d_pe_life", "Spark Life"), ("fall", "b4d_pf_accel", "Gravity"), None,
                     ("group", "b4d_pg_glow", "Brightness"), ("group", "b4d_pg_length", "Streak Length"),
                     ("group", "b4d_pg_cool", "Colour over Life"), ("group", "b4d_pg_window", "Window Glow")],
    },
    "cosmic_portal": {
        "name": "Cosmic Portal",
        "description": "A swirling vortex of blue-white energy: streaks born on its rim spiral into its middle, where "
                       "a deep violet window opens onto wherever it leads. It opens on Open Frame and, if Close Frame "
                       "is set, shrinks shut there. Scale it for a bigger portal",
        "tags": ("portal", "vortex", "space", "cosmic", "energy", "wormhole", "teleport", "swirl", "gateway"),
        "attach": False,
        "controls": [("source", "b4d_pe_start", "Open Frame"), ("source", "b4d_pe_stop", "Close Frame"), None,
                     ("source", "b4d_pe_rate", "Energy"), ("vortex", "b4d_vx_speed", "Swirl Speed"),
                     ("pull", "b4d_pf_strength", "Pull Inward"), ("swirl", "b4d_pf_strength", "Turbulence"), None,
                     ("group", "b4d_pg_glow", "Brightness"), ("group", "b4d_pg_length", "Streak Length"),
                     ("group", "b4d_pg_cool", "Colour over Life"), ("group", "b4d_pg_window", "Window Glow")],
    },
    "campfire_embers": {
        "name": "Campfire Embers",
        "description": "Tiny glowing embers lifting off a campfire on the hot air, drifting, flickering and dimming to "
                       "deep red as they cool. Drop it on your fire to attach it there",
        "tags": ("embers", "campfire", "fire", "bonfire", "sparks", "night", "glow"),
        "controls": [("", "b4d_fx_attach", "Attach To"), None,
                     ("source", "b4d_pe_rate", "Amount"), ("source", "b4d_pe_radius", "Fire Size"),
                     ("source", "b4d_pe_life", "Lifetime"), ("rise", "b4d_pf_accel", "Updraft"),
                     ("swirl", "b4d_pf_strength", "Drift"), None,
                     ("group", "b4d_pg_glow", "Brightness"), ("group", "b4d_pg_flicker", "Flicker"),
                     ("group", "b4d_pg_cool", "Colour over Life"), ("source", "b4d_pe_pradius", "Ember Size")],
    },
    "fountain": {
        "name": "Fountain",
        "description": "A jet of water thrown up in an arc that falls back into its basin. Drop it where the nozzle "
                       "is; turn it to tilt the jet",
        "tags": ("fountain", "water", "jet", "spray", "garden", "splash"),
        "controls": [("", "b4d_fx_attach", "Attach To"), None,
                     ("source", "b4d_pe_rate", "Amount"), ("source", "b4d_pe_speed", "Jet Speed"),
                     ("source", "b4d_pe_spread", "Spray"), ("fall", "b4d_pf_accel", "Gravity"), None,
                     ("group", "b4d_pg_core", "Water Color"), ("group", "b4d_pg_length", "Streak Length"),
                     ("group", "b4d_pg_opacity", "Opacity"), ("source", "b4d_pe_pradius", "Drop Size")],
    },
    "bubbles": {
        "name": "Bubbles",
        "description": "Bubbles rising and wobbling up through water, quicker the bigger they are, from a bed below "
                       "where you drop it",
        "tags": ("bubbles", "underwater", "water", "fizz", "aquarium", "soda", "air"),
        "attach": False,
        "controls": [("source", "b4d_pe_rate", "Amount"), ("source", "b4d_pe_radius", "Area"),
                     ("lift", "b4d_pf_accel", "Lift"), ("drag", "b4d_pf_friction", "Water Drag"),
                     ("swirl", "b4d_pf_strength", "Wobble"), ("source", "b4d_pe_life", "Lifetime"), None,
                     ("source", "b4d_pe_pradius", "Bubble Size"), ("source", "b4d_pe_color", "Color"),
                     ("group", "b4d_pg_opacity", "Opacity")],
    },
    "falling_leaves": {
        "name": "Falling Leaves",
        "description": "Autumn leaves fluttering and tumbling down from above where you drop it, red, orange and "
                       "brown. Drop your own leaf model on it to fall your leaves instead",
        "tags": ("leaves", "autumn", "fall", "tree", "foliage", "wind"),
        "attach": False,
        "controls": [("source", "b4d_pe_rate", "Amount"), ("source", "b4d_pe_size", "Area"),
                     ("fall", "b4d_pf_accel", "Gravity"), ("drag", "b4d_pf_friction", "Air Drag"),
                     ("swirl", "b4d_pf_strength", "Flutter"), ("tumble", "b4d_ps_time", "Tumble Time"), None,
                     ("source", "b4d_pe_pradius", "Leaf Size"), ("source", "b4d_pe_life", "Lifetime")],
    },
    "network_effect": {
        "wrap": True,
        "name": "Network Effect",
        "description": "Particles fly out together, then on a steady beat each one turns a sharp corner, up or "
                       "sideways at random, leaving glowing trails like a circuit or a data network. Drop it on a model (or pick one in Wrap Around) to wrap it round that",
        "tags": ("network", "circuit", "data", "lines", "trails", "tech", "motion graphics", "plexus"),
        "attach": False,
        "controls": [("", "b4d_fx_wrap", "Wrap Around"), None,
                     ("source", "b4d_pe_count", "Amount"), ("source", "b4d_pe_speed", "Speed"),
                     ("turn_a", "b4d_pt_gap", "Frames between Turns"), ("turn_a", "b4d_pt_chance", "Up or Sideways %"), None,
                     ("trails", "@tracer_amount", "Trail Length"), ("trails", "@trail_width", "Trail Width"),
                     ("trails", "@trail_color", "Trail Color"), ("trails", "@trail_glow", "Glow")],
    },
    "network_grid": {
        "wrap": True,
        "name": "Circuit Lines",
        "description": "A flat circuit-board pattern: particles stream across the ground and turn left or right on "
                       "the beat, each trail in its own colour. Drop it on a model (or pick one in Wrap Around) to wrap it round that",
        "tags": ("network", "circuit", "board", "lines", "trails", "tech", "grid", "motion graphics"),
        "attach": False,
        "controls": [("", "b4d_fx_wrap", "Wrap Around"), None,
                     ("source", "b4d_pe_rate", "Amount"), ("source", "b4d_pe_speed", "Speed"),
                     ("turn_a", "b4d_pt_gap", "Frames between Turns"), ("turn_a", "b4d_pt_chance", "Turn Chance %"), None,
                     ("trails", "@tracer_amount", "Trail Length"), ("trails", "@trail_width", "Trail Width"),
                     ("trails", "@trail_glow", "Glow")],
    },
    "network_burst": {
        "wrap": True,
        "name": "Data Burst",
        "description": "A burst of particles from one point that zig-zag outward on every beat along X, Y or Z, "
                       "a glowing 3D network. Drop it on a model (or pick one in Wrap Around) to wrap it round that",
        "tags": ("network", "data", "burst", "lines", "trails", "tech", "3d", "plexus", "motion graphics"),
        "attach": False,
        "controls": [("", "b4d_fx_wrap", "Wrap Around"), None,
                     ("source", "b4d_pe_count", "Amount"), ("source", "b4d_pe_speed", "Speed"),
                     ("turn_a", "b4d_pt_gap", "Frames between Turns"), None,
                     ("trails", "@tracer_amount", "Trail Length"), ("trails", "@trail_width", "Trail Width"),
                     ("trails", "@trail_color", "Trail Color"), ("trails", "@trail_glow", "Glow")],
    },
    "fireflies": {
        "name": "Fireflies",
        "description": "Fireflies drifting slowly over a summer meadow at dusk, each one lighting up and going dark "
                       "on its own",
        "tags": ("fireflies", "lightning bugs", "night", "summer", "glow", "meadow", "magic"),
        "attach": False,
        "controls": [("source", "b4d_pe_rate", "Amount"), ("source", "b4d_pe_size", "Area"),
                     ("swirl", "b4d_pf_strength", "Wander"), ("source", "b4d_pe_life", "Lifetime"), None,
                     ("source", "b4d_pe_color", "Glow Color"), ("group", "b4d_pg_glow", "Brightness"),
                     ("source", "b4d_pe_pradius", "Size")],
    },
    "steam": {
        "name": "Steam",
        "description": "Soft white steam rising and curling off something hot (a cup, a kettle, a vent, a manhole) "
                       "and fading as it spreads. Drop it on your model to attach it there",
        "tags": ("steam", "vapor", "vapour", "coffee", "kettle", "hot", "manhole", "smoke"),
        "controls": [("", "b4d_fx_attach", "Attach To"), None,
                     ("source", "b4d_pe_rate", "Amount"), ("source", "b4d_pe_radius", "Source Size"),
                     ("source", "b4d_pe_life", "Lifetime"), ("rise", "b4d_pf_accel", "Rise"),
                     ("swirl", "b4d_pf_strength", "Curl"), None,
                     ("group", "b4d_pg_density", "Density"), ("spread", "b4d_pm_upper", "Spread"),
                     ("group", "b4d_pg_vol_view", "Show in Viewport")],
    },
    "dust_impact": {
        "name": "Dust Impact",
        "description": "A puff of dust thrown out low and wide where something heavy lands or hits the ground, "
                       "hanging in the air and settling. Drop it where it hits",
        "tags": ("dust", "impact", "landing", "hit", "ground", "dirt", "debris", "superhero landing"),
        "controls": [("", "b4d_fx_attach", "Attach To"), None,
                     ("source", "b4d_pe_start", "Impact Frame"), ("source", "b4d_pe_count", "Amount"),
                     ("source", "b4d_pe_speed", "Blast Speed"), ("drag", "b4d_pf_friction", "Air Drag"),
                     ("swirl", "b4d_pf_strength", "Billows"), ("source", "b4d_pe_life", "Linger"), None,
                     ("group", "b4d_pg_density", "Density"), ("spread", "b4d_pm_upper", "Swell"),
                     ("heat", "@ramp", "Dust Color"), ("group", "b4d_pg_vol_view", "Show in Viewport")],
    },
    "explosion_smoke": {
        "name": "Explosion Smoke",
        "description": "The thick black smoke an explosion leaves: a brief orange flash at its heart, then a dark, "
                       "rolling column that climbs and spreads",
        "tags": ("explosion", "smoke", "black smoke", "aftermath", "blast", "fire", "war"),
        "controls": _BLAST_CONTROLS,
    },
    "thruster_flame": {
        "name": "Thruster Flame",
        "description": "A hot blue-white engine flame: a tight bright core out of the nozzle, burning blue and then "
                       "violet as it flares out and dies. Drop it on your ship or rocket where the nozzle is",
        "tags": ("thruster", "engine", "flame", "jet", "rocket", "afterburner", "spaceship", "exhaust", "plasma"),
        "controls": [("", "b4d_fx_attach", "Attach To"), None,
                     ("source", "b4d_pe_rate", "Amount"), ("source", "b4d_pe_speed", "Thrust"),
                     ("source", "b4d_pe_radius", "Nozzle Size"), ("source", "b4d_pe_spread", "Flare"),
                     ("source", "b4d_pe_life", "Flame Length"), None,
                     ("group", "b4d_pg_glow", "Brightness"), ("heat", "@ramp", "Flame Color"),
                     ("shrink", "b4d_pm_upper", "Core Size")],
    },
    # --- Steam and Liquids: Blender's own fluid simulation (fluids.py), worked out as it plays. The other smoke and
    # fire presets are fluid_presets.py's ---
    "sim_steam": {
        "name": "Steam (Simulated)",
        "folder": "Presets/Smoke & Fire",
        "description": "Thin white steam rising off something hot and thinning away, simulated as the timeline "
                       "plays. Drop it on a cup, a kettle or a vent",
        "tags": ("steam", "vapor", "vapour", "kettle", "coffee", "mist", "simulation"),
        "controls": [("", "b4d_fx_attach", "Attach To"), None,
                     ("source", _FLOW + "density", "Thickness"), ("source", _FLOW + "temperature", "Rise"),
                     ("output", _DOM + "vorticity", "Curl"), ("output", _DOM + "dissolve_speed", "Lasts"), None,
                     ("output", _DOM + "resolution_max", "Detail"), ("output", _DOM + "cache_frame_end", "Last Frame")],
    },
    "sim_pour": {
        "name": "Pouring Water (Simulated)",
        "folder": "Presets/Liquids",
        "description": "A stream of water pouring out of a spout and splashing out across the floor, simulated as "
                       "the timeline plays. Move the Spout to pour from somewhere else",
        "tags": ("water", "pour", "liquid", "stream", "tap", "faucet", "splash", "simulation"),
        "controls": [("", "b4d_fx_attach", "Attach To"), None,
                     ("source", _FLOW + "velocity_coord", "Pour Speed"),
                     ("output", _DOM + "use_viscosity", "Thick (Viscous)"),
                     ("output", _DOM + "viscosity_value", "Thickness"), None,
                     ("output", _DOM + "resolution_max", "Detail"), ("output", _DOM + "cache_frame_end", "Last Frame")],
    },
    "sim_fountain": {
        "name": "Water Fountain (Simulated)",
        "folder": "Presets/Liquids",
        "description": "A jet of water shooting up out of a nozzle and falling back into a pool that fills, "
                       "simulated as the timeline plays",
        "tags": ("water", "fountain", "jet", "liquid", "pool", "spray", "simulation"),
        "controls": [("", "b4d_fx_attach", "Attach To"), None,
                     ("source", _FLOW + "velocity_coord", "Jet Speed"),
                     ("output", _DOM + "flip_ratio", "Splashiness"), None,
                     ("output", _DOM + "resolution_max", "Detail"), ("output", _DOM + "cache_frame_end", "Last Frame")],
    },
    "sim_water_block": {
        "name": "Water Block (Simulated)",
        "folder": "Presets/Liquids",
        "description": "A block of water let go at once: it collapses, rushes across the floor, climbs the far wall "
                       "and sloshes back (a dam break), simulated as the timeline plays",
        "tags": ("water", "dam break", "wave", "slosh", "liquid", "flood", "splash", "simulation"),
        "controls": [("", "b4d_fx_attach", "Attach To"), None,
                     ("output", _DOM + "flip_ratio", "Splashiness"),
                     ("output", _DOM + "use_viscosity", "Thick (Viscous)"),
                     ("output", _DOM + "viscosity_value", "Thickness"), None,
                     ("output", _DOM + "resolution_max", "Detail"), ("output", _DOM + "cache_frame_end", "Last Frame")],
    },
}


def rows():
    """The presets as Asset Browser entries."""
    out = []
    for pid, p in PRESETS.items():
        png = os.path.join(PREVIEWS, pid + ".png")
        out.append({"name": p["name"], "type": TYPE, "blend": LIBRARY, "library": LIBRARY,
                    "catalog": p.get("folder", FOLDER),
                    "tags": list(p["tags"]), "description": p["description"], "id": pid,
                    "preview": png if os.path.exists(png) else "", "mtime": 0})
    for m in _others():
        out += m.rows()
    return out


def find(name):
    return next((r for r in rows() if r["name"] == name), None)


# --- the top object -----------------------------------------------------------------------------------------------

def part(root, role):
    if not role:
        return root
    return next((o for o in root.children_recursive if o.get("b4d_fx_role") == role), None)


def effect_of(ob):
    while ob is not None:
        if ob.get("b4d_type") == KIND:
            return ob
        ob = ob.parent
    return None


_quiet = [False]


def _attach_update(self, context):
    if not _quiet[0]:
        attach(self, self.b4d_fx_attach)


def _wrap_update(self, context):
    wrap(self, self.b4d_fx_wrap)


def wrap(root, model):
    """Network presets: the particles are born on model's surface and stay on it (its Surface Flow), crawling over
    it in their sharp turns; None: back to flying free from their own emitter."""
    from . import particles
    src, flow = part(root, "source"), part(root, "flow")
    if src is None or flow is None:
        return
    if model is not None and (model.type not in ("MESH", "CURVE", "SURFACE", "META", "FONT")
                              or particles.kind(model) is not None or model == root):
        model = None
    flow.b4d_sf_object = model
    if model is not None and model.type == "MESH":
        if "_b4d_home" not in src:                    # where it sat in the effect, to go back to
            src["_b4d_home"] = [v for row in src.matrix_local for v in row]
            src["_b4d_home_vec"] = list(src.b4d_pe_vector)
        src.b4d_pe_vector = (1.0, 1.0, 1.0)          # (snapped to the face's own X or Y by Square Paths)
        for i, m in enumerate(sorted((o for o in root.children_recursive if str(o.get("b4d_fx_role", "")).startswith("flip_")),
                                     key=lambda o: o.get("b4d_fx_role"))):
            if "_b4d_home_math" not in m:             # its world-axis turn becomes a quarter turn on the surface
                m["_b4d_home_math"] = {"op": m.b4d_mt_op, "value": m.b4d_mt_value}
            m.b4d_mt_op = "TURN"
            m.b4d_mt_value = 1.0 if i % 2 == 0 else -1.0
        src.parent = model                            # a Basic Emitter under a mesh emits from its surface
        src.matrix_parent_inverse.identity()
        src.matrix_basis.identity()
        src.b4d_pe_mdir = "CUSTOM"                    # its own way (the diagonal): every turn on a face is square
    elif src.parent != root:
        from mathutils import Matrix
        src.parent = root
        src.matrix_parent_inverse.identity()
        home = src.get("_b4d_home")
        if home is not None:
            src.matrix_basis = Matrix([home[i:i + 4] for i in range(0, 16, 4)])
            del src["_b4d_home"]
        for m in root.children_recursive:
            home = m.get("_b4d_home_math")
            if home is not None:
                m.b4d_mt_op, m.b4d_mt_value = home["op"], home["value"]
                del m["_b4d_home_math"]
        vec = src.get("_b4d_home_vec")
        if vec is not None:
            src.b4d_pe_vector = tuple(vec)
            del src["_b4d_home_vec"]
    particles.sync(bpy.context.scene)


def _aim_update(self, context):
    src = part(self, "source")
    if src is None:
        return
    c = src.constraints.get("Aim")
    if c is not None:
        c.target = self.b4d_fx_aim


def attach(root, model, at=None):
    """Make the effect's emitter ride along with model (None: let go). at: where on the model it sits (world);
    else where it is now if it was already attached or placed, or else the model's centre."""
    src = part(root, "source")
    if src is None:
        return
    c = src.constraints.get("Attach")
    if model is None:
        if c is not None:
            mw = src.matrix_world.copy()
            src.constraints.remove(c)
            src.matrix_world = mw
        return
    if model == root or effect_of(model) == root:          # not onto itself: it stays as it was
        _set(root, c.target if c is not None else None)
        return
    if c is not None:
        src.constraints.remove(c)
    bpy.context.view_layer.update()
    if at is not None:
        src.matrix_world.translation = at
    elif not root.get("_b4d_fx_placed"):
        src.matrix_world.translation = model.matrix_world.translation
    bpy.context.view_layer.update()
    c = src.constraints.new("CHILD_OF")
    c.name = "Attach"
    c.target = model
    if PRESETS.get(root.get("b4d_effect"), {}).get("no_spin"):
        c.use_rotation_x = False                     # on a wheel: ride along, but not round as it spins (its X axle)
    c.inverse_matrix = model.matrix_world.inverted()
    i = list(src.constraints).index(c)
    if i:
        src.constraints.move(i, 0)                   # first: the aim turns it after it has moved with the model
    if root.b4d_fx_attach != model:
        _set(root, model)


def _model_poll(self, ob):
    return ob.type in ("MESH", "CURVE", "SURFACE", "META", "FONT") and effect_of(ob) in (None, self) \
        and not ob.get("b4d_standin") and not ob.get("b4d_fx_role") and ob.get("b4d_type") is None


def _model_update(self, context):
    """Model: the user's own object the particles show in place of the preset's stand-in. It goes under the top
    object (where it was in the world stays as it was), as a drag onto the top object or its emitter does."""
    from . import particles
    if _quiet[0]:
        return
    new = self.b4d_fx_model
    old = bpy.data.objects.get(self.get("_b4d_fx_model", ""))
    if old is not None and old != new and old.parent == self:
        mw = old.matrix_world.copy()
        old.parent = None
        old.matrix_world = mw
    if new is not None and new.parent != self:
        mw = new.matrix_world.copy()
        new.parent = self
        new.matrix_world = mw
    self["_b4d_fx_model"] = new.name if new is not None else ""
    particles.sync(context.scene)


def model_of(root):
    """The model the effect's particles show: the user's own, else its stand-in (None: dots or shapes)."""
    from . import particles
    src = part(root, "source")
    shown = particles.carried(src) if src is not None else []
    return shown[0] if shown else None


def standin(context, root, name, verts, faces, color, metallic=0.0, roughness=0.5, **bsdf_inputs):
    """A stand-in model under the effect's emitter: the shape its particles show until the user drops their own
    model on the effect (or picks it as Model). verts in cm, nose along +Z (the way particles fly)."""
    src = part(root, "source")
    me = bpy.data.meshes.new(name)
    me.from_pydata([(x * 0.01, y * 0.01, z * 0.01) for x, y, z in verts], [], faces)
    me.validate()
    for poly in me.polygons:
        poly.use_smooth = False
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    for k, v in bsdf_inputs.items():
        bsdf.inputs[k.replace("_", " ").title().replace("Ior", "IOR")].default_value = v
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    ob["b4d_standin"] = True
    ob.display_type = "WIRE"
    ob.hide_render = True
    context.collection.objects.link(ob)
    ob.parent = src
    return ob


def _set(root, model):
    _quiet[0] = True
    try:
        root.b4d_fx_attach = model
    finally:
        _quiet[0] = False


def setting(owner, prop):
    """(what holds the setting, its name): '@flow.x' / '@domain.x' are the part's Fluid Flow / Domain settings."""
    if prop.startswith(("@flow.", "@domain.")):
        from . import fluids
        kind, prop = prop[1:].split(".", 1)
        owner = fluids.flow(owner) if kind == "flow" else fluids.domain(owner)
    elif prop == "@tracer_amount":                     # the Tracer's Amount (frames of trail kept)
        from . import generators
        return generators.slot(owner, "Amount") or (None, prop)
    elif prop == "@trail_width":                       # the trail tubes' width, cm
        from .primitives import input_slot
        m = owner.modifiers.get("Trail Look")
        if m is None or m.node_group is None:
            return None, prop
        return input_slot(m, m.node_group.interface.items_tree["Width"].identifier)
    elif prop in ("@trail_color", "@trail_glow"):     # the trails' glow material
        mat = bpy.data.materials.get(owner.get("b4d_trail_mat", ""))
        em = next((n for n in mat.node_tree.nodes if n.type == "EMISSION"), None) if mat and mat.node_tree else None
        if em is None:
            return None, prop
        return em.inputs["Color" if prop == "@trail_color" else "Strength"], "default_value"
    return owner, prop


def page(col, ob):
    pid = ob.get("b4d_effect")
    p = PRESETS.get(pid)
    if p is None:
        col.label(text="This effect's preset is not known", icon="ERROR")
        return
    c = col.column()
    for row in p["controls"]:
        if row is None:
            c.separator()
            continue
        role, prop, label = row
        owner = part(ob, role)
        if owner is None:
            r = c.row(); r.enabled = False; r.label(text=f"{label}: its part was deleted")
            continue
        if prop == "@model":
            c.prop(owner, "b4d_fx_model", text=label)
            shown = model_of(owner)
            r = c.row(); r.enabled = False
            if shown is None:
                r.label(text="Drag your model onto this effect", icon="INFO")
            elif shown.get("b4d_standin"):
                r.label(text=f"Showing the stand-in: drag your model onto this effect", icon="INFO")
            elif owner.b4d_fx_model != shown:
                r.label(text=f"Showing {shown.name}", icon="INFO")
            continue
        if prop == "@ramp":
            g = bpy.data.node_groups.get(owner.get("b4d_ramp", ""))
            node = g.nodes.get("Gradient") if g is not None else None
            if node is not None:
                c.label(text=label)
                c.template_color_ramp(node, "color_ramp", expand=True)
            continue
        owner, prop = setting(owner, prop)
        if owner is None:
            r = c.row(); r.enabled = False; r.label(text=f"{label}: its simulation was taken off")
            continue
        c.prop(owner, prop, text=label)
    c.separator()
    r = c.row(); r.enabled = False
    r.label(text="Every setting is on the parts below it too", icon="INFO")


# --- building ------------------------------------------------------------------------------------------------------

def _part(context, k, role, root, name):
    from . import particles
    from .primitives import tidy_name
    ob = particles.make_group(context) if k == particles.GROUP else particles._new_empty(context, k)
    top = effect_of(root) or root
    if name == PRESETS.get(top.get("b4d_effect"), {}).get("name"):
        name += " Group"                              # not the top object's own name (Blender would number it .001)
    ob.name = name
    tidy_name(ob)
    ob["b4d_fx_role"] = role
    ob.parent = root
    if _seq[0] is not None:                           # kept in the order made: it is the order the stages run in
        ob["b4d_om_order"] = float(_seq[0]); _seq[0] += 1
    return ob


_seq = [None]                                         # while a preset whose order matters is built: the next place


def build(context, pid, location=None, target=None):
    """Make preset pid at location (else the 3D cursor); attached to target if given. Returns the top object."""
    from mathutils import Vector
    from . import particles
    from .primitives import tidy_name
    p = PRESETS[pid]
    scene = context.scene
    where = Vector(location) if location is not None else scene.cursor.location.copy()
    root = bpy.data.objects.new(p["name"], None)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = 0.0001
    root["b4d_type"] = KIND
    root["b4d_effect"] = pid
    context.collection.objects.link(root)
    tidy_name(root)
    root.location = where
    if target is not None and target.type in ("MESH", "CURVE", "SURFACE", "META", "FONT", "EMPTY") \
            and particles.kind(target) is None:
        root["_b4d_fx_on_model"] = True
    particles._busy[0] = True                         # one rebuild at the end, not one per setting
    try:
        made = BUILDERS[pid](context, root)
    finally:
        particles._busy[0] = False
    context.view_layer.update()
    if p.get("wrap") and target is not None and target.type == "MESH" and particles.kind(target) is None \
            and effect_of(target) is None:
        root.b4d_fx_wrap = target                     # dropped on a model: the network crawls over it
        target = None
    fs = part(root, "path")
    if fs is not None and target is not None and target.type == "CURVE" and particles.kind(target) is None:
        fs.b4d_fs_spline = target                     # dropped on a spline: the flock or school follows it
        target = None
    from . import particles_nodes as pn
    floor = part(root, "floor")
    if floor is not None and target is not None and target.type in pn.SURFACE_TYPES and particles.kind(target) is None \
            and effect_of(target) is None:
        collider(target)                              # dropped on a model: they land on it, not on the stand-in
        flow = part(root, "flow")
        if flow is not None:
            flow.b4d_sf_object = target               # and flow along it
        marks = part(root, "marks")
        if marks is not None and target.type == "MESH":
            marks.b4d_hm_object = target              # and take the marks
        tgt = part(root, "target")
        if tgt is not None:                           # aimed at it
            tgt.matrix_world.translation = target.matrix_world.translation
        bpy.data.objects.remove(floor)
        target = None
    if p.get("attach", True) and target is not None and target.type in ("MESH", "CURVE", "SURFACE", "META", "FONT", "EMPTY") \
            and effect_of(target) is None and particles.kind(target) is None:
        root["_b4d_fx_placed"] = True
        attach(root, target, at=where)
    for g in made:
        particles.rebuild(g, scene)
    particles.sync(scene)
    for o in context.view_layer.objects.selected:
        o.select_set(False)
    root.select_set(True)
    context.view_layer.objects.active = root
    return root


def _tracer(context, root):
    from . import particles
    grp = _part(context, particles.GROUP, "group", root, "Tracer Rounds")
    src = _part(context, particles.EMITTER, "source", root, "Muzzle")
    tgt = bpy.data.objects.new("Target", None)
    tgt.empty_display_type = "SPHERE"
    tgt.empty_display_size = 0.5
    tgt["b4d_fx_role"] = "target"
    context.collection.objects.link(tgt)
    tgt.parent = root
    tgt.location = (0.0, 30.0, 0.0)                   # 30 m ahead, where the emitter's flight axis (Blender +Y) points
    src.b4d_pe_group = grp
    src.b4d_pe_shape = "POINT"
    src.b4d_pe_rate = 12.0
    src.b4d_pe_speed = 6000.0                         # 60 m a second
    src.b4d_pe_spread = math.radians(1.5)
    src.b4d_pe_life = 14.0
    src.b4d_pe_pradius = 8.0
    src.b4d_pe_color = (1.0, 0.45, 0.1)
    grp.b4d_pg_render = "STREAKS"
    grp.b4d_pg_draw = "ARROWS"
    grp.b4d_pg_core = (1.0, 0.95, 0.85)
    grp.b4d_pg_glow_color = (1.0, 0.25, 0.05)
    grp.b4d_pg_glow = 20.0
    grp.b4d_pg_length = 0.5
    aim = src.constraints.new("DAMPED_TRACK")
    aim.name = "Aim"
    aim.track_axis = "TRACK_Y"
    aim.target = tgt
    root.b4d_fx_aim = tgt
    return [grp]


def _smoke(context, root):
    """Based on a real launch: the exhaust leaves the nozzle as a fast, straight jet; the air brakes it hard within a
    few metres (a turbulent jet slows about as 1/distance) while each puff spreads fast at first (a jet widens at a
    steady angle, so a puff's size follows how far it went); then it hangs as a slowly growing, faintly rising
    (hot) cloud that billows. Speeds and sizes in cm, as on the parts' pages."""
    from . import particles, particles_nodes as pn
    grp = _part(context, particles.GROUP, "group", root, "Smoke")
    src = _part(context, particles.EMITTER, "source", root, "Nozzle")
    src.rotation_euler = (-math.pi / 2, 0.0, 0.0)     # the flight axis (Blender +Y) turned to point down: exhaust
    src.b4d_pe_group = grp
    src.b4d_pe_shape = "CIRCLE"
    src.b4d_pe_radius = 15.0
    src.b4d_pe_rate = 400.0
    src.b4d_pe_speed = 4000.0                         # 40 m/s out of the nozzle
    src.b4d_pe_speed_var = 1500.0
    src.b4d_pe_spread = math.radians(8.0)
    src.b4d_pe_life = 120.0
    src.b4d_pe_life_var = 40.0
    src.b4d_pe_pradius = 20.0
    src.b4d_pe_pradius_var = 8.0
    src.b4d_pe_color = (0.6, 0.6, 0.6)
    grp.b4d_pg_render = "VOLUME"
    grp.b4d_pg_draw = "RADIUS"
    grp.b4d_pg_density = 5.0
    cyc = getattr(context.scene, "cycles", None)    # thick smoke is white only when light bounces inside it more
    if cyc is not None and cyc.volume_bounces < 4:   # than once (Cycles' default is none: it renders grey)
        cyc.volume_bounces = 4
    grp.b4d_pg_vol_size = 150.0
    grp.b4d_pg_vol_grow = 0.0                          # the Spread mapper below sizes the puffs
    grp.b4d_pg_voxel = 6.0
    grp.b4d_pg_noise = 85.0
    grp.b4d_pg_noise_scale = 40.0
    drag = _part(context, "pt_friction", "drag", grp, "Air")
    drag.b4d_pf_friction = 99.0                       # keeps 1% of its speed a second: 40 m/s is down to 1 m/s in 0.8 s
    rise = _part(context, "pt_gravity", "rise", grp, "Hot Air Rises")
    rise.b4d_pf_accel = -40.0                         # a slow lift: hot exhaust is lighter than the air
    swirl = _part(context, "pt_turbulence", "swirl", grp, "Billows")
    swirl.b4d_pf_strength = 500.0
    swirl.b4d_pf_scale = 350.0
    swirl.b4d_pf_frequency = 0.5
    spread = _part(context, "pt_datamapper", "spread", grp, "Spread")
    spread.b4d_pm_target = "RADIUS"                   # a tight jet at the nozzle; puffs swell as it breaks up, then slowly
    spread.b4d_pm_lower, spread.b4d_pm_upper = 100.0, 2000.0
    curve = pn.curve_group(spread).nodes["Curve"].mapping
    pts = curve.curves[0].points
    pts[0].location, pts[1].location = (0.0, 0.0), (1.0, 1.0)
    pts.new(0.03, 0.04); pts.new(0.15, 0.5); pts.new(0.4, 0.85)
    curve.update()
    heat = _part(context, "pt_colormapper", "heat", grp, "Smoke Color")
    els = pn.ramp_group(heat).nodes["Gradient"].color_ramp.elements
    els[0].color = (1.0, 0.75, 0.35, 1.0)             # white-hot at the nozzle
    els[0].position = 0.0
    els[1].color = (0.9, 0.89, 0.87, 1.0)             # pale grey smoke for the rest of its life
    els[1].position = 0.06
    mid = els.new(0.025)
    mid.color = (0.55, 0.45, 0.38, 1.0)               # a short sooty brown between
    fire = _part(context, "pt_datamapper", "fire", grp, "Fire")
    fire.b4d_pm_target = "LUMINANCE"                  # the flame: light only just out of the nozzle
    fire.b4d_pm_lower, fire.b4d_pm_upper = 0.0, 12.0
    curve = pn.curve_group(fire).nodes["Curve"].mapping
    pts = curve.curves[0].points
    pts[0].location, pts[1].location = (0.0, 1.0), (0.03, 0.0)
    pts.new(0.012, 0.5)
    curve.update()
    fade = _part(context, "pt_datamapper", "fade", grp, "Fade Out")
    fade.b4d_pm_target = "OPACITY"
    fade.b4d_pm_lower, fade.b4d_pm_upper = 0.0, 100.0
    curve = pn.curve_group(fade).nodes["Curve"].mapping
    pts = curve.curves[0].points
    pts[0].location, pts[1].location = (0.0, 1.0), (1.0, 0.0)   # full at birth, held, then thinning out
    pts.new(0.65, 0.8)
    curve.update()
    return [grp]


def _start(context, root, group_name, source_name, k=None):
    from . import particles
    grp = _part(context, particles.GROUP, "group", root, group_name)
    src = _part(context, k or particles.EMITTER, "source", root, source_name)
    src.b4d_pe_group = grp
    return grp, src


def _gravity(context, grp, accel):
    g = _part(context, "pt_gravity", "fall", grp, "Gravity")
    g.b4d_pf_accel = accel
    return g


def _swirl(context, grp, strength, scale, name="Turbulence"):
    t = _part(context, "pt_turbulence", "swirl", grp, name)
    t.b4d_pf_strength = strength
    t.b4d_pf_scale = scale
    return t


def _fade(context, grp, points, name="Fade Out"):
    """A Data Mapper on Opacity over each particle's life, through points (age 0..1, opacity 0..1)."""
    from . import particles_nodes as pn
    m = _part(context, "pt_datamapper", "fade", grp, name)
    m.b4d_pm_target = "OPACITY"
    m.b4d_pm_lower, m.b4d_pm_upper = 0.0, 100.0
    curve = pn.curve_group(m).nodes["Curve"].mapping
    pts = curve.curves[0].points
    pts[0].location, pts[1].location = points[0], points[-1]
    for xy in points[1:-1]:
        pts.new(*xy)
    curve.update()
    return m


def _sparks(context, root):
    grp, src = _start(context, root, "Sparks", "Spark Source")
    src.rotation_euler = (math.pi / 2, 0.0, 0.0)      # the flight axis (Blender +Y) turned up
    src.b4d_pe_shape = "POINT"
    src.b4d_pe_rate = 250.0
    src.b4d_pe_speed = 650.0
    src.b4d_pe_speed_var = 400.0
    src.b4d_pe_spread = math.radians(55.0)
    src.b4d_pe_life = 30.0
    src.b4d_pe_life_var = 24.0
    src.b4d_pe_pradius = 1.2
    src.b4d_pe_pradius_var = 0.8
    grp.b4d_pg_render = "STREAKS"
    grp.b4d_pg_draw = "ARROWS"
    grp.b4d_pg_core = (1.0, 0.92, 0.65)
    grp.b4d_pg_glow_color = (1.0, 0.4, 0.04)
    grp.b4d_pg_glow = 25.0
    grp.b4d_pg_length = 1.3
    _gravity(context, grp, 981.0)
    _fade(context, grp, [(0.0, 1.0), (0.6, 0.9), (1.0, 0.0)])
    return [grp]


def _magic_dust(context, root):
    grp, src = _start(context, root, "Dust", "Dust Source")
    src.b4d_pe_shape = "SPHERE"
    src.b4d_pe_radius = 40.0
    src.b4d_pe_direction = "RANDOM"
    src.b4d_pe_rate = 80.0
    src.b4d_pe_speed = 25.0
    src.b4d_pe_speed_var = 30.0
    src.b4d_pe_life = 70.0
    src.b4d_pe_life_var = 40.0
    src.b4d_pe_pradius = 4.0
    src.b4d_pe_pradius_var = 3.0
    src.b4d_pe_color = (1.0, 0.62, 0.12)
    grp.b4d_pg_render = "SHAPES"
    grp.b4d_pg_shape = "STAR"
    grp.b4d_pg_shading = "GLOW"
    grp.b4d_pg_glow = 3.0
    grp.b4d_pg_spin = 120.0
    _swirl(context, grp, 70.0, 80.0, "Swirl")
    _fade(context, grp, [(0.0, 0.0), (0.12, 1.0), (0.65, 0.85), (1.0, 0.0)], "Twinkle In and Out")
    return [grp]


def _confetti(context, root):
    grp, src = _start(context, root, "Confetti", "Popper")
    src.rotation_euler = (math.pi / 2, 0.0, 0.0)      # fired upward
    src.b4d_pe_mode = "SHOT"
    src.b4d_pe_count = 400
    src.b4d_pe_start = 1
    src.b4d_pe_shape = "POINT"
    src.b4d_pe_speed = 900.0
    src.b4d_pe_speed_var = 600.0
    src.b4d_pe_spread = math.radians(35.0)
    src.b4d_pe_life = 150.0
    src.b4d_pe_life_var = 40.0
    src.b4d_pe_pradius = 5.0
    src.b4d_pe_pradius_var = 2.0
    src.b4d_pe_color_mode = "RANDOM"
    grp.b4d_pg_render = "SHAPES"
    grp.b4d_pg_shape = "SQUARE"
    grp.b4d_pg_shading = "UNLIT"
    grp.b4d_pg_spin = 400.0
    _gravity(context, grp, 350.0)
    drag = _part(context, "pt_friction", "drag", grp, "Air")
    drag.b4d_pf_friction = 70.0
    _swirl(context, grp, 250.0, 60.0, "Flutter")
    _fade(context, grp, [(0.0, 1.0), (0.85, 1.0), (1.0, 0.0)])
    return [grp]


def _sky(context, root, group_name):
    """A wide flat source 10 m above the drop point, pointing down."""
    grp, src = _start(context, root, group_name, "Sky")
    src.location = (0.0, 0.0, 10.0)
    src.rotation_euler = (-math.pi / 2, 0.0, 0.0)
    src.b4d_pe_shape = "RECTANGLE"
    src.b4d_pe_size = (2000.0, 2000.0, 0.0)
    return grp, src


def _snow(context, root):
    grp, src = _sky(context, root, "Snow")
    src.b4d_pe_rate = 600.0
    src.b4d_pe_speed = 90.0
    src.b4d_pe_speed_var = 40.0
    src.b4d_pe_life = 300.0
    src.b4d_pe_pradius = 4.5
    src.b4d_pe_pradius_var = 3.0
    src.b4d_pe_color = (0.95, 0.97, 1.0)
    grp.b4d_pg_render = "SHAPES"
    grp.b4d_pg_shape = "DOT"
    grp.b4d_pg_shading = "UNLIT"
    _swirl(context, grp, 60.0, 250.0, "Drift")
    return [grp]


def _rain(context, root):
    grp, src = _sky(context, root, "Rain")
    src.b4d_pe_rate = 2500.0
    src.b4d_pe_speed = 900.0
    src.b4d_pe_speed_var = 150.0
    src.b4d_pe_spread = math.radians(3.0)
    src.b4d_pe_life = 30.0
    src.b4d_pe_pradius = 0.5
    grp.b4d_pg_render = "STREAKS"
    grp.b4d_pg_draw = "TICKS"
    grp.b4d_pg_core = (0.85, 0.9, 1.0)
    grp.b4d_pg_glow_color = (0.45, 0.55, 0.75)
    grp.b4d_pg_glow = 1.5
    grp.b4d_pg_length = 2.5
    grp.b4d_pg_opacity = 55.0
    return [grp]


def _bird_mesh():
    """A starling stand-in in cm, nose +Z: about 20 cm long, 40 cm across pointed, swept-back wings."""
    v = [(0, 0, 10), (0, 2, 2), (2.5, 0, 1), (0, -2, 1), (-2.5, 0, 1), (0, 0, -7),           # body 0-5
         (0, 0, -6), (-3, 0, -11), (3, 0, -11),                                              # tail 6-8
         (-2, 0, 3), (-11, 0, -1), (-20, 0, -8), (-2, 0, -4),                                # left wing 9-12
         (2, 0, 3), (11, 0, -1), (20, 0, -8), (2, 0, -4)]                                    # right wing 13-16
    f = [(0, 2, 1), (0, 1, 4), (0, 4, 3), (0, 3, 2), (5, 1, 2), (5, 4, 1), (5, 3, 4), (5, 2, 3),
         (6, 7, 8), (9, 10, 11, 12), (13, 16, 15, 14)]
    return v, f


def _fish_mesh():
    """A sardine stand-in in cm, nose +Z: about 20 cm long, slim and tall-sided, with a forked tail."""
    rings = [(5.0, 1.0, 1.9), (0.0, 1.3, 2.6), (-5.0, 0.8, 1.6), (-8.0, 0.25, 0.5)]   # (z, half width, half height)
    v = [(0.0, 0.0, 9.0)]
    for z, w, h in rings:
        for i in range(8):
            a = i * math.pi / 4
            v.append((w * math.sin(a), h * math.cos(a), z))
    f = [(0, 1 + (i + 1) % 8, 1 + i) for i in range(8)]
    for r in range(len(rings) - 1):
        a, b = 1 + r * 8, 1 + (r + 1) * 8
        f += [(a + i, a + (i + 1) % 8, b + (i + 1) % 8, b + i) for i in range(8)]
    last = 1 + (len(rings) - 1) * 8
    f.append(tuple(last + i for i in range(8)))
    t = len(v)
    v += [(0.0, 0.0, -8.5), (0.0, 2.8, -11.5), (0.0, 0.0, -10.0), (0.0, -2.8, -11.5),     # forked tail
          (0.0, 2.4, 2.0), (0.0, 3.6, -1.0), (0.0, 2.4, -2.0)]                               # dorsal fin
    f += [(t, t + 1, t + 2), (t, t + 2, t + 3), (t + 4, t + 5, t + 6)]
    return v, f


def _swarm(context, root, group_name, source_name, count, area, speed, space, separate, align, cohere,
           size, size_var, path_radius):
    """A flock: a cloud of count particles born at once, heading roughly one way, that line up and fly together (Flock);
    a Follow Spline ready for a spline (until one is set it does nothing)."""
    grp, src = _start(context, root, group_name, source_name)
    src.b4d_pe_mode = "SHOT"
    src.b4d_pe_count = count
    src.b4d_pe_start = 1
    src.b4d_pe_shape = "CUBE"
    src.b4d_pe_size = area
    src.b4d_pe_direction = "AXIS"                    # roughly one way (level, along the emitter's flight axis),
    src.b4d_pe_spread = math.radians(60.0)            # as a flock already flying: it settles into one within seconds
    src.b4d_pe_speed = speed
    src.b4d_pe_life = 0.0                             # they live for the whole shot
    src.b4d_pe_pradius = size
    src.b4d_pe_pradius_var = size_var
    fl = _part(context, "pt_flock", "flock", grp, "Flock")
    fl.b4d_fl_speed, fl.b4d_fl_space, fl.b4d_fl_separate = speed, space, separate
    fl.b4d_fl_align, fl.b4d_fl_cohere = align, cohere
    fs = _part(context, "pt_followspline", "path", grp, "Follow Spline")
    fs.b4d_fs_speed = speed
    fs.b4d_fs_radius = path_radius
    fs.b4d_pf_response = 60.0
    return grp, src


def _birds(context, root):
    # starlings (murmuration footage, Kettering): ~20 cm birds, 10 to 15 m/s, about a metre to the nearest bird,
    # the flock a wide thin sheet
    grp, _src = _swarm(context, root, "Starlings", "Flock Source", count=2000, area=(4000.0, 4000.0, 400.0),
                       speed=1200.0, space=120.0, separate=1500.0, align=150.0, cohere=60.0,
                       size=10.0, size_var=2.0, path_radius=600.0)
    standin(context, root, "Stand-in Bird", *_bird_mesh(), color=(0.025, 0.025, 0.03), metallic=0.3, roughness=0.35)
    return [grp]


def _fish(context, root):
    # a bait ball (Bonaire footage): ~20 cm silver fish packed under a body length apart, all parallel
    grp, _src = _swarm(context, root, "Sardines", "School Source", count=600, area=(400.0, 250.0, 250.0),
                       speed=120.0, space=15.0, separate=150.0, align=250.0, cohere=80.0,
                       size=10.0, size_var=1.5, path_radius=80.0)
    standin(context, root, "Stand-in Fish", *_fish_mesh(), color=(0.85, 0.88, 0.9), metallic=0.8, roughness=0.3)
    return [grp]


def _ball_mesh(r, rings=8, segs=12):
    """A ball of radius r (cm)."""
    v = [(0.0, 0.0, r)]
    for i in range(1, rings):
        t = math.pi * i / rings
        v += [(r * math.sin(t) * math.cos(2 * math.pi * j / segs), r * math.sin(t) * math.sin(2 * math.pi * j / segs),
               r * math.cos(t)) for j in range(segs)]
    v.append((0.0, 0.0, -r))
    f = [(0, 1 + (j + 1) % segs, 1 + j) for j in range(segs)]
    for i in range(rings - 2):
        a, b = 1 + i * segs, 1 + (i + 1) * segs
        f += [(a + j, a + (j + 1) % segs, b + (j + 1) % segs, b + j) for j in range(segs)]
    last, a = len(v) - 1, 1 + (rings - 2) * segs
    f += [(last, a + j, a + (j + 1) % segs) for j in range(segs)]
    return v, f


def collider(ob):
    """Make particles hit ob: a Collider Body tag on a mesh (if it has no body yet); other objects with a surface (3D
    text, an extruded curve) are marked as particle colliders, as Blender's bodies take only meshes."""
    if ob.type != "MESH":
        ob["b4d_collider"] = True
        return
    if ob.rigid_body is None:
        with bpy.context.temp_override(object=ob, active_object=ob, selected_objects=[ob], selected_editable_objects=[ob]):
            bpy.ops.rigidbody.object_add(type="PASSIVE")


def _marbles(context, root):
    # glass marbles (drop footage + physics): 16 mm across; on a hard floor they keep about 80% of their speed
    # into it (70 to 90%), so each bounce is about two thirds as high as the last
    grp, src = _start(context, root, "Marbles", "Hand")
    src.location = (0.0, 0.0, 1.0)                    # a metre above where it is dropped
    src.rotation_euler = (-math.pi / 2, 0.0, 0.0)     # thrown down, gently
    src.b4d_pe_mode = "SHOT"
    src.b4d_pe_count = 40
    src.b4d_pe_start = 1
    src.b4d_pe_shape = "SPHERE"
    src.b4d_pe_radius = 8.0
    src.b4d_pe_speed = 60.0
    src.b4d_pe_speed_var = 60.0
    src.b4d_pe_spread = math.radians(40.0)
    src.b4d_pe_life = 0.0
    src.b4d_pe_pradius = 0.8
    _gravity(context, grp, 981.0)
    hit = _part(context, "pt_collide", "hit", grp, "Floor Hit")
    hit.b4d_pc_bounce = 80.0
    hit.b4d_pc_friction = 4.0
    me = bpy.data.meshes.new("Floor")
    me.from_pydata([(-1.5, -1.5, 0.0), (1.5, -1.5, 0.0), (1.5, 1.5, 0.0), (-1.5, 1.5, 0.0)], [], [(0, 1, 2, 3)])
    floor = bpy.data.objects.new("Floor", me)
    floor["b4d_fx_role"] = "floor"
    context.collection.objects.link(floor)
    floor.parent = root
    collider(floor)
    for name, tint in (("Stand-in Marble Blue", (0.25, 0.5, 0.95)), ("Stand-in Marble Green", (0.3, 0.85, 0.45)),
                       ("Stand-in Marble Amber", (1.0, 0.6, 0.15)), ("Stand-in Marble Clear", (0.92, 0.96, 1.0))):
        standin(context, root, name, *_ball_mesh(0.8), color=tint, roughness=0.02,
                transmission_weight=1.0, ior=1.5)
    return [grp]


def _drive(ob, path, src, src_path, expr, index=-1, fps=False):
    """A driver on ob's path: expr of var (src's src_path), frame, and fps (the scene's frame rate) if asked."""
    fc = ob.driver_add(path, index) if index >= 0 else ob.driver_add(path)
    d = fc.driver
    d.type = "SCRIPTED"
    v = d.variables.new()
    v.name = "var"
    v.targets[0].id = src
    v.targets[0].data_path = src_path
    if fps:
        r = d.variables.new()
        r.name = "fps"
        r.targets[0].id_type = "SCENE"
        r.targets[0].id = bpy.context.scene
        r.targets[0].data_path = "render.fps"
    d.expression = expr
    return fc


def _fireworks(context, root):
    # a 5 inch aerial shell (480 fps footage): it climbs (as thrown up: slowing all the way) for about 5.5 s to some
    # 150 m, trailing sparks; then about 180 stars leave at over 100 m/s, but they are small and air slows them within
    # a second (the burst swells to about 100 m across, then stops); they sag slowly, twinkle and burn out in 2 to 3 s
    from . import particles
    trail = _part(context, particles.GROUP, "trail", root, "Rising Trail")
    stars = _part(context, particles.GROUP, "group", root, "Stars")
    shell = _part(context, particles.EMITTER, "shell", root, "Shell")
    burst = _part(context, particles.EMITTER, "burst", shell, "Burst")
    shell.b4d_pe_group, burst.b4d_pe_group = trail, stars
    burst.b4d_pe_start = 132                              # 5.5 s at 24 fps: 148 m up
    # the shell's height: thrown up so it stops at the top on the Burst Frame (Gravity 9.81 m/s2), and stays there
    _drive(shell, "location", burst, "b4d_pe_start",
           "9.81 * min(frame / fps, var / fps) * (var / fps - min(frame / fps, var / fps) / 2)", index=2, fps=True)
    _drive(shell, "b4d_pe_stop", burst, "b4d_pe_start", "var")
    shell.rotation_euler = (-math.pi / 2, 0.0, 0.0)  # its sparks fall back behind it
    shell.b4d_pe_shape = "POINT"
    shell.b4d_pe_rate = 90.0
    shell.b4d_pe_speed = 300.0
    shell.b4d_pe_speed_var = 300.0
    shell.b4d_pe_spread = math.radians(25.0)
    shell.b4d_pe_life = 14.0
    shell.b4d_pe_life_var = 10.0
    shell.b4d_pe_pradius = 6.0
    trail.b4d_pg_render = "STREAKS"
    trail.b4d_pg_draw = "ARROWS"
    trail.b4d_pg_core = (1.0, 0.9, 0.6)
    trail.b4d_pg_glow_color = (1.0, 0.5, 0.1)
    trail.b4d_pg_glow = 12.0
    trail.b4d_pg_length = 1.0
    tg = _gravity(context, trail, 981.0)
    tg.name, tg["b4d_fx_role"] = "Trail Gravity", "trail_fall"
    _fade(context, trail, [(0.0, 1.0), (0.5, 0.7), (1.0, 0.0)], "Trail Fade")["b4d_fx_role"] = "trail_fade"
    burst.b4d_pe_mode = "SHOT"
    burst.b4d_pe_count = 180
    burst.b4d_pe_shape = "POINT"
    burst.b4d_pe_direction = "RANDOM"
    burst.b4d_pe_speed = 12500.0                       # 125 m/s; with the drag below the ball grows to ~50 m radius
    burst.b4d_pe_speed_var = 1500.0
    burst.b4d_pe_life = 60.0
    burst.b4d_pe_life_var = 18.0
    burst.b4d_pe_pradius = 55.0                       # a burning star and its flame, as the eye (and camera) sees it
    burst.b4d_pe_pradius_var = 15.0
    stars.b4d_pg_render = "STREAKS"
    stars.b4d_pg_draw = "ARROWS"
    stars.b4d_pg_core = (1.0, 0.45, 0.4)
    stars.b4d_pg_glow_color = (1.0, 0.06, 0.12)
    stars.b4d_pg_glow = 20.0                          # (much brighter and the red burns out to white)
    stars.b4d_pg_length = 3.0
    drag = _part(context, "pt_friction", "drag", stars, "Air")
    drag.b4d_pf_friction = 92.0                       # keeps 8% of its speed a second: slows with a 0.4 s time constant
    _gravity(context, stars, 981.0)
    _fade(context, stars, [(0.0, 1.0), (0.62, 1.0), (0.72, 0.35), (0.78, 1.0), (0.85, 0.3), (0.9, 0.9), (1.0, 0.0)],
          "Twinkle and Burn Out")
    return [trail, stars]


def _curve(m, points):
    """Set Data Mapper m's curve through points (x, y), the first and last as its ends."""
    from . import particles_nodes as pn
    curve = pn.curve_group(m).nodes["Curve"].mapping
    pts = curve.curves[0].points
    pts[0].location, pts[1].location = points[0], points[-1]
    for xy in points[1:-1]:
        pts.new(*xy)
    curve.update()


def _cloud(context, grp, density, voxel, noise_scale, drag, rise, swirl, spread, colors, fire, fade, size=150.0):
    """A Particle Group that renders as one cloud (smoke and fire), with what a burning cloud needs: Air drag, a
    buoyant Rise (negative gravity), Billows (turbulence: strength, scale, frequency), a Spread mapper on the puffs'
    size (lower %, upper %, curve), a Color mapper over life (position, colour), a Fire mapper on its light (upper,
    curve) and a Fade on its opacity (curve). Sizes in cm, as on the parts' pages."""
    from . import particles, particles_nodes as pn
    grp.b4d_pg_render = "VOLUME"
    grp.b4d_pg_draw = "RADIUS"
    grp.b4d_pg_density = density
    grp.b4d_pg_vol_size = size
    grp.b4d_pg_vol_grow = 0.0
    grp.b4d_pg_voxel = voxel
    grp.b4d_pg_noise = 85.0
    grp.b4d_pg_noise_scale = noise_scale
    cyc = getattr(context.scene, "cycles", None)      # thick smoke is light only with light bouncing inside it
    if cyc is not None and cyc.volume_bounces < 4:
        cyc.volume_bounces = 4
    _part(context, "pt_friction", "drag", grp, "Air").b4d_pf_friction = drag
    _part(context, "pt_gravity", "rise", grp, "Hot Air Rises").b4d_pf_accel = rise
    t = _part(context, "pt_turbulence", "swirl", grp, "Billows")
    t.b4d_pf_strength, t.b4d_pf_scale, t.b4d_pf_frequency = swirl
    sp = _part(context, "pt_datamapper", "spread", grp, "Swell")
    sp.b4d_pm_target = "RADIUS"
    sp.b4d_pm_lower, sp.b4d_pm_upper = spread[0], spread[1]
    _curve(sp, spread[2])
    heat = _part(context, "pt_colormapper", "heat", grp, "Color over Life")
    els = pn.ramp_group(heat).nodes["Gradient"].color_ramp.elements
    els[0].position, els[0].color = colors[0][0], (*colors[0][1], 1.0)
    els[1].position, els[1].color = colors[-1][0], (*colors[-1][1], 1.0)
    for pos, rgb in colors[1:-1]:
        els.new(pos).color = (*rgb, 1.0)
    f = _part(context, "pt_datamapper", "fire", grp, "Fire")
    f.b4d_pm_target = "LUMINANCE"
    f.b4d_pm_lower, f.b4d_pm_upper = 0.0, fire[0]
    _curve(f, fire[1])
    fd = _part(context, "pt_datamapper", "fade", grp, "Fade Out")
    fd.b4d_pm_target = "OPACITY"
    fd.b4d_pm_lower, fd.b4d_pm_upper = 0.0, 100.0
    _curve(fd, fade)


# a fuel fireball's colour over its life (high-speed footage): white vapour, white-yellow at ignition, orange, the
# flame going out to soot (dark brown, then black-grey), the smoke greying as it thins
_FIREBALL = [(0.0, (0.8, 0.82, 0.85)), (0.015, (0.35, 0.2, 0.05)), (0.1, (0.28, 0.1, 0.02)), (0.22, (0.1, 0.035, 0.012)),
             (0.33, (0.03, 0.028, 0.026)), (1.0, (0.22, 0.21, 0.2))]
# (fire is mostly its own light: the cloud is dark and sooty, and burns in its colour's hue as bright as the Fire mapper
# says, yellow-orange to orange to red as it cools; soot is near black; the smoke greys as it thins)


def _blast(context, root, up_only):
    """A fuel fireball (propane tank footage at 1000 fps; fireball size and time from the fuel: some 20 m across,
    burning about 1.7 s, for 50 kg). up_only: on the ground, a half ball rolling out and up; else a whole ball."""
    from . import particles
    grp, src = _start(context, root, "Fireball", "Blast")
    src.rotation_euler = (math.pi / 2, 0.0, 0.0)      # the flight axis up
    src.b4d_pe_mode = "SHOT"
    src.b4d_pe_count = 1000
    src.b4d_pe_start = 1
    src.b4d_pe_shape = "SPHERE"
    src.b4d_pe_radius = 150.0
    src.b4d_pe_direction = "AXIS" if up_only else "RANDOM"
    src.b4d_pe_spread = math.radians(85.0)
    src.b4d_pe_speed = 3000.0 if up_only else 2200.0  # Air drag stops them some 7 to 10 m out: the fireball's edge
    src.b4d_pe_speed_var = 1800.0
    src.b4d_pe_life = 144.0                            # 6 s: fire for the first ~1.7 s, smoke for the rest; lives that
    src.b4d_pe_life_var = 110.0                        # differ a lot make some puffs soot while others still burn
    src.b4d_pe_pradius = 90.0
    src.b4d_pe_pradius_var = 45.0
    _cloud(context, grp, density=4.0, voxel=12.0, noise_scale=90.0, drag=95.0, rise=-1800.0,
           swirl=(600.0, 600.0, 0.6),
           spread=(100.0, 320.0, [(0.0, 0.0), (0.08, 0.45), (0.3, 0.75), (1.0, 1.0)]),
           colors=_FIREBALL, fire=(2.2, [(0.0, 0.0), (0.02, 1.0), (0.08, 0.55), (0.2, 0.15), (0.27, 0.0), (1.0, 0.0)]),
           fade=[(0.0, 1.0), (0.6, 0.85), (1.0, 0.0)], size=120.0)
    return [grp]


def _explosion_ground(context, root):
    return _blast(context, root, True)


def _explosion_air(context, root):
    made = _blast(context, root, False)
    if not root.get("_b4d_fx_on_model"):
        part(root, "source").location = (0.0, 0.0, 15.0)
    return made


# A ~20 kt surface burst (Trinity 1945: 21 kt on a 30 m tower; Upshot-Knothole Grable 1953: 15 kt; Glasstone & Dolan,
# The Effects of Nuclear Weapons, 1977, ch. 2), built as a 1:40 scale model in Blender's smoke simulation:
#   - the fireball: Taylor-Sedov, R = 1.03 (E t^2 / rho)^(1/5): 130 m at 25 ms for E = 8.8e13 J, rho = 1.2 kg/m3,
#     as measured off the Trinity films; Glasstone's breakaway radius 110 W^0.4 ft = 111 m. Too bright to look at for
#     about 2 s, then a dull red glow for a few seconds more, the cloud red-brown with nitrogen oxides;
#   - the rise: a buoyant thermal (Morton, Taylor & Turner 1956; Scorer 1957), z = c (B t^2)^(1/4), widening as
#     r ~ 0.25 z. For the heat left in the fireball, B = g Q / (rho cp T) ~ 1e9 m4/s2 and c ~ 1.9 (fitted to Glasstone's
#     table for 1 Mt scaled by W^(1/4)): about 1 km up at 10 s, 1.7 km at 25 s, 2.1 km at 40 s, rising ~90 m/s at
#     first. The rising hot gas rolls into a ring (the cap) and draws a stem of dust up under it (Rayleigh-Taylor);
#     a skirt of dust is thrown out along the ground by the blast;
#   - the model: a 3 m fireball (1:40). A buoyant flow at 1:N runs sqrt(N) faster (Froude scaling): ~6x faster than
#     the real thing, the time-lapse test films are shown at. Measured in this simulation (96 voxels + Turbulence):
#     the cloud top is 21 m up at frame 40, 26 m at 70, 31 m at 100, 36 m at 130, i.e. 0.8 to 1.4 km at full size;
#     it grows as t^0.46, near the thermal's t^0.5; by frame 100 the cap is ~37 m across over a stem ~9 m across.
#   A mushroom from about frame 40, the cap grey by 130. Bake (or play) time on an M-series Mac: ~50 s for 150
#   frames. (A coarse simulation is chaotic: a different Detail gives a different cloud, not always as round.)
_NUKE_R = 3.0                                         # the fireball's radius in m (a 1:40 model of ~120 m)


def _ring(r, depth):
    import bmesh

    def make(bm):
        bmesh.ops.create_cone(bm, cap_ends=False, segments=48, radius1=r, radius2=r, depth=depth)
    return make


def _ico(r):
    import bmesh

    def make(bm):                                     # an even ball, shaded smooth, to push its gas out evenly
        bmesh.ops.create_icosphere(bm, subdivisions=3, radius=r)
        for f in bm.faces:
            f.smooth = True
    return make


def _inflow(f, frames):
    """Give off only over these frames (Blender: Use Flow, keyframed)."""
    a, b = frames
    for fr, on in ((a - 1, False), (a, True), (b, False)):
        f.use_inflow = on
        f.keyframe_insert("use_inflow", frame=fr)


def _keys(socket, keys, f0):
    for fr, v in keys:
        socket.default_value = v
        socket.keyframe_insert("default_value", frame=f0 + fr)


def _nuke_look(out, f0):
    """The cloud's volume material: thick, sunlit smoke; fire glowing inside the fireball's own gas (its colour tells it
    from the dust's), white-hot at first and cooling; the cap turning from red-brown towards grey as it cools. Read
    from the smoke's own grids (density and colour), so the Rendered viewport shows it as the final render does."""
    mat = bpy.data.materials.new("Mushroom Cloud")
    mat.use_nodes = True
    nt = mat.node_tree
    o = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    for n in [n for n in nt.nodes if n.type != "OUTPUT_MATERIAL"]:
        nt.nodes.remove(n)
    L = nt.links.new
    vi = nt.nodes.new("ShaderNodeVolumeInfo")
    pv = nt.nodes.new("ShaderNodeVolumePrincipled")
    # the cap stays a solid cauliflower as it spreads and thins (Grable): all but the faintest smoke reads as solid
    # (thin smoke counts nearly as much as thick), and the faintest wisps at its edge are cut away
    solid = nt.nodes.new("ShaderNodeMapRange"); solid.clamp = True; solid.label = "Solid Smoke"
    solid.inputs[1].default_value, solid.inputs[2].default_value = 0.01, 0.2
    L(vi.outputs["Density"], solid.inputs[0])
    curve = nt.nodes.new("ShaderNodeMath"); curve.operation = "POWER"; curve.inputs[1].default_value = 0.7
    L(solid.outputs[0], curve.inputs[0])
    thick = nt.nodes.new("ShaderNodeMath"); thick.operation = "MULTIPLY"; thick.label = "Thickness"
    thick.inputs[1].default_value = 80.0              # solid billows that still take the sun
    L(curve.outputs[0], thick.inputs[0]); L(thick.outputs[0], pv.inputs["Density"])
    floor_ = nt.nodes.new("ShaderNodeMath"); floor_.operation = "MAXIMUM"; floor_.inputs[1].default_value = 0.001
    L(vi.outputs["Density"], floor_.inputs[0])
    col = nt.nodes.new("ShaderNodeVectorMath"); col.operation = "DIVIDE"      # the colour grid holds colour x density
    L(vi.outputs["Color"], col.inputs[0]); L(floor_.outputs[0], col.inputs[1])
    # sunlit smoke is light tan (Grable 1953): the fireball's pink-brown, the dust's cream, mostly tan
    cool = nt.nodes.new("ShaderNodeMix"); cool.data_type = "RGBA"; cool.label = "Smoke Color"
    L(col.outputs[0], cool.inputs["A"]); cool.inputs["B"].default_value = (0.86, 0.78, 0.68, 1.0)
    _keys(cool.inputs["Factor"], [(0, 0.55), (40, 0.7), (130, 0.8)], f0)
    L(cool.outputs["Result"], pv.inputs["Color"])
    # where the fireball's own gas is (its colour marks it: far redder, R - B, than the dust), and how hot it is
    # next to the rest of the cloud just then: the hottest part of it glows (the coarse simulation spreads its
    # heat out far faster than a real fireball cools, so the heat is read against its own falling peak)
    sep = nt.nodes.new("ShaderNodeSeparateColor"); L(col.outputs[0], sep.inputs[0])
    rb = nt.nodes.new("ShaderNodeMath"); rb.operation = "SUBTRACT"
    L(sep.outputs[0], rb.inputs[0]); L(sep.outputs[2], rb.inputs[1])
    share = nt.nodes.new("ShaderNodeMapRange"); share.clamp = True; share.label = "Fireball Gas"
    share.inputs[1].default_value, share.inputs[2].default_value = 0.25, 0.6
    L(rb.outputs[0], share.inputs[0])
    heat = nt.nodes.new("ShaderNodeAttribute"); heat.attribute_name = "heat"   # the smoke's own heat grid (Volume
    gain = nt.nodes.new("ShaderNodeMath"); gain.operation = "MULTIPLY"          # Info's Temperature reads 0 for it)
    gain.label = "Heat against its peak"
    L(heat.outputs["Fac"], gain.inputs[0])
    _keys(gain.inputs[1], [(0, 0.5), (10, 0.5), (30, 0.85), (45, 1.2), (60, 1.8), (100, 4.5), (140, 11.0)], f0)
    hot = nt.nodes.new("ShaderNodeMath"); hot.operation = "MULTIPLY"; hot.use_clamp = True
    L(share.outputs[0], hot.inputs[0]); L(gain.outputs[0], hot.inputs[1])
    ramp = nt.nodes.new("ShaderNodeValToRGB"); ramp.label = "Fire Color"
    els = ramp.color_ramp.elements
    els[0].position, els[0].color = 0.08, (0.0, 0.0, 0.0, 1.0)
    els[1].position, els[1].color = 1.0, (1.0, 0.85, 0.6, 1.0)
    els.new(0.3).color = (0.55, 0.07, 0.0, 1.0)
    els.new(0.6).color = (1.0, 0.32, 0.04, 1.0)
    L(hot.outputs[0], ramp.inputs[0])
    flash = nt.nodes.new("ShaderNodeMix"); flash.data_type = "RGBA"; flash.label = "Flash"
    L(ramp.outputs[0], flash.inputs["A"]); flash.inputs["B"].default_value = (1.0, 0.97, 0.9, 1.0)
    _keys(flash.inputs["Factor"], [(0, 1.0), (3, 0.8), (10, 0.0)], f0)
    there = nt.nodes.new("ShaderNodeMapRange"); there.clamp = True          # light only where there is gas: a volume
    there.inputs[1].default_value, there.inputs[2].default_value = 0.0, 0.1  # glows by its colour whatever its density
    L(vi.outputs["Density"], there.inputs[0])
    lit = nt.nodes.new("ShaderNodeVectorMath"); lit.operation = "SCALE"
    L(flash.outputs["Result"], lit.inputs[0]); L(there.outputs[0], lit.inputs["Scale"])
    L(lit.outputs[0], pv.inputs["Emission Color"])
    # brightness: blinding for the first moments (Trinity, Badger), then the heat inside keeps glowing through the
    # whole rise (Grable: the cap's underside and core still orange-red long after)
    _keys(pv.inputs["Emission Strength"], [(0, 120.0), (2, 48.0), (7, 27.0), (19, 14.0), (39, 10.0), (69, 9.0),
                                           (109, 8.0), (159, 7.0)], f0)
    L(pv.outputs[0], o.inputs["Volume"])
    out.data.materials.clear()
    out.data.materials.append(mat)
    return mat


def _explosion_nuclear(context, root):
    from . import fluids
    R = _NUKE_R
    sc = context.scene
    f0 = sc.frame_start                               # detonation on the first frame
    out, d = _fluid_output(context, root, True, (-7 * R, -7 * R, 0.0), (7 * R, 7 * R, 20 * R), 96, frames=150)
    # no box on screen: the box is only its eight corners (the simulation and the render use its bounds)
    me = bpy.data.meshes.new("Mushroom Cloud Box")
    me.from_pydata([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], [], [])
    old = out.data
    out.data = me
    if old.users == 0:
        bpy.data.meshes.remove(old)
    out.display_type = "TEXTURED"                     # the smoke without the box's wire frame round it
    d.alpha, d.beta = 0.0, 4.5                        # it rises on its heat, not its thickness
    d.vorticity = 0.05
    d.time_scale = 4.0                                # (the model's own clock, see above)
    d.timesteps_max = 8                               # room for the fast first moments at that clock
    d.use_dissolve_smoke = False                      # the cloud stays; it only thins as it spreads
    d.use_adaptive_domain, d.adapt_margin, d.adapt_threshold = True, 4, 0.005
    d.use_collision_border_bottom = True
    d.use_noise, d.noise_scale, d.noise_strength = True, 2, 1.0
    d.noise_pos_scale, d.noise_time_anim = 2.0, 0.1
    d.cache_frame_start = f0
    # the fireball: hot gas let go 80 m up (the tower and the fireball's own lift), rising and swelling
    ball = _fluid_source(context, root, "Fireball", _ico(R), (0.0, 0.0, 2.0 * R), "FLUID_FLOW")
    # the stem: dust drawn up off the ground under the cloud, barely warm
    stem = _fluid_source(context, root, "Stem Dust", _disc(0.3 * R, 0.15 * R), (0.0, 0.0, 0.08 * R), "FLUID_FLOW",
                         role="stem")
    # the skirt: dust thrown out along the ground by the blast
    skirt = _fluid_source(context, root, "Ground Skirt", _ring(1.2 * R, 0.12 * R), (0.0, 0.0, 0.07 * R), "FLUID_FLOW",
                          role="skirt")
    for ob, temp, dens, color, frames in (
            (ball, 4.0, 1.0, (0.9, 0.35, 0.2), (f0, f0 + 7)),            # red-brown (nitrogen oxides)
            (stem, 0.1, 0.8, (0.8, 0.72, 0.62), (f0 + 5, f0 + 150)),    # desert dust
            (skirt, 0.0, 0.8, (0.9, 0.86, 0.78), (f0 + 1, f0 + 7))):     # pale, as Grable's
        f = fluids.flow(ob)
        f.flow_type, f.flow_behavior, f.flow_source = "SMOKE", "INFLOW", "MESH"
        f.use_plane_init, f.volume_density, f.surface_distance = False, 1.0, 1.5
        f.temperature, f.density, f.smoke_color = temp, dens, color
        f.use_initial_velocity = True
        f.velocity_factor = 0.0                       # (the sources never move: none of their own motion, which the
        _inflow(f, frames)                            # build's placing would otherwise add as a lopsided first kick)
    fb = fluids.flow(ball)
    fb.velocity_coord, fb.velocity_normal = (0.0, 0.0, 4.0), 4.0  # a push up and out as it lets go
    fb.surface_distance = 0.5                         # (the ball itself, clear of the ground)
    fluids.flow(stem).velocity_coord = (0.0, 0.0, 2.0)          # the afterwind drawing dust up into the cap
    fluids.flow(skirt).velocity_normal = 7.0
    _nuke_look(out, f0)
    # the cap: in the real cloud the hot core rises faster than its rim, so the top rolls outward and over into a ring
    # (the toroidal cap) while the stem stays narrow. At this grid size the simulation cannot resolve that roll, so a
    # gentle sideways push (a Force field along the cloud's axis, acting only in a band 1.3 R high round the cap's
    # middle) spreads the cap as it rises; its keys follow the cap's measured height. The cloud's own Output listens to
    # this field alone (its Effector collection), so other fields in the scene leave it be; the field reaches 4 R out.
    fcol = bpy.data.collections.new("Mushroom Cloud Forces")  # (not in the scene's tree: only the Output reads it)
    fcol["b4d_auto"] = True                 # Blenda's own: never listed in the Object Manager (nothing_hidden.AUTO_COLL)
    fcol.use_fake_user = True
    cap = bpy.data.objects.new("Cap Spread", None)
    cap["b4d_fx_role"] = "spread"
    context.collection.objects.link(cap)
    fcol.objects.link(cap)
    cap.parent = root
    with context.temp_override(object=cap, active_object=cap, selected_objects=[cap]):
        bpy.ops.object.forcefield_toggle()            # (an empty's field slot only comes from Blender's own toggle)
    cap.field.type = "FORCE"
    cap.field.shape = "LINE"
    cap.field.strength = 1.0
    cap.field.falloff_type = "TUBE"
    cap.field.use_max_distance, cap.field.distance_max = True, 1.33 * R
    cap.field.use_radial_max, cap.field.radial_max = True, 4.0 * R
    for fr, z in ((0, 7.0), (19, 14.0), (39, 20.0), (69, 26.0), (99, 30.0), (129, 33.0)):
        cap.location = (0.0, 0.0, z * R / 3.0)
        cap.keyframe_insert("location", index=2, frame=f0 + fr)
    d.effector_weights.collection = fcol
    # the flash lights the ground for the first moments (a light inside the fireball; dark once it has cooled)
    lt = bpy.data.lights.new("Blast Light", "POINT")
    lt.shadow_soft_size = R
    lamp = bpy.data.objects.new("Blast Light", lt)
    lamp["b4d_fx_role"] = "flash"
    context.collection.objects.link(lamp)
    lamp.parent = root
    for fr, w, z, c in ((0, 4e7, 1.6, (1.0, 1.0, 1.0)), (2, 1.2e7, 1.7, (1.0, 0.95, 0.85)),
                        (7, 3e6, 2.4, (1.0, 0.8, 0.55)), (19, 3e5, 3.6, (1.0, 0.6, 0.3)), (39, 0.0, 6.0, (1.0, 0.5, 0.22))):
        lt.energy, lt.color = w, c
        lamp.location = (0.0, 0.0, z * R)
        lt.keyframe_insert("energy", frame=f0 + fr)
        lt.keyframe_insert("color", frame=f0 + fr)
        lamp.keyframe_insert("location", frame=f0 + fr)
    context.view_layer.update()
    for ob in (ball, stem, skirt, cap):               # only the cloud shows (Joseph, Dec 5): the sources are hidden
        ob.hide_set(True)                             # and still give off their gas; the field still pushes
    return []


def _funnel_mesh(name, r0, r1, height, segs=32, rings=12, flare=3.0):
    """The side of a funnel (no ends), in m: radius r0 at the bottom, widening ever faster to r1 at height (a
    trumpet, as tornado funnels flare into the cloud above)."""
    v = []
    for j in range(rings + 1):
        t = j / rings
        r = r0 + (r1 - r0) * t ** flare
        v += [(r * math.cos(2 * math.pi * i / segs), r * math.sin(2 * math.pi * i / segs), height * t) for i in range(segs)]
    f = [(j * segs + i, j * segs + (i + 1) % segs, (j + 1) * segs + (i + 1) % segs, (j + 1) * segs + i)
         for j in range(rings) for i in range(segs)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(v, [], f)
    me.validate()
    return me


def _rain_objects(context, root):
    # rain on a surface (raindrop impact footage at up to 12,500 fps, MIT 2025; lab rain at 5.6 m/s impact, JFM 2024;
    # rain beading and running on coated car paint): drops 1 to 5 mm across falling at 5 to 9 m/s; each hit sheds a
    # crown of droplets a fraction of its size that fly out low, a few cm up; on the surface the water beads, creeps
    # downhill a few tens of cm/s, and drips where the surface turns sharply away or from underneath
    from . import particles
    grp, src = _start(context, root, "Rain", "Rain Cloud")
    src.location = (0.0, 0.0, 4.0)
    src.rotation_euler = (-math.pi / 2, 0.0, 0.0)     # falling straight down
    src.b4d_pe_shape = "RECTANGLE"
    src.b4d_pe_size = (360.0, 160.0, 100.0)
    src.b4d_pe_rate = 400.0
    src.b4d_pe_speed = 700.0
    src.b4d_pe_speed_var = 200.0
    src.b4d_pe_spread = math.radians(4.0)
    src.b4d_pe_life = 240.0
    src.b4d_pe_pradius = 0.15
    src.b4d_pe_pradius_var = 0.1
    src.b4d_pe_color = (0.85, 0.9, 1.0)
    _gravity(context, grp, 981.0)
    hit = _part(context, "pt_collide", "hit", grp, "Hit")
    hit.b4d_pc_mode = "KILL"                          # the drop ends where it lands, in a splash
    hit.b4d_pc_spawned = "PASS"                       # the droplets come back down onto the surface, for Run Off
    splash = _part(context, "pt_spawn", "splash", grp, "Splash")
    splash.b4d_sp_style = "RAIN"
    flow = _part(context, "pt_surfaceflow", "flow", grp, "Run Off")
    flow.b4d_pf_response = 100.0
    flow.b4d_sf_catch = 0.3
    flow.b4d_sf_cling = 40.0
    flow.b4d_sf_drip = math.radians(70.0)
    grp.b4d_pg_render = "BLOBS"
    grp.b4d_pg_draw = "DOTS"
    grp.b4d_pg_size = 160.0
    grp.b4d_pg_voxel = 0.06
    grp.b4d_pg_clear = True
    # the stand-in: letters to rain on (drop the preset on your own model and it takes their place)
    cu = bpy.data.curves.new("Stand-in Letters", "FONT")
    cu.body = "RAIN"
    cu.size = 1.0
    cu.extrude = 0.12
    cu.bevel_depth = 0.01
    cu.align_x = "CENTER"
    letters = bpy.data.objects.new("Stand-in Letters", cu)
    letters["b4d_fx_role"] = "floor"
    letters.rotation_euler = (math.pi / 2, 0.0, 0.0)  # standing up
    m = bpy.data.materials.new("Stand-in Letters")
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    if b is not None:
        b.inputs["Base Color"].default_value = (0.08, 0.09, 0.11, 1.0)
        b.inputs["Roughness"].default_value = 0.35
    cu.materials.append(m)
    context.collection.objects.link(letters)
    letters.parent = root
    collider(letters)
    flow.b4d_sf_object = letters
    return [grp]


def _tire_smoke(context, root):
    # a burnout (2400 fps footage, and drag-racing burnouts): the tire's surface slips at some 30 to 50 m/s; burning
    # rubber leaves the contact patch as dense white smoke with a blue cast, thrown back at about 10 m/s, stopped by
    # the air within a metre or two; it billows to metres across and rolls out low along the ground (warm, but
    # heavy with oil: it barely rises), lingering for seconds; specks of rubber fly back first, fast and low
    from . import particles
    grp, src = _start(context, root, "Smoke", "Contact Patch")
    src.rotation_euler = (math.radians(16.0), 0.0, math.pi)     # backward (-Y), a little up off the road
    src.location.z = 0.05
    src.b4d_pe_shape = "RECTANGLE"
    src.b4d_pe_size = (25.0, 12.0, 100.0)                       # a car tire's footprint, in cm
    src.b4d_pe_rate = 300.0
    src.b4d_pe_speed = 1000.0
    src.b4d_pe_speed_var = 600.0
    src.b4d_pe_spread = math.radians(24.0)
    src.b4d_pe_life = 120.0
    src.b4d_pe_life_var = 60.0
    src.b4d_pe_pradius = 15.0
    src.b4d_pe_pradius_var = 6.0
    _cloud(context, grp, density=6.0, voxel=6.0, noise_scale=60.0, drag=95.0, rise=-15.0,
           swirl=(100.0, 120.0, 0.5),
           spread=(100.0, 900.0, [(0.0, 0.0), (0.1, 0.4), (0.4, 0.8), (1.0, 1.0)]),
           colors=[(0.0, (0.9, 0.92, 0.95)), (0.5, (0.82, 0.85, 0.9)), (1.0, (0.78, 0.8, 0.83))],
           fire=(0.0, [(0.0, 0.0), (1.0, 0.0)]),
           fade=[(0.0, 0.6), (0.1, 1.0), (0.6, 0.7), (1.0, 0.0)], size=80.0)
    bits = _part(context, particles.GROUP, "bits", root, "Rubber Bits")
    bsrc = _part(context, particles.EMITTER, "bits_source", root, "Bits Source")
    bsrc.b4d_pe_group = bits
    bsrc.rotation_euler = (math.radians(15.0), 0.0, math.pi)
    bsrc.location.z = 0.05
    bsrc.b4d_pe_shape = "RECTANGLE"
    bsrc.b4d_pe_size = (25.0, 12.0, 100.0)
    bsrc.b4d_pe_rate = 80.0
    bsrc.b4d_pe_speed = 1600.0
    bsrc.b4d_pe_speed_var = 800.0
    bsrc.b4d_pe_spread = math.radians(25.0)
    bsrc.b4d_pe_life = 22.0                           # about as long as a speck flies before it lands
    bsrc.b4d_pe_life_var = 6.0
    bsrc.b4d_pe_pradius = 0.4
    bsrc.b4d_pe_pradius_var = 0.2
    bsrc.b4d_pe_color = (0.03, 0.03, 0.03)
    bits.b4d_pg_render = "SOLID"
    bits.b4d_pg_draw = "DOTS"
    g = _gravity(context, bits, 981.0)
    g["b4d_fx_role"] = "bits_fall"
    return [grp, bits]


def _tornado(context, root):
    # a strong tornado (Canton, Texas 2017 footage; Doppler-radar measurements of real tornadoes): cloud base some
    # 600 m up; the funnel's core a few tens of metres across at the ground, widening upward; the wind 60 to 90 m/s at
    # the core's edge, slowing as 1/distance outside it (a Rankine vortex); air spiralling in along the ground and
    # rising tens of m/s in the core; dark grey condensation funnel; debris whirling round its foot
    from . import particles
    vx = _part(context, "pt_vortex", "vortex", root, "Vortex")
    vx.b4d_vx_speed = 7000.0
    vx.b4d_vx_core = 4000.0
    vx.b4d_vx_top = 15000.0
    vx.b4d_vx_height = 60000.0
    vx.b4d_vx_inflow = 40.0
    vx.b4d_vx_updraft = 3000.0
    vx.b4d_pf_response = 90.0
    shape = bpy.data.objects.new("Funnel Shape", _funnel_mesh("Funnel Shape", 30.0, 220.0, 650.0))
    shape["b4d_fx_role"] = "funnel"
    shape.display_type = "WIRE"
    shape.hide_render = True
    shape.hide_viewport = True                        # only the smoke shows (Joseph, Dec 5): the emitter still reads it
    context.collection.objects.link(shape)
    shape.parent = root
    grp = _part(context, particles.GROUP, "group", root, "Funnel Cloud")
    src = _part(context, particles.MESH_EMITTER, "source", root, "Funnel Source")
    src.b4d_pe_group = grp
    src.b4d_pe_object = shape
    src.b4d_pe_osource = "SURFACE"
    src.b4d_pe_rate = 2000.0
    src.b4d_pe_speed = 0.0
    src.b4d_pe_life = 60.0
    src.b4d_pe_life_var = 18.0
    src.b4d_pe_pradius = 700.0
    src.b4d_pe_pradius_var = 200.0
    src.b4d_pe_color = (0.3, 0.31, 0.33)
    grp.b4d_pg_render = "VOLUME"
    grp.b4d_pg_draw = "RADIUS"
    grp.b4d_pg_density = 1.0
    grp.b4d_pg_vol_size = 150.0
    grp.b4d_pg_vol_grow = 60.0
    grp.b4d_pg_voxel = 250.0
    grp.b4d_pg_noise = 20.0
    grp.b4d_pg_noise_scale = 4000.0
    cyc = getattr(context.scene, "cycles", None)
    if cyc is not None and cyc.volume_bounces < 4:
        cyc.volume_bounces = 4
    _fade(context, grp, [(0.0, 0.0), (0.2, 1.0), (0.75, 1.0), (1.0, 0.0)], "Form and Fade")
    # the debris cloud: dust whirled up round the funnel's foot
    dust = _part(context, particles.GROUP, "dust", root, "Dust Whirl")
    dsr = _part(context, particles.EMITTER, "dust_source", root, "Dust Source")
    dsr.b4d_pe_group = dust
    dsr.rotation_euler = (math.pi / 2, 0.0, 0.0)
    dsr.location.z = 2.0
    dsr.b4d_pe_shape = "CIRCLE"
    dsr.b4d_pe_radius = 12000.0
    dsr.b4d_pe_rate = 450.0
    dsr.b4d_pe_speed = 600.0
    dsr.b4d_pe_life = 72.0
    dsr.b4d_pe_life_var = 48.0
    dsr.b4d_pe_pradius = 1800.0
    dsr.b4d_pe_pradius_var = 800.0
    dsr.b4d_pe_color = (0.5, 0.42, 0.32)
    dust.b4d_pg_render = "VOLUME"
    dust.b4d_pg_draw = "RADIUS"
    dust.b4d_pg_density = 0.8                         # a plain skirt of dust: the funnel touches the ground
    dust.b4d_pg_vol_size = 150.0
    dust.b4d_pg_vol_grow = 80.0
    dust.b4d_pg_voxel = 250.0
    dust.b4d_pg_noise = 85.0
    dust.b4d_pg_noise_scale = 2000.0
    _fade(context, dust, [(0.0, 0.0), (0.1, 1.0), (0.4, 0.6), (1.0, 0.0)], "Settle")
    # the storm's dark cloud deck some 600 to 720 m up, as smoke (no box on screen): one burst of big puffs on a level
    # disc 2.8 km across, kept for the whole shot, thick in places and broken at its edge by the noise
    deck = _part(context, particles.GROUP, "deck", root, "Cloud Deck")
    dk = _part(context, particles.EMITTER, "deck_source", root, "Deck Source")
    dk.b4d_pe_group = deck
    dk.rotation_euler = (math.pi / 2, 0.0, 0.0)
    dk.location.z = 680.0
    dk.b4d_pe_shape = "CIRCLE"
    dk.b4d_pe_radius = 140000.0
    dk.b4d_pe_mode = "SHOT"
    dk.b4d_pe_count = 2600
    dk.b4d_pe_start = 1
    dk.b4d_pe_speed = 60.0
    dk.b4d_pe_speed_var = 60.0
    dk.b4d_pe_spread = math.radians(90.0)
    dk.b4d_pe_life = 100000.0
    dk.b4d_pe_pradius = 3200.0
    dk.b4d_pe_pradius_var = 1600.0
    dk.b4d_pe_color = (0.24, 0.25, 0.27)
    deck.b4d_pg_render = "VOLUME"
    deck.b4d_pg_draw = "RADIUS"
    deck.b4d_pg_density = 0.18
    deck.b4d_pg_vol_size = 150.0
    deck.b4d_pg_vol_grow = 0.0
    deck.b4d_pg_voxel = 1200.0
    deck.b4d_pg_noise = 80.0
    deck.b4d_pg_noise_scale = 25000.0
    debris = _part(context, particles.GROUP, "debris", root, "Debris")
    dsrc = _part(context, particles.EMITTER, "debris_source", root, "Debris Source")
    dsrc.b4d_pe_group = debris
    dsrc.rotation_euler = (math.pi / 2, 0.0, 0.0)     # a level disc round its foot, thrown up a little
    dsrc.location.z = 2.0                             # just above the ground, so nothing starts in it
    dsrc.b4d_pe_shape = "CIRCLE"
    dsrc.b4d_pe_radius = 15000.0
    dsrc.b4d_pe_rate = 300.0
    dsrc.b4d_pe_speed = 800.0
    dsrc.b4d_pe_speed_var = 600.0
    dsrc.b4d_pe_spread = math.radians(30.0)
    dsrc.b4d_pe_life = 192.0
    dsrc.b4d_pe_life_var = 48.0
    dsrc.b4d_pe_pradius = 60.0
    dsrc.b4d_pe_pradius_var = 45.0
    dsrc.b4d_pe_color = (0.2, 0.16, 0.12)
    debris.b4d_pg_render = "SOLID"
    debris.b4d_pg_draw = "DOTS"
    g = _gravity(context, debris, 981.0)
    g["b4d_fx_role"] = "debris_fall"
    hit = _part(context, "pt_collide", "debris_hit", debris, "Ground Hit")
    hit.b4d_pc_bounce = 20.0
    hit.b4d_pc_friction = 60.0
    me = bpy.data.meshes.new("Ground")
    me.from_pydata([(-400.0, -400.0, 0.0), (400.0, -400.0, 0.0), (400.0, 400.0, 0.0), (-400.0, 400.0, 0.0)], [], [(0, 1, 2, 3)])
    ground = bpy.data.objects.new("Ground", me)
    ground["b4d_fx_role"] = "floor"
    ground.display_type = "WIRE"
    ground.hide_render = True                         # only what the debris lands on; drop the tornado on your ground
    context.collection.objects.link(ground)
    ground.parent = root
    collider(ground)
    ground["b4d_hidden_collider"] = True              # no floor plate on screen either; the debris still lands on it
    ground.hide_set(True)                             # (after the collider is set up: a hidden object takes no body)
    return [grp, dust, deck, debris]


def _wall(context, root, name, distance, width, height, color, roughness=0.8, cell=0.025):
    """A stand-in wall to hit, standing distance metres ahead (Blender +Y), fine enough to take marks; role floor
    (dropped on a model, the model takes its place)."""
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=int(width / cell), y_subdivisions=int(height / cell), size=1.0,
                                    location=(0.0, distance, height / 2), rotation=(math.pi / 2, 0.0, 0.0))
    wall = context.active_object
    wall.name = name
    wall.data.name = name
    wall.scale = (width, height, 1.0)
    with context.temp_override(object=wall, active_object=wall, selected_objects=[wall], selected_editable_objects=[wall]):
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    for c in list(wall.users_collection):
        c.objects.unlink(wall)
    context.collection.objects.link(wall)
    wall["b4d_fx_role"] = "floor"
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bs = m.node_tree.nodes.get("Principled BSDF")
    if bs is not None:
        bs.inputs["Base Color"].default_value = (*color, 1.0)
        bs.inputs["Roughness"].default_value = roughness
    wall.data.materials.append(m)
    wall.parent = root
    collider(wall)
    return wall


def _shooter(context, root, grp, distance):
    """The muzzle, 1.5 m up, and the Target on the wall it aims at."""
    from . import particles
    src = _part(context, particles.EMITTER, "source", root, "Muzzle")
    src.b4d_pe_group = grp
    src.b4d_pe_shape = "POINT"
    src.location = (0.0, 0.0, 1.5)
    tgt = bpy.data.objects.new("Target", None)
    tgt.empty_display_type = "SPHERE"
    tgt.empty_display_size = 0.2
    tgt["b4d_fx_role"] = "target"
    context.collection.objects.link(tgt)
    tgt.parent = root
    tgt.location = (0.0, distance, 1.5)
    aim = src.constraints.new("DAMPED_TRACK")
    aim.name = "Aim"
    aim.track_axis = "TRACK_Y"
    aim.target = tgt
    root.b4d_fx_aim = tgt
    return src


def _hits(context, grp, wall, name, radius, strength, depth, fade=0.0, scorch=(0.02, 0.016, 0.012), darken=85.0):
    hit = _part(context, "pt_collide", "hit", grp, "Hit")
    hit.b4d_pc_mode = "KILL"
    marks = _part(context, "pt_hitmarks", "marks", grp, name)
    marks.b4d_hm_object = wall
    marks.b4d_hm_radius, marks.b4d_hm_strength, marks.b4d_hm_depth, marks.b4d_hm_fade = radius, strength, depth, fade
    marks.b4d_hm_color, marks.b4d_hm_darken = scorch, darken
    return hit, marks


def _spark_group(context, root, role, name, core, glow, length=1.2, brightness=25.0, gravity=981.0, drag=0.0):
    from . import particles
    g = _part(context, particles.GROUP, role, root, name)
    g.b4d_pg_render = "STREAKS"
    g.b4d_pg_draw = "ARROWS"
    g.b4d_pg_core, g.b4d_pg_glow_color, g.b4d_pg_glow, g.b4d_pg_length = core, glow, brightness, length
    if gravity:
        grav = _part(context, "pt_gravity", role + "_fall", g, "Gravity")
        grav.b4d_pf_accel = gravity
    if drag:
        f = _part(context, "pt_friction", role + "_drag", g, "Air Drag")
        f.b4d_pf_friction = drag
    _fade(context, g, [(0.0, 1.0), (0.6, 0.85), (1.0, 0.0)], name="Burn Out").name = name + " Burn Out"
    return g


def _laser_bolts(context, root):
    # blaster bolts (A New Hope, measured on screen: handheld bolts about 15 m/s; a long, tapered glowing core, the
    # colour lighter at its middle): fired at a wall 10 m off, each hit a flash of sparks in the bolt's colour and a
    # scorch mark
    from . import particles
    grp = _part(context, particles.GROUP, "group", root, "Bolts")
    src = _shooter(context, root, grp, 10.0)
    src.b4d_pe_rate = 4.0
    src.b4d_pe_speed = 1500.0
    src.b4d_pe_spread = math.radians(3.0)
    src.b4d_pe_life = 48.0
    src.b4d_pe_pradius = 4.0
    src.b4d_pe_color = (1.0, 0.1, 0.06)
    grp.b4d_pg_render = "STREAKS"
    grp.b4d_pg_draw = "ARROWS"
    grp.b4d_pg_core = (1.0, 0.7, 0.62)
    grp.b4d_pg_glow_color = (1.0, 0.06, 0.03)
    grp.b4d_pg_glow = 30.0
    grp.b4d_pg_length = 2.5                         # about 1.5 m long at 15 m/s
    wall = _wall(context, root, "Stand-in Wall", 10.0, 6.0, 3.0, (0.32, 0.31, 0.3))
    _hits(context, grp, wall, "Scorch Marks", radius=7.0, strength=60.0, depth=0.15)
    sparks = _spark_group(context, root, "spark_group", "Bolt Sparks", (1.0, 0.75, 0.65), (1.0, 0.12, 0.05),
                          length=1.0, brightness=20.0)
    burst = _part(context, "pt_spawn", "burst", grp, "Impact Sparks")
    burst.b4d_sp_style = "LASER"
    burst.b4d_sp_into = sparks
    return [grp, sparks]


def _laser_beam(context, root):
    # a beam (an industrial laser cutting or a sci-fi beam): a solid line of light from the emitter to what it hits; a
    # steady shower of sparks where it touches, and the spot glows, darkens and sinks in as it burns
    from . import particles
    grp = _part(context, particles.GROUP, "group", root, "Beam")
    src = _shooter(context, root, grp, 8.0)
    src.b4d_pe_rate = 400.0                         # pulses so close together they read as one solid beam
    src.b4d_pe_speed = 4000.0
    src.b4d_pe_spread = 0.0
    src.b4d_pe_life = 24.0
    src.b4d_pe_pradius = 1.5
    src.b4d_pe_color = (0.2, 0.55, 1.0)
    grp.b4d_pg_render = "STREAKS"
    grp.b4d_pg_draw = "ARROWS"
    grp.b4d_pg_core = (0.85, 0.95, 1.0)
    grp.b4d_pg_glow_color = (0.1, 0.4, 1.0)
    grp.b4d_pg_glow = 30.0
    grp.b4d_pg_length = 1.5                         # each pulse far longer than the gap to the next: unbroken
    wall = _wall(context, root, "Stand-in Wall", 8.0, 5.0, 3.0, (0.42, 0.42, 0.44), roughness=0.4)
    _hits(context, grp, wall, "Burn", radius=6.0, strength=0.1, depth=0.6, scorch=(0.01, 0.008, 0.006), darken=95.0)
    sparks = _spark_group(context, root, "spark_group", "Beam Sparks", (0.9, 0.95, 1.0), (0.25, 0.5, 1.0),
                          length=0.4, brightness=18.0)
    burst = _part(context, "pt_spawn", "burst", grp, "Sparks")
    burst.b4d_sp_style = "LASER"
    burst.b4d_sp_count = 2
    burst.b4d_sp_chance = 30.0                      # 400 hits a second: a steady shower, not a flood
    burst.b4d_sp_into = sparks
    return [grp, sparks]


def _gunfire_impacts(context, root):
    # bullets into concrete (a pistol round at some 370 m/s; ballistics and impact-ejecta studies): each hit kicks
    # out a fast puff of dust that the air stops within a fraction of a second and that hangs a few seconds, a few
    # chips that fly out from the hole and bounce, now and then a spark; the hole is dark
    from . import particles
    grp = _part(context, particles.GROUP, "group", root, "Bullets")
    src = _shooter(context, root, grp, 15.0)
    src.b4d_pe_rate = 6.0
    src.b4d_pe_speed = 37000.0
    src.b4d_pe_spread = math.radians(4.0)
    src.b4d_pe_life = 6.0
    src.b4d_pe_pradius = 0.45
    src.b4d_pe_color = (0.6, 0.55, 0.45)
    grp.b4d_pg_render = "STREAKS"                   # (a faint streak: a bullet is a blur, if anything)
    grp.b4d_pg_draw = "ARROWS"
    grp.b4d_pg_core = (0.5, 0.48, 0.45)
    grp.b4d_pg_glow_color = (0.2, 0.18, 0.15)
    grp.b4d_pg_glow = 0.5
    grp.b4d_pg_length = 0.3
    wall = _wall(context, root, "Stand-in Wall", 15.0, 4.0, 3.0, (0.3, 0.29, 0.28), roughness=0.95, cell=0.015)
    _hits(context, grp, wall, "Bullet Holes", radius=3.5, strength=100.0, depth=1.5, scorch=(0.06, 0.055, 0.05))
    dust = _part(context, particles.GROUP, "dust_group", root, "Impact Dust")
    dust.b4d_pg_render = "VOLUME"
    dust.b4d_pg_density = 1.5
    dust.b4d_pg_vol_size = 250.0
    dust.b4d_pg_vol_grow = 400.0
    drag = _part(context, "pt_friction", "dust_drag", dust, "Air Drag")
    drag.b4d_pf_friction = 99.0                     # stopped within a fraction of a second
    sink = _part(context, "pt_gravity", "dust_fall", dust, "Settling")
    sink.b4d_pf_accel = 20.0
    puff = _part(context, "pt_spawn", "puff", grp, "Dust Puff")
    puff.b4d_sp_style = "DUST"
    puff.b4d_sp_into = dust
    puff.b4d_sp_count = 15
    puff.b4d_sp_size = 1500.0                       # (sized from the bullet: a puff some 30 cm across as it spreads)
    chips = _part(context, particles.GROUP, "chip_group", root, "Chips")
    chips.b4d_pg_render = "SOLID"
    cg = _part(context, "pt_gravity", "chip_fall", chips, "Gravity")
    cg.b4d_pf_accel = 981.0
    floor = _part(context, "pt_collide", "chip_bounce", chips, "Floor Bounce")
    floor.b4d_pc_bounce = 35.0
    floor.b4d_pc_friction = 40.0
    bit = _part(context, "pt_spawn", "chips", grp, "Chips")
    bit.b4d_sp_style = "DEBRIS"
    bit.b4d_sp_count = 6
    bit.b4d_sp_into = chips
    bit.b4d_sp_size = 250.0                         # chips of about a centimetre
    bit.b4d_sp_speed = 900.0                        # (concrete ejecta: some 5 to 15 m/s)
    glints = _spark_group(context, root, "spark_group", "Sparks", (1.0, 0.85, 0.6), (1.0, 0.45, 0.1), length=0.8)
    glint = _part(context, "pt_spawn", "glint", grp, "Sparks")
    glint.b4d_sp_style = "METAL"
    glint.b4d_sp_count = 8
    glint.b4d_sp_chance = 30.0
    glint.b4d_sp_into = glints
    _ground(context, root)
    return [grp, dust, chips, glints]


def _ground(context, root, size=30.0):
    """A ground to land on, hidden from renders (what falls stops there); dropped on a model, it stays."""
    me = bpy.data.meshes.new("Ground")
    h = size / 2
    me.from_pydata([(-h, -h, 0.0), (h, -h, 0.0), (h, h, 0.0), (-h, h, 0.0)], [], [(0, 1, 2, 3)])
    g = bpy.data.objects.new("Ground", me)
    g["b4d_fx_role"] = "ground"
    g.hide_render = True
    g.display_type = "WIRE"
    context.collection.objects.link(g)
    g.parent = root
    collider(g)
    return g


def _grinder_sparks(context, root):
    # an angle grinder on steel (high-speed spark tracking): a 115 mm disc at 11,000 rpm runs at about 66 m/s at its
    # rim; sparks leave along it at a large share of that, in a fan of 10 to 20 degrees, white-hot (1500 to 1700 C)
    # and cooling to orange; carbon steel sparks burst into forks as they burn; under a second in the air; they skip
    # along the floor
    from . import particles
    grp, src = _start(context, root, "Sparks", "Contact")
    src.location = (0.0, 0.0, 0.8)
    src.rotation_euler = (math.radians(-12.0), 0.0, 0.0)   # thrown forward and a little down off the disc
    src.b4d_pe_shape = "POINT"
    src.b4d_pe_rate = 1500.0
    src.b4d_pe_speed = 4500.0
    src.b4d_pe_speed_var = 3500.0
    src.b4d_pe_spread = math.radians(18.0)
    src.b4d_pe_life = 14.0
    src.b4d_pe_life_var = 12.0
    src.b4d_pe_pradius = 0.15
    src.b4d_pe_pradius_var = 0.1
    src.b4d_pe_color = (1.0, 0.75, 0.4)
    grp.b4d_pg_render = "STREAKS"
    grp.b4d_pg_draw = "ARROWS"
    grp.b4d_pg_core = (1.0, 0.95, 0.8)
    grp.b4d_pg_glow_color = (1.0, 0.4, 0.05)
    grp.b4d_pg_glow = 25.0
    grp.b4d_pg_length = 0.5                         # (a camera's exposure: about half a frame of their flight)
    _gravity(context, grp, 981.0)
    drag = _part(context, "pt_friction", "drag", grp, "Air Drag")
    drag.b4d_pf_friction = 60.0                     # tiny specks: the air slows them fast
    bounce = _part(context, "pt_collide", "bounce", grp, "Floor Bounce")
    bounce.b4d_pc_bounce = 30.0
    bounce.b4d_pc_friction = 30.0
    fork = _part(context, "pt_spawn", "fork", grp, "Forks")
    fork.b4d_sp_when = "DEATH"
    fork.b4d_sp_dir = "CARRY"
    fork.b4d_sp_spread = math.radians(70.0)
    fork.b4d_sp_count, fork.b4d_sp_count_var, fork.b4d_sp_chance = 3, 30.0, 35.0
    fork.b4d_sp_speed, fork.b4d_sp_inherit = 250.0, 40.0
    fork.b4d_sp_size, fork.b4d_sp_life, fork.b4d_sp_life_var = 60.0, 0.12, 60.0
    _fade(context, grp, [(0.0, 1.0), (0.7, 0.8), (1.0, 0.0)])
    _floor_plane(context, root, (0.25, 0.25, 0.26))
    return [grp]


def _welding_sparks(context, root):
    # arc welding spatter (no measured arc numbers found; laser-melt spatter studies give 1 to 9 m/s): glowing drops of
    # metal a fraction of a mm to a mm across, thrown up and out from the weld, glowing for about a second as they
    # fall, rolling on the floor
    grp, src = _start(context, root, "Spatter", "Weld")
    src.location = (0.0, 0.0, 0.8)
    src.rotation_euler = (math.pi / 2, 0.0, 0.0)    # up from the weld
    src.b4d_pe_shape = "POINT"
    src.b4d_pe_rate = 120.0
    src.b4d_pe_speed = 350.0
    src.b4d_pe_speed_var = 500.0
    src.b4d_pe_spread = math.radians(170.0)
    src.b4d_pe_life = 30.0
    src.b4d_pe_life_var = 24.0
    src.b4d_pe_pradius = 0.25
    src.b4d_pe_pradius_var = 0.2
    src.b4d_pe_color = (1.0, 0.55, 0.15)
    grp.b4d_pg_render = "STREAKS"
    grp.b4d_pg_draw = "ARROWS"
    grp.b4d_pg_core = (1.0, 0.85, 0.5)
    grp.b4d_pg_glow_color = (1.0, 0.3, 0.03)
    grp.b4d_pg_glow = 18.0
    grp.b4d_pg_length = 1.0
    _gravity(context, grp, 981.0)
    bounce = _part(context, "pt_collide", "bounce", grp, "Floor Bounce")
    bounce.b4d_pc_bounce = 20.0
    bounce.b4d_pc_friction = 50.0
    _fade(context, grp, [(0.0, 1.0), (0.5, 0.75), (1.0, 0.0)])
    _floor_plane(context, root, (0.25, 0.25, 0.26))
    return [grp]


def _floor_plane(context, root, color, size=6.0):
    """A floor to land on (it stays when the effect is dropped on a model: the effect attaches to the model)."""
    me = bpy.data.meshes.new("Floor")
    h = size / 2
    me.from_pydata([(-h, -h, 0.0), (h, -h, 0.0), (h, h, 0.0), (-h, h, 0.0)], [], [(0, 1, 2, 3)])
    floor = bpy.data.objects.new("Floor", me)
    floor["b4d_fx_role"] = "ground"
    m = bpy.data.materials.new("Floor")
    m.use_nodes = True
    bs = m.node_tree.nodes.get("Principled BSDF")
    if bs is not None:
        bs.inputs["Base Color"].default_value = (*color, 1.0)
        bs.inputs["Roughness"].default_value = 0.7
    me.materials.append(m)
    context.collection.objects.link(floor)
    floor.parent = root
    collider(floor)
    return floor


# --- portals ------------------------------------------------------------------------------------------------------

OPEN = 18                                             # frames a portal takes to open, and to shrink shut


def _portal(context, root, look, group_name, radius, window_colors):
    """A portal's parts, standing up: a frame (turned upright), the ring (a circle spline) and its window, which open
    from a point on the source's Start Frame and shrink shut on its Stop Frame (none if 0), and a Spline Emitter on
    the ring. Returns (group, source, frame)."""
    from . import particles, particles_lookbook as lb
    grp, src = _start(context, root, group_name, "Portal Rim", k=particles.SPLINE_EMITTER)
    frame = bpy.data.objects.new("Portal Frame", None)
    frame.empty_display_type, frame.empty_display_size = "CIRCLE", radius
    frame["b4d_fx_role"] = "frame"
    context.collection.objects.link(frame)
    frame.parent = root
    frame.rotation_euler = (math.pi / 2, 0.0, 0.0)    # standing up, facing -Y (towards a front camera)
    cu = bpy.data.curves.new("Portal Ring", "CURVE"); cu.dimensions = "3D"
    sp = cu.splines.new("NURBS"); n = 32
    sp.points.add(n - 1)
    for i, pt in enumerate(sp.points):
        a = 2.0 * math.pi * i / n
        pt.co = (radius * math.cos(a), radius * math.sin(a), 0.0, 1.0)
    sp.use_cyclic_u, sp.order_u = True, 3
    ring = bpy.data.objects.new("Portal Ring", cu); context.collection.objects.link(ring)
    ring["b4d_fx_role"] = "ring"
    me = bpy.data.meshes.new("Portal Window")
    verts = [(0.0, 0.0, 0.0)] + [(0.97 * radius * math.cos(2 * math.pi * i / 64),
                                  0.97 * radius * math.sin(2 * math.pi * i / 64), 0.0) for i in range(64)]
    me.from_pydata(verts, [], [(0, 1 + i, 1 + (i + 1) % 64) for i in range(64)])
    window = bpy.data.objects.new("Portal Window", me); context.collection.objects.link(window)
    window["b4d_fx_role"] = "window"
    grp.b4d_pg_look = look                             # the look first: the window's glow is the group's
    window.data.materials.append(lb._window_material(grp, window_colors, name=f"Portal Window [{root.name}]"))
    window.visible_shadow = False
    for ob in (ring, window):
        ob.parent = frame
        for i in range(3):                             # open from a point, shrink shut
            fc = ob.driver_add("scale", i)
            d = fc.driver
            d.type = "SCRIPTED"
            for vn, path in (("s", "b4d_pe_start"), ("e", "b4d_pe_stop")):
                v = d.variables.new(); v.name = vn
                v.targets[0].id = src; v.targets[0].data_path = path
            d.expression = (f"max(min(max((frame - s) / {OPEN}, 0), 1) * "
                            f"(1 if e <= 0 else min(max((e + {OPEN} - frame) / {OPEN}, 0), 1)), 0.001)")
    src.parent = frame
    src.b4d_pe_spline = ring
    src.b4d_pe_per = "SECOND"
    src.b4d_pe_start = 1
    return grp, src, frame


def _sorcerer_portal(context, root):
    """Based on the sorcerers' portals in the films: a ring spun so fast its sparks fly off along it, white-hot at
    the rim, falling and cooling to orange; a warm haze across the window."""
    from . import particles_lookbook as lb
    grp, src, frame = _portal(context, root, "PORTAL", "Portal Sparks", 1.0, lb.WARM)
    src.b4d_pe_sdir = "TANGENT"
    src.b4d_pe_rate = 2200.0
    src.b4d_pe_speed, src.b4d_pe_speed_var, src.b4d_pe_spread = 380.0, 200.0, 0.35
    src.b4d_pe_life, src.b4d_pe_life_var = 22.0, 14.0
    src.b4d_pe_pradius, src.b4d_pe_pradius_var = 0.7, 0.5
    grp.b4d_pg_draw = "ARROWS"
    grp.b4d_pg_window = 15.0                          # the window mostly clear: what lies beyond shows through
    _gravity(context, grp, 981.0)
    return [grp]


def _cosmic_portal(context, root):
    """A swirl of energy pulled into its middle: streaks born along the rim, carried round by a vortex whose axis
    goes through the portal, drawn inward as they turn, blue-white fading to violet; a deep violet window."""
    from . import particles
    grp, src, frame = _portal(context, root, "PLASMA", "Portal Energy", 1.2,
                              ((0.2, 0.35, 0.9), (0.1, 0.08, 0.4), (0.03, 0.01, 0.1)))
    src.b4d_pe_sdir = "TANGENT"
    src.b4d_pe_rate = 1800.0
    src.b4d_pe_speed, src.b4d_pe_speed_var, src.b4d_pe_spread = 150.0, 60.0, 0.2
    src.b4d_pe_life, src.b4d_pe_life_var = 45.0, 15.0
    src.b4d_pe_pradius, src.b4d_pe_pradius_var = 0.6, 0.4
    vx = _part(context, "pt_vortex", "vortex", grp, "Vortex")   # under the group: it turns only this portal's energy
    vx.rotation_euler = frame.rotation_euler          # its axis through the portal, as the frame's
    vx.location = (0.0, 0.5, 0.0)                     # its foot just behind, so the portal is inside its height
    vx.b4d_vx_speed = 350.0
    vx.b4d_vx_core = 20.0
    vx.b4d_vx_top = 20.0
    vx.b4d_vx_height = 100.0
    vx.b4d_vx_inflow = 60.0
    vx.b4d_vx_updraft = 0.0
    pull = _part(context, "pt_attractor", "pull", grp, "Pull Inward")    # at the portal's middle
    pull.b4d_pf_strength = 500.0
    pull.b4d_pf_limit = 260.0
    drag = _part(context, "pt_friction", "drag", grp, "Drag")         # so they spiral in, not orbit
    drag.b4d_pf_friction = 40.0
    _swirl(context, grp, 80.0, 40.0)
    grp.b4d_pg_draw = "ARROWS"
    grp.b4d_pg_length = 3.0
    grp.b4d_pg_glow = 1.2                             # thousands of streaks overlap: dimmer each keeps the blue
    grp.b4d_pg_window = 10.0
    return [grp]


# --- batch 2 -------------------------------------------------------------------------------------------------------

def _ramp(m, colors):
    """A Color mapper's colours over life: (position, rgb) pairs."""
    from . import particles_nodes as pn
    els = pn.ramp_group(m).nodes["Gradient"].color_ramp.elements
    els[0].position, els[0].color = colors[0][0], (*colors[0][1], 1.0)
    els[1].position, els[1].color = colors[-1][0], (*colors[-1][1], 1.0)
    for pos, rgb in colors[1:-1]:
        els.new(pos).color = (*rgb, 1.0)


def _campfire_embers(context, root):
    # campfire footage at night: embers are lifted on the plume (a metre or two a second), wander in its eddies, glow
    # bright orange for a second or two and dim to deep red as they cool; only a few at a time
    grp, src = _start(context, root, "Embers", "Fire")
    src.rotation_euler = (math.pi / 2, 0.0, 0.0)      # the flight axis up
    src.b4d_pe_shape = "CIRCLE"
    src.b4d_pe_radius = 30.0
    src.b4d_pe_rate = 45.0
    src.b4d_pe_speed = 120.0
    src.b4d_pe_speed_var = 100.0
    src.b4d_pe_spread = math.radians(25.0)
    src.b4d_pe_life = 80.0
    src.b4d_pe_life_var = 50.0
    src.b4d_pe_pradius = 0.7
    src.b4d_pe_pradius_var = 0.5
    grp.b4d_pg_look = "EMBERS"
    grp.b4d_pg_draw = "TICKS"
    _part(context, "pt_gravity", "rise", grp, "Hot Air Rises").b4d_pf_accel = -90.0
    _part(context, "pt_friction", "drag", grp, "Air").b4d_pf_friction = 30.0
    _swirl(context, grp, 160.0, 70.0, "Drift")
    _fade(context, grp, [(0.0, 0.0), (0.05, 1.0), (0.7, 0.8), (1.0, 0.0)])
    return [grp]


def _fountain(context, root):
    # a garden fountain: a jet at about 5 m/s rises some 1.3 m (v*v / 2g) and falls back into the basin in about a
    # second; it breaks into drops as it falls
    grp, src = _start(context, root, "Water", "Nozzle")
    src.rotation_euler = (math.pi / 2, 0.0, 0.0)      # straight up
    src.b4d_pe_shape = "CIRCLE"
    src.b4d_pe_radius = 2.0
    src.b4d_pe_rate = 900.0
    src.b4d_pe_speed = 520.0
    src.b4d_pe_speed_var = 40.0
    src.b4d_pe_spread = math.radians(7.0)
    src.b4d_pe_life = 0.0
    src.b4d_pe_pradius = 0.6
    src.b4d_pe_pradius_var = 0.3
    grp.b4d_pg_render = "STREAKS"
    grp.b4d_pg_draw = "ARROWS"
    grp.b4d_pg_core = (0.85, 0.93, 1.0)
    grp.b4d_pg_glow_color = (0.35, 0.55, 0.8)
    grp.b4d_pg_glow = 0.8
    grp.b4d_pg_length = 0.8
    grp.b4d_pg_opacity = 75.0
    _gravity(context, grp, 981.0)
    basin = _floor_plane(context, root, (0.12, 0.16, 0.2), size=4.0)
    basin.name = "Basin"
    hit = _part(context, "pt_collide", "hit", grp, "Into the Basin")
    hit.b4d_pc_mode = "KILL"                          # the water falls into the basin and is gone
    return [grp]


def _bubbles(context, root):
    # bubbles in water: a few mm across, buoyancy against water drag gives a steady rise of some 20 to 30 cm/s, the
    # bigger ones quicker; they wobble and zigzag as they go
    grp, src = _start(context, root, "Bubbles", "Bed")
    src.rotation_euler = (math.pi / 2, 0.0, 0.0)
    src.b4d_pe_shape = "CIRCLE"
    src.b4d_pe_radius = 40.0
    src.b4d_pe_rate = 40.0
    src.b4d_pe_speed = 20.0
    src.b4d_pe_speed_var = 15.0
    src.b4d_pe_spread = math.radians(10.0)
    src.b4d_pe_life = 200.0
    src.b4d_pe_life_var = 60.0
    src.b4d_pe_pradius = 1.2
    src.b4d_pe_pradius_var = 1.6
    src.b4d_pe_color = (0.8, 0.92, 1.0)
    grp.b4d_pg_render = "SHAPES"
    grp.b4d_pg_shape = "RING"
    grp.b4d_pg_shading = "UNLIT"
    grp.b4d_pg_draw = "RADIUS"
    grp.b4d_pg_opacity = 80.0
    grp.b4d_pg_turn = 0.0
    _part(context, "pt_gravity", "lift", grp, "Buoyancy").b4d_pf_accel = -60.0
    _part(context, "pt_friction", "drag", grp, "Water").b4d_pf_friction = 90.0
    _swirl(context, grp, 90.0, 15.0, "Wobble")
    _fade(context, grp, [(0.0, 0.0), (0.06, 1.0), (0.94, 1.0), (1.0, 0.0)], "Appear and Pop")
    return [grp]


def _leaf_mesh(length=12.0, width=7.0):
    """A flat leaf in cm, its tip along +Z (the way the particle flies), a pointed oval."""
    w, l = width / 2.0, length
    rim = [(0.0, 0.0, 0.0), (w * 0.6, 0.0, l * 0.12), (w, 0.0, l * 0.4), (w * 0.8, 0.0, l * 0.68), (0.0, 0.0, l),
           (-w * 0.8, 0.0, l * 0.68), (-w, 0.0, l * 0.4), (-w * 0.6, 0.0, l * 0.12)]
    verts = [(0.0, 0.0, l * 0.42)] + rim
    faces = [(0, 1 + i, 1 + (i + 1) % len(rim)) for i in range(len(rim))]
    return verts, faces


def _falling_leaves(context, root):
    # leaves falling (tree footage): drag holds them to under a metre a second; they flutter side to side and tumble
    grp, src = _start(context, root, "Leaves", "Branches")
    src.location = (0.0, 0.0, 6.0)
    src.rotation_euler = (-math.pi / 2, 0.0, 0.0)    # pointing down
    src.b4d_pe_shape = "RECTANGLE"
    src.b4d_pe_size = (600.0, 600.0, 0.0)
    src.b4d_pe_rate = 25.0
    src.b4d_pe_speed = 40.0
    src.b4d_pe_speed_var = 30.0
    src.b4d_pe_spread = math.radians(40.0)
    src.b4d_pe_life = 300.0
    src.b4d_pe_pradius = 4.0
    src.b4d_pe_pradius_var = 2.0
    _gravity(context, grp, 250.0)
    _part(context, "pt_friction", "drag", grp, "Air").b4d_pf_friction = 95.0
    _swirl(context, grp, 220.0, 150.0, "Flutter")
    tumble = _part(context, "pt_spin", "tumble", grp, "Tumble")
    tumble.b4d_ps_axis = "RANDOM"
    tumble.b4d_ps_time = 1.6
    tumble.b4d_ps_var = 80.0
    for name, tint in (("Stand-in Leaf Red", (0.55, 0.08, 0.03)), ("Stand-in Leaf Orange", (0.85, 0.32, 0.04)),
                       ("Stand-in Leaf Gold", (0.8, 0.55, 0.08)), ("Stand-in Leaf Brown", (0.32, 0.16, 0.06))):
        standin(context, root, name, *_leaf_mesh(), color=tint, roughness=0.6)
    return [grp]


def _fireflies(context, root):
    # fireflies at dusk: they drift slowly at knee to head height and flash for a fraction of a second, dark between
    grp, src = _start(context, root, "Fireflies", "Meadow")
    src.location = (0.0, 0.0, 0.9)
    src.b4d_pe_shape = "CUBE"
    src.b4d_pe_size = (600.0, 600.0, 120.0)
    src.b4d_pe_direction = "RANDOM"
    src.b4d_pe_rate = 6.0
    src.b4d_pe_speed = 20.0
    src.b4d_pe_speed_var = 15.0
    src.b4d_pe_life = 240.0
    src.b4d_pe_life_var = 80.0
    src.b4d_pe_pradius = 1.5
    src.b4d_pe_pradius_var = 0.5
    src.b4d_pe_color = (0.7, 1.0, 0.2)
    grp.b4d_pg_render = "SHAPES"
    grp.b4d_pg_shape = "DOT"
    grp.b4d_pg_shading = "GLOW"
    grp.b4d_pg_glow = 8.0
    grp.b4d_pg_size = 250.0
    _swirl(context, grp, 40.0, 120.0, "Wander")
    _fade(context, grp, [(0.0, 0.0), (0.08, 1.0), (0.16, 0.0), (0.33, 0.0), (0.4, 1.0), (0.46, 0.05), (0.62, 0.0),
                         (0.7, 1.0), (0.78, 0.0), (1.0, 0.0)], "Blink")
    return [grp]


def _steam(context, root):
    # steam off a hot drink or a vent: it leaves slowly, rises as it is warm and lighter than the air, curls in small
    # eddies, spreads and thins away within a second or two
    grp, src = _start(context, root, "Steam", "Hot Surface")
    src.rotation_euler = (math.pi / 2, 0.0, 0.0)
    src.b4d_pe_shape = "CIRCLE"
    src.b4d_pe_radius = 15.0
    src.b4d_pe_rate = 160.0
    src.b4d_pe_speed = 40.0
    src.b4d_pe_speed_var = 25.0
    src.b4d_pe_spread = math.radians(20.0)
    src.b4d_pe_life = 60.0
    src.b4d_pe_life_var = 20.0
    src.b4d_pe_pradius = 5.0
    src.b4d_pe_pradius_var = 2.0
    _cloud(context, grp, density=1.8, voxel=2.0, noise_scale=12.0, drag=50.0, rise=-150.0,
           swirl=(60.0, 25.0, 1.0),
           spread=(100.0, 350.0, [(0.0, 0.0), (0.5, 0.6), (1.0, 1.0)]),
           colors=[(0.0, (0.95, 0.95, 0.97)), (1.0, (0.9, 0.91, 0.93))], fire=(0.0, [(0.0, 0.0), (1.0, 0.0)]),
           fade=[(0.0, 0.0), (0.12, 0.7), (0.5, 0.45), (1.0, 0.0)], size=150.0)
    return [grp]


def _dust_impact(context, root):
    # a heavy landing on dry ground: dust is thrown out low and fast, mostly sideways; drag stops it within a few
    # metres, then it hangs, billows, swells and settles slowly over seconds
    grp, src = _start(context, root, "Dust", "Impact")
    src.rotation_euler = (math.pi / 2, 0.0, 0.0)
    src.b4d_pe_mode = "SHOT"
    src.b4d_pe_count = 500
    src.b4d_pe_start = 1
    src.b4d_pe_shape = "CIRCLE"
    src.b4d_pe_radius = 40.0
    src.b4d_pe_direction = "RADIAL"                  # out sideways from where it hit, low along the ground
    src.location = (0.0, 0.0, 0.1)
    src.b4d_pe_speed = 900.0
    src.b4d_pe_speed_var = 600.0
    src.b4d_pe_life = 150.0
    src.b4d_pe_life_var = 60.0
    src.b4d_pe_pradius = 25.0
    src.b4d_pe_pradius_var = 12.0
    _cloud(context, grp, density=2.5, voxel=5.0, noise_scale=40.0, drag=93.0, rise=40.0,
           swirl=(180.0, 150.0, 0.5),
           spread=(100.0, 450.0, [(0.0, 0.0), (0.2, 0.55), (1.0, 1.0)]),
           colors=[(0.0, (0.55, 0.45, 0.33)), (1.0, (0.62, 0.55, 0.45))], fire=(0.0, [(0.0, 0.0), (1.0, 0.0)]),
           fade=[(0.0, 1.0), (0.55, 0.75), (1.0, 0.0)], size=120.0)
    _ground(context, root)                            # it settles on the ground, not through it
    return [grp]


def _explosion_smoke(context, root):
    # the smoke after an explosion (burning fuel footage): a short orange flash, then a column of thick black soot
    # that climbs on its own heat, rolls and spreads, greying as it thins
    grp, src = _start(context, root, "Smoke", "Blast")
    src.rotation_euler = (math.pi / 2, 0.0, 0.0)
    src.b4d_pe_mode = "SHOT"
    src.b4d_pe_count = 700
    src.b4d_pe_start = 1
    src.b4d_pe_shape = "SPHERE"
    src.b4d_pe_radius = 120.0
    src.b4d_pe_spread = math.radians(60.0)
    src.b4d_pe_speed = 1200.0
    src.b4d_pe_speed_var = 900.0
    src.b4d_pe_life = 220.0
    src.b4d_pe_life_var = 80.0
    src.b4d_pe_pradius = 80.0
    src.b4d_pe_pradius_var = 40.0
    _cloud(context, grp, density=6.0, voxel=12.0, noise_scale=90.0, drag=90.0, rise=-450.0,
           swirl=(400.0, 500.0, 0.5),
           spread=(100.0, 400.0, [(0.0, 0.0), (0.1, 0.4), (1.0, 1.0)]),
           colors=[(0.0, (0.35, 0.14, 0.03)), (0.04, (0.05, 0.045, 0.04)), (0.5, (0.07, 0.068, 0.065)),
                   (1.0, (0.24, 0.235, 0.23))],
           fire=(1.5, [(0.0, 1.0), (0.03, 0.4), (0.06, 0.0), (1.0, 0.0)]),
           fade=[(0.0, 1.0), (0.7, 0.8), (1.0, 0.0)], size=130.0)
    return [grp]


def _thruster_flame(context, root):
    # an engine flame (rocket engine test footage, sci-fi thrusters): a tight, very bright white-blue core at the
    # nozzle, burning blue then violet as it widens, gone within a metre or two
    from . import particles_nodes as pn
    grp, src = _start(context, root, "Flame", "Nozzle")
    src.rotation_euler = (-math.pi / 2, 0.0, 0.0)    # out of the nozzle, down (as a rocket's)
    src.b4d_pe_shape = "CIRCLE"
    src.b4d_pe_radius = 10.0
    src.b4d_pe_rate = 3000.0
    src.b4d_pe_speed = 1600.0
    src.b4d_pe_speed_var = 200.0
    src.b4d_pe_spread = math.radians(4.0)
    src.b4d_pe_life = 6.0
    src.b4d_pe_life_var = 2.0
    src.b4d_pe_pradius = 2.5
    src.b4d_pe_pradius_var = 1.0
    src.b4d_pe_color = (0.6, 0.75, 1.0)
    grp.b4d_pg_render = "STREAKS"
    grp.b4d_pg_draw = "ARROWS"
    grp.b4d_pg_core = (0.85, 0.92, 1.0)
    grp.b4d_pg_glow_color = (0.25, 0.4, 1.0)
    grp.b4d_pg_glow = 14.0
    grp.b4d_pg_length = 1.4                           # longer than a frame's flight: the streaks join into one jet
    heat = _part(context, "pt_colormapper", "heat", grp, "Flame Color")
    _ramp(heat, [(0.0, (0.9, 0.95, 1.0)), (0.2, (0.3, 0.55, 1.0)), (0.6, (0.25, 0.15, 0.9)), (1.0, (0.08, 0.02, 0.2))])
    shrink = _part(context, "pt_datamapper", "shrink", grp, "Flare Out")
    shrink.b4d_pm_target = "RADIUS"                   # a tight core at the nozzle, widening as it goes
    shrink.b4d_pm_lower, shrink.b4d_pm_upper = 40.0, 220.0
    _curve(shrink, [(0.0, 0.0), (1.0, 1.0)])
    _fade(context, grp, [(0.0, 1.0), (0.5, 0.7), (1.0, 0.0)])
    return [grp]


# --- Smoke & Fire and Liquids (Blender's own fluid simulation, fluids.py) ---------------------------------------------

def _fluid_source(context, root, name, mesh_fn, location, key, role="source"):
    """A mesh that gives off gas or liquid: a Fluid Flow tag (fluids.py) on it. Make the Output box first."""
    import bmesh
    from . import fluids
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    mesh_fn(bm)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob["b4d_fx_role"] = role
    ob.hide_render = True                             # what shows is the gas or the liquid, not the source
    ob.display_type = "WIRE"
    context.collection.objects.link(ob)
    ob.parent = root
    ob.location = location
    context.view_layer.update()
    fluids.add(context, ob, key)
    return ob


def _fluid_output(context, root, gas, lo, hi, res, frames=120):
    """The effect's own Output box (lo..hi about the effect), so two effects never share a box that holds only one."""
    from . import fluids
    out = fluids.make_output(context, gas, ())
    out["b4d_fx_role"] = "output"
    if "b4d_auto_size" in out:                        # the preset's box is made to fit its effect: kept as it is
        del out["b4d_auto_size"]
    out.parent = root
    out.location = [(a + b) / 2 for a, b in zip(lo, hi)]
    out.scale = [(b - a) / 2 for a, b in zip(lo, hi)]
    d = fluids.domain(out)
    d.resolution_max = res
    d.cache_frame_start = context.scene.frame_start
    d.cache_frame_end = max(context.scene.frame_end, context.scene.frame_start + frames)
    return out, d


def _gas_look(out, name, color, density, flames=1.0):
    """The box's own volume material: the smoke's colour and thickness, light from the flames."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    o = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    for n in [n for n in nt.nodes if n.type != "OUTPUT_MATERIAL"]:
        nt.nodes.remove(n)
    v = nt.nodes.new("ShaderNodeVolumePrincipled")
    v.inputs["Color"].default_value = (*color, 1.0)
    v.inputs["Density"].default_value = density
    v.inputs["Blackbody Intensity"].default_value = flames
    nt.links.new(v.outputs[0], o.inputs["Volume"])
    out.data.materials.clear()
    out.data.materials.append(mat)


def _disc(r, depth):
    import bmesh

    def make(bm):
        bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=r, radius2=r, depth=depth)
    return make


def _ball(r):
    import bmesh

    def make(bm):
        bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=r)
    return make


def _block(sx, sy, sz):
    import bmesh
    from mathutils import Matrix

    def make(bm):
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((sx, sy, sz, 1.0)))
    return make


def _flicker(src, scale, speed):
    """Patchy, moving emission (a Clouds texture drifting through the source): flames come up in tongues and smoke in
    puffs, not as one smooth column. Plain Blender's own flow texture, its offset driven by the frame."""
    from . import fluids
    f = fluids.flow(src)
    tex = bpy.data.textures.new(src.name + " Flicker", "CLOUDS")
    tex.noise_scale = 0.25
    tex.noise_depth = 2
    f.use_texture, f.noise_texture = True, tex
    f.texture_map_type, f.texture_size = "AUTO", scale
    m = fluids.fluid_mod(src, "FLOW")
    fc = src.driver_add(f'modifiers["{m.name}"].flow_settings.texture_offset')
    fc.driver.expression = f"frame * {speed}"


def _smoke_vent(context, root, name, r, density, temp, vort, dissolve, color, look_density, box, res, smoke):
    out, d = _fluid_output(context, root, True, *box, res)
    src = _fluid_source(context, root, name, _disc(r, 0.05), (0, 0, 0.025), "FLUID_FLOW")
    from . import fluids
    f = fluids.flow(src)
    f.flow_type = "SMOKE"                             # smoke only, whatever the tag's default
    f.density, f.temperature = density, temp
    f.smoke_color = color
    f.use_initial_velocity, f.velocity_coord = True, (0.0, 0.0, 1.0)
    _flicker(src, 1.0, 0.03)
    d.vorticity = vort
    d.alpha, d.beta = 0.0, 1.0                        # warmth lifts it; it is not lighter for being thick
    d.use_dissolve_smoke, d.dissolve_speed = dissolve > 0, max(1, int(dissolve))
    d.use_dissolve_smoke_log = True
    _gas_look(out, smoke, color, look_density, flames=0.0)
    return []


def _sim_steam(context, root):
    # steam: thin, white, warm, quick to thin away (dissolve), a gentle curl
    return _smoke_vent(context, root, "Hot Surface", 0.12, 0.6, 0.8, 0.35, 25, (0.95, 0.95, 0.97), 3.0,
                       ((-0.5, -0.5, 0.0), (0.5, 0.5, 1.4)), 64, "Steam")


def _liquid_box(context, root, lo, hi, res):
    out, d = _fluid_output(context, root, False, lo, hi, res)
    for side in ("bottom", "left", "right", "front", "back"):   # a closed tank, open at the top
        setattr(d, "use_collision_border_" + side, True)
    return out, d


def _pour(context, root, name, loc, r, depth, velocity):
    src = _fluid_source(context, root, name, _disc(r, depth), loc, "LIQUID")
    from . import fluids
    f = fluids.flow(src)
    f.flow_behavior = "INFLOW"
    f.use_initial_velocity, f.velocity_coord = True, velocity
    f.use_plane_init = False
    return src


def _liquid_pour(context, root):
    # a spout 1.1 m up pouring sideways at 1.2 m/s: the stream arcs down and spreads across the floor of the tank
    _liquid_box(context, root, (-1.0, -0.8, 0.0), (1.2, 0.8, 1.3), 64)
    _pour(context, root, "Spout", (-0.8, 0.0, 1.1), 0.06, 0.12, (1.2, 0.0, 0.0))
    return []


def _liquid_fountain(context, root):
    # a standpipe shooting up at 4 m/s (about 0.8 m high), falling back and filling the pool; the pipe is tall so the
    # water leaves it already moving (a flat nozzle a cell or two deep loses most of its speed)
    _liquid_box(context, root, (-0.8, -0.8, 0.0), (0.8, 0.8, 1.2), 64)
    _pour(context, root, "Nozzle", (0.0, 0.0, 0.15), 0.08, 0.3, (0.0, 0.0, 4.0))
    return []


def _liquid_block(context, root):
    # the dam break: a block of water against one end of a long tank, let go on the first frame
    _liquid_box(context, root, (-1.0, -0.4, 0.0), (1.0, 0.4, 1.0), 72)
    _fluid_source(context, root, "Water", _block(0.6, 0.8, 0.8), (-0.69, 0.0, 0.41), "LIQUID")
    return []


# --- Network Effect: a beat of sharp turns, traced -----------------------------------------------------------------

def _pulse(context, parent, role, name, gap, chance, seed=0, invert=False):
    c = _part(context, "pt_timecondition", role, parent, name)
    c.b4d_pt_mode = "PULSE"
    c.b4d_pt_start, c.b4d_pt_duration, c.b4d_pt_gap = 1, 1, gap
    c.b4d_pt_chance, c.b4d_pt_seed, c.b4d_pt_invert = chance, seed, invert
    return c


def _flip(context, parent, axis, name):
    m = _part(context, "pt_math", "flip_" + axis.lower(), parent, name)
    m.b4d_mt_part, m.b4d_mt_axis, m.b4d_mt_op, m.b4d_mt_value = "VELOCITY", axis, "MULTIPLY", -1.0
    return m


def _turn(context, grp, parent, role, name, gap, chance, axis, into_name, seed=0):
    """A Pulse Time Condition under grp whose Switch Group moves the particles it picks into their own group, where
    a Math turns them (velocity axis x -1)."""
    c = _pulse(context, grp, role, name, gap, chance, seed)
    to = _part(context, "pt_group", "grp_" + axis.lower(), parent, into_name)
    _match_look(grp, to)
    sw = _part(context, "pt_switchgroup", "sw_" + axis.lower(), c, "Switch to " + into_name)
    sw.b4d_sw_into = to
    _flip(context, to, axis, "Turn " + axis)
    return to


def _wrapper(context, root, src):
    """The Surface Flow that holds the particles on the Wrap Around model (none picked: it does nothing)."""
    f = _part(context, "pt_surfaceflow", "flow", root, "Wrap")
    f.b4d_sf_catch = 5.0
    f.b4d_sf_offset = 0.5
    f.b4d_sf_speed = src.b4d_pe_speed                # they keep their speed round every corner
    f.b4d_sf_drip = math.pi                          # and never let go, not at a cube's edge nor under a sphere
    f.b4d_sf_cling = 0.0
    f.b4d_pf_response = 100.0
    f.b4d_sf_wrap = True                             # Stick: on the surface always, heading carried over each edge
    f.b4d_sf_square = True                           # along the face's own X or Y
    f.b4d_sf_speed = 0.0                             # (their own speed)
    return f


def _match_look(src, dst):
    for p in ("b4d_pg_draw", "b4d_pg_dot"):
        try:
            setattr(dst, p, getattr(src, p))
        except (AttributeError, TypeError):
            pass


def _trails(context, root, grp, amount, width, color, glow, from_particles=False, second=None):
    """A Tracer on grp's particles (From End: the last amount frames), drawn as glowing tubes in renders."""
    from . import generators
    tr = bpy.data.objects.new("Trails", bpy.data.meshes.new("Trails"))
    context.collection.objects.link(tr)
    tr["b4d_type"] = "tracer"
    tr["b4d_fx_role"] = "trails"
    tr.parent = root
    if _seq[0] is not None:
        tr["b4d_om_order"] = float(_seq[0]); _seq[0] += 1
    generators.rebuild(tr)
    it = tr.b4d_trace_list.add(); it.obj = grp
    for name, v in (("Limit", ("From End", 2)), ("Amount", (amount,))):
        sl = generators.slot(tr, name)
        for x in (v if sl else ()):                  # a menu takes its item's name, an older number input the number
            try:
                setattr(*sl, x)
                break
            except TypeError:
                pass
    look = tr.modifiers.new("Trail Look", "NODES")
    look.node_group = _trail_look(width)
    look.show_in_editmode = False
    tr.data.materials.append(_trail_material(color, glow, from_particles, second))
    tr["b4d_trail_mat"] = tr.data.materials[0].name
    return tr


def _trail_look(width):
    g = bpy.data.node_groups.new("Blenda Trail Look", "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    w = g.interface.new_socket("Width", in_out="INPUT", socket_type="NodeSocketFloat")
    w.default_value, w.min_value = width, 0.0
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n, L = g.nodes, g.links
    i, o = n.new("NodeGroupInput"), n.new("NodeGroupOutput")
    cm = n.new("ShaderNodeMath"); cm.operation = "MULTIPLY"; cm.inputs[1].default_value = 0.005   # cm wide -> m radius
    L.new(i.outputs["Width"], cm.inputs[0])
    r = n.new("GeometryNodeSetCurveRadius"); L.new(i.outputs["Geometry"], r.inputs["Curve"]); L.new(cm.outputs[0], r.inputs["Radius"])
    prof = n.new("GeometryNodeCurvePrimitiveCircle"); prof.inputs["Resolution"].default_value = 6
    prof.inputs["Radius"].default_value = 1.0
    tube = n.new("GeometryNodeCurveToMesh"); L.new(r.outputs[0], tube.inputs["Curve"]); L.new(prof.outputs["Curve"], tube.inputs["Profile Curve"])
    if "Scale" in tube.inputs:
        L.new(cm.outputs[0], tube.inputs["Scale"])
    mat = n.new("GeometryNodeSetMaterialIndex"); L.new(tube.outputs[0], mat.inputs[0])
    L.new(mat.outputs[0], o.inputs["Geometry"])
    return g


def _trail_material(color, glow, rainbow, second=None):
    m = bpy.data.materials.new("Network Trails")
    m.use_nodes = True
    nt = m.node_tree
    for x in list(nt.nodes):
        nt.nodes.remove(x)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*color, 1.0)
    em.inputs["Strength"].default_value = glow
    if rainbow:                                     # each trail its own hue, from its place along the trails
        rnd = nt.nodes.new("ShaderNodeObjectInfo")
        geo = nt.nodes.new("ShaderNodeAttribute"); geo.attribute_name = "b4d_tid"
        hsv = nt.nodes.new("ShaderNodeCombineColor"); hsv.mode = "HSV"
        fr = nt.nodes.new("ShaderNodeMath"); fr.operation = "FRACT"
        mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = 0.137
        nt.links.new(geo.outputs["Fac"], mul.inputs[0]); nt.links.new(mul.outputs[0], fr.inputs[0])
        nt.links.new(fr.outputs[0], hsv.inputs[0]); hsv.inputs[1].default_value = 0.75; hsv.inputs[2].default_value = 1.0
        nt.links.new(hsv.outputs[0], em.inputs["Color"])
        nt.nodes.remove(rnd)
    elif second is not None:                        # each trail somewhere between the two colours, mostly the first
        tid = nt.nodes.new("ShaderNodeAttribute"); tid.attribute_name = "b4d_tid"
        h = nt.nodes.new("ShaderNodeTexWhiteNoise"); h.noise_dimensions = "1D"
        nt.links.new(tid.outputs["Fac"], h.inputs["W"])
        sq = nt.nodes.new("ShaderNodeMath"); sq.operation = "POWER"; sq.inputs[1].default_value = 3.0
        nt.links.new(h.outputs["Value"], sq.inputs[0])
        mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"
        mix.inputs["A"].default_value = (*color, 1.0); mix.inputs["B"].default_value = (*second, 1.0)
        nt.links.new(sq.outputs[0], mix.inputs["Factor"])
        nt.links.new(mix.outputs["Result"], em.inputs["Color"])
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    m.diffuse_color = (*color, 1.0)
    return m


def _network_effect(context, root):
    _seq[0] = 0
    try:
        return _make_network_effect(context, root)
    finally:
        _seq[0] = None


def _make_network_effect(context, root):
    # the classic: a narrow slot shoots particles up and forward at 45 degrees; every 10 frames each one turns a sharp
    # corner, half of them flipping their forward part (Z), the other half their upward part (Y); then all come back
    # to the main group, so the beat repeats
    # every particle flies in the same upright plane (a thin slot), so the trails pile up into one dense sheet of
    # right-angled steps: (0, 1, 1) with its Y or its Z turned round is always a quarter turn
    grp, src = _start(context, root, "Network", "Slot")
    src.b4d_pe_shape = "RECTANGLE"
    src.b4d_pe_size = (1.0, 150.0, 0.0)
    src.b4d_pe_mode = "SHOT"
    src.b4d_pe_start = 1
    src.b4d_pe_count = 80
    src.b4d_pe_direction = "CUSTOM"
    src.b4d_pe_vector = (0.0, 1.0, 1.0)
    src.b4d_pe_vspace = "GLOBAL"
    src.b4d_pe_speed = 150.0
    src.b4d_pe_life = 0.0
    src.b4d_pe_pradius = 2.0
    src.b4d_pe_color = (0.25, 0.85, 0.8)
    _turn(context, grp, root, "turn_a", "Turn: 50%", 6, 50.0, "Z", "Turned Forward")
    _turn(context, grp, root, "turn_b", "Turn: the rest", 6, 100.0, "Y", "Turned Up")
    _wrapper(context, root, src)
    back = _part(context, "pt_switchgroup", "back", root, "Back to Network")
    back.b4d_sw_into = grp
    _trails(context, root, grp, 250, 1.0, (0.1, 0.75, 0.7), 1.2, second=(0.45, 0.15, 0.9))
    return [grp]


def _network_grid(context, root):
    _seq[0] = 0
    try:
        return _make_network_grid(context, root)
    finally:
        _seq[0] = None


def _make_network_grid(context, root):
    # a flat circuit board: particles stream along the ground (X) and turn left/right (flip X or Z) on the beat
    grp, src = _start(context, root, "Circuit", "Edge")
    src.rotation_euler = (0.0, 0.0, -math.pi / 2)    # pointing along +X
    src.b4d_pe_shape = "RECTANGLE"
    src.b4d_pe_size = (10.0, 400.0, 0.0)
    src.b4d_pe_rate = 6.0
    src.b4d_pe_stop = 120
    src.b4d_pe_direction = "CUSTOM"
    src.b4d_pe_vector = (1.0, 0.0, 1.0)
    src.b4d_pe_vspace = "GLOBAL"
    src.b4d_pe_speed = 120.0
    src.b4d_pe_life = 0.0
    src.b4d_pe_pradius = 1.5
    src.b4d_pe_color_mode = "RANDOM"
    _turn(context, grp, root, "turn_a", "Turn: 40%", 8, 40.0, "X", "Turned Back")
    _turn(context, grp, root, "turn_b", "Turn: 40% of the rest", 8, 40.0, "Z", "Turned Across")
    _wrapper(context, root, src)
    back = _part(context, "pt_switchgroup", "back", root, "Back to Circuit")
    back.b4d_sw_into = grp
    _trails(context, root, grp, 150, 1.0, (1.0, 1.0, 1.0), 1.2, from_particles=True)
    return [grp]


def _network_burst(context, root):
    _seq[0] = 0
    try:
        return _make_network_burst(context, root)
    finally:
        _seq[0] = None


def _make_network_burst(context, root):
    # from one point every way at once; on every beat each particle turns back along one of X, Y or Z, so the
    # trails zig-zag outward in sharp corners
    grp, src = _start(context, root, "Data", "Core")
    src.b4d_pe_shape = "CUBE"
    src.b4d_pe_size = (10.0, 10.0, 10.0)
    src.b4d_pe_mode = "SHOT"
    src.b4d_pe_start = 1
    src.b4d_pe_count = 60
    src.b4d_pe_direction = "CUSTOM"
    src.b4d_pe_vector = (1.0, 1.0, 1.0)
    src.b4d_pe_vspace = "GLOBAL"
    src.b4d_pe_speed = 120.0
    src.b4d_pe_life = 0.0
    src.b4d_pe_pradius = 1.5
    src.b4d_pe_color = (1.0, 0.55, 0.2)
    _turn(context, grp, root, "turn_a", "Turn: a third", 12, 33.3, "X", "Turned X")
    _turn(context, grp, root, "turn_b", "Turn: half the rest", 12, 50.0, "Y", "Turned Y")
    _turn(context, grp, root, "turn_c", "Turn: the rest", 12, 100.0, "Z", "Turned Z")
    _wrapper(context, root, src)
    back = _part(context, "pt_switchgroup", "back", root, "Back to Data")
    back.b4d_sw_into = grp
    _trails(context, root, grp, 200, 1.0, (1.0, 0.45, 0.1), 1.2, second=(1.0, 0.12, 0.3))
    return [grp]


BUILDERS = {"tracer_fire": _tracer, "rocket_smoke": _smoke, "sparks": _sparks, "magic_dust": _magic_dust,
            "confetti": _confetti, "snow": _snow, "rain": _rain, "birds": _birds, "fish": _fish,
            "marbles": _marbles, "fireworks": _fireworks, "explosion_ground": _explosion_ground,
            "explosion_air": _explosion_air, "explosion_nuclear": _explosion_nuclear,
            "tornado": _tornado, "tire_smoke": _tire_smoke, "rain_objects": _rain_objects,
            "laser_bolts": _laser_bolts, "laser_beam": _laser_beam, "gunfire_impacts": _gunfire_impacts,
            "grinder_sparks": _grinder_sparks, "welding_sparks": _welding_sparks,
            "sorcerer_portal": _sorcerer_portal, "cosmic_portal": _cosmic_portal,
            "campfire_embers": _campfire_embers, "fountain": _fountain, "bubbles": _bubbles,
            "falling_leaves": _falling_leaves, "fireflies": _fireflies, "steam": _steam, "dust_impact": _dust_impact,
            "explosion_smoke": _explosion_smoke, "thruster_flame": _thruster_flame,
            "sim_steam": _sim_steam, "sim_pour": _liquid_pour, "sim_fountain": _liquid_fountain,
            "sim_water_block": _liquid_block, "network_effect": _network_effect, "network_grid": _network_grid,
            "network_burst": _network_burst}


# --- the Asset Browser's side ----------------------------------------------------------------------------------------

def place(context, a, location=None, target=None):
    for m in _others():
        if a["id"] in m.PRESETS:
            return m.place(context, a, location=location, target=target)
    return build(context, a["id"], location=location, target=target)


def register():
    P = bpy.props
    O = bpy.types.Object
    O.b4d_fx_attach = P.PointerProperty(
        name="Attach To", type=bpy.types.Object, update=_attach_update,
        description="The model the effect rides along with; drop the preset on a model to attach it where you dropped it")
    O.b4d_fx_model = P.PointerProperty(
        name="Model", type=bpy.types.Object, poll=_model_poll, update=_model_update,
        description="Your own model for the particles to show, in place of the stand-in; or drag your model onto the "
                    "effect in the Object Manager")
    O.b4d_fx_wrap = P.PointerProperty(
        name="Wrap Around", type=bpy.types.Object, update=_wrap_update,
        description="A model for the network to crawl over: particles are born on its surface and stay on it; or drop "
                    "the preset on the model")
    O.b4d_fx_aim = P.PointerProperty(
        name="Aim At", type=bpy.types.Object, update=_aim_update,
        description="What the effect points at: its own Target, or any object, which it follows as it moves")
    kinds.add(KIND, LABEL, ICON, tabs=[("EFFECT", "Effect")], pages={"EFFECT": page}, titles={"EFFECT": LABEL},
              describe="A ready-made particle effect: its few main controls here, everything else on its parts")


def unregister():
    for n in ("b4d_fx_attach", "b4d_fx_aim", "b4d_fx_model", "b4d_fx_wrap"):
        if hasattr(bpy.types.Object, n):
            delattr(bpy.types.Object, n)
    kinds.KINDS.pop(KIND, None)

# SPDX-License-Identifier: GPL-3.0-or-later
"""Looks: finished, film-matched ways to render a Particle Group, picked from one menu on its Render page.

A look sets the group's render settings (streaks, glowing shapes...) and gives the group a material of its own, named
after the look ("Sparks [Particle Group]"): an ordinary Blender material whose colour runs over each particle's life
along the look's colour ramp. The look's few controls are the group's own settings, wired into that material by drivers,
so the file renders the same in plain Blender, in Cycles and in EEVEE.

A look never overwrites a material it did not make: Custom keeps the group's own Render settings, and the group can be
given any material at all. A look's material edited by hand is kept as it is (Reset Look builds it fresh).

Cinematic Finish sets the shot around the particles: motion blur (render setting), bloom (a Glare node in the scene's
compositor) and depth of field (the camera's own focus settings)."""
import bpy

# name, group heading, what it is based on, render settings, colour ramp over life, how the ramp colours it, controls
LOOKS = {
    "SPARKS": dict(
        name="Sparks", group="Fire and Energy",
        ref="Terminator 2, the steel mill: white-hot sparks streaking off molten metal, cooling to orange as they fall",
        set=dict(b4d_pg_render="STREAKS", b4d_pg_core=(1.0, 0.9, 0.7), b4d_pg_glow_color=(1.0, 0.3, 0.04),
                 b4d_pg_glow=2.0, b4d_pg_length=1.5, b4d_pg_size=60.0, b4d_pg_falloff=1.0, b4d_pg_opacity=100.0,
                 b4d_pg_cool=100.0, b4d_pg_flicker=0.0),
        ramp=((0.0, (1.0, 0.85, 0.6)), (0.08, (1.0, 0.5, 0.1)), (0.45, (1.0, 0.24, 0.02)), (1.0, (0.3, 0.02, 0.0))),
        tint="MULTIPLY",
        controls=(("Colour over Life", "b4d_pg_cool"), ("Brightness", "b4d_pg_glow"), ("Streak Length", "b4d_pg_length"),
                  ("Size", "b4d_pg_size"))),
    "EMBERS": dict(
        name="Embers", group="Fire and Energy",
        ref="Campfire embers at night: tiny sharp red-orange points that flicker and dim to deep red as they drift up",
        set=dict(b4d_pg_render="SHAPES", b4d_pg_shape="SPARK", b4d_pg_shading="GLOW", b4d_pg_glow=8.0,
                 b4d_pg_size=260.0, b4d_pg_falloff=2.5, b4d_pg_opacity=100.0, b4d_pg_turn=100.0, b4d_pg_spin=0.0,
                 b4d_pg_cool=70.0, b4d_pg_flicker=60.0),
        ramp=((0.0, (1.0, 0.45, 0.1)), (0.4, (1.0, 0.22, 0.02)), (1.0, (0.5, 0.03, 0.0))),
        tint="REPLACE",
        controls=(("Colour over Life", "b4d_pg_cool"), ("Brightness", "b4d_pg_glow"), ("Flicker", "b4d_pg_flicker"),
                  ("Size", "b4d_pg_size"))),
    "PORTAL": dict(
        name="Sorcerer's Portal", group="Fire and Energy",
        ref="Doctor Strange (the Everest portal) and Avengers: Endgame (the portals): a spinning ring of white-hot "
            "orange sparks, flung off the rim and falling",
        set=dict(b4d_pg_render="STREAKS", b4d_pg_core=(1.0, 0.92, 0.72), b4d_pg_glow_color=(1.0, 0.38, 0.05),
                 b4d_pg_glow=3.0, b4d_pg_length=2.5, b4d_pg_size=50.0, b4d_pg_falloff=1.0, b4d_pg_opacity=100.0,
                 b4d_pg_cool=80.0, b4d_pg_flicker=0.0),
        ramp=((0.0, (1.0, 0.88, 0.6)), (0.15, (1.0, 0.55, 0.12)), (0.6, (1.0, 0.3, 0.03)), (1.0, (0.4, 0.05, 0.0))),
        tint="MULTIPLY",
        controls=(("Colour over Life", "b4d_pg_cool"), ("Brightness", "b4d_pg_glow"), ("Streak Length", "b4d_pg_length"),
                  ("Window Glow", "b4d_pg_window"))),
    "WELDING": dict(
        name="Welding Sparks", group="Fire and Energy",
        ref="Flashdance, the opening welding shot: a shower of short white-hot sparks off the torch, snapping yellow "
            "then orange as they bounce and die",
        set=dict(b4d_pg_render="STREAKS", b4d_pg_core=(1.0, 1.0, 0.95), b4d_pg_glow_color=(1.0, 0.6, 0.15),
                 b4d_pg_glow=4.0, b4d_pg_length=1.2, b4d_pg_size=35.0, b4d_pg_falloff=1.2, b4d_pg_opacity=100.0,
                 b4d_pg_cool=100.0, b4d_pg_flicker=0.0),
        ramp=((0.0, (1.0, 1.0, 0.95)), (0.2, (1.0, 0.8, 0.4)), (0.6, (1.0, 0.45, 0.08)), (1.0, (0.6, 0.12, 0.0))),
        tint="MULTIPLY",
        controls=(("Colour over Life", "b4d_pg_cool"), ("Brightness", "b4d_pg_glow"), ("Streak Length", "b4d_pg_length"),
                  ("Size", "b4d_pg_size"))),
    "FIRE": dict(
        name="Fire Particles", group="Fire and Energy",
        ref="Backdraft, the burning warehouse: glowing flecks swirling up out of the flames, yellow at first, then "
            "orange, red and dark as they cool",
        set=dict(b4d_pg_render="SHAPES", b4d_pg_shape="DOT", b4d_pg_shading="GLOW", b4d_pg_glow=6.0,
                 b4d_pg_size=180.0, b4d_pg_falloff=2.0, b4d_pg_opacity=100.0, b4d_pg_turn=100.0, b4d_pg_spin=0.0,
                 b4d_pg_cool=100.0, b4d_pg_flicker=50.0),
        ramp=((0.0, (1.0, 0.85, 0.4)), (0.3, (1.0, 0.5, 0.1)), (0.7, (0.9, 0.15, 0.02)), (1.0, (0.15, 0.02, 0.0))),
        tint="REPLACE",
        controls=(("Colour over Life", "b4d_pg_cool"), ("Brightness", "b4d_pg_glow"), ("Flicker", "b4d_pg_flicker"),
                  ("Size", "b4d_pg_size"))),
    "FIREWORKS": dict(
        name="Fireworks", group="Fire and Energy",
        ref="The Lord of the Rings: The Fellowship of the Ring, the party fireworks: long golden trails that droop "
            "like a willow, twinkling and fading to red",
        set=dict(b4d_pg_render="STREAKS", b4d_pg_core=(1.0, 0.95, 0.8), b4d_pg_glow_color=(1.0, 0.6, 0.15),
                 b4d_pg_glow=3.0, b4d_pg_length=4.0, b4d_pg_size=45.0, b4d_pg_falloff=1.0, b4d_pg_opacity=100.0,
                 b4d_pg_cool=100.0, b4d_pg_flicker=40.0),
        ramp=((0.0, (1.0, 0.95, 0.8)), (0.3, (1.0, 0.7, 0.25)), (0.75, (1.0, 0.4, 0.06)), (1.0, (0.25, 0.04, 0.0))),
        tint="MULTIPLY",
        controls=(("Colour over Life", "b4d_pg_cool"), ("Brightness", "b4d_pg_glow"), ("Trail Length", "b4d_pg_length"),
                  ("Twinkle", "b4d_pg_flicker"))),
    "PLASMA": dict(
        name="Plasma", group="Fire and Energy",
        ref="The Avengers (2012), the glowing cube's energy: white-hot streaks with a blue glow, fading to violet",
        set=dict(b4d_pg_render="STREAKS", b4d_pg_core=(0.85, 0.95, 1.0), b4d_pg_glow_color=(0.25, 0.45, 1.0),
                 b4d_pg_glow=3.0, b4d_pg_length=2.0, b4d_pg_size=50.0, b4d_pg_falloff=1.0, b4d_pg_opacity=100.0,
                 b4d_pg_cool=100.0, b4d_pg_flicker=30.0),
        ramp=((0.0, (0.9, 0.95, 1.0)), (0.4, (0.5, 0.65, 1.0)), (1.0, (0.35, 0.15, 0.9))),
        tint="MULTIPLY",
        controls=(("Colour over Life", "b4d_pg_cool"), ("Brightness", "b4d_pg_glow"), ("Streak Length", "b4d_pg_length"),
                  ("Flicker", "b4d_pg_flicker"))),
    "MAGIC": dict(
        name="Magic Dust", group="Fire and Energy",
        ref="Peter Pan, the fairy dust: tiny gold stars that twinkle and turn as they trail off and fade",
        set=dict(b4d_pg_render="SHAPES", b4d_pg_shape="STAR", b4d_pg_shading="GLOW", b4d_pg_glow=5.0,
                 b4d_pg_size=220.0, b4d_pg_falloff=2.0, b4d_pg_opacity=100.0, b4d_pg_turn=100.0, b4d_pg_spin=90.0,
                 b4d_pg_cool=100.0, b4d_pg_flicker=70.0),
        ramp=((0.0, (1.0, 0.95, 0.7)), (0.5, (1.0, 0.8, 0.35)), (1.0, (0.6, 0.4, 0.15))),
        tint="REPLACE",
        controls=(("Colour over Life", "b4d_pg_cool"), ("Brightness", "b4d_pg_glow"), ("Twinkle", "b4d_pg_flicker"),
                  ("Spin", "b4d_pg_spin"))),
    "BOKEH": dict(
        name="Bokeh", group="Light and Air",
        ref="Collateral, Los Angeles at night: city lights thrown out of focus into big soft discs, warm amber and rose",
        set=dict(b4d_pg_render="SHAPES", b4d_pg_shape="DOT", b4d_pg_shading="GLOW", b4d_pg_glow=1.5,
                 b4d_pg_size=500.0, b4d_pg_falloff=0.15, b4d_pg_opacity=30.0, b4d_pg_turn=0.0, b4d_pg_spin=0.0,
                 b4d_pg_cool=100.0, b4d_pg_flicker=0.0),
        ramp=((0.0, (1.0, 0.6, 0.2)), (0.5, (1.0, 0.45, 0.2)), (1.0, (0.95, 0.35, 0.3))),
        tint="REPLACE",
        controls=(("Colour Range", "b4d_pg_cool"), ("Brightness", "b4d_pg_glow"), ("Opacity", "b4d_pg_opacity"),
                  ("Size", "b4d_pg_size"))),
    "DUST": dict(
        name="Dust in Light", group="Light and Air",
        ref="Raiders of the Lost Ark, the Map Room: specks of dust hanging in a shaft of sunlight, a few catching "
            "the light and glinting",
        set=dict(b4d_pg_render="SHAPES", b4d_pg_shape="DOT", b4d_pg_shading="GLOW", b4d_pg_glow=1.2,
                 b4d_pg_size=120.0, b4d_pg_falloff=1.5, b4d_pg_opacity=70.0, b4d_pg_turn=0.0, b4d_pg_spin=0.0,
                 b4d_pg_cool=100.0, b4d_pg_flicker=40.0),
        ramp=((0.0, (1.0, 0.92, 0.78)), (1.0, (1.0, 0.85, 0.65))),
        tint="REPLACE",
        controls=(("Brightness", "b4d_pg_glow"), ("Glints", "b4d_pg_flicker"), ("Opacity", "b4d_pg_opacity"),
                  ("Size", "b4d_pg_size"))),
    "SNOW": dict(
        name="Snow", group="Weather",
        ref="Fargo, the snowy roads: soft white flakes drifting down, the near ones bigger and softer",
        set=dict(b4d_pg_render="SHAPES", b4d_pg_shape="DOT", b4d_pg_shading="UNLIT",
                 b4d_pg_size=200.0, b4d_pg_falloff=1.2, b4d_pg_opacity=90.0, b4d_pg_turn=0.0, b4d_pg_spin=0.0,
                 b4d_pg_cool=100.0, b4d_pg_flicker=0.0),
        ramp=((0.0, (0.95, 0.97, 1.0)), (1.0, (0.9, 0.93, 1.0))),
        tint="REPLACE",
        controls=(("Opacity", "b4d_pg_opacity"), ("Softness", "b4d_pg_falloff"), ("Size", "b4d_pg_size"))),
    "RAIN": dict(
        name="Rain", group="Weather",
        ref="Blade Runner, the city at night: thin pale streaks of rain falling past the lights",
        set=dict(b4d_pg_render="STREAKS", b4d_pg_core=(0.85, 0.9, 1.0), b4d_pg_glow_color=(0.5, 0.6, 0.75),
                 b4d_pg_glow=0.6, b4d_pg_length=3.0, b4d_pg_size=25.0, b4d_pg_falloff=1.5, b4d_pg_opacity=60.0,
                 b4d_pg_cool=100.0, b4d_pg_flicker=0.0),
        ramp=((0.0, (1.0, 1.0, 1.0)), (1.0, (0.85, 0.9, 1.0))),
        tint="MULTIPLY",
        controls=(("Brightness", "b4d_pg_glow"), ("Streak Length", "b4d_pg_length"), ("Opacity", "b4d_pg_opacity"),
                  ("Size", "b4d_pg_size"))),
    "STARS": dict(
        name="Stars", group="Space",
        ref="Interstellar, deep space: sharp points of light of every brightness, some faintly blue, some warm, "
            "twinkling",
        set=dict(b4d_pg_render="SHAPES", b4d_pg_shape="SPARK", b4d_pg_shading="GLOW", b4d_pg_glow=10.0,
                 b4d_pg_size=300.0, b4d_pg_falloff=3.0, b4d_pg_opacity=100.0, b4d_pg_turn=0.0, b4d_pg_spin=0.0,
                 b4d_pg_cool=100.0, b4d_pg_flicker=50.0),
        ramp=((0.0, (0.85, 0.9, 1.0)), (0.5, (1.0, 0.97, 0.9)), (1.0, (1.0, 0.85, 0.7))),
        tint="REPLACE",
        controls=(("Colour Range", "b4d_pg_cool"), ("Brightness", "b4d_pg_glow"), ("Twinkle", "b4d_pg_flicker"),
                  ("Size", "b4d_pg_size"))),
    "POLLEN": dict(
        name="Pollen", group="Light and Air",
        ref="Gladiator, the wheat field: seeds and pollen floating in low golden sunlight, soft and slow",
        set=dict(b4d_pg_render="SHAPES", b4d_pg_shape="DOT", b4d_pg_shading="GLOW", b4d_pg_glow=1.6,
                 b4d_pg_size=160.0, b4d_pg_falloff=1.0, b4d_pg_opacity=80.0, b4d_pg_turn=0.0, b4d_pg_spin=0.0,
                 b4d_pg_cool=100.0, b4d_pg_flicker=25.0),
        ramp=((0.0, (1.0, 0.85, 0.5)), (0.5, (1.0, 0.78, 0.4)), (1.0, (0.95, 0.7, 0.35))),
        tint="REPLACE",
        controls=(("Brightness", "b4d_pg_glow"), ("Glints", "b4d_pg_flicker"), ("Opacity", "b4d_pg_opacity"),
                  ("Size", "b4d_pg_size"))),
    "HAIL": dict(
        name="Hail", group="Weather",
        ref="Twister, the hailstorm: hard white pellets of ice pelting down, sharp-edged and bright",
        set=dict(b4d_pg_render="SHAPES", b4d_pg_shape="DOT", b4d_pg_shading="UNLIT",
                 b4d_pg_size=130.0, b4d_pg_falloff=0.35, b4d_pg_opacity=100.0, b4d_pg_turn=0.0, b4d_pg_spin=0.0,
                 b4d_pg_cool=100.0, b4d_pg_flicker=0.0),
        ramp=((0.0, (0.92, 0.96, 1.0)), (1.0, (0.85, 0.9, 0.97))),
        tint="REPLACE",
        controls=(("Opacity", "b4d_pg_opacity"), ("Softness", "b4d_pg_falloff"), ("Size", "b4d_pg_size"))),
    "ASH": dict(
        name="Ash Fall", group="Weather",
        ref="The Road, the burnt land: grey flakes of ash drifting down out of a dead sky, turning as they fall",
        set=dict(b4d_pg_render="SHAPES", b4d_pg_shape="SQUARE", b4d_pg_shading="UNLIT",
                 b4d_pg_size=140.0, b4d_pg_falloff=0.8, b4d_pg_opacity=85.0, b4d_pg_turn=100.0, b4d_pg_spin=60.0,
                 b4d_pg_cool=100.0, b4d_pg_flicker=0.0),
        ramp=((0.0, (0.55, 0.53, 0.5)), (0.5, (0.4, 0.39, 0.37)), (1.0, (0.25, 0.24, 0.23))),
        tint="REPLACE",
        controls=(("Shade Range", "b4d_pg_cool"), ("Opacity", "b4d_pg_opacity"), ("Tumble", "b4d_pg_spin"),
                  ("Size", "b4d_pg_size"))),
    "GLITTER": dict(
        name="Glitter", group="Stylized",
        ref="Moulin Rouge!, the stage: a cloud of glitter flashing gold, rose and silver as it turns in the lights",
        set=dict(b4d_pg_render="SHAPES", b4d_pg_shape="SPARK", b4d_pg_shading="GLOW", b4d_pg_glow=6.0,
                 b4d_pg_size=160.0, b4d_pg_falloff=2.5, b4d_pg_opacity=100.0, b4d_pg_turn=100.0, b4d_pg_spin=0.0,
                 b4d_pg_cool=100.0, b4d_pg_flicker=90.0),
        ramp=((0.0, (1.0, 0.85, 0.45)), (0.35, (1.0, 0.55, 0.7)), (0.7, (0.85, 0.88, 1.0)), (1.0, (1.0, 0.8, 0.4))),
        tint="REPLACE",
        controls=(("Colour Range", "b4d_pg_cool"), ("Brightness", "b4d_pg_glow"), ("Flash", "b4d_pg_flicker"),
                  ("Size", "b4d_pg_size"))),
    "CONFETTI": dict(
        name="Confetti", group="Solids",
        ref="The Great Gatsby, the party: bright paper squares tumbling through the air in every colour",
        set=dict(b4d_pg_render="SHAPES", b4d_pg_shape="SQUARE", b4d_pg_shading="UNLIT",
                 b4d_pg_size=150.0, b4d_pg_falloff=0.3, b4d_pg_opacity=100.0, b4d_pg_turn=100.0, b4d_pg_spin=400.0,
                 b4d_pg_cool=100.0, b4d_pg_flicker=0.0),
        ramp=((0.0, (1.0, 0.15, 0.3)), (0.2, (1.0, 0.75, 0.05)), (0.4, (0.1, 0.8, 0.35)), (0.6, (0.1, 0.5, 1.0)),
              (0.8, (0.65, 0.25, 1.0)), (1.0, (1.0, 0.4, 0.1))),
        tint="REPLACE",
        controls=(("Colour Range", "b4d_pg_cool"), ("Tumble", "b4d_pg_spin"), ("Opacity", "b4d_pg_opacity"),
                  ("Size", "b4d_pg_size"))),
    "LEAVES": dict(
        name="Leaves", group="Solids",
        ref="Sleepy Hollow, the autumn wood: red, orange and brown leaves twisting down (for real leaf shapes, use "
            "the Falling Leaves preset)",
        set=dict(b4d_pg_render="SHAPES", b4d_pg_shape="SQUARE", b4d_pg_shading="UNLIT",
                 b4d_pg_size=200.0, b4d_pg_falloff=0.6, b4d_pg_opacity=100.0, b4d_pg_turn=100.0, b4d_pg_spin=120.0,
                 b4d_pg_cool=100.0, b4d_pg_flicker=0.0),
        ramp=((0.0, (0.75, 0.35, 0.04)), (0.4, (0.6, 0.1, 0.03)), (0.75, (0.8, 0.55, 0.1)), (1.0, (0.32, 0.16, 0.06))),
        tint="REPLACE",
        controls=(("Colour Range", "b4d_pg_cool"), ("Tumble", "b4d_pg_spin"), ("Opacity", "b4d_pg_opacity"),
                  ("Size", "b4d_pg_size"))),
    "GALAXY": dict(
        name="Galaxy Dust", group="Space",
        ref="Guardians of the Galaxy, the nebulae: soft glowing dust in deep blue, magenta and gold",
        set=dict(b4d_pg_render="SHAPES", b4d_pg_shape="DOT", b4d_pg_shading="GLOW", b4d_pg_glow=2.0,
                 b4d_pg_size=220.0, b4d_pg_falloff=1.0, b4d_pg_opacity=60.0, b4d_pg_turn=0.0, b4d_pg_spin=0.0,
                 b4d_pg_cool=100.0, b4d_pg_flicker=20.0),
        ramp=((0.0, (0.3, 0.45, 1.0)), (0.45, (0.85, 0.25, 0.9)), (0.8, (1.0, 0.6, 0.3)), (1.0, (1.0, 0.85, 0.6))),
        tint="REPLACE",
        controls=(("Colour Range", "b4d_pg_cool"), ("Brightness", "b4d_pg_glow"), ("Opacity", "b4d_pg_opacity"),
                  ("Size", "b4d_pg_size"))),
    "TOON": dict(
        name="Toon Dots", group="Stylized",
        ref="Spider-Man: Into the Spider-Verse, the printed look: flat hard-edged dots in bold comic colours",
        set=dict(b4d_pg_render="SHAPES", b4d_pg_shape="DOT", b4d_pg_shading="UNLIT",
                 b4d_pg_size=180.0, b4d_pg_falloff=0.1, b4d_pg_opacity=100.0, b4d_pg_turn=0.0, b4d_pg_spin=0.0,
                 b4d_pg_cool=100.0, b4d_pg_flicker=0.0),
        ramp=((0.0, (0.0, 0.75, 1.0)), (0.33, (1.0, 0.1, 0.55)), (0.66, (1.0, 0.85, 0.0)), (1.0, (0.05, 0.05, 0.1))),
        tint="REPLACE",
        controls=(("Colour Range", "b4d_pg_cool"), ("Opacity", "b4d_pg_opacity"), ("Size", "b4d_pg_size"))),
    "HOLO": dict(
        name="Holo Data", group="Stylized",
        ref="Blade Runner 2049, the holograms: small cyan squares of light flickering like a projection",
        set=dict(b4d_pg_render="SHAPES", b4d_pg_shape="SQUARE", b4d_pg_shading="GLOW", b4d_pg_glow=3.0,
                 b4d_pg_size=90.0, b4d_pg_falloff=0.5, b4d_pg_opacity=75.0, b4d_pg_turn=0.0, b4d_pg_spin=0.0,
                 b4d_pg_cool=100.0, b4d_pg_flicker=80.0),
        ramp=((0.0, (0.6, 1.0, 1.0)), (0.5, (0.2, 0.85, 1.0)), (1.0, (0.1, 0.35, 0.9))),
        tint="REPLACE",
        controls=(("Colour over Life", "b4d_pg_cool"), ("Brightness", "b4d_pg_glow"), ("Flicker", "b4d_pg_flicker"),
                  ("Opacity", "b4d_pg_opacity"))),
}
ORDER = ("SPARKS", "WELDING", "EMBERS", "FIRE", "FIREWORKS", "PLASMA", "PORTAL", "MAGIC",
         "BOKEH", "DUST", "POLLEN", "SNOW", "RAIN", "HAIL", "ASH", "CONFETTI", "LEAVES", "STARS", "GALAXY",
         "GLITTER", "TOON", "HOLO")
# each look's number in saved files: fixed for good, so adding looks never turns a saved look into another
IDS = dict(SPARKS=1, EMBERS=2, PORTAL=3, WELDING=4, FIRE=5, FIREWORKS=6, PLASMA=7, MAGIC=8, BOKEH=9, DUST=10, SNOW=11,
           RAIN=12, STARS=13, POLLEN=14, HAIL=15, ASH=16, GLITTER=17, CONFETTI=18, LEAVES=19, GALAXY=20, TOON=21,
           HOLO=22)
GROUPS = ("Fire and Energy", "Light and Air", "Weather", "Water", "Solids", "Space", "Stylized")

_previews = None


def _icon(key):
    """The look's small picture for the menu (a real render, in icons/looks), or 0 while there is none."""
    global _previews
    import os
    path = os.path.join(os.path.dirname(__file__), "icons", "looks", key.lower() + ".png")
    if not os.path.exists(path):
        return 0
    if _previews is None:
        from bpy.utils import previews
        _previews = previews.new()
    if key not in _previews:
        _previews.load(key, path, "IMAGE")
    return _previews[key].icon_id


def items():
    """The Look menu: Custom, then each group's looks under its heading."""
    out = [("CUSTOM", "Custom", "Your own render settings and material (the settings below)", "PREFERENCES", 0)]
    for g in GROUPS:
        keys = [k for k in ORDER if LOOKS[k]["group"] == g]
        if not keys:
            continue
        out.append(("", g, ""))                                    # a heading in the menu
        for k in keys:
            lk = LOOKS[k]
            out.append((k, lk["name"], "Based on " + lk["ref"], _icon(k), IDS[k]))
    return out


# --- picking a look --------------------------------------------------------------------------------------------------

def apply(group):
    """Set the group's render settings to its look (the material follows when the group's nodes are built)."""
    lk = LOOKS.get(group.b4d_pg_look)
    if lk is None:
        return
    for k, v in lk["set"].items():
        if k == "b4d_pg_render":
            continue
        setattr(group, k, v)
    if group.b4d_pg_render != lk["set"]["b4d_pg_render"]:
        group.b4d_pg_render = lk["set"]["b4d_pg_render"]               # rebuilds the group's nodes and material
    else:
        from . import particles
        particles._render_changed(group, bpy.context)


def material_name(group):
    lk = LOOKS.get(group.b4d_pg_look)
    return f"{lk['name']} [{group.name}]" if lk else ""


def _sig(mat):
    """What the material is made of: its nodes, their unlinked settings and their links (drivers move nothing here)."""
    nt = mat.node_tree
    if nt is None:
        return ""
    parts = []
    for n in sorted(nt.nodes, key=lambda n: n.name):
        vals = []
        for s in n.inputs:
            if not s.is_linked and hasattr(s, "default_value"):
                v = s.default_value
                try:
                    v = tuple(round(x, 4) for x in v)
                except TypeError:
                    v = round(v, 4) if isinstance(v, float) else v
                vals.append(v)
        ramp = tuple((round(e.position, 4), tuple(round(c, 4) for c in e.color)) for e in n.color_ramp.elements) \
            if n.bl_idname == "ShaderNodeValToRGB" else ()
        parts.append((n.bl_idname, tuple(vals), ramp))
    links = sorted((l.from_node.name, l.from_socket.identifier, l.to_node.name, l.to_socket.identifier) for l in nt.links)
    return repr((parts, links))


def edited(mat):
    """True when a look's material was changed by hand since the look built it."""
    got = mat.get("b4d_look_sig")
    return got is not None and got != _sig(mat)


def material_for(group):
    """The material the group renders with: its own (Custom with a Material picked), its look's, or None for the group's
    usual one."""
    look = getattr(group, "b4d_pg_look", "CUSTOM")
    if look == "CUSTOM":
        return group.b4d_pg_material
    lk = LOOKS.get(look)
    if lk is None:
        return None
    name = material_name(group)
    mat = bpy.data.materials.get(name)
    if mat is not None and edited(mat):
        return mat                                                   # theirs now: never built over
    from . import particles_nodes as pn
    mat = pn.material(group, name=name)
    _colour_over_life(mat, group, lk)
    mat["b4d_look_sig"] = _sig(mat)
    mat["b4d_look"] = look
    return mat


def reset(group):
    """Build the look's material fresh, dropping hand edits."""
    mat = bpy.data.materials.get(material_name(group))
    if mat is not None and "b4d_look_sig" in mat:
        del mat["b4d_look_sig"]
    from . import particles
    particles._render_changed(group, bpy.context)


def _colour_over_life(mat, group, lk):
    """Colour each particle along the look's ramp as it ages (Colour over Life: how far along it goes), and let it
    flicker (Flicker: how much its light wavers)."""
    from .particles_nodes import _mdriven, _mmath
    nt = mat.node_tree
    em = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeEmission"), None)
    if em is None:
        return
    life = nt.nodes.new("ShaderNodeAttribute"); life.attribute_name = "b4d_life"; life.attribute_type = "INSTANCER"
    along = _mmath(nt, "MULTIPLY", life.outputs["Fac"], _mdriven(nt, group, "b4d_pg_cool", "var / 100"))
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    els = ramp.color_ramp.elements
    stops = lk["ramp"]
    els[0].position, els[0].color = stops[0][0], (*stops[0][1], 1.0)
    els[1].position, els[1].color = stops[-1][0], (*stops[-1][1], 1.0)
    for pos, c in stops[1:-1]:
        e = els.new(pos); e.color = (*c, 1.0)
    nt.links.new(along, ramp.inputs["Fac"])
    colour = ramp.outputs["Color"]
    if lk["tint"] == "MULTIPLY":                                      # the streak's hot core and glow, cooling
        src = em.inputs["Color"].links[0].from_socket if em.inputs["Color"].is_linked else None
        mul = nt.nodes.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"
        mul.inputs["Factor"].default_value = 1.0
        if src is not None:
            nt.links.new(src, mul.inputs["A"])
        else:
            mul.inputs["A"].default_value = (*em.inputs["Color"].default_value[:3], 1.0)
        nt.links.new(colour, mul.inputs["B"])
        colour = mul.outputs["Result"]
    nt.links.new(colour, em.inputs["Color"])
    # flicker: each particle's light wavers on its own (a slow noise along its life, offset per particle)
    info = nt.nodes.new("ShaderNodeObjectInfo")
    w = _mmath(nt, "ADD", _mmath(nt, "MULTIPLY", life.outputs["Fac"], 30.0), _mmath(nt, "MULTIPLY", info.outputs["Random"], 100.0))
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.noise_dimensions = "1D"
    nz.inputs["Scale"].default_value = 1.0; nz.inputs["Detail"].default_value = 1.0
    nt.links.new(w, nz.inputs["W"])
    amt = _mdriven(nt, group, "b4d_pg_flicker", "var / 100")
    waver = _mmath(nt, "SUBTRACT", 1.0, _mmath(nt, "MULTIPLY", amt,
                                               _mmath(nt, "MAXIMUM", _mmath(nt, "MULTIPLY", _mmath(nt, "SUBTRACT", 0.62, nz.outputs["Fac"]), 4.0), 0.0)))
    strength = em.inputs["Strength"]
    if strength.is_linked:
        src = strength.links[0].from_socket
        nt.links.new(_mmath(nt, "MULTIPLY", src, waver), strength)
    else:
        nt.links.new(_mmath(nt, "MULTIPLY", strength.default_value, waver), strength)
    for i, n in enumerate(nt.nodes):
        n.location = ((i % 8) * 200.0 - 1400.0, -(i // 8) * 220.0)


# --- Cinematic Finish ------------------------------------------------------------------------------------------------

FINISH = "Blenda Finish"


def _finish_tree(group, scene):
    """The scene's compositor: the render through a bloom (Glare), its strength the group's Bloom."""
    ng = bpy.data.node_groups.get(FINISH)
    if ng is None:
        ng = bpy.data.node_groups.new(FINISH, "CompositorNodeTree")
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl = ng.nodes.new("CompositorNodeRLayers"); rl.name = "Render"
        go = ng.nodes.new("NodeGroupOutput")
        gl = ng.nodes.new("CompositorNodeGlare"); gl.name = "Bloom"
        gl.inputs["Type"].default_value = "Bloom"
        gl.inputs["Quality"].default_value = "High"
        gl.inputs["Threshold"].default_value = 0.8
        gl.inputs["Size"].default_value = 0.7
        ng.links.new(rl.outputs["Image"], gl.inputs["Image"]); ng.links.new(gl.outputs["Image"], go.inputs[0])
        rl.location, gl.location, go.location = (-400, 0), (0, 0), (300, 0)
    rl = ng.nodes.get("Render")
    if rl is not None:
        rl.scene = scene
    gl = ng.nodes.get("Bloom")
    if gl is not None:
        fc = gl.inputs["Strength"].driver_add("default_value")
        d = fc.driver; d.type = "SCRIPTED"; d.expression = "var / 50"
        while d.variables:
            d.variables.remove(d.variables[0])
        v = d.variables.new(); v.name = "var"; v.type = "SINGLE_PROP"
        v.targets[0].id = group; v.targets[0].data_path = "b4d_pg_cine_bloom"
    return ng


def finish(group, scene=None):
    """Set the shot to the group's Cinematic Finish (or take back what it set)."""
    scene = scene or bpy.context.scene
    on = group.b4d_pg_cine
    scene.render.use_motion_blur = on and group.b4d_pg_cine_blur
    if on and group.b4d_pg_cine_blur:
        scene.render.motion_blur_shutter = 0.5
    if on and group.b4d_pg_cine_bloom > 0.0:
        scene.compositing_node_group = _finish_tree(group, scene)
        try:
            scene.use_nodes = True
        except (AttributeError, TypeError):
            pass
    elif scene.compositing_node_group is not None and scene.compositing_node_group.name == FINISH:
        scene.compositing_node_group = None
    cam = scene.camera
    if cam is not None and cam.type == "CAMERA":
        dof = cam.data.dof
        focus = group.b4d_pg_cine_focus
        dof.use_dof = on and focus != "OFF"
        if dof.use_dof:
            target = group.b4d_pg_cine_focus_ob if focus == "OBJECT" else _first_emitter(group, scene)
            dof.focus_object = target
            # Out-of-Focus Blur 0..100 runs the lens from f/22 (nearly all sharp) to f/0.7 (very soft)
            dof.aperture_fstop = 22.0 - (22.0 - 0.7) * group.b4d_pg_cine_dof / 100.0


def _first_emitter(group, scene):
    from . import particles as P
    return next((o for k, o in P.stages_of(group, scene) if k in P.EMITTERS), group)


# --- the Render page -------------------------------------------------------------------------------------------------

def page(c, ob):
    """The Look menu, Cinematic Finish, the look's controls, and Advanced (the render settings themselves)."""
    from . import particles as P
    c.prop(ob, "b4d_pg_look", text="Look")
    lk = LOOKS.get(ob.b4d_pg_look)
    c.prop(ob, "b4d_pg_cine")
    if ob.b4d_pg_cine:
        sp = c.split(factor=0.06)                                     # its rows sit in under the checkbox
        sp.label(text="")
        f = sp.column()
        f.prop(ob, "b4d_pg_cine_blur")
        f.prop(ob, "b4d_pg_cine_bloom")
        f.prop(ob, "b4d_pg_cine_focus")
        if ob.b4d_pg_cine_focus == "OBJECT":
            f.prop(ob, "b4d_pg_cine_focus_ob", text="Object")
        if ob.b4d_pg_cine_focus != "OFF":
            f.prop(ob, "b4d_pg_cine_dof")
        if bpy.context.scene.camera is None and ob.b4d_pg_cine_focus != "OFF":
            P._wrapped(f, "Focus needs a camera in the scene")
    if lk is None:
        c.prop(ob, "b4d_pg_material")
        P.page_render_settings(c, ob)
        return
    c.separator()
    c.label(text=lk["name"])
    for label, prop in lk["controls"]:
        c.prop(ob, prop, text=label)
    if ob.b4d_pg_look == "PORTAL":
        op = c.operator("blenda4d.pt_portal_ring", text="Make the Portal", icon="MESH_CIRCLE"); op.group = ob.name
    P._wrapped(c, "Based on: " + lk["ref"], icon="BLANK1")
    mat = bpy.data.materials.get(material_name(ob))
    if mat is not None and edited(mat):
        P._wrapped(c, "You changed this look's material by hand: your changes are kept")
        op = c.operator("blenda4d.pt_look_reset", text="Reset Look", icon="LOOP_BACK"); op.group = ob.name
    open_ = ob.get("_b4d_pt_open_lookadv", False)
    r = c.row(); r.alignment = "LEFT"
    r.operator("blenda4d.pt_look_fold", text="Advanced", icon="DOWNARROW_HLT" if open_ else "RIGHTARROW",
               emboss=False).group = ob.name
    if open_:
        P.page_render_settings(c.column(), ob)


def make_portal(context, group, radius=1.0):
    """A portal for this group, standing up at the 3D cursor: a ring (a circle spline), a Spline Emitter flinging
    sparks off it along the ring, Gravity pulling them down, and a glowing window filling it; all under one null, so
    they move, turn and scale together. Returns the null."""
    import math
    from . import particles as P
    scene = context.scene
    at = scene.cursor.location.copy()
    top = bpy.data.objects.new("Sorcerer's Portal", None)
    top.empty_display_type, top.empty_display_size = "PLAIN_AXES", radius * 0.25
    top.location, top.rotation_euler = at, (math.radians(90.0), 0.0, 0.0)
    context.collection.objects.link(top)
    cu = bpy.data.curves.new("Portal Ring", "CURVE"); cu.dimensions = "3D"
    sp = cu.splines.new("NURBS"); n = 32
    sp.points.add(n - 1)
    for i, pt in enumerate(sp.points):
        a = 2.0 * math.pi * i / n
        pt.co = (radius * math.cos(a), radius * math.sin(a), 0.0, 1.0)
    sp.use_cyclic_u, sp.order_u = True, 3
    ring = bpy.data.objects.new("Portal Ring", cu); context.collection.objects.link(ring)
    me = bpy.data.meshes.new("Portal Window")
    verts = [(0.0, 0.0, 0.0)] + [(0.97 * radius * math.cos(2 * math.pi * i / 64), 0.97 * radius * math.sin(2 * math.pi * i / 64), 0.0)
                                 for i in range(64)]
    me.from_pydata(verts, [], [(0, 1 + i, 1 + (i + 1) % 64) for i in range(64)])
    window = bpy.data.objects.new("Portal Window", me); context.collection.objects.link(window)
    window.data.materials.append(_window_material(group))
    window.visible_shadow = False
    for ob in (ring, window):
        ob.parent = top
    em = P.create(context, P.SPLINE_EMITTER)
    em.name = "Portal Sparks"
    em.location, em.rotation_euler = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
    em.parent = top
    em.b4d_pe_group, em.b4d_pe_spline = group, ring
    em.b4d_pe_sdir, em.b4d_pe_rate, em.b4d_pe_per = "TANGENT", 2200.0, "SECOND"
    em.b4d_pe_speed, em.b4d_pe_speed_var, em.b4d_pe_spread = 380.0, 200.0, 0.35
    em.b4d_pe_life, em.b4d_pe_life_var, em.b4d_pe_pradius, em.b4d_pe_pradius_var = 22.0, 14.0, 0.7, 0.5
    if not any(k == "pt_gravity" for k, _o in P.stages_of(group, scene)):
        for o in context.view_layer.objects:
            o.select_set(False)
        group.select_set(True); context.view_layer.objects.active = group       # made under the group: pulls its sparks
        P.create(context, "pt_gravity")
    for o in context.view_layer.objects:
        o.select_set(False)
    top.select_set(True); context.view_layer.objects.active = top
    P.sync(scene)
    return top


WARM = ((1.0, 0.42, 0.08), (1.0, 0.55, 0.18), (0.1, 0.045, 0.012))       # rim, just inside it, the haze across the middle


def _window_material(group, colors=WARM, name="Portal Window"):
    """The window's light: brightest at its rim (the sparks' heat), see-through toward its middle; Window Glow
    sets how bright (0: no window)."""
    from .particles_nodes import _mdriven
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.surface_render_method = "BLENDED"
    mat.diffuse_color = (*colors[0], 1.0)                             # its colour in the viewport too
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    grad = nt.nodes.new("ShaderNodeTexGradient"); grad.gradient_type = "SPHERICAL"
    nt.links.new(tc.outputs["Object"], grad.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")                         # 0 at the rim, 1 in the middle
    els = ramp.color_ramp.elements
    els[0].color = (*colors[0], 1.0)                                  # hottest at the rim
    els[1].position, els[1].color = 0.45, (*colors[2], 1.0)           # a soft haze across the middle
    e = els.new(0.12); e.color = (*colors[1], 1.0)
    nt.links.new(grad.outputs["Fac"], ramp.inputs["Fac"])
    em = nt.nodes.new("ShaderNodeEmission")                           # light added on top: nothing behind it greys
    nt.links.new(_mdriven(nt, group, "b4d_pg_window", "var / 20"), em.inputs["Strength"])
    nt.links.new(ramp.outputs["Color"], em.inputs["Color"])
    clear = nt.nodes.new("ShaderNodeBsdfTransparent")
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(clear.outputs[0], add.inputs[0]); nt.links.new(em.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    for i, n in enumerate(nt.nodes):
        n.location = (i * 220.0 - 800.0, 0.0)
    return mat


class BLENDA4D_OT_pt_portal_ring(bpy.types.Operator):
    """Make a portal for this group at the 3D cursor: a ring flinging sparks, gravity, and a glowing window inside"""
    bl_idname = "blenda4d.pt_portal_ring"
    bl_label = "Make the Portal"
    bl_options = {"REGISTER", "UNDO"}
    group: bpy.props.StringProperty()

    def execute(self, context):
        ob = bpy.data.objects.get(self.group)
        if ob is None:
            return {"CANCELLED"}
        make_portal(context, ob)
        return {"FINISHED"}


class BLENDA4D_OT_pt_look_fold(bpy.types.Operator):
    """Show or hide the render settings the look is made of"""
    bl_idname = "blenda4d.pt_look_fold"
    bl_label = "Advanced"
    group: bpy.props.StringProperty()

    def execute(self, context):
        ob = bpy.data.objects.get(self.group)
        if ob is not None:
            ob["_b4d_pt_open_lookadv"] = not ob.get("_b4d_pt_open_lookadv", False)
        return {"FINISHED"}


class BLENDA4D_OT_pt_look_reset(bpy.types.Operator):
    """Build this look's material fresh, dropping your changes to it"""
    bl_idname = "blenda4d.pt_look_reset"
    bl_label = "Reset Look"
    bl_options = {"REGISTER", "UNDO"}
    group: bpy.props.StringProperty()

    def execute(self, context):
        ob = bpy.data.objects.get(self.group)
        if ob is not None:
            reset(ob)
        return {"FINISHED"}


def _look_changed(self, context):
    from . import particles as P
    if P.kind(self) != P.GROUP:
        return
    if self.b4d_pg_look == "CUSTOM":
        P._render_changed(self, context)
    else:
        apply(self)


def _finish_changed(self, context):
    from . import particles as P
    if P.kind(self) == P.GROUP:
        finish(self, context.scene)


def props():
    O, Pr = bpy.types.Object, bpy.props
    from . import particles as P
    O.b4d_pg_look = Pr.EnumProperty(name="Look", items=items(), default="CUSTOM", update=_look_changed,
                                    description="A finished way to render the particles, matched to film shots")
    O.b4d_pg_material = Pr.PointerProperty(type=bpy.types.Material, name="Material", update=P._render_changed,
                                           description="Your own material for the particles (empty: the one Render builds)")
    O.b4d_pg_cool = Pr.FloatProperty(name="Colour over Life", default=100.0, min=0.0, max=100.0, subtype="PERCENTAGE",
                                     description="How far each particle's colour runs along the look's colours as it "
                                                 "ages: 0 keeps the first colour all its life", update=P._live)
    O.b4d_pg_flicker = Pr.FloatProperty(name="Flicker", default=0.0, min=0.0, max=100.0, subtype="PERCENTAGE",
                                        description="How much each particle's light wavers", update=P._live)
    O.b4d_pg_window = Pr.FloatProperty(name="Window Glow", default=15.0, min=0.0, soft_max=100.0, subtype="PERCENTAGE",
                                       description="How bright the portal's window glows inside the ring (0: no window)",
                                       update=P._live)
    O.b4d_pg_cine = Pr.BoolProperty(name="Cinematic Finish", default=False, update=_finish_changed,
                                    description="Motion blur, a glow around bright particles and out-of-focus blur, "
                                                "set on the scene and its camera")
    O.b4d_pg_cine_blur = Pr.BoolProperty(name="Motion Blur", default=True, update=_finish_changed,
                                         description="Fast particles smear along their flight, as on film")
    O.b4d_pg_cine_bloom = Pr.FloatProperty(name="Bloom", default=50.0, min=0.0, max=100.0, subtype="PERCENTAGE",
                                           update=_finish_changed,
                                           description="A glow around bright particles (the compositor's Glare)")
    O.b4d_pg_cine_focus = Pr.EnumProperty(name="Focus", items=[
        ("EMITTER", "Emitter", "The camera focuses on the group's first emitter"),
        ("OBJECT", "Object", "The camera focuses on an object you pick"),
        ("OFF", "Off", "No out-of-focus blur")], default="EMITTER", update=_finish_changed)
    O.b4d_pg_cine_focus_ob = Pr.PointerProperty(type=bpy.types.Object, name="Focus Object", update=_finish_changed)
    O.b4d_pg_cine_dof = Pr.FloatProperty(name="Out-of-Focus Blur", default=40.0, min=0.0, max=100.0,
                                         subtype="PERCENTAGE", update=_finish_changed,
                                         description="How soft what is not in focus gets")


PROPS = ("b4d_pg_look", "b4d_pg_material", "b4d_pg_cool", "b4d_pg_flicker", "b4d_pg_window", "b4d_pg_cine", "b4d_pg_cine_blur",
         "b4d_pg_cine_bloom", "b4d_pg_cine_focus", "b4d_pg_cine_focus_ob", "b4d_pg_cine_dof")
classes = (BLENDA4D_OT_pt_look_fold, BLENDA4D_OT_pt_look_reset, BLENDA4D_OT_pt_portal_ring)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    props()


def unregister():
    global _previews
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
    for p in PROPS:
        if hasattr(bpy.types.Object, p):
            delattr(bpy.types.Object, p)
    if _previews is not None:
        from bpy.utils import previews
        previews.remove(_previews)
        _previews = None

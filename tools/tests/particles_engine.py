# Headless test of the particles module: the first emitter makes and links a Particle Group, stages run in Object
# Manager order, particles carry their data, forces and mappers change it, and the timings at 100k and 1M particles.
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/particles_engine.py
import os
import sys
import time

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from blenda4d import bars, kinds, managers, menus, particles  # noqa: E402

FAIL = []
OUT = os.environ.get("B4D_OUT", "/tmp")


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def setup():
    menus.register()
    bars.register()
    managers.register()
    bpy.utils.register_class(kinds.BLENDA4D_OT_add_kind)
    particles.register()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    sc = bpy.context.scene
    sc.render.fps = 30
    sc.frame_start, sc.frame_end = 0, 250


def make(kind):
    before = set(bpy.data.objects)
    bpy.ops.blenda4d.add_kind(kind=kind)
    return [o for o in bpy.data.objects if o not in before]


class Snap:
    """The group's particles copied out of the evaluated geometry (which is freed once read)."""
    def __init__(self, pc):
        self.n = len(pc.points) if pc is not None else 0
        self.data = {}
        if pc is not None:
            for a in pc.attributes:
                field = "vector" if a.data_type == "FLOAT_VECTOR" else "color" if a.data_type == "FLOAT_COLOR" else "value"
                try:
                    self.data[a.name] = [tuple(getattr(d, field)) if field != "value" or a.data_type in ("QUATERNION", "FLOAT4X4")
                                         else d.value for d in a.data]          # (copied: the geometry is freed)
                except AttributeError:
                    pass

    @property
    def points(self):
        return range(self.n)


def cloud(group):
    dg = bpy.context.evaluated_depsgraph_get()
    geo = group.evaluated_get(dg).evaluated_geometry()
    return Snap(geo.pointcloud)


def play_to(frame, start=0):
    """Step frame by frame from the start, as playback does (a simulation only advances one frame at a time)."""
    sc = bpy.context.scene
    times = []
    for f in range(start, frame + 1):
        t = time.perf_counter()
        sc.frame_set(f)
        bpy.context.evaluated_depsgraph_get()
        times.append(time.perf_counter() - t)
    return times


def attr(pc, name):
    return pc.data.get(name)


def test_basic():
    sc = bpy.context.scene
    new = make("pt_emitter")
    em = next(o for o in new if o.get("b4d_type") == "pt_emitter")
    grp = next((o for o in new if o.get("b4d_type") == "pt_group"), None)
    check(grp is not None, "the first emitter makes a Particle Group")
    check(em.b4d_pe_group == grp, "and is linked to it")
    new2 = make("pt_emitter")
    em2 = next(o for o in new2 if o.get("b4d_type") == "pt_emitter")
    check(not any(o.get("b4d_type") == "pt_group" for o in new2) and em2.b4d_pe_group == grp, "a second emitter joins the same group")
    bpy.data.objects.remove(em2)
    grp.b4d_pg_draw = "RADIUS"                          # (Dots sets a small viewport radius; this checks the data)
    em.b4d_pe_rate = 300.0
    em.b4d_pe_life = 20.0
    particles.sync(sc)
    play_to(10)
    pc = cloud(grp)
    n = pc.n
    check(90 <= n <= 110, f"Constant 300 per second at 30 fps: about 100 after 10 frames ({n})")
    for name in ("velocity", "Color", "radius", "age", "lifetime", "id"):
        check(name in pc.data, f"particles carry {name}")
    ids = attr(pc, "id")
    check(ids is not None and len(set(ids)) == len(ids), "every particle has its own id")
    vel = attr(pc, "velocity")
    check(vel and all(abs(v[1] - 1.0) < 1e-3 and abs(v[0]) < 1e-3 for v in vel), "they leave along the emitter's axis at 100 cm/s")
    rad = attr(pc, "radius")
    check(rad and all(abs(r - 0.01) < 1e-5 for r in rad), "radius 1 cm")
    play_to(40, 11)
    pc = cloud(grp)
    ages = attr(pc, "age")
    check(ages and max(ages) <= 20 / 30 + 1e-4, f"no particle outlives 20 frames (oldest {max(ages) * 30:.1f} frames)")
    return em, grp


def test_stages(em, grp):
    sc = bpy.context.scene
    em.b4d_pe_speed_var = 50.0
    grav = next(o for o in make("pt_gravity") if o.get("b4d_type") == "pt_gravity")
    particles.sync(sc)
    play_to(15)
    vel = attr(cloud(grp), "velocity")
    check(vel and min(v[2] for v in vel) < -1.0, "Gravity pulls them down")
    speeds = [v[1] for v in vel]
    check(min(speeds) >= 0.75 - 1e-3 and max(speeds) <= 1.25 + 1e-3 and max(speeds) - min(speeds) > 0.3,
          f"Speed 100 with Variance 50 spreads 75 to 125 cm/s ({min(speeds) * 100:.0f} to {max(speeds) * 100:.0f})")
    grav.hide_viewport = True
    particles.sync(sc)
    check(all(k != "pt_gravity" for k, _o in particles.stages_of(grp, sc)), "a hidden force is left out")
    grav.hide_viewport = False
    # scoping: a force under another group does not act on this one
    other = particles.make_group(bpy.context)
    managers.place([grav], other, scene=sc)
    particles.sync(sc)
    check(all(o != grav for _k, o in particles.stages_of(grp, sc)), "Gravity under another group leaves this one alone")
    check(any(o == grav for _k, o in particles.stages_of(other, sc)), "and acts on its own group")
    managers.place([grav], None, scene=sc)
    bpy.data.objects.remove(other)
    # Color Mapper: Age %, gradient from the left end at birth
    cm = next(o for o in make("pt_colormapper") if o.get("b4d_type") == "pt_colormapper")
    managers.place([cm], None, scene=sc)                  # last: below the emitter
    particles.sync(sc)
    play_to(25)
    pc = cloud(grp)
    cols, ages = attr(pc, "Color"), attr(pc, "age")
    young = [c for c, a in zip(cols, ages) if a < 0.05]
    old = [c for c, a in zip(cols, ages) if a > 0.5]
    check(young and old and young[0][0] > old[0][0] + 0.2, "Color Mapper colours by age (young yellow, old purple)")
    order = [k for k, _o in particles.stages_of(grp, sc)]
    check(order.index("pt_emitter") < order.index("pt_colormapper"), f"stages run in Object Manager order {order}")
    tb = next(o for o in make("pt_turbulence") if o.get("b4d_type") == "pt_turbulence")
    fr = next(o for o in make("pt_friction") if o.get("b4d_type") == "pt_friction")
    particles.sync(sc)
    play_to(20)
    check(len(cloud(grp).points) > 0, "Turbulence and Friction build and run")
    for o in (grav, cm, tb, fr):
        bpy.data.objects.remove(o)
    em.b4d_pe_speed_var = 0.0
    particles.sync(sc)


def timing(em, grp, alive, label):
    """Emit so that `alive` particles live at once (lifetime 50 frames), with Gravity and Turbulence on."""
    sc = bpy.context.scene
    grav = next(o for o in make("pt_gravity") if o.get("b4d_type") == "pt_gravity")
    tb = next(o for o in make("pt_turbulence") if o.get("b4d_type") == "pt_turbulence")
    em.b4d_pe_per = "FRAME"
    em.b4d_pe_rate = alive / 50.0
    em.b4d_pe_life = 50.0
    em.b4d_pe_shape = "SPHERE"
    particles.sync(sc)
    t = play_to(80)
    n = len(cloud(grp).points)
    steady = t[55:]
    ms = 1000 * sum(steady) / len(steady)
    print(f"TIMING {label}: {n:,} particles alive, {ms:.1f} ms per simulated frame (gravity + turbulence), "
          f"{1000 / ms:.0f} frames per second of simulation", flush=True)
    check(n >= alive * 0.95, f"{label}: about {alive:,} alive ({n:,})")
    for o in (grav, tb):
        bpy.data.objects.remove(o)
    return n, ms


def render(grp):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 8
    sc.render.resolution_x, sc.render.resolution_y = 320, 240
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    sc.collection.objects.link(cam)
    cam.location = (0, -4, 1.5)
    cam.rotation_euler = (1.25, 0, 0)
    sc.camera = cam
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.data.energy = 3.0
    sun.rotation_euler = (0.6, 0.3, 0.4)
    sc.collection.objects.link(sun)
    em = next(o for o in sc.objects if o.get("b4d_type") == "pt_emitter")
    em.b4d_pe_color_mode = "CONSTANT"
    em.b4d_pe_color = (1.0, 0.1, 0.1)
    particles.sync(sc)
    play_to(60)                                          # the simulation is cached as it plays; a render reads that cache
    path = os.path.join(OUT, "particles_cycles.png")
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(path)
    px = list(img.pixels)
    bg = px[0] + px[1] + px[2]                          # a corner: the background
    lit = sum(1 for i in range(0, len(px), 4) if abs(px[i] + px[i + 1] + px[i + 2] - bg) > 0.15)
    check(lit > 200, f"Cycles renders the particles as spheres ({lit} lit pixels, {path})")
    red = sum(1 for i in range(0, len(px), 4) if px[i] > 2 * px[i + 1] + 0.02)
    check(red > lit * 0.3, f"in their own colour: red Color gives red spheres ({red} red pixels)")


def test_mappers(em, grp):
    """Data Mapper: Radius grows with age, Opacity fades, Luminance lights; Color Mapper into Luminance."""
    sc = bpy.context.scene
    em.b4d_pe_life = 30.0
    em.b4d_pe_pradius = 2.0
    dm = next(o for o in make("pt_datamapper") if o.get("b4d_type") == "pt_datamapper")
    check(dm.b4d_pm_target == "RADIUS" and (dm.b4d_pm_lower, dm.b4d_pm_upper) == (100.0, 300.0), "Data Mapper starts on Radius 100% to 300%")
    particles.sync(sc)
    play_to(25)
    pc = cloud(grp)
    ages, rad = attr(pc, "age"), attr(pc, "radius")
    young = [r for r, a in zip(rad, ages) if a < 0.05]
    old = [r for r, a in zip(rad, ages) if a > 0.75]
    check(young and old and abs(young[0] - 0.02) < 0.002 and old[0] > 0.045,
          f"Radius grows with age (newborn {young[0] * 100:.1f} cm, old {old[0] * 100:.1f} cm)")
    dm.b4d_pm_target = "OPACITY"
    particles.sync(sc)
    play_to(25)
    pc = cloud(grp)
    tr, ages = attr(pc, "transparency"), attr(pc, "age")
    check(tr and max(t for t, a in zip(tr, ages) if a > 0.75) > 0.7 and min(tr) >= 0.0, "Opacity fades them out with age")
    dm.b4d_pm_target = "SPEED"
    particles.sync(sc)
    play_to(25)
    pc = cloud(grp)
    sp = [(v[0] ** 2 + v[1] ** 2 + v[2] ** 2) ** 0.5 for v in attr(pc, "velocity")]
    ages = attr(pc, "age")
    check(min(s for s, a in zip(sp, ages) if a > 0.75) < 0.3, "Speed slows them to a stop with age")
    bpy.data.objects.remove(dm)
    cm = next(o for o in make("pt_colormapper") if o.get("b4d_type") == "pt_colormapper")
    cm.b4d_pm_into_lum = True
    cm.b4d_pm_lum = 4.0
    particles.sync(sc)
    play_to(25)
    lum = attr(cloud(grp), "luminance")
    check(lum and 0.5 < max(lum) <= 4.0 + 1e-3, f"Color Mapper into Luminance lights them (up to {max(lum):.2f})")
    bpy.data.objects.remove(cm)
    em.b4d_pe_pradius = 1.0
    em.b4d_pe_life = 20.0
    particles.sync(sc)


def test_mesh_emitter(grp):
    """Mesh Emitter: made with a mesh selected it emits from it; Surface spots lie on the faces and leave along the
    normal; Points sit on the vertices; Volume spots are inside."""
    sc = bpy.context.scene
    bpy.ops.mesh.primitive_plane_add(size=2.0, location=(0, 0, 3.0))
    plane = bpy.context.object
    new = make("pt_meshemitter")
    me = next(o for o in new if o.get("b4d_type") == "pt_meshemitter")
    check(me.b4d_pe_object == plane and me.b4d_pe_group == grp, "Mesh Emitter made with a plane selected emits from it")
    others = [o for k, o in particles.stages_of(grp, sc) if k == "pt_emitter"]
    for o in others:
        o.hide_viewport = True
    me.b4d_pe_rate = 300.0
    me.b4d_pe_life = 0.0
    particles.sync(sc)
    play_to(1)
    pc = cloud(grp)
    pos, vel = attr(pc, "position"), attr(pc, "velocity")
    check(pc.n >= 8 and all(abs(p[2] - 3.0) < 0.05 and abs(p[0]) <= 1.01 and abs(p[1]) <= 1.01 for p in pos),
          f"Surface: born on the plane ({pc.n})")
    check(all(v[2] > 0.99 and abs(v[0]) < 1e-3 for v in vel), "and leave along its normal at 100 cm/s")
    check("_n" not in pc.data, "the leaving direction is not kept on the particles")
    play_to(30)
    n = cloud(grp).n
    check(280 <= n <= 320, f"Rate 300 per second: about 300 after a second ({n})")
    me.b4d_pe_source = "POINTS"
    particles.sync(sc)
    play_to(1)
    pos = attr(cloud(grp), "position")
    check(pos and all(abs(abs(p[0]) - 1) < 1e-3 and abs(abs(p[1]) - 1) < 1e-3 for p in pos), "Points: born on the vertices")
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 3.0))
    cube = bpy.context.object
    me.b4d_pe_object = cube
    me.b4d_pe_source = "VOLUME"
    particles.sync(sc)
    play_to(1)
    pc = cloud(grp)
    pos = attr(pc, "position")
    check(pc.n >= 5 and all(max(abs(p[0]), abs(p[1]), abs(p[2] - 3.0)) <= 0.51 for p in pos), f"Volume: born inside the cube ({pc.n})")
    for o in (me, plane, cube):
        bpy.data.objects.remove(o)
    for o in others:
        o.hide_viewport = False
    particles.sync(sc)


def _only(grp, keep):
    sc = bpy.context.scene
    hidden = [o for k, o in particles.stages_of(grp, sc) if k in particles.EMITTERS and o != keep]
    for o in hidden:
        o.hide_viewport = True
    return hidden


def test_mesh_restriction(grp):
    """Mesh Emitter Restriction (a Polygon Selection) and Vertex Map limit where particles are born."""
    import bmesh  # noqa: F401
    sc = bpy.context.scene
    me_data = bpy.data.meshes.new("two quads")
    v = [(-2, -0.5, 3), (-1, -0.5, 3), (-1, 0.5, 3), (-2, 0.5, 3), (1, -0.5, 3), (2, -0.5, 3), (2, 0.5, 3), (1, 0.5, 3)]
    me_data.from_pydata(v, [], [(0, 1, 2, 3), (4, 5, 6, 7)])
    a = me_data.attributes.new("left", "BOOLEAN", "FACE")
    a.data[0].value, a.data[1].value = True, False
    quads = bpy.data.objects.new("Quads", me_data)
    sc.collection.objects.link(quads)
    vg = quads.vertex_groups.new(name="rightmap")
    vg.add([4, 5, 6, 7], 1.0, "REPLACE")
    vg.add([0, 1, 2, 3], 0.0, "REPLACE")
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    quads.select_set(True)
    bpy.context.view_layer.objects.active = quads
    me = next(o for o in make("pt_meshemitter") if o.get("b4d_type") == "pt_meshemitter")
    hidden = _only(grp, me)
    me.b4d_pe_rate, me.b4d_pe_life = 300.0, 0.0
    check(particles._selections(me, bpy.context, "") == ["left"] and particles._maps(me, bpy.context, "") == ["rightmap"],
          "Restriction and Vertex Map offer the object's selections and vertex groups")
    me.b4d_pe_restrict = "left"
    particles.sync(sc)
    play_to(30)
    pc = cloud(grp)
    pos = attr(pc, "position")
    check(280 <= pc.n <= 320 and all(p[0] < -0.99 for p in pos), f"Restriction: all {pc.n} born on the selected face only")
    me.b4d_pe_restrict, me.b4d_pe_map = "", "rightmap"
    particles.sync(sc)
    play_to(30)
    pc = cloud(grp)
    pos = attr(pc, "position")
    check(280 <= pc.n <= 320 and all(p[0] > 0.99 for p in pos), f"Vertex Map: all {pc.n} born where the map is 1, the count kept")
    me.b4d_pe_source, me.b4d_pe_map, me.b4d_pe_restrict = "POINTS", "", "left"
    particles.sync(sc)
    play_to(5)
    pos = attr(cloud(grp), "position")
    check(pos and all(p[0] < -0.99 for p in pos), "Points with a Restriction: only the selected face's points")
    for o in (me, quads):
        bpy.data.objects.remove(o)
    for o in hidden:
        o.hide_viewport = False
    particles.sync(sc)


def test_spline_emitter(grp):
    """Spline Emitter: made with a spline selected it emits from it; Along spots lie on the spline, Outward leaves
    square to it, Along (direction) leaves along it, Thickness keeps them that far off, Interval gives fixed spots,
    Points sits on the spline's points."""
    import math
    sc = bpy.context.scene
    bpy.ops.curve.primitive_bezier_circle_add(radius=1.0, location=(0, 0, 3.0))
    circ = bpy.context.object
    se = next(o for o in make("pt_splineemitter") if o.get("b4d_type") == "pt_splineemitter")
    check(se.b4d_pe_spline == circ and se.b4d_pe_group == grp, "Spline Emitter made with a spline selected emits from it")
    hidden = _only(grp, se)
    se.b4d_pe_rate, se.b4d_pe_life, se.b4d_pe_spread = 300.0, 0.0, 0.0
    particles.sync(sc)

    def ring(p):
        return math.hypot(math.hypot(p[0], p[1]) - 1.0, p[2] - 3.0)

    def born():                 # where each particle was born: back along its velocity by its age
        pc = cloud(grp)
        pos, vel, age = attr(pc, "position"), attr(pc, "velocity"), attr(pc, "age")
        return [tuple(p[i] - v[i] * a for i in range(3)) for p, v, a in zip(pos, vel, age)], vel

    def along(p, v):            # the share of the velocity along the circle
        t = (-p[1], p[0], 0.0)
        n = math.hypot(t[0], t[1]) or 1.0
        return abs((v[0] * t[0] + v[1] * t[1]) / n) / (math.sqrt(sum(c * c for c in v)) or 1.0)
    play_to(30)
    pc = cloud(grp)
    pos, vel = attr(pc, "position"), attr(pc, "velocity")
    check(280 <= pc.n <= 320, f"Rate 300 per second: about 300 after a second ({pc.n})")
    pos, vel = born()
    check(all(ring(p) < 0.02 for p in pos), "Along: born on the spline")
    check(all(along(p, w) < 0.05 for p, w in zip(pos, vel)), "Outward: they leave square to the spline")
    angs = [math.atan2(p[1], p[0]) for p in pos]
    check(max(angs) - min(angs) > 5.5, "and all round it")
    se.b4d_pe_sdir = "TANGENT"
    se.b4d_pe_thick = 20.0
    particles.sync(sc)
    play_to(5)
    pos, vel = born()
    check(pos and all(along(p, w) > 0.95 for p, w in zip(pos, vel)), "Direction Along: they leave along the spline")
    check(all(abs(ring(p) - 0.2) < 0.02 for p in pos), "Thickness 20 cm: born 20 cm off the spline")
    se.b4d_pe_thick, se.b4d_pe_sdist, se.b4d_pe_sinterval = 0.0, "INTERVAL", 50.0
    particles.sync(sc)
    play_to(10)
    pos = born()[0]
    spots = {(round(p[0], 2), round(p[1], 2)) for p in pos}
    check(len(spots) <= 13 and all(ring(p) < 0.02 for p in pos), f"Interval 50 cm: {len(spots)} fixed spots on a 6.3 m circle")
    se.b4d_pe_ssource = "POINTS"
    particles.sync(sc)
    play_to(10)
    pos = born()[0]
    spots = {(round(p[0], 2), round(p[1], 2)) for p in pos}
    check(pos and len(spots) <= circ.data.resolution_u * 4 and all(ring(p) < 0.02 for p in pos),
          f"Points: born at its {len(spots)} points")
    for o in (se, circ):
        bpy.data.objects.remove(o)
    for o in hidden:
        o.hide_viewport = False
    particles.sync(sc)


def test_kill_spin(em, grp):
    """Kill removes particles everywhere, by a chance per second, or inside its ball or box; Spin turns their
    rotation a full turn every Time seconds, slowed by Friction, about a set axis, their travel or a random one."""
    import math
    from mathutils import Vector
    sc = bpy.context.scene
    saved = {k: getattr(em, k) for k in ("b4d_pe_shape", "b4d_pe_rate", "b4d_pe_per", "b4d_pe_life", "b4d_pe_speed", "b4d_pe_spread", "b4d_pe_direction")}
    hidden = [o for k, o in particles.stages_of(grp, sc) if o != em and not o.hide_viewport]
    for o in hidden:
        o.hide_viewport = True
    em.b4d_pe_shape, em.b4d_pe_rate, em.b4d_pe_per, em.b4d_pe_life = "POINT", 300.0, "SECOND", 0.0
    em.b4d_pe_speed, em.b4d_pe_spread, em.b4d_pe_direction = 100.0, 0.0, "AXIS"
    k = next(o for o in make("pt_kill") if o.get("b4d_type") == "pt_kill")
    check(particles.stages_of(grp, sc)[-1] == ("pt_kill", k), "Kill acts on the group, after the emitter")
    particles.sync(sc)
    play_to(20)
    check(cloud(grp).n == 0, "Kill Everywhere at 100%: none survive")
    k.b4d_pk_chance = 50.0
    play_to(60)
    n = cloud(grp).n
    check(250 <= n <= 400, f"Chance 50% a second: about 325 of 600 left after 2 seconds ({n})")
    eloc = em.matrix_world.translation.copy()
    axis = (em.matrix_world.to_3x3() @ Vector((0, 1, 0))).normalized()
    centre = eloc + axis * 1.0
    k.location = centre
    k.b4d_pk_chance, k.b4d_pk_area, k.b4d_pk_radius = 100.0, "SPHERE", 30.0
    particles.sync(sc)
    play_to(75)
    pos = [Vector(p) for p in attr(cloud(grp), "position") or []]
    check(pos and all((p - centre).length > 0.26 for p in pos), f"Sphere: none inside the ball ({len(pos)} outside it)")
    check(all((p - eloc).dot(axis) < 0.74 for p in pos), "and every one that flew into it died there")
    k.b4d_pk_area, k.b4d_pk_size = "BOX", (60.0, 60.0, 60.0)
    particles.sync(sc)
    play_to(75)
    pos = [Vector(p) for p in attr(cloud(grp), "position") or []]
    check(pos and all((p - eloc).dot(axis) < 0.74 for p in pos), f"Box: every one that flew into it died there ({len(pos)})")
    bpy.data.objects.remove(k)

    sp = next(o for o in make("pt_spin") if o.get("b4d_type") == "pt_spin")
    sp.b4d_ps_time, sp.b4d_ps_axis, sp.b4d_ps_vector = 1.0, "CUSTOM", (0.0, 0.0, 1.0)
    particles.sync(sc)
    play_to(12)
    pc = cloud(grp)
    rot, age = attr(pc, "rotation"), attr(pc, "age")

    def turned(q):
        return 2 * math.acos(max(-1.0, min(1.0, abs(q[0]))))
    ok = rot and all(abs(turned(q) - min((2 * math.pi * a) % (2 * math.pi), 2 * math.pi - (2 * math.pi * a) % (2 * math.pi))) < 0.02
                     for q, a in zip(rot, age))
    check(bool(ok), f"Spin Time 1 s: each particle has turned 360 degrees per second of its age ({len(rot or [])})")
    check(all(abs(q[1]) < 1e-4 and abs(q[3]) < 1e-4 for q in rot), "about the shown Z axis (Blender Y)")
    sp.b4d_ps_friction = 50.0
    play_to(12)
    pc = cloud(grp)
    rot, age = attr(pc, "rotation"), attr(pc, "age")
    oldest = max(range(len(age)), key=lambda i: age[i])
    dt = 1 / 30
    want = sum(2 * math.pi * 0.5 ** (i * dt) * dt for i in range(round(age[oldest] / dt)))
    check(abs(turned(rot[oldest]) - want) < 0.05, f"Friction 50%: slower as they age ({turned(rot[oldest]):.2f} rad, expected {want:.2f})")
    sp.b4d_ps_friction, sp.b4d_ps_axis = 0.0, "TRAVEL"
    particles.sync(sc)
    play_to(6)
    pc = cloud(grp)
    rot, vel = attr(pc, "rotation"), attr(pc, "velocity")
    al = [abs(Vector(q[1:]).normalized().dot(Vector(v).normalized())) for q, v in zip(rot, vel) if Vector(q[1:]).length > 1e-4]
    check(al and min(al) > 0.99, "Travel: about the way they are going")
    sp.b4d_ps_axis = "RANDOM"
    particles.sync(sc)
    play_to(6)
    rot = attr(cloud(grp), "rotation")
    axes = {tuple(round(c, 2) for c in Vector(q[1:]).normalized()) for q in rot if Vector(q[1:]).length > 1e-4}
    check(len(axes) > len(rot) * 0.8, f"Random: each about an axis of its own ({len(axes)} axes)")
    bpy.data.objects.remove(sp)
    for key, v in saved.items():
        setattr(em, key, v)
    for o in hidden:
        o.hide_viewport = False
    particles.sync(sc)


def test_forces(em, grp):
    """Wind brings particles to its speed by Response; Rotation swirls them round its axis; Attractor pulls them in
    under its Speed Limit; Field Force pushes only where its fields reach (a field made with it selected joins its
    list, through the real create path)."""
    import math
    from mathutils import Vector
    from blenda4d import moclone, moclone_fx_ui  # noqa: F401
    try:
        moclone.register()                                  # (with the field lists)
    except Exception as ex:          # (already registered)
        print("note: fields register:", ex)
    sc = bpy.context.scene
    saved = {k: getattr(em, k) for k in ("b4d_pe_shape", "b4d_pe_rate", "b4d_pe_per", "b4d_pe_life", "b4d_pe_speed", "b4d_pe_spread", "b4d_pe_direction")}
    hidden = [o for k, o in particles.stages_of(grp, sc) if o != em and not o.hide_viewport]
    for o in hidden:
        o.hide_viewport = True
    em.b4d_pe_shape, em.b4d_pe_rate, em.b4d_pe_per, em.b4d_pe_life, em.b4d_pe_speed = "POINT", 300.0, "SECOND", 0.0, 0.0
    eloc = em.matrix_world.translation.copy()

    def snap():
        pc = cloud(grp)
        return [Vector(p) for p in attr(pc, "position")], [Vector(v) for v in attr(pc, "velocity")], attr(pc, "age")

    def one(k):
        for o in bpy.context.view_layer.objects:
            o.select_set(False)
        o = next(o for o in make(k) if o.get("b4d_type") == k)
        o.location = eloc
        return o
    w = one("pt_wind")
    particles.sync(sc)
    play_to(60)
    pos, vel, age = snap()
    i = max(range(len(age)), key=lambda j: age[j])
    want = 2.0 * (1 - 0.5 ** age[i])
    check(abs(vel[i].y - want) < 0.05 * want and abs(vel[i].x) + abs(vel[i].z) < 1e-3,
          f"Wind 200 cm/s, Response 50%: after {age[i]:.2f} s a particle goes {vel[i].y * 100:.0f} cm/s along its Z (expected {want * 100:.0f})")
    bpy.data.objects.remove(w)

    r = one("pt_rotation")
    r.location = eloc + Vector((1.0, 0, 0))
    particles.sync(sc)
    play_to(10)
    pos, vel, age = snap()
    c = r.location
    al = [v.normalized().dot(Vector((0, 0, 1)).cross(p - c).normalized()) for p, v in zip(pos, vel) if v.length > 1e-6]
    check(al and min(al) > 0.99, "Rotation: they swirl round its Y axis, counter-clockwise from above")
    bpy.data.objects.remove(r)

    a = one("pt_attractor")
    a.location = eloc + Vector((0, 0, 1.0))
    a.b4d_pf_limit = 20.0
    particles.sync(sc)
    play_to(45)
    pos, vel, age = snap()
    check(max(v.length for v in vel) <= 0.2001, f"Attractor Speed Limit 20 cm/s: none faster ({max(v.length for v in vel) * 100:.1f})")
    check(all(v.dot(a.location - p) > 0 for p, v in zip(pos, vel) if v.length > 1e-6), "and they head for its centre")
    bpy.data.objects.remove(a)

    ff = one("pt_fieldforce")
    ff.select_set(True)
    bpy.context.view_layer.objects.active = ff
    particles.sync(sc)
    play_to(15)
    pos, vel, age = snap()
    check(all(v.y > 0.01 for v, g in zip(vel, age) if g > 0.1), "Field Force with no fields: pushes everywhere along its Z")
    sph = next(o for o in make("fd_sphere") if o.get("b4d_type") == "fd_sphere")
    check([f.obj for f in ff.b4d_field_list] == [sph], "a Spherical Field made with the Field Force selected joins its Fields list")
    sph.location = eloc + Vector((10, 10, 10))
    bpy.context.view_layer.update()
    play_to(15)
    pos, vel, age = snap()
    check(all(v.length < 1e-6 for v in vel), "the list rebuilt the force on its own: with the field far away, nothing moves")
    sph.location = eloc
    sph.b4d_fd_radius = 1000.0
    play_to(15)
    pos, vel, age = snap()
    check(all(v.y > 0.01 for v, g in zip(vel, age) if g > 0.1), "moved over the particles, the field lets it push them")
    for o in (ff, sph):
        bpy.data.objects.remove(o)
    for key, v in saved.items():
        setattr(em, key, v)
    for o in hidden:
        o.hide_viewport = False
    particles.sync(sc)


def test_conditions(em, grp):
    """A force made with a Condition selected goes under it and acts only on the particles it passes: Time Condition
    by age or by frame, Invert, Field Condition by its fields; a Condition turned off turns off what is under it."""
    from mathutils import Vector
    from blenda4d import moclone
    try:
        moclone.register()                                  # (fields and the effector lists; the Tracer test uses it too)
    except Exception:
        pass
    sc = bpy.context.scene
    saved = {k: getattr(em, k) for k in ("b4d_pe_shape", "b4d_pe_rate", "b4d_pe_per", "b4d_pe_life", "b4d_pe_speed", "b4d_pe_spread", "b4d_pe_direction")}
    hidden = [o for k, o in particles.stages_of(grp, sc) if o != em and not o.hide_viewport]
    for o in hidden:
        o.hide_viewport = True
    em.b4d_pe_shape, em.b4d_pe_rate, em.b4d_pe_per, em.b4d_pe_life, em.b4d_pe_speed = "POINT", 300.0, "SECOND", 0.0, 0.0
    em.b4d_pe_spread, em.b4d_pe_direction = 0.0, "AXIS"

    def pick(o):
        for x in bpy.context.view_layer.objects:
            x.select_set(False)
        o.select_set(True)
        bpy.context.view_layer.objects.active = o

    def snap():
        pc = cloud(grp)
        return [Vector(p) for p in attr(pc, "position")], [Vector(v) for v in attr(pc, "velocity")], attr(pc, "age")
    for x in bpy.context.view_layer.objects:
        x.select_set(False)
    tc = next(o for o in make("pt_timecondition") if o.get("b4d_type") == "pt_timecondition")
    tc.b4d_pt_from, tc.b4d_pt_to = 0, 15
    pick(tc)
    gv = next(o for o in make("pt_gravity") if o.get("b4d_type") == "pt_gravity")
    check(gv.parent == tc, "Gravity made with the Time Condition selected goes under it")
    check(("pt_timecondition", tc) not in particles.stages_of(grp, sc) and ("pt_gravity", gv) in particles.stages_of(grp, sc),
          "the Condition is not a stage itself; what is under it is")
    play_to(60)
    pos, vel, age = snap()
    old = [v.length for v, a in zip(vel, age) if a > 25 / 30]
    check(old and 9.81 * 15 / 30 < min(old) and max(old) < 9.81 * 17 / 30,
          f"Age 0 to 15: gravity pulls each particle only in its first 16 frames ({min(old):.2f} to {max(old):.2f} m/s)")
    tc.b4d_pt_invert = True
    play_to(60)
    pos, vel, age = snap()
    check(all(v.length < 1e-6 for v, a in zip(vel, age) if a < 15 / 30), "Invert: the young ones are left alone instead")
    check(any(v.length > 0.1 for v in vel), "and the older ones fall")
    tc.b4d_pt_invert, tc.b4d_pt_mode, tc.b4d_pt_from, tc.b4d_pt_to = False, "FRAME", 30, 1000
    particles.sync(sc)
    play_to(25)
    check(all(v.length < 1e-6 for v in snap()[1]), "Frame 30 to 1000: nothing falls before frame 30")
    play_to(40)
    check(any(v.length > 0.1 for v in snap()[1]), "and they fall after it")
    tc.hide_viewport = True
    check(("pt_gravity", gv) not in particles.stages_of(grp, sc), "a Condition turned off turns off what is under it")
    for o in (gv, tc):
        bpy.data.objects.remove(o)

    em.b4d_pe_speed = 100.0
    eloc = em.matrix_world.translation.copy()
    axis = (em.matrix_world.to_3x3() @ Vector((0, 1, 0))).normalized()
    for x in bpy.context.view_layer.objects:
        x.select_set(False)
    fc = next(o for o in make("pt_fieldcondition") if o.get("b4d_type") == "pt_fieldcondition")
    pick(fc)
    sph = next(o for o in make("fd_sphere") if o.get("b4d_type") == "fd_sphere")
    check([f.obj for f in fc.b4d_field_list] == [sph], "a Spherical Field made with the Field Condition selected joins its Fields list")
    centre = eloc + axis * 1.0
    sph.location, sph.b4d_fd_radius = centre, 30.0
    pick(fc)
    kl = next(o for o in make("pt_kill") if o.get("b4d_type") == "pt_kill")
    check(kl.parent == fc, "Kill made with the Field Condition selected goes under it")
    play_to(75)
    pos = snap()[0]
    check(pos and all((p - centre).length > 0.13 for p in pos) and all((p - eloc).dot(axis) < 1.0 for p in pos),
          f"Field Condition, Threshold 50%: Kill removes them only in the middle of the field ({len(pos)} left before it)")
    sph.location = eloc + Vector((10, 10, 10))
    play_to(75)
    pos = snap()[0]
    check(max((p - eloc).dot(axis) for p in pos) > 1.5, "with the field moved away they fly on through")
    for o in (kl, sph, fc):
        bpy.data.objects.remove(o)
    for key, v in saved.items():
        setattr(em, key, v)
    for o in hidden:
        o.hide_viewport = False
    particles.sync(sc)


def test_tracer(em, grp):
    """Tracer with the Particle Group in Trace Link: Trace Paths draws one spline per living particle, following it
    from its birth; a particle that dies takes its trail with it; Limit From End keeps the last Amount frames;
    Connect All Objects runs one spline through them all; the emitter in Trace Link traces its group."""
    from mathutils import Vector
    from blenda4d import generators, moclone
    try:
        moclone.register()
    except Exception:
        pass
    sc = bpy.context.scene
    saved = {k: getattr(em, k) for k in ("b4d_pe_shape", "b4d_pe_rate", "b4d_pe_per", "b4d_pe_life", "b4d_pe_speed", "b4d_pe_spread", "b4d_pe_direction")}
    hidden = [o for k, o in particles.stages_of(grp, sc) if o != em and not o.hide_viewport]
    for o in hidden:
        o.hide_viewport = True
    em.b4d_pe_shape, em.b4d_pe_rate, em.b4d_pe_per, em.b4d_pe_life, em.b4d_pe_speed = "POINT", 30.0, "SECOND", 20.0, 100.0
    em.b4d_pe_spread, em.b4d_pe_direction = 0.0, "AXIS"
    particles.sync(sc)
    for x in bpy.context.view_layer.objects:
        x.select_set(False)
    grp.select_set(True)
    bpy.context.view_layer.objects.active = grp
    tr = next(o for o in make("tracer") if o.get("b4d_type") == "tracer")
    check([e.obj for e in tr.b4d_trace_list] == [grp], "a Tracer made with the Particle Group selected traces it")

    def set_(name, v):
        owner, a = generators.slot(tr, name)
        prop = owner.bl_rna.properties[a]
        if prop.type == "ENUM":                                 # a menu: its v-th choice
            v = prop.enum_items[v].identifier
        setattr(owner, a, v)
        tr.update_tag()                                         # (a field in the Attribute Manager does this itself)

    def trails():
        dg = bpy.context.evaluated_depsgraph_get()
        geo = tr.evaluated_get(dg).evaluated_geometry()        # (kept while read: its curves are freed with it)
        cv = geo.curves
        if cv is None:
            return []
        pos = [Vector(p.position) for p in cv.points]
        return [pos[c.first_point_index:c.first_point_index + c.points_length] for c in cv.curves]
    play_to(15)
    t = trails()
    pc = cloud(grp)
    alive = [Vector(p) for p in attr(pc, "position")]
    ends = sorted(round(c[-1].y + c[-1].x + c[-1].z, 4) for c in t)
    check(len(t) == pc.n and pc.n > 3, f"Trace Paths: one spline per living particle ({len(t)} for {pc.n})")
    check(ends == sorted(round(p.y + p.x + p.z, 4) for p in alive), "each ends where its particle is now")
    eloc = em.matrix_world.translation
    check(all((c[0] - eloc).length < 0.05 for c in t), "and starts where it was born")
    play_to(45)
    t = trails()
    n = cloud(grp).n
    check(len(t) == n and all(len(c) <= 21 for c in t),
          f"a particle that dies (life 20 frames) takes its trail with it ({len(t)} splines for {n} alive, longest {max(len(c) for c in t)} points)")
    set_("Limit", 2); set_("Amount", 5)
    play_to(45)
    t = trails()
    check(t and all(len(c) <= 6 for c in t), f"Limit From End, Amount 5: only the last frames ({max(len(c) for c in t)} points at most)")
    set_("Limit", 0); set_("Tracing Mode", 1)
    play_to(45)
    t = trails()
    check(len(t) == 1 and len(t[0]) == cloud(grp).n, f"Connect All Objects: one spline through every particle ({len(t[0]) if t else 0} points)")
    set_("Tracing Mode", 0)
    tr.b4d_trace_list[0].obj = em
    generators.rebuild(tr)
    play_to(15)
    check(len(trails()) == cloud(grp).n, "with the emitter in Trace Link instead, it traces the emitter's particles")
    bpy.data.objects.remove(tr)
    for key, v in saved.items():
        setattr(em, key, v)
    for o in hidden:
        o.hide_viewport = False
    particles.sync(sc)


def test_cloner(em, grp):
    """A Cloner in Object mode with the Particle Group as its Object: one clone on each particle, where it is now;
    Align turns each with its flight (Align off: unturned); a particle's radius sizes its clone (a radius of Particle
    Size shows the clone at its own size); Velocity Variation stretches it along its flight by its speed; each clone
    wears its particle's colour; and a particle keeps the same child from birth to death (Iterate by its id)."""
    from mathutils import Vector, Matrix
    from blenda4d import generators, moclone
    try:
        moclone.register()
    except Exception:
        pass
    sc = bpy.context.scene
    keys = ("b4d_pe_shape", "b4d_pe_rate", "b4d_pe_per", "b4d_pe_life", "b4d_pe_speed", "b4d_pe_spread", "b4d_pe_direction",
            "b4d_pe_pradius", "b4d_pe_color_mode")
    saved = {k: getattr(em, k) for k in keys}
    hidden = [o for k, o in particles.stages_of(grp, sc) if o != em and not o.hide_viewport]
    for o in hidden:
        o.hide_viewport = True
    em.b4d_pe_shape, em.b4d_pe_rate, em.b4d_pe_per, em.b4d_pe_life, em.b4d_pe_speed = "SPHERE", 60.0, "SECOND", 0.0, 100.0
    em.b4d_pe_spread, em.b4d_pe_direction, em.b4d_pe_pradius, em.b4d_pe_color_mode = 30.0, "AXIS", 2.0, "RANDOM"
    particles.sync(sc)
    for x in bpy.context.view_layer.objects:
        x.select_set(False)
    cl = next(o for o in make("cloner") if o.get("b4d_type") == "cloner")
    bpy.ops.mesh.primitive_cube_add(size=0.1)
    a = bpy.context.object
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.05)
    b = bpy.context.object
    for k in (a, b):
        k.parent = cl
    a["b4d_om_order"], b["b4d_om_order"] = 0, 1
    generators.sync(sc)

    def set_(name, v):
        owner, at = generators.slot(cl, name)
        prop = owner.bl_rna.properties[at]
        if prop.type == "ENUM":
            v = prop.enum_items[v].identifier
        setattr(owner, at, v)
        cl.update_tag()
    set_("Mode", 0); set_("Object", grp)
    play_to(20)
    dg = bpy.context.evaluated_depsgraph_get()
    geo = cl.evaluated_get(dg).evaluated_geometry()
    n, verts = cloud(grp).n, len(geo.mesh.vertices) if geo.mesh else 0
    check(geo.instances_pointcloud() is None and n > 5 and verts == (n + 1) // 2 * len(a.data.vertices) + n // 2 * len(b.data.vertices),
          f"in the viewport the clones draw as one merged mesh ({verts} vertices for {n} clones)")
    del geo
    real = next(nd for nd in generators.gen_mod(cl).node_group.nodes if nd.bl_idname == "GeometryNodeRealizeInstances")
    real.mute = True                               # (renders keep the clones as instances: read them that way)

    def clones():
        dg = bpy.context.evaluated_depsgraph_get()
        geo = cl.evaluated_get(dg).evaluated_geometry()            # (kept while read)
        ip = geo.instances_pointcloud()
        if ip is None:
            return []
        n = len(ip.points)
        mats = [Matrix([d.value[i * 4:(i + 1) * 4] for i in range(4)]) if False else None for d in ()]
        tr = ip.attributes.get("instance_transform")
        out = []
        for i in range(n):
            m = Matrix(tr.data[i].value) if tr is not None else Matrix.Translation(ip.points[i].co)
            col = ip.attributes.get("b4d_color")
            ref = ip.attributes.get(".reference_index")
            idx = ip.attributes.get("b4d_index")
            out.append({"m": m.copy(), "col": tuple(col.data[i].color) if col else None,
                        "ref": ref.data[i].value if ref else 0, "idx": idx.data[i].value if idx else None})
        return out
    play_to(20)
    c, pc = clones(), cloud(grp)
    pos = sorted(tuple(round(v, 3) for v in p) for p in attr(pc, "position"))
    here = sorted(tuple(round(v, 3) for v in x["m"].translation) for x in c)
    check(len(c) == pc.n and pc.n > 5, f"one clone on each particle ({len(c)} for {pc.n})")
    check(here == pos, "each where its particle is now")
    byid = {attr(pc, "id")[i]: i for i in range(pc.n)}
    ok_al = ok_sz = ok_col = ok_it = True
    for x in c:
        i = byid.get(x["idx"])
        if i is None:
            ok_it = False
            continue
        v = Vector(attr(pc, "velocity")[i])
        loc, rot, scl = x["m"].decompose()
        z = rot @ Vector((0, 0, 1))
        ok_al &= v.length < 1e-6 or z.dot(v.normalized()) > 0.999
        ok_sz &= all(abs(s - 2.0) < 1e-3 for s in scl)
        ok_col &= all(abs(p - q) < 1e-4 for p, q in zip(x["col"][:3], attr(pc, "Color")[i][:3]))
        ok_it &= x["ref"] == x["idx"] % 2
    check(ok_al, "Align (on): each clone's Z points along its particle's flight")
    check(ok_sz, "a particle radius of 2 cm with Particle Size 1 cm: clones at 200%")
    check(ok_col, "each clone wears its particle's colour")
    check(ok_it, "Iterate goes by the particle's id: a particle keeps the same child")
    set_("Particle Size", 2.0); set_("Velocity Variation", 100.0)
    play_to(20)
    c, pc = clones(), cloud(grp)
    scl = [x["m"].decompose()[2] for x in c]
    check(all(abs(s.x - 1) < 1e-3 and abs(s.y - 1) < 1e-3 and abs(s.z - 2) < 1e-3 for s in scl),
          f"Particle Size 2 cm: own size; Velocity Variation 100% at 1 m/s: twice as long along its flight")
    set_("Align Clone", False)
    play_to(20)
    c = clones()
    check(c and all(x["m"].decompose()[1].angle < 1e-4 and abs(x["m"].decompose()[2].z - 1) < 1e-3 for x in c),
          "Align off: clones unturned, and not stretched")
    bpy.data.objects.remove(cl); bpy.data.objects.remove(a); bpy.data.objects.remove(b)
    for key, v in saved.items():
        setattr(em, key, v)
    for o in hidden:
        o.hide_viewport = False
    particles.sync(sc)


def test_simple(em, grp):
    """The simple setup. A Basic Emitter put under an object emits from it: from its Surface, Points, Polygon Centers
    or Edges, out along the normal; Surface Density follows the brightness of the object's material texture or a
    picked image (none where black). Objects put under an emitter are what its particles show: one each, in turn,
    as instances sized by the particle's radius and turned along its flight (merged into one mesh in the viewport);
    those particles draw no dot. Moved back out, the objects show again and the particles are dots again."""
    from mathutils import Vector, Matrix
    from mathutils.geometry import intersect_point_line
    sc = bpy.context.scene
    hidden = [o for k, o in particles.stages_of(grp, sc) if not o.hide_viewport]
    for o in hidden:
        o.hide_viewport = True
    for x in bpy.context.view_layer.objects:
        x.select_set(False)
    bpy.context.view_layer.objects.active = None
    e2 = next(o for o in make("pt_emitter") if o.get("b4d_type") == "pt_emitter")
    check(e2.b4d_pe_group == grp, "a new emitter joins the group")
    bpy.ops.mesh.primitive_plane_add(size=2.0, location=(0, 0, 1))
    plane = bpy.context.object
    plane.rotation_euler = (0.3, 0.0, 0.0)
    e2.parent = plane
    e2.b4d_pe_rate, e2.b4d_pe_per, e2.b4d_pe_life, e2.b4d_pe_speed, e2.b4d_pe_spread = 600.0, "SECOND", 0.0, 0.0, 0.0
    e2.b4d_pe_osource, e2.b4d_pe_density = "SURFACE", "EVEN"
    particles.sync(sc)
    check(particles.host(e2) == plane, "an emitter under a polygon object emits from it")
    bpy.context.view_layer.update()
    mw = plane.matrix_world.copy()
    verts = [mw @ v.co for v in plane.data.vertices]
    centres = [mw @ f.center for f in plane.data.polygons]
    edges = [(verts[e.vertices[0]], verts[e.vertices[1]]) for e in plane.data.edges]
    normal = (mw.to_3x3() @ Vector((0, 0, 1))).normalized()

    def pts():
        play_to(10)
        pc = cloud(grp)
        return pc, [Vector(p) for p in attr(pc, "position")]
    pc, ps = pts()
    loc = [mw.inverted() @ p for p in ps]
    check(pc.n > 100 and all(abs(q.z) < 1e-4 and abs(q.x) <= 1.0001 and abs(q.y) <= 1.0001 for q in loc),
          f"Surface: on the object's face ({pc.n} particles, the object turned and moved)")
    check(min(q.x for q in loc) < -0.5 and max(q.x for q in loc) > 0.5, "Density Even: over the whole face")
    e2.b4d_pe_osource = "POINTS"; particles.sync(sc)
    pc, ps = pts()
    check(pc.n > 100 and all(min((p - v).length for v in verts) < 1e-4 for p in ps), "Points: at its points")
    e2.b4d_pe_osource = "POLYCENTER"; particles.sync(sc)
    pc, ps = pts()
    check(pc.n > 100 and all(min((p - c).length for c in centres) < 1e-4 for p in ps), "Polygon Center: at the middle of its faces")
    e2.b4d_pe_osource = "EDGES"; particles.sync(sc)
    pc, ps = pts()

    def on_edge(p):
        for a, b2 in edges:
            q, t = intersect_point_line(p, a, b2)
            if -1e-4 <= t <= 1 + 1e-4 and (q - p).length < 1e-4:
                return True
        return False
    check(pc.n > 100 and all(on_edge(p) for p in ps), "Edges: along its edges")
    check(len({round(p.x, 2) for p in ps}) > 20, "anywhere along them, not only at the points")
    e2.b4d_pe_osource, e2.b4d_pe_speed = "SURFACE", 100.0
    particles.sync(sc)
    pc, ps = pts()
    vel = [Vector(v) for v in attr(pc, "velocity")]
    check(all(v.normalized().dot(normal) > 0.999 for v in vel), "Direction Normal: out along the object's normal")
    # Density from a texture: left half white, right half black (the plane's UVs run with its X)
    img = bpy.data.images.new("half", 32, 32)
    img.pixels[:] = [c for y in range(32) for x in range(32) for c in ((1.0, 1.0, 1.0, 1.0) if x < 16 else (0.0, 0.0, 0.0, 1.0))]
    e2.b4d_pe_speed = 0.0
    e2.b4d_pe_density, e2.b4d_pe_image = "TEXTURE", img
    particles.sync(sc)
    pc, ps = pts()
    loc = [mw.inverted() @ p for p in ps]
    check(pc.n > 100 and all(q.x < 0.1 for q in loc), f"Density Texture: only where the image is bright ({pc.n} particles, max x {max(q.x for q in loc):.3f})")
    check(abs(pc.n - (600 * 10 / 30 + 1)) <= 2, f"and as many as the rate asks for ({pc.n})")
    mat = bpy.data.materials.new("half"); mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    tx = mat.node_tree.nodes.new("ShaderNodeTexImage"); tx.image = img
    mat.node_tree.links.new(tx.outputs["Color"], bsdf.inputs["Base Color"])
    plane.data.materials.append(mat)
    e2.b4d_pe_density = "MATERIAL"; particles.sync(sc)
    pc, ps = pts()
    check(pc.n > 100 and all((mw.inverted() @ p).x < 0.1 for p in ps), "Density Material: the object's own material texture does the same")
    # objects under an emitter: its particles show them
    e2.b4d_pe_speed, e2.b4d_pe_pradius = 100.0, 3.0
    bpy.ops.mesh.primitive_cube_add(size=0.04); cube = bpy.context.object
    bpy.ops.mesh.primitive_cone_add(radius1=0.02, depth=0.06); cone = bpy.context.object
    for i, k in enumerate((cube, cone)):
        k.parent = e2; k["b4d_om_order"] = i
    particles.sync(sc)
    check(particles.carried(e2) == [cube, cone], "objects under the emitter: its particles show them")
    check(cube.display_type == "WIRE" and cube.hide_render, "and the objects themselves go to wireframe and out of renders")
    play_to(10)
    dg = bpy.context.evaluated_depsgraph_get()
    geo = grp.evaluated_get(dg).evaluated_geometry()
    pc = Snap(geo.pointcloud)
    nverts = len(geo.mesh.vertices) if geo.mesh else 0
    del geo
    n_cube = sum(1 for i in attr(pc, "id") if i % 2 == 0)
    check(nverts == n_cube * len(cube.data.vertices) + (pc.n - n_cube) * len(cone.data.vertices),
          f"in the viewport: one merged mesh of a cube or cone per particle, in turn by id ({nverts} vertices, {pc.n} particles)")
    check(all(r == 0 for r in attr(pc, "radius")), "those particles draw no dot")
    check(all(abs(r - 0.03) < 1e-6 for r in attr(pc, "b4d_radius")), "and keep their own radius for what reads the group")
    tree = grp.modifiers[particles.MOD].node_group
    real = [nd for nd in tree.nodes if nd.bl_idname == "GeometryNodeRealizeInstances"]
    for nd in real:
        nd.mute = True                             # (renders keep them as instances: read them that way)
    play_to(10)
    geo = grp.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()
    ip = geo.instances_pointcloud()
    tr = ip.attributes.get("instance_transform")
    mats = [Matrix(tr.data[i].value) for i in range(len(ip.points))]
    del geo, ip
    pc = cloud(grp)
    parts = [(Vector(p), Vector(v)) for p, v in zip(attr(pc, "position"), attr(pc, "velocity"))]

    def nearest(m):
        return min(parts, key=lambda pv: (pv[0] - m.translation).length)
    ok_pos = all((nearest(m)[0] - m.translation).length < 1e-5 for m in mats)
    ok_rot = all((m.to_3x3().normalized() @ Vector((0, 0, 1))).dot(nearest(m)[1].normalized()) > 0.999 for m in mats)
    ok_size = all(abs(s - 1.0) < 1e-4 for m in mats for s in m.to_scale())
    check(len(mats) == pc.n and ok_pos, f"renders: one instance on each particle ({len(mats)} for {pc.n})")
    check(ok_rot, "turned along its flight")
    check(ok_size, "at its own size at the emitter's Radius")
    cube.parent = None; cone.parent = None
    particles.sync(sc)
    check(cube.display_type != "WIRE" and not cube.hide_render, "moved out, the objects show again")
    play_to(10)
    check(all(r > 0 for r in attr(cloud(grp), "radius")), "and the particles are dots again")
    for o in (cube, cone, e2, plane):
        bpy.data.objects.remove(o)
    for o in hidden:
        o.hide_viewport = False
    particles.sync(sc)


def test_marks(em, grp):
    """Ticks and Arrows on the group: in the viewport every particle draws as a small curve shape in its colour (Ticks:
    three crossing lines Draw Size across; Arrows: a line along its flight as long as it is fast, with a four-barbed
    head), and the particles stay in the group at no size, keeping their true radius for what reads them."""
    sc = bpy.context.scene
    keys = ("b4d_pe_shape", "b4d_pe_rate", "b4d_pe_per", "b4d_pe_life", "b4d_pe_speed", "b4d_pe_spread", "b4d_pe_direction",
            "b4d_pe_pradius", "b4d_pe_color_mode")
    saved = {k: getattr(em, k) for k in keys}
    hidden = [o for k, o in particles.stages_of(grp, sc) if o != em and not o.hide_viewport]
    for o in hidden:
        o.hide_viewport = True
    em.b4d_pe_shape, em.b4d_pe_rate, em.b4d_pe_per, em.b4d_pe_life, em.b4d_pe_speed = "SPHERE", 60.0, "SECOND", 0.0, 100.0
    em.b4d_pe_spread, em.b4d_pe_direction, em.b4d_pe_pradius, em.b4d_pe_color_mode = 30.0, "AXIS", 2.0, "RANDOM"

    def read():
        geo = grp.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()
        pc = geo.pointcloud
        pts = [(tuple(p.co), p.radius) for p in pc.points] if pc is not None else []
        br = [d.value for d in pc.attributes["b4d_radius"].data] if pc is not None and "b4d_radius" in pc.attributes else []
        vel = [tuple(d.vector) for d in pc.attributes["velocity"].data] if pc is not None else []
        cols = [tuple(d.color) for d in pc.attributes["Color"].data] if pc is not None else []
        ends, lc = particles.mark_lines(grp)
        lines = [(Vector(ends[i]), Vector(ends[i + 1])) for i in range(0, len(ends), 2)]
        return pts, br, vel, cols, lines, lc

    from mathutils import Vector
    for mode, per in (("TICKS", 3), ("ARROWS", 5)):
        grp.b4d_pg_draw = mode
        grp.b4d_pg_dot = 0.5
        particles.sync(sc)
        play_to(20)
        pts, br, vel, cols, lines, lc = read()
        n = len(pts)
        check(n > 10 and len(lines) == per * n, f"{mode}: {per} lines for each of {n} particles ({len(lines)})")
        check(all(r == 0.0 for _c, r in pts), f"{mode}: the particles themselves draw no dot in the viewport")
        check(br and all(abs(r - 0.02) < 1e-4 for r in br), f"{mode}: each keeps its true radius for what reads the group")
        check(all(max(abs(lc[i * per * 2][k] - cols[i][k]) for k in range(3)) < 1e-5 for i in range(n)),
              f"{mode}: each particle's lines are in its own colour")
        lens = [(z - a).length for a, z in lines]
        if mode == "TICKS":
            check(all(abs(x - 0.005) < 1e-5 for x in lens), f"Ticks: every line is Draw Size (0.5 cm) across ({min(lens):.4f}-{max(lens):.4f})")
            check(all(((lines[i * 3][0] + lines[i * 3][1]) / 2 - Vector(pts[i][0])).length < 1e-5 for i in range(n)),
                  "Ticks: each star is centred on its particle")
            grp.b4d_pg_dot = 4.0
            pts, br, vel, cols, lines, lc = read()
            lens = [(z - a).length for a, z in lines]
            check(all(abs(x - 0.04) < 1e-4 for x in lens), f"Ticks: Draw Size 4 cm makes them 4 cm across ({max(lens):.4f})")
        else:
            good = 0
            for i in range(n):
                a, z = lines[i * 5]
                v = Vector(vel[i]); d = z - a
                if (a - Vector(pts[i][0])).length < 1e-5 and abs(d.length - v.length * 0.04) < 1e-4 and \
                        (v.length < 1e-6 or d.normalized().dot(v.normalized()) > 0.999):
                    good += 1
            check(good == n, f"Arrows: each starts at its particle and runs along its flight, one frame's length at its speed ({good}/{n})")
            check(all((lines[i * 5 + k][0] - lines[i * 5][1]).length < 1e-6 for i in range(n) for k in range(1, 5)),
                  "Arrows: four barbs meet at each tip")
        t = time.perf_counter(); particles.mark_lines(grp); ms = (time.perf_counter() - t) * 1000
        print(f"     {mode} lines for {n} particles in {ms:.1f} ms", flush=True)
    em.b4d_pe_rate = 100000 / 20.0 * 30
    for mode in ("TICKS", "ARROWS"):
        grp.b4d_pg_draw = mode
        particles.sync(sc)
        play_to(20)
        t = time.perf_counter(); e, _c = particles.mark_lines(grp); ms = (time.perf_counter() - t) * 1000
        print(f"     {mode} lines for {len(e) // (6 if mode == 'TICKS' else 10):,} particles in {ms:.1f} ms", flush=True)
    grp.b4d_pg_draw, grp.b4d_pg_dot = "DOTS", 0.5
    for k, v in saved.items():
        setattr(em, k, v)
    for o in hidden:
        o.hide_viewport = False
    particles.sync(sc)


def test_sim_settings(em, grp):
    """Project page, Simulation: Gravity pulls every particle down; Substeps work each frame out in smaller steps
    (emitters still make one frame's worth per frame, Kill's odds per second stay the same, Push still builds);
    Bake saves the simulation next to the scene, a fresh Blender opening the file reads it at any frame, and the
    group keeps playing its cache until it is cleared."""
    import subprocess
    from mathutils import Vector
    sc = bpy.context.scene
    saved = {k: getattr(em, k) for k in ("b4d_pe_shape", "b4d_pe_rate", "b4d_pe_per", "b4d_pe_life", "b4d_pe_speed", "b4d_pe_spread", "b4d_pe_direction", "b4d_pe_mode")}
    hidden = [o for k, o in particles.stages_of(grp, sc) if o != em and not o.hide_viewport]
    for o in hidden:
        o.hide_viewport = True
    em.b4d_pe_shape, em.b4d_pe_rate, em.b4d_pe_per, em.b4d_pe_life, em.b4d_pe_speed = "POINT", 300.0, "SECOND", 0.0, 0.0
    em.b4d_pe_spread, em.b4d_pe_direction = 0.0, "AXIS"
    particles.sync(sc)
    eloc = em.matrix_world.translation.copy()

    def oldest():
        pc = cloud(grp)
        age, pos, vel = attr(pc, "age"), attr(pc, "position"), attr(pc, "velocity")
        i = max(range(pc.n), key=lambda j: age[j])
        return age[i], Vector(pos[i]), Vector(vel[i]), pc
    play_to(30)
    a, p, v, pc = oldest()
    check(v.length < 1e-6, "no Gravity object: nothing falls")
    import inspect
    check("b4d_sim_gravity" not in inspect.getsource(particles.page_project),
          "the project page has no Gravity row: only Gravity objects make things fall")
    for x in bpy.context.view_layer.objects:
        x.select_set(False)
    fall = next(o for o in make("pt_gravity") if o.get("b4d_type") == "pt_gravity")
    fall.b4d_pf_accel = 981.0
    particles.sync(sc)
    play_to(30)
    a, p, v, pc = oldest()
    check(abs(v.z + 9.81 * a) < 0.05, f"a Gravity object at 981: falling at 9.81 m/s each second (after {a:.2f} s: {v.z:.2f} m/s)")
    drop1 = eloc.z - p.z
    n1 = pc.n
    sc.b4d_sim_substeps = 4
    play_to(30)
    a4, p4, v4, pc4 = oldest()
    exact = 0.5 * 9.81 * a4 * a4
    check(pc4.n == n1, f"Substeps 4: the emitter still makes one frame's worth per frame ({pc4.n} = {n1})")
    check(abs((eloc.z - p4.z) - exact) < abs(drop1 - exact),
          f"and the fall comes closer to the exact one ({eloc.z - p4.z:.3f} m against {drop1:.3f} m; exact {exact:.3f} m)")
    ids = attr(pc4, "id")
    check(len(set(ids)) == len(ids), "every particle still has its own id")
    mod = grp.modifiers[particles.MOD]
    check(all(lk.is_valid for lk in mod.node_group.links), "the substep loop's links are all valid")
    bpy.data.objects.remove(fall)
    particles.sync(sc)
    # Kill, 50% per second: about half are left after one second, with or without substeps
    em.b4d_pe_mode, em.b4d_pe_count, em.b4d_pe_start = "SHOT", 4000, 1
    for x in bpy.context.view_layer.objects:
        x.select_set(False)
    kl = next(o for o in make("pt_kill") if o.get("b4d_type") == "pt_kill")
    kl.b4d_pk_chance = 50.0
    left = {}
    for n in (1, 4):
        sc.b4d_sim_substeps = n
        particles.sync(sc)
        play_to(31)
        left[n] = cloud(grp).n / 4000
    check(all(0.44 < x < 0.56 for x in left.values()),
          f"Kill 50% per second: half left after a second with 1 or 4 substeps ({left[1]:.0%}, {left[4]:.0%})")
    bpy.data.objects.remove(kl)
    em.b4d_pe_mode = "CONSTANT"
    sc.b4d_sim_substeps = 1
    particles.sync(sc)
    # Bake: written next to the saved scene; a new Blender reads any frame straight away
    play_to(0)
    path = os.path.join(OUT, "particles_bake_test.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=False)
    with bpy.context.temp_override(selected_objects=[grp], active_object=grp):
        bpy.ops.blenda4d.pt_bake(group=grp.name)
    folder = os.path.join(OUT, "particles_bake_test_cache")
    files = [f for _r, _d, fs in os.walk(folder) for f in fs]
    check(grp.get("b4d_baked") and len(files) > 10, f"Bake writes the frames to disk next to the scene ({len(files)} files)")
    play_to(40)
    baked = cloud(grp).n
    em.b4d_pe_rate = 30.0
    particles.sync(sc)
    play_to(40)
    check(cloud(grp).n == baked, f"baked, it plays the cache: a changed Rate shows nothing yet ({baked})")
    bpy.ops.wm.save_mainfile()
    probe = os.path.join(OUT, "bake_probe.py")
    open(probe, "w").write("import bpy\nsc = bpy.context.scene\nsc.frame_set(40)\n"
                           "g = bpy.data.objects['" + grp.name + "']\n"
                           "geo = g.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()\n"
                           "pc = geo.pointcloud\n"
                           "print('PROBE', len(pc.points) if pc else 0, flush=True)\n")
    r = subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", path, "--python", probe],
                       capture_output=True, text=True, timeout=300)
    got = next((int(l.split()[1]) for l in r.stdout.splitlines() if l.startswith("PROBE")), -1)
    if got < 0:
        print("  probe said:", r.returncode, r.stdout[-600:], r.stderr[-600:], flush=True)
    check(got == baked, f"a fresh Blender opening the file reads frame 40 from the bake at once, as a render does ({got} of {baked})")
    with bpy.context.temp_override(selected_objects=[grp], active_object=grp):
        bpy.ops.blenda4d.pt_bake(group=grp.name, clear=True)
    play_to(40)
    check(not grp.get("b4d_baked") and cloud(grp).n < baked, f"Clear Cache: it works it out live again, with the change ({cloud(grp).n})")
    for key, v in saved.items():
        setattr(em, key, v)
    for o in hidden:
        o.hide_viewport = False
    particles.sync(sc)


def test_tag_collide(em, grp):
    """A Collider tag alone (no Collide in the group), as in C4D: particles bounce off the plane, as much as the tag's
    Bounciness says, slowed along it by its Friction; set from the tag, no rebuild needed."""
    sc = bpy.context.scene
    bpy.ops.mesh.primitive_plane_add(size=20.0, location=(0, 0, -1.0))
    floor = bpy.context.object
    bpy.ops.rigidbody.object_add(type="PASSIVE")
    em.rotation_euler = (-1.5708, 0.0, 0.0)              # fire straight down
    em.b4d_pe_speed = 300.0
    em.b4d_pe_life = 0.0
    particles.sync(sc)
    check(not any(o.get("b4d_type") == "pt_collide" for o in bpy.data.objects), "no Collide in the scene")
    for bounce in (0.9, 0.0):
        floor.rigid_body.restitution = bounce
        play_to(40)
        pc = cloud(grp)
        zs = [p[2] for p in attr(pc, "position")]
        up = max(v[2] for v in attr(pc, "velocity"))
        check(min(zs) > -1.0 - 1e-3, f"Bounciness {bounce}: no particle passes through the tagged plane (lowest {min(zs):.3f})")
        if bounce:
            check(up > 1.0, f"Bounciness {bounce}: they spring back up ({up:.2f} m/s)")
        else:
            check(up < 0.5, f"Bounciness 0: they stay on it ({up:.2f} m/s)")
    floor.rigid_body.restitution = 0.5
    bpy.ops.rigidbody.object_remove()
    particles.sync(sc)
    play_to(40)
    zs = [p[2] for p in attr(cloud(grp), "position")]
    check(min(zs) < -1.5, "with the tag taken off they fall through again")
    bpy.data.objects.remove(floor)
    em.rotation_euler = (0.0, 0.0, 0.0)
    em.b4d_pe_speed = 100.0
    em.b4d_pe_life = 20.0
    particles.sync(sc)


def test_collide(em, grp):
    """Collide: particles fired at a floor with a Collider Body tag stop at it and bounce; Kill removes them."""
    sc = bpy.context.scene
    bpy.ops.mesh.primitive_plane_add(size=20.0, location=(0, 0, -1.0))
    floor = bpy.context.object
    bpy.ops.rigidbody.object_add(type="PASSIVE")
    em.rotation_euler = (-1.5708, 0.0, 0.0)              # fire straight down
    em.b4d_pe_speed = 300.0
    em.b4d_pe_life = 0.0
    col = next(o for o in make("pt_collide") if o.get("b4d_type") == "pt_collide")
    particles.sync(sc)
    play_to(40)
    pc = cloud(grp)
    zs = [p[2] for p in attr(pc, "position")]
    check(min(zs) > -1.0 - 1e-3, f"no particle passes through the floor (lowest {min(zs):.3f})")
    check(any(v[2] > 0.1 for v in attr(pc, "velocity")), "and some bounce back up")
    col.b4d_pc_mode = "KILL"
    particles.sync(sc)
    play_to(40)
    zs = [p[2] for p in attr(cloud(grp), "position")]
    check(zs and min(zs) > -1.0 and max(zs) <= 0.0, f"Kill: they die at the floor ({len(zs)} still falling)")
    floor.hide_viewport = True
    particles.sync(sc)
    play_to(40)
    zs = [p[2] for p in attr(cloud(grp), "position")]
    check(min(zs) < -1.5, "a hidden collider is not hit")
    for o in (col, floor):
        bpy.data.objects.remove(o)
    em.rotation_euler = (0.0, 0.0, 0.0)
    em.b4d_pe_speed = 100.0
    em.b4d_pe_life = 20.0
    particles.sync(sc)


def test_push(em, grp):
    """Push Objects: a stream of particles shoves a Rigid Body box along a floor; without it the box stays put."""
    sc = bpy.context.scene
    bpy.ops.mesh.primitive_plane_add(size=20.0, location=(0, 0, 0))
    floor = bpy.context.object
    bpy.ops.rigidbody.object_add(type="PASSIVE")
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.5))
    box = bpy.context.object
    bpy.ops.rigidbody.object_add(type="ACTIVE")
    box.rigid_body.mass = 1.0
    sc.rigidbody_world.point_cache.frame_start = 0
    em.location = (-2.0, 0.0, 0.5)
    em.rotation_euler = (0.0, 0.0, -1.5708)              # fire along +X, at the box
    em.b4d_pe_shape = "RECTANGLE"
    em.b4d_pe_size = (30.0, 30.0, 30.0)
    em.b4d_pe_rate = 600.0
    em.b4d_pe_speed = 600.0
    em.b4d_pe_life = 0.0
    col = next(o for o in make("pt_collide") if o.get("b4d_type") == "pt_collide")
    col.b4d_pc_mass = 50.0
    moved = {}
    for push in (False, True):
        col.b4d_pc_push = push
        particles.sync(sc)
        play_to(60)
        moved[push] = box.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.translation.x
    check(abs(moved[False]) < 0.01, f"without Push Objects the box stays put ({moved[False]:.3f} m)")
    check(moved[True] > 0.2, f"with it, the particles shove the box along (+{moved[True]:.2f} m in 2 seconds)")
    fields = [o for o in sc.objects if o.get("b4d_push_body") == box.name]
    check(len(fields) == 1 and fields[0].get("b4d_internal") and fields[0].hide_get(), "through one hidden field of its own")
    for o in (col, floor, box, *fields):
        bpy.data.objects.remove(o)
    em.location = (0.0, 0.0, 0.0)
    em.rotation_euler = (0.0, 0.0, 0.0)
    em.b4d_pe_speed = 100.0
    em.b4d_pe_life = 20.0
    em.b4d_pe_rate = 300.0
    particles.sync(sc)


def volume(grp):
    """Render as Volume: the group's geometry becomes a cloud with density, color and mask grids (shown in the viewport
    here, since a headless run evaluates as the viewport does)."""
    sc = bpy.context.scene
    grp.b4d_pg_render = "VOLUME"
    grp.b4d_pg_vol_view = True
    particles.sync(sc)
    play_to(30)
    geo = grp.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()
    vol = geo.volume
    names = sorted(g.name for g in vol.grids) if vol is not None else []
    check(all(n in names for n in ("density", "color", "mask")), f"Volume makes a cloud with its own grids ({names})")
    grp.b4d_pg_vol_view = False
    particles.sync(sc)
    play_to(2)
    geo = grp.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()
    check(geo.volume is None, "and leaves the viewport to the particles unless Show in Viewport is on")
    grp.b4d_pg_render = "SOLID"
    particles.sync(sc)


def main():
    setup()
    em, grp = test_basic()
    test_stages(em, grp)
    test_mappers(em, grp)
    test_mesh_emitter(grp)
    test_mesh_restriction(grp)
    test_spline_emitter(grp)
    test_kill_spin(em, grp)
    test_forces(em, grp)
    test_conditions(em, grp)
    test_tracer(em, grp)
    test_cloner(em, grp)
    test_simple(em, grp)
    test_marks(em, grp)
    test_sim_settings(em, grp)
    test_tag_collide(em, grp)
    test_collide(em, grp)
    test_push(em, grp)
    timing(em, grp, 100_000, "100k")
    timing(em, grp, 1_000_000, "1M")
    volume(grp)
    render(grp)
    print("PARTICLES ENGINE", "PASSED" if not FAIL else f"FAILED {len(FAIL)}: {FAIL}", flush=True)


try:
    main()
except Exception:
    import traceback
    traceback.print_exc()
    print("PARTICLES ENGINE CRASHED", flush=True)
sys.stdout.flush()
os._exit(0)

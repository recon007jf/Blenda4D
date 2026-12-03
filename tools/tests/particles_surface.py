# Headless test of Surface Flow: particles flow along any surface, wherever they come from. Particles falling from a
# plain emitter onto a tilted board are caught and run down it (as rain on a windscreen), staying on it; on a sphere
# they stay on the curved surface all the way round; particles born on a mesh surface and thrown off it stay on it
# instead and spread along it at Flow Speed; particles that never come near are left alone.
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/particles_surface.py
import math
import os
import sys

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from blenda4d import bars, kinds, managers, menus, particles  # noqa: E402

FAIL = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def make(k):
    before = set(bpy.data.objects)
    bpy.ops.blenda4d.add_kind(kind=k)
    return next(o for o in bpy.data.objects if o not in before and o.get("b4d_type") == k)


def select(ob):
    for o in bpy.data.objects:
        o.select_set(False)
    if ob is not None:
        bpy.context.view_layer.objects.active = ob
        ob.select_set(True)


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    select(None)


def cloud(grp, frame):
    sc = bpy.context.scene
    for f in range(1, frame + 1):
        sc.frame_set(f)
    ev = grp.evaluated_get(bpy.context.evaluated_depsgraph_get())
    geo = ev.evaluated_geometry()
    pc = geo.pointcloud
    m = ev.matrix_world
    return ([m @ Vector(p.vector) for p in pc.attributes["position"].data],
            [m.to_3x3() @ Vector(p.vector) for p in pc.attributes["velocity"].data])


def rain_on_board():
    clear()
    bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 0), rotation=(math.radians(30), 0, 0))
    board = bpy.context.active_object
    select(None)
    grp = make("pt_group")
    select(None)
    em = make("pt_emitter")
    em.b4d_pe_group = grp
    em.location = (0, 0, 3)
    em.rotation_euler = (-math.pi / 2, 0, 0)          # shooting down
    em.b4d_pe_shape = "RECTANGLE"
    em.b4d_pe_size = (200.0, 200.0, 100.0)
    em.b4d_pe_mode, em.b4d_pe_count, em.b4d_pe_start = "SHOT", 60, 1     # one shower of drops
    em.b4d_pe_speed, em.b4d_pe_life = 100.0, 1000.0
    select(grp)
    g = make("pt_gravity")
    g.b4d_pf_accel = 981.0
    select(board)
    sf = make("pt_surfaceflow")
    check(sf.b4d_sf_object == board, "Surface Flow made with a model selected flows along it")
    check(sf.b4d_pf_response == 100.0, "and starts with full Grip")
    if sf.parent != grp:
        from blenda4d import managers as mg
        mg.place([sf], grp, scene=bpy.context.scene)
    particles.sync(bpy.context.scene)
    check("pt_surfaceflow" in [k for k, _o in particles.stages_of(grp, bpy.context.scene)], "it acts on the group")
    pos, vel = cloud(grp, 72)
    n = Vector((0, -math.sin(math.radians(30)), math.cos(math.radians(30))))
    pos, vel = cloud(grp, 21)
    on = [(p, v) for p, v in zip(pos, vel) if abs(p.dot(n)) < 0.05]
    dripped = [(p, v) for p, v in zip(pos, vel) if abs(p.dot(n)) >= 0.05]
    print(f"     {len(pos)} drops: {len(on)} on the board, {len(dripped)} off it", flush=True)
    check(len(on) > 0.9 * len(pos), "falling drops are caught by the board and stay on it")
    down = Vector((0, -math.cos(math.radians(30)), -math.sin(math.radians(30))))
    moving = [v for _p, v in on if v.length > 0.1]
    check(moving and all(abs(v.normalized().dot(n)) < 0.05 for v in moving), "they move only along it, never off it")
    check(moving and sum(v.normalized().dot(down) for v in moving) / len(moving) > 0.95, "and run straight downhill, as rain down glass")
    fast = sum(v.length for v in moving) / max(len(moving), 1)
    check(fast > 1.0, f"pulled by Gravity along the slope ({fast:.1f} m/s)")
    pos, vel = cloud(grp, 72)
    on = [(p, v) for p, v in zip(pos, vel) if abs(p.dot(n)) < 0.05]
    dripped = [(p, v) for p, v in zip(pos, vel) if abs(p.dot(n)) >= 0.05]
    print(f"     later: {len(on)} on the board, {len(dripped)} dripped off", flush=True)
    check(dripped and all(p.y < -2.5 and p.z < -1.4 and v.z < -1.0 for p, v in dripped),
          "those that reach its lower edge drip off and fall")
    # Surface Tension: water on a surface creeps. Rivulets on a sloped window run a few tens of cm/s
    sf.b4d_sf_cling = 50.0
    particles.sync(bpy.context.scene)
    pos, vel = cloud(grp, 60)
    on = [v for p, v in zip(pos, vel) if abs(p.dot(n)) < 0.05]
    crawl = sum(v.length for v in on) / max(len(on), 1)
    check(len(on) > 0.9 * len(pos) and 0.1 < crawl < 0.5,
          f"with Surface Tension 50% they creep down it instead ({crawl:.2f} m/s), and are still on it after 2.5 s ({len(on)} of {len(pos)})")
    sf.b4d_sf_cling = 0.0
    # off the board's lower edge they fall free again? they are held on the rim; drops that never come near are free
    em.location = (10, 0, 3)
    particles.sync(bpy.context.scene)
    pos, vel = cloud(grp, 36)
    check(all(abs(v.x) < 1e-3 and v.z < -1.0 for v in vel), "drops that never reach it fall on, untouched")


def sphere_and_born_on_it():
    clear()
    bpy.ops.mesh.primitive_uv_sphere_add(radius=2, segments=64, ring_count=32, location=(0, 0, 0))
    ball = bpy.context.active_object
    select(ball)
    grp = make("pt_group")
    select(ball)
    em = make("pt_meshemitter")
    em.b4d_pe_group = grp
    check(em.b4d_pe_object == ball, "a Mesh Emitter on the ball")
    em.b4d_pe_mode, em.b4d_pe_count, em.b4d_pe_start = "SHOT", 300, 1
    em.b4d_pe_speed, em.b4d_pe_life = 300.0, 1000.0  # thrown straight off the surface
    select(ball)
    sf = make("pt_surfaceflow")
    from blenda4d import managers as mg
    mg.place([sf], grp, scene=bpy.context.scene)
    sf.b4d_sf_speed = 150.0
    particles.sync(bpy.context.scene)
    pos0, _v = cloud(grp, 2)
    pos, vel = cloud(grp, 96)
    d = [abs(p.length - 2.0) for p in pos]
    check(max(d) < 0.05, f"born on a curved surface and thrown off it, they stay on it instead (furthest {max(d) * 100:.1f} cm off)")
    rad = [abs(v.normalized().dot(p.normalized())) for p, v in zip(pos, vel) if v.length]
    sp = sum(v.length for v in vel) / len(vel)
    check(max(rad) < 0.1, "moving only along the surface, round its curve")
    check(abs(sp - 1.5) < 0.3, f"at Flow Speed ({sp:.2f} m/s, Flow Speed 1.5)")
    moved = sum((a - b).length for a, b in zip(pos, pos0)) / len(pos)
    check(moved > 1.0, f"spreading out over it ({moved:.1f} m on average)")
    sf.b4d_sf_object = None
    particles.sync(bpy.context.scene)
    pos, vel = cloud(grp, 24)
    check(max(abs(p.length - 2.0) for p in pos) > 1.0, "with no Surface picked, it does nothing (they fly off)")
    import inspect
    check("prop(" in inspect.getsource(particles.page_surfaceflow), "Surface Flow has its own page")


def box_corners():
    """Rain on a tilted box (a letter's top face and its sides): at a sharp edge, drops drip off or, with a large Drip
    Angle, run round it and down the side."""
    def run(drip, frame=120):
        clear()
        bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 0), rotation=(math.radians(20), 0, 0))
        box = bpy.context.active_object
        select(None)
        grp = make("pt_group")
        select(None)
        em = make("pt_emitter")
        em.b4d_pe_group = grp
        em.location = (0, 0, 3)
        em.rotation_euler = (-math.pi / 2, 0, 0)
        em.b4d_pe_shape = "RECTANGLE"
        em.b4d_pe_size = (120.0, 120.0, 100.0)
        em.b4d_pe_mode, em.b4d_pe_count, em.b4d_pe_start = "SHOT", 60, 1
        em.b4d_pe_speed, em.b4d_pe_life = 100.0, 1000.0
        select(grp)
        make("pt_gravity").b4d_pf_accel = 981.0
        select(box)
        sf = make("pt_surfaceflow")
        from blenda4d import managers as mg
        mg.place([sf], grp, scene=bpy.context.scene)
        sf.b4d_sf_drip = math.radians(drip)
        sf.b4d_sf_cling = 5.0
        particles.sync(bpy.context.scene)
        pos, vel = cloud(grp, frame)
        inv = box.matrix_world.inverted()
        loc = [inv @ p for p in pos]
        top = [p for p in loc if abs(p.z - 1.0) < 0.05 and abs(p.x) < 1.01 and abs(p.y) < 1.01]
        sides = [p for p in loc if abs(p.z) < 0.98 and (abs(abs(p.y) - 1.0) < 0.05 or abs(abs(p.x) - 1.0) < 0.05)]
        clear_of = [p for p in loc if max(abs(p.x), abs(p.y), abs(p.z)) > 1.1]
        print(f"     Drip Angle {drip}: {len(top)} on top, {len(sides)} on the sides, {len(clear_of)} dripped clear "
              f"of {len(pos)}", flush=True)
        return top, sides, clear_of, pos
    top, sides, clear_of, pos = run(60)
    check(len(clear_of) > 0.5 * len(pos) and len(sides) <= 3,
          "at a sharp edge (90 degrees, Drip Angle 60) drops drip off instead of running down the side")
    top, sides, clear_of, pos = run(150, 36)
    check(len(sides) > 0.3 * len(pos) and len(clear_of) < 0.1 * len(pos), "with Drip Angle 150 they run round the edge and down the side")
    top, sides, clear_of, pos = run(150, 120)
    check(len(clear_of) > 0.5 * len(pos), "and drip off once they reach the underside")


def splash():
    """Rain on a block (a 3D letter): each raindrop that hits bursts into droplets from where it hit, which fly up in
    gentle arcs, land back on the block and flow along it; they never splash again."""
    clear()
    bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 0), rotation=(math.radians(10), 0, 0))
    block = bpy.context.active_object
    bpy.ops.rigidbody.object_add(type="PASSIVE")
    select(None)
    grp = make("pt_group")
    select(None)
    em = make("pt_emitter")
    em.b4d_pe_group = grp
    em.location = (0, 0, 2.5)
    em.rotation_euler = (-math.pi / 2, 0, 0)
    em.b4d_pe_shape = "RECTANGLE"
    em.b4d_pe_size = (100.0, 100.0, 100.0)
    em.b4d_pe_mode, em.b4d_pe_count, em.b4d_pe_start = "SHOT", 20, 1
    em.b4d_pe_speed, em.b4d_pe_life, em.b4d_pe_pradius = 600.0, 1000.0, 0.2     # 4 mm drops near their falling speed
    select(grp)
    make("pt_gravity").b4d_pf_accel = 981.0
    select(grp)
    col = make("pt_collide")
    col.b4d_pc_mode, col.b4d_pc_spawned = "KILL", "PASS"
    select(grp)
    sp = make("pt_spawn")
    sp.b4d_sp_style = "RAIN"
    check(sp.b4d_sp_when == "HIT" and sp.b4d_sp_dir == "SURFACE", "the Rain Splash style fills in the Spawn")
    sp.b4d_sp_count, sp.b4d_sp_count_var, sp.b4d_sp_size = 6, 0.0, 40.0
    select(block)
    sf = make("pt_surfaceflow")
    from blenda4d import managers as mg
    mg.place([sf], grp, scene=bpy.context.scene)
    sf.b4d_sf_cling = 30.0
    particles.sync(bpy.context.scene)
    sc = bpy.context.scene
    inv = block.matrix_world.inverted()

    def state(frame):
        for f in range(1, frame + 1):
            sc.frame_set(f)
        ev = grp.evaluated_get(bpy.context.evaluated_depsgraph_get())
        geo = ev.evaluated_geometry()
        pc = geo.pointcloud
        a = pc.attributes
        out = []
        for i in range(len(a["position"].data)):
            out.append(dict(p=inv @ Vector(a["position"].data[i].vector), v=Vector(a["velocity"].data[i].vector),
                            r=a["b4d_radius"].data[i].value if "b4d_radius" in a else a["radius"].data[i].value, id=a["id"].data[i].value,
                            sp=a["b4d_spawned"].data[i].value if "b4d_spawned" in a else 0.0,
                            held=a["b4d_held"].data[i].value if "b4d_held" in a else 0.0))
        return out
    before = state(5)
    check(len(before) == 20 and all(d["sp"] == 0 for d in before), "20 raindrops falling")
    after = state(8)                                  # (1.5 m at 6 m/s: they land at about frame 6 or 7)
    drops = [d for d in after if d["sp"] > 0.5]
    rain = [d for d in after if d["sp"] < 0.5]
    print(f"     just after: {len(rain)} raindrops left, {len(drops)} droplets", flush=True)
    check(not rain and len(drops) == 20 * sp.b4d_sp_count, f"each raindrop burst into {sp.b4d_sp_count} droplets where it hit")
    check(len({d["id"] for d in after}) == len(after), "every droplet is a particle of its own (its own id)")
    check(all(d["r"] < 0.2 * 0.01 for d in drops), "smaller than the drop")
    up = sum(1 for d in drops if d["p"].z > 1.0 + 0.002) / len(drops)
    check(up > 0.6, f"flying up off the block ({up:.0%} above it)")
    spd = sum(d["v"].length for d in drops) / len(drops)
    check(0.7 < spd < 2.2, f"in gentle arcs ({spd:.2f} m/s)")
    land = state(30)
    held = [d for d in land if d["held"] > 0.5]
    top = max(max((d["p"].z for d in state(f) if d["sp"] > 0.5), default=0.0) for f in (8, 9, 10, 11, 12)) - 1.0
    print(f"     droplets rise up to {top * 100:.1f} cm; after a second {len(held)} of {len(land)} are on the block", flush=True)
    check(0.01 < top < 0.25, "a few cm up: a gentle arc")
    check(len(land) == len(drops), "landing, they do not splash again")
    check(len(held) > 0.8 * len(land), "they land back on the block and are held on it")
    moving = [d for d in held if d["v"].length > 0.01]
    check(moving and all(abs(d["v"].normalized().dot(block.matrix_world.to_3x3() @ Vector((0, 0, 1)))) < 0.05 for d in moving),
          "flowing along its surface")


def rain_preset():
    """The Rain on Objects preset: rain on stand-in letters splashes and runs down them; dropped on the user's own 3D
    text it falls on that instead."""
    from blenda4d import assets, assets_library as lib, particles_presets as presets
    clear()
    a = lib.find(f"{presets.LIBRARY}|{presets.TYPE}|Rain on Objects")
    check(a is not None and a["catalog"] == presets.FOLDER, "Rain on Objects is an Asset Browser entry under Presets/Particles")
    root = assets.place(bpy.context, a, location=(0.0, 0.0, 0.0), target=None)
    letters, flow, hit, grp, spl = (presets.part(root, r) for r in ("floor", "flow", "hit", "group", "splash"))
    check(letters is not None and letters.type == "FONT" and flow.b4d_sf_object == letters and hit.b4d_pc_mode == "KILL"
          and spl is not None and spl.b4d_sp_style == "RAIN",
          "it rains on stand-in 3D letters: splashing on them, running along them")
    for row in presets.PRESETS["rain_objects"]["controls"]:
        if row is not None:
            owner = presets.part(root, row[0])
            check(owner is not None and hasattr(owner, row[1]), f"control {row[2]} has its setting")
    sc = bpy.context.scene
    for f in range(1, 49):
        sc.frame_set(f)
    ev = grp.evaluated_get(bpy.context.evaluated_depsgraph_get())
    geo = ev.evaluated_geometry()                     # (held: the point cloud lives as long as it does)
    at = geo.pointcloud.attributes
    splashed = sum(1 for d in at["b4d_spawned"].data if d.value > 0.5) if "b4d_spawned" in at else 0
    held = sum(1 for d in at["b4d_held"].data if d.value > 0.5) if "b4d_held" in at else 0
    print(f"     after 2 s: {len(at['position'].data)} particles, {splashed} splash droplets, {held} on the letters", flush=True)
    check(splashed > 50 and held > 20, "drops splash on the letters and run down them")
    # the user's own 3D text
    clear()
    bpy.ops.object.text_add(location=(0, 0, 0), rotation=(math.pi / 2, 0, 0))
    mine = bpy.context.active_object
    mine.data.body = "HELLO"
    mine.data.extrude = 0.2
    root = assets.place(bpy.context, a, location=(0.0, 0.0, 0.0), target=mine)
    flow = presets.part(root, "flow")
    check(presets.part(root, "floor") is None and flow.b4d_sf_object == mine and mine.get("b4d_collider"),
          "dropped on your own 3D text, the rain falls on that instead (no stand-in letters)")
    grp = presets.part(root, "group")
    for f in range(1, 73):                            # (3 s: the water builds up on it)
        sc.frame_set(f)
    geo = grp.evaluated_get(bpy.context.evaluated_depsgraph_get()).evaluated_geometry()
    at = geo.pointcloud.attributes
    held = sum(1 for d in at["b4d_held"].data if d.value > 0.5) if "b4d_held" in at else 0
    check(held > 20, f"and runs down it ({held} drops on it)")


def main():
    menus.register(); bars.register(); managers.register()
    bpy.utils.register_class(kinds.BLENDA4D_OT_add_kind)
    particles.register()
    from blenda4d import particles_presets as presets
    presets.register()
    bpy.context.scene.render.fps = 24
    rain_on_board()
    sphere_and_born_on_it()
    box_corners()
    splash()
    rain_preset()
    print("PARTICLE SURFACE", "PASSED" if not FAIL else f"FAILED {len(FAIL)}: {FAIL}", flush=True)


try:
    main()
except Exception:
    import traceback
    traceback.print_exc()
    print("PARTICLE SURFACE CRASHED", flush=True)
sys.stdout.flush()
os._exit(0)

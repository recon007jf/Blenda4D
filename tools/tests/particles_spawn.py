# Headless test of Spawn: new particles where particles hit, die, or along the way they go.
# References (gathered Dec 3, 2026): a bullet striking steel throws a flat, fast fan of white-hot specks round the way
# it ricochets, gone in a fraction of a second (ricochet studies, DTIC ADA507994; spark tracking, Berkeley CFP); a
# raindrop's splash is a low crown all round (MIT 2025 high-speed footage); a firework star sheds a glittering tail
# behind it (sparkler / willow star chemistry); embers now and then carry on up from a dying flame (NIST firebrand
# studies). Checked: each style's numbers come out as set, sparks leave round the bounce, Spawns never feed on their
# own particles, a trail sheds Rate a second, a death spawns by Chance, and new particles can go into another group.
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/particles_spawn.py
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


def pts(grp):
    ev = grp.evaluated_get(bpy.context.evaluated_depsgraph_get())
    geo = ev.evaluated_geometry()
    pc = geo.pointcloud
    if pc is None:
        return []
    a = pc.attributes
    out = []
    for i in range(len(a["position"].data)):
        out.append(dict(p=Vector(a["position"].data[i].vector), v=Vector(a["velocity"].data[i].vector),
                        id=a["id"].data[i].value,
                        sp=a["b4d_spawned"].data[i].value if "b4d_spawned" in a else 0.0,
                        life=a["lifetime"].data[i].value,
                        c=tuple(a["Color"].data[i].color[:3]) if "Color" in a else None))
    return out


def play(frames):
    sc = bpy.context.scene
    for f in range(1, frames + 1):
        sc.frame_set(f)


def gun(grp, at=(0, -3, 1), speed=40000.0, count=10):
    """A burst of bullets fired along +Y (Blender), all on frame 1."""
    select(None)
    em = make("pt_emitter")
    em.b4d_pe_group = grp
    em.location = at
    em.rotation_euler = (0, 0, 0)                      # the emitter fires along its +Y
    em.b4d_pe_shape = "RECTANGLE"
    em.b4d_pe_size = (20.0, 20.0, 1.0)
    em.b4d_pe_mode, em.b4d_pe_count, em.b4d_pe_start = "SHOT", count, 1
    em.b4d_pe_speed, em.b4d_pe_speed_var, em.b4d_pe_spread = speed, 0.0, 0.0
    em.b4d_pe_life, em.b4d_pe_pradius, em.b4d_pe_pradius_var = 200.0, 0.4, 0.0
    return em


def plate(tilt_deg):
    """A steel plate facing the gun (its normal along -Y), turned tilt_deg about Z."""
    bpy.ops.mesh.primitive_plane_add(size=3, location=(0, 0, 1), rotation=(math.pi / 2, 0, math.radians(tilt_deg)))
    p = bpy.context.active_object
    bpy.ops.rigidbody.object_add(type="PASSIVE")
    return p


def sparks():
    clear()
    plate(30.0)
    select(None)
    grp = make("pt_group")
    gun(grp)
    select(grp)
    make("pt_collide").b4d_pc_mode = "KILL"
    select(grp)
    sp = make("pt_spawn")
    sp.b4d_sp_style = "METAL"
    check(sp.b4d_sp_when == "HIT" and sp.b4d_sp_dir == "BOUNCE" and sp.b4d_sp_color_mode == "SET",
          "the Metal Sparks style fills in the Spawn: on hits, round the bounce, white-hot")
    sp.b4d_sp_count_var = 0.0
    particles.sync(bpy.context.scene)
    play(3)
    got = pts(grp)
    bullets = [d for d in got if d["sp"] < 0.5]
    made = [d for d in got if d["sp"] > 0.5]
    check(not bullets and len(made) == 10 * sp.b4d_sp_count, f"10 bullets hit and each threw {sp.b4d_sp_count} sparks ({len(made)})")
    check(len({d["id"] for d in got}) == len(got), "each spark is a particle of its own (its own id)")
    # the plate turned 30 degrees: a bullet along +Y bounces off along (sin 60, -cos 60) in XY
    n = Vector((math.sin(math.radians(30)), -math.cos(math.radians(30)), 0)).normalized()
    v_in = Vector((0, 1, 0))
    refl = v_in - 2 * v_in.dot(n) * n
    ang = sorted(math.degrees(d["v"].normalized().angle(refl)) for d in made)
    print(f"     spark directions vs the bounce: median {ang[len(ang) // 2]:.0f}, 90% within {ang[int(len(ang) * 0.9)]:.0f} deg", flush=True)
    check(ang[int(len(ang) * 0.9)] <= math.degrees(sp.b4d_sp_spread) / 2 + 3, "they leave in a cone round the way the bullet bounces")
    spd = sorted(d["v"].length for d in made)
    check(25.0 < spd[len(spd) // 2] < 100.0, f"fast, as ricochet sparks are ({spd[len(spd) // 2]:.0f} m/s)")
    life = sorted(d["life"] for d in made)
    check(0.05 < life[len(life) // 2] < 0.5, f"gone within a fraction of a second ({life[len(life) // 2]:.2f} s)")
    check(all(d["c"] is not None and d["c"][0] > 0.9 and d["c"][2] < 0.5 for d in made), "white-hot orange")
    play(20)
    check(all(d["sp"] > 0.5 for d in pts(grp)) and len(pts(grp)) <= len(made),
          "sparks that hit the plate do not make more sparks, and they burn out")


def into_other():
    clear()
    plate(0.0)
    select(None)
    bullets = make("pt_group")
    bullets.name = "Bullets"
    select(None)
    glow = make("pt_group")
    glow.name = "Sparks"
    gun(bullets, count=5)
    select(bullets)
    make("pt_collide").b4d_pc_mode = "KILL"
    select(bullets)
    sp = make("pt_spawn")
    sp.b4d_sp_style = "METAL"
    sp.b4d_sp_count_var = 0.0
    sp.b4d_sp_into = glow
    particles.sync(bpy.context.scene)
    sc = bpy.context.scene
    first = None
    for f in range(1, 6):                              # the frame the sparks arrive in the other group
        sc.frame_set(f)
        if pts(glow):
            first = f
            break
    b = pts(glow)
    check(first is not None and all(abs(d["p"].y) < 0.3 for d in b), f"they start where the bullets hit (frame {first})")
    play(3)
    a, b = pts(bullets), pts(glow)
    check(not a, "the bullets are gone where they hit, and no sparks stay in their group")
    check(len(b) == 5 * sp.b4d_sp_count, f"the sparks are in the other group ({len(b)})")
    check(len({d["id"] for d in b}) == len(b) and all(d["sp"] > 0.5 for d in b), "with ids of their own there")
    play(5)
    b2 = pts(glow)
    moved = sum((d["p"].y for d in b2), 0.0) / max(len(b2), 1)
    check(b2 and moved < -0.2, f"and flying back off the plate there ({moved:.2f} m)")
    check("in:" in "|".join(glow["b4d_pt_sig"]) and "Bullets" in "|".join(glow["b4d_pt_sig"]),
          "the other group rebuilds when a Spawn starts feeding it")


def trail():
    clear()
    select(None)
    grp = make("pt_group")
    select(None)
    em = make("pt_emitter")
    em.b4d_pe_group = grp
    em.b4d_pe_mode, em.b4d_pe_count, em.b4d_pe_start = "SHOT", 4, 1
    em.b4d_pe_speed, em.b4d_pe_spread, em.b4d_pe_life = 2000.0, 0.0, 1000.0
    select(grp)
    sp = make("pt_spawn")
    sp.b4d_sp_style = "TRAIL"
    sp.b4d_sp_life = 100.0                             # (all of them still there to count)
    particles.sync(bpy.context.scene)
    play(25)                                           # one second
    got = pts(grp)
    made = [d for d in got if d["sp"] > 0.5]
    stars = [d for d in got if d["sp"] < 0.5]
    per = len(made) / 4
    print(f"     {per:.0f} sparks shed per star in a second (Rate {sp.b4d_sp_rate:.0f})", flush=True)
    check(len(stars) == 4 and 0.8 * sp.b4d_sp_rate < per < 1.2 * sp.b4d_sp_rate, "each moving star sheds Rate sparks a second")
    behind = sum(1 for d in made if d["p"].y < max(s["p"].y for s in stars) - 0.1) / max(len(made), 1)
    check(behind > 0.9, f"strung out behind the stars ({behind:.0%})")


def death():
    clear()
    select(None)
    grp = make("pt_group")
    select(None)
    em = make("pt_emitter")
    em.b4d_pe_group = grp
    em.b4d_pe_mode, em.b4d_pe_count, em.b4d_pe_start = "SHOT", 400, 1
    em.b4d_pe_speed, em.b4d_pe_life, em.b4d_pe_life_var = 100.0, 6.0, 0.0
    select(grp)
    sp = make("pt_spawn")
    sp.b4d_sp_style = "EMBERS"
    check(sp.b4d_sp_when == "DEATH" and abs(sp.b4d_sp_chance - 15.0) < 1e-3, "the Embers style: on death, now and then")
    sp.b4d_sp_life = 100.0
    particles.sync(bpy.context.scene)
    play(10)
    got = pts(grp)
    check(all(d["sp"] > 0.5 for d in got), "the flames have died")
    share = len(got) / 400
    check(0.08 < share < 0.22, f"and about Chance of them left an ember ({share:.0%}, Chance 15%)")
    check(all(d["c"][0] > 0.9 and d["c"][1] < 0.6 for d in got), "glowing orange")


def hit_marks():
    """A beam held on a wall: the spot darkens and dents, more the longer it stays; far from it nothing changes;
    with Fade the mark cools away; taking Hit Marks out gives the wall back as it was."""
    clear()
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=60, y_subdivisions=60, size=2, location=(0, 0, 1), rotation=(math.pi / 2, 0, 0))
    wall = bpy.context.active_object
    m = bpy.data.materials.new("Wall"); m.use_nodes = True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.7, 0.7, 0.7, 1)
    wall.data.materials.append(m)
    bpy.ops.rigidbody.object_add(type="PASSIVE")
    select(None)
    grp = make("pt_group")
    em = gun(grp, speed=20000.0)
    em.b4d_pe_mode, em.b4d_pe_rate = "CONSTANT", 200.0     # a beam: a steady stream of pulses on one spot
    em.b4d_pe_size = (1.0, 1.0, 1.0)
    select(grp)
    make("pt_collide").b4d_pc_mode = "KILL"
    select(wall)
    hm = make("pt_hitmarks")
    check(hm.b4d_hm_object == wall, "made with the wall selected, Hit Marks marks the wall")
    hm.b4d_hm_strength = 0.2                            # (every one of 200 hits a second counts: slow, to see it build)
    from blenda4d import managers as mg
    mg.place([hm], grp, scene=bpy.context.scene)
    particles.sync(bpy.context.scene)
    check(wall.modifiers.get("Blenda Hit Marks") is not None, "the wall takes the marks through a modifier of its own")
    check(m.node_tree.nodes.get("b4d_hm Mix") is not None, "and its material darkens where the map is")

    def at(frame):
        play(frame)
        ev = wall.evaluated_get(bpy.context.evaluated_depsgraph_get())
        me = ev.data
        a = me.attributes["b4d_hit_map"].data
        mid = min(range(len(me.vertices)), key=lambda i: (Vector(me.vertices[i].co).xy - Vector((0, 0))).length)
        edge = min(range(len(me.vertices)), key=lambda i: (Vector(me.vertices[i].co).xy - Vector((0.8, 0.8))).length)
        dent = (wall.matrix_world @ me.vertices[mid].co).y
        return a[mid].value, a[edge].value, dent
    m10, e10, d10 = at(10)
    m40, e40, d40 = at(40)
    print(f"     map at the spot: {m10:.2f} after 10 frames, {m40:.2f} after 40; far off {e40:.2f}; dent {d40 * 100:.2f} cm", flush=True)
    check(0.0 < m10 < m40, "the spot builds up as the beam stays on it")
    check(e40 == 0.0, "far from it the wall is untouched")
    check(d40 > 0.8 * m40 * hm.b4d_hm_depth * 0.01, "the wall dents in there (away from the beam), as deep as it is marked")
    hm.b4d_hm_fade = 60.0
    em.b4d_pe_stop = 41
    m80, _e, _d = at(80)
    check(m80 < 0.5 * m40, f"with Fade, the mark cools away once the beam stops ({m40:.2f} to {m80:.2f})")
    bpy.data.objects.remove(hm)
    particles.sync(bpy.context.scene)
    base = m.node_tree.nodes["Principled BSDF"].inputs["Base Color"]
    check(wall.modifiers.get("Blenda Hit Marks") is None and m.node_tree.nodes.get("b4d_hm Mix") is None
          and not base.links and abs(base.default_value[0] - 0.7) < 1e-4, "Hit Marks taken out: the wall is as it was")


def styles():
    for k in ("pt_spawn", "pt_hitmarks"):
        check(particles.ICONS[k] in bpy.types.UILayout.bl_rna.functions["prop"].parameters["icon"].enum_items.keys(),
              f"{particles.LABELS[k]}: its icon is one of Blender's")
    for key, st in particles.SPAWN_STYLES.items():
        for k in st.get("set", {}):
            check(hasattr(bpy.types.Object, "b4d_sp_" + k), f"style {st['name']}: sets {k}")


def main():
    menus.register(); bars.register(); managers.register()
    bpy.utils.register_class(kinds.BLENDA4D_OT_add_kind)
    particles.register()
    bpy.context.scene.render.fps = 25
    styles()
    sparks()
    into_other()
    trail()
    death()
    hit_marks()
    print("PARTICLE SPAWN", "PASSED" if not FAIL else f"FAILED {len(FAIL)}: {FAIL}", flush=True)


try:
    main()
except Exception:
    import traceback
    traceback.print_exc()
    print("PARTICLE SPAWN CRASHED", flush=True)
sys.stdout.flush()
os._exit(0)

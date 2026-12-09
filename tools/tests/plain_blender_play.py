# A scene made in Blenda plays the same in plain Blender, without the add-on: each scene is built and saved here
# (with the kit), then opened in a second, plain Blender (factory startup, an empty user folder, the kit nowhere on
# its path). Both play frames 1 to 60; what they make at frames 1, 30 and 60 must match.
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/plain_blender_play.py
#   B4D_PLAIN_ONLY=snow,push      only these scenes
#   B4D_SHOT_DIR=<dir>            also render frames 1, 30 and 60 in each Blender, for side-by-side sheets
import json
import os
import subprocess
import sys
import tempfile

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import blenda4d  # noqa: E402

FAIL = []
TMP = tempfile.mkdtemp(prefix="b4d_plain_")
FRAMES = (1, 30, 60)
SHOTS = os.environ.get("B4D_SHOT_DIR", "")


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


# --- what a scene makes, read the same way in both Blenders (this text runs in the plain one too) ----------------
PROBE = r'''
import bpy, json, os, sys
def metrics(sc):
    dg = bpy.context.evaluated_depsgraph_get()
    m = {}
    for ob in sc.objects:
        if ob.hide_render or ob.get("b4d_internal") or ob.type not in ("MESH", "POINTCLOUD", "VOLUME", "CURVES", "EMPTY"):
            continue                                    # (hidden helpers of Blenda's own are not part of the picture)
        ev = ob.evaluated_get(dg)
        d = {"at": [round(v, 3) for v in ev.matrix_world.translation]}
        if ob.type != "EMPTY":
            g = ev.evaluated_geometry()
            if g.pointcloud:
                d["points"] = len(g.pointcloud.points)
                r = g.pointcloud.attributes.get("radius")
                d["radius"] = round(sum(x.value for x in r.data), 4) if r else 0.0
            if g.mesh:
                d["verts"] = len(g.mesh.vertices)
            if g.volume:
                d["grids"] = len(g.volume.grids)
            ip = g.instances_pointcloud()
            if ip:
                d["instances"] = len(ip.points)
        m[ob.name] = d
    return m
def play(out, shots, tag):
    sc = bpy.context.scene
    res = {}
    for f in range(sc.frame_start, 61):
        sc.frame_set(f)
        if f in (1, 30, 60):
            res[str(f)] = metrics(sc)
            if shots:
                sc.render.filepath = os.path.join(shots, f"{tag}_f{f:03d}.png")
                bpy.ops.render.render(write_still=True)
    json.dump(res, open(out, "w"))
'''
exec(PROBE)                                             # (the same functions here)


def plain(path, out, tag):
    """Play the saved file in plain Blender: its own process, factory settings, an empty user folder."""
    script = os.path.join(TMP, "plain_probe.py")
    with open(script, "w") as f:
        f.write(PROBE + "\nimport sys\nprint('PLAIN KIT LOADED', any('blenda4d' in m for m in sys.modules))\n"
                f"play({out!r}, {SHOTS!r}, {tag!r})\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("C4DKIT", "B4D", "RQ_", "PYTHON"))}
    env["BLENDER_USER_CONFIG"] = os.path.join(TMP, "plain_user")
    r = subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", path, "--python", script],
                       env=env, capture_output=True, text=True, timeout=1200)
    check("PLAIN KIT LOADED False" in r.stdout, f"{tag}: the plain Blender runs without the kit")
    return json.load(open(out)) if os.path.exists(out) else {}


# --- scenes --------------------------------------------------------------------------------------------------------

def fresh():
    bpy.ops.wm.read_homefile(use_empty=True)
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, 60
    return sc


def add(kind):
    before = set(bpy.data.objects)
    bpy.ops.blenda4d.add_kind(kind=kind)
    return [o for o in bpy.data.objects if o not in before]


def preset(pid):
    from blenda4d import particles_presets as presets
    sc = fresh()
    presets.build(bpy.context, pid, location=(0, 0, 0))
    return sc


def blocks():
    """Particles knock over a wall of rigid-body blocks (Push Objects on)."""
    from blenda4d import particles
    sc = fresh()
    sc.render.fps = 30
    bpy.ops.mesh.primitive_plane_add(size=20.0)
    bpy.ops.rigidbody.object_add(type="PASSIVE")
    for i in range(3):
        for j in range(3):
            bpy.ops.mesh.primitive_cube_add(size=0.5, location=(0, (j - 1) * 0.52, 0.25 + i * 0.5))
            bpy.ops.rigidbody.object_add(type="ACTIVE")
            bpy.context.object.rigid_body.mass = 0.3
    em = next(o for o in add("pt_emitter") if o.get("b4d_type") == "pt_emitter")
    em.location, em.rotation_euler = (-2.5, 0.0, 0.75), (0.0, 0.0, -1.5708)
    em.b4d_pe_shape, em.b4d_pe_size = "RECTANGLE", (100.0, 100.0, 100.0)
    em.b4d_pe_rate, em.b4d_pe_speed, em.b4d_pe_life = 600.0, 600.0, 0.0
    col = next(o for o in add("pt_collide") if o.get("b4d_type") == "pt_collide")
    col.b4d_pc_mass, col.b4d_pc_push = 50.0, True
    particles.sync(sc)
    return sc


def select(ob):
    vl = bpy.context.view_layer
    for o in vl.objects:
        o.select_set(False)
    ob.select_set(True)
    vl.objects.active = ob


def one(kind):
    return next(o for o in add(kind) if o.get("b4d_type") == kind)


def scrubbed(sc):
    """The frames played through before the save (in a script, nothing rebuilds the generator on the way: its saved
    tree would be the one from before the change, measured in Blender 5.3)."""
    for f in range(1, 61):
        sc.frame_set(f)
    bpy.context.evaluated_depsgraph_get()
    sc.collection.objects.link(bpy.data.objects.new("Marker", None))
    sc.frame_set(1)
    return sc


def spline_gen(kind):
    """A Loft or Sweep over a moving circle, its second spline put under it afterwards (as a script would, saved
    before Blenda's next update rebuilds the generator)."""
    sc = fresh()
    s = one("circle")
    s.keyframe_insert("location", frame=1)
    s.location = (0.5, 0.0, 0.5)
    s.keyframe_insert("location", frame=60)
    select(s)
    gen = one(kind)
    if s.parent is None:
        s.parent = gen
    s2 = one("rectangle" if kind == "sweep" else "circle")
    s2.location, s2.scale = (0.0, 0.0, 1.5), ((0.2, 0.2, 0.2) if kind == "sweep" else (1.0, 1.0, 1.0))
    s2.parent = gen
    return scrubbed(sc)


def volume_filter():
    """A Volume Shaper over a turning cube and a Filter, both put under it afterwards."""
    sc = fresh()
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, 0.5))
    base = bpy.context.object
    base.keyframe_insert("rotation_euler", frame=1)
    base.rotation_euler = (0.4, 0.3, 1.5)
    base.keyframe_insert("rotation_euler", frame=60)
    select(base)
    filt = one("volfilter")
    shaper = one("volshaper")
    base.parent = filt.parent = shaper
    return scrubbed(sc)


SCENES = {"snow": lambda: preset("snow"), "fireworks": lambda: preset("fireworks"),
          "tornado": lambda: preset("tornado"), "push": blocks, "loft": lambda: spline_gen("loft"),
          "sweep": lambda: spline_gen("sweep"), "volume_filter": volume_filter}


def stage(sc, name):
    """A camera on what the scene makes by frame 60, a sun and a modest render (for the pictures only)."""
    for f in range(1, 61):
        sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for ob in sc.objects:
        if ob.hide_render or ob.type not in ("MESH", "POINTCLOUD", "VOLUME"):
            continue
        ev = ob.evaluated_get(dg)
        g = ev.evaluated_geometry()
        if g.pointcloud:
            pts += [ob.matrix_world @ p.co for p in g.pointcloud.points]
        elif ob.type == "MESH" and ob.rigid_body is not None and ob.rigid_body.type == "ACTIVE":
            pts += [ev.matrix_world @ Vector(c) for c in ev.bound_box]
    if not pts:
        pts = [Vector((-1, -1, 0)), Vector((1, 1, 1))]
    def pct(vals, q):
        vals = sorted(vals)
        return vals[int(q * (len(vals) - 1))]
    lo = Vector([pct([p[i] for p in pts], 0.03) for i in range(3)])
    hi = Vector([pct([p[i] for p in pts], 0.97) for i in range(3)])
    c, r = (lo + hi) / 2, max((hi - lo).length / 2, 1.0)
    cam = bpy.data.objects.new("Test Camera", bpy.data.cameras.new("Test Camera"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.location = c + Vector((0.0, -2.6 * r, 0.8 * r))
    cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.clip_end = 20 * r + 100
    if not any(o.type == "LIGHT" for o in sc.objects):
        sun = bpy.data.objects.new("Test Sun", bpy.data.lights.new("Test Sun", "SUN"))
        sc.collection.objects.link(sun)
        sun.rotation_euler, sun.data.energy = (0.7, 0.2, 0.6), 3.0
    if sc.world is None:
        sc.world = bpy.data.worlds.new("Test World")
    sc.render.resolution_x, sc.render.resolution_y = 640, 360
    engines = [i.identifier for i in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    sc.render.engine = "BLENDER_EEVEE" if "BLENDER_EEVEE" in engines else engines[0]
    sc.frame_set(1)


def same(a, b, tol=1e-3):
    """Two scenes' readings match: the same objects with the same counts, sizes and places."""
    bad = []
    for f, objs in a.items():
        for name, d in objs.items():
            o = b.get(f, {}).get(name)
            if o is None:
                bad.append(f"{name}@{f} missing")
                continue
            for k, v in d.items():
                w = o.get(k)
                if isinstance(v, list):
                    if w is None or max(abs(x - y) for x, y in zip(v, w)) > tol:
                        bad.append(f"{name}@{f} {k} {v} vs {w}")
                elif w is None or abs(v - w) > tol * max(1.0, abs(v)):
                    bad.append(f"{name}@{f} {k} {v} vs {w}")
    return bad


def run(name):
    from blenda4d import particles
    sc = SCENES[name]()
    if SHOTS:
        stage(sc, name)
    sc.frame_set(1)
    path = os.path.join(TMP, name + ".blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    if name == "push":                                  # pushed bodies need the Bake button
        for g in particles.groups(sc):
            bpy.ops.blenda4d.pt_bake(group=g.name)
        check(sc.rigidbody_world.point_cache.is_baked, "push: the Bake button also bakes the Rigid Body World")
        bpy.ops.wm.save_mainfile()
    mine = os.path.join(TMP, name + "_blenda.json")
    play(mine, SHOTS, name + "_blenda")
    a = json.load(open(mine))
    b = plain(path, os.path.join(TMP, name + "_plain.json"), name + "_plain")
    made = sum(d.get("points", 0) + d.get("instances", 0) for d in a.get("60", {}).values())
    if name in ("loft", "sweep", "volume_filter"):
        made = sum(d.get("verts", 0) for d in a.get("60", {}).values())
    check(made > 0 or name == "push", f"{name}: Blenda makes something by frame 60 ({made})")
    bad = same(a, b)
    check(not bad, f"{name}: plays the same in plain Blender {bad[:4] if bad else ''}")
    if name == "push":
        moved = max(abs(d["at"][0]) for k, d in a["60"].items() if k.startswith("Cube"))
        check(moved > 1.0, f"push: the particles knock the blocks over ({moved:.2f} m)")


def main():
    blenda4d.register()
    from blenda4d import switch
    switch._register_mode()
    try:
        only = [x for x in os.environ.get("B4D_PLAIN_ONLY", "").split(",") if x]
        for name in SCENES:
            if not only or name in only:
                run(name)
    finally:
        blenda4d.unregister()
    print("RESULT", "all passed" if not FAIL else f"{len(FAIL)} failed: {FAIL}", flush=True)


main()

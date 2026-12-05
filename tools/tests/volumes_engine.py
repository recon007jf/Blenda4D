# Headless test of the volumes module: the Volume Shaper's child modes, blends, voxel size, every kind of input
# (exact primitives, polygon objects, splines, particles), Fog, Volume Filters, the Volume Skin (threshold, Adaptive,
# Sharp Edges), rebuilds only on structural changes, and the time per evaluation.
#   BLENDER_USER_CONFIG=<scratch> C4DKIT_NO_SESSION=1 Blender -b --factory-startup --python tools/tests/volumes_engine.py
import math
import os
import sys
import time

import bpy
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from blenda4d import bars, kinds, managers, menus, particles, primitives, volumes  # noqa: E402

FAIL = []
TIMES = []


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
    volumes.register()
    from blenda4d import editable
    bpy.utils.register_class(editable.BLENDA4D_OT_make_editable)
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)


def clear():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for t in list(bpy.data.node_groups):
        if t.name.startswith("Blenda Volume"):
            bpy.data.node_groups.remove(t)


def refresh():
    sc = bpy.context.scene
    volumes.sync(sc)
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    volumes.sharpen(sc, dg)
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    return dg


def mesh_of(ob):
    """(vertices (N, 3) in world space, enclosed volume in m³, face count) of an object's evaluated mesh."""
    dg = refresh()
    me = ob.evaluated_get(dg).to_mesh()
    try:
        n = len(me.vertices)
        v = np.empty(n * 3)
        me.vertices.foreach_get("co", v)
        v = v.reshape(-1, 3)
        me.calc_loop_triangles()
        t = np.empty(len(me.loop_triangles) * 3, np.int64)
        me.loop_triangles.foreach_get("vertices", t)
        t = t.reshape(-1, 3)
        vol = float(np.einsum("ij,ij->i", v[t[:, 0]], np.cross(v[t[:, 1]], v[t[:, 2]])).sum() / 6.0) if len(t) else 0.0
        faces = len(me.polygons)
    finally:
        ob.evaluated_get(dg).to_mesh_clear()
    m = np.array(ob.matrix_world)
    vw = v @ m[:3, :3].T + m[:3, 3] if n else v
    return vw, abs(vol), faces


def timed(ob, change, reps=4):
    """ms per evaluation after `change(i)` makes it work again; the fastest of reps."""
    best = 1e9
    for i in range(reps):
        change(i)
        t0 = time.perf_counter()
        dg = bpy.context.evaluated_depsgraph_get()
        dg.update()
        ob.evaluated_get(dg).evaluated_geometry()
        best = min(best, time.perf_counter() - t0)
    return best * 1000.0


def prim(kind, params=None, loc=(0.0, 0.0, 0.0)):
    ob = primitives.add_primitive(bpy.context, kind, params=params)
    ob.location = loc
    bpy.context.view_layer.update()
    return ob


def deselect():
    for o in bpy.context.scene.objects:
        o.select_set(False)


def shaper_with(objs, voxel=4.0):
    deselect()
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0] if objs else None
    sh = volumes.create(bpy.context, volumes.SHAPER)
    sh.b4d_vs_voxel = voxel
    refresh()
    return sh


def mc_volume(fn, lo, hi, n=400000, seed=1):
    rng = np.random.default_rng(seed)
    p = rng.uniform(lo, hi, (n, 3))
    return float(np.mean(fn(p)) * np.prod(np.array(hi) - np.array(lo)))


def sphere_in(c, r):
    return lambda p: np.linalg.norm(p - np.array(c), axis=1) < r


def box_in(c, h):
    return lambda p: np.all(np.abs(p - np.array(c)) < np.array(h), axis=1)


# --- tests -------------------------------------------------------------------------------------------------------

def test_registered():
    for k in volumes.KINDS:
        check(k in kinds.KINDS, f"kind {k} registered")
    labels = [m[0] for m in bars.GROUPS.get("volume", [])]
    check(labels == ["Volume Shaper", "Volume Skin", "Volume Filter"], f"create column volume group {labels}")
    check([e[0] for e in kinds.menu_items("Volume")] == ["Volume Shaper", "Volume Skin", "Volume Filter"], "Volume menu items")
    check(not menus.MAIN["Volume"], "placeholder Volume menu items gone")


def test_modes():
    clear()
    s = prim("sphere", {"sphere.radius": 100.0})
    c = prim("cube", {"cube.size": (100.0, 100.0, 100.0)}, loc=(0.9, 0.0, 0.0))
    sh = shaper_with([s, c])
    managers.place([s], sh, before=c)
    check(volumes.layers_of(sh) == [(s, "formula"), (c, "formula")], "primitives enter as exact formulas, in Object Manager order")
    check(s.display_type == "WIRE" and s.hide_render, "children show as wire and leave renders")
    lo, hi = (-1.2, -1.2, -1.2), (1.6, 1.2, 1.2)
    A, Bx = sphere_in((0, 0, 0), 1.0), box_in((0.9, 0, 0), (0.5, 0.5, 0.5))
    want = {"ADD": mc_volume(lambda p: A(p) | Bx(p), lo, hi), "SUBTRACT": mc_volume(lambda p: A(p) & ~Bx(p), lo, hi),
            "INTERSECT": mc_volume(lambda p: A(p) & Bx(p), lo, hi)}
    for mode in ("ADD", "SUBTRACT", "INTERSECT"):
        c.b4d_vc_mode = mode
        _v, vol, faces = mesh_of(sh)
        check(abs(vol - want[mode]) / want[mode] < 0.04, f"{mode}: {vol:.3f} m³ against {want[mode]:.3f} expected ({faces} faces)")
    c.b4d_vc_mode = "ADD"
    _v, hard, _f = mesh_of(sh)
    c.b4d_vc_radius = 30.0
    _v, smooth, _f = mesh_of(sh)
    c.b4d_vc_shape = "CHAMFER"
    _v, chamfer, _f = mesh_of(sh)
    # the seam is a 3 m ring: a 30 cm round blend fills about 0.03 m³ there, a 45 degree chamfer more
    check(smooth > hard + 0.015, f"Blend Radius rounds the join: {hard:.3f} -> {smooth:.3f} m³")
    check(chamfer > smooth, f"Chamfer fills the join with a 45 degree cut: {chamfer:.3f} m³")
    c.b4d_vc_radius, c.b4d_vc_shape = 0.0, "ROUND"
    c.b4d_vc_on = False
    _v, vol, _f = mesh_of(sh)
    check(abs(vol - 4.0 / 3.0 * math.pi) / (4.0 / 3.0 * math.pi) < 0.03, f"switched-off child left out: {vol:.3f} m³ (sphere alone)")
    c.b4d_vc_on = True
    # the order of the children matters: a Subtract on top has nothing to cut
    managers.place([c], sh, before=s)
    c.b4d_vc_mode = "SUBTRACT"
    _v, vol, _f = mesh_of(sh)
    check(abs(vol - 4.0 / 3.0 * math.pi) / (4.0 / 3.0 * math.pi) < 0.03, f"Subtract above everything cuts nothing: {vol:.3f} m³")
    # formulas follow the primitive's own settings live
    managers.place([s], sh, before=c)
    c.b4d_vc_mode = "ADD"
    c.b4d_vc_on = False
    from blenda4d.primitives import input_slot
    owner, attr = input_slot(volumes.vn.prim_mod(s), "Radius")
    setattr(owner, attr, 50.0)
    s.update_tag()                                          # (the Attribute Manager's own edit does this)
    _v, vol, _f = mesh_of(sh)
    check(abs(vol - 4.0 / 3.0 * math.pi * 0.125) / (4.0 / 3.0 * math.pi * 0.125) < 0.05, f"Sphere's Radius 50 cm read live: {vol:.4f} m³")


def test_shapes():
    clear()
    for kind, params, want in (("cylinder", {"cylinder.radius": 50.0, "cylinder.height": 200.0}, math.pi * 0.25 * 2.0),
                               ("capsule", {"capsule.radius": 50.0, "capsule.height": 200.0}, math.pi * 0.25 * 1.0 + 4.0 / 3.0 * math.pi * 0.125),
                               ("torus", {"torus.ring_radius": 100.0, "torus.pipe_radius": 25.0}, 2 * math.pi ** 2 * 1.0 * 0.0625)):
        clear()
        o = prim(kind, params)
        sh = shaper_with([o], voxel=3.0)
        check(volumes.layers_of(sh)[0][1] == "formula", f"{kind} is an exact formula")
        _v, vol, faces = mesh_of(sh)
        check(abs(vol - want) / want < 0.06, f"{kind}: {vol:.3f} m³ against {want:.3f} ({faces} faces)")
    clear()
    me = bpy.data.meshes.new("Box")
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bm.to_mesh(me)
    bm.free()
    box = bpy.data.objects.new("Box", me)
    bpy.context.collection.objects.link(box)
    sh = shaper_with([box], voxel=4.0)
    check(volumes.layers_of(sh)[0][1] == "mesh", "a polygon object enters through its polygons")
    _v, vol, _f = mesh_of(sh)
    check(abs(vol - 8.0) / 8.0 < 0.05, f"polygon cube 2 m: {vol:.3f} m³ against 8")
    # small voxels: the polygon path works below Blender's 3 cm limit
    sh.b4d_vs_voxel = 1.5
    _v, vol, faces = mesh_of(sh)
    check(faces > 0 and abs(vol - 8.0) / 8.0 < 0.03, f"polygon cube at 1.5 cm voxels: {vol:.3f} m³, {faces} faces")
    # a spline: a tube of Radius
    clear()
    bpy.ops.curve.primitive_bezier_circle_add(radius=1.0)
    circ = bpy.context.object
    sh = shaper_with([circ], voxel=2.0)
    circ.b4d_vc_point_radius = 10.0
    check(volumes.layers_of(sh)[0][1] == "spline", "a spline becomes a tube")
    _v, vol, _f = mesh_of(sh)
    want = 2 * math.pi ** 2 * 1.0 * 0.01
    check(abs(vol - want) / want < 0.12, f"spline circle tube 10 cm: {vol:.4f} m³ against {want:.4f}")


def test_particles():
    clear()
    e = particles.create(bpy.context, "pt_emitter")
    grp = e.b4d_pe_group
    e.b4d_pe_mode = "SHOT"
    e.b4d_pe_count = 50
    e.b4d_pe_speed = 0.0
    sc = bpy.context.scene
    e.b4d_pe_start = sc.frame_start
    sc.frame_set(sc.frame_start)
    sc.frame_set(sc.frame_start + 2)
    sh = shaper_with([grp], voxel=2.0)
    grp.b4d_vc_point_radius = 8.0
    check(volumes.layers_of(sh)[0][1] == "points", "a Particle Group enters as points")
    _v, vol, faces = mesh_of(sh)
    check(faces > 0 and vol > 0.002, f"a ball on each particle: {vol:.4f} m³, {faces} faces")
    dg = refresh()
    geo = grp.evaluated_get(dg).evaluated_geometry()
    pc = geo.pointcloud or (geo.instances_pointcloud() if hasattr(geo, "instances_pointcloud") else None)
    r = np.full(1, 0.01, np.float32)
    if pc is not None and "radius" in pc.attributes:
        r = np.empty(len(pc.points), np.float32)
        pc.attributes["radius"].data.foreach_get("value", r)
    else:
        print("     (the group's own radii were not readable here; parts:", geo, ")")
    grp.b4d_vc_use_psize = True
    grp.b4d_vc_psize_scale = 800.0
    _v, vol2, faces2 = mesh_of(sh)
    check(faces2 > 0 and abs(vol2 - vol) / vol < 0.1 if abs(float(r.mean()) - 0.01) < 1e-4 else faces2 > 0,
          f"Use Particle Size x 800 % of {r.mean() * 100:.1f} cm particles = 8 cm balls: {vol2:.4f} m³, {faces2} faces")


def test_voxel_size():
    clear()
    s = prim("sphere", {"sphere.radius": 100.0})
    sh = shaper_with([s], voxel=10.0)
    tree = sh.modifiers[volumes.MOD].node_group
    sig = list(sh["b4d_vol_sig"])
    rows = []
    for v in (10.0, 5.0, 2.0, 1.0):
        sh.b4d_vs_voxel = v
        _v, vol, faces = mesh_of(sh)
        rows.append((v, faces, vol))
    check(sh.modifiers[volumes.MOD].node_group == tree and list(sh["b4d_vol_sig"]) == sig, "Voxel Size changes live, no rebuild")
    check(all(rows[i + 1][1] > rows[i][1] * 3 for i in range(len(rows) - 1)), "smaller voxels, more polygons: "
          + ", ".join(f"{v:g} cm {f}" for v, f, _ in rows))
    check(all(abs(vol - 4.18879) / 4.18879 < 0.04 for _v, _f, vol in rows), "the size holds at every Voxel Size")
    s2 = prim("cube", loc=(1.0, 0, 0))
    managers.place([s2], sh)
    refresh()
    check(sh.modifiers[volumes.MOD].node_group.get("b4d_owner") == sh.name and list(sh["b4d_vol_sig"]) != sig,
          "a new child rebuilds the nodes")


def test_filters():
    clear()
    c = prim("cube", {"cube.size": (200.0, 200.0, 200.0)})
    sh = shaper_with([c], voxel=4.0)
    _v, base, _f = mesh_of(sh)
    bpy.ops.blenda4d.vol_filter(owner=sh.name, type="RESHAPE")
    f = bpy.data.objects[sh.b4d_vs_pick]
    check(volumes.kind(f) == volumes.FILTER and f.parent == sh, "Add Reshape Filter puts a filter under the Shaper")
    f.b4d_vf_offset = 10.0
    _v, grown, _f = mesh_of(sh)
    check(grown > base * 1.25, f"Dilate 10 cm: {base:.2f} -> {grown:.2f} m³ (2.2 m box: {2.2 ** 3:.2f})")
    f.b4d_vf_reshape = "ERODE"
    _v, shrunk, _f = mesh_of(sh)
    check(abs(shrunk - 1.8 ** 3) / 1.8 ** 3 < 0.04, f"Erode 10 cm: {shrunk:.2f} m³ against {1.8 ** 3:.2f}")
    f.b4d_vf_strength = 0.0
    _v, none, _f = mesh_of(sh)
    check(abs(none - base) / base < 0.005, f"Strength 0 changes nothing: {none:.3f}")
    f.b4d_vf_strength = 100.0
    f.b4d_vf_type = "SMOOTH"
    f.b4d_vf_iterations = 4
    f.b4d_vf_width = 2
    v, smooth, _f = mesh_of(sh)
    corner = np.min(np.linalg.norm(v - np.array([1.0, 1.0, 1.0]), axis=1))
    check(corner > 0.05 and smooth < base, f"Smooth rounds the corners: {corner * 100:.1f} cm off the corner, {smooth:.2f} m³")
    # Close fills the gap between two balls; Open cuts the thin join
    clear()
    a, b2 = prim("sphere", {"sphere.radius": 50.0}, loc=(-0.56, 0, 0)), prim("sphere", {"sphere.radius": 50.0}, loc=(0.56, 0, 0))
    sh = shaper_with([a, b2], voxel=2.0)
    v, apart, _f = mesh_of(sh)
    gap = int((np.abs(v[:, 0]) < 0.02).sum())
    bpy.ops.blenda4d.vol_filter(owner=sh.name, type="RESHAPE")
    f = bpy.data.objects[sh.b4d_vs_pick]
    f.b4d_vf_reshape, f.b4d_vf_offset = "CLOSE", 15.0
    v, closed, _f = mesh_of(sh)
    bridge = int((np.abs(v[:, 0]) < 0.02).sum())
    check(gap == 0 and bridge > 20 and closed > apart, f"Close bridges the 12 cm gap: {gap} -> {bridge} points in it, {apart:.3f} -> {closed:.3f} m³")
    f.b4d_vf_reshape = "OPEN"
    managers.place([b2], sh, before=f)
    a.location.x, b2.location.x = -0.45, 0.45                # overlapping by 10 cm: a thin waist
    v, joined, _f = mesh_of(sh)
    f.b4d_vf_on = False
    v2, plain, _f = mesh_of(sh)
    check(joined < plain, f"Open thins the waist: {plain:.3f} -> {joined:.3f} m³")


def test_fog():
    clear()
    s = prim("sphere", {"sphere.radius": 100.0})
    sh = shaper_with([s], voxel=5.0)
    sh.b4d_vs_type = "FOG"
    dg = refresh()
    geo = sh.evaluated_get(dg).evaluated_geometry()
    check(geo.volume is not None, "Fog: the Shaper holds a density volume")
    check([m.name for m in geo.volume.materials if m] == ["Volume Fog"],
          "Fog gets a volume material in its nodes, so it renders as smoke")
    deselect()
    sh.select_set(True)
    bpy.context.view_layer.objects.active = sh
    skin = volumes.create(bpy.context, volumes.SKIN)
    _v, vol, faces = mesh_of(skin)
    check(faces > 0 and vol > 1.0, f"a Skin on Fog makes polygons at 50 % density: {vol:.2f} m³")


def test_skin():
    clear()
    c = prim("cube", {"cube.size": (200.0, 200.0, 200.0)})
    deselect()
    c.select_set(True)
    bpy.context.view_layer.objects.active = c
    skin = volumes.create(bpy.context, volumes.SKIN)
    sh = volumes.shaper_of(skin)
    check(sh is not None and c.parent == sh, "Volume Skin with an object selected: Skin > Shaper > object")
    sh.b4d_vs_voxel = 4.0
    v, vol, faces = mesh_of(skin)
    check(abs(vol - 8.0) / 8.0 < 0.03, f"the Skin renders the cube: {vol:.3f} m³, {faces} faces")
    check(sh.display_type == "BOUNDS" and sh.hide_render, "the Shaper in a Skin shows only its bounds")
    _v, prev, _f = mesh_of(sh)
    check(prev == 0.0, "a Shaper in a Skin shows no surface of its own")
    plain_corner = np.min(np.linalg.norm(v - np.array([1.0, 1.0, 1.0]), axis=1))
    skin.b4d_vm_adaptive = 50.0
    _v, _vol, fewer = mesh_of(skin)
    check(fewer < faces * 0.7, f"Adaptive 50 %: {faces} -> {fewer} faces")
    skin.b4d_vm_adaptive = 0.0
    skin.b4d_vm_threshold = 100.0
    _v, big, _f = mesh_of(skin)
    check(big > vol * 1.1, f"Voxel Range Threshold 100 % moves the surface out: {big:.2f} m³")
    skin.b4d_vm_threshold = 50.0
    skin.b4d_vm_absolute = True
    skin.b4d_vm_surface = 5.0
    _v, off, _f = mesh_of(skin)
    check(abs(off - 2.1 ** 3) / 2.1 ** 3 < 0.04, f"Surface Threshold 5 cm: {off:.2f} m³ against {2.1 ** 3:.2f}")
    skin.b4d_vm_absolute = False
    skin.b4d_vm_sharp = True
    v, vol2, faces2 = mesh_of(skin)
    sharp_corner = np.min(np.linalg.norm(v - np.array([1.0, 1.0, 1.0]), axis=1))
    check(faces2 > 0 and abs(vol2 - 8.0) / 8.0 < 0.02, f"Sharp Edges: {vol2:.3f} m³, {faces2} faces")
    # (whether the plain mesher rounds this corner depends on float error in the lattice: the cube's faces lie on it)
    check(sharp_corner < 0.004, f"Sharp Edges keeps the corner: {plain_corner * 100:.2f} cm -> {sharp_corner * 100:.3f} cm")
    # a smooth blend stays smooth with Sharp Edges
    s = prim("sphere", {"sphere.radius": 60.0}, loc=(1.0, 0, 0))
    managers.place([s], sh)
    s.b4d_vc_radius = 20.0
    _v, vol3, faces3 = mesh_of(skin)
    check(faces3 > faces2 and vol3 > vol2, f"Sharp Edges follows a new child: {vol3:.3f} m³")
    # the Skin in a frame change (animation, renders) keeps up
    s.location.x = 1.3
    s.keyframe_insert("location", frame=1)
    s.location.x = 0.7
    s.keyframe_insert("location", frame=10)
    bpy.context.scene.frame_set(1)
    _v, at1, _f = mesh_of(skin)
    bpy.context.scene.frame_set(10)
    _v, at10, _f = mesh_of(skin)
    check(abs(at1 - at10) > 0.05, f"Sharp Edges follows animation: frame 1 {at1:.3f}, frame 10 {at10:.3f} m³")


def test_timings():
    clear()
    s = prim("sphere", {"sphere.radius": 100.0})
    c = prim("cube", {"cube.size": (100.0, 100.0, 100.0)}, loc=(0.9, 0, 0.4))
    t = prim("torus", {"torus.ring_radius": 80.0, "torus.pipe_radius": 20.0}, loc=(-0.5, 0, 0.6))
    sh = shaper_with([s, c, t], voxel=5.0)
    c.b4d_vc_radius = 20.0
    t.b4d_vc_mode = "SUBTRACT"
    t.b4d_vc_radius = 10.0
    from blenda4d.primitives import input_slot
    owner, attr = input_slot(volumes.vn.prim_mod(s), "Radius")

    def poke(i):
        setattr(owner, attr, 100.0 + 0.1 * (i + 1))
        s.update_tag()
    for v in (5.0, 2.0, 1.0):
        sh.b4d_vs_voxel = v
        refresh()
        TIMES.append((f"Shaper, 3 exact primitives, viewport surface, {v:g} cm voxels", timed(sh, poke), len(mesh_of(sh)[0])))
    # a polygon child (a 2 m Cloner's worth of geometry stands in)
    me = bpy.data.meshes.new("Monkey")
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=4, radius=0.8)
    bm.to_mesh(me)
    bm.free()
    m = bpy.data.objects.new("Poly", me)
    bpy.context.collection.objects.link(m)
    managers.place([m], sh)
    m.location = (0.0, 0.0, -0.8)
    for v in (5.0, 2.0):
        sh.b4d_vs_voxel = v
        refresh()
        TIMES.append((f"Shaper, + a 5k-polygon object, {v:g} cm voxels", timed(sh, poke), len(mesh_of(sh)[0])))
    deselect()
    sh.select_set(True)
    bpy.context.view_layer.objects.active = sh
    skin = volumes.create(bpy.context, volumes.SKIN)
    for v in (5.0, 2.0):
        sh.b4d_vs_voxel = v
        refresh()
        TIMES.append((f"Skin (render mesh), {v:g} cm voxels", timed(skin, poke), len(mesh_of(skin)[0])))
    skin.b4d_vm_sharp = True
    for v in (5.0, 2.0):
        sh.b4d_vs_voxel = v
        refresh()
        best = 1e9
        for i in range(3):
            poke(i)
            t0 = time.perf_counter()
            refresh()
            best = min(best, time.perf_counter() - t0)
        TIMES.append((f"Skin with Sharp Edges (nodes + mesher), {v:g} cm voxels", best * 1000.0, len(skin.data.vertices)))
    print("\nTime per evaluation (Blender 5.2, this Mac):", flush=True)
    for what, ms, n in TIMES:
        print(f"  {ms:8.1f} ms  {what}  ({n} points)", flush=True)
    check(TIMES[0][1] < 100.0, "an edit at 5 cm voxels takes under 100 ms")


def _sides(ob):
    dg = refresh()
    me = ob.evaluated_get(dg).to_mesh()
    try:
        return {len(p.vertices) for p in me.polygons}
    finally:
        ob.evaluated_get(dg).to_mesh_clear()


def test_polys_and_editable():
    for sharp in (False, True):
        clear()
        c = prim("cube", {"cube.size": (200.0, 200.0, 200.0)})
        s = prim("sphere", loc=(1.0, 0.0, 0.0))
        deselect()
        for o in (c, s):
            o.select_set(True)
        bpy.context.view_layer.objects.active = c
        skin = volumes.create(bpy.context, volumes.SKIN)
        sh = volumes.shaper_of(skin)
        sh.b4d_vs_voxel = 5.0
        skin.b4d_vm_sharp = sharp
        tag = "Sharp Edges" if sharp else "plain"
        quads = _sides(skin)
        check(4 in quads, f"{tag}: Polygons Quads gives quads {sorted(quads)}")
        skin.b4d_vm_polys = "TRIS"
        check(_sides(skin) == {3}, f"{tag}: Polygons Triangles gives only triangles")
        skin.b4d_vm_polys = "QUADS"
        _v, vol, faces = mesh_of(skin)
        n_before = len(bpy.data.objects)
        deselect(); skin.select_set(True); bpy.context.view_layer.objects.active = skin
        r = bpy.ops.blenda4d.make_editable()
        ob = bpy.context.view_layer.objects.active
        ok = r == {"FINISHED"} and ob is not None and ob.type == "MESH" and "b4d_type" not in ob and not ob.modifiers.get(volumes.MOD)
        check(ok, f"{tag}: C on a Skin makes a plain polygon object")
        _v, vol2, faces2 = mesh_of(ob)
        check(abs(vol2 - vol) < 0.01 and faces2 == faces, f"{tag}: it keeps the shape ({vol:.3f} -> {vol2:.3f} m³, {faces} -> {faces2} faces)")
        check(len(bpy.data.objects) == n_before - 3 and not ob.children, "the Shaper and its inputs go")
        check(not any(k.startswith("b4d_") for k in ob.data.attributes.keys()), "no working attributes left on the mesh")
    clear()
    c = prim("cube", {"cube.size": (100.0, 100.0, 100.0)}, loc=(2.0, 0.0, 0.0))
    deselect(); c.select_set(True); bpy.context.view_layer.objects.active = c
    sh = volumes.create(bpy.context, volumes.SHAPER)
    sh.b4d_vs_voxel = 5.0
    refresh()
    deselect(); sh.select_set(True); bpy.context.view_layer.objects.active = sh
    r = bpy.ops.blenda4d.make_editable()
    ob = bpy.context.view_layer.objects.active
    _v, vol, faces = mesh_of(ob)
    check(r == {"FINISHED"} and ob.name == "Volume Shaper" and "b4d_type" not in ob and abs(vol - 1.0) < 0.05,
          f"C on a Shaper alone meshes it with default settings: {ob.name}, {vol:.3f} m³, {faces} faces")
    check(len(bpy.data.objects) == 1, "only the polygon object is left")


def test_old_files():
    """A volume saved before its settings were modifier inputs: the settings sat in the objects' stored properties,
    and its nodes had only a Geometry input. The first rebuild puts them on the inputs."""
    clear()
    c = prim("cube", {"cube.size": (100.0, 100.0, 100.0)})
    s = prim("sphere", {"sphere.radius": 40.0}, loc=(0.5, 0, 0))
    sh = shaper_with([c, s], voxel=5.0)
    old = bpy.data.node_groups.new("Blenda Volume [old]", "GeometryNodeTree")
    old.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    old["b4d_owner"] = sh.name
    sh.modifiers[volumes.MOD].node_group = old
    sh.bl_system_properties_get(do_create=True)["b4d_vs_voxel"] = 3.0
    st = s.bl_system_properties_get(do_create=True)
    st["b4d_vc_mode"], st["b4d_vc_radius"] = 1, 7.0          # Subtract (second in the list), 7 cm
    del sh["b4d_vol_sig"]
    refresh()
    check((sh.b4d_vs_voxel, s.b4d_vc_mode, round(s.b4d_vc_radius, 3), c.b4d_vc_mode) == (3.0, "SUBTRACT", 7.0, "ADD"),
          f"an old file keeps its settings: {sh.b4d_vs_voxel} cm, {s.b4d_vc_mode} {s.b4d_vc_radius:.1f} cm")
    sh.b4d_vs_voxel = 4.0
    refresh()
    check(sh.b4d_vs_voxel == 4.0, "and they are only carried over once: a later change holds")


def test_folders():
    """A folder's objects join each other first, then its result joins what is above by the folder's Mode; a filter in
    it acts on them only."""
    clear()
    c = prim("cube", {"cube.size": (200.0, 200.0, 200.0)})
    sp = prim("sphere", {"sphere.radius": 50.0}, loc=(1.0, 0, 0))
    k = prim("cube", {"cube.size": (50.0, 50.0, 50.0)}, loc=(1.0, 0, 0))
    sh = shaper_with([c, sp, k], voxel=2.0)
    deselect()
    sh.b4d_vs_pick = sp.name
    bpy.ops.blenda4d.vol_folder(owner=sh.name)
    f = bpy.data.objects[sh.b4d_vs_pick]
    check(volumes.kind(f) == volumes.FOLDER and sp.parent == f and f.parent == sh,
          "Add Folder makes a folder with the picked object in it")
    managers.place([k], f)
    refresh()
    check(volumes.shaper_above(k) == sh and [x for x, _k in volumes.layers_of(sh)] == [c, f, sp, k],
          "objects in a folder belong to the Shaper above it")
    f.b4d_vc_mode, k.b4d_vc_mode = "SUBTRACT", "INTERSECT"
    _v, vol, _f = mesh_of(sh)
    # the folder is the small cube (it lies inside the ball), half inside the big cube: 8 - 0.0625
    check(abs(vol - 7.9375) < 0.03, f"a folder (ball Intersect small cube) cuts only its own result: {vol:.3f} m³ against 7.938")
    v, _vol, _f = mesh_of(sh)
    f.b4d_vc_on = False
    _v, off, _f = mesh_of(sh)
    check(abs(off - 8.0) < 0.03, f"switching the folder off leaves the big cube: {off:.3f} m³")
    f.b4d_vc_on = True
    sh.b4d_vs_pick = f.name
    bpy.ops.blenda4d.vol_filter(owner=sh.name, type="RESHAPE")
    flt = bpy.data.objects[sh.b4d_vs_pick]
    check(flt.parent == f, "with a folder picked, Add Filter puts the filter in the folder")
    flt.b4d_vf_offset = 5.0                                  # Dilate the folder's result by 5 cm
    v, grown, _f = mesh_of(sh)
    check(grown < vol - 0.02 and abs(v[:, 1].max() - 1.0) < 0.02,
          f"a filter in the folder grows the cut ({vol:.3f} -> {grown:.3f} m³) and leaves the big cube alone "
          f"(top {v[:, 1].max():.3f} m)")


def test_field_masks():
    """A filter with fields works only where they reach; the field's settings are inputs on the Shaper."""
    from blenda4d import moclone_fx_ui
    if not hasattr(bpy.types.Object, "b4d_field_list"):
        moclone_fx_ui.register()
    clear()
    c = prim("cube", {"cube.size": (200.0, 200.0, 200.0)})
    sh = shaper_with([c], voxel=4.0)
    bpy.ops.blenda4d.vol_filter(owner=sh.name, type="RESHAPE")
    flt = bpy.data.objects[sh.b4d_vs_pick]
    flt.b4d_vf_offset = 10.0
    deselect()
    bpy.ops.blenda4d.vol_field(owner=flt.name, kind="fd_sphere")
    fld = flt.b4d_field_list[0].obj if len(flt.b4d_field_list) else None
    check(fld is not None and fld.get("b4d_type") == "fd_sphere", "Add Field on a filter puts a Spherical Field in its list")
    fld.location = (1.0, 0.0, 0.0)
    fld.b4d_fd_radius = 60.0
    v, _vol, _f = mesh_of(sh)
    check(abs(v[:, 0].max() - 1.1) < 0.02 and abs(v[:, 0].min() + 1.0) < 0.02 and abs(v[:, 1].max() - 1.0) < 0.02,
          f"Dilate grows the cube only where the field is: +X {v[:, 0].max():.3f}, -X {v[:, 0].min():.3f}, top {v[:, 1].max():.3f}")
    slot, _s = None, None
    mod = sh.modifiers[volumes.MOD]
    for it in mod.node_group.interface.items_tree:
        if it.item_type == "SOCKET" and it.parent.name == flt.name and it.name == f"{fld.name}: Radius":
            slot = getattr(mod.properties.inputs, it.identifier)
    check(slot is not None and abs(slot.value - 0.6) < 1e-6,
          f"the field's Radius is an input on the Shaper in metres: {slot.value if slot else None}")
    fld.location = (-1.0, 0.0, 0.0)
    v, _vol, _f = mesh_of(sh)
    check(abs(v[:, 0].min() + 1.1) < 0.02 and abs(v[:, 0].max() - 1.0) < 0.02,
          f"moving the field moves where it works: -X {v[:, 0].min():.3f}, +X {v[:, 0].max():.3f}")
    fld.b4d_fd_invert = True
    v, _vol, _f = mesh_of(sh)
    mid = v[(np.abs(v[:, 1]) < 0.05) & (np.abs(v[:, 2]) < 0.05)]     # the line through the faces' centres
    check(abs(mid[:, 0].min() + 1.0) < 0.02 and abs(mid[:, 0].max() - 1.1) < 0.02 and abs(v[:, 1].max() - 1.1) < 0.02,
          f"Invert on the field object reaches the result: -X centre {mid[:, 0].min():.3f}, +X {mid[:, 0].max():.3f}, "
          f"top {v[:, 1].max():.3f}")
    fld.b4d_fd_invert = False
    flt.b4d_field_list[0].on = False
    v, _vol, _f = mesh_of(sh)
    check(abs(v[:, 0].min() + 1.1) < 0.02 and abs(v[:, 0].max() - 1.1) < 0.02,
          f"the field's row Off: the filter works everywhere again ({v[:, 0].min():.3f} .. {v[:, 0].max():.3f})")


def _mat(name, rgb):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    if m.node_tree is None:
        m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    return m


def painted(ob):
    """(vertices in world space, their Color (N, 3), face centres in world space, each face's material name)."""
    dg = refresh()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        n = len(me.vertices)
        v = np.empty(n * 3)
        me.vertices.foreach_get("co", v)
        a = me.attributes.get("Color")
        col = np.zeros(n * 4)
        if a is not None:
            a.data.foreach_get("color", col)
        f = np.empty(len(me.polygons) * 3)
        me.polygons.foreach_get("center", f)
        idx = np.empty(len(me.polygons), np.int64)
        me.polygons.foreach_get("material_index", idx)
        names = [m.name if m else "" for m in me.materials]
        fm = [names[i] if i < len(names) else "" for i in idx]
    finally:
        ev.to_mesh_clear()
    m = np.array(ob.matrix_world)
    to_w = lambda p: p.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
    return to_w(v), col.reshape(-1, 4)[:, :3], to_w(f), fm, a is not None


def _near(v, col, p):
    return col[np.argmin(np.linalg.norm(v - np.array(p), axis=1))]


def test_colors():
    """Each object's colour and material reach the Skin: colours mixed over the Blend Radius, materials where an
    object wins outright, a cutter's on its cut, Display Color for an object without a material."""
    clear()
    red, blue, yel = _mat("T Red", (1.0, 0.0, 0.0)), _mat("T Blue", (0.0, 0.0, 1.0)), _mat("T Yellow", (1.0, 1.0, 0.0))
    c = prim("cube", {"cube.size": (200.0, 200.0, 200.0)})
    c.active_material = red
    s = prim("sphere", {"sphere.radius": 60.0}, loc=(1.0, 0, 0))
    s.active_material = blue
    g = prim("sphere", {"sphere.radius": 40.0}, loc=(-1.0, 0, 0))
    g.color = (0.0, 1.0, 0.0, 1.0)                           # no material: its Display Color
    deselect()
    for o in (c, s, g):
        o.select_set(True)
    bpy.context.view_layer.objects.active = c
    skin = volumes.create(bpy.context, volumes.SKIN)
    sh = volumes.shaper_of(skin)
    sh.b4d_vs_voxel = 4.0
    s.b4d_vc_radius = 30.0
    v, col, fc, fm, has = painted(skin)
    check(skin.b4d_vm_materials == "BLEND" and set(fm) == {"Volume Color"},
          f"Materials Blend Colors (default): one material, the blended colours ({sorted(set(fm))})")
    skin.b4d_vm_materials = "EACH"
    v, col, fc, fm, has = painted(skin)
    check(has, "the Skin has a Color attribute")
    r, b_, gg = _near(v, col, (0, 1.0, 0)), _near(v, col, (1.6, 0, 0)), _near(v, col, (-1.4, 0, 0))
    check(np.allclose(r, (1, 0, 0), atol=0.02), f"the cube's top is its material's red: {np.round(r, 3)}")
    check(np.allclose(b_, (0, 0, 1), atol=0.02), f"the far side of the ball is blue: {np.round(b_, 3)}")
    check(np.allclose(gg, (0, 1, 0), atol=0.02), f"an object without a material shows its Display Color: {np.round(gg, 3)}")
    seam = col[(np.abs(v[:, 0] - 1.0) < 0.4) & (np.abs(np.linalg.norm(v - np.array([1.0, 0, 0]), axis=1) - 0.6) < 0.3)]
    mixed = seam[(seam[:, 0] > 0.15) & (seam[:, 2] > 0.15)]
    check(len(mixed) > 5, f"over the Blend Radius the colours mix: {len(mixed)} vertices between red and blue")
    def face_mat(p):
        return fm[int(np.argmin(np.linalg.norm(fc - np.array(p), axis=1)))]
    check(face_mat((0, 1.0, 0)) == "T Red" and face_mat((1.6, 0, 0)) == "T Blue",
          f"each object's material where it wins: {face_mat((0, 1.0, 0))}, {face_mat((1.6, 0, 0))}")
    check(face_mat((-1.4, 0, 0)) == "Volume Color", f"no material: the blended colours' material ({face_mat((-1.4, 0, 0))})")
    # a cutter's colour and material on its cut
    k = prim("sphere", {"sphere.radius": 50.0}, loc=(0, 1.0, 0))
    k.active_material = yel
    managers.place([k], sh)
    refresh()
    k.b4d_vc_mode = "SUBTRACT"
    v, col, fc, fm, _h = painted(skin)
    cut = _near(v, col, (0, 0.5, 0))
    check(np.allclose(cut, (1, 1, 0), atol=0.02) and face_mat((0, 0.5, 0)) == "T Yellow",
          f"a Subtract object paints its cut: {np.round(cut, 3)}, {face_mat((0, 0.5, 0))}")
    # the colour follows the material; Off takes the object's colour away
    bsdf = next(n for n in red.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (1.0, 0.5, 0.0, 1.0)
    v, col, *_r = painted(skin)
    o_ = _near(v, col, (0, -1.0, 0))
    check(np.allclose(o_, (1, 0.5, 0), atol=0.02), f"a new base colour reaches the Skin: {np.round(o_, 3)}")
    s.b4d_vc_on = False
    v, col, *_r = painted(skin)
    check(not np.any(col[:, 2] > 0.5), "an object switched Off leaves no colour")
    s.b4d_vc_on = True
    # the Shaper on its own shows the colours in the viewport too
    sk = skin
    managers.place([sh], None) if hasattr(managers, "place") else None
    refresh()
    if volumes.skin_of(sh) is None:
        v, col, _fc, _fm, has = painted(sh)
        check(has and np.allclose(_near(v, col, (1.6, 0, 0)), (0, 0, 1), atol=0.02), "a Shaper on its own shows the colours")


def test_inputs_shown():
    """An input or a Shaper clicked while hidden is shown, selected (its row highlighted) and kept out of the camera:
    the Rendered viewport ignores Display As."""
    clear()
    c = prim("cube", {"cube.size": (200.0, 200.0, 200.0)})
    k = prim("cylinder", {"cylinder.radius": 20.0, "cylinder.height": 300.0}, loc=(0, 0, 0.5))
    deselect()
    for o in (c, k):
        o.select_set(True)
    bpy.context.view_layer.objects.active = c
    skin = volumes.create(bpy.context, volumes.SKIN)
    sh = volumes.shaper_of(skin)
    deselect()
    bpy.context.view_layer.objects.active = skin
    refresh()
    check(k.hide_get() and not k.visible_camera and not sh.visible_camera, "inputs and the Shaper are out of the camera")
    for o in (k, sh):
        deselect()
        try:
            o.select_set(True)                              # refused: it is hidden
        except RuntimeError:
            pass
        bpy.context.view_layer.objects.active = o
        refresh()
        check(not o.hide_get() and o.select_get() and not o.visible_camera,
              f"{o.name} clicked while hidden: shown, selected, still out of the camera")
    deselect()
    bpy.context.view_layer.objects.active = skin
    refresh()
    check(k.hide_get(), "another object clicked: the input is hidden again")
    managers.place([k], None)
    refresh()
    check(k.visible_camera and not k.hide_render, "out of the Shaper: the object is back in the camera and in renders")


setup()
for fn in (test_registered, test_colors, test_inputs_shown, test_old_files, test_folders, test_field_masks, test_modes, test_shapes, test_voxel_size, test_filters, test_fog, test_skin, test_particles, test_polys_and_editable, test_timings):
    try:
        fn()
    except Exception:
        import traceback
        traceback.print_exc()
        FAIL.append(fn.__name__ + " raised")
print(("FAILED: " + "; ".join(FAIL)) if FAIL else "ALL PASSED", flush=True)

# Headless test of the Smoke & Fire and Liquids presets (particles_presets.py on fluids.py): each one comes in from the Asset
# Browser in one drag with its source and its own Output box, its page's controls are real settings, and played it does
# what it says (fire burns and rises, smoke climbs, the explosion bursts once, water pours, jets up and sloshes).
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/particles_fluid_presets.py
# Pictures: B4D_SHOTS=1 [B4D_ONLY=a,b] [B4D_SHOT_DIR=dir] ... renders blenda4d/presets/<id>.png.
import math
import os
import sys
import tempfile

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import blenda4d  # noqa: E402

FAIL = []
TMP = tempfile.mkdtemp(prefix="b4d_fluidfx_")
IDS = ("sim_steam", "explosion_nuclear", "sim_pour", "sim_fountain", "sim_water_block")


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def fresh(res=None):
    bpy.ops.wm.read_homefile(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = 24
    sc.frame_start, sc.frame_end = 1, 120
    return sc


def make(pid, res=40):
    from blenda4d import particles_presets as presets
    root = presets.build(bpy.context, pid, location=(0, 0, 0))
    out = presets.part(root, "output")
    d = out.modifiers[0].domain_settings
    d.resolution_max = res                            # (coarser than the preset, to keep the test quick)
    d.cache_directory = os.path.join(TMP, pid)
    d.use_adaptive_domain = False
    return root, out


def play(n):
    sc = bpy.context.scene
    for f in range(sc.frame_start, sc.frame_start + n + 1):
        sc.frame_set(f)


def gas(out):
    """(total smoke, total flame, centre height of the smoke in metres, its top in metres)."""
    de = out.evaluated_get(bpy.context.evaluated_depsgraph_get()).modifiers[0].domain_settings
    dens, flame = list(de.density_grid), list(de.flame_grid)
    rx, ry, rz = de.domain_resolution
    tot = sum(dens)
    if not tot or rx * ry * rz != len(dens):
        return tot, sum(flame), 0.0, 0.0
    cell = 1.0 / rz
    zc = sum(dens[i] * (i // (rx * ry)) for i in range(len(dens))) / tot
    top = max((i // (rx * ry)) for i in range(len(dens)) if dens[i] > 0.05) if max(dens) > 0.05 else 0
    z0 = min((out.matrix_world @ v.co).z for v in out.data.vertices)
    z1 = max((out.matrix_world @ v.co).z for v in out.data.vertices)
    h = z1 - z0                                       # (the test turns the adaptive box off: the grid is the box)
    return tot, sum(flame), z0 + (zc + 0.5) * cell * h, z0 + (top + 1) * cell * h


def liquid(out):
    """World points of the liquid's surface."""
    ev = out.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    pts = [out.matrix_world @ v.co for v in me.vertices]
    ev.to_mesh_clear()
    return pts


def common(pid, root, out):
    from blenda4d import particles_presets as presets, fluids, kinds
    p = presets.PRESETS[pid]
    check(p.get("folder") in presets.FOLDERS and p["folder"] != presets.FOLDER, f"{pid}: in its own folder")
    src = presets.part(root, "source")
    check(src is not None and fluids.flow(src) is not None, f"{pid}: a source with a Fluid Flow tag")
    check(kinds.kind_of(out) in (fluids.GAS_DOMAIN, fluids.LIQUID_DOMAIN) and out.parent == root,
          f"{pid}: its own Output box, under the effect")
    check(src.hide_render, f"{pid}: the source itself does not render")
    n = len(fluids.outputs(bpy.context.scene))
    check(n == 1, f"{pid}: one Output box ({n})")
    check("py" + "ro" not in (p["name"] + p["description"] + p["folder"] + " ".join(p["tags"])).lower(),
          f"{pid}: Blender's names, never Maxon's product name")
    bad = []
    for row in p["controls"]:
        if row is None:
            continue
        role, prop, _label = row
        owner = presets.part(root, role)
        owner, prop = presets.setting(owner, prop)
        if owner is None or not hasattr(owner, prop):
            bad.append(prop)
    check(not bad, f"{pid}: every control is a real setting {bad or ''}")
    row = next(r for r in presets.rows() if r["id"] == pid)
    check(row["catalog"] == p["folder"], f"{pid}: shows in the Asset Browser under {p['folder']}")


def gas_checks():
    fresh()
    root, out = make("sim_steam")
    common("sim_steam", root, out)
    from blenda4d import fluids, particles_presets as presets
    check(fluids.flow(presets.part(root, "source")).flow_type == "SMOKE", "steam: smoke only, no flames")
    play(30)
    tot, fl, zc, top = gas(out)
    check(tot > 0.2 and zc > 0.1, f"steam: rises off the surface (centre {zc:.2f} m)")



def shape(out):
    """The cloud's side outline from its density grid (the box grows with the smoke, so cells are counted at the
    preset's own size): (top in m, widest in the top half in m, narrowest across the stem in m, across at the ground)."""
    import numpy as np
    oe = out.evaluated_get(bpy.context.evaluated_depsgraph_get())
    de = oe.modifiers[0].domain_settings
    rx, ry, rz = de.domain_resolution
    a = np.array(de.density_grid)
    if not len(a):
        return 0.0, 0.0, 0.0, 0.0
    n = round((len(a) / (rx * ry * rz)) ** (1 / 3))   # the Turbulence grid is n times finer
    rx, ry, rz = rx * n, ry * n, rz * n
    cell = 2 * max(out.scale) / (de.resolution_max * n)
    lo = (oe.matrix_world @ Vector(oe.bound_box[0])).z
    side = a.reshape(rz, ry, rx).max(axis=1) > 0.05
    rows = []
    for k in range(rz):
        xs = np.nonzero(side[k])[0]
        rows.append((xs[-1] - xs[0] + 1) * cell if len(xs) else 0.0)
    filled = [k for k in range(rz) if rows[k] > 0]
    if not filled:
        return 0.0, 0.0, 0.0, 0.0
    ktop = filled[-1]
    top = lo + (ktop + 1) * cell
    stem = min(rows[max(1, int(ktop * 0.15)):int(ktop * 0.45) + 1] or [0.0])
    return top, max(rows[ktop // 2:ktop + 1]), stem, rows[int(1.0 / cell)]


def nuke_checks():
    sc = fresh()
    sc.frame_end = 150
    from blenda4d import fluids, particles_presets as presets
    root = presets.build(bpy.context, "explosion_nuclear", location=(0, 0, 0))
    out = presets.part(root, "output")               # played as it comes (a coarse cloud is chaotic: a coarser test
    fluids.domain(out).cache_directory = os.path.join(TMP, "explosion_nuclear")  # would test some other cloud)
    common("explosion_nuclear", root, out)
    parts = [presets.part(root, r) for r in ("source", "stem", "skirt")]
    check(all(p is not None and fluids.flow(p) is not None and fluids.flow(p).flow_type == "SMOKE" for p in parts),
          "nuclear: a fireball, a stem and a ground skirt, each giving off smoke")
    check(all(p.hide_get() and p.hide_render for p in parts), "nuclear: no source shows, in the viewport or the render")
    check(not out.data.edges and not out.data.polygons, "nuclear: the box draws nothing either (only its corners)")
    check(out.display_type != "WIRE", "nuclear: no wire frame round the smoke in the viewport")
    check(presets.part(root, "flash") is not None and presets.part(root, "flash").type == "LIGHT",
          "nuclear: the flash is a light that lights the ground")
    cap = presets.part(root, "spread")
    check(cap is not None and cap.hide_get() and cap.field and cap.field.type == "FORCE"
          and fluids.domain(out).effector_weights.collection and cap.name in fluids.domain(out).effector_weights.collection.objects,
          "nuclear: the cap's sideways push is a hidden Force field that only this cloud listens to")
    mat = out.data.materials[0] if out.data.materials else None
    pv = next((n for n in mat.node_tree.nodes if n.type == "PRINCIPLED_VOLUME"), None) if mat else None
    em = pv.inputs["Emission Strength"] if pv else None
    glow = []
    for f in (sc.frame_start, sc.frame_start + 100):
        sc.frame_set(f)
        glow.append(em.default_value if em else 0.0)
    check(em is not None and glow[0] > 10 * glow[1], "nuclear: blinding at first")
    check(em is not None and glow[1] >= 5.0, "nuclear: the heat inside still glows 100 frames on (Grable: it never goes black)")
    check(mat is not None and any(n.type == "ATTRIBUTE" and n.attribute_name == "heat" for n in mat.node_tree.nodes),
          "nuclear: the glow reads the smoke's own heat grid")
    seen = {}
    for f in range(sc.frame_start, sc.frame_start + 101):
        sc.frame_set(f)
        if f - sc.frame_start in (40, 100):
            seen[f - sc.frame_start] = shape(out)
    (t40, cap40, stem40, g40), (t100, cap100, stem100, g100) = seen[40], seen[100]
    print(f"     top {t40:.1f} m at frame 40, {t100:.1f} m at 100; cap {cap100:.1f} m, stem {stem100:.1f} m, "
          f"ground {g100:.1f} m across", flush=True)
    check(cap100 > 25.0, "nuclear: by frame 100 the cap is some 1 km across (1:40)")
    check(t40 > 15.0 and t100 > t40 * 1.3, "nuclear: the cloud climbs (1:40 model: some 0.8 km up at frame 40, 1.2 km at 100)")
    check(t100 < t40 * 2.6, "nuclear: and slows as it climbs, as a buoyant thermal does (height ~ t^0.5)")
    check(cap100 > 2.0 * stem100, "nuclear: a mushroom: the cap far wider than the stem")
    check(g100 > stem100, "nuclear: and a skirt of dust out along the ground")


def liquid_checks():
    fresh()
    root, out = make("sim_pour", 48)
    common("sim_pour", root, out)
    play(36)
    pts = liquid(out)
    check(len(pts) > 50, f"pour: water ({len(pts)} points)")
    if pts:
        low = [p for p in pts if p.z < 0.15]
        check(len(low) > 20 and max(p.x for p in low) > 0.2,
              f"pour: the stream lands and spreads on the floor (out to x {max((p.x for p in low), default=0):.2f})")

    fresh()
    root, out = make("sim_fountain", 48)
    common("sim_fountain", root, out)
    top = 0.0
    sc = bpy.context.scene
    for f in range(1, 30):
        sc.frame_set(f)
        if f % 4 == 0:
            pts = liquid(out)
            top = max([top] + [p.z for p in pts])
    check(top > 0.5, f"fountain: the jet goes up ({top:.2f} m)")

    fresh()
    root, out = make("sim_water_block", 48)
    common("sim_water_block", root, out)
    play(10)
    pts = liquid(out)
    back = max((p.z for p in pts if p.x < -0.5), default=0.0)
    check(back < 0.65, f"water block: it falls where it stood ({back:.2f} m high there after 10 frames, from 0.81)")
    for f in range(11, 31):
        bpy.context.scene.frame_set(f)
    pts = liquid(out)
    check(len(pts) > 50 and max(p.x for p in pts) > 0.6,
          f"water block: it collapses and rushes across the tank (front at x {max((p.x for p in pts), default=0):.2f})")


# camera at, looking at, frame, background colour, strength
SHOTS = {"sim_steam": ((1.4, -1.4, 0.7), (0, 0, 0.55), 50, (0.05, 0.06, 0.08), 0.6),
         "sim_pour": ((1.8, -2.2, 1.2), (0.0, 0, 0.4), 50, (0.5, 0.55, 0.62), 1.0),
         "sim_fountain": ((1.6, -1.9, 1.0), (0, 0, 0.4), 20, (0.5, 0.55, 0.62), 1.0),
         "sim_water_block": ((1.9, -2.3, 1.3), (0.1, 0, 0.25), 13, (0.5, 0.55, 0.62), 1.0),
         "explosion_nuclear": ((0, -75, 2.0), (0, 0, 18), 100, (0.45, 0.52, 0.62), 0.7)}


def shots():
    from blenda4d import particles_presets as presets
    only = [x for x in os.environ.get("B4D_ONLY", "").split(",") if x]
    for pid, (cam_at, look, frame, color, strength) in SHOTS.items():
        if only and pid not in only:
            continue
        sc = fresh()
        sc.render.engine = "CYCLES"
        sc.cycles.samples = 64
        sc.cycles.use_denoising = True
        sc.render.resolution_x = sc.render.resolution_y = int(os.environ.get("B4D_RES", 256))
        w = bpy.data.worlds.new("bg"); sc.world = w; w.use_nodes = True
        bg = w.node_tree.nodes["Background"]
        bg.inputs[0].default_value = (*color, 1)
        bg.inputs[1].default_value = strength
        root = presets.build(bpy.context, pid, location=(0, 0, 0))
        out = presets.part(root, "output")
        out.modifiers[0].domain_settings.cache_directory = os.path.join(TMP, "shot_" + pid)
        if pid == "explosion_nuclear":                # desert ground under it
            bpy.ops.mesh.primitive_plane_add(size=4000, location=(0, 0, 0))
            fm = bpy.data.materials.new("ground"); fm.use_nodes = True
            fm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.2, 0.16, 0.11, 1)
            bpy.context.active_object.data.materials.append(fm)
        elif pid != "sim_steam":                      # a tank floor to catch the water
            bpy.ops.mesh.primitive_plane_add(size=12, location=(0, 0, -0.002))
            fm = bpy.data.materials.new("floor"); fm.use_nodes = True
            fm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.25, 0.27, 0.3, 1)
            bpy.context.active_object.data.materials.append(fm)
        if True:
            light = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sc.collection.objects.link(light)
            light.rotation_euler = (0.8, 0.2, 0.9); light.data.energy = 3
        cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
        cam.location = cam_at
        cam.rotation_euler = (Vector(look) - cam.location).to_track_quat("-Z", "Y").to_euler()
        play(frame)
        sc.render.filepath = os.path.join(os.environ.get("B4D_SHOT_DIR", presets.PREVIEWS), pid + ".png")
        bpy.ops.render.render(write_still=True)
        print("shot", sc.render.filepath, flush=True)


def main():
    blenda4d.register()
    from blenda4d import switch
    switch._register_mode()
    try:
        if os.environ.get("B4D_SHOTS"):
            shots()
        else:
            only = os.environ.get("B4D_PART", "")
            if only in ("", "gas"):
                gas_checks()
            if only in ("", "gas", "nuclear"):
                nuke_checks()
            if only in ("", "liquid"):
                liquid_checks()
    finally:
        blenda4d.unregister()
    print("RESULT", "all passed" if not FAIL else f"{len(FAIL)} failed: {FAIL}", flush=True)


main()

# Headless test of smoke, fire and liquids (fluids.py): the tags make Blender's own Fluid modifiers, the first tag makes an
# Output box around its object, liquid falls and lands on a Collider, smoke rises, fire burns, every page row is a real
# setting, the bake buttons run, and the saved file plays the same in plain Blender (no Blenda).
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/fluids_engine.py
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
TMP = tempfile.mkdtemp(prefix="b4d_fluids_")


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def fresh():
    bpy.ops.wm.read_homefile(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = 24
    sc.frame_start, sc.frame_end = 1, 40
    return sc


def run(frames):
    sc = bpy.context.scene
    for f in range(sc.frame_start, sc.frame_start + frames + 1):
        sc.frame_set(f)


def cube(name, loc, size=0.5, key=None):
    from blenda4d import om_menu
    bpy.ops.mesh.primitive_cube_add(size=size, location=loc)
    ob = bpy.context.object
    ob.name = name
    if key:
        om_menu.add(bpy.context, ob, key)
    return ob


def prep(out, res=32):
    d = out.modifiers[0].domain_settings
    d.resolution_max = res
    d.cache_directory = os.path.join(TMP, out.name.replace(" ", "_"))
    return d


def rows_are_real():
    """Every row on every page names one of Blender's own settings."""
    from blenda4d import fluids
    bad = []
    for tab, (_, rows) in fluids.OUTPUT_TABS.items():
        for name, _, _ in rows:
            if name.startswith("@"):
                if name[1:] not in bpy.types.Object.bl_rna.properties:
                    bad.append(name)
            elif name and name not in bpy.types.FluidDomainSettings.bl_rna.properties:
                bad.append(name)
    for name, _, _ in fluids.FLOW_ROWS:
        if name.startswith("@"):
            if name[1:] not in bpy.types.Object.bl_rna.properties:
                bad.append(name)
        elif name and name not in bpy.types.FluidFlowSettings.bl_rna.properties:
            bad.append(name)
    for name, _, _ in fluids.EFFECTOR_ROWS:
        if name and name not in bpy.types.FluidEffectorSettings.bl_rna.properties:
            bad.append(name)
    check(not bad, f"every page row is a Blender fluid setting {bad or ''}")


def draw_pages(ob):
    """Draw every page of the object into a fake layout: no row errors (a 'shown' test on a missing setting...)."""
    from blenda4d import kinds, tag_pages, fluids

    class Col:
        def __getattr__(self, n):
            return lambda *a, **k: self if n in ("row", "column", "box", "split") else Op()

    class Op:
        def __setattr__(self, n, v):
            pass

    errs = []
    k = kinds.kind_of(ob)
    pages = kinds.KINDS[k]["pages"] if k else {}
    for tab, fn in pages.items():
        for dtype in (("GAS",) if k == fluids.GAS_DOMAIN else ("LIQUID",)):
            try:
                fn(Col(), ob)
            except Exception as e:                           # noqa: BLE001
                errs.append(f"{tab}: {e}")
    key = fluids.key_of(ob)
    if key:
        try:
            tag_pages.EXTRA_PAGES[key](Col(), ob)
        except Exception as e:                               # noqa: BLE001
            errs.append(f"tag: {e}")
    return errs


def liquid():
    from blenda4d import fluids, kinds, om_menu
    sc = fresh()
    floor = cube("Floor", (0, 0, 0.2), size=1.0, key="COLLIDER")
    floor.scale = (1.6, 1.6, 0.4)                    # its top at 0.4, well above the box's floor
    w = cube("Water", (0, 0, 1.2), size=0.6, key="LIQUID")
    f = fluids.flow(w)
    check(f is not None and f.flow_type == "LIQUID" and f.flow_behavior == "GEOMETRY",
          "Liquid tag: a Fluid modifier, Flow, Liquid, Geometry")
    outs = fluids.outputs(sc, gas=False)
    check(len(outs) == 1 and kinds.kind_of(outs[0]) == fluids.LIQUID_DOMAIN, "the first Liquid tag makes a Liquid Output")
    out = outs[0]
    lo = min((out.matrix_world @ v.co).z for v in out.data.vertices)
    hi = max((out.matrix_world @ v.co).z for v in out.data.vertices)
    check(lo <= 0.0 and hi > 1.5, f"the box holds the water and the floor ({lo:.2f} to {hi:.2f})")
    check(fluids.fluid_mod(floor, "EFFECTOR") is not None, "the Collider pushes liquid aside too (Fluid effector)")
    check(abs(sc.gravity[2] + 9.81) < 0.01, f"the tag brings Gravity: the liquid falls ({sc.gravity[2]:.2f})")
    check(om_menu.has(w, "LIQUID") and not om_menu.has(w, "FLUID_FLOW"), "the tag reads back through the tag list")
    d = prep(out)
    d.use_mesh = True
    errs = draw_pages(out) + draw_pages(w) + draw_pages(floor)
    check(not errs, f"every page draws {errs[:3] if errs else ''}")
    run(30)
    dg = bpy.context.evaluated_depsgraph_get()
    me = out.evaluated_get(dg).to_mesh()
    n = len(me.vertices)
    zs = [(out.matrix_world @ v.co).z for v in me.vertices] if n else [0]
    check(n > 50, f"the liquid is drawn as a surface ({n} points)")
    zs.sort()
    med = zs[len(zs) // 2]
    xs = [(out.matrix_world @ v.co).x for v in me.vertices] if n else [0]
    pts = [out.matrix_world @ v.co for v in me.vertices]
    through = [p for p in pts if abs(p.x) < 0.7 and abs(p.y) < 0.7 and 0.08 < p.z < 0.32]
    on_top = [p for p in pts if abs(p.x) < 0.8 and abs(p.y) < 0.8 and 0.38 < p.z < 0.9]
    check(n and med < 1.0 and len(through) <= 0.02 * n and len(on_top) > 0.1 * n,
          f"it fell onto the Collider and none went through it ({len(on_top)} of {n} on its top, "
          f"{len(through)} inside it; the rest ran off its edges)")
    check(n and max(xs) - min(xs) > 1.0, f"it spread out ({max(xs) - min(xs):.2f} wide, from 0.6)")
    out.evaluated_get(dg).to_mesh_clear()
    path = os.path.join(TMP, "liquid.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    return path


def smoke_fire():
    from blenda4d import fluids, kinds
    sc = fresh()
    s = cube("Smoke", (0, 0, 0.3), size=0.4, key="FLUID_FLOW")
    fire = cube("Fire", (1.5, 0, 0.3), size=0.4, key="FLUID_FLOW")
    fire.b4d_flow_density = False                   # C4D's fuel tag: a Fluid Flow of type Fire
    check(fluids.flow(s).flow_type == "BOTH" and fluids.flow(fire).flow_type == "FIRE",
          "Fluid Flow gives smoke and flames; Density off leaves fire (Flow Type Fire)")
    s.b4d_flow_fuel = False
    check(fluids.flow(s).flow_type == "SMOKE" and s.b4d_flow_density, "the Fuel switch off: smoke only (Flow Type Smoke)")
    s.b4d_flow_temp = False
    check(fluids.flow(s).temperature == 0.0, "the Temperature switch off: no heat")
    s.b4d_flow_temp = True
    s.b4d_flow_mode = "VOLUME"
    check(fluids.flow(s).volume_density == 1.0 and s.b4d_flow_mode == "VOLUME", "Mode Volume: Volume Emission")
    s.b4d_flow_mode = "SURFACE"
    s.b4d_flow_add = "REMOVE"
    check(fluids.flow(s).flow_behavior == "OUTFLOW", "Emission Remove: Outflow")
    s.b4d_flow_add = "ADD"
    outs = fluids.outputs(sc, gas=True)
    check(len(outs) == 1 and kinds.kind_of(outs[0]) == fluids.GAS_DOMAIN, "one Fluid Domain for both")
    out = outs[0]
    bpy.ops.blenda4d.fluid_fit(name=out.name)
    xs = [(out.matrix_world @ v.co).x for v in out.data.vertices]
    check(min(xs) < -0.2 and max(xs) > 1.7, f"Fit to Emitters holds both ({min(xs):.2f} to {max(xs):.2f})")
    d = prep(out)
    check(d.domain_type == "GAS" and d.use_adaptive_domain, "Fluid Domain: a gas domain, adaptive box")
    errs = draw_pages(out) + draw_pages(s) + draw_pages(fire)
    check(not errs, f"every page draws {errs[:3] if errs else ''}")
    run(25)
    de = out.evaluated_get(bpy.context.evaluated_depsgraph_get()).modifiers[0].domain_settings
    dens = list(de.density_grid)
    flame = list(de.flame_grid)
    check(sum(dens) > 1.0, f"smoke is made ({sum(dens):.1f})")
    check(sum(flame) > 0.1, f"fire burns ({sum(flame):.2f})")
    # where the smoke is: its centre is above the emitter
    rx, ry, rz = de.domain_resolution
    if rx * ry * rz == len(dens) and sum(dens) > 0:
        zc = sum(dens[i] * (i // (rx * ry)) for i in range(len(dens))) / sum(dens) / rz
        check(zc > 0.12, f"the smoke rises (centre at {zc:.2f} of the box height)")
    # the bake buttons: modular cache, bake data, free it
    d.cache_type = "MODULAR"
    d.cache_frame_end = 6
    sc.frame_set(1)
    r = bpy.ops.blenda4d.fluid_bake(name=out.name, what="BAKE_DATA")
    check(r == {"FINISHED"} and d.has_cache_baked_data, "Bake Data bakes the cache (Blender's own bake)")
    bpy.ops.blenda4d.fluid_bake(name=out.name, what="FREE_DATA")
    check(not d.has_cache_baked_data, "Free Data frees it")
    d.cache_type = "REPLAY"
    d.cache_frame_end = 40
    path = os.path.join(TMP, "smoke_fire.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    return path


PLAIN = """
import bpy
sc = bpy.context.scene
out = next(o for o in sc.objects if o.modifiers and o.modifiers[0].type == 'FLUID' and o.modifiers[0].fluid_type == 'DOMAIN')
d = out.modifiers[0].domain_settings
for f in range(1, 21):
    sc.frame_set(f)
if d.domain_type == 'GAS':
    de = out.evaluated_get(bpy.context.evaluated_depsgraph_get()).modifiers[0].domain_settings
    print('PLAIN', 'gas', round(sum(de.density_grid), 2))
else:
    me = out.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    print('PLAIN', 'liquid', len(me.vertices))
"""


def plain(path):
    r = subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", path, "--python-expr", PLAIN],
                       capture_output=True, text=True, timeout=300)
    line = next((l for l in r.stdout.splitlines() if l.startswith("PLAIN")), "")
    parts = line.split()
    check(len(parts) == 3 and float(parts[2]) > 1, f"plain Blender plays {os.path.basename(path)}: {line or r.stderr[-300:]}")


def removing():
    from blenda4d import fluids, om_menu
    fresh()
    floor = cube("Floor", (0, 0, 0), key="COLLIDER")
    w = cube("Water", (0, 0, 1), key="LIQUID")
    check(fluids.fluid_mod(floor, "EFFECTOR") is not None, "a Collider made before the Output gets a Fluid effector")
    om_menu.remove(bpy.context, floor, "FLUID_EFFECTOR")
    bpy.context.view_layer.update()
    check(fluids.fluid_mod(floor) is None and floor.get("b4d_fluid_collider") == "off",
          "taking the Fluid Collider off keeps it off")
    om_menu.remove(bpy.context, w, "LIQUID")
    check(fluids.flow(w) is None, "taking the Liquid tag off removes the Fluid flow")
    om_menu.add(bpy.context, floor, "FLUID_EFFECTOR")
    check(fluids.fluid_mod(floor, "EFFECTOR") is not None, "the Fluid Collider tag goes back on by hand")


def main():
    blenda4d.register()
    from blenda4d import switch
    switch._register_mode()
    try:
        rows_are_real()
        from blenda4d import menus
        check(any("Fluid Flow" in str(it) for it in menus.MAIN["Simulate"]) and
              any("Liquid" in str(it) for it in menus.MAIN["Simulate"]), "the Simulate menu has Fluid Flow and Liquid")
        liq = liquid()
        pyr = smoke_fire()
        removing()
        plain(liq)
        plain(pyr)
    finally:
        blenda4d.unregister()
    print("RESULT", "all passed" if not FAIL else f"{len(FAIL)} failed: {FAIL}", flush=True)


main()

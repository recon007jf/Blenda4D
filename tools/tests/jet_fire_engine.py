# Headless test of the Jet Fire presets (jet_fire_presets.py): each comes in from the Asset Browser's presets, every
# control on its page changes the plume, Throttle 0 shows nothing, it flickers on its own as frames go by, it renders in
# EEVEE and Cycles (with no shader errors, and the plume as bright in EEVEE as in Cycles), and the saved file has no
# drivers or scripts.
#   BLENDER_USER_CONFIG=<scratch> C4DKIT_NO_SESSION=1 Blender -b --factory-startup --python tools/tests/jet_fire_engine.py
# B4D_OUT=<folder>: where the renders and the saved .blend go (else a temporary folder).
# B4D_THUMBS=1: also render blenda4d/presets/<id>.png (256 x 256) for the Asset Browser.
import math
import os
import sys
import tempfile

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import blenda4d  # noqa: E402
from blenda4d import jet_fire_presets as jf  # noqa: E402
from blenda4d import particles_presets as pp  # noqa: E402

OUT = os.environ.get("B4D_OUT") or tempfile.mkdtemp(prefix="b4d_jetfire_")
os.makedirs(OUT, exist_ok=True)
FAIL = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def fresh():
    bpy.ops.wm.read_homefile(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = 24
    sc.frame_start, sc.frame_end = 1, 96
    return sc


def stats(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    me = ob.evaluated_get(dg).to_mesh()
    n = len(me.vertices)
    if not n:
        ob.evaluated_get(dg).to_mesh_clear()
        return 0, 0.0, 0.0, set(), 0.0
    zs = [v.co.z for v in me.vertices]
    rs = [math.hypot(v.co.x, v.co.y) for v in me.vertices]
    names = {a.name for a in me.attributes}
    ob.evaluated_get(dg).to_mesh_clear()
    return n, -min(zs), max(rs), names, -sum(zs) / n          # last: how far down the plume its points sit on average


def attributes_read(tree, seen=None):
    """The mesh attributes a material's node tree reads, through its node groups."""
    seen = set() if seen is None else seen
    names = set()
    for n in tree.nodes:
        if n.type == "ATTRIBUTE" and n.attribute_type == "GEOMETRY":
            names.add(n.attribute_name)
        elif n.type == "GROUP" and n.node_tree is not None and n.node_tree.name not in seen:
            seen.add(n.node_tree.name)
            names |= attributes_read(n.node_tree, seen)
    return names


def render_errors(render):
    """Render, catching what Blender writes meanwhile (its log, where the GPU backend reports shaders it can't build,
    goes to stdout; Python's warnings to stderr) and passing it on; the lines that say a shader failed."""
    sys.stdout.flush()
    sys.stderr.flush()
    with tempfile.TemporaryFile(mode="w+b") as tmp:
        saved = {fd: os.dup(fd) for fd in (1, 2)}
        for fd in saved:
            os.dup2(tmp.fileno(), fd)
        try:
            render()
        finally:
            sys.stdout.flush()
            sys.stderr.flush()
            for fd, keep in saved.items():
                os.dup2(keep, fd)
                os.close(keep)
        tmp.seek(0)
        text = tmp.read().decode("utf-8", "replace")
    sys.stdout.write(text)
    sys.stdout.flush()
    return [ln for ln in text.splitlines() if "Failed to create PSO" in ln
            or ("shader" in ln.lower() and ("error" in ln.lower() or "failed" in ln.lower()))]


def stage(sc, ob, engine, path, size=320, samples=16, thumb=False, view="side"):
    """A dark stage: a camera three quarters from behind the nozzle, glare in the compositor."""
    cam = bpy.data.objects.get("JF Cam")
    if cam is None:
        cam = bpy.data.objects.new("JF Cam", bpy.data.cameras.new("JF Cam"))
        sc.collection.objects.link(cam)
    sc.camera = cam
    # aim at the middle of the plume, from the side and a little behind
    bpy.context.view_layer.update()
    L = jf.get(ob, "Length")
    mw = ob.matrix_world
    from mathutils import Vector
    mid = mw @ Vector((0, 0, -L * (0.3 if thumb else 0.47)))   # (the glow fades well before its full length)
    nozzle = mw @ Vector((0, 0, 0))
    axis = (mid - nozzle).normalized()
    side = axis.cross(Vector((0, 0, 1)))
    if side.length < 0.1:
        side = Vector((1, 0, 0))
    side.normalize()
    if view == "rear":                                # from behind the flame's end, looking up it
        eye = nozzle + axis * (L * 1.45) + side * (L * 0.3) + Vector((0, 0, L * 0.1))
    else:
        eye = mid + side * (L * (0.9 if thumb else 1.3)) - axis * (L * 0.12) + Vector((0, 0, L * 0.12))
    cam.location = eye
    cam.rotation_euler = (mid - eye).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = 32
    w = sc.world or bpy.data.worlds.new("JF World")
    sc.world = w
    w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (0.004, 0.005, 0.008, 1)
    r = sc.render
    r.engine = engine
    r.resolution_x = r.resolution_y = size
    r.resolution_percentage = 100
    r.filepath = path
    r.image_settings.file_format = "PNG"
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Punchy" if thumb else "None"
    if engine == "CYCLES":
        sc.cycles.samples = samples
        sc.cycles.device = "CPU"
    else:
        sc.eevee.taa_render_samples = samples
    _glare(sc)
    bpy.ops.render.render(write_still=True)


def _glare(sc):
    try:
        sc.use_nodes = True
        tree = sc.node_tree
    except AttributeError:
        tree = None
    if tree is None:                                  # Blender 5: the compositor is a node group
        tree = bpy.data.node_groups.get("JF Comp") or bpy.data.node_groups.new("JF Comp", "CompositorNodeTree")
        sc.compositing_node_group = tree
        if not tree.interface.items_tree:
            tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    tree.nodes.clear()
    rl = tree.nodes.new("CompositorNodeRLayers")
    gl = tree.nodes.new("CompositorNodeGlare")
    for k, v in (("glare_type", "BLOOM"), ("quality", "HIGH")):
        try:
            setattr(gl, k, v)
        except (AttributeError, TypeError):
            pass
    for name, v in (("Type", "Bloom"), ("Strength", 0.5), ("Size", 0.45), ("Threshold", 1.0)):
        s = gl.inputs.get(name)
        if s is not None:
            try:
                s.default_value = v
            except (TypeError, ValueError):
                pass
    tree.links.new(rl.outputs["Image"], gl.inputs["Image"])
    out = next((n for n in tree.nodes if n.bl_idname == "NodeGroupOutput"), None) or tree.nodes.new("NodeGroupOutput")
    tree.links.new(gl.outputs["Image"], out.inputs[0])


def main():
    blenda4d.register()
    try:
        jf.register()
    except Exception as ex:                           # (already registered through the presets)
        print("register:", ex)
    sc = fresh()
    names = [r["name"] for r in pp.rows()]
    for pid, p in jf.PRESETS.items():
        check(p["name"] in names, f"{p['name']} is listed with the presets")
        check(pp.find(p["name"])["catalog"] == jf.FOLDER, f"{p['name']} is in {jf.FOLDER}")
    check(jf.FOLDER in pp.folders(), "the Jet Fire folder is in the Asset Browser's folders")

    a = pp.find("Afterburner")
    ob = pp.place(bpy.context, a, location=(0, 0, 0))
    check(ob is not None and ob.get("b4d_type") == jf.KIND, "the drop makes a Jet Fire object")
    check(bpy.context.view_layer.objects.active == ob, "it is selected")
    from blenda4d import kinds
    check(kinds.kind_of(ob) == jf.KIND and "JET" in kinds.KINDS[jf.KIND]["pages"], "it has its Jet Fire page")
    base = stats(ob)
    check(base[0] > 500, f"it has a plume ({base[0]} points)")
    for n in ("jf_ring", "jf_clock", "jf_look", "jf_tint"):
        check(n in base[3], f"what the materials read, {n}, is on it")

    # every size control changes the shape
    def changed(name, value, test):
        old = jf.get(ob, name)
        jf.set_value(ob, name, value)
        after = stats(ob)
        jf.set_value(ob, name, old)
        check(test(after), f"{name} -> {value} changes the plume ({base[:3]} -> {after[:3]})")

    sc.frame_set(1)
    base = stats(ob)
    changed("Length", 12.0, lambda s: s[1] > base[1] * 1.6)
    changed("Width", 1.0, lambda s: s[2] > base[2] * 1.6)
    changed("Throttle", 0.5, lambda s: s[1] < base[1] * 0.9)
    changed("Throttle", 0.0, lambda s: s[0] == 0)
    changed("Diamonds", 0, lambda s: s[0] < base[0])
    changed("Diamonds", 9, lambda s: s[0] > base[0])
    changed("Shape", "Rocket", lambda s: s[2] > base[2] * 1.2)
    changed("Outer Size", 2.0, lambda s: s[2] > base[2] * 1.6)
    changed("Core Length", 1.0, lambda s: s[0] == base[0] and s[4] < base[4] * 0.98)
    for name in ("Core Size", "Diamond Size", "Rear Size", "Nozzle Size"):
        changed(name, 3.0, lambda s: s[2] > base[2] * 1.05 or s[1] > base[1] * 1.01)

    # each element: its own material, its Element node, its texture nodes
    for key, label, mat_input, texture, _sizes in jf.ELEMENTS:
        m = jf.element_material(ob, key)
        el = m.node_tree.nodes.get("Element") if m else None
        check(el is not None and all(n in el.inputs for n, *_ in jf.ELEMENT_INPUTS), f"{label}: its Element node")
        for node_name, _sw in jf.TEXTURES[texture]:
            check(m.node_tree.nodes.get(node_name) is not None, f"{label}: its {node_name} node")

    # the master pulse and the time the textures turn with
    def attr_mean(name, i):
        dg = bpy.context.evaluated_depsgraph_get()
        me = ob.evaluated_get(dg).to_mesh()
        vals = [d.vector[i] for d in me.attributes[name].data]
        ob.evaluated_get(dg).to_mesh_clear()
        return sum(vals) / len(vals)

    sc.frame_set(1)
    l1, g1, t1 = stats(ob)[1], attr_mean("jf_look", 1), attr_mean("jf_clock", 2)      # (the glow, the time)
    sc.frame_set(13)
    l2, g2, t2 = stats(ob)[1], attr_mean("jf_look", 1), attr_mean("jf_clock", 2)
    check(abs(l1 - l2) > 1e-3 or abs(g1 - g2) > 1e-3, f"Pulse: it surges ({l1:.3f}/{g1:.3f} -> {l2:.3f}/{g2:.3f})")
    check(abs(t2 - t1 - 0.5) < 1e-3, f"the textures' time runs with the scene ({t1:.2f} -> {t2:.2f})")
    old = jf.get(ob, "Pulse Amount")
    jf.set_value(ob, "Pulse Amount", 0.0)
    sc.frame_set(1)
    l1 = stats(ob)[1]
    sc.frame_set(13)
    check(abs(stats(ob)[1] - l1) < 1e-4, "Pulse Amount 0 holds it steady")
    jf.set_value(ob, "Pulse Amount", old)

    # the light: a plain-expression driver (no Python), off at throttle 0, on at 1
    lo = jf.light_of(ob)
    check(lo is not None and lo.type == "LIGHT", "it has its light")
    fc = lo.data.animation_data.drivers[0] if lo and lo.data.animation_data else None
    check(fc is not None and fc.driver.is_simple_expression and fc.driver.is_valid,
          "the light's driver is a plain expression (no Python)")
    jf.set_value(ob, "Throttle", 0.0)
    sc.frame_set(5)
    e0 = lo.data.energy
    jf.set_value(ob, "Throttle", 1.0)
    sc.frame_set(6)
    e1 = lo.data.energy
    check(e0 < 1e-3 and e1 > 10, f"the light follows the throttle ({e0:.1f} W -> {e1:.1f} W)")
    lo["b4d_jf_on"] = False
    lo.update_tag()
    sc.frame_set(8)
    sc.frame_set(7)
    check(lo.data.energy < 1e-3, "the light's On switches it off")
    lo["b4d_jf_on"] = True

    # Throttle keyframed: off at 1, full at 24
    owner, attr = jf.slot(jf.modifier(ob), "Throttle")
    jf.set_value(ob, "Throttle", 0.0)
    owner.keyframe_insert(attr, frame=1)
    jf.set_value(ob, "Throttle", 1.0)
    owner.keyframe_insert(attr, frame=24)
    sc.frame_set(1)
    off = stats(ob)[0]
    sc.frame_set(24)
    on = stats(ob)[0]
    check(off == 0 and on > 500, f"a keyframed Throttle lights it up ({off} -> {on} points)")
    check(ob.animation_data is not None and not ob.animation_data.drivers, "keys, and no drivers on it")

    # dropped on a model: it goes on it and moves with it
    bpy.ops.mesh.primitive_cube_add(location=(5, 0, 2))
    cube = bpy.context.active_object
    r = pp.place(bpy.context, pp.find("Rocket Plume"), location=(5, 0, 1), target=cube)
    check(r.parent == cube, "dropped on a model, it rides along with it")
    bpy.context.view_layer.update()
    check((r.matrix_world.translation - cube.matrix_world.translation).length < 1.5, "at the drop point")

    # each preset renders, in EEVEE and Cycles: no shader fails to build (Metal allows a shader 31 buffers, and each
    # mesh attribute a material reads takes one: nine overflowed it on Blender 5.3, and EEVEE drew the diamonds alone),
    # and EEVEE's plume glows about as much as Cycles' (a plume material that EEVEE couldn't draw leaves it dark)
    for pid in jf.PRESETS:
        sc = fresh()
        o = jf.make(bpy.context, pid, location=(0, 0, 0))
        sc.frame_set(12)
        for key, label, *_ in jf.ELEMENTS:
            reads = attributes_read(jf.element_material(o, key).node_tree)
            check(len(reads) <= 5, f"{pid}: {label} reads {len(reads)} mesh attributes (at most 5: {sorted(reads)})")
        bright = {}
        for eng in ("BLENDER_EEVEE", "CYCLES"):
            path = os.path.join(OUT, f"{pid}_{eng.lower()}.png")
            bad = render_errors(lambda: stage(sc, o, eng, path, size=320, samples=16 if eng == "CYCLES" else 32))
            check(not bad, f"{pid}: no shader errors in {eng}" + (f" ({len(bad)}: {bad[0].strip()})" if bad else ""))
            img = bpy.data.images.load(path)
            px = list(img.pixels)
            lum = [px[i] + px[i + 1] + px[i + 2] for i in range(0, len(px), 4)]
            bright[eng] = sum(1 for v in lum if v > 0.6) / len(lum)
            check(bright[eng] > 0.01, f"{pid} renders in {eng} ({bright[eng] * 100:.1f}% of the picture glows)")
            bpy.data.images.remove(img)
        e, c = bright["BLENDER_EEVEE"], bright["CYCLES"]
        check(e > 0.7 * c, f"{pid}: the plume glows in EEVEE as in Cycles ({e * 100:.2f}% / {c * 100:.2f}%)")
        if os.environ.get("B4D_THUMBS"):
            stage(sc, o, "BLENDER_EEVEE", os.path.join(jf.PREVIEWS, pid + ".png"), size=256, samples=64, thumb=True)

    # the file it saves: no drivers, no scripts; frame 1 off, frame 24 on (for the plain-Blender check)
    sc = fresh()
    o = jf.make(bpy.context, "jet_afterburner", location=(0, 0, 0))
    owner, attr = jf.slot(jf.modifier(o), "Throttle")
    jf.set_value(o, "Throttle", 0.0)
    owner.keyframe_insert(attr, frame=1)
    jf.set_value(o, "Throttle", 1.0)
    owner.keyframe_insert(attr, frame=24)
    sc.frame_set(12)
    drv = [fc.driver for x in list(bpy.data.objects) + list(bpy.data.lights) if x.animation_data
           for fc in x.animation_data.drivers]
    check(all(d.type == "SCRIPTED" and d.is_simple_expression for d in drv), f"only plain-expression drivers ({len(drv)})")
    check(not bpy.data.texts, "no scripts")
    rec = {}
    for f in (1, 12, 24, 40):
        sc.frame_set(f)
        rec[f] = stats(o)[:3]
    blend = os.path.join(OUT, "jet_fire_saved.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend, copy=True)
    with open(os.path.join(OUT, "jet_fire_saved.txt"), "w") as fh:
        fh.write(repr(rec))
    print("saved", blend, rec)

    print("JET FIRE:", "FAILED " + "; ".join(FAIL) if FAIL else "all passed", flush=True)


try:
    main()
except Exception:
    import traceback
    traceback.print_exc()
    FAIL.append("crashed")
sys.exit(1 if FAIL else 0)

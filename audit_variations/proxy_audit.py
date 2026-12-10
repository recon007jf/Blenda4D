# Which settings Variations would record are stand-ins: Python properties with a getter/setter that keep no value of
# their own and read or write some other setting (as the Attribute Manager's b4d_fill_* sliders did). Runs in a real,
# windowed Blender 5.2 with Blenda 4D registered from this repo; makes one object of every kind Blenda can create, plus
# lights, a camera, a material, a world, a collection; then for every path paths_of() returns it asks:
#   - is the last step a Python-defined property (is_runtime)?
#   - is that property declared with get= or set= in blenda4d's source (read with ast)?
# Nothing is written, so no generator re-runs.
# Writes $B4D_OUT/proxy.json.
#   BLENDER_USER_CONFIG=<scratch>/config B4D_OUT=<scratch>/out \
#     "/Applications/Blender 5.2.app/Contents/MacOS/Blender" --factory-startup --window-geometry 100 60 1700 1000 \
#     --python audit_variations/proxy_audit.py
import json
import os
import sys
import traceback

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.environ["B4D_OUT"]
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, ROOT)
import blenda4d  # noqa: E402

blenda4d.register()


def v3d():
    w = bpy.context.window_manager.windows[0]
    a = next(a for a in w.screen.areas if a.type == "VIEW_3D")
    return w, a, next(r for r in a.regions if r.type == "WINDOW")


def make_everything():
    from blenda4d import kinds, primitives
    made, failed = [], []
    w, a, r = v3d()
    with bpy.context.temp_override(window=w, area=a, region=r, screen=w.screen):
        for k in list(primitives.PRIMS):
            try:
                bpy.ops.blenda4d.add_primitive(kind=k)
                made.append("prim:" + k)
            except Exception as ex:
                failed.append(f"prim:{k}: {ex}")
        for k, d in list(kinds.KINDS.items()):
            if d.get("create") is None:
                continue
            try:
                for o in bpy.context.view_layer.objects:
                    o.select_set(False)
                d["create"](bpy.context)
                made.append("kind:" + k)
            except Exception as ex:
                failed.append(f"kind:{k}: {ex}")
        for t in ("POINT", "SUN", "SPOT", "AREA"):
            bpy.ops.object.light_add(type=t)
        bpy.ops.object.camera_add()
        bpy.ops.curve.primitive_bezier_curve_add()
        bpy.ops.object.text_add()
    m = bpy.data.materials.new("M")
    m.use_nodes = True
    bpy.context.scene.world = bpy.context.scene.world or bpy.data.worlds.new("W")
    return made, failed


def getset_names():
    """Every Python property in blenda4d declared with get= or set= (read from the source), by name."""
    import ast, glob
    names = {}
    for f in glob.glob(os.path.join(ROOT, "blenda4d", "**", "*.py"), recursive=True):
        try:
            tree = ast.parse(open(f).read())
        except (SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            call, tgt = None, None
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                call, tgt = node.value, node.targets[0]
            elif isinstance(node, ast.AnnAssign) and isinstance(node.annotation, ast.Call):
                call, tgt = node.annotation, node.target
            if call is None:
                continue
            fn = call.func
            if not (getattr(fn, "attr", "") or getattr(fn, "id", "")).endswith("Property"):
                continue
            if {k.arg for k in call.keywords} & {"get", "set"}:
                n = ast.unparse(tgt).split(".")[-1]
                names.setdefault(n, f"{os.path.basename(f)}:{node.lineno}")
        # the same, declared as a dict entry {"name": XProperty(get=...)} or setattr(C, name, XProperty(get=...))
        for node in ast.walk(tree):
            pairs = []
            if isinstance(node, ast.Dict):
                pairs = [(k, v) for k, v in zip(node.keys, node.values) if k is not None]
            elif isinstance(node, ast.Call) and getattr(node.func, "id", "") == "setattr" and len(node.args) == 3:
                pairs = [(node.args[1], node.args[2])]
            for k, v in pairs:
                if not (isinstance(v, ast.Call) and (getattr(v.func, "attr", "") or getattr(v.func, "id", "")).endswith("Property")):
                    continue
                if not ({kw.arg for kw in v.keywords} & {"get", "set"}):
                    continue
                where = f"{os.path.basename(f)}:{node.lineno}"
                if isinstance(k, ast.Constant) and isinstance(k.value, str):
                    names.setdefault(k.value, where)
                elif isinstance(k, ast.BinOp) and isinstance(k.left, ast.Constant):
                    names.setdefault(str(k.left.value) + "*", where)        # "b4d_offset_" + axis
                elif isinstance(k, ast.JoinedStr) and k.values and isinstance(k.values[0], ast.Constant):
                    names.setdefault(str(k.values[0].value) + "*", where)
    return names


# stand-ins a variation may keep: the Visibility checks, and fields whose value lives only behind the field (a custom
# property the field reads, or a setting it rebuilds a generator from) and reads the same every time
KEEP = {"b4d_enabled", "b4d_vis_editor", "b4d_vis_render", "stop_def", "stop_gen", "b4d_fractal_type",
        "b4d_neb_shape_pick", "b4d_guides", "b4d_def_interp", "type", "closed", "points"}


def defined(gs, name):
    if name in gs:
        return gs[name]
    return next((w for n, w in gs.items() if n.endswith("*") and name.startswith(n[:-1])), None)


def scan():
    from blenda4d import variations as V
    gs = getset_names()
    found, unknown = {}, {}
    checked = 0
    for k in V.WATCHED:
        for idb in list(getattr(bpy.data, V.KINDS[k])):
            for path in V.paths_of(idb):
                if path.startswith("@") or path.endswith("]"):
                    continue
                parent_path, last = V._split(path)
                try:
                    owner = idb.path_resolve(parent_path) if parent_path else idb
                    p = owner.bl_rna.properties.get(last)
                except Exception:
                    continue
                if p is None or not p.is_runtime:
                    continue
                checked += 1
                key = f"{type(owner).__name__}.{last}"
                if defined(gs, last):
                    rec = found.setdefault(key, {"path": path, "defined": defined(gs, last), "examples": [],
                                                 "category": V.category(V.make_key(idb, path))})
                    if len(rec["examples"]) < 3:
                        rec["examples"].append(f"{k}:{idb.name}")
                else:
                    unknown.setdefault(key, path)
    return checked, found, sorted(unknown)


def run():
    try:
        made, failed = make_everything()
        for _ in range(3):
            bpy.context.view_layer.update()
        checked, found, other = scan()
        unexpected = sorted(k for k, r in found.items() if k.split(".")[-1] not in KEEP)
        res = {"made": made, "failed": failed, "runtime_paths_checked": checked, "stand_ins": found,
               "kept_on_purpose": sorted(k for k in found if k.split(".")[-1] in KEEP),
               "unexpected_stand_ins": unexpected, "PASS": not unexpected, "other_runtime_paths": other}
    except Exception:
        res = {"error": traceback.format_exc()}
    with open(os.path.join(OUT, "proxy.json"), "w") as f:
        json.dump(res, f, indent=1)
    print("PROXY DONE", json.dumps(res)[:4000], flush=True)
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(lambda: (run(), None)[1], first_interval=8)

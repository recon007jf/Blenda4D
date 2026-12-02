# UI run of Modern's node previews (node_previews.py): the Shading tab with a material like the node mock-up's, a
# Mix Shader of a Principled BSDF and an Emission, in Modern and then back in Classic.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 \
#       --python tools/tests/modern_nodes.py
# Prints "B4D NODES ok ..." per check and "B4D NODES FAIL ..." for every check that does not hold. B4D_ZOOM: zoom-in steps.
import os
import runpy

import bpy

os.environ["B4D_STEPS"] = "wait"
HERE = os.path.dirname(os.path.abspath(__file__))
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
PLAN, _shot, select = ns["PLAN"], ns["shot"], ns["select"]


def shot(name):
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)    # the screenshot shows the latest frame
    _shot(name)


def check(name, ok):
    print("B4D NODES", "ok" if ok else "FAIL", name, flush=True)


def win():
    return bpy.context.window_manager.windows[0]


def editor():
    return next((a for a in win().screen.areas if a.type == "NODE_EDITOR"), None)


def material():
    ob = bpy.data.objects["Cube"]
    m = bpy.data.materials.new("Checker")
    m.use_nodes = True
    t = m.node_tree
    N = t.nodes
    bsdf = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    out = next(n for n in N if n.type == "OUTPUT_MATERIAL")
    tc = N.new("ShaderNodeTexCoord"); tc.location = (-900, 150)
    ch = N.new("ShaderNodeTexChecker"); ch.location = (-650, 350)
    gr = N.new("ShaderNodeTexGradient"); gr.location = (-650, -50)
    mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.inputs[0].default_value = 0.5; mx.location = (-400, 200)
    t.links.new(tc.outputs["Object"], ch.inputs["Vector"])
    t.links.new(tc.outputs["Object"], gr.inputs["Vector"])
    t.links.new(ch.outputs["Color"], mx.inputs[6])
    t.links.new(gr.outputs["Color"], mx.inputs[7])
    t.links.new(mx.outputs[2], bsdf.inputs["Base Color"])
    em = N.new("ShaderNodeEmission"); em.location = (-150, -250); em.inputs[0].default_value = (1, 0.2, 0.1, 1)
    ms = N.new("ShaderNodeMixShader"); ms.location = (150, 300)
    bsdf.location = (-150, 350); out.location = (400, 300)
    t.links.new(bsdf.outputs[0], ms.inputs[1]); t.links.new(em.outputs[0], ms.inputs[2]); t.links.new(ms.outputs[0], out.inputs["Surface"])
    ob.data.materials.clear()
    ob.data.materials.append(m)
    for n in N:
        n.select = False
    select("Cube")


def choose(value):
    from blenda4d import style
    style.choose(value)


def tab():
    with bpy.context.temp_override(window=win()):
        check("the Shading tab opens", bpy.ops.blenda4d.layout_use(name="Shading") == {"FINISHED"})


def frame():
    a = editor()
    r = next(r for r in a.regions if r.type == "WINDOW")
    with bpy.context.temp_override(window=win(), area=a, region=r):
        bpy.ops.node.view_all()
        for _ in range(int(os.environ.get("B4D_ZOOM", "2"))):
            bpy.ops.view2d.zoom_in()


def modern_check():
    from blenda4d import node_previews as np_
    check("Modern previews are flat under the cards", editor().spaces.active.overlay.preview_shape == "FLAT")
    got = {k[1]: v[1] is not None for k, v in np_._balls.items() if k[0] == "Checker"}
    print("B4D NODES balls", got, flush=True)
    check("the Principled BSDF has its own ball", got.get("Principled BSDF"))
    check("the Emission has its own ball", got.get("Emission"))
    check("the Mix Shader and the Material Output share the material's ball", got.get(""))
    check("2D nodes have no ball", not any(n in got for n in ("Checker Texture", "Gradient Texture", "Mix")))


def changed():
    em = bpy.data.materials["Checker"].node_tree.nodes["Emission"]
    em.inputs[0].default_value = (0.1, 0.3, 1.0, 1)              # blue: the Emission's ball is made again
    from blenda4d import node_previews as np_
    _keep["ver"] = np_._balls[("Checker", "Emission")][0]


_keep = {}


def settled(tries=[60]):
    """Wait (up to 60 steps) until no ball is being rendered, then check."""
    from blenda4d import node_previews as np_
    tries[0] -= 1
    behind = any(np_._balls.get(k, (None,))[0] != np_._ver.get(k[0], 0) for k in np_._want)
    if (np_._pending or behind) and tries[0] > 0:
        PLAN.insert(ns["_i"][0] + 1, settled)
        return
    changed_check()


def changed_check():
    from blenda4d import node_previews as np_
    check("a change makes the ball again", np_._balls[("Checker", "Emission")][0] > _keep["ver"])
    temps = [m.name for m in bpy.data.materials if m.name.startswith(np_.TEMP)]
    check("no hidden copies left (%s)" % temps, not temps)


def classic_check():
    check("Classic keeps Blender's 3D previews", editor().spaces.active.overlay.preview_shape == "3D")


AWAY = [lambda: win().event_simulate("MOUSEMOVE", "NOTHING", x=600, y=500)]
WAIT = [lambda: None] * 12
PLAN += [material, lambda: choose("MODERN")] + [lambda: None] * 4 + [tab] + [lambda: None] * 30 + [frame] + WAIT * 2
PLAN += AWAY + [lambda: None, lambda: shot("modern_nodes"), modern_check]
PLAN += [changed] + WAIT + AWAY + [lambda: None, settled, lambda: shot("modern_nodes_changed")]
PLAN += [lambda: choose("CLASSIC")] + WAIT + AWAY + [lambda: None, classic_check, lambda: shot("classic_nodes")]
PLAN += [lambda: print("B4D NODES END", flush=True), lambda: bpy.ops.wm.quit_blender()]

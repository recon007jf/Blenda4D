# UI run of Modern's number rows (sliders.py): a number field and, beside it, a slider with a dot. (Classic keeps its
# sliders with the number in them: sliders_classic_ui.py.)
# A Cube's and a Cloner's Attribute Manager pages are shown; on each, one slider is dragged with the mouse (the value
# must follow, one Undo must put it back), then a number past the slider's end is typed into its field (the dot must
# sit at the end and turn orange).
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> C4DKIT_NO_SESSION=1 Blender --factory-startup --enable-event-simulate \
#       --window-geometry 100 60 1700 1000 --python tools/tests/sliders_ui.py
# Prints "B4D SLIDERS ok|FAIL ..." per check.
import os
import runpy

import bpy

os.environ["B4D_STEPS"] = "wait"
HERE = os.path.dirname(os.path.abspath(__file__))
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
PLAN, _shot, OUT = ns["PLAN"], ns["shot"], ns["OUT"]
STYLE = os.environ.get("B4D_STYLE", "MODERN")   # CLASSIC: only to see that Classic is unchanged
st = {}


def win():
    return bpy.context.window_manager.windows[0]


def shot(name):
    with bpy.context.temp_override(window=win()):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
    _shot(f"sliders_{STYLE.lower()}_{name}")


def check(name, ok, extra=""):
    print("B4D SLIDERS", "ok" if ok else "FAIL", name, extra, flush=True)


def ev(t, v="PRESS", x=None, y=None, **kw):
    if x is not None:
        kw.update(x=int(x), y=int(y))
    win().event_simulate(t, v, **kw)


def redraw():
    for a in win().screen.areas:
        a.tag_redraw()


def page():
    """(region, cells, found) of the Attribute Manager region with the most sliders found in its last drawing."""
    from blenda4d import sliders
    best = None
    for a in win().screen.areas:
        for r in a.regions:
            f = sliders._found.get(r.as_pointer())
            t = sliders._cells.get(r.as_pointer())
            if f and t and (best is None or len(f) > len(best[2])):
                best = (r, t["list"], f)
    return best


def setup():
    from blenda4d import style
    style.choose(STYLE)
    bpy.ops.blenda4d.add_kind(kind="cloner")
    bpy.context.object.name = "Cloner"


def show(name):
    def go():
        ob = bpy.data.objects[name]
        for o in bpy.context.view_layer.objects:
            o.select_set(False)
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        bpy.context.window_manager.b4d_am_tab = "OBJECT"
        redraw()
    return [go, lambda: None, lambda: None, lambda: shot(f"{name.lower()}_page")]


def pick(tag):
    """The first slider on the page whose value is inside its range and not at an end."""
    def go():
        got = page()
        if got is None:
            check(f"{tag}: sliders on the page", False)
            return
        r, cells, found = got
        from blenda4d import sliders
        names = [cells[c][3] for c in sorted(found) if c < len(cells)]
        check(f"{tag}: sliders on the page", bool(names), ", ".join(names))
        for c in sorted(found):
            if c >= len(cells):
                continue
            v, lo, hi, n = cells[c][:4]
            if lo < v < hi - 0.3 * (hi - lo):
                rect, s = sliders._rects[(r.as_pointer(), c)]
                st.update(region=r.as_pointer(), cell=c, name=n, rect=rect, v0=v, lo=lo, hi=hi, s=s)
                print("B4D SLIDERS picked", n, v, lo, hi, rect, flush=True)
                return
        check(f"{tag}: a slider to drag", False)
    return go


def region():
    for a in win().screen.areas:
        for r in a.regions:
            if r.as_pointer() == st.get("region"):
                return r
    return None


def value():
    got = page()
    return got[1][st["cell"]][0] if got and st["cell"] < len(got[1]) else None


def drag(tag):
    def press():
        with bpy.context.temp_override(window=win()):
            bpy.ops.ed.undo_push(message="Before the drag")   # the scene was built by script, with no Undo step
        r = region()
        x0, y0, x1, y1 = st["rect"]
        rad = 8.5 * st["s"]
        f = (st["v0"] - st["lo"]) / (st["hi"] - st["lo"])
        st["x"] = r.x + x0 + rad + f * (x1 - x0 - 2 * rad)
        st["y"] = r.y + (y0 + y1) / 2
        st["dx"] = 0.25 * (x1 - x0)
        ev("MOUSEMOVE", "NOTHING", st["x"], st["y"])
        ev("LEFTMOUSE", "PRESS", st["x"], st["y"])
    out = [lambda: None, press, lambda: None]
    for k in range(1, 7):
        out.append(lambda k=k: ev("MOUSEMOVE", "NOTHING", st["x"] + st["dx"] * k / 6, st["y"]))
        if k == 3:
            out.append(lambda: shot(f"{tag}_dragging"))
    out += [lambda: ev("LEFTMOUSE", "RELEASE", st["x"] + st["dx"], st["y"]), lambda: None, lambda: None,
            lambda: (check(f"{tag}: the drag moves the value up", (value() or 0) > st["v0"],
                           f"{st['name']} {st['v0']} -> {value()}"), st.update(v1=value())),
            lambda: shot(f"{tag}_dragged")]
    return out


def undo(tag):
    def go():                                     # Cmd+Z with the mouse over the viewport, as a person would
        a = next(a for a in win().screen.areas if a.type == "VIEW_3D")
        ev("MOUSEMOVE", "NOTHING", a.x + a.width // 2, a.y + a.height // 2)
        ev("Z", "PRESS", oskey=True)
        ev("Z", "RELEASE", oskey=True)
    return [go, lambda: None, lambda: None, redraw, lambda: None,
            lambda: check(f"{tag}: one Undo puts it back", value() is not None and abs(value() - st["v0"]) < 1e-4,
                          f"{st['v1']} -> {value()}")]


def type_past(tag):
    """Click the field (left of the slider) and type a number past the slider's end."""
    def click():
        r = region()
        x0, y0, x1, y1 = st["rect"]
        st["fx"] = r.x + x0 - 40 * st["s"]
        ev("MOUSEMOVE", "NOTHING", st["fx"], st["y"])
        ev("LEFTMOUSE", "PRESS", st["fx"], st["y"])
        ev("LEFTMOUSE", "RELEASE", st["fx"], st["y"])

    def typ():
        past = st["hi"] + max(1.0, (st["hi"] - st["lo"]))
        st["past"] = past
        ev("A", "PRESS", oskey=True)
        ev("A", "RELEASE", oskey=True)
        for ch in f"{past:g}":
            ev("A", "PRESS", unicode=ch)
            ev("A", "RELEASE")
        ev("RET", "PRESS")
        ev("RET", "RELEASE")

    def judge():
        v = value()
        check(f"{tag}: typed past the end is kept", v is not None and v > st["hi"], f"{st['name']} -> {v} (end {st['hi']})")
        shot(f"{tag}_past_end")
    return [click, lambda: None, lambda: shot(f"{tag}_typing"), typ, lambda: None, lambda: None, judge]


PLAN += [setup] + [lambda: None] * 6
for name in ("Cube", "Cloner"):
    tag = name.lower()
    PLAN += show(name) + [pick(tag)] + drag(tag) + undo(tag) + type_past(tag)
PLAN += [lambda: open(os.path.join(OUT, "sliders_done.txt"), "w").write("ok")]
if not os.environ.get("B4D_KEEP"):
    PLAN += [lambda: bpy.ops.wm.quit_blender()]

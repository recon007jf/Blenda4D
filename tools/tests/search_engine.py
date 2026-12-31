# Headless test of the search module: the run step invokes commands the way a menu
# does (INVOKE_DEFAULT, so anything needing a dialog gets one), and the commands that
# would replace or end the session are kept out of the list and refused at the run
# step even if a row somehow carries one.
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/search_engine.py
import os
import sys
import traceback

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from blenda4d import search  # noqa: E402

FAIL = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


class BLENDA4D_OT_searchprobe(bpy.types.Operator):
    """Test-only command: records whether the box invoked it or executed it."""

    bl_idname = "blenda4d.searchprobe"
    bl_label = "Search probe"

    called = ""

    def invoke(self, context, event):
        BLENDA4D_OT_searchprobe.called = "INVOKE"
        return {"FINISHED"}

    def execute(self, context):
        BLENDA4D_OT_searchprobe.called = "EXEC"
        return {"FINISHED"}


class _Runner:
    """Stands in for the operator: _run() needs only report() and the override dict."""

    def __init__(self):
        self.reports = []

    def report(self, to, msg):
        self.reports.append(msg)

    def _viewport_override(self, context):
        return {"scene": context.scene}


def run(results, sel=0):
    """One _run() through a fresh row set; _LIVE is cleared either way (a dirty
    _LIVE blocks the next invoke)."""
    search._LIVE["results"] = results
    search._LIVE["sel"] = sel
    runner = _Runner()
    try:
        ret = search.BLENDA4D_OT_search._run(runner, bpy.context)
    finally:
        search._LIVE.clear()
    return runner, ret


def t_blocked():
    for idn in ("wm.open_mainfile", "wm.append", "wm.lib_reload", "wm.path_open",
                "wm.revert_mainfile", "wm.window_close", "wm.read_homefile",
                "wm.quit_blender", "wm.recover_last_session", "wm.recover_auto_save"):
        check(search._blocked(idn), "blocked: " + idn)
    for idn in ("wm.save_mainfile", "wm.save_as_mainfile", "object.origin_set",
                "view3d.view_all", "blenda4d.search", "blenda4d.searchprobe"):
        check(not search._blocked(idn), "allowed: " + idn)


def t_list():
    search._ops_cache = None
    cmds = search._commands()
    for idn in ("wm.open_mainfile", "wm.append", "wm.revert_mainfile",
                "wm.quit_blender", "wm.window_close",
                "wm.recover_last_session", "wm.recover_auto_save"):
        check(idn not in cmds, "list keeps out: " + idn)
    check("wm.save_mainfile" in cmds, "list carries: wm.save_mainfile")
    check("blenda4d.searchprobe" in cmds, "list carries registered operators")


def t_guard():
    runner, ret = run([(search.CMD, "Open Mainfile", "wm.open_mainfile")])
    check(ret == {"FINISHED"}, "a blocked run returns FINISHED")
    check(any("Kept out of search" in m for m in runner.reports),
          "a blocked run reports why")


def t_invoke():
    BLENDA4D_OT_searchprobe.called = ""
    runner, ret = run([(search.CMD, "Search probe", "blenda4d.searchprobe")])
    # Background mode downgrades INVOKE_DEFAULT to execute (no window to drive a
    # modal), so headless can only prove the row reaches its operator; the
    # windowed test (search_ui.py) asserts the invoke path itself.
    check(BLENDA4D_OT_searchprobe.called == "EXEC", "a command row reaches its operator")
    check(not runner.reports, "a clean run reports nothing")
    check(ret == {"FINISHED"}, "a clean run returns FINISHED")


def t_push_after():
    # Undo is disabled in background mode, so stub the push and prove the
    # branch: only a run that finished straight away earns a second step.
    pushed = []
    real = search._push_undo
    search._push_undo = lambda: pushed.append(1)
    try:
        search._push_after({"FINISHED"})
        search._push_after({"RUNNING_MODAL"})
        search._push_after(None)
    finally:
        search._push_undo = real
    check(len(pushed) == 1, "_push_after pushes only after a FINISHED run")


def t_ed_undo_skip():
    # ed.undo/ed.redo drive the undo stack themselves, so bracketing one with an
    # undo step turns Undo into a no-op. Undo is disabled in background mode, so
    # stub the push and prove an ed.* run adds none while a normal run still does.
    pushed = []
    real = search._push_undo
    search._push_undo = lambda: pushed.append(1)
    try:
        run([(search.CMD, "Undo", "ed.undo")])
        ed_pushes = len(pushed)
        pushed.clear()
        run([(search.CMD, "Search probe", "blenda4d.searchprobe")])
        normal_pushes = len(pushed)
    finally:
        search._push_undo = real
    check(ed_pushes == 0, "an ed.* command runs without an undo step")
    check(normal_pushes == 2, "a normal command still brackets the run with undo steps")


def t_no_selection():
    BLENDA4D_OT_searchprobe.called = ""
    runner, ret = run([(search.CMD, "Search probe", "blenda4d.searchprobe")], sel=5)
    check(BLENDA4D_OT_searchprobe.called == "", "an out-of-range selection runs nothing")
    check(ret == {"FINISHED"}, "an out-of-range selection returns FINISHED")


def t_cycle():
    # is_registered, not hasattr(bpy.ops...): the ops namespace keeps a stale
    # entry for an unregistered operator within the same process.
    search.register()
    check(search.BLENDA4D_OT_search.is_registered, "register exposes blenda4d.search")
    search.unregister()
    check(not search.BLENDA4D_OT_search.is_registered, "unregister removes blenda4d.search")


def main():
    bpy.utils.register_class(BLENDA4D_OT_searchprobe)
    try:
        for t in (t_blocked, t_list, t_guard, t_invoke, t_push_after,
                  t_ed_undo_skip, t_no_selection, t_cycle):
            try:
                t()
            except Exception:
                traceback.print_exc()
                FAIL.append(t.__name__)
    finally:
        bpy.utils.unregister_class(BLENDA4D_OT_searchprobe)

    print("SEARCH TEST", "FAILED: " + ", ".join(FAIL) if FAIL else "PASSED", flush=True)


main()
# SPDX-License-Identifier: GPL-3.0-or-later
"""Modern on a Mac: Open, Save, Save As and Save Copy use the real macOS panels instead of Blender's file browser,
and opening another file over unsaved changes asks with the native "Do you want to save the changes" alert.

Only on macOS and only in Modern (style.is_modern): anywhere else, and in Classic, every command here hands straight
to Blender's own (wm.open_mainfile, wm.save_mainfile, wm.save_as_mainfile), and the keys are not taken.

The panels are AppleScript's ("choose file", "choose file name", "display alert"), run by osascript in a thread so
Blender keeps drawing while one is open; a timer picks up the answer and does the rest. Import and Export keep
Blender's browser: their options (scale, axes...) live in it."""
import os
import subprocess
import sys
import threading

import bpy

ON_MAC = sys.platform == "darwin"
_keys = []                    # (keymap, item) while Modern holds the keys
_job = {}                     # the panel being shown: {"thread", "out", "then"}


def active():
    if not ON_MAC or bpy.app.background:
        return False
    from . import style
    return style.is_modern()


# --- AppleScript ----------------------------------------------------------------------------------------------------
def _q(text):
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _folder():
    path = bpy.data.filepath
    folder = os.path.dirname(path) if path else os.path.expanduser("~")
    return folder if os.path.isdir(folder) else os.path.expanduser("~")


def _name():
    return os.path.basename(bpy.data.filepath) or "Untitled.blend"


def _run(script):
    """(answer, cancelled): osascript's printed answer; cancelled when the person pressed Cancel or closed it. The
    panel comes to the front first; when it closes, macOS hands the front back to Blender."""
    try:
        p = subprocess.run(["osascript", "-e", "activate", "-e", script], capture_output=True, text=True)
    except OSError as ex:
        return str(ex), True
    if p.returncode != 0:
        return p.stderr.strip(), True
    return p.stdout.strip(), False


def _ask(script, then):
    """Show an AppleScript panel without blocking Blender; then(answer) runs on Blender's side if not cancelled."""
    if _job:
        return False                                     # one panel at a time
    out = {}

    def work():
        out["answer"], out["cancelled"] = _run(script)
    t = threading.Thread(target=work, daemon=True)
    _job.update(thread=t, out=out, then=then)
    t.start()
    bpy.app.timers.register(_poll, first_interval=0.1)
    return True


def _poll():
    t = _job.get("thread")
    if t is None:
        return None
    if t.is_alive():
        return 0.1
    out, then = _job["out"], _job["then"]
    _job.clear()
    if not out.get("cancelled"):
        try:
            then(out.get("answer", ""))
        except Exception as ex:
            print("Blenda 4D: file panel:", ex)
    return None


def _win():
    wm = bpy.context.window_manager
    return bpy.context.window or (wm.windows[0] if wm.windows else None)


def _op(fn, **kw):
    w = _win()
    if w is None:
        return fn(**kw)
    with bpy.context.temp_override(window=w, screen=w.screen):
        return fn(**kw)


def open_panel(then):
    script = ('POSIX path of (choose file with prompt "Open" of type {"blend"} default location (POSIX file %s))'
              % _q(_folder()))
    return _ask(script, then)


def save_panel(then, title="Save As"):
    script = ('POSIX path of (choose file name with prompt %s default name %s default location (POSIX file %s))'
              % (_q(title), _q(_name()), _q(_folder())))

    def done(path):
        if not path.lower().endswith(".blend"):
            path += ".blend"
        then(path)
    return _ask(script, done)


def unsaved_alert(then):
    """The native "save the changes?" alert. then("save") or then("dont"); Cancel does nothing."""
    name = os.path.basename(bpy.data.filepath) or "Untitled"
    script = ('button returned of (display alert %s message "Your changes will be lost if you don\'t save them." '
              'buttons {"Don\'t Save", "Cancel", "Save"} default button "Save" cancel button "Cancel" as warning)'
              % _q('Do you want to save the changes you made to "%s"?' % name))
    return _ask(script, lambda b: then("save" if b == "Save" else "dont"))


# --- the commands -----------------------------------------------------------------------------------------------------
def _open(path):
    _op(bpy.ops.wm.open_mainfile, filepath=path)


def _save_then(next_step):
    """Save the current file (asking where when it was never saved), then next_step()."""
    if bpy.data.filepath:
        _op(bpy.ops.wm.save_mainfile)
        next_step()
    else:
        save_panel(lambda p: (_op(bpy.ops.wm.save_as_mainfile, filepath=p), next_step()))


class BLENDA4D_OT_mac_open(bpy.types.Operator):
    """Open a Blender file"""
    bl_idname = "blenda4d.mac_open"
    bl_label = "Open..."

    def invoke(self, context, event):
        if not active():
            return bpy.ops.wm.open_mainfile("INVOKE_DEFAULT")

        def pick():
            open_panel(_open)
        if bpy.data.is_dirty:
            unsaved_alert(lambda how: _save_then(pick) if how == "save" else pick())
        else:
            pick()
        return {"FINISHED"}

    def execute(self, context):
        return self.invoke(context, None)


class BLENDA4D_OT_mac_save(bpy.types.Operator):
    """Save the file (asks where the first time)"""
    bl_idname = "blenda4d.mac_save"
    bl_label = "Save"

    def invoke(self, context, event):
        if not active():
            return bpy.ops.wm.save_mainfile("INVOKE_DEFAULT")
        if bpy.data.filepath:
            return bpy.ops.wm.save_mainfile()
        save_panel(lambda p: _op(bpy.ops.wm.save_as_mainfile, filepath=p), "Save")
        return {"FINISHED"}

    def execute(self, context):
        return self.invoke(context, None)


class BLENDA4D_OT_mac_save_as(bpy.types.Operator):
    """Save the file under a new name"""
    bl_idname = "blenda4d.mac_save_as"
    bl_label = "Save As..."
    copy: bpy.props.BoolProperty(name="Copy", description="Save a copy; keep working in the current file",
                                 options={"SKIP_SAVE"})

    def invoke(self, context, event):
        if not active():
            return bpy.ops.wm.save_as_mainfile("INVOKE_DEFAULT", copy=self.copy)
        copy = self.copy
        save_panel(lambda p: _op(bpy.ops.wm.save_as_mainfile, filepath=p, copy=copy),
                   "Save a Copy" if copy else "Save As")
        return {"FINISHED"}

    def execute(self, context):
        return self.invoke(context, None)


SWAP = {"wm.open_mainfile": "blenda4d.mac_open", "wm.save_mainfile": "blenda4d.mac_save",
        "wm.save_as_mainfile": "blenda4d.mac_save_as"}


def swap(op):
    """The menu's command: ours on a Mac in Modern, else Blender's."""
    return SWAP.get(op, op) if active() else op


# --- the keys: Cmd O, Cmd S, Shift Cmd S, only while Modern is on (on a Mac) -----------------------------------------
KEYS = (("blenda4d.mac_open", "O", False), ("blenda4d.mac_save", "S", False), ("blenda4d.mac_save_as", "S", True))


def refresh():
    """Take the keys when Modern is showing on a Mac, give them back otherwise (style.apply calls this)."""
    want = active()
    if want and not _keys:
        kc = bpy.context.window_manager.keyconfigs.addon
        if kc is None:
            return
        km = kc.keymaps.new(name="Window", space_type="EMPTY")
        for op, key, shift in KEYS:
            _keys.append((km, km.keymap_items.new(op, key, "PRESS", oskey=True, shift=shift)))
    elif not want and _keys:
        for km, kmi in _keys:
            try:
                km.keymap_items.remove(kmi)
            except (ReferenceError, RuntimeError):
                pass
        _keys.clear()


classes = (BLENDA4D_OT_mac_open, BLENDA4D_OT_mac_save, BLENDA4D_OT_mac_save_as)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    if ON_MAC:
        bpy.app.timers.register(lambda: refresh() and None, first_interval=1.0)


def unregister():
    for km, kmi in _keys:
        try:
            km.keymap_items.remove(kmi)
        except (ReferenceError, RuntimeError):
            pass
    _keys.clear()
    for c in reversed(classes):
        bpy.utils.unregister_class(c)

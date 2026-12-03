# SPDX-License-Identifier: GPL-3.0-or-later
"""Sharp previews for the Material Manager's balls when they are shown larger than Blender's own preview.

Blender renders a material's preview at 128 pixels, so a ball blown up past that is blurry. When a tile wants more
pixels, the material is written to a scratch .blend and a hidden Blender (matsharp_worker.py) renders it at 256 or 512
pixels; until that picture is ready the tile keeps Blender's preview. A material whose nodes change is rendered again
(matman._signature). One render runs at a time; the open scene is never touched."""
import os
import subprocess
import tempfile

import bpy

WORKER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "matsharp_worker.py")
SIZES = (256, 512)
BLENDER = 128     # the size Blender renders material previews at
_have = {}        # material name -> (signature, size, pixels (h, w, 4))
_queue = []       # [(name, size, signature)] waiting
_job = {}         # the render running: name, size, sig, proc, png
_dir = []


def _scratch():
    if not _dir:
        _dir.append(tempfile.mkdtemp(prefix="b4d_matsharp_"))
    return _dir[0]


def picture(mat, px, blender_size):
    """A sharper picture of mat than Blender's (blender_size wide) for a tile px interface pixels wide, or None."""
    system = bpy.context.preferences.system
    need = px * system.ui_scale * getattr(system, "pixel_size", 1.0)
    if need <= max(blender_size, BLENDER) * 1.05:           # (a preview still loading reports only its 32 px icon)
        return None
    size = next((s for s in SIZES if s >= need), SIZES[-1])
    from .matman import _signature
    sig = _signature(mat)
    got = _have.get(mat.name)
    fresh = got is not None and got[0] == sig
    if not (fresh and got[1] >= size):
        _ask(mat.name, size, sig)
    return got[2] if fresh else None


def _ask(name, size, sig):
    if _job.get("name") == name and _job.get("size") >= size and _job.get("sig") == sig:
        return
    _queue[:] = [q for q in _queue if q[0] != name] + [(name, size, sig)]
    if not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=0.05)


def _start():
    while _queue:
        name, size, sig = _queue.pop(0)
        mat = bpy.data.materials.get(name)
        if mat is None:
            continue
        d = _scratch()
        n = len(os.listdir(d))
        blend = os.path.join(d, f"m{n}.blend")
        png = os.path.join(d, f"m{n}.png")
        try:
            bpy.data.libraries.write(blend, {mat}, path_remap="ABSOLUTE", fake_user=True)
        except (OSError, RuntimeError, TypeError):
            continue
        proc = subprocess.Popen([bpy.app.binary_path, "-b", "--factory-startup", "--python", WORKER, "--",
                                 blend, name, str(size), png], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        _job.update(name=name, size=size, sig=sig, proc=proc, png=png, blend=blend)
        return


def _finish():
    png, blend = _job["png"], _job["blend"]
    if _job["proc"].returncode == 0 and os.path.isfile(png):
        import numpy as np
        img = None
        try:
            img = bpy.data.images.load(png, check_existing=False)
            w, h = img.size
            pix = np.empty(w * h * 4, np.float32)
            img.pixels.foreach_get(pix)
            _have[_job["name"]] = (_job["sig"], _job["size"], pix.reshape(h, w, 4))
        except (RuntimeError, ValueError):
            pass
        finally:
            if img is not None:
                bpy.data.images.remove(img)
        from .matman import _tag_redraw
        _tag_redraw()
    for p in (png, blend):
        try:
            os.remove(p)
        except OSError:
            pass
    _job.clear()


def _tick():
    if _job:
        if _job["proc"].poll() is None:
            return 0.2
        _finish()
    _start()
    return 0.2 if _job or _queue else None


def unregister():
    if _job and _job["proc"].poll() is None:
        _job["proc"].kill()
    _job.clear()
    _queue.clear()
    _have.clear()
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)

# SPDX-License-Identifier: GPL-3.0-or-later
"""Fast GPU smoke and fire: Blenda's Smoke & Fire tags, pages, presets and Play, worked out by the Fumaris add-on.

Nothing of that add-on is part of Blenda. When it is installed and turned on, this module finds it while Blenda runs
and drives it only through its own settings (each object's `fumaris` settings) and its own commands. When it is
missing, or a version without a setting this module uses, nothing here shows and Smoke & Fire stays on Blender's own
fluid simulation (fluids.py). Liquids always stay on Blender's own fluid simulation: the add-on has no liquids.

The parts, in the add-on's own words (named only in tooltips):
  - the Fluid Domain is its domain (an Empty: it simulates only the space round the smoke, so it has no box);
  - a Fluid Flow tag makes the object one of the domain's emitters, a Fluid Effector tag one of its colliders;
  - Play runs its live preview in the viewport; Bake writes the frames to disk for Cycles and EEVEE.

Memory guard: the add-on can take all the free graphics memory when a preview starts (its Auto VRAM). On Macs the
graphics memory is the computer's own memory, and that froze a Mac. So Blenda turns Auto VRAM off on every domain,
keeps the memory at or under a share of the computer's memory, and stops a preview whose solver grows past it."""
import os
import subprocess

import bpy

KIND = "gpu_smoke"
_OP = "FUMARIS_OT_preview_play"                  # the add-on's commands, looked up while Blenda runs
ROLES = {"FLUID_FLOW": "emitter", "FLUID_EFFECTOR": "collider"}
PRESETS = {"fire_rocket_launch": "FIRE", "fire_campfire": "FIRE", "fire_torch": "TORCH",
           "fire_explosion": "EXPLOSION", "fire_smoke_plume": "SMOKE"}


# --- is it there? --------------------------------------------------------------------------------------------------
def available():
    """The add-on is installed, turned on, and has what this module uses."""
    return hasattr(bpy.types, _OP) and hasattr(bpy.types.Object, "fumaris")


def on(scene):
    """New smoke and fire goes to the GPU engine: the add-on is there and the scene's engine is set to it."""
    return available() and getattr(scene, "b4d_smoke_engine", "GPU") == "GPU"


def settings(ob):
    return getattr(ob, "fumaris", None) if ob is not None and available() else None


def role(ob):
    s = settings(ob)
    return getattr(s, "smoke_object_type", "none") if s is not None else "none"


def is_domain(ob):
    return role(ob) == "domain"


def domains(scene):
    if not available():
        return []
    return [o for o in scene.objects if is_domain(o)]


def domain_of(ob, scene=None):
    """The domain whose emitters / colliders take ob in."""
    r = role(ob)
    for d in domains(scene or bpy.context.scene):
        col = getattr(d.fumaris, f"{r}_collection", None)
        if col is not None and ob.name in col.all_objects:
            return d
    return None


# --- the memory guard ----------------------------------------------------------------------------------------------
def _ram_gb():
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2 ** 30
    except (ValueError, OSError, AttributeError):
        return 16.0


def memory_cap():
    """GB the smoke may use: an eighth of the computer's memory, between 1 and 8 GB."""
    return round(min(max(_ram_gb() / 8.0, 1.0), 8.0), 1)


def guard(d):
    """Auto VRAM off, memory at or under the cap. Writes only what is wrong, so it is cheap to run often."""
    s = settings(d)
    if s is None:
        return
    try:
        if s.simulation_memory_auto:
            s.simulation_memory_auto = False
        cap = memory_cap()
        if s.simulation_memory > cap:
            s.simulation_memory = cap
    except (AttributeError, TypeError):
        pass


def guard_all():
    if not available():
        return
    for ob in bpy.data.objects:
        if role(ob) == "domain":
            guard(ob)


def _solver_kb():
    """Memory of the add-on's solver processes started by this Blender (kB); 0 where it cannot be read."""
    try:
        out = subprocess.run(["ps", "-axo", "ppid=,rss=,comm="], capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.SubprocessError):
        return 0
    me, kb = os.getpid(), 0
    for line in out.splitlines():
        parts = line.split(None, 2)
        if len(parts) == 3 and parts[0] == str(me) and "fumaris" in parts[2].lower():
            kb += int(parts[1])
    return kb


def _watch():
    """Every 2 s: the guard on every domain; a preview whose solver passes the cap (plus room for itself) stops."""
    if not available():
        return 5.0
    _hide_headers()
    guard_all()
    if any(role(o) == "domain" for o in bpy.data.objects):
        limit_kb = (memory_cap() * 1.5 + 2.0) * 2 ** 20
        if _solver_kb() > limit_kb:
            _stop_preview()
            print("Blenda: the GPU smoke preview was stopped: it passed its memory limit")
    return 2.0


@bpy.app.handlers.persistent
def _on_update(scene, depsgraph=None):
    """A domain made or changed (also by the add-on's own panels): the guard at once, before anything can Play."""
    if depsgraph is None or not available():
        return
    for u in depsgraph.updates:
        if isinstance(u.id, bpy.types.Object) and role(u.id) == "domain":
            s = u.id.fumaris
            if s.simulation_memory_auto or s.simulation_memory > memory_cap():
                bpy.app.timers.register(guard_all, first_interval=0.0)
            return


# --- tags ----------------------------------------------------------------------------------------------------------
def key_of(ob):
    r = role(ob)
    return {"emitter": "FLUID_FLOW", "collider": "FLUID_EFFECTOR"}.get(r)


def _view3d(context):
    for w in context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == "VIEW_3D":
                r = next((r for r in a.regions if r.type == "WINDOW"), None)
                if r is not None:
                    return {"window": w, "area": a, "region": r}
    return {}


def _keep_pages(context):
    """The add-on's set-ups switch every Properties editor to its own Physics panel a moment later; in Blenda that
    editor is the Attribute Manager, so its page is put back as it was."""
    had = []
    for w in context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == "PROPERTIES":
                had.append((a, a.spaces.active.context))

    def back():
        for a, c in had:
            try:
                if a.spaces.active.context != c:
                    a.spaces.active.context = c
                    a.tag_redraw()
            except (AttributeError, ReferenceError, RuntimeError, TypeError):
                pass
        return None
    for t in (0.1, 0.25, 0.5):                          # after the add-on's own switch (0.05 s, retried)
        bpy.app.timers.register(back, first_interval=t)


def _setup(context, ob, preset):
    """The add-on's own ready-made set-up round ob: a domain sized to it, with ob as its emitter."""
    _keep_pages(context)
    sel = list(context.selected_objects)
    for o in sel:
        o.select_set(False)
    ob.select_set(True)
    context.view_layer.objects.active = ob
    try:
        with context.temp_override(**_view3d(context), active_object=ob, selected_objects=[ob]):
            bpy.ops.fumaris.quick_setup(preset=preset, source_mode="SELECTED")
    finally:
        ob.select_set(True)
    guard_all()
    _fit_shell(ob)
    return domain_of(ob, context.scene)


def _fit_shell(ob):
    """The emitting shell no thicker than a quarter of the object: the set-ups' 30 cm shell round a 10 cm torch
    head made a flame ball as wide as a person."""
    s = settings(ob)
    size = max(ob.dimensions) if ob.type == "MESH" else 0.0
    if s is not None and size > 0.0 and hasattr(s, "mesh_emission_distance"):
        s.mesh_emission_distance = min(s.mesh_emission_distance, 0.25 * size)


def add(context, ob, key):
    r = ROLES.get(key)
    if r is None or ob.type != "MESH" or role(ob) not in ("none", r):
        return False
    if role(ob) == r and domain_of(ob, context.scene):
        return False
    have = domains(context.scene)
    if r == "emitter" and not have:
        return _setup(context, ob, "FIRE") is not None
    if not have:                                        # a collider with nothing to collide with yet
        ob.fumaris.smoke_object_type = r
        return True
    d = have[0]
    col = getattr(d.fumaris, f"{r}_collection", None)
    if col is None:
        col = bpy.data.collections.new(f"{d.name} {r.title()}s")
        col["b4d_auto"] = True                 # Blenda's own: never listed in the Object Manager (nothing_hidden.AUTO_COLL)
        (d.users_collection[0] if d.users_collection else context.scene.collection).children.link(col)
        setattr(d.fumaris, f"{r}_collection", col)
    if ob.name not in col.objects:
        col.objects.link(ob)
    ob.fumaris.smoke_object_type = r
    ob.fumaris.participant_enabled = True
    return True


def remove(context, ob, key):
    if key_of(ob) != key:
        return False
    d = domain_of(ob, context.scene)
    if d is not None:
        col = getattr(d.fumaris, f"{role(ob)}_collection", None)
        if col is not None and ob.name in col.objects and len(ob.users_collection) > 1:
            col.objects.unlink(ob)
    ob.fumaris.smoke_object_type = "none"
    return True


def apply_preset(context, ob, pid):
    """A Smoke & Fire preset on the GPU engine: the add-on's nearest ready-made set-up round ob."""
    if role(ob) == "emitter":
        remove(context, ob, "FLUID_FLOW")
    d = _setup(context, ob, PRESETS.get(pid, "FIRE"))
    if d is not None and pid == "fire_rocket_launch":
        f = ob.fumaris                                # exhaust blasts down, thick with smoke, and rolls along the ground
        f.velocity, f.emitter_smoke, f.emitter_fuel = (0.0, 0.0, -8.0), 1.0, 3.0
    ob["b4d_fluid_preset"] = pid
    return d


# --- the rows: Blenda's own names and words, each one of the add-on's settings ------------------------------------------
# (row id, label, type, the add-on's setting (or a function of the settings giving it), tooltip, options)
def _look(name):
    return lambda s: ("pyro_" if getattr(s, "shader_look", "") == "PYRO" else "shader_flame_") + name


ROWS = {
    "detail": ("Detail", "INT", "resolution",
               "How fine the smoke is: one cell is 32 / Detail meters across. Finer needs more memory and time "
               "(Fumaris: Resolution)", {"min": 8, "soft_max": 2048}),
    "memory": ("Memory (GB)", "FLOAT", "simulation_memory",
               "Graphics memory the smoke may use. Blenda keeps it at or under an eighth of this computer's memory "
               "so the computer stays responsive; finer smoke that does not fit is cut off (Fumaris: VRAM, with "
               "Auto VRAM always off)", {"min": 0.25, "soft_max": 8.0, "precision": 2}),
    "scene_frames": ("Use Scene Frames", "BOOL", "use_scene_frame_range",
                     "Simulate over the scene's frame range (Fumaris: Use Scene Frame Range)", {}),
    "start": ("Start Frame", "INT", "sim_start_frame", "The first simulated frame (Fumaris: Start)", {}),
    "end": ("End Frame", "INT", "sim_end_frame", "The last simulated frame (Fumaris: End)", {}),
    "speed": ("Speed", "FLOAT", "simulation_speed", "Slower or faster motion (Fumaris: Simulation Speed)",
              {"min": 0.0, "soft_max": 4.0}),
    "room": ("Air Space", "DIST", "air_margin",
             "How much still air is worked out round the smoke (Fumaris: Air Margin)", {"min": 0.0, "soft_max": 4.0}),
    "gravity": ("Gravity", "VEC", "gravity", "Which way is down, and how hard (Fumaris: Gravity)", {}),
    "heat_rise": ("Heat Rise", "FLOAT", "buoyancy_per_temp", "How strongly hot gas rises (Fumaris: Buoyancy "
                  "per Temperature)", {"min": 0.0, "soft_max": 20.0}),
    "smoke_weight": ("Smoke Weight", "FLOAT", "buoyancy_per_smoke", "How strongly thick smoke sinks (Fumaris: "
                     "Buoyancy per Smoke)", {"min": 0.0, "soft_max": 20.0}),
    "swirl": ("Swirl", "FLOAT", "vorticity", "Small curls in the smoke (Fumaris: Vorticity)",
              {"min": 0.0, "soft_max": 10.0}),
    "wind": ("Wind", "VEC", "wind", "Air blowing through the whole simulation (Fumaris: Wind)", {}),
    "fade": ("Fade", "FLOAT", "dissipation", "How fast smoke thins away (Fumaris: Dissipation)",
             {"min": 0.0, "soft_max": 1.0}),
    "flame_temp": ("Flame Temperature", "FLOAT", "flame_temperature", "How hot burning fuel gets, in kelvin "
                   "(Fumaris: Flame Temperature)", {"min": 0.0, "soft_max": 3500.0}),
    "expansion": ("Expansion", "FLOAT", "gas_expansion", "How much burning gas pushes outward (Fumaris: Gas "
                  "Expansion)", {"min": 0.0, "soft_max": 1.0}),
    "burn_time": ("Burn Time", "FLOAT", "burn_time", "How long fuel burns, in seconds (Fumaris: Burn Time)",
                  {"min": 0.0, "soft_max": 10.0}),
    "cooling": ("Cooling Time", "FLOAT", "cooling_time", "How long burnt gas glows before it cools to smoke, in "
                "seconds (Fumaris: Cooling Time)", {"min": 0.0, "soft_max": 10.0}),
    "fire_smoke": ("Smoke from Fire", "FLOAT", "smoke_per_burn", "How much smoke burning fuel leaves (Fumaris: "
                   "Smoke per Burn)", {"min": 0.0, "soft_max": 25.0}),
    "smoke_density": ("Smoke Density", "FLOAT", "shader_smoke_density", "How thick the smoke looks (Fumaris: "
                      "Smoke Density)", {"min": 0.0, "soft_max": 10.0}),
    "smoke_color": ("Smoke Color", "COLOR", "shader_smoke_color", "The smoke's color (Fumaris: Smoke Color)", {}),
    "brightness": ("Brightness", "FLOAT", _look("brightness"), "How much light the fire gives (Fumaris: Brightness)",
                   {"min": 0.0, "soft_max": 100.0}),
    "contrast": ("Contrast", "FLOAT", _look("contrast"), "How quickly the glow falls off as the gas cools (Fumaris: "
                 "Contrast)", {"min": 0.0, "soft_max": 2.0}),
    "flame_tint": ("Flame Tint", "COLOR", _look("flame_tint"), "Tints the fire's colors (Fumaris: Flame Tint)", {}),
    # the Fluid Flow tag (an emitter)
    "emitting": ("Emitting", "BOOL", "participant_enabled", "Gives off smoke and fire (Fumaris: Enabled)", {}),
    "mode": ("Mode", "ENUM", "mesh_emission_mode", "Fumaris: Mesh Emission",
             {"items": [("surface", "Surface", "From a shell round the surface, as thick as Thickness"),
                        ("volume", "Volume", "From inside the shape, inward from its surface by Thickness")]}),
    "thickness": ("Thickness", "DIST", "mesh_emission_distance", "How thick the emitting shell is (Fumaris: "
                  "Emission Distance)", {"min": 0.0, "soft_max": 5.0}),
    "density": ("Density", "FLOAT", "emitter_smoke", "How much smoke it gives off (Fumaris: Smoke)",
                {"min": 0.0, "soft_max": 5.0}),
    "color": ("Color", "COLOR", "emitter_color", "The color of the smoke it gives off (Fumaris: Smoke Color)", {}),
    "temperature": ("Temperature", "FLOAT", "emitter_temperature", "How much heat it gives off, which rises "
                    "(Fumaris: Temperature)", {"min": 0.0, "soft_max": 5.0}),
    "fuel": ("Fuel", "FLOAT", "emitter_fuel", "How much fuel it gives off, which burns into fire (Fumaris: Fuel)",
             {"min": 0.0, "soft_max": 5.0}),
    "normals": ("Along Normals", "FLOAT", "normal_velocity", "Speed out of the surface, in m/s (Fumaris: Normal "
                "Velocity)", {"soft_min": -25.0, "soft_max": 25.0}),
    "velocity": ("Velocity", "VEC", "velocity", "Speed and direction it gives what it emits (Fumaris: Emission "
                 "Velocity)", {}),
    # the Fluid Effector tag (a collider)
    "enabled": ("Enabled", "BOOL", "participant_enabled", "Pushes smoke aside (Fumaris: Enabled)", {}),
    "shape": ("Shape", "ENUM", "collider_type", "Fumaris: Collider Type",
              {"items": [("mesh", "Mesh", "Its own shape, as it moves and deforms"),
                         ("box", "Box", "A box round it (fastest)"),
                         ("sphere", "Sphere", "A ball round it")]}),
}
DOMAIN_TABS = [("SIM", "Simulation", ["detail", "memory", "scene_frames", "start", "end", "speed", "room",
                                      "gravity", "heat_rise", "smoke_weight", "swirl", "wind", "fade"]),
               ("FIRE", "Fire", ["flame_temp", "expansion", "burn_time", "cooling", "fire_smoke"]),
               ("LOOK", "Look", ["smoke_density", "smoke_color", "brightness", "contrast", "flame_tint"]),
               ("CACHE", "Cache", [])]
FLOW = ["emitting", "mode", "thickness", "density", "color", "temperature", "fuel", "normals", "velocity"]
COLLIDER = ["enabled", "shape"]


def _attr(rid, s):
    a = ROWS[rid][2]
    return a(s) if callable(a) else a


def supported(ob, rid):
    s = settings(ob)
    return s is not None and hasattr(s, _attr(rid, s))


def _getter(rid, default):
    def get(self):
        s = settings(self)
        if s is None:
            return default
        v = getattr(s, _attr(rid, s), default)
        if ROWS[rid][1] == "ENUM":
            ids = [i[0] for i in ROWS[rid][4]["items"]]
            return ids.index(v) if v in ids else 0
        return v
    return get


def _setter(rid):
    def set_(self, v):
        s = settings(self)
        if s is None or not hasattr(s, _attr(rid, s)):
            return
        if ROWS[rid][1] == "ENUM":
            v = ROWS[rid][4]["items"][v][0]
        if rid == "memory":
            v = min(v, memory_cap())
        setattr(s, _attr(rid, s), v)
    return set_


def _prop(rid):
    label, typ, _a, tip, opt = ROWS[rid]
    P, g, s = bpy.props, _getter, _setter(rid)
    if typ == "INT":
        return P.IntProperty(name=label, description=tip, get=g(rid, 0), set=s, **opt)
    if typ == "BOOL":
        return P.BoolProperty(name=label, description=tip, get=g(rid, False), set=s)
    if typ == "ENUM":
        return P.EnumProperty(name=label, description=tip, items=opt["items"], get=g(rid, 0), set=s)
    if typ == "COLOR":
        return P.FloatVectorProperty(name=label, description=tip, size=3, subtype="COLOR", min=0.0, soft_max=1.0,
                                     get=g(rid, (1.0, 1.0, 1.0)), set=s)
    if typ == "VEC":
        return P.FloatVectorProperty(name=label, description=tip, size=3, subtype="XYZ", get=g(rid, (0.0, 0.0, 0.0)),
                                     set=s)
    extra = {"subtype": "DISTANCE", "unit": "LENGTH"} if typ == "DIST" else {}
    return P.FloatProperty(name=label, description=tip, get=g(rid, 0.0), set=s, **opt, **extra)


def draw_rows(col, ob, rids):
    for rid in rids:
        if supported(ob, rid):
            col.prop(ob, "b4d_gs_" + rid, text=ROWS[rid][0])


# --- pages ---------------------------------------------------------------------------------------------------------
def page_tag(col, ob, key):
    if key == "FLUID_EFFECTOR":
        draw_rows(col, ob, COLLIDER)
    else:
        draw_rows(col, ob, FLOW)
    d = domain_of(ob)
    col.separator()
    col.label(text=("Fluid Domain: " + d.name) if d else "No Fluid Domain: it simulates nowhere",
              icon="CHECKMARK" if d else "ERROR")


def _domain_page(col, ob, tab):
    if settings(ob) is None:
        col.label(text="The GPU smoke engine is not turned on", icon="ERROR")
        return
    rows = dict((t, r) for t, _l, r in DOMAIN_TABS)[tab]
    if tab == "SIM":
        s = ob.fumaris
        col.label(text=f"Cell size: {32.0 / max(s.resolution, 1) * 100:.1f} cm")
        draw_rows(col, ob, rows[:2])
        col.label(text=f"At most {memory_cap():g} GB on this computer", icon="INFO")
        rows = rows[2:]
        draw_rows(col, ob, ["scene_frames"])
        if not s.use_scene_frame_range:
            draw_rows(col, ob, ["start", "end"])
        rows = rows[3:]
    draw_rows(col, ob, rows)
    if tab in ("SIM", "CACHE"):
        draw_play_bake(col, ob)


def draw_play_bake(col, ob):
    s = ob.fumaris
    col.separator()
    r = col.row(align=True)
    r.operator("blenda4d.gpu_smoke_play", text="Play / Pause", icon="PLAY").name = ob.name
    r.operator("blenda4d.gpu_smoke_play", text="Stop", icon="SNAP_FACE").stop = True
    state = getattr(s, "simulation_state", "idle")
    baked = getattr(s, "baked_frames", 0)
    if state == "baking" or (state == "baked" and baked):
        lo, hi = s.sim_start_frame, s.sim_end_frame
        if s.use_scene_frame_range:
            lo, hi = bpy.context.scene.frame_start, bpy.context.scene.frame_end
        total = max(hi - lo + 1, 1)
        col.progress(factor=min(baked / total, 1.0), type="BAR",
                     text=f"{'Baking' if state == 'baking' else 'Baked'}: {baked} of {total} frames")
    r = col.row()
    r.operator("blenda4d.gpu_smoke_bake", text="Bake", icon="RENDER_ANIMATION").name = ob.name


def _page_maker(tab):
    return lambda col, ob: _domain_page(col, ob, tab)


def draw_engine(col, scene):
    """Project Settings > Simulation > Fluid: which engine new smoke and fire uses (shown only with the add-on)."""
    if not available():
        return
    col.prop(scene, "b4d_smoke_engine", text="Smoke & Fire Engine")
    for d in domains(scene):
        col.separator()
        col.label(text=f"{d.name} (Smoke & Fire, GPU)", icon="VOLUME_DATA")
        draw_rows(col, d, ["detail", "memory"])
        draw_play_bake(col, d)


# --- Play and Bake -------------------------------------------------------------------------------------------------
def _stop_preview():
    try:
        ctx = _view3d(bpy.context)
        with bpy.context.temp_override(**ctx):
            if bpy.ops.fumaris.preview_stop.poll():
                bpy.ops.fumaris.preview_stop()
    except (RuntimeError, AttributeError, TypeError):
        pass


def play(context, d):
    guard_all()
    context.scene.fumaris_preview_domain = d
    with context.temp_override(**_view3d(context)):
        if bpy.ops.fumaris.preview_toggle.poll():
            bpy.ops.fumaris.preview_toggle()
            return True
    return False


class BLENDA4D_OT_gpu_smoke_play(bpy.types.Operator):
    """Play or pause the smoke and fire live in the viewport (Fumaris: live preview). Blender's own playback is not
    run with it"""
    bl_idname = "blenda4d.gpu_smoke_play"
    bl_label = "Play Smoke & Fire"
    name: bpy.props.StringProperty(options={"SKIP_SAVE"})
    stop: bpy.props.BoolProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        if not available():
            return {"CANCELLED"}
        if self.stop:
            _stop_preview()
            return {"FINISHED"}
        d = bpy.data.objects.get(self.name)
        if d is None or not is_domain(d):
            return {"CANCELLED"}
        return {"FINISHED"} if play(context, d) else {"CANCELLED"}


class BLENDA4D_OT_gpu_smoke_bake(bpy.types.Operator):
    """Work out every frame and write it to disk, for Cycles and EEVEE renders (Fumaris: Bake, OpenVDB files)"""
    bl_idname = "blenda4d.gpu_smoke_bake"
    bl_label = "Bake Smoke & Fire"
    name: bpy.props.StringProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        d = bpy.data.objects.get(self.name)
        if not available() or d is None or not is_domain(d):
            return {"CANCELLED"}
        guard_all()
        context.scene.fumaris_preview_domain = d
        for o in context.selected_objects:
            o.select_set(False)
        d.select_set(True)
        context.view_layer.objects.active = d
        with context.temp_override(**_view3d(context), active_object=d, object=d):
            bpy.ops.fumaris.bake("INVOKE_DEFAULT")
        return {"FINISHED"}


@bpy.app.handlers.persistent
def _on_play(scene, depsgraph=None):
    """Blenda's Play with a GPU smoke domain in the scene: the add-on's live preview plays instead of Blender's own
    playback (the two must not run together)."""
    if not available():
        return
    ds = [d for d in domains(scene) if getattr(d.fumaris, "emitter_collection", None) is not None]
    if not ds:
        return

    def swap(d=ds[0].name):
        ctx = _view3d(bpy.context)
        try:
            with bpy.context.temp_override(**ctx):
                bpy.ops.screen.animation_cancel(restore_frame=False)
            ob = bpy.data.objects.get(d)
            if ob is not None:
                play(bpy.context, ob)
        except (RuntimeError, TypeError):
            pass
        return None
    bpy.app.timers.register(swap, first_interval=0.0)


# The add-on's own buttons in the 3D view's and timeline's headers: not shown in Blenda (its Play is Blenda's Play),
# put back when Blenda is turned off.
_HEADERS = ("VIEW3D_HT_header", "DOPESHEET_HT_header")
_hidden = []


def _hide_headers():
    for h in _HEADERS:
        cls = getattr(bpy.types, h, None)
        funcs = cls._dyn_ui_initialize() if cls is not None else []
        for f in list(funcs):
            if "fumaris" in getattr(f, "__module__", "").lower():
                funcs.remove(f)
                _hidden.append((h, f))


def _show_headers():
    while _hidden:
        h, f = _hidden.pop()
        cls = getattr(bpy.types, h, None)
        if cls is not None and f not in cls._dyn_ui_initialize():
            cls.append(f)


def _resolve(ob):
    return KIND if is_domain(ob) else None


classes = (BLENDA4D_OT_gpu_smoke_play, BLENDA4D_OT_gpu_smoke_bake)


def register():
    from . import kinds
    for c in classes:
        bpy.utils.register_class(c)
    for rid in ROWS:
        setattr(bpy.types.Object, "b4d_gs_" + rid, _prop(rid))
    bpy.types.Scene.b4d_smoke_engine = bpy.props.EnumProperty(
        name="Smoke & Fire Engine", default="GPU",
        items=[("GPU", "Fast (GPU)", "Smoke and fire worked out on the graphics card, live in the viewport as it "
                                     "plays (the Fumaris add-on, which is installed)"),
               ("BLENDER", "Blender", "Blender's own fluid simulation (Mantaflow)")],
        description="Which engine new smoke and fire uses. Liquids always use Blender's own")
    kinds.add(KIND, "Fluid Domain", "VOLUME_DATA", tabs=[("GS_" + t, l) for t, l, _r in DOMAIN_TABS],
              pages={"GS_" + t: _page_maker(t) for t, _l, _r in DOMAIN_TABS},
              titles={"GS_" + t: l for t, l, _r in DOMAIN_TABS},
              describe="Where the GPU smoke and fire is worked out (a Fumaris domain)", own_tabs_only=False)
    kinds.resolver(_resolve)
    if _on_update not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_update)
    pre = getattr(bpy.app.handlers, "animation_playback_pre", None)
    if pre is not None and _on_play not in pre:
        pre.append(_on_play)
    if available():
        _hide_headers()
    if not bpy.app.timers.is_registered(_watch):
        bpy.app.timers.register(_watch, first_interval=2.0, persistent=True)


def unregister():
    from . import kinds
    if bpy.app.timers.is_registered(_watch):
        bpy.app.timers.unregister(_watch)
    _show_headers()
    pre = getattr(bpy.app.handlers, "animation_playback_pre", None)
    if pre is not None and _on_play in pre:
        pre.remove(_on_play)
    if _on_update in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_update)
    if _resolve in kinds.RESOLVERS:
        kinds.RESOLVERS.remove(_resolve)
    kinds.KINDS.pop(KIND, None)
    for rid in ROWS:
        if hasattr(bpy.types.Object, "b4d_gs_" + rid):
            delattr(bpy.types.Object, "b4d_gs_" + rid)
    if hasattr(bpy.types.Scene, "b4d_smoke_engine"):
        del bpy.types.Scene.b4d_smoke_engine
    for c in reversed(classes):
        bpy.utils.unregister_class(c)

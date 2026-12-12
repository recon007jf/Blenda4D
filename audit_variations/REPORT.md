# Variations leak audit (Dec 9, 2026)

Tested against the working tree as it stood (uncommitted `_born` fix in `variations.py` and `_watch_inputs` in
`generators.py` included). No file under `blenda4d/` was changed.

**Result before the fixes: 4 leaks inside Blenda, 2 more in Render Queue renders, and 1 design question.** The fourth Blenda leak
(case 41) came out of the stand-in property check added on the tutorial session's request (see "Stand-in properties"
below). Every other case passed at all 17 checkpoints, both before and after save and reopen.

## After the fixes (Dec 9, 2026, fix round)

Every case now passes in a real, windowed Blender 5.2: all 13 checkpoint visits are 34 of 34, before and after save and
reopen. All four Render Queue renders are pixel-identical to Blenda's own (mean difference 0.0). The stand-in check finds
no unexpected stand-in (146,602 runtime paths checked over 137 kinds), and the Record round trip passes all 12 checks.
Results: `results/results.json`, `results/run8.log`, `results/proxy.json`, `results/proxy_roundtrip.json`.

The run used a scratch copy of the repo. It held my changes and the **committed** versions of `generators.py`,
`moclone_nodes.py`, `primitives.py` and `collapse.py`. The tutorial session's uncommitted `generators.py` (the new
`b4d_kids_mat`) stops a Cloner from being made at all: `TypeError: only floats, ints, booleans and dicts are allowed
in ID property arrays` (`generators.py:279`, `_kids_mat` stores a list mixing ints and a material name). That is
theirs to fix. I did not touch it.

| # | Case | Before | After | What changed |
|---|---|---|---|---|
| 8 | Delete an object in a variation | FAIL (design question) | PASS, as C4D | Not a leak. Maxon's Take Manager help: the Main take holds "the element's relations to one another", takes "only vary properties of existing elements", and new elements always go to the Main take. Deleting is a change to the scene, not a property of a take. Code unchanged; the audit now expects it. |
| 24 | Parent an object under a Cloner in a variation | FAIL | PASS, as C4D | Not a leak, for the same reason: in C4D, hierarchies belong to the Main take. Code unchanged; documented. If per-variation parenting is wanted anyway, it can be added as an `@parent` path (parent plus parent-inverse matrix). |
| 29 | Edit Final's resolution in B, which shares Final with Default | FAIL | PASS, as C4D | Not a leak. In C4D a take is given a render setting (or inherits one). The render setting itself is one item, shared by every take that picks it, so editing it edits it for all of them. Code unchanged; documented. For a different resolution, a variation picks a different render setting (case 26). |
| 36 | Switch with several objects selected | FAIL | **PASS** | `variations.write()` now sets Enabled through `_enabled_write()`, which writes the one object only. The check's setter spreads a selected object's value to every selected object; switching no longer goes through that. |
| 38 | Render Queue: Enabled changes in a variation | FAIL | **PASS** | Same `_enabled_write()`: it works where Enabled is not registered (the worker), so the box A switched off stays off and the cube born in A renders. Also, `render_queue_job.py` now runs a new `inputs_follow()` after activating a variation. It does the last step of `generators.sync_nodes`: a Cloner that the variation switched on hides its input from renders, so Logo2 no longer renders twice in A and C. |
| 39 | Render Queue: a variation's own render setting | FAIL | **PASS** | `render_queue_job.render()` registers Render Settings before activating the variation, so the variation's Preview is loaded (A and C now render at 120 px). |
| 41 | Scale with Transform left out of Record | FAIL | **PASS** | Stand-ins are no longer recorded, so the scale applies everywhere, as it should. |
| 42 | No stand-in recorded | FAIL (45 recorded) | **PASS** (0 unexpected) | New `STAND_INS` set in `variations.py`, skipped in `_simple()` and in material-tag reading. The real settings are kept instead. `pass_index`, the four ray `visible_*` switches and `show_only_shape_key` were added to `OBJECT_PROPS`. A fluid modifier's domain, flow and effector settings are now kept. Texture space is no longer kept while Blender computes it (`use_auto_texspace`). |
| all others | | PASS | PASS | |

Twelve stand-ins are still kept, on purpose. `proxy_audit.py` lists them as `KEEP` and fails on any other:
- the Visibility checks: Enabled and the two dots;
- stand-ins whose value lives only behind the field, read the same every time, and whose setter rebuilds something:
  Stop Deformers and Stop Generators, Fractal Type, the Nebula shape, Camera Guides, Deformer Interpolation, and a
  spline's type, closed and points.

---

# Before the fixes (the original audit)

## How it was tested

- `leak_audit.py` ran in a **real, windowed Blender 5.2** (`/Applications/Blender 5.2.app`, `--factory-startup`,
  scratch `BLENDER_USER_CONFIG`, scratch `B4D_RQ_DIR`). Blenda 4D was registered from this repo's working tree, the
  same way `tools/tests/variations_ui.py` does it. Joseph's Blenda was not running and was never touched. Only my own
  PIDs were used.
- Objects were made with Blenda's own operators: `add_primitive`, `add_kind` for Cloner and MoText, and Blender's
  light, camera, duplicate and delete operators. Variations were made and switched with `blenda4d.var_new` and
  `blenda4d.var_switch`, the operators the Variations tab's buttons run.
- Each step ran on a timer, so the depsgraph handler and the 0.15 s sweep timer fired between edits, as they do in the
  app.
- Settings were set through RNA: the same property and the same update callback an Attribute Manager field drives.
  They were not set by simulated mouse drags.
- Order of the run:
  1. Setup in Default.
  2. **A**: every change below, made while A was active.
  3. **B**: a sibling under Default, with its own changes.
  4. **C**: a child of A ("New Variation with Child"), with its own changes.
  5. An edit to A after C existed.
  6. Switches Default → A → B → A → Default → C → Default.
  7. Save, reopen, then Default, A, B, C and Default again.
  8. In-app renders of each variation.
  9. Render Queue: "Add Current Scene with All Variations", then Start.
  10. Switching with two objects selected.
- Results: `results/results.json` (every checkpoint, expected against got) and `results/run3.log`. Renders are in
  `results/renders/` and screenshots in `results/shots/`.
- `worker_replica.py` is a headless check (`-b`). It only reproduces the Render Queue's own worker, which runs
  headless, so it shows why that worker gets things wrong.

## Results table

"Checkpoints" means all 17 visits: right after the edits, as created, five round-trip switches, two Default visits,
and five visits after reopen.

| # | Case (change made while a non-Default variation was active) | Result | Where it failed |
|---|---|---|---|
| 1 | Create a primitive (cube) in A: on in A and C, off in Default and B | PASS | |
| 2 | Create a Cloner in A | PASS | (it has no children, so it has no geometry anywhere: test artefact, not a leak) |
| 3 | Create a MoText in A | PASS | |
| 4 | Create a light in A | PASS | |
| 5 | Create a camera in A | PASS | |
| 6 | Duplicate an object in A: the copy is A's only, the original stays on in Default | PASS | |
| 7 | Make a Cloner in A around an existing object (Logo2): Logo2 stays plain and in place in Default and B | PASS | |
| 8 | **Delete an object in A** | **FAIL** (by design, as C4D: see below) | Gone from Default, B and C |
| 9 | Cloner Mode (Linear → Radial) in the Attribute Manager | PASS | |
| 10 | Cloner Count 3 → 7 | PASS | |
| 11 | Cloner Position | PASS | |
| 12 | Cloner Scale | PASS | |
| 13 | Cloner result in the viewport (evaluated clones) follows the variation | PASS | |
| 14 | Move, rotate and scale an object | PASS | |
| 15 | Move a light (by setting location) | PASS | |
| 16 | Move a light with the Move operator, undo once, move again | PASS | |
| 17 | Light energy | PASS | |
| 18 | Light colour | PASS | |
| 19 | Assign another existing material | PASS | |
| 20 | Assign a material created in A | PASS | |
| 21 | Change a material's colour (node Base Color) | PASS | |
| 22 | Switch an object off (Enabled check) | PASS | |
| 23 | Hide from renders with the visibility dot | PASS | |
| 24 | **Parent an object under a generator (Cloner) in A** | **FAIL** | Parent shows in Default, B and C, and after reopen |
| 25 | Active camera per variation | PASS | |
| 26 | Render setting picked per variation (A uses Preview) | PASS | |
| 27 | Frame range (frame_end) per variation | PASS | |
| 28 | Edit a value inside the render setting A uses (Preview's resolution) | PASS | |
| 29 | **Edit a value inside the render setting B shares with Default (Final's resolution)** | **FAIL** | Default shows B's 140 instead of 160 |
| 30 | Child C inherits everything of A when made | PASS | |
| 31 | C's own changes (scale, light colour) override A's | PASS | |
| 32 | A is edited after C exists: C shows A's new value | PASS | |
| 33 | B (a sibling) shows nothing of A | PASS (except the leaks in 8, 24 and 29) | |
| 34 | Switch away and back: Default → A → B → A → Default → C | PASS (except 8, 24 and 29) | |
| 35 | Save and reopen: each variation shows its own changes | PASS (except 8, 24 and 29) | |
| 36 | **Switch variations with several objects selected** | **FAIL** | Another selected object's Enabled check is overwritten |
| 37 | Render Queue: Default and B render what Blenda shows | PASS | Pixel-identical (mean difference 0.0) |
| 38 | **Render Queue: Enabled changes (on or off) in a variation** | **FAIL** | A and C render the box A switched off, and leave out the cube made in A |
| 39 | **Render Queue: a variation's own render setting** | **FAIL** | A and C render at Final's 140 px wide, not Preview's 120 |
| 40 | Render Queue: a variation's camera | PASS | A and C render through CamB |
| 41 | **Scale or rotate with Position/Rotation/Scale left out of Record** | **FAIL** | Stand-ins record the scale anyway: Default shows (1, 1, 1), not the (1, 1, 3) that should apply everywhere |
| 42 | **No stand-in (get/set) property is recorded as a change** | **FAIL** | 45 stand-ins are recorded, besides the three that are meant to be (Enabled and the two dots) |
| 43 | Remove from Variation of a real setting whose stand-in was recorded with it (scale, rotation, text size and align, camera tint opacity) | PASS | The setting goes back to Default's value |

The light leak the tutorial session suspected ("a light moved in one variation appears in Default") **did not
reproduce**. Moving a light through its location, through the Move operator, and with an undo in between all stayed in
A (cases 15 and 16). If it shows up again, two things here could look like it: case 24, if the light was parented under
a generator, and case 36, if it was selected with other objects.

## The failures

### 24. Parenting under a generator shows in every variation (by design, as C4D)

  **By design, as C4D (decided Dec 9: follow Maxon's official docs).** Maxon's Take Manager help
  (https://help.maxon.net/c4d/en-us/Content/html/54507.html) says the Main take holds "the element's relations to one
  another (allocations, hierarchies, etc.)", takes "only vary properties of existing elements", and "all new elements
  or models will always be placed in the Main take". A parent is a hierarchy, so it is the scene's own.

- **Steps:**
  1. In Default, make a Cloner (ClonerD) and a cube, Box2, outside it.
  2. Make variation A and keep it active.
  3. Parent Box2 under ClonerD, keeping its world position. This is what a drag onto the Cloner in the Object Manager
     does.
  4. Switch to Default, then to B, then save and reopen.
- **Expected:** in Default and B, Box2 is not under ClonerD. Only A (and its child C) has it there.
- **Got:** Box2 is under ClonerD in every variation, before and after reopen (`Box2.parent = ClonerD` at all 8
  Default and B checkpoints). It only looked right because ClonerD sits at the origin. Once the Cloner is moved, or
  clones its children, Box2 is moved or cloned in Default too.
- **Cause:**
  - `variations.py:30`: `OBJECT_PROPS = ("location", "rotation_euler", "scale", ...)` has no `parent` (and no
    `matrix_parent_inverse`).
  - `paths_of()` (`variations.py:649-650`) therefore never puts the parent in a snapshot, so `_record()` (1150) never
    sees it change, and `activate()` (839-849) never puts it back.
  - The parent is a pointer to an Object, which `plain()` (207-209) could store as `{"id": ...}`. It is simply not
    listed.
  - Restoring it also needs the world matrix kept, or the child jumps.

### 29. Editing a render setting that a variation shares with Default changes it for Default too (by design, as C4D)

  **By design, as C4D.** The same help page gives each take a render setting (its Render Settings column, or
  Inherit From Parent). It says nothing of overriding values inside a render setting per take, so a render setting
  is one item shared by every take that picks it. For a different resolution, a variation picks its own render
  setting (case 26).

- **Steps:**
  1. Default uses the render setting Final (160 px wide).
  2. Make variation B. It picks no render setting of its own, so it uses Final.
  3. In B, set the resolution width to 140.
  4. Switch to Default.
- **Expected:** Default shows 160, and B shows 140.
- **Got:** Default shows 140 at every checkpoint and after reopen. A, which uses its own Preview setting, did not leak
  (case 28).
- **Cause:**
  - Only *which* render setting a variation uses is kept: `v.render`, recorded at `variations.py:1264-1266` and applied
    by `_apply_render()` (818-824).
  - The values inside a render setting are not settings a variation can keep. For a Scene, `paths_of()` returns only
    `SCENE_PROPS = ("frame_start", "frame_end", "world")` plus `SCENE_PATHS` (`variations.py:31-32, 693-696`), and
    nothing covers `scene.render.*` or the `b4d_rsets` values.
  - With Record Changes on, the edit is not even listed as a change, so nothing tells the user it went to every
    variation.
  - Correction (fix round): an earlier draft said C4D's Takes override render-setting parameters per take. Maxon's
    Take Manager help does not say that. It says each take is given a render setting (or inherits its parent's),
    so a render setting is one shared item. See "After the fixes" above.

### 36. Switching with several objects selected overwrites the others' Enabled check

- **Steps:**
  1. In Default, switch S2 off. S1 is on.
  2. In A, switch S1 off. Switch to Default.
  3. Select S1 and S2, then click A's switch, then Default's switch.
- **Expected:** S2 stays off in every variation, because nothing ever changed it.
- **Got:** after switching back to Default with both selected, S2 is **on** in Default (`[True, True, True, True]`).
  Switching to A set S2 to S1's value in A (off), and switching to Default set S2 to S1's value there (on). Nothing is
  recorded, so the change is permanent and silent.
- **Cause:**
  - `activate()` (`variations.py:839-849`) puts back S1's Enabled through `write()`, which runs `setattr(ob,
    "b4d_enabled", ...)` at `variations.py:342`.
  - That setter is `managers._enabled_set` (`managers.py:2256-2264`). When the object is selected, it sets the **same
    value on every selected object**, so a click on a check in the Object Manager acts on the whole selection.
  - `activate()` writes inside `_quiet`, but the setter does not look at `_quiet`, and `activate()` does not clear or
    guard the selection.
  - The same write path runs in `remove_change()` (`variations.py:1091-1096`). A newly made object is selected when
    the user switches away, which is the common case, so this is easy to hit.

### 38. Render Queue renders ignore Enabled changes in variations

- **Steps:**
  1. Make variation A. In it, make a cube (on in A only) and switch an existing Box off.
  2. Save while Default is shown.
  3. In the Render Queue, run Add Current Scene with All Variations, then Start.
- **Expected:** A's queued render matches what Blenda renders for A: the new cube shown, the Box gone.
- **Got:** A's and C's queued renders show the Box and leave out the new cube. They show Default's Enabled states. See
  `results/renders/app_vs_queue_A_C.png`: in-app A, then queued A, then in-app C, then queued C.
- **Cause:**
  - The queue's worker (`render_queue_job.py:54-68, 114-116, 202-205`) registers only `variations` and
    `render_settings`.
  - `b4d_enabled` is defined in `managers.register()` (`managers.py:2509`), so in the worker the property does not
    exist.
  - `variations.write()` then fails in its `setattr` and swallows the error (`variations.py:342-344`, `except (...
    AttributeError ...): return False`), so nothing reports it.
  - Proof from `worker_replica.py` on the saved file: `has b4d_enabled prop: False`, and `write b4d_enabled -> False`.
    After `activate(A)`, `Box._b4d_enabled` stays True and `NewPrim._b4d_enabled` stays False.
  - This hits every object made in a variation, because `_born()` (`variations.py:1171-1184`) keeps them apart with
    `b4d_enabled` alone. It is the exact case from Tutorial 3: a Cloner added in one look is never seen in that look's
    queue render.
  - The visibility dots (case 23) survive, because they also record the plain `hide_render`.

### 39. Render Queue renders ignore a variation's own render setting

- **Steps:** A uses the render setting Preview (120 px wide). Do the same queue steps as in 38.
- **Expected:** A's queued render is 120 px wide, as in Blenda.
- **Got:** A's and C's queued renders are 140 px wide, using Final.
- **Cause:**
  - In `render_queue_job.render()` (`render_queue_job.py:202-208`), `var.activate(scene, uid)` runs **before**
    `render_sets()` registers `render_settings`.
  - So `_apply_render()` (`variations.py:819-821`) finds no `b4d_rsets` and returns without doing anything.
  - The job's `rset` is −1 ("follow the variation"), so line 207 loads nothing either.
  - The probe gets it right (it registers `render_settings` first, at line 166), so the queue *lists* Preview for A but
    renders Final.
  - The camera is set directly by `activate`, so it does come through (case 40).

## Stand-in properties (cases 41 to 43)

The tutorial session asked for this check. It had found that the Attribute Manager's slider stand-ins (`b4d_fill_*`)
were recorded and wrote a stale 0 into a light's energy. That fix is now in commit d86623a, which this check ran
against.

A stand-in is a Python property declared with `get=`/`set=`. It keeps no value of its own: it reads and writes another
setting.

**How it was checked:**
- `proxy_audit.py` ran in a real, windowed Blender 5.2. It made one object of every kind Blenda can create: 137 kinds
  and primitives, plus lights, a camera, a curve and a text.
- It then took every path `paths_of()` returns: 152,972 Python-defined paths across all items.
- It matched those against every property declared with `get=`/`set=` in `blenda4d/`, read from the source with
  `ast`.
- A second pass caught properties defined inside dicts and `setattr` calls: `b4d_def_*`, `b4d_offset_*`, the spline
  group and the nebula star rows.
- Results are in `results/proxy.json`.
- `proxy_roundtrip.py` then tested the risky ones in a real Blender (`results/proxy_roundtrip.json`).

**Recorded stand-ins, beyond Enabled and the two visibility dots:**

| Stand-in | Reads and writes | Where | Recorded on |
|---|---|---|---|
| `b4d_fractal_size` | `max(scale) * 2` → uniform `scale` | `fractal_presets.py:1546-1549` | **every object** |
| `b4d_def_grid` | `scale / SCALE` → `scale` | `deformers.py:463-468, 511` | **every object** |
| `b4d_text_plane` | nearest plane to `rotation_euler` → an exact plane rotation | `texts.py:126-133, 153` | **every object** |
| `b4d_def_interp` | a lattice's interpolation | `deformers.py:471` | every object |
| `b4d_voxel_size`, `b4d_flow_density/temp/fuel`, `b4d_liquid_mode`, `b4d_flow_mode/add` | fluid modifier settings | `fluids.py:1225-1246` | every object |
| `b4d_fractal_type`, `b4d_neb_shape_pick`, `b4d_neb_star_*` (4) | the fractal or nebula setup, the star modifier's inputs | `fractal_presets.py:1546`, `nebula_presets.py:755-797` | every object |
| `b4d_sculpt_freeze`, `b4d_vc_picked` | sculpt freeze, the Volume Builder's picked row | `tag_pages.py:326`, `volumes.py:192` | every object |
| `b4d_xtag.*` (16: `comp_rays`, `comp_buffer`, `comp_buffer_id`, `stop_def/gen`, `bool_hide/quality`, `vib_*_amp_y`, `mcam_*_amp_y`, `path_axis`, `pc_play`, `mg_play`, `pm_mode`) | ray visibility, `pass_index`, modifiers, Y-up copies of other tag values, a constraint's axis, cache playback | `more_tags.py:1360-1430` | every object |
| `b4d_align`, `b4d_height` | `align_x`, `size` (both also recorded themselves) | `texts.py:110-123, 139-140` | text data |
| `b4d_guides`, `b4d_tint_on`, `b4d_tint_opacity`, `b4d_offset_x/y` | camera guides, `show_passepartout`, `passepartout_alpha`, `shift_x/y` (also recorded themselves) | `cameras.py:196-202`, `camview.py:223-226` | camera data |
| spline `closed`, `points`, `type` | the spline object's own settings | `splines.py:664` | spline objects |

Why they get in:
- For objects, `paths_of()` takes every `b4d_*` property with `_simple(idb, "", out, 1, own_only=True)`
  (`variations.py:654`).
- For light, camera and curve data it takes every property with `_simple(idb, "", out, 1)` (`variations.py:701`).
- `_simple()` (`variations.py:611-632`) leaves out only `SKIP`, `is_*`, `bl_*` and, since d86623a, `b4d_fill_*`. It
  never asks whether a property has a getter.
- Because the object-level stand-ins are registered on `bpy.types.Object`, every object carries them, whether or not
  it is a fractal, a lattice, a text or a fluid.

**What breaks (measured):**
- **41. Record filter bypassed.**
  - Steps: in A, untick Position, Rotation, Scale under Record. Scale a cube to (1, 1, 3). Switch to Default.
  - Expected: (1, 1, 3) in every variation, because scaling is not recorded.
  - Got: A recorded `b4d_def_grid` and `b4d_fractal_size`, filed under SETTINGS by `category()` (`variations.py:1676-1688`).
    Default shows (1, 1, 1), so the scale became A's own anyway.
  - `b4d_text_plane` does the same for rotation. Its setter snaps the rotation to an exact plane, so a variation
    holding only that key cannot keep an 80° turn.
- **42. Stand-ins recorded at all.**
  - Scaling a plain cube records `scale`, `b4d_def_grid` and `b4d_fractal_size`.
  - Rotating it records `b4d_text_plane` too.
  - A text's size and alignment record `b4d_height`, `b4d_align`, `texspace_location` and `texspace_size` as well.
  - The camera tint records `b4d_tint_opacity` as well.
  - Each extra key is a row in the Variations change list (a cube showing "Size" and "Grid Size" changes). Each one is
    written back on every switch, so it is the same set-up that gave the stale energy. Here every extra key holds the
    same value as its real setting, so no wrong value was measured.
  - The keys sort `b4d_…` before `location`/`rotation_euler`/`scale`/`size`, but `align_x` sorts *before* `b4d_align`.
    So for text alignment the stand-in is written last and wins. If the two ever disagree, the stand-in's value is the
    one shown.
- **43. Remove from Variation still works.** Removing only the real setting (scale, rotation, text size and align,
  camera tint opacity) brought back Default's value in every case tested.

**Cause in `variations.py`:** `_simple()` (611-632), with its callers at 654 and 701, records Python properties that
have a getter. A Python property's `bl_rna` entry does not say whether it has one, so the code cannot tell them apart
today.

Not tested: `_tags_read()` (264) also puts the Material tag's `tiles_u`/`tiles_v` into an object's Materials value.
Both are get/set stand-ins (`material_tag.py:396-398`).

### 8. Deleting an object while a variation is active deletes it from every variation (by design, as C4D)

  **By design, as C4D (decided Dec 9: follow Maxon's official docs).** Maxon's Take Manager help
  (https://help.maxon.net/c4d/en-us/Content/html/54507.html) says the Main take holds "the element's relations to one
  another (allocations, hierarchies, etc.)", takes "only vary properties of existing elements", and "all new elements
  or models will always be placed in the Main take". Deleting changes which elements exist, which belongs to the Main take.

- **Steps:** in A, delete the object DelMe. Switch to Default or B.
- **Expected** (by this audit's definition of a leak): DelMe is still there in Default and B.
- **Got:** it is gone from every variation, and its stored changes point at nothing.
- **Cause:** Variations only keep settings of items that exist. `sweep()` and `_on_update()`
  (`variations.py:1201-1210, 1246-1259`) only look at items still in `bpy.data`, and nothing records a removal.
- **Decision:** kept as is, following Maxon's docs.

## Not covered

- Attribute Manager edits were made through RNA (the same property and callback), not by simulated mouse drags on the
  field.
- The viewport refresh after a Cloner edit was checked in the evaluated depsgraph, which follows every variation
  (case 13). Only a few screenshots were looked at (`results/shots/`); they were not judged frame by frame.
- Animation per variation (`variations_anim_engine.py` covers it) and Remove from Variation were not part of this
  audit.

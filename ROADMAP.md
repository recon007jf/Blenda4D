# Roadmap

What Blenda 4D does not do yet. Pick an item, read AGENTS.md, open a pull request. Each feature module lives in its
own file under `blenda4d/` and plugs in through `kinds.py`, so most items touch one file.

## Next up
1. **Cloning tools (MoClone)**, the rest (`moclone*.py`): the Cloner, Matrix, Fracture, Voronoi Fracture, MoText,
   MoExtrude, PolyFX, MoSpline, Tracer and MoInstance are in, with the first seven effectors plus Formula, Inheritance,
   Push Apart, ReEffector, Sound, Spline, Volume and Group, nine fields, clone physics, the field tags, and the Blend
   and Sort clone modes with Modify Clone on the effectors (`moclone_modify.py`).
   Still to come: more field layers (the stack, blend modes, Remap, Curve, Step and Time are in,
   `moclone_field_layers.py`): Delay, Decay and Freeze, which remember earlier frames, and the stack in the field tags'
   lists, which still take the strongest field; Weight Paint and the Selection tool for clones; a cache for the Matrix,
   Fracture and the other MoClone generators (the Cloner's Cache is in, `moclone_cache.py`); Multi Shader modes that
   follow a field or Modify Clone (the Multi Shader is in, `moclone_multishader.py`, dealing materials by Iterate,
   Random or Along); more than one of each field tag per object; a random Modify Clone per clone from the Random
   effector (today every effector moves the value by its strength alone).

## Timeline (`timeline.py`, `timeline_edit.py`, `timeline_pages.py`, `timeline_keys.py`)
The transport row, the Dope Sheet and F-Curves above it, framing all, selected or current keys, the Key and Track
pages, and the Keys section on any animated setting's right-click menu (previous / next key, show track, delete keys)
are in. Still to come:
- Shortcuts that jump to or delete a setting's keys while the mouse is over it, without opening the menu.
- A UI test that clicks the Keys section's items: simulated arrow keys do not move through Blender's pop-up menus, so
  `tools/tests/timeline_keys_ui.py` right-clicks the real field, then runs the items the menu builds for it.

## Splines (`splines.py`)
- Our own point-editing tools (Blender's curve edit mode and Pen stand in today).
- More ways to space the points along a curve (only even spacing today).
- More shapes, and gears with shaped teeth.

## Generators (`generators.py`)
- More Sweep options: guide curves, scale and twist along the path, finer UV control.
- More Loft and Extrude options, including bevels on text.
- More cap and bevel shapes for the spline generators.
- More Symmetry, Boolean, Array, Instance and Connect options.
- Quad remeshing (voxel only today) and more polygon-reduction controls.
- A cage overlay for Subdivision Surface.

## Deformers (`deformers.py`)
- Drag handles in the viewport for strength and angle.
- Fields and falloff, so a deformer can fade out.
- More deformers.
- Displace from an image, a gentler smoothing mode, a wave that fades with distance, a Shrinkwrap offset.

## Lights and sky (`lights.py`, `sky.py`)
- Volumetric glow per light.
- Sun shadow quality settings.
- A Sky material in the Material Manager; transparent background tied to the Sky.

## Asset Browser (`assets.py`)
- More asset types and saved searches.
- Folder rename and delete that also move the files on disk.
- Using brush and scene assets directly (they are appended today).
- A real drag from the browser (today a press on a tile is turned into a drop by the add-on).

## Render (`render_settings.py`, `topbar.py`)
- A history of renders with side-by-side compare.
- A render queue (its menu items are there, greyed).
- Render settings nested inside each other, so a variation only stores what it changes.
- More frame-range options and multi-line notes on a setting.

## Add-ons (`addons_ui.py`)
- Add-on items in other Blender menus (Edit, Select, edit-mode and node editor menus).
- Add-on settings drawn as Attribute Manager pages; add-on object buttons in the create column.
- An optional small manifest an add-on can include to say where its buttons and pages belong.
- Add-on panels in other editors (Shader Editor, Image Editor).

## Material tags (`material_tag.py`)
- Several material tags on one object, and tags that cover only part of an object.
- More projection types, and soft blending between the faces of the box projection.
- Editing several selected tags at once; dragging tags between objects.

## Managers and pages
- **Variations**: several versions of one scene (cameras, materials, visibility) from the Variations tab.
- **Tags**: more tag types and their pages.
- **Material editing**: a simple page for editing any material, with a shader switch.
- **Object Manager**: bookmarks, layers, search filters, a column divider for tags.
- Four views: remember the hidden views across sessions.
- Keymap: more shortcuts, including keys for the managers.

## Everyday safety
- Safety copies before any file replaces the open one, and a File > Safety Copies menu.
- Orders that survive reopening for every list the user can reorder.

## Platform
- Testing on Windows and Linux (the add-on is plain Python and should already run there).
- Checking the tinted icons on high-resolution (Retina) displays.
- Volume tools, character tools and simulation pages.

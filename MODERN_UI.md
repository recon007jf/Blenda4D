# Modern interface style

Blenda 4D gets a second look, **Modern**, beside today's look, **Classic**. Classic stays the default.
Modern is a **skin**: colours, roundness, outlines, switches and icons change; no button, toolbar, menu or panel moves.
Muscle memory comes first.

Reference: the two community mock-ups in `Blenda_Modern_UI/mockups/` (`modern_mockup_layout.webp`,
`modern_mockup_material_editor.webp`). Side by side with today's Blenda:

- `docs/modern/compare_layout.png`: the whole window
- `docs/modern/compare_attributes.png`: the Attribute Manager close up
- `docs/modern/review_classic_vs_modern.png`, `docs/modern/review_attributes.png`: the first round built (Classic,
  Modern, and the mock-up)

## How to choose it

- **Preferences > Add-ons > Blenda 4D > Interface Style**: Classic or Modern.
- **Window > Interface Style** in Blenda's main menu: the same choice.
- It changes at once, no restart, and is remembered for the next start.
- Classic, Blender mode and removing the add-on all bring back the person's own Blender theme: Modern's colours go
  through the same keep-and-put-back mechanism as Classic's (`prefs_memory.py`).

## Every visual difference (what Modern copies)

Colours measured from the mock-up.

| Part | Classic today | Modern |
|---|---|---|
| Window and panel background | #2b2b2b, area borders #171717 | darker and flatter: #252525 everywhere, borders the same colour as the panels so areas meet without lines |
| Viewport background | #363636 | #414141 (lighter, the view stands out from the frame) |
| Viewport header | #2b2b2b | #2f2f2f |
| Accent | blue-violet #585a94 pressed buttons, #aba8c7 lavender | brighter lavender: #b4b8ff for icons and the current tab's text, #4a4d65 for pressed and chosen fills |
| Value fields | #1c1c1c, almost square (roundness 0.1) | #1e1e1e, fully rounded pills (roundness 1.0), no outline |
| Buttons (e.g. Fit Box to Object) | grey boxes, small corners | lavender-grey pills #57597a, fully rounded |
| Dropdowns (e.g. Origin) | dark field, square | lavender-grey pill #4c4d63 with the arrow at the right |
| Page tabs (Basic / Coord / Object) | separate boxes, chosen one in orange text | one dark rounded strip #1e1e1e; the chosen page a lavender-grey pill #4a4e61 with light text |
| Choice rows (Mode: Limited / Within Box / Unlimited) | joined boxes | the same dark strip with a lavender-grey pill for the chosen one |
| On/off settings (Keep Length, X-Ray, Fillet...) | checkbox with the name to its right | a switch (lavender track, dark knob) with the name on the left like every other row |
| Command bar and tool column buttons | each icon in a grey box | no boxes: plain icons on the panel; a pressed tool gets a rounded lavender-grey fill |
| Panel and manager titles (Objects, Attributes) | boxed tab, lavender fill | plain text; the current one in lavender |
| Workspace tabs (Layout, Modeling...) | grey boxes | plain text, the current one in lavender |
| File tab (Untitled) | wide lavender box | rounded pill |
| Menus and pop-ups | flat rows, grey band on hover | same, with rounded corners and a lavender-grey band |
| Object Manager | stripes, orange selected names | same rows and colours (selected names stay orange-yellow) |
| Keyframe dots at the right of each row | small dots | slightly larger round dots in a muted lavender |
| Timeline | #2b2b2b, lavender current frame | #232323 ruler, a bright blue-lavender current frame |
| Icons | Blender's icons, tinted by group | a new line-icon set from our helper (see below); until then Classic's icons |
| Text | #d0d0d0 | same, slightly brighter (#dcdcdc) for values |

## Sizes: mock-up against today's Blenda

Joseph (2 December 2026): "when icons are too large, it feels dated." Measured in pixels on the mock-up and on a Blenda
screenshot. The mock-up is drawn 1.25 times larger than our screenshots (its menu letters are 10 px tall, ours 8 px),
so its numbers are divided by 1.25 to compare at the same scale.

| Part | Mock-up (px) | Mock-up at our scale | Classic (ours) | Modern now |
|---|---|---|---|---|
| Left tool column width | ~39 | ~31 | 70 | **32** |
| Right create column width | ~38 | ~30 | ~54 (the area is 57) | **32** dark band (the rest of the area panel grey) |
| Icon picture in the columns | ~20 | ~16 | 24 to 27 | **~20** (0.68 of the button) |
| Button pitch in the columns (one button to the next) | ~38.5 | ~31 | 48 | **30 + 6 gap between groups** |
| Pressed tool pill | 34 | 27 | 48 | **30** |
| Command bar (top) button pill | 25 | 20 | 39 | unchanged, see below |
| Command bar row height | ~31 | ~25 | 62 | unchanged, see below |
| Object Manager row height | ~22.7 | ~18 | 20 | unchanged (already close) |
| Attribute Manager field height / row pitch | 31 / 36.5 | 25 / 29 | 18 / 20 | unchanged |

Column colour: both columns are the same dark #141414 on screen in Modern. The tool column is drawn inside the
viewport when there is one view, and the viewport lays a faint light veil over it, so it is painted a little darker
there (`toolcol.VIEW_BG`) to come out the same as the create column.

Not changed yet, waiting for Joseph:

- **Command bar height.** Making the top bar as low as the mock-up's (25 px instead of 62) moves everything under it
  up by about 37 px. The buttons keep their order, but the viewport and the managers start higher.
- **Attribute Manager fields** are smaller than the mock-up's (18 against 25 px). Larger fields would push the rows
  down; Blender sets this size for every field at once.

Not doable with Blender's own UI elements (noted, not built): the small inset gap around the chosen pill inside a tab
strip, the coloured round knob drawn inside the switch track as a vector shape (the switch is an icon), and
underlines under the current manager tab.

## Places where the mock-ups MOVE or REORDER things (we do NOT copy these)

We keep Blenda's current placement for every one of these:

1. **Undo / Redo**: the mock-up puts them at the left of the command bar. Ours stay at the left of the main menu bar,
   and **Modern also has them first in the command bar, as in the mock-up** (Joseph, 2 December 2026: the one place
   where Modern shifts buttons, by two buttons to the right; Classic's command bar is unchanged).
2. **Command bar order**: the mock-up has axis locks, then selection modes (points, edges, polygons...), then snapping,
   then render buttons, with the Blenda logo button gone. We keep our order and our first (logo) button.
3. **Render buttons** (render view, render settings, render to picture viewer): mock-up at the right of the command
   bar next to the selection modes; ours stay where they are.
   The mock-up's **Cycles and Octane buttons** are built in Modern (see Joseph's additions below), at the right of the
   command bar before Material Manager and Preferences, so no other button moves.
4. **Viewport tabs** (View / Render Settings / Render Viewer): missing in the mock-up; ours stay.
5. **Viewport header icons**: the mock-up drops the shading buttons and keeps only move/zoom/rotate/maximise at the
   right; ours stay as they are.
6. **Four-view layout**: the mock-up shows four viewports. That is a layout choice, not a skin; ours stays one view
   (the Layout menu still offers four).
7. **Tool column**: different tools in a different order in the mock-up; ours stay.
8. **Create column**: different order (Null at the top, then splines, text, generators...); ours stay.
9. **Object Manager**: the mock-up adds a "Layer" tab, puts the menus as File Edit View Object Tags Bookmarks, drops our
   hamburger icon, and puts search, filter and up-arrow icons at the right of the menu row; ours stay as they are
   (search field, icon row below).
10. **Size bar** between the Object Manager and the Attribute Manager: gone in the mock-up; ours stays.
11. **Attribute Manager**: the mock-up has "Render Settings" and "Layer" tabs and lock/pin icons at the right of the menu
    row; we keep Attributes / Variations and our menu row.
12. **Row labels**: left-aligned in the mock-up, right-aligned beside the field in ours (Blender's split rows); kept.
13. **Material editor**: the mock-up puts a node editor under the viewport with a node list at the left. Ours keeps the
    Material Manager beside the viewport and its own node window.
14. **File tabs** "Untitled / Untitled 2" with close buttons: we show the files we have, as now.
15. **Workspace tabs** row: same row in both; kept.

## Joseph's additions from the mock-up (2 December 2026)

All four are in Modern only; Classic is unchanged. Picture: `docs/modern/review_additions.png`.

| Addition | What Modern does |
|---|---|
| Undo and Redo in the command bar | The first two buttons of the command bar, as in the mock-up. The rest of the bar shifts right by two buttons. The ones in the main menu bar stay. |
| Cycles and Octane buttons | Two buttons at the right of the command bar, before Material Manager and Preferences, in the Octane build only (the Octane add-on present). The pressed one is the engine the scene renders with. They show a C and an O until the designer's pictures (`engine_cycles`, `engine_octane`) arrive. |
| A blue playhead | The current frame in the timeline is blue #3888d6 (the mock-up's), so it stands out from the lavender. Classic keeps its lavender. |
| Tool tips under the Attribute Manager page | The page's hint lines (such as Bend's "Put it under an object to deform it") are drawn in a framed box, as in the mock-up. Blender's own pop-up tooltips are unchanged. |

The top command bar keeps its height (Joseph, 2 December 2026).

## The Node Editor (Joseph's node mock-up, 2 December 2026)

Modern only; the Classic node editor is pixel-identical to before. Picture: `docs/modern/review_nodes.png` (Classic,
Modern, and the mock-up). Colours measured from the mock-up; Modern lands within one shade of each.

| Part | Mock-up | Modern |
|---|---|---|
| Canvas | #151515, no grid to speak of | #151515, grid #1b1b1b (barely there) |
| Node body | #252525, no outline | #252525, no outline |
| Header: Input and Output | #a8595f | #a8595f |
| Header: Texture | #a36938 | #a36938 |
| Header: Shader | #40854c | #40854c |
| Header: Mix (Color) | #616161 | #616161 |
| Other kinds (Converter, Vector, Geometry...) | not shown | the same strength in their own Blender hue |
| Box behind a node's preview | #313131 | #313131 |
| Wires | coloured by what they carry | as before (Blender's wire colours) |
| Node list at the left | a picture before each group | a picture before each group (Blender icons until the designer's set); the names move right by one icon, nothing else moves |

Auto Arrange keeps its place at the right of the node header, after Search.

### Node previews (node_previews.py)

The mock-ups are by **mododo2026** (GitHub issue #65, "My vision for the BLENDA UI"; also #38). Their issue asks for
exactly this: "spheres to render previews for shader-type nodes, and flat planes for all other node types", and previews
that keep a fixed size, so "if the node panel is widened, the preview spheres should not scale up". Picture:
`docs/modern/review_node_previews.png` (Classic, Modern, the mock-up).

| Part | Mock-up (measured) | Modern |
|---|---|---|
| Card above each previewed node | #313131, rounded, as wide as the node, 2 px of canvas above the header | the same (gap 1.5% of the node's width) |
| 2D nodes (textures, colours, inputs, Mix) | the result flat, a picture with rounded corners, inset about 9% of the width | the same: Blender's flat preview, framed by the card |
| Shader nodes and the Material Output | a 3D ball on a darker square (#252525) in the middle of the card; the card as tall as a standard node is wide, however wide the node | the same: a wide Principled BSDF keeps a standard-height card and ball |
| Which ball | each shader node its own | each shader node its own: Blender's material preview render of a hidden copy of the material with that node wired to the output. The node feeding the output and the Material Output share the material's ball. A ball is made again 0.35 s after the material stops changing |
| Selected node | (not shown) | a thin frame in the selection colour around its card |

How: Blender draws node previews with one shape for the whole editor, so Modern sets it to flat (the 2D pictures) and
draws the cards over it; Classic keeps Blender's 3D previews, unchanged. The hidden copies are named `.b4d_ball...`
(the Material Manager does not list names starting with a dot), have no users, and are removed as soon as their ball
is rendered. Inside a node group, and for World shaders, every preview gets the flat card (no balls).
Test: `tools/tests/modern_nodes.py`.

Not matched: the drop-downs inside nodes (Color, Mix, Linear) are dark in the mock-up and lavender pills in Modern,
because Blender draws them with the same theme colour as the drop-downs in the Attribute Manager.

## Switches and segmented tabs

Blender has no switch widget, so in Modern an on/off setting is drawn as a two-state icon button (an "on" switch
picture and an "off" switch picture, in `blenda4d/icons_modern/`). In Classic nothing changes: checkboxes stay
checkboxes. Page tabs and choice rows use Blender's own joined buttons, coloured and rounded by the theme so they read
as one strip.

## The trees and the newer windows (2 December 2026)

What still looked Classic after the first rounds, and how Modern draws it now (Classic draws all of it as before):

| Where | Classic | Modern |
|---|---|---|
| Object Manager tree | square ⊟/⊞ fold boxes, orange ticks | round ⊖/⊕ fold marks, a small dot where each branch meets its row, lavender ticks |
| Variations tree | square fold boxes, dotted lines | round fold marks, solid thin lines |
| Render Queue menus (File, Jobs, Show/Filter) | raised buttons | plain menu words, as the other managers' menus |
| Render Queue "Render" column, Auto Rename | checkboxes | switches |
| Boxes (lists, hints) | Blender's box | a soft rounded card (#2A2A2A) |
| Rename-in-place field | the theme's outline and highlight | a lavender edge; the selected letters on indigo (#57597A) so white text reads |
| Render Queue drop line | the pressed-button blue | the lavender accent (#B4B8FF) |

## Bluerei's icon set (2 December 2026)

Bluerei (Marden Blake) designed Modern's icons: primitives in blue, generators and MoGraph in green, deformers in
violet, fields in pink, tools and the command bar in grey-white with orange and lavender. They show **only in Modern**;
Classic keeps its tinted Blender icons. Where each one goes is in `blenda4d/icon_map.py`:

- objects by their Blenda kind (Object Manager rows, the Attribute Manager header, effector and field lists);
- the create column and its press-and-hold menus, and the menu bar's create entries;
- the left tool column and tool entries in menus;
- the command bar: Undo, Redo, Asset Browser, Selection, the X/Y/Z locks (on and off pictures), Points, Edges,
  Polygons, Model, Object Axis, Snapping, Workplane, Soft Selection, Symmetry, Solo, Render View, Render, Render
  Settings, Materials, Preferences; and the Object Manager's camera switch.

Sixty buttons his set does not cover yet were drawn after his style (`icons_modern/source/blenda/`, see
`icons_modern/NOTICE.md`). His icons not used yet (spline effects, extra deformers and fields, Atom Array, LOD...) are
kept for when Blenda has those objects. The create and tool columns draw icons themselves, so `strip.py` shrinks each
picture to the exact drawn size by averaging (a 128 px picture sampled straight down to 20 px looked jagged).

## Size sliders (Joseph, 2 December 2026)

In Classic, the Object Manager, Material Manager and Asset Browser each have a bottom strip that is an area of its own
(zoom out / Size / zoom in). Dragging the edge next to it squashed or stretched it. In Modern (`footers.py`) there is no
such area: each manager's own header, at its bottom edge, is the strip, so it keeps its height and moves with the manager.
The view switches stay on its left; the size is a slim slider on its right (a thin track, filled up to a round knob):
press and drag. Switching to Classic splits the strips off again, and switching to Modern joins them back in. A file saved
in Classic is converted the same way when Blenda lays it out. `tools/tests/footers_ui.py` drives it.

## Grips, docking and tabs (Joseph, 2 December 2026)

Every manager gets a grip at its top left (six dots, `icons_modern/grip.png`, drawn by `tools/modern_icons.py -- grip`):
a new button, which Joseph asked for, in Modern only. Classic draws no grip, and its sizes behave exactly as before.

Built (`grip.py`):
- Clicking the grip opens the manager's menu: Undock, Close, Make Tab, Fill Window, Fixed Width and Fixed Height.
- Fill Window, and Ctrl+Tab over any panel, shows only that manager filling the window (Blender's maximize); doing it
  again brings the layout back. Ctrl+Tab is taken only while Modern is on. (Cmd+Tab belongs to macOS.)
- Close shuts the Material Manager or the Asset Browser. The Object and Attribute Managers are in every layout, so
  their Close is greyed out until arrangements can be saved.
- Fixed Width: a column keeps its width when the window changes size. This is on by default, as Blenda always did.
  Fixed Height: one of the Object and Attribute Managers, which share a column, keeps its height and the other takes the
  difference. Both are stored on the workspace (`b4d_fixed`) and kept by `keepsize.py`.
- A subtle grey line (#454545) runs down the managers' left edge, the one edge between the create column and the
  managers that is dragged most (Joseph: it should show that it can be moved). Modern draws no other line between
  panels. `keepsize._edge_line`, added after every other handler so the title strips don't cover it.
- Undock and Make Tab are greyed out, with the reason in their tooltip.
- Drag the grip of the Material Manager or the Asset Browser (`dock.py`): near the viewport's left, right or bottom
  edge a light band shows where it would go; let go there and it docks there: a column on that side, or at the bottom
  a strip across the viewport's foot just above the Timeline (Joseph), 230 px high, kept by `keepsize.py` like any
  strip. Both at the bottom sit side by side, the Asset Browser on the left. Esc, or letting go anywhere
  else, moves nothing; a click without a drag is still the menu. The side is kept on the workspace (`b4d_side`), saved
  with the file, and every later build of the layout (`build.add_materials` / `add_assets`) puts the column there;
  `keepsize.py` keeps its width from its inner edge. The grip is drawn as an icon, not a button, because a button acts
  only on release: its press is taken from the window's keys over the spot it is drawn in. The Asset Browser's grip
  is first in its menu row, right of the tools column.

Tabs (`tabs.py`), built:
- In Modern every manager's title row is a row of folder tabs drawn as Cinema 4D draws them (Joseph): the tab shown is
  the page's colour, rounded at the top, its foot curving outwards into the page; the others are plain text on the
  darker strip. A click on a tab shows its page; the grip stays first.
- Drag a manager's grip, or a tab, onto another manager's title row (a band shows over it): it becomes a tab there.
  Groups live in the Attribute Manager, the Material Manager or the Asset Browser; the Material Manager, the Asset
  Browser and Variations can be tabs. Dragged out to the viewport's edge, a tab is a column again. The groups are kept
  on the workspace (`b4d_tabs`, `b4d_tab_on`); showing a manager from the menus takes it out of its group, and closing
  a host sends its tabs home (Variations to the Attribute Manager).
- The Render Queue has a grip. Its Make Tab puts it in the viewport's tab row beside Render Viewer, shown in the
  viewport's place as Render Settings is; Undock gives it its own window again (`b4d_view_tabs`).
- Still to do: Render Settings and Render Viewer dragged out of the viewport's tab row; a tab group in the Object
  Manager; dragging the Render Queue's grip from its window (it is the menu for now).

Next, in this order:
1. Drag the grip, more of it: the Object and Attribute Managers too, and beside panels other than the viewport (the
   two sit side by side). Dropped outside the layout, it floats as a window of its own; dragged back in, it docks again.
2. Dropped onto another panel's grip, it becomes a tab of that panel. Tab groups are one area with a row of tabs, the
   way the Attribute Manager already holds Variations.
   The Render Queue gets a grip too (Joseph): dropped onto the viewport's tab row it becomes a tab beside Render
   Settings and Render Viewer. And the tabs that are there already move too (Joseph): Render Viewer and Render
   Settings (the viewport's tab row) and Variations (beside the Attribute Manager) can each be dragged out and
   docked or grouped elsewhere.
3. Editable icon palettes. The Object Manager's tool row (the filter, select, eye and render icons under its menus)
   becomes a palette with its own grip (Joseph): its buttons can be rearranged, and new buttons dragged into it.
4. Saving all of it in layouts.

### Palettes you arrange (palettes.py, catalog.py, built 3 December 2026)

The command bar, the tools column and the create column each have a gripper (six dots at their start). Its menu:
- Edit Palette: drag a button to a new place (a lavender line shows where it lands), or off the palette to take it
  away. Right-click a button for a gap before or after it. Esc, Enter or the gripper again when done.
- Add Buttons: every button the palette can hold that it does not show. Command bar: more commands (Frame All, Frame
  Selected, Camera View, X-Ray, Play, New, Open, Save, Search, Duplicate, Delete). Tools column: more of Blender's tools
  (Loop Cut, Spin, Smooth, Shear...). Create column: any single object as a button of its own (Sphere, Spot Light...).
  Click one, then click where it goes.
- Reset Palette: back to Blenda's arrangement.
What you arrange is kept with the workspace. Classic shows the palettes as Blenda made them, with no gripper.
Test: `tools/tests/palettes_ui.py`.

### Layouts keep everything (layouts.py)

Save Layout as, Save as Startup Layout and a layouts file carry the whole arrangement: palettes, where the managers are
docked, which managers are tabs of which, and Fixed Width / Height. Each layout tab comes back as you last left it in
the file; a saved layout opened in another file brings its own. Test: `tools/tests/layout_arrange_ui.py`.

### Small fixes (3 December 2026)
- A manager's title row fits all its tabs: tighter tabs first, then the longest name shortened ("Render Setti...").
- The create column shows an arrow when it has more buttons below or above, as the tools column does. The blank slot
  seen with a manager docked at the bottom no longer appears (checked at three window heights).
- tools/tests/assets_ui.py opens the folder with the most objects when this machine has no "Props" folder.

### Fewer highlights, and Modern is the default (3 December 2026)

Joseph: the lavender was everywhere, so nothing stood out at a glance. Following Apple's guidelines (colour for state,
not decoration), each colour now has one job:
- Grey: dropdowns, push buttons and slider fills (M_PUSH, a 4d4d52-ish fill for sliders). No colour on them.
- Orange, Classic's (theme.M_CHOSEN, f5c74d): what is chosen. The shown tab's name (workspace tabs, manager tabs,
  the viewport's tab row), the picked choice in a strip (a raised grey pill, M_RAISED), a list's selected row.
- Steel blue (M_PILL 495665, M_ACCENT a8c0dc, replacing lavender): what is on. A ticked box, a switch, a pressed tool
  or toggle in the bars and columns, the text cursor, the palette edit line.
Modern is now the default Interface Style (settings.py); Classic is unchanged and one switch away
(Window > Interface Style, or the add-on preferences). A choice of Classic is kept.

### The viewport's tab row (viewtabs.py, built 3 December 2026)

In Modern the row View | Render Settings | Render Viewer (| Render Queue) is drawn as folder tabs, like the managers'.
- Render Settings and the Render Queue, dragged onto a manager's title row, become that manager's tabs (tabs.GUESTS);
  dragged back onto the viewport's row, they are its tabs again and show in the viewport's place. Render > Render
  Settings and Render > Render Queue pick their tab wherever it is.
- Render Viewer, dragged out of the row, opens in a window of its own; clicking its tab brings it back.
- Classic keeps the buttons. Test: `tools/tests/viewtabs_ui.py`.

### Floating managers (floating.py, built 3 December 2026)

Joseph: any manager can be undocked into a window of its own, left floating, and docked back.
- **Undock** (the grip's menu) takes the Material Manager or the Asset Browser out of the layout, which closes up
  behind it, into a small window you can place anywhere. A manager shown as another manager's tab floats too.
- In that window the grip's menu offers **Dock** (back where it was docked, dock.py) and **Close**. Closing the window
  closes the manager. Its command bar button is pressed while it floats, and closes it.
- Which managers float is kept on the workspace (`b4d_float`), so it is saved with the file and with each layout
  (layouts.ARRANGE): a layout you arranged comes back with its own floating managers, the others close. A layout never
  arranged keeps what is shown, as for every other part of the arrangement.
- Switching the style dresses the window again (Classic: the strip with the Size slider under it).
- The Object and Attribute Managers stay in the layout (Undock is greyed out): many parts of Blenda find them there,
  and moving them is not safe before the freeze. The Render Queue floats as before.
- The window is Blender's small floating window; its title bar shows Blender's name for it, which Blender does not let
  an add-on change. Undock and Dock are in the grip's menu, which only Modern has.
- Test: `tools/tests/floating_ui.py` (29 checks, both styles).

### A manager split in two (splitpage.py, built 3 December 2026)

Joseph: drag one of the Attribute Manager's tabs to the bottom and give it a part of the panel, as big as you want.
- Drag Variations or Layers (or a manager grouped there) down into the lower part of the Attribute Manager. A band
  shows how much it will take. Let go and that page gets a section of its own under the Attribute Manager, as high as
  where you let go. Its tab's menu also has **Split Below**, which gives it 40%.
- The line between the two moves like any panel edge (12% to 85%). The share is kept on the workspace (`b4d_split`),
  with the file and each layout, and every rebuild puts it back. Both styles show it.
- Back: drag its tab onto the Attribute Manager's tab row, or **Make Tab** in its grip's or tab's menu.
- Test: `tools/tests/splitpage_ui.py` (14 checks, real drags).

### The menu icon is the page's handle (tabmenu.py, built 3 December 2026)

Joseph: tabs have no ≡ of their own; that is overkill. Each page has one big ≡, at the start of its menu row
(Attributes: Mode / Edit / User Data; Layers: Layers / Edit / View; Variations: File / View / Changes). Switch to a
tab and its ≡ is there. Grab it to move that tab; right-click it to undock or move it.
- One tab or the whole group (Joseph, 5 December 2026: "if you mean an individual tab then the hamburger if you mean
  a group of tabs then the gripper"): the ≡ moves the tab shown; the ⠿ grip moves the whole manager with all its tabs.
  A page split off under the Attribute Manager is a group of its own. The Object and Attribute Managers stay put.
- Floating (Joseph, 5 December 2026: "Grab it and drag it out into open space. Don't allow it to connect near another
  edge ... Let it float"; or right-click the menu and Undock): let go of a dragged ≡ or ⠿ away from every edge and
  outside its own panel and it floats as a window of its own (`grip._float`). Near an edge it docks as before. A group
  with tabs doesn't float (one floating window holds one manager). Test: `tools/tests/float_drag_ui.py`.
- Floating, the same ≡ (or ⠿) moves its window, and dropped on an edge or a tab row of the main window docks it
  there again (Joseph, 5 December 2026: "One ≡ handle does everything: float, move and re-dock"). The band shows in
  the main window while you drag (`floatmove.py`). Blender can't move a window, so macOS moves it through Cocoa;
  elsewhere the window stays put during the drag, and a drop on an edge still docks it.
- Where a floating window opens: dragged out, its top-left at the point where it was let go, on that display, about
  the size it had docked; from its menu's Undock, where it was docked, at that size. Either way it is kept inside the
  display (pushed left or up if it would run off). macOS (`floatmove.place`); elsewhere Blender places it.
- Drag a page's ≡ (or the tab itself) along the tab row: over another tab's left half it goes in front, over its right
  half after (as Cinema 4D does). An upright line shows where. Drop it in the manager's lower part to split it off.
  The order is kept on the workspace (`b4d_tab_order`) and through a rebuild.
- A click or right-click on the ≡ opens the grip's menu: Undock, Close, Make Tab, **Move Tab Left**, **Move Tab
  Right**, **Split Below**, Fill Window. A right-click on a tab opens the same moves for that tab.
- **Undock** works for the Layers and Variations pages too: the page opens in a small window of its own and its tab
  leaves the Attribute Manager. Dock or Close in that window makes it a tab again, shown. The Attribute Manager's own
  page stays in the layout.
- Floating windows open only when asked for (Undock, a layout or file that has them, a switch of style). A window you
  close is not opened again: its page goes back to being a tab. The watcher never opens windows by itself, so windows
  cannot pile up.
- The viewport's ≡ opens the View Panel menu on release: **New View Window** (a 3D view in a window of its own, like
  Cinema 4D's New View Panel), **Four Views** / **One View** and **Fill Window**.
- The right-click is added to the Properties editor's keys too, because Blender's own right-click menu there comes
  first. Anywhere else it goes on to Blender.
- What Cinema 4D 2027 does, from its manual: a click on the grip gives Undock, Close (when undocked) and Make Tab. A
  drag docks, with a line showing where. Ctrl+click minimizes and Alt+click maximizes in its row. A tab let go a
  little to the side floats. A floating window can hold several managers. Lock Layout turns Undock off. The manual
  does not describe a ≡ icon or splitting by dropping. Those follow Joseph's wishes.
- Not built yet: several managers in one floating window, Ctrl/Alt+click on the grip, and floating Object/Attribute
  Managers.
- Test: `tools/tests/tabmenu_ui.py` (31 checks; it waits on conditions, never on fixed pauses or window counts).

## Particles (Joseph, 2 December 2026)

- Every particle object has a Modern picture, drawn for Blenda in a coral family of its own (`pt_` in
  `icons_modern/source/blenda/`, mapped by kind in `icon_map.py`).
- Particle tools do not explain themselves by their pictures alone, so the **Particles** layout tab (beside Geometry
  Nodes) shows a tool bar with each one named: `partbar.py`, drawn inside the viewport beside the tools column like
  that column (fixed pixel size, no Blender region). Groups: emitters, the group, forces, mappers, actions. Classic
  shows the names alone. Test: `tools/tests/partbar_ui.py`.

## Other requests from 2 December 2026

- A tile that holds a picture keeps square corners (the Asset Browser's Home tiles; Modern draws them in the pie menu
  style, which `theme.py` makes square, since Blenda has no pie menus). Not every corner is rounded.
- The Material Manager's balls stay sharp when enlarged: past Blender's 128 px preview a hidden Blender renders them
  at 256 or 512 px (`matsharp.py`, `matsharp_worker.py`).
- The command bar keeps its full size: it no longer shrinks its icons in a short window (`fitzoom.py`).

## Icons for Modern: what we need from the icon designer

Modern looks for each icon in `blenda4d/icons_modern/` first. **Any icon missing there falls back to the Classic icon**,
so icons can arrive in batches and Blenda keeps working with a partial set.

Format:

- **SVG** (preferred, one colour or a small palette, drawn on a 16 x 16 grid, 1.5 px lines), **or PNG at 64 x 64 px or
  larger**, square, transparent background.
- **One file per button.** The file name is the name of the icon it replaces, in lower case:
  - for one of Blender's icons: the Blender icon name, e.g. `mesh_cube.png`, `modifier.png`, `hide_off.png`;
  - for one of Blenda's group-tinted icons: the same name as in `blenda4d/icons/`, e.g. `mesh_cube__shapes.png`
    (the part after `__` is the colour group: shapes, splines, text, generators, deformers, effectors, fields,
    moclone, lights, camera, environment, null, polygon, volume, model, palette, om, axis);
  - for a tool icon: the tool name with dots, e.g. `ops.curve.pen.png`.
- A list of every name Blenda uses is in `docs/modern/icon_names.txt`
  (`Blender -b --factory-startup --python tools/modern_icons.py -- names`).
- SVG files are converted to 64 px PNGs by `Blender -b --python tools/modern_icons.py -- svg <folder>` (Blender's
  icon loader reads PNG; needs `rsvg-convert`).

Rights (needed before any icon ships):

- His **written OK** (an email or a signed note is enough) that Blenda 4D may ship the icons under the **GPL-3.0-or-later**
  licence, like the rest of the add-on, with his name in `blenda4d/icons_modern/NOTICE.md`.
- They must be **his own designs**: never traced, redrawn or adapted from Maxon's icons or any other program's icons.

## What is built (first round)

- The Classic / Modern choice: add-on preferences and Window > Interface Style (the last item, after a separator,
  so nothing in the menu moved). It switches at once and is remembered with the add-on preferences.
- Modern's colours, roundness and flat panels through Blender's theme, kept and put back like Classic's.
- The create column and the tool column (painted by Blenda itself) in Modern's colours: no cell boxes, a rounded
  lavender-grey fill on the pressed one, and a darker background (#151515) than the panels around them (#252525),
  as in the mock-up, so the two columns stand out (Joseph, 2 December 2026). Both are the same darkness, and both are
  as narrow as the mock-up's with smaller icons (see Sizes above; `docs/modern/review_sizes.png`). The command bar along the top stays the
  panel colour, as in the mock-up.
- In the Attribute Manager pages, in Modern only:
  - on/off settings as switches, the name on the left like every other row;
  - a choice of two or three options (Bend's Mode: Limited / Within Box / Unlimited) as one strip with all options
    shown, instead of a dropdown. It sits where the dropdown was. Four or more options stay a dropdown
    (Joseph, 2 December 2026: strips for two or three choices, dropdowns beyond that).
  - push buttons with a name (Fit Box to Object) as lavender-grey pills.
- The Modern icon folder with fallback to Classic, and the switch pictures.
- `tools/tests/modern_ui.py`: switches Classic > Modern > Classic through the Window menu with clicks and keys, clicks
  a switch, checks Classic's theme is exactly as before, Blender mode puts the person's own theme back, Modern is
  remembered, and the icon fallback. Classic screenshots before and after this branch are pixel-identical.

Known limits, for the next rounds:

- The switch is drawn at Blender's icon size (16 px), smaller than in the mock-up. Blender does not draw a clickable
  icon larger.
- Blender gives push buttons and toolbar icons one colour, so toolbar icons are plain and push buttons get their
  pill only in the Attribute Manager pages (drawn as "pressed").
- Manager titles (Objects, Attributes) and the file tab are pills, not plain lavender text with an underline.
- Pages drawn outside the Attribute Manager (Material Manager settings, render settings, pop-ups) still show
  checkboxes; they can be wrapped the same way (`style.wrap(layout)`).
- Blender's own icons drawn with `icon="NAME"` take a Modern picture only inside wrapped layouts; when the designer's
  icons arrive, the remaining places call `style.icon_kw(name)`.

## Where the code is

- `blenda4d/style.py`: the Classic/Modern choice, the switch drawing, the page wrapper, the Modern icon lookup.
- `blenda4d/theme.py`: Classic's colours, then Modern's on top when Modern is chosen (`_modern`).
- `blenda4d/strip.py`: the colours of the create and tool columns for each style (`palette`).
- `blenda4d/icons_modern/`: Modern's icons (the two switch pictures until the designer's arrive).
- `tools/modern_icons.py`: makes the switch pictures, the icon name list, and converts the designer's SVGs.

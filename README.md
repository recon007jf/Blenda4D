# Blenda 4D

A free, open-source add-on that gives Blender a motion-design layout and workflow.

Blenda 4D lays Blender out for motion design: a command bar, a tools column and a create column, an **Object Manager**,
an **Attribute Manager** that always shows what is selected, a **Material Manager**, an **Asset Browser**, a timeline
and saved layouts. Particles, dynamics, smoke, fire, liquids and volumes all run on Blender's own systems, and files
saved with Blenda 4D open and play in plain Blender.

It is a plain Python add-on: no patched Blender, nothing to compile. It runs wherever Blender 5.2 or later runs (Mac,
Windows, Linux).

## What's new in 1.0

1.0 is the biggest update since the first release. The full list, and the name of everyone who helped, is in the
[1.0 release notes](https://github.com/recon007jf/Blenda4D/releases/latest) (a PDF on the release page).

- **Modern interface**; the classic Blenda 4D look will always be available as an option with a simple switch
- **Particles**: emitters, 11 forces, more than 30 presets and 22 ready looks
- **Jet Fire, Light Streaks, Fractals and Nebulae**: ready-made effects with nothing to bake. Jet Fire has Afterburner,
  Rocket Plume, Blue Thruster and a whole **Jet Engine**: move the circle behind its nozzle to aim the nozzle, scale it
  to open or close it, and the flame follows; Throttle drives the flame and spins the fan
- **Dynamics**: rigid body, soft body, cloth, balloon, collider and connectors
- **Smoke, fire and liquids** on Blender's own fluid simulation
- **Volumes**: Volume Shaper, Volume Filter and Volume Skin
- **More than twenty new tags**, painting on models, Layers and Variations
- **Render Viewer** colour grading and History; **Export to After Effects**
- **Plain Blender files, both ways**, and **.c4d scene files** open (read-only)

## Install

1. Install [Blender 5.2](https://www.blender.org/download/) or later.
2. In Blender: **Edit > Preferences > Get Extensions**, **Repositories** menu at the top right, **+ > Add Remote
   Repository**, URL `https://blenda4d.com/extensions/index.json`, tick **Check for Updates on Startup**.
3. Search for **Blenda 4D** in Get Extensions and click **Install**. Blender shows an **Update** button whenever a new
   version is out.
4. Restart Blender. The Blenda 4D layout opens.

Already on 0.1? Press **Update** in Get Extensions, or use **Add-ons > Check for Blenda 4D Updates...**, then restart
Blender.

Or install from a file: download the `blenda4d-…zip` from the
[latest release](https://github.com/recon007jf/Blenda4D/releases/latest), then **Add-ons > Install from Disk**.

---

## How it works: a short guide

### Two switches

- **Blenda 4D | Blender** (top right) swaps between the Blenda 4D layout and standard Blender. Switching to Blender,
  turning the add-on off or removing it gives you your own Blender layout, theme and preferences back.
- **Window > Interface Style** picks **Modern** (the default in 1.0) or **Classic** (the classic Blenda 4D look from 0.1, not Blender's own interface). It changes at once,
  with no restart. Nothing moves between the two: the same buttons, menus and managers are in the same places. The classic
  Blenda 4D look will always be available as an option with a simple switch.

### The layout

| Part | Where | What it does |
|---|---|---|
| Command bar | Along the top | Undo and Redo, render, modes and common commands. With Octane installed, a Cycles / Octane switch. |
| Tools column | Left edge | Select, Move, Rotate, Scale and modelling tools. |
| Create column | Beside the viewport | Objects to add. **Press and hold** a button for the whole group (every spline, every light...). |
| Viewport | Centre | The 3D view, with its tabs (Render Settings, Render Viewer) and five shading buttons in its header. |
| Object Manager | Right, top | The scene as a tree. Drag a row onto another to parent it. Tags sit at the end of each row; click one to see its page. |
| Attribute Manager | Right, below | The settings of whatever is selected, in pages. |
| Material Manager, Asset Browser | Beside the viewport | Your materials, and your own asset folders. Drag files in from the desktop and they become assets. |
| Timeline | Along the bottom | Play, keys and the frame range. |

### Moving panels around (Modern)

Every manager has **two handles**, and they do different things.

| Handle | Looks like | Where | Click | Drag |
|---|---|---|---|---|
| **The grip** | six dots ⠿ | Top left of every manager, first in its title row | Opens the manager's menu: Undock, Close, Make Tab, Fill Window, Fixed Width, Fixed Height | Moves the **whole manager, with all its tabs** |
| **The menu icon** | three lines ≡ | Start of the manager's menu row, just under the tabs | Opens the same menu | Moves **only the page you are looking at**: that one tab, out of its group |

In short: **the grip moves the whole window full of tabs; the menu icon moves one tab.**

Where you let go decides what happens:

- **Near the viewport's left, right or bottom edge:** a light band shows where it will go. Let go and it docks there as
  a column, or as a strip across the bottom just above the Timeline.
- **On another manager's title row:** a band shows over the row. Let go and it becomes a tab there. Tab groups live in
  the Attribute Manager, the Material Manager and the Asset Browser.
- **Out in open space:** it floats as a window of its own, which you can put on another screen. Drag its handle back to
  an edge of the main window to dock it again. The Material Manager, the Asset Browser, Layers and Variations can
  float. A manager that still has other tabs in it stays put: a floating window holds one manager.
- **Esc, or let go anywhere else:** nothing moves.

**Tabs** have their own moves:

- Click a tab to show its page.
- Drag a tab along its row to reorder it. Over another tab's left half it goes in front, over the right half after.
- Drag a tab out and it goes anywhere a manager can go.
- Right-click a tab for Move Left, Move Right, Undock, Split Below, Own Column and Make Tab (whichever fit that tab).

**Splitting the Attribute Manager:** drag one of its tabs (Variations, Layers, or a manager grouped there) down into
its lower half, or use **Split Below**. That page gets its own section under the Attribute Manager, as high as where
you let go. Drag the line between them to resize it, or drag the tab back up to make it a tab again.

**One manager full size:** **Fill Window** in the grip's menu, or **Ctrl+Tab** over any panel, shows just that manager.
Do it again to bring the layout back.

**When the window changes size:** **Fixed Width** keeps a column's width (on by default). **Fixed Height** picks which
of the Object and Attribute Managers keeps its height; the other takes what is gained or lost.

**The viewport's own menu icon** (three lines, top left of the viewport) opens **New View Window** (a 3D view in a
window of its own, on another screen if you like), **Four Views** and **Fill Window**.

The classic Blenda 4D look has no grips and no menu-icon dragging. Its panels stay where Blenda puts them.

### Arranging the palettes (Modern)

The command bar, the tools column and the create column each have a **gripper** (six dots at their start). Its menu:

- **Edit Palette:** drag a button to a new place (a line shows where it lands), or off the palette to remove it.
  Right-click a button for a gap before or after it. Press Esc, Enter or the gripper again when done.
- **Add Buttons:** every command, tool or object the palette can hold but doesn't show yet. Click one, then click where
  it goes.
- **Reset Palette:** back to Blenda's arrangement.

### Layouts

**Window > Layouts** holds **Save Layout as...**, **Save as Startup Layout**, **Load Layout...**, Rename, Delete and
**Reset to Default**. A layout remembers all of the above: palettes, where each manager is docked, which managers are
tabs of which, floating windows, splits, and sizes.

### Handy keys

| Key | Does |
|---|---|
| C | Make the selected object editable (polygons) |
| Ctrl+drag (Move tool) | Copy as you move |
| M, then a letter | The Modeling menu: modeling tools and commands |
| N, then a letter | The Display menu: how the viewport draws the scene |
| F | Frame the selection |
| Middle-click in a view | Switch between one view and four |
| F1 to F4 | Bring back each of the four views |
| Ctrl+Tab | Fill Window: one manager full size, and back |
| Delete / Backspace (Object Manager) | Delete the selected objects |

The **Blenda 4D** key map is chosen when Blenda mode is on, and your own key map comes back with the Blender switch.
You can keep your own key map instead in the add-on's preferences.

### Dynamics: ropes and belts

Three simulation tags in the Object Manager's **Tags > Simulation** menu. They use Blender's own cloth, so the file
plays the same in plain Blender.

- **Rope** (on a spline): the spline falls, swings and lands like a rope. Its page sets Bendiness, Stretchiness,
  Friction, Radius, Mass and Damping. Under **Fixed**, select points and press **Set** to hold them where they are,
  **Release** to let them go, or **Clear** to free every point.
- **Rope Belt** (on a rope): the rope points you set go wherever an object goes. Pick the **Object**, select points,
  press **Set**.
- **Cloth Belt** (on a cloth object): the same, for cloth points.

Three things to know:

- For a round tube, sweep a **Circle** spline (Blenda 4D's own Circle) along the rope as its profile.
- Set the Rope tag's **Radius** to the same radius as that Circle, so the rope collides at the right thickness.
- Set a belt's points at the **first frame** of the animation.

### Files

- **Plain Blender scenes:** everything in them shows in the Object Manager. Modifiers appear as generators and
  deformers; constraints, vertex groups, colour attributes and drivers appear as tags. Nothing in your file is
  rewritten.
- **Blenda 4D scenes in plain Blender:** they open and play there too, particles included, so you can share them with
  anyone.
- **.c4d scene files:** **File > Open Scene File (.c4d)...** opens one as a new scene, and **File > Import > Scene File
  (.c4d)** adds one to the current scene. It reads the hierarchy, meshes, primitives, cameras, lights, basic materials
  and keyframes. It is read-only and never writes .c4d files.

### Found a bug, or have an idea?

Open an issue at [github.com/recon007jf/Blenda4D/issues](https://github.com/recon007jf/Blenda4D/issues), or tell us on
[Discord](https://discord.gg/qVUBuNnm2p).

---

## This project is yours

Blenda 4D started as a tool for one artist's own work and is now handed to the community. There is no company behind
it, no beta programme and no support desk. Use it, change it, fork it and ship your own builds under the licence
below. [ROADMAP.md](ROADMAP.md) lists what isn't built yet; pull requests are how it gets better.

## Recommended plugins

None of these plugins are required, but we recommend them to enhance your experience. Each is a separate product
with its own licence; nothing of theirs is included here.

- [Poly Haven](https://extensions.blender.org/add-ons/polyhaven-assets/): free HDRIs, textures and models in your
  Asset Browser.
- [Quixel Megascans](https://www.fab.com/): scanned surfaces and objects.
- [Quad Remesher](https://exoside.com/quadremesher/): clean quad topology from any mesh.
- [Sand3D](https://sand3d.ai/): AI-generated 3D models.

## Contributing

Read [AGENTS.md](AGENTS.md) first: the rules, how the add-on is built, how to test and the approved look. It doubles as
the brief for AI coding assistants; `CLAUDE.md`, `.cursor/rules` and `.github/copilot-instructions.md` point to it, so
Claude Code, Cursor and GitHub Copilot read it on their own.

### Building it with an AI assistant

Open this repository in Claude Code, Cursor, Copilot or another coding agent and start with a prompt like this, with
the item you want from [ROADMAP.md](ROADMAP.md):

```text
Read AGENTS.md and ROADMAP.md in this repository. I want to work on: <roadmap item>.
First look at how the existing modules do similar things (kinds.py and one finished module such as
deformers.py or generators.py), then tell me your plan in a few lines before writing code.
Follow every rule in AGENTS.md: Blender's own UI elements only, everything written in your own words,
and the Blenda 4D | Blender switch must restore everything.
Put the feature in its own file under blenda4d/ and plug it in through kinds.py.
Test it in a separate plain Blender with a scratch BLENDER_USER_CONFIG: a headless test under
tools/tests/ that checks every setting changes the result, and a screenshot of the UI that you look at.
When it works, update ROADMAP.md and open a pull request that says what you tested.
```

## Licence

GNU General Public License v3.0 or later, see [LICENSE](LICENSE), the same licence as Blender. The Modern icon set is by
Marden Blake (bluerei), released under the same licence with his permission.

Blenda 4D is an independent project. It is not affiliated with, endorsed by or sponsored by the Blender Foundation
or any software company. Blender is a trademark of the Blender Foundation. All other trademarks are the property of
their respective owners.

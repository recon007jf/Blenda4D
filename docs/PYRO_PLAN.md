# Smoke & Fire (Blender's Fluid) in Blenda 4D 1.0: how C4D 2027 does it, and how we match it on Blender's own data

Joseph (Dec 4): full C4D-style controls, rocket-launch results in a few clicks, and nothing hidden from plain Blender.
Survey from Maxon's official help (Pyro Emitter tag, Pyro Fuel tag, Pyro Output, Pyro Scene, Pyro controls,
interaction and rendering pages), in our own words; no Maxon text or data copied.

> **Naming (Joseph, Dec 4): we never call it "Pyro".** "Pyro" is Maxon's product name. Blenda uses Blender's own names
> everywhere in the UI, menus, presets, tooltips and video: **Fluid Flow** tag (Smoke / Fire / Fire + Smoke), **Fluid
> Domain** object (Gas / Liquid), **Fluid Effector** tag (Collision / Guide), the project's **Fluid** settings page, and
> **Render Smoke & Fire**. In this document, "Pyro" only names the C4D feature we studied.

## How C4D's Pyro works (three parts)

1. **Pyro Emitter tag** on any object (polygons, primitives, splines, particles, Matrix). It emits Density, Temperature
   and Fuel, each switched on or off. Mode: Surface (a shell, for thin or open shapes) / Volume (fills closed shapes) /
   Points (spheres at points or particles), with Thickness, Object Fidelity, Add amounts (negative removes), Colour, and
   maps (Vertex Map / Vertex Color / Polygon Selection) per channel plus an Emission Map. **Pyro Fuel tag** = the
   same tag preset for explosions (fuel only).
2. **Pyro Output object**: made automatically with the first tag. It holds the result. Channels are Off / On (RAM) /
   On Export (cache), and it has a Cache button (VDB sequence), Upres, and the viewport display.
3. **Pyro Scene settings** (Project Settings > Simulation > Pyro, or a Simulation Scene object): Voxel Size, substeps,
   padding, buoyancy for density, temperature and fuel, vorticity and turbulence (with a source channel), push and pull,
   fuel combustion (burn rate, ignition, density, temperature and pressure per fuel), dissipation per channel,
   velocity damping, and advection and precision settings. The forces (Wind, Turbulence, Attractor, Rotation, Gravity,
   Field Force, Destructor) each have Include/Exclude. Colliders are Collider tags (mesh or convex hull).
4. **Rendering**: the Pyro Volume material reads density as scatter and temperature as blackbody emission. Velocity is
   used for motion blur.

The space is unbounded: there is no box to size.

## The match in Blenda: every part is a plain Blender thing

| C4D | Blenda shows | Stored as (plain Blender) |
|---|---|---|
| Pyro Emitter tag | Fluid Flow tag on the object | the object's **Fluid modifier, type Flow** (Smoke / Fire / Both) |
| Pyro Fuel tag | Fluid Flow tag, type Fire (fuel only) | the same Flow modifier, type Fire, fuel only |
| Pyro Output object | Fluid Domain object in the Object Manager | the **Fluid Domain** object (a box with a Fluid modifier, type Domain, Gas) |
| Pyro Scene settings | Project Settings > Simulation > Fluid page, plus the Domain's own pages | the Domain modifier's own settings, edited directly (no copy kept elsewhere) |
| Collider tag on a Pyro scene | the same Collider tag | a Fluid modifier, type Effector (Collision), added beside the rigid body |
| Forces + Include/Exclude | Blenda's force objects | Blender force fields, with the Domain's Effector Weights (collection = include list) |
| Pyro Volume material | Smoke & Fire material with plain sliders | a Principled Volume node tree on the Domain |

In plain Blender the file is just a Mantaflow smoke and fire setup. In Blenda the same data shows as C4D's three
parts. Nothing is kept in custom properties that plain Blender can't see.

## Control by control

| C4D control | Mantaflow setting | Note |
|---|---|---|
| Density / Temperature / Fuel on-off | Flow type Smoke / Fire / Both, plus Density, Temperature Diff, Fuel | direct |
| Surface / Volume / Points | Flow Source Mesh (Surface Emission = thickness, Volume Emission) / Particles | direct |
| Object Fidelity | Flow Sampling Substeps | close |
| Add (negative removes) | Flow Behavior Inflow / Outflow | negative Add means Outflow |
| Colour | Flow Smoke Color | direct |
| Density map / Emission map | Flow Vertex Group (vertex weights) | a Vertex Color or Polygon Selection map is converted to a vertex group |
| Initial velocity (Blender only) | Initial Velocity, Source, Normal | extra row on the tag |
| Texture emission (Blender only) | Flow Texture | extra row on the tag |
| Voxel Size | Domain Resolution Divisions = longest side ÷ voxel size | shown as metres and written as divisions |
| Min / Max Substeps, advect distance | Timesteps Min / Max, CFL Number, Adaptive Time Steps | direct |
| Padding (Automatic / Constant) | Adaptive Domain, Margin, Threshold | the box grows with the smoke |
| Density Buoyancy | Buoyancy Density | direct |
| Temperature Buoyancy | Buoyancy Heat | direct |
| Fuel Buoyancy | none | gap: hidden, not faked |
| Vorticity Strength | Vorticity | direct; Vorticity Source is a gap |
| Turbulence (strength, frequency, octaves) | Noise (Upres Factor, Strength, Scale, Time) + Turbulence force field | C4D's Upres also maps to Noise |
| Fuel combustion: burn rate, ignition, density per fuel | Fire: Reaction Speed, Ignition, Smoke (density per fuel), Max Temperature, Flame Vorticity, Smoke Color | direct |
| Pressure per Fuel (explosive push) | none | gap: approximated in the Explosion preset with a short Wind or Force pulse |
| Density dissipation | Dissolve, Time, Slow (logarithmic = C4D's relative) | direct |
| Temperature / Fuel / Colour dissipation, velocity damping | none | gap |
| Fluid Force Factor (Pyro pushes cloth or bodies) | none (Mantaflow is one-way) | gap |
| Device CPU / GPU | none (Mantaflow is CPU only) | gap; the row says so |
| Precision 16 / 32 bit | Cache Precision / OpenVDB data depth | direct |
| Advection modes, pressure solver | none exposed | gap |
| Channels Off / On / On Export + Cache | Cache Type (Replay / Modular / All), Directory, Format (OpenVDB), Bake / Resume / Free | Blender caches all channels, not per channel |
| Initial State (Volume Set) | Bake, then Resume from a frame | close |
| Upres | Noise bake (Modular cache) | direct |
| Viewport display | Domain Viewport Display (thickness, slice, colour mapping) | direct |
| Guides (Blender only) | Guides | own tab on the Output |
| Liquid mesh, particles (Blender only) | for the Liquids object | the same Domain code |

## Gravity

Mantaflow's gas buoyancy works against the scene's gravity, and Blenda keeps scene gravity at 0 until a Gravity
object exists. So the first Fluid Flow tag also adds a Gravity object, as the first Rigid Body tag does.

## The one real difference: the box

C4D's Pyro space has no edges. Mantaflow needs a Domain box. Blenda hides the work, not the box:
- **Auto Size** (on by default): when you tag an object or bake, the box is fitted around every emitter over the whole
  frame range, padded, with Adaptive Domain on. It's written as the box's own location and scale, so plain Blender has
  the same box.
- The box shows in the viewport as a thin frame, so you can see it and drag it.

## A few clicks (the rocket-launch test)

1. Select the rocket's engine object (or its nozzle polygons) and choose **Fluid Flow** (Fire + Smoke).
   This makes the Flow modifier, the sized Fluid Domain, the Smoke & Fire material and the cache folder.
2. Pick a preset in the Asset Browser (**Rocket Launch**, Campfire, Torch, Explosion, Smoke Plume) or keep the default.
3. Press Play to preview, or **Bake**. In Render Settings, **Render Smoke & Fire** sets the Cycles volume settings.

The Smoke & Fire material's sliders (Flame Length, Contrast, Detail, Brightness, Smoke Density, Colour) drive the colour ramp
and multiply nodes in the Principled Volume tree, as in the reference video.

Owner: the dynamics session. MAIN keeps this table current.

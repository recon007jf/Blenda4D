# Blenda 4D workflow tools

Contributed by Moha20106, with AI-assisted development. These optional prototypes adapt familiar motion-design modeling controls to Blenda 4D. We welcome reuse, editing, redesign and partial integration under GPL-3.0-or-later. The project can choose individual tools and change their names, shortcuts and placement.

## Testing Instructions

Review one proposed module at a time in an isolated Blenda 4D profile with a copy of a scene. The reference environment used Blender 5.2.1 LTS and Blenda 4D 1.0.11. Each individual pull request identifies its source, a test case and the expected result.

1. Record the original selection, geometry, viewport state or key binding involved in the test. Allow any toolbar registration timers to finish.
2. Exercise the command in the relevant mode using the cases below. Compare the result with the baseline. Check a second selection or a cancelled operation where applicable.
3. Switch layouts, reload a file and disable the module. Check for duplicate controls, lingering handlers and shortcuts that still intercept input.
4. Review which parts could use existing Blenda 4D registration points before integrating the proposal.

These modules are outside the shipped extension and opt in individually. Several wrap private toolbar, menu or manager functions and depend on registration order. Before native integration, move those hooks into supported registration points, scope keymaps to Blenda mode and test disabling, reloading and the layout switch. The public edition substitutes built-in symbols and existing project icons for local artwork. No profile, project scene, or recovery archive is required.

## What to review

| Module | Where to look and what to try |
| --- | --- |
| polygon_commands_local (1.4.1) | Select a face and right-click. Draw with Polygon Pen, create a point, close a hole, thicken, inset, subdivide, poke, weld, stitch, optimize, split to a copy or disconnect in place. Also includes smoothing, flattening, point order, normals and N-gon commands. Curve edit mode has a two-point weld. |
| selection_local | Store vertex, edge and face selections. Shift updates a tag. Double-click restores the matching selection mode. Check Select, Update, Hide, Show, Solo and Show All. |
| fit_circle_local | Drag to fit a perimeter in mesh edit mode. Shift-drag rotates the ring. Check interior vertices stay in place. |
| bridge_local | Toolbar shortcut for the existing selection-based bridge command. |
| axis_soft_local | Modeling pivot offsets and proportional editing in mesh edit mode. Restore the pivot after use. |
| enable_axis_local | Object origin editing and temporary component pivots. Test on a regular mesh and an editable parametric cube. |
| axis_center_local | Object-mode bounds offsets from −100% to +100% with a separate repeat button. |
| geo_axis_b4d | Geometry and pivot placement options in the create column. |
| dtf_blenda | Place selected objects on the floor. |
| mesh_tools_b4d | Make editable, reset transforms and separate loose mesh islands. |
| protection_b4d | Transform lock controls through a protection tag. |
| studio_sym | Symmetry, selection, solo, hierarchy and automatic isolation controls. |
| studio_ten | Preview output, render controls and queue, passes, material tools, scale reset and join. |
| Live Render Viewer | See [#148](https://github.com/recon007jf/Blenda4D/pull/148) for the current floating viewer and Dome Light action. The separate [Sky Details draft](https://github.com/recon007jf/Blenda4D/pull/149) covers HDRI contribution controls. |
| bake_blenda | Object context menu for Alembic export and reimport. Pick a fresh file path and check the source remains intact. |
| workflow_cut_shortcuts_v1 | K then J for bisect, K for knife or L for loop cut. |
| workflow_Quad_View_V7 | Middle mouse view switching. Check navigation conflicts before enabling. |
| workflow_snap_shortcuts_v2 | P opens snapping settings. Shift+S toggles snapping. |
| workflow_U_shortcuts_v1 | U prefix for modeling. See the viewport header for the second key, including S for subdivision and U for untriangulation. |
| workflow_viewport_shortcuts_v1 | N then A for solid, B for wires or Q for gray override. |

## Manual observations and outstanding checks

The following observations are from the development setup on Windows. The publication copy has syntax checks. Repeat visual tests with its substituted icons before merging.

* Stitch and Sew: on a quad drag one edge onto its opposite. The destination is retained. Ctrl places the seam at the midpoint. On two separated quads Shift-drag between the facing edges created one connecting face. Check reverse direction, uneven boundaries and undo separately.
* A quad produced four triangles with Poke or four quads with Subdivide. Split retained the source and added a copy. Disconnect detached geometry inside the mesh. Untriangulating a triangulated pentagon gave a quad plus a triangle, or a single pentagon with Create N-gon. Refreshing internal triangulation does not guarantee a particular diagonal.
* Basic pen drawing produced three-, four- and five-sided faces. Automatic welding and coincident curve points need further coverage. A neighboring pair on a Bézier curve merged in the trial. Curves with shape keys are excluded.
* Selection updates were exercised after adding and removing elements. Fit Circle was exercised in all three component modes. On a 4×4 face patch the 16 boundary points formed a circle while the nine inside stayed fixed.
* The live viewer followed geometry, material, light and zoom changes. Pause switches to solid display. Alembic import reproduced test cube motion and scale. Face selections depend on matching topology.
* Before integration check selected and unselected solid and rendered views, both UI styles, manager rows, key conflicts, save/reopen and full switch restoration. The individual proposals remain open for integration review.

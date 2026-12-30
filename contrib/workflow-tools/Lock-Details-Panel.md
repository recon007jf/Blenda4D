# Lock Details Panel 1.0.0

Keep an element editable in the Blenda 4D **Attributes** panel while you select something else in the viewport or Object Manager. For example, keep a light's intensity in view while you select the meshes it illuminates. You can still move the selected meshes in the viewport.

## Testing Instructions

Review the [panel module](addons/lock_details_panel.py) in an isolated Blenda 4D profile. The reference checks used Blender 5.2.1 LTS and Blenda 4D 1.0.11 on Windows.

1. Select a light and lock **Attributes**. Select a mesh and edit the displayed intensity. Only the light should change, and the mesh should stay selected.
2. Narrow the panel and try a long name. The padlock should stay at the right end of the menu row. The name should shorten on its own line and extra menus should move into the overflow menu.
3. Unlock the panel. It should immediately show the selected mesh. Repeat with two panels and confirm their locks operate independently.
4. On a scene copy, delete the locked target and switch scenes. Check that the panel releases stale references. Disable and re-enable the module and check for duplicate controls or drop handlers.

The add-on works independently of Area Light Update. If you use a version of Area Light Update with its own lock, disable that version before enabling this add-on. The optional Project workflow was tested with Area Light Update 1.1.8. The Project tab comes from that separate add-on.

## Use the lock

| Button | What happens |
| --- | --- |
| Open padlock · **Lock Details Panel** | Click to keep the current element in this panel. |
| Closed padlock on a red background · **Unlock Details Panel** | Click to show the current selection again. |

Hover over the button to see its next action. While locked, switch tabs normally. Check the name above the tabs to see which element receives your edits. Each lock belongs to a window and panel. Renaming an object keeps the lock. Deleting it, changing scenes or loading a file clears the lock. Locks last for the session.

### Try it

- **Light and objects** — Select a light and lock its General page. Select a mesh, then change the light's intensity. Unlock to see the mesh. With a compatible Project tab, lock the light and use **Add Selected** to assign multiple selected objects to it.
- **Materials and tags** — Pick a material or tag and lock its page. Select another object. You can still change the original material or work through the original material tag's Basic, Tag and Coordinates tabs. Edits to a shared material affect every object using it.
- **Multiple objects** — Select two meshes and lock the panel. Select a third mesh. On the locked Phong page, choose **Smooth**. The first two meshes should change while the third stays selected and unchanged.
- **Animation** — Lock a key or track and inspect another object. The locked key page lets you change the value or interpolation. Unlock before moving a key to another frame.

## Scope and compatibility

Multi-edit covers compatible Blenda 4D settings and supported node inputs on objects of the same kind. It skips animated targets, playback and renders. Transform values are excluded from this copying. Some actions require Object Mode, and UV commands that depend on the active selection can be unavailable until you select the locked objects again. Tool and last-operation pages depend on their original context.

This optional module uses internal Blenda 4D panel and drop handlers. It also guards against repeated attempts to move the visibility modifier past a modifier pinned to the end of the stack. Disabling the module removes its hooks. Test upgrades on a copy of your scene, especially with other add-ons that replace the Attributes panel.

## Verification

The final interactive Blender run passed 111 checks. They covered meshes, a camera, four light types, an empty, a curve, text, material and object tags, keys, tracks, tab switching, multi-edit, Project selection, IES profile loading and removal, and recovery after deletion or a scene change. The visibility test checked the evaluated mesh before and after switching it back on with **Smooth by Angle** pinned last.

The menu was also checked visually at 238 and 378 pixels wide and with a 63-character light name. Disabling and re-enabling restored the handlers without duplicate registrations. Additional combinations of sculpt tools, third-party pages and multiple windows remain unverified.

Licensed under GPL-3.0-or-later.

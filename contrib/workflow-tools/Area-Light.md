# Area Light Update 1.1.18

**Place lights in the Solid viewport, then check the result in Cycles.** You can see the pool of light move across a model while you position a planar Area Light in Perspective. The two views below use the same camera angle, objects and 500 W key. Only **Illumination** changes.

| Solid · Illumination off | Solid · Illumination on |
| --- | --- |
| ![Studio shading on the two spheres with the Area preview off](images/area-light/viewport-off.jpg) | ![A warm key reaches the left sphere and the plinth in Solid shading](images/area-light/viewport-on.jpg) |
| ![Viewport Preview with Illumination off](images/area-light/illumination-off.png) | ![Viewport Preview with Illumination on at a multiplier of one](images/area-light/illumination-on.png) |

[Testing Instructions](#testing-instructions) · [Viewport](#viewport-lighting) · [General](#color-and-power) · [Gobo](#gobo-texture) · [Details](#shape-and-aim) · [Contributions](#contributions) · [Rays](#ray-controls) · [Shadow](#shadow) · [Project](#project) · [Mesh](#mesh) · [Passes](#passes-and-export)

## Testing Instructions

Use a copy of a Cycles scene with a matte object, a glossy object and a single planar Area Light. The [review module](addons/area_shadow_072.py) and the [1.1.18 archive](downloads/Area-Light-Update-1.1.18.zip) contain the same source. Use one copy in an isolated Blenda 4D profile.

1. In **Solid → Studio**, switch **Details → Viewport Preview → Illumination** off and on. Move the light. The lit area should follow the source.
2. Compare 125 W at **Illumination Adjustment** 1.000 with 500 W at 0.250. The preview should look the same. At a fixed 500 W, changing only the adjustment should leave Cycles output and light passes unchanged.
3. With **Shadow Strength** off, reduce **Specular** and restore it. Check the highlight on the glossy object and confirm that all four sliders remain available.
4. Switch **Project** between **Include** and **Exclude** for one receiver. Check the result with a second light in a separate group. Only the edited source should change.
5. Assign a mesh emitter in a scattering medium. Compare **Volume Direct** with its Volume weight at 0, 0.5 and 1. Compare saved group passes from the same frame with the viewer’s EXR extraction. Live solo is an approximation.

For integration review, switch layouts and disable the module. Check that the lighting overlay disappears and that the host controls return without duplicate rows.

## Viewport lighting

In Object Mode, open a **Solid** Perspective view with **Studio** lighting and **Specular Highlight** enabled. Use Material, Object or Single color and turn off X-Ray and clipping. In **Details → Viewport Preview**, leave **Illumination** on (the default for planar lights). Move or rotate the light, then adjust its size, spread, color or power. Watch where the light lands before opening a render window.

**Intensity** sets actual power. **Exposure** scales it by two per stop. **Illumination Adjustment** multiplies the brightness of this preview only. Leave it at **1.000** to follow the light. For example, the following two combinations produced identical Solid images in this scene. Their Cycles power differs by a factor of four at equal exposure.

| 125 W × 1.000 | 500 W × 0.250 |
| --- | --- |
| ![General showing the lower 125 watt intensity](images/area-light/intensity.png) | ![Details showing the quarter-strength display multiplier](images/area-light/adjustment.png) |

| Both settings produce this view | Adding a cool light on the right |
| --- | --- |
| ![A weaker warm pool of light on the same subjects](images/area-light/viewport-125w.jpg) | ![A cool strip light complements the warm key in Perspective](images/area-light/viewport-two-lights.jpg) |

| Guide settings | Selected light in Perspective |
| --- | --- |
| ![Wireframe, display colors, guide plane and preview distance](images/area-light/guides.png) | ![A wireframe outlines the selected light and its spread over the subject](images/area-light/viewport-guide.jpg) |

Turn on **Overlays** and select the light to see its guides. **Wireframe** draws the outline. **Guide Color** and **Blend Object Color** adjust the guide tint. Expand **Guide Plane** and set **Preview Distance** to inspect coverage at a chosen distance. The illustrated spread is 52°. The guide caps its angle at 120°.

Solid estimates direct diffuse lighting. Check reflections, shadows, textures, volumes and mesh emission in **Cycles Rendered**. The preview has guardrails of 24 eligible lights, 2,500 view-layer objects and 1.8 million visible mesh corners. If it reports a limit, switch to Rendered. Preview brightness and guides leave final renders and passes unchanged.

## Object setup

| Basic | Coord. |
| --- | --- |
| ![Basic tab with presets, object name, layer, visibility and display color](images/area-light/basic.png) | ![Position, rotation order, rotation and scale on the three axes](images/area-light/coordinates.png) |

Use **Load/Save Preset** to reuse settings. **Name**, **Icon File / ID** and **Icon Color** identify the object. **Layer** organizes it. **Visible in Editor** and **Visible in Renderer** override the inherited state independently. **Use Color** chooses whether to use the display tint, inherit the layer color or leave it off. **Display Color** sets that tint. **X-Ray** keeps the object visible through other geometry. **Coord.** sets position, rotation and scale per axis. Choose **Rotation Order** before animating Euler rotations. Diamonds mark properties that accept keyframes.

## Color and power

![General with a warm 5100 K setting and 660 W intensity](images/area-light/general.png)

Choose **Area** as the light type. Set **Color**, then enable **Use Temperature** for a Kelvin adjustment. Set **Intensity** in watts and use **Exposure** for stop changes. **Shadow** shares the **Cast Shadows** switch in the Shadow tab. **Visible in Render** controls whether the source can appear to camera rays.

## Gobo texture

Open **General → Gobo texture** between Temperature and Intensity. Enable the effect and select an image. The arrow folds the controls without removing the mask.

| Select an image | Fit the mask |
| --- | --- |
| ![Empty image slot under Gobo texture](images/area-light/select-gobo.png) | ![Loaded window mask, amount, alpha, inversion, tiling and UV settings](images/area-light/gobo.png) |

- **Use Alpha** multiplies the image color by its alpha. **Invert** reverses the mask. **Amount** blends the filtering effect from zero to full strength. Match **Color Space** to the file.
- **Outside Image** controls UVs beyond the image boundary. Black cuts off the projection, Repeat tiles it, Mirror alternates its direction and Extend holds the edge pixels.
- **Scale U/V** changes each axis independently. **Rotation** turns the pattern. **Offset U/V** positions it without moving the light.

| Clear light | Window mask |
| --- | --- |
| ![Copper sphere and platform lit without a texture](images/area-light/no-mask.jpg) | ![A rotated window pattern crosses the sphere and platform](images/area-light/window-mask.jpg) |

Both renders use a 4° spread. The example on the right uses the first frame at full strength with alpha and 12° rotation.

### Animated textures

![Ping-Pong playback of a 16-frame sequence at 24 fps for three loops](images/area-light/animation.png)

Load the first numbered image or a movie. Check the file path and use **Reload Image** after an external edit. **Detect Frames** reads the available length. **Start** sets the first scene frame, **Frames** sets the clip length and **Frame Offset** shifts the source. **Off** keeps a still. **Simple** plays forward, **Loop** repeats and **Ping-Pong** reverses at each end. **Source FPS** of zero follows the scene. **Loops** of zero allows unlimited repetition.

## Shape and aim

| Free rotation and full contributions | Aimed rectangle with mixed contributions |
| --- | --- |
| ![Empty Target field, all four contributions at one and no group assigned](images/area-light/new-light.png) | ![Copper target, rectangular source, 105 degree spread, 12 metre distance and Key group](images/area-light/details.png) |

Leave **Target** empty for manual rotation. Drop an object into the field or use the eyedropper to track it. Clear the field with **×** to release it. A **Rectangle** has separate **Size X** and **Size Y** controls. Choose [Mesh](#mesh) to use an existing model.

| Square · side | Disk · diameter | Ellipse · two axes |
| --- | --- | --- |
| ![Square emitter size](images/area-light/square.png) | ![Disk emitter diameter](images/area-light/disk.png) | ![Ellipse width and height](images/area-light/ellipse.png) |

**Spread** narrows the emission cone. **Same Power at Any Size** holds total power steady as the emitting area changes. A larger source generally softens the shadow edge. **Inverse Square** is the physical starting point for falloff. For an artistic falloff, **Linear** decreases evenly with distance and **None** removes distance attenuation where supported. **Limit Distance** exposes a distance cutoff where supported. For a controlled fade in Cycles, use [Distance fade](#ray-controls).

| Linear falloff | None |
| --- | --- |
| ![Linear selected in Falloff](images/area-light/linear.png) | ![None selected in Falloff](images/area-light/constant.png) |

## Contributions

The four **Details** sliders are available immediately in Cycles, including on mesh lights. Keep **Shadow Strength** off if you only need the sliders. Start at 1, try 0.5 and set 0 to remove that contribution. Indirect paths and other lights can still reach the same object.

| Slider | What to look for |
| --- | --- |
| Diffuse | Light on matte surfaces, such as the blue sphere. |
| Specular | Reflected highlights. Put the source where it can reflect into the camera. |
| Transmission | Light through a transmissive surface such as glass. |
| Volume | Light scattered by a medium. Add fog or a volume shader to evaluate it. |

| Specular 0 | Specular 1 |
| --- | --- |
| ![Copper sphere without the key reflection](images/area-light/specular-0.jpg) | ![The key reflection returns on the copper surface](images/area-light/specular-1.jpg) |

Enter a unique **Light Group** name for each pass, using 1–48 UTF-8 bytes without dots or slashes. Edit the parent Area Light. Intermediate weights and partial shadows can use internal light objects that share the group. Use an unanimated, single-user light data block with one top-level Emission node for this workflow.

## Ray controls

![GI contribution 0.65, GI depth two, camera contribution 0.40 and distance fade from two to nine metres](images/area-light/rays.png)

- **GI contribution** scales paths beyond the first bounce, including secondary reflections and refractions. Enable **Limit GI depth** to set **GI Max Depth**. Zero keeps direct lighting.
- **Camera contribution** scales what a camera ray sees when the emitter is visible. Visibility has its own switch.
- **Distance fade** adds linear attenuation along the current ray segment, starting at **Falloff Start** and reaching zero at **Falloff End**.

### Camera surface

| Create | Adjust or remove |
| --- | --- |
| ![Create Camera Surface action](images/area-light/create-surface.png) | ![Camera Surface visibility, native overlap control, contribution and removal](images/area-light/camera.png) |

Use **Create Camera Surface** to show a luminous front face in the shot. It follows the light's transform, dimensions, color and power. Adjust **Camera contribution** for brightness. Use **Hide overlapping native light** if both sources appear on camera. **Remove Camera Surface** restores the previous camera visibility. Recreate the surface after changing shape.

### Intensity units and light graph

![Converting 1400 nits at 250 lumens per radiant watt to 25.41825 watts](images/area-light/units.png)

**Convert Intensity Units** sets base watts once, before exposure and filters. Choose the supplied unit, such as lumens, nits, radiance, luminous exitance or on-axis candela. For photometric input, use the luminous efficacy of the emitted spectrum. The illustrated 1.4448 m² face at 1,400 nits and 250 lm/W yields 25.41825 W. Use a normalized, single-user source with 180° spread for area-dependent conversion. Recalculate after resizing. **OK** applies the value. **Cancel** keeps the old power.

| Open | Return to the scene |
| --- | --- |
| ![Unit conversion, graph access, Max Bounces, Multiple Importance and Shadow Caustics](images/area-light/graph-tools.png) | ![Restore 3D Viewport control](images/area-light/restore.png) |

![Light shader graph with Emission connected to Light Output](images/area-light/graph.jpg)

Use **Enable Light Nodes** if offered. **Open Graph in 3D Viewport** switches the largest 3D view to the Shader Editor. A graph edit affects one source. Use **Restore 3D Viewport** when finished. **Max Bounces** limits indirect travel. **Multiple Importance** helps sample the source. **Shadow Caustics** also requires suitable caster and receiver settings.

## Shadow

| Enable continuous control | Set the shadow weight |
| --- | --- |
| ![Enable Shadow Strength in the Shadow tab](images/area-light/shadow-enable.png) | ![Cast Shadows enabled with Shadow Strength at 45 percent](images/area-light/shadow-strength.png) |
| **100%** · full shadow | **45%** · lighter shadow |
| ![Full contact shadow beneath the spheres](images/area-light/shadow-100.jpg) | ![The same scene with reduced shadow weight](images/area-light/shadow-45.jpg) |

Turn on **Cast Shadows**, choose **Enable Shadow Strength** and adjust the slider. At 0% the light casts no shadow. At 100% it casts its full shadow. Use emitter size to change softness. In the host’s EEVEE preview, **Soft Shadows in Viewport** enables jittered shadows. **Overblur** adds softness and **Filter** smooths the edges. **Resolution Limit** sets the shadow map detail limit. **Absolute Resolution** keeps that limit independent of light distance. Cycles uses its own sampling.

## Project

Choose **Include** to restrict a channel to listed objects or **Exclude** to leave those objects out of that channel. Drop one or more objects onto **Drop objects here**, or use **Add Selected**. With the eyedropper, Shift-click to pick multiple objects, then press Enter. Escape cancels.

| Exclude · mixed rows | Include · same rows |
| --- | --- |
| ![Exclude with distinct light, shadow and child settings for three objects](images/area-light/project-exclude.png) | ![Include using the same three object rows](images/area-light/project-include.png) |

Read each row from left to right after the object name. A red button skips that rule for the row.

| Icon | Function | Example above |
| --- | --- | --- |
| Bulb | **Light Linking** controls direct receivers. | Copper only changes the lighting list. |
| Circle | **Shadow Linking** controls which objects can cast shadows from this source. | Cerulean only changes the shadow list. |
| Hierarchy | **Apply to Children** extends the row to descendants. An explicit child row takes priority. | Plinth affects both lists without its children. |
| × | Remove the row. | The object stays in the scene. |

For a simple test, keep one **Copper** row, enable Light Linking and switch off Shadow Linking on that row. Change only **Mode**. Look at the other sphere and the platform as well as the copper sphere.

| Exclude Copper | Include Copper |
| --- | --- |
| ![Copper excluded from direct light](images/area-light/project-one-out.png) | ![Copper included for direct light](images/area-light/project-one-in.png) |
| ![Light reaches the other subjects while copper is excluded](images/area-light/exclude-copper.jpg) | ![The key is restricted to copper](images/area-light/include-copper.jpg) |

With no direct receivers in an active Include list, the light has no direct targets. **Matte Shadow Illuminator** allows direct lighting on Cycles shadow catchers within the selection. **Reset** restores links saved before the first Project edit. After deleting an object, use **Remove missing rows** to clear its stale entry.

![A deleted object appears as Missing object with a cleanup action](images/area-light/missing.png)

## Mesh

Select **Details → Area Shape → Mesh**. The planar light outline disappears. Pick an existing editable mesh with faces in the new **Mesh** field. The selected geometry becomes the emitting surface. The managed modifier preserves its material slots. Clear the field or choose a planar shape to release it.

| Assign geometry | Control emission |
| --- | --- |
| ![Empty Mesh field and eyedropper directly below Area Shape](images/area-light/mesh-slot.png) | ![Mesh General with color, gobo, intensity and exposure](images/area-light/mesh-general.png) |
| **Set contributions and ray behavior** | **Link receivers** |
| ![Light ribbon assigned with individual weights and a Key group](images/area-light/mesh-settings.png) | ![Mesh light includes Copper and Plinth with separate shadow rules](images/area-light/mesh-project.png) |

Use **Same Power at Any Size**, the four contribution weights, **Light Group**, **Ray controls** and **Project** as needed. Use the mesh transform to place the source. Planar controls such as Target, Spread, Temperature, Falloff, the Shadow tab and viewport guides are hidden in this mode.

![A ribbon of geometry used as a light source in Cycles](images/area-light/ribbon-light.jpg)

In 1.1.18, the actual mesh carries positive **Volume** weights. This avoids a coincident copy of the emitter on that ray path. Compare the Volume Direct pass when adjusting a mesh light in a scattering medium.

## Passes and export

Assign a unique **Light Group** to each source you want to isolate. Render the complete scene. In Live Render Viewer, open the **Combined** menu and choose a group from the same frame. Keep the other sources in the scene when checking saved passes. Hiding an emitter can change what other rays see.

| Combined · full scene | Volume Direct · scattered light |
| --- | --- |
| ![Full first frame of the 4K animation, reduced for the guide](images/area-light/combined.jpg) | ![Volume Direct on the same frame](images/area-light/volume.jpg) |
| **Key** | **Fill** |
| ![Key group from the full render](images/area-light/pass-key.jpg) | ![Fill group from the full render](images/area-light/pass-fill.jpg) |
| **Mesh** | **Sky** |
| ![Contribution from the mesh group](images/area-light/pass-mesh.jpg) | ![World lighting in the Sky group](images/area-light/pass-sky.jpg) |

### Optional precise export

![Two-layer test setup and two-render EXR export](images/area-light/exr.png)

Enable **Live Render Viewer** for EXR export. With a planar shadow pair active, open **Blender Properties → Light Data → Area Light Update**. **Precise EXR (2 renders)** writes the weighted result to **Precise.exr**. The last Render Result can show the unshadowed reference. Inspect the exported file for the combined result.

**Prepare two-layer F12 (test copy only)** changes the view layers and compositor. Use a separate test copy with one Cycles view layer, distinct groups and no existing compositor. After F12, use **Export F12 groups (EXR)**. Return to the pre-setup copy if the light layout changes.

## Validation notes

The 4K test covered 240 frames at 3840 × 2160. The images above are reduced for display. In 40 sampled group checks across 1.1.17 and 1.1.18, the viewer's extracted RGB values matched the saved passes exactly. The live Sky solo was about 7.74% brighter than the full-scene Sky pass in this setup. Use the full-scene EXR for compositing.

On a repeated 4K render of frame 121, relative pixel L1 variation in Volume Direct fell from **0.1272%** in 1.1.17 to **0.0197%** in 1.1.18. A separate high-sample run still measured **0.1286%** in 1.1.18. These measurements describe this scene and hardware. Repeated renders can vary.

# Icons for the Modern interface style

These pictures are used only in Blenda 4D's Modern style (`style.py`). Classic never loads them.

## Bluerei's icon set

The icons in `source/bluerei/` (and their PNGs in `set/` under the same names) were designed for Blenda 4D's Modern
interface by **Bluerei (Marden Blake)**, 2 December 2026. Thank you, Bluerei.

Licence: on 4 December 2026 (Discord DM, 3:57 PM PT) Bluerei wrote "I agree to the icons being released under
GPL-3.0-or-later." He was told beforehand that 93 icons in `source/blenda/` were drawn after his style, and his
agreement covers his set and those icons. The screenshot is kept with the Blenda 4D project records.

Public domain: on 9 December 2026 (Discord DM, 10:35 AM PT) Bluerei was asked whether his icon set, plus the 93 icons
drawn in his style, could be released under CC0 so anyone can use them freely, and he replied "yep go for it". So
everything in this folder (his set, the icons drawn after his style, and the switch pictures) is released as Public
Domain (CC0 1.0, https://creativecommons.org/publicdomain/zero/1.0/). Credit to Bluerei is kept here and in the
listing as thanks. The screenshot is kept with the Blenda 4D project records.

Three of his deformer icons share a name with another of his icons, so their PNGs are named `deformer_camera`,
`deformer_mesh` and `deformer_spline`.

## Icons drawn for Blenda after Bluerei's style

The icons in `source/blenda/` were drawn for Blenda 4D by its contributors, for the buttons his set does not cover yet,
following his palette and line style. Each name starts with its family: `s_` splines, `m_` MoGraph, `e_` effectors,
`d_` deformers, `v_` volume, `l_` lights, `env_` environment, `pt_` particles (coral, a family of their own), `c_` command bar, `t_` tools. `camera_tag` and
`camera_tag_off` are his camera in the tags' light grey, filled and as an outline: the Object Manager's camera switch
is filled while you look through that camera. If Bluerei draws any of these, his replaces ours: give
his file the same name in `icon_map.py`.

## Other pictures

- `switch_on.png`, `switch_off.png`: the on/off switch, drawn for Blenda 4D by `tools/modern_icons.py`.
- `hierarchy.png` and `shadow_link.png`: the glyphs of the Shading tab's Children toggle and of the Shadow Linking
  button, supplied by TenPM10-hub on 28 December 2026 (kept as received in `source/lsl/`, from
  `ASSETS/LSL/Hierarchy_Icon_AE_v01.png` and `ASSETS/LSL/ShadowLinking_Icon_AE_v01.png`). Box-downscaled to
  128x128 and kept in their original colour, which reads more clearly than the flat greys they replaced.
  `hierarchy.png` replaces the user-supplied `icon-ref-04.png` picture of 17 December
  2026, which in turn replaced the `tools/modern_hierarchy.py` drawing. TenPM10-hub confirmed on 28 December
  2026 that both pictures are their own work, made in After Effects, with the source project file kept. They ship
  under this add-on's GPL-3.0-or-later like the rest of the folder.

## Rules

Which button shows which picture is in `blenda4d/icon_map.py`. Icons from other designers are added only with their
written permission to distribute them under the GPL-3.0-or-later, like the rest of this add-on, and only when they
are the designer's own work (never traced or adapted from another program's icons).

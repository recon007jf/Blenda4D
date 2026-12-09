# Blenda 4D 1.0: release checklist

> **RELEASED Wed Dec 9 2026** (Joseph moved it up from Dec 25). GitHub v1.0.0, Discord, extension list, site, YouTube film, waitlist email, X, Blender Artists, BlenderNation and press all went out that day. Full log: `blenda_1_0_docs/launch/run_sheet.md`, section "What actually went out". Still open: issue #80 (Delete on a non-material tag, code in 8323f2e, not yet tried in the real interface).

Joseph (Dec 4): get 1.0 READY as early as possible. Being ready early does not mean releasing early: publishing stays Fri Dec 25 unless Joseph changes it. Dec 11 (freeze), Dec 14 (merge) and Dec 16 (ready) are now the
latest dates, not targets. Publishing still needs his typed go. Owner of this list: MAIN.

## Features (all on modern-ui)

| Area | State on Dec 4 | Owner |
|---|---|---|
| Modern look, default; Classic switch | Built | modern-ui |
| Palettes you arrange, layouts keep palettes / dock sides / tab groups / sizes | Built | modern-ui |
| Tabs, split managers, floating Material Manager / Asset Browser | Built | modern-ui |
| Particles: emitters, forces, Looks, presets (Asset Browser) | Built; second preset batch open | particles |
| Dynamics: Rigid / Soft / Collider / Ghost tags, presets | Built; "exactly as C4D 2027" check open | dynamics |
| Volume Shaper / Skin / Filter | Built | volume-builder |
| Layers, Variations | Built (Layers shipped in 0.1.58.7) | done |
| Tags: Vertex painting, the 16 extra tags, Pose Morph | Built | tags-1-0 |
| Open .c4d files, read-only, clean-room (brief: ~/Documents/AI_Experiemnts/c4d_cleanroom/BRIEF.md): meshes, hierarchy, primitives, cameras, lights, basic materials, keyframes | In modern-ui Dec 4: File › Open Scene File (.c4d)… and File › Import › Scene File (.c4d); all 208 test files open, 0 failures (reader repo 67f8b2e) | c4d-cleanroom |
| Nothing hidden: plain Blender data shown in the Object Manager | Built | nothing-hidden |
| Render Viewer Color tab: color correction, effects, movies | Built (1d5ec1e) | MAIN |
| Export to After Effects (Joseph, Dec 3): one script (.jsx) rebuilds a render in After Effects: the images, each pass and each Cryptomatte as its own EXR sequence, the moving camera, the lights, and a null or solid for every object with an External Compositing tag. Render > Export to After Effects..., File > Export, and a right click on a Render Queue job | Built and committed Dec 7; UI approved by Joseph Dec 7. `tools/tests/ae_export_engine.py` 86 checks (Blender 5.2 and 5.3) and `ae_export_ui.py` 45 checks (Classic and Modern) pass on macOS; `render_queue_ui.py` still passes (72 + 4). Run in After Effects 2027 (27.0.1) on Dec 7: no errors, nulls and the solid stay on their objects (worst 0.0025 px over 24 frames, also with 2:1 pixels), Cryptomatte and Depth read; two faults it showed are fixed (first frame number, rebuild too bright). Not tried there: picking a matte by hand, older After Effects, Windows. Open: the Multi-Pass page has no Cryptomatte or light-pass rows | ae-export |

Each owner reports what is left and the earliest date for it (asked Dec 4, about 2 PM PT).

## Release steps

1. Feature freeze on modern-ui: the day the last owner reports done.
2. Modern UI regression run (all tests, Mac + Windows + Linux).
3. Joseph's walk-through in the Blenda 4D Modern test app; fixes land on modern-ui.
4. Merge modern-ui into main. A trial merge on Dec 4 found 8 small conflicts in 5 files. Each resolves to modern-ui's
   side, and the manifest takes main's version line. Resolutions are recorded with git rerere. Main's 48 commits are
   already in modern-ui.
5. Version 1.0.0 in blender_manifest.toml; tag v1.0.0; build the extension zip; quick run on main.
6. Release notes, site page and video staged.
7. Bluerei (Marden Blake) written GPL OK for the icon set: DONE, Discord DM Dec 4, 3:57 PM ("I agree to the icons being released under GPL-3.0-or-later."); noted in icons_modern/NOTICE.md.
8. Joseph's typed go to publish, with a date.

## Reports (Dec 4) and earliest done dates

| Owner | Left | Earliest done |
|---|---|---|
| nothing-hidden | 2nd modifier tags (Dec 4), Drivers tag (Dec 5), plain-Blender collections (Dec 6; look needs Joseph) | Sun Dec 6 |
| volume-builder | ALL done Dec 4: core f428b0e, folders f4707b0, field masks bf2f74c | done Dec 4 |
| particles | batch 2 done Dec 4 (b109269); 9 Looks + thumbnails Dec 4 ~7 PM; tuning Sat Dec 5; Smoke & Fire / Liquid versions 1 day after dynamics lands them | Sat Dec 5 (+Smoke & Fire / Liquid) |
| dynamics | Connector done (a21f554); Smoke & Fire done (0eb212a, renamed 7a1ea10); Liquids done Dec 4 (946333b); Rope Dec 8; Target Length Dec 9; cloth-rigid coupling Dec 10 | Thu Dec 10 |
| modern-ui | customization done (palettes_ui 21/21, layout_arrange_ui 19/19); regression today, again after freeze | Fri Dec 4 |
| tags-1-0 | nothing: approved list done and committed | done Dec 4 |

Joseph (Dec 4): "no lets not leave any thing out". All extras are IN 1.0:
- dynamics: Smoke & Fire and Liquids (Blender's Fluid), best-possible two-way cloth-rigid coupling (measured, honest result)
- particles: Smoke & Fire / Liquid versions of the smoke, steam, explosion and water presets and Looks (on dynamics' Fluid work)
- volume-builder: folders in the Shaper's Objects list, field masks on filters
- nothing-hidden: a second Boolean / Delta Mush / Point Cache as its own tag (agreed with tags-1-0), drivers, plain-Blender collections
New dates: waiting for each owner's report.

## Launch video (Joseph, Dec 4: "quite involved", needs real time)

The features have to be ready early so the video gets time. Joseph approves the finished cut before Dec 16.
- Dec 5-6: script, story and shot list (Joseph approves the script)
- As each feature lands (Dec 5-10): capture its footage on modern-ui in a hidden test copy
- About Dec 11-12: first full cut, sent to Joseph in OpenFilm for timed notes
- Dec 13-15: notes fixed, final cut; YouTube listing, site and Discord copy staged
- Publish with 1.0 on Dec 25, only on his typed go

## New logo and opening animation (Joseph, Dec 4)

Marden Blake (Bluerei) redesigns the Blenda 4D logo and makes a new opening animation for it.
- Joseph (Dec 4): no brief, "let's see what he comes up with". No deadline or specs go to Marden from us. The draft
  was deleted unsent.
- The launch film, splash, add-on icon, site and Discord use his logo once it arrives. Until then they keep the current one.
- Licence: his GPL OK covers the icons only. Once he delivers, ask for his written OK for the logo and the animation,
  with Joseph's OK on the wording first.
- Owner of contact with Marden: the launch-video session.

## Held for 1.0 (Joseph, Dec 4)
- Tags menu icon fix for Blender 5.2: committed on modern-ui (1d24ee8) and main (7fad2d7); no 0.1.58.x patch release, it ships with 1.0.

# Blenda 4D 1.0: release checklist

Joseph (Dec 4): get 1.0 ready **as early as possible**. Dec 11 (freeze), Dec 14 (merge) and Dec 16 (ready) are now the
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
| Nothing hidden: plain Blender data shown in the Object Manager | Built | nothing-hidden |
| Render Viewer Color tab: color correction, effects, movies | Built (1d5ec1e) | MAIN |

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
7. Bluerei (Marden Blake) written GPL OK for the icon set: **not on record yet**.
8. Joseph's typed go to publish, with a date.

# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions follow [Semantic Versioning](https://semver.org/).

## [1.0.0] - Unreleased

### Added

- `mend`: rebuilds the leg joints of a rig that lacks a stifle, elbow or hock, or has them at the wrong height. It refuses when the rig is already good.
- Clips for the change of gait: `walk_trot`, `trot_walk`, `trot_gallop`, `gallop_trot`. The feet stay planted during the change, and the Three.js class uses them.
- Checks `tears` (skin opens along a texture seam), `leaks` (a leg pulls the skin of another leg) and `cross` (legs pass through each other). `preflight` also looks at normals and at left and right bone lengths.
- `export --fbx` writes an FBX next to the GLB.
- `OUT.clips.json` has the front and rear edge of every sole.
- Sitting (`sit_down`, `sit`, `sit_up`) and eating (`eat`) for cat, wolf, dog and fox. The cat also lies on folded paws (`loaf_down`, `loaf`, `loaf_up`) and lays its tail round its side. The Three.js class has `sit()`, `lie()`, `rest(pose)` and `eat()`.
- `OUT.clips.json` says how high the mouth is while the animal eats (`mouth`).
- Dog, experimental: the motion of the wolf.
- `preflight` checks that a clip that travels starts where the animal stands (`path`).
- Cat and cattle, tried on a model of the animal and included as examples.
- Install guide, plugin manifests, and tests of the files, the scripts and the example page.

### Changed

- The skill moved to `skills/animate-creatures/`. If you cloned an earlier version into your skills folder, install it again.
- Cattle have their own walk, trot and gallop, after Muybridge's ox and published measurements, instead of borrowed ones.
- `mend` gives hoofed animals a bent elbow and stifle, as in a good rig. A straight leg could not swing.
- `cross` looks at up to 100 moments of a clip instead of 25. Thin legs pass each other in a few frames.
- Swinging feet step around a leg that stands close.
- Skin smoothing goes by the size of the mesh faces, so coarse and fine models come out alike.
- Lying down leaves room for the udder and belly.
- Sheep and fox are marked experimental, and `animate` says so.

### Fixed

- The `path` of `walk_start` began behind the animal, so a game that followed it jumped back at the first step.
- Legs that stand at a slant were solved a little too short.
- The example measured sliding at a guessed point of the foot; it now uses the real sole.
- A species file of your own no longer puts its folder name into the game file.

### Removed

- The bear. It never lay down well and there was no model to try it on.

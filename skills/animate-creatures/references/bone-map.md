# The bone map

`detect` finds the joints from the hierarchy and the positions. Bone names are only used to notice a contradiction. It writes `map.json` and `skeleton.png`.

- **SURE**: still open the picture. Every label must sit on the joint it names.
- **UNSURE**: it lists the reasons. Correct `map.json` by hand, then add `"reviewed": true`. The later steps refuse an unsure map without it.

```json
{
  "version": 2,
  "forward": [0, -1, 0], "up": [0, 0, 1],
  "ground": 0.0, "hip_height": 0.86, "trunk_length": 0.93,
  "status": "unsure", "unsure": ["..."], "reviewed": true,
  "root": "root", "hips": "hips", "chest": "chest",
  "spine": ["hips", "spine2", "spine_03", "chest"],
  "neck": ["neck1", "neck2"], "head": "head", "ears": [],
  "tail": ["tail1", "tail2"],
  "legs": {
    "hind.L": {"hip": "...", "stifle": "...", "hock": "...", "fetlock": "...", "toe": "..."},
    "hind.R": {}, 
    "fore.L": {"shoulder": "...", "elbow": "...", "carpus": "...", "fetlock": "...", "toe": "..."},
    "fore.R": {}
  }
}
```

- Each value names the bone whose **head** (start) sits at that joint. Many rigs name bones one joint off from anatomy, so go by position, not by name.
- Directions are in Blender's world: Z up. `forward` points to the nose.
- `.L` is the animal's own left.
- `fetlock` may be left out when the rig has no bone there. `ears` and `tail` may be empty.

A leg needs four joints in a chain at least: hip, stifle, hock, foot, or shoulder or upper arm, elbow, carpus, foot. Some rigs have fewer, or put the wrist down at the paw. Then rebuild the legs:

```bash
python3 scripts/creature.py mend RIGGED.glb --species SPECIES --map W/map.json -o MENDED.glb
```

The map may still be UNSURE, but the bone at the top of each leg must be the right one. `mend` keeps that bone, puts new joints where the animal has them, and shares the skin of the leg out again. Left and right come out alike. Run `detect` on the new file and look at the picture. When the legs are already good it refuses, because rebuilding would only lose detail.

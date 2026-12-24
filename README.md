# animate-creatures

A Claude Code skill for animating animals and people so they move the way real ones do.

We built it while turning a 1,500-year-old cave painting into a game you play as a deer. The first walk looked wrong, because the deer's front legs were folding forward. What looks like a deer's front knee is really its wrist, and it only folds back. This skill makes Claude look that up first, then checks it with a script.

![A deer photographed by Eadweard Muybridge in 1887, and our deer](docs/deer-vs-muybridge.jpg)

## What's inside

| Path | What it does |
| --- | --- |
| `SKILL.md` | The order of work Claude follows |
| `references/` | How deer, horses, birds, people and cloth move. Numbers are marked as measured, read off photographs, or general knowledge |
| `assets/limits_deer.json` | Allowed range for each leg joint, by gait, with sources |
| `assets/meshy_quadruped.json` | Bone map for Meshy's four-legged rig |
| `scripts/ungulate.py` | Leg solver for hoofed animals. It places the hooves first, so the front knee can't fold the wrong way |
| `scripts/check_joints.py` | Prints PASS or FAIL for every clip on a hoofed animal |
| `scripts/check_human.py` | The same check for knees and elbows on Meshy's two-legged rigs |
| `scripts/check_verts.py` | Finds unbound or badly weighted vertices before you animate |
| `scripts/trunk.py` | Stops the belly from being dragged around by the legs |
| `scripts/contact_sheet.py` | Renders frames of a clip so you can look at it |

## Install

```bash
git clone https://github.com/zhanyuanyao-art/animate-creatures ~/.claude/skills/animate-creatures
```

Then ask Claude Code to animate or check a creature. The scripts run inside Blender in the background, so you need Blender installed. Paths in `SKILL.md` are for macOS.

## Use it with Meshy

1. Generate the animal with [Image to 3D](https://docs.meshy.ai/en/api/image-to-3d).
2. Rig it with the [Rigging API](https://docs.meshy.ai/en/api/rigging) and `animation_type: "quadruped"`.
3. Import it into Blender and ask Claude to build or check the movement with this skill.

For another rig, copy `assets/meshy_quadruped.json` and change the bone names.

## Good to know

- Passing the check means the joints are possible. It doesn't mean the acting is good, so look at the result too.
- We found no published joint angles for walking deer, so the walk limits come from measured sheep. The jump numbers come from white-tailed deer.
- The horse limits are a starting guess, not measurements.

## Sources

- Sheep walking: [PMC4269177](https://pmc.ncbi.nlm.nih.gov/articles/PMC4269177/)
- White-tailed deer jumping: [PMC13817611](https://pmc.ncbi.nlm.nih.gov/articles/PMC13817611/)
- Photographs: Eadweard Muybridge, *Animal Locomotion*, 1887, via Wikimedia Commons

# animate-creatures

Give your coding agent a 3D model of a four-legged animal. Get back a game file in which it walks, trots, gallops, jumps, turns, stops and lies down the way the real animal does.

![A horse, a deer and a wolf galloping in the example game page](docs/three-animals.jpg)

We built it while turning a 1,500-year-old cave painting into a game you play as a deer. The first walk looked wrong: the front legs folded forward. What looks like a deer's front knee is really its wrist, and in the air it folds only back. So this skill makes the agent look up the real animal first, and then proves the result with scripts.

## Try it

You need Python 3.8+ and [Blender](https://www.blender.org) 4.2+. We ran it with Blender 5.3 on macOS. Linux and Windows should work but are not tested.

```bash
git clone https://github.com/zhanyuanyao-art/animate-creatures
cd animate-creatures
python3 scripts/creature.py doctor
```

See the two example animals move, no Blender needed:

```bash
python3 -m http.server 8000 --directory examples
```

Then open `http://localhost:8000/threejs/`. W walks, Shift+W trots, G gallops, A and D turn, Space jumps, L lies down.

## Use it with an agent

- **Claude Code:** clone it into `~/.claude/skills/animate-creatures` and ask it to animate your animal.
- **Codex and others:** open this folder, or point the agent at [AGENTS.md](AGENTS.md).

Example: "Here is wolf.glb. It is rigged. Make it game-ready with this skill." The agent follows [SKILL.md](SKILL.md): twelve steps, one command each, with a rule for when it may go on.

## What it can do

- Read the skeleton of a four-legged rig by shape, not by bone names, and draw it for you. It says UNSURE when it is not sure.
- Compare the build of your model with the real animal, and correct leg and body length by up to about 25 percent.
- Move the belly skin off the legs, so the belly does not wobble.
- Build 12 clips. The footfalls are planned first and the feet are nailed to the ground; the legs follow.
- Check any clip, also yours: joint limits, order of the feet, foot sliding, sinking and floating, one-frame jumps, left and right legs moving together, stiff back, loop seam, belly wobble. PASS or FAIL, with the frame.
- Write a small GLB with the right size, facing, origin and clip names, and check it before you import.
- Run in Three.js, with a class you can copy.

![Gallop of the three animals under Eadweard Muybridge's photographs of 1887](docs/gallop-vs-muybridge.jpg)

*Top rows: Muybridge, 1887: a horse, a Virginia deer, a greyhound. Bottom rows: our horse, deer and wolf at the matching moments.*

## What it cannot do

- **Only three animals have been tried: deer, horse and wolf.** Files for cattle, sheep, fox, cat and bear are there, but we have only run them on our deer and wolf to see that they work. The bear lies down badly there.
- It does not make or rig the model. Use any tool; there are [notes for Meshy](references/meshy.md).
- No rabbits, kangaroos, lizards, elephants or anything with six legs.
- No fighting, eating or other acting. No fur or face.
- Many numbers are measured, but not all. For deer we found no measured gallop angles, for wolves we used dogs. Every number in `assets/species/` says if it was measured, read off a photograph or inferred.
- PASS means the motion is possible. It does not mean it is beautiful. Look at it.
- During the change from one gait to another, feet still slide for a moment.
- Unity, Unreal and Godot: [written down](references/game-import.md), not run.

## What is inside

| Path | |
| --- | --- |
| `SKILL.md`, `AGENTS.md` | the order of work for the agent |
| `scripts/creature.py` | the one command for everything |
| `assets/species/` | one file per animal: build, joint limits, gaits, sources |
| `references/` | measurements with sources, game import, how to fix a fault, how to add an animal |
| `examples/` | horse and wolf GLB, and the Three.js page |
| `scripts/check_human.py` | knee and elbow check for people |

`python3 scripts/creature.py selftest` breaks good clips in 60 ways and makes sure the checks notice.

## Sources and licence

Code and example models: MIT. The two models were made with Meshy; the wolf follows a public domain photograph of a wild wolf in Yellowstone National Park. Papers are listed with each number in `references/` and `assets/species/`. Photographs: Eadweard Muybridge, *Animal Locomotion*, 1887, plates 631, 681 and 710, public domain, via Wikimedia Commons.

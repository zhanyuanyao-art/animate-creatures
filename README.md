# animate-creatures

Give your coding agent a rigged 3D model of a four-legged animal. Get back a game file in which it walks, trots, gallops, jumps, turns, stops, lies down and, if it is a cat or a wolf, sits and eats the way the real animal does.

![A horse, a cow and a wolf galloping and a cat sitting in the example game page](docs/four-animals.jpg)

It started with a cave painting turned into a game you play as a deer. The first walk looked wrong: the front legs folded forward. What looks like a deer's front knee is really its wrist, and in the air it folds only back. So this skill makes the agent look up the real animal first, and then tests the result with scripts.

## Install

You need Python 3.8+ and [Blender](https://www.blender.org) 4.2+. No Python packages.

```bash
npx -y skills add zhanyuanyao-art/animate-creatures --skill animate-creatures -g -y
```

Without npm, and for updates and removal: [INSTALL.md](INSTALL.md). It is written so that an agent can follow it.

Then ask your agent, for example: "Here is wolf.glb. It is rigged. Make it game-ready." It follows [SKILL.md](skills/animate-creatures/SKILL.md): twelve steps, one command each, with a rule for when it may go on.

## Try the result first

No Blender needed:

```bash
git clone https://github.com/zhanyuanyao-art/animate-creatures
```

```bash
python3 -m http.server 8000 --bind 127.0.0.1 --directory animate-creatures
```

Open `http://localhost:8000/examples/threejs/`. W walks, Shift+W trots, G gallops, A and D turn, Space jumps, L lies down. Cat and wolf also sit (C) and eat (E), and the cat lies on folded paws (F).

## Which animals

| Animal | State |
| --- | --- |
| Horse, wolf, cat, cattle | Tried on one rigged model each, included in `examples/models`. All clips pass all checks |
| Deer | Tried on one rigged model, not included. 15 of 17 clips pass. In the walk start an elbow closes 2 degrees more than the limit, and in the right turn one foot stays near the ground too long |
| Dog | **Experimental.** It uses the wolf's motion; much of that was measured on dogs. Tried only on the wolf model, where all clips pass. Not for short-legged or flat-faced breeds |
| Sheep, fox | **Experimental.** The numbers are there, no model of the animal was tried. `animate` says so when you use them |
| Anything else on four legs | [Write a species file](skills/animate-creatures/references/new-species.md). Not covered: bears, rabbits, kangaroos, lizards, elephants, six legs |

One model per animal is not many. Yours will differ, and the checks are there to tell you where.

## What it does

- Reads the skeleton of a four-legged rig by shape, not by bone names, and draws it for you. It says UNSURE when it is not sure.
- Compares the build of your model with the real animal, and corrects leg and body length by up to about 25 percent.
- Rebuilds the legs when the rig has too few joints or has them at the wrong height.
- Moves the belly skin off the legs, so the belly does not wobble.
- Builds 16 clips or more: the gaits, the changes from one gait to the next, start, stop, turns, jump, lie down, get up. Cats, wolves, dogs and foxes also sit and eat. The footfalls are planned first and the feet are nailed to the ground; the legs follow.
- Checks any clip, also yours, and prints PASS or FAIL with the frame: joint limits, order of the feet, sliding, sinking and floating, one-frame jumps, legs that pass through each other, a stiff back, skin that tears.
- Writes a small GLB, and an FBX if you want one, with the right size, facing, origin and clip names.
- Runs in Three.js, with [a class you can copy](skills/animate-creatures/assets/game/quadruped.js).

![Gallop of three animals under Eadweard Muybridge's photographs of 1887](skills/animate-creatures/assets/muybridge/gallop-vs-muybridge.jpg)

*Top rows: Muybridge, 1887: a horse, a Virginia deer, a greyhound. Bottom rows: our horse, deer and wolf at the matching moments.*

## What it does not do

- It does not make or rig the model. Use any tool; there are [notes for Meshy](skills/animate-creatures/references/meshy.md), which also say when a ready-made clip from the animation library is the better choice.
- No fighting or other acting. No fur or face. Hoofed animals have no grazing clip: with the head at the ground the skin of the neck creased. The example wolf eats at 0.36 m above the ground, not off it, because its neck is short.
- PASS means the motion is possible. It does not mean it is beautiful. Look at it.
- Not every number is measured. For deer we found no measured gallop angles, for wolves we used dogs. Each number in `assets/species/` says if it was measured, read off a photograph or inferred.
- Three.js is tested. For Unity, Unreal and Godot there are [notes](skills/animate-creatures/references/game-import.md); we have not run it there. The FBX was only read back into Blender.

## What is inside

| Path | |
| --- | --- |
| `skills/animate-creatures/SKILL.md` | the order of work for the agent |
| `skills/animate-creatures/scripts/creature.py` | the one command for everything |
| `skills/animate-creatures/assets/species/` | one file per animal: build, joint limits, gaits, sources |
| `skills/animate-creatures/references/` | measurements with sources, game import, how to fix a fault, how to add an animal |
| `examples/` | four animals as GLB, and the Three.js page |
| `scripts/` | tests of this repository |

[CONTRIBUTING.md](CONTRIBUTING.md) says how to run the tests, [CHANGELOG.md](CHANGELOG.md) what changed.

## Sources and licence

Code and example models: [MIT](LICENSE). The models were made with Meshy; the wolf follows a public domain photograph of a wild wolf in Yellowstone National Park. Papers are listed with each number in `references/` and `assets/species/`. Photographs: Eadweard Muybridge, *Animal Locomotion*, 1887, plates 631, 681 and 710, public domain, via Wikimedia Commons.

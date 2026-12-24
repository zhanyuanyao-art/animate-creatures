---
name: animate-creatures
description: Turn a 3D model of a four-legged animal (deer, horse, wolf, dog, cattle, sheep, fox, cat) into a game-ready GLB with natural walk, trot, gallop, start, stop, turn, jump, change of gait, lie down, get up, sit and eat clips, and prove with scripts that the motion is possible. Use this BEFORE animating, rigging, retargeting, posing or reviewing any 3D creature or character in Blender, Three.js, Unity, Unreal, Godot or with Meshy rigging. Also use it when someone says a motion looks wrong, legs bend the wrong way, feet slide, the back is stiff, the belly wobbles, skin tears, or a game import is broken. 动作不自然, 腿往前折, 脚打滑, 绑骨, 骨骼动画, 四足动物, 导入游戏. Has notes and a knee and elbow check for people, and notes for birds and cloth.
---

# Animate creatures the way the real ones move

Every step is one command: `python3 scripts/creature.py COMMAND`, run from this folder. `--help` after a command lists its options. It needs Python 3.8+ and Blender 4.2+. Run `doctor` first. If Blender is not found, set `BLENDER` to its full path.

Exit code 0 means done or PASS, 1 means a check FAILED, 2 means it could not run; the message says what to do. **Do not go past a FAIL or an UNSURE.**

## The order of work

`W` is a work folder of your choice, `SPECIES` a file name from `assets/species/`.

**0. Look up the real animal first.** Before you generate, rig or pose anything, find out how this species is built and how it moves: leg length against body length, joint heights, order of the feet, how it lies down and rises. Read its file in `assets/species/`, open [references/hoofed.md](references/hoofed.md) or [references/paws.md](references/paws.md), and look at a side photograph of the real animal. Good motion on wrong proportions still looks wrong. No file for your species? Read [references/new-species.md](references/new-species.md) and write one. Never borrow another animal's motion because it happens to fit the rig.

| Step | Command | You may go on when |
| --- | --- | --- |
| 1. Is it built right? | `form MODEL.glb --species SPECIES -o W/form.png` | it prints PASS, **and** the picture matches a photograph of the animal. If it prints `TRY reshape ...`, do that |
| 2. Turn it (unrigged models) | `orient MODEL.glb -o W/up.glb` | the picture from step 1 shows it facing the right way |
| 3. Rig it | your rigger, or [references/meshy.md](references/meshy.md) | you have a rigged `.glb`, `.fbx` or `.blend` |
| 4. Find the joints | `detect RIGGED.glb -o W` | it prints SURE, **and** every label in `W/skeleton.png` sits on the right joint. UNSURE, or a leg has too few joints: [references/bone-map.md](references/bone-map.md) |
| 5. Check the build again | `form RIGGED.glb --species SPECIES --map W/map.json -o W/form.png` | PASS. Now it also knows the joint heights. After `reshape` or `mend`, repeat step 4 on the new file |
| 6. Repair the skin | `skin RIGGED.glb -o W` | it wrote `W/skinned.blend` |
| 7. Build the clips | `animate W/skinned.blend --species SPECIES -o W` | it wrote `W/animated.blend` |
| 8. Check | `check W/animated.blend` | CHECK PASS |
| 9. **Look** | `sheet W/animated.blend --clip gallop --views side,back -o W/gallop.png` | you opened the picture for every clip and it looks like the animal. See below |
| 10. Export | `export W/animated.blend -o OUT.glb --height HIP_HEIGHT_IN_METRES` | it wrote `OUT.glb` and `OUT.clips.json`. Add `--fbx` if the engine wants FBX |
| 11. Check the game file | `check OUT.glb`, then `preflight OUT.glb` | both PASS |
| 12. Put it in the game | [references/game-import.md](references/game-import.md) | the feet stand still on a patterned floor |

Clips made elsewhere can be checked too: `detect` the file, then `check FILE --species SPECIES --map W/map.json --as Anim_03=gallop,Run=trot`.

## Looking is a step, not a formality

A PASS says that the motion is possible. It does not say that it is good. Open the sheets at full size and compare them with a photo series (plate numbers are in the two reference files; `--at 0.1,0.25,...` picks the matching moments; `assets/muybridge/` has some ready). Look for:

- **Gallop:** the back rounds when the feet gather and hollows when they reach. The hind feet land near the front prints. Left and right hind feet land one after the other. Every leg folds after it lifts. Head and neck move once per stride.
- **Any gait:** no locked straight leg, no foot hanging in the air, no leg pair moving as one.
- **Change of gait:** no stumble, no foot that skips, the body does not drop.
- **Sitting, lying, eating:** nothing under the ground, no gap under the rump, the tail lies on the ground and not in it, the mouth is where the food will be (`mouth` in `OUT.clips.json`).
- **From behind:** feet under the body, left and right not mirrored in the same frame.

Something looks wrong but passes: read [references/fixing.md](references/fixing.md).

## Joints people get wrong

- The front "knee" is the **carpus**, a wrist. In the air it folds only backward: the foot swings toward the tail. In a hoofed animal it is about straight when standing. In a dog or cat it gives a little past straight **under load**, and that is normal.
- The backward-pointing joint on the hind leg is the **hock**, a heel. The real knee, the **stifle**, is up at the belly and points forward.
- Stifle and hock open and close together.
- Cattle, sheep and deer rise hindquarters first. Horses, dogs and cats rise front first.

## Other subjects

| Subject | Read |
| --- | --- |
| People | [references/human.md](references/human.md), check with `blender -b --factory-startup -P scripts/check_human.py -- FILE.glb` |
| Birds | [references/bird.md](references/bird.md) |
| Ribbons, robes, manes, tails | [references/cloth.md](references/cloth.md) |

## When you report

Say which species file you used, which checks passed, which clips you looked at, and what you did not check. Numbers in the species files are labelled M (measured, source named), P (read off a photograph) or I (inferred). Do not present P or I as a measurement. `animate` prints EXPERIMENTAL for a species that was never tried on a model of the animal itself (dog, sheep, fox, and every file you write): pass that on.

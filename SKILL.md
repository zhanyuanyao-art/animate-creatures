---
name: animate-creatures
description: How real animals and people move, plus the scripts that prove a rigged model moves that way. Use this BEFORE animating, rigging, retargeting, posing or reviewing any 3D creature or character (deer, horse, bird, human, cloth) in Blender, Three.js or with Meshy rigging and animation clips. Also use it when someone says a motion looks wrong, legs bend the wrong way, feet slide, skin tears, the walk looks odd, 动作不自然, 腿往前折, 穿模, 绑骨, 骨骼动画, 套动作, 走路很怪. Covers joint limits per species, gait timing, lying down and getting up, swimming, startle, flight, drowning, kneeling, clip selection, vertex weight checks and pass/fail joint checks.
---

# Animate creatures the way the real ones move

A clip that plays without errors can still show an animal that could not exist. Screenshots hide this: a front knee bent 30 degrees the wrong way looks almost fine in a small still, and the person watching the film sees it at once. So settle what the real animal does first, then let the scripts check the joints, then look.

## Order of work

1. **Name the species and the action** in one line each ("deer, asleep, wakes and looks at the horses"). If the story needs an action, look up how that species does that action. Open the reference file below before posing anything.
2. **Get the motion from the same species.** A quadruped clip will bind to any quadruped rig and still be wrong: a cat's spine, a rabbit's crouch and a horse's rise are not a deer's. If the library has no clip for this species and action, build it (step 4). Never fill the gap with a neighbour's clip.
3. **Check the vertices** with `scripts/check_verts.py` before using any clip, and the belly with `scripts/trunk.py`. Fix the skin in Blender first (see Skin).
4. **Build or repair the motion.** For hoofed animals `scripts/ungulate.py` solves the legs from hoof paths, so a joint cannot fold the wrong way. It has `walk()`, `swim()`, `lie()` and `record()`.
5. **Check the joints** with `scripts/check_joints.py` (hoofed) or `scripts/check_human.py` (people). Every clip that ships must print PASS, library clips included. If a clip fails, change the motion. Widen a limit only with a source, and write the source into the limits file.
6. **Look at it**: `scripts/contact_sheet.py` from the side and from the front, then a moving preview on a checkered floor, because sliding feet only show against a pattern. Compare with `assets/muybridge/`.
7. **Say what was not checked.** Passing means the joints are possible. It does not mean the acting is good.

## Which reference to open

| Subject | File |
| --- | --- |
| Deer, goats, sheep, cattle | [references/deer.md](references/deer.md) |
| Horses, ridden horses | [references/horse.md](references/horse.md) |
| Crows, ravens, other birds | [references/bird.md](references/bird.md) |
| People: walking, kneeling, drowning, pointing | [references/human.md](references/human.md) |
| Ribbons, robes, manes, tails | [references/cloth.md](references/cloth.md) |

A subject with no file: research it the same way (measured joint angles from open papers, 1887 Muybridge plates on Wikimedia Commons, field descriptions), write the file with sources, add a limits file, then animate. Mark every number as measured, read by eye, or anatomy. Do not present a guess as a measurement.

## Commands

```bash
B=/Applications/Blender.app/Contents/MacOS/Blender; K=~/.claude/skills/animate-creatures
$B -b --factory-startup -P $K/scripts/check_verts.py -- model.glb
$B -b deer.blend -P $K/scripts/check_joints.py -- $K/assets/meshy_quadruped.json $K/assets/limits_deer.json deer_walk:walk deer_wake:lie
$B -b --factory-startup -P $K/scripts/check_human.py -- king@kneel.glb
N=6 CAM="(0,-4,.6)" $B -b deer.blend -P $K/scripts/contact_sheet.py -- outdir deer_walk
```

Without `clip:gait` pairs `check_joints.py` guesses the gait from the clip name. Clip names lie, so pass the pairs for anything that matters.

Building clips inside Blender:

```python
import sys; sys.path.insert(0, SKILL + '/scripts'); from ungulate import Rig
r = Rig(armature, SKILL + '/assets/meshy_quadruped.json')
poses, stride = r.walk()          # stride = distance the body must travel per cycle, or the feet slide
r.record('deer_walk', poses)
```

`r.short` above 0 means a leg could not reach its hoof target: lower the body or shorten the stride. Rigs differ in size, so tune `stance`, `lift`, `drop`, `hoof` in units of the rig (defaults suit an animal about 1.9 units tall including antlers).

## Four joints people get wrong on hoofed animals

- The front "knee" is the **carpus**, a wrist. It folds only backward: the cannon and hoof swing toward the tail. Standing it is straight, about 180 degrees. More than about 183 is a broken leg.
- The backward-pointing joint on the hind leg is the **hock**, a heel. The real knee, the **stifle**, is up against the belly and points forward.
- Stifle and hock open and close together, because tendons couple them. Moving one alone looks dislocated.
- The hind cannon swings behind the vertical at push-off. Swung far forward with an open hock it reads as a leg on backwards.

## Skin

Read `check_verts.py` output like this:

- `UNBOUND` must be 0.
- `antler_verts_on_ear`: antlers and horns are bone. Bind them rigidly to the skull, or they flap with the ears. A few hundred at the ear root itself are fine.
- `right_verts_on_left_leg` and the reverse: vertices on the chest and belly near the midline are normal. Vertices on the opposite leg are not. Remove them.
- `edges stretched 3x`: a handful at hooves or folded skin is fine, hundreds are visible tears.
- `widest_crack` above 0.1 mm: weld coincident vertices BEFORE adding any smoothing modifier, or the mesh opens along UV seams.

**Belly and chest.** Check this on every auto-rigged quadruped. Meshy bound 93 to 96% of the deer's belly to the thighs and upper arms, so the belly was dragged back and forth with each step by about a tenth of the body height. The stretch count did not show it; the viewer did. The belly follows the ribs and spine; only a ring around each leg root blends with the leg. `scripts/trunk.py` fixes and measures it:

```python
from trunk import fix_trunk, belly_motion
belly_motion(mesh, armature, map_json, action)   # 0.16 before, 0.03 after on the deer; aim for 0.03 or less
fix_trunk(mesh, armature, map_json)              # run once, after welding, before the final clips
```

Then look at a close, low side view. A blend zone that is too narrow swaps the wobble for a hard crease behind the shoulder and in front of the thigh.

What works: weld, make rigid parts rigid, clear opposite-leg weights, smooth the weights over armpits, groin and neck only (keep at most 6 bones a vertex), then a Corrective Smooth modifier masked to those same folds.

## Meshy specifics

- The rigging API takes `quadruped`, and the library has 804 clips, 127 of them for quadrupeds. Listing is free (`GET /openapi/v1/animations/library`), binding costs 3 credits a clip. Text and video to motion work for people only.
- Preview every library clip on your own rig and run the checks on it before you use it, the same as for clips you build.
- Bone names sit one joint off from anatomy: `frontUpr` is at the elbow, `frontLwr` at the carpus, `rearLwr` at the hock. All bone tails point up, so local axes mean nothing. Pose by aiming joint to joint in world space, as `ungulate.py` does.
- There are no eyelids, so a "sleeping" animal has open eyes. Hide the eye with head angle or framing, or model lids.
- Task files expire after about three days. Download at once.

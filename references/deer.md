# Deer (and goats, sheep, cattle)

Labels: **M** measured in a cited source, **P** read by eye off Muybridge plates, **A** anatomy or general knowledge, unsourced here.

## Joint angles (inner angle, 180 = straight)

| Joint | Walk | Extremes |
| --- | --- | --- |
| Carpus (front knee) | 105 to 176 **M** sheep | 62 ± 26 folded in a jump, 179 ± 3 at landing **M** white-tailed deer |
| Elbow | 107 to 151 **M** sheep | about 50 lying **A** |
| Hock | 119 to 156 **M** sheep | 80 ± 9 loading a jump **M** white-tailed deer, about 25 lying **A** |
| Stifle | 96 to 136 **M** sheep | about 45 lying **A** |

Sheep: PMC4269177. White-tailed deer jumping: PMC13817611. No source with measured deer walk angles was found, so sheep stand in for them.

## Walk
- Footfall: left hind, left fore, right hind, right fore, evenly a quarter cycle apart. Two or three feet are always down. **P** goat plate 676
- At push-off the hind leg trails behind the hip with the hock opening. In swing the hock shuts, the hoof passes low, and the leg reaches forward. **P**
- The front leg lifts by folding the carpus so the hoof tucks back, then straightens before landing. It lands straight. **P**
- Head and neck nod twice a stride, small. Hips sway a little; the back stays nearly level. **A**
- Our working values: 30 frames at 24 fps, feet on the ground 64% of the cycle.

## Trot and gallop
- Trot: diagonal legs together, head high, carpus folds deeper. **P** plate 684
- Start from grazing: head lowers and pushes out first, haunches sink and load, then the drive comes from both hind legs. **P** plate 681

## Lying and sleeping
- Rests on the breastbone, not flat on the side. Front knees shut with the cannons folded back beneath the chest, hind legs tucked beside the belly, weight on one haunch. (wildlifeonline.me.uk; J. Mammalogy gyz044 for posture in herbivores; the carpus fold is **A**)
- Awake: head up, ears moving. Asleep: neck curled, chin on the ground or on the flank.
- Waking startled: ears go first, then the head snaps up in under a second with a small overshoot, then **stillness**. The look around comes after the freeze. **A**

## Getting up and lying down
- Up: rocks forward onto the front knees, hips rise first, then the front legs straighten one at a time. The hindquarters-first order is stated for even-toed animals as a group (Canadian Encyclopedia, Artiodactyla) and for cattle (Open Sanctuary). No source names deer.
- Down is the reverse: front knees first, then the hips.
- This is the opposite of a horse. Do not swap them.

## Swimming
- Head and neck carried high and still, back partly awash, legs paddle one after another under the body in the walk's order. Sources are popular ones (deerassociation.com, a-z-animals.com).
- Forward stroke with folded joints, backward stroke with a longer leg. The joints never open past straight. **A**
- With a rider or a person holding on, the body sits lower and the strokes get quicker. **A**

## Mistakes already made
- Swim built by multiplying a walk clip by 1.6: carpus reached 214 and the hind cannon swung 60 degrees forward. Exaggerating a clip exaggerates its errors.
- Cat, rabbit, leopard and horse clips put on a deer. They look wrong even when they play cleanly.

## Mistake already made: the belly followed the legs

Automatic skinning bound 93 to 96% of the belly to the thighs and upper arms. In the walk the belly was dragged back and forth by about a tenth of the body height, and it was obvious on sight although every joint check passed. `scripts/trunk.py` moved those weights to the spine: travel relative to the back fell from 0.156 to 0.031 of trunk length. The first try used a narrow blend zone and left a hard crease behind the shoulder and in front of the thigh, so keep the blend zone about a third of the trunk long at each leg root.

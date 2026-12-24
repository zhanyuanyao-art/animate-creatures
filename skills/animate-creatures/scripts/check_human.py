"""Knees and elbows bend one way only. Checks every clip of Meshy biped rigs.
blender -b --factory-startup -P check_human.py -- a.glb [b.glb ...]      (or: blender -b file.blend -P check_human.py --)
Flexion in degrees, 0 = straight, negative = bent the wrong way. Limits: CDC normal range for adults 20-44, plus slack for kneeling."""

import bpy
import sys
import math
import numpy as np
from mathutils import Vector

A = sys.argv[sys.argv.index("--") + 1 :]
LIM = {"knee": (-8, 160), "elbow": (-12, 155)}
PART = {"knee": ("UpLeg", "Leg", "Foot"), "elbow": ("Arm", "ForeArm", "Hand")}
bad = tot = 0


def run(tag):
    global bad, tot
    for arm in [o for o in bpy.data.objects if o.type == "ARMATURE" and "LeftUpLeg" in o.data.bones]:
        arm.animation_data_create()
        aw = arm.matrix_world.to_3x3().normalized()
        B, P = arm.data.bones, arm.pose.bones
        M = arm.matrix_world
        toe = sum(
            ((M @ B[s + "ToeBase"].head_local) - (M @ B[s + "Foot"].head_local) for s in ("Left", "Right")),
            Vector(),
        )
        toe.z = 0
        front = toe.normalized()  # the way the toes point at rest
        for a in bpy.data.actions:
            if not any(
                "LeftLeg" in c.data_path
                for l in a.layers
                for st in l.strips
                for bag in st.channelbags
                for c in bag.fcurves
            ):
                continue
            arm.animation_data.action = a
            arm.animation_data.action_slot = a.slots[0]
            f0, f1 = a.frame_range
            V = {}
            for f in np.linspace(f0, f1, 41):
                bpy.context.scene.frame_set(int(f), subframe=float(f % 1))
                for k, names in PART.items():
                    for s in ("Left", "Right"):
                        p, q, r = (M @ P[s + n].head for n in names)
                        t, d = (q - p).normalized(), (r - q).normalized()
                        up = P[s + names[0]]
                        fr = (
                            (aw @ up.matrix.to_3x3().normalized())
                            @ (aw @ up.bone.matrix_local.to_3x3().normalized()).inverted()
                            @ front
                        )
                        fr = (fr - t * fr.dot(t)).normalized()
                        bend = math.degrees(t.angle(d))
                        side = d.dot(fr) * (-1 if k == "knee" else 1)
                        V.setdefault(k, []).append(((bend if side >= 0 else -bend), int(f), s))
            miss = []
            for k, v in V.items():
                lo, hi = min(v), max(v)
                if lo[0] < LIM[k][0]:
                    miss.append(f"{k} {lo[0]:.0f} at frame {lo[1]} ({lo[2]})")
                if hi[0] > LIM[k][1]:
                    miss.append(f"{k} {hi[0]:.0f} at frame {hi[1]} ({hi[2]})")
            bad += bool(miss)
            tot += 1
            print(
                ("FAIL " if miss else "PASS ")
                + f"{tag} {a.name[-32:]} "
                + (
                    "; ".join(miss)
                    if miss
                    else " ".join(f"{k} {min(v)[0]:.0f}..{max(v)[0]:.0f}" for k, v in V.items())
                )
            )


if A:
    for f in A:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=f)
        run(f.split("/")[-1])
else:
    run("file")
print("CHECK", f"{tot} clips, {bad} fail")

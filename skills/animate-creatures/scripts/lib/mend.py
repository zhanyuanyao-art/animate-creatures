"""Rebuild the leg joints of a rigged animal when the rig has too few of them, or has them at the wrong height.

Some rigs give a hind leg no stifle, a front leg no elbow, or put the wrist down at the paw. Such a leg cannot fold
like a real one. This keeps the bone at the top of each leg (and lifts a hip that sits far too low) and replaces everything below it: joints go where the
animal has them, and the skin of the leg is shared out again along the new bones. Trunk, neck, head and tail stay."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import numpy as np

from common import finish, load, mesh_points, mesh_weights, parse, parser, read_json, say, species, stop
from form import measure
from skeleton import Skeleton

# Joint heights as fractions of withers height, for species without data of their own [I]
USUAL = {
    "hoofed": {
        "hip": 0.84,
        "stifle": 0.6,
        "elbow": 0.57,
        "carpus": 0.32,
        "hock": 0.38,
        "fetlock": 0.11,
        "toe": 0.05,
    },
    "paws": {"hip": 0.8, "stifle": 0.5, "elbow": 0.53, "carpus": 0.17, "hock": 0.28, "toe": 0.045},
}
NEAR = 0.1  # withers heights: a joint this close to its usual height is left alone
# Where the joint sits in the side view of the leg: 0 = rear edge, 1 = front edge
ACROSS = {"elbow": 0.3, "stifle": 0.6, "carpus": 0.5, "hock": 0.4, "fetlock": 0.45, "toe": 0.6}

# How far elbow and stifle may be open in a standing hoofed animal, in degrees [I from two good rigs, horse and deer:
# elbow 144 and 147, stifle 115 and 114]. A leg that stands straighter has no length left to step with
OPEN = {"fore": 146, "hind": 120}
SHARE = {
    "fore": 0.65,
    "hind": 0.0,
}  # how much of the correction the top joint takes: the point of the shoulder moves forward


def bend(line, kind):
    """Move the second joint of a leg (and the shoulder) along the body until the joint is bent the way it is in the living animal."""
    a, b, c = (np.array(p) for p in line[:3])
    sign = 1 if kind == "hind" else -1  # stifle forward, elbow backward

    def angle(d):
        u = a + [-sign * d * SHARE[kind], 0, 0] - (b + [sign * d * (1 - SHARE[kind]), 0, 0])
        v = c - (b + [sign * d * (1 - SHARE[kind]), 0, 0])
        u, v = u[[0, 2]], v[[0, 2]]
        return np.degrees(np.arccos(np.clip(u @ v / np.linalg.norm(u) / np.linalg.norm(v), -1, 1)))

    lo, hi = 0.0, 0.5 * np.linalg.norm(c - a)
    if angle(0.0) <= OPEN[kind]:
        return line
    for _ in range(40):
        d = (lo + hi) / 2
        lo, hi = (d, hi) if angle(d) > OPEN[kind] else (lo, d)
    line[0] = a + [-sign * lo * SHARE[kind], 0, 0]
    line[1] = b + [sign * lo * (1 - SHARE[kind]), 0, 0]
    return line


def chain(leg, sp):
    """Joint names from the top of the leg to the foot. Paws have no fetlock of their own: the toes begin at "toe"."""
    joints = ["hip", "stifle", "hock"] if leg.startswith("hind") else ["shoulder", "elbow", "carpus"]
    return joints + ([] if paws(sp) else ["fetlock"]) + ["toe"]


def paws(sp):
    return sp.get("carpus_past_straight", 0) >= 10


def heights(sp):
    """Joint heights for this species: its own measurements where it has them."""
    out = {}
    for joint, usual in USUAL["paws" if paws(sp) else "hoofed"].items():
        data = sp.get("proportions", {}).get(joint + "_height", {})
        seen = (
            data.get("seen") if data.get("label") != "none found" else None
        )  # it may hang over from "extends"
        out[joint] = float(np.mean(seen)) if seen else usual
    return out


def place(P, W, sk, m, sp):
    """{leg: joint positions from the top to the toe, then the tip of the foot} in the animal's axes, left and right mirrored."""
    form = measure(P)
    if form is None:
        stop("the model does not stand on four separate feet.", 'run "orient" on the unrigged model first.')
    tall, ground, clear = form["withers_m"], P[:, 2].min(), form["clearance"]
    want = heights(sp)
    mid = np.mean(
        [sk.h[sk.id[v["hip" if k.startswith("hind") else "shoulder"]]][1] for k, v in m["legs"].items()]
    )
    out = {}
    for kind in ("hind", "fore"):
        joints, sides = chain(kind, sp), {}
        for s, sign in (("L", 1), ("R", -1)):
            leg = m["legs"]["%s.%s" % (kind, s)]
            top = sk.id[leg[joints[0]]]
            mine = (W[:, sk.desc[top]].sum(1) > 0.4) & ((P[:, 1] - mid) * sign > 0)
            line = [sk.h[top]]
            for joint in joints[1:]:
                # above the belly the leg runs into the trunk, so the outline is read just below it
                z = min(want[joint], 0.9 * clear) * tall + ground
                q = P[mine & (abs(P[:, 2] - z) < 0.025 * tall)]
                if len(q) < 6:
                    stop(
                        "the %s leg has no skin at the height of the %s." % (kind, joint),
                        "look at the picture from detect: is the right bone at the top of that leg?",
                    )
                back, front = np.percentile(q[:, 0], [2, 98])
                x = back + ACROSS[joint] * (front - back)
                line.append(np.array([x, (q[:, 1].min() + q[:, 1].max()) / 2, want[joint] * tall + ground]))
            q = P[mine & (P[:, 2] < ground + 0.03 * tall)]
            line.append(
                np.array([q[:, 0].max(), np.median(q[:, 1]), ground])
            )  # the tip of the foot, not a joint
            if (
                kind == "hind" and line[0][2] - ground < (want["hip"] - 0.08) * tall
            ):  # the thigh would be too short
                line[0] = np.array([line[1][0] - 0.1 * tall, line[0][1], want["hip"] * tall + ground])
            sides[s] = np.array(line) - [0, mid, 0]
        flip = [1, -1, 1]
        both = (sides["L"][1:] + sides["R"][1:] * flip) / 2
        for s in "LR":
            sides[s][1:] = both * (flip if s == "R" else 1)
            line = sides[s] + [0, mid, 0]
            out["%s.%s" % (kind, s)] = line if paws(sp) else bend(line, kind)
    return out


def along(P, line):
    """Share of each bone of the chain for skin points P: whole in the middle of a bone, blended near a joint."""
    seg = np.diff(line, axis=0)
    size = np.linalg.norm(seg, axis=1)
    start = np.concatenate([[0], np.cumsum(size)])
    best, at = np.full(len(P), np.inf), np.zeros(len(P))
    for k in range(len(seg)):
        u = np.clip((P - line[k]) @ seg[k] / size[k] ** 2, 0, 1)
        d = np.linalg.norm(P - line[k] - u[:, None] * seg[k], axis=1)
        near = d < best
        best[near], at[near] = d[near], start[k] + u[near] * size[k]
    share = np.zeros((len(P), len(seg)))
    share[:, 0] = 1
    for k in range(1, len(seg)):
        wide = 0.3 * min(size[k - 1], size[k])
        u = np.clip((at - start[k] + wide) / (2 * wide), 0, 1)
        u = u * u * (3 - 2 * u)
        share[:, k] = u * share[:, k - 1]
        share[:, k - 1] *= 1 - u
    return share


def worst(arm, me, m, sp):
    """(how far off, joint) of the leg joint that is furthest from its usual height, in withers heights. Infinite when a joint is missing."""
    sk = Skeleton(arm, m["forward"], m["up"])
    P = np.concatenate([mesh_points(o) @ sk.C.T for o in me])
    form = measure(P)
    if form is None:
        stop("the model does not stand on four separate feet.", 'run "orient" on the unrigged model first.')
    want, out = heights(sp), (0.0, "")
    for leg, have in m["legs"].items():
        for joint in chain(leg, sp)[1:]:
            if joint == "toe":  # a fine foot does not depend on it
                continue
            b = have.get(joint)
            z = (sk.h[sk.id[b]][2] - P[:, 2].min()) / form["withers_m"] if b in sk.id else np.inf
            out = max(out, (float(abs(z - want[joint])), "%s %s" % (leg, joint)))
    return out


def rebuild(arm, me, m, sp):
    """Replace the leg bones. Returns the new bone names per leg."""
    sk = Skeleton(arm, m["forward"], m["up"])
    points = [mesh_points(o) @ sk.C.T for o in me]
    weights = [mesh_weights(o, sk.names) for o in me]
    lines = place(np.concatenate(points), np.concatenate(weights), sk, m, sp)
    plan = {}
    for leg, line in lines.items():
        joints = chain(leg, sp)
        top = m["legs"][leg][joints[0]]
        old = [sk.names[i] for i in sk.desc[sk.id[top]]]
        plan[leg] = (top, old, ["%s_%s" % (leg.replace(".", "_"), j) for j in joints[1:]], line)
    for o, P, W in zip(me, points, weights):
        for top, old, new, line in plan.values():
            total = W[:, [sk.id[b] for b in old]].sum(1)
            share = along(P, line) * total[:, None]
            for b in old:
                g = o.vertex_groups.get(b)
                if g:
                    o.vertex_groups.remove(g)
            for b, w in zip([top] + new, share.T):
                g = o.vertex_groups.new(name=b)
                for i in np.nonzero(w > 1e-3)[0]:
                    g.add([int(i)], float(w[i]), "REPLACE")
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    bones = arm.data.edit_bones
    back = np.linalg.inv(np.array(arm.matrix_world))
    here = lambda q: tuple((back @ np.append(sk.C.T @ q, 1))[:3])
    for top, old, new, line in plan.values():
        for b in old:
            if b != top:
                bones.remove(bones[b])
        parent = bones[top]
        parent.use_connect = False
        parent.head, parent.tail = here(line[0]), here(line[1])
        for k, name in enumerate(new, 1):
            b = bones.new(name)
            b.head = here(line[k])
            b.tail = here(line[k + 1])
            b.parent = parent
            parent = b
    bpy.ops.object.mode_set(mode="OBJECT")
    return {leg: [p[0]] + p[2] for leg, p in plan.items()}


if __name__ == "__main__":
    p = parser("mend", __doc__)
    p.add_argument("--species", required=True)
    p.add_argument(
        "--map",
        required=True,
        help="map.json from detect; it may be UNSURE, but the top of each leg must be right",
    )
    p.add_argument("--force", action="store_true", help="rebuild legs that already look right")
    p.add_argument("-o", "--out", required=True, help=".glb to write")
    a = parse(p)
    arm, me = load(a.file)
    m = read_json(a.map, "bone map")
    off, joint = worst(arm, me, m, species(a.species))
    say(
        "a joint is missing: %s" % joint
        if off == np.inf
        else "furthest from its usual height: %s, by %.2f withers heights" % (joint, off)
    )
    if off < NEAR and not a.force:
        stop(
            "this rig already has every leg joint near the right height, and rebuilding would make it worse.",
            'go on with "skin". Only if a picture shows that a joint is wrong: add --force.',
        )
    for x in list(bpy.data.actions):
        bpy.data.actions.remove(x)
    for leg, names in rebuild(arm, me, m, species(a.species)).items():
        say("%-7s %s" % (leg, " > ".join(names)))
    out = os.path.abspath(a.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_animations=False)
    say("wrote %s. Now run detect on it, and look at the picture." % a.out)
    finish()

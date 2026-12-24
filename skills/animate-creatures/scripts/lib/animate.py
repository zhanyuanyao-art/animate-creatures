"""Build the clips for one animal and save a .blend. Needs the map from "detect" and a species file."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import json
import numpy as np
import moves
from check import LIMIT, crossed, skin_facts
from moves import Still
from common import find_map, finish, load, mesh_points, mesh_weights, parse, parser, say, set_action, species
from gait import Animal

FPS = 60


def travels(an, poses):
    """Bones that shift, not only turn."""
    return {
        i
        for i in range(an.sk.n)
        if max(np.ptp([p[i][0] for p in poses], 0)) > 1e-5 * an.H
        or max(abs(poses[0][i][0][k]) for k in range(3)) > 1e-5 * an.H
    }


def record(an, name, poses, shift):
    """Keyframes on every bone for a list of poses."""
    arm = an.sk.arm
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    arm.animation_data.action = act
    pb = [arm.pose.bones[n] for n in an.sk.names]
    prev = {}  # a bone that shifts in one clip gets location keys in every clip, or the last clip's shift would stay behind
    for b in pb:
        b.rotation_mode = "QUATERNION"
        b.location = (0, 0, 0)
        b.scale = (1, 1, 1)
    for f, P in enumerate(poses):
        for i, b in enumerate(pb):
            l, q = P[i]
            if i in prev and prev[i].dot(q) < 0:
                q.negate()
            prev[i] = q
            b.rotation_quaternion = q
            b.keyframe_insert("rotation_quaternion", frame=f)
            if i in shift:
                b.location = l
                b.keyframe_insert("location", frame=f)
    return act


def fit(an, clip, lead=None):
    """Make every leg reach its footfalls: first lower the trunk a little, then shorten the stride. A clip that runs into another one (walk_start into walk) keeps the stride and height of that one, or they would not join; it may only dip between the two."""
    first, fine, an.gentle = None, False, True
    most = clip.gait.get("crouch", CROUCH)
    if lead:
        clip.set_fit(lead.fit)
        clip.crouch = lead.crouch
    for k in range(30):
        an.over = 0.0
        an.worst = None
        clip.cache = {}
        n = min(max(2, round(clip.T * clip.length * FPS)), 60 if fine else 20)
        for i in range(n):
            clip.pose(clip.begin + clip.length * (i + 0.5 * (k % 2)) / n)
        first = first or an.worst
        if an.over < 0.0015:
            if fine:
                break
            fine = True
            continue  # a quick look says it fits: look closer once
        if lead:
            if clip.dip > getattr(clip, "most_dip", 0.05):
                break
            clip.dip += max(0.005, an.over * 0.6)
        elif clip.crouch < most - 1e-6:
            clip.crouch = min(most, clip.crouch + max(0.004, an.over * 0.6))
        else:
            clip.set_fit(clip.fit * (1 - clamp_(an.over * 1.6, 0.015, 0.12)))
    an.gentle = False
    clip.cache = {}
    return first


def build(an, clip):
    n = max(2, round(clip.T * clip.length * FPS))
    an.over = 0.0
    clip.watch_air = False  # only planted feet count in the report
    out = []
    for i in range(n + 1):
        clip.pose(clip.begin + clip.length * i / n)
        out.append(an.sk.basis())
    return out


def keep_apart(an, me, made):
    """Real animals swing a foot around the leg it passes. Step out to the side just as far as this model needs. The same for every clip, or they would not join."""
    shins = skin_facts(an, me)["shins"]
    clips = [c for c in made.values() if not isinstance(c, Still)]
    for _ in range(8):
        out, hit = set(), False
        for c in clips:
            wide = False
            c.cache = {}
            n = max(8, round(c.length * c.T * (30 if c.T < 0.6 else 15)))  # fast clips need a closer look
            for i in range(n):
                c.pose(c.begin + c.length * i / n)
                for (a, b), v in crossed(an, shins).items():
                    if v > 0.5 * LIMIT["cross"]:
                        if a[:4] != b[:4] and isinstance(c, moves.Change):
                            wide = True
                        else:
                            out.add(a[:4] if a[:4] == b[:4] else "hind")
            if wide:
                c.wide += 0.02
                hit = True
        for kind in out:
            an.around[kind] += 0.02
        if not out and not hit:
            break
    for c in clips:
        c.cache = {}


CROUCH = 0.06  # most the trunk may be lowered, in hip heights
clamp_ = lambda x, a, b: max(a, min(b, x))

if __name__ == "__main__":
    p = parser("animate", __doc__)
    p.add_argument("-o", "--out", required=True, help="work folder")
    p.add_argument("--species", required=True)
    p.add_argument("--map")
    p.add_argument("--clips", help="comma separated; default is every clip the species file has")
    a = parse(p)
    sp = species(a.species)
    if sp.get("status") != "tried":
        say(
            'EXPERIMENTAL: the species file "%s" was never tried on a model of that animal. Compare every clip with footage of the real one.'
            % os.path.basename(a.species)
        )
    m = find_map(a.file, a.map, a.out)
    arm, me = load(a.file)
    os.makedirs(a.out, exist_ok=True)
    for x in list(bpy.data.actions):
        bpy.data.actions.remove(x)
    names = [b.name for b in arm.data.bones]
    pts = np.concatenate([mesh_points(o) for o in me])
    from skeleton import Skeleton

    order = Skeleton(arm, m["forward"], m["up"]).names
    w = np.concatenate([mesh_weights(o, order) for o in me])
    an = Animal(arm, m, sp, pts, w)
    bpy.context.scene.render.fps = FPS
    info = {}
    todo = a.clips.split(",") if a.clips else moves.names(sp)
    made, limit = {}, {}
    for name in todo:
        g = sp["gaits"][name] if name in sp["gaits"] else moves.gait(sp, name)
        kind = g.get("kind")
        base = g["like"] if kind in ("start", "stop", "jump") and "like" in g else name
        for q in (g["from"], g["to"]) if kind == "change" else (base,):
            if q not in made:
                made[q] = moves.make(an, sp, q)
                limit[q] = fit(an, made[q])
        if name not in made:
            made[name] = moves.make(an, sp, name, made)
            limit[name] = fit(an, made[name], made[g["from"] if kind == "change" else base])
    keep_apart(an, me, made)
    if any(an.around.values()):
        out = ", ".join("%s %.2f" % x for x in an.around.items())
        say("legs pass close: a swinging foot steps out to the side, in hip heights: " + out)
    all_poses, over = {}, {}
    for name in todo:
        all_poses[name] = build(an, made[name])
        over[name] = an.over
    shift = set().union(*(travels(an, q) for q in all_poses.values()))
    for name in todo:
        c = made[name]
        poses = all_poses[name]
        an.over = over[name]
        record(an, name, poses, shift)
        n = len(poses) - 1
        k = moves.gait(sp, name).get("kind") or "cycle"
        info[name] = {
            "gait": (
                sp["gaits"][name].get("like", name)
                if k == "cycle"
                else {"sit": "rest", "eat": "still"}.get(k, k)
            ),
            "loop": c.cyclic,
            "seconds": round(n / FPS, 4),
            "speed": round(c.stride / c.T, 4) if c.cyclic else None,
            "turn_deg_per_s": round(c.turning / c.T, 3),
        }
        if hasattr(c, "mouth"):
            info[name]["mouth"] = round(c.mouth * an.H, 4)
        if not c.cyclic:
            way = [
                np.array([*p[:2], turn])
                for p, turn in (c.path(c.begin + c.length * i / n) for i in range(n + 1))
            ]
            info[name]["path"] = (
                [
                    [round(float(v), 4) + 0.0 for v in p - way[0]] for p in way
                ]  # counted from where the clip begins
                if not isinstance(c, Still)
                else None
            )  # how far forward, left and turned the game must have moved the animal at each frame
        say(
            "%-12s %3d frames  %s  stride %.2f hip heights (%.0f%% of what was asked%s)%s"
            % (
                name,
                n,
                "loops " if c.cyclic else "once  ",
                c.stride / an.H,
                100 * c.fit,
                ", limited by %s" % limit[name] if c.fit < 0.95 and limit[name] else "",
                "" if an.over < 0.004 else "   LEGS TOO SHORT by %.3f hip heights" % an.over,
            )
        )
    for name, k in info.items():
        g = sp["gaits"][name]
        kind = g.get("kind")
        like = g.get("like")
        if kind == "change":
            k["from"], k["to"] = g["from"], g["to"]
            k["stride_frames"] = round(FPS * min(made[g["from"]].T, made[g["to"]].T))
            continue
        k["from"], k["to"] = {"start": ("idle", like), "stop": (like, "idle"), "jump": (like, like)}.get(
            kind,
            moves.ends(name),
        )  # which clip a one-time clip leaves and which it runs into
    arm["creature_clips"] = json.dumps(info)
    arm["creature_map"] = json.dumps(m)
    arm["creature_species"] = os.path.abspath(a.species) if a.species.endswith(".json") else a.species
    set_action(arm, bpy.data.actions[todo[0]])
    out = os.path.join(a.out, "animated.blend")
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(out))
    say("wrote " + out)
    finish()

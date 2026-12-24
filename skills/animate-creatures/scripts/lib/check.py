"""PASS or FAIL for every clip, with the frame. Works on the .blend from "animate", on an exported .glb, and on clips from anywhere else that use the same skeleton.

joints      no joint bends past what the animal's can. The front knee (carpus) never folds forward
footfalls   each foot is down as long, and lands in the order, the gait asks for
slide       a foot on the ground stays where it is
sink        nothing goes through the ground, and nothing floats over it
pops        no joint jumps in a single frame
sides       left and right legs do not swing together
back        in a gallop the back rounds and hollows, and it rounds when the hind feet come forward
fold        legs fold after they leave the ground; none swings like a stick
seam        a looping clip ends where it began, at the same speed
joins       a one-time clip starts and ends on the pose of the clips around it
belly       belly skin stays with the ribs and is not dragged by the legs
tears       skin that is one piece at rest stays one piece: no gap opens along a texture seam
leaks       no leg pulls the skin of another leg
cross       the legs do not pass through each other"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import itertools
import json
import numpy as np
from common import (
    SPECIES,
    find_map,
    finish,
    load,
    mesh_points,
    mesh_weights,
    parse,
    parser,
    say,
    set_action,
    species,
    stop,
    write_json,
)
from mathutils.bvhtree import BVHTree
from skeleton import Skeleton, D2R
from gait import Animal, LEGS
import math

NAMES = (
    "joints",
    "footfalls",
    "slide",
    "sink",
    "pops",
    "sides",
    "back",
    "fold",
    "seam",
    "joins",
    "belly",
    "tears",
    "leaks",
    "cross",
)
LIMIT = {
    "air_carpus": 188.0,
    "join_deg": 15.0,
    "join_move": 0.04,
    "slide": 0.02,
    "sink_foot": 0.012,
    "sink_body": 0.02,
    "touch": 0.008,
    "firm": 0.003,
    "float": 0.025,
    "pop_deg": 6.0,
    "pop_times": 4.0,
    "pop_move": 0.02,
    "belly": 0.03,
    "tears": 0.006,  # hip heights
    "leaks": 0.01,  # share of the skin of a lower leg
    "cross": 0.04,  # share of the faces of a lower leg
    "duty": 0.10,
    "phase": 0.09,
    "fold": {"walk": 25, "trot": 40, "gallop": 60, "swim": 30, "jump": 60},
    "hind_fold": {"walk": 12, "trot": 25, "gallop": 40, "swim": 10, "jump": 40},
    "back": {"gallop": 8.0},
}
TRY = {
    "joints": 'a clip from another animal usually does this. Build the clip with "animate" for this species, or lower "reach" or "fold".',
    "footfalls": 'check "phase" and "duty" in the species file, or name the gait with --as clip=gait.',
    "slide": 'the clip and its speed do not match. Build it with "animate", or plant the feet with IK.',
    "sink": 'raise "clear" or "lift", or stand the model on the ground with "orient".',
    "pops": "look at that frame. A joint that flips needs more bend in its rest pose; a bad key needs deleting.",
    "sides": 'set different "phase" values for left and right.',
    "back": 'give the gait "flex": positive near the gather, negative near the reach.',
    "fold": 'raise "lift" and "fold" for that leg.',
    "seam": "make the last key equal the first, on every joint.",
    "joins": 'build both clips in one run of "animate", so that they share a stride and a height.',
    "belly": 'run "skin" first: the belly is still tied to the legs.',
    "tears": 'run "skin": it gives points at the same place the same weights.',
    "leaks": 'run "skin", or remove the weights of the other leg by hand.',
    "cross": 'raise "narrow" or "track" in the species file, or generate the model with its legs further apart.',
}
wrap = lambda x: (x + 180) % 360 - 180
KINDS = ("walk_start", "walk_stop", "walk", "trot", "gallop", "jump", "swim")


def guess(name):
    n = name.lower()
    alias = {
        "canter": "gallop",
        "run": "gallop",
        "sprint": "gallop",
        "leap": "jump",
        "turn": "walk",
        "start": "start",
        "stop": "stop",
        "halt": "stop",
        "lie": "rest",
        "lying": "rest",
        "sleep": "rest",
        "get_up": "rest",
        "rise": "rest",
        "idle": "still",
        "stand": "still",
    }
    for k in ("start", "stop", "halt"):
        if k in n:
            return alias[k]
    for k in ("walk", "trot", "gallop", "jump", "swim"):
        if k in n:
            return k
    return next((v for k, v in alias.items() if k in n), "other")


class Motion:
    """One clip as numbers: joint positions and rotations on every frame."""

    def __init__(s, an, act, info, fps):
        s.an, s.act, s.name = an, act, act.name
        sk = an.sk
        sc = bpy.context.scene
        set_action(sk.arm, act)
        a, b = act.frame_range
        s.n = max(2, int(round(b - a)))
        s.f0 = a
        s.G, s.P = [], []
        for i in range(s.n + 1):
            f = a + (b - a) * i / s.n
            sc.frame_set(int(math.floor(f)), subframe=f % 1)
            sk.read()
            s.G.append(sk.G.copy())
            s.P.append(sk.P.copy())
        s.G, s.P = np.array(s.G), np.array(s.P)
        s.info = info
        s.gait = info.get("gait") or guess(s.name)
        s.loop = info.get("loop", s.gait in ("walk", "trot", "gallop", "swim", "still"))
        s.sec = s.n / fps
        H = an.H
        s.frame = lambda i: int(round(a + i))
        s.point = lambda i, q: (
            np.einsum("tij,j->ti", s.G[:, i], q - sk.h[i]) + s.P[:, i]
        )  # path of a rest point stuck to bone i
        s.feet = {}
        for L in an.legs.values():
            j = sk.id[L.end if L.flat else L.toe]
            s.feet[L.name] = np.array([s.point(j, L.pivot), s.point(j, L.heel)])
        s.down = {k: v[:, :, 2].min(0) < an.g + LIMIT["touch"] * H for k, v in s.feet.items()}
        # the way the game moves the animal while this plays
        path = info.get("path")
        t = np.arange(s.n + 1) / fps
        s.root = np.zeros((s.n + 1, 3))
        s.speed = info.get("speed")
        if path and len(path) == s.n + 1:
            s.root = np.array(path, float)
        elif s.gait in ("walk", "trot", "gallop", "swim"):
            if s.speed is None:  # not told: the speed at which most planted feet stand still
                v = np.concatenate(
                    [[0.0]] + [-np.diff(s.feet[k][0, :, 0])[s.down[k][1:] & s.down[k][:-1]] for k in LEGS]
                )
                s.speed = float(np.median(v[1:]) * fps) if len(v) > 4 else 0.0
            w = info.get("turn_deg_per_s", 0.0) * D2R
            s.root = (
                np.stack([s.speed * t, 0 * t, 0 * t], 1)
                if abs(w) < 1e-6
                else np.stack(
                    [s.speed / w * np.sin(w * t), s.speed / w * (1 - np.cos(w * t)), w * t / D2R], 1
                )
            )
        s.step = (
            float(np.linalg.norm(np.diff(s.root[:, :2], axis=0), axis=1).max()) / H
        )  # most the animal travels in one frame, in hip heights
        c, q = np.cos(s.root[:, 2] * D2R), np.sin(s.root[:, 2] * D2R)
        s.world = {
            k: np.stack(
                [
                    v[..., 0] * c - v[..., 1] * q + s.root[:, 0],
                    v[..., 0] * q + v[..., 1] * c + s.root[:, 1],
                    v[..., 2],
                ],
                -1,
            )
            for k, v in ((k, v - an.o) for k, v in s.feet.items())
        }
        s.cyc = s.gait in ("walk", "trot", "gallop", "swim") and s.loop


def runs(mask, loop):
    """[(first, last)] of every stretch where mask is true. In a loop a stretch may pass the end."""
    n = len(mask) - (1 if loop else 0)
    m = mask[:n]
    if m.all():
        return [(0, n - 1)]
    out = []
    i = 0
    while i < n:
        if m[i]:
            j = i
            while j + 1 < n and m[j + 1]:
                j += 1
            out.append([i, j])
            i = j
        i += 1
    if loop and len(out) > 1 and out[0][0] == 0 and out[-1][1] == n - 1:
        out[0][0] = out.pop()[0] - n
    return [tuple(x) for x in out]


def angles(mo):
    """Side view joint angles per leg, 180 = straight. The carpus goes over 180 when it bends back past straight; folding forward shows as far over 180."""
    sk, _m = mo.an.sk, mo.an.m
    ln = lambda a, b: np.degrees(
        np.arctan2(*(lambda d: (d[:, 0], -d[:, 2]))(mo.P[:, sk.id[b]] - mo.P[:, sk.id[a]]))
    )
    out = {}
    for k in LEGS:
        L = mo.an.legs[k]
        a, b, c = L.up
        u, v = ln(a, b), ln(b, c)
        if L.flat:
            out[k] = {"stifle": 180 - wrap(u - v)}
            continue
        w = ln(c, L.end)
        out[k] = (
            {"elbow": 180 - wrap(v - u), "carpus": 180 + wrap(w - v)}
            if L.kind == "fore"
            else {"stifle": 180 - wrap(u - v), "hock": 180 - wrap(w - v)}
        )
    return out


def check(mo, sp, skin, only=NAMES):
    """{check name: (passed, words)}; a check that does not apply is left out."""
    an, sk, H = mo.an, mo.an.sk, mo.an.H
    out = {}
    F = mo.frame
    A = angles(mo)
    mo.n / mo.sec
    gait = mo.gait
    key = {"still": "stand", "start": "walk", "stop": "walk", "rest": "rest", "other": "any"}.get(gait, gait)
    lim = {**sp["limits"]["any"], **sp["limits"].get(key, {})}
    if gait == "change":  # what either of the two gaits may do
        a, b = ({**sp["limits"]["any"], **sp["limits"].get(mo.info.get(q), {})} for q in ("from", "to"))
        lim = {j: [min(a[j][0], b[j][0]), max(a[j][1], b[j][1])] for j in a if j in b}

    def put(k, bad, good):
        out[k] = (not bad, "; ".join(bad[:3]) if bad else good)

    # joints
    bad, low = [], {}
    for k, J in A.items():
        for j, v in J.items():
            lo, hi = lim.get(j, [0, 360])
            low.setdefault(j, []).extend([v.min(), v.max()])
            if v.max() > hi + 1:
                i = int(v.argmax())
                bad.append(
                    "%s %s %s to %.0f at frame %d, most allowed %.0f"
                    % (k, j, "folds FORWARD" if j == "carpus" else "opens", v[i], F(i), hi)
                )
            if v.min() < lo - 1:
                i = int(v.argmin())
                bad.append("%s %s closes to %.0f at frame %d, least allowed %.0f" % (k, j, v[i], F(i), lo))
        if (
            "carpus" in J
        ):  # paws bend back past straight, but only the weight of the body does that: in the air the front knee is straight or folded
            air = mo.feet[k][:, :, 2].min(0) > an.g + 0.02 * H
            v = np.where(air, J["carpus"], 0.0)
            i = int(v.argmax())
            if lim.get("carpus", [0, 0])[1] > LIMIT["air_carpus"] and v[i] > LIMIT["air_carpus"] + 1:
                bad.append(
                    "%s carpus folds FORWARD to %.0f in the air at frame %d, most allowed there %.0f"
                    % (k, v[i], F(i), LIMIT["air_carpus"])
                )
    put("joints", bad, " ".join("%s %.0f-%.0f" % (j, min(v), max(v)) for j, v in low.items()))
    R = {k: runs(mo.down[k], mo.cyc) for k in LEGS}
    rng = {k: [r for r in R[k] if r[1] - r[0] >= 2] for k in LEGS}
    N = mo.n
    # footfalls
    want = sp["gaits"].get(gait, {}) if mo.cyc else {}
    if want.get("phase") and not want.get("floor"):
        bad, land = [], {}
        for k in LEGS:
            d = want["duty"][k[:4]]
            got = mo.down[k][:N].mean()
            if abs(got - d) > LIMIT["duty"]:
                bad.append(
                    "%s is on the ground %.0f%% of the time, the gait wants %.0f%%" % (k, 100 * got, 100 * d)
                )
            if rng[k]:
                land[k] = (max(rng[k], key=lambda r: r[1] - r[0])[0] / N) % 1
        if len(land) == 4:
            sh = lambda flip: {
                k: (land[(k[:-1] + ("R" if k.endswith("L") else "L")) if flip else k]) for k in LEGS
            }
            best = None
            for flip in (False, True):  # the mirrored gait (right lead) is just as good
                l = sh(flip)
                e = {k: (l[k] - want["phase"][k]) for k in LEGS}
                z = math.atan2(
                    sum(math.sin(2 * math.pi * v) for v in e.values()),
                    sum(math.cos(2 * math.pi * v) for v in e.values()),
                ) / (2 * math.pi)
                e = {k: (v - z + 0.5) % 1 - 0.5 for k, v in e.items()}
                if best is None or max(map(abs, e.values())) < max(map(abs, best.values())):
                    best = e
            for k, v in best.items():
                if abs(v) > LIMIT["phase"]:
                    bad.append(
                        "%s lands %.0f%% of a cycle too %s, at frame %d"
                        % (k, abs(100 * v), "late" if v > 0 else "early", F(round(land[k] * N) % N))
                    )
        put(
            "footfalls",
            bad,
            "order " + " ".join(sorted(land, key=lambda k: (land[k] - land.get("hind.L", 0)) % 1)),
        )
    elif gait in ("still", "start", "stop", "change", "walk", "trot", "gallop") and not want.get("floor"):
        put(
            "footfalls",
            ["%s never touches the ground" % k for k in LEGS if not mo.down[k].any()],
            "every foot comes down",
        )
    # slide: how far the part of the foot that touches the ground travels over the ground
    if gait not in ("rest", "swim"):
        bad, top = [], 0.0
        firm = {k: mo.feet[k][:, :, 2].min(0) < an.g + LIMIT["firm"] * H for k in LEGS}
        firm = (
            firm if all(v.any() for v in firm.values()) else mo.down
        )  # only while it really stands: a foot brushing past just above the ground is not sliding
        for k in LEGS:
            w = mo.world[k]
            T = lambda i: i % N if mo.cyc else i
            for a, b in [r for r in runs(firm[k], mo.cyc) if r[1] - r[0] >= 2]:
                d, e = np.zeros(2), 0.0
                for i in range(a, b):
                    if mo.cyc and i % N == N - 1:
                        continue
                    p, q = w[:, T(i)], w[:, T(i) + 1] if not mo.cyc or T(i) < N else None
                    z = (p[:, 2] + q[:, 2]) / 2
                    j = (
                        int(z.argmin())
                        if abs(z[0] - z[1]) > 0.001 * H
                        else int(np.linalg.norm((q - p)[:, :2], axis=1).argmin())
                    )
                    step = (q - p)[j, :2]
                    d += step
                    e = max(
                        e, np.linalg.norm(d) / H
                    )  # the furthest it gets, not where it ends: a foot may skate out and back
                top = max(top, e)
                if (
                    e > LIMIT["slide"] + 0.2 * mo.step
                ):  # a foot lands between two frames, so the fastest gaits blur by a part of one frame's travel
                    bad.append(
                        "%s slides %.2f hip heights between frames %d and %d"
                        % (k, e, F(a % N if mo.cyc else a), F(b % N if mo.cyc else b))
                    )
        put("slide", bad, "most %.3f hip heights%s" % (top, ", at %.2f m/s" % mo.speed if mo.speed else ""))
    # sink
    if skin and "sink" in only:
        P, w, foot = skin["low"], skin["low_w"], skin["foot"]
        worst = {}
        step = max(1, mo.n // 24)
        high = (0.0, 0)
        for i in range(0, mo.n + 1, step):
            sk.set_state((mo.G[i], mo.P[i]))
            z = sk.skin(P, w)[:, 2] - an.g
            high = max(high, (float(z.min()) / H, i))
            for part, mask, l in (("foot", foot, LIMIT["sink_foot"]), ("body", ~foot, LIMIT["sink_body"])):
                if mask.any():
                    j = np.nonzero(mask)[0][z[mask].argmin()]
                    v = -z[j] / H
                    if v > worst.get(part, (0, 0, 0))[0]:
                        worst[part] = (v, i, sk.names[int(w[j].argmax())], l)
        # a hoof touches down between the frames looked at above, so the soles are checked on every frame
        for k in LEGS:
            z = mo.feet[k][:, :, 2].min(0) - an.g
            i = int(z.argmin())
            v = -z[i] / H
            if v > worst.get("foot", (0,))[0]:
                worst["foot"] = (v, i, k, LIMIT["sink_foot"])
        put(
            "sink",
            [
                'the skin of "%s" is %.3f hip heights under the ground at frame %d' % (b, v, F(i))
                for v, i, b, l in worst.values()
                if v > l
            ]
            + (
                [
                    "the whole animal floats %.3f hip heights above the ground at frame %d"
                    % (high[0], F(high[1]))
                ]
                if gait in ("rest", "still", "walk", "start", "stop") and high[0] > LIMIT["float"]
                else []
            )
            if gait != "swim"
            else [],
            "deepest %.3f hip heights" % max([v[0] for v in worst.values()] + [0]),
        )
    # pops: the change of speed in one frame, against the frames around it
    if mo.n >= 6:
        G, P = mo.G, mo.P
        loop = mo.loop and _seam(mo)[0] < 2.0
        ext = (lambda x: np.concatenate([x[-3:-1], x, x[1:3]])) if loop else (lambda x: x)
        g, p = ext(G), ext(P)
        off = 0 if loop else 2
        miss = lambda x: (
            x[2:-2] - (4 * (x[1:-3] + x[3:-1]) - x[:-4] - x[4:]) / 6
        )  # how far a frame is from the smooth line through the two frames before and the two after
        par = [q if q >= 0 else i for i, q in enumerate(sk.parent)]
        rel = np.einsum("tbji,tbjk->tbik", g[:, par], g)
        rel[:, [i for i, q in enumerate(sk.parent) if q < 0]] = g[
            :, [i for i, q in enumerate(sk.parent) if q < 0]
        ]
        acc = np.linalg.norm(miss(rel), axis=(2, 3)) / math.sqrt(2) / D2R
        mov = np.linalg.norm(miss(p), axis=2) / H
        bad = []
        for a, floor, word in (
            (acc, LIMIT["pop_deg"], "%.0f degrees"),
            (mov, LIMIT["pop_move"], "%.2f hip heights"),
        ):
            T = len(a)
            cyc = mo.n if mo.cyc else mo.n * 0.65 if gait == "jump" else mo.info.get("stride_frames") or 60
            floor = max(
                floor, floor * 1300 / cyc**2, 0.6 * mo.step if a is mov else 0
            )  # a fast stride really does speed its joints up faster
            for t, b in zip(*np.nonzero(a > floor)):
                near = [
                    a[(t + d) % T if loop else min(max(t + d, 0), T - 1), b]
                    for d in (-6, -5, -4, -3, 3, 4, 5, 6)
                ]
                if a[t, b] > LIMIT["pop_times"] * max(np.median(near), floor / 6):
                    bad.append(
                        (
                            a[t, b] / floor,
                            ('"%s" jumps ' + word + " at frame %d") % (sk.names[b], a[t, b], F(t + off)),
                        )
                    )
        bad.sort(reverse=True)
        put("pops", [w for _, w in bad[:1]], "none")
    # sides
    if mo.cyc:
        bad, words = [], []
        for k in ("hind", "fore"):
            f = [np.angle(np.fft.rfft(mo.feet[k + s][0, :N, 0])[1]) / (2 * math.pi) for s in (".L", ".R")]
            d = abs((f[0] - f[1] + 0.5) % 1 - 0.5)
            need = 0.04 if gait == "gallop" else 0.35
            words.append("%s %.0f%% of a cycle apart" % (k, 100 * d))
            if d < need:
                bad.append(
                    "left and right %s legs are only %.0f%% of a cycle apart, at least %.0f%% wanted"
                    % (k, 100 * d, 100 * need)
                )
        put("sides", bad, ", ".join(words))
    # back
    if gait == "gallop" and mo.cyc:
        chest, hip = sk.id[an.m["chest"]], sk.id[an.m["spine"][0]]
        rel = np.einsum("tji,tjk->tik", mo.G[:, hip], mo.G[:, chest])[:N]
        fl = np.degrees(np.arctan2(rel[:, 0, 2], rel[:, 2, 2]))
        r = np.ptp(fl)
        x = mo.feet["hind.L"][0, :N, 0] + mo.feet["hind.R"][0, :N, 0]
        h = lambda v: np.angle(np.fft.rfft(v)[1]) / (2 * math.pi)
        ph = abs((h(fl) - h(x) + 0.5) % 1 - 0.5)
        need = sp.get("back_min", {}).get("gallop", LIMIT["back"]["gallop"])
        bad = []
        if r < need:
            bad.append(
                "the back is stiff: it bends %.0f degrees over the stride, at least %.0f wanted (straightest at frame %d)"
                % (r, need, F(int(fl.argmin())))
            )
        elif ph > 0.25:
            bad.append(
                "the back rounds at the wrong time: roundest at frame %d, but the hind feet are furthest forward at frame %d"
                % (F(int(fl.argmax())), F(int(x.argmax())))
            )
        put("back", bad, "bends %.0f degrees, roundest at frame %d" % (r, F(int(fl.argmax()))))
    # fold
    if gait in LIMIT["fold"]:
        bad, words = [], []
        for k in LEGS:
            j = "carpus" if k.startswith("fore") else "stifle" if an.legs[k].flat else "hock"
            v = A[k][j]
            r = float(np.percentile(v, 90) - v.min())
            need = LIMIT["fold" if k.startswith("fore") else "hind_fold"][gait]
            words.append("%s %.0f" % (k, r))
            if r < need:
                bad.append(
                    "%s swings stiffly: its %s folds only %.0f degrees, at least %.0f wanted (most at frame %d)"
                    % (k, j, r, need, F(int(v.argmin())))
                )
        put("fold", bad, "degrees: " + " ".join(words))
    # seam
    if mo.loop:
        d, v, b = _seam(mo)
        bad = []
        if d > 1.0:
            bad.append(
                '"%s" is %.1f degrees away from its first frame at the last frame, %d' % (b, d, F(mo.n))
            )
        elif v > 5.0 * max(1, 1300 / mo.n**2):
            bad.append(
                '"%s" changes speed by %.1f degrees per frame across the loop, frame %d to %d'
                % (b, v, F(mo.n), F(0))
            )
        put("seam", bad, "off by %.2f degrees" % d)
    # joins: a one-time clip begins and ends on the pose of its neighbours
    bad = []
    for key, i, j in (("from", 0, 0), ("to", -1, 0)):
        a = bpy.data.actions.get(mo.info.get(key) or "")
        if a is None:
            continue
        set_action(sk.arm, a)
        bpy.context.scene.frame_set(int(a.frame_range[j]))
        sk.read()
        d = np.linalg.norm(sk.G - mo.G[i], axis=(1, 2)) / math.sqrt(2) / D2R
        p = np.linalg.norm(sk.P - mo.P[i], axis=1) / H
        b = int(d.argmax())
        q = int(p.argmax())
        if d[b] > LIMIT["join_deg"] or p[q] > LIMIT["join_move"]:
            bad.append(
                '%s "%s" does not fit: "%s" is %.0f degrees and "%s" %.2f hip heights away, at frame %d'
                % (
                    {"from": "the start after", "to": "the end before"}[key],
                    a.name,
                    sk.names[b],
                    d[b],
                    sk.names[q],
                    p[q],
                    F(i % (mo.n + 1)),
                )
            )
    if mo.info.get("from"):
        put("joins", bad, "%s, then %s" % (mo.info["from"], mo.info["to"]))
    # belly
    if (
        skin
        and "belly" in only
        and gait in ("walk", "trot", "gallop", "swim", "start", "stop", "jump", "change")
    ):
        from skin import belly_travel

        v = belly_travel(
            sk, an.m, an.pts, an.w, [(mo.G[i], mo.P[i]) for i in np.linspace(0, mo.n, 11).astype(int)]
        )
        put(
            "belly",
            [
                "belly skin travels %.3f of the trunk length against the back, at most %.2f allowed (frames %d to %d)"
                % (v, LIMIT["belly"], F(0), F(mo.n))
            ]
            if v > LIMIT["belly"]
            else [],
            "travels %.3f of the trunk length" % v,
        )
    if skin and "tears" in only and len(skin["pairs"]):
        a, b = skin["pairs"].T
        worst = (0.0, 0, 0)
        for i in np.linspace(0, mo.n, 11).astype(int):
            sk.set_state((mo.G[i], mo.P[i]))
            d = np.linalg.norm(sk.skin(an.pts[a], an.w[a]) - sk.skin(an.pts[b], an.w[b]), axis=1) / H
            worst = max(worst, (float(d.max()), int(i), int(d.argmax())))
        v, i, k = worst
        bone = sk.names[int(an.w[a[k]].argmax())]
        bad = ['the skin opens %.3f hip heights at "%s" at frame %d' % (v, bone, F(i))]
        put("tears", bad if v > LIMIT["tears"] else [], "widest gap %.3f hip heights" % v)
    if skin and "leaks" in only:
        k = max(skin["leaks"], key=skin["leaks"].get)
        v = skin["leaks"][k]
        bad = ["%.0f%% of the skin of the lower %s leg follows another leg" % (100 * v, k)]
        put("leaks", bad if v > LIMIT["leaks"] else [], "at most %.1f%% of a leg" % (100 * v))
    if skin and "cross" in only and gait not in ("rest", "swim"):
        worst = (0.0, 0, "", "")
        for i in np.unique(
            np.linspace(0, mo.n, 100).astype(int)
        ):  # thin legs pass each other in a few frames
            sk.set_state((mo.G[i], mo.P[i]))
            for (a, b), v in crossed(an, skin["shins"]).items():
                worst = max(worst, (v, int(i), a, b))
        v, i, a, b = worst
        bad = [
            "%s and %s pass through each other at frame %d (%.0f%% of a lower leg)" % (a, b, F(i), 100 * v)
        ]
        put(
            "cross",
            bad if v > LIMIT["cross"] else [],
            "at most %.1f%% of a lower leg touches another" % (100 * v),
        )
    return {k: v for k, v in out.items() if k in only}


def crossed(an, shins):
    """{(leg, leg): share of the lower leg that touches the other one} for the pose the skeleton is in now."""
    tree = {
        k: BVHTree.FromPolygons(an.sk.skin(an.pts[ix], an.w[ix]).tolist(), tri.tolist())
        for k, (ix, tri) in shins.items()
        if len(tri)
    }
    out = {}
    for a, b in itertools.combinations(tree, 2):
        hit = tree[a].overlap(tree[b])
        out[a, b] = max(len({h[q] for h in hit}) / len(shins[k][1]) for q, k in enumerate((a, b)))
    return out


def _seam(mo):
    sk = mo.an.sk
    ang = lambda a, b: np.linalg.norm(a - b, axis=(1, 2)) / math.sqrt(2) / D2R
    d = ang(mo.G[0], mo.G[-1]) + np.linalg.norm(mo.P[0] - mo.P[-1], axis=1) / mo.an.H * 60
    a = ang(mo.G[1] - mo.G[0], mo.G[-1] - mo.G[-2])
    near = np.maximum(
        ang(mo.G[2] - mo.G[1], mo.G[1] - mo.G[0]), ang(mo.G[-1] - mo.G[-2], mo.G[-2] - mo.G[-3])
    )
    v = np.maximum(a - 2.5 * near, 0)
    i = int(d.argmax()) if d.max() > 1 else int(v.argmax())
    return float(d.max()), float(v.max()), sk.names[i]


def prepare(arm, me, m, sp):
    """(Animal, skin points for the ground check)"""
    pts = np.concatenate([mesh_points(o) for o in me])
    order = Skeleton(arm, m["forward"], m["up"]).names
    w = np.concatenate([mesh_weights(o, order) for o in me])
    an = Animal(arm, m, sp, pts, w)
    feet = np.zeros(len(pts), bool)
    for L in an.legs.values():
        feet |= an.w[:, an.sk.desc[an.sk.id[L.end]]].sum(1) > 0.5
    r = np.random.RandomState(0)
    pick = lambda ix, n: ix if len(ix) <= n else r.choice(ix, n, replace=False)
    low = np.concatenate([pick(np.nonzero(feet)[0], 2500), pick(np.nonzero(~feet)[0], 5000)])
    return an, {"low": an.pts[low], "low_w": an.w[low], "foot": feet[low], **skin_facts(an, me)}


def skin_facts(an, me):
    """What the skin checks need: points that lie in one place, how much of each lower leg follows another leg, and the faces of each lower leg."""
    _, group = np.unique(np.round(an.pts / (1e-5 * an.H)).astype(np.int64), axis=0, return_inverse=True)
    group = group.ravel()
    order = np.argsort(group, kind="stable")
    same = group[order[1:]] == group[order[:-1]]
    pairs = np.stack([order[:-1][same], order[1:][same]], 1)
    differ = np.abs(an.w[pairs[:, 0]] - an.w[pairs[:, 1]]).sum(1) > 1e-3
    tris, first = [], 0
    for o in me:
        o.data.calc_loop_triangles()
        t = np.empty(len(o.data.loop_triangles) * 3, int)
        o.data.loop_triangles.foreach_get("vertices", t)
        tris.append(t.reshape(-1, 3) + first)
        first += len(o.data.vertices)
    tris = np.concatenate(tris)
    lower = {k: an.sk.desc[an.sk.id[leg.up[1]]] for k, leg in an.legs.items()}
    held = {k: an.w[:, ix].sum(1) for k, ix in lower.items()}
    leaks, shins = {}, {}
    for k in LEGS:
        mine = held[k] > 0.5
        others = np.sum([held[q] for q in LEGS if q != k], 0)
        leaks[k] = float((others[mine] > 0.05).mean()) if mine.any() else 0.0
        shin = an.w[:, an.sk.desc[an.sk.id[an.legs[k].up[-1]]]].sum(1) > 0.5  # below the carpus or hock
        t = tris[shin[tris].all(1)]
        ix, t = np.unique(t, return_inverse=True)
        shins[k] = ix, t.reshape(-1, 3)
    return {"pairs": pairs[differ], "leaks": leaks, "shins": shins}


def infos(arm):
    try:
        return json.loads(arm.get("creature_clips", "{}"))
    except ValueError:
        return {}


if __name__ == "__main__":
    p = parser("check", __doc__)
    p.add_argument("--species", help="default: the one the file was built for")
    p.add_argument("--map")
    p.add_argument("--clips", help="comma separated; default all")
    p.add_argument(
        "--as",
        dest="kind",
        default="",
        help="tell what a clip is, for clips made elsewhere: --as Anim_03=gallop,Run=trot",
    )
    p.add_argument("--only", help="comma separated check names")
    p.add_argument("--json", help="also write the results here")
    a = parse(p)
    arm, me = load(a.file)
    m = json.loads(arm["creature_map"]) if "creature_map" in arm and not a.map else find_map(a.file, a.map)
    name = a.species or arm.get("creature_species")
    if not name:
        stop(
            "no species given.",
            "add --species with one of: " + ", ".join(sorted(f[:-5] for f in os.listdir(SPECIES))),
        )
    miss = [b for v in m["legs"].values() for b in v.values() if b not in arm.data.bones]
    if miss:
        stop(
            'the bone map names "%s", which this skeleton does not have.' % miss[0],
            'run "detect" on this file, or pass the right --map.',
        )
    acts = [x for x in bpy.data.actions if len(x.fcurves if hasattr(x, "fcurves") else x.slots)]
    sp = species(name)
    only = a.only.split(",") if a.only else NAMES
    bad = [x for x in only if x not in NAMES]
    if bad:
        stop('there is no check "%s".' % bad[0], "use: " + ", ".join(NAMES))
    if a.clips:
        want = a.clips.split(",")
        lost = [c for c in want if c not in bpy.data.actions]
        acts = [bpy.data.actions[c] for c in want if c in bpy.data.actions]
        if lost:
            stop('there is no clip "%s".' % lost[0], "use: " + ", ".join(x.name for x in bpy.data.actions))
    if not acts:
        stop("this file has no clips.", 'run "animate" first, or open the file that has them.')
    kinds = dict(x.split("=", 1) for x in a.kind.split(",") if "=" in x)
    an, skin = prepare(arm, me, m, sp)
    info = infos(arm)
    fps = bpy.context.scene.render.fps / bpy.context.scene.render.fps_base
    res = {}
    fails = 0
    for act in acts:
        i = dict(info.get(act.name, {}))
        i.update({"gait": kinds[act.name]} if act.name in kinds else {})
        mo = Motion(an, act, i, fps)
        r = res[act.name] = check(mo, sp, skin, only)
        ok = all(v[0] for v in r.values())
        fails += not ok
        say("%s  %-12s %s, %d frames" % ("PASS" if ok else "FAIL", act.name, mo.gait, mo.n))
        for k, (good, words) in r.items():
            say("      %s %-10s %s" % ("pass" if good else "FAIL", k, words))
        for k, (good, _) in r.items():
            if not good:
                say("      TRY  %-10s %s" % (k, TRY[k]))
    if a.json:
        write_json(
            a.json, {c: {k: {"pass": v[0], "detail": v[1]} for k, v in r.items()} for c, r in res.items()}
        )
    say(
        'CHECK PASS: all %d clips. Now look at them with "sheet"; numbers cannot see everything.' % len(res)
        if not fails
        else "CHECK FAIL: %d of %d clips" % (fails, len(res))
    )
    finish(1 if fails else 0)

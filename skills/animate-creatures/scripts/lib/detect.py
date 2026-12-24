"""Find the hip, stifle, hock, shoulder, elbow, carpus, feet, spine, neck and tail of any four-legged skeleton.

It looks at where the joints are and how they are connected. Bone names are only used afterwards, to see if they disagree.
Anything it cannot tell is reported as unsure. It never fills a gap with a guess."""

import os
import sys
import itertools
import math
import re

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from common import finish, load, mesh_points, mesh_weights, parse, parser, say, stop, write_json
from skeleton import Skeleton

HIND, FORE = (
    ("hip", "stifle", "hock", "fetlock", "toe"),
    ("scapula", "shoulder", "elbow", "carpus", "fetlock", "toe"),
)


class Unsure(Exception):
    """The skeleton as a whole cannot be read."""


def joints_of(sk):
    """Joints = bone heads. When tails are meaningful (they meet the next bone), the last tail counts as a joint too."""
    kids = [[j for j in range(sk.n) if sk.parent[j] == i] for i in range(sk.n)]
    size = np.ptp(sk.h, 0).max() or 1.0
    near = [
        min(np.linalg.norm(sk.tail[i] - sk.h[j]) for j in k) < 0.02 * size for i, k in enumerate(kids) if k
    ]
    return kids, (np.mean(near) if near else 0) > 0.55


def feet_of(sk, kids, tails, ground, H, skip=()):
    """Groups of low chain ends. Toes of one paw belong together."""
    ends = []
    for i in range(sk.n):
        if kids[i] or i in skip:
            continue
        p = sk.tail[i] if tails and sk.tail[i][2] < sk.h[i][2] + 0.02 * H else sk.h[i]
        if p[2] - ground < 0.13 * H:
            ends.append((i, p))
    chain = lambda i: [i] + (chain(sk.parent[i]) if sk.parent[i] >= 0 else [])
    length = lambda c: sum(np.linalg.norm(sk.h[a] - sk.h[b]) for a, b in zip(c, c[1:]))
    groups = []
    for i, p in ends:
        for g in groups:
            j, q = g[0]
            a, b = chain(i), chain(j)
            m = next((x for x in a if x in b), None)
            if (
                m is not None
                and max(length(a[: a.index(m) + 1]), length(b[: b.index(m) + 1])) < 0.3 * H
                and sk.h[m][2] - ground < 0.45 * H
                and np.linalg.norm(p - q) < 0.3 * H
            ):
                g.append((i, p))
                break
        else:
            groups.append([(i, p)])
    return groups, chain


def symmetry(P, along=0.35):
    """The upright plane that splits the animal into left and right. P: points, z up. Returns (normal, offset, error, error of the best other plane).
    Matching along the body counts less, because a standing animal rarely has its feet level."""
    P = P[np.linspace(0, len(P) - 1, min(len(P), 500)).astype(int)]

    def err(deg):
        n = np.array([math.cos(math.radians(deg)), math.sin(math.radians(deg)), 0])
        f = np.array([-n[1], n[0], 0])
        u = P @ n
        q = np.stack([u, along * (P @ f), P[:, 2]], 1)
        best = (9e9, 0)
        for o in (np.median(u), u.mean(), (np.percentile(u, 4) + np.percentile(u, 96)) / 2):
            r = q * [-1, 1, 1] + [2 * o, 0, 0]
            best = min(best, (float(np.sqrt(((q[:, None] - r[None]) ** 2).sum(2)).min(1).mean()), float(o)))
        return best

    size = np.ptp(P, 0).max()
    coarse = {d: err(d) for d in range(0, 180, 4)}
    d0 = min(coarse, key=lambda d: coarse[d][0])
    fine = {d: err(d) for d in np.arange(d0 - 4, d0 + 4.1, 0.5)}
    d1 = min(fine, key=lambda d: fine[d][0])
    far = min(v[0] for d, v in coarse.items() if 35 < (d - d1) % 180 < 145)
    n = np.array([math.cos(math.radians(d1)), math.sin(math.radians(d1)), 0])
    return n, fine[d1][1], fine[d1][0] / size, far / size


def assign(P, kind, ground, ref):
    """Match a chain of joints (top to toe) with anatomical names. Returns [(cost, indexes)], best first.
    The bends decide: a stifle points forward, a hock and an elbow point backward, a carpus is nearly straight."""
    n = len(P)
    z = (P[:, 2] - ground) / ref
    out = []
    want = {
        "hip": (1.0, 0.10),
        "stifle": (0.70, 0.12),
        "hock": (0.38, 0.16),
        "fetlock": (0.12, 0.07),
        "toe": (0.02, 0.05),
        "scapula": (1.12, 0.16),
        "shoulder": (0.88, 0.16),
        "elbow": (0.68, 0.13),
        "carpus": (0.34, 0.14),
    }
    side = lambda a, b, c: (
        ((b - a)[0] * -(c - a)[2] + (b - a)[2] * (c - a)[0]) / (np.linalg.norm((c - a)[[0, 2]]) ** 2 + 1e-9)
    )  # + = b lies in front of the line a..c
    roles = HIND if kind == "hind" else FORE
    drops = [()] + [("fetlock",)] + ([("scapula",), ("scapula", "fetlock")] if kind == "fore" else [])
    for drop in drops:
        r = [x for x in roles if x not in drop]
        if len(r) > n:
            continue
        for c in itertools.combinations(range(n - 1), len(r) - 1):
            c = c + (n - 1,)
            d = dict(zip(r, c))
            p = lambda k: P[d[k]]
            cost = sum(((z[d[k]] - want[k][0]) / want[k][1]) ** 2 for k in r) * 0.5 + 2.0 * len(drop)
            low = "fetlock" if "fetlock" in d else "toe"
            if kind == "hind":
                cost += 60 * max(0, 0.06 - side(p("hip"), p("stifle"), p("hock"))) + 60 * max(
                    0, 0.04 + side(p("stifle"), p("hock"), p(low))
                )
            else:
                cost += 60 * max(0, 0.04 + side(p("shoulder"), p("elbow"), p("carpus"))) + 12 * max(
                    0, abs(side(p("elbow"), p("carpus"), p(low))) - 0.12
                )
                if "scapula" in d:
                    cost += 40 * max(
                        0, 0.05 + (p("scapula") - p("shoulder"))[0] / ref
                    )  # the shoulder joint lies in front of the top of the blade
            if low == "fetlock":
                cost += 25 * max(
                    0,
                    0.45
                    - np.linalg.norm(p("fetlock") - p("hock" if kind == "hind" else "carpus"))
                    / np.linalg.norm(
                        p("hock" if kind == "hind" else "carpus") - p("stifle" if kind == "hind" else "elbow")
                    ),
                )
            for a, b in zip(
                c, c[1:]
            ):  # a joint left out between two chosen ones should lie on the line (a twist bone)
                for k in range(a + 1, b):
                    t = P[b] - P[a]
                    q = P[k] - P[a]
                    off = np.linalg.norm(q - t * np.clip(q @ t / (t @ t + 1e-12), 0, 1)) / ref
                    cost += 30 * off if r[c.index(b)] == "toe" else 90 * off + 1.2
            if c[0] > 0:
                cost += (
                    0.8 * c[0]
                )  # joints above the hip or shoulder blade: allowed, but the first is likelier
            out.append((cost, d))
    return sorted(out, key=lambda x: x[0])


def read_skeleton(arm, meshes, up=(0, 0, 1)):
    """Returns (map, unsure list)."""
    base = Skeleton(arm, (1, 0, 0), up)
    [i for i, n in enumerate(base.names) if arm.data.bones[n].use_deform]
    unsure = []
    if base.n < 12:
        raise Unsure("the skeleton has only %d bones; a four-legged animal needs at least 12." % base.n)
    kids, tails = joints_of(base)
    pts = (
        np.concatenate([mesh_points(m) for m in meshes]) @ base.C.T
        if meshes
        else np.concatenate([base.h, base.tail] if tails else [base.h])
    )
    ground = float(np.percentile(pts[:, 2], 0.05)) if meshes else float(pts[:, 2].min())
    H = float(np.percentile(base.h[:, 2], 95) - ground)
    groups, chain = feet_of(base, kids, tails, ground, H)
    if len(groups) < 4:
        raise Unsure(
            "found %d feet near the ground, not 4. This may be a two-legged or legless rig, a rig that is not standing, or a model that is not upright (Z up)."
            % len(groups)
        )
    # ---- the plane the animal is symmetric about, then the two pairs of feet
    P = base.h
    size = np.ptp(P, 0).max()
    cand = []
    for src in ([pts[pts[:, 2] > ground + 0.45 * H]] if meshes else []) + [P]:
        cand.append(symmetry(src))
    n, off, err, far = min(cand, key=lambda x: x[2] / x[3])
    best = []
    if err > 0.8 * far:
        unsure.append("the left-right plane is not clear (fit %.4f, next best %.4f)" % (err, far))
    f0 = np.cross(n, [0, 0, 1])
    feet = [np.mean([p for _, p in g], 0) for g in groups]
    for four in itertools.combinations(range(len(groups)), 4):
        for pr in (((0, 1), (2, 3)), ((0, 2), (1, 3)), ((0, 3), (1, 2))):
            e = 0.0
            for x, y in pr:
                p, q = feet[four[x]], feet[four[y]]
                e += abs(p @ n + q @ n - 2 * off) + 0.35 * abs((p - q) @ f0) + abs(p[2] - q[2])
                e += 9 * size * (abs((p - q) @ n) < 0.03 * H or (p @ n - off) * (q @ n - off) > 0)
            g1, g2 = [np.mean([feet[four[k]] for k in x], 0) @ f0 for x in pr]
            e += 9 * size * (abs(g1 - g2) < 0.2 * size)
            best.append((e / size, [tuple(four[k] for k in x) for x in pr]))
    best.sort(key=lambda x: x[0])
    err, pairs = best[0]
    mid = np.mean([feet[k] for x in pairs for k in x], 0)
    mid = mid - n * (mid @ n - off)
    if err > 9:
        raise Unsure("found %d low chain ends, but no two left-right pairs of feet among them." % len(groups))
    if len(best) > 1 and best[1][0] < err * 1.3:
        unsure.append("two different ways to pair the feet fit about equally well")
    # ---- which end is the front: read the legs both ways round, and see where the head is
    trials = []
    for sign in (1, -1):
        f = f0 * sign
        C = np.array([f, np.cross([0, 0, 1], f), [0, 0, 1]])
        Q, T = P @ C.T, base.tail @ C.T
        my = float((mid @ C.T)[1])
        prs = sorted(pairs, key=lambda pr: np.mean([p @ C.T for k in pr for _, p in groups[k]], 0)[0])
        total, legs = 0.0, {}
        for kind, pr in zip(("hind", "fore"), prs):
            ch = {}
            for g in pr:
                toe = max(groups[g], key=lambda e: (e[1] @ C.T)[0])
                ch["L" if (toe[1] @ C.T)[1] > my else "R"] = (chain(toe[0])[::-1], toe)
            if len(ch) < 2:
                total += 99
                continue
            shared = set(ch["L"][0]) & set(ch["R"][0])
            legs[kind] = {}
            for sd, (c, toe) in ch.items():
                c = [i for i in c if i not in shared]
                X = Q[c]
                add = tails and np.linalg.norm(base.tail[c[-1]] - base.h[c[-1]]) > 0.02 * H
                if add:
                    X = np.vstack([X, T[c[-1]]])
                legs[kind][sd] = (c, X, add, max(shared, key=lambda i: len(chain(i))) if shared else None)
        if len(legs) == 2:
            hipz = max(max(x[1][:, 2]) for x in legs["hind"].values()) - ground
            for kind in legs:
                for sd, (c, X, add, top) in legs[kind].items():
                    r = assign(X, kind, ground, hipz)
                    if not r:
                        total += 50
                    else:
                        total += r[0][0]
                    legs[kind][sd] += (r,)
        mids = [i for i in range(base.n) if abs(Q[i, 1] - my) < 0.06 * size]
        fx = [np.mean([p @ C.T for k in pr for _, p in groups[k]], 0)[0] for pr in prs]
        ahead = max((Q[i, 2] for i in mids if Q[i, 0] > fx[1]), default=ground) - ground
        behind = max((Q[i, 2] for i in mids if Q[i, 0] < fx[0]), default=ground) - ground
        reach = (
            max((Q[i, 0] for i in mids), default=0) - fx[1],
            fx[0] - min((Q[i, 0] for i in mids), default=0),
        )
        trials.append(
            dict(C=C, f=f, legs=legs, cost=total, head=ahead - behind, reach=reach, my=my, Q=Q, fx=fx)
        )
    legvote = trials[1]["cost"] - trials[0]["cost"]
    headvote = trials[0]["head"] / H
    t = trials[0] if legvote >= 0 else trials[1]
    if max(x["cost"] for x in trials) > 9e2 and min(x["cost"] for x in trials) > 90:
        raise Unsure("the legs cannot be read as front and hind legs of an animal in either direction.")
    if abs(legvote) < 3:
        t = trials[0] if headvote > 0 else trials[1]
        unsure.append("the bends of the legs do not show which end is the front")
    elif abs(headvote) > 0.12 and (headvote > 0) != (legvote > 0):
        unsure.append("the legs say the animal faces one way, the highest point (head) says the other")
    sk = Skeleton(arm, base.C.T @ t["f"], up)
    Q, my, names = sk.h, t["my"], sk.names
    if 0 < max(np.abs(sk.C[0][:2])) and max(np.abs(sk.C[0])) > 0.985:  # snap a nearly exact axis
        k = int(np.argmax(np.abs(sk.C[0])))
        v = np.zeros(3)
        v[k] = np.sign(sk.C[0][k])
        sk = Skeleton(arm, v, up)
        Q = sk.h
    # ---- legs
    out = {}
    best_of = {}
    for kind in ("hind", "fore"):
        for sd in ("L", "R"):
            if sd not in t["legs"].get(kind, {}):
                raise Unsure("could not tell the left %s leg from the right one." % kind)
            c, X, add, top, r = t["legs"][kind][sd]
            if not r:
                raise Unsure(
                    "the %s %s leg has too few joints (%d). Needed: hip, stifle, hock and a foot, or shoulder, elbow, carpus and a foot."
                    % ({"L": "left", "R": "right"}[sd], kind, len(X))
                )
            best_of[kind, sd] = (c, X, add, r)
        (ca, Xa, aa, ra), (cb, Xb, ab, rb) = best_of[kind, "L"], best_of[kind, "R"]
        if (
            len(Xa) == len(Xb) and ra[0][1] != rb[0][1]
        ):  # both sides must agree: take the reading that suits both
            both = {tuple(d.items()): v for v, d in rb}
            ra = sorted(
                [(v + both[tuple(d.items())], d) for v, d in ra if tuple(d.items()) in both],
                key=lambda x: x[0],
            )
            rb = ra
            if len(ra) > 1 and ra[1][0] - ra[0][0] < 2:
                unsure.append("left and right %s legs read differently" % kind)
        for sd, (c, X, add, r) in (("L", (ca, Xa, aa, ra)), ("R", (cb, Xb, ab, rb))):
            v, d = r[0]
            leg = {k: names[c[i]] if i < len(c) else names[c[-1]] + ":tail" for k, i in d.items()}
            label = "%s %s leg" % ({"L": "left", "R": "right"}[sd], kind)
            if v > 14:
                unsure.append("%s: no reading of the joints fits a real leg well (cost %.0f)" % (label, v))
            rival = next(
                (
                    (q, e)
                    for q, e in r[1:]
                    if any(
                        d.get(k) != e.get(k) for k in ("hip", "stifle", "hock", "shoulder", "elbow", "carpus")
                    )
                ),
                None,
            )
            if rival and rival[0] - v < 1.0:
                k = next(
                    k
                    for k in ("hip", "stifle", "hock", "shoulder", "elbow", "carpus")
                    if d.get(k) != rival[1].get(k)
                )
                o = rival[1].get(k)
                unsure.append(
                    "%s: the %s could be %s or %s"
                    % (label, k, leg.get(k), names[c[o]] if o is not None and o < len(c) else "missing")
                )
            out[kind + "." + sd] = leg
    share = {b for s_ in "LR" for b in out["hind." + s_].values()} & {
        b for s_ in "LR" for b in out["fore." + s_].values()
    }
    if share:
        raise Unsure(
            "front and hind legs share bones (%s). This looks like a two-legged animal."
            % ", ".join(sorted(share)[:3])
        )
    # ---- trunk: the way through the skeleton from the hind legs to the front legs
    up_ = lambda i: chain(i)
    lca = lambda a, b: next((x for x in up_(a) if x in up_(b)), None)
    hips = lca(sk.id[out["hind.L"]["hip"]], sk.id[out["hind.R"]["hip"]])
    first = {sd: out["fore." + sd].get("scapula", out["fore." + sd]["shoulder"]) for sd in "LR"}
    chest = lca(sk.id[first["L"]], sk.id[first["R"]])
    if hips is None or chest is None:
        raise Unsure("the legs are not connected to one body. Join the skeleton under a single root bone.")
    top = lca(hips, chest)
    if top is None:
        raise Unsure("hips and chest are not connected.")
    a, b = up_(hips), up_(chest)
    spine = a[: a.index(top) + 1] + b[: b.index(top)][::-1]
    hipx, shx = (
        np.mean([Q[sk.id[out["hind." + s]["hip"]], 0] for s in "LR"]),
        np.mean([Q[sk.id[out["fore." + s]["shoulder"]], 0] for s in "LR"]),
    )
    L = shx - hipx
    spine = [
        i
        for i in spine
        if abs(Q[i, 1] - my) < 0.08 * size
        and not (i == top and i != hips and i != chest and not hipx - 0.25 * L < Q[i, 0] < shx + 0.1 * L)
    ]
    legbones = {i for k in t["legs"] for s in t["legs"][k] for i in t["legs"][k][s][0]}
    if hips == chest:
        unsure.append("hips and chest are the same bone, so the back cannot bend")
    elif len(spine) < 3:
        unsure.append(
            "only %d bone(s) between hips and chest: the back can hardly bend in a gallop"
            % max(0, len(spine) - 2)
        )

    # ---- neck, head, tail: chains on the midline that leave the trunk at either end
    def line(start, go):
        """Longest midline chain below a trunk bone that ends far in the direction go (+1 front, -1 back)."""
        res = []
        for i in range(sk.n):
            if i in legbones or i in spine or kids[i]:
                continue
            c = up_(i)
            if start is not None and not any(x in c for x in start):
                continue
            c = c[: next((k for k, x in enumerate(c) if x in spine or x in legbones or x == top), len(c))][
                ::-1
            ]
            c = [x for x in c]
            while c and abs(Q[c[-1], 1] - my) > 0.035 * size:
                c.pop()
            if c:
                res.append((go * Q[c[-1], 0] + (0.2 * Q[c[-1], 2] if go > 0 else 0), len(c), c))
        res = [r for r in res if go * (Q[r[2][-1], 0] - (shx if go > 0 else hipx)) > -0.12 * L]
        return max(res, key=lambda r: r[:2])[2] if res else []

    neck, tail = line(None, 1), line(None, -1)
    if neck and tail and neck == tail:
        tail = []
    head = None
    ears = []
    if neck:  # the head is where the ears, eyes or jaw branch off; if nothing branches, the last bone that carries skin
        pair = lambda i: [k for k in kids[i] if abs(Q[k, 1] - my) > 0.012 * size]
        hd = next((i for i in neck[1:] if len(pair(i)) >= 2), None)
        if hd is None:
            w = None if not meshes else sum(mesh_weights(m, names).sum(0) for m in meshes)
            cand = [i for i in neck if w is None or w[i] > 0.02 * w[neck].sum()]
            hd = cand[-1] if cand else neck[-1]
        else:
            for sgn in (1, -1):  # on each side, the branch that ends highest is the ear
                es = []
                for k in pair(hd):
                    e = [k]
                    while kids[e[-1]]:
                        e.append(kids[e[-1]][0])
                    if (Q[k, 1] - my) * sgn > 0:
                        es.append((sk.tail[e[-1]][2] if tails else Q[e[-1], 2], [names[x] for x in e]))
                if es and max(es)[0] > Q[hd, 2]:
                    ears.append(max(es)[1])
            if len(ears) != 2:
                ears = []
        head = names[hd]
        neck = [names[i] for i in neck[: neck.index(hd)]]
        if not neck:
            unsure.append("found a head but no neck bone")
    else:
        unsure.append("no neck and head found on the midline in front of the shoulders")
    if not tail:
        unsure.append('no tail found (add "reviewed": true if the animal has none)')
    # ---- do the names agree?
    words = lambda s: " ".join(
        re.sub(r"([a-z])([A-Z])", r"\1 \2", s).replace("_", " ").replace(".", " ").replace("-", " ").split()
    ).lower()
    clash = []
    for k, leg in out.items():
        kind, sd = k.split(".")
        for role, b in leg.items():
            w = words(b.replace(":tail", "")).split()
            o = {"L": ("r", "right"), "R": ("l", "left")}[sd]
            own = {"L": ("l", "left"), "R": ("r", "right")}[sd]
            if any(x in w for x in o) and not any(x in w for x in own):
                clash.append(
                    "%s is on the %s but its name says %s" % (b, {"L": "left", "R": "right"}[sd], o[1])
                )
            if any(x in w for x in (("front", "fore") if kind == "hind" else ("hind", "rear", "back"))):
                clash.append("%s reads as a %s leg but is named otherwise" % (b, kind))
    if clash:
        unsure.append(
            "names disagree with the shape: "
            + "; ".join(clash[:3])
            + (" and %d more" % (len(clash) - 3) if len(clash) > 3 else "")
        )
    hipz = float(np.mean([Q[sk.id[out["hind." + s]["hip"]], 2] for s in "LR"]) - ground)
    m = {
        "version": 2,
        "forward": [round(float(x), 4) for x in sk.C[0]],
        "up": [round(float(x), 4) for x in sk.C[2]],
        "ground": round(ground, 5),
        "hip_height": round(hipz, 5),
        "trunk_length": round(float(L), 5),
        "status": "unsure" if unsure else "sure",
        "unsure": unsure,
        "root": names[next(i for i in range(sk.n) if sk.parent[i] < 0 and hips in sk.desc[i])],
        "hips": names[hips],
        "chest": names[chest],
        "spine": [names[i] for i in spine],
        "neck": neck,
        "head": head,
        "ears": ears,
        "tail": [names[i] for i in tail],
        "legs": out,
    }
    return m, unsure


if __name__ == "__main__":
    p = parser("detect", __doc__.split("\n")[0])
    p.add_argument("-o", "--out", required=True, help="folder for map.json and skeleton.png")
    p.add_argument("--no-picture", action="store_true", help="skip the picture (not recommended)")
    a = parse(p)
    arm, me = load(a.file)
    os.makedirs(a.out, exist_ok=True)
    try:
        m, unsure = read_skeleton(arm, me)
    except Unsure as e:
        stop(
            "this skeleton could not be read: " + str(e),
            "check that the model stands upright on four feet with Z up in Blender. For an unusual rig, write map.json by hand (format: references/bone-map.md).",
        )
    path = os.path.join(a.out, "map.json")
    write_json(path, m)
    say("forward %s, hip height %.3f, trunk %.3f" % (m["forward"], m["hip_height"], m["trunk_length"]))
    for k, leg in m["legs"].items():
        say("%-7s" % k, "  ".join("%s=%s" % x for x in leg.items()))
    say("spine  ", " > ".join(m["spine"]))
    say("neck   ", " > ".join(m["neck"] + [str(m["head"])]))
    say("tail   ", " > ".join(m["tail"]))
    say("ears   ", " | ".join(" > ".join(e) for e in m["ears"]) or "none")
    if not a.no_picture:
        from picture import skeleton_picture

        pic = os.path.join(a.out, "skeleton.png")
        skeleton_picture(arm, me, m, pic)
        say("picture: " + pic + "  <- open it and check every label before you go on")
    if unsure:
        say("UNSURE")
        [say("  - " + u) for u in unsure]
        say('WHAT TO DO: look at the picture, correct map.json, then add "reviewed": true to it.')
        finish(1)
    say("SURE  wrote " + path)
    finish(0)

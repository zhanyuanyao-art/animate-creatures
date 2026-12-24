"""Builds motion from footfalls: first where and when each foot is on the ground, then the trunk, then the legs reach for the feet.

Everything is in the animal's axes (x forward, y left, z up) in the frame that travels with it, so clips play in place; the distance per cycle is reported.
Phases run 0 to 1 per cycle. Phase 0 is when the first hind foot lands. Lengths in the species file are fractions of hip height, angles are degrees."""

import bisect
import math
import numpy as np
from skeleton import Skeleton, rot, lean, D2R

LEGS = ("hind.L", "fore.L", "hind.R", "fore.R")
clamp = lambda x, a, b: max(a, min(b, x))
SPARE = 8.0  # degrees a planted leg keeps in hand before it is straight: a leg that locks snaps


def ease(x):
    x = clamp(x, 0.0, 1.0)
    return x * x * x * (x * (x * 6 - 15) + 10)


def curve(keys, t, cyclic=True):
    """Smooth line through [[t, value], ...]. A plain number is a constant."""
    if not isinstance(keys, (list, tuple)):
        return float(keys)
    k = sorted((a % 1.0 if cyclic else a, b) for a, b in keys)
    if cyclic:
        t %= 1.0
        k = [(a - 1, b) for a, b in k] + k + [(a + 1, b) for a, b in k]
    elif t <= k[0][0]:
        return k[0][1]
    elif t >= k[-1][0]:
        return k[-1][1]
    i = clamp(bisect.bisect_right([a for a, _ in k], t) - 1, 0, len(k) - 2)

    def slope(j):  # flat at every high and low point, so the line never overshoots its keys
        if j <= 0 or j >= len(k) - 1:
            return 0.0
        a, b = (
            (k[j][1] - k[j - 1][1]) / (k[j][0] - k[j - 1][0]),
            (k[j + 1][1] - k[j][1]) / (k[j + 1][0] - k[j][0]),
        )
        return 0.0 if a * b <= 0 else 2 * a * b / (a + b)

    (t0, v0), (t1, v1) = k[i], k[i + 1]
    h = t1 - t0
    u = (t - t0) / h
    return (
        v0 * (1 + 2 * u) * (1 - u) ** 2
        + slope(i) * h * u * (1 - u) ** 2
        + v1 * u * u * (3 - 2 * u)
        + slope(i + 1) * h * u * u * (u - 1)
    )


def shortest(a, b):
    """Rotation that brings direction a onto direction b."""
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    v = np.cross(a, b)
    c = a @ b
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K / (1 + c)


class Leg:
    pass


w_ = lambda w, sk, bone: w[:, sk.desc[sk.id[bone]]].sum(1)


class Animal:
    def __init__(s, arm, m, sp, pts, w):
        """m: bone map, sp: species file, pts and w: rest skin points in world axes and their weights (they give the real sole of each foot)"""
        s.sk = sk = Skeleton(arm, m["forward"], m["up"])
        s.m, s.sp = m, sp
        s.pts, s.w = pts @ sk.C.T, w
        s.H = m["hip_height"]
        s.g = m["ground"]
        s.legs = {}
        s.over = 0.0
        s.track = None
        s.worst = None
        s.gentle = False
        s.soft = 0.0
        s.drop = None
        s.around = {"hind": 0.0, "fore": 0.0}  # how far a swinging foot steps out to the side, in hip heights
        s.planted = False
        s.folded = 0.0
        for name in LEGS:
            r = m["legs"][name]
            L = Leg()
            L.name = name
            L.kind = name[:4]
            L.sg = 1 if name.endswith("L") else -1
            L.flat = L.kind in sp.get("plantigrade", [])
            L.up = (
                [r["hip"], r["stifle"], r["hock"]]
                if L.kind == "hind"
                else [r["shoulder"], r["elbow"], r["carpus"]]
            )
            L.end = r["hock"] if L.flat else r.get("fetlock") or r["toe"]
            L.toe = r["toe"]
            L.pastern = "fetlock" in r and not L.flat
            L.scap = r.get("scapula") if L.kind == "fore" else None
            L.j = [sk.h[sk.id[b]].copy() for b in L.up + ([] if L.flat else [L.end])]
            L.len = [math.hypot(b[0] - a[0], b[2] - a[2]) for a, b in zip(L.j, L.j[1:])]
            L.lean = [lean(b - a) for a, b in zip(L.j, L.j[1:])]
            d = sk.desc[sk.id[L.end]]
            q = s.pts[w[:, d].sum(1) > 0.5]
            if len(q) < 8:
                q = s.pts[np.linalg.norm(s.pts - sk.h[sk.id[L.toe]], axis=1) < 0.12 * s.H]
            z = q[:, 2].min()
            sole = q[q[:, 2] < z + 0.02 * s.H]
            L.pivot = np.array([np.percentile(sole[:, 0], 97), (sole[:, 1].min() + sole[:, 1].max()) / 2, z])
            L.heel = np.array([np.percentile(sole[:, 0], 3), L.pivot[1], z])
            L.hoof = (
                lambda e: (lambda h: h if len(h) > 7 else q)(s.pts[w_(s.w, sk, e) > 0.5]) - sk.h[sk.id[e]]
            )(L.end if L.flat else L.toe)
            L.hoof = L.hoof[L.hoof[:, 2] < np.percentile(L.hoof[:, 2], 40)][:400]
            L.cloud = (q - sk.h[sk.id[L.end]])[:: max(1, len(q) // 150)]
            L.E = sk.h[sk.id[L.end]] - L.pivot
            L.T = sk.h[sk.id[L.toe]] - L.pivot
            s.legs[name] = L
        for k in ("hind", "fore"):  # left and right share one standing pose, however the model was generated
            a, b = s.legs[k + ".L"], s.legs[k + ".R"]
            x = (a.pivot[0] + b.pivot[0]) / 2
            y = (a.pivot[1] - b.pivot[1]) / 2
            c = (a.j[0][1] + b.j[0][1]) / 2
            mid = [(p + q) / 2 for p, q in zip(a.lean, b.lean)]
            for L in (a, b):
                L.home = np.array([x, c + L.sg * min(y, sp.get("track", {}).get(k, 9) * s.H / 2), s.g])
                L.rest = mid
                L.under = (
                    (a.j[0][0] + b.j[0][0]) / 2 - x if k == "hind" else 0.0
                )  # on the move the hind feet work around the hip, not around the standing place
        s.o = np.mean([L.pivot for L in s.legs.values()], 0) * [
            1,
            1,
            0,
        ]  # the point the animal turns about, and the origin of the game file: the middle of the four feet
        s.open = {**{"elbow": 158.0, "stifle": 160.0, "hock": 168.0}, **sp.get("open", {})}
        s.shut = {**{"elbow": 42.0, "stifle": 38.0}, **sp.get("shut", {})}
        s.shut0 = s.shut  # how far the solver lets a joint go, inside the limits the check uses
        s.prox = [L.up[0] for L in s.legs.values()]
        s.c0 = np.mean([sk.h[sk.id[b]] for b in s.prox], 0)
        d = sk.h[sk.id[s.prox[1]]] + sk.h[sk.id[s.prox[3]]] - sk.h[sk.id[s.prox[0]]] - sk.h[sk.id[s.prox[2]]]
        s.chord = -math.atan2(d[2], d[0]) / D2R
        n = len(m["spine"]) - 1
        q = np.array([1.0 / (i + 1) ** sp.get("spine_bias", 0.5) for i in range(n)])
        s.sw = q / q.sum()
        ix = [sk.id[b] for b in m["spine"]]
        depth = lambda i: 0 if sk.parent[i] < 0 else 1 + depth(sk.parent[i])
        s.order = sorted(range(len(ix)), key=lambda k: depth(ix[k]))
        t = ix[0]
        while not (np.isin(ix, sk.desc[t]).all()):
            t = sk.parent[t]
        s.top = t  # the bone that carries the whole trunk
        f = [s.legs[k] for k in ("fore.L", "fore.R")]
        s.scap_len = np.mean(
            [np.linalg.norm(L.j[0] - sk.h[sk.id[L.scap]]) if L.scap else 0.28 * s.H for L in f]
        )

        # many generated models look a little to one side: how far the neck and the nose are off the middle, to be taken out in every clip
        a, b = sk.h[sk.id[m["neck"][0]]], sk.h[sk.id[m["head"]]]
        ears = [i for e in m.get("ears", []) for i in sk.desc[sk.id[e[0]]]]
        hd = [i for i in sk.desc[sk.id[m["head"]]] if i not in ears]
        q = s.pts[w[:, hd].sum(1) > 0.6]
        q = q[q[:, 2] < np.percentile(q[:, 2], 60)] if len(q) > 50 else q
        yaw = lambda v: math.atan2(v[1], v[0]) / D2R
        nose = q[q[:, 0] > np.percentile(q[:, 0], 96)].mean(0) if len(q) > 50 else b + np.array([1.0, 0, 0])
        s.off = [yaw(b - a), yaw(nose - b)]
        s.off = [clamp(s.off[0], -30, 30), clamp(s.off[1] - s.off[0], -45, 45)]

    # ---- trunk
    def body(s, b):
        """b: z (rise), pitch (+ nose down), flex (+ back rounded), yaw, roll, bend (+ curls to the left), neck (+ down), nod (+ nose down), look, tail, tailyaw, ear"""
        sk, m = s.sk, s.m
        g = lambda k: b.get(k, 0.0)
        sk.reset()
        fl = g("flex")
        hip = m["spine"][0]
        D = [rot("z", g("yaw") - g("bend") / 2) @ rot("x", g("roll")) @ rot("y", g("pitch") - fl * 0.6)]
        for w in s.sw:
            D.append(rot("z", g("bend") * w) @ rot("y", fl * w) @ D[-1])
        for i in s.order:
            sk.face(
                m["spine"][i], D[i]
            )  # some skeletons grow from the hips forward, some from the chest backward: set each bone's direction, parents first
        d = sk.at(s.prox[1]) + sk.at(s.prox[3]) - sk.at(s.prox[0]) - sk.at(s.prox[2])
        sk.turn(
            s.top, rot("y", math.atan2(d[2], d[0]) / D2R + s.chord + g("pitch"))
        )  # rounding the back must not lift the hips off the legs: hold the hip to shoulder line
        n = m["neck"]
        k = len(n)
        C = sk.G[sk.id[m["chest"]]]
        sk.turn(n[0], C @ rot("z", -s.off[0]) @ C.T)
        sk.turn(m["head"], C @ rot("z", -s.off[1]) @ C.T)
        for i, q in enumerate(n):
            sk.turn(
                q,
                rot("z", (g("look") * 0.7 + g("bend") * 0.3) / k)
                @ rot("y", (g("neck") - (g("pitch") + fl * 0.4) * 0.8) * 2 * (k - i) / (k * (k + 1.0))),
            )  # most of the bend is low in the neck, and it cancels most of the trunk's pitch
        sk.turn(m["head"], rot("z", g("look") * 0.3) @ rot("y", g("nod") - g("neck") * 0.75))
        if m.get("tail"):
            G = sk.G[sk.id[hip]]
            sk.turn(
                m["tail"][0], rot("y", 0.85 * math.atan2(G[2, 0], G[0, 0]) / D2R)
            )  # the tail hangs: it does not swing under the belly when the pelvis tucks
            for i, q in enumerate(m["tail"][:6]):
                sk.turn(q, rot("z", g("tailyaw") / 6) @ rot("y", g("tail") / 3 if i < 3 else 0.0))
        for sd, e in zip((1, -1), m.get("ears", [])):
            sk.turn(e[0], rot("y", -g("ear")) @ rot("z", sd * g("ear") * 0.4))
        sk.move(s.c0 + np.array([g("x"), g("y"), g("z")]) - np.mean([sk.at(q) for q in s.prox], 0), hip)

    def ease_down(s):
        """How far the trunk comes down when standing, as a fraction of hip height, so that no leg is locked straight: a straight leg can only snap out of its pose."""
        if s.drop is None:
            s.gentle = s.planted = True
            s.track = "standing"
            for s.drop in np.arange(0.0, 0.031, 0.002):
                s.over = 0.0
                s.body({"z": -s.drop * s.H})
                for L in s.legs.values():
                    s.solve(
                        L,
                        s.foot(L, L.home, 0, 0, 0),
                        clamp(L.rest[1] - L.rest[2], -s.sp.get("carpus_past_straight", 0.0), 6.0)
                        if L.kind == "fore" and not L.flat
                        else 0.0,
                    )
                if s.over < 0.0005:
                    break
            s.gentle = s.planted = False
            s.track = None
            s.over = 0.0
        return s.drop

    # ---- one leg
    def foot(s, L, pivot, pitch, sink, yaw):
        """Where the end joint is when the toe edge of the foot stands at pivot. pitch + = heel up."""
        R = rot("z", yaw) @ rot("y", pitch)
        return pivot + R @ (L.T + rot("y", sink) @ (L.E - L.T)) if L.pastern else pivot + R @ L.E

    def rest_height(s, L, pitch):
        """How high the end joint is when the foot, tipped by pitch, lies on the ground."""
        return s.g - (L.cloud @ rot("y", pitch).T)[:, 2].min()

    def tail_up(s):
        """Curve the tail backward where it comes near the ground, bone by bone."""
        sk = s.sk
        t = s.m.get("tail") or []
        if not hasattr(s, "thick"):  # how far the hair stands off each tail bone
            s.thick = []
            for a, b in zip(t, t[1:] + [None]):
                p = sk.h[sk.id[a]]
                e = sk.h[sk.id[b]] if b else sk.tail[sk.id[a]]
                q = s.pts[s.w[:, sk.id[a]] > 0.4] - p
                d = (e - p) / max(np.linalg.norm(e - p), 1e-9)
                s.thick.append(
                    float(np.percentile(np.linalg.norm(q - np.outer(q @ d, d), axis=1), 95))
                    if len(q) > 5
                    else 0.02 * s.H
                )
        seg = lambda a, b: (
            (sk.at(b) if b else sk.at(a) + sk.G[sk.id[a]] @ (sk.tail[sk.id[a]] - sk.h[sk.id[a]])) - sk.at(a)
        )
        hang = [
            math.atan2(-v[0], -v[2]) / D2R for v in (seg(a, b) for a, b in zip(t, t[1:] + [None]))
        ]  # 0 = straight down, 90 = straight back
        for a, b, r, h in zip(t, t[1:] + [None], s.thick, hang):
            if b is None:
                break  # the last bone has no known length: it follows the one before
            v = seg(a, b)
            x = (sk.at(a)[2] - s.g - r - 0.01 * s.H) / max(math.hypot(v[0], v[2]), 1e-6)
            low = 90 * ease((1.6 - x) / 1.6) if x > 0 else 90 + min(20.0, -20 * x)
            h = (
                (h + 120) % 360 - 120
            )  # a tail that hangs a little forward counts as below zero, not as nearly full circle
            more = (
                low - h + math.hypot(low - h, 20)
            ) / 2  # low - h where that is above zero, without a corner at zero
            to = h + more * ease((1.6 - x) / 0.4)  # sets in softly, or the tail would jump
            sk.turn(a, rot("y", to - math.atan2(-v[0], -v[2]) / D2R))

    def tail_line(s):
        """[(bone, next bone or None, length)] from the root of the tail to its tip."""
        t = s.m.get("tail") or []
        return [
            (
                a,
                b,
                float(
                    np.linalg.norm((s.sk.h[s.sk.id[b]] if b else s.sk.tail[s.sk.id[a]]) - s.sk.h[s.sk.id[a]])
                ),
            )
            for a, b in zip(t, t[1:] + [None])
        ]

    def tail_round(s, side):
        """Where each tail bone points when the tail lies around the sitting or lying animal, on its left (side 1) or
        right (-1): as (turn away from straight back, slope) in degrees. Bone by bone it goes down to the ground and turns
        forward as far as the body leaves room."""
        sk = s.sk
        line = s.tail_line()
        s.tail_up()  # measures how thick the hair is
        own = sk.desc[sk.id[line[0][0]]]
        rest = s.w[:, own].sum(1) < 0.1
        q = sk.skin(s.pts[rest], s.w[rest])
        q = q[q[:, 2] < s.g + 0.35 * s.H]
        q = q[:: max(1, len(q) // 4000)]
        p, before, out = sk.at(line[0][0]).copy(), 0.0, []
        for (_, _, size), r in zip(line, s.thick):
            slope = math.degrees(math.asin(clamp((s.g + r - p[2]) / max(size, 1e-9), -0.6, 0.5)))
            best = before
            for turn in np.arange(before, min(before + 60, 190), 3.0):
                d = s.tail_way(side, turn, slope)
                near = (
                    min(np.linalg.norm(q - (p + d * size * u), axis=1).min() for u in (0.5, 1.0))
                    if len(q)
                    else 1
                )
                if near < r and len(out) > 0:
                    break
                best = turn
            p = p + s.tail_way(side, best, slope) * size
            out.append((best, slope))
            before = best
        hair = [np.nonzero(s.w[:, sk.id[a]] > 0.4)[0] for a, _, _ in line]
        for _ in range(4):  # a tail that was modelled in a curve can still dip into the ground
            st = sk.copy_state()
            s.tail_wrap(out, side, 1.0)
            for i, ix in enumerate(hair):
                deep = s.g - sk.skin(s.pts[ix], s.w[ix])[:, 2].min() if len(ix) else 0
                if deep > 0.002 * s.H:
                    out[i] = (out[i][0], out[i][1] + math.degrees(min(deep / max(line[i][2], 1e-9), 0.3)))
            sk.set_state(st)
        return out

    @staticmethod
    def tail_way(side, turn, slope):
        a, b = turn * D2R, slope * D2R
        return np.array([-math.cos(a) * math.cos(b), side * math.sin(a) * math.cos(b), math.sin(b)])

    def tail_wrap(s, goal, side, w):
        """Bring the tail w of the way from where it hangs to where tail_round() laid it."""
        sk = s.sk
        line = s.tail_line()

        def way(a, b):
            i = sk.id[a]
            v = (sk.at(b) if b else sk.at(a) + sk.G[i] @ (sk.tail[i] - sk.h[i])) - sk.at(a)
            return v / max(np.linalg.norm(v), 1e-9)

        hang = [way(a, b) for a, b, _ in line]
        for (a, b, size), r, (turn, slope), h in zip(line, s.thick, goal, hang):
            out = math.asin(clamp(side * h[1], -1, 1)) / D2R
            up = math.atan2(h[2], -h[0]) / D2R
            low = math.asin(clamp((s.g + r - sk.at(a)[2]) / max(size, 1e-9), -0.9, 0.9)) / D2R
            x = up + (slope - up) * w
            over = (
                low - x + math.hypot(x - low, 5)
            ) / 2  # up to "low" where x is under it, without a corner there
            x += over * ease(4 * w)  # until then tail_up() has kept it off the ground
            v, to = way(a, b), s.tail_way(side, out + (turn - out) * w, x)
            k = np.cross(v, to)
            n = np.linalg.norm(k)
            if n > 1e-7:
                k = k / n
                e = math.atan2(n, v @ to)
                K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
                sk.turn(a, np.eye(3) + math.sin(e) * K + (1 - math.cos(e)) * K @ K)

    def set_foot(s, L, pitch, sink, yaw):
        R = rot("z", yaw)
        sk = s.sk
        if L.pastern:
            sk.face(L.end, R @ rot("y", pitch + sink))
            sk.face(L.toe, R @ rot("y", pitch))
        else:
            sk.face(L.end, R @ rot("y", pitch))

    def solve(s, L, E, fold, scap=0.0, yaw=0.0):
        """Bring the end joint to E. fold = how far the carpus is closed (fore), or added hock bend (hind). Joints can only close the way the animal's do."""
        sk = s.sk
        a, b, c = L.up
        if L.kind == "fore":
            if L.scap:
                sk.turn(L.scap, rot("y", -scap))
            else:
                r = s.scap_len
                sk.P[sk.desc[sk.id[a]]] += sk.G[sk.id[s.m["chest"]]] @ np.array(
                    [r * math.sin(scap * D2R), 0, r * (1 - math.cos(scap * D2R))]
                )  # no shoulder blade bone: slide the shoulder as the blade would
        if yaw:
            sk.turn(a, rot("z", yaw))
        st = sk.copy_state()
        R = np.eye(3)
        ch = [a, b, c] + ([] if L.flat else [L.end])
        best, longer = None, 1.0
        # solve in side view, then swing the whole leg the shortest way sideways, until the foot is there. A leg that
        # also slants sideways is a little shorter in side view than its bones say: "longer" makes up for that
        for _ in range(8):
            sk.set_state(st)
            S = sk.at(a).copy()
            v = R.T @ (E - S) * longer
            leans = (
                s._fore(L, v[0], -v[2], fold)
                if L.kind == "fore"
                else s._flat(L, v[0], -v[2])
                if L.flat
                else s._hind(L, v[0], -v[2], fold)
            )
            for p, q, d in zip(ch, ch[1:], leans):
                sk.aim(p, q, d)
            flat = sk.at(L.end) - S
            sk.turn(a, R)
            now = sk.at(L.end) - S
            want = E - S
            err = np.linalg.norm(now - want)
            if best is None or err < best[0]:
                best = (err, R, sk.copy_state(), leans)
            if err < 2e-4 * s.H:
                break
            R = shortest(now, want) @ R
            plan = [sum(l * f(q * D2R) for l, q in zip(L.len, leans)) for f in (math.sin, math.cos)]
            longer = clamp(math.hypot(*plan) / max(math.hypot(flat[0], flat[2]), 1e-9), 0.9, 1.1)
        if err > best[0]:
            sk.set_state(best[2])
        s.swung = best[1]
        return best[3]

    def _reach(s, need, have, easy=None):
        easy = have if easy is None or not s.gentle else easy
        if need > easy and s.track and (need - easy) / s.H > s.over:
            s.over = (need - easy) / s.H
            s.worst = s.track
        if s.soft and need > (m := have * (1 - 0.06 * s.soft)):
            return m + (have - m) * math.tanh(
                (need - m) / (have - m)
            )  # a foot in the air slows down before the leg is straight, it does not hit a stop
        return min(need, have)

    def _fore(s, L, dx, dz, fold):
        Lh, Lr, Lc = L.len
        d = math.hypot(dx, dz)
        line = math.atan2(dx, dz) / D2R
        fold = max(-s.sp.get("carpus_past_straight", 0.0), fold)
        D = lambda c: math.sqrt(Lr * Lr + Lc * Lc + 2 * Lr * Lc * math.cos(c * D2R))
        off = lambda c: math.atan2(Lc * math.sin(c * D2R), Lr + Lc * math.cos(c * D2R)) / D2R
        far = lambda c, el: (lambda q, t: math.sqrt(Lh * Lh + q * q - 2 * Lh * q * math.cos(t)))(
            D(c), clamp(el + off(c), 5, 178) * D2R
        )  # shoulder to fetlock when the elbow is open by el
        asked = far(fold, s.open["elbow"] - SPARE)

        def move(f, el, to):  # change the fold just enough for the leg to have length d
            a, b = f, to
            if (far(b, el) - d) * (far(a, el) - d) > 0:
                return b
            for _ in range(24):
                f = (a + b) / 2
                a, b = (f, b) if (far(f, el) - d) * (far(a, el) - d) > 0 else (a, f)
            return f

        if d < far(fold, s.shut["elbow"]):
            fold = move(fold, s.shut["elbow"], 165.0)
        elif s.planted and d > far(fold, s.open["elbow"]) and fold > 1:
            fold = move(fold, s.open["elbow"], 1.0)
        s.folded = fold
        q = D(fold)
        d = max(s._reach(d, far(fold, s.open["elbow"]), asked), far(fold, s.shut["elbow"]))
        al = math.acos(clamp((Lh * Lh + d * d - q * q) / (2 * Lh * d), -1, 1)) / D2R
        ah = line - al
        x, z = (
            d * math.sin(line * D2R) - Lh * math.sin(ah * D2R),
            d * math.cos(line * D2R) - Lh * math.cos(ah * D2R),
        )
        ar = (
            math.atan2(x, z) / D2R
            + math.atan2(Lc * math.sin(fold * D2R), Lr + Lc * math.cos(fold * D2R)) / D2R
        )
        return ah, ar, ar - fold

    def _hind(s, L, dx, dz, extra):
        """Stifle and hock open and close together, as their tendons make them, so one number solves the leg."""
        d = math.hypot(dx, dz)
        line = math.atan2(dx, dz) / D2R
        k0, h0 = L.rest[0] - L.rest[1], L.rest[2] - L.rest[1]
        g = s.sp.get("hock_coupling", 0.85)

        def vec(k):
            a = (0.0, -k, -k + max(180.0 - s.open["hock"], h0 + (k - k0) * g + extra))
            return (
                sum(l * math.sin(q * D2R) for l, q in zip(L.len, a)),
                sum(l * math.cos(q * D2R) for l, q in zip(L.len, a)),
                a,
            )

        lo, hi = 180.0 - s.open["stifle"], 180.0 - s.shut["stifle"]
        d = s._reach(d, math.hypot(*vec(lo)[:2]), math.hypot(*vec(lo + SPARE)[:2]))
        for _ in range(36):
            k = (lo + hi) / 2
            x, z, a = vec(k)
            if math.hypot(x, z) > d:
                lo = k
            else:
                hi = k
        o = line - math.atan2(x, z) / D2R
        return [q + o for q in a]

    def _flat(s, L, dx, dz):
        """Sole on the ground up to the heel (bears): thigh and shin only."""
        a, b = L.len
        d = s._reach(math.hypot(dx, dz), (a + b) * 0.995)
        line = math.atan2(dx, dz) / D2R
        al = math.acos(clamp((a * a + d * d - b * b) / (2 * a * d), -1, 1)) / D2R
        p = line + al
        return p, math.atan2(
            d * math.sin(line * D2R) - a * math.sin(p * D2R), d * math.cos(line * D2R) - a * math.cos(p * D2R)
        ) / D2R


class Clip:
    """One movement: footfalls on a time line. Subclasses change the clock, the path and the trunk."""

    def __init__(s, an, gait, name, amount=1.0):
        s.an, s.gait, s.name, s.amount = an, gait, name, amount
        s.T = gait["seconds"]
        s.fit = 1.0
        s.crouch = s.dip = 0.0
        s.cache = {}
        s.cyclic = True
        s.length = 1.0
        s.set_fit(1.0)

    def set_fit(s, f):
        s.fit = f
        s.stride = s.gait["reach"] * f * s.an.H / s.gait["duty"]["hind"]
        s.cache = {}
        s.turning = s.gait.get("turn", 0.0)

    watch_air = False  # let the trunk also come down for a hind foot that is about to land out of reach

    # time is counted in cycles
    begin = 0.0

    def clock(s, t):
        return t  # time -> phase, for the trunk curves

    def when(s, ph, L):
        return ph  # phase -> time, for one leg's footfalls

    def path(s, t):  # position and heading at time t
        a = s.turning * t
        if not s.turning:
            return np.array([s.stride * t, 0.0, 0.0]), 0.0
        r = s.stride / (s.turning * D2R)
        return np.array([r * math.sin(a * D2R), r * (1 - math.cos(a * D2R)), 0.0]), a

    def gain(s, t):
        return 1.0  # how much of the trunk motion is on

    def load(s, t):
        return s.gain(t)  # how much the legs give under the weight

    def swing(s, L, A, B, t):
        return (t - A[1]) / (B[0] - A[1]), B[0] - A[
            1
        ]  # how far through the step a foot is, and how long the step takes

    def ends(s):
        return -1e9, 1e9  # no foot leaves the ground outside these times

    def air(s, t):
        return 0.0  # extra height of the whole animal, for jumps

    def foot_air(s, t, L):
        return 0.0  # the same for a foot in the air

    def body(s, t):
        H, ph, k = s.an.H, s.clock(t), s.gain(t)
        b = {n: curve(v, ph) for n, v in s.gait["body"].items()}
        for n, v in s.gait.get("add", {}).items():
            b[n] = b.get(n, 0.0) + v
        for n in b:
            b[n] *= k * (H if n in ("z", "x", "y") else 1.0)
        b["z"] = (
            b.get("z", 0.0)
            + s.air(t)
            - (s.crouch * k + s.dip * 4 * k * (1 - k) + s.an.drop * (1 - s.load(t))) * H
        )
        return b

    def stances(s, L, t):
        """Every stance around time t: [start, end, place, heading]. Standing before the first and after the last step has no start or end."""
        ph0, d = s.gait["phase"][L.name], s.gait["duty"][L.kind]
        a, z = s.ends()
        n = math.floor(s.clock(t) - ph0)
        out = []
        for i in range(n - 3, n + 5):
            t0, t1 = s.when(ph0 + i, L), s.when(ph0 + i + d, L)
            at = s.when(ph0 + i + d / 2, L)
            if t1 <= a:
                continue
            if t0 <= a + 0.72 * (1 - d):
                t0, at = -1e9, a  # too late to take this step before the start: it is standing there already
            elif not out and a > -1e8:
                out.append(
                    [-1e9, max(t0 - (1 - d), a + 0.12), a]
                )  # it stands until its first step, and that step never begins before the clip does
            if t1 >= z:
                t1, at = 1e9, z
            out.append([t0, t1, at])
            if t1 > 1e8:
                break
        for st in out:
            at = st[2]
            p, h = s.path(at)
            st[3:] = [h]
            o = (s.gait.get("ahead", {}).get(L.kind, 0.0) * s.an.H + L.under) * s.gain(at)
            nar = 1 + (s.gait.get("narrow", 1.0) - 1) * s.gain(at)
            st[2] = (
                p
                + s.an.o
                + rot("z", h)
                @ (
                    L.home * np.array([1, nar, 1])
                    - s.an.o
                    + np.array([o, 0, s.gait.get("floor", 0.0) * s.an.H])
                )
            )
        return out

    def stand_part(s, L, st, t):
        """Foot on the ground at time t: end joint, foot pitch, pastern sink, yaw"""
        p, h = s.path(t)
        d = s.gait["duty"][L.kind]
        u = (
            (t - st[0]) / (st[1] - st[0])
            if st[0] > -1e8 and st[1] < 1e8
            else max(0.4, 1 + (t - st[1]) / d)
            if st[1] < 1e8
            else min(0.4, (t - st[0]) / d)
            if st[0] > -1e8
            else 0.4
        )
        u = clamp(u, 0, 1)
        a = s.ends()[0]
        u = 0.4 + (u - 0.4) * ease((t - a) / 0.12) if st[0] < -1e8 and a > -1e8 and u > 0.4 else u
        g = s.gait
        po = g["push"][L.kind]
        f0 = g.get("push_from", 0.62)
        q = clamp((u - f0) / (1 - f0), 0, 1)
        pitch = po * q * q * (1.6 - 0.6 * q)
        sink = g.get("sink", 0.0) * s.load(t) * math.sin(math.pi * clamp(u / 0.85, 0, 1)) ** 1.5
        yaw = st[3] - h
        pv = s.an.o + rot("z", -h) @ (st[2] - p - s.an.o)
        if L.kind == "hind":
            fold = 0.0
        else:  # the front knee stands as the model stands, gives backward a little under load, and breaks forward as the foot leaves. How much depends on the animal and the gait
            past = s.an.sp.get("carpus_past_straight", 0.0)
            base = clamp(L.rest[1] - L.rest[2], -past, 6.0) if not L.flat else 0.0
            low = -past * g.get("give", 0.3)
            k = s.load(t)
            fold = (
                base
                + (min(base, low) - base) * k * math.sin(math.pi * clamp(u / 0.85, 0, 1)) ** 2
                + g.get("break", 9.0) * clamp((u - 0.8) / 0.2, 0, 1) ** 2
            )
        return s.an.foot(L, pv, pitch, sink, yaw), pitch, sink, yaw, fold, u

    def swing_end(s, L, st, t, which):
        """Joint angles at the moment the foot leaves or lands, worked out once per step."""
        key = (L.name, which, round(t % 1 if s.cyclic else t, 5))
        if key not in s.cache:
            E, pitch, sink, yaw, fold, u = s.stand_part(L, st, t)
            an = s.an
            keep = an.sk.copy_state()
            an.body(s.body(t))
            an.planted = True
            an.track = "%s at %.2f" % (L.name, t) if s.gain(t) > 0.15 else None
            lean_ = an.solve(L, E, fold, s.scap(L, t), yaw)
            an.planted = False
            an.track = None
            s.cache[key] = (lean_, pitch, sink, an.folded if L.kind == "fore" else fold)
            an.sk.set_state(keep)
        return s.cache[key]

    def scap(s, L, t):
        """Shoulder blade: swings with the foot, forward when the foot is forward."""
        if L.kind != "fore":
            return 0.0
        A = s.gait.get("scapula", 0.0) * s.gain(t)
        sts = s.stances(L, t)
        smooth = lambda x: x * x * (3 - 2 * x)
        for i, st in enumerate(sts):
            if st[0] <= t <= st[1]:
                return (
                    A * (1 - 2 * smooth((t - st[0]) / (st[1] - st[0])))
                    if st[0] > -1e8 and st[1] < 1e8
                    else A * (1 - smooth(clamp((t - st[0]) / 0.3, 0, 1)))
                    if st[0] > -1e8
                    else -A * smooth(clamp((t - st[1]) / 0.3 + 1, 0, 1))
                    if st[1] < 1e8
                    else 0.0
                )
            if st[1] < t and i + 1 < len(sts) and t < sts[i + 1][0]:
                return A * (2 * smooth(s.swing(L, st, sts[i + 1], t)[0]) - 1)
        return 0.0

    def pose(s, t):
        """Put the whole skeleton in its pose for time t. Returns {leg: foot is on the ground}"""
        an = s.an
        an.shut = {**an.shut0, **s.gait.get("shut", {})}
        an.body(s.body(t))
        down = {}
        for L in an.legs.values():
            sts = s.stances(L, t)
            now = [x for x in sts if x[0] <= t <= x[1]]
            sc = s.scap(L, t)
            if now:
                E, pitch, sink, yaw, fold, u = s.stand_part(L, now[0], t)
                an.track = "%s at %.2f" % (L.name, t) if s.gain(t) > 0.15 else None
                an.planted = True
                an.solve(L, E, fold, sc, yaw)
                an.track = None
                an.planted = False
                an.set_foot(L, pitch, sink, yaw)
                down[L.name] = True
                continue
            i = max(k for k, x in enumerate(sts) if x[1] < t)
            A, B = sts[i], sts[i + 1]
            w, T = s.swing(L, A, B, t)
            e = 1e-3 * T
            la, pa, ka, fa = s.swing_end(L, A, A[1], "off")
            lb, pb, kb, fb = s.swing_end(L, B, B[0], "on")
            la2, pa2 = s.swing_end(L, A, A[1] - e, "off2")[:2]
            lb2, pb2 = s.swing_end(L, B, B[0] + e, "on2")[:2]
            E0, E1 = s.stand_part(L, A, A[1])[0], s.stand_part(L, B, B[0])[0]
            v0 = (E0 - s.stand_part(L, A, A[1] - e)[0]) / e * T
            v1 = (s.stand_part(L, B, B[0] + e)[0] - E1) / e * T
            h = s.path(t)[1]
            # blend in the travelling frame: it leaves and arrives with the speed the ground gives it
            u = 1 - w
            ta, tb = (min(0.7, s.past(t) * an.H / (0.148 * max(np.linalg.norm(v), 1e-9))) for v in (v0, v1))
            E = (
                E0 * (1 + 2 * w) * u * u
                + E1 * w * w * (3 - 2 * w)
                + v0 * w * max(0.0, 1 - w / ta) ** 2
                - v1 * u * max(0.0, 1 - u / tb) ** 2
            )  # ta, tb: overshoot the footprint by "past" hip heights at most, or the leg could not follow
            g = s.gait
            lift = g["lift"][L.kind] * an.H * s.lift_gain(L, t)
            pk = g.get("lift_at", {}).get(L.kind, 0.42)
            q = w ** (math.log(0.5) / math.log(pk))
            E[2] += lift * math.sin(math.pi * q) ** 1.5 + s.foot_air(
                t, L
            )  # in a jump the foot is drawn up after the body, not with it
            E[1] += L.sg * an.around[L.kind] * an.H * s.gain(t) * math.sin(math.pi * w) ** 2
            f = g["fold"][L.kind] * s.fold_gain(L, t)
            fold = (
                fa * u**3
                + fb * w**3
                + (
                    f * math.sin(math.pi * w ** (math.log(0.5) / math.log(g.get("fold_at", 0.45)))) ** 1.5
                    if L.kind == "fore"
                    else 0.0
                )
            )
            if L.kind == "hind":
                fold = f * math.sin(math.pi * w) ** 2
            yaw = (A[3] - h) * (1 - ease(w)) + (B[3] - h) * ease(w)
            an.soft = min(1.0, 5 * w, 5 * u)
            if s.watch_air and L.kind == "hind" and w > 0.7:
                an.track = "%s in the air at %.2f" % (L.name, t)
            ln = an.solve(L, E, fold, sc, yaw)
            an.track = None
            rest = L.rest[-1]
            # foot hangs from the leg: it keeps the angle it left with, curls in mid-swing, opens to land
            cur = -(ln[-1] - rest)
            da, db = pa + (la[-1] - rest), pb + (lb[-1] - rest)
            d = (
                da * (1 - ease(w * 1.6))
                + db * ease(w * 1.6 - 0.6)
                + g.get("curl", 25.0) * math.sin(math.pi * w) ** 2
            )
            d += (
                clamp((da - pa2 - la2[-1] + rest) / e * T, -400, 400) * w * max(0.0, 1 - w / 0.4) ** 2
                - clamp((pb2 + lb2[-1] - rest - db) / e * T, -400, 400) * u * max(0.0, 1 - u / 0.4) ** 2
            )
            pitch = cur + d  # the foot keeps turning at the speed it had on the ground
            pitch = clamp(pitch, -35, 170)
            sink = ka * (1 - w) ** 2 + kb * w * w
            an.set_foot(L, pitch, sink, yaw)
            low = float(s.sole(L).min())
            need = g.get("clear", 0.012) * an.H * min(1.0, 12 * w, 12 * u)
            if low < an.g + need and not g.get("floor"):
                E[2] += an.g + need - low
                an.body_again(s, t, L, E, fold, sc, yaw)
                an.set_foot(L, pitch, sink, yaw)
            an.soft = 0.0
            down[L.name] = False
        if s.name == "jump":
            an.tail_up()  # the crouch before the push brings the tail near the ground
        return down

    def sole(s, L):
        sk = s.an.sk
        i = sk.id[L.toe if not L.flat else L.end]
        return np.append(L.hoof, [L.pivot - sk.h[i], L.heel - sk.h[i]], 0) @ sk.G[i][2] + sk.P[i][2]

    def past(s, t):
        return 0.13

    def lift_gain(s, L, t):
        return 1.0

    def fold_gain(s, L, t):
        return 1.0


def _again(an, clip, t, L, E, fold, sc, yaw):
    """Solve one leg again from the trunk's current pose."""
    sk = an.sk
    top = sk.id[L.scap] if L.scap else sk.id[L.up[0]]
    p = sk.parent[top]
    d = sk.desc[top]
    R, P = sk.G[p], sk.P[p]
    sk.G[d] = R
    sk.P[d] = (sk.h[d] - sk.h[p]) @ R.T + P
    an.solve(L, E, fold, sc, yaw)


Animal.body_again = _again

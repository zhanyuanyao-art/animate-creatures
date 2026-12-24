"""Repair automatic skin weights: the belly belongs to the ribs, not to the legs; seams must not open; a leg must not pull its neighbour. At most 4 bones per vertex, as game engines want."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import numpy as np
from common import find_map, finish, load, mesh_points, mesh_weights, parse, parser, say, write_json
from skeleton import Skeleton

smooth = lambda x: (lambda t: t * t * (3 - 2 * t))(np.clip(x, 0, 1))


def measure(P, sk, m):
    """Trunk frame of the rest mesh: F forward, U up, X sideways from the middle, T trunk length, belly height under each vertex, elbow and stifle position."""
    j = lambda k, r: np.mean([sk.h[sk.id[m["legs"][k + "." + s][r]]] for s in "LR"], 0)
    el, st, hip = j("fore", "elbow"), j("hind", "stifle"), j("hind", "hip")
    F, U = P[:, 0], P[:, 2]
    X = P[:, 1] - (el[1] + hip[1]) / 2
    T = abs(el[0] - hip[0])
    ys = np.linspace(st[0] + 0.06 * T, el[0] - 0.14 * T, 15)
    line = np.array([U[(abs(F - y) < 0.03 * T) & (abs(X) < 0.05 * T)].min(initial=np.inf) for y in ys])
    ok = np.isfinite(line)
    belly = np.interp(F, ys[ok], line[ok]) if ok.any() else np.full(len(F), hip[2] * 0.5)
    return F, U, X, T, belly, el[0], st[0]


def spine_weights(sk, m, F, n):
    """Weights that hang everything on the spine, by position along the back."""
    ch = m["spine"]
    h = np.array([sk.h[sk.id[b]][0] for b in ch])
    end = sk.h[sk.id[m["neck"][0]]][0]
    back = sk.parent[sk.id[ch[0]]] == sk.id[ch[1]] if len(ch) > 1 else False
    mid = (h[1:] + h[:-1]) / 2
    c = (
        np.append(2 * h[0] - mid[0], mid) if back else np.append(mid, (h[-1] + end) / 2)
    )  # back: the spine grows from the chest toward the tail, so each bone lies behind its joint
    o = np.argsort(c)
    cs = c[o]
    pos = np.clip(np.interp(F, cs, np.arange(len(cs))), 0, len(cs) - 1)
    lo = np.floor(pos).astype(int)
    hi = np.minimum(lo + 1, len(cs) - 1)
    u = pos - lo
    r = np.arange(len(F))
    ix = np.array([sk.id[ch[k]] for k in o])
    W = np.zeros((len(F), n))
    np.add.at(W, (r, ix[lo]), 1 - u)
    np.add.at(W, (r, ix[hi]), u)
    return W


def belly_travel(sk, m, P, w, poses):
    """How far belly skin is dragged away from where the spine alone would carry it: 90th percentile over the clip, as a fraction of trunk length."""
    F, U, X, T, belly, fe, fs = measure(P, sk, m)
    low = np.nonzero(
        (F > fs + 0.13 * T) & (F < fe - 0.13 * T) & (U < belly + 0.10 * T) & (U > belly - 0.03 * T)
    )[0][::3]
    if len(low) < 10:
        return 0.0
    keep = sk.copy_state()
    Q = []
    ideal = spine_weights(sk, m, F[low], sk.n)
    for st in poses:
        sk.set_state(st)
        Q.append(
            np.einsum(
                "nji,nj->ni", np.tensordot(ideal, sk.G, 1), sk.skin(P[low], w[low]) - sk.skin(P[low], ideal)
            )
        )
    sk.set_state(keep)
    return float(np.percentile(np.linalg.norm(np.ptp(np.array(Q), 0), axis=1), 90) / T)


def fix(o, sk, m, soften=0.07):
    """soften: how wide the join between leg skin and belly skin gets, as a fraction of trunk length."""
    P = mesh_points(o) @ sk.C.T
    len(P)
    W = mesh_weights(o, sk.names).astype(float)
    F, U, X, T, belly, fe, fs = measure(P, sk, m)
    legs = [
        i for v in m["legs"].values() for i in sk.desc[sk.id[v["shoulder"] if "shoulder" in v else v["hip"]]]
    ]
    free = W.sum(1) < 1e-4
    if free.any():  # vertices nothing holds: take the nearest bone that something else uses
        used = np.nonzero(W.sum(0) > 0)[0]
        W[
            np.nonzero(free)[0],
            used[np.argmin(np.linalg.norm(P[free][:, None] - sk.h[used][None], axis=2), 1)],
        ] = 1
    # a leg keeps only the skin on its own side
    cross = 0
    for k, v in m["legs"].items():
        sg = 1 if k.endswith("L") else -1
        d = sk.desc[sk.id[list(v.values())[1]]]
        bad = (X * sg < -0.03 * T) & (W[:, d].sum(1) > 0.02)
        other = sk.desc[sk.id[list(m["legs"][k[:-1] + ("R" if sg > 0 else "L")].values())[1]]]
        if bad.any() and len(d) == len(other):
            W[np.ix_(bad, other)] += W[np.ix_(bad, d)]
            W[np.ix_(bad, d)] = 0
            cross += int(bad.sum())
    # belly and chest skin go to the spine
    near_f, near_h = smooth((F - (fe - 0.15 * T)) / (0.28 * T)), smooth(((fs + 0.11 * T) - F) / (0.28 * T))
    side = smooth((abs(X) - 0.025 * T) / (0.06 * T))
    g = P[:, 2].min()
    elbow = (
        np.mean([sk.h[sk.id[m["legs"][k][r]]][2] for k, r in (("fore.L", "elbow"), ("fore.R", "elbow"))]) - g
    )
    below = np.maximum(
        smooth((belly + 0.02 * T - U) / (0.16 * T)),
        smooth((g + 0.68 * elbow - U) / (0.14 * elbow)) * (U < belly - 0.04 * T),
    )
    allow = np.maximum(np.maximum(near_f, near_h) * side, below)
    lost = (W[:, legs] * (1 - allow[:, None])).sum(1)
    W[:, legs] *= allow[:, None]
    W += spine_weights(sk, m, F, W.shape[1]) * lost[:, None]
    # smooth the join, across seams too: vertices at the same place count as one
    q = np.round(P / (1e-5 * T)).astype(np.int64)
    _, inv = np.unique(q, axis=0, return_inverse=True)
    inv = inv.ravel()
    nn = inv.max() + 1
    cnt = np.bincount(inv, minlength=nn)[:, None]
    mean = lambda a: (lambda z: (np.add.at(z, inv, a), z / cnt)[1])(np.zeros((nn, a.shape[1])))
    used = np.nonzero(W.sum(0) > 0)[0]
    B = mean(W[:, used])
    L1 = mean(lost[:, None])[:, 0]
    Pm = mean(P)
    bel = mean(belly[:, None])[:, 0]
    E = np.empty(len(o.data.edges) * 2, int)
    o.data.edges.foreach_get("vertices", E)
    E = inv[E.reshape(-1, 2)]
    E = np.unique(np.sort(E[E[:, 0] != E[:, 1]], 1), axis=0)
    I = np.concatenate([E[:, 0], E[:, 1]])
    J = np.concatenate([E[:, 1], E[:, 0]])
    deg = np.maximum(np.bincount(I, minlength=nn), 1)
    s = np.argsort(I, kind="stable")
    I, J = I[s], J[s]
    start = np.concatenate([[0], np.cumsum(np.bincount(I, minlength=nn))[:-1]])
    has = np.bincount(I, minlength=nn) > 0

    def around(a):
        z = np.zeros_like(a)
        z[has] = np.add.reduceat(a[J], start[has], axis=0)
        return z / (deg[:, None] if a.ndim > 1 else deg)

    # one round of smoothing reaches one edge further, so a coarse mesh needs fewer rounds than a fine one
    edge = float(np.median(np.linalg.norm(Pm[E[:, 0]] - Pm[E[:, 1]], axis=1))) / T
    rounds = lambda want, most: int(np.clip(round(want), 2, most))
    mask = np.clip(L1 * 4, 0, 1)
    for _ in range(rounds(0.2 / edge, 40)):
        mask = np.maximum(mask, around(mask))
    mask *= 1 - smooth((bel - 0.12 * T - Pm[:, 2]) / (0.08 * T))
    for _ in range(rounds((soften / edge) ** 2, 120)):
        B += (around(B) - B) * (0.5 * mask)[:, None]
    W[:, used] = B[inv]
    keep = np.minimum(1, 0.3 + 4 * allow)[:, None]
    back = (W[:, legs] * (1 - keep)).sum(1)
    W[:, legs] *= keep
    W += (
        spine_weights(sk, m, F, W.shape[1]) * back[:, None]
    )  # smoothing lets a little leg weight creep back along the belly: send most of it home
    k = np.sort(W, 1)[:, -4][:, None]
    W[W < np.maximum(k, 0.004)] = 0
    W /= np.maximum(W.sum(1, keepdims=True), 1e-9)
    # write back
    for g in list(o.vertex_groups):
        if g.name in sk.id:
            o.vertex_groups.remove(g)
    for i in np.nonzero(W.any(0))[0]:
        g = o.vertex_groups.new(name=sk.names[i])
        v = np.nonzero(W[:, i])[0]
        val = np.round(W[v, i], 3)
        for x in np.unique(val):
            if x > 0:
                g.add(v[val == x].tolist(), float(x), "REPLACE")
    return int((lost > 0.01).sum()), int(free.sum()), cross


if __name__ == "__main__":
    p = parser("skin", __doc__)
    p.add_argument("-o", "--out", required=True, help="work folder")
    p.add_argument("--map")
    a = parse(p)
    m = find_map(a.file, a.map, a.out)
    arm, me = load(a.file)
    sk = Skeleton(arm, m["forward"], m["up"])
    os.makedirs(a.out, exist_ok=True)
    for o in me:
        moved, free, cross = fix(o, sk, m)
        say(
            "%s: %d belly and chest vertices moved from the legs to the spine, %d loose vertices bound, %d taken off the opposite leg"
            % (o.name, moved, free, cross)
        )
    write_json(os.path.join(a.out, "map.json"), m)
    out = os.path.join(a.out, "skinned.blend")
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(out))
    say("wrote " + out)
    finish()

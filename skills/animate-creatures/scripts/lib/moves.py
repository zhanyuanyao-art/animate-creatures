"""Which clips a species file asks for, and how each kind is built."""

import copy
from common import stop
from mathutils import Matrix
import math
import numpy as np
from gait import Clip, LEGS, clamp, curve, ease
from skeleton import D2R, rot


# resting pose: the clip that leads into it and the one that leads out again
RESTS = {"lie": ("lie_down", "get_up"), "sit": ("sit_down", "sit_up"), "loaf": ("loaf_down", "loaf_up")}


def ends(name):
    """Which clip a resting clip leaves and which it runs into."""
    for pose, (down, up) in RESTS.items():
        if name in (down, up):
            return ("idle", pose) if name == down else (pose, "idle")
    return ("idle", "idle") if name == "eat" else (None, None)


def names(sp):
    return [n for n in sp.get("gaits", {}) if not n.startswith("_")]


def gait(sp, name):
    """A clip's settings. "like" borrows everything from another clip and changes what is listed."""
    g = sp["gaits"].get(name)
    if g is None:
        stop('the species file has no clip "%s".' % name, "use one of: " + ", ".join(names(sp)))
    g = copy.deepcopy(g)
    if "like" in g:
        b = gait(sp, g["like"])
        b.pop("kind", None)
        g = {
            k: {**b[k], **g[k]}
            if isinstance(b.get(k), dict) and isinstance(g.get(k), dict)
            else g.get(k, b.get(k))
            for k in {**b, **g}
        }
    return g


class Start(Clip):
    """From standing into the first frame of a gait."""

    RAMP, TAIL = (
        1.4,
        0.7,
    )  # cycles spent speeding up, then at full speed so that the last frame is the loop's first

    def __init__(s, *a):
        super().__init__(*a)
        s.cyclic = False
        s.RAMP = s.gait.get("ramp", s.RAMP)
        s.length = s.RAMP + s.TAIL
        s.begin = -s.length

    def gain(s, t):
        return ease((t + s.length) / s.RAMP)

    def lift_gain(s, L, t):
        return 0.4 + 0.6 * s.gain(t)  # short first steps are low steps

    def ends(s):
        return -s.length, 1e9

    def path(s, t):
        u = clamp((t + s.length) / s.RAMP, 0, 1)
        d = (
            s.RAMP * u**4 * (2.5 - 3 * u + u * u) - s.RAMP / 2
        )  # distance covered when the speed follows ease()
        return np.array([s.stride * (t if t > -s.TAIL else d - s.TAIL), 0, 0]), 0.0


class Stop(Clip):
    """From the first frame of a gait to standing."""

    RAMP, HEAD, SETTLE = 1.0, 0.7, 0.45

    def __init__(s, *a):
        super().__init__(*a)
        s.cyclic = False
        s.length = s.HEAD + s.RAMP + s.SETTLE

    def gain(s, t):
        return 1 - ease((t - s.HEAD) / s.RAMP)

    def lift_gain(s, L, t):
        return 0.4 + 0.6 * s.gain(t)

    def ends(s):
        return -1e9, s.HEAD + s.RAMP

    def path(s, t):
        u = clamp((t - s.HEAD) / s.RAMP, 0, 1)
        return np.array(
            [s.stride * (t if t < s.HEAD else s.HEAD + s.RAMP * (u - u**4 * (2.5 - 3 * u + u * u))), 0, 0]
        ), 0.0


class Jump(Clip):
    """A gallop stride with a long flight between the hind feet leaving and the front feet landing. Starts and ends on the gallop's first frame."""

    def __init__(s, *a):
        super().__init__(*a)
        g = s.gait
        s.cyclic = False
        ph, d = g["phase"], g["duty"]
        s.off = max(ph["hind.L"], ph["hind.R"]) + d["hind"]
        s.on = min(ph["fore.L"], ph["fore.R"])
        s.d = g["flight"] + max(0.0, s.off - s.on)
        s.land = s.on + s.d
        s.length = 1 + s.d
        s.mid = (s.off + s.on) / 2

    def when(s, ph, L):
        return ph + s.d if ph > (0.2 if L.kind == "fore" else 0.7) else ph

    def clock(s, t):
        return t if t < s.mid else s.mid if t < s.mid + s.d else t - s.d

    def air(s, t):  # crouch, push off, fly, land, give: the speed never jumps
        D = s.land - s.off
        h = s.gait["height"] * s.an.H * 4
        u = (t - s.off) / D
        if 0 <= u <= 1:
            return h * u * (1 - u)
        p = s.gait.get("push_time", 0.22) / D
        x = 1 + u / p if u < 0 else 1 - (u - 1) / p
        return h * p * x * x * (x - 1) if x > 0 else 0.0

    def foot_air(
        s, t, L
    ):  # the hind feet leave the ground a moment later than the body rises, and catch up in flight
        if L.kind == "fore":
            return s.air(t)
        x = t - s.off
        return (
            s.air(s.off + x * x / (x + 0.06 * (1 - ease(2 * x / (s.land - s.off))) + 1e-9))
            if 0 < x < s.land - s.off
            else 0.0
        )

    def body(s, t):
        b = super().body(t)
        u = (t - s.off) / (s.land - s.off)
        p = s.gait["tilt"]
        D = s.land - s.off
        tilt = curve(
            [[max(-0.6, -s.off / D), 0], [0, -p], [0.5, 0], [1, p], [min(1.7, (s.length - s.off) / D), 0]],
            u,
            False,
        )
        b["pitch"] = b.get("pitch", 0.0) + tilt
        b["neck"] = b.get("neck", 0.0) - 0.8 * tilt
        return b

    def lift_gain(s, L, t):
        return 1 + (s.gait.get("tuck", 1.4) - 1) * ease(t / 0.35) * ease((s.length - t) / 0.35)

    def swing(
        s, L, A, B, t
    ):  # a step that takes longer because of the flight still begins and ends at gallop speed, so the clip fits the gallop on both sides
        T = 1 - s.gait["duty"][L.kind]
        a, b = max(A[1], 0.0), min(B[0], s.length)
        w0, w1 = (a - A[1]) / T, 1 - (B[0] - b) / T
        if t <= a:
            return (t - A[1]) / T, T
        if t >= b:
            return 1 - (B[0] - t) / T, T
        h = b - a
        u = (t - a) / h
        m = min(h / T, 3 * (w1 - w0))
        return w0 * (1 + 2 * u) * (1 - u) ** 2 + m * u * (1 - u) ** 2 + w1 * u * u * (
            3 - 2 * u
        ) + m * u * u * (u - 1), T


class Change(Clip):
    """From the first frame of one gait into the first frame of the next. Every footfall slides from its place in the old
    rhythm to its place in the new one while the animal changes speed, so the planted feet stay where they are.

    Time t is counted in cycles of the old gait. The shared phase runs faster as the new gait takes over."""

    most_dip = 0.1  # hip heights the trunk may sink half way
    watch_air = True
    EDGE = 0.5  # cycles at each end in the plain gait, so that the clip meets both loops
    USUAL = {
        "give": 0.3, "push_from": 0.62, "break": 9.0, "curl": 25.0, "narrow": 1.0, "clear": 0.012, "fold_at": 0.45,
    }  # fmt: skip

    def __init__(s, an, g, name, amount=1.0):
        s.a, s.b = g["from_clip"], g["to_clip"]
        super().__init__(an, {**s.a.gait, "add": {}}, name, amount)
        s.cyclic = False
        pa, pb = s.a.gait["phase"], s.b.gait["phase"]
        wrap = lambda x: (x + 0.5) % 1 - 0.5
        # start the new gait at the phase that moves the footfalls least
        most = lambda q: max(abs(wrap(pb[k] + q - pa[k])) for k in LEGS)
        s.late = min(np.linspace(-0.5, 0.5, 201), key=most)
        s.move = {k: wrap(pb[k] + s.late - pa[k]) for k in LEGS}
        need = 1.0 + 3.0 * most(s.late)
        s.cycles = math.ceil(need + 2 * s.EDGE - s.late) + s.late
        s.ramp = s.cycles - 2 * s.EDGE
        # time and distance as tables over the phase
        s.ph = np.linspace(-6, s.cycles + 6, 6000)
        w = np.array([s.share(p) for p in s.ph])
        r = s.b.T / s.a.T
        slow = 1 / ((1 - w) + w / r)  # time per phase
        # speed: a planted foot always has a leg's reach to travel, so distance per cycle = reach / time on the ground
        da, db = s.a.gait["duty"]["hind"], s.b.gait["duty"]["hind"]
        far = ((1 - w) * s.a.stride * da + w * s.b.stride * db) / ((1 - w) * da + w * db)
        add = lambda f: np.concatenate([[0], np.cumsum((f[1:] + f[:-1]) / 2 * np.diff(s.ph))])
        s.t, s.d = add(slow), add(far)
        s.t -= np.interp(0, s.ph, s.t)
        s.d -= np.interp(0, s.ph, s.d)
        s.length = float(np.interp(s.cycles, s.ph, s.t))
        s.stride = s.a.stride
        s.wide = 0.0  # how far out the hind feet step half way, in hip heights, to pass beside the front feet

    def share(s, phase):
        """How much of the new gait there is: 0 to 1."""
        return ease((phase - s.EDGE) / s.ramp)

    def set_fit(s, f):  # both gaits are already fitted to the legs
        s.fit, s.turning = 1.0, 0.0
        s.stride = s.a.stride
        s.cache = {}

    def clock(s, t):
        return float(np.interp(t, s.t, s.ph))

    def path(s, t):
        return np.array([float(np.interp(t, s.t, s.d)), 0.0, 0.0]), 0.0

    def mixed(s, t):
        """The settings of the old and the new gait, blended for time t."""
        w = s.share(s.clock(t))

        def mix(a, b, usual):
            if isinstance(a, dict) or isinstance(b, dict):
                a, b = a or {}, b or {}
                return {k: mix(a.get(k), b.get(k), s.an.shut0.get(k, 0.0)) for k in {**a, **b}}
            return (usual if a is None else a) * (1 - w) + (usual if b is None else b) * w

        skip = ("body", "add", "phase", "kind", "like", "turn")
        A, B = s.a.gait, s.b.gait
        g = {k: mix(A.get(k), B.get(k), s.USUAL.get(k, 0.0)) for k in {**A, **B} if k not in skip}
        return {**g, "body": {}, "phase": A["phase"]}

    def using(s, t, work, *a):
        keep, s.gait = s.gait, s.mixed(t)
        out = work(*a)
        s.gait = keep
        return out

    def body(s, t):
        p = s.clock(t)
        w = s.share(p)
        a, b = s.a.body(p), s.b.body(p - s.late)
        out = {k: a.get(k, 0.0) * (1 - w) + b.get(k, 0.0) * w for k in {**a, **b}}
        out["z"] -= s.dip * 4 * w * (1 - w) * s.an.H
        return out

    def stances(s, L, t):
        ph0, d0, d1 = s.a.gait["phase"][L.name], s.a.gait["duty"][L.kind], s.b.gait["duty"][L.kind]
        n = math.floor(s.clock(t) - ph0)
        out = []
        for i in range(n - 3, n + 5):

            def when(extra):  # the phase at which this step's moment comes, while the rhythm shifts under it
                lo, hi = ph0 + i - 1.0, ph0 + i + 2.0
                for _ in range(30):
                    x = (lo + hi) / 2
                    w = s.share(x)
                    y = x - ph0 - i - s.move[L.name] * w - extra * (d0 + (d1 - d0) * w)
                    lo, hi = (x, hi) if y < 0 else (lo, x)
                return float(np.interp((lo + hi) / 2, s.ph, s.t))

            t0, at, t1 = when(0.0), when(0.5), when(1.0)
            p, g = s.path(at)[0], s.mixed(at)
            home = L.home * np.array([1, g.get("narrow", 1.0), 1])
            home[0] += g.get("ahead", {}).get(L.kind, 0.0) * s.an.H + L.under
            if L.kind == "hind" and s.wide:
                x = np.clip(s.clock(at) / s.cycles, 0, 1)
                home[1] += L.sg * s.wide * s.an.H * min(1.0, 1.6 * math.sin(math.pi * x) ** 2)
            out.append([t0, t1, p + home, 0.0])
        return out

    def past(s, t):
        """Half way the trunk may be high just as a foot comes down: reach less far ahead then, or the leg snaps straight."""
        w = s.share(s.clock(t))
        return 0.13 - 0.36 * w * (1 - w)

    def stand_part(s, L, st, t):
        return s.using(t, super().stand_part, L, st, t)

    def scap(s, L, t):
        return s.using(t, super().scap, L, t)

    def pose(s, t):
        return s.using(t, super().pose, t)


class Still(Clip):
    """All four feet stay down."""

    def __init__(s, *a):
        super().__init__(*a)
        s.stride = 0.0

    def load(s, t):
        return 0.0

    def set_fit(s, f):
        s.fit = 1.0
        s.stride = 0.0
        s.turning = 0.0
        s.cache = {}

    def stances(s, L, t):
        return [[-1e9, 1e9, L.home, 0.0]]


class Rest(Still):
    """Lying down, lying, getting up. The hooves stay near the ground while shoulders and hips come down, each on its own timing."""

    FULL = {"fore": 1.0, "hind": 1.0}  # which end of the body is on the ground when the animal is at rest

    def __init__(s, an, g, name, amount=1.0):
        g = {
            **g,
            "phase": dict.fromkeys(LEGS, 0.0),
            "duty": {"hind": 1.0, "fore": 1.0},
            "push": {"hind": 0, "fore": 0},
            "reach": 0.0,
        }
        super().__init__(an, g, name, amount)
        s.cyclic = g.get("loop", False)
        sk = an.sk
        m = an.m
        q = an.pts[(an.pts[:, 2] > an.g + 0.3 * an.H) & (abs(an.pts[:, 1] - an.c0[1]) < 0.04 * an.H)]
        x = q[:, 0]
        f, h = an.legs["fore.L"].j[0][0], an.legs["hind.L"].j[0][0]
        under = lambda lo, hi: (
            np.percentile(q[(x > h + lo * (f - h)) & (x < h + hi * (f - h))][:, 2], 1) - an.g
        )
        s.low = under(0.55, 1.0)  # chest above the ground when standing
        s.rear = min(s.low, under(0.0, 0.55))  # belly and udder, where they hang lower than the chest
        s.few = np.random.RandomState(0).choice(
            np.nonzero(an.w.sum(1) > 0.5)[0], min(4000, len(an.pts)), replace=False
        )
        trunk = [sk.id[b] for b in m["spine"]]
        s.trunk_skin = np.nonzero(an.w[:, trunk].sum(1) > 0.6)[0]
        s.leg_skin = {}
        for L in an.legs.values():
            foot = an.w[:, sk.desc[sk.id[L.end]]].sum(1)
            s.leg_skin[L.name] = np.nonzero((an.w[:, sk.desc[sk.id[L.up[0]]]].sum(1) > 0.5) & (foot < 0.05))[
                0
            ]
        s.goal, s.lean, s.lift = {}, {}, {"fore": 0.0, "hind": 0.0}
        for _ in range(5):  # if a leg cannot fold flat enough under the trunk, the trunk lies a little higher
            under = s.settle(g)
            if max(under.values()) < 0.006 * an.H:
                break
            for k, v in under.items():
                s.lift[k] += v
        s.round = None
        if s.gait["body"].get("wrap") and m.get("tail"):
            s.pose(0.0 if s.down("hind", 0.0) > 0.5 else 1.0)
            s.round = an.tail_round(s.gait.get("wrap_side", 1))

    def settle(s, g):
        """The lying pose of each leg: the flattest fold the joints allow with no skin under the ground. Tries every combination of the three bone directions."""
        an, sk, H = s.an, s.an.sk, s.an.H
        an.body(s.settled())
        under = {"fore": 0.0, "hind": 0.0}
        grid = np.arange(0.0, 106.0, 3.0)
        for L in an.legs.values():
            if not s.FULL[L.kind]:
                continue  # this leg goes on standing
            a = g["lying"][L.kind]
            st = sk.copy_state()
            m = len(L.len)
            ch = (L.up + [L.end])[: m + 1]
            n = an.rest_height(L, a["foot"])  # m = 2 for a foot that stands flat on the heel
            if L.scap:
                sk.turn(L.scap, rot("y", -a.get("scapula", 0.0)))
            top = sk.at(ch[0])[2] - an.g
            deep = []
            for k, b in enumerate(
                L.up[:m]
            ):  # how far the skin of each bone hangs below its joint, for each direction
                q = an.pts[an.w[:, sk.id[b]] > 0.55] - sk.h[sk.id[b]]
                q = q[:: max(1, len(q) // 300)]
                deep.append(
                    np.array(
                        [
                            -(q @ rot("y", L.lean[k] - a["side"][k] * v).T)[:, 2].min() if len(q) > 5 else 0.0
                            for v in grid
                        ]
                    )
                )
            c = np.cos(grid * D2R)
            A, B, C = np.meshgrid(
                range(len(grid)), range(len(grid)), range(len(grid) if m > 2 else 1), indexing="ij"
            )
            z1 = top - L.len[0] * c[A]
            z2 = z1 - L.len[1] * c[B]
            z3 = z2 - L.len[2] * c[C] if m > 2 else z2
            gap = np.stack([z1 - deep[1][B]] + ([z2 - deep[2][C]] if m > 2 else []) + [z3 - (n - an.g)]) / H
            t = [a["side"][k] * grid[v] for k, v in enumerate((A, B, C)[:m])]
            ok = np.ones(A.shape, bool)
            for p, q, lim in zip(t, t[1:], a["shut"]):
                ok &= 180 - abs(p - q) >= lim
            cost = (np.maximum(0, -gap) ** 2).sum(0) * 1e4 + 1e6 * ~ok
            if "thigh" in a:  # sitting: the knee stands up beside the belly, only the foot lies flat
                cost += np.abs(gap[1:]).sum(0) + np.abs(grid[A] - a["thigh"]) / 60
            else:
                cost += np.abs(gap).sum(0)
            i = np.unravel_index(cost.argmin(), cost.shape)
            ln = [float(v[i]) for v in t]
            under[L.kind] = max(under[L.kind], float(-gap[(slice(None), *i)].min()) * H)
            s.lean[L.name] = ln
            for p, r, v in zip(ch, ch[1:], ln):
                sk.aim(p, r, v)
            # the table above moves each bone's skin stiffly; the bent skin around elbow and stifle can hang lower
            z = sk.skin(an.pts[s.leg_skin[L.name]], an.w[s.leg_skin[L.name]])[:, 2] - an.g
            if len(z):
                under[L.kind] = max(under[L.kind], float(-z.min()) - 0.012 * H)
            E = sk.at(L.end).copy()
            E[1] += L.sg * a.get("out", 0.0) * H
            sk.set_state(st)
            s.goal[L.kind, L.sg] = np.array([E[0], E[1], max(E[2], n)])
        # the belly may press into the ground a little, but nothing of the trunk may go through it
        z = sk.skin(an.pts[s.trunk_skin], an.w[s.trunk_skin])[:, 2] - an.g
        mid = (an.legs["fore.L"].j[0][0] + an.legs["hind.L"].j[0][0]) / 2
        front = an.pts[s.trunk_skin, 0] > mid
        for k, part in (("fore", front), ("hind", ~front)):
            if part.any():
                under[k] = max(under[k], float(-z[part].min()) - 0.012 * H)
        return under

    def settled(s):
        return s.trunk(s.FULL["fore"], s.FULL["hind"])

    def trunk(s, f, h):
        g = s.gait["lying"]
        a, b = (
            f * (s.low + g.get("press", 0.0) * s.an.H - s.lift["fore"]),
            h * (s.rear + g.get("hips", 0.0) * s.an.H - s.lift["hind"]),
        )
        d = abs(s.an.legs["fore.L"].j[0][0] - s.an.legs["hind.L"].j[0][0])
        return {"z": -(a + b) / 2, "pitch": math.atan2(a - b, d) / D2R}

    def down(s, k, t):
        return curve(s.gait["down"][k], t, False)

    def shuffle(s, L, t, w):
        """How far a foot is from its standing to its resting place, and how high it is lifted on the way."""
        return ease(w), 0.0

    def stand_on(s, L, t):
        an = s.an
        past = an.sp.get("carpus_past_straight", 0.0)
        fold = clamp(L.rest[1] - L.rest[2], -past, 6.0) if L.kind == "fore" and not L.flat else 0.0
        an.solve(L, an.foot(L, L.home, 0, 0, 0), fold)
        an.set_foot(L, 0, 0, 0)

    def body(s, t):
        b = s.trunk(s.down("fore", t), s.down("hind", t))
        for n, v in s.gait["body"].items():
            b[n] = b.get(n, 0.0) + curve(v, t, s.cyclic) * (s.an.H if n == "z" else 1.0)
        b["z"] -= s.an.drop * s.an.H * (1 - s.down("hind", t))
        b["neck"] = b.get("neck", 0.0) - 0.6 * b["pitch"]
        return b

    def pose(s, t):
        an = s.an
        an.shut = {
            **an.shut0,
            "elbow": s.gait["lying"]["fore"]["shut"][0] if s.FULL["fore"] else an.shut0["elbow"],
            "stifle": s.gait["lying"]["hind"]["shut"][0],
        }
        an.body(s.body(t))
        for L in an.legs.values():
            w = s.down(L.kind, t)
            if not s.FULL[L.kind]:
                s.stand_on(L, t)
                continue
            a = s.gait["lying"][L.kind]
            pt = a["foot"] * ease(w * 1.25)
            E0 = an.foot(L, L.home, min(pt, 60) if L.pastern or True else 0, 0, 0)
            E1 = s.goal[L.kind, L.sg]
            e, up = s.shuffle(L, t, w)
            E = E0 * (1 - e) + E1 * e + [0, 0, up]
            E[2] = max(E[2], an.rest_height(L, pt))
            b0 = (
                clamp(L.rest[1] - L.rest[2], -an.sp.get("carpus_past_straight", 0.0), 6)
                if L.kind == "fore"
                else 0.0
            )
            fold = b0 + (a["fold"] - b0) * w if L.kind == "fore" else a.get("hock", 0.0) * w
            ln = an.solve(L, E, fold, a.get("scapula", 0.0) * w, 0.0)
            k = ease((w - 0.7) / 0.3)
            if k > 0:  # near the ground the leg folds into its lying shape
                sk = an.sk
                sk.turn(L.up[0], an.swung.T)
                flat = sk.copy_state()
                q0 = Matrix(an.swung.tolist()).to_quaternion()
                q1 = Matrix(rot("x", L.sg * a.get("roll", 0.0)).tolist()).to_quaternion()

                def shape(k):
                    sk.set_state(flat)
                    for p, r, u, v in zip(L.up, L.up[1:] + [L.end], ln, s.lean[L.name]):
                        sk.aim(p, r, u + (v - u) * k)
                    sk.turn(L.up[0], np.array(q0.slerp(q1, k).to_matrix()))
                    return sk.at(L.end)[2] - an.rest_height(L, pt) + 0.004 * an.H

                if (
                    shape(k) < 0 and w < 1
                ):  # half way the foot would dig in: go only as far as the ground lets it
                    lo, hi = 0.0, k
                    if shape(0.0) < 0:
                        lo = max(np.linspace(0, k, 9), key=shape)
                        hi = lo
                    for _ in range(9):
                        x = (lo + hi) / 2
                        lo, hi = (x, hi) if shape(x) >= 0 else (lo, x)
                    shape(lo)
            an.set_foot(L, pt, 0, 0)
        an.tail_up()
        w = curve(s.gait["body"].get("wrap", 0.0), t, s.cyclic)
        if s.round and w > 0:
            an.tail_wrap(s.round, s.gait.get("wrap_side", 1), w)
        sk = an.sk
        ix = s.few
        z = float(sk.skin(an.pts[ix], an.w[ix])[:, 2].min()) - an.g - 0.006 * an.H
        if z > 0:
            sk.P[:, 2] -= (
                z  # something always carries the weight: between feet and belly the animal comes down until it touches
            )
        return {k: True for k in LEGS}


class Sit(Rest):
    """Sitting down, sitting, getting up again. The front feet stay where they are, the hind feet step forward one after
    the other, and the rump comes down behind them."""

    FULL = {"fore": 0.0, "hind": 1.0}

    def trunk(s, f, h):
        an, g = s.an, s.gait["lying"]
        fore, hind = an.legs["fore.L"].j[0], an.legs["hind.L"].j[0]
        long = math.hypot(fore[0] - hind[0], fore[2] - hind[2])
        # "seat" is where the hip joint would be; settle() lifts it until the rump rests on the ground
        a = h * g.get("chest", 0.0) * an.H
        b = h * (hind[2] - an.g - g["seat"] * an.H - s.lift["hind"])
        p = math.asin(clamp((a - b) / long, -0.95, 0.95))
        return {
            "z": -(a + b) / 2,
            "pitch": p / D2R,
            "x": long / 2 * (1 - math.cos(p))
            + h * g.get("x", 0.0) * an.H,  # the shoulders stay above the front feet
        }

    def settled(s):
        """The last pose of sitting down, with the back rounded as it will be."""
        b = s.trunk(0.0, 1.0)
        b["flex"] = s.gait["lying"].get("round", 0.0)
        return b

    def body(s, t):
        b = super().body(t)
        b["flex"] = b.get("flex", 0.0) + s.gait["lying"].get("round", 0.0) * s.down("hind", t)
        return b

    def shuffle(s, L, t, w):
        when = s.gait["step"]["L" if L.sg > 0 else "R"] if s.gait.get("step") else None
        if not when:
            return ease(w), 0.0
        x = clamp((t - when[0]) / (when[1] - when[0]), 0, 1)
        lift = 0.05 * s.an.H * math.sin(math.pi * x) ** 2
        return ease(x) if when[2] else 1 - ease(x), lift


class Eat(Still):
    """Head down to the food, a few bites or laps, head up. The neck does most of it, then the front of the body comes
    down a little, then the legs bend. A model with a short neck may not get down to the ground: "mouth" is how high the
    muzzle stays, in hip heights, and it goes into the clip data so that a game can put the trough there."""

    def __init__(s, *a):
        super().__init__(*a)
        s.cyclic = False
        an, sk, g = s.an, s.an.sk, s.gait
        most = lambda k, v: g.get("most", {}).get(k, v)
        head = sk.desc[sk.id[an.m["head"]]]
        ears = [i for e in an.m.get("ears", []) for i in sk.desc[sk.id[e[0]]]]
        few = lambda ix: ix[:: max(1, len(ix) // 400)]
        face = few(np.nonzero(an.w[:, [i for i in head if i not in ears]].sum(1) > 0.6)[0])
        x = an.pts[face, 0]
        muzzle = face[x > np.percentile(x, 80)]
        trunk = few(np.nonzero(an.w[:, [sk.id[b] for b in an.m["spine"]]].sum(1) > 0.6)[0])
        best = None
        for z in np.arange(0.0, most("crouch", 0.1) + 1e-6, 0.02):
            for pitch in np.arange(0.0, most("pitch", 8) + 1e-6, 2.0):
                for neck in np.arange(20.0, most("neck", 130) + 1e-6, 10.0):
                    for nod in np.arange(0.0, most("nod", 50) + 1e-6, 10.0):
                        s.far = {"z": float(z), "pitch": float(pitch), "neck": float(neck), "nod": float(nod)}
                        an.body(s.bowed(1.0))
                        q = sk.skin(an.pts[muzzle], an.w[muzzle])
                        low = (q[:, 2].min() - an.g) / an.H
                        front = sk.skin(an.pts[trunk], an.w[trunk])[:, 0].max()
                        behind = (front - q[:, 0].mean()) / an.H  # a head pressed into the chest
                        cost = 6 * abs(low - g.get("above", 0.02)) + 6 * max(
                            0.0, behind + most("clear", 0.05)
                        )
                        cost += 1.5 * z + pitch / 60 + neck / 300 + nod / 300
                        if best is None or cost < best[0]:
                            best = (cost, dict(s.far), low)
        s.far, s.mouth = best[1], max(0.0, best[2])

    def bowed(s, w):
        an = s.an
        d = abs(an.legs["fore.L"].j[0][0] - an.legs["hind.L"].j[0][0])
        p = s.far["pitch"] * w
        return {
            "pitch": p,
            "z": (-an.drop - s.far["z"] * w) * an.H - d / 2 * math.sin(p * D2R),  # the hips stay up
            "x": s.gait.get("back", 0.0) * -w * an.H,
            "neck": s.far["neck"] * w + 0.8 * p,
            "nod": s.far["nod"] * w,
        }

    def body(s, t):
        a, b = s.gait["bites"]
        w = ease(t / a) * ease((1 - t) / (1 - b))
        out = s.bowed(w)
        x = clamp((t - a) / (b - a), 0, 1)
        out["nod"] -= s.gait.get("bite", 5.0) * math.sin(math.pi * s.gait.get("times", 4) * x) ** 2
        for k, v in s.gait.get("body", {}).items():
            out[k] = out.get(k, 0.0) + curve(v, t, False)
        return out


KINDS = {
    "sit": Sit,
    "eat": Eat,
    "change": Change,
    "cycle": Clip,
    "start": Start,
    "stop": Stop,
    "jump": Jump,
    "still": Still,
    "rest": Rest,
}


def make(an, sp, name, made=None):
    """made: the clips built so far. A change of gait is worked out from the two gaits it joins."""
    an.ease_down()
    g = gait(sp, name)
    if g.get("kind") == "change":
        return Change(an, {"from_clip": made[g["from"]], "to_clip": made[g["to"]]}, name)
    return KINDS[g.get("kind", "cycle")](an, g, name)

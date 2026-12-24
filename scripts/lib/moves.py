"""Which clips a species file asks for, and how each kind is built."""
import copy
from common import stop
from mathutils import Matrix
from gait import *


def names(sp): return [n for n in sp.get('gaits', {}) if not n.startswith('_')]


def gait(sp, name):
    """A clip's settings. "like" borrows everything from another clip and changes what is listed."""
    g = sp['gaits'].get(name)
    if g is None: stop('the species file has no clip "%s".' % name, 'use one of: ' + ', '.join(names(sp)))
    g = copy.deepcopy(g)
    if 'like' in g: b = gait(sp, g['like']); b.pop('kind', None); g = {k: {**b[k], **g[k]} if isinstance(b.get(k), dict) and isinstance(g.get(k), dict) else g.get(k, b.get(k)) for k in {**b, **g}}
    return g


class Start(Clip):
    """From standing into the first frame of a gait."""
    RAMP, TAIL = 1.4, .7                                           # cycles spent speeding up, then at full speed so that the last frame is the loop's first
    def __init__(s, *a): super().__init__(*a); s.cyclic = False; s.RAMP = s.gait.get('ramp', s.RAMP); s.length = s.RAMP + s.TAIL; s.begin = -s.length
    def gain(s, t): return ease((t + s.length) / s.RAMP)
    def lift_gain(s, L, t): return .4 + .6 * s.gain(t)              # short first steps are low steps
    def ends(s): return -s.length, 1e9
    def path(s, t):
        u = clamp((t + s.length) / s.RAMP, 0, 1); d = s.RAMP * u ** 4 * (2.5 - 3 * u + u * u) - s.RAMP / 2       # distance covered when the speed follows ease()
        return np.array([s.stride * (t if t > -s.TAIL else d - s.TAIL), 0, 0]), 0.


class Stop(Clip):
    """From the first frame of a gait to standing."""
    RAMP, HEAD, SETTLE = 1.0, .7, .45
    def __init__(s, *a): super().__init__(*a); s.cyclic = False; s.length = s.HEAD + s.RAMP + s.SETTLE
    def gain(s, t): return 1 - ease((t - s.HEAD) / s.RAMP)
    def lift_gain(s, L, t): return .4 + .6 * s.gain(t)
    def ends(s): return -1e9, s.HEAD + s.RAMP
    def path(s, t):
        u = clamp((t - s.HEAD) / s.RAMP, 0, 1); return np.array([s.stride * (t if t < s.HEAD else s.HEAD + s.RAMP * (u - u ** 4 * (2.5 - 3 * u + u * u))), 0, 0]), 0.


class Jump(Clip):
    """A gallop stride with a long flight between the hind feet leaving and the front feet landing. Starts and ends on the gallop's first frame."""
    def __init__(s, *a):
        super().__init__(*a); g = s.gait; s.cyclic = False; ph, d = g['phase'], g['duty']; s.off = max(ph['hind.L'], ph['hind.R']) + d['hind']; s.on = min(ph['fore.L'], ph['fore.R']); s.d = g['flight'] + max(0., s.off - s.on); s.land = s.on + s.d; s.length = 1 + s.d; s.mid = (s.off + s.on) / 2
    def when(s, ph, L): return ph + s.d if ph > (.2 if L.kind == 'fore' else .7) else ph
    def clock(s, t): return t if t < s.mid else s.mid if t < s.mid + s.d else t - s.d
    def air(s, t):                                                 # crouch, push off, fly, land, give: the speed never jumps
        D = s.land - s.off; h = s.gait['height'] * s.an.H * 4; u = (t - s.off) / D
        if 0 <= u <= 1: return h * u * (1 - u)
        p = s.gait.get('push_time', .22) / D; x = 1 + u / p if u < 0 else 1 - (u - 1) / p; return h * p * x * x * (x - 1) if x > 0 else 0.
    def foot_air(s, t, L):                                         # the hind feet leave the ground a moment later than the body rises, and catch up in flight
        if L.kind == 'fore': return s.air(t)
        x = t - s.off; return s.air(s.off + x * x / (x + .06 * (1 - ease(2 * x / (s.land - s.off))) + 1e-9)) if 0 < x < s.land - s.off else 0.
    def body(s, t):
        b = super().body(t); u = (t - s.off) / (s.land - s.off); p = s.gait['tilt']; D = s.land - s.off; tilt = curve([[max(-.6, -s.off / D), 0], [0, -p], [.5, 0], [1, p], [min(1.7, (s.length - s.off) / D), 0]], u, False); b['pitch'] = b.get('pitch', 0.) + tilt; b['neck'] = b.get('neck', 0.) - .8 * tilt; return b
    def lift_gain(s, L, t): return 1 + (s.gait.get('tuck', 1.4) - 1) * ease(t / .35) * ease((s.length - t) / .35)
    def swing(s, L, A, B, t):                                      # a step that takes longer because of the flight still begins and ends at gallop speed, so the clip fits the gallop on both sides
        T = 1 - s.gait['duty'][L.kind]; a, b = max(A[1], 0.), min(B[0], s.length); w0, w1 = (a - A[1]) / T, 1 - (B[0] - b) / T
        if t <= a: return (t - A[1]) / T, T
        if t >= b: return 1 - (B[0] - t) / T, T
        h = b - a; u = (t - a) / h; m = min(h / T, 3 * (w1 - w0)); return w0 * (1 + 2 * u) * (1 - u) ** 2 + m * u * (1 - u) ** 2 + w1 * u * u * (3 - 2 * u) + m * u * u * (u - 1), T


class Still(Clip):
    """All four feet stay down."""
    def __init__(s, *a): super().__init__(*a); s.stride = 0.
    def load(s, t): return 0.
    def set_fit(s, f): s.fit = 1.; s.stride = 0.; s.turning = 0.; s.cache = {}
    def stances(s, L, t): return [[-1e9, 1e9, L.home, 0.]]


class Rest(Still):
    """Lying down, lying, getting up. The hooves stay near the ground while shoulders and hips come down, each on its own timing."""
    def __init__(s, an, g, name, amount=1.):
        g = {**g, 'phase': dict.fromkeys(LEGS, 0.), 'duty': {'hind': 1., 'fore': 1.}, 'push': {'hind': 0, 'fore': 0}, 'reach': 0.}; super().__init__(an, g, name, amount); s.cyclic = g.get('loop', False); sk = an.sk; m = an.m
        q = an.pts[(an.pts[:, 2] > an.g + .3 * an.H) & (abs(an.pts[:, 1] - an.c0[1]) < .04 * an.H)]; x = q[:, 0]; f, h = an.legs['fore.L'].j[0][0], an.legs['hind.L'].j[0][0]
        s.low = np.percentile(q[(x > f - .45 * (f - h)) & (x < f)][:, 2], 1) - an.g      # chest above the ground when standing
        s.few = np.random.RandomState(0).choice(np.nonzero(an.w.sum(1) > .5)[0], min(4000, len(an.pts)), replace=False)
        s.goal, s.lean, s.lift = {}, {}, {'fore': 0., 'hind': 0.}
        for _ in range(5):                                         # if a leg cannot fold flat enough under the trunk, the trunk lies a little higher
            under = s.settle(g)
            if max(under.values()) < .006 * an.H: break
            for k, v in under.items(): s.lift[k] += v
    def settle(s, g):
        """The lying pose of each leg: the flattest fold the joints allow with no skin under the ground. Tries every combination of the three bone directions."""
        an, sk, H = s.an, s.an.sk, s.an.H; an.body(s.trunk(1., 1.)); under = {'fore': 0., 'hind': 0.}; grid = np.arange(0., 106., 3.)
        for L in an.legs.values():
            a = g['lying'][L.kind]; st = sk.copy_state(); m = len(L.len); ch = (L.up + [L.end])[:m + 1]; n = an.rest_height(L, a['foot'])      # m = 2 for a foot that stands flat on the heel
            if L.scap: sk.turn(L.scap, rot('y', -a.get('scapula', 0.)))
            top = sk.at(ch[0])[2] - an.g; deep = []
            for k, b in enumerate(L.up[:m]):                       # how far the skin of each bone hangs below its joint, for each direction
                q = an.pts[an.w[:, sk.id[b]] > .55] - sk.h[sk.id[b]]; q = q[::max(1, len(q) // 300)]; deep.append(np.array([-(q @ rot('y', L.lean[k] - a['side'][k] * v).T)[:, 2].min() if len(q) > 5 else 0. for v in grid]))
            c = np.cos(grid * D2R); A, B, C = np.meshgrid(range(len(grid)), range(len(grid)), range(len(grid) if m > 2 else 1), indexing='ij'); z1 = top - L.len[0] * c[A]; z2 = z1 - L.len[1] * c[B]; z3 = z2 - L.len[2] * c[C] if m > 2 else z2
            gap = np.stack([z1 - deep[1][B]] + ([z2 - deep[2][C]] if m > 2 else []) + [z3 - (n - an.g)]) / H; t = [a['side'][k] * grid[v] for k, v in enumerate((A, B, C)[:m])]; ok = np.ones(A.shape, bool)
            for p, q, lim in zip(t, t[1:], a['shut']): ok &= 180 - abs(p - q) >= lim
            cost = (np.maximum(0, -gap) ** 2).sum(0) * 1e4 + np.abs(gap).sum(0) + 1e6 * ~ok; i = np.unravel_index(cost.argmin(), cost.shape); ln = [float(v[i]) for v in t]; under[L.kind] = max(under[L.kind], float(-gap[(slice(None), *i)].min()) * H); s.lean[L.name] = ln
            for p, r, v in zip(ch, ch[1:], ln): sk.aim(p, r, v)
            E = sk.at(L.end).copy(); E[1] += L.sg * a.get('out', 0.) * H; sk.set_state(st); s.goal[L.kind, L.sg] = np.array([E[0], E[1], max(E[2], n)])
        return under
    def trunk(s, f, h):
        g = s.gait['lying']; a, b = f * (s.low + g.get('press', 0.) * s.an.H - s.lift['fore']), h * (s.low + g.get('hips', 0.) * s.an.H - s.lift['hind']); d = abs(s.an.legs['fore.L'].j[0][0] - s.an.legs['hind.L'].j[0][0]); return {'z': -(a + b) / 2, 'pitch': math.atan2(a - b, d) / D2R}
    def down(s, k, t): return curve(s.gait['down'][k], t, False)
    def body(s, t):
        b = s.trunk(s.down('fore', t), s.down('hind', t))
        for n, v in s.gait['body'].items(): b[n] = b.get(n, 0.) + curve(v, t, s.cyclic) * (s.an.H if n == 'z' else 1.)
        b['z'] -= s.an.drop * s.an.H * (1 - s.down('hind', t)); b['neck'] = b.get('neck', 0.) - .6 * b['pitch']; return b
    def pose(s, t):
        an = s.an; an.shut = {**an.shut0, 'elbow': s.gait['lying']['fore']['shut'][0], 'stifle': s.gait['lying']['hind']['shut'][0]}; an.body(s.body(t))
        for L in an.legs.values():
            a = s.gait['lying'][L.kind]; w = s.down(L.kind, t); pt = a['foot'] * ease(w * 1.25); E0 = an.foot(L, L.home, min(pt, 60) if L.pastern or True else 0, 0, 0); E1 = s.goal[L.kind, L.sg]; e = ease(w); E = E0 * (1 - e) + E1 * e; E[2] = max(E[2], an.rest_height(L, pt))
            b0 = clamp(L.rest[1] - L.rest[2], -an.sp.get('carpus_past_straight', 0.), 6) if L.kind == 'fore' else 0.; fold = b0 + (a['fold'] - b0) * w if L.kind == 'fore' else a.get('hock', 0.) * w; ln = an.solve(L, E, fold, a.get('scapula', 0.) * w, 0.); k = ease((w - .7) / .3)
            if k > 0:                                              # near the ground the leg folds into its lying shape
                sk = an.sk; sk.turn(L.up[0], an.swung.T); flat = sk.copy_state(); q0 = Matrix(an.swung.tolist()).to_quaternion(); q1 = Matrix(rot('x', L.sg * a.get('roll', 0.)).tolist()).to_quaternion()
                def shape(k):
                    sk.set_state(flat)
                    for p, r, u, v in zip(L.up, L.up[1:] + [L.end], ln, s.lean[L.name]): sk.aim(p, r, u + (v - u) * k)
                    sk.turn(L.up[0], np.array(q0.slerp(q1, k).to_matrix())); return sk.at(L.end)[2] - an.rest_height(L, pt) + .004 * an.H
                if shape(k) < 0 and w < 1:                         # half way the foot would dig in: go only as far as the ground lets it
                    lo, hi = 0., k
                    if shape(0.) < 0: lo = max(np.linspace(0, k, 9), key=shape); hi = lo
                    for _ in range(9): x = (lo + hi) / 2; lo, hi = (x, hi) if shape(x) >= 0 else (lo, x)
                    shape(lo)
            an.set_foot(L, pt, 0, 0)
        an.tail_up(); sk = an.sk; ix = s.few; z = float(sk.skin(an.pts[ix], an.w[ix])[:, 2].min()) - an.g - .006 * an.H
        if z > 0: sk.P[:, 2] -= z                                  # something always carries the weight: between feet and belly the animal comes down until it touches
        return {k: True for k in LEGS}


KINDS = {'cycle': Clip, 'start': Start, 'stop': Stop, 'jump': Jump, 'still': Still, 'rest': Rest}


def make(an, sp, name): an.ease_down(); g = gait(sp, name); return KINDS[g.get('kind', 'cycle')](an, g, name)

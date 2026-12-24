"""Hoofed-animal motion built from joint data instead of borrowed clips. Import inside Blender:
    import sys; sys.path.insert(0, SKILL + '/scripts'); from ungulate import Rig
    rig = Rig(armature, map_json, mesh); rig.record('deer_walk', rig.walk())
Angles are side view: 0 = straight down, + = leaning forward. World units are the rig's own."""
import bpy, json, math
from mathutils import Matrix, Vector, Quaternion
D2R = math.pi / 180
clamp = lambda x, a, b: max(a, min(b, x))
def ease(x): x = clamp(x, 0, 1); return x * x * x * (x * (x * 6 - 15) + 10)
def keys(t, pts):                       # smooth interpolation through (t, value) keys
    for (a, x), (b, y) in zip(pts, pts[1:]):
        if t <= b: return x + (y - x) * ease((t - a) / max(b - a, 1e-6))
    return pts[-1][1]

class Rig:
    def __init__(s, arm, mp, mesh=None):
        s.arm, s.m, s.mesh = arm, mp if isinstance(mp, dict) else json.load(open(mp)), mesh
        s.pb, s.aw, s.ai = arm.pose.bones, arm.matrix_world.copy(), arm.matrix_world.inverted()
        s.f, s.u = Vector(s.m['forward']), Vector(s.m['up']); s.x = s.u.cross(s.f).normalized()   # s.x: turning + about it swings a leg BACK→down→... see turn()
        for b in s.pb: b.rotation_mode = 'QUATERNION'
        s.rest(); s.R = {}
        for kind in ('fore', 'hind'):
            for sd, ch in s.m[kind].items(): s.R[kind, sd] = [s.at(b).copy() for b in ch]
        s.short = 0.; s.hoof = .04          # hoof length past the coffin joint: lifts the leg as the toe pitches so it does not dig in
    # ---- low level
    def up(s): bpy.context.view_layer.update()
    def rest(s):
        s.arm.animation_data_create(); s.arm.animation_data.action = None
        for b in s.pb: b.matrix_basis.identity()
        s.up()
    def at(s, b): return s.aw @ s.pb[b].head
    def turn(s, bone, deg, axis=None, pivot=None):
        """axis None = side-view swing, + = forward (hoof or muzzle goes toward the nose side when the bone hangs down)."""
        ax = -s.x if axis is None else {'yaw': s.u, 'roll': s.f}.get(axis, axis); h = pivot or s.at(bone); b = s.pb[bone]
        T = Matrix.Translation(h) @ Matrix.Rotation(deg * D2R, 4, ax) @ Matrix.Translation(-h); b.matrix = s.ai @ T @ s.aw @ b.matrix; s.up()
    def shift(s, bone, v): b = s.pb[bone]; b.matrix = s.ai @ Matrix.Translation(v) @ s.aw @ b.matrix; s.up()
    def ang(s, a, b): d = s.at(b) - s.at(a); return math.atan2(d.dot(s.f), -d.dot(s.u)) / D2R
    def seg(s, a, b): d = s.at(b) - s.at(a); return math.hypot(d.dot(s.f), d.dot(s.u))
    def point(s, a, b, deg):            # rotate bone a (side view only) until a→b has this lean; never the long way round through a locked joint
        s.turn(a, (deg - s.ang(a, b) + 180) % 360 - 180)
    def to2(s, p): return p.dot(s.f), p.dot(s.u)
    # ---- leg solvers: the hoof goes where asked, joints can only fold the way the animal's do
    def fore(s, sd, fetlock, carpus, pastern, scap=0.):
        """carpus >= 0: degrees the cannon folds BACK from the forearm. It cannot be negative: the front knee does not open forward."""
        sc, sh, el, ca, fe, co = s.m['fore'][sd]; carpus = max(0., carpus)
        if scap: s.turn(sc, scap)
        Lh, Lr, Lc = s.seg(sh, el), s.seg(el, ca), s.seg(ca, fe); S = s.to2(s.at(sh)); dx, dy = fetlock[0] - S[0], S[1] - fetlock[1]; d = math.hypot(dx, dy); line = math.atan2(dx, dy) / D2R
        for _ in range(60):             # fold the carpus further only if the leg would otherwise jam
            c = carpus * D2R; D = math.sqrt(Lr * Lr + Lc * Lc + 2 * Lr * Lc * math.cos(c))
            if d > abs(D - Lh) * 1.02 + .0: break
            carpus += 2
        if d > (Lh + D) * .9995: s.short = max(s.short, d - Lh - D); d = (Lh + D) * .9995
        al = math.acos(clamp((Lh * Lh + d * d - D * D) / (2 * Lh * d), -1, 1)) / D2R; ah = line - al; ex, ey = Lh * math.sin(ah * D2R), Lh * math.cos(ah * D2R)
        eff = math.atan2(d * math.sin(line * D2R) - ex, d * math.cos(line * D2R) - ey) / D2R; ar = eff + math.atan2(Lc * math.sin(c), Lr + Lc * math.cos(c)) / D2R
        s.point(sh, el, ah); s.point(el, ca, ar); s.point(ca, fe, ar - carpus); s.point(fe, co, pastern)
    def hind(s, sd, fetlock, pastern):
        """Stifle and hock open and close together (their tendons couple them), so one number solves the leg."""
        hp, st, ho, fe, co = s.m['hind'][sd]; r = s.R['hind', sd]; L = [s.seg(a, b) for a, b in ((hp, st), (st, ho), (ho, fe))]
        A = [math.atan2((q - p).dot(s.f), -(q - p).dot(s.u)) / D2R for p, q in zip(r, r[1:])]; k0, h0 = A[0] - A[1], A[2] - A[1]
        H = s.to2(s.at(hp)); dx, dy = fetlock[0] - H[0], H[1] - fetlock[1]; d = math.hypot(dx, dy); line = math.atan2(dx, dy) / D2R
        def vec(k):
            a = [0, -k, -k + h0 + (k - k0) * .85]; return sum(l * math.sin(q * D2R) for l, q in zip(L, a)), sum(l * math.cos(q * D2R) for l, q in zip(L, a)), a
        lo, hi = 8., 150.
        if d > math.hypot(*vec(lo)[:2]): s.short = max(s.short, d - math.hypot(*vec(lo)[:2]))
        for _ in range(40):
            k = (lo + hi) / 2; vx, vy, a = vec(k)
            if math.hypot(vx, vy) > d: lo = k
            else: hi = k
        off = line - math.atan2(vx, vy) / D2R
        s.point(hp, st, a[0] + off); s.point(st, ho, a[1] + off); s.point(ho, fe, a[2] + off); s.point(fe, co, pastern)
    # ---- clips: each returns a list of poses
    def pose(s): return {b.name: b.matrix_basis.copy() for b in s.pb}
    def _legs(s, t, A, duty, lift, ground, order, x0, air=False):
        for (kind, sd), ph in order.items():
            r = s.R[kind, sd]; tip0 = s.to2(r[-1]); fe0 = s.to2(r[-2]); vx, vy = tip0[0] - fe0[0], tip0[1] - fe0[1]; p0 = math.atan2(vx, -vy) / D2R; Lp = math.hypot(vx, vy); q = (t - ph) % 1.
            if q < duty:
                w = q / duty; X, Z = A * (1 - 2 * w), 0.; rho = keys(w, [(0, 6), (.12, 0), (.72, 0), (1, -34)]); c = keys(w, [(0, 3), (.9, 3), (1, 12)])
            else:
                w = (q - duty) / (1 - duty); m = -2 * A * (1 - duty) / duty; h = (2 * w**3 - 3 * w * w + 1, w**3 - 2 * w * w + w, -2 * w**3 + 3 * w * w, w**3 - w * w); X = -A * h[0] + m * h[1] + A * h[2] + m * h[3]
                Z = lift[kind] * math.sin(math.pi * w ** .8) ** 1.3; rho = keys(w, [(0, -34), (.35, -72), (.86, 8), (1, 6)]); c = keys(w, [(0, 12), (.42, 50), (.9, 3), (1, 3)])
            if air: Z = air[0] + (Z / max(lift[kind], 1e-6) * lift[kind] if q >= duty else -air[1] * math.sin(math.pi * q / duty))
            g = p0 + rho; tx, tz = tip0[0] + x0[kind] + X, tip0[1] + Z + ground + s.hoof * math.sin(max(0., -rho) * D2R) * (rho > -90); F = (tx - Lp * math.sin(g * D2R), tz + Lp * math.cos(g * D2R))
            s.fore(sd, F, c, g, scap=X / A * 7) if kind == 'fore' else s.hind(sd, F, g)
    def walk(s, frames=30, stance=.52, duty=.64, drop=.028, lift=None):
        """Lateral sequence: left hind, left fore, right hind, right fore, a quarter cycle apart. Returns (poses, distance per cycle)."""
        b = s.m['body']; o = {('hind', 'L'): 0., ('fore', 'L'): .25, ('hind', 'R'): .5, ('fore', 'R'): .75}; out = []; s.short = 0.
        for i in range(frames + 1):
            t = i / frames; s.rest(); a = 2 * math.pi * t; s.shift(b['hips'], s.u * (-drop + .006 * math.cos(2 * a + .6)))
            s.turn(b['hips'], 1.8 * math.sin(a), 'yaw'); s.turn(b['mid'], -1.6 * math.sin(a), 'yaw'); s.turn(b['front'], -1.2 * math.sin(a), 'yaw'); s.turn(b['hips'], 1.2 * math.cos(a), 'roll'); s.turn(b['front'], -1.2 * math.cos(a), 'roll')
            n = s.m['neck']; s.turn(n[0], 1.6 * math.sin(2 * a)); s.turn(n[2], 1.2 * math.sin(2 * a - .5)); s.turn(n[-1], -2.4 * math.sin(2 * a - .3)); s.turn(b['tail'], 4 * math.sin(a), 'yaw')
            s._legs(t, stance / 2, duty, lift or {'fore': .045, 'hind': .05}, 0., o, {'fore': .02, 'hind': -.05}); out.append(s.pose())
        return out, stance / duty
    def swim(s, frames=22):
        """Paddling: same leg order, hooves circle under the body, joints shut on the way forward, long on the way back; head carried clear of the water."""
        b = s.m['body']; o = {('hind', 'L'): 0., ('fore', 'L'): .25, ('hind', 'R'): .5, ('fore', 'R'): .75}; out = []
        for i in range(frames + 1):
            t = i / frames; s.rest(); a = 2 * math.pi * t; s.shift(b['hips'], s.u * .008 * math.sin(2 * a)); s.turn(b['hips'], 5 + math.sin(2 * a)); s.turn(b['hips'], 1.5 * math.sin(a), 'yaw'); n = s.m['neck']; s.turn(n[0], 14); s.turn(n[2], 6); s.turn(n[-1], -14 + 1.5 * math.sin(2 * a + 1))
            s._legs(t, .21, .5, {'fore': .06, 'hind': .07}, 0., o, {'fore': .05, 'hind': -.02}, air=(.19, .05)); out.append(s.pose())
        return out
    def lie(s, breast, asleep=0., look=0., k=1.):
        """Bedded deer: breastbone on the ground, front knees shut with cannons folded back under the chest, hind hooves forward under the flank, weight on one haunch.
        breast = height of the ground under the breastbone, in rig units."""
        s.rest(); b, n = s.m['body'], s.m['neck']; s.turn(b['hips'], -9, 'roll'); s.turn(b['mid'], 6, 'roll'); s.turn(b['front'], 3, 'roll')
        for sd in ('L', 'R'):
            sg = 1 if sd == 'L' else -1; low = 3 if sd == 'L' else 0
            sc, sh, el, ca, fe, co = s.m['fore'][sd]; s.point(sh, el, -58); s.point(el, ca, 74 - low)
            H = s.at(ca).dot(s.u) - breast - .024; s.point(ca, fe, 74 - low - 90); s.point(ca, fe, -90 + clamp(math.degrees(math.asin(clamp(H / s.seg(ca, fe), -.9, .9))), -20, 20)); s.point(fe, co, -88); s.turn(ca, sg * 6, 'yaw')
            hp, st, ho, fe, co = s.m['hind'][sd]; s.turn(hp, sg * (12 if sd == 'L' else 5), 'roll'); s.point(hp, st, 66)
            H = s.at(st).dot(s.u) - breast - .045; s.point(st, ho, -90 + clamp(math.degrees(math.asin(clamp(H / s.seg(st, ho), -.9, .9))), 0, 40)); H = s.at(ho).dot(s.u) - breast - .028; s.point(ho, fe, 45); s.point(ho, fe, 90 - clamp(math.degrees(math.asin(clamp(H / s.seg(ho, fe), -.9, .9))), -20, 20)); s.point(fe, co, 86)
        S_ = [(b['front'], -4), (b['chest'], -8)] + list(zip(n, (-38, -24, -15, -3, 8, 34, 66)))
        for q, a in S_: s.turn(q, a * asleep * (k if a < 0 else 1))
        for q in n[1:5]: s.turn(q, 5 * asleep + look * .25, 'yaw')
        s.turn(b['tail'], 25)
    def record(s, name, poses):
        a = bpy.data.actions.new(name); a.use_fake_user = True; s.arm.animation_data.action = a; prev = {}
        for f, P in enumerate(poses):
            for b in s.pb:
                l, r, c = P[b.name].decompose()
                if b.name in prev and prev[b.name].dot(r) < 0: r.negate()
                prev[b.name] = r; b.location, b.rotation_quaternion, b.scale = l, r, c
                for q in ('location', 'rotation_quaternion', 'scale'): b.keyframe_insert(q, frame=f)
        return a

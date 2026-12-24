"""Belly and chest skin belongs to the ribcage and spine, not to the legs. Auto-rigs bind it to the thighs and upper arms, so the belly is dragged back and forth with every step.
Import inside Blender:  from trunk import fix_trunk, belly_motion
fix_trunk(mesh, armature, map)          rewrites weights between the legs, keeps a blend around each leg root
belly_motion(mesh, armature, map, act)  travel of the belly skin between the legs relative to the back, 90th percentile, as a fraction of trunk length. Under 0.03 is quiet; 0.08 and up is visibly dragged."""
import bpy, json, numpy as np
from mathutils import Vector
sm = lambda x: (lambda t: t * t * (3 - 2 * t))(np.clip(x, 0, 1))
def _setup(me, arm, m):
    m = m if isinstance(m, dict) else json.load(open(m)); f, u = np.array(m['forward'], float), np.array(m['up'], float); lat = np.cross(u, f); n = len(me.data.vertices); P = np.empty(n * 3); me.data.vertices.foreach_get('co', P); M = np.array(me.matrix_world); R = P.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
    j = lambda b: np.array(arm.matrix_world @ arm.data.bones[b].head_local); el = np.mean([j(c[2]) for c in m['fore'].values()], 0); st = np.mean([j(c[1]) for c in m['hind'].values()], 0); hip = np.mean([j(c[0]) for c in m['hind'].values()], 0)
    F, U, X = R @ f, R @ u, R @ lat; mid = (hip @ lat + el @ lat) / 2; X = X - mid; T = abs(el @ f - hip @ f)       # T = trunk length
    ys = np.linspace(st @ f, el @ f, 15); line = np.array([U[(abs(F - y) < .03 * T) & (abs(X) < .05 * T)].min(initial=np.inf) for y in ys]); ok = np.isfinite(line); belly = np.interp(F, ys[ok], line[ok])
    return m, f, u, F, U, X, T, belly, el @ f, st @ f, j, n
def fix_trunk(me, arm, m, soften=70):
    m, f, u, F, U, X, T, belly, fe, fs, j, n = _setup(me, arm, m); g = [v.name for v in me.vertex_groups]; ix = {x: i for i, x in enumerate(g)}; W = np.zeros((n, len(g)))
    for v in me.data.vertices:
        for e in v.groups: W[v.index, e.group] = e.weight
    kids = lambda b: [b] + [c.name for c in arm.data.bones[b].children_recursive]
    legs = [ix[b] for c in list(m['fore'].values()) + list(m['hind'].values()) for b in kids(c[1] if c in m['fore'].values() else c[0]) if b in ix]; bones = np.array([x in arm.data.bones for x in g])
    near_f = sm((F - (fe - .24 * T)) / (.34 * T)); near_h = sm(((fs + .20 * T) - F) / (.34 * T)); side = sm((abs(X) - .025 * T) / (.06 * T)); below = sm((belly + .02 * T - U) / (.16 * T))
    allow = np.maximum(np.maximum(near_f, near_h) * side, below); lost = (W[:, legs] * (1 - allow[:, None])).sum(1); W[:, legs] *= allow[:, None]
    ch = []; b = arm.data.bones[m['body']['chest']]                                            # spine chain, chest back to hips
    while b: ch.append(b.name); b = None if b.name == m['body']['hips'] else b.parent
    h = np.array([j(b) @ f for b in ch]); top = j(m['neck'][0]) @ f; c = np.concatenate([[(h[0] + top) / 2], (h[1:] + h[:-1]) / 2]); o = np.argsort(c); cs = c[o]; pos = np.clip(np.interp(F, cs, np.arange(len(cs))), 0, len(cs) - 1); lo = np.floor(pos).astype(int); hi = np.minimum(lo + 1, len(cs) - 1); w = pos - lo; r = np.arange(n); id_ = np.array([ix[ch[k]] for k in o])
    np.add.at(W, (r, id_[lo]), lost * (1 - w)); np.add.at(W, (r, id_[hi]), lost * w)
    E = np.empty(len(me.data.edges) * 2, int); me.data.edges.foreach_get('vertices', E); E = E.reshape(-1, 2); deg = np.maximum(np.bincount(E.ravel(), minlength=n), 1); mask = np.clip(lost * 4, 0, 1); W[:, ~bones] *= 1; B = W[:, bones]
    for _ in range(25):                                                                       # spread the blend zone past the cut so no crease is left at its edge
        a = np.zeros(n); np.add.at(a, E[:, 0], mask[E[:, 1]]); np.add.at(a, E[:, 1], mask[E[:, 0]]); mask = np.maximum(mask, a / deg)
    mask *= 1 - sm((belly - .12 * T - U) / (.08 * T))
    for _ in range(soften):
        A = np.zeros_like(B); np.add.at(A, E[:, 0], B[E[:, 1]]); np.add.at(A, E[:, 1], B[E[:, 0]]); B += (A / deg[:, None] - B) * (.5 * mask)[:, None]
    k = np.sort(B, 1)[:, -6][:, None]; B[B < np.maximum(k, .004)] = 0; B /= np.maximum(B.sum(1, keepdims=True), 1e-9); W[:, bones] = B; ch_ = np.nonzero(lost > 1e-4)[0].tolist() + np.nonzero((mask > 0) & (lost <= 1e-4))[0].tolist()
    for i in np.nonzero(bones)[0]:
        vg = me.vertex_groups[int(i)]; vg.remove(ch_)
        for v in ch_:
            if W[v, i] > 0: vg.add([v], float(W[v, i]), 'REPLACE')
    return len(ch_)
def belly_motion(me, arm, m, act, frames=11):
    m, f, u, F, U, X, T, belly, fe, fs, j, n = _setup(me, arm, m); s = bpy.context.scene; arm.animation_data.action = act; arm.animation_data.action_slot = act.slots[0]; P = np.empty(n * 3); me.data.vertices.foreach_get('co', P); M = np.array(me.matrix_world); R0 = P.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]; mid = (F > fs + .13 * T) & (F < fe - .13 * T); back = mid & (U > belly + .3 * T); low = mid & (U < belly + .10 * T) & (U > belly - .03 * T); Q_ = []
    for x in np.linspace(*act.frame_range, frames):
        s.frame_set(int(x)); ev = me.evaluated_get(bpy.context.evaluated_depsgraph_get()); t = ev.to_mesh(); Q = np.empty(n * 3); t.vertices.foreach_get('co', Q); Mx = np.array(ev.matrix_world); ev.to_mesh_clear(); Q = Q.reshape(-1, 3) @ Mx[:3, :3].T + Mx[:3, 3]
        A, B = R0[back], Q[back]; ca, cb = A.mean(0), B.mean(0); a, _, b = np.linalg.svd((A - ca).T @ (B - cb)); b[2] *= np.sign(np.linalg.det(a @ b)); Q_.append((Q[low] - cb) @ (a @ b).T + ca)
    return float(np.percentile(np.linalg.norm(np.ptp(np.array(Q_), 0), axis=1), 90) / T)

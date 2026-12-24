"""Fails any clip whose joints bend in a way the animal's cannot.
blender -b file.blend -P check_joints.py -- map.json limits.json [clip:gait ...]     (gait: stand walk trot gallop swim lie)"""
import bpy, sys, os, json, math, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from ungulate import Rig
A = sys.argv[sys.argv.index('--') + 1:]; mp, lim = json.load(open(A[0])), json.load(open(A[1])); sc = bpy.context.scene
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE'); hid = [(m, m.show_viewport) for o in bpy.data.objects if o.type == 'MESH' for m in o.modifiers]
for m, _ in hid: m.show_viewport = False
g = dict(x.split(':') for x in A[2:]) or {a.name: next((k for k in ('walk', 'trot', 'swim', 'gallop', 'lie') if k in a.name.lower()), 'gallop' if 'run' in a.name.lower() else 'lie' if 'wake' in a.name.lower() or 'sleep' in a.name.lower() else 'stand') for a in bpy.data.actions}
r = Rig(arm, mp); w = lambda x: (x + 180) % 360 - 180; bad = 0
for n, gait in sorted(g.items()):
    a = bpy.data.actions[n]; arm.animation_data.action = a; arm.animation_data.action_slot = a.slots[0]; V = {}; f0, f1 = a.frame_range
    for i in range(41):
        f = f0 + (f1 - f0) * i / 40; sc.frame_set(int(f), subframe=f % 1)
        for sd in ('L', 'R'):
            c, sh, el, ca, fe, _ = mp['fore'][sd]; hp, st, ho, hf, _ = mp['hind'][sd]; h, ra, cn, fm, tb, mt = r.ang(sh, el), r.ang(el, ca), r.ang(ca, fe), r.ang(hp, st), r.ang(st, ho), r.ang(ho, hf)
            for k, v in (('carpus', 180 + w(cn - ra)), ('elbow', 180 - w(ra - h)), ('hock', 180 - w(mt - tb)), ('stifle', 180 - w(fm - tb)), ('cannon_forward', cn), ('metatarsus_forward', mt)): V.setdefault(k, []).append(v)
    L = {**lim['any'], **lim.get(gait, {})}; miss = [f'{k} {min(v):.0f}..{max(v):.0f} allowed {L[k][0]}..{L[k][1]}' for k, v in V.items() if k in L and (min(v) < L[k][0] - 1 or max(v) > L[k][1] + 1)]; bad += bool(miss)
    print(('FAIL ' if miss else 'PASS ') + f'{n} [{gait}] ' + ('; '.join(miss) if miss else ' '.join(f'{k} {min(v):.0f}..{max(v):.0f}' for k, v in V.items())))
print('CHECK', 'all clips pass' if not bad else f'{bad} clip(s) fail')

"""Build the clips for one animal and save a .blend. Needs the map from "detect" and a species file."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
from gait import Animal, Clip
FPS = 60


def travels(an, poses):
    """Bones that shift, not only turn."""
    return {i for i in range(an.sk.n) if max(np.ptp([p[i][0] for p in poses], 0)) > 1e-5 * an.H or max(abs(poses[0][i][0][k]) for k in range(3)) > 1e-5 * an.H}


def record(an, name, poses, moves):
    """Keyframes on every bone for a list of poses."""
    arm = an.sk.arm; act = bpy.data.actions.new(name); act.use_fake_user = True; arm.animation_data.action = act; pb = [arm.pose.bones[n] for n in an.sk.names]; prev = {}      # a bone that shifts in one clip gets location keys in every clip, or the last clip's shift would stay behind
    for b in pb: b.rotation_mode = 'QUATERNION'; b.location = (0, 0, 0); b.scale = (1, 1, 1)
    for f, P in enumerate(poses):
        for i, b in enumerate(pb):
            l, q = P[i]
            if i in prev and prev[i].dot(q) < 0: q.negate()
            prev[i] = q; b.rotation_quaternion = q; b.keyframe_insert('rotation_quaternion', frame=f)
            if i in moves: b.location = l; b.keyframe_insert('location', frame=f)
    return act


def fit(an, clip, lead=None):
    """Make every leg reach its footfalls: first lower the trunk a little, then shorten the stride. A clip that runs into another one (walk_start into walk) keeps the stride and height of that one, or they would not join; it may only dip between the two."""
    first, fine, an.gentle = None, False, True; most = clip.gait.get('crouch', CROUCH)
    if lead: clip.set_fit(lead.fit); clip.crouch = lead.crouch
    for k in range(30):
        an.over = 0.; an.worst = None; clip.cache = {}; n = min(max(2, round(clip.T * clip.length * FPS)), 60 if fine else 20)
        for i in range(n): clip.pose(clip.begin + clip.length * (i + .5 * (k % 2)) / n)
        first = first or an.worst
        if an.over < .0015:
            if fine: break
            fine = True; continue                                  # a quick look says it fits: look closer once
        if lead:
            if clip.dip > .05: break
            clip.dip += max(.005, an.over * .6)
        elif clip.crouch < most - 1e-6: clip.crouch = min(most, clip.crouch + max(.004, an.over * .6))
        else: clip.set_fit(clip.fit * (1 - clamp_(an.over * 1.6, .015, .12)))
    an.gentle = False; clip.cache = {}; return first


def build(an, clip):
    n = max(2, round(clip.T * clip.length * FPS)); an.over = 0.; out = []
    for i in range(n + 1): clip.pose(clip.begin + clip.length * i / n); out.append(an.sk.basis())
    return out


CROUCH = .06                                                       # most the trunk may be lowered, in hip heights
clamp_ = lambda x, a, b: max(a, min(b, x))

if __name__ == '__main__':
    p = parser('animate', __doc__); p.add_argument('-o', '--out', required=True, help='work folder'); p.add_argument('--species', required=True); p.add_argument('--map'); p.add_argument('--clips', help='comma separated; default is every clip the species file has'); a = parse(p)
    sp = species(a.species); m = find_map(a.file, a.map, a.out); arm, me = load(a.file); os.makedirs(a.out, exist_ok=True)
    for x in list(bpy.data.actions): bpy.data.actions.remove(x)
    names = [b.name for b in arm.data.bones]; pts = np.concatenate([mesh_points(o) for o in me]); from skeleton import Skeleton; order = Skeleton(arm, m['forward'], m['up']).names; w = np.concatenate([mesh_weights(o, order) for o in me])
    an = Animal(arm, m, sp, pts, w); bpy.context.scene.render.fps = FPS; info = {}
    import moves
    todo = a.clips.split(',') if a.clips else moves.names(sp)
    made, limit = {}, {}
    for name in todo:
        g = sp['gaits'][name] if name in sp['gaits'] else moves.gait(sp, name); base = g['like'] if g.get('kind') in ('start', 'stop', 'jump') and 'like' in g else name
        if base not in made: made[base] = moves.make(an, sp, base); limit[base] = fit(an, made[base])
        if name != base: made[name] = moves.make(an, sp, name); limit[name] = fit(an, made[name], made[base])
    all_poses, over = {}, {}
    for name in todo: all_poses[name] = build(an, made[name]); over[name] = an.over
    shift = set().union(*(travels(an, q) for q in all_poses.values()))
    for name in todo:
        c = made[name]; poses = all_poses[name]; an.over = over[name]; record(an, name, poses, shift); n = len(poses) - 1; k = sp['gaits'][name].get('kind', 'cycle'); info[name] = {'gait': (sp['gaits'][name].get('like', name) if k == 'cycle' else k), 'loop': c.cyclic, 'seconds': round(n / FPS, 4), 'speed': round(c.stride / c.T, 4) if c.cyclic else None, 'turn_deg_per_s': round(c.turning / c.T, 3)}
        if not c.cyclic: info[name]['path'] = [[round(float(v), 4) for v in (*c.path(c.begin + c.length * i / n)[0][:2], c.path(c.begin + c.length * i / n)[1])] for i in range(n + 1)] if k != 'rest' else None      # how far forward, left and turned the game must have moved the animal at each frame
        say('%-12s %3d frames  %s  stride %.2f hip heights (%.0f%% of what was asked%s)%s' % (name, n, 'loops ' if c.cyclic else 'once  ', c.stride / an.H, 100 * c.fit, ', limited by %s' % limit[name] if c.fit < .95 and limit[name] else '', '' if an.over < .004 else '   LEGS TOO SHORT by %.3f hip heights' % an.over))
    for name, k in info.items():
        g = sp['gaits'][name]; kind = g.get('kind'); like = g.get('like'); k['from'], k['to'] = {'start': ('idle', like), 'stop': (like, 'idle'), 'jump': (like, like)}.get(kind, ('idle', 'lie') if name == 'lie_down' else ('lie', 'idle') if name == 'get_up' else (None, None))      # which clip a one-time clip leaves and which it runs into
    arm['creature_clips'] = json.dumps(info); arm['creature_map'] = json.dumps(m); arm['creature_species'] = a.species
    set_action(arm, bpy.data.actions[todo[0]]); out = os.path.join(a.out, 'animated.blend'); bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(out)); say('wrote ' + out); finish()

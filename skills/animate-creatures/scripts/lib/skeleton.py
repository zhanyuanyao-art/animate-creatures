"""A skeleton as plain arrays, in the animal's own axes: x = forward, y = to its left, z = up. Lengths in metres of the file.
Rotations are world rotations about a joint, so it does not matter which way a bone's own axes point."""

import math
import numpy as np
from mathutils import Matrix

D2R = math.pi / 180


def rot(axis, deg):
    """x = roll (left side up), y = pitch (positive lowers the nose, and swings a hanging leg backward), z = yaw (nose to the left)"""
    c, s = math.cos(deg * D2R), math.sin(deg * D2R)
    return {
        "x": np.array([[1, 0, 0], [0, c, -s], [0, s, c]]),
        "y": np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]),
        "z": np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]),
    }[axis]


def lean(d):
    """Side view angle of a bone: 0 = hangs straight down, + = its lower end is forward."""
    return math.atan2(d[0], -d[2]) / D2R


class Skeleton:
    def __init__(s, arm, forward, up):
        f, u = np.array(forward, float), np.array(up, float)
        s.C = np.array([f, np.cross(u, f), u])  # world -> animal axes
        s.arm, s.aw = arm, np.array(arm.matrix_world)
        bones = []

        def walk(b):
            bones.append(b)
            for c in b.children:
                walk(c)

        for b in arm.data.bones:
            if b.parent is None:
                walk(b)
        s.names = [b.name for b in bones]
        s.id = {n: i for i, n in enumerate(s.names)}
        s.n = len(bones)
        s.parent = np.array([s.id[b.parent.name] if b.parent else -1 for b in bones])
        W = np.array([s.aw @ np.array(b.matrix_local) for b in bones])
        s.restW = W
        s.h = W[:, :3, 3] @ s.C.T
        s.tail = np.array([(s.aw @ np.append(np.array(b.tail_local), 1))[:3] for b in bones]) @ s.C.T
        s.desc = [np.array([j for j in range(s.n) if s._under(j, i)]) for i in range(s.n)]
        s.local = [np.array(b.matrix_local) for b in bones]
        s.ai = np.linalg.inv(s.aw)
        s.reset()

    def _under(s, j, i):
        while j >= 0:
            if j == i:
                return True
            j = s.parent[j]
        return False

    def ix(s, b):
        return s.id[b] if isinstance(b, str) else b

    def reset(s):
        s.G = np.repeat(np.eye(3)[None], s.n, 0)
        s.P = s.h.copy()

    def copy_state(s):
        return s.G.copy(), s.P.copy()

    def set_state(s, st):
        s.G, s.P = st[0].copy(), st[1].copy()

    def at(s, b):
        return s.P[s.ix(b)]

    def turn(s, b, R):
        """Rotate bone b and everything below it about its joint."""
        i = s.ix(b)
        d = s.desc[i]
        p = s.P[i].copy()
        s.G[d] = R @ s.G[d]
        s.P[d] = (s.P[d] - p) @ R.T + p

    def face(s, b, R):
        """Turn bone b until its total rotation from rest is R."""
        i = s.ix(b)
        s.turn(i, R @ s.G[i].T)

    def move(s, v, b=0):
        """Shift the whole animal (b = a root bone)."""
        r = s.ix(b)
        while s.parent[r] >= 0:
            r = s.parent[r]
        s.P[s.desc[r]] += v

    def aim(s, a, b, deg):
        """Turn bone a in side view until the line from joint a to joint b has this lean. Takes the short way round."""
        s.turn(a, rot("y", -((deg - lean(s.at(b) - s.at(a)) + 180) % 360 - 180)))

    # ---- to and from Blender
    def read(s):
        """Take the pose Blender shows now."""
        for i, n in enumerate(s.names):
            m = s.aw @ np.array(s.arm.pose.bones[n].matrix)
            R = m[:3, :3] @ np.linalg.inv(s.restW[i][:3, :3])
            s.G[i] = s.C @ R @ s.C.T
            s.P[i] = s.C @ m[:3, 3]

    def basis(s):
        """Pose as (location, quaternion) per bone, ready for keyframes."""
        out, pose = [], []
        for i in range(s.n):
            m = np.eye(4)
            m[:3, :3] = s.C.T @ s.G[i] @ s.C @ s.restW[i][:3, :3]
            m[:3, 3] = s.C.T @ s.P[i]
            m = s.ai @ m
            pose.append(m)
            p = s.parent[i]
            b = (
                np.linalg.inv(s.local[i]) @ m
                if p < 0
                else np.linalg.inv(pose[p] @ np.linalg.inv(s.local[p]) @ s.local[i]) @ m
            )
            l, q, _ = Matrix(b.tolist()).decompose()
            out.append((l, q))
        return out

    def skin(s, pts, w):
        """Where the skin is in this pose. pts: rest points in animal axes, w: weights."""
        out = np.zeros_like(pts)
        tot = w.sum(1)
        for i in np.nonzero(w.any(0))[0]:
            k = w[:, i] > 0
            out[k] += w[k, i : i + 1] * ((pts[k] - s.h[i]) @ s.G[i].T + s.P[i])
        return out + pts * (1 - tot)[:, None]

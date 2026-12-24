"""Frames of one clip side by side: from the side on top, from behind below. Look at it. PASS alone does not mean it looks right."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import json
import numpy as np
from common import find_map, finish, load, mesh_points, parse, parser, say, set_action, stop


def strip(arm, me, C, act, n, S, views=("side", "back"), start=0.0, at=None):
    """[row image per view]. Frames are evenly spaced over the clip, or at the given moments (0 to 1)."""
    from picture import engine, world, camera, look, shoot
    from mathutils import Vector

    sc = bpy.context.scene
    engine(sc)
    world(sc, (0.82, 0.82, 0.8))
    cam = camera(sc)
    cam.data.type = "ORTHO"
    if "sheet_sun" not in bpy.data.objects:
        l = bpy.data.objects.new("sheet_sun", bpy.data.lights.new("sheet_sun", "SUN"))
        l.data.energy = 3
        l.rotation_euler = (0.7, 0.3, 0.4)
        sc.collection.objects.link(l)
    for o in bpy.data.objects:
        if o.type == "MESH" and o not in me:
            o.hide_render = True
    arm.hide_render = True
    P = np.concatenate([mesh_points(o) for o in me]) @ C.T
    lo, hi = P.min(0), P.max(0)
    H = hi[2] - lo[2]
    W = max((hi[0] - lo[0]) * 1.3, H * 1.5)
    w = lambda q: Vector((np.array(q, float) @ C).tolist())
    a, b = act.frame_range
    set_action(arm, act)
    rows = []
    mid = (lo + hi) / 2
    cyc = json.loads(arm.get("creature_clips", "{}")).get(act.name, {}).get("loop", True)
    for v in views:
        row = []
        cam.data.ortho_scale = W if v in ("side", "left") else W * 0.8
        aim = np.array([mid[0], mid[1], lo[2] + 0.35 * W])
        look(
            cam,
            w(aim),
            w(
                aim
                + np.array({"side": [0, -8, 0], "left": [0, 8, 0], "back": [-8, 0, 0], "front": [8, 0, 0]}[v])
                * H
            ),
        )
        for i in range(len(at) if at else n):
            f = a + (b - a) * at[i] if at else a + (b - a) * ((i / n + start) % 1 if cyc else i / (n - 1))
            sc.frame_set(int(f), subframe=f % 1)
            im = shoot(sc, S, int(S * 0.8) if v in ("side", "left") else S)
            row.append(im)
        rows.append(np.concatenate(row, 1))
    return rows


if __name__ == "__main__":
    p = parser("sheet", __doc__)
    p.add_argument("--clip", required=True)
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--frames", type=int, default=8)
    p.add_argument("--size", type=int, default=300)
    p.add_argument("--start", type=float, default=0.0, help="where in the loop to begin, 0 to 1")
    p.add_argument(
        "--at",
        help="exact moments instead, 0 to 1, comma separated: match them to the frames of a photo series",
    )
    p.add_argument("--views", default="side,back", help="side, left (the same, looking left), back, front")
    p.add_argument("--map")
    a = parse(p)
    if set(a.views.split(",")) - {"side", "left", "back", "front"}:
        stop('unknown view in "%s".' % a.views, "use side, left, back or front.")
    arm, me = load(a.file)
    from picture import save

    m = json.loads(arm["creature_map"]) if "creature_map" in arm else find_map(a.file, a.map)
    f, u = np.array(m["forward"], float), np.array(m["up"], float)
    C = np.array([f, np.cross(u, f), u])
    act = bpy.data.actions.get(a.clip)
    if act is None:
        stop('there is no clip "%s".' % a.clip, "use one of: " + ", ".join(x.name for x in bpy.data.actions))
    save(
        np.concatenate(
            strip(
                arm,
                me,
                C,
                act,
                a.frames,
                a.size,
                views=a.views.split(","),
                start=a.start,
                at=[float(x) for x in a.at.split(",")] if a.at else None,
            ),
            0,
        ),
        a.out,
    )
    say("picture: " + a.out)
    finish()

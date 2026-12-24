"""Correct leg length and body length of a model, rigged or not, so it passes "form". Bones move with the skin.

Use it for corrections up to about 25 percent. For more than that, generate the model again from a better reference picture."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import numpy as np
from common import finish, load, mesh_points, parse, parser, read_json, say, stop
from form import feet
from mathutils import Vector

if __name__ == "__main__":
    p = parser("reshape", __doc__)
    p.add_argument("--legs", type=float, default=1, help="1.1 = ten percent longer below the chest")
    p.add_argument(
        "--length",
        type=float,
        default=1,
        help="1.1 = ten percent longer from buttock to chest; head, neck and tail keep their size",
    )
    p.add_argument("--width", type=float, default=1, help="1.1 = ten percent wider")
    p.add_argument("--map", help="map.json, if the model is rigged")
    p.add_argument("-o", "--out", required=True, help=".glb to write")
    a = parse(p)
    if a.map:
        arm, me = load(a.file)
        m = read_json(a.map, "bone map")
        f, u = np.array(m["forward"], float), np.array(m["up"], float)
        C = np.array([f, np.cross(u, f), u])
    else:
        if not os.path.isfile(a.file):
            stop('there is no file "%s".' % a.file, "check the path.")
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=os.path.abspath(a.file))
        arm = None
        me = [o for o in bpy.data.objects if o.type == "MESH" and len(o.data.vertices) > 200]
        C = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1.0]])
        if any(o.type == "ARMATURE" for o in bpy.data.objects):
            stop("this model has a skeleton.", "pass --map so the bones move with the skin.")
    P = np.concatenate([mesh_points(x) for x in me]) @ C.T
    g = P[:, 2].min()
    H = np.ptp(P[:, 2])
    ft = feet(P, g, H * 0.75)
    if ft is None:
        stop("the model does not stand on four separate feet.", 'run "orient" first.')
    fx, hx = (ft["fore.L"][0] + ft["fore.R"][0]) / 2, (ft["hind.L"][0] + ft["hind.R"][0]) / 2
    T = fx - hx
    mid = np.mean([q[1] for q in ft.values()])
    under = lambda x: P[(abs(P[:, 0] - x) < 0.02 * T) & (abs(P[:, 1] - mid) < 0.05 * T), 2].min() - g
    c = min(under(fx - k * T) for k in (0.2, 0.25, 0.3))
    lo, hi = hx - 0.15 * T, fx + 0.12 * T

    def warp(q):
        q = np.atleast_2d(np.asarray(q, float)) @ C.T
        z = q[:, 2] - g
        z0, z1 = 0.8 * c, 1.1 * c
        t = np.clip(
            (z - z0) / (z1 - z0), 0, 1
        )  # leg scale fades out over the lowest part of the trunk, so nothing kinks
        q[:, 2] = g + np.where(
            z < z0,
            z * a.legs,
            z0 * a.legs + (z1 - z0) * (a.legs * (t - t * t / 2) + t * t / 2) + np.maximum(z - z1, 0),
        )
        x = q[:, 0]
        q[:, 0] = np.clip(x, lo, hi) * a.length + (x - np.clip(x, lo, hi))
        q[:, 1] = mid + (q[:, 1] - mid) * a.width
        return q @ C

    for o in me:
        M = np.array(o.matrix_world)
        I = np.linalg.inv(M)
        q = warp(mesh_points(o))
        q = q @ I[:3, :3].T + I[:3, 3]
        o.data.vertices.foreach_set("co", q.ravel())
        o.data.update()
    if arm:
        arm.animation_data_clear()
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode="EDIT")
        M = np.array(arm.matrix_world)
        I = np.linalg.inv(M)
        to = lambda v: Vector((I[:3, :3] @ warp(M[:3, :3] @ np.array(v) + M[:3, 3])[0] + I[:3, 3]).tolist())
        new = {b.name: (to(b.head), to(b.tail), b.z_axis.copy()) for b in arm.data.edit_bones}
        for b in arm.data.edit_bones:
            b.use_connect = False
        for b in arm.data.edit_bones:
            b.head, b.tail = new[b.name][:2]
            b.align_roll(new[b.name][2])
        bpy.ops.object.mode_set(mode="OBJECT")
    for x in list(bpy.data.actions):
        bpy.data.actions.remove(x)
    bpy.ops.object.select_all(action="DESELECT")
    for o in me + ([arm] if arm else []):
        o.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=os.path.abspath(a.out), export_format="GLB", use_selection=True, export_animations=False
    )
    say('wrote %s. Run "detect" again (the joints moved), then "form".' % a.out)
    finish()

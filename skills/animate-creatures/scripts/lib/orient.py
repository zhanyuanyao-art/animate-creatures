"""Turn an unrigged model so it stands on the ground facing -Y in Blender, which is +Z in a glTF file: the direction auto-riggers expect."""

import os
import sys
import math

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import numpy as np
from common import finish, mesh_points, parse, parser, say, stop
from detect import symmetry
from mathutils import Matrix

if __name__ == "__main__":
    p = parser("orient", __doc__)
    p.add_argument("-o", "--out", required=True, help="the turned model, .glb")
    p.add_argument(
        "--turn",
        type=float,
        help="turn by this many degrees (seen from above, anticlockwise) and do not measure",
    )
    p.add_argument(
        "--flip",
        action="store_true",
        help="turn half round afterwards, for when the picture shows it facing away",
    )
    a = parse(p)
    if not os.path.isfile(a.file):
        stop('there is no file "%s".' % a.file, "check the path.")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.abspath(a.file))
    me = [o for o in bpy.data.objects if o.type == "MESH"]
    if any(o.type == "ARMATURE" for o in bpy.data.objects):
        stop("this model already has a skeleton.", "turn the model first and rig it afterwards.")
    P = np.concatenate([mesh_points(m) for m in me])
    lo, hi = P.min(0), P.max(0)
    H = hi[2] - lo[2]
    if a.turn is None:
        n, off, err, far = symmetry(P[P[:, 2] > lo[2] + 0.5 * H])
        f = np.cross(n, [0, 0, 1])
        x = P @ f
        top = P[:, 2] > hi[2] - 0.12 * H
        f = f if x[top].mean() > (x.min() + x.max()) / 2 else -f  # the head is the high end
        turn = math.degrees(math.atan2(-1, 0) - math.atan2(f[1], f[0]))
        say("body axis found (fit %.4f, next best %.4f); the high end is taken as the head" % (err, far))
        if err > 0.8 * far:
            say("NOT SURE about the axis: check the picture and use --turn if it is wrong")
    else:
        turn = a.turn
    turn = (turn + (180 if a.flip else 0) + 180) % 360 - 180
    R = Matrix.Rotation(math.radians(turn), 4, "Z")
    Q = P @ np.array(R)[:3, :3].T
    c = [(Q[:, 0].min() + Q[:, 0].max()) / 2, (Q[:, 1].min() + Q[:, 1].max()) / 2, Q[:, 2].min()]
    for o in bpy.data.objects:
        if o.parent is None:
            o.matrix_world = Matrix.Translation([-x for x in c]) @ R @ o.matrix_world
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action="SELECT")
    bpy.context.view_layer.objects.active = me[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.export_scene.gltf(
        filepath=os.path.abspath(a.out), export_format="GLB", export_image_format="AUTO"
    )
    say("turned %.1f degrees, wrote %s" % (turn, a.out))
    from picture import engine, world, camera, look, shoot, save

    sc = bpy.context.scene
    engine(sc)
    world(sc, (0.8, 0.8, 0.78))
    sc.render.film_transparent = False
    cam = camera(sc)
    cam.data.type = "ORTHO"
    P = np.concatenate([mesh_points(m) for m in me])
    m = (P.min(0) + P.max(0)) / 2
    cam.data.ortho_scale = np.ptp(P, 0).max() * 1.15
    l = bpy.data.objects.new("s", bpy.data.lights.new("s", "SUN"))
    l.data.energy = 3
    l.rotation_euler = (0.6, 0.3, 0)
    sc.collection.objects.link(l)
    v = []
    for e in ((0, -9, 0), (9, 0, 0)):
        look(cam, m, m + np.array(e))
        v.append(shoot(sc, 600, 600))
    pic = os.path.splitext(a.out)[0] + "-facing.png"
    save(np.concatenate(v, 1), pic)
    say(
        "picture: "
        + pic
        + "  <- the left half must show the face, the right half must show the head on the left. If not, run again with --flip or --turn."
    )
    finish(0)

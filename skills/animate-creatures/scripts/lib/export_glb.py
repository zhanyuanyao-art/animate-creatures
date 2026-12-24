"""Write the game file: a .glb (and with --fbx also an .fbx for Unity and Unreal) with every clip, standing on the origin and facing +Z, plus OUT.clips.json that tells the game how fast each clip travels."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import json
import numpy as np
from common import (
    finish,
    load,
    mesh_points,
    mesh_weights,
    parse,
    parser,
    say,
    set_action,
    species,
    stop,
    write_json,
)
from mathutils import Matrix, Vector
from skeleton import Skeleton
from gait import Animal
import bmesh


def weld(o):
    """Join vertices that only a texture seam splits, or cutting faces would open cracks there."""
    b = bmesh.new()
    b.from_mesh(o.data)
    n = len(b.verts)
    bmesh.ops.remove_doubles(b, verts=b.verts, dist=1e-5 * max(o.dimensions))
    b.to_mesh(o.data)
    k = n - len(b.verts)
    b.free()
    o.data.shade_smooth()
    return k


def curves(act):
    if hasattr(act, "fcurves"):
        return list(act.fcurves)
    return [c for l in act.layers for s in l.strips for b in s.channelbags for c in b.fcurves]


def place(arm, me, m, sp, height):
    """Bake size, facing and position into the data: hip height as asked, front along Blender -Y (+Z in glTF), middle of the feet at the origin. Returns the scale, and where the front and rear edge of each sole are in the file (glTF axes)."""
    f, u = np.array(m["forward"], float), np.array(m["up"], float)
    C = np.array([-np.cross(u, f), -f, u])
    C[0] *= np.sign(np.linalg.det(C))
    s = (
        height / m["hip_height"] if height else 1.0
    )  # C turns the animal's axes into Blender's: its front looks along -Y
    pts = np.concatenate([mesh_points(o) for o in me])
    order = Skeleton(arm, m["forward"], m["up"]).names
    an = Animal(arm, m, sp, pts, np.concatenate([mesh_weights(o, order) for o in me]))
    mid = C @ (an.sk.C.T @ an.o)
    M = np.eye(4)
    M[:3, :3] = C * s
    M[:3, 3] = [-mid[0] * s, -mid[1] * s, -m["ground"] * s]
    M = Matrix(M.tolist())
    k = s * arm.matrix_world.to_scale()[0]
    flip = lambda q: [round(float(v), 4) for v in (q[0], q[2], -q[1])]
    soles = {
        name: [flip(M @ Vector((an.sk.C.T @ q).tolist())) for q in (leg.pivot, leg.heel)]
        for name, leg in an.legs.items()
    }
    world = [(o, o.matrix_world.copy()) for o in me]
    arm.data.transform(M @ arm.matrix_world)
    arm.parent = None
    arm.matrix_world = Matrix.Identity(4)
    for o, w in world:
        o.data.transform(M @ w)
        o.parent = arm
        o.matrix_parent_inverse = Matrix.Identity(4)
        o.matrix_basis = Matrix.Identity(4)
    for act in bpy.data.actions:
        for c in curves(act):
            if c.data_path.endswith("location"):
                v = np.empty(len(c.keyframe_points) * 2)
                c.keyframe_points.foreach_get("co", v)
                v[1::2] *= k
                c.keyframe_points.foreach_set("co", v)
                c.update()
    m["forward"], m["up"], m["ground"] = [0.0, -1.0, 0.0], [0.0, 0.0, 1.0], 0.0
    for q in ("hip_height", "trunk_length"):
        if q in m:
            m[q] = round(m[q] * s, 5)
    return s, soles


def landings(an_sk, m, act, info, H, fps):
    """When each foot comes down, in seconds: for footstep sounds and dust."""
    toes = {k: v["toe"] for k, v in m["legs"].items()}
    a, b = act.frame_range
    z = {k: [] for k in toes}
    set_action(an_sk, act)
    for f in range(int(a), int(b) + 1):
        bpy.context.scene.frame_set(f)
        for k, t in toes.items():
            z[k].append((an_sk.matrix_world @ an_sk.pose.bones[t].matrix).translation.z)
    out = {}
    for k, v in z.items():
        v = np.array(v)
        lo = v.min()
        down = v < lo + 0.035 * H
        out[k] = [round(i / fps, 3) for i in range(1, len(v)) if down[i] and not down[i - 1]]
    return out


if __name__ == "__main__":
    p = parser("export", __doc__)
    p.add_argument("-o", "--out", required=True, help="the .glb to write")
    p.add_argument("--height", type=float, help="hip height in metres (default: keep the size of the model)")
    p.add_argument("--faces", type=int, default=30000, help="triangles to keep, 0 = all (default 30000)")
    p.add_argument("--texture", type=int, default=1024, help="largest texture side in pixels (default 1024)")
    p.add_argument("--clips", help="comma separated; default all")
    p.add_argument(
        "--draco",
        action="store_true",
        help="compress the mesh with Draco; the game then needs a Draco decoder",
    )
    p.add_argument("--fbx", action="store_true", help="also write OUT.fbx, for engines that prefer it")
    p.add_argument("--png", action="store_true", help="keep textures as PNG instead of JPEG")
    a = parse(p)
    arm, me = load(a.file)
    if "creature_map" not in arm:
        stop(
            'this file was not made by "animate".',
            'run "animate" first and export the animated.blend it writes.',
        )
    m = json.loads(arm["creature_map"])
    info = json.loads(arm["creature_clips"])
    want = a.clips.split(",") if a.clips else list(info)
    lost = [c for c in want if c not in info]
    if lost:
        stop('there is no clip "%s".' % lost[0], "use: " + ", ".join(info))
    for act in list(bpy.data.actions):
        if act.name not in want:
            bpy.data.actions.remove(act)
    for o in list(bpy.data.objects):
        if o != arm and o not in me:
            bpy.data.objects.remove(o)
    set_action(arm, None)
    fps = bpy.context.scene.render.fps
    for b in arm.pose.bones:
        b.matrix_basis = Matrix.Identity(4)
    s, soles = place(arm, me, m, species(arm["creature_species"]), a.height)
    total = 0
    for o in me:
        for q in list(o.modifiers):
            if q.type != "ARMATURE":
                o.modifiers.remove(q)
        if not any(q.type == "ARMATURE" for q in o.modifiers):
            o.modifiers.new("Armature", "ARMATURE").object = arm
        weld(o)
        o.data.calc_loop_triangles()
        total += len(o.data.loop_triangles)
    if a.faces and total > a.faces:
        for o in me:
            d = o.modifiers.new("fewer", "DECIMATE")
            d.ratio = a.faces / total
            d.use_collapse_triangulate = True
            bpy.context.view_layer.objects.active = o
            o.modifiers.move(len(o.modifiers) - 1, 0)
            bpy.ops.object.modifier_apply(modifier="fewer")
    for i in bpy.data.images:
        w, h = i.size
        if max(w, h) > a.texture:
            i.scale(max(1, w * a.texture // max(w, h)), max(1, h * a.texture // max(w, h)))
            i.pack()
    clips = {}
    for c in want:
        k = {x: v for x, v in info[c].items() if v is not None}
        if "speed" in k:
            k["speed"] = round(k["speed"] * s, 4)
        if "path" in k:
            k["path"] = [[round(x * s, 4), round(y * s, 4), t] for x, y, t in k["path"]]
        if k["gait"] not in ("still", "rest"):
            k["footfalls"] = landings(arm, m, bpy.data.actions[c], k, m["hip_height"], fps)
        clips[c] = k
    arm["creature_map"] = json.dumps(m)
    arm["creature_species"] = os.path.basename(
        arm["creature_species"]
    )  # no path of this machine in the game file
    arm["creature_clips"] = json.dumps(
        {c: {x: v for x, v in k.items() if x != "footfalls"} for c, k in clips.items()}
    )
    arm.name = "creature"
    for o in me:
        o.name = "body" if len(me) == 1 else "body_" + o.name
    set_action(arm, bpy.data.actions[want[0]])
    out = os.path.abspath(a.out if a.out.lower().endswith(".glb") else a.out + ".glb")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(
        filepath=out,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_animations=True,
        export_animation_mode="ACTIONS",
        export_force_sampling=True,
        export_optimize_animation_size=True,
        export_all_influences=False,
        export_extras=True,
        export_image_format="AUTO" if a.png else "JPEG",
        export_image_quality=85,
        export_draco_mesh_compression_enable=a.draco,
        export_skins=True,
        export_morph=False,
        export_cameras=False,
        export_lights=False,
    )
    side = out[:-4] + ".clips.json"
    write_json(
        side,
        {
            "species": arm.get("creature_species"),
            "hip_height": m["hip_height"],
            "forward": "+Z",
            "up": "+Y",
            "origin": "on the ground, between the feet",
            "path": "forward, left (metres), turn (degrees, + = left) at every 1/%d second; the clips themselves stay in place"
            % fps,
            "soles": soles,
            "clips": clips,
        },
    )
    say(
        "wrote %s: %.1f MB, %d clips, hip height %.2f m"
        % (out, os.path.getsize(out) / 1e6, len(want), m["hip_height"])
    )
    say("wrote " + side)
    if a.fbx:
        fbx = out[:-4] + ".fbx"
        bpy.ops.export_scene.fbx(
            filepath=fbx,
            use_selection=True,
            object_types={"ARMATURE", "MESH"},
            apply_scale_options="FBX_SCALE_ALL",
            axis_forward="-Z",
            axis_up="Y",
            use_custom_props=True,  # the bone map and the speeds travel inside the file
            add_leaf_bones=False,
            mesh_smooth_type="FACE",
            bake_anim=True,
            bake_anim_use_all_actions=True,
            bake_anim_use_nla_strips=False,
            bake_anim_force_startend_keying=True,
            bake_anim_simplify_factor=0.0,
            path_mode="COPY",
            embed_textures=True,
        )
        say("wrote %s: %.1f MB" % (fbx, os.path.getsize(fbx) / 1e6))
    finish()

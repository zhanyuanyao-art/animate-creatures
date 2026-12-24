"""Pictures made with Blender alone: labelled skeletons, frame grids, text. No other image library is needed."""

import os
import tempfile
import bpy
import numpy as np
from mathutils import Vector

FONT = None


def engine(sc, samples=8):
    {e.identifier for e in type(sc.render).bl_rna.properties["engine"].enum_items}
    for e in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            sc.render.engine = e
            break
        except TypeError:
            continue
    try:
        sc.eevee.taa_render_samples = samples
    except AttributeError:
        pass


def flat(name, rgb, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs[0].default_value = (*rgb, 1)
    if alpha < 1:
        t = nt.nodes.new("ShaderNodeBsdfTransparent")
        x = nt.nodes.new("ShaderNodeMixShader")
        x.inputs[0].default_value = alpha
        nt.links.new(t.outputs[0], x.inputs[1])
        nt.links.new(e.outputs[0], x.inputs[2])
        nt.links.new(x.outputs[0], o.inputs[0])
        m.surface_render_method = "BLENDED"
    else:
        nt.links.new(e.outputs[0], o.inputs[0])
    return m


def world(sc, rgb):
    w = bpy.data.worlds.new("bg")
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (*rgb, 1)


def camera(sc, name="cam"):
    c = bpy.data.objects.new(name, bpy.data.cameras.new(name))
    sc.collection.objects.link(c)
    sc.camera = c
    return c


def look(cam, at, frm):
    cam.location = Vector(frm)
    cam.rotation_euler = (Vector(at) - Vector(frm)).to_track_quat("-Z", "Y").to_euler()


def shoot(sc, w, h):
    """Render and return the picture as an array, top row first, 0..1."""
    f = os.path.join(tempfile.gettempdir(), "creature-%d.png" % os.getpid())
    r = sc.render
    r.resolution_x, r.resolution_y, r.resolution_percentage, r.filepath = w, h, 100, f
    r.image_settings.file_format = "PNG"
    sc.view_settings.view_transform = "Standard"
    bpy.ops.render.render(write_still=True)
    a = read(f)
    os.remove(f)
    return a


def read(path):
    i = bpy.data.images.load(os.path.abspath(path))
    i.colorspace_settings.name = "Non-Color"
    w, h = i.size
    p = np.empty(w * h * 4, np.float32)
    i.pixels.foreach_get(p)
    bpy.data.images.remove(i)
    return p.reshape(h, w, 4)[::-1, :, :3].copy()


def save(a, path):
    h, w = a.shape[:2]
    i = bpy.data.images.new("out", w, h)
    i.colorspace_settings.name = "Non-Color"
    p = np.ones((h, w, 4), np.float32)
    p[..., :3] = a[::-1]
    i.pixels.foreach_set(p.ravel())
    i.filepath_raw = os.path.abspath(path)
    i.file_format = "JPEG" if path.lower().endswith((".jpg", ".jpeg")) else "PNG"
    i.save()
    bpy.data.images.remove(i)


def fit(a, w, h, bg=(0.94, 0.93, 0.91)):
    """Resize to fit a w x h box, keeping the shape."""
    k = min(w / a.shape[1], h / a.shape[0])
    nw, nh = max(1, int(a.shape[1] * k)), max(1, int(a.shape[0] * k))
    n = max(1, int(1 / k))
    b = a
    if n > 1:
        b = (
            a[: a.shape[0] // n * n, : a.shape[1] // n * n]
            .reshape(a.shape[0] // n, n, a.shape[1] // n, n, 3)
            .mean((1, 3))
        )
    y, x = (
        np.clip((np.arange(nh) + 0.5) * b.shape[0] / nh - 0.5, 0, b.shape[0] - 1),
        np.clip((np.arange(nw) + 0.5) * b.shape[1] / nw - 0.5, 0, b.shape[1] - 1),
    )
    y0, x0 = y.astype(int), x.astype(int)
    y1, x1 = np.minimum(y0 + 1, b.shape[0] - 1), np.minimum(x0 + 1, b.shape[1] - 1)
    fy, fx = (y - y0)[:, None, None], (x - x0)[None, :, None]
    r = (b[y0][:, x0] * (1 - fx) + b[y0][:, x1] * fx) * (1 - fy) + (
        b[y1][:, x0] * (1 - fx) + b[y1][:, x1] * fx
    ) * fy
    o = np.empty((h, w, 3), np.float32)
    o[:] = bg
    oy, ox = (h - nh) // 2, (w - nw) // 2
    o[oy : oy + nh, ox : ox + nw] = r
    return o


def text_strip(lines, w, h=40, size=0.6, fg=(0.13, 0.12, 0.11), bg=(0.94, 0.93, 0.91)):
    """One row of text, w x h pixels. lines: [(x 0..1, text)] ."""
    sc = bpy.data.scenes.new("text")
    engine(sc, 8)
    lin = lambda c: tuple(x**2.2 for x in c)
    world(sc, lin(bg))
    cam = camera(sc, "tcam")
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = w / h
    cam.location = (w / h / 2, 0.5, 5)
    m = flat("ink", lin(fg))
    made = []
    for x, t in lines:
        c = bpy.data.curves.new("t", "FONT")
        c.body = t
        c.size = size
        o = bpy.data.objects.new("t", c)
        o.location = (x * w / h, 0.32, 0)
        c.materials.append(m)
        sc.collection.objects.link(o)
        made.append(o)
    r = sc.render
    f = os.path.join(tempfile.gettempdir(), "creature-t%d.png" % os.getpid())
    r.resolution_x, r.resolution_y, r.filepath = w, h, f
    r.image_settings.file_format = "PNG"
    sc.view_settings.view_transform = "Standard"
    bpy.ops.render.render(write_still=True, scene=sc.name)
    a = read(f)
    os.remove(f)
    [bpy.data.objects.remove(o) for o in made]
    bpy.data.scenes.remove(sc)
    return a


COL = {
    "hind": (0.85, 0.25, 0.05),
    "fore": (0.05, 0.35, 0.85),
    "spine": (0.05, 0.55, 0.2),
    "neck": (0.6, 0.1, 0.65),
    "tail": (0.75, 0.55, 0.0),
    "other": (0.35, 0.35, 0.35),
}


def skeleton_picture(arm, meshes, m, path):
    """Side view of the left legs and of the right legs, and a view from behind, with every recognised joint labelled."""
    from skeleton import Skeleton

    sk = Skeleton(arm, m["forward"], m["up"])
    C = sk.C
    lin = lambda c: tuple(x**2.2 for x in c)
    sc = bpy.context.scene
    engine(sc, 16)
    world(sc, lin((0.95, 0.94, 0.92)))
    for o in bpy.data.objects:
        if o.type in ("LIGHT", "CAMERA") or (o.type == "MESH" and o not in meshes):
            o.hide_render = True
    ghost = flat("ghost", lin((0.62, 0.60, 0.58)), 0.16)
    for me in meshes:
        me.data.materials.clear()
        me.data.materials.append(ghost)
        for md in me.modifiers:
            md.show_render = md.type != "ARMATURE"
    m["hip_height"]
    pts = np.concatenate([__import__("common").mesh_points(x) for x in meshes]) @ C.T if meshes else sk.h
    lo, hi = pts.min(0), pts.max(0)
    mats = {k: flat(k, lin(v)) for k, v in COL.items()}
    flat("ink", (0.01, 0.01, 0.01))
    made = []
    W = lambda p: Vector((np.asarray(p) @ C).tolist())

    def J(b):
        return sk.tail[sk.id[b[:-5]]] if b.endswith(":tail") else sk.h[sk.id[b]]

    def add(o):
        sc.collection.objects.link(o)
        made.append(o)
        return o

    def rod(a, b, k, r):
        c = bpy.data.curves.new("r", "CURVE")
        c.dimensions = "3D"
        c.bevel_depth = r
        s = c.splines.new("POLY")
        s.points.add(1)
        s.points[0].co = (*W(a), 1)
        s.points[1].co = (*W(b), 1)
        c.materials.append(mats[k])
        return add(bpy.data.objects.new("r", c))

    def ball(p, k, r):
        c = bpy.data.meshes.new("b")
        import bmesh

        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=r)
        bm.to_mesh(c)
        bm.free()
        c.materials.append(mats[k])
        o = bpy.data.objects.new("b", c)
        o.location = W(p)
        return add(o)

    cam = camera(sc)
    cam.data.type = "ORTHO"
    big = max(hi[0] - lo[0], hi[2] - lo[2]) * 1.22
    mid = (lo + hi) / 2

    def draw(view, sides):
        eye = {"L": (0, 1, 0), "R": (0, -1, 0), "back": (-1, 0, 0)}[view]
        look(cam, W(mid), W(mid + np.array(eye) * 20 * big))
        cam.data.ortho_scale = big
        near = np.array(eye) * 8 * big
        bpy.context.view_layer.update()
        right = np.array(cam.matrix_world)[:3, 0] @ C.T

        def label(p, t, k, dx=0.03, up=0.0, size=0.030):
            c = bpy.data.curves.new("t", "FONT")
            c.body = t
            c.size = size * big
            c.align_y = "CENTER"
            c.align_x = "LEFT" if dx >= 0 else "RIGHT"
            c.materials.append(mats[k])
            o = bpy.data.objects.new("t", c)
            q = p + right * dx * big
            q = q + near * 1.01
            q[2] += up * big
            o.location = W(q)
            o.rotation_euler = cam.rotation_euler
            add(o)

        for kind in ("hind", "fore"):
            for sd in sides:
                leg = m["legs"][kind + "." + sd]
                ps = [J(b) + near for b in leg.values()]
                for a, b in zip(ps, ps[1:]):
                    rod(a, b, kind, 0.004 * big)
                for (role, b), p in zip(leg.items(), ps):
                    ball(p, kind, 0.009 * big)
                    label(
                        p - near,
                        role + ("" if view != "back" else " " + sd),
                        kind,
                        0.02 * (1 if view != "back" or (p @ right) > 0 else -1),
                    )
        for k, names in (
            ("spine", m["spine"]),
            ("neck", m["neck"] + ([m["head"]] if m["head"] else [])),
            ("tail", m["tail"]),
        ):
            ps = [J(b) + near for b in names]
            for a, b in zip(ps, ps[1:]):
                rod(a, b, k, 0.004 * big)
            for p in ps:
                ball(p, k, 0.006 * big)
            if ps and view != "back":
                label(
                    ps[-1 if k != "spine" else len(ps) // 2] - near,
                    {"spine": "spine: hips to chest", "neck": "head", "tail": "tail"}[k],
                    k,
                    0.02,
                    0.025,
                )
        label(
            np.array([mid[0], mid[1], hi[2] + 0.055 * big]) - right * 0.48 * big,
            {
                "L": "LEFT SIDE (faces %s)" % "left",
                "R": "RIGHT SIDE (faces right)",
                "back": "FROM BEHIND (its left is on the left)",
            }[view],
            "other",
            0,
            0,
            0.034,
        )
        a = shoot(sc, 900, 900)
        for o in made:
            bpy.data.objects.remove(o)
        made.clear()
        return a

    save(np.concatenate([draw("L", "L"), draw("R", "R"), draw("back", "LR")], 1), path)

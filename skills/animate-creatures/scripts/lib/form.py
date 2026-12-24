"""Is the animal built like the real one? Run this BEFORE rigging, and again on the rigged file.

Good motion on wrong proportions still looks wrong, and no joint check can see it. Measures the model against the ranges in the species file,
and puts its outline next to a photograph when you give one. Every length is a fraction of the height at the withers (top of the shoulder)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import numpy as np
from common import finish, load, mesh_points, parse, parser, read_json, say, species, stop
from skeleton import Skeleton


def feet(P, g, W):
    """The four places where the mesh meets the ground: centres sorted into hind.L hind.R fore.L fore.R. None if it does not stand on four separate feet."""
    Q = P[P[:, 2] < g + 0.035 * W][:, :2]
    cell = 0.025 * W
    key = {tuple(k) for k in np.floor(Q / cell).astype(int)}
    groups = []
    while key:  # join neighbouring cells
        st = [key.pop()]
        got = []
        while st:
            c = st.pop()
            got.append(c)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    n = (c[0] + dx, c[1] + dy)
                    if n in key:
                        key.remove(n)
                        st.append(n)
        groups.append((np.array(got) + 0.5) * cell)
    groups = [x for x in groups if len(x) >= 4]
    if len(groups) != 4:
        return None
    c = sorted([(np.ptp(x, 0) / 2 + x.min(0)) for x in groups], key=lambda p: p[0])
    h, f = sorted(c[:2], key=lambda p: -p[1]), sorted(c[2:], key=lambda p: -p[1])
    return {"hind.L": h[0], "hind.R": h[1], "fore.L": f[0], "fore.R": f[1]}


def measure(P, sk=None, m=None):
    """P: rest mesh in animal axes. Returns {name: value}."""
    g = P[:, 2].min()
    Hh = np.ptp(P[:, 2])
    ft = feet(P, g, Hh * 0.75)
    r = {}
    if ft is None:
        return None
    fx, hx = (ft["fore.L"][0] + ft["fore.R"][0]) / 2, (ft["hind.L"][0] + ft["hind.R"][0]) / 2
    T = fx - hx
    mid = np.mean([p[1] for p in ft.values()])
    top = lambda x: P[abs(P[:, 0] - x) < 0.03 * T, 2].max() - g
    W = (
        P[abs(P[:, 0] - fx + 0.18 * T) < 0.02 * T, 2].max() - g
    )  # just behind the front feet: further forward is neck and mane
    under = lambda x: P[(abs(P[:, 0] - x) < 0.02 * T) & (abs(P[:, 1] - mid) < 0.03 * W), 2].min() - g
    r["clearance"] = min(under(fx - k * T) for k in (0.2, 0.25, 0.3)) / W
    r["chest_depth"] = 1 - r["clearance"]
    r["croup_height"] = max(top(hx + k * T) for k in (0.05, 0.1, 0.15)) / W
    band = lambda lo, hi: P[(P[:, 2] - g > lo * W) & (P[:, 2] - g < hi * W) & (P[:, 0] > hx - 0.5 * T)]
    b = band(0.55, 0.85)
    front = band(
        0.55, 0.68
    )  # point of the shoulder to point of the buttock; the tail hangs in the middle, so the buttocks are measured beside it
    r["body_length"] = (
        float(np.percentile(front[:, 0], 99.9) - np.percentile(b[abs(b[:, 1] - mid) > 0.09 * W, 0], 0.05)) / W
    )
    r["foot_base"] = T / W
    r["fore_track"] = (ft["fore.L"][1] - ft["fore.R"][1]) / W
    r["hind_track"] = (ft["hind.L"][1] - ft["hind.R"][1]) / W
    r["twist"] = abs((ft["fore.L"][1] + ft["fore.R"][1]) - (ft["hind.L"][1] + ft["hind.R"][1])) / 2 / W
    if sk is not None:  # with a skeleton, look at the body itself; crooked feet are only a stance
        c = lambda k, role: np.mean([sk.h[sk.id[m["legs"][k + "." + s][role]], 1] for s in "LR"])
        r["twist"] = float(abs(c("fore", "elbow") - c("hind", "hip"))) / W
    r["stance_offset"] = (
        max(abs(ft["fore.L"][0] - ft["fore.R"][0]), abs(ft["hind.L"][0] - ft["hind.R"][0])) / W
    )
    # thickness of the bare lower legs, front to back
    for k, z in (("fore", 0.30), ("hind", 0.15)):
        t = []
        for sd in "LR":
            c = ft[k + "." + sd]
            q = P[
                (abs(P[:, 2] - g - z * W) < 0.012 * W)
                & (abs(P[:, 1] - c[1]) < 0.4 * abs(ft[k + ".L"][1] - ft[k + ".R"][1]))
                & (abs(P[:, 0] - c[0]) < 0.16 * W)
            ]
            if len(q) > 3:
                t.append(np.ptp(q[:, 0]))
        if t:
            r["forearm_thickness" if k == "fore" else "cannon_thickness"] = float(np.mean(t)) / W
    # the point of the hock: where the back edge of the hind leg stands out furthest behind the line from foot to buttock
    if sk is not None:
        z = lambda k, role: np.mean([sk.h[sk.id[m["legs"][k + "." + s][role]], 2] for s in "LR"]) - g
        for k, role in (("fore", "elbow"), ("fore", "carpus"), ("hind", "stifle"), ("hind", "hock")):
            r[role + "_height"] = float(z(k, role)) / W
    r["withers_m"] = float(W)
    return r


def judge(r, sp):
    """[(ok, name, value, low, high, label)]"""
    out = []
    for k, v in sp.get("proportions", {}).items():
        if k.startswith("_") or k not in r:
            continue
        out.append(
            (
                v["range"][0] <= r[k] <= v["range"][1],
                k,
                r[k],
                v["range"][0],
                v["range"][1],
                v.get("label", "?"),
            )
        )
    return out


if __name__ == "__main__":
    p = parser("form", __doc__)
    p.add_argument("--species", required=True)
    p.add_argument("--map", help="map.json of the rigged file, adds elbow, carpus, stifle and hock height")
    p.add_argument("--photo", help="side view photograph of the real animal, facing right")
    p.add_argument(
        "--photo-box",
        help="ground, withers and foot positions in the photo, in pixels: GROUND_Y,WITHERS_Y,FRONT_FOOT_X",
    )
    p.add_argument("-o", "--out", required=True, help="picture to write")
    a = parse(p)
    sp = species(a.species)
    if a.map:
        arm, me = load(a.file)
        m = read_json(a.map, "bone map")
        sk = Skeleton(arm, m["forward"], m["up"])
        C = sk.C
    else:
        if not os.path.isfile(a.file):
            stop('there is no file "%s".' % a.file, "check the path.")
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=os.path.abspath(a.file))
        me = [o for o in bpy.data.objects if o.type == "MESH" and len(o.data.vertices) > 200]
        sk = m = None
        C = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1.0]])
    for o in bpy.data.objects:
        if o.type == "ARMATURE":  # a file with clips opens in the middle of one: show the animal standing
            o.data.pose_position = "REST"
    P = np.concatenate([mesh_points(x) for x in me]) @ C.T
    r = measure(P, sk, m)
    if r is None:
        stop(
            "the model does not stand on four separate feet facing -Y.",
            'run "orient" first; if it still fails, the feet are fused or at different heights, so generate the model again.',
        )
    res = judge(r, sp)
    posture = ("fore_track", "hind_track", "stance_offset")
    bad = [x for x in res if not x[0] and x[1] not in posture]
    for ok, k, v, lo, hi, lab in res:
        say(
            "%s %-18s %.3f   real animal %.2f to %.2f  [%s]"
            % ("PASS" if ok else "POSE" if k in posture else "FAIL", k, v, lo, hi, lab)
        )
    if any(not x[0] and x[1] in posture for x in res):
        say(
            'POSE = how it stands, not how it is built. "animate" puts the feet where they belong, so this does not stop you.'
        )
    for k, v in r.items():
        if k not in [x[1] for x in res]:
            say("     %-18s %.3f" % (k, v))
    from picture import engine, world, camera, look, shoot, save, read
    from mathutils import Vector

    sc = bpy.context.scene
    engine(sc)
    world(sc, (0.8, 0.8, 0.78))
    cam = camera(sc)
    cam.data.type = "ORTHO"
    l = bpy.data.objects.new("s", bpy.data.lights.new("s", "SUN"))
    l.data.energy = 3
    l.rotation_euler = (0.7, 0.3, 0.4)
    sc.collection.objects.link(l)
    W = r["withers_m"]
    g = P[:, 2].min()
    S = 1000
    U = 0.55 * S
    ppu = U / W
    views = []
    for o in bpy.data.objects:
        if o.type == "MESH" and o not in me:
            o.hide_render = True
    cam.data.ortho_scale = S / ppu
    w = lambda q: Vector((np.array(q, float) @ C).tolist())
    ft = feet(P, g, W)
    fx = ft["fore.L"][0]
    for eye, cx in (((0, -9, 0), fx - 0.38 * W), ((9, 0, 0), None), ((-9, 0, 0), None)):
        at = np.array([cx if cx is not None else 0, 0, g + (0.5 - 0.05) / 0.55 * W])
        look(cam, w(at), w(at + np.array(eye) * W))
        views.append(shoot(sc, S, S))
    if a.photo:
        if not a.photo_box:
            stop(
                "--photo also needs --photo-box.",
                "read three pixel positions off the photo: the ground under the front foot, the top of the shoulder, and the front foot from the left edge. Example: --photo-box 1078,260,750",
            )
        gy, wy, x = [float(v) for v in a.photo_box.split(",")]
        ph = read(a.photo)
        k = (gy - wy) / U
        yy = ((np.arange(S) - 0.95 * S) * k + gy).round().astype(int)
        xx = ((np.arange(S) - (0.5 + 0.38 * 0.55) * S) * k + x).round().astype(int)
        ok = ((yy >= 0) & (yy < ph.shape[0]))[:, None] & ((xx >= 0) & (xx < ph.shape[1]))[None]
        q = ph[np.clip(yy, 0, ph.shape[0] - 1)][:, np.clip(xx, 0, ph.shape[1] - 1)]
        q[~ok] = 0.9
        views.insert(0, q)
    views[-2:] = [v[:, int(0.22 * S) : int(0.78 * S)] for v in views[-2:]]
    for v in views:
        for f in (0, 0.25, 0.5, 0.75, 1):
            v[int(0.95 * S - f * U) - 1 : int(0.95 * S - f * U) + 1] = (0.9, 0.15, 0.1)
    save(np.concatenate(views, 1), a.out)
    say(
        "picture: %s  <- lines at 0, 25, 50, 75 and 100%% of withers height. Compare leg length, joint heights and thickness by eye."
        % a.out
    )
    say(
        "PASS the build is inside the known range"
        if not bad
        else "FAIL %d measurement(s) out of range. Fix the model before rigging: motion cannot hide wrong proportions."
        % len(bad)
    )
    q = {x[1]: x for x in bad}
    c = r.get("clearance", 0.5)
    inside = lambda x: x[3] + 0.3 * (x[4] - x[3]) if x[2] < x[3] else x[4] - 0.3 * (x[4] - x[3])
    legs = (lambda t: t * (1 - c) / (c * (1 - t)))(inside(q["clearance"])) if "clearance" in q else 1.0
    tall = c * legs + 1 - c
    b = next((x for x in res if x[1] == "body_length"), None)
    long_ = inside(b) * tall / b[2] if b and ("body_length" in q or legs != 1.0) else 1.0
    if "clearance" in q or "body_length" in q:
        if 0.75 <= legs <= 1.25 and 0.75 <= long_ <= 1.25:
            say('TRY  reshape --legs %.2f --length %.2f, then "detect" and "form" again.' % (legs, long_))
        else:
            say(
                "TRY  generate the model again from a better side view picture: it is too far off to correct (legs x%.2f, length x%.2f)."
                % (legs, long_)
            )
    finish(1 if bad else 0)

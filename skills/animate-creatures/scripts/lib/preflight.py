#!/usr/bin/env python3
"""Is this .glb safe to import into a game? Reads the file itself: no Blender, no packages. Motion quality is the job of "check"; this looks at size, facing, origin, clips, loops, weight count, textures and file size."""

import argparse
import json
import math
import struct
import sys

SIZE = {5120: ("b", 1), 5121: ("B", 1), 5122: ("h", 2), 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}
WIDE = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


class Bad(Exception):
    pass


def mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def local(n):
    if "matrix" in n:
        m = n["matrix"]
        return [[m[c * 4 + r] for c in range(4)] for r in range(4)]
    (x, y, z, w), s, t = (
        n.get("rotation", (0, 0, 0, 1)),
        n.get("scale", (1, 1, 1)),
        n.get("translation", (0, 0, 0)),
    )
    r = [
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ]
    return [[r[i][j] * s[j] for j in range(3)] + [t[i]] for i in range(3)] + [[0, 0, 0, 1]]


class Glb:
    def __init__(s, data):
        if data[:4] != b"glTF":
            raise Bad(
                'this is not a .glb file. Export with "creature.py export", or choose "glTF Binary" in Blender.'
            )
        n, _ = struct.unpack("<II", data[12:20])
        try:
            s.j = json.loads(data[20 : 20 + n])
        except ValueError:
            raise Bad("the file is damaged. Export it again.")
        s.bin = data[20 + n + 8 :]
        s.size = len(data)
        s.nodes = s.j.get("nodes", [])
        s.up = {c: i for i, q in enumerate(s.nodes) for c in q.get("children", [])}

    def read(s, i):
        a = s.j["accessors"][i]
        f, w = SIZE[a["componentType"]]
        k = WIDE[a["type"]]
        if "bufferView" not in a:
            return [(0.0,) * k] * a["count"]
        v = s.j["bufferViews"][a["bufferView"]]
        if v.get("extensions"):
            raise Bad(
                "the numbers in this file are packed with %s, which this script cannot open. Run preflight before that compression step."
                % ", ".join(v["extensions"])
            )
        o = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        step = v.get("byteStride", w * k)
        top = (
            {5120: 127.0, 5121: 255.0, 5122: 32767.0, 5123: 65535.0}.get(a["componentType"])
            if a.get("normalized")
            else None
        )
        out = [struct.unpack_from("<%d%s" % (k, f), s.bin, o + step * q) for q in range(a["count"])]
        return [tuple(x / top for x in q) for q in out] if top else out

    def world(s, i):
        m = local(s.nodes[i])
        while i in s.up:
            i = s.up[i]
            m = mul(local(s.nodes[i]), m)
        return m


def picture(b):
    """(kind, width, height)"""
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return ("PNG", *struct.unpack(">II", b[16:24]))
    if b[:2] == b"\xff\xd8":
        i = 2
        while i < len(b) - 9:
            if b[i] != 255:
                i += 1
                continue
            c, n = b[i + 1], struct.unpack(">H", b[i + 2 : i + 4])[0]
            if 0xC0 <= c <= 0xCF and c not in (0xC4, 0xC8, 0xCC):
                h, w = struct.unpack(">HH", b[i + 5 : i + 9])
                return "JPEG", w, h
            i += 2 + n
    if b[8:12] == b"WEBP":
        if b[12:16] == b"VP8X":
            return "WEBP", 1 + int.from_bytes(b[24:27], "little"), 1 + int.from_bytes(b[27:30], "little")
        if b[12:16] == b"VP8 ":
            return "WEBP", struct.unpack("<H", b[26:28])[0] & 16383, struct.unpack("<H", b[28:30])[0] & 16383
        if b[12:16] == b"VP8L":
            v = int.from_bytes(b[21:25], "little")
            return "WEBP", (v & 16383) + 1, (v >> 14 & 16383) + 1
    return "unknown", 0, 0


def inspect(data, max_faces=50000, max_texture=2048, max_mb=10.0, forward="+z"):
    """[(PASS, FAIL or NOTE, name, words, what to do)]"""
    g = Glb(data)
    j = g.j
    out = []
    put = lambda ok, name, words, todo="": out.append(("PASS" if ok else "FAIL", name, words, todo))
    note = lambda name, words: out.append(("NOTE", name, words, ""))
    need = [x for x in j.get("extensionsRequired", [])]
    if need:
        note("extensions", "the game must be able to read " + ", ".join(need))
    skinned = [i for i, n in enumerate(g.nodes) if "skin" in n and "mesh" in n]
    put(
        bool(skinned),
        "skeleton",
        "%d skinned mesh%s, %d bones"
        % (
            len(skinned),
            "" if len(skinned) == 1 else "es",
            len(j["skins"][g.nodes[skinned[0]]["skin"]]["joints"]),
        )
        if skinned
        else "no mesh is bound to a skeleton",
        "export the mesh together with its armature.",
    )
    if not skinned:
        return out
    skin = j["skins"][g.nodes[skinned[0]]["skin"]]
    name = lambda i: g.nodes[i].get("name", "node %d" % i)
    pos = {name(i): [r[3] for r in g.world(i)[:3]] for i in skin["joints"]}
    prims = [p for i in skinned for p in j["meshes"][g.nodes[i]["mesh"]]["primitives"]]
    tri = sum(
        j["accessors"][p["indices"] if "indices" in p else p["attributes"]["POSITION"]]["count"] // 3
        for p in prims
    )
    put(
        tri <= max_faces,
        "faces",
        "%d triangles, at most %d" % (tri, max_faces),
        "export with --faces %d." % max_faces,
    )
    many = [p for p in prims if "JOINTS_1" in p["attributes"]]
    put(
        not many,
        "weights",
        "at most 4 bones move each vertex"
        if not many
        else "some vertices follow more than 4 bones; most engines drop the rest",
        'run "skin", which limits it to 4.',
    )
    flat = [p for p in prims if "NORMAL" not in p["attributes"]]
    put(
        not flat,
        "normals",
        "every part has them"
        if not flat
        else "%d part(s) have no normals; engines then guess the shading" % len(flat),
        "export with normals switched on.",
    )
    # size, origin, facing, from the model standing in its bind pose
    box = [j["accessors"][p["attributes"]["POSITION"]] for p in prims]
    if all("min" in b for b in box):
        ibm = g.read(skin["inverseBindMatrices"]) if "inverseBindMatrices" in skin else None
        J = skin["joints"][0]
        B = (
            g.world(J)
            if ibm is None
            else mul(g.world(J), [[ibm[0][c * 4 + r] for c in range(4)] for r in range(4)])
        )  # mesh space to world
        c = [
            [sum(B[r][k] * q[k] for k in range(3)) + B[r][3] for r in range(3)]
            for b in box
            for q in [[b[("min", "max")[h >> k & 1]][k] for k in range(3)] for h in range(8)]
        ]
        lo, hi = [min(q[k] for q in c) for k in range(3)], [max(q[k] for q in c) for k in range(3)]
        tall = hi[1] - lo[1]
        put(
            0.05 <= tall <= 8,
            "size",
            "%.2f m tall to the top of the head" % tall,
            "glTF counts in metres: export with --height, the hip height in metres.",
        )
        put(
            abs(lo[1]) < 0.03 * tall,
            "ground",
            "the lowest point is %.3f m from height 0" % lo[1],
            'the origin must be on the ground between the feet. "export" puts it there.',
        )
        mid = [(lo[k] + hi[k]) / 2 for k in (0, 2)]
        put(
            abs(mid[0]) < 0.1 * tall and abs(mid[1]) < 0.45 * tall,
            "origin",
            "the origin is %.2f m sideways and %.2f m lengthwise from the middle of the body"
            % (abs(mid[0]), abs(mid[1])),
            'export again with "export".',
        )
    extra = next((n["extras"] for n in g.nodes if "creature_map" in n.get("extras", {})), None)
    m = json.loads(extra["creature_map"]) if extra else None
    info = json.loads(extra.get("creature_clips", "{}")) if extra else {}
    head = m["head"] if m else next((k for k in pos if k.lower().endswith("head")), None)
    hips = m["spine"][0] if m else next((k for k in pos if "hip" in k.lower() or "pelvis" in k.lower()), None)
    if head in pos and hips in pos:
        d = [pos[head][k] - pos[hips][k] for k in range(3)]
        k = max((0, 2), key=lambda q: abs(d[q]))
        at = ("+" if d[k] > 0 else "-") + "xyz"[k]
        put(
            at == forward,
            "facing",
            "looks along %s" % at.upper(),
            'the game expects %s. "export" always writes +Z; otherwise turn the model in its parent node.'
            % forward.upper(),
        )
    else:
        note("facing", "no head or hips bone found by name, so look at it yourself")
    if m and hips in pos:
        tall_hips = max(pos[hips][1], 1e-6)
        odd = []
        for kind in ("fore", "hind"):  # lengths, not places: the animal may stand in mid step
            chain = [[b for b in m["legs"][kind + side].values() if b in pos] for side in (".L", ".R")]
            size = [[math.dist(pos[a], pos[b]) for a, b in zip(c, c[1:])] for c in chain]
            odd += [(abs(a - b) / tall_hips, kind) for a, b in zip(*size)]
        if odd:
            v, kind = max(odd)
            put(
                v < 0.08,
                "symmetry",
                "left and right %s bones differ by at most %.2f hip heights" % (kind, v),
                'look at the picture from "detect"; "mend" rebuilds both sides alike.',
            )
    s = [
        math.sqrt(sum(g.world(i)[r][c] ** 2 for r in range(3)))
        for i in skinned + skin["joints"][:1]
        for c in range(3)
    ]
    put(
        max(s) - min(s) < 1e-3 * max(s),
        "scale",
        "the same in every direction"
        if max(s) - min(s) < 1e-3 * max(s)
        else "stretched: %.3f to %.3f" % (min(s), max(s)),
        "apply the scale before exporting.",
    )
    # clips
    an = j.get("animations", [])
    names = [a.get("name", "") for a in an]
    put(bool(an), "clips", ", ".join(names) if an else "there are no clips", 'run "animate", then "export".')
    odd = [n for n in names if not n or "|" in n or n[-4:-3] == "." or names.count(n) > 1]
    if an:
        put(
            not odd,
            "clip names",
            "plain and unique"
            if not odd
            else "hard to call from a game: " + ", ".join(repr(n) for n in odd[:4]),
            "rename the clips to short words: walk, trot, gallop.",
        )
    worst, slip, scaled = (0.0, ""), (0.0, ""), set()
    tall_hips = pos[hips][1] if hips in pos else 1.0
    for a in an:
        gait = info.get(a.get("name"), {})
        loop = gait.get(
            "loop",
            any(w in a.get("name", "").lower() for w in ("walk", "trot", "gallop", "run", "idle"))
            and not any(w in a.get("name", "").lower() for w in ("start", "stop")),
        )
        for c in a["channels"]:
            t, q = c["target"], a["samplers"][c["sampler"]]
            if t.get("node") is None:
                continue
            v = g.read(q["output"])
            n = 3 if q.get("interpolation") == "CUBICSPLINE" else 1
            v = v[n // 2 :: n]
            e, z = v[0], v[-1]
            if t["path"] == "scale" and max(abs(x[k] - e[k]) for x in v for k in range(3)) > 1e-3:
                scaled.add(a.get("name"))
            if not loop:
                continue
            if t["path"] == "rotation":
                d = 2 * math.degrees(math.acos(min(1.0, abs(sum(x * y for x, y in zip(e, z))))))
                if d > worst[0]:
                    worst = (d, '"%s" in "%s"' % (name(t["node"]), a.get("name")))
            elif t["path"] == "translation":
                d = math.dist(e, z) / max(tall_hips, 1e-6)
                if d > slip[0]:
                    slip = (d, '"%s" in "%s"' % (name(t["node"]), a.get("name")))
    if an:
        put(
            worst[0] < 1.5,
            "loops",
            "every loop ends on its first pose"
            if worst[0] < 1.5
            else "%s ends %.0f degrees from where it began" % (worst[1], worst[0]),
            "a loop must repeat its first key at the end.",
        )
        put(
            slip[0] < 0.02,
            "in place",
            "loops stay on the spot; move the animal in code"
            if slip[0] < 0.02
            else "%s travels %.2f hip heights during the loop" % (slip[1], slip[0]),
            "remove the travel from the root bone and move the animal in code at the speed in the .clips.json file.",
        )
        if scaled:
            note(
                "scaled bones",
                "bones change size in " + ", ".join(sorted(scaled)) + "; some engines ignore that",
            )
        lost = [
            n
            for n in names
            if info.get(n, {}).get("loop")
            and info[n].get("gait") not in ("still", "rest")
            and not info[n].get("speed")
        ]
        if not info:
            note(
                "speed",
                "this file does not say how fast its clips travel. Feet will slide unless the game moves the animal at the right speed",
            )
        elif lost:
            put(False, "speed", "no travel speed for " + ", ".join(lost), 'build the clips with "animate".')
        else:
            put(
                True,
                "speed",
                ", ".join(
                    "%s %.2f m/s" % (n, info[n]["speed"]) for n in names if info.get(n, {}).get("speed")
                ),
            )
        away = [
            n
            for n in names
            if info.get(n, {}).get("path") and math.hypot(*info[n]["path"][0]) > 0.01 * tall_hips
        ]
        if away:
            put(
                False,
                "path",
                ", ".join(away) + " starts away from where the animal stands, so it would jump there",
                'build the clips again with "animate".',
            )
    # textures and file size
    big = []
    seen = []
    for i in j.get("images", []):
        if "bufferView" not in i:
            put(
                False,
                "textures",
                '"%s" is outside the file' % i.get("uri", "")[:40],
                "export as one .glb with the textures inside.",
            )
            continue
        v = j["bufferViews"][i["bufferView"]]
        o = v.get("byteOffset", 0)
        k, w, h = picture(g.bin[o : o + v["byteLength"]])
        seen.append("%s %dx%d" % (k, w, h))
        big += [seen[-1]] if max(w, h) > max_texture else []
    put(
        not big,
        "textures",
        (", ".join(seen) or "none") + ", at most %d" % max_texture,
        "export with --texture %d." % max_texture,
    )
    put(
        g.size <= max_mb * 1e6,
        "file size",
        "%.1f MB, at most %.0f" % (g.size / 1e6, max_mb),
        "use fewer faces (--faces), smaller textures (--texture) or fewer clips (--clips).",
    )
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(prog="preflight", description=__doc__)
    p.add_argument("file")
    p.add_argument("--max-faces", type=int, default=50000)
    p.add_argument("--max-texture", type=int, default=2048)
    p.add_argument("--max-mb", type=float, default=10.0)
    p.add_argument(
        "--forward",
        default="+z",
        choices=["+z", "-z", "+x", "-x"],
        help="where the front should look (default +z)",
    )
    a = p.parse_args()
    try:
        with open(a.file, "rb") as f:
            r = inspect(f.read(), a.max_faces, a.max_texture, a.max_mb, a.forward)
    except FileNotFoundError:
        print(
            'CANNOT RUN: there is no file "%s".\nWHAT TO DO: check the path, or run "export" first.' % a.file
        )
        sys.exit(2)
    except Bad as e:
        print("CANNOT RUN: " + str(e))
        sys.exit(2)
    for s, n, w, todo in r:
        print("%s  %-12s %s" % (s, n, w) + ("\n      TRY          " + todo if s == "FAIL" and todo else ""))
    n = sum(s == "FAIL" for s, *_ in r)
    print("PREFLIGHT " + ("PASS" if not n else "FAIL: %d of %d" % (n, len(r))))
    sys.exit(1 if n else 0)

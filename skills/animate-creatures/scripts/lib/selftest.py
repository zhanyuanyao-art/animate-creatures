"""Prove that the checks notice real faults. Takes good clips, breaks one thing at a time in the keyframes, the skin or the file, and wants the right check to FAIL each time, and the untouched clip to PASS. With no file it uses the example models."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import json
import numpy as np
from common import Parser, ROOT, finish, load, parse, say, set_action, species, stop
from skeleton import rot
from animate import record
import check as C
import preflight
import detect
import math
import struct

bump = lambda i, a, b: math.sin(math.pi * (i - a) / (b - a)) ** 2 if a < i < b else 0.0


class Bench:
    def __init__(s, path):
        s.arm, s.me = load(path)
        s.m = json.loads(s.arm["creature_map"])
        s.sp = species(s.arm["creature_species"])
        s.info = C.infos(s.arm)
        s.an, s.skin = C.prepare(s.arm, s.me, s.m, s.sp)
        s.fps = bpy.context.scene.render.fps
        s.good, s.bad, s.done = {}, [], 0
        s.chain = {k: [s.an.sk.id[b] for b in v.values()] for k, v in s.m["legs"].items()}
        s.kind = s.arm["creature_species"]

    def clip(s, name):
        if name not in s.good:
            mo = C.Motion(s.an, bpy.data.actions[name], s.info[name], s.fps)
            s.good[name] = mo, C.check(mo, s.sp, s.skin)
        return s.good[name]

    def local(s, mo):
        """Joint rotations against the parent, every frame."""
        G, par = mo.G, s.an.sk.parent
        return np.stack(
            [G[:, i] if p < 0 else np.einsum("tji,tjk->tik", G[:, p], G[:, i]) for i, p in enumerate(par)], 1
        )

    def built(s, mo, R=None, change=None, frames=None):
        """Real keyframes from joint rotations R (or the clip's own), with change(sk, i) applied to frame i, read back like any other clip."""
        sk, out = s.an.sk, []
        for i in frames or range(mo.n + 1):
            G, P = mo.G[i].copy(), mo.P[i].copy()
            if R is not None:
                for b, p in enumerate(sk.parent):
                    if p >= 0:
                        G[b] = G[p] @ R[i, b]
                        P[b] = G[p] @ (mo.G[i, p].T @ (mo.P[i, b] - mo.P[i, p])) + P[p]
            sk.set_state((G, P))
            if change:
                change(sk, i)
            out.append(sk.basis())
        act = record(s.an, "broken", out, set(range(sk.n)))
        return act

    def expect(s, what, name, want, act=None, info=None, words="", skin=None):
        i = {**s.info[name], **(info or {})}
        mo = C.Motion(s.an, act or bpy.data.actions[name], i, s.fps)
        r = C.check(mo, s.sp, skin or s.skin)
        hit = want in r and not r[want][0] and words in r[want][1]
        s.done += 1
        if act:
            bpy.data.actions.remove(act)
        s.report(
            hit,
            what,
            name,
            "%s says: %s" % (want, r[want][1]) if want in r else 'the check "%s" did not run' % want,
        )

    def report(s, ok, what, name, words):
        s.bad += [] if ok else [what]
        say("%s  %-6s %-9s %-46s %s" % ("caught" if ok else "MISSED", s.kind, name, what, words[:150]))


def motions(s):
    H, sk = s.an.H, s.an.sk
    for name in s.info:  # the good ones first: a check that fails everything is no check
        r = s.clip(name)[1]
        f = [k for k, v in r.items() if not v[0]]
        s.done += 1
        s.bad += ["%s is good but fails %s" % (name, f)] if f else []
        if f:
            say(
                "WRONG   %-6s %-9s is good, but fails: %s"
                % (s.kind, name, ", ".join("%s (%s)" % (k, r[k][1]) for k in f))
            )
    say("good    %-6s %d untouched clips pass" % (s.kind, len(s.info) - len(s.bad)))
    walk, gal = s.clip("walk")[0], s.clip("gallop")[0]
    n = walk.n
    act = s.built(walk)
    r = C.check(C.Motion(s.an, act, s.info["walk"], s.fps), s.sp, s.skin)
    bpy.data.actions.remove(act)
    f = [k for k, v in r.items() if not v[0]]
    s.done += 1
    s.bad += (
        ["rewriting the keys alone fails"] if f else []
    )  # so that a FAIL below comes from the fault, not from writing the keys again
    J = lambda k, j: s.m["legs"][k][j]
    roots = [i for i, p in enumerate(sk.parent) if p < 0]

    def lift(v):
        def f(sk, i):
            for r in roots:
                sk.move(np.array([0, 0, v * H]), r)

        return f

    def shifted(mo, bones, by):
        R = s.local(mo).copy()
        q = s.local(mo)
        ix = (np.arange(mo.n + 1) + by) % mo.n
        R[:, bones] = q[ix][:, bones]
        return R

    one = lambda b, at, deg, ax="y": lambda sk, i: sk.turn(b, rot(ax, deg)) if i == at else None
    s.expect(
        "front knee folds forward",
        "walk",
        "joints",
        s.built(
            walk,
            change=lambda sk, i: sk.turn(J("fore.L", "carpus"), rot("y", -32 * bump(i, 0.1 * n, 0.5 * n))),
        ),
        words="FORWARD",
    )
    s.expect(
        "front knee folds forward",
        "gallop",
        "joints",
        s.built(gal, change=lambda sk, i: sk.turn(J("fore.R", "carpus"), rot("y", -110 * bump(i, 0, gal.n)))),
        words="FORWARD",
    )
    s.expect(
        "hock bends past straight",
        "walk",
        "joints",
        s.built(walk, change=lambda sk, i: sk.turn(J("hind.L", "hock"), rot("y", 60 * bump(i, 0, 0.6 * n)))),
    )
    s.expect("game moves it 20% too fast", "walk", "slide", info={"speed": s.info["walk"]["speed"] * 1.2})
    s.expect("game moves it 20% too slow", "trot", "slide", info={"speed": s.info["trot"]["speed"] * 0.8})
    a, b = max(C.runs(walk.down["hind.R"], True), key=lambda r: r[1] - r[0])
    s.expect(
        "one planted foot skates",
        "walk",
        "slide",
        s.built(
            walk,
            change=lambda sk, i: sk.turn(
                J("hind.R", "hip"),
                rot("z", 14 * max(bump(i, a, b), bump(i, a + n, b + n), bump(i, a - n, b - n))),
            ),
        ),
        words="hind.R",
    )
    s.expect("whole animal 0.03 too low", "walk", "sink", s.built(walk, change=lift(-0.03)), words="under")
    s.expect(
        "whole animal 0.04 too high",
        "idle",
        "sink",
        s.built(s.clip("idle")[0], change=lift(0.04), frames=range(0, 61)),
        {"loop": False},
        words="floats",
    )
    s.expect(
        "hangs in the air while lying down",
        "lie_down",
        "sink",
        s.built(
            s.clip("lie_down")[0],
            change=lambda sk, i: lift(
                0.06 * bump(i, 0.3 * s.clip("lie_down")[0].n, 0.9 * s.clip("lie_down")[0].n)
            )(sk, i),
        ),
        words="floats",
    )
    s.expect(
        "neck jumps 9 degrees for one frame",
        "walk",
        "pops",
        s.built(walk, change=one(s.m["neck"][0], n // 3, 9)),
        words="frame %d" % walk.frame(n // 3),
    )
    s.expect(
        "cannon jumps 12 degrees for one frame",
        "walk",
        "pops",
        s.built(walk, change=one(J("hind.L", "hock"), n // 2, 12)),
    )
    s.expect(
        "body jumps 0.03 for one frame",
        "walk",
        "pops",
        s.built(walk, change=lambda sk, i: lift(0.03)(sk, i) if i == n // 4 else None),
    )
    s.expect(
        "hind leg jumps 25 degrees for one frame",
        "gallop",
        "pops",
        s.built(gal, change=one(J("hind.L", "hip"), gal.n // 2, 25)),
    )
    s.expect(
        "head turned 180 degrees for one frame",
        "idle",
        "pops",
        s.built(s.clip("idle")[0], change=one(s.m["head"], 40, 180, "z"), frames=range(0, 81)),
        {"loop": False},
    )
    for name in ("walk", "trot", "gallop"):
        mo = s.clip(name)[0]
        beat = lambda q: np.angle(np.fft.rfft(q[: mo.n, 0])[1]) / (2 * math.pi)
        aim, R = beat(mo.feet["hind.L"][0]), None
        L = s.an.legs["hind.R"]
        i = sk.id[L.end if L.flat else L.toe]

        def gap(by):  # the hips carry the leg along, so the shift that fits best has to be tried out
            R = shifted(mo, s.chain["hind.R"], by)
            act = s.built(mo, R)
            q = C.Motion(s.an, act, s.info[name], s.fps).point(i, L.pivot)
            bpy.data.actions.remove(act)
            return abs((beat(q) - aim + 0.5) % 1 - 0.5)

        by = round(((aim - beat(mo.feet["hind.R"][0]) + 0.5) % 1 - 0.5) * mo.n)
        R = shifted(mo, s.chain["hind.R"], min((by - 2, by - 1, by, by + 1, by + 2), key=gap))
        s.expect("both hind legs swing together", name, "sides", s.built(mo, R))
    chain = s.m["spine"]
    ids = [sk.id[b] for b in chain]
    R = s.local(gal).copy()
    rest = np.eye(3)
    R[:, [i for i in ids if sk.parent[i] >= 0]] = rest
    s.expect("the back never bends", "gallop", "back", s.built(gal, R), words="stiff")

    def hollow(bend):
        R = s.local(gal).copy()
        R[:, bend] = R[:, bend].transpose(0, 1, 3, 2)
        return s.built(gal, R)

    def late(bend):
        act = hollow(bend)
        r = C.check(C.Motion(s.an, act, s.info["gallop"], s.fps), s.sp, s.skin)["back"]
        bpy.data.actions.remove(act)
        return not r[0]

    # in some rigs the spine starts at the hips, in others at the chest; turning the hips takes the hind legs along
    bones = [i for i in ids if sk.parent[i] >= 0]
    bend = next((b for b in (bones, [i for i in bones if i != ids[0]]) if late(b)), bones)
    s.expect("the back hollows when it should round", "gallop", "back", hollow(bend), words="wrong time")
    for k, name in (("fore.R", "walk"), ("hind.L", "gallop")):
        mo = s.clip(name)[0]
        R = s.local(mo).copy()
        at = int(np.nonzero(mo.down[k])[0][len(np.nonzero(mo.down[k])[0]) // 2])
        R[:, s.chain[k][1:]] = R[at, s.chain[k][1:]]
        s.expect("%s swings like a stick" % k, name, "fold", s.built(mo, R), words=k)
    up = int(walk.feet["fore.L"][0, :, 2].argmax())
    R = s.local(walk).copy()
    R[:, s.chain["fore.L"]] = R[up, s.chain["fore.L"]]
    s.expect("one foot never comes down", "walk", "footfalls", s.built(walk, R), words="fore.L")
    s.expect(
        "hind feet land a quarter stride off",
        "walk",
        "footfalls",
        s.built(walk, shifted(walk, s.chain["hind.L"] + s.chain["hind.R"], n // 4)),
    )
    keep = s.sp
    s.sp = json.loads(json.dumps(keep))
    for name in ("walk", "gallop"):
        s.sp["gaits"][name]["phase"].update(
            {k: s.sp["gaits"][name]["phase"][k] + 0.2 for k in ("fore.L", "fore.R")}
        )
        s.expect("feet land in another order than asked", name, "footfalls", words="lands")
    s.sp = keep
    s.expect(
        "the last tenth of the loop is cut off",
        "walk",
        "seam",
        s.built(walk, frames=range(0, round(0.9 * n) + 1)),
    )
    s.expect(
        "the last tenth of the loop is cut off",
        "gallop",
        "seam",
        s.built(gal, frames=range(0, round(0.9 * gal.n) + 1)),
    )
    lie = s.clip("lie_down")[0]
    s.expect(
        "starts half way down",
        "lie_down",
        "joins",
        s.built(lie, frames=range(lie.n // 2, lie.n + 1)),
        {"path": None},
        words="start",
    )
    # skin that hangs on the thighs instead of the ribs
    from skin import measure

    F, U, X, T, belly, fe, fs = measure(s.an.pts, sk, s.m)
    low = (U < belly + 0.12 * T) & (F > fs) & (F < fs + 0.6 * (fe - fs)) & (U > belly - 0.05 * T)
    keep = s.an.w.copy()
    s.an.w[low] *= 0.4
    for k in ("hind.L", "hind.R"):
        s.an.w[low & ((X > 0) == k.endswith("L")), s.chain[k][0]] += 0.6
    s.expect("belly skin tied to the thighs", "gallop", "belly")
    s.an.w[:] = keep


def skins(s):
    """Faults of the skin, and legs that run into each other."""
    walk, w, keep = s.clip("walk")[0], s.an.w, s.an.w.copy()

    def expect(what, want, **k):
        s.expect(what, "walk", want, skin={**s.skin, **C.skin_facts(s.an, s.me)}, **k)
        w[:] = keep

    first = np.unique(np.round(s.an.pts / (1e-5 * s.an.H)).astype(np.int64), axis=0, return_index=True)[1]
    twin = np.setdiff1d(np.arange(len(w)), first)
    w[twin] *= 0.7
    w[twin, s.chain["hind.L"][0]] += 0.3
    expect("one side of a texture seam follows a leg", "tears")
    leg = w[:, s.an.sk.desc[s.chain["hind.L"][1]]].sum(1) > 0.5
    w[leg] *= 0.8
    w[leg, s.chain["hind.R"][1]] += 0.2
    expect("one hind leg pulls the skin of the other", "leaks", words="hind.L")

    def knock(by):
        def f(sk, i):
            for side, sign in (("L", -1), ("R", 1)):
                sk.turn(s.m["legs"]["hind." + side]["hip"], rot("x", sign * by))

        return s.built(walk, change=f)

    def touch(by):
        act = knock(by)
        r = C.check(C.Motion(s.an, act, s.info["walk"], s.fps), s.sp, s.skin)["cross"]
        bpy.data.actions.remove(act)
        return not r[0]

    by = next(
        (v for v in (3, 5, 7, 8, 9, 10, 11, 12, 13) if touch(v)), 13
    )  # how far apart the legs stand differs
    s.expect("hind legs swing into each other", "walk", "cross", knock(by), words="hind")


def mends(s, path):
    """ "mend" must leave a good rig alone, notice one without hocks, and build legs that "detect" can read."""
    import mend

    def put(ok, what, words):
        s.done += 1
        s.report(ok, what, "mend", words)

    arm, me = load(path)
    m = json.loads(arm["creature_map"])
    off, joint = mend.worst(arm, me, m, s.sp)
    put(off < mend.NEAR, "good rig: left alone", "%s is off by %.2f" % (joint, off))
    poor = json.loads(json.dumps(m))
    poor["legs"]["hind.L"].pop("hock")
    put(
        mend.worst(arm, me, poor, s.sp)[0] > mend.NEAR,
        "hock missing",
        "says: %s" % mend.worst(arm, me, poor, s.sp)[1],
    )
    set_action(arm, None)
    new = mend.rebuild(arm, me, m, s.sp)
    got, unsure = detect.read_skeleton(arm, me)
    ok = not unsure and all(set(v[1:-1]) <= set(got["legs"][k].values()) for k, v in new.items())
    put(
        ok, "rebuilt legs are read again", "; ".join(unsure) if unsure else "SURE" if ok else str(got["legs"])
    )


def files(s, path):
    """The same for "preflight", on the bytes of the file."""
    data = open(path, "rb").read()
    n = struct.unpack("<I", data[12:16])[0]
    tail = data[20 + n :]

    def broken(change, bin_change=None):
        j = json.loads(data[20 : 20 + n])
        change(j)
        t = json.dumps(j).encode()
        t += b" " * (-len(t) % 4)
        q = bytearray(tail)
        bin_change and bin_change(j, q)
        return data[:8] + struct.pack("<III", 12 + 8 + len(t) + len(q), len(t), 0x4E4F534A) + t + bytes(q)

    def expect(what, want, d, **k):
        r = {x[1]: x for x in preflight.inspect(d, **k)}
        s.done += 1
        s.report(
            want in r and r[want][0] == "FAIL",
            what,
            "file",
            "%s says: %s" % (want, r[want][2] if want in r else "nothing"),
        )

    f = [x[1] for x in preflight.inspect(data) if x[0] == "FAIL"]
    s.done += 1
    s.bad += ["the good file fails preflight: %s" % f] if f else []
    lambda j: [j["nodes"][i] for i in j["scenes"][0]["nodes"]]
    q = math.sqrt(0.5)

    def wrap(**k):
        def f(j):
            j["nodes"].append({"name": "wrap", "children": j["scenes"][0]["nodes"], **k})
            j["scenes"][0]["nodes"] = [len(j["nodes"]) - 1]

        return f

    expect("100 times too big", "size", broken(wrap(scale=[100, 100, 100])))
    expect("faces sideways", "facing", broken(wrap(rotation=[0, q, 0, q])))
    expect("faces backward", "facing", broken(wrap(rotation=[0, 1, 0, 0])))
    expect("origin at the belly", "ground", broken(wrap(translation=[0, -0.6, 0])))
    expect("origin beside the animal", "origin", broken(wrap(translation=[2, 0, 0])))
    expect("stretched upward", "scale", broken(wrap(scale=[1, 1.3, 1])))
    expect(
        "no normals",
        "normals",
        broken(lambda j: [p["attributes"].pop("NORMAL") for x in j["meshes"] for p in x["primitives"]]),
    )

    def longer(j):
        x = next(x for x in j["nodes"] if x.get("name") == s.m["legs"]["hind.L"]["hock"])
        x["translation"] = [1.6 * v for v in x["translation"]]

    expect("one shin longer than the other", "symmetry", broken(longer))

    def names(j):
        j["animations"][0]["name"] = "Armature|walk.001"

    expect("clip called Armature|walk.001", "clip names", broken(names))
    expect("no clips", "clips", broken(lambda j: j.pop("animations")))

    def nospeed(j):
        for x in j["nodes"]:
            if "creature_clips" in x.get("extras", {}):
                i = json.loads(x["extras"]["creature_clips"])
                i["walk"].pop("speed")
                x["extras"]["creature_clips"] = json.dumps(i)

    expect("walk has no speed", "speed", broken(nospeed))

    def away(j):
        for x in j["nodes"]:
            if "creature_clips" in x.get("extras", {}):
                i = json.loads(x["extras"]["creature_clips"])
                i["walk_start"]["path"] = [[p[0] - 1, *p[1:]] for p in i["walk_start"]["path"]]
                x["extras"]["creature_clips"] = json.dumps(i)

    expect("walk start begins behind the animal", "path", broken(away))
    expect("more faces than allowed", "faces", data, max_faces=10000)
    expect("textures larger than allowed", "textures", data, max_texture=512)
    expect("file larger than allowed", "file size", data, max_mb=1)

    def key(kind, value):
        """Overwrite the last key of one channel of "walk"."""

        def f(j, q):
            a = next(x for x in j["animations"] if x["name"] == "walk")
            hips = next(i for i, x in enumerate(j["nodes"]) if x.get("name") == s.m["spine"][0])
            c = next(
                (c for c in a["channels"] if c["target"]["path"] == kind and c["target"]["node"] == hips),
                None,
            ) or next(c for c in a["channels"] if c["target"]["path"] == kind)
            acc = j["accessors"][a["samplers"][c["sampler"]]["output"]]
            v = j["bufferViews"][acc["bufferView"]]
            w = len(value)
            struct.pack_into(
                "<%df" % w,
                q,
                8 + v.get("byteOffset", 0) + acc.get("byteOffset", 0) + (acc["count"] - 1) * 4 * w,
                *value,
            )

        return f

    expect(
        "last key of a loop is wrong", "loops", broken(lambda j: None, key("rotation", (0.0, 0.0, 1.0, 0.0)))
    )
    expect(
        "loop walks away from its origin",
        "in place",
        broken(lambda j: None, key("translation", (0.0, 1.0, 2.0))),
    )


def maps(s):
    """And for "detect": it must read the skeleton from shape alone, and say so when it cannot."""
    want = {k: list(v.values()) for k, v in s.m["legs"].items()}
    sk = s.an.sk
    set_action(s.arm, None)
    new = {b.name: "joint_%02d" % i for i, b in enumerate(s.arm.data.bones)}
    for b in list(s.arm.data.bones):
        b.name = new[b.name]
    m, unsure = detect.read_skeleton(s.arm, s.me)
    got = {k: list(v.values()) for k, v in m["legs"].items()}
    ok = all(got[k] == [new[b] for b in want[k]] for k in want) and m["head"] == new[s.m["head"]]
    s.done += 1
    s.report(ok, "names removed: same legs and head found", "detect", "yes" if ok else str(got)[:140])

    def cut(names):
        bpy.context.view_layer.objects.active = s.arm
        bpy.ops.object.mode_set(mode="EDIT")
        for x in names:
            s.arm.data.edit_bones.remove(s.arm.data.edit_bones[x])
        bpy.ops.object.mode_set(mode="OBJECT")

    under = lambda b: [new[sk.names[i]] for i in sk.desc[sk.id[b]]]
    for what, names in (
        ("head and neck missing", under(s.m["neck"][0])),
        ("one leg missing", under(s.m["legs"]["hind.L"]["hip"])),
    ):
        cut(names)
        try:
            unsure = detect.read_skeleton(s.arm, s.me)[1]
        except detect.Unsure as e:
            unsure = [str(e)]
        s.done += 1
        s.report(
            bool(unsure), what, "detect", "says: " + "; ".join(unsure) if unsure else "claimed to be sure"
        )


if __name__ == "__main__":
    p = Parser(prog="selftest", description=__doc__)
    p.add_argument(
        "files", nargs="*", help="exported .glb files; default: the example models of the repository"
    )
    a = parse(p)
    d = os.path.join(ROOT, "..", "..", "examples", "models")
    todo = a.files or (
        sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".glb")) if os.path.isdir(d) else []
    )
    if not todo:
        stop(
            "the example models are not here; an installed skill does not bring them.",
            "clone the whole repository, or name a file that export wrote: selftest OUT.glb",
        )
    bad = []
    done = 0
    for f in todo:
        s = Bench(f)
        motions(s)
        skins(s)
        files(s, f)
        maps(s)
        mends(s, f)
        bad += [s.kind + ": " + x for x in s.bad]
        done += s.done
    say(
        "SELFTEST PASS: %d tests" % done
        if not bad
        else "SELFTEST FAIL: %d of %d\n  - %s" % (len(bad), done, "\n  - ".join(bad))
    )
    finish(1 if bad else 0)

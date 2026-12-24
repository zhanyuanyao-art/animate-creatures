"""Shared by every command that runs inside Blender: arguments, messages, loading a model."""

import argparse
import json
import os
import sys
import bpy
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SPECIES = os.path.join(ROOT, "assets", "species")


def say(*a):
    for line in " ".join(str(x) for x in a).split("\n"):
        print("| " + line, flush=True)


def stop(what, do):
    """The step cannot run. Says why, and what to do about it."""
    say("CANNOT RUN: " + what)
    say("WHAT TO DO: " + do)
    sys.stdout.flush()
    os._exit(2)


def finish(code=0):
    sys.stdout.flush()
    os._exit(code)


class Parser(argparse.ArgumentParser):
    def print_help(self, file=None):
        say(self.format_help().rstrip())

    def exit(self, status=0, message=None):
        finish(status)

    def error(self, message):
        stop(message, 'run "python3 scripts/creature.py %s --help" to see the options.' % self.prog)


def parser(name, about):
    p = Parser(prog=name, description=about)
    p.add_argument("file", help="model or animation file: .glb .gltf .fbx .blend")
    return p


def parse(p):
    return p.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else [])


def load(path):
    """Open a model. Returns (armature, [skinned meshes])."""
    if not os.path.isfile(path):
        stop(
            'there is no file "%s".' % path,
            "check the path; it is read relative to the folder you run the command from.",
        )
    ext = os.path.splitext(path)[1].lower()
    if ext == ".blend":
        bpy.ops.wm.open_mainfile(filepath=os.path.abspath(path))
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.context.scene.render.fps = 60  # clips land on whole frames
        if ext in (".glb", ".gltf"):
            bpy.ops.import_scene.gltf(filepath=os.path.abspath(path))
        elif ext == ".fbx":
            bpy.ops.import_scene.fbx(filepath=os.path.abspath(path), anim_offset=0.0)
            for act in bpy.data.actions:  # an .fbx stores "creature|walk" or "creature|creature|walk"
                act.name = act.name.split("|")[-1]
        else:
            stop('"%s" files are not supported.' % ext, "save the rigged model as .glb, .fbx or .blend.")
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    if not arms:
        stop(
            "this file has a mesh but no skeleton.",
            "rig the model first (see references/meshy.md), then use the rigged file.",
        )
    skinned = lambda arm: [
        o
        for o in bpy.data.objects
        if o.type == "MESH"
        and (o.parent == arm or any(m.type == "ARMATURE" and m.object == arm for m in o.modifiers))
        and any(g.name in arm.data.bones for g in o.vertex_groups)
    ]
    arm = max(arms, key=lambda a: (sum(len(m.data.vertices) for m in skinned(a)), len(a.data.bones)))
    me = skinned(arm)
    s = arm.matrix_world.to_scale()
    if max(s) - min(s) > 1e-3 * max(s):
        stop(
            "the skeleton is stretched unevenly (scale %.3f %.3f %.3f)." % tuple(s),
            "apply the scale in the program that made it, then export again.",
        )
    if arm.animation_data is None:
        arm.animation_data_create()
    return arm, me


def read_json(path, what):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        stop(
            'there is no %s at "%s".' % (what, path),
            "run the step that writes it first, or pass the right path.",
        )
    except json.JSONDecodeError as e:
        stop('%s "%s" is not valid JSON (line %d: %s).' % (what, path, e.lineno, e.msg), "fix that line.")


def write_json(path, data):
    """Readable JSON: short lists stay on one line."""

    def fmt(o, d=0):
        flat = json.dumps(o)
        if len(flat) + d < 150 and not (isinstance(o, dict) and d == 0):
            return flat
        pad = " " * (d + 1)
        if isinstance(o, dict):
            return (
                "{\n"
                + ",\n".join(pad + json.dumps(k) + ": " + fmt(v, d + 1) for k, v in o.items())
                + "\n"
                + " " * d
                + "}"
            )
        if isinstance(o, list):
            return "[\n" + ",\n".join(pad + fmt(v, d + 1) for v in o) + "\n" + " " * d + "]"
        return flat

    with open(path, "w") as f:
        f.write(fmt(data) + "\n")


def find_map(path, given=None, work=None):
    """--map, or map.json in the work folder, or next to the file."""
    p = given or next(
        (
            q
            for q in (
                os.path.join(d, "map.json") for d in (work, os.path.dirname(os.path.abspath(path))) if d
            )
            if os.path.isfile(q)
        ),
        os.path.join(work or os.path.dirname(os.path.abspath(path)), "map.json"),
    )
    m = read_json(p, "bone map")
    if m.get("status") != "sure" and not m.get("reviewed"):
        stop(
            "the bone map is not settled: " + "; ".join(m.get("unsure", ["no status"])),
            'look at the picture next to %s, correct the names in the file, then add "reviewed": true to it.'
            % p,
        )
    return m


def species(name):
    p = name if name.endswith(".json") else os.path.join(SPECIES, name + ".json")
    if not os.path.isfile(p):
        stop(
            'there is no species file for "%s".' % name,
            "use one of: %s. Or copy the closest file and pass its path."
            % ", ".join(sorted(f[:-5] for f in os.listdir(SPECIES))),
        )
    s = read_json(p, "species file")
    base = s.get("extends")
    if base:
        b = species(base)

        def merge(a, c):
            return {
                k: merge(a[k], c[k])
                if k in a and k in c and isinstance(a[k], dict) and isinstance(c[k], dict)
                else c.get(k, a.get(k))
                for k in {**a, **c}
            }

        own = s.get("status", "experimental")  # that the parent was tried says nothing about this animal
        s = {**merge(b, s), "status": own}
    return s


def set_action(arm, act):
    arm.animation_data.action = act
    if act is not None and getattr(act, "slots", None):
        arm.animation_data.action_slot = act.slots[0]


def mesh_points(me):
    p = np.empty(len(me.data.vertices) * 3)
    me.data.vertices.foreach_get("co", p)
    m = np.array(me.matrix_world)
    return p.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]


def mesh_weights(me, names):
    """vertices x bones, rows sum to 1 (0 where nothing is bound)"""
    ix = {n: i for i, n in enumerate(names)}
    col = {g.index: ix[g.name] for g in me.vertex_groups if g.name in ix}
    w = np.zeros((len(me.data.vertices), len(names)), np.float32)
    for v in me.data.vertices:
        for e in v.groups:
            c = col.get(e.group)
            if c is not None:
                w[v.index, c] += e.weight
    s = w.sum(1, keepdims=True)
    return w / np.maximum(s, 1e-9) * (s > 0)

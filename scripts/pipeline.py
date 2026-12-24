#!/usr/bin/env python3
"""Run the whole order of work on an example animal, as an agent would: detect, skin, animate, check, export, check GLB and FBX, preflight.
Starts from the rigged example model. Exit code 0: everything passed.

  python3 scripts/pipeline.py horse wolf cat cattle        each in its own work folder, one after the other
  python3 scripts/pipeline.py --update horse               and put the result into examples/models"""

import argparse
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CREATURE = os.path.join(ROOT, "skills", "animate-creatures", "scripts", "creature.py")
MODELS = os.path.join(ROOT, "examples", "models")


def run(*a):
    print(
        "\n$ creature.py " + " ".join(os.path.relpath(x, ROOT) if os.path.isabs(x) else x for x in a),
        flush=True,
    )
    return subprocess.call([sys.executable, CREATURE, *a])


def whole(name, work):
    os.makedirs(work, exist_ok=True)
    at = lambda f: os.path.join(work, f)
    model = os.path.join(MODELS, name + ".glb")
    with open(os.path.join(MODELS, name + ".clips.json"), encoding="utf-8") as f:
        height = json.load(f)["hip_height"]
    out = at(name + ".glb")
    steps = [
        ("detect", model, "-o", work),
        ("form", model, "--species", name, "--map", at("map.json"), "-o", at("form.png")),
        ("skin", model, "--map", at("map.json"), "-o", work),
        ("animate", at("skinned.blend"), "--species", name, "-o", work),
        ("check", at("animated.blend")),
        ("sheet", at("animated.blend"), "--clip", "gallop", "--views", "side,back", "-o", at("gallop.png")),
        ("export", at("animated.blend"), "-o", out, "--height", str(height), "--fbx"),
        ("preflight", out),
        ("check", out),
        ("check", at(name + ".fbx")),
    ]
    for s in steps:
        if run(*s):
            return s[0] + " " + os.path.basename(s[1])
    return None


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("animals", nargs="+")
    p.add_argument("-o", "--out", default=os.path.join(ROOT, "work"))
    p.add_argument("--update", action="store_true", help="copy the new GLB and JSON into examples/models")
    a = p.parse_args()
    bad = {}
    for n in a.animals:
        work = os.path.join(os.path.abspath(a.out), n)
        stop = whole(n, work)
        if stop:
            bad[n] = stop
        elif a.update:
            for end in (".glb", ".clips.json"):
                shutil.copyfile(os.path.join(work, n + end), os.path.join(MODELS, n + end))
    print(
        "\nPIPELINE "
        + (
            "FAIL: " + ", ".join("%s at %s" % x for x in bad.items())
            if bad
            else "PASS: " + ", ".join(a.animals)
        )
    )
    sys.exit(1 if bad else 0)

#!/usr/bin/env python3
"""One entry point for every step. Needs Python 3.8+ (no packages) and Blender 4.2 or newer.

  python3 scripts/creature.py doctor                                   is everything installed?
  python3 scripts/creature.py form      MODEL --species NAME -o PIC.png  is it built like the real animal?
  python3 scripts/creature.py reshape   MODEL --legs 1.1 -o NEW.glb    correct leg or body length
  python3 scripts/creature.py orient    MODEL -o NEW.glb               stand it on the ground, facing the way riggers expect
  python3 scripts/creature.py detect    MODEL -o WORK                  find the joints, write WORK/map.json and a picture
  python3 scripts/creature.py mend      MODEL --species NAME --map WORK/map.json -o NEW.glb   rebuild legs that lack joints
  python3 scripts/creature.py skin      MODEL -o WORK                  weld, move belly skin off the legs, write WORK/skinned.blend
  python3 scripts/creature.py animate   MODEL -o WORK --species NAME   build the clips, write WORK/animated.blend
  python3 scripts/creature.py export    WORK/animated.blend -o OUT.glb the game file (--fbx writes an FBX as well)
  python3 scripts/creature.py check     FILE --species NAME            PASS or FAIL for every clip, with the frame
  python3 scripts/creature.py sheet     FILE --clip NAME -o OUT.png    frames side by side, to look at
  python3 scripts/creature.py preflight OUT.glb                        is the game file safe to import? (no Blender needed)
  python3 scripts/creature.py selftest                                 break things on purpose and prove the checks notice

Add --help after any command for its options. Exit code: 0 = done or PASS, 1 = a check FAILED, 2 = it could not run (the message says what to do).
Blender is found by itself. If it is not, set BLENDER to the full path of the program."""

import glob
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
IN_BLENDER = {
    "form": "form",
    "reshape": "reshape",
    "mend": "mend",
    "orient": "orient",
    "detect": "detect",
    "skin": "skin",
    "animate": "animate",
    "export": "export_glb",
    "check": "check",
    "sheet": "sheet",
    "selftest": "selftest",
}


def find_blender():
    env = os.environ.get("BLENDER")
    if env:
        for p in (
            env,
            os.path.join(env, "Contents/MacOS/Blender"),
            os.path.join(env, "blender"),
            os.path.join(env, "blender.exe"),
        ):
            if os.path.isfile(p):
                return p
        sys.exit2(
            'BLENDER is set to "%s" but there is no program there. Point it at the Blender program itself.'
            % env
        )
    p = shutil.which("blender") or shutil.which("Blender")
    if p:
        return p
    guess = [
        "/Applications/Blender*.app/Contents/MacOS/Blender",
        "~/Applications/Blender*.app/Contents/MacOS/Blender",
        "/usr/bin/blender",
        "/usr/local/bin/blender",
        "/snap/bin/blender",
        "/opt/blender*/blender",
        "~/blender*/blender",
        "~/Downloads/blender-*/blender",
        "/var/lib/flatpak/exports/bin/org.blender.Blender",
        "~/.local/share/flatpak/exports/bin/org.blender.Blender",
        "C:/Program Files/Blender Foundation/Blender*/blender.exe",
        "C:/Program Files (x86)/Steam/steamapps/common/Blender/blender.exe",
    ]
    for g in guess:
        hit = sorted(glob.glob(os.path.expanduser(g)))
        if hit:
            return hit[-1]
    sys.exit2(
        "Blender was not found. Install it from blender.org (4.2 or newer), or set BLENDER to the full path of the program."
    )


def exit2(msg):
    print("CANNOT RUN: " + msg)
    raise SystemExit(2)


sys.exit2 = exit2


def doctor():
    b = find_blender()
    v = subprocess.run([b, "--version"], capture_output=True, text=True).stdout.split("\n")[0]
    try:
        num = tuple(int(x) for x in v.split()[1].split(".")[:2])
    except (IndexError, ValueError):
        num = (0, 0)
    print("OK    python  " + sys.version.split()[0])
    print(("OK   " if num >= (4, 2) else "OLD  ") + " blender " + v + "  " + b)
    n = shutil.which("node")
    print("OK    node    " + n if n else "none  node    only needed to run the Three.js example")
    if num < (4, 2):
        exit2("Blender 4.2 or newer is needed.")
    return 0


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    cmd, rest = a[0], a[1:]
    if cmd == "doctor":
        return doctor()
    if cmd == "preflight":
        return subprocess.call([sys.executable, os.path.join(HERE, "lib", "preflight.py")] + rest)
    if cmd not in IN_BLENDER:
        exit2('there is no command "%s". Commands: doctor, %s, preflight.' % (cmd, ", ".join(IN_BLENDER)))
    full = [
        find_blender(),
        "-b",
        "--factory-startup",
        "--python-exit-code",
        "3",
        "-P",
        os.path.join(HERE, "lib", IN_BLENDER[cmd] + ".py"),
        "--",
    ] + rest
    t = time.time()
    p = subprocess.Popen(full, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    noisy = os.environ.get("CREATURE_VERBOSE")
    tail = []
    for line in p.stdout:  # Blender prints a lot; the scripts mark their own lines with '| '
        if line.startswith("| "):
            print(line[2:], end="", flush=True)
        elif noisy:
            print(line, end="", flush=True)
        else:
            tail = (tail + [line])[-25:]
    code = p.wait()
    if code not in (0, 1, 2):
        print("".join(tail))
        exit2(
            "the script stopped with an error (above). Set CREATURE_VERBOSE=1 to see everything Blender printed."
        )
    print("(%s took %.0f s)" % (cmd, time.time() - t))
    return code


if __name__ == "__main__":
    raise SystemExit(main())

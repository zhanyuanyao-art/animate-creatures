#!/usr/bin/env python3
"""Check the files of this repository without Blender: skill header, versions, species files, links, and nothing private. Python 3.8+, no packages."""

import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, "skills", "animate-creatures")
bad = []


def fail(where, what):
    bad.append("%s: %s" % (where, what))


def text(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def data(path):
    try:
        return json.loads(text(path))
    except ValueError as e:
        fail(path, "is not valid JSON: %s" % e)
        return {}


def tracked():
    out = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, stdout=subprocess.PIPE, check=True,
    ).stdout.decode()  # fmt: skip
    return [f for f in out.split("\0") if f and os.path.isfile(os.path.join(ROOT, f))]


def header():
    """The skill must load in any agent: a name that matches the folder, a description of at most 1024 characters."""
    m = re.match(r"---\nname: (.+)\ndescription: (.+)\n---\n", text("skills/animate-creatures/SKILL.md"))
    if not m:
        return fail("SKILL.md", 'must start with "name" and "description"')
    if m.group(1) != os.path.basename(SKILL):
        fail("SKILL.md", "the name differs from the folder")
    if len(m.group(2)) > 1024:
        fail("SKILL.md", "the description has %d characters, at most 1024 are allowed" % len(m.group(2)))
    if ": " in m.group(2):
        fail("SKILL.md", 'the description contains ": ", which breaks strict YAML readers')


def versions():
    a, b = data(".claude-plugin/plugin.json"), data(".cursor-plugin/plugin.json")
    for k in ("name", "version", "description", "repository", "license"):
        if a.get(k) != b.get(k):
            fail(".cursor-plugin/plugin.json", '"%s" differs from .claude-plugin/plugin.json' % k)
    if not re.search(r"^## \[%s\]" % re.escape(a.get("version", "?")), text("CHANGELOG.md"), re.M):
        fail("CHANGELOG.md", "has no entry for version %s" % a.get("version"))
    for f, d in ((".claude-plugin/marketplace.json", data(".claude-plugin/marketplace.json")["plugins"][0]), (".cursor-plugin/plugin.json", b)):  # fmt: skip
        for s in d["skills"]:
            if not os.path.isfile(os.path.join(ROOT, s, "SKILL.md")):
                fail(f, "names a skill that is not there: " + s)


def merge(a, b):
    return {
        k: merge(a[k], b[k])
        if isinstance(a.get(k), dict) and isinstance(b.get(k), dict)
        else b.get(k, a.get(k))
        for k in {**a, **b}
    }


def species():
    d = "skills/animate-creatures/assets/species/"
    own = {f[:-5]: data(d + f) for f in sorted(os.listdir(os.path.join(ROOT, d)))}

    def whole(n):
        s = own[n]
        return merge(whole(s["extends"]), s) if "extends" in s else s

    known = {"extends", "status", "_about", "proportions", "limits", "gaits", "sources", "carpus_past_straight", "back_min", "hock_coupling", "open", "spine_bias"}  # fmt: skip
    for n, s in own.items():
        f = n + ".json"
        for k in set(s) - known:
            if not k.startswith("_"):
                fail(f, 'unknown entry "%s"; is it a typing mistake?' % k)
        if s.get("status") not in ("tried", "experimental"):
            fail(f, '"status" must be "tried" or "experimental"')
        if not s.get("_about") or not s.get("sources"):
            fail(f, "needs _about and sources")
        if s.get("extends", n) not in own:
            fail(f, "extends a file that is not there")
            continue
        w = whole(n)
        for k, v in w["proportions"].items():
            if isinstance(v, dict) and "range" in v and v.get("label") != "none found":
                if v.get("label", "?")[0] not in "MPI":
                    fail(f, 'proportions "%s" has no label M, P or I' % k)
                if not v["range"][0] < v["range"][1]:
                    fail(f, 'proportions "%s": the range is upside down' % k)
        for kind, joints in w["limits"].items():
            for j, v in joints.items() if isinstance(joints, dict) else ():
                if not (0 <= v[0] < v[1] <= 240):
                    fail(f, "limits %s %s: %s is not a range of degrees" % (kind, j, v))
        for g in ("idle", "walk", "trot", "gallop"):
            if g not in w["gaits"]:
                fail(f, 'has no "%s"' % g)
        for g, v in w["gaits"].items():
            for k in ("from", "to", "like"):
                if k in v and v[k] not in w["gaits"]:
                    fail(f, '"%s": %s names a clip that is not there: %s' % (g, k, v[k]))
            for k, x in v.get("phase", {}).items():
                if k not in ("hind.L", "hind.R", "fore.L", "fore.R") or not 0 <= x <= 1:
                    fail(f, '"%s": phase %s %s' % (g, k, x))
            for k, x in v.get("duty", {}).items():
                if not 0 < x <= 1:
                    fail(f, '"%s": duty %s %s' % (g, k, x))
            if "seconds" in v and not 0.1 < v["seconds"] < 20:
                fail(f, '"%s": %s seconds' % (g, v["seconds"]))


def links(files):
    for f in files:
        if not f.endswith(".md"):
            continue
        body = re.sub(r"```.*?```", "", text(f), flags=re.S)
        for link in re.findall(r"\]\(([^)\s]+)\)", body):
            if re.match(r"[a-z]+:", link) or link.startswith("#"):
                continue
            to = os.path.normpath(os.path.join(ROOT, os.path.dirname(f), link.split("#")[0]))
            if not os.path.exists(to):
                fail(f, "dead link " + link)
            elif f.startswith("skills/") and not to.startswith(SKILL + os.sep):
                fail(f, "link leaves the skill folder, so it is dead once installed: " + link)


PRIVATE = {
    "a folder of somebody's machine": rb"/(?:Users|home)/(?!runner\b)[A-Za-z0-9._-]+/|/private/(?:tmp|var)/|[A-Z]:\\+Users\\+",
    "a key": rb"\bmsy_[A-Za-z0-9]{12,}|\bsk-[A-Za-z0-9_-]{20,}|\bgh[pousr]_[A-Za-z0-9]{20,}|\bAKIA[A-Z0-9]{16}\b|-----BEGIN [A-Z ]*PRIVATE KEY",
    "an e-mail address": rb"[A-Za-z0-9._%+-]{2,}@[A-Za-z0-9-]{2,}\.(?:com|ai|org|net|io|dev)\b",
}


def private(files):
    for f in files:
        with open(os.path.join(ROOT, f), "rb") as h:
            raw = h.read()
        for what, pattern in PRIVATE.items():
            hit = re.search(pattern, raw)
            if hit:
                line = raw[: hit.start()].count(b"\n") + 1
                fail("%s line %d" % (f, line), "contains " + what)
        if len(raw) > 5e6:
            fail(f, "is %.0f MB; keep files under 5 MB" % (len(raw) / 1e6))


if __name__ == "__main__":
    files = tracked()
    header()
    versions()
    species()
    links(files)
    private(files)
    print("\n".join("FAIL  " + b for b in bad) or "VALIDATE PASS: %d files" % len(files))
    sys.exit(1 if bad else 0)

# Contributing

Fixes, new species and reports of a motion that looks wrong are welcome. For a wrong motion, name the animal, the clip and the moment, and link footage or a photograph of the real one if you can.

## Run the tests

From the top folder, before you open a pull request.

| What | Command |
| --- | --- |
| Style | `ruff check . && ruff format --check .` (ruff 0.17.8) |
| Files: species, links, versions, nothing private | `python3 scripts/validate.py` |
| The checks notice 70 kinds of damage per animal | `python3 skills/animate-creatures/scripts/creature.py selftest` |
| The whole order of work, from a rigged file to a checked GLB and FBX | `python3 scripts/pipeline.py horse` (also `wolf`, `cat`, `cattle`) |
| The example game, feet measured in the page | `npm install --no-save playwright && npx playwright install chromium`, then `node examples/threejs/test.mjs` |

After a change to motion, build the example models again, `python3 scripts/pipeline.py --update horse wolf cat cattle`, and **look at them** in the example page. A PASS cannot see everything.

## Rules

- A limit is a claim about a real animal. To change one, put the source into the species file and label it M (printed in a source you opened), P (read off a photograph) or I (inferred).
- A species file says `"status": "tried"` only if someone ran the whole order of work on a model of that animal and looked at every clip.
- A new check comes with a case in `selftest.py` that it must catch.
- Only add pictures and models you have the rights to, and say where they come from.
- Everything in English, in plain words.

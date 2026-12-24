# For coding agents

Read [SKILL.md](SKILL.md) and follow it from step 0. It is plain Markdown and works for any agent that can run commands and open pictures. Nothing in it depends on one product.

- One entry point: `python3 scripts/creature.py COMMAND` (`doctor` checks the setup).
- Exit codes: 0 done or PASS, 1 a check FAILED, 2 could not run. Read the `WHAT TO DO` line.
- You must open the pictures the tools write. If you cannot see images, say so to the person and ask them to look.

If you change this repository: run `python3 scripts/creature.py selftest`. After a change to motion, also rebuild the example models and run `node examples/threejs/test.mjs`. Never loosen a limit to make a clip pass without a source, and write the source into the species file.

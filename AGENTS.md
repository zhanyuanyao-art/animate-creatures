# For coding agents

**To animate an animal:** read [skills/animate-creatures/SKILL.md](skills/animate-creatures/SKILL.md) and follow it from step 0. It is plain Markdown and works for any agent that can run commands and open pictures. Run the commands from that folder.

- One entry point: `python3 scripts/creature.py COMMAND` (`doctor` checks the setup).
- Exit codes: 0 done or PASS, 1 a check FAILED, 2 could not run. Read the `WHAT TO DO` line.
- You must open the pictures the tools write. If you cannot see images, say so to the person and ask them to look.

**To change this repository:** read [CONTRIBUTING.md](CONTRIBUTING.md). Never loosen a limit to make a clip pass without a source, and write the source into the species file.

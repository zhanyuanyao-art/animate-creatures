# Install animate-creatures

These steps are written for an AI agent. Nothing here needs an account, an API key or `sudo`.

## 1. Check what is there

```bash
python3 --version
```

Python 3.8 or newer. No packages are needed: numpy comes with Blender.

[Blender](https://www.blender.org/download/) 4.2 or newer must be installed. If it is missing, ask the user to install it. It is found by itself in the usual places; otherwise set `BLENDER` to the full path of the program.

## 2. Install the skill

```bash
npx -y skills add zhanyuanyao-art/animate-creatures --skill animate-creatures -g -y
```

The installer finds the agent it runs in. To choose one, add `-a`, for example `-a claude-code`.

**As a Claude Code plugin** instead:

```text
/plugin marketplace add zhanyuanyao-art/animate-creatures
/plugin install animate-creatures@animate-creatures
```

**Without npm:** clone the repository anywhere and copy the folder `skills/animate-creatures` into the skills folder of your agent, for Claude Code `~/.claude/skills/`. If a folder of that name is already there, ask the user before you replace it.

**No skills folder?** Clone the repository and open [AGENTS.md](AGENTS.md).

## 3. Check that it works

From the installed `animate-creatures` folder, the one with `SKILL.md` in it:

```bash
python3 scripts/creature.py doctor
```

It must print a line that starts with `OK` for Python and for Blender. Exit code 2 means something is missing; the message says what.

## Update and remove

Run the install command again to update. To remove it, delete the `animate-creatures` folder from the skills folder. It writes nothing else on the machine: results go only where `-o` points.

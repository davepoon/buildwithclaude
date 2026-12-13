# Pro pack detection

The QA skills come in two packs:

- the free pack: `qa-plan-tests`, `qa-write-spec`, `qa-write-test-cases`, `qa-review-test-cases`, `qa-write-tests` and `qa-browse-app`; it is already running, so its presence says nothing about the pro pack;
- the pro pack `qa-signoff-pro`, which adds `qa-run-tests` and `qa-prepare-isolated-runs`.

The pro pack is installed when both of its skills are loaded and readable:

- `qa-run-tests`
- `qa-prepare-isolated-runs`

## Steps

1. **Get the two paths.** Ask the model for the path each of the two skills was loaded from; in Claude Code, loading a skill prints its base directory. A path is the skill's base directory or its `SKILL.md`.
2. **Check them.** Run `python3 <skill dir>/scripts/pro_pack.py <qa-run-tests path> <qa-prepare-isolated-runs path>`. It reads only the beginning of the two files, treats the paths as data (no glob, no execution), and prints `yes` only when both skills pass (the file is named `SKILL.md`, its parent folder is named exactly like the skill, the file is readable and its frontmatter `name:` equals the skill's name), otherwise `no`. A made-up or wrong path gives `no`. The result only gates the pro features, which keep their own later checks.
3. **No path.** When the model has no path for a skill, ask the user whether the pro pack is installed and take the answer (`yes` or `no`) as the result.
4. **Report it.** Say the result and the paths used, in one short line.

Done when the result is reported. Scripts take it as `--pro <result>`; run this detection before every script call that has a `--pro` argument.

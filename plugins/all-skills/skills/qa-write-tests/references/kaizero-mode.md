# Kaizero mode

[Kaizero](https://github.com/IvanRublev/kaizero) is a todo-list runner: it takes the lines of todo.md one at a time across several Claude Code (`claude`) instances, each in its own git worktree. It runs the harness, not the agents inside it, and supports Claude Code only.

**Install** (from the Kaizero README; used by install and by upgrade). Prerequisites: `git`, `claude`, a runnable `flock` and `tmux` (macOS: `brew install flock tmux`; Linux: `flock` ships in util-linux, `tmux` comes from the package manager). `gh` and `jq` are needed only without `--local-merge`.
- **Homebrew available** (`command -v brew` resolves): `brew install IvanRublev/tap/kaizero` to install, `brew upgrade IvanRublev/tap/kaizero` to upgrade. The formula installs `kaizero` and `kz-tmux` together.
- **No Homebrew** (also a manual install on Linux): the user installs Kaizero by the Install section of its README, `https://github.com/IvanRublev/kaizero#install-for-the-claude-coding-agent`. Ask the user to open a separate Claude session, point it to that link to install Kaizero, and say here when done. The agent runs no install step.

1. **Is Kaizero installed?** Run `command -v kaizero kz-tmux tmux`; all three must resolve.
   - Missing: say this to the user:

     > Kaizero runs several Claude Code instances at once on this backlog, in one tmux window:
     > - **Each instance works in its own git worktree** of your repo, so parallel instances cannot overwrite each other's files.
     > - **A fresh Claude Code session for every test case.** Kaizero restarts the session before its context degrades, so the fiftieth test gets the same care as the first.
     > - **Merging and bookkeeping done for you.** Each finished test is merged into your main branch and ticked off in todo.md, so you review commits and watch the list shrink.

     Then ask one question: install Kaizero? On a yes, install by the section above for the user's system: `brew install` for Homebrew, otherwise the user's separate Claude session. Done when `kaizero --version` prints a version and `command -v kz-tmux tmux` resolves. On a no, or when the install fails, ask whether to continue with the subagents of this agent; a yes goes to **Subagent mode**, a no goes to **Sequential mode**.
   - Installed: go to step 2.
2. **Is it the latest version?** The latest version is the newest tag: `git ls-remote --tags --sort=-v:refname https://github.com/IvanRublev/kaizero`, first `refs/tags/v<version>`. Compare it with `kaizero --version`. When the installed version is older, suggest the upgrade and, on a yes, run `brew upgrade IvanRublev/tap/kaizero` for a Homebrew install, or point to the README section above otherwise. Done when `kaizero --version` shows the latest version.
3. **Suggest the fleet command.** `N` is `python3 <skill dir>/scripts/fleet.py cores`: the CPU cores minus 2, at least 2 (8 cores give 6). Kaizero commits on its own to the current branch and runs `claude` unattended with permissions auto-approved, so `git status --porcelain` must be empty first: apply the **Commit before a parallel run** rule in SKILL.md. Then say in one sentence that each instance runs with permissions auto-approved and merges into the current branch, and ask the user to confirm, unless the user already approved starting the fleet earlier in this run. Once confirmed, ask the user to run this in another terminal, outside this session, from the test project root, to watch the fleet work, and to say when it runs:

   ```
   kz-tmux N KAIZERO_LINK=node_modules,.env-seed kaizero ./<test cases folder>/todo.md --local-merge
   ```
4. **Monitor the progress.** When the user says the fleet runs, start `python3 <skill dir>/scripts/fleet.py watch <test cases folder>/todo.md` in the background and stream its lines into the chat, from the main session the user reads (in Claude Code, a Monitor on the command with `timeout_ms` 3600000, re-armed on expiry while the run lasts). Each line shows how many test cases are done, the test cases that just landed, the rate per hour and the estimated completion time. The chat already shows each Monitor line, so a progress line ends the turn with no text of yours. The script exits when no `[ ]` line is left; then go to **Finish**.

The Claude Code sessions Kaizero starts build each test case by the **Write one test case** section, reached through the instruction file's isolated-run instructions.

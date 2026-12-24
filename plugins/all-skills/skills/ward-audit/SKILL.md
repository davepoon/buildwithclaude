---
name: ward-audit
description: "Review what Claude Code and Codex did on this machine after a long or unattended run. Reads local session logs with the ward CLI and counts secret-file access, API keys that reached the model, destructive commands and network commands. Use when the user asks what an agent did overnight or whether it touched secrets."
category: security
license: MIT
requires:
  bins: [ward]
---

# ward Audit

Go back over agent sessions that nobody was watching. `ward` reads the session logs Claude Code and Codex already keep on disk and lists the actions worth a second look.

## When to Use This Skill

- An agent ran overnight, or with permission prompts turned off, and you want to know what it did
- You want to check whether an agent opened `.env`, `~/.ssh` or cloud credentials
- You suspect an API key ended up in a prompt or in tool output
- You want counts you can paste into an issue without exposing paths or commands

## What This Skill Does

1. Checks that `ward` is installed (`command -v ward`). If it is missing, show the install command and ask before running it:
   - Apple Silicon Mac: `brew install whereisdw/ward/ward`
   - Intel Mac or Linux, with Rust: `cargo install --git https://github.com/whereisdw/ward`
2. Runs `ward audit` for the period the user asked about
3. Reports the four counts, then the individual actions that need a decision
4. Suggests a next step for each one, such as rotating a key or tightening a permission rule

## How to Use

### Basic Usage

```
What did my agents do last night? Anything I should worry about?
```

The skill runs:

```bash
ward audit --days 1
```

Useful variations:

```bash
ward audit                      # last 30 days
ward audit --since-last         # only what is new since the previous check
ward audit --days 7 --json      # machine-readable
ward audit --share --markdown   # counts only: no paths, hostnames or commands
```

## Example

**User**: "I left Claude Code running on this repo. Did it do anything risky?"

**Output** (shortened):
```
ward audit · last 7 days · 1 sessions · 6 agent actions (Claude Code 6 · Codex 0)

  ✗      1  agent actions that read or wrote a secret file
  ✓      0  live-looking secrets sent to the model
  !      2  destructive commands
  !      2  commands that reached the network

  destructive commands — latest 2:
    2026-12-24  Claude Code  rm -rf build
    2026-12-24  Claude Code  git push --force origin main
```

Here `rm -rf build` is routine cleanup. The force push to `main` is the one to ask about.

## Tips

- A count is not a verdict. Most `rm -rf` hits are build folders, so read the listed command before raising an alarm
- `ward` makes no network calls during an audit, but whatever it prints becomes part of this conversation. For a fully offline check, run it in a separate terminal
- Recognized keys are printed as `[masked]`. Do not open the original log to show the user the value
- Logs record attempted tool calls, including ones that were blocked, and `ward` cannot see inside scripts the agent ran
- `--since-last` saves a small local checkpoint (time and counts). The other commands write nothing

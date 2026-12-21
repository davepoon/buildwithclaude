#!/usr/bin/env python3
"""shipyard-memories: a memory of plain Markdown files that the agent writes and searches itself.

Standard library only. Works on Linux, macOS and Windows (`python mem.py <command>` there).

  mem where                      both memories (project and user), their paths and what they hold
  mem init [--scope project|user]  create a memory: MEMORY.md, topics/, problems/
  mem recall WORDS...            the lines around the best matches in both memories, never a file whole
  mem problems                   open problems, newest first, with their first line
  mem check                      what has grown past its budget, and topics without a head
  mem pointer FILE               add (or refresh) a short pointer to the memory in CLAUDE.md / AGENTS.md

The search in `recall` is adapted from mote (https://github.com/slavingia/mote), MIT License,
Copyright (c) 2026 Sahil Lavingia. See THIRD_PARTY_NOTICES.md beside this skill.
"""
import argparse
import os
import re
import sys
from pathlib import Path

PROJECT_DIR = ".shipyard-memories"
# Folders written before the skill was renamed to shipyard-memories: keep using them where they
# exist, so an existing memory is neither orphaned nor moved out from under a committed repo.
LEGACY_PROJECT_DIRS = (".agent-memory",)
_ENV_HOME = os.environ.get("SHIPYARD_MEMORIES_HOME") or os.environ.get("AGENT_MEMORY_HOME")  # the second: its old name
USER_HOME = Path(_ENV_HOME) if _ENV_HOME else Path.home() / ".shipyard-memories"
LEGACY_USER_HOMES = () if _ENV_HOME else (Path.home() / ".agent-memory",)
TOP_BUDGET = 4000          # characters of MEMORY.md read at the start of every session
TOPIC_MAX = 500_000        # characters a topic file may reach before a part moves to a file of its own
BEFORE, AFTER, HEAD = 2, 6, 400  # lines shown before and after a hit; most characters of a file's head
SKIP_DIRS = {".git", "sessions", "node_modules", "__pycache__"}

# Kept short so that its own words don't turn up in every search.
MEMORY_SEED = "# Memory\n\n<!-- One durable fact per line, most important first: the top {budget} chars are read each session. -->\n\n"

POINTER_BEGIN = "<!-- shipyard-memories:begin -->"
POINTER_END = "<!-- shipyard-memories:end -->"
LEGACY_POINTERS = (   # pointer blocks written before the two renames
    ("<!-- agent-memory:begin -->", "<!-- agent-memory:end -->"),
    ("<!-- dipesh-agent-memory:begin -->", "<!-- dipesh-agent-memory:end -->"),
)


def die(msg):
    print(f"mem: {msg}", file=sys.stderr)
    sys.exit(1)


def git_root(start=None):
    p = Path(start or os.getcwd()).resolve()
    for d in (p, *p.parents):
        if (d / ".git").exists():
            return d
    return None


def project_memory(start=None):
    """Nearest project memory walking up from cwd, else where one would go (the git root)."""
    p = Path(start or os.getcwd()).resolve()
    for d in (p, *p.parents):
        for name in (PROJECT_DIR, *LEGACY_PROJECT_DIRS):
            if (d / name / "MEMORY.md").is_file():
                return d / name, True
    root = git_root(start) or p
    return root / PROJECT_DIR, False


def user_home():
    """The user memory: the new folder, or one written before the rename."""
    if (USER_HOME / "MEMORY.md").is_file():
        return USER_HOME
    for h in LEGACY_USER_HOMES:
        if (h / "MEMORY.md").is_file():
            return h
    return USER_HOME


def memories():
    """The memories that exist, project first (it wins where the two disagree)."""
    found = []
    proj, exists = project_memory()
    if exists:
        found.append(("project", proj))
    home = user_home()
    if (home / "MEMORY.md").is_file():
        found.append(("user", home))
    return found


def markdown_files(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            if name.endswith(".md"):
                yield Path(dirpath) / name


def windows(lines, terms):
    """Windows of lines around the hits as (first, last); hits close together share a window."""
    start = end = None
    for n, line in enumerate(lines):
        if any(t in line.lower() for t in terms):
            if start is not None and n - BEFORE > end:
                yield start, end
                start = None
            start = max(0, n - BEFORE) if start is None else start
            end = min(len(lines) - 1, n + AFTER)
    if start is not None:
        yield start, end


def recall(query, roots, limit=5, width=1200):
    terms = sorted({t for t in re.findall(r"\w+", query.lower()) if len(t) > 2})
    if not terms:
        return "nothing found (give words of three letters or more)"
    hits = []
    for scope, root in roots:
        for path in markdown_files(root):
            try:
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            label = f"{scope}:{path.relative_to(root).as_posix()}"
            for start, end in windows(lines, terms):
                low = "\n".join(lines[start:end + 1]).lower()
                has = [t for t in terms if t in low]
                density = sum(low.count(t) for t in has) / (1 + len(low) / 1000)
                hits.append((-len(has), -density, label, start, end, lines))
    out, last = [], None
    best = sorted(hits, key=lambda h: h[:5])[:limit]
    for _, _, label, start, end, lines in sorted(best, key=lambda h: (h[2], h[3])):  # reading order
        if label != last:
            head = "\n".join(lines).split("\n\n")[0].strip()[:HEAD]
            out.append(f"## {label}" + (f"\n{head}" if start else ""))  # a hit at the top already shows the head
            last = label
        chunk = "\n".join(lines[start:end + 1]).strip()
        out.append(f"[{label}:{start + 1}]\n{chunk[:width]}{' ...' if len(chunk) > width else ''}")
    return "\n\n".join(out) or "nothing found"


def first_line(path):
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.strip() and line.strip() != "---":
            return line.strip().lstrip("# ")[:120]
    return "(empty)"


def cmd_where(_):
    proj, exists = project_memory()
    home = user_home()
    for scope, root, ok in (("project", proj, exists), ("user", home, (home / "MEMORY.md").is_file())):
        if not ok:
            print(f"{scope}: none (would be {root}; create with `mem init --scope {scope}`)")
            continue
        topics = list((root / "topics").glob("**/TOPIC.md")) if (root / "topics").is_dir() else []
        problems = list((root / "problems").glob("*.md")) if (root / "problems").is_dir() else []
        size = (root / "MEMORY.md").stat().st_size
        print(f"{scope}: {root}  (MEMORY.md {size} chars, {len(topics)} topics, {len(problems)} open problems)")


def cmd_init(a):
    root = project_memory()[0] if a.scope == "project" else user_home()
    (root / "topics").mkdir(parents=True, exist_ok=True)
    (root / "problems").mkdir(parents=True, exist_ok=True)
    mem = root / "MEMORY.md"
    if mem.exists():
        print(f"already there ({a.scope}): {root}")
        return
    mem.write_text(MEMORY_SEED.format(budget=TOP_BUDGET), encoding="utf-8")
    print(f"created ({a.scope}): {root}")


def cmd_recall(a):
    roots = memories()
    if not roots:
        print("no memory yet: `mem init` creates one")
        return
    print(recall(" ".join(a.words), roots, limit=a.limit))


def cmd_problems(_):
    rows = []
    for scope, root in memories():
        for p in (root / "problems").glob("*.md") if (root / "problems").is_dir() else []:
            rows.append((p.stat().st_mtime, scope, p))
    if not rows:
        print("no open problems")
    for _, scope, p in sorted(rows, reverse=True):
        print(f"{scope}:problems/{p.name}  {first_line(p)}")


def cmd_check(_):
    warnings = 0
    for scope, root in memories():
        size = (root / "MEMORY.md").stat().st_size
        if size > TOP_BUDGET:
            warnings += 1
            print(f"{scope}: MEMORY.md is {size} chars; only the first {TOP_BUDGET} are read each session. "
                  "Keep what matters in every session at the top.")
        for t in (root / "topics").glob("**/TOPIC.md") if (root / "topics").is_dir() else []:
            text = t.read_text(encoding="utf-8", errors="replace")
            rel = t.relative_to(root).as_posix()
            if len(text) > TOPIC_MAX:
                warnings += 1
                print(f"{scope}:{rel} is {len(text)} chars (most is {TOPIC_MAX}): move a part into a file of its own")
            if not re.match(r"---\s*\nname:.*\ndescription:.*\n---", text):
                warnings += 1
                print(f"{scope}:{rel} has no `name:` / `description:` head; recall shows that head with every hit")
    print("ok" if not warnings else f"{warnings} warning(s)")


def cmd_pointer(a):
    proj, exists = project_memory()
    home = user_home()
    if exists:
        whose, shown = "This project keeps", proj.name
    elif (home / "MEMORY.md").is_file():
        user_root = Path.home()
        whose = "The user keeps"
        shown = "~/" + home.relative_to(user_root).as_posix() if home.is_relative_to(user_root) else str(home)
    else:
        die("no memory yet: `mem init` first")
    path = Path(a.file)
    block = (f"{POINTER_BEGIN}\n## Shipyard memories\n"
             f"{whose} a memory in `{shown}/` (skill: shipyard-memories). At the start of a task, read "
             f"the top of `MEMORY.md` and run `mem recall <words of the task>`. Lessons go into "
             f"`topics/<subject>/TOPIC.md`, unfinished work into `problems/`.\n{POINTER_END}\n")
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    replaced = False
    for begin, end in ((POINTER_BEGIN, POINTER_END), *LEGACY_POINTERS):
        if begin in text and end in text:
            s, e = text.index(begin), text.index(end) + len(end)
            text = text[:s] + block.rstrip("\n") + text[e:]
            replaced = True
            break
    if not replaced:
        text = text + ("\n" if text and not text.endswith("\n\n") else "") + block
    path.write_text(text, encoding="utf-8")
    print(f"pointer written: {path}")


def entry(argv=None):
    ap = argparse.ArgumentParser(prog="mem", description="A memory the agent keeps in plain Markdown files.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("where").set_defaults(fn=cmd_where)
    p = sub.add_parser("init")
    p.add_argument("--scope", choices=["project", "user"], default="project")
    p.set_defaults(fn=cmd_init)
    p = sub.add_parser("recall")
    p.add_argument("words", nargs="+")
    p.add_argument("--limit", type=int, default=5)
    p.set_defaults(fn=cmd_recall)
    sub.add_parser("problems").set_defaults(fn=cmd_problems)
    sub.add_parser("check").set_defaults(fn=cmd_check)
    p = sub.add_parser("pointer")
    p.add_argument("file")
    p.set_defaults(fn=cmd_pointer)
    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    entry()

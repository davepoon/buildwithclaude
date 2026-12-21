---
slug: hire-a-subagent-from-a-catalog
title: Hire a Claude Code subagent from a catalog with one MCP line
excerpt: We put a catalog of 150+ AI employees behind a read-only MCP server. Claude finds one, shows its licence, and writes it into .claude/agents/ after you say yes.
author:
  name: Pavel Buchnev
  handle: butschster
  avatarHue: 210
  url: https://harnsy.dev/hire-ai-employees-openclaw-hermes-mcp?utm_source=directory&utm_medium=listing&utm_campaign=2026-12-21-directory-2&utm_content=buildwithclaude
  social: https://github.com/butschster
category: Subagents
platforms:
  - Claude Code
target:
  name: hr.harnsy.dev
  kind: mcp-server
  href: /mcp-server/official-mcp-hr
cover: blue
date: Dec 21, 2026
readTime: 3
pullQuote: The server never touches your disk. Claude Code writes the files itself, and asks you first.
---

We keep a catalog of AI employees at hr.harnsy.dev: 150+ roles across 13 departments, from an accountant and a contract reviewer to an Android developer and a customer support agent. Each one is a role with a character: who it is, how it decides and speaks, its job, and the skills it works with. We wanted a Claude Code user to hire one without leaving the terminal.

So the catalog sits behind a remote MCP server, and one line adds it: `claude mcp add --transport http hr https://hr.harnsy.dev/mcp`. Then you ask in plain words: "Find an accountant on hr and install it in this project." Claude searches the catalog, shows you the employee's card, licence and credits, and asks before it writes anything.

The choice that shaped the server: it never touches your disk. It is read-only and keeps no state. It returns the employee as a list of files, each with its size and SHA-256, and Claude Code writes them itself, asking you before each write under `.claude/`. The employee lands as a subagent in `.claude/agents/<name>.md`, its skills in `.claude/skills/`, and a `NOTICE.md` with the licence and credits beside them. Start it with `claude --agent <name>`.

Two things we had to solve. Some skill files are too large for one tool answer, so `get_employee` lists them without content and `get_employee_file` hands each one over in parts. And text over TLS does not carry the catalog's signature, so every answer names the bundle's SHA-256: you can compare what landed. The four tools are `search_employees`, `get_employee`, `get_employee_file` and `install_hint`.

Try it: add the server and ask for the employee you need this week. The same catalog works in Codex, OpenClaw and Hermes Agent; the steps for each are on [harnsy.dev](https://harnsy.dev/hire-ai-employees-openclaw-hermes-mcp?utm_source=directory&utm_medium=listing&utm_campaign=2026-12-21-directory-2&utm_content=buildwithclaude). hr.harnsy.dev is part of harnsy: a team of AI agents with a lead on your own computer. [See how the team works](https://harnsy.dev/guides/agents?utm_source=directory&utm_medium=listing&utm_campaign=2026-12-21-directory-2&utm_content=buildwithclaude).

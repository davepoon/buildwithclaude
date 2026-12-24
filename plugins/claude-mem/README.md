# Claude-Mem

Local-first persistent memory for Claude Code and MCP clients via [Claude-Mem](https://github.com/thedotmack/claude-mem) (`claude-mem@17.18.1`).

## Capabilities

- **Cross-session observation storage:** Records tool observations and project decisions locally in SQLite with FTS5 hybrid keyword/semantic search.
- **Zero cloud account or API key required:** Connects locally over stdio (`npx -y claude-mem@17.18.1 mcp` configured in `.mcp.json`) and only activates if you explicitly install the plugin.
- **Optional hosted Streamable HTTP (OAuth 2.1):** For remote/cloud setups without local Node execution, Claude-Mem also provides `https://cmem.ai/api/mcp` (PKCE + Dynamic Client Registration, no static API keys).

## Prerequisites

- Node.js `^20.19.0 || >=22.12.0` (not Node 18 or 21) with `npx`, plus Bun `>=1.2.16` for local stdio execution (`npx -y claude-mem@17.18.1 mcp`).

## Install

```text
/plugin marketplace add davepoon/buildwithclaude
/plugin install claude-mem@buildwithclaude
```

## Source & License

- **Upstream project:** https://github.com/thedotmack/claude-mem
- **Author:** Alex Newman (`@thedotmack`)
- **License:** Apache-2.0

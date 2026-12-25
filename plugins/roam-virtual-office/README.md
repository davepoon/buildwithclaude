# Roam Virtual Office

Connects Claude Code to [Roam](https://ro.am), the virtual office, through Roam's hosted remote MCP server.

## What it can do

- Search and read meetings, Magic Minutes summaries and transcripts
- Search, read and post chat messages
- Check calendars, and create events and meeting links
- Look up people and groups

## Install and sign in

- MCP endpoint: `https://api.ro.am/mcp` (Streamable HTTP)
- Sign-in: OAuth with your Roam account. Run `/mcp` in Claude Code and pick roam. No API key in the config.
- By default a Roam admin approves AI assistant connections first. Until then, tool calls return an error that says so.
- Docs: https://developer.ro.am/docs/integrations/mcp
- Official MCP Registry: `am.ro/roam`
- Source: https://github.com/WonderInventions/roam-plugins

No hooks and no local scripts. Needs a Roam account. Disclosure: submitted by Roam.

## License

Apache-2.0 for these files. The Roam service has its own terms: https://ro.am/terms

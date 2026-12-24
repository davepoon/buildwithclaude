# Spur

Spur is a multi-channel AI agent for marketing and customer support on WhatsApp, Instagram, Facebook Messenger, live chat and email.

This plugin connects Claude Code to Spur's hosted remote MCP server, so Claude can work in your Spur workspace.

## What it can do

- Send WhatsApp broadcasts to Spur or Shopify segments and read their delivery, read and click analytics
- Draft WhatsApp templates and submit them to Meta for review
- Build and size Spur and Shopify segments
- Look up, create and update contacts and custom fields, and import contacts from CSV
- Search, read, answer, note, assign and close inbox conversations across WhatsApp, Instagram, Messenger, live chat and email
- Build WhatsApp forms for the Spur AI agent

63 tools. Each is annotated read-only, additive or destructive; tools that send messages to customers or delete data are marked destructive so Claude asks before running them. Full list: https://www.spurnow.com/mcp/tools

## Install and sign in

- MCP endpoint: `https://api.spurnow.com/mcp` (Streamable HTTP)
- Sign-in: OAuth 2.1 with your Spur account (run `/mcp` in Claude Code and pick spur). No API key in config.
- Docs: https://www.spurnow.com/mcp
- Official MCP Registry: `io.github.spurnow/spur-mcp`
- Plugin repo: https://github.com/spurnow/spur-mcp

Spur is a paid product with a 14-day free trial, no card needed: https://www.spurnow.com/pricing. WhatsApp messages also carry Meta's per-message charges.

Disclosure: submitted by Spur.

## License

MIT. See the source repository for details.

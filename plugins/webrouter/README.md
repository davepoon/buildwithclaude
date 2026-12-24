# WebRouter

Connects Claude Code to the [WebRouter](https://github.com/Nimbleway/webrouter) MCP server (stdio, run with `uvx`) for web search and page reading. One interface routes each call to a configured provider, with keyless providers used when no key is set.

## Install

```
/plugin marketplace add davepoon/buildwithclaude
/plugin install webrouter@buildwithclaude
```

If you already have WebRouter installed, refresh the marketplace and update the plugin from your shell. Restart Claude Code to load the update.

```sh
claude plugin marketplace update buildwithclaude
claude plugin update webrouter@buildwithclaude
```

## Tools

- `search`: web search results with titles, URLs and snippets.
- `extract`: read one or more public URLs and return the page as markdown.
- `fetch_raw`: the provider's untouched payload for an earlier result.
- `web_run`, `budget_start`, `budget_status`: run a short plan of steps under a spending cap.

## Notes

- Needs [uv](https://docs.astral.sh/uv/); `uvx` downloads `webrouter[mcp]==0.18.0` on first start. Python 3.11 or later.
- `search` and `extract` work with no API key. Provider keys present in the environment Claude Code starts the server with are used, and billed by that provider.
- Pairs with the `check-source-quotation` skill, which reads the cited page with the `extract` tool.

## Links

- Documentation: https://docs.webrouter.net/
- MCP server setup: https://docs.webrouter.net/mcp-server
- Source: https://github.com/Nimbleway/webrouter

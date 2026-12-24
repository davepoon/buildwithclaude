# Floo

Floo - build and run production web apps with your agent: hosting, Postgres, auth, scheduled jobs and storage, managed through MCP.

This plugin connects Claude Code to the remote Floo MCP server (`https://api.getfloo.com/mcp`, Streamable HTTP), which exposes 40 tools for creating, deploying, and operating production web apps on Floo.

## Install

```text
/plugin install floo@buildwithclaude
```

## Setup

The plugin authenticates with your Floo API key, sent as a Bearer token. Set it in the environment before starting Claude Code:

```bash
export FLOO_KEY="your-floo-api-key"
```

OAuth sign-in is also supported by the Floo MCP server; run `/mcp` in Claude Code and select `floo` if you prefer to authenticate that way.

Floo offers a 7-day free trial.

## What you can ask

- "Using Floo, create a new app and deploy this project to production."
- "Using Floo, add a Postgres database to my app and run the migrations."
- "Using Floo, set up a scheduled job that runs every morning."
- "Using Floo, check the deploy logs for my app."

## Notes

- The MCP server is remote: nothing runs locally, and no Floo code is installed by this plugin.
- Keep `FLOO_KEY` secret. Do not commit it to a repository.

## Links

- Docs: https://getfloo.com/docs/guides/mcp
- Homepage: https://getfloo.com

## License

The files in this plugin are licensed under MIT.

# Eventtia

Manage events, attendees, registrations, agendas, check-ins and payments on [Eventtia](https://www.eventtia.com) from Claude Code, through Eventtia's official remote MCP server.

```
/plugin install eventtia@buildwithclaude
```

Or register the server directly:

```
claude mcp add --transport http eventtia https://connect-mcp.eventtia.com/mcp
```

Then run `/mcp`, pick **eventtia** and sign in with your Eventtia account.

## Server

| | |
|---|---|
| URL | `https://connect-mcp.eventtia.com/mcp` |
| Transport | Streamable HTTP |
| Authentication | OAuth 2.1 (authorization code with PKCE, dynamic client registration) |
| Tools | 51 (26 read, 22 write, 3 delete) |
| Registry name | `com.eventtia/connect` |

The assistant signs in with your own Eventtia account and can only do what your Eventtia role allows. The server is included in every Eventtia plan at no extra cost; you need an Eventtia account to use it.

## What you can ask

- "List my upcoming Eventtia events."
- "How many attendees are confirmed for my next event?"
- "Create a workshop on day two of the agenda."
- "Register a new attendee and confirm them."
- "Show check-ins at the main entrance so far."

## Links

- Documentation: https://www.eventtia.com/mcp-server/
- Repository (docs only, MIT): https://github.com/Eventtia/connect-mcp-server
- Support: info@eventtia.com

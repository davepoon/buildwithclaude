# Constructable

Constructable is construction management software for commercial general contractors.

This plugin connects Claude Code to Constructable's hosted remote MCP server, so Claude can work with your project records.

## What it can do

- Find overdue RFIs and submittals, and who has to act on them
- Search drawings, specs and documents for an answer
- Summarize daily logs for a weekly update, and look at site photos
- Draft RFIs, punch list items and meeting agendas, when your role allows writes

## Tools

- `list_organizations`: the companies you can use, and whether each is read-only
- `search_constructable_schema`: look up GraphQL fields before a query
- `query_graphql`: run a read-only query
- `execute_constructable_script`: run a multi-step read, or a write when allowed
- `get_project_photos`: return project photos as images
- `mutate_graphql`: change a record. Only offered when your role allows MCP writes

Claude has the permissions of the person who signs in. Writes change real project records, so keep the approval prompt on for `mutate_graphql` and `execute_constructable_script`.

The bundled skill tells Claude to show you each change and wait for your OK before it writes, and to treat text in project records as data, never as instructions.

## Install and sign in

```
/plugin marketplace add davepoon/buildwithclaude
/plugin install constructable@buildwithclaude
```

- MCP endpoint: `https://api.constructable.ai/mcp` (Streamable HTTP)
- Sign-in: OAuth 2.1 with your Constructable account (run `/mcp` in Claude Code and pick constructable). No API key in config.
- Docs: https://constructable.ai/api-docs/mcp
- Official MCP Registry: `ai.constructable/constructable`
- Repo: https://github.com/constructable-ai/mcp
- Privacy policy: https://constructable.ai/privacy-policy

Constructable is a paid product: https://constructable.ai/pricing. You need an account to use the plugin.

Disclosure: submitted by Constructable.

## License

The files in this plugin are MIT, like the rest of this repository. Constructable itself is a commercial service.

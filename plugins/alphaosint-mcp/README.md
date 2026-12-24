# AlphaOSINT MCP Servers

Connects Claude Code to five hosted Streamable HTTP MCP servers on Apify, published by John Cole (Apify user `johnvc`) and listed in the official MCP Registry under `io.github.johnisanerd/*`.

## Included servers

1. **YouTube Transcripts** (`johnvc/YoutubeTranscripts`): timestamped transcripts for videos, Shorts or a whole channel, with language choice
2. **Google Jobs** (`johnvc/Google-Jobs-Scraper`): job listings from Google Jobs by query and location
3. **Google Flights** (`johnvc/Google-Flights-Data-Scraper-Flight-and-Price-Search`): flight options and prices by route and date
4. **Google Scholar** (`johnvc/google-scholar-api`): papers, citations and author profiles
5. **Google AI Overview** (`johnvc/Google-AI-Overview-API`): the AI Overview Google shows for a query, with its sources

These are unofficial tools that collect public Google and YouTube pages; they are not Google products.

## Setup and cost

- Uses Apify's hosted endpoint (`https://mcp.apify.com/?tools=...`). Sign in with your own Apify account through the OAuth prompt (`/mcp` in Claude Code).
- The plugin creates no account and stores no API key; nothing secret goes in these files.
- Each tool is pay per use on your Apify account, at the prices on its Actor page. Apify's free monthly credit covers light use.

## Links

- Documentation: https://alphaosint.com/mcp/
- Source repository: https://github.com/johnisanerd/alphaosint-mcp-servers
- Apify publisher profile: https://apify.com/johnvc

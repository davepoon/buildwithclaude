---
name: coinpaprika-api
category: finance
description: "Access cryptocurrency market data from CoinPaprika: prices, tickers, OHLCV, exchanges, contract lookups for 12,000+ coins and 350+ exchanges. Free tier, no API key needed. Install MCP: add https://mcp.coinpaprika.com/streamable-http as an HTTP server, or install plugin: /plugin marketplace add coinpaprika/claude-marketplace"
---

# CoinPaprika API

Access cryptocurrency market data for 12,000+ coins and 350+ exchanges via the CoinPaprika MCP server.

## Setup

Add the MCP server to Claude Code:

```bash
claude mcp add --transport http coinpaprika https://mcp.coinpaprika.com/streamable-http
```

Or install the full plugin (includes agent + skill):
```
/plugin marketplace add coinpaprika/claude-marketplace
/plugin install coinpaprika@coinpaprika-plugins
```

## Available MCP Tools (31)

- `getGlobal`: Total market cap, BTC dominance, 24h volume
- `getTickers` / `getTickersById`: Price, market cap, volume for coins
- `getTickersHistoricalById`: Historical price ticks
- `getCoins` / `getCoinById`: Coin details, descriptions, links, teams
- `getCoinEvents` / `getCoinExchanges` / `getCoinMarkets`: Events, exchange listings, trading pairs
- `getCoinOHLCVHistorical` / `getCoinOHLCVLatest` / `getCoinOHLCVToday`: Candlestick data
- `getExchanges` / `getExchangeByID` / `getExchangeMarkets`: Exchange data
- `getPlatforms` / `getContracts` / `getTickerByContract` / `getHistoricalTickerByContract`: Contract lookups
- `search` / `resolveId`: Find coins, exchanges, people, tags
- `priceConverter`: Convert between currencies
- `getTags` / `getTagById` / `getPeopleById`: Categories and team info
- `keyInfo` / `getMappings` / `getChangelogIDs` / `status`: Account and metadata
- `getCapabilities` / `submitFeedback`: Workflow guide and a way to report problems

## Coin ID Format

Pattern: `{symbol}-{name}` lowercase. Examples: `btc-bitcoin`, `eth-ethereum`, `sol-solana`.

Use `search` or `resolveId` if unsure of the correct ID.

## Rate Limits

- Free tier: 20,000 calls/month, no API key needed
- Paid plans: higher limits and commercial use via api-pro.coinpaprika.com, see https://coinpaprika.com/api/pricing
- Docs: https://docs.coinpaprika.com

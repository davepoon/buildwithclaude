---
name: dexpaprika-api
category: finance
description: "Access on-chain DEX data from DexPaprika: token prices, liquidity pools, OHLCV and technical indicators across 30+ blockchains. Free tier with no API key to start. Install MCP: add https://mcp.dexpaprika.com/streamable-http as an HTTP server, or install plugin: /plugin marketplace add coinpaprika/claude-marketplace"
---

# DexPaprika API

Access on-chain DEX data across 30+ blockchains and tens of millions of pools and tokens via the hosted DexPaprika MCP server.

## Setup

Add the MCP server to Claude Code:

```bash
claude mcp add --transport http dexpaprika https://mcp.dexpaprika.com/streamable-http
```

Or install the full plugin (includes agent + skills):
```
/plugin marketplace add coinpaprika/claude-marketplace
/plugin install dexpaprika@coinpaprika-plugins
```

## Available MCP Tools (20)

- `getCapabilities`: onboarding guide, workflow patterns, network synonyms
- `getNetworks` / `getStats`: supported chains and platform totals
- `getNetworkDexes` / `getDexPools`: DEXes on a network and their pools
- `getNetworkPools` / `getNetworkPoolsFilter`: top pools, or pools filtered by volume, liquidity, creation date
- `getPoolDetails` / `getPoolOHLCV` / `getPoolIndicator`: one pool's snapshot, candles, RSI/EMA/MACD/Bollinger/VWAP
- `getPoolTransactions`: a pool's recent swaps (needs your own Dev or Pro key)
- `getTokenDetails` / `getTokenPools` / `getTopTokens` / `filterNetworkTokens`: token data and discovery
- `getTokenMultiPrices`: prices for up to 10 tokens in one call
- `getTokenOHLCV` / `getTokenIndicator`: token-level candles and indicators (need your own Dev or Pro key)
- `search`: tokens, pools and DEXes across all networks
- `submitFeedback`: report a problem to the DexPaprika team

Every read tool takes a short `rationale` string saying why it is called.

## Common Network IDs

`ethereum`, `solana`, `bsc`, `polygon`, `arbitrum`, `base`, `avalanche`, `optimism`, `sui`, `ton`, `tron`

Call `getNetworks` for the full list.

## Limits and plans

- Free tier with no API key to start; a free key from https://console.dexpaprika.com raises the limits. Free data is delayed; paid plans are real-time.
- Current limits and prices: https://dexpaprika.com/api/pricing
- Docs: https://docs.dexpaprika.com
- Streaming (SSE): https://docs.dexpaprika.com/streaming/introduction

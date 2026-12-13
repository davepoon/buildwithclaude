---
name: feraterra-arena
category: finance
description: "Rank live copyable Polymarket and Hyperliquid whales after L2 slippage and reaction lag, audit @username or 0x wallets, scan live L2 dislocations, and run C++23 L3 Price-Time FIFO order-book simulations via Fera Terra (`pip install -U feraterra`, `npx -y mcp-server-feraterra`, or https://mcp.feraterra.app/mcp)."
license: MIT
---

# Fera Terra: Polymarket & Hyperliquid Whale Copy-Alpha & L3 Execution Engine

Rank live public Polymarket (`0x` or `@username` handles like `@Theo4`) and Hyperliquid whales by net follower PnL after maker-to-taker fee flip, live L2 book-walk slippage, and reaction lag (`100 ms` to `60 s`), stream 24/7 L2 arbitrage and funding-carry signals, and stress-test trading bots against a local C++23 Price-Time FIFO Shadow-CLOB.

## Setup

### Option 1: Zero-Install Remote Streamable HTTP MCP

```bash
claude mcp add --transport http feraterra https://mcp.feraterra.app/mcp
```

### Option 2: Local 19-Tool Stdio MCP & CLI (`$0` Hobby Tier)

```bash
pip install -U feraterra
claude mcp add feraterra -- npx -y mcp-server-feraterra
```

## Core Workflow

1. **Rank Live Copyable Whales & Stream 24/7 Alpha Radar:**
   ```bash
   feraterra whales --venue all --copy-rank --clip-usd 1000 --delay-ms 2000
   feraterra radar --venue all
   ```
2. **Audit & Copy-Simulate Any Polymarket `@username` or Hyperliquid `0x` Wallet:**
   ```bash
   feraterra audit @Theo4 --venue polymarket
   feraterra copy-sim @Theo4 --venue polymarket --clip-usd 1000 --delay-ms 2000
   ```
3. **Launch the Local Non-Custodial `127.0.0.1:8090` Execution Cockpit or C++23 L3 Benchmark:**
   ```bash
   feraterra cockpit --auto-import
   feraterra benchmark --pack polymarket_news_shock --cancel-latency-ms 140 --html-out report.html
   ```

## Links

- Live Alpha Radar: https://feraterra.app/radar
- Copyable Whale Leaderboard: https://feraterra.app/whales
- Interactive `0x` & `@Username` Wallet Auditor: https://feraterra.app/audit
- MCP Server Repo: https://github.com/FeraTerra/mcp-server-feraterra
- 1-Click Google Colab Notebook: https://github.com/FeraTerra/polymarket-hyperliquid-whale-copy-alpha

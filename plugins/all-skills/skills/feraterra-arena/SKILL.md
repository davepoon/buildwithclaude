---
name: feraterra-arena
category: finance
description: "Run queue-accurate C++23 L3 Price-Time FIFO order-book backtests, Tardis/Hyperliquid S3 historical replays, and Polymarket fee & cancel-latency audits via Fera Terra (`pip install feraterra`, `uvx mcp-server-feraterra`, or https://mcp.feraterra.app/mcp)."
license: MIT
---

# Fera Terra — Polymarket & Hyperliquid L3 Order-Book Backtester

Audit quantitative trading bots against real resting Price-Time FIFO queue depth (`queue_ahead_lots`), in-flight cancellation latency (`60–220 ms`), and 1s/5s post-fill markout toxicity instead of naive `touch = fill` paper assumptions.

## Setup

### Option 1: Zero-Install Remote Streamable HTTP MCP

```bash
claude mcp add --transport http feraterra https://mcp.feraterra.app/mcp
```

### Option 2: Local PyPI Stdio MCP & CLI (`$0` Hobby Tier)

```bash
pip install -U feraterra
claude mcp add feraterra -- uvx mcp-server-feraterra
```

## Core Workflow

1. **Run the Free Polymarket News-Shock L3 vs. Naive Benchmark:**
   ```bash
   feraterra benchmark --pack polymarket_news_shock --cancel-latency-ms 140 --html-out report.html
   ```
2. **Import Historical Tardis CSV or Hyperliquid S3 `l2Book` Archives:**
   ```bash
   feraterra import --venue hyperliquid --symbol BTC-PERP --input BTC_l2Book.jsonl --out btc.trace.jsonl
   feraterra replay --trace btc.trace.jsonl --bot my_bot.py --cancel-latency-ms 120
   ```
3. **Point Unmodified `py-clob-client` or `hyperliquid-python-sdk` Bots at `http://127.0.0.1:8085`:**
   ```bash
   feraterra up --venue polymarket --auto-top-markets 1 --cancel-latency-ms 140
   ```

## Links

- Website & Interactive Sandbox: https://feraterra.app
- MCP Server Repo: https://github.com/FeraTerra/mcp-server-feraterra
- Polymarket Starter: https://github.com/FeraTerra/polymarket-paper-trading
- Hyperliquid Starter: https://github.com/FeraTerra/hyperliquid-backtest-sim

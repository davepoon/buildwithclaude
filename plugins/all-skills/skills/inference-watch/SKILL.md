---
name: inference-watch
description: "Query live decentralized AI inference telemetry, cheapest cross-venue LLM routing prices, 5-axis Verifiability Rosette v2 scores, and market anomalies across 138 DeAI networks via inference.watch's keyless Streamable HTTP MCP server, and optionally configure a Claude Code live pricing status line or zero-KYC private meta-router. Use when comparing decentralized inference providers (AntSeed, Venice, Chutes, NEAR AI, Akash, Malibu, BlockRun, Surplus), auditing model pricing or prompt-cache ratios, or setting up keyless DeAI price monitoring in Claude Code."
category: observability
license: MIT
---

# inference.watch — Decentralized AI Inference Observatory & Private Router

Query neutral, verifiable decentralized AI inference telemetry across **138 DeAI networks** (19 live measured, backed by 144 MIT-licensed keyless telemetry adapters) with zero API keys required for read-only observatory tools, plus optional Claude Code status line pricing and zero-KYC private meta-routing.

- **Observatory:** `https://inference.watch`
- **Keyless Remote MCP:** `https://inference.watch/api/mcp` (`streamable-http`, zero auth, 7 read-only tools)
- **Official MCP Registry:** `watch.inference/observatory@1.2.0`
- **Adapters & Standalone Stdio MCP Repo:** `https://github.com/theYahia/inferencewatch-adapters` (MIT)
- **Discovery:** `https://inference.watch/.well-known/mcp/server-card.json`, `https://inference.watch/openapi.json`, `https://inference.watch/llms.txt`

## Setup

Add the keyless remote MCP server to Claude Code:

```bash
claude mcp add --transport http inference-watch https://inference.watch/api/mcp
```

No API key, account, or wallet connection is required for observatory queries.

## Available MCP Tools (7 Read-Only)

| Tool | Purpose |
| --- | --- |
| `get_market_pulse` | Clean decentralized 24h token total, active chain breakdown, and top DeAI inference protocols (Web2 benchmarks excluded) |
| `get_protocol_metrics` | Latest network metrics, token economics, coverage tier, and 5-axis Verifiability Rosette v2 for a protocol slug (e.g. `antseed`, `venice`, `chutes`, `nearai`, `akashml`, `blockrun`, `malibu`) |
| `find_cheapest_model` | Search decentralized venues by model ID or maker (e.g. `deepseek`, `qwen`, `claude`, `glm`) and return cheapest verified paid routes per 1M tokens |
| `get_rosette` | Compute deterministic 5-axis Verifiability Rosette v2 (`Settlement`, `Pricing`, `Hardware/TEE`, `Integrity`, `Open API`) and Stage 0/1/2 rating |
| `compare_protocols` | Side-by-side comparison of up to 4 protocols across 24h tokens, model count, token market cap, and Verifiability Stage |
| `get_market_anomalies` | Deterministic DeAI market anomalies: prompt-cache prefill extremes, >=4x cross-venue price arbitrage spreads, 24h/7d breakout movers, and data-integrity audit flags |
| `get_transparency` | Public observatory health: 144 adapter status, snapshot freshness, 24h/7d uptime, and Rosette v2 stage counts |

## Optional: Claude Code Live Pricing Status Line

To display live cheapest 3:1 blended decentralized inference prices for Claude Opus, DeepSeek, and Qwen inside Claude Code's status bar (zero keys, zero npm deps, Node >= 20), follow the live setup instructions at `https://inference.watch/statusline/skill.md`.

## Optional: Private Meta-Router (OpenAI & Anthropic Compatible)

For zero-KYC, zero-prompt-log inference across 20 verified DeAI & Hardware TEE pools (funded via 214+ tokens on 39 chains through NEAR Intents or Base USDC x402):

- **Base URL:** `https://inference.watch/api/v1/private` (`/chat/completions`, `/responses`, `/models`, `/messages`)
- **Routing Headers:** `X-IW-Route: cheapest | balanced | tee | reliable`, `X-Require-Tee: true`
- **Skill & API Reference:** `https://inference.watch/private/skill.md`

## Guardrails

- Never fabricate metrics for protocols marked unverified or Stage 0; preserve `null` / `unknown` distinctions returned by the observatory ("unknown is never zero").
- Keep private API keys (`IW_PRIVATE_KEY` / `sk_iw_...`) in shell environment variables only — never in prompts or committed files.
- Before funding or sending paid inference traffic through `/api/v1/private`, confirm model quote and venue selection with the user via `GET https://inference.watch/api/v1/private/models`.

## Example Prompts

- "Use inference-watch to find the cheapest verified decentralized routes for DeepSeek V4 and Claude Sonnet, highlighting which venues are Hardware TEE attested."
- "Compare `antseed`, `venice`, `chutes`, and `nearai` side by side on 24h uncached token volume and Verifiability Rosette v2 stage."
- "Check `get_market_anomalies` for any cross-venue pricing arbitrage spreads or prompt-cache outliers today."

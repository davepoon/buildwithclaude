---
name: agentapigate-realtime-web-data
category: data-and-search
description: Fetch live Google SERP, news, B2B company firmographics, ATS job listings, and e-commerce prices via AgentAPIGate's read-only Streamable HTTP MCP gateway.
---

# AgentAPIGate Real-Time Web Data

Connect Claude Code to 300+ normalized, read-only web data endpoints (SERP, news, B2B enrichment, ATS job postings, local places, and e-commerce pricing) via `https://mcp.agentapigate.ai/mcp`.

## When to Use This Skill

- Researching live Google SERP rankings, news coverage, or competitor product pricing
- Enriching B2B company domains, firmographics, and active ATS hiring signals inside coding or GTM workflows

## What This Skill Does

1. Connects Claude Code to `https://mcp.agentapigate.ai/mcp` (`streamable-http`, keyless `tools/list` discovery).
2. Executes read-only structured JSON queries (`readOnlyHint: true`) with compact payloads that save ~60% context tokens compared with raw HTML scraping.

## How to Use

### Basic Usage

```bash
claude mcp add --transport http agentapigate https://mcp.agentapigate.ai/mcp
```

## Example

**User**: "Use AgentAPIGate to pull the top 5 active remote Rust backend job postings from Greenhouse and Ashby."

**Output**:
```json
{
  "status": "ok",
  "data": [
    {
      "title": "Senior Rust Backend Engineer",
      "company": "Example Corp",
      "ats": "ashby",
      "location": "Remote"
    }
  ]
}
```

## Tips

- Always pass `limit` (e.g. `5` or `10`) on search endpoints to keep responses fast and compact.
- Free trial credits are available at `https://agentapigate.ai`, or pay per call (`$0.002` USDC on Base) via x402 without an account.

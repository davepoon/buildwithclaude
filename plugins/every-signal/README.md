# Every Signal

Connects Claude Code to the Every Signal MCP server: marketing evidence to use while writing copy, landing pages, onboarding, pricing, email or ads.

- **Server:** `https://everysignal.com/mcp/directory` (hosted, HTTP)
- **Access:** read-only, no sign-in, no API key
- **Data sent:** the tool arguments only (for example a sector name or search words). No files or code from the project.

## Tools

| Tool | What it returns |
|------|-----------------|
| `intelligence_index` | The categories in the Every Signal library |
| `list_reports` | Published teardowns: title, short answer, key facts with evidence tags, link |
| `get_report` | The public summary of one teardown by slug |
| `kb_sectors` | The sectors in the knowledge base, with record counts |
| `kb_brief` | The outline of a sector brief: hooks, offers, price points, funnels |
| `kb_playbook` | The outline of a task playbook (homepage, email campaign, paid social ads, subscription funnel, checkout, ...) |
| `kb_search` | Up to 10 knowledge-base records that match words about a product, page or market |
| `kb_benchmarks` | Measured conversion-rate bands for one funnel, per step |

Each fact carries a tag: verified, estimate, inferred or rumour.

## Install

```
/plugin install every-signal@buildwithclaude
```

## Examples

1. "Which paywall and trial patterns do subscription apps use? Cite the records."
2. "Give me the measured conversion-rate bands for a paywall funnel."
3. "Summarize the Every Signal teardown of Quince."

Link: https://everysignal.com

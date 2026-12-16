---
name: ai-crawler-robots-audit
description: "Audit any website's robots.txt, llms.txt, and sitemap.xml access rules for AI search and training crawlers (GPTBot, OAI-SearchBot, ChatGPT-User, ClaudeBot, PerplexityBot, Google-Extended) before launching SEO or GEO updates."
category: ai-agents
license: MIT
---

# AI Crawler & robots.txt Audit

Use this skill when auditing whether a website accidentally blocks AI search bots or omits machine-readable discovery files (`/robots.txt`, `/llms.txt`, `/sitemap.xml`).

## What to Check

1. **Fetch `/robots.txt` cleanly** and evaluate explicit `User-agent` blocks plus fallback `User-agent: *` rules for key AI crawlers:
   - OpenAI: `OAI-SearchBot`, `ChatGPT-User`, `GPTBot`
   - Anthropic: `ClaudeBot`, `Claude-SearchBot`, `Claude-User`
   - Perplexity: `PerplexityBot`, `Perplexity-User`
   - Google / Apple / Meta / ByteDance: `Google-Extended`, `Applebot-Extended`, `meta-externalagent`, `Bytespider`
2. **Separate search-indexing bots from training bots.** Blocking `GPTBot` or `Google-Extended` restricts training crawls, whereas blocking `OAI-SearchBot` or `PerplexityBot` can prevent live AI search retrieval.
3. **Check `/llms.txt` and `/sitemap.xml`** for HTTP 200 status, valid content types, and canonical HTTPS URLs without accidental `noindex` headers.

## Quick Verification Commands

Run the zero-dependency MIT Python 3 CLI from [Pocketaigc/ai-crawler-robots-audit](https://github.com/Pocketaigc/ai-crawler-robots-audit) to generate a repeatable JSON or Markdown audit report:

```bash
python3 -m ai_crawler_audit https://example.com --json
```

For quick ad-hoc browser checks across 22 AI crawlers without installing anything locally, use the free [MaxGrowth AI Crawler Checker](https://maxgrowth.ai/en/research/ai-crawler-checker.html).

## Output Checklist

Report the findings in a compact table:
- Domain and HTTP status for `/robots.txt`, `/llms.txt`, and `/sitemap.xml`
- Per-crawler verdict (`ALLOWED`, `DISALLOWED`, or `INHERITED *`) for search vs. training bots
- Concrete `robots.txt` diff recommendations if search bots are inadvertently blocked

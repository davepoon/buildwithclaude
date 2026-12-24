---
name: pinnfeed
category: analytics
description: Read Pinnacle prematch and live odds with no-vig fair prices, recent price drops and closing odds through the PinnFeed MCP server. Use for a sharp reference price, fair probability, steam/dropping-odds checks or closing-line value (CLV). Read-only; information, not betting advice.
requires:
  mcp: [pinnfeed]
---

# PinnFeed

Pinnacle odds for Claude via the hosted PinnFeed MCP server (`https://pinnfeed.io/mcp`, Streamable HTTP): decimal and American prices, the no-vig fair price and probability, margin and max stake on every outcome, plus the biggest recent price drops and closing odds per event. PinnFeed is independent and not affiliated with Pinnacle.

## When to Use This Skill

- The user wants Pinnacle's current price on a named event, league or sport, prematch or live
- The user wants a no-vig fair price or implied probability for a moneyline/1X2, handicap (spread) or total
- The user wants the biggest Pinnacle price drops in the last 1-60 minutes (steam, dropping odds)
- The user wants the closing odds of an event to work out closing-line value (CLV)
- Not for other sportsbooks, betting splits, player props, team totals, corners, cards or futures

## What This Skill Does

1. Calls `get_account` to read the key's plan, sports, data delay and requests used today
2. Calls `search_events` (sport + team or league text) to get the numeric event id
3. Calls `get_prematch_odds` or `get_live_odds` for prices, or `get_event` for every market of one event
4. Calls `get_drops` for price moves (`minutes` 1-60, default 15; `min_pct` default 3)
5. Calls `get_closing_odds` for closing prices (Builder plan and above)

## How to Use

Get an API key at [pinnfeed.io](https://pinnfeed.io/docs/mcp?utm_source=buildwithclaude&utm_medium=referral&utm_campaign=directory-202612). A free key (email only, no card) covers 2 sports and main markets, with data 30 seconds delayed. Paid plans are real time; the live WebSocket and closing odds start at Builder. Then connect the server once:

```bash
claude mcp add --transport http pinnfeed https://pinnfeed.io/mcp --header "Authorization: Bearer YOUR_PINNFEED_KEY"
```

### Basic Usage

```
What's Pinnacle's no-vig price on Arsenal to win this weekend, and has it moved in the last 15 minutes?
```

## Example

**User**: "Show live NBA totals on Pinnacle with the fair probability for each side"

**Output** (illustrative):
```
get_account -> plan, sports in plan, data delay
get_live_odds {sport: "basketball", market: "total", main_only: true}
-> per event: line, over/under decimal and American prices, fair price,
   fair probability, margin, max stake, updatedAt; response asOf time
```

## Tips

- Sport slugs: `soccer`, `tennis`, `basketball`, `hockey`, `american-football`, `baseball`, `mma`, `boxing`, `volleyball-handball`, `esports`, `golf`, `cricket`; `list_sports` shows which ones the key's plan includes
- `get_event` and `get_closing_odds` take the numeric `event_id` from `search_events`, not a team name or a date
- Each tool call counts as one REST request on the key's plan; on a rate-limit error, wait before retrying
- Always report the `asOf` time; on the Free plan say the prices are 30 seconds old
- An empty list can mean the event has kicked off, is outside the plan's sports or has no open market; do not say it does not exist
- Keep the key in an environment variable or the MCP config, never in chat
- Odds are for adults (18+) and for information only; never present a price or drop as a sure win
- Docs: https://pinnfeed.io/docs/mcp, REST reference https://pinnfeed.io/docs/rest

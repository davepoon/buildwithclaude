---
name: restosignals
category: research
description: Find US restaurants and bars 1-6 months before they open, scored from public liquor-license, food-permit and business filings, via the RestoSignals MCP server. Use for new-restaurant lead lists by state or city, pre-opening prospecting, or liquor-license lookups.
requires:
  mcp: [restosignals]
---

# RestoSignals

Pull US restaurants and bars that are about to open, as a scored lead list, from the hosted RestoSignals MCP server.

## When to Use This Skill

- The user wants new or soon-to-open restaurants, bars or cafés in a US state or city
- Building a prospect list for a business that sells to new restaurants (POS, beverage, equipment, insurance)
- Checking a liquor license's owner, status or expiry date
- Not for already-open restaurants, reviews or menus

## What This Skill Does

1. Calls `coverage` to see which states have data (free, no sign-in)
2. Calls `new_openings` for the state, ranked by `opening_score` (0-100)
3. Optionally calls `venue_signals` to show the filings behind a venue
4. Calls `lookup_liquor_license` for license questions (TX, CA, NY, VA, FL, OR, CO, City of Chicago)

## How to Use

Connect the server once. It uses OAuth sign-in, or an API key in the `X-API-Key` header:

```
claude mcp add --transport http restosignals https://api.restosignals.com/mcp
```

### Basic Usage

```
Which restaurants in Texas are most likely to open in the next few months?
```

## Example

**User**: "Find bars in Chicago scoring 80 or higher, with owner contact"

**Output**:
```
coverage -> IL live
new_openings {state: "IL", min_score: 80, limit: 25}
-> venues with name, address, opening_score, signal_types and a contact block
```

## Tips

- Call `coverage` first; a state that isn't listed returns an empty list, never invented venues
- Each returned lead costs 1 credit; empty results are free (100 free credits on sign-up)
- Owner contact comes from the public filings and is shown to subscribers; trial keys see `contact.locked`
- Source and docs: https://github.com/paperandbeyond23-gif/restosignals-mcp, https://restosignals.com/docs

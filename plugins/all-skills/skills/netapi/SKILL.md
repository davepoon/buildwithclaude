---
name: netapi
category: security
description: Check domains and IPs against NetAPI's compromised lists, search newly registered domains by keyword, and get Top 1M ranks and TLD, registrar and DNS provider figures through the NetAPI JSON API, free without a key
---

# NetAPI

NetAPI (https://netapi.com/) tracks the registered domains of more than 1,500 zones and publishes data built from them:
a list of compromised domains (malware and botnet domains, including those now held by sinkholes, found by NetAPI's
own detection, and domains tied to confirmed phishing), a list of IP addresses that attacked NetAPI's own honeypot
sensors, the daily lists of newly registered domains, zone statistics and the NetAPI Top 1M popularity ranking. This
skill answers domain and IP questions with curl calls to NetAPI's JSON API. The canonical copy is on ClawHub:
https://clawhub.ai/slavaolesik/skills/netapi

## When to Use This Skill

- The user asks whether a domain, host name, URL or IP address is known as malicious or compromised, or wants to
  enrich indicators from logs, alerts or emails
- The user wants domains registered in the last days that contain a brand or keyword (lookalikes, phishing, trends)
- The user asks how popular a domain is, what the most visited sites of a country are, or how big a TLD, registrar or
  DNS provider is
- With a token: what a domain resolves to (nameservers, IP, network, registrar, dates) or which domains share an IP

Do not send private or internal names and addresses (RFC 1918, loopback, internal host names), and ask the user first
when an indicator comes from a confidential investigation.

## What This Skill Does

1. Picks the API method for the question (table below)
2. Calls `https://netapi.com/api-json/?method=<method>&<parameters>` with curl (read-only HTTPS GET)
3. Reads the JSON answer, reports the result with the source (NetAPI) and the date of the data

| Method | Parameters | Answers | Token |
|---|---|---|---|
| `compromised-check` | `value`: domain, host name, URL or IP | `listed_now`, `listed_ever`, `first_seen`, `last_seen`, `block_reason`, `threat_type` (domains), `matched_value`, `registrar`; a host is also matched by its parent domains | no |
| `search-new` | `q` (4+ characters), `days` (1-7), `tld`, `match` (`contains` or `starts`), `limit` | Domains registered in the last days whose name contains or starts with `q`, in the zones with daily lists (1,100+ TLDs) | no |
| `domain-rank` | `domain` | `in_top_1m`, `rank`, `rank_in_tld` | no |
| `top-1m` | `limit`, `offset` | A slice of the Top 1M by rank | no |
| `top-websites` | `country` (name or two-letter code) or `tld`, `limit`, `offset` | The most visited websites of a country | no |
| `tld-stats` | `tld` (`com`, `de`, ...) | Size, new and deleted domains, growth, abuse rate, registry, RDAP server | no |
| `zones` | `min_domains`, `cctld` (`1` or `0`) | Every tracked TLD with its figures | no |
| `registrar-info` | `q`: registrar name, brand or id | Size, rank and abuse rate of a registrar | no |
| `dns-provider-info` | `q`: provider name, alias or nameserver root | Domains, market share and trend of a DNS provider | no |
| `lookup-domain` | `domain` | Nameservers and DNS provider, host name, IP with country and network, registration and expiry dates, registrar, Top 1M rank | yes |
| `lookup-ip` | `ip` (IPv4), `limit` (up to 100), `page` | Domains hosted on the address, with the network and country | yes |
| `me` | none | Plan and limits of the token | yes |

## How to Use

### Basic Usage

```bash
curl -s -G "https://netapi.com/api-json/" --data-urlencode "method=compromised-check" --data-urlencode "value=https://login.example.com/path"
```

With a token from a free NetAPI account, send it from the environment, never as a literal:

```bash
curl -s -H "Authorization: Bearer $NETAPI_TOKEN" "https://netapi.com/api-json/?method=lookup-domain&domain=example.com"
```

### Reading the answers

- `listed_now: true` means the indicator is on the current list (seen in the last 48 hours); `listed_ever: true` with
  `listed_now: false` means an older listing, so give `last_seen`
- `listed_ever: false` means the lists never held it, which is not proof that the indicator is safe
- Errors come back as `{"error": {"code": "...", "message": "..."}}` with an HTTP status: 400 invalid input, 401 a
  missing or wrong token, 404 an unknown zone or name, 429 a limit reached (wait for `Retry-After`); report the message

## Example

**User**: "Were any domains with 'paypal' in the name registered in the last two days?"

```bash
curl -s "https://netapi.com/api-json/?method=search-new&q=paypal&days=2&limit=50"
```

**Output**:
```
{"query": "paypal", "match": "contains", "days": 2, "since": "2026-12-20", "results": [{"domain": "mepaypal.online", "tld": "online", "added_on": "2026-12-20"}, ...], "count": ...}
```

Report the matching domains with their registration day and suggest checking each with `compromised-check`.

## Tips

- Without a token, per IP: 30 requests a minute and 1,000 a day for the checks, the rank and `zones`; 10 a minute and
  200 a day for `top-1m` and `top-websites`; 10 a minute and 20 a day for the TLD, registrar and DNS provider
  statistics; 6 a minute and 50 a day for `search-new`. A free account raises them and adds the two lookups (50 a day)
- In batches, deduplicate first and pace the calls (one every 2 seconds stays under the per-minute limit)
- The IP list holds IPv4 addresses only; `search-new` covers the zones that publish daily lists
- Every call is a read-only GET to `netapi.com`: nothing is installed, no local file is read or written, and the token
  is sent only in the `Authorization` header

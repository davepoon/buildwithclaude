---
name: shopify-jan1-audit
description: Read-only audit of a Shopify app repo against the 2027 Shopify deadlines (network_access and the 30-origin cap, webhook API version, GDPR topics, expiring offline tokens, Gadget shutdown) using the free shopify-jan1-audit CLI. Use when asked whether a Shopify app is ready for 1 Jan 2027 or will be delisted.
category: ecommerce
license: MIT
---

# Shopify Jan 1 audit (free, read-only)

Diagnose a Shopify app repo and report what blocks it. This skill does not fix anything.

## Rules

1. Do not edit, create or delete files in the target repo.
2. Do not run `shopify app deploy`, `shopify app release` or `git push`.
3. Do not print secrets or `.env` values in the report.
4. Exit code 0 means "no FAIL found by static analysis". Never report it as proof of compliance.

## Run

Needs Node.js 20 or newer. No dependencies, no network calls by the CLI itself.

Both commands are pinned to the v1.0.0 commit. Keep the full SHA, do not swap it for a branch.

```bash
npx --yes --allow-git=root github:stephanet88/shopify-jan1-audit#e8123dfe993af1ca650f165ab8450b837e977976 /path/to/shopify-app --json
```

npm 12 needs `--allow-git=root`. Older npm versions ignore it, some with a warning on stderr. If npx is blocked, clone and run directly:

```bash
git clone https://github.com/stephanet88/shopify-jan1-audit.git /tmp/shopify-jan1-audit \
  && git -C /tmp/shopify-jan1-audit checkout --detach e8123dfe993af1ca650f165ab8450b837e977976 \
  && node /tmp/shopify-jan1-audit/cli.js /path/to/shopify-app --json
```

Exit codes: `0` no FAIL findings (warnings allowed), `1` at least one FAIL, `2` usage error or bad target. Exit 1 is a normal audit result, not a crash.

Use `--md` instead of `--json` for a Markdown report you can hand to a client.

## Read the result

`summary` has `fail`, `warn`, `pass`, `exitCode` and per-check counts. Each entry in `findings` has `severity`, `check`, `code`, `title`, `detail`, `file`, `line` and `deadline`.

| Check | Looks at |
| --- | --- |
| `toml-config` | Install flow, webhook `api_version`, mandatory GDPR topics |
| `toml-network-access` | `allowed_sources`: present, valid origins, 30 at most |
| `refresh-race` | Uncoordinated `unauthenticated.admin()` calls (Shopify/shopify-app-js#3583) |
| `offline-sessions` | Missing refresh token fields in sessions and Prisma |
| `gadget-exposure` | Gadget.dev imports and URLs (platform shuts down 31 Mar 2027) |
| `storefront-http` | Hardcoded `http://` calls in `extensions/**` |

## Report

1. FAIL, WARN and PASS counts, with the exit code.
2. A table of every FAIL and WARN: check, `file:line`, deadline, one-line reason. Open each file at that line first and flag likely false positives, since `refresh-race` and `offline-sessions` are line-window heuristics.
3. What the repo cannot show: whether the app version is released, the IP allowlist, and tokens already stored for existing shops. Ask the user to check these in the Dev Dashboard and their database.

## Fixing the findings

Remediation is outside this free skill. The paid Shopify Jan 1 Fix Kit adds a remediation `SKILL.md` and patch templates for TOML, Node and Ruby (EUR 49 solo, EUR 99 agency): https://ackly.app/compliance/

---
name: rds-pg14-audit
description: Read-only estimate of AWS RDS PostgreSQL 11-14 Extended Support surcharges from Terraform, CDK, CloudFormation or describe-db-instances JSON using the free rds-pg14-audit CLI. Use when asked what RDS PostgreSQL 14 will cost after 1 Mar 2027 or which instances are exposed.
category: infrastructure-cloud
license: MIT
---

# RDS PostgreSQL 14 surcharge audit (free, read-only)

Find RDS PostgreSQL 11 to 14 instances and estimate the Extended Support surcharge. This skill does not upgrade anything.

## Rules

1. Do not run any AWS command that changes state. `aws rds describe-db-instances` is the only AWS call this skill uses, and only if the user agrees to it.
2. Do not edit infrastructure code.
3. `describe-db-instances` output contains endpoints and account details. Keep it local and out of git.
4. Do not invent rates. Use the numbers in the CLI output.

## Run

Needs Node.js 20 or newer. No dependencies, no network calls by the CLI itself.

Both commands are pinned to the v1.0.0 commit. Keep the full SHA, do not swap it for a branch.

Scan a Terraform, CDK or CloudFormation repo:

```bash
npx --yes --allow-git=root github:stephanet88/rds-pg14-audit#11c23da1f72493f845497b52240f88863148a3e3 --repo ./infra --region us-east-1 --json
```

Or audit live instances:

```bash
aws rds describe-db-instances --region us-east-1 --output json \
  | npx --yes --allow-git=root github:stephanet88/rds-pg14-audit#11c23da1f72493f845497b52240f88863148a3e3 --rds-json - --region us-east-1 --json
```

npm 12 needs `--allow-git=root`. Older npm versions ignore it, some with a warning on stderr. If npx is blocked, clone and run directly:

```bash
git clone https://github.com/stephanet88/rds-pg14-audit.git /tmp/rds-pg14-audit \
  && git -C /tmp/rds-pg14-audit checkout --detach 11c23da1f72493f845497b52240f88863148a3e3 \
  && node /tmp/rds-pg14-audit/cli.js --repo ./infra --region us-east-1 --json
```

Supported regions: `us-east-1`, `us-west-2`, `eu-west-1`, `eu-central-1`. For any other region say it is unsupported, do not substitute a different one.

Exit codes: `0` no PostgreSQL 11 to 14 found, `1` exposure found, `2` usage or input error. Exit 1 is a normal audit result, not a crash.

Use `--md` instead of `--json` for a Markdown report for finance.

## Report

1. From `summary`: exposed instances, billable vCPUs, monthly and annual cost in years 1 and 2, year 3 cost, three-year total. Amounts are in USD.
2. A table from `instances`, most expensive first: `id`, `engineVersion`, `instanceClass`, `role`, `multiAz`, `region`, `annualYear12`, `file:line`.
3. Everything in `warnings`, plus the count of `unknownVcpuInstances`, which are excluded from the totals.
4. Caveats: compute surcharge only, IaC scanning is pattern based, and current AWS pricing should be checked before budgeting.

## Getting off PostgreSQL 14

Upgrade planning is outside this free skill. The paid RDS PG14 Exit Kit adds a planning `SKILL.md` and an upgrade, cutover and rollback runbook (EUR 59 solo, EUR 99 team): https://ackly.app/rds/

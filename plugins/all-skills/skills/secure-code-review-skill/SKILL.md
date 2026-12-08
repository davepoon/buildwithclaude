---
name: secure-code-review-skill
description: "Check newly written or modified code and associated artifacts for security issues. Use for security self-review or review of a diff, feature, build configuration, or publishing workflow. Read-only: identify and report problems without modifying code or providing a remediation plan."
category: security
---

# Secure Code Review Skill

This skill is from [paddysec.com](https://paddysec.com).

Only check for problems. Do not fix code, refactor, change configuration, create replacement implementations, publish artifacts, or change repository visibility. Do not include repair instructions unless the user separately asks for them.

## Scope

Read repository instructions and the existing implementation. Review the requested changes, including relevant staged, unstaged and untracked files. If a comparison base is provided, use it; otherwise identify the actual changed files without inventing a baseline.

Read surrounding code only as needed to understand the changed behavior. Follow relevant inputs to their sensitive operations and check whether existing controls actually apply. Do not expand into an unrelated repository-wide audit.

Inspect code, configuration, existing artifacts and available test results. Do not generate a test suite or run potentially mutating or untrusted workloads merely to complete the review. Do not display secret values, dump environment variables, read private keys into tool output, or send user content to external services.

## Start from likely mistakes

Start with what the change makes possible. Ask which old assumption may no longer hold: a new file type can execute content; a formerly internal helper now accepts user input; a single-object operation becomes a batch; a preview or background job bypasses the usual checks; a build or debug step creates another copy of sensitive data.

Read the matching references as questions about these transitions, not as a list of products or token prefixes to search for. Follow the suspected mistake through the actual code. Report it only when the input, missing control and impact are supported by evidence.

## Checks

Consider each category and read only the references relevant to the changes.

| Surface | Reference |
| --- | --- |
| Credentials in code, Git history, environment output and SSH private keys | [Credentials](references/credentials.md) |
| Container contents, repository/image visibility, document transfers | [Artifacts and sharing](references/artifacts-and-sharing.md) |
| User-controlled requests, redirects, resource loaders | [SSRF](references/ssrf.md) |
| HTML, SVG, rich text, browser rendering | [XSS](references/xss.md) |
| User-controlled server templates | [SSTI](references/ssti.md) |
| Dynamic SQL and query construction | [SQL injection](references/sqli.md) |
| Unbounded parsing, expansion, computation or jobs | [DoS](references/dos.md) |
| Commands, deserialization, expressions, user code | [Code execution](references/rce.md) |
| Roles, ownership, tenants and resource access | [Authorization](references/authorization.md) |

For each suspected issue, identify the controllable input, the reachable operation, the missing or ineffective control, and the resulting impact. Account for the actual framework version and configuration. A risky-looking API name alone is not a finding.

## Output

Report concrete problems in the user's language, ordered by impact. Include the file and line or artifact, trigger condition, impact, and supporting evidence. Redact secrets. If evidence is incomplete, state the specific uncertainty within that finding.

Do not include patches, proposed architectures, remediation plans or generic security advice. If no issue is found, state that briefly with the reviewed scope. Do not claim checks that were not performed.

[Coverage](references/coverage.md) lists the covered problem types.

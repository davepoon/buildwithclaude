---
name: change-safety
category: development-code
description: Audit a production change before it lands — run deterministic risk checks on Kubernetes manifests/config diffs, classify risk, estimate blast radius, and verify the rollback plan is concrete. Use before any prod deploy, manifest apply, Helm/Argo CD sync, config push, scaling change, or RBAC/network-policy edit, and when reviewing a PR that touches manifests. Triggers include "deploy this", "apply this manifest", "push this config", "is this change safe", "review this diff for prod".
---

# Change safety

Most production incidents are caused by changes, and most change-caused
incidents were visible in the diff: a selector that no longer matches,
a probe deleted to "fix" flapping, `maxUnavailable: 100%`, a ConfigMap
key removed while a consumer still reads it. This skill makes the agent
check the diff mechanically before anything touches prod, then gate on
the result. No vibes. Run the scripts, read the JSON, act on the gate.

Scripts are Python 3 stdlib only, deterministic, JSON out, no cluster
access and no network. Paths below are relative to this skill directory.

## Workflow

### 1. Get before/after manifests, not just a diff

Render both sides the way prod will see them:

```bash
# Helm
helm template <release> <chart> -f values.yaml > /tmp/after.yaml
helm get manifest <release> -n <ns> > /tmp/before.yaml
# Kustomize / GitOps repo
kubectl kustomize overlays/prod > /tmp/after.yaml   # and the same at the base commit
# Plain manifests: the files at the base commit vs the working tree
```

If all you have is a patch, `risk_check.py --diff` works but is weaker
(line heuristics, no semantics). Say so in your report and prefer
manifests whenever they can be rendered. Diff mode also checks GitHub
Actions workflow edits in the patch (write permissions, pwn-request
checkout, script injection, self-hosted runners on public triggers,
tag-pinned actions) — run it on any PR that touches
`.github/workflows/`, not just manifests.

### 2. Run the risk check

```bash
python3 scripts/risk_check.py --before /tmp/before.yaml --after /tmp/after.yaml
# directories work too; exit 2 with --fail-on high for CI gating
python3 scripts/risk_check.py --before manifests/before --after manifests/after --fail-on high
```

Output: `risk_level` (low/medium/high/critical), `gate`, `findings`
(each: rule, severity, resource, evidence, message, remediation), and
`blast_radius` (resources touched, namespaces, kinds, replicas
before/after, stateful or not). For CI/code-scanning consumers,
`--format sarif` emits the same findings as SARIF 2.1.0 instead.

### 3. Verify the rollback plan

Write the plan down (what, previous version, revert command, trigger,
verification, owner), then check it mechanically:

```bash
python3 scripts/rollback_check.py change-plan.md --before /tmp/before.yaml --after /tmp/after.yaml
```

A plan that says "rollback if needed" fails. The check requires: a
named previous version (exact tag/digest/commit), a copy-pasteable
revert command, data-migration reversibility addressed, config and
code separated, verification after rollback, a time estimate, a
rollback trigger, and an owner.

### 4. Gate on the result

| Risk | Gate | What you do |
|---|---|---|
| low | proceed | Ship. Still canary if the platform supports it. |
| medium | proceed-with-verification | Ship only with the verification step named: which signal, what threshold, how long you watch. |
| high | human-approval-required | Stop. Present findings + blast radius + rollback plan to a human. Do not apply. |
| critical | stop-human-approval-required | Stop. At least one finding can take the service down or widen access by itself. A human must explicitly accept each critical finding, by name, before proceeding. |

Rollback verdict `not-ready` blocks shipping at any risk level above
low. Fix the plan first; that is usually a five-minute edit.

### 5. Report in this shape

```
Change: <what, from X to Y>
Risk: <level> (<gate>) — <n> findings, worst: <rule> on <resource>
Blast radius: <resources, namespaces, replicas before -> after, stateful?>
Findings: <severity-ordered, evidence line each; do not paraphrase away the evidence>
Rollback: <verdict> — previous <version>, revert: <command>, trigger: <signal/threshold>
Decision needed: <none / approve high findings / accept critical finding X>
```

## Rules of the road

- **Config is a deploy.** A ConfigMap value, an env var, a feature flag
  and a threshold all ship with the same checks and the same canary as
  code. Never push config and code in the same change: two suspects,
  one incident, no way to tell which one did it.
- **Read the whole diff.** "One line changed" is a claim. The scripts
  check semantics; you still read every changed line, because the
  scripts do not know what the values *mean* (a timeout of 2000 -> 20
  parses fine).
- **Scope the blast radius before you widen it.** One namespace, one
  replica set, one region, a canary slice — then expand. A global
  change on the first push is a global deploy.
- **The revert is one command, runnable by the on-call without you.**
  If reverting needs the author, a meeting, or a rebuild, the change
  is not ready. Test the failure path: a rollback that has never been
  run is a hypothesis.
- **Stateful changes are a different sport.** PVC, StatefulSet,
  schema and data changes do not roll back with the code. Expand/
  contract migrations, tested down-migrations, or a backup restore
  with a stated data-loss window — pick one and write it down.
- **Deletion is a change.** Removing a PDB, NetworkPolicy, probe,
  limit, key or env var removes a protection or a contract. The
  scripts flag these; treat each as guilty until a consumer search
  proves it unused.

## Red lines

- Never apply a high/critical change on your own authority. Present
  and wait.
- Never silence a finding by editing the checker, lowering
  `--fail-on`, or re-rendering manifests until the finding disappears.
  Fix the change, or get a human to accept the finding by name.
- Never print Secret values in a report. The scripts emit key names
  only; keep it that way.
- A clean run is not proof of safety. It proves the known killers are
  absent. Semantic errors (wrong cluster, wrong threshold, wrong
  upstream) still need a human read and a canary.

## Examples

`examples/` contains three before/after pairs and two change plans:

- `a-safe-image-bump/` — pinned tag bump, probes/limits intact -> low.
- `b-dangerous-change/` — replicas to 0, `latest`, probes and limits
  removed, PDB + NetworkPolicy deleted, wildcard RBAC, ConfigMap key
  and env var removed -> critical.
- `c-selector-break/` — selector/label rename that orphans the Service
  -> critical, even though every file looks reasonable alone.
- `change-plan-good.md` -> ready; `change-plan-bad.md` -> not-ready.

Rule-by-rule rationale: `references/risk-rules.md`.

#!/usr/bin/env python3
"""Deterministic rollback-plan completeness check. Stdlib only, JSON out.

Usage:
  rollback_check.py <plan.md|plan.json> [--manifests <file-or-dir>]
                    [--before <path>] [--after <path>] [--strict]

Verdict: ready / ready-with-warnings / not-ready.
Exit codes: 0 = analysed, 2 = not-ready under --strict, 1 = input error.
A plan that says "rollback if needed" has no rollback plan. This checks
for the concrete pieces: a named previous version, a revert command,
data-migration reversibility, config/code separation, post-rollback
verification, a time estimate, a rollback trigger, and an owner.
"""

import argparse
import json
import os
import re
import sys


def _flatten_json(obj, prefix=""):
    lines = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            lines.extend(_flatten_json(v, "%s%s: " % (prefix, k)))
    elif isinstance(obj, list):
        for v in obj:
            lines.extend(_flatten_json(v, prefix))
    elif obj is not None:
        lines.append("%s%s" % (prefix, obj))
    return lines


def load_plan(path):
    if path == "-":
        text = sys.stdin.read()
        name = "<stdin>"
    else:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        name = path
    stripped = text.strip()
    if stripped.startswith(("{", "[")):
        try:
            return name, "\n".join(_flatten_json(json.loads(stripped)))
        except json.JSONDecodeError:
            pass
    return name, text


def scan_manifests(paths):
    """Text-scan manifests for signals that raise the rollback bar."""
    signals = {"stateful": False, "migration": False, "kinds": set(), "images": set()}
    files = []
    for path in paths:
        if os.path.isdir(path):
            for root, dirs, names in os.walk(path):
                dirs.sort()
                files.extend(
                    os.path.join(root, n)
                    for n in sorted(names)
                    if n.endswith((".yaml", ".yml", ".json"))
                )
        elif os.path.isfile(path):
            files.append(path)
        else:
            raise OSError("no such file or directory: %s" % path)
    for f in files:
        with open(f, encoding="utf-8") as fh:
            text = fh.read()
        for m in re.finditer(r"kind:\s*([A-Za-z]+)", text):
            signals["kinds"].add(m.group(1))
        for m in re.finditer(r"image:\s*(\S+)", text):
            signals["images"].add(m.group(1).strip("\"'"))
        if re.search(r"kind:\s*(StatefulSet|PersistentVolumeClaim)", text):
            signals["stateful"] = True
        if re.search(r"(?i)migrat|schema|alembic|flyway|liquibase", text):
            signals["migration"] = True
    return signals


class Checks:
    def __init__(self):
        self.items = []

    def add(self, check, status, evidence, remediation):
        # status: pass | warn | fail
        self.items.append(
            {
                "check": check,
                "status": status,
                "evidence": evidence,
                "remediation": remediation,
            }
        )


def _search(patterns, text):
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE | re.MULTILINE)
        if m:
            line = text[
                max(0, text.rfind("\n", 0, m.start()) + 1) : text.find("\n", m.start())
                if "\n" in text[m.start() :]
                else len(text)
            ]
            return m.group(0).strip(), line.strip()[:200]
    return None, None


CONCRETE_VERSION = [
    r"\b[\w./-]+:(?:v?\d+\.\d+(?:\.\d+)?(?:[-+][\w.]+)?)\b",  # image:1.4.2
    r"@sha256:[0-9a-f]{16,}",  # digest
    r"\bv?\d+\.\d+\.\d+\b",  # semver
    r"\b(?:commit|sha|revision|rev)\s*[:#]?\s*[0-9a-f]{7,40}\b",
    r"\b[0-9a-f]{40}\b",  # full sha
    r"helm[^\n]*--version\s+\S+|revision\s+\d+\b",
]
REVERT_COMMAND = [
    r"kubectl\s+rollout\s+undo[^\n]*",
    r"kubectl\s+apply\s+-f\s+\S+",
    r"kubectl\s+set\s+image[^\n]*",
    r"helm\s+rollback\s+\S+(?:\s+\d+)?",
    r"argocd\s+app\s+rollback\s+\S+",
    r"flux\s+(?:reconcile|suspend|resume)[^\n]*",
    r"git\s+revert\s+\S+",
    r"revert\s+(?:the\s+)?(?:PR|pull request|merge commit)\s*#?\d*",
    r"docker\s+service\s+update\s+--rollback",
    r"(?:restore|redeploy|roll ?back to)\s+\S*(?:v?\d+\.\d+|sha256:)[^\n]*",
]


def check_plan(text, signals):
    C = Checks()
    low = text.lower()
    has_rollback_word = bool(re.search(r"roll ?back|revert|undo", low))

    # 1. Named previous version -------------------------------------------
    hit, line = _search(CONCRETE_VERSION, text)
    vague = bool(
        re.search(
            r"previous (?:version|release|image|tag)|"
            r"prior version|last known good",
            low,
        )
    )
    if hit and (
        vague
        or has_rollback_word
        or re.search(r"(?i)previous|prior|current|from|to\b", line or "")
    ):
        C.add(
            "previous-version-named",
            "pass",
            line,
            "Keep the previous version pinned in the plan.",
        )
    elif hit:
        C.add(
            "previous-version-named",
            "warn",
            line,
            "A concrete version appears, but the plan never says it is "
            "the rollback target. Name it as such.",
        )
    elif vague:
        C.add(
            "previous-version-named",
            "fail",
            "plan says 'previous version' without naming it",
            "Name the exact previous image tag/digest, chart version, "
            "or commit. 'Previous' is unfindable at 3am.",
        )
    else:
        C.add(
            "previous-version-named",
            "fail",
            "no previous version named",
            "Name the exact previous image tag/digest, chart version, "
            "or commit you would return to.",
        )

    # 2. Concrete revert command/step --------------------------------------
    hit, line = _search(REVERT_COMMAND, text)
    if hit:
        C.add(
            "revert-command",
            "pass",
            line,
            "Keep the revert to one copy-pasteable command.",
        )
    elif has_rollback_word:
        C.add(
            "revert-command",
            "fail",
            "rollback is mentioned but no concrete command/step is given",
            "Write the exact command (e.g. kubectl rollout undo "
            "deployment/<name> -n <ns>, helm rollback <release> <rev>, "
            "argocd app rollback <app>) so the on-call can paste it.",
        )
    else:
        C.add(
            "revert-command",
            "fail",
            "no rollback/revert step at all",
            "Add a rollback section with the exact revert command.",
        )

    # 3. Data-migration reversibility --------------------------------------
    explicit_none = bool(
        re.search(
            r"(?i)no (?:data )?(?:migration|schema change|database change)|"
            r"stateless|no persistent data",
            text,
        )
    )
    # "No data migration" must not itself count as a migration signal.
    signal_text = re.sub(
        r"(?i)no (?:data )?(?:migration|schema change|database change)|"
        r"stateless|no persistent data",
        "",
        text,
    )
    migration_signal = (
        signals["migration"]
        or signals["stateful"]
        or bool(
            re.search(
                r"(?i)\bmigrat\w*|schema change|alter table|drop (?:table|column)|"
                r"backfill|data (?:change|migration)|database change",
                signal_text,
            )
        )
    )
    reversible = _search(
        [
            r"(?i)backward[- ]compatible|expand[- ](?:and[- ])?contract|"
            r"reversible|down[- ]migration|rollback (?:the )?migration|"
            r"restore (?:from )?backup|point[- ]in[- ]time|"
            r"old code (?:can|works|runs) (?:with|against) (?:the )?new schema|"
            r"dual[- ]write|additive (?:only|migration|schema)",
        ],
        text,
    )[0]
    if explicit_none and not migration_signal:
        C.add(
            "data-migration-reversibility",
            "pass",
            "plan states no data migration / stateless",
            "Re-confirm if the change grows a schema change.",
        )
    elif migration_signal and reversible:
        C.add(
            "data-migration-reversibility",
            "pass",
            reversible,
            "Test the down path, not just the up path.",
        )
    elif migration_signal:
        C.add(
            "data-migration-reversibility",
            "fail",
            "migration/stateful signal present, reversibility not addressed",
            "State how data/schema returns to the old shape: backward-"
            "compatible (expand/contract) migration, a tested down-"
            "migration, or a backup restore with its data-loss window. "
            "Code rollback does not undo a schema change.",
        )
    else:
        C.add(
            "data-migration-reversibility",
            "warn",
            "no migration mentioned either way",
            "Say explicitly whether this change touches data/schema. "
            "Silence reads as 'not considered'.",
        )

    # 4. Config vs code separated ------------------------------------------
    config_signal = bool(
        re.search(
            r"(?i)configmap|secret|config (?:change|value|push)|feature flag|"
            r"env(?:ironment)? var",
            text,
        )
    )
    code_signal = bool(
        re.search(r"(?i)image|deploy|release|binary|code change|new version", text)
    )
    separated = _search(
        [
            r"(?i)separately|separate (?:change|deploy|push|pr)|"
            r"not (?:in the same|together)|one change at a time|"
            r"config (?:first|after)|code (?:first|after)|"
            r"no config change|config unchanged|code unchanged|"
            r"only (?:config|code|the image|the tag)",
        ],
        text,
    )[0]
    if separated:
        C.add(
            "config-code-separated",
            "pass",
            separated,
            "One suspect at a time when something breaks.",
        )
    elif config_signal and code_signal:
        C.add(
            "config-code-separated",
            "fail",
            "plan changes both config and code/image with no separation",
            "Ship config and code as separate changes with verification "
            "between them, or state the order and why together is safe.",
        )
    else:
        C.add(
            "config-code-separated",
            "pass",
            "only one of config/code appears to change",
            "Keep it that way; note it explicitly in the plan.",
        )

    # 5. Verification after rollback ---------------------------------------
    verify_after = _search(
        [
            r"(?i)(?:after|post)[- ]?(?:rollback|revert)[^\n]{0,120}"
            r"(?:verif|check|confirm|watch|monitor|smoke|health|error rate)",
            r"(?i)(?:verif|confirm|check)[^\n]{0,120}"
            r"(?:rollback|revert|previous version|old version)",
            r"(?i)rollback[^\n]{0,80}(?:then|and)[^\n]{0,80}"
            r"(?:verif|check|confirm|watch|smoke)",
        ],
        text,
    )[0]
    any_verify = bool(
        re.search(
            r"(?i)verif|smoke test|health ?check|error rate|dashboard|monitor", text
        )
    )
    if verify_after:
        C.add(
            "verification-after-rollback",
            "pass",
            verify_after,
            "Name the signal and the threshold that means 'recovered'.",
        )
    elif any_verify:
        C.add(
            "verification-after-rollback",
            "warn",
            "verification is mentioned, but not after a rollback",
            "Add the post-rollback check: which signal, what value "
            "means recovered, how long you watch it.",
        )
    else:
        C.add(
            "verification-after-rollback",
            "fail",
            "no verification step",
            "Add how you will confirm recovery after rollback "
            "(smoke test, error rate, key dashboard) and for how long.",
        )

    # 6. Time estimate ------------------------------------------------------
    time_hit = _search(
        [
            r"(?i)(?:rollback|revert) (?:time|duration|eta)[^\n]*",
            r"(?i)rto\s*[:=][^\n]*",
            r"(?i)(?:rollback|revert)[^\n]{0,60}?"
            r"(\d+(?:\.\d+)?\s*(?:s|sec|seconds?|m|min|minutes?|h|hours?))\b",
            r"(?i)(\d+(?:\.\d+)?\s*(?:min|minutes?|hours?))\s*(?:to\s+)?(?:roll ?back|revert)",
        ],
        text,
    )[0]
    if time_hit:
        C.add(
            "rollback-time-estimate",
            "pass",
            time_hit,
            "Rehearse it once; estimates without a rehearsal are fiction.",
        )
    else:
        C.add(
            "rollback-time-estimate",
            "warn",
            "no rollback time estimate",
            "Estimate rollback duration (command + propagation + "
            "verification). If it exceeds the error budget burn you can "
            "afford, the trigger must fire earlier.",
        )

    # 7. Rollback trigger ---------------------------------------------------
    trigger = _search(
        [
            r"(?i)roll ?back if[^\n]*",
            r"(?i)(?:error rate|latency|p9\d|saturation|5xx)[^\n]{0,60}"
            r"(?:>|above|exceeds?|over)\s*[\d.]+%?",
            r"(?i)abort (?:criteria|if)[^\n]*|trigger[^\n]*roll ?back",
        ],
        text,
    )[0]
    if trigger:
        C.add(
            "rollback-trigger",
            "pass",
            trigger,
            "Decide the trigger now, not during the incident.",
        )
    else:
        C.add(
            "rollback-trigger",
            "warn",
            "no rollback trigger defined",
            "Define the signal + threshold + window that triggers "
            "rollback (e.g. error rate > 2% for 5 minutes).",
        )

    # 8. Owner ---------------------------------------------------------------
    owner = _search(
        [
            r"(?i)owner\s*[:\-][^\n]+|responsible\s*[:\-][^\n]+|dri\s*[:\-][^\n]+",
        ],
        text,
    )[0]
    if owner:
        C.add("owner-named", "pass", owner, "One name, reachable during the window.")
    else:
        C.add(
            "owner-named",
            "warn",
            "no owner/on-call named",
            "Name who watches the change and who can call the rollback.",
        )
    return C


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Check a change plan for rollback completeness."
    )
    ap.add_argument("plan", help="change plan (.md or .json, '-' for stdin)")
    ap.add_argument(
        "--manifests",
        action="append",
        default=[],
        help="manifest file/dir to scan for stateful/migration signals",
    )
    ap.add_argument("--before", help="before manifests (scanned for signals)")
    ap.add_argument("--after", help="after manifests (scanned for signals)")
    ap.add_argument(
        "--strict", action="store_true", help="exit 2 when verdict is not-ready"
    )
    args = ap.parse_args(argv)
    try:
        name, text = load_plan(args.plan)
        paths = list(args.manifests)
        if args.before:
            paths.append(args.before)
        if args.after:
            paths.append(args.after)
        signals = scan_manifests(paths)
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 1
    C = check_plan(text, signals)
    fails = [c for c in C.items if c["status"] == "fail"]
    warns = [c for c in C.items if c["status"] == "warn"]
    verdict = "not-ready" if fails else "ready-with-warnings" if warns else "ready"
    score = (
        round(100 * sum(1 for c in C.items if c["status"] == "pass") / len(C.items))
        if C.items
        else 0
    )
    print(
        json.dumps(
            {
                "plan": name,
                "verdict": verdict,
                "score_percent": score,
                "checks": C.items,
                "findings": fails + warns,
                "manifest_signals": {
                    "kinds": sorted(signals["kinds"]),
                    "images": sorted(signals["images"]),
                    "stateful": signals["stateful"],
                    "migration": signals["migration"],
                },
            },
            indent=2,
        )
    )
    if args.strict and verdict == "not-ready":
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

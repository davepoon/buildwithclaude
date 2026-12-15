# Examples

Run from the skill root (`skills/change-safety/`):

```bash
python3 scripts/risk_check.py --before examples/a-safe-image-bump/before.yaml --after examples/a-safe-image-bump/after.yaml
python3 scripts/risk_check.py --before examples/b-dangerous-change/before.yaml --after examples/b-dangerous-change/after.yaml --fail-on high   # exits 2
python3 scripts/risk_check.py --before examples/c-selector-break/before.yaml --after examples/c-selector-break/after.yaml
python3 scripts/rollback_check.py examples/change-plan-good.md --after examples/a-safe-image-bump/after.yaml
python3 scripts/rollback_check.py examples/change-plan-bad.md --after examples/b-dangerous-change/after.yaml --strict   # exits 2
```

Expected: (a) low/proceed, (b) critical/stop, (c) critical/stop,
good plan ready, bad plan not-ready.

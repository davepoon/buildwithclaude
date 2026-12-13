# Step 2 — Code → spec Warnings (Subagent C)

1. Take the framework's resolved route listing when the stack offers one and Step 0 allowed running the app's CLI; C never asks the user. Otherwise search route, permission, and role definitions statically, including routes declared only in config.
2. Fold every action into the page that triggers it (Terms). "Other mode" means only routes that no in-scope page calls.
3. Diff pages against the Site Map, role mapping, and exclusions:
   - a page missing from the Site Map → Warning, one per user flow (not per result page or wizard step); if guidance clauses name the page, the fix is "add to Site Map", otherwise "confirm intentional exclusion — mark the page `Excluded: <reason>` (`qa-write-spec` Exclusion grammar) if so";
   - an action no page triggers → Warning;
   - default-off routes → one grouped Warning noting the default;
   - dev and debug routes → excluded unless the spec mentions them;
   - global chrome present on every page (navbar widgets, favorites) → one pseudo-seam "every page";
   - other-mode routes → one grouped Warning with an approximate count and path pattern;
   - code roles no spec role maps to → the "coverage limited" Warnings (first in the list), quoting the role→permission map.
4. A page missing from the Site Map never gets A-level findings.

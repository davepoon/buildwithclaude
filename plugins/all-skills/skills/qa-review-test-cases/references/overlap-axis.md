# Step 3 — Overlap axis (Subagent B)

Read the backlog files; use E's index only for seam identity. Compare within seam and Feature groups. Definitions:

- **Angle** — the kind of asserted outcome (functional, boundary, negative, security, performance), taken from assertions, not the Type label.
- **Arrange equivalence** — same roles, same data shape, same prior state.
- **Overlap** — checked per assert; one test case's assert set contained in another's counts.
- **Entry point** — how the user reaches a component; a render surface is not an entry point.

Rules (all Errors):
1. A Security or Performance check merged with another angle, in either direction; several OWASP categories in one test case.
2. One test case holding checks that need different Arranges, whether the angles differ or not.
3. A component reached from multiple entry points not split one test case per entry point.
4. Duplicate or subset coverage on seam + role + angle + Arrange + OWASP category (category for security test cases only, Terms).

Exemptions: parent/child journey re-checks; a control actor needed to attribute an absence check; test cases whose lead role is out of scope.

Warning: **shared-state interference** — test cases that mutate global state (settings, permissions, throttling, lockout) without a run-alone or ordering constraint, naming the test cases whose outcome they can change.

# Step 9 — closing bar

    - Every named journey has at least one Journey-level test case carrying its Journey ID (compared numerically: `J01` and `J1` are the same ID), and every named journey has also been run through the OWASP checklist (step 4), not just its inventory items.
    - Every input/auth/data surface (items AND journeys) has been checked row-by-row against the OWASP checklist (step 4). A protection enabled once in config needs one test case proving it on a representative surface, not one per surface.
    - No test case groups Security or Performance with another angle; no test case groups two angles that needed different Arrange (step 3).
    - Every Interaction-level test case on a component reached from multiple entry points is split one-test-case-per-entry-point, each carrying a matching `Feature` value (step 5).
    - Every test case carries Priority, Tier, Type, Estimated Time, Feature, Projects, and Test file, plus a filled-in Test file rules block with no `<…>` left (and Journey on each Journey-level test case that walks a named journey), and an outcome a non-technical reader would recognize as pass/fail.
    - Every test case follows step 6's baseline discipline — cleanup stated (or stated as none needed), no production data, no fragile hard-coded data, environment documented where it matters, no silently-skipped item.

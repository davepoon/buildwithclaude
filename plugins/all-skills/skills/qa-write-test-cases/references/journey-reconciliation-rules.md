# Step 2 — journey reconciliation rules

   - **Journey in the spec, marked neither `Deferred:` nor `Excluded:`** — becomes a **named journey** for the rest of these steps, unchanged.
   - **Journey marked `Deferred:`** — not a named journey: no Journey-level test case and no journey OWASP pass (step 4). List it in the Journeys note with its reason.
   - **Journey marked `Excluded:`** — treated like a `Deferred:` journey (no Journey-level test case, no journey OWASP pass), listed in the Journeys note as excluded with its reason instead of waiting on a role.
   - **Chain step not in the inventory** — only on a `Deferred:` or `Excluded:` journey, since step 0's lint rejects it elsewhere: keep the journey, and list the step as a spec gap in the Journeys note.
   - **Business goal visible in the map with no journey in the spec** — list it as a spec gap in the Journeys note; its pages still get Interaction-level test cases.

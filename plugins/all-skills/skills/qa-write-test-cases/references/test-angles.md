# Step 3 — test angles

   - **Functional** — does it do what it claims, on the happy path.
   - **Boundary** — behavior at the edges: empty, minimum, maximum, one-past-maximum, wrong type.
   - **Negative** — behavior under misuse: wrong order of steps, double-submit, back-button, expired session.
   - **Cross-cutting** — accessibility (keyboard/screen-reader reachable). A layout check across environments needs no test case of its own: every test case runs in every environment its `**Projects:**` lists — all of them unless an Environment differences entry narrows it (step 6).
   - **Security** — any item that takes input, holds auth, or moves data. Scope is fixed, not open-ended: OWASP Top 10:2025 coverage, input validation, authentication/authorization checks, data protection — run it through the OWASP checklist (step 4).
   - **Performance** — only for items the map flags as high-traffic or data-heavy; don't apply everywhere.

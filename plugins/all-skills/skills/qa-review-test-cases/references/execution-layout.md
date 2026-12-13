# Execution layout: step table and return formats

| Step | Runs in | Why |
|---|---|---|
| 0 — locate inputs, fail fast, lint the spec, check the Playwright config, map roles, declare unverifiable, ask about the app CLI, create the scratch folder | **Main** | Bad input must fail before any subagent spawns; role mapping feeds every subagent. |
| 1.1 — split qa-spec.md into clauses, tags, exclusions | **Main** | Cheap, and every subagent prompt needs it. |
| 1.2 — test case index | **Subagent E (fresh)** | Reads the whole backlog once; one shared mapping for A, B, F. Above ~60k tokens of backlog, one E per batch and Main concatenates the parts; a batch is a group of test case `.md` files made of whole todo.md Feature groups, each under ~60k tokens (a larger Feature group is a batch of its own). |
| 1.3 — seam → code resolution, and code → spec Warnings (Step 2) | **Subagent C (fresh, parallel with E)** | One owner for the page/action definition: C builds the route-to-page map, resolves each seam to its entry points, and reports pages and roles the spec lacks. A receives only the in-scope slice of the map. |
| Area assignment | **Main** | Groups seams for A using E's index and C's map. |
| 1.4–1.9 — Coverage per seam, OWASP per seam | **Subagents A (fresh, one per area)** | Heavy code reading; one area per subagent keeps each context small. |
| Cross-cutting clauses, OWASP per journey, tier check | **Subagent F (fresh)** | Concerns spanning seams or journeys get one owner. |
| 3 — Overlap axis | **Subagent B (fresh)** | Reads the backlog files plus E's index; no code, no spec prose. Above ~60k tokens of backlog, one B per batch (as for E), each reaching other files through E's index and grep. |
| Dedup pass, scope-creep confirmation | **Main** | After A and F return: merge duplicate findings and Product smells within the Coverage axis; confirm E's scope-creep candidates. |
| Verification of the high-stakes findings above confidence 4: Blockers, EXPECTATION WRONG, Security findings, CONFIG / PROJECTS / TEST FILE MISMATCH | **Subagents D (fresh, batches)** | Independent re-check where a wrong finding costs most (Step 4). |
| 5 — report | **Main** | Aggregate per axis, apply D's verdicts, levels, and confidences, label every other finding "not re-verified"; write the report file. |

**Return formats** (the scratch file's content; every finding and Product smell in the form of `references/finding-format.md`):
- **E** — the test case index, one table row per test case: ID | Title | seam(s)×role(s) | lead/helper per role | attributes, verbatim | OWASP category (by substance, or —). Then its Errors and Warnings, and the scope-creep candidates.
- **C** — the route map, one table row per seam or sub-seam: seam | entry points (page handler, then every action it triggers) | note (served by another seam's handler, split into sub-seams, or "seam has no code" with its Error ID). Then its Warnings (Step 2), coverage-limited ones first.
- **A** — one `### <seam ID> <path>` section per seam or sub-seam of its area: behaviors, one row each: behavior | role(s) | quote | covering test cases or "none"; clauses: clause ID | covering test cases or uncovered part; depth per in-scope role and the seam's rating (Step 1.8); edge cases: edge case | applies (or reason not) | covering test cases; untraced dependencies; findings and Product smells. After the seams, its OWASP table: one row per seam, in the report's OWASP applicability shape (`references/report-template.md`).
- **F** — clauses: clause ID | covering test cases or uncovered part, Cross-cutting layout clauses covered by environment projects marked so; its OWASP table: one row per named journey, in the report's OWASP applicability shape; tier check: one line per journey in the report's Journeys shape, or the "not checkable" line; then its findings and Product smells.
- **B** — one Overlap finding per test case pair, citing the rule and quoting both test cases' asserts; then its shared-state interference Warnings.

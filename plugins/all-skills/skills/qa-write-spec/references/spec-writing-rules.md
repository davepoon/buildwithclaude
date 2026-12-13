   **Exclusion grammar.** The user marks a page, journey, or cross-cutting check as out of scope with `Excluded: <reason>`, in any of these places: inline at the end of its exact Site Map page line (not a `...` line), as a line right under its Per-page test guidance or Journeys heading, or at the start of its cross-cutting check line (`- Excluded: <reason> — <check>`). This skill never writes `Excluded:` itself, and keeps every existing `Excluded:` line when extending the spec. `qa-write-test-cases` and `qa-review-test-cases` leave excluded items out.

   When extending an existing spec:
   - Move each newly crawled role from "Roles not crawled" to "Roles crawled" in the header.
   - Drop the header warning of each cause now resolved (e.g. the role's crawl warning).
   - Remove a journey's `Deferred:` line once its reason is resolved.
   - Split a shared Per-page test guidance entry into per-role subsections when step 3 finds that it differs by role, and add the matching Role differences entry.
   - Keep every existing journey ID; give each new journey the number after the highest existing one.
   - Keep the `Environments:` line unless the user changed it in step 1.
   - Add Environment differences entries for a newly crawled breakpoint, and each added environment to its breakpoint's entries; add the section to a spec that lacks it.
   - Drop removed environments from Environment differences entries, and an entry itself when none of its environments remain.

   After a re-run, recommend the user run `qa-write-test-cases` to bring the backlog in line with the updated spec.

   **Header warnings.** Right under the `Environments:` line, write one `> ⚠️ **<what>:** <why>. <what is missing because of it>.` line for each way this crawl covers less than the full product, so the reader sees it before the Site Map. Cases, each with its own line:
   - a role under Roles not crawled (reason: no credentials, login failed) — name the journeys deferred for it;
   - a role × breakpoint crawl the user stopped at the 200-page check — name the role, the breakpoint and the page count;
   - a page skipped because it dropped the session (step 2) — name the page and the role;
   - a breakpoint the user declined to re-crawl while extending the spec — name it and the roles whose map for it is older.

   Warnings about one entry stay on that entry — a `Deferred:` line under its journey, an `Excluded:` marker — and are not repeated here. Keep `Roles not crawled:` in the header line too: later skills read it. Write no section when nothing applies; on a re-run, drop each line whose cause is resolved. Separate consecutive lines with a bare `>` line, so each warning renders as its own paragraph. The lines are plain blockquotes: the lint ignores them.

   Only the Site Map is a code block. The other sections' examples are fenced to set them apart; write their entries as plain markdown, since the lint ignores code blocks outside the Site Map.

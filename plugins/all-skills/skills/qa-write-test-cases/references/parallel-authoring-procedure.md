# Parallel authoring procedure

The steps that need the whole backlog stay with Main alone: the exclusions check and inventory (steps 0–1), the journeys (2), the angles (3), the OWASP checklist (4), the tier ratio (5), the baseline discipline (6), the priorities (8), closing the backlog (9), and todo.md with the last gate (10). Only step 7, writing each test case, runs in parallel.

1. **Main builds a work list** after step 6 and 8: one line per test case to write, with its **ID already assigned** (Main numbers per CATEGORY after the highest existing number, and never reuses one), title, Feature, lead role, angle or OWASP category, Journey, Tier, Priority, and the qa-spec.md entries it derives from. Main cuts the list into slices, one per Feature or group of Features.
2. **Each subagent writes its slice.** Its prompt holds the slice, this skill's step 7 rules, the Playwright config gate's results (Projects, Test file, self-skip line), and the test cases folder. It writes only the `<ID>.md` files its slice names, runs `qa_tickets.py write <test-case.md>` on each, and returns the list of files written and any behavior the spec lacks, as text.
3. **A subagent never** edits qa-spec.md, the Playwright config or setup file, todo.md, or a test case outside its slice; assigns or changes an ID; or changes a Tier or Priority from the list.
4. **Main closes.** After every subagent returns, Main reads the new files, checks step 9 across all slices (journey coverage, OWASP target, tier ratio, no duplicates between slices), fixes what fails by writing or merging itself or by sending one slice back, records the returned spec gaps in todo.md's Journeys note, then does step 10 and the last gate.

Every file has one writer at a time: each test case file belongs to one subagent; qa-spec.md, the config, the setup file and todo.md belong to Main.

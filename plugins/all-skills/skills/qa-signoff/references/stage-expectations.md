# What to expect per stage (step 2c)

- **plan.** In scratch, the user answers one round of questions: base URL, roles, desktop and mobile environments, approvals. The logins land in `.env-seed` (never in chat). The crawl, spec, test cases and review then run unattended, which can take a long time. The output of the step is a list of findings to read: app defects, spec gaps, deferred journeys. In a change loop, the backlog is updated in place: test cases the change did not touch keep their tests and marks; changed ones are reset.
- **write.** One Playwright test per test case, in the chosen method. A share of the test cases comes back as `[?]` and needs a human decision: a missing credential, an ambiguous behavior or an app defect.
- **run.** The suite runs and the user reads the result: what passes, what regressed and what needs a decision.
- **With subagents chosen,** add: this agent's subagents write the tests, each in a git worktree on its own copy of the app, and this session starts them and merges each result.
- **With sequential chosen,** add: this session writes the tests itself, one test case after another.
- **With Kaizero chosen,** add: Kaizero's own Claude Code instances write the tests, each in a git worktree, and this session only hands over the fleet command and watches the progress. The run pauses once, when the write stage starts, to ask the user to start the fleet command in another terminal; the writing then continues.
- **With the pack,** add: the run ends in a test execution report with a release gate and a report folder per run (step 4).
- **Without the pack,** add: the run ends in the Playwright list output and the JSON report, and the sign-off is the user's own judgment (step 4).

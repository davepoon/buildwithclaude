# Reading a failed run

When a run shows regressions (a test that failed after it passed earlier; with the pack the report lists each one with the date it last passed), ask once, listing every regression with the date it last passed (pack only), which class each is:

| Class | Meaning | Action | Example (`TC-USR-012` expects "Saved") |
|---|---|---|---|
| `app defect` | the product no longer behaves as the test case says, and nobody wanted that | the user fixes the app | Save shows "Error" |
| `intended change` | the product no longer behaves as the test case says, on purpose | the plan stage | the team renamed it, Save shows "Stored" |
| `flaky or broken` | the product still behaves as the test case says, yet the test fails or flips between ✔ and ❌ across runs (pack: the report's Flaky subsection under Needs work); the test needs rewriting from its test case | reset its mark to `[ ]` in todo.md and commit that edit once per test case ID (`git add -- <test cases folder>/todo.md`, `git commit -m "qa-signoff: reset <ID> for rewrite"`); the write stage | Save shows "Saved", yet the test timed out |

Then write one line per regression row, `<test case ID> <project>: <class>` (`<project>` is the Playwright project, such as `user-desktop-chrome`) with `<class>` one of `app defect`, `intended change`, `flaky or broken`, and `, <short hash of the reset commit>` after a flaky or broken one, and the tally `regressions: <n> = app defect <a> + intended change <i> + flaky or broken <f>`, with `<n>` the regression count of the report (without the pack, the failing tests of the last run). Run the stages in this order:

| Stage | Runs when |
|---|---|
| plan | <i> > 0 |
| write | <i> + <f> > 0, after the todo.md resets; with `method=none` settle the method first, as step 2b does |
| run | always, after the user fixed the app defects |

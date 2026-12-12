# Step 10 — completing todo.md

    If todo.md already exists, update it in place instead of rewriting it:
    - Keep each test case line's checkbox mark as it is, except where "Re-run over an existing backlog" resets it to `[ ]`.
    - Keep manual heading and ordering edits under the `## <Feature>` headings.
    - Rewrite each kept line's Title, Priority, Tier and Journey from its test case.
    - Add a line for each test case new since the last run under its Feature heading, at its spec position among the lines there (Backlog document); a new Feature heading goes at its spec position among the headings.
    - Drop the line of each test case no longer in the backlog.
    - In the Journeys note, drop each deferred or excluded entry whose journey, page, or check qa-spec.md no longer marks `Deferred:` or `Excluded:`, drop each spec-gap line qa-spec.md now resolves (the item is now excluded, deferred, on a journey, or stated in the spec, e.g. as a Site Map page or an Environment differences entry), and add the entries from step 2 not already listed.
    - Refresh the test case count in the header line and the date in the generated note.

    If no todo.md exists yet, create one according to the layout of "Backlog document": add the title, header line and generated note above the Journeys note from step 2, then one line per test case under its Feature heading.

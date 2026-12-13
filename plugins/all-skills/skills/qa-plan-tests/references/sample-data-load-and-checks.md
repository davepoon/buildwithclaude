# Sample data load and last-gate checks

## After a sample-data load (only when a load ran)

After a successful load, commit any tracked file the loader changed (message `qa-plan-tests: load sample data`), then write each role's login found in Phase 2 step 5 with `python3 <skill dir>/scripts/creds.py seed <role> <file> <line>`, using the file and line kept as its evidence; it creates `.env-seed` when missing (from `.env` without its `BASE_URL` and port lines), keeps every other line, overwrites only that role's two keys and prints no password. Then run `python3 <skill dir>/scripts/creds.py check <role>...` for those roles. Ask nothing. A role whose login was not found keeps the credentials from Phase 2 step 7.

## Last gate

`python3 <skill dir>/../qa-write-test-cases/scripts/qa_tickets.py check test-cases`
`python3 <skill dir>/../qa-write-test-cases/scripts/qa_projects.py check-test-cases --spec qa-spec.md --tests-root <tests root> test-cases`
`<tests root>` is the `tests root:` line that `python3 <skill dir>/../qa-write-test-cases/scripts/qa_projects.py check-config --spec qa-spec.md --project-dir .` prints.

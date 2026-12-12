# Applying the review report

- Edit a test case the way the finding states, following `qa-write-test-cases` "Re-run over an existing backlog" for numbering, rehashing and the todo.md marks, when the review-finding edits are approved.
- A finding that blames the app (APP FAILS SECURITY TEST CASE, INSECURE BEHAVIOR) goes to the summary as an app defect; the test case stays.
- A finding that edits qa-spec.md is applied only when the review-finding edits are approved, and one that edits the config only when the config fix is approved, by Main alone and in the way `qa-write-spec` extends a spec; otherwise it goes to the summary.
- A finding that would drop a test case goes to the summary.
Apply these edits one at a time in Main, not in parallel. Then run the step 7 commands again. Done when both exit 0 and every Blocker and Error in the report is fixed or listed in the summary.

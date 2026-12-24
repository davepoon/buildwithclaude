---
name: own-corpus-fix-check
description: "Verify someone else's fix or release on your own large real corpus before you review it: pin base and PR commits, run a counters-only evaluate function on both trees, report improved/same/worse per file, and prove the metric is live with a negative control. Use for 'test this PR on our data', 'run it on the corpus', 'did this release break reading our files'."
category: testing-qa
license: MIT
---

# Own-corpus fix check

A pull request that changes how code reads logs, transcripts, memory files or any data format is usually tested on the author's few fixtures. If you hold thousands of real files in that format, you can answer the question the author cannot: does the fix work on the long tail, and does it break anything that worked before?

This skill turns that into a paired measurement: the same files, the base commit and the PR commit, one metric, counters only.

## When to use

- A PR or release touches a reader or writer for a format you hold a large real sample of: session transcripts, agent memory, JSONL logs, exports.
- The author shows fixtures; you want the change measured on real data before you approve or comment.
- You want to watch whether a fix you verified later survives in the main branch.

Do not use it when the change has no data input, or when your corpus does not contain the format the change touches. Say that in one line instead of producing a fake zero.

## Steps

1. **Pin the target.** Write down before running anything:
   - repository URL, base commit SHA, PR head commit SHA (fetch the PR head ref if needed, for example `git fetch origin pull/<N>/head`);
   - install command for one tree;
   - one metric, its unit, and which direction is better (for example `files_parsed_ok`, higher is better);
   - the corpus location and the expected observable result if the fix works.
2. **Check out two trees** side by side (two clones or two plain checkouts), one per commit. Install each one in its own isolated environment, so the two trees never import each other's code.
3. **Write one evaluate function** in a small file next to your notes, not in the trees:
   `evaluate(tree_path, files) -> dict` adds `tree_path` to the import path, calls the code under test on each file, and returns counters only, for example `{"parsed_ok": 941, "failed": 59, "skipped": 0, "per_file": {...status codes...}}`. It never returns or prints file contents. Private data stays private.
4. **Probe the load path.** Add a temporary print or raise in the PR tree's changed function and run the evaluate function on one file. If nothing changes, the evaluate function is not calling the changed code: fix the import path before measuring anything. Remove the probe.
5. **Quick run.** Both trees on a small sample (for example 200 files) to check the evaluate function itself. Each tree runs in a fresh process; a flag inside one process does not isolate global state, caches or counters.
6. **Full run.** Both trees on the whole corpus, same file list, same order, same mode (cold or warm, never mixed). If you also claim speed or memory, repeat each run several times, record every repetition and the background load, and name what you measured (wall time, process RSS, or Python allocations, which are not the same thing).
7. **Build the table:** metric per tree, ratio to file count, and per-file delta: improved, same, WORSE. Any WORSE file is a regression to report, even if the total improved.
8. **Negative control.** Revert just the fix inside the PR tree (or break it deliberately) and rerun on the files that improved. The metric must move back. If it does not move, the measurement is vacuous: the improvement came from something else, or the evaluate function never reached the fix.
9. **Write the review** with counters, ratios, the delta line and, for each WORSE file, its status code and line or byte offset. No file contents, no paths that reveal private names. Scan the text for secrets and private data before posting.
10. **Pin it.** Record the verified commit and the metric value. A later rerun against the main branch tells you whether the fix survived; a drop of more than 5 percentage points is a lead for a bisect, not a panic.

## Checks before you say done

- Base and PR commit SHAs are written in the report, and both trees were built from them.
- The load-path probe showed the evaluate function reaches the changed code.
- The metric differs between the trees, and the negative control moved it back.
- Both trees ran on the identical file list in separate fresh processes.
- Every WORSE file is listed with counters and offsets, or the report says "WORSE: 0".
- The posted text contains no file contents, secrets or private names.
- If a step did not run, the report says "not checked" and why, instead of implying it passed.

## Failure modes

- **Vacuous green.** Both trees score the same because the evaluate function imports an installed package instead of the tree. The load-path probe catches this.
- **Non-executed mutant.** The negative control edits a file that is not on the execution path, nothing moves, and the result is read as "fix not needed". Probe first, then break.
- **Shared state between configurations.** Running both trees in one process lets caches, module imports or global counters leak from the first run into the second.
- **Mixed modes.** A cold run of the base compared with a warm run of the PR reports a speedup that is only a cache.
- **Leaking the corpus.** Pasting a failing line into the PR comment exposes private data. Counters and offsets are enough for the author to reproduce with their own sample.
- **Total hides a regression.** The aggregate improves while a few files that used to parse now fail. Always read the per-file delta, not just the total.

## Example

Illustrative values, to show the shape of the report.

Input: a PR that changes how a library parses session transcript files; your corpus is 1000 real transcripts.

Output:

```
target: example/transcript-reader   base 3f2a1c0   pr 9b7e4d2
metric: files_parsed_ok (higher is better)   files: 1000   mode: cold, fresh process per tree
tree       value   ratio
base         941   0.941
pr           996   0.996
delta: improved 57 · same 941 · WORSE 2
negative control: fix reverted in pr tree, rerun on the 57 improved files -> 0 of 57 parse (moved back)
WORSE: file#412 status=decode_error offset=18344 · file#777 status=missing_field line=3
```

Review comment: the table, the delta line and the two WORSE rows, nothing else from the corpus.

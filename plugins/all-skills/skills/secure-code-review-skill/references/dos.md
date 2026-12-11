# Denial of service

Start when a small request can cause much more work, or when previously bounded work becomes recursive, concurrent or long-lived. Identify the consumed resource and where the total is bounded.

| Easy-to-miss situation | Questions to ask of the change |
| --- | --- |
| Upload adds archive extraction | Is only compressed size limited? Are the archive and all expanded files buffered together? |
| Extraction starts supporting nested archives | Do counters reset for every child? Is cumulative work bounded across all levels? |
| A byte limit appears sufficient | Can many tiny files, duplicate entries or deep directories exhaust inodes, descriptors or CPU instead? |
| Image processing supports larger images or animation | What are the decoded pixel and cumulative frame costs? Were existing protections disabled to make a sample work? |
| Requests gain compression | Does the body limit apply before or after expansion, and is the decoded event count bounded? |
| Simple search becomes user-defined regex | Can a valid pattern and input trigger excessive backtracking or block a shared event loop? |
| A generic XML parser is introduced | Can entities, nesting or node/text expansion amplify work even without external networking? |
| A query API exposes nested relations or aliases | Do per-list limits multiply into unbounded total queries, rows or response size? |
| Paginated data gains “export all” | Are all rows buffered? Can users submit enough concurrent exports to exhaust shared connections or memory? |
| A batch feature adds fan-out, retry or cancellation | Is the total number of children bounded? Do cancelled/timed-out requests leave actual workers or processes running? |

Inspect limits on real cumulative consumption, retry multiplication, cleanup and shared-resource impact. Streaming and queueing do not by themselves cap total work. Use existing code/configuration and available resource evidence; do not run exhaustion workloads during this read-only check.

Reference: [OWASP DoS](https://cheatsheetseries.owasp.org/cheatsheets/Denial_of_Service_Cheat_Sheet.html).

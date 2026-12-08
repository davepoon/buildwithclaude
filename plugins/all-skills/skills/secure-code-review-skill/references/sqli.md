# SQL injection

Start when a fixed query becomes configurable or when a complex feature takes a path outside the usual query abstraction. Trace user influence to the final executed SQL, distinguishing values from syntax.

| Easy-to-miss situation | Questions to ask of the change |
| --- | --- |
| Every displayed column becomes sortable | Can field names, aliases, direction or multiple sort terms become unrestricted SQL expressions? |
| A single ID filter becomes a list | Are all elements still bound as values, or is a quoted list assembled manually? What happens for an empty list? |
| A form becomes a nested filter builder | Are field names and operators constrained as well as leaf values? Can a nested branch inject structure? |
| Users define custom fields | Do stored field names, JSON paths or type choices become trusted query fragments? |
| Reports gain selectable dimensions and time buckets | Are grouping, casts and granularity handled as controlled structure or inserted directly from requests? |
| Search adds phrases, prefixes or another advanced mode | Does one mode fall back to interpolation while the others remain parameterized? |
| Query settings are saved for later execution | Does the background job trust saved strings that still originated with a user? Is preview constructed differently? |
| Single-row updates become batch operations | Are IDs, free-text values and every row bound, including CASE/VALUES construction? |
| A query spans selectable archives or partitions | Who chooses the actual tables? Can a request supply a table name or suffix rather than a limited application-owned selection? |
| A parameterized call enters a stored procedure | Are those parameters concatenated into dynamic SQL inside the procedure? Where is the final parsing boundary? |

Inspect the real database dialect, binding API and structural mappings. Raw SQL is not itself a defect, and identifier quoting does not decide which objects are allowed. Report the particular controllable fragment and resulting change to query behavior, without writing replacement SQL.

Reference: [OWASP SQL injection](https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html).

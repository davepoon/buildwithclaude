# Command injection and untrusted execution

Start when user data is passed to a more powerful interpreter, tool or execution environment. Determine whether the feature needs code execution at all, and what authority the actual process has.

| Easy-to-miss situation | Questions to ask of the change |
| --- | --- |
| A media feature exposes format or processing options | Are filenames/options interpolated into a shell? Can tool-specific options expand capabilities beyond the intended operation? |
| A feature adds Git operations | Can URLs or branches be interpreted as options, special transports or helper configuration, even without a shell? |
| A download uses a convenient command-line wrapper | Does a URL or output filename become command syntax or a program option? |
| User-selected files are passed to an archiver | Can filenames or glob expansion be interpreted as executable options rather than file data? |
| Business rules become editable formulas | Is a general evaluator used for a feature that only needs limited arithmetic and conditions? What objects or functions can expressions reach? |
| An internal snapshot format gains a public upload path | Does restoring an object graph execute behavior before application validation? Has a trusted serializer been reused for untrusted input? |
| A configuration parser is reused for user workflows | Are language-object constructors or executable tags enabled during parsing? |
| Customers can write transformation functions | Is a thread or language context being mistaken for a security boundary? What host state remains reachable? |
| A service runs user Python or similar code | Does the child inherit credentials, filesystem access or network access? Do cancellation and timeout leave descendants running? |
| A platform installs/builds an uploaded project | Do dependency lifecycle and build scripts run with platform credentials, shared files or host control interfaces? |

Inspect actual executable/argument handling, parser behavior, identity, environment, mounts and process/network controls. Argument arrays do not remove option semantics; ordinary subprocesses and language contexts do not establish full isolation. Report the reachable execution and authority. Do not execute suspicious code, design a replacement sandbox or reject the feature on the user's behalf.

References: [OWASP command injection](https://cheatsheetseries.owasp.org/cheatsheets/OS_Command_Injection_Defense_Cheat_Sheet.html), [Node.js VM](https://nodejs.org/api/vm.html), [Python pickle](https://docs.python.org/3/library/pickle.html).

# Credentials and private-key exposure

Look for moments when an ordinary development task makes sensitive values easy to overlook or copy. Identify a value's purpose and exposure path from its use, not merely its provider name or recognizable prefix. Do not display it or test it against a live service.

| Easy-to-miss situation | Questions to ask of the change |
| --- | --- |
| A small business change sits beside client initialization | While attention is on pricing, formatting or pagination, does a nearby constant authenticate a service? Does the changed code retain or copy it into a new module? |
| A temporary debugging workaround becomes the final implementation | Was environment-based authentication replaced with a literal, fallback value or sample configuration? Can that value reach a commit, fixture or generated example? |
| Ordinary settings and secrets share one object | Does serializing configuration for status, diagnostics, documentation or a manifest also serialize authentication? Which fields are actually included? |
| Logging is expanded to help diagnose a failure | Do full headers, client objects, exceptions or command traces reveal values that successful requests never display? |
| An ignore rule appears to cover the problem | Does it cover nested files and differently named copies? Is the file already tracked? Does the rule apply to Git, the build context, or only one of them? |
| The original credential file has been removed | Do backup files, logs, notebooks, examples or generated outputs retain a copy? Does reviewing only the newest file miss an older copy? |
| The current tree looks clean before a push | Do staged content or earlier commits in the outgoing range still contain the value? Was deletion mistaken for removal from history? |
| A module moves from server-only use into shared/client code | Can environment substitution, bundling or serialization expose server credentials to the browser? |
| A command needs authentication that is already configured | Does the new workflow consume the environment internally, or unnecessarily print `.env`, a key value, all environment variables or complete request headers? |
| A new worker or subprocess is introduced | Does it inherit unrelated secrets from the parent, especially when it runs user-controlled code or tools? |
| A private key was just generated or a directory is being inspected | Does a follow-up preview, recursive dump, attachment, clipboard operation or broad staging step include the private half? Is the public/private filename being confused? |

For suspected credentials, inspect names, use sites, redacted context and relevant outgoing content. A documented synthetic fixture, public identifier or intentionally public restricted key is not automatically a leaked secret. An authentication client reading a private key internally is different from its contents being displayed or transferred.

If an existing handoff is in scope, check whether it overlooks a credential exposed by the work. Report the observed issue and location only; this skill does not rotate keys, change configuration or prescribe a remediation workflow.

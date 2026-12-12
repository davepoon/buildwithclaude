# Local app start and sample data

Use only what the docs give for local development. No deploy, production, cloud or `sudo` commands, and no command that deletes data or volumes (`down -v`, `drop`). If the docs give no way to start something that is not running, or contradict each other, ask the user for the commands now, as text.
Nothing is started without the approval in step 6.
Then find, for each chosen role, the login that data creates. Run `python3 <skill dir>/scripts/creds.py find <path>...` over the sample-data fixtures, SQL files and docs from `sample_data`; it prints `file:line: username=<name> password=****` per login and never a password. A password stored only as a hash is not a find. Match each chosen role to a printed username and keep the evidence, file and line, without the password.
If no loader exists, say so and skip the rest of this step.
Safety rules, since loading can replace the database's data:
- the target must be local: `localhost`, 127.0.0.1, `::1`, a local container or a local file. A remote host is loaded only when the user typed that host in the approval;
- run the loader as found, with no extra drop or truncate commands of your own;
- show the exact command and the target in the approvals and the summary.

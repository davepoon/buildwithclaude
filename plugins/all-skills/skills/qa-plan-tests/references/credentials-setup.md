# Credentials setup

- **Roles whose login step 5 found, with the sample-data load approved:** ask nothing. After the load succeeds, Phase 3 writes their credentials into `.env-seed`.
- **Every other role:** run `python3 <skill dir>/scripts/creds.py check <role>...`; it prints per role whether both keys are set in `.env-seed` and in `.env`, never a value. `.env-seed` missing but `.env` holds the role keys: offer to create `.env-seed` from `.env` without its `BASE_URL` and port lines (`creds.py seed` does the copy). Neither exists, or keys are missing: offer to create `.env-seed` with those roles' keys and empty values, and ask the user to fill in the passwords and say when done. Never ask for a password in chat.
- Git must ignore `.env-seed`, `.env` and `.auth/`; offer to add the missing lines to `.gitignore`.
A role without working credentials is not crawled and is listed as not crawled.

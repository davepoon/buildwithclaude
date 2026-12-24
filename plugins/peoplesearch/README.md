# PeopleSearch.im

Search professionals by role, seniority, company, industry, company size and place, and get their work emails, from inside Claude Code.

This plugin points Claude Code at the hosted PeopleSearch.im remote MCP server. There are no hooks, scripts or local packages.

## What it can do

- `people_search`: how many people match a description, with a masked preview of some of them
- `find_people`, `reveal_profile`: full name, title, company, location and LinkedIn URL of the people you choose, with their work email if you ask for it
- `find_work_email`, `find_work_emails`: the work email of one named person, or of a list of up to 25 people
- `find_linkedin_profile`, `find_linkedin_profiles`: the LinkedIn profile of one named person, or of a list
- `verify_email`, `verify_emails`: whether an address will accept mail, one at a time or up to 50 in one call
- `reverse_email_lookup`: the person behind a work email
- `company_search`, `lookup_company`, `find_company_emails`: companies and their public contact addresses

Every tool only looks things up. None of them sends a message or changes anything outside your account.

## Install and sign in

- MCP endpoint: `https://peoplesearch.im/api/mcp` (Streamable HTTP)
- Sign-in: OAuth 2.1 with a PeopleSearch.im account, asked for at the first lookup that needs it (or run `/mcp` and pick peoplesearch). No API key in config.
- Docs: https://peoplesearch.im/mcp
- Official MCP Registry: `im.peoplesearch/email-finder`
- Source: https://github.com/founden-bot/peoplesearch-mcp

## Cost and limits

A new account has 10 credits and needs no card. A profile takes 1 credit and a work email 1 more; a lookup that finds nothing gives its credits back. More credits are bought in packs, without a subscription: https://peoplesearch.im/pricing

Not everyone has a work email that can be found, so expect gaps in a list. It returns business details only, never personal phone numbers, home addresses or personal email addresses. Anyone can remove their own profile at https://peoplesearch.im/opt-out

Disclosure: submitted by PeopleSearch.im.

## License

MIT. See the source repository for details.

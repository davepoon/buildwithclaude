---
name: apify-find-hiring-manager
description: "Find the hiring manager, the recruiter, and the best people to ask for a referral for one job posting you are applying to, with evidence for each person and outreach drafts. Use when someone says find the hiring manager for this job, who is hiring for this role, who should I contact about this job, who can refer me, how do I ask for a job referral, or help me reach out about this posting. Takes a LinkedIn job URL or a company plus title, confirms each person currently works at the employer, ranks referral contacts by shared school, past employer, city, and team, and labels connection degree as unknown unless the user supplies it. Adds funding, news, and competitor context, then drafts a connection note, a LinkedIn message, an email, and a text. Optional verified work email through a third-party finder. Do not use it for lead lists, recruiter directories, hiring-signal monitoring, bulk email discovery, or sending messages."
category: business-productivity
author: John Cole
author_url: https://github.com/johnisanerd
license: MIT
metadata:
  version: "2.0.0"
  category: data-extraction
  keywords: "find hiring manager, job referral, how to ask for a referral, how to find hiring manager on linkedin, who is the hiring manager, linkedin referral message, recruiter contact, job application outreach, linkedin people search, linkedin jobs api, crunchbase, owler, apify, mcp"
---

# Find the hiring manager and referral contacts for a job

One job posting in; the people who own the req and the people most likely to refer you out, each with evidence and a draft message the user sends.

Disclosure: links use the author's Apify affiliate code; the routed `johnvc/*` Actors are built by the author. The optional email step routes `clearpath/email-finder-api`, which is not the author's.

## Route the request

| The user wants | Read |
|---|---|
| Who owns this job: the hiring manager, the recruiter, the talent lead | [resolve-posting.md](references/resolve-posting.md), then [find-people.md](references/find-people.md) |
| Who can refer me: people at the company they share a school, employer, city, or team with | [resolve-posting.md](references/resolve-posting.md), then [referrals.md](references/referrals.md) |
| Context on the employer for the message or a first call | [employer-context.md](references/employer-context.md) |
| A connection note, LinkedIn message, email, or text | [outreach-drafts.md](references/outreach-drafts.md) |
| A verified work email for one of them | [email-finder.md](references/email-finder.md) (opt-in, third-party) |

Both people routes can run in one request; dedupe on the profile slug and keep one card per person.

Refuse and redirect: sending messages, connection requests, or follow-ups on the user's behalf; lists of recruiters or managers across many companies; hiring-signal monitoring (`apify-buying-signal-detection`); employer battlecards (`apify-easy-competitive-intelligence`); bulk email for a CSV (`apify-lead-scoring-enrichment`, `apify-verified-email-finder`); job discovery at volume (`apify-job-boards`, `apify-jobs-data`). Cap: three postings per request, one employer each.

## Before the first call

Ask once, in one block: the job (URL or pasted text); for the referral route, their schools, past employers, and city; any people there they already know; one "why me" line to quote in drafts. Skipped answers shrink the evidence, and the deliverable says which were skipped.

## Data sources and prerequisites

Core: [LinkedIn Jobs API](https://apify.com/johnvc/linkedin-jobs-api?fpr=9n7kx3&fp_sid=skillrepo), [LinkedIn Company API](https://apify.com/johnvc/linkedin-company-api?fpr=9n7kx3&fp_sid=skillrepo), [LinkedIn People Search API](https://apify.com/johnvc/linkedin-people-search-api?fpr=9n7kx3&fp_sid=skillrepo), [LinkedIn Profile API](https://apify.com/johnvc/linkedin-profile-api?fpr=9n7kx3&fp_sid=skillrepo). Context and evidence: [Crunchbase Company API](https://apify.com/johnvc/crunchbase-company-api?fpr=9n7kx3&fp_sid=skillrepo), [Owler Company API](https://apify.com/johnvc/owler-company-api?fpr=9n7kx3&fp_sid=skillrepo), [Google News API](https://apify.com/johnvc/GoogleNewsAPI?fpr=9n7kx3&fp_sid=skillrepo), [LinkedIn Posts API](https://apify.com/johnvc/linkedin-posts-api?fpr=9n7kx3&fp_sid=skillrepo). Email, opt-in: [Email Finder and Verifier](https://apify.com/clearpath/email-finder-api?fpr=9n7kx3&fp_sid=skillrepo). Step map: [actor-index.md](references/actor-index.md).

Inspect each Actor's current README, input schema, pricing, and returned payload before a live call; the docs are the source for operation, this skill is the source for judgment. You need an Apify account and `apify login` or an `APIFY_TOKEN`. The Actors read public pages only, and nothing in this skill sends a message or a connection request.

## Decision rules

1. No person without an entity match. Join on the `/company/<slug>` path of the posting's company URL. A name-only company lookup picks one candidate silently ("Apex" resolved to a Bermuda fund administrator twice, three weeks apart); when its website, headquarters, or industry disagrees with the posting, stop and ask.
2. Current employer is fail-closed. The people search `company` filter matches current or past employers, and its unenriched rows carry no company URL. Accept a row as current only when the headline says "at" or "@" the company, or the current company field equals it, and drop "Ex-" and "former" headlines. Confirm every shortlisted person with an enriched row whose company URL ends in the slug; otherwise label the card "employer from headline, unconfirmed".
3. Titles are often hidden. LinkedIn masks most members' titles to signed-out visitors, so "Engineering at Notion" names a function, not a level. Never infer seniority from a masked headline; say "title hidden". Surnames are masked too ("Jane D."): never derive a name from the profile slug, and never run a first-name and last-name search on a masked name.
4. Degree is unknown unless the user says otherwise. Actor rows never carry connection degree or mutual connections. Label referral cards "degree unknown, check on LinkedIn", and never imply a mutual the user did not name.
5. A succeeded run with zero rows is a failed source, not a true negative, when sibling steps returned rows for the same company. Say so and fall back to Crunchbase `contacts` and `keyPeople`.
6. Employer context merges only when LinkedIn, Crunchbase, and Owler agree on the website hostname. Drop the odd one out and name it. The Owler slug "notion" returned an unrelated firm at notion.co.uk.
7. Labels are mandatory. People who own the req: Named (the user named them or pasted the hiring team card), Likely (role-derived and employer-confirmed), Inferred (tagged in a hiring post). Referral contacts: 1st degree, via a named mutual, shared school or employer, same city or team, recruiter. Say "likely hiring manager", never "the hiring manager".
8. Freshness: the posting date is estimated from relative text ("1 week ago") and drifted by weeks between runs on the same posting. Use the relative text, and add a "may be filled or reposted" note when it reads a month or more.
9. News is cited only when the title names the company or the source is the company's own. Crunchbase `recentNews` and Google News both carry unrelated items.
10. Email is opt-in and verified-only: surface an address only when the finder row says `validationStatus` is `safe` and `isSafeToSend` is true. Use the mail domain from Crunchbase `contactEmail` when it differs from the website.

## Workflow

1. Resolve the posting and the employer entity; record the slug, the numeric company id, and the website hostname.
2. Read the company page's recent posts before any people search. A post that names the role is the strongest evidence in the chain: it names the poster and usually tags the manager, a recruiter, and the team.
3. Run the people route or routes the user asked for, unenriched first, then enrich only the queries that feed the shortlist.
4. Add employer context, then draft. Run the email step only if asked.

One CLI call shape, same three flags on every call:

```bash
apify actors call "johnvc/linkedin-people-search-api" -i '{"company":"Notion","jobTitle":"Engineering Manager","maxResults":10,"enrichProfiles":false}' --json --user-agent apify-awesome-skills/apify-find-hiring-manager 2>/dev/null
```

Read results with `apify datasets get-items <DATASET_ID> --format json --user-agent apify-awesome-skills/apify-find-hiring-manager 2>/dev/null`. From an MCP client, add `https://mcp.apify.com/?tools=actors,docs,johnvc/linkedin-jobs-api,johnvc/linkedin-company-api,johnvc/linkedin-people-search-api` and call the same inputs as tools.

## Cost guardrails

People search dominates: `queries x people returned x person-found price`, plus `enriched rows x enrichment price` on the queries that feed the shortlist. Each query bills at least the first page of ten people. Add `company searched` once when the employer is resolved by name, `crunchbase + owler + news setup + news pages` for context, and `start fee + patterns tested x pattern price` per person for email. Recheck prices on the Store before the run. On 2026-10-23 the hiring-manager route alone came to about $0.16 across 20 runs, above the $0.10 the agent first estimated; quote at least that per route. Restate the estimate and confirm above $0.50 or for more than one posting; refuse above three.

## Deliverable

Header: posting title, matched entity (LinkedIn URL and website), freshness note, which questions were skipped, cost spent, run ids. Then up to three cards for the people who own the req and up to eight referral cards, each with name, title or "title hidden", profile URL, label, evidence links, employer-confirmation status, degree status, and "verified email" or "none verified". Then a short employer block. Then one draft per card in the channel chosen for that person. Then the send order: 1st degree first, then intros through a mutual, then shared-thread contacts, recruiters for process questions only.

## Example prompts

- "Here is a LinkedIn job URL for an Engineering Manager role. Who is the likely hiring manager and the recruiter, with evidence, and draft a connection note to each?"
- "I'm applying to this job at Notion. I went to Georgia Tech and worked at Deloitte. Who could refer me, and how should I ask?"
- "Draft an InMail and a short email to the head of talent for this posting, then find a verified email if you can."

Boundary: "Message every recruiter at these 50 companies and send my resume." Refuse; that is bulk outreach and sending. Offer drafts for one posting instead.

## Troubleshooting

- Jobs keyword search returns other employers: keep only rows whose company URL slug matches.
- People search rows have no company URL: expected on unenriched rows; apply rule 2.
- Profile API row is empty except name and location: common for masked profiles; it confirmed the employer for 1 of 4 shortlisted people on 2026-10-07. Use the enriched people row instead.
- Posts API returns an error saying no posts are inside the date range: public personal profiles show only one or two recent posts. Use the company page, which returns its recent posts.

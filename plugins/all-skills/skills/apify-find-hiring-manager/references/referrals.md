# Find people who can refer the user

The referral route ranks people currently at the employer by how warm the ask is. It uses the user's answers from the question block; without schools, employers, or a city it can only return team members and recruiters, and the deliverable says so.

## Query plan (people search, `company` set to the entity name, unenriched first)

- One query per user school, `school` set to it (cap 2).
- One query per past employer, `keywords` set to it (cap 2). The filter matches text on the profile, so confirm the overlap on the enriched row before claiming it.
- One query for peers on the team: a title in the posting's function, not the applicant's own title.
- One query with `location` set to the user's city, only if the queries above yield fewer than five usable people.
- Recruiters come from the talent-lead query in [find-people.md](find-people.md); reuse it, do not run it twice.

Then dedupe on the profile slug, apply decision rule 2, enrich only the rows that will be shown, and cap the list at eight.

## Warmth labels, warmest first

1. 1st degree: someone the user names as a connection.
2. Via a named mutual: someone the user says a contact of theirs knows. The ask goes to the mutual first.
3. Shared school or employer: the enriched profile shows the same school or a past employer the user named. Overlapping years make it stronger; say whether they overlapped.
4. Same city or same team: weakest real thread; use only to fill the list.
5. Recruiter: a process question, never a referral ask.

Within a label, rank people on the posting's team above others, then people with one to six years at the company above new joiners (under three months rarely refer).

## Labeling

- Every card built from Actor rows carries "degree unknown, check on LinkedIn". Nobody reaches the first two labels without the user's word.
- Shared-school matches come from the `school` filter plus the enriched education list. A filter match without an education row is "school match from search text, unconfirmed".

## What each card states

- One quoted reason ("Georgia Tech 2014 to 2018, same years as you"), the evidence link, the employer-confirmation status, and the degree status.
- The ask that fits the label (see [outreach-drafts.md](outreach-drafts.md)).

## Send order for the deliverable

1st degree, then the mutuals for intros, then shared-thread contacts, then recruiters for process questions only. One person per team at a time; one follow-up after five to seven days, then stop.

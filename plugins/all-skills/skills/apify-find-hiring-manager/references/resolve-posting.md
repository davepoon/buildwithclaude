# Resolve the posting

Goal: one clean posting row and one employer entity. Keep the title, company URL, location, the relative posting age, the applicant count, and from the company row the slug, the numeric company id, and the website hostname. Recheck the LinkedIn Jobs API README and input schema before the call; field behavior below was observed on 2026-10-07.

## Path A: a LinkedIn job URL

- Normalize to `https://www.linkedin.com/jobs/view/<numeric id>`. Slugged URLs from Google Jobs or email alerts carry the id at the end; keep the numeric id as the posting key.
- Call the jobs Actor in URL mode (`jobUrls`). Expect one row per URL.
- The Actor does not return the poster. LinkedIn hides the poster from signed-out visitors, and the Actor's README says so. Leave the poster slot empty unless the user names the poster.

## Path B: a company and a title

- Search with `keyword`, `location`, and the `company` filter. The filter worked on 2026-10-07; in September it returned a validation error row instead of jobs, so check the first row's result type before trusting the batch.
- A keyword search without the filter leaks other employers ("Engineering Manager Notion" returned Stanford Medicine and Dealpath rows). Keep only rows whose company URL slug matches the entity.
- Several rows with the same title and different locations are usually one multi-location req with one hiring manager. Keep both and say so.
- Zero matching rows: the req may not be on LinkedIn. Ask for the source URL rather than guessing from another board.

## Path C: a non-LinkedIn URL or pasted text

- Read the page or text for the title, team, and location, then run Path B to find the LinkedIn mirror of the req. If none exists, continue with the company name only and say the posting could not be matched.

## Resolve the employer

- Call the company Actor with the posting's company URL. Its row supplies the slug, the numeric `companyId`, the website, size, and headquarters.
- Only fall back to `companyNames` when there is no URL, and apply decision rule 1 to the result.

## Freshness

- The row's posting date is computed from LinkedIn's relative text and moved between runs on the same posting: 2026-09-08, then 2026-09-30, then 2026-09-25. Quote the relative age ("1 week ago") instead of the date.
- A month or more: add "this req may be filled or reposted" to the header and make every draft ask first whether the role is still open.
- The applicant count is public. Under 25 within a week is a fresh req; over 200 is a reason to prefer the recruiter and referral routes over a cold note to the manager.

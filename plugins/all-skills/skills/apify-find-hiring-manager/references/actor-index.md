# Which step uses which Actor

| Step | Actor | Mode used here | What the skill keeps |
|---|---|---|---|
| Resolve posting | `johnvc/linkedin-jobs-api` | `jobUrls`, or `keyword` plus `company` plus `location` | title, company URL slug, relative posting age, applicant count |
| Resolve entity | `johnvc/linkedin-company-api` | `companyUrls` (name path only as a fallback) | slug, numeric companyId, website hostname, size, headquarters |
| Hiring manager, talent lead, referral contacts | `johnvc/linkedin-people-search-api` | `company` plus `jobTitle`, `school`, `keywords`, or `location`; `maxResults` 10; enrich only shortlist queries | headline, current company, company URL on enriched rows, education |
| Second try at employer confirmation | `johnvc/linkedin-profile-api` | `profileUrls` for unconfirmed shortlist rows | current company and experience when the profile shows them |
| Fallback people, funding | `johnvc/crunchbase-company-api` | `companyNames` or `companyUrls` | contacts, keyPeople, founders, funding rounds, contactEmail domain |
| Competitors, CEO | `johnvc/owler-company-api` | `companyUrls` | only when its website hostname matches the join key |
| Recent news | `johnvc/GoogleNewsAPI` | `q`, one page | rows whose title names the company |
| Hiring-post evidence | `johnvc/linkedin-posts-api` | the company page URL, 5 posts | posts naming the team or role; taggedPeople |
| Verified email, opt-in | `clearpath/email-finder-api` (third-party) | `people` with firstName, surname, domain | rows with validationStatus safe and isSafeToSend true |

The first three are the core chain; the rest are optional routes the user can decline to keep cost down. Every input name above is rechecked against the live schema before a call.

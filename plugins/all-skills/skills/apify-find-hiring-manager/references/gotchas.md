# Observed behavior, with run ids

Runs from the author's account with capped inputs. Each line is something the schema or README cannot express. Dated, because these Actors change.

## 2026-10-07 (current builds)

- `johnvc/linkedin-people-search-api` build 0.0.57, run 6HS4jBgzzaK21QpPj: `company` Notion, `jobTitle` Engineering Manager, `maxResults` 10, `enrichProfiles` false returned 10 people. None carried a company URL; 7 had a current company parsed from the headline; one headline began "Ex-"; most titles read "Engineering" because LinkedIn masks them.
- Same query enriched, run F2OJfhuh1W9HpGvkK: 10 people, 10 enrichment events; 7 rows carried a company URL ending in the Notion slug.
- Run Ni1EWKqjUWdfGcyWK: `jobTitle` Director of Engineering plus `keywords` Search returned 10 people, 7 with no stated employer, among them a director at an unrelated lab. The filters narrow the search text; they do not confirm employment.
- Run OXRDEl7rwDmlLnu5s: `jobTitle` Recruiter returned 10 recruiter headlines naming Notion, but only one with a parsed current company; "Technical Recruiter @ Notion" style headlines are not parsed into the company field.
- Build 2.0.15 (tag `next`, not the default), run tPS1sCQR3QNiCNte6: same results shape as 0.0.57 on the same query.
- `johnvc/linkedin-profile-api`, run kGyN3JdmxpsJMPWyf: four shortlisted profiles; only one returned a current company and experience row. Masked profiles come back with name and location only.
- `johnvc/linkedin-jobs-api` build 0.0.90, run AtAP9kxOvdzGVl5AI: the posting row has no poster field; the README now states the poster is not shown to signed-out visitors. The posting date read 2026-09-30, against 2026-09-08 in September and 2026-09-25 in run bb169hYFEhchsybJt on the same day.
- Same Actor, run bNl8NGaqeJurkyjNn: the `company` filter now returns that employer's jobs. Run bb169hYFEhchsybJt (keyword only) still leaked two other employers.
- `johnvc/linkedin-company-api`, run 8N5WwDS4XU3fzu772: `companyNames` Apex still resolved to Apex Group Ltd with no ambiguity flag.
- `johnvc/linkedin-posts-api`, run cvq0ES1vOEdE8Pvzi: the Notion company page returned 5 recent company posts. Run eeOCycSDNBcbAuEmD: three recruiter profiles showed one or two public posts each, none inside a two-month window.

## 2026-09-22 (still relevant)

- `johnvc/linkedin-people-search-api`, run bdPYRs55LedcfTRIY: SUCCEEDED with zero rows and zero person events while the posting and company steps worked. Fixed by October; kept as the evidence for decision rule 5.
- `johnvc/owler-company-api`, run 9pZaxxRzha42fBeXc: `companyUrls` ["notion"] returned a firm at notion.co.uk with revenue, headcount, and funding all zero. Wrong entity, no error; zero means unknown.
- `johnvc/crunchbase-company-api`, run kcwp1bLfwAdxAIqlj: `numContacts` 305 but 10 `contacts` rows; `contactEmail` on makenotion.com while the website is notion.com; `recentNews` carried stories that never mention Notion.
- `johnvc/GoogleNewsAPI`, run 34exaUIMawydaVXo3: one page, ten rows, the first from an employee-count aggregator; every date was relative text.
- `clearpath/email-finder-api`, run 9Px2L5iOyQ2xmsbBc: one person on makenotion.com, mode optimized: found, safe, safe to send; billed a start fee plus two pattern events.

## 2026-10-23 (hands-on test on a live posting at a venture studio)

- `johnvc/linkedin-posts-api`, run TOUrbRCZYjLNT5hUs: the company page returned an employee's post announcing this exact req the day it opened, with seven tagged people. It was the best evidence of the run.
- `johnvc/linkedin-people-search-api`, run xETixGGA5DmBcHmIC: a `firstName` and `lastName` search on a masked surname returned strangers and billed about $0.03.
- `johnvc/linkedin-people-search-api`, runs H1Y50aEN7fJMKAdwH and rlMfPaS8ufcjone4L: enriched rows confirmed the current employer for every person shortlisted.
- `johnvc/crunchbase-company-api`, run zolYUslgcpwG9B9BM: `companyNames` with the bare domain returned an error row; run 95Mrr38YSnma9Jhrm with the plain name returned the company.
- `johnvc/owler-company-api`, run 5SNLCi6CXSJNWRHay: a guessed slug returned an error row and no charge.
- Whole route: about $0.16 at list price across 20 runs, against a first estimate of $0.10.

# Employer context for the message

This block exists to give the outreach one specific, true hook and to prepare the user for a first call. It is not a battlecard; keep it to funding, three news items, competitors, and headcount.

## Sources and the agreement rule

- LinkedIn company row: `website`, `companySize`, `headquarters`, `industries`, `followers`. Its `website` hostname is the join key for everything below.
- Crunchbase company row by URL when the user or a prior step has one, else by `companyNames` with the company's name. A bare domain in `companyNames` returned "No matching company" on 2026-10-23 while the plain name worked. Keep the row only when its `website` hostname equals the join key. The LinkedIn company row does not carry a Crunchbase URL field, so the name path is the normal one; check the hostname every time.
- Owler company row by `companyUrls`. It takes Owler profile URLs or bare slugs, and a guessed slug can land on a different company with the same name: "notion" returned a professional-services firm at notion.co.uk. Route Owler only when the slug resolves to the join key hostname, or when the user supplies the Owler URL. Drop it otherwise and say it was dropped.
- Google News by `q` set to the legal or common name, one page. Add the headquarters city to `q` when the name is a common word.

## Filtering the news

- Crunchbase `recentNews` is not filtered to the company: the Notion row carried an Indian VC fund close and a Middle East credit story. Cite an item only when its title contains the company name or the publisher hostname is the company's own.
- Google News rows mix press with data aggregators (employee-count trackers, funding trackers). Prefer named outlets; skip rows whose source is a data vendor. The `date` value is relative text ("9 months ago"); state it as approximate, and do not sort on it as if it were a timestamp.
- Three items maximum, newest first, each with source and link.

## What to extract for the drafts

- Funding: stage, total raised, last round date, lead investor. From Crunchbase; Owler's revenue and funding numbers are estimates and read as zero when unknown, so never quote a zero.
- Headcount and growth: LinkedIn `companySize` and `employeesInLinkedin`; Crunchbase `employeeCount` as a cross-check.
- Competitors: from Owler when it survived the agreement rule; otherwise from Crunchbase `similarCompanies`.
- One hook per draft: the most recent item that plausibly touches the team the posting sits in, including a company post from the Posts API. If none does, use funding or headcount growth, and say nothing about the news.

# Find the people who own the req

Up to three cards: the recruiter or poster, the likely hiring manager, and a talent lead. Every card passes decision rules 1 and 2 before it is shown.

## Start with the company's posts

- Before any people search, run the Posts API on the company page URL with about 10 posts. On 2026-10-23 this found an employee's post announcing the exact req the day it opened; the post URL carried the job title, and the post tagged the technology chief, a recruiter, and five teammates. That one row named the poster and seeded every other card.
- Treat the post's author as the poster card, the people it tags as candidates for the other two cards, and confirm each with an enriched people row or the Profile API.

## The poster (Named)

- The Actors cannot see the poster. Fill this slot only when the user names the poster or pastes the hiring team details; otherwise say "poster not visible to signed-out tools" rather than guessing.
- Agency check: a poster whose title says staffing, search firm, or talent partner, or whose employer is not the entity, is an agency recruiter. Keep the card; the draft asks about process, not the team.

## The likely hiring manager (Likely)

Derive the titles from the posting, then search with `company` set to the entity name and one `jobTitle` at a time.

- Function: from the posting's job function, else from the title words (engineering, product, design, data, sales, marketing, finance, operations, people).
- Seniority ladder: an IC or senior IC posting maps to Manager, Head of, or Lead in that function; a manager posting maps to Director or Head of; a director posting maps to VP or Chief. Add the team noun from the title ("Search", "Payments") as `keywords` on one query.
- Run unenriched first (`maxResults` 10, `enrichProfiles` false), apply the headline filter from rule 2, and enrich only the query whose rows will make the shortlist. On 2026-10-07 the enriched Engineering Manager query returned a company URL ending in the slug for 7 of 10 people; the unenriched one returned none.
- Expect noise: "Director of Engineering" with company Notion and keywords "Search" returned seven people with no stated employer, including a director at an unrelated lab. Unconfirmed rows never become a Likely card.
- Masked titles: most rows read "Engineering at Notion". That proves the employer and the function, not the level. People whose headline names the ladder title outrank people whose title is hidden.
- Small company: under 50 employees, use the founders from Crunchbase or the CEO from Owler instead of the ladder.

## The talent lead (Likely)

- Search `jobTitle` Recruiter, then Talent Acquisition, then Head of People, with the same filters. Prefer a recruiter whose headline names the posting's function ("Technical Recruiter", "GTM Recruiter"); on 2026-10-07 the Notion recruiter query returned ten such headlines, only one with a parsed current company.

## Fallback when people search returns nothing

- Rule 5: zero rows while the posting and company steps returned rows is a failed source. Use the Crunchbase `contacts` list, which carries names, titles, departments, and a LinkedIn id, and `keyPeople` for executives. It returns only the first page (10 of 305 contacts for Notion), so filter by department and say the list was partial.

## Evidence

- The company-posts step above is the main evidence source; reuse its rows for hooks rather than calling it again.
- Personal profiles expose only one or two recent posts to signed-out readers, so a person's own hiring post is rarely found. Do not spend more than one Posts call on personal profiles.
- People tagged in a company hiring post become Inferred cards until an enriched row confirms them.
- Masked names: a profile that shows "Jane D." has a masked surname. Look the person up with the Profile API by profile URL; a first-name and last-name people search on a masked name returns strangers and still bills.

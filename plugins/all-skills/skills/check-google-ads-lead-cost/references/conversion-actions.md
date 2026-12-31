# Sorting Conversion Actions

Judge by the action's name first, then by its category or source. When they disagree, for example a page-view action in the "Contact" category, the name wins.

| Group | Actions |
|---|---|
| **Real lead** | Calls from ads; calls to a Google forwarding number on the website; form sent, `generate_lead`, `form_submit`, lead form asset; booking, appointment, quote request sent; a chat or messenger where the person wrote |
| **Not a lead** | Page view, landing page view, `page_view`, `session_start`; time on site, scroll, engaged session; button click, `click_to_call`, "clicks to call", tap on a phone number; opening a form (`form_start`); directions, store visit, "Local actions"; file download, video view |
| **Unclear** | A bare name such as "Contact", "Lead", "Conversion 1"; a thank-you page view, which is a form if the page opens only after sending; a messenger button click |

## Rows that need care

- **A phone tap and a phone call are two things.** A tap is a click on the number. A call is recorded by Google with a length.
- **Thank-you page.** Put it with real leads when the name says so (`thank-you`, `form-success`), and name the assumption.
- **Stages of one lead.** "Qualified lead", "Converted lead" and imported CRM deals are later stages of leads already counted. Leave them out of the sum and mention them.
- **Purchases.** An order isn't a lead. Give the cost per order on its own line.
- **Unclear rows** get one question to the user. Without an answer, show the lead cost with and without them.

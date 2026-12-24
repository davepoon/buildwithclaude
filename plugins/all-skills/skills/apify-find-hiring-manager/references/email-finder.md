# Verified email, opt-in only

Run this step only when the user asks for an email. The Actor is `clearpath/email-finder-api`, a third-party finder and verifier, not built by the skill's author. Recheck its README, input schema, and pricing before the call; the field names below were observed on 2026-09-22.

## Input

- One person per object: `firstName`, `surname`, `domain`. Mode `optimized` tests the common patterns; use `expanded` only when the user asks for a second attempt.
- Domain: use the mail domain from the Crunchbase `contactEmail` when it exists and differs from the website hostname. Notion's site is notion.com; its contact address is on makenotion.com, and the finder confirmed a safe address on the second domain.
- Run it for the shortlist only, never for a whole contacts list.

## Reading the row

- Surface the address only when `status` is `found`, `validationStatus` is `safe`, and `isSafeToSend` is true.
- `catch_all`: the domain accepts every address, so nothing was verified. Report "no verified email, use LinkedIn" and offer the address as unverified only if the user asks for it explicitly.
- `unknown`: the mail server refused verification. Same handling as catch-all.
- `not_found`: say so; do not guess a pattern by hand, and do not retry with nicknames unless the user accepts the extra charge.

## Cost

- Billing is per pattern tested, plus a start fee, not per address found. One person cost a start fee plus two pattern events in the observed run; a person with no match can cost the full optimized set. Put the per-person estimate in the confirmation line before running it.

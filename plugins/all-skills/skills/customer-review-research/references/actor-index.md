# Actor Index for Live Review Collection

Live review collection is optional and runs through the official Apify MCP server (`https://mcp.apify.com`). Narrow the MCP server to the needed Actor(s) with `?tools=khadinakbar/<actor-slug>` when supported by your client.

Always check the Actor's live input schema and pricing before running, and always enforce explicit review caps and a `maxTotalChargeUsd` ceiling.

## 1. B2B Software Reviews (G2, Capterra, TrustRadius, Software Advice)

- **Actor:** `khadinakbar/software-reviews-all-in-one-scraper`
- **When to use:** Comparing SaaS or B2B software products across G2, Capterra, TrustRadius, and Software Advice in one normalized schema (rating, pros, cons, reviewer role, company size, source link).
- **Verified key inputs:**
  - `startUrls` (array) or `searchQuery` (string)
  - `platforms` (array, default `["g2", "capterra", "trustradius"]`)
  - `maxReviewsPerProduct` (integer, default `50`)
  - `maxProductsPerSearch` (integer, default `3`)
  - `sortReviewsBy` (string, default `"newest"`)
  - `minRating` / `maxRating` (number)
  - `reviewsSince` (string, ISO date)
  - `includeTrustpilot` (boolean, default `false`)
- **Guardrail:** Keep `maxProductsPerSearch <= 3` and `maxReviewsPerProduct <= 100` on initial runs.

## 2. Amazon Product Reviews

- **Actor:** `khadinakbar/amazon-reviews-scraper`
- **When to use:** Ecommerce product research, defect analysis, verified-purchase feedback, and listing copywriting from Amazon product pages or ASINs.
- **Verified key inputs:**
  - `productUrls` (array) or `asins` (array)
  - `marketplace` (string, default `"UK"`; set explicitly to match the target store, e.g. `"US"`, `"UK"`, `"DE"`)
  - `maxReviews` (integer, default `13`)
  - `reviewsCutoffDate` (string)
- **Guardrail:** Always pass `marketplace` explicitly when using `asins`, and cap `maxReviews` (e.g., `50` to `100`).

## 3. Trustpilot Company Reviews

- **Actor:** `khadinakbar/trustpilot-reviews-scraper`
- **When to use:** Brand reputation audits, customer-service complaint clustering, and competitor switching analysis from Trustpilot company domains or URLs.
- **Verified key inputs:**
  - `companyIdentifiers` (array, required: company domains or Trustpilot URLs)
  - `maxReviewsPerCompany` (integer, default `100`)
  - `filterStars` (array, e.g. `[1, 2, 3]` for objection mining)
  - `languages` (array)
  - `publishedAfter` (string) or `lookbackDays` (integer)
  - `onlyVerified` (boolean, default `false`)
  - `onlyWithReplies` (boolean, default `false`)
  - `sortBy` (string, default `"recency"`)
  - `includeCompanyInfo` (boolean, default `true`)
- **Guardrail:** Use `filterStars` and `lookbackDays` or `publishedAfter` to keep runs focused and inexpensive.

## 4. Google Maps / Local Business Reviews

- **Actor:** `khadinakbar/google-maps-reviews-scraper`
- **When to use:** Local business reputation audits, multi-location service quality comparisons, and local SEO/agency research.
- **Verified key inputs:**
  - `startUrls` (array), `placeIds` (array), `dataIds` (array), or `searchQuery` + `location` (strings)
  - `maxReviews` (integer, default `100`)
  - `reviewsSort` (string, default `"newest"`)
  - `reviewsNewerThan` / `reviewsOlderThan` (string)
  - `minStars` / `maxStars` (integer)
  - `onlyWithText` (boolean, default `false`; set `true` for VoC analysis)
  - `includePersonalData` (boolean, default `false`)
- **Guardrail:** Always keep `includePersonalData: false` so reviewer identifiers stay privacy-safe, and set `onlyWithText: true` to avoid spending budget on star-only ratings without text.

## 5. Etsy Product and Shop Reviews

- **Actor:** `khadinakbar/etsy-reviews-scraper`
- **When to use:** Analyzing handmade, print-on-demand, or boutique ecommerce product and shop feedback, including quality, shipping, and seller-reply patterns.
- **Verified key inputs:**
  - `productUrls` (array) or `shopUrls` (array)
  - `maxResults` (integer, default `25`)
  - `maxReviewsPerListing` (integer, default `25`)
  - `maxReviewsPerShop` (integer, default `100`)
  - `sortBy` (string, default `"most_recent"`)
  - `since` (string)
  - `ratingFilter` (array)
  - `textOnly` (boolean, default `false`; set `true` for VoC analysis)
  - `includeSellerReplies` (boolean, default `true`)
- **Guardrail:** Set `textOnly: true` and cap `maxReviewsPerListing` or `maxReviewsPerShop` before running.

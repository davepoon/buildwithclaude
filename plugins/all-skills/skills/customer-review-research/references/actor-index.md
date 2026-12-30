# Actor Index for Live Review Collection

Live collection is optional. Every block below is the argument object for the Apify MCP `call-actor` tool. Show it in the preview and run it only after the user says yes.

Input fields, limits and prices can change. Read them with `fetch-actor-details` first, and trust the live values over this file. Replace the sample targets with the user's own.

## Capterra

`khadinakbar/capterra-reviews-scraper`

```json
{
  "actor": "khadinakbar/capterra-reviews-scraper",
  "input": {
    "startUrls": [{ "url": "https://www.capterra.com/p/135003/Slack/reviews/" }],
    "maxReviewsPerProduct": 50,
    "publishedAfter": "2026-06-01"
  },
  "callOptions": { "maxTotalChargeUsd": 0.5 }
}
```

- Use product links. A name search can return unrelated products, so ask the user for the Capterra link.
- `maxReviewsPerProduct` counts per product, not per run.
- `minRating` and `maxRating` are numbers from 1 to 5. Use `"maxRating": 3` for complaints.
- `fields`: `recordType,productName,productUrl,rating,reviewTitle,reviewBody,pros,cons,reviewDate,reviewUrl,reasonForChoosing,alternativesConsidered,reviewIncentive`

## Amazon

`khadinakbar/amazon-reviews-scraper`

```json
{
  "actor": "khadinakbar/amazon-reviews-scraper",
  "input": {
    "productUrls": [{ "url": "https://www.amazon.co.uk/dp/0735211299" }],
    "maxReviews": 13
  },
  "callOptions": { "maxTotalChargeUsd": 0.5 }
}
```

- `maxReviews` is per product, from 1 to 13. Amazon shows only featured reviews to signed-out visitors.
- Supported sites: UK, DE, CA, FR, IT, ES, JP, AU, IN. amazon.com is not supported.
- With `asins` instead of links, also set `marketplace` (for example `"DE"`). The default is `"UK"`.
- `fields`: `asin,marketplace,product_title,rating,review_title,review_body,review_date_iso,is_verified_purchase,helpful_votes,review_url,review_origin`

## Trustpilot

`khadinakbar/trustpilot-reviews-scraper`

```json
{
  "actor": "khadinakbar/trustpilot-reviews-scraper",
  "input": {
    "companyIdentifiers": ["acme.example", "competitor.example"],
    "maxReviewsPerCompany": 50,
    "filterStars": ["1", "2", "3"],
    "lookbackDays": 180
  },
  "callOptions": { "maxTotalChargeUsd": 0.5 }
}
```

- `companyIdentifiers` is required. Prefer domains over company names to avoid mixing up companies.
- `filterStars` takes strings, `"1"` to `"5"`.
- `publishedAfter` (`"YYYY-MM-DD"`) overrides `lookbackDays`.
- `fields`: `companyDomain,rating,title,text,publishedAt,language,isVerified,companyReplyText,reviewUrl`

## Google Maps

`khadinakbar/google-maps-reviews-scraper`

```json
{
  "actor": "khadinakbar/google-maps-reviews-scraper",
  "input": {
    "searchQuery": "Eiffel Tower",
    "location": "Paris, France",
    "maxReviews": 50,
    "onlyWithText": true,
    "includePersonalData": false
  },
  "callOptions": { "maxTotalChargeUsd": 0.5 }
}
```

- `searchQuery` with `location` finds one place. For several places, use `startUrls` (Maps links) or `placeIds`.
- `maxReviews` is for the whole run. With several places, also set `maxReviewsPerPlace`.
- Check the returned `placeName` before counting reviews.
- `fields`: `placeName,rating,text,publishedAt,language,ownerResponse,reviewUrl`

## Etsy

`khadinakbar/etsy-reviews-scraper`

```json
{
  "actor": "khadinakbar/etsy-reviews-scraper",
  "input": {
    "productUrls": ["https://www.etsy.com/listing/1071878058/charger-plate-pumpkin-set-pumpkin"],
    "maxResults": 50,
    "maxReviewsPerListing": 50,
    "textOnly": true,
    "includeReviewImages": false
  },
  "callOptions": { "maxTotalChargeUsd": 0.5 }
}
```

- For a whole shop, use `shopUrls` with `maxReviewsPerShop` instead of `productUrls`.
- `maxResults` caps the whole run. For 3 targets at 50 reviews each, set it to 150 and recheck the estimate against the ceiling.
- `ratingFilter` takes strings, for example `["1", "2", "3"]`. `since` takes `"YYYY-MM-DD"`.
- A listing link returns only the reviews shown on that listing page.
- `fields`: `listingTitle,listingUrl,shopName,rating,reviewText,reviewDateIso,sellerReply,reviewUrl`

---
name: check-source-quotation
category: research
description: Check a short direct quotation against the cited public page before using it in a report, review, or article.
---

# Check a source quotation

Use this when the user gives you quoted words and the URL they came from. A search snippet can lead to the right page while shortening or changing the wording.

1. Read the cited page with a page-reading tool you already have. With a connected WebRouter MCP server, use its `extract` tool on the supplied public URL. A snippet or a model-written summary is insufficient for this check.
2. Check the returned URL and page body. If the request failed, a different page was returned, or the body is empty, report **unverified** and give the reason. Do the same if only part of the page was retrieved and the passage is missing. An inaccessible page does not establish that the quotation is wrong.
3. Look for the quoted words in the page body. For a single continuous quotation, you may treat line breaks and repeated spaces as one space. Preserve case, punctuation and word order. If the quotation contains an ellipsis, check each fragment in order and inspect the omitted words before reporting a match.
4. Report **matched** with the cited URL and enough surrounding context to tell what the passage refers to. If a complete page lacks the wording, report **wording not found** and identify the discrepancy if you can. A text match alone does not establish that the surrounding claim is true.

## Example

A release note says “Preview builds are available for Linux.” The user asks whether it says “Stable builds are available for Linux.”

**Wording not found.** The page says “Preview builds,” so citing it as a promise about stable builds would change its meaning. If the only accessible text were a search snippet, the result would be **unverified**.

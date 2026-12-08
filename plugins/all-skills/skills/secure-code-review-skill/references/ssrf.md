# SSRF

Start when a feature makes the server contact a destination influenced by a user or by content the user supplies. Follow every actual connection, not just the URL visible in the request handler.

| Easy-to-miss situation | Questions to ask of the change |
| --- | --- |
| A client-side operation moves to the backend | Does the backend have access to services the user cannot reach? Are internal client credentials attached automatically? |
| Upload gains a “from URL” option | Can the download worker reach private addresses, and can their responses become downloadable attachments? Is its network boundary actually configured? |
| A notification setting gains a test button | Is the test sender as constrained as production sending? Can it trigger internal POSTs even when the response body is hidden? |
| A URL opens in a headless browser | What do frames, images, scripts, fonts and subsequent navigation request after the initial page passes validation? |
| A document converter loads external resources | Can image, CSS or font references reach internal or local resources without any JavaScript execution? |
| Redirect support is added for compatibility | Is each new destination checked, or only the first? Do authentication headers follow the redirect? |
| A hostname is checked before connecting | Does the client resolve again, choose another answer/address family or retry against a different address? Which address does the connection really use? |
| Only known vendor domains should be accepted | Is the actual parsed host constrained, or is trust based on a substring, prefix or misleading URL component? |
| A parser starts supporting remote references | Can references nested inside uploaded content cause requests that bypass the main fetch logic? Are local-file resolvers also enabled? |
| Media processing downloads a playlist | Who controls child lists, fragments and key URLs? Do the media process's connections obey the same boundary? |

Inspect parsed URL semantics, resolved destinations, client defaults and the fetching process's egress configuration. A check in application code and a network boundary are different pieces of evidence. Report a supported path to an unintended destination; do not probe real internal services or cloud metadata.

Reference: [OWASP SSRF](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html).

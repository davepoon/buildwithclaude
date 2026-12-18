---
name: eikino
description: "Geolocate photos or video frames and check media for AI generation signs (Sora, Veo, Kling, Runway, Seedance) using Eikino's remote MCP server or REST API."
category: media-content
license: MIT
---

# Eikino media geolocation & AI detection

Eikino (`https://eikino.com`) estimates where a photo or sampled video frames were filmed and analyzes frames for AI generation signs.

## Before you start

- Require an API key from `https://eikino.com/account/api` stored in the `EIKINO_API_KEY` environment variable (`ek_...`). Never hardcode API keys into files or prompts.
- **Ask before spending checks:** `locate_media` and `detect_ai_media` each cost **1 check** (`locate_media` charges **0** if no reliable location is found; `get_credits` is free). Always confirm with the user before running a paid check, and inspect remaining balance with `get_credits` when unsure.
- Accepted media inputs: JPEG, PNG or WebP up to **5 MB** per image (`image_url` public HTTPS URL, `image_base64`, or `image_urls` for up to 4 frames in `locate_media` / up to 6 frames in `detect_ai_media`). Images and answers are not stored by the API.

## With the MCP tools (`https://eikino.com/mcp`)

1. Optional: call `get_credits` to verify available checks.
2. To geolocate media, call `locate_media` with `image_url`, `image_base64`, or `image_urls` (1–4 frames), plus optional `kind` (`"photo" | "video"`), `hint` (up to 200 chars), and `taken` (`YYYY-MM-DD`).
3. To check whether media is AI-generated, call `detect_ai_media` with `image_url`, `image_base64`, or `image_urls` (1–6 frames), plus optional `markers` (e.g. `["c2pa"]`) and `duration` (seconds).
4. Report the confidence/likelihood, coordinates or score, and observed visual clues clearly without overstating certainty.

## Without MCP (REST API)

```bash
curl -sS -X POST https://eikino.com/api/v1/locate \
  -H "Authorization: Bearer $EIKINO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"image_url":"https://example.com/frame.jpg","kind":"photo"}'

curl -sS -X POST https://eikino.com/api/v1/detect \
  -H "Authorization: Bearer $EIKINO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"image_urls":["https://example.com/f1.jpg","https://eikino.com/f2.jpg"]}'

curl -sS -X POST https://eikino.com/api/v1/detect \
  -H "Authorization: Bearer $EIKINO_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Content-Type: application/json" \
  -d '{"image_urls":["https://example.com/f1.jpg","https://eikino.com/f2.jpg"]}'

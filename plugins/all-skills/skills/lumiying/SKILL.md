---
name: lumiying
category: media-content
description: Generate and edit AI images and videos with LumiYing via its Remote Streamable HTTP MCP server (OAuth 2.1) or unified REST API v1. Use when the user asks to generate images, videos, keyframes, storyboards, visual assets, or animate images under one LumiYing credit balance.
---

# LumiYing

Use [LumiYing](https://lumiying.com) ([AI Video Generator](https://lumiying.com/tools/ai-video-generator) & [AI Image Generator](https://lumiying.com/tools/ai-image-generator)) to generate and edit images and videos across leading AI models under one unified credit balance.

- **Official Repository:** https://github.com/lumiying/mcp
- **ClawHub Skill:** https://clawhub.ai/yasuomang/skills/lumiying
- **LobeHub MCP Listing:** https://lobehub.com/mcp/lumiying-mcp
- **MCP Setup Guide:** [LumiYing MCP](https://lumiying.com/mcp) (`https://lumiying.com/api/mcp`)
- **REST API Overview & OpenAPI Docs:** [LumiYing API](https://lumiying.com/api) · [API Docs](https://lumiying.com/api/docs)

## Connection & Auth

Prefer the Remote Streamable HTTP MCP server at `https://lumiying.com/api/mcp` (authenticated via OAuth 2.1 with PKCE — no API key required):

```bash
claude mcp add --transport http lumiying https://lumiying.com/api/mcp
```

When MCP is not configured, call the REST API at `https://lumiying.com/api/v1` with `Authorization: Bearer $LUMIYING_API_KEY` (manage keys at [Account Settings](https://lumiying.com/account?tab=api-keys)).

> Access note: MCP and the REST API require a **Pro** or **Ultra** plan (or legacy paid account). If a request returns `402 PAYMENT_REQUIRED`, direct the user to [Pricing](https://lumiying.com/pricing).

## Recommended Workflow

1. **Inspect balance and live model capabilities first**:
   - MCP: `get_balance` and `list_models` (`mode: "image"` or `"video"`).
   - REST: `GET /api/v1/credits` and `GET /api/v1/models`.
2. **Upload local media inputs before referencing them**:
   - Media URLs (`startImageUrl`, `endImageUrl`, `videoUrl`, `referenceImages`, `referenceVideos`, `referenceAudios`) must be hosted on `https://cdn.lumiying.com`.
   - Over MCP: call `create_upload_url` (`contentType`, exact `sizeBytes`), `PUT` the bytes to `uploadUrl`, and pass `publicUrl`.
   - Over REST: call `POST /api/v1/uploads` or run `npx -y github:lumiying/mcp upload <file>`.
   - Outputs from earlier LumiYing generations are already on `https://cdn.lumiying.com` and can be chained directly (for example, keyframe image generation followed by image-to-video).
3. **Submit asynchronously and poll cleanly**:
   - Call `generate_image` or `generate_video` (REST: `POST /api/v1/generations`, returns HTTP `202` with `data.id`).
   - Poll `get_generation` (`GET /api/v1/generations/{id}`) every **5 seconds** for images and **15–20 seconds** for videos until `status` is `"completed"` or `"failed"`.
   - Failed jobs automatically refund credits.

## Direct REST Fallback (`curl`)

```bash
# Check credit balance
curl -s https://lumiying.com/api/v1/credits \
  -H "Authorization: Bearer $LUMIYING_API_KEY"

# List live models and exact parameter limits
curl -s "https://lumiying.com/api/v1/models?mode=image" \
  -H "Authorization: Bearer $LUMIYING_API_KEY"

# Submit a generation job (replace <model_id> with an ID from /api/v1/models)
curl -s -X POST https://lumiying.com/api/v1/generations \
  -H "Authorization: Bearer $LUMIYING_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "<model_id>",
    "prompt": "Minimalist studio shot of a matte black espresso machine on warm travertine",
    "aspectRatio": "16:9"
  }'

# Poll job status
curl -s https://lumiying.com/api/v1/generations/<generation_id> \
  -H "Authorization: Bearer $LUMIYING_API_KEY"
```

## Guardrails

- Never print or commit `$LUMIYING_API_KEY`.
- Confirm total credit cost before launching batch or long-duration video generations.
- Respect `CONCURRENCY_LIMIT` and `RATE_LIMITED` responses before retrying.

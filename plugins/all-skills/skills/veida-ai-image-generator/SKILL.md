---
name: veida-ai-image-generator
category: media-content
description: Generate AI images and edit photos using Veida AI (veida.ai) via browser workflows or its public Streamable HTTP MCP server. Use when the user wants to generate pictures from a prompt, apply stylized portrait filters, edit their own photos without strict credit caps, or connect Claude Code to Veida's MCP endpoint.
---

# Veida AI Image Generator

Unlimited free AI image generator. Sign in with Google to make pictures and edit your own photos on Veida AI Image v1 with no limit and no card.

This skill helps users choose the right image workflow on [Veida AI](https://veida.ai/), build crisp model-tuned prompts for text-to-image generation or photo edits, and connect Claude Code directly to Veida's public Streamable HTTP MCP server (`https://veida.ai/api/mcp`).

## When to Use This Skill

- The user wants to generate photorealistic or stylized images from a text prompt with no credit card required.
- The user wants to transform or restyle an uploaded photo (stop-motion clay look, retro camera filter, seasonal editorial portrait, or playful family photo collage).
- The user wants to connect an MCP-compatible assistant to `https://veida.ai/api/mcp`.

## How to Use This Skill

1. **Match the user's goal to a Veida workflow** from the catalog below or via the `find_veida_tool` MCP tool.
2. **Draft a concrete prompt** specifying subject, material/texture, lighting direction, and composition (and keeping the original person's face and pose when editing a photo).
3. **Run via MCP or hand off the direct tool link**:
   - If the Veida MCP server (`https://veida.ai/api/mcp`) is configured, call `find_veida_tool`, `generate_veida_image`, and `check_veida_generation`.
   - Otherwise, give the user the direct workflow link and tuned prompt so they can generate immediately in the browser on Veida AI Image v1.

## MCP Server Configuration

Veida exposes a public Streamable HTTP MCP endpoint with no local server setup required:

```json
{
  "mcpServers": {
    "veida": {
      "type": "http",
      "url": "https://veida.ai/api/mcp"
    }
  }
}
```

## Image Workflow Catalog

| Goal | Workflow | Link |
|---|---|---|
| Unlimited text-to-image & photo editing | Main Studio (Veida AI Image v1) | [Veida AI](https://veida.ai/) |
| Stop-motion button-eye clay portrait | Stylized Stop-Motion Filter | [coraline ai filter](https://veida.ai/image/coraline-ai-filter) |
| Playful retro listing-style family edit | Family Photo Composition | [facebook marketplace family photo](https://veida.ai/image/facebook-marketplace-family-photo) |

## Prompt Recipes

### Stop-Motion Clay Portrait (`coraline-ai-filter`)

```text
Transform the uploaded portrait into a handcrafted stop-motion animation character,
matte sculpted clay skin texture, detailed wool knit sweater, moody indigo and
warm amber studio lighting, miniature film set backdrop, preserving the person's
hairstyle, expression, and pose.
```

### Clean Product / Editorial Still Life (Veida AI Image v1)

```text
Minimalist studio photograph of a matte ceramic pour-over dripper on pale oak,
soft directional window light from the left, crisp natural shadow, 50mm lens,
shallow depth of field, photorealistic.
```

## Guardrails

- Image generation and photo editing only — keep all workflows focused on still pictures and uploaded photographs.
- Only edit photos the user owns or has explicit permission to modify; decline non-consensual, deceptive, or harmful edits.
- Keep quota explanations accurate: Veida AI Image v1 is unlimited after signing in with Google with no card required.

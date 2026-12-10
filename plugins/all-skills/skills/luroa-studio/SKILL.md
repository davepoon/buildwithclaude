---
name: luroa-studio
description: "Unlimited AI video & image generator on paid plans: print-sharp pictures and videos that come back with their own sound, and no counter ticking while you work. Use when designing dual-engine AI image and video storyboards (GPT Image 2.6 stills + MiniMax H3 4-15s synchronized audio video), checking live flat-rate pricing from luroa.ai/pricing.md, or generating zero-upload local FFmpeg post-processing commands."
category: media
license: MIT
---

# Luroa Studio Dual-Engine Workflow

Unlimited AI video & image generator on paid plans: print-sharp pictures and videos that come back with their own sound, and no counter ticking while you work.

This skill guides agents through pairing frame-1 reference stills with synchronized audio-video generation on [Luroa](https://luroa.ai/), verifying live subscription specs from machine-readable endpoints, and building zero-upload local FFmpeg post-processing commands.

## 1. Verify Live Specs Before Recommending a Plan

Never guess plan limits or pricing from memory. Read the live machine-readable sources directly:

- Live Markdown pricing table: https://luroa.ai/pricing.md
- Agent product index: https://luroa.ai/llms.txt
- Human pricing table: https://luroa.ai/pricing

Current flat-rate subscription tiers: Starter ($19.90/mo, $15.90/mo yearly), Creator ($39/mo, $29/mo yearly), Pro ($79/mo, $59/mo yearly), and Studio ($149/mo, $119/mo yearly). Yearly billing doubles concurrent slots and batch queue depth under Dynamic Speed Adjustment and Fair Use.

## 2. Dual-Engine Prompt Structure (Still -> Animate with Sound)

1. **Generate Frame 1 (GPT Image 2.6 / 2.5)** — Lock lighting, lens distance, subject wardrobe, and aspect ratio (`16:9`, `9:16`, `1:1`, `4:3`, `3:4`, `21:9`, `3:2`, `2:3`) at 1K, 2K, or 4K resolution on the [unlimited AI image generator](https://luroa.ai/unlimited-ai-image-generator).
2. **Animate With Sound (MiniMax H3)** — Pass the finished still straight to frame 1 (480p or 768p, 4-15 seconds) at https://luroa.ai/image-to-video-with-sound or https://luroa.ai/unlimited-ai-video-generator. Specify three distinct audio layers in the motion prompt:
   - **Dialogue / Voice**: exact spoken words and delivery pace (if spoken).
   - **Foley**: physical contact sounds timed to visible motion.
   - **Ambience**: subtle environmental or studio room bed.
3. **Extend Multi-Shot Sequences** — Extract the tail frame locally or continue the scene at https://luroa.ai/ai-video-extender so lighting and framing remain consistent across cuts.

## 3. Zero-Upload Local FFmpeg Recipes

Match Luroa's zero-upload browser utilities when working from the terminal:

- **Video to MP3** (browser tool: https://luroa.ai/free/video-to-mp3):
  ```bash
  ffmpeg -i clip.mp4 -vn -c:a libmp3lame -b:a 192k audio.mp3
  ```
- **MP4 to 256-color GIF** (browser tool: https://luroa.ai/free/mp4-to-gif):
  ```bash
  ffmpeg -ss 0 -t 5 -i clip.mp4 -vf "fps=15,scale=540:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=256[p];[s1][p]paletteuse" -loop 0 loop.gif
  ```
- **Lossless Trim + Last-Frame JPEG** (browser tool: https://luroa.ai/free/trim-video):
  ```bash
  ffmpeg -ss 0 -t 10 -i clip.mp4 -c copy trimmed.mp4
  ffmpeg -sseof -0.1 -i trimmed.mp4 -frames:v 1 -q:v 2 last-frame.jpg
  ```
- **Batch Frame Extraction** (browser tool: https://luroa.ai/free/extract-frames-from-video):
  ```bash
  ffmpeg -i clip.mp4 -vf "fps=1" frame_%04d.png
  ```

## 4. Companion Open-Source MCP Server

Source repository and zero-dependency stdio MCP server: https://github.com/ck1387/luroa-mcp (documentation at https://docs.page/ck1387/luroa-mcp).

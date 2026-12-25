# MartLLM

Make and edit pictures, start videos, voice-overs and music, and price any request before it runs, from inside Claude Code, with one MartLLM account.

This plugin points Claude Code at two hosted MartLLM remote MCP servers. There are no hooks, scripts or local packages.

## What it can do

- `martllm-prices` (no account): `list_models`, `get_model` and `quote` find picture, video, music and speech models, show their prices and the options each takes, and price one request without making anything or spending.
- `martllm` (signed in):
  - `generate_image`, `edit_image`: make or edit pictures.
  - `start_video`, `start_videos`, `image_to_video`, `start_music`, `make_speech`, then `wait_job` / `get_job`: videos, music and voice-overs run as jobs.
  - `quote`, `balance`, `list_models`, `get_model`: price a request and read what you can spend.
  - Your library, saved kits and usual models, and the Ads Studio tools for video ads.
  - Tools that act outside MartLLM: `publish_to` posts a finished file to a service you connected, `meta_ads_launch` builds a Facebook campaign with every ad paused, and `vault_call` sends one request with a key you saved. None is marked read-only. The descriptions of `publish_to` and `vault_call` tell Claude to act only when the user asked, and nothing in a built campaign spends until you switch it on in Facebook Ads Manager.

Every picture, video, music and speech tool takes `max_cost`, so Claude can cap what one request may spend, and the tools that only read are marked read-only.

## Install and sign in

- MCP endpoint: `https://api.martllm.com/mcp/connect` (Streamable HTTP)
- Sign-in: OAuth 2.1 with PKCE and dynamic client registration. Claude Code opens the MartLLM sign-in page at the first tool that needs it (or run `/mcp` and pick martllm). No API key in config.
- Keyless price catalog: `https://api.martllm.com/mcp/public`
- Docs: https://martllm.com/docs/mcp?ref=agent:buildwithclaude
- Official MCP Registry: `com.martllm/mcp`
- Source of the full plugin (more skills and a `/martllm:balance` command): https://github.com/AL-Global-Org/martllm-claude-plugin

## Cost

Requests spend from a prepaid MartLLM balance; nothing is billed after it runs out, and no card is kept. `quote` shows the price before anything runs. The price shown is the price you pay for the request, plus the top-up fee when you add credit. A job that fails costs nothing.

Disclosure: submitted by MartLLM.

## License

MIT. See the source repository for details.

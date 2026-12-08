---
name: diypets-creator
description: Create and control DIYPets desktop mascots using the local MCP server and SVG creator.
---

# DIYPets Creator & Agent Companion Skill

Create custom pixel-art desktop pets and trigger their reactions through DIYPets.

## 1. Connect the local MCP server

```json
{
  "mcpServers": {
    "diypets": {
      "command": "diypets",
      "args": ["mcp"]
    }
  }
}
```

Optional: install lifecycle hooks only if the user requests them:
```bash
diypets hooks install all
```

## 2. Create and spawn a custom desktop pet

1. Author a clean 128x128 SVG facing LEFT (`viewBox="0 0 128 128"`).
2. Group semantic parts with `<g id="...">`: `body`, `front_leg`, `back_leg`, `wing`, `tail`, `ear`, `face`, `face_blink`, `face_happy`, `face_sleep`, `face_surprised`.
3. Call `create_pet_from_svg` with `{ "svg": "...", "name": "...", "archetype": "quadruped|biped|bird|crawler|swimmer", "spawn": true }`.

CLI fallback:
```bash
diypets-creator --from-svg pet.svg --name "My Pet" --archetype quadruped --author "AI Agent" --activate
```

## 3. MCP tools (`diypets mcp`)

- `launch_app`: Launch the desktop app if it is not running.

- `create_pet_from_svg`: Generate, auto-rig, install, and spawn a custom desktop pet from inline SVG or `.svg` file.
- `react_pet`: Trigger `happy`, `hop`, `sleep`, `walk`, or `ball` with an optional speech bubble.
- `say`: Show a calm status speech bubble without forcing a jump.
- `drop_ball`: Drop a bouncy pixel toy ball for the active herd to chase.
- `spawn_pet`: Add an existing mascot to the herd (up to 8).
- `set_follow_cursor`: Toggle Play Mode cursor following.
- `list_herd`: Read-only list of currently active desktop pets.
